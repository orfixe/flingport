# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The chosen TV's own apps: one list to open them from and to pin them to the remote. Pinned ones
first, in the person's order, then the rest by name. What FlingPort knows depends on the TV:

  over ADB            every app of the TV's launcher; any package can be added by its name;
  the paired remote   the TV gives no list: the usual apps it can be told to open;
  Samsung, LG, Roku   the TV's own list, once it has sent it.

No list is not "nothing found": why there is none is said, with the way on (`listing`)."""
from __future__ import annotations

import time

from PyQt6.QtCore import QCollator, QEvent, QLocale, QPoint, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QGuiApplication, QPainter, QPen
from PyQt6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QVBoxLayout,
                             QWidget)

import fling_caps as CAPS
import fling_tvicons as TI

F = None          # the fling_app module (bind)

WIDTH = 318
ROW_H = 38
MAX_ROWS = 7                   # more scroll
WAIT_S = 12                    # a Samsung asked for its list says nothing: then it hasn't come

EN = [
    ("Выбрать приложения", "Choose apps"),
    ("Найти приложение", "Find an app"), ("Закрепить на пульте", "Pin to the remote"),
    ("Открепить", "Unpin"), ("Сбросить фильтры", "Reset filters"),
    ("Среди приложений такого нет", "No app like that"),
    ("ТВ ответил, но приложений в списке нет.", "The TV answered, but its list has no apps."),
    ("Список приложений не получен.", "The list of apps didn't come."),
    ("Этот ТВ не открывает приложения по сети.", "This TV doesn't open apps over the network."),
    ("ТВ покажет приложения после подключения.", "The TV shows its apps once it is connected."),
    ("Популярные приложения. Полный список ТВ отдаёт только через ADB.",
     "Popular apps. The TV gives its whole list over ADB only."),
    ("ТВ не прислал список. Пока популярные приложения:", "The TV sent no list. Popular apps meanwhile:"),
    ("Открываю {name}…", "Opening {name}…"), ("Открыто: {name}", "Opened: {name}"),
    ("Отправлено на ТВ: {name}", "Sent to the TV: {name}"),
    ("Нажмите звёздочку, чтобы закрепить приложение на пульте.", "Press the star to pin an app to the remote."),
]


def bind(mod) -> None:
    global F
    if F is not None:
        return
    F = mod
    have = {ru for ru, _ in mod.EN_PHRASES}
    mod.EN_PHRASES.extend(p for p in EN if p[0] not in have)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


# ---------------------------------------------------------------- the list (no widgets here)

def adopt(grid) -> None:
    """The remote's app row while it is empty: its one button opens this list, with the stars."""
    b = grid.plus
    if b is not None and not grid.chips and not b.property("tvapps"):
        b.setProperty("tvapps", True)
        b.setText(" " + F.tr("Выбрать приложения"))
        b.clicked.disconnect()
        b.clicked.connect(lambda: grid.panel.open_apps(b))


def in_order(apps: list[dict]) -> list[dict]:
    """By name, as the interface's language sorts it."""
    c = QCollator(QLocale(F.LANG))
    c.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    c.setNumericMode(True)
    return sorted(apps, key=lambda a: c.sortKey(F.R.tile_name(a)))


class Listing:
    """`state`: ok · usual (popular ones, not the TV's list) · load · ask · empty · fail · down · no."""

    def __init__(self, state, apps=(), say="", button=None):
        self.state, self.apps, self.say, self.button = state, list(apps), say, button


def listing(s, got=None, error=None, waited=0.0) -> Listing:
    """What can be shown for the chosen TV. `got`: the packages ADB gave (None: not yet)."""
    R, can = F.R, CAPS.state(s, "apps")
    way = R.launch_way(s)
    if can == "ask":
        return Listing("ask", say="ТВ покажет приложения после подключения.", button="connect")
    if can == "down" or s.tv_status(s.device) is False:
        return Listing("down", say="ТВ не отвечает", button="retry")
    if can == "no" or way == "none":
        return Listing("no", say="Этот ТВ не открывает приложения по сети.")
    usual = [c for c in R.catalog() if way != "remote" or R.own_link(c["link"])]
    if way == "remote":
        return Listing("usual", usual, "Популярные приложения. Полный список ТВ отдаёт только через ADB.")
    if way == "own":
        own = [{"name": n, "link": link} for n, link in s.sv.tv_apps()]
        if own:
            return Listing("ok", own)
        if waited < WAIT_S:
            return Listing("load", say="Загружаю список…")
        return Listing("usual", usual, "ТВ не прислал список. Пока популярные приложения:", "retry")
    if error is not None:
        return Listing("fail", say="Список приложений не получен.", button="retry")
    if got is None:
        return Listing("load", say="Загружаю список…")
    links = {p: link for _, link, p in F.TV_APPS}
    apps = [{"name": R.label_for(p), "pkg": p, "link": links.get(p, "")} for p in got if p not in R._HIDDEN]
    return Listing("ok", apps) if apps else Listing("empty", say="ТВ ответил, но приложений в списке нет.", button="retry")


def rows(s, lst: Listing, find="") -> list[tuple[dict, bool]]:
    """(app, is it pinned): the pinned ones in their own order, then the others by name."""
    pinned = F.R.fav_apps(s)
    ids = F.R.app_ids(pinned)                            # which are one app (fling_appid)
    out = [(a, True) for a in pinned] + [(a, False) for a in in_order([a for a in ids.unique(lst.apps) if ids.find(pinned, a) is None])]
    word = find.strip().casefold()
    return [r for r in out if word in F.R.tile_name(r[0]).casefold()] if word else out


# ---------------------------------------------------------------- the window

class Star(QAbstractButton):
    """Pinned: filled. Always there: a tool that shows under the pointer only is none for touch."""

    def __init__(self, name: str, on: bool, act):
        super().__init__()
        self.on = on
        self.setFixedSize(34, 32)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setProperty("ringRadius", F.BTN_R)
        tip = F.tr("Открепить" if on else "Закрепить на пульте")
        F.set_tip_verbatim(self, tip)
        self.setAccessibleName(f"{tip}: {name}")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.clicked.connect(lambda: act())

    def paintEvent(self, _):
        import math
        from PyQt6.QtCore import QPointF
        from PyQt6.QtGui import QPolygonF
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse() or self.isDown():
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(F.T.fg_a(0.14 if self.isDown() else 0.08))
            p.drawRoundedRect(QRectF(self.rect()), F.BTN_R, F.BTN_R)
        c, pts = QRectF(self.rect()).center(), []
        for i in range(10):
            r, a = (7.5 if i % 2 == 0 else 3.4), math.pi * (i / 5 - 0.5)
            pts.append(QPointF(c.x() + r * math.cos(a), c.y() + 0.6 + r * math.sin(a)))
        ink = F.T.accent if self.on else F.T.fg_a(0.62)
        p.setPen(QPen(ink, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(ink if self.on else Qt.BrushStyle.NoBrush)
        p.drawPolygon(QPolygonF(pts))
        p.end()


class AppRow(QAbstractButton):
    """An app: a press opens it on the TV, the star pins it."""

    def __init__(self, app: dict, pinned: bool, opens, pin):
        super().__init__()
        self.app, self.pinned = app, pinned
        name = F.R.tile_name(app)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setFixedHeight(ROW_H)
        self.setProperty("ringRadius", F.BTN_R)
        self.setAccessibleName(name)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        h = QHBoxLayout(self); h.setContentsMargins(10, 0, 2, 0); h.setSpacing(10)
        pic = QLabel(); pic.setFixedSize(20, 20)
        ic = F.R.tile_icon(app.get("pkg"), 20) or F.line_icon("apps", 18, F.T.fg_a(0.6))
        pic.setPixmap(ic.pixmap(20, 20)); pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name = F.OneLine(12.5, F.T.fg, plain=True)
        self.name.setText(name)
        for w in (pic, self.name):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        h.addWidget(pic); h.addWidget(self.name, 1)
        self.star = Star(name, pinned, lambda: pin(app))
        h.addWidget(self.star)
        self.clicked.connect(lambda: opens(app))

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not e.isAutoRepeat():
                self.click()
        elif e.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            self.focusNextPrevChild(e.key() == Qt.Key.Key_Down) and self.focusNextPrevChild(e.key() == Qt.Key.Key_Down)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _):
        a = 0.14 if self.isDown() else 0.09 if self.underMouse() or self.hasFocus() else 0
        if a:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(F.T.fg_a(a))
            p.drawRoundedRect(QRectF(self.rect()), F.BTN_R, F.BTN_R)
            p.end()


class AppsSheet(QWidget):
    """The list over the button that asked for it. Esc and a click beside close it."""
    closed = pyqtSignal()

    def __init__(self, panel):
        super().__init__(None, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        T = F.T
        self.panel, self.s = panel, panel.state
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        self.setWindowTitle(F.tr("Приложения ТВ"))
        self.round = F.P.translucent_ok(self.s.conf)
        if self.round:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(WIDTH)
        self.by, self.closed_at = None, -1e9
        self.ip = self.got = self.error = None
        self.since, self._key, self._told = 0.0, None, 0
        self.lst = Listing("load")
        self.rows: list[AppRow] = []

        v = QVBoxLayout(self); v.setContentsMargins(9, 9, 9, 9); v.setSpacing(6)
        head = QHBoxLayout(); head.setContentsMargins(9, 0, 0, 0); head.setSpacing(6)
        self.title = F.OneLine(14, T.fg, QFont.Weight.DemiBold)
        self.title.setText("Приложения ТВ")
        head.addWidget(self.title, 1)
        head.addWidget(F.IconBtn("close", "Закрыть", self.hide, focus=True))
        v.addLayout(head)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Найти приложение")
        self.find.setAccessibleName(F.tr("Найти приложение"))
        self.find.setFont(F.font(12)); self.find.setFixedHeight(F.BTN_H)
        self.find.setStyleSheet(F.field_css())
        self.find.textChanged.connect(lambda _t: self.fill())
        v.addWidget(self.find)
        self.say = F.label("", 11.5, T.fg_a(0.75), wrap=True)
        self.say.setContentsMargins(9, 2, 9, 0)
        v.addWidget(self.say)
        self.fix = F.small_button("Повторить", self._fix)
        self.fix.setFixedHeight(32); self.fix.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        fx = QHBoxLayout(); fx.setContentsMargins(9, 0, 9, 2); fx.addWidget(self.fix); fx.addStretch(1)
        v.addLayout(fx)
        self.list = QWidget(); self.list.setObjectName("applist")
        self.lay = QVBoxLayout(self.list); self.lay.setContentsMargins(0, 0, 0, 0); self.lay.setSpacing(0)
        self.area = QScrollArea(); self.area.setWidget(self.list); self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.Shape.NoFrame); self.area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setStyleSheet("QScrollArea,QWidget#applist,QWidget#qt_scrollarea_viewport{background:transparent;border:none}")
        v.addWidget(self.area)
        self.pack = F.small_button("Указать пакет…", self._package)
        self.pack.setFixedHeight(32); self.pack.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        px = QHBoxLayout(); px.setContentsMargins(9, 0, 9, 0); px.addWidget(self.pack); px.addStretch(1)
        v.addLayout(px)
        self.foot = F.label("", 11, T.fg_a(0.7), wrap=True)
        self.foot.setContentsMargins(9, 0, 9, 0)
        v.addWidget(self.foot)

        self._soon = QTimer(self, singleShot=True, interval=120)
        self._soon.timeout.connect(self.sync)
        self._late = QTimer(self, singleShot=True, interval=700)      # while it loads: has it come another way?
        self._late.timeout.connect(self.sync)
        self.s.changed.connect(lambda: self.isVisible() and not self._soon.isActive() and self._soon.start())

    # --- opening and closing
    def open_by(self, by):
        self.by, self._key = by, None
        self.find.blockSignals(True); self.find.clear(); self.find.blockSignals(False)
        self._tell("")
        self.load()
        self.winId()
        top = by.window().windowHandle() if by is not None else None
        if top is not None and by.window().isVisible():
            self.windowHandle().setTransientParent(top)
        self._place()
        self.show(); self.raise_(); self.activateWindow()
        if self.lst.state == "load":
            self._late.start()
        self.find.setFocus(Qt.FocusReason.PopupFocusReason)

    def _place(self):
        by = self.by
        scr = (by.screen() if by is not None else None) or QGuiApplication.primaryScreen()
        av = scr.availableGeometry()
        if by is not None and by.isVisible():
            at = by.mapToGlobal(QPoint(0, 0))
            x = by.window().geometry().center().x() - self.width() // 2
            below = at.y() + by.height() + 4
            y = below if below + self.height() <= av.bottom() else at.y() - 4 - self.height()
        else:
            x, y = av.center().x() - self.width() // 2, av.center().y() - self.height() // 2
        self.move(max(av.left() + 4, min(x, av.right() - self.width() - 4)),
                  max(av.top() + 4, min(y, av.bottom() - self.height() - 4)))

    def hideEvent(self, e):
        super().hideEvent(e)
        self.closed_at = time.monotonic()
        self._soon.stop(); self._late.stop()
        self.closed.emit()

    def event(self, e):
        if e.type() == QEvent.Type.ShortcutOverride and e.key() == Qt.Key.Key_Escape:
            e.accept()
        return super().event(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.hide()
        elif e.key() == Qt.Key.Key_Down and self.find.hasFocus() and self.rows:
            self.rows[0].setFocus(Qt.FocusReason.TabFocusReason)
        else:
            super().keyPressEvent(e)

    # --- the list
    def load(self):
        """The TV's list, asked for once each time the window opens (kept by the remote meanwhile)."""
        s = self.s
        self.ip, self.got, self.error, self.since = s.ip, None, None, time.monotonic()
        if F.R.launch_way(s) == "adb":
            ip = s.ip

            def came(pkgs, err):
                if ip == self.ip:                        # not of a TV chosen meanwhile
                    self.got, self.error = pkgs, err
                    self.sync()
            self.got = F.R.controller(s).tv_apps(came)
        self.sync()

    def sync(self):
        s = self.s
        if s.ip != self.ip:
            if not s.device:
                self.hide()
                return
            self.load()
            return
        if self.got is None and self.error is None and F.R.launch_way(s) == "adb":
            known = F.R.controller(s)._tv_apps               # the remote's row asked first: the answer went there
            if known.get(self.ip):
                self.got = known[self.ip]
            elif self.ip not in known:                       # and it was no answer
                self.error = "empty"
        self.lst = listing(s, self.got, self.error, time.monotonic() - self.since)
        if self.lst.state == "load" and self.isVisible():
            self._late.start()
        self.fill()

    def fill(self):
        lst, find = self.lst, self.find.text()
        got = rows(self.s, lst, find) if lst.state in ("ok", "usual") else \
            rows(self.s, Listing("ok"), find) if lst.state in ("fail", "empty", "load") else []
        nothing = bool(find.strip()) and not got
        word = "Среди приложений такого нет" if nothing else lst.say
        self.say.setText(word); self.say.setVisible(bool(word))
        self._what = "filter" if nothing else lst.button
        self.fix.setVisible(bool(self._what))
        if self._what:
            self.fix.setText({"filter": "Сбросить фильтры", "connect": "Подключить"}.get(self._what, "Повторить"))
        self.find.setVisible(bool(find) or len(rows(self.s, lst)) > MAX_ROWS)
        self.pack.setVisible(F.R.launch_way(self.s) == "adb" and lst.state not in ("load", "down"))
        key = (TI.version, [(F.R.tile_name(a), a.get("pkg"), a.get("link"), p) for a, p in got])
        if key != self._key:
            self._key = key
            at, top = self._focus(), self.area.verticalScrollBar().value()
            for w in self.rows:
                self.lay.removeWidget(w); w.hide(); w.deleteLater()
            self.rows = [AppRow(a, p, self.launch, self.pin) for a, p in got]
            for w in self.rows:
                self.lay.addWidget(w); w.show()
            self.area.setVisible(bool(got))
            self.area.setFixedHeight(min(len(got), self._most()) * ROW_H)
            self.list.layout().activate()
            self.area.verticalScrollBar().setValue(top)
            if at:                                       # the row that had the keyboard keeps it, wherever it is now
                ids = F.R.app_ids(F.R.fav_apps(self.s))
                w = next((w for w in self.rows if ids.same(w.app, at[0])), None)
                if w is not None:
                    (w.star if at[1] else w).setFocus(Qt.FocusReason.TabFocusReason)
                    self.area.ensureWidgetVisible(w, 0, 0)
        if lst.state in ("ok", "usual") and not self._told:
            hint = "" if F.R.fav_apps(self.s) or not got else F.tr("Нажмите звёздочку, чтобы закрепить приложение на пульте.")
            F.set_verbatim(self.foot, hint); self.foot.setVisible(bool(hint))
        self.adjustSize()
        if self.isVisible():
            self._place()

    def _most(self) -> int:
        scr = self.screen() or QGuiApplication.primaryScreen()
        return max(3, min(MAX_ROWS, (scr.availableGeometry().height() - 260) // ROW_H))

    def _focus(self):
        w = self.focusWidget()
        for r in self.rows:
            if w is r or w is r.star:
                return r.app, w is r.star
        return None

    def _tell(self, text: str):
        """What became of the last press; said for a while."""
        self._told += 1
        n = self._told
        F.set_verbatim(self.foot, text)
        self.foot.setVisible(bool(text))
        if text:
            F.soon(self, 5000, lambda: n == self._told and self._tell(""))
        else:
            self._told = 0
        self.adjustSize()

    def sizeHint(self):
        lay = self.layout(); lay.activate()
        return QSize(WIDTH, lay.totalHeightForWidth(WIDTH) if lay.hasHeightForWidth() else lay.totalSizeHint().height())

    def adjustSize(self):
        if self.size() != self.sizeHint():
            self.resize(self.sizeHint())

    # --- what it does
    def launch(self, app: dict):
        s, name, ip = self.s, F.R.tile_name(app), self.s.ip
        self._tell(F.trf("Открываю {name}…", name=name))

        def then(r):
            if ip != s.ip or not self.isVisible():
                return
            self._tell(r if isinstance(r, str) else F.trf("Открыто: {name}" if r else "Отправлено на ТВ: {name}", name=name))
        F.R.controller(s).launch(app, then)

    def pin(self, app: dict):
        s, apps = self.s, F.R.fav_apps(self.s)
        at = F.R.app_ids(apps).find(apps, app)
        if at is not None:
            F.R.set_fav_apps(s, apps[:at] + apps[at + 1:])
        elif F.R.put_app(s, app)[0] is None:
            self._tell(F.tr("Мест больше нет — уберите какое-нибудь приложение"))
            return
        self.fill()

    def _package(self):
        self.hide()
        self.panel.grid_box._add_package()

    def _fix(self):
        what = self._what
        if what == "filter":
            self.find.clear()                            # the pinned ones are kept: only the word goes
            self.find.setFocus()
        elif what == "connect":
            self.hide()
            self.panel.deck.press("connect")
        else:
            if self.lst.state == "down":
                self.panel.deck.retry()
            self.load()

    def paintEvent(self, _):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(T.fg_a(0.16), 1)); p.setBrush(T.surface2)
        r = F.CARD_R if self.round else 0
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), r, r)
        p.end()
