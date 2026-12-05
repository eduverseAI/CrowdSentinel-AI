import mimetypes
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import CommitteePrincipal, require_committee_user
from app.video.config import (
    ALLOWED_EXTENSIONS,
    ENABLE_ABNORMAL_FLOW,
    MAX_ACTIVE_JOBS_PER_USER,
    MAX_UPLOAD_BYTES,
)
from app.video.jobs import process_video_job
from app.video.schemas import VideoAnalysisResult, VideoJobResponse
from app.video.storage import (
    UploadTooLargeError,
    copy_upload,
    create_job_directory,
    new_job_id,
    remove_job_directory,
    safe_filename,
)
from app.video.store import VideoJobQueueFullError, video_job_store
from app.video.validation import VideoValidationError, validate_video

router = APIRouter(prefix="/video-analyses", tags=["video analysis"])


@router.post(
    "",
    response_model=VideoJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_video(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    enable_abnormal_flow: bool | None = Form(None),
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> VideoJobResponse:
    filename = safe_filename(file.filename)
    if Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS:
        await file.close()
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Choose a supported video file: MP4, M4V, MOV, AVI, MKV, OGV, or WebM.",
        )
    if video_job_store.active_count(principal.user_id) >= MAX_ACTIVE_JOBS_PER_USER:
        await file.close()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You already have two video analyses queued or processing.",
        )

    job_id = new_job_id()
    directory = create_job_directory(job_id)
    original_path = directory / f"original{Path(filename).suffix.lower()}"
    annotated_path = directory / "annotated.mp4"
    try:
        await run_in_threadpool(
            copy_upload,
            file.file,
            original_path,
            MAX_UPLOAD_BYTES,
        )
        metadata = await run_in_threadpool(validate_video, original_path, filename)
        # Resolve effective enable_abnormal_flow: explicit per-job value takes precedence,
        # otherwise fall back to global config (default false).
        effective_enable_abnormal_flow = (
            enable_abnormal_flow
            if enable_abnormal_flow is not None
            else ENABLE_ABNORMAL_FLOW
        )
        job = video_job_store.add(
            job_id=job_id,
            owner_id=principal.user_id,
            filename=filename,
            original_path=str(original_path),
            annotated_path=str(annotated_path),
            metadata=metadata,
            venue_id=principal.venue_id,
            enable_abnormal_flow=effective_enable_abnormal_flow,
        )
    except VideoJobQueueFullError as error:
        remove_job_directory(job_id)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You already have two video analyses queued or processing.",
        ) from error
    except UploadTooLargeError as error:
        remove_job_directory(job_id)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Video uploads are limited to 100 MB.",
        ) from error
    except VideoValidationError as error:
        remove_job_directory(job_id)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
    except Exception:
        remove_job_directory(job_id)
        raise
    finally:
        await file.close()

    background_tasks.add_task(process_video_job, job_id)
    return job.public_response()


@router.get("", response_model=list[VideoJobResponse])
def list_video_analyses(
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> list[VideoJobResponse]:
    return video_job_store.list_for_owner(principal.user_id)


@router.get("/{job_id}", response_model=VideoJobResponse)
def get_video_analysis(
    job_id: str,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> VideoJobResponse:
    job = video_job_store.get(job_id, principal.user_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Video analysis was not found.")
    return job.public_response()


@router.get("/{job_id}/result", response_model=VideoAnalysisResult)
def get_video_analysis_result(
    job_id: str,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> VideoAnalysisResult:
    job = video_job_store.get(job_id, principal.user_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Video analysis was not found.")
    if job.status != "completed" or job.result is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Video analysis results are not ready.",
        )
    return VideoAnalysisResult.model_validate(job.result)


@router.get("/{job_id}/original")
def get_original_video(
    job_id: str,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> FileResponse:
    job = video_job_store.get(job_id, principal.user_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Video analysis was not found.")
    path = Path(job.original_path)
    if not path.is_file():
        raise HTTPException(status_code=410, detail="The uploaded video has expired.")
    return FileResponse(
        path,
        media_type=mimetypes.guess_type(job.filename)[0] or "application/octet-stream",
        filename=job.filename,
    )


@router.get("/{job_id}/annotated")
def get_annotated_video(
    job_id: str,
    principal: CommitteePrincipal = Depends(require_committee_user),
) -> FileResponse:
    job = video_job_store.get(job_id, principal.user_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Video analysis was not found.")
    if job.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The annotated video is not ready.",
        )
    path = Path(job.annotated_path)
    if not path.is_file():
        raise HTTPException(
            status_code=410,
            detail="The annotated video is no longer available.",
        )
    return FileResponse(path, media_type="video/mp4", filename="annotated.mp4")
