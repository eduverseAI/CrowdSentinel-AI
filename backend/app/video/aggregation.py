from statistics import fmean

from app.video.detectors.base import Detection
from app.video.schemas import AnalysisSummary, FrameAnalysis, PersonDetection


def aggregate_results(
    *,
    frames: list[FrameAnalysis],
    video_duration_seconds: float,
    processing_duration_seconds: float,
    model_name: str,
) -> AnalysisSummary:
    counts = [frame.person_count for frame in frames]
    confidences = [
        detection.confidence
        for frame in frames
        for detection in frame.detections
    ]
    return AnalysisSummary(
        video_duration_seconds=video_duration_seconds,
        sampled_frames=len(frames),
        maximum_observed_count=max(counts, default=0),
        average_observed_count=round(fmean(counts), 2) if counts else 0.0,
        average_detection_confidence=(
            round(fmean(confidences), 4) if confidences else None
        ),
        processing_duration_seconds=round(processing_duration_seconds, 3),
        model_name=model_name,
        model_license="AGPL-3.0",
    )


def make_frame_analysis(
    timestamp_seconds: float, detections: list[Detection]
) -> FrameAnalysis:
    person_detections = [
        PersonDetection(
            x1=detection.x1,
            y1=detection.y1,
            x2=detection.x2,
            y2=detection.y2,
            confidence=round(detection.confidence, 4),
        )
        for detection in detections
    ]
    return FrameAnalysis(
        timestamp_seconds=round(timestamp_seconds, 3),
        person_count=len(person_detections),
        detections=person_detections,
        mean_detection_confidence=(
            sum(detection.confidence for detection in person_detections)
            / len(person_detections)
            if person_detections
            else None
        ),
    )
