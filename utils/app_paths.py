from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "NeckGuard"


def _env_path(name: str, fallback: Path) -> Path:
    value = os.environ.get(name)
    return Path(value) if value else fallback


def get_roaming_app_dir() -> Path:
    path = _env_path("APPDATA", Path.home() / "AppData" / "Roaming") / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_local_app_dir() -> Path:
    path = _env_path("LOCALAPPDATA", Path.home() / "AppData" / "Local") / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_settings_path() -> Path:
    return get_roaming_app_dir() / "settings.json"


def get_logs_dir() -> Path:
    path = get_local_app_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_models_dir() -> Path:
    path = get_local_app_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def get_entry_script() -> Path:
    return get_project_root() / "app.py"


def get_packaged_resource_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return get_project_root()


def find_bundled_model(filename: str) -> Path | None:
    resource_root = get_packaged_resource_root()
    candidates = (
        resource_root / "models" / filename,
        resource_root / "utils" / "config" / filename,
        get_project_root() / "utils" / "config" / filename,
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None
