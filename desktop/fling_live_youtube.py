# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""LIVE companion for official YouTube on the TV.

The TV's YouTube app paints DRM video that scrcpy cannot mirror (black plane). When we know
the video id (YouTube Lounge link, or Cast/content_id), LIVE shows the same video in a
WebView2 embed on the PC. Sound stays on the TV unless the user asks for it on this PC."""
from __future__ import annotations

import os
import re
import sys
import time

_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YT_PKGS = frozenset({
    "com.google.android.youtube.tv",
    "com.google.android.youtube.tvunplugged",
    "com.google.android.youtube.tvmusic",
    "com.google.android.youtube.tvkids",
    "com.google.android.apps.youtube.unplugged",
})

# Chromium flag: unmuted autoplay without a click (WebView2 / Edge docs + MS feedback #1598)
_BROWSER_ARGS = "--autoplay-policy=no-user-gesture-required"

# Reload only when the TV jumped farther than this from the expected playhead.
SEEK_SLACK = 8.0

_ENV = None
_ENV_ERR = None
_ENV_WAIT: list = []


def is_youtube_pkg(pkg: str | None) -> bool:
    p = (pkg or "").strip().lower()
    return p in _YT_PKGS or (".youtube." in p and "smarttube" not in p)


def video_id_of(state) -> str | None:
    """11-char id from Lounge first, then panel status / Cast content_id."""
    y = getattr(state, "yt", None) or {}
    vid = y.get("video_id")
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
        m = re.search(r"(?:v=|youtu\.be/|embed/|shorts/)([A-Za-z0-9_-]{11})", str(cid))
        if m:
            return m.group(1)
    return None


def elapsed_of(state) -> float:
    if getattr(state, "yt_live", False):
        y = state.yt
        el = float(y.get("elapsed") or 0)
        if y.get("state") == "PLAYING":
            el += max(0.0, time.monotonic() - float(y.get("at") or time.monotonic()))
        du = y.get("duration")
        return min(el, float(du)) if du else el
    try:
        st = state.status
    except Exception:
        return 0.0
    if isinstance(st, dict) and st.get("elapsed") is not None:
        return float(st["elapsed"] or 0)
    return 0.0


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


def embed_url(vid: str, start: float, playing: bool, *, mute: bool = False) -> str:
    """YouTube nocookie embed. mute=False needs WebView2 --autoplay-policy=no-user-gesture-required."""
    t = max(0, int(start))
    q = (f"autoplay={'1' if playing else '0'}&mute={'1' if mute else '0'}&controls=1&rel=0"
         f"&modestbranding=1&playsinline=1&fs=0&start={t}")
    return f"https://www.youtube-nocookie.com/embed/{vid}?{q}"


def expected_pos(load_start: float, load_at: float, playing: bool, now: float) -> float:
    """Where the embed should be if it kept playing from the last load."""
    if not playing:
        return float(load_start)
    return float(load_start) + max(0.0, now - float(load_at))


def needs_reload(vid: str, start: float, playing: bool, mute: bool, *,
                 prev_vid, prev_playing, prev_mute, load_start, load_at, shown: bool,
                 failed: bool, now: float, slack: float = SEEK_SLACK) -> bool:
    """True when the embed must be opened again: new video, mute/play change, or a real seek."""
    if failed or vid != prev_vid or mute != prev_mute or playing != prev_playing:
        return True
    if load_start is None:
        return True
    if not shown or load_at is None:
        # Same video is still opening: keep that load unless the TV seeked far from the start.
        return abs(float(start) - float(load_start)) >= slack
    return abs(float(start) - expected_pos(load_start, load_at, playing, now)) >= slack


def _ok_id(vid) -> bool:
    return bool(vid) and bool(_YT_ID.match(str(vid)))


def _data_folder() -> str:
    import fling_platform as P
    base = P.PROFILE or os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Fling")
    path = os.path.join(base, "live-youtube-web")
    os.makedirs(path, exist_ok=True)
    return path


def _ui_lang() -> str:
    """WebView2 UI language: FlingPort's LANG, not a hard-coded locale."""
    app = sys.modules.get("fling_app")
    lang = getattr(app, "LANG", None) if app is not None else None
    return lang if lang else "en"


def with_env(done):
    """done(env, error). One WebView2 environment for LIVE YouTube companions."""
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


def allow_nav(url: str) -> bool:
    u = (url or "").lower()
    return (u.startswith("https://www.youtube-nocookie.com/")
            or u.startswith("https://www.youtube.com/")
            or u.startswith("https://youtube.com/")
            or u.startswith("about:")
            or u.startswith("data:"))


class LiveYtPane:
    """Native WebView2 child over LIVE's video host. Created lazily; no Qt import at module load."""

    def __init__(self, host_widget, on_state=None):
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QWidget
        self.host = host_widget
        self.on_state = on_state
        self.wrap = QWidget(host_widget)
        self.wrap.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.wrap.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.wrap.hide()
        self.view = None
        self._vid = self._url = None
        self._mute = False
        self._playing = True
        self._ready = False
        self._shown = False
        self._pending = None
        self._err = None
        self._load_start = None
        self._load_at = None
        self.loads = 0                            # navigations of a video URL (tests)

    @property
    def active(self) -> bool:
        """True only when the YouTube page is actually on screen."""
        return bool(self._vid) and self._shown and self._ready and self.view is not None and self._err is None

    @property
    def loading(self) -> bool:
        return bool(self._vid) and not self._shown and self._err is None

    @property
    def failed(self) -> bool:
        return self._err is not None and not self.active

    def set_video(self, vid: str, start: float, playing: bool, *, mute: bool = False):
        now = time.monotonic()
        url = embed_url(vid, start, playing, mute=mute)
        reload = needs_reload(
            vid, start, playing, mute,
            prev_vid=self._vid, prev_playing=self._playing, prev_mute=self._mute,
            load_start=self._load_start, load_at=self._load_at,
            shown=self._shown, failed=self._err is not None, now=now)
        self._vid, self._mute, self._playing = vid, mute, playing
        self._pending = (vid, start, playing, mute)
        if not reload:
            if self._shown:
                self.wrap.show()
                self.wrap.raise_()
                self._fit()
            return
        self._url = url
        self._load_start = float(start)
        self._load_at = None
        self._shown = False
        self._err = None
        self.wrap.hide()
        if self.view and self._ready:
            self._navigate(url)
            return
        with_env(self._on_env)

    def clear(self):
        was = self._shown or bool(self._vid)
        self._vid = self._url = self._pending = None
        self._shown = False
        self._load_start = self._load_at = None
        self.wrap.hide()
        self._silence()
        if was:
            self._notify("cleared")

    def close(self):
        self.clear()
        v, self.view = self.view, None
        self._ready = False
        if v:
            try:
                v.close()
            except Exception:
                pass

    def _silence(self):
        """Stop the embed: hide it and leave the YouTube page so its sound cannot continue."""
        if not self.view:
            return
        try:
            if self._ready:
                self.view.navigate("about:blank")
        except Exception:
            pass
        try:
            self.view.show(False)
        except Exception:
            pass

    def _navigate(self, url: str):
        self.loads += 1
        self.view.navigate(url)
        self.view.show(True)

    def _notify(self, kind: str):
        if self.on_state:
            try:
                self.on_state(kind)
            except Exception as e:
                print("live youtube state:", e, flush=True)

    def _fail(self, error):
        self._err = error
        self._shown = False
        self.wrap.hide()
        self._silence()
        print("live youtube:", error, flush=True)
        self._notify("failed")

    def _on_env(self, env, error):
        if error is not None or env is None:
            self._fail(error or RuntimeError("WebView2 environment missing"))
            return
        if self.view is not None:
            if self._pending:
                v, s, p, m = self._pending
                self.set_video(v, s, p, mute=m)
            return
        try:
            import fling_webview2 as WV2
            self.view = WV2.View(env, int(self.wrap.winId()), "live-yt",
                                "chrome.webview.postMessage=chrome.webview.postMessage", self)
        except Exception as e:
            self._fail(e)

    def view_ready(self, error):
        if error is not None:
            self._fail(error)
            return
        self._ready = True
        self._fit()
        if self._url:
            self._navigate(self._url)

    def view_request(self, url, method):
        return None

    def view_navigates(self, url):
        return allow_nav(url)

    def view_message(self, text, source):
        pass

    def view_loaded(self, ok):
        if not self._vid:
            return
        if not ok:
            self._fail(RuntimeError("YouTube page failed to load"))
            return
        self._shown = True
        self._err = None
        self._load_at = time.monotonic()
        if self._pending:
            self._load_start = float(self._pending[1])
        self.wrap.show()
        self.wrap.raise_()
        self._fit()
        if self.view:
            self.view.show(True)
        self._notify("shown")

    def view_failed(self, kind):
        self._fail(RuntimeError(f"YouTube view failed: {kind}"))

    def view_key(self, vk):
        return False

    def _fit(self):
        r = self.host.rect()
        self.wrap.setGeometry(r)
        if self.view and self._ready:
            dpr = float(self.wrap.devicePixelRatioF() or 1.0)
            self.view.place(max(1, int(r.width() * dpr)), max(1, int(r.height() * dpr)), dpr)
            self.view.moved()
