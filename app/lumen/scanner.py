"""One-shot face scan used by the lock screen.

The lock-screen module (inside LogonUI, running as SYSTEM) starts

    scanner\\LumenScanner.exe

with its stdout connected to a pipe. This process opens the webcam, looks for the
owner and prints ONE reply (UTF-16LE text) to stdout:

    OK\n<user SID>\n<domain>\n<user>\n<password>
    FAIL\n<short reason shown on the tile>

Because it is started by the lock screen itself, it works before anyone has signed
in (cold boot, restart) - no background app is needed.
"""
from __future__ import annotations

import os
import threading
import traceback

from . import pause, winapi
from .agent import AuthService, log

WATCHDOG_SECONDS = 110      # the lock screen gives up a little later than this


def run_scan_once() -> int:
    def _watchdog() -> None:
        log("scan watchdog fired - exiting")
        try:
            winapi.write_stdout("FAIL\nFace scan took too long. Use your password."
                                .encode("utf-16-le"))
        finally:
            os._exit(2)

    if pause.is_paused():
        winapi.write_stdout("FAIL\nFace unlock is paused. Use your password."
                            .encode("utf-16-le"))
        return 0
    timer = threading.Timer(WATCHDOG_SECONDS, _watchdog)
    timer.daemon = True
    timer.start()
    try:
        reply = AuthService().handle_scan()
    except Exception:
        log("scan-once crashed:\n" + traceback.format_exc())
        reply = "FAIL\nFace scan hit a problem. Use your password."
    timer.cancel()
    winapi.write_stdout(reply.encode("utf-16-le"))
    return 0
