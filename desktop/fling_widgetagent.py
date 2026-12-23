# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The "Fling Agent" mini app's side of the computer: how the agent on the chosen TV is, and the few
things to do about it (put it on, update it, start it, look again, free the TV's memory, dim the picture).

`info` answers at once, on the Qt thread, with what is known; what isn't is asked of the TV on a worker
thread, and the card hears of it with the next `changed`. "missing" is said only when the TV itself
answered that it has no agent: no answer over ADB is not that."""
from __future__ import annotations

import re
import time

import fling_tvicons as TI
import fling_widgets as W
import fling_widgettv as TV

F = None          # the fling_app module (fling_widgetui.bind)

FRESH, AGAIN = 300.0, 60.0        # seconds: a full answer is good for, and after no answer the TV is let be for
_KNOWN: dict = {}                 # ip → {"code", "alive", "dim"}: the TV's last answer
_NEXT: dict = {}                  # ip → when to ask again (monotonic)
_ASKING: set = set()              # ips a worker is asking now
_BUSY: dict = {}                  # ip → "install" or "clean": what is being done there
# what Android itself takes for idle is closed (never the app in front), and every app's cache goes
LEFT = "grep MemAvailable /proc/meminfo; df -k /data | tail -1"
CLEAN = f"{LEFT}; am kill-all; pm trim-caches 999G; sleep 1; echo ---; {LEFT}; echo done"
_FACTS = {"ram_free": "ramFree", "ram_total": "ramTotal", "disk_free": "diskFree", "disk_total": "diskTotal",
          "temp_c": "temp", "wifi_rssi": "rssi"}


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
            "busy": _BUSY.get(ip, ""), "facts": facts(res.get("kv") or {}),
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
    return {"noadb": ("connect",), "asking": ("connect", "refresh"), "missing": ("install", "refresh"),
            "old": ("install", "refresh", "clean"), "silent": ("start", "refresh", "clean"),
            "ok": ("refresh", "clean")}.get(d["state"], ("refresh",))


def _adb(ip, args, timeout):
    return F.adb_cmd(ip, args, timeout=timeout)


def _ask(s, ip, fresh=False) -> dict | None:
    """Worker thread. The TV's own word on its agent; None: it didn't answer."""
    AG = F.AG
    r = _adb(ip, ["shell", f"dumpsys package {AG.PKG} | grep -m1 versionCode=; echo asked"], 12)
    if "asked" not in (r.stdout or ""):
        return None
    m = re.search(r"versionCode=(\d+)", r.stdout)
    got = {"code": int(m[1]) if m else 0, "alive": False, "dim": None}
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
    return got


def _step(level) -> int:
    return min(W.DIMS, key=lambda d: abs(d - level))


def _keep(s, ip, got) -> None:
    if got is not None:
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
    s.bg(lambda: _ask(s, ip, fresh), after)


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
    # the press is the yes to the helper on the TV: the card says what is put there
    if not TI.allowed(s.conf):
        s.conf["tv_helper"] = "yes"
        F.save_conf(s.conf)
    _BUSY[ip] = "install"
    s.changed.emit()

    def work():
        said = F.AG.ensure(_adb, ip, again=True)
        F.AG.forget_link(F._adb_serial(ip))
        got = None
        for wait in (0, 1, 2):                         # its service takes a moment to start
            time.sleep(wait)
            got = _ask(s, ip) or got
            if said != "ok" or got and got["alive"]:
                break
        print(f"agent: {ip} asked for by the card: {said}", flush=True)
        return said, got

    def after(r, e=None):
        _BUSY.pop(ip, None)
        said, got = r if r else ("failed", None)
        _keep(s, ip, got)
        s.changed.emit()
        done(e or (None if said == "ok" and got and got["alive"] else said if said != "ok" else "silent"))
    s.bg(work, after, own=True)                        # a question on the TV may wait two minutes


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


def dim(s, level: int, done) -> None:
    ip = s.ip
    if not s.adb_ok():
        raise W.ApiError("unavailable")

    def work():
        lk = F.AG.link_for(F._ADB, F._adb_serial(ip))
        if lk is None or not lk.has("dim"):
            raise F.AG.AgentError("no link")
        return lk.dim(level)

    def after(r, e=None):
        if e is None:
            F.R.controller(s).dim_is(ip, r)
        s.changed.emit()
        done(e)
    s.bg(work, after)
