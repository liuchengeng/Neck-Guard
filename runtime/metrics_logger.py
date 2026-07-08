from __future__ import annotations

import json
import time
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from utils.app_paths import get_logs_dir

BLOCKED_PAYLOAD_KEYS = {"frame", "frames", "image", "images", "video", "raw_frame"}


class MetricsLogger:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (get_logs_dir() / "metrics.jsonl")

    def write(self, event_type: str, payload: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        event = {
            "timestamp": time.time(),
            "event_type": event_type,
            **self._sanitize(payload),
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")

    def _sanitize(self, value: Any) -> Any:
        if is_dataclass(value) and not isinstance(value, type):
            return self._sanitize(asdict(value))
        if isinstance(value, dict):
            return {
                str(key): self._sanitize(item)
                for key, item in value.items()
                if str(key).lower() not in BLOCKED_PAYLOAD_KEYS
            }
        if isinstance(value, (list, tuple)):
            return [self._sanitize(item) for item in value]
        if isinstance(value, (str, int, float, bool)) or value is None:
            return value
        return str(value)
