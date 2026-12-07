# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Does Flingport animate: Settings → Appearance → Animations, over the system's own switch.

"motion" in fling.json: "on" (always), "off", or nothing: as in the system. The system's switch is
only ever read. FLING_NO_MOTION in the environment wins over everything.

`on()` is asked each time something is about to move, so both the setting and the system's switch
work without a restart. Windows answers from memory (a few microseconds); on Linux the answer is a
file (KDE) or a small process (GNOME), so there it is kept, and read again in the background."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time

from PyQt6.QtCore import QPointF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QApplication

MODES = ("system", "on", "off")
LINUX_AGE = 10.0                        # seconds an answer is good for on Linux

_mode: str | None = None                # None: not read from fling.json yet
_load = dict                            # fling_app.load_conf, see bind()
_linux: list = [None, 0.0, False]       # answer, when, a re-read is running


def bind(load_conf) -> None:
    global _load
    _load = load_conf


def mode() -> str:
    global _mode
    if _mode is None:
        m = _load().get("motion")
        _mode = m if m in MODES else "system"
    return _mode


def set_mode(m: str) -> None:
    """The setting changed (the caller saves it); works from the next movement on."""
    global _mode
    _mode = m if m in MODES else "system"
    sync_qt()


def forced_off() -> bool:
    return bool(os.environ.get("FLING_NO_MOTION"))


def on() -> bool:
    if forced_off():
        return False
    m = mode()
    return m == "on" or (m == "system" and system())


# ---------------------------------------------------------------- the system's switch (read only)

def system() -> bool:
    """Windows: Settings → Accessibility → Visual effects → Animation effects. KDE: the animation
    speed is not "instant". GNOME and others: enable-animations. Unknown: animations are on."""
    if sys.platform == "win32":
        return _windows()
    if sys.platform.startswith("linux"):
        return _linux_kept()
    return True


def _windows() -> bool:
    try:
        import ctypes
        v = ctypes.c_int(1)
        if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(v), 0):   # SPI_GETCLIENTAREAANIMATION
            return bool(v.value)
    except Exception:
        pass
    return True


def _linux_kept() -> bool:
    if _linux[0] is None:                                   # the first time: wait for it
        _linux[0], _linux[1] = read_linux(), time.monotonic()
    elif time.monotonic() - _linux[1] > LINUX_AGE and not _linux[2]:
        _linux[2] = True

        def again():
            try:
                _linux[0] = read_linux()
            finally:
                _linux[1], _linux[2] = time.monotonic(), False
        threading.Thread(target=again, daemon=True, name="fling-motion").start()
    return _linux[0]


def read_linux(env=None, run=subprocess.run) -> bool:
    env = os.environ if env is None else env
    if "KDE" in env.get("XDG_CURRENT_DESKTOP", "").upper().split(":"):
        home = env.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
        for d in (home, *(env.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":")):
            try:
                with open(os.path.join(d, "kdeglobals"), encoding="utf-8", errors="replace") as f:
                    v = kde_factor(f.read())
            except OSError:
                continue
            if v is not None:
                return v > 0
        return True
    try:
        r = run(["gsettings", "get", "org.gnome.desktop.interface", "enable-animations"],
                capture_output=True, text=True, timeout=2)
        return r.stdout.strip() != "false"
    except Exception:                                       # no gsettings here
        return True


def kde_factor(text: str) -> float | None:
    """[KDE] AnimationDurationFactor of a kdeglobals; 0 is "instant"."""
    group = ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            group = line
        elif group == "[KDE]" and "=" in line:
            k, v = line.split("=", 1)
            if k.split("[")[0].strip() == "AnimationDurationFactor":
                try:
                    return float(v)
                except ValueError:
                    return None
    return None


# ---------------------------------------------------------------- Qt's own effects

_EFFECTS = (Qt.UIEffect.UI_General, Qt.UIEffect.UI_AnimateMenu, Qt.UIEffect.UI_FadeMenu, Qt.UIEffect.UI_AnimateCombo,
            Qt.UIEffect.UI_AnimateTooltip, Qt.UIEffect.UI_FadeTooltip)
_qt_was: dict = {}                      # what Qt itself chose at the start
_qt_set = None


def sync_qt() -> None:
    """Menus, lists and tooltips that Qt fades itself: off with ours. On: as Qt chose at the start;
    a menu that Windows was told not to fade still only fades when the user said "always"."""
    global _qt_set
    if QApplication.instance() is None:
        return
    want = (on(), mode() == "on" and not forced_off())
    if want == _qt_set:
        return
    _qt_set = want
    for e in _EFFECTS:
        was = _qt_was.setdefault(e, QApplication.isEffectEnabled(e))
        QApplication.setEffectEnabled(e, want[1] or (want[0] and was))


def watch(app) -> QTimer:
    """Keeps Qt's own effects in step with the system's switch (ours ask on() each time)."""
    t = QTimer(app, interval=2000)
    t.setTimerType(Qt.TimerType.VeryCoarseTimer)
    t.timeout.connect(sync_qt)
    t.start()
    sync_qt()
    return t


# ---------------------------------------------------------------- "working…" marks

class Beat(QTimer):
    """Drives a "working…" mark. With motion: `step()` at 60 frames a second. Without: the mark
    stands, and one of its three dots is lit in turn — so it still says that work goes on."""
    MOVE_MS, STILL_MS, DOT_S = 16, 200, 0.6

    def __init__(self, owner, step):
        super().__init__(owner)
        self._step, self._t0, self.moving = step, 0.0, True
        self.timeout.connect(self._tick)

    def go(self):
        if not self.isActive():
            self._t0 = time.monotonic()
            self._pace()
            self.start()
            self._step()

    def _pace(self):
        self.moving = on()
        ms = self.MOVE_MS if self.moving else self.STILL_MS
        if self.interval() != ms:
            self.setInterval(ms)

    def _tick(self):
        self._pace()                                        # the switch may change while it runs
        self._step()

    def t(self) -> float:
        return time.monotonic() - self._t0

    def lit(self) -> int:
        return int(self.t() / self.DOT_S) % 3


def paint_dots(p: QPainter, c: QPointF, gap: float, r: float, color: QColor, lit: int) -> None:
    """The still "working…" mark: three dots, the `lit` one full."""
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(3):
        q = QColor(color)
        q.setAlphaF(q.alphaF() * (1.0 if i == lit else 0.35))
        p.setBrush(q)
        p.drawEllipse(QPointF(c.x() + (i - 1) * gap, c.y()), r, r)
