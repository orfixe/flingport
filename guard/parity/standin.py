# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""FlingPort for guard/parity: a Python named Fling.exe inside a signed install, with FlingPort's own
fling_platform.start_guard and nothing else of it. Runs the scenario in argv[1]; say() is what the test reads."""
import ctypes
import json
import os
import subprocess
import sys
import time

APP = os.path.dirname(sys.executable)
sys.frozen, sys._MEIPASS = True, os.path.join(APP, "_internal")
import fling_platform as P  # noqa: E402

OUT = open(sys.argv[1] + ".out", "a", encoding="utf-8")
LOG = os.path.join(os.environ["LOCALAPPDATA"], "Fling", "logs", "guard.log")


def say(**kw):
    OUT.write(json.dumps(kw) + "\n")
    OUT.flush()


def log():
    try:
        with open(LOG, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def until(text, secs=30, count=1):
    end = time.monotonic() + secs
    while log().count(text) < count:
        if time.monotonic() > end:
            return False
        time.sleep(0.02)
    return True


class Stopped:
    """The guard was quicker than CreateProcess, which then fails: access denied, or half a process"""
    def wait(self, secs=None):
        return 0xF1


def spawn(*cmd, **kw):
    try:
        return subprocess.Popen([str(c) for c in cmd], creationflags=0x08000000, close_fds=True, **kw)
    except OSError as e:
        if e.winerror not in (5, 299):
            raise
        return Stopped()


def fate(p, secs=4):
    """The exit code within `secs`, or "runs"."""
    try:
        return p.wait(secs)
    except subprocess.TimeoutExpired:
        return "runs"


def start(raw=False, settle=True):
    """raw: past Python's own look at the list, so that the guard's is the one tested."""
    if raw:
        P.guard_state = lambda d: ("signed", "ok")
    before, t = log().count("(signed list"), time.perf_counter()
    s = P.start_guard()
    say(guard=s, ms=round((time.perf_counter() - t) * 1000, 1), pid=os.getpid())
    if s == "signed" and settle and P.guard_alive() is not None:
        end = time.monotonic() + 9                        # a guard beside FlingPort needs a moment to take hold
        while log().count("(signed list") <= before and P.guard_alive() and time.monotonic() < end:
            time.sleep(0.01)
        time.sleep(0.2)
    return s


sys.excepthook = lambda t, e, tb: say(error=f"{t.__name__}: {e} (line {tb.tb_next and tb.tb_next.tb_lineno})")
with open(sys.argv[1], encoding="utf-8") as f:
    exec(compile(f.read(), sys.argv[1], "exec"))
