# SPDX-License-Identifier: MIT
"""The TV's own volume (0–100): of the TV behind an Android TV box (not the box's 15 steps), and of
a TV chosen itself (a Samsung, an LG, …) whose backend below reads its level.

A box (Xiaomi Mi TV Stick and the like) plugged into a TV keeps its own volume at the top
and the TV does the real volume. Which TV it is, the box's HDMI-CEC tells: the TV's vendor id
(`dumpsys hdmi_control`, logical address 0) → a kind (Samsung, LG webOS, Philips, Panasonic
Viera, Sony and other UPnP renderers…). Then, by kind:

  samsung  Samsung TVs acknowledge CEC <User Control Pressed> Volume Up and do nothing, and
           refuse <Set Audio Volume Level> — so when FlingPort already knows that Samsung (it was
           paired once, the token is in fling.json) the volume goes to the TV directly:
             - the level and mute are read over UPnP (RenderingControl GetVolume / GetMute,
               port 9197) — the TV's own 0–100, the number it shows on screen;
             - a slider move is UPnP SetVolume first; when the TV refuses it (some inputs), the
               TV's own remote keys over its network remote (KEY_VOLUP / KEY_VOLDOWN), walked
               step by step with read-back (quick key bursts get dropped).
  others   fling_nettv's volume backends (webOS, Philips, Viera, Roku, plain UPnP): a backend
           that reads gives the TV slider; one that sets moves it directly, else keys with
           read-back; one that can't read (Roku) leaves only − / mute / + for the TV and the
           box's own slider.
  CEC      the last resort, and only when the person picks it in Settings ("HDMI-CEC"): the
           box's HDMI-CEC volume forwarding is turned on and − / + go to the box, which passes
           them to the TV. No level over CEC, so no slider at all. Never offered behind a Samsung
           (it ignores CEC volume, and the forwarding breaks the box's own volume). FlingPort never
           turns it on by itself, and whether a box forwards is read from the box, not guessed
           from a level that doesn't move.

Which TV: chosen in Settings → Remote ("The TV behind the box"), or automatically — the TVs
FlingPort knows of the CEC's kind (plus, for UPnP / unknown makers, the media renderers in the
box's /24) and exactly one of them answers.

Whom a command reaches. One output has one scale: what box_volume() / volume() told is what set_box() / set_level()
take, and a level for another scale, output or box is dropped, not converted. A TV behind the box that stopped
answering stays the one the volume keys are for (takes, lost): they never move to the box by themselves.

For other modules: active(), volume(), key(), set_level(), change(). key(), set_level() and change() return False when
nothing was sent (say so, and don't try another output), and call `done` once with the end of it: True the TV took
it, False it did not, None another command or another TV came in between.

A TV chosen itself (TvAudio.direct): the same reading, polling and setting. Only its keys go another
way, over the remote the panel already holds to it (fling_samsung.Hub), never a second connection.
"""
from __future__ import annotations

import queue
import re
import threading
import time
import urllib.request
import weakref

from PyQt6.QtCore import QObject, QTimer

import fling_keys as KV
import fling_nettv as NT
import fling_samsung as SV

_RC = "urn:schemas-upnp-org:service:RenderingControl:1"
_RC_PORT = 9197
_RC_PATH = "/upnp/control/RenderingControl1"
SAMSUNG_CEC_VENDOR = 0x0000F0
_KEYS = {24: "KEY_VOLUP", 25: "KEY_VOLDOWN", 164: "KEY_MUTE"}
_STEP_MS = 300                # one volume step: the TV drops keys sent faster than this
# Holding a volume key (Samsung network remote "Press" … "Release"): measured on a Samsung TV (2018) behind a
# box, 1 s held = 13 steps, 2 s = 31 → ~18 steps/s after ~0.28 s. Held for 85 % of a long way, the
# rest exact; a move of up to _HOLD_FROM steps stays single presses.
_HOLD_FROM = 4
_HOLD_RATE = 18.0
_HOLD_DELAY_MS = 280
_HOLD_SHARE = 0.85
_SETTLE_MS = 450
_POLL_MS = 2500               # the level while the panel is open
_BACK_OFF = 10.0              # s between looks at a chosen TV that has not answered twice running
_KEY_READ_MS = 450            # a volume key went out: the level is read this much later
_JUST_NOW = 1.0               # s: a level heard this lately is the TV's; an older one is read before a slider moves it
_STALE = 12.0                 # s: a level older than this no longer counts
_ASK = 6.0                    # s: how long the panel waits for the TV's level before the box's is shown
_SHOWN = 600.0                # s: the slider stays with the last level this long (the panel opens at
                              #    its final layout; a fresh read updates the number, not the rows)


def _soap(ip: str, action: str, timeout: float = 2.5, extra: str = "") -> str:
    body = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
            f'<u:{action} xmlns:u="{_RC}"><InstanceID>0</InstanceID><Channel>Master</Channel>{extra}'
            f'</u:{action}></s:Body></s:Envelope>')
    req = urllib.request.Request(f"http://{ip}:{_RC_PORT}{_RC_PATH}", body.encode(), {
        "Content-Type": 'text/xml; charset="utf-8"', "SOAPACTION": f'"{_RC}#{action}"'})
    with NT.lan_open(req, timeout) as r:
        return r.read(8192).decode("utf-8", "replace")


def set_volume_direct(ip: str, level: int) -> bool:
    """UPnP SetVolume: the TV's level at once. True when the TV took it (read back). Some
    sets refuse it on some inputs ("Action Failed") — then the caller steps with keys."""
    level = max(0, min(100, int(level)))
    try:
        _soap(ip, "SetVolume", extra=f"<DesiredVolume>{level}</DesiredVolume>")
        return read_volume(ip)[0] == level
    except (OSError, ValueError):
        return False


def read_volume(ip: str) -> tuple[int, bool | None]:
    """(level 0–100, muted) as the TV reports it; muted None: it told the level only. Raises when
    the TV doesn't answer."""
    m = re.search(r"<CurrentVolume>(\d+)<", _soap(ip, "GetVolume"))
    if not m:
        raise OSError("no volume in the answer")
    muted = None                          # one lost answer is not "the sound is on"
    try:
        mm = re.search(r"<CurrentMute>(\d)<", _soap(ip, "GetMute"))
        muted = mm.group(1) == "1" if mm else None
    except OSError:
        pass
    return max(0, min(100, int(m.group(1)))), muted


def clean_name(name: str) -> str:
    """A Samsung calls itself "[TV] Samsung Q80 (55)": show "Samsung Q80 (55)"."""
    return re.sub(r"^\[TV\]\s*", "", name or "").strip()


def _arp_ips(macs: set[str]) -> list[str]:
    """IPs this computer's ARP / neighbour table has for these MACs (no network traffic)."""
    import subprocess
    out = []
    for cmd in (["arp", "-a"], ["ip", "neigh"]):
        try:
            text = subprocess.run(cmd, capture_output=True, text=True, timeout=5,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        for line in text.splitlines():
            ip = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", line)
            mac = re.search(r"([0-9a-fA-F]{2}(?:[-:][0-9a-fA-F]{2}){5})", line)
            if ip and mac and mac.group(1).replace("-", ":").lower() in macs:
                out.append(ip.group(1))
    return out


def _subnet_8001(near_ip: str) -> list[str]:
    """Addresses in the box's /24 that answer on a Samsung remote port (one quick pass)."""
    from concurrent.futures import ThreadPoolExecutor
    if NT.fakes_connects(near_ip):        # a VPN's TUN: all 254 would "answer", and each be asked for seconds
        return []
    base = near_ip.rsplit(".", 1)[0]

    def probe(n):
        ip = f"{base}.{n}"
        if ip == near_ip:
            return None
        try:
            with NT.connect((ip, 8001), 0.35):
                return ip
        except OSError:
            return None
    with ThreadPoolExecutor(64) as ex:
        return [ip for ip in ex.map(probe, range(1, 255)) if ip]


def find_allowed_samsungs(tokens: dict, near_ip: str) -> list[dict]:
    """Samsung TVs on the network that already allowed FlingPort (a token by MAC or IP): SSDP
    first, then the ARP table for the tokens' MACs, then the Samsung port in the box's /24."""
    def allowed(tv):
        return bool(tv and KV.knows(tokens, tv))          # its key may wait for a new "Allow": _on_remote says so
    found = [tv for tv in SV.discover(3.0) if allowed(tv)]
    if found:
        return found
    macs = {k.lower() for k in tokens if re.fullmatch(r"[0-9a-fA-F:]{17}", k)}
    ips = _arp_ips(macs) or (_subnet_8001(near_ip) if near_ip else [])
    return [tv for tv in (SV.device_info(ip) for ip in dict.fromkeys(ips)) if allowed(tv)]


def cec_tv_vendor(dumpsys: str) -> int | None:
    """The TV's CEC vendor id from `dumpsys hdmi_control` on the box (logical address 0)."""
    for line in (dumpsys or "").splitlines():
        if "logical_address: 0x00" in line:
            m = re.search(r"vendor_id: (0x[0-9a-fA-F]+|\d+)", line)
            if m:
                v = m.group(1)
                v = int(v, 16) if v.lower().startswith("0x") else int(v)
                return v if 0 < v < 0xFFFFFF else None    # 0 / 0xFFFFFF: the TV gave none
    return None


def cec_tv_name(dumpsys: str) -> str:
    """The name the TV gives itself over CEC (its OSD name), "" when none."""
    for line in (dumpsys or "").splitlines():
        if "logical_address: 0x00" in line:
            m = re.search(r"display_name: (.*?)(?:\s+\w+: |$)", line)
            if m:
                return m.group(1).strip()
    return ""


# CEC vendor id → the kind of network volume for that maker (fling_nettv's vendor_kind when it
# has one). Makers with no own backend here ("upnp") are reached as UPnP media renderers.
_VENDOR_KINDS = {
    SAMSUNG_CEC_VENDOR: "samsung",
    0x00E091: "webos",        # LG
    0x00903E: "philips",
    0x008045: "viera",        # Panasonic
    0x080046: "upnp",         # Sony
    0x08001F: "upnp",         # Sharp
    0x534850: "upnp",         # Sharp
    0x000039: "upnp",         # Toshiba
    0x000CE7: "upnp",         # Toshiba
    0x6B746D: "upnp",         # Vizio
}


def vendor_kind(vendor: int | None) -> str | None:
    """"samsung", "webos", "philips", "viera", "upnp"… for a CEC vendor id; None: not known."""
    if vendor is None:
        return None
    if int(vendor) == SAMSUNG_CEC_VENDOR:
        return "samsung"                  # whatever fling_nettv says: the Samsung path is this file's
    fn = getattr(NT, "vendor_kind", None)
    if fn is not None:
        try:
            k = fn(int(vendor))
            if k:
                return k
        except Exception:
            pass
    return _VENDOR_KINDS.get(int(vendor))


class _SamsungBackend:
    """The Samsung path as a volume backend: UPnP read / SetVolume (the keys go over the TV's
    network remote, which lives on TvAudio: the warm channel, the retries)."""
    kind = "samsung"
    can_read = True
    can_set = True

    @staticmethod
    def read(tv, conf):
        try:
            return read_volume(tv["ip"])
        except Exception:
            return None

    @staticmethod
    def set(tv, conf, level):
        return set_volume_direct(tv["ip"], level)

    @staticmethod
    def key(tv, conf, code):
        return False                      # TvAudio sends Samsung keys itself


SAMSUNG = _SamsungBackend()


def backend(kind: str | None):
    """The volume backend for a TV of this kind, or None (no network way to its volume)."""
    if kind == "samsung":
        return SAMSUNG
    fn = getattr(NT, "volume_backend", None)
    if not kind or fn is None:
        return None
    try:
        return fn(kind)
    except Exception:
        return None


def known_tvs(devices, conf: dict) -> list[dict]:
    """TVs FlingPort knows and may drive without a new "Allow?" on their screen: Samsungs with a
    permission token, LGs with a key, Philips / Panasonic / Roku (no permission needed)."""
    sam = conf.get("samsung") or {}
    tokens, keys = KV.store(sam, "tokens"), KV.store(sam, "webos_keys")
    seen, out = set(), []
    for d in list(devices) + list(sam.get("tvs") or []):
        ip = d.get("ip") or ""
        kind = d.get("kind", "samsung")
        if not ip or ip in seen:
            continue
        if kind == "samsung":
            # by its own word about itself: enough to read the level and offer the keys. Its token goes
            # out only where it belongs (fling_tvtrust); elsewhere the first press makes the TV ask
            if not KV.knows(tokens, d):
                continue
        elif kind == "webos":
            if not KV.fetch(keys, d):
                continue
        elif kind not in ("philips", "viera", "roku"):
            continue
        seen.add(ip)
        out.append(dict(d, kind=kind))
    return out


def fitting(cands: list[dict], kind: str | None, vendor: int | None) -> list[dict]:
    """The candidates that can be the TV the box's CEC names. Vendor not read (no ADB): the
    Samsungs, as before (another maker only when chosen in Settings). A known maker: its kind;
    "upnp" or a maker with no kind: Roku TVs (made by many makers) and the media renderers
    found next to the box."""
    if vendor is None:
        return [c for c in cands if c["kind"] == "samsung"]
    if kind in (None, "upnp"):
        return [c for c in cands if c["kind"] in ("roku", "upnp")]
    return [c for c in cands if c["kind"] == kind]


def pick(alive: list[dict], reach: dict, here: set, current: dict | None) -> dict | None:
    """Of the candidates still possible, the one TV — or None when it isn't clear which."""
    if len(alive) > 1:                    # still unsure: the ones that did answer
        alive = [c for c in alive if reach.get(c["ip"])] or alive
    if len(alive) > 1:                    # …then the ones on this network's TV list
        alive = [c for c in alive if c["ip"] in here] or alive
    if current and any(c["ip"] == current["ip"] for c in alive):
        return current                    # keep the one that answered
    return alive[0] if len(alive) == 1 else None


def still_meant(target: int, seen: int, now: int, top: int = 100) -> bool:
    """A hand moved a slider from `seen` to `target`, and the device turns out to be at `now`: somebody used its
    own remote meanwhile. Quieter must not end louder, and louder must not start with a leap."""
    if abs(now - seen) <= max(1, round(top * 0.02)):
        return True
    return target <= now if target <= seen else seen <= now <= target


def walk(be, tv: dict, conf: dict, want, sleep=time.sleep) -> tuple[int | None, int | None]:
    """Blocking: take a non-Samsung TV's volume to want() (re-read each step: the slider may
    move on). SetVolume when the backend has it, else keys with read-back.
    Returns (the level reached or None, the target it was for)."""
    w = want()
    if w is None:
        return None, None
    if be.can_set:
        for _ in range(4):
            if not be.set(tv, conf, w):
                break
            if want() == w:
                if not be.can_read:
                    return w, w
                r = be.read(tv, conf)             # what it has now; silent: not claimed to be w
                return (r[0] if r else None), w
            w = want()
            if w is None:
                return None, None
    if not be.can_read:
        return None, w
    r = be.read(tv, conf)
    n = 2 * abs(w - r[0]) + 6 if r else 0
    while r and n > 0:
        w = want()
        if w is None or r[0] == w:
            break
        if not be.key(tv, conf, 24 if w > r[0] else 25):
            break
        sleep(0.3)
        r = be.read(tv, conf)
        n -= 1
    return (r[0] if r else None), w


def cec_audio_system(dumpsys: str) -> dict | None:
    """The AV receiver or soundbar on the box's HDMI-CEC bus (logical address 5), as the box
    sees it: {"name", "vendor", "active"} — active: the sound goes through it (CEC "system
    audio"), so the volume that counts is its own. None: there is none."""
    found = None
    for line in (dumpsys or "").splitlines():
        if "logical_address: 0x05" in line:
            name = re.search(r"display_name: (.*?)(?:\s+\w+: |$)", line)
            vendor = re.search(r"vendor_id: (0x[0-9a-fA-F]+|\d+)", line)
            v = vendor.group(1) if vendor else ""
            found = {"name": re.sub(r"[^\w .+()\-]", "", name.group(1)).strip()[:40] if name else "",
                     "vendor": (int(v, 16) if v.lower().startswith("0x") else int(v)) if v else None}
    if found is None:
        return None
    m = re.search(r"mSystemAudioActivated: (\w+)", dumpsys or "")
    found["active"] = bool(m and m.group(1).lower() == "true")
    return found


def cec_offered(vendor: int | None, audio_system: bool = False) -> bool:
    """"HDMI-CEC" can be chosen for this box's volume. With an AV receiver or soundbar on the bus
    always: over CEC the volume keys go to it, whatever the TV. Otherwise for any TV but a
    Samsung (it acknowledges CEC volume and does nothing, and the forwarding breaks the box's
    own volume); a maker the box couldn't name is not held against the TV."""
    if audio_system:
        return True
    return vendor is None or (int(vendor) != SAMSUNG_CEC_VENDOR and vendor_kind(vendor) != "samsung")


def cec_forwarding(adb) -> bool | None:
    """Does the box pass its volume keys to the TV over HDMI-CEC right now? The box's own
    setting (Android 12+: `cec_setting`, older: the global setting); None when it doesn't say."""
    try:
        r = adb(["shell", "cmd", "hdmi_control", "cec_setting", "get", "volume_control_enabled"])
        m = re.search(r"volume_control_enabled\s*=\s*(\d)", r.stdout or "")
        if m:
            if m.group(1) != "1":
                return False
            # the setting stays "1" with HDMI-CEC itself switched off: nothing is forwarded then
            on = re.search(r"hdmi_cec_enabled\s*=\s*(\d)",
                           adb(["shell", "cmd", "hdmi_control", "cec_setting", "get", "hdmi_cec_enabled"]).stdout or "")
            return not (on and on.group(1) == "0")
        v = (adb(["shell", "settings", "get", "global", "hdmi_control_volume_control_enabled"]).stdout or "").strip()
        if v not in ("0", "1"):
            return None
        master = (adb(["shell", "settings", "get", "global", "hdmi_control_enabled"]).stdout or "").strip()
        return v == "1" and master != "0"
    except Exception:
        return None


def enable_cec_volume(adb) -> bool:
    """The box passes its volume keys to the TV over HDMI-CEC. `adb(args)` → CompletedProcess.
    Android 12+ has `cec_setting`; older ones the global setting."""
    def ok(r):
        text = ((r.stdout or "") + (getattr(r, "stderr", "") or "")).lower()
        return r.returncode == 0 and not re.search(r"unknown|error|exception|invalid|not found", text)
    try:
        if ok(adb(["shell", "cmd", "hdmi_control", "cec_setting", "set", "volume_control_enabled", "1"])):
            return True
        return ok(adb(["shell", "settings", "put", "global", "hdmi_control_volume_control_enabled", "1"]))
    except Exception:
        return False


def disable_cec_volume(adb) -> bool:
    """Back to the box keeping its volume keys (what FlingPort turned on, Settings → Off)."""
    try:
        a = adb(["shell", "cmd", "hdmi_control", "cec_setting", "set", "volume_control_enabled", "0"])
        b = adb(["shell", "settings", "put", "global", "hdmi_control_volume_control_enabled", "0"])
        return a.returncode == 0 or b.returncode == 0
    except Exception:
        return False


def _ssdp_renderers(near_ip: str, timeout: float = 2.5) -> list[str]:
    """Addresses in the box's /24 that answer an SSDP search for media renderers."""
    base = near_ip.rsplit(".", 1)[0] + "."
    found = (ip for _text, ip in NT.ssdp_search((NT.UPNP_RENDERER,), timeout))
    return list(dict.fromkeys(ip for ip in found if ip.startswith(base)))[:64]


def find_renderers(near_ip: str, skip=(), extra=(), ssdp=None) -> list[dict]:
    """Media renderers next to the box whose RenderingControl answers (fling_nettv's
    upnp_renderer): {ip, kind: "upnp", control, max}."""
    fn = getattr(NT, "upnp_renderer", None)
    if fn is None or not near_ip:
        return []
    from concurrent.futures import ThreadPoolExecutor
    base = near_ip.rsplit(".", 1)[0] + "."
    ips = [ip for ip in dict.fromkeys(list((ssdp or _ssdp_renderers)(near_ip)) + [e for e in extra if e.startswith(base)])
           if ip != near_ip and ip not in skip]
    if not ips:
        return []

    def one(ip):
        try:
            return fn(ip)
        except Exception:
            return None
    with ThreadPoolExecutor(min(8, len(ips))) as ex:
        got = list(ex.map(one, ips))
    return [dict(r, ip=ip, kind="upnp") for ip, r in zip(ips, got) if isinstance(r, dict) and r.get("control")]


class TvAudio(QObject):
    """Lives on State (`state.tva`)."""

    def __init__(self, state):
        super().__init__()
        self.s = state
        self.bridge = SV._Bridge()
        tokens = KV.store(state.conf.setdefault("samsung", {}), "tokens")
        self.remote = SV.SamsungRemote(tokens, lambda: self._F().save_conf(self.s.conf))
        self.remote.state_changed.connect(self._on_remote)
        self.level: int | None = None
        self.muted = False
        self.want: int | None = None          # where the slider asked the TV to go
        self._gen = 0                         # bumped when another box is chosen (switched)
        self._read_at = 0.0
        self._set_at = 0.0                    # the TV took a level: a read begun before that is older
        self._miss_at = 0.0                   # the last read the TV didn't answer
        self._misses = 0                      # reads without an answer in a row
        self._windows = weakref.WeakSet()     # windows beside the panel that show the level (watch)
        self._held_key = None                 # (remote, key) held down by a walk
        self._after_key = QTimer(self)        # one read for a run of key presses
        self._after_key.setSingleShot(True)
        self._after_key.setInterval(_KEY_READ_MS)
        self._after_key.timeout.connect(self._read_after_key)
        self._ask_at = time.monotonic()       # the panel opened or another box was chosen
        self._new_at = self._ask_at           # another box was chosen (or FlingPort started)
        self._tv: dict | None = None          # the TV the level belongs to
        self._stepping = False
        self._steps_left = 0
        self._reading = False
        self._pending: list[str] = []         # keys pressed while the network remote connects
        self._pending_done: list = []         # … and whom to tell what became of each
        self._waiting: list = []              # `done` of the level being set now
        self._first: list | None = None       # [to, from] of a slider's move that waits for the TV's level
        self.corrected = 0                    # moves dropped because the device was elsewhere than the slider
        self._last: dict[str, dict] = {}      # box ip → the TV behind it that told its level last
        self._cec: dict[str, int | None] = {}  # box ip → its TV's CEC vendor (None: unknown)
        self._cec_busy: set[str] = set()
        self._reach: dict[str, bool] = {}     # TV ip → answered UPnP on the last look
        self._reach_at = 0.0
        self._reach_busy = False
        self._disc_at = -1e9                  # last SSDP look for the Samsung behind the box
        self._disc_busy = False
        # other makers: media renderers next to the box, the CEC forwarding fallback
        self._renderers: list[dict] = []      # UPnP renderers found in the box's /24
        self._scan_at = -1e9
        self._scan_busy = False
        self._scanned: set[str] = set()       # box ips whose neighbourhood was looked at
        self._cec_name: dict[str, str] = {}   # box ip → the TV's CEC name
        self._fwd: dict[str, bool | None] = {}    # box ip → it forwards its volume keys over CEC (as the box says)
        self._avr: dict[str, dict | None] = {}    # box ip → the AV receiver / soundbar on its CEC bus
        self._cec_at: dict[str, float] = {}       # box ip → when its CEC was last read (again every minute)
        self._fwd_gen: dict[str, int] = {}        # box ip → bumped by every change FlingPort makes to its forwarding
        self._net_busy = False
        self._q: queue.Queue | None = None    # one worker: a TV's keys go out in order
        # the box's own volume (its 15 or so steps), shown under the TV's
        self.box_level: int | None = None
        self.box_max: int | None = None
        self.box_want: int | None = None
        self._box_at = 0.0
        self._box_set_at = 0.0                    # the box took a level: a read begun before that is older
        self._box_scale: tuple | None = None      # (whose, from where, its top) `box_want` was meant for
        self._box_busy = False
        self._box_sending = False
        self._box_timer = QTimer(self)
        self._box_timer.setSingleShot(True)
        self._box_timer.setInterval(200)          # wait until the slider stops moving
        self._box_timer.timeout.connect(self._send_box)
        self._poll = QTimer(self)
        self._poll.setInterval(_POLL_MS)
        self._poll.timeout.connect(self._tick)
        self._poll.start()
        QTimer.singleShot(1500, self._tick)

    @staticmethod
    def _F():
        return SV.F                       # the running fling_app (it may be __main__: never import it again)

    def candidates(self) -> list[dict]:
        """TVs FlingPort knows and may use (a Samsung's token, an LG's key, …), every kind, and
        the media renderers found next to the box."""
        out = known_tvs(self.s.devices, self.s.conf)
        seen = {c["ip"] for c in out}
        return out + [dict(r) for r in self._renderers if r["ip"] not in seen]

    def _vendor(self) -> int | None:
        return self._cec.get((self._box() or {}).get("ip") or "")

    def audio_system(self) -> dict | None:
        """The AV receiver / soundbar the box sees on HDMI-CEC ({"name", "vendor", "active"}), or None."""
        return self._avr.get((self._box() or {}).get("ip") or "")

    def cec_offered(self) -> bool:
        return bool(self._box()) and cec_offered(self._vendor(), bool(self.audio_system()))

    def _fitting(self) -> list[dict]:
        """The candidates of the kind the box's CEC names, with a volume backend to use."""
        v = self._vendor()
        return [c for c in fitting(self.candidates(), vendor_kind(v), v) if backend(c["kind"]) is not None]

    def _nconf(self) -> dict:
        return self.s.conf.setdefault("samsung", {})

    def _mine(self, create=False) -> dict:
        import fling_remote as R
        if create:
            return self.s.conf.setdefault("tv_prefs", {}).setdefault(R.tv_id(self.s), {})
        return (self.s.conf.get("tv_prefs") or {}).get(R.tv_id(self.s)) or {}

    def cec_on(self) -> bool:
        """This box passes its − / + to the TV over HDMI-CEC: what the box itself says; until it
        has been asked, what FlingPort last set."""
        box = self._box()
        if not box:
            return False
        fwd = self._fwd.get(box.get("ip") or "")
        return fwd if fwd is not None else self._mine().get("cec_volume") == "on"

    def cec_chosen(self) -> bool:
        """The person picked HDMI-CEC for this box, and it was switched on."""
        return self._pref() == "cec" and self._mine().get("cec_volume") == "on"

    def mode(self) -> str | None:
        """How − / + reach the TV behind the box: "net" (a level: the TV slider), "keys" (over
        the network, no level), "cec" (the box forwards them), "off", None (the box's own)."""
        if not self._box():
            return None
        if self._pref() == "off":
            return "off"
        t = self.tv()
        if t:
            be = backend(t["kind"])
            return "net" if be is not None and be.can_read else "keys"
        return "cec" if self.cec_on() else None

    def keys_only(self) -> bool:
        """The TV gets − / mute / + but reports no level: no TV slider (the keys instead)."""
        return self.mode() in ("keys", "cec")

    def _box(self) -> dict | None:
        d = self.s.device
        return d if d and not SV.is_sv(d) else None

    def direct(self) -> dict | None:
        """The chosen TV itself, when it is one FlingPort drives without a box and its level can be
        read. A Samsung only once it allowed FlingPort: before that nothing is asked of it."""
        d = self.s.device
        if not d or not SV.is_sv(d):
            return None
        kind = d.get("kind") or "samsung"
        be = backend(kind)
        if be is None or not be.can_read or not d.get("ip"):
            return None
        if kind == "samsung" and not self.s.sv.ready and not self._has_token(d):
            return None
        return dict(d, kind=kind)

    def _pref(self):
        import fling_remote as R
        box = self._box()
        return ((self.s.conf.get("tv_prefs") or {}).get(R.tv_id(self.s)) or {}).get("audio_tv") if box else None

    def set_pref(self, value: str | None):
        """None = automatic (the TV over the network, else the box's own volume), "off" = the
        box's own volume, "cec" = the box passes − / + to the TV over HDMI-CEC, else the TV's ip."""
        import fling_remote as R
        mine = self.s.conf.setdefault("tv_prefs", {}).setdefault(R.tv_id(self.s), {})
        ours = mine.get("cec_volume") == "on"     # forwarding FlingPort turned on itself
        if value is None:
            mine.pop("audio_tv", None)
        else:
            mine["audio_tv"] = value
        if value == "cec":
            self._cec_set(True)
        elif ours or (value == "off" and self.cec_on()):
            self._cec_set(False)                  # the box's − / + its own again
        else:
            mine.pop("cec_volume", None)
        self._F().save_conf(self.s.conf)
        self._reset()
        self._tick()
        self.s.changed.emit()

    def tv(self) -> dict | None:
        """The TV whose volume this is: the one the box is plugged into, if FlingPort knows it,
        or the chosen TV itself."""
        box = self._box()
        if not box:
            return self.direct()
        pref = self._pref()
        if pref in ("off", "cec"):
            return None
        if pref:
            return next((c for c in self.candidates() if pref in (c.get("ip"), c.get("mac"))
                         and backend(c["kind"]) is not None), None)
        # the box's CEC names the maker: only TVs of that kind (a Samsung box: only Samsungs)
        alive = [c for c in self._fitting() if self.s.online.get(c["ip"]) is not False
                 and self._reach.get(c["ip"]) is not False]
        return pick(alive, self._reach, {d.get("ip") for d in self.s.devices}, self._tv)

    def active(self) -> bool:
        """The panel shows this TV's volume (a fresh level is known)."""
        t = self.tv()
        return bool(t and self._tv and t["ip"] == self._tv["ip"] and self.level is not None
                    and (time.monotonic() - self._read_at < _SHOWN or self._answer_due(t)))

    def lost(self) -> dict | None:
        """The TV behind the box that told its level before and is away now (off, no network). The box still
        plays into it: its own volume is another output, not a stand-in for this TV's."""
        box = self._box()
        if not box or self._pref() is not None or self.cec_on():
            return None
        last = self._last.get(box.get("ip") or "")
        if not last or self.tv() is not None:
            return None
        return next((c for c in self._fitting() if c["ip"] == last["ip"]), None)

    def silent(self) -> bool:
        """The volume heard is that of a TV behind the box which tells no level now, though it could."""
        t = self.tv() if self._box() else None
        if t:
            be = backend(t["kind"])
            return be is not None and be.can_read and not self.active() and not self._answer_due(t)
        return self.lost() is not None

    def takes(self) -> bool:
        """− / + / mute are for a TV behind the box, answering or not: when key() refuses, they go nowhere."""
        return bool(self._box()) and (self.tv() is not None or self.lost() is not None)

    def _answer_due(self, t) -> bool:
        """The panel has just asked this TV and it hasn't failed to answer."""
        be = backend(t["kind"])
        return bool(be is not None and be.can_read and self._miss_at < self._ask_at
                    and time.monotonic() - self._ask_at < _ASK)

    def fresh_box(self) -> bool:
        """Chosen (or FlingPort started) a moment ago: its first answers are still on the way."""
        return time.monotonic() - self._new_at < _ASK

    def asking(self) -> bool:
        """Whose volume to show isn't known yet: the TV behind the box is being asked. The box's
        own level (mostly its top, "100 %") would be wrong for these seconds, so none is shown."""
        t = self.direct()
        if t:
            return self._answer_due(t) and not self.active()
        box = self._box()
        if not box or self._pref() in ("off", "cec"):
            return False
        t = self.tv()
        if t:
            return self._answer_due(t) and not self.active()
        if self._pref() or not self.fresh_box():
            return False
        ip = box.get("ip") or ""
        v = self.s.tv_volume
        if ip not in self._cec:               # the box hasn't said what it is plugged into
            return bool(v and v.get("max") and int(v.get("level") or 0) >= int(v["max"]))
        vendor = self._cec[ip]
        return vendor is not None and vendor_kind(vendor) in (None, "upnp") and ip not in self._scanned

    def opened(self):
        """The panel is on screen (or a scene needs the level): ask the TV now, not at the next tick."""
        self._ask_at = time.monotonic()
        self._tick(ask=True)
        QTimer.singleShot(int(_ASK * 1000) + 100, self.s.changed.emit)    # no answer: the box's volume

    def watch(self, window):
        """Another window that shows the level (the pinned remote, LIVE) is on screen: the level is
        kept fresh for it too, by the same one timer. Called from its showEvent."""
        self._windows.add(window)
        self.opened()

    @staticmethod
    def _up(visible) -> bool:
        try:
            return bool(visible())
        except RuntimeError:                       # the panel is gone (FlingPort is closing), the timer isn't yet
            return False

    def _shown(self) -> bool:
        """A window that shows the level is open."""
        visible = getattr(self.s, "panel_visible", None)
        if visible and self._up(visible):
            return True
        for w in list(self._windows):
            try:
                if w.isVisible() and not w.isMinimized():
                    return True
            except RuntimeError:              # Qt has deleted it
                self._windows.discard(w)
        return False

    def volume(self) -> dict:
        """{"level" 0–100, "max" 100, "muted", "tv"}. Only while active(): before that the level is not known and
        the 0 here means nothing. It can be minutes old with the panel closed: change() reads it first."""
        return {"level": self.level or 0, "max": 100, "muted": self.muted, "tv": (self._tv or {}).get("name")}

    def _settle(self, ok):
        """Whoever waits for the level being set hears its end."""
        self._first = None
        waiting, self._waiting = self._waiting, []
        for done in waiting:
            done(ok)

    def _drop_keys(self, ok):
        self._pending = []
        told, self._pending_done = self._pending_done, []
        for done in told:
            done(ok)

    def _reset(self):
        self._settle(None)
        self.level, self.want, self._tv, self.muted = None, None, None, False
        self._stepping = False

    def switched(self):
        """Another TV was chosen: levels, waiting keys and half-done walks are the last one's. Also
        between a box and the very TV it sits on: the level is asked anew, not carried over."""
        self._let_go()                        # before its link closes: the TV must not go on by itself
        self._gen += 1
        self._reading = False                 # a read still out is the last TV's: its answer is dropped
        self._after_key.stop()
        self._misses = 0
        if self.remote.state != "off" and self._box() is None:
            self.remote.close()               # the panel's own link to this TV is enough
            self._warm_at = -1e9              # back on the box it connects again at once
        self._reset()
        self._ask_at = self._new_at = time.monotonic()
        gen = self._gen                       # chosen in an open panel: asked at once, not at the next tick
        QTimer.singleShot(0, lambda: gen == self._gen and self.direct() and self._tick())
        QTimer.singleShot(int(_ASK * 1000) + 100, self.s.changed.emit)
        self._drop_keys(None)
        self._read_at = self._set_at = 0.0    # nothing was heard from this one yet
        self._box_timer.stop()
        self.box_level = self.box_max = self.box_want = self._box_scale = None
        self._box_at = 0.0

    def slept(self):
        """This computer slept: nothing asked for before that is sent now."""
        self._let_go()
        self.want, self._stepping = None, False
        self._settle(None)
        self._drop_keys(None)
        self._box_timer.stop()
        self.box_want = self._box_scale = None
        self._box_at = self._read_at = 0.0        # both levels are asked anew

    def _catch_up(self):
        """A walk for the last box's TV ended: the level asked for since goes to this one's."""
        if self.want is not None:
            self._go_level(self.want)

    def _tick(self, ask=False):
        box = self._box()
        if box and self.s.adb_ok():
            self._probe_cec(box.get("ip") or "")
        self._probe_reach()
        t = self.tv()
        if not t and box and self._cec.get(box.get("ip") or "") == SAMSUNG_CEC_VENDOR and self._pref() not in ("off", "cec"):
            self._discover()          # the box sits on a Samsung FlingPort has no address for (yet)
        if not t and box and self._pref() is None:
            vendor = self._cec.get(box.get("ip") or "")
            if vendor is not None and vendor_kind(vendor) in (None, "upnp"):
                self._scan(box.get("ip") or "")   # a Sony & co: a UPnP renderer next to the box?
        if not t:
            if self._tv is not None:
                self._reset()
                self.s.changed.emit()
            if box and self._shown() and self.lost():     # its slider stands there alone
                self._read_box_soon(box)
            return
        shown = self._shown()
        be = backend(t["kind"])
        if be is None or not be.can_read:
            # a TV that takes keys but tells no level (Roku): only the box's own slider to read
            if box and shown:
                self._read_box_soon(box)
            return
        if not box:
            # chosen itself: asked while a window shows it, when asked for, and never otherwise. One
            # that keeps silent (off, or its volume isn't told) is asked less often.
            quiet = self.level is None and self._misses > 1 and time.monotonic() - self._miss_at < _BACK_OFF
            if ask or (shown and not quiet):
                self._read(t)
            return
        # the panel closed and the TV not answering (off): a look every 30 s, not every 2.5 s
        unknown = self.level is None and time.monotonic() - self._miss_at > 30
        if self._stepping or unknown or shown:
            self._read(t)
            # the box's own volume rarely changes (FlingPort updates it when it sets it): an ADB
            # read every 8 s, not on every 2.5 s tick (each read is an `adb shell` on the box)
            self._read_box_soon(box)
        # The panel is open: have the TV's remote channel ready before the first press (the
        # TV can take seconds to answer). Only for a TV that already allowed FlingPort — never a
        # new "Allow?" on its screen — and not more often than every 30 s.
        if shown and self.level is not None and self.remote.state in ("off", "error") \
                and t["kind"] == "samsung" and self._has_token(t) and time.monotonic() - getattr(self, "_warm_at", -1e9) > 30:
            self._warm_at = time.monotonic()
            self._ensure_remote(t)

    def _has_token(self, t) -> bool:
        return bool(KV.fetch(KV.store(self.s.conf.get("samsung") or {}, "tokens"), t))

    def box_volume(self) -> dict | None:
        """{"level", "max"} of the box itself: over ADB (the music stream), else what the box
        reports over the remote session. None while the box forwards its volume keys to the TV
        over CEC: its keys move the TV then, not the box; and when no box is chosen."""
        if not self._box() or self.cec_on():
            return None
        v = self.s.tv_volume if self.s.tv_paired else None
        told = {"level": int(v.get("level") or 0), "max": int(v["max"])} if v and v.get("max") else None
        # what ADB read counts while ADB is there to set it by: the two ways may count in other steps
        if self.box_level is not None and self.box_max and time.monotonic() - self._box_at < _SHOWN \
                and (told is None or self.s.adb_ok()):
            return {"level": self.box_level, "max": self.box_max}
        return told

    def box_told(self, v):
        """The box said its level over the remote session (its own remote, a phone): newer than what ADB read."""
        if (v and self.box_level is not None and v.get("max") == self.box_max and v.get("level") is not None
                and self.box_want is None and not self._box_sending):
            self.box_level, self._box_at = int(v["level"]), time.monotonic()

    def box_aim(self) -> int | None:
        """Where the box's own volume was asked to go and isn't yet."""
        if self.box_want is not None:
            return self.box_want
        want = getattr(self.s, "_tv_vol_want", None)      # sent over the remote session
        v = self.s.tv_volume if self.s.tv_paired else None
        here = self.box_volume() if want is not None and v else None
        return int(want) if here and here["max"] == v.get("max") else None

    def _box_now(self) -> tuple | None:
        """(which box, its top): the scale a level for the box is meant on."""
        box, v = self._box(), self.box_volume()
        return (box.get("ip") or "", v["max"]) if box and v else None

    def _read_box_soon(self, box):
        if self.s.adb_ok() and self.box_want is None and time.monotonic() - self._box_at > 8:
            self._read_box(box.get("ip") or "")

    def _read_box(self, ip):
        if self._box_busy or not ip:
            return
        self._box_busy = True
        gen, began = self._gen, time.monotonic()
        F = self._F()

        def work():
            r = F.adb_cmd(ip, ["shell", "cmd", "media_session", "volume", "--stream", "3", "--get"], timeout=8)
            m = re.search(r"volume is (\d+) in range \[0\.\.(\d+)\]", r.stdout or "")
            return (int(m.group(1)), int(m.group(2))) if m else None

        def done(res):
            self._box_busy = False
            if gen != self._gen or self._box_set_at >= began:     # the last box's answer, or the level before a move
                return
            if isinstance(res, tuple) and self.box_want is None:
                changed = res != (self.box_level, self.box_max)
                self.box_level, self.box_max = res
                self._box_at = time.monotonic()
                if changed:
                    self.s.changed.emit()
        self.bridge.run(work, done)

    def set_box(self, level: int) -> bool:
        """Set the box's own volume, on the scale box_volume() tells (debounced while the slider moves).
        False: it tells no level now, so no number would mean anything."""
        v, box = self.box_volume(), self._box()
        if not v or not box:
            self.box_want = None
            return False
        self._box_scale = (box.get("ip") or "", v["max"])
        self.box_want = max(0, min(v["max"], int(level)))
        self._box_timer.start()
        return True

    def _send_box(self):
        want, box = self.box_want, self._box()
        if want is None or not box:
            self.box_want = None
            return
        ip = box.get("ip") or ""
        if self._box_sending:                     # one walk at a time: two would add their keys up
            return
        now = self.box_volume()
        top = now["max"] if now else None
        if getattr(self, "_box_scale", None) not in (None, (ip, top)):    # 12 of 15 is not 12 of 100
            self.box_want = self._box_scale = None
            self.s.changed.emit()
            return
        seen = now["level"] if now else None
        if self.s.adb_ok():
            self._box_sending = True
            gen = self._gen
            F = self._F()

            def level():
                r = F.adb_cmd(ip, ["shell", "cmd", "media_session", "volume", "--stream", "3", "--get"], timeout=8)
                m = re.search(r"volume is (\d+) in range \[0\.\.(\d+)\]", r.stdout or "")
                if m and top is not None and int(m.group(2)) != top:
                    raise OSError("the box counts in other steps now")
                return int(m.group(1)) if m else None

            def work():
                # Android 14 ignores `media_session volume --set` (and `cmd audio set-volume`) from
                # the shell: step with the volume keys and read the level back, as a remote would.
                # (The box's own keys stay on the box: its CEC volume forwarding is off.)
                cur = first = level()
                if cur is not None and seen is not None and not still_meant(want, seen, cur, top or 15):
                    return cur, None              # its own remote moved it since: left there
                for _ in range(3):
                    if cur is None or cur == want:
                        break
                    code = "24" if want > cur else "25"
                    F.adb_cmd(ip, ["shell", "input", "keyevent", *[code] * min(30, abs(want - cur))], timeout=15)
                    time.sleep(0.3)
                    cur = level()
                return cur, first

            def done(res):
                self._box_sending = False
                if gen != self._gen:                      # the last box's walk
                    if self.box_want is not None:
                        self._box_timer.start()
                    return
                cur, first = res if isinstance(res, tuple) else (None, None)
                self._box_set_at = time.monotonic()
                if isinstance(cur, int):
                    self.box_level, self._box_at = cur, time.monotonic()
                if isinstance(cur, int) and first is None:
                    self.corrected += 1
                    self.box_want = self._box_scale = None
                    self.s.changed.emit()
                    return
                if self.box_want is not None and self.box_want != want:
                    self._box_timer.start()               # the slider moved meanwhile: its last value
                    return
                if isinstance(cur, int) and cur == first and want != cur:
                    # the keys went out and the level didn't move: the box forwards them after
                    # all (the setting changed on the box). Ask the box, don't guess.
                    self._cec.pop(ip, None)
                if self.box_want == want:
                    self.box_want = self._box_scale = None
                    if not isinstance(cur, int):          # no answer: the level isn't the one asked for
                        self._box_at = 0.0
                    self.s.changed.emit()
            self.bridge.run(work, done)
        elif self.s.tv_paired:
            self.s.set_tv_volume(want)            # over the remote session
            self.box_want = self._box_scale = None
        else:                                     # both ways to the box are gone
            self.box_want = self._box_scale = None
            self.s.changed.emit()

    def _discover(self):
        """The box's CEC says Samsung but no known Samsung answers (its address was never
        saved, or it changed): look for Samsung TVs on the network (SSDP) and remember those
        that already allowed FlingPort (a token by MAC or IP). At most every 5 minutes."""
        if self._disc_busy or time.monotonic() - self._disc_at < 300:
            return
        self._disc_busy = True

        def done(res):
            self._disc_busy = False
            self._disc_at = time.monotonic()
            if not isinstance(res, list):
                return
            sam = self.s.conf.setdefault("samsung", {})
            tokens = KV.store(sam, "tokens")
            tvs = sam.setdefault("tvs", [])
            added = False
            for tv in res:
                ip, mac = tv.get("ip") or "", tv.get("mac") or ""
                if not ip or not KV.knows(tokens, tv):
                    continue                  # never allowed FlingPort: it would ask "Allow?" — not now
                old = next((x for x in tvs if (mac and x.get("mac") == mac) or x.get("ip") == ip), None)
                if old is None:
                    tvs.append(dict(tv)); added = True
                elif old.get("ip") != ip:
                    old.update(tv); added = True
            if added:
                self._F().save_conf(self.s.conf)
                self._reach, self._reach_at = {}, 0.0
                print("tv audio: found the Samsung behind the box", flush=True)
                self._tick()
        tokens = KV.store(self.s.conf.get("samsung") or {}, "tokens")
        near = (self._box() or {}).get("ip") or ""
        self.bridge.run(lambda: find_allowed_samsungs(tokens, near), done)

    def _probe_reach(self):
        """Which known Samsung TVs answer right now (another room / network: no)."""
        if (self._reach_busy or not self._box() or self._pref() in ("off", "cec")
                or time.monotonic() - self._reach_at < (60 if self._reach else 10)):
            return
        cands = [c for c in self._fitting() if backend(c["kind"]).can_read]
        ips = [c["ip"] for c in cands]
        # No known Samsung, or one that answered: no look (with none, looking once spun up threads in a
        # loop). One that didn't answer is looked at again a minute later, so it doesn't stay "away".
        if not ips or (len(ips) < 2 and all(self._reach.get(ip) for ip in ips)):
            return
        self._reach_busy = True

        def work():
            out = {}
            for c in cands:
                try:
                    self._read_blocking(c)
                    out[c["ip"]] = True
                except Exception:
                    out[c["ip"]] = False
            return out

        def done(res):
            self._reach_busy = False
            self._reach_at = time.monotonic()
            if isinstance(res, dict):
                if any(not v and self._reach.get(ip) is not False for ip, v in res.items()):
                    self._reach_at -= 50          # one lost answer isn't "away": asked again in 10 s, not a minute
                if any(v and not self._reach.get(ip) for ip, v in res.items()):
                    self._miss_at = 0.0           # a TV answered just now: read its level at once
                self._reach = res
                self._tick()
        self.bridge.run(work, done)

    def _probe_cec(self, ip):
        # the maker is read once; the forwarding setting and the receiver can change on the box
        # (its own Settings, a soundbar switched on): read again every minute
        if not ip or ip in self._cec_busy or (ip in self._cec and time.monotonic() - self._cec_at.get(ip, -1e9) < 60):
            return
        self._cec_busy.add(ip)
        F = self._F()
        gen = self._fwd_gen.get(ip, 0)

        def work():
            r = F.adb_cmd(ip, ["shell", "dumpsys hdmi_control | grep -E -m16 'logical_address|mSystemAudioActivated'"],
                          timeout=8)
            return (r.stdout or "") if r.returncode == 0 else "", cec_forwarding(lambda a: F.adb_cmd(ip, a, timeout=8))

        def done(res):
            self._cec_busy.discard(ip)
            text, fwd = res if isinstance(res, tuple) else ("", None)
            self._cec_at[ip] = time.monotonic()
            first = ip not in self._cec
            if not text and not first:
                return                            # the box didn't answer this time: keep what is known
            avr = cec_audio_system(text)
            if gen != self._fwd_gen.get(ip, 0):
                fwd = self._fwd.get(ip)           # FlingPort changed the forwarding meanwhile: this read is older
            if fwd != self._fwd.get(ip) or avr != self._avr.get(ip):
                self._fwd[ip], self._avr[ip] = fwd, avr
                self.s.changed.emit()
            v = cec_tv_vendor(text)
            self._cec_name[ip] = cec_tv_name(text)
            self._cec[ip] = v if isinstance(v, int) else None
            if first and isinstance(v, int) and v != SAMSUNG_CEC_VENDOR and not self._pref():
                self._reset()
                self.s.changed.emit()
        self.bridge.run(work, done)

    def _read(self, t, then=None):
        gen, began = self._gen, time.monotonic()
        if self._reading:
            if then:                              # a poll is out: ask again right after it
                QTimer.singleShot(150, lambda: gen == self._gen and self._read(t, then))
            return
        self._reading = True
        ip = t["ip"]

        def done(res):
            if gen != self._gen:                  # another TV was chosen meanwhile
                return
            self._reading = False
            if isinstance(res, Exception):
                asked = self.asking()
                self._miss_at = time.monotonic()
                self._misses += 1
                if asked:
                    self.s.changed.emit()        # "…" ends now, not when the wait is over
                if self._tv and self._tv["ip"] == ip and time.monotonic() - self._read_at > _STALE:
                    self.level = None             # the TV is off / away: back to the box's volume
                    self.s.changed.emit()
                if then:
                    then(None)
                return
            self._misses = 0
            level, muted = res
            if self._set_at > began and not then:
                return                            # the TV was set meanwhile: this is the level before that
            if muted is None:                     # it told the level only: the mute stays as last told
                muted = bool(self._tv and self._tv["ip"] == ip and self.muted)
            changed = (level, muted) != (self.level, self.muted) or not self._tv or self._tv["ip"] != ip
            self._tv, self.level, self.muted, self._read_at = t, level, muted, time.monotonic()
            if self._box():
                self._last[self._box().get("ip") or ""] = dict(t)
            if changed:
                self.s.changed.emit()
            if then:
                then(level)
        self.bridge.run(lambda: self._read_blocking(t), done)

    def _read_blocking(self, t):
        """(level, muted) of this TV, raising when it doesn't answer."""
        if t["kind"] == "samsung":
            return read_volume(t["ip"])
        r = backend(t["kind"]).read(t, self._nconf())
        if not r:
            raise OSError("no volume in the answer")
        return max(0, min(100, int(r[0]))), bool(r[1])

    def pressed(self):
        """A volume key went to the chosen TV over its own remote: read what it did."""
        if not self.direct():
            return
        self.want, self._stepping = None, False
        self._settle(None)
        if not self._after_key.isActive():
            self._after_key.start()

    def _read_after_key(self):
        t = self.direct()
        if t:
            self._read(t, lambda _level: None)

    def keys_busy(self) -> bool:
        """Volume keys pressed before are still on their way (a slow TV, a link coming back): a held
        key adds none, or they would all land after it is let go."""
        if SV.is_sv(self.s.device):
            return self.s.sv.keys_busy()
        return bool(self._pending) or bool(self._q is not None and self._q.qsize())

    def _scan(self, near):
        """Media renderers in the box's /24 whose volume answers (Sony and other makers with
        no own backend). At most every 5 minutes."""
        if self._scan_busy or not near or time.monotonic() - self._scan_at < 300:
            return
        self._scan_busy = True
        skip = {c["ip"] for c in known_tvs(self.s.devices, self.s.conf)}
        extra = [d.get("ip") or "" for d in self.s.devices]
        names = {d.get("ip"): d.get("name") for d in self.s.devices if d.get("name")}

        def done(res):
            self._scan_busy = False
            self._scan_at = time.monotonic()
            self._scanned.add(near)
            if not isinstance(res, list):
                return
            found = [dict(r, name=r.get("name") or names.get(r["ip"]) or f"UPnP · {r['ip']}") for r in res]
            if [r["ip"] for r in found] != [r["ip"] for r in self._renderers]:
                self._renderers = found
                print(f"tv audio: {len(found)} media renderer(s) next to the box", flush=True)
                self.s.changed.emit()
            self._tick()
        self.bridge.run(lambda: find_renderers(near, skip, extra), done)

    def _cec_set(self, on: bool):
        """Turn the box's HDMI-CEC volume forwarding on (the person chose "HDMI-CEC") or off.
        Never behind a Samsung; without ADB nothing can be set and the choice is marked failed."""
        box = self._box()
        ip = (box or {}).get("ip") or ""
        mine = self._mine(create=True)
        if on and not cec_offered(self._cec.get(ip), bool(self._avr.get(ip))):
            mine["cec_volume"] = "failed"
            return
        if not ip or not self.s.adb_ok():
            mine["cec_volume"] = "failed" if on else "off"
            return
        F = self._F()
        self._fwd_gen[ip] = self._fwd_gen.get(ip, 0) + 1

        def done(ok):
            mine["cec_volume"] = ("on" if ok is True else "failed") if on else "off"
            if ok is True:
                self._fwd[ip] = on
                self._fwd_gen[ip] = self._fwd_gen.get(ip, 0) + 1
            if on and ok is True and mine.get("audio_tv") != "cec":
                self._cec_set(False)              # another choice was made while it was being switched on
                return
            F.save_conf(self.s.conf)
            print(f"tv audio: HDMI-CEC volume forwarding on the box: {mine['cec_volume']}", flush=True)
            self.s.changed.emit()
        fn = enable_cec_volume if on else disable_cec_volume
        self.bridge.run(lambda: fn(lambda a: F.adb_cmd(ip, a, timeout=8)), done)

    def _serial(self, work, cb):
        """Run `work` on the one worker (in order), `cb(result)` on the UI thread."""
        if self._q is None:
            self._q = queue.Queue()
            threading.Thread(target=self._serve, daemon=True).start()
        self._q.put((work, cb))

    def _serve(self):
        while True:
            work, cb = self._q.get()
            self.bridge.done.emit(cb, SV._safe(work))

    def _net_key(self, t, code, tell=None) -> bool:
        be = backend(t["kind"])
        if be is None:
            return False
        self.want = None
        self._settle(None)
        conf, gen = self._nconf(), self._gen

        def done(ok):
            if tell:
                tell(ok is True if gen == self._gen else None)
            if gen != self._gen:
                return
            if ok is not True:
                self.s._set(last_error="Громкость телевизора: ТВ не ответил по сети.")
            elif be.can_read:
                QTimer.singleShot(400, lambda: self._read(t))
        self._serial(lambda: gen == self._gen and be.key(t, conf, int(code)), done)     # none left over for another TV
        return True

    def _net_set(self, t, target):
        be = backend(t["kind"])
        if be is None or not (be.can_set or be.can_read):
            return
        self.want = max(0, min(100, int(target)))
        if self._net_busy:
            return                                # the running walk picks up the newest `want`
        self._net_busy = True
        gen = self._gen
        conf = self._nconf()

        def done(res):
            self._net_busy = False
            if gen != self._gen:
                self._catch_up()
                return
            level, target = res if isinstance(res, tuple) else (None, None)
            if not isinstance(level, int) and be.can_read and self.want is not None:
                self.s._set(last_error="Громкость телевизора: ТВ не ответил по сети.")
            if isinstance(level, int):
                self._tv, self.level, self._read_at = t, level, time.monotonic()
                self._set_at = self._read_at
                self._unmuted(t)
            if self.want is not None and target is not None and self.want != target:
                self._net_set(t, self.want)       # the slider moved on after the walk ended
                return
            self.want = None
            self._settle(isinstance(level, int) and target is not None and abs(level - target) <= 1)
            self.s.changed.emit()
        self._serial(lambda: walk(be, t, conf, lambda: self.want if gen == self._gen else None), done)

    def _unmuted(self, t):
        """The level was set on a muted TV: most turn the sound on with it. Ask, don't guess."""
        if self.muted:
            QTimer.singleShot(300, lambda gen=self._gen: gen == self._gen and self._read(t, lambda _level: None))

    def _link(self):
        """The Samsung remote the keys go over: the panel's own for the chosen TV itself."""
        return self.remote if self._box() else self.s.sv.samsung

    def _let_go(self):
        """The key a walk holds down is let go."""
        held, self._held_key = self._held_key, None
        if held:
            held[0].key(held[1], "Release")

    def _ensure_remote(self, t) -> bool:
        r = self._link()
        if r is not self.remote:                  # the chosen TV's: Hub connects it, by its own rules
            if r.state != "ready":
                self.s.sv.link_up()
            return r.state == "ready"
        if r.state == "ready" and r.tv and r.tv.get("ip") == t["ip"]:
            return True
        if r.state not in ("connecting", "waiting") or not r.tv or r.tv.get("ip") != t["ip"]:
            r.connect_to(t)
        return False

    def _on_remote(self, st):
        print(f"tv audio: samsung remote {st}", flush=True)
        if st == "ready":
            self._retried = False
            keys, self._pending = self._pending, []
            told, self._pending_done = self._pending_done, []
            sent = [self.remote.key(k) is not False for k in keys]
            for done in told:
                done(all(sent))
            if keys:
                QTimer.singleShot(500, lambda: self._tv and self._read(self._tv))
        elif st == "waiting":
            self.s._set(last_error=SV.AGAIN if getattr(self.remote, "again", False) is True else "Нажмите «Разрешить» на экране ТВ")
        elif st == "error" and self._pending and not getattr(self, "_retried", False) and self._tv:
            # The TV's remote channel times out now and then (several clients on it, a busy
            # TV while a video plays): try once more and keep the presses.
            self._retried = True
            t = self._tv
            QTimer.singleShot(700, lambda: self.remote.connect_to(t))
        elif st in ("denied", "error") and self._pending:
            self._drop_keys(False)
            self._retried = False
            self.s._set(last_error="Громкость телевизора: ТВ Samsung не ответил по сети.")

    def key(self, code: int, done=None) -> bool:
        """Volume − (25), + (24) or mute (164) for the TV behind the box.
        True: accepted for that TV; it is on its way, and `done(ok)` is called once when that ends: True it went
        out, False the TV didn't answer, None dropped (another TV was chosen).
        False: nothing was sent and `done` is never called. Either there is no such TV (takes() is False: the keys
        are the chosen device's own, also when the box forwards them over CEC), or it is there and can't take the
        key now (takes() is True: it is away, or ten presses wait already). Then say so; never use the box instead."""
        name = _KEYS.get(int(code))
        t = self.tv()
        if not name or not t or not self._box():
            return False                      # CEC forwarding: the box passes them on itself
        if t["kind"] != "samsung":
            return self._net_key(t, code, done)
        ready = self._ensure_remote(t)
        if not ready and len(self._pending) >= 10:
            return False
        self.want = None
        self._stepping = False
        self._settle(None)
        if ready:
            before = self.level
            sent = self.remote.key(name) is not False
            if done:
                QTimer.singleShot(0, lambda: done(sent))

            def check(level):
                # The channel can look open while the TV has dropped it (seen while a video
                # plays): nothing moved → connect again and repeat this press once.
                if (name != "KEY_MUTE" and level is not None and before is not None and level == before
                        and not (name == "KEY_VOLUP" and level >= 100) and not (name == "KEY_VOLDOWN" and level <= 0)
                        and not self._pending):
                    print("tv audio: a press did nothing, reconnecting", flush=True)
                    self._pending.append(name)
                    self.remote.connect_to(t)
            QTimer.singleShot(600, lambda: self._read(t, check))
        else:
            self._pending.append(name)
            if done:
                self._pending_done.append(done)
        return True

    def set_level(self, target: int, done=None, seen: int | None = None) -> bool:
        """Take the volume of the TV (behind the box, or chosen itself) to `target`, 0–100 of its own scale.
        True: accepted; `done(ok)` is called once: True the TV is at that level, False it didn't answer or
        stopped elsewhere, None another level, a volume key or another TV came in between.
        False: nothing was sent and `done` is never called: no such TV, or it can neither be set nor read
        (only − / +). A level for it is never given to the box.
        `seen`: the level a slider was moved from. One not heard from the TV just now is read again first, and when
        the TV is elsewhere (still_meant) nothing is sent: done(False), `corrected` counts it."""
        t = self.tv()
        if not t:
            return False
        be = SAMSUNG if t["kind"] == "samsung" else backend(t["kind"])
        if be is None or not (be.can_set or be.can_read):
            return False
        first = self._first
        self._settle(None)
        if done:
            self._waiting.append(done)
        if seen is None or not be.can_read or self.want is not None or (
                first is None and time.monotonic() - max(self._read_at, self._set_at) < _JUST_NOW):
            self._go_level(target)
            return True
        self._first = mine = first or [target, seen]        # the hand moves on while the TV is asked: one read
        mine[0] = target
        if first is None:
            gen = self._gen

            def then(level):
                if gen != self._gen or self._first is not mine:
                    return                                    # a key, a sleep or another TV came in between
                self._first = None
                if level is not None and still_meant(mine[0], mine[1], level):
                    self._go_level(mine[0])
                    return
                self.corrected += 1
                if level is None:
                    self.s._set(last_error="Громкость телевизора: ТВ не ответил по сети.")
                self._settle(False)
                self.s.changed.emit()
            self._read(t, then)
        return True

    def change(self, delta: int, done=None) -> bool:
        """The level now and `delta` more or less: read first, so that a level somebody changed meanwhile is
        neither jumped back over nor added to. Without an answer nothing is sent. Returns and `done`: set_level."""
        t = self.tv()
        if not t:
            return False
        be = SAMSUNG if t["kind"] == "samsung" else backend(t["kind"])
        if be is None or not be.can_read:
            return False
        if self.want is not None:                 # still on its way: from where it goes
            return self.set_level(self.want + int(delta), done)
        self._settle(None)
        if done:
            self._waiting.append(done)
        gen, mine = self._gen, list(self._waiting)

        def then(level):
            if gen != self._gen or self.want is not None or self._waiting != mine:
                return                            # something newer was asked for: it has told whoever waited
            if level is None:
                self._settle(False)
            else:
                self._go_level(level + int(delta))
        self._read(t, then)
        return True

    def _go_level(self, target: int):
        """Walk the TV's volume there, a step at a time with read-back."""
        t = self.tv()
        if not t:
            self.want = None
            self._settle(False)
            return
        if t["kind"] != "samsung":
            self._net_set(t, target)
            return
        self.want = max(0, min(100, int(target)))
        self._steps_left = 2 * abs(self.want - (self.level or 0)) + 6
        if self._stepping or getattr(self, "_direct_busy", False):
            return                              # the running set picks up the newest `want`
        # UPnP SetVolume first: the level at once, no stream of remote keys (a long walk of
        # KEY_VOLDOWN could stall, and a stray key opens apps in the TV's menu). Keys only
        # when the TV refuses it.
        self._direct_busy = True
        want, ip, gen = self.want, t["ip"], self._gen

        def done(ok):
            self._direct_busy = False
            if gen != self._gen:
                self._catch_up()
                return
            if ok is True:
                self._tv, self.level, self._read_at = t, want, time.monotonic()
                self._set_at = self._read_at
                self._unmuted(t)
                if self.want in (want, None):   # None: a key was pressed meanwhile, its read follows
                    self.want = None
                    self._settle(True)
                    self.s.changed.emit()
                else:                           # the slider moved on meanwhile
                    self._go_level(self.want)
                return
            if self.want is not None and not self._stepping:
                self._stepping = True
                self._step(t)
        self.bridge.run(lambda: set_volume_direct(ip, want), done)

    def _step(self, t, gen=None):
        gen = self._gen if gen is None else gen
        if gen != self._gen:                    # another box since: its walk has its own steps
            return
        if not self._stepping or self.want is None:
            self._stepping = False
            return
        if not self._ensure_remote(t):
            self._steps_left -= 1
            if self._steps_left <= 0 or self._link().state in ("denied", "error"):
                self._stepping, self.want = False, None
                self._settle(False)
                self.s.changed.emit()
                return
            QTimer.singleShot(400, lambda: self._step(t, gen))
            return

        def got(level):
            if gen != self._gen or not self._stepping or self.want is None:
                return
            self._steps_left -= 1
            if level is None or level == self.want or self._steps_left <= 0:
                there = level == self.want
                self._stepping, self.want = False, None
                self._settle(there)
                self.s.changed.emit()
                return
            code = "KEY_VOLUP" if self.want > level else "KEY_VOLDOWN"
            far = abs(self.want - level)
            if far > _HOLD_FROM:
                # a big move: hold the key like on the TV's own remote — the TV repeats it at its
                # own pace (~18 steps/s on a Samsung TV (2018) vs ~3/s for single presses, which it drops
                # when faster) — for about 85 % of the way, then exact presses with read-back
                self._link().key(code, "Press")
                self._held_key = (self._link(), code)
                t0, up = time.monotonic(), code == "KEY_VOLUP"

                def held():
                    """Lets go when the way is done, or the moment the goal moves nearer or behind."""
                    want = self.want if gen == self._gen else None
                    way = 0 if want is None else want - level if up else level - want
                    left = _HOLD_DELAY_MS + way * _HOLD_SHARE / _HOLD_RATE * 1000 - (time.monotonic() - t0) * 1000
                    if way > 0 and left > 0:
                        QTimer.singleShot(int(min(100, left)) + 1, held)
                        return
                    self._let_go()
                    QTimer.singleShot(_SETTLE_MS, lambda: self._step(t, gen))
                held()
                return
            self._link().key(code)
            QTimer.singleShot(_STEP_MS, lambda: self._step(t, gen))
        self._read(t, got)
