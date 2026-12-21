"""Custom widgets: face ring, toggle switch, segmented control, fading stack."""
from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QParallelAnimationGroup,
                            QPropertyAnimation, QRectF, Qt, Signal, Property)
from PySide6.QtGui import (QColor, QImage, QPainter, QPainterPath, QPen,
                           QPixmap)
from PySide6.QtWidgets import (QButtonGroup, QFrame, QGraphicsOpacityEffect,
                               QHBoxLayout, QLabel, QPushButton, QStackedWidget,
                               QWidget)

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
        self._face_box: Optional[tuple[int, int, int, int]] = None
        self._frame_size = (640, 480)
        self._pulse = 0.0
        self._success_progress = 0.0
        self._anim = QPropertyAnimation(self, b"pulse", self)
        self._anim.setDuration(1600)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setLoopCount(-1)
        self._success_anim = QPropertyAnimation(self, b"successProgress", self)
        self._success_anim.setDuration(680)
        self._success_anim.setStartValue(0.0)
        self._success_anim.setEndValue(1.0)
        self._success_anim.setEasingCurve(QEasingCurve.OutCubic)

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

    def _get_success_progress(self): return self._success_progress
    def _set_success_progress(self, value):
        self._success_progress = max(0.0, min(1.0, value))
        self.update()
    successProgress = Property(float, _get_success_progress, _set_success_progress)

    def set_value(self, n: int):
        self.value = max(0, min(self.ticks, n))
        self.update()

    def set_done(self, d: bool):
        if d and not self.done:
            self._success_anim.stop()
            self._success_anim.setStartValue(self._success_progress)
            self._success_anim.start()
        elif not d:
            self._success_anim.stop()
            self._success_progress = 0.0
        self.done = d
        self.update()

    def set_image(self, img: Optional[QImage]):
        self._img = QPixmap.fromImage(img) if img is not None else None
        self.update()

    def set_face_box(self, box: Optional[tuple[int, int, int, int]],
                     frame_size: tuple[int, int] = (640, 480)):
        self._face_box = box
        self._frame_size = frame_size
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
            crop_left = (self._img.width() - side) / 2
            src = QRectF(crop_left, (self._img.height() - side) / 2, side, side)
            p.drawPixmap(QRectF(c.x() - inner, c.y() - inner, inner * 2, inner * 2),
                         self._img, src)
            if self._face_box is not None and side > 0:
                x, y, fw, fh = self._face_box
                frame_w, frame_h = self._frame_size
                mirrored_x = frame_w - x - fw
                scale = (inner * 2) / side
                face_rect = QRectF(
                    c.x() - inner + (mirrored_x - crop_left) * scale,
                    c.y() - inner + y * scale,
                    fw * scale,
                    fh * scale,
                )
                self._draw_face_brackets(p, face_rect)
        else:
            p.fillPath(path, QColor("#101114"))
            self._draw_idle_face(p, c, inner)
        p.restore()

        # A continuous progress arc keeps the face framed like a camera scan.
        ring_rect = QRectF(c.x() - R + 2, c.y() - R + 2, 2 * (R - 2), 2 * (R - 2))
        p.setPen(QPen(QColor("#303038"), 3.2, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(ring_rect)
        progress = 1.0 if self.done else self.value / max(1, self.ticks)
        if progress:
            color = QColor(theme.GREEN if self.done else theme.BLUE)
            p.setPen(QPen(color, 3.2, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring_rect, 90 * 16, -round(progress * 360 * 16))

        if self.done:
            progress = self._success_progress
            p.save()
            p.setOpacity(progress)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.GREEN))
            p.drawEllipse(c, inner * 0.46 * progress, inner * 0.46 * progress)
            p.setPen(QPen(QColor("white"), max(2.0, inner * 0.095),
                          Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            check = QPainterPath(
                QPointF(c.x() - inner * 0.20, c.y() + inner * 0.01))
            check.lineTo(QPointF(c.x() - inner * 0.04, c.y() + inner * 0.17))
            check.lineTo(QPointF(c.x() + inner * 0.23, c.y() - inner * 0.17))
            p.drawPath(check)
            p.restore()

    @staticmethod
    def _draw_idle_face(p: QPainter, center: QPointF, radius: float):
        size = radius * 1.52
        panel = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#18181B"))
        p.drawRoundedRect(panel, size * 0.19, size * 0.19)

        left, top, right, bottom = panel.left(), panel.top(), panel.right(), panel.bottom()
        inset, arm = size * 0.19, size * 0.17
        face_pen = QPen(QColor("#F5F5F7"), size * 0.055,
                        Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(face_pen)
        p.setBrush(Qt.NoBrush)
        corners = [
            (left + inset, top + inset, 1, 1),
            (right - inset, top + inset, -1, 1),
            (left + inset, bottom - inset, 1, -1),
            (right - inset, bottom - inset, -1, -1),
        ]
        for x, y, dx, dy in corners:
            p.drawLine(QPointF(x, y), QPointF(x + arm * dx, y))
            p.drawLine(QPointF(x, y), QPointF(x, y + arm * dy))

        cx, cy = center.x(), center.y()
        p.drawLine(QPointF(cx - size * 0.12, cy - size * 0.07),
                   QPointF(cx - size * 0.12, cy + size * 0.01))
        p.drawLine(QPointF(cx + size * 0.12, cy - size * 0.07),
                   QPointF(cx + size * 0.12, cy + size * 0.01))
        nose = QPainterPath(QPointF(cx, cy - size * 0.06))
        nose.lineTo(QPointF(cx, cy + size * 0.11))
        nose.quadTo(QPointF(cx, cy + size * 0.17),
                    QPointF(cx - size * 0.055, cy + size * 0.17))
        p.drawPath(nose)
        smile = QPainterPath(QPointF(cx - size * 0.14, cy + size * 0.22))
        smile.quadTo(QPointF(cx, cy + size * 0.35),
                     QPointF(cx + size * 0.14, cy + size * 0.22))
        p.drawPath(smile)

    @staticmethod
    def _draw_face_brackets(p: QPainter, rect: QRectF):
        if rect.width() < 4 or rect.height() < 4:
            return
        p.save()
        p.setPen(QPen(QColor(theme.BLUE), 3.2, Qt.SolidLine, Qt.RoundCap))
        arm = min(rect.width(), rect.height()) * 0.2
        corners = [
            (rect.left(), rect.top(), 1, 1),
            (rect.right(), rect.top(), -1, 1),
            (rect.left(), rect.bottom(), 1, -1),
            (rect.right(), rect.bottom(), -1, -1),
        ]
        for x, y, dx, dy in corners:
            p.drawLine(QPointF(x, y), QPointF(x + arm * dx, y))
            p.drawLine(QPointF(x, y), QPointF(x, y + arm * dy))
        p.restore()


class PoseGuide(QWidget):
    """Five-step head-pose guide for deliberate face enrollment."""

    STEPS = [
        ("CENTER", "•"),
        ("LEFT", "‹"),
        ("RIGHT", "›"),
        ("UP", "⌃"),
        ("DOWN", "⌄"),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(62)
        self._active = 0
        self._completed = 0
        self.setAccessibleName("Face enrollment head-position guide")

    def set_progress(self, hint: str, count: int):
        text = hint.casefold()
        if "left" in text:
            self._active = 1
        elif "right" in text:
            self._active = 2
        elif "chin up" in text or "tilt your chin up" in text:
            self._active = 3
        elif "chin down" in text or "tilt your chin down" in text:
            self._active = 4
        else:
            self._active = 0
        self._completed = max(0, min(5, count // 15))
        self.update()

    @property
    def active_step(self) -> int:
        return self._active

    @property
    def completed_steps(self) -> int:
        return self._completed

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        spacing = w / len(self.STEPS)
        cy = 27
        line_pen = QPen(QColor(theme.LINE), 2)
        p.setPen(line_pen)
        p.drawLine(QPointF(spacing / 2, cy),
                   QPointF(w - spacing / 2, cy))
        for i, (name, icon) in enumerate(self.STEPS):
            x = spacing * (i + 0.5)
            complete = i < self._completed
            active = i == self._active and not complete
            color = QColor(theme.GREEN if complete else
                           theme.BLUE if active else theme.TICK)
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(QPointF(x, cy), 13, 13)
            p.setPen(QColor(theme.BG if complete or active else theme.SUBTLE))
            font = p.font()
            font.setBold(True)
            font.setPixelSize(14)
            p.setFont(font)
            p.drawText(QRectF(x - 12, cy - 12, 24, 24),
                       Qt.AlignCenter, "✓" if complete else icon)
            p.setPen(QColor(theme.BLUE if active else theme.SUBTLE))
            font.setPixelSize(9)
            p.setFont(font)
            p.drawText(QRectF(x - spacing / 2, 47, spacing, 13),
                       Qt.AlignCenter, name)


class IslandFace(QWidget):
    """Small, entirely 2D Lumen face mark with scan, success and deny states."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(25, 25)
        self._state = "idle"
        self._phase = 0.0
        self._shake = 0.0
        self._scan = QPropertyAnimation(self, b"phase", self)
        self._scan.setDuration(1050)
        self._scan.setStartValue(0.0)
        self._scan.setEndValue(1.0)
        self._scan.setLoopCount(-1)
        self._deny = QPropertyAnimation(self, b"shake", self)
        self._deny.setDuration(420)
        self._deny.setKeyValueAt(0.0, 0.0)
        self._deny.setKeyValueAt(0.18, -3.5)
        self._deny.setKeyValueAt(0.36, 3.5)
        self._deny.setKeyValueAt(0.54, -2.5)
        self._deny.setKeyValueAt(0.72, 2.5)
        self._deny.setKeyValueAt(1.0, 0.0)
        self._deny.setEasingCurve(QEasingCurve.OutCubic)

    def _get_phase(self): return self._phase
    def _set_phase(self, value):
        self._phase = value
        self.update()
    phase = Property(float, _get_phase, _set_phase)

    def _get_shake(self): return self._shake
    def _set_shake(self, value):
        self._shake = value
        self.update()
    shake = Property(float, _get_shake, _set_shake)

    def set_state(self, state: str):
        self._state = state
        self._deny.stop()
        self._shake = 0.0
        if state == "scanning":
            if self._scan.state() != QPropertyAnimation.Running:
                self._scan.start()
        else:
            self._scan.stop()
            self._phase = 0.0
        if state == "failed":
            self._deny.start()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(self.width() / 2 + self._shake, self.height() / 2)
        p.scale(0.92, 0.92)
        if self._state == "success":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#30D158"))
            p.drawEllipse(QRectF(-11, -11, 22, 22))
            p.setPen(QPen(QColor("#FFFFFF"), 2.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            path = QPainterPath()
            path.moveTo(-5, 0)
            path.lineTo(-1.5, 4)
            path.lineTo(6, -4)
            p.drawPath(path)
            return
        face_color = QColor("#0A84FF" if self._state != "failed" else "#FF453A")
        p.setPen(Qt.NoPen)
        p.setBrush(face_color)
        p.drawRoundedRect(QRectF(-11, -11, 22, 22), 7, 7)
        p.setPen(QPen(QColor("#FFFFFF"), 1.5, Qt.SolidLine, Qt.RoundCap))
        if self._state == "failed":
            p.drawLine(QPointF(-5, -3), QPointF(-2, -1))
            p.drawLine(QPointF(2, -1), QPointF(5, -3))
            p.drawArc(QRectF(-4, 1, 8, 6), 20 * 16, 140 * 16)
        else:
            p.drawPoint(QPointF(-4, -2))
            p.drawPoint(QPointF(4, -2))
            p.drawArc(QRectF(-4, 0, 8, 6), 205 * 16, 130 * 16)
        if self._state == "scanning":
            x = -8 + 16 * self._phase
            p.setPen(QPen(QColor(255, 255, 255, 190), 1.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x, -7), QPointF(x, 7))


class StatusIsland(QFrame):
    """Animated 2D face notch for the Lumen app shell."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("island")
        self.setFixedHeight(44)
        self._width = 188
        self._active = False
        self._status_text = "READY"
        self.setFixedWidth(self._width)
        self.setAccessibleName("Lumen face status notch")
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 14, 0)
        row.setSpacing(8)
        self.face = IslandFace()
        self.wordmark = QLabel("LUMEN")
        self.wordmark.setObjectName("islandWordmark")
        self.separator = QFrame()
        self.separator.setObjectName("islandSeparator")
        self.separator.setFrameShape(QFrame.VLine)
        self.separator.setFixedHeight(15)
        self.status = QLabel(self._status_text)
        self.status.setObjectName("islandStatus")
        self.status.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        row.addWidget(self.face)
        row.addWidget(self.wordmark)
        row.addWidget(self.separator)
        row.addWidget(self.status, 1)
        self._width_animation = QPropertyAnimation(self, b"pillWidth", self)
        self._width_animation.setDuration(420)
        self._width_animation.setEasingCurve(QEasingCurve.OutCubic)

    def _get_pill_width(self) -> int: return self._width
    def _set_pill_width(self, value: int):
        self._width = value
        self.setFixedWidth(value)
    pillWidth = Property(int, _get_pill_width, _set_pill_width)

    @property
    def active(self) -> bool: return self._active

    @property
    def status_text(self) -> str: return self._status_text

    def set_status(self, text: str, active: bool = False):
        text = text.strip().upper() or "READY"
        self._status_text = text
        self.status.setText(text)
        self.status.setToolTip(text.title())
        state = "scanning" if active else "idle"
        if any(word in text for word in ("MATCH FOUND", "FACE SAVED", "SUCCESS", "UNLOCKED")):
            state = "success"
        elif any(word in text for word in ("TRY AGAIN", "NOT RECOGNIZED", "CHECK CAMERA", "FAILED", "DENIED")):
            state = "failed"
        self.face.set_state(state)
        self.set_active(active)

    def set_active(self, active: bool):
        self._active = active
        target_width = 286 if active else 188
        self._width_animation.stop()
        self._width_animation.setStartValue(self.width())
        self._width_animation.setEndValue(target_width)
        self._width_animation.start()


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
        target_pos = w.pos()
        eff = QGraphicsOpacityEffect(w)
        w.setGraphicsEffect(eff)
        w.move(target_pos + QPoint(14, 0))
        group = QParallelAnimationGroup(w)
        opacity = QPropertyAnimation(eff, b"opacity", group)
        opacity.setDuration(300)
        opacity.setStartValue(0.0)
        opacity.setEndValue(1.0)
        opacity.setEasingCurve(QEasingCurve.OutCubic)
        slide = QPropertyAnimation(w, b"pos", group)
        slide.setDuration(300)
        slide.setStartValue(w.pos())
        slide.setEndValue(target_pos)
        slide.setEasingCurve(QEasingCurve.OutCubic)
        group.finished.connect(lambda: w.setGraphicsEffect(None))
        group.start(QParallelAnimationGroup.DeleteWhenStopped)
        self._anim = group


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
