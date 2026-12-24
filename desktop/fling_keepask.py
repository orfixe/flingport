# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Before FlingPort turns off a TV's network sleep (fling_keepawake) it asks, once for each TV.

They are settings of the person's TV, and the TV then uses a little more power in standby. The question stands where
"Turn on Wireless debugging on the TV?" does (fling_wifiadb): a line in the panel, there when the panel opens, about
the chosen TV only. Until the answer nothing is written to that TV, and after a no nothing ever is.
Settings → "Wake the TV over the network" (conf "tv_keep_net") is the switch over all of it: off, nobody is asked and
nothing is written. Turned on there by hand, it is a yes for the TV that is chosen then.

Kept in conf "keep_net": {the TV's own id, hashed (fling_wifiadb): {"say": "yes" | "no", "asked": the panel had its
line on the screen}}. conf "keep_net_before": the addresses FlingPort had ADB with before it began to ask (1.1.1).
Their TVs were kept reachable all along: a yes without a question, so that nothing changes for them."""
from __future__ import annotations

from PyQt6.QtCore import QTimer

import fling_keepawake as KA
import fling_wifiadb as WFA

F = None                        # the fling_app module, set by it
CONF, BEFORE = "keep_net", "keep_net_before"

ASK = "Оставлять этот ТВ на связи во сне?"
WHY = ("FlingPort может выключить на ТВ сон сети, чтобы его можно было включить отсюда. В режиме ожидания ТВ будет "
       "тратить чуть больше энергии. Изменить можно в настройках.")
YES, NO = "Оставлять на связи", "Не менять"
PHRASES = [
    (ASK, "Keep this TV reachable while it sleeps?"),
    (WHY, "FlingPort can turn off the TV's network sleep, so that it can be turned on from here. In standby the TV "
          "then uses a little more power. You can change this in Settings."),
    (YES, "Keep reachable"),
    (NO, "Leave as it is"),
]

# the TV's own id, as fling_wifiadb reads it; that module's question is for the chosen TV alone, so not its line
_READ = "echo id=$(settings get secure android_id); echo sn=$(getprop ro.serialno)"

TVS: dict[str, str] = {}        # address → the id of the TV whose ADB came up there


def start(conf: dict) -> None:
    """Once, with the first start of a version that asks: whom FlingPort had ADB with until now."""
    if not isinstance(conf.get(BEFORE), list):
        conf[BEFORE] = sorted({ip for k in ("adb_ports", "macs", "adb_wifi_checked")
                               for ip in (conf.get(k) or ()) if isinstance(ip, str)})


def forget(ip: str) -> None:
    """The link to this address is gone: what answers there next may be another TV."""
    TVS.pop(ip, None)


def _all(conf: dict) -> dict:
    d = conf.get(CONF)
    return d if isinstance(d, dict) else {}


def entry(conf: dict, tv: str) -> dict:
    e = _all(conf).get(tv)
    return e if isinstance(e, dict) else {}


def _keep(state, tv: str, **now) -> None:
    with F._CONF_LOCK:
        d = state.conf[CONF] = dict(_all(state.conf))
        d[tv] = {k: v for k, v in {**entry(state.conf, tv), **now}.items() if v}
    F.save_conf(state.conf)


def _id(ip: str) -> str:
    """Blocking: which TV answers there. One that doesn't say is known by its address."""
    try:
        r = F.adb_cmd(ip, ["shell", _READ], timeout=8)
        return (WFA._facts(r.stdout)["id"] or "at " + ip) if r.returncode == 0 else ""
    except Exception:
        return ""


def _on(conf: dict) -> bool:
    return bool(conf.get("tv_keep_net", True))


def came_up(state, ip: str) -> bool:
    """A worker thread, as this TV's ADB comes up. It is asked who it is; nothing is written here.
    True: its network sleep may be turned off now (said so, or kept reachable since before the question)."""
    conf = state.conf
    if not _on(conf):
        return False
    tv = _id(ip)
    if not tv:
        return False
    old = conf.get(BEFORE) if isinstance(conf.get(BEFORE), list) else []
    if ip in old:
        if not entry(conf, tv).get("say"):
            _keep(state, tv, say="yes")
        with F._CONF_LOCK:                                   # known by itself now: the address may go to another TV
            conf[BEFORE] = [a for a in old if a != ip]
    TVS[ip] = tv
    state.bridge.call.emit(state.changed.emit)               # the panel's line, if this one is to be asked about
    return allowed(conf, ip)


def allowed(conf: dict, ip: str) -> bool:
    """Without asking the TV again: the switch is on and the TV that came up at this address has its yes."""
    tv = TVS.get(ip)
    return bool(tv) and _on(conf) and entry(conf, tv).get("say") == "yes"


def _apply(state, ip: str, tv: str) -> list:
    """Blocking: to the very TV the yes was given for, if it is still at this address."""
    if _id(ip) != tv or not allowed(state.conf, ip):
        return []
    done = KA.keep(lambda a, t: F.adb_cmd(ip, a, timeout=t), ip)
    print(f"keepawake: {ip} {done or 'nothing to change'}, as allowed", flush=True)
    return done


def view(state) -> str | None:
    """The chosen TV's id while it waits for an answer; None: nothing to ask."""
    tv = TVS.get(state.ip) if WFA._linked(state) and _on(state.conf) else None
    return tv if tv and not entry(state.conf, tv).get("say") else None


def answer(state, tv: str, yes: bool) -> None:
    """The person pressed a button of the line about this very TV."""
    if view(state) != tv:
        return                                               # another TV is chosen by now
    ip = state.ip
    _keep(state, tv, say="yes" if yes else "no", asked=True)
    state.changed.emit()
    if yes:
        state.bg(lambda: _apply(state, ip, tv))


def switched_on(state) -> None:
    """Settings: the switch turned on by hand. For the TV that is chosen it is the answer, and goes to it now.
    (Its ADB may have come up with the switch off: then nobody asked it who it is.)"""
    ip = state.ip
    if not WFA._linked(state):
        return

    def work():
        tv = TVS.get(ip) or _id(ip)
        if tv:
            TVS[ip] = tv
            _keep(state, tv, say="yes", asked=True)
            _apply(state, ip, tv)
    state.bg(work, lambda r, e: state.changed.emit())


class Line(WFA.Line):
    """The line "Wireless debugging" has in the panel, with this question in it."""

    def __init__(self, state):
        super().__init__(state, asks=True)
        for b, on in ((self.yes, True), (self.no, False)):
            b.clicked.disconnect()
            b.clicked.connect(lambda _=False, on=on: answer(self.state, self.tv, on))

    def sync(self) -> bool:
        tv = view(self.state)
        key = (tv, (self.state.device or {}).get("name")) if tv else None
        if key == self._key:
            return False
        self._key = key
        if key is None:
            self.hide()
            return True
        self.tv, name = key
        self.text.setText(f"{F.tr(ASK)}\n{F.tr(WHY)}")
        self.yes.setText(YES); self.no.setText(NO)
        self.setAccessibleName(self.text.text())
        for b in (self.yes, self.no):
            b.setAccessibleName(f"{b.text()}: {name}" if name else b.text())
            b.setAccessibleDescription(self.text.text())
        self.show()
        return True


class PanelLine:
    """The panel's: decided when the panel opens, as fling_wifiadb.PanelLine is."""

    def __init__(self, panel):
        self.panel, self.state = panel, panel.state
        self.line = Line(panel.state)
        self.box = F.padded(self.line, F.EDGE_KEY, 8, F.EDGE_KEY, 0)
        self.box.hide()
        self.tv = None                                       # whom this opening asks about
        self._seen = QTimer(self.box, singleShot=True, interval=WFA.SEEN_S * 1000)
        self._seen.timeout.connect(self._was_seen)

    def opening(self) -> None:
        s, tv = self.state, view(self.state)
        free = not s.last_error and s.tv_pairing == "idle" and s.panel != "casting" and not s.cast_in_flight
        self.tv = tv if tv and free and not entry(s.conf, tv).get("asked") else None
        self._seen.start() if self.tv else self._seen.stop()

    def _was_seen(self) -> None:
        if self.tv and view(self.state) == self.tv and self.panel.can_tell() and self.box.isVisible():
            _keep(self.state, self.tv, asked=True)           # the panel doesn't ask again; Settings has the switch

    def closed(self) -> None:
        self.tv = None
        self._seen.stop()

    def due(self) -> bool:
        return self.tv is not None and view(self.state) == self.tv

    def sync(self) -> None:
        on = self.panel.offers.shows("keep")                 # one offer at a time (fling_offers)
        if on:
            self.line.sync()
            self.line.fit(self.panel.body_w - 2 * F.EDGE_KEY)
        elif self.tv is not None and view(self.state) != self.tv:   # answered, or another TV: over for this opening
            self.closed()
        if self.box.isHidden() == on:
            self.box.setVisible(on)
            QTimer.singleShot(0, self.panel.place)
