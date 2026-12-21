"""Logic tests that run anywhere (fake camera + fake face models)."""
import os
import sys
import tempfile
import time

import cv2
import numpy as np

os.environ["APPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from lumen import agent, store  # noqa: E402
from lumen.config import Settings  # noqa: E402
from lumen.faceengine import (Enroller, Face, gallery_score,  # noqa: E402
                              Camera, scan_for_owner)
from lumen.ui.widgets import FaceRing, PoseGuide, StatusIsland  # noqa: E402

RNG = np.random.default_rng(1)
ME = RNG.normal(size=128).astype(np.float32)
ME /= np.linalg.norm(ME)
OTHER = RNG.normal(size=128).astype(np.float32)
OTHER /= np.linalg.norm(OTHER)


def person(identity, noise=0.25):
    v = identity + RNG.normal(size=128).astype(np.float32) * noise / np.sqrt(128)
    return v / np.linalg.norm(v)


def face_row(yaw=0.0, pitch=0.6, w=200, score=0.98):
    x, y, h = 150, 100, w
    re = np.array([x + .3 * w, y + .35 * h])
    le = np.array([x + .7 * w, y + .35 * h])
    eye_d = np.linalg.norm(le - re)
    eye_mid = (re + le) / 2
    mouth_y = y + .75 * h
    nose = np.array([eye_mid[0] + yaw * eye_d,
                     eye_mid[1] + pitch * (mouth_y - eye_mid[1])])
    rm = np.array([x + .38 * w, mouth_y])
    lm = np.array([x + .62 * w, mouth_y])
    row = np.concatenate([[x, y, w, h], re, le, nose, rm, lm, [score]]).astype(np.float32)
    return Face(row)


class FakeEngine:
    def __init__(self):
        self.next_face = face_row()
        self.identity = ME
        self.present = True

    def detect(self, frame):
        return [self.next_face] if self.present else []

    def embed(self, frame, face):
        return person(self.identity)


def textured_frame():
    return RNG.integers(60, 200, size=(480, 640, 3), dtype=np.uint8)


class FakeCamera:
    def __init__(self, idx=0):
        self.opened = False

    def open(self):
        self.opened = True
        return True

    def read(self):
        return textured_frame()

    def close(self):
        self.opened = False


class DarkCamera(FakeCamera):
    def read(self):
        return np.zeros((480, 640, 3), dtype=np.uint8)


def test_enrollment_reaches_75_and_covers_poses():
    eng = FakeEngine()
    en = Enroller(eng, min_gap_s=0.0, stall_s=0.0001)
    poses = [(0, .6), (.25, .6), (-.25, .6), (0, .45), (0, .75)]
    n = 0
    seen = set()
    for i in range(2000):
        # user slowly moves through poses; first 15 centred
        yaw, pitch = poses[min(4, i // 40 % 5)]
        eng.next_face = face_row(yaw, pitch)
        st = en.feed(textured_frame())
        seen.add(st.hint)
        if st.done:
            n = st.count
            break
    assert n == 75, n
    assert en.gallery().shape == (75, 128)
    assert len(seen) >= 3, seen


def test_pose_guide_tracks_head_direction_and_sample_progress():
    from PySide6.QtWidgets import QApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    guide = PoseGuide()
    guide.set_progress("Slowly turn your head to the left", 30)
    assert guide.active_step == 1
    assert guide.completed_steps == 2
    guide.set_progress("Tilt your chin up a little", 74)
    assert guide.active_step == 3
    assert guide.completed_steps == 4
    guide.set_progress("Tilt your chin down a little", 75)
    assert guide.active_step == 4
    assert guide.completed_steps == 5
    guide.close()
    app.processEvents()


def test_status_island_updates_state_and_animates_width():
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    island = StatusIsland()
    island.show()
    island.set_status("Capturing 24 / 75", True)
    QTest.qWait(420)
    assert island.active
    assert island.status_text == "CAPTURING 24 / 75"
    assert 280 <= island.width() <= 286

    island.set_status("Face saved", False)
    QTest.qWait(420)
    assert not island.active
    assert island.status_text == "FACE SAVED"
    assert 182 <= island.width() <= 190
    island.close()
    app.processEvents()


def test_face_ring_plays_success_tick_and_resets():
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    ring = FaceRing(size=180)
    ring.set_done(True)
    QTest.qWait(750)
    assert ring.done
    assert ring.successProgress == 1.0

    ring.set_done(False)
    assert ring.successProgress == 0.0
    ring.close()
    app.processEvents()


def test_enrollment_rejects_small_and_blurry():
    eng = FakeEngine()
    en = Enroller(eng, min_gap_s=0.0)
    eng.next_face = face_row(w=60)
    st = en.feed(textured_frame())
    assert not st.accepted and "closer" in st.problem
    eng.next_face = face_row()
    flat = np.full((480, 640, 3), 120, np.uint8)
    st = en.feed(flat)
    assert not st.accepted and "blurry" in st.problem


def test_scan_accepts_owner_rejects_stranger():
    gal = np.stack([person(ME) for _ in range(75)])
    eng = FakeEngine()
    cam = FakeCamera()
    ok = scan_for_owner(eng, cam, gal, 0.38, 1.0)
    assert ok.ok and ok.score > 0.5, ok
    eng.identity = OTHER
    bad = scan_for_owner(eng, cam, gal, 0.38, 0.5)
    assert not bad.ok and "look like you" in bad.reason, bad
    eng.present = False
    none = scan_for_owner(eng, cam, gal, 0.38, 0.3)
    assert not none.ok and "face" in none.reason


def test_scan_stops_early_when_camera_only_returns_dark_frames():
    cam = DarkCamera()
    cam.open()
    started = time.monotonic()
    result = scan_for_owner(FakeEngine(), cam, np.stack([ME]), 0.38, 10.0)
    elapsed = time.monotonic() - started
    assert not result.ok
    assert "webcam image is very dark" in result.reason
    assert elapsed < 5.0


def test_service_does_not_retry_a_dark_camera_stream():
    Settings(enrolled=True, user_sid="S-1-5-21-1001",
             auto_retries=5, scan_seconds=10.0).save()
    store.save_credentials("PC", "user", "password")
    store.save_gallery(np.stack([ME]))
    opened = []

    def dark_camera(index):
        cam = DarkCamera(index)
        opened.append(cam)
        return cam

    service = agent.AuthService(engine=FakeEngine(), camera_factory=dark_camera)
    reply = service.handle_scan()
    assert "webcam image is very dark" in reply
    assert len(opened) == 1


def test_enrolled_service_requires_a_windows_account_sid():
    Settings(enrolled=True, user_sid="").save()
    store.save_credentials("PC", "user", "password")
    store.save_gallery(np.stack([ME]))
    service = agent.AuthService(engine=FakeEngine(), camera_factory=FakeCamera)
    reply = service.handle_scan()
    assert reply.startswith("FAIL\nOpen Lumen once to finish sign-in setup.")


def test_camera_tries_an_alternate_windows_backend_for_blank_frames(monkeypatch):
    class Capture:
        def __init__(self, backend):
            self.backend = backend
            self.released = False

        def isOpened(self):
            return True

        def set(self, *_):
            return True

        def read(self):
            if self.backend == cv2.CAP_DSHOW:
                return True, np.zeros((480, 640, 3), dtype=np.uint8)
            return True, textured_frame()

        def release(self):
            self.released = True

    captures = []

    def video_capture(index, backend):
        capture = Capture(backend)
        captures.append(capture)
        return capture

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(cv2, "VideoCapture", video_capture)
    cam = Camera()
    assert cam.open()
    assert cam.backend == "Media Foundation"
    assert captures[0].released
    assert cam.read() is not None
    cam.close()


def test_strictness_changes_outcome():
    gal = np.stack([person(ME) for _ in range(20)])
    s = gallery_score(person(ME, noise=1.0), gal)
    assert 0.2 < s < 0.95


def test_service_end_to_end_with_storage():
    s = Settings(enrolled=True, user_sid="S-1-5-21-1001",
                 auto_retries=1, scan_seconds=0.5)
    s.save()
    store.save_credentials("PC", "harinivas", "p@ss\nword")  # newline-safe? see below
    store.save_gallery(np.stack([person(ME) for _ in range(75)]))
    eng = FakeEngine()
    svc = agent.AuthService(engine=eng, camera_factory=FakeCamera)
    reply = svc.handle_scan()
    assert reply.startswith("OK\nS-1-5-21-1001\nPC\nharinivas\n"), reply

    eng.identity = OTHER
    reply = svc.handle_scan()
    assert reply.startswith("FAIL\n") and "Try again" in reply

    svc.paused = True
    assert "paused" in svc.handle_scan()


def test_auto_learn_adds_sample_but_caps():
    s = Settings(enrolled=True, user_sid="S-1-5-21-1001",
                 auto_retries=0, scan_seconds=0.5, auto_learn=True)
    s.save()
    store.save_credentials("PC", "u", "pw")
    store.save_gallery(np.stack([person(ME, 0.1) for _ in range(75)]))
    eng = FakeEngine()
    svc = agent.AuthService(engine=eng, camera_factory=FakeCamera)
    for _ in range(agent.MAX_AUTO_SAMPLES + 5):
        assert svc.handle_scan().startswith("OK")
    emb, auto = store.load_gallery()
    assert auto.sum() <= agent.MAX_AUTO_SAMPLES
    assert len(emb) <= 75 + agent.MAX_AUTO_SAMPLES


def test_not_enrolled():
    s = Settings(enrolled=False)
    s.save()
    svc = agent.AuthService(engine=FakeEngine(), camera_factory=FakeCamera)
    assert "isn't set up" in svc.handle_scan()


def test_settings_validate_theme_and_safety_values():
    Settings(theme="neon", auto_retries=99, consecutive_scan_errors=9,
             auto_disabled="yes", user_sid="invalid", camera_index=99,
             scan_seconds=99).save()
    loaded = Settings.load()
    assert loaded.theme == "light"
    assert loaded.auto_retries == 5
    assert loaded.consecutive_scan_errors == 2
    assert loaded.auto_disabled is False
    assert loaded.user_sid == ""
    assert loaded.camera_index == 9
    assert loaded.scan_seconds == 30.0
    Settings(camera_index="bad").save()
    assert Settings.load().camera_index == 0
    Settings(theme="slate").save()
    assert Settings.load().theme == "slate"


def test_two_consecutive_scan_exceptions_pause_face_unlock():
    Settings(consecutive_scan_errors=0, auto_disabled=False).save()

    class BrokenService(agent.AuthService):
        def _scan_locked(self):
            raise RuntimeError("simulated scan failure")

    service = BrokenService(engine=FakeEngine(), camera_factory=FakeCamera)
    assert service.handle_scan().startswith("FAIL\n")
    assert Settings.load().consecutive_scan_errors == 1
    assert not Settings.load().auto_disabled

    assert service.handle_scan().startswith("FAIL\n")
    assert Settings.load().consecutive_scan_errors == 2
    assert Settings.load().auto_disabled
    assert "disabled" in service.handle_scan()

    Settings(consecutive_scan_errors=0, auto_disabled=False).save()
    assert service.handle_scan().startswith("FAIL\nFace scan hit a problem.")
    assert Settings.load().consecutive_scan_errors == 1


def test_pipe_scan_timeout_returns_password_fallback_and_counts_errors():
    Settings(consecutive_scan_errors=0, auto_disabled=False).save()

    class SlowService(agent.AuthService):
        def _scan_locked(self):
            time.sleep(0.08)
            return "OK\nPC\nuser\npassword"

    service = SlowService(engine=FakeEngine(), camera_factory=FakeCamera)
    pipe = agent.PipeServer(service)
    pipe._scan_timeout = lambda: 0.01

    assert "timed out" in pipe._handle_scan_with_timeout()
    time.sleep(0.1)
    assert Settings.load().consecutive_scan_errors == 1
    assert not Settings.load().auto_disabled

    assert "timed out" in pipe._handle_scan_with_timeout()
    assert Settings.load().consecutive_scan_errors == 2
    assert Settings.load().auto_disabled


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))


# ------------------------------------------------- lock-screen scanner (1.20)
def test_scan_once_prints_one_utf16_reply(monkeypatch):
    from lumen import agent, scanner, winapi
    sent = []
    monkeypatch.setattr(winapi, "write_stdout", lambda b: sent.append(b))
    s = Settings(enrolled=True, auto_retries=0, scan_seconds=0.5, user_sid="S-1-5-21-1")
    s.save()
    store.save_credentials("PC", "harinivas", "pw\nwith newline")
    store.save_gallery(np.stack([person(ME) for _ in range(75)]))
    eng = FakeEngine()
    monkeypatch.setattr(agent, "FaceEngine", lambda: eng)
    monkeypatch.setattr(agent, "Camera", FakeCamera)
    monkeypatch.setattr(agent.AuthService, "__init__",
                        lambda self, engine=None, camera_factory=FakeCamera: (
                            setattr(self, "_engine", eng) or
                            setattr(self, "_camera_factory", camera_factory) or
                            setattr(self, "_busy", __import__("threading").Lock()) or
                            setattr(self, "paused", False) or
                            setattr(self, "_safety_disabled", False)))
    assert scanner.run_scan_once() == 0
    assert len(sent) == 1
    out = sent[0].decode("utf-16-le")
    assert out.startswith("OK\nS-1-5-21-1\nPC\nharinivas\npw\nwith newline"), out


def test_scan_once_failure_reply_is_fail(monkeypatch):
    from lumen import agent, scanner, winapi
    sent = []
    monkeypatch.setattr(winapi, "write_stdout", lambda b: sent.append(b))
    Settings(enrolled=False).save()
    assert scanner.run_scan_once() == 0
    out = sent[0].decode("utf-16-le")
    assert out.startswith("FAIL\n") and "isn't set up" in out


def test_enabled_marker_lives_in_shared_users_folder(monkeypatch):
    from lumen import config, winapi
    monkeypatch.setattr(winapi, "current_user_sid", lambda: "S-1-5-21-42")
    winapi.set_credential_provider_enabled(True)
    marker = config.users_dir() / "S-1-5-21-42.enabled"
    assert marker.exists()
    winapi.set_credential_provider_enabled(False)
    assert not marker.exists()


def test_guard_reenable(tmp_path, monkeypatch):
    from lumen import guard
    monkeypatch.setenv("LUMEN_GUARD_DIR", str(tmp_path))
    (tmp_path / "disabled.flag").write_text("x")
    (tmp_path / "crashes.txt").write_text("2")
    assert guard.is_disabled() and guard.crash_count() == 2
    assert guard.reenable() and not guard.is_disabled()


def test_pause_flag_and_resume(tmp_path, monkeypatch):
    from lumen import pause, winapi
    monkeypatch.setattr(pause, "flag_path", lambda: tmp_path / "paused.flag")
    assert not pause.is_paused()
    pause.pause()
    assert pause.is_paused()
    monkeypatch.setattr(winapi, "verify_password", lambda d, u, p: p == "right")
    assert not pause.resume("wrong", "D", "U")
    assert pause.is_paused()
    assert not pause.resume("", "D", "U")
    assert pause.resume("right", "D", "U")
    assert not pause.is_paused()


def test_scan_once_refuses_when_paused(monkeypatch):
    from lumen import pause, scanner, winapi
    got = []
    monkeypatch.setattr(pause, "is_paused", lambda: True)
    monkeypatch.setattr(winapi, "write_stdout", lambda b: got.append(b))
    assert scanner.run_scan_once() == 0
    assert got and got[0].decode("utf-16-le").startswith("FAIL")

def test_scan_stops_mid_scan_when_emergency_pause_is_pressed(monkeypatch):
    from lumen import pause

    Settings(enrolled=True, user_sid="S-1-5-21-1001",
             auto_retries=0, scan_seconds=1.0).save()
    store.save_credentials("PC", "user", "password")
    store.save_gallery(np.stack([ME]))

    checks = {"count": 0}

    def pause_after_first_frame():
        checks["count"] += 1
        return checks["count"] >= 2

    monkeypatch.setattr(pause, "is_paused", pause_after_first_frame)
    service = agent.AuthService(engine=FakeEngine(), camera_factory=FakeCamera)
    reply = service.handle_scan()
    assert reply.startswith("FAIL\n") and "paused" in reply, reply
    assert checks["count"] >= 2
