# SPDX-License-Identifier: MIT
"""The panel's quiet offers come one at a time, in the order of fling_offers.ORDER; an answer brings the next one
only when the panel opens again. No real TV.
Run: desktop/tests/run-windows.sh test_offers"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_wifi_debugging as WD  # noqa: E402
import fling_offers as OF  # noqa: E402

F, P, APP, W = WD.F, WD.P, WD.APP, WD.W
setUpModule = WD.setUpModule
SHOTS = os.environ.get("OFFER_SHOTS")


class Offers(WD.Base):
    def setUp(self):
        super().setUp()
        s = self.s
        WA = F.AUI.WA
        for p in (mock.patch.object(WA.TV, "android", lambda s: bool(s.device)), mock.patch.object(F.AG, "apk_path", lambda: "x.apk"),
                  mock.patch.dict(WA._KNOWN, {WD.A_: {"code": 0, "alive": False, "dim": None}}, clear=True),
                  mock.patch.dict(WA._NEXT, {WD.A_: 1e12}, clear=True), mock.patch.object(P, "IS_MAC", False)):
            p.start(); self.addCleanup(p.stop)
        for k in ("tv_helper", "tv_agent", "ext_seen", "ext_no", "hide_tabs", "tour", "compact"):
            s.conf.pop(k, None)
        s.tab, s.suggest, s.last_error, s.bt_setup = None, None, None, False
        s.status = {}
        s.conf["sent_once"] = True                             # the extension is offered to who has sent something
        self.addCleanup(s.conf.pop, "sent_once", None)

    def rows(self):
        """What asks something on the screen now, by the widgets themselves."""
        p = self.panel
        there = {"wireless": p.wifi_ask.box, "agent": p.grid_box.ask, "extension": p.i_ext, "pair": p.r_setup,
                 "suggest": p.suggest_box, "youtube": p.yt_row}
        return [k for k, w in there.items() if w.isVisibleTo(p.casting if k == "extension" else p.body)]

    def settle(self):
        for _ in range(3):
            self.panel.sync(); APP.processEvents()
        return self.rows()

    def test_all_are_due_and_one_stands(self):
        self.s.conf.pop("sent_once")
        self.assertFalse(self.panel.offers.due("extension"))   # nothing was sent from here yet
        self.s.conf["sent_once"] = True
        self.ready(); self.open()
        self.assertEqual(self.settle(), ["wireless"])
        if SHOTS:
            self.panel.setWindowOpacity(1.0)
            self.panel.grab().save(os.path.join(SHOTS, "one-offer.png"))
        self.assertFalse(self.panel.i_tabbox.isVisibleTo(self.panel.body))   # no title over an offer that waits
        self.panel.wifi_ask.line.no.click()
        self.assertEqual(self.settle(), [])                    # answered: the next one waits for the next opening
        self.open()
        self.assertEqual(self.settle(), ["agent"])
        self.panel.grid_box.ask.no.click()
        self.assertEqual(self.settle(), [])
        self.open()
        self.assertEqual(self.settle(), ["extension"])
        self.panel.i_ext_no.click()
        self.assertEqual(self.settle(), [])
        self.open()
        self.assertEqual(self.settle(), [])

    def test_the_guide_goes_first(self):
        self.s.conf.pop("first_run_done", None)
        self.s.conf["tour"] = "pending"
        self.ready(); self.open()
        self.assertEqual(self.settle(), [])
        self.s.conf.pop("tour")
        self.assertEqual(self.settle(), [])
        self.assertEqual(self.say(), {})                       # not asked, so not lost
        self.open()
        self.assertEqual(self.settle(), ["wireless"])

    def test_an_offer_gives_way_to_what_is_needed(self):
        other = {"name": "Bedroom", "ip": WD.B_, "kind": "androidtv"}
        self.ready()
        self.s.suggest = other
        self.open()
        self.assertEqual(self.settle(), ["suggest"])
        self.s.suggest = None
        self.open()
        self.assertEqual(self.settle(), ["wireless"])
        self.s.suggest = other
        self.assertEqual(self.settle(), ["suggest"])
        self.s.suggest = None
        self.assertEqual(self.settle(), [])                    # it doesn't come back in the middle
        self.open()
        self.assertEqual(self.settle(), ["wireless"])

    def test_pairing_stands_alone(self):
        self.s.adb_ok = lambda *a, **k: False
        self.open()
        self.assertEqual(self.settle(), ["pair"])

    def test_a_late_link_shows_one(self):
        self.s.conf["ext_no"] = True
        self.s.adb_ok = lambda *a, **k: False
        self.open(); self.settle()
        self.s.adb_ok = lambda *a, **k: True
        self.ready()
        self.assertEqual(self.settle(), ["agent"])             # as before; the question is for an opening
        self.open()
        self.assertEqual(self.settle(), ["wireless"])

    def test_studio_offers_one_too(self):
        self.ready(); self.panel.offers.opening(wireless=False)
        self.assertEqual(self.settle(), ["agent"])

    def test_the_order_is_in_one_place(self):
        t = self.panel.offers
        for k in OF.ORDER:
            self.assertIsInstance(t.due(k), bool)
        with mock.patch.object(OF, "ORDER", ("extension", "agent", "wireless")):
            self.ready(); self.open()
            self.assertEqual(self.settle(), ["extension"])


if __name__ == "__main__":
    unittest.main()
