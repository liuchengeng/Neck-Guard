from __future__ import annotations

import threading
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk

from runtime.ui_theme import BORDER, CANVAS, configure_ttk_style
from utils.settings_store import AppSettings

SETTINGS_WINDOW_WIDTH = 560
SETTINGS_WINDOW_HEIGHT = 820
SETTINGS_WINDOW_SCREEN_MARGIN_X = 48
SETTINGS_WINDOW_SCREEN_MARGIN_Y = 80
SETTINGS_WINDOW_MIN_VISIBLE_HEIGHT = 620


class SettingsWindow:
    def __init__(
        self,
        *,
        on_save_settings: Callable[[AppSettings], None],
        default_alert_trigger_seconds: float = 3.0,
    ) -> None:
        self._on_save_settings = on_save_settings
        self._default_alert_trigger_seconds = default_alert_trigger_seconds
        self._lock = threading.Lock()
        self._is_open = False

    def open(self, settings: AppSettings) -> None:
        with self._lock:
            if self._is_open:
                return
            self._is_open = True

        thread = threading.Thread(
            target=self._run_window,
            args=(settings,),
            name="SettingsWindow",
            daemon=True,
        )
        thread.start()

    def _run_window(self, settings: AppSettings) -> None:
        root = tk.Tk()
        root.title("NeckGuard Settings")
        root.resizable(True, True)
        root.configure(bg=CANVAS)
        configure_ttk_style(root)

        footer = ttk.Frame(root, padding=(24, 14), style="NG.TFrame")
        footer.pack(fill="x", side="bottom")
        tk.Frame(root, bg=BORDER, height=1).pack(fill="x", side="bottom")

        content_shell = ttk.Frame(root, style="NG.TFrame")
        content_shell.pack(fill="both", expand=True)
        content_canvas = tk.Canvas(
            content_shell,
            bg=CANVAS,
            bd=0,
            highlightthickness=0,
            relief="flat",
        )
        scrollbar = ttk.Scrollbar(
            content_shell,
            orient="vertical",
            command=content_canvas.yview,
            style="NG.Vertical.TScrollbar",
        )
        scrollbar.pack(side="right", fill="y")
        content_canvas.pack(side="left", fill="both", expand=True)
        content_canvas.configure(yscrollcommand=scrollbar.set)

        container = ttk.Frame(content_canvas, padding=(24, 22, 16, 22), style="NG.TFrame")
        content_window = content_canvas.create_window((0, 0), window=container, anchor="nw")

        def update_scroll_region(_event: object | None = None) -> None:
            content_canvas.configure(scrollregion=content_canvas.bbox("all"))

        def fit_content_width(event: tk.Event) -> None:
            content_canvas.itemconfigure(content_window, width=event.width)

        def scroll_content(event: tk.Event) -> None:
            content_canvas.yview_scroll(int(-event.delta / 120), "units")

        container.bind("<Configure>", update_scroll_region)
        content_canvas.bind("<Configure>", fit_content_width)
        root.bind("<MouseWheel>", scroll_content)

        ttk.Label(container, text="Settings", style="NG.Title.TLabel").pack(anchor="w")
        ttk.Label(
            container,
            text="Tune monitoring and break behavior. Changes apply as soon as you save.",
            style="NG.Caption.TLabel",
            wraplength=480,
        ).pack(anchor="w", pady=(4, 20))

        ttk.Label(container, text="GENERAL", style="NG.Section.TLabel").pack(anchor="w")
        auto_start_var = tk.BooleanVar(value=settings.auto_start)
        ttk.Checkbutton(
            container,
            text="Launch NeckGuard when Windows starts",
            variable=auto_start_var,
            style="NG.TCheckbutton",
        ).pack(anchor="w", pady=(10, 18))

        tk.Frame(container, bg=BORDER, height=1).pack(fill="x", pady=(0, 18))

        ttk.Label(container, text="CAMERA SETUP", style="NG.Section.TLabel").pack(anchor="w")
        camera_indices = tuple(str(index) for index in range(10))
        front_camera_var = tk.StringVar(value=str(settings.front_camera_index))
        side_camera_var = tk.StringVar(value=str(settings.side_camera_index))
        for label, variable in (
            ("Front camera index", front_camera_var),
            ("Side camera index", side_camera_var),
        ):
            ttk.Label(container, text=label, style="NG.TLabel").pack(
                anchor="w",
                pady=(14, 4),
            )
            ttk.Combobox(
                container,
                textvariable=variable,
                values=camera_indices,
                state="readonly",
                width=16,
                style="NG.TCombobox",
            ).pack(anchor="w")
        ttk.Label(
            container,
            text="Use two different indices. Saving restarts both cameras and clears calibration.",
            style="NG.Caption.TLabel",
            wraplength=480,
        ).pack(anchor="w", pady=(8, 18))

        tk.Frame(container, bg=BORDER, height=1).pack(fill="x", pady=(0, 18))

        ttk.Label(
            container,
            text="POSTURE MONITORING",
            style="NG.Section.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            container,
            text="Alert trigger duration (seconds)",
            style="NG.TLabel",
        ).pack(anchor="w", pady=(14, 4))

        value_var = tk.StringVar(value=f"{settings.alert_trigger_seconds:.1f}")
        entry = ttk.Entry(container, textvariable=value_var, width=16, style="NG.TEntry")
        entry.pack(anchor="w")
        entry.focus_set()
        entry.selection_range(0, tk.END)

        helper = ttk.Label(
            container,
            text="Allowed range: 1.0 - 10.0. One decimal place is supported. Changes apply immediately.",
            style="NG.Caption.TLabel",
            wraplength=480,
        )
        helper.pack(anchor="w", pady=(8, 18))

        ttk.Label(
            container,
            text="Sensitivity",
            style="NG.TLabel",
        ).pack(anchor="w", pady=(0, 4))
        sensitivity_var = tk.StringVar(value=settings.sensitivity)
        sensitivity_combo = ttk.Combobox(
            container,
            textvariable=sensitivity_var,
            values=("low", "normal", "high"),
            state="readonly",
            width=16,
            style="NG.TCombobox",
        )
        sensitivity_combo.pack(anchor="w")

        ttk.Label(
            container,
            text="Side camera visible side",
            style="NG.TLabel",
        ).pack(anchor="w", pady=(14, 4))
        side_var = tk.StringVar(value=settings.side_visible_side)
        side_combo = ttk.Combobox(
            container,
            textvariable=side_var,
            values=("auto", "left", "right"),
            state="readonly",
            width=16,
            style="NG.TCombobox",
        )
        side_combo.pack(anchor="w")
        ttk.Label(
            container,
            text="Changing the visible side clears the current baseline and requires recalibration.",
            style="NG.Caption.TLabel",
            wraplength=480,
        ).pack(anchor="w", pady=(8, 16))

        defaults = AppSettings()
        tk.Frame(container, bg=BORDER, height=1).pack(fill="x", pady=(0, 18))
        ttk.Label(
            container,
            text="BREAK COACH",
            style="NG.Section.TLabel",
        ).pack(anchor="w")
        break_enabled_var = tk.BooleanVar(value=settings.break_reminders_enabled)
        ttk.Checkbutton(
            container,
            text="Enable micro-break reminders",
            variable=break_enabled_var,
            style="NG.TCheckbutton",
        ).pack(anchor="w", pady=(8, 8))

        interval_var = tk.StringVar(value=str(settings.break_interval_minutes))
        duration_var = tk.StringVar(value=str(settings.break_duration_seconds))
        snooze_var = tk.StringVar(value=str(settings.break_snooze_minutes))
        break_grid = ttk.Frame(container, style="NG.TFrame")
        break_grid.pack(anchor="w", fill="x")
        break_grid.columnconfigure(1, weight=1)
        break_fields = (
            ("Interval (minutes)", interval_var),
            ("Duration (seconds)", duration_var),
            ("Snooze (minutes)", snooze_var),
        )
        for row, (label, variable) in enumerate(break_fields):
            ttk.Label(break_grid, text=label, style="NG.TLabel").grid(
                row=row,
                column=0,
                sticky="w",
                pady=(0 if row == 0 else 8, 0),
            )
            ttk.Entry(break_grid, textvariable=variable, width=13, style="NG.TEntry").grid(
                row=row,
                column=1,
                sticky="e",
                padx=(18, 0),
                pady=(0 if row == 0 else 8, 0),
            )
        ttk.Label(
            container,
            text="Break reminders pause with monitoring and do not require recalibration.",
            style="NG.Caption.TLabel",
            wraplength=480,
        ).pack(anchor="w", pady=(8, 18))

        def reset_default() -> None:
            auto_start_var.set(defaults.auto_start)
            front_camera_var.set(str(defaults.front_camera_index))
            side_camera_var.set(str(defaults.side_camera_index))
            value_var.set(f"{self._default_alert_trigger_seconds:.1f}")
            sensitivity_var.set("normal")
            side_var.set("auto")
            break_enabled_var.set(defaults.break_reminders_enabled)
            interval_var.set(str(defaults.break_interval_minutes))
            duration_var.set(str(defaults.break_duration_seconds))
            snooze_var.set(str(defaults.break_snooze_minutes))

        def close_window() -> None:
            with self._lock:
                self._is_open = False
            root.destroy()

        def save() -> None:
            raw = value_var.get().strip()
            try:
                value = round(float(raw), 1)
            except ValueError:
                messagebox.showerror(
                    "Invalid input",
                    "Enter a number between 1.0 and 10.0.",
                    parent=root,
                )
                return

            if value < 1.0 or value > 10.0:
                messagebox.showerror(
                    "Invalid input",
                    "Alert trigger duration must be between 1.0 and 10.0 seconds.",
                    parent=root,
                )
                return

            front_camera_index = read_int(front_camera_var, "Front camera index", 0, 9)
            if front_camera_index is None:
                return
            side_camera_index = read_int(side_camera_var, "Side camera index", 0, 9)
            if side_camera_index is None:
                return
            if front_camera_index == side_camera_index:
                messagebox.showerror(
                    "Invalid camera setup",
                    "Front and side camera indices must be different.",
                    parent=root,
                )
                return

            interval = read_int(interval_var, "Break interval", 5, 240)
            if interval is None:
                return
            duration = read_int(duration_var, "Break duration", 10, 600)
            if duration is None:
                return
            snooze = read_int(snooze_var, "Break snooze", 1, 120)
            if snooze is None:
                return

            self._on_save_settings(
                AppSettings(
                    **{
                        **settings.__dict__,
                        "auto_start": auto_start_var.get(),
                        "front_camera_index": front_camera_index,
                        "side_camera_index": side_camera_index,
                        "alert_trigger_seconds": value,
                        "sensitivity": sensitivity_var.get(),
                        "side_visible_side": side_var.get(),
                        "break_reminders_enabled": break_enabled_var.get(),
                        "break_interval_minutes": interval,
                        "break_duration_seconds": duration,
                        "break_snooze_minutes": snooze,
                    }
                )
            )
            close_window()

        def read_int(
            var: tk.StringVar,
            label: str,
            minimum: int,
            maximum: int,
        ) -> int | None:
            raw = var.get().strip()
            try:
                value = int(raw)
            except ValueError:
                messagebox.showerror(
                    "Invalid input",
                    f"{label} must be a whole number.",
                    parent=root,
                )
                return None
            if value < minimum or value > maximum:
                messagebox.showerror(
                    "Invalid input",
                    f"{label} must be between {minimum} and {maximum}.",
                    parent=root,
                )
                return None
            return value

        ttk.Button(footer, text="Restore defaults", command=reset_default, style="NG.Secondary.TButton").pack(side="left")
        ttk.Button(footer, text="Save settings", command=save, style="NG.Primary.TButton").pack(side="right")
        ttk.Button(footer, text="Cancel", command=close_window, style="NG.Secondary.TButton").pack(side="right", padx=(0, 10))

        root.protocol("WM_DELETE_WINDOW", close_window)
        _show_settings_window(root)
        root.mainloop()


def settings_window_dimensions(
    requested_width: int,
    requested_height: int,
    screen_width: int,
    screen_height: int,
) -> tuple[int, int]:
    available_width = max(320, screen_width - SETTINGS_WINDOW_SCREEN_MARGIN_X)
    available_height = max(SETTINGS_WINDOW_MIN_VISIBLE_HEIGHT, screen_height - SETTINGS_WINDOW_SCREEN_MARGIN_Y)
    return (
        min(max(SETTINGS_WINDOW_WIDTH, requested_width), available_width),
        min(max(SETTINGS_WINDOW_HEIGHT, requested_height), available_height),
    )


def _show_settings_window(root: tk.Tk) -> None:
    root.update_idletasks()
    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()
    requested_width = root.winfo_reqwidth()
    requested_height = root.winfo_reqheight()
    width, height = settings_window_dimensions(
        requested_width,
        requested_height,
        screen_width,
        screen_height,
    )
    root.minsize(min(width, requested_width), min(height, SETTINGS_WINDOW_MIN_VISIBLE_HEIGHT))
    x = max(0, (screen_width - width) // 2)
    y = max(0, (screen_height - height) // 2)
    root.geometry(f"{width}x{height}+{x}+{y}")
