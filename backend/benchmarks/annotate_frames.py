"""Lightweight local frame-extraction & manual annotation helper for CrowdSentinel benchmarks.

Keeps original footage private (reads locally, writes only selected frames and
counts/boxes to backend/benchmarks/data/annotations.json).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2


def extract_frames(
    video_path: Path,
    output_dir: Path,
    *,
    interval_seconds: float = 2.0,
    max_frames: int = 15,
    prefix: str = "frame",
) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    step = max(1, round(fps * interval_seconds))
    saved: list[Path] = []
    idx = 0

    try:
        while len(saved) < max_frames:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % step == 0:
                out_path = output_dir / f"{prefix}_{len(saved) + 1:02d}.jpg"
                cv2.imwrite(str(out_path), frame)
                saved.append(out_path)
            idx += 1
    finally:
        cap.release()
    return saved


def annotate_interactively(image_paths: list[Path], category: str, annotations_file: Path) -> None:
    if annotations_file.is_file():
        manifest = json.loads(annotations_file.read_text(encoding="utf-8"))
    else:
        manifest = {"dataset_name": "crowdsentinel_pilot_v1", "frames": []}

    existing_ids = {item["frame_id"] for item in manifest["frames"]}
    base_dir = annotations_file.parent

    for img_path in image_paths:
        frame_id = img_path.stem
        if frame_id in existing_ids:
            continue

        img = cv2.imread(str(img_path))
        if img is None:
            continue

        boxes: list[list[int]] = []
        points: list[tuple[int, int]] = []
        drag_start: tuple[int, int] | None = None

        def redraw() -> None:
            canvas = img.copy()
            for x1, y1, x2, y2 in boxes:
                cv2.rectangle(canvas, (x1, y1), (x2, y2), (56, 189, 248), 2)
            for px, py in points:
                cv2.circle(canvas, (px, py), 4, (52, 211, 153), -1)
            total = len(boxes) + len(points)
            cv2.putText(
                canvas,
                f"{frame_id} [{category}] count={total} | Click=point, Drag=box, Z=undo, Enter=save, S=skip",
                (10, 24),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (255, 255, 255),
                2,
            )
            cv2.imshow("CrowdSentinel Annotator", canvas)

        def on_mouse(event: int, x: int, y: int, _flags: int, _param: object) -> None:
            nonlocal drag_start
            if event == cv2.EVENT_LBUTTONDOWN:
                drag_start = (x, y)
            elif event == cv2.EVENT_LBUTTONUP and drag_start is not None:
                x0, y0 = drag_start
                drag_start = None
                if abs(x - x0) < 6 and abs(y - y0) < 6:
                    points.append((x, y))
                else:
                    boxes.append([min(x0, x), min(y0, y), max(x0, x), max(y0, y)])
                redraw()

        cv2.namedWindow("CrowdSentinel Annotator", cv2.WINDOW_NORMAL)
        cv2.setMouseCallback("CrowdSentinel Annotator", on_mouse)
        redraw()

        while True:
            key = cv2.waitKey(0) & 0xFF
            if key in (13, 10):  # Enter = save
                rel = img_path.resolve().relative_to(base_dir.resolve()).as_posix()
                img_h, img_w = img.shape[:2]
                manifest["frames"].append(
                    {
                        "frame_id": frame_id,
                        "image_path": rel,
                        "scene_category": category,
                        "width": int(img_w),
                        "height": int(img_h),
                        "ground_truth_count": len(boxes) + len(points),
                        "ground_truth_boxes": boxes,
                    }
                )
                annotations_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
                break
            elif key in (ord("z"), ord("Z")):
                if boxes:
                    boxes.pop()
                elif points:
                    points.pop()
                redraw()
            elif key in (ord("s"), ord("S"), 27):
                break

    cv2.destroyAllWindows()


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract and annotate benchmark frames locally.")
    parser.add_argument("--video", type=Path, help="Optional private local video to extract frames from")
    parser.add_argument("--category", choices=["sparse", "medium", "dense"], default="medium")
    parser.add_argument("--interval", type=float, default=2.0, help="Seconds between extracted frames")
    parser.add_argument("--max-frames", type=int, default=15)
    parser.add_argument("--extract-only", action="store_true", help="Only extract frames without opening GUI")
    args = parser.parse_args()

    data_dir = Path(__file__).resolve().parent / "data"
    frames_dir = data_dir / "frames"
    annotations_file = data_dir / "annotations.json"

    if args.video:
        extracted = extract_frames(
            args.video,
            frames_dir,
            interval_seconds=args.interval,
            max_frames=args.max_frames,
            prefix=args.category,
        )
        print(f"Extracted {len(extracted)} frames to {frames_dir}")
        if args.extract_only:
            return 0
        annotate_interactively(extracted, args.category, annotations_file)
    else:
        images = sorted(frames_dir.glob("*.jpg")) + sorted(frames_dir.glob("*.png"))
        if not images:
            print(f"No images found in {frames_dir}. Provide --video or place frames there.")
            return 1
        annotate_interactively(images, args.category, annotations_file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
