from threading import Lock
from pathlib import Path

from app.video.detectors.yolo_onnx import YoloOnnxPersonDetector
from app.video.pipeline import analyze_video
from app.video.store import video_job_store
from app.video.validation import VideoMetadata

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
        result = analyze_video(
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
        video_job_store.set_completed(job_id, result.model_dump(mode="json"))
    except Exception as error:
        video_job_store.set_failed(
            job_id,
            f"Video analysis failed: {error}",
        )
        job.annotated_path.unlink(missing_ok=True)
