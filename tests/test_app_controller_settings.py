from __future__ import annotations

import threading
import unittest
from unittest.mock import Mock, patch

from runtime.app_controller import AppController
from runtime.tray_controller import TrayController
from utils.settings_store import AppSettings


class FakeSettingsStore:
    def __init__(self) -> None:
        self.saved: list[AppSettings] = []

    def save(self, settings: AppSettings) -> None:
        self.saved.append(settings)


class FakeSession:
    def __init__(self) -> None:
        self.updated: list[AppSettings] = []

    def update_settings(self, settings: AppSettings) -> None:
        self.updated.append(settings)


class AppControllerSettingsTests(unittest.TestCase):
    def build_controller(self, settings: AppSettings) -> AppController:
        controller = AppController.__new__(AppController)
        controller.settings = settings
        controller.settings_store = FakeSettingsStore()
        controller.session = FakeSession()
        controller._preview_lock = threading.Lock()
        controller._preview_visible = settings.show_preview
        return controller

    def test_save_settings_syncs_windows_startup_when_autostart_changes(self) -> None:
        controller = self.build_controller(AppSettings(auto_start=False))
        updated = AppSettings(auto_start=True)

        with patch("runtime.app_controller.set_startup_enabled") as set_startup:
            controller._handle_save_settings(updated)

        set_startup.assert_called_once_with(True)
        self.assertEqual(controller.settings, updated)
        self.assertEqual(controller.settings_store.saved, [updated])
        self.assertEqual(controller.session.updated, [updated])

    def test_save_settings_does_not_sync_windows_startup_when_unchanged(self) -> None:
        controller = self.build_controller(AppSettings(auto_start=True))
        updated = AppSettings(auto_start=True, alert_trigger_seconds=4.0)

        with patch("runtime.app_controller.set_startup_enabled") as set_startup:
            controller._handle_save_settings(updated)

        set_startup.assert_not_called()
        self.assertEqual(controller.settings_store.saved, [updated])
        self.assertEqual(controller.session.updated, [updated])

    def test_show_preview_handler_only_opens_preview(self) -> None:
        controller = self.build_controller(AppSettings(show_preview=False))

        controller._handle_show_preview()
        controller._handle_show_preview()

        self.assertTrue(controller._get_preview_visible())
        self.assertTrue(controller.settings.show_preview)
        self.assertEqual(len(controller.settings_store.saved), 1)
        self.assertTrue(all(settings.show_preview for settings in controller.settings_store.saved))


class TrayControllerMenuTests(unittest.TestCase):
    def test_open_preview_is_default_tray_action(self) -> None:
        tray = TrayController.__new__(TrayController)
        tray._lock = threading.Lock()
        tray._snapshot = None
        tray._preview_visible = False
        tray._autostart_enabled = False
        tray._on_start_calibration = Mock()
        tray._on_start_break = Mock()
        tray._on_snooze_break = Mock()
        tray._on_toggle_pause = Mock()
        tray._on_show_preview = Mock()
        tray._on_toggle_preview = Mock()
        tray._on_open_settings = Mock()
        tray._on_toggle_autostart = Mock()
        tray._on_open_logs = Mock()
        tray._on_exit = Mock()

        items = list(tray._build_menu())
        default_items = [item.text for item in items if item.default]

        self.assertEqual(default_items, ["Open Preview"])


if __name__ == "__main__":
    unittest.main()
