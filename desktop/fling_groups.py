# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Several TVs at once: quieter, louder, one level, mute, pause, off, with the result of each.

The panel's remote belongs to the chosen TV. Here every TV gets a short connection of its own, on a
thread of its own, over what FlingPort already may use for it: the paired Android TV remote, ADB, a
Samsung's token, an LG's key, or the open interfaces of Roku, Philips, Panasonic, Kodi, DLNA and
Chromecast. One that is off or away costs the others nothing. Nothing here asks a TV for a new
permission, turns a TV on, or searches the network, and nothing plays in step on several TVs.

A key that only toggles is sent when the TV has said which state it is in; when it can't say, the
result is "can't do this" and not a guess that would unmute one TV or wake another.

fling.json: "tv_group": [{"name", "ip", "mac", "uuid"}, …], the TVs ticked in the window.
"""
from __future__ import annotations

import asyncio
import json
import re
import threading
import time
import urllib.parse

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QGridLayout, QWidget

import fling_keys as KV
import fling_nettv as NT
import fling_samsung as SV
import fling_smallfit as SF
import fling_tvaudio as TA

F = None          # the fling_app module (bind)
R = None          # fling_remote

UNKNOWN = "?"                 # awake(): the TV answers, and has no word for on or off
STEP = 5                      # points of the volume for "quieter" / "louder"
ONE_TV_S = 20.0               # a TV that hasn't finished by then has not answered
WAITING = 5                   # commands kept for a TV that is still busy with the last one
CONNECT_S = 6.0
AIM_S = 20.0                  # a level still on its way to the TV behind the box after this is not counted from
MUTE_S = 5.0                  # that TV shows its mute by then
URI_PAUSE = "ssap://media.controls/pause"

COMMANDS = ("down", "up", "set", "mute", "unmute", "pause", "off")
SOUND = ("down", "up", "set", "mute", "unmute")
# result → what the person reads beside the TV's name
WORDS = {"ok": "Готово", "busy": "…", "silent": "Не отвечает", "off": "Уже выключен", "cant": "Этого не умеет",
         "unpaired": "Не связан.", "failed": "Не получилось"}

PHRASES = [
    ("Несколько ТВ", "Several TVs"),
    ("Отметьте телевизоры. Команда уйдёт на все сразу.", "Tick the TVs. A command goes to all of them at once."),
    ("Сначала отметьте телевизоры.", "Tick the TVs first."),
    ("Уже выключен", "Already off"), ("Этого не умеет", "Can't do this"), ("Не получилось", "Didn't work"),
    ("Вернуть звук", "Unmute"),
    ("Отправлено", "Sent"), ("Не принято: ТВ занят", "Not taken: the TV is busy"),
    ("Отмеченные телевизоры не в сети.", "The ticked TVs are offline."),
]


def bind(app, remote) -> None:
    global F, R
    F, R = app, remote
    have = {ru for ru, _ in app.EN_PHRASES}
    app.EN_PHRASES.extend(p for p in PHRASES if p[0] not in have)


# ---------------------------------------------------------------- which TV is meant

def ref(d: dict) -> dict:
    """What a TV is known by later, when the router has given it another address."""
    return {k: d[k] for k in ("name", "ip", "mac", "uuid", "udn") if d.get(k)}


def same_tv(a: dict, b: dict) -> bool:
    """One TV for sure: by its ids; one that tells none, by address, name and make together."""
    same = F.same_device(a, b)
    if same is not None:
        return same
    return a.get("ip") == b.get("ip") and a.get("name") == b.get("name") and \
        ("kind" not in a or "kind" not in b or a["kind"] == b["kind"])


def find_tv(devices, want: dict, current: dict | None = None) -> dict | None:
    """The TV in the list that `want` means: by its MAC or Cast id; else at its address under its
    name; else the only one with that name. Two TVs of one name and nothing else to tell them
    apart: the chosen one if it is one of them, otherwise none, because a scene that turns off the
    wrong TV is worse than one that doesn't start."""
    devices = [d for d in devices if isinstance(d, dict) and d.get("ip")]
    by_id = [d for d in devices if F.same_device(want, d)]
    if len(by_id) == 1:
        return by_id[0]
    named = [d for d in devices if d.get("name") == want.get("name") and F.same_device(want, d) is not False]
    hit = [d for d in named if d["ip"] == want.get("ip")] or named
    if len(hit) == 1:
        return hit[0]
    return next((d for d in hit if d["ip"] == (current or {}).get("ip")), None)


# ---------------------------------------------------------------- one TV, blocking (worker threads only)

class Said(Exception):
    """A result that isn't "ok": one of WORDS."""


def _sam(conf: dict) -> dict:
    return conf.get("samsung") or {}


def adb_ready(ip: str) -> bool:
    """ADB to this TV is to be counted on (State.adb_ok, for a TV that isn't the chosen one)."""
    hit = F._ADB_HOST.get(ip)
    return bool(hit) and F.P.adb_available() and F.adb_usable(hit[0], ip in F._ADB_HELD, F._ADB_FAILS.get(ip, 0))


def _philips_base(tv: dict) -> str:
    return f"http://{tv['ip']}:1925/{tv.get('api') or 1}/"


def _get(url: str, timeout: float = 2.5) -> str:
    return NT.http("GET", url, timeout=timeout).decode("utf-8", "replace")


def _webos(tv: dict, conf: dict, work):
    """work(request) over a socket of its own. Said("unpaired") without a key: asking without one
    would put a question on the TV's screen."""
    if not NT._webos_key(tv, _sam(conf)):
        raise Said("unpaired")
    got = NT._webos(tv, _sam(conf), lambda req: (work(req),), timeout=5.0)
    if got is None:
        raise Said("silent")
    return got[0]


def awake(tv: dict, conf: dict):
    """True: on · False: standby · UNKNOWN: answers but doesn't say · None: no answer. Only asks."""
    kind, ip = tv.get("kind"), tv.get("ip")
    try:
        if kind == "samsung":
            i = SV.device_info(ip, 2.0)
            return None if i is None else i.get("power") == "on"
        if kind == "webos":
            def ask(req):
                p = req(NT.URI_POWER)
                if p:
                    return NT.webos_is_on(p)
                p = req(NT.URI_FRONT)                  # an older set: one in standby has no app on the screen
                return bool(p.get("appId")) if p else UNKNOWN
            return _webos(tv, conf, ask)
        if kind == "roku":
            xml = _get(f"http://{ip}:8060/query/device-info")
            mode = NT._tag(xml, "power-mode").lower()
            return UNKNOWN if not mode else mode in ("poweron", "headless")
        if kind == "philips":
            try:
                on = NT.philips_power(_get(_philips_base(tv) + "powerstate"))
            except NT.Refused:                         # API 1 has no such page: it answered all the same
                on = None
            return UNKNOWN if on is None else on
        if kind == "viera":
            on = NT.viera_on(ip)
            return UNKNOWN if on is None else on and not NT.viera_going_off(ip)
        if kind == "kodi":
            NT.kodi_call(ip, int(tv.get("port") or NT.KODI_PORTS[0]), "JSONRPC.Ping", None, NT._kodi_auth(_sam(conf), ip))
            return UNKNOWN
        if kind in NT.PORTS:
            return UNKNOWN if any(NT._open(ip, p, 1.0) for p in NT.PORTS[kind]) else None
        r = F.adb_cmd(ip, ["shell", "dumpsys power | grep mWakefulness="], timeout=6)
        m = re.search(r"mWakefulness=(\w+)", r.stdout or "")
        return m[1] in ("Awake", "Dreaming") if m else None
    except Exception:
        return None


def wont_say(tv: dict) -> bool:
    """Known without asking: this TV can't tell whether it is on, and its "off" toggles."""
    return tv.get("kind") == "philips" and tv.get("api") == 1


def doubtful(tv: dict, on) -> bool:
    """"Off" could turn this TV on: it doesn't say whether it is on, and all there is toggles (or, on an LG,
    wakes it from standby). `on`: awake(). A Samsung without PowerState that answers is taken for on, except
    while that can be its afterglow."""
    kind = tv.get("kind")
    return kind in ("philips", "viera", "webos") and on == UNKNOWN or \
        kind == "samsung" and on is True and SV.afterglow(tv.get("ip"))


def _backend(tv: dict):
    be = TA.backend(tv.get("kind"))
    if be is None:
        raise Said("cant")
    return be


def _read(tv: dict, conf: dict):
    be = _backend(tv)
    return be.read(tv, _sam(conf)) if be.can_read else None


def set_level(tv: dict, conf: dict, pct: int) -> bool:
    """The volume of a TV with a network remote of its own, 0–100. False: it didn't take it."""
    be = TA.backend(tv.get("kind"))
    return bool(be and be.can_set and be.set(tv, _sam(conf), max(0, min(100, int(pct)))))


def _samsung_key(tv: dict, conf: dict, name: str):
    """One key over a connection of its own, with the token the TV gave FlingPort before."""
    token = KV.fetch(KV.store(_sam(conf), "tokens"), tv)
    if not token:
        raise Said("unpaired")                         # without it the TV would ask "Allow?"
    import base64
    q = urllib.parse.urlencode({"name": base64.b64encode(F.P.CLIENT_NAME.encode()).decode(), "token": token})
    deadline = time.monotonic() + CONNECT_S
    try:
        ws = NT._Ws.open(tv["ip"], SV.WS_PORT_TLS, True, deadline, f"{SV.CHANNEL}?{q}")
    except (OSError, ValueError):
        raise Said("silent") from None
    try:
        while True:
            m = NT.loads(ws.recv(deadline) or "{}")
            ev = m.get("event") if isinstance(m, dict) else None
            if ev == "ms.channel.connect":
                break
            if ev == "ms.channel.unauthorized":
                raise Said("unpaired")
            if ev == "ms.channel.timeOut" or not m:
                raise Said("silent")
        ws.send(json.dumps({"method": "ms.remote.control", "params": {
            "Cmd": "Click", "DataOfCmd": name, "Option": "false", "TypeOfRemote": "SendRemoteKey"}}))
        if name == "KEY_POWER":
            SV.power_sent(tv["ip"])
        time.sleep(0.3)                                # closed at once, some sets drop the key
    except (OSError, ValueError):
        raise Said("silent") from None
    finally:
        ws.close()


def _http_key(tv: dict, code: int):
    ip, kind = tv["ip"], tv["kind"]
    if kind == "roku":
        NT.http("POST", f"http://{ip}:8060/keypress/{NT.ROKU_KEYS[code]}", "", timeout=3)
    elif kind == "philips":
        NT.http("POST", _philips_base(tv) + "input/key", json.dumps({"key": NT.PHILIPS_KEYS[code]}),
                "application/json", timeout=3)
    else:
        head, body = NT.soap(NT.VIERA_NRC, "X_SendKey", X_KeyEvent=NT.VIERA_KEYS[code])
        NT.http("POST", f"http://{ip}:55000/nrc/control_0", body, 'text/xml; charset="utf-8"', {"SOAPACTION": head}, timeout=3)


def _own_remote(tv: dict, conf: dict, cmd: str, level: int, hub=None):
    """A Samsung, LG, Roku, Philips, Panasonic, Kodi or DLNA."""
    kind = tv["kind"]
    if kind not in ("samsung", "webos", "roku", "philips", "viera", "kodi", "dlna"):
        raise Said("cant")
    if hub is not None and hub.off_lately(tv["ip"]):
        raise Said("off")                              # it answers for a minute after "off", and says "on"
    on = awake(tv, conf)
    if on is None:
        raise Said("unpaired" if kind == "webos" and not NT._webos_key(tv, _sam(conf)) else "silent")
    if on is False:
        raise Said("off")
    if cmd == "off":
        if doubtful(tv, on):
            raise Said("cant")                         # its key toggles, and nobody knows which way
        if kind == "samsung":
            _samsung_key(tv, conf, "KEY_POWER")
        elif kind == "webos":
            if _webos(tv, conf, lambda req: req(NT.URI_OFF)) is None:
                raise Said("failed")
        elif kind == "viera":
            _http_key(tv, 223)
            NT.viera_power_sent(tv["ip"], True)
        elif kind in ("roku", "philips"):
            _http_key(tv, 223)
        else:
            raise Said("cant")
    elif cmd == "pause":
        if kind == "samsung":
            _samsung_key(tv, conf, "KEY_PAUSE")
        elif kind == "webos":
            if _webos(tv, conf, lambda req: req(URI_PAUSE)) is None:
                raise Said("failed")
        elif kind in ("philips", "viera"):
            if 127 not in (NT.PHILIPS_KEYS if kind == "philips" else NT.VIERA_KEYS):
                raise Said("cant")
            _http_key(tv, 127)
        elif kind == "kodi":
            def call(method, params=None):
                return NT.kodi_call(tv["ip"], int(tv.get("port") or NT.KODI_PORTS[0]), method, params,
                                    NT._kodi_auth(_sam(conf), tv["ip"]))
            for p in call("Player.GetActivePlayers") or []:
                call("Player.PlayPause", {"playerid": p["playerid"], "play": False})
        elif kind == "dlna":
            r = NT.dlna_renderer(tv["ip"], tv.get("location") or "", 3.5)
            if not r:
                raise Said("silent")
            head, body = NT.soap(r["avt_service"], "Pause", InstanceID=0)
            NT.http("POST", r["avt"], body, 'text/xml; charset="utf-8"', {"SOAPACTION": head}, timeout=3)
        else:
            raise Said("cant")                         # a Roku's one key plays as well as pauses
    elif cmd in ("mute", "unmute"):
        want, now = cmd == "mute", _read(tv, conf)
        if now is None:
            raise Said("cant")
        if now[1] != want:
            if kind == "samsung":
                TA._soap(tv["ip"], "SetMute", extra=f"<DesiredMute>{int(want)}</DesiredMute>")
            elif not _backend(tv).key(tv, _sam(conf), 164):
                raise Said("failed")
    else:
        be, sam = _backend(tv), _sam(conf)
        if cmd in ("up", "down"):
            now = _read(tv, conf)
            if now is None:                            # no level (a Roku): one press of its key
                if not be.key(tv, sam, 24 if cmd == "up" else 25):
                    raise Said("failed")
                return
            level = max(0, min(100, now[0] + (STEP if cmd == "up" else -STEP)))
        elif not be.can_set:
            raise Said("cant")
        if not be.set(tv, sam, level):
            raise Said("failed")


async def _android(r, cmd: str, level: int):
    """`r`: a connected Android TV remote. True: the TV showed that it is done."""
    if r.is_on is False:
        raise Said("off")
    if cmd == "off":
        r.send_key_command(223 if r.is_on is None else 26)      # POWER toggles: only at a TV that says "on"
        for _ in range(30):
            if not r.is_on:
                return r.is_on is False
            await asyncio.sleep(0.2)
        raise Said("failed")
    if cmd == "pause":
        return r.send_key_command(127)                          # MEDIA_PAUSE never plays
    for _ in range(20):                                         # the level comes a moment after the link
        if (r.volume_info or {}).get("max"):
            break
        await asyncio.sleep(0.1)
    v = r.volume_info or {}
    top = v.get("max")
    if cmd in ("mute", "unmute"):
        if not top:
            raise Said("cant")
        if bool(v.get("muted")) == (cmd == "mute"):
            return True
        r.send_key_command(164)
        return None
    if not top:                                                 # a soundbar, HDMI-CEC: keys and no level
        if cmd == "set":
            raise Said("cant")
        return r.send_key_command(24 if cmd == "up" else 25)
    step = max(1, round(top * STEP / 100))
    want = round(top * level / 100) if cmd == "set" else v["level"] + (step if cmd == "up" else -step)
    want, stuck = max(0, min(top, want)), 0
    for _ in range(2 * top):
        now = (r.volume_info or {}).get("level")
        if now is None or now == want:
            return now is not None
        r.send_key_command(24 if want > now else 25)
        for _ in range(20):                                     # the next step once it has answered
            await asyncio.sleep(0.02)
            if (r.volume_info or {}).get("level") != now:
                stuck = 0
                break
        else:
            stuck += 1
            if stuck >= 3:
                raise Said("failed")
    return None


def _over_remote(atv, ip: str, cmd: str, level: int):
    """Over the paired Android TV remote: the panel's session if it is this TV's, else a short one."""
    async def run():
        live = atv.remote if atv.connected and atv.host == ip else None
        r = live
        if r is None:
            await atv._who(ip)
            secret = KV.VAULT.secret("atv", ip)
            if not secret:                                      # another TV has this address now
                raise Said("unpaired")
            r = atv._make(ip, secret)
        try:
            if live is None:
                await asyncio.wait_for(r.async_connect(), CONNECT_S)
            done = await _android(r, cmd, level)
            if live is None:
                await asyncio.sleep(0.3)                        # let the last key go before the goodbye
            return done
        finally:
            if live is None:
                r.disconnect()
    fut = asyncio.run_coroutine_threadsafe(run(), atv.loop)
    try:
        return fut.result(ONE_TV_S - 1)
    finally:
        fut.cancel()


def _over_adb(ip: str, tv: dict, conf: dict, cmd: str, level: int):
    on = awake(tv, conf)
    if on is None:
        raise Said("silent")
    if on is False:
        raise Said("off")
    if cmd == "set":
        F.adb_set_volume(ip, level)
        return
    code = {"off": 223, "pause": 127, "up": 24, "down": 25}.get(cmd)
    if code is None:
        raise Said("cant")
    if F.adb_cmd(ip, ["shell", "input", "keyevent", str(code)], timeout=8).returncode != 0:
        raise Said("silent")


def _over_cast(ip: str, cmd: str, level: int):
    args = {"pause": ["pause"], "set": ["volume", str(level)], "up": ["volumeup", str(STEP)],
            "down": ["volumedown", str(STEP)], "mute": ["volumemute", "True"], "unmute": ["volumemute", "False"]}.get(cmd)
    if args is None:
        raise Said("cant")
    F.catt_run(["-d", ip, *args], timeout=15)


def drive(state, tv: dict, cmd: str, level: int = 0, told: dict | None = None) -> str:
    """One command to one TV. Returns a key of WORDS, never raises. `told` gets "confirmed" when the
    TV itself showed that it is done; without it "ok" means it was told."""
    ip, conf = tv["ip"], state.conf
    try:
        if SV.is_sv(tv):
            _own_remote(tv, conf, cmd, level, state.sv)
        elif state.atv.paired(ip):
            if _over_remote(state.atv, ip, cmd, level) and told is not None:
                told["confirmed"] = True
        elif adb_ready(ip):
            _over_adb(ip, tv, conf, cmd, level)
        elif cmd == "off" and ip in state._atv_seen():
            return "unpaired"                          # an Android TV: with its remote it could
        else:
            _over_cast(ip, cmd, level)
        return "ok"
    except Said as e:
        return str(e)
    except NT.Refused:
        return "failed"
    except Exception as e:                             # the log has it, the person gets the plain word
        print(f"group: {cmd}: {type(e).__name__}: {e}", flush=True)
        return "unpaired" if type(e).__name__ == "InvalidAuth" else "silent"


# ---------------------------------------------------------------- the group (on State)

class Group(QObject):
    """The ticked TVs and what became of the last command on each. Results come one by one, and each
    belongs to one command on one TV: a late one doesn't speak for the command given after it."""
    changed = pyqtSignal()
    _came = pyqtSignal(object, str)

    def __init__(self, state):
        super().__init__(state)
        self.s = state
        self.results: dict = {}                        # ip → a key of WORDS
        self.told: dict = {}                           # ip → {"op", "state", "why"} of the last command, see status()
        self.cancelled: dict = {}                      # ip → name: unticked while commands waited for it
        self.command = ""
        self.why = ""                                  # why run() said False: "none" ticked | "away" | "busy"
        self._op = 0
        self._busy: dict = {}                          # ip → the job running on it
        self._queue: dict = {}                         # ip → [job], in the order they were given
        self._aim: dict | None = None                  # the level the TV behind the chosen box is on its way to
        self._hush: dict | None = None                 # the mute key it has been sent, not seen on it yet
        self._came.connect(self._on_result)
        self._unsure: dict | None = None               # a mute key the TV never showed: not to be sent once more
        self._look = QTimer(self, interval=250)
        self._look.timeout.connect(self._watch)

    # ---- which TVs
    def choices(self) -> list[dict]:
        return [d for d in self.s.devices if not SV.is_miracast(d)]

    def _saved(self) -> list[dict]:
        saved = self.s.conf.get("tv_group")
        return [d for d in saved if isinstance(d, dict)] if isinstance(saved, list) else []

    def _find(self, want: dict) -> dict | None:
        """Its entry in the list now, for sure: not another TV of the same name."""
        d = find_tv(self.choices(), want)
        return d if d is not None and same_tv(want, d) else None

    def tvs(self) -> list[dict]:
        out = []
        for want in self._saved():
            d = self._find(want)
            if d is not None and d not in out:
                out.append(d)
        return out

    def absent(self) -> list[dict]:
        """Ticked, and not on the list now: they stay ticked and get nothing."""
        return [w for w in self._saved() if self._find(w) is None]

    def tick(self, tv: dict, on: bool):
        """Only this TV's own tick changes: one that is not on the list at the moment keeps its."""
        kept = [ref(self._find(w) or w) for w in self._saved() if not same_tv(w, tv)]
        self.s.conf["tv_group"] = kept + ([ref(tv)] if on else [])
        ip = tv.get("ip")
        self.results.pop(ip, None)
        self.told.pop(ip, None)                        # what is on its way to it can't be called back, only not shown
        self.cancelled.pop(ip, None)
        if not on:
            self._drop(tv)
        F.save_conf(self.s.conf)
        self.changed.emit()

    def _drop(self, tv: dict):
        """What waited for a TV that was unticked goes nowhere, also when it is ticked again."""
        ip = tv.get("ip")
        jobs = self._queue.get(ip) or []
        if jobs:
            self._queue[ip] = []
            self.cancelled[ip] = tv.get("name") or ip
        for q in self._queue.values():
            for job in q:
                job["also"] = [d for d in job["also"] if d["ip"] != ip]
        for job in jobs:                               # its sound was to come from a TV that is still ticked
            for d in job["also"]:
                self._offer(self._job(job["op"], d, job["cmd"], job["level"]))

    # ---- commands
    def run(self, cmd: str, level: int = 0) -> bool:
        """True: some TV takes it; returns at once, the results follow. False: none does (`why`)."""
        tvs = self.tvs()
        if cmd not in COMMANDS or not tvs:
            self.why = "away" if cmd in COMMANDS and self._saved() else "none"
            return False
        self._op += 1
        self.command, self.results, self.told, self.cancelled = cmd, {}, {}, {}
        for tv in tvs:
            self.results[tv["ip"]] = "busy"
            self.told[tv["ip"]] = {"op": self._op, "state": "waiting", "why": ""}
        taken = [self._offer(self._job(self._op, tv, cmd, level, also)) for tv, also in self._once(cmd, tvs)]
        self.why = "" if any(taken) else "busy"
        self.changed.emit()
        return any(taken)

    @staticmethod
    def _job(op: int, tv: dict, cmd: str, level: int, also=()) -> dict:
        return {"op": op, "ip": tv["ip"], "tv": dict(tv), "cmd": cmd, "level": level, "also": list(also)}

    def _once(self, cmd: str, tvs: list[dict]) -> list[tuple[dict, list[dict]]]:
        """Who gets it, and who hears of the result. A box and the TV it is plugged into have one
        sound: ticked both, one volume command used to change it twice."""
        out = [(tv, []) for tv in tvs]
        for box in tvs if cmd in SOUND else ():
            tv = self._behind(box, [d for d in tvs if SV.is_sv(d)])
            if tv is None:
                continue
            does, hears = (box, tv) if self._by_slider(box, cmd) else (tv, box)
            also = next((a for d, a in out if d is does), None)
            if also is not None:
                also.append(hears)
                out = [(d, a) for d, a in out if d is not hears]
        return out

    def _behind(self, box: dict, tvs: list[dict]) -> dict | None:
        """The one of `tvs` this box plays through, as far as FlingPort knows."""
        if SV.is_sv(box) or not tvs:
            return None
        if box["ip"] == self.s.ip:
            tva = self.s.tva
            t = (tva.tv() or tva.lost()) if hasattr(tva, "tv") else None
            if t:
                return next((d for d in tvs if d["ip"] == t.get("ip") or F.same_device(d, t)), None)
            if hasattr(tva, "mode") and tva.mode() == "cec":      # the box passes its keys on to the TV
                near = {c.get("ip") for c in tva.candidates()}
                fit = [d for d in tvs if d["ip"] in near]
                return fit[0] if len(fit) == 1 else None
            return None
        prefs = self.s.conf.get("tv_prefs")
        mine = prefs.get(R.tv_key(self.s.conf, box)) if isinstance(prefs, dict) else None
        pref = mine.get("audio_tv") if isinstance(mine, dict) else None
        return next((d for d in tvs if pref and pref in (d["ip"], d.get("mac"))), None)

    def _by_slider(self, tv: dict, cmd: str) -> bool:
        """The chosen TV is a box and the TV behind it is what is heard, as with the panel's slider: also
        while that TV doesn't answer (then it is refused, the box's own volume is not turned instead)."""
        tva = self.s.tva
        return cmd in SOUND and tv["ip"] == self.s.ip and not SV.is_sv(tv) and \
            bool(tva.active() or hasattr(tva, "takes") and tva.takes())

    def _offer(self, job: dict) -> bool:
        """One at a time to a TV, in the order they were given. False: refused, and said so."""
        ip = job["ip"]
        if ip not in self._busy:
            self._begin(job)
            return True
        q = self._queue.setdefault(ip, [])
        last = q[-1] if q else self._busy[ip]
        if job["cmd"] == last["cmd"] == "off":         # already on its way: never a second power key
            last["op"] = job["op"]
            return True
        # "off" always has a place: it is the last one, and the one not to lose
        if (q and last["cmd"] == "off") or (len(q) >= WAITING and job["cmd"] != "off"):
            self._tell(job, "failed", "refused", "queue")
            return False
        q.append(job)
        return True

    def _begin(self, job: dict):
        if self._by_slider(job["tv"], job["cmd"]):
            self._sound(job)
            return
        if job["also"]:
            # the TV behind the box was known when this was given and isn't now: the TV itself takes it
            tv = next((d for d in job["also"] if SV.is_sv(d)), None)
            if tv is not None and not SV.is_sv(job["tv"]):
                rest = [d for d in job["also"] if d is not tv] + [job["tv"]]
                self._offer(self._job(job["op"], tv, job["cmd"], job["level"], rest))
                return
        self._start(job)

    def _start(self, job: dict):
        s = self.s
        self._busy[job["ip"]] = job
        QTimer.singleShot(int(ONE_TV_S * 1000), lambda: self._on_result(job, "silent"))
        threading.Thread(target=lambda: self._came.emit(job, drive(s, dict(job["tv"]), job["cmd"], job["level"], job)),
                         daemon=True, name="fling-group").start()

    def _on_result(self, job, res: str):
        ip = job["ip"]
        if self._busy.get(ip) is not job:
            return                                     # given up on already
        del self._busy[ip]
        if job["cmd"] == "off" and res == "ok" and job["tv"].get("kind") == "samsung" and SV.SAYS_POWER.get(ip) is False:
            self.s.sv._off_marked(ip)                  # it says "on" from standby: not a second power key
        q = self._queue.setdefault(ip, [])
        self._tell(job, res)
        if res in ("silent", "off", "unpaired"):       # what waited for it goes nowhere either
            for waited in q:
                self._tell(waited, res)
            q.clear()
        while q and ip not in self._busy:
            nxt = q.pop(0)
            now = next((d for d in self.tvs() if d["ip"] == ip and same_tv(nxt["tv"], d)), None)
            if now is None:                            # gone from the list, or its address is another TV's
                self._tell(nxt, "failed", "refused", "gone")
            else:
                self._begin(dict(nxt, tv=dict(now)))
        self.changed.emit()

    def _tell(self, job: dict, res: str, state: str = "", why: str = ""):
        """`res` is what became of this command, on this TV and on those that share its sound."""
        if not state:
            state = {"ok": "confirmed" if job.get("confirmed") else "sent", "silent": "unknown", "off": "confirmed",
                     "busy": "waiting"}.get(res, "refused")
        for ip in (job["ip"], *(d["ip"] for d in job["also"])):
            if self.told.get(ip, {}).get("op") == job["op"]:       # not of a command given since, nor of an unticked TV
                self.results[ip] = res
                self.told[ip] = {"op": job["op"], "state": state, "why": why}

    # ---- the TV behind the chosen box: over the slider's own way, which answers later
    def _heard(self) -> tuple:
        """Whose sound it is now."""
        tva = self.s.tva
        return self.s.ip, ((tva.tv() if hasattr(tva, "tv") else None) or {}).get("ip")

    def _sound(self, job: dict):
        """Clicks add up: each starts from the level the one before it asked for, not from the one the TV
        has shown so far."""
        tva, cmd, step = self.s.tva, job["cmd"], STEP if job["cmd"] == "up" else -STEP
        if cmd in ("mute", "unmute"):
            self._quiet(job, cmd == "mute")
            return
        aim = self._aim
        if aim and (aim["of"] != self._heard() or time.monotonic() > aim["until"]):
            aim = None
        self._aim = new = {"of": self._heard(), "job": job, "until": time.monotonic() + AIM_S, "level": None, "by": 0}

        def done(ok):
            if self._aim is new:
                self._aim = None
            if ok is not None:                         # None: a newer level, or another TV: nothing to say of this one
                self._tell(dict(job, confirmed=True), "ok" if ok else "failed")
                self.changed.emit()
        going = aim["level"] if aim and aim["level"] is not None else aim and getattr(tva, "want", None)
        if cmd == "set" or going is not None or tva.active():
            base = 0 if cmd == "set" else going if going is not None else int(tva.volume()["level"])
            new["level"] = max(0, min(100, job["level"] if cmd == "set" else base + step))
            sent = tva.set_level(new["level"], done)
        else:                                          # its level isn't known now: asked first
            new["by"] = (aim["by"] if aim else 0) + step
            sent = tva.change(new["by"], done)
        if sent is False:
            if self._aim is new:
                self._aim = None
            self._tell(job, "failed")
        elif self._aim is new:                         # not answered at once
            self._tell(job, "ok")

    def _quiet(self, job: dict, want: bool):
        """The mute key only toggles: one at a time, and the next when the TV has shown the first."""
        tva, h = self.s.tva, self._hush
        v = tva.volume() if tva.active() else {}
        if h and h["of"] == self._heard():
            if h["next"] is not None:                  # the last wish counts
                self._tell(h["next"][0], "failed", "refused", "replaced")
            h["next"] = None if want == h["want"] else (job, want)
            if want == h["want"]:
                h["job"] = job
                self._tell(job, "ok")
            return
        u = self._unsure
        if u and (u["of"] != self._heard() or bool(v.get("muted")) == u["want"] or time.monotonic() > u["until"]):
            u = self._unsure = None
        if v.get("muted") is None or u:                # it doesn't say: a toggle would be a guess
            self._tell(job, "cant")
        elif bool(v["muted"]) == want:
            self._tell(dict(job, confirmed=True), "ok")
        else:
            self._hush = new = {"of": self._heard(), "want": want, "job": job, "next": None, "until": time.monotonic() + MUTE_S}

            def done(ok):
                if ok or self._hush is not new:        # it went out: _watch looks for it on the TV
                    return
                self._hush = None
                for j in (new["job"], *(new["next"] or ())[:1]):
                    self._tell(j, "failed")
                self.changed.emit()
            if tva.key(164, done) is False:
                self._hush = None
                self._tell(job, "failed")
            else:
                self._tell(job, "ok")
                self._look.start()

    def _watch(self):
        """The mute key went out: does the TV show it?"""
        tva, now, of = self.s.tva, time.monotonic(), self._heard()
        here = bool(tva.active())
        v = tva.volume() if here else {}
        h = self._hush
        if h:
            seen = h["of"] == of and here and v.get("muted") is not None and bool(v["muted"]) == h["want"]
            if h["of"] != of or seen or now >= h["until"]:
                self._hush = None
                if seen:
                    self._tell(dict(h["job"], confirmed=True), "ok")
                elif h["of"] == of:
                    self._unsure = {"of": of, "want": h["want"], "until": now + 60}
                if h["next"]:
                    if seen:
                        self._quiet(*h["next"])
                    else:
                        self._tell(h["next"][0], "cant")       # which state it is in, nobody knows
        if not self._hush:
            self._look.stop()
        self.changed.emit()

    def word(self, ip: str) -> str:
        """What the person reads beside the TV."""
        t = self.told.get(ip) or {}
        if ip in self.cancelled:
            return "Отменено."
        if t.get("why") == "queue":
            return "Не принято: ТВ занят"
        if self.results.get(ip) == "ok" and t.get("state") == "sent":
            return "Отправлено"
        return WORDS.get(self.results.get(ip), "")

    def status(self) -> dict | None:
        """For another program (GET /v1/status). "result" keeps its few words; "state" says how sure it is:
        waiting | sent (the TV was told) | confirmed (it shows it) | refused ("why": queue, gone, replaced) |
        unknown (no answer: it may have got it)."""
        if not self.command:
            return None
        names = {d["ip"]: d.get("name") or d["ip"] for d in self.s.devices}
        return {"command": self.command, "busy": bool(self._busy), "op": self._op,
                "tvs": [{"name": names.get(ip, ip), "ip": ip, "result": r, "command": self.command,
                         "state": (self.told.get(ip) or {}).get("state", ""), "why": (self.told.get(ip) or {}).get("why", "")}
                        for ip, r in self.results.items()],
                "cancelled": [{"name": n, "ip": ip} for ip, n in self.cancelled.items()],
                "absent": [str(d.get("name") or d.get("ip") or "?") for d in self.absent()]}


def forget(state, tv: dict) -> None:
    """The person took this TV off the list for good."""
    g = group(state)
    if any(same_tv(w, tv) for w in g._saved()):
        g.tick(tv, False)


def group(state) -> Group:
    g = getattr(state, "_tv_group", None)
    if g is None:
        g = state._tv_group = Group(state)
    return g


# ---------------------------------------------------------------- the window

class GroupWindow(QWidget):
    def __init__(self, state):
        super().__init__(None, Qt.WindowType.Window)
        self.s, self.g = state, group(state)
        T = F.T
        F.window_base(self, F.tr("Несколько ТВ"))
        v = SF.page(self)
        v.addWidget(F.label("Несколько ТВ", 17, weight=QFont.Weight.Bold))
        v.addWidget(F.label("Отметьте телевизоры. Команда уйдёт на все сразу.", 11.5, T.fg_a(0.6), wrap=True))
        self.rows = QGridLayout()
        self.rows.setHorizontalSpacing(12)
        self.rows.setVerticalSpacing(8)
        self.rows.setColumnStretch(0, 1)
        v.addLayout(self.rows)
        v.addStretch(1)
        self.msg = F.label("", 11, T.red, wrap=True)
        self.msg.hide()
        v.addWidget(self.msg)
        keys = (("Тише", "down"), ("Громче", "up"), ("Громкость…", "set"), ("Без звука", "mute"),
                ("Вернуть звук", "unmute"), ("Пауза", "pause"))
        flow = SF.Flow(even=3)
        for text, cmd in keys:
            flow.addWidget(F.small_button(text, lambda _=False, c=cmd: self.send(c)))
        v.addLayout(flow)
        self.off = F.small_button("Выключить", lambda: self.send("off"))
        v.addWidget(self.off)
        self.marks: dict = {}
        self._listed = None
        self.g.changed.connect(self.refresh)
        state.changed.connect(self.refresh)
        self.refresh()
        SF.open_at(F, self, 440)

    def refresh(self):
        # ticked and not on the list now: a row of its own, or there would be no way to take it out
        away = self.g.absent()
        tvs = [*self.g.choices(), *away]
        listed = [(d.get("ip"), d.get("name"), any(d is x for x in away)) for d in tvs]
        if listed != self._listed:
            self._listed = listed
            while self.rows.count():
                w = self.rows.takeAt(0).widget()
                if w is not None:
                    w.hide()
                    w.deleteLater()
            self.marks = {}
            T = F.T
            for i, d in enumerate(tvs):
                box = SF.WrapCheck(F, str(d.get("name") or d.get("ip") or "?"), 12.5)        # the TV's name as it is
                box.setStyleSheet(R.check_css())
                gone = any(d is x for x in away)
                box.clicked.connect(lambda on, d=dict(d), gone=gone: self.g.tick(d, on) if gone else self._tick(d["ip"], on))
                said = F.label("", 11.5, T.fg_a(0.6))
                self.rows.addWidget(box, i, 0)
                self.rows.addWidget(said, i, 1, Qt.AlignmentFlag.AlignRight)
                if gone:
                    box.setChecked(True)
                    said.setText("Не в сети")
                else:
                    self.marks[d["ip"]] = (box, said)
            if self.isVisible():                       # another TV was found: room for its row
                SF.open_at(F, self, self.width(), self.height())
        on = {d["ip"] for d in self.g.tvs()}
        for ip, (box, said) in self.marks.items():
            box.setChecked(ip in on)
            said.setText(self.g.word(ip))

    def _tick(self, ip: str, on: bool):
        d = next((x for x in self.g.choices() if x["ip"] == ip), None)
        if d is not None:
            self.msg.hide()
            self.g.tick(d, on)

    def send(self, cmd: str):
        level = 0
        if not self.g.tvs():
            self.msg.setText("Отмеченные телевизоры не в сети." if self.g.absent() else "Сначала отметьте телевизоры.")
            self.msg.show()
            SF.open_at(F, self, self.width(), self.height())      # room for the line
            return
        self.msg.hide()
        if cmd == "set":
            level, ok = R._input(self, F.tr("Несколько ТВ"), F.tr("Громкость, % от максимума:"), num=(20, 0, 100, 5))
            if not ok:
                return
        self.g.run(cmd, level)


def open_window(state, panel=None):
    if panel is not None and panel.isVisible():
        panel.hide()
    w = getattr(state, "_group_window", None)
    if w is None:
        w = state._group_window = GroupWindow(state)
    w.show()
    w.raise_()
    w.activateWindow()
    return w
