# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The panel in small, to arrange on the picture itself (Settings → "Panel layout"): each block is
drawn as it looks, is dragged to its place, leaves with its minus and comes back from below with a
click. With the keyboard: Tab to a block, Ctrl + ↑ / ↓ moves it, Delete takes it off, Enter opens
the same as a menu (that is also what a screen reader presses).

`sketch` draws one block, `thumb` a whole layout (the templates). Both draw with the colours, the key
style and the key shape in use, in the panel's own pixels, scaled down by `u`."""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QFont, QFontMetricsF, QGuiApplication, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QAbstractButton, QApplication, QMenu, QScrollArea, QWidget

import fling_layout as LY
import fling_tiles as TL

F = None          # the fling_app module (fling_layout.bind)

ADD = "Добавить"
HINT = "Перетащите блок на другое место. С клавиатуры — Ctrl + ↑ / ↓."
BESIDE = "Рядом с пультом"
MINI_NOTE = "Мини-пульт берёт отсюда только вид кнопок и карточку трансляции."
PHRASES = [
    (BESIDE, "Beside the remote"),
    (MINI_NOTE, "The mini remote only uses the button look and the casting card from here."),
    (HINT, "Drag a block to another place. On the keyboard: Ctrl + ↑ / ↓."),
]

AL, AC, AR = Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignHCenter, Qt.AlignmentFlag.AlignRight
BOLD = QFont.Weight.DemiBold


# ---------------------------------------------------------------- the drawing

def height(lay: dict, block: str) -> float:
    """How tall a block's picture is, in the panel's pixels."""
    k = LY.key_scale(lay)
    if block == "modes":
        if lay["pad"] == "media":
            return 44 * k + 10 + 28 * k + 8 + 12
        ring = 140 * LY.ring_scale(lay) + 10 + 30 * k
        return ring if lay["pad"] else 28 + 10 + ring
    return {"tv": 36, "volume": 18, "apps": 50, "keyboard": 26, "cast": 98, "quick": 34}[block]


class _Pen:
    """The painter with what every block needs: rounded shapes, icons, words (bars when tiny)."""

    def __init__(self, p: QPainter, words: bool):
        self.p, self.words = p, words

    def box(self, x, y, w, h, r, color):
        self.p.setPen(Qt.PenStyle.NoPen); self.p.setBrush(color)
        self.p.drawRoundedRect(QRectF(x, y, w, h), r, r)

    def icon(self, name, cx, cy, size, color, weight=1.7):
        pm = F.glyph(name, size, color, weight).pixmap(QSize(size, size))
        self.p.drawPixmap(QRectF(cx - size / 2, cy - size / 2, size, size), pm, QRectF(pm.rect()))

    def text(self, x, y, w, h, s, px, color, weight=QFont.Weight.Normal, align=AL):
        f = F.font(px, weight)
        m = QFontMetricsF(f)
        s = F.tr(s)
        if not self.words:
            n = min(w, m.horizontalAdvance(s))
            c = type(color)(color); c.setAlphaF(c.alphaF() * 0.6)
            at = x if align == AL else x + w - n if align == AR else x + (w - n) / 2
            self.box(at, y + h / 2 - px / 4, n, px / 2, px / 4, c)
            return
        if m.horizontalAdvance(s) > w:                     # only a picture: the block's name is over it
            s = m.elidedText(s, Qt.TextElideMode.ElideRight, w)
        self.p.setFont(f); self.p.setPen(color)
        self.p.drawText(QRectF(x, y, w, h), int(align | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine), s)

    def key(self, cx, cy, size, icon=None, acc=False, word=None):
        bg, fg, _, _, _, line = F.key_colors(acc)
        F.paint_body(self.p, QRectF(cx - size / 2, cy - size / 2, size, size), bg, line, F.key_line(acc))
        if icon:
            self.icon(icon, cx, cy, max(8, round(size * 0.46)), fg)
        elif word:
            self.text(cx - size / 2, cy - size / 2, size, size, word, 12, fg, BOLD, AC)

    def pill(self, x, y, w, h, icon, word, acc=False):
        bg, fg, _, _, _, line = F.key_colors(acc)
        F.paint_body(self.p, QRectF(x, y, w, h), bg, line, F.key_line(acc))
        n = min(QFontMetricsF(F.font(12, BOLD)).horizontalAdvance(F.tr(word)), w - 34)
        x0 = x + (w - n - 20) / 2
        self.icon(icon, x0 + 7, y + h / 2, 14, fg)
        self.text(x0 + 20, y, n + 2, h, word, 12, fg, BOLD)


def sketch(p: QPainter, lay: dict, block: str, x: float, y: float, u: float, words=True):
    """The block as it looks in the panel; `u`: the scale."""
    T = F.T
    W, k = LY.panel_width(lay) - 24.0, LY.key_scale(lay)
    H = height(lay, block)
    p.save()
    p.translate(x, y); p.scale(u, u)
    d = _Pen(p, words)
    mid = W / 2
    if block == "tv":
        d.text(0, 0, 84, 15, "На телевизоре", 11, T.fg_a(0.6))
        d.text(0, 17, 84, 19, "YouTube", 14, T.fg, BOLD)
        red = F.QColor(F.PowerKey.RED)
        soft = F.QColor(red); soft.setAlphaF(0.17)
        F.paint_body(p, QRectF(W - 92, 2, 92, 32), soft, None, st="tonal")
        n = min(QFontMetricsF(F.font(12, BOLD)).horizontalAdvance(F.tr("Питание")), 54)
        x0 = W - 46 - (n + 19) / 2
        d.icon("power", x0 + 7, 18, 14, red)
        d.text(x0 + 19, 2, n + 2, 32, "Питание", 12, red, BOLD)
        word = F.tr("Ещё") + " ▾"
        n = QFontMetricsF(F.font(12, BOLD)).horizontalAdvance(word) + 22
        said = n <= W - 92 - 14 - 8 - 84                    # its word, or dots, as in the panel
        w = n if said else 32
        bg, fg, _, _, _, line = F.key_colors()
        F.paint_body(p, QRectF(W - 92 - 14 - w, 2, w, 32), bg, line, F.key_line())
        if said:
            d.text(W - 92 - 14 - w, 2, w, 32, word, 12, fg, BOLD, AC)
        else:
            d.icon("more", W - 92 - 14 - w / 2, 18, 16, fg)
    elif block == "modes":
        top = 0.0
        if lay["pad"] is None:
            d.box(0, 0, W, 28, F.SEG_R, T.surface2)
            w = (W - 4) / 4
            d.box(2, 2, w, 24, F.SEG_PILL_R, T.primary_container)
            for i, m in enumerate(("Стрелки", "Мышь", "Цифры", "Медиа")):
                d.text(2 + w * i + 2, 0, w - 4, 28, m, 11.5, T.on_primary_container if i == 0 else T.fg_a(0.7),
                       BOLD if i == 0 else QFont.Weight.Normal, AC)
            top = 38.0
        if lay["pad"] == "media":
            cy = 22 * k
            at = mid - 98 * k
            for name, size in (("prev", 30), ("rew", 34), ("pause", 44), ("fwd", 34), ("next", 30)):
                d.key(at + size * k / 2, cy, size * k, name, name == "pause")
                at += (size + 6) * k
            cy = 44 * k + 10 + 14 * k
            d.key(mid - 82 * k, cy, 28 * k, "stop")
            for i in (0, 1):
                bg, _, _, _, _, line = F.key_colors()
                F.paint_body(p, QRectF(mid + (-62 + 74 * i) * k, cy - 14 * k, 68 * k, 28 * k), bg, line, F.key_line())
                d.box(mid + (-46 + 74 * i) * k, cy - 2, 36 * k, 4, 2, T.fg_a(0.45))
            for i, c in enumerate(("#e5483f", "#34b55a", "#e8c22e", "#3a7be0")):
                d.box(mid - 72 + i * 38, H - 12, 30, 12, 6, F.QColor(c))
        else:
            D = 140 * LY.ring_scale(lay)
            r = LY.ring_scale(lay)
            cy = top + D / 2
            st = T.key_style
            p.setPen(QPen(T.outline, 1.5) if st in ("outline", "contrast") else Qt.PenStyle.NoPen)
            p.setBrush(Qt.BrushStyle.NoBrush if st in ("outline", "ghost") else T.surface2)
            p.drawPath(F.key_path(QRectF(mid - D / 2 + 1, cy - D / 2 + 1, D - 2, D - 2)))
            ink = F.key_colors(quiet=True)[1]
            for name, ox, oy in (("up", 0, -1), ("down", 0, 1), ("left", -1, 0), ("right", 1, 0)):
                far = D / 2 - 22 * r
                d.icon(name, mid + ox * far, cy + oy * far, round(16 * r), ink, 2.0)
            d.key(mid, cy, 44 * r, acc=True, word="OK")
            y0, h = top + D + 10, 30 * k
            w = min(96 * max(1.0, k), (W - 8) / 2)
            d.pill(mid - 4 - w, y0, w, h, "back", "Назад")
            d.pill(mid + 4, y0, w, h, "home", "Домой")
    elif block == "volume":
        d.icon("spk_wave", 8, 9, 16, T.fg_a(0.6), 1.3)
        d.box(26, 7, W - 64, 4, 2, T.tonal)
        d.box(26, 7, (W - 64) * 0.4, 4, 2, T.primary)
        p.setBrush(T.primary); p.drawEllipse(QPointF(26 + (W - 64) * 0.4, 9), 6, 6)
        d.text(W - 34, 0, 34, 18, "40%", 11, T.fg_a(0.75), BOLD, AR)
    elif block == "apps":
        n = lay["tiles"] or 3
        w = (W - 6 * (n - 1)) / n
        for i in range(n):
            at = i * (w + 6)
            d.box(at, 0, w, H, 8, T.surface2)
            c = F.QColor(("#e5483f", "#3a7be0", "#34b55a", "#e8c22e", "#a45bd8")[i])
            c.setAlphaF(0.85)
            d.box(at + w / 2 - 11, 8, 22, 22, 6, c)
            d.box(at + w / 2 - min(18, w * 0.32), 37, min(36, w * 0.64), 4, 2, T.fg_a(0.45))
    elif block == "keyboard":
        d.pill(0, 0, W, H, "type", "Ввести текст")
    elif block == "cast":
        d.box(0, 0, 78, 46, 8, T.primary_container)
        d.icon("play", 39, 23, 18, T.on_primary_container)
        d.box(90, 9, (W - 90) * 0.8, 7, 3.5, T.fg_a(0.7))
        d.box(90, 26, (W - 90) * 0.45, 5, 2.5, T.fg_a(0.35))
        d.box(0, 54, W, 4, 2, T.tonal)
        d.box(0, 54, W * 0.35, 4, 2, T.primary)
        at = mid - 75
        for name, size in (("rew", 28), ("pause", 34), ("fwd", 28), ("stop", 28)):
            d.key(at + size / 2, 81, size, name, name == "pause")
            at += size + 10
    elif block == "quick":
        tools = (("tv_plus", F.tr("Подключение…").rstrip(".…")), ("palette", F.tr("Тема")), ("gear", F.tr("Настройки")))
        f = QFontMetricsF(F.font(11))
        wide = [f.horizontalAdvance(word) for _, word in tools]
        gap = min(28.0, max(6.0, (W - sum(wide)) / 3))
        at = (W - sum(wide) - gap * 2) / 2
        for (name, word), n in zip(tools, wide):
            F.line_icon(name, 16, T.fg_a(0.75)).paint(p, QRectF(at + n / 2 - 8, 1, 16, 16).toRect())
            d.text(at - 2, 19, n + 4, 14, word, 11, T.fg_a(0.75), align=AC)
            at += n + gap
    p.restore()


def thumb(p: QPainter, lay: dict, r: QRectF):
    """A whole layout in small: the panel's frame and its blocks, top to bottom."""
    T = F.T
    ids = [b for b in (*lay["order"], *LY.FIXED) if b not in lay["hidden"]]
    tall = sum(height(lay, b) + 10 for b in ids) - 10
    u = min((r.width() - 10) / (LY.panel_width(lay) - 24), (r.height() - 12) / tall)
    w = (LY.panel_width(lay) - 24) * u
    p.setPen(QPen(T.fg_a(0.14), 1)); p.setBrush(T.bg)
    p.drawRoundedRect(QRectF(r.center().x() - w / 2 - 5, r.top(), w + 10, r.height()), 7, 7)
    y = r.top() + (r.height() - tall * u) / 2
    for b in ids:
        sketch(p, lay, b, r.center().x() - w / 2, y, u, words=False)
        y += (height(lay, b) + 10) * u


def only(p: QPainter, lay: dict, block: str, r: QRectF):
    """One block in the middle of `r`, as big as it fits."""
    W, H = LY.panel_width(lay) - 24, height(lay, block)
    u = min(r.width() / W, r.height() / H)
    sketch(p, lay, block, r.center().x() - W * u / 2, r.center().y() - H * u / 2, u, words=False)


def key(p: QPainter, r: QRectF, size: float):
    _Pen(p, True).key(r.center().x(), r.center().y(), size, "spk_plus")


def tiles(p: QPainter, r: QRectF, n: int):
    """Two rows of `n` app tiles; 0 (FlingPort picks): faint, of no certain number."""
    T, cols = F.T, n or 3
    w = min(16.0, (r.width() - 3 * (cols - 1)) / cols)
    h = min(w, (r.height() - 3) / 2)
    x0, y0 = r.center().x() - (cols * (w + 3) - 3) / 2, r.center().y() - h - 1.5
    p.setPen(QPen(T.fg_a(0.4), 1, Qt.PenStyle.DotLine) if n == 0 else Qt.PenStyle.NoPen)
    p.setBrush(T.fg_a(0.10) if n == 0 else T.primary)
    for i in range(2 * cols):
        p.drawRoundedRect(QRectF(x0 + i % cols * (w + 3), y0 + i // cols * (h + 3), w, h), 2.5, 2.5)


def view(p: QPainter, r: QRectF, mode: str):
    """The app's three views on a small screen (fling_studio): the little panel, the usual one with
    its second window, the big window."""
    T, d = F.T, _Pen(p, False)
    p.setPen(QPen(T.fg_a(0.22), 1)); p.setBrush(T.fg_a(0.05))
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
    d.box(r.left() + 1, r.bottom() - 6, r.width() - 2, 5, 2, T.fg_a(0.14))        # the taskbar and the tray

    def window(x, y, w, h):
        p.setPen(QPen(T.fg_a(0.3), 0.8)); p.setBrush(T.bg)
        p.drawRoundedRect(QRectF(x, y, w, h), 3, 3)

    def ring(cx, cy, size):
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(T.surface2); p.drawEllipse(QPointF(cx, cy), size, size)
        p.setBrush(T.primary); p.drawEllipse(QPointF(cx, cy), size * 0.4, size * 0.4)

    def rows(x, y, w, n, color):
        for i in range(n):
            d.box(x, y + i * 5, w, 3, 1.5, color)
    right, low = r.right() - 4, r.bottom() - 9
    if mode == "mini":
        window(right - 27, low - 17, 27, 17)
        rows(right - 24, low - 14, 15, 1, T.fg_a(0.45))
        for i in range(4):
            d.box(right - 24 + i * 6, low - 8, 4.5, 4.5, 2.2, T.primary)
    elif mode == "standard":
        window(right - 24, low - 36, 24, 36)
        rows(right - 21, low - 33, 18, 1, T.fg_a(0.45))
        ring(right - 12, low - 19, 7.5)
        rows(right - 21, low - 8, 18, 1, T.primary)
        window(right - 50, low - 30, 23, 30)
        d.box(right - 47, low - 27, 17, 9, 2, T.primary)
        rows(right - 47, low - 14, 17, 2, T.fg_a(0.3))
    else:
        window(r.left() + 6, r.top() + 5, r.width() - 12, r.height() - 15)
        rows(r.left() + 10, r.top() + 10, 14, 4, T.fg_a(0.3))
        ring(r.left() + 40, r.top() + 23, 10)
        d.box(right - 26, r.top() + 9, 20, 10, 2, T.primary)
        d.box(right - 26, r.top() + 22, 20, 14, 2, T.fg_a(0.2))


VIEW_ICON = 44                 # px: such a picture in a menu


def view_icon(mode: str, on: bool) -> QIcon:
    """`view` for a line of the panel's menu; `on`: the one in use, in an accent frame with a tick."""
    scr = QGuiApplication.primaryScreen()
    dpr = (scr.devicePixelRatio() if scr else 1.0) * 2
    pm = QPixmap(round(VIEW_ICON * dpr), round(VIEW_ICON * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    u = VIEW_ICON / 84
    p.translate(0, (VIEW_ICON - 52 * u) / 2); p.scale(u, u)
    view(p, QRectF(0, 0, 84, 52), mode)
    if on:
        p.setPen(QPen(F.T.accent, 4)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(2, 2, 80, 48), 6, 6)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(F.T.accent)
        p.drawEllipse(QPointF(15, 15), 12, 12)
        F.paint_check(p, QRectF(5, 5, 20, 20), F.T.bg, 3.5)
    p.end()
    return QIcon(pm)


# ---------------------------------------------------------------- the panel to arrange

GRIP, OFF = 24, 30             # px beside the picture: the dots, the minus
CAP = 17                       # over the picture: the block's name
GAP = 5
HEAD, FOOT = 36, 32            # the panel's own first and last row: they stay


class _Minus(QAbstractButton):
    """Takes the block off (or, below, puts it back: a plus)."""

    def __init__(self, strip):
        super().__init__(strip)
        self.setFixedSize(OFF, OFF)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setProperty("ownRing", True)

    def paintEvent(self, e):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QRectF(self.rect()).center()
        add = not self.parent().on
        hot = self.underMouse() or self.isDown()
        p.setPen(QPen(T.accent, 2) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(T.primary if add and hot else T.tonal if add else T.fg_a(0.24 if hot else 0.12))
        p.drawEllipse(c, 10.5, 10.5)
        pen = QPen(T.on_primary if add and hot else T.on_tonal if add else T.fg, 2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(c.x() - 4.5, c.y()), QPointF(c.x() + 4.5, c.y()))
        if add:
            p.drawLine(QPointF(c.x(), c.y() - 4.5), QPointF(c.x(), c.y() + 4.5))
        p.end()


class Strip(QAbstractButton):
    """One block of the board. A press on it (a key, a screen reader) opens what can be done with it."""

    def __init__(self, board, block: str):
        super().__init__(board)
        self.board, self.block, self.name = board, block, LY.name(block)
        self.beside = False                              # not in the remote's window: shown or hidden only
        self.on, self.lifted, self._ring, self._press = True, False, False, None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setProperty("ownRing", True)
        self.minus = _Minus(self)
        self.minus.clicked.connect(lambda: board.toggled(self))
        self.clicked.connect(self.menu)
        self._go = F.Tween(self, lambda v: self.move(self.x(), round(v)))

    @property
    def fixed(self) -> bool:
        return self.beside or self.block in LY.FIXED

    def show_state(self, on: bool, place: int, of: int):
        self.on = on
        word = F.tr("Скрыть" if on else "Показать")
        self.minus.setToolTip(word)
        self.minus.setAccessibleName(f"{word}: {self.name}")
        # its place in the name: moved with the keys, a screen reader says the new one
        self.setAccessibleName(f"{self.name}, {place} / {of}" if on and not self.fixed else self.minus.accessibleName()
                               if not on else self.name)
        self.setAccessibleDescription(F.tr(HINT) if on and not self.fixed else "")
        self.setCursor(Qt.CursorShape.PointingHandCursor if not on else Qt.CursorShape.ArrowCursor if self.fixed
                       else Qt.CursorShape.OpenHandCursor)
        self.update()

    def caption(self) -> list[str]:
        return TL.lines(self.name, F.font(11), self.board.width() - 12 - GRIP - OFF - 4)

    def tall(self) -> int:
        k = self.board.unit() * (1.0 if self.on else 0.62)
        return round(5 + CAP * len(self.caption()) + height(self.board.lay, self.block) * k + 9)

    def cut(self) -> bool:
        """Its name doesn't fit (for the tests)."""
        m = QFontMetricsF(F.font(11))
        return self.height() < self.tall() or max(map(m.horizontalAdvance, self.caption())) > self.width() - GRIP - OFF - 4

    def go(self, y: int, animate: bool):
        self._go.v = float(self.y())
        self._go.to(y, 140, now=not animate)

    def resizeEvent(self, e):
        self.minus.move(self.width() - OFF - 2, (self.height() - OFF) // 2)

    # --- what can be done with it
    def menu(self):
        if not self.on:
            self.board.toggled(self)
            return
        m = QMenu(self)
        seq = self.board.shown()
        i = seq.index(self) if self in seq else 0
        if not self.fixed:
            m.addAction(F.tr("Выше"), lambda: self.board.step(self, -1)).setEnabled(i > 0)
            m.addAction(F.tr("Ниже"), lambda: self.board.step(self, 1)).setEnabled(i < len(seq) - 1)
        m.addAction(F.tr("Скрыть"), lambda: self.board.toggled(self))
        m.exec(self.mapToGlobal(self.rect().center()))

    def contextMenuEvent(self, e):
        self.menu()

    def keyPressEvent(self, e):
        k = e.key()
        up = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(k)
        if k == Qt.Key.Key_Escape and self.board.drag is not None:
            self.board.cancel()
        elif up and e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if self.on and not self.fixed:
                self.board.step(self, up)
        elif up:
            self.board.neighbour(self, up)
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.menu()
        elif k in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.on:
            self.board.toggled(self)
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e):
        self._ring = e.reason() in TL.TAB
        super().focusInEvent(e)

    # --- the mouse: a press and a move lift it
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._ring = False
            self._press = e.position()
            e.accept()

    def mouseMoveEvent(self, e):
        if self._press is None or not self.on or self.fixed:
            return
        b = self.board
        if b.drag is None and (e.position() - self._press).manhattanLength() >= QApplication.startDragDistance():
            b.lift(self, self._press.y())
        if b.drag is self:
            b.follow(e.globalPosition())

    def mouseReleaseEvent(self, e):
        was, self._press = self._press, None
        if self.board.drag is self:
            self.board.drop()
        elif was is not None and not self.on and self.rect().contains(e.position().toPoint()):
            self.board.toggled(self)

    def paintEvent(self, e):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        hover = self.underMouse()
        if self.lifted:
            p.setPen(QPen(T.accent, 1.5)); p.setBrush(F.Theme.mix(T.bg, T.accent, 0.22))
        elif self.on:
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(T.fg_a(0.09 if hover else 0.05))
        else:
            pen = QPen(T.fg_a(0.5 if hover else 0.28), 1); pen.setDashPattern([4, 3])
            p.setPen(pen); p.setBrush(T.fg_a(0.05 if hover else 0.0))
        p.drawRoundedRect(r, 10, 10)
        if self._ring and self.hasFocus():
            p.setPen(QPen(T.accent, 2)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawRoundedRect(r, 10, 10)
        if self.on and not self.fixed:
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(T.fg_a(0.75 if hover or self.lifted else 0.45))
            for i in range(6):
                p.drawEllipse(QPointF(10 + i % 2 * 6, self.height() / 2 - 6 + i // 2 * 6), 1.6, 1.6)
        b = self.board
        name = self.caption()
        room = QRectF(GRIP, 5, self.width() - GRIP - OFF - 4, CAP * len(name))
        p.setPen(T.fg_a(0.75)); p.setFont(F.font(11))
        p.drawText(room, int(Qt.AlignmentFlag.AlignCenter), "\n".join(name))
        u = b.unit() * (1.0 if self.on else 0.62)
        if not self.on:
            p.setOpacity(0.55)
        sketch(p, b.lay, self.block, room.center().x() - (LY.panel_width(b.lay) - 24) * u / 2, room.bottom() + 2, u)
        p.end()


class Board(QWidget):
    """The panel: its first and last row as they are, the blocks between them, the hidden ones below.
    `on_order(visible ids)` and `on_toggle(id)` tell the page, which answers with show_layout()."""
    LEAST, MOST = 236, 340

    def __init__(self, lay: dict, on_order, on_toggle):
        super().__init__()
        self.lay, self.on_order, self.on_toggle = lay, on_order, on_toggle
        self.drag, self._grab, self._was, self._at = None, 0.0, [], None
        self.setMinimumWidth(self.LEAST)
        self.setMaximumWidth(self.MOST)
        self.strips = {b: Strip(self, b) for b in (*LY.MOVABLE, *LY.FIXED)}
        self.order: list[Strip] = []
        self._edge = QTimer(self, interval=16)
        self._edge.timeout.connect(self._scroll)
        self.show_layout(lay, animate=False)

    def sizeHint(self):
        return QSize(self.MOST, self.height())

    def minimumSizeHint(self):
        return QSize(self.LEAST, self.height())

    def unit(self) -> float:
        """One pixel of the panel, here: the same for every key size, so big keys look big."""
        return (self.width() - 12 - GRIP - OFF - 4) / (LY.PANEL_W["l"] - 24)

    def shown(self) -> list:
        """The blocks that can be moved, from top to bottom."""
        return [s for s in self.order if s.on and not s.fixed]

    def show_layout(self, lay: dict, beside=(), animate=True):
        """`beside`: the blocks that stand in the second window (or a column of Studio) now."""
        self.lay = lay
        for b, s in self.strips.items():
            s.beside = b in beside
        on = [b for b in lay["order"] if b not in lay["hidden"] and b not in beside]
        for b, s in self.strips.items():
            s.show_state(b not in lay["hidden"], on.index(b) + 1 if b in on else 0, len(on))
        all_ = [self.strips[b] for b in (*lay["order"], *LY.FIXED)]
        self.order = sorted(all_, key=self._part)
        self._arrange(animate)
        first = None
        for s in self.order:                              # Tab goes from top to bottom
            for w in (s, s.minus):
                if first is not None:
                    QWidget.setTabOrder(first, w)
                first = w

    @staticmethod
    def _part(s: Strip) -> int:
        """Where it stands: 0 in the remote's window, 1 beside it, 2 taken off."""
        return 2 if not s.on else 1 if s.beside else 0

    def _tops(self) -> dict:
        y, out, part = HEAD, {}, 0
        self._heads = {}                                 # the part → the top of its heading
        self._foot = None
        for s in self.order:
            if self._part(s) != part:
                if self._foot is None:
                    self._foot, y = y, y + FOOT
                part = self._part(s)
                self._heads[part] = y + 8
                y += 34
            out[s] = y
            y += s.tall() + GAP
            if part == 1:
                self._beside_low = y
        if self._foot is None:
            self._foot = y
            y += FOOT
        self._low = y
        return out

    def _arrange(self, animate: bool):
        tops = self._tops()
        for s, y in tops.items():
            s.resize(self.width() - 12, s.tall())
            if s is not self.drag:
                if s.x() != 6:
                    s.move(6, y)
                s.go(y, animate and self.isVisible())
        self.setFixedHeight(self._low)
        self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if e.size().width() != e.oldSize().width():
            self._arrange(False)

    # --- moving
    def toggled(self, s: Strip):
        if self.drag is None:
            self.on_toggle(s.block)

    def step(self, s: Strip, by: int):
        seq = self.shown()
        i = seq.index(s)
        j = i + by
        if self.drag is not None or not 0 <= j < len(seq):
            return
        seq.insert(j, seq.pop(i))
        self.on_order([x.block for x in seq])
        area = self._area()
        if area is not None:
            QTimer.singleShot(160, lambda: area.ensureWidgetVisible(s, 0, 24))

    def neighbour(self, s: Strip, by: int):
        i = self.order.index(s) + by
        if 0 <= i < len(self.order):
            self.order[i].setFocus(Qt.FocusReason.TabFocusReason)

    def lift(self, s: Strip, grab: float):
        self.drag, self._grab, self._was, self._at = s, grab, list(self.order), None
        s.lifted = True
        s._go.stop()
        s.raise_()
        s.setCursor(Qt.CursorShape.ClosedHandCursor)
        s.update()
        self._edge.start()

    def follow(self, at=None):
        """The lifted block goes with the mouse (`at`, on the screen); the others make room."""
        s = self.drag
        self._at = at or self._at
        seq = self.shown()
        tops = self._tops()
        y = self.mapFromGlobal(self._at).y() - self._grab
        low = tops[seq[0]]
        high = self._foot - GAP - s.height() + 6
        y = max(low - 6, min(high, y))
        s.move(6, round(y))
        rest, now = [x for x in seq if x is not s], seq.index(s)
        # its edge passes the middle of a neighbour: a tall block gets past a low one at the very end, too
        to = sum((y if i < now else y + s.height()) > tops[x] + x.height() / 2 for i, x in enumerate(rest))
        if to != now:
            rest.insert(to, s)
            self.order = rest + [x for x in self.order if x not in seq]
            self._arrange(True)

    def _area(self):
        w = self.parentWidget()
        while w is not None and not isinstance(w, QScrollArea):
            w = w.parentWidget()
        return w

    def _scroll(self):
        """Near the edge of the window the page moves along under the mouse."""
        area = self._area()
        if self.drag is None or area is None or self._at is None:
            return
        y = area.viewport().mapFromGlobal(self._at).y()
        h, zone = area.viewport().height(), 48
        by = -min(1.0, (zone - y) / zone) if y < zone else min(1.0, (y - h + zone) / zone) if y > h - zone else 0
        bar = area.verticalScrollBar()
        was = bar.value()
        bar.setValue(was + round(by * 10))
        if bar.value() != was:
            self.follow()

    def _down(self) -> Strip:
        s, self.drag = self.drag, None
        self._edge.stop()
        s.lifted = False
        s.setCursor(Qt.CursorShape.OpenHandCursor)
        s.update()
        return s

    def drop(self):
        self._down()
        self._arrange(True)
        if self.order != self._was:
            self.on_order([x.block for x in self.shown()])

    def cancel(self):
        """Esc: everything as it was."""
        self._down()._press = None
        self.order = self._was
        self._arrange(True)

    def paintEvent(self, e):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        W, low = self.width(), self._foot + FOOT
        p.setPen(QPen(T.fg_a(0.16), 1)); p.setBrush(T.bg)
        p.drawRoundedRect(QRectF(0.5, 0.5, W - 1, low - 1), F.PANEL_R, F.PANEL_R)
        d = _Pen(p, True)
        # what never moves: the switch to LIVE and the menu above, the TV below
        w = min(80.0, QFontMetricsF(F.font(11, BOLD)).horizontalAdvance(F.tr("Пульт")) + 16)
        d.box(10, 7, w + 58, 24, F.SEG_R, T.surface2)
        d.box(12, 9, w, 20, F.SEG_PILL_R, T.primary_container)
        d.text(14, 9, w - 4, 20, "Пульт", 11, T.on_primary_container, BOLD, AC)
        d.box(12 + w + 9, 16.5, 5, 5, 2.5, T.red_dot)
        d.text(12 + w + 19, 9, 40, 20, "LIVE", 11, T.fg_a(0.7))
        d.text(W - 110, 9, 98, 20, F.tr("Меню") + " ▾", 11, T.fg_a(0.8), align=AR)
        y = self._foot
        p.fillRect(QRectF(12, y + 1, W - 24, 1), T.fg_a(0.12))
        d.box(14, y + 14, 6, 6, 3, T.green_dot)
        d.text(27, y + 3, W - 41, FOOT - 6, F.tr("ТВ") + " ▾", 12, T.fg)
        for part, top in self._heads.items():
            d.text(10, top, W - 20, 20, BESIDE if part == 1 else ADD, 11, T.fg_a(0.7), BOLD)
        if 1 in self._heads:                             # the second window
            top = self._heads[1] - 2
            p.setPen(QPen(T.fg_a(0.16), 1)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(0.5, top + 0.5, W - 1, self._beside_low - top), F.PANEL_R, F.PANEL_R)
        p.end()
