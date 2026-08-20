from __future__ import annotations

import threading
import unittest
from unittest.mock import Mock, patch

import cv2

from runtime.monitoring_session import BREAK_STEPS, SessionSnapshot
from runtime.app_controller import AppController
from runtime.preview_renderer import CALIBRATION_BUTTON_BOUNDS
from runtime.settings_window import (
    SETTINGS_WINDOW_HEIGHT,
    SETTINGS_WINDOW_WIDTH,
    settings_window_dimensions,
)
from runtime.tray_controller import MAX_TRAY_TITLE_LENGTH, TrayController
from utils.settings_store import AppSettings


class FakeSettingsStore:
    def __init__(self) -> None:
        self.saved: list[AppSettings] = []

    def save(self, settings: AppSettings) -> None:
        self.saved.append(settings)


class FakeSession:
    def __init__(self) -> None:
        self.updated: list[AppSettings] = []
        self.calibration_requests = 0
        self.break_start_notify_values: list[bool] = []
        self.snooze_requests = 0

    @property
    def preview_calibration_button_bounds(self) -> tuple[int, int, int, int]:
        return CALIBRATION_BUTTON_BOUNDS

    def update_settings(self, settings: AppSettings) -> None:
        self.updated.append(settings)

    def request_calibration(self) -> bool:
        self.calibration_requests += 1
        return True

    def start_break_now(self, now: float | None = None, *, notify: bool = True) -> None:
        del now
        self.break_start_notify_values.append(notify)

    def snooze_break(self) -> None:
        self.snooze_requests += 1


class FakeBreakWindow:
    def __init__(self) -> None:
        self.shown: list[tuple[str, AppSettings]] = []
        self.close_count = 0

    def show_or_update(self, snapshot: SessionSnapshot, settings: AppSettings) -> None:
        self.shown.append((snapshot.break_state, settings))

    def close(self) -> None:
        self.close_count += 1


class AppControllerSettingsTests(unittest.TestCase):
    def build_controller(self, settings: AppSettings) -> AppController:
        controller = AppController.__new__(AppController)
        controller.settings = settings
        controller.settings_store = FakeSettingsStore()
        controller.session = FakeSession()
        controller._preview_lock = threading.Lock()
        controller._preview_visible = settings.show_preview
        controller._break_window = FakeBreakWindow()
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

    def test_preview_starts_visible_even_after_previous_hide(self) -> None:
        settings = AppSettings(show_preview=False, start_to_tray=True)

        self.assertTrue(AppController._initial_preview_visible(settings))

    def test_preview_calibration_button_requests_calibration(self) -> None:
        controller = self.build_controller(AppSettings())
        x1, y1, x2, y2 = CALIBRATION_BUTTON_BOUNDS

        controller._handle_preview_mouse(
            cv2.EVENT_LBUTTONUP,
            (x1 + x2) // 2,
            (y1 + y2) // 2,
            0,
            None,
        )

        self.assertEqual(controller.session.calibration_requests, 1)

    def test_preview_mouse_ignores_clicks_outside_calibration_button(self) -> None:
        controller = self.build_controller(AppSettings())

        controller._handle_preview_mouse(cv2.EVENT_LBUTTONUP, 10, 10, 0, None)

        self.assertEqual(controller.session.calibration_requests, 0)

    def test_break_window_opens_for_due_or_active_break(self) -> None:
        controller = self.build_controller(AppSettings())

        controller._sync_break_window(make_snapshot(break_state="due"))
        controller._sync_break_window(make_snapshot(break_state="active", break_seconds_remaining=42.0))
        controller._sync_break_window(make_snapshot(break_state="idle"))

        self.assertEqual([item[0] for item in controller._break_window.shown], ["due", "active"])
        self.assertEqual(controller._break_window.close_count, 1)

    def test_break_popup_auto_start_suppresses_duplicate_notification(self) -> None:
        controller = self.build_controller(AppSettings())

        controller._handle_break_popup_start()

        self.assertEqual(controller.session.break_start_notify_values, [False])

    def test_settings_window_reserves_space_for_all_sections_and_actions(self) -> None:
        self.assertEqual(
            settings_window_dimensions(400, 600, 1920, 1080),
            (SETTINGS_WINDOW_WIDTH, SETTINGS_WINDOW_HEIGHT),
        )
        self.assertEqual(settings_window_dimensions(741, 979, 2560, 1440), (741, 979))
        self.assertEqual(settings_window_dimensions(741, 979, 1366, 768), (741, 688))


def make_snapshot(**overrides: object) -> SessionSnapshot:
    values = {
        "mode": "monitoring",
        "status_message": "Current posture is stable.",
        "tray_state": "green",
        "paused": False,
        "all_streams_online": True,
        "front_online": True,
        "side_online": True,
        "front_camera_index": 1,
        "side_camera_index": 0,
        "front_backend": "dshow",
        "side_backend": "dshow",
        "front_analysis": None,
        "side_analysis": None,
        "current_alert_message": None,
        "primary_guidance": None,
        "secondary_guidance": None,
        "guidance_level": "normal",
        "break_state": "idle",
        "break_seconds_remaining": None,
        "next_break_due_seconds": 1800.0,
        "break_duration_seconds": 60,
        "break_steps": BREAK_STEPS,
        "calibration_duration_seconds": 5.0,
        "calibration_seconds_remaining": None,
    }
    values.update(overrides)
    return SessionSnapshot(**values)


class TrayControllerMenuTests(unittest.TestCase):
    def test_tray_title_is_capped_for_windows_tooltip_limit(self) -> None:
        title = TrayController._tray_title("Missing required points: " + "left eye outer, " * 40)

        self.assertLessEqual(len(title), MAX_TRAY_TITLE_LENGTH)
        self.assertTrue(title.startswith("NeckGuard | "))
        self.assertTrue(title.endswith("..."))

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

    def test_tray_calibration_is_disabled_until_both_cameras_are_online(self) -> None:
        tray = TrayController.__new__(TrayController)
        tray._lock = threading.Lock()
        tray._snapshot = make_snapshot(
            mode="waiting_cameras",
            all_streams_online=False,
            front_online=False,
        )
        tray._preview_visible = True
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

        calibration_item = next(
            item for item in tray._build_menu() if item.text == "Start Calibration"
        )

        self.assertFalse(calibration_item.enabled)


if __name__ == "__main__":
    unittest.main()
