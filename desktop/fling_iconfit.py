# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Optical size of the drawn line icons. Each icon is drawn GROW times bigger about the middle of
its box (the box, and the button around it, keep their size), less when its drawing already
reaches the box's edge: a big icon is not cut off, a small one stops looking lost in its key.
The stroke is part of the drawing, so it grows with the icon."""
from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QImage, QPainter

GROW = 1.2
_N = 96                           # the test drawing's size, px
_K: dict = {}
_INKED = bytes(a > 24 for a in range(256))      # alpha → 1 where there is ink


def reach(paint) -> float:
    """How far the drawing goes from the middle of its box: 1.0 = to the edge (its ink, the
    anti-aliasing included). `paint(p, size)` draws the icon at `size` px from (0, 0)."""
    img = QImage(_N, _N, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint(p, float(_N))
    p.end()
    return _ink(img)


def _ink(img: QImage) -> float:
    img = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    w, h = img.width(), img.height()
    ptr = img.constBits()
    ptr.setsize(img.sizeInBytes())
    data = bytes(ptr)
    stride, far = img.bytesPerLine(), 0.0
    for y in range(h):
        row = data[y * stride + 3:y * stride + w * 4:4].translate(_INKED)      # BGRA in memory: the 4th byte
        left = row.find(1)
        if left >= 0:
            far = max(far, abs(y + .5 - h / 2) / (h / 2),
                      abs(left - w / 2) / (w / 2), abs(row.rfind(1) + 1 - w / 2) / (w / 2))
    return far


def grow_icon(key, make) -> float:
    """grow() for an icon only a whole function draws: `make(size)` returns its QIcon unscaled."""
    k = _K.get(key)
    if k is None:
        r = _ink(make(_N).pixmap(_N, _N).toImage())
        k = _K[key] = max(1.0, min(GROW, 1.0 / r)) if r > 0 else 1.0
    return k


def grow(key, paint) -> float:
    """The scale for icon `key` (GROW, or as much as fits in its box), worked out once."""
    k = _K.get(key)
    if k is None:
        r = reach(paint)
        k = _K[key] = max(1.0, min(GROW, 1.0 / r)) if r > 0 else 1.0
    return k


def scale_about(p: QPainter, r: QRectF, k: float) -> None:
    """Draw what follows `k` times bigger about the middle of `r`."""
    if k != 1.0:
        c = r.center()
        p.translate(c); p.scale(k, k); p.translate(-c)
