# SPDX-License-Identifier: MIT
"""The cards "Sleep and screen" and "TV", drawn by the app: one card over the unchanged records, the same bridge as the
modules' pages, and a keyboard that needs no page. The TV here is a stand-in."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_mini as MINI  # noqa: E402
import test_miniapp_dim as DIMS  # noqa: E402
import test_motion as M  # noqa: E402
from PyQt6.QtCore import QEvent, QObject  # noqa: E402
from PyQt6.QtGui import QFont, QFontDatabase, QFontMetricsF  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

from PyQt6.QtWidgets import QVBoxLayout, QWidget  # noqa: E402

import fling_access as ACC  # noqa: E402
import fling_cardgroups as CG  # noqa: E402
import fling_cardnative as CN  # noqa: E402
import fling_widgetagent as WA  # noqa: E402
import fling_widgets as W  # noqa: E402
import fling_widgettv as TV  # noqa: E402
import fling_widgetui as U  # noqa: E402

F, APP = M.F, M.APP
SLEEP, DIM, BREAK, AGENT, TOOLS = CN.SLEEP, CN.DIM, CN.BREAK, CN.AGENT, CN.TOOLS
NOW, KEYS, FAV, ABOUT = ("MMM-FlingPort" + n for n in ("Now", "Keys", "Favorites", "About"))
TAB, ENTER, SPACE, ESC = 0x09, 0x0D, 0x20, 0x1B
G = 1 << 30
OK = {"state": "ok", "code": 9, "problems": [], "dim": 0, "dims": True, "busy": "", "online": True,
      "facts": {"ramFree": G, "ramTotal": 2 * G, "diskFree": 3 * G, "diskTotal": 8 * G, "temp": 50, "rssi": -60}}
A_TV, B_TV = ({"ip": f"192.0.2.{n}", "name": name, "model": "Demo TV", "id": name} for n, name in ((31, "Bedroom"), (32, "Kitchen")))


class No(Exception):
    def __init__(self, code):
        self.code = code


class PageOnly(U.Engine):
    """Fails the test when a page is asked for."""
    def problem(self):
        return ("no web view here", "", lambda: None)


class Cards(unittest.TestCase):
    on = (SLEEP,)

    def setUp(self):
        self.agent, self.dimmed, self.ran, self.tooled = dict(OK), [], [], []
        self.answers = []                                       # done() of the presses the TV hasn't answered
        S = F.State
        for p in (*(mock.patch.object(S, n, lambda *a, **k: None) for n in ("refresh", "scan", "check_online")),
                  mock.patch.object(S, "tv_paired", True), mock.patch.object(S, "adb_ok", lambda s: True),
                  mock.patch.object(S, "tv_status", lambda s, d: self.there),
                  mock.patch.object(TV, "helper_there", lambda s: self.agent["dims"]),
                  mock.patch.object(WA, "info", lambda s: self.agent), mock.patch.object(WA, "allowed", lambda d: ["clean", "install", "connect"]),
                  mock.patch.object(WA, "dim", lambda s, n, done: (self.dimmed.append((s.ip, n)), self.answers.append(done))),
                  mock.patch.object(WA, "run", lambda s, a, p, done: (self.ran.append(a), self.answers.append(done))),
                  mock.patch.object(TV, "tools", lambda s: ["screenshot", "input", "settings", "optimize", "reboot"]),
                  mock.patch.object(TV, "run_tool", lambda s, a, p, done: (self.tooled.append((s.ip, a)), self.answers.append(done)))):
            p.start()
            self.addCleanup(p.stop)
        self.there = True
        F.T = F.Theme(APP, F.load_conf())
        self.state = F.State()
        self.state.device = dict(A_TV)
        self.state.conf = {}
        self.rx = F.R.controller(self.state)
        self.rx.tv_off = lambda sure=False: True
        self.addCleanup(self.rx.set_sleep, None, True)
        self.lib = W.Library(tempfile.mkdtemp(prefix="fling-test-"))
        for n in self.on:
            self.add(n)
        self.cards = U.Cards(self.state, None, self.lib, PageOnly(self.lib))
        self.addCleanup(self.drop)
        self.cards.resize(296, 500)
        self.cards.show()
        self.cards.push()

    def drop(self):
        U.ALL.remove(self.cards)
        self.cards.close_all()
        self.cards.deleteLater()

    def add(self, name):
        path = next(p for p in W.bundled() if os.path.basename(p) == name)
        pkg = W.Package(W.read_package(path))
        self.lib.install(pkg, pkg.permissions, pkg.hosts, W.bundled_start(path, "en"))

    def part(self, name):
        return self.cards.cards[name]

    def other(self):
        self.state.device = dict(B_TV)
        self.cards.push()


class Night(Cards):
    def test_one_card_with_dimming_though_there_is_no_record_of_it(self):
        self.assertEqual(list(self.cards.units), [SLEEP])
        self.assertEqual(self.cards.units[SLEEP].title.text(), U.unit_title("night"))
        self.assertTrue(self.part(DIM).isVisible())
        self.assertIsNone(self.lib.get(DIM))                     # what 1.0.0 reads is as it was
        self.agent = {**OK, "dims": False}
        self.cards.push()
        self.assertFalse(self.part(DIM).isVisible())
        self.assertTrue(self.part(SLEEP).isVisible())

    def test_a_dimming_the_person_turned_off_stays_off(self):
        self.add(DIM)
        self.lib.update(DIM, enabled=False)
        self.assertNotIn(DIM, self.cards.cards)
        self.lib.update(DIM, enabled=True)
        self.assertIs(self.part(DIM).record, self.lib.get(DIM))

    def test_the_timer_is_the_panels_one(self):
        c = self.part(SLEEP)
        c.pick.keys[30].click()
        self.assertAlmostEqual(self.rx.sleep_left / 60, 30, delta=.1)
        self.assertTrue(c.run.isVisible())
        self.assertFalse(c.pick.isVisible())
        c.stop_.click()
        self.assertIsNone(self.rx.sleep_left)
        self.assertTrue(c.pick.isVisible())
        self.rx.set_sleep(45, quiet=True)                        # set in the menu
        self.cards.push()
        self.assertTrue(c.run.isVisible())

    def test_a_length_of_ones_own_is_kept(self):
        c = self.part(SLEEP)
        c.pick.own.click()
        self.assertTrue(c.pick.more.isVisible())
        c.pick.steps[5].click(); c.pick.steps[-1].click()
        c.pick.start.click()
        self.assertAlmostEqual(self.rx.sleep_left / 60, 49, delta=.1)
        self.assertEqual(W.Store(self.lib.store_file(SLEEP)).get("minutes"), 49)
        for _ in range(60):
            c.pick.nudge(5)
        self.assertEqual(c.pick.minutes, 240)

    def test_no_tv_no_timer(self):
        c = self.part(SLEEP)
        self.there = False
        self.cards.push()
        self.assertFalse(c.pick.keys[15].isEnabled())
        self.assertEqual(c.says.text(), c.t("AWAY"))

    def test_the_level_is_shown_when_the_tv_has_answered(self):
        c = self.part(DIM)
        c.keys[40].click()
        self.assertEqual(self.dimmed, [(A_TV["ip"], 40)])
        self.assertTrue(c.keys[40].asked)
        self.assertFalse(c.keys[40].property("chosen"))
        c.keys[60].click()                                       # one at a time
        self.assertEqual(len(self.dimmed), 1)
        self.agent = {**OK, "dim": 40}
        self.answers.pop()(None)
        self.assertTrue(c.keys[40].property("chosen"))
        self.assertFalse(c.keys[40].asked)
        self.assertIn("40", c.keys[40].accessibleDescription())      # not by the colour alone
        self.agent = {**OK, "dim": None}                             # the TV hasn't said: no key is lit
        self.cards.push()
        self.assertFalse(any(k.property("chosen") or k.accessibleDescription() for k in c.keys.values()))

    def test_every_refusal_has_its_word_and_no_way_offers_the_way(self):
        c = self.part(DIM)
        for code, word in (("overlay", "OVERLAY"), ("noway", "NO_WAY"), ("failed", "FAILED")):
            c.api.tool_calls = W.Rate(99, lambda: 0.0)
            c.keys[20].click()
            self.answers.pop()(No(code))
            self.assertEqual(c.says.text(), c.t(word), code)
            self.assertEqual(c.way.isVisible(), code == "noway")
        c.keys[20].click()
        self.answers.pop()(No("noway"))
        c.way.click()
        self.assertEqual(self.ran, ["connect"])

    def test_an_answer_about_another_tv_is_not_shown(self):
        c = self.part(DIM)
        c.keys[80].click()
        late = self.answers.pop()
        self.other()
        self.assertEqual(c.says.text(), c.t("SWITCHED"))
        late(None)
        self.assertFalse(c.keys[80].property("chosen"))
        self.assertIsNone(c.asked)
        self.assertEqual(self.dimmed, [(A_TV["ip"], 80)])

    def test_folded_it_is_a_heading(self):
        g = self.cards.units[SLEEP]
        self.part(SLEEP).set(30)
        g.fold()
        self.assertFalse(g.body.isVisible())
        self.assertFalse(self.part(SLEEP).clock.isActive())
        self.assertEqual(self.state.conf["widgets_min"], [SLEEP])
        g.fold()
        self.assertTrue(self.part(SLEEP).isVisible())
        self.assertTrue(self.part(SLEEP).clock.isActive())

    def test_closed_nothing_ticks(self):
        self.part(SLEEP).set(30)
        self.assertTrue(self.part(SLEEP).clock.isActive())
        self.cards.hide()
        self.assertFalse(self.part(SLEEP).clock.isActive())

    def test_the_clock_wakes_once_for_each_second_it_shows(self):
        """A minute of the countdown on a clock of the test's own, moved by the waits the card's timer asks for: nothing is
        waited for here, and a busy machine counts the same."""
        c = self.part(SLEEP)
        c.set(30)
        asked = []

        class Ear(QObject):
            def eventFilter(self, o, e):
                if e.type() == QEvent.Type.LayoutRequest:
                    asked.append(o)
                return False
        ear = Ear()
        c.installEventFilter(ear)
        self.addCleanup(c.removeEventFilter, ear)
        # digits of one width, and a font whose digits differ (GitHub's machine had no others: a layout each second)
        uneven = next((QFont(f) for f in QFontDatabase.families()
                       if len({QFontMetricsF(QFont(f)).horizontalAdvance(d) for d in "0123456789"}) > 1), None)
        for late, font in ((0.0, None), (0.12, None), (0.0, uneven)):       # a timer of the system comes on time, or after it
            if font is not None:
                font.setPixelSize(22)
                c.run.face.setFont(font)
            start = time.monotonic() + 0.37                      # the card is opened in the middle of a second
            now, faces = [start], []
            with mock.patch.object(time, "monotonic", lambda: now[0]):
                c.draw()                                         # what a change of the state does
                self.assertEqual(c.run.face.minimumSize(), c.run.face.maximumSize(), (late, font))     # its own: a text asks no layout
                APP.sendPostedEvents(None, QEvent.Type.LayoutRequest.value)
                del asked[:]
                while True:
                    self.assertGreater(c.clock.interval(), 0)
                    now[0] += c.clock.interval() / 1000 + late
                    if now[0] - start >= 60:
                        break
                    c.tick()
                    faces.append(c.run.face.text())
                    APP.sendPostedEvents(None, QEvent.Type.LayoutRequest.value)
            self.assertEqual(len(faces) - len(set(faces)), 0, late)      # never woken to show the second that is there
            self.assertEqual(len(faces), 60, late)                       # and every second of the minute was shown
            # a new second is painted, the card around it is not laid out again (a digit wider than all before may ask)
            self.assertLess(len(asked), 10, late)


class Rest(Cards):
    on = (SLEEP, BREAK)

    def test_the_break_is_kept_as_the_page_keeps_it(self):
        c, g = self.part(BREAK), self.cards.units[SLEEP]
        self.assertIs(c.parent(), g.body)
        c.pick.keys[10].click()
        kept = W.Store(self.lib.store_file(BREAK)).get("break")
        self.assertEqual((kept["phase"], kept["durationMs"], kept["remainingMs"]), ("running", 600000, None))
        self.assertAlmostEqual(kept["endsAt"] / 1000 - time.time(), 600, delta=2)
        c.hold.click()
        kept = W.Store(self.lib.store_file(BREAK)).get("break")
        self.assertEqual((kept["phase"], kept["endsAt"]), ("paused", None))
        self.assertAlmostEqual(kept["remainingMs"], 600000, delta=2000)
        c.hold.click()
        c.end.click()
        self.assertEqual(c.saved()["phase"], "idle")
        self.assertTrue(c.pick.isVisible())
        self.assertEqual((self.dimmed, self.tooled, self.rx.sleep_left), ([], [], None))       # nothing for the TV

    def test_the_end_is_said_once_by_the_card_or_by_a_notice(self):
        c = self.part(BREAK)
        with mock.patch.object(F, "notify_send") as say:
            c.keep("running", 20, 60000)
            time.sleep(.05)
            c.tick()
            self.assertEqual(c.says.text(), c.t("DONE"))
            say.assert_not_called()
            c.go(5)
            self.cards.hide()
            c.api.store.set("break", {"phase": "running", "durationMs": 60000, "endsAt": time.time() * 1000 - 50, "remainingMs": None})
            self.cards.break_notice.arm()
            say.assert_called_once()


class Tv(Cards):
    on = (AGENT, TOOLS)

    def test_how_the_tv_is_and_what_can_be_done(self):
        a, t = self.part(AGENT), self.part(TOOLS)
        self.assertEqual(list(self.cards.units), [AGENT])
        self.assertIn(a.t("OK"), a.state.text())
        self.assertEqual([f.name.text() for f in a.facts], [a.t(k) for k in ("MEMORY", "STORAGE", "TEMP", "WIFI")])
        self.assertEqual([k for k, b in t.keys.items() if b.isVisible()], ["screenshot", "settings", "clean", "optimize", "reboot"])
        self.assertNotIn("input", t.keys)                        # the remote has the source
        self.assertNotEqual(t.keys["reboot"].icon_name, "power")

    def test_a_number_the_tv_did_not_give_is_not_there(self):
        self.agent = {**OK, "facts": {"temp": 50}}
        self.cards.push()
        self.assertEqual([f.isVisible() for f in self.part(AGENT).facts], [True, False, False, False])

    def test_a_restart_is_asked_about_by_name(self):
        t = self.part(TOOLS)
        t.keys["reboot"].click()
        self.assertEqual(self.tooled, [])
        self.assertIn("Bedroom", t.ask_.text())
        t.no.click()
        self.assertFalse(t.sure.isVisible())
        t.keys["reboot"].click()
        t.yes.click()
        self.assertEqual(self.tooled, [(A_TV["ip"], "reboot")])
        self.answers.pop()(None)
        self.assertEqual(t.says.text(), t.t("REBOOTING"))

    def test_a_question_about_one_tv_is_gone_with_another(self):
        t = self.part(TOOLS)
        t.keys["reboot"].click()
        self.other()
        self.assertFalse(t.sure.isVisible())
        self.assertEqual(self.tooled, [])

    def test_a_refusal_and_a_late_answer(self):
        t = self.part(TOOLS)
        t.keys["screenshot"].click()
        self.answers.pop()(No("failed"))
        self.assertEqual(t.says.text(), t.t("FAILED"))
        t.keys["screenshot"].click()
        late = self.answers.pop()
        self.other()
        late(None)
        self.assertEqual(t.says.text(), t.t("SWITCHED"))

    def test_cleaning_goes_through_the_helpers_own_bridge(self):
        t = self.part(TOOLS)
        self.assertNotIn("agent", t.record["permissions"])
        t.keys["clean"].click()
        self.assertEqual(self.ran, ["clean"])
        self.assertFalse(t.keys["reboot"].isEnabled())           # one thing at a time
        self.answers.pop()(None, {"ram": 200 << 20, "disk": 0})
        self.assertIn("200", t.says.text())
        self.assertTrue(t.keys["reboot"].isEnabled())

    def test_without_the_helper_the_card_offers_it(self):
        self.agent = {**OK, "state": "missing", "facts": {}, "dims": False}
        self.cards.push()
        a = self.part(AGENT)
        self.assertEqual(a.key.name, a.t("INSTALL"))
        self.assertNotIn("clean", self.part(TOOLS).offers())
        self.assertEqual(a.key.name, F.tr(F.AUI.INSTALL))          # one word for it everywhere
        self.assertEqual((a.why.text(), a.about.text()), (F.tr(F.AUI.LINE), F.tr(F.AUI.REST)))
        a.key.click()
        self.assertEqual(self.ran, ["install"])

    def test_adb_away_for_now_is_said_in_other_words_than_adb_never_set_up(self):
        self.agent = {**OK, "state": "noadb", "facts": {}, "dims": False}
        self.cards.push()
        a = self.part(AGENT)
        self.assertEqual((a.why.text(), a.key.name), (a.t("WHY_ADB"), a.t("CONNECT")))
        self.agent = {**self.agent, "again": True}
        self.cards.push()
        self.assertEqual((a.why.text(), a.key.name), (a.t("WHY_ADB_AGAIN"), a.t("CONNECT")))
        self.assertIn(a.t("CONNECT"), a.why.text())                # the line names the key that is under it
        self.assertNotEqual(a.t("WHY_ADB_AGAIN"), a.t("WHY_ADB"))

    def test_spare_height_stays_at_the_bottom(self):
        """The window higher than the card: the keys and the lines keep their size and their places."""
        for state in ("missing", "ok"):
            self.agent = {**OK, "state": state, "dims": state == "ok", **({"facts": {}} if state == "missing" else {})}
            self.cards.push()
            a, t = self.part(AGENT), self.part(TOOLS)
            seen = []
            for h in (self.cards.heightForWidth(296), 500, 760, 1000):
                self.cards.resize(296, h); APP.processEvents(); APP.processEvents()
                on = [w for w in (a.why, a.about, a.key, a.box, *t.keys.values()) if w.isVisible()]
                self.assertGreaterEqual(len(on), 5)
                for w in (a.why, a.about):
                    if w.isVisible():
                        self.assertEqual(w.height(), w.heightForWidth(w.width()), (state, h))
                seen.append([(w.mapTo(self.cards, w.rect().topLeft()).y(), w.height()) for w in on])
            self.assertEqual(seen, seen[:1] * 4, state)
            keys = [k for k in t.keys.values() if k.isVisible()]          # no higher than their names need, in any font
            need = max(max(k.sizeHint().height(), round(44 + k.name_height(max(20, k.width())))) for k in keys)      # or Icon.fit()
            self.assertLessEqual(max(k.height() for k in keys), need, state)

    def test_every_word_has_room(self):
        for name, c in self.cards.cards.items():
            for b in c.findChildren(CN.TL.Face):
                if b.isVisible():
                    room = CN.TL.widest_word(b.name, b.words()) + 2 * b.PAD if isinstance(b, CN.Icon) else b.least()
                    self.assertGreaterEqual(b.width(), room - 1, (name, b.name))

    def test_the_grid_stays_and_the_restart_is_never_the_widest(self):
        t = self.part(TOOLS)
        rows = lambda: [sorted({k.y() for k in t.keys.values() if k.isVisible()}).index(k.y()) for k in t.keys.values() if k.isVisible()]
        APP.processEvents()
        self.assertEqual(rows(), [0, 0, 0, 1, 1])
        for word in ("Arbeitsspeicher leeren", "Перезагрузка", "Οθόνη"):
            t.keys["clean"].name = word
            t._fit()
            APP.processEvents()
            self.assertEqual(rows(), [0, 0, 0, 1, 1], word)
        for gone in ("optimize", "screenshot", "settings"):
            mine = [a for a in ("screenshot", "settings", "optimize", "reboot") if a != gone]
            with mock.patch.object(TV, "tools", lambda s: mine):
                self.cards.push()
                APP.processEvents()
                on = [k for k in t.keys.values() if k.isVisible()]
                self.assertLessEqual(t.keys["reboot"].width(), min(k.width() for k in on) + 2, gone)


class Together(Cards):
    """Groups over the records as 1.0.0 wrote them."""
    on = ()

    def fill(self, *names):
        for n in names:
            self.add(n)
        self.cards.push()

    def test_the_first_one_has_the_place_and_they_move_and_go_together(self):
        self.fill(NOW, SLEEP, KEYS, BREAK)
        self.assertEqual(list(self.cards.units), [NOW, SLEEP, KEYS])
        self.cards.step(BREAK, -1)
        self.assertEqual([r["module"] for r in self.lib.records], [SLEEP, BREAK, NOW, KEYS])
        self.lib.update(SLEEP, enabled=False)                    # its first is off: the rest keep the place
        self.assertEqual(list(self.cards.units), [BREAK, NOW, KEYS])
        self.lib.switch(BREAK, False)
        self.assertEqual(list(self.cards.units), [NOW, KEYS])
        self.lib.switch("night", True)
        self.assertEqual([r["module"] for r in self.lib.records if r["enabled"]], [BREAK, NOW, KEYS])
        self.assertEqual(len(self.lib.records), 4)

    def test_the_fold_goes_on_when_its_first_is_turned_off(self):
        self.fill(SLEEP, BREAK)
        self.cards.fold(SLEEP)
        self.lib.update(SLEEP, enabled=False)
        self.assertTrue(self.cards.folded(BREAK))
        self.assertEqual(self.state.conf["widgets_min"], [BREAK])

    def shown(self):
        return [r["module"] for r in self.lib.records if r["enabled"]]

    def test_unticked_one_by_one_it_comes_back_with_the_last_ones(self):
        """The person had dimming off and then unticks the timer too: the card is gone, and "Add" doesn't turn dimming on."""
        import fling_cardmenu as CM
        import fling_settings as S
        S.F = F
        for how in ("menu", "settings"):
            page = U.WidgetsPage(self.state, self.cards)
            self.addCleanup(page.deleteLater)
            page.set_group({SLEEP: True, DIM: False, BREAK: False})
            page.set_group({SLEEP: False, DIM: False, BREAK: False})
            self.assertEqual(self.shown(), [])
            CM.add(self.cards, "night") if how == "menu" else page.add_unit("night")
            self.assertEqual(self.shown(), [SLEEP], how)

    def test_a_part_there_never_was_is_not_added_by_showing_the_card_again(self):
        """1.0.0 had the tools alone: hidden and shown, it is the tools alone."""
        import fling_cardmenu as CM
        import fling_settings as S
        S.F = F
        self.fill(TOOLS)
        page = U.WidgetsPage(self.state, self.cards)
        self.addCleanup(page.deleteLater)
        for add in (lambda: CM.add(self.cards, "tv"), lambda: page.add_unit("tv")):
            CM.hide(self.cards, TOOLS)
            add()
            self.assertEqual([r["module"] for r in self.lib.records], [TOOLS])
            self.assertEqual(self.shown(), [TOOLS])

    def in_panel(self):
        """The cards beside a panel that takes them, as after a start."""
        hosts = {}
        for slot in U.WP.SLOTS:
            w = hosts[slot] = QWidget()
            w.lay, w.refresh = QVBoxLayout(w), lambda want: None
            self.addCleanup(w.deleteLater)
        for name, value in (("_hosts", lambda c: hosts), ("_on_screen", lambda c: set(U.WP.SLOTS))):
            p = mock.patch.object(U.Cards, name, value)
            p.start()
            self.addCleanup(p.stop)
        return self.again()

    def again(self):
        self.drop()
        self.lib = W.Library(self.lib.root)
        self.cards = U.Cards(self.state, None, self.lib, PageOnly(self.lib))
        return self.cards

    def test_the_place_of_a_card_dragged_by_its_second_part(self):
        self.fill(NOW, SLEEP, BREAK)
        c = self.in_panel()
        c.to_panel(BREAK, "after:modes")
        for _ in range(2):
            self.assertEqual([c.places.slot_of(n) for n in (SLEEP, BREAK)], ["after:modes", None])
            self.assertTrue(c.in_panel(SLEEP) and c.in_panel(BREAK))
            self.assertEqual(c.side_names(), [NOW])
            c = self.again()
        c.to_side(BREAK, NOW)
        self.assertEqual((c.places.entries, c.side_names()), ([], [SLEEP, NOW]))
        self.assertEqual(self.again().side_names(), [SLEEP, NOW])
        self.cards.to_panel(BREAK, "top")
        self.lib.update(SLEEP, enabled=False)                    # its first is off: the second has the place, after a start too
        self.assertEqual(self.again().places.slot_of(BREAK), "top")

    def test_a_place_1_0_0_wrote_for_the_second_part_is_the_cards(self):
        self.fill(NOW, SLEEP, BREAK)
        self.state.conf["panelWidgetPlaces"] = {"entries": [{"id": BREAK, "slot": "after:tv"}]}
        c = self.in_panel()
        self.assertTrue(c.in_panel(SLEEP))
        self.assertEqual(c.places.entries, [{"id": SLEEP, "slot": "after:tv"}])
        c.to_side(BREAK)
        self.assertEqual(self.again().side_names(), [NOW, SLEEP])

    def test_the_first_ones_own_place_counts_before_the_seconds(self):
        self.fill(SLEEP, BREAK)
        self.state.conf["panelWidgetPlaces"] = {"entries": [{"id": BREAK, "slot": "after:tv"}, {"id": SLEEP, "slot": "top"}]}
        self.assertEqual(self.in_panel().places.entries, [{"id": SLEEP, "slot": "top"}])

    def test_singles_are_neither_seen_nor_lost(self):
        gone = sorted(CG.GONE)
        self.fill(*gone, NOW)
        self.assertEqual(list(self.cards.units), [NOW])
        self.assertEqual([r["module"] for r in self.lib.records if r["enabled"]], [*gone, NOW])
        import fling_settings as S
        S.F = F
        page = U.WidgetsPage(self.state, self.cards)
        self.addCleanup(page.deleteLater)
        self.assertEqual(page.mine.names(), [NOW])
        titles = [t.title for t in page.more.tiles]
        self.assertFalse(set(titles) & {U.title_of(n) for n in gone})
        self.assertIn(U.unit_title("night"), titles)

    def test_added_from_the_settings_and_its_members_ticked(self):
        import fling_settings as S
        S.F = F
        page = U.WidgetsPage(self.state, self.cards)
        self.addCleanup(page.deleteLater)
        page.add_unit("night")
        self.assertEqual([r["module"] for r in self.lib.records], [SLEEP])
        page.set_group({SLEEP: True, DIM: True, BREAK: False})   # as it was: nothing new to write
        self.assertEqual([r["module"] for r in self.lib.records], [SLEEP])
        page.set_group({SLEEP: True, DIM: False, BREAK: True})
        self.assertEqual({r["module"]: r["enabled"] for r in self.lib.records}, {SLEEP: True, DIM: False, BREAK: True})
        self.assertEqual([p.name for p in self.cards.units[SLEEP].parts], [SLEEP, BREAK])
        page.add_unit("tv")
        self.assertEqual([p.name for p in self.cards.units[AGENT].parts], [AGENT, TOOLS])
        dlg = U.GroupDialog(self.lib, "night")
        self.addCleanup(dlg.deleteLater)
        self.assertEqual(dlg.ticked(), {SLEEP: True, DIM: False, BREAK: True})

    def test_two_pages_under_one_heading(self):
        self.fill(NOW)
        self.assertIsInstance(self.cards.units[NOW], U.Card)     # alone it is a card as before
        self.add(ABOUT)
        g = self.cards.units[NOW]
        self.assertIsInstance(g, U.GroupCard)
        self.assertEqual([p.record["module"] for p in g.parts], [NOW, ABOUT])
        self.assertFalse(any(hasattr(p, "title") for p in g.parts))
        self.assertFalse(self.part(ABOUT).fit)                   # nothing plays
        with mock.patch.object(F.State, "has_media", property(lambda s: True)):
            self.cards.push()
            self.assertTrue(self.part(ABOUT).fit)

    def test_a_lone_key_is_not_as_wide_as_the_card(self):
        self.fill(TOOLS)
        t = self.part(TOOLS)
        t.resize(280, t.height())
        for got, most in ((["settings"], 280 / 2), (["settings", "optimize"], 280 / 2)):
            t._lay(got)
            t.box.layout().activate(); t.lay.activate()
            QTest.qWait(10)
            self.assertLess(t.keys["settings"].width(), most, got)
            self.assertGreater(t.keys["settings"].width(), 280 / 4, got)
        self.assertTrue(t.pad.isHidden())

    def test_keys_the_remote_has_are_not_there_twice(self):
        keys = [{"name": n, "steps": s} for n, s in (("HOME", [{"key": "HOME"}]), ("MUTE", [{"key": "MUTE"}]),
                                                     ("MOVIE", [{"key": "HOME"}, {"wait": 500}, {"key": "OK"}]))]
        self.fill(KEYS)
        with mock.patch.object(U.Cards, "on_remote", lambda s: {"HOME", *CG.SOUND}):
            self.lib.update(KEYS, config={"keys": keys})
            self.assertEqual(self.cards.twice(self.lib.get(KEYS)), [0, 1])
            self.cards.push()
            self.assertTrue(self.part(KEYS).fit)
            self.assertEqual(self.part(KEYS).fit, not self.cards.repeats(KEYS))
            self.lib.update(KEYS, config={"keys": keys[:2]})
            self.assertFalse(self.part(KEYS).fit)
            self.assertEqual(len(self.lib.get(KEYS)["config"]["keys"]), 2)
            import fling_settings as S
            S.F = F
            page = U.WidgetsPage(self.state, self.cards)
            self.addCleanup(page.deleteLater)
            # on, and nothing of it shows: it stays in its list and is not offered a second time under "Add";
            # one line says why and what to do (the gear gives it other keys)
            self.assertIn(U.unit_title("quick"), [t.title for t in page.mine.tiles])
            self.assertNotIn(U.unit_title("quick"), [t.title for t in page.more.tiles])
            self.assertTrue(page.beside.isHidden())
            self.assertFalse(page.beside_how.isHidden())
            self.assertEqual(page.beside_how.text(), F.tr(U.HOW_KEYS).replace("{n}", U.unit_title("quick")))
            self.assertEqual((page.beside.text() + page.beside_how.text()).count(U.unit_title("quick")), 1)
        self.cards.push()
        self.assertTrue(self.part(KEYS).fit)                     # the panel has no such keys now
        page._changed()
        self.assertTrue(page.beside_how.isHidden())              # and the line goes with its reason


class Drawn:
    """Not the page but the drawn card asks."""
    def pages(self):
        pass

    def ask(self, method, args=None):
        got = []
        self.card.api.tool_calls = W.Rate(99, lambda: 0.0)
        self.card.api.told = self.card.api.tv_id()
        self.card.call(method, args or {}, lambda *a: got.append(a))
        self.assertTrue(DIMS.spin(lambda: got, 8), method)
        return got[0]


class Dimmed(Drawn, DIMS.Path):
    """The whole way to a stand-in helper on a socket."""


class Dropped(Drawn, DIMS.Dropped):
    """And with ADB's connection gone meanwhile."""


class Keyboard(MINI.Mini):
    for _n in [n for n in dir(MINI.Mini) if n.startswith("test_")]:
        locals()[_n] = None
    del _n

    def setUp(self):
        F.install_focus_ring(APP)
        super().setUp()
        self.st.conf["compact"] = False
        self.sent, self.tooled, agent = [], [], dict(OK)
        S = F.State
        for p in (mock.patch.object(S, "remote_ready", property(lambda s: True)), mock.patch.object(S, "tv_status", lambda s, d: True),
                  mock.patch.object(F.P, "force_foreground", lambda h: True), mock.patch.object(WA, "info", lambda s: agent),
                  mock.patch.object(TV, "helper_there", lambda s: True), mock.patch.object(TV, "tools", lambda s: ["screenshot", "reboot"]),
                  mock.patch.object(TV, "run_tool", lambda s, a, p, done: self.tooled.append(a)),
                  *(mock.patch.object(S, n, lambda s, *a, n=n, **k: self.sent.append((n, *a))) for n in ("tv_key", "tv_text", "toggle_play"))):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: F.install_focus_ring(APP).hide())
        self.cards = self.panel.widgets
        lib = self.cards.library
        for r in list(lib.records):
            lib.remove(r["module"])
        for name in (SLEEP, TOOLS):
            path = next(b for b in W.bundled() if os.path.basename(b) == name)
            pkg = W.Package(W.read_package(path))
            lib.install(pkg, pkg.permissions, [], start=W.bundled_start(path, "ru"))
        self.st.changed.emit()
        self.panel.show()
        self.panel.sync()
        QTest.qWait(80)
        self.cards.push()
        self.sleep, self.tools = self.cards.cards[SLEEP], self.cards.cards[TOOLS]
        self.rx = F.R.controller(self.st)
        self.addCleanup(self.rx.set_sleep, None, True)

    def press(self, *vks, shift=False, repeat=False):
        for vk in vks:
            self.panel._hook_key(vk, shift, repeat)
        QTest.qWait(5)

    def to(self, w):
        for _ in range(200):
            if ACC.current(self.panel) is w:
                return
            self.press(TAB)
        self.fail("Tab never came there")

    def test_tab_reaches_every_key_and_goes_on(self):
        all_ = ACC.controls(self.panel)
        mine = [*self.sleep.pick.keys.values(), self.sleep.pick.own, *self.cards.cards[DIM].keys.values(),
                self.tools.keys["screenshot"], self.tools.keys["reboot"]]
        self.assertTrue(all(w in all_ for w in mine))
        seen = []
        for _ in all_:
            self.press(TAB)
            seen.append(ACC.current(self.panel))
        self.assertEqual(seen, all_)
        self.press(TAB, shift=True)
        self.assertIs(ACC.current(self.panel), all_[-2])
        self.assertEqual(self.sent, [])

    def test_enter_and_space_once_and_the_keyboard_is_not_lost(self):
        self.to(self.sleep.pick.keys[60])
        self.press(ENTER)
        self.press(*[ENTER] * 5, repeat=True)                # held
        self.assertAlmostEqual(self.rx.sleep_left / 60, 60, delta=.1)
        self.assertIs(ACC.current(self.panel), self.sleep.stop_)       # its key is gone: it stands on the one there is
        self.press(SPACE)
        self.assertIsNone(self.rx.sleep_left)
        self.assertEqual(self.sent, [])

    def test_escape_closes_the_question_then_leaves(self):
        self.to(self.tools.keys["reboot"])
        self.press(ENTER)
        self.assertIs(ACC.current(self.panel), self.tools.no)          # not on "restart"
        self.press(ESC)
        self.assertFalse(self.tools.sure.isVisible())
        self.assertTrue(self.panel.isVisible())
        self.assertIsNotNone(ACC.current(self.panel))
        self.press(ESC)
        self.assertIsNone(ACC.current(self.panel))
        self.assertEqual((self.tooled, self.sent), ([], []))

    def test_the_panels_line_about_the_timer_steps_aside(self):
        row = self.panel.r_sleep
        self.assertFalse(U.sleep_told(self.st) and not self.sleep.isVisible())
        self.rx.set_sleep(30, quiet=True)
        self.cards.push(); row.sync()
        self.assertTrue(self.sleep.run.isVisible())
        self.assertTrue(row.isHidden())
        self.cards.fold(SLEEP)
        QTest.qWait(20)
        self.assertFalse(row.isHidden())


if __name__ == "__main__":
    unittest.main()
