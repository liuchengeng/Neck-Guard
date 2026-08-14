from __future__ import annotations

import ctypes
import os

DEFAULT_WINDOWS_DPI = 96


def enable_dpi_awareness() -> None:
    if os.name != "nt":
        return

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass

    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def get_system_dpi_scale() -> float:
    if os.name != "nt":
        return 1.0
    try:
        dpi = int(ctypes.windll.user32.GetDpiForSystem())
    except (AttributeError, OSError, ValueError):
        return 1.0
    return max(1.0, min(2.0, dpi / DEFAULT_WINDOWS_DPI))
