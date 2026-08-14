from __future__ import annotations

import unittest
from unittest.mock import Mock

from PIL import Image, ImageDraw

from runtime.monitoring_session import BREAK_STEPS, SessionSnapshot
from runtime.preview_renderer import (
    HEADER_TEXT_MAX_X,
    HEADER_TEXT_X,
    PreviewStreamState,
    PreviewRenderer,
)
from runtime.ui_theme import ACTIVE, STABLE, WARNING
from vision.posture_monitor import CalibrationQuality, FrameAnalysis, FrontMetrics, ViewLandmarks


def make_snapshot(**overrides: object) -> SessionSnapshot:
    values = {
        "mode": "monitoring",
        "status_message": "Current posture is stable.",
        "tray_state": "green",
        "paused": False,
        "all_streams_online": True,
        "front_online": True,
        "side_online": True,
        "front_backend": "dshow",
        "side_backend": "dshow",
        "front_analysis": None,
        "side_analysis": None,
        "current_alert_message": None,
        "primary_guidance": None,
        "secondary_guidance": None,
        "guidance_level": "normal",
        "break_state": "idle",
        "break_seconds_remaining": None,
        "next_break_due_seconds": 1800.0,
        "break_duration_seconds": 60,
        "break_steps": BREAK_STEPS,
    }
    values.update(overrides)
    return SessionSnapshot(**values)


class PreviewBreakTests(unittest.TestCase):
    def test_due_break_uses_active_accent(self) -> None:
        renderer = PreviewRenderer()
        snapshot = make_snapshot(break_state="due", next_break_due_seconds=0.0)

        self.assertEqual(renderer._guidance_accent(snapshot), ACTIVE)

    def test_due_break_title_uses_configured_duration(self) -> None:
        renderer = PreviewRenderer()
        snapshot = make_snapshot(break_state="due", break_duration_seconds=90)

        self.assertEqual(renderer._break_title(snapshot), "Time for a 90-second neck reset")

    def test_idle_guidance_mentions_next_break(self) -> None:
        renderer = PreviewRenderer()
        snapshot = make_snapshot(next_break_due_seconds=600.0)

        _, _, footer = renderer._idle_guidance(snapshot)

        self.assertEqual(footer, "Next micro break in about 10 min.")

    def test_long_header_status_is_clipped_before_calibration_button(self) -> None:
        renderer = PreviewRenderer()
        draw = ImageDraw.Draw(Image.new("RGB", (900, 160)))
        max_width = HEADER_TEXT_MAX_X - HEADER_TEXT_X - 18
        long_status = (
            "Preparing calibration | Front view: Missing required points: "
            "Left eye outer, Right eye outer, chin, side view missing required points"
        )

        fitted = renderer._fit_text(
            draw,
            long_status,
            renderer._fonts["body"],
            max_width,
        )

        self.assertTrue(fitted.endswith("..."))
        self.assertLessEqual(renderer._text_size(draw, fitted, renderer._fonts["body"])[0], max_width)

    def test_stream_status_distinguishes_camera_setup_from_missing_landmarks(self) -> None:
        renderer = PreviewRenderer()
        analysis = FrameAnalysis(
            role="front",
            visible_side=None,
            landmarks=ViewLandmarks(role="front", points={}, missing_points=()),
            required_points_present=(),
            optional_points_present=(),
            missing_required_points=(),
            missing_optional_points=(),
            readiness_reason="Use the built-in camera as Front View and face it directly.",
            calibration_ready=False,
            metrics=None,
            message="",
            calibration_quality=CalibrationQuality(
                passed=False,
                score=65.0,
                issues=("Front view looks too side-on",),
                guidance=("Use the built-in camera as Front View and face it directly.",),
            ),
        )

        status, fill = renderer._stream_status(
            PreviewStreamState(
                name="Front",
                role="front",
                online=True,
                backend_name="dshow",
                frame=None,
                analysis=analysis,
            )
        )

        self.assertEqual(status, "Adjust setup")
        self.assertEqual(fill, WARNING)

    def test_monitoring_displays_metrics_even_when_calibration_quality_is_not_ready(self) -> None:
        renderer = PreviewRenderer()
        analysis = FrameAnalysis(
            role="front",
            visible_side=None,
            landmarks=ViewLandmarks(role="front", points={}, missing_points=()),
            required_points_present=("left_shoulder", "right_shoulder"),
            optional_points_present=(),
            missing_required_points=(),
            missing_optional_points=(),
            readiness_reason="Recenter the camera before calibration.",
            calibration_ready=False,
            metrics=FrontMetrics(1.0, 2.0, 0.0, 0.01, 0.02),
            message="",
            calibration_quality=CalibrationQuality(
                passed=False,
                score=65.0,
                issues=("Front view looks too side-on",),
                guidance=("Recenter the camera before calibration.",),
            ),
        )
        stream = PreviewStreamState("Front", "front", True, "dshow", None, analysis)

        status, fill = renderer._stream_status(stream, calibration_gating=False)
        draw = Mock()
        renderer._draw_stream_summary(
            draw,
            stream,
            0,
            0,
            600,
            calibration_gating=False,
        )

        self.assertEqual(status, "Ready")
        self.assertEqual(fill, STABLE)
        self.assertIn("Head tilt", draw.text.call_args_list[0].args[1])


if __name__ == "__main__":
    unittest.main()
