from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from runtime.ui_theme import (
    ACTION,
    ACTION_TEXT,
    ACTIVE,
    ALERT,
    BORDER,
    BORDER_STRONG,
    CANVAS,
    INACTIVE,
    STABLE,
    SURFACE,
    SURFACE_ACTIVE,
    SURFACE_ELEVATED,
    TEXT,
    TEXT_BODY,
    TEXT_MUTED,
    WARNING,
    pillow_font,
)
from vision.posture_monitor import FrameAnalysis, FrontMetrics, SideMetrics

if TYPE_CHECKING:
    from runtime.monitoring_session import SessionSnapshot

WINDOW_NAME = "NeckGuard Preview"

CANVAS_WIDTH = 1440
CANVAS_HEIGHT = 900
CANVAS_PADDING = 32
CANVAS_PADDING_TOP = 28
CANVAS_PADDING_BOTTOM = 30
HEADER_HEIGHT = 78
FRAME_WIDTH = 681
FRAME_HEIGHT = 486
CARD_HEIGHT = 610
CARD_GAP = 14
GUIDANCE_HEIGHT = 118
STREAM_HEADER_HEIGHT = 54
ACTION_BUTTON_WIDTH = 190
ACTION_BUTTON_HEIGHT = 46
HEADER_BOTTOM = CANVAS_PADDING_TOP + HEADER_HEIGHT
WORKSPACE_TOP = HEADER_BOTTOM + 18
ACTION_BAR_TOP = WORKSPACE_TOP + CARD_HEIGHT + 18
CALIBRATION_BUTTON_BOUNDS = (
    CANVAS_WIDTH - CANVAS_PADDING - 20 - ACTION_BUTTON_WIDTH,
    ACTION_BAR_TOP + (GUIDANCE_HEIGHT - ACTION_BUTTON_HEIGHT) // 2,
    CANVAS_WIDTH - CANVAS_PADDING - 20,
    ACTION_BAR_TOP + (GUIDANCE_HEIGHT + ACTION_BUTTON_HEIGHT) // 2,
)
HEADER_TEXT_X = CANVAS_PADDING
HEADER_TEXT_MAX_X = CANVAS_WIDTH - 410


@dataclass(frozen=True)
class PreviewStreamState:
    name: str
    role: str
    online: bool
    backend_name: str
    frame: np.ndarray | None
    analysis: FrameAnalysis | None


class PreviewRenderer:
    def __init__(self, *, display_scale: float = 1.0) -> None:
        self._display_scale = max(1.0, min(2.0, display_scale))
        self._fonts = {
            "title": pillow_font(28, bold=True),
            "header": pillow_font(19, bold=True),
            "body": pillow_font(14),
            "camera_title": pillow_font(15, bold=True),
            "label": pillow_font(14, bold=True),
            "small": pillow_font(13),
            "metric": pillow_font(15, bold=True),
        }

    @property
    def calibration_button_bounds(self) -> tuple[int, int, int, int]:
        return tuple(round(value * self._display_scale) for value in CALIBRATION_BUTTON_BOUNDS)

    def render(
        self,
        *,
        snapshot: "SessionSnapshot",
        streams: list[PreviewStreamState],
    ) -> np.ndarray:
        canvas = Image.new("RGB", (CANVAS_WIDTH, CANVAS_HEIGHT), CANVAS)
        draw = ImageDraw.Draw(canvas)

        self._draw_header(draw, snapshot)
        self._draw_stream_cards(
            canvas,
            draw,
            streams,
            calibration_gating=snapshot.mode in {"awaiting_calibration", "arming", "calibrating"},
        )
        self._draw_guidance_card(draw, snapshot)

        if self._display_scale > 1.0:
            scaled_size = (
                round(CANVAS_WIDTH * self._display_scale),
                round(CANVAS_HEIGHT * self._display_scale),
            )
            canvas = canvas.resize(scaled_size, Image.Resampling.LANCZOS)

        return cv2.cvtColor(np.array(canvas), cv2.COLOR_RGB2BGR)

    def _draw_header(self, draw: ImageDraw.ImageDraw, snapshot: "SessionSnapshot") -> None:
        title = self._fit_text(
            draw,
            "NeckGuard",
            self._fonts["title"],
            360,
        )
        draw.text(
            (HEADER_TEXT_X, 28),
            title,
            font=self._fonts["title"],
            fill=TEXT,
        )
        accent = self._mode_accent(snapshot)
        draw.ellipse((HEADER_TEXT_X, 71, HEADER_TEXT_X + 8, 79), fill=accent)
        status_text = self._fit_text(
            draw,
            self._mode_title(snapshot.mode),
            self._fonts["small"],
            HEADER_TEXT_MAX_X - HEADER_TEXT_X - 18,
        )
        draw.text(
            (HEADER_TEXT_X + 17, 65),
            status_text,
            font=self._fonts["small"],
            fill=TEXT_BODY,
        )

        if snapshot.all_streams_online:
            camera_health = "2 cameras online"
            camera_detail = (
                f"Front {snapshot.front_camera_index}  ·  Side {snapshot.side_camera_index}"
            )
        else:
            camera_health = (
                f"Front {'online' if snapshot.front_online else 'offline'}"
                f"  ·  Side {'online' if snapshot.side_online else 'offline'}"
            )
            camera_detail = ""
        health_width = self._text_size(draw, camera_health, self._fonts["small"])[0]
        detail_width = self._text_size(draw, camera_detail, self._fonts["small"])[0]
        detail_gap = 10 if camera_detail else 0
        health_x = CANVAS_WIDTH - CANVAS_PADDING - health_width - detail_gap - detail_width
        health_color = STABLE if snapshot.all_streams_online else WARNING
        draw.ellipse((health_x - 17, 55, health_x - 9, 63), fill=health_color)
        draw.text((health_x, 49), camera_health, font=self._fonts["small"], fill=TEXT_BODY)
        if camera_detail:
            draw.text(
                (health_x + health_width + detail_gap, 49),
                camera_detail,
                font=self._fonts["small"],
                fill=TEXT_MUTED,
            )
        draw.line((CANVAS_PADDING, HEADER_BOTTOM, CANVAS_WIDTH - CANVAS_PADDING, HEADER_BOTTOM), fill=BORDER)

    def _draw_calibration_button(
        self,
        draw: ImageDraw.ImageDraw,
        snapshot: "SessionSnapshot",
    ) -> None:
        x1, y1, x2, y2 = CALIBRATION_BUTTON_BOUNDS
        if not snapshot.all_streams_online:
            label = "Connect Both Cameras"
            fill = SURFACE_ACTIVE
            outline = BORDER
            text_fill = TEXT_MUTED
        elif snapshot.paused:
            label = "Resume to Calibrate"
            fill = SURFACE_ACTIVE
            outline = BORDER
            text_fill = TEXT_MUTED
        elif snapshot.mode in {"arming", "calibrating"}:
            label = "Calibrating..."
            fill = SURFACE_ACTIVE
            outline = BORDER_STRONG
            text_fill = TEXT_MUTED
        elif snapshot.mode in {"monitoring", "alerting"}:
            label = "Recalibrate"
            fill = ACTION
            outline = ACTION
            text_fill = ACTION_TEXT
        else:
            duration = f"{snapshot.calibration_duration_seconds:g}"
            label = f"Start {duration}s calibration"
            fill = ACTION
            outline = None
            text_fill = ACTION_TEXT

        draw.rounded_rectangle((x1, y1, x2, y2), radius=8, fill=fill, outline=outline, width=1)
        text_width, text_height = self._text_size(draw, label, self._fonts["label"])
        draw.text(
            (x1 + (x2 - x1 - text_width) / 2, y1 + (y2 - y1 - text_height) / 2 - 1),
            label,
            font=self._fonts["label"],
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
            y1 = WORKSPACE_TOP
            x2 = x1 + FRAME_WIDTH
            y2 = y1 + CARD_HEIGHT
            draw.rounded_rectangle(
                (x1, y1, x2, y2),
                radius=12,
                fill=SURFACE,
                outline=BORDER,
                width=1,
            )

            title = "Front view" if stream.role == "front" else "Side view"
            draw.text((x1 + 18, y1 + 16), title, font=self._fonts["camera_title"], fill=TEXT)
            title_width = self._text_size(draw, title, self._fonts["camera_title"])[0]
            backend = stream.backend_name.upper() if stream.backend_name else "NO BACKEND"
            draw.text((x1 + 27 + title_width, y1 + 17), backend, font=self._fonts["small"], fill=TEXT_MUTED)

            status_text, status_fill = self._stream_status(
                stream,
                calibration_gating=calibration_gating,
            )
            status_width = self._text_size(draw, status_text, self._fonts["small"])[0]
            status_x = x2 - 18 - status_width
            draw.ellipse((status_x - 16, y1 + 23, status_x - 8, y1 + 31), fill=status_fill)
            draw.text(
                (status_x, y1 + 18),
                status_text,
                font=self._fonts["small"],
                fill=TEXT_BODY,
            )

            frame_x = x1 + 1
            frame_y = y1 + STREAM_HEADER_HEIGHT
            canvas.paste(self._frame_image(stream), (frame_x, frame_y))
            draw.line((x1, frame_y, x2, frame_y), fill=BORDER)
            draw.line((x1, frame_y + FRAME_HEIGHT, x2, frame_y + FRAME_HEIGHT), fill=BORDER)
            self._draw_stream_summary(
                draw,
                stream,
                x1 + 18,
                frame_y + FRAME_HEIGHT + 12,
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
            draw.text((x, y), "Waiting for camera signal", font=self._fonts["metric"], fill=WARNING)
            return

        if analysis is None:
            draw.text((x, y), "Analyzing landmarks", font=self._fonts["metric"], fill=TEXT_MUTED)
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
                fill=WARNING,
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
                fill=WARNING,
                line_spacing=4,
            )
            return

        if isinstance(analysis.metrics, FrontMetrics):
            shoulders = (
                "Level"
                if analysis.calibration_ready
                else self._fmt_deg(analysis.metrics.shoulder_slope_deg)
            )
            framing = "Good" if analysis.calibration_ready else "Active"
            metrics = [
                ("Head tilt", self._fmt_deg(analysis.metrics.head_tilt_deg)),
                ("Shoulders", shoulders),
                ("Framing", framing),
            ]
        elif isinstance(analysis.metrics, SideMetrics):
            framing = "Good" if analysis.calibration_ready else "Active"
            metrics = [
                ("Forward head", self._fmt_deg(analysis.metrics.craniovertebral_angle_deg)),
                ("Head pitch", self._fmt_deg(analysis.metrics.head_pitch_deg)),
                ("Framing", framing),
            ]
        else:
            metrics = [("Metrics", "Unavailable")]

        column_width = 144
        for index, (label, value) in enumerate(metrics):
            metric_x = x + index * column_width
            draw.text(
                (metric_x, y),
                label.upper(),
                font=self._fonts["small"],
                fill=TEXT_MUTED,
            )
            draw.text(
                (metric_x, y + 23),
                value,
                font=self._fonts["metric"],
                fill=TEXT_BODY,
            )

    def _draw_guidance_card(self, draw: ImageDraw.ImageDraw, snapshot: "SessionSnapshot") -> None:
        x1 = CANVAS_PADDING
        y1 = ACTION_BAR_TOP
        x2 = CANVAS_WIDTH - CANVAS_PADDING
        y2 = CANVAS_HEIGHT - CANVAS_PADDING_BOTTOM

        accent = self._guidance_accent(snapshot)
        draw.rounded_rectangle(
            (x1, y1, x2, y2),
            radius=12,
            fill=SURFACE,
            outline=BORDER,
            width=1,
        )
        draw.rounded_rectangle((x1, y1 + 18, x1 + 4, y2 - 18), radius=2, fill=accent)

        label: str
        title: str
        body: str
        if snapshot.break_state in {"due", "active"}:
            label = "MICRO BREAK"
            title = self._break_title(snapshot)
            body = "Relax your shoulders, tuck your chin lightly, then look into the distance."
        elif snapshot.primary_guidance is None:
            title, body, _ = self._idle_guidance(snapshot)
            label = self._guidance_label(snapshot)
        else:
            primary = snapshot.primary_guidance
            label = "ADJUST NOW" if snapshot.guidance_level == "alert" else "CHECK POSTURE"
            title = primary.title
            body = primary.action_instruction

        draw.text(
            (x1 + 24, y1 + 20),
            label,
            font=self._fonts["small"],
            fill=accent,
        )
        draw.text((x1 + 24, y1 + 43), title, font=self._fonts["header"], fill=TEXT)
        self._draw_wrapped_text(
            draw,
            body,
            (x1 + 24, y1 + 76),
            max_width=CALIBRATION_BUTTON_BOUNDS[0] - x1 - 56,
            font=self._fonts["body"],
            fill=TEXT_MUTED,
            line_spacing=4,
        )
        self._draw_calibration_button(draw, snapshot)
        self._draw_calibration_progress(draw, snapshot, x1=x1, y2=y2, x2=x2)

    def _draw_calibration_progress(
        self,
        draw: ImageDraw.ImageDraw,
        snapshot: "SessionSnapshot",
        *,
        x1: int,
        y2: int,
        x2: int,
    ) -> None:
        remaining = snapshot.calibration_seconds_remaining
        duration = snapshot.calibration_duration_seconds
        if snapshot.mode != "calibrating" or remaining is None or duration <= 0.0:
            return
        progress = max(0.0, min(1.0, 1.0 - remaining / duration))
        progress_x2 = round(x1 + (x2 - x1) * progress)
        if progress_x2 > x1:
            draw.rectangle((x1, y2 - 3, progress_x2, y2), fill=ACTIVE)

    @staticmethod
    def _mode_accent(snapshot: "SessionSnapshot") -> str:
        if snapshot.paused:
            return INACTIVE
        if not snapshot.all_streams_online or snapshot.mode == "waiting_cameras":
            return WARNING
        if snapshot.mode == "alerting":
            return ALERT
        return STABLE

    def _guidance_accent(self, snapshot: "SessionSnapshot") -> str:
        if snapshot.break_state in {"due", "active"}:
            return ACTIVE
        if snapshot.paused:
            return INACTIVE
        if not snapshot.all_streams_online or snapshot.mode == "waiting_cameras":
            return WARNING
        if snapshot.mode in {"awaiting_calibration", "arming", "calibrating"}:
            return ACTIVE
        return {
            "normal": STABLE,
            "warning": WARNING,
            "alert": ALERT,
        }.get(snapshot.guidance_level, INACTIVE)

    @staticmethod
    def _guidance_label(snapshot: "SessionSnapshot") -> str:
        if snapshot.mode in {"arming", "calibrating"}:
            return "CALIBRATION"
        if snapshot.mode == "paused":
            return "PAUSED"
        if snapshot.mode == "waiting_cameras":
            return "CAMERA SETUP"
        if snapshot.mode == "awaiting_calibration":
            return "NEXT STEP"
        return "MONITORING"

    @staticmethod
    def _break_title(snapshot: "SessionSnapshot") -> str:
        return f"Time for a {snapshot.break_duration_seconds}-second neck reset"

    def _frame_image(self, stream: PreviewStreamState) -> Image.Image:
        width = FRAME_WIDTH - 2
        if stream.frame is None:
            placeholder = Image.new("RGB", (width, FRAME_HEIGHT), SURFACE_ELEVATED)
            draw = ImageDraw.Draw(placeholder)
            label = "NO CAMERA SIGNAL" if not stream.online else "ANALYZING CAMERA"
            detail = "Check the camera connection." if not stream.online else "Waiting for posture landmarks."
            label_width = self._text_size(draw, label, self._fonts["label"])[0]
            detail_width = self._text_size(draw, detail, self._fonts["small"])[0]
            center_y = FRAME_HEIGHT // 2
            draw.text(((width - label_width) / 2, center_y - 24), label, font=self._fonts["label"], fill=TEXT_BODY)
            draw.text(((width - detail_width) / 2, center_y + 6), detail, font=self._fonts["small"], fill=TEXT_MUTED)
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
            return "Offline", WARNING
        if stream.analysis is None:
            return "Analyzing", ACTIVE
        analysis = stream.analysis
        if calibration_gating:
            if analysis.calibration_ready:
                return "Ready", STABLE
            if not analysis.missing_required_points:
                return "Adjust setup", WARNING
            return "Waiting for landmarks", WARNING
        if analysis.missing_required_points:
            return "Waiting for landmarks", WARNING
        if analysis.metrics is None:
            return "Analyzing", ACTIVE
        return "Ready", STABLE

    def _idle_guidance(self, snapshot: "SessionSnapshot") -> tuple[str, str, str]:
        if snapshot.mode == "waiting_cameras":
            if not snapshot.front_online and snapshot.side_online:
                return (
                    "Front camera is offline",
                    "Reconnect the front camera before calibration can start.",
                    "Open Settings to check that front and side use different camera indices.",
                )
            if snapshot.front_online and not snapshot.side_online:
                return (
                    "Side camera is offline",
                    "Reconnect the side camera before calibration can start.",
                    "Open Settings to check that front and side use different camera indices.",
                )
            return (
                "Waiting for both cameras",
                "Keep both the front and side cameras online before posture monitoring can start.",
                "Reconnect both cameras, then start calibration.",
            )
        if snapshot.mode == "awaiting_calibration":
            return (
                "Sit upright and look forward",
                "Keep both shoulders relaxed and hold your head naturally.",
                "After calibration, reminders are based on your personal baseline.",
            )
        if snapshot.mode == "arming":
            return (
                "Hold still and keep looking forward",
                "Both camera views must remain stable before calibration begins.",
                "Calibration starts automatically after both views stay ready.",
            )
        if snapshot.mode == "calibrating":
            if snapshot.calibration_seconds_remaining is not None:
                remaining = max(0, int(np.ceil(snapshot.calibration_seconds_remaining)))
                if "Return to the camera view" in snapshot.status_message:
                    body = f"Return to both camera views. {remaining} seconds remaining."
                else:
                    body = f"Both camera views are stable. {remaining} seconds remaining."
            else:
                body = "Keep a natural upright posture until calibration finishes."
            return (
                "Hold still and keep looking forward",
                body,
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
            "awaiting_calibration": "Ready to calibrate",
            "arming": "Preparing calibration",
            "calibrating": "Calibrating",
            "monitoring": "Monitoring",
            "alerting": "Alerting",
            "paused": "Paused",
        }.get(mode, mode)

    @staticmethod
    def _fmt_deg(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.1f}°"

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
