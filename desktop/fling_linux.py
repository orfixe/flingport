# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""What Qt doesn't tell about an X11 desktop (XWayland included): is anything drawing see-through
windows, does KWin blur behind them, and a window kept off the taskbar. Through libX11, which Qt's
own X11 part already needs; without it every question is answered with the plainer look."""
from __future__ import annotations

import ctypes
import ctypes.util
import os

_X = None            # (libX11, display) once asked; () when there is none
CLIENT_MESSAGE = 33
XA_CARDINAL = 6


class _Client(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong),
                ("format", ctypes.c_int), ("data", ctypes.c_long * 5)]


class _Event(ctypes.Union):
    _fields_ = [("client", _Client), ("pad", ctypes.c_long * 24)]


def on_x11() -> bool:
    """Qt draws through X11 (or XWayland)."""
    from PyQt6.QtGui import QGuiApplication
    return QGuiApplication.instance() is not None and QGuiApplication.platformName() == "xcb"


def on_wayland() -> bool:
    from PyQt6.QtGui import QGuiApplication
    return QGuiApplication.instance() is not None and QGuiApplication.platformName().startswith("wayland")


def _open():
    global _X
    if _X is None:
        _X = ()
        try:
            x = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
            x.XOpenDisplay.restype, x.XOpenDisplay.argtypes = ctypes.c_void_p, [ctypes.c_char_p]
            x.XInternAtom.restype = ctypes.c_ulong
            x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
            x.XDefaultRootWindow.restype, x.XDefaultRootWindow.argtypes = ctypes.c_ulong, [ctypes.c_void_p]
            x.XDefaultScreen.argtypes = [ctypes.c_void_p]
            x.XGetSelectionOwner.restype = ctypes.c_ulong
            x.XGetSelectionOwner.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            x.XListProperties.restype = ctypes.POINTER(ctypes.c_ulong)
            x.XListProperties.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_int)]
            x.XFree.argtypes = [ctypes.c_void_p]
            x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
            x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]
            x.XChangeProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong,
                                          ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
            d = x.XOpenDisplay(None)
            if d:
                _X = (x, d)
        except (OSError, AttributeError) as e:
            print("x11:", e, flush=True)
    return _X


def _atom(name: str) -> int:
    x, d = _X
    return x.XInternAtom(d, name.encode(), 0)


def composited() -> bool:
    """Whether see-through parts of a window are drawn as such. On X11 only while a compositor runs;
    without one they are black."""
    if not on_x11() or os.environ.get("WAYLAND_DISPLAY"):
        return True
    if not _open():
        return False
    x, d = _X
    return bool(x.XGetSelectionOwner(d, _atom(f"_NET_WM_CM_S{x.XDefaultScreen(d)}")))


BLUR = "_KDE_NET_WM_BLUR_BEHIND_REGION"


def blurs() -> bool:
    """KWin says so on the root window while its blur is on."""
    if not on_x11() or not _open():
        return False
    x, d = _X
    n = ctypes.c_int(0)
    p = x.XListProperties(d, x.XDefaultRootWindow(d), ctypes.byref(n))
    if not p:
        return False
    found = _atom(BLUR) in p[:n.value]
    x.XFree(p)
    return found


def rounded(w: int, h: int, r: int) -> list[tuple[int, int, int, int]]:
    """A rounded rectangle as rectangles (x, y, w, h), one for each row of its corners."""
    r = max(0, min(r, w // 2, h // 2))
    out = [(0, r, w, h - 2 * r)]
    for i in range(r):
        inset = round(r - (r * r - (r - i - 0.5) ** 2) ** 0.5)
        out += [(inset, i, w - 2 * inset, 1), (inset, h - 1 - i, w - 2 * inset, 1)]
    return [q for q in out if q[2] > 0 and q[3] > 0]


def blur(widget, radius: float) -> None:
    """KWin's blur behind the whole of `widget`, its round corners left out."""
    if not on_x11() or not _open():
        return
    x, d = _X
    k = widget.devicePixelRatioF()
    flat = [v for q in rounded(round(widget.width() * k), round(widget.height() * k), round(radius * k)) for v in q]
    data = (ctypes.c_long * len(flat))(*flat)
    x.XChangeProperty(d, int(widget.winId()), _atom(BLUR), XA_CARDINAL, 32, 0, data, len(flat))
    x.XSync(d, 0)


def off_taskbar(widget, off=True) -> None:
    """A shown window out of the taskbar and the window switcher, as a Windows tool window is."""
    if not on_x11() or not _open():
        return
    x, d = _X
    root = x.XDefaultRootWindow(d)
    ev = _Event()
    c = ev.client
    c.type, c.send_event, c.display, c.window = CLIENT_MESSAGE, 1, d, int(widget.winId())
    c.message_type, c.format = _atom("_NET_WM_STATE"), 32
    c.data[0], c.data[1], c.data[2], c.data[3] = int(off), _atom("_NET_WM_STATE_SKIP_TASKBAR"), _atom("_NET_WM_STATE_SKIP_PAGER"), 1
    x.XSendEvent(d, root, 0, (1 << 20) | (1 << 19), ctypes.byref(ev))      # SubstructureRedirect | SubstructureNotify
    x.XSync(d, 0)


# --- light or dark, as the desktop says (Qt itself knows from 6.5 on; Ubuntu 24.04 and Debian 12 have 6.4)
PORTAL = ("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop", "org.freedesktop.portal.Settings")
_dark = _told = None


def portal_dark(fresh=False) -> bool | None:
    """The desktop's "prefer dark" (GNOME, KDE and others tell it through the portal); None: it doesn't say."""
    global _dark
    if _dark is None or fresh:
        _dark = ()
        try:
            from PyQt6.QtDBus import QDBusConnection, QDBusMessage
            m = QDBusMessage.createMethodCall(*PORTAL, "Read")
            m.setArguments(["org.freedesktop.appearance", "color-scheme"])
            v = (QDBusConnection.sessionBus().call(m, timeout=1500).arguments() or [None])[0]
            while hasattr(v, "variant"):                 # a variant inside a variant
                v = v.variant()
            if isinstance(v, int) and v in (1, 2):       # 0: no preference
                _dark = v == 1
        except Exception as e:
            print("color scheme:", e, flush=True)
    return _dark if _dark != () else None


def on_scheme(fn) -> None:
    """`fn` each time the desktop's choice changes."""
    global _told
    try:
        from PyQt6.QtCore import QObject, pyqtSlot
        from PyQt6.QtDBus import QDBusConnection, QDBusMessage

        class Told(QObject):
            @pyqtSlot(QDBusMessage)
            def changed(self, m):
                if m.arguments()[:2] == ["org.freedesktop.appearance", "color-scheme"]:
                    portal_dark(fresh=True)
                    fn()
        _told = Told()
        QDBusConnection.sessionBus().connect(*PORTAL, "SettingChanged", _told.changed)
    except Exception as e:
        print("color scheme:", e, flush=True)


def qt_palette(dark: bool, accent):
    """Qt's own colours for its file and question boxes, where Qt can't be asked for a scheme (before 6.8)."""
    from PyQt6.QtGui import QColor, QPalette
    R = QPalette.ColorRole
    window, base, ink, button = (("#2b2b2e", "#1f1f21", "#f2f2f4", "#3a3a3e") if dark
                                 else ("#f3f3f5", "#ffffff", "#1c1c1e", "#e9e9ec"))
    p = QPalette(QColor(button), QColor(window))
    for role, c in ((R.WindowText, ink), (R.Text, ink), (R.ButtonText, ink), (R.Base, base), (R.AlternateBase, window),
                    (R.ToolTipBase, window), (R.ToolTipText, ink), (R.Highlight, accent), (R.HighlightedText, "#ffffff"),
                    (R.Link, "#5aa9ff" if dark else "#0a63c9")):
        p.setColor(role, QColor(c))
    grey = QColor(ink); grey.setAlphaF(0.45)
    p.setColor(R.PlaceholderText, grey)
    for role in (R.WindowText, R.Text, R.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, role, grey)
    return p
