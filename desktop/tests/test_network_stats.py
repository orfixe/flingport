# SPDX-License-Identifier: MIT
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PyQt6.QtWidgets import QApplication
import fling_app as A
import fling_settings as S


class NetworkStatsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        for obj, attr, value in [(S, "F", A), (A, "LANG", "ru"), (A, "T", A.Theme(self.app, {})),
                                 (S, "_registered", False), (A, "EN_PHRASES", list(A.EN_PHRASES)),
                                 (S.FW, "check", lambda failed=False: None)]:      # not this computer's firewall
            change = patch.object(obj, attr, value)
            change.start()
            self.addCleanup(change.stop)
        S._register_phrases()
        self.data = dict(checks=0, errors=0, stale=0, p95_ms=None)
        self.widget = S.NetworkStats(SimpleNamespace(probe_summary=lambda: self.data))
        self.widget.state.tv_status = lambda device: getattr(self.widget.state, "online", {}).get(device["ip"])
        self.addCleanup(self.widget.close)
        self.addCleanup(self.widget.feedback.stop)      # "Copied" goes in 2 s: S.F is gone by then
        self.widget.resize(440, 240)
        self.widget.show()
        self.app.processEvents()

    def test_idle_while_hidden(self):
        self.assertTrue(self.widget.timer.isActive())
        self.widget.hide()
        self.assertFalse(self.widget.timer.isActive())
        self.data.update(checks=4, p95_ms=310)
        self.widget.show()
        self.assertIn("0.31", self.widget.details.text())

    def test_empty_and_failed(self):
        self.assertFalse(self.widget.copy_button.isEnabled())
        self.data.update(checks=1, errors=1)
        self.widget.refresh()
        self.assertTrue(self.widget.copy_button.isEnabled())
        self.assertNotIn("None", self.widget.details.text())

    def test_copy_only_displayed_fields(self):
        self.data.update(checks=5, p95_ms=0, ip="192.0.2.1")
        self.widget.refresh()
        text = self.widget.details.text()
        self.assertNotIn("192.0.2.1", text)
        self.assertIn("(секунд) — 0.00", text)
        clipboard = Mock()
        with patch.object(QApplication, "clipboard", return_value=clipboard):
            self.widget.copy_button.click()
        clipboard.setText.assert_called_once_with(self.widget.status.text() + "\n" + text)

    def test_selected_tv_changes(self):
        state = self.widget.state
        self.assertIn("не выбран", self.widget.status.text())
        state.device = {"ip": "192.0.2.1"}
        state.online = {"192.0.2.1": True, "192.0.2.2": False}
        for ip, phrase in [("192.0.2.1", "на связи"), ("192.0.2.2", "не отвечает"), ("192.0.2.3", "неизвестно")]:
            state.device["ip"] = ip
            self.widget.refresh()
            self.assertIn(phrase, self.widget.status.text())
            self.assertNotIn(ip, self.widget.status.text())

    def test_standby_overrides_port_reply(self):
        state = self.widget.state
        state.device = {"ip": "192.0.2.1"}
        state.online = {"192.0.2.1": True}
        state.tv_status = lambda device: False
        self.widget.refresh()
        self.assertIn("не отвечает", self.widget.status.text())

    def test_the_reason_shows_only_when_the_tv_is_silent(self):
        state = self.widget.state
        state.device = {"ip": "192.0.2.1"}
        for code, text in S.WHY_SILENT.items():
            with patch.object(A.SV.NT, "why_silent", return_value=code):
                state.online = {"192.0.2.1": False}
                self.widget.refresh()
                self.assertEqual((self.widget.reason.text(), self.widget.reason.isHidden()), (text, False))
                state.online = {"192.0.2.1": True}
                self.widget.refresh()
                self.assertEqual((self.widget.reason.text(), self.widget.reason.isHidden()), ("", True))
        state.online = {"192.0.2.1": False}
        with patch.object(A.SV.NT, "why_silent", return_value=None):
            self.widget.refresh()
            self.assertTrue(self.widget.reason.isHidden())

    def test_why_silent(self):
        import ipaddress
        NT = A.SV.NT
        card = dict(name="Ethernet", ip="192.0.2.10", net=ipaddress.ip_network("192.0.2.0/24"), vpn=False)
        vpn = dict(name="tun0", ip="203.0.113.2", net=ipaddress.ip_network("203.0.113.0/24"), vpn=True)
        for cards, source, ip, want in (([], "", "192.0.2.1", "no_network"),
                                        ([vpn], "203.0.113.2", "192.0.2.1", "no_network"),
                                        ([card], "192.0.2.10", "198.51.100.1", "other_network"),
                                        ([card, vpn], "203.0.113.2", "192.0.2.1", "vpn_or_off"),
                                        ([card, vpn], "192.0.2.10", "192.0.2.1", "off"),
                                        ([card], "192.0.2.10", "100.100.1.1", None),
                                        ([card], "192.0.2.10", "tv.local", None)):
            with self.subTest(ip=ip, want=want), patch.object(NT, "cards", return_value=cards), \
                    patch.object(NT, "route_source", return_value=source):
                self.assertEqual(NT.why_silent(ip), want)

    def test_a_vpn_is_blamed_only_for_a_tv_that_is_there(self):
        import ipaddress
        NT, now = A.SV.NT, 1000.0
        card = dict(name="Ethernet", ip="192.0.2.10", net=ipaddress.ip_network("192.0.2.0/24"), vpn=False)
        for heard, want in ((None, "vpn_or_off"), ((now - 5, True), "vpn"), ((now - 5, False), "off"),
                            ((now - 500, True), "vpn_or_off"), ((now - 500, False), "vpn_or_off")):
            with self.subTest(heard=heard), patch.object(NT, "cards", return_value=[card]), \
                    patch.object(NT, "route_source", return_value="203.0.113.2"), \
                    patch.object(NT.time, "monotonic", return_value=now), \
                    patch.dict(NT._at_home, {"192.0.2.1": heard} if heard else {}, clear=True):
                self.assertEqual(NT.why_silent("192.0.2.1"), want)

    def test_every_reason_in_every_language(self):
        english = dict(S.PHRASES)
        for code, pack in A.fling_i18n_packs.PACKS.items():
            for text in S.WHY_SILENT.values():
                with self.subTest(code=code), patch.object(A, "LANG", code):
                    self.assertEqual(A.tr(text).replace("\u200b", ""), pack[english[text]])

    def test_about_page(self):
        window = S.SettingsWindow.__new__(S.SettingsWindow)
        S.QWidget.__init__(window)
        window.state = self.widget.state
        self.addCleanup(window.close)
        with patch.object(A.P, "build_info", return_value=dict(commit="test", date="", dirty=False, kind="source")):
            page = window._page_about()
        self.addCleanup(page.close)
        self.assertEqual(len(page.findChildren(S.NetworkStats)), 1)

    def test_every_language_in_its_own_words(self):
        """The label's setter translates too: a card put together from translated pieces must come
        out as those pieces, with nothing English or Russian left in it."""
        self.data.update(checks=7, errors=1, stale=2, p95_ms=None)
        self.widget.state.device = {"ip": "192.0.2.1"}
        fields = ["Recent checks (up to 60)", "Check errors", "Skipped while the computer slept",
                  "Checking all TVs takes up to (seconds)"]
        through_tr = patch.object(S.QLabel, "setText", lambda lbl, text: A._LABEL_SET(lbl, A.tr(text)))
        for code, pack in A.fling_i18n_packs.PACKS.items():
            for online, status in ((True, "Selected TV is reachable"), (False, "Selected TV is not responding"),
                                   (None, "TV status is unknown")):
                with self.subTest(code=code, online=online), patch.object(A, "LANG", code), through_tr:
                    self.widget.state.online = {"192.0.2.1": online}
                    self.widget.refresh()
                    self.assertEqual(self.widget.status.text().replace("\u200b", ""), pack[status])
                    values = ["7", "1", "2", pack["no data"]]
                    self.assertEqual(self.widget.details.text().replace("\u200b", ""), "\n".join(
                        [f"{pack[k]} — {v}" for k, v in zip(fields, values)]))

    def test_english(self):
        A.LANG = "en"
        self.data.update(checks=9, stale=2, p95_ms=375)
        self.widget.refresh()
        self.assertIn("Skipped while the computer slept — 2", self.widget.details.text())
        self.assertIn("(seconds) — 0.38", self.widget.details.text())
        self.assertNotIn("P95", self.widget.details.text())

    def test_the_numbers_are_folded_away(self):
        w = self.widget
        self.assertFalse(w.status.isHidden())
        self.assertTrue(w.details.isHidden() and w.copy_button.isHidden())
        w.fold.click()
        self.assertFalse(w.details.isHidden() or w.copy_button.isHidden())
        w.fold.click()
        self.assertTrue(w.details.isHidden())
