# SPDX-License-Identifier: MIT
"""Linux: what plays on the TV in the desktop's media controls (fling_mpris), on a session bus of the
test's own. The other side is PyGObject / dbus-daemon, as in a real desktop, not Qt talking to itself."""
import os
import shutil
import subprocess
import sys
import time
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtCore import QObject, pyqtSignal  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

APP = QApplication.instance() or QApplication([])
LINUX = sys.platform.startswith("linux")


class FakeState(QObject):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.conf, self.did = {"media_controls": True}, []
        self.device = {"ip": "192.0.2.5", "name": "Living room"}
        self.status, self.volume = {}, 40
        self.yt_live = self.remote_ready = False
        self.media = SimpleNamespace(count=0, phase="idle", slideshow=False, slide_paused=False,
                                     next=lambda: self.did.append("queue next"),
                                     prev=lambda: self.did.append("queue prev"))

    def toggle_play(self):
        self.did.append("toggle")

    def seek(self, s):
        self.did.append(("seek", s))

    def stop(self):
        self.did.append("stop")

    def plays(self, state="PLAYING", **kw):
        self.status = {"state": state, "title": "A film", "subtitle": "Kodi", "elapsed": 60.0, "duration": 5400.0,
                       "content_id": "f1", **kw}
        self.changed.emit()


def fake_app():
    return SimpleNamespace(
        tr=lambda t: t, cover_url=lambda st: st.get("image"),
        tv_volume_known=lambda s: getattr(s, "tv_volume", None),
        set_loudness=lambda s, v, seen=None: s.did.append(("volume", v)), told_loudness=lambda s: None,
        TA=SimpleNamespace(clean_name=lambda n: n), SV=SimpleNamespace(is_sv=lambda d: d.get("kind") == "samsung"),
        R=SimpleNamespace(controller=lambda s: SimpleNamespace(hotkey=lambda a: s.did.append(("key", a)))))


@unittest.skipUnless(LINUX and shutil.which("dbus-daemon"), "Linux with dbus-daemon only")
class OnTheBus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import gi
            gi.require_version("Gio", "2.0")
            from gi.repository import Gio, GLib
        except (ImportError, ValueError):
            raise unittest.SkipTest("PyGObject is not installed")
        cls.Gio, cls.GLib = Gio, GLib
        cls.daemon = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1"],
                                      stdout=subprocess.PIPE, text=True)
        cls.addClassCleanup(cls.daemon.stdout.close)
        cls.addClassCleanup(cls.daemon.wait)
        cls.addClassCleanup(cls.daemon.terminate)
        cls.address = cls.daemon.stdout.readline().strip()
        flags = Gio.DBusConnectionFlags
        cls.conn = Gio.DBusConnection.new_for_address_sync(
            cls.address, flags.AUTHENTICATION_CLIENT | flags.MESSAGE_BUS_CONNECTION, None, None)

    def setUp(self):
        import fling_mpris as M
        from PyQt6.QtDBus import QDBusConnection
        self.M = M
        self.link = f"test-{id(self)}"
        self.state, self.panel = FakeState(), SimpleNamespace(show_panel=lambda: self.state.did.append("panel"))
        self.c = M.Controls(fake_app(), self.state, self.panel,
                            QDBusConnection.connectToBus(self.address, self.link), linger=60)
        self.signals = []
        sub = self.conn.signal_subscribe(None, None, None, M.PATH, None, self.Gio.DBusSignalFlags.NONE,
                                         lambda _c, _s, _p, _i, member, args: self.signals.append((member, args)))
        self.addCleanup(self.conn.signal_unsubscribe, sub)
        self.addCleanup(QDBusConnection.disconnectFromBus, self.link)
        self.addCleanup(self.c.close)

    def wait(self, ok, ms=3000):
        end = time.monotonic() + ms / 1000
        while not ok():
            if time.monotonic() > end:
                self.fail("no answer on the bus")
            self.GLib.MainContext.default().iteration(False)
            QTest.qWait(5)

    def ask(self, iface, method, args=None, dest="org.mpris.MediaPlayer2.flingport", path="/org/mpris/MediaPlayer2"):
        got = []
        self.conn.call(dest, path, iface, method, args, None, self.Gio.DBusCallFlags.NONE, 3000, None,
                       lambda c, r: got.append(c.call_finish(r)))
        self.wait(lambda: got)
        return got[0]

    def props(self, iface=None):
        r = self.ask("org.freedesktop.DBus.Properties", "GetAll",
                     self.GLib.Variant("(s)", (iface or self.M.PLAYER,))).get_child_value(0)
        return {r.get_child_value(i).get_child_value(0).get_string():
                r.get_child_value(i).get_child_value(1).get_variant() for i in range(r.n_children())}

    def names(self):
        return [n for n in self.ask("org.freedesktop.DBus", "ListNames", dest="org.freedesktop.DBus",
                                    path="/org/freedesktop/DBus").unpack()[0] if "mpris" in n]

    def do(self, method, sig=None, *args):
        self.ask(self.M.PLAYER, method, self.GLib.Variant(sig, args) if sig else None)

    def test_there_only_while_something_plays(self):
        self.assertEqual(self.names(), [])
        self.state.plays()
        self.assertEqual(self.names(), ["org.mpris.MediaPlayer2.flingport"])
        self.state.status = {}
        self.state.changed.emit()                                 # between two videos: still there
        self.assertEqual(len(self.names()), 1)
        QTest.qWait(120)
        self.assertEqual(self.names(), [])

    def test_a_second_flingport_has_a_name_of_its_own(self):
        from PyQt6.QtDBus import QDBusConnection
        self.state.plays()
        other = FakeState()
        c = self.M.Controls(fake_app(), other, self.panel, QDBusConnection.connectToBus(self.address, "other"))
        other.plays()
        self.assertEqual(sorted(self.names()), ["org.mpris.MediaPlayer2.flingport",
                                                f"org.mpris.MediaPlayer2.flingport.instance{os.getpid()}"])
        c.close()
        QDBusConnection.disconnectFromBus("other")

    def test_the_types_are_the_specifications(self):
        self.state.plays(image="https://example.org/cover.jpg")
        p = self.props()
        self.assertEqual({k: v.get_type_string() for k, v in p.items()}, {
            "PlaybackStatus": "s", "Metadata": "a{sv}", "Position": "x", "Volume": "d", "Rate": "d",
            "MinimumRate": "d", "MaximumRate": "d", "CanGoNext": "b", "CanGoPrevious": "b", "CanPlay": "b",
            "CanPause": "b", "CanSeek": "b", "CanControl": "b"})
        m = p["Metadata"]
        types = {m.get_child_value(i).get_child_value(0).get_string():
                 m.get_child_value(i).get_child_value(1).get_variant().get_type_string() for i in range(m.n_children())}
        self.assertEqual(types, {"mpris:trackid": "o", "mpris:length": "x", "mpris:artUrl": "s",
                                 "xesam:title": "s", "xesam:artist": "as", "xesam:album": "s"})
        d = m.unpack()
        self.assertEqual((d["xesam:title"], d["xesam:artist"], d["xesam:album"], d["mpris:length"]),
                         ("A film", ["Kodi"], "Living room", 5_400_000_000))
        root = self.props(self.M.ROOT)
        self.assertEqual({k: v.get_type_string() for k, v in root.items()}, {
            "CanQuit": "b", "CanRaise": "b", "HasTrackList": "b", "Identity": "s", "DesktopEntry": "s",
            "SupportedUriSchemes": "as", "SupportedMimeTypes": "as"})

    def test_changes_are_told_and_only_they(self):
        self.state.plays()
        self.names()
        self.signals.clear()
        self.state.plays()                                        # the same again
        self.state.plays("PAUSED")
        self.wait(lambda: self.signals)
        self.assertEqual([(m, a.unpack()) for m, a in self.signals],
                         [("PropertiesChanged", (self.M.PLAYER, {"PlaybackStatus": "Paused"}, []))])
        self.signals.clear()
        self.state.plays(title="Another", content_id="f2")
        self.wait(lambda: self.signals)
        changed = self.signals[0][1].unpack()[1]
        self.assertEqual(changed["Metadata"]["xesam:title"], "Another")
        self.assertEqual(changed["PlaybackStatus"], "Playing")

    def test_the_clock_runs_on_and_a_jump_is_told(self):
        self.state.plays()
        QTest.qWait(300)
        self.state.changed.emit()                                 # the TV's old answer once more: not a jump back
        pos = self.props()["Position"].unpack()
        self.assertTrue(60_200_000 < pos < 62_000_000, pos)
        self.signals.clear()
        self.state.plays(elapsed=900.0)
        self.wait(lambda: any(m == "Seeked" for m, _ in self.signals))
        self.assertAlmostEqual(dict(self.signals)["Seeked"].unpack()[0] / 1e6, 900, delta=1)

    def test_the_keys(self):
        self.state.plays()
        self.do("PlayPause"); self.do("Play"); self.do("Pause"); self.do("Stop")
        self.assertEqual(self.state.did, ["toggle", "toggle", "stop"])          # Play: it plays already
        self.state.did.clear()
        self.do("Next")                                           # nothing here takes it
        self.state.yt_live = True
        self.state.plays()
        self.do("Next")
        self.state.media.count, self.state.media.phase = 3, "playing"
        self.state.plays()
        self.do("Previous")
        self.assertEqual(self.state.did, [("key", "next"), "queue prev"])
        self.ask(self.M.ROOT, "Raise")
        self.assertEqual(self.state.did[-1], "panel")

    def test_position_and_volume(self):
        self.state.plays("PAUSED")
        self.do("Seek", "(x)", 30_000_000)
        track = self.props()["Metadata"].unpack()["mpris:trackid"]
        self.do("SetPosition", "(ox)", track, 10_000_000)
        self.do("SetPosition", "(ox)", "/another/track", 20_000_000)
        self.do("SetPosition", "(ox)", track, 99_000_000_000)     # past the end
        self.ask("org.freedesktop.DBus.Properties", "Set",
                 self.GLib.Variant("(ssv)", (self.M.PLAYER, "Volume", self.GLib.Variant("d", 7.5))))
        self.assertEqual(self.state.did, [("seek", 30), ("seek", -80), ("volume", 100)])

    def test_switched_off(self):
        self.state.plays()
        self.state.conf["media_controls"] = False
        self.state.changed.emit()
        self.assertEqual(self.names(), [])

    def test_a_samsung_has_no_clock_to_move(self):
        self.state.device["kind"] = "samsung"
        self.state.plays()
        self.assertFalse(self.props()["CanSeek"].unpack())

    def test_a_notice_without_notify_send(self):
        """Its arguments as the notification service takes them (uint, list, map, int)."""
        import fling_platform as P
        from PyQt6.QtDBus import QDBusConnection
        got = []
        node = self.Gio.DBusNodeInfo.new_for_xml(
            '<node><interface name="org.freedesktop.Notifications"><method name="Notify">'
            + "".join(f'<arg type="{t}" direction="in"/>' for t in ("s", "u", "s", "s", "s", "as", "a{sv}", "i"))
            + '<arg type="u" direction="out"/></method></interface></node>')

        def called(_c, _s, _p, _i, _m, args, inv):
            got.append(args.unpack())
            inv.return_value(self.GLib.Variant("(u)", (1,)))
        reg = self.conn.register_object("/org/freedesktop/Notifications", node.interfaces[0], called, None, None)
        self.addCleanup(self.conn.unregister_object, reg)
        self.ask("org.freedesktop.DBus", "RequestName", self.GLib.Variant("(su)", ("org.freedesktop.Notifications", 0)),
                 dest="org.freedesktop.DBus", path="/org/freedesktop/DBus")
        mine = QDBusConnection(self.link)
        with mock.patch.object(P, "_notifier", None), mock.patch.object(P, "popen", side_effect=FileNotFoundError), \
                mock.patch.object(QDBusConnection, "sessionBus", staticmethod(lambda: mine)):
            P.notify("Living room", "-The film-")
        self.wait(lambda: got)
        self.assertEqual(got[0], ("FlingPort", 0, "video-display", "-The film-", "Living room", [], {}, -1))


@unittest.skipUnless(LINUX, "Linux only")
class Places(unittest.TestCase):
    def test_no_session_bus_is_no_error(self):
        import fling_mpris as M
        with mock.patch.dict(os.environ), mock.patch.object(M.os.path, "exists", return_value=False):
            os.environ.pop("DBUS_SESSION_BUS_ADDRESS", None)
            self.assertIsNone(M.attach(fake_app(), FakeState(), None))

    def test_a_title_with_a_dash_and_a_cover(self):
        import tempfile
        import fling_platform as P
        from PyQt6.QtGui import QPixmap
        pic = QPixmap(8, 8)
        pic.fill()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(P, "_notifier", None), \
                mock.patch.object(P, "CACHE", d), mock.patch.object(P, "popen") as run:
            P.notify("text", "-title", pic)
            cmd = run.call_args[0][0]
            self.assertEqual(cmd[cmd.index("-i") + 1], os.path.join(d, "notice.png"))
            self.assertTrue(os.path.exists(os.path.join(d, "notice.png")))
        self.assertEqual(cmd[-3:], ["--", "-title", "text"])


if __name__ == "__main__":
    unittest.main()
