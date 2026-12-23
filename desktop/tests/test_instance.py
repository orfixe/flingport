# SPDX-License-Identifier: MIT
"""Command forwarding with no active FlingPort profile or TV."""
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
import uuid

DESKTOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESKTOP))
import fling_instance as client


class Protocol(unittest.TestCase):
    def setUp(self):
        self.socket = Mock()
        factory = patch.object(client, "QLocalSocket", return_value=self.socket)
        factory.start()
        self.addCleanup(factory.stop)
        self.socket.waitForConnected.return_value = True
        self.socket.write.side_effect = len
        self.socket.bytesToWrite.return_value = 0
        self.socket.bytesAvailable.return_value = 0

    def chunks(self, *chunks):
        self.socket.waitForReadyRead.side_effect = [True] * len(chunks) + [False]
        self.socket.readAll.side_effect = chunks

    def test_default_show(self):
        self.chunks(b"o", b"k\n")
        self.assertEqual(client.forward_simple("profile", []), 0)
        self.socket.connectToServer.assert_called_once_with("profile")
        self.socket.write.assert_called_once_with(b"show")
        self.socket.disconnectFromServer.assert_called_once()

    def test_queued_ack(self):
        self.socket.bytesAvailable.return_value = 3
        self.socket.readAll.return_value = b"ok\n"
        self.assertEqual(client.forward_simple("test", ["toggle"]), 0)
        self.socket.waitForReadyRead.assert_not_called()

    def test_old_ack(self):
        self.chunks(b"ok")
        self.assertTrue(client.send("test", "show"))

    def test_gateway_reply_split_in_utf8(self):
        message = "ok\tСеть".encode()
        self.chunks(message[:4], message[4:] + b"\n", b"ok\n")
        with patch.object(sys, "stdout", io.StringIO()) as out:
            self.assertTrue(client.send("test", "gateway\tstatus"))
            self.assertEqual(out.getvalue(), "ok\tСеть\n")

    def test_no_server(self):
        self.socket.waitForConnected.return_value = False
        for cmd in ("show", "toggle", "settings", "about", "help", "setup"):
            self.assertIsNone(client.forward_simple("test", [cmd]))
        self.assertEqual(client.forward_simple("test", ["quit"]), 0)
        self.socket.write.assert_not_called()

    def test_do_not_repeat_uncertain_toggle(self):
        self.chunks()
        with patch.object(sys, "stderr", io.StringIO()):
            self.assertEqual(client.forward_simple("test", ["toggle"]), 1)
        self.socket.write.assert_called_once_with(b"toggle")

    def test_a_silent_panel_does_not_block_the_shortcut(self):
        for cmd in ("show", "settings", "setup", "about", "help"):
            self.chunks()
            self.assertIsNone(client.forward_simple("test", [cmd]), cmd)
        self.chunks()
        self.assertEqual(client.forward_simple("test", ["quit"]), 0)

    def test_a_panel_that_closed_without_an_answer_is_gone(self):
        self.socket.state.return_value = client._GONE
        for cmd in ("show", "toggle"):
            self.chunks()
            self.assertIsNone(client.forward_simple("test", [cmd]), cmd)
        self.chunks()
        self.assertIs(client.send("test", "show"), False)

    def test_reject_partial_word(self):
        self.chunks(b"not ok\n")
        self.assertIsNone(client.send("test", "show"))

    def test_special_modes_use_full_parser(self):
        for args in (["--after-restart", "25"], ["--make-icon"], ["--catt"], ["send", "A B"],
                     ["show", "extra"], ["gateway"], ["tray"], ["volume", "+2"]):
            self.assertIsNone(client.forward_simple("test", args))
        self.socket.connectToServer.assert_not_called()

    def test_short_write(self):
        self.socket.write.side_effect = None
        self.socket.write.return_value = -1
        self.assertIsNone(client.send("test", "toggle"))
        self.socket.disconnectFromServer.assert_called_once()


class OneStart(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = os.path.join(tmp.name, "not", "there", "yet")

    def test_the_second_start_waits_for_the_first(self):
        first = client.claim_start(self.folder)
        self.assertTrue(first.isLocked())
        self.assertFalse(client.claim_start(self.folder, 50).isLocked())    # it hangs: started anyway
        first.unlock()
        second = client.claim_start(self.folder, 50)
        self.assertTrue(second.isLocked())
        second.unlock()

    def test_a_killed_start_blocks_nobody(self):
        code = ("import os, sys; sys.path.insert(0, sys.argv[1]); import fling_instance as i;"
                "lock = i.claim_start(sys.argv[2]); print(lock.isLocked(), flush=True); os._exit(1)")
        out = subprocess.run([sys.executable, "-B", "-c", code, str(DESKTOP), self.folder],
                             capture_output=True, text=True, timeout=15).stdout
        self.assertEqual(out.strip(), "True")
        self.assertTrue(os.path.exists(os.path.join(self.folder, "start.lock")))
        lock = client.claim_start(self.folder, 500)
        self.assertTrue(lock.isLocked())
        lock.unlock()


    def test_a_lock_nobody_can_answer_for_goes_by_age(self):
        """Emptied by a power cut, or left by another computer that shares the home folder."""
        os.makedirs(self.folder)
        path = os.path.join(self.folder, "start.lock")
        for left in (b"", b"999999\npython\nelsewhere\nanother-machine\n\n"):
            Path(path).write_bytes(left)
            os.utime(path, (time.time() - 3600,) * 2)
            lock = client.claim_start(self.folder, 50)
            self.assertTrue(lock.isLocked(), left)
            lock.unlock()

    def test_asks_before_it_waits(self):
        first = client.claim_start(self.folder)
        self.assertIsNone(client.claim_start(self.folder, 50, ask=lambda: True))
        self.assertFalse(client.claim_start(self.folder, 50, ask=lambda: False).isLocked())
        first.unlock()
        asked = Mock()
        client.claim_start(self.folder, 50, ask=asked).unlock()
        asked.assert_not_called()                      # nobody else is starting: main() asks itself


class TwoAccounts(unittest.TestCase):
    """Another account's FlingPort holds the plain name (checked with two real accounts on Linux)."""
    def test_the_second_account_gets_its_own_name(self):
        from PyQt6.QtCore import QCoreApplication
        from PyQt6.QtNetwork import QLocalServer
        self.app = QCoreApplication.instance() or QCoreApplication([])
        name = "fling-test-" + uuid.uuid4().hex
        server, real = QLocalServer(), QLocalServer.listen
        with patch.object(client.QLocalServer, "listen",
                          lambda s, n: False if n == name else real(s, n)):
            self.assertTrue(client.listen(server, name))
        self.addCleanup(server.close)
        self.assertEqual(server.serverName(), client.own_name(name))
        sock = client._connected(name)                 # the plain name leads nowhere: the own one is asked
        self.assertIsNotNone(sock)
        sock.abort()


class Collected(unittest.TestCase):
    def test_a_garbage_collection_before_the_command_is_harmless(self):
        """In a process of its own: it ended with an access violation."""
        server = """
import gc, sys
sys.path.insert(0, sys.argv[1])
from PyQt6.QtCore import QCoreApplication, QTimer
from PyQt6.QtNetwork import QLocalServer
import fling_instance as i
app = QCoreApplication([])
server = QLocalServer()
i.serve(server, lambda c: QTimer.singleShot(100, app.quit) or "got " + c)
server.newConnection.connect(lambda: gc.collect())
print(i.listen(server, sys.argv[2]), flush=True)
QTimer.singleShot(15000, app.quit)
app.exec()
"""
        from PyQt6.QtNetwork import QLocalSocket
        name = "fling-test-" + uuid.uuid4().hex
        p = subprocess.Popen([sys.executable, "-B", "-c", server, str(DESKTOP), name],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        with p:
            self.assertEqual(p.stdout.readline().strip(), "True")
            sock = QLocalSocket()
            sock.connectToServer(name)
            self.assertTrue(sock.waitForConnected(1000))
            time.sleep(0.5)
            sock.write(b"show")
            sock.flush()
            sock.waitForReadyRead(5000)
            self.assertEqual(bytes(sock.readAll()), b"got show\nok\n")
            self.assertEqual(p.wait(10), 0)


class DoorCommands(unittest.TestCase):
    def test_what_the_welcome_can_not_do_is_kept_for_the_panel(self):
        front, leave = Mock(), Mock()
        with patch.object(client, "QLocalServer"), patch.object(client, "listen"):
            door = client.Door("test", front, leave)
        for cmd in ("show", "tray", "scene\tEvening", "play\tfilm.mp4"):
            door._handle(cmd)
        self.assertEqual(door.held, ["scene\tEvening", "play\tfilm.mp4"])
        self.assertEqual(front.call_count, 4)
        self.assertFalse(door.quit)
        door._handle("quit")
        self.assertTrue(door.quit)
        leave.assert_called_once()


class WelcomeOpen(unittest.TestCase):
    """The real program at its first run: the shortcut is clicked again while the welcome is open."""
    def test_second_click_and_quit_reach_it(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
            env = dict(os.environ, FLING_PROFILE=profile, QT_QPA_PLATFORM="offscreen")

            def start(*args):
                p = subprocess.Popen([sys.executable, "-B", str(DESKTOP / "fling_app.py"), *args], env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.addCleanup(p.wait)
                self.addCleanup(p.kill)
                return p
            first = start()
            name = subprocess.run([sys.executable, "-B", "-c", "import fling_platform as P; print(P.panel_socket())"],
                                  cwd=DESKTOP, env=env, capture_output=True, text=True).stdout.strip()
            end = time.monotonic() + 40
            while client.send(name, "show") is not True:
                self.assertIsNone(first.poll())
                self.assertLess(time.monotonic(), end, "the welcome takes no commands")
                time.sleep(0.2)
            self.assertEqual(start("show").wait(10), 0)             # it waited 15 s and opened a second one
            self.assertEqual(start("scene", "Evening").wait(10), 0)  # a command for later: the same
            self.assertIsNone(first.poll())
            self.assertEqual(start("quit").wait(10), 0)
            self.assertEqual(first.wait(10), 0)
            self.assertFalse(os.path.exists(os.path.join(profile, "Fling", "fling.json")))   # it asks again next time


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux only")
class Place(unittest.TestCase):
    """The socket's file on Linux: this user's own folder, not the shared /tmp."""

    def setUp(self):
        import fling_platform
        self.P = fling_platform

    def test_the_runtime_folder_then_the_data_folder(self):
        mine = Mock(st_uid=os.getuid())
        with patch.object(self.P, "PROFILE", ""), patch.object(self.P, "DATA", "/home/u/.local/share/fling"):
            with patch.object(self.P.os, "stat", return_value=mine), patch.object(self.P.os, "access", return_value=True):
                self.assertEqual(self.P.panel_socket(), f"/run/user/{os.getuid()}/fling-panel")
            with patch.object(self.P.os, "stat", return_value=Mock(st_uid=os.getuid() + 1)):
                self.assertEqual(self.P.panel_socket(), "/home/u/.local/share/fling/fling-panel")
            with patch.object(self.P.os, "stat", side_effect=FileNotFoundError), \
                    patch.object(self.P, "DATA", "/home/" + "u" * 90):
                self.assertEqual(self.P.panel_socket(), "fling-panel")            # too long for a socket

    def test_an_older_flingport_in_tmp_still_hears(self):
        import socket
        with tempfile.TemporaryDirectory() as tmp, patch.object(client.tempfile, "gettempdir", return_value=tmp):
            self.assertIsNone(client._before("/run/user/1/fling-panel"))
            with socket.socket(socket.AF_UNIX) as s:
                s.bind(os.path.join(tmp, "fling-panel"))
                self.assertEqual(client._before("/run/user/1/fling-panel"), os.path.join(tmp, "fling-panel"))
                self.assertIsNone(client._before("fling-panel"))
                with patch.object(client.os, "getuid", return_value=os.getuid() + 1):     # another user's
                    self.assertIsNone(client._before("/run/user/1/fling-panel"))


class Entry(unittest.TestCase):
    def test_real_quit_empty_profile(self):
        env = dict(os.environ, FLING_PROFILE=str(Path(tempfile.gettempdir()) / uuid.uuid4().hex),
                   QT_QPA_PLATFORM="offscreen")
        result = subprocess.run([sys.executable, "-B", str(DESKTOP / "fling_app.py"), "quit"],
                                env=env, timeout=15, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_second_launch_avoids_widgets(self):
        code = """
import runpy, sys
from unittest.mock import patch
from pathlib import Path
entry = Path(sys.argv[1])
sys.path.insert(0, str(entry.parent))
import fling_instance, fling_platform
sys.argv = [str(entry), "toggle"]
with patch.object(fling_instance, "send", return_value=True) as send:
    try:
        runpy.run_path(str(entry), run_name="__main__")
    except SystemExit as exc:
        assert exc.code == 0
    else:
        raise AssertionError("entry did not exit")
    send.assert_called_once_with(fling_platform.panel_socket(), "toggle")
assert "PyQt6.QtWidgets" not in sys.modules
assert "fling_remote" not in sys.modules
"""
        env = dict(os.environ, FLING_PROFILE=str(Path(tempfile.gettempdir()) / uuid.uuid4().hex),
                   QT_QPA_PLATFORM="offscreen")
        result = subprocess.run([sys.executable, "-B", "-c", code, str(DESKTOP / "fling_app.py")],
                                env=env, timeout=15, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
