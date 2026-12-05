import time
from collections.abc import Callable
from pathlib import Path

import cv2

from app.video.aggregation import aggregate_results, make_frame_analysis
from app.video.annotation import annotate_frame
from app.video.config import SAMPLE_INTERVAL_SECONDS
from app.video.detectors.base import InvalidFrameError, PersonDetector
from app.video.experiments.density import (
    aggregate_video_spatial_concentration,
    compute_spatial_concentration,
)
from app.video.frame_extraction import extract_sampled_frames
from app.video.schemas import VideoAnalysisResult
from app.video.validation import VideoMetadata


def analyze_video(
    *,
    input_path: Path,
    annotated_path: Path,
    metadata: VideoMetadata,
    detector: PersonDetector,
    progress_callback: Callable[[int], None] | None = None,
) -> VideoAnalysisResult:
    start = time.perf_counter()
    frames = []
    concentration_grids = []
    writer: cv2.VideoWriter | None = None
    sample_count = 0

    try:
        for sampled in extract_sampled_frames(
            input_path,
            metadata.fps,
            interval_seconds=SAMPLE_INTERVAL_SECONDS,
        ):
            try:
                detections = detector.detect(sampled.image)
            except InvalidFrameError:
                # Skip invalid frames - they should not be counted as valid zero-detection frames
                continue

            frames.append(
                make_frame_analysis(sampled.timestamp_seconds, detections)
            )
            concentration_grids.append(
                compute_spatial_concentration(
                    detections,
                    frame_width=sampled.image.shape[1],
                    frame_height=sampled.image.shape[0],
                )
            )
            annotated_frame = annotate_frame(sampled.image, detections)

            if writer is None:
                height, width = annotated_frame.shape[:2]
                writer = cv2.VideoWriter(
                    str(annotated_path),
                    cv2.VideoWriter_fourcc(*"mp4v"),
                    1 / SAMPLE_INTERVAL_SECONDS,
                    (width, height),
                )
                if not writer.isOpened():
                    raise RuntimeError("The annotated video encoder could not be started.")

            writer.write(annotated_frame)
            sample_count += 1
            if progress_callback:
                progress = min(
                    95,
                    round(
                        95
                        * min(sampled.timestamp_seconds, metadata.duration_seconds)
                        / metadata.duration_seconds
                    ),
                )
                progress_callback(progress)
    finally:
        if writer is not None:
            writer.release()

    if not sample_count or not annotated_path.is_file() or annotated_path.stat().st_size == 0:
        raise RuntimeError("No readable frames could be extracted from the uploaded video.")

    elapsed = time.perf_counter() - start
    summary = aggregate_results(
        frames=frames,
        video_duration_seconds=metadata.duration_seconds,
        processing_duration_seconds=elapsed,
        model_name=detector.name,
    )
    experimental_spatial = aggregate_video_spatial_concentration(concentration_grids)
    return VideoAnalysisResult(
        summary=summary,
        frames=frames,
        experimental_spatial_concentration=experimental_spatial,
    )
