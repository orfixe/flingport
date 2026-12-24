# SPDX-License-Identifier: MIT
"""tools/typing_probe.py against a stand-in for the TV: it types, reads back and takes its text away, and nothing
but letters and Backspace gets out. Run: python -m unittest discover -s desktop/tests"""
import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import unittest
from unittest import mock
from xml.sax.saxutils import quoteattr

sys.path.insert(0, os.path.dirname(__file__))
import test_own_keyboard as OK  # noqa: E402
import test_tv_switch as TS  # noqa: E402
import test_typing_path as TP  # noqa: E402
from test_tv_typing import APP, RemoteMessage  # noqa: E402

A = TS.A
IP = TS.TV_A["ip"]
_spec = importlib.util.spec_from_file_location("typing_probe", os.path.join(os.path.dirname(__file__), "..", "..", "tools", "typing_probe.py"))
TPR = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(TPR)


class Screen(TS.FakeRemote):
    """One TV: a field that has the focus. `reports`: it tells its text over the remote's session."""
    reports, text, password, other = True, "", False, False

    def __init__(self, atv, host):
        super().__init__(host, "ok")
        self.atv, self.keys, self._remote_message_protocol = atv, [], object()
        if not Screen.reports:                               # one that names its app and no field has a keyboard of its own
            self.current_app = None

    def _tell(self, first=False):
        if not Screen.reports:
            return
        m = RemoteMessage()
        if first:
            m.remote_ime_key_inject.app_info.app_package = "org.example"
            m.remote_ime_key_inject.app_info.counter = 1      # 0 where there is no field
            m.remote_ime_key_inject.text_field_status.value = Screen.text
        else:
            m.remote_ime_show_request.remote_text_field_status.value = Screen.text
        for t in list(A._REMOTE_TAPS):
            self.atv.loop.call_soon(t, self._remote_message_protocol, m)

    async def async_connect(self):
        await super().async_connect()
        self.atv.loop.call_later(0.1, self._tell, True)

    def send_text(self, s):
        Screen.text += s
        self._tell()

    def send_key_command(self, code, direction=None):
        self.keys.append(code)
        n = next((len(w) for w in TP.TV.WHOLE if Screen.text.endswith(w)), 1)
        Screen.text = Screen.text[:-n]
        self._tell()


class OwnScreen(OK.OwnTV):
    def __init__(self, atv, host, app):
        super().__init__(atv, app)
        self.host = host

    def __getattr__(self, name):
        if name.startswith("add_"):
            return lambda f: None
        raise AttributeError(name)

    async def async_connect(self):
        pass

    def keep_reconnecting(self, *a):
        pass

    def disconnect(self):
        pass


class Probe(TS.Base):
    def setUp(self):
        super().setUp()
        Screen.reports, Screen.text, Screen.password, Screen.other = True, "", False, False
        self.adb = []

        def make(atv, host, key):
            A._tap_remote_messages(atv._field_msg)               # as the real _make
            r = Screen(atv, host)
            self.made.append(r)
            return r
        for target, name, value in ((A.ATV, "_make", make), (TPR.subprocess, "run", self.adb_run)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def adb_run(self, result, **kw):
        cmd = result[3:]
        self.adb.append(cmd)
        out = ""
        if "uiautomator" in cmd:
            out = (f'<?xml version="1.0"?><hierarchy><node class="android.widget.EditText" focused="true" '
                   f'password="{str(Screen.password).lower()}" text={quoteattr(Screen.text)}/></hierarchy>')
        elif "window" in cmd:
            out = "mCurrentFocus=Window{1 u0 org.example/.Search}"
        elif cmd[:3] == ["shell", "input", "text"]:
            Screen.text += TP.Others.android(cmd[3])
            return subprocess.CompletedProcess(result, 0, "", "")
        elif cmd[:3] == ["shell", "input", "keyevent"]:
            Screen.text = Screen.text[:-len(cmd[3:])]
        return subprocess.CompletedProcess(result, 0, out.encode(), b"")

    def probe(self, paired=True):
        if paired:
            self.pair(IP)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = TPR.probe(A, APP, TPR.Box("adb", "serial", self.adb_run), IP, paired)
        return code, out.getvalue()

    def test_all_strings(self):
        code, out = self.probe()
        self.assertEqual((code, Screen.text), (0, ""), out)
        self.assertEqual({k for r in self.made for k in r.keys}, {67})
        self.assertIn("reports its field: yes", out)
        self.assertIn("other remote commands: none", out)
        self.assertRegex(out, r"median \d+ ms")

    def test_a_tv_that_reports_nothing(self):
        Screen.reports = False
        code, out = self.probe()
        self.assertEqual((code, Screen.text), (0, ""), out)

    def test_over_adb(self):
        code, out = self.probe(paired=False)
        self.assertEqual((code, Screen.text), (0, ""), out)
        self.assertEqual({tuple(c[:3]) for c in self.adb if c[0] == "shell"},
                         {("shell", "input", "text"), ("shell", "input", "keyevent")})

    def test_not_into_a_password_or_somebodys_text(self):
        for text, password in (("mine", False), ("", True)):
            Screen.text, Screen.password = text, password
            with self.assertRaises(TPR.Stop):
                self.probe()
            self.assertEqual((Screen.text, self.made), (text, []))

    def own(self, pkg, board, search=None):
        tvs = []

        def make(atv, host, key):
            A._tap_remote_messages(atv._field_msg)
            r = OwnScreen(atv, host, pkg)
            tvs.append(r)
            return r

        def run(cmd, **kw):
            text = " ".join(cmd[3:])
            if "exec-out" in cmd:
                return subprocess.CompletedProcess(cmd, 0, board.window().encode(), b"")
            rc, out = board(cmd[4])
            self.adb.append(text)
            return subprocess.CompletedProcess(cmd, rc, out, "")
        self.pair(IP)
        out = io.StringIO()
        with mock.patch.object(A.ATV, "_make", make), mock.patch.object(A.OWN.Presser, "WAIT", 0.01), \
                contextlib.redirect_stdout(out):
            code = TPR.probe_own(A, APP, TPR.Box("adb", "serial", run), IP, search)
        return code, out.getvalue(), tvs[-1]

    def test_own_keyboard(self):
        b = OK.Board(OK.ALL, "en", pkg=OK.YT)
        b.unread = True
        code, out, tv = self.own(OK.YT, b)
        self.assertEqual((code, tv.text, tv.closed, tv.links), (0, "", False, []), out)
        self.assertFalse([c for c in self.adb if "input tap" in c or "keyevent" in c])
        code, out, tv = self.own(OK.YT, b, "кино")
        self.assertEqual((code, len(tv.links), tv.closed), (0, 1, False), out)
        self.assertFalse([c for c in self.adb if "input tap" in c or "keyevent" in c])

    def test_own_keyboard_pressed(self):
        b = OK.Board(OK.ALL, "en")
        code, out, tv = self.own(OK.KP, b)
        self.assertEqual((code, b.typed), (0, ""), out)              # read, not pressed
        code, out, tv = self.own(OK.KP, b, "кино")
        self.assertEqual((code, b.typed, tv.links), (0, "кино", []), out)

    def test_the_gate(self):
        g, r = TPR.Gate(), mock.Mock()
        key = r.send_key_command
        g.wrap(r)
        for code in (67, 66, 23, 24, 25, 164, 85, 26):
            r.send_key_command(code)
        r.send_launch_app_command("netflix://")
        key.assert_called_once_with(67)
        self.assertEqual(len(g.stopped), 8)


if __name__ == "__main__":
    unittest.main()
