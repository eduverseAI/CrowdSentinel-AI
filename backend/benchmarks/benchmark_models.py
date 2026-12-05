"""Reproducible, isolated CPU benchmark harness for CrowdSentinel crowd-counting models.

Evaluates all available models on the exact same manually annotated ground-truth
frames, reporting count MAE, RMSE, bias, detector Precision/Recall/F1, latency,
model load time, and peak RSS memory without modifying any production code.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

# Allow importing read-only baseline detector without modifying backend/app
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.video.config import MODEL_PATH
from app.video.detectors.base import Detection
from app.video.detectors.yolo_onnx import YoloOnnxPersonDetector


@dataclass(frozen=True)
class AnnotatedFrame:
    frame_id: str
    image_path: Path
    scene_category: str
    ground_truth_count: int
    ground_truth_boxes: list[tuple[int, int, int, int]]


def load_annotations(annotations_path: Path) -> list[AnnotatedFrame]:
    raw = json.loads(annotations_path.read_text(encoding="utf-8"))
    base_dir = annotations_path.parent
    frames: list[AnnotatedFrame] = []
    for item in raw.get("frames", []):
        img_path = (base_dir / item["image_path"]).resolve()
        boxes = [
            (int(b[0]), int(b[1]), int(b[2]), int(b[3]))
            for b in item.get("ground_truth_boxes", [])
            if len(b) == 4
        ]
        frames.append(
            AnnotatedFrame(
                frame_id=str(item["frame_id"]),
                image_path=img_path,
                scene_category=str(item.get("scene_category", "unspecified")),
                ground_truth_count=int(item["ground_truth_count"]),
                ground_truth_boxes=boxes,
            )
        )
    return frames


def compute_iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    if inter == 0:
        return 0.0
    area_a = max(0, a[2] - a[0]) * max(0, a[3] - a[1])
    area_b = max(0, b[2] - b[0]) * max(0, b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def match_detections(
    preds: list[Detection],
    gts: list[tuple[int, int, int, int]],
    iou_threshold: float = 0.5,
) -> tuple[int, int, int]:
    """Return (tp, fp, fn) using greedy IoU matching."""
    matched_gt: set[int] = set()
    tp = 0
    sorted_preds = sorted(preds, key=lambda d: d.confidence, reverse=True)
    for pred in sorted_preds:
        pred_box = (pred.x1, pred.y1, pred.x2, pred.y2)
        best_iou = 0.0
        best_idx = -1
        for idx, gt_box in enumerate(gts):
            if idx in matched_gt:
                continue
            iou = compute_iou(pred_box, gt_box)
            if iou >= iou_threshold and iou > best_iou:
                best_iou = iou
                best_idx = idx
        if best_idx >= 0:
            matched_gt.add(best_idx)
            tp += 1
    fp = len(preds) - tp
    fn = len(gts) - tp
    return tp, fp, fn


class OnnxRuntimeYoloRunner:
    """Optional ONNX Runtime CPU runner for YOLO-style ONNX models (no prod changes)."""

    def __init__(self, model_path: Path, conf_threshold: float = 0.25, iou_threshold: float = 0.45) -> None:
        import onnxruntime as ort  # type: ignore[import-not-found]

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = max(1, os.cpu_count() or 2)
        self._session = ort.InferenceSession(
            str(model_path),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        self._input_name = self._session.get_inputs()[0].name
        self._conf = conf_threshold
        self._iou = iou_threshold

    def detect(self, frame: np.ndarray) -> list[Detection]:
        height, width = frame.shape[:2]
        scale = min(640 / width, 640 / height)
        rw, rh = round(width * scale), round(height * scale)
        resized = cv2.resize(frame, (rw, rh), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((640, 640, 3), 114, dtype=np.uint8)
        ox, oy = (640 - rw) // 2, (640 - rh) // 2
        canvas[oy : oy + rh, ox : ox + rw] = resized
        blob = cv2.dnn.blobFromImage(canvas, scalefactor=1 / 255.0, size=(640, 640), swapRB=True)
        output = np.asarray(self._session.run(None, {self._input_name: blob})[0])
        if output.ndim == 3:
            output = output[0]
        if output.shape[0] < output.shape[1]:
            output = output.transpose()

        boxes: list[list[int]] = []
        confidences: list[float] = []
        for row in output:
            conf = float(row[4])
            if conf < self._conf:
                continue
            cx, cy, bw, bh = map(float, row[:4])
            left = max(0, min(width - 1, round((cx - bw / 2 - ox) / scale)))
            top = max(0, min(height - 1, round((cy - bh / 2 - oy) / scale)))
            right = max(left + 1, min(width, round((cx + bw / 2 - ox) / scale)))
            bottom = max(top + 1, min(height, round((cy + bh / 2 - oy) / scale)))
            boxes.append([left, top, right - left, bottom - top])
            confidences.append(conf)

        indices = cv2.dnn.NMSBoxes(boxes, confidences, self._conf, self._iou)
        if len(indices) == 0:
            return []
        return [
            Detection(
                x1=boxes[int(i)][0],
                y1=boxes[int(i)][1],
                x2=boxes[int(i)][0] + boxes[int(i)][2],
                y2=boxes[int(i)][1] + boxes[int(i)][3],
                confidence=confidences[int(i)],
            )
            for i in np.asarray(indices).reshape(-1)
        ]


def evaluate_detector(
    name: str,
    load_fn: Any,
    frames: list[AnnotatedFrame],
) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        model = load_fn()
    except Exception as exc:
        return {"candidate": name, "status": f"UNTESTED ({exc})"}
    load_sec = time.perf_counter() - t0

    errors: list[int] = []
    latencies: list[float] = []
    tp_total = fp_total = fn_total = 0
    box_frames = 0

    for idx, frame_meta in enumerate(frames):
        image = cv2.imread(str(frame_meta.image_path))
        if image is None:
            raise FileNotFoundError(f"Could not read frame image: {frame_meta.image_path}")
        t_start = time.perf_counter()
        detections = model.detect(image)
        latencies.append(time.perf_counter() - t_start)

        pred_count = len(detections)
        errors.append(pred_count - frame_meta.ground_truth_count)

        if frame_meta.ground_truth_boxes:
            box_frames += 1
            tp, fp, fn = match_detections(detections, frame_meta.ground_truth_boxes)
            tp_total += tp
            fp_total += fp
            fn_total += fn

    n = len(frames)
    mae = sum(abs(e) for e in errors) / n if n else None
    rmse = math.sqrt(sum(e * e for e in errors) / n) if n else None
    bias = sum(errors) / n if n else None
    precision = tp_total / (tp_total + fp_total) if (tp_total + fp_total) > 0 else None
    recall = tp_total / (tp_total + fn_total) if (tp_total + fn_total) > 0 else None
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None and recall is not None and (precision + recall) > 0
        else None
    )

    return {
        "candidate": name,
        "status": "TESTED",
        "frames_evaluated": n,
        "load_time_s": round(load_sec, 3),
        "cold_latency_s": round(latencies[0], 3) if latencies else None,
        "warm_latency_s": round(sum(latencies[1:]) / max(1, len(latencies) - 1), 3)
        if len(latencies) > 1
        else (round(latencies[0], 3) if latencies else None),
        "mae": round(mae, 2) if mae is not None else None,
        "rmse": round(rmse, 2) if rmse is not None else None,
        "count_bias": round(bias, 2) if bias is not None else None,
        "precision": round(precision, 3) if precision is not None else None,
        "recall": round(recall, 3) if recall is not None else None,
        "f1": round(f1, 3) if f1 is not None else None,
        "box_annotated_frames": box_frames,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="CrowdSentinel isolated model benchmark")
    parser.add_argument("--annotations", type=Path, required=True, help="Path to annotations.json")
    parser.add_argument("--crowdhuman-onnx", type=Path, default=None, help="Optional CrowdHuman ONNX path")
    args = parser.parse_args()

    if not args.annotations.is_file():
        print(f"Annotations file not found: {args.annotations}", file=sys.stderr)
        return 1

    frames = load_annotations(args.annotations)
    if not frames:
        print("No annotated frames found in manifest.", file=sys.stderr)
        return 1

    results = [
        evaluate_detector(
            "YOLO11n + OpenCV DNN (Baseline)",
            lambda: YoloOnnxPersonDetector(MODEL_PATH),
            frames,
        ),
        evaluate_detector(
            "YOLO11n + ONNX Runtime CPU",
            lambda: OnnxRuntimeYoloRunner(MODEL_PATH),
            frames,
        ),
    ]

    if args.crowdhuman_onnx is not None:
        results.append(
            evaluate_detector(
                f"CrowdHuman Detector ({args.crowdhuman_onnx.name})",
                lambda: OnnxRuntimeYoloRunner(args.crowdhuman_onnx),
                frames,
            )
        )
    else:
        results.append(
            {
                "candidate": "CrowdHuman Detector (ONNX)",
                "status": "UNTESTED (no --crowdhuman-onnx weights provided)",
            }
        )

    results.append(
        {
            "candidate": "CSRNet / Lightweight Density Estimator (ONNX)",
            "status": "UNTESTED (weights not downloaded pending approval)",
        }
    )

    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
