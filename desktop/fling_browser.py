# SPDX-License-Identifier: MIT
"""What the browser extension may ask FlingPort for, beyond the keys of fling_actions: the cast queue,
the recent casts and why the TV is silent.

The queue and the recent list are fling_media's own (the ones the panel shows); nothing is kept twice.
What comes from a browser is checked here before it gets any further: web addresses only, numbers that
are numbers. The extension learns names of local files, never their paths.

    GET  /v1/status      … "browser_api": 1, "queue": {…} or null, "device": {…, "online", "why"}
    GET  /v1/recent      {"ok": true, "recent": [{"id", "title", "host", "kind", "url"}]}
    POST /v1/action      queue_add {url, title, start, …as cast} · queue_play {id?} · queue_move {id, by}
                         queue_remove {id} · queue_clear · recast {id} · recent_clear
"""
import hashlib
import ipaddress
import itertools
import math
import os
import re
import time
import unicodedata
from urllib.parse import urlparse

from PyQt6.QtCore import QObject, QTimer

import fling_media as M
from fling_actions import Bad

API = 1                 # raised when the extension must know more; BROWSER_API in background.js is its side
FEATURES = ["queue", "recent"]
ACTIONS = {"queue_add", "queue_play", "queue_move", "queue_remove", "queue_clear", "recast", "recent_clear"}
QUEUE_MAX = 200         # links a browser may line up
QUEUE_SHOWN = 40        # from the one that plays on: what one status carries
JUST_CAST_S = 30        # a link was sent and the TV has not said yet that it plays
UNSEEN_S = 90           # …and if it never does, the queue waits for a press
WHY_S = 10.0            # the computer's network is looked at this often, not at every status

_ids = itertools.count(1)
_salt = os.urandom(16)


# ---------------------------------------------------------------- what a browser sends

def web(url) -> str:
    """The address, or "" when it is not a web one. A path in its place would be opened as a file:
    served to the home network, or, on \\\\server\\share, answered with the Windows login hash."""
    url = str(url or "").strip()[:4096]
    return url if M.is_web(url) else ""


def odd(url: str) -> bool:
    """A host that programs read differently: 010.0.0.1, 192.168.1%2E1, wide digits, a backslash. Browsers never write one."""
    name = (urlparse(url).hostname or "").rstrip(".")
    if re.search(r"[\\\s\x00-\x1f]", url) or "%" in name or "\u3002" in name or unicodedata.normalize("NFKC", name) != name:
        return True
    if not re.fullmatch(r"\d+|0x[0-9a-f]*", name.rpartition(".")[2]):
        return False
    try:
        ipaddress.IPv4Address(name)
        return False
    except ValueError:
        return True                                            # 3232235777, 0xC0.0xA8.1.1, 127.1


def at_home(url: str) -> bool:
    """An address inside this computer or the home network."""
    name = (urlparse(url).hostname or "").rstrip(".")
    try:
        ip = ipaddress.ip_address(name)
    except ValueError:
        return "." not in name or name.endswith((".local", ".lan", ".home", ".internal", ".localhost", ".home.arpa"))
    if ip.version == 6:                                        # an IPv4 address inside it
        ip = (ip.ipv4_mapped or ip.sixtofour or
              (ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF) if ip in ipaddress.ip_network("64:ff9b::/96") else ip))
    return not ip.is_global


def stream(src, page: str) -> str:
    """The address of its video as the page tells it. A page of the internet can't send the TV to an
    address in the home network that way (a router's, say): the TV would ask it without a word."""
    src = web(src)
    return "" if src and (odd(src) or at_home(src)) and (odd(page) or not at_home(page)) else src


def seconds(v):
    """A position in seconds, or None. JSON's 1e999 is inf, and int(inf) raises later on."""
    ok = isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and 0 <= v <= 7 * 86400
    return float(v) if ok else None


def tab_media(raw, page: str) -> dict | None:
    """The page's player as /v1/tab reports it. State.cast_tab works with these values later."""
    if not isinstance(raw, dict):
        return None
    return {"time": seconds(raw.get("time")) or 0, "duration": seconds(raw.get("duration")) or 0,
            "paused": bool(raw.get("paused")), "ended": bool(raw.get("ended")), "src": stream(raw.get("src"), page),
            "audio_track": raw.get("audio_track"), "captions": raw.get("captions")}


def request(F, body: dict) -> dict | None:
    """The body of `cast` and `queue_add` → what to play; None: not a web page."""
    url = web(body.get("url"))
    src = stream(body.get("media_src"), url)
    if not url:
        return None
    if src and F.classify(url)[0] == "maybe" and F.classify(src)[0] == "direct":
        url = src                              # the page's own stream, for sites yt-dlp doesn't know
    return {"url": url, "title": str(body.get("title") or "")[:300] or None, "start": seconds(body.get("start")),
            "audio_track": F.yt_audio_track(body.get("audio_track"), url),
            "captions": F.yt_captions(body.get("captions"), url), "private": body.get("private") is True}


def cast(state, panel, r: dict):
    """Play it now, in place of what plays."""
    hush(state, r)
    state.last_error = None
    state.cast(r["url"], notify=not panel.on_screen(), start=r["start"], title=r["title"],
               audio_track=r["audio_track"], captions=r["captions"])


def hush(state, r: dict):
    """From a private window: neither the recent list nor the place it was left at is written down."""
    key = M.resume_key(r["url"])
    (state.media.private.add if r["private"] else state.media.private.discard)(key)


# ---------------------------------------------------------------- the queue

class Queue(QObject):
    """fling_media's queue, filled from a browser.

    A link cast on its own (State.cast) is not in that queue, and nothing waits for its end. So when
    something is added behind it, the link becomes the queue's first item, and this object watches the
    TV until it is over. Anything after that is played by fling_media as always."""

    def __init__(self, F, state, panel):
        super().__init__(state)
        self.F, self.s, self.m, self.panel = F, state, state.media, panel
        self.waiting: list[dict] = []          # added while the TV is still being given the one before
        self.key = self.pos = None             # the link watched, and where it was last seen
        self.gen, self.since, self.seen, self.quiet, self.ticks = 0, 0.0, False, 0, 0
        self.t = QTimer(self)
        self.t.setInterval(1000)
        self.t.timeout.connect(self._watch)
        state.changed.connect(self._changed)

    # --- adding
    def add(self, r: dict) -> bool:
        """True: nothing was playing, so it starts now."""
        s, m = self.s, self.m
        if len(m.items) + len(self.waiting) >= QUEUE_MAX:
            raise Bad("queue_full", "the queue is full", 409)
        if s.cast_in_flight:
            self.waiting.append({**r, "qid": next(_ids), "ip": s.ip})
            return False
        item = {"src": r["url"], "title": r["title"], "web": True, "qid": r.get("qid") or next(_ids),
                "start": r["start"], "private": r["private"]}
        if not m.count:
            just_cast = bool(m.cur_key and m.armed_at and m.lock_cid is None
                             and time.monotonic() - m.armed_at < JUST_CAST_S)
            if not s.has_media and not just_cast:
                cast(s, self.panel, r)
                return True
            link = self._link() if just_cast or self._ours(m.cur_key) else None
            m.items, m.order, m.pos, m.origin = ([link] if link else []), ([0] if link else []), 0, None
            m.played_any, m.failures = bool(link), 0
            m.phase = "playing" if link else "stopped"      # not FlingPort's: it isn't cut off, the queue waits
            if link:
                self._follow()
        hush(s, r)
        m.items.append(item)
        m.order.append(len(m.items) - 1)
        s.changed.emit()
        return False

    def _link(self) -> dict | None:
        """The link cast last, as a queue item."""
        m = self.m
        last = getattr(m, "last_link", None)
        if not last or not m.cur_key or M.resume_key(last["src"]) != m.cur_key:
            return None
        return {"src": last["src"], "title": last["title"], "web": True, "qid": next(_ids),
                "private": m.cur_key in m.private}

    def _changed(self):
        if self.waiting and not self.s.cast_in_flight:
            QTimer.singleShot(0, self._flush)              # after State.cast has finished its own part

    def _flush(self):
        if self.s.cast_in_flight:
            return
        rest, self.waiting = self.waiting, []
        for r in rest:
            if r["ip"] == self.s.ip:                       # another TV chosen meanwhile: not meant for it
                try:
                    self.add(r)
                except Bad:
                    pass

    # --- until the first link is over
    def _ours(self, key) -> bool:
        """The TV plays the link `key` stands for."""
        s, m = self.s, self.m
        if not key or not s.has_media:
            return False
        cid = (s.status or {}).get("content_id")
        if key.startswith("yt:") and cid == key[3:]:
            return True
        # YouTube's own session may give a title and no id: then nothing says it is another video
        return m.cur_key == key and (m.owns_playback or (m.lock_cid is None and not cid))

    def _follow(self):
        m = self.m
        self.key, self.gen, self.pos = m.cur_key, m.gen, m.last_pos
        self.since = m.item_started = time.monotonic()
        self.seen, self.quiet, self.ticks = False, 0, 0
        self.t.start()

    def _watch(self):
        m, s = self.m, self.s
        if m.gen != self.gen or not m.count or m.phase != "playing":     # played on by fling_media, or cleared
            self.t.stop()
            return
        self.ticks += 1
        if self.ticks % 3 == 0:
            s.refresh(with_tab=False)
        if self._ours(self.key):
            st = s.status
            self.seen, self.quiet = True, 0
            if st.get("elapsed") is not None and st.get("duration"):
                self.pos = (st["elapsed"], st["duration"])
            return
        if not self.seen:
            if time.monotonic() - self.since > UNSEEN_S:
                self.t.stop()
                m.phase = "stopped"
                s.changed.emit()
            return
        self.quiet += 1
        if self.quiet < 3:                                 # one missed answer is not the end
            return
        self.t.stop()
        m.last_pos = self.pos or (None, None)
        m.taken = False                                    # after the end YouTube plays on by itself: nobody took the TV
        m._decide(self.gen)                                # finished: the next one; stopped: the queue waits

    # --- changing
    def _find(self, qid) -> int:
        for k, i in enumerate(self.m.order):
            if self.m.items[i].get("qid") == qid and qid is not None:
                return k
        raise Bad("gone", "that item is not in the queue any more", 409)

    def play(self, qid=None):
        if qid is None:
            if not self.m.count:
                raise Bad("gone", "the queue is empty", 409)
            self.m.resume_queue()
        else:
            self.m.jump(self._find(qid))

    def _first(self) -> int:
        """The first place that may change: not the one the TV plays."""
        return self.m.pos + (0 if self.m.phase == "stopped" else 1)

    def move(self, qid, by: int):
        m, k = self.m, self._find(qid)
        lo = self._first()
        if k < lo:
            raise Bad("playing", "that item is playing or has been played", 409)
        m.order.insert(max(lo, min(m.count - 1, k + by)), m.order.pop(k))
        self.s.changed.emit()

    def remove(self, qid):
        m = self.m
        for r in self.waiting:
            if r["qid"] == qid:
                self.waiting.remove(r)
                self.s.changed.emit()
                return
        k = self._find(qid)
        if k == m.pos and m.phase != "stopped":
            raise Bad("playing", "that item is playing", 409)
        i = m.order.pop(k)
        m.items.pop(i)
        m.order = [x - (x > i) for x in m.order]
        if k < m.pos:
            m.pos -= 1
        if not m.order or (m.phase == "stopped" and m.pos >= len(m.order)):      # nothing left to play
            m._clear()
        self.s.changed.emit()

    def clear(self):
        """What is lined up goes; what the TV plays goes on."""
        m = self.m
        self.waiting = []
        if m.phase in ("playing", "loading") and m.count:
            m.items, m.order, m.pos = [m.current], [0], 0
            self.s.changed.emit()
        else:
            m.clear()

    # --- showing
    def snapshot(self) -> dict:
        m = self.m
        items = []
        for k in range(m.pos, min(m.count, m.pos + QUEUE_SHOWN)):
            it = m.items[m.order[k]]
            it.setdefault("qid", next(_ids))
            items.append({"id": it["qid"], "title": m.item_name(it), "host": host(it["src"]),
                          "now": k == m.pos and m.phase != "stopped"})
        items += [{"id": r["qid"], "title": r["title"] or r["url"], "host": host(r["url"]), "now": False,
                   "waiting": True} for r in self.waiting]
        return {"items": items, "index": m.pos, "count": m.count + len(self.waiting), "phase": m.phase,
                "repeat": m.repeat, "shuffle": m.shuffle}


def queue(F, state, panel) -> Queue:
    q = getattr(state, "_browser_queue", None)
    if q is None:
        q = state._browser_queue = Queue(F, state, panel)
    return q


def host(src: str) -> str:
    """The site, or "" for a file on this computer."""
    return M.F.host_of(src) if M.is_web(src) else ""


# ---------------------------------------------------------------- recent casts

def recent_id(src: str) -> str:
    return hashlib.sha256(_salt + src.encode("utf-8", "replace")).hexdigest()[:16]


def recent(state) -> dict:
    out = []
    for h in state.media.history():
        src, is_web = h["src"], M.is_web(h["src"])
        out.append({"id": recent_id(src), "title": str(h.get("title") or (src if is_web else os.path.basename(src)))[:300],
                    "host": host(src), "kind": h.get("kind") or ("web" if is_web else "file"),
                    "url": src if is_web else ""})
    return {"ok": True, "recent": out}


def recast(F, state, rid):
    h = next((x for x in state.media.history() if recent_id(x["src"]) == rid), None)
    if h is None:
        raise Bad("gone", "that cast is not in the list any more", 409)
    state.last_error = None
    if F.SV.is_sv(state.device) and not M.is_web(h["src"]):
        state.send_files([h["src"]])                       # not a Cast TV: its own way for files
    else:
        state.media.recast(h)


# ---------------------------------------------------------------- the TV

_why = [None, 0.0, None]                                   # [ip, when, code]


def device(F, state) -> dict | None:
    """The chosen TV, whether it answers and, if not, what the computer's network says about it."""
    d = state.device
    if not d:
        return None
    online = True if state.remote_ready else state.tv_status(d)
    why = None
    if online is False:
        if _why[0] != d["ip"] or time.monotonic() - _why[1] > WHY_S:
            _why[:] = d["ip"], time.monotonic(), F.SV.NT.why_silent(d["ip"])
        why = _why[2]
    return {"name": d["name"], "ip": d["ip"], "online": online, "why": why}


def status(F, state, panel) -> dict:
    """The status fields of this module. No queue on a TV that is not a Cast one (Samsung, LG, Roku…):
    fling_media's player can't drive it."""
    return {"browser_api": API, "device": device(F, state),
            "devices": [{"name": d["name"], "ip": d["ip"], "online": state.tv_status(d)} for d in state.devices],
            "queue": None if F.SV.is_sv(state.device) else queue(F, state, panel).snapshot()}


# ---------------------------------------------------------------- /v1/action

def run(F, state, panel, body: dict) -> dict | None:
    """Carry out one of ACTIONS → what to add to the answer. None: not one of ours."""
    a = body.get("action")
    if not isinstance(a, str) or a not in ACTIONS:
        return None
    if a == "recent_clear":
        state.media.clear_history()
        return {}
    if not state.device and a in ("queue_add", "queue_play", "recast"):
        raise Bad("no_device", "no TV is chosen in FlingPort", 409)
    if a == "recast":
        recast(F, state, body.get("id"))
        return {}
    if F.SV.is_sv(state.device):
        raise Bad("no_queue", "this TV has no queue", 409)
    q = queue(F, state, panel)
    if a == "queue_add":
        r = request(F, body)
        if r is None:
            raise Bad("not_web", "not a web page")
        return {"started": q.add(r)}
    if a == "queue_play":
        state.last_error = None
        q.play(body.get("id"))
    elif a == "queue_move":
        by = body.get("by")
        if isinstance(by, bool) or not isinstance(by, int) or not by or abs(by) > QUEUE_MAX:
            raise Bad("bad_param", '"by" must be a whole number, not 0')
        q.move(body.get("id"), by)
    elif a == "queue_remove":
        q.remove(body.get("id"))
    elif a == "queue_clear":
        q.clear()
    return {}
