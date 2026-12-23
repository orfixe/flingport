# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""What FlingPort tells the person, at the top of the panel: errors, "sending…", "done".

One place, right under the header, in the full and the compact view. The panel stands on the taskbar,
so a message makes it taller upwards and no key moves. Where the keys would move (the taskbar on top, a
panel as tall as the screen, the pointer on the header) it lies over the panel instead. In the Studio window
it stands under the remote, or along the window's lower edge: over no key.

While the panel can be seen, a notification (fling_platform.notify) comes here too: the system's own
would cover the panel's last rows. Nothing is lost: messages wait for each other, and one that was not
on the screen long enough when the panel closes goes out as a system notification after all."""
from __future__ import annotations

import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

F = None                # the fling_app module (bind)

READ_S = 1.5            # on the screen this long: seen
TURN_S = 2.5            # the least time a message has while another waits
MARK = 18


class Note(str):
    """A notification's text that knows what it is: "error", "done", "info", and `page`, the page of
    Settings it speaks of. Everywhere else it is an ordinary string."""
    kind, page = "info", None

    def __new__(cls, text, kind="info", page=None):
        s = super().__new__(cls, text)
        s.kind, s.page = kind, page
        return s


def done(text) -> Note:
    return Note(text, "done")


def failed(text) -> Note:
    return Note(text, "error")


def kind_of(text) -> str:
    """"progress" is known by its "…", as everywhere in FlingPort."""
    kind = getattr(text, "kind", "info")
    return "progress" if kind == "info" and str(text).rstrip().endswith("…") else kind


def bind(mod) -> None:
    global F
    F = mod


class Mark(QWidget):
    """The kind, as a picture: "!", a tick, "i", or a turning ring."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(MARK, MARK + 3)                      # level with the first line of the words
        self.kind = "info"
        self._beat = F.MO.Beat(self, self.update)

    def set_kind(self, kind):
        self.kind = kind
        self._run()
        self.update()

    def _run(self):
        if self.kind == "progress" and self.isVisible():
            self._beat.go()
        else:
            self._beat.stop()

    def showEvent(self, e):
        super().showEvent(e)
        self._run()

    def hideEvent(self, e):
        self._beat.stop()
        super().hideEvent(e)

    def paintEvent(self, e):
        c, p = color(self.kind), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(1.5, 4.5, MARK - 3, MARK - 3)
        if self.kind == "progress":
            faint = QColor(c); faint.setAlphaF(0.25)
            p.setPen(QPen(faint, 2)); p.drawEllipse(box)
            if self._beat.moving:
                pen = QPen(c, 2); pen.setCapStyle(Qt.PenCapStyle.RoundCap); p.setPen(pen)
                p.drawArc(box, int(-(self._beat.t() / 1.1 % 1) * 360 * 16), 100 * 16)
            else:
                F.MO.paint_dots(p, box.center(), 3.6, 1.2, c, self._beat.lit())
            return
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(c)
        p.drawEllipse(box)
        ink = QColor("#ffffff") if c.lightness() < 150 else QColor("#101010")
        pen = QPen(ink, 1.8); pen.setCapStyle(Qt.PenCapStyle.RoundCap); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        m, x = box.center(), box.center().x()
        if self.kind == "done":
            p.drawPolyline([QPointF(x - 3.4, m.y() + .2), QPointF(x - .9, m.y() + 2.7), QPointF(x + 3.5, m.y() - 2.4)])
            return
        up = self.kind == "error"
        a, b = (m.y() - 3.9, m.y() + .7) if up else (m.y() - .7, m.y() + 3.9)
        p.drawLine(QPointF(x, a), QPointF(x, b))
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(ink)
        p.drawEllipse(QPointF(x, m.y() + (3.6 if up else -3.6)), 1.15, 1.15)


def color(kind) -> QColor:
    T = F.T
    if kind in ("error", "done"):
        return QColor(T.red if kind == "error" else T.green)
    # with a reddish accent "sending…" would look like an error
    return QColor(T.fg if F.fling_themes.is_reddish(T.accent) else T.accent)


class Bar(QFrame):
    """The message now: its mark, the words, what can be done about it, and a cross."""

    def __init__(self, panel):
        super().__init__()
        self.panel, self.state = panel, panel.state
        self.queue: list[dict] = []        # notifications that wait
        self.cur = None                    # what is shown: {"say", "text", "kind", "page", "title", "icon", "at", "read"}
        self._full = ""                    # its words; the label may have fewer (_shorten)
        self._error = None                 # State.last_error, as shown
        self.over = False                  # it lies over the panel now, not between its rows
        self.setObjectName("notice")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        h = QHBoxLayout(self); h.setContentsMargins(10, 8, 6, 8); h.setSpacing(4)
        self.mark = Mark()
        h.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignTop)
        v = QVBoxLayout(); v.setContentsMargins(0, 4, 0, 3); v.setSpacing(5)
        self.text = QLabel()
        self.text.setTextFormat(Qt.TextFormat.PlainText)       # other people's names in it
        self.text.setWordWrap(True)
        self.text.setContentsMargins(4, 0, 4, 0)               # a wrapped Arabic line hangs over its edge a little
        self.text.setFont(F.font(12))
        self.text.setStyleSheet(f"color:{F.Theme.css(F.T.fg)};background:transparent")
        v.addWidget(self.text)
        self.act = F.TonalButton(6, "padding:4px 9px;")
        self.act.setFont(F.font(11.5, QFont.Weight.DemiBold))
        self.act.setCursor(Qt.CursorShape.PointingHandCursor); self.act.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.act.clicked.connect(lambda: self._do and self._do())
        self._do = None
        row = QHBoxLayout(); row.setContentsMargins(4, 0, 0, 0)
        row.addWidget(self.act)
        row.addStretch(1)
        v.addLayout(row)
        v.addStretch(1)
        h.addLayout(v, 1)
        self.cross = F.IconBtn("close", "Скрыть", self.dismiss)
        h.addWidget(self.cross, 0, Qt.AlignmentFlag.AlignTop)
        self._clock = QTimer(self, singleShot=True)
        self._clock.timeout.connect(self._over_time)
        self.hide()

    # --- what comes in
    def tell(self, text, title=None, icon=None) -> bool:
        """A notification. False: it cannot be seen here now, the system shall show it."""
        if not self.panel.can_tell():
            return False
        say = str(text) if title in (None, "FlingPort") else f"{title}\n{text}"
        if say == self._error or any(say == n["say"] for n in (self.cur, *self.queue) if n):
            return True                                        # the same thing is being said already
        n = {"say": say, "text": text, "kind": kind_of(text), "page": getattr(text, "page", None),
             "title": title, "icon": icon, "at": 0.0, "read": False}
        self.queue = [q for q in self.queue if q["kind"] != "progress"] + [n]       # "sending…" is over once more is said
        self._next()
        return True

    def error(self, text: str | None):
        """State.last_error: the panel's own line. It goes before the notifications."""
        text = text or None
        if text == self._error:
            return
        self._error = text
        if text:
            same = lambda n: n is not None and n["say"] == text
            self.queue = [q for q in self.queue if not same(q)]
            if same(self.cur):
                self.cur = None
            elif self.cur is not None and self.cur["kind"] != "progress" and not self._seen():
                self.queue.insert(0, self.cur)                 # cut short: it comes back
            self.cur = None
            self._clock.stop()
        self._next()

    # --- one at a time
    def _seen(self) -> bool:
        return self.cur is not None and (self.cur["read"] or time.monotonic() - self.cur["at"] >= READ_S)

    def _next(self):
        if self._error is not None:
            busy = self._error.rstrip().endswith("…")
            return self._show(self._error, "progress" if busy else "error", None)
        if self.queue and not self.panel.can_tell():           # a window came in the panel's place, or over it
            return self.closing()
        if self.cur is not None:
            left = self._stay(self.cur) - (time.monotonic() - self.cur["at"])
            if self.queue:                                     # somebody waits
                left = 0 if self.cur["kind"] == "progress" else min(left, TURN_S - (time.monotonic() - self.cur["at"]))
            if left > 0 or not self.queue and self.underMouse():
                self._clock.start(max(50, int(1000 * left)) if left > 0 else 1000)
                return
        self.cur = self.queue.pop(0) if self.queue else None
        if self.cur is None:
            self._clock.stop()
            return self._show(None)
        self.cur["at"] = time.monotonic()
        self._show(self.cur["say"], self.cur["kind"], self.cur["page"])
        self._clock.start(int(1000 * READ_S))                  # was it seen? (_over_time) Then the rest of its time

    @staticmethod
    def _stay(n) -> float:
        return min(45, max(10 if n["kind"] == "error" else 5, 0.09 * len(n["say"])))

    def _over_time(self):
        if self.cur is not None and self._error is None and not self.cur["read"]:
            if not self.panel.can_tell():                      # LIVE went full screen over it, say: not seen
                return self.closing(seen=False)
            self.cur["read"] = True
        self._next()

    def dismiss(self):
        if self._error is not None:
            self.state._set(last_error=None)                   # the panel's sync comes back to error(None)
            return
        self.cur = None
        self._next()

    def closing(self, seen=None):
        """The panel goes: what nobody could read is said by the system."""
        seen = self._seen() if seen is None else seen
        left = ([self.cur] if self.cur is not None and not seen else []) + self.queue
        self.queue, self.cur = [], None
        self._clock.stop()
        if self._error is None:
            self._show(None)
        for n in left:
            if n["kind"] != "progress" or n is left[-1]:
                F.P.system_notify(n["text"], n["title"], n["icon"])

    def hideEvent(self, e):
        super().hideEvent(e)
        if not self.isHidden():                                # not itself: the window it is in (Studio closes)
            self.closing()

    # --- on the screen
    def _show(self, text, kind="info", page=None):
        if text is None:
            if not self.isHidden() or not self.panel.err_box.isHidden():
                self.hide()
                self.panel.err_box.hide()
                self.panel.notice_moved()
            return
        new = text != self._full or self.isHidden()
        self.mark.set_kind(kind)
        if new:
            self._full = text
            F.set_verbatim(self.text, text)
            F.set_tip_verbatim(self.text, "")
        walled = self._error is not None and F.FW.said(self.state.last_error)
        had = self._do is not None
        words, do = F.FW.button(self.state.last_error) if walled else ("", None)
        self._do = do if walled else (lambda: F.open_settings(self.panel, page)) if page else None
        self.act.setText(words if walled else "О программе" if page == "about" else "")
        self.act.setVisible(self._do is not None)
        c = F.Theme.mix(F.T.bg, color(kind), 0.16 if F.T.dark else 0.12)
        edge = F.Theme.mix(F.T.bg, color(kind), 0.45)
        c.setAlphaF(1.0); edge.setAlphaF(1.0)                  # opaque: it may lie over the keys
        self.setStyleSheet(f"QFrame#notice{{background:{F.Theme.css(c)};border:1px solid {F.Theme.css(edge)};border-radius:8px}}")
        self.setAccessibleName(text)
        if new:
            self.stand()
            F.P.announce(self.window(), text)
        elif had != (self._do is not None):                    # said as news first, now with a button: it needs room
            self.stand()

    def fit(self, width: int) -> int:
        """At this width; how tall it is then."""
        self.setFixedWidth(width)
        inner = width - 10 - MARK - 4 - 4 - F.ICON_BTN - 6 - 2
        self.text.setFixedWidth(inner)
        self.text.setMinimumHeight(0)                          # heightForWidth never goes below it
        self.text.setFixedHeight(self.text.heightForWidth(inner))
        # counted, not asked of the layout: hidden, it still has the last message's height
        words = 7 + self.text.height() + (0 if self._do is None else 5 + self.act.sizeHint().height())
        h = 16 + max(F.ICON_BTN, MARK + 3, words)
        self.setFixedHeight(h)
        return h

    def _shorten(self, width: int, most: int) -> None:
        """Over the panel nothing scrolls: of words taller than it as many as fit, all of them in the tooltip."""
        if self.fit(width) <= most:
            return
        few, many = 0, len(self._full)
        while many - few > 1:
            n = (few + many) // 2
            F.set_verbatim(self.text, self._full[:n].rstrip() + "…")
            few, many = (n, many) if self.fit(width) <= most else (few, n)
        F.set_verbatim(self.text, self._full[:few].rstrip() + "…")
        F.set_tip_verbatim(self.text, self._full)
        self.fit(width)

    def again(self):
        """The panel's rows went into the Studio window, or came back: the message goes with them."""
        if not self.isHidden():
            self.hide()
            self.stand()

    def stand(self):
        """Its place: between the rows under the header, or over the panel."""
        p = self.panel
        width = p.body_w - 2 * F.EDGE_KEY
        h = self.fit(width)
        if F.ST.holds(p):
            self.over = False
            p.err_box.layout().removeWidget(self)
            p.err_box.hide()
            self.setParent(p._studio)
            self._shorten(width, max(96, p._studio.height() // 3))
            self.show()
            p._studio.stand_notice()
            return
        if self.isHidden():
            self.over = p.notice_over(h)
        box = p.err_box
        if self.over:
            box.layout().removeWidget(self)
            self.setParent(p)
            y = p.corner.height() if p.corner.isVisibleTo(p.body) else 0
            self._shorten(width, p.height() - y - 16)
            self.move(F.EDGE_KEY + 1, y + 8)
            box.hide()
            self.show()
            self.raise_()
        else:
            if box.layout().indexOf(self) < 0:
                box.layout().addWidget(self)
            self.show()
            box.show()
            p.notice_moved()
