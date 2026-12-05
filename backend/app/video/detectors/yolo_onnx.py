import hashlib
import os
import tempfile
from pathlib import Path
from threading import Lock
from urllib.request import Request, urlopen

import cv2
import numpy as np
import onnxruntime as ort

from app.video.config import MODEL_PATH, MODEL_SHA256, MODEL_URL
from app.video.detectors.base import Detection, Frame, InvalidFrameError

_download_lock = Lock()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as model_file:
        for chunk in iter(lambda: model_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download_default_model() -> Path:
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _download_lock:
        if MODEL_PATH.exists():
            if _file_sha256(MODEL_PATH) != MODEL_SHA256:
                raise RuntimeError(
                    "The cached YOLO11n model checksum is invalid. Remove the model file and retry."
                )
            return MODEL_PATH

        descriptor, temporary_name = tempfile.mkstemp(
            prefix="yolo11n-", suffix=".download", dir=MODEL_PATH.parent
        )
        os.close(descriptor)
        temporary_path = Path(temporary_name)
        digest = hashlib.sha256()
        try:
            request = Request(
                MODEL_URL,
                headers={"User-Agent": "CrowdSentinel-VideoAnalysis/1.0"},
            )
            with urlopen(request, timeout=60) as response, temporary_path.open(
                "wb"
            ) as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
                    digest.update(chunk)

            if digest.hexdigest() != MODEL_SHA256:
                raise RuntimeError(
                    "The downloaded YOLO11n model did not match its expected SHA-256 checksum."
                )
            temporary_path.replace(MODEL_PATH)
        finally:
            temporary_path.unlink(missing_ok=True)
    return MODEL_PATH


class YoloOnnxPersonDetector:
    name = "Ultralytics YOLO11n (COCO person class)"

    def __init__(self, model_path: Path | None = None) -> None:
        configured_path = model_path or MODEL_PATH
        if configured_path == MODEL_PATH and not configured_path.exists():
            configured_path = _download_default_model()
        if not configured_path.is_file():
            raise FileNotFoundError(
                f"YOLO model file not found: {configured_path}. "
                "Set VIDEO_YOLO_MODEL_PATH or allow the pinned default model to download."
            )

        try:
            self._session = ort.InferenceSession(
                str(configured_path),
                providers=["CPUExecutionProvider"],
            )
            inputs = self._session.get_inputs()
            if not inputs:
                raise RuntimeError("ONNX model has no input tensors.")
            self._input_name = inputs[0].name
        except Exception as exc:
            raise RuntimeError(
                f"Failed to load YOLO11n ONNX model with ONNX Runtime: {exc}"
            ) from exc

    def detect(self, frame: Frame) -> list[Detection]:
        # Validate input frame
        if frame is None or frame.size == 0:
            raise InvalidFrameError("Input frame is None or empty")
        if frame.ndim != 3 or frame.shape[2] != 3:
            raise InvalidFrameError("Frame must be a 3-channel image")
        height, width = frame.shape[:2]
        if height <= 0 or width <= 0:
            raise InvalidFrameError("Frame dimensions must be positive")

        scale = min(640 / width, 640 / height)
        resized_width = round(width * scale)
        resized_height = round(height * scale)
        if resized_width <= 0 or resized_height <= 0:
            raise InvalidFrameError("Resized dimensions must be positive")
        resized = cv2.resize(
            frame, (resized_width, resized_height), interpolation=cv2.INTER_LINEAR
        )
        if resized.size == 0 or resized.shape[:2] != (resized_height, resized_width):
            raise InvalidFrameError("Resized frame is invalid")

        canvas = np.full((640, 640, 3), 114, dtype=np.uint8)
        offset_x = (640 - resized_width) // 2
        offset_y = (640 - resized_height) // 2
        canvas[
            offset_y : offset_y + resized_height,
            offset_x : offset_x + resized_width,
        ] = resized

        blob = cv2.dnn.blobFromImage(
            canvas, scalefactor=1 / 255.0, size=(640, 640), swapRB=True
        )
        if blob.size == 0 or blob.shape != (1, 3, 640, 640):
            raise InvalidFrameError("Failed to create valid input blob")
        try:
            outputs = self._session.run(None, {self._input_name: blob})
        except Exception as exc:
            raise RuntimeError(f"ONNX Runtime inference failed: {exc}") from exc
        if not outputs:
            raise RuntimeError("ONNX Runtime returned no outputs.")
        output = np.asarray(outputs[0])
        if output.ndim == 3:
            output = output[0]
        if output.ndim != 2:
            raise RuntimeError(
                f"Unsupported YOLO11n ONNX output shape: {output.shape!r}."
            )
        if output.shape[0] < output.shape[1]:
            output = output.transpose()
        if output.shape[1] < 5:
            raise RuntimeError(
                f"Unsupported YOLO11n ONNX output shape: {output.shape!r}."
            )

        boxes: list[list[int]] = []
        confidences: list[float] = []
        for row in output:
            confidence = float(row[4])
            if confidence < 0.25:
                continue

            center_x, center_y, box_width, box_height = map(float, row[:4])
            left = round((center_x - box_width / 2 - offset_x) / scale)
            top = round((center_y - box_height / 2 - offset_y) / scale)
            right = round((center_x + box_width / 2 - offset_x) / scale)
            bottom = round((center_y + box_height / 2 - offset_y) / scale)

            left = max(0, min(width - 1, left))
            top = max(0, min(height - 1, top))
            right = max(left + 1, min(width, right))
            bottom = max(top + 1, min(height, bottom))
            boxes.append([left, top, right - left, bottom - top])
            confidences.append(confidence)

        indices = cv2.dnn.NMSBoxes(boxes, confidences, 0.25, 0.45)
        if len(indices) == 0:
            return []

        detections: list[Detection] = []
        for raw_index in np.asarray(indices).reshape(-1):
            index = int(raw_index)
            left, top, box_width, box_height = boxes[index]
            detections.append(
                Detection(
                    x1=left,
                    y1=top,
                    x2=left + box_width,
                    y2=top + box_height,
                    confidence=confidences[index],
                )
            )
        return detections
