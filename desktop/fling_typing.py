# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Typing on the TV: what goes to the TV's own text field, and what the TV says of it.

Text goes through the paired remote into the keyboard the TV has. Flingport up to 0.13.0 also put
a keyboard of its own on the TV (app.fling.keyboard) for other alphabets than Latin over ADB and
switched the TV to it while typing; forget_tv_keyboard() takes it off a TV that still has it.
"""
from __future__ import annotations

PKG = "app.fling.keyboard"
BRIDGE = "com.google.android.tv.remote.service"   # the remote service's IME: never set by hand


def edit(have: str, want: str) -> tuple[int, str]:
    """From the text the TV's field holds to the text wanted: (characters to delete at its end,
    text to type after them). Only the change goes: a TV adds what it is sent at its cursor, so
    sending the whole field each time would make "c", "ca", "cat" into "ccacat"."""
    p, top = 0, min(len(have), len(want))
    while p < top and have[p] == want[p]:
        p += 1
    return len(have) - p, want[p:]


def masked(value: str) -> bool:
    """The TV sent dots in place of the field's text (some password fields): not text to show,
    to compare with or to type again."""
    return bool(value) and not value.strip("•●∙·*")


def is_password(input_type: int) -> bool:
    """Android's inputType of the TV's field (the remote service passes it on): a password?"""
    cls, var = input_type & 0x0F, input_type & 0xFF0
    return (cls == 1 and var in (0x80, 0x90, 0xE0)) or (cls == 2 and var == 0x10)


def forget_tv_keyboard(adb) -> bool:
    """Takes the old keyboard off the TV. `adb(args, timeout)` runs `adb -s <tv> …` and returns a
    CompletedProcess. False: this TV has none. If it was left as the TV's keyboard, the TV's first
    ordinary one is chosen before it goes."""
    def sh(cmd: str, t: float = 8) -> str:
        r = adb(["shell", cmd], t)
        return (r.stdout or "") + (r.stderr or "")

    if f"package:{PKG}" not in [l.strip() for l in sh(f"pm list packages {PKG}").splitlines()]:
        return False
    if sh("settings get secure default_input_method").strip().startswith(PKG + "/"):
        ids = [l.strip() for l in sh("ime list -s").splitlines()]
        own = next((i for i in ids if i and not i.startswith(PKG + "/") and not i.startswith(BRIDGE)), "")
        if own:
            sh(f"ime set {own}")
    adb(["uninstall", PKG], 30)
    return True
