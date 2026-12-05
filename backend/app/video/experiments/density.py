"""Experimental spatial concentration analysis module.

This module provides a lightweight, CPU-friendly relative spatial concentration
grid calculated from 2D person detection bounding boxes. It maps detections
into an N x M grid (default 16x16) based on bounding-box centres.

DISCLAIMER:
This module calculates relative spatial distribution across the 2D camera frame.
It DOES NOT calculate physical people-per-square-metre density, real-world
physical area, or total venue population.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from app.video.detectors.base import Detection
from app.video.schemas import (
    ExperimentalSpatialConcentrationResult,
    PersonDetection,
)

GRID_ROWS: int = 16
GRID_COLS: int = 16
EXPERIMENTAL_LABEL: str = "experimental_spatial_concentration"
EXPERIMENTAL_DISCLAIMER: str = (
    "Experimental relative spatial concentration indicator only. "
    "Calculates 2D image-space distribution from bounding-box centres; "
    "does not calculate physical people-per-square-metre density or venue population."
)


@dataclass(frozen=True)
class SpatialConcentrationGrid:
    """Result of experimental spatial concentration analysis on a single frame.

    Attributes:
        rows: Number of grid rows (vertical partitions).
        cols: Number of grid columns (horizontal partitions).
        counts: 2D list of shape [rows][cols] containing raw detection counts per cell.
        relative_concentration: 2D list of shape [rows][cols] normalized by total
            valid detections (sum of all cells equals approximately 1.0 if valid_detections > 0, else 0.0).
        peak_normalized: 2D list of shape [rows][cols] normalized by the maximum
            cell count (highest cell equals 1.0 if max_cell_count > 0, else 0.0).
        total_detections: Total count of input detection candidates received.
        valid_detections: Count of detections successfully assigned to a grid cell.
        out_of_bounds_detections: Count of detections whose centres fall outside frame bounds.
        invalid_detections: Count of malformed or non-numeric detections rejected.
        max_cell_count: Highest number of detections in any single grid cell.
        is_valid_dimension: Whether the provided frame dimensions were valid positive numbers.
        label: Identifier for this experimental feature.
        disclaimer: Explicit limitation notice.
    """

    rows: int
    cols: int
    counts: list[list[int]]
    relative_concentration: list[list[float]]
    peak_normalized: list[list[float]]
    total_detections: int
    valid_detections: int
    out_of_bounds_detections: int
    invalid_detections: int
    max_cell_count: int
    is_valid_dimension: bool
    label: str = EXPERIMENTAL_LABEL
    disclaimer: str = EXPERIMENTAL_DISCLAIMER

    def get_count(self, row: int, col: int) -> int:
        """Get the detection count for a specific cell."""
        if 0 <= row < self.rows and 0 <= col < self.cols:
            return self.counts[row][col]
        raise IndexError(f"Cell coordinates ({row}, {col}) out of range for grid {self.rows}x{self.cols}.")

    def get_relative_concentration(self, row: int, col: int) -> float:
        """Get the relative concentration value for a specific cell."""
        if 0 <= row < self.rows and 0 <= col < self.cols:
            return self.relative_concentration[row][col]
        raise IndexError(f"Cell coordinates ({row}, {col}) out of range for grid {self.rows}x{self.cols}.")

    def get_peak_normalized(self, row: int, col: int) -> float:
        """Get the peak-normalized value for a specific cell."""
        if 0 <= row < self.rows and 0 <= col < self.cols:
            return self.peak_normalized[row][col]
        raise IndexError(f"Cell coordinates ({row}, {col}) out of range for grid {self.rows}x{self.cols}.")

    def to_dict(self) -> dict[str, Any]:
        """Convert result to a JSON-serializable dictionary."""
        return {
            "label": self.label,
            "disclaimer": self.disclaimer,
            "rows": self.rows,
            "cols": self.cols,
            "counts": self.counts,
            "relative_concentration": self.relative_concentration,
            "peak_normalized": self.peak_normalized,
            "total_detections": self.total_detections,
            "valid_detections": self.valid_detections,
            "out_of_bounds_detections": self.out_of_bounds_detections,
            "invalid_detections": self.invalid_detections,
            "max_cell_count": self.max_cell_count,
            "is_valid_dimension": self.is_valid_dimension,
        }


def _is_valid_grid_dimension(value: Any) -> bool:
    """Validate grid dimension: positive integer only, rejecting booleans, floats, strings, zero, and negatives."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _extract_bounding_box(detection: Any) -> tuple[float, float, float, float] | None:
    """Extract and validate (x1, y1, x2, y2) coordinates from a detection candidate.

    Supports Detection instances, PersonDetection instances, dictionaries with
    string keys (`'x1', 'y1', 'x2', 'y2'`), sequences with at least 4 items, or
    objects with attribute access.

    Returns:
        A tuple of 4 finite floats (x1, y1, x2, y2) with x1 <= x2 and y1 <= y2,
        or None if coordinates are invalid, malformed, or inverted.
    """
    if detection is None:
        return None

    try:
        if isinstance(detection, (Detection, PersonDetection)):
            x1, y1, x2, y2 = detection.x1, detection.y1, detection.x2, detection.y2
        elif isinstance(detection, dict):
            if "x1" in detection and "y1" in detection and "x2" in detection and "y2" in detection:
                x1, y1, x2, y2 = detection["x1"], detection["y1"], detection["x2"], detection["y2"]
            else:
                return None
        elif isinstance(detection, (list, tuple)) and len(detection) >= 4:
            x1, y1, x2, y2 = detection[0], detection[1], detection[2], detection[3]
        elif hasattr(detection, "x1") and hasattr(detection, "y1") and hasattr(detection, "x2") and hasattr(detection, "y2"):
            x1, y1, x2, y2 = detection.x1, detection.y1, detection.x2, detection.y2
        else:
            return None
    except Exception:
        return None

    # Exclude booleans (which are subclasses of int in Python) and non-numeric types
    for val in (x1, y1, x2, y2):
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            return None
        if not math.isfinite(val):
            return None

    fx1, fy1, fx2, fy2 = float(x1), float(y1), float(x2), float(y2)
    # Reject inverted bounding boxes
    if fx1 > fx2 or fy1 > fy2:
        return None

    return fx1, fy1, fx2, fy2


def compute_spatial_concentration(
    detections: Any,
    frame_width: int | float,
    frame_height: int | float,
    *,
    grid_rows: int = GRID_ROWS,
    grid_cols: int = GRID_COLS,
) -> SpatialConcentrationGrid:
    """Compute relative spatial concentration on an N x M grid from bounding boxes.

    Args:
        detections: Iterable of detection candidates (e.g. YOLO Detection objects,
            PersonDetection models, dictionaries, tuples, or generators). Non-iterable
            inputs are handled safely without raising an exception.
        frame_width: Pixel width of the video frame (> 0).
        frame_height: Pixel height of the video frame (> 0).
        grid_rows: Number of horizontal slices (default: 16). Must be a positive integer.
        grid_cols: Number of vertical slices (default: 16). Must be a positive integer.

    Returns:
        SpatialConcentrationGrid containing cell counts, relative concentration,
        and peak-normalized distribution matrices.
    """
    rows = grid_rows if _is_valid_grid_dimension(grid_rows) else GRID_ROWS
    cols = grid_cols if _is_valid_grid_dimension(grid_cols) else GRID_COLS

    zero_counts = [[0 for _ in range(cols)] for _ in range(rows)]
    zero_floats = [[0.0 for _ in range(cols)] for _ in range(rows)]

    # Safely obtain an iterator for detections, consuming it only once
    try:
        iterator = iter(detections)
    except TypeError:
        iterator = None

    # Validate frame dimensions safely
    is_valid_dim = (
        isinstance(frame_width, (int, float))
        and not isinstance(frame_width, bool)
        and math.isfinite(frame_width)
        and frame_width > 0
        and isinstance(frame_height, (int, float))
        and not isinstance(frame_height, bool)
        and math.isfinite(frame_height)
        and frame_height > 0
    )

    if not is_valid_dim:
        total_detections = sum(1 for _ in iterator) if iterator is not None else 0
        return SpatialConcentrationGrid(
            rows=rows,
            cols=cols,
            counts=zero_counts,
            relative_concentration=zero_floats,
            peak_normalized=zero_floats,
            total_detections=total_detections,
            valid_detections=0,
            out_of_bounds_detections=0,
            invalid_detections=total_detections,
            max_cell_count=0,
            is_valid_dimension=False,
        )

    width = float(frame_width)
    height = float(frame_height)
    col_scale = cols / width
    row_scale = rows / height

    counts = [[0 for _ in range(cols)] for _ in range(rows)]
    total_count = 0
    valid_count = 0
    out_of_bounds_count = 0
    invalid_count = 0

    if iterator is not None:
        for detection in iterator:
            total_count += 1
            coords = _extract_bounding_box(detection)
            if coords is None:
                invalid_count += 1
                continue

            x1, y1, x2, y2 = coords
            cx = (x1 + x2) * 0.5
            cy = (y1 + y2) * 0.5

            # Check if bounding-box centre is outside image boundaries
            if cx < 0.0 or cx > width or cy < 0.0 or cy > height:
                out_of_bounds_count += 1
                continue

            # Map centre coordinate to grid index with safe boundary clamping
            col_idx = min(cols - 1, max(0, int(cx * col_scale)))
            row_idx = min(rows - 1, max(0, int(cy * row_scale)))

            counts[row_idx][col_idx] += 1
            valid_count += 1

    max_cell = max((max(row) for row in counts), default=0)

    # Compute normalized matrices
    if valid_count > 0:
        inv_valid = 1.0 / valid_count
        relative_concentration = [
            [round(cell * inv_valid, 6) for cell in row]
            for row in counts
        ]
    else:
        relative_concentration = [[0.0 for _ in range(cols)] for _ in range(rows)]

    if max_cell > 0:
        inv_max = 1.0 / max_cell
        peak_normalized = [
            [round(cell * inv_max, 6) for cell in row]
            for row in counts
        ]
    else:
        peak_normalized = [[0.0 for _ in range(cols)] for _ in range(rows)]

    return SpatialConcentrationGrid(
        rows=rows,
        cols=cols,
        counts=counts,
        relative_concentration=relative_concentration,
        peak_normalized=peak_normalized,
        total_detections=total_count,
        valid_detections=valid_count,
        out_of_bounds_detections=out_of_bounds_count,
        invalid_detections=invalid_count,
        max_cell_count=max_cell,
        is_valid_dimension=True,
    )


def aggregate_video_spatial_concentration(
    frame_grids: Iterable[SpatialConcentrationGrid | None] | None,
    *,
    grid_rows: int = GRID_ROWS,
    grid_cols: int = GRID_COLS,
) -> ExperimentalSpatialConcentrationResult:
    """Aggregate per-frame spatial concentration grids into a video-level 16x16 result.

    Averages the relative concentration maps of frames with valid dimensions and
    at least one valid detection. Excludes empty and invalid-dimension frames from
    the averaging denominator while preserving total sampled and populated frame counts.

    DISCLAIMER:
    This function computes relative 2D image-space spatial concentration. It DOES NOT
    calculate physical crowd density (people/m²), real-world physical area, or total venue population.

    Normalization Tolerance:
    Per-frame and aggregated relative concentrations are rounded to six decimal places (1e-6).
    Due to floating-point rounding across 256 cells, the sum of all cells in the aggregated
    relative matrix may deviate from 1.0 within an expected tolerance of +/- 0.0005.

    Args:
        frame_grids: Iterable of per-frame SpatialConcentrationGrid objects.
        grid_rows: Number of grid rows (default: 16). Positive integer.
        grid_cols: Number of grid columns (default: 16). Positive integer.

    Returns:
        ExperimentalSpatialConcentrationResult with averaged relative matrix and metadata.
    """
    rows = grid_rows if _is_valid_grid_dimension(grid_rows) else GRID_ROWS
    cols = grid_cols if _is_valid_grid_dimension(grid_cols) else GRID_COLS

    zero_matrix = [[0.0 for _ in range(cols)] for _ in range(rows)]

    if frame_grids is None:
        return ExperimentalSpatialConcentrationResult(
            label=EXPERIMENTAL_LABEL,
            disclaimer=EXPERIMENTAL_DISCLAIMER,
            relative_concentration=zero_matrix,
            peak_cell=None,
            total_frames_analyzed=0,
            frames_with_detections=0,
            frames_used_for_averaging=0,
        )

    try:
        iterator = iter(frame_grids)
    except TypeError:
        return ExperimentalSpatialConcentrationResult(
            label=EXPERIMENTAL_LABEL,
            disclaimer=EXPERIMENTAL_DISCLAIMER,
            relative_concentration=zero_matrix,
            peak_cell=None,
            total_frames_analyzed=0,
            frames_with_detections=0,
            frames_used_for_averaging=0,
        )

    total_frames = 0
    frames_with_detections = 0
    frames_used = 0

    accumulated_matrix = [[0.0 for _ in range(cols)] for _ in range(rows)]

    for grid in iterator:
        if not isinstance(grid, SpatialConcentrationGrid):
            continue

        total_frames += 1

        if grid.valid_detections > 0:
            frames_with_detections += 1

        # Only average frames that have valid dimensions and >= 1 valid detection
        if grid.is_valid_dimension and grid.valid_detections > 0:
            frames_used += 1
            # Add element-wise (handling matching or fallback grid dimensions)
            grid_r = min(rows, grid.rows)
            grid_c = min(cols, grid.cols)
            for r in range(grid_r):
                for c in range(grid_c):
                    accumulated_matrix[r][c] += grid.relative_concentration[r][c]

    if frames_used > 0:
        inv_frames = 1.0 / frames_used
        averaged_matrix = [
            [round(cell * inv_frames, 6) for cell in row]
            for row in accumulated_matrix
        ]

        # Identify peak cell coordinates (row, col) from the averaged matrix
        best_val = -1.0
        best_peak: tuple[int, int] | None = None
        for r in range(rows):
            for c in range(cols):
                val = averaged_matrix[r][c]
                if val > best_val and val > 0.0:
                    best_val = val
                    best_peak = (r, c)

        return ExperimentalSpatialConcentrationResult(
            label=EXPERIMENTAL_LABEL,
            disclaimer=EXPERIMENTAL_DISCLAIMER,
            relative_concentration=averaged_matrix,
            peak_cell=best_peak,
            total_frames_analyzed=total_frames,
            frames_with_detections=frames_with_detections,
            frames_used_for_averaging=frames_used,
        )

    return ExperimentalSpatialConcentrationResult(
        label=EXPERIMENTAL_LABEL,
        disclaimer=EXPERIMENTAL_DISCLAIMER,
        relative_concentration=zero_matrix,
        peak_cell=None,
        total_frames_analyzed=total_frames,
        frames_with_detections=frames_with_detections,
        frames_used_for_averaging=0,
    )
