from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Literal, Optional

import numpy as np

from camera.capture import CameraCapture
from runtime.guidance import GuidanceHint, build_guidance_hint
from runtime.metrics_logger import MetricsLogger
from runtime.preview_renderer import PreviewRenderer, PreviewStreamState, WINDOW_NAME
from utils.settings_store import AppSettings
from vision.posture_monitor import (
    CameraRole,
    ConfiguredVisibleSide,
    FrameAnalysis,
    FrontMetrics,
    PostureAnalyzer,
    PostureBaseline,
    SideMetrics,
    VisibleSide,
    median_metrics,
)

LOGGER = logging.getLogger(__name__)

TRACKING_LOST_TIMEOUT_SECONDS = 1.0
CONTROL_LOOP_SECONDS = 0.05
WARNING_THRESHOLD_RATIO = 0.75
METRICS_LOG_INTERVAL_SECONDS = 1.0
BREAK_STEPS = (
    "Relax your shoulders and let them drop.",
    "Lightly tuck your chin without looking down.",
    "Look into the distance and blink slowly.",
)
BREAK_SUPPRESSED_MODES = {"arming", "calibrating"}
BreakState = Literal["disabled", "idle", "due", "active", "snoozed"]
SENSITIVITY_THRESHOLD_SCALE = {
    "low": 1.5,
    "normal": 1.2,
    "high": 0.9,
}

FRONT_THRESHOLDS = {
    "head_tilt_deg": {"threshold": 5.0, "mode": "abs"},
    "shoulder_slope_deg": {"threshold": 4.0, "mode": "abs"},
    "trunk_lateral_deg": {"threshold": 4.0, "mode": "abs"},
    "head_lateral_shift_ratio": {"threshold": 0.05, "mode": "abs"},
    "shoulder_raise_ratio": {"threshold": 0.06, "mode": "decrease"},
}
SIDE_THRESHOLDS = {
    "craniovertebral_angle_deg": {"threshold": 5.0, "mode": "decrease"},
    "head_pitch_deg": {"threshold": 7.0, "mode": "abs"},
    "trunk_forward_deg": {"threshold": 5.0, "mode": "abs"},
    "forward_head_ratio": {"threshold": 0.08, "mode": "increase"},
    "chin_forward_ratio": {"threshold": 0.12, "mode": "increase"},
    "neck_compaction_ratio": {"threshold": 0.12, "mode": "decrease"},
}
THRESHOLD_RULES = {
    f"front.{name}": rule for name, rule in FRONT_THRESHOLDS.items()
} | {
    f"side.{name}": rule for name, rule in SIDE_THRESHOLDS.items()
}
METRIC_LABELS = {
    "front.head_tilt_deg": "Head tilt",
    "front.shoulder_slope_deg": "Uneven shoulders",
    "front.trunk_lateral_deg": "Side leaning",
    "front.head_lateral_shift_ratio": "Head shifted to one side",
    "front.shoulder_raise_ratio": "Raised or tense shoulders",
    "side.craniovertebral_angle_deg": "Forward head posture",
    "side.head_pitch_deg": "Looking down too much",
    "side.trunk_forward_deg": "Forward trunk lean",
    "side.forward_head_ratio": "Forward head posture",
    "side.chin_forward_ratio": "Chin poking forward",
    "side.neck_compaction_ratio": "Raised or tense shoulders",
}


def effective_threshold(metric_key: str, sensitivity: str) -> float:
    scale = SENSITIVITY_THRESHOLD_SCALE.get(sensitivity, SENSITIVITY_THRESHOLD_SCALE["normal"])
    return float(THRESHOLD_RULES[metric_key]["threshold"]) * scale


def classify_deviation_levels(
    deviations: dict[str, float],
    sensitivity: str,
) -> tuple[dict[str, float], dict[str, float]]:
    abnormalities = {
        key: deviation
        for key, deviation in deviations.items()
        if deviation > effective_threshold(key, sensitivity)
    }
    warnings = {
        key: deviation
        for key, deviation in deviations.items()
        if deviation > effective_threshold(key, sensitivity) * WARNING_THRESHOLD_RATIO
    }
    return abnormalities, warnings


@dataclass(frozen=True)
class NotificationEvent:
    title: str
    message: str
    level: str
    play_sound: bool
    created_at: float


@dataclass(frozen=True)
class CameraSnapshot:
    online: bool
    frame: np.ndarray | None
    frame_id: int
    backend_name: str
    last_error: str | None
    updated_at: float | None


@dataclass(frozen=True)
class SessionSnapshot:
    mode: str
    status_message: str
    tray_state: str
    paused: bool
    all_streams_online: bool
    front_online: bool
    side_online: bool
    front_backend: str
    side_backend: str
    front_analysis: FrameAnalysis | None
    side_analysis: FrameAnalysis | None
    current_alert_message: str | None
    primary_guidance: GuidanceHint | None
    secondary_guidance: GuidanceHint | None
    guidance_level: str
    break_state: BreakState
    break_seconds_remaining: float | None
    next_break_due_seconds: float | None
    break_steps: tuple[str, ...]


@dataclass
class CalibrationSession:
    started_at: float
    total_samples: int = 0
    valid_samples: int = 0
    unstable_since: float | None = None
    front_samples: list[FrontMetrics] = field(default_factory=list)
    side_samples: list[SideMetrics] = field(default_factory=list)


@dataclass
class ArmingSession:
    started_at: float
    ready_since: float | None = None


@dataclass
class StreamRuntime:
    name: str
    role: CameraRole
    visible_side: Optional[ConfiguredVisibleSide]
    capture: "CaptureWorker"
    analysis: "AnalysisWorker"


class CaptureWorker:
    def __init__(
        self,
        *,
        name: str,
        camera_index: int,
        preferred_backend: str,
        width: int,
        height: int,
        reconnect_interval_seconds: float,
    ) -> None:
        self.name = name
        self._camera = CameraCapture(
            camera_index=camera_index,
            width=width,
            height=height,
            preferred_backend=preferred_backend,
        )
        self._reconnect_interval_seconds = reconnect_interval_seconds
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._run, name=f"{name}Capture", daemon=True)
        self._online = False
        self._frame: np.ndarray | None = None
        self._frame_id = 0
        self._backend_name = "unknown"
        self._last_error: str | None = None
        self._updated_at: float | None = None
        self._logged_offline = False
        self._started = False

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._started:
            self._thread.join(timeout=2.0)
        self._camera.release()

    def snapshot(self) -> CameraSnapshot:
        with self._lock:
            frame = self._frame.copy() if self._frame is not None else None
            return CameraSnapshot(
                online=self._online,
                frame=frame,
                frame_id=self._frame_id,
                backend_name=self._backend_name,
                last_error=self._last_error,
                updated_at=self._updated_at,
            )

    def _run(self) -> None:
        while not self._stop_event.is_set():
            if not self._camera.open():
                self._set_offline("open_failed")
                time.sleep(self._reconnect_interval_seconds)
                continue

            if not self._online:
                self._set_online(self._camera.backend_name)

            success, frame = self._camera.read()
            if not success or frame is None:
                self._camera.release()
                self._set_offline("read_failed")
                time.sleep(self._reconnect_interval_seconds)
                continue

            with self._lock:
                self._frame = frame
                self._frame_id += 1
                self._updated_at = time.monotonic()

        self._camera.release()

    def _set_online(self, backend_name: str) -> None:
        with self._lock:
            self._online = True
            self._backend_name = backend_name
            self._last_error = None
        LOGGER.info("%s camera online via %s", self.name, backend_name)
        self._logged_offline = False

    def _set_offline(self, reason: str) -> None:
        with self._lock:
            self._online = False
            self._frame = None
            self._last_error = reason
        if not self._logged_offline:
            LOGGER.warning("%s camera offline: %s", self.name, reason)
            self._logged_offline = True


class AnalysisWorker:
    def __init__(
        self,
        *,
        name: str,
        role: CameraRole,
        visible_side: Optional[ConfiguredVisibleSide],
        capture_worker: CaptureWorker,
        interval_seconds: float,
    ) -> None:
        self.name = name
        self.capture_worker = capture_worker
        self.interval_seconds = interval_seconds
        self.analyzer = PostureAnalyzer(
            role=role,
            visible_side=visible_side,
            min_detection_confidence=0.6,
            min_tracking_confidence=0.6,
        )
        self._lock = threading.Lock()
        self._render_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._run, name=f"{name}Analysis", daemon=True)
        self._analysis: FrameAnalysis | None = None
        self._last_frame_id = -1
        self._started = False

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._started:
            self._thread.join(timeout=2.0)
        with self._render_lock:
            self.analyzer.close()

    def snapshot(self) -> FrameAnalysis | None:
        with self._lock:
            return self._analysis

    def render(self, frame: np.ndarray, analysis: FrameAnalysis | None) -> np.ndarray:
        if analysis is None:
            return frame.copy()
        with self._render_lock:
            return self.analyzer.draw(frame, analysis)

    def _run(self) -> None:
        last_processed_at = 0.0
        while not self._stop_event.is_set():
            now = time.monotonic()
            if now - last_processed_at < self.interval_seconds:
                time.sleep(0.01)
                continue

            capture_snapshot = self.capture_worker.snapshot()
            if (
                not capture_snapshot.online
                or capture_snapshot.frame is None
                or capture_snapshot.frame_id == self._last_frame_id
            ):
                time.sleep(0.02)
                continue

            try:
                with self._render_lock:
                    analysis = self.analyzer.process(capture_snapshot.frame)
            except Exception:
                LOGGER.exception("Analysis failed for %s camera", self.name)
                analysis = None

            with self._lock:
                self._analysis = analysis
                self._last_frame_id = capture_snapshot.frame_id
            last_processed_at = now


class MonitoringSession:
    def __init__(self, settings: AppSettings, metrics_logger: MetricsLogger | None = None) -> None:
        self.settings = settings
        self._lock = threading.Lock()
        self._streams_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._control_thread = threading.Thread(
            target=self._run_control_loop,
            name="MonitoringSession",
            daemon=True,
        )
        self._preview_renderer = PreviewRenderer()
        self._notifications: list[NotificationEvent] = []
        self._paused = False
        self._mode = "waiting_cameras"
        self._status_message = "Waiting for both cameras."
        self._baseline: PostureBaseline | None = None
        self._arming: ArmingSession | None = None
        self._calibration: CalibrationSession | None = None
        self._tracking_lost_since: float | None = None
        self._monitoring_started_at: float | None = None
        self._metric_active_since: dict[str, float] = {}
        self._metric_last_reminder_at: dict[str, float] = {}
        self._metric_recovered_since: dict[str, float] = {}
        self._current_alert_message: str | None = None
        self._current_alert_until = 0.0
        self._primary_guidance: GuidanceHint | None = None
        self._secondary_guidance: GuidanceHint | None = None
        self._guidance_level = "normal"
        self._all_streams_online_last = False
        self._started = False
        self._last_metrics_log_at = 0.0
        self._metrics_logger = metrics_logger or MetricsLogger()
        self._break_state: BreakState = "disabled"
        self._break_elapsed_seconds = 0.0
        self._break_last_tick_at: float | None = None
        self._break_started_at: float | None = None
        self._break_snooze_until: float | None = None
        self._reset_break_runtime()

        self.streams = self._build_streams(settings)

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        for stream in self._current_streams():
            stream.capture.start()
            stream.analysis.start()
        self._control_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._started:
            self._control_thread.join(timeout=2.0)
        for stream in self._current_streams():
            stream.analysis.stop()
            stream.capture.stop()

    def request_calibration(self) -> None:
        with self._lock:
            if self._paused:
                self._status_message = "Resume monitoring before starting calibration."
                self._queue_notification("NeckGuard", self._status_message, "info", False)
                return

            self._baseline = None
            self._arming = ArmingSession(started_at=time.monotonic())
            self._calibration = None
            self._mode = "arming"
            self._status_message = "Waiting for both views to stabilize before calibration."
            self._clear_alert_runtime()
            self._set_guidance(None, None, "normal")

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self._paused = paused
            self._clear_alert_runtime()
            if paused:
                self._break_last_tick_at = None
            if paused:
                self._mode = "paused"
                self._status_message = "Monitoring is paused."
                self._set_guidance(None, None, "normal")
            else:
                self._mode = "waiting_cameras"
                self._status_message = "Monitoring resumed."

    def update_settings(self, settings: AppSettings) -> None:
        side_changed = settings.side_visible_side != self.settings.side_visible_side
        break_settings_changed = (
            settings.break_reminders_enabled != self.settings.break_reminders_enabled
            or settings.break_interval_minutes != self.settings.break_interval_minutes
            or settings.break_duration_seconds != self.settings.break_duration_seconds
            or settings.break_snooze_minutes != self.settings.break_snooze_minutes
        )
        if side_changed:
            old_streams = list(self._current_streams())
            for stream in old_streams:
                stream.analysis.stop()
                stream.capture.stop()
            new_streams = self._build_streams(settings)
            self._replace_streams(new_streams)
            if self._started and not self._stop_event.is_set():
                for stream in new_streams:
                    stream.capture.start()
                    stream.analysis.start()

        with self._lock:
            self.settings = settings
            if break_settings_changed:
                self._reset_break_runtime()
            if side_changed:
                self._clear_runtime_state()
                self._mode = "awaiting_calibration"
                self._status_message = "Side view setting changed. Please recalibrate before monitoring."
                self._queue_notification("NeckGuard", self._status_message, "info", False)
                self._log_diagnostic(
                    "settings_changed",
                    {
                        "requires_recalibration": True,
                        "side_visible_side": settings.side_visible_side,
                        "sensitivity": settings.sensitivity,
                    },
                )
            elif break_settings_changed:
                self._clear_alert_runtime()
                self._log_diagnostic(
                    "settings_changed",
                    {
                        "requires_recalibration": False,
                        "break_reminders_enabled": settings.break_reminders_enabled,
                        "break_interval_minutes": settings.break_interval_minutes,
                        "break_duration_seconds": settings.break_duration_seconds,
                        "break_snooze_minutes": settings.break_snooze_minutes,
                    },
                )
            else:
                self._clear_alert_runtime()
            if self._paused and side_changed:
                self._mode = "paused"
                self._status_message = (
                    "Side view setting changed. Monitoring is paused; recalibrate after resuming."
                )
            elif self._paused:
                self._mode = "paused"
                self._status_message = "Alert settings updated. Monitoring is still paused."
            elif side_changed:
                pass
            elif self._baseline is not None:
                self._mode = "monitoring"
                self._status_message = self._settings_updated_message(settings)
            else:
                self._status_message = self._settings_updated_message(settings)
            self._set_guidance(None, None, "normal")

    def is_paused(self) -> bool:
        with self._lock:
            return self._paused

    def get_snapshot(self) -> SessionSnapshot:
        streams = self._current_streams()
        front_capture = streams[0].capture.snapshot()
        side_capture = streams[1].capture.snapshot()
        front_analysis = streams[0].analysis.snapshot()
        side_analysis = streams[1].analysis.snapshot()

        with self._lock:
            mode = self._mode
            status_message = self._status_message
            paused = self._paused
            current_alert_message = self._current_alert_message
            current_alert_until = self._current_alert_until
            primary_guidance = self._primary_guidance
            secondary_guidance = self._secondary_guidance
            guidance_level = self._guidance_level
            now = time.monotonic()
            break_state = self._break_state
            break_seconds_remaining = self._break_seconds_remaining(now)
            next_break_due_seconds = self._next_break_due_seconds(now)

        tray_state = self._tray_state(
            mode=mode,
            all_streams_online=front_capture.online and side_capture.online,
            current_alert_message=current_alert_message,
            current_alert_until=current_alert_until,
        )
        return SessionSnapshot(
            mode=mode,
            status_message=status_message,
            tray_state=tray_state,
            paused=paused,
            all_streams_online=front_capture.online and side_capture.online,
            front_online=front_capture.online,
            side_online=side_capture.online,
            front_backend=front_capture.backend_name,
            side_backend=side_capture.backend_name,
            front_analysis=front_analysis,
            side_analysis=side_analysis,
            current_alert_message=current_alert_message,
            primary_guidance=primary_guidance,
            secondary_guidance=secondary_guidance,
            guidance_level=guidance_level,
            break_state=break_state,
            break_seconds_remaining=break_seconds_remaining,
            next_break_due_seconds=next_break_due_seconds,
            break_steps=BREAK_STEPS,
        )

    def drain_notifications(self) -> list[NotificationEvent]:
        with self._lock:
            events = list(self._notifications)
            self._notifications.clear()
            return events

    def start_break_now(self, now: float | None = None, *, notify: bool = True) -> None:
        with self._lock:
            current_time = time.monotonic() if now is None else now
            if not self.settings.break_reminders_enabled:
                self._queue_notification("NeckGuard Break", "Break reminders are disabled.", "info", False)
                return
            if self._paused:
                self._queue_notification(
                    "NeckGuard Break",
                    "Resume monitoring before starting a break.",
                    "info",
                    False,
                )
                return
            self._start_break(current_time, source="manual", notify=notify)

    def snooze_break(self, now: float | None = None) -> None:
        with self._lock:
            current_time = time.monotonic() if now is None else now
            if not self.settings.break_reminders_enabled:
                self._queue_notification("NeckGuard Break", "Break reminders are disabled.", "info", False)
                return
            self._snooze_break(current_time)

    def render_preview_frame(self) -> np.ndarray:
        snapshot = self.get_snapshot()
        stream_states: list[PreviewStreamState] = []

        for stream in self._current_streams():
            capture_snapshot = stream.capture.snapshot()
            analysis = stream.analysis.snapshot()
            frame = None
            if capture_snapshot.online and capture_snapshot.frame is not None:
                frame = stream.analysis.render(capture_snapshot.frame, analysis)

            stream_states.append(
                PreviewStreamState(
                    name=stream.name,
                    role=stream.role,
                    online=capture_snapshot.online,
                    backend_name=capture_snapshot.backend_name,
                    frame=frame,
                    analysis=analysis,
                )
            )

        return self._preview_renderer.render(snapshot=snapshot, streams=stream_states)

    def _build_streams(self, settings: AppSettings) -> list[StreamRuntime]:
        return [
            self._create_stream(
                name="Front",
                role="front",
                visible_side=None,
                camera_index=settings.front_camera_index,
                preferred_backend=settings.front_camera_backend,
            ),
            self._create_stream(
                name="Side",
                role="side",
                visible_side=settings.side_visible_side,
                camera_index=settings.side_camera_index,
                preferred_backend=settings.side_camera_backend,
            ),
        ]

    def _create_stream(
        self,
        *,
        name: str,
        role: CameraRole,
        visible_side: Optional[ConfiguredVisibleSide],
        camera_index: int,
        preferred_backend: str,
    ) -> StreamRuntime:
        capture = CaptureWorker(
            name=name,
            camera_index=camera_index,
            preferred_backend=preferred_backend,
            width=self.settings.camera_width,
            height=self.settings.camera_height,
            reconnect_interval_seconds=self.settings.reconnect_interval_seconds,
        )
        analysis = AnalysisWorker(
            name=name,
            role=role,
            visible_side=visible_side,
            capture_worker=capture,
            interval_seconds=self.settings.analysis_interval_seconds,
        )
        return StreamRuntime(
            name=name,
            role=role,
            visible_side=visible_side,
            capture=capture,
            analysis=analysis,
        )

    def _current_streams(self) -> tuple[StreamRuntime, StreamRuntime]:
        with self._streams_lock:
            streams = tuple(self.streams)
        if len(streams) != 2:
            raise RuntimeError("MonitoringSession requires exactly two streams.")
        return streams

    def _replace_streams(self, streams: list[StreamRuntime]) -> list[StreamRuntime]:
        with self._streams_lock:
            old_streams = self.streams
            self.streams = streams
            return old_streams

    def _run_control_loop(self) -> None:
        while not self._stop_event.is_set():
            now = time.monotonic()
            streams = self._current_streams()
            front_capture = streams[0].capture.snapshot()
            side_capture = streams[1].capture.snapshot()
            analyses = {
                "front": streams[0].analysis.snapshot(),
                "side": streams[1].analysis.snapshot(),
            }
            all_streams_online = front_capture.online and side_capture.online

            with self._lock:
                self._update_connectivity(all_streams_online)
                if self._paused:
                    self._mode = "paused"
                    self._status_message = "Monitoring is paused."
                    self._set_guidance(None, None, "normal")
                elif not all_streams_online:
                    self._mode = "waiting_cameras"
                    self._status_message = "Waiting for both cameras."
                    self._set_guidance(None, None, "normal")
                elif self._mode == "arming":
                    self._update_arming(now, analyses)
                elif self._mode == "calibrating":
                    self._update_calibration(now, analyses)
                elif self._baseline is None:
                    self._mode = "awaiting_calibration"
                    self._status_message = self._awaiting_message(analyses)
                    self._set_guidance(None, None, "normal")
                else:
                    self._update_monitoring(now, analyses)
                self._update_break_timer(now)

            time.sleep(CONTROL_LOOP_SECONDS)

    def _reset_break_runtime(self) -> None:
        self._break_state = "idle" if self.settings.break_reminders_enabled else "disabled"
        self._break_elapsed_seconds = 0.0
        self._break_last_tick_at = None
        self._break_started_at = None
        self._break_snooze_until = None

    def _update_break_timer(self, now: float) -> None:
        if not self.settings.break_reminders_enabled:
            if self._break_state != "disabled":
                self._reset_break_runtime()
            return

        if self._break_state == "disabled":
            self._reset_break_runtime()

        if self._paused:
            self._break_last_tick_at = None
            return

        if self._break_state == "active":
            if self._break_started_at is None:
                self._break_started_at = now
            if now - self._break_started_at >= self.settings.break_duration_seconds:
                self._complete_break(now)
            return

        if self._break_state == "snoozed":
            if self._break_snooze_until is not None and now >= self._break_snooze_until:
                if self._break_reminder_allowed():
                    self._show_break_reminder(now, source="snooze_elapsed")
            return

        if self._break_state == "due":
            return

        if self._break_last_tick_at is None:
            self._break_last_tick_at = now
            return

        self._break_elapsed_seconds += max(0.0, now - self._break_last_tick_at)
        self._break_last_tick_at = now
        if self._break_elapsed_seconds >= self._break_interval_seconds() and self._break_reminder_allowed():
            self._show_break_reminder(now, source="timer")

    def _break_reminder_allowed(self) -> bool:
        return not self._paused and self._mode not in BREAK_SUPPRESSED_MODES

    def _show_break_reminder(self, now: float, *, source: str) -> None:
        self._break_state = "due"
        self._break_last_tick_at = now
        self._break_started_at = None
        self._break_snooze_until = None
        self._queue_notification("NeckGuard Break", self._break_message(), "info", False)
        self._log_diagnostic(
            "break_reminder_shown",
            {
                "source": source,
                "interval_minutes": self.settings.break_interval_minutes,
                "duration_seconds": self.settings.break_duration_seconds,
            },
        )

    def _start_break(self, now: float, *, source: str, notify: bool = True) -> None:
        self._break_state = "active"
        self._break_started_at = now
        self._break_last_tick_at = now
        self._break_elapsed_seconds = 0.0
        self._break_snooze_until = None
        if notify:
            self._queue_notification("NeckGuard Break", self._break_message(), "info", False)
        self._log_diagnostic(
            "break_started",
            {
                "source": source,
                "duration_seconds": self.settings.break_duration_seconds,
            },
        )

    def _snooze_break(self, now: float) -> None:
        self._break_state = "snoozed"
        self._break_started_at = None
        self._break_elapsed_seconds = 0.0
        self._break_last_tick_at = now
        self._break_snooze_until = now + self.settings.break_snooze_minutes * 60.0
        self._queue_notification(
            "NeckGuard Break",
            f"Break snoozed for {self.settings.break_snooze_minutes} minutes.",
            "info",
            False,
        )
        self._log_diagnostic(
            "break_snoozed",
            {
                "snooze_minutes": self.settings.break_snooze_minutes,
            },
        )

    def _complete_break(self, now: float) -> None:
        self._log_diagnostic(
            "break_completed",
            {
                "duration_seconds": self.settings.break_duration_seconds,
            },
        )
        self._queue_notification(
            "NeckGuard Break",
            "Break complete. Return to a relaxed upright posture.",
            "info",
            False,
        )
        self._reset_break_runtime()
        self._break_last_tick_at = now

    def _break_interval_seconds(self) -> float:
        return self.settings.break_interval_minutes * 60.0

    def _break_seconds_remaining(self, now: float) -> float | None:
        if self._break_state != "active" or self._break_started_at is None:
            return None
        return max(0.0, self.settings.break_duration_seconds - (now - self._break_started_at))

    def _next_break_due_seconds(self, now: float) -> float | None:
        if not self.settings.break_reminders_enabled or self._break_state == "disabled":
            return None
        if self._break_state == "due":
            return 0.0
        if self._break_state == "active":
            return None
        if self._break_state == "snoozed":
            if self._break_snooze_until is None:
                return 0.0
            return max(0.0, self._break_snooze_until - now)
        pending_elapsed = self._break_elapsed_seconds
        if self._break_last_tick_at is not None and not self._paused:
            pending_elapsed += max(0.0, now - self._break_last_tick_at)
        return max(0.0, self._break_interval_seconds() - pending_elapsed)

    @staticmethod
    def _break_message() -> str:
        return (
            "Time for a 60-second neck and shoulder reset: relax your shoulders, "
            "lightly tuck your chin, then look into the distance and blink."
        )

    def _update_connectivity(self, all_streams_online: bool) -> None:
        if self._all_streams_online_last and not all_streams_online:
            self._clear_runtime_state()
            self._queue_notification(
                "NeckGuard",
                "One camera disconnected. Monitoring is paused. Restore both cameras and recalibrate.",
                "warning",
                False,
            )
            LOGGER.warning("Camera disconnect detected; clearing active baseline")
        elif not self._all_streams_online_last and all_streams_online:
            self._queue_notification(
                "NeckGuard",
                "Both cameras are online again. Recalibrate before monitoring.",
                "info",
                False,
            )
            self._mode = "awaiting_calibration"
            self._status_message = "Both cameras recovered. Please recalibrate."
            LOGGER.info("Both cameras recovered")

        self._all_streams_online_last = all_streams_online

    def _update_arming(
        self,
        now: float,
        analyses: dict[CameraRole, FrameAnalysis | None],
    ) -> None:
        assert self._arming is not None

        if self._calibration_ready(analyses):
            if self._arming.ready_since is None:
                self._arming.ready_since = now
            stable_for = now - self._arming.ready_since
            remaining = max(0.0, self.settings.calibration_arming_seconds - stable_for)
            if remaining > 0.0:
                self._status_message = f"Preparing calibration. Hold upright for {remaining:.1f} seconds."
                self._set_guidance(None, None, "normal")
                return

            self._mode = "calibrating"
            self._calibration = CalibrationSession(started_at=now)
            self._arming = None
            self._status_message = (
                f"Calibrating. Hold upright for {self.settings.calibration_duration_seconds:.1f} seconds."
            )
            self._set_guidance(None, None, "normal")
            return

        self._arming.ready_since = None
        self._status_message = self._awaiting_message(analyses)
        self._set_guidance(None, None, "normal")

    def _update_calibration(
        self,
        now: float,
        analyses: dict[CameraRole, FrameAnalysis | None],
    ) -> None:
        assert self._calibration is not None

        self._calibration.total_samples += 1
        if self._calibration_ready(analyses):
            self._calibration.unstable_since = None
            self._calibration.valid_samples += 1
            front_metrics = analyses["front"].metrics if analyses["front"] is not None else None
            side_metrics = analyses["side"].metrics if analyses["side"] is not None else None
            if isinstance(front_metrics, FrontMetrics):
                self._calibration.front_samples.append(front_metrics)
            if isinstance(side_metrics, SideMetrics):
                self._calibration.side_samples.append(side_metrics)
        else:
            if self._calibration.unstable_since is None:
                self._calibration.unstable_since = now
            elif (
                now - self._calibration.unstable_since
                > self.settings.calibration_allowed_unstable_seconds
            ):
                self._mode = "awaiting_calibration"
                self._arming = None
                self._calibration = None
                reason = self._calibration_failure_reason(analyses)
                self._status_message = f"Calibration failed: {reason}"
                self._queue_notification(
                    "NeckGuard",
                    f"Calibration failed: {reason}. Start again.",
                    "warning",
                    False,
                )
                self._log_diagnostic(
                    "calibration_failed",
                    {
                        "reason": reason,
                        "analyses": self._analyses_payload(analyses),
                    },
                )
                return

        elapsed = now - self._calibration.started_at
        remaining = max(0.0, self.settings.calibration_duration_seconds - elapsed)
        if self._calibration_ready(analyses):
            self._status_message = f"Calibrating. Hold upright for {remaining:.1f} seconds."
        else:
            self._status_message = f"Calibrating. Return to the camera view for {remaining:.1f} seconds."
        self._set_guidance(None, None, "normal")

        if elapsed < self.settings.calibration_duration_seconds:
            return

        valid_ratio = (
            self._calibration.valid_samples / self._calibration.total_samples
            if self._calibration.total_samples
            else 0.0
        )
        enough_samples = (
            self._calibration.valid_samples >= self.settings.calibration_min_valid_samples
            and len(self._calibration.front_samples) >= self.settings.calibration_min_valid_samples
            and len(self._calibration.side_samples) >= self.settings.calibration_min_valid_samples
            and valid_ratio >= self.settings.calibration_min_valid_ratio
        )

        if enough_samples:
            self._baseline = PostureBaseline(
                front=median_metrics(self._calibration.front_samples),
                side=median_metrics(self._calibration.side_samples),
            )
            self._mode = "monitoring"
            self._monitoring_started_at = now
            self._status_message = "Calibration complete. Starting posture monitoring."
            self._queue_notification(
                "NeckGuard",
                "Calibration complete. Posture monitoring has started.",
                "info",
                False,
            )
            self._log_diagnostic(
                "calibration_succeeded",
                {
                    "total_samples": self._calibration.total_samples,
                    "valid_samples": self._calibration.valid_samples,
                    "front_samples": len(self._calibration.front_samples),
                    "side_samples": len(self._calibration.side_samples),
                    "valid_ratio": valid_ratio,
                    "baseline": {
                        "front": self._baseline.front,
                        "side": self._baseline.side,
                    },
                },
            )
            LOGGER.info("Calibration completed successfully")
        else:
            reason = self._not_enough_samples_reason(valid_ratio)
            self._baseline = None
            self._mode = "awaiting_calibration"
            self._status_message = f"Calibration failed: {reason}"
            self._queue_notification(
                "NeckGuard",
                f"Calibration failed: {reason}. Start again.",
                "warning",
                False,
            )
            self._log_diagnostic(
                "calibration_failed",
                {
                    "reason": reason,
                    "total_samples": self._calibration.total_samples,
                    "valid_samples": self._calibration.valid_samples,
                    "front_samples": len(self._calibration.front_samples),
                    "side_samples": len(self._calibration.side_samples),
                    "valid_ratio": valid_ratio,
                    "analyses": self._analyses_payload(analyses),
                },
            )
            LOGGER.warning("Calibration failed: not enough valid samples")

        self._arming = None
        self._calibration = None
        self._tracking_lost_since = None
        self._clear_alert_runtime()
        self._set_guidance(None, None, "normal")

    def _update_monitoring(
        self,
        now: float,
        analyses: dict[CameraRole, FrameAnalysis | None],
    ) -> None:
        if self._baseline is None:
            self._mode = "awaiting_calibration"
            self._status_message = "Calibrate an upright posture before monitoring."
            self._set_guidance(None, None, "normal")
            return

        if not self._required_views_tracked(analyses):
            if self._tracking_lost_since is None:
                self._tracking_lost_since = now
                self._current_alert_message = None
                self._current_alert_until = 0.0

            if now - self._tracking_lost_since >= TRACKING_LOST_TIMEOUT_SECONDS:
                self._status_message = (
                    "Step back into both camera views to resume monitoring. "
                    "Your calibration is still saved."
                )
            else:
                self._status_message = "Landmarks are temporarily unstable. Reacquiring."
            self._set_guidance(None, None, "normal")
            return

        self._tracking_lost_since = None
        if (
            self._monitoring_started_at is not None
            and now - self._monitoring_started_at < self.settings.monitoring_grace_seconds
        ):
            self._status_message = "Monitoring has started and is stabilizing."
            self._set_guidance(None, None, "normal")
            return

        deviations = self._evaluate_deviations(analyses, self._baseline)
        abnormalities, warnings = classify_deviation_levels(deviations, self.settings.sensitivity)

        primary_guidance, secondary_guidance, guidance_level = self._select_guidance(
            abnormalities=abnormalities,
            warnings=warnings,
        )
        self._set_guidance(primary_guidance, secondary_guidance, guidance_level)
        self._update_metric_states(now, abnormalities)
        self._log_metrics_if_due(now, analyses, deviations, warnings, abnormalities, guidance_level)

        if primary_guidance is not None:
            if guidance_level == "alert":
                self._status_message = f"Adjust now: {primary_guidance.title}."
            else:
                self._status_message = f"Adjustment suggested: {primary_guidance.title}."
        else:
            self._status_message = "Current posture is stable. Keep it up."
            if self._mode == "alerting" and self._current_alert_message is None:
                self._mode = "monitoring"

    def _update_metric_states(
        self,
        now: float,
        abnormalities: dict[str, float],
    ) -> None:
        for metric_key in THRESHOLD_RULES:
            if metric_key in abnormalities:
                self._metric_recovered_since.pop(metric_key, None)
                active_since = self._metric_active_since.setdefault(metric_key, now)
                if now - active_since < self.settings.alert_trigger_seconds:
                    continue

                last_reminder = self._metric_last_reminder_at.get(metric_key)
                if last_reminder is None or now - last_reminder >= self.settings.alert_repeat_seconds:
                    self._metric_last_reminder_at[metric_key] = now
                    self._mode = "alerting"
                    self._current_alert_message = self._alert_message(metric_key)
                    self._current_alert_until = now + self.settings.alert_cooldown_seconds
                    message = self._current_alert_message
                    self._queue_notification(
                        "NeckGuard Posture Alert",
                        message,
                        "alert",
                        True,
                    )
                    self._log_diagnostic(
                        "posture_alert",
                        {
                            "metric_key": metric_key,
                            "message": message,
                            "sensitivity": self.settings.sensitivity,
                        },
                    )
            else:
                self._metric_active_since.pop(metric_key, None)
                if metric_key in self._metric_last_reminder_at:
                    recovered_since = self._metric_recovered_since.setdefault(metric_key, now)
                    if now - recovered_since >= self.settings.recovery_reset_seconds:
                        self._metric_last_reminder_at.pop(metric_key, None)
                        self._metric_recovered_since.pop(metric_key, None)

        if self._current_alert_message is not None and now >= self._current_alert_until:
            self._current_alert_message = None
            if self._mode == "alerting":
                self._mode = "monitoring"

    def _evaluate_deviations(
        self,
        analyses: dict[CameraRole, FrameAnalysis | None],
        baseline: PostureBaseline,
    ) -> dict[str, float]:
        front_metrics = analyses["front"].metrics if analyses["front"] is not None else None
        side_metrics = analyses["side"].metrics if analyses["side"] is not None else None
        front_values = (
            {f"front.{name}": value for name, value in front_metrics.as_dict().items()}
            if front_metrics is not None
            else {}
        )
        side_values = (
            {f"side.{name}": value for name, value in side_metrics.as_dict().items()}
            if side_metrics is not None
            else {}
        )
        current_values = front_values | side_values
        baseline_values = {
            f"front.{name}": value for name, value in baseline.front.as_dict().items()
        } | {
            f"side.{name}": value for name, value in baseline.side.as_dict().items()
        }

        deviations: dict[str, float] = {}
        for key in current_values.keys() & baseline_values.keys():
            current_value = current_values[key]
            baseline_value = baseline_values[key]
            rule = THRESHOLD_RULES[key]
            if rule["mode"] == "decrease":
                deviation = baseline_value - current_value
            elif rule["mode"] == "increase":
                deviation = current_value - baseline_value
            else:
                deviation = abs(current_value - baseline_value)

            if deviation > 0:
                deviations[key] = deviation

        return deviations

    def _log_metrics_if_due(
        self,
        now: float,
        analyses: dict[CameraRole, FrameAnalysis | None],
        deviations: dict[str, float],
        warnings: dict[str, float],
        abnormalities: dict[str, float],
        guidance_level: str,
    ) -> None:
        if now - self._last_metrics_log_at < METRICS_LOG_INTERVAL_SECONDS:
            return
        self._last_metrics_log_at = now
        self._log_diagnostic(
            "posture_metrics",
            {
                "mode": self._mode,
                "sensitivity": self.settings.sensitivity,
                "analyses": self._analyses_payload(analyses),
                "deviations": deviations,
                "warnings": warnings,
                "alerts": abnormalities,
                "guidance_level": guidance_level,
            },
        )

    def _select_guidance(
        self,
        *,
        abnormalities: dict[str, float],
        warnings: dict[str, float],
    ) -> tuple[GuidanceHint | None, GuidanceHint | None, str]:
        ranked: dict[str, tuple[GuidanceHint, float]] = {}
        for severity, metrics in (("alert", abnormalities), ("warning", warnings)):
            for metric_key, deviation in metrics.items():
                hint = build_guidance_hint(metric_key, severity)
                if hint is None:
                    continue

                score = deviation / max(THRESHOLD_RULES[metric_key]["threshold"], 1e-6)
                existing = ranked.get(hint.id)
                if existing is None:
                    ranked[hint.id] = (hint, score)
                    continue

                current_hint, current_score = existing
                if self._guidance_candidate_is_better(hint, score, current_hint, current_score):
                    ranked[hint.id] = (hint, score)

        if not ranked:
            return None, None, "normal"

        sorted_hints = sorted(
            ranked.values(),
            key=lambda item: (
                item[0].priority,
                0 if item[0].severity == "alert" else 1,
                -item[1],
            ),
        )
        primary = sorted_hints[0][0]
        secondary = sorted_hints[1][0] if len(sorted_hints) > 1 else None
        level = "alert" if primary.severity == "alert" else "warning"
        return primary, secondary, level

    @staticmethod
    def _guidance_candidate_is_better(
        candidate: GuidanceHint,
        candidate_score: float,
        current: GuidanceHint,
        current_score: float,
    ) -> bool:
        if candidate.severity != current.severity:
            return candidate.severity == "alert"
        if candidate.priority != current.priority:
            return candidate.priority < current.priority
        return candidate_score > current_score

    def _calibration_ready(self, analyses: dict[CameraRole, FrameAnalysis | None]) -> bool:
        return all(analysis is not None and analysis.calibration_ready for analysis in analyses.values())

    def _required_views_tracked(self, analyses: dict[CameraRole, FrameAnalysis | None]) -> bool:
        return all(
            analysis is not None
            and not analysis.missing_required_points
            and analysis.metrics is not None
            for analysis in analyses.values()
        )

    def _awaiting_message(self, analyses: dict[CameraRole, FrameAnalysis | None]) -> str:
        reasons = [
            f"{'Front view' if analysis.role == 'front' else 'Side view'}: {analysis.readiness_reason}"
            for analysis in analyses.values()
            if analysis is not None and not analysis.calibration_ready
        ]
        if reasons:
            return " / ".join(dict.fromkeys(reasons))
        return "Both views are ready. Start calibration."

    def _calibration_failure_reason(
        self,
        analyses: dict[CameraRole, FrameAnalysis | None],
    ) -> str:
        reasons = []
        for role in ("front", "side"):
            analysis = analyses.get(role)
            label = "front view" if role == "front" else "side view"
            if analysis is None:
                reasons.append(f"{label} has no analysis")
            elif analysis.missing_required_points:
                missing = ", ".join(analysis.missing_required_points[:3])
                reasons.append(f"{label} missing {missing}")
            elif not analysis.calibration_quality.passed:
                reasons.append(f"{label} setup: {analysis.calibration_quality.summary}")
        return "; ".join(reasons) if reasons else "landmark tracking was unstable"

    def _not_enough_samples_reason(self, valid_ratio: float) -> str:
        assert self._calibration is not None
        reasons = []
        if self._calibration.valid_samples < self.settings.calibration_min_valid_samples:
            reasons.append(
                f"only {self._calibration.valid_samples} valid samples collected"
            )
        if len(self._calibration.front_samples) < self.settings.calibration_min_valid_samples:
            reasons.append(f"front view only had {len(self._calibration.front_samples)} valid samples")
        if len(self._calibration.side_samples) < self.settings.calibration_min_valid_samples:
            reasons.append(f"side view only had {len(self._calibration.side_samples)} valid samples")
        if valid_ratio < self.settings.calibration_min_valid_ratio:
            reasons.append(f"valid sample ratio was {valid_ratio:.0%}")
        return "; ".join(reasons) if reasons else "not enough valid samples"

    def _analyses_payload(
        self,
        analyses: dict[CameraRole, FrameAnalysis | None],
    ) -> dict[str, dict[str, object] | None]:
        return {
            role: self._analysis_payload(analysis)
            for role, analysis in analyses.items()
        }

    @staticmethod
    def _analysis_payload(analysis: FrameAnalysis | None) -> dict[str, object] | None:
        if analysis is None:
            return None
        return {
            "calibration_ready": analysis.calibration_ready,
            "readiness_reason": analysis.readiness_reason,
            "missing_required_points": analysis.missing_required_points,
            "missing_optional_points": analysis.missing_optional_points,
            "calibration_quality": {
                "passed": analysis.calibration_quality.passed,
                "score": analysis.calibration_quality.score,
                "issues": analysis.calibration_quality.issues,
                "guidance": analysis.calibration_quality.guidance,
            },
            "metrics": analysis.metrics.as_dict() if analysis.metrics is not None else {},
        }

    def _settings_updated_message(self, settings: AppSettings) -> str:
        break_text = (
            f"break every {settings.break_interval_minutes}m"
            if settings.break_reminders_enabled
            else "break reminders off"
        )
        return (
            f"Settings updated. Alert trigger {settings.alert_trigger_seconds:.1f}s, "
            f"sensitivity {settings.sensitivity}, {break_text}."
        )

    def _alert_message(self, metric_key: str) -> str:
        hint = build_guidance_hint(metric_key, "alert")
        if hint is not None:
            return f"{hint.title}: {hint.short_action}"
        return f"Please adjust posture: {METRIC_LABELS.get(metric_key, metric_key)}"

    def _queue_notification(
        self,
        title: str,
        message: str,
        level: str,
        play_sound: bool,
    ) -> None:
        self._notifications.append(
            NotificationEvent(
                title=title,
                message=message,
                level=level,
                play_sound=play_sound,
                created_at=time.monotonic(),
            )
        )

    def _log_diagnostic(self, event_type: str, payload: dict[str, object]) -> None:
        try:
            self._metrics_logger.write(event_type, payload)
        except OSError:
            LOGGER.exception("Failed to write metrics diagnostic event")

    def _clear_alert_runtime(self) -> None:
        self._tracking_lost_since = None
        self._metric_active_since.clear()
        self._metric_last_reminder_at.clear()
        self._metric_recovered_since.clear()
        self._current_alert_message = None
        self._current_alert_until = 0.0

    def _clear_runtime_state(self) -> None:
        self._baseline = None
        self._arming = None
        self._calibration = None
        self._tracking_lost_since = None
        self._monitoring_started_at = None
        self._clear_alert_runtime()
        self._set_guidance(None, None, "normal")

    def _set_guidance(
        self,
        primary: GuidanceHint | None,
        secondary: GuidanceHint | None,
        level: str,
    ) -> None:
        self._primary_guidance = primary
        self._secondary_guidance = secondary
        self._guidance_level = level

    @staticmethod
    def _tray_state(
        mode: str,
        all_streams_online: bool,
        current_alert_message: str | None,
        current_alert_until: float,
    ) -> str:
        now = time.monotonic()
        if current_alert_message is not None and now < current_alert_until:
            return "red"
        if mode in {"arming", "calibrating"}:
            return "blue"
        if mode == "monitoring" and all_streams_online:
            return "green"
        return "gray"
