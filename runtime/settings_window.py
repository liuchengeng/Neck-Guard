from __future__ import annotations

import threading
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk


class SettingsWindow:
    def __init__(
        self,
        *,
        on_save_alert_trigger: Callable[[float], None],
        default_alert_trigger_seconds: float = 3.0,
    ) -> None:
        self._on_save_alert_trigger = on_save_alert_trigger
        self._default_alert_trigger_seconds = default_alert_trigger_seconds
        self._lock = threading.Lock()
        self._is_open = False

    def open(self, current_alert_trigger_seconds: float) -> None:
        with self._lock:
            if self._is_open:
                return
            self._is_open = True

        thread = threading.Thread(
            target=self._run_window,
            args=(current_alert_trigger_seconds,),
            name="SettingsWindow",
            daemon=True,
        )
        thread.start()

    def _run_window(self, current_alert_trigger_seconds: float) -> None:
        root = tk.Tk()
        root.title("NeckGuard Alert Settings")
        root.resizable(False, False)
        root.geometry("420x220")

        container = ttk.Frame(root, padding=18)
        container.pack(fill="both", expand=True)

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

        value_var = tk.StringVar(value=f"{current_alert_trigger_seconds:.1f}")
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

        buttons = ttk.Frame(container)
        buttons.pack(fill="x")

        def reset_default() -> None:
            value_var.set(f"{self._default_alert_trigger_seconds:.1f}")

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

            self._on_save_alert_trigger(value)
            close_window()

        ttk.Button(buttons, text="Save", command=save).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=close_window).pack(side="left", padx=(10, 0))
        ttk.Button(buttons, text="Restore Default", command=reset_default).pack(side="right")

        root.protocol("WM_DELETE_WINDOW", close_window)
        root.mainloop()
