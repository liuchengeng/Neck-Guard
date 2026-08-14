from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from utils.app_paths import get_logs_dir

BLOCKED_PAYLOAD_KEYS = {"frame", "frames", "image", "images", "video", "raw_frame"}
DEFAULT_MAX_BYTES = 10_000_000
DEFAULT_BACKUP_COUNT = 3


class MetricsLogger:
    def __init__(
        self,
        path: Path | None = None,
        *,
        max_bytes: int = DEFAULT_MAX_BYTES,
        backup_count: int = DEFAULT_BACKUP_COUNT,
    ) -> None:
        self.path = path or (get_logs_dir() / "metrics.jsonl")
        self.max_bytes = max_bytes
        self.backup_count = backup_count
        self._lock = threading.Lock()

    def write(self, event_type: str, payload: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        event = {
            "timestamp": time.time(),
            "event_type": event_type,
            **self._sanitize(payload),
        }
        encoded = json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n"
        with self._lock:
            self._rotate_if_needed(len(encoded.encode("utf-8")))
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(encoded)

    def _rotate_if_needed(self, incoming_bytes: int) -> None:
        if self.max_bytes <= 0 or self.backup_count <= 0 or not self.path.exists():
            return
        if self.path.stat().st_size + incoming_bytes <= self.max_bytes:
            return

        for index in range(self.backup_count - 1, 0, -1):
            source = self.path.with_name(f"{self.path.name}.{index}")
            target = self.path.with_name(f"{self.path.name}.{index + 1}")
            if source.exists():
                source.replace(target)
        self.path.replace(self.path.with_name(f"{self.path.name}.1"))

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
