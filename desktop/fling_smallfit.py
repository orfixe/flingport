# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Windows whose whole text fits at any scaling: a 1024×600 screen at 200 % with larger text leaves
some 340×200 points. Rows of buttons go on to the next line, long check boxes wrap, and the page
scrolls down, never sideways."""
from __future__ import annotations

import re

from PyQt6.QtCore import QPoint, QRect, QSize, Qt
from PyQt6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLayout, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

NARROW = 640               # px: a window with a list of pages narrower than this shows it as icons
SIDE_ICONS = 52            # that list then


class Flow(QLayout):
    """Widgets side by side, the rest on the next line. addStretch(): what follows stands at the far
    edge, unless it begins a next line. `even`: up to that many equal columns, fewer when a text wouldn't fit."""

    def __init__(self, spacing=6, even=0):
        super().__init__()
        self._items, self._split, self._even = [], None, even
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(spacing)

    def addItem(self, item):
        self._items.append(item)

    def addStretch(self, _n=0):
        self._split = len(self._items)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        if not 0 <= i < len(self._items):
            return None
        if self._split is not None and i < self._split:
            self._split -= 1
        item = self._items.pop(i)
        if not self._items:                            # filled anew: the old addStretch() goes with it
            self._split = None
        return item

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._place(QRect(0, 0, w, 0), False)

    def _around(self):
        m = self.contentsMargins()
        return m.left() + m.right(), m.top() + m.bottom()

    def setGeometry(self, r):
        super().setGeometry(r)
        self._place(r, True)

    def minimumSize(self):
        shown = [i.sizeHint() for i in self._items if not i.isEmpty()]
        dx, dy = self._around()
        return QSize(max((s.width() for s in shown), default=0) + dx, max((s.height() for s in shown), default=0) + dy)

    def sizeHint(self):
        shown = [i.sizeHint().width() for i in self._items if not i.isEmpty()]
        n = self._even or len(shown)
        w = (max(shown, default=0) * n if self._even else sum(shown)) + self.spacing() * max(0, n - 1) + self._around()[0]
        return QSize(w, self.heightForWidth(w))

    def _place(self, r: QRect, move: bool) -> int:
        gap, shown = self.spacing(), [(k, i) for k, i in enumerate(self._items) if not i.isEmpty()]
        m, dy = self.contentsMargins(), self._around()[1]
        r = r.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        if not shown:
            return dy
        high = max(i.sizeHint().height() for _, i in shown)
        if self._even:
            widest = max(i.sizeHint().width() for _, i in shown)
            cols = max(1, min(self._even, (r.width() + gap) // (widest + gap)))
            lines = [shown[k:k + cols] for k in range(0, len(shown), cols)]
        else:
            lines, x = [[]], 0
            for k, i in shown:
                w = i.sizeHint().width()
                if lines[-1] and x + w > r.width():
                    lines.append([])
                    x = 0
                lines[-1].append((k, i))
                x += w + gap
        rtl = self.parentWidget() is not None and self.parentWidget().isRightToLeft()
        for n, line in enumerate(lines if move else ()):
            y, x = r.y() + n * (high + gap), r.x()
            if self._even:
                w = (r.width() - gap * (cols - 1)) // cols
                sizes = [w] * len(line)
            else:
                sizes = [min(i.sizeHint().width(), r.width()) for _, i in line]
            free = r.width() - sum(sizes) - gap * (len(line) - 1)
            for (k, i), w in zip(line, sizes):
                if self._split is not None and k >= self._split and free > 0 and (i is not line[0][1] or len(lines) == 1):
                    x, free = x + free, 0
                at = r.x() + r.right() + 1 - x - w if rtl else x
                i.setGeometry(QRect(QPoint(at, y), QSize(w, high)))
                x += w + gap
        return len(lines) * high + gap * (len(lines) - 1) + dy


def rtl_room(label):
    """Right to left, Qt puts the space a line was broken at outside the label and cuts a letter there."""
    if label.isRightToLeft():
        label.setContentsMargins(5, 0, 0, 0)


class WrapCheck(QCheckBox):
    """A check box whose text goes on to the next line. The text is ready: translated, or a name."""

    def __init__(self, F, text: str, px=11.5):
        super().__init__()
        self.words = F.label("", px, wrap=True)
        F.set_verbatim(self.words, text)
        self.words.setTextFormat(Qt.TextFormat.PlainText)
        self.words.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAccessibleName(text)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(0)
        lay.addSpacing(23)                             # the box: on the right in Arabic, margins don't turn round
        lay.addWidget(self.words, 1)
        rtl_room(self.words)
        p = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        p.setHeightForWidth(True)
        self.setSizePolicy(p)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return max(18, self.words.heightForWidth(max(1, w - 23)) + 4)

    def sizeHint(self):
        w = self.words.fontMetrics().horizontalAdvance(self.words.text()) + 32
        return QSize(w, self.heightForWidth(w))

    def minimumSizeHint(self):
        return QSize(23 + 60, 18)


def page(w: QWidget, margins=(18, 16, 18, 16), spacing=10) -> QVBoxLayout:
    """The window's own layout, inside an area that scrolls down when the window is too low."""
    area = w.page_area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setStyleSheet("QScrollArea{background:transparent;border:none}QWidget#smallfit{background:transparent}")
    inner = QWidget()
    inner.setObjectName("smallfit")
    v = QVBoxLayout(inner)
    v.setContentsMargins(*margins)
    v.setSpacing(spacing)
    area.setWidget(inner)
    area.viewport().setAutoFillBackground(False)
    inner.setAutoFillBackground(False)
    out = QVBoxLayout(w)
    out.setContentsMargins(0, 0, 0, 0)
    out.addWidget(area)
    return v


def open_at(F, w: QWidget, width: int, least: int = 0):
    """As wide as asked and as tall as the page needs (at least `least`), within the screen."""
    F.fit_window(w, width, 4000, 220, 120)
    inner = w.page_area.widget()
    need = max(least, inner.layout().totalHeightForWidth(w.width()) if inner.layout().hasHeightForWidth()
               else inner.sizeHint().height())
    w.resize(w.width(), min(w.height(), need))


def side_scroll(side) -> QScrollArea:
    """The list of pages in a scroll area as wide as it: on a low screen its rows lay on each other."""
    a = QScrollArea()
    a.setWidget(side)
    a.setWidgetResizable(True)
    a.setFrameShape(QFrame.Shape.NoFrame)
    a.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    a.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    a.setFixedWidth(side.width())
    a.verticalScrollBar().rangeChanged.connect(lambda *_: _side_width(a))
    return a


def _side_width(area: QScrollArea):
    """The bar, when there is one, stands beside the rows, not over them."""
    area.setFixedWidth(area.widget().width() + (10 if area.verticalScrollBar().maximum() > 0 else 0))


def side_icons(area: QScrollArea, wide: int, buttons, words, on: bool) -> bool:
    """The list as icons (`on`), each named by its tooltip, or whole again. `buttons`: its rows;
    `words`: what stands there without an icon. True when that changed."""
    if on == bool(getattr(area, "_icons", False)):
        return False
    area._icons = on
    for b in buttons:
        if on:
            b._words, b._tip = b.text(), b.toolTip()
        b.setText("" if on else b._words)
        b.setToolTip(b._words.strip() if on else b._tip)
        b.setAccessibleName(b._words.strip() if on else "")
    for w in words:
        w.setVisible(not on)
    area.widget().setFixedWidth(SIDE_ICONS if on else wide)
    _side_width(area)
    return True


# Thai is written without spaces and Qt on Windows has no dictionary to break it by: a phrase was one
# word, wider than the window. A vowel written before its consonant always begins a syllable, and
# three of the signs always end one.
_THAI = re.compile("(?<=[\u0e01-\u0e3a\u0e45-\u0e4e])(?=[\u0e40-\u0e44])|(?<=[\u0e30\u0e33\u0e46])(?=[\u0e01-\u0e2e])")


BREAK = "\u200b"           # no width: a line may end here


def soft_thai(text: str) -> str:
    return _THAI.sub(BREAK, text)
