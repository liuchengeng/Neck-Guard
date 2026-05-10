from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from camera.capture import CameraCapture
from runtime.guidance import GuidanceHint, build_guidance_hint
from runtime.preview_renderer import PreviewRenderer, PreviewStreamState, WINDOW_NAME
from utils.settings_store import AppSettings
from vision.posture_monitor import (
    CameraRole,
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
WARNING_THRESHOLD_RATIO = 0.6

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
    "front.head_tilt_deg": "头歪",
    "front.shoulder_slope_deg": "高低肩",
    "front.trunk_lateral_deg": "身体侧倾",
    "front.head_lateral_shift_ratio": "头偏向一侧",
    "front.shoulder_raise_ratio": "耸肩 / 肩膀紧张",
    "side.craniovertebral_angle_deg": "头前伸",
    "side.head_pitch_deg": "低头过多",
    "side.trunk_forward_deg": "身体前倾",
    "side.forward_head_ratio": "头前伸",
    "side.chin_forward_ratio": "下巴前探",
    "side.neck_compaction_ratio": "耸肩 / 肩膀紧张",
}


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
    visible_side: Optional[VisibleSide]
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
        visible_side: Optional[VisibleSide],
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
    def __init__(self, settings: AppSettings) -> None:
        self.settings = settings
        self._lock = threading.Lock()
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
        self._status_message = "等待双摄连接。"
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

        self.streams = [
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
                visible_side="left",
                camera_index=settings.side_camera_index,
                preferred_backend=settings.side_camera_backend,
            ),
        ]

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        for stream in self.streams:
            stream.capture.start()
            stream.analysis.start()
        self._control_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._started:
            self._control_thread.join(timeout=2.0)
        for stream in self.streams:
            stream.analysis.stop()
            stream.capture.stop()

    def request_calibration(self) -> None:
        with self._lock:
            if self._paused:
                self._status_message = "请先恢复监测，再开始标定。"
                self._queue_notification("NeckGuard", self._status_message, "info", False)
                return

            self._baseline = None
            self._arming = ArmingSession(started_at=time.monotonic())
            self._calibration = None
            self._mode = "arming"
            self._status_message = "正在等待双视角稳定，准备开始标定。"
            self._clear_alert_runtime()
            self._set_guidance(None, None, "normal")

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self._paused = paused
            self._clear_alert_runtime()
            if paused:
                self._mode = "paused"
                self._status_message = "监测已暂停。"
                self._set_guidance(None, None, "normal")
            else:
                self._mode = "waiting_cameras"
                self._status_message = "监测已恢复。"

    def update_settings(self, settings: AppSettings) -> None:
        with self._lock:
            self.settings = settings
            self._clear_alert_runtime()
            if self._paused:
                self._mode = "paused"
                self._status_message = "提醒设置已更新，监测仍处于暂停状态。"
            elif self._baseline is not None:
                self._mode = "monitoring"
                self._status_message = f"报警触发时间已更新为 {settings.alert_trigger_seconds:.1f} 秒。"
            else:
                self._status_message = f"报警触发时间已更新为 {settings.alert_trigger_seconds:.1f} 秒。"
            self._set_guidance(None, None, "normal")

    def is_paused(self) -> bool:
        with self._lock:
            return self._paused

    def get_snapshot(self) -> SessionSnapshot:
        front_capture = self.streams[0].capture.snapshot()
        side_capture = self.streams[1].capture.snapshot()
        front_analysis = self.streams[0].analysis.snapshot()
        side_analysis = self.streams[1].analysis.snapshot()

        with self._lock:
            mode = self._mode
            status_message = self._status_message
            paused = self._paused
            current_alert_message = self._current_alert_message
            current_alert_until = self._current_alert_until
            primary_guidance = self._primary_guidance
            secondary_guidance = self._secondary_guidance
            guidance_level = self._guidance_level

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
        )

    def drain_notifications(self) -> list[NotificationEvent]:
        with self._lock:
            events = list(self._notifications)
            self._notifications.clear()
            return events

    def render_preview_frame(self) -> np.ndarray:
        snapshot = self.get_snapshot()
        stream_states: list[PreviewStreamState] = []

        for stream in self.streams:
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

    def _create_stream(
        self,
        *,
        name: str,
        role: CameraRole,
        visible_side: Optional[VisibleSide],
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

    def _run_control_loop(self) -> None:
        while not self._stop_event.is_set():
            now = time.monotonic()
            front_capture = self.streams[0].capture.snapshot()
            side_capture = self.streams[1].capture.snapshot()
            analyses = {
                "front": self.streams[0].analysis.snapshot(),
                "side": self.streams[1].analysis.snapshot(),
            }
            all_streams_online = front_capture.online and side_capture.online

            with self._lock:
                self._update_connectivity(all_streams_online)
                if self._paused:
                    self._mode = "paused"
                    self._status_message = "监测已暂停。"
                    self._set_guidance(None, None, "normal")
                elif not all_streams_online:
                    self._mode = "waiting_cameras"
                    self._status_message = "等待双摄连接。"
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

            time.sleep(CONTROL_LOOP_SECONDS)

    def _update_connectivity(self, all_streams_online: bool) -> None:
        if self._all_streams_online_last and not all_streams_online:
            self._clear_runtime_state()
            self._queue_notification(
                "NeckGuard",
                "有一路摄像头断开，监测已暂停。请恢复双摄后重新标定。",
                "warning",
                False,
            )
            LOGGER.warning("Camera disconnect detected; clearing active baseline")
        elif not self._all_streams_online_last and all_streams_online:
            self._queue_notification(
                "NeckGuard",
                "双摄已恢复在线，请重新标定后开始监测。",
                "info",
                False,
            )
            self._mode = "awaiting_calibration"
            self._status_message = "双摄已恢复，请重新标定。"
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
                self._status_message = f"准备标定中，请保持端正 {remaining:.1f} 秒。"
                self._set_guidance(None, None, "normal")
                return

            self._mode = "calibrating"
            self._calibration = CalibrationSession(started_at=now)
            self._arming = None
            self._status_message = (
                f"标定中，请保持端正 {self.settings.calibration_duration_seconds:.1f} 秒。"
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
                self._status_message = "标定失败：跟踪在标定中断开。"
                self._queue_notification(
                    "NeckGuard",
                    "标定失败：关键点跟踪不稳定，请重新开始。",
                    "warning",
                    False,
                )
                return

        elapsed = now - self._calibration.started_at
        remaining = max(0.0, self.settings.calibration_duration_seconds - elapsed)
        if self._calibration_ready(analyses):
            self._status_message = f"标定中，请保持端正 {remaining:.1f} 秒。"
        else:
            self._status_message = f"标定中，请重新回到画面 {remaining:.1f} 秒。"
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
            self._status_message = "标定完成，正在开始姿势监测。"
            self._queue_notification(
                "NeckGuard",
                "标定完成，姿势监测已开始。",
                "info",
                False,
            )
            LOGGER.info("Calibration completed successfully")
        else:
            self._baseline = None
            self._mode = "awaiting_calibration"
            self._status_message = "标定失败：有效样本不足。"
            self._queue_notification(
                "NeckGuard",
                "标定失败：有效样本不足，请重新开始。",
                "warning",
                False,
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
        if not self._required_views_tracked(analyses) or self._baseline is None:
            if self._tracking_lost_since is None:
                self._tracking_lost_since = now
                self._status_message = "关键点暂时不稳定，正在重新捕捉。"
                self._set_guidance(None, None, "normal")
            elif now - self._tracking_lost_since >= TRACKING_LOST_TIMEOUT_SECONDS:
                self._clear_runtime_state()
                self._mode = "awaiting_calibration"
                self._status_message = "关键点已丢失，请重新标定。"
                self._queue_notification(
                    "NeckGuard",
                    "关键点已丢失，请在双视角恢复后重新标定。",
                    "warning",
                    False,
                )
            return

        self._tracking_lost_since = None
        if (
            self._monitoring_started_at is not None
            and now - self._monitoring_started_at < self.settings.monitoring_grace_seconds
        ):
            self._status_message = "监测已开始，正在稳定中。"
            self._set_guidance(None, None, "normal")
            return

        deviations = self._evaluate_deviations(analyses, self._baseline)
        abnormalities = {
            key: deviation
            for key, deviation in deviations.items()
            if deviation > THRESHOLD_RULES[key]["threshold"]
        }
        warnings = {
            key: deviation
            for key, deviation in deviations.items()
            if deviation > THRESHOLD_RULES[key]["threshold"] * WARNING_THRESHOLD_RATIO
        }

        primary_guidance, secondary_guidance, guidance_level = self._select_guidance(
            abnormalities=abnormalities,
            warnings=warnings,
        )
        self._set_guidance(primary_guidance, secondary_guidance, guidance_level)
        self._update_metric_states(now, abnormalities)

        if primary_guidance is not None:
            if guidance_level == "alert":
                self._status_message = f"请立即调整：{primary_guidance.title}。"
            else:
                self._status_message = f"建议调整：{primary_guidance.title}。"
        else:
            self._status_message = "当前姿势较稳，继续保持。"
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
                    self._queue_notification(
                        "NeckGuard 姿势提醒",
                        self._current_alert_message,
                        "alert",
                        True,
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
        return self._calibration_ready(analyses)

    def _awaiting_message(self, analyses: dict[CameraRole, FrameAnalysis | None]) -> str:
        reasons = [
            f"{'前视' if analysis.role == 'front' else '侧视'}：{analysis.readiness_reason}"
            for analysis in analyses.values()
            if analysis is not None and not analysis.calibration_ready
        ]
        if reasons:
            return " / ".join(dict.fromkeys(reasons))
        return "双视角已就绪，可以开始标定。"

    def _alert_message(self, metric_key: str) -> str:
        hint = build_guidance_hint(metric_key, "alert")
        if hint is not None:
            return f"{hint.title}：{hint.short_action}"
        return f"请调整姿势：{METRIC_LABELS.get(metric_key, metric_key)}"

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
