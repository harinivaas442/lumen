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
    """Switch the lock-screen tile on/off for the signed-in Windows account.

    A marker file %ProgramData%\\Lumen\\users\\<SID>.enabled is what the lock
    screen module looks for (it can read it before any user has signed in)."""
    from .config import users_dir
    sid = current_user_sid()
    marker = users_dir() / f"{sid}.enabled"
    if enabled:
        marker.write_text("1", "ascii")
    else:
        marker.unlink(missing_ok=True)


def restrict_file(path) -> None:
    """Best effort: only SYSTEM, Administrators and the file's owner may open it."""
    if not IS_WIN:
        return
    import subprocess
    try:
        sid = current_user_sid()
        subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r",
             "*S-1-5-18:F", "*S-1-5-32-544:F", f"*{sid}:F"],
            capture_output=True, timeout=20, creationflags=0x08000000, check=False)
    except Exception:
        pass


def write_stdout(data: bytes) -> None:
    """Write raw bytes to this process's stdout handle (works in a windowed exe)."""
    if not IS_WIN:
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
        return
    from ctypes import wintypes
    k32 = ctypes.windll.kernel32
    k32.GetStdHandle.restype = wintypes.HANDLE
    k32.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_char_p, wintypes.DWORD,
                              ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    h = k32.GetStdHandle(-11)          # STD_OUTPUT_HANDLE
    if not h or h == wintypes.HANDLE(-1).value:
        return
    done = wintypes.DWORD(0)
    k32.WriteFile(h, data, len(data), ctypes.byref(done), None)
    k32.FlushFileBuffers(h)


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
    """Encrypt with the *machine* key so the SYSTEM-level lock-screen scanner can
    open it before anyone has signed in. The files are additionally locked down
    with an ACL (see restrict_file)."""
    if not IS_WIN:  # dev fallback so tests run on Linux (NOT secure)
        return b"DEV0" + data[::-1]
    inb, _keep = _blob(data)
    out = _BLOB()
    if not _crypt32.CryptProtectData(ctypes.byref(inb), "Lumen", None, None, None,
                                     0x4,  # CRYPTPROTECT_LOCAL_MACHINE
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


def set_autostart(enabled: bool, command: str, name: str = "Lumen") -> None:
    _need_win()
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
        if enabled:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(k, name)
            except FileNotFoundError:
                pass


def hotkey_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --hotkey'
    return f'"{sys.executable}" -m lumen --hotkey'


def agent_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --agent'
    return f'"{sys.executable}" -m lumen --agent'
