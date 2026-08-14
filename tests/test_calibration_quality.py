from __future__ import annotations

import unittest

from vision.posture_monitor import LandmarkPoint, PostureAnalyzer


FRAME_SHAPE = (480, 640, 3)


def build_analyzer(role: str) -> PostureAnalyzer:
    analyzer = PostureAnalyzer.__new__(PostureAnalyzer)
    analyzer.role = role
    analyzer.visible_side = "auto"
    return analyzer


class CalibrationQualityTests(unittest.TestCase):
    def test_front_quality_accepts_centered_front_view(self) -> None:
        analyzer = build_analyzer("front")
        points = {
            "left_eye_outer": LandmarkPoint(260.0, 160.0),
            "right_eye_outer": LandmarkPoint(380.0, 160.0),
            "chin_center": LandmarkPoint(320.0, 230.0),
            "left_shoulder": LandmarkPoint(180.0, 330.0),
            "right_shoulder": LandmarkPoint(460.0, 330.0),
        }
        metrics = analyzer._compute_front_metrics(points)

        quality = analyzer._calibration_quality(
            frame_shape=FRAME_SHAPE,
            points=points,
            visible_side=None,
            required_points=analyzer._required_points(),
            missing_required_points=(),
            metrics=metrics,
        )

        self.assertTrue(quality.passed)
        self.assertEqual(quality.issues, ())

    def test_front_quality_rejects_side_on_front_view(self) -> None:
        analyzer = build_analyzer("front")
        points = {
            "left_eye_outer": LandmarkPoint(312.0, 160.0),
            "right_eye_outer": LandmarkPoint(328.0, 160.0),
            "chin_center": LandmarkPoint(320.0, 230.0),
            "left_shoulder": LandmarkPoint(180.0, 330.0),
            "right_shoulder": LandmarkPoint(460.0, 330.0),
        }
        metrics = analyzer._compute_front_metrics(points)

        quality = analyzer._calibration_quality(
            frame_shape=FRAME_SHAPE,
            points=points,
            visible_side=None,
            required_points=analyzer._required_points(),
            missing_required_points=(),
            metrics=metrics,
        )

        self.assertFalse(quality.passed)
        self.assertIn("Front view looks too side-on", quality.issues)
        self.assertIn("Use the built-in camera as Front View", quality.summary)

    def test_side_quality_accepts_true_side_view(self) -> None:
        analyzer = build_analyzer("side")
        points = {
            "left_eye_outer": LandmarkPoint(390.0, 170.0),
            "chin_center": LandmarkPoint(440.0, 240.0),
            "left_ear": LandmarkPoint(330.0, 175.0),
            "left_shoulder": LandmarkPoint(260.0, 350.0),
        }
        metrics = analyzer._compute_side_metrics(points, "left")

        quality = analyzer._calibration_quality(
            frame_shape=FRAME_SHAPE,
            points=points,
            visible_side="left",
            required_points=analyzer._required_points("left"),
            missing_required_points=(),
            metrics=metrics,
        )

        self.assertTrue(quality.passed)
        self.assertEqual(quality.issues, ())

    def test_side_quality_rejects_front_facing_side_view(self) -> None:
        analyzer = build_analyzer("side")
        points = {
            "left_eye_outer": LandmarkPoint(320.0, 170.0),
            "chin_center": LandmarkPoint(322.0, 240.0),
            "left_ear": LandmarkPoint(320.0, 175.0),
            "left_shoulder": LandmarkPoint(322.0, 350.0),
        }
        metrics = analyzer._compute_side_metrics(points, "left")

        quality = analyzer._calibration_quality(
            frame_shape=FRAME_SHAPE,
            points=points,
            visible_side="left",
            required_points=analyzer._required_points("left"),
            missing_required_points=(),
            metrics=metrics,
        )

        self.assertFalse(quality.passed)
        self.assertIn("Side view looks too front-facing", quality.issues)
        self.assertIn(
            "Move the side camera closer to 90 degrees from the front camera.",
            quality.guidance,
        )

    def test_side_quality_accepts_neutral_ear_over_shoulder_geometry(self) -> None:
        analyzer = build_analyzer("side")
        points = {
            "left_eye_outer": LandmarkPoint(390.0, 170.0),
            "chin_center": LandmarkPoint(440.0, 240.0),
            "left_ear": LandmarkPoint(260.0, 175.0),
            "left_shoulder": LandmarkPoint(260.0, 350.0),
        }
        metrics = analyzer._compute_side_metrics(points, "left")

        quality = analyzer._calibration_quality(
            frame_shape=FRAME_SHAPE,
            points=points,
            visible_side="left",
            required_points=analyzer._required_points("left"),
            missing_required_points=(),
            metrics=metrics,
        )

        self.assertTrue(quality.passed)
        self.assertEqual(quality.issues, ())

    def test_quality_rejects_required_points_near_frame_edge(self) -> None:
        analyzer = build_analyzer("front")
        points = {
            "left_eye_outer": LandmarkPoint(4.0, 160.0),
            "right_eye_outer": LandmarkPoint(380.0, 160.0),
            "chin_center": LandmarkPoint(320.0, 230.0),
            "left_shoulder": LandmarkPoint(180.0, 330.0),
            "right_shoulder": LandmarkPoint(460.0, 330.0),
        }
        metrics = analyzer._compute_front_metrics(points)

        quality = analyzer._calibration_quality(
            frame_shape=FRAME_SHAPE,
            points=points,
            visible_side=None,
            required_points=analyzer._required_points(),
            missing_required_points=(),
            metrics=metrics,
        )

        self.assertFalse(quality.passed)
        self.assertIn("Required landmarks are too close to the frame edge", quality.issues)


if __name__ == "__main__":
    unittest.main()
