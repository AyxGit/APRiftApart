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


class JoyCaps(ctypes.Structure):
    """JOYCAPSW. The generic Windows joystick name does not identify a DualSense."""
    _fields_ = [("vendor", wt.WORD), ("product", wt.WORD), ("name", wt.WCHAR * 32),
                ("limits", wt.UINT * 19), ("registry", wt.WCHAR * 32), ("driver", wt.WCHAR * 260)]


class JoyInfo(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("flags", wt.DWORD), ("axes", wt.DWORD * 6),
                ("buttons", wt.DWORD), ("other", wt.DWORD * 4)]


class ShipShortcut:
    """Poll XInput and native USB DualSense pads. One request per press with the game focused."""
    def __init__(self) -> None:
        self.get_state = None
        self.held = False
        self.retry = [0.0] * 4
        self.winmm = None
        self.sony_slots: list[int] = []
        self.next_scan = 0.0
        if sys.platform != "win32":
            return
        try:
            get_state = ctypes.WinDLL("xinput1_4").XInputGetState
            get_state.argtypes = [wt.DWORD, ctypes.POINTER(State)]
            get_state.restype = wt.DWORD
            self.get_state = get_state
        except (OSError, AttributeError):
            pass
        try:
            winmm = ctypes.WinDLL("winmm")
            winmm.joyGetDevCapsW.argtypes = [ctypes.c_size_t, ctypes.POINTER(JoyCaps), wt.UINT]
            winmm.joyGetPosEx.argtypes = [wt.UINT, ctypes.POINTER(JoyInfo)]
            self.winmm = winmm
        except (OSError, AttributeError):
            pass  # /ship remains available without a supported controller

    @property
    def available(self) -> bool:
        return self.get_state is not None or self.winmm is not None

    def dualsense_down(self, now: float) -> bool:
        if self.winmm is None:
            return False
        if now >= self.next_scan:
            self.next_scan = now + 2
            self.sony_slots.clear()
            for i in range(self.winmm.joyGetNumDevs()):
                caps = JoyCaps()
                if self.winmm.joyGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps)) == 0 and (
                        caps.vendor, caps.product) == (0x054C, 0x0CE6):
                    self.sony_slots.append(i)
        for i in self.sony_slots:
            info = JoyInfo(ctypes.sizeof(JoyInfo), 0x80)  # JOY_RETURNBUTTONS
            if self.winmm.joyGetPosEx(i, ctypes.byref(info)) == 0:
                # Native DualSense reports L1/R1/L2/R2/Create as buttons 5 through 9.
                if info.buttons & 0x1F0 == 0x1F0:
                    return True
        return False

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
        now = time.monotonic()
        down = self.dualsense_down(now)
        for i in range(4):
            if self.get_state is None or now < self.retry[i]:
                continue
            state = State()
            if self.get_state(i, ctypes.byref(state)) != 0:
                self.retry[i] = now + 2  # probing an empty slot is comparatively slow
            elif state.chord():
                down = True
        first, self.held = down and not self.held, down
        return first and self.focused()
