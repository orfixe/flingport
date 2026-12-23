# SPDX-License-Identifier: MIT
"""The settings file: nothing secret in it, nothing foreign out of it, a copy before every import
and the way back. No TV and no network.
Run: python -m unittest discover -s desktop/tests"""
import hashlib
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import TV_A, Base  # noqa: E402

import fling_app as A  # noqa: E402
import fling_settings as S  # noqa: E402
import fling_transfer as TF  # noqa: E402

SECRET = "SECRET-VALUE"
SCENE = {"name": "Movie night", "tv": "Living room", "tv_ref": {"name": "Living room", "ip": "192.0.2.10"},
         "at": "21:00", "steps": [{"do": "wake"}, {"do": "app", "name": "YouTube", "pkg": "com.google.android.youtube.tv"},
                                  {"do": "volume", "pct": 20}, {"do": "wait", "s": 5}]}
KITCHEN = {"ip": "192.0.2.50", "name": "Kitchen", "model": "Demo C", "manual": True}
FULL = {
    "theme": "nord", "accent": "#112233", "layout": {"preset": None, "keys": "l"}, "compact": True, "motion": "off",
    "scenes": [SCENE], "manual": [KITCHEN], "tv_group": [{"name": "Kitchen", "ip": "192.0.2.50"}],
    "tv_prefs": {"Living room": {"apps": [{"name": "YouTube", "pkg": "com.google.android.youtube.tv"}], "audio_tv": SECRET}},
    # what must stay here
    "samsung": {"tokens": {"192.0.2.10": SECRET}, "webos_keys": {"x": SECRET}}, "bravia_psk": {"x": SECRET},
    "climate": {"token": SECRET}, "yt_lounge_token": SECRET, "something_new": SECRET}


def sealed(data, v=TF.VERSION, **more):
    return json.dumps({"format": TF.FORMAT, "v": v, "data": data, "sum": hashlib.sha256(TF._canon(data)).hexdigest(),
                       **more}).encode()


class Transfer(Base):
    def file(self):
        devices = [dict(TV_A, token=SECRET), dict(KITCHEN), {"ip": "192.0.2.9", "name": "Cast", "kind": "miracast"}]
        return TF.pack(FULL, devices)

    def test_nothing_secret_goes_out(self):
        raw = self.file()
        self.assertNotIn(SECRET.encode(), raw)
        data = json.loads(raw)["data"]
        self.assertEqual(set(data), {"look", "panel", "scenes", "apps", "tvs", "group"})
        self.assertEqual([d["name"] for d in data["tvs"]], ["Living room", "Kitchen"])
        self.assertNotIn("at", data["scenes"][0])
        self.assertEqual(TF.unpack(raw), (data, []))

    def test_there_and_back(self):
        s = self.state(scenes=[{"name": "Mine", "steps": [{"do": "off"}]}], accent="red", samsung={"tokens": {"a": "b"}})
        before = json.loads(json.dumps(s.conf))
        data, _ = TF.unpack(self.file())
        change = TF.plan(s.conf, s.devices, data)
        self.assertEqual([d["name"] for d in change["tvs"]], ["Kitchen"])
        TF.apply(A, s, change)
        c = A.load_conf()
        self.assertEqual(c, s.conf)
        self.assertEqual((c["accent"], c["compact"], c["layout"]["keys"]), ("#112233", True, "l"))
        self.assertEqual([x["name"] for x in c["scenes"]], ["Mine", "Movie night"])
        self.assertEqual(c["samsung"], {"tokens": {"a": "b"}})
        self.assertEqual(c["device"], before["device"])
        self.assertIn("192.0.2.50", [d["ip"] for d in s.devices])
        self.assertEqual(TF.plan(s.conf, s.devices, data), {})                  # a second import has nothing to do
        s.conf["samsung"]["tokens"]["new"] = "kept"
        TF.undo(A, s)
        self.assertEqual(s.conf.pop("samsung"), {"tokens": {"a": "b", "new": "kept"}})
        before.pop("samsung")
        for k in ("accent", "scenes", "devices", "device"):
            self.assertEqual(s.conf[k], before[k], k)
        for k in ("compact", "layout", "tv_group", TF.UNDO):
            self.assertNotIn(k, s.conf)
        self.assertEqual(s.conf.get("manual"), [])
        self.assertNotIn("192.0.2.50", [d["ip"] for d in s.devices])
        self.assertIsNone(TF.undo_file(A, s.conf))

    def test_a_replaced_scene_keeps_the_hour_set_here(self):
        s = self.state(scenes=[{"name": "movie NIGHT", "at": "19:30", "steps": [{"do": "off"}]}])
        TF.apply(A, s, TF.plan(s.conf, s.devices, TF.unpack(self.file())[0]))
        self.assertEqual([(x["name"], x["at"], len(x["steps"])) for x in s.conf["scenes"]], [("Movie night", "19:30", 4)])

    def test_damaged_newer_and_foreign_files(self):
        raw = self.file()
        for bad, code in ((raw[:-40], "damaged"), (raw.replace(b"Movie", b"Mavie"), "damaged"), (b"", "damaged"),
                          (b"\x89PNG", "damaged"), (b"[1]", "damaged"), (b"[" * 5000, "damaged"),
                          (b" " * (TF.MAX_FILE + 1), "damaged"), (sealed([1]), "damaged"),
                          (sealed({}, v="1"), "damaged"), (sealed({"new": 1}, v=TF.VERSION + 1), "version")):
            with self.subTest(bad[:20]), self.assertRaises(TF.Bad) as e:
                TF.unpack(bad)
            self.assertEqual(e.exception.code, code)

    def test_a_file_made_by_somebody_else(self):
        """Well-formed and sealed, with things FlingPort would not write."""
        ok = {"name": "Good", "steps": [{"do": "off"}]}
        data, left = TF.unpack(sealed({
            "look": {"theme": ["x"], "accent": "#zzzzzz", "amoled": "yes"}, "panel": {"layout": 5, "remote_pad": "../x"},
            "scenes": [ok, {"name": "Power", "steps": [{"do": "key", "key": "power"}]},
                       {"name": "File", "steps": [{"do": "cast", "url": "file:///etc/passwd"}]},
                       {"name": "Shell", "steps": [{"do": "app", "pkg": "a; reboot"}]}, 7,
                       {"name": "Tomorrow", "steps": [{"do": "teleport"}]}],
            "apps": {"Living room": [{"pkg": "$(x)"}, {"name": "K", "pkg": "org.xbmc.kodi", "extra": 1}], "x": 5},
            "tvs": [{"ip": "8.8.8.8", "name": "Far"}, {"ip": "127.0.0.1", "name": "Me"}, {"ip": "192.0.2.60"},
                    {"ip": "192.0.2.61", "name": "Near", "kind": "dlna", "location": "http://8.8.8.8/x", "port": 99999, "psk": 1}],
            "group": "x", "samsung": {"tokens": 1}, "device": {"ip": "192.0.2.1"}}))
        self.assertEqual(data["scenes"], [ok])
        self.assertEqual(left, ["Power", "File", "Shell", "?", "Tomorrow"])
        self.assertEqual(data["apps"], {"Living room": [{"name": "K", "pkg": "org.xbmc.kodi"}]})
        self.assertEqual(data["tvs"], [{"name": "Near", "ip": "192.0.2.61", "kind": "dlna"}])
        self.assertEqual(set(data), {"look", "panel", "scenes", "apps", "tvs", "group"})
        self.assertFalse(any(data["look"].values()) or any(data["panel"].values()))

    def test_no_copy_no_import(self):
        s = self.state()
        change, before = TF.plan(s.conf, s.devices, TF.unpack(self.file())[0]), json.dumps(s.conf)
        with mock.patch.object(TF, "_copy", side_effect=PermissionError("denied")), self.assertRaises(OSError):
            TF.apply(A, s, change)
        self.assertEqual(json.dumps(s.conf), before)
        with mock.patch.object(A, "save_conf", lambda c: None), self.assertRaises(OSError):
            TF.apply(A, s, change)                                               # not written: not half-changed either
        self.assertEqual(json.dumps(s.conf), before)
        self.assertEqual(len(s.devices), 2)

    def test_only_the_last_copies_stay(self):
        s = self.state()
        for _ in range(6):
            TF._copy(A, s.conf)
        self.assertEqual(len(TF._copies(A.CONF)), TF.KEEP_COPIES)

    def test_the_card(self):
        s = self.state()
        A.T = A.Theme(A.QApplication.instance(), {})
        S.F = A
        win = mock.Mock(state=s)
        card = TF.Card.__new__(TF.Card)
        with mock.patch.object(TF.Card, "agree", lambda self, *a: self.asked.append(a) or self.yes):
            real = A.QWidget()
            self.addCleanup(real.deleteLater)
            real.state, real._restart_into = s, win._restart_into
            card.__init__(real, S)
            card.asked, card.yes = [], False
            path = os.path.join(self.data, "x" + TF.EXT)
            with open(path, "wb") as f:
                f.write(self.file())
            before = json.dumps(s.conf)
            card.read(path)
            self.assertEqual(json.dumps(s.conf), before)                          # "Cancel"
            rows = "\n".join(card.asked[0][1])
            for word in ("Movie night", "Kitchen", "Living room", "Время запуска"):
                self.assertIn(word, rows)
            card.yes = True
            card.read(path)
            win._restart_into.assert_called_once_with("general")
            card.read(path)
            self.assertIn("нет ничего нового", card.said.text())
            card.read(path + "x")
            self.assertIn("Не удалось прочитать", card.said.text())
            card.write(path)
            with open(path, "rb") as f:
                raw = f.read()
            self.assertEqual(TF.unpack(raw)[0]["scenes"][0]["name"], "Movie night")


if __name__ == "__main__":
    unittest.main()
