# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""A widget card dragged by its grip (≡): into the panel between its blocks, or back to the second
window. The card lifts as a picture that follows the mouse; drop targets open in every place it
may go, the one under the mouse widens. Esc, or a drop elsewhere, puts it back. Where widgets
stand: fling_widgetplaces."""
from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QVariantAnimation
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QApplication, QVBoxLayout, QWidget

import fling_platform as P
import fling_widgetplaces as WP          # fling_app: WD.WP

F = None          # the fling_app module (bind)

TARGET_H, TARGET_HOT_H = 24, 40
TARGET_MS, OPEN_MS, FLY_MS = 120, 170, 180
SMALL, SMALL_W = 0.6, 220           # the lifted card: this much of its size, at most this wide
BESIDE = QPointF(16, 18)            # beside the mouse, down and right: what is under it stays in sight
MAX_H = 16777215

PHRASES = [
    ("Отпустите мини-приложение здесь", "Drop the mini app here"),
    ("Вернуть во второе окно", "Back to the second window"),
    ("Перенести в панель", "Move to the panel"),
    ("Перетащите в панель или обратно во второе окно", "Drag to the panel or back to the second window"),
]

ACTIVE: "Session | None" = None


def bind(mod) -> None:
    global F
    if F is not None:
        return
    F = mod
    have = {ru for ru, _ in mod.EN_PHRASES}
    mod.EN_PHRASES.extend(p for p in PHRASES if p[0] not in have)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


def active() -> bool:
    return ACTIVE is not None


def card_gone(card) -> None:
    """The dragged card is being removed (its record changed): the drag ends at once — its
    session is the card's child and would be deleted under the ghost, cursor and ACTIVE."""
    if ACTIVE is not None and ACTIVE.card is card:
        ACTIVE._end(place=False)


def cancel_active() -> bool:
    """Esc while dragging: the card goes back. True if there was a drag."""
    if ACTIVE is None:
        return False
    ACTIVE.cancel()
    return True


def _anim(owner, ms, step, done=None):
    a = QVariantAnimation(owner)
    a.setStartValue(0.0); a.setEndValue(1.0)
    a.setDuration(ms)
    a.setEasingCurve(F.EASE)
    a.valueChanged.connect(lambda v: step(float(v)))
    if done is not None:
        a.finished.connect(done)
    return a


class Target(QWidget):
    """A place to drop: a dashed accent frame with a word; under the mouse it widens and fills."""

    def __init__(self, text: str, where: str):
        super().__init__()
        self.where, self.text, self.hot = where, F.tr(text), False
        self._fill = 0.0
        self.setFixedHeight(0)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._h = F.Tween(self, lambda v: self.setFixedHeight(round(v)), 0, OPEN_MS)
        self._f = F.Tween(self, self._set_fill, 0, TARGET_MS)

    def _set_fill(self, v):
        self._fill = v
        self.update()

    def open(self):
        self._h.to(TARGET_HOT_H if self.hot else TARGET_H, OPEN_MS)

    def close(self, then=None):
        self._h.to(0, OPEN_MS)
        if then is not None:
            if self._h.running():
                self._h.finished.connect(then)
            else:
                then()

    def set_hot(self, on: bool):
        if on == self.hot:
            return
        self.hot = on
        self._h.to(TARGET_HOT_H if on else TARGET_H, TARGET_MS)
        self._f.to(1.0 if on else 0.0, TARGET_MS)

    def paintEvent(self, e):
        if self.height() < 4:
            return
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(T.acc_a(0.05 + 0.13 * self._fill))
        pen = QPen(T.acc_a(0.45 + 0.45 * self._fill), 1.5)
        pen.setDashPattern([4, 3])
        p.setPen(pen)
        p.drawRoundedRect(r, 8, 8)
        if self.height() >= 18:
            p.setPen(T.accent)
            p.setFont(F.font(10.5, QFont.Weight.DemiBold if self.hot else QFont.Weight.Normal))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.text)
        p.end()


class SlotHost(QWidget):
    """One place between the panel's blocks: the widgets put there and, while one is dragged, its
    drop target."""

    def __init__(self, slot: str):
        super().__init__()
        self.slot = slot
        self.lay = QVBoxLayout(self); self.lay.setContentsMargins(10, 4, 10, 4); self.lay.setSpacing(6)
        self.target: Target | None = None
        self.hide()

    def cards(self) -> list:
        return [self.lay.itemAt(i).widget() for i in range(self.lay.count())
                if self.lay.itemAt(i).widget() is not None and self.lay.itemAt(i).widget() is not self.target]

    def refresh(self, want: bool):
        self.setVisible(self.target is not None or (want and any(not c.isHidden() for c in self.cards())))


class Ghost(QWidget):
    """The lifted card: its picture, a little larger, over a soft shadow; the mouse goes through."""
    M = 22

    def __init__(self, pm):
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.pm = pm
        self.k = 1.0
        dpr = pm.devicePixelRatio() or 1.0
        self.w0, self.h0 = pm.width() / dpr, pm.height() / dpr
        self.small = min(SMALL, SMALL_W / self.w0) if self.w0 > 0 else SMALL
        self.resize(round(self.w0) + 2 * self.M, round(self.h0) + 2 * self.M)

    def card_rect(self) -> QRectF:
        return QRectF(self.M, self.M, self.w0 * self.k, self.h0 * self.k)

    def top_left(self) -> QPointF:
        return QPointF(self.pos()) + QPointF(self.M, self.M)

    def place(self, card_top_left: QPointF, k: float):
        """The card's picture, `k` of its size, with its top-left corner at that point."""
        self.k = k
        self.move(round(card_top_left.x()) - self.M, round(card_top_left.y()) - self.M)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = self.card_rect()
        lift = max(0.0, min(1.0, (1 - self.k) / (1 - self.small))) if self.small < 1 else 1.0
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(10):                              # a soft shadow, a little below
            g = 2 + i * 1.8
            c = QColor(0, 0, 0, round((9 if F.T.dark else 5) * lift))
            p.setBrush(c)
            p.drawRoundedRect(r.adjusted(-g, -g + 6, g, g + 6), F.CARD_R + g, F.CARD_R + g)
        clip = QPainterPath(); clip.addRoundedRect(r, F.CARD_R, F.CARD_R)
        p.setClipPath(clip)
        p.setOpacity(0.75)
        p.drawPixmap(r, self.pm, QRectF(self.pm.rect()))
        p.setClipping(False)
        p.setOpacity(1.0)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(F.T.acc_a(0.55 * lift), 1.2))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), F.CARD_R, F.CARD_R)
        p.end()


def snapshot(card):
    """The card as it is on the screen (a web view is a window of its own: grab() misses it)."""
    if P.IS_WIN and QGuiApplication.platformName() == "windows":
        scr = card.screen() or QGuiApplication.primaryScreen()
        g = card.mapToGlobal(QPoint(0, 0))
        top = scr.geometry().topLeft()
        pm = scr.grabWindow(0, g.x() - top.x(), g.y() - top.y(), card.width(), card.height())
        if not pm.isNull():
            return pm
    return card.grab()


class GripFilter(QObject):
    """Pressed on the grip and moved: the drag begins."""

    def __init__(self, card):
        super().__init__(card)
        self.card = card
        self._press = None

    def eventFilter(self, obj, e):
        t = e.type()
        if t == QEvent.Type.MouseButtonPress and e.button() == Qt.MouseButton.LeftButton:
            self._press = e.globalPosition().toPoint()
            return True
        if t == QEvent.Type.MouseMove and self._press is not None and ACTIVE is None:
            if (e.globalPosition().toPoint() - self._press).manhattanLength() >= QApplication.startDragDistance():
                press, self._press = self._press, None
                Session(self.card.cards, self.card, press).move(e.globalPosition().toPoint())
            return True
        if t == QEvent.Type.MouseButtonRelease:
            self._press = None
            return ACTIVE is None
        return False


def make_grip(card):
    g = F.IconBtn("grip", "Перетащите в панель или обратно во второе окно")
    g.setCursor(Qt.CursorShape.OpenHandCursor)
    g.installEventFilter(GripFilter(card))
    return g


class Session(QObject):
    """One drag, from the grip's press to the drop (or Esc)."""

    def __init__(self, cards, card, press: QPoint):
        global ACTIVE
        super().__init__(card)
        ACTIVE = self
        self.cards, self.card = cards, card
        self.name = card.record["module"]
        self.from_panel = self.name in cards.places
        self.panel = cards.panel
        self.done = False
        self.hot: Target | None = None
        g = card.mapToGlobal(QPoint(0, 0))
        self.src = QRect(g, card.size())
        self.off = QPointF(press - g)
        self._gp = press
        self.ghost = Ghost(snapshot(card))
        self.ghost.place(QPointF(g), 1.0)
        self.ghost.show()
        self._t = 0.0
        self._lift = _anim(self, OPEN_MS, lambda v: self._at(self._gp, v))
        if F.motion():
            self._lift.start()
        else:
            self._t = 1.0
        self._h0 = card.height()
        self._collapse = F.Tween(card, lambda v: card.setMaximumHeight(max(0, round(v))), self._h0, OPEN_MS)
        self._collapse.to(0)
        self.targets: list[Target] = []
        self.side_target: Target | None = None
        self._side_at = None
        for host in self._hosts():
            t = Target("Отпустите мини-приложение здесь", host.slot)
            host.target = t
            host.lay.addWidget(t)
            host.refresh(True)
            self.targets.append(t)
            t.open()
        if self._side_open():
            self._side_target(len(self._side_cards()))
        QApplication.setOverrideCursor(Qt.CursorShape.ClosedHandCursor)
        QApplication.instance().installEventFilter(self)

    # --- where it may go
    def _hosts(self):
        hosts = getattr(self.panel, "slot_hosts", None) or {}
        on = self.panel.slots_on_screen() if self.panel is not None else set()
        return [h for s, h in hosts.items() if s in on]

    def _side_open(self) -> bool:
        p = self.panel
        if p is None:
            return True
        return (p._side == "open" and p.side.isVisible()) or p._side == "off"

    def _side_rect(self) -> QRect:
        p = self.panel
        if p is not None and p._side == "open":
            return p.side.geometry().adjusted(-6, -6, 6, 6)
        c = self.cards
        return QRect(c.mapToGlobal(QPoint(0, 0)), c.size()).adjusted(0, -8, 0, 8)

    def _side_cards(self):
        lay = self.cards.lay
        return [lay.itemAt(i).widget() for i in range(lay.count())
                if lay.itemAt(i).widget() is not None and not isinstance(lay.itemAt(i).widget(), Target)
                and lay.itemAt(i).widget() is not self.card and not lay.itemAt(i).widget().isHidden()]

    def _side_target(self, at: int):
        if at == self._side_at:
            return
        old, self._side_at = self.side_target, at
        if old is not None:
            if self.hot is old:
                self.hot = None
            self.targets.remove(old)
            old.close(lambda o=old: (self.cards.lay.removeWidget(o), o.deleteLater()))
        t = Target("Отпустите мини-приложение здесь" if not self.from_panel else "Вернуть во второе окно", "side")
        cards = self._side_cards()
        lay = self.cards.lay
        idx = lay.indexOf(cards[at]) if at < len(cards) else lay.count()
        lay.insertWidget(idx, t)
        self.cards.setVisible(True)
        self.side_target = t
        self.targets.append(t)
        t.open()

    def _hit(self, gp: QPoint) -> Target | None:
        p = self.panel
        if self._side_open() and self._side_rect().contains(gp):
            ys = [c.mapToGlobal(QPoint(0, c.height() // 2)).y() for c in self._side_cards()]
            self._side_target(sum(1 for y in ys if y < gp.y()))
            return self.side_target
        if p is not None and p.geometry().adjusted(-6, -6, 6, 6).contains(gp):
            best, dist = None, None
            for t in self.targets:
                if t.where == "side" or not t.isVisible():
                    continue
                r = QRect(t.mapToGlobal(QPoint(0, 0)), t.size())
                d = 0 if r.top() <= gp.y() <= r.bottom() else min(abs(gp.y() - r.top()), abs(gp.y() - r.bottom()))
                if dist is None or d < dist:
                    best, dist = t, d
            return best
        return None

    # --- the mouse
    def _at(self, gp, t=None):
        """From where it was taken (t = 0) to small, beside the mouse (t = 1)."""
        self._gp = gp
        if t is not None:
            self._t = t
        t, gp = self._t, QPointF(gp)
        self.ghost.place((gp - self.off) * (1 - t) + (gp + BESIDE) * t, 1 + (self.ghost.small - 1) * t)

    def move(self, gp: QPoint):
        if self.done:
            return
        self._at(gp)
        t = self._hit(gp)
        if t is not self.hot:
            if self.hot is not None:
                self.hot.set_hot(False)
            self.hot = t
            if t is not None:
                t.set_hot(True)

    def eventFilter(self, obj, e):
        t = e.type()
        if t == QEvent.Type.MouseMove:
            self.move(e.globalPosition().toPoint())
            return True
        if t == QEvent.Type.MouseButtonRelease:
            self.drop()
            return True
        if t in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.Wheel):
            return True
        if t in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride) and e.key() == Qt.Key.Key_Escape:
            if t == QEvent.Type.KeyPress:
                self.cancel()
            e.accept()
            return True
        return False

    # --- the end
    def drop(self):
        if self.done:
            return
        t = self.hot
        if t is None:
            self.cancel()
            return
        to = QRect(t.mapToGlobal(QPoint(0, 0)), t.size())
        self._fly(QPointF(to.topLeft()), lambda: self._commit(t), min(1.0, to.width() / max(1.0, self.ghost.w0)))

    _ended = False

    def cancel(self):
        if self.done:
            return
        self.hot = None
        self._collapse.to(self._h0)
        self._fly(QPointF(self.src.topLeft()), lambda: self._end())

    def _fly(self, to: QPointF, then, k1=1.0):
        self.done = True
        self._lift.stop()
        QApplication.instance().removeEventFilter(self)
        frm, k0 = self.ghost.top_left(), self.ghost.k
        if not F.motion():
            then()
            return
        a = _anim(self, FLY_MS, lambda v: self.ghost.place(frm + (to - frm) * v, k0 + (k1 - k0) * v), then)
        self._fly_anim = a
        a.start()

    def _commit(self, t: Target):
        c = self.cards
        if t.where == "side":
            rest = [x.record["module"] for x in self._side_cards()]
            before = rest[self._side_at] if self._side_at < len(rest) else None
            c.to_side(self.name, before, last=before is None, place=False)
        else:
            c.to_panel(self.name, t.where, place=False)
        self._end()

    def _end(self, place=True):
        global ACTIVE
        if self._ended:
            return
        self._ended = True
        self.done = True
        QApplication.instance().removeEventFilter(self)
        while QApplication.overrideCursor() is not None:
            QApplication.restoreOverrideCursor()
        self.ghost.hide()
        self.ghost.deleteLater()
        self._collapse.stop()
        self.card.setMaximumHeight(MAX_H)
        for t in self.targets:
            host = t.parentWidget()
            if isinstance(host, SlotHost):
                host.target = None
            t.hide()
            t.setParent(None)
            t.deleteLater()
        self.targets = []
        ACTIVE = None
        if place:
            self.cards.place()
        self.deleteLater()
