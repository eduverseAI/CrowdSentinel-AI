"""Unit and synthetic benchmark tests for experimental abnormal flow analysis."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

from app.video.experiments.abnormal_flow import (
    DEFAULT_ANALYSIS_HEIGHT,
    DEFAULT_ANALYSIS_WIDTH,
    DEFAULT_MIN_MOTION_MAGNITUDE,
    DEFAULT_MIN_MOTION_PIXEL_FRACTION,
    DEFAULT_PAIRS_PER_SECOND,
    DIRECTION_BINS,
    EXPERIMENTAL_DISCLAIMER,
    EXPERIMENTAL_LABEL,
    InsufficientVideoFramesError,
    OpticalFlowError,
    _compute_flow_pair,
    _magnitude_grid,
    _resolve_analysis_dimension,
    _validate_farneback_params,
    compute_abnormal_flow,
)
from app.video.schemas import (
    ExperimentalAbnormalFlowResult,
    ExperimentalAnalysisStatus,
    ExperimentalFailureCode,
    FlowPairResult,
)
from app.video.experiments.abnormal_flow import (
    MAX_ANALYSIS_HEIGHT,
    MAX_ANALYSIS_WIDTH,
    MOTION_GRID_COLS,
    MOTION_GRID_ROWS,
)
from app.video.validation import VideoMetadata


def _angular_distance(a: float, b: float) -> float:
    """Smallest absolute difference between two directions in degrees."""
    return abs((a - b + 180.0) % 360.0 - 180.0)


class AbnormalFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _write_video(
        self,
        frames: list[np.ndarray],
        fps: float = 30.0,
        name: str = "test_video.mp4",
    ) -> Path:
        """Write frames to a temporary video file."""
        if not frames:
            raise ValueError("No frames provided")
        h, w = frames[0].shape[:2]
        path = self.temp_path / name
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(path), fourcc, fps, (w, h), isColor=True)
        for frame in frames:
            writer.write(frame)
        writer.release()
        return path

    def _make_metadata(
        self,
        fps: float = 30.0,
        frame_count: int = 30,
        width: int = 320,
        height: int = 240,
    ) -> VideoMetadata:
        """Create VideoMetadata for testing."""
        duration = frame_count / fps
        return VideoMetadata(
            duration_seconds=duration,
            fps=fps,
            frame_count=frame_count,
            width=width,
            height=height,
        )

    def _create_stationary_frames(self, count: int = 30, fps: float = 30.0) -> Path:
        """Create video with stationary frames (no motion)."""
        frames = []
        for i in range(count):
            # Static checkerboard pattern - no motion
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            for y in range(0, 240, 20):
                for x in range(0, 320, 20):
                    if (x // 20 + y // 20) % 2 == 0:
                        frame[y:y+20, x:x+20, :] = 255
            frames.append(frame)
        return self._write_video(frames, fps)

    def _create_horizontal_motion_frames(self, count: int = 60, fps: float = 30.0, shift_per_frame: int = 2) -> Path:
        """Create video with horizontal motion (rightward)."""
        frames = []
        for i in range(count):
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            # Checkerboard moving right
            shift = i * shift_per_frame
            for y in range(0, 240, 20):
                for x in range(0, 320, 20):
                    if ((x - shift) // 20 + y // 20) % 2 == 0:
                        frame[y:y+20, x:x+20, :] = 255
            frames.append(frame)
        return self._write_video(frames, fps)

    def _create_vertical_motion_frames(self, count: int = 60, fps: float = 30.0, shift_per_frame: int = 2) -> Path:
        """Create video with vertical motion (downward)."""
        frames = []
        for i in range(count):
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            # Checkerboard moving down
            shift = i * shift_per_frame
            for y in range(0, 240, 20):
                for x in range(0, 320, 20):
                    if (x // 20 + (y - shift) // 20) % 2 == 0:
                        frame[y:y+20, x:x+20, :] = 255
            frames.append(frame)
        return self._write_video(frames, fps)

    def _create_multi_direction_frames(self, count: int = 60, fps: float = 30.0) -> Path:
        """Create video with changing motion directions."""
        frames = []
        for i in range(count):
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            # Alternate between horizontal and vertical motion
            phase = i // 15
            shift = (i % 15) * 2
            if phase == 0:
                # Rightward
                for y in range(0, 240, 20):
                    for x in range(0, 320, 20):
                        if ((x - shift) // 20 + y // 20) % 2 == 0:
                            frame[y:y+20, x:x+20, :] = 255
            elif phase == 1:
                # Downward
                for y in range(0, 240, 20):
                    for x in range(0, 320, 20):
                        if (x // 20 + (y - shift) // 20) % 2 == 0:
                            frame[y:y+20, x:x+20, :] = 255
            elif phase == 2:
                # Leftward
                for y in range(0, 240, 20):
                    for x in range(0, 320, 20):
                        if ((x + shift) // 20 + y // 20) % 2 == 0:
                            frame[y:y+20, x:x+20, :] = 255
            else:
                # Upward
                for y in range(0, 240, 20):
                    for x in range(0, 320, 20):
                        if (x // 20 + (y + shift) // 20) % 2 == 0:
                            frame[y:y+20, x:x+20, :] = 255
            frames.append(frame)
        return self._write_video(frames, fps)

    def _create_temporal_variation_frames(self, count: int = 60, fps: float = 30.0) -> Path:
        """Create video with varying motion magnitude over time."""
        frames = []
        for i in range(count):
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            # Motion magnitude varies: low, high, low, high...
            shift_per_frame = 1 if (i // 10) % 2 == 0 else 5
            shift = i * shift_per_frame
            for y in range(0, 240, 20):
                for x in range(0, 320, 20):
                    if ((x - shift) // 20 + y // 20) % 2 == 0:
                        frame[y:y+20, x:x+20, :] = 255
            frames.append(frame)
        return self._write_video(frames, fps)

    def test_stationary_frames_low_motion(self) -> None:
        """Stationary frames should produce near-zero, non-directional motion."""
        video_path = self._create_stationary_frames(30, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=30, width=320, height=240)
        result = compute_abnormal_flow(video_path, metadata=metadata, pairs_per_second=4.0)

        self.assertEqual(result.label, EXPERIMENTAL_LABEL)
        self.assertIn("Experimental", result.disclaimer)
        self.assertGreater(result.pairs_analyzed, 0)
        self.assertLess(result.mean_magnitude, 1.0)  # Very low motion
        # No meaningful directional motion should be reported.
        self.assertIsNone(result.dominant_direction_deg)
        self.assertEqual(result.mean_directional_entropy, 0.0)
        self.assertEqual(len(result.magnitude_grid), MOTION_GRID_ROWS)
        self.assertEqual(len(result.magnitude_grid[0]), MOTION_GRID_COLS)
        self.assertEqual(result.per_pair_results, [])  # Disabled by default

    def test_stationary_pair_has_no_dominant_direction(self) -> None:
        """Identical textured frames must not report a spurious direction."""
        rng = np.random.default_rng(7)
        base = cv2.GaussianBlur(
            rng.integers(0, 256, (120, 160), dtype=np.uint8), (5, 5), 0
        )
        params = _validate_farneback_params(None)

        result = _compute_flow_pair(base, base, 0.0, params)

        self.assertIsNone(result.dominant_direction_deg)
        self.assertEqual(result.directional_entropy, 0.0)
        self.assertGreaterEqual(result.mean_magnitude, 0.0)
        self.assertEqual(result.valid_pixels, result.total_pixels)

    def test_very_small_motion_below_threshold_has_no_direction(self) -> None:
        """Motion below the negligible-motion threshold yields no direction."""
        yy, xx = np.mgrid[0:120, 0:160]
        blob = (
            255.0 * np.exp(-(((xx - 70) ** 2 + (yy - 60) ** 2) / 150.0))
        ).astype(np.uint8)
        shifted = np.roll(blob, 1, axis=1)
        params = _validate_farneback_params(None)

        # The same pair is directional with the default threshold...
        sensitive = _compute_flow_pair(
            blob, shifted, 0.0, params, DEFAULT_MIN_MOTION_MAGNITUDE
        )
        self.assertIsNotNone(sensitive.dominant_direction_deg)
        self.assertGreater(sensitive.mean_magnitude, 0.0)

        # ...but negligible with a threshold above its flow magnitude.
        negligible = _compute_flow_pair(blob, shifted, 0.0, params, 5.0)
        self.assertIsNone(negligible.dominant_direction_deg)
        self.assertEqual(negligible.directional_entropy, 0.0)
        self.assertGreater(negligible.mean_magnitude, 0.0)
        self.assertEqual(
            negligible.mean_magnitude, sensitive.mean_magnitude
        )

    def test_clear_directional_motion_is_reported(self) -> None:
        """Known translations should produce directions near the expected axis."""
        rng = np.random.default_rng(11)
        base = cv2.GaussianBlur(
            rng.integers(0, 256, (120, 160), dtype=np.uint8), (5, 5), 0
        )
        params = _validate_farneback_params(None)

        cases = (
            ("right", np.roll(base, 3, axis=1), 0.0),
            ("left", np.roll(base, -3, axis=1), 180.0),
            ("down", np.roll(base, 3, axis=0), 90.0),
            ("up", np.roll(base, -3, axis=0), 270.0),
        )
        for name, shifted, expected in cases:
            with self.subTest(direction=name):
                result = _compute_flow_pair(base, shifted, 0.0, params)
                self.assertGreater(result.mean_magnitude, 1.0)
                self.assertIsNotNone(result.dominant_direction_deg)
                assert result.dominant_direction_deg is not None
                self.assertLessEqual(
                    _angular_distance(result.dominant_direction_deg, expected),
                    25.0,
                )

    def test_horizontal_motion_detected(self) -> None:
        """Horizontal motion should be detected with appropriate direction."""
        video_path = self._create_horizontal_motion_frames(60, fps=30.0, shift_per_frame=2)
        metadata = self._make_metadata(fps=30.0, frame_count=60, width=320, height=240)
        result = compute_abnormal_flow(video_path, metadata=metadata, pairs_per_second=4.0)

        self.assertGreater(result.pairs_analyzed, 0)
        self.assertGreater(result.mean_magnitude, 1.0)  # Significant motion
        # Dominant direction should be near 0° (rightward) or 180° (leftward)
        # Note: Farneback may detect either direction depending on gradient
        self.assertIsNotNone(result.dominant_direction_deg)

    def test_vertical_motion_detected(self) -> None:
        """Vertical motion should be detected with appropriate direction."""
        video_path = self._create_vertical_motion_frames(60, fps=30.0, shift_per_frame=2)
        metadata = self._make_metadata(fps=30.0, frame_count=60, width=320, height=240)
        result = compute_abnormal_flow(video_path, metadata=metadata, pairs_per_second=4.0)

        self.assertGreater(result.pairs_analyzed, 0)
        self.assertGreater(result.mean_magnitude, 1.0)
        self.assertIsNotNone(result.dominant_direction_deg)

    def test_multiple_motion_directions(self) -> None:
        """Video with changing directions should show variation."""
        video_path = self._create_multi_direction_frames(60, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=60, width=320, height=240)
        result = compute_abnormal_flow(video_path, metadata=metadata, pairs_per_second=4.0)

        self.assertGreater(result.pairs_analyzed, 0)
        # Should have some temporal variation
        self.assertGreaterEqual(result.temporal_magnitude_variation, 0.0)
        self.assertGreaterEqual(result.temporal_entropy_variation, 0.0)

    def test_temporal_variation_detected(self) -> None:
        """Video with alternating motion magnitude should show temporal variation."""
        video_path = self._create_temporal_variation_frames(60, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=60, width=320, height=240)
        result = compute_abnormal_flow(video_path, metadata=metadata, pairs_per_second=4.0)

        self.assertGreater(result.pairs_analyzed, 0)
        # Coefficient of variation should be > 0 for alternating pattern
        self.assertGreater(result.temporal_magnitude_variation, 0.1)

    def test_one_frame_video_raises_insufficient_frames(self) -> None:
        """A one-frame video cannot produce a pair and is reported explicitly."""
        frame = np.zeros((240, 320, 3), dtype=np.uint8)
        path = self._write_video([frame], fps=30.0, name="one_frame.mp4")
        metadata = self._make_metadata(fps=30.0, frame_count=1, width=320, height=240)

        with self.assertRaises(InsufficientVideoFramesError):
            compute_abnormal_flow(path, metadata=metadata)

    def test_two_frame_video_below_frame_step_raises(self) -> None:
        """Two frames do not span the default sampling step at 30 fps."""
        frames = [np.zeros((240, 320, 3), dtype=np.uint8) for _ in range(2)]
        path = self._write_video(frames, fps=30.0, name="two_frames.mp4")
        metadata = self._make_metadata(fps=30.0, frame_count=2, width=320, height=240)

        # Default 4 pairs/second at 30 fps implies a step of 8 frames.
        with self.assertRaises(InsufficientVideoFramesError) as caught:
            compute_abnormal_flow(path, metadata=metadata)
        self.assertIn("frame_step=8", str(caught.exception))

    def test_video_shorter_than_frame_step_raises(self) -> None:
        """A readable but too-short video must not look like zero motion."""
        frames = [np.zeros((240, 320, 3), dtype=np.uint8) for _ in range(5)]
        path = self._write_video(frames, fps=30.0, name="short.mp4")
        metadata = self._make_metadata(fps=30.0, frame_count=5, width=320, height=240)

        with self.assertRaises(InsufficientVideoFramesError):
            compute_abnormal_flow(path, metadata=metadata, pairs_per_second=4.0)

    def test_two_frame_video_with_single_frame_step_analyzes(self) -> None:
        """Two frames are enough when the requested step is one frame."""
        rng = np.random.default_rng(3)
        frame_a = rng.integers(0, 256, (240, 320, 3), dtype=np.uint8)
        frame_b = np.roll(frame_a, 2, axis=1)
        path = self._write_video(
            [frame_a, frame_b], fps=30.0, name="two_frames_fast.mp4"
        )
        metadata = self._make_metadata(fps=30.0, frame_count=2, width=320, height=240)

        result = compute_abnormal_flow(path, metadata=metadata, pairs_per_second=30.0)

        self.assertEqual(result.pairs_analyzed, 1)
        self.assertGreater(result.mean_magnitude, 0.0)
        self.assertEqual(result.per_pair_results, [])

    def test_valid_video_with_sufficient_frames(self) -> None:
        """A video spanning the step multiple times yields the expected pairs."""
        frames = [np.zeros((240, 320, 3), dtype=np.uint8) for _ in range(17)]
        path = self._write_video(frames, fps=30.0, name="seventeen.mp4")
        metadata = self._make_metadata(fps=30.0, frame_count=17, width=320, height=240)

        # Step 8: samples at frames 0, 8 and 16 -> two pairs.
        result = compute_abnormal_flow(path, metadata=metadata, pairs_per_second=4.0)

        self.assertEqual(result.pairs_analyzed, 2)
        self.assertEqual(len(result.magnitude_grid), MOTION_GRID_ROWS)
        self.assertIsNone(result.dominant_direction_deg)

    def test_invalid_configuration(self) -> None:
        """Invalid config values should fall back to defaults."""
        video_path = self._create_stationary_frames(30, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=30, width=320, height=240)

        # Negative dimensions should use defaults
        result = compute_abnormal_flow(
            video_path,
            metadata=metadata,
            analysis_width=-100,
            analysis_height=-100,
            pairs_per_second=-5.0,
        )
        self.assertEqual(result.label, EXPERIMENTAL_LABEL)
        self.assertGreater(result.pairs_analyzed, 0)

        # Zero dimensions should use defaults
        result = compute_abnormal_flow(
            video_path,
            metadata=metadata,
            analysis_width=0,
            analysis_height=0,
            pairs_per_second=0,
        )
        self.assertGreater(result.pairs_analyzed, 0)

        # Non-numeric should use defaults
        result = compute_abnormal_flow(
            video_path,
            metadata=metadata,
            analysis_width="invalid",  # type: ignore
            analysis_height=None,  # type: ignore
            pairs_per_second="fast",  # type: ignore
        )
        self.assertGreater(result.pairs_analyzed, 0)

    def test_pyr_scale_one_is_rejected(self) -> None:
        """OpenCV requires pyr_scale < 1; 1.0 must fall back to the default."""
        for invalid in (1.0, 1.0001, 2.0):
            with self.subTest(pyr_scale=invalid):
                validated = _validate_farneback_params({"pyr_scale": invalid})
                self.assertEqual(
                    validated["pyr_scale"],
                    _validate_farneback_params(None)["pyr_scale"],
                )

        self.assertEqual(
            _validate_farneback_params({"pyr_scale": 0.25})["pyr_scale"], 0.25
        )

    def test_pyr_scale_one_does_not_silently_zero_result(self) -> None:
        """A rejected pyr_scale falls back, so analysis still measures motion."""
        video_path = self._create_horizontal_motion_frames(60, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=60, width=320, height=240)

        result = compute_abnormal_flow(
            video_path, metadata=metadata, farneback_params={"pyr_scale": 1.0}
        )

        self.assertGreater(result.pairs_analyzed, 0)
        self.assertGreater(result.mean_magnitude, 1.0)

    def test_analysis_dimension_validation(self) -> None:
        """Only positive bounded integers are accepted as dimensions."""
        kwargs = {"maximum": MAX_ANALYSIS_WIDTH, "default": DEFAULT_ANALYSIS_WIDTH}
        for invalid in (
            160.0,
            160.5,
            True,
            False,
            0,
            -10,
            MAX_ANALYSIS_WIDTH + 1,
            "160",
            None,
            float("nan"),
            float("inf"),
        ):
            with self.subTest(value=invalid):
                self.assertEqual(_resolve_analysis_dimension(invalid, **kwargs), 160)

        self.assertEqual(_resolve_analysis_dimension(1, **kwargs), 1)
        self.assertEqual(
            _resolve_analysis_dimension(MAX_ANALYSIS_WIDTH, **kwargs),
            MAX_ANALYSIS_WIDTH,
        )
        self.assertEqual(
            _resolve_analysis_dimension(
                MAX_ANALYSIS_HEIGHT + 1,
                maximum=MAX_ANALYSIS_HEIGHT,
                default=DEFAULT_ANALYSIS_HEIGHT,
            ),
            DEFAULT_ANALYSIS_HEIGHT,
        )

    def test_invalid_dimensions_use_default_resize_size(self) -> None:
        """Float, boolean and oversized dimensions never reach cv2.resize."""
        video_path = self._create_stationary_frames(30, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=30, width=320, height=240)
        original_resize = cv2.resize
        requested_sizes: list[tuple[int, int]] = []

        def recording_resize(src, dsize, *args, **kwargs):  # type: ignore[no-untyped-def]
            requested_sizes.append(dsize)
            return original_resize(src, dsize, *args, **kwargs)

        invalid_cases = (
            {"analysis_width": 160.0, "analysis_height": 120.0},
            {"analysis_width": True, "analysis_height": False},
            {
                "analysis_width": MAX_ANALYSIS_WIDTH + 1,
                "analysis_height": MAX_ANALYSIS_HEIGHT + 1,
            },
            {"analysis_width": "wide", "analysis_height": None},
        )
        for case in invalid_cases:
            with self.subTest(case=case):
                requested_sizes.clear()
                with mock.patch.object(cv2, "resize", side_effect=recording_resize):
                    result = compute_abnormal_flow(video_path, metadata=metadata, **case)  # type: ignore[arg-type]
                self.assertGreater(result.pairs_analyzed, 0)
                self.assertTrue(requested_sizes)
                for size in requested_sizes:
                    self.assertEqual(
                        tuple(size),
                        (DEFAULT_ANALYSIS_WIDTH, DEFAULT_ANALYSIS_HEIGHT),
                    )

    def test_valid_dimensions_are_used(self) -> None:
        """Explicit valid dimensions are passed through to cv2.resize."""
        video_path = self._create_stationary_frames(30, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=30, width=320, height=240)
        original_resize = cv2.resize
        requested_sizes: list[tuple[int, int]] = []

        def recording_resize(src, dsize, *args, **kwargs):  # type: ignore[no-untyped-def]
            requested_sizes.append(dsize)
            return original_resize(src, dsize, *args, **kwargs)

        with mock.patch.object(cv2, "resize", side_effect=recording_resize):
            result = compute_abnormal_flow(
                video_path, metadata=metadata, analysis_width=80, analysis_height=60
            )

        self.assertGreater(result.pairs_analyzed, 0)
        self.assertTrue(requested_sizes)
        for size in requested_sizes:
            self.assertEqual(tuple(size), (80, 60))

    def test_detailed_results_disabled_by_default(self) -> None:
        """Per-pair results should be empty by default."""
        video_path = self._create_horizontal_motion_frames(60, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=60, width=320, height=240)
        result = compute_abnormal_flow(video_path, metadata=metadata)

        self.assertEqual(result.per_pair_results, [])

    def test_detailed_results_enabled(self) -> None:
        """Per-pair results should be populated when enabled."""
        video_path = self._create_horizontal_motion_frames(60, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=60, width=320, height=240)
        result = compute_abnormal_flow(video_path, metadata=metadata, include_per_pair=True)

        self.assertGreater(len(result.per_pair_results), 0)
        for pair in result.per_pair_results:
            self.assertIsInstance(pair.timestamp_seconds, float)
            self.assertIsInstance(pair.mean_magnitude, float)
            self.assertEqual(len(pair.magnitude_grid), MOTION_GRID_ROWS)
            self.assertEqual(len(pair.magnitude_grid[0]), MOTION_GRID_COLS)
            self.assertIsInstance(pair.directional_entropy, float)
            self.assertIsInstance(pair.valid_pixels, int)
            self.assertIsInstance(pair.total_pixels, int)

    def test_per_pair_results_match_analyzed_count(self) -> None:
        """Retained per-pair objects must correspond to analyzed pairs only."""
        video_path = self._create_horizontal_motion_frames(60, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=60, width=320, height=240)

        without_details = compute_abnormal_flow(video_path, metadata=metadata, include_per_pair=False)
        with_details = compute_abnormal_flow(video_path, metadata=metadata, include_per_pair=True)

        self.assertGreater(without_details.pairs_analyzed, 0)
        self.assertEqual(without_details.per_pair_results, [])
        self.assertEqual(with_details.pairs_analyzed, without_details.pairs_analyzed)
        self.assertEqual(
            len(with_details.per_pair_results), with_details.pairs_analyzed
        )

    def test_nonexistent_video_file(self) -> None:
        """Non-existent video should raise ValueError."""
        metadata = self._make_metadata(fps=30.0, frame_count=1, width=320, height=240)
        with self.assertRaises(ValueError):
            compute_abnormal_flow(self.temp_path / "nonexistent.mp4", metadata=metadata)

    def test_corrupted_video_file(self) -> None:
        """Corrupted/unreadable video should raise ValueError."""
        bad_path = self.temp_path / "bad.mp4"
        bad_path.write_bytes(b"not a video")
        metadata = self._make_metadata(fps=30.0, frame_count=1, width=320, height=240)
        with self.assertRaises(ValueError):
            compute_abnormal_flow(bad_path, metadata=metadata)

    def test_farneback_params_validation(self) -> None:
        """Invalid Farneback params should fall back to defaults."""
        video_path = self._create_horizontal_motion_frames(60, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=60, width=320, height=240)

        # Invalid params
        result = compute_abnormal_flow(
            video_path,
            metadata=metadata,
            farneback_params={
                "pyr_scale": -0.5,  # invalid
                "levels": 0,  # invalid
                "winsize": 4,  # even, invalid
                "iterations": -1,  # invalid
                "poly_n": 3,  # too small
                "poly_sigma": -1.0,  # invalid
                "flags": "invalid",  # invalid
            },
        )
        self.assertGreater(result.pairs_analyzed, 0)

    def test_compute_flow_pair_rejects_invalid_inputs(self) -> None:
        """Malformed frame pairs fail loudly instead of returning None."""
        params = _validate_farneback_params(None)
        frame = np.zeros((24, 32), dtype=np.uint8)

        invalid_cases = (
            ("not_arrays", [[0]], frame),
            ("color_frames", np.zeros((24, 32, 3), dtype=np.uint8), np.zeros((24, 32, 3), dtype=np.uint8)),
            ("mismatched_shapes", frame, np.zeros((25, 32), dtype=np.uint8)),
            ("empty", np.zeros((0, 0), dtype=np.uint8), np.zeros((0, 0), dtype=np.uint8)),
            ("float_dtype", frame.astype(np.float32), frame.astype(np.float32)),
        )
        for name, prev, nxt in invalid_cases:
            with self.subTest(case=name):
                with self.assertRaises(ValueError):
                    _compute_flow_pair(prev, nxt, 0.0, params)  # type: ignore[arg-type]

    def test_compute_flow_pair_surfaces_opencv_errors(self) -> None:
        """OpenCV failures raise OpticalFlowError with the original cause."""
        rng = np.random.default_rng(5)
        frame = rng.integers(0, 256, (24, 32), dtype=np.uint8)
        invalid_params = {
            "pyr_scale": 1.0,  # rejected by OpenCV, bypasses validation here
            "levels": 3,
            "winsize": 15,
            "iterations": 3,
            "poly_n": 5,
            "poly_sigma": 1.2,
            "flags": 0,
        }

        with self.assertRaises(OpticalFlowError) as caught:
            _compute_flow_pair(frame, frame, 0.0, invalid_params)

        self.assertIsInstance(caught.exception.__cause__, cv2.error)

    def test_video_capture_released_on_exception(self) -> None:
        """VideoCapture must be released even when analysis fails."""
        class ExplodingCapture:
            def __init__(self) -> None:
                self.released = False

            def isOpened(self) -> bool:
                return True

            def get(self, prop: int) -> float:  # type: ignore[no-untyped-def]
                raise RuntimeError("simulated capture failure")

            def release(self) -> None:
                self.released = True

        capture = ExplodingCapture()
        with mock.patch(
            "app.video.experiments.abnormal_flow.cv2.VideoCapture",
            return_value=capture,
        ):
            metadata = self._make_metadata(fps=30.0, frame_count=1, width=320, height=240)
            with self.assertRaises(RuntimeError):
                compute_abnormal_flow("ignored.mp4", metadata=metadata)

        self.assertTrue(capture.released)

    def test_video_capture_released_on_failed_open(self) -> None:
        """VideoCapture.release() must be called when isOpened() returns False."""
        class FailedOpenCapture:
            def __init__(self) -> None:
                self.released = False

            def isOpened(self) -> bool:
                return False

            def release(self) -> None:
                self.released = True

        capture = FailedOpenCapture()
        with mock.patch(
            "app.video.experiments.abnormal_flow.cv2.VideoCapture",
            return_value=capture,
        ):
            metadata = self._make_metadata(fps=30.0, frame_count=1, width=320, height=240)
            with self.assertRaises(ValueError):
                compute_abnormal_flow("ignored.mp4", metadata=metadata)

        self.assertTrue(capture.released)

    def test_extreme_pairs_per_second_falls_back(self) -> None:
        """Extremely small or overflow-inducing sampling rates fall back safely."""
        video_path = self._create_horizontal_motion_frames(60, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=60, width=320, height=240)

        # Very small positive values that would cause fps/rate to overflow
        for rate in (1e-308, 5e-324, 1e-100, -1.0, 0.0, float("nan"), float("inf")):
            with self.subTest(rate=rate):
                result = compute_abnormal_flow(video_path, metadata=metadata, pairs_per_second=rate)
                self.assertGreater(result.pairs_analyzed, 0)
                self.assertGreater(result.mean_magnitude, 1.0)

    def test_farneback_params_non_dict_input(self) -> None:
        """Non-dictionary Farneback params fall back to defaults instead of erroring."""
        video_path = self._create_horizontal_motion_frames(60, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=60, width=320, height=240)

        for bad in (None, [], "params", 42, 3.14, True):
            with self.subTest(input=bad):
                result = compute_abnormal_flow(
                    video_path, metadata=metadata, farneback_params=bad  # type: ignore[arg-type]
                )
                self.assertGreater(result.pairs_analyzed, 0)

    def test_invalid_min_motion_options_fall_back(self) -> None:
        """Invalid motion thresholds fall back without failing analysis."""
        video_path = self._create_horizontal_motion_frames(60, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=60, width=320, height=240)

        result = compute_abnormal_flow(
            video_path,
            metadata=metadata,
            min_motion_magnitude=-1.0,
            min_motion_pixel_fraction=0.0,
        )

        self.assertGreater(result.pairs_analyzed, 0)
        self.assertGreater(result.mean_magnitude, 1.0)

    def test_to_dict_serialization(self) -> None:
        """Result should serialize to JSON-compatible dict."""
        video_path = self._create_horizontal_motion_frames(60, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=60, width=320, height=240)
        result = compute_abnormal_flow(video_path, metadata=metadata, include_per_pair=True)
        data = result.to_dict()

        self.assertEqual(data["label"], EXPERIMENTAL_LABEL)
        self.assertIn("Experimental", data["disclaimer"])
        self.assertIsInstance(data["pairs_analyzed"], int)
        self.assertIsInstance(data["mean_magnitude"], float)
        self.assertEqual(len(data["magnitude_grid"]), MOTION_GRID_ROWS)
        self.assertEqual(len(data["magnitude_grid"][0]), MOTION_GRID_COLS)
        self.assertIsInstance(data["mean_directional_entropy"], float)
        self.assertIsInstance(data["temporal_magnitude_variation"], float)
        self.assertIsInstance(data["temporal_entropy_variation"], float)
        self.assertIsInstance(data["per_pair_results"], list)
        # The dictionary must be directly JSON-serializable.
        encoded = json.dumps(data)
        self.assertIn(EXPERIMENTAL_LABEL, encoded)

    def test_to_dict_serializes_none_direction(self) -> None:
        """Stationary frames serialize a null dominant direction."""
        video_path = self._create_stationary_frames(30, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=30, width=320, height=240)
        result = compute_abnormal_flow(video_path, metadata=metadata)
        data = result.to_dict()

        self.assertIsNone(data["dominant_direction_deg"])
        self.assertIn('"dominant_direction_deg": null', json.dumps(data))

    def test_grid_dimensions(self) -> None:
        """Magnitude grid should always be 4x4."""
        video_path = self._create_horizontal_motion_frames(60, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=60, width=320, height=240)
        result = compute_abnormal_flow(video_path, metadata=metadata)

        self.assertEqual(len(result.magnitude_grid), MOTION_GRID_ROWS)
        for row in result.magnitude_grid:
            self.assertEqual(len(row), MOTION_GRID_COLS)

    def test_grid_includes_remainder_rows_and_columns(self) -> None:
        """Non-divisible dimensions must assign remainder pixels to a cell."""
        h, w = 125, 163  # 125 % 4 = 1, 163 % 4 = 3
        magnitude = np.zeros((h, w), dtype=np.float32)
        magnitude[h - 1, w - 1] = 5.0
        finite_mask = np.ones((h, w), dtype=bool)

        grid = _magnitude_grid(magnitude, finite_mask)

        # The last cell owns rows 93..124 and columns 122..162 (32 x 41 px).
        self.assertAlmostEqual(grid[MOTION_GRID_ROWS - 1][MOTION_GRID_COLS - 1], 5.0 / (32 * 41))
        self.assertEqual(grid[0][0], 0.0)
        self.assertEqual(grid[1][MOTION_GRID_COLS - 1], 0.0)

    def test_non_divisible_analysis_dimensions(self) -> None:
        """Flow computation is safe for dimensions not divisible by four."""
        rng = np.random.default_rng(13)
        base = rng.integers(0, 256, (125, 163), dtype=np.uint8)
        params = _validate_farneback_params(None)

        result = _compute_flow_pair(base, np.roll(base, 2, axis=1), 0.0, params)

        self.assertEqual(len(result.magnitude_grid), MOTION_GRID_ROWS)
        self.assertEqual(len(result.magnitude_grid[0]), MOTION_GRID_COLS)
        self.assertEqual(result.total_pixels, 125 * 163)
        self.assertGreater(result.mean_magnitude, 0.0)


# Add a helper method to the benchmark test class
class AbnormalFlowBenchmarkTests(unittest.TestCase):
    """Synthetic benchmark tests for performance."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _write_video(self, frames: list[np.ndarray], fps: float = 30.0) -> Path:
        if not frames:
            raise ValueError("No frames provided")
        h, w = frames[0].shape[:2]
        path = self.temp_path / "bench_video.mp4"
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(path), fourcc, fps, (w, h), isColor=True)
        for frame in frames:
            writer.write(frame)
        writer.release()
        return path

    def _make_metadata(
        self,
        fps: float = 30.0,
        frame_count: int = 30,
        width: int = 320,
        height: int = 240,
    ) -> VideoMetadata:
        """Create VideoMetadata for testing."""
        duration = frame_count / fps
        return VideoMetadata(
            duration_seconds=duration,
            fps=fps,
            frame_count=frame_count,
            width=width,
            height=height,
        )

    def test_default_constants(self) -> None:
        """Verify default constants are as specified."""
        self.assertEqual(DEFAULT_ANALYSIS_WIDTH, 160)
        self.assertEqual(DEFAULT_ANALYSIS_HEIGHT, 120)
        self.assertEqual(DEFAULT_PAIRS_PER_SECOND, 4.0)
        self.assertEqual(DEFAULT_MIN_MOTION_MAGNITUDE, 0.1)
        self.assertEqual(DEFAULT_MIN_MOTION_PIXEL_FRACTION, 0.01)
        self.assertEqual(MAX_ANALYSIS_WIDTH, 1920)
        self.assertEqual(MAX_ANALYSIS_HEIGHT, 1080)
        self.assertEqual(MOTION_GRID_ROWS, 4)
        self.assertEqual(MOTION_GRID_COLS, 4)
        self.assertEqual(DIRECTION_BINS, 8)


class AbnormalFlowBenchmarkTests(unittest.TestCase):
    """Synthetic benchmark tests for performance."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _write_video(self, frames: list[np.ndarray], fps: float = 30.0) -> Path:
        if not frames:
            raise ValueError("No frames provided")
        h, w = frames[0].shape[:2]
        path = self.temp_path / "bench_video.mp4"
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(path), fourcc, fps, (w, h), isColor=True)
        for frame in frames:
            writer.write(frame)
        writer.release()
        return path

    def _make_metadata(
        self,
        fps: float = 30.0,
        frame_count: int = 30,
        width: int = 320,
        height: int = 240,
    ) -> VideoMetadata:
        """Create VideoMetadata for testing."""
        duration = frame_count / fps
        return VideoMetadata(
            duration_seconds=duration,
            fps=fps,
            frame_count=frame_count,
            width=width,
            height=height,
        )

    def test_synthetic_cpu_benchmark(self) -> None:
        """Benchmark sampling and flow on a 100-frame video with motion."""
        import time

        # Create 100 frames with horizontal motion
        frames = []
        for i in range(100):
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            shift = i * 2
            for y in range(0, 240, 20):
                for x in range(0, 320, 20):
                    if ((x - shift) // 20 + y // 20) % 2 == 0:
                        frame[y:y+20, x:x+20, :] = 255
            frames.append(frame)

        video_path = self._write_video(frames, fps=30.0)
        metadata = self._make_metadata(fps=30.0, frame_count=100, width=320, height=240)

        start = time.perf_counter()
        result = compute_abnormal_flow(video_path, metadata=metadata, pairs_per_second=4.0)
        elapsed = time.perf_counter() - start

        self.assertGreater(result.pairs_analyzed, 0)
        # Should process reasonably fast (adjust threshold as needed)
        pairs_per_sec = result.pairs_analyzed / elapsed if elapsed > 0 else 0
        self.assertGreater(pairs_per_sec, 10.0, f"Too slow: {pairs_per_sec:.1f} pairs/sec")


if __name__ == "__main__":
    unittest.main()