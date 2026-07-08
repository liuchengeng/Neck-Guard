from __future__ import annotations

import unittest

from runtime.monitoring_session import BREAK_STEPS, SessionSnapshot
from runtime.preview_renderer import PreviewRenderer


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
        "break_steps": BREAK_STEPS,
    }
    values.update(overrides)
    return SessionSnapshot(**values)


class PreviewBreakTests(unittest.TestCase):
    def test_due_break_uses_break_card_fill(self) -> None:
        renderer = PreviewRenderer()
        snapshot = make_snapshot(break_state="due", next_break_due_seconds=0.0)

        self.assertEqual(renderer._guidance_fill(snapshot), "#1E4F91")

    def test_idle_guidance_mentions_next_break(self) -> None:
        renderer = PreviewRenderer()
        snapshot = make_snapshot(next_break_due_seconds=600.0)

        _, _, footer = renderer._idle_guidance(snapshot)

        self.assertEqual(footer, "Next micro break in about 10 min.")


if __name__ == "__main__":
    unittest.main()
