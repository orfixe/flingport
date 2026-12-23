# SPDX-License-Identifier: MIT
"""The LG remote notices a link that died without a word. Real Qt signals, no network."""
import os
import sys
import unittest
from unittest.mock import Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtWebSockets import QWebSocket
from PyQt6.QtWidgets import QApplication
import fling_nettv as NT


class Link(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.remote = NT.make_remotes({}, lambda: None)["webos"]
        self.addCleanup(self.remote.close)
        self.remote._QWebSocket = self.socket
        self.ws = self.connect("192.0.2.1")

    def socket(self, name, parent):
        ws = QWebSocket(name, parent=parent)
        ws.open, ws.ping, ws.sendTextMessage = Mock(), Mock(), Mock()
        return ws

    def connect(self, ip):
        self.remote.connect_to({"ip": ip})
        self.assertFalse(self.remote._beat.isActive())
        self.remote.ws.textMessageReceived.emit('{"type": "registered", "id": "reg", "payload": {}}')
        self.assertEqual(self.remote.state, "ready")
        self.assertTrue(self.remote._beat.isActive())
        return self.remote.ws

    def ticks(self, n):
        for _ in range(n):
            self.remote._beat.timeout.emit()

    def test_a_set_that_never_answers_a_ping_is_left_alone(self):
        self.ticks(10)
        self.assertEqual(self.remote.state, "ready")
        self.assertEqual(self.ws.ping.call_count, 10)

    def test_silence_after_an_answer_drops_the_link(self):
        self.ws.pong.emit(9, b"")
        self.ticks(3)
        self.assertEqual(self.remote.state, "ready")
        self.ticks(1)
        self.assertEqual(self.remote.state, "off")
        self.assertIsNone(self.remote.ws)
        self.assertFalse(self.remote._beat.isActive())

    def test_any_word_from_the_tv_counts(self):
        self.ws.pong.emit(9, b"")
        for _ in range(4):
            self.ticks(3)
            self.ws.textMessageReceived.emit("{}")
        self.assertEqual(self.remote.state, "ready")

    def test_the_last_tv_s_answer_is_not_this_one_s(self):
        self.ws.pong.emit(9, b"")
        self.connect("192.0.2.2")
        self.ws.pong.emit(9, b"")
        self.assertIsNone(self.remote._unanswered)
        self.ticks(10)
        self.assertEqual(self.remote.state, "ready")

    def test_a_closed_link_is_not_asked(self):
        self.ws.disconnected.emit()
        self.assertEqual(self.remote.state, "off")
        self.assertFalse(self.remote._beat.isActive())


if __name__ == "__main__":
    unittest.main()
