# SPDX-License-Identifier: MIT
"""Typing on the TV letter by letter over the paired remote: the type field's text is brought to
the TV's own field step by step, by what the TV says its field holds; a TV that says nothing, or
shows dots for a password, gets the change by Flingport's own count. No TV and no network: the
TV is a stand-in that answers as Google TV 14 was seen to.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME                                   # never the user's fling.json / TVs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtWidgets import QApplication  # noqa: E402
from androidtvremote2.remotemessage_pb2 import RemoteMessage  # noqa: E402

import fling_app as A  # noqa: E402
import fling_typing as KB  # noqa: E402

APP = QApplication.instance() or QApplication([])
HOST = "192.0.2.10"


class FakeTV:
    """The TV's focused text field behind the remote session. `how`: echo (says its text after
    every change) | silent (says nothing) | masked (answers with dots)."""
    def __init__(self, atv, how="echo", text=""):
        self.atv, self.how, self.text = atv, how, text
        self.sent = []                       # what came over the session, in order
        self._remote_message_protocol = object()

    def _say(self):
        if self.how == "silent":
            return
        m = RemoteMessage()
        st = m.remote_ime_show_request.remote_text_field_status
        st.value = "•" * len(self.text) if self.how == "masked" else self.text
        st.counter_field = len(self.sent) + 1
        self.atv.loop.call_soon(self.atv._field_msg, self._remote_message_protocol, m)

    def send_text(self, s):
        self.sent.append(("text", s))
        self.text += s
        self._say()

    def send_key_command(self, code, direction=None):
        self.sent.append(("key", int(code)))
        if int(code) == 67:
            self.text = self.text[:-1]
            self._say()

    def open_field(self, value="", input_type=1):
        m = RemoteMessage()
        ki = m.remote_ime_key_inject
        ki.app_info.app_package = "com.example.tv"
        ki.app_info.counter = 1
        ki.app_info.int2 = input_type
        ki.text_field_status.counter_field = 4
        ki.text_field_status.value = value
        self.text = value
        self.atv.loop.call_soon_threadsafe(self.atv._field_msg, self._remote_message_protocol, m)

    def close_field(self):
        m = RemoteMessage()
        m.remote_ime_batch_edit.field_counter = 1
        self.atv.loop.call_soon_threadsafe(self.atv._field_msg, self._remote_message_protocol, m)


def settle(atv, sec=3.0):
    """Until the remote's loop has nothing more to type."""
    end = time.time() + sec
    time.sleep(0.05)
    while time.time() < end:
        APP.processEvents()
        if not atv._pumping() and (atv._want is None or atv._want == atv._have) and not atv._after:
            time.sleep(0.05)
            APP.processEvents()
            if not atv._pumping():
                return
        time.sleep(0.01)
    raise AssertionError("typing did not settle")


class Edit(unittest.TestCase):
    def test_only_the_change_goes(self):
        self.assertEqual(KB.edit("", "c"), (0, "c"))
        self.assertEqual(KB.edit("c", "ca"), (0, "a"))
        self.assertEqual(KB.edit("cat", "ca"), (1, ""))
        self.assertEqual(KB.edit("cat", "cow"), (2, "ow"))
        self.assertEqual(KB.edit("кот", "кит"), (2, "ит"))
        self.assertEqual(KB.edit("same", "same"), (0, ""))

    def test_password_fields(self):
        self.assertTrue(KB.is_password(129))          # text, password (seen on Google TV's Wi-Fi password)
        self.assertTrue(KB.is_password(145))          # visible password
        self.assertTrue(KB.is_password(18))           # number password
        self.assertFalse(KB.is_password(1))
        self.assertFalse(KB.is_password(524289))      # text, no suggestions


class Typing(unittest.TestCase):
    def setUp(self):
        self.atv = A.ATV()
        self.atv._target = HOST
        self.fields = []
        self.atv.field.connect(self.fields.append)

        async def connected(host):
            return None
        self.atv._connect = connected

    def tv(self, how="echo", text=""):
        tv = FakeTV(self.atv, how, text)
        self.atv.remote, self.atv.host, self.atv.connected = tv, HOST, True
        return tv

    def test_letters_go_as_typed_and_the_tv_has_the_same_text(self):
        tv = self.tv()
        tv.open_field()
        for now in ("к", "ко", "кот"):
            self.atv.type_to(HOST, now)
        settle(self.atv)
        self.assertEqual(tv.text, "кот")
        self.assertNotIn(("text", "кот"), tv.sent[1:])       # never the whole field again ("ккокот")
        self.assertEqual(self.fields[-1]["value"], "кот")
        self.assertTrue(self.fields[-1]["settled"])

    def test_a_correction_deletes_and_retypes_the_end(self):
        tv = self.tv()
        tv.open_field()
        self.atv.type_to(HOST, "netflux")
        settle(self.atv)
        self.atv.type_to(HOST, "netflix")
        settle(self.atv)
        self.assertEqual(tv.text, "netflix")
        self.assertEqual(tv.sent[-3:], [("key", 67), ("key", 67), ("text", "ix")])

    def test_text_typed_on_the_tv_itself_is_kept(self):
        tv = self.tv()
        tv.open_field("you")                                   # the field had text when it opened
        settle(self.atv)
        self.assertEqual(self.fields[-1]["value"], "you")
        self.atv.type_to(HOST, "youtube")
        settle(self.atv)
        self.assertEqual(tv.text, "youtube")
        self.assertEqual(tv.sent, [("text", "tube")])

    def test_enter_comes_after_the_whole_text(self):
        tv = self.tv()
        tv.open_field()
        self.atv.type_to(HOST, "cats")
        self.atv.type_key(HOST, 66)
        settle(self.atv)
        self.assertEqual(tv.text, "cats")
        self.assertEqual(tv.sent[-1], ("key", 66))
        self.assertEqual([x for x in tv.sent if x == ("key", 66)], [("key", 66)])

    def test_a_tv_that_says_nothing_gets_the_change_by_our_count(self):
        tv = self.tv("silent")
        self.atv.type_to(HOST, "c")
        settle(self.atv)
        self.atv.type_to(HOST, "cat")
        settle(self.atv)
        self.atv.type_to(HOST, "car")
        settle(self.atv)
        self.assertEqual(tv.text, "car")
        self.assertEqual(self.fields, [])                      # no field reported: nothing opens by itself
        self.atv.type_key(HOST, 66)                            # sent off: the next text starts from nothing
        settle(self.atv)
        self.atv.type_to(HOST, "dog")
        settle(self.atv)
        self.assertEqual(tv.sent[-1], ("text", "dog"))

    def test_a_password_shown_as_dots_is_not_typed_twice(self):
        tv = self.tv("masked")
        tv.open_field(input_type=129)
        self.atv.type_to(HOST, "s")
        settle(self.atv)
        self.atv.type_to(HOST, "secret")
        settle(self.atv)
        self.assertEqual(tv.text, "secret")
        self.assertEqual([x for x in tv.sent if x[0] == "key"], [])
        self.assertEqual(self.fields[-1]["value"], "secret")       # shown as typed, never the dots

    def test_a_password_the_tv_sends_as_text_is_shown(self):
        tv = self.tv()
        tv.open_field("pa55", input_type=129)
        settle(self.atv)
        self.assertEqual(self.fields[-1]["value"], "pa55")
        self.atv.type_to(HOST, "pa55w")
        settle(self.atv)
        self.assertEqual(tv.sent, [("text", "w")])

    def test_dots_typed_on_the_tv_are_not_taken(self):
        tv = self.tv("masked")
        tv.open_field(input_type=129)
        tv.send_text("xy")                                     # typed on the TV: it says "••"
        settle(self.atv)
        self.assertEqual(self.fields[-1]["value"], "")
        self.assertTrue(KB.masked("••") and not KB.masked("") and not KB.masked("a•"))

    def test_the_field_closing_is_told_and_nothing_more_is_typed(self):
        tv = self.tv()
        tv.open_field()
        self.atv.type_to(HOST, "abc")
        settle(self.atv)
        tv.close_field()
        settle(self.atv)
        self.assertIsNone(self.fields[-1])
        self.assertIsNone(self.atv._want)

    def test_the_keyboard_shown_again_on_the_same_field_brings_it_back(self):
        tv = self.tv()
        tv.open_field()
        self.atv.type_to(HOST, "abc")
        settle(self.atv)
        tv.close_field()                                       # Back: only the keyboard went
        settle(self.atv)
        self.assertIsNone(self.fields[-1])
        m = RemoteMessage()
        m.remote_ime_batch_edit.ime_counter = 1
        m.remote_ime_batch_edit.field_counter = 1
        self.atv.loop.call_soon_threadsafe(self.atv._field_msg, tv._remote_message_protocol, m)
        settle(self.atv)
        self.assertEqual(self.fields[-1]["value"], "abc")

    def test_a_long_delete_goes_at_once(self):
        tv = self.tv()
        tv.open_field("0123456789" * 3)
        settle(self.atv)
        t0 = time.time()
        self.atv.type_to(HOST, "")
        settle(self.atv)
        self.assertEqual(tv.text, "")
        self.assertEqual(tv.sent, [("key", 67)] * 30)
        self.assertLess(time.time() - t0, 1.5)

    def test_another_tvs_session_is_not_listened_to(self):
        tv = self.tv()
        old = FakeTV(self.atv)
        old.open_field("stale")
        settle(self.atv)
        self.assertEqual(self.fields, [])
        self.assertIs(self.atv.remote, tv)


if __name__ == "__main__":
    unittest.main()
