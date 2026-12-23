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
URI_PAUSE = "ssap://media.controls/pause"

COMMANDS = ("down", "up", "set", "mute", "unmute", "pause", "off")
# result → what the person reads beside the TV's name
WORDS = {"ok": "Готово", "busy": "…", "silent": "Не отвечает", "off": "Уже выключен", "cant": "Этого не умеет",
         "unpaired": "Не связан.", "failed": "Не получилось"}

PHRASES = [
    ("Несколько ТВ", "Several TVs"),
    ("Отметьте телевизоры. Команда уйдёт на все сразу.", "Tick the TVs. A command goes to all of them at once."),
    ("Сначала отметьте телевизоры.", "Tick the TVs first."),
    ("Уже выключен", "Already off"), ("Этого не умеет", "Can't do this"), ("Не получилось", "Didn't work"),
    ("Вернуть звук", "Unmute"),
]


def bind(app, remote) -> None:
    global F, R
    F, R = app, remote
    have = {ru for ru, _ in app.EN_PHRASES}
    app.EN_PHRASES.extend(p for p in PHRASES if p[0] not in have)


# ---------------------------------------------------------------- which TV is meant

def ref(d: dict) -> dict:
    """What a TV is known by later, when the router has given it another address."""
    return {k: d[k] for k in ("name", "ip", "mac", "uuid") if d.get(k)}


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
            p = _webos(tv, conf, lambda req: req(NT.URI_POWER))
            return NT.webos_is_on(p) if p else UNKNOWN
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
        if kind == "samsung":
            _samsung_key(tv, conf, "KEY_POWER")
        elif kind == "webos":
            if _webos(tv, conf, lambda req: req(NT.URI_OFF)) is None:
                raise Said("failed")
        elif kind == "viera":
            # its only power key toggles, and in standby its remote port may still answer: the
            # player's volume doesn't, so that is asked first
            if _read(tv, conf) is None:
                raise Said("cant")
            _http_key(tv, 223)
        elif kind in ("roku", "philips"):
            if kind == "philips" and on == UNKNOWN:
                raise Said("cant")                     # "Standby" toggles, and it didn't say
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
    """`r`: a connected Android TV remote."""
    if r.is_on is False:
        raise Said("off")
    if cmd == "off":
        r.send_key_command(223 if r.is_on is None else 26)      # POWER toggles: only at a TV that says "on"
        for _ in range(30):
            if not r.is_on:
                return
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
        if bool(v.get("muted")) != (cmd == "mute"):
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
            return None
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
            await _android(r, cmd, level)
            if live is None:
                await asyncio.sleep(0.3)                        # let the last key go before the goodbye
        finally:
            if live is None:
                r.disconnect()
    fut = asyncio.run_coroutine_threadsafe(run(), atv.loop)
    try:
        fut.result(ONE_TV_S - 1)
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


def drive(state, tv: dict, cmd: str, level: int = 0) -> str:
    """One command to one TV. Returns a key of WORDS, never raises."""
    ip, conf = tv["ip"], state.conf
    try:
        if SV.is_sv(tv):
            _own_remote(tv, conf, cmd, level, state.sv)
        elif state.atv.paired(ip):
            _over_remote(state.atv, ip, cmd, level)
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
    """The ticked TVs and what became of the last command on each. Results come one by one."""
    changed = pyqtSignal()
    _came = pyqtSignal(object, str)

    def __init__(self, state):
        super().__init__(state)
        self.s = state
        self.results: dict = {}                        # ip → a key of WORDS
        self.command = ""
        self._busy: dict = {}                          # ip → the job running on it
        self._queue: dict = {}                         # ip → [(cmd, level)]
        self._came.connect(self._on_result)

    # ---- which TVs
    def choices(self) -> list[dict]:
        return [d for d in self.s.devices if not SV.is_miracast(d)]

    def tvs(self) -> list[dict]:
        out = []
        saved = self.s.conf.get("tv_group")
        for want in saved if isinstance(saved, list) else []:
            d = find_tv(self.choices(), want) if isinstance(want, dict) else None
            if d is not None and d not in out:
                out.append(d)
        return out

    def tick(self, tv: dict, on: bool):
        kept = [d for d in self.tvs() if d["ip"] != tv["ip"]]
        self.s.conf["tv_group"] = [ref(d) for d in (*kept, *([tv] if on else []))]
        self.results.pop(tv["ip"], None)
        F.save_conf(self.s.conf)
        self.changed.emit()

    # ---- commands
    def run(self, cmd: str, level: int = 0) -> bool:
        """False: no TV is ticked. Returns at once, the results follow."""
        tvs = self.tvs()
        if cmd not in COMMANDS or not tvs:
            return False
        self.command = cmd
        self.results = {}
        for tv in tvs:
            ip = tv["ip"]
            if ip in self._busy:                       # one at a time to a TV, in the order they were given
                q = self._queue.setdefault(ip, [])
                if len(q) < WAITING and not (q and q[-1][0] == "off"):
                    q.append((cmd, level))
                self.results[ip] = "busy"
            else:
                self._start(tv, cmd, level)
        self.changed.emit()
        return True

    def _start(self, tv: dict, cmd: str, level: int):
        ip, s = tv["ip"], self.s
        job = self._busy[ip] = {"ip": ip, "tv": tv, "cmd": cmd}
        self.results[ip] = "busy"
        if ip == s.ip and not SV.is_sv(tv) and s.tva.active() and cmd in ("set", "up", "down", "mute", "unmute"):
            # the chosen TV is a box and the TV behind it is what is heard, as with the panel's slider
            v = s.tva.volume()
            if cmd in ("mute", "unmute"):
                if bool(v["muted"]) != (cmd == "mute"):
                    s.tva.key(164)
            else:
                s.tva.set_level(level if cmd == "set" else max(0, min(100, v["level"] + (STEP if cmd == "up" else -STEP))))
            self._came.emit(job, "ok")
            return
        QTimer.singleShot(int(ONE_TV_S * 1000), lambda: self._on_result(job, "silent"))
        threading.Thread(target=lambda: self._came.emit(job, drive(s, dict(tv), cmd, level)),
                         daemon=True, name="fling-group").start()

    def _on_result(self, job, res: str):
        ip = job["ip"]
        if self._busy.get(ip) is not job:
            return                                     # given up on already
        del self._busy[ip]
        if job["cmd"] == "off" and res == "ok" and job["tv"].get("kind") == "samsung" and SV.SAYS_POWER.get(ip) is False:
            self.s.sv._off_marked(ip)                  # it says "on" from standby: not a second power key
        q = self._queue.get(ip) or []
        if res in ("silent", "off", "unpaired"):
            q.clear()                                  # what waited for it goes nowhere either
        if q:
            self._start(job["tv"], *q.pop(0))
        else:
            self.results[ip] = res
        self.changed.emit()

    def status(self) -> dict | None:
        """For another program (GET /v1/status)."""
        if not self.command:
            return None
        names = {d["ip"]: d.get("name") or d["ip"] for d in self.s.devices}
        return {"command": self.command, "busy": bool(self._busy),
                "tvs": [{"name": names.get(ip, ip), "ip": ip, "result": r} for ip, r in self.results.items()]}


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
        tvs = self.g.choices()
        listed = [(d["ip"], d.get("name")) for d in tvs]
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
                box = SF.WrapCheck(F, d.get("name") or d["ip"], 12.5)        # the TV's name as it is
                box.setStyleSheet(R.check_css())
                box.clicked.connect(lambda on, ip=d["ip"]: self._tick(ip, on))
                said = F.label("", 11.5, T.fg_a(0.6))
                self.rows.addWidget(box, i, 0)
                self.rows.addWidget(said, i, 1, Qt.AlignmentFlag.AlignRight)
                self.marks[d["ip"]] = (box, said)
            if self.isVisible():                       # another TV was found: room for its row
                SF.open_at(F, self, self.width(), self.height())
        on = {d["ip"] for d in self.g.tvs()}
        for ip, (box, said) in self.marks.items():
            box.setChecked(ip in on)
            said.setText(WORDS.get(self.g.results.get(ip), ""))

    def _tick(self, ip: str, on: bool):
        d = next((x for x in self.g.choices() if x["ip"] == ip), None)
        if d is not None:
            self.msg.hide()
            self.g.tick(d, on)

    def send(self, cmd: str):
        level = 0
        if not self.g.tvs():
            self.msg.setText("Сначала отметьте телевизоры.")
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
