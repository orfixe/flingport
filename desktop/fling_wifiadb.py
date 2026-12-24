# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Android 11+'s "Wireless debugging" on the TV: a second way in for ADB after a restart closes port 5555.

It is a setting of the person's TV, so FlingPort asks before it switches it on: once for each TV, in a line in the
panel (it is there when the panel opens, never comes up in the middle of something) and in Connect TV, where the
answer can be changed. Without a yes nothing is written. Only the chosen TV is ever looked at or asked about, so
groups, scenes, timers, mini apps and the bridge go without.

Kept in conf "adb_wifi": {the TV's own id, hashed: {"say": "yes" | "no", "asked": the panel had its line on the
screen, "done": the setting was sent to the TV once; off there since, it stays off until the person asks again}}.
The TV may first ask on its own screen ("Allow wireless debugging on this network?") and says "off" until someone
allows it: it is waited for, and never sent again by itself, or the TV would ask at every connection. FlingPort 1.0.0 doesn't know the
key; "adb_wifi_checked", its own list of addresses, is kept so that it doesn't switch on what was refused here."""
from __future__ import annotations

import hashlib
import re
import time

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

F = None                        # the fling_app module, set by it
CONF = "adb_wifi"
SEEN_S = 6                      # the panel's line this long on the screen: the question was asked
SDK = 30                        # Android 11

ASK = ("Включить на ТВ «Беспроводную отладку»? С ней FlingPort подключится по ADB и после перезагрузки ТВ. "
       "Ответ можно изменить в «Подключении ТВ».")
YES, NO = "Включить", "Не включать"
OFF_ON_TV = "Выключить её можно на ТВ: «Для разработчиков» → «Беспроводная отладка»."
IS_ON = "«Беспроводная отладка» на ТВ включена."
SAID_NO = ("FlingPort не включает на этом ТВ «Беспроводную отладку». После перезагрузки ТВ отладку, возможно, "
           "придётся включить заново.")
IS_OFF = "Вы разрешили «Беспроводную отладку», но сейчас на ТВ она выключена."
FAILED = "«Беспроводная отладка» на ТВ не включилась. По ADB всё работает как раньше."
CONFIRM = "Если ТВ спросит — подтвердите на его экране."
WAIT = (2.0, 15)                # seconds between looks, and how many: the TV may be asking the person
PHRASES = [
    (ASK, "Turn on Wireless debugging on the TV? With it FlingPort can connect over ADB after the TV restarts too. "
          "You can change the answer in Connect TV."),
    (NO, "Don't turn on"),
    (OFF_ON_TV, "You can turn it off on the TV: Developer options → Wireless debugging."),
    (IS_ON, "The TV has Wireless debugging turned on."),
    (SAID_NO, "FlingPort doesn't turn on Wireless debugging on this TV. After the TV restarts you may have to turn "
              "debugging on again."),
    (IS_OFF, "You allowed Wireless debugging, but it is off on the TV now."),
    (FAILED, "The TV didn't turn on Wireless debugging. ADB works as before."),
    (CONFIRM, "If the TV asks, confirm on its screen."),
]

# the TV's own id: it keeps it with another name or address, and loses it with a factory reset
_READ = ("echo id=$(settings get secure android_id); echo sn=$(getprop ro.serialno); "
         "echo sdk=$(getprop ro.build.version.sdk); echo on=$(settings get global adb_wifi_enabled)")
_WRITE = "settings put global adb_wifi_enabled 1"

FACTS: dict[str, dict] = {}     # address → {"id", "raw", "sdk", "on"} as the TV told it since its link came up
_asking: set[str] = set()
_waiting: set[str] = set()      # addresses the setting was just sent to: the TV may be asking the person


def forget(ip: str) -> None:
    """The link to this address is gone: what answers there next may be another TV, or this one restarted."""
    FACTS.pop(ip, None)


def _facts(out: str) -> dict:
    v = dict(ln.strip().split("=", 1) for ln in (out or "").splitlines() if "=" in ln)
    raw = next((k + "=" + v[k] for k in ("id", "sn") if re.fullmatch(r"[0-9A-Za-z._-]{4,64}", v.get(k, ""))
                and v[k].lower() not in ("null", "unknown") and len(set(v[k])) > 1), "")
    sdk = v.get("sdk", "")
    return {"raw": raw, "id": hashlib.sha256(raw.encode()).hexdigest()[:16] if raw else "",
            "sdk": int(sdk) if sdk.isdigit() else 0, "on": {"1": True, "0": False}.get(v.get("on", ""))}


def _read(ip: str) -> dict:
    r = F.adb_cmd(ip, ["shell", _READ], timeout=8)
    if r.returncode != 0:
        raise OSError("no answer")
    return _facts(r.stdout)


def _switch_on(state, ip: str, want: str) -> dict:
    """Blocking: on, if the very TV that was asked about is still at this address, it is off, and the yes stands."""
    now = _read(ip)
    still = lambda: entry(state.conf, want).get("say") == "yes"
    if now["id"] == want and now["on"] is False and now["sdk"] >= SDK and still():
        _waiting.add(ip)
        try:
            if F.adb_cmd(ip, ["shell", _WRITE], timeout=8).returncode != 0:
                return now                                   # it didn't get there: with the next link
            _keep(state, want, ip, done=True)
            pause, looks = WAIT
            for i in range(looks + 1):
                try:
                    now = _read(ip)
                except Exception:                            # an answer lost on the way, or the link closed by the switch
                    pass
                if i == looks or now["id"] != want or now["on"] is not False or not still():
                    break
                time.sleep(pause)
        finally:
            _waiting.discard(ip)
        if now["on"]:
            print("adb: Wireless debugging switched on, as allowed", flush=True)
    return now


def _all(conf: dict) -> dict:
    """The answers. A hand-edited file may hold anything: only what reads as an answer counts."""
    d = conf.get(CONF)
    return d if isinstance(d, dict) else {}


def entry(conf: dict, tv: str) -> dict:
    e = _all(conf).get(tv)
    return e if isinstance(e, dict) else {}


def _keep(state, tv: str, ip: str = "", **now) -> None:
    ip = ip or state.ip
    with F._CONF_LOCK:
        d = state.conf[CONF] = dict(_all(state.conf))
        d[tv] = {k: v for k, v in {**entry(state.conf, tv), **now}.items() if v}
        old = state.conf.setdefault("adb_wifi_checked", [])
        if ("say" in now or now.get("done")) and ip and ip not in old:
            old.append(ip)
    F.save_conf(state.conf)


def _linked(state) -> bool:
    return bool(state.ip) and not F.SV.is_sv(state.device) and state.adb_ok() is True


def look(state) -> None:
    """Ask the chosen TV once per link what it is and whether the setting is on. An earlier yes that never
    reached it goes out now; nothing else is written."""
    ip = state.ip
    if not _linked(state) or ip in FACTS or ip in _asking:
        return
    _asking.add(ip)

    def work():
        now = _read(ip)
        e = entry(state.conf, now["id"])
        if now["id"] and e.get("say") == "yes" and not e.get("done") and now["on"] is False:
            now = _switch_on(state, ip, now["id"])
        return now

    def done(now, e):
        _asking.discard(ip)
        if e or not now:
            FACTS[ip] = {"id": "", "raw": "", "sdk": 0, "on": None}      # it didn't say: not asked again on this link
            return
        if ip != state.ip:
            return
        FACTS[ip] = now
        if now["on"] and entry(state.conf, now["id"]).get("say") == "yes" and not entry(state.conf, now["id"]).get("done"):
            _keep(state, now["id"], done=True)
        state.changed.emit()
    state.bg(work, done, own=True)                           # it may wait for a person at the TV


def view(state) -> tuple[str, str] | None:
    """(which, the TV's id) for the chosen TV: "ask", "yes", "no", "on" (nobody was asked) or "off" (a yes, and it
    was switched off on the TV since), or "wait" (sent, the TV may be asking). None: nothing to say of it."""
    f = FACTS.get(state.ip) if _linked(state) else None
    if not f or not f["id"] or f["sdk"] < SDK or f["on"] is None:
        return None
    say = entry(state.conf, f["id"]).get("say")
    if state.ip in _waiting:
        return "wait", f["id"]
    if f["on"]:
        return ("yes" if say == "yes" else "on"), f["id"]
    return {"yes": "off", "no": "no"}.get(say, "ask"), f["id"]


def answer(state, tv: str, yes: bool) -> None:
    """The person pressed a button of the line about this very TV."""
    now = view(state)
    if now is None or now[1] != tv:
        return                                               # another TV is chosen by now
    ip = state.ip
    _keep(state, tv, say="yes" if yes else "no", asked=True, done=None)
    if yes:
        _waiting.add(ip)
    state.changed.emit()
    if not yes:
        return
    F.P.notify(F.tr(CONFIRM))

    def done(f, e):
        _waiting.discard(ip)
        ok = not e and f and f["id"] == tv and f["on"]
        if ok:
            FACTS[ip] = f
            if state.ip == ip:
                _keep(state, tv, done=True)
        F.P.notify(F.tr(F.WIFI_ADB_ON if ok else FAILED))
        state.changed.emit()
    state.bg(lambda: _switch_on(state, ip, tv), done, own=True)


class Line(QFrame):
    """The question, or how it stands, with its buttons. `asks`: the panel's, which only ever asks."""

    def __init__(self, state, asks: bool):
        super().__init__()
        self.state, self.asks, self._key, self.tv = state, asks, None, ""
        self.setObjectName("wifiadb")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(f"QFrame#wifiadb{{background:{F.Theme.css(F.T.acc_a(0.10))};border:none;border-radius:8px}}")
        v = QVBoxLayout(self); v.setContentsMargins(10, 8, 10, 8); v.setSpacing(7)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setFont(F.font(12 if asks else 11.5))
        self.text.setStyleSheet(f"color:{F.Theme.css(F.T.fg)};background:transparent")
        v.addWidget(self.text)
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(6)
        self.yes, self.no = F.TonalButton(6, "padding:4px 10px;"), F.TonalButton(6, "padding:4px 10px;")
        for b, on in ((self.yes, True), (self.no, False)):
            b.setFont(F.font(11.5, QFont.Weight.DemiBold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            if asks:
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)      # the panel's keys are the TV's; Tab: fling_access
            b.clicked.connect(lambda _=False, on=on: answer(self.state, self.tv, on))
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        self.hide()

    def sync(self) -> bool:
        """As things stand now. True: it came, went or changed its height."""
        now = view(self.state)
        if now is None or self.asks and now[0] != "ask":
            key = None
        else:
            key = (*now, (self.state.device or {}).get("name"))
        if key == self._key:
            return False
        self._key = key
        if key is None:
            self.hide()
            return True
        what, self.tv, name = key
        self.text.setText({"ask": ASK, "no": SAID_NO, "off": IS_OFF, "wait": CONFIRM}.get(what) or f"{F.tr(IS_ON)} {F.tr(OFF_ON_TV)}")
        self.yes.setText(YES); self.no.setText(NO)
        self.yes.setVisible(what in ("ask", "no", "off"))
        self.no.setVisible(what in ("ask", "yes", "off"))
        about = F.tr("Беспроводная отладка:").rstrip(" :") + (f", {name}" if name else "")
        self.setAccessibleName(self.text.text())
        for b in (self.yes, self.no):
            b.setAccessibleName(f"{b.text()}: {about}")
            b.setAccessibleDescription(self.text.text())
        self.show()
        return True

    def fit(self, width: int) -> None:
        """At this width all its words show: the panel's rows have fixed heights."""
        self.setFixedWidth(width)
        self.text.setFixedHeight(self.text.heightForWidth(width - 20))
        self.setFixedHeight(16 + 7 + self.text.height() + self.yes.sizeHint().height())


class PanelLine:
    """The panel's: decided when the panel opens. What becomes known later waits for the next time."""

    def __init__(self, panel):
        self.panel, self.state = panel, panel.state
        self.line = Line(panel.state, asks=True)
        self.box = F.padded(self.line, F.EDGE_KEY, 8, F.EDGE_KEY, 0)
        self.box.hide()
        self.tv = None                                       # whom this opening asks about
        self._seen = QTimer(self.box, singleShot=True, interval=SEEN_S * 1000)
        self._seen.timeout.connect(self._was_seen)

    def opening(self) -> None:
        s, now = self.state, view(self.state)
        free = not s.last_error and s.tv_pairing == "idle" and s.panel != "casting" and not s.cast_in_flight
        self.tv = now[1] if now and now[0] == "ask" and free and not entry(s.conf, now[1]).get("asked") else None
        self._seen.start() if self.tv else self._seen.stop()

    def _was_seen(self) -> None:
        now = view(self.state)
        if self.tv and now == ("ask", self.tv) and self.panel.can_tell() and self.box.isVisible():
            _keep(self.state, self.tv, asked=True)           # the panel doesn't ask again; Connect TV still has it

    def closed(self) -> None:
        self.tv = None
        self._seen.stop()

    def due(self) -> bool:
        return self.tv is not None and view(self.state) == ("ask", self.tv)

    def sync(self) -> None:
        look(self.state)
        now = view(self.state)
        on = self.panel.offers.shows("wireless")             # one offer at a time (fling_offers)
        if on:
            self.line.sync()
            self.line.fit(self.panel.body_w - 2 * F.EDGE_KEY)
        elif self.tv is not None and now is not None:        # answered, or another TV: over for this opening
            self.closed()
        if self.box.isHidden() == on:
            self.box.setVisible(on)
            QTimer.singleShot(0, self.panel.place)


