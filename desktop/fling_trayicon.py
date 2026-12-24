# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The icon by the clock: five looks that differ by shape, drawn on the taskbar's own pixels.

Why not, on Windows, a QIcon with a picture per size: Qt asks one for SM_CXSMICON and then multiplies by its own scale once
more. At 125, 150 and 200 % it gave the shell 25, 36 and 64 px for 20, 24 and 32, and the shell shrank them to a
blur; from 150 % on that was even another drawing. Here the icon always answers with the pixels the shell will
show, asked for anew each time (another scale, Explorer started again).

Linux gets the same drawings as an icon of several sizes (SIZES): its trays ask for one or scale it themselves."""
from __future__ import annotations

import sys
from collections import OrderedDict

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QIconEngine, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

LOOKS = ("none", "connecting", "connected", "casting", "lost")
SIZES = (16, 20, 22, 24, 32, 48, 64)   # for a tray that picks for itself
DOTS = 3                               # frames of "connecting": one dot lit after another
GREY = ("#8A8F98", "#5C616B", "#FFFFFF")


def look(device, casting, link, checked=True, relinking=False) -> str:
    """Which of LOOKS. `link`: State.tv_status; `checked`: a check has ended (None then means that nobody can
    tell, as with a Miracast display); `relinking`: the TV answers, its remote is being connected again."""
    if casting:
        return "casting"
    if not device:
        return "none"
    if link is False:
        return "lost"
    if link is None:
        return "none" if checked else "connecting"
    return "connecting" if relinking else "connected"


def small_icon_px() -> int:
    """The size of an icon by the clock now, in pixels: 16 at 100 %, 32 at 200 %. It is asked of the taskbar's
    own window: this program's idea of the scale is that of the moment it was started."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            u = ctypes.WinDLL("user32")
            u.FindWindowW.restype = wintypes.HWND
            u.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
            u.GetDpiForWindow.argtypes = [wintypes.HWND]
            bar = u.FindWindowW("Shell_TrayWnd", None)
            dpi = (u.GetDpiForWindow(bar) if bar else 0) or u.GetDpiForSystem()
            n = u.GetSystemMetricsForDpi(49, dpi)            # SM_CXSMICON
            if 8 <= n <= 256:
                return n
        except (AttributeError, OSError):
            pass
    return 16


def draw(n: int, what: str, wave=None, colors=GREY) -> QPixmap:
    """The icon at exactly n pixels. Straight edges stand on whole pixels, so nothing is smeared at 16.
    `wave`: which dot of "connecting" is lit, None is its still picture; `colors`: the body's two and the lines'."""
    top, bottom, ink = colors if what not in ("none", "lost") else GREY
    pm = QPixmap(n, n)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    g = QLinearGradient(0, 0, n, n)
    g.setColorAt(0, QColor(top)); g.setColorAt(1, QColor(bottom))
    p.setBrush(g)
    p.drawRoundedRect(QRectF(0, 0, n, n), n * 14 / 64, n * 14 / 64)

    line = max(1, round(n / 14))
    mx, my, c = round(n / 8), round(n * 0.21), n / 2
    outer = QRectF(mx, my, n - 2 * mx, n - 2 * my)
    inner = outer.adjusted(line, line, -line, -line)
    r = line + n / 16
    light = QColor(top).lightness() > 200                    # the "Paper" icon: a white body
    frame = QPainterPath()
    frame.addRoundedRect(outer, r, r)
    if what == "casting":                                    # the screen is lit, with a play sign cut out of it
        p.setBrush(QColor(ink)); p.drawPath(frame)
        h = 2 * round(inner.height() * 0.36)
        w = round(h * 0.8)
        x = c - round(w * 0.42)
        p.setBrush(QColor(bottom))
        p.drawPolygon(QPolygonF([QPointF(x, c - h / 2), QPointF(x + w, c), QPointF(x, c + h / 2)]))
        p.end()
        return pm
    p.setBrush(QColor(0, 0, 0, 14 if light else 70))
    p.drawRect(inner)
    hole = QPainterPath()
    hole.addRoundedRect(inner, max(0.0, r - line), max(0.0, r - line))
    p.setBrush(QColor(ink)); p.drawPath(frame.subtracted(hole))
    if what == "connecting":
        d = 2 * max(1, int(inner.width() / 8))
        gap = max(1, int((inner.width() - 3 * d) / 3))
        for i in range(DOTS):
            dot = QColor(ink)
            dot.setAlpha(255 if wave in (None, i) else 90)
            p.setBrush(dot)
            box = QRectF(c - (3 * d + 2 * gap) / 2 + i * (d + gap), c - d / 2, d, d)
            p.drawRect(box) if d == 2 else p.drawEllipse(box)
    elif what == "connected":
        a = round(inner.height() * 0.28)
        p.setBrush(QColor("#1e8e3e" if light else "#3ee06a"))
        p.drawEllipse(QPointF(c, c), a, a)
    elif what == "lost":
        a = inner.height() * 0.3
        p.setPen(QPen(QColor("#ff6b61"), max(1.7, n * 0.09), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(c - a, c - a), QPointF(c + a, c + a))
        p.drawLine(QPointF(c - a, c + a), QPointF(c + a, c - a))
    p.end()
    return pm


class _Engine(QIconEngine):
    """Answers every question with the picture for the taskbar as it is now."""

    def __init__(self, pics: "Pictures", what: str, wave):
        super().__init__()
        self._a = pics, what, wave

    def _now(self) -> QPixmap:
        pics, what, wave = self._a
        return pics.get(small_icon_px(), what, wave)

    def actualSize(self, _size, _mode, _state) -> QSize:
        n = small_icon_px()
        return QSize(n, n)

    def pixmap(self, _size, _mode, _state) -> QPixmap:
        return self._now()

    def scaledPixmap(self, _size, _mode, _state, _scale) -> QPixmap:
        return self._now()

    def paint(self, painter, rect, _mode, _state):
        painter.drawPixmap(rect, self._now())

    def isNull(self) -> bool:
        return False

    def clone(self):
        return _Engine(*self._a)


class Pictures:
    """The drawn pictures, a bounded number of them: all looks and frames of one size and one set of colours."""
    MOST = len(LOOKS) + DOTS

    def __init__(self, colors=lambda: GREY):
        self.colors = colors                                # () → the body's two and the lines' colour
        self._pics: OrderedDict = OrderedDict()
        self._icons: OrderedDict = OrderedDict()             # the same for icons of several sizes

    def __len__(self):
        return len(self._pics)

    def get(self, n: int, what: str, wave=None) -> QPixmap:
        key = (n, what, wave, tuple(self.colors()))
        pm = self._pics.get(key)
        if pm is None:
            pm = self._pics[key] = draw(n, what, wave, key[3])
            while len(self._pics) > self.MOST:
                self._pics.popitem(last=False)
        else:
            self._pics.move_to_end(key)
        return pm

    def icon(self, what: str, wave=None, sizes=None) -> QIcon:
        """`sizes`: a plain icon that holds these; None: one that answers with the taskbar's pixels."""
        wave = wave if what == "connecting" else None
        if not sizes:
            return QIcon(_Engine(self, what, wave))
        key = (what, wave, tuple(sizes), tuple(self.colors()))
        ic = self._icons.get(key)
        if ic is None:
            ic = self._icons[key] = QIcon()
            for n in sizes:
                ic.addPixmap(draw(n, what, wave, key[3]))
            while len(self._icons) > self.MOST:
                self._icons.popitem(last=False)
        else:
            self._icons.move_to_end(key)
        return ic
