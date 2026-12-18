"""Camera work happens off the UI thread."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from ..faceengine import Camera, Enroller, FaceEngine, scan_for_owner


def to_qimage(frame: np.ndarray) -> QImage:
    """BGR frame -> mirrored RGB QImage (so it behaves like a mirror)."""
    rgb = np.ascontiguousarray(frame[:, ::-1, ::-1])
    h, w, _ = rgb.shape
    return QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()


class EnrollWorker(QThread):
    frame = Signal(QImage)
    state = Signal(object)        # EnrollState
    finished_ok = Signal(object)  # (N,128) gallery
    failed = Signal(str)

    def __init__(self, camera_index: int, target: int = 75, parent=None):
        super().__init__(parent)
        self.camera_index = camera_index
        self.target = target
        self._stop = False

    def stop(self):
        self._stop = True
        self.wait(3000)

    def run(self):
        try:
            engine = FaceEngine()
        except Exception as e:  # missing models etc.
            self.failed.emit(f"Couldn't load the face models.\n{e}")
            return
        cam = Camera(self.camera_index)
        if not cam.open():
            self.failed.emit(cam.error or
                             "Couldn't open the camera. Check Windows camera access.")
            return
        enroller = Enroller(engine, target=self.target)
        try:
            while not self._stop:
                f = cam.read()
                if f is None:
                    self.msleep(20)
                    continue
                self.frame.emit(to_qimage(f))
                st = enroller.feed(f)
                self.state.emit(st)
                if st.done:
                    self.finished_ok.emit(enroller.gallery())
                    return
        finally:
            cam.close()


class TestWorker(QThread):
    frame = Signal(QImage, object, object)
    result = Signal(object)       # ScanOutcome
    failed = Signal(str)

    def __init__(self, camera_index: int, gallery: np.ndarray, threshold: float,
                 seconds: float = 10.0, parent=None):
        super().__init__(parent)
        self.camera_index = camera_index
        self.gallery = gallery
        self.threshold = threshold
        self.seconds = seconds
        self._stop = False

    def stop(self):
        self._stop = True
        self.wait(3000)

    def run(self):
        try:
            engine = FaceEngine()
        except Exception as e:
            self.failed.emit(f"Couldn't load the face models.\n{e}")
            return
        cam = Camera(self.camera_index)
        if not cam.open():
            self.failed.emit(cam.error or
                             "Couldn't open the camera. Check Windows camera access.")
            return
        try:
            out = scan_for_owner(
                engine, cam, self.gallery, self.threshold, self.seconds,
                should_abort=lambda: self._stop,
                on_frame=lambda fr, face, score: self.frame.emit(
                    to_qimage(fr),
                    face.box if face is not None else None,
                    (fr.shape[1], fr.shape[0])))
            self.result.emit(out)
        finally:
            cam.close()
