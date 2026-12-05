from __future__ import annotations

import math
from enum import StrEnum
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, BeforeValidator, Field, model_validator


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
    mean_detection_confidence: float | None = None


class AnalysisSummary(BaseModel):
    video_duration_seconds: float
    sampled_frames: int
    maximum_observed_count: int
    average_observed_count: float
    average_detection_confidence: float | None
    processing_duration_seconds: float
    model_name: str
    model_license: str


class ExperimentalSpatialConcentrationResult(BaseModel):
    """Aggregated experimental spatial concentration result for a video.

    DISCLAIMER:
    This represents relative 2D image-space spatial concentration across the camera frame;
    it DOES NOT calculate physical crowd density (people/m²), physical venue area, or total population.
    """
    label: str
    disclaimer: str
    relative_concentration: list[list[float]]
    peak_cell: tuple[int, int] | None = None
    total_frames_analyzed: int
    frames_with_detections: int
    frames_used_for_averaging: int


class VolunteerSpatialConcentrationSummary(BaseModel):
    """Volunteer-facing summary of spatial concentration: only the top 3 cell percentages."""
    label: str = "volunteer_spatial_concentration_summary"
    disclaimer: str = (
        "These percentages represent the relative distribution of detected people across "
        "image regions. They are not physical crowd-density measurements."
    )
    highest_percentage: float | None = None
    second_highest_percentage: float | None = None
    third_highest_percentage: float | None = None


class VideoAnalysisResult(BaseModel):
    summary: AnalysisSummary
    frames: list[FrameAnalysis]
    experimental_spatial_concentration: ExperimentalSpatialConcentrationResult | None = None
    experimental_abnormal_flow: Optional["ExperimentalAbnormalFlowResult"] = None
    volunteer_spatial_concentration: VolunteerSpatialConcentrationSummary | None = None


class SharedVideoAnalysisSnapshot(VideoAnalysisResult):
    origin: Literal["generic_video_analysis"] = "generic_video_analysis"
    analysis_time: str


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


# --- Validators for ExperimentalAbnormalFlowResult ---

def _reject_bool(v):
    if isinstance(v, bool):
        raise ValueError("boolean not accepted where numeric value expected")
    return v


def _finite_nonnegative(v):
    if v is not None:
        if isinstance(v, bool):
            raise ValueError("boolean not accepted")
        if not isinstance(v, (int, float)):
            raise ValueError("must be numeric")
        if not math.isfinite(v) or v < 0:
            raise ValueError("must be finite and non-negative")
    return v


def _finite_positive_int(v):
    if v is not None:
        if isinstance(v, bool) or not isinstance(v, int):
            raise ValueError("must be integer")
        if v <= 0:
            raise ValueError("must be positive integer")
    return v


def _direction_deg(v):
    if v is not None:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError("must be numeric")
        if not math.isfinite(v) or v < 0 or v >= 360:
            raise ValueError("must be in [0, 360)")
    return v


def _entropy_8bins(v):
    if v is not None:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError("must be numeric")
        if not math.isfinite(v) or v < 0 or v > 3.0:  # max entropy for 8 bins = log2(8) = 3.0
            raise ValueError("must be in [0, 3.0]")
    return v


def _grid_4x4(v):
    if v is not None:
        if not isinstance(v, list) or len(v) != 4:
            raise ValueError("magnitude_grid must be 4x4")
        for row in v:
            if not isinstance(row, list) or len(row) != 4:
                raise ValueError("magnitude_grid must be 4x4")
            for val in row:
                if isinstance(val, bool) or not isinstance(val, (int, float)):
                    raise ValueError("grid values must be numeric")
                if not math.isfinite(val):
                    raise ValueError("grid values must be finite")
    return v


def compute_top3_spatial_percentages(
    relative_concentration: list[list[float]] | None,
) -> VolunteerSpatialConcentrationSummary:
    """
    Compute the top 3 valid cell percentages from a spatial concentration grid.

    - Rejects non-finite, negative, and malformed values.
    - Converts normalized fractions to percentages (×100).
    - Sorts descending.
    - Handles ties deterministically (by value, then by row, then by column).
    - Returns None for missing positions if fewer than 3 valid values exist.
    """
    summary = VolunteerSpatialConcentrationSummary()
    if not relative_concentration:
        return summary

    valid_cells: list[tuple[float, int, int]] = []
    for row_idx, row in enumerate(relative_concentration):
        if not isinstance(row, list):
            continue
        for col_idx, val in enumerate(row):
            if isinstance(val, bool):
                continue
            if not isinstance(val, (int, float)):
                continue
            if not math.isfinite(val):
                continue
            if val < 0:
                continue
            valid_cells.append((float(val), row_idx, col_idx))

    if not valid_cells:
        return summary

    # Sort by value descending, then row ascending, then col ascending for deterministic ties
    valid_cells.sort(key=lambda x: (-x[0], x[1], x[2]))

    top3 = valid_cells[:3]
    if len(top3) >= 1:
        summary.highest_percentage = round(top3[0][0] * 100.0, 1)
    if len(top3) >= 2:
        summary.second_highest_percentage = round(top3[1][0] * 100.0, 1)
    if len(top3) >= 3:
        summary.third_highest_percentage = round(top3[2][0] * 100.0, 1)

    return summary


class ExperimentalAnalysisStatus(StrEnum):
    NOT_REQUESTED = "not_requested"
    COMPLETED = "completed"
    INSUFFICIENT_FRAMES = "insufficient_frames"
    FAILED = "failed"


class ExperimentalFailureCode(StrEnum):
    VIDEO_OPEN_FAILED = "video_open_failed"
    INSUFFICIENT_FRAMES = "insufficient_frames"
    SEEK_FAILED = "seek_failed"
    OPTICAL_FLOW_ERROR = "optical_flow_error"
    INVALID_METADATA = "invalid_metadata"
    UNEXPECTED_ERROR = "unexpected_error"


class FlowPairResult(BaseModel):
    """Single frame-pair optical flow measurement."""
    timestamp_seconds: Annotated[float, BeforeValidator(lambda v: _finite_nonnegative(v) or v)]
    mean_magnitude: Annotated[float, BeforeValidator(_reject_bool)]
    magnitude_grid: Annotated[list[list[float]], BeforeValidator(lambda v: _grid_4x4(v) or v)]
    directional_entropy: Annotated[float, BeforeValidator(lambda v: _entropy_8bins(v) or v)]
    dominant_direction_deg: Annotated[Optional[float], BeforeValidator(lambda v: _direction_deg(v) or v)] = None
    valid_pixels: Annotated[int, BeforeValidator(lambda v: _finite_positive_int(v) or v)]
    total_pixels: Annotated[int, BeforeValidator(lambda v: _finite_positive_int(v) or v)]

    @model_validator(mode="after")
    def _validate_pixel_counts(self) -> "FlowPairResult":
        if self.valid_pixels > self.total_pixels:
            raise ValueError("valid_pixels cannot exceed total_pixels")
        if self.total_pixels == 0:
            raise ValueError("total_pixels must be positive")
        return self

    def to_dict(self) -> dict[str, Any]:
        """Convert result to a JSON-serializable dictionary."""
        return self.model_dump(mode="json")


class ExperimentalAnalysisStatus(StrEnum):
    NOT_REQUESTED = "not_requested"
    COMPLETED = "completed"
    INSUFFICIENT_FRAMES = "insufficient_frames"
    FAILED = "failed"


class ExperimentalFailureCode(StrEnum):
    VIDEO_OPEN_FAILED = "video_open_failed"
    INSUFFICIENT_FRAMES = "insufficient_frames"
    SEEK_FAILED = "seek_failed"
    OPTICAL_FLOW_ERROR = "optical_flow_error"
    INVALID_METADATA = "invalid_metadata"
    UNEXPECTED_ERROR = "unexpected_error"


class ExperimentalAbnormalFlowResult(BaseModel):
    """Aggregated experimental abnormal flow result for a video."""
    label: str = "experimental_abnormal_flow"
    disclaimer: str = (
        "Experimental dense optical flow motion indicators only. "
        "Does not detect panic, stampede, emergencies, or abnormal crowd behaviour. "
        "Does not compensate for camera motion, lighting changes, occlusions, or low texture. "
        "Results are motion indicators, not behavioural classifications or risk scores."
    )

    # Status & diagnostics (always present)
    status: "ExperimentalAnalysisStatus"
    failure_code: Optional["ExperimentalFailureCode"] = None
    error_message: Optional[str] = None

    # Measurement fields — ONLY populated when status == COMPLETED
    pairs_analyzed: Annotated[Optional[int], BeforeValidator(lambda v: _finite_positive_int(v) or v)] = None
    mean_magnitude: Annotated[Optional[float], BeforeValidator(lambda v: _finite_nonnegative(v) or v)] = None
    magnitude_grid: Annotated[Optional[list[list[float]]], BeforeValidator(lambda v: _grid_4x4(v) or v)] = None
    mean_directional_entropy: Annotated[Optional[float], BeforeValidator(lambda v: _entropy_8bins(v) or v)] = None
    dominant_direction_deg: Annotated[Optional[float], BeforeValidator(lambda v: _direction_deg(v) or v)] = None
    temporal_magnitude_variation: Annotated[Optional[float], BeforeValidator(lambda v: _finite_nonnegative(v) or v)] = None
    temporal_entropy_variation: Annotated[Optional[float], BeforeValidator(lambda v: _finite_nonnegative(v) or v)] = None

    # Processing metadata (populated for COMPLETED and FAILED)
    analysis_width: Annotated[Optional[int], BeforeValidator(lambda v: _finite_positive_int(v) or v)] = None
    analysis_height: Annotated[Optional[int], BeforeValidator(lambda v: _finite_positive_int(v) or v)] = None
    effective_pairs_per_second: Annotated[Optional[float], BeforeValidator(lambda v: _finite_nonnegative(v) or v)] = None
    processing_duration_seconds: Annotated[Optional[float], BeforeValidator(lambda v: _finite_nonnegative(v) or v)] = None

    # Per-pair details (empty by default)
    per_pair_results: list["FlowPairResult"] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_status_field_consistency(self) -> "ExperimentalAbnormalFlowResult":
        measurement_fields = {
            "pairs_analyzed": self.pairs_analyzed,
            "mean_magnitude": self.mean_magnitude,
            "magnitude_grid": self.magnitude_grid,
            "mean_directional_entropy": self.mean_directional_entropy,
            "dominant_direction_deg": self.dominant_direction_deg,
            "temporal_magnitude_variation": self.temporal_magnitude_variation,
            "temporal_entropy_variation": self.temporal_entropy_variation,
        }

        if self.status == "completed":
            for name, value in measurement_fields.items():
                if value is None and name != "dominant_direction_deg":
                    raise ValueError(f"COMPLETED status requires field '{name}'")
            # dominant_direction_deg may be None (genuine zero motion) — explicitly allowed
            if self.analysis_width is None or self.analysis_height is None:
                raise ValueError("COMPLETED requires analysis_width and analysis_height")
            if self.effective_pairs_per_second is None:
                raise ValueError("COMPLETED requires effective_pairs_per_second")
            if self.processing_duration_seconds is None:
                raise ValueError("COMPLETED requires processing_duration_seconds")

        elif self.status in ("not_requested", "insufficient_frames", "failed"):
            for name, value in {
                "pairs_analyzed": self.pairs_analyzed,
                "mean_magnitude": self.mean_magnitude,
                "magnitude_grid": self.magnitude_grid,
                "mean_directional_entropy": self.mean_directional_entropy,
                "dominant_direction_deg": self.dominant_direction_deg,
                "temporal_magnitude_variation": self.temporal_magnitude_variation,
                "temporal_entropy_variation": self.temporal_entropy_variation,
            }.items():
                if value is not None:
                    raise ValueError(f"Status {self.status} forbids measurement field '{name}'")
            if self.status == "failed":
                if self.failure_code is None:
                    raise ValueError("FAILED status requires failure_code")
                if self.error_message is None:
                    raise ValueError("FAILED status requires error_message")
            else:
                if self.failure_code is not None:
                    raise ValueError(f"Status {self.status} must not have failure_code")
                if self.error_message is not None:
                    raise ValueError(f"Status {self.status} must not have error_message")

        # Consistency: failure_code only for FAILED
        if self.status != "failed" and self.failure_code is not None:
            raise ValueError("failure_code only allowed when status=FAILED")

        return self

    def to_dict(self) -> dict[str, Any]:
        """Convert result to a JSON-serializable dictionary."""
        return self.model_dump(mode="json")


# Forward reference resolution
ExperimentalAbnormalFlowResult.model_rebuild()
FlowPairResult.model_rebuild()


# --- Public Crowd Status (Phase 4C.1) ---

class PublicCrowdStatusStatus(StrEnum):
    NOT_ASSESSED = "NOT_ASSESSED"
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"
    SUPERSEDED = "SUPERSEDED"


class PublicCrowdStatus(BaseModel):
    """Approved public crowd status snapshot for a venue."""
    id: str
    venue_id: str
    video_job_id: str
    crowd_count: int
    crowd_density_per_m2: float | None = None
    unusual_movement_status: PublicCrowdStatusStatus
    pathway_area_m2: float | None = None
    pathway_width_m: float | None = None
    committee_user_id: str
    approved_at: str | None = None
    expires_at: str | None = None
    superseded_by: str | None = None
    created_at: str
    updated_at: str

    @property
    def is_current_and_valid(self) -> bool:
        """Check if this record is currently valid for public display."""
        if self.unusual_movement_status != PublicCrowdStatusStatus.APPROVED:
            return False
        if self.superseded_by is not None:
            return False
        if self.expires_at is None:
            return False
        from datetime import datetime, timezone
        try:
            expires = datetime.fromisoformat(self.expires_at.replace('Z', '+00:00'))
            if expires <= datetime.now(timezone.utc):
                return False
        except ValueError:
            return False
        return True


class PublicCrowdStatusCreate(BaseModel):
    """Request to create or update a public crowd status (committee only)."""
    video_job_id: str
    crowd_count: int
    crowd_density_per_m2: float | None = None
    unusual_movement_status: PublicCrowdStatusStatus
    pathway_area_m2: float | None = None
    pathway_width_m: float | None = None
    expires_at: str | None = None  # ISO timestamp, optional; defaults to 24h from approval

    @model_validator(mode="before")
    @classmethod
    def _normalize_empty_strings(cls, data: dict) -> dict:
        """Convert empty strings to None for optional string fields."""
        if isinstance(data, dict):
            for key in ("expires_at",):
                if key in data and data[key] == "":
                    data[key] = None
        return data

    @model_validator(mode="after")
    def _validate_approval_logic(self) -> "PublicCrowdStatusCreate":
        # Crowd density only allowed when explicitly provided (calibrated physical measurement)
        # Never auto-derived from spatial concentration
        if self.crowd_density_per_m2 is not None:
            if not math.isfinite(self.crowd_density_per_m2) or self.crowd_density_per_m2 < 0:
                raise ValueError("crowd_density_per_m2 must be finite and non-negative")
        
        # Pathway info only when verified
        if self.pathway_area_m2 is not None:
            if not math.isfinite(self.pathway_area_m2) or self.pathway_area_m2 <= 0:
                raise ValueError("pathway_area_m2 must be finite and positive")
        if self.pathway_width_m is not None:
            if not math.isfinite(self.pathway_width_m) or self.pathway_width_m <= 0:
                raise ValueError("pathway_width_m must be finite and positive")
        
        # Validate expires_at if provided
        if self.expires_at is not None:
            try:
                from datetime import datetime, timezone
                expires = datetime.fromisoformat(self.expires_at.replace('Z', '+00:00'))
                if expires <= datetime.now(timezone.utc):
                    raise ValueError("expires_at must be in the future")
            except ValueError as e:
                if "must be in the future" in str(e):
                    raise
                raise ValueError("expires_at must be a valid ISO timestamp")
        
        return self


class PublicCrowdStatusApproval(BaseModel):
    """Committee approval/rejection/withdrawal action."""
    action: Literal["approve", "reject", "withdraw", "submit_for_review"]
    video_job_id: str
    crowd_count: int | None = None
    crowd_density_per_m2: float | None = None
    unusual_movement_status: PublicCrowdStatusStatus | None = None
    pathway_area_m2: float | None = None
    pathway_width_m: float | None = None
    expires_at: str | None = None
    review_notes: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _normalize_empty_strings(cls, data: dict) -> dict:
        """Convert empty strings to None for optional string fields."""
        if isinstance(data, dict):
            for key in ("expires_at",):
                if key in data and data[key] == "":
                    data[key] = None
        return data


class PublicCrowdStatusResponse(BaseModel):
    """Public-facing crowd status response (only APPROVED statuses)."""
    crowd_count: int | None = None
    crowd_density_per_m2: float | None = None
    unusual_movement_status: PublicCrowdStatusStatus | None = None
    pathway_area_m2: float | None = None
    pathway_width_m: float | None = None
    disclaimer: str = (
        "Information is based on reviewed video analysis and verified venue information. "
        "This is not live continuous monitoring or an emergency-warning service."
    )