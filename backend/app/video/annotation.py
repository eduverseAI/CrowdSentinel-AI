import cv2
import numpy as np
from numpy.typing import NDArray

from app.video.detectors.base import Detection, Frame


def annotate_frame(frame: Frame, detections: list[Detection]) -> Frame:
    annotated = frame.copy()
    for detection in detections:
        cv2.rectangle(
            annotated,
            (detection.x1, detection.y1),
            (detection.x2, detection.y2),
            (48, 158, 111),
            2,
        )
        label = f"Person {detection.confidence:.2f}"
        label_y = max(18, detection.y1 - 7)
        cv2.putText(
            annotated,
            label,
            (detection.x1, label_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            annotated,
            label,
            (detection.x1, label_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (32, 113, 78),
            1,
            cv2.LINE_AA,
        )
    return annotated
