"""Paths and user settings."""
from __future__ import annotations

import json
import math
import os
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

PIPE_NAME = r"\\.\pipe\LumenFaceUnlock"

# Cosine-similarity thresholds for SFace (OpenCV's reference is 0.363).
STRICTNESS = {"relaxed": 0.33, "balanced": 0.38, "strict": 0.45}


def _programdata() -> Path:
    return Path(os.environ.get("ProgramData") or r"C:\ProgramData") / "Lumen"


def legacy_dir() -> Path:
    """Where Lumen <= 1.19 kept per-user data (%APPDATA%\\Lumen)."""
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "Lumen"


def data_dir() -> Path:
    """Shared data folder.

    On Windows this is %ProgramData%\\Lumen\\data so the lock screen's scanner
    (which runs as SYSTEM, before anyone has signed in) can read the same files
    as the setup app. Elsewhere (tests, previews) it is the per-user folder."""
    if sys.platform == "win32":
        p = _programdata() / "data"
        try:
            p.mkdir(parents=True, exist_ok=True)
            return p
        except OSError:
            pass
    p = legacy_dir()
    p.mkdir(parents=True, exist_ok=True)
    return p


def users_dir() -> Path:
    """One marker file per Windows account that has Lumen switched on."""
    base = _programdata() / "users" if sys.platform == "win32" else data_dir() / "users"
    base.mkdir(parents=True, exist_ok=True)
    return base


def resource_dir() -> Path:
    """Folder holding bundled files (models). Works frozen and from source."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent / "resources"


def models_dir() -> Path:
    return resource_dir() / "models"


@dataclass
class Settings:
    theme: str = "light"             # light | dark | slate
    strictness: str = "balanced"      # relaxed | balanced | strict
    scan_seconds: float = 10.0        # how long one scan keeps looking
    auto_retries: int = 2             # extra scans before the tile gives up
    auto_learn: bool = True           # add confident unlocks to the gallery
    camera_index: int = 0
    start_with_windows: bool = True
    enrolled: bool = False
    samples: int = 75
    user_sid: str = ""
    consecutive_scan_errors: int = 0
    auto_disabled: bool = False

    @property
    def threshold(self) -> float:
        return STRICTNESS.get(self.strictness, STRICTNESS["balanced"])

    @classmethod
    def load(cls) -> "Settings":
        f = data_dir() / "settings.json"
        s = cls()
        try:
            raw = json.loads(f.read_text("utf-8"))
            if isinstance(raw, dict):
                known = {x.name for x in fields(cls)}
                for k, v in raw.items():
                    if k in known:
                        setattr(s, k, v)
        except (OSError, ValueError):
            pass
        if not isinstance(s.theme, str) or s.theme not in {"black", "white", "light", "dark", "slate"}:
            s.theme = "light"
        if not isinstance(s.strictness, str) or s.strictness not in STRICTNESS:
            s.strictness = "balanced"
        if type(s.auto_retries) is not int:
            s.auto_retries = 2
        s.auto_retries = max(0, min(5, s.auto_retries))
        if (type(s.scan_seconds) not in (int, float)
                or not math.isfinite(s.scan_seconds)):
            s.scan_seconds = 10.0
        s.scan_seconds = max(1.0, min(30.0, float(s.scan_seconds)))
        if type(s.camera_index) is not int:
            s.camera_index = 0
        s.camera_index = max(0, min(9, s.camera_index))
        if type(s.consecutive_scan_errors) is not int:
            s.consecutive_scan_errors = 0
        s.consecutive_scan_errors = max(0, min(2, s.consecutive_scan_errors))
        if type(s.auto_disabled) is not bool:
            s.auto_disabled = False
        if not isinstance(s.user_sid, str) or not s.user_sid.startswith("S-1-"):
            s.user_sid = ""
        return s

    def save(self) -> None:
        path = data_dir() / "settings.json"
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(asdict(self), indent=2), "utf-8")
        temporary.replace(path)
