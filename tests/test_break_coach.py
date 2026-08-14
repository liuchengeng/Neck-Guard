from __future__ import annotations

import threading
import unittest

from runtime.monitoring_session import MonitoringSession
from utils.settings_store import AppSettings


class FakeMetricsLogger:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, object]]] = []

    def write(self, event_type: str, payload: dict[str, object]) -> None:
        self.events.append((event_type, payload))


def make_session(settings: AppSettings | None = None) -> MonitoringSession:
    session = MonitoringSession.__new__(MonitoringSession)
    session.settings = settings or AppSettings()
    session._lock = threading.Lock()
    session._notifications = []
    session._metrics_logger = FakeMetricsLogger()
    session._paused = False
    session._mode = "monitoring"
    session._reset_break_runtime()
    return session


class BreakCoachTests(unittest.TestCase):
    def test_break_reminder_triggers_after_interval(self) -> None:
        session = make_session()

        session._update_break_timer(100.0)
        session._update_break_timer(1900.0)

        self.assertEqual(session._break_state, "due")
        notifications = session.drain_notifications()
        self.assertEqual(notifications[0].title, "NeckGuard Break")
        self.assertIn("60-second", notifications[0].message)
        self.assertEqual(session._metrics_logger.events[0][0], "break_reminder_shown")

    def test_break_reminder_uses_configured_duration(self) -> None:
        session = make_session(AppSettings(break_duration_seconds=90))

        session._update_break_timer(100.0)
        session._update_break_timer(1900.0)

        self.assertIn("90-second", session.drain_notifications()[0].message)

    def test_pause_does_not_accumulate_break_time(self) -> None:
        session = make_session()

        session._update_break_timer(100.0)
        session._paused = True
        session._mode = "paused"
        session._update_break_timer(1900.0)
        session._paused = False
        session._mode = "monitoring"
        session._update_break_timer(1901.0)

        self.assertEqual(session._break_state, "idle")
        self.assertEqual(session.drain_notifications(), [])

    def test_snooze_reminds_again_after_snooze_window(self) -> None:
        session = make_session()
        session._update_break_timer(100.0)
        session._update_break_timer(1900.0)
        session.drain_notifications()

        session.snooze_break(now=1900.0)
        session.drain_notifications()
        session._update_break_timer(2499.0)
        self.assertEqual(session._break_state, "snoozed")
        self.assertEqual(session.drain_notifications(), [])

        session._update_break_timer(2500.0)
        self.assertEqual(session._break_state, "due")
        self.assertEqual(session.drain_notifications()[0].title, "NeckGuard Break")
        event_types = [event_type for event_type, _ in session._metrics_logger.events]
        self.assertIn("break_snoozed", event_types)
        self.assertEqual(event_types.count("break_reminder_shown"), 2)

    def test_calibration_suppresses_break_popup_until_monitoring_resumes(self) -> None:
        session = make_session()

        session._update_break_timer(100.0)
        session._mode = "calibrating"
        session._update_break_timer(1900.0)
        self.assertEqual(session._break_state, "idle")
        self.assertEqual(session.drain_notifications(), [])

        session._mode = "monitoring"
        session._update_break_timer(1901.0)
        self.assertEqual(session._break_state, "due")
        self.assertEqual(session.drain_notifications()[0].title, "NeckGuard Break")

    def test_started_break_completes_and_logs_without_frame_payloads(self) -> None:
        session = make_session(AppSettings(break_duration_seconds=60))

        session.start_break_now(now=100.0)
        session.drain_notifications()
        session._update_break_timer(159.0)
        self.assertEqual(session._break_state, "active")

        session._update_break_timer(160.0)
        self.assertEqual(session._break_state, "idle")
        event_types = [event_type for event_type, _ in session._metrics_logger.events]
        self.assertEqual(event_types, ["break_started", "break_completed"])
        for _, payload in session._metrics_logger.events:
            self.assertNotIn("frame", payload)
            self.assertNotIn("image", payload)
            self.assertNotIn("video", payload)

    def test_popup_auto_start_can_suppress_duplicate_notification(self) -> None:
        session = make_session(AppSettings(break_duration_seconds=60))

        session.start_break_now(now=100.0, notify=False)

        self.assertEqual(session.drain_notifications(), [])
        self.assertEqual(session._break_state, "active")
        self.assertEqual(session._metrics_logger.events[0][0], "break_started")


if __name__ == "__main__":
    unittest.main()
