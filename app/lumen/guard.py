"""Crash safeguard (Python side).

The lock-screen module switches itself off after 2 crashes by creating
%ProgramData%\\Lumen\\guard\\disabled.flag. This module lets the app show that
and turn it back on.
"""
from __future__ import annotations

import glob
import os
from pathlib import Path


def guard_dir() -> Path:
    base = os.environ.get("LUMEN_GUARD_DIR")
    if base:
        return Path(base)
    return Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Lumen" / "guard"


def is_disabled() -> bool:
    return (guard_dir() / "disabled.flag").exists()


def crash_count() -> int:
    try:
        return int((guard_dir() / "crashes.txt").read_text().strip() or 0)
    except (OSError, ValueError):
        return 0


def reenable() -> bool:
    """Turn the lock-screen module back on. Returns True if it worked."""
    d = guard_dir()
    ok = True
    for name in ["disabled.flag", "crashes.txt"] + \
            [Path(p).name for p in glob.glob(str(d / "pending-*.txt"))]:
        try:
            (d / name).unlink(missing_ok=True)
        except OSError:
            ok = False
    return ok
