from __future__ import annotations

import os
import sys
from pathlib import Path

from utils.app_paths import APP_NAME, get_entry_script

try:
    import winreg
except ImportError:  # pragma: no cover - winreg is Windows only.
    winreg = None

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def get_launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable)}"'

    executable = Path(sys.executable)
    pythonw = executable.with_name("pythonw.exe")
    if pythonw.exists():
        executable = pythonw

    return f'"{executable}" "{get_entry_script()}"'


def is_startup_enabled() -> bool:
    if winreg is None:
        return False

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, APP_NAME)
            return value == get_launch_command()
    except OSError:
        return False


def set_startup_enabled(enabled: bool) -> None:
    if winreg is None:
        return

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        RUN_KEY,
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        if enabled:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, get_launch_command())
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass


def open_in_explorer(path: Path) -> None:
    os.startfile(str(path))
