from __future__ import annotations

import ctypes
import logging
import os
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from ctypes import wintypes
from typing import TYPE_CHECKING

from PIL import Image, ImageDraw

from runtime.ui_theme import (
    ACTIVE,
    ALERT,
    BORDER,
    INACTIVE,
    STABLE,
    SURFACE_ELEVATED,
    TEXT,
    TEXT_MUTED,
    WARNING,
    pillow_font,
)

if TYPE_CHECKING:
    from runtime.monitoring_session import SessionSnapshot

LOGGER = logging.getLogger(__name__)

BADGE_SIZE = 96
BADGE_MARGIN_X = 28
BADGE_MARGIN_Y = 160
BADGE_RENDER_SCALE = 4
DEFAULT_DPI = 96
HIT_TEST_ALPHA = 1
TOPMOST_REFRESH_SECONDS = 0.5

STATUS_COLORS = {
    "stable": STABLE,
    "warning": WARNING,
    "alert": ALERT,
    "active": ACTIVE,
    "idle": INACTIVE,
}


@dataclass(frozen=True)
class OverlayStatus:
    state: str
    color: str
    label: str
    detail: str


def render_status_badge(status: OverlayStatus, *, size: int = BADGE_SIZE) -> Image.Image:
    scale = BADGE_RENDER_SCALE
    canvas_size = size * scale
    layout_scale = size / BADGE_SIZE
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))

    def px(value: float) -> int:
        return int(round(value * scale * layout_scale))

    def box(values: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
        return tuple(px(value) for value in values)

    draw = ImageDraw.Draw(image)
    status_color = _hex_to_rgb(status.color)
    surface_color = _hex_to_rgb(SURFACE_ELEVATED)
    border_color = _hex_to_rgb(BORDER)
    text_color = _hex_to_rgb(TEXT)
    muted_color = _hex_to_rgb(TEXT_MUTED)

    draw.rounded_rectangle(
        box((8, 8, 88, 88)),
        radius=px(14),
        fill=(*surface_color, 248),
        outline=(*border_color, 255),
        width=px(1),
    )
    draw.rounded_rectangle(box((24, 15, 72, 19)), radius=px(2), fill=(*status_color, 255))

    label_size = 18 if len(status.label) <= 3 else 14
    label_font = pillow_font(px(label_size), bold=True)
    detail_font = pillow_font(px(13))
    label = status.label.upper()
    detail = status.detail.upper()
    label_box = draw.textbbox((0, 0), label, font=label_font)
    detail_box = draw.textbbox((0, 0), detail, font=detail_font)
    label_width = label_box[2] - label_box[0]
    detail_width = detail_box[2] - detail_box[0]
    draw.text(
        ((canvas_size - label_width) / 2, px(31)),
        label,
        font=label_font,
        fill=(*text_color, 255),
    )
    draw.text(
        ((canvas_size - detail_width) / 2, px(61)),
        detail,
        font=detail_font,
        fill=(*muted_color, 255),
    )

    badge = image.resize((size, size), Image.Resampling.LANCZOS)
    return _add_hit_test_alpha(badge)


def badge_metrics_for_dpi(dpi: int) -> tuple[int, int, int]:
    scale = max(DEFAULT_DPI, dpi) / DEFAULT_DPI
    return (
        int(round(BADGE_SIZE * scale)),
        int(round(BADGE_MARGIN_X * scale)),
        int(round(BADGE_MARGIN_Y * scale)),
    )


def _add_hit_test_alpha(image: Image.Image) -> Image.Image:
    image = image.copy()
    pixels = image.load()
    for y in range(image.height):
        for x in range(image.width):
            red, green, blue, alpha = pixels[x, y]
            if alpha == 0:
                pixels[x, y] = (255, 255, 255, HIT_TEST_ALPHA)
    return image


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


class StatusOverlay:
    def __init__(self, *, on_open_preview: Callable[[], None]) -> None:
        self._on_open_preview = on_open_preview
        self._updates: queue.SimpleQueue[OverlayStatus | None] = queue.SimpleQueue()
        self._thread = threading.Thread(target=self._run_window, name="StatusOverlay", daemon=True)
        self._started = False
        self._win32: _Win32LayeredBadge | None = None

    def start(self) -> None:
        if os.name != "nt":
            LOGGER.warning("Status overlay disabled because layered windows require Windows")
            return
        if self._started:
            return
        self._started = True
        self._thread.start()

    def update(self, snapshot: "SessionSnapshot") -> None:
        if not self._started:
            return
        self._updates.put(status_from_snapshot(snapshot))

    def stop(self) -> None:
        if not self._started:
            return
        self._updates.put(None)
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def _run_window(self) -> None:
        try:
            overlay = _Win32LayeredBadge(
                updates=self._updates,
                on_open_preview=self._on_open_preview,
            )
            self._win32 = overlay
            overlay.run()
        except Exception:  # pragma: no cover - desktop window failures are environment-specific.
            LOGGER.exception("Status overlay failed")


class _Win32LayeredBadge:
    TIMER_ID = 1
    TIMER_MS = 100

    def __init__(
        self,
        *,
        updates: queue.SimpleQueue[OverlayStatus | None],
        on_open_preview: Callable[[], None],
    ) -> None:
        self._updates = updates
        self._on_open_preview = on_open_preview
        self._hwnd = wintypes.HWND()
        self._drag_offset: tuple[int, int] | None = None
        self._last_topmost_refresh = 0.0
        self._window_proc = WNDPROC(self._handle_message)
        self._class_name = f"NeckGuardStatusOverlay{os.getpid()}{threading.get_ident()}"
        self._badge_size = BADGE_SIZE

    def run(self) -> None:
        hinstance = kernel32.GetModuleHandleW(None)
        self._register_class(hinstance)

        screen_width = user32.GetSystemMetrics(SM_CXSCREEN)
        screen_height = user32.GetSystemMetrics(SM_CYSCREEN)
        self._badge_size, margin_x, margin_y = badge_metrics_for_dpi(_system_dpi())
        x = max(0, screen_width - self._badge_size - margin_x)
        y = max(0, screen_height - self._badge_size - margin_y)

        hwnd = user32.CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            self._class_name,
            "NeckGuard Status",
            WS_POPUP,
            x,
            y,
            self._badge_size,
            self._badge_size,
            None,
            None,
            hinstance,
            None,
        )
        if not hwnd:
            raise ctypes.WinError()
        self._hwnd = hwnd
        self._draw_status(OverlayStatus("idle", STATUS_COLORS["idle"], "NG", "waiting"))

        user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
        user32.SetWindowPos(
            hwnd,
            HWND_TOPMOST,
            x,
            y,
            self._badge_size,
            self._badge_size,
            SWP_NOACTIVATE | SWP_SHOWWINDOW,
        )
        user32.SetTimer(hwnd, self.TIMER_ID, self.TIMER_MS, None)

        message = MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))

        user32.UnregisterClassW(self._class_name, hinstance)

    def _register_class(self, hinstance: int) -> None:
        window_class = WNDCLASSEXW()
        window_class.cbSize = ctypes.sizeof(WNDCLASSEXW)
        window_class.style = CS_DBLCLKS
        window_class.lpfnWndProc = self._window_proc
        window_class.cbClsExtra = 0
        window_class.cbWndExtra = 0
        window_class.hInstance = hinstance
        window_class.hIcon = None
        window_class.hCursor = None
        window_class.hbrBackground = None
        window_class.lpszMenuName = None
        window_class.lpszClassName = self._class_name
        window_class.hIconSm = None
        if not user32.RegisterClassExW(ctypes.byref(window_class)):
            raise ctypes.WinError()

    def _handle_message(self, hwnd: int, message: int, wparam: int, lparam: int) -> int:
        if message == WM_NCHITTEST:
            return HTCAPTION
        if message == WM_TIMER:
            self._drain_updates()
            self._refresh_topmost_if_due()
            return 0
        if message == WM_NCLBUTTONDBLCLK:
            self._on_open_preview()
            return 0
        if message == WM_LBUTTONDOWN:
            self._begin_drag(hwnd)
            return 0
        if message == WM_MOUSEMOVE and self._drag_offset is not None:
            self._drag_to_cursor(hwnd)
            return 0
        if message == WM_LBUTTONUP:
            self._end_drag()
            return 0
        if message == WM_LBUTTONDBLCLK:
            self._on_open_preview()
            return 0
        if message == WM_CLOSE:
            user32.DestroyWindow(hwnd)
            return 0
        if message == WM_DESTROY:
            user32.KillTimer(hwnd, self.TIMER_ID)
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def _drain_updates(self) -> None:
        latest_status: OverlayStatus | None = None
        should_close = False
        while True:
            try:
                status = self._updates.get_nowait()
            except queue.Empty:
                break
            if status is None:
                should_close = True
                break
            latest_status = status
        if should_close:
            user32.DestroyWindow(self._hwnd)
            return
        if latest_status is not None:
            self._draw_status(latest_status)

    def _draw_status(self, status: OverlayStatus) -> None:
        image = render_status_badge(status, size=self._badge_size)
        _update_layered_window(self._hwnd, image)
        self._keep_topmost()

    def _begin_drag(self, hwnd: int) -> None:
        cursor = POINT()
        rect = RECT()
        user32.GetCursorPos(ctypes.byref(cursor))
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        self._drag_offset = (cursor.x - rect.left, cursor.y - rect.top)
        user32.SetCapture(hwnd)

    def _drag_to_cursor(self, hwnd: int) -> None:
        if self._drag_offset is None:
            return
        cursor = POINT()
        user32.GetCursorPos(ctypes.byref(cursor))
        user32.SetWindowPos(
            hwnd,
            HWND_TOPMOST,
            cursor.x - self._drag_offset[0],
            cursor.y - self._drag_offset[1],
            0,
            0,
            SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW,
        )

    def _end_drag(self) -> None:
        self._drag_offset = None
        user32.ReleaseCapture()

    def _refresh_topmost_if_due(self) -> None:
        now = time.monotonic()
        if now - self._last_topmost_refresh < TOPMOST_REFRESH_SECONDS:
            return
        self._last_topmost_refresh = now
        self._keep_topmost()

    def _keep_topmost(self) -> None:
        if not self._hwnd:
            return
        user32.SetWindowPos(
            self._hwnd,
            HWND_TOPMOST,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW,
        )


def _update_layered_window(hwnd: int, image: Image.Image) -> None:
    image = image.convert("RGBA")
    width, height = image.size
    bgra = _rgba_to_premultiplied_bgra(image)

    screen_dc = user32.GetDC(None)
    memory_dc = gdi32.CreateCompatibleDC(screen_dc)
    bits = ctypes.c_void_p()
    bitmap_info = BITMAPINFO()
    bitmap_info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bitmap_info.bmiHeader.biWidth = width
    bitmap_info.bmiHeader.biHeight = -height
    bitmap_info.bmiHeader.biPlanes = 1
    bitmap_info.bmiHeader.biBitCount = 32
    bitmap_info.bmiHeader.biCompression = BI_RGB
    bitmap_info.bmiHeader.biSizeImage = len(bgra)

    bitmap = gdi32.CreateDIBSection(
        screen_dc,
        ctypes.byref(bitmap_info),
        DIB_RGB_COLORS,
        ctypes.byref(bits),
        None,
        0,
    )
    if not bitmap:
        gdi32.DeleteDC(memory_dc)
        user32.ReleaseDC(None, screen_dc)
        raise ctypes.WinError()

    ctypes.memmove(bits, bgra, len(bgra))
    old_bitmap = gdi32.SelectObject(memory_dc, bitmap)

    rect = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    dst = POINT(rect.left, rect.top)
    source = POINT(0, 0)
    size = SIZE(width, height)
    blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
    ok = user32.UpdateLayeredWindow(
        hwnd,
        screen_dc,
        ctypes.byref(dst),
        ctypes.byref(size),
        memory_dc,
        ctypes.byref(source),
        0,
        ctypes.byref(blend),
        ULW_ALPHA,
    )

    gdi32.SelectObject(memory_dc, old_bitmap)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(memory_dc)
    user32.ReleaseDC(None, screen_dc)

    if not ok:
        raise ctypes.WinError()


def _rgba_to_premultiplied_bgra(image: Image.Image) -> bytes:
    output = bytearray()
    pixels = image.load()
    for y in range(image.height):
        for x in range(image.width):
            red, green, blue, alpha = pixels[x, y]
            output.extend(
                (
                    blue * alpha // 255,
                    green * alpha // 255,
                    red * alpha // 255,
                    alpha,
                )
            )
    return bytes(output)


def _loword_signed(value: int) -> int:
    value &= 0xFFFF
    return value - 0x10000 if value & 0x8000 else value


def _hiword_signed(value: int) -> int:
    value = (value >> 16) & 0xFFFF
    return value - 0x10000 if value & 0x8000 else value


def _system_dpi() -> int:
    if os.name != "nt":
        return DEFAULT_DPI
    try:
        return max(DEFAULT_DPI, int(user32.GetDpiForSystem()))
    except (AttributeError, OSError):
        return DEFAULT_DPI


def status_from_snapshot(snapshot: "SessionSnapshot") -> OverlayStatus:
    if snapshot.paused:
        return OverlayStatus("idle", STATUS_COLORS["idle"], "PAUSE", "paused")
    if not snapshot.all_streams_online:
        return OverlayStatus("warning", STATUS_COLORS["warning"], "WAIT", "camera")
    if snapshot.break_state in {"due", "active"}:
        return OverlayStatus("active", STATUS_COLORS["active"], "BREAK", "reset")
    if snapshot.mode in {"awaiting_calibration", "arming", "calibrating"}:
        return OverlayStatus("active", STATUS_COLORS["active"], "CAL", "hold")
    if snapshot.tray_state == "red" or snapshot.guidance_level == "alert":
        return OverlayStatus("alert", STATUS_COLORS["alert"], "ALERT", "adjust")
    if snapshot.guidance_level == "warning":
        return OverlayStatus("warning", STATUS_COLORS["warning"], "CHECK", "posture")
    if snapshot.mode == "monitoring":
        return OverlayStatus("stable", STATUS_COLORS["stable"], "OK", "stable")
    return OverlayStatus("idle", STATUS_COLORS["idle"], "NG", "ready")


if os.name == "nt":
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    kernel32 = ctypes.windll.kernel32

    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(
        LRESULT,
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    )

    class POINT(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    class SIZE(ctypes.Structure):
        _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]

    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", wintypes.LONG),
            ("top", wintypes.LONG),
            ("right", wintypes.LONG),
            ("bottom", wintypes.LONG),
        ]

    class MSG(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("message", wintypes.UINT),
            ("wParam", wintypes.WPARAM),
            ("lParam", wintypes.LPARAM),
            ("time", wintypes.DWORD),
            ("pt", POINT),
        ]

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("style", wintypes.UINT),
            ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
            ("hIconSm", wintypes.HICON),
        ]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    class RGBQUAD(ctypes.Structure):
        _fields_ = [
            ("rgbBlue", ctypes.c_byte),
            ("rgbGreen", ctypes.c_byte),
            ("rgbRed", ctypes.c_byte),
            ("rgbReserved", ctypes.c_byte),
        ]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", RGBQUAD * 1)]

    class BLENDFUNCTION(ctypes.Structure):
        _fields_ = [
            ("BlendOp", ctypes.c_byte),
            ("BlendFlags", ctypes.c_byte),
            ("SourceConstantAlpha", ctypes.c_byte),
            ("AlphaFormat", ctypes.c_byte),
        ]

    user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
    user32.RegisterClassExW.restype = wintypes.ATOM
    user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
    user32.UnregisterClassW.restype = wintypes.BOOL
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        wintypes.HMENU,
        wintypes.HINSTANCE,
        wintypes.LPVOID,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.GetMessageW.restype = ctypes.c_int
    user32.UpdateLayeredWindow.argtypes = [
        wintypes.HWND,
        wintypes.HDC,
        ctypes.POINTER(POINT),
        ctypes.POINTER(SIZE),
        wintypes.HDC,
        ctypes.POINTER(POINT),
        wintypes.COLORREF,
        ctypes.POINTER(BLENDFUNCTION),
        wintypes.DWORD,
    ]
    user32.UpdateLayeredWindow.restype = wintypes.BOOL
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateDIBSection.argtypes = [
        wintypes.HDC,
        ctypes.POINTER(BITMAPINFO),
        wintypes.UINT,
        ctypes.POINTER(ctypes.c_void_p),
        wintypes.HANDLE,
        wintypes.DWORD,
    ]
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.DeleteDC.restype = wintypes.BOOL

    CS_DBLCLKS = 0x0008
    WS_POPUP = 0x80000000
    WS_EX_LAYERED = 0x00080000
    WS_EX_TOPMOST = 0x00000008
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_NOACTIVATE = 0x08000000
    WM_TIMER = 0x0113
    WM_CLOSE = 0x0010
    WM_DESTROY = 0x0002
    WM_NCHITTEST = 0x0084
    WM_LBUTTONDOWN = 0x0201
    WM_LBUTTONUP = 0x0202
    WM_LBUTTONDBLCLK = 0x0203
    WM_NCLBUTTONDBLCLK = 0x00A3
    WM_MOUSEMOVE = 0x0200
    HTCAPTION = 2
    MK_LBUTTON = 0x0001
    SW_SHOWNOACTIVATE = 4
    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOACTIVATE = 0x0010
    SWP_SHOWWINDOW = 0x0040
    SM_CXSCREEN = 0
    SM_CYSCREEN = 1
    HWND_TOPMOST = -1
    IDC_ARROW = 32512
    ULW_ALPHA = 0x00000002
    AC_SRC_OVER = 0
    AC_SRC_ALPHA = 1
    BI_RGB = 0
    DIB_RGB_COLORS = 0
