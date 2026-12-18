"""Render every page to PNG (offscreen) for visual checks:  python tools/render_screens.py OUTDIR"""
import os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["LUMEN_DEV"] = "1"
os.environ["APPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np
from PySide6.QtGui import QImage, QColor, QPainter, QRadialGradient
from PySide6.QtWidgets import QApplication
from lumen.ui import theme
from lumen.ui.main_window import LumenWindow
from lumen.config import Settings
from lumen.faceengine import EnrollState

out = sys.argv[1] if len(sys.argv) > 1 else "shots"
os.makedirs(out, exist_ok=True)
app = QApplication(sys.argv)
settings = Settings.load()
settings.theme = os.environ.get("LUMEN_THEME", "light")
settings.save()
theme.apply(app, settings.theme)
w = LumenWindow()
w.show()

from PySide6.QtTest import QTest
def snap(name):
    QTest.qWait(400)
    w.grab().save(f"{out}/{name}.png")

def fake_cam():
    img = QImage(480, 480, QImage.Format_RGB888)
    img.fill(QColor("#8aa0b8"))
    p = QPainter(img)
    g = QRadialGradient(240, 240, 200); g.setColorAt(0, QColor("#e9c9a8")); g.setColorAt(1, QColor("#b58b66"))
    p.setBrush(g); p.drawEllipse(110, 70, 260, 340); p.end()
    return img

snap("1_welcome")
w.go("password"); w.pages["password"].err.setText("That password isn't right. Check it and try again."); snap("2_password")
w._open_face("enroll"); snap("3_face_intro")
fp = w.pages["face"]
fp._state = "scanning"; fp.title.setText("Move your head slowly"); fp.sub.setText("")
fp._set_ring_guide_gap(0)
fp.cam.hide(); fp.cam_label.hide(); fp.btn.hide(); fp.hint.show()
fp.ring.stop_pulse(); fp.ring.set_image(fake_cam()); fp.ring.set_value(41)
fp.ring.set_face_box((210, 80, 190, 260), (640, 480))
fp.pose_guide.set_progress("Slowly turn your head to the right", 41)
fp.count_label.setText("41 of 75 face samples")
fp.hint.setText("Slowly turn your head to the right"); fp.problem.setText("Move a little closer")
snap("4_face_scanning")
fp._on_enrolled(np.zeros((75,128),np.float32))
QTest.qWait(350)
snap("5_face_done")
w.go("options"); snap("6_options")
w.go("done"); snap("7_done")
w.settings.enrolled = True; w.in_manage = True
w.go("manage"); snap("8_manage")
print("ok", out)
