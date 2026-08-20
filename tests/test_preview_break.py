from __future__ import annotations

import unittest
from unittest.mock import Mock

from PIL import Image, ImageDraw

from runtime.monitoring_session import BREAK_STEPS, SessionSnapshot
from runtime.preview_renderer import (
    CALIBRATION_BUTTON_BOUNDS,
    CANVAS_HEIGHT,
    CANVAS_WIDTH,
    GUIDANCE_HEIGHT,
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
        "front_camera_index": 1,
        "side_camera_index": 0,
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
        "calibration_duration_seconds": 5.0,
        "calibration_seconds_remaining": None,
    }
    values.update(overrides)
    return SessionSnapshot(**values)


class PreviewBreakTests(unittest.TestCase):
    def test_calibration_button_is_in_the_bottom_action_bar(self) -> None:
        _, y1, _, y2 = CALIBRATION_BUTTON_BOUNDS

        self.assertGreaterEqual(y1, CANVAS_HEIGHT - 30 - GUIDANCE_HEIGHT)
        self.assertLessEqual(y2, CANVAS_HEIGHT - 30)

    def test_simple_ui_uses_the_approved_canvas_and_button_grid(self) -> None:
        self.assertEqual((CANVAS_WIDTH, CANVAS_HEIGHT), (1440, 900))
        self.assertEqual(CALIBRATION_BUTTON_BOUNDS, (1198, 788, 1388, 834))

    def test_calibration_progress_uses_real_remaining_time(self) -> None:
        renderer = PreviewRenderer()
        snapshot = make_snapshot(
            mode="calibrating",
            calibration_duration_seconds=5.0,
            calibration_seconds_remaining=2.5,
        )
        image = Image.new("RGB", (100, 10))
        draw = ImageDraw.Draw(image)

        renderer._draw_calibration_progress(draw, snapshot, x1=0, y2=9, x2=100)

        self.assertEqual(image.getpixel((50, 8)), (98, 184, 255))
        self.assertEqual(image.getpixel((75, 8)), (0, 0, 0))

    def test_preview_scales_canvas_and_calibration_hit_target_together(self) -> None:
        renderer = PreviewRenderer(display_scale=1.5)
        snapshot = make_snapshot(
            mode="waiting_cameras",
            all_streams_online=False,
            front_online=False,
            side_online=True,
        )
        streams = [
            PreviewStreamState("Front", "front", False, "dshow", None, None),
            PreviewStreamState("Side", "side", True, "dshow", None, None),
        ]

        frame = renderer.render(snapshot=snapshot, streams=streams)

        self.assertEqual(frame.shape[:2], (round(CANVAS_HEIGHT * 1.5), round(CANVAS_WIDTH * 1.5)))
        self.assertEqual(
            renderer.calibration_button_bounds,
            tuple(round(value * 1.5) for value in CALIBRATION_BUTTON_BOUNDS),
        )

    def test_waiting_for_camera_uses_warning_accent_and_specific_guidance(self) -> None:
        renderer = PreviewRenderer()
        snapshot = make_snapshot(
            mode="waiting_cameras",
            all_streams_online=False,
            front_online=False,
            side_online=True,
        )

        title, _, footer = renderer._idle_guidance(snapshot)

        self.assertEqual(renderer._guidance_accent(snapshot), WARNING)
        self.assertEqual(title, "Front camera is offline")
        self.assertIn("different camera indices", footer)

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

    def test_long_header_status_is_clipped_before_camera_health(self) -> None:
        renderer = PreviewRenderer()
        draw = ImageDraw.Draw(Image.new("RGB", (900, 160)))
        max_width = HEADER_TEXT_MAX_X - HEADER_TEXT_X - 18
        long_status = 2 * (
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
        self.assertEqual(draw.text.call_args_list[0].args[1], "HEAD TILT")


if __name__ == "__main__":
    unittest.main()
