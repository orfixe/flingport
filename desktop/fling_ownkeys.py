# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Apps on the TV that draw a keyboard of their own (YouTube, Kinopoisk): Android knows of no field there, so only
a-z, A-Z, 0-9 and the space reach them as typed text. Any other line goes, on Enter only, as a search link (YouTube) or by
pressing the letters on the app's own keyboard, found on the screen over ADB (uiautomator). Every press is of a key that
was read just before; at the first surprise it stops. Nothing here writes the line anywhere."""
from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from urllib.parse import quote

YOUTUBE = "com.google.android.youtube.tv"
YOUTUBES = (YOUTUBE, "com.google.android.youtube.tvkids", "com.google.android.youtube.tvmusic")
KNOWN = (*YOUTUBES, "ru.kinopoisk.tv", "ru.kinopoisk")      # own keyboards from the start: no wait for a field
LIVE = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ")     # the app writes them small
SIDE, OK = {"up": 19, "down": 20, "left": 21, "right": 22}, 23
FRONT = "dumpsys window | grep mCurrentFocus"
READ = f"{FRONT}; uiautomator dump /dev/tty; echo; {FRONT}"
FIELD = f"{FRONT}; dumpsys input_method | grep -E 'mInputShown|inputType='"
SPACE = {"пробел", "space", "␣", "⎵", "spacebar", "space bar"}
# the same words as on Android (OwnKeys.java)
TO_RU = {"рус", "ру", "ru", "rus", "абв", "абвг", "йцу", "русский", "русская", "русская раскладка", "russian", "кириллица"}
TO_EN = {"eng", "en", "англ", "lat", "лат", "abc", "abcd", "qwe", "english", "английский", "английская раскладка", "latin", "латиница"}
TO_123 = {"123", "?123", "&123", "!?123", "123#", "#+=", "!#1", "12#", "!123", "#123", "123?", "?!", "цифры", "символы",
          "цифры и символы", "digits", "numbers", "symbols"}
TO_NEXT = {"ru/en", "en/ru", "рус/eng", "рус/лат", "eng/рус", "рус/англ", "англ/рус", "ru|en", "en|ru", "сменить язык клавиатуры",
           "switch keyboard language", "язык", "сменить язык", "смена языка", "раскладка", "сменить раскладку", "language",
           "switch language", "change language", "🌐"}


def plain(text: str) -> bool:
    """These arrive in an app with its own keyboard; signs and other alphabets don't."""
    return LIVE.issuperset(text)


def search_link(line: str) -> str:
    return "https://www.youtube.com/results?search_query=" + quote(line, safe="")


def view_args(link: str, pkg: str) -> list[str]:
    """`adb shell` gives the TV's sh one line: the link is letters, digits, % . - _ ~ and is quoted all the same."""
    return ["shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", "'" + link.replace("'", "%27") + "'", "-p", pkg]


def front(text: str) -> str:
    m = re.search(r"mCurrentFocus=.*?([\w.]+/[\w.$]+)", text or "")
    return m[1] if m else ""


def no_field(text: str) -> bool | None:
    """From FIELD: the app in front has no field Android knows of. None: this TV doesn't say."""
    shown, kind = re.search(r"mInputShown=(\w+)", text or ""), re.search(r"inputType=0x([0-9a-fA-F]+)", text or "")
    return None if not shown or not kind else shown[1] == "false" and int(kind[1], 16) == 0


class Key:
    def __init__(self, label, box, touch, focused):
        self.label, self.box, self.touch, self.focused = label, box, touch, focused
        self.x, self.y = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2

    def holds(self, k) -> bool:
        return self.box[0] <= k.x <= self.box[2] and self.box[1] <= k.y <= self.box[3]


class Screen:
    """One read of the screen: the keys on it, by what is written on them."""
    def __init__(self, xml: str):
        root = ET.fromstring(xml)
        up = {c: p for p in root.iter() for c in p}
        self.password = any(n.get("password") == "true" for n in root.iter("node"))
        boxes = {n: b for n in root.iter("node") if (b := self._box(n))}
        wide = max((b[2] for b in boxes.values()), default=0)
        high = max((b[3] for b in boxes.values()), default=0)
        told: dict = {}                                   # node -> the labels in it and below it
        for n in root.iter("node"):
            for s in self._labels(n):
                a = n
                while a is not None:
                    told.setdefault(a, set()).add(s.casefold())
                    a = up.get(a)
        keys, self.texts = [], []
        for n, box in boxes.items():
            names = self._labels(n)
            self.texts += [(n.get("text") or "", box)]
            if not names or not (0 <= box[0] < box[2] <= wide and 0 <= box[1] < box[3] <= high):
                continue
            k = n                                          # the letter may stand on a child of the key
            while (p := up.get(k)) is not None and p in boxes and told[p] == told[n] and "true" not in (
                    k.get("clickable"), k.get("focusable")):
                k = p
            if "true" not in (k.get("clickable"), k.get("focusable")):
                k = n
            near = [k, *k.iter("node")]
            for name in names:
                keys.append(Key(name, boxes[k], k.get("clickable") == "true" and k.get("enabled") != "false",
                                any(m.get("focused") == "true" for m in near)))
        self.keys: list[Key] = []
        for k in keys:                                     # text and description, a key and its letter: one key
            if not any(o.label == k.label and (o.holds(k) and k.holds(o)) for o in self.keys):
                self.keys.append(k)
        self.letters = self._block([k for k in self.keys if len(k.label) == 1 and k.label.isalnum()])
        if len(self.letters) >= 8:
            w = max(k.box[2] - k.box[0] for k in self.letters) * 3
            h = max(k.box[3] - k.box[1] for k in self.letters) * 2
            self.area = (min(k.x for k in self.letters) - w, min(k.y for k in self.letters) - h,
                         max(k.x for k in self.letters) + w, max(k.y for k in self.letters) + h)
        else:
            self.area = None                               # no keyboard to be read

    @staticmethod
    def _block(letters) -> list:
        """The letters that stand together: a lone "А" elsewhere on the screen (a profile, a rating) is no key."""
        best, left = [], list(letters)
        while left:
            group, i = [left.pop()], 0
            while i < len(group):
                k, i = group[i], i + 1
                w, h = 2.5 * (k.box[2] - k.box[0]), 2.5 * (k.box[3] - k.box[1])
                near = [o for o in left if abs(o.x - k.x) <= w and abs(o.y - k.y) <= h]
                group += near
                left = [o for o in left if o not in near]
            best = max(best, group, key=len)
        return best

    @staticmethod
    def _box(n):
        m = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", n.get("bounds") or "")
        return tuple(map(int, m.groups())) if m else None

    @staticmethod
    def _labels(n) -> set:
        return {" " if s == " " else s.strip() for s in (n.get("text") or "", n.get("content-desc") or "") if s == " " or s.strip()}

    def _near(self, k) -> bool:
        a = self.area
        return a is not None and a[0] <= k.x <= a[2] and a[1] <= k.y <= a[3]

    def find(self, ch: str):
        """The key of a character, whatever its case: None, there is none; False, two alike."""
        if ch == " ":
            hit = [k for k in self.keys if (k.label == " " or k.label.casefold() in SPACE) and self._near(k)]
        else:
            hit = [k for k in self.keys if len(k.label) == 1 and k.label.casefold() == ch.casefold() and self._near(k)]
        return self._one(hit)

    def switch(self, names: set):
        return self._one([k for k in self.keys if k.label.casefold() in names and self._near(k)])

    @staticmethod
    def _one(hit):
        spots = []
        for k in hit:
            if not any(o.holds(k) and k.holds(o) for o in spots):
                spots.append(k)
        return None if not spots else spots[0] if len(spots) == 1 else False

    def focus(self):
        got = self._one([k for k in self.keys if k.focused and self._near(k)])
        return got or None

    def shows(self, line: str) -> bool:
        s = line.strip().casefold()
        return len(s) > 1 and any(t.strip().casefold() == s for t, _ in self.texts)


def kind(ch: str) -> str:
    return "ru" if "а" <= ch.lower() <= "я" or ch.lower() == "ё" else "en" if "a" <= ch.lower() <= "z" else "123"


class Halt(Exception):
    """Why it stopped: password, alike, unread, moved, letter (ё, say), missing, still, stopped."""


class Presser:
    """Presses a line on the app's own keyboard. `sh(command, timeout)` runs one line in the TV's shell and gives
    (exit code, text); `alive()`: still wanted, for this TV. `typed` is how much of the line was pressed."""
    WAIT, WALK_S, STEPS = 0.4, 180.0, 40

    def __init__(self, sh, pkg: str, alive=lambda: True, sleep=time.sleep):
        self.sh, self.pkg, self.alive, self.sleep = sh, pkg, alive, sleep
        self.window, self.typed, self.no_space = "", 0, False

    def _run(self, command, timeout=12):
        if not self.alive():
            raise Halt("stopped")
        rc, out = self.sh(command, timeout)
        if rc != 0:
            raise Halt("unread")
        return out

    def read(self) -> Screen:
        out = self._run(READ, 20)
        a, b = out.find("<?xml"), out.rfind("</hierarchy>")
        if a < 0 or b < 0:
            raise Halt("unread")
        one, two = front(out[:a]), front(out[b:])
        if not one or one != two or one.split("/")[0] != self.pkg or self.window and one != self.window:
            raise Halt("moved")
        self.window = one
        try:
            s = Screen(out[a:b + 12])
        except ET.ParseError:
            raise Halt("unread") from None
        if s.password:
            raise Halt("password")
        if s.area is None:
            raise Halt("unread")
        return s

    def _checked(self, command):
        """One press, and what stands in front after it."""
        if front(self._run(f"{command}; {FRONT}")) != self.window:
            raise Halt("moved")

    def press(self, s: Screen, key: Key, again) -> Screen:
        """`again(screen)` finds the same key on a newer read. Gives the newest read."""
        if key.touch:
            self._checked(f"input tap {key.x} {key.y}")
            return s
        wall = False                                       # up / down led nowhere here: a short row beside it
        for _ in range(self.STEPS):                        # no touch: the arrows, from the key that has the focus
            at = s.focus()
            if at is None:
                raise Halt("still")
            if at.box == key.box:
                break
            dx, dy = key.x - at.x, key.y - at.y
            row = (at.box[3] - at.box[1]) / 2
            side = ("down" if dy > 0 else "up") if abs(dy) > row and not wall else ("right" if dx > 0 else "left")
            self._checked(f"input keyevent {SIDE[side]}")
            s = self.read()
            now, key = s.focus(), again(s)
            if not now or not key:
                raise Halt("still")
            nx, ny = key.x - now.x, key.y - now.y
            if side in ("up", "down") and now.box == at.box and dx:
                wall = True                                # nothing moved: along the row first
                continue
            if abs(ny) >= abs(dy) if side in ("up", "down") else abs(nx) >= abs(dx) or abs(ny - dy) > row:
                raise Halt("still")                        # not where the arrow should have led
            wall = False
        else:
            raise Halt("still")
        self._checked(f"input keyevent {OK}")
        return self.read()

    def _page(self, s: Screen, ch: str):
        """The read on which `ch` has its key, after the switch key (each pressed once); None: no such key."""
        tried = []
        while True:
            key = s.find(ch)
            if key is False:
                raise Halt("alike")
            if key:
                return s
            want = kind(ch)
            digits = not any(k.label.isalpha() for k in s.letters)
            ways = {"ru": (TO_RU, TO_NEXT), "en": (TO_EN, TO_NEXT), "123": (TO_123,)}[want]
            if digits and want != "123":                   # back to the letters first, whichever they are
                ways = (*ways, TO_EN | TO_RU)
            elif any(kind(k.label) == want for k in s.letters if k.label.isalpha() == ch.isalpha()) and ch.isalnum():
                return None                                # the right page, and it isn't there (ё)
            for names in ways:
                if names in tried:
                    continue
                k = s.switch(names)
                if k is False:
                    raise Halt("alike")
                if k:
                    break
            else:
                return None
            tried.append(names)
            old = {o.label for o in s.keys}
            s = self.press(s, k, lambda n, names=names: n.switch(names))
            for _ in range(3):                             # it redraws
                self.sleep(self.WAIT)
                s = self.read()
                if {o.label for o in s.keys} != old:
                    break

    def line(self, text: str) -> str:
        """"done": the TV's screen shows the line; "check": pressed, and the screen doesn't say. Else Halt."""
        end = time.monotonic() + self.WALK_S
        s, seen = self.read(), set()
        for i, ch in enumerate(text):
            if time.monotonic() > end:
                raise Halt("still")
            if ch == " " and s.find(ch) is None and i + 1 < len(text):       # it may stand on the next letter's page
                s = self._page(s, text[i + 1]) or s
            if ch == " " and s.find(ch) is None:
                self.no_space, self.typed = True, i + 1
                continue
            s = self._page(s, ch)
            if s is None:
                raise Halt("letter" if ch.isalpha() else "missing")
            page = kind(ch) if ch != " " else ""
            if page and page not in seen:                  # all this page has to give, before its first letter
                seen.add(page)
                for c in text[i:]:
                    if c != " " and c.isalnum() and kind(c) == page and not s.find(c):
                        raise Halt("alike" if s.find(c) is False else "letter" if c.isalpha() else "missing")
            s = self.press(s, s.find(ch), lambda n, ch=ch: n.find(ch))
            self.typed = i + 1
        self.sleep(self.WAIT)
        try:
            return "done" if not self.no_space and self.read().shows(text) else "check"
        except Halt:
            return "check"
