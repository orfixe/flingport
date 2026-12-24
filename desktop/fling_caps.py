# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""What a TV can do, in one place for the remote, Apps, scenes and mini apps.

    state(st, op, tv=None) -> "yes" | "unknown" | "ask" | "down" | "no"

yes      it works, as far as FlingPort knows
unknown  nobody has said yet (not probed, not asked)
ask      it needs the person first: pairing, "Allow?" on the TV, a code, debugging switched on
down     it can do this, but not at this moment: it doesn't answer, the link is being mended
no       this TV hasn't got it, whatever is done

Only what is known already is read: nothing is asked of a TV, nothing blocks, nothing is raised. `st` is
the app's State, `tv` an entry of its list (None: the chosen TV; no TV chosen: "no"). Bluetooth, the live
remote session and what plays belong to the chosen TV alone."""
from __future__ import annotations

import sys

OPS = ("remote", "apps", "volume", "volstep", "mute", "inputs", "channels", "off", "on", "settings", "media",
       "cast", "sleep", "adb")
CAST_PORTS = {8008, 8009}
ATV_PORTS = {6466, 6467}
KEY = {"volstep": 24, "mute": 164, "inputs": 178, "channels": 166, "off": 223, "sleep": 223, "media": 85}
# "settings" opens the TV's own menu there; on the others its key is something else
MENU = ("samsung", "webos", "vizio", "vidaa", "viera")
LINKS = ("samsung", "webos", "roku", "kodi")                # its remote opens apps or links
NO_FILES = ("philips", "vizio", "bravia", "vidaa")          # no way to hand it a file or a stream
ASKS = ("samsung", "webos", "vizio", "bravia", "vidaa")     # nothing works before the person let FlingPort in


def _app():
    return sys.modules.get("fling_app") or sys.modules["__main__"]


def state(st, op: str, tv: dict | None = None) -> str:
    try:
        d = tv if tv is not None else st.device
        if not d or op not in OPS:
            return "no" if not d else "unknown"
        F = _app()
        return _net(F, st, op, d) if F.SV.is_sv(d) else _android(F, st, op, d)
    except Exception as e:                      # a half-made State, a damaged entry: a button must not fall over it
        print(f"caps: {op}: {e!r}", flush=True)
        return "unknown"


def usable(st, op: str, tv: dict | None = None) -> bool:
    """Worth offering now: it works, or may."""
    return state(st, op, tv) in ("yes", "unknown")


def _chosen(st, d) -> bool:
    c = st.device
    return bool(c) and c.get("ip") == d.get("ip") and c.get("kind") == d.get("kind")


# ---------------------------------------------------------------- TVs with a network remote of their own

def _let_in(F, st, d) -> bool:
    """FlingPort has what this TV wants before it listens."""
    SV, kind, conf = F.SV, d["kind"], st.sv.conf
    if kind == "samsung":
        return bool(F.KV.fetch(st.sv.samsung.tokens, d))
    if kind == "webos":
        return bool(SV.NT._webos_key(d, conf))
    if kind == "vizio":
        return bool(SV.NT._vizio_token(conf, d["ip"]))
    if kind == "bravia":
        return bool(SV.NT.bravia_psk_of(conf, d["ip"]))
    if kind == "vidaa":
        return bool(SV.NT.vidaa_certs_of(conf)[0])
    return True


def _link(F, st, d) -> str:
    """The way to its remote now, whatever the command."""
    on = st.tv_status(d)
    if _chosen(st, d):
        s = st.sv.remote.state
        if s == "ready":
            return "yes"
        if s in ("waiting", "denied"):
            return "ask"
        if s == "error":
            return "down" if _let_in(F, st, d) or on is False else "ask"
    if on is False:
        return "down"
    if not _let_in(F, st, d):
        return "ask"
    return "yes" if on else "unknown"


def _net(F, st, op, d) -> str:
    SV, kind = F.SV, d.get("kind")
    if SV.is_miracast(d) or op == "adb":
        # Kodi and a DLNA player may be programs on an Android TV box: nothing says so here
        return "no" if SV.no_adb(d) or SV.is_miracast(d) else "unknown"

    def has(code) -> bool:
        return code in SV.ANDROID_KEYS if kind == "samsung" else SV.NT.has_key(kind, code)

    if op == "cast":
        if kind in NO_FILES:
            return "no"
        if kind == "samsung":                   # files go by DLNA, which asks nothing
            on = st.tv_status(d)
            return "down" if on is False else "yes" if on else "unknown"
        return _link(F, st, d)
    if d.get("locked") and op in ("remote", "inputs", "channels", "settings", "off", "sleep"):
        return "no"                             # a Panasonic that wants a code FlingPort can't give
    if d.get("limited") and op in ("remote", "volstep", "mute", "channels", "media", "off", "sleep", "on"):
        return "ask"                            # a Roku whose setting takes no keys
    if op == "sleep" and F.R.GR.wont_say(d) or op == "off" and kind == "philips" and d.get("api") == 1:
        return "no"                             # it can't tell whether it is on, and its key toggles
    if op == "on":
        if d.get("mac") or kind == "roku":
            return "yes"
        return "no" if kind in ("viera", "kodi", "dlna") else "unknown"     # its MAC address isn't known yet
    if op == "volume":
        be = F.TA.backend(kind)
        if be is None or not be.can_set or not be.can_read:
            return "no"
    elif op == "apps":
        if kind not in LINKS:
            return "no"
    elif op == "settings":
        if kind not in MENU or not has(176):
            return "no"
    elif op in KEY and not has(KEY[op]):
        return "no"
    return _link(F, st, d)


# ---------------------------------------------------------------- Android TV, Google TV, Chromecast

def _adb(F, st, d) -> str:
    ip = d["ip"]
    if not F.P.adb_available():
        return "ask"
    if ip in F._ADB_OFF:
        return "ask"                            # switched off by hand
    said = (F._ADB_HOST.get(ip) or (None,))[0]
    if said and F.adb_usable(said, ip in F._ADB_HELD, F._ADB_FAILS.get(ip, 0)):
        return "yes"
    if said in ("unauthorized", "closed"):
        return "ask"
    if ip in F._ADB_HELD or ip in (st.conf.get("adb_ports") or {}):
        return "down"                           # it worked before
    return "ask"


def _android(F, st, op, d) -> str:
    ip, mine = d["ip"], _chosen(st, d)
    on, ports = st.tv_status(d), set(st.caps.get(ip) or ())
    paired = bool(st.atv.paired(ip))
    adb = _adb(F, st, d)
    adb_ok = st.adb_ok() if mine else adb == "yes"
    if st.device_kind(d) != "androidtv" and not adb_ok:
        remote = "no"                           # a Chromecast: it only plays what is sent to it
    elif adb_ok or (mine and st.bt_connected):
        remote = "yes"
    elif paired:
        remote = "down" if on is False or (mine and st.atv.retrying(ip)) else "yes" if on or mine else "unknown"
    elif adb == "down":
        remote = "down"
    elif ports & (ATV_PORTS | {5555}) or ip in st._atv_seen() or d.get("firetv") or st.atv.forgotten(ip):
        remote = "down" if on is False else "ask"
    else:
        remote = "unknown" if not ports else "ask"      # called an Android TV by its name alone
    if op == "adb":
        return "no" if remote == "no" else "yes" if adb_ok else "unknown" if remote == "unknown" else adb

    cast = "down" if on is False else "yes" if ports & CAST_PORTS else "unknown" if not ports else "no"
    if op == "cast":
        return cast
    if op == "media":                           # Cast steers what it plays, without a remote
        return remote if remote == "yes" or cast in ("no", "unknown") else cast
    if op == "mute":                            # without a remote the Cast mute, unless the box only passes the keys on
        only_keys = mine and st.tva is not None and st.tva.keys_only() is True
        return remote if remote == "yes" or cast == "no" or cast == "unknown" and remote != "no" or only_keys else cast
    if op == "volume":
        if mine and (st.tva.keys_only() if st.tva is not None else False):
            return "no"
        if adb_ok or (mine and st.tv_volume):
            return "yes"
        return cast if cast != "no" else ("unknown" if remote == "yes" else remote)
    if op == "on" and remote not in ("no", "yes"):
        return "yes" if (paired or adb == "down") and (st.conf.get("macs") or {}).get(ip) else remote
    if op in ("inputs", "channels") and remote != "no":
        import fling_widgettv as WT
        if WT._BOX.search(f"{d.get('model') or ''} {d.get('name') or ''}") or WT._KIND.get(ip):
            return "no"                         # a stick or a box has no inputs and no tuner of its own
        if op == "channels" and remote == "yes":
            return "unknown"                    # the key is there; whether the set has a tuner nobody says
    if mine and remote == "yes" and st.bt_connected and not paired and not adb_ok:
        code = {"off": 26, "settings": 176, "apps": 0}.get(op, KEY.get(op, 19))
        if op in ("sleep", "off", "on") or code not in F.BT_NAMES:
            return "ask"                        # Bluetooth has the plain keys only: the network remote has the rest
    return remote
