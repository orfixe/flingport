# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Uniform country flags for language pickers.

Every flag is the same size (3:2), the same corner radius and the same hairline
border — so a row of language flags looks even. No letter badges.
"""
from __future__ import annotations

from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt
from PyQt6.QtGui import (QColor, QGuiApplication, QIcon, QPainter, QPainterPath,
                         QPen, QPixmap)

RATIO = 3 / 2
ICON_W = 22
ICON_H = 15
RADIUS = 2.5
BORDER = QColor(0, 0, 0, 55)


def _bands_h(p, w, h, cols):
    n = len(cols)
    for i, col in enumerate(cols):
        p.fillRect(QRectF(0, i * h / n, w, h / n + 0.6), QColor(col))


def _bands_v(p, w, h, cols):
    n = len(cols)
    for i, col in enumerate(cols):
        p.fillRect(QRectF(i * w / n, 0, w / n + 0.6, h), QColor(col))


def _cross(p, w, h, bg, cross, ox=0.28, thick=0.16):
    p.fillRect(QRectF(0, 0, w, h), QColor(bg))
    p.fillRect(QRectF(w * ox, 0, w * thick, h), QColor(cross))
    p.fillRect(QRectF(0, h * (0.5 - thick / 2), w, h * thick), QColor(cross))


def _paint(p, code: str, w: float, h: float) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    if code == "auto":
        p.fillRect(QRectF(0, 0, w, h), QColor("#3a7bd5"))
        p.setBrush(Qt.BrushStyle.NoBrush)
        pen = QPen(QColor("#ffffff"))
        pen.setWidthF(max(1.0, h * 0.07))
        p.setPen(pen)
        cx, cy, r = w / 2, h / 2, min(w, h) * 0.34
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.drawEllipse(QPointF(cx, cy), r * 0.45, r)
        p.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
        p.setPen(Qt.PenStyle.NoPen)
        return

    H = {
        "ru": ("#ffffff", "#0039a6", "#d52b1e"),
        "uk": ("#0057b7", "#ffd700"),
        "pl": ("#ffffff", "#dc143c"),
        "de": ("#000000", "#dd0000", "#ffce00"),
        "nl": ("#ae1c28", "#ffffff", "#21468b"),
        "hu": ("#ce2939", "#ffffff", "#477050"),
        "id": ("#ff0000", "#ffffff"),
        "hy": ("#d90012", "#0033a0", "#f2a800"),
    }
    V = {
        "fr": ("#002395", "#ffffff", "#ed2939"),
        "it": ("#009246", "#ffffff", "#ce2b37"),
        "ro": ("#002b7f", "#fcd116", "#ce1126"),
    }
    if code in H:
        _bands_h(p, w, h, H[code])
        return
    if code in V:
        _bands_v(p, w, h, V[code])
        return

    if code == "en":
        p.fillRect(QRectF(0, 0, w, h), QColor("#012169"))
        for col, width in (("#ffffff", h * 0.20), ("#c8102e", h * 0.08)):
            p.setPen(QPen(QColor(col), width))
            p.drawLine(QPoint(0, 0), QPoint(int(w), int(h)))
            p.drawLine(QPoint(0, int(h)), QPoint(int(w), 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.fillRect(QRectF(w / 2 - h * 0.17, 0, h * 0.34, h), QColor("#ffffff"))
        p.fillRect(QRectF(0, h / 2 - h * 0.17, w, h * 0.34), QColor("#ffffff"))
        p.fillRect(QRectF(w / 2 - h * 0.10, 0, h * 0.20, h), QColor("#c8102e"))
        p.fillRect(QRectF(0, h / 2 - h * 0.10, w, h * 0.20), QColor("#c8102e"))
        return

    if code == "es":
        _bands_h(p, w, h, ("#aa151b", "#f1bf00", "#f1bf00", "#aa151b"))
        return

    if code == "pt":
        p.fillRect(QRectF(0, 0, w * 0.40, h), QColor("#006600"))
        p.fillRect(QRectF(w * 0.40, 0, w * 0.60 + 0.5, h), QColor("#ff0000"))
        p.setBrush(QColor("#ffcc00"))
        p.drawEllipse(QPointF(w * 0.40, h / 2), h * 0.22, h * 0.22)
        return

    if code == "cs":
        p.fillRect(QRectF(0, 0, w, h / 2), QColor("#ffffff"))
        p.fillRect(QRectF(0, h / 2, w, h / 2 + 0.5), QColor("#d7141a"))
        tri = QPainterPath()
        tri.moveTo(0, 0)
        tri.lineTo(w * 0.45, h / 2)
        tri.lineTo(0, h)
        tri.closeSubpath()
        p.fillPath(tri, QColor("#11457e"))
        return

    if code == "sv":
        _cross(p, w, h, "#006aa7", "#fecc00")
        return

    if code == "tr":
        p.fillRect(QRectF(0, 0, w, h), QColor("#e30a17"))
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(w * 0.38, h / 2), h * 0.28, h * 0.28)
        p.setBrush(QColor("#e30a17"))
        p.drawEllipse(QPointF(w * 0.44, h / 2), h * 0.22, h * 0.22)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(w * 0.58, h / 2), h * 0.09, h * 0.09)
        return

    if code == "el":
        p.fillRect(QRectF(0, 0, w, h), QColor("#0d5eaf"))
        for i in range(9):
            if i % 2 == 0:
                p.fillRect(QRectF(0, i * h / 9, w, h / 9 + 0.3), QColor("#ffffff"))
        p.fillRect(QRectF(0, 0, w * 0.40, 5 * h / 9), QColor("#0d5eaf"))
        p.fillRect(QRectF(w * 0.16, 0, w * 0.08, 5 * h / 9), QColor("#ffffff"))
        p.fillRect(QRectF(0, 2 * h / 9, w * 0.40, h / 9), QColor("#ffffff"))
        return

    if code == "ja":
        p.fillRect(QRectF(0, 0, w, h), QColor("#ffffff"))
        p.setBrush(QColor("#bc002d"))
        p.drawEllipse(QPointF(w / 2, h / 2), h * 0.28, h * 0.28)
        return

    if code == "vi":
        p.fillRect(QRectF(0, 0, w, h), QColor("#da251d"))
        p.setBrush(QColor("#ffff00"))
        p.drawEllipse(QPointF(w / 2, h / 2), h * 0.16, h * 0.16)
        return

    if code == "th":
        _bands_h(p, w, h, ("#a51931", "#f4f5f8", "#2d2a4a", "#f4f5f8", "#a51931"))
        return

    if code == "hi":
        _bands_h(p, w, h, ("#ff9933", "#ffffff", "#138808"))
        p.setBrush(QColor("#000080"))
        p.drawEllipse(QPointF(w / 2, h / 2), h * 0.11, h * 0.11)
        return

    if code == "zh":
        p.fillRect(QRectF(0, 0, w, h), QColor("#de2910"))
        p.setBrush(QColor("#ffde00"))
        p.drawEllipse(QPointF(w * 0.22, h * 0.32), h * 0.13, h * 0.13)
        return

    if code == "ko":
        p.fillRect(QRectF(0, 0, w, h), QColor("#ffffff"))
        p.setBrush(QColor("#cd2e3a"))
        p.drawChord(QRectF(w / 2 - h * 0.28, h / 2 - h * 0.28, h * 0.56, h * 0.56), 0, 180 * 16)
        p.setBrush(QColor("#0047a0"))
        p.drawChord(QRectF(w / 2 - h * 0.28, h / 2 - h * 0.28, h * 0.56, h * 0.56), 180 * 16, 180 * 16)
        return

    if code == "ar":
        _bands_h(p, w, h, ("#000000", "#ffffff", "#007a3d"))
        tri = QPainterPath()
        tri.moveTo(0, 0)
        tri.lineTo(w * 0.35, h / 2)
        tri.lineTo(0, h)
        tri.closeSubpath()
        p.fillPath(tri, QColor("#ce1126"))
        return

    if code in ("kk", "ky"):                           # a sun on sky blue; a sun on red
        p.fillRect(QRectF(0, 0, w, h), QColor("#00afca" if code == "kk" else "#e8112d"))
        p.setBrush(QColor("#fec50c" if code == "kk" else "#ffef00"))
        p.drawEllipse(QPointF(w / 2, h / 2), h * 0.24, h * 0.24)
        return

    if code == "be":                                   # red over green, the ornament's strip at the hoist
        p.fillRect(QRectF(0, 0, w, h * 2 / 3), QColor("#cf101a"))
        p.fillRect(QRectF(0, h * 2 / 3, w, h / 3 + 0.5), QColor("#007c30"))
        p.fillRect(QRectF(0, 0, w * 0.14, h), QColor("#ffffff"))
        p.fillRect(QRectF(w * 0.05, 0, w * 0.04, h), QColor("#cf101a"))
        return

    if code == "uz":                                   # blue, white, green, thin red lines between
        p.fillRect(QRectF(0, 0, w, h), QColor("#ffffff"))
        p.fillRect(QRectF(0, 0, w, h * 0.32), QColor("#0099b5"))
        p.fillRect(QRectF(0, h * 0.68, w, h * 0.32 + 0.5), QColor("#1eb53a"))
        p.fillRect(QRectF(0, h * 0.32, w, h * 0.05), QColor("#ce1126"))
        p.fillRect(QRectF(0, h * 0.63, w, h * 0.05), QColor("#ce1126"))
        return

    if code == "az":                                   # blue, red, green; a crescent in the middle
        _bands_h(p, w, h, ("#00b5e2", "#ef3340", "#509e2f"))
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(w * 0.48, h / 2), h * 0.13, h * 0.13)
        p.setBrush(QColor("#ef3340"))
        p.drawEllipse(QPointF(w * 0.51, h / 2), h * 0.10, h * 0.10)
        return

    if code == "ka":                                   # a red cross on white, a small one in each quarter
        p.fillRect(QRectF(0, 0, w, h), QColor("#ffffff"))
        red = QColor("#ff0000")
        p.fillRect(QRectF(w / 2 - h * 0.09, 0, h * 0.18, h), red)
        p.fillRect(QRectF(0, h / 2 - h * 0.09, w, h * 0.18), red)
        for x in (0.22, 0.78):
            for y in (0.21, 0.79):
                p.fillRect(QRectF(w * x - h * 0.07, h * y - h * 0.07, h * 0.14, h * 0.14), red)
        return

    p.fillRect(QRectF(0, 0, w, h), QColor("#8e8e93"))


def flag_icon(code, w=22, h=15) -> QIcon:
    """QIcon of a country / auto flag. Always the same rounded frame."""
    box_w, box_h = float(w), float(h)
    if box_h <= 0:
        box_h = 15.0
    if box_w <= 0:
        box_w = box_h * RATIO
    if abs(box_w / box_h - RATIO) > 0.05:
        if box_w / box_h > RATIO:
            fw, fh = box_h * RATIO, box_h
        else:
            fw, fh = box_w, box_w / RATIO
    else:
        fw, fh = box_w, box_h
    ox, oy = (box_w - fw) / 2, (box_h - fh) / 2

    dpr = 1.0
    scr = QGuiApplication.primaryScreen()
    if scr is not None:
        dpr = scr.devicePixelRatio() or 1.0
    k = dpr * 2
    pm = QPixmap(int(box_w * k), int(box_h * k))
    pm.setDevicePixelRatio(k)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(ox, oy, fw, fh), RADIUS, RADIUS)
    p.setClipPath(clip)
    p.translate(ox, oy)
    _paint(p, (code or "").lower(), fw, fh)
    p.resetTransform()
    p.setClipping(False)
    p.setPen(QPen(BORDER, 0.8))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(ox + 0.4, oy + 0.4, fw - 0.8, fh - 0.8), RADIUS, RADIUS)
    p.end()
    return QIcon(pm)
