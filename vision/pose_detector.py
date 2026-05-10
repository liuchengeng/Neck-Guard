from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Optional
from urllib.error import URLError
from urllib.request import urlretrieve

import cv2
import mediapipe as mp
import numpy as np


class PoseDetector:
    TASK_MODEL_URL = (
        "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
        "pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"
    )

    def __init__(
        self,
        min_detection_confidence: float = 0.5,
        min_tracking_confidence: float = 0.5,
        model_complexity: int = 1,
    ) -> None:
        self.pose: Any = None
        self._mode = "solutions"
        self._task_drawing = None
        self._task_drawing_styles = None
        self._task_connections = None

        if hasattr(mp, "solutions") and hasattr(mp.solutions, "pose"):
            self.mp_pose = mp.solutions.pose
            self.mp_drawing = mp.solutions.drawing_utils
            self.mp_drawing_styles = mp.solutions.drawing_styles
            self.pose = self.mp_pose.Pose(
                min_detection_confidence=min_detection_confidence,
                min_tracking_confidence=min_tracking_confidence,
                model_complexity=model_complexity,
            )
        else:
            self._mode = "tasks"
            model_path = self._ensure_task_model()
            base_options = mp.tasks.BaseOptions(model_asset_path=str(model_path))
            vision = mp.tasks.vision
            options = vision.PoseLandmarkerOptions(
                base_options=base_options,
                running_mode=vision.RunningMode.VIDEO,
                num_poses=1,
                min_pose_detection_confidence=min_detection_confidence,
                min_pose_presence_confidence=min_detection_confidence,
                min_tracking_confidence=min_tracking_confidence,
                output_segmentation_masks=False,
            )
            self.pose = vision.PoseLandmarker.create_from_options(options)
            self._task_drawing = vision.drawing_utils
            self._task_drawing_styles = vision.drawing_styles
            self._task_connections = vision.PoseLandmarksConnections.POSE_LANDMARKS

    def _ensure_task_model(self) -> Path:
        model_path = (
            Path(__file__).resolve().parents[1]
            / "utils"
            / "config"
            / "pose_landmarker_lite.task"
        )
        model_path.parent.mkdir(parents=True, exist_ok=True)

        if model_path.exists():
            return model_path

        try:
            print("Downloading pose model for MediaPipe tasks API...")
            urlretrieve(self.TASK_MODEL_URL, model_path)
        except URLError as exc:
            raise RuntimeError(
                "Failed to download MediaPipe pose model. "
                "Please check your network and retry."
            ) from exc

        return model_path

    def process(self, frame: np.ndarray) -> Any:
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        if self._mode == "solutions":
            rgb_frame.flags.writeable = False
            return self.pose.process(rgb_frame)

        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        timestamp_ms = int(time.perf_counter() * 1000)
        return self.pose.detect_for_video(mp_image, timestamp_ms)

    def get_landmarks(self, results: Any) -> Optional[Any]:
        if self._mode == "solutions":
            return getattr(results, "pose_landmarks", None)

        pose_landmarks = getattr(results, "pose_landmarks", None)
        if pose_landmarks:
            return pose_landmarks[0]
        return None

    def draw(self, frame: np.ndarray, results: Any) -> np.ndarray:
        landmarks = self.get_landmarks(results)
        if landmarks is not None:
            if self._mode == "solutions":
                self.mp_drawing.draw_landmarks(
                    frame,
                    landmarks,
                    self.mp_pose.POSE_CONNECTIONS,
                    landmark_drawing_spec=self.mp_drawing_styles.get_default_pose_landmarks_style(),
                )
            else:
                self._task_drawing.draw_landmarks(
                    frame,
                    landmarks,
                    self._task_connections,
                    landmark_drawing_spec=self._task_drawing_styles.get_default_pose_landmarks_style(),
                )
        return frame

    def close(self) -> None:
        if self.pose is not None:
            self.pose.close()
