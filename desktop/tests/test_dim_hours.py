# SPDX-License-Identifier: MIT
"""Dimming by the hour, kept by the agent on the TV (AGENT "dim_hours", version 10): the card's row, the module's page and
the menu, from the press to a stand-in agent's socket and back. An agent of version 9 has none of it.  From desktop/:
    python3 -m unittest tests.test_dim_hours"""
import json
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_miniapp_dim as DIMS  # noqa: E402
import test_cardnative as NATIVE  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

import fling_cardnative as CN  # noqa: E402
import fling_widgetagent as WA  # noqa: E402
import fling_widgets as W  # noqa: E402

A, APP, IP, spin = DIMS.A, DIMS.APP, DIMS.IP, DIMS.spin
B_TV = {"ip": "192.0.2.11", "name": "Other", "model": "Demo TV"}


def clock(ahead=0):
    t = time.localtime()
    return (t.tm_hour * 60 + t.tm_min + ahead) % 1440


class Agent10(DIMS.Agent):
    """As Link.java and Hours.java of version 10 answer."""
    hello = {"code": 10, "features": ["ping", "dim", "health", "sub", "dim_hours", "ev.dim"]}

    def __init__(self):
        self.h = {"on": False, "level": 40, "from": 1260, "to": 420}
        self.hour_calls, self.ahead, self.ears, self.wait = [], 0, [], 0
        super().__init__()

    def more(self, c, m):
        if m["op"] == "sub":
            if "dim" in m["events"]:
                self.ears.append(c)
                c.sendall((json.dumps({"ev": "dim", "dim": self.level}) + "\n").encode())
        if m["op"] != "dim_hours":
            return {}
        change = {k: m[k] for k in self.h if k in m}
        self.hour_calls.append(change)
        time.sleep(self.wait)
        new = {**self.h, **change}
        if not all(type(new[k]) is int for k in ("level", "from", "to")) or new["from"] == new["to"] or not 1 <= new["level"] <= 80:
            return {"ok": False, "err": "bad_args"}
        if new["on"] and change and not self.overlay:
            return {"ok": False, "err": "overlay"}
        self.h = new
        return {**new, "dim": self.level, "max": 80, "clock": clock(self.ahead)}

    def becomes(self, level):
        """By its own hours, or by hand at the TV."""
        self.level = level
        for c in self.ears:
            try:
                c.sendall((json.dumps({"ev": "dim", "dim": level}) + "\n").encode())
            except OSError:
                pass

    @property
    def writes(self):
        return [c for c in self.hour_calls if c]


class Ten(DIMS.Path):
    for _n in [n for n in dir(DIMS.Path) if n.startswith("test_")]:
        locals()[_n] = None
    del _n
    agent = Agent10

    def setUp(self):
        for d in (WA._READING, WA._TOLD):
            d.clear()
        with mock.patch.object(DIMS, "Agent", self.agent):
            super().setUp()
        self.addCleanup(lambda: spin(lambda: not WA._ASKING and not WA._READING, 3))      # its workers don't meet the next TV

    def hours(self):
        return self.told().get("hours")

    def ready(self):
        super().ready()
        if not spin(lambda: self.tv.ears and not WA._ASKING, 2):     # a worker of the test before had its TV missing
            A.AG._link_miss.clear(); WA._NEXT.clear()
            self.cards.push()
        self.assertTrue(spin(lambda: self.tv.ears and not WA._ASKING, 5))
        QTest.qWait(60)                                              # the first "dim" it says, and the look after it
        self.assertTrue(spin(lambda: not WA._READING, 3))


class Bridge(Ten):
    """What the module's page gets."""

    def test_read_and_changed_as_the_tv_answers(self):
        self.ready()
        self.assertEqual(self.hours(), {"on": False, "level": 40, "from": 1260, "to": 420, "skew": 0})
        self.assertEqual(self.tv.writes, [])                         # reading sets nothing
        self.assertIsNone(self.ask("agent.hours", {"on": True})[1])
        self.assertIs(self.hours()["on"], True)
        self.assertIsNone(self.ask("agent.hours", {"from": 1320, "to": 390, "level": 60})[1])
        self.assertEqual(self.tv.h, {"on": True, "level": 60, "from": 1320, "to": 390})
        self.assertEqual(self.hours(), {"on": True, "level": 60, "from": 1320, "to": 390, "skew": 0})

    def test_nothing_else_gets_to_the_tv(self):
        self.ready()
        for bad in ({"on": 1}, {"level": 0}, {"level": 81}, {"level": True}, {"from": 1440}, {"to": -1}, {"to": 7.5}, {"x": 1}):
            self.assertEqual(self.ask("agent.hours", bad)[1], "bad", bad)
        self.assertEqual(self.tv.writes, [])
        self.assertEqual(self.ask("agent.hours", {"from": 420})[1], "bad_hours")      # the TV's own no
        self.assertEqual(self.hours()["from"], 1260)

    def test_the_right_to_draw_is_given_once_and_asked_for_again(self):
        self.ready()
        self.tv.overlay = False
        self.assertIsNone(self.ask("agent.hours", {"on": True})[1])
        self.assertEqual((self.hours()["on"], len(self.tv.writes)), (True, 2))
        self.ask("agent.hours", {"on": False})
        self.tv.overlay = self.grants = False
        self.tv.hour_calls.clear()
        self.assertEqual(self.ask("agent.hours", {"on": True})[1], "overlay")
        self.assertEqual((self.hours()["on"], len(self.tv.writes)), (False, 2))

    def test_a_link_that_went_stale(self):
        self.ready()
        self.tv.drop()
        self.assertIsNone(self.ask("agent.hours", {"on": True})[1])
        self.assertTrue(self.tv.h["on"])

    def test_no_way_to_the_tv(self):
        self.ready()
        self.tv.drop()
        with mock.patch.object(WA, "reach", lambda ip: False), mock.patch.object(A.AG, "link_for", lambda *a: None):
            self.assertEqual(self.ask("agent.hours", {"on": True})[1], "noway")
        self.assertFalse(self.hours()["on"])

    def test_another_tv_meanwhile(self):
        self.ready()
        self.tv.wait = 0.3
        got = []
        self.card.api.call("agent.hours", '{"on": true}', lambda v, c: got.append(c))
        self.state.device = dict(B_TV)
        self.cards.push()
        self.assertEqual(got, ["switched"])
        self.assertTrue(spin(lambda: self.tv.writes, 3))
        QTest.qWait(400)
        self.assertEqual((got, len(self.tv.writes)), (["switched"], 1))

    def test_the_tv_tells_of_a_change_and_nobody_keeps_asking(self):
        self.ready()
        self.tv.hour_calls.clear()
        self.tv.becomes(60)
        self.assertTrue(spin(lambda: self.told()["dim"] == 60, 3))
        self.assertEqual(A.R.controller(self.state).dim_level, 60)
        self.assertTrue(spin(lambda: self.tv.hour_calls == [{}] and not WA._READING, 3))
        for _ in range(20):
            self.cards.push()
            self.state.changed.emit()
            QTest.qWait(10)
        self.assertEqual(self.tv.hour_calls, [{}])
        self.tv.becomes(5)                                           # a little is not "off"
        self.assertTrue(spin(lambda: self.told()["dim"] == 20, 3))

    def test_the_clock_of_the_tv(self):
        for ahead, said in ((3, 0), (-3, 0), (180, 180), (-60, -60)):
            t = time.localtime()
            with mock.patch.object(WA.time, "localtime", lambda t=t: t):
                self.assertEqual(WA.skew((t.tm_hour * 60 + t.tm_min + ahead) % 1440), said)

    def test_an_older_answer_does_not_undo_a_newer_one(self):
        self.ready()
        old = {**WA._KNOWN[IP]["hours"]}
        self.ask("agent.hours", {"on": True})
        WA._hours_are(self.state, IP, old)
        self.assertTrue(self.hours()["on"])
        WA._keep(self.state, IP, {**WA._KNOWN[IP], "hours": old})
        self.assertTrue(self.hours()["on"])


class Nine(DIMS.Path):
    """The agent that ships today."""
    for _n in [n for n in dir(DIMS.Path) if n.startswith("test_")]:
        locals()[_n] = None
    del _n

    def test_the_bridge_has_nothing_of_it(self):
        self.ready()
        self.assertNotIn("hours", self.told())
        self.assertEqual(self.ask("agent.hours", {"on": True})[1], "unavailable")

    def test_nor_the_menu(self):
        self.ready()
        m = menu(self)
        self.assertFalse(row(m).line.isVisible())
        self.assertFalse(any(w.isVisible() for w in m.findChildren(CN.Cell)))


class NineCard(NATIVE.Drawn, Nine):
    def test_nor_the_card(self):
        self.ready()
        self.cards.push()
        self.assertTrue(self.card.keys[40].isVisible())
        self.assertFalse(self.card.hours.isVisible())
        self.assertEqual(self.card.note, "")


class Card(NATIVE.Drawn, Ten):
    """The row the app draws."""

    def setUp(self):
        super().setUp()
        self.ready()
        self.cards.push()
        self.row = self.card.hours

    def idle(self):
        self.assertTrue(spin(lambda: self.card.asked is None, 5))
        APP.processEvents()

    def test_the_switch_waits_for_the_answer(self):
        self.assertTrue(self.row.isVisible())
        self.assertIn("21:00\u20137:00", self.row.line.name)
        self.tv.wait = 0.2
        self.row.switch.click()
        self.assertFalse(self.row.switch.isChecked())                # pressed, and not on yet
        self.assertFalse(self.row.switch.isEnabled())
        self.idle()
        self.assertTrue(self.row.switch.isChecked())
        self.assertEqual(self.tv.writes, [{"on": True}])

    def test_the_times_and_the_level(self):
        r = self.row
        r.line.click()
        r.steps["from", 60].click(); r.steps["from", 15].click(); r.steps["to", -15].click(); r.levels[60].click()
        self.assertEqual((r.times["from"].text(), r.times["to"].text()), ("22:15", "6:45"))
        self.assertEqual(self.tv.writes, [])                         # not before "Save"
        r.save.click()
        self.idle()
        self.assertEqual(self.tv.writes, [{"from": 1335, "to": 405, "level": 60}])
        self.assertTrue(r.more.isHidden())
        self.assertIn("22:15\u20136:45", r.line.name)
        self.assertFalse(self.tv.h["on"])                            # setting them doesn't turn them on

    def test_midnight_and_quarters(self):
        r = self.row
        self.tv.h.update({"from": 1435, "to": 7})
        self.card.call("agent.hours", {})
        self.assertTrue(spin(lambda: r.h["from"] == 1435, 3))
        r.line.click()
        r.steps["from", 15].click(); r.steps["to", -15].click(); r.steps["to", -15].click()
        self.assertEqual((r.draft["from"], r.draft["to"]), (0, 1425))
        r.steps["from", -60].click()
        self.assertEqual(r.draft["from"], 1380)

    def test_every_no_in_words(self):
        r = self.row
        r.line.click()
        r.draft["to"] = r.draft["from"]
        r.save.click()
        self.idle()
        self.assertEqual(self.card.note, self.card.t("BAD_HOURS"))
        self.assertFalse(r.more.isHidden())                          # to be put right
        self.tv.overlay = self.grants = False
        r.switch.click()
        self.idle()
        self.assertEqual(self.card.note, self.card.t("OVERLAY"))
        self.assertFalse(r.switch.isChecked())

    def test_the_clock_is_said(self):
        self.tv.ahead = 180
        self.row.switch.click()
        self.idle()
        self.assertTrue(self.row.skew.isVisible())
        self.assertIn("180", self.row.skew.text())

    def test_set_at_the_tv_it_shows_in_the_steps(self):
        self.tv.becomes(60)
        self.assertTrue(spin(lambda: self.card.keys[60].property("chosen"), 3))
        self.tv.becomes(0)
        self.assertTrue(spin(lambda: self.card.keys[0].property("chosen"), 3))

    def test_another_tv(self):
        self.row.line.click()
        self.tv.wait = 0.2
        self.row.save.click()
        self.state.device = dict(B_TV)
        self.cards.push()
        self.assertFalse(self.row.isVisible())                       # nothing is known of that one
        QTest.qWait(400)
        self.assertEqual((self.card.asked, len(self.tv.writes)), (None, 1))
        self.assertFalse(self.row.isVisible())

    def test_read_when_the_card_is_seen_again(self):
        self.tv.hour_calls.clear()
        self.cards.hide()
        self.tv.h["on"] = True                                       # from a phone
        self.cards.show()
        self.assertTrue(spin(lambda: self.row.switch.isChecked(), 3))
        self.assertEqual(self.tv.hour_calls, [{}])

    def test_no_piece_of_it_is_a_window_of_its_own(self):
        """A label shown before it had its place flashed as a window, and closed an open menu."""
        before = set(APP.topLevelWidgets())
        rows = [CN.Hours(self.card.t, None, None), CN.Running("a", CN.Cell("b", None))]
        self.assertEqual([w for w in set(APP.topLevelWidgets()) - before if w.isVisible()], [])
        for r in rows:
            r.deleteLater()

    def test_escape_closes_it(self):
        self.row.line.click()
        self.assertTrue(self.card.close_open())
        self.assertTrue(self.row.more.isHidden())
        self.assertFalse(self.card.close_open())


class CardKeys(NATIVE.Keyboard):
    """Tab, Enter, Space and Esc on the real panel."""
    for _n in [n for n in dir(NATIVE.Keyboard) if n.startswith("test_")]:
        locals()[_n] = None
    del _n

    def setUp(self):
        super().setUp()
        self.now = {**NATIVE.OK, "hours": {"on": False, "level": 40, "from": 1260, "to": 420, "skew": 0}}
        self.changes, self.waiting = [], []
        for p in (mock.patch.object(WA, "info", lambda s: self.now),
                  mock.patch.object(WA, "hours", lambda s, c, done: c and (self.changes.append(c), self.waiting.append(done)))):
            p.start()
            self.addCleanup(p.stop)
        self.cards.push()
        self.dim = self.cards.cards[CN.DIM]
        self.row = self.dim.hours

    def test_every_key_is_reached_and_nothing_goes_to_the_tv(self):
        self.to(self.row.line)
        self.press(NATIVE.SPACE)
        r = self.row
        for k in (r.switch, *r.steps.values(), *r.levels.values(), r.save):
            self.press(NATIVE.TAB)
            self.assertIs(NATIVE.ACC.current(self.panel), k)
        self.press(NATIVE.ESC)                                       # the times close, the keyboard stays in the card
        self.assertTrue(r.more.isHidden() and self.panel.isVisible())
        self.assertIsNotNone(NATIVE.ACC.current(self.panel))
        self.assertEqual((self.changes, self.sent), ([], []))

    def test_enter_asks_once_and_the_keyboard_comes_back(self):
        self.to(self.row.switch)
        self.press(NATIVE.ENTER)
        self.press(*[NATIVE.ENTER] * 4, repeat=True)
        self.assertEqual(self.changes, [{"on": True}])
        self.assertFalse(self.row.switch.isChecked())
        self.now["hours"]["on"] = True
        self.waiting[0](None)
        QTest.qWait(20)
        self.assertTrue(self.row.switch.isChecked())
        self.assertIs(self.dim.isAncestorOf(NATIVE.ACC.current(self.panel)), True)


def menu(test):
    host = QWidget()
    host.resize(320, 600); host.show()
    host.activateWindow()
    QTest.qWait(20)                                                  # a window that becomes active closes a menu
    m = A.R.PagedMenu(host, lambda m, page, go: A.R.fill_more_menu(m, test.state, None, page, go), "dim")
    m.popup(host.mapToGlobal(host.rect().topLeft()))
    test.addCleanup(lambda: (m.close(), m.deleteLater(), host.close(), host.deleteLater()))
    APP.processEvents()
    return m


def row(m):
    return next(w for w in m.findChildren(CN.MenuHours) if w.line in m.actions())


class Menu(Ten):
    def setUp(self):
        super().setUp()
        self.ready()
        self.m = menu(self)

    def key(self, k):
        QTest.keyClick(QApplication.focusWidget() or self.m, k)
        QTest.qWait(20)

    def test_the_switch(self):
        r = row(self.m)
        self.assertTrue(r.line.isVisible() and r.hours.switch.isVisible())
        r.hours.switch.click()
        self.assertFalse(r.hours.switch.isChecked())
        self.assertTrue(spin(lambda: r.hours.switch.isChecked(), 3))
        self.assertTrue(self.m.isVisible() and self.tv.h["on"])
        self.tv.becomes(60)
        self.assertTrue(spin(lambda: [a.text() for a in self.m.actions() if a.isChecked()] == ["60 %"], 3))

    def test_the_times_in_the_same_menu(self):
        row(self.m).hours.line.click()
        QTest.qWait(30)
        r = row(self.m)
        self.assertTrue(r.opened and self.m.isVisible() and r.hours.save.isVisible())
        r.hours.steps["to", 60].click()
        r.hours.save.click()
        self.assertTrue(spin(lambda: not row(self.m).opened, 3))
        self.assertEqual(self.tv.h["to"], 480)
        self.assertIn("8:00", row(self.m).hours.line.name)

    def test_a_no_is_said_there(self):
        self.tv.overlay = self.grants = False
        r = row(self.m)
        r.hours.switch.click()
        self.assertTrue(spin(lambda: r.note, 3))
        self.assertTrue(r.says.isVisible())
        self.assertFalse(r.hours.switch.isChecked())

    def down(self):
        for _ in range(12):
            if self.m.activeAction() is row(self.m).line:
                return
            self.key(Qt.Key.Key_Down)

    def test_the_keyboard(self):
        self.down()
        self.assertIs(QApplication.focusWidget(), row(self.m).hours.line)
        self.key(Qt.Key.Key_Tab)
        self.assertIs(QApplication.focusWidget(), row(self.m).hours.switch)
        self.key(Qt.Key.Key_Return)
        self.assertTrue(spin(lambda: row(self.m).hours.switch.isChecked(), 3))
        self.assertTrue(self.m.isVisible())
        self.assertEqual(self.tv.writes, [{"on": True}])
        self.assertIs(QApplication.focusWidget(), row(self.m).hours.switch)
        self.key(Qt.Key.Key_Backtab)
        self.assertIs(QApplication.focusWidget(), row(self.m).hours.line)
        self.key(Qt.Key.Key_Return)
        self.assertTrue(row(self.m).opened)
        self.assertIs(QApplication.focusWidget(), row(self.m).hours.line)
        self.key(Qt.Key.Key_Escape)                                  # the page first, then the menu
        self.assertTrue(self.m.isVisible() and not row(self.m).opened)
        self.key(Qt.Key.Key_Escape)
        self.assertFalse(self.m.isVisible())

    def test_tab_goes_through_the_times_too(self):
        self.m.show_page("dim_hours")
        h = row(self.m).hours
        QTest.qWait(20)
        self.down()
        self.assertIs(QApplication.focusWidget(), h.line)
        for k in (h.switch, *h.steps.values(), *h.levels.values(), h.save):
            self.key(Qt.Key.Key_Tab)
            self.assertIs(QApplication.focusWidget(), k)
        self.key(Qt.Key.Key_Space)
        self.assertTrue(spin(lambda: self.tv.writes, 3))
        self.assertTrue(self.m.isVisible())

    def test_another_tv_meanwhile(self):
        self.tv.wait = 0.2
        row(self.m).hours.switch.click()
        self.state.device = dict(B_TV)
        self.state.changed.emit()
        APP.processEvents()
        self.assertFalse(row(self.m).line.isVisible())
        QTest.qWait(400)
        self.assertEqual((row(self.m).note, len(self.tv.writes)), ("", 1))


if __name__ == "__main__":
    unittest.main()
