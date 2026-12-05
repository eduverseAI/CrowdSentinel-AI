"""Integration tests for abnormal flow integration with video analysis pipeline."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

from app.video.jobs import process_video_job
from app.video.schemas import (
    ExperimentalAbnormalFlowResult,
    ExperimentalAnalysisStatus,
    ExperimentalFailureCode,
    ExperimentalSpatialConcentrationResult,
    VideoAnalysisResult,
)
from app.video.store import VideoJobStore, video_job_store
from app.video.validation import VideoMetadata


class AbnormalFlowIntegrationTests(unittest.TestCase):
    """Integration tests for abnormal flow in the video analysis pipeline."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.video_path = self.root / "test.mp4"
        self.annotated_path = self.root / "annotated.mp4"
        self.job_store = VideoJobStore()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()
        video_job_store._jobs.clear()

    def _write_video(self, frames: list[np.ndarray], fps: float = 30.0) -> Path:
        """Write frames to a temporary video file."""
        if not frames:
            raise ValueError("No frames provided")
        h, w = frames[0].shape[:2]
        path = self.video_path
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h), isColor=True)
        for frame in frames:
            writer.write(frame)
        writer.release()
        return path

    def _create_metadata(self, fps: float = 30.0, frame_count: int = 30, width: int = 320, height: int = 240) -> VideoMetadata:
        """Create VideoMetadata for testing."""
        duration = frame_count / fps
        return VideoMetadata(
            duration_seconds=duration,
            fps=fps,
            frame_count=frame_count,
            width=width,
            height=height,
        )

    def _create_motion_frames(self, count: int = 60, fps: float = 30.0) -> Path:
        """Create video with horizontal motion."""
        rng = np.random.default_rng(42)
        base = cv2.GaussianBlur(rng.integers(0, 256, (240, 320, 3), dtype=np.uint8), (5, 5), 0)
        frames = [np.roll(base, i * 2, axis=1) for i in range(count)]
        return self._write_video(frames, fps)

    def _create_stationary_frames(self, count: int = 30, fps: float = 30.0) -> Path:
        """Create video with stationary frames (no motion)."""
        frames = [np.full((240, 320, 3), 128, dtype=np.uint8) for _ in range(count)]
        return self._write_video(frames, fps)

    def test_yolo_success_flow_success(self) -> None:
        """YOLO succeeds and abnormal flow succeeds."""
        # Create a video with motion
        video_path = self._create_motion_frames(60, fps=30.0)
        metadata = self._create_metadata(fps=30.0, frame_count=60, width=320, height=240)

        # Create job with abnormal flow enabled
        job_id = "test-yolo-flow-success"
        job = video_job_store.add(
            job_id=job_id,
            owner_id="user1",
            filename="test.mp4",
            original_path=str(video_path),
            annotated_path=str(self.root / "annotated.mp4"),
            metadata=metadata,
            venue_id="venue1",
            enable_abnormal_flow=True,
        )

        # Mock the YOLO detector to return detections
        with mock.patch("app.video.jobs._get_detector") as mock_get_detector:
            mock_detector = mock.MagicMock()
            mock_detector.name = "yolo11n"
            mock_detector.detect.return_value = [
                type("Detection", (), {"x1": 10, "y1": 10, "x2": 50, "y2": 50, "confidence": 0.9})()
            ]
            mock_get_detector.return_value = mock_detector

            # Run the job
            process_video_job(job_id)

            # Verify job completed successfully
            job = video_job_store.get_for_worker(job_id)
            self.assertEqual(job.status, "completed")
            self.assertIsNotNone(job.result)

            # Verify result structure
            result = VideoAnalysisResult.model_validate(job.result)
            self.assertIsNotNone(result.experimental_abnormal_flow)
            self.assertEqual(result.experimental_abnormal_flow.status, "completed")
            self.assertGreater(result.experimental_abnormal_flow.pairs_analyzed, 0)
            self.assertIsNotNone(result.experimental_spatial_concentration)

    def test_yolo_success_flow_insufficient_frames(self) -> None:
        """YOLO succeeds but flow has insufficient frames."""
        # Create a very short video (insufficient for flow)
        video_path = self._create_motion_frames(5, fps=30.0)  # Only 5 frames
        metadata = self._create_metadata(fps=30.0, frame_count=5, width=320, height=240)

        job_id = "test-yolo-flow-insufficient"
        job = video_job_store.add(
            job_id=job_id,
            owner_id="user1",
            filename="test.mp4",
            original_path=str(video_path),
            annotated_path=str(self.root / "annotated.mp4"),
            metadata=VideoMetadata(duration_seconds=5/30, fps=30.0, frame_count=5, width=320, height=240),
            venue_id="venue1",
            enable_abnormal_flow=True,
        )

        with mock.patch("app.video.jobs._get_detector") as mock_get_detector:
            mock_detector = mock.MagicMock()
            mock_detector.name = "yolo11n"
            mock_detector.detect.return_value = []
            mock_get_detector.return_value = mock_detector

            process_video_job(job_id)

            job = video_job_store.get_for_worker(job_id)
            self.assertEqual(job.status, "completed")

            result = VideoAnalysisResult.model_validate(job.result)
            self.assertIsNotNone(result.experimental_abnormal_flow)
            self.assertEqual(result.experimental_abnormal_flow.status, "insufficient_frames")
            self.assertIsNone(result.experimental_abnormal_flow.pairs_analyzed)

    def test_yolo_success_flow_failed(self) -> None:
        """YOLO succeeds but flow fails with an error."""
        video_path = self._create_motion_frames(60, fps=30.0)
        metadata = VideoMetadata(duration_seconds=2.0, fps=30.0, frame_count=60, width=320, height=240)

        job_id = "test-yolo-flow-failed"
        job = video_job_store.add(
            job_id=job_id,
            owner_id="user1",
            filename="test.mp4",
            original_path=str(video_path),
            annotated_path=str(self.root / "annotated.mp4"),
            metadata=VideoMetadata(duration_seconds=2.0, fps=30.0, frame_count=60, width=320, height=240),
            venue_id="venue1",
            enable_abnormal_flow=True,
        )

        # Mock YOLO to succeed but flow to fail with an unexpected error
        with mock.patch("app.video.jobs._get_detector") as mock_get_detector:
            mock_detector = mock.MagicMock()
            mock_detector.name = "yolo11n"
            mock_detector.detect.return_value = []
            mock_get_detector.return_value = mock_detector

            # Mock compute_abnormal_flow to raise an unexpected error
            with mock.patch("app.video.jobs.compute_abnormal_flow") as mock_compute:
                mock_compute.side_effect = RuntimeError("Unexpected error")

                process_video_job(job_id)

            job = video_job_store.get_for_worker(job_id)
            self.assertEqual(job.status, "completed")

            result = VideoAnalysisResult.model_validate(job.result)
            self.assertIsNotNone(result.experimental_abnormal_flow)
            self.assertEqual(result.experimental_abnormal_flow.status, "failed")
            self.assertEqual(result.experimental_abnormal_flow.failure_code, "unexpected_error")
            self.assertIsNotNone(result.experimental_abnormal_flow.error_message)

    def test_yolo_fails_flow_not_run(self) -> None:
        """YOLO fails - flow should not be executed."""
        video_path = self._create_motion_frames(60, fps=30.0)
        metadata = VideoMetadata(duration_seconds=2.0, fps=30.0, frame_count=60, width=320, height=240)

        job_id = "test-yolo-fail"
        job = video_job_store.add(
            job_id=job_id,
            owner_id="user1",
            filename="test.mp4",
            original_path=str(video_path),
            annotated_path=str(self.root / "annotated.mp4"),
            metadata=metadata,
            venue_id="venue1",
            enable_abnormal_flow=True,
        )

        with mock.patch("app.video.jobs._get_detector") as mock_get_detector:
            mock_detector = mock.MagicMock()
            mock_detector.name = "yolo11n"
            mock_detector.detect.side_effect = RuntimeError("YOLO failed")
            mock_get_detector.return_value = mock_detector

            process_video_job(job_id)

            job = video_job_store.get_for_worker(job_id)
            self.assertEqual(job.status, "failed")
            self.assertIn("YOLO failed", job.error)

    def test_flow_disabled_not_requested(self) -> None:
        """Flow disabled - should return NOT_REQUESTED."""
        video_path = self._create_motion_frames(60, fps=30.0)
        metadata = VideoMetadata(duration_seconds=2.0, fps=30.0, frame_count=60, width=320, height=240)

        job_id = "test-flow-disabled"
        job = video_job_store.add(
            job_id=job_id,
            owner_id="user1",
            filename="test.mp4",
            original_path=str(video_path),
            annotated_path=str(self.root / "annotated.mp4"),
            metadata=metadata,
            venue_id="venue1",
            enable_abnormal_flow=False,  # Disabled
        )

        with mock.patch("app.video.jobs._get_detector") as mock_get_detector:
            mock_detector = mock.MagicMock()
            mock_detector.name = "yolo11n"
            mock_detector.detect.return_value = []
            mock_get_detector.return_value = mock_detector

            process_video_job(job_id)

            job = video_job_store.get_for_worker(job_id)
            self.assertEqual(job.status, "completed")

            result = VideoAnalysisResult.model_validate(job.result)
            self.assertIsNotNone(result.experimental_abnormal_flow)
            self.assertEqual(result.experimental_abnormal_flow.status, "not_requested")

    def test_zero_motion_result(self) -> None:
        """Zero-motion video produces COMPLETED with zero measurements."""
        video_path = self._create_stationary_frames(30, fps=30.0)
        metadata = VideoMetadata(duration_seconds=1.0, fps=30.0, frame_count=30, width=320, height=240)

        job_id = "test-zero-motion"
        job = video_job_store.add(
            job_id=job_id,
            owner_id="user1",
            filename="test.mp4",
            original_path=str(video_path),
            annotated_path=str(self.root / "annotated.mp4"),
            metadata=metadata,
            venue_id="venue1",
            enable_abnormal_flow=True,
        )

        with mock.patch("app.video.jobs._get_detector") as mock_get_detector:
            mock_detector = mock.MagicMock()
            mock_detector.name = "yolo11n"
            mock_detector.detect.return_value = []
            mock_get_detector.return_value = mock_detector

            process_video_job(job_id)

            job = video_job_store.get_for_worker(job_id)
            self.assertEqual(job.status, "completed")

            result = VideoAnalysisResult.model_validate(job.result)
            self.assertEqual(result.experimental_abnormal_flow.status, "completed")
            self.assertEqual(result.experimental_abnormal_flow.mean_magnitude, 0.0)
            self.assertIsNone(result.experimental_abnormal_flow.dominant_direction_deg)
            self.assertEqual(result.experimental_abnormal_flow.mean_directional_entropy, 0.0)

    def test_spatial_concentration_preserved(self) -> None:
        """Spatial concentration result is preserved when flow is added."""
        video_path = self._create_motion_frames(60, fps=30.0)
        metadata = VideoMetadata(duration_seconds=2.0, fps=30.0, frame_count=60, width=320, height=240)

        job_id = "test-spatial-preserved"
        job = video_job_store.add(
            job_id=job_id,
            owner_id="user1",
            filename="test.mp4",
            original_path=str(video_path),
            annotated_path=str(self.root / "annotated.mp4"),
            metadata=metadata,
            venue_id="venue1",
            enable_abnormal_flow=True,
        )

        with mock.patch("app.video.jobs._get_detector") as mock_get_detector:
            mock_detector = mock.MagicMock()
            mock_detector.name = "yolo11n"
            mock_detector.detect.return_value = [
                type("Detection", (), {"x1": 10, "y1": 10, "x2": 50, "y2": 50, "confidence": 0.9})()
            ]
            mock_get_detector.return_value = mock_detector

            process_video_job(job_id)

            job = video_job_store.get_for_worker(job_id)
            self.assertEqual(job.status, "completed")

            result = VideoAnalysisResult.model_validate(job.result)
            # Both experimental results should be present
            self.assertIsNotNone(result.experimental_spatial_concentration)
            self.assertIsNotNone(result.experimental_abnormal_flow)
            self.assertEqual(result.experimental_spatial_concentration.label, "experimental_spatial_concentration")
            self.assertEqual(result.experimental_abnormal_flow.label, "experimental_abnormal_flow")

    def test_legacy_yolo_only_behavior(self) -> None:
        """Legacy job without enable_abnormal_flow defaults to NOT_REQUESTED."""
        video_path = self._create_motion_frames(60, fps=30.0)
        metadata = VideoMetadata(duration_seconds=2.0, fps=30.0, frame_count=60, width=320, height=240)

        job_id = "test-legacy"
        job = video_job_store.add(
            job_id=job_id,
            owner_id="user1",
            filename="test.mp4",
            original_path=str(video_path),
            annotated_path=str(self.root / "annotated.mp4"),
            metadata=metadata,
            venue_id="venue1",
            # enable_abnormal_flow defaults to False
        )

        with mock.patch("app.video.jobs._get_detector") as mock_get_detector:
            mock_detector = mock.MagicMock()
            mock_detector.name = "yolo11n"
            mock_detector.detect.return_value = []
            mock_get_detector.return_value = mock_detector

            process_video_job(job_id)

            job = video_job_store.get_for_worker(job_id)
            self.assertEqual(job.status, "completed")

            result = VideoAnalysisResult.model_validate(job.result)
            # Should have NOT_REQUESTED since enable_abnormal_flow defaults to False
            self.assertEqual(result.experimental_abnormal_flow.status, "not_requested")

    def test_flow_zero_motion_completed(self) -> None:
        """Flow reports COMPLETED with zero motion, not FAILED."""
        video_path = self._create_stationary_frames(30, fps=30.0)
        metadata = VideoMetadata(duration_seconds=1.0, fps=30.0, frame_count=30, width=320, height=240)

        job_id = "test-zero-motion"
        job = video_job_store.add(
            job_id=job_id,
            owner_id="user1",
            filename="test.mp4",
            original_path=str(video_path),
            annotated_path=str(self.root / "annotated.mp4"),
            metadata=metadata,
            venue_id="venue1",
            enable_abnormal_flow=True,
        )

        with mock.patch("app.video.jobs._get_detector") as mock_get_detector:
            mock_detector = mock.MagicMock()
            mock_detector.name = "yolo11n"
            mock_detector.detect.return_value = []
            mock_get_detector.return_value = mock_detector

            process_video_job(job_id)

            job = video_job_store.get_for_worker(job_id)
            self.assertEqual(job.status, "completed")

            result = VideoAnalysisResult.model_validate(job.result)
            flow = result.experimental_abnormal_flow
            self.assertEqual(flow.status, "completed")
            self.assertEqual(flow.mean_magnitude, 0.0)
            self.assertIsNone(flow.dominant_direction_deg)
            self.assertEqual(flow.mean_directional_entropy, 0.0)
            self.assertGreater(flow.pairs_analyzed, 0)

    def test_config_precedence_explicit_true(self) -> None:
        """Explicit per-job true enables the flow pass."""
        video_path = self._create_motion_frames(30, fps=30.0)
        metadata = self._create_metadata(fps=30.0, frame_count=30, width=320, height=240)

        job_id = "test-config-explicit-true"
        job = video_job_store.add(
            job_id=job_id,
            owner_id="user1",
            filename="test.mp4",
            original_path=str(video_path),
            annotated_path=str(self.root / "annotated.mp4"),
            metadata=metadata,
            venue_id="venue1",
            enable_abnormal_flow=True,  # Explicit true
        )

        with mock.patch("app.video.jobs._get_detector") as mock_get_detector:
            mock_detector = mock.MagicMock()
            mock_detector.name = "yolo11n"
            mock_detector.detect.return_value = []
            mock_get_detector.return_value = mock_detector

            process_video_job(job_id)

            job = video_job_store.get_for_worker(job_id)
            self.assertEqual(job.status, "completed")
            result = VideoAnalysisResult.model_validate(job.result)
            self.assertEqual(result.experimental_abnormal_flow.status, "completed")

    def test_config_precedence_explicit_false(self) -> None:
        """Explicit per-job false disables the flow pass."""
        video_path = self._create_motion_frames(30, fps=30.0)
        metadata = self._create_metadata(fps=30.0, frame_count=30, width=320, height=240)

        job_id = "test-config-explicit-false"
        job = video_job_store.add(
            job_id=job_id,
            owner_id="user1",
            filename="test.mp4",
            original_path=str(video_path),
            annotated_path=str(self.root / "annotated.mp4"),
            metadata=metadata,
            venue_id="venue1",
            enable_abnormal_flow=False,  # Explicit false
        )

        with mock.patch("app.video.jobs._get_detector") as mock_get_detector:
            mock_detector = mock.MagicMock()
            mock_detector.name = "yolo11n"
            mock_detector.detect.return_value = []
            mock_get_detector.return_value = mock_detector

            process_video_job(job_id)

            job = video_job_store.get_for_worker(job_id)
            self.assertEqual(job.status, "completed")
            result = VideoAnalysisResult.model_validate(job.result)
            self.assertEqual(result.experimental_abnormal_flow.status, "not_requested")

    def test_config_precedence_global_default_false(self) -> None:
        """Omitted per-job value falls back to global default (false)."""
        video_path = self._create_motion_frames(30, fps=30.0)
        metadata = self._create_metadata(fps=30.0, frame_count=30, width=320, height=240)

        job_id = "test-config-global-default"
        job = video_job_store.add(
            job_id=job_id,
            owner_id="user1",
            filename="test.mp4",
            original_path=str(video_path),
            annotated_path=str(self.root / "annotated.mp4"),
            metadata=metadata,
            venue_id="venue1",
            # enable_abnormal_flow omitted, should default to global default (false)
        )

        with mock.patch("app.video.jobs._get_detector") as mock_get_detector:
            mock_detector = mock.MagicMock()
            mock_detector.name = "yolo11n"
            mock_detector.detect.return_value = []
            mock_get_detector.return_value = mock_detector

            process_video_job(job_id)

            job = video_job_store.get_for_worker(job_id)
            self.assertEqual(job.status, "completed")
            result = VideoAnalysisResult.model_validate(job.result)
            self.assertEqual(result.experimental_abnormal_flow.status, "not_requested")


if __name__ == "__main__":
    unittest.main()