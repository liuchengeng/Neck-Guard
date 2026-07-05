from __future__ import annotations

import unittest

from runtime.guidance import build_guidance_hint, guidance_priority


class GuidanceTests(unittest.TestCase):
    def test_build_guidance_hint_preserves_metric_template_and_severity(self) -> None:
        hint = build_guidance_hint("side.forward_head_ratio", "alert")

        self.assertIsNotNone(hint)
        assert hint is not None
        self.assertEqual(hint.id, "forward_head")
        self.assertEqual(hint.title, "Forward head posture")
        self.assertEqual(hint.severity, "alert")
        self.assertEqual(hint.source_view, "Side view")

    def test_unknown_metric_has_no_hint_and_lowest_priority(self) -> None:
        self.assertIsNone(build_guidance_hint("unknown.metric", "warning"))
        self.assertEqual(guidance_priority("unknown.metric"), 999)

    def test_known_guidance_priority_matches_template_priority(self) -> None:
        self.assertEqual(guidance_priority("front.shoulder_raise_ratio"), 2)


if __name__ == "__main__":
    unittest.main()
