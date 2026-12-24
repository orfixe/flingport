# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Mini, Standard or Studio: how FlingPort looks on the screen, and the Studio window itself.

fling.json: "compact": true is Mini, "studio": true is Studio, neither is Standard (the panel by the
tray, as it always was). "studio_window": {"x", "y", "w", "h", "max"}: where the window was left.

Studio is one ordinary window with everything side by side: the TVs and the scenes, the remote, what
plays with its queue, the mini apps. It has no second remote and no second player: while Studio is
the mode, the panel's own widgets stand in it (`Studio.take`), filled by the same `Panel.sync`, and
go back to the panel when another mode is chosen (`Studio.give_back`). So whatever was open, typed
or switched to stays as it was. Only the lists beside them are Studio's own.
"""
from __future__ import annotations

import time

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QFont, QGuiApplication, QKeySequence, QPainter, QPen, QShortcut
from PyQt6.QtWidgets import (QAbstractButton, QAbstractSlider, QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit,
                             QScrollArea, QVBoxLayout, QWidget)

import fling_devices as D
import fling_media as M
import fling_pin as PIN
import fling_reflow as RF
import fling_widgetdrag as WD

F = None          # the fling_app module (bind)

MODES = ("mini", "standard", "studio")
NAMES = {"mini": ("Мини-пульт", "Mini"), "standard": ("Обычный", "Standard"), "studio": ("Студия", "Studio")}
ABOUT = {"mini": ("Маленькая панель: что играет, главные кнопки, громкость.",
                  "A small panel: what's playing, the main buttons, the volume."),
         "standard": ("Пульт у значка в трее, рядом — трансляция и мини-приложения.",
                      "The remote by the tray icon, with casting and mini apps beside it."),
         "studio": ("Большое окно: телевизоры, пульт, что играет, мини-приложения и сцены рядом.",
                    "A big window: TVs, the remote, what's playing, mini apps and scenes side by side.")}
EN = [("Вид приложения", "App view"), *NAMES.values(), *ABOUT.values()]

EDGE, GAP = 9, 8                        # round the columns; between them, and between the cards
RAIL, PLAY, APPS = (244, 280), (304, 720), (304, 440)      # the columns' widths: at least, at most
SIZE = (1180, 760)                       # the first time
MIN_H = 360
TITLE = 32                               # about a title bar's height
RECENT = 6                               # the last casts shown
QUEUE = 40                               # …and this many of a long queue, round the one that plays
ART = (178, 400)                         # the cover's height, 16:9 of the column's width between these


def bind(mod) -> None:
    global F
    if F is not None:
        return
    F = D.F = mod
    have = {ru for ru, _ in mod.EN_PHRASES}
    mod.EN_PHRASES.extend(p for p in EN if p[0] not in have)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


# ---------------------------------------------------------------- the mode

def mode(conf: dict) -> str:
    return "studio" if conf.get("studio") is True else "mini" if conf.get("compact") else "standard"


def holds(panel) -> bool:
    """The panel's widgets stand in the Studio window (shown or not): the panel is an empty frame."""
    return panel._side == "studio"


def shown(panel) -> bool:
    w = panel._studio
    return w is not None and w.isVisible() and not w.isMinimized()


def choose(panel, m: str, show=None) -> None:
    """The one switch: Settings → Appearance and the panel's menu. What was on the screen is on the
    screen after it too; `show`: True shows it in any case."""
    conf = panel.state.conf
    if m not in MODES or m == mode(conf):
        return
    was, view = panel.on_screen(), panel._view       # Settings, when it stands in the panel's place
    conf["compact"] = m == "mini"
    if m == "studio":
        conf["studio"] = True
    else:
        conf.pop("studio", None)
    F.save_conf(conf)
    if holds(panel) and m != "studio":
        panel._studio.give_back()
    panel.state.changed.emit()
    # between Mini and Standard an open panel only changes its rows, in place (Panel.sync)
    if (was if show is None else show) and (m == "studio" or not panel.isVisible()):
        panel.show_panel()
        if view is not None and m == "studio":
            view.show()                          # over Studio, as a window of its own
            view.raise_()
            view.activateWindow()


def fill_menu(m, panel) -> None:
    """The menu's page with the three modes."""
    now = mode(panel.state.conf)
    import fling_panelboard as BOARD
    m.setStyleSheet("QMenu{icon-size:%dpx}" % BOARD.VIEW_ICON)
    for k in MODES:
        a = F.R.act(m, F.tr(NAMES[k][0]), lambda k=k: choose(panel, k))
        a.setIcon(BOARD.view_icon(k, k == now))          # a menu line with an icon has no check mark
        a.setCheckable(True)
        a.setChecked(k == now)
        a.setToolTip(F.tr(ABOUT[k][0]))


def open_window(panel) -> None:
    """Studio is the mode: its window instead of the panel (Panel.show_panel)."""
    w = panel._studio
    if w is None:
        w = panel._studio = Studio(panel)
    if not shown(panel):
        panel.offers.opening(wireless=False)     # Connect TV asks about that one here
    w.present()


def toggle(panel) -> None:
    """The tray icon: Studio in front goes away, behind other windows or closed it comes up."""
    w = panel._studio
    # the click on the tray has just taken the focus from it
    front = shown(panel) and (w.isActiveWindow() or time.monotonic() - w.left_at < 0.5)
    if front and not panel.tray_missing():
        w.hide()
    else:
        open_window(panel)


# ---------------------------------------------------------------- the columns (no widgets here)

def columns(width: int, remote: int, apps: bool) -> dict:
    """How a window `width` wide is shared out: {"cols": the parts in each column, "w": their widths,
    "left": the empty edge}. Four columns, three, two in a narrow window (large keys, a zoomed
    screen), or one on the smallest; wider than they need, they stay together in the middle. `apps`: there are mini apps."""
    free = width - 2 * EDGE

    def fits(*least):
        return sum(least) + GAP * (len(least) - 1) <= free
    play = ["hint", "cast", "acts", "queue", "recent"]
    if apps and fits(RAIL[0], remote, PLAY[0], APPS[0]):
        cols, w = [["tvs", "scenes", "menu"], ["remote"], play, ["apps"]], [RAIL[0], remote, PLAY[0], APPS[0]]
        most = [RAIL[1], remote, PLAY[1], APPS[1]]
    elif fits(RAIL[0], remote, PLAY[0]):
        cols, w = [["tvs", "scenes", "menu"], ["remote"], [*play, "apps"]], [RAIL[0], remote, PLAY[0]]
        most = [RAIL[1], remote, PLAY[1]]
    elif fits(remote, PLAY[0]):
        cols, w = [["remote"], ["tvs", *play, "apps", "scenes", "menu"]], [remote, PLAY[0]]
        most = [remote, PLAY[1]]
    else:
        cols, w, most = [["tvs", "remote", *play, "apps", "scenes", "menu"]], [remote], [remote]
    left = free - sum(w) - GAP * (len(w) - 1)
    while left > 0:                              # what is left goes to those that can use it, evenly
        grow = [i for i in range(len(w)) if w[i] < most[i]]
        if not grow:
            break
        step = max(1, left // len(grow))
        for i in grow:
            d = min(step, most[i] - w[i], left)
            w[i] += d
            left -= d
    return {"cols": cols, "w": w, "left": EDGE + max(0, left) // 2}


def least_width(remote: int) -> int:
    return remote + 2 * EDGE


# ---------------------------------------------------------------- the parts

class Row(QAbstractButton):
    """A line of a list: a small icon or a number, a name as it is (never translated), a quiet word
    at the end, and a tool that shows under the pointer or the focus."""
    H = 32

    def __init__(self, name: str, on, icon=None, lead="", tail="", tip="", current=False, tool=None):
        super().__init__()
        T = F.T
        self.current = current
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setFixedHeight(self.H)
        self.setProperty("ringRadius", F.BTN_R)
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 0, 4 if tool else 10, 0)
        h.setSpacing(8)
        pic = QLabel()
        if icon is not None:
            pic.setFixedSize(16, 16)
            pic.setPixmap(icon.pixmap(16, 16))
        else:
            pic = F.label("", 11, T.accent if current else T.fg_a(0.6))
            F.set_verbatim(pic, lead)
            pic.setMinimumWidth(16)
            pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name = F.OneLine(12.5, T.fg, QFont.Weight.DemiBold if current else QFont.Weight.Normal, plain=True)
        self.name.setText(name)
        self.tail = F.label("", 11, T.fg_a(0.6))
        F.set_verbatim(F.plain(self.tail), tail)
        self.tail.setVisible(bool(tail))
        for w in (pic, self.name, self.tail):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            h.addWidget(w, 1 if w is self.name else 0)
        self.tool = tool
        if tool is not None:
            sp = tool.sizePolicy(); sp.setRetainSizeWhenHidden(True); tool.setSizePolicy(sp)
            h.addWidget(tool)
            tool.hide()
        F.set_tip_verbatim(self, tip or name)
        self.setAccessibleName(", ".join(x for x in (name, tail) if x))
        self.clicked.connect(lambda: on())

    def _look(self):
        if self.tool is not None:
            self.tool.setVisible(self.underMouse() or self.hasFocus() or self.tool.hasFocus())
        self.update()

    def event(self, e):
        r = super().event(e)
        if e.type() in (QEvent.Type.Enter, QEvent.Type.Leave, QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            self._look()
        return r

    def paintEvent(self, _):
        a = 0.14 if self.isDown() else 0.09 if self.underMouse() or self.hasFocus() else 0.07 if self.current else 0
        if a:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(F.T.fg_a(a))
            p.drawRoundedRect(QRectF(self.rect()), F.BTN_R, F.BTN_R)
            p.end()


class Part(QFrame):
    """A card with its name on top and tools beside the name."""

    def __init__(self, title: str, *tools, flat=False):
        super().__init__()
        self.setObjectName("stpart")
        self.setStyleSheet("QFrame#stpart{background:" + ("transparent" if flat else F.Theme.css(F.T.surface1))
                           + f";border-radius:{F.CARD_R}px}}")
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(*((0, 0, 0, 0) if flat else (6, 6, 6, 8)))
        self.v.setSpacing(2)
        head = QHBoxLayout()
        head.setContentsMargins(10, 0, 4, 0)
        head.setSpacing(4)
        self.title = F.OneLine(13, F.T.fg, QFont.Weight.DemiBold)
        self.title.setText(title)
        self.title.setMinimumHeight(26)
        head.addWidget(self.title, 1)
        for t in tools:
            head.addWidget(t)
        self.v.addLayout(head)
        self.rows = QVBoxLayout()
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(1)
        self.v.addLayout(self.rows)
        self._key = None

    def fill(self, key, make) -> None:
        """The rows again, only when what they show has changed: `make()` → the new ones. The one with
        the keyboard keeps it, by its place."""
        if key == self._key:
            return
        self._key = key
        at = -1
        while self.rows.count():
            w = self.rows.takeAt(0).widget()
            at = self.rows_done if w.hasFocus() else at
            self.rows_done += 1
            w.hide()
            w.setParent(None)
            w.deleteLater()
        self.rows_done = 0
        for w in make():
            self.rows.addWidget(w)
            w.show()
        if at >= 0 and self.rows.count():
            self.rows.itemAt(min(at, self.rows.count() - 1)).widget().setFocus(Qt.FocusReason.TabFocusReason)

    rows_done = 0


def _indented(b) -> QHBoxLayout:
    """A card's only button, under the first letter of its name."""
    h = QHBoxLayout()
    h.setContentsMargins(10, 2, 0, 0)
    h.addWidget(b)
    h.addStretch(1)
    return h


class Tvs(Part):
    """Every TV on the list, a click switches to it. The rows are the TV chooser's own."""

    def __init__(self, studio):
        self.studio, self.state = studio, studio.state
        T = F.T
        self.spin = D.Spinner(14)
        self.spin.hide()
        self.again = F.IconBtn(F.line_icon("refresh", F.ICON_PX, T.accent), "Искать снова", lambda: self._search(), focus=True)
        self.plus = F.IconBtn(F.R.icon("plus", F.ICON_PX, T.accent), "Добавить устройство", studio.add_tv, focus=True)
        super().__init__("Устройства", self.spin, self.again, self.plus)
        self.tvs: dict[str, D.TvRow] = {}
        self.none = F.small_button("Найти и выбрать…", lambda: studio.panel._picker_toggle(True, studio))
        self.none.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.v.addLayout(_indented(self.none))

    def _search(self):
        self.state.scan()
        self.sync()

    def sync(self):
        s = self.state
        cur = s.device["ip"] if s.device else None
        tvs = {d["ip"]: d for _title, ds in s.grouped_devices() for d in ds}
        for ip in [ip for ip in self.tvs if ip not in tvs]:
            w = self.tvs.pop(ip)
            self.rows.removeWidget(w)
            w.hide()
            w.deleteLater()
        for ip in tvs:
            if ip not in self.tvs:
                row = self.tvs[ip] = D.TvRow()
                row.clicked.connect(lambda _=False, ip=ip: self._act(ip, s.select_device))
                row.remove.connect(lambda ip=ip: self._act(ip, s.forget_device))
                self.rows.addWidget(row)
        for ip, row in self.tvs.items():
            on = s.tv_status(tvs[ip])
            row.show_tv(tvs[ip], D.DevicePicker._kind(self, tvs[ip], on), ip == cur, on)
        self.none.setVisible(not tvs and self.studio.panel.deck.hint.isHidden())      # one way on, not two
        self.spin.set_running(bool(s.scanning))
        self.again.setVisible(not s.scanning)

    def _act(self, ip, fn):
        d = next((d for d in self.state.devices if d["ip"] == ip), None)
        if d:
            fn(d)


class Scenes(Part):
    """The saved scenes: a click runs one, the pencil opens it."""

    def __init__(self, studio):
        self.studio, self.rx = studio, F.R.controller(studio.state)
        new = F.IconBtn(F.R.icon("plus", F.ICON_PX, F.T.accent), "Новая сцена…", lambda: self._edit(None), focus=True)
        super().__init__("Сцены", new)

    def _edit(self, i):
        F.R.open_scene_editor(self.studio.state, None, i)

    def sync(self):
        got = self.rx.scenes()

        def make():
            if not got:
                hint = F.label("Несколько действий одной кнопкой", 11.5, F.T.fg_a(0.7), wrap=True)
                hint.setContentsMargins(10, 0, 10, 4)
                return [hint]
            play = F.glyph("play", 12, F.T.accent)
            out = []
            for i, sc in enumerate(got):
                pen = F.IconBtn("more", "Изменить", lambda _=False, i=i: self._edit(i), focus=True)
                out.append(Row(sc["name"], lambda sc=sc: self.rx.run_scene(sc), icon=play, tool=pen,
                               tip="\n".join([sc["name"], *(self.rx.step_text(st) for st in sc["steps"][:8])])))
            return out
        self.fill(repr(got), make)


class Queue(Part):
    """The queue as a list: a click plays from there."""

    def __init__(self, studio):
        super().__init__("Очередь")
        self.m = studio.state.media

    def sync(self):
        m = self.m
        on = m.count > 1 and m.phase != "idle"
        self.setVisible(on)
        if not on:
            return
        lo = max(0, min(m.pos - QUEUE // 4, m.count - QUEUE))
        names = [m.item_name(m.items[m.order[k]]) for k in range(lo, min(m.count, lo + QUEUE))]
        self.fill((lo, m.pos, names), lambda: [
            Row(n, lambda k=lo + i: m.jump(k), lead=str(lo + i + 1), current=lo + i == m.pos) for i, n in enumerate(names)])


class Recent(Part):
    """What was sent to the TV before: a click sends it again."""

    def __init__(self, studio):
        super().__init__("Недавнее")
        self.m = studio.state.media

    def sync(self):
        got = self.m.history()[:RECENT]
        self.setVisible(bool(got))
        words = {"folder": "папка", "playlist": "плейлист", "slideshow": "слайд-шоу"}

        def make():
            out = []
            for h in got:
                web = M.is_web(h["src"])
                tail = F.host_of(h["src"]) if web else F.tr(words.get(h.get("kind"), "файл"))
                ic = F.glyph("play_on_tv", 14, F.T.fg_a(0.6)) if web else M._icon("folder", 14, F.T.fg_a(0.6))
                out.append(Row(h.get("title") or h["src"], lambda h=h: self.m.recast(h), icon=ic, tail=tail))
            return out
        self.fill(repr(got), make)


class Stand:
    """The panel, as the widgets that ask things of it while they stand in Studio see it: "is it on
    the screen", "place yourself" and "step aside" are about the Studio window, the rest is the panel's."""

    def __init__(self, studio):
        self.__dict__.update(_studio=studio, _panel=studio.panel)

    def __getattr__(self, name):
        return getattr(self._panel, name)

    def __setattr__(self, name, value):
        setattr(self._panel, name, value)

    _side = "off"                                # the mini apps' own column is always there to drop on
    studio = True

    def isVisible(self):
        return self._studio.isVisible() and not self._studio.isMinimized()

    def geometry(self):
        return self._studio.geometry()

    def show_panel(self):
        self._studio.present()

    def place(self): pass
    def hide(self): pass


def _bare() -> QWidget:
    """A place in a column for something with a look of its own."""
    w = QWidget()
    QVBoxLayout(w).setContentsMargins(0, 0, 0, 0)
    return w


class Column(QScrollArea):
    """One column: the cards stand at the top; taller than the window, it scrolls."""

    def __init__(self):
        super().__init__()
        css = F.Theme.css
        self.inner = QWidget()
        self.inner.setObjectName("stcol")
        self.v = QVBoxLayout(self.inner)
        self.v.setContentsMargins(0, EDGE, 0, EDGE)
        self.v.setSpacing(GAP)
        self.setWidget(self.inner)
        # the casting card and the cards stand here, out of the panel's body and of its second window:
        # their small keys take the clicks beside them here too
        F.ACCESS.Reach(self.inner)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet(
            "QScrollArea,QWidget#stcol,QWidget#qt_scrollarea_viewport{background:transparent;border:none}"
            "QScrollBar:vertical{width:6px;background:transparent;margin:10px 0}"
            f"QScrollBar::handle:vertical{{background:{css(F.T.fg_a(0.25))};border-radius:3px;min-height:40px}}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}"
            "QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent}")

    want = 0                                     # the cards' width; the scroll bar stands in the gap beside them

    def set_width(self, w: int):
        self.want = w
        self.setFixedWidth(w + GAP)
        self._gutter()

    def _gutter(self):
        self.v.setContentsMargins(0, EDGE, max(0, self.viewport().width() - self.want), EDGE)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._gutter()

    def put(self, parts: list):
        while self.v.count():
            self.v.takeAt(0)
        for w in parts:
            self.v.addWidget(w)
        self.v.addStretch(1)


class Frame(QFrame):
    """The remote's place: the panel's own body in the panel's own outline."""

    def __init__(self):
        super().__init__()
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(1, 1, 1, 1)

    resized = None

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.resized is not None:
            self.resized()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(F.T.fg_a(0.12), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), F.PANEL_R, F.PANEL_R)


# ---------------------------------------------------------------- the window

class Studio(QWidget):
    def __init__(self, panel):
        super().__init__(None, Qt.WindowType.Window)
        T = F.T
        self.panel, self.state = panel, panel.state
        self.setWindowTitle("FlingPort")
        self.setWindowIcon(F.tray_icon())
        pal = self.palette(); pal.setColor(self.backgroundRole(), T.bg); self.setPalette(pal)
        self.setAutoFillBackground(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        F.install_file_drop(self, self.state)
        self.stand = Stand(self)
        self._shape = None                       # the parts in the columns now
        self._focus: dict = {}                   # the panel's buttons that got the Tab key here
        self._kept: dict = {}                    # how the menu's row was built (fling_reflow)
        self._placed = False
        self.left_at = 0.0                       # when another window got the focus

        self.remote = Frame()
        self.cast = Part("Трансляция")
        self.menu = QFrame()
        self.menu.setObjectName("stmenu")
        self.menu.setStyleSheet(f"QFrame#stmenu{{background:{F.Theme.css(T.surface1)};border-radius:{F.CARD_R}px}}")
        self.menu_l = QVBoxLayout(self.menu); self.menu_l.setContentsMargins(0, 4, 0, 4); self.menu_l.setSpacing(0)
        self.apps = Part("Мини-приложения", flat=True)
        self.apps.v.setSpacing(6)
        self.hint, self.acts = _bare(), _bare()
        self.parts = {"tvs": Tvs(self), "scenes": Scenes(self), "menu": self.menu, "remote": self.remote,
                      "hint": self.hint, "cast": self.cast, "acts": self.acts, "queue": Queue(self), "recent": Recent(self), "apps": self.apps}
        self.root = QHBoxLayout(self)
        self.root.setContentsMargins(EDGE, 0, 0, 0)
        self.root.setSpacing(0)                  # the gap is the column's own (Column.set_width)
        self.cols = [Column() for _ in range(4)]
        for c in self.cols:
            self.root.addWidget(c)
        self.root.addStretch(1)
        self.remote.resized = self.stand_notice

        s = self.state
        for seq, fn in (("Shift+Left", lambda: panel._casting_only(lambda: s.seek(-F.SEEK))),
                        ("Shift+Right", lambda: panel._casting_only(lambda: s.seek(F.SEEK))),
                        ("Ctrl+Left", lambda: panel._casting_only(lambda: s.seek(-F.SEEK))),
                        ("Ctrl+Right", lambda: panel._casting_only(lambda: s.seek(F.SEEK))),
                        ("Ctrl+.", lambda: panel._not_typing(s.stop)), ("Ctrl+Q", QApplication.quit),
                        ("Ctrl+Shift+C", lambda: panel._not_typing(s.cast_tab)),
                        ("Ctrl+W", self.close)):
            QShortcut(QKeySequence(seq), self).activated.connect(fn)
        self._save_t = QTimer(self, singleShot=True, interval=500)
        self._save_t.timeout.connect(self._save)
        s.changed.connect(self.sync)             # after the panel's own sync: connected later

    # --- the panel's widgets: here, and back
    def take(self):
        p = self.panel
        if holds(p):
            return
        p._glide_end(now=True)
        if p._view is not None:
            p.close_view(animate=False)
        p.hide()
        if p.widgets.cards:
            p.widgets.stop_views()               # a web view belongs to the window it was made in
        p._side = "studio"                       # from here on the panel neither places nor sizes them
        self.hint.layout().addWidget(p.deck.top)
        self.cast.v.addWidget(p.b_cast)
        self.acts.layout().addWidget(p.deck.acts)
        self.apps.v.addWidget(p.widgets)
        self.apps.v.addWidget(p.deck.low)
        p.widgets.lay.setContentsMargins(0, 0, 0, 0)
        self.menu_l.addWidget(p.house)
        self.menu_l.addWidget(p.b_quick)
        p.house_sep.hide()
        p.b_cast.show()
        p._foot_move(False)                      # the last row is in the body again: it comes along
        body = p.scroll.takeWidget()
        body.setMinimumHeight(0); body.setMaximumHeight(16777215)
        body.layout().setContentsMargins(0, 0, 0, 0)
        self._filled = body.autoFillBackground()
        body.setAutoFillBackground(False)        # a scroll area switches it on for what stands in it
        self.remote.v.addWidget(body)
        body.show()
        for w in (p.widgets, p.grid_box, p.i_open):
            w.panel = self.stand
        p._order = None                          # the blocks without the casting card between them
        p.apply_layout(p.layout_now)
        p.notice.again()

    def give_back(self):
        """Another mode was chosen: everything returns to the panel and its second window."""
        p = self.panel
        if not holds(p):
            return
        self._save()
        self.hide()
        if p.widgets.cards:
            p.widgets.stop_views()
        for b, was in self._focus.items():
            try:
                b.setFocusPolicy(was)
            except RuntimeError:                 # a tile that is no more
                pass
        self._focus = {}
        for w in (p.widgets, p.grid_box, p.i_open):
            w.panel = p
        p.scroll.setWidget(p.body)
        p.body.setAutoFillBackground(self._filled)
        p.body.show()
        p.c_art.setFixedHeight(p.ART_H)
        RF.fit(p.b_quick.layout(), 10000, self._kept)
        # into the second window, as if it stood closed: the panel's own sync takes it from there,
        # also when this mode or this screen has no second window
        p.side.hold(p)
        p._side, p._shown, p._order = "closed", None, None
        p.apply_layout(p.layout_now)
        p.notice.again()

    # --- on the screen
    def present(self):
        self.take()
        first, self._placed = not self._placed, True
        self.panel.sync()
        if first:
            self._place()
        self.sync(True)
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()
        F.P.force_foreground(int(self.winId()))
        s = self.state
        s.warm_keys()
        s.refresh()
        if s.tv_field is not None:               # the TV waits for text already
            F.soon(self, 0, lambda: self.panel._tv_field(s.tv_field))

    def _place(self):
        """Where it was left, whole on a screen that is there; the first time in the middle."""
        F.fit_window(self, *SIZE, frac=0.92)
        size = (self.width(), self.height())
        got = self.state.conf.get("studio_window")
        scr = [(x, y, w, h - TITLE) for x, y, w, h in PIN._screens()]
        at = PIN.clamp_geometry(PIN.pin_conf({"pinned": got}), scr, size)
        self._least()
        if at is not None:
            x, y, w, h = at
            self.resize(w, h)
            self.move(x, y)
            if got.get("max") is True:
                self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)
        else:
            scr = QGuiApplication.screenAt(self.pos()) or QGuiApplication.primaryScreen()
            if scr is not None:
                c = scr.availableGeometry().center()
                self.move(c.x() - self.width() // 2, c.y() - self.height() // 2)

    def _save(self):
        if not self._placed or self.isMinimized():
            return
        got = self.state.conf.get("studio_window")
        if self.isMaximized():                   # what it goes back to is what was kept before
            now = {**(got if isinstance(got, dict) else {}), "max": True}
        else:                                    # the place is the frame's, as move() takes it: by the client's
            now = {"x": self.x(), "y": self.y(), "w": self.width(), "h": self.height()}    # it crept down at each start
        if self.state.conf.get("studio_window") != now:
            self.state.conf["studio_window"] = now
            F.save_conf(self.state.conf)

    def _least(self):
        """The least it can be: one column, and never more than this screen has."""
        scr = self.screen() or QGuiApplication.primaryScreen()
        av = scr.availableGeometry() if scr else None
        w = least_width(self.panel.body_w + 2)
        self.setMinimumSize(min(w, av.width()) if av else w, min(MIN_H, av.height() - 40) if av else MIN_H)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.arrange()
        if self.isVisible():
            self._save_t.start()

    def moveEvent(self, e):
        super().moveEvent(e)
        if self.isVisible():
            self._save_t.start()

    def showEvent(self, e):
        QApplication.instance().installEventFilter(self)
        super().showEvent(e)
        self.state.tva.opened()
        self.panel._widgets_show(self.panel._w_want)

    def hideEvent(self, e):
        super().hideEvent(e)
        QApplication.instance().removeEventFilter(self)
        WD.cancel_active()
        self._save_t.stop()
        self.panel._picker_toggle(False)
        self.parts["tvs"].spin.set_running(False)
        self.state.stop_scan()                   # nobody is looking at the results any more
        self.panel.widgets._eval()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            self.left_at = time.monotonic()
        if e.type() == QEvent.Type.WindowStateChange and holds(self.panel):
            self.panel._widgets_show(self.panel._w_want)       # minimized: the mini apps rest
            if not self.isMinimized() and self.isVisible():
                self.sync()

    def closeEvent(self, e):
        self._save()
        if self.panel.tray_missing():            # no tray to bring it back: closed is quit, like the panel's Esc
            QApplication.quit()
        super().closeEvent(e)

    # --- what it shows
    def sync(self, force=False):
        if not force and (not shown(self.panel) or not holds(self.panel)):
            return
        p = self.panel
        self.cast.setVisible(not (p.casting.isHidden() and p.idle.isHidden()))
        self.hint.setVisible(not p.deck.top.isHidden())
        self.acts.setVisible(not p.deck.acts.isHidden())
        self.apps.setVisible(self._has_apps() or not p.deck.low.isHidden())
        for part in ("tvs", "scenes", "queue", "recent"):
            self.parts[part].sync()
        self._least()
        self.arrange()
        self._tab_stops()

    def arrange(self):
        if not holds(self.panel):
            return
        p = self.panel
        plan = columns(self.width(), p.body_w + 2, self._has_apps())
        if plan["cols"] != self._shape:
            self._shape = plan["cols"]
            for i, c in enumerate(self.cols):
                names = plan["cols"][i] if i < len(plan["cols"]) else []
                c.put([self.parts[n] for n in names])
                c.setVisible(bool(names))
        for c, w in zip(self.cols, plan["w"]):
            c.set_width(w)
        self.root.setContentsMargins(plan["left"], 0, 0, self.root.contentsMargins().bottom())
        self.stand_notice()
        # "Settings" and the theme's button: one under another where the words are long
        RF.F = F
        RF.fit(p.b_quick.layout(), plan["w"][next(i for i, n in enumerate(plan["cols"]) if "menu" in n)], self._kept)
        play = next(w for w, names in zip(plan["w"], plan["cols"]) if "cast" in names)
        art = max(ART[0], min(ART[1], (play - 36) * 9 // 16, self.height() // 2))
        if p.c_art.minimumHeight() != art:
            p.c_art.setFixedHeight(art)

    def stand_notice(self):
        """The message under the remote; without room there along the lower edge, and the columns end above it.
        The cards stand at the top of their columns, so nothing is covered and nothing moves."""
        bar, m, low = self.panel.notice, self.root.contentsMargins(), 0
        if self._shape and bar.parent() is self and not bar.isHidden():
            i = next(i for i, names in enumerate(self._shape) if "remote" in names)
            x = m.left() + sum(c.width() for c in self.cols[:i]) + (self.cols[i].want - bar.width()) // 2
            y, last = EDGE + self.remote.height() + GAP, self.height() - bar.height() - EDGE
            if self._shape[i] != ["remote"] or y > last:
                y, low = last, bar.height() + EDGE + GAP
            bar.move(x, y)
            bar.raise_()
        if low != m.bottom():
            self.root.setContentsMargins(m.left(), 0, 0, low)

    def add_tv(self):
        """"+": the TV chooser over this window, at its address field."""
        self.panel._picker_toggle(True, self, search=False)
        self.panel._devices.show_add(True)

    def _has_apps(self) -> bool:
        return not self.panel.widgets.isHidden()

    # --- the keyboard: the remote, as in the panel; Tab goes round everything else
    def _tab_stops(self):
        """The panel leaves the whole keyboard to the TV. This window has buttons beside the remote too:
        Tab reaches them, and all of the remote but its keys (the keyboard itself is those)."""
        p = self.panel
        for box in (p.body, p.b_cast, p.house, p.b_quick, p.widgets, p.deck.top, p.deck.acts, p.deck.low):
            for b in box.findChildren(QAbstractButton):
                if b not in self._focus and b.focusPolicy() == Qt.FocusPolicy.NoFocus and not p.modes.stack.isAncestorOf(b):
                    self._focus[b] = b.focusPolicy()
                    b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        if len(self._focus) > 300:               # tiles come and go: forget those that went
            self._focus = {b: was for b, was in self._focus.items() if not sip.isdeleted(b)}

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Type.KeyPress and self.isActiveWindow():
            fw = QApplication.focusWidget()
            if (fw is None or fw is self or self.isAncestorOf(fw)) and QApplication.activePopupWidget() is None:
                return self._key(e, fw)
        return super().eventFilter(obj, e)

    def _key(self, e, fw) -> bool:
        p, K, k = self.panel, Qt.Key, e.key()
        if k in (K.Key_Tab, K.Key_Backtab):
            return False
        if k == K.Key_Escape:                    # out of the field or the button, back to the remote; never closes
            if WD.cancel_active():
                return True
            F.ACCESS.WK.leave_field()            # a mini app's own field
            if p.type_edit.isVisible():
                p._hide_type()
            self.setFocus(Qt.FocusReason.OtherFocusReason)
            return True
        if isinstance(fw, QLineEdit):
            if fw is p.type_edit and k in (K.Key_Up, K.Key_Down) and self.state.tv_types_live():
                self.state.tv_key(19 if k == K.Key_Up else 20)   # the TV's suggestions and keys
                return True
            return False
        if isinstance(fw, QAbstractSlider):
            return False
        if isinstance(fw, QAbstractButton):      # reached with Tab: Enter and Space press it
            if k in (K.Key_Return, K.Key_Enter):
                if not e.isAutoRepeat():
                    fw.click()
                return True
            if k in (K.Key_Space, K.Key_Delete):
                return False
            if k in (K.Key_Up, K.Key_Down) and isinstance(fw, (Row, D.TvRow)):
                self._step(fw, -1 if k == K.Key_Up else 1)
                return True
        if k == K.Key_F1:
            p._kb_help(not p.kb_help.isVisibleTo(p.body))
            return True
        if p._handle_key(e):
            p._flash(F._REMOTE_BY_QT.get(k) or F._REMOTE_BY_TEXT.get((e.text() or "").lower()))
            return True
        return False

    @staticmethod
    def _step(row, d: int):
        """Up and Down inside a list."""
        rows = [w for w in row.parentWidget().findChildren(type(row)) if w.isVisible()]
        rows.sort(key=lambda w: w.y())
        i = rows.index(row) + d
        if 0 <= i < len(rows):
            rows[i].setFocus(Qt.FocusReason.TabFocusReason)

    def wheelEvent(self, e):
        """Over the remote the wheel moves the TV's menus, as in the panel; elsewhere it scrolls."""
        at = self.remote.mapFromGlobal(QPointF(e.globalPosition()).toPoint())
        if self.remote.rect().contains(at):
            self.panel.wheelEvent(e)
        else:
            super().wheelEvent(e)
