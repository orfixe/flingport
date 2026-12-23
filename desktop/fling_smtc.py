# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""What plays on the TV in Windows' own media controls (the box over the volume slider, the lock
screen), with pause, previous and next going to the TV.

Off until switched on in Settings → Casting: Windows gives the keyboard's media keys to the program
that started playing last, so with this on they go to the TV while it plays, and back to the
computer's player afterwards.

Windows' part (Session) is WinRT called through ctypes: SystemMediaTransportControls of a hidden
window, on a thread of its own. The interface numbers are Windows' ABI (windows.media.h): they never
change. Anything that fails there leaves FlingPort as it is without this."""
from __future__ import annotations

import queue
import sys
import threading
import time

IS_WIN = sys.platform == "win32"
SETTING = "media_overlay"               # fling.json
BUTTONS = {0: "play", 1: "pause", 2: "stop", 6: "next", 7: "prev"}
SAME_KEY = 0.4                          # s: one press that came both ways (TvHotkeys and Windows)

PHRASES = [
    ("Показывать ТВ среди медиа Windows", "Show the TV in Windows media controls"),
    ("Рядом с громкостью Windows видно, что играет на ТВ. Пока оно играет, медиаклавиши управляют ТВ.",
     "What plays on the TV is shown next to the Windows volume. While it plays, the media keys control the TV."),
]


def bind(mod) -> None:
    have = {ru for ru, _ in mod.EN_PHRASES}
    mod.EN_PHRASES.extend(p for p in PHRASES if p[0] not in have)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


# ---------------------------------------------------------------- what to show, what a button does

def queue_runs(state) -> bool:
    """FlingPort's own queue plays: previous and next are its files."""
    m = state.media
    return m.count > 1 and m.phase in ("playing", "showing", "loading")


def playing_now(state) -> bool:
    m = state.media
    return not m.slide_paused if m.slideshow else state.is_playing


def describe(F, state) -> dict | None:
    """What Windows shows now; None: nothing plays, or it is switched off."""
    if not state.conf.get(SETTING) or state.panel != "casting":
        return None
    st = state.status or {}
    title, text, _pic = F.track_notice(st, state.tv_app, F.TA.clean_name((state.device or {}).get("name") or ""))
    skip = queue_runs(state) or state.yt_live or state.remote_ready
    return {"title": title or F.tr("Сейчас на ТВ"), "text": text, "image": F.cover_url(st) or "",
            "playing": playing_now(state), "skip": bool(skip)}


def press(F, state, button: str) -> None:
    """A button of Windows' controls, on the Qt thread."""
    if button in ("play", "pause"):
        if state.panel == "casting" and playing_now(state) == (button == "pause"):
            state.toggle_play()
    elif button == "stop":
        state.stop()
    elif queue_runs(state):
        state.media.next() if button == "next" else state.media.prev()
    elif state.yt_live:
        state.yt_next() if button == "next" else state.yt_prev()
    elif state.remote_ready:
        state.tv_key(F.R.K[button])


class Overlay:
    """Keeps Windows' controls in step with the TV. Nothing is started while the setting is off."""

    def __init__(self, F, state, session=None):
        self.F, self.state, self.make = F, state, session or Session
        self.session, self.shown, self.failed = None, None, False
        state.changed.connect(self.sync)
        self.sync()

    def sync(self):
        if self.failed:
            return
        now = describe(self.F, self.state)
        if now == self.shown:
            return
        if self.session is None:
            if now is None:
                return
            self.session = self.make(self._button)
        if self.session.dead:
            self.failed = True
            return
        self.shown = now
        self.session.show(now)

    def _button(self, name):                     # a thread of Windows'
        self.state.bridge.call.emit(lambda: self.press(name))

    def press(self, name):
        if not self.state.conf.get("tv_media_keys"):
            press(self.F, self.state, name)
            return
        # "Media keys control the TV" takes the same keys by itself (TvHotkeys). Should Windows hand one
        # press to both, it counts once: wait a moment for the other
        at = time.monotonic()

        def once():
            action = "play_pause" if name in ("play", "pause") else name
            rx = getattr(self.state, "rx", None)
            last = getattr(rx, "hotkey_at", None)
            if last is None or last[0] != action or abs(last[1] - at) > SAME_KEY:
                press(self.F, self.state, name)
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(150, once)

    def close(self):
        if self.session is not None:
            self.session.close()


def attach(F, state):
    """Called once by the tray."""
    return Overlay(F, state) if IS_WIN else None


# ---------------------------------------------------------------- Windows

if IS_WIN:
    import ctypes
    import uuid
    from ctypes import wintypes as W

    HR, PTR = ctypes.c_long, ctypes.c_void_p
    CONTROLS = "99fa3ff4-1742-42a6-902e-087d41f965ec"            # ISystemMediaTransportControls
    INTEROP = "ddb0472d-c911-4a1f-86d9-dc3d71a95f5a"             # ISystemMediaTransportControlsInterop
    REFERENCE = "857309dc-3fbf-4e7d-986f-ef3b1a07a964"           # IRandomAccessStreamReferenceStatics
    URI = "44a9796f-723e-4fdf-a218-033e75b0c084"                 # IUriRuntimeClassFactory
    HANDLER = "0557e996-7b23-5bae-aa81-ea0d671143a4"             # TypedEventHandler<controls, button args>
    ANSWERS = tuple(uuid.UUID(x).bytes_le for x in (
        HANDLER, "00000000-0000-0000-c000-000000000046",         # IUnknown
        "94ea2b94-e9cc-49e0-c0ff-ee64ca8f5b90"))                 # IAgileObject: called from any thread
    WM_APP, WM_QUIT = 0x8000, 0x0012
    PLAYING, PAUSED, CLOSED = 3, 4, 0
    VIDEO = 2

    def _guid(text):
        return (ctypes.c_ubyte * 16)(*uuid.UUID(text).bytes_le)

    def _call(obj, index, *args, types=()):
        """Method `index` of a COM object's table."""
        table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(PTR))).contents
        hr = ctypes.WINFUNCTYPE(HR, PTR, *types)(table[index])(obj, *args)
        if hr < 0:
            raise OSError(f"media controls: method {index} gave {hr & 0xFFFFFFFF:#010x}")

    def _get(obj, index, *args, types=()):
        """The same for a method whose last argument is where the object goes."""
        out = PTR()
        _call(obj, index, *args, ctypes.byref(out), types=(*types, ctypes.POINTER(PTR)))
        if not out.value:
            raise OSError(f"media controls: method {index} gave nothing")
        return out

    def _release(obj):
        if obj is not None and obj.value:
            table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(PTR))).contents
            ctypes.WINFUNCTYPE(ctypes.c_ulong, PTR)(table[2])(obj)

    class _Text:
        """A WinRT string for as long as the `with` lasts."""
        dll = None

        def __init__(self, text):
            # what plays can hold half of an emoji or a zero: Windows' strings can't
            self.text = (text or "").replace("\0", "").encode("utf-16-le", "replace").decode("utf-16-le")

        def __enter__(self):
            self.h = PTR()
            n = len(self.text.encode("utf-16-le")) // 2
            if self.dll.WindowsCreateString(self.text, n, ctypes.byref(self.h)) < 0:
                raise OSError("media controls: no string")
            return self.h

        def __exit__(self, *_):
            self.dll.WindowsDeleteString(self.h)

    class _Handler:
        """The object Windows calls for a pressed button (a WinRT delegate). It lives as long as the
        Session does, so its reference count is only told, never acted on."""
        QI = ctypes.WINFUNCTYPE(HR, PTR, PTR, ctypes.POINTER(PTR))
        REF = ctypes.WINFUNCTYPE(ctypes.c_ulong, PTR)
        INVOKE = ctypes.WINFUNCTYPE(HR, PTR, PTR, PTR)

        def __init__(self, pressed):
            def ask(this, iid, out):
                if ctypes.string_at(iid, 16) in ANSWERS:
                    out[0] = this
                    return 0
                out[0] = None
                return -2147467262                              # E_NOINTERFACE

            def invoke(this, sender, args):
                try:
                    n = ctypes.c_int(-1)
                    _call(PTR(args), 6, ctypes.byref(n), types=(ctypes.POINTER(ctypes.c_int),))
                    if n.value in BUTTONS:
                        pressed(BUTTONS[n.value])
                except Exception as e:
                    print("media controls:", e, flush=True)
                return 0
            self._keep = (self.QI(ask), self.REF(lambda this: 2), self.REF(lambda this: 1), self.INVOKE(invoke))
            self._table = (PTR * 4)(*(ctypes.cast(f, PTR) for f in self._keep))
            self._obj = PTR(ctypes.addressof(self._table))
            self.ptr = PTR(ctypes.addressof(self._obj))

    class Session:
        """FlingPort's place in Windows' media controls."""

        def __init__(self, pressed):
            self.dead = False                                    # it did not work here: not tried again
            self._jobs, self._tid = queue.SimpleQueue(), None
            self._handler = _Handler(pressed)
            self._ready = threading.Event()
            self._thread = threading.Thread(target=self._run, daemon=True, name="fling-media-controls")
            self._thread.start()

        def show(self, what: dict | None):
            """What plays (describe), or None: FlingPort leaves the controls."""
            self._post(lambda: self._show(what))

        def close(self, wait: float = 2.0):
            self._post(None)
            self._thread.join(wait)

        def _post(self, job):
            self._jobs.put(job)
            if self._ready.wait(5) and self._tid:
                ctypes.windll.user32.PostThreadMessageW(self._tid, WM_APP, 0, 0)

        def _run(self):
            window = None
            token = None
            self._mtc = self._updater = self._video = None
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            combase = ctypes.WinDLL("combase")
            try:
                combase.RoGetActivationFactory.argtypes = [PTR, PTR, ctypes.POINTER(PTR)]
                combase.WindowsCreateString.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.POINTER(PTR)]
                combase.WindowsDeleteString.argtypes = [PTR]
                for f in (combase.RoInitialize, combase.RoGetActivationFactory, combase.WindowsCreateString):
                    f.restype = HR
                _Text.dll = self._combase = combase
                combase.RoInitialize(1)                          # multithreaded
                user32.CreateWindowExW.restype = W.HWND
                user32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, *[ctypes.c_int] * 4,
                                                   W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
                user32.DestroyWindow.argtypes = [W.HWND]
                # never shown: Windows ties the controls to a window, and the panel's own may be made anew
                window = user32.CreateWindowExW(0x80, "STATIC", "FlingPort", 0x80000000, 0, 0, 0, 0, None, None, None, None)
                if not window:
                    raise ctypes.WinError(ctypes.get_last_error())
                interop = self._factory("Windows.Media.SystemMediaTransportControls", INTEROP)
                try:
                    self._mtc = _get(interop, 6, window, _guid(CONTROLS), types=(W.HWND, PTR))
                finally:
                    _release(interop)
                self._flag(11, False)                            # nothing to show yet
                self._updater = _get(self._mtc, 8)
                _call(self._updater, 7, VIDEO, types=(ctypes.c_int,))
                self._video = _get(self._updater, 13)
                token = ctypes.c_int64()
                _call(self._mtc, 32, self._handler.ptr, ctypes.byref(token), types=(PTR, ctypes.POINTER(ctypes.c_int64)))
                for i in (13, 15, 17):                           # play, stop, pause
                    self._flag(i, True)
                msg = W.MSG()
                user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)       # the thread has its queue now
                self._tid = ctypes.windll.kernel32.GetCurrentThreadId()
                self._ready.set()
                self._loop(user32, msg)
            except Exception as e:
                self.dead = True
                print("media controls: not available:", e, flush=True)
            finally:
                self._tid = None
                self._ready.set()
                try:
                    if self._mtc is not None:
                        if token is not None and token.value:
                            _call(self._mtc, 33, token.value, types=(ctypes.c_int64,))
                        self._leave()
                except Exception:
                    pass
                for o in (self._video, self._updater, self._mtc):
                    _release(o)
                if window:
                    user32.DestroyWindow(window)

        def _loop(self, user32, msg):
            while True:
                while not self._jobs.empty():
                    job = self._jobs.get()
                    if job is None:
                        return
                    try:
                        job()
                    except Exception as e:
                        print("media controls:", e, flush=True)
                if user32.GetMessageW(ctypes.byref(msg), None, 0, 0) <= 0:
                    return
                user32.DispatchMessageW(ctypes.byref(msg))

        def _factory(self, name, iid):
            out = PTR()
            with _Text(name) as h:
                hr = self._combase.RoGetActivationFactory(h, _guid(iid), ctypes.byref(out))
            if hr < 0 or not out.value:
                raise OSError(f"{name}: {hr & 0xFFFFFFFF:#010x}")
            return out

        def _flag(self, index, on):
            _call(self._mtc, index, bool(on), types=(ctypes.c_bool,))

        def _put(self, obj, index, text):
            with _Text(text) as h:
                _call(obj, index, h, types=(PTR,))

        def _cover(self, url):
            """The cover by its address: Windows fetches it itself."""
            ref = uri = None
            try:
                if url.startswith(("http://", "https://")):
                    uris = self._factory("Windows.Foundation.Uri", URI)
                    try:
                        with _Text(url) as h:
                            uri = _get(uris, 6, h, types=(PTR,))
                    finally:
                        _release(uris)
                    refs = self._factory("Windows.Storage.Streams.RandomAccessStreamReference", REFERENCE)
                    try:
                        ref = _get(refs, 7, uri, types=(PTR,))
                    finally:
                        _release(refs)
            except OSError as e:                                 # an odd address: no cover
                print("media controls: cover:", e, flush=True)
            try:
                _call(self._updater, 11, ref, types=(PTR,))
            finally:
                _release(ref)
                _release(uri)

        def _show(self, what):
            if what is None:
                self._leave()
                return
            self._put(self._video, 7, what["title"])
            self._put(self._video, 9, what["text"])
            if what["image"] != getattr(self, "_image", None):
                self._image = what["image"]
                self._cover(what["image"])
            _call(self._updater, 17)
            self._flag(25, what["skip"])
            self._flag(27, what["skip"])
            _call(self._mtc, 7, PLAYING if what["playing"] else PAUSED, types=(ctypes.c_int,))
            self._flag(11, True)

        def _leave(self):
            """Out of the controls: the media keys are the computer's own player's again."""
            _call(self._mtc, 7, CLOSED, types=(ctypes.c_int,))
            self._flag(11, False)
else:
    Session = None
