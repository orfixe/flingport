# SPDX-License-Identifier: MIT
import os
import sys
import time
import unittest
from unittest.mock import Mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_nettv as NT


class WebOsFrames(unittest.TestCase):
    def test_fragmented_binary_is_skipped_before_text(self):
        ws = NT._Ws(None, b"\x02\x01a\x80\x01b\x81\x02ok")
        self.assertEqual(ws.recv(time.monotonic() + 1), "ok")

    def test_ping_between_text_fragments(self):
        sock = Mock()
        ws = NT._Ws(sock, b"\x01\x01\xc3\x89\x01?\x80\x01\xa9")
        self.assertEqual(ws.recv(time.monotonic() + 1), chr(233))
        sock.sendall.assert_called_once()
        self.assertEqual(sock.sendall.call_args.args[0][0], 0x8A)
