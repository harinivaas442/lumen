"""Lumen setup + manage window."""
from __future__ import annotations

import json
import os
import subprocess
import sys

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QHBoxLayout, QLabel,
                               QGridLayout, QLineEdit, QMainWindow, QPushButton,
                               QSizePolicy, QSpacerItem, QVBoxLayout, QWidget,
                               QPlainTextEdit, QScrollArea, QFileDialog, QMessageBox)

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
    """Responsive, scroll-safe page content used by the full-window shell."""

    def __init__(self, win: "LumenWindow"):
        super().__init__()
        self.setObjectName("page")
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea(self)
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("pageContent")
        row = QHBoxLayout(content)
        row.setContentsMargins(30, 28, 30, 28)
        row.addStretch(1)
        holder = QWidget()
        holder.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        holder.setMaximumWidth(1080)
        self.col = QVBoxLayout(holder)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(18)
        row.addWidget(holder, 1)
        row.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

    def on_show(self):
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
            "A face sign-in option for the real Windows sign-in screen.", "subtitle"))
        self.col.addSpacing(14)

        for head, body in [
            ("Works at Windows sign-in",
             "Choose Lumen under Sign-in options alongside your normal PIN or password."),
            ("Private by design",
             "Face matching runs locally. Lumen stores face embeddings, not source photos."),
            ("Built for an RGB webcam",
             "No infrared camera is required, but ordinary webcams have anti-spoofing limits."),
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
            "Lumen needs your Windows account password to submit the credential "
            "after a successful face match at the Windows sign-in screen.", "subtitle"))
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
            "The credential is protected with Windows DPAPI on this PC. Local "
            "administrators and SYSTEM remain trusted. Keep your normal PIN or "
            "password available as a fallback.", "caption"))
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




# --------------------------------------------------------------- setup guide
class SetupGuidePage(Page):
    """Persistent, actionable checklist for first-time setup and recovery."""
    def __init__(self, win):
        super().__init__(win)
        self.col.addWidget(label("Setup guide", "title", center=False))
        self.col.addWidget(label(
            "A clear path from first install to a tested sign-in. Return here whenever you need a refresher.",
            "subtitle", center=False))
        self.summary = label("", "caption", center=False)
        self.col.addWidget(self.summary)
        self.steps = []
        definitions = [
            ("account", "01", "Confirm your Windows account",
             "Lumen uses the currently signed-in Windows account. Keep your existing PIN or password available."),
            ("password", "02", "Protect your sign-in credential",
             "Verify and save the Windows account password. This build uses Windows DPAPI, not a TPM-sealed vault."),
            ("face", "03", "Enroll your face",
             "Capture guided multi-pose samples with your RGB webcam. Enrollment does not retain the source camera frames."),
            ("test", "04", "Run a recognition test",
             "Check camera framing and confirm that your enrolled profile is recognized before lock-screen testing."),
            ("lock", "05", "Test Windows sign-in in a VM",
             "Lock the VM, select Lumen, test success and failure, then verify your normal PIN/password fallback."),
        ]
        for key, number, title, detail in definitions:
            frame, layout = card()
            layout.setContentsMargins(18, 14, 18, 14)
            top = QHBoxLayout()
            badge = QLabel(number)
            badge.setObjectName("guideNumber")
            badge.setFixedWidth(34)
            name = QLabel(title)
            name.setObjectName("rowtitle")
            top.addWidget(badge)
            top.addWidget(name, 1)
            status = QLabel("NOT STARTED")
            status.setObjectName("guideStatus")
            top.addWidget(status)
            layout.addLayout(top)
            desc = QLabel(detail)
            desc.setObjectName("rowdesc")
            desc.setWordWrap(True)
            layout.addWidget(desc)
            action = QPushButton("Open")
            action.setObjectName("tile")
            action.setCursor(Qt.PointingHandCursor)
            action.clicked.connect(lambda _=False, k=key: self._open_step(k))
            layout.addWidget(action, 0, Qt.AlignRight)
            self.col.addWidget(frame)
            self.steps.append((key, status, action))
        self.col.addWidget(label(
            "Security note: Lumen is experimental. RGB face matching is not Windows Hello, "
            "and this build does not include WinFace's anti-spoofing or TPM vault. "
            "Keep your normal Windows sign-in methods enabled.",
            "caption", center=False))

    def on_show(self):
        s = self.win.settings
        enrolled = bool(s.enrolled and store.load_gallery() is not None)
        creds = store.load_credentials() is not None
        complete = 0
        for key, status, action in self.steps:
            done = (key == "password" and creds) or (key in ("face", "test") and enrolled)
            status.setText("COMPLETE" if done else "NEEDS ATTENTION")
            status.setProperty("state", "complete" if done else "pending")
            status.style().unpolish(status)
            status.style().polish(status)
            complete += int(done)
            action.setText({
                "account": "Review account",
                "password": "Review credential" if creds else "Set up credential",
                "face": "Improve face model" if enrolled else "Start enrollment",
                "test": "Run test",
                "lock": "View VM test steps",
            }[key])
        self.summary.setText(
            f"{complete} of 5 setup checks recorded. The Windows lock-screen test must be completed manually in a disposable VM.")

    def _open_step(self, key):
        if key == "account":
            self.win.go("credentials")
        elif key == "password":
            self.win.go("credentials")
        elif key == "face":
            self.win.manage_action("rescan")
        elif key == "test":
            self.win._open_face("test")
        elif key == "lock":
            QMessageBox.information(
                self, "Windows VM test",
                "1. Take a VM snapshot and confirm you can sign in with your Windows password.\\n"
                "2. Press Win + L and choose Lumen under Sign-in options.\\n"
                "3. Test a successful face match, then a failed match.\\n"
                "4. Confirm PIN/password sign-in still works, then restart and repeat.\\n"
                "5. If sign-in becomes unreliable, restore the VM snapshot or use Windows recovery to disable Lumen.")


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
            [("black", "Black"), ("white", "White"), ("dark", "Dark"),
             ("light", "Light"), ("slate", "Slate")], s.theme)
        cl.addWidget(self.appearance)
        cl.addWidget(sep())

        # strictness
        cl.addSpacing(10)
        cl.addWidget(label("Recognition", "rowtitle", center=False))
        self.seg = Segmented([("relaxed", "Relaxed"), ("balanced", "Balanced"),
                              ("strict", "Strict")], s.strictness)
        cl.addWidget(self.seg)
        cl.addWidget(label("Relaxed unlocks more easily. Strict requires a closer match, "
                           "but does not prevent photo or video spoofing.",
                           "rowdesc", center=False))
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

        # scan duration
        row = QHBoxLayout()
        v = QVBoxLayout()
        v.setSpacing(1)
        v.addWidget(label("Recognition timeout", "rowtitle", center=False))
        v.addWidget(label("Seconds to look for your face in each attempt.", "rowdesc", center=False))
        row.addLayout(v, 1)
        self.scan_seconds = Stepper(int(round(s.scan_seconds)), 1, 30)
        row.addWidget(self.scan_seconds)
        w = QWidget(); w.setLayout(row)
        row.setContentsMargins(0, 10, 0, 10)
        cl.addWidget(w)
        cl.addWidget(sep())

        # camera index
        row = QHBoxLayout()
        v = QVBoxLayout()
        v.setSpacing(1)
        v.addWidget(label("Webcam device index", "rowtitle", center=False))
        v.addWidget(label("Use 0 for the default webcam; change this if you have multiple cameras.", "rowdesc", center=False))
        row.addLayout(v, 1)
        self.camera_index = Stepper(s.camera_index, 0, 9)
        row.addWidget(self.camera_index)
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
        self.scan_seconds.setValue(int(round(s.scan_seconds)))
        self.camera_index.setValue(s.camera_index)
        self.learn.setChecked(s.auto_learn)
        self.btn.setText("Continue" if not self.win.in_manage else "Save")

    def _save(self):
        s = self.win.settings
        s.theme = self.appearance.value() or "light"
        s.strictness = self.seg.value() or "balanced"
        s.auto_retries = self.retries.value()
        s.scan_seconds = float(self.scan_seconds.value())
        s.camera_index = self.camera_index.value()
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
            "Press Win + L or restart Windows, then choose Lumen under Sign-in "
            "options. If the scan misses you, select Try again or use your normal "
            "Windows PIN or password.", "subtitle"))
        self.col.addWidget(label(
            "Lumen's scanner starts from the sign-in flow. The camera is used only "
            "while a face scan is requested.", "caption"))
        self.col.addStretch(2)
        b = primary("Done")
        b.clicked.connect(win.finish_setup)
        self.col.addWidget(b)


# ------------------------------------------------------------------ home
class ManagePage(Page):
    """Home dashboard: enrollment state first, then direct actions (no recents)."""
    def __init__(self, win):
        super().__init__(win)
        self.col.addWidget(label("Home", "title", center=False))
        self.col.addWidget(label(
            "Your face sign-in status and the controls you use most.", "subtitle",
            center=False))

        enrollment_card, ec = card()
        ec.setContentsMargins(22, 16, 22, 16)
        row = QHBoxLayout()
        info = QVBoxLayout()
        info.setSpacing(5)
        self.enrollment = label("Face not enrolled", "rowtitle", center=False)
        self.enrollment_detail = label(
            "Complete face enrollment to enable the Lumen sign-in tile.",
            "rowdesc", center=False)
        info.addWidget(self.enrollment)
        info.addWidget(self.enrollment_detail)
        row.addLayout(info, 1)
        self.enroll_button = QPushButton("Start enrollment")
        self.enroll_button.setObjectName("primary")
        self.enroll_button.clicked.connect(lambda: win.manage_action("rescan"))
        row.addWidget(self.enroll_button)
        ec.addLayout(row)
        self.col.addWidget(enrollment_card)

        self.status = label("", "rowdesc", center=False)
        self.col.addWidget(self.status)
        self.safety_reset = QPushButton("Re-enable after safety pause")
        self.safety_reset.setObjectName("tile")
        self.safety_reset.clicked.connect(self._reset_safety_pause)
        self.col.addWidget(self.safety_reset)

        self.paused_box = QWidget()
        pb = QVBoxLayout(self.paused_box)
        pb.setContentsMargins(0, 0, 0, 0)
        pb.addWidget(label(
            "Face unlock is paused. Type your Windows password to turn it on again.",
            "caption", center=False))
        self.resume_pw = QLineEdit()
        self.resume_pw.setEchoMode(QLineEdit.Password)
        self.resume_pw.setPlaceholderText("Windows password")
        self.resume_pw.returnPressed.connect(self._resume)
        pb.addWidget(self.resume_pw)
        self.resume_msg = label("", "caption", center=False)
        pb.addWidget(self.resume_msg)
        rb = primary("Turn face unlock back on")
        rb.clicked.connect(self._resume)
        pb.addWidget(rb)
        self.col.addWidget(self.paused_box)

        self.col.addWidget(label("Quick actions", "rowtitle", center=False))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        actions = [
            ("Test Face Unlock", "test"),
            ("Security & privacy", "security"),
            ("Settings", "options"),
            ("Diagnostics & logs", "logs"),
            ("Improve face model", "rescan"),
            ("Credentials", "credentials"),
        ]
        for i, (text, target) in enumerate(actions):
            b = QPushButton(text)
            b.setObjectName("tile")
            b.setMinimumHeight(64)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, t=target: win.manage_action(t))
            grid.addWidget(b, i // 2, i % 2)
        self.col.addLayout(grid)
        self.col.addWidget(label(
            "Lumen keeps Windows Hello, PIN and password sign-in available. "
            "To remove Lumen, use Settings > Apps > Installed apps.",
            "caption", center=False))

    def on_show(self):
        s = self.win.settings
        enrolled = bool(s.enrolled and store.load_gallery() is not None)
        self.enrollment.setText("Face enrolled" if enrolled else "Face not enrolled")
        self.enrollment_detail.setText(
            "Your face profile is saved on this PC."
            if enrolled else "Complete face enrollment to enable the Lumen sign-in tile.")
        self.enroll_button.setText("Improve face model" if enrolled else "Start enrollment")
        if enrolled and winapi.IS_WIN and not s.user_sid:
            s.user_sid = winapi.current_user_sid()
            winapi.set_credential_provider_enabled(True)
            s.save()
        crashed = guard.is_disabled()
        if crashed:
            self.status.setText(
                "Face unlock switched itself off after the Windows sign-in screen crashed twice.")
        elif s.auto_disabled:
            self.status.setText("Face unlock was paused after repeated scan errors.")
        else:
            self.status.setText("Face unlock is on." if enrolled else "Setup isn't finished.")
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


# -------------------------------------------------------------- credentials
class CredentialsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        self.col.addWidget(label("Credentials", "title", center=False))
        self.col.addWidget(label(
            "Manage the Windows account credential used after a successful face match.",
            "subtitle", center=False))
        c, cl = card()
        cl.setContentsMargins(22, 16, 22, 16)
        d, u = winapi.current_user()
        cl.addWidget(label("Windows account", "rowtitle", center=False))
        cl.addWidget(label(f"{d}\\{u}", "rowdesc", center=False))
        cl.addWidget(sep())
        self.vault_status = label("", "rowtitle", center=False)
        self.vault_detail = label("", "rowdesc", center=False)
        cl.addWidget(self.vault_status)
        cl.addWidget(self.vault_detail)
        self.col.addWidget(c)
        update = primary("Update Windows password")
        update.clicked.connect(lambda: win.manage_action("password"))
        self.col.addWidget(update)
        delete = QPushButton("Delete face profile")
        delete.setObjectName("tile")
        delete.clicked.connect(self.delete_profile)
        self.col.addWidget(delete)
        self.col.addWidget(label(
            "Deleting the profile disables Lumen sign-in and removes the local face template and saved credential. "
            "Use Update Windows password after changing your Windows account password.",
            "caption", center=False))

    def on_show(self):
        saved = store.load_credentials() is not None
        self.vault_status.setText("Credential saved" if saved else "No credential saved")
        self.vault_detail.setText(
            "Protected locally with Windows DPAPI. SYSTEM and local administrators are trusted."
            if saved else "Enter your Windows password to finish setting up face sign-in.")

    def delete_profile(self):
        answer = QMessageBox.question(
            self, "Delete Lumen face profile",
            "This removes your saved face template and Lumen's local Windows credential. "
            "Your Windows PIN and password remain available. Continue?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        try:
            if winapi.IS_WIN:
                winapi.set_credential_provider_enabled(False)
            store.delete_gallery()
            store.delete_credentials()
            self.win.settings.enrolled = False
            self.win.settings.user_sid = ""
            self.win.settings.auto_disabled = False
            self.win.settings.consecutive_scan_errors = 0
            self.win.settings.save()
            self.win.in_manage = False
            self.win.go("manage")
        except Exception as e:
            QMessageBox.warning(
                self, "Couldn't delete profile",
                f"Lumen couldn't finish deleting the profile: {e}")


# ------------------------------------------------------------ customization
class CustomizationPage(Page):
    """Built-in appearance presets plus portable community theme-preset files."""
    THEMES = [("black", "Black"), ("white", "White"), ("dark", "Dark"),
              ("light", "Light"), ("slate", "Slate")]

    def __init__(self, win):
        super().__init__(win)
        self.col.addWidget(label("Customization", "title", center=False))
        self.col.addWidget(label(
            "Choose a look, then export a small theme preset that the community can share.",
            "subtitle", center=False))
        c, cl = card()
        cl.setContentsMargins(22, 16, 22, 16)
        cl.addWidget(label("Appearance preset", "rowtitle", center=False))
        self.appearance = Segmented(self.THEMES, win.settings.theme)
        cl.addWidget(self.appearance)
        self.col.addWidget(c)

        community, cc = card()
        community.setContentsMargins(22, 16, 22, 16)
        cc.addWidget(label("Community theme presets", "rowtitle", center=False))
        cc.addWidget(label(
            "Import or export a .lumentheme.json file. This first format shares "
            "the base palette; custom artwork and animation packs can be added "
            "through future community template versions.",
            "rowdesc", center=False))
        actions = QHBoxLayout()
        export_btn = QPushButton("Export preset")
        export_btn.setObjectName("tile")
        export_btn.clicked.connect(self.export_theme)
        import_btn = QPushButton("Import preset")
        import_btn.setObjectName("tile")
        import_btn.clicked.connect(self.import_theme)
        actions.addWidget(export_btn)
        actions.addWidget(import_btn)
        cc.addLayout(actions)
        self.col.addWidget(community)
        self.message = label("", "caption", center=False)
        self.col.addWidget(self.message)
        apply_btn = primary("Apply appearance")
        apply_btn.clicked.connect(self.apply_theme)
        self.col.addWidget(apply_btn)

    def on_show(self):
        self.appearance.set_value(self.win.settings.theme)

    def apply_theme(self):
        self.win.settings.theme = self.appearance.value() or "light"
        self.win.settings.save()
        theme.apply(QApplication.instance(), self.win.settings.theme)
        for widget in QApplication.instance().allWidgets():
            widget.update()
        self.message.setText("Appearance updated.")

    def export_theme(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Lumen theme preset", "Lumen-Theme.lumentheme.json",
            "Lumen theme presets (*.lumentheme.json)")
        if not path:
            return
        payload = {"format": "lumen-theme", "version": 1,
                   "name": self.appearance.value().title(),
                   "palette": self.appearance.value()}
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            self.message.setText("Theme preset exported.")
        except OSError as e:
            self.message.setText(f"Couldn't export preset: {e}")

    def import_theme(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Lumen theme preset", "",
            "Lumen theme presets (*.lumentheme.json)")
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            palette = payload.get("palette")
            if payload.get("format") != "lumen-theme" or payload.get("version") != 1:
                raise ValueError("Unsupported theme preset format.")
            if palette not in {x[0] for x in self.THEMES}:
                raise ValueError("This preset uses an unknown palette.")
            self.appearance.set_value(palette)
            self.message.setText(f"Imported {payload.get('name', 'theme preset')}. Apply to use it.")
        except (OSError, ValueError, TypeError) as e:
            self.message.setText(f"Couldn't import preset: {e}")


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


# -------------------------------------------------------------------- about
class AboutPage(Page):
    """Product identity and safe-use guidance."""
    def __init__(self, win):
        super().__init__(win)
        from .. import __version__
        self.col.addWidget(label("About Lumen", "title", center=False))
        self.col.addWidget(label(
            "A local RGB-webcam face sign-in option for Windows.",
            "subtitle", center=False))
        details, layout = card()
        layout.setContentsMargins(20, 16, 20, 16)
        layout.addWidget(label("Lumen", "rowtitle", center=False))
        layout.addWidget(label(f"Version {__version__}", "rowdesc", center=False))
        layout.addWidget(label(
            "Lumen adds a separate Windows Credential Provider sign-in tile. "
            "It does not replace Windows PIN or password sign-in.",
            "rowdesc", center=False))
        self.col.addWidget(details)
        safety, safe_layout = card()
        safe_layout.setContentsMargins(20, 16, 20, 16)
        safe_layout.addWidget(label("Before using lock-screen sign-in", "rowtitle", center=False))
        safe_layout.addWidget(label(
            "Test in a disposable virtual machine first. RGB face matching in this "
            "build does not include liveness or anti-spoofing, and the credential "
            "vault uses Windows DPAPI rather than TPM-sealed storage. Keep a working "
            "Windows password and recovery path.",
            "rowdesc", center=False))
        self.col.addWidget(safety)
        release = QPushButton("View Lumen releases")
        release.setObjectName("tile")
        release.clicked.connect(lambda: win.manage_action("updates"))
        self.col.addWidget(release)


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
        self.setMinimumSize(900, 620)
        self.resize(1180, 780)

        icon = QPixmap(128, 128)
        icon.fill(Qt.transparent)
        p = QPainter(icon)
        paint_glyph(p, QRectF(4, 4, 120, 120))
        p.end()
        self.setWindowIcon(QIcon(icon))

        root = QWidget()
        root.setObjectName("root")
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(248)
        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(16, 20, 16, 18)
        sidebar_layout.setSpacing(8)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(2, 2, 2, 18)
        brand_icon = Glyph(34)
        brand_name = QLabel("Lumen")
        brand_name.setObjectName("brandName")
        brand_row.addWidget(brand_icon)
        brand_row.addWidget(brand_name)
        brand_row.addStretch(1)
        sidebar_layout.addLayout(brand_row)

        self.nav_sections = []
        self.nav_buttons = {}
        self.nav_icons = {
            "home": "⌂", "faces": "◉", "password": "▣", "guide": "✓",
            "test": "◎", "security": "◈", "settings": "⚙", "logs": "≡",
            "credentials": "▤", "customization": "✦", "about": "ⓘ",
        }
        nav_groups = [
            ("WORKSPACE", [("home", "Home"), ("faces", "Faces"),
                           ("password", "Password"), ("guide", "Setup guide"),
                           ("test", "Test"), ("security", "Security"),
                           ("settings", "Settings"), ("logs", "Logs")]),
            ("ACCOUNT", [("credentials", "Credentials")]),
            ("APPEARANCE", [("customization", "Customization")]),
            ("LUMEN", [("about", "About")]),
        ]
        for section_name, items in nav_groups:
            section = QLabel(section_name)
            section.setObjectName("navSection")
            section.setContentsMargins(8, 14, 0, 5)
            sidebar_layout.addWidget(section)
            self.nav_sections.append(section)
            for key, title in items:
                button = QPushButton(f"{self.nav_icons[key]}   {title}")
                button.setObjectName("navItem")
                button.setCheckable(True)
                button.setMinimumHeight(42)
                button.setCursor(Qt.PointingHandCursor)
                button.setToolTip(title)
                button.clicked.connect(
                    lambda _=False, target=key: self._navigate(target))
                sidebar_layout.addWidget(button)
                self.nav_buttons[key] = (button, title)
        sidebar_layout.addStretch(1)
        self.sidebar_state = QLabel("ON-DEVICE  ·  LOCAL")
        self.sidebar_state.setObjectName("sidebarState")
        sidebar_layout.addWidget(self.sidebar_state)
        self.collapse_button = QPushButton("‹   Collapse sidebar")
        self.collapse_button.setObjectName("sidebarToggle")
        self.collapse_button.setCursor(Qt.PointingHandCursor)
        self.collapse_button.clicked.connect(self.toggle_sidebar)
        sidebar_layout.addWidget(self.collapse_button)
        shell.addWidget(self.sidebar)

        self.main_area = QWidget()
        main_v = QVBoxLayout(self.main_area)
        main_v.setContentsMargins(0, 0, 0, 0)
        main_v.setSpacing(0)
        header = QWidget()
        header.setObjectName("appHeader")
        header_row = QGridLayout(header)
        header_row.setContentsMargins(30, 16, 30, 12)
        header_row.setHorizontalSpacing(12)
        header_row.setColumnStretch(0, 1)
        header_row.setColumnStretch(2, 1)
        self.page_title = QLabel("Home")
        self.page_title.setObjectName("pageHeaderTitle")
        header_row.addWidget(self.page_title, 0, 0, Qt.AlignLeft | Qt.AlignVCenter)
        self.island = StatusIsland()
        header_row.addWidget(self.island, 0, 1, Qt.AlignCenter)
        self.header_toggle = QPushButton("☰")
        self.header_toggle.setObjectName("headerToggle")
        self.header_toggle.setFixedSize(40, 36)
        self.header_toggle.setToolTip("Collapse or expand sidebar")
        self.header_toggle.clicked.connect(self.toggle_sidebar)
        header_row.addWidget(self.header_toggle, 0, 2, Qt.AlignRight | Qt.AlignVCenter)
        main_v.addWidget(header)

        self.stack = FadeStack()
        self.pages: dict[str, Page] = {
            "welcome": WelcomePage(self),
            "password": PasswordPage(self),
            "face": FacePage(self),
            "options": OptionsPage(self),
            "done": DonePage(self),
            "manage": ManagePage(self),
            "guide": SetupGuidePage(self),
            "security": SecurityPage(self),
            "logs": LogsPage(self),
            "credentials": CredentialsPage(self),
            "customization": CustomizationPage(self),
            "about": AboutPage(self),
        }
        for pg in self.pages.values():
            self.stack.addWidget(pg)
        main_v.addWidget(self.stack, 1)

        self.dots = QLabel()
        self.dots.setAlignment(Qt.AlignCenter)
        self.dots.setObjectName("caption")
        self.dots.setContentsMargins(0, 0, 0, 12)
        main_v.addWidget(self.dots)
        shell.addWidget(self.main_area, 1)
        self.setCentralWidget(root)


        self.go("manage" if self.in_manage else "welcome")

    def _toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def toggle_sidebar(self):
        collapsed = self.sidebar.width() > 100
        self.sidebar.setFixedWidth(76 if collapsed else 248)
        for section in self.nav_sections:
            section.setVisible(not collapsed)
        for key, (button, title) in self.nav_buttons.items():
            button.setText(self.nav_icons[key] if collapsed else
                           f"{self.nav_icons[key]}   {title}")
            button.setToolTip(title)
        self.collapse_button.setText("›" if collapsed else "‹   Collapse sidebar")
        self.header_toggle.setToolTip(
            "Expand sidebar" if collapsed else "Collapse sidebar")

    def _navigate(self, target: str):
        if target == "home":
            self.go("manage")
        elif target == "faces":
            self.go("manage")
        elif target == "password":
            self._password_return = "credentials"
            self.go("password")
        elif target == "about":
            self.go("about")
        elif target == "guide":
            self.go("guide")
        elif target == "test":
            self._open_face("test")
        elif target == "security":
            self.go("security")
        elif target == "settings":
            self.go("options")
        elif target == "logs":
            self.go("logs")
        elif target == "credentials":
            self.go("credentials")
        elif target == "customization":
            self.go("customization")

    # -- navigation
    def go(self, name: str):
        cur = self.stack.currentWidget()
        if isinstance(cur, Page):
            cur.on_hide()
        pg = self.pages[name]
        self.current = name
        page_titles = {
            "welcome": "Welcome", "password": "Credentials", "face": "Face enrollment",
            "options": "Settings", "done": "Setup complete", "manage": "Home",
            "security": "Security", "logs": "Logs", "credentials": "Credentials",
            "customization": "Customization", "guide": "Setup guide",
            "about": "About Lumen",
        }
        self.page_title.setText(page_titles.get(name, "Lumen"))
        selected = {
            "manage": "home", "guide": "guide", "security": "security", "options": "settings",
            "logs": "logs", "credentials": "credentials",
            "customization": "customization", "about": "about",
            "password": "password",
        }.get(name)
        if name == "face" and self.pages["face"].mode == "test":
            selected = "test"
        for key, (button, _title) in self.nav_buttons.items():
            button.setChecked(key == selected)
        island_states = {
            "welcome": ("WELCOME", False),
            "password": ("ACCOUNT SETUP", False),
            "face": ("FACE SETUP", False),
            "options": ("PREFERENCES", False),
            "done": ("SETUP COMPLETE", False),
            "manage": ("HOME", False),
            "guide": ("SETUP GUIDE", False),
            "security": ("SECURITY", False),
            "logs": ("DIAGNOSTICS", False),
            "credentials": ("CREDENTIALS", False),
            "customization": ("CUSTOMIZATION", False),
            "about": ("ABOUT LUMEN", False),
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
            target = getattr(self, "_password_return", "manage")
            self._password_return = "manage"
            self.go(target)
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
            self._password_return = "credentials"
            self.go("password")
        elif target == "credentials":
            self.go("credentials")
        elif target == "customization":
            self.go("customization")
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
