# SPDX-License-Identifier: MIT
"""«Проверить подключение» (fling_linkcheck): what it says for each state and its one next step; it ends
by itself, drops late answers, and asks nothing of the TV. No TV and no network: stand-ins.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_tv_switch as TS  # noqa: E402
from test_tv_switch import TV_A, TV_B, spin  # noqa: E402

import fling_linkcheck as L  # noqa: E402

A = TS.A
IP = TV_A["ip"]
KEPT = []               # the app keeps its one window; here a dropped one could be collected in a worker thread


class Base(TS.Base):
    def setUp(self):
        super().setUp()
        self.answer, self.delay, self.asked = (True, (6466, 8009)), 0.0, []

        def probe(d, seen, _again=False):
            self.asked.append(d["ip"])
            time.sleep(self.delay)
            return self.answer
        for target, name, value in ((A.State, "_probe_once", staticmethod(probe)), (A, "T", A.Theme(TS.APP, {})),
                                    (L.FW, "check", lambda failed=False: None),
                                    (A.SV.NT, "why_silent", lambda ip: "off")):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def check(self, s, wait=True):
        panel = mock.Mock(state=s, _linkcheck=None, _devices=None)
        w = L.open_for(A, panel)
        KEPT.append((w, s))
        self.addCleanup(w.close)
        if wait:
            self.assertTrue(spin(lambda: not w.busy), "still checking")
        return w, panel

    def rows(self, w):
        g = w.grid
        return [tuple(g.itemAtPosition(r, c).widget().text() for c in range(3)) for r in range(g.count() // 3)]

    def value(self, w, title):
        return next((v.replace("\u00a0", " ") for _m, t, v in self.rows(w) if t == title), None)


class Says(Base):
    def test_no_tv(self):
        w, p = self.check(self.state(None))
        self.assertEqual((self.rows(w), w.main.text(), w.copy.isHidden()), ([], "Найти ТВ", True))
        w.main.click()
        p._picker_toggle.assert_called_once()
        self.assertEqual(self.asked, [])

    def test_all_is_well(self):
        self.pair(IP)
        w, _ = self.check(self.state())
        self.assertEqual(self.value(w, "Чем отвечает"), "Android TV Remote · Google Cast")
        self.assertEqual(self.value(w, "Пульт"), "Подключено")
        self.assertIn("Трансляция", self.value(w, "Доступно"))
        self.assertEqual(w.main.text(), "Готово")

    def test_not_paired(self):
        s = self.state()
        w, p = self.check(s)
        self.assertEqual((self.value(w, "Пульт"), w.main.text()), ("Не связан", "Подключить"))
        self.assertEqual((s.tv_pairing, self.made), ("idle", []))       # the check itself asks the TV for nothing
        w.main.click()
        p.open_setup.assert_called_once()
        self.assertTrue(spin(lambda: s.tv_pairing == "pin"))

    def test_silent_then_the_address(self):
        self.answer = (False, ())
        w, p = self.check(self.state())
        self.assertEqual([t for _m, t, _v in self.rows(w)], ["ТВ в сети"])       # nothing old is shown as current
        self.assertEqual(w.main.text(), "Проверить снова")
        w.main.click()
        self.assertTrue(spin(lambda: not w.busy))
        self.assertEqual(w.main.text(), "Ввести адрес")
        w.main.click()
        p._picker_toggle.assert_called_once()

    def test_paired_but_its_remote_is_silent(self):
        self.pair(IP)
        self.how[IP] = "silent"
        with mock.patch.object(L, "LINK_S", 0.3):
            w, _ = self.check(self.state())
        self.assertEqual((w.busy, w.main.text()), (False, "Проверить снова"))
        self.assertNotIn("Пауза", self.value(w, "Доступно") or "")

    def test_a_samsung_that_waits(self):
        self.answer = (True, (8002,))
        s = self.state()
        s.device = {"ip": IP, "name": "S", "kind": "samsung"}
        connect = mock.Mock()
        with mock.patch.object(type(s.sv), "remote", mock.Mock(state="waiting", connect_to=connect)), \
                mock.patch.object(s.sv, "asks_nothing", lambda: False):
            w, _ = self.check(s)
            self.assertEqual((self.value(w, "Пульт"), w.main.text()), ("Нужно подтверждение на ТВ", "Проверить снова"))
            s.sv.remote.state = "denied"
            w._changed()
            self.assertEqual(w.main.text(), "Подключить")
            connect.assert_not_called()                         # only the person's press puts "Allow?" on the TV
            w.main.click()
            connect.assert_called_once()

    def test_the_firewall(self):
        self.pair(IP)
        with mock.patch.object(L.FW, "text", lambda *a: "wall"), mock.patch.object(L.FW, "button", lambda t: ("Open", None)):
            w, _ = self.check(self.state())
        self.assertEqual((w.say.text(), w.main.text()), ("wall", "Open"))


class Ends(Base):
    def test_a_probe_that_hangs(self):
        self.delay = 1.0
        with mock.patch.object(L, "LIMIT_S", 0.3):
            w, _ = self.check(self.state())
            self.assertEqual((w.seen, w.main.text()), (None, "Проверить снова"))
            spin(lambda: False, 1.0)
            self.assertIsNone(w.seen)                           # its late answer changes nothing

    def test_cancel(self):
        self.delay = 0.4
        w, _ = self.check(self.state(), wait=False)
        self.assertEqual(w.main.text(), "Отменить")
        w.main.click()
        self.assertEqual((w.busy, w.main.text()), (False, "Проверить снова"))
        spin(lambda: False, 0.6)
        self.assertIsNone(w.seen)

    def test_another_tv_meanwhile(self):
        self.delay = 0.3
        s = self.state()
        w, _ = self.check(s, wait=False)
        s.select_device(dict(TV_B))
        self.assertTrue(spin(lambda: not w.busy))
        self.assertEqual((w.name.text(), w.seen), (TV_B["name"], True))
        self.assertIn(TV_B["ip"], self.asked)

    def test_closed(self):
        self.delay = 0.3
        w, _ = self.check(self.state(), wait=False)
        w.close()
        spin(lambda: False, 0.5)
        self.assertEqual((w.busy, w.seen, w.timer.isActive()), (False, None, False))


class Asks(Base):
    def test_no_key_no_code_no_adb(self):
        self.pair(IP)
        s = self.state()
        with mock.patch.object(A, "adb_cmd") as adb, mock.patch.object(A.State, "tv_key") as key, \
                mock.patch.object(A.State, "start_pairing") as pair:
            self.check(s)
            for m in (adb, key, pair):
                m.assert_not_called()

    def test_the_report_names_nobody(self):
        self.pair(IP)
        w, _ = self.check(self.state())
        w.copy.click()
        text = TS.APP.clipboard().text()
        self.assertIn("remote=yes", text)
        for private in (IP, TV_A["name"]):
            self.assertNotIn(private, text)

    def test_the_card_in_settings_opens_it(self):
        s = self.state()
        L.S.F = A
        self.assertTrue(L.S.NetworkStats(s).check.isHidden())      # no panel to open it from
        s._panel_ref = mock.Mock()
        card = L.S.NetworkStats(s)
        KEPT.append((card, s))
        card.check.click()
        s._panel_ref.check_connection.assert_called_once_with()

    def test_the_panel_opens_it(self):
        with mock.patch.object(L, "open_for") as go:
            A.Panel.check_connection(mock.Mock())
            go.assert_called_once()


if __name__ == "__main__":
    unittest.main()
