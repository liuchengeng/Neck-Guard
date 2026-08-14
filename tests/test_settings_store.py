from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from utils import settings_store
from utils.settings_store import AppSettings, SettingsStore


class SettingsStoreTests(unittest.TestCase):
    def test_missing_settings_file_creates_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "settings.json"
            with patch.object(settings_store, "get_settings_path", return_value=settings_path):
                loaded = SettingsStore().load()

            self.assertEqual(loaded, AppSettings())
            self.assertEqual(loaded.front_camera_index, 1)
            self.assertEqual(loaded.side_camera_index, 0)
            self.assertEqual(loaded.sensitivity, "normal")
            self.assertEqual(loaded.side_visible_side, "auto")
            self.assertTrue(loaded.break_reminders_enabled)
            self.assertEqual(loaded.break_interval_minutes, 30)
            self.assertEqual(loaded.break_duration_seconds, 60)
            self.assertEqual(loaded.break_snooze_minutes, 10)
            self.assertTrue(settings_path.exists())
            payload = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["front_camera_index"], 1)
            self.assertEqual(payload["side_camera_index"], 0)
            self.assertEqual(payload["alert_trigger_seconds"], 3.0)
            self.assertTrue(payload["break_reminders_enabled"])
            self.assertEqual(payload["break_interval_minutes"], 30)
            self.assertEqual(payload["break_duration_seconds"], 60)
            self.assertEqual(payload["break_snooze_minutes"], 10)

    def test_non_object_json_falls_back_to_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "settings.json"
            settings_path.write_text("[]", encoding="utf-8")

            with patch.object(settings_store, "get_settings_path", return_value=settings_path):
                loaded = SettingsStore().load()

            self.assertEqual(loaded, AppSettings())
            normalized = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertIsInstance(normalized, dict)

    def test_load_ignores_unknown_keys_and_preserves_known_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "settings.json"
            settings_path.write_text(
                json.dumps(
                    {
                        "alert_trigger_seconds": 4.5,
                        "front_camera_index": 2,
                        "sensitivity": "high",
                        "side_visible_side": "right",
                        "break_reminders_enabled": False,
                        "break_interval_minutes": 45,
                        "break_duration_seconds": 90,
                        "break_snooze_minutes": 15,
                        "unknown": "ignored",
                    }
                ),
                encoding="utf-8",
            )

            with patch.object(settings_store, "get_settings_path", return_value=settings_path):
                loaded = SettingsStore().load()

            self.assertEqual(loaded.alert_trigger_seconds, 4.5)
            self.assertEqual(loaded.front_camera_index, 2)
            self.assertEqual(loaded.sensitivity, "high")
            self.assertEqual(loaded.side_visible_side, "right")
            self.assertFalse(loaded.break_reminders_enabled)
            self.assertEqual(loaded.break_interval_minutes, 45)
            self.assertEqual(loaded.break_duration_seconds, 90)
            self.assertEqual(loaded.break_snooze_minutes, 15)
            normalized = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertNotIn("unknown", normalized)

    def test_invalid_setting_values_fall_back_to_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "settings.json"
            settings_path.write_text(
                json.dumps(
                    {
                        "sensitivity": "extreme",
                        "side_visible_side": "center",
                        "break_reminders_enabled": "yes",
                        "break_interval_minutes": 1,
                        "break_duration_seconds": 5,
                        "break_snooze_minutes": 0,
                    }
                ),
                encoding="utf-8",
            )

            with patch.object(settings_store, "get_settings_path", return_value=settings_path):
                loaded = SettingsStore().load()

            self.assertEqual(loaded.sensitivity, "normal")
            self.assertEqual(loaded.side_visible_side, "auto")
            self.assertTrue(loaded.break_reminders_enabled)
            self.assertEqual(loaded.break_interval_minutes, 30)
            self.assertEqual(loaded.break_duration_seconds, 60)
            self.assertEqual(loaded.break_snooze_minutes, 10)

    def test_legacy_alert_trigger_default_is_migrated(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "settings.json"
            settings_path.write_text(
                json.dumps({"alert_trigger_seconds": 1.2}),
                encoding="utf-8",
            )

            with patch.object(settings_store, "get_settings_path", return_value=settings_path):
                loaded = SettingsStore().load()

            self.assertEqual(loaded.alert_trigger_seconds, 3.0)
            normalized = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertEqual(normalized["alert_trigger_seconds"], 3.0)

    def test_legacy_default_camera_pair_is_migrated_to_builtin_front(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "settings.json"
            settings_path.write_text(
                json.dumps(
                    {
                        "front_camera_index": 0,
                        "side_camera_index": 1,
                    }
                ),
                encoding="utf-8",
            )

            with patch.object(settings_store, "get_settings_path", return_value=settings_path):
                loaded = SettingsStore().load()

            self.assertEqual(loaded.front_camera_index, 1)
            self.assertEqual(loaded.side_camera_index, 0)
            normalized = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertEqual(normalized["front_camera_index"], 1)
            self.assertEqual(normalized["side_camera_index"], 0)


if __name__ == "__main__":
    unittest.main()
