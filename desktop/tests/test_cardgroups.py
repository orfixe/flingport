# SPDX-License-Identifier: MIT
"""Which mini apps share a card (fling_cardgroups): places, moving and taking away keep the file's records."""
import os
import sys
import unittest
from types import SimpleNamespace as N

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_cardgroups as G  # noqa: E402


def rec(*names, off=()):
    return [{"module": n if n == "weather" else G.OWN + n, "enabled": n not in off, "config": {}} for n in names]


def names(rs):
    return [r["module"].removeprefix(G.OWN) + ("" if r["enabled"] else "-") for r in rs]


class Table(unittest.TestCase):
    def test_every_module_is_in_one_group_and_no_single_is(self):
        all_ = [m for g in G.GROUPS.values() for m in g.modules]
        self.assertEqual(len(all_), len(set(all_)))
        self.assertFalse(set(all_) & G.GONE)
        for g in G.GROUPS.values():
            self.assertLessEqual(set(g.base), set(g.modules))

    def test_units_and_lead(self):
        rs = rec("Now", "Dim", "Home", "weather", "Sleep", "Keys", off=("Keys",))
        self.assertEqual([(u.removeprefix(G.OWN), len(m)) for u, m in G.units(rs)], [("Now", 1), ("Dim", 2), ("weather", 1)])
        self.assertEqual(G.lead(rs, G.OWN + "Sleep"), G.OWN + "Dim")
        self.assertEqual(G.lead(rs, "night"), G.OWN + "Dim")
        self.assertIsNone(G.lead(rs, "quick"))
        self.assertIsNone(G.lead(rs, G.OWN + "Home"))

    def test_moving_takes_the_whole_card(self):
        rs = rec("Sleep", "Now", "Dim", "weather", "Break", off=("Break",))
        self.assertEqual(names(G.moved(rs, G.OWN + "Dim", None)), ["Now", "weather", "Sleep", "Dim", "Break-"])
        self.assertEqual(names(G.moved(rs, "weather", G.OWN + "Dim")), ["weather", "Sleep", "Now", "Dim", "Break-"])
        self.assertEqual(G.moved(rs, G.OWN + "Dim", G.OWN + "Sleep"), rs)
        self.assertEqual(G.moved(rs, "nothing", None), rs)

    def test_off_and_on_again_as_it_was(self):
        rs = rec("Sleep", "Dim", "Break", "Now", off=("Dim",))
        gone = G.switched(rs, "night", False)
        self.assertEqual(names(gone), ["Sleep-", "Dim-", "Break-", "Now"])
        self.assertEqual(names(G.switched(gone, G.OWN + "Dim", False)), names(gone))
        self.assertEqual(names(G.switched(G.switched(gone, "night", False), "night", True)), ["Sleep", "Dim-", "Break", "Now"])
        self.assertEqual(names(G.switched(rec("Sleep", "Dim", "Break", off=("Sleep", "Dim", "Break")), "night", True)),
                         ["Sleep", "Dim", "Break-"])
        self.assertEqual(names(G.switched(rec("Break", off=("Break",)), "night", True)), ["Break"])
        self.assertEqual(rs, rec("Sleep", "Dim", "Break", "Now", off=("Dim",)))          # the list given is not changed

    def test_mixed_parts_come_back_as_they_were(self):
        """Every mix of three parts, hidden once or twice, written and read in between."""
        import itertools
        import json
        import fling_widgets as W
        for on in itertools.product((True, False), repeat=3):
            if not any(on):
                continue
            rs = [W.clean_record({"module": G.OWN + n, "enabled": e}) for n, e in zip(("Break", "Sleep", "Dim"), on)]
            for times in (1, 2):
                gone = rs
                for _ in range(times):
                    gone = [W.clean_record(r) for r in json.loads(json.dumps(G.switched(gone, "night", False)))]
                self.assertFalse(any(r["enabled"] for r in gone))
                self.assertEqual(G.switched(gone, "night", True), rs, (on, times))

    def test_last_is_after_the_others_though_a_part_of_a_card_is_off_there(self):
        rs = rec("Sleep", "Now", "weather", "Break", off=("Break",))
        self.assertEqual(names(G.moved(rs, G.OWN + "Now", G.OWN + "Break")), ["Sleep", "weather", "Now", "Break-"])

    def test_add(self):
        rs = rec("Now", "Home", "Tools", "weather", off=("Home", "Tools", "weather"))
        self.assertEqual(G.offers(rs, [G.OWN + n for n in ("Now", "Back", "Agent", "Sleep", "Dim", "About", "Climate")]),
                         ["tv", "weather", "night", G.OWN + "Climate"])
        self.assertEqual(G.missing(rs, "tv"), [G.OWN + "Agent"])


class Keys(unittest.TestCase):
    def panel(self, hidden=(), pinned=None, chips=()):
        return N(state=N(device={"ip": "192.0.2.1"}), layout_now={"hidden": hidden}, modes=N(pinned=pinned),
                 grid_box=N(chips=[N(pkg=p) for p in chips]))

    def setUp(self):
        from unittest import mock
        import fling_remote
        import fling_widgettv as TV
        for p in (mock.patch.object(fling_remote, "apps_shown", lambda s: True),
                  mock.patch.object(TV, "app_of", lambda u: {"pkg": "yt"} if "youtube.com" in u else None)):
            p.start()
            self.addCleanup(p.stop)

    KEYS = [{"steps": [{"launch": "https://www.youtube.com/"}]}, {"steps": [{"key": "KEYCODE_MEDIA_PLAY_PAUSE"}]}, {"steps": [{"key": "HOME"}]},
            {"steps": [{"quiet": 10}]}, {"steps": [{"key": "mute"}]}, {"steps": [{"key": "HOME"}, {"key": "OK"}]}, {"steps": [{"key": "SLEEP"}]},
            {"steps": []}, None, {"steps": [{"launch": "https://[x"}]}]

    def test_whatever_page_is_open(self):
        self.assertEqual(G.twice(self.KEYS, G.on_remote(self.panel())), [1, 2, 3, 4])
        self.assertEqual(G.twice(self.KEYS, G.on_remote(self.panel(chips=("yt",)))), [0, 1, 2, 3, 4])

    def test_rows_taken_off(self):
        self.assertEqual(G.twice(self.KEYS, G.on_remote(self.panel(hidden=("modes", "apps", "volume"), chips=("yt",)))), [3, 4])
        self.assertEqual(G.twice(self.KEYS, G.on_remote(self.panel(pinned="dpad"))), [2, 3, 4])
        self.assertEqual(G.twice("junk", {"HOME"}), [])


if __name__ == "__main__":
    unittest.main()
