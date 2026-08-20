from __future__ import annotations

import unittest

from runtime.break_window import (
    BREAK_WINDOW_MIN_HEIGHT,
    BREAK_WINDOW_MIN_WIDTH,
    FALLBACK_BREAK_STEPS,
    BreakCoachWindow,
    active_break_step_index,
    break_payload_from_snapshot,
    break_step_view_models,
)
from runtime.monitoring_session import BREAK_STEPS, SessionSnapshot
from utils.settings_store import AppSettings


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
        "break_state": "active",
        "break_seconds_remaining": 60.0,
        "next_break_due_seconds": None,
        "break_duration_seconds": 60,
        "break_steps": BREAK_STEPS,
        "calibration_duration_seconds": 5.0,
        "calibration_seconds_remaining": None,
    }
    values.update(overrides)
    return SessionSnapshot(**values)


class BreakWindowTests(unittest.TestCase):
    def test_break_window_is_large_enough_for_timer_and_three_steps(self) -> None:
        self.assertGreaterEqual(BREAK_WINDOW_MIN_WIDTH, 560)
        self.assertGreaterEqual(BREAK_WINDOW_MIN_HEIGHT, 540)

    def test_payload_uses_snapshot_and_settings(self) -> None:
        payload = break_payload_from_snapshot(
            make_snapshot(
                break_state="due",
                break_seconds_remaining=None,
                break_duration_seconds=90,
            ),
            AppSettings(break_duration_seconds=60, break_snooze_minutes=15),
        )

        self.assertEqual(payload.state, "due")
        self.assertEqual(payload.duration_seconds, 90)
        self.assertEqual(payload.snooze_minutes, 15)
        self.assertEqual(payload.steps, BREAK_STEPS)

    def test_payload_falls_back_to_three_visible_steps(self) -> None:
        payload = break_payload_from_snapshot(
            make_snapshot(break_steps=()),
            AppSettings(),
        )

        self.assertEqual(payload.steps, FALLBACK_BREAK_STEPS)

    def test_active_step_index_tracks_elapsed_time(self) -> None:
        settings = AppSettings(break_duration_seconds=60)

        first = break_payload_from_snapshot(make_snapshot(break_seconds_remaining=60.0), settings)
        second = break_payload_from_snapshot(make_snapshot(break_seconds_remaining=39.0), settings)
        third = break_payload_from_snapshot(make_snapshot(break_seconds_remaining=18.0), settings)

        self.assertEqual(active_break_step_index(first), 0)
        self.assertEqual(active_break_step_index(second), 1)
        self.assertEqual(active_break_step_index(third), 2)

    def test_step_view_models_mark_current_action(self) -> None:
        payload = break_payload_from_snapshot(
            make_snapshot(break_seconds_remaining=39.0),
            AppSettings(break_duration_seconds=60),
        )

        rows = break_step_view_models(payload)

        self.assertEqual([row.index for row in rows], [1, 2, 3])
        self.assertEqual([row.text for row in rows], list(BREAK_STEPS))
        self.assertEqual([row.active for row in rows], [False, True, False])

    def test_dismissed_window_stays_closed_until_break_state_resets(self) -> None:
        window = BreakCoachWindow(on_start_break=lambda: None, on_snooze_break=lambda: None)
        window._mark_dismissed()

        window.show_or_update(make_snapshot(), AppSettings())

        self.assertFalse(window._is_open)
        self.assertTrue(window._suppressed)
        window.close()
        self.assertFalse(window._suppressed)


if __name__ == "__main__":
    unittest.main()
