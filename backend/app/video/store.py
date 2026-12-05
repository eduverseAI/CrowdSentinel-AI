from dataclasses import dataclass
from datetime import datetime, timezone
from threading import RLock

from app.video.schemas import (
    AnalysisSummary,
    JobStatus,
    SharedVideoAnalysisSnapshot,
    VideoAnalysisResult,
    VideoJobResponse,
    VolunteerSpatialConcentrationSummary,
    compute_top3_spatial_percentages,
)
from app.video.validation import VideoMetadata


class VideoJobQueueFullError(Exception):
    pass


@dataclass
class StoredVideoJob:
    job_id: str
    owner_id: str
    venue_id: str | None
    filename: str
    original_path: str
    annotated_path: str
    status: JobStatus
    progress_percent: int
    created_at: str
    updated_at: str
    duration_seconds: float
    fps: float
    frame_count: int
    width: int
    height: int
    enable_abnormal_flow: bool = False
    error: str | None = None
    result: dict[str, object] | None = None

    def public_response(self) -> VideoJobResponse:
        summary = None
        if self.result is not None:
            summary_data = self.result.get("summary")
            if isinstance(summary_data, dict):
                summary = AnalysisSummary.model_validate(summary_data)
        return VideoJobResponse(
            job_id=self.job_id,
            filename=self.filename,
            status=self.status,
            progress_percent=self.progress_percent,
            created_at=self.created_at,
            updated_at=self.updated_at,
            duration_seconds=self.duration_seconds,
            error=self.error,
            summary=summary,
        )


class VideoJobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, StoredVideoJob] = {}
        self._lock = RLock()

    def active_count(self, owner_id: str) -> int:
        with self._lock:
            return sum(
                job.owner_id == owner_id
                and job.status in {"queued", "processing"}
                for job in self._jobs.values()
            )

    def add(
        self,
        *,
        job_id: str,
        owner_id: str,
        filename: str,
        original_path: str,
        annotated_path: str,
        metadata: VideoMetadata,
        venue_id: str | None = None,
        enable_abnormal_flow: bool = False,
    ) -> StoredVideoJob:
        now = datetime.now(timezone.utc).isoformat()
        job = StoredVideoJob(
            job_id=job_id,
            owner_id=owner_id,
            venue_id=venue_id,
            filename=filename,
            original_path=original_path,
            annotated_path=annotated_path,
            status="queued",
            progress_percent=0,
            created_at=now,
            updated_at=now,
            duration_seconds=metadata.duration_seconds,
            fps=metadata.fps,
            frame_count=metadata.frame_count,
            width=metadata.width,
            height=metadata.height,
            enable_abnormal_flow=enable_abnormal_flow,
        )
        with self._lock:
            active_count = sum(
                item.owner_id == owner_id
                and item.status in {"queued", "processing"}
                for item in self._jobs.values()
            )
            if active_count >= 2:
                raise VideoJobQueueFullError
            self._jobs[job_id] = job
        return job

    def get(self, job_id: str, owner_id: str) -> StoredVideoJob | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.owner_id != owner_id:
                return None
            return job

    def get_for_worker(self, job_id: str) -> StoredVideoJob | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list_for_owner(self, owner_id: str) -> list[VideoJobResponse]:
        with self._lock:
            jobs = sorted(
                (
                    job
                    for job in self._jobs.values()
                    if job.owner_id == owner_id
                ),
                key=lambda job: job.created_at,
                reverse=True,
            )
            return [job.public_response() for job in jobs[:50]]

    def latest_completed_for_venue(
        self, venue_id: str
    ) -> SharedVideoAnalysisSnapshot | None:
        with self._lock:
            completed_jobs = [
                job
                for job in self._jobs.values()
                if job.venue_id == venue_id and job.status == "completed"
            ]
            if not completed_jobs:
                return None
            job = max(completed_jobs, key=lambda item: item.updated_at)
            if job.result is None:
                raise ValueError("A completed video analysis has no result.")
            analysis = VideoAnalysisResult.model_validate(job.result)

            # Compute volunteer-facing spatial concentration summary (top 3 percentages only)
            volunteer_spatial = None
            if analysis.experimental_spatial_concentration is not None:
                volunteer_spatial = compute_top3_spatial_percentages(
                    analysis.experimental_spatial_concentration.relative_concentration
                )

            return SharedVideoAnalysisSnapshot(
                summary=analysis.summary,
                frames=analysis.frames,
                analysis_time=job.updated_at,
                volunteer_spatial_concentration=volunteer_spatial,
            )

    def set_processing(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = "processing"
            job.updated_at = datetime.now(timezone.utc).isoformat()

    def set_progress(self, job_id: str, progress_percent: int) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.progress_percent = max(
                job.progress_percent, min(95, progress_percent)
            )
            job.updated_at = datetime.now(timezone.utc).isoformat()

    def set_completed(self, job_id: str, result: dict[str, object]) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = "completed"
            job.progress_percent = 100
            job.updated_at = datetime.now(timezone.utc).isoformat()
            job.result = result

    def set_failed(self, job_id: str, error: str) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = "failed"
            job.error = error
            job.updated_at = datetime.now(timezone.utc).isoformat()


video_job_store = VideoJobStore()
