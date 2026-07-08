from __future__ import annotations

import unittest

from runtime.monitoring_session import classify_deviation_levels, effective_threshold


class MonitoringSensitivityTests(unittest.TestCase):
    def test_normal_sensitivity_uses_more_forgiving_threshold(self) -> None:
        self.assertEqual(effective_threshold("front.head_tilt_deg", "normal"), 6.0)

    def test_high_sensitivity_lowers_threshold(self) -> None:
        deviations = {"front.head_tilt_deg": 4.6}
        abnormalities, warnings = classify_deviation_levels(deviations, "high")

        self.assertIn("front.head_tilt_deg", abnormalities)
        self.assertIn("front.head_tilt_deg", warnings)

    def test_low_sensitivity_raises_threshold(self) -> None:
        deviations = {"front.head_tilt_deg": 6.0}
        abnormalities, warnings = classify_deviation_levels(deviations, "low")

        self.assertNotIn("front.head_tilt_deg", abnormalities)
        self.assertIn("front.head_tilt_deg", warnings)

    def test_normal_sensitivity_ignores_small_deviation(self) -> None:
        deviations = {"front.head_tilt_deg": 4.0}
        abnormalities, warnings = classify_deviation_levels(deviations, "normal")

        self.assertNotIn("front.head_tilt_deg", abnormalities)
        self.assertNotIn("front.head_tilt_deg", warnings)


if __name__ == "__main__":
    unittest.main()
