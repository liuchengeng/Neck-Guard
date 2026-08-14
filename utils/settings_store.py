from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from typing import Literal

from utils.app_paths import get_settings_path

LEGACY_DEFAULT_ALERT_TRIGGER_SECONDS = 1.2
LEGACY_DEFAULT_FRONT_CAMERA_INDEX = 0
LEGACY_DEFAULT_SIDE_CAMERA_INDEX = 1
DEFAULT_FRONT_CAMERA_INDEX = 1
DEFAULT_SIDE_CAMERA_INDEX = 0
DEFAULT_BREAK_INTERVAL_MINUTES = 30
DEFAULT_BREAK_DURATION_SECONDS = 60
DEFAULT_BREAK_SNOOZE_MINUTES = 10
Sensitivity = Literal["low", "normal", "high"]
SideVisibleSide = Literal["auto", "left", "right"]
VALID_SENSITIVITIES = {"low", "normal", "high"}
VALID_SIDE_VISIBLE_SIDES = {"auto", "left", "right"}


@dataclass(frozen=True)
class AppSettings:
    front_camera_index: int = DEFAULT_FRONT_CAMERA_INDEX
    side_camera_index: int = DEFAULT_SIDE_CAMERA_INDEX
    front_camera_backend: str = "dshow"
    side_camera_backend: str = "dshow"
    side_visible_side: SideVisibleSide = "auto"
    camera_width: int = 640
    camera_height: int = 480
    sensitivity: Sensitivity = "normal"
    auto_start: bool = False
    start_to_tray: bool = True
    show_preview: bool = False
    analysis_interval_seconds: float = 0.12
    preview_max_fps: float = 15.0
    alert_trigger_seconds: float = 3.0
    alert_repeat_seconds: float = 60.0
    recovery_reset_seconds: float = 10.0
    alert_cooldown_seconds: float = 8.0
    monitoring_grace_seconds: float = 1.0
    calibration_arming_seconds: float = 1.0
    calibration_duration_seconds: float = 5.0
    calibration_allowed_unstable_seconds: float = 0.5
    calibration_min_valid_ratio: float = 0.7
    calibration_min_valid_samples: int = 30
    reconnect_interval_seconds: float = 2.0
    hotkey: str = "<ctrl>+<alt>+c"
    notification_sound_enabled: bool = True
    notification_volume_percent: int = 70
    break_reminders_enabled: bool = True
    break_interval_minutes: int = DEFAULT_BREAK_INTERVAL_MINUTES
    break_duration_seconds: int = DEFAULT_BREAK_DURATION_SECONDS
    break_snooze_minutes: int = DEFAULT_BREAK_SNOOZE_MINUTES


class SettingsStore:
    def __init__(self) -> None:
        self.path = get_settings_path()
        self._lock = threading.RLock()

    def load(self) -> AppSettings:
        defaults = AppSettings()
        if not self.path.exists():
            self.save(defaults)
            return defaults

        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self.save(defaults)
            return defaults
        if not isinstance(payload, dict):
            self.save(defaults)
            return defaults

        allowed_keys = {field.name for field in AppSettings.__dataclass_fields__.values()}
        normalized = {key: value for key, value in payload.items() if key in allowed_keys}
        if normalized.get("alert_trigger_seconds") == LEGACY_DEFAULT_ALERT_TRIGGER_SECONDS:
            normalized["alert_trigger_seconds"] = defaults.alert_trigger_seconds
        if (
            normalized.get("front_camera_index") == LEGACY_DEFAULT_FRONT_CAMERA_INDEX
            and normalized.get("side_camera_index") == LEGACY_DEFAULT_SIDE_CAMERA_INDEX
        ):
            normalized["front_camera_index"] = defaults.front_camera_index
            normalized["side_camera_index"] = defaults.side_camera_index
        if normalized.get("sensitivity") not in VALID_SENSITIVITIES:
            normalized.pop("sensitivity", None)
        if normalized.get("side_visible_side") not in VALID_SIDE_VISIBLE_SIDES:
            normalized.pop("side_visible_side", None)
        if not isinstance(normalized.get("break_reminders_enabled", defaults.break_reminders_enabled), bool):
            normalized.pop("break_reminders_enabled", None)
        self._normalize_int_range(normalized, "break_interval_minutes", 5, 240)
        self._normalize_int_range(normalized, "break_duration_seconds", 10, 600)
        self._normalize_int_range(normalized, "break_snooze_minutes", 1, 120)
        settings = AppSettings(**{**asdict(defaults), **normalized})
        self.save(settings)
        return settings

    def save(self, settings: AppSettings) -> None:
        encoded = json.dumps(asdict(settings), ensure_ascii=False, indent=2)
        temporary_path = self.path.with_suffix(f"{self.path.suffix}.tmp")
        with self._lock:
            temporary_path.write_text(encoded, encoding="utf-8")
            temporary_path.replace(self.path)

    @staticmethod
    def _normalize_int_range(
        values: dict[str, object],
        key: str,
        minimum: int,
        maximum: int,
    ) -> None:
        if key not in values:
            return
        value = values[key]
        if isinstance(value, bool):
            values.pop(key, None)
            return
        try:
            normalized = int(value)
        except (TypeError, ValueError):
            values.pop(key, None)
            return
        if normalized < minimum or normalized > maximum:
            values.pop(key, None)
            return
        values[key] = normalized
