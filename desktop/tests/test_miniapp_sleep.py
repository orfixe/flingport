# SPDX-License-Identifier: MIT
"""flingport.sleep: the "Sleep timer" mini app and the panel's menu drive one timer.
Run: python -m unittest discover -s desktop/tests"""
import json
import os
import sys
import tempfile
import time
import unittest
import unittest.mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME                                   # never the user's fling.json / TVs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

APP = QApplication.instance() or QApplication([])
import fling_app as A  # noqa: E402
import fling_cardgroups as CG  # noqa: E402
import fling_widgets as W  # noqa: E402
import fling_widgetui as U  # noqa: E402

NAME = "MMM-FlingPortSleep"
TV_A = {"ip": "192.0.2.10", "name": "Living room", "model": "Demo A"}
TV_B = {"ip": "192.0.2.20", "name": "Bedroom", "model": "Demo B"}


def spin(cond, timeout=4.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.005)
    return False


def as_pages(test) -> None:
    """These modules as pages of their own, the way a third-party card and FlingPort for Mac have them: the bridge is the
    same. The cards the app draws itself are test_cardnative's."""
    p = unittest.mock.patch.dict(CG.GROUPS, {k: g._replace(native=False) for k, g in CG.GROUPS.items()})
    p.start()
    test.addCleanup(p.stop)


def setUpModule():
    """The texts looked for here are the Russian ones, whatever this computer speaks."""
    p = unittest.mock.patch.object(A, "LANG", "ru")
    p.start()
    unittest.addModuleCleanup(p.stop)


class FakeApp:
    """fling_widgets.Api's `app` with a timer of its own."""

    def __init__(self):
        self.until, self.fired, self.did = None, False, []

    def sleep(self):
        return {"until": self.until, "fired": self.fired, "ip": "192.0.2.10"}

    def set_sleep(self, minutes):
        self.did.append(minutes)
        self.until, self.fired = (1_000_000.4 + minutes * 60000 if minutes else None), False


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.app = FakeApp()
        self.dir = tempfile.mkdtemp(prefix="fling-test-")

    def api(self, *perms):
        rec = W.clean_record({"module": "A", "permissions": list(perms), "hosts": [], "enabled": True})
        return W.Api(rec, W.Store(os.path.join(self.dir, "a.json")), self.app, lambda: 0.0)

    def call(self, api, method, args=None):
        got = []
        api.call(method, json.dumps(args or {}), lambda v, c: got.append((v, c)))
        self.assertEqual(len(got), 1)
        return got[0]

    def test_sleep_is_a_permission_a_module_may_ask_for(self):
        self.assertIn("sleep", W.PERMISSIONS)
        self.assertIn("sleep", U.PERMISSION_TEXT)
        self.assertIn((U.PERMISSION_TEXT["sleep"], "Turn the TV off on a timer"), U.PHRASES)
        self.assertEqual(W.clean_permissions(["sleep", "state", "root"]), ["state", "sleep"])

    def test_no_call_without_the_permission(self):
        a = self.api(*[p for p in W.PERMISSIONS if p != "sleep"])
        self.assertEqual(self.call(a, "sleep.get"), (None, "denied"))
        self.assertEqual(self.call(a, "sleep.set", {"minutes": 30}), (None, "denied"))
        self.assertEqual(self.call(a, "sleep.set", {"minutes": 0}), (None, "denied"))
        self.assertEqual(self.app.did, [])

    def test_set_then_get_then_cancel(self):
        a = self.api("sleep")
        self.assertEqual(self.call(a, "sleep.get"), ({"until": None, "fired": False}, None))
        want = {"until": round(1_000_000.4 + 30 * 60000), "fired": False}      # whole ms, and nothing but the API's fields
        self.assertEqual(self.call(a, "sleep.set", {"minutes": 30}), (want, None))
        self.assertEqual(self.call(a, "sleep.get"), (want, None))
        self.assertEqual(self.call(a, "sleep.set", {"minutes": 0}), ({"until": None, "fired": False}, None))
        self.assertEqual(self.app.did, [30, 0])

    def test_fired_is_told_and_only_without_a_running_timer(self):
        a = self.api("sleep")
        self.app.fired = True
        self.assertEqual(self.call(a, "sleep.get"), ({"until": None, "fired": True}, None))
        self.app.until = 5.0
        self.assertEqual(self.call(a, "sleep.get"), ({"until": 5, "fired": False}, None))

    def test_wrong_minutes_are_refused(self):
        a = self.api("sleep")
        for bad in ({}, {"minutes": "30"}, {"minutes": -1}, {"minutes": 1.5}, {"minutes": W.MAX_SLEEP + 1},
                    {"minutes": True}, {"minutes": None}, {"minutes": [30]}):
            self.assertEqual(self.call(a, "sleep.set", bad), (None, "bad"), bad)
        self.assertEqual(self.app.did, [])
        self.assertEqual(self.call(a, "sleep.set", {"minutes": W.MAX_SLEEP})[1], None)
        self.assertEqual(self.call(a, "sleep.set", {"minutes": 45.0})[1], None)
        self.assertEqual(self.app.did, [W.MAX_SLEEP, 45])

    def test_a_refusal_of_the_app_reaches_the_page(self):
        a = self.api("sleep")
        self.app.set_sleep = unittest.mock.Mock(side_effect=W.ApiError("unavailable"))
        self.assertEqual(self.call(a, "sleep.set", {"minutes": 30}), (None, "unavailable"))

    def test_the_same_timer_is_not_news(self):
        was = {"until": 1_000_000, "fired": False}
        self.assertTrue(W.sleep_moved(None, was))
        self.assertFalse(W.sleep_moved(was, {"until": 1_000_900, "fired": False}))     # two clocks, one timer
        self.assertTrue(W.sleep_moved(was, {"until": 1_060_000, "fired": False}))
        self.assertTrue(W.sleep_moved(was, {"until": None, "fired": False}))
        self.assertTrue(W.sleep_moved({"until": None, "fired": False}, {"until": None, "fired": True}))
        self.assertFalse(W.sleep_moved({"until": None, "fired": False}, {"until": None, "fired": False}))


class FakeView(QWidget):
    def __init__(self, page):
        super().__init__()
        self.page, self.js = page, []

    def start(self):
        pass

    def stop(self):
        pass

    def run(self, js, done=None):
        self.js.append(js)


class FakeEngine(U.Engine):
    def problem(self):
        return None

    def make_view(self, page):
        return FakeView(page)

    def idle(self):
        pass


class OneTimer(unittest.TestCase):
    """The real card (its files and permissions as they ship), the real bridge and the panel's own timer."""

    def setUp(self):
        self.told = []
        for target, name, value in ((A.State, "refresh", lambda *a, **k: None), (A.State, "scan", lambda *a, **k: None),
                                    (A.State, "tv_paired", True),      # else it can't be turned off, and the card isn't there
                                    (A.P, "notify", lambda msg, *a, **k: self.told.append(msg))):
            p = unittest.mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        A.T = A.Theme(APP, A.load_conf())
        self.state = A.State()
        self.state.device = dict(TV_A)
        self.rx = A.R.controller(self.state)
        self.off = []
        self.rx.tv_off = lambda sure=False: (self.off.append(self.state.ip), self.rx.off_went(self.state.ip)) and True
        self.addCleanup(self.rx.set_sleep, None, True)
        self.lib = W.Library(tempfile.mkdtemp(prefix="fling-test-"))
        as_pages(self)
        self.cards = U.Cards(self.state, None, self.lib, FakeEngine(self.lib))
        self.addCleanup(self.drop)
        self.n = 0

    def drop(self):
        U.ALL.remove(self.cards)
        self.cards.close_all()
        self.cards.deleteLater()

    def card(self, permissions=None):
        path = next(p for p in W.bundled() if os.path.basename(p) == NAME)
        pkg = W.Package(W.read_package(path))
        self.assertEqual(pkg.permissions, ["state", "sleep"])
        self.lib.install(pkg, pkg.permissions if permissions is None else permissions, [], W.bundled_start(path, "en"))
        self.cards.show()
        return self.cards.cards[NAME]

    def ask(self, card, method, args=None):
        """What the page gets back: (value, code)."""
        self.n += 1
        card.message(json.dumps([self.n, method, json.dumps(args or {})]))
        mark = f"__flingportReply({self.n},"
        js = [j for j in card.view.js if mark in j]
        self.assertEqual(len(js), 1, method)
        value, code = json.loads("[" + js[0].split(mark, 1)[1].rsplit(")", 1)[0] + "]")
        return json.loads(value), code

    def events(self, card):
        out = []
        for j in card.view.js:
            if '__flingportEvent("sleep",' in j:
                out.append(json.loads(json.loads(j.split('__flingportEvent("sleep",', 1)[1].rsplit(")", 1)[0])))
        return out

    def minutes(self, until):
        return (until / 1000 - time.time()) / 60

    def test_without_the_permission_the_timer_is_out_of_reach(self):
        c = self.card(permissions=["state"])
        self.assertEqual(self.ask(c, "sleep.get"), (None, "denied"))
        self.assertEqual(self.ask(c, "sleep.set", {"minutes": 30}), (None, "denied"))
        self.assertIsNone(self.rx.sleep_left)
        self.rx.set_sleep(30)
        spin(lambda: False, 0.4)
        self.assertEqual(self.events(c), [])                  # nor is it told about the menu's timer

    def test_the_card_sets_gets_and_cancels_the_panels_timer(self):
        c = self.card()
        self.assertEqual(self.ask(c, "sleep.get"), ({"until": None, "fired": False}, None))
        got, code = self.ask(c, "sleep.set", {"minutes": 45})
        self.assertIsNone(code)
        self.assertAlmostEqual(self.minutes(got["until"]), 45, delta=0.1)
        self.assertAlmostEqual(self.rx.sleep_left, 45 * 60, delta=5)          # the timer of the menu, not one of the card
        self.assertEqual(self.rx.sleep_ip, TV_A["ip"])
        again, _ = self.ask(c, "sleep.get")
        self.assertAlmostEqual(again["until"], got["until"], delta=1000)
        self.assertEqual(self.told, [])                       # the card says it itself: no toast
        self.assertEqual(self.ask(c, "sleep.set", {"minutes": 0}), ({"until": None, "fired": False}, None))
        self.assertIsNone(self.rx.sleep_left)

    def test_a_timer_set_in_the_menu_shows_on_the_card_and_the_other_way(self):
        c = self.card()
        self.assertTrue(spin(lambda: self.events(c)))
        self.assertEqual(self.events(c)[-1], {"until": None, "fired": False})
        self.rx.set_sleep(30)                                 # the menu: "Sleep timer ›" → 30 min
        self.assertTrue(spin(lambda: self.events(c)[-1]["until"] is not None))
        self.assertAlmostEqual(self.minutes(self.events(c)[-1]["until"]), 30, delta=0.1)
        got, _ = self.ask(c, "sleep.get")
        self.assertAlmostEqual(self.minutes(got["until"]), 30, delta=0.1)
        n = len(self.events(c))
        self.state.changed.emit()                             # something else changed: the same timer is not told again
        spin(lambda: False, 0.4)
        self.assertEqual(len(self.events(c)), n)
        # the card changes it: the panel's row under the remote shows the new time
        self.ask(c, "sleep.set", {"minutes": 60})
        row = A.R.SleepRow(self.state)
        row.sync()
        self.assertFalse(row.isHidden())
        self.assertIn("60", row.text.text())
        self.assertTrue(spin(lambda: self.minutes(self.events(c)[-1]["until"]) > 59))
        # "Cancel" on that row: the card is told
        self.rx.set_sleep(None)
        self.assertTrue(spin(lambda: self.events(c)[-1] == {"until": None, "fired": False}))
        row.sync()
        self.assertTrue(row.isHidden())

    def test_when_the_time_comes_the_tv_goes_off_and_the_card_is_told(self):
        c = self.card()
        self.ask(c, "sleep.set", {"minutes": 1})
        self.rx.sleep_at = time.monotonic() - 1               # a minute later
        self.rx._sleep_tick()
        self.assertEqual(self.off, [TV_A["ip"]])
        self.assertTrue(spin(lambda: self.events(c) and self.events(c)[-1] == {"until": None, "fired": True}))
        self.assertEqual(self.ask(c, "sleep.get"), ({"until": None, "fired": True}, None))
        self.ask(c, "sleep.set", {"minutes": 15})             # a new timer: the old news is gone
        self.assertFalse(self.ask(c, "sleep.get")[0]["fired"])

    def test_the_timer_turns_off_no_other_tv(self):
        """Another TV became the chosen one and nobody has said "changed" yet; and one chosen in the usual way."""
        self.rx.set_sleep(1, quiet=True)
        self.rx.sleep_at = time.monotonic() - 1
        self.state.device = dict(TV_B)
        self.rx._sleep_tick()
        self.assertEqual((self.off, self.rx.sleep_left), ([], None))
        self.assertTrue(any("отменён" in str(m) for m in self.told))
        self.rx.set_sleep(1, quiet=True)
        self.state.select_device(dict(TV_A))
        self.assertTrue(spin(lambda: self.rx.sleep_left is None))
        self.assertEqual(self.off, [])

    def test_a_tv_that_did_not_turn_off_is_not_called_off(self):
        c = self.card()
        for sent in (False, True):                            # it can't; and it can, but the TV never took it
            self.rx.tv_off = lambda sure=False: sent
            self.ask(c, "sleep.set", {"minutes": 1})
            self.rx.sleep_at = time.monotonic() - 1
            self.rx._sleep_tick()
            self.assertEqual(self.ask(c, "sleep.get"), ({"until": None, "fired": False}, None))

    def test_turned_on_again_or_another_tv_it_is_no_longer_off_by_the_timer(self):
        c = self.card()
        link = c.api.app
        self.rx.set_sleep(1, quiet=True)
        self.rx.sleep_at = time.monotonic() - 1
        self.rx._sleep_tick()
        self.assertTrue(link.sleep()["fired"])
        self.state.device = dict(TV_B)
        self.assertFalse(link.sleep()["fired"])               # that was the other TV
        self.state.device = dict(TV_A)
        self.assertTrue(link.sleep()["fired"])
        with unittest.mock.patch.object(self.rx, "wake_box", lambda: True), \
                unittest.mock.patch.object(self.state.atv, "set_power", lambda *a: None):
            self.rx.tv_on()
        self.assertFalse(link.sleep()["fired"])

    def test_no_tv_no_timer(self):
        c = self.card()
        self.state.device = None
        self.assertEqual(self.ask(c, "sleep.set", {"minutes": 30}), (None, "unavailable"))
        self.assertIsNone(self.rx.sleep_left)
        self.assertEqual(self.ask(c, "sleep.set", {"minutes": 0})[1], None)   # cancelling needs none


if __name__ == "__main__":
    unittest.main()
