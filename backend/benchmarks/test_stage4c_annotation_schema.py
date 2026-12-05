"""Unit tests for Stage 4C annotation export schema and Stage 4B dataset compatibility."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

BENCHMARKS_DIR = Path(__file__).resolve().parent
if str(BENCHMARKS_DIR) not in sys.path:
    sys.path.insert(0, str(BENCHMARKS_DIR))

from validate_dataset import validate_annotations_file

DATA_DIR = BENCHMARKS_DIR / "data"
WORKSHEET_PATH = DATA_DIR / "stage4b_annotation_worksheet.json"


def validate_stage4c_extended_fields(payload: dict) -> list[str]:
    """Verify Stage 4C head_points and uncertain_regions invariants."""
    errors: list[str] = []
    frames = payload.get("frames", [])
    for idx, item in enumerate(frames):
        fid = item.get("frame_id", f"frames[{idx}]")
        w = item.get("width", 0)
        h = item.get("height", 0)
        points = item.get("head_points", [])
        if not isinstance(points, list):
            errors.append(f"{fid}: head_points must be a list.")
            continue
        for p_idx, pt in enumerate(points):
            x, y = pt.get("x"), pt.get("y")
            if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                errors.append(f"{fid} point[{p_idx}]: non-numeric coordinates.")
            elif x < 0 or y < 0 or x >= w or y >= h:
                errors.append(f"{fid} point[{p_idx}]: ({x}, {y}) out of bounds ({w}x{h}).")

        gt_count = item.get("ground_truth_count")
        vis_count = item.get("manually_annotated_visible_person_count")
        if gt_count != len(points) or vis_count != len(points):
            errors.append(
                f"{fid}: count mismatch gt={gt_count}, visible={vis_count}, points={len(points)}."
            )

        for u_idx, reg in enumerate(item.get("uncertain_regions", [])):
            x1, y1, x2, y2 = reg.get("x1"), reg.get("y1"), reg.get("x2"), reg.get("y2")
            if x1 < 0 or y1 < 0 or x2 > w or y2 > h or x1 >= x2 or y1 >= y2:
                errors.append(f"{fid} uncertain[{u_idx}]: invalid bounds {reg!r}.")
    return errors


class Stage4CAnnotationSchemaTests(unittest.TestCase):
    def test_stage4b_worksheet_converts_and_passes_validator(self) -> None:
        worksheet = json.loads(WORKSHEET_PATH.read_text(encoding="utf-8"))
        self.assertEqual(len(worksheet["frames"]), 8)

        exported = {
            "dataset_name": "crowdsentinel_stage4b_manual_eval_v1",
            "frames": [
                {
                    "frame_id": f["frame_id"],
                    "image_path": f["image_path"].replace("benchmarks/data/", ""),
                    "scene_category": "dense",
                    "width": f["width"],
                    "height": f["height"],
                    "ground_truth_count": 2 if i == 0 else 0,
                    "manually_annotated_visible_person_count": 2 if i == 0 else 0,
                    "ground_truth_boxes": [],
                    "timestamp_seconds": f["timestamp_seconds"],
                    "head_points": [{"x": 100.5, "y": 200.25}, {"x": 150.0, "y": 210.0}] if i == 0 else [],
                    "uncertain_regions": (
                        [{"x1": 10, "y1": 20, "x2": 120, "y2": 90, "note": "Occluded rear row"}]
                        if i == 0
                        else []
                    ),
                    "annotation_status": "in_progress" if i == 0 else "unannotated",
                }
                for i, f in enumerate(worksheet["frames"])
            ],
        }

        tmp_export = DATA_DIR / "_tmp_stage4c_schema_test.json"
        try:
            tmp_export.write_text(json.dumps(exported, indent=2), encoding="utf-8")
            report = validate_annotations_file(tmp_export)
            self.assertTrue(report.valid, msg=f"Validator errors: {report.errors}")
            self.assertEqual(report.total_frames, 8)
            ext_errors = validate_stage4c_extended_fields(exported)
            self.assertEqual(ext_errors, [])
        finally:
            tmp_export.unlink(missing_ok=True)

    def test_rejects_out_of_bounds_points_and_count_mismatch(self) -> None:
        bad_payload = {
            "frames": [
                {
                    "frame_id": "bad_frame",
                    "width": 848,
                    "height": 478,
                    "ground_truth_count": 5,
                    "manually_annotated_visible_person_count": 1,
                    "head_points": [{"x": 900, "y": 100}],
                    "uncertain_regions": [{"x1": 100, "y1": 100, "x2": 50, "y2": 200, "note": "bad"}],
                }
            ]
        }
        errors = validate_stage4c_extended_fields(bad_payload)
        self.assertEqual(len(errors), 3)


if __name__ == "__main__":
    unittest.main()
