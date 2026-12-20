"""Background helper that listens for Ctrl+Shift+Win+F and pauses face unlock."""
from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes

from . import pause
from .agent import log

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 1, 2, 4, 8, 0x4000
WM_HOTKEY = 0x0312


def _notify() -> None:
    ctypes.windll.user32.MessageBeep(0x30)
    # 0x40 info icon, 0x40000 topmost. Runs in its own thread so it never blocks.
    ctypes.windll.user32.MessageBoxW(
        None,
        "Lumen face unlock is paused.\n\nOpen Lumen and type your Windows "
        "password to turn it back on.",
        "Lumen", 0x40 | 0x40000)


def run_hotkey() -> int:
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    kernel32.CreateMutexW(None, False, "Local\\LumenHotkey")
    if kernel32.GetLastError() == 183:      # already running
        return 0
    if not user32.RegisterHotKey(None, 1, MOD_CONTROL | MOD_SHIFT | MOD_WIN | MOD_NOREPEAT,
                                 ord("F")):
        log("hotkey: could not register (another app uses it?)")
        return 1
    log("hotkey: listening for " + pause.HOTKEY_TEXT)
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == WM_HOTKEY:
            pause.pause()
            log("hotkey: face unlock paused")
            threading.Thread(target=_notify, daemon=True).start()
    return 0
