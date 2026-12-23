# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The second window: what is cast, the widgets and the menu, beside the panel. The panel itself
keeps the remote. It opens and closes with the panel; the panel's corner button hides it
(fling.json "side_window", on by default)."""
from __future__ import annotations

from PyQt6.QtCore import QEvent, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen, QShortcut
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

F = None          # the fling_app module (bind)

MIN_W = 318       # the menu's theme and language row needs this much
GAP = 10          # between the two windows
EDGE = 10         # the cards' distance from the window's edge
HEAD_H = 46

EN = [
    ("Трансляция и мини-приложения", "Casting and mini apps"),
    ("Показать трансляцию и мини-приложения", "Show casting and mini apps"),
    ("Скрыть трансляцию и мини-приложения", "Hide casting and mini apps"),
    ("Показать, что играет на ТВ", "Show what plays on the TV"),
]


def bind(mod) -> None:
    global F
    if F is not None:
        return
    F = mod
    have = {ru for ru, _ in mod.EN_PHRASES}
    mod.EN_PHRASES.extend(p for p in EN if p[0] not in have)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


def width(panel_w: int) -> int:
    """As wide as the panel beside it (its width goes with the size of the keys)."""
    return max(MIN_W, panel_w)


def beside(panel: QRect, av: QRect, want_h: int, top: bool, left: bool) -> QRect:
    """Where the window stands: next to the panel on the side away from the screen's edge, as
    wide and as tall as the panel, both edges level with it. Taller only when its cards need
    more (then the edge by the taskbar stays level). `top`, `left`: where the taskbar is."""
    w = width(panel.width())
    h = max(HEAD_H, min(max(want_h, panel.height()), av.height() - 16))
    x = panel.right() + 1 + GAP if left else panel.left() - GAP - w
    y = panel.top() if top else panel.bottom() + 1 - h
    return QRect(x, max(av.top() + 8, y), w, h)


def room(av: QRect, panel_w: int) -> bool:
    return av.width() >= panel_w + GAP + width(panel_w) + 16


class SideWindow(QWidget):
    def __init__(self, panel):
        T, css = F.T, F.Theme.css
        super().__init__(None, panel.windowFlags())
        self.panel = panel
        if panel.translucent or F.P.IS_LINUX:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("FlingPort")
        self.w = width(panel.body_w + 2)
        self.setFixedWidth(self.w)
        F.install_file_drop(self, panel.state)

        root = QVBoxLayout(self); root.setContentsMargins(1, 1, 1, 1); root.setSpacing(0)
        head = QWidget(); head.setFixedHeight(HEAD_H)
        hl = QHBoxLayout(head); hl.setContentsMargins(18, 6, 12, 0); hl.setSpacing(6)
        name = F.OneLine(14, T.fg, QFont.Weight.DemiBold)
        name.setText("Трансляция и мини-приложения", ("Трансляция",))
        hl.addWidget(name, 1)
        self.close_btn = F.IconBtn("close", "Скрыть трансляцию и мини-приложения", lambda: panel.show_side(False))
        hl.addWidget(self.close_btn)
        root.addWidget(head)

        self.body = QWidget()
        self.body.setFixedWidth(self.w - 2)
        bl = QVBoxLayout(self.body); bl.setContentsMargins(EDGE, 0, EDGE, EDGE); bl.setSpacing(8)
        self.cast_card, self.cast_l = self._card()
        self.menu_card, self.menu_l = self._card()
        self.widgets_l = QVBoxLayout(); self.widgets_l.setContentsMargins(0, 0, 0, 0)
        bl.addWidget(self.cast_card)
        bl.addLayout(self.widgets_l)
        bl.addStretch(1)                             # a window taller than its cards: the menu by the taskbar's
        bl.addWidget(self.menu_card)                 # edge, as the panel's own last rows are
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.body)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setStyleSheet(
            "QScrollArea{background:transparent;border:none}"
            "QScrollBar:vertical{width:6px;background:transparent;margin:2px 0 14px 0}"
            f"QScrollBar::handle:vertical{{background:{css(T.fg_a(0.25))};border-radius:3px;min-height:40px}}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}"
            "QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent}")
        root.addWidget(self.scroll, 1)
        self.body.installEventFilter(self)
        self._fade = F.Tween(self, self.setWindowOpacity, ms=120)
        sc = QShortcut(QKeySequence("Escape"), self)
        sc.activated.connect(panel._escape)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.panel.glass:
            F.LX.blur(self, F.PANEL_R)

    def _card(self):
        f = QFrame(); f.setObjectName("scard")
        f.setStyleSheet(f"QFrame#scard{{background:{F.Theme.css(F.T.surface1)};border-radius:{F.CARD_R}px}}")
        lay = QVBoxLayout(f); lay.setContentsMargins(0, 2, 0, 6); lay.setSpacing(0)
        return f, lay

    def want_height(self) -> int:
        lay = self.body.layout()
        lay.activate()
        h = lay.heightForWidth(self.w - 2) if lay.hasHeightForWidth() else lay.sizeHint().height()
        return HEAD_H + 2 + max(h, lay.minimumSize().height())

    def stand(self, panel: QRect, av: QRect, top: bool, left: bool):
        self.w = width(panel.width())
        box = beside(panel, av, self.want_height(), top, left)
        # a scroll bar takes its width from the cards, not from over them
        tall = self.want_height() > box.height()
        self.body.setFixedWidth(self.w - 2 - (self.scroll.verticalScrollBar().sizeHint().width() if tall else 0))
        if self.geometry() != box:
            self.setFixedSize(box.size())
            self.move(box.topLeft())

    def set_shown(self, on: bool):
        if on == self.isVisible():
            return
        if not on:
            self._fade.stop()
            self.hide()
            return
        self._fade.v = 0.0
        self.setWindowOpacity(0.0)
        self.show()
        self.panel.dress()
        if not getattr(self.panel, "_unrevealed", False):
            self._fade.to(1.0)
        # else: the panel is still see-through (show_panel → _reveal, 80 ms on): faded in on its
        # own now, this window came up ahead of the panel; the panel's reveal brings both in

    def reveal(self, fade=True):
        """In with the panel (Panel._reveal), at the same pace."""
        self._fade.v = self.windowOpacity()
        self._fade.to(1.0, now=not fade)

    # --- one with the panel: activation, keys, the layout
    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange and self.isVisible():
            self.panel.activation_changed()
        super().changeEvent(e)

    def eventFilter(self, obj, e):
        if obj is self.body and e.type() == QEvent.Type.LayoutRequest and self.isVisible():
            QTimer.singleShot(0, self.panel._refit)
        return super().eventFilter(obj, e)

    def closeEvent(self, e):                         # Alt+F4: both go, as they came
        # accepted: one window that refuses to close cancels QApplication.quit(). With Settings open too,
        # "Quit", `fling quit` and an update only hid the panel, and FlingPort went on running
        self.panel.hide()
        super().closeEvent(e)

    def paintEvent(self, e):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QColor(T.bg); bg.setAlphaF(1.0)
        corners = self.panel.translucent
        if not corners:
            p.fillRect(self.rect(), bg)
        bg.setAlphaF(0.86 if self.panel.glass else 1.0)
        p.setPen(QPen(T.fg_a(0.12), 1)); p.setBrush(bg)
        r = F.PANEL_R if corners or not F.P.IS_LINUX else 0
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), r, r)
