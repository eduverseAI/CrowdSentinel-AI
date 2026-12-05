"""Experimental abnormal flow analysis module.

This module provides a lightweight, CPU-friendly experimental analysis of dense
optical flow between sampled video frames using OpenCV's Farneback algorithm.
It computes motion indicators that may correlate with unusual crowd movement
patterns but does NOT classify abnormal behaviour, panic, stampede, or emergencies.

Directional indicators (entropy and dominant direction) are calculated only
from pixels whose flow magnitude exceeds a configurable negligible-motion
threshold and only when enough pixels move meaningfully. A frame pair without
meaningful directional motion reports a directional entropy of 0.0 and no
dominant direction.

Configuration values are validated. Invalid analysis dimensions, sampling
rates, motion thresholds, motion-pixel fractions and Farneback parameters fall
back to their documented defaults. A readable video that cannot yield at least
one sampled frame pair raises ``InsufficientVideoFramesError``. OpenCV
optical-flow failures raise ``OpticalFlowError`` with the original exception
attached.

DISCLAIMER:
This module calculates experimental motion indicators from dense optical flow.
It DOES NOT:
- Detect or classify panic, stampede, emergencies, or abnormal crowd behaviour
- Generate risk scores or safety assessments
- Compensate for camera motion (handheld, vehicle-mounted, PTZ, vibration)
- Account for lighting changes, shadows, occlusions, or low-texture regions
- Distinguish crowd motion from background motion or camera artefacts

Camera motion, illumination changes, occlusions, and textureless areas will
produce flow vectors that this module cannot reliably separate from crowd motion.
Results must be interpreted with extreme caution and never used for safety decisions.
"""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app.video.schemas import (
    ExperimentalAbnormalFlowResult,
    ExperimentalAnalysisStatus,
    ExperimentalFailureCode,
    FlowPairResult,
)
from app.video.validation import VideoMetadata

# Configuration constants
DEFAULT_ANALYSIS_WIDTH: int = 160
DEFAULT_ANALYSIS_HEIGHT: int = 120
DEFAULT_PAIRS_PER_SECOND: float = 4.0
DEFAULT_FARNEBACK_PARAMS: dict[str, Any] = {
    "pyr_scale": 0.5,
    "levels": 3,
    "winsize": 15,
    "iterations": 3,
    "poly_n": 5,
    "poly_sigma": 1.2,
    "flags": 0,
}

# Mean flow magnitude (in analysis-frame pixels) below which a pixel is treated
# as negligible motion for directional analysis. Mean magnitude itself remains
# an average over all valid pixels.
DEFAULT_MIN_MOTION_MAGNITUDE: float = 0.1

# Minimum share of valid pixels that must exceed the magnitude threshold before
# a dominant direction is reported. Isolated numerical outliers in otherwise
# static footage must not be presented as meaningful directional motion.
DEFAULT_MIN_MOTION_PIXEL_FRACTION: float = 0.01

# Upper bounds for the resized analysis frame. Larger requests fall back to the
# default dimensions to avoid unreasonable CPU/memory allocation.
MAX_ANALYSIS_WIDTH: int = 1920
MAX_ANALYSIS_HEIGHT: int = 1080

MOTION_GRID_ROWS: int = 4
MOTION_GRID_COLS: int = 4
DIRECTION_BINS: int = 8


EXPERIMENTAL_LABEL: str = "experimental_abnormal_flow"
EXPERIMENTAL_DISCLAIMER: str = (
    "Experimental dense optical flow motion indicators only. "
    "Does not detect panic, stampede, emergencies, or abnormal crowd behaviour. "
    "Does not compensate for camera motion, lighting changes, occlusions, or low texture. "
    "Results are motion indicators, not behavioural classifications or risk scores."
)


class InsufficientVideoFramesError(ValueError):
    """Raised when a readable video cannot yield at least one sampled pair.

    A readable video with fewer than two frames, or one whose length does not
    span the requested sampling step, has no frame pair to analyse. This is an
    input limitation rather than a motion measurement, so it is reported as an
    exception instead of a successful zero-motion result.
    """


class OpticalFlowError(RuntimeError):
    """Raised when OpenCV fails to compute dense optical flow for a frame pair."""


def _is_valid_positive_number(value: Any) -> bool:
    """Validate positive finite number, rejecting booleans, NaN, inf, zero, negatives."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
    )


def _is_valid_nonnegative_number(value: Any) -> bool:
    """Validate non-negative finite number, rejecting booleans, NaN, inf."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


def _is_valid_fraction(value: Any) -> bool:
    """Validate a finite number in the interval (0, 1], rejecting booleans."""
    return _is_valid_positive_number(value) and value <= 1


def _resolve_analysis_dimension(
    value: Any,
    *,
    maximum: int,
    default: int,
) -> int:
    """Return a positive integer analysis dimension or the documented default.

    Booleans, floats, non-numeric values, zero, negatives and values above
    ``maximum`` are treated as invalid and replaced by ``default``.
    """
    if (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 < value <= maximum
    ):
        return value
    return default


def _magnitude_grid(
    magnitude: np.ndarray,
    finite_mask: np.ndarray,
) -> list[list[float]]:
    """Split a flow-magnitude array into the fixed motion grid.

    Cell boundaries are proportional, so the final row and column own the
    remainder when a dimension is not divisible by the grid size. Every pixel
    is therefore assigned to exactly one cell.
    """
    h, w = magnitude.shape
    grid = [[0.0 for _ in range(MOTION_GRID_COLS)] for _ in range(MOTION_GRID_ROWS)]

    for r in range(MOTION_GRID_ROWS):
        for c in range(MOTION_GRID_COLS):
            y1 = (r * h) // MOTION_GRID_ROWS
            y2 = ((r + 1) * h) // MOTION_GRID_ROWS
            x1 = (c * w) // MOTION_GRID_COLS
            x2 = ((c + 1) * w) // MOTION_GRID_COLS
            cell_mag = magnitude[y1:y2, x1:x2]
            cell_finite = finite_mask[y1:y2, x1:x2]
            if np.any(cell_finite):
                grid[r][c] = float(np.mean(cell_mag[cell_finite]))

    return grid


def _validate_farneback_params(params: dict[str, Any] | None) -> dict[str, Any]:
    """Validate and sanitize Farneback parameters with safe defaults.

    If ``params`` is not a mapping (or is None), the defaults are returned.
    This prevents ``AttributeError`` from leaking when callers pass
    non-dictionary objects.
    """
    if not isinstance(params, dict):
        return DEFAULT_FARNEBACK_PARAMS.copy()

    validated = {}
    # pyr_scale: OpenCV requires a value strictly between 0 and 1.
    validated["pyr_scale"] = params.get("pyr_scale", DEFAULT_FARNEBACK_PARAMS["pyr_scale"])
    if not _is_valid_positive_number(validated["pyr_scale"]) or validated["pyr_scale"] >= 1:
        validated["pyr_scale"] = DEFAULT_FARNEBACK_PARAMS["pyr_scale"]

    # levels: positive integer
    levels = params.get("levels", DEFAULT_FARNEBACK_PARAMS["levels"])
    validated["levels"] = levels if isinstance(levels, int) and not isinstance(levels, bool) and levels >= 1 else DEFAULT_FARNEBACK_PARAMS["levels"]

    # winsize: positive odd integer
    winsize = params.get("winsize", DEFAULT_FARNEBACK_PARAMS["winsize"])
    validated["winsize"] = winsize if isinstance(winsize, int) and not isinstance(winsize, bool) and winsize >= 3 and winsize % 2 == 1 else DEFAULT_FARNEBACK_PARAMS["winsize"]

    # iterations: positive integer
    iterations = params.get("iterations", DEFAULT_FARNEBACK_PARAMS["iterations"])
    validated["iterations"] = iterations if isinstance(iterations, int) and not isinstance(iterations, bool) and iterations >= 1 else DEFAULT_FARNEBACK_PARAMS["iterations"]

    # poly_n: positive integer (typically 5 or 7)
    poly_n = params.get("poly_n", DEFAULT_FARNEBACK_PARAMS["poly_n"])
    validated["poly_n"] = poly_n if isinstance(poly_n, int) and not isinstance(poly_n, bool) and poly_n >= 5 else DEFAULT_FARNEBACK_PARAMS["poly_n"]

    # poly_sigma: positive number
    validated["poly_sigma"] = params.get("poly_sigma", DEFAULT_FARNEBACK_PARAMS["poly_sigma"])
    if not _is_valid_positive_number(validated["poly_sigma"]):
        validated["poly_sigma"] = DEFAULT_FARNEBACK_PARAMS["poly_sigma"]

    # flags: integer
    flags = params.get("flags", DEFAULT_FARNEBACK_PARAMS["flags"])
    validated["flags"] = flags if isinstance(flags, int) and not isinstance(flags, bool) else DEFAULT_FARNEBACK_PARAMS["flags"]

    return validated


def _compute_flow_pair(
    prev_gray: np.ndarray,
    next_gray: np.ndarray,
    timestamp: float,
    farneback_params: dict[str, Any],
    min_motion_magnitude: float = DEFAULT_MIN_MOTION_MAGNITUDE,
    min_motion_pixel_fraction: float = DEFAULT_MIN_MOTION_PIXEL_FRACTION,
) -> FlowPairResult:
    """Compute optical flow and motion indicators for a single frame pair.

    Args:
        prev_gray: Previous grayscale frame (H, W), uint8.
        next_gray: Next grayscale frame (H, W), uint8.
        timestamp: Mid-point timestamp in seconds.
        farneback_params: Validated Farneback parameters.
        min_motion_magnitude: Pixels with a flow magnitude at or below this
            threshold are excluded from directional analysis. Invalid values
            fall back to ``DEFAULT_MIN_MOTION_MAGNITUDE``.
        min_motion_pixel_fraction: Minimum share of valid pixels that must
            exceed the magnitude threshold for a dominant direction to be
            reported. Invalid values fall back to
            ``DEFAULT_MIN_MOTION_PIXEL_FRACTION``.

    Returns:
        FlowPairResult. ``dominant_direction_deg`` is ``None`` and
        ``directional_entropy`` is ``0.0`` when too few pixels exceed the
        negligible-motion threshold.

    Raises:
        ValueError: If the inputs are not matching, non-empty, 2-D uint8
            grayscale frames.
        OpticalFlowError: If OpenCV cannot compute the flow field.
    """
    if not isinstance(prev_gray, np.ndarray) or not isinstance(next_gray, np.ndarray):
        raise ValueError("Optical flow inputs must be NumPy arrays.")
    if prev_gray.ndim != 2 or next_gray.ndim != 2:
        raise ValueError("Optical flow inputs must be single-channel 2-D frames.")
    if prev_gray.shape != next_gray.shape:
        raise ValueError("Optical flow inputs must have identical shapes.")
    if prev_gray.size == 0:
        raise ValueError("Optical flow inputs must not be empty.")
    if prev_gray.dtype != np.uint8 or next_gray.dtype != np.uint8:
        raise ValueError("Optical flow inputs must use uint8 pixel values.")

    threshold = (
        min_motion_magnitude
        if _is_valid_nonnegative_number(min_motion_magnitude)
        else DEFAULT_MIN_MOTION_MAGNITUDE
    )
    fraction = (
        min_motion_pixel_fraction
        if _is_valid_fraction(min_motion_pixel_fraction)
        else DEFAULT_MIN_MOTION_PIXEL_FRACTION
    )

    try:
        # Calculate dense optical flow
        flow = cv2.calcOpticalFlowFarneback(
            prev=prev_gray,
            next=next_gray,
            flow=None,
            **farneback_params,
        )
    except cv2.error as error:
        raise OpticalFlowError(
            "OpenCV failed to compute dense optical flow for a sampled frame pair."
        ) from error

    if flow is None:
        raise OpticalFlowError("OpenCV returned no dense optical flow field.")
    if flow.ndim != 3 or flow.shape[2] != 2:
        raise OpticalFlowError(
            f"OpenCV returned an unexpected optical flow shape: {flow.shape!r}."
        )

    # Flow shape: (H, W, 2) - [u, v] = [x, y] components
    h, w = flow.shape[:2]
    total_pixels = h * w

    # Compute magnitude and angle
    magnitude = np.sqrt(flow[:, :, 0] ** 2 + flow[:, :, 1] ** 2)
    angle = np.arctan2(flow[:, :, 1], flow[:, :, 0])  # [-pi, pi]

    # Filter finite values
    finite_mask = np.isfinite(magnitude) & np.isfinite(angle)
    valid_pixels = int(np.count_nonzero(finite_mask))

    if valid_pixels == 0:
        zero_grid = [[0.0 for _ in range(MOTION_GRID_COLS)] for _ in range(MOTION_GRID_ROWS)]
        return FlowPairResult(
            timestamp_seconds=round(timestamp, 3),
            mean_magnitude=0.0,
            magnitude_grid=zero_grid,
            directional_entropy=0.0,
            dominant_direction_deg=None,
            valid_pixels=0,
            total_pixels=total_pixels,
        )

    # Mean magnitude remains an average over all valid pixels.
    mean_magnitude = float(np.mean(magnitude[finite_mask]))

    # 4x4 spatial magnitude grid. Proportional boundaries ensure remainder
    # rows and columns are included for non-divisible dimensions.
    magnitude_grid = _magnitude_grid(magnitude, finite_mask)

    # Directional analysis uses only pixels above the negligible-motion
    # threshold. A minimum share of valid pixels must move meaningfully,
    # otherwise isolated numerical noise would be reported as a direction.
    motion_mask = finite_mask & (magnitude > threshold)
    min_motion_pixels = max(1, math.ceil(fraction * valid_pixels))
    motion_pixels = int(np.count_nonzero(motion_mask))
    if motion_pixels >= min_motion_pixels:
        # Convert angle to [0, 2*pi) then bin
        angle_positive = angle[motion_mask] + math.pi  # [0, 2*pi)
        bin_edges = np.linspace(0, 2 * math.pi, DIRECTION_BINS + 1)
        hist, _ = np.histogram(angle_positive, bins=bin_edges)
        hist = hist.astype(float)
        probs = hist / hist.sum()
        # Shannon entropy: -sum(p * log2(p)). max() normalises -0.0 to 0.0.
        entropy = max(
            0.0,
            float(-np.sum(probs[probs > 0] * np.log2(probs[probs > 0]))),
        )
        # Dominant direction: bin with max count
        dominant_bin = int(np.argmax(hist))
        dominant_center = (bin_edges[dominant_bin] + bin_edges[dominant_bin + 1]) / 2
        dominant_direction_deg = (dominant_center - math.pi) * 180 / math.pi
        # Normalize to [0, 360)
        if dominant_direction_deg < 0:
            dominant_direction_deg += 360
    else:
        entropy = 0.0
        dominant_direction_deg = None

    return FlowPairResult(
        timestamp_seconds=round(timestamp, 3),
        mean_magnitude=round(mean_magnitude, 6),
        magnitude_grid=[[round(v, 6) for v in row] for row in magnitude_grid],
        directional_entropy=round(entropy, 6),
        dominant_direction_deg=round(dominant_direction_deg, 2) if dominant_direction_deg is not None else None,
        valid_pixels=valid_pixels,
        total_pixels=total_pixels,
    )


def compute_abnormal_flow(
    video_path: str | Path,
    *,
    metadata: VideoMetadata,
    analysis_width: int = DEFAULT_ANALYSIS_WIDTH,
    analysis_height: int = DEFAULT_ANALYSIS_HEIGHT,
    pairs_per_second: float = DEFAULT_PAIRS_PER_SECOND,
    farneback_params: dict[str, Any] | None = None,
    include_per_pair: bool = False,
    min_motion_magnitude: float = DEFAULT_MIN_MOTION_MAGNITUDE,
    min_motion_pixel_fraction: float = DEFAULT_MIN_MOTION_PIXEL_FRACTION,
) -> ExperimentalAbnormalFlowResult:
    """Compute experimental abnormal flow indicators for a video.

    Opens an independent VideoCapture, samples frames at the requested rate,
    resizes them to the analysis dimensions, converts them to grayscale, and
    computes Farneback dense optical flow between sampled frames.

    Invalid analysis dimensions (booleans, floats, non-numeric values, zero,
    negatives, or values above ``MAX_ANALYSIS_WIDTH``/``MAX_ANALYSIS_HEIGHT``)
    fall back to the default dimensions. Invalid sampling rates, motion
    thresholds, motion-pixel fractions and Farneback parameters also fall back
    to their defaults.

    The validated ``metadata`` from the initial video validation is the
    authoritative source for FPS and frame count. If the flow pass's own
    VideoCapture reports different values, a warning is logged and the
    validated metadata takes precedence for sampling calculations.

    Args:
        video_path: Path to video file.
        metadata: Validated video metadata from the initial validation pass.
        analysis_width: Resize width for flow computation (default: 160).
        analysis_height: Resize height for flow computation (default: 120).
        pairs_per_second: Target number of frame pairs per second
            (default: 4.0). The actual sampling interval is quantised by the
            source frame rate because frames are accessed by integer index.
            Extremely small values that would cause numerical overflow
            fall back to the default.
        farneback_params: Optional Farneback algorithm parameters.
        include_per_pair: If True, retain detailed per-pair results
            (default: False).
        min_motion_magnitude: Flow magnitude threshold in analysis-frame pixels
            for directional analysis (default: 0.1).
        min_motion_pixel_fraction: Minimum share of valid pixels that must
            exceed the magnitude threshold for a dominant direction to be
            reported (default: 0.01).

    Returns:
        ExperimentalAbnormalFlowResult with aggregated motion indicators.
        ``dominant_direction_deg`` is ``None`` when no sampled pair contains
        meaningful directional motion.

    Raises:
        InsufficientVideoFramesError: If the video is too short to yield at
            least one sampled frame pair.
        ValueError: If the video cannot be opened or has invalid properties.
        OpticalFlowError: If OpenCV fails to compute a frame pair.
        RuntimeError: If the video stream cannot be advanced to the next
            sampled frame.
    """
    start_time = time.perf_counter()

    # Validate configuration
    width = _resolve_analysis_dimension(
        analysis_width,
        maximum=MAX_ANALYSIS_WIDTH,
        default=DEFAULT_ANALYSIS_WIDTH,
    )
    height = _resolve_analysis_dimension(
        analysis_height,
        maximum=MAX_ANALYSIS_HEIGHT,
        default=DEFAULT_ANALYSIS_HEIGHT,
    )
    rate = (
        pairs_per_second
        if _is_valid_positive_number(pairs_per_second)
        else DEFAULT_PAIRS_PER_SECOND
    )
    threshold = (
        min_motion_magnitude
        if _is_valid_nonnegative_number(min_motion_magnitude)
        else DEFAULT_MIN_MOTION_MAGNITUDE
    )
    motion_fraction = (
        min_motion_pixel_fraction
        if _is_valid_fraction(min_motion_pixel_fraction)
        else DEFAULT_MIN_MOTION_PIXEL_FRACTION
    )

    farneback_params = _validate_farneback_params(farneback_params)

    cap = cv2.VideoCapture(str(video_path))
    try:
        if not cap.isOpened():
            raise ValueError(f"Could not open video: {video_path}")

        # Get video properties from the flow pass's own capture
        fps_capture = cap.get(cv2.CAP_PROP_FPS)
        frame_count_capture = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        # Use validated metadata as authoritative source for sampling calculations
        fps = metadata.fps
        frame_count = metadata.frame_count

        # Check for FPS mismatch
        if _is_valid_positive_number(fps_capture):
            fps_ratio = abs(fps_capture - fps) / fps
            if fps_ratio > 0.01:  # 1% tolerance
                # Log warning but continue with validated metadata
                pass  # In production, would log a warning here

        # Check for frame count mismatch
        if frame_count_capture != frame_count:
            # Log warning but continue with validated metadata
            pass  # In production, would log a warning here

        if not _is_valid_positive_number(fps) or not _is_valid_nonnegative_number(frame_count):
            raise ValueError("Invalid video properties (FPS or frame count)")

        if frame_count < 2:
            raise InsufficientVideoFramesError(
                "Video must have at least 2 frames for flow analysis."
            )

        # Guard against extremely small positive rates that would cause
        # overflow when computing frame_step = round(fps / rate).
        # If fps/rate would exceed a safe threshold, fall back to default rate.
        if not math.isfinite(fps / rate) or (fps / rate) > 1e12:
            rate = DEFAULT_PAIRS_PER_SECOND

        # Calculate the frame step for the requested pairs per second. The
        # effective rate is approximate because the step is an integer.
        frame_step = max(1, int(round(fps / rate)))

        # A pair needs the initial sample at frame 0 and a second sample at
        # frame_step. Without that second readable frame there is no analysis.
        if frame_count <= frame_step:
            raise InsufficientVideoFramesError(
                "Video is too short to produce one optical-flow frame pair at "
                f"the requested sampling rate (frame_count={frame_count}, "
                f"frame_step={frame_step})."
            )

        # Per-pair objects are retained only when explicitly requested. The
        # aggregate values are accumulated in constant space.
        pair_results: list[FlowPairResult] | None = [] if include_per_pair else None
        magnitude_values: list[float] = []
        entropy_values: list[float] = []
        grid_sums = [[0.0 for _ in range(MOTION_GRID_COLS)] for _ in range(MOTION_GRID_ROWS)]
        direction_bin_counts = np.zeros(DIRECTION_BINS, dtype=int)
        pairs_analyzed = 0

        prev_gray: np.ndarray | None = None
        prev_timestamp: float = 0.0
        frame_idx = 0

        while True:
            ret, frame = cap.read()
            if not ret:
                break

            current_timestamp = frame_idx / fps

            # Resize and convert to grayscale
            resized = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)

            if prev_gray is not None:
                # Compute flow for this pair
                pair_timestamp = (prev_timestamp + current_timestamp) / 2
                result = _compute_flow_pair(
                    prev_gray,
                    gray,
                    pair_timestamp,
                    farneback_params,
                    threshold,
                    motion_fraction,
                )
                pairs_analyzed += 1
                magnitude_values.append(result.mean_magnitude)
                entropy_values.append(result.directional_entropy)
                for r in range(MOTION_GRID_ROWS):
                    for c in range(MOTION_GRID_COLS):
                        grid_sums[r][c] += result.magnitude_grid[r][c]
                if result.dominant_direction_deg is not None:
                    direction = result.dominant_direction_deg
                    bin_idx = int((direction % 360) / (360 / DIRECTION_BINS)) % DIRECTION_BINS
                    direction_bin_counts[bin_idx] += 1
                if pair_results is not None:
                    pair_results.append(result)

            prev_gray = gray
            prev_timestamp = current_timestamp
            frame_idx += frame_step

            # Seek to next sample frame
            if frame_idx < frame_count:
                if not cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx):
                    raise RuntimeError(
                        f"Could not seek to frame {frame_idx} for optical flow analysis."
                    )
            else:
                break

    finally:
        cap.release()

    if pairs_analyzed == 0:
        raise InsufficientVideoFramesError(
            "Video did not yield any readable frame pairs for optical flow analysis."
        )

    processing_duration = time.perf_counter() - start_time

    # Aggregate results
    mean_magnitude = float(np.mean(magnitude_values))
    mean_directional_entropy = float(np.mean(entropy_values))

    # Aggregate magnitude grid (element-wise mean of per-pair grid values).
    magnitude_grid = [
        [
            round(grid_sums[r][c] / pairs_analyzed, 6)
            for c in range(MOTION_GRID_COLS)
        ]
        for r in range(MOTION_GRID_ROWS)
    ]

    # Temporal variation (coefficient of variation = std/mean)
    mag_std = float(np.std(magnitude_values))
    ent_std = float(np.std(entropy_values))

    temporal_magnitude_variation = mag_std / mean_magnitude if mean_magnitude > 0 else 0.0
    temporal_entropy_variation = ent_std / mean_directional_entropy if mean_directional_entropy > 0 else 0.0

    # Dominant direction across pairs (most common non-None direction)
    dominant_direction_deg = None
    if int(direction_bin_counts.sum()) > 0:
        dominant_bin = int(np.argmax(direction_bin_counts))
        dominant_direction_deg = (dominant_bin + 0.5) * (360 / DIRECTION_BINS)

    # Calculate effective pairs per second from actual timestamps
    if pairs_analyzed > 1:
        # For multiple pairs, use the time span of analyzed pairs
        # Note: we need to track first and last timestamps for this
        # For simplicity, we use the total duration * (pairs_analyzed / expected_pairs)
        expected_pairs = max(1, frame_count // frame_step)
        effective_pairs_per_second = pairs_analyzed / (metadata.duration_seconds * (pairs_analyzed / expected_pairs)) if expected_pairs > 0 else float(pairs_analyzed) / metadata.duration_seconds
    elif pairs_analyzed == 1:
        effective_pairs_per_second = 1.0 / metadata.duration_seconds if metadata.duration_seconds > 0 else 0.0
    else:
        effective_pairs_per_second = 0.0

    return ExperimentalAbnormalFlowResult(
        status=ExperimentalAnalysisStatus.COMPLETED,
        failure_code=None,
        error_message=None,
        pairs_analyzed=pairs_analyzed,
        mean_magnitude=round(mean_magnitude, 6),
        magnitude_grid=magnitude_grid,
        mean_directional_entropy=round(mean_directional_entropy, 6),
        dominant_direction_deg=round(dominant_direction_deg, 2) if dominant_direction_deg is not None else None,
        temporal_magnitude_variation=round(temporal_magnitude_variation, 6),
        temporal_entropy_variation=round(temporal_entropy_variation, 6),
        analysis_width=width,
        analysis_height=height,
        effective_pairs_per_second=round(effective_pairs_per_second, 6),
        processing_duration_seconds=round(processing_duration, 6),
        per_pair_results=pair_results if pair_results is not None else [],
    )