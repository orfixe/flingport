# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The "Fling Agent" mini app's side of the computer: how the agent on the chosen TV is, and the few
things to do about it (put it on, update it, start it, look again, free the TV's memory), and of the
"Dimming" mini app: a black layer the agent draws over the picture. Also whether the person wants the agent on
a TV: conf "tv_agent", {the TV: "yes", "no" (said so, or it was removed), "tried" (asked for, but the TV didn't
take it)}. FlingPort puts it on a TV only when the person presses Install; by itself it only updates and starts
one that is there. In 1.0.0 one answer, conf "tv_helper", stood for every TV and for the names and icons of the
apps too (fling_tvicons). Here a yes goes on as "*": the agents that are on TVs are looked after. A no isn't one about
this: it is offered once more, in words that say what it is. "tv_helper" stays about the names and icons alone, and
1.0.0 reads it as before.

`info` answers at once, on the Qt thread, with what is known; what isn't is asked of the TV on a worker
thread, and the card hears of it with the next `changed`. "missing" is said only when the TV itself
answered that it has no agent: no answer over ADB is not that."""
from __future__ import annotations

import re
import threading
import time

import fling_widgets as W
import fling_widgettv as TV

F = None          # the fling_app module (fling_widgetui.bind)

DIMS_FROM = 7                     # Fling Agent's versionCode: it can dim from then on
FRESH, AGAIN = 300.0, 60.0        # seconds: a full answer is good for, and after no answer the TV is let be for
_KNOWN: dict = {}                 # ip → {"code", "alive", "dim", "hours"}: the TV's last answer
_NEXT: dict = {}                  # ip → when to ask again (monotonic)
_ASKING: set = set()              # ips a worker is asking now
_BUSY: dict = {}                  # ip → "install", "remove" or "clean": what is being done there
# what Android itself takes for idle is closed (never the app in front), and every app's cache goes
LEFT = "grep MemAvailable /proc/meminfo; df -k /data | tail -1"
CLEAN = f"{LEFT}; am kill-all; pm trim-caches 999G; sleep 1; echo ---; {LEFT}; echo done"
_FACTS = {"ram_free": "ramFree", "ram_total": "ramTotal", "disk_free": "diskFree", "disk_total": "diskTotal",
          "temp_c": "temp", "wifi_rssi": "rssi"}


ANSWERS = "tv_agent"


def answers(conf: dict) -> dict:
    d = conf.get(ANSWERS)
    if isinstance(d, dict):
        return d
    return {"*": conf["tv_helper"]} if conf.get("tv_helper") in ("yes", "no") else {}


def _name(s, ip: str) -> str:
    d = s.device if s.ip == ip else next((x for x in s.devices if x.get("ip") == ip), None)
    return F.R.tv_key(s.conf, d) if d else ip


def said(s, ip: str) -> str:
    """"yes", "no", "tried", or "" when the person wasn't asked about this TV."""
    got = answers(s.conf).get(_name(s, ip))
    return got if got in ("yes", "no", "tried") else ""


def keep(s, ip: str, word: str) -> None:
    s.conf[ANSWERS] = {**answers(s.conf), _name(s, ip): word}


def looks_after(s, ip: str) -> bool:
    """FlingPort may update and start the agent that is on this TV."""
    return said(s, ip) == "yes" or not said(s, ip) and answers(s.conf).get("*") == "yes"


def offer_due(s) -> bool:
    """The panel may offer it: an Android TV reached over ADB that said it has no agent, and nobody was asked yet."""
    ip = s.ip
    if not (TV.android(s) and s.adb_ok() and F.AG.apk_path()) or said(s, ip) or ip in _BUSY:
        return False
    if ip not in _KNOWN:
        info(s)                                        # asks the TV, once
    return ip in _KNOWN and not _KNOWN[ip]["code"]


def on_tv(adb, ip: str) -> int | None:
    """Worker thread. The agent's versionCode, 0: the TV hasn't got it, None: no answer."""
    r = adb(ip, ["shell", f"dumpsys package {F.AG.PKG} | grep -m1 versionCode=; echo asked"], 12)
    if "asked" not in (r.stdout or ""):
        return None
    m = re.search(r"versionCode=(\d+)", r.stdout)
    return int(m[1]) if m else 0


def info(s) -> dict | None:
    """For flingport.agent; None: not a TV the agent could be on (the card isn't there)."""
    if not TV.android(s):
        return None
    ip, adb = s.ip, s.adb_ok()
    if adb and ip not in _ASKING and ip not in _BUSY and time.monotonic() >= _NEXT.get(ip, 0.0):
        _look(s, ip)
    known = _KNOWN.get(ip)
    if not adb and not (known and TV.adb_known(s)):           # a TV asleep keeps what was known of it
        state = "asking" if F._adb_cached(ip) == "unauthorized" else "noadb"
    elif known is None:
        state = "checking"
    elif not known["code"]:
        state = "missing"
    elif known["code"] < F.AG.VERSION_CODE:
        state = "old"
    else:
        state = "ok" if known["alive"] else "silent"
    here = state in ("old", "silent", "ok")
    res = (s.tv_health.get(ip) or {}) if here and state != "silent" else {}      # not what it said before it fell silent
    return {"state": state, "code": known["code"] if here else None,
            "problems": [{"code": c, "detail": d} for c, d in res.get("problems", ()) if c not in F.AG.FIXABLE],
            "dim": _step(F.R.controller(s).dim_level) if here and known["dim"] is not None else None,
            # with the connection gone the levels stay: a press connects first (reach)
            "hours": known.get("hours") if here and adb and known["alive"] else None,
            "dims": bool(known and known["alive"]) and known["code"] >= DIMS_FROM and (adb or may_connect(ip)),
            "busy": _BUSY.get(ip, ""), "facts": facts(res.get("kv") or {}),
            # ADB is away for now, not new to this TV: it let this computer in before and FlingPort connects again
            # by itself. The cards say that (WHY_ADB_AGAIN), and not how to set ADB up for the first time.
            "again": not adb and may_connect(ip),
            "online": adb or not here and state != "missing"}


def facts(kv: dict) -> dict:
    """The TV's numbers of the agent's report, as they are: the card words them."""
    out = {name: int(kv[k]) for k, name in _FACTS.items() if re.fullmatch(r"-?\d{1,15}", kv.get(k) or "")}
    if kv.get("network") == "ethernet":
        out["wired"] = True
    return out


def allowed(d: dict | None) -> tuple:
    """What may be asked for in this state."""
    if d is None or d["busy"]:
        return ()
    if not d["online"]:                                # asleep: nothing but the way back to it
        return ("connect",)
    # "connect" only opens the window; the dimming card offers it when a press found no way to the TV
    return {"noadb": ("connect",), "asking": ("connect", "refresh"), "missing": ("install", "refresh"),
            "old": ("install", "refresh", "clean", "connect"), "silent": ("start", "refresh", "clean", "connect"),
            "ok": ("refresh", "clean", "connect")}.get(d["state"], ("refresh",))


def _adb(ip, args, timeout):
    return F.adb_cmd(ip, args, timeout=timeout)


def _ask(s, ip, fresh=False) -> dict | None:
    """Worker thread. The TV's own word on its agent; None: it didn't answer."""
    AG = F.AG
    code = on_tv(_adb, ip)
    if code is None:
        return None
    got = {"code": code, "alive": False, "dim": None}
    if got["code"]:
        res = AG.health(_adb, ip)                      # first: it wakes an agent just put on, the link needs it awake
        lk = AG.link_for(F._ADB, F._adb_serial(ip))
        if fresh and lk is not None:                   # else its last look, up to ten minutes old
            try:
                lk.call("health", timeout=15.0, fresh=True)
                res = AG.health(_adb, ip) or res
            except AG.AgentError:
                pass
        if res:
            got["alive"] = True
            s.tv_health[ip] = res
        if lk is not None and lk.has("dim"):
            try:
                got["dim"] = _step(lk.dim())
            except AG.AgentError:                      # the TV doesn't let it draw over apps
                pass
        if lk is not None and lk.has("dim_hours"):
            try:
                got["hours"] = _hours(lk)
            except AG.AgentError:
                pass
            s._agent_push(ip)                          # from now on it tells of each change
    return got


def _step(level) -> int:
    return min(W.DIMS[1:] if level > 0 else W.DIMS, key=lambda d: abs(d - level))      # a little dimmed isn't "off"


def _keep(s, ip, got) -> None:
    if got is not None:
        h, was = got.get("hours"), (_KNOWN.get(ip) or {}).get("hours")
        if h and was and h["nth"] < _TOLD.get(ip, 0):        # a press was answered after this look
            got["hours"], got["dim"] = was, _KNOWN[ip]["dim"]
        elif h:
            _TOLD[ip] = h["nth"]
        _KNOWN[ip] = got
        if got["dim"] is not None:
            F.R.controller(s).dim_is(ip, got["dim"])         # the panel's menu shows the same
    _NEXT[ip] = time.monotonic() + (FRESH if got is not None else AGAIN)


def _look(s, ip, done=None, fresh=False) -> None:
    _ASKING.add(ip)

    def after(got, e=None):
        _ASKING.discard(ip)
        _keep(s, ip, got)
        s.changed.emit()
        if done:
            done(e or (None if got is not None else "no answer"))
    s.bg(lambda: _ask(s, ip, fresh) if not fresh or reach(ip) else None, after)


def run(s, action: str, panel, done) -> None:
    """One of `allowed`; done(error or None) once."""
    ip = s.ip
    if action == "connect":
        if panel is None:
            raise W.ApiError("unavailable")
        panel.open_setup()
        done(None)
        return
    if not s.adb_ok() or ip in _BUSY:
        raise W.ApiError("unavailable")
    if action == "refresh":
        if ip in _ASKING:                              # its answer is on the way already
            done(None)
        else:
            F.AG.forget_link(F._adb_serial(ip))
            _look(s, ip, done, fresh=True)
        return
    if action == "clean":
        _clean(s, ip, done)
        return
    # the press is the yes: its place says what is put there. Until the TV has it, only "tried"
    keep(s, ip, "tried")
    F.save_conf(s.conf)
    _BUSY[ip] = "install"
    s.changed.emit()

    def work():
        how = F.AG.ensure(_adb, ip, again=True)
        F.AG.forget_link(F._adb_serial(ip))
        got = None
        for wait in (0, 1, 2):                         # its service takes a moment to start
            time.sleep(wait)
            got = _ask(s, ip) or got
            if how != "ok" or got and got["alive"]:
                break
        print(f"agent: {ip} asked for by the person: {how}", flush=True)
        return how, got

    def after(r, e=None):
        _BUSY.pop(ip, None)
        how, got = r if r else ("failed", None)
        if how == "ok":
            keep(s, ip, "yes")
            F.save_conf(s.conf)
        _keep(s, ip, got)
        s.changed.emit()
        done(e or (None if how == "ok" and got and got["alive"] else how if how != "ok" else "silent"))
    s.bg(work, after, own=True)                        # a question on the TV may wait two minutes


def remove(s, done) -> None:
    """The agent off the chosen TV, only it; the layer over the picture first. The answer is kept as a no."""
    ip = s.ip
    if not s.adb_ok() or ip in _BUSY:
        raise W.ApiError("unavailable")
    _BUSY[ip] = "remove"
    s.changed.emit()

    def work():
        AG, serial = F.AG, F._adb_serial(ip)
        lk = AG.link_for(F._ADB, serial)
        if lk is not None and lk.has("dim"):
            try:
                lk.dim(0)
            except AG.AgentError:                      # its layer goes with it anyway
                pass
        _adb(ip, ["uninstall", AG.PKG], 60)
        AG.forget_link(serial)
        left = on_tv(_adb, ip)
        print(f"agent: {ip} removed: {left == 0}", flush=True)
        return left == 0

    def after(ok, e=None):
        _BUSY.pop(ip, None)
        if ok:
            keep(s, ip, "no")
            F.save_conf(s.conf)
            s.tv_health.pop(ip, None)
            F.R.controller(s).dim_is(ip, 0)
            _keep(s, ip, {"code": 0, "alive": False, "dim": None})
        s.changed.emit()
        done(e or (None if ok else "failed"))
    s.bg(work, after, own=True)


def freed(out: str) -> tuple | None:
    """CLEAN's answer → ({"ram", "disk"}: bytes there are more of now, the same: bytes free now or None).
    None: it was cut short."""
    before, cut, after = (out or "").replace("\r", "").partition("---\n")
    if not cut or not after.rstrip().endswith("done"):
        return None

    def left(text):
        m, d = re.search(r"MemAvailable:\s*(\d+)", text), re.search(r"^\S+\s+\d+\s+\d+\s+(\d+)\s", text, re.M)
        return {"ram": m and int(m[1]) * 1024, "disk": d and int(d[1]) * 1024}
    a, b = left(before), left(after)
    return {k: max(0, b[k] - a[k]) if a[k] is not None and b[k] is not None else 0 for k in a}, b


def _clean(s, ip, done) -> None:
    _BUSY[ip] = "clean"
    s.changed.emit()

    def work():
        if not reach(ip):
            raise NoWay()
        got = freed(_adb(ip, ["shell", CLEAN], 90).stdout)
        if got is None:
            raise RuntimeError("cut short")
        seen = _ask(s, ip, fresh=True)
        kv = (s.tv_health.get(ip) or {}).get("kv")
        for k, v in got[1].items():                    # the agent looks again at most every 5 s: this is newer
            if kv and v is not None and k + "_free" in kv:
                kv[k + "_free"] = str(v)
        return got[0], seen

    def after(r, e=None):
        _BUSY.pop(ip, None)
        if r:
            _keep(s, ip, r[1])
        s.changed.emit()
        done(e, r and r[0])
    s.bg(work, after, own=True)


# --- dimming by the hour: kept and done by the agent on the TV (feature "dim_hours"); here it is only read and set
SKEW = 3                          # minutes the TV's clock may differ from this computer's
_ORDER = threading.Lock()         # one question about the hours at a time, so that the last answer is the newest
_READING: dict = {}               # ip → True: something was heard since it was asked, once more after this
_TOLD: dict = {}                  # ip → the number of the answer shown
_NTH = 0


def skew(clock: int) -> int:
    """How many minutes the TV's clock is ahead of this computer's (behind: less than 0); 0: as good as the same."""
    t = time.localtime()
    d = (clock - t.tm_hour * 60 - t.tm_min + 720) % 1440 - 720
    return d if abs(d) > SKEW else 0


def _hours(lk, **change) -> dict:
    """Worker thread."""
    global _NTH
    with _ORDER:
        r = lk.dim_hours(**change)
        _NTH += 1
        return {"on": r["on"], "level": r["level"], "from": r["from"], "to": r["to"], "skew": skew(r["clock"]),
                "dim": r["dim"], "nth": _NTH}


def _hours_are(s, ip, got) -> None:
    if ip in _KNOWN and got["nth"] > _TOLD.get(ip, 0):
        _TOLD[ip] = got["nth"]
        _KNOWN[ip].update(hours=got, dim=_step(got["dim"]))
        F.R.controller(s).dim_is(ip, _KNOWN[ip]["dim"])


def heard(s, ip, level) -> None:
    """The agent says how dark the picture is now, whoever made it so."""
    if type(level) is not int or ip not in _KNOWN:
        return
    _KNOWN[ip]["dim"] = _step(level)
    F.R.controller(s).dim_is(ip, _KNOWN[ip]["dim"])
    s.changed.emit()
    if ip in _READING:
        _READING[ip] = True
    elif ip == s.ip and _KNOWN[ip].get("hours"):
        try:
            hours(s, {}, lambda e: None)
        except W.ApiError:                             # ADB has just gone
            pass


def hours(s, change: dict, done) -> None:
    """The hours read (`change` empty) or changed; what the TV answers is what `info` says from then on."""
    ip = s.ip
    d = info(s)
    if not d or not d["hours"]:
        raise W.ApiError("unavailable")
    if not change:
        if ip in _READING:                             # its answer is on the way already
            done(None)
            return
        _READING[ip] = False

    def work():
        if change:
            got = put_hours(ip, change, lambda: s.ip == ip)
        else:
            lk = F.AG.link_for(F._ADB, F._adb_serial(ip))
            if lk is None:
                raise F.AG.AgentError("no link")
            got = _hours(lk)
        s._agent_push(ip)
        return got

    def after(got, e=None):
        again = not change and _READING.pop(ip, False)
        if e is None:
            _hours_are(s, ip, got)
        s.changed.emit()
        done(e)
        if again:
            heard(s, ip, got["dim"] if e is None else _KNOWN.get(ip, {}).get("dim"))
    s.bg(work, after, own=True)


def dim(s, level: int, done) -> None:
    ip = s.ip
    if not (s.adb_ok() or may_connect(ip)):
        raise W.ApiError("unavailable")

    def after(r, e=None):
        if e is None:
            F.R.controller(s).dim_is(ip, r)
            if ip in _KNOWN:
                _KNOWN[ip]["dim"] = r
        s.changed.emit()
        done(e)
    s.bg(lambda: put_dim(ip, level, lambda: s.ip == ip), after, own=True)


class NoLayer(Exception):
    """The TV doesn't let the agent draw over its picture."""
    code = "overlay"


class BadHours(Exception):
    """The TV doesn't take these hours: they begin when they end."""
    code = "bad_hours"


class NoWay(Exception):
    """ADB doesn't get to the TV, and connecting again didn't help."""
    code = "noway"


def may_connect(ip) -> bool:
    """May a press on a card connect ADB by itself? Only to a TV that let this computer in before: a new one
    would ask "Allow debugging?". Not where the person switched ADB off, nor where that question stands."""
    return bool(ip) and ip not in F._ADB_OFF and F._ADB_HOST.get(ip, ("",))[0] != "unauthorized" and \
        (ip in F._ADB_HELD or ip in (F.live_conf().get("adb_ports") or {}))


def reach(ip) -> bool:
    """Worker thread. ADB gets to the TV now, connected again in the ordinary way if it has to be."""
    serial = F._adb_serial(ip)
    if F._adb_alive(serial):
        return True
    if not may_connect(ip):
        return False
    if F._adb_links().get(serial) == "unauthorized":     # as fling_app._adb_heal: a new connection would ask again
        F._adb_remember(ip, "unauthorized")
        return False
    F._adb_retry_now(ip)
    return F.adb_state(ip) == "device"


def put_dim(ip, level: int, wanted=lambda: True) -> int:
    """Worker thread. The level in force, as the agent says after the layer is there."""
    def ask(lk):
        now = lk.dim(level)
        if level and now:
            time.sleep(0.4)                            # it answers first and puts the layer up after: refused, the level is 0
            now = lk.dim()
        if level and not now:
            raise NoLayer()
        return now
    return _through(ip, "dim", ask, wanted)


def put_hours(ip, change: dict, wanted=lambda: True) -> dict:
    """Worker thread. The hours in force after `change`."""
    return _through(ip, "dim_hours", lambda lk: _hours(lk, **change), wanted)


def _through(ip, feature: str, ask, wanted):
    """ask(link)'s answer. Two things that are easy to mend are mended here, once: a connection that is gone, the
    link's or ADB's own (the box may be back on another port), and the right to draw over apps, which some TVs take
    back after an update or a restart. `wanted`: False once another TV is chosen: then nothing more is sent."""
    AG = F.AG
    why = None
    for turn in (0, 1):
        serial = F._adb_serial(ip)
        lk = AG.link_for(F._ADB, serial)
        if lk is None:
            why = AG.AgentError("no link")
        elif not lk.has(feature):
            raise AG.AgentError("no " + feature)
        else:
            try:
                return ask(lk)
            except NoLayer as e:
                why = e
            except AG.AgentError as e:
                if str(e) == "bad_args":
                    raise BadHours() from e
                why = NoLayer() if "overlay" in str(e) else e
        if turn:
            break
        if isinstance(why, NoLayer):
            _adb(ip, ["shell", f"appops set {AG.PKG} SYSTEM_ALERT_WINDOW allow"], 12)
        elif not reach(ip):
            raise NoWay()
        else:
            AG.forget_link(F._adb_serial(ip))
        if not wanted():
            break
    raise why
