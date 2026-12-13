"""Controller shortcut for the same local ship request as /ship. No input hooks or emulated keys."""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes as wt


class State(ctypes.Structure):
    """XINPUT_STATE including the four unused thumbstick axes."""
    _fields_ = [("packet", ctypes.c_uint32), ("buttons", ctypes.c_uint16),
                ("left", ctypes.c_uint8), ("right", ctypes.c_uint8), ("axes", ctypes.c_int16 * 4)]

    def chord(self) -> bool:
        # Back/View, left shoulder and right shoulder plus both analog triggers.
        return self.buttons & 0x0320 == 0x0320 and self.left > 30 and self.right > 30


class ShipShortcut:
    """Read the four local XInput slots. One request per press, only when Rift Apart has focus."""
    def __init__(self) -> None:
        self.get_state = None
        self.held = False
        self.retry = [0.0] * 4
        if sys.platform != "win32":
            return
        try:
            get_state = ctypes.WinDLL("xinput1_4").XInputGetState
            get_state.argtypes = [wt.DWORD, ctypes.POINTER(State)]
            get_state.restype = wt.DWORD
            self.get_state = get_state
        except (OSError, AttributeError):
            pass  # /ship remains available without XInput

    @staticmethod
    def focused() -> bool:
        user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        user.GetForegroundWindow.restype = wt.HWND
        user.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
        kernel.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        kernel.OpenProcess.restype = wt.HANDLE
        kernel.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
        kernel.CloseHandle.argtypes = [wt.HANDLE]
        pid = wt.DWORD()
        if not user.GetWindowThreadProcessId(user.GetForegroundWindow(), ctypes.byref(pid)):
            return False
        handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            path = ctypes.create_unicode_buffer(32768)
            size = wt.DWORD(len(path))
            return bool(kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
                        and path.value.rsplit("\\", 1)[-1].lower() == "riftapart.exe")
        finally:
            kernel.CloseHandle(handle)

    def pressed(self) -> bool:
        if self.get_state is None:
            return False
        now, down = time.monotonic(), False
        for i in range(4):
            if now < self.retry[i]:
                continue
            state = State()
            if self.get_state(i, ctypes.byref(state)) != 0:
                self.retry[i] = now + 2  # probing an empty slot is comparatively slow
            elif state.chord():
                down = True
        first, self.held = down and not self.held, down
        return first and self.focused()
