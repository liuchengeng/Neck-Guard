from __future__ import annotations

import logging
import threading
import time
from dataclasses import replace

import cv2
from pynput import keyboard

from runtime.monitoring_session import MonitoringSession, NotificationEvent
from runtime.preview_renderer import WINDOW_NAME
from runtime.settings_window import SettingsWindow
from runtime.tray_controller import TrayController
from utils.app_paths import get_logs_dir
from utils.logging_setup import configure_logging
from utils.settings_store import AppSettings, SettingsStore
from utils.windows_integration import (
    is_startup_enabled,
    open_in_explorer,
    set_startup_enabled,
)
from utils.windows_ui import enable_dpi_awareness

try:
    import winsound
except ImportError:  # pragma: no cover - winsound is Windows only.
    winsound = None

LOGGER = logging.getLogger(__name__)
SYNC_INTERVAL_SECONDS = 0.25


class AppController:
    def __init__(self) -> None:
        enable_dpi_awareness()
        self.logs_dir = configure_logging()
        self.settings_store = SettingsStore()
        loaded_settings = self.settings_store.load()
        actual_startup = is_startup_enabled()
        if loaded_settings.auto_start != actual_startup:
            loaded_settings = replace(loaded_settings, auto_start=actual_startup)
            self.settings_store.save(loaded_settings)

        self.settings = loaded_settings
        self.session = MonitoringSession(self.settings)
        self._stop_event = threading.Event()
        self._preview_lock = threading.Lock()
        self._preview_visible = self.settings.show_preview or not self.settings.start_to_tray
        self._sync_thread = threading.Thread(target=self._sync_loop, name="UiSync", daemon=True)
        self._preview_thread = threading.Thread(target=self._preview_loop, name="Preview", daemon=True)
        self._hotkeys = keyboard.GlobalHotKeys({self.settings.hotkey: self._handle_hotkey_calibrate})
        self._settings_window = SettingsWindow(
            on_save_settings=self._handle_save_settings,
            default_alert_trigger_seconds=3.0,
        )
        self._tray = TrayController(
            on_start_calibration=self._handle_tray_calibrate,
            on_start_break=self._handle_start_break,
            on_snooze_break=self._handle_snooze_break,
            on_toggle_pause=self._handle_toggle_pause,
            on_show_preview=self._handle_show_preview,
            on_toggle_preview=self._handle_toggle_preview,
            on_open_settings=self._handle_open_settings,
            on_toggle_autostart=self._handle_toggle_autostart,
            on_open_logs=self._handle_open_logs,
            on_exit=self.stop,
        )

    def run(self) -> None:
        LOGGER.info("Starting NeckGuard daily-use app")
        self.session.start()
        self._sync_thread.start()
        self._preview_thread.start()
        self._hotkeys.start()
        self._tray.run()

    def stop(self) -> None:
        if self._stop_event.is_set():
            return

        LOGGER.info("Stopping NeckGuard")
        self._stop_event.set()
        try:
            self._hotkeys.stop()
        except Exception:  # pragma: no cover - hotkey backend teardown varies.
            LOGGER.exception("Failed to stop hotkeys cleanly")

        self._tray.stop()
        self._join_thread(self._sync_thread, timeout=1.0)
        self._join_thread(self._preview_thread, timeout=1.5)
        self.session.stop()
        self._destroy_preview_window()

    def _sync_loop(self) -> None:
        while not self._stop_event.is_set():
            snapshot = self.session.get_snapshot()
            self._tray.update(
                snapshot,
                preview_visible=self._get_preview_visible(),
                autostart_enabled=self.settings.auto_start,
            )
            for event in self.session.drain_notifications():
                self._dispatch_notification(event)
            time.sleep(SYNC_INTERVAL_SECONDS)

    def _preview_loop(self) -> None:
        frame_interval = 1.0 / max(self.settings.preview_max_fps, 1.0)
        window_created = False
        while not self._stop_event.is_set():
            if not self._get_preview_visible():
                if window_created:
                    self._destroy_preview_window()
                    window_created = False
                time.sleep(0.1)
                continue

            loop_started_at = time.monotonic()
            frame = self.session.render_preview_frame()
            if not window_created:
                cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)
                cv2.resizeWindow(WINDOW_NAME, frame.shape[1], frame.shape[0])
                window_created = True
            cv2.imshow(WINDOW_NAME, frame)
            key = cv2.waitKey(1) & 0xFF
            if key == 27:
                self._set_preview_visible(False)
                continue

            try:
                if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
                    self._set_preview_visible(False)
                    window_created = False
                    continue
            except cv2.error:
                window_created = False

            remaining = frame_interval - (time.monotonic() - loop_started_at)
            if remaining > 0:
                time.sleep(remaining)

    def _dispatch_notification(self, event: NotificationEvent) -> None:
        self._tray.notify(event.title, event.message)
        if event.play_sound and self.settings.notification_sound_enabled:
            self._play_sound()

    def _play_sound(self) -> None:
        if winsound is None or self.settings.notification_volume_percent <= 0:
            return
        try:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except RuntimeError:
            LOGGER.exception("Failed to play notification sound")

    def _handle_hotkey_calibrate(self) -> None:
        LOGGER.info("Calibration requested by hotkey")
        self.session.request_calibration()

    def _handle_tray_calibrate(self) -> None:
        LOGGER.info("Calibration requested by tray")
        self.session.request_calibration()

    def _handle_start_break(self) -> None:
        LOGGER.info("Break requested by tray")
        self.session.start_break_now()

    def _handle_snooze_break(self) -> None:
        LOGGER.info("Break snoozed by tray")
        self.session.snooze_break()

    def _handle_toggle_pause(self) -> None:
        paused = self.session.is_paused()
        self.session.set_paused(not paused)
        LOGGER.info("Pause toggled: %s", not paused)

    def _handle_toggle_preview(self) -> None:
        self._set_preview_visible(not self._get_preview_visible())

    def _handle_show_preview(self) -> None:
        if not self._get_preview_visible():
            self._set_preview_visible(True)

    def _handle_open_settings(self) -> None:
        self._settings_window.open(self.settings)

    def _handle_toggle_autostart(self) -> None:
        new_value = not self.settings.auto_start
        set_startup_enabled(new_value)
        self.settings = replace(self.settings, auto_start=new_value)
        self.settings_store.save(self.settings)
        LOGGER.info("Autostart toggled: %s", new_value)

    def _handle_save_settings(self, settings: AppSettings) -> None:
        autostart_changed = settings.auto_start != self.settings.auto_start
        side_changed = settings.side_visible_side != self.settings.side_visible_side
        sensitivity_changed = settings.sensitivity != self.settings.sensitivity
        alert_changed = settings.alert_trigger_seconds != self.settings.alert_trigger_seconds
        break_changed = (
            settings.break_reminders_enabled != self.settings.break_reminders_enabled
            or settings.break_interval_minutes != self.settings.break_interval_minutes
            or settings.break_duration_seconds != self.settings.break_duration_seconds
            or settings.break_snooze_minutes != self.settings.break_snooze_minutes
        )
        if autostart_changed:
            set_startup_enabled(settings.auto_start)

        self.settings = settings
        self.settings_store.save(self.settings)
        self.session.update_settings(self.settings)
        LOGGER.info(
            (
                "Settings updated: autostart_changed=%s alert_changed=%s "
                "sensitivity_changed=%s side_changed=%s break_changed=%s"
            ),
            autostart_changed,
            alert_changed,
            sensitivity_changed,
            side_changed,
            break_changed,
        )

    def _handle_open_logs(self) -> None:
        open_in_explorer(get_logs_dir())

    def _set_preview_visible(self, visible: bool) -> None:
        with self._preview_lock:
            self._preview_visible = visible
        self.settings = replace(self.settings, show_preview=visible)
        self.settings_store.save(self.settings)
        LOGGER.info("Preview visibility changed: %s", visible)
        if not visible:
            self._destroy_preview_window()

    def _get_preview_visible(self) -> bool:
        with self._preview_lock:
            return self._preview_visible

    @staticmethod
    def _destroy_preview_window() -> None:
        try:
            cv2.destroyWindow(WINDOW_NAME)
        except cv2.error:
            pass

    @staticmethod
    def _join_thread(thread: threading.Thread, *, timeout: float) -> None:
        if thread.is_alive():
            thread.join(timeout=timeout)
