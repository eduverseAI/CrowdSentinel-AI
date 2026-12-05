"""Dataset schema and integrity validator for CrowdSentinel benchmark annotations."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2

VALID_CATEGORIES = {"sparse", "medium", "dense"}


@dataclass(frozen=True)
class ValidationReport:
    valid: bool
    total_frames: int
    category_counts: dict[str, int]
    errors: list[str]
    warnings: list[str]


def validate_annotations_file(annotations_path: Path) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []
    category_counts = {"sparse": 0, "medium": 0, "dense": 0}

    if not annotations_path.is_file():
        return ValidationReport(
            valid=False,
            total_frames=0,
            category_counts=category_counts,
            errors=[f"Annotations file not found: {annotations_path}"],
            warnings=[],
        )

    try:
        raw: Any = json.loads(annotations_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return ValidationReport(
            valid=False,
            total_frames=0,
            category_counts=category_counts,
            errors=[f"Invalid JSON in annotations file: {exc}"],
            warnings=[],
        )

    if not isinstance(raw, dict) or not isinstance(raw.get("frames"), list):
        return ValidationReport(
            valid=False,
            total_frames=0,
            category_counts=category_counts,
            errors=["Root JSON must be an object containing a 'frames' list."],
            warnings=[],
        )

    base_dir = annotations_path.parent.resolve()
    frames = raw["frames"]
    seen_ids: set[str] = set()
    seen_paths: set[str] = set()

    for idx, item in enumerate(frames):
        prefix = f"frames[{idx}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix}: entry must be an object.")
            continue

        frame_id = item.get("frame_id")
        if not isinstance(frame_id, str) or not frame_id.strip():
            errors.append(f"{prefix}: missing or empty 'frame_id'.")
        elif frame_id in seen_ids:
            errors.append(f"{prefix}: duplicate frame_id '{frame_id}'.")
        else:
            seen_ids.add(frame_id)

        category = item.get("scene_category")
        if category not in VALID_CATEGORIES:
            errors.append(
                f"{prefix} ({frame_id}): invalid or missing scene_category '{category}' "
                f"(expected one of {sorted(VALID_CATEGORIES)})."
            )
        else:
            category_counts[category] += 1

        count = item.get("ground_truth_count")
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            errors.append(
                f"{prefix} ({frame_id}): ground_truth_count must be a non-negative integer, got {count!r}."
            )

        rel_path = item.get("image_path")
        img_w = img_h = None
        if not isinstance(rel_path, str) or not rel_path.strip():
            errors.append(f"{prefix} ({frame_id}): missing or empty 'image_path'.")
        else:
            resolved = (base_dir / rel_path).resolve()
            try:
                resolved.relative_to(base_dir)
            except ValueError:
                errors.append(
                    f"{prefix} ({frame_id}): image_path '{rel_path}' escapes dataset directory."
                )

            norm_key = str(resolved).lower()
            if norm_key in seen_paths:
                errors.append(
                    f"{prefix} ({frame_id}): inconsistent duplicate reference to image '{rel_path}'."
                )
            else:
                seen_paths.add(norm_key)

            if not resolved.is_file():
                errors.append(f"{prefix} ({frame_id}): missing image file '{resolved}'.")
            else:
                img = cv2.imread(str(resolved))
                if img is None or img.size == 0:
                    errors.append(f"{prefix} ({frame_id}): unreadable image '{resolved}'.")
                else:
                    img_h, img_w = img.shape[:2]
                    declared_w = item.get("width")
                    declared_h = item.get("height")
                    if declared_w is not None and declared_w != img_w:
                        errors.append(
                            f"{prefix} ({frame_id}): declared width {declared_w} != actual {img_w}."
                        )
                    if declared_h is not None and declared_h != img_h:
                        errors.append(
                            f"{prefix} ({frame_id}): declared height {declared_h} != actual {img_h}."
                        )

        boxes = item.get("ground_truth_boxes", [])
        if not isinstance(boxes, list):
            errors.append(f"{prefix} ({frame_id}): ground_truth_boxes must be a list.")
        else:
            for b_idx, box in enumerate(boxes):
                if (
                    not isinstance(box, list)
                    or len(box) != 4
                    or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in box)
                ):
                    errors.append(f"{prefix} ({frame_id}) box[{b_idx}]: must be [x1, y1, x2, y2].")
                    continue
                x1, y1, x2, y2 = box
                if x1 < 0 or y1 < 0 or x1 >= x2 or y1 >= y2:
                    errors.append(
                        f"{prefix} ({frame_id}) box[{b_idx}]: invalid box coordinates {box!r}."
                    )
                elif img_w is not None and img_h is not None and (x2 > img_w or y2 > img_h):
                    errors.append(
                        f"{prefix} ({frame_id}) box[{b_idx}]: box {box!r} exceeds image bounds ({img_w}x{img_h})."
                    )

    for cat, cnt in category_counts.items():
        if cnt == 0:
            warnings.append(f"Category '{cat}' has 0 annotated frames.")
        elif cnt < 10:
            warnings.append(f"Category '{cat}' has {cnt} frames (pilot target is 10-15).")

    return ValidationReport(
        valid=len(errors) == 0,
        total_frames=len(frames),
        category_counts=category_counts,
        errors=errors,
        warnings=warnings,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate CrowdSentinel benchmark annotations.")
    parser.add_argument(
        "--annotations",
        type=Path,
        default=Path(__file__).resolve().parent / "data" / "annotations.json",
    )
    args = parser.parse_args()
    report = validate_annotations_file(args.annotations)
    print(
        json.dumps(
            {
                "valid": report.valid,
                "total_frames": report.total_frames,
                "category_counts": report.category_counts,
                "errors": report.errors,
                "warnings": report.warnings,
            },
            indent=2,
        )
    )
    return 0 if report.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
