# SPDX-License-Identifier: MIT
"""`fling mcp` as another program sees it: the real server process, the official client, Flingport's socket
and a simulated TV.  Run: python -m unittest discover -s desktop/tests"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import test_command as TC

A, spin, TV_A, TV_B, P = TC.A, TC.spin, TC.TV_A, TC.TV_B, TC.P
from PyQt6.QtNetwork import QLocalServer, QLocalSocket  # noqa: E402

import fling_actions as AC  # noqa: E402
import fling_ai_ui as U  # noqa: E402
import fling_mcp as M  # noqa: E402

try:
    import mcp  # noqa: F401
    HAS_MCP = True
except ImportError:
    HAS_MCP = False


class Base(TC.Base):
    def setUp(self):
        super().setUp()
        self.profile = tempfile.mkdtemp(prefix="fling-mcp-")           # a socket of this test's own
        with mock.patch.object(P, "PROFILE", self.profile):
            self.name = P.instance("fling-panel")
        self.assertNotEqual(self.name, "fling-panel")
        p = mock.patch.object(A, "SOCKET", self.name)
        p.start()
        self.addCleanup(p.stop)
        self.handled = []

    def host(self, on=True):
        s, tv = self.make(mcp=on)
        server = QLocalServer()
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.assertTrue(server.listen(self.name))
        self.addCleanup(server.close)
        M.answer(server, s, lambda c: self.handled.append(c) or ("status" if c == "ask" else None))
        return s, tv

    def away(self, fn):
        """fn() on another thread while the Qt loop runs here, as two processes do."""
        out = []

        def work():
            try:
                out.append(fn())
            except BaseException as e:
                out.append(e)
        threading.Thread(target=work, daemon=True).start()
        self.assertTrue(spin(lambda: out, 60))
        if isinstance(out[0], BaseException):
            raise out[0]
        return out[0]


class Socket(Base):
    def test_a_call(self):
        s, tv = self.host()
        got = self.away(lambda: M.call("set_volume", {"level": 22}))
        self.assertEqual((got["status"], tv.volume_info["level"]), ("done", 22))
        self.assertIn("22", self.com.text)                             # the panel says it too
        self.assertNotIn("192.0.2", json.dumps(self.away(lambda: M.call("tv_status", {}))))

    def test_off_until_switched_on(self):
        s, tv = self.host()
        for on in (False, None, "yes", 1):
            s.conf["mcp"] = on
            self.assertEqual(self.away(lambda: M.call("tv_power", {"on": False})), {"status": "error", "message": M.OFF})
        self.assertEqual(tv.keys, [])

    def test_the_yes_is_asked_here(self):
        s, tv = self.host()
        self.panel.hide()
        out = []
        threading.Thread(target=lambda: out.append(M.call("select_tv", {"name": "Bedroom"})), daemon=True).start()
        self.assertTrue(spin(lambda: self.com._window is not None and self.com._window.isVisible(), 5))
        self.com._window.no.click()
        self.assertTrue(spin(lambda: out, 5))
        self.assertEqual((out[0]["status"], s.ip), ("declined", TV_A["ip"]))

    def test_a_program_that_goes_away_takes_its_call_back(self):
        s, tv = self.host()
        gone, out = threading.Event(), []
        threading.Thread(target=lambda: out.append(M.call("select_tv", {"name": "Bedroom"}, gone.is_set)), daemon=True).start()
        self.assertTrue(spin(lambda: self.com.question, 5))
        gone.set()
        self.assertTrue(spin(lambda: not self.com.question, 5))
        self.assertEqual(s.ip, TV_A["ip"])

    def test_the_old_commands_still_work(self):
        self.host()
        self.assertTrue(self.away(lambda: A.send_to_running("cast-tab")))
        self.assertEqual(self.handled, ["cast-tab"])

    def test_odd_messages(self):
        s, tv = self.host()

        def send(data, pieces=1):
            k = QLocalSocket()
            k.connectToServer(self.name)
            k.waitForConnected(1000)
            n = max(1, len(data) // pieces)
            for i in range(0, len(data), n):
                k.write(data[i:i + n]); k.flush(); k.waitForBytesWritten(200)
                threading.Event().wait(0.02)
            out = b""
            while k.waitForReadyRead(1500):
                out += bytes(k.readAll())
                if out.endswith(b"ok\n"):
                    break
            return out
        for bad in (b"mcp\t{\n", b"mcp\t[]\n", b"mcp\t{}\n", b'mcp\t{"name": ["x"], "args": 5}\n', b"mcp\t\xff\n"):
            self.assertIn(b'"error"', self.away(lambda: send(bad)))
        self.assertIn(b'"done"', self.away(lambda: send(b'mcp\t{"name": "list_tvs", "args": {}}\n', 5)))
        self.assertEqual(self.away(lambda: send(b"mcp\t" + b"x" * 40000)), b"")
        self.assertEqual((self.handled, tv.keys), ([], []))

    def test_flingport_is_started_only_if_allowed(self):
        with mock.patch.object(P, "popen") as popen, mock.patch.object(M, "START_TIME", 0.5):
            with mock.patch.object(A, "load_conf", lambda: {}):
                self.assertEqual(M.call("tv_status", {})["message"], M.OFF)
            popen.assert_not_called()
            with mock.patch.object(A, "load_conf", lambda: {"mcp": True}):
                self.assertEqual(M.call("tv_status", {})["message"], M.GONE)
            popen.assert_called_once_with(P.self_command("tray"))


@unittest.skipUnless(HAS_MCP, "the mcp package is not installed")
class Server(Base):
    def talk(self, steps, exe=None):
        """steps(session) with the official client and the real `fling mcp` process."""
        import anyio
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        app = os.path.join(os.path.dirname(A.__file__), "fling_app.py")
        env = dict(os.environ, FLING_PROFILE=self.profile)

        async def run():
            async with stdio_client(StdioServerParameters(command=exe or sys.executable, args=[app, "mcp"], env=env)) as (r, w):
                async with ClientSession(r, w) as c:
                    await c.initialize()
                    return await steps(c)
        return self.away(lambda: anyio.run(run))

    def test_tools_and_a_call(self):
        s, tv = self.host()

        async def steps(c):
            return (await c.list_tools(), await c.call_tool("set_volume", {"level": 24}), await c.call_tool("set_volume", {"level": 500}))
        tools, good, bad = self.talk(steps)
        self.assertEqual({t.name: t.input_schema for t in tools.tools}, {a.name: a.schema for a in AC.ACTIONS.values()})
        self.assertEqual({t.name for t in tools.tools if t.annotations.read_only_hint}, {n for n, a in AC.ACTIONS.items() if a.risk == "read"})
        self.assertFalse(good.is_error)
        self.assertEqual((json.loads(good.content[0].text)["status"], tv.volume_info["level"]), ("done", 24))
        self.assertTrue(bad.is_error)

    @unittest.skipUnless(sys.platform == "win32", "only Windows has programs without stdio")
    def test_without_a_console_as_fling_exe(self):
        pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        s, tv = self.host()

        async def steps(c):
            return await c.call_tool("list_tvs", {})
        self.assertIn("Bedroom", self.talk(steps, pythonw).content[0].text)

    def test_it_ends_with_the_program_that_started_it(self):
        app = os.path.join(os.path.dirname(A.__file__), "fling_app.py")
        p = subprocess.run([sys.executable, app, "mcp"], input=b"", capture_output=True, timeout=60, env=dict(os.environ, FLING_PROFILE=self.profile))
        self.assertEqual((p.returncode, p.stdout), (0, b""))


class Copy(Base):
    def test_the_setups(self):
        cmd = [r"C:\Program Files\Fling\Fling.exe", "mcp"]
        got = {n: t for n, t, _ in M.setups(cmd)}
        for n in ("Claude Desktop", "Cursor", "LM Studio"):
            self.assertEqual(json.loads(got[n]), {"mcpServers": {"flingport": {**({"type": "stdio"} if n == "Cursor" else {}), "command": cmd[0], "args": ["mcp"]}}})
        self.assertEqual(got["Claude Code"], r'claude mcp add --transport stdio --scope user flingport -- "C:\Program Files\Fling\Fling.exe" mcp')

    def test_switch_and_copy(self):
        import fling_settings as S
        s, tv = self.ready()
        S.F = A
        S._register_phrases()
        U.S = S
        p = U.AiPage(mock.Mock(state=s))
        self.addCleanup(p.deleteLater)
        self.assertTrue(p.mcp_box.isHidden())
        p.mcp.toggle.setChecked(True)
        self.assertIs(s.conf["mcp"], True)
        with mock.patch.object(A.QApplication, "clipboard") as clip:
            p.mcp_buttons[0].click()
        self.assertIn("flingport", clip().setText.call_args[0][0])
        self.assertFalse(p.mcp_note.isHidden())
        p.mcp.toggle.setChecked(False)
        self.assertIs(s.conf["mcp"], False)


class Words(unittest.TestCase):
    def test_both_languages(self):
        with mock.patch.object(A, "LANG", "en"):
            for ru, en in M.EN:
                self.assertEqual(A.tr(ru), en)


if __name__ == "__main__":
    unittest.main()
