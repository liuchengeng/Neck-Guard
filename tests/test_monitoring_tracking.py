from __future__ import annotations

import unittest

from runtime.monitoring_session import MonitoringSession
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
    session._notifications = []
    session._current_alert_message = None
    session._current_alert_until = 0.0
    session._primary_guidance = None
    session._secondary_guidance = None
    session._guidance_level = "normal"
    return session


class MonitoringTrackingTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
