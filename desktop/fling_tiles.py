# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Pictures instead of tables: a choice shown as what it looks like (Pick, Picker), an action as an
icon over its name (Tile), a fact in a card of its own with a bar where it is an amount (Facts).

All their words are drawn whole: a name goes on to a second line, a card grows, a row has fewer in
it; `cut()` tells the tests when one still doesn't fit. Each is a button for the keyboard and for a
screen reader, with its name and whether it is chosen."""
from __future__ import annotations

from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QFont, QFontMetricsF, QPainter, QPen
from PyQt6.QtWidgets import QAbstractButton, QFrame, QGridLayout, QSizePolicy, QVBoxLayout, QWidget

import fling_smallfit as SMALL

F = None          # the fling_app module (fling_layout.bind)

TAB = (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason, Qt.FocusReason.ShortcutFocusReason)


def lines(text: str, font: QFont, w: float) -> list[str]:
    """`text` in lines no wider than `w`, broken between words only."""
    wide = QFontMetricsF(font).horizontalAdvance
    out = [""]
    for word in text.replace(SMALL.BREAK, " \u200b").split(" "):       # Thai: at its own break marks
        glue = "" if word.startswith("\u200b") else " "
        word = word.lstrip("\u200b")
        more = (out[-1] + glue + word) if out[-1] else word
        if out[-1] and wide(more) > w:
            out.append(word)
        else:
            out[-1] = more
    return out


def widest_word(text: str, font: QFont) -> float:
    wide = QFontMetricsF(font).horizontalAdvance
    return max((wide(x) for x in text.replace(SMALL.BREAK, " ").split()), default=0)


class Face(QAbstractButton):
    """A drawn button: its name whole, a ring when Tab reaches it, a wash under the mouse."""
    LEAST = 60                         # px: the narrowest it gets
    PAD = 6                            # px beside its name

    def __init__(self, name: str, on=None):
        super().__init__()
        self.name = name                                   # translated already
        self._ring = False
        self.setAccessibleName(name.replace(SMALL.BREAK, ""))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setProperty("ownRing", True)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        if on is not None:
            self.clicked.connect(lambda _=False: on())

    def words(self) -> QFont:
        return F.font(11, QFont.Weight.DemiBold)          # measured bold: a chosen one doesn't grow

    def least(self) -> int:
        return max(self.LEAST, round(widest_word(self.name, self.words())) + 2 * self.PAD + 1)

    def name_height(self, w: float) -> float:
        f = self.words()
        return len(lines(self.name, f, w - 2 * self.PAD)) * QFontMetricsF(f).height()

    def cut(self) -> bool:
        """Its name doesn't fit as it stands now (for the tests)."""
        return self.width() < self.least() or self.height() < self.sizeHint().height()

    def minimumSizeHint(self):
        return self.sizeHint()

    def focusInEvent(self, e):
        self._ring = e.reason() in TAB
        super().focusInEvent(e)
        self.update()

    def focusOutEvent(self, e):
        self._ring = False
        super().focusOutEvent(e)
        self.update()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):       # Space is Qt's own
            self.click()
        else:
            super().keyPressEvent(e)

    def draw_name(self, p, r: QRectF, color, weight=QFont.Weight.Normal, align=Qt.AlignmentFlag.AlignHCenter):
        f = F.font(11, weight)
        p.setLayoutDirection(Qt.LayoutDirection.LayoutDirectionAuto)     # an Arabic name's "…" stands at its end
        p.setFont(f)
        p.setPen(color)
        p.drawText(r, int(align | Qt.AlignmentFlag.AlignVCenter), "\n".join(lines(self.name, self.words(), r.width())))

    def draw_ring(self, p, r: QRectF, radius: float):
        if self._ring and self.hasFocus():
            p.setPen(QPen(F.T.accent, 2)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), radius, radius)


class Pick(Face):
    """One choice: a picture of it, its name under it. `draw(p, rect)` paints the picture."""

    def __init__(self, name: str, draw, pic=(48, 40)):
        super().__init__(name)
        self.draw, self.pic = draw, pic
        self.setCheckable(True)

    def least(self):
        return max(super().least(), self.pic[0] + 14)

    def sizeHint(self):
        w = self.least()
        return QSize(w, round(8 + self.pic[1] + 5 + self.name_height(w) + 7))

    def paintEvent(self, e):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        on, hover = self.isChecked(), self.underMouse()
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(T.accent, 2) if on else QPen(T.fg_a(0.10), 1))
        p.setBrush(T.surface1 if on or not hover else F.Theme.mix(T.surface1, T.fg, 0.06))
        p.drawRoundedRect(r, 10, 10)
        w, h = self.pic
        p.save()
        self.draw(p, QRectF((self.width() - w) / 2, 8, w, h))
        p.restore()
        self.draw_name(p, QRectF(self.PAD, 8 + h + 3, self.width() - 2 * self.PAD, self.height() - h - 16),
                       T.fg if on else T.fg_a(0.75), QFont.Weight.DemiBold if on else QFont.Weight.Normal)
        if self._ring and not on:
            self.draw_ring(p, r, 10)
        elif self._ring:
            p.setPen(QPen(T.fg_a(0.7), 1)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(3, 3, -3, -3), 8, 8)
        p.end()


class Picker(QWidget):
    """One of several, as pictures side by side (`cols` at most; fewer in a narrow window).
    `items`: (name, draw). Tab goes to the chosen one, the arrow keys to its neighbours."""

    def __init__(self, items, selected: int, on, cols: int, pic=(48, 40)):
        super().__init__()
        self._on, self._idx = on, -1
        lay = SMALL.Flow(6, even=cols)
        self.setLayout(lay)
        p = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        p.setHeightForWidth(True)
        self.setSizePolicy(p)
        self.b = [Pick(F.tr(name), draw, pic) for name, draw in items]
        for i, b in enumerate(self.b):
            b.clicked.connect(lambda _=False, i=i: self._click(i))
            b.installEventFilter(self)
            lay.addWidget(b)
        self._select(selected)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self.layout().heightForWidth(w)

    def _click(self, i):
        self._select(i)
        self._on(i)

    def index(self) -> int:
        return self._idx

    def select(self, i):
        self._select(i)

    def _select(self, i):
        """`i` < 0: none of them (a layout of the person's own)."""
        self._idx = i
        for k, b in enumerate(self.b):
            b.setAutoExclusive(False)                      # Qt lets no exclusive group be empty
            b.setChecked(k == i)
            b.setAutoExclusive(True)                       # …and a screen reader hears "one of these"
            b.setFocusPolicy(Qt.FocusPolicy.StrongFocus if k == max(0, i) else Qt.FocusPolicy.ClickFocus)
            b.update()

    def eventFilter(self, b, e):
        if e.type() == e.Type.KeyPress and b in self.b:
            step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Up: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Down: 1}.get(e.key())
            if step and not e.modifiers() & Qt.KeyboardModifier.ControlModifier:
                i = self.b.index(b) + step
                if 0 <= i < len(self.b):
                    self.b[i].setFocus(Qt.FocusReason.TabFocusReason)
                    self._click(i)
                return True
        return False


class Tile(Face):
    """Something to do: its icon over its name (`row`: beside it, for what is needed rarely).
    `tone`: "tonal", "quiet" (an edge only) or "danger" (red)."""

    def __init__(self, icon: str, name: str, on, tone="tonal", row=False):
        super().__init__(name, on)
        self.icon_name, self.tone, self.row = icon, tone, row

    def text(self):
        return self.name

    def least(self):
        return max(self.LEAST, round(widest_word(self.name, self.words())) + 2 * self.PAD + 1 + (28 if self.row else 0))

    def sizeHint(self):
        w = self.least()
        if self.row:
            f = self.words()
            w = max(w, min(170, round(QFontMetricsF(f).horizontalAdvance(self.name)) + 2 * self.PAD + 30))
            return QSize(w, max(32, round(self.name_height(w - 28)) + 12))
        w = max(w, 92)
        return QSize(w, max(62, round(10 + 20 + 5 + self.name_height(w) + 9)))

    def paintEvent(self, e):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        down, hover, on = self.isDown(), self.underMouse(), self.isEnabled()
        if self.tone == "tonal":
            bg, ink = T.tonal, T.on_tonal
            bg = T.primary if down else T.tonal_hover if hover else bg
            ink = T.on_primary if down else ink
            p.setPen(Qt.PenStyle.NoPen)
        else:
            ink = T.red if self.tone == "danger" else T.fg
            c = T.red if self.tone == "danger" else T.fg
            bg = type(c)(c); bg.setAlphaF(0.20 if down else 0.13 if hover else 0.04)
            edge = type(c)(c); edge.setAlphaF(0.45 if self.tone == "danger" else 0.15)
            p.setPen(QPen(edge, 1))
            r = r.adjusted(0.5, 0.5, -0.5, -0.5)
        if not on:
            p.setOpacity(0.45)
        p.setBrush(bg)
        p.drawRoundedRect(r, 10, 10)
        if self.row:
            F.paint_line_icon(p, self.icon_name, QRectF(self.PAD + 4, (self.height() - 16) / 2, 16, 16), ink)
            self.draw_name(p, QRectF(self.PAD + 28, 0, self.width() - 2 * self.PAD - 28, self.height()), ink,
                           align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignAbsolute)
        else:
            text_h = self.name_height(self.width())
            y = (self.height() - 20 - 5 - text_h) / 2
            F.paint_line_icon(p, self.icon_name, QRectF((self.width() - 20) / 2, y, 20, 20), ink)
            self.draw_name(p, QRectF(self.PAD, y + 25, self.width() - 2 * self.PAD, text_h), ink)
        self.draw_ring(p, QRectF(self.rect()), 10)
        p.end()


def grid(tiles, cols: int, gap=6) -> QWidget:
    """Tiles of one size, `cols` side by side at most, fewer in a narrow window."""
    w = QWidget()
    lay = SMALL.Flow(gap, even=cols)
    w.setLayout(lay)
    p = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
    p.setHeightForWidth(True)
    w.setSizePolicy(p)
    for t in tiles:
        lay.addWidget(t)
    return w


class Bar(QWidget):
    """How much of something is taken; red when hardly a tenth is left."""

    def __init__(self, used: float):
        super().__init__()
        self.used = max(0.0, min(1.0, used))
        self.setFixedHeight(6)
        self.setAccessibleName(f"{round(self.used * 100)} %")

    def paintEvent(self, e):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        w, h = self.width(), self.height()
        p.setBrush(T.fg_a(0.16)); p.drawRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        n = max(h, w * self.used)
        p.setBrush(T.red if self.used > 0.9 else T.primary)
        p.drawRoundedRect(QRectF(0, 0, n, h), h / 2, h / 2)
        p.end()


class Cards(QWidget):
    """Cards in equal columns: `cols` at most, fewer when one would be narrower than `least`; the
    cards of a row are as tall as its tallest."""

    def __init__(self, cols: int, least: int, gap=6):
        super().__init__()
        self.most, self.least, self.gap, self._cols, self.cards = cols, least, gap, 0, []
        self.g = QGridLayout(self); self.g.setContentsMargins(0, 0, 0, 0); self.g.setSpacing(gap)

    def set_cards(self, cards):
        for c in self.cards:
            self.g.removeWidget(c)
            c.hide()
            c.deleteLater()
        self.cards, self._cols = list(cards), 0
        self._lay()

    def _lay(self):
        cols = max(1, min(self.most, (self.width() + self.gap) // (self.least + self.gap)))
        if cols == self._cols or not self.cards:
            return
        self._cols = cols
        for i, c in enumerate(self.cards):
            self.g.addWidget(c, i // cols, i % cols)
        for k in range(self.most):
            self.g.setColumnStretch(k, 1 if k < cols else 0)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._lay()

    def minimumSizeHint(self):
        """One column: else a window with two couldn't be made narrower."""
        return QSize(self.least, super().minimumSizeHint().height())


class Facts(Cards):
    """Facts in cards, two or three in a row: (name, value, how much is taken or None)."""

    def __init__(self, cols=3):
        super().__init__(cols, 118)

    def show_facts(self, facts):
        self.set_cards([self._card(*x) for x in facts])

    @staticmethod
    def _card(name, value, used):
        c = QFrame(); c.setObjectName("fact")
        c.setStyleSheet(f"QFrame#fact{{background:{F.Theme.css(F.T.fg_a(0.05))};border-radius:10px}}")
        v = QVBoxLayout(c); v.setContentsMargins(11, 8, 11, 9); v.setSpacing(4)
        v.addWidget(F.label(name, 11, F.T.fg_a(0.6), wrap=True))
        if used is not None:
            v.addWidget(Bar(used))
        val = F.plain(F.label("", 12.5, F.T.fg, wrap=True))
        F.set_verbatim(val, value)
        val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        v.addWidget(val)
        v.addStretch(1)
        return c
