# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The compact view (fling.json "compact"): what plays or the browser's tab, one row of icon keys,
the volume and one line with the TV, LIVE, the menu and the way back to the full view. The volume,
the pairing rows and the errors are the panel's own; this module holds only what the full view
hasn't got: the card, the row of keys and the tools at the end of the footer."""
from __future__ import annotations

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QHBoxLayout, QToolButton, QVBoxLayout, QWidget

F = None          # the fling_app module (bind)

W = {"s": 260, "m": 280, "l": 340}            # its own width, by the size of the keys
SCALE = {"s": 0.9, "m": 1.0, "l": 1.25}
ART = {"s": 84, "m": 96, "l": 96}             # the cover's width beside the title
ART_H = 54
SITE_W = 110                                  # the longest a site's name gets beside "can be cast"
KEY, KEY_PLAY, KEY_MIN = 28, 36, 24           # a key, Pause, and the smallest a key gets
KEY_CROWD, PLAY_CROWD = 26, 34                # the same with previous / next in the row
GAP, GAP_PLAY = 4, 6                          # inside a group; on both sides of Pause
GAP_WIDE = 8                                  # between the wide keys (nothing plays)

EN = [
    ("Вкладку на ТВ", "Tab to TV"),
    ("Ссылку на ТВ", "Link to TV"),
    ("Обновить, что играет", "Refresh what's playing"),
    ("ТВ не сообщает, что играет", "No details from the TV"),
    ("Связать с YouTube", "Link YouTube"),
    ("Переключиться на «{b}»", "Switch to “{b}”"),
    ("Нужно расширение браузера", "Browser extension needed"),
    ("Нужно расширение", "Extension needed"),
]


def bind(mod) -> None:
    global F
    if F is not None:
        return
    F = mod
    have = {ru for ru, _ in mod.EN_PHRASES}
    mod.EN_PHRASES.extend(p for p in EN if p[0] not in have)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


def on(state) -> bool:
    """The compact view is on the screen. The first setup (no catt) keeps the full panel."""
    return bool(state.conf.get("compact")) and state.panel != "setup"


def named(b, tip: str, name: str = ""):
    """A key without a word: its name in the tooltip and for a screen reader."""
    b.setToolTip(tip)
    b.setAccessibleName(F.tr(name or tip.split("  (")[0]))
    return b


class Keys(QWidget):
    """The row of keys. Something plays: Back, Home | rewind, Pause, forward | Stop, Power, with
    Pause in the middle of the window and the groups well apart. A YouTube queue adds previous and
    next: eight keys spread evenly, Stop moves to the menu. Nothing plays: Back, Home and Power
    fill the row, as wide as the volume keys under them."""

    def __init__(self, panel):
        super().__init__()
        s, K = panel.state, F.KEY
        key = lambda n: (lambda: s.tv_key(K[n]))
        mk = lambda g, tip, fn, acc=False: named(F.KeyButton(g, size=KEY, accented=acc, on=fn), tip)
        self.back = mk("back", "Назад  (Backspace / Delete)", key("back"))
        self.home = mk("home", "Домой  (Home / H)", key("home"))
        self.prev = mk("prev", "Предыдущее видео", s.yt_prev)
        self.rew = mk("rew", f"Назад {F.SEEK} с  (←)", lambda: s.seek(-F.SEEK))
        self.play = mk("pause", "Пауза / Играть  (Пробел)", s.toggle_play, True)
        self.fwd = mk("fwd", f"Вперёд {F.SEEK} с  (→)", lambda: s.seek(F.SEEK))
        self.next = mk("next", "Следующее видео", s.yt_next)
        self.stop = mk("stop", "Остановить трансляцию  (Ctrl+.)", s.stop)
        self.power = named(F.PowerKey(KEY, on=key("power")), "Питание")
        self.all = (self.back, self.home, self.prev, self.rew, self.play, self.fwd, self.next, self.stop, self.power)
        for b in self.all:
            b.setParent(self)
        self.k, self.wide, self.crowd = 1.0, False, False
        self._playing = None

    def sync(self, plays: bool, remote: bool, queue: bool, playing: bool, k: float):
        """`plays`: a card with something playing; `remote`: the TV takes keys; `queue`: previous /
        next work; `playing`: not paused."""
        self.k, self.wide, self.crowd = k, not plays, plays and remote and queue
        show = {self.back: remote, self.home: remote, self.power: remote,
                self.prev: plays and queue, self.next: plays and queue,
                self.rew: plays, self.play: plays, self.fwd: plays, self.stop: plays and not self.crowd}
        for b, want in show.items():
            b.setVisible(want)
        if playing is not self._playing:
            self._playing = playing
            self.play.setIcon(F.glyph("pause" if playing else "play", 16, F.T.accent, 2.0))
        self.setVisible(plays or remote)
        self.setFixedHeight(self._size(self.play) if plays else round(30 * k))
        self.arrange()

    def _size(self, b) -> int:
        a, z = (PLAY_CROWD, KEY_CROWD) if self.crowd else (KEY_PLAY, KEY)
        return max(KEY_MIN, round((a if b is self.play else z) * self.k))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.arrange()

    def _put(self, b, x, w, h):
        b.setFixedSize(w, h)
        i = min(18, int(h * .5)) if self.wide else int(h * .5)
        b.setIconSize(QSize(i, i))
        b.move(x, (self.height() - h) // 2)

    def arrange(self):
        w = self.width()
        row = [b for b in self.all if not b.isHidden()]
        if self.wide:                                       # three equal keys, their edges the row's
            n = len(row)
            for i, b in enumerate(row):
                a = round(i * (w + GAP_WIDE) / n)
                self._put(b, a, round((i + 1) * (w + GAP_WIDE) / n) - GAP_WIDE - a, self.height())
            return
        size = {b: self._size(b) for b in row}
        if self.crowd:                                      # eight keys: the free space shared out evenly
            free, x = w - sum(size.values()), 0
            for i, b in enumerate(row):
                self._put(b, x + round(free * i / (len(row) - 1)), size[b], size[b])
                x += size[b]
            return
        g, gp = round(GAP * self.k), round(GAP_PLAY * self.k)
        x = (w - size[self.play]) // 2
        self._put(self.play, x, size[self.play], size[self.play])
        l, r = x - gp, x + size[self.play] + gp
        for b in (self.rew, self.prev):
            if b in size:
                self._put(b, l - size[b], size[b], size[b]); l -= size[b] + g
        for b in (self.fwd, self.next):
            if b in size:
                self._put(b, r, size[b], size[b]); r += size[b] + g
        x = 0
        for b in (self.back, self.home):
            if b in size:
                self._put(b, x, size[b], size[b]); x += size[b] + g
        x = w
        for b in (self.power, self.stop):
            if b in size:
                self._put(b, x - size[b], size[b], size[b]); x -= size[b] + g


class Mini(QWidget):
    """The compact view's top: the card of what plays or of the browser's tab, and the keys."""

    def __init__(self, panel):
        super().__init__()
        self.panel, self.state = panel, panel.state
        T, bold = F.T, QFont.Weight.DemiBold
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)

        self.cast = QWidget()                               # what plays
        h = QHBoxLayout(self.cast); h.setContentsMargins(F.EDGE_KEY, F.EDGE_KEY, F.EDGE_KEY, 0); h.setSpacing(10)
        self.art = F.Artwork(ART_H)
        h.addWidget(self.art)
        c = QVBoxLayout(); c.setContentsMargins(0, 1, 0, 1); c.setSpacing(2)
        self.title = F.ClampLabel(12.5, weight=bold)
        self.host = F.ClampLabel(11, T.fg_a(0.6))
        self.prog = F.SlimProgress()
        self.rem = F.label("", 11, T.fg_a(0.6)); self.rem.setFont(F.font(11, mono=True))
        self.time = QWidget()
        tl = QHBoxLayout(self.time); tl.setContentsMargins(0, 0, 0, 0); tl.setSpacing(7)
        tl.addWidget(self.prog, 1); tl.addWidget(self.rem)
        c.addWidget(self.title); c.addWidget(self.host); c.addStretch(1); c.addWidget(self.time)
        h.addLayout(c, 1)
        v.addWidget(self.cast)

        self.idle = QWidget()                               # the browser's tab, a copied link; no TV: choose one
        il = QVBoxLayout(self.idle); il.setContentsMargins(0, 10, 0, 0); il.setSpacing(8)
        self.tab = QWidget()
        h = QHBoxLayout(self.tab)
        h.setContentsMargins(F.EDGE_TEXT, 0, F.EDGE_TEXT - (F.ICON_BTN - F.ICON_PX) // 2, 0); h.setSpacing(6)
        c = QVBoxLayout(); c.setSpacing(2)
        self.page = F.ClampLabel(12.5, weight=bold)         # a page's title: never translated
        self.note = F.OneLine(12.5, T.fg, bold)             # the program's own words in its place
        self.site = F.plain(F.label("", 11, T.fg_a(0.6)))
        self.can = F.label("", 11, T.green)
        sl = QHBoxLayout(); sl.setContentsMargins(0, 0, 0, 0); sl.setSpacing(0)
        self.why = F.OneLine(11, T.fg_a(0.7))
        sl.addWidget(self.site); sl.addWidget(self.can); sl.addWidget(self.why, 1); sl.addStretch(1)
        self.sub = QWidget(); self.sub.setLayout(sl)
        c.addWidget(self.page); c.addWidget(self.note); c.addWidget(self.sub)
        h.addLayout(c, 1)
        self.hide_tabs = F.IconBtn("close", "Скрыть отправку вкладок. Вернуть: Настройки → Основные", panel._hide_tabs)
        self.hide_tabs.setAccessibleName(F.tr("Скрыть отправку вкладок. Вернуть: Настройки → Основные").split(".")[0])
        h.addWidget(self.hide_tabs, 0, Qt.AlignmentFlag.AlignTop)
        il.addWidget(self.tab)
        self.acts = QWidget()
        h = QHBoxLayout(self.acts); h.setContentsMargins(F.EDGE_KEY, 0, F.EDGE_KEY, 0); h.setSpacing(GAP_WIDE)

        def word(g, text, fn, acc=False):
            b = F.Pill(g, " " + text, fn)
            b.setFont(F.font(12, bold))
            b.set_accent(acc)
            h.addWidget(b, 1)
            return b
        self.pick = word("tv", "Выбрать ТВ", lambda: panel._picker_toggle(), True)
        self.pick.setText(" Select TV" if F.LANG != "ru" else " Выбрать ТВ")
        self.ext = word("apps", "Установить", lambda: F.install_extension(panel, panel.state), True)
        self.ext.setToolTip("Установить расширение…")
        self.send = word("play_on_tv", "Вкладку на ТВ", panel.state.cast_tab, True)
        self.link = word("clipboard", "Ссылку на ТВ", panel.state.cast_clipboard)
        self.link.setToolTip("Отправить скопированную ссылку")
        self.name_send(F.SHORTCUT_LABEL)
        il.addWidget(self.acts)
        v.addWidget(self.idle)

        self.keys = Keys(panel)
        self.keys_box = F.padded(self.keys, F.EDGE_KEY, 10, F.EDGE_KEY, 0)
        v.addWidget(self.keys_box)
        self.tools = Tools(panel)
        self.hide(); self.tools.hide()

    def name_send(self, shortcut: str | None):
        """The key that sends the browser's tab, in its tooltip."""
        self.send.setToolTip("Отправить эту вкладку" + (f"  ({shortcut})" if shortcut else ""))

    def sync(self):
        """Only while the compact view is on the screen (Panel.sync)."""
        s, p = self.state, self.panel
        size = p.layout_now["keys"]
        k = SCALE[size]
        cast_on = "cast" not in p.layout_now["hidden"]
        plays = s.panel == "casting" and cast_on
        self.art.setFixedWidth(ART[size])
        if plays:
            self._sync_cast()
        elif cast_on:
            self._sync_idle(k)
        self.cast.setVisible(plays)
        self.idle.setVisible(cast_on and not plays)
        self.keys.sync(plays, p._vol_on, bool(s.yt_live), s.is_playing, k)
        self.keys_box.setVisible(plays or p._vol_on)

    def _sync_cast(self):
        s, st = self.state, self.state.status
        if s.cast_stuck:                                    # an old session: its cover and title are not what plays
            self.art.set_url(None)
            self.title.setText(F.tr(f"{F.app_name(s.tv_app) or st.get('app') or 'YouTube'} на ТВ"))
            self.host.setText(F.tr("ТВ не сообщает, что играет"))
        else:
            self.art.set_url(F.cover_url(st))
            self.title.setText(st.get("title") or F.tr("Воспроизводится"))
            self.host.setText(st.get("subtitle") or st.get("app") or "")
        self.time.setVisible(not s.cast_stuck and bool(st.get("duration")) and st.get("elapsed") is not None)
        self.prog.set_value(s.progress)
        self.rem.setText(s.remaining_label)

    def _sync_idle(self, k):
        s, T = self.state, F.T
        tabs = not s.conf.get("hide_tabs")
        url = s.tab["url"] if s.tab else None
        no_ext = tabs and not s.tab and not s.conf.get("ext_seen") and not F.P.IS_MAC
        reason = F.classify(url)[1]
        kind = F.classify(url)[0]
        tv = bool(s.device)
        if not tv:
            self.note.setText("Ищу устройства…" if s.scanning else "ТВ не выбран")
        elif no_ext:
            self.note.setText("Нужно расширение FlingPort в браузере", ("Нужно расширение браузера", "Нужно расширение"))
        else:
            self.page.setText((s.tab or {}).get("title") or url or "")
        self.page.setVisible(tv and bool(s.tab))
        self.note.setVisible(not tv or no_ext)
        self.sub.setVisible(tv and bool(s.tab))
        self.hide_tabs.setVisible(tv)
        self.tab.setVisible(not tv or tabs and (bool(s.tab) or no_ext))
        host = F.host_of(url)
        F.set_verbatim(self.site, self.site.fontMetrics().elidedText(host, Qt.TextElideMode.ElideRight, SITE_W) + " · ")
        F.set_tip_verbatim(self.site, host)
        self.site.setVisible(bool(host))
        self.can.setText("можно попробовать" if kind == "maybe" else "можно отправить")
        # The bright status dot colour is too pale for small text on a light panel.
        ready = T.green if T.dark else T.green.darker(205)
        ink = T.fg_a(0.7) if kind == "maybe" else ready
        self.can.setStyleSheet(f"color:{F.Theme.css(ink)};background:transparent")
        self.can.setVisible(reason is None)
        self.why.setText(reason or "")
        self.why.setVisible(reason is not None)
        self.pick.setVisible(not tv)
        self.ext.setVisible(tv and no_ext)
        self.send.setVisible(tv and tabs and bool(s.tab))
        self.send.setEnabled(reason is None and not s.cast_in_flight)
        self.send.setText(" " + F.tr("Отправляю…" if s.cast_in_flight else "Вкладку на ТВ"))
        self.link.setVisible(tv)
        for b in (self.pick, self.ext, self.send, self.link):
            b.setFixedHeight(round(28 * k))

    def fill_menu(self, m):
        """On top of the menu: what the row and the card have no room for, only where it works."""
        s = self.state
        if s.panel != "casting":
            return
        if self.keys.stop.isHidden():
            m.addAction(F.tr("Остановить трансляцию"), s.stop)
        if not s.conf.get("hide_tabs") and s.tab and F.classify(s.tab["url"])[1] is None and not s.cast_in_flight:
            m.addAction(F.tr("Отправить эту вкладку"), s.cast_tab)
        m.addAction(F.tr("Обновить, что играет"), self.panel._refresh_now)
        m.addSeparator()


class Tools(QWidget):
    """The end of the compact view's footer: LIVE, the menu, the full view."""

    def __init__(self, panel):
        super().__init__()
        T = F.T
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(2)
        self.live = self._flat(" LIVE", panel.go_live)
        self.live.setIcon(F.glyph("dot", 8, T.red)); self.live.setIconSize(QSize(9, 9))
        self.live.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        named(self.live, "Экран ТВ вживую, управление мышью", "LIVE")
        self.menu = self._flat(F.tr("Меню") + " ▾", lambda: panel.corner.open_menu(self.menu))
        self.full = self._flat("", panel.toggle_compact)
        self.full.setIcon(F.glyph("expand", 16, T.fg_a(0.8))); self.full.setIconSize(QSize(16, 16))
        self.full.setFixedWidth(28)
        named(self.full, "Полный вид")
        for b in (self.live, self.menu, self.full):
            h.addWidget(b)

    def _flat(self, text, fn):
        b = QToolButton()
        b.setText(text)
        b.setFont(F.font(12))
        b.setFixedHeight(26)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setStyleSheet("QToolButton{border:none;border-radius:6px;padding:0 4px;"
                        f"color:{F.Theme.css(F.T.fg_a(0.8))};background:transparent}}")
        F.Wash(b, F.T.acc_a(0.2), 6)
        b.clicked.connect(lambda: fn())
        return b
