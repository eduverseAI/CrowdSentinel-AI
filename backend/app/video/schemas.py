from typing import Literal

from pydantic import BaseModel

JobStatus = Literal["queued", "processing", "completed", "failed"]


class PersonDetection(BaseModel):
    x1: int
    y1: int
    x2: int
    y2: int
    confidence: float


class FrameAnalysis(BaseModel):
    timestamp_seconds: float
    person_count: int
    detections: list[PersonDetection]


class AnalysisSummary(BaseModel):
    video_duration_seconds: float
    sampled_frames: int
    maximum_observed_count: int
    average_observed_count: float
    average_detection_confidence: float | None
    processing_duration_seconds: float
    model_name: str
    model_license: str


class VideoAnalysisResult(BaseModel):
    summary: AnalysisSummary
    frames: list[FrameAnalysis]


class VideoJobResponse(BaseModel):
    job_id: str
    filename: str
    status: JobStatus
    progress_percent: int
    created_at: str
    updated_at: str
    duration_seconds: float
    error: str | None = None
    summary: AnalysisSummary | None = None
