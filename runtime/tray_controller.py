from __future__ import annotations

import logging
import threading
from collections.abc import Callable

import pystray
from PIL import Image, ImageDraw

from runtime.monitoring_session import SessionSnapshot

LOGGER = logging.getLogger(__name__)
MAX_TRAY_TITLE_LENGTH = 120


class TrayController:
    def __init__(
        self,
        *,
        on_start_calibration: Callable[[], None],
        on_start_break: Callable[[], None],
        on_snooze_break: Callable[[], None],
        on_toggle_pause: Callable[[], None],
        on_show_preview: Callable[[], None],
        on_toggle_preview: Callable[[], None],
        on_open_settings: Callable[[], None],
        on_toggle_autostart: Callable[[], None],
        on_open_logs: Callable[[], None],
        on_exit: Callable[[], None],
    ) -> None:
        self._lock = threading.Lock()
        self._snapshot: SessionSnapshot | None = None
        self._preview_visible = False
        self._autostart_enabled = False
        self._on_start_calibration = on_start_calibration
        self._on_start_break = on_start_break
        self._on_snooze_break = on_snooze_break
        self._on_toggle_pause = on_toggle_pause
        self._on_show_preview = on_show_preview
        self._on_toggle_preview = on_toggle_preview
        self._on_open_settings = on_open_settings
        self._on_toggle_autostart = on_toggle_autostart
        self._on_open_logs = on_open_logs
        self._on_exit = on_exit
        self.icon = pystray.Icon(
            "NeckGuard",
            self._create_icon("gray"),
            "NeckGuard",
            menu=self._build_menu(),
        )

    def run(self) -> None:
        self.icon.run()

    def stop(self) -> None:
        try:
            self.icon.stop()
        except Exception:  # pragma: no cover - pystray stop depends on backend state.
            LOGGER.exception("Failed to stop tray icon cleanly")

    def update(
        self,
        snapshot: SessionSnapshot,
        *,
        preview_visible: bool,
        autostart_enabled: bool,
    ) -> None:
        with self._lock:
            self._snapshot = snapshot
            self._preview_visible = preview_visible
            self._autostart_enabled = autostart_enabled

        self.icon.icon = self._create_icon(snapshot.tray_state)
        self.icon.title = self._tray_title(snapshot.status_message)
        self.icon.menu = self._build_menu()
        self.icon.update_menu()

    def notify(self, title: str, message: str) -> None:
        try:
            self.icon.notify(message, title)
        except Exception:  # pragma: no cover - OS notification APIs vary.
            LOGGER.exception("Tray notification failed: %s", message)

    def _build_menu(self) -> pystray.Menu:
        with self._lock:
            snapshot = self._snapshot
            preview_visible = self._preview_visible
            autostart_enabled = self._autostart_enabled

        paused = snapshot.paused if snapshot is not None else False
        break_state = snapshot.break_state if snapshot is not None else "idle"
        preview_label = "Hide Preview" if preview_visible else "Show Preview"
        pause_label = "Resume Monitoring" if paused else "Pause Monitoring"
        calibrate_enabled = (
            snapshot is not None
            and snapshot.all_streams_online
            and not paused
        )
        break_enabled = snapshot is not None and break_state != "disabled" and not paused
        snooze_enabled = break_enabled and break_state in {"due", "active", "snoozed"}

        return pystray.Menu(
            pystray.MenuItem("Start Calibration", self._handle_start_calibration, enabled=calibrate_enabled),
            pystray.MenuItem("Start Break Now", self._handle_start_break, enabled=break_enabled),
            pystray.MenuItem("Snooze Break", self._handle_snooze_break, enabled=snooze_enabled),
            pystray.MenuItem(pause_label, self._handle_toggle_pause),
            pystray.MenuItem("Open Preview", self._handle_show_preview, default=True),
            pystray.MenuItem(preview_label, self._handle_toggle_preview),
            pystray.MenuItem("Alert Settings", self._handle_open_settings),
            pystray.MenuItem(
                "Launch at Startup",
                self._handle_toggle_autostart,
                checked=lambda _: autostart_enabled,
            ),
            pystray.MenuItem("Open Log Folder", self._handle_open_logs),
            pystray.MenuItem("Exit", self._handle_exit),
        )

    def _handle_start_calibration(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self._on_start_calibration()

    def _handle_start_break(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self._on_start_break()

    def _handle_snooze_break(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self._on_snooze_break()

    def _handle_toggle_pause(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self._on_toggle_pause()

    def _handle_show_preview(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self._on_show_preview()

    def _handle_toggle_preview(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self._on_toggle_preview()

    def _handle_open_settings(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self._on_open_settings()

    def _handle_toggle_autostart(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self._on_toggle_autostart()

    def _handle_open_logs(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self._on_open_logs()

    def _handle_exit(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self._on_exit()

    @staticmethod
    def _tray_title(status_message: str) -> str:
        title = f"NeckGuard | {status_message}"
        if len(title) <= MAX_TRAY_TITLE_LENGTH:
            return title
        return f"{title[: MAX_TRAY_TITLE_LENGTH - 3].rstrip()}..."

    @staticmethod
    def _create_icon(state: str) -> Image.Image:
        color_map = {
            "gray": "#7A7A7A",
            "blue": "#3C78D8",
            "green": "#3AA655",
            "yellow": "#E5A900",
            "red": "#D64541",
        }
        color = color_map.get(state, color_map["gray"])
        image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.ellipse((8, 8, 56, 56), fill=color)
        draw.ellipse((20, 20, 44, 44), fill="white")
        draw.ellipse((26, 26, 38, 38), fill=color)
        return image
