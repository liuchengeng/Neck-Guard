from __future__ import annotations

import unittest

import numpy as np

from vision.posture_monitor import (
    FrameAnalysis,
    LandmarkPoint,
    PostureAnalyzer,
    SideMetrics,
    ViewLandmarks,
)


class PostureAnalyzerSideTests(unittest.TestCase):
    def test_right_side_required_points_use_right_landmarks(self) -> None:
        analyzer = PostureAnalyzer.__new__(PostureAnalyzer)
        analyzer.role = "side"
        analyzer.visible_side = "right"

        self.assertEqual(
            analyzer._required_points("right"),
            ("right_eye_outer", "chin_center", "right_ear", "right_shoulder"),
        )

    def test_right_side_optional_points_use_right_hip(self) -> None:
        analyzer = PostureAnalyzer.__new__(PostureAnalyzer)
        analyzer.role = "side"
        analyzer.visible_side = "right"

        self.assertEqual(analyzer._optional_points("right"), ("nose_tip", "right_hip"))

    def test_auto_side_prefers_plausible_neck_vector(self) -> None:
        analyzer = PostureAnalyzer.__new__(PostureAnalyzer)
        analyzer.role = "side"
        analyzer.visible_side = "auto"
        points = {
            "chin_center": LandmarkPoint(300.0, 200.0),
            "left_eye_outer": LandmarkPoint(280.0, 140.0),
            "left_ear": LandmarkPoint(250.0, 135.0),
            "left_shoulder": LandmarkPoint(255.0, 310.0),
            "right_eye_outer": LandmarkPoint(300.0, 140.0),
            "right_ear": LandmarkPoint(245.0, 140.0),
            "right_shoulder": LandmarkPoint(120.0, 300.0),
        }

        self.assertEqual(analyzer._active_visible_side(points), "right")

    def test_side_draw_filters_inactive_side_points_and_long_reference_lines(self) -> None:
        analyzer = PostureAnalyzer.__new__(PostureAnalyzer)
        analyzer.role = "side"
        points = {
            "left_eye_outer": LandmarkPoint(50.0, 20.0),
            "nose_tip": LandmarkPoint(60.0, 35.0),
            "chin_center": LandmarkPoint(55.0, 45.0),
            "left_ear": LandmarkPoint(40.0, 20.0),
            "left_shoulder": LandmarkPoint(10.0, 80.0),
            "left_hip": LandmarkPoint(15.0, 95.0),
            "right_eye_outer": LandmarkPoint(90.0, 10.0),
            "right_ear": LandmarkPoint(95.0, 15.0),
            "right_shoulder": LandmarkPoint(95.0, 95.0),
        }
        analysis = FrameAnalysis(
            role="side",
            visible_side="left",
            landmarks=ViewLandmarks(role="side", points=points, missing_points=()),
            required_points_present=(
                "left_eye_outer",
                "chin_center",
                "left_ear",
                "left_shoulder",
            ),
            optional_points_present=("nose_tip", "left_hip"),
            missing_required_points=(),
            missing_optional_points=(),
            readiness_reason="Ready for calibration",
            calibration_ready=True,
            metrics=SideMetrics(
                craniovertebral_angle_deg=45.0,
                head_pitch_deg=0.0,
                trunk_forward_deg=None,
                forward_head_ratio=0.5,
                chin_forward_ratio=1.0,
                neck_compaction_ratio=1.0,
            ),
            message="",
        )
        frame = np.zeros((110, 110, 3), dtype=np.uint8)

        output = analyzer.draw(frame, analysis)

        self.assertTrue(output[80, 10].any())
        self.assertFalse(output[95, 95].any())
        self.assertFalse(output[50, 10].any())
        self.assertFalse(output[20, 25].any())


if __name__ == "__main__":
    unittest.main()
