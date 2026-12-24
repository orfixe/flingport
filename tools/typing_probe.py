#!/usr/bin/env python3
# Sends letters and Backspace only: no volume, no mute, no playback, no app start, no OK or Enter, no other keyboard.
# Only --own-keyboard with --search LINE does more: in YouTube it opens the search results for LINE (plays nothing);
# in another app it presses LINE's letters on that app's own keyboard (taps, or the arrows and OK on a letter).
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Types a set of strings into the text field that already has the focus on a real Android / Google TV, the way
FlingPort does (State.tv_typed, State.tv_text), reads back what the TV has, and takes its own text away again.

  python tools/typing_probe.py --serial 192.0.2.10:5555 --ip 192.0.2.10 --profile DIR

First, by hand: open an empty search field on the TV and leave the cursor in it. The probe opens nothing. It stops
when no field is open, the field holds text, or it is a password.
--profile  a folder of its own with a paired FlingPort profile (what APPDATA would hold: DIR\\Fling). Never the one in
           use. Without it there is no pairing, and only the ADB way (Latin letters) is tried, in an empty temporary one.
--own-keyboard  for an app that draws its own keyboard (YouTube, Kinopoisk), its search open and EMPTY, over the paired
           remote: only a-z, 0-9 and the space may leave, a Backspace never more often than letters were typed. Then
           the app's keyboard is read, not pressed. Look at the TV: the line has to be empty at the end.
--search LINE   with it, at the end: FlingPort's Enter for LINE (see the top of this file).
Every key passes a gate: anything but Backspace is stopped and counted as a failure. Read over ADB: the window in
front, the keyboard chosen, the field on the screen (uiautomator). Takes about a minute. Exit code 0: all as typed."""
import argparse
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from unittest import mock

LIMIT_S = 55
STRINGS = ["Ёжик 42", "Привет, TV!", "abc где def", '"a" «б» - & % %s', "é e\u0301 ñ й",
           "👍🏽 👨\u200d👩\u200d👧 🇫🇮 ❤\ufe0f", "שלום 12", "مرحبا"]
LATIN = ["Hello TV 42", "\"a\" - & % %s it's"]
DEL = 67


class Stop(Exception):
    pass


class Box:
    """Reads the TV over ADB. Nothing here changes it."""
    def __init__(self, adb, serial, run=subprocess.run):
        self.adb, self.serial, self.run = adb, serial, run

    def sh(self, *args, timeout=12) -> str:
        r = self.run([self.adb, "-s", self.serial, "exec-out", *args], capture_output=True, timeout=timeout)
        return (r.stdout or b"").decode("utf-8", "replace")

    def front(self) -> str:
        m = re.search(r"mCurrentFocus=.*?(\S+/\S+?)\}", self.sh("dumpsys", "window"))
        return m[1] if m else ""

    def keyboard(self) -> str:
        return self.sh("settings", "get", "secure", "default_input_method").strip()

    def field(self):
        """(text, is it a password) of the field with the focus on the screen; None: there is none, or no answer."""
        out = self.sh("uiautomator", "dump", "/dev/tty")
        a, b = out.find("<?xml"), out.rfind("</hierarchy>")
        if a < 0 or b < 0:
            return None
        try:
            root = ET.fromstring(out[a:b + 12].encode("utf-8", "replace"))
        except ET.ParseError:
            return None
        for n in root.iter("node"):
            if n.get("focused") == "true" and (n.get("class") or "").endswith("EditText"):
                text = n.get("text") or ""
                return ("" if text and text == n.get("hint") else text), n.get("password") == "true"
        return None


class Gate:
    """In front of the session with the TV: letters and Backspace pass, anything else is stopped."""
    def __init__(self):
        self.stopped, self.links = [], None             # links: a list, once one may pass
        self.sent = []

    def wrap(self, r):
        key, gate = r.send_key_command, self

        def send_key_command(code, direction=None):
            if str(code) != str(DEL):
                gate.stopped.append(f"key {code}")
                return None
            gate.sent.append(DEL)
            return key(code) if direction is None else key(code, direction)
        text, launch = r.send_text, getattr(r, "send_launch_app_command", None)

        def send_text(s):
            gate.sent.append(s)
            return text(s)

        def send_launch_app_command(link):
            if gate.links is None or not link.startswith("https://www.youtube.com/results?search_query="):
                gate.stopped.append("send_launch_app_command")
                return None
            gate.links.append(link)
            return launch(link)
        r.send_key_command, r.send_text, r.send_launch_app_command = send_key_command, send_text, send_launch_app_command
        r.start_voice = lambda *a, **k: gate.stopped.append("start_voice")
        return r


def say(*a):
    print(*a, flush=True)


def spin(app, until, sec):
    end = time.monotonic() + sec
    while time.monotonic() < end:
        app.processEvents()
        if until():
            return True
        time.sleep(0.003)
    return bool(until())


def guards(A, gate, adb):
    """State with its way to the TV through the gate, and nothing it does by itself."""
    make = A.ATV._make
    quiet = {"refresh": None, "check_online": None, "scan": None, "poll_tvm": None}
    return [mock.patch.object(A.ATV, "_make", lambda self, host, key: gate.wrap(make(self, host, key))),
            mock.patch.object(A, "adb_cmd", adb), mock.patch.object(A, "_ADB", None),
            mock.patch.object(A.P, "adb_available", lambda *a: False),
            mock.patch.object(A, "catt_run", lambda *a, **k: ""),
            *[mock.patch.object(A.State, n, lambda self, *a, _r=r, **k: _r) for n, r in quiet.items() if hasattr(A.State, n)]]


def probe_own(A, app, box, ip, search=None) -> int:
    """An app with its own keyboard: what may go there, and nothing else."""
    gate, bad = Gate(), []
    OWN, pressing = A.OWN, [False]

    def check(name, ok, what=""):
        if not ok:
            bad.append(name)
        say("PASS " if ok else "FAIL ", name + (": " + what if what else ""))

    def adb(_ip, args, timeout=20):
        cmd = args[1] if len(args) == 2 and args[0] == "shell" else ""
        if not (cmd in (OWN.READ, OWN.FIELD) or pressing[0] and re.fullmatch(
                r"input (tap \d+ \d+|keyevent (19|20|21|22|23)); " + re.escape(OWN.FRONT), cmd)):
            words = " ".join(args)
            if re.search(r"\b(input|am|monkey|svc|put|media|reboot|pm|start|set-\w+)\b", words):
                gate.stopped.append("adb " + words[:40])         # FlingPort's own reads (volume, HDMI) are only refused
            return subprocess.CompletedProcess(args, 1, "", "stopped by the probe")
        return box.run([box.adb, "-s", box.serial, *args], capture_output=True, text=True, timeout=timeout,
                       encoding="utf-8", errors="replace")
    front = box.front()
    say("in front:", front or "?")
    patches = guards(A, gate, adb)
    for p in patches:
        p.start()
    s = A.State()
    try:
        s.device = {"ip": ip, "name": "TV", "model": "Google TV"}
        s.atv._target = ip
        s.adb_ok = lambda *a: pressing[0]
        s.atv.connect(ip)
        if not spin(app, lambda: s.atv.connected, 15):
            raise Stop("no session with the TV: not paired in this profile, or off")
        spin(app, lambda: s.tv_field is not None, 1.5)
        pkg = s.own_app()
        if not pkg:
            raise Stop("the TV reports an ordinary field here, or no app: run it without --own-keyboard")
        if front and front.split("/")[0] != pkg:
            raise Stop(f"the remote says {pkg} is in front, ADB says {front}")
        say("its own keyboard:", pkg, "· in the list from the start" if pkg in OWN.KNOWN else "")

        def to(text):
            s.tv_typed(text)
            spin(app, lambda: s.atv._seen == s.atv._typed and not s.atv._pumping(), 3)
            spin(app, lambda: False, 0.15)
        for i in range(1, 7):
            to("abc 12"[:i])
        check("Latin letters, digits, the space", "".join(x for x in gate.sent if x != DEL) == "abc 12")
        n = len(gate.sent)
        for t in ("abc 12г", "abc 12где", "abc 12где-", "abc 12Ж"):
            to(t)
        check("Cyrillic and signs stay on the computer", len(gate.sent) == n)
        spin(app, lambda: False, 3)
        say("LOOK  the TV's line has to read: abc 12   (3 s)")
        try:
            shows = OWN.Presser(lambda c, t: (lambda r: (r.returncode, r.stdout or ""))(adb(ip, ["shell", c], t)), pkg).read()
            pages = {OWN.kind(k.label) for k in shows.letters}
            say("its keyboard on the screen:", len(shows.letters), "letters and digits, pages", *sorted(pages), "·",
                "takes touch" if all(k.touch for k in shows.letters) else "no touch, arrows",
                "· focus on a key" if shows.focus() else "· focus not on a key",
                "· space" if shows.find(" ") else "· no space key found",
                "· switches: " + " ".join(k.label for k in shows.keys if k.label.casefold() in
                                          OWN.TO_RU | OWN.TO_EN | OWN.TO_123 | OWN.TO_NEXT))
            say("the line can be read there:", "yes" if shows.shows("abc 12") else "no")
        except OWN.Halt as e:
            say("its keyboard on the screen: not to be read:", e)
        for i in range(5, -1, -1):
            to("abc 12"[:i])
        for _ in range(3):                                   # Backspace on the empty line would close the app
            to("")
        check("Backspaces", gate.sent.count(DEL) == 6, f"{gate.sent.count(DEL)} for 6 letters")
        check("the same window in front", box.front() == front)
        if search:
            pressing[0], gate.links = True, []
            to(search)
            s.tv_type_enter()
            at = time.monotonic()
            spin(app, lambda: bool(s.own_said) and s._own_job is None, 200)
            say(f"FlingPort says after {time.monotonic() - at:.1f} s:", s.own_said or "nothing")
            check("the search line handled", bool(s.own_said) and s.own_said in (s.LOOK, "Набрано на ТВ."))
            say("LOOK  the TV has to show", "the results for the line" if gate.links else "the line in its search")
    finally:
        s.own_stop()
        s.atv.close()
        for p in reversed(patches):
            p.stop()
    if gate.stopped:
        bad.append("other commands")
        say("FAIL  stopped before the TV:", ", ".join(gate.stopped))
    else:
        say("other remote commands: none")
    say("result:", "FAIL " + "; ".join(bad) if bad else "PASS, as far as it can be read; the LOOK lines are for the eye")
    return 1 if bad else 0


def probe(A, app, box, ip, paired) -> int:
    gate, bad, delays, heard = Gate(), [], [], []
    t_end = time.monotonic() + LIMIT_S
    front, ime = box.front(), box.keyboard()
    say("in front:", front or "?", "· keyboard:", ime or "?")
    on_screen = box.field()
    if on_screen and on_screen[1]:
        raise Stop("the field is a password: open an ordinary search field")
    if on_screen and on_screen[0]:
        raise Stop("the field holds text (or a hint this TV gives as text): clear it by hand first")
    if on_screen is None and not paired:
        raise Stop("no text field with the focus on the TV")

    def adb_text(_ip, args, timeout=20):                     # State's only way to the TV over ADB: letters
        if list(args) == ["shell", A.OWN.FIELD]:             # reads only
            return subprocess.CompletedProcess(args, 0, "", "")
        if list(args[:3]) != ["shell", "input", "text"]:
            gate.stopped.append("adb " + " ".join(args[:3]))
            return subprocess.CompletedProcess(args, 1, "", "stopped by the probe")
        return subprocess.run([box.adb, "-s", box.serial, *args], capture_output=True, text=True, timeout=timeout,
                              encoding="utf-8", errors="replace")

    def tap(_proto, m):
        for f in ("remote_ime_show_request", "remote_ime_key_inject"):
            if m.HasField(f):
                x = getattr(m, f)
                st = x.remote_text_field_status if f == "remote_ime_show_request" else x.text_field_status
                heard.append((time.monotonic(), st.value))
    patches = guards(A, gate, adb_text)
    for p in patches:
        p.start()
    s = A.State()
    typed_any = False
    try:
        s.device = next((d for d in s.devices if d.get("ip") == ip), None) or {"ip": ip, "name": "TV", "model": "Google TV"}
        s.atv._target = ip
        A._tap_remote_messages(tap)
        errors = []
        s.atv.error.connect(errors.append)

        def screen(want):
            """The field on the screen once it reads `want`, or what it reads after two looks."""
            got = None
            for _ in range(2):
                got = box.field()
                if got and got[0] == want:
                    break
            return got[0] if got else None

        def check(name, want, seen, by):
            ok = seen == want
            if not ok:
                bad.append(name)
            say(f"{'PASS' if ok else 'FAIL'}  {name}: " + (f"{len(want)} signs, by {by}" if ok else
                                                            f"wanted {ascii(want)}, the TV has "
                                                            + (ascii(seen) if seen is not None else "nothing readable")))

        if paired:
            s.atv.connect(ip)
            if not spin(app, lambda: s.atv.connected, 15):
                raise Stop("no session with the TV: " + (errors[-1] if errors else "not paired in this profile, or off"))
            spin(app, lambda: s.tv_field is not None, 2)
            f = s.tv_field
            if f and (f.get("password") or f.get("value")):
                raise Stop("the TV says the field is a password or holds text")
            if f is None and on_screen is None:
                raise Stop("no text field is open on the TV")
            say("the TV reports its field:", "yes" if f else "no, the screen is read instead")
            settled = lambda: s.atv._seen == s.atv._typed and not s.atv._pumping() \
                and (s.atv._silent or s.atv._opaque or not s.atv._due)  # noqa: E731

            def to(text, sec=4.0):
                nonlocal typed_any
                typed_any = True
                at = time.monotonic()
                if not s.tv_typed(text):
                    raise Stop("the paired remote can't type now")
                spin(app, settled, sec)
                hit = next((t for t, v in heard if t >= at and v == text), None)
                if hit is not None:
                    delays.append((hit - at) * 1000)
                return hit is not None

            cases = [(f"string {i}", [w], w) for i, w in enumerate(STRINGS, 1)]
            first = "Привет, мир"
            cases.insert(1, ("letter by letter", [first[:i] for i in range(1, len(first) + 1)], first))
            cases.insert(2, ("a word put in the middle", [first, "Привет, TV мир"], "Привет, TV мир"))
            for name, ways, want in cases:
                if time.monotonic() > t_end - 6:
                    say(f"SKIP  {name}: out of time")
                    bad.append(name + " (not reached)")
                    continue
                told = False
                for w in ways:
                    told = to(w)
                seen, by = screen(want), "the screen"
                if seen is None and told:                    # the app draws its own field: the TV's own word
                    seen, by = want, "the TV's report"
                check(name, want, seen, by)
                to("")
                if s.tv_field is None and s.atv._have:
                    raise Stop("the field closed: nothing more is deleted")
            if time.monotonic() < t_end - 4:                 # the Send way: one line, once
                typed_any = True
                at = time.monotonic()
                s.tv_text("abc где")
                spin(app, lambda: any(t >= at and v == "abc где" for t, v in heard), 3)
                check("one line at once", "abc где", screen("abc где"), "the screen")
                if not any(t >= at for t, _ in heard):       # the TV reports nothing: tell the count what to delete
                    s.atv.loop.call_soon_threadsafe(setattr, s.atv, "_have", "abc где")
                to("")
        else:
            s.adb_ok = lambda: True
            typed = 0
            for name, want in ((f"ADB, string {i}", w) for i, w in enumerate(LATIN, 1)):
                done = []
                s.bg = lambda fn, cb=None, own=False: done.append(fn())
                typed_any, typed = True, len(want)
                s.tv_text(want)
                check(name, want, screen(want), "the screen")
                box.run([box.adb, "-s", box.serial, "shell", "input", "keyevent", *[str(DEL)] * typed],
                        capture_output=True, timeout=20)
            if s.last_error:
                say("said:", s.last_error)
        left = box.field()
        if left and left[0]:
            bad.append("own text left in the field")
            say("FAIL  the field is not empty at the end")
        else:
            say("own text taken away:", "yes" if left else "the field can't be read, look at the TV")
    finally:
        if paired and typed_any and s.atv.connected and s.atv._have and s.tv_field is not None:
            s.tv_typed("")
            spin(app, lambda: not s.atv._pumping() and not s.atv._have, 3)
        s.atv.close()
        if tap in A._REMOTE_TAPS:
            A._REMOTE_TAPS.remove(tap)
        for p in reversed(patches):
            p.stop()
    if delays:
        say(f"from the key to the TV's word: median {statistics.median(delays):.0f} ms, longest {max(delays):.0f} ms, {len(delays)} changes")
    after = box.front(), box.keyboard()
    if after != (front, ime):
        bad.append("another window or keyboard")
        say("FAIL  in front / keyboard now:", *after)
    if gate.stopped:
        bad.append("other commands")
        say("FAIL  stopped before the TV:", ", ".join(gate.stopped))
    else:
        say("other remote commands: none")
    say("result:", "FAIL " + "; ".join(bad) if bad else "PASS")
    return 1 if bad else 0


def own_profile(path) -> str:
    """The folder that stands in for APPDATA; never the one FlingPort uses here."""
    if not path:
        return tempfile.mkdtemp(prefix="fling-typing-")
    path = os.path.realpath(path)
    for k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        real = os.environ.get(k)
        if real and (os.path.realpath(real) == path or path.startswith(os.path.join(os.path.realpath(real), "Fling"))):
            raise SystemExit("--profile is the profile in use: give a copy in a folder of its own")
    if not os.path.isdir(path):
        raise SystemExit("--profile: no such folder")
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--serial", required=True, help="the TV as `adb devices` lists it")
    ap.add_argument("--ip", required=True)
    ap.add_argument("--profile")
    ap.add_argument("--adb", default="adb")
    ap.add_argument("--own-keyboard", action="store_true")
    ap.add_argument("--search", metavar="LINE")
    a = ap.parse_args()
    if a.search and not a.own_keyboard:
        ap.error("--search goes with --own-keyboard")
    sys.stdout.reconfigure(encoding="utf-8")
    home = own_profile(a.profile)
    for k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        os.environ[k] = home
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "desktop"))
    from PyQt6.QtWidgets import QApplication
    app = QApplication([])
    import fling_app as A
    if a.profile:
        A.KV.VAULT = A.KV.Vault(os.path.join(A.DATA, "keys"))
        A.KV.VAULT.load()
    paired = bool(a.profile and (A.KV.VAULT.secret("atv", a.ip) or {}).get("paired"))
    say("way:", "the paired remote" if paired else "ADB only (no pairing for this TV in the profile)")
    if a.own_keyboard and not paired:
        say("STOP  --own-keyboard needs the pairing: --profile")
        return 2
    try:
        if a.own_keyboard:
            return probe_own(A, app, Box(a.adb, a.serial), a.ip, a.search)
        return probe(A, app, Box(a.adb, a.serial), a.ip, paired)
    except Stop as e:
        say("STOP ", e)
        return 2


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)                                           # no thread of State keeps it open
