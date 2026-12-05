from threading import Lock
from pathlib import Path

from app.video.detectors.yolo_onnx import YoloOnnxPersonDetector
from app.video.pipeline import analyze_video
from app.video.store import video_job_store
from app.video.validation import VideoMetadata
from app.video.experiments.abnormal_flow import (
    compute_abnormal_flow,
    InsufficientVideoFramesError,
    OpticalFlowError,
)
from app.video.merger import (
    merge_analysis_results,
    create_not_requested_flow_result,
    create_insufficient_frames_flow_result,
    create_failed_flow_result,
    build_flow_result_from_compute,
)

_detector: YoloOnnxPersonDetector | None = None
_detector_lock = Lock()


def _get_detector() -> YoloOnnxPersonDetector:
    global _detector
    with _detector_lock:
        if _detector is None:
            _detector = YoloOnnxPersonDetector()
        return _detector


def process_video_job(job_id: str) -> None:
    job = video_job_store.get_for_worker(job_id)
    if job is None:
        return

    video_job_store.set_processing(job_id)
    try:
        # Step 1: Run YOLO analysis (existing pipeline)
        yolo_result = analyze_video(
            input_path=Path(job.original_path),
            annotated_path=Path(job.annotated_path),
            metadata=VideoMetadata(
                duration_seconds=job.duration_seconds,
                fps=job.fps,
                frame_count=job.frame_count,
                width=job.width,
                height=job.height,
            ),
            detector=_get_detector(),
            progress_callback=lambda progress: video_job_store.set_progress(
                job_id, progress
            ),
        )

        # Step 2: Run abnormal flow analysis (if enabled for this job)
        if job.enable_abnormal_flow:
            flow_result = None
            try:
                flow_result = compute_abnormal_flow(
                    video_path=job.original_path,
                    metadata=VideoMetadata(
                        duration_seconds=job.duration_seconds,
                        fps=job.fps,
                        frame_count=job.frame_count,
                        width=job.width,
                        height=job.height,
                    ),
                )
                flow_result = build_flow_result_from_compute(flow_result)
            except InsufficientVideoFramesError:
                from app.video.merger import create_insufficient_frames_flow_result
                flow_result = create_insufficient_frames_flow_result()
            except Exception as error:
                from app.video.merger import create_failed_flow_result
                from app.video.experiments.abnormal_flow import OpticalFlowError
                from app.video.schemas import ExperimentalFailureCode

                if isinstance(error, OpticalFlowError):
                    flow_result = create_failed_flow_result(
                        failure_code="optical_flow_error",
                        error_message="Optical flow computation failed.",
                    )
                else:
                    flow_result = create_failed_flow_result(
                        failure_code="unexpected_error",
                        error_message="An unexpected error occurred during optical flow analysis.",
                    )
        else:
            from app.video.merger import create_not_requested_flow_result
            flow_result = create_not_requested_flow_result()

        # Step 3: Merge results
        merged_result = {
            "summary": yolo_result.summary.model_dump(mode="json"),
            "frames": [frame.model_dump(mode="json") for frame in yolo_result.frames],
            "experimental_spatial_concentration": (
                yolo_result.experimental_spatial_concentration.model_dump(mode="json")
                if yolo_result.experimental_spatial_concentration is not None
                else None
            ),
            "experimental_abnormal_flow": flow_result.model_dump(mode="json"),
        }

        video_job_store.set_completed(job_id, merged_result)
    except Exception as error:
        video_job_store.set_failed(
            job_id,
            f"Video analysis failed: {error}",
        )
        Path(job.annotated_path).unlink(missing_ok=True)
