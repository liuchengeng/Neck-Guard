from __future__ import annotations

import logging
import math
import shutil
import time
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Literal, Optional
from urllib.error import URLError
from urllib.request import urlretrieve

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python import vision as mp_vision

from utils.app_paths import find_bundled_model, get_models_dir

CameraRole = Literal["front", "side"]
VisibleSide = Literal["left", "right"]
ConfiguredVisibleSide = Literal["auto", "left", "right"]

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class LandmarkPoint:
    x: float
    y: float


@dataclass(frozen=True)
class ViewLandmarks:
    role: CameraRole
    points: dict[str, LandmarkPoint]
    missing_points: tuple[str, ...]

    @property
    def is_complete(self) -> bool:
        return not self.missing_points


@dataclass(frozen=True)
class FrontMetrics:
    head_tilt_deg: Optional[float]
    shoulder_slope_deg: Optional[float]
    trunk_lateral_deg: Optional[float]
    head_lateral_shift_ratio: Optional[float]
    shoulder_raise_ratio: Optional[float]

    def as_dict(self) -> dict[str, float]:
        values = {
            "head_tilt_deg": self.head_tilt_deg,
            "shoulder_slope_deg": self.shoulder_slope_deg,
            "trunk_lateral_deg": self.trunk_lateral_deg,
            "head_lateral_shift_ratio": self.head_lateral_shift_ratio,
            "shoulder_raise_ratio": self.shoulder_raise_ratio,
        }
        return {name: value for name, value in values.items() if value is not None}


@dataclass(frozen=True)
class SideMetrics:
    craniovertebral_angle_deg: Optional[float]
    head_pitch_deg: Optional[float]
    trunk_forward_deg: Optional[float]
    forward_head_ratio: Optional[float]
    chin_forward_ratio: Optional[float]
    neck_compaction_ratio: Optional[float]

    def as_dict(self) -> dict[str, float]:
        values = {
            "craniovertebral_angle_deg": self.craniovertebral_angle_deg,
            "head_pitch_deg": self.head_pitch_deg,
            "trunk_forward_deg": self.trunk_forward_deg,
            "forward_head_ratio": self.forward_head_ratio,
            "chin_forward_ratio": self.chin_forward_ratio,
            "neck_compaction_ratio": self.neck_compaction_ratio,
        }
        return {name: value for name, value in values.items() if value is not None}


@dataclass(frozen=True)
class PostureBaseline:
    front: FrontMetrics
    side: SideMetrics


@dataclass(frozen=True)
class CalibrationQuality:
    passed: bool
    score: float
    issues: tuple[str, ...] = ()
    guidance: tuple[str, ...] = ()

    @property
    def summary(self) -> str:
        if self.passed:
            return "Ready for calibration"
        if self.guidance:
            return self.guidance[0]
        if self.issues:
            return self.issues[0]
        return "Camera setup needs adjustment"


@dataclass(frozen=True)
class AlertState:
    metric_key: str
    message: str
    triggered_at: float
    cooldown_until: float


@dataclass(frozen=True)
class FrameAnalysis:
    role: CameraRole
    visible_side: Optional[VisibleSide]
    landmarks: ViewLandmarks
    required_points_present: tuple[str, ...]
    optional_points_present: tuple[str, ...]
    missing_required_points: tuple[str, ...]
    missing_optional_points: tuple[str, ...]
    readiness_reason: str
    calibration_ready: bool
    metrics: FrontMetrics | SideMetrics | None
    message: str
    calibration_quality: CalibrationQuality = field(
        default_factory=lambda: CalibrationQuality(True, 100.0)
    )


class PostureAnalyzer:
    POSE_MODEL_URL = (
        "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
        "pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"
    )
    FACE_MODEL_URL = (
        "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
        "face_landmarker/float16/latest/face_landmarker.task"
    )
    _POSE_LANDMARKS = {
        "left_ear": 7,
        "right_ear": 8,
        "left_shoulder": 11,
        "right_shoulder": 12,
        "left_hip": 23,
        "right_hip": 24,
    }
    _FACE_LANDMARKS = {
        "nose_tip": 4,
        "chin_center": 152,
        "left_eye_outer": 263,
        "right_eye_outer": 33,
    }
    _FRONT_REQUIRED_POINTS = (
        "left_eye_outer",
        "right_eye_outer",
        "chin_center",
        "left_shoulder",
        "right_shoulder",
    )
    _FRONT_OPTIONAL_POINTS = (
        "nose_tip",
        "left_hip",
        "right_hip",
    )
    _DRAW_LABELS = {
        "left_eye_outer": "Left eye outer",
        "right_eye_outer": "Right eye outer",
        "nose_tip": "Nose tip",
        "chin_center": "Chin",
        "left_ear": "Left ear",
        "right_ear": "Right ear",
        "left_shoulder": "Left shoulder",
        "right_shoulder": "Right shoulder",
        "left_hip": "Left hip",
        "right_hip": "Right hip",
    }

    def __init__(
        self,
        role: CameraRole,
        visible_side: Optional[ConfiguredVisibleSide] = None,
        min_detection_confidence: float = 0.6,
        min_tracking_confidence: float = 0.6,
        point_smoothing: float = 0.4,
    ) -> None:
        if role == "side" and visible_side not in {"auto", "left", "right"}:
            raise ValueError("Side view requires a visible_side of 'auto', 'left', or 'right'.")

        self.role = role
        self.visible_side: ConfiguredVisibleSide | None = visible_side if visible_side else "auto"
        self._point_smoothing = point_smoothing
        self._smoothed_points: dict[str, LandmarkPoint] = {}
        self._last_timestamp_ms = 0

        self._pose = mp_vision.PoseLandmarker.create_from_options(
            mp_vision.PoseLandmarkerOptions(
                base_options=BaseOptions(
                    model_asset_buffer=self._ensure_model(
                        "pose_landmarker_lite.task",
                        self.POSE_MODEL_URL,
                    ).read_bytes()
                ),
                running_mode=mp_vision.RunningMode.VIDEO,
                num_poses=1,
                min_pose_detection_confidence=min_detection_confidence,
                min_pose_presence_confidence=min_detection_confidence,
                min_tracking_confidence=min_tracking_confidence,
                output_segmentation_masks=False,
            )
        )
        self._face = mp_vision.FaceLandmarker.create_from_options(
            mp_vision.FaceLandmarkerOptions(
                base_options=BaseOptions(
                    model_asset_buffer=self._ensure_model(
                        "face_landmarker.task",
                        self.FACE_MODEL_URL,
                    ).read_bytes()
                ),
                running_mode=mp_vision.RunningMode.VIDEO,
                num_faces=1,
                min_face_detection_confidence=min_detection_confidence,
                min_face_presence_confidence=min_detection_confidence,
                min_tracking_confidence=min_tracking_confidence,
                output_face_blendshapes=False,
                output_facial_transformation_matrixes=False,
            )
        )

    def close(self) -> None:
        self._pose.close()
        self._face.close()

    def process(self, frame: np.ndarray) -> FrameAnalysis:
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        timestamp_ms = self._next_timestamp_ms()

        pose_result = self._pose.detect_for_video(mp_image, timestamp_ms)
        face_result = self._face.detect_for_video(mp_image, timestamp_ms)

        points = self._extract_points(frame.shape, pose_result, face_result)
        smoothed_points = self._smooth_points(points)
        active_side = self._active_visible_side(smoothed_points)
        required_points = self._required_points(active_side)
        optional_points = self._optional_points(active_side)
        required_points_present = tuple(
            name for name in required_points if name in smoothed_points
        )
        optional_points_present = tuple(
            name for name in optional_points if name in smoothed_points
        )
        missing_required_points = tuple(
            name for name in required_points if name not in smoothed_points
        )
        missing_optional_points = tuple(
            name for name in optional_points if name not in smoothed_points
        )
        landmarks_ready = not missing_required_points
        readiness_reason = self._readiness_reason(
            missing_required_points,
            missing_optional_points,
            landmarks_ready,
        )

        landmarks = ViewLandmarks(
            role=self.role,
            points=smoothed_points,
            missing_points=missing_required_points,
        )
        metrics = self._compute_metrics(landmarks, active_side) if landmarks_ready else None
        calibration_quality = self._calibration_quality(
            frame_shape=frame.shape,
            points=smoothed_points,
            visible_side=active_side,
            required_points=required_points,
            missing_required_points=missing_required_points,
            metrics=metrics,
        )
        calibration_ready = landmarks_ready and metrics is not None and calibration_quality.passed
        if landmarks_ready and metrics is None:
            readiness_reason = "Geometry unavailable"
            message = "Metrics unavailable"
        elif landmarks_ready and not calibration_quality.passed:
            readiness_reason = calibration_quality.summary
            message = readiness_reason
        elif calibration_ready:
            message = ""
        else:
            message = readiness_reason

        return FrameAnalysis(
            role=self.role,
            visible_side=active_side,
            landmarks=landmarks,
            required_points_present=required_points_present,
            optional_points_present=optional_points_present,
            missing_required_points=missing_required_points,
            missing_optional_points=missing_optional_points,
            readiness_reason=readiness_reason,
            calibration_ready=calibration_ready,
            metrics=metrics,
            message=message,
            calibration_quality=calibration_quality,
        )

    def draw(self, frame: np.ndarray, analysis: FrameAnalysis) -> np.ndarray:
        output = frame.copy()
        points = analysis.landmarks.points
        line_color = (80, 220, 120)
        point_color = (40, 180, 255)
        helper_color = (0, 90, 255)

        if self.role == "front":
            for start_name, end_name in self._draw_connections(analysis.visible_side):
                start_point = points.get(start_name)
                end_point = points.get(end_name)
                if start_point is not None and end_point is not None:
                    cv2.line(
                        output,
                        self._to_pixel_tuple(start_point),
                        self._to_pixel_tuple(end_point),
                        line_color,
                        2,
                    )
            self._draw_front_helpers(output, points, helper_color)
        else:
            self._draw_side_helpers(
                output,
                points,
                analysis.visible_side,
                line_color,
            )

        for name in self._draw_point_names(analysis):
            point = points.get(name)
            if point is None:
                continue
            cv2.circle(output, self._to_pixel_tuple(point), 5, point_color, -1)

        return output

    def _ensure_model(self, filename: str, model_url: str) -> Path:
        model_path = get_models_dir() / filename

        if model_path.exists():
            return model_path

        bundled_model = find_bundled_model(filename)
        if bundled_model is not None:
            shutil.copy2(bundled_model, model_path)
            LOGGER.info("Copied bundled model %s to %s", filename, model_path)
            return model_path

        try:
            LOGGER.info("Downloading %s to %s", filename, model_path)
            urlretrieve(model_url, model_path)
        except URLError as exc:
            raise RuntimeError(
                f"Failed to download {filename}. Please check your network and retry."
            ) from exc

        return model_path

    def _next_timestamp_ms(self) -> int:
        timestamp_ms = int(time.perf_counter() * 1000)
        if timestamp_ms <= self._last_timestamp_ms:
            timestamp_ms = self._last_timestamp_ms + 1
        self._last_timestamp_ms = timestamp_ms
        return timestamp_ms

    def _extract_points(
        self,
        frame_shape: tuple[int, int, int],
        pose_result: object,
        face_result: object,
    ) -> dict[str, LandmarkPoint]:
        frame_height, frame_width = frame_shape[:2]
        points: dict[str, LandmarkPoint] = {}

        pose_landmarks = getattr(pose_result, "pose_landmarks", None) or []
        if pose_landmarks:
            for name, index in self._POSE_LANDMARKS.items():
                if index >= len(pose_landmarks[0]):
                    continue
                landmark = pose_landmarks[0][index]
                visibility = getattr(landmark, "visibility", 1.0)
                presence = getattr(landmark, "presence", 1.0)
                if visibility < 0.3 or presence < 0.3:
                    continue
                points[name] = LandmarkPoint(
                    x=float(np.clip(landmark.x * frame_width, 0, frame_width - 1)),
                    y=float(np.clip(landmark.y * frame_height, 0, frame_height - 1)),
                )

        face_landmarks = getattr(face_result, "face_landmarks", None) or []
        if face_landmarks:
            for name, index in self._FACE_LANDMARKS.items():
                if index >= len(face_landmarks[0]):
                    continue
                landmark = face_landmarks[0][index]
                points[name] = LandmarkPoint(
                    x=float(np.clip(landmark.x * frame_width, 0, frame_width - 1)),
                    y=float(np.clip(landmark.y * frame_height, 0, frame_height - 1)),
                )

        return points

    def _active_visible_side(self, points: dict[str, LandmarkPoint]) -> VisibleSide | None:
        if self.role == "front":
            return None
        if self.visible_side in {"left", "right"}:
            return self.visible_side

        scores = {
            side: self._side_candidate_score(points, side)
            for side in ("left", "right")
        }
        return max(scores, key=scores.get)

    def _side_candidate_score(self, points: dict[str, LandmarkPoint], side: VisibleSide) -> float:
        required_names = (
            f"{side}_eye_outer",
            "chin_center",
            f"{side}_ear",
            f"{side}_shoulder",
        )
        present = [name for name in required_names if name in points]
        score = len(present) * 100.0
        if len(present) < len(required_names):
            return score

        eye = points[f"{side}_eye_outer"]
        ear = points[f"{side}_ear"]
        shoulder = points[f"{side}_shoulder"]
        chin = points["chin_center"]
        craniovertebral_angle = abs(self._angle_from_horizontal(shoulder, ear))
        ear_shoulder_dx = abs(ear.x - shoulder.x)
        face_height = max(abs(chin.y - eye.y), 1.0)
        neck_height = abs(ear.y - shoulder.y)

        # Prefer the side whose ear-to-shoulder vector looks like a real side-view
        # neck line rather than a near-vertical line collapsed onto the face.
        score += min(ear_shoulder_dx, 240.0) / 4.0
        score -= abs(craniovertebral_angle - 50.0)
        if 20.0 <= craniovertebral_angle <= 75.0:
            score += 40.0
        if 0.8 <= neck_height / face_height <= 5.0:
            score += 20.0
        return score

    def _required_points(self, visible_side: VisibleSide | None = None) -> tuple[str, ...]:
        if self.role == "front":
            return self._FRONT_REQUIRED_POINTS

        assert visible_side is not None
        return (
            f"{visible_side}_eye_outer",
            "chin_center",
            f"{visible_side}_ear",
            f"{visible_side}_shoulder",
        )

    def _optional_points(self, visible_side: VisibleSide | None = None) -> tuple[str, ...]:
        if self.role == "front":
            return self._FRONT_OPTIONAL_POINTS

        assert visible_side is not None
        return (
            "nose_tip",
            f"{visible_side}_hip",
        )

    def _smooth_points(self, points: dict[str, LandmarkPoint]) -> dict[str, LandmarkPoint]:
        smoothed_points: dict[str, LandmarkPoint] = {}
        missing_names = set(self._smoothed_points) - set(points)
        for name in missing_names:
            self._smoothed_points.pop(name, None)

        for name, point in points.items():
            previous = self._smoothed_points.get(name)
            if previous is None:
                smoothed = point
            else:
                alpha = self._point_smoothing
                smoothed = LandmarkPoint(
                    x=previous.x * (1.0 - alpha) + point.x * alpha,
                    y=previous.y * (1.0 - alpha) + point.y * alpha,
                )

            self._smoothed_points[name] = smoothed
            smoothed_points[name] = smoothed

        return smoothed_points

    def _compute_metrics(
        self,
        landmarks: ViewLandmarks,
        visible_side: VisibleSide | None,
    ) -> FrontMetrics | SideMetrics | None:
        if self.role == "front":
            return self._compute_front_metrics(landmarks.points)
        assert visible_side is not None
        return self._compute_side_metrics(landmarks.points, visible_side)

    def _compute_front_metrics(self, points: dict[str, LandmarkPoint]) -> FrontMetrics | None:
        left_eye = points["left_eye_outer"]
        right_eye = points["right_eye_outer"]
        left_shoulder = points["left_shoulder"]
        right_shoulder = points["right_shoulder"]
        chin = points["chin_center"]
        eye_mid = self._midpoint(left_eye, right_eye)

        shoulder_mid = self._midpoint(left_shoulder, right_shoulder)
        shoulder_width = abs(left_shoulder.x - right_shoulder.x)

        trunk_lateral_deg: Optional[float] = None
        if "left_hip" in points and "right_hip" in points:
            hip_mid = self._midpoint(points["left_hip"], points["right_hip"])
            trunk_lateral_deg = self._angle_from_vertical(hip_mid, shoulder_mid)

        return FrontMetrics(
            head_tilt_deg=self._angle_from_horizontal(left_eye, right_eye),
            shoulder_slope_deg=self._angle_from_horizontal(left_shoulder, right_shoulder),
            trunk_lateral_deg=trunk_lateral_deg,
            head_lateral_shift_ratio=(
                (chin.x - shoulder_mid.x) / shoulder_width if shoulder_width >= 1.0 else None
            ),
            shoulder_raise_ratio=(
                abs(shoulder_mid.y - eye_mid.y) / shoulder_width if shoulder_width >= 1.0 else None
            ),
        )

    def _compute_side_metrics(
        self,
        points: dict[str, LandmarkPoint],
        visible_side: VisibleSide,
    ) -> SideMetrics | None:
        eye = points[f"{visible_side}_eye_outer"]
        ear = points[f"{visible_side}_ear"]
        shoulder = points[f"{visible_side}_shoulder"]
        chin = points["chin_center"]
        face_height = abs(chin.y - eye.y)
        neck_height = abs(ear.y - shoulder.y)

        trunk_forward_deg: Optional[float] = None
        hip_name = f"{visible_side}_hip"
        if hip_name in points:
            trunk_forward_deg = self._angle_from_vertical(points[hip_name], shoulder)

        return SideMetrics(
            craniovertebral_angle_deg=abs(self._angle_from_horizontal(shoulder, ear)),
            head_pitch_deg=self._angle_from_vertical(eye, chin),
            trunk_forward_deg=trunk_forward_deg,
            forward_head_ratio=(
                abs(ear.x - shoulder.x) / neck_height if neck_height >= 1.0 else None
            ),
            chin_forward_ratio=(
                abs(chin.x - shoulder.x) / face_height if face_height >= 1.0 else None
            ),
            neck_compaction_ratio=(
                neck_height / face_height if face_height >= 1.0 else None
            ),
        )

    def _calibration_quality(
        self,
        *,
        frame_shape: tuple[int, int, int],
        points: dict[str, LandmarkPoint],
        visible_side: VisibleSide | None,
        required_points: tuple[str, ...],
        missing_required_points: tuple[str, ...],
        metrics: FrontMetrics | SideMetrics | None,
    ) -> CalibrationQuality:
        if missing_required_points:
            labels = tuple(
                self._DRAW_LABELS.get(name, name) for name in missing_required_points[:3]
            )
            return CalibrationQuality(
                passed=False,
                score=0.0,
                issues=(f"Missing required points: {', '.join(labels)}",),
                guidance=("Move into view until all required landmarks are visible.",),
            )
        if metrics is None:
            return CalibrationQuality(
                passed=False,
                score=0.0,
                issues=("Geometry unavailable",),
                guidance=("Adjust the camera until head, chin, and shoulders form a clear view.",),
            )

        issues: list[str] = []
        guidance: list[str] = []
        score = 100.0
        score -= self._append_frame_quality_issues(
            frame_shape=frame_shape,
            points=points,
            point_names=required_points,
            issues=issues,
            guidance=guidance,
        )

        if self.role == "front" and isinstance(metrics, FrontMetrics):
            score -= self._append_front_quality_issues(points, metrics, issues, guidance, frame_shape)
        elif self.role == "side" and isinstance(metrics, SideMetrics):
            score -= self._append_side_quality_issues(
                points,
                metrics,
                visible_side,
                issues,
                guidance,
            )

        return CalibrationQuality(
            passed=not issues,
            score=max(0.0, score),
            issues=tuple(dict.fromkeys(issues)),
            guidance=tuple(dict.fromkeys(guidance)),
        )

    def _append_frame_quality_issues(
        self,
        *,
        frame_shape: tuple[int, int, int],
        points: dict[str, LandmarkPoint],
        point_names: tuple[str, ...],
        issues: list[str],
        guidance: list[str],
    ) -> float:
        frame_height, frame_width = frame_shape[:2]
        margin = min(frame_width, frame_height) * 0.04
        edge_points = [
            name
            for name in point_names
            if (
                (point := points.get(name)) is not None
                and (
                    point.x <= margin
                    or point.x >= frame_width - margin
                    or point.y <= margin
                    or point.y >= frame_height - margin
                )
            )
        ]
        if edge_points:
            issues.append("Required landmarks are too close to the frame edge")
            guidance.append("Move the camera back or recenter yourself before calibration.")
            return 25.0
        return 0.0

    def _append_front_quality_issues(
        self,
        points: dict[str, LandmarkPoint],
        metrics: FrontMetrics,
        issues: list[str],
        guidance: list[str],
        frame_shape: tuple[int, int, int],
    ) -> float:
        frame_width = frame_shape[1]
        left_eye = points["left_eye_outer"]
        right_eye = points["right_eye_outer"]
        left_shoulder = points["left_shoulder"]
        right_shoulder = points["right_shoulder"]
        chin = points["chin_center"]
        shoulder_mid = self._midpoint(left_shoulder, right_shoulder)
        shoulder_width = max(abs(left_shoulder.x - right_shoulder.x), 1.0)
        eye_width = abs(left_eye.x - right_eye.x)
        score_penalty = 0.0

        shoulder_frame_ratio = shoulder_width / max(frame_width, 1)
        if shoulder_frame_ratio < 0.18:
            issues.append("Front view subject is too small")
            guidance.append("Move closer to the front camera or lower the camera resolution crop.")
            score_penalty += 20.0
        elif shoulder_frame_ratio > 0.88:
            issues.append("Front view subject is too close")
            guidance.append("Move the front camera back until both shoulders have room around them.")
            score_penalty += 20.0

        if eye_width / shoulder_width < 0.12:
            issues.append("Front view looks too side-on")
            guidance.append("Use the built-in camera as Front View and face it directly.")
            score_penalty += 35.0

        if abs(chin.x - shoulder_mid.x) / shoulder_width > 0.38:
            issues.append("Front view is not centered")
            guidance.append("Center your head over the shoulder midpoint before calibration.")
            score_penalty += 20.0

        if metrics.head_tilt_deg is not None and abs(metrics.head_tilt_deg) > 12.0:
            issues.append("Head is tilted during calibration")
            guidance.append("Level your eyes before starting calibration.")
            score_penalty += 15.0

        if metrics.shoulder_slope_deg is not None and abs(metrics.shoulder_slope_deg) > 12.0:
            issues.append("Shoulders are tilted during calibration")
            guidance.append("Relax and level your shoulders before calibration.")
            score_penalty += 15.0

        return score_penalty

    def _append_side_quality_issues(
        self,
        points: dict[str, LandmarkPoint],
        metrics: SideMetrics,
        visible_side: VisibleSide | None,
        issues: list[str],
        guidance: list[str],
    ) -> float:
        if visible_side is None:
            issues.append("Side view has no visible side")
            guidance.append("Rotate the side camera until one ear and shoulder are visible.")
            return 50.0

        eye = points[f"{visible_side}_eye_outer"]
        ear = points[f"{visible_side}_ear"]
        shoulder = points[f"{visible_side}_shoulder"]
        chin = points["chin_center"]
        neck_height = max(abs(ear.y - shoulder.y), 1.0)
        face_height = max(abs(chin.y - eye.y), 1.0)
        neck_horizontal_ratio = abs(ear.x - shoulder.x) / neck_height
        score_penalty = 0.0

        cva = metrics.craniovertebral_angle_deg
        if cva is None or cva < 20.0 or cva > 85.0:
            issues.append("Side view angle is unreliable")
            guidance.append("Rotate the side camera to a true side view of your ear, chin, and shoulder.")
            score_penalty += 35.0

        if neck_horizontal_ratio < 0.12:
            issues.append("Side view looks too front-facing")
            guidance.append("Move the side camera closer to 90 degrees from the front camera.")
            score_penalty += 35.0

        if metrics.chin_forward_ratio is not None and metrics.chin_forward_ratio < 0.25:
            issues.append("Side view face-to-shoulder geometry is too compressed")
            guidance.append("Move the side camera so the chin sits clearly in front of the shoulder.")
            score_penalty += 25.0

        opposite_side = "right" if visible_side == "left" else "left"
        opposite_eye = points.get(f"{opposite_side}_eye_outer")
        if opposite_eye is not None:
            eye_span_ratio = abs(opposite_eye.x - eye.x) / face_height
            if eye_span_ratio > 0.85:
                issues.append("Side view shows too much of the front face")
                guidance.append("Rotate the side camera until one side of the face dominates.")
                score_penalty += 25.0

        return score_penalty

    def _draw_front_helpers(
        self,
        frame: np.ndarray,
        points: dict[str, LandmarkPoint],
        color: tuple[int, int, int],
    ) -> None:
        required = {"left_shoulder", "right_shoulder", "chin_center"}
        if not required.issubset(points):
            return

        shoulder_mid = self._midpoint(points["left_shoulder"], points["right_shoulder"])
        chin = points["chin_center"]
        if "left_hip" in points and "right_hip" in points:
            hip_mid = self._midpoint(points["left_hip"], points["right_hip"])
            cv2.line(
                frame,
                self._to_pixel_tuple(shoulder_mid),
                self._to_pixel_tuple(hip_mid),
                color,
                2,
            )
        cv2.line(
            frame,
            self._to_pixel_tuple(chin),
            self._to_pixel_tuple(shoulder_mid),
            color,
            1,
        )

    def _draw_side_helpers(
        self,
        frame: np.ndarray,
        points: dict[str, LandmarkPoint],
        visible_side: VisibleSide | None,
        line_color: tuple[int, int, int],
    ) -> None:
        if visible_side is None:
            return
        key_names = {
            f"{visible_side}_eye_outer",
            "chin_center",
        }
        if not key_names.issubset(points):
            return

        eye = points[f"{visible_side}_eye_outer"]
        chin = points["chin_center"]

        cv2.line(
            frame,
            self._to_pixel_tuple(eye),
            self._to_pixel_tuple(chin),
            line_color,
            2,
        )
        if "nose_tip" in points:
            cv2.line(
                frame,
                self._to_pixel_tuple(points["nose_tip"]),
                self._to_pixel_tuple(chin),
                line_color,
                2,
            )

    def _draw_point_names(self, analysis: FrameAnalysis) -> tuple[str, ...]:
        if self.role == "front":
            names = (
                *analysis.required_points_present,
                *analysis.optional_points_present,
            )
        elif analysis.visible_side is None:
            names = ()
        else:
            names = (
                f"{analysis.visible_side}_eye_outer",
                "nose_tip",
                "chin_center",
                f"{analysis.visible_side}_ear",
                f"{analysis.visible_side}_shoulder",
                f"{analysis.visible_side}_hip",
            )

        return tuple(dict.fromkeys(names))

    def _draw_connections(
        self,
        visible_side: VisibleSide | None = None,
    ) -> tuple[tuple[str, str], ...]:
        if self.role == "front":
            return (
                ("left_eye_outer", "right_eye_outer"),
                ("left_shoulder", "right_shoulder"),
                ("left_hip", "right_hip"),
                ("nose_tip", "chin_center"),
            )

        if visible_side is None:
            return ()
        return (
            (f"{visible_side}_ear", f"{visible_side}_shoulder"),
            (f"{visible_side}_hip", f"{visible_side}_shoulder"),
            (f"{visible_side}_eye_outer", "chin_center"),
            ("nose_tip", "chin_center"),
        )

    def _readiness_reason(
        self,
        missing_required_points: tuple[str, ...],
        missing_optional_points: tuple[str, ...],
        calibration_ready: bool,
    ) -> str:
        if not calibration_ready:
            labels = ", ".join(
                self._DRAW_LABELS.get(name, name) for name in missing_required_points[:3]
            )
            return f"Missing required points: {labels}"

        if missing_optional_points:
            labels = ", ".join(
                self._DRAW_LABELS.get(name, name) for name in missing_optional_points[:3]
            )
            return f"Ready; optional points missing: {labels}"

        return "Ready for calibration"

    @staticmethod
    def _midpoint(first: LandmarkPoint, second: LandmarkPoint) -> LandmarkPoint:
        return LandmarkPoint(
            x=(first.x + second.x) / 2.0,
            y=(first.y + second.y) / 2.0,
        )

    @staticmethod
    def _to_pixel_tuple(point: LandmarkPoint) -> tuple[int, int]:
        return int(point.x), int(point.y)

    @staticmethod
    def _angle_from_horizontal(first: LandmarkPoint, second: LandmarkPoint) -> float:
        angle = math.degrees(math.atan2(second.y - first.y, second.x - first.x))
        if angle > 90.0:
            angle -= 180.0
        if angle < -90.0:
            angle += 180.0
        return angle

    @staticmethod
    def _angle_from_vertical(first: LandmarkPoint, second: LandmarkPoint) -> float:
        dx = second.x - first.x
        dy = second.y - first.y
        return math.degrees(math.atan2(dx, abs(dy) if abs(dy) > 1e-6 else 1e-6))

def median_metrics(samples: list[FrontMetrics] | list[SideMetrics]) -> FrontMetrics | SideMetrics:
    if not samples:
        raise ValueError("Cannot compute a baseline without any samples.")

    metric_type = type(samples[0])
    values = {}
    for field in fields(metric_type):
        field_values = [
            value for sample in samples if (value := getattr(sample, field.name)) is not None
        ]
        values[field.name] = (
            float(np.median(field_values)) if field_values else None
        )
    return metric_type(**values)
