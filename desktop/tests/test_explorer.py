# SPDX-License-Identifier: MIT
"""Explorer's "Cast to TV with FlingPort", the start at login as Task Manager sees it, and what the
uninstallers take away. Nothing here touches the user's own keys: a registry in memory, and for the
real one a key of its own that is deleted afterwards."""
import os
import re
import secrets
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402

import fling_explorer as E  # noqa: E402
import fling_platform as P  # noqa: E402

F, S = M.F, M.S
WINDOWS = os.path.join(os.path.dirname(__file__), "..", "..", "windows")
CMD = '"C:\\Program Files\\Fling\\Fling.exe" send "%1"'


class Memory:
    """fling_explorer.Registry in a dict."""
    def __init__(self):
        self.keys, self.told, self.full = {}, 0, None

    def _make(self, key):
        parts = key.split("\\")
        for i in range(len(parts)):
            self.keys.setdefault("\\".join(parts[:i + 1]), {})

    def read(self, key, name=""):
        return self.keys.get(key, {}).get(name)

    def write(self, key, name, value):
        if self.full is not None and len(self.keys) >= self.full:
            raise PermissionError(5, "no")
        self._make(key)
        self.keys[key][name] = value

    def children(self, key=""):
        pre = key + "\\" if key else ""
        return [k[len(pre):] for k in self.keys if k.startswith(pre) and "\\" not in k[len(pre):] and k != key]

    def empty(self, key):
        return key in self.keys and not self.keys[key] and not self.children(key)

    def delete(self, key):
        for k in [k for k in self.keys if k == key or k.startswith(key + "\\")]:
            del self.keys[k]

    def changed(self):
        self.told += 1


class Menu:
    """The same checks on both registries."""
    def test_on_and_off(self):
        r = self.reg
        r.write(".mp4\\shell\\Other", "", "another program's")
        r.write(".jpg", "Keep", "1")
        before = self.dump()
        E.install(r, "Cast", cmd=CMD, ico="C:\\F.exe,0")
        self.assertEqual(sorted(E.installed(r)), E.types())
        k = ".mp4\\shell\\FlingPortCast"
        self.assertEqual([r.read(k, "MUIVerb"), r.read(k, "MultiSelectModel"), r.read(k, "Icon"), r.read(k + "\\command")],
                         ["Cast", "Single", "C:\\F.exe,0", CMD])
        E.remove(r)
        self.assertEqual(E.installed(r), [])
        self.assertEqual(self.dump(), before)                # the others' keys as they were, none of ours

    def test_refresh(self):
        r = self.reg
        with mock.patch.object(E, "command", lambda: CMD), mock.patch.object(E, "icon", lambda: ""):
            self.assertFalse(E.refresh(r, "Cast"))           # switched off: nothing is written
            self.assertEqual(r.children(), [])
            E.install(r, "Cast", exts=[".mp4", ".old"], cmd="moved.exe")
            self.assertTrue(E.refresh(r, "Cast"))
            self.assertEqual(sorted(E.installed(r)), E.types())
            self.assertEqual(r.read(".mp4\\shell\\FlingPortCast\\command"), CMD)
            self.assertFalse(E.refresh(r, "Cast"))
            self.assertTrue(E.refresh(r, "Senden"))          # another language


class InMemory(Menu, unittest.TestCase):
    def setUp(self):
        self.reg = Memory()

    def dump(self):
        return {k: dict(v) for k, v in self.reg.keys.items()}

    def test_all_or_none(self):
        self.reg.full = 20
        with self.assertRaises(OSError):
            E.install(self.reg, "Cast", cmd=CMD, ico="")
        self.assertEqual(self.reg.keys, {})


@unittest.skipUnless(sys.platform == "win32", "the Windows registry")
class InWindows(Menu, unittest.TestCase):
    def setUp(self):
        self.base = "Software\\FlingPortTest-" + secrets.token_hex(6)
        self.reg = E.Registry(self.base + "\\Types")
        self.addCleanup(self.gone)

    def gone(self):
        E.Registry("Software").delete(self.base.split("\\")[1])

    def dump(self, key=""):
        return {k: (self.reg.read(k), self.reg.read(k, "Keep"), self.dump(k))
                for k in (f"{key}\\{c}" if key else c for c in self.reg.children(key))}

    def test_login_switched_off_by_windows(self):
        import winreg
        run, switch = self.base + "\\Run", self.base + "\\Switch"
        for k in (run, switch):
            winreg.CreateKey(winreg.HKEY_CURRENT_USER, k).Close()
        with mock.patch.object(P, "_RUN_KEY", run), mock.patch.object(P, "_RUN_SWITCH", switch), \
                mock.patch.object(P, "PROFILE", ""):
            self.assertFalse(P.login_enabled())
            P.toggle_login()
            self.assertTrue(P.login_enabled())
            for first, on in ((2, True), (3, False), (6, True), (7, False)):
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, switch, 0, winreg.KEY_SET_VALUE) as k:
                    winreg.SetValueEx(k, "Fling", 0, winreg.REG_BINARY, bytes([first]) + bytes(11))
                self.assertEqual(P.login_enabled(), on, first)
            P.toggle_login()                                 # it was off for Windows: on again, really on
            self.assertTrue(P.login_enabled())
            P.toggle_login()
            self.assertFalse(P.login_enabled())


class What(unittest.TestCase):
    def test_types(self):
        t = E.types()
        for e in (".mp4", ".mkv", ".mp3", ".flac", ".jpg", ".png", ".webp"):
            self.assertIn(e, t)
        for e in (".avi", ".apk", ".m3u", ".srt", ".txt", ".exe"):
            self.assertNotIn(e, t)

    def test_a_separate_profile_leaves_it_alone(self):
        with mock.patch.object(P, "PROFILE", "C:\\x"), \
                mock.patch.object(E, "refresh", side_effect=AssertionError):
            self.assertFalse(E.available())
            E.at_start(F)

    def test_the_file_is_quoted(self):
        with mock.patch.object(P, "self_command", lambda *a: ["C:\\Program Files\\Fling\\Fling.exe", *a]):
            self.assertEqual(E.command(), CMD)

    def test_every_uninstaller_knows_it(self):
        for f in ("fling.iss", "install.ps1", "setup-shortcuts.ps1"):
            with open(os.path.join(WINDOWS, f), encoding="utf-8") as h:
                t = h.read()
            self.assertRegex(t, r"\\shell\\" + E.VERB, f)
            self.assertIn(E.CLASSES, t, f)
            self.assertRegex(t, r"StartupApproved\\Run", f)

    def test_shortcuts_carry_the_programs_id(self):
        """Without it a pinned icon and the running window are two buttons on the taskbar."""
        with open(os.path.join(WINDOWS, "fling.iss"), encoding="utf-8") as h:
            t = re.sub(r"\\\r?\n\s*", "", h.read())
        icons = [x for x in t.splitlines() if x.startswith("Name: \"{user") and 'Parameters: "show"' in x]
        self.assertEqual(len(icons), 2)
        for x in icons:
            self.assertIn('AppUserModelID: "Fling.Fling"', x)


class Switch(M.Base):
    def rows(self, reg):
        self.said = []
        win = mock.Mock()
        win.state.conf = {}
        win.state._set = lambda **kw: self.said.append(kw)
        for p in (mock.patch.object(E, "command", lambda: CMD), mock.patch.object(E, "icon", lambda: "")):
            p.start()
            self.addCleanup(p.stop)
        return [self.show(r) for r in E.settings_rows(F, S, win, reg)]

    def test_off_until_asked(self):
        reg = Memory()
        media, menu = self.rows(reg)
        self.assertFalse(media.toggle.isChecked() or menu.toggle.isChecked())
        self.assertEqual(reg.keys, {})
        menu.toggle.click()
        self.assertEqual(sorted(E.installed(reg)), E.types())
        menu.toggle.click()
        self.assertEqual(reg.keys, {})

    def test_refused(self):
        reg = Memory()
        reg.full = 0
        _media, menu = self.rows(reg)
        menu.toggle.click()
        self.assertFalse(menu.toggle.isChecked())
        self.assertEqual(len(self.said), 1)


if __name__ == "__main__":
    unittest.main()
