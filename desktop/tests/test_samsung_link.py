# SPDX-License-Identifier: MIT
"""Samsung link checks with real Qt signals and no network."""
import os
import sys
import unittest
from unittest.mock import Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtWidgets import QApplication
from PyQt6.QtWebSockets import QWebSocket
import fling_samsung as SV


class Link(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.remote = SV.SamsungRemote({}, lambda: None)
        self.addCleanup(self.remote.close)
        self.remote.request_apps = Mock()
        self.remote._QWebSocket = self.socket
        self.ws = self.connect("192.0.2.1")

    def socket(self, name, parent):
        ws = QWebSocket(name, parent=parent)
        ws.open = Mock()
        ws.ping = Mock()
        return ws

    def connect(self, ip):
        self.remote.connect_to({"ip": ip})
        ws = self.remote.ws
        self.assertFalse(self.remote._heartbeat.isActive())
        ws.textMessageReceived.emit('{"event":"ms.channel.connect"}')
        self.assertTrue(self.remote._heartbeat.isActive())
        return ws

    def ticks(self, n):
        for _ in range(n):
            self.remote._heartbeat.timeout.emit()

    def test_no_pong_support(self):
        self.ticks(8)
        self.assertEqual(self.remote.state, "ready")
        self.assertEqual(self.ws.ping.call_count, 8)

    def test_silent_after_pong(self):
        self.ticks(1)
        self.ws.pong.emit(12, b"")
        self.ticks(3)
        self.assertEqual(self.remote.state, "ready")
        self.ticks(1)
        self.assertIsNone(self.remote.ws)
        self.assertFalse(self.remote._heartbeat.isActive())
        self.assertEqual(self.remote.state, "off")

    def test_text_confirms_link(self):
        self.ws.pong.emit(12, b"")
        self.ticks(3)
        self.ws.textMessageReceived.emit("{}")
        self.ticks(3)
        self.assertEqual(self.remote.state, "ready")

    def test_switch_ignores_old_signals(self):
        self.ws.pong.emit(12, b"")
        self.connect("192.0.2.2")
        self.ws.pong.emit(10, b"")
        self.ws.textMessageReceived.emit('{"event":"ms.channel.unauthorized"}')
        self.ticks(6)
        self.assertEqual(self.remote.state, "ready")

    def test_disconnect_stops_checks(self):
        self.ws.disconnected.emit()
        self.assertFalse(self.remote._heartbeat.isActive())
