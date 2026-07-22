"""Emulate keyboard presses through Windows SendInput (scan codes).

Scan codes are used instead of virtual codes because games using DirectInput or
Raw Input read scan codes and ignore virtual key presses.
"""

from __future__ import annotations

import ctypes
import threading
from collections import Counter
from ctypes import wintypes

from .keynames import EXTENDED_VK, VK_BY_NAME

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
MAPVK_VK_TO_VSC = 0


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", wintypes.WPARAM),
    ]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", wintypes.WPARAM),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT


def _send(vk: int, up: bool) -> None:
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    flags = KEYEVENTF_SCANCODE
    if vk in EXTENDED_VK:
        flags |= KEYEVENTF_EXTENDEDKEY
    if up:
        flags |= KEYEVENTF_KEYUP
    if scan == 0:  # No scan code: send the virtual key code as-is.
        flags = KEYEVENTF_KEYUP if up else 0
    inp = _INPUT(type=INPUT_KEYBOARD)
    inp.ki = _KEYBDINPUT(wVk=0 if scan else vk, wScan=scan, dwFlags=flags,
                         time=0, dwExtraInfo=0)
    if user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT)) != 1:
        raise ctypes.WinError(ctypes.get_last_error())


class KeyController:
    """Keep hold counters so the same key used by two mappings is released
    only after the last note is released."""

    def __init__(self, tap_duration: float = 0.04) -> None:
        self._held: Counter[str] = Counter()
        self._lock = threading.RLock()
        self._timers: set[threading.Timer] = set()
        self.tap_duration = tap_duration

    def down(self, keys: list[str]) -> None:
        with self._lock:
            for key in keys:
                vk = VK_BY_NAME.get(key)
                if vk is None:
                    continue
                if self._held[key] == 0:
                    _send(vk, up=False)
                self._held[key] += 1

    def up(self, keys: list[str]) -> None:
        with self._lock:
            for key in reversed(keys):
                vk = VK_BY_NAME.get(key)
                if vk is None or self._held[key] == 0:
                    continue
                self._held[key] -= 1
                if self._held[key] == 0:
                    del self._held[key]
                    _send(vk, up=True)

    def tap(self, keys: list[str]) -> None:
        """Short press: down now, up after tap_duration."""
        self.down(keys)
        timer = threading.Timer(self.tap_duration, self._finish_tap, args=(keys,))
        timer.daemon = True
        with self._lock:
            self._timers.add(timer)
        timer.start()

    def _finish_tap(self, keys: list[str]) -> None:
        try:
            self.up(keys)
        finally:
            with self._lock:
                self._timers = {t for t in self._timers if t.is_alive()}

    def release_all(self) -> None:
        """Emergency release of all held keys."""
        with self._lock:
            for timer in self._timers:
                timer.cancel()
            self._timers.clear()
            for key in list(self._held):
                vk = VK_BY_NAME.get(key)
                if vk is not None:
                    try:
                        _send(vk, up=True)
                    except OSError:
                        pass
            self._held.clear()

    def held_keys(self) -> list[str]:
        with self._lock:
            return sorted(self._held)