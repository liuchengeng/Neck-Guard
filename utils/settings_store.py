from __future__ import annotations

import json
from dataclasses import asdict, dataclass

from utils.app_paths import get_settings_path

LEGACY_DEFAULT_ALERT_TRIGGER_SECONDS = 1.2


@dataclass(frozen=True)
class AppSettings:
    front_camera_index: int = 0
    side_camera_index: int = 1
    front_camera_backend: str = "dshow"
    side_camera_backend: str = "dshow"
    camera_width: int = 640
    camera_height: int = 480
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


class SettingsStore:
    def __init__(self) -> None:
        self.path = get_settings_path()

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

        allowed_keys = {field.name for field in AppSettings.__dataclass_fields__.values()}
        normalized = {key: value for key, value in payload.items() if key in allowed_keys}
        if normalized.get("alert_trigger_seconds") == LEGACY_DEFAULT_ALERT_TRIGGER_SECONDS:
            normalized["alert_trigger_seconds"] = defaults.alert_trigger_seconds
        settings = AppSettings(**{**asdict(defaults), **normalized})
        self.save(settings)
        return settings

    def save(self, settings: AppSettings) -> None:
        self.path.write_text(
            json.dumps(asdict(settings), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
