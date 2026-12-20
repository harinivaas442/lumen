"""Lumen setup + manage window."""
from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QHBoxLayout, QLabel,
                               QGridLayout, QLineEdit, QMainWindow, QPushButton,
                               QSizePolicy, QSpacerItem, QVBoxLayout, QWidget,
                               QPlainTextEdit)

from .. import guard, pause, store, winapi
from ..config import Settings
from . import theme
from .widgets import (FadeStack, FaceRing, Glyph, PoseGuide, Segmented, StatusIsland,
                      Stepper, Toggle, paint_glyph)
from .workers import EnrollWorker, TestWorker

DEV = bool(os.environ.get("LUMEN_DEV"))   # skip real Windows calls (screenshots/tests)
COL_W = 460


def label(text: str, name: str = "", wrap: bool = True, center: bool = True) -> QLabel:
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    if center:
        l.setAlignment(Qt.AlignCenter)
    return l


class Page(QWidget):
    """A centered single-column page."""

    def __init__(self, win: "LumenWindow"):
        super().__init__()
        self.setObjectName("page")
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 32, 0, 24)
        row = QHBoxLayout()
        row.addStretch(1)
        self.col = QVBoxLayout()
        self.col.setSpacing(14)
        holder = QWidget()
        holder.setFixedWidth(COL_W)
        holder.setLayout(self.col)
        row.addWidget(holder)
        row.addStretch(1)
        outer.addLayout(row, 1)

    def on_show(self):  # called when the page becomes visible
        pass

    def on_hide(self):
        pass


def primary(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName("primary")
    b.setCursor(Qt.PointingHandCursor)
    return b


def linkbtn(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName("link")
    b.setCursor(Qt.PointingHandCursor)
    return b


def card() -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("card")
    l = QVBoxLayout(f)
    l.setContentsMargins(20, 6, 20, 6)
    l.setSpacing(0)
    return f, l


def sep() -> QFrame:
    s = QFrame()
    s.setObjectName("sep")
    s.setFrameShape(QFrame.NoFrame)
    return s


# ---------------------------------------------------------------- welcome
class WelcomePage(Page):
    def __init__(self, win):
        super().__init__(win)
        self.col.addStretch(1)
        g = Glyph(104)
        self.col.addWidget(g, 0, Qt.AlignHCenter)
        self.col.addSpacing(8)
        self.col.addWidget(label("Welcome to Lumen", "title"))
        self.col.addWidget(label(
            "Unlock your PC after you sign in, with just a glance.", "subtitle"))
        self.col.addSpacing(14)

        for head, body in [
            ("For your lock screen",
             "After signing in, lock Windows with Win + L and use Lumen there."),
            ("Private by design",
             "Your face stays on this PC. Lumen saves a face template, not photos."),
            ("Gets better with you",
             "Lumen learns small changes, like glasses or new lighting."),
        ]:
            r = QVBoxLayout()
            r.setSpacing(1)
            t = label(head, "rowtitle", center=False)
            d = label(body, "rowdesc", center=False)
            r.addWidget(t)
            r.addWidget(d)
            self.col.addLayout(r)
        self.col.addStretch(1)
        b = primary("Continue")
        b.clicked.connect(lambda: win.go("password"))
        self.col.addWidget(b)


# --------------------------------------------------------------- password
class PasswordPage(Page):
    def __init__(self, win):
        super().__init__(win)
        self.col.addStretch(1)
        self.col.addWidget(label("Enter your Windows password", "title"))
        self.col.addWidget(label(
            "Lumen uses this password after a face match when you unlock Windows "
            "after signing in. It can't unlock a fresh start before this account "
            "has signed in.", "subtitle"))
        self.col.addSpacing(10)
        d, u = winapi.current_user()
        self.domain, self.user = d, u
        self.acct = label(f"Account: {d}\\{u}", "caption")
        self.col.addWidget(self.acct)
        self.edit = QLineEdit()
        self.edit.setEchoMode(QLineEdit.Password)
        self.edit.setPlaceholderText("Windows password")
        self.edit.returnPressed.connect(self.submit)
        self.col.addWidget(self.edit)
        self.err = label("", "error")
        self.col.addWidget(self.err)
        self.col.addWidget(label(
            "It's stored encrypted with Windows data protection, so only your account "
            "on this PC can read it. Using a PIN only? Add a password in Windows "
            "Settings > Accounts first.", "caption"))
        self.col.addStretch(2)
        self.btn = primary("Continue")
        self.btn.clicked.connect(self.submit)
        self.col.addWidget(self.btn)

    def on_show(self):
        self.edit.clear()
        self.err.setText("")
        self.edit.setFocus()

    def submit(self):
        pw = self.edit.text()
        if not pw:
            self.err.setText("Type your Windows password to continue.")
            return
        try:
            ok = True if DEV else winapi.verify_password(self.domain, self.user, pw)
        except Exception as e:  # pragma: no cover
            self.err.setText(f"Couldn't check the password: {e}")
            return
        if not ok:
            self.err.setText("That password isn't right. Check it and try again.")
            return
        store.save_credentials(self.domain, self.user, pw)
        self.edit.clear()
        self.win.password_done()


# -------------------------------------------------------------------- face
class FacePage(Page):
    """Enrollment (mode='enroll') and recognition test (mode='test')."""

    def __init__(self, win):
        super().__init__(win)
        self.mode = "enroll"
        self.worker = None
        self.col.addStretch(1)
        self.title = label("Set up Face Unlock", "title")
        self.sub = label("", "subtitle")
        self.ring = FaceRing(75, 330)
        self.ring_guide_gap = QSpacerItem(
            0, 78, QSizePolicy.Minimum, QSizePolicy.Fixed)
        self.pose_guide = PoseGuide()
        self.count_label = label("0 of 75 face samples", "caption")
        self.hint = label("", "hint")
        self.problem = label("", "caption")
        self.cam_row = QHBoxLayout()
        self.cam_label = QLabel("Camera")
        self.cam_label.setObjectName("rowdesc")
        self.cam = QComboBox()
        for i in range(4):
            self.cam.addItem(f"Camera {i + 1}", i)
        self.cam.currentIndexChanged.connect(self._cam_changed)
        self.cam_row.addStretch(1)
        self.cam_row.addWidget(self.cam_label)
        self.cam_row.addWidget(self.cam)
        self.cam_row.addStretch(1)

        self.col.addWidget(self.title)
        self.col.addWidget(self.sub)
        self.col.addWidget(self.ring, 0, Qt.AlignHCenter)
        self.col.addItem(self.ring_guide_gap)
        self.col.addWidget(self.pose_guide)
        self.col.addWidget(self.count_label)
        self.col.addWidget(self.hint)
        self.col.addWidget(self.problem)
        self.col.addLayout(self.cam_row)
        self.col.addStretch(1)
        self.btn = primary("Get Started")
        self.btn.clicked.connect(self._primary)
        self.cancel = linkbtn("Cancel")
        self.cancel.clicked.connect(self._cancel)
        self.col.addWidget(self.btn)
        self.col.addWidget(self.cancel, 0, Qt.AlignHCenter)
        self._state = "intro"

    # -- entry points
    def start_mode(self, mode: str):
        self.mode = mode
        self._to_intro()

    def on_show(self):
        pass

    def on_hide(self):
        self._stop_worker()

    # -- states
    def _to_intro(self):
        self._stop_worker()
        self._state = "intro"
        self._set_ring_guide_gap(78 if self.mode == "enroll" else 0)
        self.ring.set_done(False)
        self.ring.set_image(None)
        self.ring.set_value(0)
        self.ring.start_pulse()
        self.cam.setCurrentIndex(max(0, min(3, self.win.settings.camera_index)))
        self.cam_label.show(); self.cam.show()
        self.hint.setText("")
        self.problem.setText("")
        self.hint.hide()
        self.count_label.setText("0 of 75 face samples")
        self.count_label.setVisible(self.mode == "enroll")
        self.pose_guide.setVisible(self.mode == "enroll")
        self.pose_guide.set_progress("center", 0)
        if self.mode == "enroll":
            self.title.setText("Set up Face Unlock")
            self.sub.setText("Place your face in the circle, then slowly move your head "
                             "around to complete the ring. It takes about a minute.")
            self.btn.setText("Get Started")
            self.cancel.setVisible(self.win.in_manage)
        else:
            self.title.setText("Test Face Unlock")
            self.sub.setText("Look at the camera. This is the same check the lock "
                             "screen will do.")
            self.btn.setText("Start Test")
            self.cancel.show()
        self.btn.show()

    def _primary(self):
        if self._state in ("intro", "failed"):
            self._begin()
        elif self._state == "done":
            self.win.face_done()

    def _cancel(self):
        self._stop_worker()
        if self.win.in_manage:
            self.win.face_cancelled()
        else:
            self._to_intro()

    def _cam_changed(self, _):
        self.win.settings.camera_index = int(self.cam.currentData())
        self.win.settings.save()

    def _begin(self):
        self._stop_worker()
        self._state = "scanning"
        self._set_ring_guide_gap(0)
        self.cam_label.hide(); self.cam.hide()
        self.btn.hide()
        self.cancel.show()
        self.ring.set_done(False)
        self.ring.set_value(0)
        self.ring.stop_pulse()
        self.hint.show()
        self.problem.setText("")
        self.ring.set_face_box(None)
        self.win.island.set_status(
            "ENROLLING" if self.mode == "enroll" else "LOOKING FOR YOU", True)
        idx = self.win.settings.camera_index
        if self.mode == "enroll":
            self.title.setText("Move your head slowly")
            self.sub.setText("")
            self.hint.setText("Look straight at the camera")
            self.worker = EnrollWorker(idx, self.win.settings.samples, self)
            self.worker.frame.connect(self.ring.set_image)
            self.worker.state.connect(self._on_enroll_state)
            self.worker.finished_ok.connect(self._on_enrolled)
            self.worker.failed.connect(self._on_failed)
        else:
            gal = store.load_gallery()
            if gal is None:
                self._on_failed("You haven't scanned your face yet.")
                return
            self.title.setText("Looking for you...")
            self.sub.setText("")
            self.hint.setText("Look at the camera")
            self.worker = TestWorker(idx, gal[0], self.win.settings.threshold,
                                     self.win.settings.scan_seconds, self)
            self.worker.frame.connect(self._set_test_frame)
            self.worker.result.connect(self._on_test_result)
            self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_enroll_state(self, st):
        self.ring.set_value(st.count)
        self.ring.set_face_box(
            st.face.box if st.face is not None else None, st.frame_size)
        self.pose_guide.set_progress(st.hint, st.count)
        self.count_label.setText(f"{st.count} of {st.target} face samples")
        self.hint.setText(st.hint)
        self.problem.setText(st.problem)
        if st.count:
            self.win.island.set_status(f"CAPTURING {st.count} / {st.target}", True)

    def _set_test_frame(self, image, face_box, frame_size):
        self.ring.set_image(image)
        self.ring.set_face_box(face_box, frame_size)

    def _on_enrolled(self, gallery):
        store.save_gallery(gallery)
        self._state = "done"
        self.ring.set_done(True)
        self.ring.set_face_box(None)
        self.title.setText("Face captured")
        self.sub.setText(f"Saved {len(gallery)} face samples on this PC. Source images "
                         "are not kept.")
        self.count_label.setText(f"{len(gallery)} of 75 face samples")
        self.hint.hide()
        self.problem.setText("")
        self.win.island.set_status("FACE SAVED", False)
        self.btn.setText("Continue")
        self.btn.show()
        self.cancel.hide()

    def _on_test_result(self, out):
        self.hint.hide()
        if out.ok:
            self._state = "done"
            self.ring.set_done(True)
            self.ring.set_face_box(None)
            self.title.setText("It's you!")
            self.win.island.set_status("MATCH FOUND", False)
            self.sub.setText(f"Recognized (match {out.score:.2f}). Unlocking will work.")
            self.btn.setText("Done")
        else:
            self._state = "failed"
            self.ring.set_face_box(None)
            self.win.island.set_status("TRY AGAIN", False)
            self.title.setText("Not recognized")
            self.sub.setText(out.reason or "Try again.")
            self.btn.setText("Try Again")
        self.btn.show()
        self.cancel.setVisible(self._state == "failed")
        self.cancel.setText("Close")

    def _on_failed(self, msg: str):
        self._state = "failed"
        self._set_ring_guide_gap(78 if self.mode == "enroll" else 0)
        self.win.island.set_status("CHECK CAMERA", False)
        self.title.setText("Something went wrong")
        self.sub.setText(msg)
        self.hint.hide()
        self.btn.setText("Try Again")
        self.btn.show()
        self.cancel.setText("Cancel")
        self.cancel.show()

    def _set_ring_guide_gap(self, height: int):
        self.ring_guide_gap.changeSize(
            0, height, QSizePolicy.Minimum, QSizePolicy.Fixed)
        self.col.invalidate()
        self.col.activate()

    def _stop_worker(self):
        if self.worker is not None:
            self.worker.stop()
            self.worker = None
        self.ring.stop_pulse()


# ----------------------------------------------------------------- options
class OptionsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        s = win.settings
        self.col.addStretch(1)
        self.col.addWidget(label("Fine-tune", "title"))
        self.col.addWidget(label("You can change these any time.", "subtitle"))
        self.col.addSpacing(6)

        c, cl = card()
        cl.addSpacing(10)
        cl.addWidget(label("Appearance", "rowtitle", center=False))
        self.appearance = Segmented(
            [("light", "Light"), ("dark", "Dark"), ("slate", "Slate")], s.theme)
        cl.addWidget(self.appearance)
        cl.addWidget(sep())

        # strictness
        cl.addSpacing(10)
        cl.addWidget(label("Recognition", "rowtitle", center=False))
        self.seg = Segmented([("relaxed", "Relaxed"), ("balanced", "Balanced"),
                              ("strict", "Strict")], s.strictness)
        cl.addWidget(self.seg)
        cl.addWidget(label("Relaxed unlocks more easily. Strict is safer against "
                           "look-alikes and photos.", "rowdesc", center=False))
        cl.addSpacing(10)
        cl.addWidget(sep())

        # retries
        row = QHBoxLayout()
        v = QVBoxLayout()
        v.setSpacing(1)
        v.addWidget(label("Try again automatically", "rowtitle", center=False))
        v.addWidget(label("Extra scans before asking you to tap Try again.",
                          "rowdesc", center=False))
        row.addLayout(v, 1)
        self.retries = Stepper(s.auto_retries, 0, 5)
        row.addWidget(self.retries)
        w = QWidget(); w.setLayout(row)
        row.setContentsMargins(0, 10, 0, 10)
        cl.addWidget(w)
        cl.addWidget(sep())

        self.learn = self._toggle_row(cl, "Keep learning my face",
                                      "Adapts to glasses, haircuts and lighting.",
                                      s.auto_learn)
        self.col.addWidget(c)
        self.col.addStretch(2)
        self.btn = primary("Continue")
        self.btn.clicked.connect(self._save)
        self.col.addWidget(self.btn)

    def _toggle_row(self, parent_layout, title, desc, on) -> Toggle:
        row = QHBoxLayout()
        row.setContentsMargins(0, 10, 0, 10)
        v = QVBoxLayout()
        v.setSpacing(1)
        v.addWidget(label(title, "rowtitle", center=False))
        v.addWidget(label(desc, "rowdesc", center=False))
        row.addLayout(v, 1)
        t = Toggle(on)
        row.addWidget(t)
        w = QWidget(); w.setLayout(row)
        parent_layout.addWidget(w)
        return t

    def on_show(self):
        s = self.win.settings
        self.appearance.set_value(s.theme)
        self.seg.set_value(s.strictness)
        self.retries.setValue(s.auto_retries)
        self.learn.setChecked(s.auto_learn)
        self.btn.setText("Continue" if not self.win.in_manage else "Save")

    def _save(self):
        s = self.win.settings
        s.theme = self.appearance.value() or "light"
        s.strictness = self.seg.value() or "balanced"
        s.auto_retries = self.retries.value()
        s.auto_learn = self.learn.isChecked()
        s.save()
        app = QApplication.instance()
        theme.apply(app, s.theme)
        for widget in app.allWidgets():
            widget.update()
        self.win.options_done()


# -------------------------------------------------------------------- done
class DonePage(Page):
    def __init__(self, win):
        super().__init__(win)
        self.col.addStretch(1)
        ring = FaceRing(75, 220)
        ring.set_done(True)
        self.col.addWidget(ring, 0, Qt.AlignHCenter)
        self.col.addWidget(label("You're all set", "title"))
        self.col.addWidget(label(
            "After you've signed in to Windows, press Win + L and look at your "
            "screen. If it doesn't recognize you right away, tap \"Try again\" "
            "under your picture.", "subtitle"))
        self.col.addWidget(label(
            "Lumen runs quietly in the system tray. The camera only turns on when "
            "the lock screen asks for it.", "caption"))
        self.col.addStretch(2)
        b = primary("Done")
        b.clicked.connect(win.finish_setup)
        self.col.addWidget(b)


# ------------------------------------------------------------------ manage
class ManagePage(Page):
    def __init__(self, win):
        super().__init__(win)
        self.col.addStretch(1)
        self.col.addWidget(Glyph(84), 0, Qt.AlignHCenter)
        self.col.addWidget(label("Lumen", "title"))
        self.status = label("", "subtitle")
        self.col.addWidget(self.status)
        self.safety_reset = QPushButton("Re-enable after safety pause")
        self.safety_reset.setObjectName("tile")
        self.safety_reset.clicked.connect(self._reset_safety_pause)
        self.col.addWidget(self.safety_reset)
        # Shown after Ctrl+Shift+Win+F: password needed to turn face unlock back on
        self.paused_box = QWidget()
        pb = QVBoxLayout(self.paused_box)
        pb.setContentsMargins(0, 0, 0, 0)
        pb.addWidget(label("Face unlock is paused. Type your Windows password to turn it on again.",
                           "caption"))
        self.resume_pw = QLineEdit()
        self.resume_pw.setEchoMode(QLineEdit.Password)
        self.resume_pw.setPlaceholderText("Windows password")
        self.resume_pw.returnPressed.connect(self._resume)
        pb.addWidget(self.resume_pw)
        self.resume_msg = label("", "caption")
        pb.addWidget(self.resume_msg)
        rb = primary("Turn face unlock back on")
        rb.clicked.connect(self._resume)
        pb.addWidget(rb)
        self.col.addWidget(self.paused_box)
        self.col.addSpacing(10)
        for text, target in [("Test Face Unlock", "test"),
                             ("Security & privacy", "security"),
                             ("Settings & appearance", "options"),
                             ("View diagnostic logs", "logs"),
                             ("Scan my face again", "rescan"),
                             ("Update Windows password", "password"),
                             ("Check for updates", "updates")]:
            b = QPushButton(text)
            b.setObjectName("tile")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, t=target: win.manage_action(t))
            self.col.addWidget(b)
        self.col.addStretch(2)
        self.col.addWidget(label(
            "To remove Lumen, use Settings > Apps > Installed apps.", "caption"))

    def on_show(self):
        s = self.win.settings
        if s.enrolled and winapi.IS_WIN and not s.user_sid:
            s.user_sid = winapi.current_user_sid()
            winapi.set_credential_provider_enabled(True)
            s.save()
        crashed = guard.is_disabled()
        if crashed:
            self.status.setText("Face unlock switched itself off after the Windows "
                                "sign-in screen crashed twice.")
        elif s.auto_disabled:
            self.status.setText("Face unlock was paused after repeated scan errors.")
        else:
            self.status.setText("Face unlock is on." if s.enrolled else "Setup isn't finished.")
        self.safety_reset.setVisible(s.auto_disabled or crashed)
        paused = pause.is_paused()
        self.paused_box.setVisible(paused)
        if paused:
            self.status.setText("Face unlock is paused (" + pause.HOTKEY_TEXT + ").")

    def _resume(self):
        if pause.resume(self.resume_pw.text()):
            self.resume_pw.clear()
            self.resume_msg.setText("")
            self.on_show()
        else:
            self.resume_msg.setText("That password wasn't accepted.")

    def _reset_safety_pause(self):
        guard.reenable()
        self.win.settings.auto_disabled = False
        self.win.settings.consecutive_scan_errors = 0
        self.win.settings.save()
        self.on_show()


# -------------------------------------------------------------- security
class SecurityPage(Page):
    """Plain-language view of security features actually present in this build."""
    def __init__(self, win):
        super().__init__(win)
        self.col.addStretch(1)
        self.col.addWidget(label("Security & privacy", "title"))
        self.col.addWidget(label(
            "A transparent view of what Lumen currently does—and what it does not yet do.",
            "subtitle"))
        self.profile = label("", "rowtitle")
        self.col.addWidget(self.profile)
        self.scan = label("", "rowdesc")
        self.col.addWidget(self.scan)
        self.col.addWidget(label(
            "Liveness / anti-spoofing: Not implemented in this build. A normal RGB webcam "
            "can be fooled by photos or video.", "rowdesc"))
        self.col.addWidget(label(
            "Credential vault: Windows machine-scope DPAPI encryption. A TPM-sealed vault "
            "is not implemented yet; SYSTEM and local administrators are trusted.",
            "rowdesc"))
        self.col.addWidget(label(
            "Keep your Windows PIN or password available. Lumen never removes built-in "
            "sign-in methods.", "rowdesc"))
        self.col.addStretch(1)
        b = primary("Back to Home")
        b.clicked.connect(lambda: win.go("manage"))
        self.col.addWidget(b)

    def on_show(self):
        s = self.win.settings
        self.profile.setText("Recognition profile: " + s.strictness.title())
        self.scan.setText(
            f"Scan window: {s.scan_seconds:.0f} seconds · Automatic retries: {s.auto_retries}"
        )


# ------------------------------------------------------------------- logs
class LogsPage(Page):
    """Read-only recent face-scan diagnostics."""
    def __init__(self, win):
        super().__init__(win)
        self.col.addWidget(label("Diagnostics", "title"))
        self.col.addWidget(label(
            "Recent face-scan service messages. Passwords are not intentionally logged.",
            "subtitle"))
        self.viewer = QPlainTextEdit()
        self.viewer.setReadOnly(True)
        self.viewer.setMinimumHeight(360)
        self.viewer.setPlaceholderText("No Lumen agent log has been created yet.")
        self.col.addWidget(self.viewer)
        refresh = QPushButton("Refresh logs")
        refresh.setObjectName("tile")
        refresh.clicked.connect(self.refresh)
        self.col.addWidget(refresh)
        back = primary("Back to Home")
        back.clicked.connect(lambda: win.go("manage"))
        self.col.addWidget(back)

    def refresh(self):
        try:
            from ..agent import LOG
            content = LOG.read_text("utf-8", errors="replace")
        except OSError:
            content = ""
        self.viewer.setPlainText("\n".join(content.splitlines()[-200:]))
        cursor = self.viewer.textCursor()
        cursor.movePosition(cursor.End)
        self.viewer.setTextCursor(cursor)

    def on_show(self):
        self.refresh()


# ------------------------------------------------------------------- window
SETUP_FLOW = ["welcome", "password", "face", "options", "done"]


class LumenWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Lumen")
        if winapi.IS_WIN:
            try:
                store.migrate_legacy()      # pick up data from Lumen <= 1.19
                self._start_hotkey_helper()
            except Exception:
                pass
        self.settings = Settings.load()
        self.in_manage = self.settings.enrolled
        self.setMinimumSize(760, 700)
        self.resize(820, 840)

        icon = QPixmap(128, 128)
        icon.fill(Qt.transparent)
        p = QPainter(icon)
        paint_glyph(p, QRectF(4, 4, 120, 120))
        p.end()
        self.setWindowIcon(QIcon(icon))

        root = QWidget()
        root.setObjectName("root")
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        header = QWidget()
        header.setObjectName("appHeader")
        header_row = QGridLayout(header)
        header_row.setContentsMargins(28, 16, 28, 10)
        header_row.setHorizontalSpacing(12)
        header_row.setColumnStretch(0, 1)
        header_row.setColumnStretch(2, 1)
        brand = QWidget()
        brand_row = QHBoxLayout(brand)
        brand_row.setContentsMargins(0, 0, 0, 0)
        brand_row.setSpacing(9)
        brand_icon = Glyph(32)
        brand_name = QLabel("Lumen")
        brand_name.setObjectName("brandName")
        brand_row.addWidget(brand_icon)
        brand_row.addWidget(brand_name)
        header_row.addWidget(brand, 0, 0, Qt.AlignLeft | Qt.AlignVCenter)
        self.island = StatusIsland()
        header_row.addWidget(self.island, 0, 1, Qt.AlignCenter)

        # Original Lumen traffic-light controls, inspired by macOS window chrome.
        # Keep the native Windows frame for resize and accessibility behavior.
        traffic_lights = QWidget()
        traffic_row = QHBoxLayout(traffic_lights)
        traffic_row.setContentsMargins(0, 0, 0, 0)
        traffic_row.setSpacing(8)
        for title, color, hover, action in [
            ("Close Lumen", "#FF5F57", "#FF7A73", self.close),
            ("Minimize Lumen", "#FEBC2E", "#FFD05C", self.showMinimized),
            ("Maximize or restore Lumen", "#28C840", "#55D96B",
             self._toggle_maximize),
        ]:
            control = QPushButton()
            control.setFixedSize(13, 13)
            control.setFlat(True)
            control.setCursor(Qt.PointingHandCursor)
            control.setToolTip(title)
            control.setStyleSheet(
                f"QPushButton {{ background: {color}; border: none; "
                f"border-radius: 6px; }} "
                f"QPushButton:hover {{ background: {hover}; }}"
            )
            control.clicked.connect(action)
            traffic_row.addWidget(control)
        header_row.addWidget(traffic_lights, 0, 2, Qt.AlignRight | Qt.AlignVCenter)
        v.addWidget(header)

        self.stack = FadeStack()
        self.pages: dict[str, Page] = {
            "welcome": WelcomePage(self),
            "password": PasswordPage(self),
            "face": FacePage(self),
            "options": OptionsPage(self),
            "done": DonePage(self),
            "manage": ManagePage(self),
            "security": SecurityPage(self),
            "logs": LogsPage(self),
        }
        for pg in self.pages.values():
            self.stack.addWidget(pg)
        v.addWidget(self.stack, 1)

        self.dots = QLabel()
        self.dots.setAlignment(Qt.AlignCenter)
        self.dots.setObjectName("caption")
        self.dots.setContentsMargins(0, 0, 0, 18)
        v.addWidget(self.dots)
        self.setCentralWidget(root)

        self.go("manage" if self.in_manage else "welcome")

    def _toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    # -- navigation
    def go(self, name: str):
        cur = self.stack.currentWidget()
        if isinstance(cur, Page):
            cur.on_hide()
        pg = self.pages[name]
        self.current = name
        island_states = {
            "welcome": ("WELCOME", False),
            "password": ("ACCOUNT SETUP", False),
            "face": ("FACE SETUP", False),
            "options": ("PREFERENCES", False),
            "done": ("SETUP COMPLETE", False),
            "manage": ("HOME", False),
            "security": ("SECURITY", False),
            "logs": ("DIAGNOSTICS", False),
        }
        status, active = island_states.get(name, ("LUMEN", False))
        self.island.set_status(status, active)
        self.stack.setCurrentIndexFade(self.stack.indexOf(pg))
        if name == "face" and not getattr(self, "_face_mode_set", False):
            pg.start_mode("enroll")
        pg.on_show()
        if not self.in_manage and name in SETUP_FLOW:
            i = SETUP_FLOW.index(name)
            self.dots.setText("  ".join("●" if j == i else "○" for j in range(len(SETUP_FLOW))))
        else:
            self.dots.setText("")

    def _open_face(self, mode: str):
        self._face_mode_set = True
        self.pages["face"].start_mode(mode)
        self.go("face")
        self._face_mode_set = False

    # -- flow callbacks
    def password_done(self):
        if self.in_manage:
            self.go("manage")
        else:
            self._open_face("enroll")

    def face_done(self):
        mode = self.pages["face"].mode
        if mode == "enroll":
            if self.in_manage:
                self.go("manage")
            else:
                self.go("options")
        else:
            self.go("manage")

    def face_cancelled(self):
        if self.in_manage:
            self.go("manage")

    def options_done(self):
        self.go("manage" if self.in_manage else "done")

    def manage_action(self, target: str):
        if target == "test":
            self._open_face("test")
        elif target == "rescan":
            self._open_face("enroll")
        elif target == "password":
            self.go("password")
        elif target == "options":
            self.go("options")
        elif target == "security":
            self.go("security")
        elif target == "logs":
            self.go("logs")
        elif target == "updates":
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl(
                "https://github.com/harinivaas442/lumen/releases/latest"
            ))

    def finish_setup(self):
        s = self.settings
        s.enrolled = store.load_credentials() is not None and store.load_gallery() is not None
        if winapi.IS_WIN:
            s.user_sid = winapi.current_user_sid() if s.enrolled else ""
            winapi.set_credential_provider_enabled(s.enrolled)
        s.save()
        self._start_hotkey_helper()
        self.close()

    def _start_hotkey_helper(self):
        """Ctrl+Shift+Win+F pause shortcut: run it now and at every sign-in."""
        if not (winapi.IS_WIN and not DEV):
            return
        try:
            winapi.set_autostart(True, winapi.hotkey_command(), "LumenHotkey")
            args = ([sys.executable, "--hotkey"] if getattr(sys, "frozen", False)
                    else [sys.executable, "-m", "lumen", "--hotkey"])
            subprocess.Popen(args, creationflags=0x08000000 | 0x00000008)  # no window, detached
        except Exception:
            pass

    def closeEvent(self, e):
        self.pages["face"].on_hide()
        super().closeEvent(e)


def run_ui(argv) -> int:
    app = QApplication(argv)
    theme.apply(app, Settings.load().theme)
    win = LumenWindow()
    win.show()
    return app.exec()
