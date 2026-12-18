"""Custom widgets: face ring, toggle switch, segmented control, fading stack."""
from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import (QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt,
                            Signal, Property)
from PySide6.QtGui import (QColor, QImage, QPainter, QPainterPath, QPen,
                           QPixmap)
from PySide6.QtWidgets import (QButtonGroup, QFrame, QGraphicsOpacityEffect,
                               QHBoxLayout, QPushButton, QStackedWidget, QWidget)

from . import theme


# ----------------------------------------------------------- app glyph
def paint_glyph(p: QPainter, rect: QRectF, dark: bool = True) -> None:
    """The Lumen mark: four scan corners around a tiny face."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    if dark:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.DARK))
        p.drawRoundedRect(rect, rect.width() * 0.23, rect.width() * 0.23)
    fg = QColor("#F5F5F7") if dark else QColor(theme.TEXT)
    w = rect.width()
    pen = QPen(fg, w * 0.055, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    m, L = w * 0.24, w * 0.17
    x0, y0, x1, y1 = rect.left() + m, rect.top() + m, rect.right() - m, rect.bottom() - m
    for (x, y, dx, dy) in [(x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)]:
        p.drawLine(QPointF(x, y), QPointF(x + dx * L, y))
        p.drawLine(QPointF(x, y), QPointF(x, y + dy * L))
    cx, cy = rect.center().x(), rect.center().y()
    p.drawLine(QPointF(cx - w * 0.10, cy - w * 0.09), QPointF(cx - w * 0.10, cy - w * 0.03))
    p.drawLine(QPointF(cx + w * 0.10, cy - w * 0.09), QPointF(cx + w * 0.10, cy - w * 0.03))
    p.drawLine(QPointF(cx, cy - w * 0.07), QPointF(cx, cy + w * 0.04))
    p.drawArc(QRectF(cx - w * 0.11, cy - w * 0.02, w * 0.22, w * 0.15), 200 * 16, 140 * 16)
    p.restore()


class Glyph(QWidget):
    def __init__(self, size: int = 96, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        p = QPainter(self)
        paint_glyph(p, QRectF(0, 0, self.width(), self.height()))


# ------------------------------------------------------------- face ring
class FaceRing(QWidget):
    """Ring of ticks that fill up as samples are collected, camera inside."""

    def __init__(self, ticks: int = 75, size: int = 340, parent=None):
        super().__init__(parent)
        self.ticks = ticks
        self.value = 0
        self.done = False
        self.setFixedSize(size, size)
        self._img: Optional[QPixmap] = None
        self._pulse = 0.0
        self._anim = QPropertyAnimation(self, b"pulse", self)
        self._anim.setDuration(1600)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setLoopCount(-1)

    # animated property: gentle "breathing" of the camera circle
    def _get_pulse(self): return self._pulse
    def _set_pulse(self, v):
        self._pulse = v
        self.update()
    pulse = Property(float, _get_pulse, _set_pulse)

    def start_pulse(self):
        self._anim.start()

    def stop_pulse(self):
        self._anim.stop()
        self._pulse = 0.0
        self.update()

    def set_value(self, n: int):
        self.value = max(0, min(self.ticks, n))
        self.update()

    def set_done(self, d: bool):
        self.done = d
        self.update()

    def set_image(self, img: Optional[QImage]):
        self._img = QPixmap.fromImage(img) if img is not None else None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        c = QPointF(w / 2, h / 2)
        R = min(w, h) / 2 - 8
        inner = R - 26

        # camera circle
        path = QPainterPath()
        breathe = 0.0 if self._img is not None else 3.0 * math.sin(self._pulse * 2 * math.pi)
        path.addEllipse(c, inner + breathe, inner + breathe)
        p.save()
        p.setClipPath(path)
        if self._img is not None:
            side = min(self._img.width(), self._img.height())
            src = QRectF((self._img.width() - side) / 2, (self._img.height() - side) / 2,
                         side, side)
            p.drawPixmap(QRectF(c.x() - inner, c.y() - inner, inner * 2, inner * 2),
                         self._img, src)
        else:
            p.fillPath(path, QColor(theme.CONTROL))
            paint_glyph(p, QRectF(c.x() - inner * 0.55, c.y() - inner * 0.55,
                                  inner * 1.1, inner * 1.1), dark=False)
        p.restore()

        # ticks
        for i in range(self.ticks):
            ang = -math.pi / 2 + 2 * math.pi * i / self.ticks
            on = self.done or i < self.value
            col = QColor(theme.GREEN) if on else QColor(theme.TICK)
            pen = QPen(col, 4.2, Qt.SolidLine, Qt.RoundCap)
            p.setPen(pen)
            r1, r2 = R - 15, R
            p.drawLine(QPointF(c.x() + r1 * math.cos(ang), c.y() + r1 * math.sin(ang)),
                       QPointF(c.x() + r2 * math.cos(ang), c.y() + r2 * math.sin(ang)))

        if self.done:
            p.setBrush(QColor(0, 0, 0, 90))
            p.setPen(Qt.NoPen)
            p.drawEllipse(c, inner, inner)
            pen = QPen(QColor("white"), 9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            s = inner * 0.45
            p.drawPolyline([QPointF(c.x() - s * 0.7, c.y() + s * 0.05),
                            QPointF(c.x() - s * 0.15, c.y() + s * 0.6),
                            QPointF(c.x() + s * 0.8, c.y() - s * 0.55)])


# ---------------------------------------------------------------- toggle
class Toggle(QWidget):
    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setFixedSize(51, 31)
        self.setCursor(Qt.PointingHandCursor)
        self._on = checked
        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"pos_", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.InOutQuad)

    def _get(self): return self._pos
    def _set(self, v):
        self._pos = v
        self.update()
    pos_ = Property(float, _get, _set)

    def isChecked(self): return self._on

    def setChecked(self, v: bool):
        self._on = v
        self._pos = 1.0 if v else 0.0
        self.update()

    def mouseReleaseEvent(self, e):
        self._on = not self._on
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if self._on else 0.0)
        self._anim.start()
        self.toggled.emit(self._on)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        off, on = QColor(theme.LINE), QColor(theme.GREEN)
        t = self._pos
        col = QColor(int(off.red() + (on.red() - off.red()) * t),
                     int(off.green() + (on.green() - off.green()) * t),
                     int(off.blue() + (on.blue() - off.blue()) * t))
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(QRectF(0, 0, 51, 31), 15.5, 15.5)
        p.setBrush(QColor("white"))
        x = 2 + t * 20
        p.drawEllipse(QRectF(x, 2, 27, 27))


# ------------------------------------------------------------- segmented
class Segmented(QFrame):
    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], current: str, parent=None):
        super().__init__(parent)
        self.setObjectName("segbar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._btns: dict[str, QPushButton] = {}
        for key, label in options:
            b = QPushButton(label)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
            self._group.addButton(b)
            lay.addWidget(b)
            self._btns[key] = b
        self.set_value(current)

    def set_value(self, key: str):
        if key in self._btns:
            self._btns[key].setChecked(True)

    def value(self) -> str:
        for k, b in self._btns.items():
            if b.isChecked():
                return k
        return ""


# ----------------------------------------------------------- fading stack
class FadeStack(QStackedWidget):
    def setCurrentIndexFade(self, i: int):
        if i == self.currentIndex():
            return
        self.setCurrentIndex(i)
        w = self.currentWidget()
        eff = QGraphicsOpacityEffect(w)
        w.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", w)
        anim.setDuration(220)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(lambda: w.setGraphicsEffect(None))
        anim.start(QPropertyAnimation.DeleteWhenStopped)
        self._anim = anim   # keep a ref


# --------------------------------------------------------------- stepper
class Stepper(QWidget):
    """  -  2  +  control (instead of a spin box)."""
    changed = Signal(int)

    def __init__(self, value: int, lo: int, hi: int, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QLabel
        self._lo, self._hi, self._v = lo, hi, value
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.minus = QPushButton("\u2212")
        self.plus = QPushButton("+")
        for b in (self.minus, self.plus):
            b.setObjectName("stepper")
            b.setCursor(Qt.PointingHandCursor)
        self.lbl = QLabel(str(value))
        self.lbl.setAlignment(Qt.AlignCenter)
        self.lbl.setMinimumWidth(22)
        lay.addWidget(self.minus)
        lay.addWidget(self.lbl)
        lay.addWidget(self.plus)
        self.minus.clicked.connect(lambda: self.setValue(self._v - 1, True))
        self.plus.clicked.connect(lambda: self.setValue(self._v + 1, True))

    def value(self) -> int:
        return self._v

    def setValue(self, v: int, emit: bool = False):
        v = max(self._lo, min(self._hi, v))
        self._v = v
        self.lbl.setText(str(v))
        if emit:
            self.changed.emit(v)
