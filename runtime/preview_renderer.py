from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from vision.posture_monitor import FrameAnalysis, FrontMetrics, SideMetrics

if TYPE_CHECKING:
    from runtime.monitoring_session import SessionSnapshot

WINDOW_NAME = "NeckGuard Preview"

CANVAS_PADDING = 24
HEADER_HEIGHT = 96
FRAME_WIDTH = 620
FRAME_HEIGHT = 350
CARD_HEIGHT = 468
CARD_GAP = 20
GUIDANCE_HEIGHT = 196
CANVAS_WIDTH = CANVAS_PADDING * 2 + FRAME_WIDTH * 2 + CARD_GAP
CANVAS_HEIGHT = CANVAS_PADDING * 3 + HEADER_HEIGHT + CARD_HEIGHT + GUIDANCE_HEIGHT
CALIBRATION_BUTTON_BOUNDS = (
    CANVAS_WIDTH - CANVAS_PADDING - 458,
    CANVAS_PADDING + 28,
    CANVAS_WIDTH - CANVAS_PADDING - 236,
    CANVAS_PADDING + 76,
)
HEADER_TEXT_X = CANVAS_PADDING + 28
HEADER_TEXT_MAX_X = CALIBRATION_BUTTON_BOUNDS[0] - 24


@dataclass(frozen=True)
class PreviewStreamState:
    name: str
    role: str
    online: bool
    backend_name: str
    frame: np.ndarray | None
    analysis: FrameAnalysis | None


class PreviewRenderer:
    def __init__(self) -> None:
        self._fonts = {
            "title": self._load_font(34),
            "header": self._load_font(22),
            "body": self._load_font(19),
            "small": self._load_font(16),
            "metric": self._load_font(18),
        }

    def render(
        self,
        *,
        snapshot: "SessionSnapshot",
        streams: list[PreviewStreamState],
    ) -> np.ndarray:
        canvas = Image.new("RGB", (CANVAS_WIDTH, CANVAS_HEIGHT), "#0D1117")
        draw = ImageDraw.Draw(canvas)

        self._draw_header(draw, snapshot)
        self._draw_stream_cards(
            canvas,
            draw,
            streams,
            calibration_gating=snapshot.mode in {"awaiting_calibration", "arming", "calibrating"},
        )
        self._draw_guidance_card(draw, snapshot)

        return cv2.cvtColor(np.array(canvas), cv2.COLOR_RGB2BGR)

    def _draw_header(self, draw: ImageDraw.ImageDraw, snapshot: "SessionSnapshot") -> None:
        color = {
            "gray": "#1B2028",
            "blue": "#1E4F91",
            "green": "#1D6F42",
            "red": "#8D2C2C",
        }.get(snapshot.tray_state, "#1B2028")

        header_bounds = (
            CANVAS_PADDING,
            CANVAS_PADDING,
            CANVAS_WIDTH - CANVAS_PADDING,
            CANVAS_PADDING + HEADER_HEIGHT,
        )
        draw.rounded_rectangle(header_bounds, radius=22, fill=color)

        title = self._fit_text(
            draw,
            "NeckGuard Posture Coach",
            self._fonts["title"],
            HEADER_TEXT_MAX_X - (CANVAS_PADDING + 24),
        )
        draw.text(
            (CANVAS_PADDING + 24, CANVAS_PADDING + 18),
            title,
            font=self._fonts["title"],
            fill="#F5F7FA",
        )
        status_text = self._fit_text(
            draw,
            f"{self._mode_title(snapshot.mode)}  |  {snapshot.status_message}",
            self._fonts["body"],
            HEADER_TEXT_MAX_X - HEADER_TEXT_X,
        )
        draw.text(
            (HEADER_TEXT_X, CANVAS_PADDING + 60),
            status_text,
            font=self._fonts["body"],
            fill="#F5F7FA",
        )

        self._draw_calibration_button(draw, snapshot)

        right_lines = [
            f"Front: {'Online' if snapshot.front_online else 'Offline'}",
            f"Side: {'Online' if snapshot.side_online else 'Offline'}",
            f"Dual cameras: {'Ready' if snapshot.all_streams_online else 'Waiting'}",
        ]
        anchor_x = CANVAS_WIDTH - CANVAS_PADDING - 24
        for index, text in enumerate(right_lines):
            width = self._text_size(draw, text, self._fonts["small"])[0]
            draw.text(
                (anchor_x - width, CANVAS_PADDING + 18 + index * 22),
                text,
                font=self._fonts["small"],
                fill="#E6EDF3",
            )

    def _draw_calibration_button(
        self,
        draw: ImageDraw.ImageDraw,
        snapshot: "SessionSnapshot",
    ) -> None:
        x1, y1, x2, y2 = CALIBRATION_BUTTON_BOUNDS
        if snapshot.mode in {"arming", "calibrating"}:
            label = "Calibrating..."
            fill = "#2A3240"
            outline = "#8AA4C2"
            text_fill = "#DDE7F0"
        else:
            label = "Start Calibration"
            fill = "#F5F7FA"
            outline = "#FFFFFF"
            text_fill = "#0D1117"

        draw.rounded_rectangle((x1, y1, x2, y2), radius=18, fill=fill, outline=outline, width=2)
        text_width, text_height = self._text_size(draw, label, self._fonts["small"])
        draw.text(
            (x1 + (x2 - x1 - text_width) / 2, y1 + (y2 - y1 - text_height) / 2 - 1),
            label,
            font=self._fonts["small"],
            fill=text_fill,
        )

    def _draw_stream_cards(
        self,
        canvas: Image.Image,
        draw: ImageDraw.ImageDraw,
        streams: list[PreviewStreamState],
        *,
        calibration_gating: bool,
    ) -> None:
        for index, stream in enumerate(streams[:2]):
            x1 = CANVAS_PADDING + index * (FRAME_WIDTH + CARD_GAP)
            y1 = CANVAS_PADDING * 2 + HEADER_HEIGHT
            x2 = x1 + FRAME_WIDTH
            y2 = y1 + CARD_HEIGHT
            draw.rounded_rectangle(
                (x1, y1, x2, y2),
                radius=24,
                fill="#141A22",
                outline="#2A3240",
                width=2,
            )

            title = "Front View" if stream.role == "front" else "Side View"
            draw.text((x1 + 18, y1 + 14), title, font=self._fonts["header"], fill="#F5F7FA")

            status_text, status_fill = self._stream_status(
                stream,
                calibration_gating=calibration_gating,
            )
            pill_width = self._text_size(draw, status_text, self._fonts["small"])[0] + 28
            pill_bounds = (x2 - pill_width - 18, y1 + 12, x2 - 18, y1 + 42)
            draw.rounded_rectangle(pill_bounds, radius=15, fill=status_fill)
            draw.text(
                (pill_bounds[0] + 14, pill_bounds[1] + 5),
                status_text,
                font=self._fonts["small"],
                fill="#F5F7FA",
            )

            frame_x = x1 + 16
            frame_y = y1 + 56
            canvas.paste(self._frame_image(stream), (frame_x, frame_y))
            self._draw_stream_summary(
                draw,
                stream,
                x1 + 18,
                y1 + 420,
                x2 - 18,
                calibration_gating=calibration_gating,
            )

    def _draw_stream_summary(
        self,
        draw: ImageDraw.ImageDraw,
        stream: PreviewStreamState,
        x: int,
        y: int,
        max_x: int,
        *,
        calibration_gating: bool,
    ) -> None:
        analysis = stream.analysis
        if not stream.online:
            draw.text((x, y), "Waiting for camera signal.", font=self._fonts["body"], fill="#F0B429")
            return

        if analysis is None:
            draw.text((x, y), "Analyzing landmarks...", font=self._fonts["body"], fill="#9DB2BF")
            return

        if calibration_gating and not analysis.calibration_ready:
            prefix = (
                "Waiting for landmarks"
                if analysis.missing_required_points
                else "Adjust camera setup"
            )
            self._draw_wrapped_text(
                draw,
                f"{prefix}: {analysis.readiness_reason}",
                (x, y),
                max_width=max_x - x,
                font=self._fonts["small"],
                fill="#F0B429",
                line_spacing=4,
            )
            return

        if analysis.missing_required_points:
            self._draw_wrapped_text(
                draw,
                f"Waiting for landmarks: {analysis.readiness_reason}",
                (x, y),
                max_width=max_x - x,
                font=self._fonts["small"],
                fill="#F0B429",
                line_spacing=4,
            )
            return

        if isinstance(analysis.metrics, FrontMetrics):
            lines = [
                f"Head tilt {self._fmt_deg(analysis.metrics.head_tilt_deg)}   Uneven shoulders {self._fmt_deg(analysis.metrics.shoulder_slope_deg)}",
                f"Head shift {self._fmt_ratio(analysis.metrics.head_lateral_shift_ratio)}   Shoulder tension {self._fmt_ratio(analysis.metrics.shoulder_raise_ratio)}",
            ]
        elif isinstance(analysis.metrics, SideMetrics):
            lines = [
                f"Forward head {self._fmt_deg(analysis.metrics.craniovertebral_angle_deg)}   Head pitch {self._fmt_deg(analysis.metrics.head_pitch_deg)}",
                f"Chin forward {self._fmt_ratio(analysis.metrics.chin_forward_ratio)}   Trunk lean {self._fmt_deg(analysis.metrics.trunk_forward_deg)}",
            ]
        else:
            lines = ["Metrics unavailable"]

        for index, line in enumerate(lines):
            draw.text(
                (x, y + index * 22),
                line,
                font=self._fonts["metric"],
                fill="#DDE7F0",
            )

    def _draw_guidance_card(self, draw: ImageDraw.ImageDraw, snapshot: "SessionSnapshot") -> None:
        x1 = CANVAS_PADDING
        y1 = CANVAS_HEIGHT - CANVAS_PADDING - GUIDANCE_HEIGHT
        x2 = CANVAS_WIDTH - CANVAS_PADDING
        y2 = CANVAS_HEIGHT - CANVAS_PADDING

        fill = self._guidance_fill(snapshot)
        draw.rounded_rectangle((x1, y1, x2, y2), radius=26, fill=fill)

        if snapshot.break_state in {"due", "active"}:
            self._draw_break_card(draw, snapshot, x1, y1, x2, y2)
            return

        if snapshot.primary_guidance is None:
            title, body, footer = self._idle_guidance(snapshot)
            draw.text((x1 + 24, y1 + 18), title, font=self._fonts["header"], fill="#FDFDFD")
            self._draw_wrapped_text(
                draw,
                body,
                (x1 + 24, y1 + 56),
                max_width=x2 - x1 - 48,
                font=self._fonts["body"],
                fill="#F5F7FA",
                line_spacing=8,
            )
            draw.text((x1 + 24, y2 - 34), footer, font=self._fonts["small"], fill="#D7E4EA")
            return

        primary = snapshot.primary_guidance
        draw.text(
            (x1 + 24, y1 + 18),
            f"Main focus: {primary.title}",
            font=self._fonts["header"],
            fill="#FDFDFD",
        )

        line_y = y1 + 58
        for line in (
            f"Current issue: {primary.current_problem}",
            f"Adjust now: {primary.action_instruction}",
            f"Recovery check: {primary.done_check}",
        ):
            line_y = self._draw_wrapped_text(
                draw,
                line,
                (x1 + 24, line_y),
                max_width=x2 - x1 - 48,
                font=self._fonts["body"],
                fill="#F5F7FA",
                line_spacing=6,
            ) + 8

        if snapshot.secondary_guidance is not None:
            secondary_text = (
                f"Secondary issue: {snapshot.secondary_guidance.title}. "
                f"{snapshot.secondary_guidance.short_action}."
            )
            self._draw_wrapped_text(
                draw,
                secondary_text,
                (x1 + 24, y2 - 62),
                max_width=x2 - x1 - 48,
                font=self._fonts["small"],
                fill="#FDE5B2",
                line_spacing=4,
            )

        draw.text(
            (x1 + 24, y2 - 34),
            f"Source: {primary.source_view}",
            font=self._fonts["small"],
            fill="#D7E4EA",
        )

    def _guidance_fill(self, snapshot: "SessionSnapshot") -> str:
        if snapshot.break_state in {"due", "active"}:
            return "#1E4F91"
        return {
            "normal": "#173B2B",
            "warning": "#6A4A14",
            "alert": "#6B2121",
        }.get(snapshot.guidance_level, "#173B2B")

    def _draw_break_card(
        self,
        draw: ImageDraw.ImageDraw,
        snapshot: "SessionSnapshot",
        x1: int,
        y1: int,
        x2: int,
        y2: int,
    ) -> None:
        if snapshot.break_state == "active":
            title = "Micro break in progress"
            remaining = snapshot.break_seconds_remaining
            footer = (
                f"Remaining: {remaining:.0f}s"
                if remaining is not None
                else "Hold this reset until the timer finishes."
            )
        else:
            title = self._break_title(snapshot)
            footer = "Follow the break popup, or use the tray menu to snooze."

        body = "  ".join(
            f"{index}. {step}"
            for index, step in enumerate(snapshot.break_steps, start=1)
        )
        draw.text((x1 + 24, y1 + 18), title, font=self._fonts["header"], fill="#FDFDFD")
        self._draw_wrapped_text(
            draw,
            body,
            (x1 + 24, y1 + 58),
            max_width=x2 - x1 - 48,
            font=self._fonts["body"],
            fill="#F5F7FA",
            line_spacing=8,
        )
        draw.text((x1 + 24, y2 - 34), footer, font=self._fonts["small"], fill="#D7E4EA")

    @staticmethod
    def _break_title(snapshot: "SessionSnapshot") -> str:
        return f"Time for a {snapshot.break_duration_seconds}-second neck reset"

    def _frame_image(self, stream: PreviewStreamState) -> Image.Image:
        width = FRAME_WIDTH - 32
        if stream.frame is None:
            placeholder = Image.new("RGB", (width, FRAME_HEIGHT), "#10151D")
            draw = ImageDraw.Draw(placeholder)
            draw.text((24, 28), "No video", font=self._fonts["header"], fill="#F5F7FA")
            draw.text((24, 66), "Check the camera connection.", font=self._fonts["body"], fill="#9DB2BF")
            return placeholder

        resized = cv2.resize(stream.frame, (width, FRAME_HEIGHT), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        return Image.fromarray(rgb)

    def _stream_status(
        self,
        stream: PreviewStreamState,
        *,
        calibration_gating: bool = True,
    ) -> tuple[str, str]:
        if not stream.online:
            return "Offline", "#5A2A2A"
        if stream.analysis is None:
            return "Analyzing", "#355C7D"
        analysis = stream.analysis
        if calibration_gating:
            if analysis.calibration_ready:
                return "Ready", "#23663F"
            if not analysis.missing_required_points:
                return "Adjust setup", "#7A4A18"
            return "Waiting for landmarks", "#7A5A18"
        if analysis.missing_required_points:
            return "Waiting for landmarks", "#7A5A18"
        if analysis.metrics is None:
            return "Analyzing", "#355C7D"
        return "Ready", "#23663F"

    def _idle_guidance(self, snapshot: "SessionSnapshot") -> tuple[str, str, str]:
        if snapshot.mode == "waiting_cameras":
            return (
                "Waiting for both cameras",
                "Keep both the front and side cameras online before posture monitoring can start.",
                "Check that the side camera still sees the ear-to-shoulder area.",
            )
        if snapshot.mode == "awaiting_calibration":
            return (
                "Calibrate an upright posture first",
                "Sit in a natural, relaxed, upright position, then click Start Calibration above or press C.",
                "After calibration, reminders are based on your personal baseline.",
            )
        if snapshot.mode == "arming":
            return (
                "Preparing calibration",
                "Hold an upright sitting posture while both views pass landmark and camera setup checks.",
                "Calibration starts automatically after both views stay ready.",
            )
        if snapshot.mode == "calibrating":
            return (
                "Calibrating - hold steady",
                "Keep a natural upright posture. Avoid turning, looking down, or shrugging until calibration ends.",
                "Monitoring starts automatically after a successful calibration.",
            )
        if snapshot.mode == "paused":
            return (
                "Monitoring is paused",
                "Posture reminders are currently disabled. Resume monitoring from the tray menu.",
                "The current baseline will be reused when monitoring resumes.",
            )
        if snapshot.next_break_due_seconds is not None:
            minutes = max(1, round(snapshot.next_break_due_seconds / 60.0))
            footer = f"Next micro break in about {minutes} min."
        else:
            footer = "If your posture starts drifting, this card will show silent coaching first."
        return (
            "Posture is stable",
            "Keep your shoulders relaxed, chin lightly tucked, and body centered.",
            footer,
        )

    @staticmethod
    def _mode_title(mode: str) -> str:
        return {
            "waiting_cameras": "Waiting for cameras",
            "awaiting_calibration": "Awaiting calibration",
            "arming": "Preparing calibration",
            "calibrating": "Calibrating",
            "monitoring": "Monitoring",
            "alerting": "Alerting",
            "paused": "Paused",
        }.get(mode, mode)

    @staticmethod
    def _fmt_deg(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.1f} deg"

    @staticmethod
    def _fmt_ratio(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.2f}"

    @staticmethod
    def _text_size(
        draw: ImageDraw.ImageDraw,
        text: str,
        font: ImageFont.ImageFont,
    ) -> tuple[int, int]:
        box = draw.textbbox((0, 0), text, font=font)
        return box[2] - box[0], box[3] - box[1]

    def _draw_wrapped_text(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        position: tuple[int, int],
        *,
        max_width: int,
        font: ImageFont.ImageFont,
        fill: str,
        line_spacing: int,
    ) -> int:
        x, y = position
        line_height = self._text_size(draw, "Sample text", font)[1]
        lines: list[str] = []
        current = ""

        for word in text.split(" "):
            candidate = word if not current else f"{current} {word}"
            if current and self._text_size(draw, candidate, font)[0] > max_width:
                lines.append(current)
                current = word
            else:
                current = candidate

        if current:
            lines.append(current)

        for index, line in enumerate(lines):
            draw.text((x, y + index * (line_height + line_spacing)), line, font=font, fill=fill)
        return y + len(lines) * (line_height + line_spacing)

    def _fit_text(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        font: ImageFont.ImageFont,
        max_width: int,
    ) -> str:
        if self._text_size(draw, text, font)[0] <= max_width:
            return text

        suffix = "..."
        suffix_width = self._text_size(draw, suffix, font)[0]
        if suffix_width >= max_width:
            return suffix

        low = 0
        high = len(text)
        while low < high:
            mid = (low + high + 1) // 2
            candidate = f"{text[:mid].rstrip()}{suffix}"
            if self._text_size(draw, candidate, font)[0] <= max_width:
                low = mid
            else:
                high = mid - 1
        return f"{text[:low].rstrip()}{suffix}"

    def _load_font(self, size: int) -> ImageFont.ImageFont:
        for candidate in self._font_candidates():
            if candidate.exists():
                try:
                    return ImageFont.truetype(str(candidate), size=size)
                except OSError:
                    continue
        return ImageFont.load_default()

    @staticmethod
    def _font_candidates() -> tuple[Path, ...]:
        windir = Path(os.environ.get("WINDIR", "C:\\Windows"))
        fonts_dir = windir / "Fonts"
        return (
            fonts_dir / "msyh.ttc",
            fonts_dir / "msyhbd.ttc",
            fonts_dir / "msyhui.ttc",
            fonts_dir / "segoeui.ttf",
        )
