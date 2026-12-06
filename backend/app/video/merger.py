"""Result merger for video analysis pipeline.

This module provides functions to merge experimental analysis results with the
core YOLO analysis results, maintaining backward compatibility and proper
typing for all experimental features.
"""

from __future__ import annotations

from typing import Any

from app.video.schemas import (
    AnalysisSummary,
    ExperimentalAbnormalFlowResult,
    ExperimentalAnalysisStatus,
    ExperimentalFailureCode,
    ExperimentalSpatialConcentrationResult,
    FrameAnalysis,
    VideoAnalysisResult,
)


def merge_analysis_results(
    *,
    summary: AnalysisSummary,
    frames: list[FrameAnalysis],
    experimental_spatial_concentration: ExperimentalSpatialConcentrationResult | None = None,
    experimental_abnormal_flow: ExperimentalAbnormalFlowResult | None = None,
) -> dict[str, Any]:
    """Merge core analysis results with optional experimental results.

    Creates a complete VideoAnalysisResult dictionary that includes the core
    YOLO analysis results and any available experimental results.

    Args:
        summary: Aggregated analysis summary from YOLO detections.
        frames: List of per-frame analysis results with detections.
        experimental_spatial_concentration: Optional spatial concentration result.
        experimental_abnormal_flow: Optional abnormal flow result.

    Returns:
        A dictionary suitable for storing as a job result and validating
        as a VideoAnalysisResult.
    """
    result = {
        "summary": summary.model_dump(mode="json"),
        "frames": [frame.model_dump(mode="json") for frame in frames],
    }

    if experimental_spatial_concentration is not None:
        result["experimental_spatial_concentration"] = (
            experimental_spatial_concentration.model_dump(mode="json")
        )
    else:
        result["experimental_spatial_concentration"] = None

    if experimental_abnormal_flow is not None:
        result["experimental_abnormal_flow"] = (
            experimental_abnormal_flow.model_dump(mode="json")
        )
    else:
        result["experimental_abnormal_flow"] = None

    return result


def create_not_requested_flow_result() -> "ExperimentalAbnormalFlowResult":
    """Create an ExperimentalAbnormalFlowResult with NOT_REQUESTED status.

    Used when the abnormal flow analysis is disabled or not applicable.
    """
    from app.video.schemas import ExperimentalAbnormalFlowResult, ExperimentalAnalysisStatus

    return ExperimentalAbnormalFlowResult(
        status=ExperimentalAnalysisStatus.NOT_REQUESTED,
        label="experimental_abnormal_flow",
        disclaimer=(
            "Experimental dense optical flow motion indicators only. "
            "Does not detect panic, stampede, emergencies, or abnormal crowd behaviour. "
            "Does not compensate for camera motion, lighting changes, occlusions, or low texture. "
            "Results are motion indicators, not behavioural classifications or risk scores."
        ),
    )


def create_insufficient_frames_flow_result() -> "ExperimentalAbnormalFlowResult":
    """Create an ExperimentalAbnormalFlowResult for insufficient frames.

    Used when the video cannot yield enough frames for optical flow analysis.
    """
    from app.video.schemas import (
        ExperimentalAbnormalFlowResult,
        ExperimentalAnalysisStatus,
    )

    return ExperimentalAbnormalFlowResult(
        status="insufficient_frames",
        label="experimental_abnormal_flow",
        disclaimer=(
            "Experimental dense optical flow motion indicators only. "
            "Does not detect panic, stampede, emergencies, or abnormal crowd behaviour. "
            "Does not compensate for camera motion, lighting changes, occlusions, or low texture. "
            "Results are motion indicators, not behavioural classifications or risk scores."
        ),
    )


def create_failed_flow_result(
    failure_code: "ExperimentalFailureCode",
    error_message: str,
    *,
    analysis_width: int | None = None,
    analysis_height: int | None = None,
) -> "ExperimentalAbnormalFlowResult":
    """Create an ExperimentalAbnormalFlowResult for a failed analysis.

    Args:
        failure_code: The specific failure code.
        error_message: Human-readable error message for the committee.
        analysis_width: Analysis width if available.
        analysis_height: Analysis height if available.

    Returns:
        An ExperimentalAbnormalFlowResult with FAILED status and diagnostic info.
    """
    from app.video.schemas import (
        ExperimentalAbnormalFlowResult,
        ExperimentalAnalysisStatus,
        ExperimentalFailureCode,
    )

    return ExperimentalAbnormalFlowResult(
        status=ExperimentalAnalysisStatus.FAILED,
        failure_code=failure_code,
        error_message=error_message,
        analysis_width=analysis_width,
        analysis_height=analysis_height,
        label="experimental_abnormal_flow",
        disclaimer=(
            "Experimental dense optical flow motion indicators only. "
            "Does not detect panic, stampede, emergencies, or abnormal crowd behaviour. "
            "Does not compensate for camera motion, lighting changes, occlusions, or low texture. "
            "Results are motion indicators, not behavioural classifications or risk scores."
        ),
    )


def build_flow_result_from_compute(
    flow_result: "ExperimentalAbnormalFlowResult",
) -> "ExperimentalAbnormalFlowResult":
    """Convert a compute_abnormal_flow result to a result suitable for merging.

    Args:
        flow_result: The result from compute_abnormal_flow().

    Returns:
        An ExperimentalAbnormalFlowResult suitable for merging.
    """
    # The compute_abnormal_flow function already returns a properly typed
    # ExperimentalAbnormalFlowResult with COMPLETED status and all fields populated.
    # We can return it directly since it's already a valid Pydantic model.
    return flow_result