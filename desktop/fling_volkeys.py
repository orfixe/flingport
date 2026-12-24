# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Keys that may be held down (Key), and the volume keys for a TV that tells no level: "−", "Mute",
"+". No slider and no number: nothing there may look like a level or like "the sound is off",
because neither is known."""
from __future__ import annotations

import time

from PyQt6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

F = None          # the fling_app module (bind)


def bind(mod) -> None:
    global F
    F = mod


def behind(state) -> bool:
    """Keys pressed before are still on their way to the TV: its link is down or it is slow."""
    if state.tva.keys_busy():
        return True
    if F.SV.is_sv(state.device) or not state.tv_paired:
        return False                                 # their own queues say it (above; ADB drops repeats itself)
    atv = state.atv
    return not (atv.connected and atv.host == state.ip) and not state.adb_ok()


def mute_way(s) -> str:
    """How the sound of the chosen TV goes off and on again, whatever is known of its level: "key" (its remote, ADB,
    its own network remote, the TV behind the box), "cast" (the Cast mute), "" (no way now, mute_why)."""
    if not s.device:
        return ""
    if F.SV.is_sv(s.device):
        return "" if F.CAPS.state(s, "mute") == "no" else "key"
    if s.remote_ready or s.tva.takes() is True:
        return "key"
    if s.tva.keys_only() is not True and F.CAPS.state(s, "cast") != "no":
        return "cast"                                # not when the TV is heard and the box only passes its keys on
    return "key" if s.atv.may_try(s.ip) is True else ""


def mute_why(s) -> str:
    """Why there is no mute, in words; "" when there is one."""
    if not s.device or mute_way(s):
        return ""
    return F.SV.NO_KEY if F.SV.is_sv(s.device) else UNPAIRED


UNPAIRED = "Пульт не связан. Нажмите «Подключить» и введите код с экрана ТВ."


def told_muted(s) -> bool:
    """The chosen device itself says that its sound is off."""
    v = s.tv_volume if s.tv_paired else None
    return bool(v.get("muted")) if v and v.get("max") else (s.status or {}).get("muted") is True


def box_muted(s) -> bool:
    """The box was muted here before FlingPort knew the TV behind it: the next press is for the box again."""
    ip = getattr(s, "_muted_box", None)
    return ip is not None and ip == s.ip and told_muted(s)


def dress(b, s, tip: str) -> None:
    """A mute button: off with the reason when this TV has no mute."""
    why = mute_why(s)
    b.setEnabled(not why)
    b.setToolTip(F.tr(why or tip))
    b.setAccessibleDescription(F.tr(why))


class Key:
    """A TV key that may be held (an arrow, a channel, the volume): the first press always goes; a
    repeat only while the presses before it are through, and only to the TV the key was pressed for.
    Otherwise a slow TV got them all after the key was let go, and a TV chosen meanwhile got the
    rest of them."""

    def __init__(self, state, code: int):
        self.state, self.code = state, code
        self.dev, self.at = None, 0.0

    def __call__(self) -> bool:
        """A press, or the button's own repeat of it. False: another TV was chosen under the finger."""
        now = time.monotonic()
        # no "released" comes for a button hidden while held: an old press is not this one's start
        return self.press(self.dev is not None and now - self.at < 1.0)

    def press(self, again: bool) -> bool:
        self.at = time.monotonic()
        ip = (self.state.device or {}).get("ip")
        if again:
            if self.dev is None or ip != self.dev:
                return False
            if behind(self.state):
                return True
        self.dev = ip
        self.state.tv_key(self.code)
        return True

    def let_go(self):
        self.dev = None


HELD = (19, 20, 21, 22, 24, 25, 166, 167)            # the arrows, the volume, the channels


def key(state, code: int):
    """What a button of this TV key does when pressed: a Key where holding it makes sense."""
    return Key(state, code) if code in HELD else (lambda: state.tv_key(code))


class Hold(Key):
    """A Key on any button with auto-repeat."""

    def __init__(self, state, button, code: int):
        super().__init__(state, code)
        self.b = button
        button.pressed.connect(self._press)
        button.released.connect(self._release)

    def _press(self):
        if not self():
            self.b.setDown(False)                    # it doesn't go on repeating to the other TV

    def _release(self):
        if not self.b.isDown():                      # still down: Qt's own pause between two repeats
            self.let_go()


def row(state) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(8)
    wide = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def step(sign, name, key):
        b = F.Pill("dot", sign, lambda: None)
        b.setIcon(F.QIcon())
        b.setFont(F.font(15, F.QFont.Weight.DemiBold))
        b.setSizePolicy(wide)
        b.setMinimumWidth(48)
        b.setAccessibleName(F.tr(name))
        b.setToolTip(F.tr(name))
        b.setAutoRepeat(True)
        b.setAutoRepeatDelay(350)
        b.setAutoRepeatInterval(110)
        b.hold = Hold(state, b, F.KEY[key])
        lay.addWidget(b, 1)
        return b

    w.down = step("−", "Тише", "vol_down")
    # the word makes it something to press; the crossed speaker alone read as "the sound is off"
    w.mute = F.Pill("spk_slash", " " + F.tr("Без звука"), lambda: state.tv_key(F.KEY["mute"]))
    w.mute.setAccessibleName(F.tr("Без звука"))
    lay.addWidget(w.mute)
    w.up = step("+", "Громче", "vol_up")
    w.sync = lambda: dress(w.mute, state, "")
    return w
