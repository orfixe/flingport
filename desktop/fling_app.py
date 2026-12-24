#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""FlingPort for Linux and Windows — tray caster + TV remote. A port of the macOS
FlingPort panel (menu-bar popover) to KDE Plasma and Windows: cast the current
browser tab to a Chromecast / Google TV via catt, and drive the TV over the
Android TV Remote protocol (androidtvremote2).  OS-specific code lives in
fling_platform.py; the browser extensions talk to fling_bridge.py."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fling_platform as P

LOGIN_START = P.LOGIN_ARG in sys.argv[1:]
if LOGIN_START:                    # the login entry: the other startup programs first, Qt after them
    sys.argv.remove(P.LOGIN_ARG)
    P.wait_login_quiet()

P.prepare_qt_env()
P.quiet_child_errors()        # adb / scrcpy that cannot start: an exit code, not a system error window

VERSION = "1.1.1"
P.UA = P.user_agent(VERSION)

# A helper launched by the panel needs the Cast transport but none of the UI.
if __name__ == "__main__" and sys.argv[1:2] == ["--catt"]:
    from fling_cast_client import catt_main
    sys.exit(catt_main(sys.argv[2:]))
if __name__ == "__main__" and sys.argv[1:2] == ["--ytdlp"]:      # yt-dlp between releases: get it, try it
    from fling_cast_client import helper_stdio
    from fling_ytdlp import main as ytdlp_main
    helper_stdio()
    sys.exit(ytdlp_main(sys.argv[2:]))

import fling_instance as instance

SOCKET = P.panel_socket()
if __name__ == "__main__" and not LOGIN_START:
    early_exit = instance.forward_simple(SOCKET, sys.argv[1:])
    if early_exit is not None:
        sys.exit(early_exit)

import ast
import asyncio
import base64
import bisect
import json
import logging
import math
import re
import shutil
import signal
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse, parse_qs

import fling_probes as probes
from fling_probes import link_step, link_unsure
import fling_remote as R         # remote modes, favourite apps, scenes, sleep timer

from PyQt6 import sip
from PyQt6.QtCore import (QObject, Qt, QTimer, QRect, QRectF, QPoint, QPointF, QSize, QUrl,
                          QEvent, QPropertyAnimation, QEasingCurve, QVariantAnimation,
                          QSequentialAnimationGroup,
                          pyqtSignal)
from PyQt6.QtGui import (QAction, QColor, QFont, QIcon, QLinearGradient, QPainter, QPalette,
                         QPainterPath, QPen, QPixmap, QPolygonF, QKeySequence, QShortcut, QRegion,
                         QCursor, QFontMetrics, QGuiApplication, QKeyEvent)
from PyQt6.QtNetwork import (QLocalServer, QNetworkAccessManager,
                             QNetworkRequest)
from PyQt6.QtWidgets import (QDialog, QApplication, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QLabel,
                             QLineEdit, QMenu, QPushButton, QSizePolicy,
                             QSystemTrayIcon, QVBoxLayout, QWidget, QFrame,
                             QSlider, QToolButton, QScrollArea, QStyle, QStyleOptionButton, QWidgetAction,
                             QAbstractButton, QAbstractScrollArea, QStackedWidget)
import fling_safetext
fling_safetext.guard()                       # first: names and titles are never markup
import fling_media as M                      # formats, queues, slideshows, resume, recent casts
import fling_browser as BR                   # the browser extension: its queue, recent casts, checked input
M.F = sys.modules[__name__]

import fling_tools                     # adb / scrcpy: find, choose, install (the Tools window)
import fling_firewall as FW            # is Windows keeping the TV from this computer's files?
import fling_catalog                   # extra modules from official sources (the Catalog tab)
import fling_finder as FF              # the search for TVs, without Qt
import fling_devices as D              # the TV chooser: a popover above «Выбрать»
import fling_tailscale as TS           # remote access over Tailscale: tailnet TVs, keep-alive, settings page
TS.F = sys.modules[__name__]
import fling_ownkeys as OWN          # apps with a keyboard of their own (YouTube, Kinopoisk)
import fling_typing as KB            # typing on the TV: what changed in the field, what the TV says of it
import fling_tvagent as AG            # Fling Agent (app.fling.tv) on the TV: state and problems
import fling_live_youtube as YT       # LIVE: YouTube companion when TV DRM blanks the picture
import fling_cec as CEC              # the box and the TV as one over HDMI-CEC (profile, put back over ADB)
import fling_keepawake as KA           # the box stays reachable asleep; Wake-on-LAN
import fling_gateway as GW           # this PC as a gateway to the TVs over Tailscale (no Tailscale on the TV)
GW.F = sys.modules[__name__]
import fling_samsung as SV           # Smart View for Samsung TVs: mirroring, remote, apps, DLNA
import fling_cast_client as cast_client
from fling_cast_client import _CastSockets, cast_by_card, catt_main
import fling_caps as CAPS            # what a TV can do: one answer for the whole app
import fling_tvaudio as TA           # the TV behind an Android TV box: its volume, not the box's
import fling_fastkeys as FK          # ADB keys over one open scrcpy control session
import fling_keys as KV             # the key vault: what lets FlingPort into each TV
import fling_keys_ui as KUI         # Settings → Keys
import fling_layout as LY           # the panel layout: block order, hidden blocks, tiles, key size
import fling_tvinfo as TVI          # the chosen TV in "Connect TV": its facts and commands
import fling_conf as CF              # fling.json damaged, held or read-only
import fling_iconfit as FIT         # drawn icons optically bigger inside their boxes
import fling_pin as PIN             # the pinned remote window
import fling_trayicon as TI          # Windows: the icon by the clock
import fling_volkeys as VK          # −, Mute, + for a TV that tells no volume level
import fling_browsercard as BC      # the browsers' tabs, the clipboard and files, as a card of the second window
import fling_deck as DK             # what is offered around the mini apps: the hint, "Actions", Add / Set up
import fling_side as SIDE           # the second window: casting, widgets, the menu
import fling_linux as LX           # Linux: compositor, KWin's blur, the taskbar, light or dark
import fling_extgate as EXTGATE      # which browser extensions may use FlingPort
import fling_mini as MINI           # the compact view
import fling_notice as NT            # messages at the top of the panel
import fling_access as ACCESS       # Tab through the panel, names for a screen reader
import fling_agentui as AUI         # Fling Agent in words: what it is, install, update, remove
import fling_offers as OFF         # the panel's quiet offers: one at a time, and in what order
import fling_wifiadb as WFA         # "Wireless debugging" on the TV: asked about before it is switched on
import fling_keepask as KQ         # "Keep this TV reachable while it sleeps?": asked before its network sleep is turned off
import fling_studio as ST           # Mini / Standard / Studio, and the Studio window
import fling_tvapps as TAPPS         # the TV's own apps: open and pin
import fling_actions as ACT         # what another program may bind to its keys (bridge, `fling do`)
import fling_ytdlp as YD             # yt-dlp newer than the built-in one; plain words when a link fails
import fling_live as LV              # LIVE picture: codec the TV encodes in hardware, scrcpy flags
import fling_motion as MO            # does anything move: the setting and the system's switch
import fling_climate_ui              # Home Assistant: temperature and thermostats
import fling_widgetui as WG          # widgets: MagicMirror² modules in cards on the panel
import fling_widgetdrag as WD        # a widget card dragged into the panel or back
import fling_smallfit as SMALL          # small windows: rows that wrap, lists of pages as icons
import fling_linkcheck               # «Проверить подключение»: what answers, what works, the next step
import fling_welcome                 # first run: language, then an animated tour (skippable)
import fling_langs
import fling_flags
try:
    import fling_i18n_packs
except ImportError:
    fling_i18n_packs = None  # optional: another bot may create it
SV.F = sys.modules[__name__]

HOME = P.HOME
CATT = P.find_catt()
DATA = P.DATA
CONF = P.CONF
SEEK = 30
GLOBAL_SHORTCUT = P.GLOBAL_SHORTCUT
SHORTCUT_LABEL = P.SHORTCUT_LABEL

# ---------------------------------------------------------------- config

def load_conf() -> dict:
    return CF.load(CONF, _keep_bad_conf)


def _keep_bad_conf(raw: bytes) -> None:
    """A copy of an unreadable fling.json before the next save replaces it (TV pairing tokens)."""
    if not raw.strip():
        return
    folder, name = os.path.split(CONF)
    try:
        for n in os.listdir(folder):
            if n.startswith(name + ".bad-"):
                with open(os.path.join(folder, n), "rb") as f:
                    if f.read() == raw:
                        return
        bad = f"{CONF}.bad-{time.strftime('%Y%m%d-%H%M%S')}"
        with open(os.open(bad, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            f.write(raw)
        print(f"fling: {CONF} is not valid settings, kept a copy in {bad}", file=sys.stderr)
    except Exception as e:
        print(f"fling: {CONF} is not valid settings, no copy kept: {e!r}", file=sys.stderr)

_CONF_LOCK = threading.Lock()   # the UI thread and the YouTube (asyncio) thread both save

def show_cast_hotkey(panel, got: str | None) -> None:
    """The key that really works, everywhere FlingPort names it; none: no key shown."""
    global SHORTCUT_LABEL
    SHORTCUT_LABEL = got or ""
    for row in (panel.c_cast, panel.i_cast):
        row.set_shortcut(SHORTCUT_LABEL)
    panel.mini.name_send(SHORTCUT_LABEL)


def set_cast_hotkey(state, wanted: str | None) -> str | None:
    """Settings → Casting: save and register the new key now; returns what got registered."""
    if wanted and wanted != P.GlobalHotkey.DEFAULT:
        state.conf["cast_hotkey"] = wanted
    else:
        state.conf.pop("cast_hotkey", None)
    save_conf(state.conf)
    hk = getattr(state, "hotkey", None)
    if not (P.IS_WIN and hk):
        return None
    got = hk.restart(wanted)
    panel = getattr(state, "main_panel", None)
    if panel is not None:
        show_cast_hotkey(panel, got)
    return got


def save_conf(c: dict) -> None:
    """Write fling.json atomically. Never raises: antivirus or OneDrive can briefly lock
    the file on Windows, and a failed save must not take the whole app down."""
    with _CONF_LOCK:
        tmp = f"{CONF}.{os.getpid()}.{threading.get_ident()}.tmp"   # unique per writer
        try:
            os.makedirs(os.path.dirname(CONF), exist_ok=True)
            for attempt in range(5):                  # a worker thread may be adding a key right now
                try:
                    text = json.dumps(c, indent=1, ensure_ascii=False)
                    break
                except RuntimeError:                  # "dictionary changed size during iteration"
                    if attempt == 4:
                        raise
                    time.sleep(0.02)
            # 0600 on Linux / macOS: the TV pairing tokens live here (no-op on Windows)
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8",
                      errors="replace") as f:         # half an emoji in a video's title must not end all saving
                f.write(text)
                CF.flush(f)
            CF.replace(tmp, CONF)                     # a locked target frees up within ~1 s
        except Exception as e:
            print(f"fling: could not save settings: {e!r}", file=sys.stderr)
            CF.not_saved(notify_send)
            try:
                os.remove(tmp)
            except OSError:
                pass

MO.bind(load_conf)
_LIVE_CONF: dict | None = None  # State.conf once the app runs (see State.__init__)


def live_conf() -> dict:
    """The settings FlingPort runs with. Code that changes settings writes into this dict and saves
    it: a fresh load_conf() copy saved on its own was overwritten by the next save of State.conf
    (the ADB port that worked was forgotten that way), or overwrote what State had changed."""
    return _LIVE_CONF if _LIVE_CONF is not None else load_conf()


# ---------------------------------------------------------------- URL classifier (URLClassifier.swift)

MEDIA_EXT = {"mp4", "m4v", "webm", "ts", "mp3", "m4a", "aac", "ogg", "oga", "wav",
             "flac", "m3u8", "mpd", "mkv", "mov", "opus", "jpg", "jpeg", "png", "gif"}
YOUTUBE = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
EXTRACTABLE = {"vimeo.com", "player.vimeo.com", "twitch.tv", "www.twitch.tv",
               "dailymotion.com", "www.dailymotion.com", "twitter.com", "x.com",
               "reddit.com", "www.reddit.com", "soundcloud.com",
               "rutube.ru", "vk.com", "vkvideo.ru", "ok.ru", "www.bilibili.com"}

def classify(raw: str | None) -> tuple[str, str | None]:
    """→ (kind, reason). kind: youtube | direct | site | maybe | none"""
    if not raw:
        return "none", "Нет открытой страницы"
    if os.path.isfile(raw):
        return "direct", None
    u = urlparse(raw)
    if u.scheme not in ("http", "https") or not u.hostname:
        return "none", "Это не веб-страница"
    host = u.hostname.lower()
    if host in YOUTUBE:
        return "youtube", None
    if os.path.splitext(u.path)[1].lstrip(".").lower() in MEDIA_EXT:
        return "direct", None
    if host in EXTRACTABLE:
        return "site", None
    # FlingPort blocks these; yt-dlp knows ~1800 sites, so let the user try.
    return "maybe", None

# files dropped on FlingPort / `fling send`: what goes where — see fling_media.route()
SEND_MAX = M.F_SEND_MAX                      # adb push of bigger files is slow and /sdcard may be FAT


def youtube_id(raw: str) -> str | None:
    u = urlparse(raw or "")
    host = (u.hostname or "").lower()
    if host not in YOUTUBE:
        return None
    seg = [s for s in u.path.split("/") if s]
    if host == "youtu.be" and seg:
        return seg[0]
    if len(seg) >= 2 and seg[0] in ("embed", "shorts", "live"):
        return seg[1]
    return (parse_qs(u.query).get("v") or [None])[0]


def yt_audio_track(raw, url: str) -> str | None:
    """The audio track picked in a YouTube tab, as the extension reports it ({"id": "ru.3",
    "video": <the player's video id>}; whenever the video has more than one track) →
    its id, or None when it is not about the video being cast."""
    if not isinstance(raw, dict):
        return None
    tid, vid = raw.get("id"), raw.get("video")
    if not isinstance(tid, str) or not re.fullmatch(r"[A-Za-z0-9_.\-]{1,40}", tid) or tid == "und":
        return None
    return tid if vid and vid == youtube_id(url) else None


def yt_captions(raw, url: str) -> str | None:
    """The captions turned on in a YouTube tab, as the extension reports them ({"lang": "ru",
    "video": <the player's video id>}; only while captions are on) → the BCP-47 language code,
    or None when they are off or not about the video being cast."""
    if not isinstance(raw, dict):
        return None
    lang, vid = raw.get("lang"), raw.get("video")
    if not isinstance(lang, str) or len(lang) > 24 or not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{1,8}){0,3}", lang):
        return None
    return lang if vid and vid == youtube_id(url) else None

def host_of(raw: str | None) -> str:
    if not raw:
        return "—"
    if os.path.isfile(raw):
        return "файл"
    h = urlparse(raw).hostname or "—"
    return h.removeprefix("www.")

def clock(t) -> str:
    if t is None or t != t or t < 0:
        return "0:00"
    t = int(round(t))
    h, m, s = t // 3600, t % 3600 // 60, t % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

# ---------------------------------------------------------------- browser (Firefox session store)

def firefox_running() -> bool:
    return P.process_running("firefox")

def read_firefox_tab() -> dict | None:
    """Active tab of the most recently used Firefox window: {url,title}."""
    import lz4.block
    files = P.firefox_session_files()
    if not files or not firefox_running():
        return None
    path = max(files, key=os.path.getmtime)
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:8] != b"mozLz40\0":
        return None
    data = json.loads(lz4.block.decompress(raw[8:]))
    wins = data.get("windows") or []
    if not wins:
        return None
    w = wins[max(0, min(len(wins), data.get("selectedWindow", 1)) - 1)]
    tabs = w.get("tabs") or []
    if not tabs:
        return None
    t = tabs[max(0, min(len(tabs), w.get("selected", 1)) - 1)]
    entries = t.get("entries") or []
    if not entries:
        return None
    e = entries[max(0, min(len(entries), t.get("index", len(entries))) - 1)]
    return {"url": e.get("url", ""), "title": e.get("title", ""), "browser": "Firefox"}

BROWSER_TAB_TTL = 180      # s: the extensions re-report the active tab every minute while the browser runs


def current_tab(browser_tab: dict | None) -> dict | None:
    """The tab to cast: what a FlingPort browser extension last reported, else Firefox's session store."""
    if browser_tab and time.monotonic() - browser_tab.get("at", 0) < BROWSER_TAB_TTL:
        return browser_tab
    try:
        return read_firefox_tab()
    except Exception:
        return None

# ---------------------------------------------------------------- catt (CattClient.swift + CattParser.swift)

class CattError(Exception):
    pass

def catt_run(args: list[str], timeout: float = 25) -> str:
    try:
        r = P.run(P.catt_cmd(CATT, args), capture_output=True, text=True, timeout=timeout,
                  encoding="utf-8", errors="replace", env=P.CATT_ENV)
    except subprocess.TimeoutExpired:
        raise CattError("Отправка на ТВ шла слишком долго и остановлена. Попробуйте ещё раз.")
    except FileNotFoundError:
        raise CattError("catt не установлен")
    out, err = r.stdout, r.stderr
    lines = [l.strip() for l in (out + "\n" + err).splitlines() if l.strip()]
    for l in lines:
        if l.startswith("Error:") and l[6:].strip():
            raise CattError(l[6:].strip())
    diag = [l for l in lines if not l.startswith("Title:")]
    if any("RequestTimeout" in l or "timed out" in l for l in diag):
        raise CattError("ТВ не ответил. Включите его и попробуйте ещё раз.")
    if r.returncode != 0:
        el = [l for l in err.splitlines() if l.strip()]
        raise CattError(el[-1] if el else f"Не получилось отправить на ТВ (ошибка catt {r.returncode})")
    return out

def _is_ipv4(ip: str) -> bool:
    """Cast/ADB in FlingPort use IPv4 only — drop IPv6 / scoped addresses from discovery."""
    parts = (ip or "").split(".")
    return len(parts) == 4 and all(p.isdigit() and int(p) <= 255 for p in parts)


def parse_ip(text: str) -> tuple[str | None, str | None]:
    """A TV's address as typed by hand → (address, None) or (None, why not). Spaces go, a comma
    (the number pad of a Russian keyboard) counts as a dot, and leading zeros go: Windows reads
    "192.168.001.010" as octal, and the TV at .10 was looked for at .8."""
    t = (text or "").strip().replace(",", ".").replace(" ", "")
    parts = t.split(".")
    if len(parts) != 4 or not all(x.isascii() and x.isdigit() and len(x) <= 3 and int(x) <= 255 for x in parts):
        return None, "Это не похоже на IP-адрес (пример: 192.168.1.50)."
    n = [int(x) for x in parts]
    if n[0] in (0, 127) or n[0] >= 224 or n[3] in (0, 255):
        return None, "Такого адреса не бывает у телевизора (пример: 192.168.1.50)."
    return ".".join(map(str, n)), None


def same_device(a: dict, b: dict) -> bool | None:
    """Are two list entries one TV? By what the TV itself says: its network card (MAC), its Cast id,
    its UPnP id. True / False, or None when neither entry has the same kind of id to compare.
    One that is the same is enough: a TV on a cable shows another card than on Wi-Fi. Another UPnP id
    alone says nothing: some programs make a new one at every start."""
    said = {}
    for k in ("mac", "uuid", "udn"):
        x, y = (str((d or {}).get(k) or "").lower().replace("-", ":") for d in (a, b))
        if x and y:
            said[k] = x == y
    return True if True in said.values() else False if {"mac", "uuid"} & said.keys() else None


def _cards(d: dict) -> set:
    """The network cards seen at this entry's address: the one the TV named, the one the network showed."""
    return {str(d[k]).lower().replace("-", ":") for k in ("mac", "hw") if d.get(k)}


def moved_device(old: dict, found: list[dict], known=()) -> dict | None:
    """The entry in `found` that is `old` under a new address (the router gave it another one), or
    None. By its ids; a kind of TV that tells none: the same name, model and network card. Never by
    the name alone: two TVs of one model carry the same one, and the keys would go to the wrong room.
    (Nor by the card alone: behind a Wi-Fi repeater every TV shows the repeater's.) `known`: the
    addresses listed before this search; a TV there is another one, not `old`."""
    if not old:
        return None
    by_id = [d for d in found if d.get("ip") != old.get("ip") and same_device(old, d)
             and not (d.get("kind") == "dlna" and d.get("ip") in known)]      # cheap players share one UPnP id
    if len(by_id) == 1:
        return by_id[0]
    same = [d for d in found if d.get("ip") != old.get("ip") and same_device(old, d) is None
            and d.get("ip") not in known and d.get("name") == old.get("name") and d.get("kind") == old.get("kind")
            and (not d.get("model") or not old.get("model") or d["model"] == old["model"])
            and _cards(old) & _cards(d)]
    return same[0] if len(same) == 1 else None


def catt_scan() -> list[dict]:
    out = catt_run(["scan"], timeout=30)
    devs = []
    for l in out.splitlines():
        parts = l.strip().split(" - ")
        if len(parts) >= 3 and not l.startswith("Scanning"):
            ip = parts[0].strip()
            if not _is_ipv4(ip):
                continue                  # ignore IPv6 hits (they re-prompt / fail ADB)
            devs.append({"ip": ip, "name": " - ".join(parts[1:-1]), "model": parts[-1]})
    return devs

def cast_asks_direct() -> None:
    cast_client.cast_asks_direct(cast_by_card)


def cast_scan(known: frozenset = frozenset(), limit: float = 5.0, emit=None, stop=None) -> list[dict]:
    """The list catt_scan() gives, found inside this process (pychromecast — what catt uses):
    no `catt scan` process (in the setup build a whole second Fling.exe), and no fixed wait.
    A TV answers the search in a fraction of a second, so the search ends 1 s after the last
    answer once every Cast device FlingPort already knew (`known`: their addresses) has answered,
    not sooner than 1.5 s; a known TV that stays silent gets the full `limit`, as before.
    `emit([tv])` gets each TV as it answers, and again once its maker is known; `stop`
    (a threading.Event) ends the search."""
    import pychromecast
    import zeroconf
    from pychromecast.discovery import CastBrowser, SimpleCastListener
    cast_asks_direct()
    last = [time.monotonic()]
    stop = stop or threading.Event()

    def seen(_uuid, _service):
        last[0] = time.monotonic()

    def describe(info):
        # the maker's name comes from the TV itself, not from the search answer
        maker, model = info.manufacturer, info.model_name
        d = {"ip": info.host, "name": info.friendly_name or info.host}
        if info.uuid and info.cast_type != "group":
            d["uuid"] = str(info.uuid)              # the same TV after the router gives it a new address
        if not maker:
            if emit:
                emit([dict(d)])
            try:
                cc = pychromecast.get_chromecast_from_cast_info(info, zc, tries=1, timeout=4)
                try:
                    cc.wait(timeout=4)
                    maker, model = cc.cast_info.manufacturer, cc.cast_info.model_name or model
                finally:
                    cc.disconnect(timeout=1)
            except Exception:
                pass
        if info.cast_type != "group":         # a speaker group borrows the address of one of its members
            KV.VAULT.saw(info.host, {"cast": info.uuid}, info.friendly_name or "")
        d["model"] = f"{maker} {model}"             # as `catt scan` prints it
        if emit:
            emit([dict(d)])
        return d

    mine = [a for a in SV.NT.local_ipv4() if not SV.NT.fake_ip(a)]
    try:
        zc = zeroconf.Zeroconf(interfaces=mine or zeroconf.InterfaceChoice.All)
    except OSError:                                 # an address that just went away
        zc = zeroconf.Zeroconf()
    browser = CastBrowser(SimpleCastListener(seen, None, seen), zc)
    pool = ThreadPoolExecutor(8, "fling-cast")
    jobs: dict = {}                                 # address → (is it a group, its description)
    try:
        browser.start_discovery()
        t0 = time.monotonic()
        while not stop.wait(0.1) and not P.UPDATING:
            now = time.monotonic()
            infos = [i for i in list(browser.devices.values()) if _is_ipv4(i.host)]   # IPv6 hits re-prompt / fail ADB
            for i in sorted(infos, key=lambda i: i.cast_type == "group"):
                if i.host not in jobs or (jobs[i.host][0] and i.cast_type != "group"):   # one line per address
                    jobs[i.host] = (i.cast_type == "group", pool.submit(describe, i))
            if now - t0 >= limit or (infos and now - t0 >= 1.5 and now - last[0] >= 1.0
                                     and known <= {i.host for i in infos}):
                break
        while not stop.is_set() and any(not j.done() for _g, j in jobs.values()):
            stop.wait(0.05)
        return sorted((j.result() for _g, j in jobs.values() if j.done()), key=lambda d: d["name"])
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        try:
            browser.stop_discovery()
        finally:
            zc.close()


def catt_info(ip: str) -> dict:
    """Playback state from `catt info` (richer than status: artwork, content id)."""
    try:
        out = catt_run(["-d", ip, "info"], timeout=12)
    except CattError as e:
        if "Nothing is currently playing" in str(e) or "not playing" in str(e).lower():
            return {"state": "IDLE"}
        raise
    kv = {}
    for l in out.splitlines():
        if ": " in l:
            k, v = l.split(": ", 1)
            kv[k.strip()] = v.strip()
    def num(k):
        try:
            return float(kv[k])
        except Exception:
            return None
    meta = {}
    try:
        meta = ast.literal_eval(kv.get("media_metadata", "{}")) or {}
    except Exception:
        pass
    images = meta.get("images") or []
    vol = num("volume_level")
    return {
        "state": kv.get("player_state", "UNKNOWN").upper(),
        "elapsed": num("current_time"),
        "duration": num("duration"),
        "volume": int(round(vol * 100)) if vol is not None else None,
        "muted": {"True": True, "False": False}.get(kv.get("volume_muted")),
        "title": meta.get("title") or None,
        "subtitle": meta.get("subtitle") or meta.get("artist") or kv.get("display_name"),
        "image": images[0].get("url") if images and isinstance(images[0], dict) else None,
        "content_id": kv.get("content_id"),
        "app": kv.get("display_name"),
    }

class CastLink:
    """One lasting Cast connection to the selected TV, inside this process (pychromecast —
    what catt uses). The TV pushes its status, so the 2-second refresh only reads it:
    no `catt info` process (in the setup build a whole second Fling.exe) every poll.
    Without pychromecast (install.ps1 keeps catt in its own env) `available` is False
    and FlingPort asks catt as before."""
    BACKDROP = "E8C28D3C"

    def __init__(self):
        # Only whether it is there: importing it (zeroconf, protobuf, requests) is 0.15 s of
        # every start, and it happens on the worker thread of the first refresh anyway.
        try:
            import importlib.util
            self.available = importlib.util.find_spec("pychromecast") is not None
        except Exception:
            self.available = False
        self.lock = threading.Lock()
        self.ip, self.cc, self.next_try = None, None, 0.0

    def close(self):
        # Quit: a refresh may hold the lock while it connects to a TV that doesn't answer
        # (get_device_info + up to 14 s); don't make the quit wait for it.
        got = self.lock.acquire(timeout=0.5)
        try:
            cc, self.cc, self.ip = self.cc, None, None
        finally:
            if got:
                self.lock.release()
        if cc:
            try:
                cc.disconnect(timeout=1)
            except Exception:
                pass

    def _connect(self, ip):
        import pychromecast
        from pychromecast.discovery import get_device_info
        cast_asks_direct()
        dev = get_device_info(ip, timeout=8)         # 4 s by HTTPS, 4 s by HTTP
        if not dev:
            raise CattError("ТВ не ответил. Включите его и попробуйте ещё раз.")
        # tries=None: pychromecast keeps reconnecting by itself when the TV sleeps / wakes
        cc = pychromecast.get_chromecast_from_host((ip, 8009, dev.uuid, dev.model_name, dev.friendly_name),
                                                   tries=None, retry_wait=5, timeout=6)
        cc.wait(timeout=8)
        if cc.status is None:
            try:
                cc.disconnect(timeout=1)
            except Exception:
                pass
            raise CattError("ТВ не ответил. Включите его и попробуйте ещё раз.")
        print("cast link:", ip, dev.friendly_name, flush=True)
        return cc

    def info(self, ip: str) -> dict:
        """The same dict as catt_info(), from the lasting connection."""
        old = None
        with self.lock:
            if ip != self.ip:
                old, self.cc, self.ip, self.next_try = self.cc, None, ip, 0.0
            if self.cc is None:
                if time.monotonic() < self.next_try:
                    raise CattError("Телевизор не ответил.")
                try:
                    self.cc = self._connect(ip)
                except Exception:
                    self.next_try = time.monotonic() + 20      # a sleeping TV: try again later
                    raise
            cc = self.cc
        if old:
            threading.Thread(target=lambda: old.disconnect(timeout=1), daemon=True).start()
        if not cc.socket_client.is_connected:
            raise CattError("Телевизор не ответил.")
        cs, mc = cc.status, cc.media_controller
        # Ask for a fresh status only while a Cast app with the media namespace runs:
        # otherwise pychromecast *launches* the Default Media Receiver on the TV to send it.
        if mc.is_active:
            try:
                mc.update_status()                # it arrives for the next poll
            except Exception:
                pass
        ms = mc.status
        vol = int(round(cs.volume_level * 100)) if cs and cs.volume_level is not None else None
        app = getattr(cs, "app_id", None)
        if not app or app == self.BACKDROP or (ms.player_state in ("UNKNOWN", "IDLE") and not ms.content_id):
            return {"state": "IDLE", "volume": vol, "muted": bool(cs and cs.volume_muted)}
        meta = ms.media_metadata or {}
        return {
            "state": (ms.player_state or "UNKNOWN").upper(),
            "elapsed": ms.adjusted_current_time,
            "duration": ms.duration,
            "volume": vol,
            "muted": bool(cs and cs.volume_muted),
            "title": meta.get("title") or None,
            "subtitle": meta.get("subtitle") or meta.get("artist") or cs.display_name,
            "image": ms.images[0].url if ms.images else None,
            "content_id": ms.content_id,
            "app": cs.display_name,
        }

    def mute(self, ip: str, on: bool) -> None:
        """The Cast volume off or on; its level stays. Returns once the TV says so."""
        self.info(ip)
        with self.lock:
            cc = self.cc if ip == self.ip else None
        if cc is None:
            raise CattError("Телевизор не ответил.")
        cc.set_volume_muted(on)
        end = time.monotonic() + 2
        while bool(cc.status and cc.status.volume_muted) != on:      # the next press asks what it is now
            if time.monotonic() > end:
                raise CattError("Телевизор не ответил.")
            time.sleep(0.05)

    def youtube_screen(self, ip: str) -> str | None:
        """The screen id of the YouTube app on the TV: what the YouTube Lounge API addresses.
        None unless YouTube is the Cast app that runs (asking another one would launch YouTube)."""
        from pychromecast.config import APP_YOUTUBE
        from pychromecast.controllers.youtube import YouTubeController
        self.info(ip)
        with self.lock:
            cc = self.cc if ip == self.ip else None
        if cc is None or getattr(cc.status, "app_id", None) != APP_YOUTUBE:
            return None
        yt = YouTubeController()
        cc.register_handler(yt)
        try:
            yt.update_screen_id()
            return yt._screen_id
        finally:
            cc.unregister_handler(yt)

    def play_youtube(self, ip: str, vid: str, start=None, wait: float = 20.0):
        """Start a YouTube video in the TV's own YouTube app. It needs only the video's id; catt does the
        same, but reads the video's page with yt-dlp first (youtube_play)."""
        from pychromecast.controllers.youtube import YouTubeController
        self.info(ip)
        with self.lock:
            cc = self.cc if ip == self.ip else None
        if cc is None:                                     # another TV chosen meanwhile
            raise CattError("Телевизор не ответил.")
        yt = YouTubeController()
        cc.register_handler(yt)
        try:
            yt.play_video(vid)
        finally:
            cc.unregister_handler(yt)
        end = time.monotonic() + wait
        while start and start > 3 and time.monotonic() < end:
            i = self.info(ip)
            if i.get("content_id") == vid and i.get("state") == "PLAYING":
                cc.media_controller.seek(int(start))
                break
            time.sleep(0.5)


CAST = CastLink()

# what catt says when yt-dlp could not read the page: nothing has been sent to the TV yet
YTDLP_FAILED = ("Remote resource not found", "yt-dlp extractor failed")


def youtube_play(ip: str, args: list, vid: str, start=None) -> str:
    """`catt cast` of a YouTube video. catt asks yt-dlp about it first, and YouTube breaks yt-dlp every
    few months; the TV's YouTube app doesn't need that answer, so it is then asked directly."""
    try:
        return catt_run(["-d", ip, *args], timeout=120)
    except CattError as e:
        if not CAST.available or not any(x in str(e) for x in YTDLP_FAILED):
            raise
        print("cast: yt-dlp could not read the video, asking the TV's YouTube directly:", e, flush=True)
        try:
            CAST.play_youtube(ip, vid, start)
        except Exception as e2:
            print("cast: the TV's YouTube:", repr(e2), flush=True)
            raise e
        return ""


def yt_lounge_command(screen_id: str, command: str, params: dict, timeout: float = 10):
    """One command to the YouTube app on the TV over the YouTube Lounge API, the way casttube
    (what catt casts YouTube with) sends setPlaylist / addVideo: a bind of its own, then
    req0__sc=<command> and req0_<name>=<value>."""
    from casttube.YouTubeSession import BIND_URL, LOUNGE_ID_HEADER
    from pychromecast.controllers.youtube import TimeoutYouTubeSession
    s = TimeoutYouTubeSession(screen_id, timeout)
    s._start_session()
    data = s._format_session_params({"__sc": command, "count": 1, **{"_" + k: v for k, v in params.items()}})
    s._do_post(BIND_URL, data=data, headers={LOUNGE_ID_HEADER: s._lounge_token}, session_request=True,
               params={"SID": s._sid, "gsessionid": s._gsession_id, "RID": s._rid, "VER": 8, "CVER": 1})


def yt_tab_commands(audio_track: str | None, captions: str | None, vid: str) -> list:
    """Lounge commands that make the TV's YouTube app play a video the way the browser tab did:
    the dub (setAudioTrack, videoId + audioTrackId — what YouTube's own remote sends) and the
    captions language (setSubtitlesTrack, videoId + languageCode — pyytlounge's set_closed_captions)."""
    cmds = []
    if audio_track:
        cmds.append(("setAudioTrack", {"videoId": vid, "audioTrackId": audio_track}))
    if captions:
        cmds.append(("setSubtitlesTrack", {"videoId": vid, "languageCode": captions}))
    return cmds


def yt_send_after_start(ip: str, vid: str, cmds: list, wait: float = 15.0) -> bool:
    """Send lounge commands about `vid` to the YouTube app on the TV: setPlaylist carries no
    audio track or captions, so the TV starts with the video's defaults. The commands name the
    video, so they go out once the TV reports that video, or after `wait` seconds.
    False: no Cast connection in this process, or YouTube is not what runs on the TV."""
    if not CAST.available or not cmds:
        return False
    end = time.monotonic() + wait
    while time.monotonic() < end:
        try:
            if CAST.info(ip).get("content_id") == vid:
                time.sleep(2)                     # the TV's player gets the video's tracks
                break
        except Exception:
            pass
        time.sleep(1)
    screen = CAST.youtube_screen(ip)
    if not screen:
        return False
    for name, params in cmds:
        yt_lounge_command(screen, name, params)
    return True


def yt_send_audio_track(ip: str, vid: str, track: str, wait: float = 15.0) -> bool:
    """Ask the YouTube app on the TV for the audio track picked in the browser tab (a dub)."""
    return yt_send_after_start(ip, vid, yt_tab_commands(track, None, vid), wait)

_OEMBED: dict = {}

def youtube_meta(vid: str) -> dict:
    """Title/channel for a YouTube id — the YouTube receiver reports none."""
    if vid in _OEMBED:
        return _OEMBED[vid]
    import urllib.request
    try:
        u = f"https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v={vid}"
        with urllib.request.urlopen(u, timeout=4) as r:
            d = json.load(r)
        _OEMBED[vid] = {"title": d.get("title"), "author": d.get("author_name")}
    except Exception:
        _OEMBED[vid] = {}
    return _OEMBED[vid]

# ---------------------------------------------------------------- Android TV Remote (androidtvremote2)

KEY = dict(power=26, home=3, back=4, up=19, down=20, left=21, right=22, ok=23,
           vol_up=24, vol_down=25, mute=164, play_pause=85, rewind=89, ffwd=90, settings=176)

# Laptop / desktop keyboard → TV remote. Several aliases per action so EN, RU,
# numpad, media keys and common laptop layouts all work the same.
def _qt_keys(*names):
    out = []
    for n in names:
        k = getattr(Qt.Key, n, None)
        if k is not None:
            out.append(k)
    return out

REMOTE_KEYS = {
    "up": _qt_keys("Key_Up", "Key_W", "Key_Cyrillic_Tse", "Key_8"),
    "down": _qt_keys("Key_Down", "Key_S", "Key_Cyrillic_Yeru", "Key_2"),
    "left": _qt_keys("Key_Left", "Key_A", "Key_Cyrillic_Ef", "Key_4"),
    "right": _qt_keys("Key_Right", "Key_D", "Key_Cyrillic_Ve", "Key_6"),
    "ok": _qt_keys("Key_Return", "Key_Enter", "Key_Select", "Key_5", "Key_E"),
    # Escape closes the panel (see shortcuts) — Backspace / Delete / BrowserBack go to the TV
    "back": _qt_keys("Key_Backspace", "Key_Delete", "Key_Back", "Key_0", "Key_Q"),
    "home": _qt_keys("Key_Home", "Key_H", "Key_Cyrillic_Ha", "Key_3"),
    # not Key_VolumeUp / Down / Mute: the laptop's own volume keys stay with the laptop
    "vol_up": _qt_keys("Key_Plus", "Key_Equal", "Key_BracketRight"),
    "vol_down": _qt_keys("Key_Minus", "Key_BracketLeft"),
    "mute": _qt_keys("Key_M", "Key_Cyrillic_Em"),
    "play_pause": _qt_keys("Key_MediaTogglePlayPause", "Key_MediaPlay", "Key_MediaPause",
                           "Key_Space", "Key_P", "Key_Cyrillic_Ze"),
    "ffwd": _qt_keys("Key_MediaNext", "Key_Period", "Key_Greater"),
    "rewind": _qt_keys("Key_MediaPrevious", "Key_Comma", "Key_Less"),
    "power": _qt_keys("Key_PowerOff", "Key_Standby"),
}
_REMOTE_BY_QT = {qt: name for name, keys in REMOTE_KEYS.items() for qt in keys}
_REMOTE_REPEAT = {"up", "down", "left", "right", "vol_up", "vol_down"}
# RU layout letters on the physical WASD / H / M / P keys (Qt may lack Cyrillic Key_* enums)
_REMOTE_BY_TEXT = {
    "ц": "up", "w": "up",
    "у": "ok", "e": "ok", "й": "back", "q": "back",
    "ф": "left", "a": "left",
    "ы": "down", "s": "down",
    "в": "right", "d": "right",
    "р": "home", "h": "home",
    "ь": "mute", "m": "mute",
    "з": "play_pause", "p": "play_pause",
}

TV_APPS = [  # TVApp.swift catalog
    ("YouTube", "vnd.youtube.launch://", "com.google.android.youtube.tv"),
    ("Netflix", "netflix://", "com.netflix.ninja"),
    ("Prime Video", "https://app.primevideo.com", "com.amazon.amazonvideo.livingroom"),
    ("Disney+", "https://www.disneyplus.com", "com.disney.disneyplus"),
    ("Spotify", "spotify://", "com.spotify.tv.android"),
    ("Plex", "plex://", "com.plexapp.android"),
    ("Tubi", "https://tubitv.com/", "com.tubitv"),
]

def on_tv(pkg: str | None) -> str | None:
    """What the panel says is on the TV: its home screen by that name, not the launcher's ("Launcherx")."""
    if (pkg or "").split(".")[-1] in ("launcherx", "tvlauncher", "launcher", "leanbacklauncher"):
        return tr("Главный экран")
    return app_name(pkg)


def app_name(pkg: str | None) -> str | None:
    if not pkg:
        return None
    for name, _, p in TV_APPS:
        if p == pkg:
            return name
    tail = pkg.split(".")[-1]
    return tail[:1].upper() + tail[1:]


class _Closed(Exception):
    """A connect that close() or a new pairing made pointless: drop it quietly."""


AUTH_FAIL_MEMORY = 60       # s: after "the TV forgot this PC", don't retry / re-knock for this long


_REMOTE_TAPS: list = []


def _tap_remote_messages(tap) -> bool:
    """`tap(protocol, message)` for every message a TV sends over the Android TV Remote session.
    The library reads only the counters out of the text-field messages and has no callback for
    them, so its handler is wrapped once (a private name: if a later version lacks it, nothing
    is told about the TV's field and typing goes on by FlingPort's own count).
    Called before the first session, not at the start: the library is 0.1 s to load."""
    if tap not in _REMOTE_TAPS:
        _REMOTE_TAPS.append(tap)
    if getattr(_tap_remote_messages, "tried", False):
        return getattr(_tap_remote_messages, "installed", False)
    _tap_remote_messages.tried = True
    try:
        from androidtvremote2.remote import RemoteProtocol
        from androidtvremote2.remotemessage_pb2 import RemoteMessage
        orig = RemoteProtocol._handle_message
    except Exception as e:
        print("remote: no news of the TV's text field:", type(e).__name__, e, flush=True)
        return False

    def handle(self, raw):
        orig(self, raw)
        try:
            m = RemoteMessage()
            m.ParseFromString(raw)
            for t in _REMOTE_TAPS:
                t(self, m)
        except Exception as e:
            print("remote: field message:", type(e).__name__, e, flush=True)
    RemoteProtocol._handle_message = handle
    _tap_remote_messages.installed = True
    return True


class ATV(QObject):
    """Owns an asyncio loop on a background thread; every public method is
    safe to call from the Qt thread and reports back through signals."""
    power = pyqtSignal(object)       # bool | None
    app = pyqtSignal(object)         # str | None
    pairing = pyqtSignal(str, str)   # state, message
    error = pyqtSignal(str)
    off_sent = pyqtSignal()          # set_power(False): the key has gone to a TV that was on
    voice = pyqtSignal(bool)
    volume = pyqtSignal(object)      # {"level", "max", "muted"} as the TV reports it | None
    volume_walked = pyqtSignal()     # set_volume's walk is over, whether it got there or not
    # the TV's open text field: {"value", "password", "want", "settled"} | None (no field, or closed)
    field = pyqtSignal(object)
    own_line = pyqtSignal(object)    # a whole line for an app with a keyboard of its own (State._own_line)
    cut = pyqtSignal()               # what was being typed ended with the link, or waited for it too long
    link = pyqtSignal()              # a connect began or ended: the footer's sign follows it
    _event = pyqtSignal(str, str, object)   # signal name, the TV it is about, (turn, arguments) (see _tell)
    # Counts the TVs chosen, here and on self.loop. A -> B -> A: what the first visit to A still had to
    # say carries an old number, though the address is the chosen one again.
    _turn = _loop_turn = 0
    _linking = None                  # [host] a connect is under way with
    _pairing = _stage = _pin_task = None    # the pairing under way: its TV, starting | pin | verifying, its watch
    CONNECT_S = 20.0                 # a TV that takes the connection and then says nothing (the library waits for ever)
    PIN_S = 300.0                    # a code nobody types is given up: until then no other connect may run

    def __init__(self):
        super().__init__()
        self._target = None           # the chosen TV ("": one without this remote), None: not said yet
        self._event.connect(self._deliver)
        self._attempt = None          # the connect step being waited for (_give_up cancels it)
        self._vol_task = None
        self.loop = asyncio.new_event_loop()
        self._closed = False
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="fling-atv")
        self._thread.start()
        self.remote = None
        self.host = None
        self.connected = False
        self._lock = asyncio.Lock()   # used only on self.loop (binds to it on first use)
        self._voice_stream = None
        self._rec = None
        # bumped by close() and a new pairing (on self.loop): a connect started earlier sees it
        # after its next await, closes its own remote and gives up without a verdict
        self._gen = 0
        self._pairing_with = None     # the certificate the running pairing uses (fling_keys)
        self._retrying = None         # host whose connect is waiting between retries
        self._auth_fail = {}          # host -> monotonic time the TV last refused this PC
        self._rejections = {}      # host → (first, count, last) clear "no"s to this PC's certificate
        self._distrusted = {}      # host → True: they went on for over a minute
        self._again = None         # the planned quiet connect (_later)
        # typing (all on self.loop): the TV's field as it reports it, and the text wanted in it
        self._fld = None              # {"password"}: a text field is open on the TV
        self._last = None             # (field, text) whose keyboard was closed: it may be shown again
        self._have = ""               # what that field holds: the TV's word, else our own count
        self._want = None             # what the type field reads (None: nothing asked)
        self._after = []              # keys to press once the field holds it (Enter)
        self._silent = False          # this TV doesn't answer edits with its text: count ourselves
        self._opaque = False          # it answers with something else (a masked password): the same
        self._echo = None
        self._due = []                # (text, until when): what the TV still has to say of our own changes
        self._proved = False          # this field has answered a change of ours with the text we expected
        self._doubt = False           # it answers, but never with what was typed: maybe it takes no text
        self._epoch = object()        # typed before this was renewed: not sent any more
        self._typed = self._seen = 0  # changes made on the computer; the last of them the loop has taken
        self._front, self._front_at = None, 0.0     # the app in front, as the TV tells, and since when
        self._told = set()            # it, once the TV has reported a field in it since then
        self._speak = set()           # the TVs that have reported a field: only their silence means there is none
        self._ours = 0                # at the end of _have: letters FlingPort typed, safe to delete again
        self._held = (None, 0.0)      # (app, until when): a line an own keyboard doesn't take waits for a field
        self._pump_task = None
        self._watch_refusals()

    def _watch_refusals(self):
        """A TV that won't open an app link (Google TV refuses market://launch?id=…) says so and
        closes the session (it comes back by itself). The library only logs it, so a tile did
        nothing and nothing said why: that log line becomes a line on the panel."""
        atv = self

        class Refusals(logging.Handler):
            def emit(self, rec):
                if str(rec.msg).startswith("Received an error from the device") \
                        and "app_link" in str(rec.args[0] if rec.args else ""):
                    atv.error.emit("Приложение не открылось. Подключите ADB: «Подключение…» → шаг 3.")
        self._refusals = Refusals(logging.ERROR)
        logging.getLogger("androidtvremote2").addHandler(self._refusals)

    def _left(self, host) -> bool:
        """Another TV was chosen since: `host` gets nothing more and says nothing more."""
        return self._target is not None and host != self._target

    def _tell(self, name, host, *args):
        """Emit the signal `name` about `host` on the Qt thread, unless another TV is chosen by
        the time it gets there: the last TV's volume or error is not the new one's."""
        turn = self._loop_turn if threading.current_thread() is self._thread else self._turn
        self._event.emit(name, host or "", (turn, args))

    def _deliver(self, name, host, what):
        turn, args = what
        if turn == self._turn and not self._left(host):
            getattr(self, name).emit(*args)

    def _give_up(self):
        """On self.loop: a connect or a pairing in progress ends now, without a verdict."""
        self._gen += 1
        self._pairing = self._stage = None
        if self._attempt:
            self._attempt.cancel()
        if self._pin_task:
            self._pin_task.cancel()
            self._pin_task = None

    async def _step(self, coro, limit):
        """One wait for the TV: no longer than `limit`, and _give_up can cut it short."""
        t = self._attempt = asyncio.ensure_future(asyncio.wait_for(coro, limit))
        try:
            await t
        finally:
            if self._attempt is t:
                self._attempt = None

    def switch(self, host):
        """Another TV was chosen (None: one without this remote). The last one's session, pairing,
        voice search and volume walk end here, also a connect still waiting for an answer."""
        self._target = host = host or ""
        self._turn += 1
        turn = self._turn
        self._epoch = object()
        self._tell("field", host, None)             # the last TV's field is not this one's

        async def run():
            self._loop_turn = turn
            self._forget_field()
            if self.remote is None:                 # nothing up yet, but a pairing may be on its way
                self._give_up()
                return
            if self.host == host:
                return
            self._give_up()
            if self._vol_task:
                self._vol_task.cancel()
            rec, self._rec = self._rec, None
            stream, self._voice_stream = self._voice_stream, None
            if rec:
                rec.stop()
            if stream:
                try:
                    stream.end()
                except Exception as e:
                    print("remote: voice:", e, flush=True)
            if rec or stream:
                self.voice.emit(False)
            r, self.remote, self.connected = self.remote, None, False
            r.disconnect()
        self._go(run())

    def paired(self, host) -> bool:
        a = KV.VAULT.secret("atv", host) if host else None
        return bool(a and a.get("paired"))

    def _make(self, host, atv):
        from androidtvremote2 import AndroidTVRemote
        _tap_remote_messages(self._field_msg)
        # the library connects with the loop it is given: by the home card when a VPN has the route
        return KV.use_atv(AndroidTVRemote, P.CLIENT_NAME, host, atv, os.path.join(DATA, "keys", "remote"),
                          loop=SV.NT.CardLoop(self.loop), enable_voice=True)

    async def _who(self, host):
        """Ask the network which TV is at this address now: its key is chosen by that (fling_keys)."""
        mac = await self.loop.run_in_executor(None, KA.neighbour_mac, host)
        KV.VAULT.saw(host, {"mac": mac})

    def forgotten(self, host) -> bool:
        """This PC has a key for the TV but no pairing mark: the TV refused it (forgot us)."""
        return bool(host) and KV.VAULT.secret("atv", host) is not None and not self.paired(host)

    def recently_refused(self, host) -> bool:
        return time.monotonic() - self._auth_fail.get(host, -1e9) < AUTH_FAIL_MEMORY

    def may_try(self, host) -> bool:
        """Not marked paired, but worth one attempt: we have a cert the TV may still trust."""
        return bool(host) and KV.VAULT.secret("atv", host) is not None and not self.recently_refused(host)

    @staticmethod
    def unreachable(e) -> bool:
        """The TV didn't answer (off, asleep, a lost packet), as opposed to refusing this PC."""
        return type(e).__name__ in ("CannotConnect", "ConnectionClosed") or isinstance(e, (asyncio.TimeoutError, OSError))

    @staticmethod
    def rejection(e) -> bool:
        """A TLS alert that names this PC's certificate: the TV says no to it (not a hiccup)."""
        while e is not None:
            said = str(e).lower().replace("_", " ")
            if "bad certificate" in said or "certificate unknown" in said:
                return True
            e = e.__cause__ or e.__context__
        return False

    def _rejected(self, host, e):
        """Counts clear rejections. The TV has forgotten this PC once there were three or more
        over more than a minute, the same rule as on Android (Atv.rejectedLong)."""
        if not self.rejection(e):
            return
        now = time.monotonic()
        first, n, last = self._rejections.get(host, (now, 0, now))
        if now - last > 300:                       # an old streak: start over
            first, n = now, 0
        self._rejections[host] = (first, n + 1, now)
        if n + 1 >= 3 and now - first > 60:
            self._distrusted[host] = True
            self._rejections.pop(host, None)

    def _later(self, host, wait):
        """One quiet connect after `wait` seconds, if that TV is still the chosen one."""
        def go():
            self._again = None
            if not self._left(host) and not self.connected and not P.UPDATING:
                self.connect(host)

        def plan():
            if self._again is not None:
                self._again.cancel()
            self._again = self.loop.call_later(wait, go)
        self.loop.call_soon_threadsafe(plan)

    def _go(self, coro, host=None, quiet=False):
        """`host`: the TV the work is for. Not self.host: by the time it fails, the next TV's
        connect may have begun, and that one lost its pairing mark for the last one's refusal.
        `quiet`: nobody pressed anything (start, another TV chosen, the TV is back): a TV that
        doesn't answer is the dot's to show, not an error line."""
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        def done(f):
            e = None if f.cancelled() else f.exception()
            if isinstance(e, _Closed):
                return                                # closed on purpose (quit, update, new pairing)
            if e and P.UPDATING:
                print(f"remote: {type(e).__name__} while updating — ignored", flush=True)
                return                                # FlingPort is closing for the setup: no verdict now
            if e and quiet and self.unreachable(e):
                print(f"remote: {host} doesn't answer ({type(e).__name__})", flush=True)
                return
            if e:
                if type(e).__name__ == "InvalidAuth" and host:
                    if self.paired(host) and not self._distrusted.pop(host, False):
                        # a TLS hiccup (the TV restarts its remote service), not a "no" to this
                        # PC: the pairing stays, and it is tried again by itself
                        self._later(host, AUTH_FAIL_MEMORY + 1)
                        if quiet:
                            print(f"remote: {host} dropped the handshake, trying again later", flush=True)
                        else:
                            self._tell("error", host, self.RECONNECTING)
                        return
                    KV.VAULT.set_paired(host, False)
                    self._tell("pairing", host, "idle", "")      # the panel now shows "Pair"
                self._tell("error", host or self.host, self.message(e))
        fut.add_done_callback(done)
        return fut

    @staticmethod
    def message(e: Exception) -> str:
        n = type(e).__name__
        print(f"remote: {n}: {e}", flush=True)       # the details go to the log, not to the user
        if n == "InvalidAuth":
            return ("ТВ забыл этот компьютер. Нажмите «Подключить» и введите код с экрана ТВ.")
        if n == "CannotConnect":
            return ATV.UNANSWERED
        if n == "ConnectionClosed":
            return "Связь с ТВ прервалась. FlingPort переподключится сам."
        if isinstance(e, (asyncio.TimeoutError, TimeoutError)):
            return "ТВ не ответил. Попробуйте ещё раз."
        if n == "VoiceSessionInProgress":
            return "Голосовой поиск уже идёт."
        return str(e) or n

    def start_pairing(self, host):
        async def run():
            self._give_up()                        # a connect in progress or retrying ends now
            mine, self._pairing = self._gen, host
            say = self._pairing_voice(host, mine)
            say("starting")
            if KV.VAULT.error:                     # no new identity over keys that can't be read right now
                say("failed", "Ключи ТВ не открываются. Откройте «Настройки → Ключи».")
                return
            r = None
            try:
                await self._who(host)
                atv = KV.VAULT.secret("atv", host) or await self.loop.run_in_executor(None, KV.new_atv, P.CLIENT_NAME)
                async with self._lock:             # don't swap the remote under a running connect
                    if mine != self._gen or self._left(host):
                        return
                    if self.remote:
                        self.remote.disconnect()
                    r = self.remote = self._make(host, atv)
                    self.host, self._pairing_with = host, atv
                    self.connected = False
                await self._step(r.async_start_pairing(), self.CONNECT_S)
                if r is not self.remote:            # closed meanwhile (quit, update, another TV)
                    r.disconnect()                  # the code leaves that TV's screen
                    return
                say("pin")
                if mine == self._gen:
                    self._pin_task = asyncio.ensure_future(self._pin_watch(r, mine, say))
            except asyncio.CancelledError:          # _give_up: whoever called it says what comes next
                if r is not None:
                    r.disconnect()
            except Exception as e:
                if r is not None:
                    r.disconnect()
                if r is None or r is self.remote:   # else: cancelled; another TV chosen: _tell drops it
                    say("failed", self._pair_failed(e))
        asyncio.run_coroutine_threadsafe(run(), self.loop)

    def _pairing_voice(self, host, mine):
        """say(state, message) for the pairing `mine`: nothing once it was given up."""
        def say(st, msg=""):
            if mine != self._gen:
                return
            self._stage = st if st in ("starting", "pin", "verifying") else None
            if self._stage is None:
                self._pairing = None
            self._tell("pairing", host, st, msg)
        return say

    async def _pin_watch(self, r, mine, say):
        """The code is on the TV. Closed there, or nobody types it: said, and not asked for for ever."""
        lost = getattr(getattr(r, "_pairing_message_protocol", None), "on_con_lost", None)
        if lost is None:
            await asyncio.sleep(self.PIN_S)
        else:
            await asyncio.wait((lost,), timeout=self.PIN_S)
        if mine == self._gen and self._stage == "pin":
            r.disconnect()
            say("failed", self.CODE_GONE)

    def finish_pairing(self, pin):
        async def run():
            if self._stage != "pin":               # Enter and the sixth letter, or it was cancelled: sent once
                return
            # all of these may be the next TV's once the TV answers
            r, host, atv, mine = self.remote, self.host, self._pairing_with, self._gen
            say = self._pairing_voice(host, mine)
            say("verifying")
            try:
                await asyncio.wait_for(r.async_finish_pairing(pin), self.CONNECT_S)
            except Exception as e:
                r.disconnect()
                say("failed", self.WRONG_CODE if type(e).__name__ == "InvalidAuth" else self._pair_failed(e))
                return
            KV.VAULT.put("atv", {**atv, "paired": True}, host)
            self._auth_fail.pop(host, None)
            if mine == self._gen:
                say("idle")
                self._go(self._connect(host), host)     # paired whatever comes of this: its trouble is not the pairing's
        asyncio.run_coroutine_threadsafe(run(), self.loop)

    def _pair_failed(self, e: Exception) -> str:
        """While pairing, a dropped connection doesn't come back by itself: the person has to press again."""
        return self.message(TimeoutError() if type(e).__name__ == "ConnectionClosed" else e)

    def cancel_pairing(self, why=None):
        """`why`: it broke off by itself (the computer slept), said in place of the code."""
        async def run():
            host = self._pairing or self._target or self.host
            self._give_up()
            async with self._lock:
                if self.remote and self.host == host:
                    self.remote.disconnect()
                    self.remote = None
                    self.connected = False
            self._tell("pairing", host, "failed" if why else "idle", why or "")
            if self.paired(host) and not self._left(host):      # paired anew for nothing: the old link comes back
                self.connect(host)
        asyncio.run_coroutine_threadsafe(run(), self.loop)

    async def _connect(self, host):
        mine = [host]
        try:
            await self._connect_now(host, mine)
        finally:
            if self._linking is mine:                   # however it ended: "connecting" goes from the footer
                self._linking = None
                self._tell("link", host)

    async def _connect_now(self, host, mine):
        # One connect at a time: parallel ones (presses right after a wake-up) tore down
        # each other's half-open sessions.
        async with self._lock:
            if self._left(host):                    # pressed for the last TV, waiting here since
                raise _Closed()
            if self.connected and self.host == host and self.remote:
                return
            if self._pairing is not None:           # it would take the connection the code belongs to
                raise _Closed()
            if self.recently_refused(host):
                # refused a moment ago (the startup connect and the scan's both knock): the user was
                # told already and the mark is gone; a new pairing clears this
                raise _Closed()
            gen = self._gen
            self._linking = mine
            self._tell("link", host)
            await self._who(host)
            atv = KV.VAULT.secret("atv", host)
            if gen != self._gen or self._left(host) or not atv:
                if not atv:                             # another TV took this address: its own pairing is needed
                    self._tell("pairing", host, "idle", "")
                raise _Closed()
            if self.remote:
                self.remote.disconnect()
            remote = self.remote = self._make(host, atv)
            self.host = host
            self._front, self._told, self._ours = None, set(), 0
            # callbacks from a remote we have already replaced must not touch the live state
            remote.add_is_on_updated_callback(lambda on: remote is self.remote and self._tell("power", host, on))
            def app(a):
                if remote is self.remote:
                    self._fronted(a)
                    self._tell("app", host, a)
            remote.add_current_app_updated_callback(app)
            # the TV pushes its own volume whenever it changes (remote, our keys, CEC) — no polling
            remote.add_volume_info_updated_callback(
                lambda v: remote is self.remote and self._tell("volume", host, dict(v) if v else None))
            def avail(ok):
                if remote is not self.remote:
                    return
                self.connected = ok
                if not ok:
                    self._typing_cut(host)
                    self._tell("power", host, None)
                    self._tell("app", host, None)
                    self._tell("volume", host, None)
            remote.add_is_available_updated_callback(avail)
            # androidtvremote2 calls any TLS error "InvalidAuth: Need to pair again", and right after
            # a restart the TV may still hold the old session and drop the first handshakes: for a
            # known-good pair retry a few times — not for a TV that refused us a moment ago (each
            # queued press would wait another 12 s), and only while the pairing mark is there.
            def alive():
                return gen == self._gen and remote is self.remote

            def drop():
                remote.disconnect()
                raise _Closed()

            waits = (2, 4, 6) if self.paired(host) and not self.recently_refused(host) else ()
            for attempt in range(len(waits) + 1):
                try:
                    await self._step(remote.async_connect(), self.CONNECT_S)
                except BaseException as e:
                    self.connected = False
                    if not alive():
                        drop()
                    if type(e).__name__ == "InvalidAuth":
                        self._rejected(host, e)
                    if type(e).__name__ != "InvalidAuth" or attempt == len(waits):
                        if type(e).__name__ == "InvalidAuth":
                            self._auth_fail[host] = time.monotonic()
                        raise
                    print(f"remote: {e} — retrying in {waits[attempt]} s", flush=True)
                    self._retrying = host
                    try:
                        await self._step(asyncio.sleep(waits[attempt]), None)
                    except asyncio.CancelledError:
                        if alive():                     # the caller was cancelled, not the connect
                            raise
                    finally:
                        self._retrying = None
                    if not alive():
                        drop()
                    if not self.paired(host):          # paired again / forgotten meanwhile
                        raise
                    continue
                if not alive():                         # close() came while the handshake ran
                    drop()
                break
            if not self.paired(host):
                # the TV accepted our cert, so it does trust this PC: the mark was lost, not the pairing
                print("remote: the TV still trusts this PC — pairing mark restored", flush=True)
            KV.VAULT.put("atv", {**atv, "paired": True}, host)     # … and which TV it is, for its next address
            self._auth_fail.pop(host, None)
            self.connected = True
            self._rejections.pop(host, None)
            self._distrusted.pop(host, None)
            # the library's own loop ends for good at the first TLS error: from there on, ours
            remote.keep_reconnecting(lambda: remote is self.remote and self._later(host, 2))
            self._tell("power", host, remote.is_on)
            self._fronted(remote.current_app)
            self._tell("app", host, remote.current_app)
            if remote.volume_info:
                self._tell("volume", host, dict(remote.volume_info))

    def connect(self, host):
        if self.paired(host):
            self._go(self._connect(host), host, quiet=True)

    def _run_loop(self):
        try:
            self.loop.run_forever()
        finally:
            pending = asyncio.all_tasks(self.loop)
            for task in pending:
                task.cancel()
            if pending:
                self.loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            self.loop.close()

    def close(self, timeout: float = 2.0):
        if self._closed:
            return
        self._closed = True
        logging.getLogger("androidtvremote2").removeHandler(self._refusals)
        if self._field_msg in _REMOTE_TAPS:
            _REMOTE_TAPS.remove(self._field_msg)
        self.disconnect_session(timeout)
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(0.05)

    def disconnect_session(self, timeout: float = 2.0):
        """Close the remote session politely (quit, update), so the TV doesn't keep a
        half-open one that trips the next FlingPort's first connect. Blocks up to `timeout`."""
        async def run():
            self._give_up()                         # a connect in progress drops its own remote
            r, self.remote, self.connected = self.remote, None, False
            if r:
                r.disconnect()
                await asyncio.sleep(0.2)            # let the TLS close_notify reach the TV
        try:
            asyncio.run_coroutine_threadsafe(run(), self.loop).result(timeout)
        except Exception as e:
            print("remote: close:", e, flush=True)

    def connecting(self, host) -> bool:
        """A connect with this TV is under way, or waits for its next try."""
        return bool(host) and (self._linking == [host] or self._retrying == host)

    def retrying(self, host) -> bool:
        return bool(host) and self._retrying == host

    STALE_PRESS = 6.0

    def _send(self, host, fn, again=False, stale=None):
        """`again`: safe to repeat (opening an app): one more connect when the TV didn't answer.
        `stale`: a press that waited longer than this for the session is dropped."""
        if self._retrying == host:
            # the connect is waiting to retry: a press queued now would run 12 s late. Not sent,
            # and said so (it used to vanish without a word); the line goes once the TV is back
            print("remote: key dropped, still reconnecting", flush=True)
            self._tell("error", host, self.RECONNECTING)
            return None
        asked = time.monotonic()

        async def run():
            try:
                await self._connect(host)
            except Exception as e:
                if not again or not self.unreachable(e) or self._left(host):
                    raise
                await asyncio.sleep(1)
                await self._connect(host)
            if stale is not None and time.monotonic() - asked > stale:
                print("remote: stale press dropped", flush=True)
                return
            fn(self.remote)
        fut = self._go(run(), host)
        if stale is not None:                      # a TV that takes the connection and says nothing: the
            def late():                            # handshake waits a minute, and the press got no word
                if not fut.done():
                    self._tell("error", host, self.UNANSWERED)
            self.loop.call_soon_threadsafe(self.loop.call_later, stale, late)
        return fut

    UNANSWERED = "Пульт не отвечает: ТВ выключен или в другой сети. FlingPort подключится сам."
    CODE_GONE = "Код на ТВ закрылся. Попробуйте ещё раз."
    WRONG_CODE = "Код не подошёл. Попробуйте ещё раз: ТВ покажет новый код."
    RECONNECTING = "Пульт переподключается. Нажмите ещё раз через пару секунд."

    def key(self, host, code):
        def send(r):
            if code not in (24, 25, 164):          # the TV's focus or field is another one now
                self._ours = 0
            r.send_key_command(code)
        self._send(host, send, stale=self.STALE_PRESS)

    def set_power(self, host, on: bool):
        """Turn the TV on / off. Google TV takes only POWER over this protocol and ignores the
        one-way WAKEUP / SLEEP keys; POWER toggles, so it goes only when the TV says it is in
        the other state — asked once the session is up, not before. A TV that says nothing
        about its state gets the one-way key."""
        def send(r):
            if r.is_on is None:
                r.send_key_command(224 if on else 223)
            elif bool(r.is_on) != on:
                r.send_key_command(26)
            else:
                return
            if not on:
                self._tell("off_sent", host)
        self._send(host, send)

    def set_volume(self, host, target: int):
        """Walk the TV volume to `target` with VOLUME_UP / VOLUME_DOWN: the remote protocol has
        no "set level" command. A newer target replaces the walk in progress."""
        async def steps():
            await self._connect(host)
            r = self.remote
            stuck, top = 0, ((r.volume_info if r else None) or {}).get("max")
            for _ in range(200):                        # never more steps than a full scale twice
                v = r.volume_info if r and r is self.remote else None
                if not v or v.get("level") == target or v.get("max") != top:     # another output: other steps
                    return
                before = v["level"]
                r.send_key_command(24 if target > before else 25)
                # next step only once the TV has answered with its new level (or after 0.4 s),
                # so a slow TV doesn't overshoot
                for _ in range(20):
                    await asyncio.sleep(0.02)
                    if (r.volume_info or {}).get("level") != before:
                        stuck = 0
                        break
                else:
                    stuck += 1
                    if stuck >= 3:                      # the TV ignores the steps (limit, locked): stop
                        return

        async def walk():
            try:
                await steps()
            except asyncio.CancelledError:              # a newer target took over: its walk reports
                raise
            except Exception as e:
                print("remote: volume walk:", type(e).__name__, e, flush=True)
            self._tell("volume_walked", host)
        async def start():
            if self._vol_task and not self._vol_task.done():
                self._vol_task.cancel()
            self._vol_task = asyncio.ensure_future(walk())
        self._go(start())

    def launch(self, host, link):
        self._send(host, lambda r: r.send_launch_app_command(link), again=True)

    def text(self, host, s, live=False):
        """A whole line, at once. `live`: letters of LIVE's picture, with no Enter behind them."""
        def send(r):
            if self._own() is False:
                r.send_text(s)
                return

            async def once_known():
                own = await self._own_known()
                if r is not self.remote or self._left(host):
                    return
                if own:
                    self._tell("own_line", host, {"line": s, "pkg": self._front, "have": "", "live": live, "field": False})
                else:
                    r.send_text(s)
            self._go(once_known(), host)
        self._send(host, send, stale=self.STALE_PRESS)

    # Apps with a keyboard of their own (YouTube, Kinopoisk) open no field Android knows of: both IME counters
    # stay 0. Measured there: a-z, 0-9 and the space arrive; capitals come out small, signs as other signs,
    # Cyrillic not at all, and nobody says so; a DEL on the empty line is Back and closes the app; the focus
    # stands on a letter or the microphone, so Enter would press that.
    OWN_WAIT = 1.0

    def _fronted(self, app):
        """On self.loop: the app in front, as the TV tells."""
        if app == self._front:
            return
        self._front, self._front_at = app, time.monotonic()
        fld = self._fld
        self._told = {app} if fld is not None and fld.get("id", (app,))[0] in (app, "") else set()
        self._ours = 0
        if fld is None:
            self._want, self._after = None, []          # typed for the app before

    def _own(self) -> bool | None:
        """On self.loop: the app in front has a keyboard of its own. None: too early to say."""
        if self._fld is not None or not self._front or self._front in self._told:
            return False
        if self._front in OWN.KNOWN:
            return True
        if time.monotonic() - self._front_at < self.OWN_WAIT:
            return None
        return self.host in self._speak                 # else maybe it never tells: typed as ever

    async def _own_known(self) -> bool:
        while (own := self._own()) is None:
            await asyncio.sleep(0.05)
        return own

    def own_app(self, host) -> str:
        """The app in front on `host`, when the TV has reported no field in it; "" else. From any thread."""
        front = self._front
        return front if front and self.connected and host == self.host and self._fld is None \
            and front not in self._told and (front in OWN.KNOWN or host in self._speak) else ""

    def _own_type(self, want: str) -> None:
        """Typing into an app with its own keyboard: only what arrives, only DELs for what FlingPort typed."""
        r, have, p = self.remote, self._have, 0
        self._held = (self._front, time.monotonic() + self.STALE_PRESS)
        if not OWN.plain(want):
            return                                      # the line waits for Enter, whole, on the computer
        while p < min(len(have), len(want)) and have[p] == want[p]:
            p += 1
        if p == 0 and len(have) > self._ours:           # a new text after the focus moved: not a correction
            have = self._have = ""
            self._ours = 0
        gone = len(have) - p
        if gone > self._ours:
            return
        for _ in range(gone):
            r.send_key_command(67)
        if want[p:]:
            r.send_text(want[p:])
        self._have, self._ours = want, self._ours - gone + len(want) - p

    def own_text(self, host, s):
        """All of `s` arrives there (OWN.plain)."""
        self._send(host, lambda r: r.send_text(s), stale=self.STALE_PRESS)

    def own_done(self, line: str):
        """The line went to the app whole: what is typed next goes after it, and nothing of it is deleted."""
        def run():
            self._have, self._want, self._ours = line, None, 0
        self.loop.call_soon_threadsafe(run)

    @staticmethod
    def _no_field(ki) -> bool:
        """A key inject that names the app and says "no field": both counters 0, no text."""
        st = ki.text_field_status
        return not (ki.app_info.counter or st.counter_field or st.value)

    def _late_field(self, v: str) -> bool:
        """A field reported in an app that was taken for one with its own keyboard, with a line under way: the
        line goes on there, from what the field holds."""
        app, until = self._held
        self._held = (None, 0.0)
        return app is not None and app == self._front and time.monotonic() < until and self._want is not None \
            and v in ("", self._have)

    # The TV says when a text field opens (remote_ime_key_inject with text_field_status), what it
    # holds after every change, whoever made it (remote_ime_show_request), and when its keyboard
    # goes (a key inject without a field, or an empty batch edit with ime_counter 0). Seen on
    # Google TV 14. So the field's text is the TV's word, not a guess: the type field is brought
    # to it one step at a time, each step waiting for the TV's answer. A TV that answers nothing
    # gets the change at once, by FlingPort's own count of what it has typed.
    def _field_info(self, settled: bool):
        if self._fld is None:
            return None
        return {"value": self._have, "password": self._fld.get("password", False),
                "want": self._want, "settled": settled, "doubt": self._doubt,
                "n": self._seen}           # how much of what was typed here it speaks of

    def _pumping(self) -> bool:
        return self._pump_task is not None and not self._pump_task.done()

    def _field_gone(self, host, again=False):
        # `again`: only its keyboard went (Back): shown again on the same field, the TV says just
        # "keyboard up" (an empty batch edit with ime_counter 1), so the field is kept for that
        last = (self._fld, self._have) if again and self._fld is not None else None
        self._forget_field()
        self._last = last
        self._tell("field", host, None)

    def _forget_field(self):
        self._last = self._fld = self._want = None
        self._have, self._after, self._due, self._ours = "", [], [], 0
        self._silent = self._opaque = self._proved = self._doubt = False
        if self._echo is not None:
            self._echo.set()

    def _typing_cut(self, host):
        """The link broke, or what was typed waited for it too long: it isn't sent later. What the TV
        has of it nobody knows now, so the next text starts anew."""
        self._epoch, self._seen = object(), self._typed
        self._field_gone(host)
        self._tell("cut", host)

    def _heard(self, v) -> bool:
        """The TV says its field reads `v`. True: that is news; False: it speaks of an earlier change of
        ours (a slow TV), and has the later ones still to say."""
        now = time.monotonic()
        due = [t for t, until in self._due if until > now]
        if v in due:
            del self._due[:len(self._due) - len(due) + due.index(v) + 1]
            return not self._due
        self._due = []
        return True

    def _field_msg(self, proto, m):
        """On self.loop: one message from a TV. Only the live session's count."""
        r = self.remote
        if r is None or getattr(r, "_remote_message_protocol", None) is not proto:
            return
        host = self.host
        if m.HasField("remote_ime_key_inject"):
            ki = m.remote_ime_key_inject
            if ki.HasField("text_field_status") and not self._no_field(ki):
                v, was = ki.text_field_status.value, self._fld
                fld = {"password": KB.is_password(ki.app_info.int2),
                       "id": (ki.app_info.app_package, ki.text_field_status.label)}
                same = was is not None and was.get("id", fld["id"]) == fld["id"] \
                    and (v == self._have or KB.masked(v) or any(v == t for t, _ in self._due))
                self._fld = fld
                self._told.add(self._front)
                self._speak.add(host)
                late = was is None and not self._pumping() and self._late_field(v)
                if not same:
                    # dots in place of the text: typing goes by FlingPort's own count from an empty field
                    if was is not None or not self._pumping() and not late:
                        self._want, self._after = None, []     # a new field: nothing of the last one is owed
                    if not any(v == t for t, _ in self._due):
                        self._have = "" if KB.masked(v) else v
                    self._silent, self._opaque, self._proved, self._doubt = False, KB.masked(v), False, False
                    if was is not None and self._echo is not None:
                        self._echo.set()
                if late:
                    self._pump_task = asyncio.ensure_future(self._pump(host))
                self._tell("field", host, self._field_info(not self._pumping()))
            elif self._fld is not None:
                self._field_gone(host)
        elif m.HasField("remote_ime_show_request") \
                and m.remote_ime_show_request.HasField("remote_text_field_status"):
            v, late = m.remote_ime_show_request.remote_text_field_status.value, False
            if self._fld is None:
                late = not self._pumping() and self._late_field(v)
                self._fld = {"password": False}
                self._told.add(self._front)
                self._speak.add(host)
            if KB.masked(v):
                self._opaque = True
            news = self._heard(v)
            if news:
                self._silent = False
            if not self._opaque and news:
                self._have = v
                if late:
                    self._pump_task = asyncio.ensure_future(self._pump(host))
                elif not self._pumping() and self._want is not None and self._want != self._have:
                    self._want = None              # changed on the TV itself: its text is the one now
            if self._echo is not None:
                self._echo.set()
            self._tell("field", host, self._field_info(not self._pumping()))
        elif m.HasField("remote_ime_batch_edit"):
            be = m.remote_ime_batch_edit
            if self._fld is not None and not be.edit_info and be.ime_counter == 0:
                self._field_gone(host, again=True)
            elif self._fld is None and not be.edit_info and be.ime_counter and self._last:
                (self._fld, self._have), self._last = self._last, None
                self._tell("field", host, self._field_info(True))

    def _type_go(self, host, change):
        if self._retrying == host:
            self._tell("error", host, self.RECONNECTING)
            self.loop.call_soon_threadsafe(self._typing_cut, host)
            return
        epoch, asked = self._epoch, time.monotonic()

        async def run():
            try:
                await self._connect(host)
            except Exception:
                if epoch is self._epoch and not self._left(host):
                    self._typing_cut(host)
                raise
            if epoch is not self._epoch:            # the field was left, another TV chosen, the link broke
                return
            if time.monotonic() - asked > self.STALE_PRESS:
                self._typing_cut(host)
                return
            change()
            if not self._pumping():
                self._pump_task = asyncio.ensure_future(self._pump(host))
        self._go(run(), host)

    def type_to(self, host, text: str):
        """The TV's focused field is to read `text` (what the panel's type field reads now)."""
        self._typed += 1
        n = self._typed

        def change():
            self._want, self._seen = text, n
        self._type_go(host, change)

    def type_key(self, host, code: int):
        """A key (Enter) that must come after the text is all on the TV."""
        self._type_go(host, lambda: self._after.append(int(code)))

    def type_reset(self):
        """The type field was closed or opened anew: nothing is owed. Our own count starts from
        nothing; a field the TV reports keeps the TV's text."""
        self._epoch = object()                      # still waiting for the link: not sent any more
        self._typed += 1
        n = self._typed

        def run():
            self._want, self._after, self._seen = None, [], max(n, self._seen)
            self._held = (None, 0.0)
            if self._fld is None:
                self._have, self._due, self._ours = "", [], 0
        self.loop.call_soon_threadsafe(run)

    def type_left(self):
        """The keyboard left the type field: what still waits for the link is not sent once it is up."""
        self._epoch = object()
        self.loop.call_soon_threadsafe(setattr, self, "_ours", 0)     # LIVE may move the TV's focus meanwhile

    async def _pump(self, host):
        if self._echo is None:
            self._echo = asyncio.Event()
        try:
            await self._own_known()
            open_, stuck = self._fld is not None, 0
            for _ in range(800):                       # far above any real text: never an endless loop
                r, want = self.remote, self._want
                if open_ and self._fld is None:        # the field closed under the typing
                    break
                open_ = self._fld is not None
                if r is None or want is None or self._left(host) or self._have == want:
                    break
                if self._own():
                    self._own_type(want)
                    break
                have, until = self._have, time.monotonic() + 5
                gone = KB.steps(have, want)
                add = want[len(gone[-1] if gone else have):]
                if self._silent or self._opaque:
                    for t in gone:
                        r.send_key_command(67)         # KEYCODE_DEL
                    if add:
                        r.send_text(add)
                    self._have = want
                    self._due += [(t, until) for t in (*gone, want)]
                    break
                self._echo.clear()
                if gone:                               # all at once: one by one, each waiting for
                    for _ in gone:                     # the TV's answer, a long delete crawled
                        r.send_key_command(67)
                    expect = gone[-1]
                    self._due += [(t, until) for t in gone]
                else:
                    r.send_text(add)
                    expect = have + add
                    self._due.append((expect, until))
                heard = False
                while True:                            # an answer may still be about the change before
                    try:
                        await asyncio.wait_for(self._echo.wait(), 0.4)
                    except asyncio.TimeoutError:
                        break
                    heard = True
                    if self._fld is None or self._want is None or self._opaque or (
                            self._have == expect and not self._due):
                        break
                    self._echo.clear()
                if (self._fld is None and open_) or self._want is None:
                    continue
                if not heard or self._due or self._opaque:     # nothing, or not all of it yet; dots
                    self._silent, self._have = not self._opaque, expect
                    continue
                if self._have == expect:
                    self._proved, self._doubt = self._proved or bool(expect), False
                    continue
                if self._have != have or self._proved:
                    # it took it in its own way (a limit, capital letters, somebody typing on the TV too):
                    # its text is the one now, with what was typed here since
                    self._want = self._have + self._want[len(expect):] if not gone and self._want.startswith(expect) else self._want
                    stuck += 1
                    if stuck > 2 or gone and self._have == have:
                        self._want = None
                    continue
                # typed, and the TV goes on saying the same: some apps never tell. From here on by
                # our own count, or the same letters would be typed again and again
                self._opaque, self._have, self._doubt = True, expect, True
            r = self.remote
            keys, self._after = self._after, []
            if self._own() is not False:               # Enter would press the letter or the microphone in focus
                if keys and r is not None and not self._left(host):
                    self._tell("own_line", host, {"line": self._want or "", "pkg": self._front,
                                                  "have": self._have, "live": False, "field": True})
            elif r is not None and not self._left(host) and not (open_ and self._fld is None):
                for code in keys:                      # not into what the TV shows instead of the field
                    r.send_key_command(code)
            if keys and self._fld is None and self._own() is False:      # sent off on a TV that reports no field
                self._have, self._want = "", None
        finally:
            self._pump_task = None
            if self._fld is not None:
                self._tell("field", host, self._field_info(True))

    # voice: mic → 16-bit mono 8 kHz PCM → TV voice search
    def voice_start(self, host):
        why = P.MicRecorder.available()
        async def run():
            await self._connect(host)
            stream, loop = await self.remote.start_voice(), self.loop
            if self._left(host):                    # another TV chosen meanwhile: no microphone
                stream.end()
                return
            self._voice_stream = stream
            self._rec = P.MicRecorder()
            try:
                self._rec.start(lambda chunk: loop.call_soon_threadsafe(stream.send_chunk, chunk))
            except Exception:
                self._rec = None
                stream.end()
                self._voice_stream = None
                raise
            self.voice.emit(True)
        if why:
            self.error.emit(why)
            return
        self._go(run(), host)

    def voice_stop(self):
        async def run():
            if self._rec:
                self._rec.stop()
                await asyncio.sleep(0.15)
                self._rec = None
            if self._voice_stream:
                self._voice_stream.end()
                self._voice_stream = None
            self.voice.emit(False)
        self._go(run())

# ---------------------------------------------------------------- app state (AppState.swift)

# ---------------------------------------------------------------- YouTube Lounge (what native YouTube on the TV is really playing)

_YT_STATE = {"Playing": "PLAYING", "Paused": "PAUSED", "Starting": "BUFFERING",
             "Advertisement": "PLAYING", "AdSkipped": "PLAYING", "Cued": "PAUSED"}


class Lounge(QObject):
    """Linked once with the TV's YouTube app ('Link with TV code'); then the
    TV pushes now-playing / position / state live, and accepts play, pause,
    seek, next, previous."""
    update = pyqtSignal(dict)
    linked = pyqtSignal(bool, str)

    def __init__(self, loop, conf: dict):
        super().__init__()
        self.loop, self.conf = loop, conf
        self.api = None
        self._task = None

    @property
    def is_linked(self):
        return bool(self.conf.get("yt_lounge"))

    def start(self):
        if self.is_linked and self._task is None:
            self._task = asyncio.run_coroutine_threadsafe(self._run(), self.loop)

    def _listener(self):
        from pyytlounge import EventListener
        outer = self

        def st(ev):
            return _YT_STATE.get(getattr(ev.state, "name", ""), "IDLE")

        class L(EventListener):
            async def now_playing_changed(self, ev):
                outer.update.emit({"video_id": ev.video_id, "elapsed": ev.current_time,
                                   "duration": ev.duration, "state": st(ev) if ev.video_id else "IDLE"})

            async def playback_state_changed(self, ev):
                outer.update.emit({"elapsed": ev.current_time, "duration": ev.duration, "state": st(ev)})

            async def disconnected(self, ev):
                outer.update.emit({"state": "IDLE", "video_id": None})
        return L()

    async def _run(self):
        from pyytlounge import YtLoungeApi
        while True:
            try:
                async with YtLoungeApi(P.CLIENT_NAME, self._listener()) as api:
                    api.load_auth_state(self.conf["yt_lounge"])
                    self.api = api
                    while True:
                        if not api.linked():
                            await api.refresh_auth()
                            self._save(api)
                        if not api.connected():
                            if not await api.connect():
                                await api.refresh_auth()
                                self._save(api)
                                if not await api.connect():
                                    raise RuntimeError("YouTube на ТВ не отвечает")
                        sub = asyncio.ensure_future(api.subscribe())
                        await asyncio.sleep(1.0)
                        try:
                            await api.get_now_playing()
                        except Exception:
                            pass
                        await sub
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print("lounge:", type(e).__name__, e, flush=True)
            self.api = None
            await asyncio.sleep(5)

    def _save(self, api):
        self.conf["yt_lounge"] = api.store_auth_state()
        save_conf(self.conf)

    def pair(self, code: str):
        code = re.sub(r"\D", "", code)
        async def run():
            from pyytlounge import YtLoungeApi
            try:
                async with YtLoungeApi(P.CLIENT_NAME) as api:
                    if not await api.pair(code):
                        raise RuntimeError("код не подошёл")
                    self._save(api)
                self.linked.emit(True, "")
                if self._task:                        # still talks to the app linked before
                    self._task.cancel()
                    self._task = self.api = None
                self.start()
            except Exception as e:
                self.linked.emit(False, f"Не удалось связать с YouTube: {e or type(e).__name__}. "
                                        "Проверьте код — он действует несколько минут.")
        asyncio.run_coroutine_threadsafe(run(), self.loop)

    def command(self, name, *args):
        api = self.api
        if api is None or not api.connected():
            return False
        asyncio.run_coroutine_threadsafe(getattr(api, name)(*args), self.loop)
        return True


# ---------------------------------------------------------------- Bluetooth remote (bt_remote.py service)

BT_SOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"{HOME}/.cache/fling", "fling-bt.sock")
BT_SUPPORTED = P.IS_LINUX          # BlueZ GATT peripheral; Windows can't act as a BLE HID remote
BT_NAMES = {26: "power", 3: "home", 4: "back", 19: "up", 20: "down", 21: "left", 22: "right",
            23: "ok", 24: "vol_up", 25: "vol_down", 164: "mute", 85: "play_pause", 89: "rewind", 90: "ffwd"}


on_battery = P.on_battery


def bt_call(cmd: str, timeout=1.5) -> dict:
    if not BT_SUPPORTED:
        return {}
    import socket as _s
    c = _s.socket(_s.AF_UNIX, _s.SOCK_STREAM)
    c.settimeout(timeout)
    try:
        c.connect(BT_SOCK)
        # one command per call: a line break inside typed text must not start a second one
        c.sendall(cmd.replace("\r", " ").replace("\n", " ").encode())
        return json.loads(c.recv(65536).decode() or "{}")
    finally:
        c.close()


def bt_ensure_running():
    if not BT_SUPPORTED:
        return
    try:
        bt_call("status", 0.5)
    except OSError:
        os.makedirs(f"{HOME}/.cache/fling", exist_ok=True)
        here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bt_remote.py")
        script = here if os.path.isfile(here) else f"{DATA}/bt_remote.py"   # next to the app (/opt, AppImage)
        subprocess.Popen(["/usr/bin/python3", script, "serve"],
                         stdout=open(f"{HOME}/.cache/fling/bt.log", "a"), stderr=subprocess.STDOUT,
                         start_new_session=True)


# ---------------------------------------------------------------- TV media session over ADB (real now-playing)

_THUMB: dict = {}
_THUMB_MISS: dict = {}
_ADB = P.find_adb()


def _tools_changed():
    """A tool was installed, removed or chosen in the Tools window: use that adb from now on."""
    global _ADB
    _ADB = P.find_adb()
    for ip, (st, _until) in list(_ADB_HOST.items()):
        if st == "missing":
            _ADB_HOST.pop(ip, None)


fling_tools.on_change(_tools_changed)

# Per-TV ADB state so we don't re-hit the TV's "Allow debugging?" every few seconds.
# state → device | unauthorized | closed | offline | missing; until → monotonic deadline
_ADB_HOST: dict[str, tuple[str, float]] = {}
_ADB_BACKOFF = {"unauthorized": 300.0, "closed": 60.0, "offline": 30.0, "missing": 3600.0}


_ADB_FAILS: dict[str, int] = {}    # ip → failed checks in a row ("offline"): the wait grows
_ADB_SAID: dict[str, str] = {}      # ip → the last state written to the log (once per change)


_ADB_UP: list = []      # callbacks(ip) when a TV's ADB link comes up (State: keep it reachable asleep)
_ADB_HELD: set = set()  # TVs whose ADB link worked in this run and was not closed or refused since
_ADB_OFF: set = set()   # TVs whose ADB was switched off by hand ("Disconnect ADB"): quiet until asked for
ADB_HOLD_FAILS = 2


def adb_usable(state, held: bool, fails: int) -> bool:
    """ADB to the TV is to be counted on: it answers, or it did and has missed no more than two
    checks in a row (weak Wi-Fi, a short sleep). The panel doesn't change for less."""
    return state == "device" or (state == "offline" and held and fails <= ADB_HOLD_FAILS)


def _adb_say(ip: str, state: str):
    if ip and _ADB_SAID.get(ip) != state:
        _ADB_SAID[ip] = state
        print(f"adb: {ip} {state}", flush=True)
        if state == "device":
            for cb in list(_ADB_UP):
                threading.Thread(target=cb, args=(ip,), daemon=True).start()


def _adb_remember(ip: str, state: str):
    WFA.forget(ip)                             # no link: the TV that answers here next may be another one
    KQ.forget(ip)
    if state == "offline":
        # A dropped link (TV asleep, Wi-Fi hiccup, another program on the same adb server)
        # usually comes back: look again soon, then less and less often — 5, 10, 20 … 120 s.
        n = _ADB_FAILS.get(ip, 0) + 1
        _ADB_FAILS[ip] = n
        wait = min(120.0, 5.0 * 2 ** (n - 1))
    else:
        wait = _ADB_BACKOFF.get(state, 15.0)   # unauthorized: 5 min — never re-prompt the TV
        _ADB_HELD.discard(ip)
    _adb_say(ip, state)
    _ADB_HOST[ip] = (state, time.monotonic() + wait)


def _adb_good(ip: str):
    if ip in _ADB_OFF:                        # a read that was under way when it was switched off
        return
    _ADB_FAILS.pop(ip, None)
    _ADB_HELD.add(ip)
    _adb_say(ip, "device")
    _ADB_HOST[ip] = ("device", 0.0)


def _adb_retry_now(ip: str):
    """The TV answers again: its ADB is looked at now, not when the wait is over (up to 2 min).
    Not "unauthorized": a new connection would ask the person again."""
    st, _until = _ADB_HOST.get(ip, ("", 0.0))
    if st in ("offline", "closed"):
        _ADB_HOST[ip] = (st, 0.0)


def _adb_cached(ip: str) -> str | None:
    if ip in _ADB_OFF:
        return "offline"
    hit = _ADB_HOST.get(ip)
    if not hit:
        return None
    state, until = hit
    if state == "device":
        return None                       # always re-check a working link lightly via shell
    if time.monotonic() < until:
        return state
    return None


def adb_port_for(ip: str, conf: dict | None = None) -> int:
    """The ADB port that last worked for this TV (each TV its own), else 5555. The one global port
    counts only in settings that know no TV's own: later it is just the last connected TV's."""
    c = conf if conf is not None else live_conf()
    try:
        own = c.get("adb_ports") or {}
        return int(own.get(ip) or (not own and c.get("adb_port")) or 5555)
    except (TypeError, ValueError):
        return 5555


_MDNS: dict = {"at": -99.0, "map": {}}


def adb_mdns(max_age: float = 4.0) -> dict:
    """TVs that announce ADB on the network (adb's own mDNS):
    {ip: {"adb": 5555, "connect": 36319, "pairing": 41233}}. "connect" is Android 11+'s wireless
    debugging, whose port changes on every reboot; "pairing" appears while the TV shows
    "Pair with code". So nobody has to type a port."""
    now = time.monotonic()
    if now - _MDNS["at"] < max_age:
        return _MDNS["map"]
    out: dict = {}
    if P.adb_available():
        try:
            r = P.run([_ADB, "mdns", "services"], capture_output=True, text=True, timeout=6)
            kinds = {"_adb._tcp": "adb", "_adb-tls-connect._tcp": "connect", "_adb-tls-pairing._tcp": "pairing"}
            for line in (r.stdout or "").splitlines():
                parts = line.split()
                if len(parts) < 3:
                    continue
                kind = kinds.get(parts[-2].rstrip("."))
                host, _, port = parts[-1].rpartition(":")
                if kind and port.isdigit() and _is_ipv4(host):
                    out.setdefault(host, {})[kind] = int(port)
        except Exception as e:
            print("adb mdns:", e, flush=True)
    _MDNS.update(at=now, map=out)
    return out


# Settings screens `State.adb_action` opens on the TV: action → (intent, what to say). Fixed
# strings only — `adb shell` joins its arguments into one command line for the TV's sh.
_ADB_SCREENS = {
    "settings": ("android.settings.SETTINGS", "Открыл настройки ТВ"),
    "apps": ("android.settings.APPLICATION_SETTINGS", "Открыл список приложений"),
    "devopts": ("android.settings.APPLICATION_DEVELOPMENT_SETTINGS", "Открыл «Для разработчиков» на ТВ"),
}


class AdbTimeout(subprocess.TimeoutExpired):
    """adb ran out of time on this TV. In words: the plain exception is adb's whole command line."""
    def __str__(self):
        return "ТВ не ответил"


def _adb_do(*args, timeout: float = 6):
    """One adb command that talks to the server (connect, disconnect, devices); None: it hung or
    didn't start."""
    try:
        r = P.run([_ADB, *args], capture_output=True, text=True, timeout=timeout,
                  encoding="utf-8", errors="replace")
    except (subprocess.TimeoutExpired, OSError) as e:
        print(f"adb: {args[0]}: {type(e).__name__}", flush=True)
        return None
    if args[0] == "connect" and (r.stdout or "").startswith("connected to"):      # anew, not "already connected to"
        AG.forget_link(args[1])                    # what the old connection didn't reach says nothing about this one
    return r


def _adb_links() -> dict[str, str]:
    """`adb devices`: {serial: device | unauthorized | offline …}."""
    r = _adb_do("devices", timeout=5)
    rows = [line.split() for line in ((r.stdout if r else "") or "").splitlines()]
    return {w[0]: w[1] for w in rows if len(w) == 2}


def _adb_alive(serial: str) -> bool | None:
    """Does the TV itself answer on this link? `adb devices` and get-state only say what the
    server remembers: after the computer slept, a link that is gone is still "device" there.
    None: no answer in time (a busy TV)."""
    try:
        return P.run([_ADB, "-s", serial, "shell", "true"], capture_output=True, timeout=6).returncode == 0
    except subprocess.TimeoutExpired:
        return None
    except OSError:
        return False


def _adb_link(serial: str) -> str | None:
    """`adb connect`, and what the link is then: device | unauthorized | offline, None: no link.
    A link the server still lists but that is dead ("offline", or "device" without an answer) is
    dropped and made again, once: `adb connect` alone only says "already connected" to it."""
    st = None
    for again in (False, True):
        made = _adb_do("connect", serial, timeout=8)
        st = _adb_links().get(serial)
        if st == "device" and _adb_alive(serial) is False:
            st = "offline"
        if st == "authorizing":
            st = "unauthorized"
        if st in ("device", "unauthorized") or (st is None and made is not None):
            return st
        _adb_do("disconnect", serial)
        if made is None:                      # the port took the connection and said nothing: no second wait
            return None
    return st


def _adb_serial(ip: str, port: int | None = None) -> str:
    """`ip:port` for adb -s / connect. Wireless debugging often uses a non-5555 port."""
    return f"{ip}:{int(port or adb_port_for(ip))}"


def adb_cmd(ip: str, args: list[str], timeout: int = 20) -> subprocess.CompletedProcess:
    """Run `adb -s ip:port …args` against the remembered wireless port. AdbTimeout: no answer in time."""
    try:
        return P.run([_ADB, "-s", _adb_serial(ip), *args],
                     capture_output=True, text=True, timeout=timeout,
                     encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired as e:
        raise AdbTimeout(e.cmd, e.timeout) from None


# One fixed command line for the TV's sh (nothing from the user goes into it): key=value lines
_TV_INFO_CMD = ("echo maker=$(getprop ro.product.manufacturer); echo model=$(getprop ro.product.model); "
                "echo android=$(getprop ro.build.version.release); echo sdk=$(getprop ro.build.version.sdk); "
                "echo screen=$(wm size | tail -n 1 | cut -d: -f2); echo data=$(df -h /data | tail -n 1)")


def adb_volume(ip: str) -> tuple[int, int] | None:
    """(level, max) of the TV's music stream over ADB; None when it doesn't say."""
    r = adb_cmd(ip, ["shell", "cmd", "media_session", "volume", "--stream", "3", "--get"], timeout=8)
    m = re.search(r"volume is (\d+) in range \[0\.\.(\d+)\]", r.stdout or "")
    return (int(m.group(1)), int(m.group(2))) if m and int(m.group(2)) > 0 else None


def adb_set_volume(ip: str, pct: int) -> tuple[int, int] | None:
    """Set the TV's music stream to pct % of its scale; (level, max) as the TV has it after.
    Fling Agent sets it directly. Without it: `media_session volume --set`, which Android 14
    accepts and ignores (seen on Google TV 14; `cmd audio set-volume` too) — so the level is read
    back, and what is still missing is walked with the volume keys, as a remote would."""
    lk = AG.link_for(_ADB, _adb_serial(ip))
    if lk is not None and lk.has("volume") and AG.answering(_adb_serial(ip), lk):
        try:
            v = lk.volume(set=round(pct * lk.volume()["max"] / 100))
            return int(v["level"]), int(v["max"])
        except (AG.AgentError, KeyError, TypeError, ValueError):
            pass
    now = adb_volume(ip)
    if not now:
        raise OSError("the TV didn't say its volume")
    want = max(0, min(now[1], round(pct * now[1] / 100)))
    if now[0] == want:
        return now
    adb_cmd(ip, ["shell", "cmd", "media_session", "volume", "--stream", "3", "--set", str(want)], timeout=8)
    # a level that can't be read ends the walk: the same burst again, blind, ran to 0 or to the top
    now = adb_volume(ip)
    stuck = 0
    for _ in range(12):                              # a 0..100 scale is four calls of 30 keys
        if not now:
            raise OSError("the TV didn't say its volume")
        if now[0] == want or stuck >= 3:             # three calls that moved nothing: fixed volume
            break
        before = now[0]
        code = "24" if want > before else "25"
        adb_cmd(ip, ["shell", "input", "keyevent", *[code] * min(30, abs(want - before))], timeout=15)
        time.sleep(0.3)
        now = adb_volume(ip)
        stuck = stuck + 1 if now and now[0] == before else 0
    if not now:
        raise OSError("the TV didn't say its volume")
    return now


def adb_wake_probe(ip: str) -> bool:
    """After Wake-on-LAN: is the box back? A TCP check first (cheap), then one adb connect. A box
    that started anew has another wireless debugging port: the one it announces."""
    port = next((p for p in (adb_port_for(ip), adb_mdns().get(ip, {}).get("connect"))
                 if p and _port_answers(ip, p)), None)
    return bool(port) and adb_state(ip, force=True, port=port) == "device"


def is_firetv(maker: str, model: str) -> bool:
    return (maker or "").strip().lower() == "amazon" or (model or "").strip().upper().startswith("AFT")


def adb_firetv(ip: str) -> str | None:
    """The model (AFT…) when the box is an Amazon Fire TV, else None."""
    r = adb_cmd(ip, ["shell", "echo $(getprop ro.product.manufacturer)/$(getprop ro.product.model)"], timeout=8)
    maker, _, model = (r.stdout or "").strip().partition("/")
    return (model.strip() or "Fire TV") if r.returncode == 0 and is_firetv(maker, model) else None


def adb_tv_info(ip: str) -> dict:
    """The TV's maker, model, Android version and API level, screen size and free storage."""
    r = adb_cmd(ip, ["shell", _TV_INFO_CMD + TVI.MORE_CMD], timeout=12)
    out = {}
    for line in (r.stdout or "").splitlines():
        k, _, v = line.partition("=")
        if k in ("maker", "model", "android", "sdk", "screen", "data") and v.strip():
            out[k] = v.strip()
    df = out.pop("data", "").split()          # filesystem size used available use% mount
    if len(df) >= 4:
        out["total"], out["free"] = df[1], df[3]
    return {**out, **TVI.more(r.stdout or "")}


class AppClocks:
    """Where an app is in its video, from its last report: the position and when that was. YouTube on a box
    that has slept dates its reports by a clock of its own, hours behind the TV's (44 h seen): the time since then
    ran past the end of every video, and Android itself cuts it to the length. How far that clock is behind
    shows when a new report comes while we are looking; until then the position isn't known (None).
    Milliseconds of the TV's elapsedRealtime; `seen` in ours."""
    LOOK = 15000                                 # a report is new if the look before it is no older
    LONG = 12 * 3600000                          # the length isn't known: longer than that is no video

    def __init__(self):
        self.by = {}                             # (ip, package) → (report's time, when we last looked, how far behind or None)

    def own(self, ip, package) -> bool:
        """This app's clock isn't the TV's."""
        was = self.by.get((ip, package))
        return was is not None and was[2] != 0

    def position(self, ip, package, pos, upd, speed, now, length=None, playing=True, seen=None) -> float | None:
        seen = time.monotonic() * 1000 if seen is None else seen
        was, gap = self.by.get((ip, package)), now - upd
        behind = was[2] if was else 0
        if was and upd != was[0]:
            since = seen - was[1]
            if not (behind is not None and -2000 <= gap - behind <= since + 2000):       # not what we knew
                behind = 0 if -2000 <= gap <= since + 2000 else gap if since <= self.LOOK else None
        at = pos if not playing else None if behind is None else pos + max(0, gap - behind) * speed
        if playing and at is not None and at > (length + 2000 if length else self.LONG):
            at = behind = None
        self.by[(ip, package)] = (upd, seen, behind)
        return at


CLOCKS = AppClocks()


def adb_now_playing(ip: str) -> dict | None:
    """Parse `dumpsys media_session` on the TV: the active app's real title,
    artist, play state and position. None when ADB isn't authorised."""
    if not _is_ipv4(ip) or not P.adb_available():
        return None
    cached = _adb_cached(ip)
    if cached in ("unauthorized", "closed", "missing", "offline"):
        return None                       # do not `adb connect` again — that re-prompts the TV
    serial = _adb_serial(ip)
    lk = AG.link_for(_ADB, serial)
    if lk is not None and lk.has("now"):
        try:
            d = AG.now_playing(lk.now())
        except AG.AgentError:
            d = None
            AG.answering(serial, lk)      # a frozen agent's link goes, or every read waits it out
        if d is not None:
            _adb_good(ip)
            end = d.get("duration")
            if not (CLOCKS.own(ip, d.get("package")) or d["state"] == "PLAYING" and end and d["elapsed"] >= end - 1):
                return d
            raw = _dumpsys_now_playing(ip, serial, end)          # the app's own report, not cut to the length
            if raw is None or raw.get("package") != d.get("package"):
                return d
            return {**d, "state": raw["state"], "elapsed": raw["elapsed"]}
    return _dumpsys_now_playing(ip, serial)


def _adb_heal(ip: str, serial: str) -> str | None:
    """The link stopped working and nobody asked: drop it and connect again, once. The serial to go
    on with, or None (remembered, with its wait). Never kill-server — the adb server may be shared
    with other programs on this computer."""
    if ip in _ADB_OFF:
        return None
    if _adb_links().get(serial) == "unauthorized":     # its question stands or was refused: a new
        _adb_remember(ip, "unauthorized")              # connection would only ask again
        return None
    _adb_do("disconnect", serial)
    port = int(serial.rpartition(":")[2])
    if _port_answers(ip, port):
        _adb_do("connect", serial)
        if _adb_links().get(serial) == "unauthorized":
            _adb_remember(ip, "unauthorized")
            return None
        return serial
    # wireless debugging gets another port each time the TV restarts: the one it announces now
    new = adb_mdns().get(ip, {}).get("connect")
    if new and new != port:
        return _adb_serial(ip) if adb_state(ip, force=True, port=new) == "device" else None
    _adb_remember(ip, "offline")
    return None


def _dumpsys_now_playing(ip: str, serial: str, length: float | None = None) -> dict | None:
    """`length`: the video's, in seconds, when it is known."""
    def read():
        """The report; False: the link gave none; None: no answer in time."""
        try:
            r = P.run([_ADB, "-s", serial, "shell", "dumpsys media_session; echo __UP__; cat /proc/uptime"],
                      capture_output=True, text=True, timeout=6, encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            return None
        return r if r.returncode == 0 and "__UP__" in r.stdout else False
    r = read()
    if r is None and not _ADB_FAILS.get(ip):  # one slow answer: a busy TV keeps its link (LIVE runs over it)
        _adb_remember(ip, "offline")
        return None
    if not r:
        # Only one quiet reconnect attempt; skip if the TV already refused us
        if _adb_cached(ip) == "unauthorized" or not (serial := _adb_heal(ip, serial)):
            return None
        r = read()
        if not r:
            # TV off / debugging switched off: rest a while, or every poll starts four adb.exe
            _adb_remember(ip, "offline")
            return None
    _adb_good(ip)
    body, up = r.stdout.split("__UP__", 1)
    uptime_ms = float(up.split()[0]) * 1000
    sessions, cur = [], None
    for line in body.splitlines():
        l = line.strip()
        if l.startswith("package="):
            cur = {"package": l[8:]}
            sessions.append(cur)
        elif cur is None:
            continue
        elif l.startswith("active="):
            cur["active"] = l.endswith("true")
        elif l.startswith("state=PlaybackState"):
            # "state=3, …" on older Android, "state=PLAYING(3), …" on newer (Google TV)
            m = re.search(r"state=(?:[A-Z_]+\()?(\d+)\)?, position=(-?\d+).*?speed=([\d.]+), updated=(\d+)", l)
            if m:
                cur.update(st=int(m[1]), pos=int(m[2]), speed=float(m[3]), upd=int(m[4]))
        elif l.startswith("metadata:") and "description=" in l:
            parts = [x.strip() for x in l.split("description=", 1)[1].split(",")]
            # description = "title, subtitle, description" — titles may contain commas
            if len(parts) >= 3:
                cur["title"] = ", ".join(parts[:-2])
                cur["artist"] = None if parts[-2] == "null" else parts[-2]
            else:
                cur["title"] = parts[0]
    # playing (3) beats buffering (6) beats paused (2); skip Cast's stale mediashell when another app is live.
    # A paused / buffering session the app made inactive is left over (Netflix an hour ago): only a playing
    # one counts then, or Space / Play goes to that app as a media key.
    rank = {3: 0, 6: 1, 2: 2}
    live = [x for x in sessions if x.get("st") in rank and x.get("title") and x["title"] != "null"
            and (x.get("active") is not False or x["st"] == 3)]
    if not live:
        return {"state": "IDLE"}
    live.sort(key=lambda x: (rank[x["st"]], x["package"] == "com.google.android.apps.mediashell"))
    x = live[0]
    pos = CLOCKS.position(ip, x["package"], x["pos"], x["upd"], x["speed"], uptime_ms, length * 1000 if length else None, x["st"] == 3)
    pos = None if pos is None else pos / 1000
    return {"state": {3: "PLAYING", 6: "BUFFERING", 2: "PAUSED"}[x["st"]], "elapsed": pos,
            "title": x["title"], "artist": x.get("artist"), "package": x["package"]}


def youtube_lookup(title: str, artist: str | None) -> dict:
    """Best-effort artwork + duration for a title: first YouTube search hit."""
    key = f"{title}|{artist}"
    hit = _THUMB.get(key)
    if hit is not None and (hit or time.monotonic() - _THUMB_MISS.get(key, 0) < 60):
        return hit
    import urllib.parse, urllib.request
    out = {}
    try:
        q = urllib.parse.quote(f"{title} {artist or ''}".strip())
        req = urllib.request.Request(f"https://www.youtube.com/results?search_query={q}",
                                     headers={"User-Agent": P.UA, "Accept-Language": "en"})
        html = urllib.request.urlopen(req, timeout=6).read().decode("utf-8", "ignore")
        m = re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})"', html)
        if m:
            out["video_id"] = m[1]
            out["image"] = f"https://img.youtube.com/vi/{m[1]}/hqdefault.jpg"
            seg = html[m.start(): m.start() + 6000]
            d = re.search(r'"lengthText":\{"accessibility":\{"accessibilityData":\{"label":"[^"]*"\}\},"simpleText":"([\d:]+)"', seg)
            if d:
                parts = [int(x) for x in d[1].split(":")]
                sec = 0
                for p_ in parts:
                    sec = sec * 60 + p_
                out["duration"] = sec
    except Exception:
        pass
    _THUMB[key] = out
    if not out:                                      # a network hiccup: ask again in a minute
        _THUMB_MISS[key] = time.monotonic()
    return out


class Bridge(QObject):
    call = pyqtSignal(object)


class State(QObject):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        global _LIVE_CONF
        self.conf = _LIVE_CONF = load_conf()
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.bridge = Bridge()
        self.bridge.call.connect(lambda f: f())
        self.screen = TvScreen(self)              # scrcpy window: TV screen + mouse pointer
        self.catt_ok = os.path.exists(CATT)
        self.tab = None
        self.browser_tab = None      # active tab reported by a browser extension (fling_bridge)
        self.browser_tabs = {}       # the last one of each browser, by its name (fling_browsercard)
        self.panel_visible = lambda: False
        self.status = {}
        self.volume = 50
        self._vol_at, self._vol_seen = -1e9, None        # when the TV told it; the level a slider was moved from
        # Drop any saved IPv6 entries — Cast/ADB here are IPv4-only
        ok = lambda d: isinstance(d, dict) and isinstance(d.get("ip"), str) and _is_ipv4(d["ip"])
        devs = self.conf.get("devices")
        self.devices = [d for d in devs if ok(d)] if isinstance(devs, list) else []
        manual = self.conf.get("manual")
        if manual is not None:       # one unreadable entry stopped every search from showing its TVs
            self.conf["manual"] = [d for d in manual if ok(d)] if isinstance(manual, list) else []
        for d in (*self.devices, *(self.conf.get("manual") or [])):
            if not isinstance(d.get("name"), str):
                d["name"] = d["ip"]
        saved = self.conf.get("device")
        self.device = saved if ok(saved) else (self.devices[0] if self.devices and not self.conf.get("pick_tv") else None)
        if self.device and not isinstance(self.device.get("name"), str):
            self.device["name"] = self.device["ip"]
        self.cast_in_flight = False
        self.finder = FF.Finder(self.bridge.call.emit, self._search_found, self._search_ended)
        self.search_note = ""        # the last search found nothing: none | offline | vpn
        self.seen_at = {}            # address → when a search last saw the TV
        self.last_error = None
        self.tv_pairing = "idle"     # idle | starting | pin | verifying | failed
        self.tv_pairing_msg = ""
        self.tv_on = None
        self.tv_app = None
        self.tv_voice = False
        self._refreshing = False
        self._scanned = bool(P.PROFILE)    # a separate profile looks for TVs only when asked
        self._vol_busy = False
        self._vol_of = -1            # the `turn` that walk or read belongs to
        self._vol_missed = None      # the TV whose level waits for the running walk
        self._vol_timer = QTimer(singleShot=True, interval=180)
        self._vol_timer.timeout.connect(self._send_volume)
        self.atv = ATV()
        self._atv_err = None         # the last error the remote session showed (cleared once it's back)
        self.tv_field = None         # the TV's open text field, as the paired remote reports it
        self.atv.field.connect(self._on_tv_field)
        self.atv.own_line.connect(self._own_line)
        self.atv.power.connect(lambda v: (self._atv_back(), self._set(tv_on=v)))
        self.atv.app.connect(lambda v: (self._atv_back(), R.note_seen(self, v), self._set(tv_app=v)))
        self.atv.error.connect(self._on_atv_error)
        self.atv.voice.connect(lambda v: self._set(tv_voice=v))
        self.tv_volume = None        # {"level", "max", "muted"} pushed by the TV over the remote session
        self.atv.volume.connect(self._on_tv_volume)
        self.atv.volume_walked.connect(self._on_tv_volume_walked)
        self.atv.off_sent.connect(lambda: self.sv.off_went())
        self._tv_vol_want = None
        self._tv_vol_timer = QTimer(singleShot=True, interval=150)
        self._tv_vol_timer.timeout.connect(lambda: self.ip and self._tv_vol_want is not None
                                           and self.atv.set_volume(self.ip, self._tv_vol_want))
        self.atv.pairing.connect(self._on_pairing)
        self.atv.link.connect(self.changed.emit)
        self.yt = {}
        self._yt_link_tv = None      # the TV whose code is being linked
        self.bt = {}
        self.tvm = {}            # now-playing from the TV over ADB
        self._tvm_busy = False
        self.bt_setup = False
        # Bluetooth remote service is started only on demand ("Connect as Bluetooth remote"):
        # advertising all the time costs battery when nothing is paired.
        self.yt_pairing = "idle"   # idle | entry | linking
        self.lounge = Lounge(self.atv.loop, self.conf)
        self.lounge.update.connect(self._on_yt)
        self.lounge.linked.connect(self._on_yt_linked)
        self.lounge.start()
        self.media = M.Media(self)       # queue / slideshow / resume / recent (fling_media.py)
        self.tailnet = TS.KeepAlive(self)
        KQ.start(self.conf)                  # whom FlingPort kept reachable before it began to ask
        _ADB_UP.append(self._on_adb_up)      # the box stays reachable while it sleeps (fling_keepawake)
        self.tv_health: dict = {}            # ip → Fling Agent's last report (fling_tvagent.health)
        self._agent_told: dict = {}          # ip → problem codes already told this run
        self._agent_timer = QTimer(interval=15 * 60 * 1000)     # Fling Agent: every 15 min while ADB is up
        self._agent_timer.timeout.connect(lambda: self.ip and self.adb_ok() and threading.Thread(
            target=self._agent_check, args=(self.ip,), daemon=True).start())
        self._agent_timer.start()
        self.sv = SV.Hub(self)               # Samsung / Miracast TVs: remote, apps, DLNA, mirroring
        self.tva = TA.TvAudio(self)          # the TV behind an Android TV box: its own volume 0–100
        self.online: dict[str, bool | None] = {}   # ip → answers right now (the green / red dots)
        self._online_at = 0.0
        self._online_busy = False  # a TV on the tailnet: ping, reconnect, footer latency
        self.caps: dict = {}           # ip -> ports that answered (6466 remote, 5555 ADB, 8009 Cast…)
        self.suggest = None            # another TV to switch to while this one is away (_think)
        self._links: dict = {}             # ip → (link as shown, failed checks in a row), see link_step
        self._cast_missed = 0              # Cast status reads without an answer, in a row

    def _on_yt(self, d):
        old = self.yt.get("video_id")
        self.yt.update({k: v for k, v in d.items() if v is not None or k == "video_id"})
        self.yt["at"] = time.monotonic()
        vid = self.yt.get("video_id")
        if vid and vid != old and vid not in _OEMBED:
            self.bg(lambda: youtube_meta(vid), lambda r, e: self.changed.emit())
        self.changed.emit()

    def _on_yt_linked(self, ok, msg):
        self.yt_pairing = "idle" if ok else "entry"
        self.last_error = None if ok else msg
        if ok:
            self.yt = {}                              # what the app linked before was playing
            self.conf["yt_lounge_tv"] = self._yt_link_tv
            save_conf(self.conf)
        self.changed.emit()

    @property
    def yt_here(self) -> bool:
        """The linked YouTube app is the chosen TV's. A link is with one TV: its video used to
        show, and pause, as the next TV's. Links from before this was kept: not known, assume so."""
        tv, d = self.conf.get("yt_lounge_tv"), self.device or {}
        if not isinstance(tv, dict) or not tv.get("ip"):
            return True
        same = same_device(tv, d)                     # its MAC or Cast id, whatever the address
        if same is not None:
            return same
        if tv["ip"] == d.get("ip"):
            return True
        # the same TV under a new address, unless the old one is still in the list
        return bool(d) and tv.get("name") == d.get("name") and tv["ip"] not in [x["ip"] for x in self.devices]

    def _yt_learn(self, vid):
        """A link whose TV isn't known, and the chosen TV itself says it plays the linked app's
        video: it is this TV's."""
        if vid and self.device and vid == self.yt.get("video_id") and self.lounge.is_linked \
                and "yt_lounge_tv" not in self.conf:
            self.conf["yt_lounge_tv"] = self._yt_tv()
            save_conf(self.conf)

    def _yt_tv(self) -> dict:
        d = self.device or {}
        return {"ip": self.ip, "name": d.get("name"), **{k: d[k] for k in ("mac", "uuid") if d.get(k)}}

    def yt_link(self, code):
        self._yt_link_tv = self._yt_tv()
        self.yt_pairing = "linking"
        self.changed.emit()
        self.lounge.pair(code)

    @property
    def yt_live(self):
        return bool(self.yt.get("video_id")) and self.yt.get("state") in ("PLAYING", "PAUSED", "BUFFERING") \
            and self.yt_here

    @property
    def tvm_live(self):
        return self.tvm.get("state") in ("PLAYING", "PAUSED", "BUFFERING")

    def tv_screenshot(self, show=True, then=lambda err: None):
        """Grab the TV screen over ADB → ~/Pictures/Fling/tv-*.png and open it (a scene's step
        only saves it: `show=False`). `then`: None when it is saved, else what went wrong."""
        ip = self.ip
        if not ip:
            self._set(last_error="ТВ не выбран. Нажмите «Найти ТВ».")
            then(self.last_error)
            return
        tv = self.device

        def work():
            if SV.no_adb(tv):                               # before adb is fetched for nothing
                return {"error": SV.ONLY_ANDROID}
            err = _adb_ready_error(ip, "Снимок экрана")     # user asked for a shot — one connect is ok
            if err:
                return {"error": err}
            try:
                r = P.run([_ADB, "-s", _adb_serial(ip), "exec-out", "screencap", "-p"],
                          capture_output=True, timeout=20)
            except subprocess.TimeoutExpired as e:
                raise AdbTimeout(e.cmd, e.timeout) from None
            if r.returncode != 0 or not r.stdout.startswith(b"\x89PNG"):
                return {"error": "Снимок экрана не получился: " + (r.stderr.decode(errors="ignore").strip() or "нет данных")}
            pics = P.pictures_dir()
            folder = os.path.join(pics, "Fling")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, time.strftime("tv-%Y%m%d-%H%M%S.png"))
            with open(path, "wb") as f:
                f.write(r.stdout)
            from PyQt6.QtGui import QImage
            im = QImage(path).scaled(48, 27)
            bright = max(im.pixelColor(x, y).lightness() for x in range(im.width()) for y in range(im.height()))
            return {"path": path, "black": bright < 8}
        def done(r, e):
            if e or not r:
                self._say_for(ip, f"Снимок экрана: {e}", toast=True)
                then(f"Снимок экрана: {e}")
                return
            if r.get("error"):
                self._say_for(ip, r["error"], toast=True)
                then(r["error"])
                return
            if show:
                P.open_path(r["path"])
            then(None)
            if r["black"]:
                self._say_for(ip, "Снимок чёрный: видео защищено от записи. Меню ТВ снимаются нормально.", toast=True)
            else:
                notify_send(NT.done(f"Снимок экрана ТВ: {r['path']}"))
                self._say_for(ip, None)
        self.bg(work, done)

    # adb install failure codes → what to do about them
    _APK_ERRORS = {
        "INSTALL_FAILED_UPDATE_INCOMPATIBLE": "на ТВ уже есть это приложение с другой подписью — удалите его на ТВ и попробуйте снова.",
        "INSTALL_FAILED_VERSION_DOWNGRADE": "на ТВ уже стоит более новая версия.",
        "INSTALL_FAILED_NO_MATCHING_ABIS": "этот APK собран для другого процессора — нужна версия для armeabi-v7a / arm64.",
        "INSTALL_FAILED_OLDER_SDK": "этот APK требует более новый Android, чем на ТВ.",
        "INSTALL_FAILED_INSUFFICIENT_STORAGE": "на ТВ не хватает места.",
        "INSTALL_PARSE_FAILED_NO_CERTIFICATES": "APK не подписан.",
        "INSTALL_FAILED_INVALID_APK": "файл повреждён или это не APK.",
        "INSTALL_PARSE_FAILED_NOT_APK": "файл повреждён или это не APK.",
        "INSTALL_FAILED_MISSING_SPLIT": "приложение состоит из нескольких APK — выберите их все сразу.",
        "INSTALL_FAILED_USER_RESTRICTED": "ТВ запретил установку — подтвердите её на экране ТВ.",
    }

    def send_files(self, paths: list[str]):
        """Files / folders dropped on FlingPort or `fling send`: install, play (a queue for several
        videos, songs or photos; playlists and folders too) or copy them to the TV."""
        if SV.is_sv(self.device):
            self.sv.send_files(paths)
            return
        self.media.send(paths)

    def adb_push(self, path: str, why: str = "", then=None, say: str = ""):
        """Copy a file to the TV's Download folder (ADB), in its own thread; then() after success.
        `why`: why it wasn't simply cast, told when it can't be copied either; `say`: the notice
        at the start, in place of "Copying to the TV"."""
        ip, name = self.ip, os.path.basename(path)
        if not ip:
            self._set(last_error="ТВ не выбран. Нажмите «Найти ТВ».")
            return
        try:
            if os.path.getsize(path) > SEND_MAX:
                self._set(last_error=f"Не могу отправить {name}: файл больше 4 ГБ")
                return
        except OSError as ex:
            self._set(last_error=f"Не могу отправить {name}: {ex}")
            return

        def cant(err=""):                              # the file, why it wasn't cast, what to do
            return f"{name}: {tr(why)}. {tr(err)}".rstrip() if why else err
        if why and self.device_kind(self.device) == "chromecast" and not self.adb_ok():
            self._set(last_error=cant())               # no debugging on a Chromecast: nothing to switch on
            return

        started = say or f"Копирую на ТВ: {name}…"
        fetch = not P.adb_available()                  # downloaded first, in run(): "Copying…" only once it is here

        def run():
            try:
                err = _adb_ready_error(ip, "Отправка файла")
                if err:
                    r = {"error": cant(err)}
                else:
                    if fetch:
                        notify_send(started)
                    res = adb_cmd(ip, ["push", path, "/sdcard/Download/" + name], timeout=3600)
                    out = (res.stdout or "") + (res.stderr or "")
                    if res.returncode != 0:
                        last = next((l.strip() for l in reversed(out.splitlines()) if l.strip()), "нет ответа")
                        r = {"error": "Файл не скопировался на ТВ: " + last}
                    else:
                        r = {"ok": True}
            except Exception as ex:
                r = {"error": f"Файл не скопировался на ТВ: {ex}"}
            self.bridge.call.emit(lambda: done(r))

        def done(r):
            print("adb push:", name, r, flush=True)
            if r.get("error"):
                self._say_for(ip, r["error"], toast=True)
            else:
                self._say_for(ip, None)
                notify_send(NT.done(f"Файл скопирован на ТВ: Download/{name}"))
                if then:
                    then()

        if not fetch:
            notify_send(started)
        threading.Thread(target=run, daemon=True, name="fling-push").start()

    def tv_install_apk(self, paths: list[str]):
        """Install an APK on the TV over ADB (`adb install -r`). Several files at once are
        the parts of one split app (`install-multiple`)."""
        paths = [p for p in paths if p]
        ip = self.ip
        if not paths:
            return
        if not ip:
            self._set(last_error="ТВ не выбран. Нажмите «Найти ТВ».")
            return
        if SV.no_adb(self.device):                          # before adb is fetched for nothing
            self._say_for(ip, SV.ONLY_ANDROID, toast=True)
            return
        name = os.path.basename(paths[0])

        def work():
            err = _adb_ready_error(ip, "Установка APK")
            if err:
                return {"error": err}
            cmd = ["install-multiple", "-r"] if len(paths) > 1 else ["install", "-r"]
            try:
                r = adb_cmd(ip, cmd + paths, timeout=600)
            except subprocess.TimeoutExpired:
                return {"error": "Установка APK: ТВ не ответил за 10 минут."}
            out = f"{r.stdout}\n{r.stderr}"
            if r.returncode == 0 and "Success" in out:
                return {"ok": True}
            m = re.search(r"(INSTALL_[A-Z_]+)", out)
            why = self._APK_ERRORS.get(m[1]) if m else None
            last = next((l.strip() for l in reversed(out.splitlines()) if l.strip()), "нет ответа")
            return {"error": "Установка APK не удалась: " + (why or (m[1] if m else last))}

        def run():
            try:
                r, e = work(), None
            except Exception as ex:
                r, e = None, ex
            self.bridge.call.emit(lambda: done(r, e))

        def done(r, e):
            print("apk:", name, e or r, flush=True)
            if e or not r:
                self._say_for(ip, f"Установка APK: {e}", toast=True)
            elif r.get("error"):
                self._say_for(ip, r["error"], toast=True)
            else:
                self._say_for(ip, None)
                notify_send(NT.done(f"Установлено на ТВ: {name}"))

        notify_send(f"Устанавливаю на ТВ: {name}…")
        # its own thread: a big APK can take minutes and must not hold up the pool
        threading.Thread(target=run, daemon=True, name="fling-apk").start()

    def _on_adb_up(self, ip: str):
        """A TV's ADB just came up (a worker thread): learn its MAC and the TV-behind's, and
        switch off what turns its network off in standby, if the person said so for this TV (fling_keepask)
        and that is not switched off."""
        try:
            fire = adb_firetv(ip)
            if fire:
                self.bridge.call.emit(lambda: self._mark_firetv(ip, fire))
        except Exception as e:
            print("firetv:", e, flush=True)
        if KV.ADB is not None:               # the key this TV accepted may be new (adb made one): keep a copy
            KV.ADB.capture()
        try:
            KA.learn(self.conf, ip)
            tv = self.tva.tv() if self.ip == ip else None
            if tv and tv.get("ip"):
                KA.learn(self.conf, tv["ip"])
            if KQ.came_up(self, ip):
                done = KA.keep(lambda a, t: adb_cmd(ip, a, timeout=t), ip)
                print(f"keepawake: {ip} {done or 'nothing to change'}", flush=True)
            # the CEC profile is settings of the person's TV box as well: put back only where the person said yes to
            # being kept reachable (it is what turns the TV on with the box), or chose HDMI-CEC for this box's volume
            chosen = self.ip == ip and self.tva.cec_chosen()
            if self.conf.get("tv_cec_profile", True) and (chosen or KQ.allowed(self.conf, ip)):
                done = CEC.apply(lambda a: adb_cmd(ip, a, timeout=10), chosen)
                print(f"cec: {ip} {done or 'as it should be'}", flush=True)
            self.bridge.call.emit(lambda: save_conf(self.conf))
            self._agent_check(ip, install=True)
        except Exception as e:
            print("keepawake:", e, flush=True)
        try:                                 # the keyboard earlier versions put on the TV
            if KB.forget_tv_keyboard(lambda a, t: adb_cmd(ip, a, timeout=int(t))):
                print(f"typing: {ip} FlingPort's old keyboard taken off the TV", flush=True)
        except Exception as e:
            print("typing:", e, flush=True)

    def _mark_firetv(self, ip: str, model: str):
        """A box ADB reports as Amazon: shown as Fire TV, apps open under Amazon's packages."""
        ds = [d for d in self.devices if d.get("ip") == ip and not d.get("firetv")]
        for d in ds:
            d["firetv"] = model
            if not d.get("model"):
                d["model"] = f"Fire TV · {model}"
        if ds:
            save_conf(self.conf)
            self.changed.emit()

    def _agent_check(self, ip: str, install: bool = False):
        """Fling Agent (worker thread): update / start the one that is on the TV, where the person wanted it, read
        the TV's state, tell the person about new problems (once per problem and TV per run)."""
        import fling_tvicons as TI
        try:
            adb = lambda i, a, t: adb_cmd(i, a, timeout=t)
            WA, code = AUI.WA, None
            mine = WA.looks_after(self, ip)
            sdk = None
            if install and mine:
                code = WA.on_tv(adb, ip)
                if code == 0 and WA.said(self, ip) == "yes":     # taken off on the TV itself: it stays off
                    WA.keep(self, ip, "no")
                    save_conf(self.conf)
            if code:
                if AG.wants_install(adb, ip):     # Play Protect may ask on the TV's screen
                    P.notify(tr("Установка Fling Agent на ТВ. Если появится окно Play Protect — подтвердите пультом."))
                st = AG.ensure(adb, ip)
                AG.forget_link(_adb_serial(ip))
                print(f"agent: {ip} install {st}", flush=True)
            res = AG.health(adb, ip, (lambda a: TI.run_agent(adb, ip, a))
                            if TI.allowed(self.conf) and TI.available() and WA.said(self, ip) != "no" else None)
            if not res:
                return
            sdk = res["kv"].get("sdk")
            if code and sdk and sdk.isdigit() and int(sdk) >= 33 and res.get("source") == "app":
                adb(ip, ["shell", f"pm grant {AG.PKG} android.permission.POST_NOTIFICATIONS"], 12)
            self.tv_health[ip] = res
            told = self._agent_told.setdefault(ip, set())
            for code, detail in res["problems"]:
                if code in AG.FIXABLE and KQ.allowed(self.conf, ip):
                    KA.keep(lambda a, t: adb_cmd(ip, a, timeout=t), ip)     # fix it now over ADB too
                    continue
                if code not in told:
                    told.add(code)
                    notify_send(AG.describe(code, detail))
            print(f"agent: {ip} {res.get('source')} problems={[c for c, _ in res['problems']]} "
                  f"fixed={res['fixed']}", flush=True)
            self.bridge.call.emit(self.changed.emit)
        except Exception as e:
            print("agent:", e, flush=True)

    def adb_ok(self) -> bool:
        """True when this TV recently answered as an authorized ADB device."""
        ip = self.ip
        if not ip or SV.is_sv(self.device) or not P.adb_available():
            return False
        hit = _ADB_HOST.get(ip)
        return bool(hit) and adb_usable(hit[0], ip in _ADB_HELD, _ADB_FAILS.get(ip, 0))

    def adb_action(self, action: str, then=lambda err: None):
        """Everyday ADB actions once the TV is authorised. `then`: None when the TV did it, else why not."""
        ip = self.ip
        if not ip:
            self._set(last_error="ТВ не выбран. Нажмите «Найти ТВ».")
            then(self.last_error)
            return
        serial = _adb_serial(ip)

        def work():
            if action == "disconnect":
                _ADB_OFF.add(ip)                        # or the next now-playing read connects it again
                _adb_do("disconnect", serial, timeout=8)
                _adb_remember(ip, "offline")
                _ADB_HELD.discard(ip)                   # switched off by hand: not a missed check
                return {"ok": True, "msg": "ADB отключён", "state": "off"}
            if not _adb_quick(ip) and (err := _adb_ready_error(ip, "ADB")):    # the link died meanwhile
                return {"ok": False, "err": err}
            if action == "reboot":
                r = adb_cmd(ip, ["reboot"], timeout=15)
                _adb_remember(ip, "closed")
                return {"ok": r.returncode == 0, "msg": "ТВ перезагружается…" if r.returncode == 0 else (r.stderr or r.stdout or "reboot failed"),
                        "state": "off"}
            if action == "wake":
                r = adb_cmd(ip, ["shell", "input", "keyevent", "KEYCODE_WAKEUP"])
                return {"ok": r.returncode == 0, "msg": "ТВ разбужен" if r.returncode == 0 else (r.stderr or "не вышло")}
            if action == "sleep":
                # never POWER after a failed SLEEP: it toggles, and SLEEP may have landed before the link fell
                r = adb_cmd(ip, ["shell", "input", "keyevent", "KEYCODE_SLEEP"])
                return {"ok": r.returncode == 0, "msg": "Экран выключен" if r.returncode == 0 else (r.stderr or "не вышло")}
            if action in _ADB_SCREENS:
                # `am start` exits 0 even when no screen answers the intent: read what it says
                intent, said = _ADB_SCREENS[action]
                r = adb_cmd(ip, ["shell", "am", "start", "-a", intent])
                out = (r.stdout or "") + (r.stderr or "")
                ok = r.returncode == 0 and "Error" not in out
                return {"ok": ok, "msg": said if ok else (out.strip()[:200] or "не вышло")}
            if action == "force_stop":
                # Stop whatever currently has window focus (YouTube, Netflix, …)
                dump = adb_cmd(ip, ["shell", "dumpsys", "window", "windows"], timeout=12)
                pkg = None
                for line in (dump.stdout or "").splitlines():
                    if "mCurrentFocus" in line or "mFocusedApp" in line:
                        m = re.search(r"([a-zA-Z0-9_.]+)/[a-zA-Z0-9_.]+", line)
                        if m and m[1] not in ("null", "com.google.android.apps.tv.launcherx",
                                              "com.google.android.apps.tv.launcher"):
                            pkg = m[1]; break
                if not pkg:
                    return {"ok": False, "msg": "Не вижу активного приложения"}
                r = adb_cmd(ip, ["shell", "am", "force-stop", pkg])
                return {"ok": r.returncode == 0,
                        "msg": f"Закрыл {app_name(pkg) or pkg}" if r.returncode == 0 else (r.stderr or "не вышло")}
            if action == "home":
                r = adb_cmd(ip, ["shell", "input", "keyevent", "KEYCODE_HOME"])
                return {"ok": r.returncode == 0, "msg": "Домой" if r.returncode == 0 else (r.stderr or "не вышло")}
            return {"ok": False, "msg": f"Неизвестное действие: {action}"}

        def done(r, e):
            if e or not r:
                self._say_for(ip, f"Команда ADB не сработала: {e or 'ТВ не ответил'}")
                then("no answer")
                return
            if not r.get("ok"):
                self._say_for(ip, r.get("err") or f"ADB: {r.get('msg')}")
                then(r.get("err") or str(r.get("msg")))
                return
            self._say_for(ip, None)
            then(None)
            if r.get("msg"):
                notify_send(r["msg"])
            if r.get("state") == "off" and ip == self.ip:    # not the TV chosen since: its ADB is as it was
                self.tvm = {}
                self.changed.emit()
                self._set_adb_ui("off")

        self.bg(work, done)

    def _set_adb_ui(self, st: str, err: str = ""):
        """Push the ADB state (off | run | ok | err) to the panel's Android badge and the
        Connect TV window, if open."""
        panel = getattr(self, "_panel_ref", None)
        if panel and getattr(panel, "adb_badge", None):
            panel.adb_badge.set_state(st, err)
        setup = getattr(self, "_setup_ref", None)
        if setup is not None:
            setup.adb_ui(st, err)

    def poll_tvm(self):
        ip = self.ip
        if not ip or self._tvm_busy or SV.is_sv(self.device):     # a Samsung TV has no ADB
            return
        if not P.adb_available() or not _is_ipv4(ip):
            return
        # Quiet while the TV is refusing / ADB is off — polling would re-prompt
        if _adb_cached(ip) in ("unauthorized", "closed", "missing", "offline"):
            return
        # A TV FlingPort has never had debugging with (the first one found may be a neighbour's):
        # an `adb connect` nobody asked for would put "Allow debugging?" on its screen
        if ip not in _ADB_HELD and ip not in (self.conf.get("adb_ports") or {}) and not self.atv.paired(ip):
            return
        self._tvm_busy = True
        def work():
            self._agent_push(ip)
            d = adb_now_playing(ip)
            if d and d.get("title"):
                d.update(youtube_lookup(d["title"], d.get("artist")))
            return d
        def done(d, e):
            self._tvm_busy = False
            if d is not None and ip == self.ip:      # not the old TV's video on the one chosen since
                d["at"] = time.monotonic()
                self.tvm = d
                self._yt_learn(d.get("video_id"))
                self.changed.emit()
        self.bg(work, done)

    def _agent_push(self, ip: str):
        """Fling Agent 6+ tells when the app in front or what plays changes: read now-playing then
        (worker thread)."""
        lk = AG.link_for(_ADB, _adb_serial(ip))
        if lk is None or not lk.has("sub") or lk.subs:
            return
        def heard(ev):
            if ev.get("ev") == "dim":
                self.bridge.call.emit(lambda: AUI.WA.heard(self, ip, ev.get("dim")))
            elif ev.get("ev") in ("fg", "media"):
                self.bridge.call.emit(lambda: ip == self.ip and self.poll_tvm())
        lk.on_event = heard
        try:
            lk.subscribe(("fg", "media", "dim") if lk.has("ev.dim") else ("fg", "media"))
        except AG.AgentError:
            pass

    @property
    def agent_push(self) -> bool:
        lk = AG._links.get(_adb_serial(self.ip)) if self.ip else None
        return bool(lk and lk.alive and "media" in lk.subs)

    @property
    def status(self):
        if not self.yt_live and self.tvm_live:
            m = self.tvm
            el = m.get("elapsed")
            if m["state"] == "PLAYING" and el is not None:
                el += time.monotonic() - m["at"]
            du = m.get("duration")
            if du and el:
                el = min(el, du)
            return {"state": m["state"], "elapsed": el, "duration": du,
                    "volume": self._cast_status.get("volume"), "title": m["title"],
                    "subtitle": " · ".join(x for x in (m.get("artist"), app_name(m.get("package"))) if x),
                    "image": m.get("image"), "content_id": m.get("video_id"), "app": app_name(m.get("package")),
                    "tvm": True}
        if not self.yt_live:
            return self._cast_status
        y = self.yt
        el, du = y.get("elapsed"), y.get("duration") or None
        if y.get("state") == "PLAYING" and el is not None:
            el = el + (time.monotonic() - y.get("at", time.monotonic()))
            if du:
                el = min(el, du)
        vid = y["video_id"]
        m = _OEMBED.get(vid) or {}
        return {"state": y["state"], "elapsed": el, "duration": du,
                "volume": self._cast_status.get("volume"),
                "title": m.get("title") or "YouTube",
                "subtitle": (f"{m['author']} · YouTube" if m.get("author") else "YouTube"),
                "image": f"https://img.youtube.com/vi/{vid}/hqdefault.jpg",
                "content_id": vid, "app": "YouTube", "lounge": True}

    @status.setter
    def status(self, v):
        self._cast_status = v

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self.changed.emit()

    def _say_for(self, ip, msg, toast=False):
        """The error line of a job done for the TV `ip`. Another TV chosen meanwhile: not on its
        panel; `toast`: said as a notification then (a file, an APK, a screenshot)."""
        if ip == self.ip:
            self._set(last_error=msg)
        elif msg and toast:
            notify_send(NT.failed(msg))

    def _on_pairing(self, st, msg):
        self.tv_pairing, self.tv_pairing_msg = st, msg
        # paired after all: a "Not needed" said earlier for this TV no longer applies
        ips = self.conf.get("pair_not_needed") or []
        if st == "idle" and self.ip in ips and self.tv_paired:
            self.conf["pair_not_needed"] = [i for i in ips if i != self.ip]
            save_conf(self.conf)
        self.changed.emit()

    def bg(self, fn, done=None, own=False):
        """`fn` off the UI thread, then done(result, error) on it. `own`: a thread of its own — a
        job someone waits for doesn't queue behind a slow ADB."""
        def run():
            try:
                r, e = fn(), None
            except Exception as ex:
                r, e = None, ex
            if done:
                self.bridge.call.emit(lambda: done(r, e))
        threading.Thread(target=run, daemon=True).start() if own else self.pool.submit(run)

    @property
    def ip(self):
        return self.device["ip"] if self.device else None

    @property
    def tv_paired(self):
        return self.atv.paired(self.ip)

    @property
    def has_media(self):
        return self.status.get("state") in ("PLAYING", "PAUSED", "BUFFERING")

    @property
    def is_playing(self):
        return self.status.get("state") in ("PLAYING", "BUFFERING")

    @property
    def panel(self):
        if not self.catt_ok:
            return "setup"
        if self.has_media:
            return "casting"
        kind, _ = classify(self.tab["url"] if self.tab else None)
        return "idle_castable" if kind != "none" else "idle_blocked"


    @property
    def progress(self):
        e, d = self.status.get("elapsed"), self.status.get("duration")
        return min(1.0, e / d) if e and d else 0.0

    @property
    def elapsed_label(self):
        return clock(self.status.get("elapsed"))

    @property
    def remaining_label(self):
        e, d = self.status.get("elapsed"), self.status.get("duration")
        return "−" + clock(d - e) if e is not None and d and d > e else ""

    def refresh(self, with_tab=True):
        if self._refreshing:
            return
        self._refreshing = True
        ip = None if SV.is_sv(self.device) else self.ip    # no Cast status from a Samsung / Miracast TV
        # not while the TV itself says its level over the remote: that one is shown, and each read
        # is an adb.exe start, thirty a minute with the panel open
        by_adb = bool(ip) and self.adb_ok() and tv_volume_known(self) is None
        def work():
            tab = current_tab(self.browser_tab) if with_tab else None
            st, missed = None, False
            if ip:
                try:
                    st = CAST.info(ip) if CAST.available else catt_info(ip)
                except Exception:
                    st, missed = {}, True
                cid = st.get("content_id") or ""
                if st.get("title") and not st.get("image") and not re.fullmatch(r"[\w-]{11}", cid):
                    # YouTube-app Cast sessions: title but no artwork/id — find it by title
                    found = youtube_lookup(st["title"], st.get("subtitle"))
                    st["image"] = found.get("image")
                    if not st.get("duration"):
                        st["duration"] = found.get("duration")
                if not st.get("title") and re.fullmatch(r"[\w-]{11}", cid):
                    m = youtube_meta(cid)
                    st["title"] = m.get("title")
                    if m.get("author"):
                        st["subtitle"] = f"{m['author']} · YouTube"
                if by_adb:                              # the slider sets the TV's own level then: show that one
                    try:
                        lv = adb_volume(ip)
                    except Exception:
                        lv = None
                    if lv:
                        st["volume"] = round(100 * lv[0] / lv[1])
            return tab, st, missed
        def done(r, e):
            self._refreshing = False
            if r:
                tab, st, missed = r
                if with_tab:
                    self.tab = tab
                if st is not None and ip == self.ip:
                    self._cast_missed = self._cast_missed + 1 if missed else 0
                    st = cast_status_step(self._cast_status, st, self._cast_missed)
                    self.status = st
                    self._yt_learn(st.get("content_id"))
                    self.media.observe(st)
                    if st.get("volume") is not None and not self._vol_timer.isActive() \
                            and not (self._vol_busy and self._vol_of == self.turn):
                        self.volume, self._vol_at = st["volume"], time.monotonic()
            self.changed.emit()
            if not self._scanned:
                self.scan()
        self.bg(work, done)

    @property
    def scanning(self) -> bool:
        return self.finder.running

    @property
    def net_scanning(self) -> bool:
        """The home network is still being searched (Miracast displays, which take longer, aside)."""
        return self.finder.busy("cast", "net")

    def scan(self):
        """Looks for TVs (fling_finder): Cast, the TVs with a network remote of their own and
        Miracast displays at once; each TV joins the list as it is found."""
        self._scanned = True
        if P.UPDATING:
            return
        known = frozenset(d["ip"] for d in self.devices
                          if not SV.is_sv(d) and not d.get("manual") and not TS.is_tailscale(d))

        def cast(emit, stop):
            if CAST.available:
                t0 = time.monotonic()
                try:
                    found = cast_scan(known, emit=emit, stop=stop)
                except Exception as ex:                # no multicast socket, a zeroconf error: ask catt
                    print("scan: in-process search failed, asking catt:", repr(ex), flush=True)
                else:
                    print(f"scan: {len(found)} Cast device(s) in {time.monotonic() - t0:.1f} s", flush=True)
                    return found
            return catt_scan()
        sources = {"cast": cast, "net": lambda emit, stop: SV.search(emit, stop, self.sv.dlna_loc)}
        if P.IS_WIN:
            sources["miracast"] = lambda emit, stop: SV.miracast_sinks(stop)
        if self.finder.start(sources):
            self._found_now, self._no_tv = {}, ""
            self._known_ips = frozenset(d["ip"] for d in self.devices)
            self.search_note = ""
            self.changed.emit()

    _known_ips = frozenset()     # on the list when the search began

    def stop_scan(self):
        if self.finder.cancel():
            self._choose()
            self.conf["devices"] = [d for d in self.devices if not SV.is_miracast(d)]     # what it found so far
            save_conf(self.conf)
            self.changed.emit()

    def _search_found(self, name, tvs):
        if P.UPDATING:                                 # cut off for the setup: change nothing
            return
        for d in tvs:
            self.seen_at[d["ip"]] = time.monotonic()
            self._found_now.setdefault(name, {})[d["ip"]] = d
            if not self.online.get(d["ip"]):           # it has just answered
                self.mark_online(d["ip"])
        self.devices = FF.merge(self.devices, tvs, SV.is_sv, same_device)
        here = {ip for got in self._found_now.values() for ip in got}
        self.devices = FF.one_each(self.devices, here, lambda a, b: a.get("kind") != "dlna" and same_device(a, b), self.ip)
        self._learn_ids()
        self._own_remote()
        self.changed.emit()

    def _learn_ids(self):
        """The chosen TV is an entry of its own, saved long ago perhaps: what the search has just learnt
        to know it by (a Cast id, a network card) goes there too, or a new address would lose it."""
        d = self.device
        now = next((x for x in self.devices if d and x["ip"] == d["ip"] and x.get("kind") == d.get("kind")), None)
        if now is None or now is d or same_device(d, now) is False or now.get("name") != d.get("name"):
            return
        for k in ("mac", "uuid", "udn", "hw"):
            if now.get(k) and not d.get(k):
                d[k] = now[k]

    def _own_remote(self):
        """The chosen TV was listed as a Chromecast first and turned out to have a network remote of
        its own (an LG with Chromecast built in): it is chosen again as what it is. Not for Kodi,
        a DLNA player or a Philips: those answer on an Android TV too, whose remote says more."""
        d = self.device
        if not d or SV.is_sv(d) or self.tv_paired:
            return
        now = next((x for x in self.devices if x["ip"] == d["ip"]), None)
        if now and now.get("kind") in ("webos", "samsung", "roku", "viera"):
            self.device = None                         # select_device: a new TV, its remote starts over
            self.select_device(now)

    def _search_ended(self, name, got, err):
        if P.UPDATING:
            return
        if err is not None:                            # says nothing about which TVs are there: keep the list
            print(f"scan: {name} failed, keeping the known TVs:", err, flush=True)
        else:
            {"cast": self._cast_ended, "net": self._net_ended, "miracast": self._miracast_ended}[name](got)
        manual = self.conf.get("manual", [])           # TVs added by IP
        have = {d["ip"] for d in self.devices}
        self.devices += [d for d in manual if d["ip"] not in have]
        if not self.net_scanning and not any(self._found_now.get(n) for n in ("cast", "net")):
            if self._no_tv:                            # a neighbour's Miracast display doesn't hide the reason
                self.search_note = self._no_tv
            elif not self.scanning and not self._found_now.get("miracast"):
                self.search_note = "none"
        self._choose()
        self.conf["devices"] = [d for d in self.devices if not SV.is_miracast(d)]
        save_conf(self.conf)
        self.changed.emit()
        if name == "cast" and self.device:
            if SV.is_sv(self.device):
                self.sv.link_up()
            else:
                self.atv.connect(self.ip)
            self.refresh()

    def _drop(self, gone, found):
        """A TV a finished search didn't see stays, shown offline (asleep, off, a slow answer);
        ✕ takes it off the list. Only these leave: one `found` at another address, and what comes
        and goes by itself, a Miracast display or a media player (DLNA)."""
        keep = {self.ip, *(d["ip"] for d in self.conf.get("manual", []))}
        self.devices = [d for d in self.devices if d["ip"] in keep or d.get("manual") or not gone(d)
                        or not (d.get("kind") in ("miracast", "dlna") or moved_device(d, found, self._known_ips))]

    def _cast_ended(self, found):
        self._search_found("cast", found)
        ips = {d["ip"] for d in found}
        if not ips:                                    # nobody answered: no reason to forget anyone
            return
        d = self.device
        here = next((x for x in found if d and x["ip"] == d["ip"]), None)
        other = here is not None and same_device(d, here) is False     # the router gave its address to another TV
        if d and not SV.is_sv(d) and (here is None or other) and d["ip"] not in {m["ip"] for m in self.conf.get("manual", [])}:
            same = moved_device(d, found, self._known_ips)
            if same:                                   # the same TV under a new address (DHCP)
                self._moved_to(same)
                self.conf["device"] = self.device
                self.atv.switch(self.ip)
                if not other:
                    self.devices = [x for x in self.devices if x["ip"] != d["ip"]]
            elif other:                                # it isn't here: the one that is, under its own name
                self.device = None
                self.select_device(here)
        elif here is not None and not SV.is_sv(d) and here.get("name") != d.get("name") and same_device(d, here):
            self.device = self.conf["device"] = {**d, "name": here["name"]}      # renamed on the TV
        self._drop(lambda x: not SV.is_sv(x) and x["ip"] not in ips, found)

    def _net_ended(self, got):
        found, self._no_tv = got
        self._search_found("net", found)
        if self._no_tv:                                # the network was out of reach
            return
        ips = {d["ip"] for d in found}
        d = self.device
        if SV.is_sv(d) and not SV.is_miracast(d) and not d.get("manual") and d["ip"] not in ips:
            moved = moved_device(d, found, self._known_ips)   # a Samsung / LG / Roku with a new address
            if moved:
                self.device = None                     # select_device: a new TV, its remote starts over
                self.select_device(moved)
                self.devices = [x for x in self.devices if x["ip"] != d["ip"]]
                rx = getattr(self, "rx", None)
                if rx is not None:
                    rx.moved(d["ip"], moved["ip"])
        # the chosen TV was replaced by another make, or the router gave its address to one: the old
        # remote went on talking Samsung to a Roku, and a click on the TV in the list changed nothing
        makes = ("samsung", "webos", "roku", "viera")
        now = next((x for x in found if d and x["ip"] == d["ip"]), None)
        if now and d.get("kind") in makes and now.get("kind") in makes and now["kind"] != d["kind"]:
            self.device = None
            self.select_device(now)
        self._drop(lambda x: SV.is_sv(x) and not SV.is_miracast(x) and x["ip"] not in ips, found)
        self.devices = FF.merge(self.devices, list(self._found_now.get("cast", {}).values()), SV.is_sv, same_device)

    def _miracast_ended(self, sinks):
        self.sv.mira_seen = {m["name"]: time.monotonic() for m in sinks}
        named = {d["name"] for d in self.devices if SV.is_sv(d) and not SV.is_miracast(d)}
        found = [{"name": m["name"], "ip": "wfd:" + m["name"], "kind": "miracast", "model": "Miracast · Wi‑Fi Direct"}
                 for m in sinks if m["name"] not in named]
        self._search_found("miracast", found)
        self._drop(lambda x: SV.is_miracast(x) and x["ip"] not in {m["ip"] for m in found}, found)

    def _choose(self):
        """No TV chosen yet: the first by name, once the home network has been searched; a Miracast
        display (it only mirrors) when there is nothing else. Not after the person took the chosen
        TV off the list ("pick_tv"): the next key would go to a TV in another room."""
        if self.device or not self.devices or self.net_scanning or self.conf.get("pick_tv"):
            return
        if self._no_tv and all(SV.is_miracast(d) for d in self.devices):     # home is out of reach: not a neighbour's
            return
        self.select_device(min(self.devices, key=lambda d: (SV.is_miracast(d), d["name"].lower())))
        self._auto_turn = self.turn

    turn = 0                     # counts the changes of the chosen TV: a late answer knows whether it is still its turn
    _auto_turn = -1              # the one FlingPort made by itself (_choose)

    def _moved_to(self, d):
        """The chosen TV answers at another address now (the router gave it a new one)."""
        same = same_device(self.device, d)
        old, self.device = self.device["ip"], d
        print(f"scan: {d.get('name')} moved {old} -> {d['ip']}", flush=True)
        ports = self.conf.get("adb_ports")
        if same and isinstance(ports, dict) and old in ports:      # by its own id, not by a name alone
            ports[d["ip"]] = ports.pop(old)            # its ADB goes on; the old address may be another TV's
        macs = self.conf.get("macs")                   # so does its card: "turn on" at the old address woke this TV
        if same and isinstance(macs, dict) and old in macs:
            macs[d["ip"]] = macs.pop(old)
        rx = getattr(self, "rx", None)
        if rx is not None:                             # its sleep timer and scene go on
            rx.moved(old, self.ip)

    _PROBE_PORTS = {"samsung": (8001, 8002, 9197), **SV.NT.PORTS, None: (8009, 8008, 6466, 5555)}

    def tv_status(self, d) -> bool | None:
        """True: answers now · False: doesn't · None: not checked yet / can't tell.
        A Samsung FlingPort has just turned off answers from its standby for a minute or two
        more (SV.Hub.off_lately): that is off."""
        if d and self.sv.off_lately(d["ip"]):
            return False
        return self.online.get(d["ip"]) if d else None

    # what kind of TV: the list is grouped by it (Android TV first: it can do the most)
    KINDS = (("androidtv", "Android TV и Google TV"), ("chromecast", "Chromecast"),
             ("samsung", "Samsung"), *SV.NT.KINDS.items(), ("miracast", "Повтор экрана (Miracast)"))
    _ATV_WORDS = ("google tv", "android tv", "mitv", "mi tv", "bravia", "shield", "tcl", "hisense",
                  "philips", "sharp", "realme", "oneplus", "xiaomi", "sber", "yandex", "haier", "tv box")

    def remote_link(self) -> str | None:
        """The chosen TV's remote, as the footer shows it for every kind of TV: off, run (connecting),
        need (the TV waits: "Allow?" or a code), ok, err (refused). None: this TV has no remote
        (Miracast, a DLNA player, a Chromecast without Google TV)."""
        d = self.device
        if not d or d.get("kind") in ("miracast", "dlna"):
            return None
        if SV.is_sv(d):
            return {"ready": "ok", "connecting": "run", "waiting": "need",
                    "denied": "err"}.get(self.sv.remote.state, "off")
        if self.device_kind(d) == "chromecast" and not self.tv_paired:
            return None
        if self.tv_pairing in ("starting", "verifying") or self.atv.connecting(self.ip):
            return "run"
        if self.tv_pairing == "pin":
            return "need"
        if not self.tv_paired:
            return "err" if self.atv.forgotten(self.ip) else "off"
        return "ok" if self.atv.connected and self.atv.host == self.ip else "off"

    def device_kind(self, d) -> str:
        k = d.get("kind")
        if k in ("samsung", "miracast") or k in SV.NT.KINDS:
            return k
        ports = self.caps.get(d["ip"], ())
        if (6466 in ports or 6467 in ports or 5555 in ports or self.atv.paired(d["ip"])
                or d["ip"] in self._atv_seen()):
            return "androidtv"
        model = f"{d.get('model') or ''} {d.get('name') or ''}".lower()
        if any(w in model for w in self._ATV_WORDS):
            return "androidtv"
        if "chromecast" in model or "google home" in model or "nest" in model or ports:
            return "chromecast"
        return "androidtv"                           # not probed yet: Cast devices are mostly TVs

    def grouped_devices(self) -> list[tuple[str, list[dict]]]:
        """[(group title, devices)] in the order the chooser and the menus show: by kind, then
        the current TV, then those online, then by name."""
        cur = self.device["ip"] if self.device else None
        out = []
        for kind, title in self.KINDS:
            ds = [d for d in self.devices if self.device_kind(d) == kind]
            ds.sort(key=lambda d: (d["ip"] != cur, self.online.get(d["ip"]) is not True,
                                   (d.get("name") or d["ip"]).lower()))
            if ds:
                out.append((title, ds))
        return out

    @staticmethod
    def _probe_once(d, mira_seen, _again=False):
        """(online, open ports): True / False / None, and which of the TV's ports answered. One
        lost packet is not "off": link_step waits for a second failed check."""
        if SV.is_miracast(d):                       # Wi-Fi Direct: only a search can see it
            seen = mira_seen.get(d["name"])
            return (True if seen and time.monotonic() - seen < 300 else None), ()
        import select, socket as _s
        ports = State._PROBE_PORTS.get(d.get("kind"), State._PROBE_PORTS[None])
        if d.get("kind") in ("kodi", "dlna") and isinstance(d.get("port"), int):
            ports = probes.prefer_port(d["port"], ports)                # a renderer's own port, as its description said
        socks, port_of, open_, live, direct = [], {}, set(), [], set()
        # a VPN in TUN mode accepts any connection itself: only the TV's own answer counts there
        tun = SV.NT.tunnelled(d["ip"])
        card = SV.NT.detour(d["ip"]) if tun else None   # … unless it goes past the VPN, by the network card
        try:                                         # all ports at once: about 1 s for a TV that's gone
            for port, by_card in [(p, b) for p in ports for b in ((True, False) if card else (False,))]:
                c = _s.socket(_s.AF_INET, _s.SOCK_STREAM)
                c.setblocking(False)
                try:
                    if by_card:
                        SV.NT.bind_card(c, card)
                        direct.add(c)
                    c.connect((d["ip"], port))
                except (BlockingIOError, InterruptedError):
                    pass
                except OSError:
                    c.close(); continue
                socks.append(c); port_of[c] = port
            end = time.monotonic() + 1.0
            while socks and time.monotonic() < end:
                _, w, x = select.select([], socks, socks, max(0.0, end - time.monotonic()))
                for c in w:
                    if c.getsockopt(_s.SOL_SOCKET, _s.SO_ERROR) == 0:
                        (live.append(c) if tun and c not in direct else open_.add(port_of[c]))
                for c in set(w) | set(x):            # answered / refused: done with it
                    if c in socks:
                        socks.remove(c)
                        if c not in live:
                            c.close()
                if not w and not x:
                    break
            if live and not open_:
                open_ |= State._talk_back(live, port_of)
            if tun and not open_ and not _again and SV.NT.arp_nudge(d["ip"]):
                return State._probe_once(d, mira_seen, _again=True)   # it answered: now by the card
            return bool(open_), tuple(sorted(open_))
        except (OSError, ValueError):
            return False, ()
        finally:
            for c in socks + live:
                c.close()

    TALK_S = 2.0                                     # how long a tunnelled TV has to say something

    @staticmethod
    def _talk_back(conns, port_of, wait=None):
        """The ports whose TV said something back to a small request: an HTTP port answers a
        GET, a TLS one answers it with an alert, adbd (5555) answers an ADB hello. Behind a VPN's
        TUN a connection alone proves nothing (fling_nettv.tunnelled); an off TV says nothing,
        and the tunnel only closes. What is sent: fling_nettv.hello."""
        import select
        heard, waiting = set(), []
        for c in conns:
            try:
                c.send(SV.NT.hello(port_of[c]))
                waiting.append(c)
            except OSError:
                pass
        end = time.monotonic() + (State.TALK_S if wait is None else wait)
        while waiting and time.monotonic() < end:
            r, _, _ = select.select(waiting, [], [], max(0.0, end - time.monotonic()))
            if not r:
                break
            for c in r:
                waiting.remove(c)
                try:
                    if c.recv(1):
                        heard.add(port_of[c])
                except OSError:
                    pass
        return heard

    def _think(self):
        """Small decisions so nobody has to make them: the TV in use stopped answering (two
        checks in a row, as its dot shows) while another known TV answers — offer that one in the
        panel, one click. Android TV first (it can do the most), Miracast never (it can't be probed)."""
        d = self.device
        alt = None
        if d and not SV.is_miracast(d):
            if self.online.get(d["ip"]) is False:
                alts = [x for x in self.devices if x["ip"] != d["ip"] and not SV.is_miracast(x)
                        and self.online.get(x["ip"]) is True]
                if alts:
                    alt = min(alts, key=lambda x: (self.device_kind(x) != "androidtv", (x.get("name") or "").lower()))
        if (alt or {}).get("ip") != (self.suggest or {}).get("ip"):
            if alt:
                print(f"think: {d['name']} is away, {alt['name']} answers: offering it", flush=True)
            self.suggest = alt
            self.changed.emit()

    def probe_summary(self):
        """Aggregate timings for this process only. No addresses, names or exception text."""
        samples = getattr(self, "_probe_samples", ())
        return probes.summary(samples)

    def _record_probe(self, started, status):
        elapsed = max(0, round((time.monotonic() - started) * 1000))
        self._probe_samples = (*getattr(self, "_probe_samples", ())[-59:], (elapsed, status))
        if status != "ok" or elapsed >= 5000:
            print(f"online: batch {status} {elapsed} ms, recent {self.probe_summary()}", flush=True)

    def check_online(self, force=False):
        """Probe every known TV in the background — every 6 s while the panel is open,
        every 25 s otherwise."""
        now, wall = time.monotonic(), time.time()        # wall clock: Linux's monotonic stands still asleep
        was, self._wall = self._wall, wall               # the tray's timer comes here every 10 s or sooner
        if wall - (was or wall) > SLEPT_S:
            self._woke()
            force = True  # Linux monotonic time may barely advance during suspend.
        visible = bool(getattr(self, "panel_visible", None) and self.panel_visible())
        if self._online_busy or (not force and now - self._online_at < (6 if visible else 25)):
            return
        devs = probes.snapshot(self.devices, self.device)
        if not devs:
            return
        self._online_at, self._online_busy = now, True
        wake = self._wake_generation
        seen = dict(self.sv.mira_seen)

        def work():
            return probes.run_batch(devs, lambda d: State._probe_once(d, seen))

        def done(r, e):
            self._online_busy = False
            if time.time() - self._wall > SLEPT_S:              # it slept in the middle of this check
                self._wall = time.time()
                self._woke()
            # Either the timer or this callback may have noticed the wake first.
            # Even a successful reply from before sleep describes the old network.
            if wake != self._wake_generation:
                self._record_probe(now, "stale")
                self.check_online(force=True)
                return
            self._record_probe(now, "error" if e is not None or not r else "ok")
            if not r:
                return
            if self.device and self.device["ip"] not in r:      # chosen meanwhile, its own check was skipped as busy
                QTimer.singleShot(0, lambda: self.check_online(force=True))
            settling = time.monotonic() - self._woke_at < WAKE_GRACE_S
            on, said, caps = probes.apply_results(self._links, r, settling)
            for ip, answers in on.items():
                SV.heard(ip, answers)
            d = self.device
            back = bool(d) and on.get(d["ip"]) is True and self.online.get(d["ip"]) is not True
            if d and SV.is_sv(d) and on.get(d["ip"]) is False and self.online.get(d["ip"]) is not False:
                self.sv.link_lost()
            if on != {k: self.online.get(k) for k in on} or any(self.caps.get(k) != v for k, v in caps.items()):
                self.online.update(on)
                self.caps.update(caps)
                self.changed.emit()
            self._remember_atv(caps)
            self._think()
            if back:
                self._link_up(d)
            elif d and on.get(d["ip"]) is True and SV.is_sv(d):
                self.sv.link_up(again=True)    # answered all along, but its remote session dropped
            elif d and on.get(d["ip"]) is True and not self.atv.connected and not self.atv.connecting(d["ip"]) \
                    and time.monotonic() - self._relink_at > 20:
                self._relink_at = time.monotonic()
                self.atv.connect(d["ip"])      # the same for an Android TV: quiet, only a paired one
            if d and said.get(d["ip"]) is not None and self.conf.get("notify_tv", True):
                notify_send(NT.Note(tr("«{name}» на связи" if said[d["ip"]] else "«{name}» не отвечает")
                                    .replace("{name}", d["name"]), "done" if said[d["ip"]] else "error"))
            if d and link_unsure(*self._links.get(d["ip"], (None, 0))):
                QTimer.singleShot(RECHECK_MS, lambda: self.check_online(force=True))
        self.bg(work, done)

    def _atv_seen(self) -> list[str]:
        """conf["atv_seen"] as a list of addresses, whatever a damaged fling.json holds: a string
        would match by substring ("192.0.2.3" in "192.0.2.30") and be remembered char by char."""
        got = self.conf.get("atv_seen")
        return [ip for ip in got if isinstance(ip, str) and ip] if isinstance(got, list) else []

    def _remember_atv(self, caps):
        """A Cast device whose Android TV remote or ADB answered once is an Android TV from then on:
        a Chromecast with Google TV that is off stays with its remote instead of looking like a
        plain Chromecast until the next check."""
        seen = self._atv_seen()
        new = [ip for ip, ports in caps.items() if ip not in seen and {6466, 6467, 5555} & set(ports)]
        if new:
            self.conf["atv_seen"] = (seen + new)[-64:]
            save_conf(self.conf)

    def _link_up(self, d):
        """The chosen TV answers after it didn't (or for the first time): a remote session that
        isn't up starts now, quietly, instead of at the next key press."""
        if not SV.is_sv(d):
            _adb_retry_now(d["ip"])
        if SV.is_sv(d):
            self.sv.link_up()
        elif not self.atv.connected:
            self._relink_at = time.monotonic()
            self.atv.connect(d["ip"])

    def _woke(self):
        """This computer slept: the TVs' links from before are dead, and the failed checks of the first
        seconds, with Wi-Fi still coming up, are not the TVs' ("the TV doesn't answer" each morning)."""
        print("online: the computer slept, links start over", flush=True)
        self._wake_generation += 1
        self._woke_at = time.monotonic()
        self._links = {k: (known, 0) for k, (known, _fails) in self._links.items()}
        if self.tv_pairing in ("starting", "pin", "verifying"):     # the TV has long closed that connection
            self.atv.cancel_pairing(ATV.CODE_GONE)
        self.sv.link_lost()
        self._tv_vol_timer.stop()
        self._tv_vol_want = None
        self.tva.slept()
        if self.tva.remote.state == "ready":
            self.tva.remote.close()

    _wake_generation = 0
    _wall = None                 # the clock on the wall at the last check_online
    _woke_at = -1e9              # when this computer last woke up
    _relink_at = -1e9            # when a dropped Android TV session was last asked for again

    def mark_online(self, ip):
        """The TV has just answered another way (woken over the network): its dot is green now."""
        self._links[ip] = (True, 0)
        self.online[ip] = True

    def select_device(self, d):
        if self.device and d["ip"] == self.device["ip"] and d.get("kind") == self.device.get("kind"):
            return                        # already on this TV: nothing to do (another make there now: it starts over)
        QTimer.singleShot(0, lambda: self.check_online(force=True))
        self.media.stop(quiet=True)       # the old TV's file server and queue end here
        self.media._track(None)           # a link cast there: its position isn't read off this TV
        self.fastkeys_stop()              # the old TV's key session too
        self._vol_timer.stop()            # a level chosen for the old TV, not sent yet
        self._tv_vol_timer.stop()
        self.cast_in_flight = False       # a cast to the old TV doesn't hold up one to this TV
        self.turn += 1
        self.own_stop()
        self.atv.switch(None if SV.is_sv(d) else d["ip"])
        self.device = d
        self.tva.switched()
        self._volume_unknown()
        self.status = {}
        self.tvm = {}                      # now-playing, remote state and screenshots belong to the old TV
        self.tv_on = self.tv_app = None
        self.tv_volume = self._tv_vol_want = None     # the last TV's level is not this TV's
        self.tv_pairing, self.tv_pairing_msg = "idle", ""
        self.conf["device"] = d
        self.conf.pop("pick_tv", None)
        save_conf(self.conf)
        self.last_error = None
        self.sv.select(d)                  # Samsung: its remote; any other TV: closes it
        if not SV.is_sv(d):
            self.atv.connect(self.ip)
        live = getattr(self, "_live", None)
        if live is not None and live.isVisible():      # the picture follows the chosen TV
            live.drop_tv_picture()
            live.restart()
        elif self.screen.running():
            self.screen.stop()
        self.changed.emit()
        self.refresh()

    def add_device_ip(self, ip, via=None, name=None):
        """Add a TV that discovery can't see (other subnet, mDNS blocked) by its IP address.
        via="tailscale" / "zerotier" / "netbird": an address there (fling_tailscale.add) — Cast, remote or ADB answering is enough.
        Returns the address as it will be listed (spaces, commas and leading zeros gone), or None
        when it isn't one: the chooser waits for that address to appear."""
        if via:
            ip = ip.strip()
        else:
            ip, why = parse_ip(ip)
            if not ip:
                self._set(last_error=why)
                return None
        asked = self.turn

        def work():
            if via:
                return TS.probe_tv(ip, name, via)
            if ip in SV.NT.local_ipv4():               # a host-name lookup: may take seconds, never on the UI thread
                raise RuntimeError("Это адрес компьютера. Адрес ТВ — на нём самом: Настройки → Сеть.")
            # a VPN in TUN mode accepts every connection itself: without the TV's own answer to the
            # home network's question, every check below said "yes", and a Chromecast named by its
            # address was added where there was nothing
            vpn = RuntimeError(f"По адресу {ip} ТВ не ответил: мешает VPN (режим TUN). "
                               f"Выключите TUN или разрешите в VPN доступ к локальной сети.")
            tun = SV.NT.tunnelled(ip) and not SV.NT.arp_nudge(ip)
            if tun and P.IS_WIN:
                raise vpn
            # elsewhere the home network can't be asked (arp_nudge is Windows only), and a TUN that
            # passes it on (Clash, sing-box "direct") does reach the TV: its own answer decides below
            # everything at once, 4 s for all of it. Its own network remote first: a TV that has
            # one needs no Cast port. Cast (8009), or only the Android TV remote (6466) / ADB (5555):
            # a box without Cast built in is still driven by the remote
            ports = (8009, 6466, 5555)

            def name():                                # the TV's own name from its DIAL device description
                xml = SV.NT.http("GET", f"http://{ip}:8008/ssdp/device-desc.xml", timeout=2).decode("utf-8", "ignore")
                m = re.search(r"<friendlyName>([^<]+)</friendlyName>", xml)
                return m and m[1].strip()
            faked = SV.NT.once(lambda: tun or SV.NT.fakes_connects(ip))
            asks = SV.NT.Asks({
                "own": lambda: SV.look(ip, faked=faked), "name": name, "faked": faked,
                "talks": lambda: faked() and SV.NT.talks_back(ip, (8009, 8008, 6466, 5555), timeout=0.8),
                **{p: lambda p=p: SV.NT._open(ip, p, 2.0) for p in ports}}, 4.0)
            own = asks.first("own")                    # Samsung, LG, Roku, Philips, Panasonic, Vizio, Bravia, VIDAA, Kodi, DLNA
            if own:
                return dict(own, manual=True)
            if not asks.first(*ports):
                raise vpn if tun else RuntimeError(
                    f"По адресу {ip} ТВ не ответил. Он должен быть включён "
                    f"и в одной сети с компьютером.")
            if asks.first("faked") and not asks.first("talks"):
                raise vpn
            tv_name = asks.first("name") or ip
            return {"ip": ip, "name": tv_name, "model": "", "manual": True}

        def done(d, e):
            if e or not d:
                self._set(last_error=str(e) if isinstance(e, RuntimeError) else f"Добавить ТВ: {e}")
                return
            manual = [x for x in self.conf.get("manual", []) if x["ip"] != ip] + [d]   # replace an older entry
            self.conf["manual"] = manual
            # the same address again: its line is replaced (what it is may have changed: another
            # kind, a name), not kept beside the new one; and a chosen TV takes the new description
            # too — select_device leaves the TV in use as it is
            self.devices = [x for x in self.devices if x["ip"] != ip] + [d]
            self.conf["devices"] = [x for x in self.devices if not SV.is_miracast(x)]
            save_conf(self.conf)
            if self.device and self.device["ip"] == ip:
                self.device = None
            elif self.turn not in (asked, self._auto_turn):
                self.changed.emit()                  # another TV was picked meanwhile: this one is on the list, no more
                return
            self.select_device(d)
        self.bg(work, done, own=True)                  # network checks run off the UI thread
        return ip

    def forget_device(self, d):
        """Take a TV off the list (one that is there comes back with the next search)."""
        R.GR.forget(self, d)                            # nor is it one of "Several TVs" any more
        self.conf["manual"] = [x for x in self.conf.get("manual", []) if x["ip"] != d["ip"]]
        self.devices = [x for x in self.devices if x["ip"] != d["ip"]]
        self.conf["devices"] = [x for x in self.devices if not SV.is_miracast(x)]
        save_conf(self.conf)
        if self.device and self.device["ip"] == d["ip"]:
            self.media.stop(quiet=True)                 # as in select_device: nothing goes on to that TV
            self.media._track(None)
            self.fastkeys_stop()
            self.atv.switch(None)
            self.device = None                          # none is chosen for the person: they say which
            self.turn += 1
            self.tva.switched()
            self._volume_unknown()
            self.status, self.tvm = {}, {}
            self.tv_on = self.tv_app = self.tv_volume = self._tv_vol_want = None
            self.tv_pairing, self.tv_pairing_msg = "idle", ""
            self._vol_timer.stop()
            self._tv_vol_timer.stop()
            self.cast_in_flight = False
            self.sv.select(None)
            live = getattr(self, "_live", None)
            if live is not None and live.isVisible():
                live.close()
            elif self.screen.running():
                self.screen.stop()
            self.conf["device"] = None
            self.conf["pick_tv"] = True                 # the only one too: a search would bring it back as the chosen one
            save_conf(self.conf)
        self.changed.emit()

    def _catt(self, args, timeout=25, after=None, run=None):
        ip = self.ip
        if not ip:
            self._set(last_error="ТВ не выбран. Нажмите «Найти ТВ».")
            return
        def done(r, e):
            if ip != self.ip:                         # another TV chosen meanwhile: nothing about this one
                return
            self.last_error = str(e) if e else None
            if after:
                after()
            self.changed.emit()
            QTimer.singleShot(400, lambda: self.refresh(with_tab=False))
        self.bg(run or (lambda: catt_run(["-d", ip, *args], timeout=timeout)), done)

    def cast(self, url, notify=False, start=None, title=None, audio_track=None, captions=None):
        if M.is_unc(url):     # never touch \\host\share: Windows would hand it the login hash (NTLM)
            self._set(last_error=M.UNC_ERROR)
            return
        if SV.is_sv(self.device):          # Samsung: DLNA for media links, else its app / browser
            if os.path.isfile(url):
                self.sv.send_files([url])
            else:
                self.sv.cast_url(url, title)
            return
        kind, reason = classify(url)
        if kind == "none":
            self._told = reason if notify else None
            self._set(last_error=reason)
            if notify:
                notify_send(NT.failed(f"Нельзя отправить: {reason}"))
            return
        if self.cast_in_flight:
            self._set(last_error="Уже отправляю…")
            return
        if not self.ip:
            self._set(last_error="ТВ не выбран. Нажмите «Найти ТВ».")
            return
        if TS.cast_blocked(self.device):              # a tailnet TV whose Cast port doesn't answer
            self._set(last_error=TS.cast_blocked(self.device))
            return
        if os.path.isfile(url):                       # a file: played (and served) by fling_media
            self.media.send([url])
            return
        self.media.before_cast()
        start = self.media.start_for(url, start)      # browser position, ?t= in the link, or resume
        self.cast_in_flight = True
        self.changed.emit()
        opts = ["-f"] if kind == "direct" else []
        if start and start > 3:                       # "Resume on TV at 12:34"
            opts += ["-t", str(int(start))]
        if title and kind == "direct":
            opts += ["-l", title[:200]]
        ip, yid = self.ip, youtube_id(url) if kind == "youtube" and (audio_track or captions) else None
        def after():
            self.cast_in_flight = False
            self.last_error = YD.explain(self.last_error, url)
            if not self.last_error:
                self.media.url_started(url, title)
                if yid:          # the dub and captions picked in the tab, not the TV's defaults
                    self._yt_audio(ip, yid, audio_track, captions)
            if notify:
                self._told = self.last_error
                notify_send(NT.failed(self.last_error) if self.last_error else NT.done(f"На ТВ: {url[:100]}"))
        args, vid = ["cast", *opts, url], youtube_id(url) if kind == "youtube" else None
        self._catt(args, timeout=120, after=after, run=(lambda: youtube_play(ip, args, vid, start)) if vid else None)

    def _yt_audio(self, ip, vid, track, captions=None):
        cmds = yt_tab_commands(track, captions, vid)

        def done(sent, e):
            if e:
                print("youtube audio track / captions:", repr(e), flush=True)
            elif not sent:
                self._yt_audio_linked(vid, cmds, 8)
        self.bg(lambda: yt_send_after_start(ip, vid, cmds), done)

    def _yt_audio_linked(self, vid, cmds, tries):
        """No Cast connection in this process (catt in its own environment): the YouTube app
        linked by TV code takes the commands, once it says it plays this video."""
        if not self.yt_here:                          # linked with another TV
            return
        if self.yt.get("video_id") == vid:
            for name, params in cmds:
                self.lounge.command("_command", name, params)
        elif tries > 0 and self.lounge.is_linked:
            QTimer.singleShot(2000, lambda: self._yt_audio_linked(vid, cmds, tries - 1))

    def cast_tab(self, notify=False, browser=None):
        """`browser`: that one's tab; None: of the one used last."""
        ip = self.ip

        def done(tab, e):
            if ip != self.ip:                          # another TV chosen meanwhile: not meant for it
                return
            if not tab:
                self._told = "Нет открытой страницы" if notify else None
                self._set(last_error="Нет открытой страницы")
                if notify:
                    notify_send(NT.failed("Нет открытой вкладки браузера"))
                return
            self.tab = tab
            url, start = tab["url"], None
            m = tab.get("media") or {}
            if m.get("src") and classify(url)[0] == "maybe" and classify(m["src"])[0] == "direct":
                url = m["src"]                         # the page's own stream, for sites yt-dlp can't crack
            if m.get("time") and m.get("duration") and m["duration"] - m["time"] > 10:
                start = m["time"]
            self.cast(url, notify, start=start, title=tab.get("title"),
                      audio_track=yt_audio_track(m.get("audio_track"), url),
                      captions=yt_captions(m.get("captions"), url))
        self.bg(lambda: BC.tab_of(self, browser) if browser else current_tab(self.browser_tab), done)

    def cast_clipboard(self, notify=False):
        txt = (QApplication.clipboard().text() or P.wayland_clipboard()).strip()
        if txt.startswith("file://"):                  # several copied files: one in a line, the first is sent
            txt = QUrl(txt.splitlines()[0].strip()).toLocalFile()
        if not txt:
            self._set(last_error="В буфере обмена нет ссылки.")
            return
        self.cast(txt, notify)

    @property
    def cast_stuck(self):
        """Native YouTube on Google TV reports a frozen BUFFERING session over
        Cast and silently ignores pause/seek sent that way."""
        if self.yt_live or self.tvm_live:
            return False
        return self.status.get("state") == "BUFFERING" and not self.status.get("elapsed")

    def toggle_play(self):
        if self.media.toggle_slideshow():   # a slideshow pauses its timer, not the TV
            return
        if self.yt_live:
            playing = self.yt.get("state") == "PLAYING"
            if self.lounge.command("pause" if playing else "play"):
                self._on_yt({"state": "PAUSED" if playing else "PLAYING",
                             "elapsed": self.status.get("elapsed")})
                return
        if SV.is_sv(self.device):            # its own key; it tells no state, so none is made up
            self.sv.key(KEY["play_pause"])
            return
        if self.tvm_live and self.remote_ready:
            self.tv_key(KEY["play_pause"])
            self.tvm["state"] = "PAUSED" if self.tvm["state"] == "PLAYING" else "PLAYING"
            self.tvm["elapsed"] = self.status.get("elapsed"); self.tvm["at"] = time.monotonic()
            self.changed.emit()
            QTimer.singleShot(1200, self.poll_tvm)
            return
        if self.remote_ready:         # remote key works in every TV app
            self.tv_key(KEY["play_pause"])
            self.status["state"] = "PAUSED" if self.is_playing else "PLAYING"
            self.changed.emit()
            return
        before = self.status.get("state")
        want = "pause" if self.is_playing else "play"
        def check():
            if self.status.get("state") == before and self.cast_stuck:
                self._set(last_error="ТВ не ставит паузу через Chromecast. Нажмите «Подключить»: пауза пойдёт с пульта.")
        self._catt([want], after=lambda: QTimer.singleShot(1500, check))

    def play_pause(self):
        """The remote's own key: what is cast, else whatever the TV shows."""
        if self.panel == "casting":
            self.toggle_play()
        else:
            self.tv_key(KEY["play_pause"])

    def seek(self, s):
        if self.yt_live:
            t = max(0.0, (self.status.get("elapsed") or 0) + s)
            if self.lounge.command("seek_to", t):
                self._on_yt({"elapsed": t})
                return
        if SV.is_sv(self.device):            # no Cast there: its own rewind / fast-forward key
            self.sv.key(KEY["ffwd"] if s > 0 else KEY["rewind"])
            return
        if self.remote_ready and (self.cast_stuck or self.tvm_live):
            QTimer.singleShot(1500, self.poll_tvm)
            for _ in range(min(60, max(1, abs(s) // 10))):   # YouTube TV: one press = 10 s (max 60 presses)
                self.tv_key(KEY["ffwd"] if s > 0 else KEY["rewind"])
            return
        self._catt(["ffwd" if s > 0 else "rewind", str(abs(s))])

    def stop(self):
        self.media.stop()                    # ends FlingPort's own file server / queue item
        if self.yt_live and self.lounge.command("pause"):
            self._on_yt({"state": "PAUSED"})
            return
        if SV.is_sv(self.device):            # no Cast there: its own Stop key
            self.sv.key(86)
            return
        self._catt(["stop"])

    def yt_next(self):
        self.lounge.command("next")

    def yt_prev(self):
        self.lounge.command("previous")

    def _volume_unknown(self):
        """Another TV: the number, when it was heard and the slider's move belong to the last one."""
        self.volume, self._vol_at = 50, -1e9
        self._vol_seen = self._vol_missed = None

    @property
    def volume_told(self) -> bool:
        """`volume` is this TV's, or on its way to it; False: nobody has said it yet, and 50 is no level."""
        return self._vol_at != -1e9 or self._vol_timer.isActive() or self._vol_busy and self._vol_of == self.turn

    def set_volume(self, v, seen=None):
        """The Cast volume, or over ADB the TV's own. A Samsung, an LG and the like have neither: theirs is TvAudio's.
        `seen`: the level a slider was moved from (fling_tvaudio.still_meant). None: this level, whatever it is."""
        if SV.is_sv(self.device):
            if self.tva.set_level(max(0, min(100, int(v))), seen=seen) is False:
                self._set(last_error="Громкость телевизора: ТВ не ответил по сети.")
            return
        if not self._vol_timer.isActive() and self._vol_missed != self.ip and not (self._vol_busy and self._vol_of == self.turn):
            self._vol_seen = seen                    # the last TV's walk may still run: this move is a new one
        elif seen is None:
            self._vol_seen = None
        self.volume = max(0, min(100, int(v)))
        self._vol_timer.start()
        self.changed.emit()

    def _send_volume(self):
        # An app started on the TV (YouTube from the TV's remote) has no Cast session to take a Cast
        # volume: with ADB, set the TV's own volume, whatever plays; Cast only without it.
        by_adb = bool(self.ip) and not SV.is_sv(self.device) and self.adb_ok()
        if self._vol_busy:                           # one at a time: two walks would add their keys up
            self._vol_missed = self.ip
            return
        seen, self._vol_seen = self._vol_seen, None
        if seen is not None and self.ip and time.monotonic() - self._vol_at > 1:
            self._look_first(seen, by_adb)
            return
        if by_adb:
            v, turn = self.volume, self.turn
            ip, self._vol_busy, self._vol_of = self.ip, True, turn

            def done(r, e):
                self._vol_busy = False
                missed, self._vol_missed = self._vol_missed, None
                if turn != self.turn:
                    if missed == self.ip:            # this TV's slider moved while the last one's walk ran
                        self._vol_timer.start()
                    return
                if self.volume != v or self._vol_timer.isActive():
                    self._vol_timer.start()          # the slider moved meanwhile: its last value
                    return
                if e or not r:
                    self._catt(["volume", str(v)])
                    return
                self.volume = round(100 * r[0] / r[1])       # what the TV really has now
                self._vol_at = time.monotonic()
                self.changed.emit()
            self.bg(lambda: adb_set_volume(ip, v), done)
            return
        self._catt(["volume", str(self.volume)])
        self._vol_at = time.monotonic()

    def _look_first(self, seen, by_adb):
        """The level a slider was moved from is not from just now: the TV is asked before anything is sent."""
        ip, turn = self.ip, self.turn
        self._vol_busy, self._vol_of = True, turn

        def read():
            if by_adb:
                now = adb_volume(ip)
                return round(100 * now[0] / now[1]) if now and now[1] else None
            return ((CAST.info(ip) if CAST.available else catt_info(ip)) or {}).get("volume")

        def done(now, e):
            self._vol_busy = False
            missed, self._vol_missed = self._vol_missed, None
            if turn != self.turn:
                if missed == self.ip:
                    self._vol_timer.start()
                return
            if not e and now is not None and TA.still_meant(self.volume, seen, now):
                self._vol_at = time.monotonic()
                self._send_volume()
                return
            self._vol_timer.stop()
            self.tva.corrected += 1
            if now is not None:
                self.volume, self._vol_at = now, time.monotonic()
            else:
                self.volume = seen
                self._set(last_error="ТВ не ответил. Попробуйте ещё раз.")
            self.changed.emit()
        self.bg(read, done)

    # TV volume (Android TV Remote): the level the TV itself reports, not the Cast app volume
    def _on_tv_volume(self, v):
        self._atv_back()
        if self._tv_vol_want is not None and (v or {}).get("max") != (self.tv_volume or {}).get("max"):
            self._tv_vol_want = None                    # asked for on another scale: another output plays now
            self._tv_vol_timer.stop()
        self.tv_volume = v
        self.tva.box_told(v)
        if v and self._tv_vol_want == v.get("level"):
            self._tv_vol_want = None
        self.changed.emit()

    def _on_tv_volume_walked(self):
        # The walk stopped short (the TV's own limit, a locked volume, the session dropped): show the TV's
        # level again, not the one asked for.
        if self._tv_vol_want is not None and not self._tv_vol_timer.isActive():
            self._tv_vol_want = None
            self.changed.emit()

    def set_tv_volume(self, level: int):
        """`level` on the scale tv_volume tells. Without one no number means anything: nothing is sent."""
        v = self.tv_volume
        if not v or not v.get("max"):
            return
        self._tv_vol_want = max(0, min(int(v["max"]), int(level)))
        self._tv_vol_timer.start()                      # wait until the slider stops moving

    def toggle_tv_mute(self):
        self.tv_key(KEY["mute"])

    _muted_box = None             # the box whose own sound a press here went to (fling_volkeys.box_muted)
    _mute_busy, _mute_again, _mute_last = None, False, None

    def _cast_mute(self):
        """Mute without a remote: the TV is asked how it is now, then told the opposite. Its level isn't touched."""
        ip = self.ip
        if self._mute_busy == ip:                    # pressed again before the TV answered
            self._mute_again = not self._mute_again
            return
        self._mute_busy, self._mute_again = ip, False
        last = self._mute_last == ip                 # muted from here, for a TV that doesn't say

        def work():
            now = (CAST.info(ip) if CAST.available else catt_info(ip)).get("muted")
            on = not (now if isinstance(now, bool) else last)
            if CAST.available:
                CAST.mute(ip, on)
            else:
                catt_run(["-d", ip, "volumemute", str(on)])
            return on

        def done(on, e):
            if self._mute_busy != ip:                # another TV's press is on its way now
                return
            again, self._mute_busy, self._mute_again = self._mute_again, None, False
            if ip != self.ip:
                return
            if e:
                self._set(last_error="ТВ не ответил. Попробуйте ещё раз.")
                return
            self._mute_last = ip if on else None
            if again:
                self._cast_mute()
                return
            self._set(last_error=None)
            QTimer.singleShot(400, lambda: self.refresh(with_tab=False))
        self.bg(work, done, own=True)

    def wake(self):
        if SV.is_sv(self.device):
            self.sv.power_on()
            return
        ip = self.ip
        def work():
            try:
                catt_run(["-d", ip, "cast_site", "https://example.com"], timeout=15)
            except CattError:
                pass
            end = time.time() + 8
            while True:
                try:
                    catt_run(["-d", ip, "stop"]); return
                except CattError:
                    if time.time() > end:
                        raise
                    time.sleep(0.5)
        if ip:
            self.bg(work, lambda r, e: self._say_for(ip, str(e) if e else None))

    # TV remote: network remote when paired, else the Bluetooth remote
    @property
    def bt_connected(self):
        return bool(self.bt.get("connected"))

    @property
    def remote_ready(self):
        # Damion's Fling: d-pad / typing need the Android TV Remote (or BT) session
        # plus ADB as a fallback: keys go as `input keyevent` (slower, but no pairing needed)
        return self.tv_paired or self.bt_connected or self.adb_ok() or self.sv.ready

    def poll_bt(self):
        def done(r, e):
            new = r or {}
            if new != self.bt:
                was = self.bt_connected
                self.bt = new
                if self.bt_connected and not was:
                    self.bt_setup = False
                self.changed.emit()
        self.bg(lambda: bt_call("status"), done)

    def bt_pair(self):
        bt_ensure_running()
        self.bt_setup = True
        self.changed.emit()
        self.bg(lambda: bt_call("pair 180"),
                lambda r, e: self._set(last_error=f"Bluetooth: {e}") if e or (r and r.get("error")) else None)

    def _bt(self, cmd):
        def done(r, e):
            err = str(e) if e else (r or {}).get("error")
            if err:
                self._set(last_error=f"Bluetooth: {err}")
        self.bg(lambda: bt_call(cmd), done)

    POWER_HOLD = 3.0                 # seconds: a box takes that long to switch the TV over HDMI
    _power_at = None

    def power_key(self):
        """The red key. POWER toggles, so a TV that says whether it is on gets "off" or "on", and
        a press again while it is still switching is not sent: it used to wake the box that had
        just gone to sleep, and the box turned the TV back on over HDMI."""
        now, ip = time.monotonic(), (self.device or {}).get("ip")
        if self._power_at and self._power_at[0] == ip and now - self._power_at[1] < self.POWER_HOLD:
            print("remote: power pressed again, still switching", flush=True)
            return
        self._power_at = (ip, now)
        if not SV.is_sv(self.device) and self.ip:
            rx = R.controller(self)
            if self.tv_paired and self.tv_on is True:
                rx.tv_off()
                return
            if (self.tv_paired and self.tv_on is False) or (self.online.get(self.ip) is False and not self.adb_ok()
                                                            and not self.bt_connected):
                rx.tv_on()
                return
            if self.adb_ok() and (not self.tv_paired or self.atv.retrying(self.ip)):
                self._adb_power(self.ip)
                return
        self._tv_key(KEY["power"])              # the state is unknown: the TV's own key

    # SLEEP / WAKEUP go one way only; POWER is for a TV that doesn't tell its state
    _ADB_POWER = ('case "$(dumpsys power)" in '
                  '*mWakefulness=Awake*|*mWakefulness=Dreaming*) input keyevent 223; echo off;; '
                  '*mWakefulness=*) input keyevent 224; echo on;; '
                  '*) input keyevent 26; echo toggle;; esac')

    def _adb_power(self, ip):
        def work():
            r = adb_cmd(ip, ["shell", self._ADB_POWER], timeout=10)
            if r.returncode != 0:
                raise OSError((r.stderr or r.stdout or "adb").strip()[:160])
            print("remote: power over ADB:", (r.stdout or "").strip(), flush=True)

        def done(_, e):
            if e:
                print("remote: power over ADB:", e, flush=True)
                self._say_for(ip, "Нет соединения с ТВ")
        self.bg(work, done)

    def warm_keys(self):
        """The panel opened and the keys go over ADB: the fast session starts now, so that the
        first press doesn't take the slow way."""
        if self.ip and not SV.is_sv(self.device) and not self.tv_paired and not self.bt_connected and self.adb_ok():
            self._fastkeys_for(self.ip).start()

    def tv_key(self, code):
        if code == KEY["power"]:
            self.power_key()
        else:
            self._tv_key(code)

    def _tv_key(self, code):
        if code not in (24, 25, 164):
            self.own_stop()
        if SV.is_sv(self.device):                 # Samsung: its own network remote
            self.sv.key(code)
            if code in (24, 25, 164):
                self.tva.pressed()                # its level, read again once the key has landed
            return
        if code in (24, 25, 164):                 # a box on a TV FlingPort drives: the TV's volume
            own = code == 164 and VK.box_muted(self)
            if not own and self.tva.key(code):
                return
            if not own and self.tva.takes() is True:      # that TV is away: not the box's volume instead, unasked
                self._set(last_error="Громкость телевизора: ТВ не ответил по сети.")
                return
            if code == 164:
                self._muted_box = self.ip
                if VK.mute_way(self) == "cast" or own and not self.remote_ready:
                    self._cast_mute()
                    return
        # Same path as upstream Fling: Android TV Remote / BT — not ADB keyevents
        if self.tv_paired and self.ip and self.atv.retrying(self.ip) and self.adb_ok():
            self._adb_key(code)           # the remote waits to reconnect (up to 12 s): ADB meanwhile
        elif self.tv_paired and self.ip:
            self.atv.key(self.ip, code)
        elif self.bt_connected and code in BT_NAMES:
            self._bt(f"key {BT_NAMES[code]}")
        elif self.ip and self.adb_ok():
            self._adb_key(code)
        elif self.ip and self.atv.may_try(self.ip):
            # no pairing mark, but our cert may still be trusted (the mark got lost): try it —
            # success restores the mark; a refusal is remembered, so presses don't keep knocking
            self.atv.key(self.ip, code)
        elif self.ip:
            self._say_unpaired()

    def _say_unpaired(self):
        """Not paired and no other way to the TV: say once what to do."""
        msg = "Пульт не связан. Нажмите «Подключить» и введите код с экрана ТВ."
        if CAPS.state(self, "remote") == "no":     # a Chromecast: there is nothing to pair with
            msg = SV.NO_KEY
        if self.last_error != msg:
            self._set(last_error=msg)

    def _adb_key(self, code):
        """Fallback remote over ADB (KEY codes are Android key codes). First the fast way: one
        open control-only scrcpy session per TV (fling_fastkeys), a press is two small messages.
        Until it is up (it starts on the first ADB key) the press goes as `input keyevent`.
        While presses sent that way are still on their way, this one follows them the same way:
        sent fast, it overtook them (↓ then OK right after the panel opened: OK landed first and
        opened the item above)."""
        ip = self.ip
        fk = self._fastkeys_for(ip)
        if fk is not None:
            if getattr(self, "_adb_queued", 0) > 0:
                fk.start()                        # keeps the session coming / alive, nothing sent
            elif fk.press(code):
                return
        self._adb_key_slow(ip, code)

    def _fastkeys_for(self, ip):
        if not ip:
            return None
        fk = getattr(self, "_fk", None)
        if fk is not None and fk.ip == ip:
            return fk
        if fk is not None:
            fk.stop()
        if not hasattr(self, "_adb_keys"):        # made here, so the session's fallback never races it
            self._adb_keys = ThreadPoolExecutor(max_workers=1)
            self._adb_queued = 0
            self._adb_qlock = threading.Lock()
        self._fk = FK.FastKeys(ip, adb=lambda: _ADB, serial=lambda: _adb_serial(ip),
                               server=lambda: FK.find_server(P.find_scrcpy(), P.run),
                               run=P.run, popen=P.popen,
                               fallback=lambda c: self._adb_key_slow(ip, c))
        return self._fk

    def fastkeys_stop(self, wait: float = 0.0):
        """Another TV, ADB keys reset, or quit: the TV's scrcpy session ends, its forward goes."""
        fk, self._fk = getattr(self, "_fk", None), None
        if fk is not None:
            fk.stop(wait)

    def _adb_key_slow(self, ip, code):
        """`adb shell input keyevent`: a new adb + Java on the TV per press (~120 ms+).
        One worker thread keeps the presses in order; held arrows don't pile up."""
        if not hasattr(self, "_adb_keys"):
            self._adb_keys = ThreadPoolExecutor(max_workers=1)
            self._adb_queued = 0
            self._adb_qlock = threading.Lock()
        with self._adb_qlock:                     # the panel adds, the worker takes away: a lost
            if self._adb_queued > 3:              # update would stop ADB keys for good
                return                            # the TV is slower than a held key: drop repeats
            self._adb_queued += 1

        def run():
            try:
                if adb_cmd(ip, ["shell", "input", "keyevent", str(int(code))], timeout=6).returncode != 0:
                    raise OSError("not sent")
            except Exception as ex:
                print("adb key:", ex, flush=True)
                self.bridge.call.emit(lambda: ip == self.ip and self.poll_tvm())    # mends the link
            finally:
                with self._adb_qlock:
                    self._adb_queued -= 1
        self._adb_keys.submit(run)

    def tv_launch(self, link):
        if SV.is_sv(self.device):
            self.sv.launch(link)
        elif self.ip:
            self.atv.launch(self.ip, link)

    _ATV_DOWN = ("ТВ забыл этот компьютер", "Пульт не отвечает", "Связь с ТВ прервалась")

    def _on_atv_error(self, m):
        # The remote session is down (the TV forgot this PC, its remote service doesn't answer)
        # but ADB drives the TV: keys and typing work — don't keep shouting the error over it.
        if m and m.startswith(self._ATV_DOWN) and self.ip and self.adb_ok():
            print("remote: the session is down, ADB carries on:", m, flush=True)
            return
        self._atv_err = m
        self._set(last_error=m)

    def _atv_back(self):
        """The remote session talks again: its own "connection lost / TV forgot" line is stale."""
        if self._atv_err and self.last_error == self._atv_err:
            self._atv_err = None
            self._set(last_error=None)

    def _atv_types(self) -> bool:
        """The paired network remote carries text now: any alphabet, into the keyboard the TV
        already has (Gboard stays). Not while it waits to reconnect and ADB can stand in."""
        ip = self.ip
        return bool(ip) and not SV.is_sv(self.device) and self.tv_paired \
            and not (self.atv.retrying(ip) and self.adb_ok())

    # -- apps with a keyboard of their own (fling_ownkeys)
    own_changed = pyqtSignal()
    own_said, _own_job = "", None                     # the word under the type field; the line being pressed now
    text_went = "check"                               # the last tv_text: "sent", the TV has a field open; else unknown
    LOOK = "Проверьте на экране ТВ."
    OWN_NO = "У этого приложения своя клавиатура: таких букв и знаков оно с пульта не принимает."
    OWN_WHY = {
        "password": "На экране ТВ пароль: FlingPort его не набирает.",
        "alike": "На экране ТВ две одинаковые клавиши: FlingPort не стал гадать.",
        "unread": "Экранную клавиатуру этого приложения не удалось прочитать.",
        "moved": "На ТВ открылся другой экран: набор остановлен.",
        "still": "Клавиша на экране ТВ не нашлась стрелками: набор остановлен.",
        "letter": "На клавиатуре ТВ нет такой буквы.",
        "missing": "На клавиатуре ТВ нет такого знака.",
        "stopped": "Набор остановлен."}

    def own_app(self) -> str:
        return self.atv.own_app(self.ip) if self.ip and self._atv_types() else ""

    def own_hint(self, line: str) -> str:
        """Under the type field, before Enter; "" in an app that takes text the ordinary way."""
        pkg = self.own_app()
        if not pkg:
            return ""
        if self.own_said:
            return self.own_said
        if self._own_link(pkg):
            return "Enter — искать на YouTube"
        if OWN.plain(line):
            return self.LOOK if line else ""
        return "Enter — набрать на клавиатуре ТВ" if self.adb_ok() else self._own_no()

    def _own_link(self, pkg) -> bool:
        return pkg == OWN.YOUTUBE or pkg in OWN.YOUTUBES and self.adb_ok()

    def _own_no(self) -> str:
        return tr_join(self.OWN_NO, " ", "Наберите их стрелками.")

    def _own_say(self, ip, text, bad=False):
        if ip != self.ip:
            return
        self.own_said = text
        if bad:
            self._set(last_error=text)
        self.own_changed.emit()

    def own_stop(self):
        """Another key, another TV or the field closed: the line being pressed on the TV ends there."""
        self._own_job = None
        self.own_said = ""

    def _own_line(self, info):
        """Enter in an app with its own keyboard: a search link, or its keys on the screen; never Enter itself."""
        line, pkg, ip = info["line"], info["pkg"], self.ip
        if self._own_job is not None or not ip:
            return
        # the type field's own line: what is typed there next goes after it
        over = self.atv.own_done if info["field"] else lambda s: None
        if info["live"]:
            return self._own_say(ip, "У этого приложения своя клавиатура. Введите строку в «Ввести текст» на панели "
                                     "и нажмите Enter.", True)
        if not line.strip():
            return
        if pkg == OWN.YOUTUBE:
            self.atv.launch(ip, OWN.search_link(line))
            over(line)
            return self._own_say(ip, self.LOOK)
        have = info["have"] if line.startswith(info["have"]) else ""
        if info["have"] and not have and pkg not in OWN.YOUTUBES:       # letters there that aren't in the line any more
            return self._own_say(ip, "Сотрите набранное на ТВ и нажмите Enter ещё раз.", True)
        if line == have or OWN.plain(line) and not self._own_link(pkg):
            if line != have:                              # a whole line at once, and all of it arrives
                self.atv.own_text(ip, line[len(have):])
            over(line)
            return self._own_say(ip, self.LOOK)
        if not self.adb_ok():
            return self._own_say(ip, self._own_no(), True)
        self._own_press(ip, pkg, line, have, over)

    def _own_press(self, ip, pkg, line, have, over=lambda s: None):
        """Over ADB, off the UI thread. `over(what is on the TV now)`."""
        job = self._own_job = object()
        self._own_say(ip, "Набираю на экране ТВ…")

        def sh(command, timeout):
            r = adb_cmd(ip, ["shell", command], timeout=timeout)
            return r.returncode, r.stdout or ""
        keys = OWN.Presser(sh, pkg, lambda: self._own_job is job and self.ip == ip)

        def work():
            if pkg in OWN.YOUTUBES:
                args = OWN.view_args(OWN.search_link(line), pkg)
                if pkg != OWN.YOUTUBE:                    # Kids, Music: only if their manifest takes the link
                    q = adb_cmd(ip, ["shell", "cmd", "package", "resolve-activity", "--brief", *args[3:]], timeout=12)
                    if pkg + "/" not in (q.stdout or ""):
                        raise OWN.Halt("missing")
                r = adb_cmd(ip, args, timeout=12)
                if r.returncode != 0 or "Error" in (r.stdout or "") + (r.stderr or ""):
                    raise OWN.Halt("missing")
                return "check"
            return keys.line(line[len(have):])

        def done(how, e):
            if self._own_job is not job:                  # stopped by the person, or for another TV
                return
            self._own_job = None
            if e is None:
                over(line)
                self._own_say(ip, "Набрано без пробелов: на клавиатуре приложения пробел не нашёлся." if keys.no_space
                              else "Набрано на ТВ." if how == "done" else self.LOOK)
            else:
                if keys.typed:
                    over(have + line[len(have):][:keys.typed])
                why = str(e) if isinstance(e, OWN.Halt) else "unread"      # an exception's text may hold the line
                if pkg in OWN.YOUTUBES:
                    self._own_say(ip, self._own_no(), True)
                else:
                    self._own_say(ip, tr_join(self.OWN_WHY[why], " ", self.LOOK if keys.typed else
                                              "Измените строку и нажмите Enter." if why in ("letter", "missing") else
                                              "Наберите их стрелками."), True)
        self.bg(work, done, own=True)

    def tv_text(self, s, whole=False, live=False):
        """Text into the TV's focused field. The paired remote first: it types into the TV's own
        keyboard. Over ADB alone, Latin goes as `input text`; only another alphabet needs
        FlingPort's keyboard on the TV for a moment. (`whole` is kept for callers; the way no
        longer depends on it: it used to send every text through FlingPort's keyboard.)"""
        s = KB.clean(s)
        if not s:
            return True
        self.text_went = "check"
        if SV.is_sv(self.device):
            if not self.sv.text(s):                 # said, not kept: by then another field may be open
                self._set(last_error=tr("Текст не ушёл на ТВ: ") + tr(ATV.RECONNECTING))
                return False
        elif self._atv_types():
            pkg = self.own_app()
            if pkg and not live and not OWN.plain(s) and not self._own_link(pkg) and not self.adb_ok():
                self._own_say(self.ip, self._own_no(), True)
                return False
            if self.tv_field is not None and self.atv.connected:
                self.text_went = "sent"
            self.atv.text(self.ip, s, live)
        elif not self.tv_paired and self.bt_connected:
            def done(r, e):
                if r and r.get("skipped"):
                    self._set(last_error="По Bluetooth можно печатать только латиницу и цифры.")
            self.bg(lambda: bt_call("text " + s), done)
        elif self.ip and self.adb_ok():
            self._adb_text(s)
        elif self.ip and self.atv.may_try(self.ip):
            self.atv.text(self.ip, s)
        elif self.ip:
            self._say_unpaired()                   # a scene, a browser, a script: it vanished without a word
            return False
        return True

    def tv_takes_text(self) -> bool:
        """False: this TV has no way to get text from a computer (its own on-screen keyboard only)."""
        return not SV.is_sv(self.device) or self.sv.takes_text()

    def tv_types_live(self) -> bool:
        """The type field goes to the TV letter by letter (else: the whole text on Enter)."""
        return self._atv_types()

    def tv_typed(self, now: str) -> bool:
        """The panel's type field reads `now`: the TV's field follows. False: not possible with
        this TV now, the caller sends the text on Enter."""
        if not self._atv_types():
            return False
        self.own_said = ""
        if self._own_job is None:                         # else the letters would mix with the keys being pressed
            self.atv.type_to(self.ip, now)
        return True

    def tv_type_enter(self):
        """The TV's Enter (search / go on), after the text is all there."""
        self.atv.type_key(self.ip, 66)             # KEYCODE_ENTER

    def tv_typed_done(self):
        """The type field was closed or opened anew: the next text starts from what the TV has."""
        self.own_stop()
        self.atv.type_reset()

    field_changed = pyqtSignal(object)

    def _on_tv_field(self, info):
        self.tv_field = info
        self.field_changed.emit(info)

    def _adb_text(self, s):
        """Type over ADB while the network remote isn't paired: `input text`, which knows only
        Latin letters, digits and signs. Any other text needs the paired remote, or an app with a
        keyboard of its own."""
        ip = self.ip
        if self._own_job is not None:
            return
        latin = all(ord(ch) <= 126 for ch in s)

        def work():
            if not OWN.plain(s):
                r = adb_cmd(ip, ["shell", OWN.FIELD], timeout=12)
                pkg = OWN.front(r.stdout or "").split("/")[0]
                if pkg and OWN.no_field(r.stdout or ""):
                    return pkg
            if not latin:
                return "latin"
            for part in KB.adb_parts(s):
                # `adb shell` joins its arguments into one line for the TV's sh: quote it; a space is %s
                arg = "'" + part.replace(" ", "%s").replace("'", "'\\''") + "'"
                r = adb_cmd(ip, ["shell", "input", "text", arg], timeout=15)
                if r.returncode != 0:
                    raise OSError((r.stderr or r.stdout or "").strip()[:200] or "adb input text")

        def done(own, e):
            if e:
                # adb's own words can hold the command, and with it the text
                self._say_for(ip, tr("Текст не ушёл на ТВ: ") + tr("ТВ не ответил" if isinstance(e, AdbTimeout) else "ошибка ADB"))
            elif own == "latin":
                self._say_for(ip, "По ADB печатаются только латиница и цифры. Свяжите пульт, чтобы вводить любой "
                                  "текст.")
            elif own and ip == self.ip and self._own_job is None:
                self._own_press(ip, own, s, "")
        self.bg(work, done)

    def tv_voice_toggle(self):
        if self.tv_voice:
            self.atv.voice_stop()
        elif self.ip:
            self.atv.voice_start(self.ip)

    def start_pairing(self):
        if not self.ip:
            self._set(last_error="ТВ не выбран. Нажмите «Найти ТВ».")
            return
        self.atv.start_pairing(self.ip)

# ---------------------------------------------------------------- language (ru / en)

EN_PHRASES = [  # longest first is applied automatically
    ("⏳  Связываюсь с ТВ…", "⏳  Contacting the TV…"),
    (" Без звука", " Mute"), (" Громче", " Vol +"), (" Тише", " Vol −"),
    (" Клавиатура", " Keyboard"), (" Микрофон", " Mic"), ("Тема", "Theme"), ("Язык", "Language"),
    ("Необязательно: только чтобы отправлять вкладки на ТВ", "Optional: only for sending tabs to the TV"),
    ("Не показывать", "Don't show"), ("Расширение браузера", "Browser extension"), ("Главный экран", "TV Home"),
    ("О программе", "About"),
    ("Буфер обмена пуст", "Clipboard is empty"),
    ("Введите 12 цифр с экрана:", "Enter the 12 digits shown on screen:"),
    ("Введите код с экрана телевизора", "Enter the code from the TV screen"),
    ("Питание", "Power"), ("Питание", "Power"), ("Выключить", "Turn off"),
    ("Включить", "Turn on"), ("Выключить", "Turn off"),
    ("Воспроизводится", "Playing"), ("Выйти из FlingPort", "Quit FlingPort"),
    ("Остановить голосовой поиск", "Stop voice search"),
    ("Голосовой поиск уже идёт.", "Voice search is already running."), ("Голосовой поиск", "Voice search"),
    ("Без него нет трансляции. Установите его один раз.",
     "Casting doesn't work without it. Install it once."),
    ("Домой", "Home"), ("Запускать при входе", "Start at login"),
    ("или крутите колёсико / тачпад в любом месте панели", "or scroll anywhere to move around the TV"),
    ("Клавиатура: стрелки/WASD · Enter=OK · Backspace=Назад · Home · +/− громкость · Пробел пауза · колёсико",
     "Keyboard: arrows/WASD · Enter=OK · Backspace=Back · Home · +/− volume · Space pause · scroll"),
    ("Громкость −  (− / [)", "Volume −  (− / [)"),
    ("Громкость +  (+ / ])", "Volume +  (+ / ])"),
    ("Без звука  (M)", "Mute  (M)"),
    ("Звук ТВ: щёлкните, чтобы выключить / включить", "TV sound: click to mute / unmute"),
    ("Громкость телевизора", "TV volume"), ("Громкость трансляции", "Cast volume"), ("Спрашиваю громкость у телевизора…", "Asking the TV for its volume…"),
    ("Вверх  (↑ / W)", "Up  (↑ / W)"),
    ("Вниз  (↓ / S)", "Down  (↓ / S)"),
    ("Влево  (← / A)", "Left  (← / A)"),
    ("Вправо  (→ / D)", "Right  (→ / D)"),
    ("OK  (Enter / Space)", "OK  (Enter / Space)"),
    ("Назад  (Backspace / Delete)", "Back  (Backspace / Delete)"),
    ("Домой  (Home / H)", "Home  (Home / H)"),
    ("ADB не подключён", "ADB not connected"),
    ("ADB не подключён — нажмите, чтобы подключить", "ADB not connected — click to connect"),
    ("Пульт не подключён — нажмите, чтобы подключить", "The remote isn't connected — click to connect"),
    ("Подключаю пульт…", "Connecting the remote…"),
    ("Телевизор ждёт: подтвердите на экране ТВ или впишите код", "The TV is waiting: confirm on its screen or enter the code"),
    ("Пульт подключён", "The remote is connected"),
    ("Телевизор не пускает пульт — нажмите, чтобы связать заново", "The TV refuses the remote — click to pair again"),
    ("Подключаюсь к ТВ по ADB…", "Connecting to the TV over ADB…"),
    ("ADB подключён — нажмите, чтобы проверить снова", "ADB connected — click to check again"),
    ("Ошибка ADB — нажмите, чтобы повторить", "ADB error — click to retry"),
    ("Подключаюсь…", "Connecting…"),
    ("Команды ADB", "ADB commands"),
    ("Разбудить", "Wake"),
    ("Усыпить", "Sleep"),
    ("Снимок", "Screenshot"),
    ("Настройки", "Settings"),
    ("Приложения", "Apps"),
    ("Закрыть приложение", "Close the app"),
    ("Перезагрузить", "Reboot"),
    ("Отключить ADB", "Disconnect ADB"),
    ("Перезагрузить", "Reboot"),
    ("Настройки", "Settings"),
    ("Снимок экрана", "Screenshot"),
    ("ADB отключён", "ADB disconnected"),
    ("ТВ перезагружается…", "TV is rebooting…"),
    ("ТВ разбужен", "TV woken"),
    ("Экран выключен", "Screen off"),
    ("Открыл настройки ТВ", "Opened TV settings"),
    ("Открыл список приложений", "Opened app list"),
    ("Не вижу активного приложения", "No foreground app found"),
    ("Закрыл ", "Closed "),
    ("Подключено", "Connected"),
    ("С ТВ: Беспроводная отладка → «IP-адрес и порт». Щелчок по Android — запрос ADB.",
     "From the TV: Wireless debugging → “IP address & port”. Click the Android to request ADB."),

    ("ТВ не сообщает, что играет. Свяжите YouTube ниже: появятся обложка, название и время.",
     "The TV doesn't say what's playing. Link YouTube below to see the artwork, title and time."),
    ("код не подошёл", "the code didn't work"),
    ("Код не подошёл. Попробуйте ещё раз: ТВ покажет новый код.",
     "The code didn't match. Try again: the TV will show a new one."),
    ("По желанию", "Optional"),
    ("Код YouTube — это 12 цифр с экрана ТВ.", "The YouTube code is the 12 digits on the TV screen."),
    ("можно отправить", "castable"), ("можно попробовать", "worth a try"),
    ("Печать на ТВ:", "Typing on:"), ("Щёлкните поле:", "Click the field:"), ("Esc — выход", "Esc to leave"),
    ("Этот ТВ не принимает текст. Наберите его стрелками на экранной клавиатуре ТВ.",
     "This TV takes no text. Pick the letters on its own on-screen keyboard with the arrows."),
    ("ТВ не подтвердил ввод. Проверьте на его экране: не все приложения принимают текст.",
     "The TV hasn't confirmed the text. Look at its screen: not every app takes it."),
    ("Проверьте на экране ТВ.", "Check on the TV screen."),
    ("У этого приложения своя клавиатура: таких букв и знаков оно с пульта не принимает.",
     "This app has a keyboard of its own and takes no such letters or signs from a remote."),
    ("Измените строку и нажмите Enter.", "Change the line and press Enter."),
    ("Наберите их стрелками.", "Pick them with the arrows."),
    ("На экране ТВ пароль: FlingPort его не набирает.", "The TV shows a password: FlingPort doesn't type it."),
    ("На экране ТВ две одинаковые клавиши: FlingPort не стал гадать.", "Two keys on the TV look the same: FlingPort didn't guess."),
    ("Экранную клавиатуру этого приложения не удалось прочитать.", "This app's on-screen keyboard can't be read."),
    ("На ТВ открылся другой экран: набор остановлен.", "The TV moved to another screen: typing stopped."),
    ("Клавиша на экране ТВ не нашлась стрелками: набор остановлен.", "The arrows didn't lead to the key on the TV: typing stopped."),
    ("На клавиатуре ТВ нет такой буквы.", "The TV's keyboard has no such letter."),
    ("На клавиатуре ТВ нет такого знака.", "The TV's keyboard has no such sign."),
    ("Набор остановлен.", "Typing stopped."), ("Набираю на экране ТВ…", "Typing on the TV's screen…"),
    ("Набрано на ТВ.", "Typed on the TV."), ("ошибка ADB", "an ADB error"),
    ("Набрано без пробелов: на клавиатуре приложения пробел не нашёлся.",
     "Typed without spaces: the app's keyboard shows no space key."),
    ("Сотрите набранное на ТВ и нажмите Enter ещё раз.", "Clear the text on the TV and press Enter again."),
    ("Enter — искать на YouTube", "Enter: search on YouTube"),
    ("Enter — набрать на клавиатуре ТВ", "Enter: type it on the TV's own keyboard"),
    ("У этого приложения своя клавиатура. Введите строку в «Ввести текст» на панели и нажмите Enter.",
     "This app has a keyboard of its own. Use “Type text” on the panel and press Enter."),
    ("Текст уйдёт на ТВ по Enter.", "The text goes to the TV on Enter."),
    ("Напечатать на ТВ", "Type on TV"), ("Введите текст", "Type text"),
    ("Клавиатура — печать на ТВ", "Keyboard — type on the TV"),
    ("Связать", "Pair"), ("Связать", "Pair"),
    ("На ТВ: YouTube → Настройки → «Подключить телефон / Связать с ТВ по коду». ",
     "On the TV: YouTube → Settings → “Link with TV code”. "),
    ("На телевизоре", "On the TV"),
    ("Нет открытой вкладки браузера", "No browser tab open"), ("Нет открытой страницы", "No page open"),
    ("Нет parecord/pw-record для записи микрофона.", "parecord/pw-record not found for the microphone."),
    ("Остановить трансляцию", "Stop casting"),
    ("Откройте вкладку в браузере и попробуйте снова.", "Open a tab in your browser, then try again."),
    ("Чтобы FlingPort видел вкладки Chrome и Edge, нужно один раз добавить в браузер расширение FlingPort.",
     "For FlingPort to see Chrome and Edge tabs, add the FlingPort extension to the browser once."),
    ("Установить расширение…", "Install the extension…"),
    # files sent to the TV
    ("Отпустите — отправлю на ТВ", "Drop — I'll send it to the TV"),
    ("APK — установка; видео, музыка, фото, папки и плейлисты — на экран; остальное — в папку Download",
     "APKs install; videos, music, photos, folders and playlists play on the screen; "
     "everything else goes to the Download folder"),
    ("Не могу отправить ", "Not sending "), ("это не файл", "not a file"), ("файл больше 4 ГБ", "the file is over 4 GB"),
    ("Нечего отправить", "Nothing to send"), ("Отправляю на ТВ: ", "Sending to the TV: "),
    ("Не получилось показать ", "Couldn't play "), (" — копирую файл на ТВ", " — copying the file to the TV"),
    ("Отправка файла", "Sending a file"), ("Файл не скопировался на ТВ: ", "The file wasn't copied to the TV: "),
    ("Файл скопирован на ТВ: Download/", "File on the TV: Download/"), ("Копирую на ТВ: ", "Copying to the TV: "),
    # TV screen (scrcpy), ADB console
    ("В отдельном окне", "In a separate window"),
    ("ADB-консоль…", "ADB console…"), ("Журнал FlingPort", "FlingPort log"),
    ("FlingPort — экран ТВ", "FlingPort — TV screen"),
    ("FlingPort — ADB-консоль", "FlingPort — ADB console"), ("ADB-консоль", "ADB console"),
    ("Разработчик", "Developer"), ("Закрыть", "Close app"), ("Консоль", "Console"),
    ("Оптимизация", "Optimise"), ("Перезагрузка", "Reboot"),
    ("LIVE — экран ТВ вживую, управление мышью", "LIVE — the TV screen live, control it with the mouse"),
    ("Щёлкните по экрану ТВ — мышь станет курсором на ТВ. Alt — вернуть мышь. Клавиатура в окне печатает на ТВ.",
     "Click the TV screen — the mouse becomes a pointer on the TV. Alt gives it back. The keyboard types on the TV."),
    ("Мышь: щелчок — нажать, правая кнопка — назад, колесо — листать.",
     "Mouse: click to press, right button for Back, wheel to scroll."),
    ("Клавиши: стрелки или WASD, Enter — OK, Backspace — назад.", "Keys: arrows or WASD, Enter for OK, Backspace for Back."),
    ("Клавиши: стрелки, Enter — OK, Backspace — назад. Буквы печатают на ТВ.",
     "Keys: arrows, Enter for OK, Backspace for Back. Letters type on the TV."),
    ("Управлять с клавиатуры", "Control from the keyboard"),
    ("Стрелки или W A S D — ход, Enter или E — OK, Backspace или Q — назад, H — домой, Пробел — пауза, "
     "+ / − — громкость, M — без звука.",
     "Arrows or W A S D move, Enter or E is OK, Backspace or Q is Back, H is Home, Space pauses, "
     "+ / − change the volume, M mutes."),
    ("Меню", "Menu"), ("Каталог приложений для ТВ", "TV app catalog"), ("Клавиши Android TV", "Android TV keys"),
    ("Экран и звук", "Screen and sound"), ("К пульту", "To the remote"), ("Звук слышно", "Sound plays from"),
    ("Из ТВ", "The TV"), ("Из компьютера", "This computer"), ("Курсор на экране ТВ", "Cursor on the TV screen"),
    ("Скрыт", "Hidden"), ("Виден", "Shown"), ("Малый", "Small"), ("Средний", "Medium"), ("Большой", "Large"),
    ("Качество", "Quality"), ("Чётче", "Sharper"), ("Быстрее", "Faster"), ("Экономно", "Saver"),
    ("Повторить", "Try again"), ("Выйти из полного экрана", "Exit full screen"), ("Закрыть LIVE", "Close LIVE"),
    ("Качество видео", "Video quality"), ("Размер окна", "Window size"), ("Тормозит", "Lagging"),
    ("Включить или выключить ТВ", "Turn the TV on or off"),
    ("Перезапустить видео", "Restart the video"), ("Подключаюсь к экрану ТВ…", "Connecting to the TV screen…"),
    ("Экран ТВ не появился.", "The TV screen didn't appear."),
    ("Экран ТВ закрыт.", "The TV screen is closed."),
    ("ТВ пока не передаёт картинку. Если он спит, включите его.",
     "The TV isn't sending a picture yet. If it's asleep, turn it on."),
    ("Диагностика LIVE есть только в FlingPort для Windows.", "LIVE diagnostics is only in FlingPort for Windows."),
    ("Экран ТВ уже открыт в своём окне.", "The TV screen is already open in its own window."),
    ("Питание", "Power"), ("Тише", "Volume down"), ("Громче", "Volume up"),
    ("Закрыть  (Esc)", "Close  (Esc)"), ("Меньше", "Smaller"), ("Больше", "Larger"),
    ("ADB подключён · видео идёт", "ADB connected · the video is live"),
    ("Звук ТВ пойдёт на этот компьютер; на самом ТВ он может пропасть, пока открыт LIVE. Переключение перезапускает видео.",
     "The TV's sound goes to this computer; the TV itself may go quiet while LIVE is open. Switching restarts the video."),
    ("Звук с этого ТВ не передаётся", "This TV doesn't send its sound"), ("Звук на ПК", "Sound on PC"),
    ("Щёлкните в окне — мышь станет курсором на ТВ. Alt — вернуть мышь.",
     "Click in the window — the mouse becomes a pointer on the TV. Alt gives it back."),
    ("Щелчки в окне — нажатия на ТВ.", "Clicks in the window tap the TV."),
    ("Экран ТВ закрылся: ", "The TV screen closed: "),
    ("Касания", "Taps"), ("Только смотреть", "Just watch"), ("Мышь", "Mouse"), ("Курсор", "Cursor"),
    ("Щелчок — нажатие на ТВ в этой точке. Правая кнопка — «Назад», колёсико — прокрутка.",
     "A click taps the TV at that point. Right button — “Back”, wheel — scroll."),
    ("Авто: 1280 px · 60 к/с · 6 Мбит/с", "Auto: 1280 px · 60 fps · 6 Mbit/s"),
    ("1920 px · 30 к/с · 8 Мбит/с", "1920 px · 30 fps · 8 Mbit/s"),
    ("960 px · 60 к/с · 4 Мбит/с", "960 px · 60 fps · 4 Mbit/s"),
    ("960 px · 30 к/с · 2 Мбит/с", "960 px · 30 fps · 2 Mbit/s"),
    ("1920 px · 30 к/с", "1920 px · 30 fps"), ("960 px · 60 к/с", "960 px · 60 fps"), ("960 px · 30 к/с", "960 px · 30 fps"),
    ("Если сеть не успевает, снижается до 960 px · 30 к/с", "If the network can't keep up, steps down to 960 px · 30 fps"),
    ("Чётче, но задержка больше", "More detail, slower response"),
    ("Самый быстрый отклик", "The quickest response"), ("Для медленной сети", "For a slow network"),
    ("сеть", "network"),
    ("До 1280 px, 60 кадров/с; снижается, если сеть или ТВ не успевают", "Up to 1280 px, 60 frames/s; steps down if the network or the TV can't keep up"),
    ("1920 px, 30 кадров/с — чётче, но задержка больше", "1920 px, 30 frames/s — sharper, but more delay"),
    ("960 px, 60 кадров/с — самая маленькая задержка, для игр", "960 px, 60 frames/s — the least delay, for games"),
    ("960 px, 2 Мбит/с — когда сеть медленная", "960 px, 2 Mbit/s — for a slow network"),
    ("Это только задержка сети. Сжатие кадра на ТВ добавляет ещё 50–150 мс (точно ТВ не сообщает). Меньше всего задержка при 960 px · 60 к/с.",
     "Network delay only. Frame encoding on the TV adds another 50–150 ms (the TV doesn't report it exactly). Lowest at 960 px · 60 fps."),
    ("Начинает с 1280 px · 60 к/с и снижается, если сеть не успевает",
     "Starts at high quality and steps down by itself when the network can't keep up"),
    ("1920 px, 8 Мбит/с — для быстрой сети", "1920 px, 8 Mbit/s — for a fast network"),
    ("60 кадров/с — для игр и прокрутки", "60 frames/s — for games and scrolling"),
    ("960 px, 2 Мбит/с — когда видео запаздывает", "960 px, 2 Mbit/s — when the video lags"),
    ("Проверяю связь с ТВ…", "Checking the link to the TV…"),
    ("ТВ не отвечает по сети", "the TV doesn't answer on the network"),
    ("ТВ не стал тише, громкость приставки не изменена.", "The TV didn't get quieter, so the box's volume was left as it is."),
    ("не удалось узнать последнюю версию scrcpy", "couldn't find out the latest scrcpy version"),
    ("сеть теряет пакеты", "the network is losing packets"), ("большая задержка сети", "high network latency"),
    ("кадры не успевают", "frames can't keep up"), ("Сеть до ТВ", "Network to the TV"), ("нет ответа", "no answer"),
    ("потеряно", "lost"), ("Кадров", "Frames"), ("пропущено", "skipped"),
    ("(экран ТВ не меняется — это нормально)", "(the TV screen isn't changing — that's fine)"),
    ("Как идёт видео", "How the video is doing"), ("Нажмите — выбрать качество.", "Click to choose the quality."),
    ("Видео может запаздывать: ", "The video may lag: "), ("Снижаю до 960 px · 30 к/с…", "Stepping down to 960 px · 30 fps…"),
    ("Попробуйте 960 px · 30 к/с.", "Try 960 px · 30 fps."),
    ("Это уже минимальное качество — проверьте Wi-Fi.", "This is already the lowest quality — check the Wi-Fi."),
    ("Сеть не успевала — снизил до 960 px · 30 к/с. Качество — в «Экран и звук».",
     "The network couldn't keep up — stepped down to 960 px · 30 fps. Quality is in “Screen and sound”."),

    ("Пульт и что играет", "The remote and what's playing"),
    ("Экран ТВ вживую, управление мышью", "The TV screen live, control it with the mouse"),
    ("Маленькое окно", "Small window"), ("Среднее окно", "Medium window"), ("Большое окно", "Large window"),
    ("Во весь экран", "Full screen"), ("Без звука", "Mute"), ("Домой", "Home"),
    ("Пульт: стрелки, OK, громкость", "Remote: arrows, OK, volume"),
    ("Из компьютера: на самом ТВ звук может пропасть. Видео перезапустится.",
     "This computer: the TV itself may go quiet. The video restarts."),
    ("Клавиатура: на ТВ — нажмите, чтобы оставить её у компьютера",
     "Keyboard: to the TV — click to keep it on the computer"),
    ("Клавиатура: у компьютера — нажмите, чтобы передавать на ТВ",
     "Keyboard: on the computer — click to send it to the TV"),
    ("Мышь: курсор", "Mouse: cursor"), ("Мышь: касания", "Mouse: taps"),
    ("Мышь: только смотреть", "Mouse: just watch"),
    ("Клавиатура: ввод", "Keyboard: typing"), ("Клавиатура: у компьютера", "Keyboard: stays on the PC"),
    ("Щёлкните по экрану ТВ — мышь станет курсором на ТВ. Alt — вернуть мышь.",
     "Click the TV screen — the mouse becomes a pointer on the TV. Alt gives it back."),
    ("Щёлкните по экрану ТВ — мышь станет курсором на ТВ. Чтобы вернуть мышь, уведите её за край экрана ТВ или нажмите Alt.",
     "Click the TV screen — the mouse becomes a pointer on the TV. Move it past the TV screen's edge (or press Alt) "
     "and it comes back."),
    ("Мышь не захватывается: щелчок по экрану ТВ — нажатие в этом месте ТВ.",
     "The mouse isn't captured: a click on the TV screen taps the TV there."),
    ("Мышь и клавиатура не управляют ТВ.", "The mouse and keyboard don't control the TV."),
    ("Клавиатура печатает на ТВ.", "The keyboard types on the TV."),
    ("Клавиатура не передаётся на ТВ.", "The keyboard isn't sent to the TV."),
    ("Экран ТВ: scrcpy не запустился — ", "TV screen: scrcpy didn't start — "),
    (" работает через ADB: «Подключение…» → шаг 3.",
     " works over ADB: “Connection…” → step 3."),
    (": ADB не установлен. «Подключение…» → «Установить ADB».",
     ": ADB isn't installed. “Connection…” → “Install ADB”."),
    (": подтвердите на ТВ «Разрешить отладку».", ": allow debugging on the TV."),
    (": ADB не подключён. «Подключение…» → шаг 3.", ": ADB isn't connected. “Connection…” → step 3."),
    (": установите scrcpy (sudo apt install scrcpy).", ": install scrcpy (sudo apt install scrcpy)."),
    ("Экран", "Screen"),
    ("для этого компьютера нет готовой сборки scrcpy — установите его из пакетов",
     "there is no scrcpy build for this computer — install it from your packages"),
    ("в релизе scrcpy нет сборки для этого компьютера", "the scrcpy release has no build for this computer"),
    ("нет контрольной суммы scrcpy", "no scrcpy checksum"),
    ("в архиве scrcpy нет программы scrcpy", "the scrcpy download has no scrcpy program"),
    ("Выполнить", "Run"), ("Стоп", "Stop"), ("Быстрые команды", "Quick commands"),
    ("Скопировать вывод", "Copy output"), ("Очистить", "Clear"),
    ("ТВ не выбран   ·   ", "No TV selected   ·   "), ("ТВ не выбран.", "No TV selected."), ("ТВ: ", "TV: "),
    ("Команды для ТВ (adb shell), а также logcat, install, pull. ↑/↓ — история.",
     "Commands for the TV (adb shell), and logcat, install, pull. ↑/↓ — history."),
    ("Эта команда может удалить данные, перезагрузить ТВ или разорвать связь ADB.",
     "This command may delete data, restart the TV or cut the ADB link."),
    ("консоль работает с выбранным ТВ: -s, connect, pair и kill-server здесь не нужны. Связь с ТВ — в "
     "«Подключение…».",
     "the console works with the chosen TV: -s, connect, pair and kill-server aren't needed. The TV's link is set "
     "in “Connection…”."),
    ("напишите команду после shell — интерактивная оболочка здесь не открывается.",
     "type a command after shell — an interactive shell doesn't open here."),
    ("кавычки не закрыты", "unclosed quotes"),
    ("Модель и Android", "Model and Android"), ("Что играет", "What's playing"),
    ("Активное приложение", "Foreground app"), ("Установленные приложения", "Installed apps"),
    ("Разрешение экрана", "Screen size"), ("Свободное место", "Free space"), ("Память", "Memory"),
    ("Сеть", "Network"), ("Логи: последние 300 строк", "Logs: last 300 lines"),
    ("Логи вживую: только ошибки", "Live logs: errors only"),
    ("Расширение FlingPort добавлено в браузер.", "The FlingPort extension is added to the browser."),
    ("Добавляю расширение в браузер — не трогайте мышь и клавиатуру пару секунд…",
     "Adding the extension to the browser — don't touch the mouse or keyboard for a few seconds…"),
    ("Папка расширения не найдена — переустановите FlingPort.", "The extension folder is missing — reinstall FlingPort."),
    ("Расширение FlingPort для Chrome", "FlingPort extension for Chrome"), ("Один раз в Chrome:", "Once, in Chrome:"),
    ("1. На открывшейся странице «Расширения» включите «Режим разработчика» (справа вверху).",
     "1. On the Extensions page that opened, turn on “Developer mode” (top right)."),
    ("2. Нажмите «Загрузить распакованное расширение».", "2. Click “Load unpacked”."),
    ("3. Вставьте путь (Ctrl+V — он уже скопирован) и нажмите «Выбор папки».",
     "3. Paste the path (Ctrl+V — it's already copied) and click “Select Folder”."),
    ("Или перетащите папку chrome из Проводника на страницу расширений.",
     "Or drag the chrome folder from Explorer onto the Extensions page."),
    ("Нет модуля sounddevice для записи микрофона.", "The sounddevice module is missing for the microphone."),
    ("Микрофон недоступен: ", "Microphone unavailable: "),
    ("Снимок экрана ТВ: ", "TV screenshot: "),
    ("Уведомлять о смене видео", "Notify when the video changes"), ("Сейчас на ТВ: ", "Now on TV: "), ("Сейчас на ТВ", "Now on TV"), ("Возобновить на ТВ с ", "Resume on TV at "),
    ("Отмена", "Cancel"), ("Отправить скопированную ссылку", "Cast copied link"),
    ("Отправить эту вкладку вместо текущего видео", "Cast this tab instead of the current video"), ("Отправить эту вкладку", "Cast this tab"),
    ("ТВ не отвечает", "The TV isn't responding"),
    ("Каталог приложений и инструменты", "App catalog and tools"),
    ("Выбрать другой ТВ", "Choose another TV"), ("Проверяю связь…", "Checking…"),
    ("Не в сети", "Offline"), ("В сети", "Online"),
    ("Скрыть отправку вкладок. Вернуть: Настройки → Основные",
     "Hide tab casting. To bring it back: Settings → General"), ("Скрыть", "Hide"),
    ("Отправляю…", "Casting…"), ("Пауза / Играть", "Play / Pause"), ("Пауза", "Pause"),
    ("Предыдущее видео", "Previous video"), ("Следующее видео", "Next video"), ("Пробел", "Space"),
    ("Проверьте код — он действует несколько минут.", "Check the code — it's valid for a few minutes."),
    ("Подключите FlingPort к ТВ один раз — заработают приложения, стрелки и ввод текста.",
     "Connect FlingPort to the TV once to get apps, arrows and typing."),
    ("Связать с YouTube на ТВ — видеть, что играет", "Link YouTube on the TV — see what's playing"),
    ("Связать с YouTube, чтобы видеть, что играет", "Link YouTube to see what's playing"),
    ("Включить", "Turn on"),
    ("Связать", "Pair"), ("Скопировать команду установки", "Copy install command"),
    ("Слушаю — нажмите микрофон ещё раз, когда закончите.", "Listening — click the mic again when done."),
    ("Сменить", "Switch"), ("Выбрать…", "Select…"), ("ТВ выключен", "TV is off"),
    ("Текст попадёт в активное поле ввода на телевизоре", "Lands in whatever text field is focused on the TV"),
    ("Печатается в поле ввода на телевизоре. Enter — поиск или ввод", "Typed into the text field on the TV. Enter searches or confirms"),
    ("Телевизор больше не доверяет этому компьютеру — свяжите FlingPort с ТВ заново.",
     "The TV no longer trusts this computer — pair with the TV again."),
    ("Телевизор закрыл соединение.", "The TV closed the connection."),
    ("ТВ не ставит паузу через Chromecast. Нажмите «Подключить»: пауза пойдёт с пульта.",
     "The TV doesn't pause over Chromecast. Click “Connect” and pause goes through the remote."),
    ("ТВ не ответил. Включите его и попробуйте ещё раз.",
     "The TV didn't answer. Turn it on and try again."),
    ("Телевизор не ответил.", "The TV didn't respond."),
    ("Уже отправляю…", "Already casting…"),
    ("Уже отправляю…", "Already casting…"), ("ТВ не выбран", "No TV selected"),
    ("Устройство", "Device"), ("Это не веб-страница", "Not a web page"),
    ("Отправка на ТВ шла слишком долго и остановлена. Попробуйте ещё раз.", "Casting took too long and was stopped. Try again."),
    ("catt не установлен", "catt is not installed"), ("FlingPort нужен catt", "FlingPort needs catt"),
    ("YouTube на ТВ не отвечает", "YouTube on the TV isn't answering"),
    ("Не удалось связать с YouTube: ", "Couldn't link YouTube: "),
    ("Не удалось связаться с ТВ", "Couldn't reach the TV"), ("Нельзя отправить: ", "Can't cast: "),
    ("Не получилось отправить на ТВ (ошибка catt", "Casting to the TV failed (catt error"),
    ("Пауза", "Pause"), ("Играть", "Play"), ("Назад", "Back"), ("Вперёд", "Forward"),
    ("Громкость", "Volume"), ("Сейчас: ", "Now: "), ("На ТВ: ", "On TV: "), (" на ТВ", " on the TV"),
    ("файл", "file"),
    ("Подключить как Bluetooth-пульт…", "Connect as Bluetooth remote…"),
    ("Подключить как Bluetooth-пульт", "Connect as Bluetooth remote"),
    ("BLUETOOTH-ПУЛЬТ", "BLUETOOTH REMOTE"),
    ("1. На ТВ: Настройки → Пульты и аксессуары → Добавить аксессуар.\n2. Выберите «FlingPort Remote».\n3. Если KDE спросит про сопряжение — подтвердите.",
     "1. On the TV: Settings → Remotes & Accessories → Pair accessory.\n2. Choose “FlingPort Remote”.\n3. If KDE asks to confirm pairing — accept."),
    ("✓ Подключено: ", "✓ Connected: "),
    ("⏳ «FlingPort Remote» виден телевизору — ждёт подключения (3 мин).", "⏳ “FlingPort Remote” is visible to the TV — waiting for it (3 min)."),
    ("Служба Bluetooth-пульта не запущена.", "The Bluetooth remote service isn't running."),
    ("Окно сопряжения закрылось — нажмите «Подключить как Bluetooth-пульт» ещё раз.", "The pairing window closed — click “Connect as Bluetooth remote” again."),
    ("Bluetooth-пульт · ", "Bluetooth remote · "), ("Готово", "Done"),
    ("По ADB печатаются только латиница и цифры. Свяжите пульт, чтобы вводить любой текст.",
     "Over ADB only Latin letters and digits can be typed. Pair the remote to type any text."),
    ("По Bluetooth можно печатать только латиницу и цифры.", "Over Bluetooth only Latin letters and digits can be typed."),
]
EN_PHRASES += [   # tray icon state, the start-at-login question
    ("Другие выходы · {name}", "Other outputs · {name}"),
    ("{name} · звук идёт через «{avr}»", "{name} · the sound goes through “{avr}”"),
    ("Громкость этого ТВ меняется только кнопками − и +.", "This TV's volume only changes with − and +."),
    (" · нет связи", " · not reachable"), ("ТВ на связи", "TV reachable"), ("Не отвечает", "Not responding"), ("Не проверено", "Not checked"),
    ("«{name}» на связи", "“{name}” is reachable"), ("«{name}» не отвечает", "“{name}” is not responding"),
    ("» на связи", "” is reachable"), ("» не отвечает", "” is not responding"),
    ("FlingPort запустился при входе в систему.", "FlingPort started at login."),
    ("Включить снова: Настройки → «Запускать при входе».",
     "To turn it back on: Settings → “Start at login”."),
    ("Отключить автозапуск", "Turn off start at login"), ("Оставить", "Keep"),
    ("На этом рабочем столе нет значков в трее, поэтому панель FlingPort остаётся окном. Esc закрывает "
     "FlingPort. Значок появится с расширением AppIndicator для GNOME.",
     "This desktop shows no tray icons, so the FlingPort panel stays open as a window. Esc quits "
     "FlingPort. The AppIndicator extension for GNOME brings the icon back."),
]
EN_PHRASES += [   # rows that had no English text yet
    ("Как сделать своё мини-приложение", "How to make your own mini app"),
    ("Снимок экрана", "Screenshot"), ("Сделать снимок", "Take screenshot"), ("Как пользоваться", "How to use"),
    ("Подключение…", "Connection…"), ("FlingPort — подключение ТВ", "FlingPort — Connect TV"),
    ("FlingPort — как пользоваться", "FlingPort — How to use"),
    ("Сменить", "Switch"), ("Выбрать…", "Select…"), ("Выбрать", "Select"),
    ("Компактный вид", "Compact view"), ("Пауза / Играть", "Play / Pause"), ("Полный вид", "Full view"),
    ("Уведомления включены", "Notifications on"), ("Уведомления выключены", "Notifications off"),
    ("Запускать при входе", "Start at login"), ("Связать", "Pair"),
    ("Не нужно", "Not needed"),
    ("Больше не предлагать. Связать позже: «Подключение…»",
     "Don't offer again. To pair later: “Connection…”"),
    ("Отправить скопированную ссылку", "Cast copied link"), ("Ищу устройства…", "Looking for devices…"), ("Телевизор", "TV"), ("ТВ…", "TV…"),
    ("Пульт", "Remote"),
]
EN_PHRASES += [   # Connect TV window, TV menu, screenshots
    ('Найти ТВ заново', 'Search for TVs again'),
    ('Ищу…', 'Searching…'),
    ('по IP', 'by IP'),
    ('Это не похоже на IP-адрес (пример: 192.168.1.50).', "That doesn't look like an IP address (e.g. 192.168.1.50)."),
    (' нет Chromecast / Google TV (порт 8009 закрыт)', ' there is no Chromecast / Google TV (port 8009 is closed)'),
    ('по адресу ', 'at '),
    ('Добавить ТВ: ', 'Add TV: '),
    ('Такого адреса не бывает у телевизора (пример: 192.168.1.50).', "A TV can't have such an address (e.g. 192.168.1.50)."),
    ("Это адрес компьютера. Адрес ТВ — на нём самом: Настройки → Сеть.",
     "That's this computer's address. The TV shows its own: Settings → Network."),
    (" ТВ не ответил: мешает VPN (режим TUN). Выключите TUN или разрешите в VPN доступ к локальной сети.",
     " the TV didn't answer: a VPN (TUN mode) is in the way. Turn TUN off or allow local network access in "
     "the VPN."),
    (" ТВ не ответил. Он должен быть включён и в одной сети с компьютером.",
     " no TV answered. It must be on and on the same network as this computer."),
    ('По адресу ', 'At '),
    ('Ввести логин и пароль…', 'Enter login and password…'),
    ("Можно и с клавиатуры, в любой раскладке.", "You can also type it, in any keyboard layout."),
    ('FlingPort — подключение ТВ', 'FlingPort — Connect TV'),
    ('Подключение ТВ', 'Connect TV'),
    ('Не проверено — нажмите «Подключить», когда будете у ТВ.', 'Not checked yet — press “Connect” when you are at the TV.'),
    ("На экране ТВ появился запрос — нажмите «Разрешить» (лучше с галочкой «Всегда»). Повторно FlingPort сам не спросит.",
     "The TV is asking for permission — choose “Allow” (ideally with “Always”). FlingPort won't ask again by itself."),
    ('ADB не найден на этом компьютере. Скачайте Android platform-tools ', 'ADB was not found on this computer. Download Android platform-tools '),
    ('zip для этой ОС', 'zip for this OS'),
    ('страница Google', "Google's page"),
    ('распакуйте папку platform-tools в ', 'unzip the platform-tools folder into '),
    (' или положите ', ' or put '),
    (' в PATH — затем нажмите «Проверить».', ' on your PATH — then press “Check”.'),
    ("Снимок экрана: ADB не установлен. «Подключение…» → «Установить ADB».",
     "Screenshot: ADB isn't installed. “Connection…” → “Install ADB”."),
    ('Сначала найдите или выберите ТВ выше — без IP ADB подключить нельзя.',
     'Find or select a TV above first — ADB needs an IP.'),
    ('порт сопряжения', 'pairing port'),
    ('порт подключения (часто не 5555)', 'connection port (often not 5555)'),
    ('Порт подключения:', 'Connection port:'),
    ('Порт ADB:', 'ADB port:'),
    ("IP-адрес:", "IP address:"),
    ('Порт:', 'Port:'),
    ('порт, напр. 5555', 'port, e.g. 5555'),
    ('Сопряжение:', 'Pairing:'),
    ('например 5555 или 37123', 'e.g. 5555 or 37123'),
    ('Можно вписать IP и порт вручную или вставить «IP:порт» в любое поле.',
     'You can type the IP and port by hand, or paste “IP:port” into either field.'),
    ('Порт ADB — только цифры (или вставьте «IP:порт» с экрана ТВ).',
     'ADB port must be digits (or paste “IP:port” from the TV screen).'),
    ('IP ТВ — четыре числа через точку (пример: 192.168.1.50) или «IP:порт».',
     'TV IP is four numbers with dots (e.g. 192.168.1.50) or “IP:port”.'),
    ('IP ТВ — четыре числа через точку (пример: 192.168.1.50).',
     'TV IP is four numbers with dots (e.g. 192.168.1.50).'),
    ("Впишите IP телевизора или найдите ТВ выше.",
     "Type the TV's IP or find the TV above."),
    ('Впишите IP и порт с ТВ (Беспроводная отладка → «IP-адрес и порт») и нажмите «Подключить». Если ТВ показывает код сопряжения — заполните «Сопряжение» → «Связать».',
     'Type the IP and port from the TV (Wireless debugging → “IP address & port”) and press “Connect”. If the TV shows a pairing code, fill in “Pairing” → “Pair”.'),
    ('IP и порт подключения — в полях выше.', 'IP and connection port are in the fields above.'),
    ('Впишите порт ADB с ТВ (Беспроводная отладка → «IP-адрес и порт») и нажмите «Подключить». Если ТВ показывает код сопряжения — заполните строку «Сопряжение» и нажмите «Связать».',
     'Type the ADB port from the TV (Wireless debugging → “IP address & port”) and press “Connect”. If the TV shows a pairing code, fill in “Pairing” and press “Pair”.'),
    ('Введите порт сопряжения и 6-значный код из «Беспроводной отладки» на ТВ. Порт подключения (строка «IP-адрес и порт») — отдельно, ниже.',
     'Enter the pairing port and 6-digit code from “Wireless debugging” on the TV. The connection port (“IP address & port”) is the separate field below.'),
    ('Связано. Подключаюсь по порту подключения…', 'Paired. Connecting on the connection port…'),
    ("ADB на ТВ не отвечает на этом порту. На ТВ: «Для разработчиков» → включите «Отладка по USB» и «Беспроводная отладка». Впишите с экрана ТВ порт сопряжения и код и нажмите «Связать». Порт из строки «IP-адрес и порт» (часто не 5555) впишите в поле «Порт подключения» и нажмите «Проверить».",
     "ADB on the TV doesn't answer on this port. On the TV: “Developer options” → turn on “USB debugging” and “Wireless debugging”. Enter the pairing port and code from the TV screen and press “Pair”. Enter the port from “IP address & port” (often not 5555) in “Connection port” and press “Check”."),
    ("На экране ТВ появился запрос — нажмите «Разрешить» (лучше с галочкой «Всегда»), затем «Проверить». Повторно FlingPort сам не спросит.",
     "The TV is asking for permission — choose “Allow” (ideally with “Always”), then press “Check”. FlingPort won't ask again by itself."),
    ('Подключено (', 'Connected ('),
    ('): панель видит, что играет на ТВ.', '): the panel sees what the TV is playing.'),
    ('Подключаюсь к ТВ по ADB (', 'Connecting to the TV over ADB ('),

    ('Подключить «%s»', 'Connect “%s”'),
    ('Найти телевизор', 'Find a TV'),
    ('Ищет телевизоры в этой сети.', 'Looks for TVs on this network.'),
    ("Свяжет пульт и включит ADB. Что нажать на ТВ — в шагах ниже.",
     "Pairs the remote and turns on ADB. The steps below say what to press on the TV."),
    ('Поиск ТВ в локальной сети', 'Find the TV on the local network'),
    ('Пульт ТВ (по сети)', 'TV remote (network)'),
    ('ADB: что играет, название и обложка', "ADB: what's playing, title and artwork"),
    ('YouTube на ТВ (по коду)', 'YouTube on the TV (code)'),
    ('Bluetooth-пульт (запасной)', 'Bluetooth remote (backup)'),
    ('Ищу Chromecast / Google TV в сети… (до 10 с)', 'Looking for Chromecast / Google TV… (up to 10 s)'),
    ('Ничего не нашлось. Компьютер и ТВ в одной сети Wi-Fi? ', 'Nothing found. Are the computer and the TV on the same network? '),
    ('Искать снова', 'Search again'),
    ('Искать', 'Search'),
    ('Выбран: ', 'Selected: '),
    (' · найдено ', ' · found '),
    ('ТВ ещё не найден.', 'No TV found yet.'),
    ("Стрелки, приложения и ввод текста работают.", "Arrows, apps and typing work."),
    ('Связать заново', 'Pair again'),
    ('Связываюсь с ТВ…', 'Contacting the TV…'),
    ('Введите код, который показал ТВ (A–F и цифры; русская раскладка подойдёт).', 'Enter the code shown on the TV (A–F and digits; a Russian layout works too).'),
    ('Код с экрана ТВ, 6 символов', 'Code on the TV, 6 characters'),
    ('Не вышло.', "That didn't work."),
    ('Не вышло: ', "Failed: "),
    ('Попробовать снова', 'Try again'),
    ('Не связан.', 'Not paired.'),
    ('Не проверено.', 'Not checked yet.'),
    ('Подключить', 'Connect'),
    ('Проверить', 'Check'),
    ('Подключаюсь к ТВ по ADB…', 'Connecting to the TV over ADB…'),
    ('Подключено: панель видит, что играет на ТВ.', 'Connected: the panel sees what the TV is playing.'),
    ('На экране ТВ появился запрос — нажмите «Разрешить» (лучше с галочкой «Всегда»).', 'The TV is asking for permission — choose “Allow” (ideally with “Always”).'),
    ('ADB на ТВ выключен. На ТВ: Настройки → Система → О системе → 7 раз нажмите «Сборка ОС» → Настройки → Система → Для разработчиков → включите «Отладка по USB» и «Беспроводная отладка». Если ТВ показывает код сопряжения — впишите порт и код ниже.', 'ADB is off on the TV. On the TV: Settings → System → About → tap “Android TV OS build” 7 times → Settings → System → Developer options → turn on “USB debugging” and “Wireless debugging”. If the TV shows a pairing code, enter the port and code below.'),
    ('Беспроводная отладка:', 'Wireless debugging:'),
    ('порт', 'port'),
    ('код из 6 цифр', '6-digit code'),
    ('Введите порт и 6-значный код из «Беспроводной отладки» на ТВ.', 'Enter the port and 6-digit code from “Wireless debugging” on the TV.'),
    ('Связано. Подключаюсь…', 'Paired. Connecting…'),
    ('Введите порт сопряжения и 6-значный код из «Беспроводной отладки» на ТВ.',
     'Enter the pairing port and 6-digit code from “Wireless debugging” on the TV.'),
    ('На экране ТВ — «Разрешить» (лучше с «Всегда»), затем снова нажмите Android.',
     'On the TV screen, choose “Allow” (ideally with “Always”), then click the Android again.'),
    ('Нет ответа ADB. Проверьте IP/порт или сопряжение ниже (Беспроводная отладка → «IP-адрес и порт»).',
     'No answer from ADB. Check the IP/port or the pairing below (Wireless debugging → “IP address & port”).'),
    ('Неизвестное действие: ', 'Unknown action: '),
    ('ошибка', 'error'),
    ('Связан: видно точное видео и время в YouTube.', 'Linked: the exact YouTube video and time are visible.'),
    ('Связываю…', 'Linking…'),
    ('Ввести код', 'Enter code'),
    ('12 цифр с экрана ТВ', '12 digits on the TV'),
    ('Необязательно (ADB уже показывает, что играет). На ТВ: YouTube → Настройки → «Связать с ТВ по коду».', "Optional (ADB already shows what's playing). On the TV: YouTube → Settings → “Link with TV code”."),
    ('Подключён: ', 'Connected: '),
    ('✓ Подключено: ', '✓ Connected: '),
    ('Bluetooth-пульт · ', 'Bluetooth remote · '),
    ('Виден ТВ 3 минуты. На ТВ: Настройки → Пульты и аксессуары → Добавить → «FlingPort Remote».', 'Visible to the TV for 3 minutes. On the TV: Settings → Remotes & Accessories → Pair → “FlingPort Remote”.'),
    ('Не нужен, если пульт связан.', 'Not needed when the remote is paired.'),
    ('Снимок экрана: подтвердите на ТВ «Разрешить отладку».', 'Screenshot: confirm “Allow debugging” on the TV.'),
    ("Для снимка экрана нужен ADB: «Подключение…» → шаг 3.", "Screenshots need ADB: “Connection…” → step 3."),
    ("Снимок экрана: ADB не подключён. «Подключение…» → шаг 3.", "Screenshot: ADB isn't connected. “Connection…” → step 3."),
    ('Снимок экрана не получился: ', 'The screenshot failed: '),
    ('Снимок экрана: ', 'Screenshot: '),
    ('нет данных', 'no data'),
    ("Снимок чёрный: видео защищено от записи. Меню ТВ снимаются нормально.", "The screenshot is black: the video is "
                                                                                                                       "copy-protected. The TV's menus capture fine."),
    ('ТВ', 'TV'),
]
EN_PHRASES += [   # the TV behind a box (fling_tvaudio), keys and permissions
    ('Громкость телевизора за приставкой', 'Volume of the TV behind the box'),
    ('Громкость самой приставки (её шаги). Обычно на максимуме, а громкость меняют на телевизоре.',
     "The box's own volume (its steps). Usually kept at the top; the volume is changed on the TV."),
    ("− / + меняют громкость приставки.", "− / + change the box's volume."),
    ('Выкл. — громкость приставки', "Off — the box's volume"),
    ('Выкл.', 'Off'),
    ('Текст не ушёл на ТВ: ', 'The text did not reach the TV: '),
    ('Авто', 'Auto'),
    ("Светлая", "Light"), ("Тёмная", "Dark"), ("Трансляция", "Casting"),
    ("Ключи…", "Keys…"),
    ('Громкость телевизора: ТВ Samsung не ответил по сети.', 'TV volume: the Samsung TV did not answer over the network.'),
    ('Громкость телевизора: ТВ не ответил по сети.', 'TV volume: the TV did not answer over the network.'),
    ("Для приставок Android TV, вставленных в телевизор.",
     "For Android TV boxes plugged into a TV."),
    ("Ползунок и − / + меняют громкость «%s».",
     "The slider and − / + change the volume of “%s”."),
    ("Samsung не принимает громкость по HDMI-CEC.",
     "A Samsung ignores volume over HDMI-CEC."),
    ("«%s»: только − / + и без звука, без ползунка.",
     "“%s”: − / + and mute only, no slider."),
    ('HDMI-CEC: − / + через приставку, без ползунка', 'HDMI-CEC: − / + through the box, no slider'),
    ("ТВ не найден. Добавьте его: нажмите на название ТВ внизу панели, затем «+».",
     "TV not found. Add it: click the TV's name at the bottom of the panel, then “+”."),
    ("Не управляется по сети — выберите HDMI-CEC.",
     "If it has no network control, choose HDMI-CEC."),
    ('HDMI-CEC на приставке не включился: нужен ADB («Подключение…»).',
     "HDMI-CEC didn't turn on on the box: it needs ADB (“Connection…”)."),
    ('HDMI-CEC — − / + передаёт приставка', 'HDMI-CEC — the box passes − / + on'),
    ("Звук идёт через «%s»: его громкость — по HDMI-CEC.",
     "The sound goes through “%s”: its volume is set over HDMI-CEC."),
    ("К приставке подключён «%s»: его громкость — по HDMI-CEC.",
     "“%s” is connected to the box: its volume is set over HDMI-CEC."),
]
EN_PHRASES += [   # guard
    ("Защита FlingPort (fling-guard.exe) не найдена или не запускается, поэтому FlingPort не запущен. "
     "Установите FlingPort заново со страницы релизов на GitHub и проверьте компьютер антивирусом.",
     "FlingPort's guard (fling-guard.exe) is missing or doesn't start, so FlingPort didn't start. "
     "Install FlingPort again from the releases page on GitHub and scan the computer for malware."),
    ("Защита FlingPort остановилась и не запускается снова, поэтому FlingPort закрывается. "
     "Перезапустите FlingPort; если это повторится, установите его заново со страницы релизов на GitHub.",
     "FlingPort's guard stopped and won't start again, so FlingPort is closing. "
     "Start FlingPort again; if it happens again, install it again from the releases page on GitHub."),
    ("Файлы FlingPort изменены после установки, поэтому FlingPort не запущен. "
     "Установите FlingPort заново со страницы релизов на GitHub и проверьте компьютер антивирусом.",
     "FlingPort's files were changed after installation, so FlingPort was not started. "
     "Install FlingPort again from the GitHub releases page and scan the computer for malware."),
]
EN_PHRASES += [   # updates (fling_update)
    ("Страница FlingPort на GitHub не открывается: обновлений пока не будет. Программа работает как раньше. "
     "Не скачивайте FlingPort с других сайтов.",
     "FlingPort's page on GitHub can't be found, so there are no updates for now. The program keeps working. "
     "Don't download FlingPort from other sites."),
    ("Новая версия FlingPort %s: Настройки → О программе.", "FlingPort %s is available — Settings → About."),
    ("Обновление FlingPort не скачалось: ", "The FlingPort update didn't download: "),
    ("Обновление до %s, FlingPort перезапустится.", "Updating to %s, FlingPort will restart."),
    ("Обновление до %s не установилось, работает прежняя версия. Повторить: Настройки → О программе.",
     "The update to %s wasn't installed, the version you had is running. Try again: Settings → About."),
    ("Установить", "Install"), ("Установить сейчас", "Install now"), ("Скачать", "Download"),
    ("Пропустить эту версию", "Skip this version"), ("пропущена", "skipped"), ("Что нового", "What's new"),
    ("Проверять обновления", "Check automatically"), ("Раз в день", "Once a day"),
    ("Автообновление", "Auto-update"),
    ("В фоне, с проверкой подписи; ставится при закрытой панели",
     "In the background, signature-checked; installs while the panel is closed"),
    ("Скачиваю и проверяю подпись…", "Downloading and checking the signature…"),
    ("Не получилось: ", "Didn't work: "),
    ("Версия %s готова. Установится, когда панель закрыта.", "Version %s is ready. It installs once the panel is closed."),
]
EN_PHRASES += [   # the report for the developer (fling_report)
    ("Отчёт для разработчика…", "Report for the developer…"),
    ("Отчёт для разработчика", "Report for the developer"),
    ("Отчёт не получился: ", "The report failed: "),
    ("Отчёт сохранён в «Загрузки»: %s. Приложите его к сообщению об ошибке на GitHub.",
     "The report is saved in Downloads: %s. Attach it to an issue on GitHub."),
]
EN_PHRASES += [   # plain-words errors
    ("ТВ не выбран. Нажмите «Найти ТВ».", "No TV selected. Click “Find a TV”."),
    ("Приложение не открылось. Подключите ADB: «Подключение…» → шаг 3.",
     "The app didn't open. Connect ADB: “Connection…” → step 3."),
    ("Пульт не связан. Нажмите «Подключить» и введите код с экрана ТВ.",
     "The remote isn't paired. Click “Connect” and enter the code from the TV screen."),
    ("ТВ забыл этот компьютер. Нажмите «Подключить» и введите код с экрана ТВ.",
     "The TV has forgotten this computer. Click “Connect” and enter the code from the TV screen."),
    ("Пульт не отвечает: ТВ выключен или в другой сети. FlingPort подключится сам.",
     "The remote isn't answering: the TV is off or on another network. FlingPort connects by itself."),
    ("Связь с ТВ прервалась. FlingPort переподключится сам.", "The connection to the TV dropped. FlingPort reconnects by itself."),
    ("ТВ не ответил. Попробуйте ещё раз.", "The TV didn't answer. Try again."),
    ("Пульт переподключается. Нажмите ещё раз через пару секунд.",
     "The remote is reconnecting. Press again in a couple of seconds."),
    ("Экран ТВ не открылся: ", "The TV screen didn't open: "),
    ("В буфере обмена нет ссылки.", "There's no link on the clipboard."),
    ("1. Откройте страницу chrome://extensions и включите «Режим разработчика» (справа вверху).",
     "1. Open the page chrome://extensions and turn on “Developer mode” (top right)."),
    ("Не удалось открыть. Откройте сами: ", "Couldn't open it. Open it yourself: "),
    ("Этот рабочий стол не даёт программам общих клавиш.", "This desktop gives programs no system-wide keys."),
    ("Назначьте их сами в настройках клавиатуры:", "Set them yourself in the keyboard settings:"),
    ("Команда ADB не сработала: ", "The ADB command failed: "), ("ТВ не ответил", "the TV didn't answer"),
]
EN_PHRASES += [   # the TV list by kind, and the switch suggestion
    ("На ТВ включена «Беспроводная отладка»: с ней ADB работает и после перезагрузки ТВ. "
     "Выключить её можно в настройках ТВ «Для разработчиков».",
     "“Wireless debugging” was turned on for the TV, so ADB keeps working after the TV restarts. "
     "You can turn it off in the TV's Developer options."),
    ("Android TV и Google TV", "Android TV and Google TV"), ("Повтор экрана (Miracast)", "Screen mirroring (Miracast)"),
    ("«{a}» не в сети — переключиться на «{b}»", "“{a}” is offline — switch to “{b}”"),
    # ADB, the simple way
    ("код из 6 цифр с экрана ТВ", "6-digit code from the TV screen"), ("Вручную: IP и порт…", "Manually: IP and port…"),
    ("Скрыть ручные поля", "Hide the manual fields"), ("сопряжения:", "pairing:"), ("порт", "port"),
    ("Обычно порты находятся сами. На ТВ: «Беспроводная отладка» → «IP-адрес и порт».",
     "Usually the ports are found by themselves. On the TV: “Wireless debugging” → “IP address & port”."),
    ("Сначала выберите ТВ выше или впишите IP.", "Choose a TV above first, or type its IP."),
    ("На экране ТВ отметьте «Всегда разрешать с этого компьютера» и нажмите «Разрешить». FlingPort подключится автоматически.",
     "On the TV screen, tick “Always allow from this computer” and press “Allow”. FlingPort connects automatically."),
    ("ТВ пока не пускает по ADB.", "The TV doesn't let ADB in yet."),
    ("Включите на ТВ отладку, FlingPort подключится:\n1. Настройки → Об устройстве → 7 раз нажмите «Сборка».\n2. Настройки → Для разработчиков → «Отладка по сети» (или «Отладка по USB»).\nНа Android 11+: «Беспроводная отладка» → «Подключить по коду», код с ТВ впишите здесь.",
     "Turn on debugging on the TV — FlingPort notices by itself:\n1. Settings → About → press “Build” 7 times.\n2. Settings → Developer options → “Network debugging” (or “USB debugging”).\nOn Android 11+: “Wireless debugging” → “Pair with pairing code” — the TV shows a code, type it here."),
    ("ТВ показывает код сопряжения.", "The TV shows a pairing code."),
    ("На экране ТВ открыто сопряжение — впишите 6 цифр с экрана и нажмите «Связать».",
     "The TV is showing a pairing code — type the 6 digits and press “Pair”."),
    ("Код сопряжения — 6 цифр с экрана ТВ.", "The pairing code is 6 digits from the TV screen."),
    ("Код на ТВ устарел. На ТВ: «Беспроводная отладка» → «Подключить по коду» — введите новый.",
     "The code on the TV has expired. On the TV: “Wireless debugging” → “Pair device with pairing code”, then "
     "enter the new one."),
    ("Ждём «Разрешить» на экране ТВ…", "Waiting for “Allow” on the TV…"),
    ("Код не подошёл. На ТВ: «Беспроводная отладка» → «Подключить по коду» — введите новый.",
     "The code didn't work. On the TV: “Wireless debugging” → “Pair device with pairing code”, then enter the new one."),
]

EN_PHRASES += [   # keyboard capture modes and the key guide
    ("Клавиатура — пульт · Esc — выход · F1 — справка", "Keyboard is the remote · Esc closes · F1 help"),
    ("Только клавиши пульта, прочие — у ПК", "Remote keys only, the rest stay with the PC"),
    ("Клавиатура — пульт · Esc — выход", "Keyboard is the remote · Esc closes"),
    ("Клавиатура — пульт", "Keyboard is the remote"),
    ("Только клавиши пульта", "Remote keys only"),
    ("Вся клавиатура", "The whole keyboard"), ("Только клавиши пульта", "Only the remote's keys"),
    ("Не захватывать клавиатуру", "Don't capture the keyboard"), ("Не захватывать", "Don't capture"),
    ("Какие клавиши что делают", "Which key does what"), ("Режим", "Mode"),
    ("«%s» не управляет ТВ · F1 — справка", "“%s” does nothing on the TV · F1 help"),
    ("Пока открыта панель, клавиатура управляет ТВ", "While the panel is open, the keyboard drives the TV"),
    ("Стрелки или W A S D — навигация · Enter или E — OK · Backspace или Q — назад · H — домой · Пробел — пауза · + / − — громкость · M — без звука · < > — перемотка · цифровой блок 8 2 4 6 5 — тоже стрелки и OK.",
     "Arrows or W A S D — move · Enter or E — OK · Backspace or Q — back · H — home · Space — pause · + / − — volume · M — mute · < > — seek · numpad 8 2 4 6 5 — arrows and OK too."),
    ("Esc закроет панель и вернёт клавиатуру компьютеру. Или выберите режим:",
     "Esc closes the panel and gives the keyboard back. Or choose a mode:"),
    ("Ввести текст", "Type text"), ("Понятно", "Got it"),
    ("Пока панель открыта, клавиатура управляет ТВ. F1 — список клавиш, Esc — закрыть.\n«Режим» — какие клавиши "
     "отдать ТВ.",
     "While the panel is open, the keyboard controls the TV. F1 lists the keys, Esc closes.\n“Mode”: which keys go "
     "to the TV."),
]
EN_PHRASES += [   # keyboard captured strip
    ("Клавиатура захвачена, Esc — выход", "Keyboard captured, Esc to exit"),
    ("Клавиатура свободна", "Keyboard is free"),
    ("Оформление", "Appearance"), ("Как в системе", "Match system"), ("частично", "partial"),
    ("Переведена часть текстов, остальное по-английски", "Translated in part; the rest is in English"), ("Тёмное", "Dark"),
    ("Светлое", "Light"), ("Цвет акцента", "Accent colour"), ("Системный", "System"),
    ("Синий", "Blue"), ("Фиолетовый", "Purple"), ("Зелёный", "Green"), ("Оранжевый", "Orange"),
    ("Отключить", "Disable"), ("Захватить", "Capture"),
    ("Настройки FlingPort", "FlingPort settings"), ("Настройки…", "Settings…"),
    ("О программе FlingPort", "About FlingPort"),
    ("Пока панель открыта, стрелки, Enter, Пробел, Backspace, Home и +/− управляют ТВ.\nEsc закрывает панель.\nЧтобы печатать в другой программе, нажмите «Отключить»: ТВ останется на кнопках панели. FlingPort запомнит выбор.",
     "While the panel is open, the arrows, Enter, Space, Backspace, Home and +/− control the TV.\n"
     "Esc closes the panel.\n"
     "To type in another app, press “Disable”: the TV stays on the panel's buttons. "
     "FlingPort remembers the choice."),
]
EN_PHRASES += [   # installing an APK on the TV
    ("Установить APK", "Install an APK"),
    ("Установить APK…", "Install APK…"),
    ("Приложения Android (*.apk);;Все файлы (*)", "Android apps (*.apk);;All files (*)"),
    ("Установка APK: ADB не установлен. «Подключение…» → «Установить ADB».",
     "APK install: ADB isn't installed. “Connection…” → “Install ADB”."),
    ("Установка APK: подтвердите на ТВ «Разрешить отладку».", "Installing an APK: confirm “Allow debugging” on the TV."),
    ("Для установки APK нужен ADB: «Подключение…» → шаг 3.",
     "Installing an APK needs ADB: “Connection…” → step 3."),
    ("Установка APK: ADB не подключён. «Подключение…» → шаг 3.", "APK install: ADB isn't connected. “Connection…” → step 3."),
    ("Установка APK: ТВ не ответил за 10 минут.", "Installing an APK: the TV didn't respond within 10 minutes."),
    ("Установка APK не удалась: ", "The APK didn't install: "),
    ("Установка APK: ", "Installing an APK: "),
    ("Устанавливаю на ТВ: ", "Installing on the TV: "),
    ("Установлено на ТВ: ", "Installed on the TV: "),
    ("на ТВ уже есть это приложение с другой подписью — удалите его на ТВ и попробуйте снова.",
     "the TV already has this app with a different signature — uninstall it on the TV and try again."),
    ("на ТВ уже стоит более новая версия.", "the TV already has a newer version."),
    ("этот APK собран для другого процессора — нужна версия для armeabi-v7a / arm64.",
     "this APK is built for another processor — get the armeabi-v7a / arm64 version."),
    ("этот APK требует более новый Android, чем на ТВ.", "this APK needs a newer Android than the TV has."),
    ("на ТВ не хватает места.", "the TV is out of space."),
    ("APK не подписан.", "the APK isn't signed."),
    ("файл повреждён или это не APK.", "the file is damaged or isn't an APK."),
    ("приложение состоит из нескольких APK — выберите их все сразу.",
     "the app comes in several APKs — select them all at once."),
    ("ТВ запретил установку — подтвердите её на экране ТВ.", "the TV blocked the install — allow it on the TV screen."),
    ("нет ответа", "no answer"),
]
EN_PHRASES += [   # Connect TV: the steps, their states and the ADB commands
    ("Идёт…", "Working…"), ("Ждёт вас", "Needs you"), ("Не вышло", "Failed"),
    ("Не сделано", "Not done"), ("Не нужно", "Not needed"),
    ("Всё подключено", "All connected"), ("Готово {0} из {1}", "{0} of {1} done"),
    ("1. Телевизор в сети", "1. TV on the network"), ("2. Пульт", "2. Remote"),
    ("3. Отладка (ADB): LIVE и что играет", "3. Debugging (ADB): LIVE and what's playing"),
    ("Ищу ТВ в сети… (до 10 с)", "Looking for TVs on the network… (up to 10 s)"),
    ("Открыть список…", "Open the list…"), ("Найти и выбрать…", "Find and choose…"),
    ("Или добавьте ТВ по IP. Адрес — на ТВ: Настройки → Сеть.",
     "Or add the TV by IP. The address is on the TV: Settings → Network."),
    ("Выбрать другой…", "Choose another…"), ("Выбрать из списка…", "Choose from the list…"),
    ("Найти", "Find"),
    ("FlingPort найдёт ТВ в вашей сети.", "FlingPort finds the TV on your network."),
    ("Ничего не нашлось.", "Nothing found."),
    ("Подключите компьютер и ТВ к одному роутеру.",
     "Connect the computer and the TV to the same router."),
    ("Включите ТВ.", "Turn the TV on."),
    ("Не находится — добавьте ТВ по IP: Настройки → Сеть на ТВ.",
     "Still nothing — add the TV by IP: Settings → Network on the TV."),
    ("Сначала выберите ТВ.", "Choose a TV first."),
    ("Miracast — только повтор экрана. Пульт и ADB не нужны.",
     "Miracast only mirrors the screen. No remote or ADB needed."),
    ("Samsung: кнопки, стрелки и ввод текста работают.",
     "Samsung: buttons, arrows and typing work."),
    ("ТВ спрашивает разрешение.", "The TV is asking for permission."),
    ("Нажмите «Разрешить» на экране ТВ пультом от телевизора.", "Press “Allow” on the TV screen with the TV's own remote."),
    ("ТВ не разрешил подключение.", "The TV refused the connection."),
    ("На ТВ: Настройки → Общие → Диспетчер внешних устройств → Диспетчер подключения устройств.",
     "On the TV: Settings → General → External Device Manager → Device Connection Manager."),
    ("Найдите Fling в списке и разрешите.", "Find Fling in the list and allow it."),
    ("Нажмите «Попробовать снова».", "Press “Try again”."),
    ("ТВ не отвечает — ползунок меняет громкость приставки",
     "The TV doesn't answer: the slider sets the box's volume"),
    (": пульт подключён.", ": the remote is connected."),
    ("Подтвердите на ТВ его пультом.", "Confirm on the TV with its own remote."),
    ("Kodi просит логин и пароль веб-сервера.", "Kodi asks for its web server login and password."),
    ("Они в Kodi: Настройки → Сервисы → Управление.",
     "They are in Kodi: Settings → Services → Control."),
    ("ТВ в сети, но пульт не подключился.", "The TV is online, but the remote didn't connect."),
    ("Нажмите «Попробовать снова» и выберите «Принять» на ТВ его пультом.",
     "Press “Try again” and choose “Accept” on the TV with its own remote."),
    ("На Roku: Settings → System → Advanced system settings → Control by mobile apps → Network access: Default.",
     "On the Roku: Settings → System → Advanced system settings → Control by mobile apps → Network access: Default."),
    ("На Philips: при включённом эфире наберите на пульте ТВ 5646877223 — так включается JointSpace.",
     "On the Philips: while watching TV, type 5646877223 on the TV remote — that turns JointSpace on."),
    ("На ТВ: Меню → Сеть → Настройки приложения TV Remote → TV Remote: Вкл.",
     "On the TV: Menu → Network → TV Remote App Settings → TV Remote: On."),
    ("В Kodi: Настройки → Сервисы → Управление → «Разрешить удалённое управление по HTTP».",
     "In Kodi: Settings → Services → Control → “Allow remote control via HTTP”."),
    ("На ТВ: Настройки → Общие → Диспетчер внешних устройств → Диспетчер подключения устройств: разрешите Fling.",
     "On the TV: Settings → General → External Device Manager → Device Connection Manager: allow Fling."),
    ("Проверяю код…", "Checking the code…"),
    ("Код на ТВ закрылся. Попробуйте ещё раз.", "The code on the TV has closed. Try again."),
    ("Введите код с экрана ТВ:", "Enter the code from the TV screen:"),
    ("Буквы A–F и цифры, в любой раскладке.", "Letters A–F and digits, in any keyboard layout."),
    ("Показать код заново", "Show the code again"),
    ("Проверьте, что ТВ включён и в одной сети с компьютером.", "Check that the TV is on and on the same network as this computer."),
    ("Нажмите «Попробовать снова» — на ТВ появится новый код.", "Press “Try again” — the TV shows a new code."),
    ("Стрелки, приложения и ввод текста с компьютера.",
     "Arrows, apps and typing from the computer."),
    ("Нажмите «Подключить» и введите код с экрана ТВ.",
     "Press “Connect” and enter the code from the TV screen."),
    ("У этого ТВ нет ADB, и он не нужен.",
     "This TV has no ADB and doesn't need it."),
    ("Установить ADB", "Install ADB"),
    ("На экране ТВ появился вопрос «Разрешить отладку по сети?».", "The TV screen asks “Allow network debugging?”."),
    ("Отметьте «Всегда разрешать с этого компьютера» и нажмите «Разрешить».",
     "Tick “Always allow from this computer” and press “Allow”."),
    ("FlingPort подключится сам.", "FlingPort connects by itself."),
    ("Проверить снова", "Check again"),
    ("Введите 6 цифр с экрана ТВ:",
     "Enter the 6 digits from the TV screen:"),
    ("Включите на ТВ отладку. FlingPort подключится сам.",
     "Turn on debugging on the TV. FlingPort connects by itself."),
    ("Настройки → Система → Об устройстве → 7 раз нажмите «Сборка».",
     "Settings → System → About → press “Build” 7 times."),
    ("Настройки → Система → Для разработчиков → включите «Отладка по USB» (или «Отладка по сети»).",
     "Settings → System → Developer options → turn on “USB debugging” (or “Network debugging”)."),
    ("Android 11+: «Беспроводная отладка» → «Подключить по коду». FlingPort попросит код.",
     "Android 11+: “Wireless debugging” → “Pair device with pairing code”. FlingPort asks for the code."),
    ("Fire TV: «My Fire TV» → «About» → 7 раз нажмите на имя, затем «Developer options» → «ADB debugging».",
     "Fire TV: “My Fire TV” → “About” → press the name 7 times, then “Developer options” → “ADB debugging”."),
    ("Открыть настройки на ТВ", "Open settings on the TV"),
    ("Связь пропала. FlingPort переподключится сам.",
     "The link dropped. FlingPort reconnects by itself."),
    ("Название и обложка того, что играет, LIVE и установка приложений.",
     "The title and artwork of what's playing, LIVE and app installs."),
    ("Сведения", "Info"), ("Переподключить", "Reconnect"),
    ("Для разработчиков", "Developer options"), ("Перезагрузить…", "Reboot…"),
    ("Открыл «Для разработчиков» на ТВ", "Opened “Developer options” on the TV"),
    ("Перезагрузить телевизор?", "Reboot the TV?"),
    ("Он выключится примерно на минуту, а то, что сейчас играет, остановится.",
     "It goes dark for about a minute, and whatever is playing stops."),
    ("Узнаю у ТВ…", "Asking the TV…"), ("ТВ не ответил на запрос сведений.", "The TV didn't answer the details request."),
    ("Модель", "Model"), ("Экран", "Screen"), ("Хранилище", "Storage"), ("Адрес", "Address"),
    ("свободно {free} из {total}", "{free} free of {total}"),
    # Optimise TV (fling_tvtweaks.py)
    ("FlingPort — оптимизация ТВ", "FlingPort — optimise TV"), ("Оптимизация…", "Optimise…"),
    ("Оптимизация ТВ", "Optimise TV"), ("Внимание", "Warning"),
    ("Все изменения вы вносите на свой риск. FlingPort и его авторы не несут ответственности "
     "за последствия любых ваших действий с телевизором, включая сбои в работе и потерю функций.",
     "You make all changes at your own risk. FlingPort and its authors accept no liability for the "
     "consequences of anything you do to your TV, including malfunctions and lost features."),
    ("FlingPort не проверялся на этом ТВ, возможны сбои. Любое изменение отменяет кнопка «Вернуть всё».",
     "FlingPort hasn't been tested on this TV; things may break. “Restore all” undoes any change."),
    ("FlingPort только отключает то, что вы выберете: ничего не удаляет и не стирает данные.",
     "FlingPort only disables what you choose: it uninstalls nothing and wipes no data."),
    ("Проверить", "Check"), ("Вернуть всё", "Restore all"), ("Отключить выбранное", "Disable selected"),
    ("Показать", "Show"),
    ("Безопасно", "Safe"), ("Осторожно", "Caution"), ("Для опытных", "Expert"),
    ("Реклама, промо, телеметрия и демо-режимы: то, чем вы пользуетесь, продолжит работать.",
     "Ads, promos, telemetry and demo modes: what you use keeps working."),
    ("Какая функция пропадёт, сказано в описании.",
     "Some feature goes away — the description says which."),
    ("Системные части, на которые опираются некоторые ТВ. Только если понимаете, что делаете.",
     "System parts some TVs rely on. Only if you know what you are doing."),
    ("Источник: ", "Source: "), ("отключено FlingPort", "disabled by FlingPort"), ("уже отключено", "already off"),
    ("Все", "Select all"), ("отключают на {n} ТВ", "disabled on {n} TVs"), ("Отключить снова", "Disable again"),
    ("ТВ включил обратно: {names}", "The TV turned back on: {names}"),
    ("нужно для входов HDMI", "needed for the HDMI inputs"), ("ТВ сразу включил обратно", "the TV turned it right back on"),
    ("изменено FlingPort", "changed by FlingPort"), ("уже 0,5", "already 0.5"),
    ("Анимации быстрее (×0,5)", "Faster animations (×0.5)"),
    ("Окна, переходы и анимации интерфейса в два раза короче. Сейчас: ",
     "Window, transition and UI animations take half as long. Now: "),
    (". Прежние значения FlingPort запомнит и вернёт кнопкой «Вернуть всё».",
     ". FlingPort keeps the old values and puts them back with “Restore all”."),
    ("ТВ не выбран. Нажмите «Найти ТВ» в панели.", "No TV selected. Click “Find a TV” in the panel."),
    ("ADB не подключён. Откройте «Подключение…» → шаг 3, затем нажмите «Проверить».",
     "ADB isn't connected. Open “Connection…” → step 3, then press “Check”."),
    ("Смотрю, что установлено на ТВ…", "Looking at what's installed on the TV…"),
    ("ТВ не ответил: ", "The TV didn't answer: "), ("Неизвестный ТВ", "Unknown TV"), ("Профили: ", "Profiles: "),
    ("Это Fire OS (Amazon), а не Google TV. Часть служб Amazon защищена и не отключится, а обновление "
     "Fire OS может включить отключённое обратно.",
     "This is Fire OS (Amazon), not Google TV. Some Amazon services are protected and won't disable, and a "
     "Fire OS update may turn disabled apps back on."),
    ("После обновления прошивки ТВ может включить приложения обратно — отключите их снова.",
     "After a firmware update the TV may turn apps back on — disable them again."),
    ("Найдено: {n}, включено: {on}. Отметьте, что отключить.",
     "Found: {n}, still on: {on}. Tick what to disable."),
    ("На этом ТВ нет приложений из списков FlingPort — чистить нечего.",
     "This TV has none of the apps on FlingPort's lists — nothing to clean up."),
    ("Ускорение интерфейса", "Faster interface"),
    ("Выбран другой телевизор — нажмите «Проверить».", "Another TV is chosen — press “Check”."),
    ("Ничего не выбрано.", "Nothing selected."), ("…и ещё {n}", "…and {n} more"),
    ("Отключить на «{tv}»: {n}?", "Disable on “{tv}”: {n}?"), ("ждёт…", "waiting…"),
    ("Отключаю {i} из {n}: {pkg}…", "Disabling {i} of {n}: {pkg}…"),
    ("✓ отключено", "✓ disabled"), ("✓ включено", "✓ enabled"), ("✗ не вышло", "✗ failed"),
    ("Отключено: {ok} из {n}.", "Disabled: {ok} of {n}."), ("Анимации: 0,5.", "Animations: 0.5."),
    ("Анимации: не вышло.", "Animations: failed."), ("Анимации: как было.", "Animations: as before."),
    ("Если что-то работает не так — нажмите «Вернуть всё».", "If something misbehaves, press “Restore all”."),
    ("Получилось не всё — подробности ниже.", "Not everything worked — see below."),
    ("Готово.", "Done."), ("FlingPort ничего не менял на этом ТВ.", "FlingPort hasn't changed anything on this TV."),
    ("Включить обратно всё, что FlingPort изменил на «{tv}» ({n})?",
     "Turn back on everything FlingPort changed on “{tv}” ({n})?"),
    ("Включаю {i} из {n}: {pkg}…", "Enabling {i} of {n}: {pkg}…"),
    ("Включено обратно: {ok} из {n}.", "Turned back on: {ok} of {n}."),
]
EN_PHRASES += fling_tools.EN_PHRASES   # the Tools window keeps its texts next to its code
EN_PHRASES += fling_catalog.EN_PHRASES
EN_PHRASES += M.PHRASES
EN_PHRASES += D.PHRASES
EN_PHRASES += TS.PHRASES
TRAY_PHRASES = [
    ("Включить или выключить ТВ", "Turn the TV on or off"), ("Продолжить", "Resume"),
    ("Как пользоваться…", "How to use…"),
]
EN_PHRASES += GW.PHRASES + TRAY_PHRASES + KA.PHRASES + AG.PHRASES
EN_PHRASES += KUI.PHRASES + FW.PHRASES + WFA.PHRASES + KQ.PHRASES + AUI.PHRASES
EN_PHRASES += SV.PHRASES + YD.EN_PHRASES + CF.PHRASES + fling_linkcheck.PHRASES
_known_phrases = {ru for ru, _ in EN_PHRASES}
EN_PHRASES += [p for p in fling_welcome.PHRASES if p[0] not in _known_phrases]
del _known_phrases
EN_PHRASES.sort(key=lambda kv: -len(kv[0]))
EN_REGEX = [(re.compile(r"(\d+) с\b"), r"\1s"),
            (re.compile(r"Приставка: (\d+) из (\d+) — звук тише"), r"The box: \1 of \2, so it is quieter"),
            # the connection notice is the device's name alone; "» на связи" is a phrase and is English by now
            (re.compile(r"^«(.+)” (is reachable|is not responding)$"), r"“\1” \2")]
R.bind(sys.modules[__name__])     # fling_remote reuses the helpers below and adds its phrases
LY.bind(sys.modules[__name__])    # the panel layout the person picks (fling_layout)
TVI.bind(sys.modules[__name__])
PIN.bind(sys.modules[__name__])
VK.bind(sys.modules[__name__])
SIDE.bind(sys.modules[__name__])
DK.bind(sys.modules[__name__])
TAPPS.bind(sys.modules[__name__])
NT.bind(sys.modules[__name__])
MINI.bind(sys.modules[__name__])
EXTGATE.bind(sys.modules[__name__])
ST.bind(sys.modules[__name__])
WG.bind(sys.modules[__name__])
WD.bind(sys.modules[__name__])
def lang() -> str:
    return fling_langs.resolve(load_conf().get("lang", "auto"))


LANG = lang()


def is_russian() -> bool:
    return LANG == "ru"


_TR: dict = {}       # text → translated; dropped when phrases / lang change
# Letters Russian does not have: a Ukrainian phrase inside a larger text (a guide line in its
# <div>, two phrases joined) is no Russian source. A name in quotes is someone's own text.
_UKRAINIAN = re.compile("[іїєґІЇЄҐ]")
_QUOTED = re.compile(r"«[^»]*»|“[^”]*”")


def _to_en(text: str) -> str:
    if text.isascii():               # no Russian in it: half of what is set is English already
        return text
    # the longest come first (every module that adds phrases sorts them so): those longer than the
    # text cannot be in it
    for ru, en in EN_PHRASES[bisect.bisect_left(EN_PHRASES, -len(text), key=lambda kv: -len(kv[0])):]:
        if ru in text:
            text = text.replace(ru, en)
    for rx, rep in EN_REGEX:
        text = rx.sub(rep, text)
    return text


def tr(text):
    if not isinstance(text, str) or not text or LANG == "ru":
        return text
    n = (len(EN_PHRASES), len(EN_REGEX), LANG)
    if _TR.get(None) != n or len(_TR) > 4000:
        _TR.clear()
        _TR[None] = n
    hit = _TR.get(text)
    if hit is not None:
        return hit
    src = text
    text = text.replace(SMALL.BREAK, "") if LANG == "th" else text      # translated a moment ago
    en = _to_en(text)
    if LANG == "en":
        out = en
    elif fling_i18n_packs is not None:
        packed = fling_i18n_packs.translate_ui(LANG, en)
        if packed is None and en != text and (fling_i18n_packs.is_packed(LANG, text) or (
                LANG == "uk" and _UKRAINIAN.search(_QUOTED.sub("", text)))):
            packed = text                # translated a moment ago: not through the Russian phrases again
        out = packed if packed is not None else en
    else:
        out = en
    if LANG == "th":
        out = SMALL.soft_thai(out)
    _TR[src] = out
    return out


def trf(template: str, **values) -> str:
    """A line with names or numbers in it, translated as one phrase: trf("Подождать {n} с", n=5).
    The values go in after the translation and stay as they are, and so does the finished line
    when a label's setter hands it to tr() once more."""
    text = re.sub(r"\{(\w+)\}", lambda m: str(values[m[1]]) if m[1] in values else m[0], tr(template))
    if LANG != "ru":
        _TR[text] = text
    return text


def tr_join(*parts: str) -> str:
    """Phrases that stand in one label, each translated by itself: the packs don't know them as one."""
    text = "".join(map(tr, parts))
    if LANG != "ru":
        _TR[text] = text
    return text


def lang_partial(code) -> bool:
    """Is the interface in this language translated only in part ("auto": the system's language)?
    Counted from the pack against every English text, not kept as a list."""
    if code == "auto":
        code = fling_langs.system_code()
    if code in fling_langs.WHOLE:
        return False
    n = len(EN_PHRASES)
    if _COVER.get(None) != n:
        _COVER.clear()
        _COVER[None] = n
        _COVER["full"] = {en for _, en in EN_PHRASES} | _guide_lines()
    if code not in _COVER:
        pack = fling_i18n_packs.look(code) if fling_i18n_packs is not None else {}
        _COVER[code] = fling_langs.partial(code, pack, _COVER["full"])
    return _COVER[code]


def _guide_lines() -> set:
    """The guide's English lines: a pack with the buttons but without the guide is not whole."""
    try:
        import fling_help
        return {line for t in fling_help.topics("en", P.IS_WIN) for _n, line in t["lines"] if line.strip()}
    except Exception:
        return set()


def lang_mark(code) -> str:
    """The quiet word beside a language in a list, in the interface's language; "" for a whole one.
    Only shown: never a part of the name or of what is saved."""
    return tr(fling_langs.MARK) if lang_partial(code) else ""


_COVER: dict = {}


_LABEL_SET = QLabel.setText          # the setter as Qt has it: someone else's text is not translated


def set_tip_verbatim(w, text):
    """A tooltip with a name in it, translated already where it is the program's own."""
    _SET_TIP(w, text)


def set_verbatim(lbl, text):
    """A page's or a video's title on a label: as it is, never through tr() (in English a Russian
    title lost words to the interface's phrases: "Название" became "Name" inside it)."""
    _LABEL_SET(lbl, text)


def install_translation():
    """Route every user-visible Qt string setter through tr()."""
    if is_russian():
        return
    from PyQt6.QtWidgets import QAbstractButton
    def wrap(cls, name):
        orig = getattr(cls, name)
        def f(self, *a):
            a = list(a)
            for i, v in enumerate(a):
                if isinstance(v, str):
                    a[i] = tr(v)
                    break
            return orig(self, *a)
        setattr(cls, name, f)
    for cls, name in ((QLabel, "setText"), (QAbstractButton, "setText"), (QLineEdit, "setPlaceholderText"),
                      (QWidget, "setToolTip"), (QMenu, "addAction"), (QMenu, "addMenu"),
                      (QSystemTrayIcon, "setToolTip"), (QAction, "setText")):
        wrap(cls, name)


# ---------------------------------------------------------------- helpers

def notify_send(msg):
    P.notify(NT.Note(tr(msg), getattr(msg, "kind", "info"), getattr(msg, "page", None)))


def cover_url(st: dict) -> str | None:
    """Where the cover of what plays is: the one the TV names, or YouTube's own for its video id."""
    cid = st.get("content_id") or ""
    return st.get("image") or (f"https://img.youtube.com/vi/{cid}/hqdefault.jpg"
                               if re.fullmatch(r"[\w-]{11}", cid) else None)


def track_notice(st: dict, tv_app: str | None, tv_name: str) -> tuple:
    """The "another video plays" notice: (title, text, picture). On top the video's name; under it
    whose it is, the app and the TV it plays on. The picture is what plays, not FlingPort's mark:
    the video's cover when the panel has it loaded (cut square), else the playing app's icon as the
    TV gave it for the tiles (YouTube's for YouTube), else None: FlingPort's own."""
    title = (st.get("title") or "").strip()
    bits = []
    for b in (st.get("subtitle"), app_name(tv_app) if tv_app else st.get("app"), tv_name):
        b = (b or "").strip()
        if b and b != title and b not in bits:
            bits.append(b)
    pic = Artwork.cache.get(cover_url(st) or "")
    if pic is not None and not pic.isNull():
        side = min(pic.width(), pic.height())
        pic = pic.copy((pic.width() - side) // 2, (pic.height() - side) // 2, side, side)
    else:
        import fling_tvicons
        pic = fling_tvicons.icon_file(tv_app)
    return title, " · ".join(bits) or tr("Сейчас на ТВ"), pic

login_enabled = P.login_enabled
toggle_login = P.toggle_login

# ---------------------------------------------------------------- theme

# Themes, accent colours and "as the system" live in fling_themes; the Settings window
# (themes with a live preview, About) in fling_settings.
import fling_nowcard as NC
import fling_themes
NC.F = ACCESS.F = WFA.F = KQ.F = OFF.F = AUI.F = sys.modules[__name__]
import fling_explorer as EXPLORER    # Windows: the line in Explorer's menu
import fling_smtc as SMTC            # Windows: the TV in the system's media controls
EXPLORER.bind(sys.modules[__name__])
SMTC.bind(sys.modules[__name__])
ACCENTS = fling_themes.ACCENTS

def system_dark(app) -> bool:
    """The system's own light/dark choice (before FlingPort overrides anything)."""
    try:
        cs = app.styleHints().colorScheme()
        if cs == Qt.ColorScheme.Dark:
            return True
        if cs == Qt.ColorScheme.Light:
            return False
    except Exception:
        pass
    said = LX.portal_dark() if P.IS_LINUX else None
    return said if said is not None else app.palette().window().color().lightness() < 128


def system_accent() -> QColor | None:
    """Windows: the accent colour from Personalisation → Colours; elsewhere the palette's."""
    if P.IS_WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM") as k:
                v = int(winreg.QueryValueEx(k, "AccentColor")[0]) & 0xFFFFFFFF   # 0xAABBGGRR
            return QColor(v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF)
        except Exception:
            return None
    c = QApplication.palette().highlight().color()
    return c if c.isValid() else None


def apply_color_scheme(app, conf: dict) -> None:
    """The theme chosen in FlingPort: make Qt's own widgets (menus, fields, dialogs) match."""
    dark = fling_themes.scheme_dark(conf)
    try:
        app.styleHints().setColorScheme({True: Qt.ColorScheme.Dark, False: Qt.ColorScheme.Light}
                                        .get(dark, Qt.ColorScheme.Unknown))
    except Exception:
        if P.IS_LINUX:                             # Qt before 6.8 can't be asked: its palette instead
            want = system_dark(app) if dark is None else dark
            if want != (app.palette().window().color().lightness() < 128):
                app.setPalette(LX.qt_palette(want, app.palette().highlight().color()))   # the accent stays the system's


class Theme:
    def __init__(self, app, conf: dict | None = None):
        conf = load_conf() if conf is None else conf
        sys_dark = system_dark(app) if P.IS_LINUX else app.palette().window().color().lightness() < 128
        r = fling_themes.resolve(conf, sys_dark,
                                 system_accent() if conf.get("accent", "auto") == "auto" else None)
        self.id = r["id"]
        self.icon_set = conf.get("icon_set") if isinstance(conf.get("icon_set"), str) else "fling"
        self.icon_accent = (system_accent() if self.icon_set == "system" else None) or r["accent"]
        self.dark, self.bg, self.fg, self.accent = r["dark"], r["bg"], r["fg"], r["accent"]
        # tonal roles from the accent (fling_themes.tonal): keys, chips, sliders like on the phone
        for k, v in fling_themes.tonal(self.accent.name(), self.bg.name(), self.dark).items():
            setattr(self, k, QColor(v))
        # green / orange / red say something in words, so they read on a card of this theme (the bright
        # ones are 2–3 : 1 on a light panel); *_dot are the bright ones, for a status dot and a fill
        for k, d, l in (("green", "#30d158", "#28c840"), ("orange", "#ff9f0a", "#e08600"), ("red", "#ff453a", "#ff3b30")):
            setattr(self, k + "_dot", QColor(d if self.dark else l))
            setattr(self, k, QColor(fling_themes.legible(d if self.dark else l, self.surface1.name())))
        self.red_fill = self.red_dot if self.dark else self.red      # under white letters: the darker of the two
        # a colourless accent (graphite) is near-white on a dark theme: a mark on it is dark, not white,
        # and a link has no colour to be told by, so it is underlined
        self.mono = fling_themes.is_mono(self.accent)
        self.on_accent = QColor(self.on_primary) if self.mono and self.dark else QColor("white")
        self.link_css = "text-decoration:underline;" if self.mono else ""
        # a red or pink accent paints every key reddish: the power key then has to be the solid one
        self.reddish = fling_themes.is_reddish(self.accent)
        lk = LY.look(conf)
        self.key_style, self.key_shape = lk["keys_style"], lk["keys_shape"]

    def fg_a(self, a):
        c = QColor(self.fg); c.setAlphaF(a); return c

    def acc_a(self, a):
        c = QColor(self.accent); c.setAlphaF(a); return c

    @staticmethod
    def css(c: QColor) -> str:
        return f"rgba({c.red()},{c.green()},{c.blue()},{c.alphaF():.3f})"

    @staticmethod
    def mix(a: QColor, b: QColor, t: float) -> QColor:
        """a with t of b over it (a state layer: hover = 8 % of the text colour)."""
        return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                      round(a.blue() + (b.blue() - a.blue()) * t))


def tonal_css(radius=5, pad="", sel="QPushButton", accent=False) -> str:
    """A tonal key as a style sheet: the accent's soft tone, the accent itself while pressed."""
    key = (radius, pad, sel, accent)
    css = _TONAL_CSS.get(key)
    if css is None:
        c = Theme.css
        bg, fg = (T.primary_container, T.on_primary_container) if accent else (T.tonal, T.on_tonal)
        hv = Theme.mix(bg, fg, 0.10) if accent else T.tonal_hover
        dis = QColor(fg); dis.setAlphaF(0.4)
        css = _TONAL_CSS[key] = (
            f"{sel}{{border:none;border-radius:{radius}px;{pad}background:{c(bg)};color:{c(fg)}}}"
            f"{sel}:hover{{background:{c(hv)}}}"
            f"{sel}:pressed{{background:{c(T.primary)};color:{c(T.on_primary)}}}"
            f"{sel}:disabled{{color:{c(dis)}}}")
    return css


_TONAL_CSS: dict = {}

# One look for every window: page margins, heading, buttons, fields, cards.
PAGE_MARGINS = (22, 18, 22, 18)
PAGE_SPACING = 10
H1_PX = 18
BTN_H = 28
BTN_R = 8
CARD_R = 12
PANEL_R = 14                           # the panel and its second window
EDGE_KEY = 12                          # the panel's side edge: keys, switches, strips and separators
EDGE_TEXT = 14                         # …and words, icons and sliders, 2 px in
SEG_H = 28                             # every segmented control: groove height, radii
SEG_R = 8
SEG_PILL_R = 6
ICON_GAP = 5                           # a button's icon and its word

def soon(widget, ms: int, fn) -> None:
    """fn() after `ms`, unless `widget` is gone by then: its window may have been closed meanwhile."""
    QTimer.singleShot(ms, lambda: None if sip.isdeleted(widget) else fn())


# One motion for every widget: short, eased out, and none when it is off (fling_motion).
# ANIM_MS: a widget (a pill, a fade, a knob); WINDOW_MS: a window that grows, shrinks or slides
# (the panel ↔ LIVE / the pinned remote, a window in the panel's place) — in and out alike.
ANIM_MS = 160
WINDOW_MS = 200
EASE = QEasingCurve.Type.OutCubic
motion = MO.on                         # () -> bool, asked at each movement: never keep the answer


class Tween(QVariantAnimation):
    """One eased float; `to()` heads from wherever it is now. With motion off it is there at once
    and `finished` never comes: what must happen at the end has to check `running()`."""
    def __init__(self, owner, step, v=0.0, ms=ANIM_MS):
        super().__init__(owner)
        self.v, self.ms, self._step = float(v), ms, step
        self.setEasingCurve(EASE)
        self.valueChanged.connect(self._on)

    def _on(self, x):
        self.v = float(x)
        self._step(self.v)

    def to(self, b, ms=None, now=False):
        b = float(b)
        if (not now and self.running() and motion() and abs(float(self.endValue()) - b) < 1e-3
                and self.v == float(self.currentValue())):
            # already on its way there (a sync that repeats the same value): a restart would
            # begin the ease-out again from here, and the motion would stall and lurch
            return
        self.stop()
        if now or not motion() or abs(self.v - b) < 1e-3:
            self.v = b
            self._step(b)
            return
        self.setDuration(ms or self.ms)
        self.setStartValue(self.v); self.setEndValue(b)
        self.start()

    def running(self) -> bool:
        return self.state() == QVariantAnimation.State.Running


_FADES: set = set()      # what ends the fades under way: a window collected in the middle of its fade took
                         # its functions along while Qt still called them (a crash with PyQt 6.6, Ubuntu 24.04)


def fade_in(w, ms=ANIM_MS):
    """The widget's contents fade in where they already stand: no size change, no wait for input."""
    if not motion() or w.graphicsEffect() is not None:
        return
    fx = QGraphicsOpacityEffect(w)
    fx.setOpacity(0.0)
    w.setGraphicsEffect(fx)

    def step(v):
        try:
            fx.setOpacity(v)
        except RuntimeError:
            pass

    def end():
        _FADES.discard(end)
        w._fade_end = None
        if w.graphicsEffect() is fx:
            w.setGraphicsEffect(None)
    t = Tween(w, step, 0.0, ms)
    t.finished.connect(end)
    t.finished.connect(t.deleteLater)
    _FADES.add(end)

    def cancel():
        t.stop()
        end()
        t.deleteLater()
    w._fade_end = cancel
    t.to(1.0)
    if not t.running():                          # switched off this very moment
        cancel()


def turn_page(stack, page) -> None:
    """A window's page (Settings, the guide, Tools) changes as the remote's modes do: the new one
    fades in where it stands. The page left mid-fade is finished at once; nothing moves, no key waits."""
    old = stack.currentWidget()
    if old is page:
        return
    stack.setCurrentWidget(page)
    if old is not None and getattr(old, "_fade_end", None):
        old._fade_end()
    if not stack.isVisible() or _has_fx(page) or any(a.graphicsEffect() is not None for a in _ancestors(page)):
        return
    native = Qt.WidgetAttribute.WA_NativeWindow          # a web view or a video: an effect cannot paint it
    if not any(c.testAttribute(native) for c in page.findChildren(QWidget)):
        fade_in(page)


def _has_fx(w) -> bool:
    if w.graphicsEffect() is not None:
        return True
    return any(c.graphicsEffect() is not None for c in w.findChildren(QWidget))


class FadeOnShow(QObject):
    """Blocks that appear while `gate()` holds fade in; the outermost one only (no nested effects)."""
    def __init__(self, owner, widgets, gate):
        super().__init__(owner)
        self.gate, self._new = gate, []
        self.ws = set()
        for w in widgets:
            if w is not None:
                self.ws.add(w)
                w.installEventFilter(self)

    def eventFilter(self, o, e):
        t = e.type()
        if t == QEvent.Type.Show and o in self.ws and self.gate():
            if not self._new:
                QTimer.singleShot(0, self._flush)       # queued ahead of the low-priority repaint
            self._new.append(o)
        elif t == QEvent.Type.Hide and getattr(o, "_fade_end", None):
            o._fade_end()
        return False

    def _flush(self):
        new, self._new = self._new, []
        for w in new:
            if not w.isVisible() or any(a in new for a in _ancestors(w)):
                continue
            if _has_fx(w) or any(a.graphicsEffect() is not None for a in _ancestors(w)):
                continue
            fade_in(w)


def _ancestors(w):
    p = w.parentWidget()
    while p is not None:
        yield p
        p = p.parentWidget()


class Tint(QObject):
    """Hover and press of a painted widget as two eased amounts; the tweens are made on first touch."""
    def __init__(self, w):
        super().__init__(w)
        self.w, self._tw = w, None
        w.installEventFilter(self)

    def _tweens(self):
        if self._tw is None:
            up = lambda _: self.w.update()
            self._tw = (Tween(self, up, ms=120), Tween(self, up, ms=180))
        return self._tw

    @property
    def hov(self):
        return self._tw[0].v if self._tw else 0.0

    @property
    def prs(self):
        return self._tw[1].v if self._tw else 0.0

    def press(self, down):
        self._tweens()[1].to(1.0 if down else 0.0, now=down)

    def eventFilter(self, o, e):
        t = e.type()
        if t == QEvent.Type.Enter:
            self._tweens()[0].to(1.0)
        elif t == QEvent.Type.Leave:
            self._tweens()[0].to(0.0)
        elif t == QEvent.Type.MouseButtonPress and e.button() == Qt.MouseButton.LeftButton:
            self.press(True)
        elif t == QEvent.Type.MouseButtonRelease and e.button() == Qt.MouseButton.LeftButton:
            self.press(False)
        return False

    def colors(self, bg, fg, hover_bg, enabled=True):
        """(background, text): the rest colours moved towards hover, then towards pressed."""
        if self.hov > 0 and enabled:
            bg = Theme.mix(bg, hover_bg, self.hov)
        if self.prs > 0:
            bg, fg = Theme.mix(bg, T.primary, self.prs), Theme.mix(fg, T.on_primary, self.prs)
        return bg, fg


class Wash(Tint):
    """Eased hover and press for a flat, see-through button that a style sheet (or its own
    paintEvent) draws: the wash is painted under it, at the start of the button's own paint
    event. The style sheet keeps the geometry and the text colour, and loses its `:hover`
    background — that one switched in a single frame beside keys that fade."""
    def __init__(self, w, color, radius, inset=0, when=None):
        super().__init__(w)
        self.color, self.radius, self.inset, self.when = color, radius, inset, when

    def eventFilter(self, o, e):
        if e.type() == QEvent.Type.Paint and (self.hov > 0 or self.prs > 0) and o.isEnabled() \
                and (self.when is None or self.when()):
            c = QColor(self.color() if callable(self.color) else self.color)
            c.setAlphaF(min(1.0, c.alphaF() * (self.hov + 0.6 * self.prs)))
            p = QPainter(o)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(o.rect()).adjusted(self.inset, 0, -self.inset, 0), self.radius, self.radius)
            p.end()
        return super().eventFilter(o, e)


class TonalButton(QPushButton):
    """A tonal key with a word on it (pills, chips, the small buttons): the accent's soft tone,
    the accent itself while pressed — the look of `tonal_css`, but drawn here so that hover and
    press are eased like the round keys'. The style sheet only gives the geometry (padding).
    Once a caller sets a style sheet of its own, that draws."""
    def __init__(self, radius=6, pad="", accent=False):
        super().__init__()
        self._r, self._pad, self.accent = radius, pad, accent
        self._tint = Tint(self)                    # with motion off it jumps: the switch works at once
        self._own = False
        self._css()

    def _css(self):
        QPushButton.setStyleSheet(
            self, f"QPushButton{{border:none;border-radius:{self._r}px;{self._pad}background:transparent}}")
        self._own = True

    def set_pad(self, pad: str):
        if pad != self._pad:
            self._pad = pad
            if self._own:
                self._css()

    def setStyleSheet(self, css):
        self._own = False                          # a look of the caller's own (the red microphone)
        super().setStyleSheet(css)

    def set_accent(self, a: bool):
        if a != self.accent or not self._own:
            self.accent = a
            self._css()
            self.update()

    def paintEvent(self, e):
        if not self._own:
            return super().paintEvent(e)
        if self.isDown():
            bg, fg = T.primary, T.on_primary
        else:
            bg, fg = (T.primary_container, T.on_primary_container) if self.accent else (T.tonal, T.on_tonal)
            bg, fg = self._tint.colors(bg, fg, Theme.mix(bg, fg, 0.10) if self.accent else T.tonal_hover,
                                       self.isEnabled())
        if not self.isEnabled():
            fg = QColor(fg); fg.setAlphaF(0.4)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(self.rect()), self._r, self._r)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        opt.palette.setColor(QPalette.ColorRole.ButtonText, fg)
        self.style().drawControl(QStyle.ControlElement.CE_PushButton, opt, p, self)
        p.end()


class SlidePill(QWidget):
    """The selected segment's background; it slides to the next selected one."""
    def __init__(self, box, color, radius):
        super().__init__(box)
        self.color, self.radius = color, radius
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._a, self._b = QRectF(), None
        self.tw = Tween(self, self._place)
        self.lower()

    def go(self, btn, now=False):
        if btn is self._b and not now:
            return                     # already there, or on its way: a repeated select must not restart the slide
        old, self._b = self._b, btn
        if old is not None:
            old.removeEventFilter(self)
        btn.installEventFilter(self)
        self._a = QRectF(self.geometry()) if old is not None else QRectF(btn.geometry())
        self.tw.stop()
        self.tw.v = 0.0
        self.tw.to(1.0, now=now or old is None or not self.isVisible())

    def _place(self, v):
        a, b = self._a, QRectF(self._b.geometry())
        lerp = lambda x, y: x + (y - x) * v
        self.setGeometry(QRectF(lerp(a.x(), b.x()), lerp(a.y(), b.y()),
                                lerp(a.width(), b.width()), lerp(a.height(), b.height())).toRect())

    def eventFilter(self, o, e):
        if o is self._b and e.type() in (QEvent.Type.Move, QEvent.Type.Resize):
            if self.tw.state() != QVariantAnimation.State.Running:
                self._a = QRectF(o.geometry())
            self._place(self.tw.v)
        return False

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.color)
        p.drawRoundedRect(QRectF(self.rect()), self.radius, self.radius)


def primary_css(radius=BTN_R, pad="padding:0 16px;") -> str:
    c = Theme.css
    dis_fg = QColor(T.fg); dis_fg.setAlphaF(0.38)
    return (f"QPushButton{{border:none;border-radius:{radius}px;{pad}background:{c(T.primary)};color:{c(T.on_primary)}}}"
            f"QPushButton:hover{{background:{c(Theme.mix(T.primary, T.on_primary, 0.08))}}}"
            f"QPushButton:pressed{{background:{c(Theme.mix(T.primary, T.on_primary, 0.16))}}}"
            f"QPushButton:disabled{{background:{c(T.fg_a(0.10))};color:{c(dis_fg)}}}")


def secondary_css(radius=BTN_R, pad="padding:0 14px;") -> str:
    return tonal_css(radius, pad)


def outline_css(radius=BTN_R, pad="padding:0 14px;", sel="QPushButton", color=None, extra="") -> str:
    """A quiet button with an edge (beside a primary one, a grid of tools, a choice of modes): the
    outline key's look, with every state; checked = chosen. `color`: its text (red for a risky one)."""
    c = Theme.css
    fg = color or T.fg
    return (f"{sel}{{border:1px solid {c(T.fg_a(0.15))};border-radius:{radius}px;{pad}"
            f"background:{c(T.fg_a(0.04))};"
            f"color:{c(fg)};{extra}}}"
            f"{sel}:hover{{background:{c(T.acc_a(0.14))};border-color:{c(T.acc_a(0.45))}}}"
            f"{sel}:pressed{{background:{c(T.primary_container)};color:{c(T.on_primary_container)};"
            f"border-color:{c(T.primary_container)}}}"
            f"{sel}:checked{{background:{c(T.primary)};color:{c(T.on_primary)};border-color:{c(T.primary)}}}"
            f"{sel}:disabled{{color:{c(T.fg_a(0.38))};border-color:{c(T.fg_a(0.12))}}}")


def confirm_first() -> bool:
    """The confirming button before Cancel (Windows, KDE) or after it (GNOME, macOS): the order
    QDialogButtonBox and QMessageBox use on this system."""
    from PyQt6.QtWidgets import QDialogButtonBox
    L = QDialogButtonBox.ButtonLayout
    return QApplication.style().styleHint(QStyle.StyleHint.SH_DialogButtonLayout) in (
        L.WinLayout.value, L.KdeLayout.value)


def add_confirm(row, ok, cancel):
    """A hand-made row's confirming button and Cancel, in the system's order."""
    for b in (ok, cancel) if confirm_first() else (cancel, ok):
        row.addWidget(b)


def ask(parent, text, action, info="", risky=True, title="FlingPort") -> bool:
    """A question whose button names the action; Cancel is the default."""
    from PyQt6.QtWidgets import QMessageBox
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(title)
    box.setText(text)
    if info:
        box.setInformativeText(info)
    R_ = QMessageBox.ButtonRole
    go = box.addButton(tr(action), R_.DestructiveRole if risky else R_.AcceptRole)
    cancel = box.addButton(tr("Отмена"), R_.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    return box.clickedButton() is go


def field_css(radius=BTN_R, sel="QLineEdit", pad="0 8px") -> str:
    """A field to type in; `sel` / `pad` for one of several lines (QPlainTextEdit, a few px all round)."""
    c = Theme.css
    return (f"{sel}{{border:1px solid {c(T.outline)};border-radius:{radius}px;padding:{pad};"
            f"background:{c(T.surface1)};color:{c(T.fg)};selection-background-color:{c(T.primary_container)};"
            f"selection-color:{c(T.on_primary_container)}}}"
            f"{sel}:focus{{border:1px solid {c(T.accent)}}}")


def card_css(name: str, radius=CARD_R) -> str:
    return f"QFrame#{name}{{background:{Theme.css(T.surface1)};border-radius:{radius}px}}"


def h1(text: str, wrap: bool = False):
    return label(text, H1_PX, weight=QFont.Weight.Bold, wrap=wrap)


def window_base(w, title: str | None = None):
    """Window background in the theme's colour and the FlingPort icon."""
    if title:
        w.setWindowTitle(title)
    w.setWindowIcon(tray_icon())
    pal = w.palette(); pal.setColor(w.backgroundRole(), T.bg); w.setPalette(pal)
    w.setAutoFillBackground(True)


def app_css() -> str:
    """App-wide: scroll bars, menus, tooltips, scroll-area viewports."""
    c = Theme.css
    return (
        "QScrollArea{background:transparent;border:none}"
        "QScrollArea>QWidget#qt_scrollarea_viewport{background:transparent}"
        "QScrollArea>QWidget#qt_scrollarea_viewport>QWidget{background:transparent}"
        "QScrollBar:vertical{background:transparent;width:10px;margin:2px 2px 2px 0}"
        "QScrollBar:horizontal{background:transparent;height:10px;margin:0 2px 2px 2px}"
        f"QScrollBar::handle{{background:{c(T.fg_a(0.22))};border-radius:3px;min-height:28px;min-width:28px}}"
        f"QScrollBar::handle:hover{{background:{c(T.fg_a(0.38))}}}"
        "QScrollBar::add-line,QScrollBar::sub-line,QScrollBar::add-page,QScrollBar::sub-page"
        "{background:none;width:0;height:0}"
        f"QMenu{{background:{c(T.surface2)};color:{c(T.fg)};border:1px solid {c(T.outline)};"
        "border-radius:8px;padding:4px}"
        "QMenu{menu-scrollable:1}"               # too long for the screen: it scrolls, not a second column past its edge
        "QMenu::item{padding:8px 20px 8px 12px;border-radius:6px}"
        "QMenu::icon{left:7px}"
        f"QMenu::item:selected{{background:{c(T.primary_container)};color:{c(T.on_primary_container)}}}"
        f"QMenu::item:disabled{{color:{c(T.fg_a(0.4))}}}"
        f"QMenu::separator{{height:1px;background:{c(T.fg_a(0.1))};margin:4px 6px}}"
        f"QToolTip{{background:{c(T.surface2)};color:{c(T.fg)};border:1px solid {c(T.outline)};"
        "border-radius:6px;padding:4px 7px}"
        # Qt's own question and input boxes: the theme's background and ink, like every other window
        f"QMessageBox,QInputDialog{{background:{c(T.bg)}}}"
        f"QMessageBox QLabel,QInputDialog QLabel{{color:{c(T.fg)}}}"
        # … and their fields and buttons, which Qt would leave white on a dark window
        + field_css(6, sel="QInputDialog QLineEdit", pad="3px 8px")
        + field_css(6, sel="QInputDialog QSpinBox", pad="3px 8px")
        + "QInputDialog QSpinBox::up-button,QInputDialog QSpinBox::down-button{width:0;border:none}"
        # No min-width here: Qt takes a style sheet's min-width for the button's least size, and the
        # box then squeezed a long name to it, cut on both sides ("Жүйеге кіргенде іске қосуды өшіру").
        # The wider padding keeps a short "OK" from being a stub; a long name gets its whole width.
        + tonal_css(6, BOX_BTN_PAD, sel="QMessageBox QPushButton")
        + tonal_css(6, BOX_BTN_PAD, sel="QInputDialog QPushButton")
        + tonal_css(6, BOX_BTN_PAD, sel="QMessageBox QPushButton:default", accent=True)
        + tonal_css(6, BOX_BTN_PAD, sel="QInputDialog QPushButton:default", accent=True))


BOX_BTN_PAD = "padding:5px 20px;"

T: Theme = None  # set in main

TEXT_MIN = 11          # px: on a 100 % screen smaller letters fall apart (Windows' own text is 12)
QUIET_MIN = 0.7        # the palest a line of text gets; thin grey letters on black tire the eyes


def font(px, weight=QFont.Weight.Normal, mono=False):
    f = QFont(P.MONO_FONT if mono else QApplication.font().family())
    f.setPixelSize(max(TEXT_MIN, int(round(px))))
    f.setWeight(weight)
    if mono:
        f.setStyleHint(QFont.StyleHint.Monospace)
    return f

def tabular(f: QFont) -> QFont:
    """`f` with digits of one width (OpenType "tnum"), so a number that changes doesn't shift;
    as it is where Qt can't ask for that (before 6.7) or the font has no such digits."""
    try:
        f.setFeature(QFont.Tag("tnum"), 1)
    except Exception:
        pass
    return f


_SHORT_WORD = re.compile(r"(?<![\w-])([А-Яа-яЁё]{1,2}) (?=\S)")


def typo_ru(text: str) -> str:
    """Russian typography for wrapped text: a one- or two-letter word (и, в, с, на, по…)
    never hangs at the end of a line — it is glued to the next word. Russian UI only:
    in English the Russian string is still the translation key."""
    return _SHORT_WORD.sub("\\1\u00a0", text) if is_russian() and "<" not in text else text


def ink(color) -> QColor:
    """A line of text in the text colour is never paler than QUIET_MIN (a mere hint, a shortcut's
    name or what is off, half that way); other colours stay."""
    c = QColor(color or T.fg)
    if c.rgb() == T.fg.rgb():
        c.setAlphaF(max(c.alphaF(), QUIET_MIN if c.alphaF() >= 0.42 else 0.5))
    return c


def label(text="", px=12.5, color=None, weight=QFont.Weight.Normal, wrap=False):
    l = QLabel()
    l.setText(typo_ru(text) if wrap else text)
    l.setFont(font(px, weight))
    l.setStyleSheet(f"color:{Theme.css(ink(color))};background:transparent")
    l.setWordWrap(wrap)
    return l

_BTN_TEXT = QPushButton.setText
_SET_TEXT, _SET_TIP = QLabel.setText, QWidget.setToolTip   # Qt's own, before install_translation wraps them


class OneLine(QLabel):
    """A label that stays on one line whatever the language: what doesn't fit ends in … and the
    whole text is in the tooltip (a line that wraps makes the panel a row taller). Given shorter
    wordings too, it shows the longest one that fits whole."""
    def __init__(self, px=12.5, color=None, weight=QFont.Weight.Normal, plain=False):
        super().__init__()
        self._full = ""
        self._short = ()
        self._plain = plain                # someone else's words (a TV's name): never translated
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setFont(font(px, weight))
        self.setStyleSheet(f"color:{Theme.css(ink(color))};background:transparent")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def text(self):
        return self._full

    def setText(self, s, shorter=()):
        if self._plain:
            s, shorter = s or "", tuple(shorter)
        else:
            s, shorter = tr(s or ""), tuple(tr(x) for x in shorter)
        if (s, shorter) != (self._full, self._short):
            self._full, self._short = s, shorter
            self._elide()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def shown(self) -> str:
        """The wording on the screen now (the full one, a shorter one, or the shortest cut with …)."""
        return QLabel.text(self)

    beside = None                      # called with the narrowest wording's width before it is fitted
    sizes = ()                         # its usual size in px and smaller ones, tried before anything is cut

    def _elide(self):
        fonts = [self.font()]
        if self.sizes:
            fonts = [font(px, self.font().weight()) for px in self.sizes]
            self.setMinimumHeight(QFontMetrics(fonts[0]).height())        # a smaller size moves nothing
        fm = QFontMetrics(fonts[-1])
        forms = (self._full, *self._short)
        if self.beside is not None:
            self.beside(min(fm.horizontalAdvance(f) for f in forms))
        w = max(10, self.contentsRect().width())
        fit = None
        for fnt in fonts:
            fm = QFontMetrics(fnt)
            fit = next((f for f in forms if fm.horizontalAdvance(f) <= w), None)
            if fit is not None:
                break
        if self.sizes and fnt != self.font():
            self.setFont(fnt)
        # translated already, or a name that must not be ("Телевизор в гостиной" is not "TV в гостиной")
        _SET_TEXT(self, fit if fit is not None else fm.elidedText(forms[-1], Qt.TextElideMode.ElideRight, w))
        _SET_TIP(self, "" if fit == self._full else self._full)


def fit_window(w, width, height, min_w=0, min_h=0, frac=0.86):
    """Size a window for the screen it opens on (the one under the mouse), whatever the
    Windows scaling: never more than `frac` of the free area, minimums shrunk to match —
    1366×768 at 125 % leaves only 1093×614 logical pixels. Content pages scroll."""
    from PyQt6.QtGui import QCursor
    scr = QGuiApplication.screenAt(QCursor.pos()) or w.screen() or QGuiApplication.primaryScreen()
    av = scr.availableGeometry() if scr else None
    W, H = width, height
    if av is not None:
        W, H = min(W, int(av.width() * frac)), min(H, int(av.height() * frac))
    if min_w or min_h:
        w.setMinimumSize(min(min_w, W), min(min_h, H))
    w.resize(W, H)


def plain(l):
    """Untrusted text (page / media titles, TV names, TV and network errors): never as rich
    text, so a title like `<img src=//host/x>` can't make Qt fetch or render markup."""
    l.setTextFormat(Qt.TextFormat.PlainText)
    return l

class NameLabel(OneLine):
    """A device's name on one line: never translated, ends in "…" when the row is too narrow."""
    def __init__(self, px):
        super().__init__(px)
        plain(self)

    tail = ""
    press = None                       # a real button over the name (on_press)

    def on_press(self, fn, what: str):
        """A click on the name does `fn`, and so do Tab and Enter, and a screen reader. `what`: that, in words."""
        self.what = what
        b = self.press = QToolButton(self)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setStyleSheet("QToolButton{border:none;background:transparent}")
        Wash(b, T.acc_a(0.12), 6)
        b.clicked.connect(lambda: fn())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.press is not None:
            self.press.setGeometry(self.rect())

    def _hug(self):
        """As wide as its name, so that what belongs to it stands right beside it."""
        if self.press is not None:
            self.setMaximumWidth(self.fontMetrics().horizontalAdvance(self._full + self.tail) + 4)
            self.press.setAccessibleName(self._full + ". " + tr(self.what))

    def set_tail(self, tail: str):
        """A mark right after the name ("▾": a click opens the list), kept when the name is cut."""
        if tail != self.tail:
            self.tail = tail
            self._hug()
            self._elide()

    def setText(self, s):
        self._full = s or ""
        self._hug()
        self._elide()

    def _elide(self):
        fm = self.fontMetrics()
        w = max(10, self.contentsRect().width()) - fm.horizontalAdvance(self.tail)
        cut = fm.elidedText(self._full, Qt.TextElideMode.ElideRight, w)
        _SET_TEXT(self, cut + self.tail)
        tip = "" if cut == self._full else self._full
        _SET_TIP(self, tip)
        if self.press is not None:                     # what a click does, under a name that was cut
            _SET_TIP(self.press, "\n".join(x for x in (tip, tr(self.what)) if x))


class ClampLabel(QWidget):
    """Someone else's text (a video's title, its channel) in at most `lines` lines; what doesn't
    fit ends in "…" and the whole text is the tooltip. Drawn as plain text and never translated:
    a title is not the interface's wording (a QLabel's text goes through tr() in English)."""
    def __init__(self, px=12.5, color=None, weight=QFont.Weight.Normal, lines=1):
        super().__init__()
        self._text, self._lines, self._color = "", lines, color
        self.setFont(font(px, weight))
        sp = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)

    def text(self):
        return self._text

    def setText(self, text, lines=None):
        text = " ".join(str(text or "").split())
        if lines is not None and lines != self._lines:
            self._lines = lines
        elif text == self._text:
            return
        self._text = text
        self.updateGeometry()
        self.update()

    def _break(self, w):
        """[(start, length)] of the text's lines at this width."""
        from PyQt6.QtGui import QTextLayout, QTextOption
        tl = QTextLayout(self._text, self.font())
        opt = QTextOption(); opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        tl.setTextOption(opt)
        out = []
        tl.beginLayout()
        while True:
            ln = tl.createLine()
            if not ln.isValid():
                break
            ln.setLineWidth(max(1, w))
            out.append((ln.textStart(), ln.textLength()))
        tl.endLayout()
        return out


    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        n = min(self._lines, len(self._break(w))) if self._text else 0
        return n * self.fontMetrics().lineSpacing()

    def sizeHint(self):
        return QSize(40, self.fontMetrics().lineSpacing() if self._text else 0)

    def minimumSizeHint(self):
        return QSize(0, 0)


    def paintEvent(self, e):
        if not self._text:
            return
        p = QPainter(self)
        p.setPen(self._color or T.fg)
        fm = self.fontMetrics()
        w, lh = self.width(), fm.lineSpacing()
        rows = self._break(w)
        cut = len(rows) > self._lines
        for i, (a, n) in enumerate(rows[:self._lines]):
            last = cut and i == self._lines - 1
            t = fm.elidedText(self._text[a:], Qt.TextElideMode.ElideRight, w) if last else self._text[a:a + n]
            p.drawText(QRectF(0, i * lh, w, lh), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, t)
        tip = self._text if cut else ""
        if tip != getattr(self, "_tip", None):
            self._tip = tip
            QWidget.setToolTip(self, tip)          # the title itself: not through tr()


def lead_icon(b, ic: QIcon, size: int):
    """The icon before a button's word, ICON_GAP further from it: Qt itself leaves the two touching.
    The gap is in the picture, so a word changed later keeps it."""
    b.setIconSize(QSize(size + (0 if ic.isNull() else ICON_GAP), size))
    if not ic.isNull():
        k = b.devicePixelRatioF()
        pm = QPixmap(round((size + ICON_GAP) * k), round(size * k))
        pm.setDevicePixelRatio(k)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.drawPixmap(0, 0, ic.pixmap(QSize(size, size), k))
        p.end()
        ic = QIcon(pm)
    b.setIcon(ic)


def padded(w, l=14, t=0, r=14, b=0):
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(l, t, r, b)
    lay.setSpacing(0)
    lay.addWidget(w)
    return box

# ---------------------------------------------------------------- icons (drawn, SF-Symbols-like)

_SF = {"up": "chevron.up", "down": "chevron.down", "left": "chevron.left", "right": "chevron.right",
       "tv": "tv", "mic_fill": "mic.fill"}


_ARROWS = ("up", "down", "left", "right")

# One stroke for every line icon: Home's, 1.4 px on an 18 px icon, i.e. the line is LINE x the
# size the icon is drawn at. `weight` in glyph() is relative to its default 1.7 (1.7 = this
# stroke), so all the panel's icons share one weight instead of 1.1-2.3 px picked one by one.
LINE = 1.4 / 18
_SF_K = LINE * 24 / 1.8           # sf_icons draws a 1.8 px line on its 24 px grid at weight 1
# The D-pad chevrons stay as tuned (bigger and a touch heavier: a thin chevron got lost)
ARROW_WEIGHT = 2.0 * 1.1 / _SF_K


def line_width(size: float, weight: float = 1.7) -> float:
    """The line icons' stroke at `size` px (weight 1.7 = the standard one)."""
    return LINE * size * weight / 1.7


def home_path(s: float) -> QPainterPath:
    """Home: a roof over walls with a door opening, on an 18 px grid. Wide enough that
    the door never merges with the walls at 100 % (the SF house turned into a blot)."""
    k = s / 18
    pa = QPainterPath()
    pa.moveTo(2.2 * k, 8.6 * k); pa.lineTo(9 * k, 2.8 * k); pa.lineTo(15.8 * k, 8.6 * k)      # roof
    pa.moveTo(4.2 * k, 7.4 * k); pa.lineTo(4.2 * k, 15.3 * k); pa.lineTo(7.4 * k, 15.3 * k)  # left wall
    pa.lineTo(7.4 * k, 11.3 * k); pa.lineTo(10.6 * k, 11.3 * k); pa.lineTo(10.6 * k, 15.3 * k)  # door
    pa.lineTo(13.8 * k, 15.3 * k); pa.lineTo(13.8 * k, 7.4 * k)                              # right wall
    return pa


_GLYPHS: dict = {}


def glyph(name, size=14, color=None, weight=1.7):
    """Small line icons drawn with QPainter so the look doesn't depend on the
    icon theme. Drawn once per name / size / colour / screen scale, then reused."""
    scr = QGuiApplication.primaryScreen()
    k = (name, size, QColor(color or T.fg).rgba(), weight, scr.devicePixelRatio() if scr else 1)
    ic = _GLYPHS.get(k)
    if ic is None:
        ic = _GLYPHS[k] = _draw_glyph(name, size, color, weight)
    return ic


def tinted(ic: QIcon, w: int, h: int, color: QColor, dpr: float) -> QPixmap:
    """A one-colour icon repainted in `color` (a key's text colour changes when pressed)."""
    k = ("tint", ic.cacheKey(), w, h, QColor(color).rgba(), dpr)
    pm = _GLYPHS.get(k)
    if pm is None:
        src = ic.pixmap(QSize(w, h), dpr)
        pm = QPixmap(src.size())
        pm.setDevicePixelRatio(src.devicePixelRatio())
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.drawPixmap(0, 0, src)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        p.fillRect(pm.rect(), QColor(color))
        p.end()
        if len(_GLYPHS) > 600:
            _GLYPHS.clear()
        _GLYPHS[k] = pm
    return pm


def _draw_glyph(name, size=14, color=None, weight=1.7):
    dpr = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1
    pm = QPixmap(int(size * dpr * 2), int(size * dpr * 2))
    pm.setDevicePixelRatio(dpr * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    # optically bigger in the same box (fling_iconfit), the line with it
    k = FIT.grow(("glyph", name, weight), lambda q, n: _paint_glyph(q, name, n, QColor("black"), weight))
    FIT.scale_about(p, QRectF(0, 0, size, size), k)
    _paint_glyph(p, name, size, color, weight)
    p.end()
    return QIcon(pm)


def _paint_glyph(p: QPainter, name, size, color=None, weight=1.7):
    """Icon `name` at `size` px from (0, 0) with the painter as it is."""
    if name in _SF:
        try:
            import sf_icons
            sf_icons.draw_icon(p, _SF[name], QRectF(0, 0, size, size), color or T.fg, weight / 1.7 * _SF_K)
            return
        except Exception as e:
            print("sf_icons:", e, flush=True)
    pen = QPen(color or T.fg, line_width(size, weight))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    s = size
    def path(*pts, close=False):
        pa = QPainterPath(); pa.moveTo(*pts[0])
        for q in pts[1:]:
            pa.lineTo(*q)
        if close:
            pa.closeSubpath()
        p.drawPath(pa)
    c = s / 2
    if name == "up":
        path((s*.28, s*.62), (c, s*.36), (s*.72, s*.62))
    elif name == "down":
        path((s*.28, s*.38), (c, s*.64), (s*.72, s*.38))
    elif name == "left":
        path((s*.62, s*.28), (s*.36, c), (s*.62, s*.72))
    elif name == "right":
        path((s*.38, s*.28), (s*.64, c), (s*.38, s*.72))
    elif name == "power":
        p.drawArc(QRectF(s*.2, s*.22, s*.6, s*.6), 120 * 16, 300 * 16)
        p.drawLine(QPoint(int(c), int(s*.14)), QPoint(int(c), int(s*.5)))
    elif name == "home":                            # the reference: LINE is its stroke
        p.drawPath(home_path(s))
    elif name == "back":                            # Home's line and grid: they sit side by side
        k = s / 18
        pa = QPainterPath(); pa.moveTo(3 * k, 7 * k); pa.lineTo(11 * k, 7 * k)
        pa.arcTo(QRectF(7.5 * k, 7 * k, 7.5 * k, 7.5 * k), 90, -180); pa.lineTo(6 * k, 14.5 * k)
        pa.moveTo(6.5 * k, 3.5 * k); pa.lineTo(3 * k, 7 * k); pa.lineTo(6.5 * k, 10.5 * k)
        p.drawPath(pa)
    elif name in ("spk", "spk_minus", "spk_plus", "spk_slash", "spk_wave"):
        path((s*.14, s*.4), (s*.3, s*.4), (s*.5, s*.22), (s*.5, s*.78), (s*.3, s*.6), (s*.14, s*.6), close=True)
        p.setBrush(Qt.BrushStyle.NoBrush)
        # the sign beside the speaker, in exact halves: whole pixels made the plus lopsided when small
        if name == "spk_minus":
            p.drawLine(QPointF(s*.63, c), QPointF(s*.89, c))
        elif name == "spk_plus":
            p.drawLine(QPointF(s*.63, c), QPointF(s*.89, c))
            p.drawLine(QPointF(s*.76, c - s*.13), QPointF(s*.76, c + s*.13))
        elif name == "spk_slash":
            p.drawLine(QPointF(s*.64, c - s*.12), QPointF(s*.88, c + s*.12))
            p.drawLine(QPointF(s*.88, c - s*.12), QPointF(s*.64, c + s*.12))
        elif name == "spk_wave":
            p.drawArc(QRectF(s*.42, s*.32, s*.3, s*.36), -50*16, 100*16)
            p.drawArc(QRectF(s*.42, s*.2, s*.46, s*.6), -50*16, 100*16)
    elif name in ("mic", "mic_fill"):
        if name == "mic_fill":
            p.setBrush(color or T.fg)
        p.drawRoundedRect(QRectF(s*.38, s*.12, s*.24, s*.46), s*.12, s*.12)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(s*.26, s*.3, s*.48, s*.42), 180*16, 180*16)
        p.drawLine(QPoint(int(c), int(s*.72)), QPoint(int(c), int(s*.86)))
    elif name == "dot":                                      # filled circle: a colour swatch
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(color or T.fg)
        p.drawEllipse(QRectF(s*.15, s*.15, s*.7, s*.7))
    elif name == "keyboard":
        # Keyboard — opens the “type on TV” field. Keys on a 20 px grid in whole pixels (2 px keys 2 px
        # apart, a space bar) so they stay crisp at 100 %: smaller anti-aliased keys merged into one block.
        k = s / 20
        p.drawRoundedRect(QRectF(2.5 * k, 5.5 * k, 15 * k, 10 * k), 2 * k, 2 * k)
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color or T.fg)
        for x in (5, 9, 13):
            p.drawRect(QRectF(x * k, 8 * k, 2 * k, 2 * k))
        p.drawRect(QRectF(6 * k, 12 * k, 8 * k, 1.2 * k))
        p.restore()
    elif name == "type":                                     # "Aa": letters typed on the TV (a cursor there read "AI")
        path((s*.05, s*.78), (s*.29, s*.22), (s*.53, s*.78))
        p.drawLine(QPointF(s*.14, s*.59), QPointF(s*.44, s*.59))
        p.drawEllipse(QRectF(s*.64, s*.45, s*.29, s*.33))
        p.drawLine(QPointF(s*.93, s*.45), QPointF(s*.93, s*.78))
    elif name == "play_on_tv":
        p.drawRoundedRect(QRectF(s*.12, s*.22, s*.76, s*.52), s*.08, s*.08)
        p.setBrush(color or T.fg)
        path((s*.43, s*.36), (s*.43, s*.6), (s*.62, s*.48), close=True)
    elif name == "folder":
        pa = QPainterPath(); pa.moveTo(s*.14, s*.76); pa.lineTo(s*.14, s*.24); pa.lineTo(s*.4, s*.24)
        pa.lineTo(s*.5, s*.36); pa.lineTo(s*.86, s*.36); pa.lineTo(s*.86, s*.76); pa.closeSubpath()
        p.drawPath(pa)
    elif name == "clipboard":
        p.drawRoundedRect(QRectF(s*.24, s*.2, s*.52, s*.66), s*.07, s*.07)
        p.drawRoundedRect(QRectF(s*.38, s*.12, s*.24, s*.14), s*.04, s*.04)
    elif name == "waves":
        p.drawEllipse(QRectF(c - s*.06, c - s*.06, s*.12, s*.12))
        p.drawArc(QRectF(s*.28, s*.28, s*.44, s*.44), -45*16, 90*16)
        p.drawArc(QRectF(s*.28, s*.28, s*.44, s*.44), 135*16, 90*16)
        p.drawArc(QRectF(s*.12, s*.12, s*.76, s*.76), -45*16, 90*16)
        p.drawArc(QRectF(s*.12, s*.12, s*.76, s*.76), 135*16, 90*16)
    elif name == "bt":
        path((s*.3, s*.3), (s*.68, s*.66), (c, s*.86), (c, s*.14), (s*.68, s*.34), (s*.3, s*.7))
    elif name == "help":                                     # question mark in a circle
        p.drawEllipse(QRectF(s*.12, s*.12, s*.76, s*.76))
        pa = QPainterPath(); pa.moveTo(s*.38, s*.4)
        pa.arcTo(QRectF(s*.38, s*.26, s*.24, s*.22), 180, -270)  # the hook of the "?"
        pa.lineTo(c, s*.6)
        p.drawPath(pa)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(pen.color())  # the dot
        p.drawEllipse(QPointF(c, s*.72), pen.widthF() * .7, pen.widthF() * .7)
    elif name == "apps":                                     # Catalog & tools: four tiles
        for x0, y0 in ((.14, .14), (.56, .14), (.14, .56), (.56, .56)):
            p.drawRoundedRect(QRectF(s*x0, s*y0, s*.3, s*.3), s*.08, s*.08)
    elif name == "camera":
        p.drawRoundedRect(QRectF(s*.12, s*.3, s*.76, s*.52), s*.08, s*.08)
        path((s*.36, s*.3), (s*.42, s*.18), (s*.58, s*.18), (s*.64, s*.3))
        p.drawEllipse(QRectF(c - s*.14, s*.42, s*.28, s*.28))
    elif name == "bell":
        pa = QPainterPath(); pa.moveTo(s*.22, s*.7)
        pa.cubicTo(s*.3, s*.6, s*.28, s*.5, s*.3, s*.4)
        pa.cubicTo(s*.32, s*.18, s*.68, s*.18, s*.7, s*.4)
        pa.cubicTo(s*.72, s*.5, s*.7, s*.6, s*.78, s*.7); pa.closeSubpath()
        p.drawPath(pa)
        p.drawArc(QRectF(s*.42, s*.66, s*.16, s*.16), 180*16, 180*16)
    elif name == "login":                                    # arrow into a door: start at login
        path((s*.5, s*.16), (s*.82, s*.16), (s*.82, s*.84), (s*.5, s*.84))
        path((s*.14, c), (s*.6, c))
        path((s*.44, s*.34), (s*.6, c), (s*.44, s*.66))
    elif name == "quit":                                     # arrow out of a door
        path((s*.5, s*.16), (s*.18, s*.16), (s*.18, s*.84), (s*.5, s*.84))
        path((s*.4, c), (s*.86, c))
        path((s*.7, s*.34), (s*.86, c), (s*.7, s*.66))
    elif name in ("play", "pause", "playpause", "stop", "rew", "fwd", "prev", "next"):
        p.setBrush(color or T.fg); p.setPen(Qt.PenStyle.NoPen)
        if name == "playpause":                              # the key of a remote: which of the two isn't known
            path((s*.08, s*.24), (s*.08, s*.76), (s*.48, c), close=True)
            p.drawRoundedRect(QRectF(s*.58, s*.24, s*.12, s*.52), s*.03, s*.03)
            p.drawRoundedRect(QRectF(s*.80, s*.24, s*.12, s*.52), s*.03, s*.03)
        if name == "play":
            path((s*.32, s*.2), (s*.32, s*.8), (s*.8, c), close=True)
        elif name == "pause":
            p.drawRoundedRect(QRectF(s*.26, s*.2, s*.16, s*.6), s*.04, s*.04)
            p.drawRoundedRect(QRectF(s*.58, s*.2, s*.16, s*.6), s*.04, s*.04)
        elif name == "stop":
            p.drawRoundedRect(QRectF(s*.25, s*.25, s*.5, s*.5), s*.06, s*.06)
        elif name == "rew":
            path((s*.5, s*.24), (s*.5, s*.76), (s*.14, c), close=True)
            path((s*.86, s*.24), (s*.86, s*.76), (s*.5, c), close=True)
        elif name == "fwd":
            path((s*.5, s*.24), (s*.5, s*.76), (s*.86, c), close=True)
            path((s*.14, s*.24), (s*.14, s*.76), (s*.5, c), close=True)
        elif name == "prev":
            p.drawRect(QRectF(s*.2, s*.24, s*.09, s*.52))
            path((s*.8, s*.24), (s*.8, s*.76), (s*.3, c), close=True)
        elif name == "next":
            p.drawRect(QRectF(s*.71, s*.24, s*.09, s*.52))
            path((s*.2, s*.24), (s*.2, s*.76), (s*.7, c), close=True)
    elif name == "compact":                                  # arrows pointing inwards
        path((s*.18, s*.4), (s*.4, s*.4), (s*.4, s*.18))
        path((s*.82, s*.6), (s*.6, s*.6), (s*.6, s*.82))
        path((s*.16, s*.16), (s*.4, s*.4)); path((s*.84, s*.84), (s*.6, s*.6))   # inside Home's 2-16 of 18
    elif name == "casting":                                  # a screen with waves in its corner: sent to the TV
        pa = QPainterPath(); pa.moveTo(s*.1, s*.34); pa.lineTo(s*.1, s*.26); pa.quadTo(s*.1, s*.18, s*.18, s*.18)
        pa.lineTo(s*.82, s*.18); pa.quadTo(s*.9, s*.18, s*.9, s*.26); pa.lineTo(s*.9, s*.74)
        pa.quadTo(s*.9, s*.82, s*.82, s*.82); pa.lineTo(s*.62, s*.82)
        p.drawPath(pa)
        for r in (.17, .33):
            p.drawArc(QRectF(s*(.1 - r), s*(.82 - r), s*2*r, s*2*r), 0, 90*16)
        p.setBrush(color or T.fg); p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(s*.115, s*.805), s*.055, s*.055)
    elif name == "windows2":                                 # two windows side by side
        p.drawRoundedRect(QRectF(s*.08, s*.2, s*.48, s*.6), s*.12, s*.12)
        p.drawRoundedRect(QRectF(s*.68, s*.2, s*.24, s*.6), s*.1, s*.1)
    elif name == "expand":                                   # arrows pointing outwards
        path((s*.16, s*.37), (s*.16, s*.16), (s*.37, s*.16))
        path((s*.84, s*.63), (s*.84, s*.84), (s*.63, s*.84))
        path((s*.16, s*.16), (s*.42, s*.42)); path((s*.84, s*.84), (s*.58, s*.58))
    elif name == "android":                                  # Android robot (ADB status), in line
        k = s / 18                                           # like its neighbour, the remote
        head = QPainterPath(); head.moveTo(3.6 * k, 9.2 * k)
        head.arcTo(QRectF(3.6 * k, 4.4 * k, 10.8 * k, 9.6 * k), 180, -180); head.closeSubpath()
        p.drawPath(head)
        p.drawLine(QPointF(6.3 * k, 5.4 * k), QPointF(5.1 * k, 3.2 * k))      # antennae
        p.drawLine(QPointF(11.7 * k, 5.4 * k), QPointF(12.9 * k, 3.2 * k))
        p.drawRoundedRect(QRectF(3.6 * k, 10.8 * k, 10.8 * k, 4.6 * k), 1.6 * k, 1.6 * k)  # body
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(pen.color())                   # eyes
        p.drawEllipse(QPointF(7 * k, 7.4 * k), .85 * k, .85 * k)
        p.drawEllipse(QPointF(11 * k, 7.4 * k), .85 * k, .85 * k)
    elif name == "tv_plus":                                  # a TV with a plus on its screen: connect to a TV
        p.drawRoundedRect(QRectF(s*.08, s*.15, s*.84, s*.59), s*.09, s*.09)
        p.drawLine(QPointF(s*.34, s*.88), QPointF(s*.66, s*.88))
        p.drawLine(QPointF(s*.5, s*.31), QPointF(s*.5, s*.58)); p.drawLine(QPointF(s*.365, s*.445), QPointF(s*.635, s*.445))
    elif name == "tv":
        p.drawRoundedRect(QRectF(s*.1, s*.2, s*.8, s*.54), s*.08, s*.08)
        p.drawLine(QPoint(int(s*.32), int(s*.86)), QPoint(int(s*.68), int(s*.86)))
    elif name == "clip":                                     # paperclip: pin the remote
        p.translate(c, c); p.rotate(40); p.scale(.84, .84); p.translate(-c, -c)
        pen.setWidthF(pen.widthF() / .84); p.setPen(pen)     # drawn scaled: the same line on screen
        pa = QPainterPath(); pa.moveTo(s*.58, s*.36); pa.lineTo(s*.58, s*.70)
        pa.arcTo(QRectF(s*.42, s*.62, s*.16, s*.16), 0, -180); pa.lineTo(s*.42, s*.24)
        pa.arcTo(QRectF(s*.42, s*.075, s*.33, s*.33), 180, -180); pa.lineTo(s*.75, s*.72)
        pa.arcTo(QRectF(s*.25, s*.47, s*.5, s*.5), 0, -180); pa.lineTo(s*.25, s*.42)
        p.drawPath(pa)
    elif name == "ontop":                                    # a window in front of another
        p.drawRoundedRect(QRectF(s*.12, s*.36, s*.46, s*.42), s*.06, s*.06)
        p.setBrush(color or T.fg)
        p.drawRoundedRect(QRectF(s*.42, s*.16, s*.46, s*.42), s*.06, s*.06)
    elif name == "close":                                    # ✕ drawn: the ✕ character made Windows
        p.drawLine(QPointF(s*.25, s*.25), QPointF(s*.75, s*.75))   # search every font (~150 ms)
        p.drawLine(QPointF(s*.75, s*.25), QPointF(s*.25, s*.75))
    elif name == "plus":
        p.drawLine(QPointF(size * .5, size * .2), QPointF(size * .5, size * .8))
        p.drawLine(QPointF(size * .2, size * .5), QPointF(size * .8, size * .5))
    elif name == "more":                                     # ⋯
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(color or T.fg)
        for x in (.22, .5, .78):
            p.drawEllipse(QPointF(s*x, s*.5), s*.09, s*.09)
    elif name == "grip":                                     # ≡: what a widget is dragged by
        for y in (.3, .5, .7):
            p.drawLine(QPointF(s*.2, s*y), QPointF(s*.8, s*y))


def flag_icon(code, w=22, h=15):
    """Uniform country / auto flag (same 3:2 frame for every language)."""
    return fling_flags.flag_icon(code, w, h)


class LangMenu(QMenu):
    """The list of languages: a pale word at the right of a row whose pack is not whole. It is
    drawn over the row, so the action's text stays the language's own name."""
    GAP, PAD, PX = 16, 12, 11

    def __init__(self, parent=None):
        super().__init__(parent)
        self._marks = {}

    def mark(self, action, text):
        if text:
            self._marks[action] = text

    def marks(self) -> dict:
        return {a.text(): t for a, t in self._marks.items()}

    def fit(self):
        """Room for the longest mark beside the longest name."""
        if not self._marks:
            return
        fm = QFontMetrics(font(self.PX))
        self.setMinimumWidth(0)
        self.setMinimumWidth(self.sizeHint().width() + self.GAP
                             + max(fm.horizontalAdvance(t) for t in self._marks.values()))

    def paintEvent(self, e):
        super().paintEvent(e)
        if not self._marks:
            return
        p = QPainter(self)
        p.setFont(font(self.PX))
        on = self.activeAction()
        for a, t in self._marks.items():
            c = QColor(T.on_primary_container) if a is on else ink(T.fg_a(0.58))
            if a is on:
                c.setAlphaF(QUIET_MIN)
            p.setPen(c)
            p.drawText(self.actionGeometry(a).adjusted(0, 0, -self.PAD, 0),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, t)
        p.end()


THEME_MODES = (("auto", "Авто", "palette"), ("light", "Светлая", "sun"), ("dark", "Тёмная", "moon"))


def theme_mode(conf):
    preset = conf.get("theme")
    if preset in fling_themes.LIGHT_IDS:
        return "light"
    return "dark" if preset in fling_themes.DARK_IDS else "auto"


def switch_theme(conf, mode):
    if mode == theme_mode(conf):
        return
    if mode == "auto":
        conf["theme"] = "auto"
    else:
        conf["theme"] = fling_themes.preset_for({**conf, "theme": "auto"}, mode == "dark")
    save_conf(conf)
    restart_ui()


def fill_theme_menu(menu, conf):
    current = theme_mode(conf)
    for mode, title, _ in THEME_MODES:
        action = R.act(menu, tr(title))
        action.setCheckable(True)
        action.setChecked(mode == current)
        action.triggered.connect(lambda checked=False, m=mode: switch_theme(conf, m))


class CornerBar(QWidget):
    """The panel's top row. In one groove: Apps (the second window), Remote, LIVE; then the menu
    (settings, catalog, view, guide)."""
    GAP = 6                                     # at least, between the groove and the menu

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        lay = QHBoxLayout(self); lay.setContentsMargins(EDGE_KEY, 7, EDGE_KEY, 0); lay.setSpacing(0)
        self.group = QWidget(); self.group.setObjectName("group")
        self.group.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.group.setStyleSheet(f"QWidget#group{{background:{Theme.css(T.surface2)};border-radius:{SEG_R}px}}")
        self.group.setFixedHeight(SEG_H)
        g = QHBoxLayout(self.group); g.setContentsMargins(0, 0, 0, 0); g.setSpacing(0)
        self.side = SidePill()                          # the second window: casting, widgets, the menu
        self.side.clicked.connect(lambda: panel.show_side(panel._side != "open"))
        g.addWidget(self.side)
        self.tabs = SectionSwitch("remote", lambda: None, panel.go_live)
        g.addWidget(self.tabs)
        lay.addWidget(self.group)
        lay.addStretch(1)
        # one named button for what isn't the remote: four grey icons said nothing. As high and as round
        # as its neighbour, in the same grey
        self.menu = QToolButton()
        self.menu.setText(tr("Меню") + " ▾")
        self.menu.setFont(font(12))
        self.menu.setFixedSize(self._menu_w(Segmented.PAD), SEG_H)
        self.menu.setCursor(Qt.CursorShape.PointingHandCursor)
        self.menu.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.menu.setStyleSheet(f"QToolButton{{border:none;border-radius:{SEG_R}px;padding:0;"
                                f"color:{Theme.css(T.fg_a(0.8))};background:{Theme.css(T.surface2)}}}")
        self.menu.clicked.connect(lambda: self.open_menu(self.menu))
        Wash(self.menu, T.acc_a(0.2), SEG_R)
        lay.addWidget(self.menu)

    def _menu_w(self, pad: int) -> int:
        return QFontMetrics(self.menu.font()).horizontalAdvance(self.menu.text()) + 2 * pad     # sizeHint() is wider

    def fill_menu(self, m, page="main", go=None):
        """The program's own things, one list at a time: "Клавиатура компьютера ›" opens its
        switches in the same place, under "‹ Назад". The "›" stands after a tab: Qt draws it at the
        row's right edge, where the tray menu's own arrows are. "…" only on a line that goes on to
        ask for something (Connection…), not on one that just opens a window (Settings)."""
        p = self.panel
        go = go or (lambda page: None)
        m.setStyleSheet("")                             # the views' page has bigger pictures

        def line(icon, text, fn, leads=False):
            a = R.act(m, tr(text), fn, arrow=leads)      # said as it is: "Тема" of a Ukrainian menu isn't Russian
            a.setIcon(line_icon(icon, 16, T.fg_a(0.75)))
            return R.stay(a) if leads else a
        if page != "main":
            R.stay(R.act(m, "‹  " + tr("Назад"), lambda: go("main")))
            m.addSeparator()
            if page == "theme":
                fill_theme_menu(m, p.state.conf)
            elif page == "view":
                ST.fill_menu(m, p)
            else:
                R.fill_more_menu(m, p.state, p, "keys", go)
            return
        if MINI.on(p.state):
            p.mini.fill_menu(m)
        line("gear", "Настройки", lambda: open_settings(p))
        line("palette", "Тема", lambda: go("theme"), leads=True)
        line("tv_plus", "Подключение…", p.open_setup)
        line("store", "Каталог приложений для ТВ", lambda: fling_tools.open_window(tab="catalog"))
        line("windows2", "Вид приложения", lambda: go("view"), leads=True)
        line("help", "Как пользоваться", lambda: open_help(p))
        m.addSeparator()
        if not ST.holds(p):                     # Studio's window can stand anywhere by itself
            line("ontop", "Закрепить пульт", lambda: (p._glide_end(now=True), PIN.pin(p)))
        if p.state.adb_ok():
            line("android", "Клавиши Android TV", p._adb_pad_toggle)
        if R.hotkeys_supported() or P.IS_LINUX:    # Linux without it: the page says what to do instead
            line("keyboard", "Клавиатура компьютера", lambda: go("keys"), leads=True)

        m.addSeparator()
        line("quit", "Выйти из FlingPort", QApplication.quit)

    def open_menu(self, by):
        """Under the button `by`; the compact view's stands at the panel's foot: above it when the
        screen ends below."""
        top = by.window()                               # the panel, or the Studio window
        m = R.PagedMenu(top, lambda m, page, go: self.fill_menu(m, page, go))   # its pages turn in place
        m.setMinimumWidth(m.sizeHint().width())
        at = by.mapToGlobal(by.rect().bottomLeft())
        scr = by.screen() or QGuiApplication.primaryScreen()
        if by is not self.menu and at.y() + m.sizeHint().height() > scr.availableGeometry().bottom():
            at.setY(by.mapToGlobal(QPoint(0, 0)).y() - m.sizeHint().height())
        body = self.panel.body
        edge = body.mapToGlobal(QPoint(body.width() - EDGE_KEY, 0)).x()    # inside the panel, as "⋯" does
        at.setX(min(at.x(), edge - m.sizeHint().width()))
        m.exec(at)
        m.deleteLater()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit_side()

    def fit_side(self):
        """Everything says its word; where it is tight (a long language, a wide system font), with less
        room around the words."""
        room = self.width() - 2 * EDGE_KEY - self.GAP
        side = 0 if self.side.isHidden() else self.side.width()
        wide = side + self.tabs.width_at(Segmented.PAD) + self._menu_w(Segmented.PAD) <= room
        self.tabs.set_pad(Segmented.PAD if wide else Segmented.PAD_SLIM)
        self.menu.setFixedWidth(self._menu_w(Segmented.PAD if wide else 5))

    def sync(self, side="off", playing=False):
        self.side.setVisible(side in ("open", "closed"))
        self.side.set_way(self.panel.side_right())
        self.fit_side()
        self.side.set_state(side == "open", playing and side == "closed")
        self.side.setToolTip("Скрыть трансляцию и мини-приложения" if side == "open" else
                             "Показать, что играет на ТВ" if playing else "Показать трансляцию и мини-приложения")


class SidePill(QPushButton):
    """"Apps": opens and hides the second window (the mini apps and casting; its tooltip says so).
    First in the groove of Remote | LIVE. The arrow points to where the window comes out, left or right
    of the panel, and turns round while it is open: back the way it goes in. Open: a light tint, never
    filled like the chosen tab beside it, else two things look chosen. Hidden while something plays: a
    dot on its corner that pulses once when it lights."""
    LABEL = "Apps"                                 # like "LIVE": the same in every language
    H, PAD, ARROW = SEG_H, 9, 6

    def __init__(self):
        super().__init__()
        self.on, self.badge, self.right = False, False, False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setProperty("ringRadius", SEG_R)
        self.setStyleSheet("QPushButton{border:none;background:transparent;padding:0}")
        self._tint = Tint(self)
        self._pulse = Tween(self, lambda _: self.update(), 1.0, ms=2 * WINDOW_MS)
        self._open = Tween(self, lambda _: self.update(), 0.0, ms=WINDOW_MS)       # 0 hidden, 1 open
        self._turn = Tween(self, lambda _: self.update(), 180.0, ms=WINDOW_MS)     # the arrow: 0 right, 180 left
        self.setFixedSize(self.sizeHint())

    def _font(self):
        return font(11.5, QFont.Weight.DemiBold)

    def sizeHint(self):
        return QSize(2 * self.PAD + self.ARROW + 5 + QFontMetrics(self._font()).horizontalAdvance(self.LABEL) + 3, self.H)

    def set_way(self, right: bool):
        """Which side of the panel the window stands on."""
        if right != self.right:
            self.right = right
            self._aim()

    def _aim(self):
        self._turn.to(0.0 if self.right != self.on else 180.0, now=not self.isVisible())

    def set_state(self, on: bool, badge: bool):
        lit = badge and not self.badge
        if (on, badge) != (self.on, self.badge):
            self.on, self.badge = on, badge
            self._open.to(1.0 if on else 0.0, now=not self.isVisible())
            self._aim()
            self.update()
        if lit:                                    # once, when it lights: not on every sync
            self._pulse.v = 0.0
            self._pulse.to(1.0)

    def colors(self) -> tuple:
        """(background, text) now: opening, hover and press eased in."""
        k = self._open.v
        bg = T.acc_a(0.22 * k)
        lively = Theme.mix(T.accent, T.fg, 0.5)
        fg = Theme.mix(Theme.mix(T.surface2, T.fg, 0.78), lively, max(k, 0.8 if self.badge else 0.0))
        if self._tint.hov > 0:
            bg = _alpha_mix(bg, T.acc_a(0.14 + 0.14 * k), self._tint.hov)
        if self._tint.prs > 0:
            bg = _alpha_mix(bg, T.acc_a(0.40), self._tint.prs)
        return bg, fg

    def paintEvent(self, e):
        bg, fg = self.colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        r = QRectF(self.rect()).adjusted(2, 2, -3, -2)          # in the groove, as the tabs' pill is
        p.drawRoundedRect(r, SEG_PILL_R, SEG_PILL_R)
        p.setBrush(T.fg_a(0.14))                                # a hair line: a button, then the two tabs
        p.drawRect(QRectF(self.width() - 1, 8, 1, self.height() - 16))
        a, mid = self.ARROW, r.center().y()
        word = QFontMetrics(self._font()).horizontalAdvance(self.LABEL)
        left = r.left() + self.PAD - 1
        p.save()                                                # on the side the window comes out
        p.translate(left + word + 5 + a / 2 if self.right else left + a / 2, mid)
        p.rotate(self._turn.v)
        p.setPen(QPen(fg, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline(QPolygonF([QPointF(-1.8, -3.8), QPointF(2.0, 0), QPointF(-1.8, 3.8)]))
        p.restore()
        p.setPen(fg)
        p.setFont(self._font())
        p.drawText(QRectF(left + (0 if self.right else a + 5), 0, word + 4, self.height()),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.LABEL)
        if self.badge:                             # something plays in the hidden window: a 6 px dot
            c = QPointF(r.right() - 4, r.top() + 4)
            k = self._pulse.v
            p.setPen(Qt.PenStyle.NoPen)
            if k < 1.0:                            # a halo that grows and fades, once
                halo = QColor(T.accent); halo.setAlphaF(0.45 * (1 - k))
                p.setBrush(halo)
                p.drawEllipse(c, 3 + 6 * k, 3 + 6 * k)
            p.setBrush(T.accent)
            p.drawEllipse(c, 3, 3)
        p.end()


def _alpha_mix(a: QColor, b: QColor, t: float) -> QColor:
    """Two see-through colours, t of the way from a to b (Theme.mix keeps a's alpha)."""
    c = Theme.mix(a, b, t)
    c.setAlphaF(a.alphaF() + (b.alphaF() - a.alphaF()) * t)
    return c


ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def tray_icon(casting=False, link=True, wave=None, tray=False):
    """Every size drawn from the vector, not one bitmap scaled: sharp in the tray, the taskbar
    and Alt+Tab at any display scale. `link`, `wave`: see logo_pixmap."""
    ic = QIcon()
    for n in ICON_SIZES:
        ic.addPixmap(logo_pixmap(n, casting, link=link, wave=wave, tray=tray))
    return ic


def write_ico(path):
    """A Windows .ico with one PNG per size (each drawn at its size, so 16 px isn't a blur)."""
    import struct
    from PyQt6.QtCore import QBuffer, QByteArray, QIODevice
    images = []
    for n in ICON_SIZES:
        ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.OpenModeFlag.WriteOnly)
        logo_pixmap(n, icon_set="fling").save(buf, "PNG")
        images.append((n, bytes(ba)))
    out = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    for n, data in images:
        out += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    with open(path, "wb") as f:
        f.write(out + b"".join(d for _, d in images))


WAVE_FRAMES = 4                     # the tray logo's signal: dot 0, 1, 2 lit in turn, then the TV's own


def logo_pixmap(size=64, casting=False, dpr=1.0, link=True, wave=None, tray=False, icon_set=None, accent=None):
    """The logo at any size (drawn on a 64-unit grid, so it stays sharp when large).
    `link` is the tray's TV state: True blue, None (not checked yet) grey, False grey with a red dot.
    `tray`: the icon by the clock, where a TV that answers has a green dot, as while casting.
    `wave`: a frame of the moving signal, 0..WAVE_FRAMES-1; None is the still logo."""
    pm = QPixmap(int(round(size * dpr)), int(round(size * dpr)))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 64, size / 64)
    g = QLinearGradient(0, 0, 64, 64)
    key = icon_set or getattr(T, "icon_set", "fling")
    top, bottom, ink = fling_themes.icon_colors(key, accent or getattr(T, "icon_accent", QColor("#3E8BFF")))
    if link is False or (link is None and key == "fling"):
        top, bottom, ink = "#8A8F98", "#5C616B", "#FFFFFF"

    def signal_color(alpha):
        color = QColor(ink)
        color.setAlpha(alpha)
        return color

    g.setColorAt(0, QColor(top)); g.setColorAt(1, QColor(bottom))
    p.setBrush(g); p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(0, 0, 64, 64), 14, 14)
    if tray and size <= 32:
        # Keep a full device pixel around the screen even at 100% taskbar scale.
        p.setPen(QPen(QColor(ink), 4))
        p.setBrush(QColor(0, 0, 0, 45))
        p.drawRoundedRect(QRectF(10, 22, 44, 32), 6, 6)
        p.setPen(Qt.PenStyle.NoPen)
        for i, x in enumerate((14, 26, 38)):
            alpha = (150, 200, 255)[i] if wave is None else (255 if i == wave else 115)
            p.setBrush(signal_color(alpha))
            p.drawEllipse(QRectF(x - 3, 7, 6, 6))
        color = "#30d158" if casting or link is True else "#ff453a" if link is False else ink
        p.setBrush(QColor(color))
        r = 9 if wave == WAVE_FRAMES - 1 else 7
        p.drawEllipse(QRectF(32 - r, 38 - r, 2*r, 2*r))
        p.end()
        return pm
    p.setPen(QPen(QColor(ink), 3.5))
    p.setBrush(QColor(255, 255, 255, 36))
    p.drawRoundedRect(QRectF(13, 26, 38, 25), 6, 6)
    p.setPen(Qt.PenStyle.NoPen)
    for i, (x, y, r, a) in enumerate(((16.5, 12.5, 2, 140), (23.5, 16, 2.75, 190), (30.5, 21.5, 3.5, 230))):
        if wave is not None:
            r, a = (r + 1.25, 255) if wave == i else (r, 70)
        p.setBrush(signal_color(a)); p.drawEllipse(QRectF(x - r, y - r, 2*r, 2*r))
    p.setBrush(QColor("#30d158") if casting or (tray and link is True) else QColor("#ff453a") if link is False else QColor(ink))
    r = 6.75 if wave == WAVE_FRAMES - 1 else 5.25
    p.drawEllipse(QRectF(37.5 - r, 35 - r, 2*r, 2*r))
    p.end()
    return pm

# ---------------------------------------------------------------- widgets (PanelRows.swift / RemoteView.swift)

ICON_BTN = 24                          # every small icon button (close, ⋯, a row's tools)
ICON_BTN_R = 6
ICON_PX = 14


class Segmented(QWidget):
    """The one segmented control: a groove with a pill under the chosen item that slides to the
    next one. `stretch`: items share the width. `follow=False`: a click only calls `on` (the
    owner moves the pill, as the panel ↔ LIVE switch does by changing window). `icons`: an
    icon before an item's text (LIVE's red dot). `focus`: items reachable with Tab (not on the
    panel, whose keyboard drives the TV)."""
    def __init__(self, items, selected, on, stretch=False, tips=None, follow=True, icons=None, focus=False):
        super().__init__()
        self._on, self._follow, self._pad = on, follow, self.PAD
        lay = QHBoxLayout(self); lay.setContentsMargins(2, 2, 2, 2); lay.setSpacing(0)
        self.setObjectName("seg")
        self.setStyleSheet(f"QWidget#seg{{background:{Theme.css(T.surface2)};border-radius:{SEG_R}px}}")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(SEG_H)
        self._b = []
        for i, t in enumerate(items):
            b = QPushButton(); b.setText(t)
            b.setFixedHeight(SEG_H - 4)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus if focus else Qt.FocusPolicy.NoFocus)
            if tips and i < len(tips) and tips[i]:
                b.setToolTip(tips[i])
            if icons and icons.get(i) is not None:
                b.setIcon(icons[i]); b.setIconSize(QSize(8, 8))
            if stretch:
                b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            b.clicked.connect(lambda _=False, i=i: self._click(i))
            Wash(b, T.tonal, SEG_PILL_R, when=lambda i=i: i != self._idx)
            lay.addWidget(b, 1 if stretch else 0); self._b.append(b)
        self._idx = -1
        self._pill = SlidePill(self, T.primary_container, SEG_PILL_R)
        self._select(selected)

    def _click(self, i):
        if i == self._idx and not self._follow:
            return
        if self._follow:
            self._select(i)
        self._on(i)

    def select(self, idx):
        self._select(idx)

    def index(self) -> int:
        return self._idx

    def wide(self) -> int:
        """The width its words need side by side."""
        return 4 + sum(b.minimumSizeHint().width() for b in self._b)

    PAD, PAD_SLIM = 9, 6               # px at both sides of an item's word

    def width_at(self, pad: int) -> int:
        """How wide it would be with that padding."""
        return self.sizeHint().width() + 2 * (pad - self._pad) * len(self._b)

    def set_pad(self, pad: int):
        if pad != self._pad:
            self._pad = pad
            self._paint()
            self.updateGeometry()

    def stand(self, up: bool):
        """Too narrow for the words side by side: the items one under another."""
        way = QHBoxLayout.Direction
        if up != (self.layout().direction() == way.TopToBottom):
            self.layout().setDirection(way.TopToBottom if up else way.LeftToRight)
            self.setFixedHeight(4 + (SEG_H - 4) * (len(self._b) if up else 1))

    def _select(self, idx):
        self._idx = idx
        if 0 <= idx < len(self._b):
            self._pill.go(self._b[idx])
        self._paint()

    def _paint(self):
        en = self.isEnabled()
        self._pill.color = T.primary_container if en else T.fg_a(0.10)
        self._pill.update()
        for i, b in enumerate(self._b):
            on = i == self._idx
            fg = (T.on_primary_container if on else T.fg_a(0.7)) if en else T.fg_a(0.38)
            b.setStyleSheet(
                f"QPushButton{{border:none;border-radius:{SEG_PILL_R}px;padding:0 {self._pad}px;font-size:11.5px;"
                f"background:transparent;color:{Theme.css(fg)};font-weight:{600 if on else 400}}}")

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.EnabledChange:
            self._paint()


MiniSeg = Segmented


class IconBtn(QToolButton):
    """The one small icon button (close, ⋯, a row's tools): ICON_BTN square, radius ICON_BTN_R,
    a wash that eases in on hover and deepens while pressed, the icon faded when disabled.
    `icon`: a glyph name or a QIcon. `focus`: reachable with Tab (then the focus ring shows)."""
    def __init__(self, icon="close", tip="", on=None, color=None, focus=False, menu=None):
        super().__init__()
        self.setFixedSize(ICON_BTN, ICON_BTN)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus if focus else Qt.FocusPolicy.NoFocus)
        self.setProperty("ringRadius", ICON_BTN_R)
        if tip:
            self.setToolTip(tr(tip))
        self._glyph, self._color, self._bg = None, color, None
        self.set_icon(icon, color)
        self.wash = Wash(self, lambda: T.fg_a(0.10), ICON_BTN_R)
        if menu is not None:
            self.setMenu(menu)
            self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        if on is not None:
            self.clicked.connect(on)

    def set_icon(self, icon, color=None, bg=None):
        """`color`: the icon's (an accent while it asks for something); `bg`: a lit background."""
        self._color, self._bg = color, bg
        px = ICON_PX
        if isinstance(icon, str):
            self._glyph = icon
            px = ICON_PX - 3 if icon == "close" else ICON_PX     # a cross reads larger than dots
            scr = QGuiApplication.primaryScreen()
            dpr = scr.devicePixelRatio() if scr else 1.0
            sz = QSize(px, px)
            ic = QIcon()
            ic.addPixmap(glyph(icon, px, color or T.fg_a(0.6)).pixmap(sz, dpr))
            ic.addPixmap(glyph(icon, px, T.fg_a(0.25)).pixmap(sz, dpr), QIcon.Mode.Disabled)
            icon = ic
        self.setIconSize(QSize(px, px))
        self.setIcon(icon)
        self.setStyleSheet(
            f"QToolButton{{border:none;border-radius:{ICON_BTN_R}px;padding:0;"
            f"background:{Theme.css(bg) if bg is not None else 'transparent'}}}"
            "QToolButton::menu-indicator{image:none;width:0}")


class FootBtn(IconBtn):
    """A tool of the panel's last row: its icon with its word under it. Without room for the words
    (fit_words) the icon stands alone, its name in the tooltip."""
    H, PAD = 36, 2
    WORD_PX = (11, 10)                       # as every small text; a little smaller before the words go

    def __init__(self, icon, word, tip="", on=None, px=16, color=None):
        super().__init__(line_icon(icon, px, color or T.fg_a(0.75)), tip or word, on)
        self.word, self.px = word, None
        self.setIconSize(QSize(px, px))
        self.setAccessibleName(word)

    def _font(self, px) -> QFont:
        f = font(px)
        f.setPixelSize(px)
        return f

    def want(self, px) -> int:
        return max(ICON_BTN + 4, QFontMetrics(self._font(px)).horizontalAdvance(self.word) + 2 * self.PAD)

    def set_px(self, px):
        self.px = px
        self.setFixedSize(*((self.want(px), self.H) if px else (ICON_BTN + 4, ICON_BTN)))
        self.update()

    def paintEvent(self, e):
        if not self.px:
            return super().paintEvent(e)
        p = QPainter(self)
        s = self.iconSize()
        self.icon().paint(p, QRect((self.width() - s.width()) // 2, 3 + (16 - s.height()) // 2, s.width(), s.height()))
        p.setPen(ink(T.fg_a(0.75)))
        p.setFont(self._font(self.px))
        p.drawText(QRect(0, 20, self.width(), self.H - 21), Qt.AlignmentFlag.AlignCenter, self.word)
        p.end()


def fit_words(buttons, room: int, gap: int, sizes=FootBtn.WORD_PX):
    """The words under all of `buttons`, or under none of them. Gives their size, or None."""
    room -= gap * (len(buttons) - 1)
    px = next((n for n in sizes if sum(b.want(n) for b in buttons) <= room), None)
    for b in buttons:
        b.set_px(px)
    return px


class FocusRing(QObject):
    """A ring round the button that Tab (or Shift+Tab) reached, and never after a click: Qt's
    :focus holds after a click too, so the focus reason decides. One ring, moved to whichever
    button has the keyboard; it lives as the button's child, on top of its painting."""
    REASONS = (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason,
               Qt.FocusReason.ShortcutFocusReason)

    def __init__(self, app):
        super().__init__(app)
        self.ring = None
        self.on = None
        self.left = None                         # had it when a dialog or a menu came: gets it back after
        app.installEventFilter(self)

    AWAY = (Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason)

    def eventFilter(self, o, e):
        t = e.type()
        if t == QEvent.Type.FocusIn and isinstance(o, QAbstractButton):
            if e.reason() in self.REASONS and ringed(o) or o is self.left and e.reason() in self.AWAY:
                self.show(o)
            elif o is not self.on or e.reason() not in self.AWAY:
                self.hide()
        elif t == QEvent.Type.FocusOut and o is self.on:
            self.hide()
            self.left = o if e.reason() in self.AWAY else None
        elif (t == QEvent.Type.KeyPress and o is self.on and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
              and isinstance(o, QAbstractButton) and not isinstance(o.window(), QDialog)):
            if not e.isAutoRepeat() and o.isEnabled():       # Qt's buttons answer to Space alone outside a dialog
                if isinstance(o, QToolButton) and o.menu() is not None:
                    o.showMenu()
                else:
                    o.click()
            return True
        elif t == QEvent.Type.KeyPress and e.key() == Qt.Key.Key_Escape and ACCESS.escape(o):
            return True
        elif t == QEvent.Type.MouseButtonPress and self.on is not None and o is self.on:
            self.hide()
        elif t == QEvent.Type.Resize and o is self.on and self.ring is not None:
            self.ring.setGeometry(o.rect())
        elif t == QEvent.Type.ToolTipChange:
            ACCESS.name_from_tip(o)
        return False

    def show(self, w):
        self.hide()
        self.on = w
        try:
            self.ring = _Ring(w, ring_radius(w))
        except RuntimeError:
            self.on = self.ring = None

    def hide(self):
        r, self.ring, self.on, self.left = self.ring, None, None, None
        if r is not None:
            try:
                r.hide(); r.deleteLater()
            except RuntimeError:
                pass


def ringed(w) -> bool:
    """Primary, tonal, outline and icon buttons, and a tool button with a look of ours (the grid of
    ADB commands); not the keys (they ring in their own shape) nor a button the system style
    draws, which has its own focus mark."""
    if w.property("ownRing"):
        return False
    if isinstance(w, (TonalButton, IconBtn)):
        return True
    return isinstance(w, (QPushButton, QToolButton)) and bool(w.styleSheet())


_RADIUS_RE = re.compile(r"border-radius\s*:\s*(\d+(?:\.\d+)?)px")


def ring_radius(w) -> float:
    r = w.property("ringRadius")
    if r is not None:
        return float(r)
    if isinstance(w, TonalButton):
        return float(w._r)
    m = _RADIUS_RE.search(w.styleSheet() or "")
    return float(m.group(1)) if m else float(BTN_R)


class _Ring(QWidget):
    def __init__(self, w, radius):
        super().__init__(w)
        self.radius = radius
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setGeometry(w.rect())
        self.show()
        self.raise_()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(T.accent, 2)); p.setBrush(Qt.BrushStyle.NoBrush)
        r = max(0.0, self.radius - 1)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), r, r)


def install_focus_ring(app=None):
    app = app or QApplication.instance()
    if app is not None and getattr(app, "_focus_ring", None) is None:
        app._focus_ring = FocusRing(app)
    return getattr(app, "_focus_ring", None)


class Separator(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(11)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(12, 5, self.width() - 24, 1, T.fg_a(0.13))


class MenuRow(QPushButton):
    """Menu-flavoured row with optional icon and right-aligned shortcut."""
    def __init__(self, title, icon=None, shortcut=None, accented=False, on=None):
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._icon_name = icon
        lay = QHBoxLayout(self)
        # the panel's 14 px gutters, like the titles and the sliders (at 8 px the icon and the
        # shortcut stuck out past the separators)
        lay.setContentsMargins(14, 3, 14, 3)
        lay.setSpacing(8)
        self.ic = QLabel()
        self.ic.setFixedWidth(15)
        if not icon:                 # never setVisible(True) here: parentless = a flashing window
            self.ic.hide()
        self.ic.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.t = label(title, 12.5)
        self.setAccessibleName(self.t.text())
        self.t.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.k = label(shortcut or "", 12, T.fg_a(0.6))
        self.k.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lay.addWidget(self.ic); lay.addWidget(self.t); lay.addStretch(1); lay.addWidget(self.k)
        self.setFixedHeight(30)
        self.setStyleSheet("QPushButton{border:none;background:transparent}")
        Wash(self, T.acc_a(0.2), 5, inset=6)         # the highlight fades in; darker while pressed
        self.set_accented(accented)
        if on:
            self.clicked.connect(on)

    def set_accented(self, a):
        self.accented = a
        col = T.accent if a else T.fg
        self.t.setStyleSheet(f"color:{Theme.css(col)};background:transparent")
        self.t.setFont(font(12.5, QFont.Weight.DemiBold if a else QFont.Weight.Normal))
        if self._icon_name:
            self.ic.setPixmap(glyph(self._icon_name, 14, T.accent if a else T.fg_a(0.55)).pixmap(15, 15))

    def setText(self, s):
        self.t.setText(s)
        self.setAccessibleName(self.t.text())

    def set_shortcut(self, s):
        self.k.setText(s)
        self._room()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._room()

    def _room(self):
        """The shortcut stands beside the words only where both are whole."""
        words = 28 + (0 if self.ic.isHidden() else 23) + self.t.sizeHint().width()
        self.k.setVisible(bool(self.k.text()) and words + 8 + self.k.sizeHint().width() <= self.width())

    def setEnabled(self, en):
        super().setEnabled(en)
        self.setWindowOpacity(1)
        for w in (self.t, self.ic, self.k):
            w.setEnabled(en)
        self.t.setStyleSheet(f"color:{Theme.css(T.accent if self.accented else T.fg) if en else Theme.css(T.fg_a(0.32))};background:transparent")


class SlimSlider(QSlider):
    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setRange(0, 100)
        self.setFixedHeight(13)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # A level that comes from outside (the TV reports its volume, the − / + keys) moves the
        # knob in a glide; under the pointer it stays glued to the pointer.
        self._drag, self._last, self._tw = False, 0.0, None
        self.valueChanged.connect(lambda _: self._follow())
        self.rangeChanged.connect(lambda *_: self._follow(now=True))

    def _frac(self) -> float:
        return (self.value() - self.minimum()) / max(1, self.maximum() - self.minimum())

    def _follow(self, now=False):
        f = self._frac()
        now = now or self._drag or not self.isVisible()
        if self._tw is None and not now:
            self._tw = Tween(self, lambda _: self.update(), self._last)
        if self._tw is not None:
            self._tw.to(f, now=now)
        self._last = f

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h, k = self.width(), self.height(), 14
        f = self._tw.v if self._tw is not None else self._frac()
        y = h / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.tonal); p.drawRoundedRect(QRectF(0, y - 3, w, 6), 3, 3)
        p.setBrush(T.primary); p.drawRoundedRect(QRectF(0, y - 3, w * f, 6), 3, 3)
        x = min(max(0, w * f - k / 2), w - k)
        p.setPen(QPen(T.bg, 2)); p.drawEllipse(QRectF(x, y - k/2, k, k))

    # while pressed, a bubble above the knob shows the level; `fmt(value)` makes its text
    fmt = staticmethod(lambda v: f"{v}%")
    _bubble = None

    def _set_from(self, x):
        lo, hi = self.minimum(), self.maximum()           # the TV's own scale, not always 0–100
        self.setValue(lo + round(max(0, min(1, x / max(1, self.width()))) * (hi - lo)))
        self._show_bubble()

    def _show_bubble(self):
        if SlimSlider._bubble is None:
            b = QLabel(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint)
            b.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            b.setAlignment(Qt.AlignmentFlag.AlignCenter)
            SlimSlider._bubble = b
        b = SlimSlider._bubble
        b.setStyleSheet(f"background:{Theme.css(T.primary)};color:{Theme.css(T.on_primary)};border-radius:5px;"
                        "padding:2px 7px;font-weight:600")
        b.setText(self.fmt(self.value()))
        b.adjustSize()
        f = (self.value() - self.minimum()) / max(1, self.maximum() - self.minimum())
        knob = self.mapToGlobal(QPoint(round(min(max(5.5, self.width() * f), self.width() - 5.5)), 0))
        b.move(knob.x() - b.width() // 2, knob.y() - b.height() - 6)
        b.show(); b.raise_()

    # gentle: a press off the knob moves one step toward it (a stray click on the far end of a
    # volume bar is not 100 % at once); only the knob, taken and dragged, follows the pointer
    gentle = False

    def _on_knob(self, x) -> bool:
        return abs(x - self.width() * self._frac()) <= 12

    def mousePressEvent(self, e):
        x = e.position().x()
        if self.gentle and not self._on_knob(x):
            self._drag = False
            step = max(1, round((self.maximum() - self.minimum()) * 0.05))
            here = self.minimum() + self._frac() * (self.maximum() - self.minimum())
            self.setValue(self.value() + (step if x / max(1, self.width()) * (self.maximum() - self.minimum())
                                          + self.minimum() > here else -step))
            self._show_bubble()
            return
        self._drag = True
        self._set_from(x)
        self._follow(now=True)                            # also when the click changed nothing

    def mouseMoveEvent(self, e):
        if self.gentle and not self._drag:
            return
        self._set_from(e.position().x())

    let_go = None                     # called when a drag ends

    def mouseReleaseEvent(self, e):
        self._drag = False
        if SlimSlider._bubble is not None:
            SlimSlider._bubble.hide()
        super().mouseReleaseEvent(e)
        if self.let_go is not None:
            self.let_go()

    def hideEvent(self, e):
        self._drag = False                                # hidden under the finger: no release comes
        if SlimSlider._bubble is not None:
            SlimSlider._bubble.hide()
        super().hideEvent(e)

    def wheelEvent(self, e):
        e.ignore()  # the panel's wheel is the TV d-pad


class SlimProgress(QWidget):
    H = 4

    def __init__(self):
        super().__init__()
        self.value = 0.0
        self._tw = None
        self.setFixedHeight(self.H)

    def _step(self, v):
        self.value = v
        self.update()

    def set_value(self, v):
        """The bar glides to the new position; a hidden bar just takes it."""
        v = max(0.0, min(1.0, float(v)))
        if not self.isVisible():
            if self._tw is not None:
                self._tw.stop(); self._tw.v = v
            self._step(v)
            return
        if self._tw is None:
            self._tw = Tween(self, self._step, self.value, ms=320)
        self._tw.v = self.value
        self._tw.to(v)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        w, h = self.width(), self.H
        p.setBrush(T.tonal); p.drawRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        if self.value > 0:
            p.setBrush(T.primary); p.drawRoundedRect(QRectF(0, 0, max(h, w * self.value), h), h / 2, h / 2)


def _pixmap_bytes(pm: QPixmap) -> int:
    return pm.width() * pm.height() * 4


class Artwork(QWidget):
    nam = None
    cache = {}                         # url -> QPixmap: a cover seen once shows at once next time
    CACHE_MAX = 24
    CACHE_BYTES = 12 << 20             # 18 of YouTube's; a TV may name a 4K poster (32 MB drawn), 24 of those

    BTN = 28

    def __init__(self, height, on_refresh=None, on_click=None):
        super().__init__()
        self.setFixedHeight(height)
        self.pix = None
        self.url = None
        self._old = None               # the cover shown before: stays until the next one has loaded
        self._mix = None               # Tween 0→1: the new cover fades in over the old one
        self._loading = False
        self.on_refresh = on_refresh
        self.on_click = on_click      # a click on the picture (not the refresh button)
        self.click_ok = lambda: False  # () -> bool: is that click possible right now
        self.hover_live = False
        self.hover = False
        self.pressed = False
        self.angle = 0.0
        self.spin_until = 0.0
        self.spin = MO.Beat(self, self._tick)
        self.setMouseTracking(True)
        if Artwork.nam is None:
            Artwork.nam = QNetworkAccessManager()

    def _btn_rect(self):
        b = self.BTN
        return QRectF(self.width() - b - 8, 8, b, b)

    def _tick(self):
        busy = time.monotonic() < self.spin_until or getattr(self, "busy", lambda: False)()
        if not self.spin.moving:
            self.angle = 0                           # the arrow stands; dots in its place while busy
            if not busy:
                self.spin.stop()
        elif busy:
            self.angle = (self.angle + 9) % 360
        else:
            # ease to the next full turn, then stop
            rest = (360 - self.angle) % 360
            if rest < 10:
                self.angle = 0; self.spin.stop()
            else:
                self.angle += max(4, rest * 0.18)
        self.update()

    def start_spin(self):
        self.spin_until = time.monotonic() + 0.7
        self.spin.go()

    def mouseMoveEvent(self, e):
        h = self.on_refresh is not None and self._btn_rect().contains(e.position())
        hand = h or (self.on_click is not None and self.click_ok())
        if hand != self.hover_live and not h:
            self.hover_live = hand
            self.update()
        self.setCursor(Qt.CursorShape.PointingHandCursor if hand else Qt.CursorShape.ArrowCursor)
        self.setToolTip("" if h or not hand else "LIVE — экран ТВ вживую, управление мышью")
        if h != self.hover:
            self.hover = h
            self.update()

    def leaveEvent(self, e):
        self.hover = self.pressed = False
        self.update()

    def mousePressEvent(self, e):
        if self.on_refresh and self._btn_rect().contains(e.position()):
            self.pressed = True
            self.update()

    def mouseReleaseEvent(self, e):
        if self.pressed and self._btn_rect().contains(e.position()):
            self.start_spin()
            self.on_refresh()
        elif (not self.pressed and self.on_click and self.click_ok() and e.button() == Qt.MouseButton.LeftButton
              and self.rect().contains(e.position().toPoint())):
            self.on_click()
        self.pressed = False
        self.update()

    def _paint_button(self, p):
        r = self._btn_rect()
        if self.pressed:
            r = r.adjusted(1.2, 1.2, -1.2, -1.2)
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 95 if self.hover else 60), 1))
        p.setBrush(QColor(0, 0, 0, 150 if self.hover else 110))
        p.drawEllipse(r)
        c = r.center()
        if self.spin.isActive() and not self.spin.moving:
            MO.paint_dots(p, c, 6, 1.9, QColor("white"), self.spin.lit())
            return
        p.save()
        p.translate(c)
        p.rotate(self.angle)
        rad = r.width() * 0.25
        pen = QPen(QColor("white"), 1.9)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(-rad, -rad, 2 * rad, 2 * rad), 70 * 16, 290 * 16)
        # arrowhead at the arc's start (top, pointing clockwise)
        import math
        a = math.radians(70)
        tip = (rad * math.cos(a), -rad * math.sin(a))
        p.setBrush(QColor("white"))
        p.setPen(Qt.PenStyle.NoPen)
        head = QPainterPath()
        head.moveTo(tip[0] + 4.2, tip[1] + 0.4)
        head.lineTo(tip[0] - 1.6, tip[1] - 3.6)
        head.lineTo(tip[0] - 1.0, tip[1] + 3.4)
        head.closeSubpath()
        p.drawPath(head)
        p.restore()

    def set_url(self, url):
        if url == self.url:
            if url and self.pix is None and not self._loading:
                self._fetch(url, 0)        # it never came (the network dropped it): ask again
            return
        # the cover on screen stays until the next one has loaded: no flash of the empty card
        # between two videos. No cover at all (url None) empties it at once.
        if self.pix is not None:
            self._old = self.pix
        self.url, self.pix = url, None
        # artwork comes from TV metadata that any sender on the LAN sets; file:// would let
        # it point Windows at an SMB share (NTLM hash leak), so fetch http(s) only
        if not url or QUrl(url).scheme() not in ("http", "https"):
            self._old = None
            self.update()
            return
        hit = Artwork.cache.get(url)
        if hit is not None:
            self._show(hit)
            return
        self.update()
        self._fetch(url, 0)

    @classmethod
    def keep(cls, url, pm):
        """The covers seen last, as many as fit; the newest one whatever its size."""
        cls.cache.pop(url, None)
        room = cls.CACHE_BYTES - _pixmap_bytes(pm)
        while cls.cache and (len(cls.cache) >= cls.CACHE_MAX or sum(map(_pixmap_bytes, cls.cache.values())) > room):
            cls.cache.pop(next(iter(cls.cache)))
        cls.cache[url] = pm

    asked = set()                      # the replies still to come (_fetch)
    RETRY_MS = (400, 1500, 4000)       # a dropped connection is common behind VPNs and proxies

    def _fetch(self, url, attempt):
        self._loading = True
        req = QNetworkRequest(QUrl(url))
        req.setTransferTimeout(8000)
        reply = Artwork.nam.get(req)
        # held until it answers: reply and done() refer only to each other, and Python's garbage
        # collector took done() apart before Qt called it (a crash, seen on Linux without a network)
        Artwork.asked.add(reply)

        def done():
            Artwork.asked.discard(reply)
            pm = QPixmap()
            ok = pm.loadFromData(bytes(reply.readAll()))
            reply.deleteLater()
            if ok:
                Artwork.keep(url, pm)
                if self.url == url:
                    self._loading = False
                    self._show(pm)
                return
            if self.url != url:
                return                     # another cover is wanted by now: its own fetch runs
            if attempt < len(self.RETRY_MS):
                soon(self, self.RETRY_MS[attempt],
                           lambda: self.url == url and self.pix is None and self._fetch(url, attempt + 1))
                return
            self._loading = False
            self._old = None               # nothing came: the empty card, not the last video's cover
            self.update()                  # (set_url with the same address asks again on the next refresh)
        reply.finished.connect(done)

    def _show(self, pm):
        self.pix = pm
        self._scaled = None
        if self._mix is None:
            self._mix = Tween(self, lambda _: self.update(), 1.0, ms=220)
            self._mix.finished.connect(self._mixed)
        self._mix.v = 0.0
        self._mix.to(1.0, now=not self.isVisible())
        if self._mix.v >= 1.0:
            self._mixed()
        self.update()

    def _mixed(self):
        self._old = None
        self.update()

    def _fitted(self, pm, whole=False):
        """The picture scaled to fill the card (centre crop) or, `whole`, to fit inside it; kept
        until the size or picture changes."""
        key = (pm.cacheKey(), self.width(), self.height(), self.devicePixelRatioF(), whole)
        c = getattr(self, "_scaled", None)
        if c is None:
            c = self._scaled = {}
        if key not in c:
            if len(c) > 4:
                c.clear()
            k = self.devicePixelRatioF()
            out = pm.scaled(self.size() * k, Qt.AspectRatioMode.KeepAspectRatio if whole
                            else Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                            Qt.TransformationMode.SmoothTransformation)
            out.setDevicePixelRatio(k)
            c[key] = out
        return c[key]

    def _draw(self, p, src, r):
        pm = self._fitted(src)
        sx = (pm.width() / pm.devicePixelRatio() - r.width()) / 2
        sy = (pm.height() / pm.devicePixelRatio() - r.height()) / 2
        p.drawPixmap(QPointF(-sx, -sy), pm)
        # a square or upright cover (an album, a film's poster) would lose its top and bottom to
        # the crop: it is shown whole, over a darkened copy of itself that fills the card
        if src.height() > 0 and src.width() / src.height() < 1.3 and r.width() / max(1.0, r.height()) > 1.3:
            p.fillRect(r, QColor(0, 0, 0, 150))
            pm = self._fitted(src, whole=True)
            w, h = pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()
            p.drawPixmap(QPointF((r.width() - w) / 2, (r.height() - h) / 2), pm)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect())
        clip = QPainterPath(); clip.addRoundedRect(r, 8, 8)
        p.setClipPath(clip)
        mix = self._mix.v if self._mix is not None else 1.0
        back = self._old if (self._old is not None and (self.pix is None or mix < 1.0)) else None
        if back is not None:
            self._draw(p, back, r)
        if self.pix is not None and (mix >= 1.0 or back is not None):
            if mix < 1.0:
                p.setOpacity(mix)
            self._draw(p, self.pix, r)
            p.setOpacity(1.0)
        elif back is None:
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            # the empty card in the theme's own tones (it was one dark gradient, heavy on a light panel)
            g.setColorAt(0, Theme.mix(T.bg, T.fg, 0.09)); g.setColorAt(1, Theme.mix(T.bg, T.primary, 0.20))
            p.fillRect(r, g)
            c = r.center(); s = 11
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(T.fg_a(0.35))
            tri = QPainterPath(); tri.moveTo(c.x() - s*.6, c.y() - s); tri.lineTo(c.x() - s*.6, c.y() + s)
            tri.lineTo(c.x() + s, c.y()); tri.closeSubpath(); p.drawPath(tri)
            if self.pix is not None:                     # the first cover fades in over the empty card
                p.setOpacity(mix)
                self._draw(p, self.pix, r)
                p.setOpacity(1.0)
        if self.pix is not None or back is not None:
            # a soft shade under the LIVE mark and the refresh key: they stay readable on a bright cover
            for y0, y1, a in ((r.bottom(), r.bottom() - 64, 120), (r.top(), r.top() + 48, 70)):
                g = QLinearGradient(QPointF(0, y0), QPointF(0, y1))
                g.setColorAt(0, QColor(0, 0, 0, a)); g.setColorAt(1, QColor(0, 0, 0, 0))
                p.fillRect(QRectF(r.left(), min(y0, y1), r.width(), abs(y1 - y0)), g)
        if getattr(self, "dim", False) and self.pix:
            p.fillRect(r, QColor(0, 0, 0, 110))
        if self.on_click is not None and self.click_ok():
            self._paint_live(p)
        if self.on_refresh:
            self._paint_button(p)

    def _paint_live(self, p):
        """● LIVE in the bottom-left corner: a click on the picture shows the TV's screen."""
        p.setClipping(False)
        f = font(10, QFont.Weight.Bold)
        p.setFont(f)
        from PyQt6.QtGui import QFontMetricsF
        tw = QFontMetricsF(f).horizontalAdvance("LIVE")
        box = QRectF(8, self.height() - 8 - 22, tw + 28, 22)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 170 if self.hover_live else 125))
        p.drawRoundedRect(box, 11, 11)
        p.setBrush(QColor("#ff453a"))
        p.drawEllipse(QPointF(box.left() + 11, box.center().y()), 3.6, 3.6)
        p.setPen(QColor("white"))
        p.drawText(QRectF(box.left() + 19, box.top(), tw + 4, box.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "LIVE")


def _lerp(a: QColor, b: QColor, t: float) -> QColor:
    """Theme.mix with the alpha too (an outline key's clear fill → its hover fill)."""
    f = lambda x, y: x + (y - x) * t
    return QColor.fromRgbF(f(a.redF(), b.redF()), f(a.greenF(), b.greenF()), f(a.blueF(), b.blueF()),
                           f(a.alphaF(), b.alphaF()))


_SQUIRCLE: dict = {}


def key_path(r: QRectF) -> QPainterPath:
    """The key's outline in T.key_shape: round (a circle, a capsule when wide), squircle, square."""
    w, h = r.width(), r.height()
    m = min(w, h)
    path = QPainterPath()
    shape = T.key_shape
    if shape == "squircle" and abs(w - h) < 1:
        pts = _SQUIRCLE.get(round(m * 4))
        if pts is None:
            pts = _SQUIRCLE[round(m * 4)] = []
            for i in range(72):                  # |x|^4 + |y|^4 = 1
                a = i * math.pi / 36
                c, s_ = math.cos(a), math.sin(a)
                pts.append(QPointF(math.copysign(abs(c) ** .5, c) * m / 2, math.copysign(abs(s_) ** .5, s_) * m / 2))
        path.addPolygon(QPolygonF(pts))
        path.closeSubpath()
        path.translate(r.center())
    else:
        path.addRoundedRect(r, key_radius(m), key_radius(m))
    return path


def key_radius(h: float) -> float:
    """The corner radius of a key `h` px high in T.key_shape (for a style sheet beside the keys)."""
    return h * {"squircle": .34, "square": .14}.get(T.key_shape, .5)


def key_line(acc: bool = False) -> float:
    """The outline's width in T.key_style: contrast draws a firm 2 px edge, glass a hairline."""
    st = T.key_style
    return 2.0 if st == "contrast" else 1.0 if st == "glass" else 2.5 if acc else 1.5


def key_colors(acc: bool = False, quiet: bool = False):
    """A key's colours at rest in T.key_style: (fill, text, hover fill, pressed fill, pressed text,
    outline or None). `quiet`: an arrow on the pad's ring, which the ring itself already marks
    (filled / soft / contrast keep it flat there, so OK stands out)."""
    st, clear, line = T.key_style, QColor(0, 0, 0, 0), None
    down, on_down = T.primary, T.on_primary
    if st == "filled" and not (quiet and not acc):
        bg, fg = T.primary, T.on_primary
        hv, down = Theme.mix(bg, fg, 0.12), Theme.mix(bg, fg, 0.28)
    elif st == "ghost" and acc:
        bg, fg, hv = T.tonal, T.primary, T.tonal_hover
    elif st in ("outline", "ghost"):
        bg, fg = clear, (T.primary if acc else T.fg)
        hv = T.fg_a(0.08) if st == "outline" else T.tonal
        if st == "outline":
            line = T.primary if acc else T.outline
    elif st == "soft":
        if acc:
            bg, fg = T.primary_container, T.on_primary_container
        elif quiet:
            bg, fg = clear, T.fg
        else:
            bg, fg = soft_fill(), T.fg
        hv = Theme.mix(bg, fg, 0.08) if bg.alpha() else T.fg_a(0.08)
    elif st == "glass":
        if acc:
            bg, fg, line = T.acc_a(0.24), T.fg, T.acc_a(0.6)
        else:
            bg, fg, line = glass_fill(), T.fg, T.fg_a(0.16 if T.dark else 0.13)
        hv = _lerp(bg, T.fg_a(0.16), 0.6) if T.dark else _lerp(bg, QColor(255, 255, 255, 235), 0.7)
    elif st == "contrast":
        down, on_down = T.fg, T.bg
        if acc:
            bg, fg = T.fg, T.bg
            hv, down, on_down = Theme.mix(T.fg, T.bg, 0.18), T.primary, T.on_primary
        else:
            bg, fg = (clear if quiet else T.bg), T.fg
            line = None if quiet else T.fg
            hv = Theme.mix(T.bg, T.fg, 0.16)
    else:
        bg, fg = (T.primary_container, T.on_primary_container) if acc else (T.tonal, T.on_tonal)
        hv = Theme.mix(bg, fg, 0.10) if acc else T.tonal_hover
    return bg, fg, hv, down, on_down, line


def soft_fill() -> QColor:
    """Soft keys stand a little above the window: a shade lighter than it (white in the light theme)."""
    return Theme.mix(T.surface2, QColor("white"), 0.05) if T.dark else Theme.mix(T.bg, QColor("white"), 0.85)


def glass_fill() -> QColor:
    return QColor(255, 255, 255, 20) if T.dark else QColor(255, 255, 255, 150)


def paint_body(p: QPainter, r: QRectF, bg: QColor, line: QColor | None, lw: float = 1.5, prs: float = 0.0,
               st: str | None = None):
    """A key's (or the pad ring's) body in `r`, T.key_shape, with what its style adds: soft
    stands on a soft shadow that goes as it is pressed in, glass has light on its top half."""
    st = st or T.key_style
    filled = bg.alpha() > 0
    if st == "soft" and filled:
        r = r.adjusted(1, 0.5, -1, -2.5)                 # room for the shadow inside the widget
        p.setPen(Qt.PenStyle.NoPen)
        k = (1.8 if T.dark else 1.0) * (1 - prs)
        for dy, grow, a in ((2.2, 1.2, 0.05), (1.5, 0.6, 0.08), (0.8, 0.0, 0.12)):
            if k > 0:
                p.setBrush(QColor(0, 0, 0, round(255 * min(1.0, a * k))))
                p.drawPath(key_path(r.adjusted(-grow, -grow + dy, grow, grow + dy)))
    if line is not None and line.alpha() > 0:
        r = r.adjusted(lw / 2, lw / 2, -lw / 2, -lw / 2)
    path = key_path(r)
    p.setPen(QPen(line, lw) if line is not None and line.alpha() > 0 else Qt.PenStyle.NoPen)
    p.setBrush(bg if filled else Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    if filled and st in ("soft", "glass"):
        g = QLinearGradient(r.topLeft(), QPointF(r.left(), r.top() + r.height() * 0.6))
        top = (0.10 if st == "glass" else 0.07) if T.dark else (0.55 if st == "glass" else 0.8)
        g.setColorAt(0, QColor(255, 255, 255, round(255 * top * (1 - 0.6 * prs))))
        g.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(QPen(g, 1.0)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(key_path(r.adjusted(0.5, 0.5, -0.5, -0.5)))     # a lit top edge
        if st == "glass":
            g.setColorAt(0, QColor(255, 255, 255, round(255 * top * 0.5)))
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(g)
            p.drawPath(path)


def paint_key(p: QPainter, w: QWidget, bg: QColor, line: QColor | None, prs: float = 0.0, lw: float = 1.5):
    """A key's body in T.key_shape; `prs` (0..1) shrinks it a little while pressed."""
    r = QRectF(w.rect())
    if prs > 0 and motion():
        k = 1 - 0.06 * prs
        p.translate(r.center()); p.scale(k, k); p.translate(-r.center())
    paint_body(p, r, bg, line, lw, prs)


def state_colors(w, bg, fg, hv, down, on_down, line):
    """The key's rest colours moved to hover and press, as its Tint stands now."""
    if w.isDown() or w.isChecked():
        return down, on_down, None
    t = w._tint
    if t.hov > 0 and w.isEnabled():
        bg = _lerp(bg, hv, t.hov)
    if t.prs > 0:
        bg, fg = _lerp(bg, down, t.prs), _lerp(fg, on_down, t.prs)
        if line is not None:
            line = _lerp(line, QColor(0, 0, 0, 0), t.prs)
    return bg, fg, line


class KeyButton(QPushButton):
    """D-pad / power key in the chosen look (T.key_style, T.key_shape; a tonal circle by
    default), the accent itself while pressed, like the phone app. Painted here, no style
    sheet: forty of them made the panel slower to open.

    `repeat=True` holds like a real remote (auto-fire while pressed) — used for
    the arrow keys so laptop hold-to-scroll through TV menus works.
    """
    def __init__(self, glyph_name=None, text=None, size=30, accented=False, on=None, repeat=False):
        super().__init__()
        self.base = size
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.accented = accented
        self.worded = False                  # its word stands beside the icon (WideKey's look)
        self.on_ring = False                 # an arrow of a DPadRing: the ring draws it and takes its presses
        self._tint = Tint(self)
        self._glyph = glyph_name
        if glyph_name:
            self.setIcon(glyph(glyph_name, 16, T.fg, ARROW_WEIGHT if glyph_name in _ARROWS else 1.7))
        else:
            self.setText(text)
        self.set_scale(1.0)
        if on:
            if repeat:
                # Fire on press and keep sending while held (no clicked — that would double-fire)
                self.setAutoRepeat(True)
                self.setAutoRepeatDelay(350)
                self.setAutoRepeatInterval(110)
                self.pressed.connect(on)
                if isinstance(on, VK.Key):           # it tells a new press from a repeat
                    self.released.connect(lambda: self.isDown() or on.let_go())
            else:
                self.clicked.connect(on)

    def hideEvent(self, e):
        if self.isDown():                    # hidden while held: no release comes, the repeat went on
            self.setDown(False)
        super().hideEvent(e)

    def set_scale(self, k: float):
        """Key size S / M / L (the panel layout): the same key, `k` times its own size."""
        size = round(self.base * k)
        self.setFixedSize(size, size)
        if self.text():
            self.setFont(font(size * .3, QFont.Weight.DemiBold))
        else:
            k = .7 if self._glyph in _ARROWS else .5    # a chevron is thin: at half the key it got lost
            self.setIconSize(QSize(int(size * k), int(size * k)))

    def colors(self) -> tuple[QColor, QColor, QColor | None]:
        """(fill, text, outline) for the key's state right now, in T.key_style."""
        return state_colors(self, *key_colors(self.accented, isinstance(self.parent(), DPadRing)))

    def setDown(self, down):
        super().setDown(down)
        self._tint.press(down)
        if self.on_ring:
            self.parent().arrow_down(self, down)

    def paintEvent(self, e):
        if self.on_ring:                     # its quarter of the ring is drawn by the ring
            return
        if self.worded:
            return WideKey.paintEvent(self, e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.45)
        bg, fg, line = self.colors()
        paint_key(p, self, bg, line, self._tint.prs, key_line(self.accented))
        ic = self.icon()
        if not ic.isNull():
            sz = self.iconSize()
            pm = tinted(ic, sz.width(), sz.height(), fg, self.devicePixelRatioF())
            w = pm.width() / pm.devicePixelRatio(); h = pm.height() / pm.devicePixelRatio()
            p.drawPixmap(QPointF((self.width() - w) / 2, (self.height() - h) / 2), pm)
        elif self.text():
            p.setPen(fg)
            f = self.font()
            room, tw = self.width() - 6, QFontMetrics(f).horizontalAdvance(self.text())
            if tw > room > 0 and f.pixelSize() > 0:          # "OK" in another language ("موافق"): smaller, whole
                f = QFont(f)
                f.setPixelSize(max(8, f.pixelSize() * room // tw))
            p.setFont(f)
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
        p.end()


class PowerKey(KeyButton):
    """The power key: red on a faint red disc, apart from its neighbours. With a red or pink
    accent every key around is reddish too, so there it is the one solid key: white on deep red."""
    RED = QColor(0xE5, 0x48, 0x4D)
    DEEP = QColor(0xB4, 0x23, 0x18)

    def __init__(self, size=32, on=None):
        super().__init__("power", size=size, on=on)

    def colors(self):
        if self.isDown():
            return self.RED, QColor("white"), None
        st, h = T.key_style, self._tint.hov               # hover eased, like its neighbours
        red = lambda a: QColor(self.RED.red(), self.RED.green(), self.RED.blue(), round(255 * a))
        if T.reddish:
            if st == "filled":                            # the keys are solid red themselves: an outlined one
                return _lerp(T.bg, red(0.16), h), self.DEEP if not T.dark else self.RED, self.RED
            return Theme.mix(self.DEEP, QColor("white"), 0.10 * h), QColor("white"), None
        if st == "filled":
            return Theme.mix(self.RED, Theme.mix(self.RED, QColor("white"), 0.12), h), QColor("white"), None
        if st == "soft":
            return _lerp(soft_fill(), Theme.mix(soft_fill(), self.RED, 0.14), h), self.RED, None
        if st == "glass":
            return red(0.12 + 0.10 * h), self.RED, red(0.5)
        if st == "contrast":
            return _lerp(T.bg, red(0.22), h), self.RED, self.RED
        if st == "tonal":
            return red(0.16 + 0.10 * h), self.RED, None
        return red(0.12 * h), self.RED, (self.RED if st == "outline" else None)


class WideKey(KeyButton):
    """Back / Home under the ring: a capsule with the key's icon and name, as on the phone.
    A named target twice as wide as the round key, and it reads without a tooltip."""
    def __init__(self, glyph_name, text, width=96, height=30, on=None):
        self.base_w = width
        super().__init__(glyph_name, size=height, on=on)
        self.setText(text)
        self.set_scale(1.0)

    def set_scale(self, k: float):
        h = round(self.base * k)
        self.setFixedSize(round(self.base_w * k), h)
        self.setFont(font(max(9.0, h * .37), QFont.Weight.DemiBold))
        self.setIconSize(QSize(int(h * .5), int(h * .5)))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.45)
        bg, fg, line = self.colors()
        paint_key(p, self, bg, line, self._tint.prs, key_line())
        p.setFont(self.font())
        sz = self.iconSize()
        tw = p.fontMetrics().horizontalAdvance(self.text())
        gap = round(self.height() * .2)
        x = (self.width() - sz.width() - gap - tw) / 2
        pm = tinted(self.icon(), sz.width(), sz.height(), fg, self.devicePixelRatioF())
        p.drawPixmap(QPointF(x, (self.height() - sz.height()) / 2), pm)
        p.setPen(fg)
        p.drawText(QRectF(x + sz.width() + gap, 0, tw + 2, self.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        p.end()


def ring_quarter(dx: float, dy: float, inner: float, outer: float | None = None) -> str | None:
    """The arrow whose quarter of the ring holds the point (dx, dy) from the ring's centre: each is
    a 90° sector, "up" from -135° to -45° (y grows down), and so on clockwise. None inside OK
    (`inner`) or past the rim (`outer`, when given)."""
    d2 = dx * dx + dy * dy
    if d2 < inner * inner or (outer is not None and d2 > outer * outer):
        return None
    if abs(dx) > abs(dy):
        return "right" if dx > 0 else "left"
    return "down" if dy > 0 else "up"


def rim_radius(shape: str, deg: float, half: float) -> float:
    """How far from the centre the edge of a key `half` px each way in `shape` (key_path's: a circle,
    the |x|^4 + |y|^4 squircle, a square with corners rounded 0.14 of its size) is at `deg` degrees."""
    t = math.radians(deg)
    c, s_ = abs(math.cos(t)), abs(math.sin(t))
    if shape == "squircle":
        return half / (c ** 4 + s_ ** 4) ** 0.25
    if shape != "square":
        return half
    rad = 0.28 * half                       # key_radius(2 * half) for a square key
    rho = half / max(c, s_)                 # on the flat side
    k = half - rad                          # the corner's circle: centre (k, k), radius rad
    if rho * c > k and rho * s_ > k:        # past where the corner starts to round: on its arc
        b = c * k + s_ * k
        rho = b + math.sqrt(max(0.0, b * b - 2 * k * k + rad * rad))
    return rho


def ring_sector(shape: str, angle: float, half: float, ok_half: float, gap: float,
                gap_deg: float = 2.5, corner: float = 3.0, n: int = 40) -> list:
    """One quarter of the d-pad ring as path steps from the centre: ("M"|"L", x, y) and ("Q", cx, cy,
    x, y). Outside it runs along the ring's own edge `gap` px in, inside around OK's edge `gap` px
    out (both in `shape`), its sides are radial `gap_deg` degrees off the quarter's ends, and its
    four corners are rounded by `corner` px."""
    a0, a1 = angle - 45 + gap_deg, angle + 45 - gap_deg
    out = lambda a: rim_radius(shape, a, half) - gap
    inn = lambda a: rim_radius(shape, a, ok_half) + gap
    pt = lambda a, r: (r * math.cos(math.radians(a)), r * math.sin(math.radians(a)))
    rc = max(0.0, min(corner, (out(a0) - inn(a0)) / 3))
    do = math.degrees(rc / out(a0))         # the corner's length along the outer edge, in degrees
    di = math.degrees(rc / inn(a0))
    steps = [("M", *pt(a0, out(a0) - rc)), ("Q", *pt(a0, out(a0)), *pt(a0 + do, out(a0 + do)))]
    for i in range(1, n):
        a = a0 + do + (a1 - a0 - 2 * do) * i / n
        steps.append(("L", *pt(a, out(a))))
    steps += [("L", *pt(a1 - do, out(a1 - do))), ("Q", *pt(a1, out(a1)), *pt(a1, out(a1) - rc)),
              ("L", *pt(a1, inn(a1) + rc)), ("Q", *pt(a1, inn(a1)), *pt(a1 - di, inn(a1 - di)))]
    for i in range(1, n):
        a = a1 - di - (a1 - a0 - 2 * di) * i / n
        steps.append(("L", *pt(a, inn(a))))
    steps += [("L", *pt(a0 + di, inn(a0 + di))), ("Q", *pt(a0, inn(a0)), *pt(a0, inn(a0) + rc))]
    return steps


class PowerWide(WideKey):
    """The power key with its name, in the power key's red."""
    RED, DEEP = PowerKey.RED, PowerKey.DEEP
    colors = PowerKey.colors


class DPadRing(QWidget):
    """Round pad like a physical remote: one ring around OK, the arrows chevrons on it. Anywhere
    in a quarter of the ring is that arrow; the quarter under the mouse lights up, the one held
    (mouse, or the same key from the keyboard) takes the accent. The four arrows stay KeyButtons
    under the chevrons — tooltips, the keyboard's flash, the accessible names — but the ring
    draws them and takes their presses."""
    ANGLE = {"up": -90.0, "right": 0.0, "down": 90.0, "left": 180.0}
    GAP = 2.5                                  # degrees left blank on each side of a quarter

    def __init__(self, up, down, left, right, ok, diameter=140):
        super().__init__()
        self.base = diameter
        self._k = 1.0
        self._keys = ((up, 0, -1), (down, 0, 1), (left, -1, 0), (right, 1, 0), (ok, 0, 0))
        for b, _, _ in self._keys:
            b.setParent(self)
        self._arrows = {"up": up, "down": down, "left": left, "right": right}
        self._name = {id(b): n for n, b in self._arrows.items()}
        for b in self._arrows.values():
            b.on_ring = True
            b.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        step = lambda _: self.update()
        self._hov = {n: Tween(self, step, ms=120) for n in self._arrows}
        self._prs = {n: Tween(self, step, ms=180) for n in self._arrows}
        self._hover = None
        self.set_scale(1.0)
        self._held = None
        self._rep = QTimer(self)
        self._rep.setInterval(110)          # same hold-to-repeat as the arrow dots
        self._rep.timeout.connect(lambda: self._held and self._held.pressed.emit())
        # the wait before the repeat: one timer, stopped on release. A singleShot per press outlived
        # a quick tap, and on the next tap of the same arrow it started the repeat early: a short
        # second tap sent its key twice
        self._delay = QTimer(self, singleShot=True, interval=350)
        self._delay.timeout.connect(lambda: self._held is not None and self._rep.start())
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_scale(self, k: float):
        """The ring and its keys at `k` times their size (key size S / M / L)."""
        self._k = k
        d = round(self.base * k)
        self.setFixedSize(d, d)
        c = d / 2
        for b, _, _ in self._keys:
            b.set_scale(k)
        r = self._arrow_r()
        for b, dx, dy in self._keys:
            b.move(round(c + dx * r - b.width() / 2), round(c + dy * r - b.height() / 2))
        self._ok_r = self._keys[-1][0].width() / 2

    def _arrow_r(self) -> float:
        """The chevrons' distance from the centre: in the middle of the band between OK and the rim."""
        return self.width() / 2 - 22 * self._k

    def _sector(self, pos):
        """Like a real d-pad, the whole quarter of the ring is the key, not just the chevron."""
        if not key_path(QRectF(self.rect())).contains(QPointF(pos)):
            return None                         # a square ring's corners are in it, a round one's not
        c = self.width() / 2
        name = ring_quarter(pos.x() - c, pos.y() - c, self._ok_r)
        return self._arrows[name] if name else None

    def arrow_down(self, b, down):
        """An arrow went down or up (the mouse here, or its key on the keyboard): its quarter lights."""
        n = self._name.get(id(b))
        if n:
            self._prs[n].to(1.0 if down else 0.0, now=down)

    def _set_hover(self, name):
        if name == self._hover:
            return
        if self._hover:
            self._hov[self._hover].to(0.0)
        self._hover = name
        if name:
            self._hov[name].to(1.0)

    def mouseMoveEvent(self, e):
        b = self._sector(e.position())
        self._set_hover(self._name.get(id(b)) if b is not None else None)
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        self._set_hover(None)
        super().leaveEvent(e)

    def event(self, e):
        if e.type() == QEvent.Type.ToolTip:       # each quarter is its arrow's own tooltip
            from PyQt6.QtWidgets import QToolTip
            b = self._sector(QPointF(e.pos()))
            if b is not None and b.toolTip():
                QToolTip.showText(e.globalPos(), b.toolTip(), self)
            else:
                QToolTip.hideText()
                e.ignore()
            return True
        return super().event(e)

    def mousePressEvent(self, e):
        b = self._sector(e.position())
        if b is None:
            return super().mousePressEvent(e)
        self._held = b
        b.setDown(True)
        b.pressed.emit()                     # arrows act on press, like the dots themselves
        self._delay.start()

    def _let_go(self):
        if self._held is not None:
            b, self._held = self._held, None
            self._rep.stop()
            self._delay.stop()
            b.setDown(False)
            b.released.emit()

    def mouseReleaseEvent(self, e):
        self._let_go()
        super().mouseReleaseEvent(e)

    def hideEvent(self, e):
        self._let_go()
        self._set_hover(None)
        super().hideEvent(e)

    def quarter_path(self, name: str) -> QPainterPath:
        """The quarter around the arrow's angle: a sector of the ring from just outside OK to just
        inside the rim, both edges following the keys' shape, GAP degrees left on each side."""
        k = self._k
        c = QRectF(self.rect()).center()
        path = QPainterPath()
        for st in ring_sector(T.key_shape, self.ANGLE[name], self.width() / 2, self._ok_r,
                              2.5 * k, self.GAP, 3 * k):
            pts = [QPointF(c.x() + st[i], c.y() + st[i + 1]) for i in range(1, len(st), 2)]
            if st[0] == "M":
                path.moveTo(pts[0])
            elif st[0] == "L":
                path.lineTo(pts[0])
            else:
                path.quadTo(pts[0], pts[1])
        path.closeSubpath()
        return path

    def _body(self, p, r):
        """The ring in the keys' look: tonal / filled a soft disc, soft raised, glass see-through,
        outline / contrast a line, "no fill" a faint disc (the quarters need something to sit on)."""
        st = T.key_style
        clear = QColor(0, 0, 0, 0)
        if st == "ghost":
            paint_body(p, r, T.fg_a(0.04), None, st="tonal")
        elif st == "outline":
            paint_body(p, r, clear, T.outline, 1.5)
        elif st == "contrast":
            paint_body(p, r, clear, T.fg, 2.0)
        elif st == "glass":
            paint_body(p, r, T.fg_a(0.04) if T.dark else QColor(255, 255, 255, 90), T.fg_a(0.10), 1.0)
        elif st == "soft":
            paint_body(p, r, soft_fill(), None)
        else:
            paint_body(p, r, T.surface1, None, st="tonal")

    def quarter_colors(self, name: str) -> tuple[QColor, QColor]:
        """(the quarter's fill, the chevron's colour) as its hover and press stand now. High
        contrast presses in solid text colour, as its keys do; the rest take the accent at 28 %."""
        hov, prs = self._hov[name].v, self._prs[name].v
        if not self.isEnabled():
            hov = 0.0
        hi = T.key_style == "contrast"
        fill = T.fg_a((0.14 if hi else 0.07) * hov)
        ink = T.fg if hi else _lerp(T.fg_a(0.66), T.fg, hov)
        if prs > 0:
            fill = _lerp(fill, T.fg if hi else T.acc_a(0.28), prs)
            ink = _lerp(ink, T.bg if hi else T.primary, prs)
        return fill, ink

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.45)
        self._body(p, QRectF(self.rect()))
        c = self.width() / 2
        r = self._arrow_r()
        dpr = self.devicePixelRatioF()
        for name, b in self._arrows.items():
            fill, ink = self.quarter_colors(name)
            if fill.alpha() > 0:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(fill)
                p.drawPath(self.quarter_path(name))
            s = b.iconSize().width()
            if motion():
                s = round(s * (1 - 0.12 * self._prs[name].v))       # pressed in, a little
            pm = tinted(b.icon(), s, s, ink, dpr)
            w = pm.width() / pm.devicePixelRatio()
            h = pm.height() / pm.devicePixelRatio()
            t = math.radians(self.ANGLE[name])
            p.drawPixmap(QPointF(c + r * math.cos(t) - w / 2, c + r * math.sin(t) - h / 2), pm)
        p.end()


def build_dpad(key, play=None):
    """D-pad block: the ring, and under it Back and Home as wide named keys (the same
    arrangement as the phone remote), with Pause between them where `play` is given. `key(name)`
    returns the callback for a TV key. Returns (widget, {name: button})."""
    up = KeyButton("up", size=34, on=key("up"), repeat=True); up.setToolTip("Вверх  (↑ / W)")
    down = KeyButton("down", size=34, on=key("down"), repeat=True); down.setToolTip("Вниз  (↓ / S)")
    left = KeyButton("left", size=34, on=key("left"), repeat=True); left.setToolTip("Влево  (← / A)")
    right = KeyButton("right", size=34, on=key("right"), repeat=True); right.setToolTip("Вправо  (→ / D)")
    ok = KeyButton(text="OK", size=44, accented=True, on=key("ok")); ok.setToolTip("OK  (Enter / Space)")
    back = WideKey("back", "Назад", on=key("back")); back.setToolTip("Назад  (Backspace / Delete)")
    home = WideKey("home", "Домой", on=key("home")); home.setToolTip("Домой  (Home / H)")
    w = QWidget()
    col = QVBoxLayout(w); col.setContentsMargins(12, 8, 12, 4); col.setSpacing(8)
    col.addWidget(DPadRing(up, down, left, right, ok), 0, Qt.AlignmentFlag.AlignHCenter)
    row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(8)
    row.addStretch(1)
    row.addWidget(back)
    keys = {"up": up, "down": down, "left": left, "right": right, "ok": ok, "back": back, "home": home}
    if play is not None:
        b = keys["play_pause"] = KeyButton("playpause", size=32, on=play)
        b.setToolTip(tr("Пауза / Играть") + "  (P)")
        row.addWidget(b)
    row.addWidget(home)
    row.addStretch(1)
    col.addLayout(row)
    return w, keys


class KeyboardRow(QWidget):
    """Under the arrows, as on the Mac: one switch that says what it switches. Does this computer's
    keyboard move the TV? The arrow keys and W A S D both do."""
    TIP = ("Стрелки или W A S D — ход, Enter или E — OK, Backspace или Q — назад, H — домой, "
           "Пробел — пауза, + / − — громкость, M — без звука.")

    def __init__(self, on, changed, margins=(EDGE_KEY, 7, EDGE_KEY, 3), now=None, slim=False, width=0):
        """`now`: the wordings of what the keyboard does at the moment, the longest first; `slim`: one line.
        `width`: the row's own, when it is fixed: a second line too long beside the switch goes under it, whole."""
        super().__init__()
        import fling_settings
        fling_settings.F = sys.modules[__name__]
        self._now = now or (lambda: Panel._KB_TEXT["all"][-1:] if self.sw.isChecked() else Panel._KB_TEXT["off"])
        out = QHBoxLayout(self); out.setContentsMargins(*margins)
        self.card = QWidget()
        self.card.setObjectName("kbcard")
        self.card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.card.setStyleSheet(f"QWidget#kbcard{{background:{Theme.css(T.surface1)};border-radius:8px}}")
        self.card.setCursor(Qt.CursorShape.PointingHandCursor)
        self.card.mousePressEvent = lambda e: self.sw.click()       # the whole row is the button
        out.addWidget(self.card)
        self.sw = fling_settings.Toggle(on)
        fm = QFontMetrics(font(10.5))
        under = width and width - 8 - 6 - 20 - 7 * 2 - self.sw.sizeHint().width() < max(
            fm.horizontalAdvance(tr(t)) for t in (Panel._KB_TEXT["all"][-1], *Panel._KB_TEXT["off"]))
        h = QHBoxLayout()
        h.setSpacing(7)
        box = QVBoxLayout(self.card)
        box.setContentsMargins(8, 4, 6, 4); box.setSpacing(0)
        box.addLayout(h)
        self.icon = QLabel()
        self.icon.setFixedSize(20, 20)
        self.icon.setStyleSheet("background:transparent")
        h.addWidget(self.icon)
        self.sw.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.sw.setAccessibleName(tr("Управлять с клавиатуры"))
        self.sw.clicked.connect(lambda _=False: changed(self.sw.isChecked()))
        self.sw.toggled.connect(lambda _: self._sync())
        words = QVBoxLayout(); words.setContentsMargins(0, 0, 0, 0); words.setSpacing(0)
        self.text = OneLine(12, T.fg, QFont.Weight.DemiBold)
        self.text.setText("Управлять с клавиатуры", ("Клавиатура",))
        words.addWidget(self.text)
        self.sub = None
        if not slim:
            self.sub = OneLine(10.5, T.fg_a(0.65))
            (box if under else words).addWidget(self.sub)
        h.addLayout(words, 1); h.addWidget(self.sw)
        self.setToolTip(self.TIP)
        self.sw.setToolTip(self.TIP)
        self._sync()

    def _sync(self):
        self.icon.setPixmap(glyph("keyboard", 20, T.accent if self.sw.isChecked() else T.fg_a(0.45))
                            .pixmap(QSize(20, 20), self.icon.devicePixelRatioF()))
        if self.sub is not None:
            first, *rest = self._now()
            self.sub.setText(first, rest)

    def set_on(self, on: bool):
        if self.sw.isChecked() != on:
            self.sw.setChecked(on)
        self._sync()                                  # "remote's keys only" is on, too

    def say(self, text: str = ""):
        """A short note in the row's place ("that key does nothing"), then its name again."""
        self.text.setText(text or "Управлять с клавиатуры", () if text else ("Клавиатура",))


def key_bar(*keys):
    """Compact row of round icon buttons: keys = (glyph, tooltip, callback, size, accented)."""
    w = QWidget()
    lay = QHBoxLayout(w); lay.setContentsMargins(12, 8, 12, 6); lay.setSpacing(10)
    lay.addStretch(1)
    out = []
    for g, tip, fn, size, acc in keys:
        b = KeyButton(g, size=size, accented=acc, on=fn)
        b.setToolTip(tip)
        lay.addWidget(b)
        out.append(b)
    lay.addStretch(1)
    w.keys = out
    return w


def player_bar(*keys):
    """key_bar for what plays: the last two keys are Stop, at the right edge, and "cast this tab", at
    the left one; the rest stand between them with Pause in the panel's middle, whichever are hidden."""
    w = key_bar(*keys)
    lay = w.layout()
    stop, cast = w.keys[-2:]
    mid = QHBoxLayout(); mid.setContentsMargins(6, 0, 6, 0); mid.setSpacing(lay.spacing())
    for b in w.keys[:-2]:
        mid.addWidget(b)
    while lay.count():                             # key_bar's own stretches
        lay.takeAt(0)
    lay.setContentsMargins(EDGE_KEY, 8, EDGE_KEY, 6)
    side = max(stop.width(), cast.width())
    grid = QGridLayout(); grid.setContentsMargins(0, 0, 0, 0); grid.setHorizontalSpacing(0)
    for col, b, at in ((0, cast, Qt.AlignmentFlag.AlignLeft), (2, stop, Qt.AlignmentFlag.AlignRight)):
        grid.setColumnStretch(col, 1); grid.setColumnMinimumWidth(col, side)
        grid.addWidget(b, 0, col, at | Qt.AlignmentFlag.AlignVCenter)
    grid.addLayout(mid, 0, 1)
    lay.addLayout(grid, 1)
    return w


class KeyPill(TonalButton):
    """A key with a word (and an icon) on it, in the keys' look (T.key_style, T.key_shape) like
    Back and Home: the volume keys, Keyboard, the remote's word keys. A capsule when the keys are
    round. A style sheet of the caller's own (the red microphone) still draws instead."""
    def __init__(self, text="", pad="padding:0 10px;"):
        super().__init__(8, pad)
        self.setProperty("ownRing", True)
        self.setText(text)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, e):
        if not self._own:
            return QPushButton.paintEvent(self, e)
        bg, fg, line = state_colors(self, *key_colors(self.accent))
        if not self.isEnabled():
            fg = QColor(fg); fg.setAlphaF(fg.alphaF() * 0.4)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.save()
        paint_key(p, self, bg, line, self._tint.prs, key_line(self.accent))
        p.restore()
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        opt.palette.setColor(QPalette.ColorRole.ButtonText, fg)
        if not opt.icon.isNull():
            sz = opt.iconSize
            opt.icon = QIcon(tinted(opt.icon, sz.width(), sz.height(), fg, self.devicePixelRatioF()))
        self.style().drawControl(QStyle.ControlElement.CE_PushButton, opt, p, self)
        if self.hasFocus() and opt.state & QStyle.StateFlag.State_KeyboardFocusChange:
            p.setPen(QPen(T.accent, 1.5)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(key_path(QRectF(self.rect()).adjusted(1, 1, -1, -1)))
        p.end()

    def hideEvent(self, e):
        if self.isDown():                    # hidden while held: no release comes, the repeat went on
            self.setDown(False)
        super().hideEvent(e)


class Pill(KeyPill):
    def __init__(self, glyph_name, text, on, repeat=False):
        super().__init__(text)
        self.setIcon(glyph(glyph_name, 16, T.on_tonal))      # repainted in the key's text colour
        self.setIconSize(QSize(15, 15))
        self.setFont(font(11))
        self.setFixedHeight(26)
        if repeat:
            self.setAutoRepeat(True)
            self.setAutoRepeatDelay(350)
            self.setAutoRepeatInterval(90)
            self.pressed.connect(on)
        else:
            self.clicked.connect(on)


class Chip(TonalButton):
    def __init__(self, text, on):
        super().__init__(6)
        self.setText(text)
        self.setFixedHeight(24)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.clicked.connect(on)
        self.set_active(False)

    def set_active(self, a):
        self.setFont(font(10.5, QFont.Weight.DemiBold if a else QFont.Weight.Normal))
        self.set_accent(a)


class TypeEdit(QLineEdit):
    """The field whose text goes to the TV. Enter held down is one Enter, letters an input method is
    still composing are not text yet, and the TV's own text comes in without moving the caret."""
    left = pyqtSignal(bool)                         # False: the keyboard left it, True: it is back

    def __init__(self):
        super().__init__()
        self._composing, self._later = "", None

    def before(self) -> str:
        """The text before the caret. Qt counts in UTF-16, where an emoji is two."""
        return self.text().encode("utf-16-le", "surrogatepass")[:2 * self.cursorPosition()].decode("utf-16-le", "ignore")

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Backspace and not self.hasSelectedText() and not self.isReadOnly() \
                and not e.modifiers() & ~(Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.KeypadModifier):
            t = self.before()
            whole = t[KB.back(t, len(t)):] if t else ""
            if len(whole) > 1:                      # a family, a flag, a skin tone: whole, as the TV deletes it
                n = KB.utf16(whole)
                self.setSelection(self.cursorPosition() - n, n)
                self.del_()
                e.accept()
                return
        if e.isAutoRepeat() and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            e.accept()
            return
        super().keyPressEvent(e)

    def inputMethodEvent(self, e):
        self._composing = e.preeditString()
        committed = bool(e.commitString())
        if committed:
            self._later = None                      # the TV answers this change too
        super().inputMethodEvent(e)
        if not self._composing and self._later is not None:
            text, self._later = self._later, None
            self.follow(text)

    def follow(self, text: str):
        """The TV's field reads `text`."""
        if self._composing:
            self._later = text
            return
        old, at = self.text(), self.cursorPosition()
        if text != old:
            self.setText(text)
            self.setCursorPosition(KB.utf16(text) if at >= KB.utf16(old) else min(at, KB.utf16(text)))

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.left.emit(True)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        if e.reason() != Qt.FocusReason.PopupFocusReason:       # its own menu
            self.left.emit(False)


def field(placeholder, mono=False, cls=QLineEdit):
    e = cls()
    e.setPlaceholderText(placeholder)
    e.setFont(font(12, mono=mono))
    e.setFixedHeight(26)
    e.setStyleSheet(field_css(6))
    return e


def small_button_css() -> str:
    return tonal_css(6, "padding:0 10px;")


def small_button(text, on):
    b = TonalButton(6, "padding:0 10px;")
    b.setText(text)
    b.setFont(font(11.5))
    b.setFixedHeight(24)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(on)
    return b


def tv_volume_known(s: "State"):
    """The TV's own volume, if the paired TV reports one ({"level", "max", "muted"}).
    Not every TV does (sound through a soundbar / receiver, some makers) — then None.
    An Android TV box plugged into a TV FlingPort drives, or such a TV chosen itself (a Samsung, an
    LG): that TV's own 0–100 (fling_tvaudio);
    None when the TV gets only − / + (a Roku, HDMI-CEC forwarding): the keys, no slider."""
    tva = getattr(s, "tva", None)
    if tva is not None and tva.active():
        return tva.volume()
    if tva is not None and (tva.keys_only() or tva.asking() or tva.silent() is True):
        return None                              # the box's own level is another output (box_volume)
    v = s.tv_volume
    return v if (s.tv_paired and v and v.get("max")) else None


def volume_asked(s: "State") -> bool:
    """The level isn't known yet and the answer is on its way: "…" rather than a level that
    isn't the TV's (the box's top, the Cast volume, the 50 % FlingPort starts with)."""
    if s.tva.asking():
        return True
    if SV.is_sv(getattr(s, "device", None)):          # chosen itself, and it tells no level: its keys
        return False
    if tv_volume_known(s) or s.tva.keys_only() or not s.tva.fresh_box():
        return False
    return not s.tv_volume if s.tv_paired else (s.status or {}).get("volume") is None


def told_loudness(s: "State") -> int | None:
    """0–100 as a program beside the panel is told it (the browser extension, a mini app, the desktop's sound
    menu), and so where its slider stands: the `seen` of a level that it asks for. It can be minutes old, and then
    the TV is asked before anything is sent: turned down with its own remote meanwhile, the TV is not made louder
    by "a little quieter" from there. None: no number is told (yet), and a level asked for is exactly that level."""
    return None if volume_asked(s) else ACT.level(s)[0]


def set_loudness(s: "State", pct: int, seen: int | None = None) -> bool:
    """0–100 to whatever the panel's slider moves: the TV behind the box, the TV itself, the Cast volume.
    False: that output takes no level now, and no other one got it instead; last_error says why.
    `seen`: a slider was moved from there (fling_tvaudio.still_meant; told_loudness for a slider that is not the
    panel's); None: exactly this level."""
    pct = max(0, min(100, int(pct)))
    v = tv_volume_known(s)
    if s.tva.active() or s.tva.direct() or s.tva.takes() is True or s.tva.keys_only() is True:
        if s.tva.set_level(pct, seen=seen) is not False:   # its level need not be known to be set
            return True
        s._set(last_error="Громкость этого ТВ меняется только кнопками − и +." if s.tva.keys_only() is True
               else "Громкость телевизора: ТВ не ответил по сети.")
        return False
    if v:
        s.set_tv_volume(round(pct * int(v["max"]) / 100))
    else:
        s.set_volume(pct, seen=seen)
    return True


def volume_route(s: "State") -> tuple:
    """Which output the main slider is: ("tv", its address), ("own", …) the chosen device's, ("cast", …)."""
    if s.tva.active():
        return "tv", (s.tva.tv() or {}).get("ip")
    return "own" if tv_volume_known(s) else "cast", (s.device or {}).get("ip")


RAMP_MS = 90          # a rise in volume goes out a step per this many ms…
RAMP_UP = 0.04        # …each step at most this share of the scale (≈ 45 % a second)


class VolumeRow(QWidget):
    """Volume slider. With the TV reporting its volume over the remote session it shows and
    sets the TV's own level on the TV's scale; otherwise the Cast volume (catt).
    kind="box": the Android TV box's own volume, shown under the TV's when the box sits on a
    TV FlingPort drives directly (fling_tvaudio)."""
    def __init__(self, state: State, kind: str = "main"):
        super().__init__()
        self.state = state
        self.kind = kind
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 3, 14, 3)
        lay.setSpacing(9)
        self.ic = QPushButton(); self.ic.setFixedSize(18, 18); self.ic.setIconSize(QSize(18, 18))
        self.ic.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.ic.setStyleSheet("QPushButton{border:none;background:transparent}")
        self.ic.setAccessibleName(tr("Без звука"))
        self.ic.clicked.connect(self._mute)
        self.slider = SlimSlider()
        self.slider.setAccessibleName(tr("Громкость"))
        self.slider.setFixedHeight(20)
        self.slider.gentle = True
        self.slider.fmt = self._pct_text                 # the bubble while dragging
        self.slider.valueChanged.connect(self._moved)
        # louder goes out in small steps (quieter at once): a drag from 20 to 80 is a rise over
        # about a second, not a jump; `_sent` is what was last asked of the device
        self._sent, self._target = None, None
        self._ramp = QTimer(self); self._ramp.setInterval(RAMP_MS)
        self._ramp.timeout.connect(self._ramp_step)
        self._ramp_at = 0.0
        self.slider.let_go = self._let_go
        self.num = label("50%", 11, T.fg_a(0.75), QFont.Weight.DemiBold)
        # the interface's own font, like the words around it (it was the code font, bold, alone in
        # the panel); digits of one width where the font has them, and the label's width is fixed
        self.num.setFont(tabular(font(11, QFont.Weight.DemiBold)))
        self.num.setFixedWidth(self.num.fontMetrics().horizontalAdvance("100%") + 2)   # no dead space after the slider
        self.num.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(self.ic); lay.addWidget(self.slider, 1); lay.addWidget(self.num)
        self._updating = False
        self._shown = None                               # the scale on screen (_scale), None: nothing yet

    def _pct(self, v) -> int:
        """Level → percent of the TV's own scale (some TVs go to 15 or 60, not 100)."""
        top = self.slider.maximum() or 100
        return round(100 * v / top)

    def _pct_text(self, v) -> str:
        return f"{self._pct(v)}%"

    def _moved(self, v):
        if self._updating:
            return
        self.num.setText(self._pct_text(v))
        self._target = v
        if self._sent is None or v <= self._sent:        # quieter, or the first move: at once
            self._ramp.stop()
            self._send(v)
        elif not self._ramp.isActive():
            self._ramp_at = time.monotonic()
            self._ramp_step()
            self._ramp.start()

    def _let_go(self):
        """The hand is off the slider: what came meanwhile is shown, unless the rise is still going out."""
        if self._shown is not None and self._scale() != self._shown:
            self.sync()

    def _ramp_step(self):
        now = time.monotonic()
        late, self._ramp_at = bool(self._ramp_at) and now - self._ramp_at > 3, now
        if late:                                         # this computer slept in the middle of a rise
            self._ramp.stop()
            self.sync()
            return
        if self._target is None or self._sent is None or self._sent >= self._target:
            self._ramp.stop()
            return
        top = self.slider.maximum() or 100
        step = 1 if self.kind == "box" else max(1, round(top * RAMP_UP))
        self._send(min(self._target, self._sent + step))

    def _send(self, v):
        v = max(self.slider.minimum(), min(self.slider.maximum(), int(v)))
        if self._shown is not None and self._scale() != self._shown:
            self._ramp.stop()                            # another TV or output, or its level went away under
            self.sync()                                  # the hand: 60 of 100 is not 60 on a scale of 15
            return
        seen, self._sent = self._sent, v
        if self.kind == "box":
            self.state.tva.set_box(v)
        elif self.state.tva.active():
            self.state.tva.set_level(v, seen=seen)
        elif tv_volume_known(self.state):
            self.state.set_tv_volume(v)
        else:
            self.state.set_volume(v, seen=seen)

    def _scale(self):
        """(which output, chosen for which time, its top): what the numbers on the slider mean now. The time,
        because back on the first TV after another one a finger still down holds an old number; `corrected`, because the
        device turned out to be elsewhere than the slider was."""
        s = self.state
        tv = s.tva.box_volume() if self.kind == "box" else tv_volume_known(s)
        route = ("box", (s.device or {}).get("ip")) if self.kind == "box" else volume_route(s)
        return route, (s.device or {}).get("ip"), getattr(s.tva, "_gen", 0), getattr(s.tva, "corrected", 0), int(tv["max"]) if tv else 100

    def _mute(self):
        if self.kind == "box":
            return
        self.state.toggle_tv_mute()                      # whatever is known of the level

    def sync(self):
        s = self.state
        tv = s.tva.box_volume() if self.kind == "box" else tv_volume_known(s)
        if self.kind == "box" and tv:
            top = int(tv["max"])
            aim = s.tva.box_aim()
            v = aim if aim is not None else int(tv["level"])
            muted = False
        elif tv:
            top = int(tv["max"])
            want = s.tva.want if s.tva.active() else s._tv_vol_want
            v = want if want is not None else int(tv["level"])
            muted = bool(tv.get("muted")) or VK.box_muted(s)
        else:
            top, v = 100, s.volume
            muted = VK.told_muted(s)
        asked = self.kind != "box" and not tv and volume_asked(s) is True
        untold = self.kind != "box" and not tv and s.volume_told is False      # it can be set, but no level is known
        self.slider.setEnabled(not asked)
        if asked or untold:
            v = 0
        if self._ramp.isActive() or self.slider._drag:
            return                                       # under the hand: the slider leads
        self._shown = self._scale()
        self._sent = v                                   # what the device has: the next rise starts here
        self._updating = True
        if self.slider.maximum() != top:
            self.slider.setRange(0, top)
        if self.slider.value() != v:
            self.slider.setValue(v)
        self._updating = False
        self.num.setText("…" if asked or untold else self._pct_text(v))
        # crossed only when the TV says it is muted; at level 0 the speaker just has no waves
        self.icon = "spk_slash" if muted else "spk_wave" if v and not asked else "spk"
        self.ic.setIcon(glyph(self.icon, 18, T.fg_a(0.6)))
        if self.kind == "box":
            self.ic.setCursor(Qt.CursorShape.ArrowCursor)
            self.ic.setToolTip("")
            self.setToolTip("Громкость самой приставки (её шаги). Обычно на максимуме, а громкость "
                            "меняют на телевизоре.")
            self.setEnabled(bool(tv))
            return
        VK.dress(self.ic, s, "Звук ТВ: щёлкните, чтобы выключить / включить")
        self.ic.setCursor(Qt.CursorShape.PointingHandCursor if self.ic.isEnabled() else Qt.CursorShape.ArrowCursor)
        self.setToolTip("Спрашиваю громкость у телевизора…" if asked
                        else "Громкость телевизора" if tv else "Громкость трансляции")


class FoldLine(QPushButton):
    """The name of what is under it, with an arrow that turns as it opens (the box's own volume under
    the TV's, as on the Mac)."""
    def __init__(self, on):
        super().__init__()
        self.words, self.open = "", True
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("QPushButton{border:none;background:transparent}")
        self.setProperty("ringRadius", 6)
        self.setFixedHeight(18)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._tint = Tint(self)
        self._turn = Tween(self, lambda _: self.update(), 90.0, ms=WINDOW_MS)      # 0: closed, 90: open
        self.clicked.connect(on)

    def show_as(self, words: str, is_open: bool):
        if (words, is_open) != (self.words, self.open):
            self.words, self.open = words, is_open
            self.setAccessibleName(words)
            self._turn.to(90.0 if is_open else 0.0, now=not self.isVisible())
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fg = T.fg_a(0.62 + 0.3 * self._tint.hov)
        p.save()
        p.translate(5, self.height() / 2)
        p.rotate(self._turn.v)
        p.setPen(QPen(fg, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline(QPolygonF([QPointF(-1.5, -3.2), QPointF(1.7, 0), QPointF(-1.5, 3.2)]))
        p.restore()
        f = tabular(font(10.5, QFont.Weight.Medium))
        p.setFont(f); p.setPen(fg)
        r = QRectF(14, 0, self.width() - 14, self.height())
        p.drawText(r, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(f).elidedText(self.words, Qt.TextElideMode.ElideMiddle, int(r.width())))    # the level is at its end
        p.end()


# ---------------------------------------------------------------- the panel (PanelView.swift)

def pick_apk(state: "State"):
    """Choose APK file(s) and install them on the TV. Several files = one split app."""
    from PyQt6.QtWidgets import QFileDialog
    start = os.path.join(os.path.expanduser("~"), "Downloads")
    paths, _ = QFileDialog.getOpenFileNames(
        None, tr("Установить APK"), start if os.path.isdir(start) else os.path.expanduser("~"),
        tr("Приложения Android (*.apk);;Все файлы (*)"))
    if paths:
        state.tv_install_apk(paths)


# ---------------------------------------------------------------- TV screen + mouse (scrcpy)

def _adb_ready_error(ip: str, what: str) -> str | None:
    """None when ADB to this TV works (one connect is fine: the user asked), else what to do."""
    if err := fling_tools.need_adb(notify_send):       # downloads it once, if this computer has none
        print("adb:", err, flush=True)
        return err if err == fling_tools.ADB_OFFLINE else what + ": ADB не установлен. «Подключение…» → «Установить ADB»."
    st = adb_state(ip, force=True)
    if st == "device":
        return None
    if why := adb_why(ip):
        return f"{what}: {why[:1].lower() + why[1:] if why.startswith('По ') else why}"
    return {"unauthorized": what + ": подтвердите на ТВ «Разрешить отладку».",
            "closed": what + " работает через ADB: «Подключение…» → шаг 3."}.get(
        st, what + ": ADB не подключён. «Подключение…» → шаг 3.")


def _adb_quick(ip: str) -> bool:
    """The TV already answers over ADB: one empty command instead of a fresh connect (~0.3 s).
    Not `get-state`: that is the adb server's memory, "device" for a link that died in its sleep."""
    return bool(ip) and P.adb_available() and _adb_alive(_adb_serial(ip)) is True


def _probe_encoders(ip: str) -> dict | None:
    """Which video codecs the TV encodes in hardware (fling_live.parse_encoders); None when
    the TV didn't answer. ~0.3 s, once per TV: the answer is kept in conf "live_enc"."""
    try:
        r = adb_cmd(ip, LV.probe_cmd(), timeout=8)
    except Exception as e:
        print("live: encoder probe:", e, flush=True)
        return None
    if r.returncode != 0:
        return None
    enc = LV.parse_encoders(r.stdout or "")
    print(f"live: {ip} video encoders (hardware?) {enc}", flush=True)
    return enc


def scrcpy_download() -> str:
    """Install the latest scrcpy for this computer into P.SCRCPY_DIR through the toolkit
    (checked against the release's SHA256SUMS.txt; progress shows in the Tools window)
    and return the scrcpy binary. Call it off the UI thread."""
    try:
        fling_tools.run_now("scrcpy")
    except fling_tools.ToolError as e:
        raise RuntimeError(tr(str(e))) from None
    exe = P.find_scrcpy()
    if not exe:
        raise RuntimeError(tr("в архиве нет программы ") + "scrcpy")
    return exe


# LIVE picture quality: (max size, max fps, video bit rate) — see fling_live. "auto" steps
# down to "saver" by itself when the network can't keep up.
QUALITY = LV.QUALITY
# Ask the TV's encoder for low latency: realtime priority and at most one frame held
# (MediaCodec KEY_PRIORITY / KEY_LATENCY). A TV whose encoder refuses them gets the plain
# start again, and FlingPort remembers that TV (conf "live_plain").
LOW_LATENCY = "priority:int=0,latency:int=1"


class TvScreen(QObject):
    """The TV's screen in a window (scrcpy), the computer mouse as a real pointer on the TV.

    mode "screen": video + mouse in a window of its own; mode "live": inside LiveWindow.
    --mouse=uhid makes Android show its own cursor; TVs without UHID fall back to taps
    (--mouse=sdk). The mouse without video is the remote's Mouse tab (fling_remote.MousePad)."""
    changed = pyqtSignal()

    def __init__(self, state: "State"):
        super().__init__()
        self.state = state
        self.proc = None
        self.mode = None
        self.busy = False
        self.live_geom = None        # (x, y, w, h) in physical pixels: where the live video goes
        self.live_audio = False      # live picture: TV sound on this PC too (scrcpy audio, Android 11+)
        self.live_mouse = "sdk"      # live picture: sdk = the PC's mouse, exactly where it points (default);
                                     # uhid = the TV's own cursor (relative, drifts from the picture); view
        self.live_quality = "auto"   # live picture: auto / clear / smooth / saver (QUALITY)
        self.output = []             # what the running scrcpy printed so far
        self.on_feed = None          # LIVE in "TV cursor" mode: takes Fling Agent's cursor feed once it is open
        self.unwanted = False        # closed while it was still connecting: no picture is started for nobody
        self._quiet = set()          # processes we stopped ourselves: their exit is no error
        self._h265_off = {}          # ip → until when (monotonic) H.265 is skipped: its encoder was busy

    def running(self, mode=None) -> bool:
        from PyQt6.QtCore import QProcess
        if mode == "screen" and P.IS_WIN:
            mode = "live"
        on = self.proc is not None and self.proc.state() != QProcess.ProcessState.NotRunning
        return on and (mode is None or mode == self.mode)

    def toggle(self, mode="screen"):
        """Open the window; the same menu item again closes it. On Windows the TV screen
        opens inside a FlingPort window (LiveWindow) with the remote beside it."""
        if mode == "screen" and P.IS_WIN:
            open_live(self.state)
            return
        if self.running(mode):
            self.stop()
            return
        self.open(mode)

    def stop(self):
        if self.running():
            self._quiet.add(id(self.proc))
            self.proc.terminate()                # scrcpy cleans up on the TV when it can
            p = self.proc
            QTimer.singleShot(3000, lambda: p.kill() if p.state() != p.ProcessState.NotRunning else None)

    CONNECTING = "Подключаюсь к экрану ТВ…"

    def _fail(self, msg, mode):
        """Why there is no picture: in the panel (LiveWindow shows it itself), and as a notice when
        the panel is closed: scrcpy's own window (Linux) has nowhere to say it."""
        self.state._set(last_error=msg)
        if mode == "screen" and not self.state.panel_visible():
            notify_send(msg)

    def bring_forward(self):
        """scrcpy's own window to the front, by a tool that can do it (X11 and XWayland only);
        without one a notice says that it is open."""
        title = tr("FlingPort — экран ТВ")
        for tool, args in (("wmctrl", ["-F", "-a", title]),
                           ("xdotool", ["search", "--name", f"^{re.escape(title)}$", "windowactivate"])):
            exe = shutil.which(tool)
            try:
                if exe and P.run([exe, *args], capture_output=True, timeout=2).returncode == 0:
                    return
            except (OSError, subprocess.SubprocessError):
                pass
        notify_send("Экран ТВ уже открыт в своём окне.")

    def open(self, mode="screen", on_started=None):
        """on_started(process, window title): for "live", to find and embed scrcpy's window."""
        self._on_started, self.unwanted = on_started, False
        s = self.state
        ip, tv = s.ip, s.device
        if not ip:
            self._fail("ТВ не выбран. Нажмите «Найти ТВ».", mode)
            return
        if self.busy:
            self._asked = (mode, on_started)         # for another TV meanwhile: done() opens that one
            return
        self.busy, self._asked = True, None
        what = "Экран"
        on_feed = self.on_feed if mode == "live" else None
        if mode == "screen":                         # no window of its own yet to say it in
            s._set(last_error=self.CONNECTING)

        def work():
            if not _adb_quick(ip):               # already connected: no `adb connect` round
                if SV.no_adb(tv):                # before adb is fetched for nothing
                    return {"error": SV.ONLY_ANDROID}
                err = _adb_ready_error(ip, what)
                if err:
                    return {"error": err}
            exe = P.find_scrcpy()
            if not exe:
                if P.IS_LINUX and not P.scrcpy_asset_prefix():
                    return {"error": P.from_packages(tr(what + ": установите scrcpy (sudo apt install scrcpy)."))}
                self.state.bridge.call.emit(lambda: (notify_send("Скачиваю scrcpy — ход загрузки в окне «Инструменты»…"),
                                                     fling_tools.open_window(tab="tools")))
                exe = scrcpy_download()
            r = {"exe": exe}
            if ip not in (s.conf.get("live_enc") or {}):
                r["enc"] = _probe_encoders(ip)   # first picture from this TV: which codec it has in hardware
            if on_feed is not None:              # adb forward: up to 7 s on a dead link, so not on the UI thread
                feed = AG.CursorFeed(_ADB, _adb_serial(ip))
                if feed.open():
                    r["feed"] = feed
            return r

        def done(r, e):
            self.busy = False
            if s.last_error == self.CONNECTING:
                s._set(last_error=None)
            if r and r.get("feed"):
                on_feed(r["feed"], ip == s.ip and not self.unwanted)
            if self.unwanted:
                self._asked = None
                return
            if ip != s.ip:                           # another TV chosen meanwhile: not its picture
                asked, self._asked = self._asked, None
                if asked:
                    self.open(*asked)
                return
            if e or not r:
                self._fail(f"{what}: {e}", mode)
                return
            if r.get("error"):
                self._fail(r["error"], mode)
                return
            if r.get("enc") is not None:
                s.conf.setdefault("live_enc", {})[ip] = r["enc"]
                save_conf(s.conf)
            self.stop()
            self._start(r["exe"], ip, mode, self.live_mouse if mode == "live" else "uhid")

        s.bg(work, done, own=True)               # someone is looking at "Connecting…": not behind a slow ADB job

    def _start(self, exe, ip, mode, mouse, h264=False):
        """h264=True: the TV's H.265 encoder just failed, use H.264 this time."""
        from PyQt6.QtCore import QProcess, QProcessEnvironment
        title = tr("FlingPort — экран ТВ")
        if mode == "live":                       # a unique title: LiveWindow finds the window by it
            title = f"fling-live-{os.getpid()}-{int(time.monotonic() * 1000)}"
        audio = mode == "live" and self.live_audio
        args = ["-s", _adb_serial(ip), f"--window-title={title}"]
        if mouse == "view":                      # just watch: no mouse, no keys to the TV
            args.append("--no-control")
        else:
            args.append(f"--mouse={mouse}")
        if not audio:
            args.append("--no-audio")
        codec = None
        if mode in ("screen", "live"):
            q = self.live_quality if mode == "live" else ("saver" if TS.prefers_saver(self.state) else "auto")
            enc = (self.state.conf.get("live_enc") or {}).get(ip)
            codec, hw = LV.choose(enc)
            if codec == "h265" and (h264 or self._h265_off.get(ip, 0) > time.monotonic()):
                codec, hw = "h264", (enc or {}).get("h264")
            args += LV.video_flags(q, codec, hw)
            self.codec_used = (codec or "h264", bool(hw))          # LIVE diagnostics names it
            if ip not in self.state.conf.get("live_plain", []):
                args.append(f"--video-codec-options={LOW_LATENCY}")
        if mode == "live":
            args.append("--print-fps")           # LiveWindow reads it: frames shown / skipped
        if mode == "live":                       # born off-screen and frameless, then moved into FlingPort
            # born frameless right over LiveWindow's video area: resizing a window that SDL
            # created off-screen crashes scrcpy (divide by zero), moving an on-screen one is fine
            x, y, w, h = self.live_geom or (100, 100, 960, 540)
            args += ["--window-borderless", f"--window-x={x}", f"--window-y={y}",
                     f"--window-width={w}", f"--window-height={h}"]
        p = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        if os.path.isfile(_ADB):
            env.insert("ADB", _ADB)              # one adb server: FlingPort's, not scrcpy's own copy
        for k, val in (KV.adb_env(_ADB) or {}).items():
            env.insert(k, val)
        if P.IS_LINUX:                           # should this FlingPort be killed: the next one closes the window
            env.insert(P.OWNER_ENV, str(os.getpid()))
        p.setProcessEnvironment(env)
        p.setWorkingDirectory(os.path.dirname(exe))
        p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        p.setProgram(exe)
        p.setArguments(args)
        out = []
        self.output = out
        pending = []                             # characters scrcpy couldn't type, waiting to go by the remote
        shown = [False]                          # the first frame arrived

        def flush_text():
            if pending:
                s = "".join(pending)
                pending.clear()
                print(f"live: typing {len(s)} char(s) scrcpy can't inject via the TV remote", flush=True)
                self.state.tv_text(s, live=True)

        def read():
            chunk = bytes(p.readAllStandardOutput()).decode(errors="replace")
            out.append(chunk)
            if len(out) > 600:                   # --print-fps adds a line a second: keep the start + the recent
                del out[50:350]
            if codec == "h265" and not shown[0]:
                if "Texture" in chunk:
                    shown[0] = True
                elif "capture/encoding error" in chunk.lower():
                    # the hardware encoder is taken (e.g. by a 4K video): scrcpy would take
                    # several more seconds to give up — stop it now, finished() goes H.264
                    p.kill()
            # scrcpy's keyboard injects ASCII only: Russian letters (and the like) come back as
            # "Could not inject char u+0444". The Android TV remote types any text: send them that way.
            if mode == "live":
                for hexcode in re.findall(r"Could not inject char u\+([0-9a-fA-F]{4,6})", chunk):
                    try:
                        pending.append(chr(int(hexcode, 16)))
                    except ValueError:
                        pass
                if pending:
                    QTimer.singleShot(120, flush_text)
        p.readyReadStandardOutput.connect(read)
        started = time.monotonic()

        def finished(code, _status):
            text = "".join(out)
            print(f"scrcpy {mode} ({mouse}) exit {code}:\n{text[-1500:]}", flush=True)
            if self.proc is p:
                self.proc, self.mode = None, None
            if id(p) in self._quiet or code == 0:
                self._quiet.discard(id(p))
                self.changed.emit()
                return
            # started again below: LIVE isn't told "closed" in between, _start() tells it about the new one
            quick = time.monotonic() - started < 15
            low = any(a.startswith("--video-codec-options=") for a in args)
            if codec == "h265" and LV.encoder_failed(text):
                # the TV's only fast encoder is busy: H.264 now, H.265 again in 10 minutes
                self._h265_off[ip] = time.monotonic() + 600
                print("scrcpy: the TV's H.265 encoder failed; H.264 instead", flush=True)
                self._start(exe, ip, mode, mouse, h264=True)
                return
            if quick and low and LV.encoder_failed(text):
                # this TV's encoder won't take the low-latency options: start it plain, and remember
                plain = self.state.conf.setdefault("live_plain", [])
                if ip not in plain:
                    plain.append(ip)
                    save_conf(self.state.conf)
                print("scrcpy: the TV's encoder refused the low-latency options; plain start", flush=True)
                self._start(exe, ip, mode, mouse)
                return
            if quick and mouse == "uhid" and "uhid" in text.lower():
                self._start(exe, ip, mode, "sdk")    # no UHID on this TV: taps instead of a cursor
                return
            err = [l.split(":", 1)[1].strip() for l in text.splitlines() if l.startswith("ERROR:")]
            self._fail(tr("Экран ТВ закрылся: ") + err[-1] if err else tr("ТВ не отвечает"), mode)
            self.changed.emit()                  # after the reason: LIVE shows it

        p.finished.connect(finished)
        def failed(err):
            print("scrcpy error:", err, flush=True)
            if err == QProcess.ProcessError.FailedToStart:
                if self.proc is p:
                    self.proc, self.mode = None, None
                self._fail(tr("Экран ТВ не открылся: ") + p.errorString(), mode)
                self.changed.emit()

        p.errorOccurred.connect(failed)
        self.proc, self.mode = p, mode
        print("scrcpy:", exe, *args, flush=True)
        p.start()
        self.changed.emit()
        if getattr(self, "_on_started", None):
            self._on_started(p, title)
        if mode == "live":
            return
        notify_send("Щёлкните в окне — мышь станет курсором на ТВ. Alt — вернуть мышь."
                    if mouse == "uhid" else "Щелчки в окне — нажатия на ТВ.")


def live_icon(name: str, size: int = 18, color=None, _fit=True) -> QIcon:
    """Line icons for the LIVE toolbar, all drawn the same way (2× for crisp HiDPI)."""
    import math
    dpr = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1
    pm = QPixmap(int(size * dpr * 2), int(size * dpr * 2))
    pm.setDevicePixelRatio(dpr * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if _fit:                                 # optically bigger in the same box (fling_iconfit)
        k = FIT.grow_icon(("live", name), lambda n: live_icon(name, n, QColor("black"), _fit=False))
        FIT.scale_about(p, QRectF(0, 0, size, size), k)
    col = QColor(color or T.fg)
    pen = QPen(col, size * 0.085)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
    s = size
    u = s / 24.0

    def P_(x, y):
        return QPointF(x * u, y * u)

    def path(*pts, close=False, fill=False):
        pa = QPainterPath(P_(*pts[0]))
        for q in pts[1:]:
            pa.lineTo(P_(*q))
        if close:
            pa.closeSubpath()
        if fill:
            p.save(); p.setBrush(col); p.drawPath(pa); p.restore()
        else:
            p.drawPath(pa)

    def speaker():
        path((4, 9.5), (7.5, 9.5), (12, 5.5), (12, 18.5), (7.5, 14.5), (4, 14.5), close=True)

    if name == "back":
        pa = QPainterPath(P_(9, 6)); pa.lineTo(P_(4.5, 10.5)); pa.lineTo(P_(9, 15))
        p.drawPath(pa)
        pa = QPainterPath(P_(4.5, 10.5)); pa.lineTo(P_(14, 10.5))
        pa.cubicTo(P_(18, 10.5), P_(20, 13), P_(20, 15.5)); pa.cubicTo(P_(20, 18), P_(18, 19.5), P_(15, 19.5))
        pa.lineTo(P_(11, 19.5)); p.drawPath(pa)
    elif name == "home":
        p.translate(s * 3 / 24, s * 3 / 24)                  # the 18 px house centred in 24
        p.drawPath(home_path(s * 18 / 24))
    elif name == "playpause":
        path((4, 6), (4, 18), (11, 12), close=True, fill=True)
        p.save(); pb = QPen(col, s * 0.11); pb.setCapStyle(Qt.PenCapStyle.RoundCap); p.setPen(pb)
        p.drawLine(P_(15, 7), P_(15, 17)); p.drawLine(P_(19.5, 7), P_(19.5, 17)); p.restore()
    elif name in ("vol_down", "vol_up", "mute"):
        speaker()
        if name == "vol_down":
            p.drawLine(P_(15.5, 12), P_(20.5, 12))
        elif name == "vol_up":
            p.drawLine(P_(15.5, 12), P_(20.5, 12)); p.drawLine(P_(18, 9.5), P_(18, 14.5))
        else:
            p.drawLine(P_(15.5, 9.5), P_(20.5, 14.5)); p.drawLine(P_(20.5, 9.5), P_(15.5, 14.5))
    elif name == "power":
        p.drawArc(QRectF(P_(5, 5.5), P_(19, 19.5)), 120 * 16, 300 * 16)
        p.drawLine(P_(12, 3.5), P_(12, 11))
    elif name == "cursor":
        path((6, 3.5), (6, 18.5), (10, 14.8), (12.8, 20.5), (15.2, 19.3), (12.5, 13.8), (17.8, 13.5), close=True)
    elif name == "tap":
        p.drawEllipse(P_(12, 12), 3.2 * u, 3.2 * u)
        p.save(); pen2 = QPen(col, s * 0.07); pen2.setCapStyle(Qt.PenCapStyle.RoundCap); p.setPen(pen2)
        p.drawArc(QRectF(P_(4.5, 4.5), P_(19.5, 19.5)), 30 * 16, 120 * 16)
        p.drawArc(QRectF(P_(4.5, 4.5), P_(19.5, 19.5)), 210 * 16, 120 * 16); p.restore()
    elif name == "eye":
        pa = QPainterPath(P_(2.5, 12)); pa.cubicTo(P_(6, 5.5), P_(18, 5.5), P_(21.5, 12))
        pa.cubicTo(P_(18, 18.5), P_(6, 18.5), P_(2.5, 12)); p.drawPath(pa)
        p.drawEllipse(P_(12, 12), 3 * u, 3 * u)
    elif name in ("keyboard", "keyboard_off"):
        p.drawRoundedRect(QRectF(P_(2.5, 6), P_(21.5, 18.5)), 2.2 * u, 2.2 * u)
        p.save(); p.setPen(Qt.PenStyle.NoPen); p.setBrush(col)
        for row, y in ((0, 9.3), (1, 12.3)):
            for i in range(6 - row):
                x = 5.4 + i * 2.65 + row * 1.3
                p.drawRoundedRect(QRectF(P_(x - 0.8, y - 0.8), P_(x + 0.8, y + 0.8)), 0.3 * u, 0.3 * u)
        p.drawRoundedRect(QRectF(P_(7.5, 14.6), P_(16.5, 16.2)), 0.5 * u, 0.5 * u)
        p.restore()
        if name == "keyboard_off":
            p.drawLine(P_(3.5, 3.5), P_(20.5, 20.5))
    elif name in ("sound_pc", "sound_pc_off"):
        p.drawRoundedRect(QRectF(P_(2.5, 4), P_(21.5, 16.5)), 1.8 * u, 1.8 * u)
        p.drawLine(P_(9, 20), P_(15, 20)); p.drawLine(P_(12, 16.5), P_(12, 20))
        path((7.5, 9), (9.5, 9), (12, 7), (12, 13.5), (9.5, 11.5), (7.5, 11.5), close=True)
        if name == "sound_pc":
            p.drawArc(QRectF(P_(12, 7.2), P_(16.5, 13.2)), -60 * 16, 120 * 16)
        else:
            p.drawLine(P_(14, 8.5), P_(17.5, 12)); p.drawLine(P_(17.5, 8.5), P_(14, 12))
    elif name == "remote":
        p.drawEllipse(P_(12, 12), 8.5 * u, 8.5 * u)
        p.drawEllipse(P_(12, 12), 2.8 * u, 2.8 * u)
        for a in (0, 90, 180, 270):
            r = math.radians(a)
            c = P_(12 + 6 * math.cos(r), 12 - 6 * math.sin(r))
            p.drawPoint(c)
    elif name == "restart":
        p.drawArc(QRectF(P_(4.5, 4.5), P_(19.5, 19.5)), 60 * 16, 290 * 16)
        path((16.2, 3.2), (16.5, 7.2), (12.6, 7.6))
    elif name == "full":
        for (x, y, dx, dy) in ((4, 9, 0, -5), (4, 4, 5, 0), (20, 9, 0, -5), (20, 4, -5, 0),
                               (4, 15, 0, 5), (4, 20, 5, 0), (20, 15, 0, 5), (20, 20, -5, 0)):
            p.drawLine(P_(x, y), P_(x + dx, y + dy))
    elif name == "close":
        p.drawLine(P_(6.5, 6.5), P_(17.5, 17.5)); p.drawLine(P_(17.5, 6.5), P_(6.5, 17.5))
    p.end()
    return QIcon(pm)


class SectionSwitch(Segmented):
    """"Пульт | ● LIVE" — the two sections of the FlingPort window. Each window shows its own
    section chosen; a click on the other one switches windows."""

    def __init__(self, current: str, on_remote, on_live):
        fns = (on_remote, on_live)
        super().__init__(["Пульт", " LIVE"], 0 if current == "remote" else 1, lambda i: fns[i](),
                         tips=["Пульт и что играет", "Экран ТВ вживую, управление мышью"],
                         follow=False, icons={1: glyph("dot", 8, T.red_dot)})


class Morph(QWidget):
    """The switch between the panel and LIVE: one window that grows (or shrinks) from one
    to the other while their pictures cross-fade — so the two read as one window."""

    def __init__(self, a: QPixmap, b: QPixmap, ra, rb, done, ms=WINDOW_MS):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.NoDropShadowWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.a, self.b, self.ra, self.rb, self.done = a, b, ra, rb, done
        self.t = 0.0
        # The window covers both rectangles and never moves: only the painting animates, in
        # fractional pixels. Moving + resizing a layered window every frame rounded its edges
        # differently each time (worst at 125/150 % scaling), so the whole morph shook.
        self.box = ra.united(rb)
        self.setGeometry(self.box)
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0); self.anim.setEndValue(1.0); self.anim.setDuration(ms)
        # Ease both ends so the first frame does not jump away from the panel.
        self.anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(self._end)

    def start(self):
        if not motion():
            self.done()
            self.deleteLater()
            return
        self.show()
        self.anim.start()

    def _step(self, v):
        self.t = float(v)
        self.update()

    def _cur(self) -> QRectF:
        """The morphing rectangle now, in this window's coordinates (fractional)."""
        lerp = lambda x, y: x + (y - x) * self.t
        ra, rb, o = self.ra, self.rb, self.box.topLeft()
        return QRectF(lerp(ra.x(), rb.x()) - o.x(), lerp(ra.y(), rb.y()) - o.y(),
                      lerp(ra.width(), rb.width()), lerp(ra.height(), rb.height()))

    def _end(self):
        self.done()
        QTimer.singleShot(100, self.close)       # the real window is up (the panel at 80 ms): let go after it
        QTimer.singleShot(120, self.deleteLater)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Everything lands on whole device pixels: a picture slid by fractions of a pixel is
        # resampled every frame, and its text and edges shimmer — the "shaking" (worst in the
        # small compact panel at 125/150 % scaling). Pictures are drawn 1:1, never scaled.
        dpr = self.devicePixelRatioF() or 1.0
        snap = lambda v: round(v * dpr) / dpr
        c = self._cur()
        cur = QRectF(QPointF(snap(c.left()), snap(c.top())), QPointF(snap(c.right()), snap(c.bottom())))
        r = cur.adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath(); clip.addRoundedRect(r, 10, 10)
        bg = QColor(T.bg); bg.setAlphaF(1.0)
        p.setPen(QPen(T.fg_a(0.16), 1)); p.setBrush(bg)
        p.drawRoundedRect(r, 10, 10)
        p.setClipPath(clip)
        # each picture keeps its own scale, pinned to the corner by the tray (bottom-right)
        # Short overlap keeps two sets of labels from reading through each other.
        blend = min(1.0, max(0.0, (self.t - 0.22) / 0.44))
        for pm, op in ((self.a, 1.0 - blend), (self.b, blend)):
            if pm is None or pm.isNull() or op <= 0.01:
                continue
            w = pm.width() / pm.devicePixelRatio(); h = pm.height() / pm.devicePixelRatio()
            p.setOpacity(op)
            p.drawPixmap(QPointF(snap(cur.right() - w), snap(cur.bottom() - h)), pm)
        p.setOpacity(1.0)


def _screen_shot(widget) -> QPixmap:
    """What is on screen where `widget` is — includes scrcpy's video over the LIVE window."""
    g = widget.frameGeometry()
    scr = widget.screen() or QGuiApplication.primaryScreen()
    return scr.grabWindow(0, g.x() - scr.geometry().x(), g.y() - scr.geometry().y(), g.width(), g.height())


def live_video_size(av_w: int, av_h: int, *, side_w: int,
                    preset: tuple[int, int], full: bool) -> tuple[int, int]:
    """Picture size for one screen's logical available area (Windows display scale already
    applied by Qt). Pure: size and place must use the same screen's numbers."""
    w = av_w - 2 - 8 - side_w
    h = av_h - 2 - 44 - 34
    w = min(w, int(h * 16 / 9))
    if not full:                                  # "Large" on a small or zoomed screen: what fits
        w = min(w, preset[0])
    w = w // 2 * 2
    return w, round(w * 9 / 16)


def _fmt_rtt_ms(ms: float | int | None, unit: str) -> str:
    """Human RTT/delay for LIVE status. ICMP and TCP connect can be 0 ms on a fast LAN —
    never show \"0 ms\" for a successful sample (that looked like a bug)."""
    if ms is None:
        return ""
    try:
        v = float(ms)
    except (TypeError, ValueError):
        return ""
    if v < 0:
        return ""
    return LV.format_rtt_ms(v, unit)


class LiveWindow(QWidget):
    """Windows: the TV's live screen next to the tray, with the panel's own remote beside it.

    Left: the picture. Right: a column with the ring, Back, Home, Pause and the volume, the same
    keys in the same places as on the panel, each with its name; its second page ("Экран и звук")
    holds what is set once. No modes: a click on the picture presses there, the right button is
    Back, the wheel scrolls, the keyboard types, and one line under the picture says so.
    A tool window, not a popup: clicks on the video must not close it.

    scrcpy draws the video (decoded on the GPU) into its own frameless window, born right
    over the video area and *owned* by this window — SDL crashes when its window is
    reparented, or resized after being created off-screen; it is moved only on later
    moves / resizes, and the owner is released before scrcpy stops."""

    SIZES = {"S": (640, 360), "M": (854, 480), "L": (1280, 720)}
    SIDE_W = 232                                  # the remote's column
    # live_mouse: "sdk" (the default) clicks exactly where the PC's pointer is; "uhid" also shows a
    # cursor on the TV, exact with Fling Agent, else the TV's own (relative: it drifts).
    HELP = "Мышь: щелчок — нажать, правая кнопка — назад, колесо — листать."
    HELP_KEYS = "Клавиши: стрелки или WASD, Enter — OK, Backspace — назад."
    HELP_KEYS_ADB = "Клавиши: стрелки, Enter — OK, Backspace — назад. Буквы печатают на ТВ."
    HELP_TYPE = "Клавиатура печатает на ТВ."

    def __init__(self, state: "State"):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.NoDropShadowWindowHint)
        self.state = state
        self.proc = None
        self.title = None
        self.container = None                     # scrcpy's window once it is on the screen
        self._menu = None                         # LIVE's own menu while it is open
        self._owned = None                        # the same window from its birth (hidden): this one owns it
        self._tries = 0
        self._blank = 0                           # health checks since then without a single frame
        self._dark = 0                            # near-black LIVE samples (DRM video plane)
        self._protected = False                   # DRM app / black plane: say so, don't treat as dead encoder
        self._yt_pane = None                      # YouTube embed over the black plane (fling_live_youtube)
        self._drag = None
        self._full = False
        self.translucent = P.translucent_ok(state.conf)
        if self.translucent:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(tr("FlingPort — экран ТВ"))
        self.setWindowIcon(tray_icon())
        root = QVBoxLayout(self); root.setContentsMargins(1, 1, 1, 1); root.setSpacing(0)
        root.setSizeConstraint(QVBoxLayout.SizeConstraint.SetFixedSize)

        # header: ● LIVE · TV · what's on        S M L ⛶ ✕   (drag the window by it)
        self.head = QWidget()
        hl = QHBoxLayout(self.head); hl.setContentsMargins(12, 6, 6, 6); hl.setSpacing(6)
        hl.addWidget(SectionSwitch("live", self.back_to_panel, lambda: None))
        hl.addSpacing(4)
        self.h_name = plain(label("", 11, T.fg_a(0.6)))
        hl.addWidget(self.h_name)
        self.h_now = label("", 11, T.fg_a(0.45))
        self.h_now.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        hl.addWidget(self.h_now, 1)
        # seen only while the picture lags; click for the quality menu
        self.health = QToolButton()
        self.health.setCursor(Qt.CursorShape.PointingHandCursor)
        self.health.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.health.setFont(font(10.5))
        self.health.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.health.setStyleSheet("QToolButton{border:none;border-radius:7px;padding:2px 8px;"
                                  f"color:{Theme.css(T.fg_a(0.7))};background:transparent}}"
                                  f"QToolButton:hover{{background:{Theme.css(T.fg_a(0.09))}}}"
                                  "QToolButton::menu-indicator{image:none;width:0}")
        qm = QMenu(self.health)
        qm.aboutToShow.connect(lambda m=qm: self._quality_menu(m))
        self._menu_keys(qm)
        qm.aboutToHide.connect(lambda: QTimer.singleShot(120, self._focus_picture))   # keys back to the TV
        self.health.setMenu(qm)
        hl.addWidget(self.health)
        self.health.hide()
        self._pings, self._fps, self._bad = [], [], 0
        self._health_details = ""
        self._fps_seen = 0
        self._feed = None                         # Fling Agent's exact cursor (fling_tvagent.CursorFeed)
        self._feed_timer = QTimer(self, interval=16)
        self._feed_timer.timeout.connect(self._feed_tick)
        self.health_timer = QTimer(self, interval=2000)
        self.health_timer.timeout.connect(self._check_health)
        self.full_btn = self._named("full", "Во весь экран", "", lambda: self.set_size("F"))
        hl.addWidget(self.full_btn)
        hl.addSpacing(4)
        hl.addWidget(self._tool("close", "Закрыть LIVE", self.close))
        root.addWidget(self.head)

        self.host = QWidget()
        self.host.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.host.setStyleSheet("background:black")
        self.host_l = QVBoxLayout(self.host); self.host_l.setContentsMargins(0, 0, 0, 0)
        self.msg = label("", 12.5, QColor(255, 255, 255, 170), wrap=True)
        self.msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.retry = QPushButton(tr("Повторить"))     # under the reason, when the picture didn't come
        self.retry.setFont(font(12)); self.retry.setFixedHeight(BTN_H)
        self.retry.setStyleSheet(primary_css(BTN_R, "padding:0 18px;"))
        self.retry.setCursor(Qt.CursorShape.PointingHandCursor)
        self.retry.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.retry.clicked.connect(self.restart)
        self.retry.hide()
        self.host_l.setSpacing(12)
        self.host_l.addStretch(1)
        self.host_l.addWidget(self.msg)
        self.host_l.addWidget(self.retry, 0, Qt.AlignmentFlag.AlignHCenter)
        self.host_l.addStretch(1)
        mid = QWidget()
        ml = QHBoxLayout(mid); ml.setContentsMargins(8, 0, 0, 0); ml.setSpacing(0)
        ml.addWidget(self.host, 0, Qt.AlignmentFlag.AlignTop)
        self.side = QStackedWidget()
        self.side.setFixedWidth(self.SIDE_W)
        for page in (self._remote_page(), self._screen_page()):
            a = QScrollArea()                     # a low screen (1366×768 at 200 %): the column scrolls
            a.setWidgetResizable(True)
            a.setFrameShape(QFrame.Shape.NoFrame)
            a.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            a.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            a.setStyleSheet("QScrollArea{background:transparent;border:none}")
            a.setWidget(page)
            page.setAutoFillBackground(False)
            a.viewport().setAutoFillBackground(False)
            self.side.addWidget(a)
        ml.addWidget(self.side)
        root.addWidget(mid)
        # one quiet line: what a click on the picture does right now / what's going on
        self.hint = label("", 12, T.fg_a(0.7))
        self.hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.hint_row = padded(self.hint, 10, 7, 14, 9)
        root.addWidget(self.hint_row)
        self.status_text = ""

        self._opening = False                     # asked for the picture, scrcpy not started yet
        self._keyhook = P.LiveKeyHook(lambda vk, shift, rep: state.bridge.call.emit(
            lambda: self._live_key(vk, rep)))
        state.field_changed.connect(self._sync_keys)
        self._apply_size()

        sc = QShortcut(QKeySequence("Escape"), self)
        sc.activated.connect(self._escape)
        state.screen.changed.connect(self._sync)
        state.changed.connect(self._sync)         # a start that failed is told by the state only
        state.changed.connect(self._sync_now)
        self._sync_now()
        install_file_drop(self, state)            # files dropped on the window go to the TV

    def _tool(self, icon, tip, on, repeat=False):
        b = QToolButton()
        b.setIcon(live_icon(icon, 18, T.fg_a(0.85)))
        b.setIconSize(QSize(18, 18))
        b.setFixedSize(32, 30)
        b.setToolTip(tip)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setAutoRepeat(repeat)
        if repeat:
            b.setAutoRepeatDelay(350); b.setAutoRepeatInterval(140)
        b.setStyleSheet("QToolButton{border:none;border-radius:7px;background:transparent}"
                        f"QToolButton:hover{{background:{Theme.css(T.fg_a(0.09))}}}"
                        f"QToolButton:pressed{{background:{Theme.css(T.acc_a(0.25))}}}")
        b.clicked.connect(on)
        return b

    def _named(self, icon, name, tip, on):
        """A key with its name beside the icon."""
        b = self._tool(icon or "back", tip, on or (lambda: None))
        if icon:
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        else:
            b.setIcon(QIcon()); b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        b.setFont(font(12))
        b.setText(" " + name if icon else tr(name) + " ▾")
        b.setStyleSheet(b.styleSheet() + f"QToolButton{{color:{Theme.css(T.fg_a(0.85))};padding:0 7px}}"
                        "QToolButton::menu-indicator{image:none;width:0}")
        b.setMinimumWidth(0); b.setMaximumWidth(16777215)
        b.setFixedHeight(30)
        return b

    # -- the column: the panel's remote, and its second page

    def _key(self, name):
        return VK.key(self.state, KEY[name])

    def _page(self, gap):
        w = QWidget()
        v = QVBoxLayout(w); v.setContentsMargins(14, 0, 14, 0); v.setSpacing(gap)
        return w, v

    def _wide(self, icon, text, on, accent=False):
        b = Pill(icon, " " + tr(text), on)
        b.setFont(font(12, QFont.Weight.DemiBold))
        b.setFixedHeight(32)
        if accent:
            b.set_accent(True)
        return b

    def _remote_page(self):
        w, v = self._page(8)
        pad, self._dpad = build_dpad(self._key)
        self._held_keys = {n: VK.Key(self.state, KEY[n]) for n in _REMOTE_REPEAT}      # the keyboard's
        pad.layout().setContentsMargins(0, 0, 0, 0)
        v.addWidget(pad)
        self.kb_switch = KeyboardRow(self._keys_on(), self._set_keys, margins=(0, 0, 0, 0), width=self.SIDE_W - 28)
        v.addWidget(self.kb_switch)
        v.addWidget(self._wide("pause", "Пауза / Играть", self._key("play_pause")))
        self.r_vol = VolumeRow(self.state)
        self.r_vol.layout().setContentsMargins(0, 3, 0, 3)
        v.addWidget(self.r_vol)
        self.vol_keys = VK.row(self.state)
        v.addWidget(self.vol_keys)
        v.addStretch(1)
        self.screen_btn = self._wide("tv", "Экран и звук", lambda: self.show_page(1))
        v.addWidget(self.screen_btn)
        return w

    def _screen_page(self):
        w, v = self._page(4)

        def group(title, names, on):
            v.addWidget(label(title, 12, T.fg_a(0.7)))
            seg = Segmented(names, 0, on, stretch=True)
            v.addWidget(seg)
            v.addSpacing(6)
            return seg
        self.audio_seg = group("Звук слышно", ["Из ТВ", "Из компьютера"], lambda i: self._toggle_audio(i == 1))
        self.audio_seg.setToolTip("Из компьютера: на самом ТВ звук может пропасть. Видео перезапустится.")
        self.size_seg = group("Размер окна", ["Малый", "Средний", "Большой"], lambda i: self.set_size("SML"[i]))
        self.mouse_seg = group("Курсор на экране ТВ", ["Скрыт", "Виден"],
                               lambda i: self._set_mouse("uhid" if i else "sdk"))
        self.agent_box = AUI.Box(self.state, "live", installed=self._agent_came)
        self.agent_box.hide()
        v.insertWidget(v.count() - 1, self.agent_box)
        self.quality_btn = self._wide("tv", "", lambda: None)
        self.quality_btn.setIcon(QIcon())
        self.quality_btn.clicked.connect(self._quality_popup)
        v.addWidget(self.quality_btn)
        v.addSpacing(2)
        v.addWidget(self._wide("power", "Включить или выключить ТВ", self._key("power")))
        v.addStretch(1)
        v.addWidget(self._wide("back", "К пульту", lambda: self.show_page(0), accent=True))
        return w

    def show_page(self, i: int):
        self._page_labels()
        self.side.setCurrentIndex(i)

    def _agent_line(self):
        """Under the cursor's switch: the exact cursor needs Fling Agent, and what that is."""
        box = self.agent_box
        box.sync()
        box.fit(self.SIDE_W - 28)
        box.setVisible(self.state.conf.get("live_mouse") == "uhid" and not self._agent_here()
                       and (AUI.WA.info(self.state) or {}).get("state") in ("missing", "old", "silent"))

    def _agent_came(self):
        if self.isVisible() and self.state.conf.get("live_mouse") == "uhid":
            self.restart()                               # the exact cursor joins at the start of the picture

    def _page_labels(self):
        c = self.state.conf
        self._agent_line()
        self.audio_seg.select(1 if c.get("live_audio") else 0)
        self.size_seg.select(-1 if self._full else "SML".index(self._size()))
        self.mouse_seg.select(1 if c.get("live_mouse") == "uhid" else 0)
        short = {"auto": "Авто", "clear": "Чётче", "smooth": "Быстрее", "saver": "Экономно"}
        self.quality_btn.setText(tr("Качество") + ": " + tr(short[self._quality()]) + " ▾")

    def _quality_popup(self):
        m = QMenu(self)
        self._menu_keys(m)
        self._quality_menu(m)
        b = self.quality_btn
        m.exec(b.mapToGlobal(b.rect().bottomLeft()))
        QTimer.singleShot(120, self._focus_picture)

    def _hint(self):
        # one line under the keys: elide a long hint with … (full text in the tooltip), not cut mid-word
        full = self.status_text or tr(self.HELP) + " " + tr(
            self.HELP_TYPE if not self._keys_drive() else self.HELP_KEYS if self.state.tv_paired else self.HELP_KEYS_ADB)
        w = self.hint.width()
        self.hint.setText(self.hint.fontMetrics().elidedText(full, Qt.TextElideMode.ElideRight, w) if w > 40 else full)
        self.hint.setToolTip(full if self.hint.text() != full else "")

    # -- the computer's keyboard: the remote's keys, or typing on the TV

    def _keys_on(self) -> bool:
        return self.state.conf.get("live_keys", True) is not False

    def _keys_drive(self) -> bool:
        """The switch is on and the TV has no text field open: then the letters are for that field."""
        return self._keys_on() and self.state.tv_field is None

    def _set_keys(self, on: bool):
        self.state.conf["live_keys"] = bool(on)
        save_conf(self.state.conf)
        self._sync_keys()

    def _sync_keys(self, *_):
        h = self._keyhook
        h.windows = frozenset(int(x) for x in (self.winId(), self.container) if x)
        h.keys = set(Panel._VK_QT) | {h.VK_ESCAPE}
        # a letter that isn't a key of the remote isn't typed either. Only a paired remote tells of an
        # open text field: without it (ADB alone) letters always go to the TV, else nothing could be typed
        h.swallow_all = self.state.tv_paired
        if not h.swallow_all:
            h.keys -= h.TEXT
        h.on = self.isVisible() and self._keys_drive() and self._menu is None
        self._hint()

    def _menu_keys(self, m):
        """While a menu of LIVE is open the keys are the menu's: it doesn't become the foreground
        window, so the hook would still send the arrows, Enter and Esc to the TV."""
        def shown():
            self._menu = m
            self._sync_keys()

        def hidden():
            if self._menu is m and not m.isVisible():
                self._menu = None
                self._sync_keys()
        m.aboutToShow.connect(shown)
        m.aboutToHide.connect(lambda: QTimer.singleShot(120, hidden))    # not the Enter that chose, still held

    def _live_key(self, vk, repeat):
        if not self.isVisible():
            return
        name = "back" if vk == P.RemoteKeyHook.VK_ESCAPE else _REMOTE_BY_QT.get(Panel._VK_QT.get(vk))
        if name is None or name not in KEY or (repeat and name not in _REMOTE_REPEAT):
            return
        if vk == P.RemoteKeyHook.VK_ESCAPE:
            self._escape()
            return
        if name in _REMOTE_REPEAT:
            self._held_keys[name].press(repeat)
        else:
            self.state.tv_key(KEY[name])
        b = self._dpad.get(name)
        if b is not None and b.isVisible():
            b.setDown(True)
            soon(b, 120, lambda: b.setDown(False))

    def _escape(self):
        """Esc is Back while the TV is on the screen (scrcpy does the same with the keyboard on it)."""
        if self.container:
            self.state.tv_key(KEY["back"])
        else:
            self.close()

    def _set_mouse(self, value):                  # scrcpy takes it only at start: the video restarts
        if self.state.conf.get("live_mouse", "sdk") == value:
            return
        self.state.conf["live_mouse"] = value
        save_conf(self.state.conf)
        if self.isVisible():
            self.restart()

    # Each name is what the quality is: size, frame rate, bit rate (fling_live.QUALITY).
    QUALITY_NAMES = (("auto", "Авто: 1280 px · 60 к/с · 6 Мбит/с", "Если сеть не успевает, снижается до 960 px · 30 к/с"),
                     ("clear", "1920 px · 30 к/с · 8 Мбит/с", "Чётче, но задержка больше"),
                     ("smooth", "960 px · 60 к/с · 4 Мбит/с", "Самый быстрый отклик"),
                     ("saver", "960 px · 30 к/с · 2 Мбит/с", "Для медленной сети"))

    def _quality(self) -> str:
        q = self.state.conf.get("live_quality", "auto")
        return q if q in QUALITY else "auto"

    def _quality_menu(self, m):
        m.clear()
        cur = self._quality()
        for key, title, tip in self.QUALITY_NAMES:
            a = m.addAction(title, lambda k=key: self._set_quality(k))
            a.setCheckable(True); a.setChecked(key == cur); a.setToolTip(tr(tip))
        m.setToolTipsVisible(True)
        m.addSeparator()
        m.addAction(self._health_details or tr("Проверяю связь с ТВ…")).setEnabled(False)
        if self._agent_here():                       # the measurement needs Fling Agent's cursor
            m.addSeparator()
            a = m.addAction(tr("Диагностика LIVE…"), self._diagnose)
            a.setEnabled(not getattr(self, "_measuring", False))

    def _agent_here(self) -> bool:
        res = (getattr(self.state, "tv_health", None) or {}).get(self.state.ip or "")
        return bool(res and res.get("source") == "app")

    def _diagnose(self):
        """LIVE diagnostics: five readings of the response time with Fling Agent's cursor, the ping,
        the frame rate and the codec, then one line of advice. Shown under the keys and logged."""
        ip, hwnd = self.state.ip, self.container
        if not (ip and hwnd and _ADB and P.IS_WIN) or getattr(self, "_measuring", False):
            return
        self._measuring = True
        self._status(tr("Диагностика LIVE…"))
        samples: list = []

        def done(ms, e):
            self._measuring = False
            pings = [p for p in self._pings if p is not None]
            rtt = sorted(pings)[len(pings) // 2] if pings else None
            if ms is None:
                self._status(tr("Не получилось: курсор Fling Agent не виден на экране ТВ (открыты настройки ТВ или "
                                "заставка). Откройте главный экран ТВ и повторите."))
                return
            self._delay_ms = ms
            _ms = "мс" if is_russian() else "ms"
            fps = self._fps[-1][0] if self._fps else None
            codec, hw = getattr(self.state.screen, "codec_used", ("h264", False))
            parts = [tr("Отклик") + f" {_fmt_rtt_ms(ms, _ms)}"
                     + (f" ({_fmt_rtt_ms(min(samples), _ms)}–{_fmt_rtt_ms(max(samples), _ms)})" if len(samples) > 1 else "")]
            if rtt is not None:
                parts.append(tr("пинг") + f" {_fmt_rtt_ms(rtt, _ms)}")
            if fps:
                parts.append(f"{fps} " + tr("к/с"))
            parts.append(("H.265" if codec == "h265" else "H.264") + f" ({tr('аппаратно') if hw else tr('программно')})")
            if rtt is not None and rtt > 40:
                tip = tr("Сеть до ТВ медленная: поставьте ТВ ближе к роутеру или подключите кабелем.")
            elif ms > 100 and self._quality() != "smooth":
                tip = tr("Быстрее отклик — при 960 px · 60 к/с.")
            else:
                tip = tr("Всё в порядке.")
            line = " · ".join(parts) + ". " + tip
            print("live diagnostics:", line, flush=True)
            self._status(line)
            self._show_health()
        self.state.bg(lambda: AG.measure_delay(_ADB, _adb_serial(ip), lambda: P.window_pixels(hwnd), 5, samples), done)

    def _set_quality(self, key, note=""):
        self.state.conf["live_quality"] = key
        save_conf(self.state.conf)
        self._page_labels()
        self._bad = 0
        if note:
            self._status(note)
        if self.isVisible():
            self.restart()

    def _check_health(self):
        """Every 2 s while the picture runs: the network delay to the TV (one ping, no
        process) and how many frames scrcpy had to skip to stay live."""
        sc = self.state.screen
        if not self.isVisible() or not sc.running("live") or not self.container:
            return
        text = "".join(sc.output)
        lines = re.findall(r"(\d+) fps(?: \(\+(\d+) frames? skipped\))?", text)
        new = lines[self._fps_seen:]
        self._fps_seen = len(lines)
        for f, skipped in new:
            self._fps = (self._fps + [(int(f), int(skipped or 0))])[-5:]
        self._check_blank(any(int(f) for f, _ in new))
        ip = self.state.ip

        def work():
            rtt = P.ping_ms(ip) if ip else None
            dark = None
            hwnd = self.container
            if (hwnd and P.IS_WIN and not getattr(self, "_measuring", False)
                    and not (self._yt_pane and self._yt_pane.active)):
                got = P.window_pixels(hwnd)
                if got:
                    w, h, buf = got
                    # Centre patch: chrome at the edges can stay lit while DRM video is black
                    x0, y0, x1, y1 = w // 4, h // 4, 3 * w // 4, 3 * h // 4
                    bright = 0
                    ys = max(1, (y1 - y0) // 16)
                    xs = max(1, (x1 - x0) // 16)
                    for y in range(y0, y1, ys):
                        row = y * w * 4
                        for x in range(x0, x1, xs):
                            i = row + x * 4
                            bright = max(bright, (buf[i] + buf[i + 1] + buf[i + 2]) // 3)
                            if bright >= 12:
                                break
                        if bright >= 12:
                            break
                    dark = bright < 8
            return rtt, dark

        def done(res, e):
            rtt, dark = (res if isinstance(res, tuple) else (None, None))
            self._pings = (self._pings + [rtt])[-5:]
            self._check_protected(dark)
            self._show_health()
        self.state.bg(work, done)

    def _drm_note(self) -> str:
        return tr("Видео защищено (DRM): картинка в LIVE чёрная — так задумано. Пульт и «что играет» работают. "
                  "Меню ТВ видны; SmartTube обычно показывается без чёрного экрана.")

    def _yt_link_note(self) -> str:
        return tr("YouTube на ТВ защищён от записи. Свяжите YouTube по коду — ролик появится здесь вместо чёрного экрана.")

    def _yt_ok_note(self) -> str:
        if self.state.conf.get("live_audio"):
            return tr("YouTube: ролик здесь со звуком. На ТВ можно приглушить. «Из ТВ» — звук только с телевизора.")
        return tr("YouTube: картинка здесь, звук на ТВ. «Из компьютера» — звук тоже здесь.")

    def _fg_package(self) -> str:
        tvm = getattr(self.state, "tvm", None) or {}
        return (tvm.get("package") or "").strip()

    def _scrcpy_visible(self, on: bool):
        hwnd = self.container
        if not (hwnd and P.IS_WIN):
            return
        import ctypes
        ctypes.windll.user32.ShowWindow(ctypes.c_void_p(hwnd), 5 if on else 0)   # SW_SHOW / SW_HIDE

    def _yt_pane_get(self):
        if self._yt_pane is None:
            self._yt_pane = YT.LiveYtPane(self.host, self._yt_pane_changed)
        return self._yt_pane

    def drop_tv_picture(self):
        """Another TV, or LIVE starting over: forget DRM state and the last TV's YouTube page."""
        self._dark = 0
        self._protected = False
        if self._yt_pane:
            self._yt_pane.clear()
        self._scrcpy_visible(True)

    def yt_stop(self):
        """Close the YouTube page for good (LIVE closes, FlingPort quits): its sound stops with it."""
        pane, self._yt_pane = self._yt_pane, None
        if pane:
            pane.close()

    def _yt_pane_changed(self, kind: str):
        """Hide scrcpy only after the YouTube video is on screen; on error show scrcpy and the DRM note."""
        if kind == "shown":
            if not self._protected:               # the TV left the video while the page was opening
                self._yt_pane.clear()
                return
            self._scrcpy_visible(False)
            self.msg.hide()
            self._status(self._yt_ok_note())
            return
        if kind in ("failed", "cleared"):
            self._scrcpy_visible(True)
            if kind == "failed" and self._protected:
                self._status(self._drm_note())

    def _yt_companion(self, force: bool = False):
        """When official YouTube blanks LIVE: play the same video id in a muted embed (sound on TV)."""
        pkg = self._fg_package()
        yt = YT.is_youtube_pkg(pkg) or bool(getattr(self.state, "yt_live", False))
        if not (self._protected and yt and P.IS_WIN):
            if self._yt_pane:
                self._yt_pane.clear()
            self._scrcpy_visible(True)
            return
        vid = YT.video_id_of(self.state)
        if not vid:
            self._status(self._yt_link_note())
            if self._yt_pane:
                self._yt_pane.clear()
            self._scrcpy_visible(True)
            return
        pane = self._yt_pane_get()
        mute = not bool(self.state.conf.get("live_audio"))
        pane.set_video(vid, YT.elapsed_of(self.state), YT.playing_of(self.state), mute=mute)
        if pane.active:
            self._scrcpy_visible(False)
            self.msg.hide()
            if force or self.status_text in ("", self._drm_note(), self._yt_link_note(),
                                             self._yt_ok_note()):
                self._status(self._yt_ok_note())
            return
        # Page not on screen yet, or WebView2 failed: keep scrcpy and the usual DRM text.
        self._scrcpy_visible(True)
        if pane.failed:
            self._status(self._drm_note())
        elif force or self.status_text in ("", self._yt_ok_note(), self._yt_link_note()):
            self._status(self._drm_note())

    def _check_protected(self, dark: bool | None = None):
        """DRM apps blank the video plane in LIVE — package list and/or a dark centre sample."""
        note = self._drm_note()
        pkg = self._fg_package()
        by_pkg = AG.capture_secure(pkg)
        if dark is True:
            self._dark = min(5, self._dark + 1)
        elif dark is False:
            self._dark = max(0, self._dark - 1)
        playing = (getattr(self.state, "tvm", None) or {}).get("state") in ("PLAYING", "BUFFERING", "PAUSED")
        want = (by_pkg and (playing or self._dark >= 1)
                or (self._dark >= 2 and (playing or bool(pkg)))
                or (YT.is_youtube_pkg(pkg) and bool(YT.video_id_of(self.state))))
        if want and not self._protected:
            self._protected = True
            self._sync_now()
            self._yt_companion(force=True)
            if not (self._yt_pane and self._yt_pane.active):
                if P.IS_WIN and YT.is_youtube_pkg(pkg) and not YT.video_id_of(self.state):
                    self._status(self._yt_link_note())           # the YouTube pane is Windows' (WebView2)
                elif not (self._yt_pane and self._yt_pane.loading):
                    self._status(note)
        elif want and self._protected:
            self._yt_companion()
        elif not want and self._protected:
            self._protected = False
            if self._yt_pane:
                self._yt_pane.clear()
            self._scrcpy_visible(True)
            if self.status_text in (note, self._yt_link_note(), self._yt_ok_note()):
                self._status("")

    def _check_blank(self, frames: bool):
        """scrcpy shows its window when the TV's encoder starts, before a frame: black, without a word."""
        note = tr("ТВ пока не передаёт картинку. Если он спит, включите его.")
        if self._protected:
            return                              # DRM black is expected; don't call it a dead encoder
        if frames:
            self._blank = None                    # it runs; a still screen sends nothing, that's fine
            if self.status_text == note:
                self._status("")
        elif self._blank is not None:
            self._blank += 1
            if self._blank == 3:                  # ~4 s
                self._status(note)

    def _show_health(self):
        _ms, _s = ("мс", "с") if is_russian() else ("ms", "s")
        pings = [p for p in self._pings if p is not None]
        lost = len(self._pings) - len(pings)
        rtt = sorted(pings)[len(pings) // 2] if pings else None          # median: one slow ping isn't a problem
        shown = sum(f for f, _ in self._fps); skipped = sum(k for _, k in self._fps)
        skip_part = skipped / (shown + skipped) if shown + skipped >= 10 else 0.0
        fps = self._fps[-1][0] if self._fps else None
        level, why = 0, []
        if rtt is None and self._pings:
            level, why = 2, [tr("ТВ не отвечает по сети")]
        else:
            if lost >= 2:
                level = max(level, 2); why.append(tr("сеть теряет пакеты"))
            if rtt is not None and rtt > 120:
                level = max(level, 2); why.append(tr("большая задержка сети") + f" ({_fmt_rtt_ms(rtt, _ms)})")
            elif rtt is not None and rtt > 50:
                level = max(level, 1)
            if skip_part > 0.25:
                level = max(level, 2); why.append(tr("кадры не успевают") + f" ({skip_part:.0%})")
            elif skip_part > 0.08:
                level = max(level, 1)
        col = {0: "#30d158", 1: "#ffd60a", 2: "#ff453a"}[level]
        # the video's latency when Fling Agent measured it (as measured: a Wi-Fi ping spike isn't
        # the video's latency), else only the ping: the video also waits for the TV's encoder
        delay = getattr(self, "_delay_ms", None)
        self.health.setText(tr("Тормозит"))
        self.health.setVisible(level == 2)
        details = ([tr("Отклик") + f": ≈{_fmt_rtt_ms(delay, _ms)}"] if delay is not None else []) + \
                  [tr("Пинг до ТВ") + ": " + (_fmt_rtt_ms(rtt, _ms) if rtt is not None else tr("нет ответа"))
                   + (f", {tr('потеряно')} {lost}/{len(self._pings)}" if lost else "")]
        if fps is not None:
            details.append(tr("Кадров") + f": {fps}/{_s}" + (f", {tr('пропущено')} {skip_part:.0%}" if skipped else "")
                           + ("" if fps else " " + tr("(экран ТВ не меняется — это нормально)")))
        self._health_details = " · ".join(details)
        self.health.setToolTip(tr("Как идёт видео") + "\n" + self._health_details + "\n" +
                               tr("Пинг — медиана из последних ответов сети (раз в 2 с), не задержка картинки.")
                               + "\n" +
                               (tr("Отклик замерил Fling Agent: курсор в углу ТВ и время, когда он появился здесь.")
                                if delay is not None else
                                tr("Это только пинг. ТВ добавляет ещё 50–150 мс, точнее покажет Fling Agent. "
                                   "Быстрее всего — 960 px · 60 к/с."))
                               + "\n" + tr("Нажмите — выбрать качество."))
        self._paint_health_dot(col)
        self._bad = self._bad + 1 if level == 2 else 0
        if level == 2 and self._bad >= 2:
            msg = tr("Видео может запаздывать: ") + ", ".join(why) + "."
            if self._quality() == "auto" and self.state.screen.live_quality != "saver":
                self.state.conf["live_quality_auto_step"] = True
                self._status(msg + " " + tr("Снижаю до 960 px · 30 к/с…"))
                self._bad = 0
                soon(self, 1500, lambda: self._restart_saver())
            else:
                saver = self.state.screen.live_quality == "saver"     # what runs now, auto included
                self._status(msg + " " + (tr("Это уже минимальное качество — проверьте Wi-Fi.") if saver
                                          else tr("Попробуйте 960 px · 30 к/с.")))
        elif level < 2 and self.status_text.startswith(tr("Видео может запаздывать: ")):
            self._status("")

    def _restart_saver(self):
        """Auto quality: the network can't keep up, so the next start uses "saver"."""
        self._auto_saver = True
        if self.isVisible():
            self.restart()

    def _paint_health_dot(self, col):
        b = self.health
        b.setStyleSheet("QToolButton{border:none;border-radius:7px;padding:2px 8px;"
                        f"color:{Theme.css(T.fg_a(0.7))};background:transparent}}"
                        f"QToolButton:hover{{background:{Theme.css(T.fg_a(0.09))}}}"
                        "QToolButton::menu-indicator{image:none;width:0}")
        # the dot in its colour, the rest quiet: rich text isn't possible on a QToolButton, so an icon
        pm = QPixmap(20, 20); pm.setDevicePixelRatio(2); pm.fill(Qt.GlobalColor.transparent)
        pp = QPainter(pm); pp.setRenderHint(QPainter.RenderHint.Antialiasing)
        pp.setPen(Qt.PenStyle.NoPen); pp.setBrush(QColor(col)); pp.drawEllipse(QRectF(2, 2, 6, 6)); pp.end()
        b.setIcon(QIcon(pm)); b.setIconSize(QSize(10, 10))
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

    def _toggle_audio(self, on):
        if bool(self.state.conf.get("live_audio")) == bool(on):
            return
        self.state.conf["live_audio"] = bool(on)
        save_conf(self.state.conf)
        # YouTube companion: swap mute on the embed without restarting scrcpy
        if self.isVisible() and self._yt_pane and self._yt_pane.active:
            self._yt_companion(force=True)
            return
        if self.isVisible():
            self.restart()

    def _check_audio(self):
        """scrcpy keeps the video when the TV can't send sound: say so, quietly."""
        if not self.state.screen.live_audio or not self.state.screen.running("live"):
            return
        text = "".join(self.state.screen.output).lower()
        bad = [l for l in text.splitlines() if "audio" in l and
               any(w in l for w in ("disabled", "fail", "error", "not supported", "could not", "cannot"))
               and "retrying" not in l]
        if bad:
            self.status_text = tr("Звук с этого ТВ не передаётся")
            self._hint()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(T.fg_a(0.16), 1))
        bg = QColor(T.bg); bg.setAlphaF(1.0)
        if not self.translucent:
            p.fillRect(self.rect(), bg)
        p.setBrush(bg)
        p.drawRoundedRect(r, 10, 10)

    def _size(self) -> str:
        s = self.state.conf.get("live_size")
        return s if s in self.SIZES else "M"

    def _target_screen(self):
        """One screen for size and place: under the cursor, like the panel (Windows scale is
        already in that screen's logical availableGeometry)."""
        return (QGuiApplication.screenAt(QCursor.pos())
                or self.screen()
                or QGuiApplication.primaryScreen())

    def _video_size(self, screen=None):
        scr = screen or self._target_screen()
        av = scr.availableGeometry()
        return live_video_size(av.width(), av.height(), side_w=self.SIDE_W,
                               preset=self.SIZES[self._size()], full=self._full)

    def _apply_size(self, screen=None):
        screen = screen or self._target_screen()
        w, h = self._video_size(screen)
        self.host.setFixedSize(w, h)
        room = screen.availableGeometry().height() - 2 - self.head.sizeHint().height() - self.hint_row.sizeHint().height()
        pages = [self.side.widget(i).widget() for i in range(self.side.count())]
        need = [p.minimumSizeHint().height() for p in pages]
        high = min(max(h, *need), max(room, 120))
        self.side.setFixedHeight(high)
        for p, n in zip(pages, need):             # its scroll bar stands in the margin, not over the keys
            p.layout().setContentsMargins(14, 0, 4 if n > high else 14, 0)
        self.full_btn.setText(" " + tr("Выйти из полного экрана" if self._full else "Во весь экран"))
        self._page_labels()

    def set_size(self, key):
        if key == "F":
            self._full = not self._full
        else:
            self._full = False
            self.state.conf["live_size"] = key
            save_conf(self.state.conf)
        scr = self._target_screen()                # one screen for size + place + deferred place
        self._apply_size(scr)
        self.layout().activate()                  # the new size now, so place() sees it
        self.adjustSize()
        self.place(scr)
        soon(self, 0, lambda s=scr: self.place(s))
        QTimer.singleShot(30, self._place)

    def place(self, screen=None):
        """Next to the tray, like the panel; centred when it fills the screen. Resolves the
        screen once (or uses the one passed in) for both size and move — deferred place keeps it."""
        scr = screen or self._target_screen()
        self._apply_size(scr)
        self.layout().activate()
        self.adjustSize()
        full, av = scr.geometry(), scr.availableGeometry()
        if self._full:
            self.move(av.left() + (av.width() - self.width()) // 2, av.top() + (av.height() - self.height()) // 2)
            return
        m = 8
        x = av.right() - self.width() - m
        y = av.top() + m if av.top() > full.top() else av.bottom() - self.height() - m
        if av.left() > full.left():
            x = av.left() + m
        self.move(max(av.left(), x), max(av.top(), y))

    def _sync_now(self):
        s = self.state
        dev = s.device["name"] if s.device else ""
        self.h_name.setText(dev)                 # right after the switch: nothing before it to part it from
        st = s.status if s.panel == "casting" else {}
        tvm = getattr(s, "tvm", {}) or {}
        title = st.get("title") or tvm.get("title") or ""
        sub = st.get("subtitle") or tvm.get("artist") or app_name(tvm.get("package")) or ""
        now = " — ".join(x for x in (title, sub) if x)
        self.h_now.setText((("· " if dev else "") + now) if now else "")     # a dot only between the two
        self.h_now.setToolTip(now)
        known = tv_volume_known(s) is not None or volume_asked(s)     # asked: the slider with "…"
        self.r_vol.setVisible(known)
        self.vol_keys.setVisible(not known)
        (self.r_vol if known else self.vol_keys).sync()
        if self.isVisible():                      # paired meanwhile, another TV: whose the letters are
            self._sync_keys()
            if self._protected:
                self._yt_companion()

    def show_from(self, panel):
        """Grow out of the panel: the panel's picture turns into this window's."""
        a, ra = panel.grab(), panel.frameGeometry()
        self._full = False
        self._apply_size()
        self.layout().activate()
        self.adjustSize()
        self.place()
        rb = QRect(self.pos(), self.size())
        self.msg.setText(tr("Подключаюсь к экрану ТВ…"))
        self.msg.show()
        b = self.grab()
        panel.hide()

        def done():
            self.move(rb.topLeft())
            self.show(); self.raise_(); self.activateWindow()
            P.force_foreground(int(self.winId()))
        self._morph = Morph(a, b, ra, rb, done)
        self._morph.start()

    def back_to_panel(self):
        """Shrink back into the panel (the video stops)."""
        panel = getattr(self.state, "_panel_ref", None)
        a, ra = _screen_shot(self), self.frameGeometry()
        self.close()
        if panel is None:
            return
        if ST.mode(self.state.conf) == "studio":
            panel.show_panel()
            return
        panel.sync()
        panel.place()
        rb = QRect(panel.pos(), panel.size())
        b = panel.grab()
        self._morph = Morph(a, b, ra, rb, lambda: panel.show_panel(fade=False))
        self._morph.start()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.head.geometry().contains(e.position().toPoint()):
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        if self.head.geometry().contains(e.position().toPoint()):
            self.set_size("F")                    # double-click the header: full screen and back

    def showEvent(self, e):
        super().showEvent(e)
        self.state.tva.watch(self)                # the volume here stays the TV's own
        self._keyhook.start()
        self._sync_keys()
        # also while an earlier opening is still busy (closed and opened again): its answer comes here
        if self.container is None and not self.state.screen.running("live"):
            QTimer.singleShot(50, self.start)     # after the layout settles: scrcpy is born in place

    def _status(self, text):
        self.status_text = text
        self._hint()

    def start(self):
        self._drop_container()
        self.retry.hide()
        self.msg.setText(tr("Подключаюсь к экрану ТВ…"))
        self.msg.show()
        self._status(tr("Подключаюсь к экрану ТВ…"))
        sc = self.state.screen
        c = self.state.conf
        if c.get("live_mouse_v") != 2:            # 0.5.4: "uhid" was the default and drifted: move to "sdk" once
            if c.get("live_mouse", "uhid") == "uhid":
                c["live_mouse"] = "sdk"
            c["live_mouse_v"] = 2
            save_conf(c)
        if c.get("live_mouse") == "view" or c.get("live_kb") == "off":   # modes of up to 0.13.4
            c["live_mouse"] = "sdk" if c.get("live_mouse") == "view" else c.get("live_mouse", "sdk")
            c.pop("live_kb", None)
            save_conf(c)
        sc.live_geom = self._geom()
        sc.live_audio = bool(self.state.conf.get("live_audio"))
        sc.live_mouse = self.state.conf.get("live_mouse", "sdk")
        self._cursor_off()
        # "TV cursor" with Fling Agent: exact clicks (absolute mouse) and the agent draws the cursor
        # where the computer's mouse points — the relative HID cursor drifts (Android accelerates it)
        sc.on_feed = self._cursor_on if sc.live_mouse == "uhid" and _ADB else None
        q = self._quality()
        sc.live_quality = ("saver" if q == "auto" and (getattr(self, "_auto_saver", False)
                                                       or TS.prefers_saver(self.state)) else q)   # tailnet: start light
        self._pings, self._fps, self._fps_seen, self._bad = [], [], 0, 0
        self._health_details = ""
        self.health.hide()
        self.state.last_error = None              # the reason shown is this start's own
        self._opening = True
        sc.open("live", on_started=self._started)

    def restart(self):
        """Start again the moment the old scrcpy is gone (it closes in ~0.1 s), not after a fixed wait."""
        self.drop_tv_picture()
        self._drop_container()
        sc = self.state.screen
        old = sc.proc if sc.running() else None
        sc.stop()
        if old is None:
            QTimer.singleShot(0, self.start)
            return
        done = [False]

        def go(*_):
            if not done[0]:
                done[0] = True
                if self.isVisible():
                    self.start()
        old.finished.connect(go)
        QTimer.singleShot(1500, go)               # it hangs: start anyway (open() stops it again)

    def _started(self, proc, title):
        self._opening = False
        if not self.isVisible():                  # closed while it was connecting
            self.state.screen.stop()
            return
        if proc.state() == proc.ProcessState.NotRunning:      # didn't start: the reason is already shown
            return
        self._drop_container()                    # another codec or mouse: the last one's window is gone
        self.retry.hide()
        self.msg.setText(tr("Подключаюсь к экрану ТВ…"))
        self.msg.show()
        self._status(self.msg.text())
        self.proc, self.title = proc, title
        self._tries = self._blank = self._fps_seen = self._dark = 0
        self._protected = False
        self._fps = []
        self._find(proc)

    def _find(self, proc):
        """Wait for scrcpy's window, then adopt it. It is created hidden and shown once the TV's
        video starts: until then the message stays."""
        if proc is not self.proc:                 # started again meanwhile: that one looks for its own
            return
        if self.proc is None or self.proc.state() == self.proc.ProcessState.NotRunning:
            return
        import ctypes
        hwnd, shown = P.window_by_title(self.title)
        if hwnd and hwnd != self._owned:
            GWLP_HWNDPARENT = -8                  # owner: above this window, minimised with it
            ctypes.windll.user32.SetWindowLongPtrW(ctypes.c_void_p(hwnd), GWLP_HWNDPARENT,
                                                   ctypes.c_void_p(int(self.winId())))
            self._owned = hwnd
        if not shown:
            self._tries += 1
            if self._tries == 500:                # ~20 s; the picture is still taken if it comes later
                self._fail(tr("Экран ТВ не появился."))
            # looked for often: the picture is up the moment it exists
            soon(self, 40 if self._tries < 500 else 250, lambda: self._find(proc))
            return
        self.container = hwnd
        self._sync_keys()
        self.msg.hide(); self.retry.hide()
        if self._geom() != self.state.screen.live_geom:       # moved or resized while it was connecting
            self._place()
        QTimer.singleShot(100, self._focus_picture)   # the keyboard goes to the TV from the start
        saver_auto = self.state.screen.live_quality == "saver" and self._quality() == "auto"
        self._status("" if not saver_auto else
                     tr("Через Tailscale — 960 px · 30 к/с. Качество — в «Экран и звук».")
                     if TS.prefers_saver(self.state) and not getattr(self, "_auto_saver", False) else
                     tr("Сеть не успевала — снизил до 960 px · 30 к/с. Качество — в «Экран и звук»."))
        self.health_timer.start()
        QTimer.singleShot(300, self._check_health)
        self._delay_ms = None
        self._delay_tries = 0
        QTimer.singleShot(2500, self._measure_delay)      # once the picture runs: its real latency
        if self.state.screen.live_mouse == "uhid":   # the mouse comes back by itself at the picture's edge
            self._edge = P.MouseEdgeRelease(self.container)
            self._edge.rect = self._rect()
            self._edge.start()
        for ms in (1500, 5000):
            QTimer.singleShot(ms, self._check_audio)

    def _geom(self):
        """The video area in physical screen pixels."""
        dpr = self.host.devicePixelRatioF()
        tl = self.host.mapToGlobal(QPoint(0, 0))
        scr = self.host.screen().geometry()
        # Qt's global coordinates are logical; Windows wants physical pixels of that screen
        x = int(scr.x() + (tl.x() - scr.x()) * dpr)
        y = int(scr.y() + (tl.y() - scr.y()) * dpr)
        return x, y, max(int(self.host.width() * dpr), 160), max(int(self.host.height() * dpr), 90)

    def _rect(self):
        x, y, w, h = self._geom()
        return x, y, x + w, y + h

    def _place(self):
        """Keep scrcpy's window exactly over the video area (hidden while YouTube companion plays)."""
        if self._yt_pane and self._yt_pane.active:
            self._yt_pane._fit()
            self._scrcpy_visible(False)
            return
        if not self.container:
            return
        import ctypes
        x, y, w, h = self._geom()
        if getattr(self, "_edge", None):
            self._edge.rect = (x, y, x + w, y + h)
        SWP_NOACTIVATE, SWP_SHOWWINDOW, HWND_TOP = 0x10, 0x40, 0
        ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(self.container), HWND_TOP, x, y, w, h,
                                          SWP_NOACTIVATE | SWP_SHOWWINDOW)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self._place)
        QTimer.singleShot(0, self._hint)          # re-elide the hint for the new width

    def moveEvent(self, e):
        super().moveEvent(e)
        self._place()

    def _focus_picture(self):
        """Typing in LIVE goes to the TV: the picture's window (scrcpy) gets the keyboard, not
        this one — before, keys reached the TV only after a click on the picture."""
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:   # a slider or an arrow is held
            QTimer.singleShot(120, self._focus_picture)
            return
        if QApplication.activePopupWidget() is not None:    # a menu is open (quality, mouse…): taking the
            return                                         # focus away would close it at once
        if self._yt_pane and self._yt_pane.active:
            return                                # YouTube companion has the picture; keep keys on LIVE
        if self.container and self.isVisible() and self.isActiveWindow():
            P.force_foreground(self.container)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            QTimer.singleShot(60, self._focus_picture)

    def _measure_delay(self):
        """The picture's real delay, TV to this screen, measured once with Fling Agent's cursor (a
        corner of the picture, three times, ~1 s); the network ping alone said "1 ms" for a picture
        ~80 ms behind. Without the agent nothing changes."""
        ip, hwnd = self.state.ip, self.container
        if not (ip and hwnd and _ADB and P.IS_WIN) or getattr(self, "_measuring", False):
            return
        self._measuring = True

        def done(ms, e):
            self._measuring = False
            if ms is not None:
                self._delay_ms = ms
                print(f"live: the video is {ms:.0f} ms behind the TV", flush=True)
                self._show_health()
            else:
                # the TV's own settings and screen savers hide other apps' overlays: try again later
                self._delay_tries += 1
                if self._delay_tries < 3 and self.container == hwnd:
                    QTimer.singleShot(20000, self._measure_delay)
        self.state.bg(lambda: AG.measure_delay(_ADB, _adb_serial(ip), lambda: P.window_pixels(hwnd)), done)

    def _feed_tick(self):
        """60 times a second: the mouse over the TV screen → Fling Agent's cursor on the TV."""
        f = self._feed
        if f is None or f.sock is None:
            self._cursor_off()
            return
        w, h = self.host.width(), self.host.height()
        if not self.isVisible() or self.isMinimized() or w < 2 or h < 2:
            f.hide()
            return
        # only while the picture really is under the pointer: with LIVE behind another window, or
        # minimised, the mouse went on moving the TV's cursor from the place where the picture had been
        if not P.cursor_over((int(self.winId()), self.container)):
            f.hide()
            return
        p = self.host.mapFromGlobal(QCursor.pos())
        f.move(p.x() / w, p.y() / h)              # outside the picture: hidden

    def _cursor_on(self, feed, wanted: bool):
        """The cursor feed is open (TvScreen.open's worker). Not wanted any more: closed at once."""
        self._cursor_off()
        self._feed = feed
        if not wanted or not self.isVisible():
            self._cursor_off()
            return
        self.state.screen.live_mouse = "sdk"
        self._feed_timer.start()
        print("live: Fling Agent draws the cursor (exact)", flush=True)

    def _cursor_off(self):
        self._feed_timer.stop()
        f, self._feed = self._feed, None
        if f is not None:                         # adb takes the forward away: up to 5 s on a dead link
            threading.Thread(target=lambda: (f.hide(), f.close()), daemon=True, name="fling-cursor-off").start()

    def _drop_container(self):
        """Let go of scrcpy's window first: SDL crashes when its owner disappears under it."""
        if getattr(self, "_edge", None):
            self._edge.stop()
            self._edge = None
        if self._owned:
            import ctypes
            ctypes.windll.user32.SetWindowLongPtrW(ctypes.c_void_p(self._owned), -8, ctypes.c_void_p(0))
        self.container = self._owned = None

    def _sync(self):
        sc = self.state.screen
        if self.isVisible() and not sc.running("live") and not sc.busy and (self.proc is not None or self._opening):
            self.proc, self._opening = None, False
            self._drop_container()
            self._fail("" if self.state.last_error else tr("Экран ТВ закрыт."))

    def _fail(self, text):
        """No picture: the reason in its place, and the button that tries again."""
        err = self.state.last_error or ""
        self.msg.setText("\n".join(x for x in (text, tr(err)) if x))
        self.msg.show()
        self.retry.show()
        self._status("")

    def hideEvent(self, e):
        super().hideEvent(e)
        self._keyhook.on = False
        self._keyhook.stop()

    def closeEvent(self, e):
        self.proc = None
        self._cursor_off()
        self.health_timer.stop()
        self._auto_saver = False                  # next time auto starts from the top again
        self._opening = False
        self.side.setCurrentIndex(0)
        self.yt_stop()                            # the YouTube page closes, so its sound stops with LIVE
        self._drop_container()
        self.state.screen.unwanted = True         # still connecting: the TV isn't asked for a picture any more
        self.state.screen.stop()
        self._full = False
        super().closeEvent(e)


def open_live(state: "State"):
    """The Live window by the tray; the panel steps aside for it."""
    panel = getattr(state, "_panel_ref", None)
    if panel is not None and panel.isVisible():
        panel.hide()
    w = getattr(state, "_live", None)
    if w is None:
        w = state._live = LiveWindow(state)
    if not w.isVisible():
        w._apply_size()                           # what fits this screen now
        w.layout().activate()
        w.place()
    w.show(); w.raise_(); w.activateWindow()
    P.force_foreground(int(w.winId()))          # a tray app's window would open behind others


# ---------------------------------------------------------------- ADB console

# adb subcommands typed as-is; anything else runs as `adb shell <text>`
_ADB_SUBCMDS = {"shell", "exec-out", "logcat", "install", "install-multiple", "uninstall", "pull", "push",
                "reboot", "get-state", "get-serialno", "get-devpath", "bugreport", "forward", "reverse",
                "root", "unroot", "remount", "tcpip", "usb", "sideload", "jdwp", "features", "version",
                "disconnect", "wait-for-device", "emu", "devices"}
# typed adb options that would aim the console at another device / server
_ADB_FORBIDDEN = {"-s", "-t", "-H", "-P", "-L", "-d", "-e", "connect", "pair", "kill-server", "start-server",
                  "-a", "nodaemon", "server"}
# asks first: may lose data, reboot the TV or cut the ADB link
_ADB_RISKY_SUB = {"reboot", "uninstall", "sideload", "tcpip", "usb", "root", "unroot", "remount", "disconnect"}
_ADB_RISKY = re.compile(        # inside `adb shell …`
    r"(^|[;&|\s/'\"(`$])(reboot|wipe|recovery|rm|mv|dd|setprop|svc|"
    r"pm\s+(clear|uninstall|disable|disable-user|hide|suspend|reset-permissions)|"
    r"settings\s+(put|delete|reset)|cmd\s+package\s+(uninstall|clear)|am\s+force-stop)(['\")`]|\s|$)", re.I)

ADB_QUICK = (
    ("Модель и Android", "getprop ro.product.manufacturer; getprop ro.product.model; "
                         "getprop ro.build.version.release; getprop ro.build.version.sdk"),
    ("Что играет", "dumpsys media_session | grep -E 'package=|active=|state=PlaybackState|description='"),
    ("Активное приложение", "dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'"),
    ("Установленные приложения", "pm list packages -3"),
    ("Разрешение экрана", "wm size; wm density"),
    ("Свободное место", "df -h /data"),
    ("Память", "head -3 /proc/meminfo"),
    ("Сеть", "ip -4 addr show"),
    ("Логи: последние 300 строк", "logcat -d -t 300"),
    ("Логи вживую: только ошибки", "logcat *:E"),
)


def adb_console_args(text: str) -> tuple[list[str] | None, str | None]:
    """What the user typed → (adb arguments after `-s TV`, or None and why not)."""
    import shlex
    t = text.strip()
    if t.lower().startswith("adb "):
        t = t[4:].strip()
    if not t:
        return None, None
    try:
        words = shlex.split(t, posix=True)
    except ValueError as ex:
        return None, f"кавычки не закрыты ({ex})"
    first = words[0]
    if first in _ADB_FORBIDDEN or first.startswith("-"):
        return None, ("консоль работает с выбранным ТВ: -s, connect, pair и kill-server здесь не нужны. Связь с ТВ "
                      "— в «Подключение…».")
    if first in ("shell", "exec-out"):
        rest = t.split(None, 1)[1] if len(words) > 1 else ""
        if not rest:
            return None, "напишите команду после shell — интерактивная оболочка здесь не открывается."
        return [first, rest], None                # the TV's shell parses the rest itself
    if first in _ADB_SUBCMDS:
        return words, None
    return ["shell", t], None


class AdbConsole(QWidget):
    """Run adb commands against the selected TV and watch the output live."""
    MAX_HISTORY = 50

    def __init__(self, state: "State"):
        super().__init__(None, Qt.WindowType.Window)
        from PyQt6.QtWidgets import QPlainTextEdit
        self.state = state
        self.proc = None
        self.hist = list(state.conf.get("adb_history") or [])[-self.MAX_HISTORY:]
        self.hpos = len(self.hist)
        window_base(self, tr("FlingPort — ADB-консоль"))
        install_file_drop(self, state)
        fit_window(self, 760, 540)
        v = QVBoxLayout(self); v.setContentsMargins(*PAGE_MARGINS); v.setSpacing(PAGE_SPACING)
        v.addWidget(h1(tr("ADB-консоль")))
        self.head = label("", 11.5, T.fg_a(0.6), wrap=True)
        v.addWidget(self.head)
        row = QHBoxLayout(); row.setSpacing(8)
        self.cmd = field("getprop ro.product.model   ·   logcat -d -t 100   ·   pm list packages -3", mono=True)
        self.cmd.setFixedHeight(BTN_H); self.cmd.setStyleSheet(field_css())
        self.cmd.returnPressed.connect(self.run)
        self.cmd.installEventFilter(self)
        row.addWidget(self.cmd, 1)
        self.go = small_button("Выполнить", self.run)
        self.go.setStyleSheet(primary_css(pad="padding:0 14px;"))
        row.addWidget(self.go)
        self.stop_btn = small_button("Стоп", self.stop)
        self.stop_btn.setEnabled(False)
        row.addWidget(self.stop_btn)
        v.addLayout(row)
        row2 = QHBoxLayout(); row2.setSpacing(8)
        quick = small_button("Быстрые команды", lambda: None)   # the menu adds its own ▾
        qm = QMenu(quick)
        for title, c in ADB_QUICK:
            qm.addAction(title, lambda c=c: (self.cmd.setText(c), self.run()))
        quick.setMenu(qm)
        row2.addWidget(quick)
        row2.addStretch(1)
        row2.addWidget(small_button("Скопировать вывод", lambda: QApplication.clipboard().setText(self.out.toPlainText())))
        row2.addWidget(small_button("Очистить", lambda: self.out.clear()))
        v.addLayout(row2)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setMaximumBlockCount(20000)
        self.out.setFont(font(12, mono=True))
        self.out.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.out.setStyleSheet(f"QPlainTextEdit{{background:{Theme.css(T.fg_a(0.05))};border:none;"
                               "border-radius:6px;padding:6px}")
        v.addWidget(self.out, 1)
        self._head()

    def _head(self):
        ip = self.state.ip
        self.head.setText((tr("ТВ: ") + _adb_serial(ip) + "   ·   " if ip else tr("ТВ не выбран   ·   ")) +
                          tr("Команды для ТВ (adb shell), а также logcat, install, pull. ↑/↓ — история."))

    def showEvent(self, e):
        self._head()
        self.cmd.setFocus()
        super().showEvent(e)

    def eventFilter(self, obj, e):
        if obj is self.cmd and e.type() == QEvent.Type.KeyPress and self.hist:
            if e.key() == Qt.Key.Key_Up:
                self.hpos = max(0, self.hpos - 1)
                self.cmd.setText(self.hist[self.hpos]); return True
            if e.key() == Qt.Key.Key_Down:
                self.hpos = min(len(self.hist), self.hpos + 1)
                self.cmd.setText(self.hist[self.hpos] if self.hpos < len(self.hist) else ""); return True
        return super().eventFilter(obj, e)

    def _print(self, text):
        from PyQt6.QtGui import QTextCursor
        c = self.out.textCursor()
        c.movePosition(QTextCursor.MoveOperation.End)
        c.insertText(text)
        self.out.setTextCursor(c)
        self.out.ensureCursorVisible()

    def running(self) -> bool:
        from PyQt6.QtCore import QProcess
        return self.proc is not None and self.proc.state() != QProcess.ProcessState.NotRunning

    def run(self):
        from PyQt6.QtWidgets import QMessageBox
        text = self.cmd.text().strip()
        if not text or self.running():
            return
        ip = self.state.ip
        if not ip:
            self._print(tr("ТВ не выбран.") + "\n"); return
        args, why = adb_console_args(text)
        if not args:
            if why:
                self._print("✗ " + tr(why) + "\n")
            return
        if args[0] in _ADB_RISKY_SUB or (args[0] in ("shell", "exec-out") and _ADB_RISKY.search(args[1])):
            if not ask(self, tr("Эта команда может удалить данные, перезагрузить ТВ или разорвать связь ADB."),
                       "Выполнить", text):
                return
        if not self.hist or self.hist[-1] != text:
            self.hist = (self.hist + [text])[-self.MAX_HISTORY:]
            self.state.conf["adb_history"] = self.hist
            save_conf(self.state.conf)
        self.hpos = len(self.hist)
        self.cmd.clear()
        self.go.setEnabled(False)
        self._print(f"\n$ adb -s {_adb_serial(ip)} " + " ".join(args) + "\n")

        def work():
            return _adb_ready_error(ip, "ADB")

        def done(err, e):
            if e or err:
                self.go.setEnabled(True)
                self._print("✗ " + tr(str(e or err)) + "\n")
                return
            self._launch(ip, args)
        self.state.bg(work, done)

    def _launch(self, ip, args):
        from PyQt6.QtCore import QProcess
        p = QProcess(self)
        p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        p.readyReadStandardOutput.connect(
            lambda: self._print(bytes(p.readAllStandardOutput()).decode("utf-8", errors="replace").replace("\r\n", "\n")))
        started = time.monotonic()

        def finished(code, _st):
            ru = is_russian()
            what = ("остановлено" if ru else "stopped") if getattr(p, "killed", False) else \
                f"{'код' if ru else 'exit'} {code}"
            self._print(f"[{what} · {time.monotonic() - started:.1f} {'с' if ru else 's'}]\n")
            self.go.setEnabled(True); self.stop_btn.setEnabled(False)
            print("adb console:", args[0], "→", code, flush=True)      # not the rest: `pair` has a code, `input text` a password

        p.finished.connect(finished)
        def failed(err):
            if err == QProcess.ProcessError.FailedToStart:
                self._print(f"✗ adb: {p.errorString()}\n")
                self.go.setEnabled(True); self.stop_btn.setEnabled(False)

        p.errorOccurred.connect(failed)
        p.setWorkingDirectory(P.downloads_dir())      # `adb pull` / `bugreport` files go here
        from PyQt6.QtCore import QProcessEnvironment
        env = QProcessEnvironment.systemEnvironment()
        for k, val in (KV.adb_env(_ADB) or {}).items():
            env.insert(k, val)
        p.setProcessEnvironment(env)
        p.setProgram(_ADB)
        p.setArguments(["-s", _adb_serial(ip), *args])
        self.proc = p
        self.stop_btn.setEnabled(True)
        p.start()
        p.closeWriteChannel()                    # no stdin: commands never wait for input

    def stop(self):
        if self.running():
            self.proc.killed = True
            self.proc.kill()

    def closeEvent(self, e):
        self.stop()
        super().closeEvent(e)


def open_adb_console(holder, state: "State"):
    if not getattr(holder, "_adb_console", None):
        holder._adb_console = AdbConsole(state)
    present(holder._adb_console)


def adb_tool(state: "State", action: str, parent=None):
    """One ADB command from a button or a menu. The screenshot, APK install and console have
    their own paths; rebooting the TV asks first; the rest are State.adb_action."""
    if action == "screenshot":
        state.tv_screenshot()
    elif action == "apk":
        pick_apk(state)
    elif action == "console":
        open_adb_console(getattr(state, "_panel_ref", None) or parent or state, state)   # one console
    elif action == "reboot":
        if ask(parent, tr("Перезагрузить телевизор?") + "\n" + TA.clean_name((state.device or {}).get("name") or ""), "Перезагрузить",
               tr("Он выключится примерно на минуту, а то, что сейчас играет, остановится.")):
            state.adb_action("reboot")
    else:
        state.adb_action(action)


class DropHint(QWidget):
    """Shown over a window while files are dragged onto it."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(6, 6, -6, -6)
        p.setBrush(QColor(T.bg.red(), T.bg.green(), T.bg.blue(), 225))
        pen = QPen(T.accent, 2, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.drawRoundedRect(r, 12, 12)
        p.setPen(T.accent)
        p.setFont(font(14, QFont.Weight.DemiBold))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                   tr("Отпустите — отправлю на ТВ") + "\n")
        p.setPen(T.fg_a(0.7))
        p.setFont(font(11))
        p.drawText(r.adjusted(16, 40, -16, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                   tr("APK — установка; видео, музыка, фото, папки и плейлисты — на экран; "
                      "остальное — в папку Download"))


class _FileDrop(QObject):
    """Event filter that lets a window take files dragged from Explorer → State.send_files."""
    def __init__(self, widget, state):
        super().__init__(widget)
        self.w, self.state = widget, state
        self.hint = DropHint(widget)

    @staticmethod
    def _files(e):
        md = e.mimeData()
        if md is None or not md.hasUrls():
            return []
        # files and folders on this computer; never \\server\share (NTLM), see fling_media.is_unc
        return [u.toLocalFile() for u in md.urls() if u.isLocalFile() and not M.is_unc(u.toLocalFile())
                and os.path.exists(u.toLocalFile())]

    def eventFilter(self, obj, e):
        t = e.type()
        if t in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            if self._files(e):
                e.acceptProposedAction()
                if not self.hint.isVisible():
                    self.hint.setGeometry(self.w.rect())
                    self.hint.raise_()
                    self.hint.show()
                return True
        elif t == QEvent.Type.DragLeave:
            self.hint.hide()
        elif t == QEvent.Type.Drop:
            self.hint.hide()
            files = self._files(e)
            if files:
                e.acceptProposedAction()
                QTimer.singleShot(0, lambda: self.state.send_files(files))
                return True
        return False


def install_file_drop(widget, state):
    """Let `widget` accept files dropped from Explorer / Finder / Dolphin."""
    widget.setAcceptDrops(True)
    widget._file_drop = _FileDrop(widget, state)
    widget.installEventFilter(widget._file_drop)


def extension_dir() -> str | None:
    """The unpacked Chrome/Edge extension that came with this Fling: next to Fling.exe in the
    setup build, in %LOCALAPPDATA%\\Fling for install.ps1, next to the code on Linux (install.sh, the
    packages), or the repo's build output."""
    here = os.path.dirname(os.path.abspath(sys.executable if P.FROZEN else __file__))
    for d in (os.path.join(here, "extension", "chrome"),
              os.path.join(os.environ.get("LOCALAPPDATA", ""), "Fling", "extension", "chrome"),
              os.path.join(here, "..", "extension", "dist", "chrome")):
        if os.path.isfile(os.path.join(d, "manifest.json")):
            return os.path.normpath(d)
    return None


def _chrome_exe() -> tuple[str, str] | None:
    """(browser exe, its extensions page): Chrome first, then Edge; on Linux Chrome's relatives too."""
    if P.IS_LINUX:
        found = (shutil.which(n) for n in ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser",
                                           "brave-browser", "microsoft-edge-stable", "microsoft-edge", "vivaldi-stable"))
        exe = next((p for p in found if p), None)
        return (exe, "chrome://extensions") if exe else None
    roots = [os.environ.get(k, "") for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    for rel, page in ((r"Google\Chrome\Application\chrome.exe", "chrome://extensions"),
                      (r"Microsoft\Edge\Application\msedge.exe", "edge://extensions")):
        for r in roots:
            p = os.path.join(r, rel)
            if r and os.path.isfile(p):
                return p, page
    return None


def _ext_script() -> str | None:
    """install-extension.ps1: next to Fling.exe (setup), in %LOCALAPPDATA%\\Fling (install.ps1),
    or in the repo's windows folder."""
    here = os.path.dirname(os.path.abspath(sys.executable if P.FROZEN else __file__))
    for d in (here, os.path.join(here, ".."), os.path.join(here, "..", "windows")):
        p = os.path.join(d, "install-extension.ps1")
        if os.path.isfile(p):
            return os.path.normpath(p)
    return None


_ext_busy = False


def install_extension(parent=None, state=None, browser=None):
    """Windows: load the unpacked extension into Chrome/Edge by driving the browser
    (install-extension.ps1, in the background). Anything else, or if that fails: the
    manual walk-through."""
    global _ext_busy
    d = extension_dir()
    script, b = (_ext_script(), browser and BC.exe_of(browser) or _chrome_exe()) if P.IS_WIN else (None, None)
    if not (d and script and b and state):
        _install_extension_by_hand(parent, d)
        return
    if _ext_busy:
        return
    _ext_busy = True

    def run():
        try:
            r = P.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-STA", "-File", script,
                       "-Dir", d, "-Exe", b[0], "-Page", b[1]],
                      capture_output=True, text=True, timeout=120)
            out = (r.stdout or "").strip().splitlines()
            res = out[-1].strip() if out else "fail:" + ((r.stderr or "").strip()[-200:] or "no output")
        except Exception as ex:
            res = f"fail:{ex}"
        state.bridge.call.emit(lambda: done(res))

    def done(res):
        global _ext_busy
        _ext_busy = False
        print("extension install:", res, flush=True)
        if res in ("ok", "already"):
            notify_send(NT.done("Расширение FlingPort добавлено в браузер."))
        else:
            _install_extension_by_hand(parent, d)

    notify_send("Добавляю расширение в браузер — не трогайте мышь и клавиатуру пару секунд…")
    threading.Thread(target=run, daemon=True, name="fling-ext").start()


def _install_extension_by_hand(parent, d):
    """Walk the user through loading the unpacked extension: the folder path goes to the
    clipboard, Explorer shows the folder, the browser opens its extensions page."""
    from PyQt6.QtWidgets import QMessageBox
    if not d:
        QMessageBox.warning(parent, "FlingPort", tr("Папка расширения не найдена — переустановите FlingPort."))
        return
    QApplication.clipboard().setText(d)
    if P.IS_WIN:
        P.popen(["explorer", "/select,", d])
    else:
        P.open_path(os.path.dirname(d))
    b = _chrome_exe()                                # the text below speaks of the page this opens
    if b:
        P.popen([b[0], b[1]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    box = QMessageBox(parent)
    box.setWindowTitle(tr("Расширение FlingPort для Chrome"))
    box.setIcon(QMessageBox.Icon.Information)
    box.setText(tr("Один раз в Chrome:"))
    box.setInformativeText(
        tr("1. На открывшейся странице «Расширения» включите «Режим разработчика» (справа вверху)." if P.IS_WIN else
           "1. Откройте страницу chrome://extensions и включите «Режим разработчика» (справа вверху).") + "\n" +
        tr("2. Нажмите «Загрузить распакованное расширение».") + "\n" +
        tr("3. Вставьте путь (Ctrl+V — он уже скопирован) и нажмите «Выбор папки».") + "\n\n" +
        tr("Или перетащите папку chrome из Проводника на страницу расширений.") + "\n\n" + d)
    box.exec()


class PanelGlide(QWidget):
    """The panel's height change as a glide: a see-through window over the panel that shows its
    picture while the edge away from the taskbar travels, like Morph.

    The panel itself cannot be animated: a frameless see-through window that is moved shows its
    old picture at the new place until it is repainted (the move and the repaint are two steps
    for Windows), and a screen grab caught exactly that, one frame in a hundred — the whole panel
    hopping by the height of the new row. So the panel turns invisible (still there for the
    mouse), takes its final box at once, and this window — which covers both boxes and never
    moves — draws it: the rows between the moving edge and the first changed row (the "cover")
    ride with the edge, the rest stands where it will stay (the panel is pinned by its taskbar
    edge, so those rows never move on the screen). A row that went away leaves a bare gap that
    the cover closes; a row that came is uncovered. The picture is rendered from the real
    widgets every frame, so a hover, a tab's pill or a block fading in keep going.

    Everything lands on whole device pixels and is rendered at the widgets' own offset in the
    panel, so at 125 / 150 % the last frame is the real panel to the pixel and the hand-over
    back (the panel visible again, then this picture gone) cannot be seen.

    The window is up, empty, for as long as the panel is open: shown only when a glide starts,
    its very first frame came a moment after the panel had already gone invisible — a blink."""

    def __init__(self, panel):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.NoDropShadowWindowHint | Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.WindowTransparentForInput)
        # the mouse goes through it to the panel, also while it shows the picture: a click on it
        # would be a click outside the panel, which closes it
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.panel, self.box, self.top, self.c, self.pm = panel, None, False, 0, None
        self.on = False                                  # a glide is being shown (otherwise: nothing at all)
        self.tw = Tween(self, self._step)
        self.tw.finished.connect(panel._glide_end)
        self._bye = QTimer(self, singleShot=True, interval=60)   # the panel is back: a few more frames, then go
        self._bye.timeout.connect(self._off)

    def start(self, old: QRect, box: QRect, top: bool, c: int):
        """From the panel at `old` to the panel at `box`; `c`: the cover's rows, the frame's 1 px with them."""
        self._bye.stop()
        self.box, self.top, self.c, self.on = box, top, c, True
        self.setGeometry(old.united(box))                # nothing on it yet: a move that cannot be seen
        dpr = self.panel.devicePixelRatioF() or 1.0
        size = QSize(math.ceil(box.width() * dpr), math.ceil(box.height() * dpr))
        if self.pm is None or self.pm.size() != size or self.pm.devicePixelRatio() != dpr:
            self.pm = QPixmap(size)
            self.pm.setDevicePixelRatio(dpr)
        # how far the moving edge is from its place: the top edge of a panel on a bottom taskbar
        # (below its place while the panel grows), the bottom edge of a panel under a top taskbar
        d0 = (old.height() - box.height()) if top else (box.height() - old.height())
        self.tw.stop()
        self.tw.v = float(d0)
        self._shoot()
        self.repaint()                                   # the panel as it looks now, on the screen before it lets go
        self.tw.to(0.0, ms=min(260, ANIM_MS + abs(d0) // 5))

    def stop(self, now=False):
        self.tw.stop()
        if now:
            self._bye.stop()
            self._off()
        else:
            self._bye.start()

    def _off(self):
        if self.on:
            self.on = False
            if self.isVisible():
                self.repaint()

    def _shoot(self):
        """The panel as it is now, at its final size."""
        self.pm.fill(Qt.GlobalColor.transparent)
        # the panel's background first, as in the window: text drawn on see-through pixels loses
        # ClearType, and the letters would change their look when the glide starts and ends
        p = QPainter(self.pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.panel._frame(p, QRectF(0, 0, self.box.width(), self.box.height()))
        p.end()
        try:
            # the body, not its scroll area (whose scroll bar shows for a moment while the sizes
            # change); a glide never starts on a scrolled panel, so the body sits 1 px in
            self.panel.body.render(self.pm, QPoint(1, 1), QRegion(), QWidget.RenderFlag.DrawChildren)
        except RuntimeError:
            pass

    def _step(self, v):
        if self.on and self.isVisible():
            self._shoot()
            self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        if not self.on or self.pm is None:
            return
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # In device pixels from here: whole numbers, and the picture is copied, not transformed
        # (drawn through the scaling it came out a 1/255 off in flat colours).
        k = self.pm.devicePixelRatio()
        d = round(self.tw.v * k)
        w, h, c, hb = self.pm.width(), self.height(), self.c, self.box.height()
        if self.top:                                     # the bottom edge moves; this window's top is the panel's
            y0 = 0
            cut = round((hb - c) * k)                    # where the cover meets the rows that stand still
            still = QRect(0, 0, w, cut)
            gap = QRect(0, cut, w, d)                    # while the panel shrinks (d > 0)
            cover = QRect(0, cut + d, w, self.pm.height() - cut + 1)
            frame = QRectF(0, -40, self.width(), hb + d / k + 40)
        else:                                            # the top edge moves; this window's bottom is the panel's
            y0 = round((h - hb) * k)
            cut = y0 + round(c * k)
            still = QRect(0, cut, w, self.pm.height())
            gap = QRect(0, cut + d, w, -d)               # while the panel shrinks (d < 0)
            cover = QRect(0, y0 + d, w, cut - y0)
            frame = QRectF(0, (y0 + d) / k, self.width(), h + 40)
        if gap.height() > 0:                             # a row went away: bare panel until the cover closes it
            p.save()
            p.setClipRect(QRectF(0, gap.y() / k, self.width(), gap.height() / k))
            self.panel._frame(p, frame)
            p.restore()
        p.scale(1 / k, 1 / k)
        self.pm.setDevicePixelRatio(1.0)
        p.setClipRect(still)                             # the rows that never move
        p.drawPixmap(QPoint(0, y0), self.pm)
        p.setClipRect(cover)                             # the rows that ride with the edge
        p.drawPixmap(QPoint(0, y0 + d), self.pm)
        p.end()
        self.pm.setDevicePixelRatio(k)


class Panel(QWidget):
    def __init__(self, state: State):
        # Windows: a tool window that hides on a click into another program (_watch). Linux: the
        # same kind of window, hidden once another program is active (changeEvent) — a popup there
        # is an X grab that KWin knows nothing of: it stayed open and took the keys typed elsewhere.
        # macOS: a popup.
        kind = (Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint if P.IS_WIN or P.IS_LINUX
                else Qt.WindowType.Popup)
        super().__init__(None, kind | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self._view = None                  # a FlingPort window shown in place of the panel (present)
        self._devices = None               # the TV chooser (_picker_toggle), made on first use
        self._tvapps = None                # the TV's apps (open_apps), the same way
        self._view_box = None
        self._view_anim = None             # sliding in or out
        self._view_closing = None          # what ends the sliding out
        self._glide = None                 # the height change under way: (box, top) it heads for
        self._unrevealed = False           # shown, still see-through: the reveal (_reveal) is to come
        self._glider = None                # the window that shows it (PanelGlide), made on first use
        self._shown = None                 # (rows, body height, pad) of the layout the window was last fitted to
        self._pad = 0
        self._watch = QTimer(self, interval=120)
        self._watch.timeout.connect(self._watch_tick)
        self._fg0 = 0
        self.translucent = P.translucent_ok(state.conf)
        self.glass = False                 # KWin blurs behind it: a little see-through (_dress)
        if self.translucent or P.IS_LINUX:           # Linux: a compositor can come and go (_dress)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        # the desktop puts windows where it likes (Wayland's own, sway): one window, not two over each other
        self.desk_places = P.IS_LINUX and (LX.on_wayland() or bool(os.environ.get("SWAYSOCK")))
        self.setWindowTitle("FlingPort")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.state = state
        self.hidden_at = 0.0
        self.no_tray = False               # Linux with no tray: the panel stays a window; Esc quits
        install_file_drop(self, state)        # files dragged onto the panel go to the TV
        self._wheel = [0.0, 0.0, 0.0]  # accX, accY, last emit
        root = QHBoxLayout(self)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)
        self.layout_now = LY.load(state.conf)
        self.body_w = LY.panel_width(self.layout_now)
        self.body = QWidget()
        self.body.setFixedWidth(self.body_w)
        # the body in a scroll area: a panel taller than the screen (a laptop at 150 %, every block shown)
        # scrolls inside instead of being pushed up and cut off at the bottom by Windows
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.body)
        self.scroll.setWidgetResizable(False)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setStyleSheet(
            "QScrollArea{background:transparent;border:none}"
            "QScrollBar:vertical{width:6px;background:transparent;margin:6px 0}"
            f"QScrollBar::handle:vertical{{background:{Theme.css(T.fg_a(0.25))};border-radius:3px;min-height:40px}}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}"
            "QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent}")
        self.scroll.viewport().installEventFilter(self)   # the wheel: the TV's menus when paired
        # under it, outside what scrolls: the last row while the body is taller than the screen (_fit)
        self.foot_dock = QWidget()
        dl = QVBoxLayout(self.foot_dock); dl.setContentsMargins(0, 0, 0, 0); dl.setSpacing(0)
        self.foot_dock.hide()
        self.foot_dock.installEventFilter(self)            # its row grows by its words (fit_words): as the body
        ACCESS.Reach(self.foot_dock)                       # and its small keys take the clicks beside them, as in the body
        col = QVBoxLayout(); col.setContentsMargins(0, 0, 0, 0); col.setSpacing(0)
        col.addWidget(self.scroll, 0, Qt.AlignmentFlag.AlignTop)
        col.addWidget(self.foot_dock, 0, Qt.AlignmentFlag.AlignLeft)
        root.addLayout(col)
        v = QVBoxLayout(self.body)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.body.installEventFilter(self)                 # its layout changes → the panel follows
        ACCESS.Reach(self.body)

        self.corner = CornerBar(self)
        v.addWidget(self.corner)
        # what FlingPort tells the person: always here, whatever the order of the blocks (fling_notice)
        self.notice = NT.Bar(self)
        self.err_box = padded(self.notice, EDGE_KEY, 8, EDGE_KEY, 0)
        self.err_box.hide()
        v.addWidget(self.err_box)
        self.keys_row = MenuRow("Ключи ТВ не открываются — исправить…", icon="tv",
                                on=lambda: open_settings(self, "keys"))
        self.keys_row.setVisible(bool(KV.VAULT.error))
        v.addWidget(self.keys_row)
        # the TV in use is away and another one answers: switch in one click (State._think)
        self.suggest_btn = QPushButton()
        self.suggest_btn.setFont(font(12))
        self.suggest_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.suggest_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.suggest_btn.setStyleSheet(
            f"QPushButton{{border:none;border-radius:8px;padding:8px 10px;text-align:left;"
            f"color:{Theme.css(T.accent)};background:{Theme.css(T.acc_a(0.10))}}}")
        lead_icon(self.suggest_btn, glyph("tv", 16, T.accent), 16)
        Wash(self.suggest_btn, T.acc_a(0.09), 8)     # 10 % at rest, about 18 % under the pointer
        self.suggest_btn.clicked.connect(lambda: self.state.suggest and self.state.select_device(self.state.suggest))
        self.suggest_box = padded(self.suggest_btn, EDGE_KEY, 8, EDGE_KEY, 0)
        self.suggest_box.hide()
        v.addWidget(self.suggest_box)
        self.wifi_ask = WFA.PanelLine(self)              # "Turn on Wireless debugging on the TV?", once for each TV
        v.addWidget(self.wifi_ask.box)
        self.keep_ask = KQ.PanelLine(self)               # "Keep this TV reachable while it sleeps?", once for each TV
        v.addWidget(self.keep_ask.box)
        self.offers = OFF.Turn(self)                     # that question, Fling Agent, the extension: one at a time
        self.b_status = QWidget()                    # pairing, connecting, "not answering": its rows are built below
        v.addWidget(self.b_status)
        # shown while the laptop keyboard drives the TV (Windows keyboard hook is on),
        # with a button to free the keyboard (remembered) and back
        self.kb_row = QWidget()
        self.kb_row.setObjectName("kbrow")
        self.kb_row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        kr = QHBoxLayout(self.kb_row); kr.setContentsMargins(8, 3, 4, 3); kr.setSpacing(6)
        # one line in every language: a strip that wrapped made the panel a row taller, and the
        # "that key does nothing" hint (longer) made it jump for three seconds
        self.kb_icon = QLabel()
        self.kb_icon.setFixedSize(16, 16)
        self.kb_icon.setStyleSheet("background:transparent")
        kr.addWidget(self.kb_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        self.kb_strip = OneLine(10.5, T.accent, QFont.Weight.DemiBold)
        kr.addWidget(self.kb_strip, 1)
        self.kb_toggle = QPushButton()
        self.kb_toggle.setFont(font(10.5, QFont.Weight.DemiBold))
        self.kb_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.kb_toggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.kb_toggle.setFixedHeight(22)
        self.kb_toggle.clicked.connect(self._toggle_kb_capture)
        kr.addWidget(self.kb_toggle)
        self.kb_row.setToolTip(
            "Пока панель открыта, клавиатура управляет ТВ. F1 — список клавиш, Esc — закрыть.\n«Режим» — какие "
            "клавиши отдать ТВ.")
        self.kb_box = padded(self.kb_row, EDGE_KEY, 2, EDGE_KEY, 4)
        self.kb_box.hide()
        v.addWidget(self.kb_box)
        # the key guide and the ways out (F1, the menu, or a few keys in a row that do nothing)
        _tr = globals()["tr"]                 # `tr` is a local name further down in __init__
        self.kb_help = QWidget()
        self.kb_help.setObjectName("kbhelp")
        self.kb_help.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.kb_help.setStyleSheet(f"QWidget#kbhelp{{background:{Theme.css(T.surface1)};border-radius:8px}}")
        hl = QVBoxLayout(self.kb_help); hl.setContentsMargins(8, 8, 8, 8); hl.setSpacing(6)
        hl.addWidget(label("Пока открыта панель, клавиатура управляет ТВ", 11, T.fg, QFont.Weight.DemiBold, wrap=True))
        hl.addWidget(label("Стрелки или W A S D — навигация · Enter или E — OK · Backspace или Q — назад · H — домой · "
                           "Пробел — пауза · + / − — громкость · M — без звука · < > — перемотка · "
                           "цифровой блок 8 2 4 6 5 — тоже стрелки и OK.", 10.5, T.fg_a(0.75), wrap=True))
        hl.addWidget(label("Esc закроет панель и вернёт клавиатуру компьютеру. Или выберите режим:", 10.5, T.fg_a(0.75), wrap=True))
        def hbtn(text, fn, bold=False):
            b = TonalButton(6, "padding:4px 8px;")          # two fit a row at the smallest keys
            b.setText(text)
            b.setFont(font(10.5, QFont.Weight.DemiBold if bold else QFont.Weight.Normal))
            b.setCursor(Qt.CursorShape.PointingHandCursor); b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(fn)
            return b
        r1 = QHBoxLayout(); r1.setSpacing(6)
        r1.addWidget(hbtn("Только клавиши пульта", lambda: self._set_kb_mode("remote")))
        r1.addWidget(hbtn("Не захватывать", lambda: self._set_kb_mode("off")))
        r1.addStretch(1)
        r2 = QHBoxLayout(); r2.setSpacing(6)
        self.kb_help_type = hbtn("Ввести текст", lambda: (self._kb_help(False), self.kb_btn.click()))
        r2.addWidget(self.kb_help_type)
        r2.addStretch(1)
        r2.addWidget(hbtn("Понятно", lambda: self._kb_help(False), bold=True))
        hl.addLayout(r1); hl.addLayout(r2)
        self.kb_help_box = padded(self.kb_help, EDGE_KEY, 0, EDGE_KEY, 4)
        self.kb_help.hide()
        v.addWidget(self.kb_help_box)

        # setup (catt missing)
        self.setup = QWidget()
        sl = QVBoxLayout(self.setup); sl.setContentsMargins(14, 14, 14, 14); sl.setSpacing(8)
        sl.addWidget(label("FlingPort нужен catt", 13, weight=QFont.Weight.DemiBold))
        sl.addWidget(label("Без него нет трансляции. Установите его один раз.", 11.5, T.fg_a(0.55), wrap=True))
        sl.addWidget(small_button("Скопировать команду установки",
                                  lambda: QApplication.clipboard().setText("uv tool install catt")))
        v.addWidget(self.setup)

        # the compact view: the card and the row of keys; the volume, the pairing rows and the errors
        # are the panel's own, below. No keyboard switch and no strip there: the keyboard goes on as
        # the full view's switch left it
        self.mini = MINI.Mini(self)
        v.addWidget(self.mini)

        # the blocks the person may reorder and hide (fling_layout.BLOCKS), in one column
        self.flow = QWidget()
        self.flow_l = QVBoxLayout(self.flow); self.flow_l.setContentsMargins(0, 0, 0, 0); self.flow_l.setSpacing(0)
        v.addWidget(self.flow)
        fling_climate_ui.register(sys.modules[__name__], state, self)     # flingport.climate for the widgets
        self.browse = b = BC.Body(state, self)      # the inside of the "Browser" card
        self.i_cast, self.i_clip, self.i_open, self.i_ext, self.i_ext_no = b.send, b.b_clip, b.open, b.ext, b.ext_no
        self.i_tabbox, self.i_rows, self.i_title = b.tab_box, b.send, b.title
        self.widgets = WG.Cards(state, self)        # nothing until a widget is added in Settings
        v.addWidget(self.widgets)
        self._body_l = v
        self.widgets.library.listeners.append(lambda: self._widgets_show(self._w_want))
        v_main = v

        def block():
            w = QWidget()
            lay = QVBoxLayout(w); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
            return w, lay
        self.b_cast, v = block()

        self.casting = QWidget()
        cl = QVBoxLayout(self.casting); cl.setContentsMargins(0, 0, 0, 0); cl.setSpacing(0)
        self.c_art = Artwork(self.ART_H, on_refresh=self._refresh_now, on_click=self._open_screen)
        self.c_art.click_ok = state.adb_ok
        self.c_art_box = padded(self.c_art, 12, 10, 12, 0)
        cl.addWidget(self.c_art_box)
        self.c_title = ClampLabel(12.5, weight=QFont.Weight.DemiBold, lines=2)
        self.c_host = ClampLabel(11, T.fg_a(0.6), lines=1)
        box = QWidget(); bl = QVBoxLayout(box); bl.setContentsMargins(14, 10, 14, 0); bl.setSpacing(3)
        bl.addWidget(self.c_title); bl.addWidget(self.c_host)
        self.c_text = box
        cl.addWidget(box)
        # YouTube-on-TV link: the only source of what native YouTube really plays. The offer
        # stands under the keys (yt_row, added below); the code entry opens here, by the title.
        self.yt_row = MenuRow("Связать с YouTube, чтобы видеть, что играет", icon="tv", accented=True,
                              on=self._yt_entry)
        self.yt_box = QWidget()
        yl = QVBoxLayout(self.yt_box); yl.setContentsMargins(14, 4, 14, 4); yl.setSpacing(6)
        yl.addWidget(label(tr_join("На ТВ: YouTube → Настройки → «Подключить телефон / Связать с ТВ по коду». ",
                                   "Введите 12 цифр с экрана:"), 11, T.fg_a(0.55), wrap=True))
        yr = QHBoxLayout(); yr.setSpacing(6)
        self.yt_edit = field("123 456 789 012", mono=True)
        self.yt_edit.returnPressed.connect(self._yt_submit)
        self.yt_ok = small_button("Связать", self._yt_submit)
        self.yt_cancel = small_button("Отмена", self._yt_cancel)
        self.yt_wait = label("⏳", 12)
        yr.addWidget(self.yt_edit, 1); yr.addWidget(self.yt_ok); yr.addWidget(self.yt_cancel); yr.addWidget(self.yt_wait)
        yl.addLayout(yr)
        cl.addWidget(self.yt_box)
        self.c_prog = SlimProgress()
        self.c_el = label("", 10.5, T.fg_a(0.55)); self.c_el.setFont(font(10.5, mono=True))
        self.c_rem = label("", 10.5, T.fg_a(0.55)); self.c_rem.setFont(font(10.5, mono=True))
        self.c_prog_box = pw = QWidget(); pl = QVBoxLayout(pw); pl.setContentsMargins(14, 8, 14, 5); pl.setSpacing(5)
        pl.addWidget(self.c_prog)
        tl = QHBoxLayout(); tl.addWidget(self.c_el); tl.addStretch(1); tl.addWidget(self.c_rem)
        pl.addLayout(tl)
        cl.addWidget(pw)
        cl.addWidget(M.QueueStrip(state, "casting"))     # queue / slideshow / subtitles / speed
        # one row of icon keys, the words live in the tooltips
        self.c_bar = player_bar(
            ("prev", "Предыдущее видео", state.yt_prev, 28, False),
            ("rew", f"Назад {SEEK} с  (←)", lambda: state.seek(-SEEK), 32, False),
            ("pause", "Пауза / Играть  (Пробел)", state.toggle_play, 40, True),
            ("fwd", f"Вперёд {SEEK} с  (→)", lambda: state.seek(SEEK), 32, False),
            ("next", "Следующее видео", state.yt_next, 28, False),
            ("stop", "Остановить трансляцию  (Ctrl+.)", state.stop, 28, False),
            ("play_on_tv", "Отправить эту вкладку вместо текущего видео", state.cast_tab, 28, False))
        self.c_bar_prev, _, self.c_bar_play, _, self.c_bar_next, _, _ = self.c_bar.keys
        cl.addWidget(self.c_bar)
        self.c_rows = QWidget()
        cr = QVBoxLayout(self.c_rows); cr.setContentsMargins(0, 0, 0, 0); cr.setSpacing(0)
        self.c_play = MenuRow("Пауза", shortcut="Пробел", on=state.toggle_play)
        cr.addWidget(self.c_play)
        cr.addWidget(MenuRow(f"Назад {SEEK} с", shortcut="←", on=lambda: state.seek(-SEEK)))
        cr.addWidget(MenuRow(f"Вперёд {SEEK} с", shortcut="→", on=lambda: state.seek(SEEK)))
        self.c_prev = MenuRow("Предыдущее видео", on=state.yt_prev)
        self.c_next = MenuRow("Следующее видео", on=state.yt_next)
        cr.addWidget(self.c_prev); cr.addWidget(self.c_next)
        cl.addWidget(self.c_rows)
        cl.addWidget(self.yt_row)
        # something else to the TV while this plays: the same two rows as when nothing does
        self.c_clip = MenuRow("Отправить скопированную ссылку", icon="clipboard", on=state.cast_clipboard)
        cl.addWidget(self.c_clip)
        self.c_open = M.OpenRow(state, self)
        cl.addWidget(self.c_open)
        self.c_vol = VolumeRow(state)
        cl.addWidget(self.c_vol)
        self.c_tail = QWidget()
        ct = QVBoxLayout(self.c_tail); ct.setContentsMargins(0, 0, 0, 0); ct.setSpacing(0)
        ct.addWidget(Separator())
        self.c_cast = MenuRow("Отправить эту вкладку", shortcut=SHORTCUT_LABEL, on=state.cast_tab)
        ct.addWidget(self.c_cast)
        ct.addWidget(MenuRow("Остановить трансляцию", shortcut="Ctrl+.", on=state.stop))
        cl.addWidget(self.c_tail)
        v.addWidget(self.casting)

        self.idle = QWidget()
        il = QVBoxLayout(self.idle); il.setContentsMargins(0, 0, 0, 0); il.setSpacing(0)
        self.i_queue = M.QueueStrip(state, "idle")
        il.addWidget(self.i_queue)                       # a stopped queue, a slideshow between photos
        self.i_vol_sep = Separator()
        il.addWidget(self.i_vol_sep)
        self.i_vol = VolumeRow(state)
        il.addWidget(self.i_vol)
        v.addWidget(self.idle)

        # pairing / setup / Bluetooth rows: under the header, with the messages
        v = QVBoxLayout(self.b_status); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        self.sep_remote = Separator()                # apply_layout puts it between the cast card and the remote

        self.r_starting = label("⏳  Связываюсь с ТВ…", 11.5, T.fg_a(0.7), wrap=True)
        stop = QWidget()
        sr = QHBoxLayout(stop); sr.setContentsMargins(0, 0, 0, 0); sr.setSpacing(8)
        sr.addWidget(self.r_starting, 1)
        self.r_starting_x = small_button("Отмена", lambda: state.atv.cancel_pairing())
        sr.addWidget(self.r_starting_x, 0, Qt.AlignmentFlag.AlignVCenter)
        self.r_starting_box = padded(stop, 14, 6, 14, 6)
        v.addWidget(self.r_starting_box)

        self.r_pin = QWidget()
        pl = QVBoxLayout(self.r_pin); pl.setContentsMargins(14, 6, 14, 6); pl.setSpacing(6)
        pl.addWidget(label("Введите код с экрана телевизора", 11.5, T.fg_a(0.55)))
        row = QHBoxLayout(); row.setSpacing(6)
        self.pin_edit = field("A1B2C3", mono=True)
        self.pin_edit.textChanged.connect(self._pin_changed)
        self.pin_edit.returnPressed.connect(self._pin_submit)
        self.pin_ok = small_button("Связать", self._pin_submit)
        self.pin_cancel = small_button("Отмена", lambda: state.atv.cancel_pairing())
        self.pin_wait = label("Проверяю код…", 11.5, T.fg_a(0.7))
        row.addWidget(self.pin_edit, 1); row.addWidget(self.pin_ok); row.addWidget(self.pin_wait); row.addWidget(self.pin_cancel)
        pl.addLayout(row)
        pad = QGridLayout(); pad.setSpacing(4)
        for i, ch in enumerate("0123456789ABCDEF⌫"):
            b = Chip(ch, lambda _=False, c=ch: self._pin_key(c))
            b.setFont(font(12, QFont.Weight.DemiBold, mono=True))
            pad.addWidget(b, i // 6, i % 6)
        pl.addLayout(pad)
        pl.addWidget(label("Можно и с клавиатуры, в любой раскладке.", 10, T.fg_a(0.45), wrap=True))
        v.addWidget(self.r_pin)

        # why pairing failed: right above the button that tries again
        self.r_fail = label("", 11.5, T.red, wrap=True)
        self.r_fail_box = padded(self.r_fail, 14, 10, 14, 2)
        v.addWidget(self.r_fail_box)
        self.r_setup = QWidget()
        sl = QVBoxLayout(self.r_setup); sl.setContentsMargins(0, 0, 0, 4); sl.setSpacing(0)
        self.r_setup_hint = padded(label("Подключите FlingPort к ТВ один раз — заработают приложения, стрелки и ввод текста.",
                                         11, T.fg_a(0.55), wrap=True), 14, 10, 14, 6)
        sl.addWidget(self.r_setup_hint)
        self.r_setup_wake = MenuRow("Включить", icon="power", on=state.wake)
        sl.addWidget(self.r_setup_wake)
        # the one thing to do here: a filled key. "Not needed" beside it is the way out, so plain words
        pair = self.r_setup_pair = TonalButton(BTN_R, "padding:0 14px;", accent=True)
        pair.setText(" Подключить")
        pair.setIcon(glyph("tv_plus", 14, T.on_primary_container)); pair.setIconSize(QSize(15, 15))
        pair.setFont(font(12.5, QFont.Weight.DemiBold))
        pair.setFixedHeight(BTN_H)
        pair.setCursor(Qt.CursorShape.PointingHandCursor)
        pair.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        pair.clicked.connect(state.start_pairing)
        prow = QHBoxLayout(); prow.setContentsMargins(EDGE_KEY, 5, 8, 3); prow.setSpacing(4)
        prow.addWidget(pair, 1)
        # the remote already works (ADB): the user may say pairing isn't wanted for this TV
        no = self.r_setup_no = QPushButton(); no.setText("Не нужно")
        no.setFont(font(11.5))
        no.setFixedHeight(BTN_H)
        no.setCursor(Qt.CursorShape.PointingHandCursor)
        no.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        no.setStyleSheet(f"QPushButton{{border:none;background:transparent;padding:0 8px;color:{Theme.css(T.fg_a(0.7))}}}"
                         f"QPushButton:hover{{color:{Theme.css(T.accent)}}}")
        no.clicked.connect(self._pair_not_needed)
        self.r_setup_no.setToolTip("Больше не предлагать. Связать позже: «Подключение…»")
        prow.addWidget(self.r_setup_no)
        sl.addLayout(prow)
        if BT_SUPPORTED:
            sl.addWidget(MenuRow("Подключить как Bluetooth-пульт…", icon="bt", on=state.bt_pair))
        v.addWidget(self.r_setup)

        # A Samsung / LG / Roku that does not answer yet: the remote's blocks wait for it, so say it here,
        # with the ways on — the menu's rows are in the second window, which may be hidden.
        self.r_sv_wait = QWidget()
        wl = QVBoxLayout(self.r_sv_wait); wl.setContentsMargins(0, 6, 0, 4); wl.setSpacing(0)
        self.r_sv_state = label("", 11.5, T.fg_a(0.75), wrap=True)
        wl.addWidget(padded(self.r_sv_state, 14, 4, 14, 6))
        self.r_sv_setup = MenuRow("Подключение…", icon="tv_plus", on=self.open_setup)
        if P.IS_WIN:
            self.r_sv_mirror = label("Miracast · Win+K", 11.5, T.fg_a(0.7))
            self.r_sv_mirror.setContentsMargins(14, 4, 14, 4)
        else:
            self.r_sv_mirror = MenuRow("Повтор экрана", icon="play_on_tv",
                                       on=lambda: (self.hide(), state.sv.mirror()))
        self.r_sv_wake = MenuRow("Включить", icon="power", on=state.wake)      # asleep: its keys wait, this one doesn't
        wl.addWidget(self.r_sv_wake)
        wl.addWidget(self.r_sv_setup); wl.addWidget(self.r_sv_mirror)
        v.addWidget(self.r_sv_wait)
        self.r_sleep_alone = R.SleepRow(state)        # the timer runs on while the remote's own row is out of sight
        v.addWidget(self.r_sleep_alone)

        self.r_bt = QWidget()
        bl2 = QVBoxLayout(self.r_bt); bl2.setContentsMargins(14, 6, 14, 8); bl2.setSpacing(6)
        bl2.addWidget(label("BLUETOOTH-ПУЛЬТ", 9.5, T.fg_a(0.55), QFont.Weight.Bold))
        bl2.addWidget(label("1. На ТВ: Настройки → Пульты и аксессуары → Добавить аксессуар.\n"
                            "2. Выберите «FlingPort Remote».\n"
                            "3. Если KDE спросит про сопряжение — подтвердите.", 11, T.fg, wrap=True))
        self.r_bt_state = label("", 11, T.fg_a(0.55), wrap=True)
        bl2.addWidget(self.r_bt_state)
        bl2.addWidget(small_button("Готово", lambda: (setattr(state, "bt_setup", False), state.changed.emit())))
        v.addWidget(self.r_bt)

        # the remote, as blocks: On the TV · Apps · Arrows and modes · Volume · Keyboard and mic
        self.b_tv, rl = block()
        hdr = QHBoxLayout(); hdr.setContentsMargins(EDGE_TEXT, 10, EDGE_KEY, 8); hdr.setSpacing(8)
        hv = QVBoxLayout(); hv.setSpacing(2)
        cap = label("На телевизоре", 12, T.fg_a(0.6))
        hv.addWidget(cap)
        self.r_now = OneLine(14, T.fg, QFont.Weight.DemiBold)
        self.r_now.sizes = (14, 13, 12)
        for w in (cap, self.r_now):         # one edge for both: "YouTube" under an Arabic caption stood at the other
            w.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter)
        hv.addWidget(self.r_now)
        hdr.addLayout(hv, 1)
        self.r_more = R.more_button(self)     # "Ещё": pin the remote, scenes, sleep timer, Android keys
        hdr.addWidget(self.r_more)
        self.r_power = PowerWide("power", "Питание", 92, 32, on=lambda: state.tv_key(KEY["power"]))
        # "More" says its word when the TV's app (and the caption over it) stays whole beside it
        def beside(need):
            need = max(need, cap.sizeHint().width())
            row = self.body_w - EDGE_TEXT - EDGE_KEY - 22
            word = QFontMetrics(self.r_power.font()).horizontalAdvance(self.r_power.text())
            slim = min(92, 15 + 6 + word + 14)                   # Power's icon and word with less room round them
            # as wide as ever while "More" says its word beside it; narrower before that word goes, or a word is cut
            for w in (92, slim):
                self.r_power.setFixedWidth(w)
                self.r_more.fit(row - w - need)
                if self.r_more.text():
                    break
        self.r_now.beside = beside
        self.r_power.setToolTip("Питание")
        hdr.addSpacing(6)
        hdr.addWidget(self.r_power)
        rl.addLayout(hdr)
        self.r_sleep = R.SleepRow(state)      # "Sleep timer: the TV turns off in N min"
        rl.addWidget(self.r_sleep)
        # favourite apps of this TV (pin / reorder / add by package), see fling_remote
        self.b_apps, rl = block()
        self.grid_box = R.AppGrid(state, self)
        rl.addWidget(self.grid_box)
        self.b_modes, rl = block()
        self._held_keys = {n: VK.Key(state, KEY[n]) for n in _REMOTE_REPEAT}      # the keyboard's
        k = lambda n: VK.key(state, KEY[n])
        # Round pad like a physical remote; Back · Home below its sides
        # (self._dpad: lit up for a moment when the same key comes from the laptop keyboard)
        pad, self._dpad = build_dpad(k, play=state.play_pause)
        self._ring = pad.findChild(DPadRing)
        # modes: Arrows (the pad) · Touchpad · Numbers · Media
        self.modes = R.ModeStack(state, pad)

        rl.addWidget(self.modes)              # keyboard keys: in each button's tooltip
        self.kb_switch = KeyboardRow(self._kb_capture(), self._switch_kb, now=lambda: self._KB_TEXT[self._kb_mode()][
            -1 if ST.holds(self) else 0:])    # Esc closes the panel, never the Studio window
        rl.addWidget(self.kb_switch)
        self.b_vol, rl = block()              # the whole volume block moves / hides as one
        # TV volume: the level the TV reports, as a slider; TVs that don't report one keep the keys
        self.r_vol = VolumeRow(state)
        self.r_vol.layout().setContentsMargins(14, 8, 14, 4)
        self.r_vol.hide()
        self.vol_tv = plain(label("", 10.5, T.fg_a(0.62), QFont.Weight.Medium))
        self.vol_tv.setContentsMargins(14, 8, 14, 0)
        self.vol_tv.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.vol_tv.hide()
        rl.addWidget(self.vol_tv)
        rl.addWidget(self.r_vol)
        # One output: one slider (or − / + for one that tells no level), without a name. A box on a TV that
        # FlingPort drives has two: the TV's, under its name, is what is heard; the box's own volume is under
        # "Other outputs", folded until it is opened (kept for each box). A TV that is off: the box's slider
        # alone, by name, and vol_note says why. Folding never changes a volume, and nothing sets the box to
        # its top: how loud its steps are beside the TV's nobody can tell.
        self.r_vol_box = VolumeRow(state, "box")
        self.r_vol_box.layout().setContentsMargins(14, 8, 14, 4)
        self.r_vol_box.hide()
        self.vol_note = QWidget()
        vn = QHBoxLayout(self.vol_note); vn.setContentsMargins(14, 0, 14, 4); vn.setSpacing(6)
        self.vol_note_text = label("", 10.5, T.fg_a(0.55))
        self.vol_fold = FoldLine(self._fold_box_volume)
        self.vol_note_text.setWordWrap(True)
        vn.addWidget(self.vol_fold, 1); vn.addWidget(self.vol_note_text, 1)
        self.vol_note.hide()
        self.vol_keys = VK.row(state)
        self.vol_keys.layout().setContentsMargins(14, 6, 14, 4)
        rl.addWidget(self.vol_keys)
        rl.addWidget(self.vol_note)
        rl.addWidget(self.r_vol_box)
        self.b_kb, rl = block()
        # Keyboard → reveal type field (sendText over Android TV Remote, as in Damion's Fling)
        ty = QVBoxLayout(); ty.setContentsMargins(12, 4, 12, 9); ty.setSpacing(5)
        kb_row = QHBoxLayout(); kb_row.setSpacing(5)
        self.kb_btn = Pill("type", " Ввести текст", self._toggle_type)
        self.kb_btn.setToolTip("Клавиатура — печать на ТВ")
        self.mic = Pill("mic", " Микрофон", state.tv_voice_toggle)
        kb_row.addWidget(self.kb_btn, 1)
        self.mic.hide()                     # TV voice search takes voice only from its own remote
        ty.addLayout(kb_row)
        # who gets the letters and the way out, over the field while it is open
        self.type_head = QWidget()
        th = QHBoxLayout(self.type_head); th.setContentsMargins(2, 0, 2, 0); th.setSpacing(5)
        self.type_on = label("", 10.5, T.accent)
        self.type_name = OneLine(10.5, T.fg, plain=True)
        self.type_out = label("Esc — выход", 10.5, T.fg_a(0.7))
        th.addWidget(self.type_on); th.addWidget(self.type_name, 1); th.addWidget(self.type_out)
        self.type_head.hide()
        ty.addWidget(self.type_head)
        self.type_edit = field("Введите текст", cls=TypeEdit)
        self.type_edit.left.connect(self._type_focus)
        self.type_note = label("", 10.5, T.orange, wrap=True)
        self.type_note.hide()
        self._type_ip = None
        state.atv.cut.connect(self._type_cut)
        state.own_changed.connect(self._type_say)
        self.type_edit.setToolTip("Печатается в поле ввода на телевизоре. Enter — поиск или ввод")
        self.type_edit.returnPressed.connect(self._type_submit)
        self.type_edit.textEdited.connect(self._type_live)      # typed by hand only, not clear()
        self._type_auto = False        # the field opened by itself, for the TV's own text field
        self._type_shut = False        # closed by hand while the TV's field is open: stays closed
        state.field_changed.connect(self._tv_field)
        self.type_edit.hide()
        ty.addWidget(self.type_edit)
        ty.addWidget(self.type_note)
        self.listening = label("Слушаю — нажмите микрофон ещё раз, когда закончите.", 10, T.red)
        ty.addWidget(self.listening)
        rl.addLayout(ty)
        v = v_main
        self.blocks = {"cast": self.b_cast, "tv": self.b_tv, "apps": self.b_apps, "modes": self.b_modes,
                       "volume": self.b_vol, "keyboard": self.b_kb}
        self.r_blocks = (self.b_tv, self.b_apps, self.b_modes, self.b_vol, self.b_kb)
        self._ctl_on = False
        # the places widgets can be dragged to, between the blocks (fling_widgetplaces)
        self.slot_hosts = {sl: WD.SlotHost(sl) for sl in WD.WP.SLOTS}


        self.house = QWidget()
        hv = QVBoxLayout(self.house); hv.setContentsMargins(0, 0, 0, 0); hv.setSpacing(0)
        v.addWidget(self.house)
        v_main, v = v, hv
        self.house_sep = Separator()
        v.addWidget(self.house_sep)
        # Samsung / Miracast: mirroring and the screen layout, right in the panel
        self.sv_box = QWidget()
        sb = QVBoxLayout(self.sv_box); sb.setContentsMargins(0, 0, 0, 0); sb.setSpacing(0)
        if not P.IS_WIN:
            self.sv_mirror = MenuRow("Повтор экрана", icon="play_on_tv",
                                     on=lambda: (self.hide(), state.sv.mirror()))
            sb.addWidget(self.sv_mirror)
        # TV only / extend / duplicate is Windows' own Win+P: FlingPort doesn't repeat it
        v.addWidget(self.sv_box)
        self.setup_row = MenuRow("Подключение…", icon="tv_plus", on=self.open_setup)
        v.addWidget(self.setup_row)
        v = v_main
        self.adb_pad = None                # the green Android's keys, built on first open
        self.adb_pad_box = QWidget()
        QVBoxLayout(self.adb_pad_box).setContentsMargins(EDGE_KEY, 4, EDGE_KEY, 6)
        self.adb_pad_box.hide()
        v.addWidget(self.adb_pad_box)
        # the compact view has no arrows for the switch to stand under: there it is above the TV's name
        self.kb_mini = KeyboardRow(self._kb_capture(), self._switch_kb, margins=(EDGE_KEY, 6, EDGE_KEY, 2), slim=True)
        self.kb_mini.hide()
        v.addWidget(self.kb_mini)
        # no TV: the one thing to do, where the remote will be; as the compact view's own
        self.switch = Pill("tv", " " + _tr("Найти ТВ"), lambda: self._picker_toggle())
        self.switch.set_accent(True)
        self.switch.setFont(font(12, QFont.Weight.DemiBold))
        self.switch.setFixedHeight(32)
        self.switch_box = padded(self.switch, EDGE_KEY, 12, EDGE_KEY, 6)
        v.addWidget(self.switch_box)
        self.foot_sep = Separator()
        v.addWidget(self.foot_sep)

        # footer: status dot · TV name · ADB android · switcher
        # the button's own padding is past the edge: its word ends at EDGE_TEXT, like the rest
        self._foot_l = ft = QHBoxLayout(); ft.setContentsMargins(EDGE_TEXT, 5, 6, 9); ft.setSpacing(7)
        self.dot = QLabel(); self.dot.setFixedSize(6, 6)
        self.dev_name = NameLabel(11.5)
        # the TV's name opens the list of TVs (fling_devices): every TV with its status, one click away
        self.dev_name.on_press(self._picker_toggle, "Выбрать другой ТВ")
        self.dev_name.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dev_name.mousePressEvent = lambda e: self._picker_toggle()
        self.dot.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dot.mousePressEvent = lambda e: self._picker_toggle()
        self.adb_badge = AdbBadge(18, compact=True)
        self.adb_badge.clicked.connect(self._adb_badge_click)
        self._adb_badge_ip = state.ip               # the TV its state is about
        self.remote_badge = AdbBadge(18, compact=True, icon="remote", tips=REMOTE_TIPS)
        self.remote_badge.clicked.connect(self._remote_badge_click)
        self.ts_note = label("", 10.5, T.fg_a(0.5))   # "via Tailscale · 38 ms" for a tailnet TV
        self.ts_note.hide()
        ft.addWidget(self.dot)
        ft.addWidget(self.dev_name, 1000)      # up to its own width: the badges are beside the name they are about
        ft.addWidget(self.ts_note)
        ft.addWidget(self.remote_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        ft.addWidget(self.adb_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        ft.addStretch(1)
        # the full view: Connection, the theme and Settings at the end of the TV's own row, each with its word
        self.foot_tools = QWidget()
        tl = QHBoxLayout(self.foot_tools); tl.setContentsMargins(0, 0, 0, 0); tl.setSpacing(2)
        # the icons and names of the same lines in "Menu"
        self.foot_link = FootBtn("tv_plus", _tr("Подключение…").rstrip(".…"), "Подключение…", self.open_setup)
        now = theme_mode(state.conf)
        looks = next(row for row in THEME_MODES if row[0] == now)
        self.foot_theme = FootBtn("palette", _tr("Тема"), _tr("Тема") + " · " + _tr(looks[1]), self._theme_menu)
        self.foot_gear = FootBtn("gear", _tr("Настройки"), "", lambda: open_settings(self))
        for b in (self.foot_link, self.foot_theme, self.foot_gear):
            tl.addWidget(b)
        ft.addWidget(self.foot_tools)
        ft.addWidget(self.mini.tools)
        self.foot = fw = QWidget(); fw.setLayout(ft)
        v.addWidget(fw)
        # One footer row. The same three choices are available in the compact menu.
        import fling_settings
        self.b_quick = QWidget()
        quick = QHBoxLayout(self.b_quick)
        quick.setContentsMargins(0, 0, 10, 4)
        quick.setSpacing(4)
        settings = MenuRow("Настройки", on=lambda: open_settings(self))
        settings.ic.setPixmap(fling_settings.icon("gear", 15, T.fg_a(0.6)).pixmap(15, 15))
        settings.ic.show()
        quick.addWidget(settings, 1)
        mode = theme_mode(state.conf)
        _, title, icon_name = next(row for row in THEME_MODES if row[0] == mode)
        theme = QToolButton()
        theme.setText(tr(title))
        theme.setFont(font(11.5))
        lead_icon(theme, fling_settings.icon(icon_name, 14, T.fg_a(0.8)), 14)
        theme.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        theme.setAccessibleName(tr("Тема") + " · " + tr(title))
        theme.setToolTip(tr("Тема"))
        theme.setCursor(Qt.CursorShape.PointingHandCursor)
        theme.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        theme.setFixedHeight(26)
        theme.setStyleSheet(
            f"QToolButton{{background:{Theme.css(T.fg_a(0.06))};color:{Theme.css(T.fg)};"
            "border:none;border-radius:7px;padding:0 9px 0 6px;}"
            "QToolButton::menu-indicator{subcontrol-origin:padding;subcontrol-position:center right;width:9px;height:9px;right:4px;}"
            f"QToolButton:hover{{background:{Theme.css(T.acc_a(0.14))}}}")
        menu = QMenu(theme)

        def refresh_theme_menu():
            menu.clear()
            fill_theme_menu(menu, state.conf)

        menu.aboutToShow.connect(refresh_theme_menu)
        theme.setMenu(menu)
        theme.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        quick.addWidget(theme)
        v.addWidget(self.b_quick)
        self.deck = DK.Deck(state, self)
        for w in (self.deck.top, self.deck.acts):
            v.insertWidget(v.indexOf(self.widgets), w)
        v.insertWidget(v.indexOf(self.widgets) + 1, self.deck.low)
        self._body_at = [(w, v.indexOf(w)) for w in (self.deck.top, self.deck.acts, self.widgets, self.deck.low, self.house, self.b_quick)]
        self.side = SIDE.SideWindow(self)
        ACCESS.Reach(self.side.body)

        # App shortcuts that aren't TV-remote keys (remote keys go through eventFilter)
        for seq, fn in (("Shift+Left", lambda: self._casting_only(lambda: state.seek(-SEEK))),
                        ("Shift+Right", lambda: self._casting_only(lambda: state.seek(SEEK))),
                        ("Ctrl+Left", lambda: self._casting_only(lambda: state.seek(-SEEK))),
                        ("Ctrl+Right", lambda: self._casting_only(lambda: state.seek(SEEK))),
                        ("Ctrl+.", lambda: self._not_typing(state.stop)), ("Ctrl+Q", QApplication.quit),
                        ("Ctrl+Shift+C", lambda: self._not_typing(state.cast_tab)),
                        ("Escape", self._escape)):
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.setAutoRepeat(False)              # held: one seek, one Stop, one cast
            sc.activated.connect(fn)

        # Windows: the tray popup never becomes the active window, so Qt gets no keys.
        # A keyboard hook, installed only while the panel is open, hands us the arrow
        # cluster, Enter, Backspace, Space, Home, Esc and +/− instead.
        self._keyhook = P.RemoteKeyHook(lambda vk, shift, rep: state.bridge.call.emit(
            lambda: self._hook_key(vk, shift, rep))) if P.IS_WIN else None
        self._was_editing = False
        self._order = None
        self._scale = None
        self.apply_layout(self.layout_now, sync=False)
        state.changed.connect(self.sync)
        state.changed.connect(self._update_keyhook)
        # Windows tells the panel "not active" once, before the next window has the keyboard: grabbed again
        # in between, the keys typed in Settings came here
        QGuiApplication.instance().focusWindowChanged.connect(self._window_changed)
        self.sync()

    # laptop keyboard → TV (Windows hook; see RemoteKeyHook)
    _VK_QT = {0x25: Qt.Key.Key_Left, 0x26: Qt.Key.Key_Up, 0x27: Qt.Key.Key_Right, 0x28: Qt.Key.Key_Down,
              0x0D: Qt.Key.Key_Return, 0x08: Qt.Key.Key_Backspace, 0x20: Qt.Key.Key_Space,
              0x24: Qt.Key.Key_Home, 0xBB: Qt.Key.Key_Equal, 0x6B: Qt.Key.Key_Plus,
              0xBD: Qt.Key.Key_Minus, 0x6D: Qt.Key.Key_Minus,
              0xBC: Qt.Key.Key_Comma, 0xBE: Qt.Key.Key_Period,
              # WASD and the letter keys (the same codes on the Russian layout)
              0x57: Qt.Key.Key_W, 0x41: Qt.Key.Key_A, 0x53: Qt.Key.Key_S, 0x44: Qt.Key.Key_D,
              0x45: Qt.Key.Key_E, 0x51: Qt.Key.Key_Q,
              0x48: Qt.Key.Key_H, 0x4D: Qt.Key.Key_M, 0x50: Qt.Key.Key_P,
              0x2E: Qt.Key.Key_Delete,
              # the numpad (NumLock on): 8 2 4 6 arrows, 5 OK, 0 back, 3 home
              0x68: Qt.Key.Key_8, 0x62: Qt.Key.Key_2, 0x64: Qt.Key.Key_4, 0x66: Qt.Key.Key_6,
              0x65: Qt.Key.Key_5, 0x60: Qt.Key.Key_0, 0x63: Qt.Key.Key_3}
    _HELP_VK = {0x70, 0xBF}              # F1, the "/ ?" key: what the keys do

    def _visible_field(self):
        """The text field on screen, in the panel or in its second window."""
        tops = (self, self.side, *(w for w in (self._devices, self._tvapps) if w is not None))
        return next((e for w in tops for e in w.findChildren(QLineEdit) if e.isVisible()), None)

    def _owns(self, w) -> bool:
        return w is self or w is self.side or self.isAncestorOf(w) or self.side.isAncestorOf(w)

    def _update_keyhook(self):
        h = getattr(self, "_keyhook", None)
        if h is None:
            return
        field_ = self._visible_field() if self.isVisible() else None
        editing = field_ is not None
        if editing and not self._was_editing:
            # a text field just appeared (type on TV, pairing code): give it the keyboard
            QTimer.singleShot(0, lambda: P.force_foreground(int(field_.window().winId())))
        self._was_editing = editing
        editing = editing or ACCESS.WK.typing()      # a text field on a mini app's page
        s = self.state
        mode = self._kb_mode()
        capture = mode != "off"
        tv = s.remote_ready or s.panel == "casting"
        if not capture:                      # the user freed the keyboard: only Esc closes the panel
            h.keys = {0x1B}
        elif s.remote_ready:
            h.keys = set(h.KEYS) | set(self._VK_QT) | self._HELP_VK | (set(R.DIGIT_VK) if R.numbers_mode(self) else set())
            if mode == "remote":             # letters, comma and dot are text for the app behind the panel
                h.keys -= h.TEXT
        elif s.panel == "casting":           # no remote yet: ← / → seek, Space pauses
            h.keys = {0x25, 0x27, 0x20, 0x1B} | self._HELP_VK | ({0x4D} if mode == "all" and VK.mute_way(s) else set())
        else:
            h.keys = {0x1B}
        # "all keys": the keyboard belongs to the TV while the panel is open — nothing typed
        # lands in the app behind it; a key the TV has no use for shows a hint instead
        h.swallow_all = capture and mode == "all" and tv
        active = self.isVisible() and not editing and not ACCESS.elsewhere(self) and self._view is None
        if self._picking():                  # the TV chooser is up: only Esc, wherever the focus is
            h.keys, h.swallow_all, active = {0x1B}, False, self.isVisible() and not editing
        if active != h.active:
            print(f"remote keys: {'on' if active else 'off'} (mode={mode}, remote={s.remote_ready}, "
                  f"panel={s.panel}, editing={editing})", flush=True)
        h.active = active
        # say so while the keys go to the TV instead of the app the user was in
        if not h.active and not ST.holds(self):
            self._kb_help(False)
        self._show_kb_strip((h.active or self._picking()) and tv, mode)      # no jump under the chooser

    # Keyboard capture, one switch with three modes (conf "kb_mode"):
    #   all     the whole keyboard goes to FlingPort while the panel is open (default): remote keys
    #           drive the TV, any other key shows what to press instead
    #   remote  only the remote's keys; the rest still types in the app behind the panel
    #   off     nothing is taken; the remote is the panel's buttons (Esc still closes it)
    KB_MODES = (("all", "Вся клавиатура"), ("remote", "Только клавиши пульта"), ("off", "Не захватывать клавиатуру"))

    def _kb_mode(self) -> str:
        c = self.state.conf
        m = c.get("kb_mode")
        if m not in ("all", "remote", "off"):
            m = "all" if c.get("kb_capture", True) else "off"     # the older on/off switch
        return m

    def _kb_capture(self) -> bool:
        return self._kb_mode() != "off"

    def _switch_kb(self, on: bool):
        """The on/off switch: on again, the keyboard is as it was ("remote" stays "remote")."""
        self._set_kb_mode(self.state.conf.get("kb_was", "all") if on else "off")

    def _set_kb_mode(self, m: str):
        s = self.state
        if m != "off" or self._kb_mode() == "all":
            s.conf.pop("kb_was", None)
        elif self._kb_mode() == "remote":
            s.conf["kb_was"] = "remote"
        s.conf["kb_mode"] = m
        s.conf.pop("kb_capture", None)
        save_conf(s.conf)
        print("remote keys: mode", m, flush=True)
        for row in (self.kb_switch, self.kb_mini):   # Linux has no hook whose update would do it
            row.set_on(m != "off")
        if m != "off":
            self._grab_keys()
        else:
            self._ungrab_keys()
        self._kb_help(False)
        self._update_keyhook()

    def _toggle_kb_capture(self):
        """The strip's button: a menu with the three modes and the key guide."""
        m = QMenu(self)
        cur = self._kb_mode()
        for key, title in self.KB_MODES:
            a = m.addAction(tr(title), lambda k=key: self._set_kb_mode(k))
            a.setCheckable(True); a.setChecked(key == cur)
        m.addSeparator()
        m.addAction(tr("Какие клавиши что делают"), lambda: self._kb_help(True))
        m.exec(self.kb_toggle.mapToGlobal(self.kb_toggle.rect().bottomLeft()))

    # one line of the panel beside the "Capture" button: the longest wording that fits whole at
    # this size of the keys, in both languages (the row's tooltip has all of it)
    _KB_TEXT = {"all": ("Клавиатура — пульт · Esc — выход · F1 — справка",
                        "Клавиатура — пульт · Esc — выход", "Клавиатура — пульт"),
                "remote": ("Только клавиши пульта, прочие — у ПК", "Только клавиши пульта"),
                "off": ("Клавиатура свободна",)}

    def _show_kb_strip(self, on: bool, mode="all"):
        strip, box = getattr(self, "kb_strip", None), getattr(self, "kb_box", None)
        if strip is None or box is None:
            return
        if mode is True or mode is False:            # older callers
            mode = "all" if mode else "off"
        capture = mode != "off"
        self.kb_switch.set_on(capture)
        self.kb_mini.set_on(capture)
        # the switch says it; the strip only where it isn't, and never in the compact view
        on = on and not self.kb_switch.isVisibleTo(self) and not self.state.conf.get("compact")
        text = self._KB_TEXT[mode]
        if getattr(self, "_kb_hint_until", 0) > time.time():
            text = None                              # a "that key does nothing" hint is showing
        if text:
            strip.setText(text[0], text[1:])
        if getattr(self, "_kb_style", None) != mode:
            self._kb_style = mode
            col = T.accent if capture else T.fg_a(0.55)
            strip.setStyleSheet(f"color:{Theme.css(T.fg_a(0.7))};background:transparent")
            self.kb_icon.setPixmap(glyph("keyboard", 16, col).pixmap(QSize(16, 16), self.kb_icon.devicePixelRatioF()))
            self.kb_row.setStyleSheet(
                f"QWidget#kbrow{{background:{Theme.css(T.surface1)};"
                "border-radius:8px}")
            self.kb_toggle.setText(tr("Режим") + " ▾")
            self.kb_toggle.setStyleSheet(
                f"QPushButton{{border:none;border-radius:5px;padding:0 8px;color:{Theme.css(col)};"
                f"background:{Theme.css(T.fg_a(0.07))}}}")
            if getattr(self, "_kb_wash", None) is None:
                self._kb_wash = Wash(self.kb_toggle, T.acc_a(0.22), 5)
        if box.isVisibleTo(self) != on:
            box.setVisible(on)
            QTimer.singleShot(0, self.place)  # the panel grows / shrinks by one line

    def _kb_unknown(self, vk: int):
        """A key the TV has no use for, pressed while the whole keyboard is captured: say what it
        is and what to press; a few in a row (the user is probably typing somewhere else) open
        the guide with the ways out."""
        now = time.time()
        recent = [t for t in getattr(self, "_kb_misses", []) if now - t < 6] + [now]
        self._kb_misses = recent
        print(f"remote keys: vk {vk:#04x} ({P.key_name(vk)}) does nothing on the TV", flush=True)
        if len(recent) >= 3:
            self._kb_misses = []
            self._kb_help(True)
            return
        self._kb_hint_until = now + 3.5
        note = tr("«%s» не управляет ТВ · F1 — справка") % P.key_name(vk)
        self.kb_strip.setText(note)
        rows = self.kb_switch, self.kb_mini
        for row in rows:
            row.say(note)
        soon(self, 3600, lambda: (setattr(self, "_kb_hint_until", 0), [row.say() for row in rows],
                                  self._update_keyhook()))

    def _kb_help(self, show: bool):
        box = getattr(self, "kb_help", None)
        if box is None or box.isVisibleTo(self) == show:
            return
        self.kb_help_box.layout().setContentsMargins(EDGE_KEY, 8 if show else 0, EDGE_KEY, 4)   # off the tabs above it
        box.setVisible(show)
        self.kb_help_box.setVisible(show or not MINI.on(self.state))
        QTimer.singleShot(0, self.place)

    def _hook_key(self, vk, shift, repeat):
        if not self.isVisible():
            return
        if ACCESS.hook_key(self, vk, shift, repeat):
            return
        if vk == 0x1B:
            self._escape()
            return
        if shift and vk in (0x25, 0x27) and self.state.panel == "casting":
            if not repeat:
                self.state.seek(SEEK if vk == 0x27 else -SEEK)
            return
        if not repeat and R.hook_digit(self, vk):    # Numbers page: digit keys type digits
            return
        if vk in self._HELP_VK and not repeat:
            self._kb_help(not self.kb_help.isVisibleTo(self))
            return
        key = self._VK_QT.get(vk)
        if key is None:
            if not repeat:
                self._kb_unknown(vk)
            return
        text = " " if vk == 0x20 else ""
        ev = QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text, repeat)
        handled = self._handle_key(ev)
        if not repeat:
            print(f"remote keys: vk {vk:#04x} -> {_REMOTE_BY_QT.get(key)} "
                  f"{'sent' if handled else 'not sent (remote=' + str(self.state.remote_ready) + ')'}", flush=True)
        if not handled and not repeat and self._kb_mode() == "all":
            self._kb_unknown(vk)
        if handled:
            self._flash(self._lit(key, text))

    def _lit(self, key, text="") -> str | None:
        """Which of the remote's keys a key of the keyboard is: Space is OK while nothing plays."""
        name = _REMOTE_BY_QT.get(key) or _REMOTE_BY_TEXT.get((text or "").lower())
        return "ok" if key == Qt.Key.Key_Space and self.state.panel != "casting" else name

    def _flash(self, name):
        b = getattr(self, "_dpad", {}).get(name)
        if b is None or not b.isVisible():
            return
        b.setDown(True)
        soon(b, 120, lambda: b.setDown(False))

    def _editing(self):
        return ACCESS.typing(QApplication.focusWidget()) or ACCESS.WK.typing()

    def _not_typing(self, fn):
        if not self._editing():
            fn()

    def _casting_only(self, fn):
        if self._editing():
            return
        if self.state.panel == "casting":
            fn()


    def _remote_key(self, name: str, repeat=False) -> bool:
        """Send a TV remote key if the Android TV Remote / BT session is ready."""
        if not self.state.remote_ready and not (name == "mute" and VK.mute_way(self.state)):
            return False
        code = KEY.get(name)
        if code is None:
            return False
        if name in self._held_keys:
            self._held_keys[name].press(repeat)
            return True
        self.state.tv_key(code)
        return True

    def _keys_stay_behind(self) -> bool:
        """Windows, "only the remote's keys": the hook takes the remote's keys wherever the focus
        is, so the panel leaves the keyboard with the program behind it."""
        return P.IS_WIN and self._kb_mode() == "remote" and getattr(self, "_keyhook", None) is not None

    def _grab_keys(self):
        if P.IS_LINUX:                       # the active window gets the keys anyway; a grab would
            return                           # keep them after the user moved to another program
        if self._keys_stay_behind() or ACCESS.elsewhere(self):
            self._ungrab_keys()
            return
        if self.isVisible() and self._view is None and not self._picking() and not self._editing() \
                and self._kb_capture():
            try:
                self.grabKeyboard()
            except Exception:
                pass

    def _ungrab_keys(self):
        try:
            self.releaseKeyboard()
        except Exception:
            pass

    def eventFilter(self, obj, e):
        """Universal keyboard remote while the panel is open (except text fields)."""
        et = e.type()
        if obj is self._view and et in (QEvent.Type.Hide, QEvent.Type.Close) and obj.isHidden():
            soon(self, 0, lambda: self._view_gone(obj))
            return False
        if et == QEvent.Type.LayoutRequest and obj in (getattr(self, "body", None), getattr(self, "foot_dock", None)):
            if self.isVisible() and not getattr(self, "_fit_queued", False):
                self._fit_queued = True                   # grew / shrank: same edge to the taskbar
                QTimer.singleShot(0, self._refit)
            return False
        if (et == QEvent.Type.Wheel and getattr(self, "scroll", None) is not None
                and obj is self.scroll.viewport() and self.state.tv_paired
                and self.scroll.verticalScrollBar().maximum() == 0):
            self.wheelEvent(e)                             # paired: the wheel moves the TV's menus
            return True                                    # (a panel taller than the screen: it scrolls)
        if et == QEvent.Type.KeyPress and obj is getattr(self, "type_edit", None) \
                and e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down) and self.state.tv_types_live():
            self.state.tv_key(19 if e.key() == Qt.Key.Key_Up else 20)   # the TV's suggestions and keys
            return True
        # Let QLineEdit own the keyboard while typing on the TV / PIN / YouTube code
        if et == QEvent.Type.FocusIn and isinstance(obj, QLineEdit) and self._owns(obj):
            self._ungrab_keys()
        elif et == QEvent.Type.FocusOut and isinstance(obj, QLineEdit) and self._owns(obj):
            QTimer.singleShot(0, self._grab_keys)
        if et == QEvent.Type.KeyPress and self.isVisible():
            # Ignore keys meant for another FlingPort window (Connect TV / help)
            fw = QApplication.focusWidget()
            if fw is not None and not self._owns(fw):
                return super().eventFilter(obj, e)
            if ACCESS.event_key(self, e):
                return True
            if self._handle_key(e):
                # the panel had the focus (not the hook): light the button up all the same
                self._flash(self._lit(e.key(), e.text()))
                return True
        return super().eventFilter(obj, e)

    def keyPressEvent(self, e):
        if self._handle_key(e):
            e.accept()
            return
        super().keyPressEvent(e)

    def _handle_key(self, e) -> bool:
        """Map a key press to TV remote / cast actions. Max layout compatibility."""
        if self._picking():
            if e.key() == Qt.Key.Key_Escape:
                self._picker_toggle(False)
                return True
            return False
        if self._view is not None:
            if e.key() == Qt.Key.Key_Escape:
                self.close_view()
                return True
            return False
        if self._editing():
            return False
        if self._kb_mode() == "off":         # not captured: no key drives the TV, the panel's focus or not
            return False
        k = e.key()
        mods = e.modifiers()
        # Don't steal chorded app shortcuts (Ctrl/Meta except media)
        if mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier):
            return False
        if mods & Qt.KeyboardModifier.AltModifier:
            # Alt+← / Alt+→ → Back / (optional) — common browser habit → TV Back
            if k == Qt.Key.Key_Left:
                return self._remote_key("back")
            if k == Qt.Key.Key_Home:
                return self._remote_key("home")
            return False

        if not e.isAutoRepeat() and R.digit_key(self, k):   # Numbers page: digits, not numpad arrows
            return True
        name = _REMOTE_BY_QT.get(k)
        if name is None:
            # RU/EN letter fallback via the character produced (layout-independent intent)
            ch = (e.text() or "").lower()
            if len(ch) == 1:
                name = _REMOTE_BY_TEXT.get(ch)
        if name in _REMOTE_REPEAT and e.isAutoRepeat():
            pass  # allow hold-to-repeat for d-pad / volume
        elif e.isAutoRepeat() and name not in _REMOTE_REPEAT:
            return False

        if name and self.state.remote_ready:
            # Space while casting: play/pause is more useful than OK; nothing plays: Space = OK (select).
            # P and the keyboard's own play key are what they say in both
            if name == "play_pause":
                if self.state.panel != "casting" and k == Qt.Key.Key_Space:
                    return self._remote_key("ok")
                self.state.play_pause()
                return True
            if name in ("ffwd", "rewind") and self.state.panel == "casting":
                self.state.seek(SEEK if name == "ffwd" else -SEEK)
                return True
            return self._remote_key(name, e.isAutoRepeat())

        if name == "mute" and VK.mute_way(self.state):
            return self._remote_key(name)
        # No remote paired yet — keep cast transport on the arrow keys / space
        if self.state.panel == "casting" and not e.isAutoRepeat():
            if k in (Qt.Key.Key_Left, Qt.Key.Key_Comma):
                self.state.seek(-SEEK); return True
            if k in (Qt.Key.Key_Right, Qt.Key.Key_Period):
                self.state.seek(SEEK); return True
            if k in (Qt.Key.Key_Space, Qt.Key.Key_MediaTogglePlayPause, Qt.Key.Key_MediaPlay):
                self.state.toggle_play(); return True
        return False
    # Russian layout: the key labelled A types «ф», B → «и», C → «с», D → «в», E → «у», F → «а»
    _RU_KEYS = str.maketrans("фисвуаФИСВУА", "ABCDEFABCDEF")

    def _pin_changed(self, t):
        clean = "".join(ch for ch in t.translate(self._RU_KEYS).upper() if ch in "0123456789ABCDEF")[:6]
        if clean != t:
            self.pin_edit.blockSignals(True)
            self.pin_edit.setText(clean)
            self.pin_edit.blockSignals(False)
        self.pin_ok.setEnabled(len(clean) == 6)

    def _pin_key(self, ch):
        t = self.pin_edit.text()
        self.pin_edit.setText(t[:-1] if ch == "⌫" else (t + ch)[:6])
        if len(self.pin_edit.text()) == 6 and ch != "⌫":
            QTimer.singleShot(150, self._pin_submit)

    def _pin_submit(self):
        code = self.pin_edit.text().strip().upper()
        if len(code) == 6:
            self.state.atv.finish_pairing(code)

    def _toggle_type(self):
        """Keyboard icon: show/hide the type-on-TV field (Android TV Remote sendText)."""
        if self.type_edit.isVisible():
            self._hide_type()
        else:
            self._show_type()

    def _tv_field(self, info):
        """The TV opened a text field, changed its text or closed it (State.tv_field). While the
        panel is open the type field appears by itself with the TV's text in it and the keyboard
        types there at once, eyes on the TV; it goes when the TV's field goes."""
        e = self.type_edit
        if info is None:
            self._type_shut = False
            if self._type_auto and e.isVisible():
                self._hide_type()
            return
        if not self.on_screen() or self._view is not None or not self.state.tv_types_live():
            return
        if not e.isVisible():
            if self._type_shut:
                return
            self._show_type(auto=True)
        # the TV's text into the field (typed there with its own remote, or what a search put in),
        # but never over letters still on their way: only once the TV has all that was typed here
        e.setEchoMode(e.EchoMode.Password if info.get("password") else e.EchoMode.Normal)
        mine = info["n"] == self.state.atv._typed if "n" in info else info.get("want") in (None, e.text())
        if info.get("settled") and mine:
            e.follow(info["value"])
        self._type_say()

    def _show_type(self, auto=False):
        self._type_auto = auto
        f = self.state.tv_field
        self.state.tv_typed_done()
        self.type_edit.setText(f["value"] if f and self.state.tv_types_live() else "")
        self.type_edit.setEchoMode(QLineEdit.EchoMode.Password if f and f.get("password") else QLineEdit.EchoMode.Normal)
        self._type_ip = self.state.ip
        self.type_edit.show()
        self.type_head.show()
        self.type_edit.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self._type_say()
        self._ungrab_keys()
        self._update_keyhook()
        self.kb_btn.set_accent(True)
        QTimer.singleShot(0, self.place)

    def _hide_type(self):
        self._type_shut = self.state.tv_field is not None     # closed by hand: not opened again for this field
        self._drop_type()
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self._grab_keys()
        self._update_keyhook()
        QTimer.singleShot(0, self.place)

    def _drop_type(self):
        self.state.tv_typed_done()                 # what is on the TV stays there
        self._type_auto, self._type_ip = False, None
        e = self.type_edit
        e._later = None
        e.clear()
        e.clearFocus()
        e.setEchoMode(e.EchoMode.Normal)
        for w in (e, self.type_head, self.type_note):
            w.hide()
        self.kb_btn.set_accent(False)

    def _type_cut(self):
        """The link broke while typing. What the TV has of it isn't known, and it must not go twice."""
        e = self.type_edit
        if e.isHidden():
            return
        e._later = None
        if e.text():
            e.clear()
            if not self.state.last_error:
                self.state._set(last_error="Связь с ТВ прервалась. FlingPort переподключится сам.")

    def _type_focus(self, here: bool):
        if not here:
            self.state.atv.type_left()             # letters still waiting for the link are not sent later
        self._type_say()

    def _type_say(self):
        """Over the field: the TV that gets the letters and whether they go there now; under it, a limit."""
        s, e = self.state, self.type_edit
        if e.isHidden():
            return
        here = e.hasFocus()
        self.type_on.setText("Печать на ТВ:" if here else "Щёлкните поле:")
        self.type_name.setText(TA.clean_name((s.device or {}).get("name") or ""))
        note = "" if s.tv_takes_text() else "Этот ТВ не принимает текст. Наберите его стрелками на экранной клавиатуре ТВ."
        if not note and s.tv_field is None:
            note = s.own_hint(e.text())
        if not note and (s.tv_field or {}).get("doubt"):
            note = "ТВ не подтвердил ввод. Проверьте на его экране: не все приложения принимают текст."
        if not note and not s.tv_types_live():
            note = "Текст уйдёт на ТВ по Enter."
        if note != self.type_note.text() or self.type_note.isHidden() == bool(note):
            self.type_note.setText(note)
            self.type_note.setVisible(bool(note))
            QTimer.singleShot(0, self.place)

    def _type_live(self, t):
        """Each letter goes to the TV as it is typed, when the paired remote can carry it."""
        line = KB.clean(t)
        if line != t:                              # a pasted line break
            at = KB.utf16(KB.clean(self.type_edit.before()))
            self.type_edit.setText(line)
            self.type_edit.setCursorPosition(min(at, KB.utf16(line)))
        self.state.tv_typed(line)
        self._type_say()

    def _type_submit(self):
        s = self.state
        t = self.type_edit.text()
        if s.tv_types_live():
            # the TV has the text already (the last letters now): Enter is the TV's Enter, which
            # searches or goes on, as on its own keyboard. A TV that reports its field closes it
            # (the type field follows) or says what it holds next; one that reports nothing starts
            # from an empty field.
            s.tv_typed(t)
            s.tv_type_enter()
            if s.tv_field is None and not s.own_app():      # an own keyboard: the line stays, it may be needed again
                self.type_edit.clear()
            return
        if not t or s.tv_text(t, whole=True) is not False:      # not sent: it stays, to be sent again
            self.type_edit.clear()

    def _escape(self):
        if WD.cancel_active() or ACCESS.WK.leave_field():
            return
        if self._picking():
            self._picker_toggle(False)
            return
        if self._view is not None:
            self.close_view()
            return
        if getattr(self, "type_edit", None) and self.type_edit.isVisible():
            self._hide_type()
            return
        if self.kb_help.isVisibleTo(self):     # what the keys do, first; the next Esc closes the panel
            self._kb_help(False)
            return
        if self.grid_box.edit:                 # the apps are being arranged
            self.grid_box.set_edit(False)
            return
        if self.state.yt_pairing == "entry":
            self._yt_cancel()
            return
        if self.tray_missing():                # no tray to bring the panel back: Esc quits
            QApplication.quit()
            return
        self.hide()

    def _yt_entry(self):
        self.state.yt_pairing = "entry"
        self.state.changed.emit()
        QTimer.singleShot(0, self.yt_edit.setFocus)

    def _yt_submit(self):
        code = re.sub(r"\D", "", self.yt_edit.text())
        if len(code) < 10:
            self.state._set(last_error="Код YouTube — это 12 цифр с экрана ТВ.")
            return
        self.yt_edit.clear()
        self.state.yt_link(code)

    def _yt_cancel(self):
        self.state.yt_pairing = "idle"
        self.state.changed.emit()

    def _refresh_now(self):
        self.state.lounge.command("get_now_playing")
        self.state.refresh()
        for a in (self.c_art, self.browse.art, self.mini.art):
            a.busy = lambda: self.state._refreshing

    def _open_screen(self):
        """Click on the cover: the LIVE section."""
        self.go_live()

    def go_live(self):
        """The LIVE section: on Windows the panel grows into the LIVE window; elsewhere
        scrcpy's own window opens."""
        s = self.state
        self._glide_end(now=True)                  # the morph starts from the panel's real box
        if not P.IS_WIN:
            if s.screen.running("screen"):
                self.hide()
                s.screen.bring_forward()
            else:                                  # the panel stays until there is a picture, or says why not
                s.screen.open("screen", on_started=lambda *_: self.hide())
            return
        w = getattr(s, "_live", None)
        if w is not None and w.isVisible():
            self.hide(); w.raise_(); w.activateWindow()
            return
        if w is None:
            w = s._live = LiveWindow(s)
        if ST.holds(self):                         # Studio stays, LIVE opens beside it
            open_live(s)
            return
        w.show_from(self)

    def open_setup(self):
        # One Connect TV window; close the help guide so they don't stack
        if getattr(self, "_help", None):
            self._help.hide()
        if not hasattr(self, "_setup"):
            self._setup = SetupWindow(self.state)
            self.state._setup_ref = self._setup
        # a window of its own, like Settings: it is taller than the panel can grow on a small
        # screen, and in the panel's place its lower cards were cut off
        w = self._setup
        if self._view is w:
            self.close_view(animate=False)
        w.show(); w.raise_(); w.activateWindow()

    def check_connection(self):
        """«Проверить подключение»: opens the window and checks the chosen TV now (fling_linkcheck)."""
        return fling_linkcheck.open_for(sys.modules[__name__], self)

    def _pair_row(self) -> tuple:
        """(the pairing row stands in the panel, the TV forgot this PC)"""
        # The TV forgot this PC (reset / update) while ADB still sends the keys: the remote looks
        # fine, but apps' names, the TV's volume and voice are gone — keep "Pair" on
        # screen (the error says to press it), without the first-time hint around it.
        s = self.state
        sv, ready = SV.is_sv(s.device), s.remote_ready
        forgot = bool(ready and not s.tv_paired and not sv and s.atv.forgotten(s.ip))
        declined = s.ip in (s.conf.get("pair_not_needed") or [])
        # "Not needed" hides the offer, but not after the TV forgot this PC: the error says to pair
        # no TV chosen: nothing to pair with or to turn on (the footer's "Select" is the way)
        return (s.panel != "setup" and bool(s.device) and s.tv_pairing in ("idle", "failed") and (not ready or forgot)
                and not s.bt_setup and not sv and (forgot or not declined)), forgot

    def _yt_ask(self) -> bool:
        """"Link YouTube" stands under what plays: the TV doesn't tell what it is."""
        s = self.state
        return (not (s.lounge.is_linked and s.yt_here) and s.yt_pairing == "idle" and s.status.get("app") == "YouTube"
                and bool(s.cast_stuck or not s.status.get("title") or not s.status.get("duration")))

    def _no_ext(self):
        self.state.conf["ext_no"] = True
        save_conf(self.state.conf)
        self.state.changed.emit()

    def _hide_tabs(self):
        self.state.conf["hide_tabs"] = True
        save_conf(self.state.conf)
        self.state.changed.emit()

    ADB_PAD = (   # (action, icon, label): the green Android's keys, same icons as Connect TV
        ("screenshot", "camera", "Снимок"), ("screen", "tv", "Экран"),
        ("settings", "gear", "Настройки ТВ"), ("apps", "apps", "Приложения"),
        ("devopts", "code", "Разработчик"), ("force_stop", "app_x", "Закрыть"),
        ("apk", "install", "APK"), ("console", "terminal", "Консоль"),
        ("tvtweaks", "bolt", "Оптимизация"), ("disconnect", "unlink", "Отключить ADB"),
        ("reboot", "power", "Перезагрузка"),
    )

    def _adb_pad_build(self):
        pad = QWidget(); pad.setObjectName("adbpad")
        pad.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        pad.setStyleSheet(f"QWidget#adbpad{{background:{Theme.css(T.surface1)};border-radius:10px}}")
        g = QGridLayout(pad); g.setContentsMargins(3, 6, 3, 6); g.setHorizontalSpacing(2); g.setVerticalSpacing(2)
        for i, (act, ic, title) in enumerate(self.ADB_PAD):
            b = QToolButton()
            b.setText(tr(title)); b.setToolTip(tr("Закрыть приложение" if act == "force_stop" else title))
            danger = act == "reboot"
            b.setIcon(line_icon(ic, 17, T.red if danger else T.fg_a(0.8))); b.setIconSize(QSize(17, 17))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            f = font(9.5)
            for wide in range(100, 69, -3):                         # 82 px a key at the small key size; Linux' fonts are wider
                f.setStretch(wide)                                  # than Windows', and those of some scripts don't narrow
                if QFontMetrics(f).horizontalAdvance(b.text()) <= 80:           # as asked: measured each time
                    break
            b.setFont(f)
            b.setFixedHeight(46)
            b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setStyleSheet(f"QToolButton{{border:none;border-radius:8px;padding:3px 0 2px 0;background:transparent;"
                            f"color:{Theme.css(T.red if danger else T.fg_a(0.75))}}}"
                            f"QToolButton:hover{{background:{Theme.css(T.tonal)};color:{Theme.css(T.on_tonal)}}}"
                            f"QToolButton:pressed{{background:{Theme.css(T.primary)};color:{Theme.css(T.on_primary)}}}")
            b.clicked.connect(lambda _=False, a=act: self._adb_pad_do(a))
            # three in a row: with four, the longer names ("Отключить ADB", "Оптимизация") were cut
            # at the small and medium key sizes (tests/test_text_fits.py)
            g.addWidget(b, i // 3, i % 3)
        for c in range(3):
            g.setColumnStretch(c, 1)
        return pad

    def _adb_pad_do(self, act):
        if act == "screen":
            self.state.screen.toggle(act)
        elif act == "tvtweaks":
            tvtweaks().open_window(self.state)
        elif act in ("console", "apk", "reboot"):
            adb_tool(self.state, act, self)
        else:
            adb_tool(self.state, act)

    def _adb_pad_toggle(self, show=None):
        on = not self.adb_pad_box.isVisible() if show is None else show
        if on and self.adb_pad is None:
            self.adb_pad = self._adb_pad_build()
            self.adb_pad_box.layout().addWidget(self.adb_pad)
        was = self.adb_pad_box.isVisible()
        self.adb_pad_box.setVisible(on)
        if self.isVisible():
            if on and not was:
                fade_in(self.adb_pad_box)
            QTimer.singleShot(0, self.place)
            if on:
                QTimer.singleShot(0, self._adb_pad_reveal)

    def _adb_pad_reveal(self):
        """A panel taller than the screen: scroll so the opened keys and the footer below them show."""
        sb = self.scroll.verticalScrollBar()
        sb.setValue(min(sb.maximum(), self.adb_pad_box.mapTo(self.body, QPoint(0, 0)).y()))

    def open_view(self, w):
        """Show FlingPort window `w` in place of the panel: the panel grows to the window's size
        (right and bottom edges stay), the window slides in; ← or Esc goes back."""
        if self._view is w:
            return
        if self._view_closing is not None:           # the last one is still sliding out: let it go now,
            self._view_closing()                     # or its end would hide this one
        if self._view_anim is not None:
            self._view_anim.stop()
        self._glide_end(now=True)
        self.notice.closing()                        # out of sight from here on
        size = getattr(w, "_view_size", None)
        if w.isWindow():
            hint = w.sizeHint()
            size = QSize(max(w.width(), hint.width(), 360), max(w.height(), min(hint.height(), 700)))
            w._view_size, w._own_size = size, w.size()
            w.setWindowFlags(Qt.WindowType.Widget)
        if self._view_box is None:
            box = self._view_box = QWidget(self)
            box.setObjectName("viewbox")
            box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            box.setStyleSheet(f"QWidget#viewbox{{background:{Theme.css(T.bg)};border-radius:{PANEL_R}px}}")
            bl = QVBoxLayout(box); bl.setContentsMargins(0, 0, 0, 0); bl.setSpacing(0)
            hd = QHBoxLayout(); hd.setContentsMargins(10, 8, 10, 0); hd.setSpacing(8)
            back = KeyButton("left", size=30, on=self.close_view)
            back.setToolTip("Назад  (Esc)")
            hd.addWidget(back)
            hd.addStretch(1)
            bl.addLayout(hd)
            self._view_slot = QVBoxLayout(); self._view_slot.setContentsMargins(0, 0, 0, 0)
            bl.addLayout(self._view_slot, 1)
        if self._view is not None:
            old = self._view
            old.removeEventFilter(self)
            self._view_release(old)
        self._view = w
        self._widgets_show(False)                   # their web views would draw over the window
        w.setParent(self._view_box)
        self._view_slot.addWidget(w)
        w.installEventFilter(self)
        self._ungrab_keys()
        self._update_keyhook()
        av = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        g0 = self.geometry()
        # never less than the window can shrink to, with the "back" row over it and the frame: on a
        # zoomed screen its last rows were below the panel's edge
        W = min(max(size.width(), w.minimumWidth() + 2), av.width() - 16)
        H = min(max(size.height(), w.minimumHeight() + 38 + 2, g0.height()), av.height() - 16)
        x = max(av.left() + 8, g0.right() - W + 1)
        y = max(av.top() + 8, min(g0.bottom() - H + 1, av.bottom() - H - 8))
        end = QRect(x, y, W, H)
        self._view_rect, self._view_held = end, 0     # the size to keep while it is open (resizeEvent)
        self.setMinimumSize(0, 0); self.setMaximumSize(16777215, 16777215)
        box = self._view_box
        w.show(); box.show(); box.raise_()
        if not motion():
            self.setGeometry(end)
            box.setGeometry(1, 1, W - 2, H - 2)
            self.activateWindow()
            w.setFocus()
            return
        self._view_anim = self._view_slide(g0, end, QPoint(g0.width(), 1), QPoint(1, 1))
        self._view_anim.start()
        self.activateWindow()
        w.setFocus()

    def close_view(self, animate=True):
        """The window slides out to the right while the panel shrinks back to its own box under
        it — the same move as open_view, backwards, in the same time and easing."""
        w = self._view
        if w is None:
            return
        self._view = None
        w.removeEventFilter(self)
        box = self._view_box
        if self._view_anim is not None:              # still sliding in: it must not go on resizing the panel
            self._view_anim.stop()

        def done():
            if self._view_closing is not done:
                return
            self._view_closing = None
            if self._view_anim is not None:
                self._view_anim.stop()
            box.hide()
            self._view_release(w)
            self._update_keyhook()
            if self.isVisible():
                self._widgets_show(self._w_want)     # the second window: not over this one sliding out
                self.place()
                self._grab_keys()
        self._view_closing = done
        # set before the widgets come back: a place() would size the panel at once
        self._widgets_show(self.state.panel != "setup")
        if not animate or not self.isVisible() or not motion():
            done()
            return
        end = self._box()[0]
        a = self._view_slide(self.geometry(), end, box.pos(), QPoint(end.width(), 1))
        a.finished.connect(done)
        self._view_anim = a
        a.start()

    def _view_release(self, w):
        """The window `w` leaves the panel's place and is one of its own again, as before open_view:
        its size, and Windows' own choice of a place. It kept the panel's: a row smaller each time
        it was opened (the smallest it can be, after a slide cut short), and at the screen's corner."""
        self._view_slot.removeWidget(w)
        w.hide()
        w.setParent(None)
        w.setWindowFlags(Qt.WindowType.Window)
        w.resize(w._own_size)
        w.move(0, 0)
        w.setAttribute(Qt.WidgetAttribute.WA_Moved, False)

    def _view_gone(self, w):
        """The window in the panel's place was hidden from outside (another one opens): nothing is
        left to slide out, so the panel is back at once and not an empty sheet."""
        if self._view is w and w.isHidden():
            self.close_view(animate=False)

    def _view_slide(self, g0: QRect, g1: QRect, b0: QPoint, b1: QPoint):
        """The panel from g0 to g1 and the view's box from b0 to b1 (in the panel), together."""
        from PyQt6.QtCore import QParallelAnimationGroup
        grp = QParallelAnimationGroup(self)
        for target, prop, v0, v1 in ((self, b"geometry", g0, g1), (self._view_box, b"pos", b0, b1)):
            a = QPropertyAnimation(target, prop)
            a.setDuration(WINDOW_MS); a.setEasingCurve(EASE)
            a.setStartValue(v0); a.setEndValue(v1)
            grp.addAnimation(a)
        return grp

    def resizeEvent(self, e):
        if self._view_box is not None and self._view_box.isVisible() and self._view_closing is None:
            # (sliding out it keeps its size: the window in it is not laid out again every frame)
            self._view_box.resize(self.width() - 2, self.height() - 2)
        super().resizeEvent(e)
        if self.glass:
            LX.blur(self, PANEL_R)
        # With animations off Qt gives the window the remote's size back on the layout's next pass
        # (Qt 6), cutting the list: while a window is shown in the panel, its size is put back —
        # counted, never a tug of war with Qt.
        want = getattr(self, "_view_rect", None)
        if (self._view is not None and want is not None and e.size() != want.size()
                and not self._view_sliding() and self._view_held < 6):
            self._view_held += 1
            QTimer.singleShot(0, self._view_hold)

    def _view_sliding(self) -> bool:
        a = self._view_anim
        return a is not None and a.state() == a.State.Running

    def _view_hold(self):
        want = getattr(self, "_view_rect", None)
        if self._view is not None and want is not None and not self._view_sliding() and self.geometry() != want:
            self.setMinimumSize(0, 0); self.setMaximumSize(16777215, 16777215)
            self.setGeometry(want)

    def _picker_toggle(self, show=None, by=None, search=True):
        """The TV chooser: a popover above "Choose", or over the window `by` that asked for it."""
        if self._tvapps is not None and self._tvapps.isVisible():
            self._tvapps.hide()
        w = self._devices
        if w is not None and w.isVisible():
            if show is not True:
                w.hide()
            return
        # the click that closes it (it is a popup) lands on the button too: not a wish to open it again
        if show is False or (show is None and w is not None and time.monotonic() - w.closed_at < 0.25):
            return
        if w is None:
            D.F = sys.modules[__name__]
            w = self._devices = D.DevicePicker(self.state)
            w.closed.connect(self._picker_closed)
        self._ungrab_keys()
        w.open_by(by or (self._studio if ST.shown(self) else self if not self.isVisible() else self.mini.tools.menu if MINI.on(self.state)
                      else self.dev_name.press if self.state.device else self.switch))
        self._update_keyhook()
        self.state.check_online(force=True)
        if search:
            w.search()

    def _picker_closed(self):
        if self.isVisible():
            self._grab_keys()
        self._update_keyhook()

    def _picking(self) -> bool:
        return any(w is not None and w.isVisible() for w in (self._devices, self._tvapps))

    def open_apps(self, by=None):
        """The chosen TV's own apps (fling_tvapps) at the button that asked for them; again: away."""
        w = self._tvapps
        if w is None:
            w = self._tvapps = TAPPS.AppsSheet(self)
            w.closed.connect(self._picker_closed)
        if w.isVisible() or time.monotonic() - w.closed_at < 0.25:     # the click that closed it lands here too
            w.hide()
            return
        self._ungrab_keys()
        w.open_by(by)
        self._update_keyhook()

    def _outputs_open(self) -> bool:
        """"Other outputs" is unfolded: as left for this box, else as left before that was kept for each
        ("box_volume"), else folded."""
        s = self.state
        mine = ((s.conf.get("tv_prefs") or {}).get(R.tv_id(s)) or {}).get("other_outputs")
        return mine if isinstance(mine, bool) else s.conf.get("box_volume") is True

    def _fold_box_volume(self):
        """The box's own slider, shown or folded away; kept. No volume changes by it."""
        s, now = self.state, not self._outputs_open()
        s.conf.setdefault("tv_prefs", {}).setdefault(R.tv_id(s), {})["other_outputs"] = now
        save_conf(s.conf)
        self.sync()

    def _remote_badge_click(self):
        """Footer remote: connect again with what the TV already allowed, else the setup window."""
        s = self.state
        link = s.remote_link()
        if link in ("off", "err") and SV.is_sv(s.device) and s.sv.remote.state != "denied":
            s.sv.link_up()
        elif link == "off" and not SV.is_sv(s.device) and s.tv_paired:
            s.atv.connect(s.ip)
        elif link != "ok":
            self.open_setup()

    def _adb_badge_click(self):
        """Footer Android: connect if off, otherwise its keys open right in the panel."""
        if self.state.adb_ok():
            self._adb_pad_toggle()
        else:                                       # its ADB step downloads adb too, if there is none
            self.open_setup()

    def apply_layout(self, lay, sync=True):
        lay = self.layout_now = LY.normalize(lay)
        order = tuple(lay["order"])
        if order != self._order:
            self._order = order
            for w in (*self.blocks.values(), *self.slot_hosts.values()):
                self.flow_l.removeWidget(w)
            # the separator between the cast card and the remote sits on the cast card's side that
            # faces the remote (the pairing rows are above them all, under the header)
            at = order.index("cast")
            items = [self.blocks[b] for b in order if b != "cast"]
            if self._side == "off":                     # else it is in the second window (_widgets_show)
                items.insert(at, self.b_cast)
            ids = {w: b for b, w in self.blocks.items()}
            with_slots = [self.slot_hosts["top"]]
            for w in items:
                with_slots.append(w)
                if w in ids:
                    with_slots.append(self.slot_hosts["after:" + ids[w]])
            with_slots += [h for sl, h in self.slot_hosts.items() if h not in with_slots and sl != "bottom"]
            with_slots.append(self.slot_hosts["bottom"])
            for i, w in enumerate(with_slots):
                self.flow_l.insertWidget(i, w)
            cl = self.b_cast.layout()
            cl.removeWidget(self.sep_remote)
            cl.insertWidget(-1 if at == 0 else 0, self.sep_remote)
        k = LY.key_scale(lay)
        self._set_width()
        if (k, lay["pad"]) != self._scale:
            self._scale = (k, lay["pad"])
            for b in self.modes.findChildren(KeyButton):
                if not isinstance(b.parent(), DPadRing):
                    b.set_scale(k)
            for b in self.modes.findChildren(KeyPill):          # the word keys beside them: as tall
                if b.property("baseH"):
                    b.setFixedHeight(round(b.property("baseH") * k))
            for ring in self.modes.findChildren(DPadRing):
                ring.set_scale(LY.ring_scale(lay))
        self.modes.pin(lay["pad"])
        self.grid_box.set_layout(lay["tiles"], {"s": 22, "m": 24, "l": 30}[lay["keys"]])
        self._quick_show()
        self.widgets.place()
        if sync:
            self.sync()

    def _set_width(self):
        """The window goes with the size of its keys; with the menu in it, not narrower than that."""
        w = LY.panel_width(self.layout_now)
        if MINI.on(self.state):
            w = MINI.W[self.layout_now["keys"]]
        elif self._side == "off":
            w = max(w, LY.PANEL_W["m"])
        if w != self.body_w:
            self.body_w = w
            self.body.setFixedWidth(w)
        self.modes.mouse_pad.setFixedSize(w - 24, 150)

    def _show_blocks(self):
        hidden = self.layout_now["hidden"]
        for b, w in self.blocks.items():
            if b == "cast":
                continue                          # the idle and casting cards follow the layout in sync
            # the "Helper on the TV" consent row stays reachable while the apps are hidden
            keep = b == "apps" and self.grid_box.ask.isVisibleTo(self.grid_box)
            on = self._ctl_on or (b == "volume" and getattr(self, "_vol_on", False))
            w.setVisible(on and (b not in hidden or keep))
        self.widgets.place()

    def slots_on_screen(self) -> set:
        """The places for widgets whose block is in the panel now (the others show at the bottom)."""
        on = {"top", "bottom"}
        for b, w in self.blocks.items():
            if self.flow.isAncestorOf(w) and not w.isHidden():
                on.add("after:" + b)
        return on

    def _quick_show(self):
        """Settings, the theme and Connection: rows in the Studio window, icons in the panel's last row."""
        want = "quick" not in self.layout_now["hidden"] and not self.state.conf.get("compact")
        studio = ST.holds(self)
        self.b_quick.setVisible(want and studio)
        self.foot_tools.setVisible(want and not studio)
        self.setup_row.setVisible(studio)
        extra = not P.IS_WIN and not self.sv_box.isHidden()      # the mirroring row; nothing else is left there
        self.house.setVisible(not self.state.conf.get("compact") and (studio or extra))
        self.house_sep.setVisible(self._side == "off" and not self.house.isHidden())
        self.side.menu_card.setVisible(extra)

    def _theme_menu(self):
        m = QMenu(self)
        fill_theme_menu(m, self.state.conf)
        b = self.foot_theme
        at = b.mapToGlobal(b.rect().topRight())
        m.exec(QPoint(at.x() - m.sizeHint().width(), at.y() - m.sizeHint().height() - 4))

    def toggle_compact(self):
        ST.choose(self, "standard" if self.state.conf.get("compact") else "mini")

    _studio = None                     # the Studio window (fling_studio), made on first use

    def on_screen(self) -> bool:
        """Somebody looks at FlingPort: the panel, or the Studio window its widgets stand in."""
        return self.isVisible() or ST.shown(self)

    def sync(self):
        """The rows for the state now, then the window's place, once: between the full and the
        compact view both the width and the rows change, and placed in between it jumped twice."""
        if self._syncing:                               # asked for by a row on the way
            return self._sync_rows()
        self._syncing, self._due = True, self.mini.tools.isHidden() == MINI.on(self.state)
        try:
            self._sync_rows()
        finally:
            self._syncing = False
        if self._due:
            if self.isVisible() and self._view is None:     # the height counts what was shown or hidden just now
                settle = lambda: QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest.value)
                settle()
                self._box()                             # the rows at the new width; the app tiles wrap by it
                settle()
            self._widgets_show(self._w_want)
            if self.isVisible() and self._view is None:
                self.place()

    def _strip(self) -> bool:
        """What plays and its keys stand in the panel: the window that has them is closed, and there is no
        remote with a Pause of its own (over a remote every film moved its keys down)."""
        s = self.state
        return (self._side == "closed" and s.panel == "casting" and not s.remote_ready and not ST.holds(self)
                and "cast" not in self.layout_now["hidden"])

    def _mini_look(self, compact: bool):
        """The rows both views share, spaced for the one on the screen."""
        self.corner.setVisible(not compact)
        self.foot_sep.setVisible(not compact)
        for w in (self.switch, self.switch_box):        # else the name opens the list, with ▾
            w.setVisible(not compact and not ST.holds(self) and not self.state.device)
        self.mini.setVisible(compact or self._strip())
        self.mini.tools.setVisible(compact)
        self.kb_mini.setVisible(compact and bool(self.state.device))
        self.kb_help_box.setVisible(not compact or not self.kb_help.isHidden())     # its margins, else
        self.kb_help_type.setVisible(not compact)       # the text field is in the full view
        self.dev_name.set_tail("" if ST.holds(self) else " ▾")
        self._foot_l.setContentsMargins(EDGE_TEXT, 3, EDGE_KEY - FootBtn.PAD, 5)
        # the small footer holds the TV's name and three tools in 282 px: the gaps give way to the
        # name ("Living r… ▾" beside empty gaps), and with no TV chosen there is nothing for LIVE
        # to show, so "No TV selected" gets its place and is whole in the longer languages too
        self._foot_l.setSpacing(4 if compact else 6)
        self.mini.tools.layout().setSpacing(0 if compact else 2)
        self.mini.tools.live.setVisible(bool(self.state.device))
        # full view: as tall as the slider's row, so a TV that stops telling its level moves nothing
        self.vol_keys.layout().setContentsMargins(EDGE_KEY, 8 if compact else 4, EDGE_KEY, 0 if compact else 2)
        for row in (self.r_vol, self.r_vol_box):
            row.layout().setContentsMargins(14, 8, 14, 0 if compact else 4)
        self._set_width()

    def _sync_rows(self):
        s = self.state
        panel = s.panel
        compact = MINI.on(s)
        self._mini_look(compact)
        self.offers.sync()                 # before the rows: whose turn it is
        self.setup.setVisible(panel == "setup")
        self._widgets_show(panel != "setup" and self._view is None)
        self.casting.setVisible(panel == "casting" and "cast" not in self.layout_now["hidden"])
        idle = panel.startswith("idle") and "cast" not in self.layout_now["hidden"] and (compact or DK.sends(s))
        if not idle:
            self.idle.hide()
        self.browse.sync()

        if panel == "casting":
            st = s.status
            art = cover_url(st)
            self.c_art_box.setVisible(not compact)       # the compact view has its own card (fling_mini)
            self.c_text.setVisible(not compact)
            self.c_open.sync()
            if compact:
                pass                                     # one cover loads: the one on the screen
            elif s.cast_stuck:
                # stale Cast session: its cover/title are from long ago — don't show them
                self.c_art.set_url(None)
                self.c_title.setText(tr(f"{app_name(s.tv_app) or st.get('app') or 'YouTube'} на ТВ"))
                self.c_host.setText(tr("ТВ не сообщает, что играет. Свяжите YouTube ниже: появятся обложка, название и время."), lines=4)
            else:
                self.c_art.set_url(art)
                self.c_title.setText(st.get("title") or tr("Воспроизводится"))
                self.c_host.setText(st.get("subtitle") or st.get("app") or "", lines=1)
            # no time is known then: no dead 0:00 bar
            self.c_prog_box.setVisible(not compact and not s.cast_stuck and not (st.get("tvm") and st.get("elapsed") is None))
            self.c_art.dim = False
            self.c_prog.set_value(s.progress)
            self.c_el.setText(s.elapsed_label); self.c_rem.setText(s.remaining_label)
            self.c_play.setText("Пауза / Играть" if s.cast_stuck else ("Пауза" if s.is_playing else "Играть"))
            self.c_vol.sync()
            linked = s.lounge.is_linked and s.yt_here
            self.yt_row.setVisible(self._yt_ask())
            self.yt_box.setVisible(not linked and s.yt_pairing in ("entry", "linking"))
            self.yt_row.setText("Связать с YouTube" if compact else "Связать с YouTube, чтобы видеть, что играет")
            busy = s.yt_pairing == "linking"
            self.yt_ok.setVisible(not busy); self.yt_cancel.setVisible(not busy); self.yt_wait.setVisible(busy)
            self.yt_edit.setEnabled(not busy)
            self.c_prev.setVisible(s.yt_live); self.c_next.setVisible(s.yt_live)
        elif panel.startswith("idle"):
            # the Cast volume: not on Samsung, and not beside the remote's own (one_vol below)
            cast_vol = (not s.tv_paired and not SV.is_sv(s.device)
                        and not (panel != "setup" and s.tv_pairing in ("idle", "failed") and s.remote_ready))
            cast_vol = cast_vol and bool(s.device)          # no TV: no volume to set
            self.i_vol.setVisible(cast_vol)
            self.i_vol.sync()
            self.i_queue.sync()
            self.i_vol_sep.setVisible(cast_vol and not compact and not self.i_queue.isHidden())
            self.idle.setVisible(idle and (cast_vol or not self.i_queue.isHidden()))      # else nothing to say here

        p = s.tv_pairing
        show_remote = panel != "setup"
        # Every row is shown or hidden once per pass. One shown here and hidden further down took
        # its place for a moment, and a repaint in between made the whole panel twitch.
        # the pairing rows stay in the compact view: without them it showed nothing to do
        rows_on = show_remote
        self.r_starting_box.setVisible(rows_on and p == "starting")
        pin_on = rows_on and p in ("pin", "verifying")
        if pin_on != self.r_pin.isVisibleTo(self):
            self.r_pin.setVisible(pin_on)
            QTimer.singleShot(0, self._update_keyhook)    # the code field takes the keyboard, the strip goes
        verifying = p == "verifying"
        self.pin_edit.setEnabled(not verifying)
        self.pin_ok.setVisible(not verifying)             # Cancel stays: nothing is locked while the TV thinks
        self.pin_wait.setVisible(verifying)
        self.pin_ok.setEnabled(len(self.pin_edit.text().strip()) == 6)
        idle_like = p in ("idle", "failed")
        ready = s.remote_ready
        sv = SV.is_sv(s.device)                       # Samsung / Miracast: no Google TV pairing
        self.sv_box.setVisible(sv and not P.IS_WIN)
        sv_wait = rows_on and sv and not ready and bool(s.device)
        self.r_sv_wait.setVisible(sv_wait)
        if sv_wait:
            self.r_sv_state.setText(tr(s.sv.status_text()))
            self.r_sv_wake.setVisible(s.device.get("kind") in ("samsung", "webos", "roku", "philips")
                                      and s.sv.remote.state not in ("ready", "waiting", "connecting"))
            for w in (self.r_sv_setup, self.r_sv_mirror):     # under the remote already: once is enough
                w.setVisible(self._side != "off" or compact)
        pair_row, forgot = self._pair_row()
        self.r_setup.setVisible(pair_row)
        pairs = bool(s.device) and s.device_kind(s.device) != "chromecast"   # a Chromecast, a speaker: nothing to pair
        self.r_setup_pair.setVisible(pairs)
        self.r_setup_no.setVisible(not forgot and pairs)
        self.r_setup_hint.setVisible(not ready and pairs and p != "failed")
        self.r_setup_wake.setVisible(not ready and panel != "casting" and DK.can_wake(s))     # it sends a page: what plays would end
        self.r_bt.setVisible(rows_on and idle_like and not s.tv_paired and s.bt_setup)
        if s.bt.get("connected"):
            self.r_bt_state.setText(f"✓ Подключено: {s.bt.get('peer') or 'ТВ'}")
        elif s.bt.get("pairing"):
            self.r_bt_state.setText("⏳ «FlingPort Remote» виден телевизору — ждёт подключения (3 мин).")
        elif not s.bt.get("running"):
            self.r_bt_state.setText("Служба Bluetooth-пульта не запущена.")
        else:
            self.r_bt_state.setText("Окно сопряжения закрылось — нажмите «Подключить как Bluetooth-пульт» ещё раз.")
        self._ctl_on = rows_on and not compact and idle_like and ready
        # the compact view keeps the volume, as Settings say ("what plays, volume and the TV"):
        # the cards drop their own volume for the remote's (one_vol below), which was hidden there
        # no remote (a Chromecast, not paired): the volume is in the second window, or here while it is closed
        cast_vol_here = self._side == "closed" and not ready and not sv and bool(s.device) and idle_like and show_remote
        self._vol_on = show_remote and idle_like and ready or cast_vol_here
        self._show_blocks()
        # Samsung not connected yet: no remote section to set apart (it left a double separator
        # above "Mirror screen")
        self.sep_remote.setVisible(rows_on and not compact and not (sv and not ready) and self._side == "off")
        # one volume control: with the remote's own (slider or − / +) on screen, the casting card
        # and the idle card show no second one for the same TV (YouTube started, ADB-only remote…)
        one_vol = show_remote and idle_like and ready
        # a Samsung & co that told no level: no slider with a number nobody gave
        self.c_vol.setVisible(not one_vol and (not SV.is_sv(s.device) or tv_volume_known(s) is not None))
        if one_vol and not panel.startswith("idle"):   # the idle card's own pass has seen to it above
            self.i_vol.hide()
            self.i_vol_sep.hide()
        bt_only = ready and not s.tv_paired and not s.adb_ok() and not sv
        self.grid_box.setVisible(not bt_only and R.apps_shown(s))   # apps open over the network remote or ADB
        self.grid_box.sync()
        self.modes.sync(bt_only)
        self._dpad["play_pause"].setVisible(R.CAPS.state(s, "media") != "no")
        self.r_more.setVisible(not bt_only)
        self.r_now._elide()                          # nothing on the TV: "More" still has the caption beside it
        self.r_sleep.sync()
        self.r_sleep_alone.sync()
        if not show_remote or self.r_sleep.isVisibleTo(self):
            self.r_sleep_alone.hide()
        # the output that is heard first, another one under "Other outputs" (see the block above)
        asked = volume_asked(s)                    # the same row, "…" until the TV answers
        tv_vol = tv_volume_known(s) is not None or asked or cast_vol_here
        boxv = s.tva.box_volume()
        steps = not tv_vol and s.tva.mode() == "keys"               # the TV behind the box takes − / + only
        both = boxv is not None and (tv_vol and s.tva.active() or steps)
        box_only = not tv_vol and not steps and boxv is not None
        self.r_vol.setVisible(tv_vol)
        unfolded = self._outputs_open()
        self.r_vol_box.setVisible(box_only or both and unfolded)
        aim = s.tva.box_aim() if boxv else None
        box_lvl = aim if aim is not None else int(boxv["level"]) if boxv else 0
        note = ""
        if both and box_lvl < int(boxv["max"]):
            note = f"Приставка: {box_lvl} из {int(boxv['max'])} — звук тише"
        elif box_only and s.tva.silent() is True:
            note = "ТВ не отвечает — ползунок меняет громкость приставки"
        self.vol_note_text.setText(note)
        self.vol_note.setVisible(both or bool(note))
        self.vol_fold.setVisible(both)
        self.vol_note_text.setVisible(not both)
        named = lambda d: re.sub(r"^\[TV\]\s*", "", (d or {}).get("name") or "").strip()     # "[TV] Samsung Q80"
        box = named(s.device) or s.ip or ""
        main = box if box_only else named(s.tva.tv()) or tr("Телевизор")
        avr = s.tva.audio_system() if s.tva.mode() != "cec" else None
        through = (avr.get("name") or "HDMI") if isinstance(avr, dict) and avr.get("active") else ""
        self.vol_tv.setVisible(both or box_only and bool(note) or bool(through) and (tv_vol or steps or box_only))
        self.vol_tv.setText(trf("{name} · звук идёт через «{avr}»", name=main if both or box_only else box, avr=through) if through else main)
        self.vol_tv.setToolTip(tr("Звук идёт через «%s»: его громкость — по HDMI-CEC.") % through if through else "")
        for row, name in ((self.r_vol, main if both else ""), (self.r_vol_box, box)):
            row.slider.setAccessibleName(tr("Громкость") + (f": {name}" if name else ""))
        if both:
            other = trf("Другие выходы · {name}", name=box)
            self.vol_fold.show_as(other if unfolded else f"{other}: {round(100 * box_lvl / (int(boxv['max']) or 1))}%", unfolded)
            self.vol_fold.setToolTip(note)
        self.vol_note.layout().setContentsMargins(14, 2 if both else 0, 8, 0 if both and unfolded else 4)      # its word ends at 14 too
        self.r_vol.layout().setContentsMargins(14, 1 if both else 8, 14, 4)
        self.r_vol_box.layout().setContentsMargins(14, 0 if both else 8, 14, 4)
        if box_only or both:
            self.r_vol_box.sync()
        self.vol_keys.setVisible(not tv_vol and not box_only)       # beside the box's slider they moved another output
        (self.r_vol if tv_vol else self.vol_keys).sync()
        self.kb_btn.setVisible(True)
        if bt_only:
            self.r_now.setText(f"Bluetooth-пульт · {s.bt.get('peer') or 'ТВ'}")
            self.r_now.setVisible(True)
        elif sv:
            self.r_now.setText(s.sv.status_text())
            self.r_now.setVisible(True)
        elif ready and not s.tv_paired:            # keys go over ADB: the TV doesn't report its app
            self.r_now.setVisible(False)
        if self.type_edit.isVisible() and not ready or \
                not self.type_edit.isHidden() and self._type_ip not in (None, s.ip):
            self._hide_type()                      # no way to type now, or another TV: the text was for the last one
        self._type_say()
        self.r_fail_box.setVisible(rows_on and p == "failed")
        self.r_fail.setText(s.tv_pairing_msg)
        if p not in ("pin", "verifying") and self.pin_edit.text():
            self.pin_edit.clear()                  # a code that didn't match: the TV shows a new one, for an empty field
        self.r_power.setToolTip({True: "Выключить", False: "Включить"}.get(s.tv_on, "Питание")
                                if s.tv_paired else "Питание")
        if s.tv_paired:
            sub = ("ТВ не отвечает" if s.tv_status(s.device) is False and s.tv_on is not False else
                   on_tv(s.tv_app) if s.tv_app else "ТВ выключен" if s.tv_on is False else "")
            self.r_now.setText(sub, {"ТВ не отвечает": ("Не отвечает",), tr("Главный экран"): ("Главная" if LANG == "ru" else "Домой",)}.get(sub, ())); self.r_now.setVisible(bool(sub))
            on = s.tv_voice
            self.mic.setIcon(glyph("mic_fill" if on else "mic", 14, T.red if on else T.on_tonal))
            if getattr(self, "_mic_on", None) is not on:  # a new style sheet re-styles the button: only on a change
                self._mic_on = on
                bg = QColor(T.red); bg.setAlphaF(0.15)
                if on:
                    self.mic.setStyleSheet(f"QPushButton{{border:none;border-radius:{key_radius(self.mic.height()):.0f}px;"
                                           f"color:{Theme.css(T.red)};"
                                           f"background:{Theme.css(bg)}}}")
                else:
                    self.mic.set_accent(False)           # back to the painted tonal pill
            self.mic.setToolTip("Остановить голосовой поиск" if on else "Голосовой поиск")
            self.listening.setVisible(on)
        else:                                      # no voice search without the network remote
            self.listening.setVisible(False)

        self.notice.error(tr(s.last_error) if s.last_error else None)
        walled = FW.said(s.last_error)
        self.keys_row.setVisible(bool(KV.VAULT.error))
        if s.last_error and s.last_error != getattr(self, "_err_shown", None):
            # a message is a hint, not a state: it goes away by itself after 10 s, a long one later
            def fade(msg=s.last_error):
                if s.last_error == msg:
                    s._set(last_error=None)
            QTimer.singleShot(90000 if walled else max(10000, 100 * len(s.last_error)), fade)     # steps to follow, not a hint
        self._err_shown = s.last_error

        if compact or self._strip():
            self.mini.sync(strip=not compact)
        self.corner.sync(self._side, panel == "casting")
        self.side.cast_card.setVisible(not (self.casting.isHidden() and self.idle.isHidden()))
        self.deck.sync()
        self._quick_show()
        # what plays: one row of round keys (⏮ ⏪ ⏯ ⏩ ⏭ ■ ▶TV) like the remote's, the words in the
        # tooltips — the five rows and "Cast this tab / Stop" took half the panel while YouTube plays
        self.c_rows.setVisible(False)
        self.c_tail.setVisible(False)
        tabs_on = not s.conf.get("hide_tabs")            # Settings → General → Browser tabs
        self.c_cast.setVisible(tabs_on)
        c = self.widgets.cards.get(BC.NAME)              # ▶TV: cast this tab instead; its card has the same key
        self.c_bar.keys[-1].setVisible(tabs_on and not (c is not None and c.fit and not c.folded() and self._side != "closed"))
        self.c_bar.setVisible(not compact)
        self.c_bar_prev.setVisible(bool(s.yt_live))       # previous / next: a YouTube queue only
        self.c_bar_next.setVisible(bool(s.yt_live))
        self.c_bar_play.setIcon(glyph("pause" if s.is_playing else "play", 16, T.accent, 2.0))

        on = s.tv_status(s.device)                     # a real check, not just "a TV is selected"
        col = T.green_dot if on is True else T.red_dot if on is False else T.fg_a(0.4)
        self.dot.setStyleSheet(f"background:{Theme.css(col)};border-radius:3px")
        tip = ({True: "В сети", False: "ТВ не отвечает"}.get(on, "Проверяю связь…")
               + "\n" + tr("Выбрать другой ТВ")) if s.device else ""
        dup = bool(s.device) and sum(1 for x in s.devices if x["name"] == s.device["name"]) > 1
        self.dev_name.setText((TA.clean_name(s.device["name"]) + (f" ({s.device['ip']})" if dup else "")) if s.device
                              else tr("Ищу устройства…" if s.scanning else "ТВ не выбран"))
        self.dot.setToolTip(tip)
        cut = self.dev_name.shown() != self.dev_name.text() + self.dev_name.tail       # the whole name then
        away = "" if ST.holds(self) else s.tailnet.footer_text()
        set_tip_verbatim(self.dev_name, "\n".join(x for x in (self.dev_name.text() if cut else "", tr(away), tr(tip)) if x))
        alt = s.suggest
        if alt and s.device:
            whole = tr("«{a}» не в сети — переключиться на «{b}»").replace("{a}", s.device["name"]).replace("{b}", alt["name"])
            fm, room = self.suggest_btn.fontMetrics(), self.body_w - 2 * EDGE_KEY - 20 - 24
            line = whole if fm.horizontalAdvance(whole) <= room else tr("Переключиться на «{b}»").replace("{b}", alt["name"])
            _BTN_TEXT(self.suggest_btn, fm.elidedText(line, Qt.TextElideMode.ElideRight, room))    # names in it: as they are
            _SET_TIP(self.suggest_btn, "" if line == whole else whole)
        if self.suggest_box.isHidden() == bool(alt and s.device):
            self.suggest_box.setVisible(bool(alt and s.device))
            QTimer.singleShot(0, self.place)
        self.wifi_ask.sync()
        self.keep_ask.sync()
        ts_text = s.tailnet.footer_text()
        self.ts_note.setText(ts_text)
        self.ts_note.setToolTip(s.tailnet.footer_tip())
        self.ts_note.setVisible(bool(ts_text) and ST.holds(self))   # no room there: in the name's tooltip
        if ts_text and s.tailnet.online is False:
            self.dot.setStyleSheet(f"background:{Theme.css(T.orange_dot)};border-radius:3px")
        link = s.remote_link()
        self.remote_badge.setVisible(link not in (None, "ok"))     # seen only while it needs a look
        if link is not None and self.remote_badge._state != link:
            self.remote_badge.set_state(link)
        # Keep the footer Android in sync (don't restart the Connected! animation every tick)
        if getattr(self, "adb_badge", None):
            want = "ok" if s.adb_ok() else "off"
            if s.ip != self._adb_badge_ip:           # another TV: the last one's refusal is not this one's
                self._adb_badge_ip = s.ip
                self.adb_badge.set_state(want)
            elif self.adb_badge._state == "run" or self.adb_badge._state == "err" and want != "ok":
                pass
            elif self.adb_badge._state != want:
                self.adb_badge.set_state(want)
            self.adb_badge.setVisible(self.adb_badge._state in ("run", "need", "err") and not SV.is_sv(s.device))
            if want != "ok" and self.adb_pad_box.isVisible():
                self.adb_pad_box.hide()
        self._fade_away(bool(s.device) and s.tv_paired and s.tv_status(s.device) is False and s.tv_on is not False
                        and not s.adb_ok())
        self._fit_foot()
        if self.isVisible():
            QTimer.singleShot(0, self.place)

    def _fade_away(self, away: bool):
        """The TV doesn't answer: its keys look it, as the cards beside them do. They still try when pressed, and
        Power, which can wake the TV, stays bright."""
        for w in (self.modes, self.grid_box, self.kb_btn):
            fx = w.graphicsEffect()
            if away and fx is None:
                fx = QGraphicsOpacityEffect(w)
                fx.setObjectName("away")
                fx.setOpacity(0.45)
                w.setGraphicsEffect(fx)
            elif not away and fx is not None and fx.objectName() == "away":
                w.setGraphicsEffect(None)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.translucent:                         # square, solid panel (RDP, VMs, old drivers)
            bg = QColor(T.bg); bg.setAlphaF(1.0)
            p.fillRect(self.rect(), bg)
        self._frame(p, QRectF(self.rect()))

    def _frame(self, p, rect: QRectF):
        """The panel's background and outline in `rect` (the whole window, or what PanelGlide shows of it)."""
        p.setPen(QPen(T.fg_a(0.16), 1))
        bg = QColor(T.bg)
        bg.setAlphaF(0.86 if self.glass else 1.0)        # what is behind shows only where it is blurred
        p.setBrush(bg)
        r = PANEL_R if self.translucent or not P.IS_LINUX else 0
        p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), r, r)

    def _apart(self):
        """Linux: the desktop has put the second window over the panel, wherever it was asked to stand:
        from now on what it holds is under the remote."""
        if P.IS_LINUX and not self.desk_places and self.isVisible() and self.side.isVisible():
            at = [QRect(w.windowHandle().position(), w.size()) for w in (self, self.side)]
            if at[0].intersects(at[1]):
                print("panel: this desktop places windows itself, one window from now on", flush=True)
                self.desk_places = True
                self._widgets_show(self._w_want)

    def _reveal(self, fade=True):
        self._apart()
        soon(self, 400, self._apart)
        if self.isVisible():
            self.place()
        if getattr(self, "_fade", None) is None:
            self._fade = Tween(self, self.setWindowOpacity, ms=120)
            self._blocks_fx = FadeOnShow(self, [getattr(self, n, None) for n in (
                "casting", "idle", "yt_row", "yt_box", "r_pin", "r_starting_box", "r_fail_box",
                "i_why_box")], self._settled)
        self._fade.v = self.windowOpacity()
        self._fade.to(1.0, now=not fade or not self.isVisible())
        self._unrevealed = False
        if self.side.isVisible():                       # shown with the panel: it comes in with it
            self.side.reveal(fade and self.isVisible())

    def _settled(self):
        f = getattr(self, "_fade", None)
        return (self.isVisible() and self.windowOpacity() > 0.99
                and (f is None or f.state() != QVariantAnimation.State.Running))

    def _refit(self):
        self._fit_queued = False
        if self.isVisible() and self._view is None:
            self._settling = True                        # the layouts have their events: nothing to ask anew (_fit)
            try:
                self.place()
            finally:
                self._settling = False

    _settling = False
    ART_H, ART_LOW = 178, 84           # the cover of what plays: 16:9, and the strip of a low screen
    RING_LOW = .78                     # the arrows on a low screen: a quarter is still over 32 px

    def _fit(self, av, q=1, top=False) -> QSize:
        """The body and its scroll area at their size, and the panel's own: the body's, but never
        taller than the screen (then it scrolls). `q`: the height is kept a multiple of q pixels
        (see _glide_step) by up to q − 1 empty pixels at the edge away from the taskbar — there,
        so that the rows by the taskbar never shift by them."""
        lay = self.body.layout()
        cap = av.height() - 2 * 8 - 2
        if os.environ.get("FLING_PANEL_NO_CAP"):          # README shots: the whole panel
            cap = 100000
        if os.environ.get("FLING_PANEL_CAP", "").isdigit():  # shots of a low screen
            cap = int(os.environ["FLING_PANEL_CAP"])

        def measure():
            lay.activate()
            m = lay.contentsMargins()
            h = lay.heightForWidth(self.body_w) if lay.hasHeightForWidth() else lay.sizeHint().height()
            return max(h, lay.minimumSize().height()) - m.top() - m.bottom()
        # The whole 16:9 cover while the panel fits the screen; on a low screen (1366×768, or
        # 1080p at 150 %) the card would end below the edge with its keys out of sight, so the
        # cover becomes a strip there and the title, the bar and the keys move up into view.
        # Worked out, not tried: a height set here asks for the next fit, so that trying the whole
        # cover each time never came to rest. The layout knows a new height only after its event.
        art = getattr(self, "c_art", None)
        m = lay.contentsMargins()
        for box in (art.parentWidget() if art is not None else None, self.kb_switch.card) \
                if self._side == "off" and not self._settling else ():
            while box is not None and box is not self.body:      # a height set a moment ago, its event still on the way:
                if box.layout() is not None:                     # measured with the last one, the panel took two steps
                    box.layout().invalidate()
                box = box.parentWidget()
        bh = measure()
        # The last row (the TV's name, Connection, Theme, Settings) stays in view on a screen the full view is
        # taller than: it stands under what scrolls there (_foot_move), and the body has that much less room.
        out = self.foot.parentWidget() is self.foot_dock
        if out and MINI.on(self.state):
            out = self._foot_move(False)
            bh = measure()
        fh = sum(max(w.sizeHint().height(), w.minimumHeight()) for w in (self.foot_sep, self.foot) if not w.isHidden())
        if out:
            cap -= fh
        if self._side != "off":                          # the cover is not in the body: always whole
            if art is not None and art.minimumHeight() != self.ART_H:
                art.setFixedHeight(self.ART_H)
        elif art is not None and not self.casting.isHidden() and not self.c_art_box.isHidden():
            whole = bh - art.minimumHeight() + self.ART_H
            want = self.ART_LOW if whole > cap else self.ART_H
            if art.minimumHeight() != want:
                art.setFixedHeight(want)
            bh = whole - self.ART_H + want
        # and the ring of the arrows is smaller there, or the TV's name at the foot was cut (1024×600)
        ring, k = self._ring, LY.ring_scale(self.layout_now)
        low = not self.modes.isHidden() and not self.b_modes.isHidden() and bh + round(ring.base * k) - ring.height() > cap
        want = k * self.RING_LOW if low else k
        if ring.height() != round(ring.base * want):
            ring.set_scale(want)
            w = ring.parentWidget()                      # now, not after their events; a page not shown sends none
            while w is not self.body:
                w.layout().invalidate()
                w.updateGeometry()
                w = w.parentWidget()
            lay.invalidate()
            bh = measure()
        if not out and bh > cap and not MINI.on(self.state):
            out = self._foot_move(True)
            cap -= fh
            bh = measure()
        elif out and bh <= cap:                          # it all fits again: the row goes back to its place
            out = self._foot_move(False)
            cap += fh
            bh = measure()
        pad = self._pad = -bh % q
        if (m.top(), m.bottom()) != ((0, pad) if top else (pad, 0)):
            lay.setContentsMargins(0, 0 if top else pad, 0, pad if top else 0)
            lay.activate()
        bh += pad
        self.body.setFixedHeight(bh)
        h = min(bh, cap)
        sb = self.scroll.verticalScrollBar().sizeHint().width() if bh > cap else 0
        # The bar only on a screen the panel is taller than. Left "as needed", it turned up for a
        # row that had just opened (the text field): the body grows first, the area a moment later,
        # and the bar shown in between stayed painted over the panel's right edge.
        want = Qt.ScrollBarPolicy.ScrollBarAsNeeded if sb else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        if self.scroll.verticalScrollBarPolicy() != want:
            self.scroll.setVerticalScrollBarPolicy(want)
        self.scroll.setFixedSize(self.body_w + sb, h)
        if out:
            self.foot_dock.setFixedSize(self.body_w, fh)
            h += fh
        return QSize(self.body_w + sb + 2, h + 2)

    def _foot_move(self, out: bool) -> bool:
        """The last row under the scrolled body (`out`), or back at the body's end. Says where it is now."""
        if out != (self.foot.parentWidget() is self.foot_dock):
            rows = [(w, w.isHidden()) for w in (self.foot_sep, self.foot)]
            at = self._body_l.indexOf(self.switch_box) + 1
            for i, (w, _) in enumerate(rows):
                if out:
                    self.foot_dock.layout().addWidget(w)
                else:
                    self._body_l.insertWidget(at + i, w)
            for w, hidden in rows:                       # a widget given another parent is shown an event later
                w.setVisible(not hidden)
            self.foot_dock.setVisible(out)
            self._body_l.invalidate()
        return out

    # the second window (fling_side): what is cast, the widgets and the menu, beside the remote
    _side, _w_want = "off", True
    _syncing = _due = False            # inside sync(); the window is to be placed after it

    # --- the messages at the top (fling_notice)
    def can_tell(self) -> bool:
        """A message shown in the panel now is seen: it is on the screen, nothing in its place or over it."""
        if any(isinstance(w, LiveWindow) and w.isVisible() and w.isFullScreen() for w in QApplication.topLevelWidgets()):
            return False
        if ST.holds(self):                               # an ordinary window: it may stand behind another
            return ST.shown(self) and self._studio.isActiveWindow()
        return (self.isVisible() and not self.isMinimized() and self._view is None and self._view_closing is None
                and (not self.no_tray or self.isActiveWindow() or self.side.isActiveWindow()))

    def notice_over(self, h: int) -> bool:
        """Would a message `h` px tall between the rows move the keys, or the header from under the pointer?"""
        if not self.isVisible():
            return False
        scr = self.screen() or QGuiApplication.primaryScreen()
        full, av = scr.geometry(), scr.availableGeometry()
        return (av.top() > full.top() or self.body.height() + h + 8 > av.height() - 18
                or self.corner.isVisible() and self.corner.underMouse())

    def notice_moved(self):
        if ST.holds(self):
            self._studio.stand_notice()
        elif self.isVisible() and not self._syncing:
            QTimer.singleShot(0, self.place)

    def _fit_foot(self):
        """The last row's words. A sign beside the TV's name (the remote, ADB) comes and goes: the name
        gives way to it, the words stay."""
        if ST.holds(self):
            return
        compact = MINI.on(self.state)
        tools = self.mini.tools if compact else self.foot_tools
        words = [b for b in tools.findChildren(FootBtn) if not b.isHidden()]
        badges = [b for b in (self.remote_badge, self.adb_badge) if not b.isHidden()]
        m, usual = self._foot_l.contentsMargins(), 4 if compact else 6
        if not self.state.device:                      # not a name but FlingPort's own words: whole, or a short one
            tight = sum(b.want(FootBtn.WORD_PX[-1]) for b in words) + tools.layout().spacing() * (len(words) - 1)
            whole = self.dev_name.text()
            if (self.dev_name.maximumWidth() + tight + m.left() + m.right() + self.dot.width() + 8 > self.body_w):
                self.dev_name.setText(tr("ТВ"))
                set_tip_verbatim(self.dev_name, whole)
        for gap, least in ((usual, self.NAME_MIN if compact else self.body_w // 4), (4, self.NAME_MIN), (4, self.NAME_LEAST)):
            room = (self.body_w - m.left() - m.right() - self.dot.width() - (3 if self.state.device else 2) * gap
                    - sum(b.sizeHint().width() + gap for b in badges)
                    - min(self.dev_name.maximumWidth(), least if self.state.device or least == self.NAME_LEAST else self.body_w))
            # a name that is cut gets what the smaller words leave
            if fit_words(words, room, tools.layout().spacing(), FootBtn.WORD_PX[-1:] if least == self.NAME_LEAST else FootBtn.WORD_PX):
                break
        else:
            gap = usual
        self._foot_l.setSpacing(gap)

    NAME_MIN, NAME_LEAST = 60, 40      # px the TV's name keeps in the last row; beside a sign that comes and goes

    def side_right(self) -> bool:
        """The second window stands on the panel's right: the taskbar is at the screen's left edge."""
        scr = self._where()
        return bool(scr) and scr.availableGeometry().left() > scr.geometry().left()

    def show_side(self, on: bool):
        if not on:
            self.side.leave()
        self.state.conf["side_window"] = bool(on)
        save_conf(self.state.conf)
        self._widgets_show(self._w_want)
        # the corner's button says it at once (filled while open), not at the next sync
        self.corner.sync(self._side, self.state.panel == "casting")
        self.sync()                              # what plays moves into the panel, or back (_strip)

    def _widgets_show(self, want: bool):
        """Where the casting card, the widgets and the menu are: in the second window ("open"),
        in there while it is hidden ("closed"), or under the remote ("off": the compact view, the
        first setup, a screen too narrow for two windows). `want`: False under a window shown in
        place of the panel."""
        self._w_want = want
        if ST.holds(self):                               # they stand in the Studio window
            self.widgets.show_if(self.state.panel != "setup")
            return
        scr = self.screen() or QGuiApplication.primaryScreen()
        wide = not self.desk_places and (
            scr is None or SIDE.room(scr.availableGeometry(), LY.panel_width(self.layout_now) + 2))
        mode = "off"
        if wide and self.state.panel != "setup" and not self.state.conf.get("compact"):
            mode = "open" if self.state.conf.get("side_window", True) else "closed"
        was, self._side = self._side, mode
        if (mode == "off") != (was == "off"):
            if self.widgets.cards:
                self.widgets.stop_views()            # a web view belongs to the window it was made in
            if mode != "off":
                self.side.hold(self)
                self.widgets.lay.setContentsMargins(0, 0, 0, 0)     # in line with the cards around it
            else:
                self.widgets.lay.setContentsMargins(10, 6, 10, 6)
                self._foot_move(False)               # the indexes below count the last row too
                for w, at in self._body_at:          # in their order: each index counts the ones before
                    self._body_l.insertWidget(at, w)
                self._order = None
                self.apply_layout(self.layout_now, sync=False)
            self._set_width()
            self.b_cast.show()
            self._quick_show()
        self.widgets.show_if(want or mode != "off")
        if self._syncing:                                # the rows aren't all there yet: sync() places it
            self._due = self._due or (mode == "off") != (was == "off") or mode == "open" and not self.side.isVisible()
            if mode != "open":
                self.side.set_shown(False)
            return
        shown = mode == "open" and want and self.isVisible() and self._view_closing is None
        if shown and not self.side.isVisible():
            self.place()
        self.side.set_shown(shown)
        if (mode == "off") != (was == "off") and self.isVisible() and self._view is None:
            self.place()

    def place(self):
        if ST.holds(self):
            return                                       # nothing in it: it all stands in the Studio window
        if self._view is not None:
            # A window is shown in place of the panel (the TV list, Connection): it has that
            # window's size. Any change of state asks for a new place; the remote's size set here
            # cut the list on the right and at the bottom. close_view() places the panel again.
            return
        box, top, q = self._box()
        if self._view_closing is not None:
            # a window slides out of the panel's place, and the panel shrinks back to this box
            # with it (close_view); set here at once, the panel jumped to its size first
            return
        size = box.size()
        now = (self._rows(), self.body.height(), self._pad)
        if not (q and self._glide_to(box, top, now, q)):
            self._glide_end(now=True)
            self.setFixedSize(size)
            self.move(box.topLeft())
        self._shown = now
        if os.environ.get("FLING_DEBUG"):
            print("place", self.geometry(), q, top, flush=True)

    _scr, _asked_scr = None, None

    def _where(self):
        """The screen the panel stands on: chosen when it opens (that of the tray icon that was clicked, else the
        one under the mouse) and kept until it closes. Asked anew for each change of state, it let the open
        panel jump after the mouse to another monitor."""
        if self.isVisible() and self._scr in QGuiApplication.screens():
            return self._scr
        self._scr = (self._asked_scr if self._asked_scr in QGuiApplication.screens() else None) \
            or QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        return self._scr

    def _box(self):
        """(box, top, q): the panel's place on its screen (_where) — its body fitted to it,
        the second window stood beside it; the panel itself is not moved here."""
        scr = self._where()
        full, av = scr.geometry(), scr.availableGeometry()
        q = self._glide_step(scr.devicePixelRatio())
        top = av.top() > full.top()
        size = self._fit(av, q or 1, top)
        if self.foot.parentWidget() is self.foot_dock:  # the glide draws the body's rows: this one isn't among them
            q = 0
        m = 8
        x = av.right() - size.width() - m
        if top:
            y = av.top() + m
        else:                                           # bottom (default) or side
            y = av.bottom() - size.height() - m
        if av.left() > full.left():
            x = av.left() + m
        box = QRect(QPoint(max(av.left(), x), max(av.top(), y)), size)
        if self._side == "open":                        # away from the taskbar's corner, where the remote is
            self.side.stand(box, av, top, av.left() > full.left())
        return box, top, q

    def _glide_step(self, dpr: float) -> int:
        """0: no glide here. Otherwise the step, in pixels, that the panel's height keeps to, so
        that a change of height is a whole number of device pixels at this scaling (1 at 100 and
        200 %, 2 at 150 %, 4 at 125 and 175 %) and the glide's picture is the panel to the pixel."""
        # Windows only: seen and measured there. KWin blurs behind a whole window; macOS has its own popup.
        # A widget's web view is a window of its own, which the glide's picture can't show.
        if not (P.IS_WIN and self.translucent and motion()) or (self._side == "off" and self.widgets.any()):
            return 0
        return next((q for q in (1, 2, 4) if abs(q * dpr - round(q * dpr)) < 1e-6), 0)

    def _rows(self) -> dict:
        """Where each visible row of the body stands: {widget: (top, height)}, in body pixels.
        Rows are the leaves of the layout tree (a button, a label, a slider, the d-pad)."""
        out = {}

        def walk(w, y, depth):
            for ch in w.children():
                if not ch.isWidgetType() or ch.isHidden():
                    continue
                cy = y + ch.y()
                if depth < 7 and ch.layout() is not None and not isinstance(ch, (QAbstractButton, QAbstractScrollArea)):
                    walk(ch, cy, depth + 1)
                else:
                    out[ch] = (cy, ch.height())
        walk(self.body, 0, 0)
        return out

    def _glide_to(self, box: QRect, top: bool, now, q: int) -> bool:
        """Start (or keep) the glide to `box`; False when the size is to be set at once."""
        g = self._glide
        if g is not None:
            if g == (box, top):
                return True                              # already on its way there
            self._glide_end(now=True)
        old, was = self.geometry(), self._shown
        if (was is None or not self._settled() or self._view is not None
                or old.height() == box.height() or old.x() != box.x()
                or not old.width() == box.width() == self.body.width() + 2     # no scroll bar before or after
                or (old.top() != box.top() if top else old.bottom() != box.bottom())):
            return False
        # the rows that stand as before, counted from the edge that moves (past the few pixels
        # of padding there): they ride with it
        (rows0, h0, p0), (rows1, h1, p1) = was, now
        same = min(h0 - p0, h1 - p1)
        for w in rows0.keys() | rows1.keys():
            a, b = rows0.get(w), rows1.get(w)
            if top:                                      # measured from the bottom
                a, b = a and (h0 - p0 - a[0] - a[1], a[1]), b and (h1 - p1 - b[0] - b[1], b[1])
            else:
                a, b = a and (a[0] - p0, a[1]), b and (b[0] - p1, b[1])
            if a != b:
                same = min(same, a[0] if a else same, b[0] if b else same)
        # the cover: those rows with the frame's 1 px, cut where it meets the rest on a whole device pixel
        c = 1 + p1 + same
        c -= (c - box.height()) % q if top else c % q
        if c < PANEL_R + 2:                                       # the rounded corners themselves would change
            return False
        if self._glider is None or not self._glider.isVisible():
            return False                                 # not opened by show_panel: no picture window
        self._glide = (box, top)
        self._glider.start(old, box, top, c)             # its first frame is the panel as it looks now
        # 1/255: nothing to see, and still the window under the mouse (at 0 a click would fall
        # through to the program behind, and the panel would close as on a click outside)
        self.setWindowOpacity(0.004)
        self.setFixedSize(box.size())
        self.move(box.topLeft())
        if not self._glider.tw.running():                # motion went off this very moment: no end will come
            self._glide_end(now=True)
        return True

    def _glide_end(self, now=False):
        """The glide is over, or cut short: the panel shows itself again, at its final box.
        `now`: the picture goes at once (the panel is hiding, or the next glide starts)."""
        if self._glide is None:
            return
        self._glide = None
        if self.isVisible():
            self.repaint()                               # its last state, before it is seen again
        self.setWindowOpacity(1.0)
        self._glider.stop(now)

    def toggle(self):
        if ST.mode(self.state.conf) == "studio":
            ST.toggle(self)
        elif self.isVisible():
            if self.tray_missing():            # hiding would leave no way back
                self.show_panel()
            else:
                self.hide()
        elif PIN.bring_forward(self.state):
            pass
        elif time.monotonic() - self.hidden_at > 0.35:  # click on tray closed it just now
            self.show_panel()

    def dress(self):
        """Linux: round corners while the desktop draws them, KWin's blur where it is on (both can be
        switched at any time), and no button in the taskbar while the tray icon is there."""
        if not P.IS_LINUX:
            return
        self.tray_missing()                                     # over once a tray has come
        self.translucent = P.translucent_ok(self.state.conf)
        self.glass = self.translucent and LX.blurs()
        for w in (self, self.side):
            if w.isVisible():
                w.update()
                if self.glass:
                    LX.blur(w, PANEL_R)
                LX.off_taskbar(w, w is self.side or not self.no_tray)

    def show_panel(self, fade=True):
        if ST.mode(self.state.conf) == "studio":
            return ST.open_window(self)
        if not self.isVisible():
            self.offers.opening()
        self.sync()
        h = getattr(self, "_keyhook", None)
        if h is not None:                              # the "keyboard drives the TV" line before the
            s = self.state                             # first frame: no growing by a line once open
            self._show_kb_strip(self._kb_mode() != "off" and (s.remote_ready or s.panel == "casting")
                                and self._visible_field() is None, self._kb_mode())
        self.place()
        # shown see-through for the first layout passes, then placed and revealed: some rows get
        # their real height only once on screen, and the panel would jump by a line or two
        if getattr(self, "_fade", None) is not None:
            self._fade.stop()
        self.setWindowOpacity(0.0)
        self._unrevealed = True                          # the second window waits for _reveal too
        self.show()
        self._widgets_show(self._view is None)
        self.state.warm_keys()
        if self._glide_step(self.devicePixelRatioF()):   # the glide's window: up and empty while the panel is open
            if self._glider is None:
                self._glider = PanelGlide(self)
            self._glider.setGeometry(self.geometry())
            self._glider.show()
        n = self._opens = getattr(self, "_opens", 0) + 1       # opened twice: only the last reveal counts
        soon(self, 80, lambda: n == self._opens and self._reveal(fade))
        self.dress()
        if P.IS_WIN:
            self._fg0 = P.foreground_hwnd()
            self._watch.start()
        if self._keys_stay_behind():
            # "only the remote's keys": the hook takes those, every other key types in the program
            # the person was in, so the panel doesn't take the keyboard (after a tray click the
            # taskbar is in front: the program under it gets it back)
            back = self._fg0 if P.foreground_foreign(0) else P.app_behind()
            if back:
                P.force_foreground(back)
                self._fg0 = back
        else:
            self.activateWindow()
            self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
            # Tray Popup often never becomes the "active" window — grab keys so arrows reach us
            self._grab_keys()
        if getattr(self, "_keyhook", None):
            self._keyhook.start()
            self._update_keyhook()
        self.state.refresh()
        if self.state.tv_field is not None:          # the TV waits for text already
            soon(self, 0, lambda: self._tv_field(self.state.tv_field))

    def showEvent(self, e):
        # keys even when a child button has focus (arrows still drive the TV); only while shown
        QApplication.instance().installEventFilter(self)
        super().showEvent(e)
        self.state.tva.opened()
        self.widgets._eval()

    def _watch_tick(self):
        if not self.isVisible():
            self._watch.stop()
            return
        try:
            if WD.active():
                return
            if self.state.conf.get("stay_open"):  # Settings → General: only the tray icon closes it
                return
            if P.outside_click() or P.foreground_foreign(self._fg0):
                self.hide()
        except Exception:
            self._watch.stop()

    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange and self.isVisible():
            self.activation_changed()
        super().changeEvent(e)

    def _window_changed(self, w):
        if w is not None and self.isVisible():
            soon(self, 0, self._keys_go_there)

    def _keys_go_there(self):
        if self.isVisible() and ACCESS.elsewhere(self):
            self._ungrab_keys()
            self._update_keyhook()

    def activation_changed(self):
        """The panel or its second window became active, or stopped being."""
        if ACCESS.elsewhere(self):
            self._ungrab_keys()              # another FlingPort window has the keyboard
        elif P.IS_LINUX and QApplication.activeWindow() is None:
            n = getattr(self, "_opens", 0)     # another program is active; not if the panel is opened anew by then
            soon(self, 150, lambda: n == getattr(self, "_opens", 0) and self._hide_if_away())
        else:
            self._grab_keys()
        self._update_keyhook()

    def _pair_not_needed(self):
        """"Not needed" beside "Pair": this TV's pairing offer stays off the panel."""
        s = self.state
        if not s.ip:
            return
        ips = [i for i in (s.conf.get("pair_not_needed") or []) if isinstance(i, str)]
        if s.ip not in ips:
            ips.append(s.ip)
        s.conf["pair_not_needed"] = ips
        save_conf(s.conf)
        print(f"remote: pairing offer hidden for {s.ip}", flush=True)
        s.changed.emit()

    def tray_missing(self) -> bool:
        """Linux with no tray: the panel is the only way in, so it stays. Over once a tray turns up
        (the extension was switched on: Qt then puts the icon there by itself)."""
        if self.no_tray and tray_available():
            self.no_tray = False
        return self.no_tray

    def _hide_if_away(self):
        """Linux: the panel closes once another program is the active window, as a popup would."""
        if self.state.conf.get("stay_open") or self.tray_missing():
            return
        if self.isVisible() and QApplication.activeWindow() is None:
            print("panel: another program is active, hiding", flush=True)
            self.hide()

    def hideEvent(self, e):
        self.wifi_ask.closed()
        self.keep_ask.closed()
        self.notice.closing()                            # not read yet: the system says it
        WD.cancel_active()
        self._watch.stop()
        self._picker_toggle(False)
        self.side.set_shown(False)
        self.widgets._eval()
        self._glide_end(now=True)
        if self._glider is not None:
            self._glider.hide()
        if self._view is not None:
            self.close_view(animate=False)
        elif self._view_closing is not None:
            self._view_closing()
        if getattr(self, "_fade", None) is not None:
            self._fade.stop()
        self._unrevealed = False
        QApplication.instance().removeEventFilter(self)
        self._ungrab_keys()
        if getattr(self, "_keyhook", None):
            self._keyhook.active = False
            self._keyhook.stop()
        self._was_editing = False
        self.hidden_at = time.monotonic()
        self._wheel = [0.0, 0.0, 0.0]
        if not self.type_edit.isHidden():                # closed, not on its way into another window (Studio)
            self.state.atv.type_left()
            soon(self, 0, lambda: self.on_screen() or self.type_edit.isHidden() or self._drop_type())
        super().hideEvent(e)

    # ScrollRemote.swift + ScrollNav.swift: wheel/touchpad anywhere → d-pad
    def wheelEvent(self, e):
        # Damion's ScrollRemote: only while the TV remote session is paired
        if not self.state.tv_paired:
            return
        px = e.pixelDelta()
        if not px.isNull():
            dx, dy = px.x(), px.y()
        else:
            ad = e.angleDelta()
            dx, dy = ad.x() / 120 * 55, ad.y() / 120 * 55
        acc = self._wheel
        acc[0] += dx; acc[1] += dy
        if abs(acc[0]) > abs(acc[1]):
            acc[1] = 0
        else:
            acc[0] = 0
        now = time.monotonic()
        sent = 0
        while max(abs(acc[0]), abs(acc[1])) >= 55 and sent < 2 and now - acc[2] >= 0.09:
            if abs(acc[0]) > abs(acc[1]):
                self.state.tv_key(KEY["left"] if acc[0] > 0 else KEY["right"])
                acc[0] -= 55 if acc[0] > 0 else -55
            else:
                self.state.tv_key(KEY["up"] if acc[1] > 0 else KEY["down"])
                acc[1] -= 55 if acc[1] > 0 else -55
            acc[2] = now
            sent += 1
        e.accept()


def tray_available() -> bool:
    """Whether the desktop has a tray FlingPort can put its icon in."""
    return bool(QSystemTrayIcon.isSystemTrayAvailable())


NO_TRAY_HINT = ("На этом рабочем столе нет значков в трее, поэтому панель FlingPort остаётся окном. Esc закрывает "
                "FlingPort. Значок появится с расширением AppIndicator для GNOME.")
TRAY_WAIT = (6, 2000)        # at login the desktop's tray may come up after FlingPort: looks, each ms apart


def offer_window_without_tray(panel, state, wait=0) -> bool:
    """Linux with no tray (GNOME without AppIndicator): show the panel as a window and once
    say how to get the icon. True when that path is taken. `wait`: how many more looks the tray
    gets before that (a start at login: the tray of KDE and the others may not be up yet)."""
    if not P.IS_LINUX or tray_available():
        return False
    if wait > 0:
        QTimer.singleShot(TRAY_WAIT[1], lambda: offer_window_without_tray(panel, state, wait - 1))
        return False
    print("tray: none on this desktop, the panel stays a window", flush=True)
    panel.no_tray = True
    panel.show_panel()
    if not state.conf.get("tray_hint_seen"):
        state.conf["tray_hint_seen"] = True
        save_conf(state.conf)
        notify_send(NO_TRAY_HINT)
    return True


# ---------------------------------------------------------------- tray (StatusItemController.swift + ContextMenuBuilder.swift)

# ---------------------------------------------------------------- "Connect TV" window: find / pair remote / ADB / YouTube / BT

_ADB_WON: dict[str, int] = {}       # ip → the port adb_state last got in through (for the log)


WIFI_ADB_ON = ("На ТВ включена «Беспроводная отладка»: с ней ADB работает и после перезагрузки ТВ. "
               "Выключить её можно в настройках ТВ «Для разработчиков».")


def _port_answers(ip: str, port: int, tries: int = 1) -> bool | None:
    """True: open · False: refused · None: no answer, asked `tries` times."""
    import socket as _s
    for _ in range(tries):
        c = _s.socket(_s.AF_INET, _s.SOCK_STREAM); c.settimeout(1.5)
        try:
            c.connect((ip, port))
            return True
        except ConnectionRefusedError:
            return False
        except OSError:
            pass
        finally:
            c.close()
    return None


def adb_state(ip: str, force: bool = False, port: int | None = None) -> str:
    """device | unauthorized | closed | offline | missing

    `force=True` bypasses the backoff (user clicked Check / Pair).
    Otherwise we avoid fresh `adb connect` while unauthorized — each connect
    re-shows the Allow debugging dialog on the TV.
    """
    if not P.adb_available():
        _adb_remember(ip or "", "missing")
        return "missing"
    if not ip or not _is_ipv4(ip):
        return "offline"
    if force:
        _ADB_HOST.pop(ip, None)           # user retry — drop stale closed/unauthorized
        _ADB_OFF.discard(ip)
    elif (cached := _adb_cached(ip)):
        return cached
    _ADB_WHY.pop(ip, None)
    if SV.NT.tunnelled(ip):               # a VPN's TUN: Windows finds the TV by its network card again after this
        SV.NT.arp_nudge(ip)
    conf = live_conf()
    ports = []
    if port:
        ports.append(int(port))
    saved = (conf.get("adb_ports") or {}).get(ip)
    if saved:
        ports.append(int(saved))
    # what the TV announces right now: after a reboot wireless debugging has a new port
    ann = adb_mdns().get(ip, {})
    for k in ("connect", "adb"):
        if ann.get(k):
            ports.append(ann[k])
    conf_port = conf.get("adb_port")
    if conf_port:
        try:
            ports.append(int(conf_port))
        except (TypeError, ValueError):
            pass
    if 5555 not in ports:
        ports.append(5555)
    # unique, keep order
    seen = set(); ports = [p for p in ports if not (p in seen or seen.add(p))]

    last = "closed"
    held, silent, mute = ip in _ADB_HELD, False, False
    for p in ports:
        got = _port_answers(ip, p, 2 if held else 1)
        if not got:
            silent = silent or got is None
            continue
        serial = f"{ip}:{p}"
        st = _adb_link(serial)
        if st == "device":
            with _CONF_LOCK:                                 # a worker thread: not mid-save
                conf["adb_port"] = p
                conf.setdefault("adb_ports", {})[ip] = p      # this TV's own port
            save_conf(conf)
            kind = ("wireless debugging, announced over mDNS" if p == ann.get("connect")
                    else "the plain ADB port" if p == 5555 else "the saved port")
            if _ADB_WON.get(ip) != p:                         # which way in won: once per change
                _ADB_WON[ip] = p
                print(f"adb: {ip} answers on port {p} ({kind})", flush=True)
            _adb_good(ip)
            return "device"
        if st == "unauthorized":                             # the TV asks: not on another port, too
            _adb_remember(ip, st)
            return st
        last, mute = "offline", True                         # open, but no ADB came of it: not "switched off"
    if last == "closed" and silent and (held or saved):      # it worked a moment ago and says nothing now: not "switched off"
        last = "offline"
        _ADB_WHY[ip] = "silent"
    # a VPN's tunnel takes every connection itself: an open port is no TV there, only its answer is
    # adb is its own program and can't be sent by the home card: adbd answering there, and not to adb, is the VPN too
    if (mute or silent) and SV.NT.tunnelled(ip) and (not SV.NT.talks_back(ip, (5555, 6466, 8008, 8009))
                                                     or SV.NT.kept_away(ip, ports[:3])):
        last, _ADB_WHY[ip] = "offline", "vpn"
    _adb_remember(ip, last)
    return last


_ADB_WHY: dict[str, str] = {}       # ip → why adb_state found no way in, when it is known: silent | vpn


def adb_why(ip: str) -> str | None:
    """The reason in words, when "switch debugging on" would be the wrong advice."""
    return {"silent": "ТВ не отвечает — он выключен или в другой сети.",
            "vpn": f"По адресу {ip} ТВ не ответил: мешает VPN (режим TUN). "
                   f"Выключите TUN или разрешите в VPN доступ к локальной сети."
            }.get(_ADB_WHY.get(ip, ""))


def _adb_missing_html() -> str:
    """adb is not installed: a link that installs it (Tools window), or how to do it by hand."""
    return fling_tools.missing_adb_html()


REMOTE_TIPS = {
    "off": "Пульт не подключён — нажмите, чтобы подключить",
    "run": "Подключаю пульт…",
    "need": "Телевизор ждёт: подтвердите на экране ТВ или впишите код",
    "ok": "Пульт подключён",
    "err": "Телевизор не пускает пульт — нажмите, чтобы связать заново",
}


class AdbBadge(QWidget):
    """A small icon for a link to the TV (ADB by default, or the remote): grey while off, a
    turning ring while it connects, orange while the TV waits for the user, green when
    connected, red on an error. Click to (re)connect.

    compact=True → icon only (panel footer); full mode shows status text beside it.
    """
    clicked = pyqtSignal()

    def __init__(self, size=22, compact=False, parent=None, icon="android", tips=None):
        super().__init__(parent)
        self._state = "off"          # off | run | need | ok | err
        self._icon, self._tips = icon, tips
        self._size = size
        self._compact = compact
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(6)
        self.btn = QToolButton()
        self.btn.setFixedSize(size + 6, size + 6)
        self.btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn.setStyleSheet("QToolButton{border:none;border-radius:6px;padding:2px;background:transparent}"
                               f"QToolButton:hover{{background:{Theme.css(T.fg_a(0.08))}}}")
        self.btn.clicked.connect(self.clicked.emit)
        lay.addWidget(self.btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self._spin = MO.Beat(self, self._draw)
        self.msg = label("", 11, T.fg_a(0.55), wrap=True)
        self.msg.linkActivated.connect(fling_tools.link)     # web links + "install automatically"
        self.msg.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        if compact:
            self.msg.hide()
        else:
            lay.addWidget(self.msg, 1)
        self.ok = QLabel(tr("Подключено"))
        self.ok.setFont(font(12.5 if not compact else 11, QFont.Weight.DemiBold))
        self.ok.setStyleSheet(f"color:{Theme.css(T.green)};background:transparent")
        self.ok.hide()
        lay.addWidget(self.ok, 0, Qt.AlignmentFlag.AlignVCenter)
        self._fx = QGraphicsOpacityEffect(self.ok); self._fx.setOpacity(0.0)
        self.ok.setGraphicsEffect(self._fx)
        self._anim = None
        self._ok_off = QTimer(self, singleShot=True, interval=1850)    # no fades: shown, then gone
        self._ok_off.timeout.connect(self.ok.hide)
        self.set_state("off")

    def set_state(self, st: str, err: str = ""):
        """off=red inactive, run=orange busy, ok=green, err=red + message."""
        self._state = st
        self._animate()
        self._draw()
        tips = self._tips or {
            "off": "ADB не подключён — нажмите, чтобы подключить",
            "run": "Подключаюсь к ТВ по ADB…",
            "ok": "ADB подключён — нажмите, чтобы проверить снова",
            "err": (err.replace("<", " ").replace(">", " ")[:180] if err else "Ошибка ADB — нажмите, чтобы повторить"),
        }
        self.btn.setToolTip(tips.get(st, ""))
        if st == "ok":
            if not self._compact:
                self.msg.clear(); self.msg.hide()
            self._flash_connected()
        elif st == "err" and err:
            self.ok.hide()
            if self._compact:
                self.msg.hide()
            else:
                self.msg.setStyleSheet(f"color:{Theme.css(T.red)};background:transparent")
                self.msg.setText(err); self.msg.show()
        elif st == "run":
            self.ok.hide()
            if self._compact:
                self.msg.hide()
            else:
                self.msg.setStyleSheet(f"color:{Theme.css(T.fg_a(0.7))};background:transparent")
                self.msg.setText("Подключаюсь…"); self.msg.show()
        else:
            self.ok.hide()
            if self._compact:
                self.msg.hide()
            else:
                self.msg.setStyleSheet(f"color:{Theme.css(T.fg_a(0.7))};background:transparent")
                self.msg.setText("ADB не подключён"); self.msg.show()

    def _animate(self):
        if self._state == "run" and self.isVisible():
            self._spin.go()
        else:
            self._spin.stop()

    def showEvent(self, e):
        self._animate()
        super().showEvent(e)

    def hideEvent(self, e):
        self._spin.stop()
        super().hideEvent(e)

    def _draw(self):
        st, s = self._state, self._size
        color = {"run": T.accent, "need": T.orange, "ok": T.green, "err": T.red}.get(st, T.fg_a(0.5))
        k = self.devicePixelRatioF() or 1.0
        pm = QPixmap(int(s * k), int(s * k)); pm.setDevicePixelRatio(k)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(0, 0, s, s)
        if st == "run":                                   # the robot inside a turning ring
            inner = s * 0.62
            paint_line_icon(p, self._icon, QRectF((s - inner) / 2, (s - inner) / 2, inner, inner), color)
            ring = box.adjusted(1.2, 1.2, -1.2, -1.2)
            faint = QColor(color); faint.setAlphaF(0.22)
            pen = QPen(faint, 1.8); p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush); p.drawEllipse(ring)
            pen = QPen(color, 1.8); pen.setCapStyle(Qt.PenCapStyle.RoundCap); p.setPen(pen)
            if self._spin.moving:
                p.drawArc(ring, int(-(self._spin.t() / 1.1 % 1) * 360 * 16), 100 * 16)
            else:                                         # motion off: a still ring, dots lit in turn
                MO.paint_dots(p, QPointF(s / 2, s - 2.2), 3.4, 1.1, color, self._spin.lit())
        else:
            paint_line_icon(p, self._icon, box.adjusted(1, 1, -1, -1), color)   # one size for both badges
        p.end()
        self.btn.setIcon(QIcon(pm))
        self.btn.setIconSize(QSize(s, s))

    def _flash_connected(self):
        if self._anim is not None:                   # the last one's end would hide this one early
            self._anim.stop()
            self._anim.deleteLater()
            self._anim = None
        self._ok_off.stop()
        self.ok.show()
        if not motion():
            self._fx.setOpacity(1.0)
            self._ok_off.start()
            return
        self._fx.setOpacity(0.0)
        fade_in = QPropertyAnimation(self._fx, b"opacity", self)
        fade_in.setDuration(280); fade_in.setStartValue(0.0); fade_in.setEndValue(1.0)
        fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)
        hold = QPropertyAnimation(self._fx, b"opacity", self)
        hold.setDuration(1400); hold.setStartValue(1.0); hold.setEndValue(1.0)
        fade_out = QPropertyAnimation(self._fx, b"opacity", self)
        fade_out.setDuration(450); fade_out.setStartValue(1.0); fade_out.setEndValue(0.0)
        fade_out.setEasingCurve(QEasingCurve.Type.InCubic)
        seq = QSequentialAnimationGroup(self)
        seq.addAnimation(fade_in); seq.addAnimation(hold); seq.addAnimation(fade_out)
        seq.finished.connect(lambda: self.ok.hide())
        self._anim = seq
        seq.start()


def paint_line_icon(p: QPainter, name: str, r: QRectF, color: QColor, weight: float = 1.6):
    """The app's line icons by name: the Settings set (vector), else glyph()."""
    import fling_settings
    if name in fling_settings.ICONS:
        fling_settings.paint_icon(p, name, r, color, weight)
    else:
        glyph(name, int(r.width()), color).paint(p, r.toRect())


def line_icon(name: str, size: int = 15, color: QColor | None = None) -> QIcon:
    import fling_settings
    return fling_settings.icon(name, size, color) if name in fling_settings.ICONS else glyph(name, size, color)


def _step_color(st: str) -> QColor:
    return {"ok": T.green, "run": T.accent, "need": T.orange, "fail": T.red}.get(st, T.fg_a(0.45))


# a step's state → the word on its pill
_STEP_WORD = {"ok": "Готово", "run": "Идёт…", "need": "Ждёт вас", "fail": "Не вышло",
              "off": "Не сделано", "skip": "Не нужно"}


def paint_check(p: QPainter, r: QRectF, color: QColor, width: float, k: float = 1.0) -> None:
    """The check mark of the Settings icons ("check"), drawn up to `k` of its length: a stroke
    that writes itself in when a step becomes done."""
    if k <= 0:
        return
    pts = [QPointF(r.x() + r.width() * fx, r.y() + r.height() * fy) for fx, fy in ((.24, .52), (.42, .7), (.76, .32))]
    lens = [math.hypot(b.x() - a.x(), b.y() - a.y()) for a, b in zip(pts, pts[1:])]
    left = min(1.0, k) * sum(lens)
    pa = QPainterPath(pts[0])
    for (a, b), n in zip(zip(pts, pts[1:]), lens):
        if left <= 0:
            break
        t = min(1.0, left / n)
        pa.lineTo(QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t))
        left -= n
    pen = QPen(color, width); pen.setCapStyle(Qt.PenCapStyle.RoundCap); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.save(); p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(pa); p.restore()


def _pop(k: float) -> float:
    """0 → 1 with a small overshoot (ease-out-back) for a mark that pops in."""
    k = max(0.0, min(1.0, k)) - 1.0
    return 1.0 + k * k * (2.7 * k + 1.7)


def _settle(owner, step, ms: int) -> Tween:
    """A linear 0…1 for the steps' marks (each part eases itself); with motion off: at 1 at once."""
    t = Tween(owner, step, 1.0, ms)
    t.setEasingCurve(QEasingCurve.Type.Linear)
    return t


class StepIcon(QWidget):
    """A step's round icon tinted by its state, with a small mark (✓ ! ✗) or a turning ring
    (motion off: a still ring and a mark of three dots). A new state cross-fades over the old
    one, its mark pops in, and "done" writes its check in; with motion off it just stands."""
    D = 36
    CHANGE_MS = 520

    def __init__(self, name: str):
        super().__init__()
        self.name, self.st, self._was = name, "off", None
        self.setFixedSize(self.D + 4, self.D + 4)
        self._spin = MO.Beat(self, self.update)
        self._k = _settle(self, lambda _v: self.update(), self.CHANGE_MS)

    def set_state(self, st: str, animate: bool = True):
        """animate=False: the state as it already was (a window that opens), no change to show."""
        if st != self.st:
            self._was, self.st = self.st, st
            self._animate()
            self._k.to(0.0, now=True)
            self._k.to(1.0, now=not animate)
            self.update()

    def _animate(self):
        if self.st == "run" and self.isVisible():
            self._spin.go()
        else:
            self._spin.stop()

    def showEvent(self, e):
        self._animate()
        super().showEvent(e)

    def hideEvent(self, e):
        self._spin.stop()                               # no animation for a hidden window
        self._k.to(1.0, now=True)
        super().hideEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = self._k.v
        fade = min(1.0, k / 0.45)
        if fade < 1.0 and self._was is not None:
            p.setOpacity(1.0 - fade)
            self._paint(p, self._was, 1.0)
        p.setOpacity(fade if self._was is not None else 1.0)
        self._paint(p, self.st, k)
        p.end()

    def _paint(self, p: QPainter, st: str, k: float):
        d = self.D
        col = _step_color(st)
        disc = QRectF(1, 1, d, d)
        tint = QColor(col); tint.setAlphaF(0.08 if st in ("off", "skip") else 0.17)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(tint); p.drawEllipse(disc)
        ik = d * 0.5
        paint_line_icon(p, self.name, QRectF(1 + (d - ik) / 2, 1 + (d - ik) / 2, ik, ik),
                        col if st not in ("off", "skip") else T.fg_a(0.62), 1.7)
        b = 15.0
        dot = QRectF(d + 3 - b, d + 3 - b, b, b)
        if st == "run":
            pen = QPen(col, 2.2); pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
            ring = disc.adjusted(1.2, 1.2, -1.2, -1.2)
            if self._spin.moving:
                p.drawArc(ring, int(-(self._spin.t() / 1.1 % 1) * 360 * 16), 110 * 16)
            else:
                p.drawEllipse(ring)
                p.setPen(QPen(T.bg, 2)); p.setBrush(col); p.drawEllipse(dot)
                MO.paint_dots(p, dot.center(), 3.6, 1.3, T.on_accent, self._spin.lit())
        elif st in ("ok", "need", "fail"):
            if st == "ok" and k < 1.0:                    # done: a green flash spreads from the disc
                ring = QColor(col); ring.setAlphaF(0.45 * (1.0 - k))
                g = 3.0 * min(1.0, k / 0.6)
                p.setPen(QPen(ring, 2.0)); p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(disc.adjusted(-g + 1, -g + 1, g - 1, g - 1))
            sc = _pop(min(1.0, k / 0.55))
            if sc <= 0.01:
                return
            c = dot.center()
            bb = QRectF(0, 0, b * sc, b * sc); bb.moveCenter(c)
            p.setPen(QPen(T.bg, 2)); p.setBrush(col); p.drawEllipse(bb)
            inner = dot.adjusted(2.6, 2.6, -2.6, -2.6)
            if st == "ok":
                paint_check(p, inner, QColor("white"), 2.6 * inner.width() / 14,
                            min(1.0, max(0.0, (k - 0.25) / 0.55)))
            else:
                p.save()
                p.translate(c); p.scale(sc, sc); p.translate(-c)
                paint_line_icon(p, {"need": "exclaim", "fail": "xmark"}[st], inner, QColor("white"), 3.8)   # a bold mark on the small dot
                p.restore()


class StepsBar(QWidget):
    """The steps as short coloured segments under the title: progress at a glance. A segment's
    colour blends to its new state; one that runs has a soft light passing along it (motion
    off: it stands, plain)."""
    def __init__(self):
        super().__init__()
        self.states: list[str] = []
        self._was: list[str] = []
        self.setFixedHeight(5)
        self._k = _settle(self, lambda _v: self.update(), 360)
        self._spin = MO.Beat(self, self.update)

    @staticmethod
    def _color(st: str) -> QColor:
        fill = {"ok": T.green_dot, "need": T.orange_dot, "fail": T.red_dot}       # a bar, not words: the bright ones
        return fill.get(st) or (_step_color(st) if st == "run" else T.fg_a(0.12))

    def set_states(self, states: list[str]):
        if states != self.states:
            self._was = self.states if len(self.states) == len(states) else list(states)
            self.states = list(states)
            self._k.to(0.0, now=True)
            self._k.to(1.0)
            self._animate()
            self.update()

    def _animate(self):
        if "run" in self.states and self.isVisible():
            self._spin.go()
        else:
            self._spin.stop()

    def showEvent(self, e):
        self._animate()
        super().showEvent(e)

    def hideEvent(self, e):
        self._spin.stop()
        super().hideEvent(e)

    def paintEvent(self, e):
        n = len(self.states)
        if not n:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        gap = 6.0
        w = (self.width() - gap * (n - 1)) / n
        k = 1.0 - (1.0 - self._k.v) ** 3
        for i, st in enumerate(self.states):
            new, old = self._color(st), self._color(self._was[i] if i < len(self._was) else st)
            c = QColor(new) if k >= 1.0 else _blend(old, new, k)
            seg = QRectF(i * (w + gap), 0, w, self.height())
            p.setBrush(c)
            p.drawRoundedRect(seg, 2.5, 2.5)
            if st == "run" and self._spin.isActive() and self._spin.moving:
                x = seg.x() + (self._spin.t() / 1.4 % 1) * (w + 40) - 20
                g = QLinearGradient(x - 20, 0, x + 20, 0)
                hi = QColor(255, 255, 255, 0)
                g.setColorAt(0, hi); g.setColorAt(1, hi)
                hi = QColor(255, 255, 255, 110); g.setColorAt(0.5, hi)
                p.save(); p.setClipRect(seg); p.setBrush(g); p.drawRoundedRect(seg, 2.5, 2.5); p.restore()
        p.end()


def _blend(a: QColor, b: QColor, t: float) -> QColor:
    """a → b at t, alpha too."""
    c = Theme.mix(a, b, t)
    c.setAlphaF(a.alphaF() + (b.alphaF() - a.alphaF()) * t)
    return c


class DoneMark(QWidget):
    """A green check beside "Всё подключено": it pops in and writes itself when the last step
    becomes done; with motion off it just stands there."""
    S = 18

    def __init__(self):
        super().__init__()
        self.setFixedSize(self.S + 4, self.S + 4)
        self._k = _settle(self, lambda _v: self.update(), 560)
        self.done = False
        self.hide()

    def set_done(self, done: bool, animate: bool = True):
        if done == self.done:
            return
        self.done = done
        self.setVisible(done)
        if done:
            self._k.to(0.0, now=True)
            self._k.to(1.0, now=not animate)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k, s = self._k.v, self.S
        c = QPointF(self.width() / 2, self.height() / 2)
        sc = _pop(min(1.0, k / 0.5))
        if sc > 0.01:
            r = QRectF(0, 0, s * sc, s * sc); r.moveCenter(c)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(T.green_dot); p.drawEllipse(r)
            box = QRectF(0, 0, s, s); box.moveCenter(c)
            inner = box.adjusted(3.4, 3.4, -3.4, -3.4)
            paint_check(p, inner, QColor("white"), 2.0, min(1.0, max(0.0, (k - 0.3) / 0.55)))
        p.end()


def _primary_css() -> str:
    return primary_css(BTN_R, "padding:0 14px;")


def _link_css(first=False) -> str:
    """`first`: nothing before it in the row, so its word starts where the lines above do."""
    pad = "0 4px 0 0" if first else "0 4px"
    return (f"QPushButton{{border:none;background:transparent;padding:{pad};color:{Theme.css(T.accent)};{T.link_css}}}"
            f"QPushButton:hover{{text-decoration:underline}}")


def code_field(placeholder: str, digits_only: bool, submit) -> QLineEdit:
    """A 6-character code from the TV screen: big monospace letters; sends itself when full.
    `digits_only` — ADB's code; else the remote's code (0–9, A–F; a Russian layout works too)."""
    e = field(placeholder, mono=True)
    e.setFixedHeight(32)
    e.setFont(font(17, QFont.Weight.DemiBold, mono=True))
    e.setAlignment(Qt.AlignmentFlag.AlignCenter)
    e.setMinimumWidth(150)
    allowed = "0123456789" if digits_only else "0123456789ABCDEF"

    def clean(t):
        c = "".join(ch for ch in t.translate(Panel._RU_KEYS).upper() if ch in allowed)[:6]
        if c != t:
            e.blockSignals(True); e.setText(c); e.blockSignals(False)
        if len(c) == 6:
            soon(e, 150, lambda: len(e.text()) == 6 and submit())
    e.textChanged.connect(clean)
    e.returnPressed.connect(submit)
    return e


class StepCard(QFrame):
    """One step of Connect TV: icon, title and state, what is going on, what to press on the TV
    (numbered), an optional input, and one main action plus quiet extras."""
    MAX_EXTRAS = 3
    FADE_MS = 240

    def __init__(self, icon: str, title: str):
        super().__init__()
        self.setObjectName("step")
        self._key = None
        self._fns: list = [None] * (1 + self.MAX_EXTRAS)
        row = QHBoxLayout(self); row.setContentsMargins(12, 12, 14, 12); row.setSpacing(12)
        self.icon = StepIcon(icon)
        row.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout(); col.setSpacing(5); col.setContentsMargins(0, 2, 0, 0)
        row.addLayout(col, 1)
        head = QHBoxLayout(); head.setSpacing(8)
        self.title = label(title, 13.5, weight=QFont.Weight.DemiBold, wrap=True)
        head.addWidget(self.title, 1)
        self.pill = QLabel()
        self.pill.setFont(font(10.5, QFont.Weight.DemiBold))
        self.pill.setFixedHeight(19)
        head.addWidget(self.pill, 0, Qt.AlignmentFlag.AlignTop)
        col.addLayout(head)
        self.info = label("", 11.5, T.fg_a(0.68), wrap=True)
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.info.linkActivated.connect(fling_tools.link)          # "install adb" and web links
        col.addWidget(self.info)
        self.help = label("", 11.5, T.fg_a(0.82), wrap=True)
        self.help.setStyleSheet(f"color:{Theme.css(T.fg_a(0.82))};background:{Theme.css(T.acc_a(0.09))};"
                                "border-radius:8px;padding:8px 10px")
        self.help.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        col.addWidget(self.help)
        self.slot = QVBoxLayout(); self.slot.setContentsMargins(0, 2, 0, 0); self.slot.setSpacing(6)
        col.addLayout(self.slot)
        acts = SMALL.Flow(6); acts.setContentsMargins(0, 3, 0, 0)
        self.buttons = []
        for i in range(1 + self.MAX_EXTRAS):
            b = QPushButton()
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(BTN_H if i == 0 else 24)
            b.setFont(font(12 if i == 0 else 11.5, QFont.Weight.DemiBold if i == 0 else QFont.Weight.Normal))
            b.clicked.connect(lambda _=False, i=i: self._fns[i] and self._fns[i]())
            b.hide()
            acts.addWidget(b)
            self.buttons.append(b)
        acts.addStretch(1)
        col.addLayout(acts)
        self.acts = acts

    def show_view(self, st: str, info: str = "", help_lines=(), primary=None, extras=(),
                  rich: bool = False, lead: bool = True, word: str = "") -> bool:
        """Show one state. primary / extras: (text, fn[, icon]) — an extra with "link" as its
        icon is drawn as a link. lead=False: another step comes first, so this step's main
        action is drawn quietly (one accent button in the window). word: on the pill, in place of
        the state's own. True when anything changed."""
        extras = [x for x in extras if x][:self.MAX_EXTRAS]
        acts = [primary] + list(extras)
        self._fns = [a[1] if a else None for a in acts] + [None] * (1 + self.MAX_EXTRAS - len(acts))
        key = (st, info, tuple(help_lines), rich, lead, word,
               tuple((a[0], a[2] if len(a) > 2 else None) if a else None for a in acts))
        if key == self._key:
            return False
        was = self._key[0] if self._key else None
        self._key = key
        col = _step_color(st)
        self.icon.set_state(st, animate=was is not None)
        if was is not None and was != st and self.isVisible():
            # the new state's words come in softly where they stand (the icon cross-fades itself)
            for w in (self.pill, self.info, self.help):
                fade_in(w, self.FADE_MS)
        tint = QColor(col); tint.setAlphaF(0.14 if st not in ("off", "skip") else 0.08)
        self.pill.setStyleSheet(f"color:{Theme.css(col)};background:{Theme.css(tint)};"
                                "border-radius:9px;padding:0 9px")
        self.pill.setText(tr(word or _STEP_WORD.get(st, "")))
        edge = {"need": T.orange, "fail": T.red}.get(st)
        if edge is not None:
            edge = QColor(edge); edge.setAlphaF(0.45)
        self.setStyleSheet(f"QFrame#step{{background:{Theme.css(T.fg_a(0.045))};border-radius:12px;"
                           f"border:1px solid {Theme.css(edge) if edge is not None else 'transparent'}}}")
        self.title.setStyleSheet(f"color:{Theme.css(T.fg_a(0.7) if st == 'skip' else T.fg)};background:transparent")
        self.info.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
        self.info.setText(info if rich else typo_ru(tr(info)))
        self.info.setVisible(bool(info))
        steps = [typo_ru(tr(x)) for x in help_lines]
        self.help.setText("\n".join(f"{n}. {x}" for n, x in enumerate(steps, 1)) if len(steps) > 1
                          else "".join(steps))
        self.help.setVisible(bool(steps))
        for i, b in enumerate(self.buttons):
            a = acts[i] if i < len(acts) else None
            if not a:
                b.hide()
                continue
            ic = a[2] if len(a) > 2 else None
            b.setText(a[0])
            if i:
                b.setStyleSheet(_link_css(not any(acts[:i])) if ic == "link" else small_button_css())
                lead_icon(b, line_icon(ic, 14, T.fg_a(0.75)) if ic and ic != "link" else QIcon(), 14)
            else:
                b.setStyleSheet(_primary_css() if lead else small_button_css())
                lead_icon(b, line_icon(ic, 14, T.on_primary if lead else T.fg_a(0.75)) if ic else QIcon(), 14)
            b.show()
        return True


class SetupWindow(QWidget):
    """Connect TV: find the TV → pair the network remote (the code on the TV) → ADB (allow on
    the TV, or pair by code on Android 11+), each a card with its state and the next action;
    then everyday ADB commands for that TV. Everything that blocks (adb, sockets, catt) runs in
    State.bg; the only timer is the short watch while the user is at the TV."""
    def __init__(self, state: State):
        super().__init__(None, Qt.WindowType.Window)
        from PyQt6.QtWidgets import QScrollArea
        self.state = state
        window_base(self, tr("FlingPort — подключение ТВ"))
        fit_window(self, 590, 620, 500)       # three commands in a row, none of them cut
        self.auto = False                 # "Find and connect everything" is running
        self._searched = False            # a search ran since the window opened
        self._was_scanning = False
        self._adb_no = None                      # why adb could not be downloaded
        self._adb_phase, self._adb_msg = "idle", ""   # idle run allow code enable fail ok
        self._adb_ip = None               # the TV the ADB step works with
        self._adb_seen: set = set()       # the ports it announced when it was last tried
        self._seen_ip, self._seen_turn, self._picking = state.ip, state.turn, False
        self._adb_mode, self._adb_until, self._adb_busy = None, 0.0, False
        self._info: dict[str, dict] = {}  # ip → model, Android, screen, storage (one adb call)
        self._fit_h = None                # the height the window last fitted itself to
        self._fit_due = False
        pal = self.palette(); pal.setColor(self.backgroundRole(), T.bg); self.setPalette(pal)
        self.setAutoFillBackground(True)
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        self.area = area = QScrollArea(); area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget(); body.setObjectName("setupBody")
        # the theme's own background, also where Qt's palette stays light (Linux, offscreen)
        area.setStyleSheet(f"QScrollArea,QWidget#setupBody{{background:{Theme.css(T.bg)}}}")
        self.body = body
        v = QVBoxLayout(body); v.setContentsMargins(*PAGE_MARGINS); v.setSpacing(PAGE_SPACING)

        head = QHBoxLayout(); head.setSpacing(10)
        head.addWidget(h1("Подключение ТВ", wrap=True), 1)
        self.done_mark = DoneMark()                     # pops in with "Всё подключено"
        head.addWidget(self.done_mark, 0, Qt.AlignmentFlag.AlignVCenter)
        self.progress = label("", 11.5, T.fg_a(0.55), QFont.Weight.DemiBold)
        head.addWidget(self.progress, 0, Qt.AlignmentFlag.AlignVCenter)
        v.addLayout(head)
        self.bar = StepsBar()
        v.addWidget(self.bar)
        # "Connect “Living room”": the remote and ADB in one go, while both are still to do (sync)
        self.go = QPushButton()
        self.go.setFixedHeight(BTN_H); self.go.setFont(font(12, QFont.Weight.DemiBold))
        self.go.setCursor(Qt.CursorShape.PointingHandCursor)
        self.go.setStyleSheet(primary_css())
        self.go.clicked.connect(self.run_all)
        go_row = QHBoxLayout(); go_row.setContentsMargins(0, 0, 0, 0)
        go_row.addWidget(self.go); go_row.addStretch(1)
        v.addLayout(go_row)
        self._go_key = None
        self._synced = False              # the first sync shows the states as they are, unanimated

        self.find_card = StepCard("tv", "1. Телевизор в сети")
        self.remote_card = StepCard("remote", "2. Пульт")
        self.adb_card = StepCard("android", "3. Отладка (ADB): LIVE и что играет")
        for c in (self.find_card, self.remote_card, self.adb_card):
            v.addWidget(c)
        # the remote's code, while the TV shows it
        self.pin = code_field("A1B2C3", False, self._pin)
        self.remote_card.slot.addWidget(self.pin, 0, Qt.AlignmentFlag.AlignLeft)
        # ADB pairing code (Android 11+ "Pair with code"; FlingPort sees the window by mDNS)
        self.wcode = code_field("123456", True, self.adb_pair)
        self.adb_card.slot.addWidget(self.wcode, 0, Qt.AlignmentFlag.AlignLeft)
        self.adb_card.slot.addWidget(self._manual_box())
        self.wifi = WFA.Line(state, asks=False)          # "Wireless debugging": the question, the answer, how to change it
        self.adb_card.slot.addWidget(self.wifi)
        self.tools = TVI.Card(self._adb_tool)            # everyday ADB commands, shown while ADB works
        self._cmds = self.tools.cmds
        v.addWidget(self.tools)
        self.agent = AUI.Box(state, "place")    # Fling Agent: what it is, install, update, remove
        self.agent.hide()
        v.addWidget(self.agent)

        v.addStretch(1)
        area.setWidget(body)
        outer.addWidget(area)

        self._adb_watch = QTimer(self)
        self._adb_watch.setInterval(2500)
        self._adb_watch.timeout.connect(self._adb_tick)
        state.changed.connect(self.sync)
        # adb installed / removed / chosen in the Tools window (any thread) → redraw here
        fling_tools.on_change(lambda: state.bridge.call.emit(self.sync))

    def _manual_box(self) -> QWidget:
        """IP and ports by hand — only when the TV can't be seen on the network."""
        self.adb_manual = box = QWidget()
        lay = QGridLayout(box); lay.setContentsMargins(0, 2, 0, 0); lay.setHorizontalSpacing(6); lay.setVerticalSpacing(5)
        self.wip = field("192.168.1.50", mono=True)
        self.wconn = field("порт, напр. 5555", mono=True)
        self.wport = field("порт", mono=True)
        self.wport.setFixedWidth(80)
        for w in (self.wip, self.wconn):
            w.setClearButtonEnabled(True)
            w.editingFinished.connect(self._on_adb_endpoint_edited)
            w.returnPressed.connect(self.adb_connect)
        if self.state.ip:
            self.wip.setText(self.state.ip)
            saved = adb_port_for(self.state.ip)
            if saved != 5555:
                self.wconn.setText(str(saved))
        lay.addWidget(label("IP-адрес:", 11, T.fg_a(0.6)), 0, 0)
        lay.addWidget(self.wip, 0, 1, 1, 3)
        lay.addWidget(label("Порт:", 11, T.fg_a(0.6)), 1, 0)
        lay.addWidget(self.wconn, 1, 1)
        lay.addWidget(label("Сопряжение:", 11, T.fg_a(0.6)), 1, 2)
        lay.addWidget(self.wport, 1, 3)
        lay.setColumnStretch(1, 1)
        lay.addWidget(label("Обычно порты находятся сами. На ТВ: «Беспроводная отладка» → «IP-адрес и порт».", 10.5, T.fg_a(0.45), wrap=True), 2, 0, 1, 4)
        box.hide()
        return box

    def showEvent(self, e):
        # a remote that dropped connects now, as "Try again" did by hand, when that asks nothing on
        # the TV (a "denied" one is left for the user to retry)
        if SV.is_sv(self.state.device) and self.state.sv.asks_nothing():
            self.state.sv.link_up()
        self.sync()
        if self._adb_mode is None and self._adb_phase in ("allow", "enable"):    # closed while it waited: it looks again
            self._adb_start_watch(self._adb_phase, 120 if self._adb_phase == "allow" else 300)
        lay = self.body.layout()                         # everything is connected: the TV first, then the steps
        lay.removeWidget(self.tools)
        lay.insertWidget(lay.indexOf(self.adb_card) + 1 if self.progress.text() != tr("Всё подключено")
                         else lay.indexOf(self.find_card), self.tools)
        # Do NOT auto-run adb_connect on open — that re-prompts the TV every time
        super().showEvent(e)

    def run_all(self):
        self.auto = True
        self.find()

    def find(self):
        self._searched = True
        if not self.state.scanning:
            self.state.scan()            # Cast + Samsung / Miracast; keeps the chosen TV and TVs added by IP
        self.sync()

    def auto_next(self):
        """After the search of "Find and connect everything": the remote, then ADB."""
        self.auto = False
        s = self.state
        if not s.device:
            return
        if SV.is_sv(s.device):
            if s.device.get("kind") == "samsung" and s.sv.remote.state in ("off", "error", "denied"):
                s.sv.remote.connect_to(s.device)
            return
        if not s.tv_paired and s.tv_pairing in ("idle", "failed"):
            s.start_pairing()
        # ADB once, and not while the TV is known to refuse (each try re-asks on its screen)
        if not s.adb_ok() and _adb_cached(s.ip or "") != "unauthorized":
            self.adb_connect()

    def _pin(self):
        code = self.pin.text().strip().upper()
        if len(code) == 6 and self.state.tv_pairing == "pin":
            self.pin.clear()
            self.state.atv.finish_pairing(code)

    def sync(self):
        if not self.isVisible():
            return
        s = self.state
        if s.ip != self._seen_ip or s.turn != self._seen_turn and not self._picking:
            self._seen_ip, self._seen_turn = s.ip, s.turn      # another TV (or this one anew): its ADB starts from scratch
            self._adb_stop_watch()
            self._adb_phase, self._adb_msg = "idle", ""
            if not (self.wip.hasFocus() or self.wconn.hasFocus()):   # the manual fields follow the TV
                port = adb_port_for(s.ip) if s.ip else 5555
                self.wip.setText(s.ip or "")
                self.wconn.setText(str(port) if port != 5555 else "")
        if self._was_scanning and not s.net_scanning and self.auto:
            QTimer.singleShot(200, self.auto_next)
        self._was_scanning = s.net_scanning
        if self._adb_mode and s.adb_ok():               # connected meanwhile (the panel, a command)
            self._adb_stop_watch()
        self.adb_card.setVisible(not SV.is_miracast(s.device))
        adb = self._adb_view()
        views = [(self.find_card, self._find_view()), (self.remote_card, self._remote_view()),
                 (self.adb_card, adb)]
        # one accent button in the window: the first step that still needs something leads
        lead = next((c for c, vw in views if c.isVisibleTo(self) and vw["st"] not in ("ok", "skip")), None)
        changed = False
        for c, vw in views:
            changed |= c.show_view(**vw, lead=c is lead)
        sv = SV.is_sv(s.device)
        self.pin.setVisible(not sv and s.tv_pairing in ("pin", "verifying"))
        self.pin.setEnabled(s.tv_pairing == "pin")
        self.wcode.setVisible(adb["st"] == "need" and self._adb_phase == "code")
        WFA.look(s)
        changed |= self.wifi.sync()
        changed |= self.agent.sync()
        self.agent.setVisible(AUI.WA.info(s) is not None)
        ok = adb["st"] == "ok"
        if ok != self.tools.isVisible():
            self.tools.setVisible(ok)
            changed = True
        if ok:
            self._tools_sync()
        # the top button does two steps at once: with one of them done, or begun, the step's own is the same
        both = bool(s.device) and not self.auto and P.adb_available() \
            and all(vw["st"] == "off" for _c, vw in views[1:])
        name = TA.clean_name((s.device or {}).get("name") or s.ip or "")
        key = (both, name)
        if key != self._go_key:
            self._go_key = key
            # a quiet button: the step below that needs you has the blue one
            short = name if len(name) <= 24 else name[:23] + "…"
            self.go.setText(tr("Подключить «%s»") % short)
            lead_icon(self.go, line_icon("bolt", 15, T.accent), 15)
            self.go.setStyleSheet(outline_css())
            self.go.setToolTip(tr("Свяжет пульт и включит ADB. Что нажать на ТВ — в шагах ниже."))
            self.go.setVisible(both)
            changed = True
        if changed:                                      # sync runs on every state change: only then
            states = [vw["st"] for c, vw in views if c.isVisibleTo(self) and vw["st"] != "skip"]
            self.bar.set_states(states)
            done = sum(x == "ok" for x in states)
            self.progress.setText(tr("Всё подключено") if done == len(states) else
                                  tr("Готово {0} из {1}").format(done, len(states)))
            self.progress.setStyleSheet(f"color:{Theme.css(T.green if done == len(states) else T.fg_a(0.7))};"
                                        "background:transparent")
            self.done_mark.set_done(done == len(states), animate=self._synced)
            self._synced = True
            self._fit_later()

    def _find_view(self) -> dict:
        # One window finds and chooses the TV (fling_devices.DevicePicker: the list fills in
        # while it searches, add by address, Tailscale TVs); this step only opens it.
        s = self.state
        if s.net_scanning or (s.scanning and not s.device):      # Miracast alone takes up to 25 s
            return dict(st="run", info="Ищу ТВ в сети… (до 10 с)",
                        extras=(("Открыть список…", self._picker, "tv"),))
        if s.device:
            d = s.device
            what = " · ".join(x for x in (d.get("model"), d["ip"] if _is_ipv4(d.get("ip", "")) else None) if x)
            return dict(st="ok", info=f"{TA.clean_name(d['name'])}" + (f" — {what}" if what else ""),
                        extras=(("Выбрать другой…", self._picker, "tv"),))
        if self._searched:
            return dict(st="fail", info=D.SAID.get(s.search_note, "Ничего не нашлось."),
                        # no network, or a VPN in the way: the line above says what to do, the TV is not to blame
                        help_lines=() if s.search_note in ("offline", "vpn") else
                                   ("Подключите компьютер и ТВ к одному роутеру.",
                                    "Включите ТВ.",
                                    "Или добавьте ТВ по IP. Адрес — на ТВ: Настройки → Сеть."),
                        primary=("Найти и выбрать…", self._picker, "search"))
        return dict(st="off", info="FlingPort найдёт ТВ в вашей сети.",
                    primary=("Найти и выбрать…", self._picker, "search"))

    def _remote_view(self) -> dict:
        s = self.state
        if not s.device:
            return dict(st="off", info="Сначала выберите ТВ.")
        if SV.is_miracast(s.device):
            return dict(st="skip", info="Miracast — только повтор экрана. Пульт и ADB не нужны.")
        if SV.is_sv(s.device):                          # Samsung, LG, Roku, Philips, Panasonic, Kodi
            return self._net_remote_view(s.device)
        p = s.tv_pairing
        if s.tv_paired:
            return dict(st="ok", info="Стрелки, приложения и ввод текста работают.",
                        extras=(("Связать заново", s.start_pairing, "link"),))
        if p == "starting":
            return dict(st="run", info="Связываюсь с ТВ…")
        if p == "verifying":
            return dict(st="run", info="Проверяю код…")
        if p == "pin":
            return dict(st="need", info="Введите код с экрана ТВ:",
                        help_lines=("Буквы A–F и цифры, в любой раскладке.",),
                        primary=("Связать", self._pin, "chain"),
                        extras=(("Показать код заново", s.start_pairing, "link"),))
        if p == "failed":
            return dict(st="fail", info=s.tv_pairing_msg or "Не вышло.",
                        help_lines=() if s.tv_pairing_msg == ATV.WRONG_CODE else
                                   ("Проверьте, что ТВ включён и в одной сети с компьютером.",
                                    "Нажмите «Попробовать снова» — на ТВ появится новый код."),
                        primary=("Попробовать снова", s.start_pairing, "refresh"))
        return dict(st="off", info="Стрелки, приложения и ввод текста с компьютера.",
                    help_lines=("Нажмите «Подключить» и введите код с экрана ТВ.",),
                    primary=("Подключить", s.start_pairing, "chain"))

    # what each network remote needs, in the TV's own words (fling_nettv, fling_samsung)
    _NET_HELP = {
        "samsung": ("На ТВ: Настройки → Общие → Диспетчер внешних устройств → "
                    "Диспетчер подключения устройств: разрешите Fling.",),
        "webos": ("Нажмите «Попробовать снова» и выберите «Принять» на ТВ его пультом.",),
        "roku": ("На Roku: Settings → System → Advanced system settings → Control by mobile apps → "
                 "Network access: Default.",),
        "viera": ("На ТВ: Меню → Сеть → Настройки приложения TV Remote → TV Remote: Вкл.",),
        "kodi": ("В Kodi: Настройки → Сервисы → Управление → «Разрешить удалённое управление по HTTP».",),
        "philips": ("На Philips: при включённом эфире наберите на пульте ТВ 5646877223 — так включается JointSpace.",),
        "vizio": ("На Vizio введите код с экрана ТВ (сопряжение SmartCast).",),
        "bravia": ("На Bravia: Настройки → Сеть → IP-управление → Pre-Shared Key — тот же ключ в FlingPort.",),
        "vidaa": ("Для Hisense VIDAA укажите пути к своему клиентскому сертификату и ключу "
                  "(FlingPort не поставляет сертификаты приложения).",),
    }

    def _net_remote_view(self, d) -> dict:
        s = self.state
        kind = d.get("kind")
        name = "Samsung" if kind == "samsung" else SV.NT.KINDS.get(kind, "ТВ")
        again = ("Попробовать снова", lambda: s.sv.remote.connect_to(d), "refresh")
        st = s.sv.remote.state
        if st == "ready":
            return dict(st="ok", info=f"{name}: пульт подключён.")
        if st == "connecting":
            return dict(st="run", info="Подключаюсь к ТВ…")
        if st == "waiting":
            return dict(st="need", info="ТВ спрашивает разрешение.",
                        help_lines=("Подтвердите на ТВ его пультом.",))
        tip = self._NET_HELP.get(kind, ())
        if st == "denied":
            if kind == "kodi":
                # the button asks for them (Kodi's remote opens its login window on a retry)
                return dict(st="fail", info="Kodi просит логин и пароль веб-сервера.",
                            help_lines=("Они в Kodi: Настройки → Сервисы → Управление.",),
                            primary=("Ввести логин и пароль…", again[1], "link"))
            return dict(st="fail", info="ТВ не разрешил подключение.",
                        help_lines=(*tip, "Нажмите «Попробовать снова»."), primary=again)
        if s.tv_status(d) is True:                      # it answers, the remote isn't up: not "TV is off"
            return dict(st="fail", info="ТВ в сети, но пульт не подключился.",
                        help_lines=(*(() if kind in ("samsung", "webos") else tip),
                                    "Нажмите «Попробовать снова»."), primary=again)
        return dict(st="fail", info="ТВ не отвечает — он выключен или в другой сети.", primary=again)

    def _adb_view(self) -> dict:
        s = self.state
        manual = ("Скрыть ручные поля" if self.adb_manual.isVisible() else "Вручную: IP и порт…",
                  self._adb_toggle_manual, "link")
        if not s.device:
            return dict(st="off", info="Сначала выберите ТВ.")
        if SV.is_sv(s.device):
            return dict(st="skip", info="У этого ТВ нет ADB, и он не нужен.")
        if not P.adb_available():
            if fling_tools.busy("adb"):
                return dict(st="run", info=fling_tools.ADB_FETCHING)
            if self._adb_no:
                return dict(st="fail", info=self._adb_no,
                            primary=("Попробовать снова", self.adb_connect, "refresh"))
            return dict(st="off", word="По желанию", info=_adb_missing_html(), rich=True,
                        primary=("Установить ADB", self.adb_connect, "install"))
        ph, msg = self._adb_phase, self._adb_msg
        connect = ("Подключить", self.adb_connect, "android")
        if ph == "run":
            return dict(st="run", info="Подключаюсь к ТВ по ADB…")
        if s.adb_ok():
            return dict(st="ok", info=f"Подключено ({_adb_serial(s.ip)}): панель видит, что играет на ТВ.")
        if ph == "allow":
            return dict(st="need", info="Ждём «Разрешить» на экране ТВ…",
                        help_lines=("На экране ТВ появился вопрос «Разрешить отладку по сети?».",
                                    "Отметьте «Всегда разрешать с этого компьютера» и нажмите «Разрешить».",
                                    "FlingPort подключится сам."),
                        extras=(("Проверить снова", self._adb_ask_again, "refresh"),))
        if ph == "code":
            return dict(st="need", info="Введите 6 цифр с экрана ТВ:",
                        primary=("Связать", self.adb_pair, "chain"), extras=(manual,))
        if ph == "enable":
            on_tv = (("Открыть настройки на ТВ", lambda: s.tv_key(KEY["settings"]), "gear")
                     if s.tv_paired else None)
            return dict(st="need", info="Включите на ТВ отладку. FlingPort подключится сам.",
                        help_lines=("Настройки → Система → Об устройстве → 7 раз нажмите «Сборка».",
                                    "Настройки → Система → Для разработчиков → включите «Отладка по USB» "
                                    "(или «Отладка по сети»).",
                                    "Android 11+: «Беспроводная отладка» → «Подключить по коду». FlingPort "
                                    "попросит код.",
                                    "Fire TV: «My Fire TV» → «About» → 7 раз нажмите на имя, затем «Developer "
                                    "options» → «ADB debugging»."),
                        primary=connect, extras=(on_tv, manual))
        if ph == "fail":
            return dict(st="fail", info=msg or "ТВ пока не пускает по ADB.",
                        primary=("Попробовать снова", self.adb_connect, "refresh"), extras=(manual,))
        if ph == "ok":                                  # it worked, then the link dropped
            return dict(st="off", info="Связь пропала. FlingPort переподключится сам.",
                        primary=connect, extras=(manual,))
        return dict(st="off", word="По желанию", info="Название и обложка того, что играет, LIVE и установка приложений.",
                    primary=connect, extras=(manual,))

    def _fit_later(self):
        if not self._fit_due:
            self._fit_due = True
            QTimer.singleShot(0, self._fit)

    def _fit(self):
        """Height to the content (no empty space, no scroll for the usual states) — until the
        user resizes the window by hand."""
        self._fit_due = False
        if self._fit_h is not None and self.height() != self._fit_h:
            return                                       # resized by hand: leave it
        scr = self.screen().availableGeometry() if self.screen() else None
        lay, w = self.body.layout(), self.area.viewport().width()
        want = (lay.heightForWidth(w) if lay.hasHeightForWidth() else self.body.sizeHint().height()) + 2
        if scr is not None:
            want = min(want, int(scr.height() * 0.88))
        want = max(want, 320 if scr is None else min(320, int(scr.height() * 0.88)))
        if want != self.height():
            self.resize(self.width(), want)
        self._fit_h = self.height()

    def _picker(self):
        """The one TV window: it searches (the list fills in as TVs answer), lists, adds by
        address and shows Tailscale TVs; the same window the panel's "Choose" opens."""
        self._searched = True
        panel = getattr(self.state, "_panel_ref", None)
        if panel is not None:
            D.open_picker(panel, by=self)

    def _adb_go(self, phase: str, msg: str = ""):
        self._adb_phase, self._adb_msg = phase, msg
        if phase in ("ok", "fail", "idle", "run"):
            self._adb_stop_watch()
        if phase != "code":
            self.wcode.clear()
        self.sync()

    def adb_ui(self, st: str, err: str = ""):
        """State._set_adb_ui: ADB went on / off / failed elsewhere (the panel, a command)."""
        if st == "ok":
            self._adb_go("ok")
        elif st == "off":
            self._adb_go("idle")
        elif st == "err" and self._adb_phase not in ("allow", "code", "enable"):
            self._adb_go("fail", err)

    def _parse_ip_port(self, text: str) -> tuple[str | None, int | None]:
        """Accept `192.168.1.50`, `192.168.1.50:37123`, or a bare port."""
        t = (text or "").strip()
        if not t:
            return None, None
        if ":" in t:
            host, _, rest = t.rpartition(":")
            host, rest = host.strip(), rest.strip()
            port = int(rest) if rest.isdigit() else None
            if host and _is_ipv4(host):
                return host, port
            if not host and rest.isdigit():
                return None, int(rest)
            return None, None
        if _is_ipv4(t):
            return t, None
        if t.isdigit():
            return None, int(t)
        return None, None

    def _adb_endpoint(self) -> tuple[str | None, int | None, str | None]:
        """IP + port from the manual fields (and optional IP:port paste). Error string if invalid."""
        raw_ip, raw_port = self.wip.text().strip(), self.wconn.text().strip()
        ip_a, port_a = self._parse_ip_port(raw_ip)
        ip_b, port_b = self._parse_ip_port(raw_port)
        if ip_b and port_b:                              # IP:port pasted into the port box: split it
            if not raw_ip:
                self.wip.setText(ip_b)
            if raw_port == f"{ip_b}:{port_b}":
                self.wconn.setText(str(port_b))
        ip = ip_a or ip_b or self.state.ip
        port = port_a or port_b
        if raw_ip and not ip_a and not ip_b and ":" not in raw_ip and not _is_ipv4(raw_ip):
            return None, None, "IP ТВ — четыре числа через точку (пример: 192.168.1.50) или «IP:порт»."
        if raw_port and port_b is None and ip_b is None:
            return None, None, "Порт ADB — только цифры (или вставьте «IP:порт» с экрана ТВ)."
        if not ip:
            return None, None, "Впишите IP телевизора или найдите ТВ выше."
        if not _is_ipv4(ip):
            return None, None, "IP ТВ — четыре числа через точку (пример: 192.168.1.50)."
        return ip, port, None

    def _on_adb_endpoint_edited(self):
        # Split a pasted "IP:port" into the two boxes and remember the port
        for box in (self.wip, self.wconn):
            ip, port = self._parse_ip_port(box.text())
            if ip and port and ":" in box.text():
                self.wip.setText(ip)
                self.wconn.setText(str(port))
                break
        ip, port, _ = self._adb_endpoint()
        c = self.state.conf             # not a fresh copy: State.conf is shared (Lounge, Samsung tokens)
        if port:
            c["adb_port"] = port
        if ip:
            c["adb_ip"] = ip
        if ip or port:
            save_conf(c)

    def _use_adb_ip(self, ip: str):
        """Prefer the typed IP as the current TV for ADB (and the rest of the panel)."""
        s = self.state
        if s.device and s.device.get("ip") == ip:
            return
        known = next((d for d in s.devices if d.get("ip") == ip), None)
        if known:
            s.select_device(known)
            return
        d = {"ip": ip, "name": ip, "model": "", "manual": True}
        s.devices = [x for x in s.devices if x.get("ip") != ip] + [d]
        s.conf["manual"] = [x for x in s.conf.get("manual", []) if x.get("ip") != ip] + [d]
        s.select_device(d)                               # the last TV's state and session end with it

    def _adb_toggle_manual(self):
        self.adb_manual.setVisible(not self.adb_manual.isVisible())
        self.sync()

    def _adb_target(self) -> tuple[str | None, int | None]:
        """The TV and port for ADB: the manual fields when open, else the selected TV."""
        if self.adb_manual.isVisible():
            ip, port, err = self._adb_endpoint()
            if err:
                self._adb_go("fail", err)
                return None, None
            self._on_adb_endpoint_edited()
        else:
            ip, port = self.state.ip, None
            if not ip or not _is_ipv4(ip):
                self._adb_go("fail", "Сначала выберите ТВ выше или впишите IP.")
                return None, None
        self._seen_ip, self._picking = ip, True          # typed by hand: not "another TV"
        try:
            self._use_adb_ip(ip)
        finally:
            self._seen_turn, self._picking = self.state.turn, False
        self._adb_ip = ip
        return ip, port

    def adb_connect(self, fresh: bool = False):
        """One button: the selected TV, the port it announces (or the one that worked), and then
        whatever the TV needs — "Allow" on its screen, a pairing code, or debugging switched on.
        fresh=True drops this TV's adb link first (Reconnect) — only this one, never the server."""
        if not P.adb_available():
            self._adb_fetch()
            return
        ip, port = self._adb_target()
        if not ip:
            return
        self._adb_go("run")
        turn = self.state.turn

        def work():
            if fresh:
                _adb_do("disconnect", _adb_serial(ip, port), timeout=8)
            tried = adb_mdns(0).get(ip, {})
            return adb_state(ip, force=True, port=port), adb_mdns(0).get(ip, {}), tried
        self.state.bg(work, lambda r, e: self._late(ip, turn) or self._adb_after(ip, *(r or ("offline", {}))),
                      own=True)                          # someone looks at "Connecting…": not behind another job

    def _late(self, ip, turn) -> bool:
        """The answer is for a TV chosen before: it changes nothing, and nothing waits for it."""
        if ip == self.state.ip and turn == self.state.turn:
            return False
        if self._adb_phase == "run" and self._adb_ip == ip:
            self._adb_go("idle")
        return True

    def _adb_fetch(self):
        """No adb on this computer: download it from Google, then go on connecting."""
        if fling_tools.busy("adb"):
            return
        self._adb_no = None

        def done(err, e):
            self._adb_no = str(e or err) if e or err else None
            self.sync()
            if not self._adb_no and self.isVisible():
                self.adb_connect()
        self.state.bg(fling_tools.need_adb, done, own=True)
        QTimer.singleShot(100, self.sync)                # the job is on the board by then

    def _adb_ask_again(self):
        """ "Check again" while the TV should be asking: a question that was closed on the TV comes
        back only on a new connection (`adb connect` says "already connected" to a refused one)."""
        self.adb_connect(fresh=True)

    def _adb_after(self, ip, st, ann, tried=None):
        print(f"adb: {ip} -> {st}, announces {ann}", flush=True)
        if ip != self.state.ip:                          # another TV chosen meanwhile: not its answer
            return
        self._adb_seen = {(tried or {}).get(k) for k in ("connect", "adb")}
        if st == "device":
            self._adb_go("ok")
            self.state.poll_tvm()
            self.state._set_adb_ui("ok")
            self._fetch_info(ip)
        elif st == "unauthorized":
            self._adb_go("allow")
            self._adb_start_watch("allow", 120)
            self.state._set_adb_ui("err", "Ждём «Разрешить» на экране ТВ…")
        elif st == "missing":
            self.sync()
        elif ann.get("pairing"):
            self._adb_ask_code()
        elif why := adb_why(ip):
            self._adb_go("fail", why)
            self.state._set_adb_ui("err", why)
        else:
            self._adb_go("enable")
            self._adb_start_watch("enable", 300)
            self.state._set_adb_ui("err", "ТВ пока не пускает по ADB.")

    def _adb_ask_code(self):
        self._adb_stop_watch()
        self._adb_go("code")
        self.wcode.setFocus()

    def _adb_start_watch(self, mode: str, seconds: int):
        self._adb_mode, self._adb_until = mode, time.monotonic() + seconds
        self._adb_busy = False
        self._adb_watch.start()

    def _adb_stop_watch(self):
        self._adb_mode = None
        self._adb_watch.stop()

    def _adb_tick(self):
        """While waiting for the user at the TV: "allow" — has the TV accepted this computer?
        "enable" — has debugging appeared on the network (then connect, or ask for the code)?"""
        ip, mode = self._adb_ip, self._adb_mode
        if not ip or not mode or time.monotonic() > self._adb_until or not self.isVisible():
            over = bool(ip and mode and self.isVisible())
            self._adb_stop_watch()
            if over:                                     # nobody answered on the TV: "FlingPort connects by itself" is over
                self._adb_go("fail")
            return
        if self._adb_busy:
            return
        self._adb_busy = True

        def work():
            if mode == "allow":
                links = [(st, serial) for serial, st in _adb_links().items() if serial.startswith(ip + ":")]
                links.sort(key=lambda x: x[0] != "device")       # an old port's dead link may be listed, too
                return ("state", *links[0]) if links else ("state", "gone", "")
            return ("mdns", adb_mdns(0).get(ip, {}), "")

        def done(r, e):
            self._adb_busy = False
            if not r or self._adb_mode != mode:
                return
            kind, val, serial = r
            if kind == "state" and val == "device":
                p = serial.rpartition(":")[2]
                c = self.state.conf
                if p.isdigit():
                    c.setdefault("adb_ports", {})[ip] = int(p); c["adb_port"] = int(p); save_conf(c)
                _adb_good(ip)
                self._adb_after(ip, "device", {})
            elif kind == "mdns" and val.get("pairing"):
                self._adb_ask_code()
            # a port that has just been tried (debugging is on, this computer not paired): the code
            # is what's missing, and trying it over and over blinked the help away every 3 s
            elif kind == "mdns" and {val.get("connect"), val.get("adb")} - self._adb_seen - {None}:
                self._adb_stop_watch()
                self.adb_connect()
        self.state.bg(work, done)

    def adb_pair(self):
        """Android 11+: `adb pair` with the code from "Pair with code", then connect."""
        if not P.adb_available():
            self.sync()
            return
        code = re.sub(r"\D", "", self.wcode.text())
        if len(code) != 6:
            return
        typed = self.wport.text().strip() if self.adb_manual.isVisible() else ""
        if self.adb_manual.isVisible():
            ip = self._adb_target()[0]
            if not ip:
                return
        else:
            ip = self._adb_ip or self.state.ip
        self._adb_go("run")
        turn = self.state.turn

        def work():
            port = typed if typed.isdigit() else adb_mdns(0).get(ip, {}).get("pairing")
            if not port:
                return "no-pairing-port"
            r = _adb_do("pair", f"{ip}:{port}", code, timeout=20)
            return ((r.stdout or "") + (r.stderr or "")).strip() if r else "ТВ не ответил"

        def done(out, e):
            if self._late(ip, turn):                     # another TV chosen meanwhile: it isn't asked
                return
            if out and "Successfully paired" in out:
                _MDNS["at"] = -99.0                      # the connect port appears right after pairing
                soon(self, 1200, lambda: ip == self.state.ip and self.adb_connect())
            elif out == "no-pairing-port":
                self._adb_go("fail", "Код на ТВ устарел. На ТВ: «Беспроводная отладка» → «Подключить по коду» — "
                                     "введите новый.")
            elif out and out.startswith("Failed:"):      # adb doesn't tell a wrong code from a closed window
                self._adb_go("fail", "Код не подошёл. На ТВ: «Беспроводная отладка» → «Подключить по коду» — "
                                     "введите новый.")
            else:
                self._adb_go("fail", tr("Не вышло: ") + tr(str(out or e or "")))
        self.state.bg(work, done, own=True)

    def _adb_tool(self, action: str):
        if action == "info":
            self._fetch_info(self.state.ip, force=True)
        elif action == "reconnect":
            self.adb_connect(fresh=True)
        elif action == "tvtweaks":
            tvtweaks().open_window(self.state)       # only looks; changes need a tick and a confirm
        else:
            adb_tool(self.state, action, self)

    def _fetch_info(self, ip, force: bool = False):
        """Model, Android version, screen and storage — one adb call, once per TV (or on request)."""
        if not ip or (ip in self._info and not force) or self._info.get(ip, 0) is None:
            return
        self._info[ip] = None                            # asking

        def done(r, e):
            info = self._info[ip] = r if r and r.get("model") else {}
            self._tools_sync()
            if info:
                self.state.bg(lambda: TVI.count_apps(ip), lambda n, e: counted(info, n))

        def counted(info, n):
            if n and self._info.get(ip) is info:         # not asked anew meanwhile
                self._info[ip] = {**info, "apps": n}
                self._tools_sync()
        self.state.bg(lambda: adb_tv_info(ip), done)
        self._tools_sync()

    def _tools_sync(self):
        s = self.state
        ip = s.ip or ""
        if ip not in self._info:
            soon(self, 0, lambda: self._fetch_info(ip))
        i = self._info.get(ip)
        name = s.device["name"] if s.device else ""
        key = (name, ip, None if i is None else tuple(sorted(i.items())))
        if key == getattr(self, "_tools_key", None):     # sync runs on every state change: cheap
            return
        self._tools_key = key
        self.tools.show_tv(TA.clean_name(name), i, _adb_serial(ip))


# ---------------------------------------------------------------- "How to use" window

HELP_BADGE = 18


def help_badge(p: QPainter, c: QPointF, n: int) -> None:
    """The number that ties a line of the guide to a part of its picture."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(T.accent)
    p.drawEllipse(c, HELP_BADGE / 2, HELP_BADGE / 2)
    p.setPen(T.bg)
    p.setFont(font(11, QFont.Weight.Bold))
    p.drawText(QRectF(c.x() - HELP_BADGE / 2, c.y() - HELP_BADGE / 2, HELP_BADGE, HELP_BADGE),
               Qt.AlignmentFlag.AlignCenter, str(n))


class HelpMark(QWidget):
    """What a line of the guide starts with: its part's number, or a dot."""
    def __init__(self, n=None):
        super().__init__()
        self.n = n
        self.setFixedSize(HELP_BADGE + 2, HELP_BADGE + 2)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        if self.n:
            help_badge(p, c, self.n)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(T.fg_a(0.4))
            p.drawEllipse(c, 2.5, 2.5)


_HELP_PM: dict = {}


class HelpShot(QWidget):
    """A picture of a FlingPort window from fling_help_shots, cut to some of its parts, with the
    parts the text names outlined and numbered in the margin."""
    GUTTER = HELP_BADGE + 8

    def __init__(self, variant: str, window: str, cut: tuple, marks: list, max_w: int, max_h: int):
        super().__init__()
        import fling_help_shots as HS
        shot = HS.SHOTS[variant][window]
        self._scale = HS.SCALE
        k = (variant, window)
        if k not in _HELP_PM:
            pm = QPixmap()
            pm.loadFromData(base64.b64decode("".join(shot["png"])), "PNG")
            _HELP_PM[k] = pm
        self._pm = _HELP_PM[k]
        W, H = shot["size"]
        crop = QRect(0, 0, W, H)
        if cut:
            crop = QRect()
            for name in cut:
                crop = crop.united(QRect(*shot["rects"][name]))
            # the whole width of the window the parts are in (the panel's picture has two)
            wins = [QRect(*shot["rects"][n]) for n in ("win_remote", "win_side") if n in shot["rects"]]
            win = next((w for w in wins if w.contains(crop)), QRect(0, 0, W, H))
            crop = QRect(win.x(), max(0, crop.y() - 8), win.width(), min(H, crop.bottom() + 9) - max(0, crop.y() - 8))
        self._crop = crop
        self._marks = [(n, QRect(*shot["rects"][name]).intersected(crop)) for n, name in marks]
        self._right = any(self._at_right(r) for _, r in self._marks)
        side = self.GUTTER * (2 if self._right else 1) if self._marks else 0
        self._k = min(1.0, (max_w - side) / crop.width(), max_h / crop.height())
        self._left = self.GUTTER if self._marks else 0
        self.setFixedSize(int(round(crop.width() * self._k)) + side, int(round(crop.height() * self._k)))

    def _at_right(self, r: QRect) -> bool:
        """A part numbered in the right margin."""
        return r.center().x() - self._crop.x() > self._crop.width() * 0.6 and r.width() < self._crop.width() / 2

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        k, c, s = self._k, self._crop, self._scale
        box = QRectF(self._left + 0.5, 0.5, c.width() * k - 1, self.height() - 1)
        path = QPainterPath()
        path.addRoundedRect(box, 10, 10)
        p.fillPath(path, T.bg)
        p.setClipPath(path)
        p.drawPixmap(box, self._pm, QRectF(c.x() * s, c.y() * s, c.width() * s, c.height() * s))
        p.setClipping(False)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(T.fg_a(0.16), 1))
        p.drawPath(path)
        placed = []
        for n, r in self._marks:
            rr = QRectF(self._left + (r.x() - c.x()) * k, (r.y() - c.y()) * k, r.width() * k, r.height() * k)
            # a little air at the sides, so that the frame stands round the part and not on its
            # first thing (the footer's status dot was cut by it); never outside the picture
            rr = rr.adjusted(-3, 1, 3, -1).intersected(box.adjusted(1, 1, -1, -1))
            y = min(max(rr.center().y(), HELP_BADGE / 2 + 1), self.height() - HELP_BADGE / 2 - 1)
            placed.append((n, rr, y, self._at_right(r)))
        for n, rr, y, right in placed:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(T.accent, 1.6))
            p.drawRoundedRect(rr, 6, 6)
            # another part between this one and the margin, on the same line: its number would sit
            # under that part's number and its line would cross that part. The number goes onto
            # this part's own corner instead.
            blocked = any(o is not rr and oright == right and abs(oy - y) < HELP_BADGE + 2
                          and (orr.left() >= rr.right() if right else orr.right() <= rr.left())
                          for _, orr, oy, oright in ((m[0], m[1], m[2], m[3]) for m in placed) for o in (orr,))
            # …and so does a part that stands away from the picture's edge: something else of the
            # window is between them, and the line ran through it ("Menu" beside the second window's key)
            far = (box.right() - rr.right() if right else rr.left() - box.left()) > HELP_BADGE
            if blocked or far:
                near = [o for _, o, oy, _ in placed if o is not rr and abs(oy - y) < HELP_BADGE]
                ends = (rr.left(), rr.right()) if right else (rr.right(), rr.left())
                # the corner with no other part at it ("Apps" and "Remote | LIVE" stand side by side)
                free = [x for x in ends if all(min(abs(x - o.left()), abs(x - o.right())) > HELP_BADGE for o in near)]
                help_badge(p, QPointF((free or ends)[0], max(rr.top(), HELP_BADGE / 2 + 1)), n)
                continue
            x = box.right() + self.GUTTER - HELP_BADGE / 2 if right else HELP_BADGE / 2
            p.drawLine(QPointF(x + (-HELP_BADGE / 2 if right else HELP_BADGE / 2), y),
                       QPointF(rr.right() if right else rr.left(), y))
            help_badge(p, QPointF(x, y), n)


class HelpTray(QWidget):
    """The tray by the clock, drawn: where the icon is and what it says."""
    @staticmethod
    def _pic(px, dpr, link, look):
        """As the tray has it."""
        pm = TI.draw(round(px * dpr), look, None, fling_themes.icon_colors(getattr(T, "icon_set", "fling"), getattr(T, "icon_accent", QColor("#3E8BFF"))))
        pm.setDevicePixelRatio(dpr)
        return pm

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self); v.setContentsMargins(0, 56, 0, 8); v.setSpacing(0)
        row = SMALL.Flow(14)                                # long names go on in the next line
        dpr = self.devicePixelRatioF()
        for link, look, text in ((True, "connected", "ТВ на связи"), (False, "lost", "Не отвечает"),
                                 (None, "connecting", "Подключаюсь…"), (True, "casting", "Трансляция"),
                                 (None, "none", "ТВ не выбран")):
            w = QWidget()
            h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(5)
            ic = QLabel(); ic.setPixmap(self._pic(22, dpr, link, look))
            h.addWidget(ic); h.addWidget(label(text, 11, T.fg_a(0.75)))
            row.addWidget(w)
        v.addLayout(row)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        dpr = self.devicePixelRatioF()
        bar = QRectF(0.5, 0.5, min(296, self.width()) - 1, 38)
        p.setPen(QPen(T.fg_a(0.16), 1))
        p.setBrush(T.fg_a(0.06))
        p.drawRoundedRect(bar, 10, 10)
        y = bar.center().y()
        x = bar.right() - 14
        p.setFont(font(11.5))
        p.setPen(T.fg_a(0.75))
        clock = QRectF(x - 44, bar.top(), 44, bar.height())
        p.drawText(clock, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "12:30")
        x = clock.left() - 12
        for name in ("spk", "waves"):
            p.drawPixmap(QPointF(x - 15, y - 7.5), glyph(name, 15, T.fg_a(0.55)).pixmap(QSize(15, 15), dpr))
            x -= 27
        icon = QRectF(x - 20, y - 10, 20, 20)
        p.drawPixmap(icon.topLeft(), self._pic(20, dpr, True, "connected"))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(T.accent, 1.6))
        p.drawRoundedRect(icon.adjusted(-5, -5, 5, 5), 7, 7)
        if P.IS_WIN:                                           # the arrow that holds hidden icons
            cx = icon.left() - 24
            p.setPen(QPen(T.fg_a(0.75), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline([QPointF(cx - 4.5, y + 2), QPointF(cx, y - 2.5), QPointF(cx + 4.5, y + 2)])


class HelpWindow(QWidget):
    """The guide from fling_help, in the app's language: topics on the left, and for each a picture
    of the real window with its parts numbered, beside the lines that explain them."""
    SIDE = 228

    def __init__(self):
        super().__init__(None, Qt.WindowType.Window)
        from PyQt6.QtWidgets import QButtonGroup, QScrollArea, QStackedWidget
        import fling_help
        import fling_settings
        if fling_settings.F is None:                           # its icons ask the theme through it
            fling_settings.F = sys.modules[__name__]
        window_base(self, tr("FlingPort — как пользоваться"))
        fit_window(self, 864, 640, 740, 460)
        self._lang = "ru" if is_russian() else "en"
        self._variant = f"{self._lang}-{'dark' if T.dark else 'light'}"
        self.topics = fling_help.topics(self._lang, P.IS_WIN)
        root = QHBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        side = QFrame(); side.setObjectName("side"); side.setFixedWidth(self.SIDE)
        side.setStyleSheet(f"QFrame#side{{background:{Theme.css(T.fg_a(0.035))};"
                           f"border-right:1px solid {Theme.css(T.fg_a(0.08))}}}")
        sl = QVBoxLayout(side); sl.setContentsMargins(10, 14, 10, 12); sl.setSpacing(2)
        self._side_head = head = h1(tr("Как пользоваться")); head.setContentsMargins(6, 0, 0, 10)
        sl.addWidget(head)
        self.nav, self._pages = {}, {}
        group = QButtonGroup(self); group.setExclusive(True)
        self.stack = QStackedWidget()
        for t in self.topics:
            b = QPushButton(); b.setText(t["title"].split(" — ")[0])
            b.setIcon(fling_settings.tile_icon(t["icon"], t["tint"], 20)); b.setIconSize(QSize(20, 20))
            b.setCheckable(True)
            b.setFont(font(12.5))
            b.setFixedHeight(32)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setToolTip(t["title"])
            b.setStyleSheet(
                f"QPushButton{{border:none;border-radius:7px;padding:0 8px;text-align:left;"
                f"background:transparent;color:{Theme.css(T.fg)}}}"
                f"QPushButton:hover{{background:{Theme.css(T.fg_a(0.06))}}}"
                f"QPushButton:checked{{background:{Theme.css(T.acc_a(0.2))};color:{Theme.css(T.fg)}}}")
            b.clicked.connect(lambda _=False, k=t["key"]: self.show_topic(k))
            group.addButton(b)
            sl.addWidget(b)
            self.nav[t["key"]] = b
            area = QScrollArea(); area.setWidgetResizable(True)
            area.setFrameShape(QFrame.Shape.NoFrame)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            area.setStyleSheet("QScrollArea{background:transparent}")
            self._pages[t["key"]] = area
            self.stack.addWidget(area)
        sl.addStretch(1)
        self.tour = TonalButton(BTN_R, "padding:0 10px;", accent=True)   # the first-run guide again
        self.tour.setText(" Пройти знакомство снова")
        self.tour.setIcon(glyph("play", 13, T.on_primary_container)); self.tour.setIconSize(QSize(13, 13))
        self.tour.setFont(font(12, QFont.Weight.DemiBold))
        self.tour.setFixedHeight(BTN_H + 2)
        self.tour.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tour.clicked.connect(lambda: fling_welcome.replay(sys.modules[__name__], self))
        sl.addWidget(self.tour)
        self._side = SMALL.side_scroll(side)
        root.addWidget(self._side)
        root.addWidget(self.stack, 1)
        self._fit_side()
        self._narrower = QTimer(self, singleShot=True, interval=120)
        self._narrower.timeout.connect(lambda: self._build(self._key))
        self._unused = QTimer(self, singleShot=True, interval=self.KEEP_MS)
        self._unused.timeout.connect(self._let_go)
        self.show_topic(HelpWindow.last or self.topics[0]["key"])

    KEEP_MS = 120000         # closed for so long, the guide goes: it holds 13 MB of memory
    last = None              # the topic it was on then

    def showEvent(self, e):
        self._unused.stop()
        super().showEvent(e)

    def hideEvent(self, e):
        super().hideEvent(e)
        self._unused.start()

    def _let_go(self):
        holder = self.holder
        if holder is None or getattr(holder, "_help", None) is not self:
            return
        if self.isVisible() or getattr(holder, "_view", None) is self:
            self._unused.start()
            return
        HelpWindow.last = self._key
        holder._help = None
        self.deleteLater()
        _HELP_PM.clear()
        sys.modules.pop("fling_help_shots", None)

    holder = None            # who keeps the window (open_help)

    def show_topic(self, key):
        area = self._pages.get(key)
        if area is None:
            return
        self._key = key
        self._build(key)
        self.nav[key].setChecked(True)
        turn_page(self.stack, area)

    def _build(self, key):
        """A page is built when first opened, and again when the window has become narrower (or as
        wide as at first): its picture has a fixed size, and its right part was cut off."""
        area, wide = self._pages[key], min(self.width(), 864)
        if area.widget() is not None and abs(wide - area.built) <= 4:
            return
        at = area.verticalScrollBar().value()
        area.built = wide
        area.setWidget(self._page(next(t for t in self.topics if t["key"] == key)))
        area.verticalScrollBar().setValue(at)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit_side()
        self._narrower.start()                                 # once it rests, not on every step

    def _fit_side(self):
        SMALL.side_icons(self._side, self.SIDE, (*self.nav.values(), self.tour), (self._side_head,),
                       self.width() < SMALL.NARROW)

    def _line(self, n, text) -> QWidget:
        import html
        row = QWidget()
        h = QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(8)
        h.addWidget(HelpMark(n), 0, Qt.AlignmentFlag.AlignTop)
        # `commands` in the monospace font instead of raw backticks
        text = tr(text)                              # whole English line → pack, else English
        body = re.sub(r"`([^`\n]+)`", lambda m: f'<span style="font-family:{P.MONO_FONT}">{m.group(1)}</span>',
                      html.escape(typo_ru(text), quote=False))
        b = label(f'<div style="white-space:pre-wrap">{body}</div>', 12.5, T.fg_a(0.82), wrap=True)
        b.setTextFormat(Qt.TextFormat.RichText)
        b.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)   # commands can be copied
        b.setContentsMargins(0, 1, 0, 0)
        h.addWidget(b, 1)
        return row

    def _page(self, t) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page); v.setContentsMargins(*PAGE_MARGINS); v.setSpacing(12)
        v.addWidget(label(tr(t["title"]), H1_PX, weight=QFont.Weight.Bold, wrap=True))
        numbers, marks = {}, []
        for name, _ in t["lines"]:
            if name and name not in numbers:
                numbers[name] = len(numbers) + 1
                marks.append((numbers[name], name))
        text = QVBoxLayout(); text.setContentsMargins(0, 0, 0, 0); text.setSpacing(9)
        if t["key"] == "start":
            text.addWidget(HelpTray())
        for name, line in t["lines"]:
            text.addWidget(self._line(numbers.get(name), line))
        text.addStretch(1)
        shot = None
        if t["picture"]:
            window, cut = t["picture"]
            low = 10 if self.height() < 480 else 0             # the topics' own scroll bar
            room = self.width() - self._side.widget().width() - low - PAGE_MARGINS[0] - PAGE_MARGINS[2] - 14
            shot = HelpShot(self._variant, window, cut, marks, room, 10000)
            if shot.height() > shot.width() and room >= 480:   # a tall picture: beside the text, if there is room for it
                shot = HelpShot(self._variant, window, cut, marks, min(300, int(room * 0.48)), 470)
                row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(18)
                row.addWidget(shot, 0, Qt.AlignmentFlag.AlignTop)
                row.addLayout(text, 1)
                v.addLayout(row, 1)
                return page
            v.addWidget(shot, 0, Qt.AlignmentFlag.AlignLeft)
        v.addLayout(text, 1)
        return page


def present(w):
    """Show a FlingPort window: in place of the panel while the panel is open, else on its own."""
    panel = PANEL[0] if PANEL else None
    if panel is not None and panel.isVisible():
        panel.open_view(w)
        return
    if panel is not None and panel._view is w:
        panel.close_view(animate=False)
    w.show(); w.raise_(); w.activateWindow()


PANEL: list = []


def open_help(holder):
    """Open (or raise) the single help window; `holder` keeps a reference so it isn't garbage-collected."""
    # Close Connect TV if open — avoid stacking two extra windows on the panel
    setup = getattr(holder, "_setup", None)
    if setup is not None:
        setup.hide()
    if not getattr(holder, "_help", None):
        holder._help = HelpWindow()
        holder._help.holder = holder
    present(holder._help)


def ask_login(state):
    """Once, after the first start from the login entry: keep it or turn it off."""
    from PyQt6.QtWidgets import QMessageBox
    state.conf["login_asked"] = True
    save_conf(state.conf)
    box = state._login_box = QMessageBox()
    box.setWindowTitle("FlingPort")
    box.setWindowIcon(tray_icon())
    box.setIcon(QMessageBox.Icon.Question)
    box.setText(tr("FlingPort запустился при входе в систему."))
    box.setInformativeText(tr("Включить снова: Настройки → «Запускать при входе»."))
    off = box.addButton(tr("Отключить автозапуск"), QMessageBox.ButtonRole.DestructiveRole)
    keep = box.addButton(tr("Оставить"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(keep); box.setEscapeButton(keep)
    box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)

    def done(_):
        if box.clickedButton() is off and login_enabled():
            toggle_login()
        state._login_box = None
    box.finished.connect(done)
    box.show()


SLEPT_S = 45             # the poll runs every 2 to 10 s: a longer gap means this computer slept
WAKE_GRACE_S = 25        # … and for so long after it a TV without an answer isn't "off"
RECHECK_MS = 2000        # after the chosen TV's first failed check the next one comes this soon


def cast_status_step(old: dict, new: dict, missed: int) -> dict:
    """What plays, after one more read of the Cast status. `missed`: reads in a row the TV didn't
    answer. One of them keeps what was shown (with the volume just read another way); from the
    second on it is `new`, the empty status."""
    if missed == 1 and old.get("state"):
        return {**old, **({"volume": new["volume"]} if new.get("volume") is not None else {})}
    return new


class Tray(QObject):
    ASK_S = 180                       # how long an answer to a click here may take (a cast: up to 120 s)

    def __init__(self, state: State, panel: Panel):
        super().__init__()
        self.state, self.panel = state, panel
        self._asked = None                # when something was asked for with the panel closed
        self._tracks = NC.TrackWatch()
        self._casting = (False, None)     # grey until the TV has answered
        self._pics = TI.Pictures(lambda: fling_themes.icon_colors(getattr(T, "icon_set", "fling"), getattr(T, "icon_accent", QColor("#3E8BFF"))))
        self._look, self._shown, self._tip = "none", None, None     # fling_trayicon.LOOKS; what the shell was given last
        self._wave, self._wave_left = None, 0
        self._wave_timer = QTimer(self, interval=300)
        self._wave_timer.timeout.connect(self._wave_tick)
        self.icon = QSystemTrayIcon()
        self._show_icon()
        self.icon.setToolTip("FlingPort")
        self.menu = QMenu()
        self.menu.aboutToShow.connect(self.build_menu)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self.activated)
        self.icon.show()
        # the process ends without Qt's own clean-up (P.hard_exit), and an icon nobody took away can stay by the
        # clock beside the new one after a restart or an update (Windows 11 clears it by itself)
        QApplication.instance().aboutToQuit.connect(self.icon.hide)
        if not P.IS_LINUX:                 # no notify-send: show toasts from the tray icon
            def toast(msg, title=None, icon=None):
                pic = QIcon(icon) if icon is not None and not isinstance(icon, QIcon) else icon   # a file or a pixmap
                if pic is None or pic.isNull():
                    pic = tray_icon()
                show = lambda: self.icon.showMessage(title or "FlingPort", msg, pic, 4000)
                if threading.current_thread() is threading.main_thread():
                    show()
                else:                      # a worker thread (catt output, toolkit jobs): widgets only on the UI thread
                    state.bridge.call.emit(show)
            P.set_notifier(toast)
        P.set_panel_notifier(self._in_panel)            # before the system's: the panel, while it can be seen
        QTimer.singleShot(1500, lambda: CF.tell_note(notify_send))
        # updates: checked by itself; on Windows downloaded, verified and installed when idle
        import fling_update
        self.updater = state.updater = fling_update.Updater(sys.modules[__name__], state, P.notify, QApplication.quit)
        self.icon.messageClicked.connect(lambda: self.updater.rel and open_settings(self.panel, "about"))
        self.updater.start()
        state.changed.connect(self.sync)
        self.overlay = SMTC.attach(sys.modules[__name__], state)
        self.timer = QTimer(interval=2000)
        self.timer.timeout.connect(self.poll)
        self.timer.timeout.connect(self._show_icon)         # another scale of the taskbar: drawn anew, else nothing
        self.timer.start()
        self._bg_at = time.monotonic()                  # the first background read a minute after start
        panel.installEventFilter(self)                   # shown: back to 2 s at once
        state.pause_polling = self.timer.stop            # the updater: nothing new before the setup
        state.resume_polling = self.timer.start

    def _in_panel(self, msg, title=None, icon=None) -> bool:
        """fling_platform.notify asks first here. True: taken care of."""
        if threading.current_thread() is threading.main_thread():
            return self.panel.notice.tell(msg, title, icon)
        # a worker thread cannot ask the panel: decided on the UI thread, where the system's follows if need be
        self.state.bridge.call.emit(lambda: self.panel.notice.tell(msg, title, icon) or P.system_notify(msg, title, icon))
        return True

    def eventFilter(self, obj, e):
        if obj is self.panel and e.type() == QEvent.Type.Show and self.timer.interval() != 2000:
            self.timer.setInterval(2000)
            QTimer.singleShot(0, self.state.check_online)
        return False

    def activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            # the icon's own screen: opened from the keyboard (Win+B, Enter) the mouse may be on another one
            r = self.icon.geometry()
            self.panel._asked_scr = QGuiApplication.screenAt(r.center()) if r.isValid() else None
            try:
                self.panel.toggle()
            finally:
                self.panel._asked_scr = None
        elif reason == QSystemTrayIcon.ActivationReason.MiddleClick:
            if self.state.panel == "casting":
                self.state.toggle_play()

    def poll(self):
        """Every 2 s while the panel is open or something plays; every 10 s otherwise, and
        then only the cheap ADB read (catt costs ~0.2 s CPU per call)."""
        st = self.state
        st.check_online()                          # green / red dots: throttled inside
        self._tick = getattr(self, "_tick", 0) + 1
        pinned = getattr(self.state, "_pinned", None)
        visible = self.panel.on_screen() or (pinned is not None and pinned.isVisible())
        playing = st.tvm_live or st.has_media or st.panel == "casting"
        battery_idle = not visible and on_battery()
        want = 2000 if visible or (not battery_idle and (playing or st.yt_live)) else 10000
        if self.timer.isActive() and self.timer.interval() != want:
            self.timer.setInterval(want)
        if battery_idle:                         # keep checking reachability, skip media reads
            return
        # panel closed: every 10 s while something plays on the TV, once a minute when idle —
        # each read is an adb.exe start (plus its conhost), six a minute added up for nothing
        now = time.monotonic()
        if not visible and now - self._bg_at < (10 if playing else 60) - 1:
            if st.yt_live:
                st.changed.emit()          # keep the tray tooltip clock moving
            return
        self._bg_at = now
        st.poll_bt()
        # Now-playing over ADB is one adb.exe start (plus its conhost) per read. Not needed while
        # the YouTube link reports it or the TV says it is off; with the panel open and nothing
        # playing, every 6 s is enough to notice a video that starts. While it plays: every 4 s —
        # the clock runs on by itself between reads (State.status), and FlingPort's own pause / seek
        # ask for a read right away.
        # With Fling Agent's push only a check now and then.
        every = 15 if st.agent_push else 2 if playing else 3
        if not st.yt_live and st.tv_on is not False and (not visible or self._tick % every == 0):
            st.poll_tvm()
        if st.yt_live:
            st.changed.emit()
        if visible:
            st.refresh()
        elif st.panel == "casting" and not st.tvm_live and not st.cast_stuck:
            st.refresh(with_tab=False)     # a real Cast session ADB can't see

    def sync(self):
        s = self.state
        casting = s.panel == "casting"
        link = True if casting else s.tv_status(s.device) if s.device else None
        ip = (s.device or {}).get("ip")
        look = TI.look(s.device, casting, link, ip in s.online and not link_unsure(*s._links.get(ip, (None, 0))),
                       link is True and s.remote_link() == "run")
        if (casting, link) != self._casting or look != self._look:
            self._casting, self._look = (casting, link), look
            self._wave, self._wave_left = None, 2                 # the link changed: the signal runs twice
            self._show_icon()
        self._wave_sync()
        tip = self._tip_now(look)
        if tip != self._tip:
            self._tip = tip
            self.icon.setToolTip(tip)
        self._track_changed()
        self._tell()

    def _tip_now(self, look) -> str:
        """The TV's name and its state in a word or two, and the title of what plays. No clock in it: it
        changed all the time, and Windows cuts a tooltip off after 127 characters."""
        def cut(text, n):
            text = " ".join(str(text or "").split())
            return text if len(text) <= n else text[:n - 1] + "…"
        s = self.state
        if not s.device and look != "casting":
            return trf("FlingPort — {state}", state=tr("ТВ не выбран"))
        name = cut((s.device or {}).get("name"), 40)
        state = {"casting": "Трансляция", "connecting": "Подключаюсь…", "lost": "Не отвечает"}.get(look)
        tip = trf("FlingPort — {what}", what=" · ".join(x for x in (name, tr(state) if state else "") if x))
        title = cut(s.status.get("title"), 50) if look == "casting" else ""
        return trf("{tip}\n{title}", tip=tip, title=title) if title else tip

    def ask(self, fn):
        """Do what the tray menu or a system-wide key asks. With the panel closed its error line is
        out of sight, so why it didn't work is said as a notification."""
        self._forget_old()
        self._asked = time.monotonic()
        fn()
        self._tell()

    def _forget_old(self):
        if not self.state.panel_visible():                       # an old error, nobody is looking at it
            self.state.last_error = self.state._told = None

    def _tell(self):
        s, msg = self.state, self.state.last_error
        if self._asked is None or not msg or msg.rstrip().endswith("…"):
            return
        if not s.panel_visible() and time.monotonic() - self._asked < self.ASK_S \
                and msg != getattr(s, "_told", None):            # State.cast says its own
            notify_send(msg)
        self._asked = None

    def _show_icon(self):
        now = (TI.small_icon_px(), self._look, self._wave, tuple(self._pics.colors()))
        if now != self._shown:
            self._shown = now
            self.icon.setIcon(self._pics.icon(self._look, self._wave, None if P.IS_WIN else TI.SIZES))

    def _wave_wanted(self) -> bool:
        """The signal in the logo runs twice after the link changed, then the picture stands still: it says
        the state by itself. Not with animations off, not on battery. Only "connecting" moves."""
        casting, _link = self._casting
        if self._wave_left <= 0 or not casting and not self.state.device:
            return False
        return self._look == "connecting" and MO.on() and not on_battery()

    def _wave_sync(self):
        if self._wave_wanted():
            if not self._wave_timer.isActive():
                self._wave_timer.start()
        elif self._wave_timer.isActive() or self._wave is not None:
            self._wave_timer.stop()
            self._wave, self._wave_left = None, 0
            self._show_icon()

    def _wave_tick(self):
        if self._wave == TI.DOTS - 1:            # a whole run shown: stop here, never mid-signal
            self._wave_left = max(0, self._wave_left - 1)
            if not self._wave_wanted():
                self._wave_sync()
                return
        self._wave = 0 if self._wave is None else (self._wave + 1) % TI.DOTS
        self._show_icon()

    def _track_changed(self):
        """A notice when another video / track has been playing for a while (switchable: "Notify when
        the video changes"; when exactly: fling_nowcard.TrackWatch)."""
        s = self.state
        st = s.status if s.panel == "casting" else {}
        title = (st.get("title") or "").strip()
        if title in ("YouTube", "Воспроизводится"):
            title = ""
        if not self._tracks.see(s.ip, title, st.get("content_id"), st.get("state") == "PLAYING"):
            return
        if not s.conf.get("notify_track", True) or self.state.panel_visible() or s.media.quiet_track:
            return                       # switched off, or the panel already shows it
        head, text, pic = track_notice(st, s.tv_app, TA.clean_name((s.device or {}).get("name") or ""))
        if P.IS_WIN:
            import fling_tvicons
            NC.show(head, text, cover_url(st), fling_tvicons.icon_file(s.tv_app), self.panel.show_panel)
        else:
            P.notify(text, head, pic)

    def _remote_row(self, m):
        """The urgent TV keys as a row of icons at the top of the tray menu: power, pause, mute.
        No words — the panel's own line icons, each named by its tooltip. Everything else about
        the TV is in the panel."""
        from PyQt6.QtWidgets import QToolButton
        s = self.state
        ink = QColor(T.fg)                         # as the menu's words (app_css)
        row = QWidget()
        h = QHBoxLayout(row); h.setContentsMargins(6, 4, 6, 4); h.setSpacing(2)

        casting = s.panel == "casting"
        playing = s.is_playing if casting else True

        def pause():
            if casting:
                s.toggle_play()                    # what FlingPort sent
            else:
                s.tv_key(85)                       # whatever plays on the TV: its play / pause key

        # only the keys you need at once: power, pause, mute. Volume, LIVE and the rest: the panel
        keys = [("power", "Питание", s.power_key, True),
                ("pause" if playing else "play", "Пауза" if playing else "Продолжить", pause, True),
                ("spk_slash", "Без звука", lambda: s.tv_key(164), True)]
        if not self._has_remote():                 # a Chromecast: what FlingPort sent there can be paused, its sound muted
            keys = keys[1:2] * casting + keys[2:] * bool(VK.mute_way(s))
        why = tr(VK.mute_why(s))
        if P.IS_LINUX:                             # the desktop draws this menu itself (over D-Bus): words only,
            for _name, tip, fn, _closes in keys:   # the row of buttons was an empty line there
                m.addAction(tr(tip), lambda f=fn: self.ask(f)).setEnabled(not (why and _name == "spk_slash"))
            return
        hover = QColor(ink); hover.setAlphaF(0.12)
        from PyQt6.QtWidgets import QSizePolicy as _SP
        for name, tip, fn, closes in keys:
            b = QToolButton()
            b.setIcon(glyph(name, 20, ink, 1.7)); b.setIconSize(QSize(20, 20))
            b.setMinimumSize(38, 34)
            b.setSizePolicy(_SP.Policy.Expanding, _SP.Policy.Fixed)   # the row fills the menu's width
            b.setAutoRaise(True)
            b.setToolTip(tip)
            if name == "spk_slash":
                VK.dress(b, s, tip)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"QToolButton{{border:none;border-radius:6px;background:transparent}}"
                            f"QToolButton:hover{{background:{Theme.css(hover)}}}")
            b.clicked.connect(lambda _=False, f=fn, c=closes: (self.ask(f), m.close() if c else None))
            h.addWidget(b)
        wa = QWidgetAction(m)
        wa.setDefaultWidget(row)
        m.addAction(wa)

    def toggle_notify(self):
        s = self.state
        s.conf["notify_track"] = not s.conf.get("notify_track", True)
        save_conf(s.conf)
        s.changed.emit()

    def _has_remote(self) -> bool:
        """A Chromecast and a Miracast display take no keys: power and mute here asked to "enter the
        code from the TV's screen", which they never show, or did nothing. As in the panel."""
        s = self.state
        return s.remote_ready or s.device_kind(s.device) not in ("chromecast", "miracast")

    def build_menu(self):
        s, m = self.state, self.menu
        for old in m.findChildren(QObject, options=Qt.FindChildOption.FindDirectChildrenOnly):
            if isinstance(old, (QMenu, QWidgetAction)):     # clear() leaves these two alive, more with every opening
                old.deleteLater()
        m.clear()
        if s.device and (self._has_remote() or s.panel == "casting" or VK.mute_way(s)):       # the TV's keys first, as icons
            self._remote_row(m)
            m.addSeparator()
        casting = s.panel == "casting"
        castable = s.panel == "idle_castable" or casting
        a = m.addAction("Отправить эту вкладку вместо текущего видео" if casting else "Отправить эту вкладку",
                        lambda: self.ask(lambda: s.cast_tab(notify=not s.panel_visible())))
        if SHORTCUT_LABEL:
            a.setText(a.text() + "\t" + SHORTCUT_LABEL)   # Qt names the Windows key "Meta": show "Win+Shift+C"
        a.setEnabled(castable)
        a.setVisible(not s.conf.get("hide_tabs"))
        m.addAction("Отправить скопированную ссылку",
                    lambda: self.ask(lambda: s.cast_clipboard(notify=not s.panel_visible())))
        files = m.addMenu("Файл на ТВ")
        M.fill_tray_menu(files, s)
        self._forget_old()
        # its actions are fling_media's own: whichever comes first, the click or its error
        files.triggered.connect(lambda _a: (setattr(self, "_asked", time.monotonic()), self._tell()))
        m.addSeparator()
        # Choosing the TV, the gateway and the rest of the remote are in the panel and Settings:
        # the right-click menu keeps only the quick keys above.
        na = m.addAction("Уведомлять о смене видео", self.toggle_notify)
        na.setCheckable(True); na.setChecked(s.conf.get("notify_track", True))
        la = m.addAction("Запускать при входе", toggle_login)
        la.setCheckable(True); la.setChecked(login_enabled())
        m.addSeparator()
        # windows (the log is in Settings → About and `fling log`)
        m.addAction("Подключение…", self.panel.open_setup)
        if not P.IS_WIN and SV.is_sv(s.device):
            m.addAction("Повтор экрана", s.sv.mirror)
        m.addAction("Инструменты…", lambda: fling_tools.open_window(tab="tools"))
        m.addAction("Настройки", lambda: open_settings(self.panel))          # no "…": as in the panel's menu
        m.addAction("Как пользоваться", lambda: open_help(self.panel))
        m.addAction("Отчёт для разработчика…", lambda: make_report(self.state))
        m.addSeparator()
        m.addAction("Выйти из FlingPort", QApplication.quit)


def make_report(state=None):
    """The zip for the developer (fling_report): made in the background, then shown in
    Explorer with a note where to send it."""
    import fling_report
    import traceback

    def done(path, err):
        if err:
            P.notify(NT.failed(tr("Отчёт не получился: ") + err))
            return
        fling_report.reveal(path)
        P.notify(NT.done(tr("Отчёт сохранён в «Загрузки»: %s. Приложите его к сообщению об ошибке на GitHub.") % os.path.basename(path)))

    def work():
        try:
            p = fling_report.make(sys.modules[__name__], state)
            e = None
        except Exception as ex:
            p, e = None, repr(ex)
            traceback.print_exc()
        if state is not None:
            state.bridge.call.emit(lambda: done(p, e))
        else:
            done(p, e)
    threading.Thread(target=work, daemon=True, name="fling-report").start()


_restarting = False


def guard_watch(app):
    """The guard must stay up while FlingPort runs (a release build): if it stops — killed by
    hand, crashed — start it again once; if that fails or it stops again within a minute,
    stop FlingPort's helpers and quit with a plain message. Quiet during an update (the guard
    steps aside for the setup) and a theme / language restart."""
    if not P.guard_required() or P.guard_alive() is None:
        return
    deaths: list[float] = []

    def check():
        if P.UPDATING or _restarting or P.guard_alive() is not False:
            return
        now = time.monotonic()
        deaths[:] = [t for t in deaths if now - t < 60] + [now]
        print("guard: stopped", flush=True)
        if len(deaths) == 1 and P.start_guard() in ("signed", "unsigned") and P.guard_alive():
            print("guard: started again", flush=True)
            return
        timer.stop()
        P.kill_helpers()
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.critical(None, "FlingPort", tr(
            "Защита FlingPort остановилась и не запускается снова, поэтому FlingPort закрывается. "
            "Перезапустите FlingPort; если это повторится, установите его заново со страницы релизов на GitHub."))
        app.quit()
    timer = QTimer(app)
    timer.setInterval(5000)
    timer.timeout.connect(check)
    timer.start()
    app._fling_guard_watch = timer


def restart_ui():
    """Start a fresh FlingPort and quit this one (language / appearance changes)."""
    global _restarting
    if _restarting:
        return
    _restarting = True
    P.restart_app()
    # Closing can hang on a TV that doesn't answer (the Cast link, the remote session): the new
    # FlingPort waits for this one, so don't let it wait forever — leave in 4 s whatever happens.
    threading.Timer(4.0, lambda: P.hard_exit(0)).start()
    QApplication.quit()


def follow_system_scheme(app):
    """Appearance "as the system": restart when Windows / KDE switches light ↔ dark or the
    accent colour — once no FlingPort window is open (see fling_themes.SystemWatch)."""
    app._fling_watch = fling_themes.SystemWatch(app, load_conf, restart_ui,
                                                lambda: system_dark(app), system_accent)


def open_settings(holder, page=None):
    """Open (or raise) the Settings window; `page` = "appearance", "general", "remote",
    "cast" or "about"."""
    import fling_settings
    fling_settings.open_settings(sys.modules[__name__], holder, page)


# ---------------------------------------------------------------- single instance + commands

def send_to_running(cmd: str) -> bool:
    return instance.send(SOCKET, cmd) is True


class _UiCall(QObject):
    """Runs callables posted from other threads (hotkey, browser bridge) on the Qt thread."""
    call = pyqtSignal(object)


def bridge_handler(state: "State", panel: "Panel"):
    """Requests from the browser extensions (fling_bridge.py) → State actions. Runs on the Qt thread."""
    me = sys.modules[__name__]

    def tv_apps():
        """The app chips of the panel's remote (this TV's favourites, the catalog by default)."""
        return [{"name": a.get("name") or R.label_for(a.get("pkg") or ""), "pkg": a.get("pkg") or ""}
                for a in R.fav_apps(state)]

    def snapshot():
        st = state.status or {}
        apps = tv_apps()
        return {
            "ok": True, "app": "fling", "version": VERSION, "os": P.OS_NAME, "lang": LANG,
            "protocol": ACT.PROTOCOL, "features": ACT.FEATURES + BR.FEATURES,   # none: an older FlingPort
            "catt": state.catt_ok,
            **BR.status(me, state, panel),             # the TV, the list of them, the queue
            "scanning": state.scanning,
            "panel": state.panel, "casting": state.cast_in_flight,
            "media": {k: st.get(k) for k in ("state", "title", "subtitle", "image", "elapsed", "duration", "app")},
            "volume": told_loudness(state),            # None: not known (yet)
            "motion": motion(),
            "cast_volume": not state.tv_paired and not SV.is_sv(state.device),   # as the panel: TV keys instead
            "remote": {"paired": state.tv_paired, "on": state.tv_on, "app": app_name(state.tv_app),
                       "pkg": state.tv_app or "", "pairing": state.tv_pairing, "voice": state.tv_voice,
                       # keys work (remote, Bluetooth, ADB or Samsung), as the panel shows its remote
                       "ready": state.remote_ready, "samsung": SV.is_sv(state.device)},
            "youtube_linked": state.lounge.is_linked,
            "yt_live": state.yt_live,              # YouTube via the TV link: previous / next work
            "notify_track": state.conf.get("notify_track", True),
            "apps": [a["name"] for a in apps],     # names only: for older popups
            "tv_apps": apps,                       # [{"name", "pkg"}], highlight by remote.pkg
            "error": tr(state.last_error) if state.last_error else None,
            "scene": R.controller(state).runner.status(), "group": R.GR.group(state).status(),   # null: none yet
        }

    def handle(path, body, seen=True):
        # A wrong request is answered with what is wrong (400), not with a 500.
        try:
            return handle_checked(path, body, seen)
        except ACT.Bad as e:
            return e.reply()

    def handle_checked(path, body, seen):
        if path == "/v1/actions":                  # for a keyboard's software: what it may bind
            return ACT.listing(sys.modules[__name__], state)
        if seen and not state.conf.get("ext_seen"):   # an extension is installed: drop the install hint
            state.conf["ext_seen"] = True
            save_conf(state.conf)
            state.changed.emit()
        if path in ("/v1/ping", "/v1/status"):
            return snapshot()
        if path == "/v1/recent":
            return BR.recent(state)
        if path == "/v1/tab":                      # the active tab of the browser that has focus
            url = BR.web(body.get("url"))
            if url:
                media = BR.tab_media(body.get("media"), url)
                state.browser_tab = {"url": url, "title": str(body.get("title") or "")[:300],
                                     "browser": str(body.get("browser") or "Browser")[:40],
                                     "media": media, "at": time.monotonic()}
                if len(state.browser_tabs) < 12 or state.browser_tab["browser"] in state.browser_tabs:
                    state.browser_tabs[state.browser_tab["browser"]] = state.browser_tab
                if panel.on_screen():
                    state.tab = state.browser_tab
                    state.changed.emit()
            return {"ok": True}
        a = body.get("action")
        ACT.for_tv(state, body)

        def done():
            snap = snapshot()
            snap["message"] = ACT.message(me, state, body)
            if a in ("volume", "volume_step", "vol_up", "vol_down", "mute"):
                snap["volume"], snap["muted"] = ACT.level(state)   # the TV's own, when keys go to it
            return snap
        if ACT.run(me, state, panel, body):
            return done()
        extra = BR.run(me, state, panel, body)
        if extra is not None:
            return {**done(), **extra}
        if a == "cast":
            # Web links only. A local or UNC path here would be served to the whole LAN by
            # catt, and os.path.isfile on a \\host\share path leaks the Windows login hash (NTLM).
            r = BR.request(me, body)
            if r is None:
                return {"ok": False, "error": "Это не веб-страница"}
            BR.cast(state, panel, r)
        elif a == "play_pause":
            state.toggle_play()
        elif a == "seek":
            state.seek(max(-3600, min(3600, int(body.get("seconds") or SEEK))))   # bounded: see seek()
        elif a == "stop":
            state.stop()
        elif a in ("next", "prev"):                # the queue, YouTube on this TV, else its own key
            R.controller(state).hotkey(a)
        elif a == "volume":
            # without a level it used to send the last number FlingPort knew: 50 before the first answer.
            # Over the bridge the level is a slider's (the extension's popup stands at "volume" of /v1/status);
            # `fling volume 30` has none behind it and is that level.
            if set_loudness(state, ACT.number(body, "level", 0, 100), told_loudness(state) if seen else None) is False:
                raise ACT.Bad("refused", tr(state.last_error or ""), 409)
        elif a == "key":
            name = body.get("key")
            if name not in KEY:
                raise ACT.Bad("bad_param", f"unknown key {name!r}")
            state.tv_key(KEY[name])
        elif a == "launch":                        # one of the panel's app chips, by package or name
            pkg, name = str(body.get("pkg") or ""), str(body.get("app") or "").lower()
            apps = R.fav_apps(state) + R.catalog()
            app = (next((x for x in apps if pkg and x.get("pkg") == pkg), None)
                   or next((x for x in apps if name and (x.get("name") or R.label_for(x.get("pkg") or "")).lower() == name), None))
            if not app:
                raise ACT.Bad("bad_param", "unknown app")
            R.controller(state).launch(app)
        elif a == "text":
            if state.tv_text(str(body.get("text") or "")[:500]) is False:
                raise ACT.Bad("refused", tr(state.last_error or ""), 409)
            snap = done()
            return {**snap, "typed": state.text_went,           # "check": given to the TV, which doesn't confirm it
                    "message": snap["message"] if state.text_went == "sent" else tr(state.LOOK)}
        elif a == "wake":
            state.wake()
        elif a == "select_device":
            d = next((x for x in state.devices if x["ip"] == body.get("ip")), None)
            if d:
                state.select_device(d)
        elif a == "notify_track":
            state.conf["notify_track"] = bool(body.get("on", not state.conf.get("notify_track", True)))
            save_conf(state.conf)
            state.changed.emit()
        elif a == "rescan":
            state.scan()
        elif a == "refresh":
            state.refresh(with_tab=False)
        elif a == "open_panel":
            panel.show_panel()
        elif a == "open_setup":
            panel.open_setup()
        elif a == "pair_remote":
            panel.show_panel()
            state.start_pairing()
        else:
            raise ACT.unknown(a)
        return done()
    # optional pin: "bridge_extension_ids": ["<chrome id>", "<firefox uuid>"] in fling.json
    handle.allowed_ids = tuple(str(x).lower() for x in state.conf.get("bridge_extension_ids") or () if x)
    return handle


fling_tools.bind_ui(sys.modules[__name__])   # the Tools window uses label(), glyph(), T …


def tvtweaks():
    """Optimise TV (fling_tvtweaks): loaded when its window opens."""
    import fling_tvtweaks
    fling_tvtweaks.bind_ui(sys.modules[__name__])
    return fling_tvtweaks


def initial_command_delay(cmd, *, login, restarting, welcome, tour):
    """A normal show needs only the next event-loop turn. Keep setup and restart timing."""
    if cmd in ("tray", "background"):
        return None
    return 0 if cmd == "show" and not (login or restarting or welcome or tour) else 300


def main():
    global T
    if len(sys.argv) > 1 and sys.argv[1] == "--catt":
        return catt_main(sys.argv[2:])
    P.setup_logging()
    # PyQt6 aborts the whole process on an exception inside a slot unless an excepthook
    # is set. Log it and keep running: one failed click must not kill the tray icon.
    import traceback
    def excepthook(kind, value, tb):
        traceback.print_exception(kind, value, tb, file=sys.stderr)
    sys.excepthook = excepthook
    restarting = "--after-restart" in sys.argv
    if restarting:                                 # theme / language switch: let the old instance exit first
        i = sys.argv.index("--after-restart")
        sys.argv.pop(i)
        old = sys.argv.pop(i) if i < len(sys.argv) and sys.argv[i].isdigit() else None
        if not (old and P.wait_pid_exit(int(old), 30)):
            time.sleep(1.2)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    if cmd.lower().endswith(".apk") and os.path.isfile(cmd):     # "Open with FlingPort" on an .apk
        cmd = "install-apk"
        sys.argv.insert(1, cmd)
    if cmd == "install-apk":                       # `fling install-apk app.apk [split2.apk …]`
        cmd = "\t".join(["install-apk", *(os.path.abspath(a) for a in sys.argv[2:])])
    if cmd == "send":                              # `fling send file…` (also Explorer's Send to)
        cmd = "\t".join(["send", *(os.path.abspath(a) for a in sys.argv[2:])])
    if cmd == "gateway":                           # `fling gateway on|off|status`
        cmd = "\t".join(["gateway", (sys.argv[2] if len(sys.argv) > 2 else "status").lower()])
    if cmd in ("do", "volume"):                    # `fling do mute`, `fling volume +2` (fling_actions)
        cmd = "\t".join([cmd, *sys.argv[2:]])
    if cmd in ("scene", "sleep-timer", "dim"):            # `fling scene "Movie night"`, `fling sleep-timer 30`
        cmd = "\t".join([cmd, " ".join(sys.argv[2:])])
    if cmd in ("play", "slideshow"):               # `fling play file|folder|playlist|link…`, `fling slideshow folder [s]`
        cmd = "\t".join([cmd, *M.cli_args(sys.argv[2:])])
    from PyQt6.QtCore import qInstallMessageHandler
    qInstallMessageHandler(P.qt_log_handler)
    WG.before_app()                                # Linux: the widgets' web engine, if a widget is on
    app = QApplication(sys.argv)
    app.setApplicationName("Fling")
    app.setDesktopFileName(P.desktop_id())         # Wayland takes the window's icon from there
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(tray_icon())
    if cmd == "--make-icon":                       # installer: write fling.ico
        write_ico(sys.argv[2])
        return 0
    starting = instance.claim_start(DATA, ask=lambda: send_to_running(cmd))   # let go below, once this one takes commands
    if starting is None or send_to_running(cmd):
        return 0
    if cmd == "quit":                              # nothing running to quit: don't start FlingPort for it
        return 0                                   # (the uninstaller and the setup call `Fling.exe quit`)
    guard = P.start_guard()                        # see fling_platform: guard
    if guard == "tampered" or (guard == "missing" and P.guard_required()):
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.critical(None, "FlingPort", tr(
            "Файлы FlingPort изменены после установки, поэтому FlingPort не запущен. "
            "Установите FlingPort заново со страницы релизов на GitHub и проверьте компьютер антивирусом.")
            if guard == "tampered" else tr(
            "Защита FlingPort (fling-guard.exe) не найдена или не запускается, поэтому FlingPort не запущен. "
            "Установите FlingPort заново со страницы релизов на GitHub и проверьте компьютер антивирусом."))
        return 2
    conf0 = load_conf()
    apply_color_scheme(app, conf0)
    T = Theme(app, conf0)
    app.setWindowIcon(tray_icon())
    app.setStyleSheet(app_css())
    install_focus_ring(app)
    welcome, held = fling_welcome.needed(conf0), []
    if welcome:                                   # first run: the welcome and the language; the guide
        door = instance.Door(SOCKET, fling_welcome.to_front, QApplication.closeAllWindows)
        res = fling_welcome.run(sys.modules[__name__], conf0)     # over the panel comes once it is up
        door.close(starting)
        if door.quit:                             # the setup asked: nothing is saved, the welcome comes again
            return 0
        held = door.held
        conf0 = fling_welcome.after_welcome(load_conf(), res, VERSION)
        save_conf(conf0)
        sys.modules[__name__].LANG = lang()        # tr() and install_translation read it
    if LANG == "ar":                               # Arabic text; the layout stays left to right
        app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    install_translation()
    app._fling_motion = MO.watch(app)
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    P.quit_on_signals(app)
    P.TELL = notify_send
    if P.IS_LINUX:                                 # links go the same way as folders: says so when nothing can open them
        from PyQt6.QtGui import QDesktopServices
        app._fling_links = lambda url: P.open_path(url.toString(QUrl.ComponentFormattingOption.FullyEncoded))
        for scheme in ("http", "https"):
            QDesktopServices.setUrlHandler(scheme, app._fling_links)

    # before State: the remotes take their keys from it. A separate profile doesn't copy this user's ADB key.
    KV.open_vault(DATA, conf0, os.path.join(P.PROFILE, "adbkey") if P.PROFILE else None)
    P.TOOL_ENV = lambda exe: KV.adb_env(_ADB if "scrcpy" in os.path.basename(exe).lower() else exe)
    if P.adb_available() and KV.adb_env(_ADB):       # its start takes ~4 s: not inside the first command's timeout
        threading.Thread(target=lambda: P.run([_ADB, "start-server"], capture_output=True, timeout=30),
                         daemon=True, name="fling-adb-server").start()
    state = State()
    fling_catalog.bind_state(state)                # the Catalog installs on / reads from this TV
    panel = Panel(state)
    state._panel_ref = panel
    PANEL.append(panel)
    state.panel_visible = panel.on_screen
    tray = Tray(state, panel)
    PIN.restore(state)
    GW.attach(state)                               # forwards nothing until switched on
    if P.IS_LINUX:                                 # what plays on the TV in the desktop's media controls
        try:
            import fling_mpris
            state.mpris = fling_mpris.attach(sys.modules[__name__], state, panel)
        except Exception as e:                     # PyQt6 without its D-Bus part
            print("media controls:", e, flush=True)
    if "auto" in (conf0.get("theme", "auto"), conf0.get("accent", "auto")):
        follow_system_scheme(app)
    # Restarted by Settings (theme, accent, language): show the panel in its new look, not
    # Settings again — reopening Settings left people with only the themes window on screen.
    if conf0.get("reopen_settings"):
        c = load_conf(); c.pop("reopen_settings", None); save_conf(c)
        state.conf.pop("reopen_settings", None)

    def handle(c):
        c = c.strip()
        if c in ("show", "toggle"):
            panel.toggle() if c == "toggle" else panel.show_panel()
        elif c == "cast-tab":
            tray.ask(lambda: state.cast_tab(notify=not panel.on_screen()))
        elif c == "clip":
            tray.ask(lambda: state.cast_clipboard(notify=not panel.on_screen()))
        elif c == "help":
            open_help(panel)
        elif c == "screenshot":
            state.tv_screenshot()
        elif c in ("smartview", "mirror"):                   # `fling mirror`: screen to a Samsung / Miracast TV
            state.sv.mirror()
        elif c.startswith("send\t"):
            state.send_files([f for f in c.split("\t")[1:] if f])
        elif c.split("\t")[0] in ("play", "slideshow", "next", "prev"):   # fling_media verbs
            M.cli(state, c.split("\t"), panel)
        elif c.startswith("install-apk"):
            files = [f for f in c.split("\t")[1:] if f]
            state.tv_install_apk(files) if files else pick_apk(state)
        elif c == "setup":
            panel.open_setup()
        elif c == "settings" or c.startswith("settings:"):
            open_settings(panel, c.partition(":")[2] or None)
        elif c == "about":
            open_settings(panel, "about")
        elif c == "screen":
            state.screen.toggle(c)
        elif c == "mouse":                                   # `fling mouse`: the remote's Mouse tab
            panel.show_panel()
            if getattr(panel, "modes", None) is not None:
                panel.modes.set_mode("mouse")
        elif c == "adb":                                     # `fling adb`: the ADB console
            open_adb_console(panel, state)
        elif c == "tools":                                   # `fling tools`: adb / scrcpy
            fling_tools.open_window(tab="tools")
        elif c == "catalog":                                 # `fling catalog`: extra modules
            fling_tools.open_window(tab="catalog")
        elif c == "log":                                     # `fling log`: open app.log
            P.open_path(P.LOG)
        elif c == "report":                                  # `fling report`: the zip for the developer
            make_report(state)
        elif c == "install-extension":
            install_extension(None, state)
        elif c.split("\t")[0] in ("do", "volume"):           # a key of another program: `fling do mute`
            try:
                body = ACT.from_cli(sys.modules[__name__], state, panel, c.split("\t"))
                r = bridge_handler(state, panel)("/v1/action", body, seen=False)
                if not r.get("ok"):
                    print(f"fling {body.get('action')}: {r.get('error')}", file=sys.stderr)   # app.log
            except ACT.Bad as e:
                print(f"fling: {e}", file=sys.stderr)
        elif c.startswith("scene\t"):                        # Task Scheduler: wake the TV on a schedule
            R.controller(state).run_scene_named(c.split("\t", 1)[1])
        elif c.startswith("dim\t"):                          # `fling dim 40`: dim the picture, 0 = off
            arg = c.split("\t", 1)[1].strip()
            R.controller(state).set_dim(int(arg) if arg.isdigit() else 0)
        elif c.startswith("sleep-timer\t"):                  # minutes; 0 cancels
            arg = c.split("\t", 1)[1].strip()
            R.controller(state).set_sleep(int(arg) if arg.isdigit() else None)
        elif c == "live-diagnose":                         # `fling live-diagnose`: LIVE diagnostics now
            w = getattr(state, "_live", None)
            if not P.IS_WIN:                               # it measures LiveWindow's picture
                notify_send("Диагностика LIVE есть только в FlingPort для Windows.")
            elif w is not None and w.isVisible():
                w._diagnose()
        elif c in ("tv-on", "tv-off"):
            (R.controller(state).tv_on if c == "tv-on" else R.controller(state).tv_off)()
        elif c.startswith("gateway\t"):
            arg = c.split("\t", 1)[1]
            gw = state.gateway
            if arg in ("on", "off"):
                GW.set_mode(state, "gateway" if arg == "on" else "off")
            return gw.status_json() if arg == "status" else None
        elif c == "quit":
            app.quit()

    app.aboutToQuit.connect(state.media.shutdown)        # stop serving files to the LAN
    app.aboutToQuit.connect(CAST.close)
    app.aboutToQuit.connect(panel.widgets.close_all)
    if tray.overlay is not None:
        app.aboutToQuit.connect(tray.overlay.close)
    app.aboutToQuit.connect(state.screen.stop)
    app.aboutToQuit.connect(lambda: getattr(state, "_live", None) and state._live.yt_stop())   # no sound left behind
    app.aboutToQuit.connect(state.atv.close)             # no half-open remote session left on the TV
    app.aboutToQuit.connect(lambda: state.fastkeys_stop(2.0))   # the TV's scrcpy session + forward
    def stop_own_adb():                                  # our own server only
        if KV.adb_env(_ADB) and not P.session_ending():  # Windows closes it itself at shutdown
            try:
                P.popen([_ADB, "kill-server"])
            except OSError:
                pass
    app.aboutToQuit.connect(stop_own_adb)
    app.commitDataRequest.connect(lambda *_: P.session_end_seen())   # sign-out / shutdown has begun
    server = QLocalServer()
    instance.listen(server, SOCKET)
    instance.serve(server, handle)
    QTimer.singleShot(0, starting.unlock)          # from the event loop: commands are answered from here on

    ui = _UiCall()
    ui.call.connect(lambda f: f(), Qt.ConnectionType.QueuedConnection)

    # Windows: system-wide "Cast tab" key from Settings (Linux registers its shortcut with KDE in install.sh)
    hotkey = P.GlobalHotkey(lambda: ui.call.emit(lambda: handle("cast-tab")), state.conf.get("cast_hotkey"))
    state.hotkey, state.main_panel = hotkey, panel
    if P.IS_WIN and not P.PROFILE:
        show_cast_hotkey(panel, hotkey.start())
        app.aboutToQuit.connect(hotkey.stop)

    # browser extensions → this app
    from fling_bridge import BrowserBridge, DEFAULT_PORT
    asks = bridge_handler(state, panel)
    asks.gate = state.ext_gate = EXTGATE.Gate(state, ui.call.emit, extension_dir())
    bridge = BrowserBridge(asks, ui.call.emit,
                           int(state.conf.get("bridge_port") or DEFAULT_PORT),
                           fixed=bool(state.conf.get("bridge_port")))   # by hand: that port only
    if state.conf.get("bridge", not P.PROFILE):
        bridge.start()
        app.aboutToQuit.connect(bridge.stop)

    fling_tools.cleanup()                          # leftovers of an interrupted tool install
    fling_tools.first_run_scan()                   # pick adb / scrcpy copies found on this computer
    fling_tools.adb_after_update(bool(state.conf.get("adb_ports")))
    if not P.FROZEN:                               # from source the build line asks git (two processes): Settings
        threading.Thread(target=P.build_info, daemon=True, name="fling-build-info").start()   # finds it ready
    if SV.is_sv(state.device):                     # the last TV was a Samsung / Miracast one
        state.sv.select(state.device)
    else:
        state.atv.connect(state.ip)
    state.refresh()
    delay = initial_command_delay(cmd, login=LOGIN_START, restarting=restarting, welcome=welcome,
                                  tour=fling_welcome.tour_pending(state.conf))
    if delay is not None:
        QTimer.singleShot(delay, lambda: handle(cmd))
    for c in held:                                 # sent while the welcome was open
        QTimer.singleShot(300, lambda c=c: handle(c))
    # started by hand: the desktop is up, so no tray now means none. At login it gets a few seconds
    QTimer.singleShot(600, lambda: offer_window_without_tray(
        panel, state, TRAY_WAIT[0] if cmd in ("tray", "background") else 0))
    P.login_entry_upgrade()
    EXPLORER.at_start(sys.modules[__name__])
    if LOGIN_START and not state.conf.get("login_asked") and login_enabled():
        QTimer.singleShot(1500, lambda: ask_login(state))
    # Do not auto-open the help window on first launch — one panel is enough;
    # the guide stays behind the ? button / tray “How to use”.
    if not state.conf.get("help_seen"):
        state.conf["help_seen"] = True
        save_conf(state.conf)
    if fling_welcome.tour_pending(state.conf):    # after «Начать» (or quit halfway): the guide over the panel
        def _tour():                              # started into the tray: the guide waits for the panel to be opened
            if cmd in ("tray", "background") and not panel.on_screen():
                QTimer.singleShot(1000, _tour)
            elif fling_welcome.tour_pending(state.conf):
                fling_welcome.start_tour(sys.modules[__name__], panel)
        QTimer.singleShot(700, _tour)
    guard_watch(app)
    # LIVE windows a killed FlingPort left streaming the TV: close them (off the UI thread)
    if not P.PROFILE:
        threading.Thread(target=P.reap_orphan_live, daemon=True, name="fling-reap-live").start()
    rc = app.exec()
    # Quit means quit now. Worker threads (a `catt scan` still running, the YouTube loop)
    # would otherwise keep the process alive for seconds after the windows are gone; a
    # restarted FlingPort then found this dying copy on the socket and exited too. Settings are
    # written atomically (save_conf), so nothing is half-saved.
    P.hard_exit(rc)
    return rc


if __name__ == "__main__":
    sys.exit(main())
