"""Face detection + recognition (OpenCV YuNet detector, SFace recognizer).

Everything runs locally on the CPU. Only embeddings (128 numbers per sample)
are stored - never photos.
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import cv2
import numpy as np

from .config import models_dir

DETECTOR_FILE = "face_detection_yunet_2023mar.onnx"
RECOGNIZER_FILE = "face_recognition_sface_2021dec.onnx"


@dataclass
class Face:
    row: np.ndarray                    # raw YuNet row (15 floats)

    @property
    def box(self) -> tuple[int, int, int, int]:
        x, y, w, h = self.row[:4]
        return int(x), int(y), int(w), int(h)

    @property
    def score(self) -> float:
        return float(self.row[14])

    @property
    def landmarks(self) -> np.ndarray:  # (5,2): r-eye, l-eye, nose, r-mouth, l-mouth
        return self.row[4:14].reshape(5, 2)

    @property
    def area(self) -> float:
        return float(self.row[2] * self.row[3])


def pose_of(face: Face) -> tuple[float, float]:
    """Rough head pose from the 5 landmarks -> (yaw, pitch_ratio).

    yaw         : nose offset from the eye midpoint in eye-distances.
                  > 0 means the nose is toward the right of the *raw* image,
                  i.e. the person turned to *their* left.
    pitch_ratio : (nose - eyes) / (mouth - eyes); smaller when chin goes up.
    """
    re, le, nose, rm, lm = face.landmarks
    eye_mid = (re + le) / 2
    mouth_mid = (rm + lm) / 2
    eye_dist = max(float(np.linalg.norm(le - re)), 1e-3)
    yaw = float((nose[0] - eye_mid[0]) / eye_dist)
    denom = max(float(mouth_mid[1] - eye_mid[1]), 1e-3)
    pitch = float((nose[1] - eye_mid[1]) / denom)
    return yaw, pitch


class FaceEngine:
    def __init__(self, folder: Optional[Path] = None):
        folder = Path(folder) if folder else models_dir()
        det = folder / DETECTOR_FILE
        rec = folder / RECOGNIZER_FILE
        for p in (det, rec):
            if not p.exists():
                raise FileNotFoundError(f"Missing face model: {p}")
        self._det = cv2.FaceDetectorYN.create(str(det), "", (320, 320), 0.85, 0.3, 5000)
        self._rec = cv2.FaceRecognizerSF.create(str(rec), "")
        self._size = (0, 0)

    def detect(self, frame: np.ndarray) -> list[Face]:
        h, w = frame.shape[:2]
        if (w, h) != self._size:
            self._det.setInputSize((w, h))
            self._size = (w, h)
        _, rows = self._det.detect(frame)
        if rows is None:
            return []
        faces = [Face(r) for r in rows]
        faces.sort(key=lambda f: f.area, reverse=True)
        return faces

    def embed(self, frame: np.ndarray, face: Face) -> np.ndarray:
        aligned = self._rec.alignCrop(frame, face.row)
        feat = self._rec.feature(aligned).reshape(-1).astype(np.float32)
        n = float(np.linalg.norm(feat))
        return feat / n if n > 0 else feat


# ------------------------------------------------------------------ camera
class Camera:
    def __init__(self, index: int = 0):
        self.index = index
        self.cap = None
        self.error = ""
        self.backend = ""

    def open(self) -> bool:
        backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF] if sys.platform == "win32" else [cv2.CAP_ANY]
        self.error = ""
        for be in backends:
            cap = cv2.VideoCapture(self.index, be)
            if not cap.isOpened():
                cap.release()
                continue
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

            got_frame = False
            got_nonblank_frame = False
            for _ in range(12):
                ok, frame = cap.read()
                if ok and frame is not None and frame.size:
                    got_frame = True
                    if int(frame.max()) > 2:
                        got_nonblank_frame = True
                        break
                time.sleep(0.05)

            if got_nonblank_frame:
                self.cap = cap
                self.backend = "DirectShow" if be == cv2.CAP_DSHOW else \
                    "Media Foundation" if be == cv2.CAP_MSMF else "default"
                return True

            if got_frame:
                self.error = (
                    "The webcam is returning blank frames. Check its privacy shutter "
                    "and Windows camera access, then try again."
                )
            cap.release()

        if not self.error:
            self.error = (
                "Lumen couldn't get a picture from the webcam. Check Windows camera "
                "access and try selecting another camera."
            )
        return False

    def read(self) -> Optional[np.ndarray]:
        if not self.cap:
            return None
        ok, frame = self.cap.read()
        return frame if ok else None

    def close(self) -> None:
        if self.cap:
            self.cap.release()
            self.cap = None

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *a):
        self.close()


# ---------------------------------------------------------------- matching
def gallery_score(emb: np.ndarray, gallery: np.ndarray, k: int = 5) -> float:
    """Mean of the k best cosine similarities against the stored samples."""
    if len(gallery) == 0:
        return -1.0
    sims = gallery @ emb
    k = min(k, len(sims))
    top = np.partition(sims, -k)[-k:]
    return float(top.mean())


@dataclass
class ScanOutcome:
    ok: bool
    reason: str = ""
    score: float = 0.0
    embedding: Optional[np.ndarray] = None   # confident match -> auto-learn


def scan_for_owner(
    engine: FaceEngine,
    camera: Camera,
    gallery: np.ndarray,
    threshold: float,
    seconds: float,
    should_abort: Callable[[], bool] = lambda: False,
    on_frame: Callable[[np.ndarray, Optional[Face], float], None] | None = None,
    needed_hits: int = 3,
) -> ScanOutcome:
    """Look for the enrolled face for up to `seconds`.

    Success needs `needed_hits` consecutive matching frames, so one lucky
    frame can't unlock the PC."""
    t_end = time.monotonic() + seconds
    hits = 0
    last_reason = "I couldn't see a face."
    best = -1.0
    best_emb = None
    dark_frames = 0
    while time.monotonic() < t_end:
        if should_abort():
            return ScanOutcome(False, "Cancelled")
        frame = camera.read()
        if frame is None:
            time.sleep(0.03)
            last_reason = "Can't read the camera."
            continue
        if float(frame.mean()) < 35:
            dark_frames += 1
            last_reason = (
                "The webcam image is very dark. Check the privacy shutter and camera "
                "access, or add light in front of you."
            )
            if on_frame:
                on_frame(frame, None, 0.0)
            if dark_frames >= 30:
                return ScanOutcome(False, last_reason)
            continue
        dark_frames = 0
        faces = engine.detect(frame)
        if not faces:
            hits = 0
            last_reason = "I couldn't see a face."
            if on_frame:
                on_frame(frame, None, 0.0)
            continue
        face = faces[0]
        if face.box[2] < 80:
            hits = 0
            last_reason = "Move a little closer."
            if on_frame:
                on_frame(frame, face, 0.0)
            continue
        emb = engine.embed(frame, face)
        score = gallery_score(emb, gallery)
        if on_frame:
            on_frame(frame, face, score)
        if score >= threshold:
            hits += 1
            if score > best:
                best, best_emb = score, emb
            if hits >= needed_hits:
                return ScanOutcome(True, "Recognized", best, best_emb)
        else:
            hits = 0
            last_reason = "That didn't look like you."
    return ScanOutcome(False, last_reason, best)


# -------------------------------------------------------------- enrollment
BUCKETS = ["center", "left", "right", "up", "down"]
BUCKET_HINTS = {
    "center": "Look straight at the camera",
    "left": "Slowly turn your head to the left",
    "right": "Slowly turn your head to the right",
    "up": "Tilt your chin up a little",
    "down": "Tilt your chin down a little",
}


@dataclass
class EnrollState:
    count: int = 0
    target: int = 75
    hint: str = BUCKET_HINTS["center"]
    problem: str = ""
    face: Optional[Face] = None
    frame_size: tuple[int, int] = (640, 480)
    accepted: bool = False
    done: bool = False


@dataclass
class Enroller:
    """Collects `target` diverse face samples (default 75 = 5 poses x 15).

    Feed it camera frames; it decides which are good enough and which head
    pose each one covers."""

    engine: FaceEngine
    target: int = 75
    min_face_px: int = 110
    min_sharpness: float = 25.0
    min_gap_s: float = 0.12
    stall_s: float = 6.0
    samples: list = field(default_factory=list)
    _per_bucket: dict = field(default_factory=lambda: {b: 0 for b in BUCKETS})
    _base_yaw: float = 0.0
    _base_pitch: float = 0.6
    _center_pitches: list = field(default_factory=list)
    _center_yaws: list = field(default_factory=list)
    _last_t: float = 0.0
    _last_progress: float = field(default_factory=time.monotonic)
    _last_emb: Optional[np.ndarray] = None
    _anchor: Optional[np.ndarray] = None

    @property
    def quota(self) -> int:
        return max(1, self.target // len(BUCKETS))

    def _current_bucket(self) -> str:
        for b in BUCKETS:
            if self._per_bucket[b] < self.quota:
                return b
        return BUCKETS[-1]

    def _classify(self, yaw: float, pitch: float) -> str:
        if not self._center_pitches or len(self._center_pitches) < 5:
            return "center"
        dy = yaw - self._base_yaw
        dp = pitch - self._base_pitch
        if abs(dy) < 0.10 and abs(dp) < 0.06:
            return "center"
        if abs(dy) >= abs(dp) * 2.0:
            return "left" if dy > 0 else "right"
        return "down" if dp > 0 else "up"

    def feed(self, frame: np.ndarray) -> EnrollState:
        now = time.monotonic()
        want = self._current_bucket()
        st = EnrollState(count=len(self.samples), target=self.target,
                         hint=BUCKET_HINTS[want],
                         frame_size=(frame.shape[1], frame.shape[0]))
        if len(self.samples) >= self.target:
            st.done = True
            st.hint = "All done"
            return st

        if float(frame.mean()) < 45:
            st.problem = "It's a bit dark - turn on a light"
            return st
        faces = self.engine.detect(frame)
        if not faces:
            st.problem = "I can't see your face"
            return st
        if len(faces) > 1 and faces[1].area > 0.4 * faces[0].area:
            st.problem = "Only one person in the frame, please"
            st.face = faces[0]
            return st
        face = faces[0]
        st.face = face
        if face.score < 0.9:
            st.problem = "Hold still"
            return st
        x, y, w, h = face.box
        if w < self.min_face_px:
            st.problem = "Move a little closer"
            return st
        if x < 0 or y < 0 or x + w > frame.shape[1] or y + h > frame.shape[0]:
            st.problem = "Keep your whole face in the frame"
            return st

        crop = frame[max(y, 0):y + h, max(x, 0):x + w]
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, (112, 112))
        if cv2.Laplacian(gray, cv2.CV_64F).var() < self.min_sharpness:
            st.problem = "Hold still - the picture is blurry"
            return st

        if now - self._last_t < self.min_gap_s:
            return st

        yaw, pitch = pose_of(face)
        bucket = self._classify(yaw, pitch)

        # Accept a sample if its pose bucket still has room. If the person is
        # stuck (stall_s without progress) take any good frame into the
        # bucket we're waiting for, so setup can always finish.
        stalled = (now - self._last_progress) > self.stall_s
        has_room = self._per_bucket[bucket] < self.quota
        if not has_room and not stalled:
            return st                      # guiding, not an error

        emb = self.engine.embed(frame, face)
        # all samples must be the same person as the first ones
        if self._anchor is not None and float(self._anchor @ emb) < 0.30:
            st.problem = "That doesn't look like the same person"
            return st
        if self._last_emb is not None and float(self._last_emb @ emb) > 0.998:
            return st                      # practically identical frame

        if bucket == "center":
            self._center_pitches.append(pitch)
            self._center_yaws.append(yaw)
            if len(self._center_pitches) >= 5:
                self._base_pitch = float(np.median(self._center_pitches))
                self._base_yaw = float(np.median(self._center_yaws))

        target_bucket = bucket if self._per_bucket[bucket] < self.quota else want
        self._per_bucket[target_bucket] += 1
        self.samples.append(emb)
        if self._anchor is None and len(self.samples) >= 3:
            a = np.mean(self.samples, axis=0)
            self._anchor = a / np.linalg.norm(a)
        self._last_emb = emb
        self._last_t = now
        self._last_progress = now
        st.count = len(self.samples)
        st.accepted = True
        st.hint = BUCKET_HINTS[self._current_bucket()]
        st.done = st.count >= self.target
        return st

    def gallery(self) -> np.ndarray:
        return np.stack(self.samples).astype(np.float32) if self.samples else \
            np.zeros((0, 128), np.float32)
