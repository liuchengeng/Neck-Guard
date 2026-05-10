from __future__ import annotations

import ctypes
import os

MUTEX_NAME = "NeckGuard_DailyUse_SingleInstance"
ERROR_ALREADY_EXISTS = 183
MB_OK = 0x00000000
MB_ICONINFORMATION = 0x00000040


class SingleInstanceGuard:
    def __init__(self, name: str = MUTEX_NAME) -> None:
        self.name = name
        self._handle: int | None = None

    def acquire(self) -> bool:
        if os.name != "nt":
            return True

        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        kernel32.CreateMutexW.restype = ctypes.c_void_p

        handle = kernel32.CreateMutexW(None, False, self.name)
        if not handle:
            raise OSError("Failed to create single-instance mutex.")

        self._handle = int(handle)
        last_error = kernel32.GetLastError()
        if last_error == ERROR_ALREADY_EXISTS:
            self.release()
            return False

        return True

    def release(self) -> None:
        if os.name != "nt" or self._handle is None:
            return

        kernel32 = ctypes.windll.kernel32
        kernel32.CloseHandle(ctypes.c_void_p(self._handle))
        self._handle = None

    @staticmethod
    def notify_already_running() -> None:
        if os.name != "nt":
            return

        user32 = ctypes.windll.user32
        user32.MessageBoxW(
            None,
            "NeckGuard is already running in the system tray.",
            "NeckGuard",
            MB_OK | MB_ICONINFORMATION,
        )
