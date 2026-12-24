#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Every button of the PC app, from the windows themselves: what it is called, when it shows, what a
press does. The windows are really made (off screen, empty settings, documentation addresses) and
each control is pressed against a fake TV that writes down what it was sent. Nothing leaves the
process: no network, no other program, no registry, no key hook (see `guard`).

    python tools/buttons_audit.py --out buttons.csv                 the register
    python tools/buttons_audit.py --measure [--scale 1.5] [--lang ar]    sizes, overlaps, distances
    python tools/buttons_audit.py --shots DIR                       a picture of every screen
    python tools/buttons_audit.py --clicks                          clicks from an open remote to a task
    python tools/buttons_audit.py --keys                            every text field typed in, Tab

`observed` is empty for a control that was only read, not pressed; those are listed at the end."""
from __future__ import annotations

import argparse
import copy
import csv
import faulthandler
import json
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESKTOP = os.path.join(ROOT, "desktop")
HEAD = ("platform,screen,label,accessible_name,purpose,shown_when,position,handler,command,target_tv,expected,"
        "observed,on_error,test,verdict").split(",")
TV = {"name": "Living room", "ip": "192.0.2.20"}
SAM = {"name": "Samsung Q80", "ip": "192.0.2.30", "model": "QE55Q80", "kind": "samsung"}
CC = {"name": "Chromecast", "ip": "192.0.2.40", "kind": "chromecast"}
TAB = {"title": "Big Buck Bunny", "url": "https://vimeo.com/1084537"}
PLAYS = {"state": "PLAYING", "title": "Big Buck Bunny", "subtitle": "Blender", "app": "YouTube",
         "elapsed": 60.0, "duration": 600.0}
SMALL, WANT = 24, 32            # px: the least a target may be, and what a frequent one should be


# ------------------------------------------------------------------ parent: a clean process
def parent(a) -> int:
    with tempfile.TemporaryDirectory(prefix="fling-buttons-", ignore_cleanup_errors=True) as tmp:
        os.makedirs(os.path.join(tmp, "Fling"))
        conf = {"welcome_done": "9.9.9", "tour_done": True, "theme": a.theme, "lang": a.lang, "check_updates": False,
                "upd_check": False, "stay_open": True, "ext_seen": True}
        with open(os.path.join(tmp, "Fling", "fling.json"), "w", encoding="utf-8") as f:
            json.dump(conf, f)
        with open(os.path.join(tmp, "screen.json"), "w", encoding="utf-8") as f:
            json.dump({"screens": [{"name": "demo", "x": 0, "y": 0, "width": a.width, "height": a.height,
                                    "logicalDpi": 96, "dpr": 1}]}, f)
        env = dict(os.environ, FLING_NO_GUARD="1", FLING_PROFILE=tmp, FLING_NO_MOTION="1",
                   QT_QPA_PLATFORM="offscreen:configfile=screen.json", QT_ENABLE_HIGHDPI_SCALING="0",
                   QT_SCALE_FACTOR=str(a.scale), PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        for k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "TEMP", "TMP"):
            env[k] = tmp
        if sys.platform == "win32":
            env.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
        for k in ("out", "shots", "json"):
            if getattr(a, k):
                setattr(a, k, os.path.abspath(getattr(a, k)))
        r = subprocess.run([sys.executable, os.path.abspath(__file__), "--child", json.dumps(vars(a)), tmp],
                           env=env, cwd=tmp)
        return r.returncode


# ------------------------------------------------------------------ child
LOG: list = []                  # what happened since the last press


def note(kind: str, *what):
    LOG.append((kind, " ".join(str(w) for w in what)))


NEVER = {"ShellExecuteW", "ShellExecuteExW", "RegisterHotKey", "SetWindowsHookExW", "keybd_event", "SendInput",
         "SetCursorPos", "SendARP", "RegisterRawInputDevices", "SetThreadExecutionState"}


def guard(home: str) -> None:
    """Whatever a button does, it stays in this process and in the empty profile."""
    home = os.path.normcase(os.path.realpath(home))

    def hook(event, args):
        if event == "subprocess.Popen":
            note("program", args[1] if isinstance(args[1], str) else " ".join(map(str, args[1] or ()))[:120])
            raise OSError("audit: no programs")
        if event in ("socket.connect", "socket.sendto", "socket.getaddrinfo"):
            to = args[1] if event != "socket.getaddrinfo" else args[0]
            host = to[0] if isinstance(to, tuple) else to
            if host in ("127.0.0.1", "localhost", None, ""):
                return
            note("network", host)
            raise OSError("audit: no network")
        if event in ("os.startfile", "webbrowser.open"):
            note("opens", args[0])
            raise OSError("audit: nothing is opened")
        if event in ("winreg.SetValue", "winreg.DeleteKey", "winreg.DeleteValue", "winreg.CreateKey") or \
                event == "winreg.OpenKey" and len(args) > 2 and int(args[2]) & 0x2:
            note("registry", args[1] if len(args) > 1 else "")
            raise OSError("audit: no registry")
        if event == "ctypes.dlsym" and args[1] in NEVER:
            note("system", args[1])
            raise AttributeError(args[1])
        if event == "open" and isinstance(args[0], str) and (isinstance(args[1], str) and set(args[1]) & set("wax+")):
            p = os.path.normcase(os.path.realpath(args[0]))
            if not p.startswith(home) and not p.startswith(ALLOWED) and os.path.basename(p) not in ("nul", "con"):
                note("file", args[0])
                raise OSError("audit: only the empty profile")
    sys.addaudithook(hook)


ALLOWED: tuple = ("\0",)


class Bench:
    """The app off screen, its fake TV and its screens."""

    def __init__(self, a, home):
        global ALLOWED
        self.a = a
        ALLOWED = tuple(os.path.normcase(os.path.abspath(p)) for p in (a.out, a.shots, a.json) if p) or ("\0",)
        guard(home)
        # a fault in a button's own code is a line of the table, not the end of the process
        sys.excepthook = lambda t, e, tb: note("wall" if "audit:" in str(e) or t is AttributeError and str(e) in NEVER else
                                               "error", f"{t.__name__}: {e}")
        sys.path.insert(0, DESKTOP)
        sys.path.insert(0, os.path.join(DESKTOP, "tests"))
        from PyQt6.QtWidgets import QApplication
        import fit_font
        import fling_app as F
        from PyQt6.QtWidgets import QLineEdit
        self.F, self.QLineEdit = F, QLineEdit
        self.app = QApplication([])
        fit_font.use(self.app)
        self.app.setQuitOnLastWindowClosed(False)
        conf = F.load_conf()
        F.apply_color_scheme(self.app, conf)
        F.T = F.Theme(self.app, conf)
        self.app.setStyleSheet(F.app_css())
        F.install_translation()
        F.install_focus_ring(self.app)
        if a.big:                                       # the system's text size, as Windows' "Text size" does
            base = F.font
            F.font = lambda px, *r, **k: base(px * a.big, *r, **k)
        self._fake()
        self.base_conf = copy.deepcopy(conf)
        self.panel = None

    # -- the fake TV: every way out of State is written down here
    def _fake(self):
        F, bench = self.F, self

        class NoHook:
            KEYS = set()

            def __init__(self, *a, **k):
                self.active, self.keys, self.swallow_all, self.windows = False, set(), False, set()

            def start(self, *a):
                pass
            stop = start
        F.P.RemoteKeyHook = NoHook
        F.P.foreground_foreign = lambda *a: False
        F.P.outside_click = lambda: False
        F.P.force_foreground = lambda *a: True
        F.cast_scan = lambda *a, **k: []
        F.catt_scan = lambda *a, **k: []
        F.adb_cmd = lambda ip, args, timeout=20: (note("adb", ip, " ".join(map(str, args))[:90]), fail("no ADB here"))[1]
        F.adb_volume = lambda ip: None
        F.adb_set_volume = lambda ip, pct: note("tv", ip, f"volume {pct} % (ADB)")
        F.adb_state = lambda ip, *a, **k: "ok"
        F.catt_run = lambda args, timeout=25: note("cast", " ".join(map(str, args))) or ""
        names = {v: k for d in (F.R.K, F.KEY) for k, v in d.items()}
        name = lambda c: names.get(c, c)
        S, atv = F.State, F.ATV
        for n in ("refresh", "check_online", "poll_tvm", "poll_bt", "warm_keys"):
            setattr(S, n, lambda *a, **k: None)
        S.scan = lambda s: note("search", "looks for TVs")
        atv.paired = lambda s, host: bool(host) and bench.now.get("paired", False)
        atv.may_try = lambda s, host: False
        atv.key = lambda s, host, code: note("tv", host, "key", name(code))
        atv.launch = lambda s, host, link: note("tv", host, "opens", link)
        atv.text = lambda s, host, t: note("tv", host, "text", t)
        atv.set_volume = lambda s, host, v: note("tv", host, "volume", v)
        atv.set_power = lambda s, host, on: note("tv", host, "power", "on" if on else "off")
        atv.start_pairing = lambda s, host: note("tv", host, "pairing starts")
        atv.finish_pairing = lambda s, pin: note("tv", "pairing code", pin)
        atv.cancel_pairing = lambda s: note("tv", "pairing cancelled")
        atv.voice_start = lambda s, host: note("tv", host, "voice search")
        S._adb_key = lambda s, code: note("tv", s.ip, "key", name(code), "(ADB)")
        S._catt = lambda s, args, timeout=25, after=None, run=None: note("cast", s.ip, " ".join(map(str, args)))
        S._cast_mute = lambda s: note("cast", s.ip, "mute")
        S.cast = lambda s, url, *a, **k: note("cast", s.ip, "play", url)
        S.adb_ok = lambda s, *a: bool(bench.now.get("adb")) and bool(s.ip)
        F.Lounge.command = lambda s, n, *a: (note("youtube", n, *a), True)[1]
        F.Lounge.pair = lambda s, code: note("youtube", "link code", code)
        F.TvScreen.toggle = lambda s, mode="screen": note("window", "TV screen (scrcpy)", mode)
        F.TvScreen.open = lambda s, mode="screen", on_started=None: note("window", "TV screen (scrcpy)", mode)
        H = F.SV.Hub
        H.key = lambda s, code: note("tv", s.s.ip if hasattr(s, "s") else "", "key", name(code), "(TV's own remote)")
        for n, words in (("power_on", "power on"), ("mirror", "mirrors the screen")):
            setattr(H, n, lambda s, words=words: note("tv", words))
        H.launch = lambda s, link: note("tv", "opens", link)
        H.text = lambda s, t: note("tv", "text", t)
        H.ready = property(lambda s: bool(bench.now.get("sam")))
        F.restart_ui = lambda *a, **k: note("app", "FlingPort restarts")
        F.save_conf = lambda c: note("settings", "saved")
        F.set_cast_hotkey = lambda st, k: note("settings", "hotkey", k)
        F.toggle_login = lambda *a: note("settings", "start at login")
        F.fling_tools.open_window = lambda *a, **k: note("window", "Tools" if k.get("tab") != "catalog" else "Catalog")
        F.R.TvHotkeys.start = lambda s: []
        S.remote_link = lambda s: "ok" if s.device else None
        F.R.controller  # noqa: B018 - there, or this script is out of date
        F.Artwork._fetch = lambda *a, **k: None
        from PyQt6.QtGui import QDesktopServices
        from PyQt6.QtWidgets import QApplication, QDialog, QFileDialog, QMenu, QMessageBox
        QDesktopServices.openUrl = staticmethod(lambda u: note("opens", u.toString()) or True)
        QApplication.quit = staticmethod(lambda *a: note("app", "FlingPort quits"))
        QMenu.exec = lambda m, *a, **k: note("menu", " | ".join(x.text().split("\t")[0] for x in m.actions() if x.text()))
        F.R.PagedMenu.exec = QMenu.exec
        QDialog.exec = lambda d, *a: (note("dialog", type(d).__name__, d.windowTitle()), 0)[1]
        QMessageBox.exec = lambda d, *a: (note("asks", d.text().replace("\n", " ")), 0)[1]
        for n, got in (("getOpenFileNames", ([], "")), ("getOpenFileName", ("", "")), ("getSaveFileName", ("", "")),
                       ("getExistingDirectory", "")):
            setattr(QFileDialog, n, staticmethod(lambda *a, got=got, **k: (note("dialog", "chooses a file"), got)[1]))
        from PyQt6.QtWidgets import QColorDialog, QInputDialog
        for n in ("getText", "getItem", "getInt", "getMultiLineText"):
            setattr(QInputDialog, n, staticmethod(lambda *a, **k: (note("dialog", "asks for text"), ("", False))[1]))
        for n in ("question", "information", "warning", "critical"):
            setattr(QMessageBox, n, staticmethod(lambda *a, **k: (note("asks", *a[1:3]), QMessageBox.StandardButton.No)[1]))
        QInputDialog.exec = QColorDialog.exec = QDialog.exec
        import fling_widgetui as U
        from PyQt6.QtWidgets import QLabel

        class NoEngine(U.Engine):                        # no web view here: the cards' pages have a test of their own
            def problem(self):
                return None

            def make_view(self, page):
                return QLabel("page")

            def idle(self):
                pass
        U.make_engine = lambda lib: NoEngine(lib)

    now: dict = {}

    def pump(self, sec=0.05):
        end = time.time() + sec
        while True:
            self.app.processEvents()
            if time.time() >= end:
                return
            time.sleep(0.005)

    # -- the states of the panel
    STATES = {
        "no TV": dict(dev=None),
        "Android TV, paired": dict(dev=TV, paired=True, vol=True),
        "Android TV, paired + ADB": dict(dev=TV, paired=True, adb=True, vol=True),
        "Android TV, no volume level": dict(dev=TV, paired=True),
        "Android TV, not paired": dict(dev=TV),
        "Android TV, code on screen": dict(dev=TV, pairing="pin"),
        "Android TV, plays": dict(dev=TV, paired=True, vol=True, plays=True),
        "Android TV, not answering": dict(dev=TV, paired=True, away=True),
        "Android TV, YouTube queue": dict(dev=TV, paired=True, vol=True, plays=True, queue=True),
        "Samsung": dict(dev=SAM, sam=True),
        "Samsung, not answering": dict(dev=SAM),
        "Chromecast, idle": dict(dev=CC),
        "Chromecast, plays": dict(dev=CC, plays=True),
        "sleep timer set": dict(dev=TV, paired=True, vol=True, sleep=True),
    }

    def state(self, name, compact=False, mode=None, keys=None, side=True, opened=None, apps=False):
        """The panel in one of STATES, on the screen."""
        F = self.F
        self.drop()
        w = self.now = dict(self.STATES[name])
        st = F.State()
        st.conf.clear(); st.conf.update(copy.deepcopy(self.base_conf))
        st.conf["compact"] = compact
        st.conf["side_window"] = side
        if keys:
            st.conf["layout"] = {"preset": None, "keys": keys}
        import fling_gateway
        st.gateway = fling_gateway.Gateway(st.conf, lambda ip: None, lambda: None)      # off
        st.devices = [dict(d) for d in (TV, SAM, CC)]
        st.device = next((d for d in st.devices if w["dev"] and d["ip"] == w["dev"]["ip"]), None)
        st.online = {d["ip"]: True for d in st.devices}
        st.catt_ok, st.tab = True, dict(TAB)
        if w.get("paired"):
            st.tv_on, st.tv_app = True, "com.google.android.youtube.tv"
        if w.get("away"):
            st.online[TV["ip"]], st.tv_on = False, None
        if w.get("vol"):
            st.tv_volume = {"level": 20, "max": 100, "muted": False}
        st.tv_pairing = w.get("pairing", "idle")
        st._scanned = True
        if w.get("plays"):
            st.status = dict(PLAYS)
        if w.get("queue"):
            st.yt = {"state": "PLAYING", "elapsed": 60.0, "duration": 600.0, "video_id": "aqz-KE-bpKQ"}
        p = F.Panel(st)
        st._panel_ref = p
        st.panel_visible = p.on_screen
        F.PANEL[:] = [p]
        self.st, self.panel = st, p
        if w.get("sleep"):
            F.R.controller(st).set_sleep(30, quiet=True)
        if apps:
            F.R.set_fav_apps(st, [{"name": "YouTube", "pkg": "com.google.android.youtube.tv", "link": "https://www.youtube.com"},
                                  {"name": "Netflix", "pkg": "com.netflix.ninja", "link": "https://www.netflix.com/title"}])
        if mode:
            p.modes.set_mode(mode)
        p.show_panel(fade=False)
        if opened == "adb":
            p._adb_pad_toggle(True)
        elif opened == "arrange":
            p.grid_box.set_edit(True)
        self.pump(0.25)
        LOG.clear()
        return p

    def drop(self):
        if self.panel is not None:
            for w in self.app.topLevelWidgets():
                if w.isVisible():
                    w.hide()
            self.panel.side.hide(); self.panel.deleteLater()
            self.F.PANEL[:] = []
            self.panel = None
            self.pump(0.02)


def fail(why):
    raise OSError(why)


# ------------------------------------------------------------------ controls
def controls(root):
    """Everything that can be pressed or moved in a window now, by the eye's order."""
    from PyQt6.QtCore import QPoint
    from PyQt6.QtWidgets import QAbstractButton, QAbstractSlider, QComboBox, QLineEdit, QScrollBar, QWidget
    out = []
    for w in root.findChildren(QWidget):
        if isinstance(w, QScrollBar) or not w.isVisible() or w.window() is not root or type(w).__name__ in ("Leaving", "_Ring"):
            continue
        own = type(w).mousePressEvent is not QWidget.mousePressEvent and type(w).__module__.startswith("fling")
        if not isinstance(w, (QAbstractButton, QAbstractSlider, QLineEdit, QComboBox)) and not (
                own and w.cursor().shape().name == "PointingHandCursor"):
            continue
        if w.visibleRegion().isEmpty() and not inside_scroll(w):
            continue
        at = w.mapTo(root, QPoint(0, 0))
        out.append((at.y(), at.x(), w))
    out.sort(key=lambda t: t[:2])
    return [t[2] for t in out]


def inside_scroll(w) -> bool:
    from PyQt6.QtWidgets import QScrollArea
    p = w.parentWidget()
    while p is not None:
        if isinstance(p, QScrollArea):
            return True
        p = p.parentWidget()
    return False


def words(w) -> str:
    t = w.text() if hasattr(w, "text") and callable(w.text) else ""
    t = t if isinstance(t, str) else ""
    return " ".join(re.sub(r"<[^>]+>", " ", t).replace("&", "").split())


def spoken(w) -> str:
    return w.accessibleName() or words(w) or ("" if not hasattr(w, "placeholderText") else w.placeholderText())


SKIP = {"eventFilter", "setDown", "press", "_on", "to", "event", "paintEvent", "hideEvent", "showEvent", "running",
        "mousePressEvent", "mouseReleaseEvent", "arrow_down", "ms", "motion", "tr", "wrap", "note", "nextCheckState"}


def press(bench, w):
    """One press; → (handler as file:line name, what came out of it)."""
    from PyQt6.QtWidgets import QAbstractButton, QAbstractSlider
    LOG.clear()
    first = []

    def prof(frame, event, arg):
        if event == "call" and not first:
            c = frame.f_code
            if os.path.normcase(c.co_filename).startswith(os.path.normcase(DESKTOP) + os.sep) and c.co_name not in SKIP:
                first.append(f"{os.path.basename(c.co_filename)}:{c.co_firstlineno} {c.co_qualname}")
    err = ""
    before = look(bench)
    sys.setprofile(prof)
    try:
        if isinstance(w, QAbstractSlider):
            w.setValue(w.value() + max(1, (w.maximum() - w.minimum()) // 20))
        elif isinstance(w, QAbstractButton):
            m = getattr(w, "menu", None)
            m = m() if callable(m) and type(w).__name__ == "QToolButton" else None
            if m is not None:
                m.aboutToShow.emit()
                m.exec()
            else:
                w.click()
        else:
            from PyQt6.QtTest import QTest
            from PyQt6.QtCore import Qt
            QTest.mouseClick(w, Qt.MouseButton.LeftButton)
    except Exception as e:                               # noqa: BLE001 - told in the table
        err = f"{type(e).__name__}: {e}"
    finally:
        sys.setprofile(None)
    bench.pump(0.05 if not isinstance(w, QAbstractSlider) else 0.3)
    changed(bench, before)
    return (first[0] if first else ""), list(LOG), err


def look(b) -> dict:
    """What a press may change without a word to the TV: settings, windows, the panel's own look."""
    p, st = b.panel, b.st
    try:
        rx = b.F.R.controller(st)
        view = getattr(p, "_view", None)
        got = {"window": sorted({x.windowTitle() or type(x).__name__ for x in b.app.topLevelWidgets()
                                 if x.isVisible() and x is not p and x.width() > 1}),
               "view": type(view).__name__ if view is not None else "", "page": p.modes.mode, "Apps": p._side,
               "chosen TV": st.ip, "sleep timer": bool(rx.sleep_left), "dimming": rx.dim_level, "message": st.last_error,
               "keys for the TV": bool(p.adb_pad_box.isVisible()), "text field": any(x.isVisible() for x in p.findChildren(b.QLineEdit)),
               "compact": bool(st.conf.get("compact")), "arranging": p.grid_box.edit, "shown": p.isVisible()}
        for k, v in st.conf.items():
            got["setting " + k] = json.dumps(v, ensure_ascii=False, default=str)[:60]
        return got
    except RuntimeError:                                # the panel went with the press
        return {"shown": False}


def changed(b, before) -> None:
    after = look(b)
    for k in sorted(set(before) | set(after)):
        if before.get(k) != after.get(k):
            note("changes", f"{k}: {before.get(k)} → {after.get(k)}")


def place(w, root) -> str:
    from PyQt6.QtCore import QPoint
    at = w.mapTo(root, QPoint(0, 0))
    return f"{at.x()},{at.y()} {w.width()}x{w.height()}"


def main_child(a, home):
    b = Bench(a, home)
    if a.shots:
        shots(b, a.shots)
    if a.measure:
        measure(b, a.json)
    if a.clicks:
        clicks(b)
    if a.keys:
        keyboard(b)
    if a.out:
        register(b, a.out)
    sys.stdout.flush()
    os._exit(0)


SCREENS = [(n, dict(name=n)) for n in Bench.STATES] + [
    ("compact, idle", dict(name="Android TV, paired", compact=True)),
    ("compact, plays", dict(name="Android TV, plays", compact=True)),
    ("compact, YouTube queue", dict(name="Android TV, YouTube queue", compact=True)),
    ("compact, no TV", dict(name="no TV", compact=True)),
    ("plays, Apps closed", dict(name="Android TV, plays", side=False)),
    ("Chromecast, idle, Apps closed", dict(name="Chromecast, idle", side=False)),
    ("Chromecast, plays, Apps closed", dict(name="Chromecast, plays", side=False)),
    ("idle, Apps closed", dict(name="Android TV, paired", side=False)),
    ("numbers page", dict(name="Android TV, paired", mode="num")),
    ("media page", dict(name="Android TV, paired", mode="media")),
    ("apps on the panel", dict(name="Android TV, paired", apps=True)),
    ("apps being arranged", dict(name="Android TV, paired", apps=True, opened="arrange")),
    ("Android TV keys open", dict(name="Android TV, paired + ADB", opened="adb")),
    ("touchpad page", dict(name="Android TV, paired + ADB", mode="mouse")),
]


def zone(w):
    """The part of its window a click for `w` may land on: the control and the room the panel gives it
    (fling_access.Reach), as far as another control isn't nearer. Tried point by point."""
    from PyQt6.QtCore import QPoint, QRect
    import fling_access as A
    root = w.parentWidget()
    while root is not None and not root.property("reach"):
        root = root.parentWidget()
    r = QRect(w.mapTo(w.window(), QPoint(0, 0)), w.size())
    if root is None:
        return r
    c = w.mapTo(root, w.rect().center())
    inside = QRect(w.mapTo(root, QPoint(0, 0)), w.size())

    def far(dx, dy):
        n, at = 0, QPoint(c)
        while root.rect().contains(at + QPoint(dx, dy)) and (inside.contains(at + QPoint(dx, dy)) or mine(at + QPoint(dx, dy))):
            at += QPoint(dx, dy)
            n += 1
        return n

    def mine(at):
        k = root.childAt(at)
        while k is not None and k is not root:
            if k in others:
                return False
            k = k.parentWidget()
        return A.near(root, at) is w
    others = {x for x in controls(root)}
    left, right, up, down = far(-1, 0), far(1, 0), far(0, -1), far(0, 1)
    o = w.mapTo(w.window(), w.rect().center())
    return QRect(o.x() - left, o.y() - up, left + right + 1, up + down + 1)


def box(w):
    from PyQt6.QtCore import QPoint, QRect
    return QRect(w.mapTo(w.window(), QPoint(0, 0)), w.size())


def measure(b, to=None):
    """Targets that are too small, targets over each other, in every screen of the panel."""
    F, rows, seen = b.F, [], set()
    for name, how in SCREENS:
        p = b.state(**how)
        for top in (p, p.side):
            if not top.isVisible():
                continue
            ws = [w for w in controls(top) if not getattr(w, "on_ring", False)]
            for w in ws:
                r = zone(w)
                key = (type(w).__name__, spoken(w), r.width(), r.height(), top is p)
                if min(r.width(), r.height()) < WANT and key not in seen:
                    seen.add(key)
                    rows.append(dict(screen=name, window="remote" if top is p else "Apps", what=spoken(w) or w.toolTip() or
                                     type(w).__name__, w=w.width(), h=w.height(), zone=[r.width(), r.height()], kind="small"))
            for i, x in enumerate(ws):
                for y in ws[i + 1:]:
                    if x.isAncestorOf(y) or y.isAncestorOf(x):
                        continue
                    over = box(x).intersected(box(y))      # the room around them is the nearer one's
                    if not over.isEmpty() and type(x).__name__ != "DPadRing" and type(y).__name__ != "DPadRing":
                        rows.append(dict(screen=name, window="remote" if top is p else "Apps", kind="overlap",
                                         what=f"{spoken(x)} / {spoken(y)}", w=over.width(), h=over.height(), zone=[]))
    for r in sorted(rows, key=lambda r: (r["kind"], r["window"], min(r["zone"] or [0]))):
        print(f"{r['kind']:8}{r['window']:8}{r['w']}x{r['h']} {r['zone'] or ''} {r['what']}  [{r['screen']}]")
    print("small", sum(r["kind"] == "small" for r in rows), "overlaps", sum(r["kind"] == "overlap" for r in rows))
    if to:
        with open(to, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)


def shots(b, folder):
    from PyQt6.QtGui import QPixmap, QPainter
    os.makedirs(folder, exist_ok=True)
    for name, how in SCREENS:
        if b.a.only and not re.search(b.a.only, name):
            continue
        p = b.state(**how)
        ws = [w for w in (p.side, p) if w.isVisible()]
        pics = [w.grab() for w in ws]
        dpr = pics[0].devicePixelRatio()
        gap = int(8 * dpr)
        out = QPixmap(sum(x.width() for x in pics) + gap * (len(pics) - 1), max(x.height() for x in pics))
        out.fill()
        q, x = QPainter(out), 0
        for pic in pics:
            pic.setDevicePixelRatio(1)
            q.drawPixmap(x, 0, pic); x += pic.width() + gap
        q.end()
        out.save(os.path.join(folder, re.sub(r"[^\w]+", "-", name).strip("-") + ".png"))
        print("shot", name, p.width(), p.height(), "below the edge:", p.body.height() - p.scroll.height(), {k: w.sizeHint().height() for k, w in p.modes.pages.items()}, flush=True)


# ------------------------------------------------------------------ the register
# what a button says → what must come out of it. A button without a line here gets no PASS by itself.
RULES = [
    (r"^(up|down|left|right|ok|back|home|mute|power)$", r"key {0}\b|power (on|off)|^cast .*volume|asks|mute"),
    (r"^volume up$|^\+$", r"key vol_up"), (r"^volume down$|^[−-]$", r"key vol_down"),
    (r"^channel \+$", r"key ch_up"), (r"^channel −$", r"key ch_down"), (r"^(\d)$", r"key {0}\b|pairing|^$"),
    (r"^input$", r"key input"), (r"^guide$", r"key guide"), (r"^info$", r"key info"),
    (r"^tv settings$", r"key settings"), (r"^stop casting", r"stop"), (r"^play / pause", r"key play_pause|play|pause"),
    (r"^previous track$", r"key prev"), (r"^next track$", r"key next"), (r"^rewind$", r"key rewind"),
    (r"^fast-forward$", r"key ffwd"), (r"^stop$", r"key stop|stop"), (r"^subtitles$", r"key captions"),
    (r"^audio track$", r"key audio"), (r"^(red|green|yellow|blue) button$", r"key {0}"),
    (r"^cancel$", r"pairing cancelled|sleep timer|settings|^$"), (r"^cast copied link", r"cast|clipboard|link|message|^$"),
    (r"^cast this tab", r"play https|message"), (r"^file to tv$", r"chooses a file|menu|window"),
    (r"^more: ", r"menu"), (r"^menu", r"menu"), (r"^settings$", r"window|dialog|view"), (r"^connection", r"window|view"),
]
BARE = {                         # these need more around them than the audit's bare window has
    ("settings: Remote", "Connection…"): "opens over the panel: here the window stands alone",
    ("several TVs", "Volume down"): "no TV is in the group here: test_groups*", ("several TVs", "Volume up"): "no TV is in the group here: test_groups*",
    ("several TVs", "Mute"): "no TV is in the group here: test_groups*",
}
DANGER = {
    "Remote access": "turns the elevated gateway and its programs on and off",
}


def fits(name: str, seen: str):
    """(what was expected, whether it came) by RULES; (None, None): no rule."""
    for pat, want in RULES:
        m = re.match(pat, name.strip().lower())
        if m:
            want = want.format(*(m.groups() or ("",)))
            return want, bool(re.search(want, seen, re.M))
    return None, None


def tests_of(handler: str, _all={}) -> str:                      # noqa: B006 - read once
    """The test files that name this handler."""
    if not _all:
        d = os.path.join(DESKTOP, "tests")
        for n in sorted(os.listdir(d)):
            if n.startswith("test_") and n.endswith(".py"):
                with open(os.path.join(d, n), encoding="utf-8") as f:
                    _all[n[:-3]] = f.read()
    name = [x for x in handler.split(".") if not x.startswith("<")][-1:] or [""]
    name = name[0].split(" ")[-1]
    if len(name) < 5 or name in ("__init__", "clicked"):
        return ""
    return " ".join([n for n, s in _all.items() if re.search(rf"\b{re.escape(name)}\b", s)][:3])


class Register:
    def __init__(self, bench):
        self.b, self.rows, self.not_pressed = bench, {}, []

    def add(self, screen, label, name, purpose, where, handler, log, err, shown):
        b = self.b
        seen = "; ".join(f"{k} {t}".strip() for k, t in log)
        out = [t for k, t in log if k in ("tv", "cast", "youtube", "adb")]
        dev = (b.st.device or {}).get("ip") or "" if b.st else ""
        aim = sorted(set(re.findall(r"192\.0\.2\.\d+", " ".join(out)))) or ([dev] if out else [])
        err = err or "; ".join(t for k, t in log if k == "error")
        # a rule is about the remote's keys: the same words elsewhere (a number of columns, a block's name) are not keys
        remote = screen in ("remote panel", "compact panel", "Apps window", "Connect TV", "LIVE", "pinned remote", "several TVs") \
            or (screen, name or label) in BARE
        want, ok = fits(name or label, seen) if remote else (None, None)
        verdict = "FAIL" if err or ok is False else "PASS" if ok else "seen" if seen else "nothing changes"
        if out and aim and aim != [dev] and dev:
            verdict = "FAIL"
        chose = re.search(r"chosen TV: \S+ → (\S+?)(?:;|$)", seen)
        if chose and re.search(r"192\.0\.2\.\d+", purpose or ""):
            verdict = "PASS" if chose[1] in purpose else "FAIL"      # what is asked of the last TV meanwhile is no command
        elif verdict == "FAIL" and " shell true" in seen:
            verdict, want = "not checked", (want or "") + " (over ADB: there is none here)"
        if not seen and (screen, name or label) in BARE:
            verdict, err = "not checked", BARE[screen, name or label]
        key = (screen.split(":")[0], label, name, handler, seen, " ".join(aim))
        if key in self.rows:
            r = self.rows[key]
            if shown not in r["shown_when"]:
                r["shown_when"].append(shown)
            return
        # every blocked way out is the audit's own wall, not the button's fault
        self.rows[key] = dict(platform="windows", screen=screen, label=label, accessible_name=name, purpose=purpose,
                              shown_when=[shown], position=where, handler=handler, command="; ".join(out),
                              target_tv=" ".join(aim), expected=want or purpose, observed=seen or ("nothing" if not err else ""),
                              on_error=err, test=tests_of(handler), verdict=verdict)

    def window(self, screen, shown, make, limit=400, skip=()):
        """Press everything in the window `make()` returns, each time in a fresh one."""
        b = self.b
        i, n = 0, None
        while n is None or i < min(n, limit):
            try:
                w = make()
            except Exception as e:                       # noqa: BLE001 - told
                self.not_pressed.append((screen, shown, f"{type(e).__name__}: {e}"))
                return
            ws = controls(w)
            n = len(ws)
            if i >= n:
                break
            x = ws[i]
            i += 1
            name, label, tip = spoken(x), words(x), x.toolTip().replace("\n", " ")
            where = place(x, w)
            if any(re.search(s, name or label or tip) for s in skip):
                self.not_pressed.append((screen, name or label, "left alone by the audit"))
                continue
            if not x.isEnabled():
                self.add(screen, label, name, tip, where, "(disabled)", [("disabled", "")], "", shown)
                continue
            faulthandler.dump_traceback_later(40, exit=True)     # a button that never comes back is named
            if b.a.only:
                print("press", screen, "|", shown, "|", name or label or tip or type(x).__name__, flush=True)
            h, log, err = press(b, x)
            faulthandler.cancel_dump_traceback_later()
            self.add(screen, label or type(x).__name__, name, tip, where, h, log, err, shown)

    def menu(self, screen, shown, fill):
        """Every line of a menu, its own menus too, each in a fresh one."""
        from PyQt6.QtWidgets import QMenu, QWidget

        def flat(m, path=""):
            for a in m.actions():
                if a.menu() is not None:
                    a.menu().aboutToShow.emit()
                    yield from flat(a.menu(), path + a.text() + " › ")
                elif not a.isSeparator() and a.isVisible():
                    yield path, a
        i, n = 0, None
        while n is None or i < n:
            host = QWidget()
            try:
                m = fill(host)
            except Exception as e:                       # noqa: BLE001
                self.not_pressed.append((screen, shown, f"{type(e).__name__}: {e}"))
                return
            acts = list(flat(m)) if isinstance(m, QMenu) else []
            n = len(acts)
            if i >= n:
                break
            path, a = acts[i]
            i += 1
            label = (path + a.text()).replace("\t", "  ").replace("&&", "\0").replace("&", "").replace("\0", "&").strip()
            LOG.clear()
            faulthandler.dump_traceback_later(40, exit=True)
            if not a.isEnabled():
                self.add(screen, label, label, a.toolTip(), f"line {i}", "(a line, not a command)", [("disabled", "")], "", shown)
                continue
            err, before = "", look(self.b)
            handler = trace(a.trigger)
            if isinstance(handler, tuple):
                handler, err = handler
            self.b.pump(0.03)
            if not LOG and look(self.b) == before:             # a line acts once its menu has closed
                self.b.pump(0.3)
            changed(self.b, before)
            faulthandler.cancel_dump_traceback_later()
            self.add(screen, label, label, a.toolTip(), f"line {i}", handler, list(LOG), err, shown)
            host.deleteLater()


def trace(fn):
    first = []

    def prof(frame, event, arg):
        c = frame.f_code
        if event == "call" and not first and os.path.normcase(c.co_filename).startswith(os.path.normcase(DESKTOP) + os.sep) \
                and c.co_name not in SKIP:
            first.append(f"{os.path.basename(c.co_filename)}:{c.co_firstlineno} {c.co_qualname}")
    sys.setprofile(prof)
    err = ""
    try:
        fn()
    except Exception as e:                               # noqa: BLE001
        err = f"{type(e).__name__}: {e}"
    finally:
        sys.setprofile(None)
    return (first[0] if first else ""), err


def register(b, out):
    """Every button of every screen, pressed against the fake TV, into a table."""
    F, R, reg = b.F, b.F.R, Register(b)
    here = lambda w: (w.show(), b.pump(0.05), w)[2]

    def save():                                          # after every screen: a crash keeps what was done
        with open(out, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, HEAD)
            w.writeheader()
            for r in reg.rows.values():
                w.writerow(dict(r, shown_when=" | ".join(r["shown_when"])))
            for screen, what, why in reg.not_pressed:
                w.writerow(dict.fromkeys(HEAD, "") | dict(platform="windows", screen=screen, label=what, on_error=why, verdict="not checked"))

    def panel_part(how, part):
        p = b.state(**how)
        return p if part == "remote" else p.side
    for name, how in SCREENS:
        if b.a.only and not re.search(b.a.only, name):
            continue
        save()
        print("audit:", name, len(reg.rows), flush=True)
        reg.window("remote panel" if not how.get("compact") else "compact panel", name, lambda: panel_part(how, "remote"))
        if how.get("side", True) and not how.get("compact"):
            reg.window("Apps window", name, lambda: panel_part(how, "Apps"))

    def turn(go):
        return lambda page: (note("menu page", page), go(page))

    def menus(st_name, **kw):
        def fresh():
            return b.state(st_name, **kw)
        for page in ("main", "theme", "view", "keys"):
            reg.menu("menu “Menu” › " + page, st_name, lambda host, page=page: R.PagedMenu(
                host, lambda m, pg, go, p=fresh(): p.corner.fill_menu(m, pg, turn(go)), page))
        for page in ("main", "scenes", "scene_edit", "sleep", "dim"):
            reg.menu("menu “More” › " + page, st_name, lambda host, page=page: R.PagedMenu(
                host, lambda m, pg, go, p=fresh(): R.fill_more_menu(m, p.state, p, pg, turn(go)), page))

        def tray(host):
            p = fresh()
            t = F.Tray(b.st, p)
            t.build_menu()
            return t.menu
        reg.menu("tray menu", st_name, tray)
    for st_name in ("Android TV, paired + ADB", "Android TV, plays", "Samsung", "Chromecast, idle", "no TV"):
        if b.a.only and not re.search(b.a.only, "menus of " + st_name):
            continue
        save()
        print("audit: menus of", st_name, len(reg.rows), flush=True)
        menus(st_name)
    if not b.a.only or re.search(b.a.only, "menus of compact"):
        menus("Android TV, paired", compact=True)

    base = "Android TV, paired + ADB"
    import fling_settings as ST
    import fling_devices as D
    import fling_pin as PIN

    def win(make):
        def go():
            p = b.state(base)
            w = make(p)
            w.resize(max(w.width(), 700) if w.windowFlags() & b.F.Qt.WindowType.Window and not isinstance(w, PIN.PinnedRemote)
                     else w.width(), w.height())
            return here(w)
        return go

    def settings(key):
        def make(p):
            w = ST.SettingsWindow(p.state, None)
            w.show_page(key)
            return w
        return make
    for key, title, *_ in ST.PAGES:
        if b.a.only and not re.search(b.a.only, "settings " + key):
            continue
        save()
        print("audit: settings", key, len(reg.rows), flush=True)
        name = F.tr(title)
        if key in ("tailscale",):
            reg.not_pressed.append(("settings: " + name, "the whole page", DANGER["Remote access"]))
            continue
        if key == "widgets":
            reg.not_pressed.append(("settings: " + name, "the whole page", "2-apps and 3-cards give their own table"))
            continue
        first = len(ST.PAGES) if key != "appearance" else 0       # the list at the left once, not in every page
        reg.window("settings: " + name, "always", Skipping(win(settings(key)), first), skip=(r"[Uu]pdate|GitHub",))
    more = [("Connect TV", lambda p: F.SetupWindow(p.state)), ("TV list", lambda p: D.DevicePicker(p.state)),
            ("Help", lambda p: F.HelpWindow()), ("scene editor", lambda p: R.SceneEditor(p.state)),
            ("LIVE", lambda p: F.LiveWindow(p.state)), ("pinned remote", lambda p: PIN.PinnedRemote(p.state)),
            ("several TVs", lambda p: R.GR.GroupWindow(p.state))]
    for title, make in more:
        if b.a.only and not re.search(b.a.only, title):
            continue
        save()
        print("audit:", title, len(reg.rows), flush=True)
        reg.window(title, base, win(make))
    for title, why in (("Studio window", "test_studio*"), ("My videos", "2-apps, test_library*"), ("Tools and catalogue", "installs programs: only tests"),
                       ("climate", "needs a hub: test_climate*"), ("first start", "test_welcome*, test_first_use"),
                       ("TV tweaks", "changes a TV over ADB: only tests"), ("mini apps' own windows", "2-apps, 3-cards"),
                       ("dialogs with a file chooser", "opened, not used"), ("system-wide hotkeys", "test_remote_keyhook, test_one_press")):
        reg.not_pressed.append((title, "the whole window", why))
    save()
    rows = list(reg.rows.values())
    from collections import Counter
    print("rows", len(rows), dict(Counter(r["verdict"] for r in rows)), "not checked", len(reg.not_pressed))
    doubles(rows)


class Skipping:
    """A window whose first `n` controls are pressed only once elsewhere (the settings' list)."""

    def __init__(self, make, n):
        self.make, self.n = make, n

    def __call__(self):
        w = self.make()
        if self.n:
            for b in w.nav.values():
                b.setVisible(False)
        return w


def doubles(rows):
    """The same command to the same TV twice on one surface in one state."""
    seen = {}
    for r in rows:
        if r["command"]:
            for when in r["shown_when"]:
                seen.setdefault((r["screen"], when, r["command"], r["target_tv"]), {}).setdefault(r["accessible_name"] or r["label"], r["position"])
    for (screen, when, cmd, tv), who in sorted(seen.items()):
        if len(who) > 1:
            print(f"double: {screen} [{when}] {cmd} → " + ", ".join(who))


# ------------------------------------------------------------------ the quick ways
def clicks(b):
    """Presses from an open remote to the thing done, found by pressing: 1 what is on the screen,
    2 what a menu or a tab on the screen leads to."""
    import fling_remote as R
    goals = {
        "volume": r"key vol_up|volume \d", "pause": r"key play_pause|pause", "source": r"key input",
        "cancel the sleep timer": r"timer off", "send a file": r"chooses a file", "favourite app": r"opens ",
        "another TV": r"another TV"}
    b.F.R.Remote.set_sleep = (lambda old: lambda s, n, *a, **k: (note("app", "timer off") if n is None else None, old(s, n, *a, **k))[1])(
        b.F.R.Remote.set_sleep)
    b.F.State.select = (lambda old: lambda s, *a, **k: (note("app", "another TV"), old(s, *a, **k))[1])(b.F.State.select) \
        if hasattr(b.F.State, "select") else None
    for name, how in (("paired", dict(name="Android TV, paired")), ("plays", dict(name="Android TV, plays")),
                      ("plays, Apps closed", dict(name="Android TV, plays", side=False)),
                      ("Chromecast plays, Apps closed", dict(name="Chromecast, plays", side=False)),
                      ("timer set", dict(name="sleep timer set")), ("Samsung", dict(name="Samsung"))):
        found = {}

        def look(depth, before, tops):
            n = None
            i = 0
            while n is None or i < n:
                p = b.state(**how)
                if before:
                    before(p)
                ws = [w for t in tops(p) for w in controls(t)] if tops(p) else []
                n = len(ws)
                if i >= n:
                    return
                w = ws[i]; i += 1
                if not w.isEnabled():
                    continue
                label = spoken(w) or type(w).__name__
                _, log, _ = press(b, w)
                seen = "\n".join(f"{k} {t}" for k, t in log)
                for goal, pat in goals.items():
                    if re.search(pat, seen) and goal not in found:
                        found[goal] = (depth, label)
        look(1, None, lambda p: [p, *([p.side] if p.side.isVisible() else [])])
        if how["name"] != "Chromecast, plays":
            for m in ("num", "media"):
                look(2, lambda p, m=m: (p.modes.set_mode(m), b.pump(0.02)), lambda p: [p])
        print(f"{name}: " + "; ".join(f"{g} {d} ({w})" for g, (d, w) in found.items()))
        print("    not found by pressing:", ", ".join(g for g in goals if g not in found) or "-")


# ------------------------------------------------------------------ the keyboard
TYPED = "wasdцфыв 12"


def windows(b, base="Android TV, paired + ADB"):
    """(name, how to make it): every window the audit opens beside the panel, the panel on the screen too."""
    F, R = b.F, b.F.R
    import fling_climate
    import fling_climate_ui
    import fling_devices as D
    import fling_library
    import fling_settings as ST
    ST.F = F
    ST._register_phrases()

    def settings(key):
        def make(p):
            w = ST.SettingsWindow(p.state, None)
            w.show_page(key)
            return w
        return make

    def view(open_, get):
        def make(p):
            open_(p)
            b.pump(0.1)
            return get(p)
        return make

    def kb(p):
        p._show_type()
        return p
    yield "panel", lambda p: p
    yield "panel, typing", kb
    yield "TV list", view(lambda p: (p._picker_toggle(True), p._devices.show_add(True)), lambda p: p._devices)
    for key, title, *_ in ST.PAGES:
        yield "settings: " + F.tr(title), settings(key)
    yield "Connect TV", lambda p: F.SetupWindow(p.state)
    yield "Help", lambda p: F.HelpWindow()
    yield "scene editor", lambda p: R.SceneEditor(p.state)
    yield "several TVs", lambda p: R.GR.GroupWindow(p.state)
    yield "My videos", lambda p: fling_library.LibraryWindow(p.state)
    yield "ADB console", lambda p: F.AdbConsole(p.state)

    def studio(p):
        F.ST.choose(p, "studio", show=True)
        b.pump(0.3)
        return p._studio
    yield "Studio", studio

    def climate(p):
        fling_climate_ui.bind(F) if hasattr(fling_climate_ui, "bind") else setattr(fling_climate_ui, "F", F)
        return fling_climate_ui.ClimateWindow(fling_climate.ClimateHub(fling_climate.ClimateSettings(p.state.conf, F.save_conf, None)))
    yield "climate", climate
    yield "Tools", lambda p: F.fling_tools.ToolsWindow()


def fields(w):
    from PyQt6.QtWidgets import QAbstractSpinBox, QComboBox, QKeySequenceEdit, QLineEdit, QPlainTextEdit, QTextEdit
    out = [x for x in w.findChildren((QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox, QKeySequenceEdit))
           if x.isEnabled() and x.window() is w and x.focusPolicy().value and not isinstance(x.parentWidget(), (QAbstractSpinBox, QComboBox))]
    return out


def F_ring(b):
    import fling_access
    return fling_access.current(b.panel)


def keyboard(b):
    """Every field typed in with the panel open; every control the Tab key can't come to."""
    from PyQt6.QtCore import QEvent, Qt
    from PyQt6.QtGui import QKeyEvent
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QAbstractSpinBox, QLineEdit, QStackedWidget, QWidget
    K, M, no = Qt.Key, Qt.KeyboardModifier, Qt.KeyboardModifier.NoModifier
    keys = [(K.Key_Left, no), (K.Key_Up, no), (K.Key_Down, no), (K.Key_Right, no), (K.Key_Home, no), (K.Key_End, no),
            (K.Key_Left, M.ShiftModifier), (K.Key_Left, M.ControlModifier), (K.Key_Right, M.ControlModifier),
            (K.Key_Backspace, no), (K.Key_Delete, no), (K.Key_A, M.ControlModifier), (K.Key_C, M.ControlModifier),
            (K.Key_Z, M.ControlModifier), (K.Key_Period, M.ControlModifier), (K.Key_C, M.ControlModifier | M.ShiftModifier)]
    vks = (0x25, 0x26, 0x27, 0x28, 0x57, 0x41, 0x53, 0x44, 0x45, 0x48, 0x4D, 0x50, 0x20, 0x08, 0x24, 0x2E, 0x31, 0x32, 0xBB, 0xBD)
    bad = 0
    for name, make in windows(b):
        for state in ("Android TV, plays",):
            p = b.state(state)
            try:
                w = make(p)
            except Exception as e:                       # noqa: BLE001
                print(f"{name}: not opened, {type(e).__name__}: {e}")
                continue
            w.show(); w.raise_(); w.activateWindow()
            b.pump(0.15)
            if b.a.only and not re.search(b.a.only, name):
                continue
            tour, first = [], None
            QTest.qWait(20)
            for _ in range(500):
                QTest.keyClick(w.windowHandle(), K.Key_Tab)
                on = F_ring(b) if w is p else b.app.focusWidget()
                if on is None or on is first:
                    break
                first = first or on
                tour.append(on)
            groups = {x.group() for x in tour if hasattr(x, "group") and x.group() is not None}
            all_ = [x for x in controls(w) if x.isEnabled()]
            lost = [spoken(x) or x.toolTip() or type(x).__name__ for x in all_ if x not in tour and x.focusProxy() not in tour
                    and not (hasattr(x, "group") and x.group() is not None and x.group() in groups)
                    and not (hasattr(x, "autoExclusive") and x.autoExclusive() and x.isCheckable())
                    and not isinstance(x.parentWidget(), QAbstractSpinBox)]
            if b.a.only:
                print("   ", [spoken(x) or type(x).__name__ for x in tour])
            up = sum(1 for m, n in zip(tour, tour[1:]) if box(n).top() + 40 < box(m).top())
            print(f"Tab      {name}: {len(tour)} of {len(all_)} stops, {up} jumps up; not reached: {lost[:12]}")
            for x in fields(w):
                q = x
                while q is not w and not x.isVisibleTo(w):          # folded away: unfolded for this
                    q.setVisible(True)
                    q = q.parentWidget()
                pages = x.parentWidget()
                while pages is not None and pages is not w:
                    if isinstance(pages.parentWidget(), QStackedWidget):
                        pages.parentWidget().setCurrentWidget(pages)
                    pages = pages.parentWidget()
                seen = x.isVisibleTo(w)
                x.setFocus(Qt.FocusReason.MouseFocusReason)
                b.pump(0.05)
                who = f"{name}: {type(x).__name__} “{spoken(x) or x.objectName()}”" + ("" if seen else " (hidden)")
                if not seen:
                    print("hidden  ", who)
                    continue
                if b.app.focusWidget() is None or not (b.app.focusWidget() is x or x.isAncestorOf(b.app.focusWidget())):
                    print("no focus", who, "→", type(b.app.focusWidget()).__name__)
                    continue
                if isinstance(x, QLineEdit):
                    x.clear()
                at = b.app.focusWidget()
                LOG.clear()
                h = p._keyhook
                p._update_keyhook()
                holds = QWidget.keyboardGrabber()
                if holds is not None and holds is not at and not holds.isAncestorOf(at):
                    note("tv", "- the keyboard is held by", type(holds).__name__, "while the active window is",
                         type(b.app.activeWindow()).__name__)
                took = [hex(v) for v in vks if h is not None and h.active and (v in h.keys or h.swallow_all)]
                for ch in TYPED:
                    k = {" ": K.Key_Space}.get(ch, K(ord(ch.upper())))
                    for t in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
                        b.app.sendEvent(at, QKeyEvent(t, k, no, ch))
                b.pump(0.05)
                got = x.text() if isinstance(x, QLineEdit) else TYPED
                for k, m in keys:
                    if at.isVisible():
                        QTest.keyClick(at, k, m)
                b.pump(0.05)
                out = [t for kind, t in LOG if kind in ("tv", "cast", "youtube", "adb") and not t.split(" ", 1)[-1].startswith("text")]
                if b.st.tv_types_live() and x is getattr(p, "type_edit", None):
                    out = [t for t in out if not re.search(r"key (up|down)$", t)]      # to the TV's own suggestions, as it says
                if re.search("123456|A1B2C3", x.placeholderText() if isinstance(x, QLineEdit) else ""):
                    got = TYPED                              # a code: only its own signs stay
                if out or took or got != TYPED and x.maxLength() > 40 and x.validator() is None and not x.isReadOnly():
                    bad += 1
                    print("LEAK    ", who, "| sent:", out[:6], "| the hook takes:", took[:6], "| field has:", repr(got))
                else:
                    print("ok      ", who)
            if w is not p:
                w.close()
    print("fields that let keys out:", bad)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--child":
        try:
            main_child(argparse.Namespace(**json.loads(sys.argv[2])), sys.argv[3])
        except Exception:                                # noqa: BLE001 - the hook above would keep it to itself
            import traceback
            traceback.print_exc()
            os._exit(1)
    else:
        ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
        ap.add_argument("--out", help="write the register (CSV)")
        ap.add_argument("--json", help="with --measure: the numbers, as JSON")
        ap.add_argument("--shots", help="a folder for pictures of the screens")
        ap.add_argument("--measure", action="store_true")
        ap.add_argument("--clicks", action="store_true")
        ap.add_argument("--keys", action="store_true", help="type in every field; what Tab can't come to")
        ap.add_argument("--only", default="", help="with --out or --shots: only the screens whose name has this")
        ap.add_argument("--lang", default="en")
        ap.add_argument("--theme", default="dark")
        ap.add_argument("--scale", type=float, default=1.0)
        ap.add_argument("--big", type=float, default=0.0, help="text this many times bigger")
        ap.add_argument("--width", type=int, default=1920)
        ap.add_argument("--height", type=int, default=1080)
        sys.exit(parent(ap.parse_args()))
