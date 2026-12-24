# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""What FlingPort's guard does, asked of a real one: signed installs with throw-away keys, a stand-in FlingPort
(standin.py) and programs that must or must not run. The same scenarios for a guard beside FlingPort and one inside.

    python guard/parity/parity.py <tree> <work dir> [-k name] [-j 6] [--slow]

<tree>: a checkout with guard/, security/ and desktop/ (copied, never changed). Everything runs on a desktop of its
own, so no window is seen, and in a job that ends with the test, so nothing is left behind."""
import argparse
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes as W

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = sys.base_prefix
V = "9.9.9"
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
u32 = ctypes.WinDLL("user32", use_last_error=True)
ntdll = ctypes.WinDLL("ntdll")
for f in (k32.CreateJobObjectW, k32.OpenProcess, u32.CreateDesktopW):
    f.restype = W.HANDLE
k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, W.LPCWSTR]
k32.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
k32.SetInformationJobObject.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD]
k32.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
k32.TerminateJobObject.argtypes = [W.HANDLE, W.UINT]
k32.ResumeThread.argtypes = k32.CloseHandle.argtypes = ntdll.NtSuspendProcess.argtypes = [W.HANDLE]
k32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
k32.GetExitCodeProcess.argtypes = [W.HANDLE, ctypes.POINTER(W.DWORD)]
u32.CreateDesktopW.argtypes = [W.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, W.DWORD, W.DWORD, ctypes.c_void_p]
u32.SetThreadDesktop.argtypes = u32.CloseDesktop.argtypes = [W.HANDLE]
ENUM = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
u32.EnumDesktopWindows.argtypes = [W.HANDLE, ENUM, W.LPARAM]
u32.EnumChildWindows.argtypes = [W.HWND, ENUM, W.LPARAM]
u32.GetWindowTextW.argtypes = u32.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
u32.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]


class SI(ctypes.Structure):
    _fields_ = [("cb", W.DWORD), ("r", W.LPWSTR), ("desktop", W.LPWSTR), ("title", W.LPWSTR), ("n", W.DWORD * 8),
                ("show", W.WORD), ("cb2", W.WORD), ("r2", ctypes.c_void_p), ("std", W.HANDLE * 3)]


class PI(ctypes.Structure):
    _fields_ = [("process", W.HANDLE), ("thread", W.HANDLE), ("pid", W.DWORD), ("tid", W.DWORD)]


def run(*cmd, **kw):
    env = {**os.environ, "FLING_SIGN_PASSWORD": "throwaway", **kw.pop("env", {})}
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=env, **kw)
    if r.returncode:
        raise RuntimeError(f"{cmd}: {r.returncode}\n{r.stdout}\n{r.stderr}")
    return r.stdout


class Build:
    """The guard of `tree` as a release, but trusting two throw-away keys; and one signed install."""

    def __init__(self, tree, work, slow=False):
        self.work = work = os.path.abspath(work)
        src = os.path.join(work, "src")
        shutil.rmtree(src, ignore_errors=True)
        for d in ("guard", "security", "desktop"):
            shutil.copytree(os.path.join(tree, d), os.path.join(src, d), ignore=shutil.ignore_patterns("target", "__pycache__", "tests"))
        self.desktop, g, t = os.path.join(src, "desktop"), os.path.join(src, "guard"), os.path.join(work, "target")
        self.sign_exe, self.child = os.path.join(t, "release", "fling-sign.exe"), os.path.join(work, "child.exe")
        if slow:                                          # 5% of the computer instead of 30%: it is not ours alone
            win = os.path.join(g, "fling-guard", "src", "win.rs")
            with open(win, encoding="utf-8", newline="") as f:
                text = f.read()
            assert "const CPU_SHARE: f64 = 0.30;" in text and "CPU_HOT_FOR: Duration = Duration::from_secs(90)" in text
            write(win, text.replace("\r", "").replace("CPU_SHARE: f64 = 0.30", "CPU_SHARE: f64 = 0.05"))
        env = {"CARGO_TARGET_DIR": t}
        run("cargo", "build", "--release", "--locked", "-p", "fling-sign", cwd=g, env=env)
        for k in ("release", "spare", "foreign"):
            if not os.path.exists(self.key(k)):
                run(self.sign_exe, "keygen", env={"FLING_SIGNING_KEY": self.key(k)})
        for k in ("release", "spare"):
            shutil.copy(self.key(k)[:-4] + ".pub", os.path.join(src, "security", f"fling-{k}.pub"))
        env["FLING_OFFICIAL"] = "1"
        run("cargo", "build", "--release", "--locked", "-p", "fling-guard", cwd=g, env=env)
        self.inside = os.path.isdir(os.path.join(g, "fling-guard-dll"))
        self.parts = {"fling-guard.exe": os.path.join(t, "release", "fling-guard.exe")}
        if self.inside:
            run("cargo", "build", "--profile", "inside", "--locked", "-p", "fling-guard-dll", "--features", "parity", cwd=g, env=env)
            self.parts["_internal/fling_guard.dll"] = os.path.join(t, "inside", "fling_guard.dll")
        run("rustc", "-O", "-o", self.child, os.path.join(HERE, "child.rs"))
        self.template = self.install(os.path.join(work, "template"))

    def key(self, name):
        return os.path.join(self.work, "keys", name + ".key")

    def install(self, d):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(os.path.join(d, "_internal", "security"))
        os.makedirs(os.path.join(d, "sub"))
        shutil.copy(os.path.join(BASE, "python.exe"), os.path.join(d, "Fling.exe"))
        for n in ("python3.dll", "python312.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
            shutil.copy(os.path.join(BASE, n), d)
        for rel, f in self.parts.items():
            shutil.copy(f, os.path.join(d, rel))
        for k in ("release", "spare"):
            shutil.copy(os.path.join(self.work, "src", "security", f"fling-{k}.pub"), os.path.join(d, "_internal", "security"))
        for rel, text in {"_internal/build-info.json": '{"official": true}', "sub/a.txt": "hello", "sub/b.txt": "there"}.items():
            write(os.path.join(d, rel), text)
        shutil.copy(self.child, os.path.join(d, "adb.exe"))
        self.list(d)
        return d

    def list(self, d, version=V, key="release", comment=None):
        run(self.parts["fling-guard.exe"], "manifest", d, version, "windows-x64")
        self.sign(os.path.join(d, "fling.manifest"), comment or f"fling-manifest version={version} platform=windows-x64", key)

    def sign(self, f, comment, key="release"):
        if os.path.exists(f + ".minisig"):
            os.remove(f + ".minisig")
        run(self.sign_exe, "sign", f, "--comment", comment, env={"FLING_SIGNING_KEY": self.key(key)})


class Case:
    """One stand-in FlingPort in a copy of the install."""

    def __init__(self, b, name):
        self.b, self.name = b, name
        self.d = os.path.join(b.work, "t", name)
        shutil.rmtree(self.d, ignore_errors=True)
        self.app, self.local, self.tmp = (os.path.join(self.d, n) for n in ("App", "Local", "Temp"))
        shutil.copytree(b.template, self.app)
        os.makedirs(self.local)
        os.makedirs(self.tmp)
        self.desk_name = f"fpguard-{os.getpid()}-{name}"
        self.desk = u32.CreateDesktopW(self.desk_name, None, None, 0, 0x10000000, None)
        self.job = k32.CreateJobObjectW(None, None)
        lim = (ctypes.c_byte * 144)()
        ctypes.c_uint32.from_buffer(lim, 16).value = 0x2000                   # everything ends with the test
        assert k32.SetInformationJobObject(self.job, 9, lim, 144)
        self.script = os.path.join(self.d, "scenario.py")
        self.pi = None

    def path(self, *p):
        return os.path.normpath(os.path.join(self.d, *p))

    def program(self, name):
        p = self.path("Temp", name)
        shutil.copy(self.b.child, p)
        return p

    def go(self, body, quiet=True, env=None):
        write(self.script, body)
        e = {k: v for k, v in os.environ.items() if not k.upper().startswith(("FLING", "PYTHON"))}
        e.update(LOCALAPPDATA=self.local, APPDATA=self.path("Roaming"), TEMP=self.tmp, TMP=self.tmp, PYTHONHOME=BASE,
                 PYTHONPATH=os.pathsep.join([self.b.desktop] + [p for p in sys.path if p.endswith("site-packages")]),
                 PYTHONDONTWRITEBYTECODE="1", **(env or {}))
        if quiet:
            e["FLING_GUARD_QUIET"] = "1"
        block = ctypes.create_unicode_buffer("\0".join(f"{k}={v}" for k, v in sorted(e.items(), key=lambda i: i[0].upper())) + "\0\0")
        si, pi = SI(), PI()
        si.cb, si.desktop = ctypes.sizeof(SI), "winsta0\\" + self.desk_name
        cmd = ctypes.create_unicode_buffer(f'"{self.app}\\Fling.exe" -X utf8 "{HERE}\\standin.py" "{self.script}"')
        # suspended until it is in the job; no console window; a unicode environment
        if not k32.CreateProcessW(None, cmd, None, None, False, 0x4 | 0x08000000 | 0x400, block, self.d, ctypes.byref(si), ctypes.byref(pi)):
            raise ctypes.WinError(ctypes.get_last_error())
        assert k32.AssignProcessToJobObject(self.job, pi.process)
        k32.ResumeThread(pi.thread)
        self.pi = pi
        return self

    def code(self, secs=30):
        """FlingPort's exit code, or None while it runs."""
        if k32.WaitForSingleObject(self.pi.process, int(secs * 1000)):
            return None
        c = W.DWORD()
        k32.GetExitCodeProcess(self.pi.process, ctypes.byref(c))
        return c.value

    def said(self):
        try:
            with open(self.script + ".out", encoding="utf-8") as f:
                return {k: v for l in f if l.endswith("\n") for k, v in json.loads(l).items()}
        except OSError:
            return {}

    def told(self, key, secs=30):
        return self.wait(lambda: self.said().get(key), secs)

    def log(self):
        try:
            with open(os.path.join(self.local, "Fling", "logs", "guard.log"), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    def wait(self, fn, secs=20):
        end = time.monotonic() + secs
        while not (r := fn()) and time.monotonic() < end:
            time.sleep(0.05)
        return r

    def alive(self, pidfile):
        """Does the program that wrote this pid still run?"""
        try:
            with open(pidfile) as f:
                h = k32.OpenProcess(0x100000, False, int(f.read()))
        except (OSError, ValueError):
            return False
        r = bool(h) and k32.WaitForSingleObject(h, 0) != 0
        if h:
            k32.CloseHandle(h)
        return r

    def boxes(self, close=False):
        """The message boxes on this test's desktop: [(title, text)]."""
        got = []

        def text(h):
            b = ctypes.create_unicode_buffer(4000)
            u32.GetWindowTextW(h, b, 4000)
            return b.value

        def look():
            u32.SetThreadDesktop(self.desk)

            def one(h, _):
                c = ctypes.create_unicode_buffer(64)
                u32.GetClassNameW(h, c, 64)
                if c.value == "#32770":
                    parts = []
                    u32.EnumChildWindows(h, ENUM(lambda k, _: parts.append(text(k)) or True), 0)
                    got.append((text(h), max(parts, key=len, default="")))
                    if close:
                        u32.PostMessageW(h, 0x10, 0, 0)
                return True
            u32.EnumDesktopWindows(self.desk, ENUM(one), 0)
        t = threading.Thread(target=look)
        t.start()
        t.join()
        return got

    def end(self):
        k32.TerminateJobObject(self.job, 1)
        k32.CloseHandle(self.job)
        if self.pi:
            k32.CloseHandle(self.pi.process)
            k32.CloseHandle(self.pi.thread)
        u32.CloseDesktop(self.desk)


def eq(got, want, what=""):
    if got != want:
        raise AssertionError(f"{what}: {got!r}, not {want!r}")


def has(text, part, n=None):
    if part not in text or (n is not None and text.count(part) != n):
        raise AssertionError(f"{part!r} is there {text.count(part)} times in:\n{text}")


def write(p, s, mode="w"):
    with open(p, mode, encoding="utf-8") as f:
        f.write(s)


STAY = "start(); say(up=until('check: ')); time.sleep({})\n"
BLOCKED, TAMPERED = 0xF1, 0xF0

# ---- 1. files


def _tamper(c, line):
    c.go(STAY.format(30))
    eq(c.code(), TAMPERED, "FlingPort's end")
    has(c.log(), "TAMPERED " + line, 1)


def t1_changed(c):
    write(c.path("App/sub/a.txt"), "changed")
    _tamper(c, "~ sub/a.txt")


def t1_added(c):
    write(c.path("App/_internal/x.dll"), "x")
    _tamper(c, "+ _internal/x.dll")


def t1_junction(c):
    run("cmd", "/c", "mklink", "/J", c.path("App/sub/link"), c.tmp)
    _tamper(c, "+ sub/link")


def t1_missing_is_only_said(c):
    os.remove(c.path("App/sub/a.txt"))
    c.go(STAY.format(1))
    eq(c.code(), 0)
    has(c.log(), "check: 0 changed, 0 unlisted, 1 missing")


def t1_nothing_changed(c):
    c.go(STAY.format(1) + "say(alive=P.guard_alive())")
    eq(c.code(), 0)
    eq(c.said()["alive"], True)
    has(c.log(), "check: 0 changed, 0 unlisted, 0 missing")
    if re.search("TAMPER|BLOCK", c.log()):
        raise AssertionError(c.log())


def t1_the_guard_itself(c):
    for rel in c.b.parts:
        for how, want in (("changed", "tampered"), ("deleted", "missing")):
            p = c.path("App", rel)
            shutil.copy(p, c.path("keep"))
            if how == "changed":
                write(p, "x", "a")
            else:
                os.remove(p)
            c.go("start()", env={"FLING_NO_GUARD": "1"})
            c.code()
            eq(c.said()["guard"], want, f"{rel} {how}")
            shutil.copy(c.path("keep"), p)


def t1_every_part_of_the_guard_is_locked(c):
    """While FlingPort runs, nobody swaps the guard under it."""
    c.go(STAY.format(30))
    c.told("up")
    for rel in c.b.parts:
        for act in (lambda p: write(p, "x", "a"), os.remove):
            try:
                act(c.path("App", rel))
            except PermissionError:
                continue
            raise AssertionError(f"{rel} could be changed")


# ---- 2. signatures: Python's look, then the guard's own

def _signed(c, want):
    c.go("start(); time.sleep(1); say(alive=P.guard_alive())")
    c.code()
    eq(c.said()["guard"], want, "Python")
    c.go("start(raw=True); time.sleep(20)")
    if want == "tampered":
        eq(c.code(15), TAMPERED, "the guard")
        has(c.log(), "TAMPERED fling.manifest")
    else:
        eq(c.code(3), None, "the guard")
        has(c.log(), "(signed list, ")


def t2_no_signature(c):
    os.remove(c.path("App/fling.manifest.minisig"))
    _signed(c, "tampered")


def t2_wrong_key(c):
    c.b.list(c.app, key="foreign")
    _signed(c, "tampered")


def t2_spare_key(c):
    c.b.list(c.app, key="spare")
    _signed(c, "signed")


def t2_other_version(c):
    c.b.list(c.app, comment="fling-manifest version=9.9.8 platform=windows-x64")
    _signed(c, "tampered")


def t2_changed_list(c):
    write(c.path("App/fling.manifest"), "0" * 64 + "  evil.exe\n", "a")
    _signed(c, "tampered")


def t2_no_list_at_all(c):
    os.remove(c.path("App/fling.manifest"))
    c.go("start(raw=True); time.sleep(20)")
    eq(c.code(15), TAMPERED)
    has(c.log(), "TAMPERED fling.manifest missing")


# ---- 3. what must not run

def _judged(c, cmd, want, why):
    c.go(f"start(); p = spawn(*{cmd!r}); say(fate=fate(p)); say(alive=P.guard_alive())")
    c.code()
    eq(c.said().get("fate"), want, cmd[0])
    eq(c.said().get("alive"), True)
    has(c.log(), why)


def t3_unlisted(c):
    _judged(c, [c.program("miner.exe"), "sleep", 9], BLOCKED, "BLOCKED ")


def t3_named_like_a_listed_one(c):
    _judged(c, [c.program("adb.exe"), "sleep", 9], BLOCKED, "BLOCKED ")


def t3_dropped_into_the_install_later(c):
    p = c.path("App/new.exe")
    c.go(f"start(); until('check: '); import shutil; shutil.copy({c.b.child!r}, {p!r}); say(fate=fate(spawn({p!r}, 'sleep', 9)))")
    c.code()
    eq(c.said()["fate"], BLOCKED)


def t3_listed_changed_while_running(c):
    p = c.path("App/adb.exe")
    c.go(f"start(); until('check: '); a = fate(spawn({p!r}, 'sleep', 0)); f = open({p!r}, 'ab'); f.write(b'x'); f.close(); "
         f"say(first=a, fate=fate(spawn({p!r}, 'sleep', 9)))")
    c.code()
    eq((c.said()["first"], c.said()["fate"]), (0, BLOCKED))


def t3_the_very_first_program(c):
    """Started the moment start_guard() is back."""
    ps = [c.program(f"first{i}.exe") for i in range(5)]
    c.go(f"start(settle=False); ps = [spawn(p, 'sleep', 60) for p in {ps!r}]; say(fates=[fate(p, 2) for p in ps])")
    c.code()
    eq(c.said()["fates"], [BLOCKED] * 5)


def t3_script_host_copy(c):
    p = c.path("Temp/helper.exe")
    shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "wscript.exe"), p)
    _judged(c, [p, "//B", "nothing.js"], BLOCKED, "BLOCKED ")


def t3_grandchildren(c):
    """Below a listed program, and below one from System32."""
    p, adb = c.program("deep.exe"), c.path("App/adb.exe")
    c.go(f"start(); a = spawn({adb!r}, 'run', 9, {p!r}, 'sleep', 60); b = spawn('cmd', '/c', {p!r}, 'sleep', 60); "
         "say(n=until('BLOCKED', 6, 2), adb=fate(a, 1))")
    c.code()
    has(c.log(), "BLOCKED ", 2)
    eq((c.said()["n"], c.said()["adb"]), (True, "runs"))


def t3_hundred_at_once(c):
    p = c.program("many.exe")
    c.go(f"start(); ps = [spawn({p!r}, 'sleep', 60) for _ in range(100)]; say(fates=sorted({{str(fate(x, 10)) for x in ps}}))")
    c.code(60)
    eq(c.said()["fates"], [str(BLOCKED)])


def t3_one_message(c):
    """The same program twice: one box, FlingPort runs on, and the box doesn't hold up its end."""
    p = c.program("miner.exe")
    c.go(f"start(); fate(spawn({p!r}, 'sleep', 9)); fate(spawn({p!r}, 'sleep', 9)); say(done=1)\n"
         f"while not os.path.exists({c.path('go')!r}): time.sleep(.05)\n", quiet=False)
    c.told("done")
    c.wait(c.boxes, 5)
    time.sleep(1)
    got = c.boxes()
    eq(len(got), 1, "boxes")
    has(got[0][1], p)
    write(c.path("go"), "")
    eq(c.code(5), 0, "the end with a box open")
    eq(c.wait(lambda: not c.boxes(), 8), True, "no box is left")


# ---- 4. what may run

def t4_listed(c):
    _judged(c, [c.path("App/adb.exe"), "sleep", 0], 0, "adb.exe (listed)")


def t4_admin_folder(c):
    _judged(c, [os.environ["SystemRoot"] + "\\System32\\cmd.exe", "/c", "exit 7"], 7, "cmd.exe (admin folder)")


def t4_publisher(c):
    for n, to in (("python.exe", "py.exe"), ("python312.dll", ""), ("vcruntime140.dll", "")):
        shutil.copy(os.path.join(BASE, n), c.path("Temp", to))
    _judged(c, [c.path("Temp/py.exe"), "-c", "raise SystemExit(5)"], 5, "py.exe (signed)")


def t4_trusted_tool(c):
    p = c.program("scrcpy.exe")
    c.go(f"start(); P.trust_tool({p!r}); a = fate(spawn({p!r}, 'sleep', 0)); f = open({p!r}, 'ab'); f.write(b'x'); f.close(); "
         f"say(a=a, b=fate(spawn({p!r}, 'sleep', 9)))")
    c.code()
    eq((c.said()["a"], c.said()["b"]), (0, BLOCKED))
    has(c.log(), "scrcpy.exe (trusted tool)", 1)


# ---- 5. CPU (slow)

LOW = "k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = ctypes.c_void_p; k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x4000)\n"


def s5_a_busy_helper_is_stopped(c):
    """After 90 s above the limit, which is lower in this build (Build)."""
    c.go(LOW + f"""
start(); t0 = time.monotonic(); p = spawn({c.path('App/adb.exe')!r}, 'burn', 150, {max(2, round(os.cpu_count() * 0.15))})
code = fate(p, 130); say(code=code, secs=round(time.monotonic() - t0), alive=P.guard_alive())""")
    eq(c.code(160), 0)
    s = c.said()
    eq((s["code"], 88 <= s["secs"] <= 125, s["alive"]), (0xF2, True, True), s)
    has(c.log(), "STOPPED (cpu)", 1)


def s5_a_busy_flingport_is_only_reported(c):
    c.go(LOW + f"""
import threading, hashlib
start(); buf = bytes(1 << 24); on = True
def burn():
    while on: hashlib.sha256(buf).digest()
for _ in range({max(2, round(os.cpu_count() * 0.15))}): threading.Thread(target=burn, daemon=True).start()
say(seen=until('cpu: Flingport itself', 130)); time.sleep(6); on = False; say(alive=P.guard_alive()); time.sleep(.5)""")
    eq(c.code(160), 0, "FlingPort is never stopped for it")
    eq((c.said()["seen"], c.said()["alive"]), (True, True))


# ---- 6. an update

SETUP = """
start(); until('check: '); p = spawn({setup!r}, 'run', 15, {tmp!r}, 'sleep', 15, {pid!r}); say(fate=fate(p, 3)); P.UPDATING = True
"""


def _setup(c, name="Fling-Setup-9.9.10.exe", key="release", comment="fling-release version=9.9.10"):
    u = c.path("Local/Fling/updates")
    os.makedirs(u)
    p, sums = os.path.join(u, name), os.path.join(u, "SHA256SUMS.txt")
    shutil.copy(c.b.child, p)
    with open(p, "rb") as f:
        write(sums, hashlib.sha256(f.read()).hexdigest() + "  Flingport-Setup-9.9.10.exe\n")
    c.b.sign(sums, comment, key)
    return p


def t6_signed_setup_takes_over(c):
    p, tmp, pid = _setup(c), c.program("setup.tmp"), c.path("setup.pid")
    c.go(SETUP.format(setup=p, tmp=tmp, pid=pid))
    eq(c.code(), 0)
    eq(c.said()["fate"], "runs")
    eq(c.alive(pid), True, "setup.tmp runs")
    has(c.log(), "(signed release 9.9.10): the setup takes over, guard stops watching", 1)
    # while it and setup.tmp are still running every file and the list are replaced; then the new FlingPort starts
    os.makedirs(c.path("App.previous"))
    for n in os.listdir(c.app):
        os.rename(c.path("App", n), c.path("App.previous", n))
    c.b.install(c.app)
    c.go("say(second=start()); fate(spawn(os.path.join(APP, 'adb.exe'), 'sleep', 0)); until('(listed)'); say(whole=until('check: 0 changed, 0 unlisted, 0 missing', 20, 2), alive=P.guard_alive())")
    eq(c.code(), 0)
    s = c.said()
    eq((s["second"], s["alive"], s["whole"]), ("signed", True, True))


def t6_setup_during_the_check(c):
    """The files a setup replaces are not tampering, also when the comparison was still under way."""
    with open(c.path("App/sub/b.txt"), "wb") as f:
        f.truncate(3 << 30)
    c.go(f"start(); say(fate=fate(spawn({_setup(c)!r}, 'sleep', 20), 9)); say(checked='check: ' in log())")
    eq(c.code(), 0, "FlingPort goes on until the setup asks it to quit")
    eq(c.said()["fate"], "runs")


def _no_setup(c, p):
    c.go(SETUP.format(setup=p, tmp=c.program("setup.tmp"), pid=c.path("setup.pid")))
    c.code()
    eq(c.said()["fate"], BLOCKED)
    eq(os.path.exists(c.path("setup.pid")), False)


def t6_setup_signed_by_another(c):
    _no_setup(c, _setup(c, key="foreign"))


def t6_setup_renamed(c):
    _no_setup(c, _setup(c, name="Fling-Setup-9.9.11.exe"))


def t6_setup_with_a_file_list_signature(c):
    _no_setup(c, _setup(c, comment="fling-manifest version=9.9.10"))


def t6_setup_changed(c):
    p = _setup(c)
    write(p, "x", "a")
    _no_setup(c, p)


def t6_setup_given_up(c):
    """The setup ended without replacing anything: the guard is started again and watches."""
    p, bad = _setup(c), c.program("miner.exe")
    c.go(f"start(); fate(spawn({p!r}, 'sleep', 0)); time.sleep(1); say(after=P.guard_alive(), again=P.start_guard()); until('(signed list', 9, 2); "
         f"time.sleep(.5); say(fate=fate(spawn({bad!r}, 'sleep', 9)), alive=P.guard_alive())")
    c.code()
    s = c.said()
    eq((s["after"], s["again"], s["fate"], s["alive"]), (False, "signed", BLOCKED, True))


# ---- 7. ends and new starts

def t7_quit_is_quick(c):
    c.go("start(); until('check: '); say(t=time.time())")
    eq(c.code(), 0)
    eq(time.time() - c.said()["t"] < 3, True, "no hang")
    eq(c.wait(lambda: "watch: Flingport exited" in c.log(), 8), True, "the last line of the log")


def t7_quit_during_the_check(c):
    with open(c.path("App/sub/b.txt"), "wb") as f:
        f.truncate(3 << 30)
    c.go("start(); time.sleep(.3); say(t=time.time(), checked='check: ' in log())")
    eq(c.code(), 0)
    eq((c.said()["checked"], time.time() - c.said()["t"] < 3), (False, True))


def t7_crash(c):
    """FlingPort falls over: its end is in the log, and the next start is watched as usual."""
    bad = c.program("miner.exe")
    c.go("start(); until('check: '); os.kill(os.getpid(), 9)")
    eq(c.code() != 0, True)
    if not c.b.inside:
        eq(c.wait(lambda: "watch: Flingport exited" in c.log(), 8), True, "the last line of the log")
    c.go(f"start(); say(fate=fate(spawn({bad!r}, 'sleep', 9)))")
    c.code()
    c.wait(lambda: c.log().count("watch: Flingport exited") == 2, 8)
    has(c.log(), "watch: Flingport exited", 2)              # inside: the first of them written at the second start
    eq(c.said()["fate"], BLOCKED)


def t7_restart_for_a_language(c):
    """FlingPort starts itself again and ends; the new one is watched, its children too."""
    bad = c.program("miner.exe")
    c.go(f"""
if len(sys.argv) == 2:
    start(); until('check: '); spawn(sys.executable, '-X', 'utf8', *sys.argv, 'second'); time.sleep(.5)
else:
    time.sleep(1); start(); n = until('check: ', 20, 2); time.sleep(6)
    say(fate=fate(spawn({bad!r}, 'sleep', 9)), n=n, alive=P.guard_alive())
""")
    c.told("alive", 40)
    s = c.said()
    eq((s["fate"], s["alive"], s["n"]), (BLOCKED, True, True))


def _last_moment(c, end):
    """A program started in FlingPort's last moment is judged too: ten tries."""
    left = 0
    for i in range(10):
        pid = c.path(f"{i}.pid")
        c.go(f"start(); spawn({c.program(f'last{i}.exe')!r}, 'sleep', 60, {pid!r}); {end}")
        c.code()
        eq((c.said().get("guard"), "error" in c.said()), ("signed", False))
        time.sleep(1)
        left += c.alive(pid)
    eq(left, 0, "unlisted programs that went on running, of 10")


def t7_started_just_before_the_quit(c):
    _last_moment(c, "")


def t7_started_just_before_a_crash(c):
    _last_moment(c, "os.kill(os.getpid(), 9)")


def _queued_at_the_last_moment(c, end):
    """The guard is still busy with a program that takes long to judge (a trusted tool, changed and 1 GB
    long) when FlingPort starts another and ends: five tries."""
    left = 0
    os.makedirs(c.path("Local/Fling"))
    for i in range(5):
        pid, small = c.path(f"small{i}.pid"), c.program(f"small{i}.exe")
        big = c.program(f"big{i}.exe")
        with open(big, "ab") as f:
            f.truncate(1 << 30)
        write(c.path("Local/Fling/guard-trusted.txt"), "0" * 64 + f"  {big}\n")
        c.go(f"""
import threading
start(); until('check: ', 20, {i + 1})
spawn('cmd', '/c', {big!r}, 'sleep', 60); time.sleep({0.1 + i * 0.25}); spawn({small!r}, 'sleep', 60, {pid!r}); {end}""")
        c.code()
        time.sleep(3)
        eq((c.said().get("guard"), "error" in c.said()), ("signed", False))
        left += c.alive(pid)
    eq(left, 0, "unlisted programs that went on running, of 5")


def t7_queued_just_before_the_quit(c):
    _queued_at_the_last_moment(c, "")


def n7_queued_just_before_a_crash(c):
    _queued_at_the_last_moment(c, "os.kill(os.getpid(), 9)")


def t7_a_helper_that_outlives_flingport(c):
    """Nobody watches after FlingPort's end, with either guard: what adb starts then runs. Not a wish, the state."""
    pid = c.path("later.pid")
    c.go(f"start(); until('check: '); spawn({c.path('App/adb.exe')!r}, 'later', 12, {c.program('later.exe')!r}, 'sleep', 30, {pid!r}); until('(listed)')")
    c.code()
    eq(c.wait(lambda: c.alive(pid), 20), True, "it runs")


# ---- 8. messages, a stuck FlingPort

def _message(c, body):
    write(c.path("App/sub/a.txt"), "changed")
    write(c.path("App/sub/new.txt"), "new")
    c.go(body, quiet=False)
    eq(c.code(), TAMPERED, "FlingPort is closed")
    got = c.wait(c.boxes, 5)
    eq(len(got), 1, "boxes")
    time.sleep(1)
    eq(c.boxes(), got, "it stays until it is read")
    has(got[0][1], "~ sub/a.txt")
    has(got[0][1], "+ sub/new.txt")
    c.boxes(close=True)
    eq(c.wait(lambda: not c.boxes(), 5), True, "closed by its button")


STUCK = "ctypes.PyDLL('kernel32').Sleep(60000)"         # Python's lock is held for good


def t8_message_after_the_end(c):
    _message(c, "start(); time.sleep(30)")


def t8_message_when_flingport_is_stuck(c):
    _message(c, "start(); " + STUCK)


def t8_helpers_go_too(c):
    pid = c.path("adb.pid")
    write(c.path("App/sub/a.txt"), "changed")
    with open(c.path("App/sub/b.txt"), "wb") as f:
        f.truncate(2 << 30)                               # the check lasts long enough for a helper to start
    c.go(f"start(); spawn({c.path('App/adb.exe')!r}, 'sleep', 60, {pid!r}); say(ran=until('(listed)', 5)); time.sleep(30)")
    eq((c.code(), c.said()["ran"]), (TAMPERED, True))
    eq(c.wait(lambda: not c.alive(pid), 3), True, "adb goes with it")


def t8_nothing_new_while_it_closes(c):
    """FlingPort starts programs without a pause while the guard closes it."""
    write(c.path("App/sub/a.txt"), "changed")
    with open(c.path("App/sub/b.txt"), "wb") as f:
        f.truncate(1 << 30)                               # they are under way when the check ends
    pids = c.path("pids")
    os.makedirs(pids)
    c.go(f"""
import threading
start(settle=False)
def more(k):
    i = 0
    while i < 100:
        i += 1; time.sleep(.05); spawn({c.path('App/adb.exe')!r}, 'sleep', 60, os.path.join({pids!r}, f'{{k}}-{{i}}'))
for k in range(4): threading.Thread(target=more, args=(k,), daemon=True).start()
time.sleep(30)
""", quiet=False)
    eq(c.code(), TAMPERED)
    eq(len(c.wait(c.boxes, 5)), 1, "boxes")
    time.sleep(1)
    names = os.listdir(pids)
    eq((bool(names), [n for n in names if c.alive(os.path.join(pids, n))]), (True, []), "started, still running")


def _later(c, body):
    """adb starts an unlisted program 4 s from now, FlingPort is in the state `body` leaves it in."""
    pid = c.path("later.pid")
    c.go(f"start(); until('check: '); spawn({c.path('App/adb.exe')!r}, 'later', 4, {c.program('later.exe')!r}, 'sleep', 30, {pid!r}); until('(listed)'); say(ready=1); {body}")
    return pid


def t8_stuck_flingport_is_still_guarded(c):
    pid = _later(c, STUCK)
    eq(c.wait(lambda: "BLOCKED" in c.log(), 12), True, "blocked")
    eq(c.alive(pid), False)


def n8_frozen_flingport_is_still_guarded(c):
    """Every thread of FlingPort is suspended (a debugger, a dump being written)."""
    pid = _later(c, "time.sleep(30)")
    c.told("ready")
    ntdll.NtSuspendProcess(c.pi.process)
    eq(c.wait(lambda: "BLOCKED" in c.log(), 12), True, "blocked")
    eq(c.alive(pid), False)


# ---- 9. the guard fails

def t9_guard_dies(c):
    """FlingPort lives, sees it, and starts the guard again."""
    bad = c.program("miner.exe")
    kill = "P._GUARD_LIB.fling_guard_panic()" if c.b.inside else "P._GUARD_PROC.kill()"
    c.go(f"start(); until('check: '); {kill}; time.sleep(1); say(after=P.guard_alive(), again=P.start_guard()); until('(signed list', 9, 2); "
         f"time.sleep(.5); say(fate=fate(spawn({bad!r}, 'sleep', 9)), alive=P.guard_alive())")
    eq(c.code(), 0)
    s = c.said()
    eq((s["after"], s["again"], s["fate"], s["alive"]), (False, "signed", BLOCKED, True))


# ---- 10. the log

def t10_log(c):
    bad = c.program("miner.exe")
    c.go(f"start(); until('check: '); fate(spawn({c.path('App/adb.exe')!r}, 'sleep', 0)); fate(spawn('cmd', '/c', 'exit')); fate(spawn({bad!r}, 'sleep', 9)); time.sleep(.3)")
    c.code()
    c.wait(lambda: "exited" in c.log(), 8)
    got = [re.sub(r"\(\d+ ms\)", "(N ms)", re.sub(r"^\d+ ", "", l)).replace(c.d, "D") for l in c.log().splitlines()]
    got = [re.sub(r"^(start|BLOCKED) \d+", r"\1 PID", l) for l in got if "conhost" not in l]
    with open(c.path("App/fling.manifest")) as f:
        n = f.read().count("  ")
    want = [f"watch: Flingport {V} (signed list, {n} files)", "check: 0 changed, 0 unlisted, 0 missing (N ms)", r"start PID D\App\adb.exe (listed)",
            "start PID " + os.environ["SystemRoot"] + r"\System32\cmd.exe (admin folder)", r"BLOCKED PID D\Temp\miner.exe", "watch: Flingport exited"]
    eq(sorted(x.lower() for x in got), sorted(x.lower() for x in want))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tree")
    ap.add_argument("work")
    ap.add_argument("-k", default="")
    ap.add_argument("-j", type=int, default=6)
    ap.add_argument("--slow", action="store_true", help="the CPU rule too: two minutes more")
    ap.add_argument("--gaps", action="store_true", help="only what a guard inside FlingPort does not hold (n…)")
    a = ap.parse_args()
    b = Build(a.tree, a.work, a.slow)
    todo = [(n, f) for n, f in globals().items() if re.match(r"n\d+_" if a.gaps else r"[ts]\d+_" if a.slow else r"t\d+_", n) and re.search(a.k, n)]
    bad = []

    def one(item):
        name, fn = item
        c, t = Case(b, name), time.monotonic()
        try:
            fn(c)
            r = "PASS"
        except Exception as e:
            r = f"FAIL {type(e).__name__}: {e}"
            bad.append(name)
        finally:
            c.end()
        print(f"{r[:4]} {name} ({time.monotonic() - t:.1f} s){r[4:]}", flush=True)
    with ThreadPoolExecutor(a.j) as ex:
        list(ex.map(one, todo))
    print(f"{'inside' if b.inside else 'separate'}: {len(todo) - len(bad)} of {len(todo)} pass", flush=True)
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
