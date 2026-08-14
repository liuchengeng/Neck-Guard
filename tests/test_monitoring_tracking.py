from __future__ import annotations

import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from runtime.calibration import ArmingSession, CalibrationSession
from runtime.monitoring_session import MonitoringSession
from runtime.posture_alerts import PostureAlertTracker
from utils.settings_store import AppSettings
from vision.posture_monitor import (
    CalibrationQuality,
    FrameAnalysis,
    FrontMetrics,
    PostureBaseline,
    SideMetrics,
    ViewLandmarks,
)


def make_analysis(
    *,
    role: str,
    calibration_ready: bool,
    missing_required_points: tuple[str, ...] = (),
    metrics: FrontMetrics | SideMetrics | None,
) -> FrameAnalysis:
    return FrameAnalysis(
        role=role,
        visible_side="left" if role == "side" else None,
        landmarks=ViewLandmarks(role=role, points={}, missing_points=missing_required_points),
        required_points_present=(),
        optional_points_present=(),
        missing_required_points=missing_required_points,
        missing_optional_points=(),
        readiness_reason="Ready for calibration" if calibration_ready else "Adjust camera setup",
        calibration_ready=calibration_ready,
        metrics=metrics,
        message="",
        calibration_quality=CalibrationQuality(
            passed=calibration_ready,
            score=100.0 if calibration_ready else 65.0,
            issues=() if calibration_ready else ("Camera setup needs adjustment",),
            guidance=() if calibration_ready else ("Recenter the camera before calibration.",),
        ),
    )


def make_front_metrics() -> FrontMetrics:
    return FrontMetrics(
        head_tilt_deg=0.0,
        shoulder_slope_deg=0.0,
        trunk_lateral_deg=None,
        head_lateral_shift_ratio=0.0,
        shoulder_raise_ratio=0.5,
    )


def make_side_metrics() -> SideMetrics:
    return SideMetrics(
        craniovertebral_angle_deg=55.0,
        head_pitch_deg=0.0,
        trunk_forward_deg=None,
        forward_head_ratio=0.4,
        chin_forward_ratio=0.8,
        neck_compaction_ratio=1.8,
    )


def make_monitoring_session() -> MonitoringSession:
    session = MonitoringSession.__new__(MonitoringSession)
    session.settings = AppSettings()
    session._baseline = PostureBaseline(front=make_front_metrics(), side=make_side_metrics())
    session._mode = "monitoring"
    session._status_message = "Current posture is stable."
    session._tracking_lost_since = None
    session._monitoring_started_at = None
    session._notifications = []
    session._current_alert_message = None
    session._current_alert_until = 0.0
    session._metric_active_since = {}
    session._metric_last_reminder_at = {}
    session._metric_recovered_since = {}
    session._alert_tracker = PostureAlertTracker()
    session._last_metrics_log_at = 0.0
    session._primary_guidance = None
    session._secondary_guidance = None
    session._guidance_level = "normal"
    session._metrics_logger = _NullMetricsLogger()
    return session


class _NullMetricsLogger:
    def write(self, event_type: str, payload: dict[str, object]) -> None:
        del event_type, payload


class MonitoringTrackingTests(unittest.TestCase):
    def test_calibration_does_not_start_until_both_cameras_are_online(self) -> None:
        session = MonitoringSession.__new__(MonitoringSession)
        session._lock = threading.Lock()
        session._paused = False
        session._mode = "waiting_cameras"
        session._status_message = "Waiting for both cameras."
        session._baseline = object()
        session._notifications = []
        streams = (
            SimpleNamespace(capture=SimpleNamespace(snapshot=lambda: SimpleNamespace(online=False))),
            SimpleNamespace(capture=SimpleNamespace(snapshot=lambda: SimpleNamespace(online=True))),
        )
        session._current_streams = lambda: streams

        started = session.request_calibration()

        self.assertFalse(started)
        self.assertEqual(session._mode, "waiting_cameras")
        self.assertIsNotNone(session._baseline)
        self.assertEqual(
            session._status_message,
            "Connect both cameras before starting calibration.",
        )

    def test_camera_index_change_requires_stream_restart(self) -> None:
        previous = AppSettings(front_camera_index=1, side_camera_index=0)
        current = AppSettings(front_camera_index=2, side_camera_index=0)

        self.assertTrue(MonitoringSession._camera_settings_changed(previous, current))
        self.assertFalse(MonitoringSession._camera_settings_changed(previous, previous))

    def test_rebuilt_streams_use_the_new_capture_settings(self) -> None:
        session = MonitoringSession.__new__(MonitoringSession)
        session.settings = AppSettings(camera_width=640, camera_height=480)
        updated = AppSettings(
            camera_width=1280,
            camera_height=720,
            reconnect_interval_seconds=4.0,
            analysis_interval_seconds=0.25,
        )

        with (
            patch("runtime.monitoring_session.CaptureWorker") as capture_worker,
            patch("runtime.monitoring_session.AnalysisWorker") as analysis_worker,
        ):
            session._build_streams(updated)

        self.assertEqual(capture_worker.call_count, 2)
        for call in capture_worker.call_args_list:
            self.assertEqual(call.kwargs["width"], 1280)
            self.assertEqual(call.kwargs["height"], 720)
            self.assertEqual(call.kwargs["reconnect_interval_seconds"], 4.0)
        for call in analysis_worker.call_args_list:
            self.assertEqual(call.kwargs["interval_seconds"], 0.25)

    def test_first_online_tick_preserves_a_calibration_request(self) -> None:
        session = MonitoringSession.__new__(MonitoringSession)
        session._all_streams_online_last = False
        session._mode = "arming"
        session._arming = ArmingSession(started_at=100.0)
        session._notifications = []

        session._update_connectivity(True)

        self.assertEqual(session._mode, "arming")
        self.assertIsNotNone(session._arming)
        self.assertEqual(session._notifications, [])

    def test_tray_state_distinguishes_waiting_calibration_and_paused(self) -> None:
        self.assertEqual(MonitoringSession._tray_state("waiting_cameras", False, None, 0.0), "yellow")
        self.assertEqual(MonitoringSession._tray_state("awaiting_calibration", True, None, 0.0), "blue")
        self.assertEqual(MonitoringSession._tray_state("awaiting_calibration", False, None, 0.0), "yellow")
        self.assertEqual(MonitoringSession._tray_state("paused", False, None, 0.0), "gray")

    def test_calibration_does_not_count_the_same_analysis_frame_repeatedly(self) -> None:
        session = make_monitoring_session()
        session.settings = AppSettings(
            calibration_duration_seconds=5.0,
            calibration_min_valid_samples=30,
            calibration_min_valid_ratio=0.7,
        )
        session._baseline = None
        session._mode = "calibrating"
        session._calibration = CalibrationSession(started_at=0.0)
        session._arming = None
        session._analysis_frame_ids = {"front": 1, "side": 1}
        analyses = {
            "front": make_analysis(
                role="front",
                calibration_ready=True,
                metrics=make_front_metrics(),
            ),
            "side": make_analysis(
                role="side",
                calibration_ready=True,
                metrics=make_side_metrics(),
            ),
        }

        for index in range(101):
            session._update_calibration(index * 0.05, analyses)

        self.assertIsNone(session._baseline)
        self.assertEqual(session._mode, "awaiting_calibration")

    def test_tracking_does_not_require_calibration_quality_after_baseline_exists(self) -> None:
        session = MonitoringSession.__new__(MonitoringSession)
        front = make_analysis(
            role="front",
            calibration_ready=False,
            metrics=make_front_metrics(),
        )
        side = make_analysis(
            role="side",
            calibration_ready=False,
            metrics=make_side_metrics(),
        )

        self.assertTrue(session._required_views_tracked({"front": front, "side": side}))

    def test_tracking_still_requires_landmarks_and_metrics(self) -> None:
        session = MonitoringSession.__new__(MonitoringSession)
        front = make_analysis(
            role="front",
            calibration_ready=False,
            missing_required_points=("left_eye_outer",),
            metrics=None,
        )
        side = make_analysis(
            role="side",
            calibration_ready=True,
            metrics=make_side_metrics(),
        )

        self.assertFalse(session._required_views_tracked({"front": front, "side": side}))

    def test_temporary_absence_preserves_baseline_and_does_not_require_recalibration(self) -> None:
        session = make_monitoring_session()
        missing_front = make_analysis(
            role="front",
            calibration_ready=False,
            missing_required_points=("left_eye_outer",),
            metrics=None,
        )
        missing_side = make_analysis(
            role="side",
            calibration_ready=False,
            missing_required_points=("left_ear",),
            metrics=None,
        )

        session._update_monitoring(100.0, {"front": missing_front, "side": missing_side})
        session._update_monitoring(105.0, {"front": missing_front, "side": missing_side})

        self.assertIsNotNone(session._baseline)
        self.assertEqual(session._mode, "monitoring")
        self.assertIn("calibration is still saved", session._status_message)
        self.assertEqual(session._notifications, [])

    def test_tracking_gap_resets_continuous_alert_duration(self) -> None:
        session = make_monitoring_session()
        abnormal_front = make_analysis(
            role="front",
            calibration_ready=False,
            metrics=FrontMetrics(
                head_tilt_deg=10.0,
                shoulder_slope_deg=0.0,
                trunk_lateral_deg=None,
                head_lateral_shift_ratio=0.0,
                shoulder_raise_ratio=0.5,
            ),
        )
        stable_side = make_analysis(
            role="side",
            calibration_ready=False,
            metrics=make_side_metrics(),
        )
        missing_front = make_analysis(
            role="front",
            calibration_ready=False,
            missing_required_points=("left_eye_outer",),
            metrics=None,
        )
        missing_side = make_analysis(
            role="side",
            calibration_ready=False,
            missing_required_points=("left_ear",),
            metrics=None,
        )

        session._update_monitoring(100.0, {"front": abnormal_front, "side": stable_side})
        session._update_monitoring(101.0, {"front": missing_front, "side": missing_side})
        session._update_monitoring(110.0, {"front": missing_front, "side": missing_side})
        session._update_monitoring(111.0, {"front": abnormal_front, "side": stable_side})

        self.assertIsNone(session._current_alert_message)
        self.assertEqual(session._notifications, [])


if __name__ == "__main__":
    unittest.main()
