"""Background agent.

Runs in the signed-in user's session (started at sign-in, lives in the tray).
When the lock screen's credential provider sends "SCAN" over the named pipe,
the agent opens the camera, looks for the owner and answers with either the
stored Windows credentials (face matched) or a short reason (face not matched).

The camera never runs unless the lock screen asks for a scan.
"""
from __future__ import annotations

import subprocess
import sys
import threading
import time
import traceback
from queue import Empty, Queue
from typing import Optional

import numpy as np

from . import store, winapi
from .config import PIPE_NAME, Settings, data_dir
from .faceengine import Camera, FaceEngine, scan_for_owner

MAX_AUTO_SAMPLES = 100
MAX_CONSECUTIVE_SCAN_ERRORS = 2
MIN_PIPE_SCAN_TIMEOUT_SECONDS = 25.0
CAMERA_STARTUP_GRACE_SECONDS = 10.0
LOG = data_dir() / "agent.log"


def log(msg: str) -> None:
    try:
        if LOG.exists() and LOG.stat().st_size > 256_000:
            LOG.write_text("", "utf-8")
        with LOG.open("a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


class AuthService:
    """Transport-independent logic: one scan request -> one reply string."""

    def __init__(self, engine: Optional[FaceEngine] = None, camera_factory=Camera):
        self._engine = engine
        self._camera_factory = camera_factory
        self._busy = threading.Lock()
        self.paused = False
        self._safety_disabled = Settings.load().auto_disabled

    def _get_engine(self) -> FaceEngine:
        if self._engine is None:
            self._engine = FaceEngine()
        return self._engine

    def handle_scan(self, abandoned: threading.Event | None = None) -> str:
        if self.paused:
            return "FAIL\nFace unlock is paused. Use your password."
        if self._safety_disabled:
            if Settings.load().auto_disabled:
                return ("FAIL\nFace unlock was disabled after repeated scan errors. "
                        "Open Lumen to re-enable it.")
            self._safety_disabled = False
        if not self._busy.acquire(blocking=False):
            return "FAIL\nStill looking... try again in a moment."
        try:
            reply = self._scan_locked()
        except Exception:
            log("scan crashed:\n" + traceback.format_exc())
            if abandoned is None or not abandoned.is_set():
                try:
                    self._record_scan_error()
                except Exception:
                    log("could not update scan error safety state:\n" +
                        traceback.format_exc())
            return ("FAIL\nFace scan hit a problem. Use your password, then open "
                    "Lumen and choose Test Face Unlock.")
        else:
            if abandoned is None or not abandoned.is_set():
                self._clear_scan_error_streak()
            return reply
        finally:
            self._busy.release()

    def _record_scan_error(self) -> None:
        settings = Settings.load()
        settings.consecutive_scan_errors += 1
        if settings.consecutive_scan_errors >= MAX_CONSECUTIVE_SCAN_ERRORS:
            settings.auto_disabled = True
            self._safety_disabled = True
            log("face unlock automatically disabled after repeated scan errors")
        try:
            settings.save()
        except OSError:
            log("could not persist scan error safety state:\n" + traceback.format_exc())

    def record_scan_timeout(self) -> None:
        log("face scan timed out while communicating with the credential provider")
        self._record_scan_error()

    @staticmethod
    def _clear_scan_error_streak() -> None:
        settings = Settings.load()
        if settings.consecutive_scan_errors:
            settings.consecutive_scan_errors = 0
            try:
                settings.save()
            except OSError:
                log("could not clear scan error streak:\n" + traceback.format_exc())

    def _scan_locked(self) -> str:
        s = Settings.load()
        creds = store.load_credentials()
        gal = store.load_gallery()
        if not s.enrolled or creds is None or gal is None or len(gal[0]) == 0:
            return "FAIL\nLumen isn't set up yet. Open Lumen and finish setup."
        if not s.user_sid:
            return "FAIL\nOpen Lumen once to finish sign-in setup. Use your password."
        emb, auto = gal

        cam = self._camera_factory(s.camera_index)
        if not cam.open():
            error = getattr(cam, "error", "") or "Can't open the camera."
            return f"FAIL\n{error} Use your password."
        try:
            outcome = None
            for attempt in range(1 + max(0, int(s.auto_retries))):
                outcome = scan_for_owner(
                    self._get_engine(), cam, emb, s.threshold, s.scan_seconds)
                log(f"attempt {attempt + 1}: ok={outcome.ok} score={outcome.score:.3f} "
                    f"({outcome.reason})")
                if outcome.ok:
                    break
                if outcome.reason.startswith("The webcam image is very dark"):
                    return "FAIL\n" + outcome.reason + " Use your password."
        finally:
            cam.close()

        if outcome is None or not outcome.ok:
            return "FAIL\n" + (outcome.reason if outcome else "No result") + \
                " Tap Try again."

        if s.auto_learn and outcome.embedding is not None \
                and outcome.score >= s.threshold + 0.10:
            self._learn(emb, auto, outcome.embedding)

        domain, user, password = creds
        # Never hand Windows a password it already rejected: repeated bad tries
        # would lock the account.
        if store.password_marked_bad():
            return "FAIL\nThe saved password is out of date. Open Lumen to update it."
        if winapi.IS_WIN and not winapi.verify_password(domain, user, password):
            store.mark_password_bad()
            log("saved password rejected by Windows - face unlock stopped until it is updated")
            return "FAIL\nThe saved password no longer works. Open Lumen to update it."
        return f"OK\n{s.user_sid}\n{domain}\n{user}\n{password}"

    @staticmethod
    def _learn(emb: np.ndarray, auto: np.ndarray, new: np.ndarray) -> None:
        """Quietly keep recognition fresh (new haircut, glasses, lighting)."""
        try:
            emb = np.vstack([emb, new[None, :]])
            auto = np.concatenate([auto, [True]])
            idx_auto = np.where(auto)[0]
            if len(idx_auto) > MAX_AUTO_SAMPLES:
                drop = idx_auto[0]                       # oldest learned sample
                keep = np.ones(len(emb), bool)
                keep[drop] = False
                emb, auto = emb[keep], auto[keep]
            store.save_gallery(emb, auto)
        except Exception:
            log("auto-learn failed:\n" + traceback.format_exc())


# ---------------------------------------------------------- pipe transport
class PipeServer(threading.Thread):
    """Named pipe that only SYSTEM (i.e. LogonUI / the lock screen) can open."""

    SDDL = "D:(A;;GA;;;SY)"

    def __init__(self, service: AuthService):
        super().__init__(daemon=True, name="lumen-pipe")
        self.service = service

    def _scan_timeout(self) -> float:
        settings = Settings.load()
        configured = max(1.0, float(settings.scan_seconds)) * (
            1 + max(0, min(5, int(settings.auto_retries)))
        )
        return max(MIN_PIPE_SCAN_TIMEOUT_SECONDS,
                   configured + CAMERA_STARTUP_GRACE_SECONDS)

    def _handle_scan_with_timeout(self) -> str:
        result: Queue[str] = Queue(maxsize=1)
        abandoned = threading.Event()

        def scan() -> None:
            try:
                result.put(self.service.handle_scan(abandoned=abandoned))
            except Exception:
                log("scan worker failed:\n" + traceback.format_exc())
                result.put("FAIL\nFace scan failed. Use your password.")

        worker = threading.Thread(target=scan, daemon=True, name="lumen-scan")
        worker.start()
        try:
            return result.get(timeout=self._scan_timeout())
        except Empty:
            abandoned.set()
            try:
                self.service.record_scan_timeout()
            except Exception:
                log("could not record scan timeout:\n" + traceback.format_exc())
            return ("FAIL\nFace scan timed out. Use your password and open Lumen "
                    "before trying again.")

    def run(self) -> None:
        if not winapi.IS_WIN:
            return
        import pywintypes
        import win32file
        import win32pipe
        import win32security

        sd = win32security.ConvertStringSecurityDescriptorToSecurityDescriptor(
            self.SDDL, win32security.SDDL_REVISION_1)
        sa = win32security.SECURITY_ATTRIBUTES()
        sa.SECURITY_DESCRIPTOR = sd
        PIPE_REJECT_REMOTE_CLIENTS = 0x8
        mode = (win32pipe.PIPE_TYPE_MESSAGE | win32pipe.PIPE_READMODE_MESSAGE |
                win32pipe.PIPE_WAIT | PIPE_REJECT_REMOTE_CLIENTS)
        log("pipe server started")
        while True:
            h = None
            try:
                h = win32pipe.CreateNamedPipe(
                    PIPE_NAME, win32pipe.PIPE_ACCESS_DUPLEX, mode,
                    1, 65536, 65536, 0, sa)
                win32pipe.ConnectNamedPipe(h, None)
                _, data = win32file.ReadFile(h, 4096)
                req = bytes(data).decode("utf-16-le", "ignore").strip()
                if req == "SCAN":
                    reply = self._handle_scan_with_timeout()
                else:
                    reply = "FAIL\nBad request"
                win32file.WriteFile(h, reply.encode("utf-16-le"))
                win32file.FlushFileBuffers(h)
            except pywintypes.error as e:
                log(f"pipe error: {e}")
                time.sleep(0.5)
            finally:
                if h is not None:
                    try:
                        win32pipe.DisconnectNamedPipe(h)
                    except Exception:
                        pass
                    try:
                        win32file.CloseHandle(h)
                    except Exception:
                        pass


# ------------------------------------------------------------- tray + main
def run_agent() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
    from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    service = AuthService()
    PipeServer(service).start()

    def make_icon() -> QIcon:
        pm = QPixmap(64, 64)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor("#f5f5f7"), 6, Qt.SolidLine, Qt.RoundCap)
        p.setBrush(QColor("#1c1c1e"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(2, 2, 60, 60, 16, 16)
        p.setPen(pen)
        m, L = 16, 12
        for (x, y, dx, dy) in [(m, m, 1, 1), (64 - m, m, -1, 1),
                               (m, 64 - m, 1, -1), (64 - m, 64 - m, -1, -1)]:
            p.drawLine(x, y, x + dx * L, y)
            p.drawLine(x, y, x, y + dy * L)
        p.end()
        return QIcon(pm)

    tray = QSystemTrayIcon(make_icon())
    tray.setToolTip("Lumen Face Unlock")
    menu = QMenu()
    title = QAction("Lumen Face Unlock")
    title.setEnabled(False)
    menu.addAction(title)
    menu.addSeparator()

    pause = QAction("Pause face unlock")
    pause.setCheckable(True)
    pause.toggled.connect(lambda v: setattr(service, "paused", v))
    menu.addAction(pause)

    def open_ui():
        exe = [sys.executable] if getattr(sys, "frozen", False) else \
            [sys.executable, "-m", "lumen"]
        subprocess.Popen(exe)

    openact = QAction("Open Lumen...")
    openact.triggered.connect(open_ui)
    menu.addAction(openact)
    menu.addSeparator()
    quit_ = QAction("Quit")
    quit_.triggered.connect(app.quit)
    menu.addAction(quit_)
    tray.setContextMenu(menu)
    tray.show()
    log("agent started")
    return app.exec()
