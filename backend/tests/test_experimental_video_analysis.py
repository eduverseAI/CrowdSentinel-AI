"""Unit and synthetic benchmark tests for experimental spatial concentration analysis."""

import math
import time
import unittest

from app.video.detectors.base import Detection
from app.video.experiments.density import (
    EXPERIMENTAL_DISCLAIMER,
    EXPERIMENTAL_LABEL,
    GRID_COLS,
    GRID_ROWS,
    SpatialConcentrationGrid,
    aggregate_video_spatial_concentration,
    compute_spatial_concentration,
)
from app.video.schemas import PersonDetection


class SpatialConcentrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.frame_width = 640
        self.frame_height = 480

    def test_empty_detections_returns_zeroed_grid(self) -> None:
        result = compute_spatial_concentration([], self.frame_width, self.frame_height)
        self.assertIsInstance(result, SpatialConcentrationGrid)
        self.assertEqual(result.rows, 16)
        self.assertEqual(result.cols, 16)
        self.assertEqual(result.total_detections, 0)
        self.assertEqual(result.valid_detections, 0)
        self.assertEqual(result.out_of_bounds_detections, 0)
        self.assertEqual(result.invalid_detections, 0)
        self.assertEqual(result.max_cell_count, 0)
        self.assertTrue(result.is_valid_dimension)

        for row in range(16):
            for col in range(16):
                self.assertEqual(result.get_count(row, col), 0)
                self.assertEqual(result.get_relative_concentration(row, col), 0.0)
                self.assertEqual(result.get_peak_normalized(row, col), 0.0)

    def test_single_detection_placement(self) -> None:
        # Width=640, each col is 40px wide. Height=480, each row is 30px high.
        # Box center: (60, 45) -> col = 60/40 = 1, row = 45/30 = 1
        detection = Detection(x1=50, y1=30, x2=70, y2=60, confidence=0.9)
        result = compute_spatial_concentration([detection], self.frame_width, self.frame_height)

        self.assertEqual(result.valid_detections, 1)
        self.assertEqual(result.total_detections, 1)
        self.assertEqual(result.max_cell_count, 1)
        self.assertEqual(result.get_count(1, 1), 1)
        self.assertEqual(result.get_relative_concentration(1, 1), 1.0)
        self.assertEqual(result.get_peak_normalized(1, 1), 1.0)

        total_sum = sum(sum(row) for row in result.counts)
        self.assertEqual(total_sum, 1)

    def test_multiple_detections_in_same_cell(self) -> None:
        # All centers around (20, 15) -> cell (row=0, col=0)
        detections = [
            Detection(x1=10, y1=5, x2=30, y2=25, confidence=0.85),
            Detection(x1=15, y1=10, x2=25, y2=20, confidence=0.90),
            Detection(x1=5, y1=0, x2=35, y2=30, confidence=0.75),
        ]
        result = compute_spatial_concentration(detections, self.frame_width, self.frame_height)

        self.assertEqual(result.valid_detections, 3)
        self.assertEqual(result.max_cell_count, 3)
        self.assertEqual(result.get_count(0, 0), 3)
        self.assertEqual(result.get_relative_concentration(0, 0), 1.0)
        self.assertEqual(result.get_peak_normalized(0, 0), 1.0)

    def test_detections_distributed_across_different_cells(self) -> None:
        # Col width = 40, Row height = 30
        detections = [
            Detection(x1=10, y1=5, x2=30, y2=25, confidence=0.8),
            Detection(x1=610, y1=5, x2=630, y2=25, confidence=0.8),
            Detection(x1=10, y1=455, x2=30, y2=475, confidence=0.8),
            Detection(x1=610, y1=455, x2=630, y2=475, confidence=0.8),
        ]
        result = compute_spatial_concentration(detections, self.frame_width, self.frame_height)

        self.assertEqual(result.valid_detections, 4)
        self.assertEqual(result.get_count(0, 0), 1)
        self.assertEqual(result.get_count(0, 15), 1)
        self.assertEqual(result.get_count(15, 0), 1)
        self.assertEqual(result.get_count(15, 15), 1)

        for row, col in [(0, 0), (0, 15), (15, 0), (15, 15)]:
            self.assertAlmostEqual(result.get_relative_concentration(row, col), 0.25)
            self.assertAlmostEqual(result.get_peak_normalized(row, col), 1.0)

        total_rel = sum(sum(row) for row in result.relative_concentration)
        self.assertAlmostEqual(total_rel, 1.0, places=5)

    def test_boundary_coordinates_clamp_safely(self) -> None:
        corner_top_left = Detection(x1=0, y1=0, x2=0, y2=0, confidence=0.9)
        corner_bottom_right = Detection(x1=640, y1=480, x2=640, y2=480, confidence=0.9)
        corner_top_right = Detection(x1=640, y1=0, x2=640, y2=0, confidence=0.9)
        corner_bottom_left = Detection(x1=0, y1=480, x2=0, y2=480, confidence=0.9)

        result = compute_spatial_concentration(
            [corner_top_left, corner_bottom_right, corner_top_right, corner_bottom_left],
            self.frame_width,
            self.frame_height,
        )

        self.assertEqual(result.valid_detections, 4)
        self.assertEqual(result.out_of_bounds_detections, 0)
        self.assertEqual(result.get_count(0, 0), 1)
        self.assertEqual(result.get_count(15, 15), 1)
        self.assertEqual(result.get_count(0, 15), 1)
        self.assertEqual(result.get_count(15, 0), 1)

    def test_invalid_frame_dimensions(self) -> None:
        detection = Detection(x1=10, y1=10, x2=20, y2=20, confidence=0.9)
        invalid_dimensions = [
            (0, 480),
            (640, 0),
            (-640, 480),
            (640, -480),
            (float("nan"), 480),
            (640, float("inf")),
            ("640", 480),
            (True, 480),
        ]

        for width, height in invalid_dimensions:
            with self.subTest(width=width, height=height):
                result = compute_spatial_concentration([detection], width, height)  # type: ignore[arg-type]
                self.assertFalse(result.is_valid_dimension)
                self.assertEqual(result.valid_detections, 0)
                self.assertEqual(result.total_detections, 1)
                self.assertEqual(result.invalid_detections, 1)
                self.assertEqual(result.max_cell_count, 0)
                self.assertEqual(len(result.counts), 16)
                self.assertEqual(len(result.counts[0]), 16)

    def test_invalid_and_out_of_frame_bounding_boxes(self) -> None:
        detections = [
            {"x1": 100, "y1": 50, "x2": 50, "y2": 80},
            {"x1": 50, "y1": 100, "x2": 80, "y2": 50},
            {"x1": float("nan"), "y1": 10, "x2": 30, "y2": 40},
            {"x1": True, "y1": False, "x2": True, "y2": False},
            {"x1": 10, "y1": 20},
            "invalid_detection",
            None,
            Detection(x1=-100, y1=-100, x2=-50, y2=-50, confidence=0.5),
            Detection(x1=700, y1=500, x2=750, y2=550, confidence=0.5),
            Detection(x1=100, y1=100, x2=140, y2=160, confidence=0.8),
        ]

        result = compute_spatial_concentration(detections, self.frame_width, self.frame_height)
        self.assertEqual(result.total_detections, 10)
        self.assertEqual(result.invalid_detections, 7)
        self.assertEqual(result.out_of_bounds_detections, 2)
        self.assertEqual(result.valid_detections, 1)

    def test_normalization_behaviour_with_skewed_distribution(self) -> None:
        detections = [
            Detection(x1=50, y1=35, x2=70, y2=55, confidence=0.8),
            Detection(x1=55, y1=40, x2=65, y2=50, confidence=0.8),
            Detection(x1=52, y1=38, x2=68, y2=52, confidence=0.8),
            Detection(x1=90, y1=65, x2=110, y2=85, confidence=0.8),
        ]
        result = compute_spatial_concentration(detections, self.frame_width, self.frame_height)

        self.assertEqual(result.valid_detections, 4)
        self.assertEqual(result.max_cell_count, 3)

        self.assertAlmostEqual(result.get_relative_concentration(1, 1), 0.75)
        self.assertAlmostEqual(result.get_peak_normalized(1, 1), 1.0)
        self.assertAlmostEqual(result.get_relative_concentration(2, 2), 0.25)
        self.assertAlmostEqual(result.get_peak_normalized(2, 2), 1.0 / 3.0, places=5)

    def test_relative_concentration_sum_tolerance(self) -> None:
        # When valid detections divide with recurring decimals (e.g. 7 detections across 7 cells)
        detections = [
            Detection(x1=i * 40, y1=i * 30, x2=i * 40 + 20, y2=i * 30 + 20, confidence=0.8)
            for i in range(7)
        ]
        result = compute_spatial_concentration(detections, self.frame_width, self.frame_height)
        self.assertEqual(result.valid_detections, 7)
        total_sum = sum(sum(row) for row in result.relative_concentration)
        # Rounded to 6 decimals, sum must be approximately 1.0 within 1e-4 tolerance
        self.assertAlmostEqual(total_sum, 1.0, places=4)

    def test_grid_dimension_hardening(self) -> None:
        detection = Detection(x1=50, y1=30, x2=70, y2=60, confidence=0.9)

        # 1. Booleans must be rejected and fall back to defaults (16x16)
        res_bool = compute_spatial_concentration(
            [detection], self.frame_width, self.frame_height, grid_rows=True, grid_cols=False  # type: ignore[arg-type]
        )
        self.assertEqual(res_bool.rows, 16)
        self.assertEqual(res_bool.cols, 16)
        self.assertEqual(len(res_bool.counts), 16)
        self.assertEqual(len(res_bool.counts[0]), 16)

        # 2. Fractional floats (including integral floats) must fall back to defaults
        res_float = compute_spatial_concentration(
            [detection], self.frame_width, self.frame_height, grid_rows=16.0, grid_cols=8.5  # type: ignore[arg-type]
        )
        self.assertEqual(res_float.rows, 16)
        self.assertEqual(res_float.cols, 16)

        # 3. Non-numeric strings, zero, and negatives must fall back to defaults
        invalid_params = [(0, 16), (-4, -4), ("16", "16"), (None, None)]
        for r, c in invalid_params:
            with self.subTest(r=r, c=c):
                res = compute_spatial_concentration(
                    [detection], self.frame_width, self.frame_height, grid_rows=r, grid_cols=c  # type: ignore[arg-type]
                )
                self.assertEqual(res.rows, 16)
                self.assertEqual(res.cols, 16)

        # 4. Valid positive integers are respected
        res_custom = compute_spatial_concentration(
            [detection], self.frame_width, self.frame_height, grid_rows=8, grid_cols=10
        )
        self.assertEqual(res_custom.rows, 8)
        self.assertEqual(res_custom.cols, 10)
        self.assertEqual(len(res_custom.counts), 8)
        self.assertEqual(len(res_custom.counts[0]), 10)

    def test_generator_input_consumed_once(self) -> None:
        def detection_generator():
            yield Detection(x1=50, y1=30, x2=70, y2=60, confidence=0.9)
            yield Detection(x1=100, y1=80, x2=120, y2=110, confidence=0.85)

        gen = detection_generator()
        result = compute_spatial_concentration(gen, self.frame_width, self.frame_height)
        self.assertEqual(result.total_detections, 2)
        self.assertEqual(result.valid_detections, 2)
        self.assertEqual(result.invalid_detections, 0)
        self.assertEqual(result.out_of_bounds_detections, 0)
        # Verify generator was consumed once and is now exhausted
        self.assertEqual(list(gen), [])

    def test_generator_input_with_invalid_and_out_of_bounds_boxes(self) -> None:
        def mixed_generator():
            yield Detection(x1=50, y1=30, x2=70, y2=60, confidence=0.9)  # valid
            yield {"x1": 100, "y1": 50, "x2": 50, "y2": 80}  # invalid inverted
            yield Detection(x1=-100, y1=-100, x2=-50, y2=-50, confidence=0.5)  # out of bounds
            yield None  # invalid

        gen = mixed_generator()
        result = compute_spatial_concentration(gen, self.frame_width, self.frame_height)
        self.assertEqual(result.total_detections, 4)
        self.assertEqual(result.valid_detections, 1)
        self.assertEqual(result.invalid_detections, 2)
        self.assertEqual(result.out_of_bounds_detections, 1)

    def test_non_iterable_input_handled_safely(self) -> None:
        non_iterables = [12345, None, object(), 3.14, True]
        for item in non_iterables:
            with self.subTest(item=item):
                result = compute_spatial_concentration(item, self.frame_width, self.frame_height)
                self.assertEqual(result.total_detections, 0)
                self.assertEqual(result.valid_detections, 0)
                self.assertEqual(result.invalid_detections, 0)
                self.assertEqual(result.out_of_bounds_detections, 0)
                self.assertEqual(result.max_cell_count, 0)
                self.assertEqual(len(result.counts), 16)

    def test_detection_types_interoperability(self) -> None:
        detections = [
            Detection(x1=10, y1=10, x2=30, y2=30, confidence=0.9),
            PersonDetection(x1=10, y1=10, x2=30, y2=30, confidence=0.9),
            {"x1": 10, "y1": 10, "x2": 30, "y2": 30},
            (10, 10, 30, 30),
        ]
        result = compute_spatial_concentration(detections, self.frame_width, self.frame_height)
        self.assertEqual(result.valid_detections, 4)
        self.assertEqual(result.get_count(0, 0), 4)

    def test_out_of_range_cell_access_raises_index_error(self) -> None:
        result = compute_spatial_concentration([], self.frame_width, self.frame_height)
        with self.assertRaises(IndexError):
            result.get_count(16, 0)
        with self.assertRaises(IndexError):
            result.get_count(0, 16)
        with self.assertRaises(IndexError):
            result.get_relative_concentration(-1, 0)
        with self.assertRaises(IndexError):
            result.get_peak_normalized(0, -1)

    def test_to_dict_serialization(self) -> None:
        detection = Detection(x1=10, y1=10, x2=30, y2=30, confidence=0.9)
        result = compute_spatial_concentration([detection], self.frame_width, self.frame_height)
        data = result.to_dict()

        self.assertEqual(data["label"], "experimental_spatial_concentration")
        self.assertIn("Experimental", data["disclaimer"])
        self.assertEqual(data["rows"], 16)
        self.assertEqual(data["cols"], 16)
        self.assertEqual(data["total_detections"], 1)
        self.assertEqual(data["valid_detections"], 1)
        self.assertEqual(data["max_cell_count"], 1)
        self.assertTrue(data["is_valid_dimension"])
        self.assertEqual(len(data["counts"]), 16)
        self.assertEqual(len(data["relative_concentration"]), 16)
        self.assertEqual(len(data["peak_normalized"]), 16)

    def test_synthetic_cpu_benchmark(self) -> None:
        """Synthetic benchmark: 1,000 frames with 25 detections each.

        NOTE: This synthetic benchmark measures CPU algorithm execution throughput only;
        it does NOT claim real-world model accuracy or crowd behavior validation.
        """
        frame_count = 1000
        detections_per_frame = 25
        synthetic_frames = [
            [
                Detection(
                    x1=(i * 23) % 600,
                    y1=(i * 17) % 440,
                    x2=((i * 23) % 600) + 30,
                    y2=((i * 17) % 440) + 35,
                    confidence=0.85,
                )
                for i in range(detections_per_frame)
            ]
            for _ in range(frame_count)
        ]

        start_time = time.perf_counter()
        for frame_detections in synthetic_frames:
            res = compute_spatial_concentration(frame_detections, self.frame_width, self.frame_height)
            self.assertEqual(res.valid_detections, detections_per_frame)
        elapsed = time.perf_counter() - start_time

        fps = frame_count / elapsed if elapsed > 0 else 0
        self.assertGreater(
            fps,
            250.0,
            f"Expected spatial concentration throughput > 250 fps on CPU, got {fps:.1f} fps",
        )


class VideoLevelSpatialConcentrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.width = 640
        self.height = 480

    def test_multiple_frames_with_detections_in_different_regions(self) -> None:
        # Frame 1: 1 detection in top-left cell (0, 0)
        grid1 = compute_spatial_concentration(
            [Detection(x1=5, y1=5, x2=25, y2=25, confidence=0.9)],
            self.width,
            self.height,
        )
        # Frame 2: 1 detection in bottom-right cell (15, 15)
        grid2 = compute_spatial_concentration(
            [Detection(x1=620, y1=460, x2=635, y2=475, confidence=0.9)],
            self.width,
            self.height,
        )

        res = aggregate_video_spatial_concentration([grid1, grid2])
        self.assertEqual(res.label, EXPERIMENTAL_LABEL)
        self.assertIn("Experimental", res.disclaimer)
        self.assertEqual(res.total_frames_analyzed, 2)
        self.assertEqual(res.frames_with_detections, 2)
        self.assertEqual(res.frames_used_for_averaging, 2)

        # 16x16 matrix checks
        self.assertEqual(len(res.relative_concentration), 16)
        self.assertEqual(len(res.relative_concentration[0]), 16)

        # Both cells should have equal average (0.5 each)
        self.assertAlmostEqual(res.relative_concentration[0][0], 0.5)
        self.assertAlmostEqual(res.relative_concentration[15][15], 0.5)
        # Peak cell should be one of them
        self.assertIn(res.peak_cell, [(0, 0), (15, 15)])

    def test_equal_weighting_of_populated_frames(self) -> None:
        # Frame 1 has 1 detection in (0, 0) -> relative conc is 1.0 at (0, 0)
        grid1 = compute_spatial_concentration(
            [Detection(x1=5, y1=5, x2=25, y2=25, confidence=0.9)],
            self.width,
            self.height,
        )
        # Frame 2 has 10 detections in (5, 5) -> relative conc is 1.0 at (5, 5)
        grid2 = compute_spatial_concentration(
            [Detection(x1=205, y1=155, x2=225, y2=175, confidence=0.9) for _ in range(10)],
            self.width,
            self.height,
        )

        # Equal weighting across populated frames: average is (1.0 + 0.0)/2 = 0.5 at (0,0) and (5,5)
        res = aggregate_video_spatial_concentration([grid1, grid2])
        self.assertEqual(res.frames_used_for_averaging, 2)
        self.assertAlmostEqual(res.relative_concentration[0][0], 0.5)
        self.assertAlmostEqual(res.relative_concentration[5][5], 0.5)

    def test_empty_frames_excluded_from_averaging_denominator(self) -> None:
        # Frame 1 has 1 detection in (2, 2)
        grid1 = compute_spatial_concentration(
            [Detection(x1=85, y1=65, x2=105, y2=85, confidence=0.9)],
            self.width,
            self.height,
        )
        # Frame 2 is empty
        grid2 = compute_spatial_concentration([], self.width, self.height)
        # Frame 3 is empty
        grid3 = compute_spatial_concentration([], self.width, self.height)

        res = aggregate_video_spatial_concentration([grid1, grid2, grid3])
        self.assertEqual(res.total_frames_analyzed, 3)
        self.assertEqual(res.frames_with_detections, 1)
        self.assertEqual(res.frames_used_for_averaging, 1)
        # Averaged denominator is 1, so cell (2, 2) remains 1.0, not 0.333333
        self.assertAlmostEqual(res.relative_concentration[2][2], 1.0)
        self.assertEqual(res.peak_cell, (2, 2))

    def test_invalid_dimension_frames_excluded_from_averaging(self) -> None:
        grid_valid = compute_spatial_concentration(
            [Detection(x1=85, y1=65, x2=105, y2=85, confidence=0.9)],
            self.width,
            self.height,
        )
        grid_invalid_dim = compute_spatial_concentration(
            [Detection(x1=85, y1=65, x2=105, y2=85, confidence=0.9)],
            0,
            0,
        )
        res = aggregate_video_spatial_concentration([grid_valid, grid_invalid_dim])
        self.assertEqual(res.total_frames_analyzed, 2)
        # grid_invalid_dim has valid_detections=0, total_detections=1, is_valid_dimension=False
        self.assertEqual(res.frames_with_detections, 1)
        self.assertEqual(res.frames_used_for_averaging, 1)
        self.assertAlmostEqual(res.relative_concentration[2][2], 1.0)

    def test_entire_video_with_no_valid_detections(self) -> None:
        grid1 = compute_spatial_concentration([], self.width, self.height)
        grid2 = compute_spatial_concentration([], self.width, self.height)

        res = aggregate_video_spatial_concentration([grid1, grid2])
        self.assertEqual(res.total_frames_analyzed, 2)
        self.assertEqual(res.frames_with_detections, 0)
        self.assertEqual(res.frames_used_for_averaging, 0)
        self.assertIsNone(res.peak_cell)
        for row in res.relative_concentration:
            for cell in row:
                self.assertEqual(cell, 0.0)

    def test_correct_peak_cell_identification(self) -> None:
        # Frame 1: 0.6 at (1, 1), 0.4 at (2, 2)
        # Frame 2: 0.8 at (1, 1), 0.2 at (3, 3)
        # Averaged: (1, 1) = 0.7, (2, 2) = 0.2, (3, 3) = 0.1
        # Peak cell MUST be (1, 1)
        grid1 = compute_spatial_concentration(
            [
                Detection(x1=50, y1=35, x2=70, y2=55, confidence=0.9),
                Detection(x1=50, y1=35, x2=70, y2=55, confidence=0.9),
                Detection(x1=50, y1=35, x2=70, y2=55, confidence=0.9),
                Detection(x1=90, y1=65, x2=110, y2=85, confidence=0.9),
                Detection(x1=90, y1=65, x2=110, y2=85, confidence=0.9),
            ],
            self.width,
            self.height,
        )
        grid2 = compute_spatial_concentration(
            [
                Detection(x1=50, y1=35, x2=70, y2=55, confidence=0.9),
                Detection(x1=50, y1=35, x2=70, y2=55, confidence=0.9),
                Detection(x1=50, y1=35, x2=70, y2=55, confidence=0.9),
                Detection(x1=50, y1=35, x2=70, y2=55, confidence=0.9),
                Detection(x1=130, y1=95, x2=150, y2=115, confidence=0.9),
            ],
            self.width,
            self.height,
        )
        res = aggregate_video_spatial_concentration([grid1, grid2])
        self.assertEqual(res.peak_cell, (1, 1))
        self.assertAlmostEqual(res.relative_concentration[1][1], 0.7)

    def test_matrix_dimensions_and_normalization_tolerance(self) -> None:
        # 3 frames with recurring decimals
        grid1 = compute_spatial_concentration(
            [Detection(x1=i * 40, y1=i * 30, x2=i * 40 + 20, y2=i * 30 + 20, confidence=0.8) for i in range(7)],
            self.width,
            self.height,
        )
        grid2 = compute_spatial_concentration(
            [Detection(x1=i * 40, y1=i * 30, x2=i * 40 + 20, y2=i * 30 + 20, confidence=0.8) for i in range(3)],
            self.width,
            self.height,
        )
        res = aggregate_video_spatial_concentration([grid1, grid2])
        self.assertEqual(len(res.relative_concentration), 16)
        for row in res.relative_concentration:
            self.assertEqual(len(row), 16)

        total_sum = sum(sum(row) for row in res.relative_concentration)
        # Rounded to 6 decimals, sum must be within 1e-4 of 1.0
        self.assertAlmostEqual(total_sum, 1.0, places=4)
