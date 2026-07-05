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
            self.assertTrue(settings_path.exists())
            payload = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["alert_trigger_seconds"], 3.0)

    def test_load_ignores_unknown_keys_and_preserves_known_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "settings.json"
            settings_path.write_text(
                json.dumps(
                    {
                        "alert_trigger_seconds": 4.5,
                        "front_camera_index": 2,
                        "unknown": "ignored",
                    }
                ),
                encoding="utf-8",
            )

            with patch.object(settings_store, "get_settings_path", return_value=settings_path):
                loaded = SettingsStore().load()

            self.assertEqual(loaded.alert_trigger_seconds, 4.5)
            self.assertEqual(loaded.front_camera_index, 2)
            normalized = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertNotIn("unknown", normalized)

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


if __name__ == "__main__":
    unittest.main()
