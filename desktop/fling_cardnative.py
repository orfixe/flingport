# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The cards "Sleep and screen" and "TV" (fling_cardgroups), drawn by the app itself: no web page, so they are there
at once and without WebView2. Each part stands for one module of the group and speaks through that module's own
bridge (fling_widgets.Api): the same calls, permissions and refusals as its page elsewhere, and its own words.

A press shows at once that it was taken; what it did is shown only when the TV has answered. An answer about
another TV is never shown (Api._once: "switched")."""
from __future__ import annotations

import json
import time

from PyQt6 import sip
from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QFont, QFontMetricsF, QPainter, QPen
from PyQt6.QtWidgets import QAbstractButton, QApplication, QGridLayout, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

import fling_minicards as MC
import fling_tiles as TL
import fling_widgets as W
import fling_widgettv as TV

F = U = None                    # fling_app and fling_widgetui (its bind)

COLS, GAP, CELL_H = 5, 6, 36    # one grid for every row of these cards
RADIUS = 10
SLEEP, DIM, BREAK = ("MMM-FlingPort" + n for n in ("Sleep", "Dim", "Break"))
AGENT, TOOLS = "MMM-FlingPortAgent", "MMM-FlingPortTools"
LONGEST = {SLEEP: 240, BREAK: 180}                   # minutes, as on the pages
PAST_MS = 15                                         # a countdown's clock looks this long after its second has turned


def text(px=12.0, alpha=0.75, weight=QFont.Weight.Normal, wrap=True, color=None):
    lab = F.plain(F.label("", px, color or F.T.fg_a(alpha), weight, wrap=wrap))
    if wrap:
        lab.setMinimumWidth(10)
    beside(lab)
    return lab


def beside(lab) -> None:
    """The panel isn't mirrored in Arabic, its lines stand right: all of them, also one that is a number or a name in
    Latin letters."""
    if F.LANG == "ar":
        lab.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter)


def say(lab, words: str) -> None:
    """Words already in the person's language; an empty line takes no room."""
    if lab.text() != words:
        F.set_verbatim(lab, words)
    if words and lab.parentWidget() is None:                  # not in its place yet: shown now, it would be a window
        return
    lab.setVisible(bool(words))


class Cell(TL.Face):
    """A key of the grid with a word on it. `chosen`: that is how it is now; `asked`: pressed, no answer yet."""
    PAD = 3

    def __init__(self, name: str, on, spoken: str = "", tone="tonal"):
        super().__init__(name, on)
        self.tone, self.asked = tone, False
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)          # a click leaves the keyboard with the TV
        self.setProperty("ringRadius", RADIUS)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.set(name, spoken)
        self.setMinimumWidth(1)

    def set(self, name: str, spoken: str = "") -> None:
        if (name, spoken or name) != (self.name, self.accessibleName()):
            self.name = name
            self.setAccessibleName(spoken or name)
            self._fit()
            self.update()

    def look(self, chosen=False, asked=False, said="") -> None:
        """`said`: in words what the colour shows."""
        if (chosen, asked) != (self.property("chosen") is True, self.asked):
            self.setProperty("chosen", chosen)
            self.asked = asked
            self.setAccessibleDescription(said if chosen else "")
            self.update()

    most = 13                                                # px; a row of keys has one size (Grid)

    def _font(self, w: float) -> QFont:
        return F.font(min(self.most, self.takes(w)), QFont.Weight.DemiBold)

    def takes(self, w: float) -> int:
        """The largest letters its word has room for on one line."""
        return next((px for px in (13, 12) if QFontMetricsF(F.font(px, QFont.Weight.DemiBold)).horizontalAdvance(self.name) <= w),
                    F.TEXT_MIN)

    def _fit(self) -> None:
        w = max(1, self.width() - 2 * self.PAD)
        f = self._font(w)
        h = max(CELL_H, round(len(TL.lines(self.name, f, w)) * QFontMetricsF(f).height()) + 12)
        if h != self.minimumHeight():
            self.setMinimumHeight(h)
            self.updateGeometry()

    def draw_ring(self, *a) -> None:
        """The app's own focus ring stands around it (FocusRing)."""

    def least(self) -> int:
        return round(TL.widest_word(self.name, F.font(F.TEXT_MIN, QFont.Weight.DemiBold))) + 2 * self.PAD

    def sizeHint(self):
        s = super().sizeHint()
        s.setWidth(self.least()); s.setHeight(max(CELL_H, self.minimumHeight()))
        return s

    def minimumSizeHint(self):
        s = self.sizeHint()
        s.setWidth(1)
        return s

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def paintEvent(self, e):
        T, mix = F.T, F.Theme.mix
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        chosen, r = self.property("chosen") is True, QRectF(self.rect())
        bg, ink = (T.primary, T.on_primary) if chosen or self.tone == "main" else (T.tonal, T.on_tonal)
        if self.tone == "danger":
            bg, ink = T.red_fill, type(T.fg)("white")
        if self.isDown():
            bg = mix(bg, ink, 0.24)
        elif self.underMouse() and self.isEnabled():
            bg = mix(bg, ink, 0.10)
        if not self.isEnabled() and not chosen and not self.asked:
            p.setOpacity(0.45)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(bg)
        p.drawRoundedRect(r, RADIUS, RADIUS)
        if self.asked:                                       # sent, and not answered yet
            p.setPen(QPen(T.accent, 2)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), RADIUS - 1, RADIUS - 1)
        w = self.width() - 2 * self.PAD
        f = self._font(w)
        p.setLayoutDirection(Qt.LayoutDirection.LayoutDirectionAuto)
        p.setPen(ink); p.setFont(f)
        p.drawText(QRectF(self.PAD, 0, w, self.height()), Qt.AlignmentFlag.AlignCenter, "\n".join(TL.lines(self.name, f, w)))
        self.draw_ring(p, r, RADIUS)
        p.end()


class Own(Cell):
    """A key alone on its line: as wide as its word, not as the card."""

    def sizeHint(self):
        s = super().sizeHint()
        s.setWidth(round(QFontMetricsF(F.font(self.most, QFont.Weight.DemiBold)).horizontalAdvance(self.name)) + 34)
        return s


class Grid(QWidget):
    """Rows of the five equal columns."""

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.g = QGridLayout(self); self.g.setContentsMargins(0, 0, 0, 0); self.g.setSpacing(GAP)
        for c in range(COLS):
            self.g.setColumnStretch(c, 1); self.g.setColumnMinimumWidth(c, 1)

    def put(self, row: int, *cells) -> "Grid":
        """cells: a widget, or (widget, columns)"""
        at = 0
        for c in cells:
            w, span = c if isinstance(c, tuple) else (c, 1)
            w.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)      # a row is one height
            self.g.addWidget(w, row, at, 1, span)
            at += span
        self.rows = [*self.rows, [c for c in cells if isinstance(c, Cell)]]
        return self
    rows = ()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        one = (self.width() - GAP * (COLS - 1)) / COLS - 2 * Cell.PAD
        for cells in self.rows:
            most = min((c.takes(one) for c in cells), default=13)
            for c in cells:
                if c.most != most:
                    c.most = most
                    c._fit(); c.update()


class Minutes(QWidget):
    """Lengths to press, and one of one's own: − − 45 min + + and the key that starts it. `go(minutes)`."""

    def __init__(self, part, presets, longest: int, minutes: int, word, go, start: str, own: str):
        super().__init__()
        self.part, self.word, self.minutes, self.longest = part, word, minutes, longest
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(GAP)
        self.keys = {m: Cell(word(m), lambda m=m: go(m)) for m in presets}
        self.own = Cell(own, self.turn)
        v.addWidget(Grid().put(0, *self.keys.values(), (self.own, COLS - len(presets))))
        self.steps = {d: Cell(("+" if d > 0 else "\u2212") + str(abs(d)), lambda d=d: self.nudge(d),
                              word(("+" if d > 0 else "\u2212") + str(abs(d)))) for d in (-5, -1, 1, 5)}
        self.value = text(13, 1.0, QFont.Weight.DemiBold)
        self.value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.start = Cell(start, lambda: go(self.minutes), tone="main")
        s = self.steps
        self.more = Grid().put(0, s[-5], s[-1], self.value, s[1], s[5]).put(1, (self.start, COLS))
        self.more.hide()
        v.addWidget(self.more)

    def turn(self) -> None:
        self.more.setVisible(self.more.isHidden())
        self.part.draw()

    def nudge(self, d: int) -> None:
        self.minutes = max(1, min(self.longest, self.minutes + d))
        self.part.length(self.minutes)
        self.part.draw()

    def close(self) -> bool:
        was = not self.more.isHidden()
        self.part.stood()
        self.more.hide()
        return was

    def draw(self, can: bool, asked=None) -> None:
        for m, c in self.keys.items():
            c.setEnabled(can)
            c.look(asked=asked == m)
        if not can:
            self.more.hide()
        self.own.setEnabled(can)
        self.own.look(chosen=not self.more.isHidden())
        say(self.value, self.word(self.minutes))
        for d, c in self.steps.items():
            c.setEnabled(can and 1 <= self.minutes + (1 if d > 0 else -1) <= self.longest)
        self.start.setEnabled(can)


class Running(QWidget):
    """What is coming, the time left, and the ways out of it."""

    def __init__(self, title: str, *keys):
        super().__init__()
        side = QWidget()
        v = QVBoxLayout(side); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        self.title, self.face = text(), text(22, 1.0, QFont.Weight.DemiBold, wrap=False)
        self.face.setFont(F.tabular(self.face.font()))
        say(self.title, title)
        v.addWidget(self.title)
        v.addWidget(self.face, 0, self.face.alignment() & Qt.AlignmentFlag.AlignHorizontal_Mask)      # of a size of its own
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(GAP)
        lay.addWidget(side, 1)
        for k in keys:
            lay.addWidget(k, 1)

    def left(self, seconds: float) -> int:
        """Shown in whole seconds. The answer: in how many ms the face turns to the next one. The clock sleeps until
        then: twice a second it would find the same face every other time, with the panel open and nobody near."""
        s = max(0, int(seconds + 0.999))
        words = f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"
        say(self.face, words)
        # A label asks for a new layout with every text, and each layout above it asks the next: five turns of the
        # event loop for one second, up to the window. With a size of its own the face is only painted again. Its
        # room is that of the widest digit in every place: not every font has digits of one width, and a size taken
        # from the digits shown now was another one each second (1.1.1: seen on a machine without such a font).
        fm = QFontMetricsF(self.face.font())
        wide = max(fm.horizontalAdvance(d) for d in "0123456789")
        room = self.face.sizeHint()                     # the height; the width is counted, or it would differ by a pixel
        room.setWidth(int(-(-sum(wide if c.isdigit() else fm.horizontalAdvance(c) for c in words) // 1)) + 2 * self.face.margin() + 2)
        if (self.face.minimumSize(), self.face.maximumSize()) != (room, room):       # its own, not the one a layout gave it
            self.face.setFixedSize(room)
        return int((seconds + 0.999) % 1 * 1000) + PAST_MS


class Part(QWidget):
    """One module's place in a card. It answers to the same names as fling_widgetui.Card, so the panel, the drag
    and the menus needn't know which of the two they have."""
    native, inside, view, problem, typing, walking, stop_kind, there = True, True, None, None, False, None, "", False
    uncovered = False

    def __init__(self, cards, record: dict):
        super().__init__()
        self.cards, self.record, self.blocked = cards, record, []
        self.name = record["module"]
        self.words = MC.own_words(self.name, F.LANG)
        self.fit, self.note, self.asked = True, "", None
        self.clock = QTimer(self, interval=1000)             # of a countdown: its wait is the one Running.left answers
        self.clock.timeout.connect(self.tick)
        self.api = self._api()
        self.lay = QVBoxLayout(self); self.lay.setContentsMargins(0, 0, 0, 0); self.lay.setSpacing(GAP)
        self.build()
        self.says = text(11.5)                               # how it went, or why it can't
        self.says.hide()
        self.lay.addWidget(self.says)

    def _api(self):
        lib = self.cards.library
        return W.Api(self.record, W.Store(lib.store_file(self.name)), U.AppLink(self.cards.state, self), own=True)

    def t(self, key: str, **kw) -> str:
        s = self.words.get(key, "")
        for k, v in kw.items():
            s = s.replace("{" + k + "}", str(v))
        return s

    def call(self, method: str, args: dict, done=lambda value, code: None) -> None:
        self.api.call(method, json.dumps(args), done)

    # --- of a part's own
    def build(self) -> None: ...
    def render(self) -> None: ...
    def tick(self) -> None: ...
    def wants(self) -> bool:
        return True

    def close_open(self) -> bool:
        """Esc: what is open in it closes. True if something was."""
        return False

    def shut(self) -> bool:
        was = self.pick.close()
        if was:
            self.draw()
        return was

    def draw(self) -> None:
        """The keyboard's place is kept: when its key goes away, or waits for the TV, it stands on that key again
        or on the first one there is."""
        ring = self.stood()
        self.render()
        say(self.says, self.note)
        was, can = self._was, lambda w: w.isVisibleTo(self) and w.isEnabled()
        if was is None or self.cards.panel is None or ring is None or ring.on is was and can(was):
            return
        to = was if can(was) else next((w for w in self.findChildren(TL.Face) if can(w)), None)
        if to is not None:
            self._was = None
            F.soon(self, 0, lambda: ring.on is None and to.isVisible() and F.ACCESS.put(self.cards.panel, to))
    _was = None                                              # where the keyboard stood

    def stood(self):
        """Before keys are hidden: Qt moves the keyboard away at once."""
        ring = getattr(QApplication.instance(), "_focus_ring", None)
        if ring is not None and ring.on is not None:
            self._was = ring.on if self.isAncestorOf(ring.on) else None
        return ring

    def send(self, what, method: str, args: dict, done=None) -> None:
        """One press at a time; its answer is for the TV it was meant for."""
        if self.asked is not None:
            return
        self.asked, self.note = what, ""
        mine = object()
        self._mine = mine

        def after(value, code):
            if self._mine is not mine:
                return
            self.asked = None
            self.note = self.refusal(what, code) if code else ""
            if code is None and done:
                done(value)
            self.draw()
        self.draw()
        self.call(method, args, after)
    _mine = None

    def refusal(self, what, code: str) -> str:
        return self.t("SWITCHED" if code == "switched" and "SWITCHED" in self.words else "FAILED")

    # --- as a Card
    def refit(self) -> bool:
        c = self.cards
        fit = TV.fits(c.state, self.record, [n for n in c.cards if n != self.name]) and self.wants() and not c.covers(self.name)
        if fit == self.fit:
            return False
        self.fit = fit
        self.setVisible(fit)
        return True

    def folded(self) -> bool:
        return self.cards.folded(self.name)

    def after_fold(self) -> None:
        self.start() if not self.folded() else self.stop()

    def start(self) -> None:
        if self.fit and self.cards.open and not self.folded():
            self.push()

    def stop(self) -> None:
        self.clock.stop()

    def restart(self) -> None:
        self.note = ""
        self.start()

    def cover(self) -> None:
        self.stop()

    def tell(self, event, data) -> None: ...
    def ping(self) -> None: ...
    def push_climate(self) -> None: ...
    def set_typing(self, on: bool) -> None: ...
    def set_height(self, h) -> None: ...

    def push(self) -> None:
        tv = self.api.tv_id()                                # hidden, too: the new TV may have none of this
        if self.api.told is not None and tv != self.api.told:
            self.note = ""                                   # what was said of the other TV
            self.close_open()
            self.api.switched()                              # a press on its way: "another TV is chosen"
        self.api.told = tv
        if not self.cards.open or self.folded() or not self.fit:
            return self.stop()
        self.draw()


# ---------------------------------------------------------------- Sleep and screen

class Switch(QAbstractButton):
    """Stands where the TV said it is: a press only asks. The look of the switches in Settings."""

    def __init__(self, name: str, on):
        super().__init__()
        self.setCheckable(True)
        self.setFixedSize(36, 21)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(name)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setProperty("ringRadius", RADIUS)
        self.clicked.connect(lambda _=False: on())

    def nextCheckState(self):
        """Not by the press."""

    def paintEvent(self, e):
        T, on = F.T, self.isChecked()
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.45)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(T.accent if on else T.fg_a(0.24 if self.underMouse() else 0.2))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 4
        p.setBrush(T.on_accent if on else type(T.fg)("white"))
        p.drawEllipse(QRectF(r.right() - 2 - d if on else r.left() + 2, r.top() + 2, d, d))
        p.end()


def at_time(m: int) -> str:
    return f"{m // 60}:{m % 60:02}"


class Hours(QWidget):
    """Dimming by the hour, which the agent on the TV keeps and does itself: how it is with a switch, and, opened by
    a press on the words, the two times and the level. For the card and for the menu. `t`: the Dimming module's
    words; `send(change)`; `again()`: draw me."""
    STEPS = (-60, -15, 15, 60)

    def __init__(self, t, send, again):
        super().__init__()
        self.t, self.send, self.again = t, send, again
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(GAP)
        self.h, self.draft = None, {}
        self.line = Cell(t("HOURS"), self.turn)
        self.switch = Switch(t("HOURS"), lambda: self.h and self.send({"on": not self.h["on"]}))
        top = Grid().put(0, (self.line, COLS - 1))
        top.g.addWidget(self.switch, 0, COLS - 1, Qt.AlignmentFlag.AlignCenter)
        v.addWidget(top)
        self.skew = text(11.5); v.addWidget(self.skew)
        self.more = QWidget()
        m = QVBoxLayout(self.more); m.setContentsMargins(0, 0, 0, 0); m.setSpacing(GAP)
        self.times, self.steps = {}, {}
        for end, word in (("from", t("HOURS_FROM")), ("to", t("HOURS_TO"))):
            lab = text(); say(lab, word); m.addWidget(lab)
            face = self.times[end] = text(13, 1.0, QFont.Weight.DemiBold)
            face.setAlignment(Qt.AlignmentFlag.AlignCenter)
            keys = []
            for d in self.STEPS:
                name = ("+" if d > 0 else "\u2212") + at_time(abs(d))
                k = self.steps[end, d] = Cell(name, lambda end=end, d=d: self.nudge(end, d), word + " " + name)
                keys.append(k)
            m.addWidget(Grid().put(0, keys[0], keys[1], face, keys[2], keys[3]))
        lab = text(); say(lab, t("HOURS_LEVEL")); m.addWidget(lab)
        self.levels = {n: Cell(f"{n}%", lambda n=n: self.take("level", n), t("HOURS_LEVEL") + ": " + f"{n}%") for n in W.DIMS[1:]}
        row = QHBoxLayout(); row.setSpacing(GAP)
        for k in self.levels.values():
            row.addWidget(k, 1)
        m.addLayout(row)
        self.save = Cell(t("SAVE"), lambda: self.send(dict(self.draft)), tone="main")
        m.addWidget(self.save)
        self.more.hide()
        v.addWidget(self.more)

    def turn(self) -> None:
        if not self.close() and self.h:
            self.draft = {k: self.h[k] for k in ("from", "to", "level")}
            self.more.show()
        self.again()

    def close(self) -> bool:
        was = not self.more.isHidden()
        self.more.hide()
        return was

    def nudge(self, end: str, d: int) -> None:
        """An hour, or to the next quarter."""
        m = self.draft[end]
        self.take(end, (m + d if abs(d) == 60 else (m // 15 + 1) * 15 if d > 0 else (m - 1) // 15 * 15) % 1440)

    def take(self, key: str, value: int) -> None:
        self.draft[key] = value
        self.again()

    def draw(self, h: dict | None, asked=None) -> None:
        """`h`: fling_widgets.hours_data, None: the TV has no such thing. `asked`: the change on its way."""
        self.h = h
        self.setVisible(h is not None)
        if h is None:
            self.close()
            return
        opened, free = not self.more.isHidden(), asked is None
        # each piece runs its own way, and the whole as the language does
        words = f"{self.t('HOURS')}: \u2068{at_time(h['from'])}\u2013{at_time(h['to'])}\u2069, {h['level']}%"
        self.line.set(words)
        self.line.look(chosen=opened)
        self.line.setAccessibleDescription(self.t("HOURS_OPEN"))
        self.switch.setChecked(h["on"])
        self.switch.setAccessibleDescription(words)
        self.switch.setEnabled(free)
        n = h["skew"]
        say(self.skew, self.t("SKEW", value=abs(n)) if n and (h["on"] or opened) else "")
        if opened:
            for end, face in self.times.items():
                say(face, at_time(self.draft[end]))
            for n, k in self.levels.items():
                k.look(chosen=self.draft["level"] == n, said=k.accessibleName())
            for k in (*self.steps.values(), *self.levels.values(), self.save):
                k.setEnabled(free)
            self.save.look(asked=bool(asked and "from" in asked))


HOURS_WHY = {"overlay": "OVERLAY", "noway": "NO_WAY", "switched": "SWITCHED", "bad_hours": "BAD_HOURS"}


class Sleep(Part):
    PRESETS = (15, 30, 60, 90)

    def build(self):
        self.label = text(); self.lay.addWidget(self.label)
        kept = self.api.store.get("minutes")
        kept = kept if type(kept) is int and 1 <= kept <= LONGEST[SLEEP] else 45
        self.pick = Minutes(self, self.PRESETS, LONGEST[SLEEP], kept, lambda m: self.t("MINUTES", value=m), self.set,
                            self.t("GO"), self.t("CUSTOM"))
        self.lay.addWidget(self.pick)
        self.stop_ = Cell(self.t("CANCEL"), lambda: self.set(0))
        self.run = Running(self.t("RUNNING"), self.stop_)
        self.lay.addWidget(self.run)

    def length(self, m):
        try:
            self.api.store.set("minutes", m)
        except W.ApiError:
            pass

    def close_open(self):
        return self.shut()

    def showEvent(self, e):
        super().showEvent(e)
        self._line()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._line()

    def _line(self):
        """The panel's own line about the timer steps aside while this one is seen (fling_widgetui.sleep_told)."""
        for name in ("r_sleep", "r_sleep_alone"):
            row = getattr(self.cards.panel, name, None)
            if row is not None:
                F.soon(row, 0, row.sync)

    def set(self, minutes: int):
        def done(got):
            if minutes and got["until"] is None:             # the app itself said why not
                self.note = self.t("FAILED_SET")
            else:
                self.pick.close()
        self.send(minutes, "sleep.set", {"minutes": minutes}, done)

    def refusal(self, what, code):
        return self.t("FAILED_SET" if what else "FAILED_CANCEL")

    def tick(self):
        until = W.sleep_data(self.api.app.sleep())["until"]
        if until is None:
            self.draw()
        else:
            self.clock.start(self.run.left(until / 1000 - time.time()))

    def render(self):
        s = self.cards.state
        now = W.sleep_data(self.api.app.sleep())
        going, online = now["until"] is not None, U.tv_online(s)
        self.run.setVisible(going); self.pick.setVisible(not going)
        say(self.label, "" if going else self.t("LABEL"))
        self.stop_.setEnabled(self.asked is None)
        if going:
            self.clock.setInterval(self.run.left(now["until"] / 1000 - time.time()))
        else:
            self.pick.draw(online and self.asked is None, self.asked)
            if now["fired"]:
                self.note = self.t("SENT" if online else "FIRED")
            elif not online and not self.cards.away_told(self):
                self.note = self.t("AWAY" if s.device else "NO_TV")
            elif self.note in {self.t(k) for k in ("SENT", "FIRED", "AWAY", "NO_TV")}:
                self.note = ""
        if going != self.clock.isActive():
            (self.clock.start if going else self.clock.stop)()


class Dim(Part):
    """Only where the agent on the TV can dim. `cards.can_dim` is asked with every change of the state."""

    def build(self):
        self.label = text(); self.lay.addWidget(self.label)
        say(self.label, self.t("DIM"))
        self.keys = {n: Cell(f"{n}%" if n else self.t("OFF"), lambda n=n: self.send(n, "agent.dim", {"level": n}),
                             (self.t("DIM") + ": " + (f"{n}%" if n else self.t("OFF")))) for n in W.DIMS}
        self.lay.addWidget(Grid().put(0, *self.keys.values()))
        self.hours = Hours(self.t, self.set_hours, self.draw)
        self.lay.addWidget(self.hours)
        self.way = Own(self.t("CONNECT"), lambda: self.send("connect", "agent.run", {"action": "connect"}))
        self.way.hide()
        self.lay.addWidget(self.way, 0, Qt.AlignmentFlag.AlignLeft)
        self.lost = False

    def start(self):
        super().start()
        if self.fit and self.cards.open and not self.folded() and self.data().get("hours"):
            self.call("agent.hours", {})                     # they may have been changed from another place

    def set_hours(self, change: dict):
        def done(_):
            if "from" in change:
                self.stood()
                self.hours.close()
        self.send(change, "agent.hours", change, done)

    def close_open(self):
        self.stood()
        was = self.hours.close()
        if was:
            self.draw()
        return was

    def data(self) -> dict:
        return W.agent_data(self.api.app.agent())

    def wants(self):
        return self.data()["dims"]

    def refusal(self, what, code):
        self.lost = code == "noway"
        return self.t(HOURS_WHY.get(code, "FAILED"))

    def render(self):
        a = self.data()
        for n, c in self.keys.items():
            c.setEnabled(self.asked is None and not a["busy"])
            c.look(chosen=a["dim"] == n, said=self.t("ON_NOW", value=n) if n else self.t("OFF_NOW"), asked=self.asked == n and type(self.asked) is int)
        busy = self.asked if self.asked is not None else {} if a["busy"] else None
        self.hours.draw(a.get("hours"), busy if busy is None or isinstance(busy, dict) else {})
        self.way.setVisible(self.lost and self.note == self.t("NO_WAY"))
        self.way.setEnabled(self.asked is None)


class MenuHours(QWidget):
    """The same row in the menu "Dimming" (fling_remote.PagedMenu). Hidden until the TV says that it can. A press on
    the words turns the page: `opened`, the times and the level alone, so that the menu stays short. `line`: its
    QWidgetAction; `told()`: the TV has said something new."""

    def __init__(self, state, menu, line, opened=False, told=lambda: None):
        super().__init__(menu)
        words = MC.own_words(DIM, F.LANG)

        def t(key, **kw):
            s = words[key]
            for k, v in kw.items():
                s = s.replace("{" + k + "}", str(v))
            return s
        self.s, self.menu, self.line, self.told, self.t = state, menu, line, told, t
        self.asked, self.note, self.ip, self.opened = None, "", state.ip, False
        v = QVBoxLayout(self); v.setContentsMargins(6, 4, 6, 6); v.setSpacing(GAP)
        self.hours = Hours(t, self.send, self.draw)
        self.says = text(11.5)
        v.addWidget(self.hours); v.addWidget(self.says)
        if opened and self.data():
            self.hours.h = self.data()
            self.hours.turn()
        self.opened = opened
        self.hours.line.clicked.disconnect()
        self.hours.line.clicked.connect(self.turn)
        self.setFocusProxy(self.hours.line)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        state.changed.connect(self.draw)
        line.setDefaultWidget(self)
        menu.addAction(line)
        menu.aboutToShow.connect(self.draw)                  # its width is known by then
        self.draw()
        if self.data() and not opened:
            self.ask({}, lambda e: None)                     # they may have been changed from another place

    _was = None

    def turn(self):
        """The other of the two pages; not from inside the press: the page takes this widget with it."""
        on, menu = QApplication.focusWidget(), self.menu
        keys = on is not None and self.isAncestorOf(on)

        def go():
            menu.show_page("dim" if self.opened else "dim_hours")
            new = next((w for w in menu.findChildren(MenuHours) if w.line in menu.actions()), None)
            if keys and new is not None and new.line.isVisible():
                menu.setActiveAction(new.line)
                new.hours.line.setFocus(Qt.FocusReason.OtherFocusReason)
        F.soon(self, 0, go)

    def data(self):
        return W.hours_data((U.WA.info(self.s) or {}).get("hours"))

    def ask(self, change, done):
        try:
            U.WA.hours(self.s, change, lambda e: sip.isdeleted(self) or done(e))
        except W.ApiError as e:
            done(e)

    def send(self, change: dict):
        if self.asked is not None:
            return
        self.asked, self.note, ip = change, "", self.s.ip

        def done(e):
            if ip != self.ip:                                # another TV meanwhile: not a word about the old one
                return
            self.asked = None
            if e:
                self.note = self.t(HOURS_WHY.get(getattr(e, "code", ""), "FAILED"))
            elif "from" in change:
                self.turn()
            self.draw()
        self.draw()
        self.ask(change, done)

    def draw(self):
        if self.s.ip != self.ip:
            self.ip, self.asked, self.note = self.s.ip, None, ""
            if self.opened:
                self.turn()
        had = QApplication.focusWidget()
        had = had if had is not None and self.isAncestorOf(had) else None
        h = self.data()
        if self.opened and h is None:
            self.turn()
        self.hours.draw(h, self.asked)
        say(self.says, self.note)
        if had is not None and not (had.isVisibleTo(self) and had.isEnabled()):
            self._was = had                                  # it waits for the TV: the keyboard comes back to it
            self.hours.line.setFocus(Qt.FocusReason.OtherFocusReason)
        elif had is self.hours.line and self._was is not None and self._was.isEnabled():
            self._was.setFocus(Qt.FocusReason.OtherFocusReason)
            self._was = None
        self.told()
        seen = h is not None or bool(self.note)
        lay = self.layout()
        lay.activate()
        w = max(self.menu.minimumWidth(), 270) - 12           # the menu's own edges
        self.setFixedSize(w, max(1, lay.totalHeightForWidth(w) if lay.hasHeightForWidth() else lay.totalSizeHint().height()))
        self.line.setVisible(seen)
        self.setVisible(seen)
        self.line.setData(self.height())                     # the menu measures its lines again

    def focusNextPrevChild(self, on: bool) -> bool:
        """Tab and the arrows go through the row, then to the menu's other lines."""
        h, at = self.hours, QApplication.focusWidget()
        keys = [k for k in (h.line, h.switch, *h.steps.values(), *h.levels.values(), h.save) if k.isVisible() and k.isEnabled()]
        i = keys.index(at) + (1 if on else -1) if at in keys else -1
        if not 0 <= i < len(keys):
            return super().focusNextPrevChild(on)
        keys[i].setFocus(Qt.FocusReason.TabFocusReason if on else Qt.FocusReason.BacktabFocusReason)
        return True

    def keyPressEvent(self, e):
        """Of the key that has the keyboard: Enter presses it, Esc closes what is open before the menu itself."""
        on = QApplication.focusWidget()
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and on is not None and self.isAncestorOf(on):
            if not e.isAutoRepeat():
                on.click()
        elif e.key() == Qt.Key.Key_Escape and self.opened:
            self.turn()
        else:
            super().keyPressEvent(e)


class Break(Part):
    """A break of the person's own: nothing is sent to the TV. Kept as the page keeps it (its store, "break"), so
    fling_miniforms.BreakNotice says that it is over while the panel is closed."""
    PRESETS = (5, 10, 15)                                    # the page's (break-model.js)

    def build(self):
        self.label = text(); self.lay.addWidget(self.label)
        say(self.label, U.title_of(BREAK))
        own = self.record["config"].get("minutes")
        own = max(1, min(LONGEST[BREAK], round(own))) if type(own) in (int, float) and own == own and abs(own) < 1e6 else 10
        self.pick = Minutes(self, self.PRESETS, LONGEST[BREAK], own, lambda m: self.t("MINUTES", value=m), self.go,
                            self.t("START"), self.t("CUSTOM"))
        self.lay.addWidget(self.pick)
        self.hold = Cell(self.t("PAUSE"), self.pause)
        self.end = Cell(self.t("FINISH"), lambda: self.keep("idle"))
        self.run = Running(U.title_of(BREAK), self.hold, self.end)
        self.lay.addWidget(self.run)

    def length(self, m): ...

    def close_open(self):
        return self.shut()

    def saved(self) -> dict:
        b = self.api.store.get("break")
        b = b if isinstance(b, dict) else {}
        num = lambda k: b[k] if type(b.get(k)) in (int, float) and abs(b[k]) < 1e15 else 0
        return {"phase": b.get("phase"), "durationMs": num("durationMs"), "endsAt": num("endsAt"), "remainingMs": num("remainingMs")}

    def keep(self, phase: str, left_ms: float = 0, whole_ms: float | None = None) -> None:
        whole = self.saved()["durationMs"] if whole_ms is None else whole_ms
        going = phase == "running"
        try:
            self.api.store.set("break", {"phase": phase, "durationMs": whole, "endsAt": round(time.time() * 1000 + left_ms) if going else None,
                                         "remainingMs": None if going else whole if phase == "idle" else round(left_ms)})
            self.note = self.t("DONE") if phase == "done" else ""
        except W.ApiError:
            self.note = MC.own_words(DIM, F.LANG)["FAILED"]
        self.cards.break_notice.arm()
        self.draw()

    def go(self, minutes: int):
        self.pick.close()
        self.keep("running", minutes * 60000, minutes * 60000)

    def pause(self):
        b = self.saved()
        if b["phase"] == "paused":
            self.keep("running", b["remainingMs"])
        else:
            self.keep("paused", max(0, b["endsAt"] - time.time() * 1000))

    def tick(self):
        b = self.saved()
        left = b["endsAt"] - time.time() * 1000
        if b["phase"] == "running" and left <= 0:
            self.keep("done")
        elif b["phase"] == "running":
            self.clock.start(self.run.left(left / 1000))

    def render(self):
        b = self.saved()
        left = b["endsAt"] - time.time() * 1000 if b["phase"] == "running" else b["remainingMs"]
        if b["phase"] == "running" and left <= 0:            # it ended while nobody looked
            self.keep("done")
            return
        going = b["phase"] in ("running", "paused")
        self.run.setVisible(going); self.pick.setVisible(not going); self.label.setVisible(not going)
        self.hold.set(self.t("CONTINUE" if b["phase"] == "paused" else "PAUSE"))
        if going:
            self.clock.setInterval(self.run.left(left / 1000))
        else:
            self.pick.draw(True)
            self.note = self.note or (self.t("DONE") if b["phase"] == "done" else "")
        run = b["phase"] == "running"
        if run != self.clock.isActive():
            (self.clock.start if run else self.clock.stop)()


# ---------------------------------------------------------------- TV

class Fact(QWidget):
    """A number of the TV: its name and what it is, and a line of how much is taken."""

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(3)
        self.name, self.value = text(11), text(12.5, 1.0, QFont.Weight.DemiBold)
        v.addWidget(self.name); v.addWidget(self.value)
        self.used, self.bad = None, False
        self.line = QWidget(); self.line.setFixedHeight(4); self.line.paintEvent = self._line
        v.addWidget(self.line)

    def show_(self, name: str, value: str, used, bad: bool) -> None:
        say(self.name, name); say(self.value, value)
        self.used, self.bad = used, bad
        self.value.setStyleSheet(f"color:{F.Theme.css(F.T.orange if bad else F.T.fg)};background:transparent")
        self.line.setVisible(used is not None)
        self.line.update()

    def _line(self, e):
        p, T = QPainter(self.line), F.T
        p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(Qt.PenStyle.NoPen)
        r = QRectF(self.line.rect())
        p.setBrush(T.fg_a(0.14)); p.drawRoundedRect(r, 2, 2)
        r.setWidth(max(4.0, r.width() * (self.used or 0)))
        p.setBrush(T.orange_dot if self.bad else T.primary); p.drawRoundedRect(r, 2, 2)
        p.end()


class Agent(Part):
    """How the helper on the TV is, and the TV's memory, storage, temperature and network."""
    ACTION = {"noadb": "connect", "asking": "connect", "missing": "install", "old": "install", "silent": "start"}
    HERE = ("ok", "old", "silent")

    def build(self):
        head = QHBoxLayout(); head.setContentsMargins(0, 0, 0, 0); head.setSpacing(6)
        self.dot = QWidget(); self.dot.setFixedSize(8, 8); self.dot.paintEvent = self._dot
        self.state = text(12.5, 0.9)
        self.again = F.IconBtn(F.line_icon("refresh", 14, F.T.fg_a(0.6)), "", lambda: self.send("refresh", "agent.run", {"action": "refresh"}), focus=True)
        self.again.setToolTip(self.t("CHECK")); self.again.setAccessibleName(self.t("CHECK"))
        head.addWidget(self.state, 1)
        head.insertWidget(1 if F.LANG == "ar" else 0, self.dot, 0, Qt.AlignmentFlag.AlignVCenter)      # beside its words
        head.insertWidget(0 if F.LANG == "ar" else 2, self.again)
        self.lay.addLayout(head)
        self.box = QWidget()
        g = QGridLayout(self.box); g.setContentsMargins(0, 0, 0, 2); g.setHorizontalSpacing(14); g.setVerticalSpacing(8)
        g.setColumnStretch(0, 1); g.setColumnStretch(1, 1)
        self.facts = [Fact() for _ in range(4)]
        for i, f in enumerate(self.facts):
            g.addWidget(f, i // 2, i % 2, Qt.AlignmentFlag.AlignTop)
        self.lay.addWidget(self.box)
        self.why = text(11.5); self.lay.addWidget(self.why)
        self.about = text(11.5); self.lay.addWidget(self.about)
        self.key = Own("", self._press, tone="main"); self.lay.addWidget(self.key, 0, Qt.AlignmentFlag.AlignLeft)
        self.mood = "idle"

    def _dot(self, e):
        p, T = QPainter(self.dot), F.T
        p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(Qt.PenStyle.NoPen)
        p.setBrush({"good": T.green_dot, "warn": T.orange_dot, "bad": T.red_dot}.get(self.mood, T.fg_a(0.4)))
        p.drawEllipse(self.dot.rect()); p.end()

    def data(self) -> dict:
        return W.agent_data(self.api.app.agent())

    def action(self, a: dict) -> str:
        return self.ACTION.get(a["state"], "") if a["online"] or a["state"] == "checking" else "connect"

    def _press(self):
        what = self.action(self.data())
        if what:
            self.send(what, "agent.run", {"action": what})

    def can_clean(self) -> bool:
        a = self.data()
        return a["online"] and a["state"] in self.HERE and not a["busy"]

    def _numbers(self, a: dict) -> list[tuple]:
        import fling_tvinfo as INFO
        f, bad = a["facts"], {p["code"] for p in a["problems"]}
        out = []
        for free, whole, name, code in (("ramFree", "ramTotal", "MEMORY", "ram_low"), ("diskFree", "diskTotal", "STORAGE", "disk_low")):
            if 0 <= f.get(free, -1) <= f.get(whole, 0) > 0:
                out.append((self.t(name), INFO.size_text(f[free]), 1 - f[free] / f[whole], code in bad))
        if 0 < f.get("temp", 0) < 150:
            c = f["temp"]
            out.append((self.t("TEMP"), f"{round(c * 9 / 5 + 32)}\u00a0°F" if self.record["config"].get("units") == "F" else f"{c}\u00a0°C",
                        None, "hot" in bad))
        if f.get("wired"):
            out.append((self.t("CABLE"), "✓", None, False))
        elif -127 < f.get("rssi", 0) < 0:
            r = f["rssi"]
            n = 4 if r >= -55 else 3 if r >= -67 else 2 if r >= -75 else 1
            out.append((self.t("WIFI"), f"{n}\u200a/\u200a4", None, "wifi_weak" in bad))
        return out

    def render(self):
        a = self.data()
        st, on = a["state"], a["online"]
        self.mood = "idle" if not on else "good" if st == "ok" and not a["problems"] else "warn" if st in ("ok", "old") else \
            "bad" if st in ("silent", "missing") else "idle"
        self.dot.update()
        word = "" if st in ("old", "noadb") else self.t(st.upper())
        say(self.state, U.title_of(AGENT) + (" · " + word if word else ""))
        self.again.setVisible(on and st in (*self.HERE, "missing"))
        self.again.setEnabled(self.asked is None and not a["busy"])
        nums = self._numbers(a)
        for f, n in zip(self.facts, nums):
            f.show_(*n)
        for i, f in enumerate(self.facts):
            f.setVisible(i < len(nums))
        self.box.setVisible(bool(nums))
        offered = st == "missing" and on
        say(self.why, self.t("WHY_ADB_AGAIN" if a["again"] else "WHY_ADB") if st == "noadb" else self.t("WHY") if offered else "")
        say(self.about, self.t("REST") if offered else "")
        what = self.action(a)
        self.key.setVisible(bool(what))
        if what:
            self.key.set(self.t("UPDATE" if st == "old" and what == "install" else what.upper()))
            self.key.setEnabled(self.asked is None and not a["busy"])
        doing = self.t("INSTALLING") + " " + self.t("CONFIRM") + "."
        if a["busy"] == "install":
            self.note = doing
        elif self.note == doing:
            self.note = ""


class Icon(TL.Tile):
    """An action over its name, in the look of these cards. The grid stays whatever the language: a word too long for
    its key is set narrower, then smaller (`tight`, one for all the keys)."""
    PAD = 3
    TIGHT = ((11, 100), (11, 92), (11, 84), (11, 76), (10, 76), (9, 76), (9, 68))       # px, width in %
    tight = 0

    def words(self) -> QFont:
        f = F.font(11, QFont.Weight.DemiBold)
        px, wide = self.TIGHT[self.tight]
        f.setPixelSize(px); f.setStretch(wide)
        return f

    def needs(self, w: float) -> int:
        """How tight its longest word must be set for a key `w` wide."""
        was = self.tight
        for self.tight in range(len(self.TIGHT)):
            if TL.widest_word(self.name, self.words()) <= w - 2 * self.PAD:
                break
        n, self.tight = self.tight, was
        return n

    def draw_name(self, p, r: QRectF, color, weight=QFont.Weight.Normal, align=Qt.AlignmentFlag.AlignHCenter):
        f = self.words()
        rows = "\n".join(TL.lines(self.name, f, r.width()))
        f.setWeight(weight)
        p.setLayoutDirection(Qt.LayoutDirection.LayoutDirectionAuto)
        p.setFont(f); p.setPen(color)
        p.drawText(r, int(align | Qt.AlignmentFlag.AlignVCenter), rows)

    def __init__(self, icon, name, on, tone="tonal"):
        super().__init__(icon, name, on, tone)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setProperty("ringRadius", RADIUS)

    draw_ring = Cell.draw_ring

    def sizeHint(self):
        s = super().sizeHint()
        s.setWidth(1)
        return s

    def minimumSizeHint(self):
        return self.sizeHint()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()

    def fit(self) -> None:
        self.updateGeometry()
        h = max(58, round(10 + 20 + 5 + self.name_height(max(20, self.width())) + 9))
        if h != self.minimumHeight():
            self.setMinimumHeight(h)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.icon_name == "":                             # a bin: only here
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if not self.isEnabled():
                p.setOpacity(0.45)
            y = (self.height() - 25 - self.name_height(self.width())) / 2
            MC.icon(p, "bin", QRectF((self.width() - 20) / 2, y, 20, 20), F.T.on_primary if self.isDown() else F.T.on_tonal)
            p.end()


class Tools(Part):
    """What can be done with the TV itself. A restart is asked about first, by the TV's name."""
    ICONS = {"screenshot": "camera", "settings": "gear", "clean": "", "optimize": "bolt", "reboot": "refresh"}

    def build(self):
        self.keys, self.shown_ = {}, None
        for a, icon in self.ICONS.items():
            name = self.t(a.upper()) if a != "clean" else MC.own_words(AGENT, F.LANG).get("CLEAN", "")
            self.keys[a] = Icon(icon, name, lambda a=a: self.press(a), "danger" if a == "reboot" else "tonal")
        self.box = QWidget()
        self.box.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)       # spare height is not the keys'
        v = QVBoxLayout(self.box); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(GAP)
        self.rows = [QHBoxLayout(), QHBoxLayout()]                    # rows, not a grid: keys of one row are equally wide
        for r in self.rows:
            r.setSpacing(GAP); v.addLayout(r)
        for k in self.keys.values():
            k.setParent(self.box); k.hide()
        self.pad = QWidget(self.box); self.pad.hide()                 # beside a lone key: it keeps its size
        self.lay.addWidget(self.box)
        self.why = text(11.5); self.lay.addWidget(self.why)
        self.way = Own(self.t("CONNECT"), lambda: self.send("connect", "tools.run", {"action": "connect"}))
        self.lay.addWidget(self.way, 0, Qt.AlignmentFlag.AlignLeft)
        self.sure = QWidget()
        v = QVBoxLayout(self.sure); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(4)
        self.ask_ = text(12.5, 1.0, QFont.Weight.DemiBold); v.addWidget(self.ask_)
        more = text(11.5); say(more, self.t("SURE_MORE")); v.addWidget(more)
        self.no = Cell(self.t("CANCEL"), self.close_open)
        self.yes = Cell(self.t("REBOOT"), self.reboot, tone="danger")
        row = QHBoxLayout(); row.setContentsMargins(0, 4, 0, 0); row.setSpacing(GAP)
        row.addWidget(self.no, 1); row.addWidget(self.yes, 1)
        v.addLayout(row)
        self.sure.hide()
        self.lay.addWidget(self.sure)

    def _agent(self):
        """The part beside that speaks of the helper: cleaning is its work."""
        a = self.cards.cards.get(AGENT)
        return a if isinstance(a, Agent) and a.fit else None

    def data(self) -> dict:
        return W.tools_data(self.api.app.tools())

    def offers(self) -> list[str]:
        a, there = self._agent(), self.data()["actions"]
        return [k for k in self.ICONS if k in there or k == "clean" and a is not None and a.can_clean()]

    def wants(self):
        return bool(set(self.data()["actions"]) - {"input"})

    def press(self, action: str):
        if action == "reboot":
            self.note = ""
            self.sure.show(); self.draw()
        elif action == "clean":
            a = self._agent()
            if a is not None and self.asked is None:
                self._clean(a)
        else:
            self.send(action, "tools.run", {"action": action})

    def _clean(self, a: Agent):
        """Through the helper's own bridge: this part has no right to it."""
        api, self.api = self.api, a.api
        try:
            self.send("clean", "agent.run", {"action": "clean"}, self._freed)
        finally:
            self.api = api

    def _freed(self, got):
        import fling_tvinfo as INFO
        n = sum(v for k, v in (got or {}).items() if k in ("ram", "disk") and type(v) is int and v > 0)
        w = MC.own_words(AGENT, F.LANG)
        self.note = w.get("FREED", "").replace("{n}", INFO.size_text(n)) if n >= 5 << 20 else w.get("NOTHING", "")

    def reboot(self):
        self.stood()
        self.sure.hide()
        self.send("reboot", "tools.run", {"action": "reboot"}, lambda _: setattr(self, "note", self.t("REBOOTING")))

    def close_open(self):
        was = not self.sure.isHidden()
        self.stood()
        self.sure.hide()
        if was:
            self.draw()
        return was

    def render(self):
        d = self.data()
        got, asking = self.offers(), not self.sure.isHidden()
        if asking and ("reboot" not in got or not d["online"]):
            self.sure.hide(); asking = False
        if got != self.shown_:
            self.shown_ = got
            self._lay(got)
        self.box.setVisible(bool(got) and not asking)
        for a, k in self.keys.items():
            k.setEnabled(d["online"] and self.asked is None)
        a = self._agent()
        lone = "connect" in d["actions"] and not (a is not None and a.action(a.data()) == "connect")      # it is offered right above
        say(self.why, self.t("WHY_CONNECT") if lone and not asking else "")
        self.way.setVisible(lone and not asking)
        say(self.ask_, self.t("SURE") + (" " + d["name"] if d.get("name") else ""))
        if self.asked == "clean":
            self.note = MC.own_words(AGENT, F.LANG).get("CLEANING", "")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def _fit(self):
        one = (self.width() - 2 * GAP) / 3
        tight = max((self.keys[a].needs(one) for a in self.shown_ or ()), default=0)
        for k in self.keys.values():
            if k.tight != tight:
                k.tight = tight
                k.fit(); k.update()

    def _lay(self, got: list[str]):
        """Five stand three above two, the restart last and never the widest."""
        for k in self.keys.values():
            for r in self.rows:
                r.removeWidget(k)
            k.hide()
        self.rows[0].removeWidget(self.pad)
        self.pad.setVisible(len(got) == 1)
        rows, rest = {1: [1], 2: [2], 3: [3], 4: [2, 2], 5: [3, 2]}.get(len(got), []), list(got)
        for row, n in enumerate(rows):
            for _ in range(n):
                k = self.keys[rest.pop(0)]
                self.rows[row].addWidget(k, 1)
                k.show()
        if len(got) == 1:
            self.rows[0].addWidget(self.pad, 2)
        self._fit()


PARTS = {SLEEP: Sleep, DIM: Dim, BREAK: Break, AGENT: Agent, TOOLS: Tools}
