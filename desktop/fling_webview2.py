# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Windows' own web view (the Microsoft Edge WebView2 runtime) for widgets, over ctypes.

Only what fling_widgetui needs: one environment per process and a View per widget, each in an
in-private profile of its own. No .NET and no extra Python package: the one added file is
Microsoft's WebView2Loader.dll (windows/webview2-loader.ps1 fetches it, pinned by SHA-256).

Everything runs on the Qt thread: WebView2 is single-threaded COM, and its callbacks come
through that thread's message loop. The method numbers below are places in the COM tables of
WebView2.h; a published interface never changes, so they hold for every runtime."""
from __future__ import annotations

import ctypes
import os
import sys
import uuid
from ctypes import byref, c_double, c_int, c_int64, c_long, c_ulong, c_void_p, c_wchar_p, wintypes

S_OK, E_NOINTERFACE, E_POINTER = 0, -2147467262, -2147467261
HR_INVALID_STATE = 0x8007139F                  # the data folder is in use with other settings
FAIL_BROWSER, FAIL_RENDERER, FAIL_HUNG = 0, 1, 2     # ProcessFailedKind
PERMISSION_DENY = 2
SOURCES_ALL = 0xFFFFFFFF

# interface → (IID, {method: place in the table})
_I = {
    "Environment": ("ee0eb9df-6f12-46ce-b53f-3f47b9c928e0", {                          # Environment10
        "CreateWebResourceResponse": 4, "CreateOptions": 20, "CreateController": 21}),
    "Options": ("12aae616-8ccb-44ec-bcb3-eb1831881635", {"put_ProfileName": 4, "put_InPrivate": 6}),
    "Controller": ("97d418d5-a426-4e49-a151-e1a10f327d9e", {                           # Controller4
        "put_IsVisible": 4, "put_Bounds": 6, "MoveFocus": 12, "add_AcceleratorKeyPressed": 19,
        "NotifyMoved": 23, "Close": 24, "get_CoreWebView2": 25, "put_Background": 27,
        "put_Scale": 29, "put_DetectScale": 31, "put_AllowDrop": 37}),
    "Core": ("76eceacb-0462-4d94-ac83-423a6793775e", {
        "get_Settings": 3, "Navigate": 5, "add_NavigationStarting": 7, "add_NavigationCompleted": 15,
        "add_FrameNavigationStarting": 17, "add_PermissionRequested": 23, "add_ProcessFailed": 25,
        "AddScript": 27, "ExecuteScript": 29, "PostJson": 32, "add_WebMessageReceived": 34,
        "add_NewWindowRequested": 44, "add_WebResourceRequested": 55}),
    "Core4": ("20d02d59-6df2-42dc-bd06-f98a694b1302", {"add_DownloadStarting": 75}),
    "Core18": ("7a626017-28be-49b2-b865-3ba2b3522d90", {"add_LaunchingExternalUriScheme": 117}),
    "Core22": ("db75dfc7-a857-4632-a398-6969dde26c0a", {"AddFilter": 123}),
    "Settings": ("11cb3acd-9bc8-43b8-83bf-f40753714f87", {                             # Settings6
        "ScriptDialogs": 8, "StatusBar": 10, "DevTools": 12, "ContextMenus": 14, "HostObjects": 16,
        "ZoomControl": 18, "ErrorPage": 20, "BrowserKeys": 24, "PasswordSave": 26, "Autofill": 28,
        "PinchZoom": 30, "Swipe": 32}),
    "NavArgs": (None, {"get_Uri": 3, "put_Cancel": 8}),
    "DoneArgs": (None, {"get_IsSuccess": 3}),
    "WindowArgs": (None, {"put_Handled": 6}),
    "PermissionArgs": (None, {"put_State": 7}),
    "ResourceArgs": (None, {"get_Request": 3, "put_Response": 5}),
    "Request": (None, {"get_Uri": 3, "get_Method": 5}),
    "MessageArgs": (None, {"get_Source": 3, "get_Json": 4}),
    "FailArgs": (None, {"get_Kind": 3}),
    "DownloadArgs": (None, {"put_Cancel": 5, "put_Handled": 9}),
    "SchemeArgs": (None, {"put_Cancel": 7}),
    "KeyArgs": (None, {"get_Kind": 3, "get_Key": 4, "put_Handled": 8}),
}
_HANDLERS = {
    "EnvironmentDone": "4e8a3389-c9d8-4bd2-b6b5-124fee6cc14d",
    "ControllerDone": "6c4819f3-c9b7-4260-8127-c9f5bde7f68c",
    "ScriptAdded": "b99369f3-9b11-47b5-bc6f-8e7895fcea17",
    "ScriptDone": "49511172-cc67-4bca-9923-137112f4c4cc",
    "NavigationStarting": "9adbe429-f36d-432b-9ddc-f8881fbd76e3",
    "FrameNavigationStarting": "9adbe429-f36d-432b-9ddc-f8881fbd76e3",
    "NavigationCompleted": "d33a35bf-1c49-4f98-93ab-006e0533fe1c",
    "PermissionRequested": "15e1c6a3-c72a-4df3-91d7-d097fbec6bfd",
    "ProcessFailed": "79e0aea4-990b-42d9-aa1d-0fcc2e5bc7f1",
    "WebMessageReceived": "57213f19-00e6-49fa-8e07-898ea01ecbd2",
    "NewWindowRequested": "d4c185fe-c81c-4989-97af-2d3fa7ab5651",
    "WebResourceRequested": "ab00b74c-15f1-4646-80e8-e76341d25d71",
    "DownloadStarting": "efedc989-c396-41ca-83f7-07f845a55724",
    "LaunchingExternalUriScheme": "74f712e0-8165-43a9-a13f-0cce597e75df",
    "AcceleratorKeyPressed": "b29c7e28-fa79-41a8-8e44-65811c76dcb2",
}
_IUNKNOWN = "00000000-0000-0000-c000-000000000046"
_OPTIONS_IID = "2fde08a8-1e9a-4766-8c05-95a9ceb9d1c5"


class WebViewError(Exception):
    def __init__(self, what: str, hr: int):
        super().__init__(f"{what}: 0x{hr & 0xFFFFFFFF:08X}")
        self.hr = hr & 0xFFFFFFFF


def _guid(s: str) -> bytes:
    return uuid.UUID(s).bytes_le


def _check(what: str, hr: int) -> None:
    if hr < 0:
        raise WebViewError(what, hr)


if sys.platform == "win32":
    _ole32, _shlwapi = ctypes.windll.ole32, ctypes.windll.shlwapi
    _ole32.CoTaskMemAlloc.restype = c_void_p
    _ole32.CoTaskMemAlloc.argtypes = [ctypes.c_size_t]
    _ole32.CoTaskMemFree.argtypes = [c_void_p]
    _shlwapi.SHCreateMemStream.restype = c_void_p
    _shlwapi.SHCreateMemStream.argtypes = [ctypes.c_char_p, wintypes.UINT]
    _FN = ctypes.WINFUNCTYPE
else:
    _FN = ctypes.CFUNCTYPE                     # the module imports anywhere; nothing here runs


class Ptr:
    """A COM pointer we hold one reference to (own=False: borrowed for the call)."""

    def __init__(self, raw, kind: str, own: bool = True):
        self.raw, self.kind, self.own = raw, kind, own

    def call(self, n: int, types: tuple, *args) -> int:
        table = ctypes.cast(self.raw, ctypes.POINTER(ctypes.POINTER(c_void_p)))[0]
        return _FN(c_long, c_void_p, *types)(table[n])(self.raw, *args)

    def do(self, name: str, types: tuple = (), *args) -> None:
        _check(f"{self.kind}.{name}", self.call(_I[self.kind][1][name], types, *args))

    def get(self, name: str, kind: str) -> "Ptr":
        out = c_void_p()
        self.do(name, (c_void_p,), byref(out))
        return Ptr(out.value, kind)

    def text(self, name: str) -> str:
        out = c_void_p()
        self.do(name, (c_void_p,), byref(out))
        try:
            return ctypes.wstring_at(out.value) if out.value else ""
        finally:
            _ole32.CoTaskMemFree(out)

    def num(self, name: str) -> int:
        out = c_int()
        self.do(name, (c_void_p,), byref(out))
        return out.value

    def flag(self, name: str, on) -> None:
        self.do(name, (c_int,), int(on))

    def on(self, event: str, fn) -> None:
        token = c_int64()
        h = Handler(event, fn)
        self.do("add_" + event, (c_void_p, c_void_p), h.ptr, byref(token))

    def query(self, kind: str) -> "Ptr | None":
        out = c_void_p()
        hr = self.call(0, (c_void_p, c_void_p), _guid(_I[kind][0]), byref(out))
        return Ptr(out.value, kind) if hr >= 0 and out.value else None

    def addref(self) -> "Ptr":
        self.call(1, ())
        self.own = True
        return self

    def release(self) -> None:
        if self.raw and self.own:
            self.call(2, ())
        self.raw = None


_ALIVE: dict = {}                              # objects WebView2 holds: kept until their last Release


class _Object:
    """A COM object made of Python functions: IUnknown plus `methods` [(function type, fn)]."""

    def __init__(self, iid: str, methods: list):
        self.ids = (_guid(_IUNKNOWN), _guid(iid))
        self.refs = 0
        self.fns = [_FN(c_long, c_void_p, c_void_p, c_void_p)(self._query),
                    _FN(c_ulong, c_void_p)(self._addref), _FN(c_ulong, c_void_p)(self._release)]
        self.fns += [t(f) for t, f in methods]
        self.table = (c_void_p * len(self.fns))(*[ctypes.cast(f, c_void_p) for f in self.fns])
        self.head = c_void_p(ctypes.addressof(self.table))
        self.ptr = c_void_p(ctypes.addressof(self.head))
        _ALIVE[self.ptr.value] = self

    def _query(self, this, iid, out):
        if not out:
            return E_POINTER
        ok = ctypes.string_at(iid, 16) in self.ids
        ctypes.cast(out, ctypes.POINTER(c_void_p))[0] = this if ok else None
        if ok:
            self._addref(this)
        return S_OK if ok else E_NOINTERFACE

    def _addref(self, this):
        self.refs += 1
        return self.refs

    def _release(self, this):
        self.refs -= 1
        if self.refs <= 0:
            # freed a little later: the code running now is this object's own thunk
            _DEAD.append(_ALIVE.pop(self.ptr.value, None))
            del _DEAD[:-64]
        return max(self.refs, 0)


_DEAD: list = []


class Handler(_Object):
    """Invoke(a, b) → fn(a, b): (result, object) when something is done, (sender, args) for events."""

    def __init__(self, kind: str, fn):
        def invoke(this, a, b):
            try:
                fn(a, b)
            except Exception as e:             # never an exception into the browser's message loop
                print(f"webview2 {kind}: {e!r}", flush=True)
            return S_OK
        super().__init__(_HANDLERS[kind], [(_FN(c_long, c_void_p, c_void_p, c_void_p), invoke)])


class _EnvOptions(_Object):
    def __init__(self, args: str, lang: str):
        def text(value):
            def get(this, out):
                raw = (value + "\0").encode("utf-16-le")
                p = _ole32.CoTaskMemAlloc(len(raw))
                ctypes.memmove(p, raw, len(raw))
                ctypes.cast(out, ctypes.POINTER(c_void_p))[0] = p
                return S_OK
            return get

        def no(this, out):
            ctypes.cast(out, ctypes.POINTER(c_int))[0] = 0
            return S_OK
        get_t, put_t = _FN(c_long, c_void_p, c_void_p), _FN(c_long, c_void_p, c_void_p)
        put = (put_t, lambda this, v: S_OK)
        super().__init__(_OPTIONS_IID, [
            (get_t, text(args)), put, (get_t, text(lang)), put, (get_t, text(MIN_VERSION)), put,
            (get_t, no), (_FN(c_long, c_void_p, c_int), lambda this, v: S_OK)])


MIN_VERSION = "114.0.1823.32"                  # Core18 / Core22 and profiles are all there
_LOADER: list = []


def loader_path() -> str | None:
    """WebView2Loader.dll next to the code (a PyInstaller build: in _internal)."""
    here = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
    p = os.path.join(here, "WebView2Loader.dll")
    return p if os.path.isfile(p) else None


def _loader():
    if not _LOADER:
        p = loader_path()
        if sys.platform != "win32" or not p:
            raise WebViewError("WebView2Loader.dll", 0x8007007E - (1 << 32))
        _LOADER.append(ctypes.WinDLL(p))
    return _LOADER[0]


def version() -> str | None:
    """The installed runtime's version, or None."""
    try:
        out = c_void_p()
        hr = _loader().GetAvailableCoreWebView2BrowserVersionString(None, byref(out))
        if hr < 0 or not out.value:
            return None
        try:
            return ctypes.wstring_at(out.value)
        finally:
            _ole32.CoTaskMemFree(out)
    except (OSError, WebViewError):
        return None


class Environment:
    """One per process. `ready(env, error)` runs once it can make views (or not), maybe before __init__ returns."""

    def __init__(self, folder: str, args: str, lang: str, ready):
        self.ptr = None
        self._ready = ready
        os.makedirs(folder, exist_ok=True)
        opts = _EnvOptions(args, lang)
        done = Handler("EnvironmentDone", self._done)
        fn = _loader().CreateCoreWebView2EnvironmentWithOptions
        fn.argtypes, fn.restype = [c_wchar_p, c_wchar_p, c_void_p, c_void_p], c_long
        _check("environment", fn(None, folder, opts.ptr, done.ptr))

    def _done(self, hr, env):
        hr = ctypes.c_long(hr or 0).value
        if hr < 0 or not env:
            self._ready(self, WebViewError("environment", hr))
            return
        self.ptr = Ptr(env, "Environment", own=False).query("Environment")
        self._ready(self, None if self.ptr else WebViewError("environment is too old", E_NOINTERFACE))

    def close(self):
        if self.ptr:
            self.ptr.release()
            self.ptr = None


class _Color(ctypes.Structure):
    _fields_ = [("a", ctypes.c_ubyte), ("r", ctypes.c_ubyte), ("g", ctypes.c_ubyte), ("b", ctypes.c_ubyte)]


def focus_window(hwnd: int) -> None:
    """The keyboard back from a page (a window of the browser's) to our own window, if ours is the active one."""
    if sys.platform == "win32":
        ctypes.windll.user32.SetFocus(wintypes.HWND(hwnd))


def active_window() -> int:
    if sys.platform != "win32":
        return 0
    f = ctypes.windll.user32.GetForegroundWindow
    f.restype = wintypes.HWND
    return f() or 0


class View:
    """One page in the window `hwnd`. `host` answers (all on the Qt thread):
         view_ready(error)            the page can be opened, or why not
         view_request(url, method)    None: let it out to the proxy; (status, reason, headers, bytes)
         view_navigates(url) -> bool  may the page itself go there
         view_frame_navigates(url) -> bool   optional: may a frame in the page open this (without it: none may)
         view_message(json, source)   chrome.webview.postMessage from the page
         view_loaded(ok) · view_failed(kind) · view_key(vk) -> bool (True: not for the page)"""

    def __init__(self, env: Environment, hwnd: int, profile: str, script: str, host):
        self.env, self.host, self.script = env, host, script
        self.ctl = self.core = None
        self.closed = False
        self._size, self._shown, self._scale = (1, 1), True, 1.0
        opts = env.ptr.get("CreateOptions", "Options")
        try:
            opts.do("put_ProfileName", (c_wchar_p,), profile)
            opts.flag("put_InPrivate", True)       # nothing of the page stays on the disk
            h = Handler("ControllerDone", self._made)
            env.ptr.do("CreateController", (c_void_p, c_void_p, c_void_p), hwnd, opts.raw, h.ptr)
        finally:
            opts.release()

    def _made(self, hr, ctl):
        hr = ctypes.c_long(hr or 0).value
        if hr < 0 or not ctl:
            if not self.closed:
                self.host.view_ready(WebViewError("view", hr))
            return
        self.ctl = Ptr(ctl, "Controller", own=False).query("Controller")
        if self.closed:                            # closed while it was being made
            self.close()
            return
        try:
            self._setup()
        except Exception as e:                     # half set up = not locked down: never shown
            self.close()
            self.host.view_ready(e)
            return
        self.host.view_ready(None)

    def _setup(self):
        c = self.ctl
        core = self.core = c.get("get_CoreWebView2", "Core")
        st = core.get("get_Settings", "Core")
        s = st.query("Settings")
        st.release()
        for name in ("ScriptDialogs", "StatusBar", "DevTools", "ContextMenus", "HostObjects", "ZoomControl",
                     "ErrorPage", "BrowserKeys", "PasswordSave", "Autofill", "PinchZoom", "Swipe"):
            s.flag(name, False)
        s.release()
        c.do("put_Background", (_Color,), _Color(0, 0, 0, 0))
        c.flag("put_DetectScale", False)
        c.flag("put_AllowDrop", False)
        core.on("NavigationStarting", self._nav)
        core.on("FrameNavigationStarting", self._frame_nav)
        core.on("NavigationCompleted", lambda s, a: self.host.view_loaded(
            bool(Ptr(a, "DoneArgs", False).num("get_IsSuccess"))))
        core.on("NewWindowRequested", lambda s, a: Ptr(a, "WindowArgs", False).flag("put_Handled", True))
        core.on("PermissionRequested", lambda s, a: Ptr(a, "PermissionArgs", False).flag(
            "put_State", PERMISSION_DENY))
        core.on("ProcessFailed", lambda s, a: self.host.view_failed(Ptr(a, "FailArgs", False).num("get_Kind")))
        core.on("WebMessageReceived", self._message)
        core.on("WebResourceRequested", self._resource)
        c.on("AcceleratorKeyPressed", self._key)
        c4, c18, c22 = core.query("Core4"), core.query("Core18"), core.query("Core22")
        if not (c4 and c18 and c22):
            raise WebViewError("the WebView2 runtime is too old", E_NOINTERFACE)
        c4.on("DownloadStarting", self._download)
        c18.on("LaunchingExternalUriScheme", lambda s, a: Ptr(a, "SchemeArgs", False).flag("put_Cancel", True))
        c22.do("AddFilter", (c_wchar_p, c_int, c_ulong), "*", 0, SOURCES_ALL)    # every request, workers' too
        for x in (c4, c18, c22):
            x.release()
        core.do("AddScript", (c_wchar_p, c_void_p), self.script, Handler("ScriptAdded", lambda a, b: None).ptr)
        self._apply()

    def _nav(self, sender, args):
        a = Ptr(args, "NavArgs", False)
        ok = False
        try:
            ok = self.host.view_navigates(a.text("get_Uri"))
        finally:
            if not ok:
                a.flag("put_Cancel", True)

    def _frame_nav(self, sender, args):
        """A frame inside the page: none, unless the host has view_frame_navigates and it says yes."""
        a = Ptr(args, "NavArgs", False)
        ok = False
        try:
            allow = getattr(self.host, "view_frame_navigates", None)
            ok = bool(allow and allow(a.text("get_Uri")))
        finally:
            if not ok:
                a.flag("put_Cancel", True)

    def _download(self, sender, args):
        a = Ptr(args, "DownloadArgs", False)
        a.flag("put_Cancel", True)
        a.flag("put_Handled", True)

    def _message(self, sender, args):
        a = Ptr(args, "MessageArgs", False)
        self.host.view_message(a.text("get_Json"), a.text("get_Source"))

    def _key(self, sender, args):
        a = Ptr(args, "KeyArgs", False)
        if a.num("get_Kind") in (0, 2) and self.host.view_key(a.num("get_Key")):     # key down / system key down
            a.flag("put_Handled", True)

    def _resource(self, sender, args):
        a = Ptr(args, "ResourceArgs", False)
        req = a.get("get_Request", "Request")
        try:
            try:
                got = self.host.view_request(req.text("get_Uri"), req.text("get_Method"))
            except Exception as e:
                print("webview2 request:", repr(e), flush=True)
                got = (403, "Forbidden", "", b"")
            if got is None:
                return
            status, reason, headers, body = got
            stream = _shlwapi.SHCreateMemStream(body, len(body)) if body else None
            out = c_void_p()
            try:
                self.env.ptr.do("CreateWebResourceResponse", (c_void_p, c_int, c_wchar_p, c_wchar_p, c_void_p),
                                stream, status, reason, headers, byref(out))
                a.do("put_Response", (c_void_p,), out)
            finally:
                for p in (out.value, stream):
                    if p:
                        Ptr(p, "Request").release()
        finally:
            req.release()

    def navigate(self, url: str):
        self.core.do("Navigate", (c_wchar_p,), url)

    def post(self, text: str):
        if self.core and not self.closed:
            self.core.do("PostJson", (c_wchar_p,), text)

    def run(self, js: str, done=None):
        """done(json) when the page answered; a hung page never does."""
        if self.core and not self.closed:
            h = Handler("ScriptDone", lambda hr, out: done and done(ctypes.wstring_at(out) if out else "null"))
            self.core.do("ExecuteScript", (c_wchar_p, c_void_p), js, h.ptr)

    def place(self, w: int, h: int, scale: float):
        """The page's size in device pixels, and the screen's scaling."""
        self._size, self._scale = (max(1, w), max(1, h)), scale
        if self.ctl and not self.closed:
            self._apply()

    def show(self, on: bool):
        self._shown = on
        if self.ctl and not self.closed:
            self.ctl.flag("put_IsVisible", on)

    def focus(self):
        """The keyboard goes to the page, to the element it has marked as active."""
        if self.ctl and not self.closed:
            self.ctl.do("MoveFocus", (c_int,), 0)            # programmatic: its place stays

    def moved(self):
        if self.ctl and not self.closed:
            self.ctl.do("NotifyMoved")

    def _apply(self):
        self.ctl.do("put_Scale", (c_double,), self._scale)
        self.ctl.do("put_Bounds", (wintypes.RECT,), wintypes.RECT(0, 0, *self._size))
        self.ctl.flag("put_IsVisible", self._shown)

    def close(self):
        self.closed = True
        ctl, core, self.ctl, self.core = self.ctl, self.core, None, None
        if ctl:
            try:
                ctl.do("Close")
            except WebViewError as e:
                print("webview2 close:", e, flush=True)
        for p in (core, ctl):
            if p:
                p.release()
