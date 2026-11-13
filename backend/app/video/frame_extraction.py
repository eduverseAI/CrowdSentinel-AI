from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np
from numpy.typing import NDArray

from app.video.config import MAX_INFERENCE_DIMENSION, SAMPLE_INTERVAL_SECONDS


@dataclass(frozen=True)
class SampledVideoFrame:
    index: int
    timestamp_seconds: float
    image: NDArray[np.uint8]


def resize_for_inference(frame: NDArray[np.uint8]) -> NDArray[np.uint8]:
    height, width = frame.shape[:2]
    largest_side = max(width, height)
    if largest_side <= MAX_INFERENCE_DIMENSION:
        return frame

    scale = MAX_INFERENCE_DIMENSION / largest_side
    target_size = (round(width * scale), round(height * scale))
    return cv2.resize(frame, target_size, interpolation=cv2.INTER_AREA)


def extract_sampled_frames(
    path: Path,
    fps: float,
    interval_seconds: float = SAMPLE_INTERVAL_SECONDS,
) -> Iterator[SampledVideoFrame]:
    capture = cv2.VideoCapture(str(path))
    next_sample_at = 0.0
    frame_index = 0
    try:
        while True:
            success, frame = capture.read()
            if not success:
                break

            timestamp = frame_index / fps
            if timestamp + 1e-6 >= next_sample_at:
                yield SampledVideoFrame(
                    index=frame_index,
                    timestamp_seconds=timestamp,
                    image=resize_for_inference(frame),
                )
                while next_sample_at <= timestamp:
                    next_sample_at += interval_seconds
            frame_index += 1
    finally:
        capture.release()
