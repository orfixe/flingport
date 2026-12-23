# SPDX-License-Identifier: MIT
"""Windows Firewall between the TV and the files FlingPort serves (fling_firewall), on made-up rules:
nothing is asked of this computer's firewall. Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_library import APP, Base, touch  # noqa: E402

import fling_app as F  # noqa: E402
import fling_firewall as W  # noqa: E402
import fling_samsung as SV  # noqa: E402

EXE = r"C:\Apps\Fling\Fling.exe"


def rule(action="Block", profile="Public", app=EXE.lower(), proto="6", more="", active="TRUE", way="In"):
    """As Windows writes them after its question."""
    return (f"v2.10|Action={action}|Active={active}|Dir={way}|Protocol={proto}|"
            + (f"Profile={profile}|" if profile else "") + (f"App={app}|" if app else "")
            + f"Name=fling.exe|Desc=fling.exe|{more}")


@unittest.skipUnless(os.name == "nt", "Windows paths")
class JudgeTest(unittest.TestCase):
    def judge(self, *rules, net="Public"):
        return W.judge(rules, [EXE], net)[0]

    def test_cancel_leaves_a_block(self):
        self.assertEqual(W.judge([rule(), rule(proto="17")], [EXE], "Public"), ("block", "fling.exe"))

    def test_a_block_beats_an_allow(self):
        self.assertEqual(self.judge(rule("Allow"), rule()), "block")

    def test_only_on_its_kind_of_network(self):
        self.assertEqual(self.judge(rule("Allow", "Private"), rule(profile="Public"), net="Private"), "allow")
        self.assertEqual(self.judge(rule("Allow", "Private")), "none")
        self.assertEqual(self.judge(rule(profile="")), "block")                # no profile: every network

    def test_rules_that_say_nothing_about_us(self):
        for r in (rule(app=r"c:\other\fling.exe"), rule(proto="17"), rule(active="FALSE"), rule(way="Out"),
                  rule(app=""), rule(more="LPort=80|"), rule(more="RA4=192.0.2.9|")):
            self.assertEqual(self.judge(r), "none", r)

    def test_a_port_opened_by_hand(self):
        self.assertEqual(self.judge(rule("Allow", app="", more="LPort2_10=45000-47000|")), "allow")
        self.assertEqual(self.judge(rule("Allow", app="", more="LPort=445|")), "none")
        self.assertEqual(self.judge(rule("Allow", app="", more="Svc=upnphost|")), "none")


@unittest.skipUnless(os.name == "nt", "Windows only")
class CheckTest(unittest.TestCase):
    def check(self, rules, kinds=4, failed=False, frozen=True, off=(), all_blocked=()):
        def setting(key, name):
            return {"EnableFirewall": 0 if key in off else 1, "DoNotAllowExceptions": int(key in all_blocked)}[name]
        with mock.patch.object(W, "_active_profiles", lambda: kinds), mock.patch.object(W, "_read_rules", lambda: rules), \
                mock.patch.object(W, "_setting", setting), mock.patch.object(W, "_apps", lambda: {EXE}), \
                mock.patch.object(W.P, "FROZEN", frozen):
            return W.check(failed)

    def test_block(self):
        self.assertEqual(self.check([rule()]), {"kind": "block", "name": "fling.exe", "net": "Public"})
        self.assertIsNone(self.check([rule("Allow")]))
        self.assertIsNone(self.check([rule()], off=("PublicProfile",)))

    def test_no_permission_counts_only_after_a_failure(self):
        other = [rule("Allow", "Private")]
        self.assertIsNone(self.check(other))
        self.assertEqual(self.check(other, failed=True)["kind"], "none")
        self.assertIsNone(self.check(other, failed=True, frozen=False))       # from source: another Python may serve

    def test_two_networks(self):
        rules = [rule(), rule("Allow", "Private")]                             # home and a VPN marked public
        self.assertIsNone(self.check(rules, kinds=6))
        self.assertEqual(self.check(rules, kinds=6, failed=True)["net"], "Public")

    def test_everything_blocked(self):
        self.assertEqual(self.check([rule("Allow")], all_blocked=("PublicProfile",))["kind"], "all")

    def test_never_breaks_a_cast(self):
        with mock.patch.object(W, "_active_profiles", mock.Mock(side_effect=OSError)):
            self.assertIsNone(W.check(True))

    def test_reads_this_computer(self):
        self.assertIn(W._active_profiles(), range(8))
        self.assertTrue(W._read_rules())


WALL = {"kind": "block", "name": "fling.exe", "net": "Private"}


class CastTest(Base):
    def cast(self, wall, *names, kind="video", adb=False):
        st = self.state()
        self.pushed = []
        st.adb_ok = lambda: adb
        st.adb_push = lambda path, why="", then=None, say="": self.pushed.append(path)
        m = st.media
        m.items = [{"src": touch(self.lib, n)} for n in names]
        m.order, m.pos, m.phase = list(range(len(names))), 0, "playing"
        p = mock.patch.object(W, "check", lambda failed=False: wall)
        p.start()
        self.addCleanup(p.stop)
        return st, m

    def test_said_plainly(self):
        st, m = self.cast(WALL, "film.mp4")
        m._exited(m.gen, m.items[0], "video", 1, "Error: Chromecast failed to load media (error code 104).")
        self.assertIn("«fling.exe» и рядом колонку «Частная»", st.last_error)
        self.assertTrue(W.said(st.last_error))
        self.assertEqual((m.phase, self.pushed), ("idle", []))

    def test_the_queue_stops_at_once(self):
        st, m = self.cast(WALL, "1.jpg", "2.jpg", "3.jpg")
        self.assertTrue(m._walled(m.gen, m.items[0]))
        self.assertEqual((m.phase, m.count), ("stopped", 3))

    def test_with_adb_the_film_is_still_copied(self):
        st, m = self.cast(WALL, "film.mp4", adb=True)
        m._walled(m.gen, m.items[0])
        self.assertEqual(len(self.pushed), 1)

    def test_the_tv_did_come_for_it(self):
        st, m = self.cast(WALL, "film.mp4")
        m.items[0]["fetched"] = True                   # so it is the format, whatever the rules say
        m._exited(m.gen, m.items[0], "video", 1, "Error: Chromecast failed to load media (error code 104).")
        self.assertFalse(W.said(st.last_error))

    def test_no_wall(self):
        st, m = self.cast(None, "film.mp4")
        self.assertFalse(m._walled(m.gen, m.items[0]))
        self.assertEqual(m.phase, "playing")

    def test_dlna(self):
        for fetched, says in ((False, 1), (True, 0)):
            said = []
            hub = SimpleNamespace(server=SimpleNamespace(token="t", path="x", fetched=fetched), _say=said.append)
            with mock.patch.object(W, "check", lambda failed=False: WALL), mock.patch.object(SV, "F", F, create=True):
                SV.Hub._walled(hub, "t")
                SV.Hub._walled(hub, "older")
            self.assertEqual(len(said), says)


class DiagnosticsTest(Base):
    def test_text_and_button(self):
        import fling_settings as S
        for wall in (WALL, None):
            with mock.patch.object(S, "F", F), mock.patch.object(W, "check", lambda failed=False: wall):
                w = S.NetworkStats(SimpleNamespace(probe_summary=lambda: dict(checks=0, errors=0, stale=0, p95_ms=None)))
                self.addCleanup(w.close)
                w.show()
                APP.processEvents()
                self.assertEqual((w.wall.isVisible(), w.wall_button.isVisible(), "fling.exe" in w.wall.text()),
                                 (bool(wall),) * 3)


if __name__ == "__main__":
    unittest.main()
