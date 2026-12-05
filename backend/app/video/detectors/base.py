from dataclasses import dataclass
from typing import Protocol, TypeAlias

import numpy as np
from numpy.typing import NDArray

Frame: TypeAlias = NDArray[np.uint8]


@dataclass(frozen=True)
class Detection:
    x1: int
    y1: int
    x2: int
    y2: int
    confidence: float


class InvalidFrameError(ValueError):
    """Raised when a video frame is invalid and cannot be processed."""
    pass


class PersonDetector(Protocol):
    name: str

    def detect(self, frame: Frame) -> list[Detection]: ...


class RemoteInferenceClient(Protocol):
    def detect_people(self, frame: Frame) -> list[Detection]: ...


class RemoteInferenceAdapter:
    def __init__(self, client: RemoteInferenceClient) -> None:
        self._client = client

    @property
    def name(self) -> str:
        return "Configured remote person detector"

    def detect(self, frame: Frame) -> list[Detection]:
        return self._client.detect_people(frame)
