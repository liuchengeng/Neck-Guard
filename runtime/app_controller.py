from __future__ import annotations

import logging
import threading
import time
from dataclasses import replace

import cv2
from pynput import keyboard

from runtime.break_window import BreakCoachWindow
from runtime.monitoring_session import MonitoringSession, NotificationEvent, SessionSnapshot
from runtime.preview_renderer import WINDOW_NAME
from runtime.settings_window import SettingsWindow
from runtime.status_overlay import StatusOverlay
from runtime.tray_controller import TrayController
from utils.app_paths import get_logs_dir
from utils.logging_setup import configure_logging
from utils.settings_store import AppSettings, SettingsStore
from utils.windows_integration import (
    is_startup_enabled,
    open_in_explorer,
    set_startup_enabled,
)
from utils.windows_ui import enable_dpi_awareness, get_system_dpi_scale

try:
    import winsound
except ImportError:  # pragma: no cover - winsound is Windows only.
    winsound = None

LOGGER = logging.getLogger(__name__)
SYNC_INTERVAL_SECONDS = 0.25
START_WITH_PREVIEW = True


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
        self.session = MonitoringSession(
            self.settings,
            preview_scale=get_system_dpi_scale(),
        )
        self._stop_event = threading.Event()
        self._preview_lock = threading.Lock()
        self._preview_visible = self._initial_preview_visible(self.settings)
        if self.settings.show_preview != self._preview_visible:
            self.settings = replace(self.settings, show_preview=self._preview_visible)
            self.settings_store.save(self.settings)
        self._sync_thread = threading.Thread(target=self._sync_loop, name="UiSync", daemon=True)
        self._preview_thread = threading.Thread(target=self._preview_loop, name="Preview", daemon=True)
        self._hotkeys = keyboard.GlobalHotKeys({self.settings.hotkey: self._handle_hotkey_calibrate})
        self._status_overlay = StatusOverlay(on_open_preview=self._handle_show_preview)
        self._break_window = BreakCoachWindow(
            on_start_break=self._handle_break_popup_start,
            on_snooze_break=self._handle_break_popup_snooze,
        )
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
        self._status_overlay.start()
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
        self._break_window.close()
        self._status_overlay.stop()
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
            self._status_overlay.update(snapshot)
            self._sync_break_window(snapshot)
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
                cv2.setMouseCallback(WINDOW_NAME, self._handle_preview_mouse)
                window_created = True
            cv2.imshow(WINDOW_NAME, frame)
            key = cv2.waitKey(1) & 0xFF
            if key == 27:
                self._set_preview_visible(False)
                continue
            if key in {ord("c"), ord("C")}:
                self._request_calibration("preview hotkey")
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
        self._request_calibration("global hotkey")

    def _handle_tray_calibrate(self) -> None:
        self._request_calibration("tray")

    def _request_calibration(self, source: str) -> None:
        if self.session.request_calibration():
            LOGGER.info("Calibration started by %s", source)
        else:
            LOGGER.info("Calibration unavailable from %s", source)

    def _handle_preview_mouse(
        self,
        event: int,
        x: int,
        y: int,
        flags: int,
        param: object,
    ) -> None:
        del flags, param
        if event != cv2.EVENT_LBUTTONUP:
            return

        x1, y1, x2, y2 = self.session.preview_calibration_button_bounds
        if x1 <= x <= x2 and y1 <= y <= y2:
            self._request_calibration("preview button")

    def _handle_start_break(self) -> None:
        LOGGER.info("Break requested by tray")
        self.session.start_break_now()

    def _handle_snooze_break(self) -> None:
        LOGGER.info("Break snoozed by tray")
        self.session.snooze_break()

    def _handle_break_popup_start(self) -> None:
        LOGGER.info("Break auto-started by coach window")
        self.session.start_break_now(notify=False)

    def _handle_break_popup_snooze(self) -> None:
        LOGGER.info("Break snoozed by coach window")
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
        camera_changed = (
            settings.front_camera_index != self.settings.front_camera_index
            or settings.side_camera_index != self.settings.side_camera_index
        )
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
                "sensitivity_changed=%s camera_changed=%s side_changed=%s break_changed=%s"
            ),
            autostart_changed,
            alert_changed,
            sensitivity_changed,
            camera_changed,
            side_changed,
            break_changed,
        )

    def _sync_break_window(self, snapshot: SessionSnapshot) -> None:
        if snapshot.break_state in {"due", "active"}:
            self._break_window.show_or_update(snapshot, self.settings)
        else:
            self._break_window.close()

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
    def _initial_preview_visible(settings: AppSettings) -> bool:
        del settings
        return START_WITH_PREVIEW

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
