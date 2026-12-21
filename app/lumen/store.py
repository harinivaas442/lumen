"""Encrypted storage for the face gallery and the Windows password."""
from __future__ import annotations

import io
import json
from pathlib import Path

import numpy as np

from . import winapi
from .config import data_dir, legacy_dir

def _write_private(path, blob: bytes) -> None:
    """Write atomically, with the file locked down BEFORE the secret goes in."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.unlink(missing_ok=True)
    tmp.write_bytes(b"")
    winapi.restrict_file(tmp)          # SYSTEM, Administrators, owner only
    tmp.write_bytes(blob)
    tmp.replace(path)                  # keeps the locked-down permissions


def migrate_legacy() -> bool:
    """Lumen <= 1.19 stored user-key-encrypted files in %APPDATA%. Re-save them
    in the shared location (machine key) so the lock-screen scanner can read them.
    Must run as the signed-in user. Returns True if anything was migrated."""
    old = legacy_dir()
    if old == data_dir() or not old.exists():
        return False
    moved = False
    try:
        if not (data_dir() / _SECRET).exists() and (old / _SECRET).exists():
            j = json.loads(winapi.dpapi_unprotect((old / _SECRET).read_bytes()))
            save_credentials(j["d"], j["u"], j["p"])
            moved = True
        if not (data_dir() / _GALLERY).exists() and (old / _GALLERY).exists():
            raw = winapi.dpapi_unprotect((old / _GALLERY).read_bytes())
            z = np.load(io.BytesIO(raw))
            save_gallery(z["e"], z["a"])
            moved = True
        if not (data_dir() / "settings.json").exists() and (old / "settings.json").exists():
            (data_dir() / "settings.json").write_bytes((old / "settings.json").read_bytes())
    except Exception:
        return False
    return moved


_GALLERY = "faces.bin"
_SECRET = "secret.bin"


# ----------------------------------------------------------------- gallery
def save_gallery(embeddings: np.ndarray, auto_flags: np.ndarray | None = None) -> None:
    """embeddings: (N, D) float32. auto_flags: (N,) bool - added by auto-learn."""
    if auto_flags is None:
        auto_flags = np.zeros(len(embeddings), dtype=bool)
    buf = io.BytesIO()
    np.savez(buf, e=embeddings.astype(np.float32), a=auto_flags.astype(bool))
    _write_private(data_dir() / _GALLERY, winapi.dpapi_protect(buf.getvalue()))


def load_gallery() -> tuple[np.ndarray, np.ndarray] | None:
    f = data_dir() / _GALLERY
    if not f.exists():
        return None
    try:
        raw = winapi.dpapi_unprotect(f.read_bytes())
        z = np.load(io.BytesIO(raw))
        return z["e"].astype(np.float32), z["a"].astype(bool)
    except Exception:
        return None


def delete_gallery() -> None:
    (data_dir() / _GALLERY).unlink(missing_ok=True)


# ------------------------------------------------------------------ secret
def save_credentials(domain: str, user: str, password: str) -> None:
    payload = json.dumps({"d": domain, "u": user, "p": password}).encode("utf-8")
    _write_private(data_dir() / _SECRET, winapi.dpapi_protect(payload))
    clear_bad_password()    # a new password deserves a fresh try


def _badpw_flag() -> Path:
    from .config import users_dir
    return users_dir() / "password-rejected.flag"


def password_marked_bad() -> bool:
    return _badpw_flag().exists()


def mark_password_bad() -> None:
    try:
        _badpw_flag().write_text("rejected\n", "utf-8")
    except OSError:
        pass


def clear_bad_password() -> None:
    try:
        _badpw_flag().unlink()
    except OSError:
        pass


def load_credentials() -> tuple[str, str, str] | None:
    f = data_dir() / _SECRET
    if not f.exists():
        return None
    try:
        j = json.loads(winapi.dpapi_unprotect(f.read_bytes()).decode("utf-8"))
        return j["d"], j["u"], j["p"]
    except Exception:
        return None


def delete_credentials() -> None:
    (data_dir() / _SECRET).unlink(missing_ok=True)
