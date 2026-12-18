"""Thin Windows helpers (DPAPI, password check, autostart, named pipe).

Everything is import-safe on non-Windows so the UI and the face engine can be
developed and tested on any OS. The Windows-only calls raise RuntimeError.
"""
from __future__ import annotations

import ctypes
import getpass
import os
import sys

IS_WIN = sys.platform == "win32"


def _need_win() -> None:
    if not IS_WIN:
        raise RuntimeError("This feature only works on Windows.")


# ---------------------------------------------------------------- identity
def current_user() -> tuple[str, str]:
    """Return (domain, username) of the signed-in user."""
    user = os.environ.get("USERNAME") or getpass.getuser()
    domain = os.environ.get("USERDOMAIN") or os.environ.get("COMPUTERNAME") or "."
    return domain, user


def current_user_sid() -> str:
    """Return the signed-in user's SID for Credential Provider account matching."""
    _need_win()
    import win32api
    import win32con
    import win32security

    token = win32security.OpenProcessToken(
        win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    try:
        sid = win32security.GetTokenInformation(
            token, win32security.TokenUser)[0]
        return win32security.ConvertSidToStringSid(sid)
    finally:
        win32api.CloseHandle(token)


def set_credential_provider_enabled(enabled: bool) -> None:
    """Mark this user profile for the per-account Lumen sign-in tile."""
    _need_win()
    import winreg

    path = r"Software\Lumen"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as key:
        if enabled:
            winreg.SetValueEx(key, "FaceUnlockEnabled", 0, winreg.REG_DWORD, 1)
        else:
            try:
                winreg.DeleteValue(key, "FaceUnlockEnabled")
            except FileNotFoundError:
                pass


# ------------------------------------------------------------------- DPAPI
if IS_WIN:
    from ctypes import wintypes

    class _BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    _crypt32 = ctypes.windll.crypt32
    _kernel32 = ctypes.windll.kernel32
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]


def _blob(data: bytes):
    buf = ctypes.create_string_buffer(data, len(data))
    return _BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def dpapi_protect(data: bytes) -> bytes:
    """Encrypt for the current Windows user (only this user on this PC)."""
    if not IS_WIN:  # dev fallback so tests run on Linux (NOT secure)
        return b"DEV0" + data[::-1]
    inb, _keep = _blob(data)
    out = _BLOB()
    if not _crypt32.CryptProtectData(ctypes.byref(inb), "Lumen", None, None, None, 0,
                                     ctypes.byref(out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        _kernel32.LocalFree(out.pbData)


def dpapi_unprotect(data: bytes) -> bytes:
    if not IS_WIN:
        if not data.startswith(b"DEV0"):
            raise ValueError("bad blob")
        return data[4:][::-1]
    inb, _keep = _blob(data)
    out = _BLOB()
    if not _crypt32.CryptUnprotectData(ctypes.byref(inb), None, None, None, None, 0,
                                       ctypes.byref(out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        _kernel32.LocalFree(out.pbData)


# --------------------------------------------------------- password check
def verify_password(domain: str, user: str, password: str) -> bool:
    """True if Windows accepts this username/password (so we never store a
    wrong one and lock the user into a failing unlock loop)."""
    _need_win()
    token = ctypes.c_void_p()
    LOGON32_LOGON_INTERACTIVE = 2
    LOGON32_PROVIDER_DEFAULT = 0
    ok = ctypes.windll.advapi32.LogonUserW(
        user, domain, password, LOGON32_LOGON_INTERACTIVE,
        LOGON32_PROVIDER_DEFAULT, ctypes.byref(token))
    if ok:
        ctypes.windll.kernel32.CloseHandle(token)
        return True
    return False


# --------------------------------------------------------------- autostart
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_autostart(enabled: bool, command: str) -> None:
    _need_win()
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
        if enabled:
            winreg.SetValueEx(k, "Lumen", 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(k, "Lumen")
            except FileNotFoundError:
                pass


def agent_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --agent'
    return f'"{sys.executable}" -m lumen --agent'
