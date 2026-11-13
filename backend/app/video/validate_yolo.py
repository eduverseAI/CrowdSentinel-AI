import argparse
import csv
import math
import sys
import time
from pathlib import Path
from typing import Sequence

import cv2

from app.video.annotation import annotate_frame
from app.video.detectors.base import Detection, PersonDetector
from app.video.detectors.yolo_onnx import YoloOnnxPersonDetector
from app.video.frame_extraction import resize_for_inference


def _timestamp_key(timestamp: float) -> str:
    return f"{timestamp:.6f}"


def _read_ground_truth(path: Path) -> dict[str, int]:
    with path.open("r", encoding="utf-8-sig", newline="") as ground_truth_file:
        reader = csv.DictReader(ground_truth_file)
        if reader.fieldnames is None or not {
            "timestamp",
            "ground_truth_count",
        }.issubset(reader.fieldnames):
            raise ValueError(
                "Ground-truth CSV must have 'timestamp' and "
                "'ground_truth_count' columns."
            )

        counts: dict[str, int] = {}
        for line_number, row in enumerate(reader, start=2):
            try:
                timestamp_text = (row["timestamp"] or "").strip()
                count_text = (row["ground_truth_count"] or "").strip()
                timestamp = float(timestamp_text)
                count = int(count_text)
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Invalid timestamp or ground_truth_count on CSV line {line_number}."
                ) from error
            if (
                not math.isfinite(timestamp)
                or timestamp < 0
                or count < 0
                or not count_text.isdecimal()
            ):
                raise ValueError(
                    f"Invalid timestamp or ground_truth_count on CSV line {line_number}."
                )
            key = _timestamp_key(timestamp)
            if key in counts:
                raise ValueError(
                    f"Duplicate ground-truth timestamp {timestamp_text!r}."
                )
            counts[key] = count
    return counts


def validate_video_frames(
    *,
    video_path: Path,
    timestamps: Sequence[float],
    output_dir: Path,
    detector: PersonDetector | None = None,
    ground_truth: dict[str, int] | None = None,
) -> tuple[Path, float | None]:
    if not timestamps:
        raise ValueError("Provide at least one timestamp.")
    if any(not math.isfinite(timestamp) or timestamp < 0 for timestamp in timestamps):
        raise ValueError("Timestamps must be finite, non-negative seconds.")
    timestamp_keys = [_timestamp_key(timestamp) for timestamp in timestamps]
    if len(set(timestamp_keys)) != len(timestamp_keys):
        raise ValueError("Timestamps must be unique to six decimal places.")
    if ground_truth is not None:
        missing = [key for key in timestamp_keys if key not in ground_truth]
        if missing:
            raise ValueError(
                "Ground-truth CSV is missing selected timestamp(s): "
                + ", ".join(missing)
            )

    capture = cv2.VideoCapture(str(video_path))
    try:
        if not capture.isOpened():
            raise ValueError(f"Could not open video: {video_path}")
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        if not math.isfinite(fps) or fps <= 0 or frame_count <= 0:
            raise ValueError("Video FPS or frame count is invalid.")

        samples: list[tuple[float, int, int, int, list[float], float]] = []
        resolved: list[tuple[float, int]] = []
        for requested_timestamp in timestamps:
            frame_index = round(requested_timestamp * fps)
            if frame_index < 0 or frame_index >= frame_count:
                raise ValueError(
                    f"Timestamp {requested_timestamp:g}s is outside the video "
                    f"(last frame is at {(frame_count - 1) / fps:.6f}s)."
                )
            resolved.append((requested_timestamp, frame_index))

        output_dir.mkdir(parents=True, exist_ok=True)
        active_detector = detector if detector is not None else YoloOnnxPersonDetector()
        for requested_timestamp, frame_index in resolved:
            if not capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index):
                raise RuntimeError(f"Could not seek to video frame {frame_index}.")
            success, source_frame = capture.read()
            if not success or source_frame is None:
                raise RuntimeError(f"Could not decode video frame {frame_index}.")

            frame = resize_for_inference(source_frame)
            height, width = frame.shape[:2]
            started = time.perf_counter()
            detections = active_detector.detect(frame)
            processing_seconds = time.perf_counter() - started

            annotated = annotate_frame(frame, detections)
            cv2.putText(
                annotated,
                f"Predicted persons: {len(detections)}",
                (10, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (255, 255, 255),
                3,
                cv2.LINE_AA,
            )
            cv2.putText(
                annotated,
                f"Predicted persons: {len(detections)}",
                (10, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (20, 20, 20),
                1,
                cv2.LINE_AA,
            )
            cv2.putText(
                annotated,
                "EXPERIMENTAL VALIDATION - NOT CERTIFIED MODEL ACCURACY",
                (10, max(12, height - 14)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (255, 255, 255),
                3,
                cv2.LINE_AA,
            )
            cv2.putText(
                annotated,
                "EXPERIMENTAL VALIDATION - NOT CERTIFIED MODEL ACCURACY",
                (10, max(12, height - 14)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (20, 20, 20),
                1,
                cv2.LINE_AA,
            )
            image_name = (
                f"frame_{frame_index:08d}_t"
                f"{_timestamp_key(requested_timestamp).replace('.', '_')}.jpg"
            )
            image_path = output_dir / image_name
            if not cv2.imwrite(str(image_path), annotated):
                raise RuntimeError(f"Could not write annotated image: {image_path}")
            samples.append(
                (
                    requested_timestamp,
                    frame_index,
                    width,
                    height,
                    [detection.confidence for detection in detections],
                    processing_seconds,
                    image_name,
                )
            )
    finally:
        capture.release()

    absolute_errors = (
        [
            abs(
                len(confidences)
                - ground_truth[_timestamp_key(requested_timestamp)]
            )
            for requested_timestamp, _, _, _, confidences, _, _ in samples
        ]
        if ground_truth is not None
        else []
    )
    overall_mae = (
        sum(absolute_errors) / len(absolute_errors) if absolute_errors else None
    )

    report_path = output_dir / "experimental_validation.csv"
    with report_path.open("w", encoding="utf-8", newline="") as report_file:
        writer = csv.writer(report_file)
        writer.writerow(
            [
                "result_type",
                "requested_timestamp_seconds",
                "timestamp_seconds",
                "frame_index",
                "annotated_image",
                "predicted_person_count",
                "detection_confidence_scores",
                "image_width",
                "image_height",
                "processing_time_seconds",
                "ground_truth_count",
                "absolute_count_error",
                "overall_mae",
                "label",
            ]
        )
        for index, sample in enumerate(samples):
            (
                requested_timestamp,
                frame_index,
                width,
                height,
                confidences,
                processing_seconds,
                image_name,
            ) = sample
            actual_timestamp = frame_index / fps
            truth = (
                ground_truth[_timestamp_key(requested_timestamp)]
                if ground_truth is not None
                else ""
            )
            error = absolute_errors[index] if absolute_errors else ""
            writer.writerow(
                [
                    "frame",
                    f"{requested_timestamp:.6f}",
                    f"{actual_timestamp:.6f}",
                    frame_index,
                    image_name,
                    len(confidences),
                    ";".join(f"{confidence:.6f}" for confidence in confidences),
                    width,
                    height,
                    f"{processing_seconds:.6f}",
                    truth,
                    error,
                    f"{overall_mae:.6f}" if overall_mae is not None else "",
                    "EXPERIMENTAL VALIDATION - NOT CERTIFIED MODEL ACCURACY",
                ]
            )
        if overall_mae is not None:
            writer.writerow(
                [
                    "summary",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    f"{overall_mae:.6f}",
                    "MAE over selected frames with manually supplied counts",
                ]
            )

    return report_path, overall_mae


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Experimental validation of the production YOLO11n detector on "
            "selected video frames; results are not certified model accuracy."
        )
    )
    parser.add_argument("video", type=Path, help="Path to the input video.")
    parser.add_argument(
        "--timestamp",
        type=float,
        action="append",
        required=True,
        help="Timestamp in seconds to inspect; repeat for multiple frames.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Directory for annotated frames and CSV (defaults beside the video).",
    )
    parser.add_argument(
        "--ground-truth",
        type=Path,
        help="Optional CSV with timestamp,ground_truth_count columns.",
    )
    args = parser.parse_args(argv)
    if args.output_dir is None:
        args.output_dir = args.video.with_name(f"{args.video.stem}_validation")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        ground_truth = (
            _read_ground_truth(args.ground_truth)
            if args.ground_truth is not None
            else None
        )
        report_path, overall_mae = validate_video_frames(
            video_path=args.video,
            timestamps=args.timestamp,
            output_dir=args.output_dir,
            ground_truth=ground_truth,
        )
    except (cv2.error, OSError, RuntimeError, ValueError) as error:
        print(f"Validation failed: {error}", file=sys.stderr)
        return 1

    print("EXPERIMENTAL VALIDATION - NOT CERTIFIED MODEL ACCURACY")
    print(f"CSV report: {report_path}")
    if overall_mae is not None:
        print(f"MAE over selected frames: {overall_mae:.6f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
