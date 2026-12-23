# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Volume keys for a TV that tells no level: "−", "Mute", "+". No slider and no number: nothing
there may look like a level or like "the sound is off", because neither is known."""
from __future__ import annotations

import time

from PyQt6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

F = None          # the fling_app module (bind)


def bind(mod) -> None:
    global F
    F = mod


class Hold:
    """A volume key held down, on any button with auto-repeat: the first press always goes; a repeat
    only while the presses before it are through, and only to the TV the key was pressed for.
    Otherwise a slow TV got them all after the key was let go and went on getting louder."""

    def __init__(self, state, button, code: int):
        self.state, self.b, self.code = state, button, code
        self.dev, self.at = None, 0.0
        button.pressed.connect(self._press)
        button.released.connect(self._release)

    def _press(self):
        now, dev = time.monotonic(), self.state.device
        # no "released" comes for a button hidden while held: an old press is not this one's start
        again = self.dev is not None and now - self.at < 1.0
        self.at = now
        if again:
            if dev is not self.dev:
                self.b.setDown(False)                # another TV was chosen under the finger
                return
            if self.state.tva.keys_busy():
                return
        self.dev = dev
        self.state.tv_key(self.code)

    def _release(self):
        if not self.b.isDown():                      # still down: Qt's own pause between two repeats
            self.dev = None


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
    return w
