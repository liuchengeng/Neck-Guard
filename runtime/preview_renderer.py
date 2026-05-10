from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from runtime.guidance import GuidanceHint
from vision.posture_monitor import FrameAnalysis, FrontMetrics, SideMetrics

if TYPE_CHECKING:
    from runtime.monitoring_session import SessionSnapshot

WINDOW_NAME = "NeckGuard 预览"

CANVAS_PADDING = 24
HEADER_HEIGHT = 96
FRAME_WIDTH = 620
FRAME_HEIGHT = 350
CARD_HEIGHT = 468
CARD_GAP = 20
GUIDANCE_HEIGHT = 196
CANVAS_WIDTH = CANVAS_PADDING * 2 + FRAME_WIDTH * 2 + CARD_GAP
CANVAS_HEIGHT = CANVAS_PADDING * 3 + HEADER_HEIGHT + CARD_HEIGHT + GUIDANCE_HEIGHT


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
        self._draw_stream_cards(canvas, draw, streams)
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

        draw.text(
            (CANVAS_PADDING + 24, CANVAS_PADDING + 18),
            "NeckGuard 姿势教练",
            font=self._fonts["title"],
            fill="#F5F7FA",
        )
        draw.text(
            (CANVAS_PADDING + 28, CANVAS_PADDING + 60),
            f"{self._mode_title(snapshot.mode)}  |  {snapshot.status_message}",
            font=self._fonts["body"],
            fill="#F5F7FA",
        )

        right_lines = [
            f"前视：{'在线' if snapshot.front_online else '离线'}",
            f"侧视：{'在线' if snapshot.side_online else '离线'}",
            f"双摄：{'就绪' if snapshot.all_streams_online else '等待'}",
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

    def _draw_stream_cards(
        self,
        canvas: Image.Image,
        draw: ImageDraw.ImageDraw,
        streams: list[PreviewStreamState],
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

            title = "前视画面" if stream.role == "front" else "侧视画面"
            draw.text((x1 + 18, y1 + 14), title, font=self._fonts["header"], fill="#F5F7FA")

            status_text, status_fill = self._stream_status(stream)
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
            self._draw_stream_summary(draw, stream, x1 + 18, y1 + 420, x2 - 18)

    def _draw_stream_summary(
        self,
        draw: ImageDraw.ImageDraw,
        stream: PreviewStreamState,
        x: int,
        y: int,
        max_x: int,
    ) -> None:
        analysis = stream.analysis
        if not stream.online:
            draw.text((x, y), "等待摄像头信号。", font=self._fonts["body"], fill="#F0B429")
            return

        if analysis is None:
            draw.text((x, y), "正在分析关键点…", font=self._fonts["body"], fill="#9DB2BF")
            return

        if not analysis.calibration_ready:
            self._draw_wrapped_text(
                draw,
                f"等待关键点：{analysis.readiness_reason}",
                (x, y),
                max_width=max_x - x,
                font=self._fonts["small"],
                fill="#F0B429",
                line_spacing=4,
            )
            return

        if isinstance(analysis.metrics, FrontMetrics):
            lines = [
                f"头歪 {self._fmt_deg(analysis.metrics.head_tilt_deg)}   高低肩 {self._fmt_deg(analysis.metrics.shoulder_slope_deg)}",
                f"头偏移 {self._fmt_ratio(analysis.metrics.head_lateral_shift_ratio)}   肩颈紧张 {self._fmt_ratio(analysis.metrics.shoulder_raise_ratio)}",
            ]
        elif isinstance(analysis.metrics, SideMetrics):
            lines = [
                f"头前伸 {self._fmt_deg(analysis.metrics.craniovertebral_angle_deg)}   低头 {self._fmt_deg(analysis.metrics.head_pitch_deg)}",
                f"下巴前探 {self._fmt_ratio(analysis.metrics.chin_forward_ratio)}   身体前倾 {self._fmt_deg(analysis.metrics.trunk_forward_deg)}",
            ]
        else:
            lines = ["指标暂不可用"]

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

        fill = {
            "normal": "#173B2B",
            "warning": "#6A4A14",
            "alert": "#6B2121",
        }.get(snapshot.guidance_level, "#173B2B")
        draw.rounded_rectangle((x1, y1, x2, y2), radius=26, fill=fill)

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
            f"当前重点：{primary.title}",
            font=self._fonts["header"],
            fill="#FDFDFD",
        )

        line_y = y1 + 58
        for line in (
            f"当前问题：{primary.current_problem}",
            f"现在怎么调：{primary.action_instruction}",
            f"恢复标准：{primary.done_check}",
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
                f"次要问题：{snapshot.secondary_guidance.title}。"
                f"{snapshot.secondary_guidance.short_action}。"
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
            f"来源视角：{primary.source_view}",
            font=self._fonts["small"],
            fill="#D7E4EA",
        )

    def _frame_image(self, stream: PreviewStreamState) -> Image.Image:
        width = FRAME_WIDTH - 32
        if stream.frame is None:
            placeholder = Image.new("RGB", (width, FRAME_HEIGHT), "#10151D")
            draw = ImageDraw.Draw(placeholder)
            draw.text((24, 28), "无画面", font=self._fonts["header"], fill="#F5F7FA")
            draw.text((24, 66), "请检查摄像头连接。", font=self._fonts["body"], fill="#9DB2BF")
            return placeholder

        resized = cv2.resize(stream.frame, (width, FRAME_HEIGHT), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        return Image.fromarray(rgb)

    def _stream_status(self, stream: PreviewStreamState) -> tuple[str, str]:
        if not stream.online:
            return "离线", "#5A2A2A"
        if stream.analysis is None:
            return "分析中", "#355C7D"
        if stream.analysis.calibration_ready:
            return "已就绪", "#23663F"
        return "等待关键点", "#7A5A18"

    def _idle_guidance(self, snapshot: "SessionSnapshot") -> tuple[str, str, str]:
        if snapshot.mode == "waiting_cameras":
            return (
                "等待双摄连接",
                "请保持前视和侧视两路摄像头都在线，系统才能开始姿势监测。",
                "建议先检查侧视机位是否仍然对准耳朵到肩膀区域。",
            )
        if snapshot.mode == "awaiting_calibration":
            return (
                "先做一次端正姿势标定",
                "坐到你认为自然、放松、端正的位置，然后从托盘里点击“开始标定”。",
                "标定完成后，系统才会依据你的基线提醒。",
            )
        if snapshot.mode == "arming":
            return (
                "准备标定中",
                "保持端正坐姿，等待前视和侧视都稳定识别到关键点。",
                "两路都稳定后会自动进入正式标定。",
            )
        if snapshot.mode == "calibrating":
            return (
                "标定中，请保持端正",
                "保持自然端正姿势，不要大幅转头、低头或者耸肩，直到标定结束。",
                "标定成功后会自动进入监测状态。",
            )
        if snapshot.mode == "paused":
            return (
                "监测已暂停",
                "当前不会触发姿势提醒。你可以从托盘菜单中继续监测。",
                "恢复后将沿用当前基线。",
            )
        return (
            "已回到较稳姿势",
            "姿势暂时比较稳定，继续保持肩膀放松、下巴微收、身体坐回中线。",
            "如果出现轻微偏姿，底部会先给出无声调整建议。",
        )

    @staticmethod
    def _mode_title(mode: str) -> str:
        return {
            "waiting_cameras": "等待双摄",
            "awaiting_calibration": "等待标定",
            "arming": "准备标定",
            "calibrating": "标定中",
            "monitoring": "监测中",
            "alerting": "提醒中",
            "paused": "已暂停",
        }.get(mode, mode)

    @staticmethod
    def _fmt_deg(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.1f}°"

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
        line_height = self._text_size(draw, "示例文本", font)[1]
        current = ""
        lines: list[str] = []

        for char in text:
            candidate = current + char
            if current and self._text_size(draw, candidate, font)[0] > max_width:
                lines.append(current)
                current = char
            else:
                current = candidate
        if current:
            lines.append(current)

        for index, line in enumerate(lines):
            draw.text((x, y + index * (line_height + line_spacing)), line, font=font, fill=fill)
        return y + len(lines) * (line_height + line_spacing)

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
