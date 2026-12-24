# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Updates for the desktop app.

Checks GitHub on its own: 1.5 minutes after the start, then whenever 20 hours have passed
(looked at every 3 hours). A newer version that the user didn't skip:

  Windows, installed build, "Install updates automatically" on (the default):
      Flingport-Setup-<v>.exe (releases before 0.9.0: Fling-Setup-<v>.exe), SHA256SUMS.txt and
      its .minisig are downloaded to
      %LOCALAPPDATA%\\Fling\\updates; the signature is checked with fling-guard (the release
      key built into it) and the setup's SHA-256 with the signed list. Only then, once FlingPort
      is idle — the panel closed, no LIVE picture or screen mirroring — the setup runs
      silently (/VERYSILENT /relaunch=1: per-user, no UAC), closes FlingPort and starts it again.
  Otherwise (Linux, running from source, automatic install off):
      a notification; Settings → About shows Install / Download and Skip this version.

yt-dlp, which finds the videos on web pages, is updated on its own between releases (fling_ytdlp): once a
day after the check above, in a helper process.

conf: upd_check (check by itself, True), upd_auto (install by itself, True),
      upd_skip (the version not to offer again), upd_checked (time of the last check),
      upd_gone (since when the project's page is missing; -1: the person was told),
      ytdlp_auto (update yt-dlp by itself, True), ytdlp_checked (when it last looked)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
import threading
import time
import urllib.error
import urllib.request

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

import fling_notice as NT
import fling_platform as P

REPO = "orfixe/flingport"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
WEB = f"https://github.com/{REPO}"
DIR = os.path.join(P.DATA, "updates")
CHECK_EVERY = 20 * 3600
GONE = "Страница FlingPort на GitHub не открывается: обновлений пока не будет. Программа работает как раньше. " \
       "Не скачивайте FlingPort с других сайтов."
GONE_WAIT = 3 * 86400           # a missing page is said by itself only when it stays missing this long
SETUP_LOG = os.path.join(os.path.dirname(P.LOG), "setup.log")     # the last update's; goes into the report


class Gone(OSError):
    """GitHub answers, but the project's page is not there: removed, renamed away or closed."""


def gone_step(since: float, now: float) -> tuple[float, bool]:
    """The page is missing at `now`, first seen so at `since` (0: never, -1: already said)
    → (what to remember, say it now?). Said once, and not for a page that is missing for a day."""
    if since < 0:
        return -1, False
    if not since or since > now:                 # the first time, or the clock was set back
        return now, False
    return (-1, True) if now - since >= GONE_WAIT else (since, False)


def ver(s: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", s or "")[:4]) or (0,)


def _get(url: str, timeout=20, follow=True, accept="application/vnd.github+json"):
    req = urllib.request.Request(url, headers={"User-Agent": P.UA, "Accept": accept})
    if not follow:
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        opener = urllib.request.build_opener(NoRedirect)
        try:
            return opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:      # 3xx arrives as an "error" without redirects
            return e
    return urllib.request.urlopen(req, timeout=timeout)


def latest() -> dict:
    """{'version', 'tag', 'page', 'assets': {name: url}}; the API, then github.com's redirect."""
    try:
        with _get(API) as r:
            d = json.loads(r.read().decode("utf-8"))
        tag = str(d.get("tag_name") or "")
        assets = {a["name"]: a["browser_download_url"] for a in d.get("assets", []) if "browser_download_url" in a}
        return {"version": tag.lstrip("vV"), "tag": tag, "page": d.get("html_url") or f"{WEB}/releases/tag/{tag}",
                "assets": assets}
    except Exception as e:
        print("update: api.github.com:", e, flush=True)
    with _get(f"{WEB}/releases/latest", follow=False) as r:
        loc = r.headers.get("Location", "")
        code = getattr(r, "status", None) or getattr(r, "code", "?")
    if "/releases/tag/" not in loc:
        if code == 404:                          # the website itself says so, not only the API
            raise Gone("github.com: HTTP 404")
        raise OSError(f"github.com: HTTP {code}")
    tag = loc.rsplit("/", 1)[-1]
    v = tag.lstrip("vV")
    base = f"{WEB}/releases/download/{tag}/"
    names = [*setup_names(v), linux_name(v), "SHA256SUMS.txt", "SHA256SUMS.txt.minisig"]   # the first that exists is used
    return {"version": v, "tag": tag, "page": f"{WEB}/releases/tag/{tag}", "assets": {n: base + n for n in names}}


def _download(url: str, out: str, tries=6) -> None:
    """With retries and resume (Range), as on Android: a dropped connection carries on.
    GitHub's file storage drops connections in bursts on some networks: back off up to ~45 s."""
    last = None
    for attempt in range(1, tries + 1):
        have = os.path.getsize(out) if os.path.exists(out) else 0
        try:
            req = urllib.request.Request(url, headers={"User-Agent": P.UA, "Accept": "application/octet-stream",
                                                       **({"Range": f"bytes={have}-"} if have else {})})
            with urllib.request.urlopen(req, timeout=30) as r:
                mode = "ab" if have and r.status == 206 else "wb"
                with open(out, mode) as f:
                    while True:
                        b = r.read(256 * 1024)
                        if not b:
                            break
                        f.write(b)
                if getattr(r, "length", None):     # read() ends quietly on a cut connection: the rest is still owed
                    raise OSError(f"cut off, {r.length} bytes short")
            return
        except urllib.error.HTTPError as e:
            if e.code == 416:                    # already complete
                return
            last = e
        except Exception as e:
            last = e
        print(f"update: download {os.path.basename(out)} try {attempt}: {last}", flush=True)
        if attempt < tries:
            time.sleep(min(15, 3 * attempt))
    raise OSError(f"{os.path.basename(out)}: {last}")


def _guard() -> str | None:
    if P.FROZEN:
        import sys
        exe = os.path.join(os.path.dirname(sys.executable), P.GUARD_EXE)
    else:
        exe = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "guard", "target", "release", P.GUARD_EXE)
    return exe if os.path.isfile(exe) else None


def setup_names(v: str) -> tuple[str, str]:
    """The setup's name in a release, the new one first. Releases until 0.9.x carry both."""
    return f"Flingport-Setup-{v}.exe", f"Fling-Setup-{v}.exe"


def linux_name(v: str) -> str:
    return f"Flingport-Setup-{v}-linux.run"


def linux_step(rel: dict | None) -> tuple[str, str] | None:
    """Linux, installed by the .run: (the address of the new one, the command that installs it once it is
    downloaded). None: a package, an AppImage or a source folder is updated its own way."""
    if not rel or not P.IS_LINUX or os.environ.get("FLING_APP_DIR"):
        return None
    if os.path.realpath(os.path.dirname(os.path.abspath(__file__))) != \
            os.path.realpath(os.path.join(P.HOME, ".local", "share", "fling")):
        return None
    name = linux_name(rel["version"])
    url = rel["assets"].get(name, "")
    if not re.fullmatch(r"\d+(\.\d+){0,3}", rel["version"]) or not url.startswith(WEB + "/releases/download/"):
        return None
    folder = P.downloads_dir()
    home = os.path.join(P.HOME, "")
    path = os.path.join(folder, name)
    if path.startswith(home):
        return url, "bash ~/" + shlex.quote(path[len(home):])
    return url, "bash " + shlex.quote(path)


def fetch_verified(rel: dict) -> str:
    """Downloads the setup and the signed checksum list; returns the setup's path only when the
    list is signed by the FlingPort release key for this version and the setup matches it."""
    v = rel["version"]
    if not re.fullmatch(r"\d+(\.\d+){0,3}", v or ""):   # it becomes a file name in DIR
        raise OSError(f"odd release version {v!r}")
    setup_name = f"Fling-Setup-{v}.exe"           # the local name (fling-guard lets only this one run)
    urls = rel["assets"]
    for n in ("SHA256SUMS.txt", "SHA256SUMS.txt.minisig"):
        if n not in urls:
            raise OSError(f"the release has no {n}")
    remote = [n for n in setup_names(v) if n in urls]
    if not remote:
        raise OSError(f"the release has no {setup_names(v)[0]}")
    os.makedirs(DIR, exist_ok=True)
    for f in os.listdir(DIR):                    # an older download: not needed any more
        # exactly this version's setup: "Fling-Setup-0.7.1" is also the start of "Fling-Setup-0.7.10.exe"
        if f not in (f"Fling-Setup-{v}.exe", "SHA256SUMS.txt", "SHA256SUMS.txt.minisig"):
            try:
                os.remove(os.path.join(DIR, f))
            except OSError:
                pass
    sums, sig, setup = (os.path.join(DIR, n) for n in ("SHA256SUMS.txt", "SHA256SUMS.txt.minisig", setup_name))
    for p in (sums, sig):                         # small: always fresh
        if os.path.exists(p):
            os.remove(p)
    _download(urls["SHA256SUMS.txt"], sums)
    _download(urls["SHA256SUMS.txt.minisig"], sig)
    before = os.path.exists(setup)                # bytes of an earlier try: the download goes on after them
    last = None
    for name in remote:                           # the new name, then the old one
        try:
            want = _signed_sha(v, sums, sig, name)
            _download(urls[name], setup)
            break
        except OSError as e:
            last = e                              # what came stays: the next try goes on after it
    else:
        raise last
    if before and _sha256(setup) != want:         # they may be damaged: once more from nothing
        os.remove(setup)
        _download(urls[name], setup)
    if _sha256(setup) != want:
        os.remove(setup)
        raise OSError(f"{setup_name}: the checksum doesn't match the signed list (download damaged or replaced)")
    print(f"update: {setup_name} downloaded and verified", flush=True)
    return setup


def _signed_sha(v: str, sums: str, sig: str, setup_name: str) -> str:
    """The setup's SHA-256 from the checksum list, once the list's signature is checked."""
    guard = _guard()
    if not guard:
        raise OSError("fling-guard is missing: can't check the signature")
    r = subprocess.run([guard, "verify", sums, sig], capture_output=True, text=True, timeout=30, **P.NOWIN)
    out = (r.stdout or "") + (r.stderr or "")
    # exactly this release's comment: "version=1.2" is also a substring of "version=1.2.3"
    if r.returncode != 0 or not re.search(rf"^trusted comment: fling-release version={re.escape(v)}\s*$", out, re.M):
        raise OSError("the release signature doesn't check out: " + out.strip()[-200:])
    want = None
    for line in open(sums, encoding="utf-8"):
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == setup_name:
            want = parts[0].lower()
    if not want:
        raise OSError(f"{setup_name} isn't in the signed list")
    return want


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def recheck(v: str, setup: str) -> None:
    """Right before the setup runs (it may wait hours for an idle moment): the same signature
    and checksum check again, so a file swapped in the downloads folder meanwhile never runs."""
    setup_name = f"Fling-Setup-{v}.exe"
    if os.path.normcase(os.path.abspath(setup)) != os.path.normcase(os.path.join(DIR, setup_name)):
        raise OSError("the setup is not where FlingPort downloaded it")
    sums, sig = os.path.join(DIR, "SHA256SUMS.txt"), os.path.join(DIR, "SHA256SUMS.txt.minisig")
    wants = set()
    for name in setup_names(v):                   # the same bytes under either name
        try:
            wants.add(_signed_sha(v, sums, sig, name))
        except OSError:
            pass
    if not wants:
        raise OSError(f"{setup_name} isn't in the signed list")
    if _sha256(setup) not in wants:
        raise OSError(f"{setup_name} changed after the download — not installing it")


def start_setup(cmd: list, tries: int = 4, wait: float = 1.5, popen=None, sleep=time.sleep):
    """Start the verified setup, detached. Windows can refuse a file it is still looking at right
    after the download (seen once: "[WinError 14001] … side-by-side configuration is incorrect"
    for a setup that started fine a minute later), so a refusal is tried again a few times; each
    one is written to the log, the last one is raised."""
    popen = popen or subprocess.Popen
    for n in range(1, tries + 1):
        try:
            return popen(cmd, close_fds=True, creationflags=0x00000008 | 0x00000200)   # detached
        except OSError as e:
            print(f"update: the setup did not start (try {n} of {tries}): {e}", flush=True)
            if n == tries:
                raise
            sleep(wait)


class Updater(QObject):
    """Owned by the tray. `found(rel)`: a newer version (Settings shows it)."""
    found = pyqtSignal(object)
    status = pyqtSignal(str)            # for Settings: "checking…", errors

    def __init__(self, F, state, notify, quit_app):
        """F: the running fling_app module (VERSION, tr, save_conf) — passed in, never imported:
        it runs as __main__, and importing it again would load a second copy."""
        super().__init__()
        self.F, self.state, self.notify, self.quit_app = F, state, notify, quit_app
        self.rel = None                 # the newest release seen, if newer
        self.ready = None               # a verified setup waiting for FlingPort to be idle
        self._busy = False
        self.downloading = False
        self._now = self._drop = False  # pressed during the download: install at once / skip this version
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._maybe)
        self._idle = QTimer(self)
        self._idle.timeout.connect(self._install_if_idle)

    @property
    def conf(self):
        return self.state.conf

    def can_install(self) -> bool:
        return P.IS_WIN and P.FROZEN and _guard() is not None

    def start(self):
        self._last_install()
        QTimer.singleShot(90_000, self._maybe)
        self._tick.start(3 * 3600 * 1000)

    def _last_install(self):
        """The setup that closed the last FlingPort: this is the new one, or the old one again."""
        v = self.conf.pop("upd_installing", None)
        if not v:
            return
        if ver(self.F.VERSION) >= ver(v):
            self.conf.pop("upd_failed", None)
        else:
            print(f"update: {v} was not installed, see {SETUP_LOG}", flush=True)
            self._not_installed(v)
        self._save()

    def _not_installed(self, v):
        self.conf["upd_failed"] = v              # not by itself again: it would close FlingPort every day
        self.notify(NT.Note(self.F.tr("Обновление до %s не установилось, работает прежняя версия. Повторить: Настройки → О программе.") % v,
                            "error", "about"))

    def _maybe(self):
        try:
            self.update_ytdlp()
        except Exception as e:                   # FlingPort's own updates are the way to repair it
            print("update: yt-dlp:", repr(e), flush=True)
        if self.conf.get("upd_check", True) and not 0 <= time.time() - float(self.conf.get("upd_checked", 0)) <= CHECK_EVERY:
            self.check(manual=False)

    def check(self, manual=True):
        if self._busy:
            return
        self._busy = True
        if manual:
            self.update_ytdlp(now=True)
        self.status.emit("checking")
        call = self.state.bridge.call.emit

        def work():
            try:
                rel, err = latest(), None
            except Gone:
                rel, err = None, GONE
            except Exception as e:
                rel, err = None, str(e)
            call(lambda: self._checked(rel, err, manual))
        threading.Thread(target=work, daemon=True, name="fling-update-check").start()

    def _checked(self, rel, err, manual):
        self._busy = False
        if err == GONE:
            print("update: the project's page is not there (HTTP 404)", flush=True)
            self.status.emit("gone")
            self.conf["upd_checked"] = time.time()
            self.conf["upd_gone"], say = gone_step(float(self.conf.get("upd_gone") or 0), time.time())
            if manual:
                self.conf["upd_gone"] = -1       # Settings shows it now
            elif say:
                self.notify(self.F.tr(GONE))
            self._save()
            return
        if err or not rel:
            print("update: check failed:", err, flush=True)
            self.status.emit("error:" + (err or "?"))
            return
        self.conf["upd_checked"] = time.time()
        self.conf.pop("upd_gone", None)
        self._save()
        F = self.F
        newer = ver(rel["version"]) > ver(F.VERSION)
        print(f"update: latest {rel['version']}, have {F.VERSION}", flush=True)
        if not newer:
            self.rel = None
            self.status.emit("latest")
            return
        self.rel = rel
        self.found.emit(rel)
        self.status.emit("found")
        if not manual and rel["version"] == self.conf.get("upd_skip"):
            return                              # skipped: Settings still shows it, nothing else
        if not manual and rel["version"] == self.conf.get("upd_failed"):
            return                              # it was said when it failed; Settings has the button
        if self.can_install() and self.conf.get("upd_auto", True) and not manual:
            self.download(rel)
        elif not manual:
            self.notify(NT.Note(F.tr("Новая версия FlingPort %s: Настройки → О программе.") % rel["version"], page="about"))

    def skip(self):
        if self.rel:
            self.conf["upd_skip"] = self.rel["version"]
            self._save()
            self.ready = None
            self._drop = True
            self._idle.stop()

    def download(self, rel=None, now=False):
        """Download + verify in the background; then install when idle (now=True: at once)."""
        rel = rel or self.rel
        if now and self.downloading:
            self._now, self._drop = True, False
            self.status.emit("downloading")
        if not rel or self._busy:
            return
        self._busy = self.downloading = True
        self._now, self._drop = now, False
        self.status.emit("downloading")
        call = self.state.bridge.call.emit

        def work():
            try:
                path, err = fetch_verified(rel), None
            except Exception as e:
                path, err = None, str(e)
            call(lambda: self._downloaded(rel, path, err))
        threading.Thread(target=work, daemon=True, name="fling-update-download").start()

    def _downloaded(self, rel, path, err):
        self._busy = self.downloading = False
        if self._drop:                           # skipped meanwhile
            self.status.emit("found")
            return
        F = self.F
        if err:
            print("update: download failed:", err, flush=True)
            self.status.emit("error:" + err)
            self.notify(NT.Note(F.tr("Обновление FlingPort не скачалось: ") + err, "error", "about"))
            return
        self.ready = (rel["version"], path)
        self.status.emit("ready")
        if self._now:
            self.install()
        else:
            self._idle.start(60_000)
            self._install_if_idle()

    def _busy_with_tv(self) -> bool:
        s = self.state
        try:
            if s.panel_visible():
                return True
        except Exception:
            pass
        try:
            if s.screen.running():
                return True                     # LIVE / the TV screen window
        except Exception:
            pass
        try:
            if getattr(s.sv, "mirroring", False):
                return True
        except Exception:
            pass
        # with the panel closed: a film this computer sends to the TV stopped in the middle for an
        # update, and a sleep timer was forgotten (the TV stayed on all night)
        m, rx = getattr(s, "media", None), getattr(s, "rx", None)
        if m is not None and (m.phase in ("loading", "playing") or m.phase == "showing" and m.count > 1):
            return True
        if getattr(s, "cast_in_flight", False) or rx is not None and (rx.sleep_at or rx._run):
            return True
        return any(t.name in ("fling-push", "fling-apk") for t in threading.enumerate())   # a file or an app on its way

    def _install_if_idle(self):
        if not self.ready or self._busy_with_tv():
            return
        if not self.conf.get("upd_auto", True) or self.conf.get("upd_skip") == self.ready[0]:
            return                              # switched off since the download: the button in Settings stays
        self.install()

    def install(self):
        if not self.ready or P.UPDATING:         # the second click of a double click: two setups at once
            return
        F = self.F
        v, path = self.ready
        self._idle.stop()
        try:
            recheck(v, path)
        except OSError as e:
            print("update:", e, flush=True)
            self.ready = None
            self.status.emit("error:" + str(e))
            return
        print(f"update: installing {v}", flush=True)
        self.notify(F.tr("Обновление до %s, FlingPort перезапустится.") % v)
        # Before the setup: stop new background work, close the TV remote session politely
        # (one the TV still holds makes the new Flingport's first connect fail) and stop every
        # helper (`--catt scan` children crash writing to the pipe of a closed FlingPort).
        P.UPDATING = True
        pause = getattr(self.state, "pause_polling", None)
        if pause:
            pause()
        try:
            self.state.atv.disconnect_session()
        except Exception as e:
            print("update: remote close:", e, flush=True)
        print(f"update: stopped {P.kill_helpers()} helper(s)", flush=True)
        self.conf["upd_installing"] = v
        self._save()

        def stay(why):
            print("update: the setup is not running:", why, flush=True)
            P.UPDATING = False
            self.conf.pop("upd_installing", None)
            self._save()
            if pause:
                getattr(self.state, "resume_polling", lambda: None)()
            self.status.emit("error:" + why)
        try:
            # per-user setup: no UAC; it closes this FlingPort and, with /relaunch=1, starts the new one
            setup = start_setup([path, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/relaunch=1", f"/LOG={SETUP_LOG}"])
        except OSError as e:
            return stay(str(e))

        def quit_now():
            code = setup.poll()
            if code:                             # stopped by the guard or an antivirus, or it refused this Windows:
                self._not_installed(v)           # it won't start FlingPort again, so FlingPort stays
                return stay(f"{os.path.basename(path)}: exit {code}")
            P.kill_helpers(keep=(setup.pid,))           # anything a worker thread started meanwhile
            self.quit_app()
        QTimer.singleShot(1500, quit_now)

    # ---- yt-dlp between releases (fling_ytdlp)

    _ytdlp_busy = False

    def update_ytdlp(self, now=False):
        """Look for a newer yt-dlp once a day; `now`: the person pressed "Check for updates"."""
        on = self.conf.get("upd_check", True) and self.conf.get("ytdlp_auto", True)
        due = not 0 <= time.time() - float(self.conf.get("ytdlp_checked", 0)) <= CHECK_EVERY
        if self._ytdlp_busy or not self.conf.get("ytdlp_auto", True) or not (now or (on and due)):
            return
        import fling_ytdlp as YD
        if not YD.possible():
            return
        self._ytdlp_busy = True
        call = self.state.bridge.call.emit

        def work():
            r = YD.update_in_helper(now)
            call(lambda: self._ytdlp_done(r))
        threading.Thread(target=work, daemon=True, name="fling-ytdlp-update").start()

    def _ytdlp_done(self, r):
        self._ytdlp_busy = False
        print("update: yt-dlp:", r.get("state"), r.get("version") or r.get("why") or "", flush=True)
        if not self.conf.get("ytdlp_auto", True):       # switched off meanwhile
            self.set_ytdlp(False)
        elif r.get("state") not in ("offline", "error"):    # no connection: again in 3 hours
            self.conf["ytdlp_checked"] = time.time()
            self._save()

    def set_ytdlp(self, on: bool):
        """The switch in Settings. Off: also back to the yt-dlp this FlingPort was built with."""
        import fling_ytdlp as YD
        self.conf["ytdlp_auto"] = bool(on)
        self.conf.pop("ytdlp_checked", None)
        if on:
            self.update_ytdlp()
        elif not self._ytdlp_busy:                      # else _ytdlp_done does it
            YD.forget()
        self._save()

    def _save(self):
        try:
            F = self.F
            F.save_conf(self.conf)
        except Exception as e:
            print("update: save:", e, flush=True)
