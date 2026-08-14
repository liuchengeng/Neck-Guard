from __future__ import annotations

import math
import queue
import threading
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from tkinter import ttk
from typing import TYPE_CHECKING

from runtime.ui_theme import (
    ACTIVE,
    ACTIVE_SOFT,
    BORDER,
    CANVAS,
    SURFACE,
    SURFACE_ACTIVE,
    TEXT,
    TEXT_BODY,
    TEXT_MUTED,
    configure_ttk_style,
)
from utils.settings_store import AppSettings

if TYPE_CHECKING:
    from runtime.monitoring_session import SessionSnapshot


BREAK_WINDOW_MIN_WIDTH = 580
BREAK_WINDOW_MIN_HEIGHT = 560
FALLBACK_BREAK_STEPS = (
    "Relax your shoulders and let them drop.",
    "Lightly tuck your chin without looking down.",
    "Look into the distance and blink slowly.",
)


@dataclass(frozen=True)
class BreakCoachPayload:
    state: str
    seconds_remaining: float | None
    duration_seconds: int
    snooze_minutes: int
    steps: tuple[str, ...]


@dataclass(frozen=True)
class BreakStepView:
    index: int
    text: str
    active: bool


def break_payload_from_snapshot(
    snapshot: "SessionSnapshot",
    settings: AppSettings,
) -> BreakCoachPayload:
    return BreakCoachPayload(
        state=snapshot.break_state,
        seconds_remaining=snapshot.break_seconds_remaining,
        duration_seconds=snapshot.break_duration_seconds,
        snooze_minutes=settings.break_snooze_minutes,
        steps=snapshot.break_steps or FALLBACK_BREAK_STEPS,
    )


def active_break_step_index(payload: BreakCoachPayload) -> int:
    if not payload.steps:
        return 0
    if payload.seconds_remaining is None:
        return 0
    elapsed = max(0.0, payload.duration_seconds - payload.seconds_remaining)
    step_seconds = max(1.0, payload.duration_seconds / len(payload.steps))
    return min(len(payload.steps) - 1, int(elapsed // step_seconds))


def break_step_view_models(payload: BreakCoachPayload) -> tuple[BreakStepView, ...]:
    active_index = active_break_step_index(payload)
    return tuple(
        BreakStepView(index=index + 1, text=step, active=index == active_index)
        for index, step in enumerate(payload.steps or FALLBACK_BREAK_STEPS)
    )


class BreakCoachWindow:
    def __init__(
        self,
        *,
        on_start_break: Callable[[], None],
        on_snooze_break: Callable[[], None],
    ) -> None:
        self._on_start_break = on_start_break
        self._on_snooze_break = on_snooze_break
        self._lock = threading.Lock()
        self._is_open = False
        self._suppressed = False
        self._updates: queue.SimpleQueue[BreakCoachPayload | None] = queue.SimpleQueue()

    def show_or_update(self, snapshot: "SessionSnapshot", settings: AppSettings) -> None:
        payload = break_payload_from_snapshot(snapshot, settings)
        with self._lock:
            if self._suppressed:
                return
            if self._is_open:
                self._updates.put(payload)
                return
            self._is_open = True

        thread = threading.Thread(
            target=self._run_window,
            args=(payload,),
            name="BreakCoachWindow",
            daemon=True,
        )
        thread.start()

    def close(self) -> None:
        with self._lock:
            self._suppressed = False
            if not self._is_open:
                return
        self._updates.put(None)

    def _mark_closed(self) -> None:
        with self._lock:
            self._is_open = False

    def _mark_dismissed(self) -> None:
        with self._lock:
            self._suppressed = True
            self._is_open = False

    def _run_window(self, initial_payload: BreakCoachPayload) -> None:
        root = tk.Tk()
        root.withdraw()
        root.title("NeckGuard Break")
        root.minsize(BREAK_WINDOW_MIN_WIDTH, BREAK_WINDOW_MIN_HEIGHT)
        root.resizable(True, True)
        root.attributes("-topmost", True)
        root.configure(bg=CANVAS)

        configure_ttk_style(root)

        container = tk.Frame(root, bg=CANVAS, padx=24, pady=22)
        container.pack(fill="both", expand=True)

        title_var = tk.StringVar(value="Time for a neck reset")
        timer_var = tk.StringVar(value=str(initial_payload.duration_seconds))
        helper_var = tk.StringVar(value="Follow the three small movements. Keep it gentle.")
        visible_steps = initial_payload.steps or FALLBACK_BREAK_STEPS
        step_status_var = tk.StringVar(value=f"Step 1 of {len(visible_steps)}")
        progress_var = tk.DoubleVar(value=0.0)

        tk.Label(
            container,
            text="MICRO BREAK",
            font=("Segoe UI", 9, "bold"),
            bg=CANVAS,
            fg=ACTIVE,
        ).pack(anchor="w")
        tk.Label(
            container,
            textvariable=title_var,
            font=("Segoe UI", 20, "bold"),
            bg=CANVAS,
            fg=TEXT,
        ).pack(anchor="w", pady=(5, 0))
        tk.Label(
            container,
            textvariable=helper_var,
            font=("Segoe UI", 10),
            bg=CANVAS,
            fg=TEXT_MUTED,
            wraplength=520,
            justify="left",
        ).pack(anchor="w", pady=(6, 14))

        timer_frame = tk.Frame(container, bg=CANVAS)
        timer_frame.pack(fill="x")
        tk.Label(
            timer_frame,
            textvariable=timer_var,
            font=("Segoe UI", 52, "bold"),
            bg=CANVAS,
            fg=TEXT,
        ).pack(anchor="center")
        tk.Label(
            timer_frame,
            text="seconds remaining",
            font=("Segoe UI", 10),
            bg=CANVAS,
            fg=TEXT_MUTED,
        ).pack(anchor="center", pady=(0, 6))
        tk.Label(
            timer_frame,
            textvariable=step_status_var,
            font=("Segoe UI", 10, "bold"),
            bg=CANVAS,
            fg=TEXT_BODY,
        ).pack(anchor="center")
        progress = ttk.Progressbar(
            timer_frame,
            maximum=max(1, initial_payload.duration_seconds),
            variable=progress_var,
            mode="determinate",
            style="NG.Horizontal.TProgressbar",
        )
        progress.pack(fill="x", pady=(10, 14))

        steps_frame = tk.Frame(container, bg=CANVAS)
        steps_frame.pack(fill="both", expand=True)
        step_cards: list[tuple[tk.Frame, tk.Label, tk.Label]] = []
        for step in visible_steps:
            card = tk.Frame(
                steps_frame,
                bg=SURFACE,
                padx=14,
                pady=12,
                highlightthickness=1,
                highlightbackground=BORDER,
            )
            card.pack(fill="x", pady=(0, 8))
            number = tk.Label(
                card,
                text="1",
                font=("Segoe UI", 10, "bold"),
                width=3,
                bg=SURFACE_ACTIVE,
                fg=TEXT_MUTED,
            )
            number.pack(side="left", anchor="n")
            label = tk.Label(
                card,
                text=step,
                font=("Segoe UI", 11),
                wraplength=460,
                justify="left",
                bg=SURFACE,
                fg=TEXT_BODY,
            )
            label.pack(side="left", fill="x", expand=True, padx=(12, 0), anchor="w")
            step_cards.append((card, number, label))

        buttons = tk.Frame(container, bg=CANVAS)
        buttons.pack(fill="x", pady=(8, 0))

        def close_window() -> None:
            self._mark_closed()
            root.destroy()

        def dismiss() -> None:
            self._mark_dismissed()
            root.destroy()

        def snooze() -> None:
            self._on_snooze_break()
            close_window()

        ttk.Button(
            buttons,
            text=f"Snooze {initial_payload.snooze_minutes} min",
            command=snooze,
            style="NG.Secondary.TButton",
        ).pack(side="left")
        ttk.Button(buttons, text="Dismiss", command=dismiss, style="NG.Primary.TButton").pack(side="right")

        auto_started = {"value": False}

        def apply_payload(payload: BreakCoachPayload) -> None:
            progress.configure(maximum=max(1, payload.duration_seconds))
            if payload.state == "due":
                title_var.set("Starting your neck reset")
                timer_var.set(str(payload.duration_seconds))
                helper_var.set("The timer starts automatically. Follow the highlighted action.")
                progress_var.set(0.0)
                if not auto_started["value"]:
                    auto_started["value"] = True
                    root.after(150, self._on_start_break)
            elif payload.state == "active":
                remaining = payload.seconds_remaining
                shown_remaining = max(0, math.ceil(remaining if remaining is not None else payload.duration_seconds))
                elapsed = max(0.0, payload.duration_seconds - float(remaining or payload.duration_seconds))
                timer_var.set(str(shown_remaining))
                progress_var.set(min(payload.duration_seconds, elapsed))
                title_var.set("Micro break in progress")
                helper_var.set("Stay relaxed. The window will close when the break finishes.")
            else:
                close_window()
                return

            active_index = active_break_step_index(payload)
            step_status_var.set(f"Step {active_index + 1} of {max(1, len(payload.steps))}")
            for index, (card, number, label) in enumerate(step_cards):
                if index == active_index:
                    card.configure(bg=ACTIVE_SOFT, highlightbackground=ACTIVE)
                    number.configure(text=str(index + 1), bg=ACTIVE, fg=CANVAS)
                    label.configure(bg=ACTIVE_SOFT, fg=TEXT, font=("Segoe UI", 11, "bold"))
                else:
                    card.configure(bg=SURFACE, highlightbackground=BORDER)
                    number.configure(text=str(index + 1), bg=SURFACE_ACTIVE, fg=TEXT_MUTED)
                    label.configure(bg=SURFACE, fg=TEXT_BODY, font=("Segoe UI", 11))

        def drain_updates() -> None:
            while True:
                try:
                    payload = self._updates.get_nowait()
                except queue.Empty:
                    break
                if payload is None:
                    close_window()
                    return
                apply_payload(payload)
            root.after(200, drain_updates)

        root.protocol("WM_DELETE_WINDOW", dismiss)
        apply_payload(initial_payload)
        _show_centered(root, min_width=BREAK_WINDOW_MIN_WIDTH, min_height=BREAK_WINDOW_MIN_HEIGHT)
        root.after(200, drain_updates)
        root.mainloop()


def _show_centered(root: tk.Tk, *, min_width: int, min_height: int) -> None:
    root.update_idletasks()
    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()
    width = min(max(min_width, root.winfo_reqwidth()), max(min_width, screen_width - 80))
    height = min(max(min_height, root.winfo_reqheight()), max(min_height, screen_height - 80))
    x = max(0, (screen_width - width) // 2)
    y = max(0, (screen_height - height) // 2)
    root.geometry(f"{width}x{height}+{x}+{y}")
    root.deiconify()
    root.lift()
