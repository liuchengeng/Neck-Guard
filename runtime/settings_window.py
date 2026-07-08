from __future__ import annotations

import threading
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk

from utils.settings_store import AppSettings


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
        root.resizable(False, False)
        root.geometry("500x610")

        container = ttk.Frame(root, padding=18)
        container.pack(fill="both", expand=True)

        ttk.Label(
            container,
            text="General",
            font=("Microsoft YaHei UI", 11, "bold"),
        ).pack(anchor="w")
        auto_start_var = tk.BooleanVar(value=settings.auto_start)
        ttk.Checkbutton(
            container,
            text="Launch NeckGuard when Windows starts",
            variable=auto_start_var,
        ).pack(anchor="w", pady=(10, 18))

        ttk.Label(
            container,
            text="Full Alert Timing",
            font=("Microsoft YaHei UI", 11, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            container,
            text="Alert trigger duration (seconds)",
            font=("Microsoft YaHei UI", 10),
        ).pack(anchor="w", pady=(14, 4))

        value_var = tk.StringVar(value=f"{settings.alert_trigger_seconds:.1f}")
        entry = ttk.Entry(container, textvariable=value_var, width=14)
        entry.pack(anchor="w")
        entry.focus_set()
        entry.selection_range(0, tk.END)

        helper = ttk.Label(
            container,
            text="Allowed range: 1.0 - 10.0. One decimal place is supported. Changes apply immediately.",
            font=("Microsoft YaHei UI", 9),
        )
        helper.pack(anchor="w", pady=(8, 18))

        ttk.Label(
            container,
            text="Sensitivity",
            font=("Microsoft YaHei UI", 10),
        ).pack(anchor="w", pady=(0, 4))
        sensitivity_var = tk.StringVar(value=settings.sensitivity)
        sensitivity_combo = ttk.Combobox(
            container,
            textvariable=sensitivity_var,
            values=("low", "normal", "high"),
            state="readonly",
            width=14,
        )
        sensitivity_combo.pack(anchor="w")

        ttk.Label(
            container,
            text="Side camera visible side",
            font=("Microsoft YaHei UI", 10),
        ).pack(anchor="w", pady=(14, 4))
        side_var = tk.StringVar(value=settings.side_visible_side)
        side_combo = ttk.Combobox(
            container,
            textvariable=side_var,
            values=("auto", "left", "right"),
            state="readonly",
            width=14,
        )
        side_combo.pack(anchor="w")
        ttk.Label(
            container,
            text="Changing the visible side clears the current baseline and requires recalibration.",
            font=("Microsoft YaHei UI", 9),
        ).pack(anchor="w", pady=(8, 16))

        defaults = AppSettings()
        ttk.Label(
            container,
            text="Break Coach",
            font=("Microsoft YaHei UI", 11, "bold"),
        ).pack(anchor="w")
        break_enabled_var = tk.BooleanVar(value=settings.break_reminders_enabled)
        ttk.Checkbutton(
            container,
            text="Enable micro-break reminders",
            variable=break_enabled_var,
        ).pack(anchor="w", pady=(8, 8))

        break_grid = ttk.Frame(container)
        break_grid.pack(anchor="w", fill="x")
        ttk.Label(break_grid, text="Interval (minutes)").grid(row=0, column=0, sticky="w")
        ttk.Label(break_grid, text="Duration (seconds)").grid(row=0, column=1, sticky="w", padx=(16, 0))
        ttk.Label(break_grid, text="Snooze (minutes)").grid(row=0, column=2, sticky="w", padx=(16, 0))

        interval_var = tk.StringVar(value=str(settings.break_interval_minutes))
        duration_var = tk.StringVar(value=str(settings.break_duration_seconds))
        snooze_var = tk.StringVar(value=str(settings.break_snooze_minutes))
        ttk.Entry(break_grid, textvariable=interval_var, width=12).grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(break_grid, textvariable=duration_var, width=12).grid(
            row=1,
            column=1,
            sticky="w",
            padx=(16, 0),
            pady=(4, 0),
        )
        ttk.Entry(break_grid, textvariable=snooze_var, width=12).grid(
            row=1,
            column=2,
            sticky="w",
            padx=(16, 0),
            pady=(4, 0),
        )
        ttk.Label(
            container,
            text="Break reminders pause with monitoring and do not require recalibration.",
            font=("Microsoft YaHei UI", 9),
        ).pack(anchor="w", pady=(8, 18))

        buttons = ttk.Frame(container)
        buttons.pack(fill="x")

        def reset_default() -> None:
            auto_start_var.set(defaults.auto_start)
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

        ttk.Button(buttons, text="Save", command=save).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=close_window).pack(side="left", padx=(10, 0))
        ttk.Button(buttons, text="Restore Default", command=reset_default).pack(side="right")

        root.protocol("WM_DELETE_WINDOW", close_window)
        root.mainloop()
