from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from vision.posture_monitor import FrameAnalysis, PostureBaseline

WARNING_THRESHOLD_RATIO = 0.75
SENSITIVITY_THRESHOLD_SCALE = {
    "low": 1.5,
    "normal": 1.2,
    "high": 0.9,
}

FRONT_THRESHOLDS = {
    "head_tilt_deg": {"threshold": 5.0, "mode": "abs"},
    "shoulder_slope_deg": {"threshold": 4.0, "mode": "abs"},
    "trunk_lateral_deg": {"threshold": 4.0, "mode": "abs"},
    "head_lateral_shift_ratio": {"threshold": 0.05, "mode": "abs"},
    "shoulder_raise_ratio": {"threshold": 0.06, "mode": "decrease"},
}
SIDE_THRESHOLDS = {
    "craniovertebral_angle_deg": {"threshold": 5.0, "mode": "decrease"},
    "head_pitch_deg": {"threshold": 7.0, "mode": "abs"},
    "trunk_forward_deg": {"threshold": 5.0, "mode": "abs"},
    "forward_head_ratio": {"threshold": 0.08, "mode": "increase"},
    "chin_forward_ratio": {"threshold": 0.12, "mode": "increase"},
    "neck_compaction_ratio": {"threshold": 0.12, "mode": "decrease"},
}
THRESHOLD_RULES = {
    f"front.{name}": rule for name, rule in FRONT_THRESHOLDS.items()
} | {
    f"side.{name}": rule for name, rule in SIDE_THRESHOLDS.items()
}


def effective_threshold(metric_key: str, sensitivity: str) -> float:
    scale = SENSITIVITY_THRESHOLD_SCALE.get(sensitivity, SENSITIVITY_THRESHOLD_SCALE["normal"])
    return float(THRESHOLD_RULES[metric_key]["threshold"]) * scale


def classify_deviation_levels(
    deviations: Mapping[str, float],
    sensitivity: str,
) -> tuple[dict[str, float], dict[str, float]]:
    abnormalities = {
        key: deviation
        for key, deviation in deviations.items()
        if deviation > effective_threshold(key, sensitivity)
    }
    warnings = {
        key: deviation
        for key, deviation in deviations.items()
        if deviation > effective_threshold(key, sensitivity) * WARNING_THRESHOLD_RATIO
    }
    return abnormalities, warnings


def evaluate_deviations(
    analyses: Mapping[str, FrameAnalysis | None],
    baseline: PostureBaseline,
) -> dict[str, float]:
    front_analysis = analyses.get("front")
    side_analysis = analyses.get("side")
    front_metrics = front_analysis.metrics if front_analysis is not None else None
    side_metrics = side_analysis.metrics if side_analysis is not None else None
    front_values = (
        {f"front.{name}": value for name, value in front_metrics.as_dict().items()}
        if front_metrics is not None
        else {}
    )
    side_values = (
        {f"side.{name}": value for name, value in side_metrics.as_dict().items()}
        if side_metrics is not None
        else {}
    )
    current_values = front_values | side_values
    baseline_values = {
        f"front.{name}": value for name, value in baseline.front.as_dict().items()
    } | {
        f"side.{name}": value for name, value in baseline.side.as_dict().items()
    }

    deviations: dict[str, float] = {}
    for key in current_values.keys() & baseline_values.keys():
        current_value = current_values[key]
        baseline_value = baseline_values[key]
        rule = THRESHOLD_RULES[key]
        if rule["mode"] == "decrease":
            deviation = baseline_value - current_value
        elif rule["mode"] == "increase":
            deviation = current_value - baseline_value
        else:
            deviation = abs(current_value - baseline_value)
        if deviation > 0:
            deviations[key] = deviation
    return deviations


@dataclass(frozen=True)
class AlertTimingUpdate:
    triggered_metrics: tuple[str, ...]
    current_metric: str | None
    current_until: float


class PostureAlertTracker:
    def __init__(self) -> None:
        self._active_since: dict[str, float] = {}
        self._last_reminder_at: dict[str, float] = {}
        self._recovered_since: dict[str, float] = {}
        self.current_metric: str | None = None
        self.current_until = 0.0

    def reset(self) -> None:
        self._active_since.clear()
        self._last_reminder_at.clear()
        self._recovered_since.clear()
        self.current_metric = None
        self.current_until = 0.0

    def update(
        self,
        now: float,
        abnormalities: Mapping[str, float],
        *,
        trigger_seconds: float,
        repeat_seconds: float,
        recovery_seconds: float,
        cooldown_seconds: float,
    ) -> AlertTimingUpdate:
        triggered: list[str] = []
        for metric_key in THRESHOLD_RULES:
            if metric_key in abnormalities:
                self._recovered_since.pop(metric_key, None)
                active_since = self._active_since.setdefault(metric_key, now)
                if now - active_since < trigger_seconds:
                    continue

                last_reminder = self._last_reminder_at.get(metric_key)
                if last_reminder is None or now - last_reminder >= repeat_seconds:
                    self._last_reminder_at[metric_key] = now
                    self.current_metric = metric_key
                    self.current_until = now + cooldown_seconds
                    triggered.append(metric_key)
            else:
                self._active_since.pop(metric_key, None)
                if metric_key in self._last_reminder_at:
                    recovered_since = self._recovered_since.setdefault(metric_key, now)
                    if now - recovered_since >= recovery_seconds:
                        self._last_reminder_at.pop(metric_key, None)
                        self._recovered_since.pop(metric_key, None)

        if self.current_metric is not None and now >= self.current_until:
            self.current_metric = None

        return AlertTimingUpdate(
            triggered_metrics=tuple(triggered),
            current_metric=self.current_metric,
            current_until=self.current_until,
        )
