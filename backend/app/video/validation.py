import math
from dataclasses import dataclass
from pathlib import Path

import cv2

from app.video.config import (
    ALLOWED_EXTENSIONS,
    MAX_VIDEO_DIMENSION,
    MAX_VIDEO_DURATION_SECONDS,
)


class VideoValidationError(ValueError):
    pass


@dataclass(frozen=True)
class VideoMetadata:
    duration_seconds: float
    fps: float
    frame_count: int
    width: int
    height: int


def validate_video(path: Path, original_filename: str) -> VideoMetadata:
    if Path(original_filename).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise VideoValidationError(
            "Choose a supported video file: MP4, M4V, MOV, AVI, MKV, OGV, or WebM."
        )

    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            raise VideoValidationError(
                "The uploaded file is not a readable video. Try exporting it as MP4."
            )

        fps = float(capture.get(cv2.CAP_PROP_FPS))
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    finally:
        capture.release()

    if (
        not math.isfinite(fps)
        or fps <= 0
        or fps > 120
        or frame_count <= 0
        or width <= 0
        or height <= 0
    ):
        raise VideoValidationError(
            "The video metadata is incomplete or unsupported."
        )
    if width > MAX_VIDEO_DIMENSION or height > MAX_VIDEO_DIMENSION:
        raise VideoValidationError(
            f"Video dimensions must not exceed {MAX_VIDEO_DIMENSION} pixels per side."
        )

    duration = frame_count / fps
    if not math.isfinite(duration) or duration <= 0:
        raise VideoValidationError("The video duration could not be determined.")
    if duration > MAX_VIDEO_DURATION_SECONDS:
        raise VideoValidationError(
            f"Videos must be {MAX_VIDEO_DURATION_SECONDS:g} seconds or shorter."
        )

    return VideoMetadata(
        duration_seconds=duration,
        fps=fps,
        frame_count=frame_count,
        width=width,
        height=height,
    )
