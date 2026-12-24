# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Everything in FlingPort's desktop app that depends on the operating system.

fling_app.py is shared by Linux (KDE) and Windows; it never calls an OS tool
directly but goes through the functions here.  Keep this module free of Qt
imports at module level: `prepare_qt_env()` must run before PyQt6 loads.
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
import threading

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")
FROZEN = bool(getattr(sys, "frozen", False))      # PyInstaller build (windows/build.ps1)

HOME = os.path.expanduser("~")
OS_NAME = "Windows" if IS_WIN else "macOS" if IS_MAC else "Linux"

# How FlingPort introduces itself to servers (GitHub, F-Droid, the tools' sites, YouTube): one format on
# every platform, the project's public page and nothing about the person. fling_app sets the version
# right after it is defined: P.UA = P.user_agent(VERSION).
PROJECT_URL = "https://github.com/orfixe/flingport"


def os_label() -> str:
    """"Windows 11", "Windows 10", "Linux", "macOS" — no build numbers, no machine names."""
    if IS_WIN:
        try:
            return "Windows 11" if sys.getwindowsversion().build >= 22000 else "Windows 10"
        except Exception:
            return "Windows"
    return OS_NAME


def user_agent(version: str = "", component: str = "desktop") -> str:
    """FlingPort/0.8.1 (Windows 11; desktop; +https://github.com/orfixe/flingport)"""
    return f"FlingPort{'/' + version if version else ''} ({os_label()}; {component}; +{PROJECT_URL})"


UA = user_agent()
CLIENT_NAME = f"Fling ({OS_NAME})"                  # how the TV lists this remote

# ---- paths

if IS_WIN:
    _LOCAL = os.environ.get("LOCALAPPDATA") or os.path.join(HOME, "AppData", "Local")
    _ROAMING = os.environ.get("APPDATA") or os.path.join(HOME, "AppData", "Roaming")
    DATA = os.path.join(_LOCAL, "Fling")            # pairing certs, venv, adb
    CACHE = os.path.join(_LOCAL, "Fling", "logs")
    CONF = os.path.join(_ROAMING, "Fling", "fling.json")
else:
    DATA = f"{HOME}/.local/share/fling"
    CACHE = f"{HOME}/.cache/fling"
    CONF = f"{HOME}/.config/fling.json"

# FLING_PROFILE=<folder>: a second, separate FlingPort (to try a build beside the installed one). Its
# settings, pairings, tools and log live in that folder; it has its own single-instance socket and
# taskbar identity, and touches nothing of the first one: no start at login, no system-wide key, no
# browser bridge unless it is switched on there, no search for TVs until asked, no `adb kill-server`.
PROFILE = os.path.abspath(os.environ["FLING_PROFILE"]) if os.environ.get("FLING_PROFILE") else ""
if PROFILE:
    DATA = os.path.join(PROFILE, "Fling")           # "Fling": where fling-guard looks (start_guard)
    CACHE, CONF = os.path.join(DATA, "logs"), os.path.join(DATA, "fling.json")


def instance(name: str) -> str:
    """`name` as this FlingPort's own: the same for every start with one profile."""
    if not PROFILE:
        return name
    import hashlib
    return f"{name}-{hashlib.sha256(os.path.normcase(PROFILE).encode()).hexdigest()[:12]}"


def panel_socket() -> str:
    """Where the running FlingPort takes commands. Linux: a file in this user's own runtime folder. By
    name alone Qt puts it into /tmp, which everybody shares: with FlingPort of one user running, that of
    another could not listen there, and every click opened one more panel. The folder is found by the
    user's number, not by XDG_RUNTIME_DIR: a command from cron or ssh has no such variable."""
    name = instance("fling-panel")
    if not IS_LINUX:
        return name
    run = f"/run/user/{os.getuid()}"
    try:
        if os.stat(run).st_uid == os.getuid() and os.access(run, os.W_OK):
            return os.path.join(run, name)
    except OSError:
        pass
    path = os.path.join(DATA, name)
    return path if len(os.fsencode(path)) < 90 else name       # a socket's path has to fit 107 bytes


def desktop_id() -> str:
    """Linux: FlingPort's desktop entry. A package and the AppImage (FLING_APP_DIR, see linux/fling)
    have flingport.desktop, linux/install.sh writes fling.desktop."""
    return "flingport" if os.environ.get("FLING_APP_DIR") else "fling"


LOG = os.path.join(CACHE, "app.log")


def private_dir(path: str) -> None:
    """A folder of FlingPort's own that no other account may look into. Many systems let everybody read a
    new folder, and the log names the TVs and what was sent to them."""
    os.makedirs(path, mode=0o700, exist_ok=True)
    if IS_LINUX and not os.path.islink(path):
        try:
            if os.stat(path).st_mode & 0o077:              # made by an older FlingPort, or by its launcher
                os.chmod(path, 0o700)
        except OSError:
            pass

# Hide console windows of helper processes (catt, adb, tasklist) on Windows.
NOWIN: dict = {"creationflags": 0x08000000} if IS_WIN else {}   # CREATE_NO_WINDOW


_BUILD: dict | None = None


def build_info() -> dict:
    """{"commit", "date", "dirty", "kind"}: build-info.json written by windows/build.ps1 for the
    installed app, or git for a run from source. Empty values when neither is available."""
    global _BUILD
    if _BUILD is not None:
        return _BUILD
    info = {"commit": "", "date": "", "dirty": False, "kind": "frozen" if FROZEN else "source"}
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(sys.executable)
    try:
        import json
        with open(os.path.join(base, "build-info.json"), encoding="utf-8-sig") as f:
            info.update(json.load(f))
    except Exception:
        git = shutil.which("git")
        repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if git and os.path.exists(os.path.join(repo, ".git")):
            try:
                out = subprocess.run([git, "-C", repo, "log", "-1", "--format=%h %cs"], capture_output=True,
                                     text=True, timeout=4, **NOWIN).stdout.split()
                if len(out) == 2:
                    info["commit"], info["date"] = out
                st = subprocess.run([git, "-C", repo, "status", "--porcelain", "--untracked-files=no"],
                                    capture_output=True, text=True, timeout=4, **NOWIN).stdout
                info["dirty"] = bool(st.strip())
            except Exception:
                pass
    _BUILD = info
    return info


UPDATING = False      # set by fling_update right before the setup runs: start nothing new


TOOL_ENV = None       # fn(program) → what adb / scrcpy get on top of the environment (fling_keys.adb_env), or None


def tool_env(exe: str) -> dict | None:
    """The whole environment for adb and scrcpy (FlingPort's own adb server); None: the usual one."""
    if TOOL_ENV is None or os.path.basename(str(exe)).lower().removesuffix(".exe") not in ("adb", "scrcpy"):
        return None
    extra = TOOL_ENV(exe)
    return {**os.environ, **extra} if extra else None


def _with_env(cmd, kw: dict) -> dict:
    if "env" not in kw and isinstance(cmd, (list, tuple)) and cmd:
        env = tool_env(cmd[0])
        if env:
            return {**kw, "env": env}
    return kw


_ENDING_AT = 0.0      # when Windows last asked this session to end (time.monotonic), 0: never


def session_end_seen() -> None:
    """Windows asked the programs of this session to close (sign-out, restart, shutdown)."""
    global _ENDING_AT
    import time
    _ENDING_AT = time.monotonic()


def session_ending() -> bool:
    """Windows is closing this session. A program started now cannot load its DLLs, and Windows
    shows "adb.exe - Application Error 0xc0000142" over the shutdown screen: start nothing.
    The question from Windows counts for a minute: a shutdown may still be called off."""
    if _ENDING_AT:
        import time
        if time.monotonic() - _ENDING_AT < 60:
            return True
    if not IS_WIN:
        return False
    try:
        import ctypes
        return bool(ctypes.windll.user32.GetSystemMetrics(0x2000))   # SM_SHUTTINGDOWN
    except Exception:
        return False


def quiet_child_errors() -> None:
    """Windows: a helper (adb, scrcpy, catt) that fails to start says so with its exit code, not
    with a system error window. Programs started from here inherit the setting."""
    if not IS_WIN:
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.SetErrorMode(k.GetErrorMode() | 0x0001)                    # SEM_FAILCRITICALERRORS
    except Exception:
        pass


def run(cmd, **kw) -> subprocess.CompletedProcess:
    """subprocess.run that never flashes a console window."""
    # FlingPort is about to close for the setup, or Windows is closing the session: no new catt / adb
    if UPDATING or session_ending():
        text = kw.get("text") or kw.get("encoding") or kw.get("errors") or kw.get("universal_newlines")
        return subprocess.CompletedProcess(cmd, 1, "" if text else b"", "" if text else b"")
    return subprocess.run(cmd, **NOWIN, **_with_env(cmd, kw))


def popen(cmd, **kw) -> subprocess.Popen:
    if session_ending():
        raise OSError("the Windows session is ending: nothing new is started")
    return subprocess.Popen(cmd, **NOWIN, **_with_env(cmd, kw))


def _exe(name: str) -> str:
    return name + ".exe" if IS_WIN else name


def find_catt() -> str:
    if FROZEN:                                   # the bundled build runs catt in-process: Fling.exe --catt …
        return sys.executable
    # catt installed next to this Python (a venv started without its Scripts / bin on PATH)
    here = os.path.join(os.path.dirname(sys.executable), _exe("catt"))
    if os.path.exists(here):
        return here
    found = shutil.which("catt")
    if found:
        return found
    for p in (os.path.join(HOME, ".local", "bin", _exe("catt")),
              os.path.join(DATA, "venv", "Scripts" if IS_WIN else "bin", _exe("catt"))):
        if os.path.exists(p):
            return p
    return os.path.join(HOME, ".local", "bin", _exe("catt"))


def catt_cmd(catt: str, args: list[str], files: bool = False) -> list[str]:
    """`files`: catt will serve a file from here. Then by FlingPort's own entry in a run from source and on
    Linux too, when its Python has catt: that one gives the file to the TV alone (fling_cast_files)."""
    if FROZEN:
        return [catt, "--catt", *args]
    if files:
        import importlib.util
        app = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fling_app.py")
        if os.path.isfile(app) and importlib.util.find_spec("catt"):
            return [sys.executable, app, "--catt", *args]
    # a newer yt-dlp was downloaded (fling_ytdlp), and this catt runs in our own Python: through the module
    # that checks it and loads it
    if os.path.isfile(os.path.join(DATA, "ytdlp", "state.json")) and \
            os.path.normcase(os.path.dirname(catt)) == os.path.normcase(os.path.dirname(sys.executable)):
        return [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "fling_ytdlp.py"), "catt", *args]
    return [catt, *args]


# Official Google platform-tools zips (ADB). Used when the binary is missing.
PLATFORM_TOOLS_PAGE = "https://developer.android.com/tools/releases/platform-tools"
_PLATFORM_TOOLS_ZIP = {
    "win": "https://dl.google.com/android/repository/platform-tools-latest-windows.zip",
    "linux": "https://dl.google.com/android/repository/platform-tools-latest-linux.zip",
    "mac": "https://dl.google.com/android/repository/platform-tools-latest-darwin.zip",
}


def platform_tools_zip_url() -> str:
    if IS_WIN:
        return _PLATFORM_TOOLS_ZIP["win"]
    if IS_MAC:
        return _PLATFORM_TOOLS_ZIP["mac"]
    return _PLATFORM_TOOLS_ZIP["linux"]


# With its output going to a pipe, catt (Python) writes in the ANSI code page on Windows: Cyrillic
# came back as mojibake and emoji crashed `catt info`. Force UTF-8, which is what catt_run decodes.
CATT_ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}


def _toolkit_choice(key: str) -> str | None:
    """The copy picked in the Tools window (fling_tools); None → the search below decides."""
    try:
        import fling_tools
        return fling_tools.resolve(key)
    except Exception as e:                       # the toolkit must never break finding a tool
        print("toolkit:", e, flush=True)
        return None


_FOUND: dict = {}          # tool → (path, when): which() walks every PATH folder (~7 ms on Windows)


def forget_found() -> None:
    _FOUND.clear()


def _found(key: str, fn):
    import time
    hit = _FOUND.get(key)
    now = time.monotonic()
    if hit and now - hit[1] < 10:
        return hit[0]
    path = fn()
    _FOUND[key] = (path, now)
    return path


def find_adb() -> str:
    return _found("adb", _find_adb)


def _find_adb() -> str:
    chosen = _toolkit_choice("adb")
    if chosen:
        return chosen
    found = shutil.which("adb")
    if found:
        return found
    cands = [os.path.join(DATA, "platform-tools", _exe("adb"))]
    if FROZEN:
        cands.insert(0, os.path.join(os.path.dirname(sys.executable), "platform-tools", _exe("adb")))
    if IS_WIN:
        cands.append(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk", "platform-tools", "adb.exe"))
    else:
        cands.append(f"{HOME}/Android/Sdk/platform-tools/adb")
    for p in cands:
        if os.path.exists(p):
            return p
    return cands[0] if cands else _exe("adb")


SCRCPY_DIR = os.path.join(DATA, "scrcpy")      # scrcpy downloaded by Fling on first use
SCRCPY_RELEASES = "https://api.github.com/repos/Genymobile/scrcpy/releases/latest"
# Without the API: /latest redirects to /tag/vX.Y and the files sit under /download/vX.Y/.
# github.com itself is not rate-limited like api.github.com (60 calls an hour per IP).
SCRCPY_LATEST_PAGE = "https://github.com/Genymobile/scrcpy/releases/latest"
SCRCPY_DOWNLOAD = "https://github.com/Genymobile/scrcpy/releases/download/"


def find_scrcpy() -> str | None:
    """scrcpy (TV screen + mouse): FlingPort's own download first, then the copy the setup
    ships next to Fling.exe, then PATH. A copy chosen in the Tools window wins."""
    return _found("scrcpy", _find_scrcpy)


def _find_scrcpy() -> str | None:
    chosen = _toolkit_choice("scrcpy")
    if chosen:
        return chosen
    own = os.path.join(SCRCPY_DIR, _exe("scrcpy"))
    if os.path.isfile(own):
        return own
    if FROZEN:
        shipped = os.path.join(os.path.dirname(sys.executable), "scrcpy", _exe("scrcpy"))
        if os.path.isfile(shipped):
            return shipped
    return shutil.which("scrcpy")


def scrcpy_asset_prefix() -> str | None:
    """Start of the release asset name for this computer, e.g. 'scrcpy-win64-'."""
    import platform
    m = platform.machine().lower()
    arm = m in ("arm64", "aarch64")
    if IS_WIN:
        return "scrcpy-winarm64-" if arm else ("scrcpy-win64-" if sys.maxsize > 2**32 else "scrcpy-win32-")
    if IS_MAC:
        return "scrcpy-macos-aarch64-" if arm else "scrcpy-macos-x86_64-"
    return "scrcpy-linux-x86_64-" if m in ("x86_64", "amd64") else None


def adb_available() -> bool:
    """True when an adb binary exists on disk (PATH, FlingPort data, or Android SDK)."""
    path = find_adb()
    return bool(path and os.path.exists(path))


# ---- Qt environment (call before importing PyQt6)

def _xwayland_scale() -> float:
    """KWin 'apply scaling themselves' for XWayland: match the desktop scale."""
    try:
        import configparser
        c = configparser.ConfigParser()
        c.read(os.path.expanduser("~/.config/kwinrc"))
        return float(c.get("Xwayland", "Scale", fallback="1"))
    except Exception:
        return 1.0


UI_SCALES = (0.85, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0)     # offered in Settings → Appearance


def system_scale() -> float:
    """Windows' "Text size" (Settings → Accessibility, 100 … 225 %): Qt doesn't know of it. As the nearest scale
    FlingPort offers, so that Appearance can show it."""
    if not IS_WIN:
        return 1.0
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Accessibility") as k:
            pct = int(winreg.QueryValueEx(k, "TextScaleFactor")[0])
    except (OSError, ValueError, TypeError):
        return 1.0
    return min((s for s in UI_SCALES if s >= 1.0), key=lambda s: abs(s - pct / 100))


def ui_scale(conf: dict | None = None) -> float:
    """The interface scale the user chose (conf "ui_scale"), kept within 0.75 … 2.5; not chosen: the system's
    text size. Read from fling.json when no conf is given: Qt isn't loaded yet then."""
    if conf is None:
        try:
            import json
            with open(CONF, "rb") as f:
                conf = json.loads(f.read().decode("utf-8-sig"))
        except Exception:
            conf = {}
    if not isinstance(conf, dict):
        return 1.0
    v = conf.get("ui_scale")
    if v is None:
        return system_scale()
    if isinstance(v, bool):
        return 1.0
    try:
        k = float(v)
    except (TypeError, ValueError):
        return 1.0
    return min(2.5, max(0.75, k)) if k == k else 1.0       # k != k: NaN


_SCALE_NONE = "none"          # FLING_UI_SCALE_BASE / _SET: "no QT_SCALE_FACTOR" (see _apply_ui_scale)


def _apply_ui_scale(env) -> None:
    """QT_SCALE_FACTOR = what the system (or whoever started us) asked for × the user's scale.
    A restarted FlingPort inherits this environment, so the value we wrote is remembered
    (FLING_UI_SCALE_SET) with the one it came from (FLING_UI_SCALE_BASE): seeing our own value
    again means "start from that base", anything else is a new base and wins.
    "Nothing" is written as _SCALE_NONE, never "": Windows drops an empty variable from the
    environment a child gets. Up to 0.13.2 it was "" (in FLING_SCALE_BASE / _SET), so on
    Windows the base got lost and a restart took our own 2 for the system's: 200 % → 85 %
    gave 170 %, and every later restart (an update's setup too) kept that wrong base."""
    def read(name):
        v = env.get(name)
        return "" if v == _SCALE_NONE else v
    given = env.get("QT_SCALE_FACTOR", "")
    old_base, old_set = env.pop("FLING_SCALE_BASE", None), env.pop("FLING_SCALE_SET", None)
    if read("FLING_UI_SCALE_BASE") is not None:
        if read("FLING_UI_SCALE_SET") == given:
            given = read("FLING_UI_SCALE_BASE")
    elif old_set is not None and old_set == given:      # started by a FlingPort ≤ 0.13.2
        given = "" if IS_WIN else (old_base or "")      # its Windows base can be that wrong one
    env["FLING_UI_SCALE_BASE"] = given or _SCALE_NONE
    base = given
    if IS_LINUX and env.get("QT_QPA_PLATFORM") == "xcb" and not base:
        base = str(_xwayland_scale())                   # KWin's XWayland scale: match the desktop
        env["QT_FONT_DPI"] = "96"
    try:
        k = float(base) if base else 1.0
    except ValueError:
        k = None                                        # a per-screen list "1;2": leave it as given
    if k is not None:
        k *= ui_scale()
        if base or abs(k - 1.0) > 0.001:                # every window, button and font follows it
            env["QT_SCALE_FACTOR"] = f"{k:g}"
        else:
            env.pop("QT_SCALE_FACTOR", None)
    env["FLING_UI_SCALE_SET"] = env.get("QT_SCALE_FACTOR") or _SCALE_NONE


def linux_qt_platform() -> str:
    """xcb while X11 or XWayland is there (KDE and the others: popups need real positioning).
    Wayland with no DISPLAY: the xcb plugin cannot start, so try Wayland. A value already in
    QT_QPA_PLATFORM is left alone by prepare_qt_env."""
    display = (os.environ.get("DISPLAY") or "").strip()
    wayland = (os.environ.get("WAYLAND_DISPLAY") or "").strip()
    if wayland and not display:
        return "wayland"
    return "xcb"


def prepare_qt_env() -> None:
    if IS_LINUX:
        os.environ.setdefault("QT_QPA_PLATFORM", linux_qt_platform())
    if IS_WIN:
        # Letters smoothed in shades of their own colour, as on a Mac or a phone. Qt's own engine for
        # Windows (DirectWrite) tints their edges red and blue whatever the font asks for, and that
        # shimmers on the panel's dark background on an ordinary 100 % screen.
        os.environ.setdefault("QT_QPA_PLATFORM", "windows:fontengine=freetype")
    _apply_ui_scale(os.environ)
    if IS_WIN:
        try:   # own taskbar / notification identity instead of "Python"
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(instance("Fling.Fling"))
        except Exception:
            pass


LOG_MAX = 2_000_000


class _LogStream:
    """print() → the log file with the time at the start of each line, and to the console
    as well when there is one (running from a terminal). Thread-safe."""

    def __init__(self, f, echo=None):
        self.f, self.echo = f, echo
        self._size = 0                       # written since the last look at the file's size
        self._bol = True
        self._lock = threading.Lock()
        self.encoding = "utf-8"

    def write(self, s):
        if not s:
            return 0
        import time
        with self._lock:
            out = []
            for part in s.splitlines(keepends=True):
                if self._bol:
                    t = time.time()
                    out.append(time.strftime("%m-%d %H:%M:%S", time.localtime(t)) + f".{int(t * 1000) % 1000:03d} ")
                out.append(part)
                self._bol = part.endswith("\n")
            try:
                self.f.write("".join(out))
                self._size += sum(map(len, out))
                if self._size > LOG_MAX // 8:
                    self._size = 0
                    self._cut()
            except Exception:
                pass
            if self.echo is not None:
                try:
                    self.echo.write(s)
                except Exception:
                    pass
        return len(s)

    def _cut(self):
        """FlingPort can run for months, and one error told every 2 s is 20 MB a day. The file is emptied,
        not renamed: Windows doesn't rename an open one, and faulthandler writes to it too."""
        self.f.flush()
        if os.fstat(self.f.fileno()).st_size > LOG_MAX:
            shutil.copyfile(LOG, LOG + ".old")
            self.f.truncate(0)

    def flush(self):
        for x in (self.f, self.echo):
            try:
                x and x.flush()
            except Exception:
                pass

    def isatty(self):
        return False

    def fileno(self):
        return self.f.fileno()


def setup_logging() -> None:
    """Everything printed goes to the log file (app.log, 2 MB, then app.log.old), with the
    time; a terminal still shows it. Hard crashes (faulthandler) and exceptions in threads
    land there too. Settings → About → "Report for the developer" packs it up (fling_report)."""
    try:
        private_dir(DATA)
        private_dir(CACHE)
        if os.path.exists(LOG) and os.path.getsize(LOG) > LOG_MAX:
            os.replace(LOG, LOG + ".old")
        f = open(LOG, "a", buffering=1, encoding="utf-8", errors="replace")
    except Exception:
        return
    console = None if (sys.stdout is None or (IS_WIN and FROZEN)) else sys.stdout
    sys.stdout = sys.stderr = _LogStream(f, console)
    print(f"---- FlingPort start: pid {os.getpid()}, {OS_NAME}, python {sys.version.split()[0]}, "
          f"{'installed' if FROZEN else 'source'}", flush=True)
    try:
        import faulthandler
        faulthandler.enable(file=f, all_threads=True)          # a crash in Qt / C code: the stacks
    except Exception:
        pass

    def thread_hook(a):
        import traceback
        print(f"thread {a.thread.name if a.thread else '?'} crashed:", flush=True)
        traceback.print_exception(a.exc_type, a.exc_value, a.exc_traceback)
    threading.excepthook = thread_hook


def key_name(vk: int) -> str:
    """The key's label on this keyboard ("Q", "F5", "Tab"), for the "this key does nothing" hint."""
    if not IS_WIN:
        return f"0x{vk:02X}"
    try:
        import ctypes
        u = ctypes.windll.user32
        sc = u.MapVirtualKeyW(vk, 0)
        ext = vk in (0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x6F, 0x90)
        buf = ctypes.create_unicode_buffer(32)
        if u.GetKeyNameTextW((sc << 16) | (1 << 24 if ext else 0), buf, 32) > 0:
            return buf.value
    except Exception:
        pass
    return f"0x{vk:02X}"


def qt_log_handler(mode, ctx, msg) -> None:
    """Qt's own warnings ("QWindowsWindow::setGeometry…", "QPainter…") into the log too."""
    if "does not support setting window opacity" in msg:       # Wayland, at every step of a fade
        return
    try:
        kind = getattr(mode, "name", str(mode)).replace("Qt", "").replace("Msg", "").lower()
        print(f"qt {kind}: {msg}", flush=True)
    except Exception:
        pass


def translucent_ok(conf: dict) -> bool:
    """Rounded, see-through panel corners need a compositing GPU path.  Remote Desktop,
    some VMs and old Intel/AMD drivers paint the transparent corners black — use a
    plain square panel there.  Override with "solid_panel": true/false in fling.json
    or FLING_SOLID_PANEL=1."""
    if os.environ.get("FLING_SOLID_PANEL") == "1" or conf.get("solid_panel") is True:
        return False
    if conf.get("solid_panel") is False:
        return True
    if IS_WIN:
        try:
            import ctypes
            if ctypes.windll.user32.GetSystemMetrics(0x1000):      # SM_REMOTESESSION
                return False
            enabled = ctypes.c_int(0)
            ctypes.windll.dwmapi.DwmIsCompositionEnabled(ctypes.byref(enabled))
            return bool(enabled.value)
        except Exception:
            return True
    if IS_LINUX:                                # X11 with no compositor: black corners
        import fling_linux
        return fling_linux.composited()
    return True


MONO_FONT = "Consolas" if IS_WIN else "Menlo" if IS_MAC else "monospace"

# ---- the end of the session, other programs' help (Linux)

def quit_on_signals(app) -> None:
    """Linux: the end of the session, `kill` and a closed terminal end FlingPort as "Quit" does: files are no
    longer served, the media controls and the keys are let go. Python's own handler would wait until Qt
    next runs some Python; the socket wakes it at once."""
    if not IS_LINUX:
        return
    import signal
    import socket
    from PyQt6.QtCore import QSocketNotifier
    ours, theirs = socket.socketpair()
    for s in (ours, theirs):
        s.setblocking(False)
    asked = []

    def stop(num, _frame):
        if asked:                                          # asked again: now
            hard_exit(128 + num)
        asked.append(num)

    def woken(*_):
        try:
            ours.recv(64)
        except OSError:
            pass
        if asked:
            app.quit()
    note = QSocketNotifier(ours.fileno(), QSocketNotifier.Type.Read, app)
    note.activated.connect(woken)
    app._fling_signals = note, ours, theirs
    signal.set_wakeup_fd(theirs.fileno(), warn_on_full_buffer=False)
    for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        if signal.getsignal(s) != signal.SIG_IGN:          # nohup
            signal.signal(s, stop)


def wayland_clipboard() -> str:
    """Linux: the text copied in a Wayland program. FlingPort's windows run through XWayland, and the desktop
    hands the clipboard over there only while one of them is in use; `fling clip` from a key has none."""
    if not (IS_LINUX and os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-paste")):
        return ""
    try:
        r = run(["wl-paste", "--no-newline", "--type", "text"], stdin=subprocess.DEVNULL, capture_output=True, timeout=2)
        return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired) as e:
        print("clipboard:", type(e).__name__, flush=True)
        return ""


# ---- processes / files

def process_running(*names: str) -> bool:
    """Is any process with one of these executable names running?"""
    if IS_WIN:
        # The process list straight from Windows (~2 ms): tasklist.exe cost 0.3 s of CPU every 2 s.
        try:
            import ctypes
            from ctypes import wintypes as W

            class PE(ctypes.Structure):
                _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD),
                            ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", W.DWORD),
                            ("cntThreads", W.DWORD), ("th32ParentProcessID", W.DWORD),
                            ("pcPriClassBase", ctypes.c_long), ("dwFlags", W.DWORD),
                            ("szExeFile", W.WCHAR * 260)]

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateToolhelp32Snapshot.restype = W.HANDLE
            k32.CreateToolhelp32Snapshot.argtypes = [W.DWORD, W.DWORD]
            k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [W.HANDLE, ctypes.POINTER(PE)]
            k32.CloseHandle.argtypes = [W.HANDLE]
            snap = k32.CreateToolhelp32Snapshot(0x2, 0)              # TH32CS_SNAPPROCESS
            if snap and snap != W.HANDLE(-1).value:
                want = {n.lower() + ".exe" for n in names}
                try:
                    e = PE()
                    e.dwSize = ctypes.sizeof(PE)
                    ok = k32.Process32FirstW(snap, ctypes.byref(e))
                    while ok:
                        if e.szExeFile.lower() in want:
                            return True
                        ok = k32.Process32NextW(snap, ctypes.byref(e))
                    return False
                finally:
                    k32.CloseHandle(snap)
        except Exception:
            pass                 # fall back to tasklist below
        try:
            out = run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=4).stdout.lower()
        except Exception:
            return True          # can't tell: don't hide the tab
        return any(f'"{n.lower()}.exe"' in out for n in names)
    for n in names:
        if run(["pgrep", "-x", n], capture_output=True).returncode == 0:
            return True
    return any(run(["pgrep", "-f", f"/{n}/{n}"], capture_output=True).returncode == 0 for n in names)


def firefox_session_files() -> list[str]:
    if IS_WIN:
        roam = os.environ.get("APPDATA", "")
        return glob.glob(os.path.join(roam, "Mozilla", "Firefox", "Profiles", "*",
                                      "sessionstore-backups", "recovery.jsonlz4"))
    if IS_MAC:
        return glob.glob(f"{HOME}/Library/Application Support/Firefox/Profiles/*/sessionstore-backups/recovery.jsonlz4")
    # the snap, the usual place, where newer ones keep it (XDG), the Flatpak
    return [f for d in ("snap/firefox/common/.mozilla", ".mozilla", ".config/mozilla", ".var/app/org.mozilla.firefox/.mozilla",
                        ".var/app/org.mozilla.firefox/config/mozilla")
            for f in glob.glob(f"{HOME}/{d}/firefox/*/sessionstore-backups/recovery.jsonlz4")]


def open_path(path: str) -> None:
    """Open a file with its default app."""
    try:
        if IS_WIN:
            os.startfile(path)                     # noqa: the Windows shell
        elif IS_MAC:
            popen(["open", path])
        else:
            p = popen(["xdg-open", path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            def look():                            # it may live as long as the program it opened
                if p.wait() in (3, 4):             # "a required tool is missing", "the action failed"
                    print("open: xdg-open found nothing to open it with", flush=True)
                    TELL(CANT_OPEN + path)
            threading.Thread(target=look, daemon=True, name="fling-open").start()
    except Exception as e:
        print("open:", e, flush=True)
        if IS_LINUX and isinstance(e, FileNotFoundError):          # small systems come without xdg-utils
            TELL(CANT_OPEN + path)


CANT_OPEN = "Не удалось открыть. Откройте сами: "


def TELL(msg: str) -> None:                        # fling_app puts its notify_send here: in the user's language
    notify(msg)


def _bus_notify(title: str, msg: str, icon: str) -> None:
    """The same notice straight over D-Bus: there is no notify-send on this system."""
    from PyQt6.QtCore import QMetaType, QVariant
    from PyQt6.QtDBus import QDBusConnection, QDBusMessage

    def typed(value, kind):
        v = QVariant(value)
        v.convert(QMetaType(kind.value))
        return v
    m = QDBusMessage.createMethodCall("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                                      "org.freedesktop.Notifications", "Notify")
    m.setArguments(["FlingPort", typed(0, QMetaType.Type.UInt), icon, title, msg,
                    typed([], QMetaType.Type.QStringList), {}, typed(-1, QMetaType.Type.Int)])
    QDBusConnection.sessionBus().send(m)


# Notifications: Linux uses notify-send; on Windows the tray icon shows a toast.
# fling_app installs the tray-based notifier with set_notifier().
_notifier = None


def set_notifier(fn) -> None:
    global _notifier
    _notifier = fn


_panel_notifier = None                 # the panel's own place for messages, asked first (fling_notice)


def set_panel_notifier(fn) -> None:
    global _panel_notifier
    _panel_notifier = fn


def notify(msg: str, title: str | None = None, icon=None) -> None:
    """A notice from FlingPort. `title`: in place of "FlingPort" on top; `icon`: a picture of what
    the notice is about (a PNG file, or what the installed notifier takes) in place of FlingPort's.
    In the panel while that is on the screen, else the system's notification."""
    try:
        if _panel_notifier and _panel_notifier(msg, title, icon):
            return
    except RuntimeError as e:                      # the panel is gone already (quitting)
        print("notice:", e, flush=True)
    system_notify(msg, title, icon)


def announce(window, text: str) -> None:
    """Have a screen reader say `text` (a message that came up without taking the focus). Windows only:
    PyQt has no door to Qt's own announcements, so it goes to UI Automation with the window as its source."""
    if not IS_WIN:
        return
    try:
        import ctypes
        uia = ctypes.WinDLL("uiautomationcore")
        if not uia.UiaClientsAreListening():       # nobody reads the screen
            return
        host = ctypes.c_void_p()
        uia.UiaHostProviderFromHwnd.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        if uia.UiaHostProviderFromHwnd(int(window.winId()), ctypes.byref(host)) or not host:
            return
        ole = ctypes.WinDLL("oleaut32")
        ole.SysAllocString.restype, ole.SysAllocString.argtypes = ctypes.c_void_p, [ctypes.c_wchar_p]
        ole.SysFreeString.argtypes = [ctypes.c_void_p]
        words = ole.SysAllocString(text), ole.SysAllocString("FlingPort")
        try:                                       # NotificationKind_Other, NotificationProcessing_All
            fn = uia.UiaRaiseNotificationEvent
            fn.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
            fn(host, 4, 2, *words)
        finally:
            for w in words:
                ole.SysFreeString(w)
            table = ctypes.cast(ctypes.cast(host, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(host)       # Release
    except (OSError, AttributeError) as e:         # Windows 10 before 1709 has no such call
        print("announce:", e, flush=True)


def system_notify(msg: str, title: str | None = None, icon=None) -> None:
    """The system's own notification, whatever is on the screen."""
    if _notifier:
        _notifier(msg, title, icon)
        return
    if IS_LINUX:
        if hasattr(icon, "save"):                  # the cover of what plays, a QPixmap: as a file
            pic = os.path.join(CACHE, "notice.png")
            icon = pic if icon.save(pic, "PNG") else None
        icon = icon if isinstance(icon, str) else "video-display"
        try:                                       # "--": a title may begin with a dash
            popen(["notify-send", "-a", "FlingPort", "-i", icon, "-h", f"string:desktop-entry:{desktop_id()}", "--",
                   title or "FlingPort", msg], stderr=subprocess.DEVNULL)
        except OSError:
            try:
                _bus_notify(title or "FlingPort", msg, icon)
            except Exception as e:
                print("notice:", e, flush=True)


if IS_WIN:
    import ctypes

    class _SystemPowerStatus(ctypes.Structure):
        """Win32 SYSTEM_POWER_STATUS. Share the layout, never the live reading."""
        _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]


def on_battery() -> bool:
    """True when the computer runs on battery (no AC adapter online)."""
    if IS_WIN:
        try:
            s = _SystemPowerStatus()
            if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
                return s.ACLineStatus == 0
        except Exception:
            pass
        return False
    for f in glob.glob("/sys/class/power_supply/*/online"):
        try:
            if "AC" in f or "ADP" in f or "ACAD" in f:
                return open(f).read().strip() == "0"
        except Exception:
            pass
    return False


# ---- launching FlingPort itself

# The launcher script that started this FlingPort puts its own path here (linux/fling, the .deb's
# /usr/bin/flingport, the AppImage's AppRun with $APPIMAGE). Restart and the login entry run that
# again, so a system package or an AppImage restarts itself, not a ~/.local install that may not exist.
LAUNCHER_ENV = "FLING_LAUNCHER"
LEGACY_LAUNCHER = os.path.join(HOME, ".local", "bin", "fling")      # linux/install.sh's, before FLING_LAUNCHER


def _runnable(path: str) -> bool:
    return bool(path) and os.path.isfile(path) and os.access(path, os.X_OK)


def launcher() -> list[str]:
    """The command (without arguments) that starts this FlingPort on Linux / macOS from source:
    $FLING_LAUNCHER; else ~/.local/bin/fling when this is linux/install.sh's copy (a launcher from
    before FLING_LAUNCHER started it); else this Python with this script."""
    env = os.environ.get(LAUNCHER_ENV, "")
    if _runnable(env):
        return [os.path.abspath(env)]
    script = os.path.abspath(sys.argv[0]) if sys.argv and sys.argv[0] else ""
    installed = os.path.join(HOME, ".local", "share", "fling")
    if script and os.path.dirname(script) == installed and _runnable(LEGACY_LAUNCHER):
        return [LEGACY_LAUNCHER]
    return [sys.executable, script] if script else [sys.executable]


def self_command(*args: str) -> list[str]:
    """Command line that starts FlingPort with these arguments (for autostart / restart)."""
    if FROZEN:
        return [sys.executable, *args]
    script = os.path.abspath(sys.argv[0])
    if IS_WIN:
        py = sys.executable
        if os.path.basename(py).lower() == "fling.exe":         # installer's branded launcher
            return [py, script, *args]
        d = os.path.dirname(py)
        for name in ("Fling.exe", "pythonw.exe"):               # no console window
            w = os.path.join(d, name)
            if os.path.exists(w):
                return [w, script, *args]
        return [py, script, *args]
    return [*launcher(), *args]


def restart_command(pid: int | str) -> list[str]:
    """Linux: a shell that waits (up to 15 s) for FlingPort `pid` to exit, then starts it again."""
    import shlex
    start = shlex.join(self_command("show"))
    return ["bash", "-c", f"for i in $(seq 75); do kill -0 {int(pid)} 2>/dev/null || break; sleep 0.2; done; "
                          f"exec {start}"]


def restart_app() -> None:
    """Start a fresh FlingPort that waits for this one to exit (theme / language switch)."""
    pid = str(os.getpid())
    if IS_LINUX and not PROFILE:
        popen(restart_command(pid), start_new_session=True)
        return
    flags = 0x00000008 | 0x00000200 if IS_WIN else 0      # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(self_command("--after-restart", pid, "show"), creationflags=flags, close_fds=True)


def wait_pid_exit(pid: int, timeout: float) -> bool:
    """Wait until process `pid` has exited; True if it did within `timeout` seconds."""
    if IS_WIN:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000, False, pid)           # SYNCHRONIZE
        if not h:
            return True                                     # already gone
        try:
            return k.WaitForSingleObject(h, int(timeout * 1000)) == 0
        finally:
            k.CloseHandle(h)
    import time
    end = time.time() + timeout
    while time.time() < end:
        try:
            os.kill(pid, 0)
        except OSError:
            return True
        time.sleep(0.1)
    return False


def hard_exit(code: int) -> None:
    """Leave right away, without waiting for worker threads (see fling_app.main)."""
    for f in (sys.stdout, sys.stderr):
        try:
            f and f.flush()
        except Exception:
            pass
    os._exit(code or 0)


# ---- guard (Windows)
# fling-guard.exe (guard/, Rust) checks the install against its signed file list and puts FlingPort
# into a Job Object: every program it starts must be listed, in an admin-only folder or signed.
# FlingPort checks the guard first (same list, same key), so a swapped guard is not started.

GUARD_EXE = "fling-guard.exe"
# Tools outside the install (adb, scrcpy found or installed by the Tools window):
# "sha256  full path" per line. The guard lets exactly these files run — same path,
# same bytes. Written only by fling_tools: a verified download, a copy found in a
# standard place (SDK, PATH, WinGet…) or a file the user picked.
GUARD_TRUSTED = os.path.join(DATA, "guard-trusted.txt")
_TRUST_LOCK = threading.Lock()


def trust_tool(exe: str) -> None:
    """Add exe and the other programs in its folder (adb.exe + fastboot.exe…) to the
    guard's list of trusted tools, with their current SHA-256."""
    if not IS_WIN or not exe or exe.startswith("\\\\") or not os.path.isfile(exe):
        return
    import hashlib
    folder = os.path.dirname(os.path.abspath(exe))
    found = {}
    # Only the picked program and its known companions — not every .exe in that folder (a
    # tool picked in Downloads must not make everything in Downloads trusted).
    companions = {"adb.exe", "fastboot.exe", "scrcpy.exe", "scrcpy-noconsole.exe",
                  "etc1tool.exe", "hprof-conv.exe", "make_f2fs.exe", "make_f2fs_casefold.exe",
                  "mke2fs.exe", "sqlite3.exe"}
    try:
        names = [n for n in os.listdir(folder) if n.lower() in companions]
    except OSError:
        names = []
    if os.path.basename(exe) not in names:
        names.append(os.path.basename(exe))
    for n in names:
        p = os.path.join(folder, n)
        try:
            h = hashlib.sha256()
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            found[os.path.normcase(p)] = (h.hexdigest(), p)
        except OSError:
            continue
    with _TRUST_LOCK:
        lines = {}
        try:
            with open(GUARD_TRUSTED, encoding="utf-8") as f:
                for l in f:
                    hx, _, path = l.rstrip("\r\n").partition("  ")
                    if len(hx) == 64 and path:
                        lines[os.path.normcase(path)] = (hx, path)
        except OSError:
            pass
        if all(lines.get(k) == v for k, v in found.items()):
            return
        lines.update(found)
        os.makedirs(DATA, exist_ok=True)
        tmp = GUARD_TRUSTED + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for hx, path in sorted(lines.values(), key=lambda v: v[1].lower()):
                f.write(f"{hx}  {path}\n")
        os.replace(tmp, GUARD_TRUSTED)


def _pubkey(text: str) -> bytes | None:
    """The raw Ed25519 key in a .pub file; None for an empty slot, and for anything but one good key
    (the same rules as fling-guard's check.rs)."""
    import base64
    lines = [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("untrusted comment:")]
    try:
        raw = base64.b64decode(lines[0], validate=True) if len(lines) == 1 else b""
    except ValueError:
        return None
    return raw if len(raw) == 42 and raw[:2] == b"Ed" and any(raw[10:]) else None


def _release_pubkeys() -> list[bytes]:
    """The keys a release may be signed with: security/fling-release.pub, and the spare one kept offline
    in security/fling-spare.pub (SECURITY.md) once there is one. Both are bundled."""
    keys = []
    for name in ("fling-release.pub", "fling-spare.pub"):
        for base in (getattr(sys, "_MEIPASS", ""), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")):
            try:
                with open(os.path.join(base, "security", name), encoding="utf-8") as f:
                    k = _pubkey(f.read())
            except (OSError, ValueError):
                continue
            if k:
                keys.append(k)
            break
    return keys


def minisign_verify(data: bytes, sig_text: str, pub: bytes) -> str:
    """Check a minisign signature (prehashed Ed25519 "ED"); returns the trusted comment.
    Raises ValueError when it does not match."""
    import base64
    import hashlib
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.exceptions import InvalidSignature
    lines = sig_text.splitlines()
    if len(lines) < 4 or not lines[2].startswith("trusted comment: "):
        raise ValueError("not a minisign signature")
    sig = base64.b64decode(lines[1])
    glob_sig = base64.b64decode(lines[3])
    tc = lines[2][len("trusted comment: "):]
    if len(sig) != 74 or sig[:2] != b"ED" or sig[2:10] != pub[2:10] or len(glob_sig) != 64:
        raise ValueError("signature is not from the release key")
    key = Ed25519PublicKey.from_public_bytes(pub[10:])
    try:
        key.verify(sig[10:], hashlib.blake2b(data, digest_size=64).digest())
        key.verify(glob_sig, sig[10:] + tc.encode())
    except InvalidSignature:
        raise ValueError("the signature does not match") from None
    return tc


def _signer(sig_text: str, pubs: list[bytes]) -> bytes:
    """The one of `pubs` the signature names; the first when it names none (minisign_verify refuses it)."""
    import base64
    try:
        named = base64.b64decode(sig_text.splitlines()[1])[2:10]
    except (IndexError, ValueError):
        named = b""
    return next((p for p in pubs if p[2:10] == named), pubs[0])


def guard_state(app_dir: str) -> tuple[str, str]:
    """("signed" | "unsigned" | "source" | "tampered", detail) for the install in app_dir.
    Quick: checks the list's signature and the guard's own hash only."""
    import hashlib
    man = os.path.join(app_dir, "fling.manifest")
    if not os.path.isfile(man):
        return "source", "no fling.manifest"
    with open(man, "rb") as f:
        data = f.read()
    pubs = _release_pubkeys()
    try:
        with open(man + ".minisig", encoding="utf-8") as f:
            sig = f.read()
        if not pubs:
            raise ValueError("no release key in this build")
        lines = data.decode().splitlines()
        want_tc = f"fling-manifest version={lines[1][8:]} platform={lines[2][9:]}"
        if minisign_verify(data, sig, _signer(sig, pubs)) != want_tc:
            raise ValueError("signed for something else")
        signed = True
    except (OSError, ValueError, IndexError, ImportError) as e:
        signed, why = False, str(e) or type(e).__name__
    entry = next((l.split("  ", 1)[0] for l in data.decode(errors="replace").splitlines()
                  if l.lower().endswith("  " + GUARD_EXE)), None)
    exe = os.path.join(app_dir, GUARD_EXE)
    if entry and os.path.isfile(exe):
        h = hashlib.sha256()
        with open(exe, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() != entry.lower():
            return "tampered", f"{GUARD_EXE} differs from the list"
    return ("signed", "ok") if signed else ("unsigned", why)


_GUARD_PROC: subprocess.Popen | None = None


def guard_required() -> bool:
    """A release build (windows/build.ps1 -Official) never runs without its guard: deleting
    fling-guard.exe or setting FLING_NO_GUARD must not switch the protection off. Two signs,
    either is enough: the flag baked into build-info.json, or a signed fling.manifest next
    to Fling.exe. Builds from source and test builds only report."""
    if not (IS_WIN and FROZEN):
        return False
    app_dir = os.path.dirname(sys.executable)
    return bool(build_info().get("official")) or os.path.isfile(os.path.join(app_dir, "fling.manifest.minisig"))


def start_guard() -> str:
    """Start fling-guard for this process (Windows). Returns the install state:
    off | source | signed | unsigned | tampered | missing (the caller refuses to run on the
    last two when guard_required())."""
    global _GUARD_PROC
    if not IS_WIN or (os.environ.get("FLING_NO_GUARD") and not guard_required()):
        return "off"
    if FROZEN:
        app_dir = os.path.dirname(sys.executable)
    else:                                   # from source: guard/target/release, report only
        app_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "guard", "target", "release")
    exe = os.path.join(app_dir, GUARD_EXE)
    if not os.path.isfile(exe):
        print("guard: missing", flush=True)
        return "missing"
    state, detail = guard_state(app_dir) if FROZEN else ("source", "")
    print(f"guard: {state} {detail}", flush=True)
    if state == "tampered":
        return state                        # never start a guard that is not ours
    if state == "unsigned" and guard_required():
        # A release build's file list must carry its signature: an unsigned list (signature
        # gone or wrong) could vouch for any guard — don't start it, refuse like a changed file.
        print("guard: unsigned list in a release build — refusing", flush=True)
        return "tampered"
    try:
        _GUARD_PROC = subprocess.Popen([exe, "watch", str(os.getpid())], close_fds=True,
                                       env={**os.environ, "LOCALAPPDATA": PROFILE} if PROFILE else None,
                                       creationflags=0x00000008 | 0x00000200 | 0x08000000)  # detached, no window
    except OSError as e:
        print("guard:", e, flush=True)
        return "missing"
    return state


def guard_alive() -> bool | None:
    """Is the guard this FlingPort started still running? None when no guard was started."""
    if _GUARD_PROC is None:
        return None
    return _GUARD_PROC.poll() is None


# ---- LIVE windows left behind (Windows)

OWNER_ENV = "FLING_OWNER"       # Linux: in the environment of the TV's window, the pid of its FlingPort


def from_packages(text: str) -> str:
    """A message with "sudo apt install adb" (or scrcpy) in it, with the command of this Linux instead."""
    if not IS_LINUX or shutil.which("apt-get"):
        return text
    how = next((c for exe, c in (("pacman", "sudo pacman -S"), ("dnf", "sudo dnf install"),
                                 ("zypper", "sudo zypper install"), ("apk", "sudo apk add")) if shutil.which(exe)), "")
    return text.replace("sudo apt install adb", how + " android-tools").replace("sudo apt install", how) if how else text


def _reap_linux(proc: str = "/proc", kill=os.kill) -> int:
    """scrcpy windows (LIVE, the TV's screen) of a FlingPort that is gone, found by OWNER_ENV."""
    import signal
    n = 0
    try:
        pids = [p for p in os.listdir(proc) if p.isdigit()]
    except OSError:
        return 0
    for pid in pids:
        try:
            with open(os.path.join(proc, pid, "environ"), "rb") as f:         # only this user's can be read
                owner = next((v[len(OWNER_ENV) + 1:].decode() for v in f.read().split(b"\0")
                              if v.startswith(OWNER_ENV.encode() + b"=")), "")
            with open(os.path.join(proc, pid, "cmdline"), "rb") as f:
                exe = os.path.basename(f.read().split(b"\0")[0]).decode(errors="replace")
            if exe != "scrcpy" or not owner.isdigit():                        # its adb ends with it
                continue
            try:
                with open(os.path.join(proc, owner, "cmdline"), "rb") as f:
                    if b"fling" in f.read():
                        continue                                              # still there
            except OSError:
                pass
            kill(int(pid), signal.SIGTERM)
            n += 1
        except (OSError, ValueError):
            continue
    return n


def reap_orphan_live() -> int:
    """Close LIVE windows whose FlingPort is gone. Each LIVE scrcpy window is titled
    "fling-live-<pid of its FlingPort>-…"; when that FlingPort was killed (a forced restart, a crash)
    the window stayed and kept the TV's screen streaming. Only scrcpy.exe windows with that
    title and a dead owner are closed — never another program's. Returns how many."""
    if IS_LINUX:
        return _reap_linux()
    if not IS_WIN:
        return 0
    import ctypes
    import re
    from ctypes import wintypes as W
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = W.HANDLE
    k32.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    k32.CloseHandle.argtypes = [W.HANDLE]
    k32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
    k32.TerminateProcess.argtypes = [W.HANDLE, ctypes.c_uint]
    k32.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD)]
    found: list[tuple[int, int]] = []                  # (window's process, its FlingPort's pid)
    PROC = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

    def each(hwnd, _):
        n = u32.GetWindowTextLengthW(hwnd)
        if 12 < n < 120:
            buf = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(hwnd, buf, n + 1)
            m = re.match(r"fling-live-(\d+)-", buf.value)
            if m:
                pid = W.DWORD()
                u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                found.append((pid.value, int(m.group(1))))
        return True
    u32.EnumWindows(PROC(each), 0)

    def alive(pid: int) -> bool:
        h = k32.OpenProcess(0x00100000, False, pid)    # SYNCHRONIZE
        if not h:
            return False
        try:
            return k32.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT: still running
        finally:
            k32.CloseHandle(h)

    closed = 0
    for proc, owner in {f for f in found}:
        if owner == os.getpid() or alive(owner):
            continue
        h = k32.OpenProcess(0x0001 | 0x1000, False, proc)  # TERMINATE | QUERY_LIMITED_INFORMATION
        if not h:
            continue
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = W.DWORD(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) and \
                    os.path.basename(buf.value).lower() == "scrcpy.exe":
                k32.TerminateProcess(h, 0)
                closed += 1
                print(f"live: closed a LIVE window left by FlingPort {owner}", flush=True)
        finally:
            k32.CloseHandle(h)
    return closed


# ---- helpers before an update (Windows)

def kill_helpers(keep: tuple[int, ...] = ()) -> int:
    """Before the setup replaces the install: stop the helpers FlingPort started
    (`Fling.exe --catt …` scans, adb, scrcpy…) and its adb server, so none of them writes to
    a pipe that is gone or holds a file open. Only FlingPort's own programs (see `ours`), never an
    app the shell opened for us; fling-guard and the pids in `keep` (the setup itself) are left
    alone. Returns how many were stopped.
    Plain kernel32 calls: no taskkill.exe for the guard to check."""
    if not IS_WIN:
        return 0
    import ctypes
    from ctypes import wintypes as W

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", W.DWORD),
                    ("cntThreads", W.DWORD), ("th32ParentProcessID", W.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", W.DWORD),
                    ("szExeFile", W.WCHAR * 260)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    H = W.HANDLE
    k32.CreateToolhelp32Snapshot.restype, k32.CreateToolhelp32Snapshot.argtypes = H, [W.DWORD, W.DWORD]
    k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [H, ctypes.POINTER(PE)]
    k32.OpenProcess.restype, k32.OpenProcess.argtypes = H, [W.DWORD, W.BOOL, W.DWORD]
    k32.CloseHandle.argtypes = [H]
    k32.TerminateProcess.argtypes = [H, ctypes.c_uint]
    k32.WaitForSingleObject.argtypes = [H, W.DWORD]
    k32.QueryFullProcessImageNameW.argtypes = [H, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD)]
    k32.GetProcessTimes.argtypes = [H] + [ctypes.POINTER(W.FILETIME)] * 4
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)              # TH32CS_SNAPPROCESS
    if not snap or snap == H(-1).value:
        return 0
    procs: dict[int, int] = {}                               # pid -> parent pid
    names: dict[int, str] = {}
    try:
        e = PE()
        e.dwSize = ctypes.sizeof(PE)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            procs[e.th32ProcessID] = e.th32ParentProcessID
            names[e.th32ProcessID] = e.szExeFile.lower()
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)

    def info(pid) -> tuple[str, int]:
        """(image path, creation time) — ("", 0) when we can't look."""
        h = k32.OpenProcess(0x1000, False, pid)              # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return "", 0
        try:
            buf, n = ctypes.create_unicode_buffer(1024), W.DWORD(1024)
            path = buf.value if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
            t = [W.FILETIME() for _ in range(4)]
            made = (t[0].dwHighDateTime << 32 | t[0].dwLowDateTime) if k32.GetProcessTimes(h, *map(ctypes.byref, t)) else 0
            return path, made
        finally:
            k32.CloseHandle(h)

    # Only Fling's own programs: the install folder (Fling.exe --catt, adb, scrcpy, the guard
    # aside), FlingPort's data folder (scrcpy downloaded later) and tools the user let FlingPort use
    # (guard-trusted.txt). Never what the shell opened for us — a browser for a link, Notepad
    # for the log — even though Windows lists FlingPort as their parent.
    roots = [os.path.normcase(DATA) + os.sep]
    if FROZEN:
        roots.append(os.path.normcase(os.path.dirname(sys.executable)) + os.sep)
    own_files = set()
    try:
        for line in open(GUARD_TRUSTED, encoding="utf-8"):
            parts = line.strip().split(None, 1)
            if len(parts) == 2:
                own_files.add(os.path.normcase(parts[1]))
    except OSError:
        pass
    if not FROZEN:                                           # from source: our python is ours too
        for exe in {sys.executable, getattr(sys, "_base_executable", sys.executable)}:
            own_files.add(os.path.normcase(exe))

    def inside(path) -> bool:
        p = os.path.normcase(path)
        return bool(p) and os.path.basename(p) != GUARD_EXE and any(p.startswith(r) for r in roots)

    def ours(path) -> bool:
        return inside(path) or (bool(path) and os.path.normcase(path) in own_files)

    me = os.getpid()
    cache: dict[int, tuple[str, int]] = {}
    def look(pid):
        if pid not in cache:
            cache[pid] = info(pid)
        return cache[pid]

    targets: set[int] = set()
    todo = [me]
    while todo:
        p = todo.pop()
        p_made = look(p)[1]
        for pid, parent in procs.items():
            if parent != p or pid in targets or pid == me or pid in keep:
                continue                                    # keep: the setup and whatever it starts
            path, made = look(pid)
            if p_made and made and made < p_made:
                continue                                    # older than its "parent": a reused pid, not ours
            todo.append(pid)                                # look below it either way
            if ours(path):
                targets.add(pid)
    # The adb server outlives the client that started it, so it isn't below us: find it by
    # path — only FlingPort's own copies (install / data folder). An adb of the user's Android SDK
    # (trusted in guard-trusted.txt) may serve Android Studio: never stop that one.
    for pid in procs:
        if names.get(pid) == "adb.exe" and pid != me and pid not in targets and pid not in keep                 and inside(look(pid)[0]):
            targets.add(pid)
    n = 0
    for pid in targets:
        h = k32.OpenProcess(0x0001 | 0x100000, False, pid)  # PROCESS_TERMINATE | SYNCHRONIZE
        if not h:
            continue
        try:
            if k32.TerminateProcess(h, 0):
                k32.WaitForSingleObject(h, 2000)
                n += 1
        finally:
            k32.CloseHandle(h)
    return n


# ---- start at login

AUTOSTART = os.path.join((os.environ.get("XDG_CONFIG_HOME") if IS_LINUX else "") or f"{HOME}/.config", "autostart", "fling.desktop")
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_SWITCH = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
LOGIN_ARG = "--login"           # in the login entry's command: start after the other startup programs


def desktop_exec(args: list[str]) -> str:
    """A desktop entry's Exec= value for this command line (quoted as the freedesktop spec asks)."""
    out = []
    for a in args:
        a = a.replace("%", "%%")
        if a and not any(c in a for c in ' \t\n"\'\\><~|&;$*?#()`'):
            out.append(a)
        else:
            out.append('"' + "".join("\\" + c if c in '"`$\\' else c for c in a) + '"')
    return " ".join(out).replace("\\", "\\\\")       # then the string escape of every key's value


def _login_desktop() -> str:
    return ("[Desktop Entry]\nType=Application\nName=FlingPort\n"
            f"Exec={desktop_exec(self_command('show', LOGIN_ARG))}\nIcon=video-display\n"
            "X-KDE-autostart-after=panel\nX-KDE-autostart-phase=2\n")


def _entry_program(text: str) -> str:
    """The program of a desktop entry's Exec= line ("" when there is none): desktop_exec read back."""
    for line in text.splitlines():
        if not line.startswith("Exec="):
            continue
        v = line[5:].replace("\\\\", "\\").lstrip()        # the string escape first
        if not v.startswith('"'):
            return v.split()[0].replace("%%", "%") if v.strip() else ""
        out, i = [], 1
        while i < len(v) and v[i] != '"':
            if v[i] == "\\" and i + 1 < len(v):
                i += 1
            out.append(v[i])
            i += 1
        return "".join(out).replace("%%", "%")
    return ""


def _login_switched_off() -> bool:
    """Task Manager → Startup apps (or Settings → Apps → Startup) says no: Windows keeps the entry and
    skips it. Its first byte is odd then."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_SWITCH) as k:
            v = winreg.QueryValueEx(k, "Fling")[0]
        return isinstance(v, bytes) and bool(v) and bool(v[0] & 1)
    except OSError:
        return False


def _entry_off(text: str) -> bool:
    """Switched off in the desktop's own list of startup programs: GNOME, Cinnamon and Xfce keep the entry."""
    got = {k.strip(): v.strip().lower() for k, _, v in (line.partition("=") for line in text.splitlines())}
    return got.get("Hidden") == "true" or got.get("X-GNOME-Autostart-enabled") == "false"


def _entry_text() -> str:
    try:
        with open(AUTOSTART, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def login_enabled() -> bool:
    if PROFILE:
        return False
    if IS_WIN:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
                winreg.QueryValueEx(k, "Fling")
            return not _login_switched_off()
        except OSError:
            return False
    return os.path.exists(AUTOSTART) and not _entry_off(_entry_text())


def toggle_login() -> None:
    if PROFILE:                                   # the entry belongs to the installed FlingPort
        return
    if IS_WIN:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if login_enabled():
                winreg.DeleteValue(k, "Fling")
            else:
                winreg.SetValueEx(k, "Fling", 0, winreg.REG_SZ,
                                  subprocess.list2cmdline(self_command("tray", LOGIN_ARG)))
                if _login_switched_off():         # switched on here: Windows' own switch goes with it
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_SWITCH, 0, winreg.KEY_SET_VALUE) as s:
                        winreg.DeleteValue(s, "Fling")
        return
    if login_enabled():
        os.remove(AUTOSTART)
    else:
        os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
        with open(AUTOSTART, "w") as f:
            f.write(_login_desktop())


def login_entry_upgrade() -> None:
    """A login entry written before LOGIN_ARG existed gets it."""
    if PROFILE:
        return
    try:
        if IS_WIN:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0,
                                winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as k:
                val, kind = winreg.QueryValueEx(k, "Fling")
                if isinstance(val, str) and val.strip() and LOGIN_ARG not in val.split():
                    winreg.SetValueEx(k, "Fling", 0, kind, f"{val.rstrip()} {LOGIN_ARG}")
        elif os.path.exists(AUTOSTART):
            old = _entry_text()
            # no LOGIN_ARG yet (an entry from before it), or its program is gone (the ~/.local
            # install was replaced by a package or an AppImage that moved): this FlingPort's own
            if not _entry_off(old) and (LOGIN_ARG not in old or not _runnable(_entry_program(old))):
                with open(AUTOSTART, "w") as f:
                    f.write(_login_desktop())
    except OSError:
        pass


def _cpu_times() -> tuple[int, int] | None:
    """(busy, total) processor time of the whole system since boot."""
    try:
        if IS_WIN:
            import ctypes
            idle, kern, user = ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong()
            if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)):
                return None
            total = kern.value + user.value                # kernel time includes idle
            return total - idle.value, total
        with open("/proc/stat") as f:
            v = [int(x) for x in f.readline().split()[1:]]
        return sum(v) - v[3] - (v[4] if len(v) > 4 else 0), sum(v)
    except Exception:
        return None


def cpu_load(interval: float = 1.0) -> float | None:
    """Share of the processor in use over `interval` seconds, 0..1; None when it can't be read."""
    import time
    a = _cpu_times()
    time.sleep(interval)
    b = _cpu_times()
    if not a or not b or b[1] <= a[1]:
        return None
    return max(0.0, min(1.0, (b[0] - a[0]) / (b[1] - a[1])))


def wait_login_quiet(least: float = 15, most: float = 120, calm: float = 0.25, need: int = 4,
                     load=cpu_load, clock=None) -> float:
    """Started by the login entry: hold until the other startup programs are done — the processor
    under `calm` for `need` seconds in a row, not before `least` s and not after `most` s.
    Returns the seconds waited."""
    import time
    clock = clock or time.monotonic
    t0, quiet = clock(), 0
    while clock() - t0 < most:
        v = load(1.0)
        if v is None:                                # can't measure: the fixed delay only
            if clock() - t0 >= least:
                break
            continue
        quiet = quiet + 1 if v < calm else 0
        if quiet >= need and clock() - t0 >= least:
            break
    return clock() - t0


# ---- system-wide shortcut

# Linux: install.sh registers Meta+Shift+C with KDE (kglobalaccel → `fling cast-tab`); other desktops
# and the packages have no key until the user sets one, so only a key KDE holds is named.
# Windows: FlingPort registers the key from Settings (fling.json "cast_hotkey", Win+Shift+C by
# default) itself (RegisterHotKey); if another app owns it, Ctrl+Alt+Shift+C is used instead.
CAST_SERVICES = ("fling-cast-tab.desktop", "flingport-cast-tab.desktop")     # install.sh's, a package's


def kde_cast_key(env=None) -> str:
    """The key KDE starts `fling cast-tab` with ("Meta+Shift+C"), or "": another desktop, no key
    set, or a key left behind by a FlingPort that was removed."""
    env = os.environ if env is None else env
    if "KDE" not in env.get("XDG_CURRENT_DESKTOP", "").upper().split(":"):
        return ""
    home = env.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share")
    dirs = [home, *(env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")]
    here = {s for s in CAST_SERVICES if any(os.path.isfile(os.path.join(d, "applications", s)) for d in dirs if d)}
    conf = os.path.join(env.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "kglobalshortcutsrc")
    try:
        with open(conf, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return ""
    service = None
    for line in lines:
        line = line.strip()
        if line.startswith("["):
            service = next((s for s in here if line == f"[services][{s}]"), None)
        elif service and line.startswith("_launch="):
            key = line[8:].split(",")[0].replace("\\t", "\t").split("\t")[0].strip()    # the first of several
            if key and key != "none":
                return key
    return ""


if IS_WIN:
    GLOBAL_SHORTCUT, SHORTCUT_LABEL = "Meta+Shift+C", "Win+Shift+C"
elif IS_MAC:
    GLOBAL_SHORTCUT, SHORTCUT_LABEL = "Meta+Shift+C", "⌘⇧C"
else:
    GLOBAL_SHORTCUT, SHORTCUT_LABEL = "Meta+Shift+C", kde_cast_key()


HOTKEY_MODS = (("Win", 8), ("Ctrl", 2), ("Alt", 1), ("Shift", 4))


def hotkey_parse(text: str):
    """"Win+Shift+C" → (mods, vk) for RegisterHotKey, or None. Keys: A–Z, 0–9, F1–F24;
    letters and digits need Win, Ctrl or Alt."""
    parts = [p.strip() for p in (text or "").split("+") if p.strip()]
    if not parts:
        return None
    names = {n.lower(): m for n, m in HOTKEY_MODS}
    mods = 0
    for p in parts[:-1]:
        m = names.get(p.lower())
        if m is None:
            return None
        mods |= m
    key = parts[-1].upper()
    if len(key) == 1 and (key.isascii() and key.isalnum()):
        vk = ord(key)
        if not mods & (8 | 2 | 1):
            return None
    elif key[:1] == "F" and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        vk = 0x6F + int(key[1:])
    else:
        return None
    return mods, vk


def hotkey_label(mods: int, vk: int) -> str:
    key = chr(vk) if 0x30 <= vk <= 0x5A else f"F{vk - 0x6F}"
    return "+".join([n for n, m in HOTKEY_MODS if mods & m] + [key])


class GlobalHotkey:
    """Windows RegisterHotKey on a private message-loop thread.  `callback` runs on
    that thread — hop to the Qt thread yourself (fling_app uses a signal)."""
    MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 1, 2, 4, 8, 0x4000
    WM_HOTKEY, WM_QUIT = 0x0312, 0x0012
    DEFAULT, SPARE = "Win+Shift+C", "Ctrl+Alt+Shift+C"

    def __init__(self, callback, wanted: str | None = None):
        self.callback = callback
        self.wanted = self._valid(wanted)
        self.label = None                     # what actually got registered
        self._tid = None
        self._thread = None
        self._ready = threading.Event()

    def start(self) -> str | None:
        if not IS_WIN:
            return None
        self.label, self._tid = None, None
        self._ready.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="fling-hotkey")
        self._thread.start()
        self._ready.wait(2)
        return self.label

    def _valid(self, wanted) -> str:
        return wanted if isinstance(wanted, str) and wanted else self.DEFAULT   # fling.json edited by hand

    def restart(self, wanted: str | None) -> str | None:
        old = self._thread
        self.stop()
        self.wanted = self._valid(wanted)
        if old is not None and old.is_alive():
            print("hotkey: the old key is still held, not starting a second one", flush=True)
            return None
        return self.start()

    def _loop(self):
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        self._tid = kernel32.GetCurrentThreadId()
        tries = []
        for lab in (self.wanted, self.DEFAULT, self.SPARE):
            k = hotkey_parse(lab)
            if k and k not in tries:
                tries.append(k)
        for mods, vk in tries:
            if user32.RegisterHotKey(None, 1, mods | self.MOD_NOREPEAT, vk):
                self.label = hotkey_label(mods, vk)
                break
        self._ready.set()
        if not self.label:
            print(f"hotkey: {self.wanted}, {self.DEFAULT} and {self.SPARE} are all taken", flush=True)
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == self.WM_HOTKEY:
                try:
                    self.callback()
                except Exception as e:
                    print("hotkey:", e, flush=True)
        user32.UnregisterHotKey(None, 1)

    def stop(self):
        if IS_WIN and self._tid:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self._tid, self.WM_QUIT, 0, 0)
            if self._thread and self._thread is not threading.current_thread():
                self._thread.join(1)          # the key is free again before a new one registers
        self._tid = None


class RemoteKeyHook:
    """Windows: the laptop keyboard drives the TV while the FlingPort panel is open.

    The panel is a tray popup, and Windows never makes a tray popup the active
    window, so Qt gets no key events at all — the arrows keep going to the browser.
    A low-level keyboard hook (WH_KEYBOARD_LL) sees the keys whatever window has
    focus. It is installed only while the panel is open (`start` on show, `stop` on
    hide) and swallows only the remote keys below, only while `active` is True,
    and never with Ctrl / Alt / Win held, so normal shortcuts keep working.

    `on_key(vk, shift, repeat)` runs on the hook thread — hop to the Qt thread yourself.
    """
    VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN = 0x25, 0x26, 0x27, 0x28
    VK_RETURN, VK_BACK, VK_SPACE, VK_HOME, VK_ESCAPE = 0x0D, 0x08, 0x20, 0x24, 0x1B
    VK_OEM_PLUS, VK_OEM_MINUS, VK_ADD, VK_SUBTRACT = 0xBB, 0xBD, 0x6B, 0x6D
    VK_OEM_COMMA, VK_OEM_PERIOD = 0xBC, 0xBE
    # the letter keys of the remote: W A S D (arrows), E (OK), Q (back), H (home), M (mute), P (play/pause). Virtual-key
    # codes are the key's place, so the Russian layout (Ц Ф Ы В) gives the same ones. Without the hook
    # they only work while the panel has the focus.
    VK_LETTERS = {0x57, 0x41, 0x53, 0x44, 0x45, 0x51, 0x48, 0x4D, 0x50}
    KEYS = {VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN, VK_RETURN, VK_BACK, VK_SPACE, VK_HOME,
            VK_ESCAPE, VK_OEM_PLUS, VK_OEM_MINUS, VK_ADD, VK_SUBTRACT,
            VK_OEM_COMMA, VK_OEM_PERIOD} | VK_LETTERS
    TEXT = VK_LETTERS | {VK_OEM_COMMA, VK_OEM_PERIOD}     # typed in any text: "only the remote's keys" leaves them

    # never taken, even in "all keys" mode: modifiers, lock keys, the laptop's volume / media /
    # brightness keys, Print Screen and the Windows / menu keys stay with Windows
    PASS = ({0x10, 0x11, 0x12, 0x14, 0x2C, 0x5B, 0x5C, 0x5D, 0x5F, 0x90, 0x91}
            | set(range(0xA0, 0xA6)) | set(range(0xA6, 0xB8)) | {0xFF})

    def __init__(self, on_key):
        self.on_key = on_key
        self.active = False              # set from the Qt thread; read by the hook
        self.keys = set(self.KEYS)       # which of KEYS to swallow right now (Qt thread sets it)
        self.swallow_all = False         # "all keys" mode: every other key is taken too (Qt thread sets it)
        self._lock = threading.Lock()
        self._thread = None
        self._tid = None
        self._down = set()               # keys we swallowed a key-down for

    def start(self) -> None:
        if not IS_WIN:
            return
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._down.clear()
            ready = threading.Event()
            self._thread = threading.Thread(target=self._loop, args=(ready,), daemon=True,
                                            name="fling-remote-keys")
            self._thread.start()
        ready.wait(1)

    def stop(self) -> None:
        if not IS_WIN:
            return
        with self._lock:
            t, tid = self._thread, self._tid
        if t and tid:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(tid, 0x0012, 0, 0)   # WM_QUIT
            t.join(1)

    def _event(self, vk: int, down: bool, chord, shift) -> bool:
        """One real (not injected) key event, on the hook thread. True: swallow it. `chord()`:
        Ctrl / Alt / Win is held; `shift()`: Shift is.

        A key-up always ends its key-down here, also when the hook is off by now (a text field
        appeared, another window took over, the remote went away while the key was held). Left
        in `_down`, the next press of that key read as a repeat of the old one, and a repeat of
        OK / Back / Home / a digit is dropped: that press did nothing at all. The key-up of a
        key-down we swallowed is swallowed too: the app behind never saw that key go down."""
        if not down:
            if vk in self._down:
                self._down.discard(vk)
                return True
            return False
        if not self.active or chord():
            return False
        if vk not in self.keys and not (self.swallow_all and vk not in self.PASS):
            return False
        repeat = vk in self._down
        self._down.add(vk)
        self.on_key(vk, shift(), repeat)
        return True

    def _loop(self, ready):
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)        # private copy: our argtypes only
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        LRESULT = ctypes.c_ssize_t
        HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

        class KBDLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_size_t)]

        user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
        user32.SetWindowsHookExW.restype = wintypes.HHOOK
        user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        user32.CallNextHookEx.restype = LRESULT
        user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
        user32.GetAsyncKeyState.restype = ctypes.c_short
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        WM_KEYDOWN, WM_SYSKEYDOWN = 0x0100, 0x0104
        LLKHF_INJECTED = 0x10

        def held(vk):
            return bool(user32.GetAsyncKeyState(vk) & 0x8000)

        def proc(code, wparam, lparam):
            try:
                if code == 0:
                    kb = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    if not kb.flags & LLKHF_INJECTED and self._event(
                            kb.vkCode, wparam in (WM_KEYDOWN, WM_SYSKEYDOWN),
                            lambda: held(0x11) or held(0x12) or held(0x5B) or held(0x5C),
                            lambda: held(0x10)):
                        return 1                              # swallow: the TV gets it, not the browser
            except Exception as e:
                print("remote keys:", e, flush=True)
            return user32.CallNextHookEx(None, code, wparam, lparam)

        cb = HOOKPROC(proc)                                   # keep a reference while the hook lives
        hook = user32.SetWindowsHookExW(13, cb, kernel32.GetModuleHandleW(None), 0)   # WH_KEYBOARD_LL
        self._tid = kernel32.GetCurrentThreadId()
        ready.set()
        if not hook:
            print("remote keys: SetWindowsHookEx failed", ctypes.get_last_error(), flush=True)
            self._tid = None
            return
        print("remote keys: hook on", flush=True)
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        user32.UnhookWindowsHookEx(hook)
        print("remote keys: hook off", flush=True)
        self._tid = None
        self._down.clear()


class LiveKeyHook(RemoteKeyHook):
    """The same keys while LIVE is in front: its window or scrcpy's picture (another process, so the
    keys never reach Qt). `windows`: their handles, `on`: the switch; both set from the Qt thread."""
    windows: frozenset = frozenset()
    on = False

    @property
    def active(self) -> bool:
        if not self.on or not IS_WIN:
            return False
        import ctypes
        return int(ctypes.windll.user32.GetForegroundWindow() or 0) in self.windows

    @active.setter
    def active(self, v):
        self.on = bool(v)


class MouseEdgeRelease:
    """Windows, LIVE: give the mouse back as soon as it leaves the TV picture.

    With --mouse=uhid scrcpy captures the mouse (relative mode): Windows' own cursor is
    hidden and clipped to one pixel in the middle of scrcpy's window, so it can never
    "leave". This follows the real mouse movement from where the capture began and, once
    the mouse would have crossed the edge of the picture, presses LAlt — scrcpy's release
    key — and puts the cursor just outside that edge, so the mouse simply carries on.

    The movement comes from Raw Input (WM_INPUT, RIDEV_INPUTSINK) on a message-only window
    of its own thread: Windows posts it and never waits for FlingPort, so the system cursor
    can't lag the way a low-level mouse hook in Python makes it lag.

    `rect` = (left, top, right, bottom) of the picture in physical pixels; Qt sets it."""

    def __init__(self, hwnd: int):
        self.hwnd = int(hwnd)
        self.rect = None
        self._thread = None
        self._tid = None
        self._est = None            # where the mouse would be if it weren't captured
        self._busy = False
        self._scale = 1.0           # mickeys → pixels (the "pointer speed" setting)

    def start(self) -> None:
        if not IS_WIN or (self._thread and self._thread.is_alive()):
            return
        ready = threading.Event()
        self._thread = threading.Thread(target=self._loop, args=(ready,), daemon=True, name="fling-mouse-edge")
        self._thread.start()
        ready.wait(1)

    def stop(self) -> None:
        if self._tid:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)   # WM_QUIT
        self._tid = None

    def _release(self, x, y):
        """LAlt (scrcpy's capture toggle) — only into scrcpy's own window — then the cursor
        just past the edge it crossed."""
        import ctypes, time as _t
        user32 = ctypes.windll.user32
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        try:
            if (user32.GetForegroundWindow() or 0) != self.hwnd:
                return                     # focus moved on: an Alt there would open some app's menu
            user32.keybd_event(0xA4, 0, 0, 0)
            user32.keybd_event(0xA4, 0, 2, 0)
            _t.sleep(0.08)                 # let SDL leave relative mode first
            user32.SetCursorPos(int(x), int(y))
        finally:
            self._busy = False

    def _loop(self, ready):
        import ctypes
        from ctypes import wintypes as wt
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32")
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                        ("hCursor", ctypes.c_void_p), ("hbrBackground", wt.HBRUSH),
                        ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]

        class RAWINPUTDEVICE(ctypes.Structure):
            _fields_ = [("usUsagePage", wt.USHORT), ("usUsage", wt.USHORT),
                        ("dwFlags", wt.DWORD), ("hwndTarget", wt.HWND)]

        class RAWINPUTHEADER(ctypes.Structure):
            _fields_ = [("dwType", wt.DWORD), ("dwSize", wt.DWORD), ("hDevice", wt.HANDLE), ("wParam", wt.WPARAM)]

        class RAWMOUSE(ctypes.Structure):
            _fields_ = [("usFlags", wt.USHORT), ("_pad", wt.USHORT), ("ulButtons", wt.ULONG),
                        ("ulRawButtons", wt.ULONG), ("lLastX", wt.LONG), ("lLastY", wt.LONG),
                        ("ulExtraInformation", wt.ULONG)]

        class RAWINPUT(ctypes.Structure):
            _fields_ = [("header", RAWINPUTHEADER), ("mouse", RAWMOUSE)]

        user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        user32.DefWindowProcW.restype = LRESULT
        user32.CreateWindowExW.restype = wt.HWND
        user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                           ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
        user32.GetRawInputData.argtypes = [wt.HANDLE, wt.UINT, wt.LPVOID, ctypes.POINTER(wt.UINT), wt.UINT]
        user32.GetClipCursor.argtypes = [ctypes.POINTER(wt.RECT)]
        user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
        user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
        kernel32.GetModuleHandleW.restype = wt.HMODULE
        kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
        WM_INPUT, RID_INPUT, MOUSE_MOVE_ABSOLUTE = 0x00FF, 0x10000003, 0x01
        buttons = (0x01, 0x02, 0x04)       # VK_LBUTTON, VK_RBUTTON, VK_MBUTTON
        speed = wt.UINT(10)
        user32.SystemParametersInfoW(0x0070, 0, ctypes.byref(speed), 0)     # SPI_GETMOUSESPEED, 1..20
        s = speed.value
        self._scale = s / 10 if s <= 10 else 1 + (s - 10) * 0.25          # Windows' own speed table

        def captured():
            clip, win = wt.RECT(), wt.RECT()
            user32.GetClipCursor(ctypes.byref(clip))
            if not user32.GetWindowRect(self.hwnd, ctypes.byref(win)):
                return False
            small = clip.right - clip.left <= 4 and clip.bottom - clip.top <= 4
            return small and win.left <= clip.left <= win.right and win.top <= clip.top <= win.bottom

        def on_move(dx, dy):
            if not self.rect or self._busy:
                return
            if not captured():
                self._est = None
                return
            l, t, r, b = self.rect
            if self._est is None:          # capture just began: from where the cursor was clicked
                p = wt.POINT(); user32.GetCursorPos(ctypes.byref(p))
                self._est = [float(p.x), float(p.y)] if l <= p.x < r and t <= p.y < b \
                    else [(l + r) / 2, (t + b) / 2]
            self._est[0] += dx * self._scale
            self._est[1] += dy * self._scale
            x, y = self._est
            held = any(user32.GetAsyncKeyState(k) & 0x8000 for k in buttons)
            if not held and not (l - 2 <= x < r + 2 and t - 2 <= y < b + 2):
                out_x = l - 8 if x < l else r + 8 if x >= r else x
                out_y = t - 8 if y < t else b + 8 if y >= b else y
                self._busy = True
                self._est = None
                threading.Thread(target=self._release, args=(out_x, out_y), daemon=True).start()

        def wndproc(hwnd, msg, wparam, lparam):
            if msg == WM_INPUT:
                try:
                    ri = RAWINPUT()
                    size = wt.UINT(ctypes.sizeof(ri))
                    if user32.GetRawInputData(lparam, RID_INPUT, ctypes.byref(ri), ctypes.byref(size),
                                              ctypes.sizeof(RAWINPUTHEADER)) not in (0, 0xFFFFFFFF) \
                            and ri.header.dwType == 0 and not ri.mouse.usFlags & MOUSE_MOVE_ABSOLUTE \
                            and (ri.mouse.lLastX or ri.mouse.lLastY):
                        on_move(ri.mouse.lLastX, ri.mouse.lLastY)
                except Exception as e:
                    print("mouse edge:", e, flush=True)
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        proc = WNDPROC(wndproc)
        hinst = kernel32.GetModuleHandleW(None)
        cls_name = f"FlingMouseEdge{id(self)}"
        wc = WNDCLASSW(); wc.lpfnWndProc = proc; wc.hInstance = hinst; wc.lpszClassName = cls_name
        user32.RegisterClassW(ctypes.byref(wc))
        win = user32.CreateWindowExW(0, cls_name, None, 0, 0, 0, 0, 0, wt.HWND(-3), None, hinst, None)  # HWND_MESSAGE
        dev = RAWINPUTDEVICE(0x01, 0x02, 0x00000100, win)                  # mouse, RIDEV_INPUTSINK
        ok = win and user32.RegisterRawInputDevices(ctypes.byref(dev), 1, ctypes.sizeof(dev))
        self._tid = kernel32.GetCurrentThreadId()
        ready.set()
        if not ok:
            print("mouse edge: no raw input", ctypes.get_last_error(), flush=True)
            return
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        rm = RAWINPUTDEVICE(0x01, 0x02, 0x00000001, None)                  # RIDEV_REMOVE
        user32.RegisterRawInputDevices(ctypes.byref(rm), 1, ctypes.sizeof(rm))
        user32.DestroyWindow(win)
        user32.UnregisterClassW.argtypes = [wt.LPCWSTR, wt.HINSTANCE]
        user32.UnregisterClassW(cls_name, hinst)


def window_by_title(title: str) -> tuple[int, bool]:
    """Windows: the window with exactly this title (0: none) and whether it is on the screen yet."""
    if not IS_WIN or not title:
        return 0, False
    import ctypes
    u = ctypes.windll.user32
    hwnd = u.FindWindowW(None, title)
    return int(hwnd or 0), bool(hwnd and u.IsWindowVisible(ctypes.c_void_p(hwnd)))


def cursor_over(hwnds) -> bool:
    """Windows: the window right under the mouse pointer is one of `hwnds` — not a window that lies
    over them, and not the desktop where one of them stood before it was minimised. Elsewhere: True."""
    if not IS_WIN:
        return True
    import ctypes
    from ctypes import wintypes as W
    u = ctypes.windll.user32
    u.WindowFromPoint.argtypes, u.WindowFromPoint.restype = [W.POINT], ctypes.c_void_p
    u.GetAncestor.argtypes, u.GetAncestor.restype = [ctypes.c_void_p, ctypes.c_uint], ctypes.c_void_p
    pt = W.POINT()
    if not u.GetCursorPos(ctypes.byref(pt)):
        return True
    h = u.WindowFromPoint(pt)
    if not h:
        return False
    root = u.GetAncestor(h, 2) or h               # GA_ROOT
    return int(root) in {int(x) for x in hwnds if x}


def window_pixels(hwnd: int):
    """Windows: what a window shows, even when other windows cover it (PrintWindow with
    PW_RENDERFULLCONTENT: a GPU-drawn scrcpy window too) → (width, height, BGRA bytes), or None."""
    if not IS_WIN or not hwnd:
        return None
    import ctypes
    from ctypes import wintypes as W
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    r = W.RECT()
    if not u.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(r)):
        return None
    w, h = r.right - r.left, r.bottom - r.top
    if w <= 0 or h <= 0:
        return None
    hdc = u.GetWindowDC(ctypes.c_void_p(hwnd))
    mdc = g.CreateCompatibleDC(hdc)
    bmp = g.CreateCompatibleBitmap(hdc, w, h)
    try:
        g.SelectObject(mdc, bmp)
        u.PrintWindow(ctypes.c_void_p(hwnd), mdc, 2)

        class BIH(ctypes.Structure):
            _fields_ = [("biSize", W.DWORD), ("biWidth", W.LONG), ("biHeight", W.LONG), ("biPlanes", W.WORD),
                        ("biBitCount", W.WORD), ("biCompression", W.DWORD), ("biSizeImage", W.DWORD),
                        ("biXPelsPerMeter", W.LONG), ("biYPelsPerMeter", W.LONG), ("biClrUsed", W.DWORD),
                        ("biClrImportant", W.DWORD)]
        bi = BIH()
        bi.biSize, bi.biWidth, bi.biHeight, bi.biPlanes, bi.biBitCount = ctypes.sizeof(BIH), w, -h, 1, 32
        buf = ctypes.create_string_buffer(w * h * 4)
        if not g.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0):
            return None
        return w, h, buf.raw
    finally:
        g.DeleteObject(bmp)
        g.DeleteDC(mdc)
        u.ReleaseDC(ctypes.c_void_p(hwnd), hdc)


def ping_ms(ip: str, timeout_ms: int = 800) -> float | None:
    """Round trip to `ip` in ms, None when it doesn't answer. Windows: IcmpSendEcho (no
    process, no locale-dependent output); elsewhere: `ping -c 1`."""
    import socket, struct
    if not IS_WIN:
        import re as _re
        try:
            r = run(["ping", "-c", "1", "-W", str(max(1, timeout_ms // 1000)), ip],
                    capture_output=True, text=True, timeout=timeout_ms / 1000 + 2)
            m = _re.search(r"time[=<]([\d.]+)", r.stdout)
            return float(m[1]) if m else None
        except Exception:
            return None
    import ctypes
    iph = ctypes.windll.iphlpapi
    iph.IcmpCreateFile.restype = ctypes.c_void_p
    iph.IcmpSendEcho.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint16,
                                 ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
    iph.IcmpCloseHandle.argtypes = [ctypes.c_void_p]
    try:
        addr = struct.unpack("<I", socket.inet_aton(ip))[0]
    except OSError:
        return None
    h = iph.IcmpCreateFile()
    if not h:
        return None
    try:
        data = b"fling-live"
        reply = ctypes.create_string_buffer(64 + len(data) + 8)
        n = iph.IcmpSendEcho(h, addr, data, len(data), None, reply, len(reply), timeout_ms)
        if not n:
            return None
        status, rtt = struct.unpack_from("<II", reply, 4)     # ICMP_ECHO_REPLY: Address, Status, RoundTripTime
        return float(rtt) if status == 0 else None
    finally:
        iph.IcmpCloseHandle(h)


_TRAY_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow",
                 "TopLevelWindowForOverflowXamlIsland", "Windows.UI.Core.CoreWindow"}


def outside_click() -> bool:
    """Windows: a mouse button is down over a window of another program (not the taskbar or
    the tray: a click there toggles the panel itself)."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    pid = os.getpid()

    def foreign(hwnd) -> bool:
        if not hwnd:
            return False
        root = u.GetAncestor(hwnd, 2) or hwnd
        p = wintypes.DWORD()
        u.GetWindowThreadProcessId(root, ctypes.byref(p))
        if p.value == pid:
            return False
        buf = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(root, buf, 64)
        return buf.value not in _TRAY_CLASSES

    down = any(u.GetAsyncKeyState(vk) & 0x8000 for vk in (0x01, 0x02, 0x04))
    if down:
        pt = wintypes.POINT()
        u.GetCursorPos(ctypes.byref(pt))
        if foreign(u.WindowFromPoint(pt)):
            return True
    return False


def foreground_foreign(start_hwnd) -> bool:
    """Windows: the window in front changed since the panel opened and belongs to another program."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    fg = u.GetForegroundWindow()
    if not fg or fg == start_hwnd:
        return False
    p = wintypes.DWORD()
    u.GetWindowThreadProcessId(fg, ctypes.byref(p))
    if p.value == os.getpid():
        return False
    buf = ctypes.create_unicode_buffer(64)
    u.GetClassNameW(fg, buf, 64)
    return buf.value not in _TRAY_CLASSES


def foreground_hwnd() -> int:
    import ctypes
    return ctypes.windll.user32.GetForegroundWindow() or 0


_NOT_APPS = {"Progman", "WorkerW", "Windows.UI.Core.CoreWindow"}


def app_behind() -> int:
    """Windows: the topmost window of another program a person would type in (visible, not
    minimised, not a tool window or the desktop / taskbar), or 0. After a tray click the taskbar is
    in front; this is the program that was in use before it."""
    if not IS_WIN:
        return 0
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    found = []
    buf = ctypes.create_unicode_buffer(64)

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        if not u.IsWindowVisible(h) or u.IsIconic(h) or u.GetWindowTextLengthW(h) == 0:
            return True
        if u.GetWindowLongW(h, -20) & 0x80:                    # WS_EX_TOOLWINDOW
            return True
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == os.getpid():
            return True
        u.GetClassNameW(h, buf, 64)
        if buf.value in _TRAY_CLASSES or buf.value in _NOT_APPS:
            return True
        cloaked = wintypes.DWORD()
        try:
            ctypes.windll.dwmapi.DwmGetWindowAttribute(h, 14, ctypes.byref(cloaked), 4)   # DWMWA_CLOAKED
        except Exception:
            pass
        if cloaked.value:
            return True
        found.append(h)
        return False
    u.EnumWindows(each, 0)
    return int(found[0]) if found else 0


def force_foreground(win_id) -> bool:
    """Windows: make a FlingPort window the foreground window so its text fields get the
    keyboard. A tray app isn't allowed to by default; attaching to the current
    foreground thread's input for a moment is the usual way around it."""
    if not IS_WIN:
        return False
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32")
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.BringWindowToTop.argtypes = [wintypes.HWND]
    user32.SetFocus.argtypes = [wintypes.HWND]
    hwnd = wintypes.HWND(int(win_id))
    fg = user32.GetForegroundWindow()
    if fg and fg == hwnd.value:
        return True
    me = kernel32.GetCurrentThreadId()
    other = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = bool(other and other != me and user32.AttachThreadInput(other, me, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(other, me, False)
    return user32.GetForegroundWindow() == hwnd.value


# ---- microphone (voice search: 8 kHz, 16-bit, mono PCM)

class _Resampler:
    """int16 interleaved PCM at any rate / channel count → 8 kHz mono, linear
    interpolation with the fractional position carried across blocks."""
    OUT = 8000

    def __init__(self, rate: int, channels: int):
        self.step = rate / self.OUT
        self.ch = channels
        self.pos = 0.0          # read position (in input frames) relative to the current block
        self.prev = 0           # last sample of the previous block

    def feed(self, data: bytes) -> bytes:
        import array
        a = array.array("h", data)
        if self.ch > 1:
            a = a[::self.ch]                       # first channel
        if self.step == 1:
            return a.tobytes()
        n = len(a)
        out = array.array("h")
        pos = self.pos
        while pos < n - 1:
            i = int(pos)
            frac = pos - i
            s0 = a[i] if i >= 0 else self.prev
            out.append(int(s0 + (a[i + 1] - s0) * frac))
            pos += self.step
        self.pos = pos - n
        if n:
            self.prev = a[-1]
        return out.tobytes()


class MicRecorder:
    """Streams raw PCM chunks to `on_chunk(bytes)` from a background thread."""

    def __init__(self):
        self._proc = None
        self._stream = None

    @staticmethod
    def available() -> str | None:
        """None when recording can work, else a (Russian, translated by the app) reason."""
        if IS_WIN or IS_MAC:
            try:
                import sounddevice  # noqa: F401
                return None
            except Exception:
                return "Нет модуля sounddevice для записи микрофона."
        if shutil.which("parecord") or shutil.which("pw-record"):
            return None
        return "Нет parecord/pw-record для записи микрофона."

    def start(self, on_chunk) -> None:
        if IS_WIN or IS_MAC:
            self._start_sounddevice(on_chunk)
            return
        rec = shutil.which("parecord") or shutil.which("pw-record")
        if rec.endswith("parecord"):
            cmd = [rec, "--raw", "--format=s16le", "--rate=8000", "--channels=1"]
        else:
            cmd = [rec, "--format=s16", "--rate=8000", "--channels=1", "-"]
        self._proc = proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

        def pump():
            while True:
                chunk = proc.stdout.read(8192)
                if not chunk:
                    break
                on_chunk(chunk)
        threading.Thread(target=pump, daemon=True).start()

    def _start_sounddevice(self, on_chunk):
        import sounddevice as sd
        last = None
        # Laptop microphones differ a lot between vendors: some drivers resample to 8 kHz
        # themselves (MME usually does), Realtek/Intel/AMD array mics often accept only
        # 44.1/48 kHz and only 2 or 4 channels.  Try the cheapest format first, then the
        # device's own; downmix to the first channel and resample to 8 kHz here.
        try:
            dev = sd.query_devices(kind="input")
            native_rate = int(dev.get("default_samplerate") or 48000)
            max_ch = max(1, int(dev.get("max_input_channels") or 1))
        except Exception as e:
            raise RuntimeError(f"Микрофон недоступен: {e}")
        rates = list(dict.fromkeys((8000, 16000, native_rate, 48000, 44100)))
        chans = list(dict.fromkeys((1, min(2, max_ch), max_ch)))
        for ch in chans:
            for rate in rates:
                conv = _Resampler(rate, ch)
                try:
                    self._stream = sd.RawInputStream(samplerate=rate, channels=ch, dtype="int16",
                                                     blocksize=rate // 10,
                                                     callback=lambda d, f, t, s, c=conv: on_chunk(c.feed(bytes(d))))
                    self._stream.start()
                    print(f"mic: {rate} Hz × {ch} ch", flush=True)
                    return
                except Exception as e:
                    last = e
                    self._stream = None
        raise RuntimeError(f"Микрофон недоступен: {last}")

    def stop(self) -> None:
        if self._proc:
            self._proc.terminate()
            self._proc = None
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None


# ---- pictures folder

def downloads_dir() -> str:
    """The user's Downloads folder (Windows: wherever it was moved to), else home."""
    if IS_WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                d = os.path.expandvars(winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0])
            if os.path.isdir(d):
                return d
        except OSError:
            pass
    d = (_user_dir("DOWNLOAD") if IS_LINUX else "") or os.path.join(HOME, "Downloads")
    return d if os.path.isdir(d) else HOME


def _user_dir(kind: str, env=None) -> str:
    """Linux: a folder named in the user's language ("~/Загрузки"), from user-dirs.dirs; "": not told there.
    Not from the program xdg-user-dir: that one answers with the home folder then."""
    env = os.environ if env is None else env
    conf = os.path.join(env.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"), "user-dirs.dirs")
    try:
        with open(conf, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return ""
    for line in lines:
        k, _, v = line.partition("=")
        if k.strip() == f"XDG_{kind}_DIR":
            p = v.strip().strip('"').replace("\\", "")
            p = HOME + p[5:] if p.startswith("$HOME") else p
            # the home folder itself means "none": no pictures strewn over it
            return p if p.startswith("/") and p.rstrip("/") != HOME.rstrip("/") else ""
    return ""


def pictures_dir() -> str:
    if IS_LINUX:
        return _user_dir("PICTURES") or os.path.join(HOME, "Pictures")
    try:
        from PyQt6.QtCore import QStandardPaths
        p = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
        if p:
            return p
    except Exception:
        pass
    return os.path.join(HOME, "Pictures")

