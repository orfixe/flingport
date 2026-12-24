# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Typing on the TV: what goes to the TV's own text field, and what the TV says of it.

Text goes through the paired remote into the keyboard the TV has. FlingPort up to 0.13.0 also put
a keyboard of its own on the TV (app.fling.keyboard) for other alphabets than Latin over ADB and
switched the TV to it while typing; forget_tv_keyboard() takes it off a TV that still has it.
"""
from __future__ import annotations

import re

PKG = "app.fling.keyboard"
BRIDGE = "com.google.android.tv.remote.service"   # the remote service's IME: never set by hand


_ZWJ, _KEYCAP, _TAG_END = "\u200d", "\u20e3", "\U000e007f"


def _vs(c: str) -> bool:
    return "\ufe00" <= c <= "\ufe0f"


def _flag(c: str) -> bool:
    return "\U0001f1e6" <= c <= "\U0001f1ff"


def _emoji(c: str) -> bool:
    n = ord(c)
    return (0x1F000 <= n <= 0x1FAFF or 0x2190 <= n <= 0x21FF or 0x2300 <= n <= 0x23FF or 0x25AA <= n <= 0x27BF
            or 0x2900 <= n <= 0x297F or 0x2B00 <= n <= 0x2BFF
            or n in (0xA9, 0xAE, 0x203C, 0x2049, 0x2122, 0x2139, 0x3030, 0x303D, 0x3297, 0x3299))


def back(text: str, end: int) -> int:
    """Where Android's Backspace at `end` leaves the cursor: a whole emoji of several code points goes
    at one press (a family, a skin tone, a flag, a keycap), a combining accent goes alone."""
    i = end - 1
    c = text[i]
    if c == "\n" and i and text[i - 1] == "\r":
        return i - 1
    if _flag(c):
        n = 1
        while i - n >= 0 and _flag(text[i - n]):
            n += 1
        return i - 1 if n % 2 == 0 else i
    if c == _KEYCAP:
        j = i - 1 if i and _vs(text[i - 1]) else i
        return j - 1 if j and text[j - 1] in "0123456789#*" else i
    if c == _TAG_END:
        while i and "\U000e0020" <= text[i - 1] <= "\U000e007e":
            i -= 1
        return i - 1 if i and _emoji(text[i - 1]) else end - 1
    if _vs(c):
        if not i:
            return i
        i -= 1                                       # the sign it belongs to goes with it
        c = text[i]
    if not _emoji(c):
        return i

    def tone(i):                                     # a skin tone goes with its hand
        if "\U0001f3fb" <= text[i] <= "\U0001f3ff":
            j = i - 1 if i and _vs(text[i - 1]) else i
            if j and _emoji(text[j - 1]):
                return j - 1
        return i
    i = tone(i)
    while i >= 2 and text[i - 1] == _ZWJ:
        j = i - 2
        if _vs(text[j]) and j:
            j -= 1
        if not _emoji(text[j]):
            break
        i = tone(j)
    return i


def utf16(text: str) -> int:
    """The length as Qt's fields count it."""
    return len(text) + sum(c > "\uffff" for c in text)


def steps(have: str, want: str) -> list[str]:
    """What the TV's field holds after each Backspace on the way to the part `want` begins with."""
    p, top = 0, min(len(have), len(want))
    while p < top and have[p] == want[p]:
        p += 1
    out, end = [], len(have)
    while end > p:
        end = back(have, end)
        out.append(have[:end])
    return out


def edit(have: str, want: str) -> tuple[int, str]:
    """From the text the TV's field holds to the text wanted: (Backspaces at its end, text to type
    after them). Only the change goes: a TV adds what it is sent at its cursor, so sending the
    whole field each time would make "c", "ca", "cat" into "ccacat"."""
    gone = steps(have, want)
    return len(gone), want[len(gone[-1] if gone else have):]


def clean(text: str) -> str:
    """One line to type: a pasted line break is a space (at the end nothing), never an Enter on the TV."""
    text = re.sub(r"\r\n|[\x00-\x1f\x7f-\x9f\u2028\u2029]", " ", re.sub(r"[\r\n\u2028\u2029]+$", "", text))
    return re.sub(r"[\ud800-\udfff]", "", text)       # half a sign: no TV can be sent it


def adb_parts(text: str) -> list[str]:
    """`input text` reads %s as a space, so a typed "%s" goes in two pieces."""
    return re.sub(r"%(?=s)", "%\0", text).split("\0")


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
