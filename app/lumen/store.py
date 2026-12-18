"""Encrypted storage for the face gallery and the Windows password."""
from __future__ import annotations

import io
import json

import numpy as np

from . import winapi
from .config import data_dir

_GALLERY = "faces.bin"
_SECRET = "secret.bin"


# ----------------------------------------------------------------- gallery
def save_gallery(embeddings: np.ndarray, auto_flags: np.ndarray | None = None) -> None:
    """embeddings: (N, D) float32. auto_flags: (N,) bool - added by auto-learn."""
    if auto_flags is None:
        auto_flags = np.zeros(len(embeddings), dtype=bool)
    buf = io.BytesIO()
    np.savez(buf, e=embeddings.astype(np.float32), a=auto_flags.astype(bool))
    (data_dir() / _GALLERY).write_bytes(winapi.dpapi_protect(buf.getvalue()))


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
    (data_dir() / _SECRET).write_bytes(winapi.dpapi_protect(payload))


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
