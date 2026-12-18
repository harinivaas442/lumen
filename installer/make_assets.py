"""Create the app icon and the installer wizard artwork (run before Inno Setup).

    python installer/make_assets.py
"""
import os
import pathlib
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "app"))

from PIL import Image
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
from PySide6.QtWidgets import QApplication

from lumen.ui.widgets import paint_glyph

OUT = pathlib.Path(__file__).resolve().parent / "assets"
OUT.mkdir(exist_ok=True)
app = QApplication(sys.argv)


def glyph_png(size: int, path: pathlib.Path) -> None:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    pad = size * 0.04
    paint_glyph(p, QRectF(pad, pad, size - 2 * pad, size - 2 * pad))
    p.end()
    img.save(str(path))


def banner(w: int, h: int, glyph: int, path: pathlib.Path) -> None:
    img = QImage(w, h, QImage.Format_RGB32)
    img.fill(QColor("#F5F5F7"))
    p = QPainter(img)
    paint_glyph(p, QRectF((w - glyph) / 2, h * 0.16, glyph, glyph))
    p.end()
    img.save(str(path))


glyph_png(256, OUT / "lumen.png")
Image.open(OUT / "lumen.png").save(
    OUT / "lumen.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
banner(164, 314, 110, OUT / "wizard.png")
banner(55, 55, 40, OUT / "wizard_small.png")
for n in ("wizard", "wizard_small"):
    Image.open(OUT / f"{n}.png").convert("RGB").save(OUT / f"{n}.bmp")
print("assets in", OUT)
