from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from utils.settings_store import AppSettings
from vision.posture_monitor import (
    CameraRole,
    FrameAnalysis,
    FrontMetrics,
    PostureBaseline,
    SideMetrics,
    median_metrics,
)


@dataclass
class ArmingSession:
    started_at: float
    ready_since: float | None = None


@dataclass
class CalibrationSession:
    started_at: float
    total_samples: int = 0
    valid_samples: int = 0
    unstable_since: float | None = None
    front_samples: list[FrontMetrics] = field(default_factory=list)
    side_samples: list[SideMetrics] = field(default_factory=list)
    _last_frame_ids: dict[CameraRole, int] = field(default_factory=dict)

    def record_new_pair(
        self,
        analyses: Mapping[CameraRole, FrameAnalysis | None],
        frame_ids: Mapping[CameraRole, int],
    ) -> bool:
        current_ids = {
            "front": frame_ids.get("front", -1),
            "side": frame_ids.get("side", -1),
        }
        if any(frame_id < 0 for frame_id in current_ids.values()):
            return False
        if any(
            self._last_frame_ids.get(role) == frame_id
            for role, frame_id in current_ids.items()
        ):
            return False

        self._last_frame_ids = current_ids
        self.total_samples += 1
        if not calibration_ready(analyses):
            return True

        self.valid_samples += 1
        front_analysis = analyses.get("front")
        side_analysis = analyses.get("side")
        front_metrics = front_analysis.metrics if front_analysis is not None else None
        side_metrics = side_analysis.metrics if side_analysis is not None else None
        if isinstance(front_metrics, FrontMetrics):
            self.front_samples.append(front_metrics)
        if isinstance(side_metrics, SideMetrics):
            self.side_samples.append(side_metrics)
        return True

    @property
    def valid_ratio(self) -> float:
        return self.valid_samples / self.total_samples if self.total_samples else 0.0

    def has_enough_samples(self, settings: AppSettings) -> bool:
        return (
            self.valid_samples >= settings.calibration_min_valid_samples
            and len(self.front_samples) >= settings.calibration_min_valid_samples
            and len(self.side_samples) >= settings.calibration_min_valid_samples
            and self.valid_ratio >= settings.calibration_min_valid_ratio
        )

    def build_baseline(self) -> PostureBaseline:
        front = median_metrics(self.front_samples)
        side = median_metrics(self.side_samples)
        if not isinstance(front, FrontMetrics) or not isinstance(side, SideMetrics):
            raise TypeError("Calibration samples did not produce the expected metric types.")
        return PostureBaseline(front=front, side=side)


def calibration_ready(
    analyses: Mapping[CameraRole, FrameAnalysis | None],
) -> bool:
    return all(analysis is not None and analysis.calibration_ready for analysis in analyses.values())
