from __future__ import annotations

import unittest
from unittest.mock import patch

from camera.capture import CameraCapture


class CameraCaptureBackendTests(unittest.TestCase):
    def test_windows_backends_are_ordered_by_default_preference(self) -> None:
        with patch("camera.capture.os.name", "nt"):
            candidates = CameraCapture()._backend_candidates()

        self.assertEqual([name for _, name in candidates], ["dshow", "msmf", "any"])

    def test_preferred_backend_moves_to_front_without_duplicates(self) -> None:
        with patch("camera.capture.os.name", "nt"):
            candidates = CameraCapture(preferred_backend="msmf")._backend_candidates()

        self.assertEqual([name for _, name in candidates], ["msmf", "dshow", "any"])

    def test_unknown_preferred_backend_uses_platform_default_order(self) -> None:
        with patch("camera.capture.os.name", "nt"):
            candidates = CameraCapture(preferred_backend="missing")._backend_candidates()

        self.assertEqual([name for _, name in candidates], ["dshow", "msmf", "any"])

    def test_non_windows_uses_generic_backend_only(self) -> None:
        with patch("camera.capture.os.name", "posix"):
            candidates = CameraCapture(preferred_backend="dshow")._backend_candidates()

        self.assertEqual([name for _, name in candidates], ["any"])


if __name__ == "__main__":
    unittest.main()
