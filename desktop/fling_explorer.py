# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Explorer: "Cast to TV with FlingPort" when a video, a song or a picture is right-clicked.

Off until switched on in Settings → Casting, for this user only (HKCU), one key per file type:
SystemFileAssociations\\.mp4\\shell\\FlingPortCast. That place adds a line to the menu and nothing
else: what opens the file on a double click stays as it is. The registry itself is the setting, as
with the start at login. The uninstallers (windows/fling.iss, install.ps1, setup-shortcuts.ps1) take
the keys away by the same name, whatever file types they are on.

One file at a time: Explorer starts the program once per selected file, and each would take the
place of the one before. Several files go through "Send to", which hands them over together."""
from __future__ import annotations

import subprocess
import sys

import fling_platform as P

CLASSES = r"Software\Classes\SystemFileAssociations"
VERB = "FlingPortCast"

PHRASES = [
    ("Отправить на ТВ через FlingPort", "Cast to TV with FlingPort"),
    ("Пункт в меню файлов", "An item in the file menu"),
    ("Правый щелчок по видео, музыке или фото. В Windows 11 — в «Показать дополнительные параметры».",
     "Right-click a video, a song or a picture. In Windows 11 it is under “Show more options”."),
    ("Windows не дала изменить меню файлов.", "Windows didn't allow changing the file menu."),
]


def bind(mod) -> None:
    have = {ru for ru, _ in mod.EN_PHRASES}
    mod.EN_PHRASES.extend(p for p in PHRASES if p[0] not in have)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


class Registry:
    """The few things done to HKEY_CURRENT_USER, all of them under `root`."""

    def __init__(self, root: str = CLASSES):
        self.root = root

    def _path(self, key):
        return f"{self.root}\\{key}" if key else self.root

    def read(self, key: str, name: str = "") -> str | None:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._path(key)) as k:
                return winreg.QueryValueEx(k, name)[0]
        except OSError:
            return None

    def write(self, key: str, name: str, value: str) -> None:
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, self._path(key), 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)

    def children(self, key: str = "") -> list[str]:
        import winreg
        out = []
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._path(key)) as k:
                while True:
                    out.append(winreg.EnumKey(k, len(out)))
        except OSError:                          # no such key, or no more of them
            return out

    def empty(self, key: str) -> bool:
        """The key is there with nothing in it."""
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._path(key)) as k:
                return winreg.QueryInfoKey(k)[:2] == (0, 0)
        except OSError:
            return False

    def delete(self, key: str) -> None:
        """The key and everything in it."""
        import winreg
        for c in self.children(key):
            self.delete(f"{key}\\{c}")
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, self._path(key))
        except FileNotFoundError:
            pass

    def changed(self) -> None:
        """Explorer reads the menus again."""
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)      # SHCNE_ASSOCCHANGED


def available() -> bool:
    """A separate profile leaves the menu to the installed FlingPort."""
    return sys.platform == "win32" and not P.PROFILE


def types() -> list[str]:
    """What the TV plays, or FlingPort turns into what it plays. Not avi, wmv and their like: those are
    copied to the TV first, which needs ADB."""
    import fling_media as M
    return sorted("." + e for e in M.VIDEO | M.AUDIO | {e for e in M.IMAGE | M.IMAGE_CONVERT if M.image_ok(e)})


def command() -> str:
    return subprocess.list2cmdline(P.self_command("send")) + ' "%1"'


def icon() -> str:
    import os
    if P.FROZEN:
        return f"{sys.executable},0"
    ico = os.path.join(P.DATA, "fling.ico")                      # windows/install.ps1 writes it
    return ico if os.path.isfile(ico) else ""


def installed(reg) -> list[str]:
    """The file types that have the line now."""
    return [t for t in reg.children() if reg.read(f"{t}\\shell\\{VERB}\\command") is not None]


def install(reg, title: str, exts=None, cmd=None, ico=None) -> None:
    cmd, ico = cmd or command(), icon() if ico is None else ico
    try:
        for t in exts or types():
            k = f"{t}\\shell\\{VERB}"
            reg.write(k, "MUIVerb", title)
            reg.write(k, "MultiSelectModel", "Single")
            if ico:
                reg.write(k, "Icon", ico)
            reg.write(k + "\\command", "", cmd)
    except OSError:
        remove(reg)                                              # all of them or none
        raise
    reg.changed()


def remove(reg) -> None:
    for t in reg.children():
        k = f"{t}\\shell\\{VERB}"
        if not (reg.children(k) or reg.read(k, "MUIVerb") is not None):
            continue
        reg.delete(k)
        for left in (f"{t}\\shell", t):                          # made for this line only
            if not reg.empty(left):
                break
            reg.delete(left)
    reg.changed()


def refresh(reg, title: str) -> bool:
    """At the start: FlingPort moved, speaks another language or plays more types. True: rewritten."""
    have = installed(reg)
    if not have:
        return False
    want, cmd = types(), command()
    k = f"{have[0]}\\shell\\{VERB}"
    if set(have) == set(want) and reg.read(k + "\\command") == cmd and reg.read(k, "MUIVerb") == title:
        return False
    remove(reg)
    install(reg, title, want, cmd)
    return True


def at_start(F) -> None:
    if not available():
        return
    try:
        refresh(Registry(), F.tr(PHRASES[0][0]))
    except OSError as e:
        print("explorer menu:", e, flush=True)


# ---------------------------------------------------------------- Settings → Casting

def settings_rows(F, S, win, reg=None) -> list:
    """The Windows switches of the page: the media controls and the file menu."""
    import fling_smtc as SMTC
    out = [S.toggle_row(*(ru for ru, _ in SMTC.PHRASES), bool(win.state.conf.get(SMTC.SETTING)),
                        lambda on: (win._save(**{SMTC.SETTING: bool(on)}), win.state.changed.emit()))]
    if reg is None and not available():
        return out
    reg = reg or Registry()

    def switch(on):
        if on == bool(installed(reg)):
            return
        try:
            install(reg, F.tr(PHRASES[0][0])) if on else remove(reg)
        except OSError as e:
            print("explorer menu:", e, flush=True)
            win.state._set(last_error=F.tr(PHRASES[3][0]))
            row.toggle.setChecked(bool(installed(reg)))
    row = S.toggle_row(PHRASES[1][0], PHRASES[2][0], bool(installed(reg)), switch)
    out.append(row)
    return out
