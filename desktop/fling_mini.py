# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The compact view (fling.json "compact"): what plays or the browser's tab, one row of icon keys,
the volume and one line with the TV, LIVE, the menu and the way back to the full view. The volume,
the pairing rows and the errors are the panel's own; this module holds only what the full view
hasn't got: the card, the row of keys and the tools at the end of the footer."""
from __future__ import annotations

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFont, QFontMetrics
from PyQt6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

F = None          # the fling_app module (bind)

W = {"s": 260, "m": 280, "l": 340}            # its own width, by the size of the keys
SCALE = {"s": 0.9, "m": 1.0, "l": 1.25}
ART = {"s": 84, "m": 96, "l": 96}             # the cover's width beside the title
ART_H = 54
SITE_W = 110                                  # the longest a site's name gets beside "can be cast"
KEY, KEY_PLAY, KEY_MIN = 28, 36, 24           # a key, Pause, and the smallest a key gets
KEY_CROWD, PLAY_CROWD = 26, 34                # the same with previous / next in the row
GAP, GAP_PLAY = 4, 5                          # inside a group; on both sides of Pause
GAP_WIDE = 8                                  # between the wide keys (nothing plays)
GAP_POWER = 10                                # Power and the key before it: not pressed instead of Stop or Next

EN = [
    ("Вкладку на ТВ", "Tab to TV"),
    ("Ссылку на ТВ", "Link to TV"),
    ("Обновить, что играет", "Refresh what's playing"),
    ("ТВ не сообщает, что играет", "No details from the TV"),
    ("Связать с YouTube", "Link YouTube"),
    ("Переключиться на «{b}»", "Switch to “{b}”"),
    ("Файл на ТВ", "File to TV"),
    ("Выбрать видео, музыку или фото", "Choose videos, music or photos"),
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
    fill the row with their words, as wide as the volume keys under them."""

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
        for b, word in ((self.back, "Назад"), (self.home, "Домой"), (self.power, "Питание")):
            b.word = F.tr(word)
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

    @staticmethod
    def _say(b, f):
        """The key's word beside its icon in the font `f`, or the icon alone."""
        b.worded = f is not None
        b.setText(b.word if f else "")
        if f:
            b.setFont(f)
            b.setIconSize(QSize(15, 15))
        b.update()

    def arrange(self):
        w = self.width()
        row = [b for b in self.all if not b.isHidden()]
        if not row:                                         # a TV not paired yet
            return
        if self.wide:                                       # three keys, equal if their words let them, their edges the row's
            n, h = len(row), self.height()
            f = F.font(max(11, h * .37), QFont.Weight.DemiBold)
            keys = w - GAP_WIDE * (n - 1)
            for edges in (10, 4):
                need = [QFontMetrics(f).horizontalAdvance(b.word) + 15 + round(h * .2) + edges for b in row]   # icon, gap, edges
                words = sum(need) <= keys
                if words:
                    break
            if words and max(need) > keys // n:             # a long word: its key is wider than the others
                size = [x + (keys - sum(need)) / n for x in need]
            else:
                size = [keys / n] * n
            for i, b in enumerate(row):
                a = round(sum(size[:i]) + i * GAP_WIDE)
                self._put(b, a, round(sum(size[:i + 1]) + i * GAP_WIDE) - a, h)
                self._say(b, f if words else None)
            return
        for b in row:
            self._say(b, None)
        size = {b: self._size(b) for b in row}
        if self.crowd:                                      # eight keys: the free space shared out evenly
            free, x = w - sum(size.values()) - GAP_POWER // 2, 0
            for i, b in enumerate(row):
                off = GAP_POWER // 2 if b is self.power else 0
                self._put(b, x + off + round(free * i / (len(row) - 1)), size[b], size[b])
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
                self._put(b, x - size[b], size[b], size[b]); x -= size[b] + round(GAP_POWER * self.k)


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
        self.site = F.plain(F.label("", 11, T.fg_a(0.6)))
        self.can = F.label("", 11, T.green)
        sl = QHBoxLayout(); sl.setContentsMargins(0, 0, 0, 0); sl.setSpacing(0)
        self.why = F.OneLine(11, T.fg_a(0.7))
        sl.addWidget(self.site); sl.addWidget(self.can); sl.addWidget(self.why, 1); sl.addStretch(1)
        self.sub = QWidget(); self.sub.setLayout(sl)
        c.addWidget(self.page); c.addWidget(self.sub)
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
        self.pick = word("tv", "Найти ТВ", lambda: panel._picker_toggle(), True)
        self.pick.setText(" Find a TV" if F.LANG != "ru" else " Найти ТВ")
        self.file = word("folder", "Файл на ТВ", self._pick_file, True)      # no page to send
        self.file.setToolTip("Выбрать видео, музыку или фото")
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

    def _pick_file(self):
        self.panel.hide()                                   # a popup: the file dialog would close it anyway
        self.state.media.play_files_dialog()

    def name_send(self, shortcut: str | None):
        """The key that sends the browser's tab, in its tooltip."""
        self.send.setToolTip("Отправить эту вкладку" + (f"  ({shortcut})" if shortcut else ""))

    def sync(self, strip=False):
        """Only while the compact view is on the screen (Panel.sync), or, `strip`, in the full view of a TV
        without a remote: what plays with its own keys."""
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
        self.keys.sync(plays, p._vol_on and not strip, bool(s.yt_live), s.is_playing, k)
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
        reason = F.classify(url)[1]
        kind = F.classify(url)[0]
        tv = bool(s.device)
        # With no TV the footer already reports the search, right below the chooser.
        self.page.setText((s.tab or {}).get("title") or url or "")
        self.page.setVisible(tv and bool(s.tab))
        self.sub.setVisible(tv and bool(s.tab))
        self.hide_tabs.setVisible(tv)
        self.tab.setVisible(tv and tabs and bool(s.tab))
        host = F.host_of(url)
        F.set_verbatim(self.site, self.site.fontMetrics().elidedText(host, Qt.TextElideMode.ElideRight, SITE_W) + " · ")
        F.set_tip_verbatim(self.site, host)
        self.site.setVisible(bool(host))
        self.can.setText("можно попробовать" if kind == "maybe" else "можно отправить")
        ink = T.fg_a(0.7) if kind == "maybe" else T.green
        self.can.setStyleSheet(f"color:{F.Theme.css(ink)};background:transparent")
        self.can.setVisible(reason is None)
        self.why.setText(reason or "")
        self.why.setVisible(reason is not None)
        self.pick.setVisible(not tv)
        takes = not F.SV.is_sv(s.device) or s.sv.no_link("direct") is None      # some TVs play no files
        self.file.setVisible(tv and takes and not (tabs and s.tab))
        self.send.setVisible(tv and tabs and bool(s.tab))
        self.send.setEnabled(reason is None and not s.cast_in_flight)
        self.send.setText(" " + F.tr("Отправляю…" if s.cast_in_flight else "Вкладку на ТВ"))
        self.link.setVisible(tv)
        for b in (self.pick, self.file, self.send, self.link):
            b.setFixedHeight(round(28 * k))
        shown = [b for b in (self.pick, self.file, self.send, self.link) if not b.isHidden()]
        room = self.panel.body_w - 2 * F.EDGE_KEY - GAP_WIDE * (len(shown) - 1)
        # two long words: by their length, then closer to the edges of their keys, then a little smaller
        for px, pad, lead in ((12, 10, " "), (12, 6, " "), (11, 6, " "), (11, 4, "")):
            f = F.font(px, QFont.Weight.DemiBold)
            words = [lead + b.text().strip() for b in shown]
            need = [QFontMetrics(f).horizontalAdvance(w) + 15 + 4 + 2 * pad for w in words]     # icon, gap, edges
            if sum(need) <= room:
                break
        even = max(need, default=0) <= room / max(1, len(shown))
        for b, n, w in zip(shown, need, words):
            b.setFont(f)
            b.setText(w)
            b.set_pad(f"padding:0 {pad}px;")
            b.setMinimumWidth(min(n, room))
            self.acts.layout().setStretchFactor(b, 1 if even else n)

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
    """The end of the compact view's footer: LIVE, the menu, the full view, each with its word."""

    def __init__(self, panel):
        super().__init__()
        T = F.T
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(2)
        self.live = F.FootBtn("dot", "LIVE", "Экран ТВ вживую, управление мышью", panel.go_live, px=11, color=T.red_dot)
        self.menu = F.FootBtn("grip", F.tr("Меню"), on=lambda: panel.corner.open_menu(self.menu))
        self.full = F.FootBtn("expand", F.tr("Полный вид"), on=panel.toggle_compact)
        for b in (self.live, self.menu, self.full):
            h.addWidget(b)
