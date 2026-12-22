# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""LIVE companion for official YouTube on the TV.

The TV's YouTube app paints DRM video that scrcpy cannot mirror (black plane). When we know
the video id (YouTube Lounge link, or the TV's own media session), LIVE shows the same video
in a WebView2 pane on the PC. Sound stays on the TV unless the user asks for it on this PC.

How the pane is built:
  * YouTube refuses an embed that is opened as the page itself (no Referer: "Error 153"). So
    the pane opens a page of our own, served from memory under ORIGIN, and that page holds the
    youtube-nocookie.com player in a frame.
  * The page talks to the player with YouTube's documented postMessage protocol (the one its
    IFrame API uses): it learns the real position, the state and any error (100, 101, 150,
    153…), and passes on seek / play / pause / mute. Following the TV therefore never reloads
    the page; only another video does.
  * scrcpy is hidden only once the player says the video is there. Any failure (no WebView2,
    no view, no page, an embed error) leaves `active` False and the view closed.

Nothing here is process-wide: its own WebView2 environment and data folder, an in-private
profile, its browser arguments passed to that environment alone."""
from __future__ import annotations

import json
import os
import re
import sys
import time

_YT_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_YT_PKGS = frozenset({
    "com.google.android.youtube.tv",
    "com.google.android.youtube.tvunplugged",
    "com.google.android.youtube.tvmusic",
    "com.google.android.youtube.tvkids",
    "com.google.android.apps.youtube.unplugged",
})

# Chromium flag: autoplay with sound without a click, for this pane's environment only
_BROWSER_ARGS = "--autoplay-policy=no-user-gesture-required"

ORIGIN = "https://flingport.invalid"            # our page's made-up address (.invalid never resolves)
PAGE = ORIGIN + "/live-youtube"
EMBED = "https://www.youtube-nocookie.com"
_FRAME = re.compile(r"https://www\.youtube-nocookie\.com/embed/[A-Za-z0-9_-]{11}\?[^\s#]*")

SEEK_SLACK = 8.0          # the TV is this far from the page: a seek, not jitter
FRESH = 3.0               # the page's last word on its position is trusted this long
CONFIRM_MIN, CONFIRM_MAX = 1.0, 10.0   # a jump counts when the TV says it twice, this far apart
STUCK = 5.0               # "playing" with a position that stands still this long: not a clock
SETTLE = 1.5              # after a seek, wait this long before judging whether it took
LOAD_TIMEOUT = 15.0       # no playable video this long after opening: failed
RETRY_AFTER = 30.0        # a failure that may pass (network, WebView2 process) is tried again after this
GIVE_UP = 3               # such failures in a row for one video: no more tries while LIVE is open
NUDGE = 3.0               # play / pause / mute are repeated to the page no more often than this
ST_ENDED, ST_PLAYING, ST_PAUSED, ST_BUFFERING, ST_CUED, ST_UNSTARTED = 0, 1, 2, 3, 5, -1

_ENV = None
_ENV_ERR = None
_ENV_WAIT: list = []

# The page. It is constant: the video id and the numbers come in the query and are checked
# again here, so nothing from the TV is ever written into HTML or script.
PAGE_HTML = r"""<!doctype html><html><head><meta charset="utf-8">
<meta name="referrer" content="strict-origin-when-cross-origin">
<style>html,body{margin:0;height:100%;background:#000;overflow:hidden}
iframe{border:0;width:100%;height:100%;display:block}</style></head><body><script>
(function () {
  var q = new URLSearchParams(location.search), id = q.get('v') || '', n = q.get('n') || '';
  var wv = window.chrome && window.chrome.webview;
  if (!wv || !/^[A-Za-z0-9_-]{11}$/.test(id)) return;
  var YT = 'https://www.youtube-nocookie.com', info = {}, err = 0, heard = false, last = 0, timer = 0;
  var f = document.createElement('iframe');
  f.allow = 'autoplay; encrypted-media';
  f.referrerPolicy = 'strict-origin-when-cross-origin';
  f.src = YT + '/embed/' + id + '?enablejsapi=1&origin=' + encodeURIComponent(location.origin) +
    '&autoplay=' + (q.get('p') === '1' ? 1 : 0) + '&mute=' + (q.get('m') === '0' ? 0 : 1) +
    '&controls=1&rel=0&playsinline=1&fs=0&start=' + (parseInt(q.get('t'), 10) || 0);
  function say(o) { try { f.contentWindow.postMessage(JSON.stringify(o), YT); } catch (e) {} }
  function cmd(func, args) { say({event: 'command', func: func, args: args || []}); }
  function listen() {
    say({event: 'listening', id: 1, channel: 'widget'});
    ['onReady', 'onStateChange', 'onError'].forEach(function (e) { cmd('addEventListener', [e]); });
  }
  function tell() {
    timer = 0; last = Date.now();
    wv.postMessage({fp: 'live-yt', n: n, v: id, error: err,
      state: typeof info.playerState === 'number' ? info.playerState : null,
      t: typeof info.currentTime === 'number' ? info.currentTime : null,
      muted: typeof info.muted === 'boolean' ? info.muted : null});
  }
  function soon(now) {
    if (now || Date.now() - last >= 500) { if (timer) clearTimeout(timer); tell(); }
    else if (!timer) timer = setTimeout(tell, 500);
  }
  window.addEventListener('message', function (e) {
    if (e.origin !== YT || e.source !== f.contentWindow) return;
    var d; try { d = JSON.parse(e.data); } catch (x) { return; }
    if (!d || typeof d !== 'object') return;
    heard = true;
    if (d.event === 'onError') { err = Number(d.info) || -1; soon(true); return; }
    var i = d.info;
    if ((d.event === 'infoDelivery' || d.event === 'initialDelivery') && i && typeof i === 'object') {
      var st = info.playerState, mu = info.muted;
      ['playerState', 'currentTime', 'muted'].forEach(function (k) { if (k in i) info[k] = i[k]; });
      soon(info.playerState !== st || info.muted !== mu);
    }
  });
  wv.addEventListener('message', function (e) {
    var d = e.data || {};
    if (d.fp !== 'live-yt') return;
    if (typeof d.seek === 'number' && isFinite(d.seek)) cmd('seekTo', [Math.max(0, d.seek), true]);
    if (d.play === true) cmd('playVideo');
    if (d.play === false) cmd('pauseVideo');
    if (d.mute === true) cmd('mute');
    if (d.mute === false) cmd('unMute');
  });
  f.addEventListener('load', listen);
  var li = setInterval(function () { if (heard) clearInterval(li); else listen(); }, 500);
  setInterval(function () { if (heard) soon(false); }, 1000);
  document.body.appendChild(f);
})();
</script></body></html>
""".encode("utf-8")
_PAGE_HEADERS = ("Content-Type: text/html; charset=utf-8\r\nCache-Control: no-store\r\n"
                 "X-Content-Type-Options: nosniff\r\n"
                 "Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; "
                 "style-src 'unsafe-inline'; frame-src " + EMBED)


def is_youtube_pkg(pkg: str | None) -> bool:
    p = (pkg or "").strip().lower()
    return p in _YT_PKGS or (".youtube." in p and "smarttube" not in p)


def _ok_id(vid) -> bool:
    return isinstance(vid, str) and _YT_ID.fullmatch(vid) is not None


def video_id_of(state) -> str | None:
    """11-char id: the YouTube link's while it is this TV's and playing, else the TV's own media session."""
    if getattr(state, "yt_live", False):          # yt_live is False for a link that belongs to another TV
        vid = (getattr(state, "yt", None) or {}).get("video_id")
        if _ok_id(vid):
            return vid
    try:
        st = state.status
    except Exception:
        st = {}
    if isinstance(st, dict):
        cid = st.get("content_id") or ""
        if _ok_id(cid):
            return cid
        m = re.search(r"(?:v=|youtu\.be/|embed/|shorts/)([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])", str(cid))
        if m:
            return m.group(1)
    return None


def _num(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) != float("inf") else None


def elapsed_of(state) -> float | None:
    """The TV's position in seconds, or None when it does not say."""
    if getattr(state, "yt_live", False):
        y = state.yt
        el = _num(y.get("elapsed"))
        if el is None:
            return None
        if y.get("state") == "PLAYING":
            el += max(0.0, time.monotonic() - (_num(y.get("at")) or time.monotonic()))
        du = _num(y.get("duration"))
        return max(0.0, min(el, du) if du else el)
    try:
        st = state.status
    except Exception:
        return None
    el = _num(st.get("elapsed")) if isinstance(st, dict) else None
    return None if el is None else max(0.0, el)


def playing_of(state) -> bool:
    if getattr(state, "yt_live", False):
        return state.yt.get("state") == "PLAYING"
    try:
        st = state.status
    except Exception:
        return True
    if isinstance(st, dict):
        return st.get("state") == "PLAYING"
    return True


def page_url(vid: str, start, playing: bool, *, mute: bool = True, n: int = 0) -> str:
    """Our page for one video. Only a checked id and whole numbers go into it."""
    if not _ok_id(vid):
        raise ValueError("not a YouTube video id")
    t = max(0, int(_num(start) or 0))
    return f"{PAGE}?v={vid}&t={t}&p={1 if playing else 0}&m={1 if mute else 0}&n={int(n)}"


def allow_nav(url: str) -> bool:
    """The pane's page itself: ours, or blank. Never a site."""
    u = url or ""
    return u.startswith(PAGE + "?") or u == "about:blank"


def allow_frame(url: str) -> bool:
    """A frame in our page: the youtube-nocookie.com player of one video, nothing else."""
    return _FRAME.fullmatch(url or "") is not None


def serve(url: str, method: str):
    """Our page from memory; anything else under ORIGIN does not exist. None: not ours (the network's)."""
    u = url or ""
    if not (u == ORIGIN or u.startswith(ORIGIN + "/")):
        return None
    if u.startswith(PAGE + "?") and (method or "GET").upper() == "GET":
        return 200, "OK", _PAGE_HEADERS, PAGE_HTML
    return 404, "Not Found", "Content-Type: text/plain", b""


class Follow:
    """Whether the page must seek, from what the TV says and what the page says. No reloads here.

    The TV's position is noisy: it jitters, now and then it is 0 or missing, and after the PC
    slept both clocks are stale. So a jump counts only when the page's own position is fresh
    and the TV has said the same thing twice."""

    def __init__(self):
        self.page_t = self.page_at = None
        self.page_playing = False
        self.cand = None                          # (pos, at, playing): a jump seen once
        self.same = None                          # (pos, since): the TV's position has not moved since
        self.target = None                        # (pos, at): a seek sent, not judged yet
        self.misses = 0                           # seeks that did not take, in a row
        self.off = False                          # seeking does not work here (a live stream): stop

    def page(self, t, state, now: float):
        """The page's report."""
        t = _num(t)
        if t is None:
            return
        self.page_t, self.page_at, self.page_playing = t, now, state == ST_PLAYING
        if self.target and now - self.target[1] >= SETTLE and state in (ST_PLAYING, ST_PAUSED):
            pos, at = self.target
            self.target = None
            if pos - 3.0 <= t <= pos + (now - at) + 3.0:
                self.misses = 0
            else:
                self.misses += 1
                self.off = self.misses >= 2

    def page_pos(self, now: float) -> float | None:
        if self.page_t is None or not 0 <= now - self.page_at <= FRESH:
            return None
        return self.page_t + (now - self.page_at if self.page_playing else 0.0)

    def tv(self, pos, playing: bool, now: float) -> float | None:
        """The TV's report. Returns where the page must seek, or None."""
        pos = _num(pos)
        if pos is None:
            self.cand = None
            return None
        if self.same is None or abs(pos - self.same[0]) > 0.01:
            self.same = (pos, now)
        stuck = playing and now - self.same[1] >= STUCK
        here = self.page_pos(now)
        if self.target and now - self.target[1] > LOAD_TIMEOUT:
            self.target = None                    # the page never said how that seek went
        if self.off or self.target or here is None or stuck:
            self.cand = None
            return None
        if abs(pos - here) < SEEK_SLACK:
            self.cand = None
            return None
        c = self.cand
        if c is None or now - c[1] > CONFIRM_MAX:
            self.cand = (pos, now, playing)
            return None
        dt = now - c[1]
        if dt < CONFIRM_MIN:
            return None                           # the same moment told twice proves nothing
        moving = playing and c[2]
        expect = c[0] + (dt if moving else 0.0)
        if abs(pos - expect) >= SEEK_SLACK or (moving and pos - c[0] < 0.25 * dt):
            self.cand = (pos, now, playing)       # another story: wait for it to be told twice
            return None
        self.cand = None
        self.target = (pos, now)
        return pos


def _data_folder() -> str:
    import fling_platform as P
    base = P.PROFILE or os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Fling")
    path = os.path.join(base, "live-youtube-web")
    os.makedirs(path, exist_ok=True)
    return path


def _ui_lang() -> str:
    """WebView2 UI language: FlingPort's LANG, not a hard-coded locale."""
    for name in ("fling_app", "__main__"):
        lang = getattr(sys.modules.get(name), "LANG", None)
        if isinstance(lang, str) and lang:
            return lang
    return "en"


def with_env(done):
    """done(env, error). One WebView2 environment for LIVE YouTube companions, apart from the widgets'."""
    global _ENV, _ENV_ERR
    import fling_platform as P
    if not P.IS_WIN:
        done(None, RuntimeError("YouTube companion needs Windows WebView2"))
        return
    if _ENV is not None or _ENV_ERR is not None:
        done(_ENV, _ENV_ERR)
        return
    _ENV_WAIT.append(done)
    if len(_ENV_WAIT) > 1:
        return
    try:
        import fling_webview2 as WV2
        if not (WV2.loader_path() and WV2.version()):
            raise RuntimeError("WebView2 runtime missing")
        WV2.Environment(_data_folder(), _BROWSER_ARGS, _ui_lang(), _env_ready)
    except Exception as e:
        _env_ready(None, e)


def _env_ready(env, error):
    global _ENV, _ENV_ERR
    _ENV, _ENV_ERR = (None if error else env), error
    wait, _ENV_WAIT[:] = list(_ENV_WAIT), []
    for fn in wait:
        fn(_ENV, _ENV_ERR)


class _ViewHost:
    """What one WebView2 view calls. A view that was replaced or closed no longer reaches the pane."""

    def __init__(self, pane):
        self.pane = pane
        self.view = None

    def _mine(self) -> bool:
        return self.pane is not None and self.pane._host is self

    def drop(self):
        self.pane = None
        v, self.view = self.view, None
        if v:
            try:
                v.close()
            except Exception as e:
                print("live youtube close:", e, flush=True)

    def view_ready(self, error):
        if self._mine():
            self.pane._view_ready(error)

    def view_request(self, url, method):
        return serve(url, method)

    def view_navigates(self, url):
        return allow_nav(url)

    def view_frame_navigates(self, url):
        return allow_frame(url)

    def view_message(self, text, source):
        if self._mine():
            self.pane._view_message(text, source)

    def view_loaded(self, ok):
        if self._mine():
            self.pane._view_loaded(ok)

    def view_failed(self, kind):
        if self._mine():
            self.pane._fail(RuntimeError(f"YouTube view failed: {kind}"))

    def view_key(self, vk):
        return False


class LiveYtPane:
    """Native WebView2 child over LIVE's video host. Created lazily; no Qt import at module load.

    on_state(kind): "shown" (the video is on screen), "failed", "cleared". The pane has no timers
    and no threads: it moves on set_video() (LIVE calls it every couple of seconds) and on what
    its view says, and a closed view says nothing."""

    def __init__(self, host_widget, on_state=None):
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QWidget
        self.host = host_widget
        self.on_state = on_state
        self.wrap = QWidget(host_widget)
        self.wrap.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.wrap.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.wrap.hide()
        self._host = None                         # the current view's _ViewHost
        self._closed = False
        self._vid = self._url = None
        self._mute = True
        self._playing = True
        self._ready = False                       # the view exists and took the page's address
        self._shown = False
        self._err = None
        self._hard = False
        self._n = 0                               # which opening of the page: older pages are not heard
        self._nav_at = None
        self._heard_at = None                     # the first word of the player in this page
        self._state = None
        self._page_muted = None
        self._nudged = {}                         # "play" / "mute" → when the page was last told
        self._bad = {}                            # video id → (error, hard, when, failures in a row)
        self.follow = Follow()
        self.loads = 0                            # pages opened (tests)
        self.seeks = 0                            # seeks sent to the page (tests)

    @property
    def view(self):
        return self._host.view if self._host else None

    @property
    def active(self) -> bool:
        """True only when the YouTube video is actually on screen."""
        return bool(self._vid) and self._shown and self._ready and self.view is not None and self._err is None

    @property
    def loading(self) -> bool:
        return bool(self._vid) and not self._shown and self._err is None

    @property
    def failed(self) -> bool:
        return self._err is not None

    def set_video(self, vid: str, start, playing: bool, *, mute: bool = True):
        """What the TV plays now. Call it as often as the TV's state is read."""
        if self._closed:
            return
        if not _ok_id(vid):
            self.clear()
            return
        now = time.monotonic()
        playing, mute = bool(playing), bool(mute)
        if vid != self._vid or (self._err is not None and self._may_retry(vid, now)):
            self._open(vid, start, playing, mute, now)
            return
        if self._err is not None:
            return
        if mute != self._mute:                    # the user's switch: at once, whatever the page last said
            self._nudged["mute"] = now
            self._post({"mute": mute})
        if playing != self._playing:
            self._nudged["play"] = now
            self._post({"play": playing})
        self._playing, self._mute = playing, mute
        self._check(now)
        if not self._shown:
            return
        self._nudge(now)
        to = self.follow.tv(start, playing, now)
        if to is not None:
            self.seeks += 1
            self._post({"seek": round(to, 2)})
        if not self.wrap.isVisible():
            self.wrap.show()
            self.wrap.raise_()
            self._fit()

    def clear(self):
        """No video: hide the pane and close the page, so that nothing of it plays on."""
        was = bool(self._vid)
        self._vid = self._url = None
        self._err = None
        self._drop_view()
        if was:
            self._notify("cleared")

    def close(self):
        """LIVE is closing: as clear(), and the pane is not to be used again."""
        self.clear()
        self._closed = True
        self.on_state = None
        try:
            self.wrap.deleteLater()
        except RuntimeError:                      # Qt already deleted it with its parent
            pass

    def _may_retry(self, vid, now) -> bool:
        b = self._bad.get(vid)
        return b is None or (not b[1] and now - b[2] >= RETRY_AFTER)

    def _open(self, vid, start, playing, mute, now):
        self._drop_view()
        self._vid, self._playing, self._mute = vid, playing, mute
        self._err = None
        if not self._may_retry(vid, now):         # this video is known not to play here
            self._err, self._hard = self._bad[vid][0], self._bad[vid][1]
            self._notify("failed")
            return
        self._n += 1
        self._url = page_url(vid, start, playing, mute=mute, n=self._n)
        self._nav_at = now
        self.loads += 1
        n = self._n
        with_env(lambda env, error: self._on_env(n, env, error))

    def _drop_view(self):
        """Close the view: the only sure way that the page's sound stops."""
        self._shown = self._ready = False
        self._heard_at = self._state = self._page_muted = None
        self._nudged = {}
        self.follow = Follow()
        try:
            self.wrap.hide()
        except RuntimeError:
            pass
        h, self._host = self._host, None
        if h:
            h.drop()

    def _notify(self, kind: str):
        if self.on_state:
            try:
                self.on_state(kind)
            except Exception as e:
                print("live youtube state:", e, flush=True)

    def _fail(self, error, hard: bool = False):
        if self._closed or not self._vid:
            return
        tries = (self._bad.get(self._vid) or (0, 0, 0, 0))[3] + 1
        hard = hard or tries >= GIVE_UP
        self._bad[self._vid] = (error, hard, time.monotonic(), tries)
        while len(self._bad) > 64:
            self._bad.pop(next(iter(self._bad)))
        self._err, self._hard = error, hard
        self._drop_view()
        print("live youtube:", error, flush=True)
        self._notify("failed")

    def _on_env(self, n, env, error):
        if self._closed or n != self._n or not self._vid or self._err is not None or self._host is not None:
            return                                # closed, cleared or opened again while the environment came
        if error is not None or env is None:
            self._fail(error or RuntimeError("WebView2 environment missing"))
            return
        h = self._host = _ViewHost(self)
        try:
            import fling_webview2 as WV2
            h.view = WV2.View(env, int(self.wrap.winId()), "live-yt", "void 0", h)
        except Exception as e:
            self._fail(e)

    def _view_ready(self, error):
        if error is not None:
            self._fail(error)
            return
        self._ready = True
        self._fit()
        try:
            self.view.navigate(self._url)
            self.view.show(True)
        except Exception as e:
            self._fail(e)

    def _view_loaded(self, ok):
        if not ok and not self._shown:
            self._fail(RuntimeError("YouTube page failed to load"))

    def _view_message(self, text, source):
        """The page's report: {"fp":"live-yt","n":…,"v":…,"error":…,"state":…,"t":…,"muted":…}."""
        if not (source or "").startswith(PAGE + "?") or not self._vid or self._err is not None:
            return
        try:
            d = json.loads(text)
        except (TypeError, ValueError):
            return
        if not isinstance(d, dict) or d.get("fp") != "live-yt" or d.get("v") != self._vid \
                or str(d.get("n")) != str(self._n):
            return
        now = time.monotonic()
        code = d.get("error")
        if code:
            self._fail(RuntimeError(f"YouTube embed error {code if isinstance(code, int) else '?'}"), hard=True)
            return
        st = d.get("state")
        self._state = st if isinstance(st, int) and not isinstance(st, bool) else None
        self._page_muted = d.get("muted") if isinstance(d.get("muted"), bool) else None
        if self._heard_at is None:
            self._heard_at = now
        self.follow.page(d.get("t"), self._state, now)
        self._check(now)
        if self._shown:
            self._nudge(now)

    def _check(self, now):
        """Show the pane once the player has the video; give up when it never comes."""
        if self._shown or self._err is not None or not self._vid:
            return
        got = self._state in (ST_ENDED, ST_PLAYING, ST_PAUSED, ST_BUFFERING, ST_CUED) or (
            self._state == ST_UNSTARTED and self._heard_at is not None and now - self._heard_at >= 2.0)
        if got and self._ready and self.view is not None:
            self._shown = True
            self._bad.pop(self._vid, None)
            self.wrap.show()
            self.wrap.raise_()
            self._fit()
            self.view.show(True)
            self._notify("shown")
        elif self._nav_at is not None and now - self._nav_at >= LOAD_TIMEOUT:
            self._fail(RuntimeError("YouTube video did not start"))

    def _nudge(self, now):
        """Keep the page's play / pause and mute as wanted (a lost message, a click in the page)."""
        if self._page_muted is not None and self._page_muted != self._mute and self._due("mute", now):
            self._post({"mute": self._mute})
        st = self._state
        if self._playing and st in (ST_PAUSED, ST_CUED, ST_UNSTARTED) and self._due("play", now):
            self._post({"play": True})
        elif not self._playing and st in (ST_PLAYING, ST_BUFFERING) and self._due("play", now):
            self._post({"play": False})

    def _due(self, what, now) -> bool:
        last = self._nudged.get(what)
        if last is not None and 0 <= now - last < NUDGE:
            return False
        self._nudged[what] = now
        return True

    def _post(self, d: dict):
        v = self.view
        if v is None or not self._ready:
            return
        try:
            v.post(json.dumps({"fp": "live-yt", **d}))
        except Exception as e:
            print("live youtube post:", e, flush=True)

    def _fit(self):
        r = self.host.rect()
        self.wrap.setGeometry(r)
        v = self.view
        if v is not None and self._ready:
            dpr = float(self.wrap.devicePixelRatioF() or 1.0)
            v.place(max(1, int(r.width() * dpr)), max(1, int(r.height() * dpr)), dpr)
            v.moved()
