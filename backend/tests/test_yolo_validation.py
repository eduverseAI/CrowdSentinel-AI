import csv
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from app.video.detectors.base import Detection, InvalidFrameError
from app.video.detectors.yolo_onnx import YoloOnnxPersonDetector
from app.video.validate_yolo import validate_video_frames


class FixedDetector:
    name = "Test detector"

    def detect(self, frame: np.ndarray) -> list[Detection]:
        self.last_shape = frame.shape
        return [Detection(5, 5, 20, 30, 0.875)]


class YoloValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_directory.name)
        self.video_path = self.root / "sample.mp4"
        writer = cv2.VideoWriter(
            str(self.video_path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            4.0,
            (64, 48),
        )
        self.assertTrue(writer.isOpened())
        for index in range(8):
            writer.write(np.full((48, 64, 3), index * 20, dtype=np.uint8))
        writer.release()

    def tearDown(self) -> None:
        self.temp_directory.cleanup()

    def test_selected_frames_are_annotated_and_reported_with_mae(self) -> None:
        detector = FixedDetector()
        output_dir = self.root / "results"
        report_path, mae = validate_video_frames(
            video_path=self.video_path,
            timestamps=[0.25, 1.25],
            output_dir=output_dir,
            detector=detector,
            ground_truth={"0.250000": 2, "1.250000": 1},
        )

        self.assertEqual(mae, 0.5)
        first_image = output_dir / "frame_00000001_t0_250000.jpg"
        second_image = output_dir / "frame_00000005_t1_250000.jpg"
        self.assertTrue(first_image.is_file())
        self.assertTrue(second_image.is_file())
        self.assertEqual(detector.last_shape, (48, 64, 3))

        with report_path.open(encoding="utf-8", newline="") as report_file:
            rows = list(csv.DictReader(report_file))
        frame_rows = [row for row in rows if row["result_type"] == "frame"]
        summary_rows = [row for row in rows if row["result_type"] == "summary"]
        self.assertEqual(len(frame_rows), 2)
        self.assertEqual(frame_rows[0]["timestamp_seconds"], "0.250000")
        self.assertEqual(frame_rows[0]["annotated_image"], first_image.name)
        self.assertEqual(frame_rows[0]["predicted_person_count"], "1")
        self.assertEqual(frame_rows[0]["detection_confidence_scores"], "0.875000")
        self.assertEqual(frame_rows[0]["image_width"], "64")
        self.assertEqual(frame_rows[0]["image_height"], "48")
        self.assertEqual(frame_rows[0]["absolute_count_error"], "1")
        self.assertEqual(summary_rows[0]["overall_mae"], "0.500000")
        self.assertIn("NOT CERTIFIED", frame_rows[0]["label"])

        annotated = cv2.imread(str(first_image), cv2.IMREAD_COLOR)
        self.assertIsNotNone(annotated)
        self.assertEqual(annotated.shape, (48, 64, 3))

    def test_rejects_timestamp_past_video_end(self) -> None:
        with self.assertRaisesRegex(ValueError, "outside the video"):
            validate_video_frames(
                video_path=self.video_path,
                timestamps=[2.0],
                output_dir=self.root / "results",
                detector=FixedDetector(),
            )

    def test_requires_ground_truth_for_each_selected_timestamp(self) -> None:
        with self.assertRaisesRegex(ValueError, "missing selected timestamp"):
            validate_video_frames(
                video_path=self.video_path,
                timestamps=[0.25, 1.25],
                output_dir=self.root / "results",
                detector=FixedDetector(),
                ground_truth={"0.250000": 1},
            )


class YoloOnnxDetectorTests(unittest.TestCase):
    """Tests for YoloOnnxPersonDetector edge case handling."""

    def test_detect_raises_on_none_frame(self):
        """Detector should raise InvalidFrameError when given None frame."""
        model_path = Path("models/yolo11n.onnx")
        if not model_path.exists():
            self.skipTest("Model not available")
        detector = YoloOnnxPersonDetector()
        with self.assertRaises(InvalidFrameError):
            detector.detect(None)

    def test_detect_raises_on_empty_array(self):
        """Detector should raise InvalidFrameError when given empty array."""
        model_path = Path("models/yolo11n.onnx")
        if not model_path.exists():
            self.skipTest("Model not available")
        detector = YoloOnnxPersonDetector()
        empty_frame = np.array([], dtype=np.uint8)
        with self.assertRaises(InvalidFrameError):
            detector.detect(empty_frame)

    def test_detect_raises_on_zero_dim_frame(self):
        """Detector should raise InvalidFrameError when given frame with zero dimensions."""
        model_path = Path("models/yolo11n.onnx")
        if not model_path.exists():
            self.skipTest("Model not available")
        detector = YoloOnnxPersonDetector()
        # Frame with zero height
        frame_zero_h = np.zeros((0, 100, 3), dtype=np.uint8)
        with self.assertRaises(InvalidFrameError):
            detector.detect(frame_zero_h)
        # Frame with zero width
        frame_zero_w = np.zeros((100, 0, 3), dtype=np.uint8)
        with self.assertRaises(InvalidFrameError):
            detector.detect(frame_zero_w)

    def test_detect_raises_on_wrong_channels(self):
        """Detector should raise InvalidFrameError when given frame with wrong channel count."""
        model_path = Path("models/yolo11n.onnx")
        if not model_path.exists():
            self.skipTest("Model not available")
        detector = YoloOnnxPersonDetector()
        # Grayscale (1 channel)
        frame_1ch = np.zeros((100, 100, 1), dtype=np.uint8)
        with self.assertRaises(InvalidFrameError):
            detector.detect(frame_1ch)
        # 4 channels (RGBA)
        frame_4ch = np.zeros((100, 100, 4), dtype=np.uint8)
        with self.assertRaises(InvalidFrameError):
            detector.detect(frame_4ch)

    def test_detect_handles_large_frame(self):
        """Detector should handle large frames without crashing."""
        model_path = Path("models/yolo11n.onnx")
        if not model_path.exists():
            self.skipTest("Model not available")
        detector = YoloOnnxPersonDetector()
        # Create a frame that would cause resize issues (extremely large)
        # This tests the bounds checking after resize
        frame = np.zeros((10000, 10000, 3), dtype=np.uint8)
        result = detector.detect(frame)
        # Should not crash, may return empty or valid detections
        self.assertIsInstance(result, list)


if __name__ == "__main__":
    unittest.main()
