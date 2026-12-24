# SPDX-License-Identifier: MIT
"""One app is one tile (fling_appid, fling_remote, fling_transfer): from the TV, the agent, ADB, the
catalogue, by hand, the usual set, an import and an old profile. No TV: stand-ins.
Run: python -m unittest discover -s desktop/tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_smart import APP, A_IP, Base, R, SV, fake  # noqa: E402

import fling_appid as ID  # noqa: E402
import fling_transfer as T  # noqa: E402

A = R.F
YT = "com.google.android.youtube.tv"
NF = "com.netflix.ninja"
VLC = {"name": "VLC", "pkg": "org.videolan.vlc"}
OTHER = {"name": "Other", "pkg": "org.example.other"}


def one(*tiles):
    return R.one_each(tiles)


class Identity(unittest.TestCase):
    def test_link_and_package_of_the_catalogue(self):
        got = one({"name": "Netflix", "link": "netflix://"}, {"name": "Netflix", "pkg": NF})
        self.assertEqual(got, [{"name": "Netflix", "link": "netflix://", "pkg": NF}])

    def test_music_and_kids_are_not_youtube(self):
        tiles = [{"name": "YouTube", "pkg": p} for p in (YT, YT + "music", YT + "kids")]
        self.assertEqual(one(*tiles), tiles)

    def test_profiles_and_parameters(self):
        tiles = [{"name": "Netflix", "pkg": NF}, {"name": "Kids", "pkg": NF, "link": "netflix://profile?id=1&x=2"},
                 {"name": "Me", "pkg": NF, "link": "netflix://profile?id=1&x=3"}]
        self.assertEqual(one(*tiles), tiles)
        self.assertEqual(one(*tiles, dict(tiles[2])), tiles)

    def test_a_pair_a_tile_confirms(self):
        both = {"name": "A", "pkg": "org.a", "link": "a://x"}
        self.assertEqual(one({"name": "A", "link": "a://x"}, both), [both])
        web = "https://example.org/"                              # two apps open it: it proves neither
        tiles = [{"name": "W", "link": web}, {"name": "A", "pkg": "org.a", "link": web}, {"name": "B", "pkg": "org.b", "link": web}]
        self.assertEqual(one(*tiles), tiles)

    def test_no_guess_by_a_prefix(self):
        tiles = [{"name": "Netflix", "link": "netflix://"}, {"name": "N", "link": "netflix://title/1"},
                 {"name": "N", "pkg": NF + ".beta"}]
        self.assertEqual(one(*tiles), tiles)

    def test_the_tvs_own_ids(self):
        got = one({"name": "Netflix", "link": "netflix://", "pkg": NF}, {"name": "Netflix", "link": SV.tizen_link("3201907018807")})
        self.assertEqual(got, [{"name": "Netflix", "link": SV.tizen_link("3201907018807"), "pkg": NF}])
        got = one({"name": "Netflix", "link": "netflix://"}, {"name": "Netflix", "link": "12"})
        self.assertEqual(got, [{"name": "Netflix", "link": "12", "pkg": NF}])
        self.assertEqual(one(*got, {"name": "Netflix", "pkg": NF}), got)       # and again: nothing changes

    def test_fire_tv_has_its_own_packages(self):
        self.assertEqual({k: v for k, v in ID.SAME_PKG.items()}, {a: g for g, v in R.FIRETV_PKGS.items() for a in v})
        self.assertEqual(len(one({"name": "YouTube", "pkg": YT}, {"name": "YouTube", "pkg": "com.amazon.firetv.youtube"})), 1)

    def test_the_ids_are_those_the_tvs_are_opened_by(self):
        import fling_nettv as NT
        for name, link, pkg in A.TV_APPS:
            word = next((w for w in SV.APP_WORDS if w[1] == name), None)
            want = {i for i in ((word or ("", "", ""))[2], (NT.roku_launch(link, ()) or "")[8:]) if i}
            want |= {p[1]["id"] for p in [NT.webos_launch(link, ())] if p and "id" in p[1]}
            self.assertEqual(set(ID.OWN_IDS[pkg]), want, name)

    def test_own_name_order_and_junk(self):
        mine = {"name": "Кино", "link": "netflix://"}
        self.assertEqual([a["name"] for a in one(VLC, mine, {"name": "Netflix", "pkg": NF})], ["VLC", "Кино"])
        self.assertEqual([a["name"] for a in one({"name": "Netflix", "pkg": NF}, VLC, mine)], ["Кино", "VLC"])
        self.assertEqual(one(None, "x", VLC), [VLC])


class Sources(Base):
    def grid(self, s):
        from PyQt6.QtWidgets import QWidget
        if A.T is None:
            A.T = A.Theme(APP, {})
        self.panel = panel = QWidget()
        panel.place = lambda: None
        return R.AppGrid(s, panel)

    def test_the_tv_lists_an_app_twice(self):
        own = [("YouTube", "837"), ("YouTube", "837"), ("Netflix", "1"), ("Netflix", "2")]
        self.assertEqual(R.fav_apps(fake("roku", own=own)), [{"name": "YouTube", "link": "837"}])   # two Netflixes: neither

    def test_a_longer_name_is_the_usual_app_only_with_a_known_addition(self):
        """Allowed: TV, Smart TV, Android TV, HD, UHD, 4K, App, a country or "Global", also in brackets; Spotify's Roku name."""
        for name in ("Netflix HD", "Netflix (US)", "Netflix - UK", "Netflix TV", "Netflix [4K] App", "Netflix Россия", "Prime Video (Android TV)",
                     "Spotify - Music and Podcasts"):
            self.assertEqual([t["name"] for t in R.auto_tiles("own", [(name, "9")])], [name])
        for name in ("Netflix Games Remote", "Netflix Kids", "Netflixer", "Netflix (Games)", "YouTube Music", "YouTube Kids", "YouTube TV",
                     "Spotify Lite", "Plex Dash", "Plexamp", "Disney+ Hotstar"):
            self.assertEqual(R.auto_tiles("own", [(name, "9")]), [], name)

    def test_adding_what_is_there_without_a_tile_on_the_screen(self):
        s = self.state()
        R.set_fav_apps(s, [VLC])
        g = self.grid(s)
        g.chips = []
        with mock.patch.object(R, "tell") as said:
            g._add(dict(VLC))
        self.assertIn("VLC", said.call_args[0][0])

    def test_adding_what_is_there(self):
        s = self.state()
        full = [{"name": f"A{i}", "pkg": f"org.a{i}"} for i in range(R.MAX_APPS)]
        R.set_fav_apps(s, full)
        g = self.grid(s)
        said = []
        with mock.patch.object(R, "tell", said.append):
            g._add({"name": "Again", "pkg": "org.a7"})
            self.assertEqual((R.fav_apps(s), s.last_error), (full, None))       # full, and still no "no more room"
            self.assertIn("A7", said[0])
            self.assertEqual([c.index for c in g.chips if c._target], [7])
            g._add(VLC)
        self.assertIn("Мест больше нет", s.last_error)
        self.assertEqual((R.fav_apps(s), len(said)), (full, 1))

    def test_a_double_brings_its_package(self):
        s = self.state()
        R.set_fav_apps(s, [VLC, {"name": "Кино", "link": "netflix://"}])
        self.grid(s)._add({"name": "Netflix", "pkg": NF})
        self.assertEqual(R.fav_apps(s), [VLC, {"name": "Кино", "link": "netflix://", "pkg": NF}])

    def read(self, s, listed, path):
        g = self.grid(s)
        s.adb_ok = lambda: True
        asked = []

        def adb(ip, args, timeout=20):
            asked.append(args[-1])
            if args[1:3] == ["pm", "list"]:
                return subprocess.CompletedProcess([], 0, "".join(f"package:{p}\n" for p in listed), "")
            if args[1:3] == ["pm", "path"]:
                return path
            return subprocess.CompletedProcess([], 1, "", "")

        def bg(fn, done=None, own=False):
            try:
                done(fn(), None)
            except Exception as e:
                done(None, e)
        s.bg = bg
        with mock.patch.object(A, "adb_cmd", adb), mock.patch.object(R.TI, "available", lambda: False):
            g._read_tv()
        return asked

    def test_a_list_cut_short_takes_no_tile(self):
        many = [f"org.p{i}" for i in range(20)]
        for path, kept in ((subprocess.CompletedProcess([], 0, "package:/data/app/x\n", ""), True),
                           (subprocess.CompletedProcess([], 1, "", "error: closed"), True),
                           (subprocess.CompletedProcess([], 1, "", ""), False)):
            s = self.state()
            R.set_fav_apps(s, [VLC])
            self.assertIn(VLC["pkg"], self.read(s, many, path))
            self.assertEqual(R.saved_apps(s), [VLC] if kept else [])

    def test_fire_tv_keeps_the_usual_tile(self):
        s = self.state()
        tile = {"name": "YouTube", "pkg": YT}
        R.set_fav_apps(s, [tile])
        self.read(s, ["com.amazon.firetv.youtube"] + [f"org.p{i}" for i in range(20)], subprocess.CompletedProcess([], 1, "", ""))
        self.assertEqual(R.saved_apps(s), [tile])

    def test_a_link_inside_the_app_is_what_opens(self):
        deep = {"name": "Kids", "pkg": NF, "link": "netflix://profile?id=1&x=2"}
        ways = R.adb_launch_args(deep)
        self.assertEqual(ways[0][-3:], ["'netflix://profile?id=1&x=2'", "-p", NF])
        self.assertEqual(ways[1:], R.adb_launch_args({"pkg": NF}))
        self.assertEqual(R.adb_launch_args({"pkg": NF, "link": "netflix://"}), ways[1:])


class Profile(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = os.path.join(d.name, "fling.json")
        p = mock.patch.object(A, "CONF", self.path)
        p.start()
        self.addCleanup(p.stop)

    def test_import_keeps_what_doubles_pushed_out(self):
        self.assertEqual(T._apps([VLC] * R.MAX_APPS + [OTHER]), [VLC, OTHER])

    def test_an_old_profile(self):
        old = {"tv_prefs": {"Hall": {"apps": [VLC, VLC, OTHER], "seen": [NF]}, "Kitchen": {"apps": []}, "x": 1}, "samsung": {"tokens": {"a": "secret"}}}
        conf = json.loads(json.dumps(old))
        self.assertTrue(R.tidy_apps(conf))
        self.assertEqual(conf["tv_prefs"], {"Hall": {"apps": [VLC, OTHER], "seen": [NF]}, "Kitchen": {"apps": []}, "x": 1})
        once = json.dumps(conf)
        self.assertFalse(R.tidy_apps(conf))
        self.assertEqual(json.dumps(conf), once)
        with open(self.path + ".apps-before", encoding="utf-8") as f:
            self.assertNotIn("secret", f.read())                  # a copy that holds no TV's key
        self.assertTrue(R.restore_apps(conf))
        self.assertEqual(conf, old)

    def test_no_copy_no_change(self):
        conf = {"tv_prefs": {"Hall": {"apps": [VLC, VLC]}}}
        with mock.patch.object(R.os, "open", side_effect=PermissionError):
            self.assertFalse(R.tidy_apps(conf))
        self.assertEqual(conf["tv_prefs"]["Hall"]["apps"], [VLC, VLC])

    def test_nothing_to_do_writes_nothing(self):
        self.assertFalse(R.tidy_apps({"tv_prefs": {"Hall": {"apps": [VLC, OTHER]}}}))
        self.assertEqual(os.listdir(os.path.dirname(self.path)), [])


if __name__ == "__main__":
    unittest.main()
