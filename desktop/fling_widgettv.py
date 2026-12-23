# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""What the mini apps can do with the chosen TV: each kind of TV has its own keys, opens links or
doesn't, and is turned off by the network or isn't. The cards are told (`can`, `tools`), so a key
that can do nothing on this TV is not shown, and a card with nothing to do there is not there
(`fits`). The TV is asked one thing, once, when ADB works: whether it is a box. The rest FlingPort knows."""
from __future__ import annotations

import re
import threading
from urllib.parse import urlsplit

import fling_widgets as W

F = None          # the fling_app module (fling_widgetui.bind)

# a stick or a box has no inputs of its own to choose from
_BOX = re.compile(r"\b(tv ?box|mi ?box|box|stick|chromecast|shield|streamer|dongle|onn)\b"
                  r"|\bMIBOX|\bMiTV-(AFKR|AYFR|AESP)", re.I)      # Xiaomi's boxes and sticks call themselves "TV"
_KIND: dict = {}                  # ip → True a box, False a TV, None asked and no answer yet (ADB)
_OPENS = {"samsung": True, "webos": True, "roku": True, "kodi": "page"}      # Hub.no_link; Kodi: a video, not a site
_MENU = ("samsung", "webos", "vizio", "vidaa", "viera")      # where "settings" opens the TV's own menu


def _sv(d) -> bool:
    return F.SV.is_sv(d)


def adb_known(s) -> bool:
    """ADB works, or the TV is asleep and it worked before: its tools wait, they don't vanish."""
    if s.adb_ok():
        return True
    d = s.device
    return bool(d and not _sv(d) and s.tv_status(d) is not True
                and (d["ip"] in F._ADB_HELD or d["ip"] in (s.conf.get("adb_ports") or {})))


def android(s) -> bool:
    """An Android TV / Google TV: it has a remote to pair and debugging to switch on."""
    return bool(s.device) and not _sv(s.device) and s.device_kind(s.device) == "androidtv"


def codes(s) -> set[int]:
    """The remote's keys this TV takes from FlingPort, as Android key codes."""
    d, every = s.device, set(F.R.K.values())
    if not d:
        return set()
    if _sv(d):
        kind = d.get("kind")
        if F.SV.is_miracast(d):
            return set()
        if kind == "samsung":
            return every & (set(F.SV.ANDROID_KEYS) | {F.SV.WAKEUP})
        return {c for c in every if F.SV.NT.has_key(kind, c)}
    if s.tv_paired or adb_known(s):
        return every - {F.R.K["input"]} if box(s) else every
    if s.bt_connected:
        return every & set(F.BT_NAMES)
    return {F.R.K["play_pause"]} if s.has_media else set()   # casting only: what is cast can be paused


def box(s) -> bool:
    d = s.device or {}
    if _BOX.search(f"{d.get('model') or ''} {d.get('name') or ''}"):
        return True
    ip = d.get("ip")
    if ip and ip not in _KIND and not _sv(d) and s.adb_ok():
        _KIND[ip] = None
        threading.Thread(target=_ask_kind, args=(s, ip), daemon=True).start()
    return bool(_KIND.get(ip))


def _ask_kind(s, ip) -> None:
    """Its place on the HDMI cable, as the maker set it: 0 is a TV, 4 a player (a box, a stick)."""
    try:
        r = F.adb_cmd(ip, ["shell", "getprop ro.hdmi.device_type; getprop ro.vendor.hdmi.device_type"], timeout=8)
        kinds = set(re.findall(r"\d+", r.stdout or "")) if r.returncode == 0 else set()
    except Exception as e:
        print("box?", type(e).__name__, flush=True)
        kinds = set()
    _KIND[ip] = "4" in kinds and "0" not in kinds
    if _KIND[ip]:
        s.changed.emit()


def volume(s) -> bool:
    """Can its volume be set to a number?"""
    d = s.device
    if not d:
        return False
    if _sv(d):
        be = F.TA.backend(d.get("kind"))
        return bool(be is not None and be.can_set and be.can_read)
    return not s.tva.keys_only()


def opens(s):
    """Links on this TV: True, False, or "page": a video's page, not a site's front page."""
    d = s.device
    if not d:
        return False
    if _sv(d):
        return _OPENS.get(d.get("kind"), False)
    return bool(s.tv_paired or adb_known(s))


def can(s) -> dict | None:
    """For flingport.state(); None: no TV is chosen."""
    if not s.device:
        return None
    ok = codes(s)
    return {"keys": [n for n, k in W.KEYS.items() if F.R.K[k] in ok], "volume": volume(s), "launch": opens(s)}


def turns_off(s) -> bool:
    d = s.device
    if not d:
        return False
    if _sv(d):
        return not F.SV.is_miracast(d) and (d.get("kind") == "samsung" or F.SV.NT.has_key(d["kind"], 223))
    return bool(s.tv_paired or adb_known(s))


# ---------------------------------------------------------------- "TV tools"

def tools(s) -> list[str]:
    """What the card offers for this TV, of fling_widgets.TOOLS."""
    d = s.device
    if not d:
        return []
    keys, kind = codes(s), d.get("kind")
    out = []
    if _sv(d):
        if F.R.K["input"] in keys:
            out.append("input")
        if kind in _MENU and F.R.K["settings"] in keys:
            out.append("settings")
        return out
    adb = adb_known(s)
    if adb:
        out.append("screenshot")
    if (s.tv_paired or adb) and F.R.K["input"] in keys:
        out.append("input")
    if s.tv_paired or adb:
        out.append("settings")
    if adb:
        out += ["optimize", "reboot"]
    elif android(s):
        out.append("connect")
    return out


def run_tool(s, action: str, panel, done) -> None:
    """One of `tools`; done(error or None) once. The card has asked before "reboot"."""
    if action == "screenshot":
        s.tv_screenshot(then=done)
        return
    if action == "optimize":
        F.tvtweaks().open_window(s)
    elif action == "connect":
        if panel is None:
            raise W.ApiError("unavailable")
        panel.open_setup()
    elif action == "reboot":
        s.adb_action("reboot")
    elif action == "settings" and s.adb_ok():
        s.adb_action("settings")
    else:
        s.tv_key(F.R.K[action])
    done(None)


# ---------------------------------------------------------------- links and cards

def app_of(url: str) -> dict | None:
    """The app behind a service's front page (https://www.youtube.com/): opened by itself it comes up on
    every TV, while a Google TV without ADB refuses the web address."""
    u = urlsplit(url)
    if u.path not in ("", "/") or u.query or u.fragment:
        return None
    host = (u.hostname or "").removeprefix("www.")
    return next((a for a in F.R.catalog() if host == a["name"].lower().replace("+", "plus").replace(" ", "") + ".com"), None)


def _path(url: str) -> str:
    """"" for an address that is none ("https://[x"): the settings of a card are typed by hand."""
    try:
        return urlsplit(url).path
    except ValueError:
        return ""


def key_works(steps, c: dict) -> bool:
    """Does a quick key do anything on this TV? The card decides the same way (MMM-FlingPortKeys.js)."""
    for st in steps if isinstance(steps, list) else []:
        if not isinstance(st, dict):
            continue
        if isinstance(st.get("key"), str) and st["key"].upper().removeprefix("KEYCODE_") in c["keys"]:
            return True
        if isinstance(st.get("launch"), str) and (c["launch"] is True or c["launch"] == "page" and
                                                 _path(st["launch"]) not in ("", "/")):
            return True
        if ("volume" in st or "quiet" in st) and c["volume"]:
            return True
    return False


def fits(s, record: dict, others) -> bool:
    """Has this card anything to do on the chosen TV? Only FlingPort's own cards are ever left out;
    `others`: the modules of the other cards that are on."""
    name = record["module"]
    if name == "MMM-FlingPortTools":
        return "tools" in record["permissions"] and bool(tools(s))
    if name == "MMM-FlingPortAgent":
        return "agent" in record["permissions"] and android(s)
    if name not in ("MMM-FlingPortKeys", "MMM-FlingPortSleep"):
        return True
    if not s.device:                                 # "Now on TV" says there is no TV: once is enough
        return "MMM-FlingPortNow" not in others
    if name == "MMM-FlingPortSleep":
        rx = F.R.controller(s)                       # a running timer can be cancelled; one that is over is told
        return turns_off(s) or rx.sleep_left is not None or rx.sleep_done is not None
    keys = record["config"].get("keys")
    if not isinstance(keys, list):
        return True
    c = can(s)
    return not keys or any(key_works(k.get("steps"), c) for k in keys if isinstance(k, dict))
