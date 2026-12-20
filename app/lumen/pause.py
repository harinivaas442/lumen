"""Quick pause: Ctrl+Shift+Win+F switches face unlock off until you turn it on
again inside the Lumen app by typing your Windows password.

A small flag file in %ProgramData%\\Lumen tells the sign-in screen module (and the
scanner) not to offer face unlock while it exists.
"""
from __future__ import annotations

import sys
from pathlib import Path

from . import winapi
from .config import _programdata, data_dir

HOTKEY_TEXT = "Ctrl + Shift + Win + F"


def flag_path() -> Path:
    base = _programdata() if sys.platform == "win32" else data_dir()
    base.mkdir(parents=True, exist_ok=True)
    return base / "paused.flag"


def is_paused() -> bool:
    return flag_path().exists()


def pause() -> None:
    flag_path().write_text("paused by hotkey\n", "utf-8")


def resume(password: str, domain: str | None = None, user: str | None = None) -> bool:
    """Turn face unlock back on, but only if the Windows password is right."""
    if not password:
        return False
    if domain is None or user is None:
        domain, user = winapi.current_user()
    if not winapi.verify_password(domain, user, password):
        return False
    try:
        flag_path().unlink()
    except FileNotFoundError:
        pass
    return True
