# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""What the second window (fling_side) and Studio say and offer beside the casting card and the mini apps:

  `top`   why nothing can be done yet and the way on (one hint, however many parts are empty for that
          reason) and the file on its way to the TV;
  `acts`  "Actions": up to four commands this TV has and the remote beside doesn't show;
  `low`   what was taken off can be put back, then Add · Set up · More.

fling.json "deck_actions": the person's own list, in its order; absent: FlingPort's choice (DEFAULT).
An empty list is a choice too and stays empty. The list is one for every TV: a TV that lacks a command
only doesn't show it (fling_caps).

One key once: a FlingPort card that only repeats the panel (`beside`, `repeats`), whatever page of the remote
is open, isn't there, runs no page and isn't offered; it stays in the person's set."""
from __future__ import annotations

import os
import re
import time

from PyQt6 import sip
from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QMenu, QSizePolicy, QVBoxLayout, QWidget

import fling_caps as CAPS
import fling_cardgroups as G
import fling_smallfit as SMALL
import fling_tiles as TL
import fling_tvapps as TAPPS

F = None          # the fling_app module (bind)

MOST = 4                       # actions side by side with the remote
WAIT_S = 15                    # a TV that is being asked: then the ways on instead of "Checking…"
EDGE = 10
NOW, SLEEP = "MMM-FlingPortNow", "MMM-FlingPortSleep"
# FlingPort's own cards that do something without a TV
ALONE = frozenset({"MMM-FlingPortBreak", "MMM-FlingPortClimate"})
ABOUT, BROWSER = "MMM-FlingPortAbout", "MMM-FlingPortBrowser"
_SPEAKER = re.compile(r"chromecast audio|google home(?! hub)|home mini|nest (mini|audio)|speaker|soundbar", re.I)
CODES = ("vizio", "bravia", "vidaa")       # let in by a code or a key typed in "Connection…"

EN = [
    ("Выберите телевизор, чтобы увидеть действия", "Choose a TV to see what it can do"),
    ("Уже есть в пульте: {n}", "Already on the remote: {n}"),
    ("Найти ТВ", "Find a TV"), ("Сменить ТВ", "Switch TV"), ("Подключить", "Connect"),
    ("Проверить подключение", "Check connection"), ("{tv}: нет ответа", "{tv}: no answer"),
    ("Нажмите «Подключить»: на ТВ появится код, введите его в пульте рядом.",
     "Press “Connect”: the TV shows a code, enter it in the remote next to this window."),
    ("Нажмите «Подключить» и подтвердите на экране ТВ.", "Press “Connect” and confirm on the TV screen."),
    ("Этому ТВ нужен код или ключ: «Подключить» покажет, где его взять.",
     "This TV needs a code or a key: “Connect” shows where to get it."),
    ("Этот ТВ показывает только экран компьютера.", "This TV only mirrors the computer's screen."),
    ("Код с экрана ТВ введите в пульте рядом.", "Enter the code from the TV in the remote next to this window."),
    ("Приложения ТВ", "TV apps"), ("Настройки ТВ", "TV settings"),
    ("Выключить ТВ через", "Turn the TV off in"),
    ("Для этого ТВ нет дополнительных действий.", "There are no extra actions for this TV."),
    ("Вернуть набор", "Bring the set back"),
    ("Вернётся", "What comes back"), ("Вернуть", "Bring back"), ("Действия", "Actions"),
    ("Настроить", "Set up"), ("Настроить мини-приложения…", "Set up mini apps…"),
    ("Мест больше нет: уберите одно действие", "No room left: take one action off"),
    ("Отправлено на ТВ", "Sent to the TV"), ("Эта команда сейчас недоступна на ТВ.", "The TV can't do this right now."),
]


def bind(mod) -> None:
    global F
    if F is not None:
        return
    F = mod
    have = {ru for ru, _ in mod.EN_PHRASES}
    mod.EN_PHRASES.extend(p for p in EN if p[0] not in have)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


def gone(w) -> bool:
    """The panel is made anew for another look or language: what still comes late from the last one finds it deleted."""
    return isinstance(w, sip.wrapper) and sip.isdeleted(w)


# ---------------------------------------------------------------- the actions

def _yes(op):
    return lambda s: CAPS.state(s, op) == "yes"


# id → (icon, name, is it there on the chosen TV)
ACTIONS = {
    "source": ("login", "Источник", _yes("inputs")),
    "apps": ("apps", "Приложения ТВ", _yes("apps")),
    "sleep": ("moon", "Таймер сна", lambda s: _yes("sleep")(s) or s.ip and F.R.controller(s).sleep_left is not None),
    "settings": ("gear", "Настройки ТВ", _yes("settings")),
    "mirror": ("cast", "Повтор экрана", lambda s: (s.device or {}).get("kind") in ("samsung", "miracast")),
    "shot": ("camera", "Снимок экрана", lambda s: s.adb_ok()),
    "optimize": ("bolt", "Оптимизация ТВ", lambda s: s.adb_ok()),
}
DEFAULT = ("source", "apps", "sleep", "settings", "mirror")
# what a mini app on the same screen does already, by what it sends: a tool of "TV tools", a quick key
TOOL = {"input": "source", "settings": "settings", "screenshot": "shot", "optimize": "optimize"}
KEY = {"INPUT": "source", "SETTINGS": "settings"}


# ---------------------------------------------------------------- one key once

KEYS, FAVORITES = "MMM-FlingPortKeys", "MMM-FlingPortFavorites"
# what "Quick keys" without a list of its own shows (the module's own defaults)
FIRST_KEYS = ({"name": "MOVIE", "steps": [{"launch": "https://www.youtube.com/"}]},
              {"name": "PAUSE", "steps": [{"key": "PLAY_PAUSE"}]}, {"name": "HOME", "steps": [{"key": "HOME"}]})


def beside(p) -> set:
    """What the panel does itself, on all pages of its remote (fling_cardgroups.on_remote). A device that is
    only cast to has no remote: its volume is in the casting card."""
    s = p.state
    if s.device and not (s.remote_ready or F.SV.is_sv(s.device)):
        return set(G.SOUND) if "cast" not in p.layout_now["hidden"] else set()
    return G.on_remote(p)


def tiles(records: list) -> set:
    """The apps that the person's "Favourites" open, named as `beside` names the panel's tiles. They stand in one card
    with the quick keys (fling_cardgroups): a key that opens the same app would be seen right above its tile."""
    r = next((r for r in records if r["module"] == FAVORITES and G.shown(r)), None)
    items = r["config"].get("items") if r else None
    links = [i.get("url") for i in items if isinstance(i, dict)][:12] if isinstance(items, list) else []      # the card shows twelve
    return {m for u in links if isinstance(u, str) and u.lower().startswith("https://") and (m := G.means({"launch": u}))}


def keys_of(record: dict) -> list:
    keys = record["config"].get("keys")
    return (keys if isinstance(keys, list) else list(FIRST_KEYS))[:8]


def twice(record: dict, there: set) -> list[int]:
    """Places of the quick keys that `there` has already: not shown. A set made before 1.1.0 stays whole."""
    return [] if record["module"] != KEYS or record.get("kept") else G.twice(keys_of(record), there)


def repeats(s, record: dict, there: set) -> bool:
    """Does this card only repeat what is `there` (beside)? By what it sends, not by its name. Quick keys that FlingPort
    put there itself ("auto") need two keys of their own: a card for one button is not worth its room."""
    import fling_widgettv as TV
    name = record["module"]
    if name in G.GONE:                                       # its key is on the remote, or on what stands beside
        return name not in G.LACKS or set(G.SINGLE[name]) <= there
    if name == "MMM-FlingPortVolume":
        return "VOLUME" in there
    if name != KEYS:
        return False
    keys, c = keys_of(record), TV.can(s)
    gone = twice(record, there)
    own = sum(isinstance(k, dict) and bool(c is None or TV.key_works(k.get("steps"), c)) for i, k in enumerate(keys) if i not in gone)
    return own < 2 if record.get("auto") else bool(gone) and not own


def chosen(conf: dict) -> list[str] | None:
    """The person's own list; None: FlingPort's choice."""
    got = conf.get("deck_actions")
    if not isinstance(got, list):
        return None
    return list(dict.fromkeys(a for a in got if isinstance(a, str) and a in ACTIONS))


def can(s) -> list[str]:
    """Every action the chosen TV has now."""
    return [a for a, (_i, _n, there) in ACTIONS.items() if s.device and there(s)]


def on_cards(s, cards) -> set[str]:
    """The actions the mini apps `cards` (their records) do on this TV: they aren't offered twice."""
    import fling_widgettv as TV
    out = set()
    for r in cards:
        name = r["module"]
        if name == "MMM-FlingPortSleep":
            out.add("sleep")
        elif name == "MMM-FlingPortSource":
            out.add("source")
        elif name == "MMM-FlingPortTools":
            out |= {TOOL[t] for t in TV.tools(s) if t in TOOL}
        elif name == "MMM-FlingPortKeys":
            keys = r["config"].get("keys")
            for k in keys if isinstance(keys, list) else ():
                st = k.get("steps") if isinstance(k, dict) else None
                if isinstance(st, list) and len(st) == 1 and isinstance(st[0], dict):   # that press and nothing more
                    out.add(KEY.get(str(st[0].get("key")).upper().removeprefix("KEYCODE_")))
    return out


def shown(s, cards=()) -> tuple[list[str], list[str]]:
    """(the actions in the row, the others this TV has: "More"). `cards`: records of the mini apps on the screen."""
    taken = on_cards(s, cards)
    own, there = chosen(s.conf), [a for a in can(s) if a not in taken]
    row = [a for a in (DEFAULT if own is None else own) if a in there][:MOST]
    return row, [a for a in there if a not in row]


def edited(s) -> list[str]:
    """The list a change starts from: FlingPort's whole choice, not only what this TV shows of it."""
    own = chosen(s.conf)
    return list(DEFAULT) if own is None else own


def store(s, actions: list[str] | None) -> None:
    if actions is None:
        s.conf.pop("deck_actions", None)
    else:
        s.conf["deck_actions"] = list(actions)
    F.save_conf(s.conf)
    s.changed.emit()


def turn(s, action: str, on: bool, cards=()) -> None:
    """Into the row, last of what this TV shows there, or out of it."""
    rest = [a for a in edited(s) if a != action]
    if on:
        row = [a for a in shown(s, cards)[0] if a != action]
        rest.insert(rest.index(row[-1]) + 1 if row and row[-1] in rest else 0, action)
    store(s, rest)


def step(s, action: str, d: int, cards=()) -> None:
    """One place left or right among those on the screen."""
    row, all_ = shown(s, cards)[0], edited(s)
    i = row.index(action) + d if action in row else -1
    if 0 <= i < len(row):
        a, b = all_.index(action), all_.index(row[i])
        all_[a], all_[b] = all_[b], all_[a]
        store(s, all_)


# ---------------------------------------------------------------- why there is nothing to do yet

class Hint:
    """`kind`: none · search · nofound · net · pair · code · wait · away · mirror. `buttons`: ids of Deck.press."""

    def __init__(self, kind, text, more="", buttons=(), busy=False):
        self.kind, self.text, self.more, self.buttons, self.busy = kind, text, more, tuple(buttons), busy

    def key(self):
        return self.kind, self.text, self.more, self.buttons


def hint(s, waited: float = 0.0, gave_up=False) -> Hint | None:
    """The one thing in the way, None: nothing is. `waited`: s this TV has been asked for; `gave_up`:
    the person pressed "Cancel" meanwhile."""
    import fling_devices as D
    d = s.device
    if not d:
        if s.devices:
            return Hint("none", "Выберите телевизор, чтобы увидеть действия", buttons=("find",))
        if s.scanning:
            return Hint("search", "Ищу устройства…", buttons=("stop_search",), busy=True)
        if s.search_note in D.SAID:
            return Hint("nofound" if s.search_note == "none" else "net", D.SAID[s.search_note], buttons=("find",))
        return Hint("none", "Выберите телевизор, чтобы увидеть действия", buttons=("find",))
    SV, kind = F.SV, d.get("kind")
    if SV.is_miracast(d):
        return Hint("mirror", "Этот ТВ показывает только экран компьютера.")
    name = F.TA.clean_name(d["name"])
    away = Hint("away", F.trf("{tv}: нет ответа", tv=name), buttons=("retry", "change"))
    net = SV.is_sv(d)
    if not net and s.tv_pairing in ("starting", "verifying"):
        return Hint("wait", "Подключаюсь к ТВ…", buttons=("stop_pairing",), busy=True)
    if not net and s.tv_pairing == "pin":
        return Hint("code", "Код с экрана ТВ введите в пульте рядом.")
    if s.tv_status(d) is False and not (net and s.sv.ready):
        return away
    remote = CAPS.state(s, "remote")
    if net and s.sv.remote.state == "connecting" or remote == "unknown" and s.tv_status(d) is None:
        if gave_up or waited > WAIT_S:                  # nobody said "off" either
            return Hint("away", away.text, buttons=("retry", "check"))
        return Hint("wait", "Проверяю связь…", buttons=("give_up",), busy=True)
    if remote == "down":
        return away
    if remote == "ask":
        if net:
            st = s.sv.remote.state
            if st in ("waiting", "denied"):             # its own words: what to press on the TV
                return Hint("pair", s.sv.status_text(), buttons=("connect",) if st == "denied" else ("check",))
            return Hint("pair", "Этому ТВ нужен код или ключ: «Подключить» покажет, где его взять." if kind in CODES
                        else "Нажмите «Подключить» и подтвердите на экране ТВ.", buttons=("connect",))
        if s.ip in (s.conf.get("pair_not_needed") or []):
            return None                                 # told so for this TV: casting goes on
        return Hint("pair", "Нажмите «Подключить»: на ТВ появится код, введите его в пульте рядом.", buttons=("connect",))
    return None


def sends(s) -> bool:
    """Files and links can go to this TV: the casting card has a use while nothing plays."""
    return bool(s.device) and s.tv_status(s.device) is not False and CAPS.state(s, "cast") in ("yes", "unknown")


def offers_tabs(s) -> bool:
    """The browser extension is offered to who has sent something once, never before."""
    if not s.conf.get("sent_once") and (s.cast_in_flight or sending(s) or s.media.history()):
        s.conf["sent_once"] = True
        F.save_conf(s.conf)
    return bool(s.conf.get("sent_once")) and sends(s)


def can_wake(s) -> bool:
    """"Turn on" for a device that is only cast to: a page is sent and taken off again, which wakes the
    TV. A speaker has no screen to wake, and over what plays it would be the end of it."""
    d = s.device
    if not d or F.SV.is_sv(d) or s.device_kind(d) != "chromecast":
        return True
    return not s.has_media and not _SPEAKER.search(f"{d.get('model') or ''} {d.get('name') or ''}")


def sending(s) -> tuple[str, bool] | None:
    """(what, is it still on its way) of a file or a link that has no casting card (yet)."""
    if not s.device or s.panel == "casting":
        return None
    if F.SV.is_sv(s.device):                            # these tell nothing of what they play: "sent", with Stop
        path = s.sv.server.path
        return (os.path.basename(path), False) if path else None
    if s.media.phase == "loading":
        return s.media.item_name(s.media.current), True
    return ((s.tab or {}).get("title") or "", True) if s.cast_in_flight else None


# ---------------------------------------------------------------- the widgets

BUTTONS = {"find": "Найти ТВ", "change": "Сменить ТВ", "retry": "Повторить", "check": "Проверить подключение",
           "connect": "Подключить", "stop_search": "Отменить", "stop_pairing": "Отменить", "give_up": "Отменить"}


def _button(text, on):
    b = F.small_button(text, lambda: on())
    b.setFixedHeight(32)
    b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
    b.setAccessibleName(F.tr(text))
    return b


def _row(gap=6, even=0) -> tuple[QWidget, SMALL.Flow]:
    w, lay = QWidget(), SMALL.Flow(gap, even=even)
    w.setLayout(lay)
    p = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
    p.setHeightForWidth(True)
    w.setSizePolicy(p)
    return w, lay


def _empty(lay) -> None:
    while lay.count():
        w = lay.takeAt(0).widget()
        w.hide()
        w.setParent(None)
        w.deleteLater()


class HintCard(QFrame):
    """One line that says it, and at most two buttons."""

    def __init__(self, press):
        super().__init__()
        self.press, self._key, self.kind = press, None, None
        self.setObjectName("hintcard")
        self.setStyleSheet(f"QFrame#hintcard{{background:{F.Theme.css(F.T.surface1)};border-radius:{F.CARD_R}px}}")
        v = QVBoxLayout(self); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(10)
        self.text = F.label("", 12.5, F.T.fg, wrap=True)
        v.addWidget(self.text)
        self.bar, self.flow = _row()
        v.addWidget(self.bar)
        self.buttons: dict = {}

    def show_hint(self, h: Hint | None):
        self.setVisible(h is not None)
        self.kind = h.kind if h else None
        if h is None or h.key() == self._key:
            return
        self._key = h.key()
        had = next((k for k, b in self.buttons.items() if b.hasFocus()), None)
        self.text.setText(h.text)
        self.setAccessibleName(self.text.text())
        if tuple(self.buttons) != h.buttons:
            _empty(self.flow)
            self.buttons = {}
            for k in h.buttons:
                if k in ("find", "connect"):         # the panel beside has the same key, filled: this one is quiet
                    b = TL.Tile("search" if k == "find" else "tv_plus", F.tr(BUTTONS[k]), lambda k=k: self.press(k), tone="quiet", row=True)
                    b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
                else:
                    b = _button(BUTTONS[k], lambda k=k: self.press(k))
                self.buttons[k] = b
                self.flow.addWidget(b)
                b.show()
        self.bar.setVisible(bool(h.buttons))
        if had and self.buttons:
            self.buttons.get(had, next(iter(self.buttons.values()))).setFocus(Qt.FocusReason.TabFocusReason)


class SendRow(QFrame):
    """A file or a link on its way: its name, how far it is, Stop."""

    def __init__(self, stop):
        super().__init__()
        self.setObjectName("sendrow")
        self.setStyleSheet(f"QFrame#sendrow{{background:{F.Theme.css(F.T.surface1)};border-radius:{F.CARD_R}px}}")
        h = QHBoxLayout(self); h.setContentsMargins(14, 8, 8, 8); h.setSpacing(8)
        v = QVBoxLayout(); v.setSpacing(2)
        self.name = F.OneLine(12.5, F.T.fg, QFont.Weight.DemiBold, plain=True)
        self.state = F.label("", 11, F.T.fg_a(0.65))
        v.addWidget(self.name); v.addWidget(self.state)
        h.addLayout(v, 1)
        self.stop = _button("Остановить", stop)
        h.addWidget(self.stop, 0, Qt.AlignmentFlag.AlignVCenter)
        self.hide()

    def show_sent(self, got):
        self.setVisible(got is not None)
        if got is not None:
            name, going = got
            self.name.setText(name)
            self.name.setVisible(bool(name))
            self.state.setText("Отправляю…" if going else "Отправлено на ТВ")


class Deck:
    def __init__(self, state, panel):
        self.s, self.panel = state, panel
        self._asked = (None, 0.0)              # (TV, since when it is being asked)
        self._gave_up = None                   # the TV "Cancel" was pressed for
        self._covered = None
        self.telling = None                    # the hint that is up, also when another part of the window says it

        panel.widgets.deck = self                   # fling_widgetui asks which cards have nothing to say (covered)
        self.top = QWidget()
        v = QVBoxLayout(self.top); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        self.hint = HintCard(self.press)
        self.sent = SendRow(self._stop)
        self.acts, self.acts_l = _row(6, even=2)
        self.acts.setAccessibleName(F.tr("Действия"))
        self.tiles: dict[str, TL.Tile] = {}
        for w in (self.hint, self.sent):
            v.addWidget(w)

        self.low = QWidget()
        v = QVBoxLayout(self.low); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        self.none = F.label("", 12, F.T.fg_a(0.65), wrap=True)      # no card at all: why; the way on is right below
        self.none.setContentsMargins(4, 0, 4, 0)
        v.addWidget(self.none)
        self.foot, fl = _row(2)
        self.b_add = TL.Tile("plus", F.tr("Добавить"), lambda: self.menu(self.fill_add, self.b_add), tone="quiet", row=True)
        self.b_set = TL.Tile("sliders", F.tr("Настроить"), lambda: self.menu(self.fill_setup, self.b_set), tone="quiet", row=True)
        self.b_more = TL.Tile("more", F.tr("Ещё"), lambda: self.menu(self.fill_more, self.b_more), tone="quiet", row=True)
        for b in (self.b_add, self.b_set, self.b_more):
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            fl.addWidget(b)
        v.addWidget(self.foot)

        self._late = QTimer(self.top, singleShot=True)       # the wait is over: say so
        self._late.timeout.connect(self.sync)

    # --- what stands where
    @property
    def cards(self):
        return self.panel.widgets

    def on_screen(self) -> list[dict]:
        """The mini apps in this window: one that the person put among the remote's keys is another place."""
        c = self.cards
        if c.isHidden():
            return []
        return [w.record for n, w in c.cards.items() if w.fit and not c.in_panel(n)]

    def told_beside(self) -> list[dict]:
        """What is on the screen beside the actions: the mini apps, and the remote as if it were one."""
        return [*self.on_screen(), {"module": KEYS, "config": {"keys": [{"steps": [{"key": k}]} for k in beside(self.panel)]}}]

    def _edges(self, off: bool):
        """Under the remote it keeps the panel's edges; in the second window and Studio they are the window's."""
        x = EDGE if off else 0
        self.top.layout().setContentsMargins(x, 6 if off else 0, x, 0)
        self.acts_l.setContentsMargins(x, 6 if off else 0, x, 0)
        self.low.layout().setContentsMargins(x, 6 if off else 0, x, 6 if off else 0)

    def covered(self, name: str) -> bool:
        """A FlingPort card with nothing to do or to say now: the panel has the same keys (also when the
        card stands among them), the hint says why, or the casting card shows the same session."""
        if not name.startswith("MMM-FlingPort"):
            return self._first_set_only(name)
        c = self.cards.cards.get(name)
        if name in G.GONE and name not in G.LACKS or c is not None and repeats(self.s, c.record, beside(self.panel)):
            return True
        if name == BROWSER:                                 # nothing can be sent there: nothing to send with
            return not sends(self.s)
        if name in ALONE:
            return self._first_set_only(name)
        if name == ABOUT and not self.s.has_media or self._first_set_only(name):
            return True
        if self.cards.in_panel(name):
            return False
        if not self.s.device:
            return True
        if self.telling == "away" or self.telling in ("pair", "code") and not self.s.adb_ok():
            return True
        return name == NOW and (not self.s.has_media or self._casting())

    def _first_set_only(self, name: str) -> bool:
        """The second window is hidden, and the cards are the set FlingPort came with: under the small remote
        they would be in the way of who never asked. Studio has a column for them. A card the person put
        among the remote's keys was asked for: it stays there, as in 1.0.0."""
        return self.panel._side == "off" and self.cards.library.untouched and not self.cards.in_panel(name)

    def nothing_left(self) -> bool:
        """"Quick keys" are on, and the remote has every one of them."""
        r = self.cards.library.get(KEYS)
        return bool(r and r["enabled"] and self.s.device and repeats(self.s, r, beside(self.panel)))

    def offered(self, name: str, record: dict | None = None) -> bool:
        """Has Settings → Mini apps a reason to offer this module now? "Quick keys" can be given other keys."""
        return name == KEYS or not repeats(self.s, record or {"module": name, "config": {}}, beside(self.panel))

    def _bare(self) -> bool:
        """Nothing at all here for this TV, and not because the person took it off."""
        s = self.s
        return not (s.has_media or sends(s) or can(s) or self.on_screen() or chosen(s.conf) == []
                    or not any(G.shown(r) for r in self.cards.library.records))

    def browser_open(self) -> bool:
        """The "Browser" card is on the screen with its rows: the clipboard and the files are there."""
        c = self.cards.cards.get(BROWSER)
        return c is not None and not self.cards.isHidden() and c.fit and not c.folded()

    def _casting(self) -> bool:
        return self.s.panel == "casting" and "cast" not in self.panel.layout_now["hidden"]

    def sync(self):
        s, p = self.s, self.panel
        if gone(p) or gone(self.top) or gone(p.grid_box.plus):
            return
        if G.follow(G.on_remote(p)):                         # a row or a page of the remote came or went (Settings →
            self.cards.sync()                                # Panel view): the one-key cards that have its keys with it
        compact, side = bool(s.conf.get("compact")), p._side
        off = side == "off"
        self._edges(off)
        ready = s.panel != "setup" and not (compact and side != "studio")
        # how long the TV has been asked
        if s.ip != self._asked[0]:
            self._asked, self._gave_up = (s.ip, time.monotonic()), None
        waited = time.monotonic() - self._asked[1]
        h = hint(s, waited, self._gave_up == s.ip)
        if h is None or h.kind != "wait":
            self._late.stop()
            if h is None or h.kind != "away" or s.tv_status(s.device) is False:
                self._asked, self._gave_up = (s.ip, time.monotonic()), None     # the next wait starts anew
        elif not self._late.isActive():
            self._late.start(int(max(0.0, WAIT_S - waited) * 1000) + 200)
        if h is None and s.device and self._bare():
            h = Hint("bare", "Для этого ТВ нет дополнительных действий.", buttons=("check",))
        self.telling = h.kind if h else None
        TAPPS.adopt(p.grid_box)
        # the panel says it itself where all is one column
        self.hint.show_hint(h if ready and not (off and h and h.kind in ("none", "search", "pair", "code", "wait")) else None)
        self.sent.show_sent(sending(s) if ready and self.telling != "away" else None)
        covered = tuple(n for n in self.cards.cards if self.covered(n))
        if covered != self._covered:
            self._covered = covered
            self.cards.refit()
        twice = self.browser_open()                           # it has both, right under the casting card
        p.c_clip.setVisible(not compact and not twice)
        p.c_open.beside(twice)
        row, more = shown(s, self.told_beside())
        stuck = self.telling in ("none", "search", "nofound", "net", "away", "wait", "code")
        self._tiles(row if ready and not stuck else [])
        self._nothing(ready)
        self.foot.setVisible(ready)
        self.b_more.setVisible(bool(more) and not stuck)
        self.top.setVisible(any(not w.isHidden() for w in (self.hint, self.sent)))
        self.low.setVisible(any(not w.isHidden() for w in (self.none, self.foot)))

    def _tiles(self, row: list[str]):
        if list(self.tiles) != row:
            had = next((a for a, t in self.tiles.items() if t.hasFocus()), None)
            _empty(self.acts_l)
            self.tiles = {}
            for a in row:
                icon, name, _ = ACTIONS[a]
                t = self.tiles[a] = TL.Tile(icon, F.tr(name), lambda a=a: self.run(a), row=True)
                t.setFocusPolicy(Qt.FocusPolicy.TabFocus)
                t.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                t.customContextMenuRequested.connect(lambda at, a=a, t=t: self._tile_menu(a, t.mapToGlobal(at)))
                self.acts_l.addWidget(t)
                t.show()
            if had and self.tiles:
                self.tiles.get(had, next(iter(self.tiles.values()))).setFocus(Qt.FocusReason.TabFocusReason)
        self.acts.setVisible(bool(row))

    def _nothing(self, want: bool):
        lib = self.cards.library
        want = want and not any(G.shown(r) for r in lib.records)
        if want:
            self.none.setText("Все мини-приложения выключены" if lib.packages() else "Мини-приложений пока нет")
        self.none.setVisible(want)

    # --- what the buttons do
    def press(self, what: str):
        s, p = self.s, self.panel
        if what == "find":
            p._picker_toggle(True)
            p._devices.show_add(True)                    # the address field is there at once
        elif what == "change":
            p._picker_toggle(True)
        elif what == "stop_search":
            s.stop_scan()
        elif what == "stop_pairing":
            s.atv.cancel_pairing()
        elif what == "give_up":
            self._gave_up = s.ip
            self.sync()
        elif what == "check":
            p.check_connection()
        elif what == "retry":
            self.retry()
        elif what == "connect":
            if not F.SV.is_sv(s.device):
                s.start_pairing()
            elif s.device.get("kind") in CODES or s.sv.remote.state == "denied":
                p.open_setup()
            else:
                s.sv._reconnect()

    def retry(self):
        s = self.s
        if not s.device:
            return
        self._asked, self._gave_up = (s.ip, time.monotonic()), None
        s.online.pop(s.ip, None)                         # not known until it answers this time
        s.check_online(force=True)
        if F.SV.is_sv(s.device):
            s.sv.link_up()
        elif s.tv_paired:
            s.atv.connect(s.ip)
        s.changed.emit()

    def _stop(self):
        s = self.s
        if F.SV.is_sv(s.device):
            if F.SV.is_miracast(s.device) or CAPS.state(s, "remote") == "yes":
                s.stop()
            s.sv.server.stop()
        elif s.media.phase == "loading":
            s.media.stop()
        else:
            s.stop()
        s.changed.emit()

    def run(self, action: str):
        s, p = self.s, self.panel
        if not (s.device and ACTIONS[action][2](s)):     # gone since the row was drawn
            s._set(last_error="Эта команда сейчас недоступна на ТВ.")
            return
        import fling_widgettv as TV
        by = self.tiles.get(action, self.b_more)
        if action == "source":
            s.tv_key(F.R.K["input"])
        elif action == "apps":
            p.open_apps(by)
        elif action == "sleep":
            self.menu(self.fill_sleep, by)
        elif action == "settings":
            TV.run_tool(s, "settings", p, lambda err: None)
        elif action == "mirror":
            s.sv.mirror()
        elif action == "shot":
            s.tv_screenshot()
        elif action == "optimize":
            TV.run_tool(s, "optimize", p, lambda err: None)

    def add_app(self):
        F.open_settings(self.panel, "widgets")

    # --- the menus
    def menu(self, fill, by):
        m = QMenu(by.window())
        m.setToolTipsVisible(True)
        fill(m)
        m.exec(by.mapToGlobal(QPoint(0, by.height() + 4)))
        m.deleteLater()

    def _act(self, m, a: str, fn):
        icon, name, _ = ACTIONS[a]
        x = F.R.act(m, F.tr(name), fn)
        x.setIcon(F.line_icon(icon, 16, F.T.fg_a(0.75)))
        return x

    def fill_actions(self, m):
        """The actions this TV has and the row hasn't."""
        row, free = shown(self.s, self.told_beside())
        if len(row) >= MOST and free:
            m.addAction(F.tr("Мест больше нет: уберите одно действие")).setEnabled(False)
        for a in free:
            self._act(m, a, lambda a=a: turn(self.s, a, True, self.told_beside())).setEnabled(len(row) < MOST)
        return bool(free)

    def fill_add(self, m):
        import fling_cardmenu as CM
        if self.s.device and self.fill_actions(m):
            m.addSeparator()
        CM.fill_add(self.cards, m)
        acts = chosen(self.s.conf) == [] and bool(shown(self.s, self.told_beside())[1])
        cards = not any(G.shown(r) for r in self.cards.library.packages())
        if acts or cards:                                # emptied by the person: all of it at once
            self.fill_back(m.addMenu(F.tr("Вернуть набор")), acts, cards)

    def fill_setup(self, m):
        """The row's own actions, ticked: a tick taken off takes it out; then the mini apps."""
        s, row = self.s, shown(self.s, self.told_beside())[0]
        if row:
            m.addAction(F.tr("Действия")).setEnabled(False)
            for a in row:
                x = self._act(m, a, lambda a=a: turn(s, a, False, self.told_beside()))
                x.setIcon(F.line_icon("check", 16, F.T.accent))
                x.setCheckable(True)
                x.setChecked(True)
            m.addSeparator()
        if chosen(s.conf) not in (None, list(DEFAULT)):
            m.addAction(F.tr("Вернуть набор"), lambda: store(s, None))
            m.addSeparator()
        m.addAction(F.tr("Настроить мини-приложения…"), self.add_app)

    def fill_more(self, m):
        for a in shown(self.s, self.told_beside())[1]:
            self._act(m, a, lambda a=a: self.run(a))

    def fill_back(self, m, acts: bool, cards: bool):
        """What will come, before it comes."""
        m.addAction(F.tr("Вернётся")).setEnabled(False)
        if acts:
            free = shown(self.s, self.told_beside())[1]
            for a in [a for a in DEFAULT if a in free][:MOST]:
                self._act(m, a, None).setEnabled(False)
        if cards:
            import fling_widgets as W
            import fling_widgetui as U
            for n in W.START_SET:
                m.addAction(U.unit_title(n)).setEnabled(False)
        m.addSeparator()

        def back():
            if cards:
                self.start_cards()
            if acts:
                store(self.s, None)
            self.s.changed.emit()
        m.addAction(F.tr("Вернуть"), back)

    def fill_sleep(self, m):
        rx = F.R.controller(self.s)
        if rx.sleep_left is not None:
            m.addAction(F.tr("Отменить"), lambda: rx.set_sleep(None))
            m.addSeparator()
        m.addAction(F.tr("Выключить ТВ через")).setEnabled(False)
        for n in F.R.SLEEP_CHOICES:
            F.R.act(m, F.trf("{n} мин", n=n), lambda n=n: rx.set_sleep(n))

    def _tile_menu(self, a: str, at):
        s, m = self.s, QMenu(self.top.window())
        row = shown(s, self.told_beside())[0]
        i = row.index(a)
        m.addAction(F.tr("Выше"), lambda: step(s, a, -1, self.told_beside())).setEnabled(i > 0)
        m.addAction(F.tr("Ниже"), lambda: step(s, a, 1, self.told_beside())).setEnabled(i < len(row) - 1)
        m.addSeparator()
        m.addAction(F.tr("Убрать"), lambda: turn(s, a, False, self.told_beside()))
        m.exec(at)
        m.deleteLater()

    def start_cards(self):
        """The first set of mini apps again: those switched off come back with their settings."""
        import fling_widgets as W
        lib = self.cards.library
        if hasattr(W, "restore_start"):
            W.restore_start(lib)
            return
        folders = {os.path.basename(x): x for x in W.bundled()}
        try:
            for n in W.START_SET:
                if lib.get(n):
                    lib.update(n, enabled=True)
                elif n in folders:
                    pkg = W.Package(W.read_package(folders[n]))
                    lib.install(pkg, list(pkg.permissions), [], W.bundled_start(folders[n], "en" if F.LANG != "ru" else "ru"))
        except W.WidgetError as e:
            self.s._set(last_error=str(e))
