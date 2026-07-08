from __future__ import annotations

import unittest

from runtime.monitoring_session import classify_deviation_levels, effective_threshold


class MonitoringSensitivityTests(unittest.TestCase):
    def test_normal_sensitivity_keeps_existing_threshold(self) -> None:
        self.assertEqual(effective_threshold("front.head_tilt_deg", "normal"), 5.0)

    def test_high_sensitivity_lowers_threshold(self) -> None:
        deviations = {"front.head_tilt_deg": 4.0}
        abnormalities, warnings = classify_deviation_levels(deviations, "high")

        self.assertIn("front.head_tilt_deg", abnormalities)
        self.assertIn("front.head_tilt_deg", warnings)

    def test_low_sensitivity_raises_threshold(self) -> None:
        deviations = {"front.head_tilt_deg": 5.5}
        abnormalities, warnings = classify_deviation_levels(deviations, "low")

        self.assertNotIn("front.head_tilt_deg", abnormalities)
        self.assertIn("front.head_tilt_deg", warnings)


if __name__ == "__main__":
    unittest.main()
