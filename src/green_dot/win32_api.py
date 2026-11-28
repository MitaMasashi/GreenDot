"""Low-level Win32 API wrappers using ctypes."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import time

logger = logging.getLogger(__name__)

# Win32 constants
ERROR_ALREADY_EXISTS = 183

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001

VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
VK_MBUTTON = 0x04

SM_XVIRTUALSCREEN = 76
SM_CXVIRTUALSCREEN = 78

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

ULONG_PTR = ctypes.c_size_t


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("dwTime", wintypes.DWORD),
    ]


class POINT(ctypes.Structure):
    _fields_ = [
        ("x", wintypes.LONG),
        ("y", wintypes.LONG),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("_union",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("_union", _INPUT_UNION),
    ]


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32 = ctypes.WinDLL("user32", use_last_error=True)

# kernel32 signatures
_kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.CreateMutexW.restype = wintypes.HANDLE

_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL

_kernel32.GetTickCount64.argtypes = []
_kernel32.GetTickCount64.restype = ctypes.c_uint64

_kernel32.SetThreadExecutionState.argtypes = [wintypes.DWORD]
_kernel32.SetThreadExecutionState.restype = wintypes.DWORD

# user32 signatures
_user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
_user32.GetLastInputInfo.restype = wintypes.BOOL

_user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
_user32.GetAsyncKeyState.restype = ctypes.c_short

_user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
_user32.GetCursorPos.restype = wintypes.BOOL

_user32.GetSystemMetrics.argtypes = [ctypes.c_int]
_user32.GetSystemMetrics.restype = ctypes.c_int

_user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
_user32.SendInput.restype = wintypes.UINT


def calc_elapsed_ms(now_tick_ms: int, last_input_ms: int) -> int:
    """Compute elapsed ms with 32-bit unsigned wraparound handling."""
    return ((now_tick_ms & 0xFFFFFFFF) - (last_input_ms & 0xFFFFFFFF)) & 0xFFFFFFFF


def acquire_single_instance_mutex(name: str) -> int | None:
    """Acquire a named mutex. Return handle on success, or None if already exists."""
    ctypes.set_last_error(0)
    handle = _kernel32.CreateMutexW(None, False, name)
    if not handle:
        err = ctypes.get_last_error()
        logger.error("CreateMutexW failed with error code %d", err)
        return None

    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        _kernel32.CloseHandle(handle)
        return None

    return int(handle)


def release_mutex(handle: int | None) -> None:
    """Release a previously acquired mutex handle."""
    if handle:
        _kernel32.CloseHandle(wintypes.HANDLE(handle))


def get_idle_seconds() -> float:
    """Return elapsed seconds since last keyboard/mouse input."""
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not _user32.GetLastInputInfo(ctypes.byref(info)):
        err = ctypes.get_last_error()
        logger.warning("GetLastInputInfo failed with error code %d", err)
        return 0.0

    now_ms = _kernel32.GetTickCount64()
    elapsed_ms = calc_elapsed_ms(now_ms, info.dwTime)
    return elapsed_ms / 1000.0


def is_mouse_button_pressed() -> bool:
    """Return True if left, right, or middle mouse button is currently pressed."""
    for vk in (VK_LBUTTON, VK_RBUTTON, VK_MBUTTON):
        if _user32.GetAsyncKeyState(vk) & 0x8000:
            return True
    return False


def _send_relative_mouse_move(dx: int, dy: int) -> bool:
    inp = INPUT(
        type=INPUT_MOUSE,
        mi=MOUSEINPUT(
            dx=dx,
            dy=dy,
            mouseData=0,
            dwFlags=MOUSEEVENTF_MOVE,
            time=0,
            dwExtraInfo=0,
        ),
    )
    sent = _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
    return sent == 1


def jiggle_mouse(delay_sec: float = 0.01) -> bool:
    """Move mouse cursor by +-1px and immediately return to original position."""
    dx = 1
    pt = POINT()
    if _user32.GetCursorPos(ctypes.byref(pt)):
        v_left = _user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
        v_width = _user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
        if v_width > 0 and pt.x >= (v_left + v_width - 1):
            dx = -1

    if not _send_relative_mouse_move(dx, 0):
        return False

    if delay_sec > 0:
        time.sleep(delay_sec)

    return _send_relative_mouse_move(-dx, 0)


def set_prevent_sleep(enabled: bool) -> bool:
    """Enable or disable system sleep and display-off prevention for current thread."""
    if enabled:
        flags = ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
    else:
        flags = ES_CONTINUOUS

    result = _kernel32.SetThreadExecutionState(flags)
    if result == 0:
        err = ctypes.get_last_error()
        logger.warning("SetThreadExecutionState(0x%08X) failed with error code %d", flags, err)
        return False
    return True
