from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

from runtime.metrics_logger import MetricsLogger


@dataclass(frozen=True)
class SampleMetrics:
    value: float


class MetricsLoggerTests(unittest.TestCase):
    def test_writes_jsonl_without_frame_payloads(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "metrics.jsonl"
            logger = MetricsLogger(path)

            logger.write(
                "posture_metrics",
                {
                    "mode": "monitoring",
                    "metrics": SampleMetrics(value=1.5),
                    "frame": object(),
                },
            )

            line = path.read_text(encoding="utf-8").strip()
            payload = json.loads(line)

        self.assertEqual(payload["event_type"], "posture_metrics")
        self.assertEqual(payload["mode"], "monitoring")
        self.assertEqual(payload["metrics"], {"value": 1.5})
        self.assertNotIn("frame", payload)

    def test_rotates_metrics_file_before_it_grows_without_bound(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "metrics.jsonl"
            logger = MetricsLogger(path, max_bytes=180, backup_count=2)

            for index in range(8):
                logger.write("sample", {"index": index, "value": "x" * 40})

            self.assertTrue(path.exists())
            self.assertTrue(path.with_name("metrics.jsonl.1").exists())
            self.assertLessEqual(path.stat().st_size, 180)


if __name__ == "__main__":
    unittest.main()
