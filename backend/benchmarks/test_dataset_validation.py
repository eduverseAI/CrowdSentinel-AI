"""Synthetic-fixture unit tests for CrowdSentinel benchmark dataset validation.

NOTE: Uses tiny synthetic 64x64 test images created inside a temporary directory
strictly to test schema validation logic. Never used as real-world crowd evidence.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

BENCHMARKS_DIR = Path(__file__).resolve().parents[0]
if str(BENCHMARKS_DIR) not in sys.path:
    sys.path.insert(0, str(BENCHMARKS_DIR))

from validate_dataset import validate_annotations_file


class DatasetValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.frames_dir = self.root / "frames"
        self.frames_dir.mkdir(parents=True, exist_ok=True)
        for name in ("s1.png", "m1.png", "d1.png"):
            img = np.zeros((64, 64, 3), dtype=np.uint8)
            cv2.imwrite(str(self.frames_dir / name), img)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _write_manifest(self, payload: dict) -> Path:
        path = self.root / "annotations.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_valid_synthetic_fixture_passes(self) -> None:
        path = self._write_manifest(
            {
                "dataset_name": "synthetic_test_fixture",
                "frames": [
                    {
                        "frame_id": "s1",
                        "image_path": "frames/s1.png",
                        "scene_category": "sparse",
                        "width": 64,
                        "height": 64,
                        "ground_truth_count": 2,
                        "ground_truth_boxes": [[5, 5, 20, 40], [30, 10, 50, 55]],
                    },
                    {
                        "frame_id": "m1",
                        "image_path": "frames/m1.png",
                        "scene_category": "medium",
                        "width": 64,
                        "height": 64,
                        "ground_truth_count": 15,
                        "ground_truth_boxes": [],
                    },
                    {
                        "frame_id": "d1",
                        "image_path": "frames/d1.png",
                        "scene_category": "dense",
                        "width": 64,
                        "height": 64,
                        "ground_truth_count": 45,
                        "ground_truth_boxes": [],
                    },
                ],
            }
        )
        report = validate_annotations_file(path)
        self.assertTrue(report.valid, msg=f"Unexpected errors: {report.errors}")
        self.assertEqual(report.total_frames, 3)
        self.assertEqual(report.category_counts, {"sparse": 1, "medium": 1, "dense": 1})

    def test_detects_missing_file_negative_count_and_invalid_category(self) -> None:
        path = self._write_manifest(
            {
                "frames": [
                    {
                        "frame_id": "bad1",
                        "image_path": "frames/does_not_exist.png",
                        "scene_category": "unknown",
                        "ground_truth_count": -3,
                        "ground_truth_boxes": [],
                    }
                ]
            }
        )
        report = validate_annotations_file(path)
        self.assertFalse(report.valid)
        joined = "\n".join(report.errors)
        self.assertIn("missing image file", joined)
        self.assertIn("scene_category", joined)
        self.assertIn("ground_truth_count", joined)

    def test_detects_duplicate_ids_duplicate_paths_and_bad_boxes(self) -> None:
        path = self._write_manifest(
            {
                "frames": [
                    {
                        "frame_id": "dup",
                        "image_path": "frames/s1.png",
                        "scene_category": "sparse",
                        "width": 64,
                        "height": 64,
                        "ground_truth_count": 1,
                        "ground_truth_boxes": [[50, 10, 20, 40], [10, 10, 70, 50]],
                    },
                    {
                        "frame_id": "dup",
                        "image_path": "frames/s1.png",
                        "scene_category": "sparse",
                        "ground_truth_count": True,
                        "ground_truth_boxes": [],
                    },
                ]
            }
        )
        report = validate_annotations_file(path)
        self.assertFalse(report.valid)
        joined = "\n".join(report.errors)
        self.assertIn("duplicate frame_id", joined)
        self.assertIn("duplicate reference to image", joined)
        self.assertIn("invalid box coordinates", joined)
        self.assertIn("exceeds image bounds", joined)
        self.assertIn("ground_truth_count", joined)


if __name__ == "__main__":
    unittest.main()
