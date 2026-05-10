from __future__ import annotations

import os
from typing import Optional

import cv2
import numpy as np


class CameraCapture:
    _BACKEND_MAP = {
        "dshow": cv2.CAP_DSHOW,
        "msmf": cv2.CAP_MSMF,
        "any": cv2.CAP_ANY,
    }

    def __init__(
        self,
        camera_index: int = 0,
        width: Optional[int] = None,
        height: Optional[int] = None,
        preferred_backend: Optional[str] = None,
    ) -> None:
        self.camera_index = camera_index
        self.width = width
        self.height = height
        self.preferred_backend = preferred_backend.lower() if preferred_backend else None
        self.cap: Optional[cv2.VideoCapture] = None
        self.backend_name = "unknown"

    def open(self) -> bool:
        if self.cap is not None and self.cap.isOpened():
            return True

        for backend, backend_name in self._backend_candidates():
            cap = cv2.VideoCapture(self.camera_index, backend)
            if not cap.isOpened():
                cap.release()
                continue

            self.cap = cap
            self.backend_name = backend_name
            self._configure_capture()
            return True

        self.cap = None
        return False

    def _configure_capture(self) -> None:
        assert self.cap is not None

        if self.width is not None:
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(self.width))
        if self.height is not None:
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(self.height))
        self.cap.set(cv2.CAP_PROP_FPS, 30)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))

    @staticmethod
    def _backend_candidates_for_os() -> tuple[tuple[int, str], ...]:
        if os.name == "nt":
            return (
                (cv2.CAP_DSHOW, "dshow"),
                (cv2.CAP_MSMF, "msmf"),
                (cv2.CAP_ANY, "any"),
            )

        return ((cv2.CAP_ANY, "any"),)

    def _backend_candidates(self) -> tuple[tuple[int, str], ...]:
        candidates = list(self._backend_candidates_for_os())
        if self.preferred_backend is None:
            return tuple(candidates)

        preferred_value = self._BACKEND_MAP.get(self.preferred_backend)
        if preferred_value is None:
            return tuple(candidates)

        ordered = []
        seen = set()
        for backend, name in candidates:
            if backend == preferred_value and name not in seen:
                ordered.append((backend, name))
                seen.add(name)
        for backend, name in candidates:
            if name not in seen:
                ordered.append((backend, name))
                seen.add(name)
        return tuple(ordered)

    def read(self) -> tuple[bool, Optional[np.ndarray]]:
        if self.cap is None or not self.cap.isOpened():
            return False, None

        success, frame = self.cap.read()
        if not success:
            return False, None
        return True, frame

    def release(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None
