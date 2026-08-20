from __future__ import annotations

import unittest

from runtime.monitoring_session import BREAK_STEPS, SessionSnapshot
from runtime.status_overlay import (
    BADGE_MARGIN_X,
    BADGE_SIZE,
    DEFAULT_DPI,
    HIT_TEST_ALPHA,
    OverlayStatus,
    STATUS_COLORS,
    TOPMOST_REFRESH_SECONDS,
    badge_metrics_for_dpi,
    render_status_badge,
    status_from_snapshot,
)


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


class StatusOverlayTests(unittest.TestCase):
    def test_status_badge_uses_clear_desktop_icon_dimensions(self) -> None:
        self.assertGreaterEqual(BADGE_SIZE, 80)
        self.assertLessEqual(BADGE_SIZE, 96)
        self.assertGreaterEqual(BADGE_MARGIN_X, 16)

    def test_status_badge_scales_window_and_hit_area_with_dpi(self) -> None:
        self.assertEqual(badge_metrics_for_dpi(DEFAULT_DPI), (96, 28, 160))
        self.assertEqual(badge_metrics_for_dpi(120), (120, 35, 200))
        self.assertEqual(badge_metrics_for_dpi(144), (144, 42, 240))
        self.assertEqual(badge_metrics_for_dpi(168), (168, 49, 280))

        badge = render_status_badge(
            OverlayStatus("stable", STATUS_COLORS["stable"], "OK", "stable"),
            size=144,
        )
        self.assertEqual(badge.size, (144, 144))

    def test_status_badge_refreshes_topmost_layer(self) -> None:
        self.assertGreater(TOPMOST_REFRESH_SECONDS, 0.0)
        self.assertLessEqual(TOPMOST_REFRESH_SECONDS, 1.0)

    def test_status_badge_renders_alpha_icon_without_black_background(self) -> None:
        badge = render_status_badge(OverlayStatus("stable", STATUS_COLORS["stable"], "OK", "stable"))

        self.assertEqual(badge.mode, "RGBA")
        self.assertEqual(badge.size, (BADGE_SIZE, BADGE_SIZE))
        self.assertEqual(badge.getpixel((0, 0))[3], HIT_TEST_ALPHA)
        self.assertEqual(badge.getpixel((0, 0))[:3], (255, 255, 255))
        self.assertNotEqual(badge.getpixel((BADGE_SIZE // 2, BADGE_SIZE // 2))[:3], (0, 0, 0))
        self.assertTrue(all(channel < 80 for channel in badge.getpixel((16, 30))[:3]))

    def test_status_badge_keeps_full_tile_available_for_dragging(self) -> None:
        badge = render_status_badge(OverlayStatus("stable", STATUS_COLORS["stable"], "OK", "stable"))

        for point in [(0, 0), (BADGE_SIZE - 1, 0), (0, BADGE_SIZE - 1), (BADGE_SIZE - 1, BADGE_SIZE - 1)]:
            self.assertEqual(badge.getpixel(point)[3], HIT_TEST_ALPHA)

    def test_stable_monitoring_is_green(self) -> None:
        status = status_from_snapshot(make_snapshot())

        self.assertEqual(status.color, STATUS_COLORS["stable"])
        self.assertEqual(status.label, "OK")

    def test_warning_guidance_is_yellow(self) -> None:
        status = status_from_snapshot(make_snapshot(guidance_level="warning"))

        self.assertEqual(status.color, STATUS_COLORS["warning"])
        self.assertEqual(status.label, "CHECK")

    def test_alert_guidance_is_red(self) -> None:
        status = status_from_snapshot(make_snapshot(guidance_level="alert"))

        self.assertEqual(status.color, STATUS_COLORS["alert"])
        self.assertEqual(status.label, "ALERT")

    def test_calibration_is_blue(self) -> None:
        status = status_from_snapshot(make_snapshot(mode="calibrating", tray_state="blue"))

        self.assertEqual(status.color, STATUS_COLORS["active"])
        self.assertEqual(status.label, "CAL")

    def test_awaiting_calibration_is_blue_when_cameras_are_online(self) -> None:
        status = status_from_snapshot(
            make_snapshot(mode="awaiting_calibration", tray_state="blue")
        )

        self.assertEqual(status.color, STATUS_COLORS["active"])
        self.assertEqual(status.label, "CAL")

    def test_break_due_is_blue(self) -> None:
        status = status_from_snapshot(make_snapshot(break_state="due"))

        self.assertEqual(status.color, STATUS_COLORS["active"])
        self.assertEqual(status.label, "BREAK")

    def test_paused_is_gray(self) -> None:
        status = status_from_snapshot(make_snapshot(mode="paused", paused=True, tray_state="gray"))

        self.assertEqual(status.color, STATUS_COLORS["idle"])
        self.assertEqual(status.label, "PAUSE")

    def test_offline_camera_is_amber(self) -> None:
        status = status_from_snapshot(
            make_snapshot(
                mode="waiting_cameras",
                tray_state="yellow",
                all_streams_online=False,
                front_online=False,
            )
        )

        self.assertEqual(status.color, STATUS_COLORS["warning"])
        self.assertEqual(status.label, "WAIT")


if __name__ == "__main__":
    unittest.main()
