# SPDX-License-Identifier: MIT
"""The way of a letter: key, field on the computer, adapter, TV. No doubles, nothing replayed after a
break, nothing for a field or a TV that is gone. The TVs are stand-ins.
Run: python -m unittest discover -s desktop/tests"""
import contextlib
import io
import os
import sys
import threading
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
import test_tv_typing as TT  # noqa: E402
from test_tv_typing import HOST, KB, FakeTV, settle  # noqa: E402
from PyQt6.QtCore import QEvent, Qt  # noqa: E402
from PyQt6.QtGui import QFocusEvent, QInputMethodEvent, QKeyEvent  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

A = TT.A
FAMILY, THUMB, FLAG, KEYCAP = "👨\u200d👩\u200d👧", "👍🏽", "🇫🇮", "1\ufe0f\u20e3"
STRINGS = ("Ёжик 42", "Привет, TV!", "abc где def", '"a" «б» - — & % %s', "é e\u0301 ñ й", f"a{FAMILY}b{THUMB}{FLAG}{KEYCAP}❤\ufe0f",
           "שלום 12 עולם", "مرحبا")


class TV(FakeTV):
    """Deletes as Android's text fields do: an emoji of several code points goes at one press."""
    WHOLE = (FAMILY, THUMB, FLAG, KEYCAP, "❤\ufe0f")
    limit = 1000
    late = 0.0

    def send_key_command(self, code, direction=None):
        if int(code) != 67:
            return super().send_key_command(code)
        self.sent.append(("key", 67))
        n = next((len(w) for w in self.WHOLE if self.text.endswith(w)), 1)
        self.text = self.text[:-n]
        self._say()

    def send_text(self, s):
        self.sent.append(("text", s))
        self.text = (self.text + s)[:self.limit]
        self._say()

    def _say(self):
        if not self.late:
            return super()._say()
        text, now = self.text, self.atv.loop.call_later

        def say():
            m = TT.RemoteMessage()
            m.remote_ime_show_request.remote_text_field_status.value = text
            self.atv._field_msg(self._remote_message_protocol, m)
        now(self.late, say)


class Path(unittest.TestCase):
    def setUp(self):
        self.atv = A.ATV()
        self.addCleanup(self.atv.close)
        self.atv._target = HOST
        self.fields = []
        self.atv.field.connect(self.fields.append)
        self.gate = None

        async def connected(host):
            while self.gate is not None and not self.gate.is_set():
                await A.asyncio.sleep(0.01)
        self.atv._connect = connected

    def tv(self, how="echo", **kw):
        tv = TV(self.atv, how)
        if hasattr(self.atv, "_forget_field"):
            self.atv.loop.call_soon_threadsafe(self.atv._forget_field)
        for k, v in kw.items():
            setattr(tv, k, v)
        self.atv.remote, self.atv.host, self.atv.connected = tv, HOST, True
        return tv

    def wait(self, sec):
        end = time.time() + sec
        while time.time() < end:
            TT.APP.processEvents()
            time.sleep(0.01)

    def test_every_string_letter_by_letter_and_away_again(self):
        for how in ("echo", "silent"):
            for s in STRINGS:
                tv = self.tv(how)
                if how == "echo":
                    tv.open_field("ab ")
                    settle(self.atv)
                base = tv.text
                for i in range(1, len(s) + 1):
                    self.atv.type_to(HOST, base + s[:i])
                settle(self.atv, 6)
                self.assertEqual(tv.text, base + s, how)
                n = len(tv.sent)
                self.atv.type_to(HOST, base)
                settle(self.atv, 6)
                self.assertEqual(tv.text, base, how)
                if s.endswith("\ufe0f"):                       # never one Delete too many
                    self.assertNotIn("text", [k for k, _ in tv.sent[n:]])
                self.atv.type_reset()

    def test_one_part_of_an_emoji_changed(self):
        for how in ("echo", "silent"):
            tv = self.tv(how)
            tv.text = ""
            self.atv.type_reset()
            self.atv.type_to(HOST, "a" + FAMILY)
            settle(self.atv)
            self.atv.type_to(HOST, "a" + FAMILY[:-1] + "👦")
            settle(self.atv)
            self.assertEqual(tv.text, "a" + FAMILY[:-1] + "👦")

    def test_a_field_with_a_limit_shows_what_it_took(self):
        tv = self.tv(limit=3)
        tv.open_field()
        for i in range(1, 6):
            self.atv.type_to(HOST, "abcde"[:i])
            settle(self.atv)
        self.assertEqual((tv.text, self.fields[-1]["value"], self.atv._opaque), ("abc", "abc", False))

    def test_answers_that_come_late(self):
        tv = self.tv(late=0.6)
        tv.open_field()
        for i in range(1, 5):
            self.atv.type_to(HOST, "abcd"[:i])
            self.wait(0.25)
        self.wait(2.0)
        self.assertEqual(tv.text, "abcd")
        self.assertEqual(self.fields[-1]["value"], "abcd")
        settled = [f["value"] for f in self.fields if f and f["settled"] and f["want"] is None]
        self.assertFalse({"a", "ab", "abc"} & set(settled))    # the letters on the computer weren't taken back

    def test_another_field_does_not_get_the_rest(self):
        tv = self.tv(late=0.3)
        tv.open_field("one")
        self.wait(0.1)
        self.atv.type_to(HOST, "one two")
        self.wait(0.05)
        tv.open_field("name: ")                                # the TV moved on to another field
        self.wait(1.2)
        self.assertEqual(tv.text, "name: ")

    def test_the_field_closed_no_enter_into_what_came_next(self):
        tv = self.tv(late=0.3)
        tv.open_field()
        self.wait(0.1)
        self.atv.type_to(HOST, "cats")
        self.atv.type_key(HOST, 66)
        self.wait(0.05)
        tv.close_field()
        self.wait(1.0)
        self.assertNotIn(("key", 66), tv.sent)

    def test_nothing_waits_for_the_link_when_the_field_was_left(self):
        tv = self.tv()
        self.gate = threading.Event()
        self.atv.type_to(HOST, "secret")
        self.atv.type_key(HOST, 66)
        self.wait(0.05)
        self.atv.type_reset()
        self.gate.set()
        self.wait(0.3)
        self.assertEqual(tv.sent, [])

    def test_nothing_old_goes_once_the_link_is_back(self):
        tv = self.tv()
        self.gate = threading.Event()
        with mock.patch.object(A.ATV, "STALE_PRESS", 0.2):
            self.atv.type_to(HOST, "old")
            self.atv.text(HOST, "old line")
            self.wait(0.5)
            self.gate.set()
            self.wait(0.3)
        self.assertEqual(tv.sent, [])

    def test_a_line_sent_goes_though_the_window_was_left(self):
        tv = self.tv()
        self.atv.text(HOST, "a line")
        self.atv.type_left()
        self.wait(0.3)
        self.assertEqual(tv.sent, [("text", "a line")])

    def test_the_last_tvs_text_is_not_the_next_ones(self):
        tv = self.tv()
        tv.disconnect = lambda: None
        tv.open_field("on A")
        settle(self.atv)
        self.atv.switch("192.0.2.20")
        self.wait(0.1)
        self.assertEqual((self.atv._have, self.atv._fld, self.atv._want), ("", None, None))
        self.assertIsNone(self.fields[-1])

    def test_nothing_typed_is_written_down(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            for how in ("echo", "silent", "masked"):
                self.tv(how)
                self.atv.type_to(HOST, "pa55word")
                settle(self.atv)
                self.atv.text(HOST, "pa55word")
                self.wait(0.1)
        self.assertNotIn("pa55", out.getvalue())


class OnPanel(M.PanelTest):
    def setUp(self):
        super().setUp()
        self.s = s = self.panel.state
        s.devices = [{"ip": HOST, "name": "Hall", "model": "Google TV"}, {"ip": "192.0.2.20", "name": "Kitchen", "model": "Google TV"}]
        s.atv.connect = lambda *a, **k: None
        s.check_online = lambda *a, **k: None
        s.select_device(dict(s.devices[0]))
        self.live, self.calls = True, []
        for name, value in (("_atv_types", lambda st: self.live), ("tv_paired", property(lambda st: True)),
                            ("tv_text", lambda st, t, whole=False: self.calls.append(("line", t)))):
            p = mock.patch.object(A.State, name, value)
            p.start()
            self.addCleanup(p.stop)
        s.atv.type_to = lambda h, t: self.calls.append(("to", h, t))
        s.atv.type_key = lambda h, c: self.calls.append(("key", h, c))
        self.panel.show()
        self.panel.activateWindow()
        QTest.qWait(150)
        self.panel.sync()
        self.e = self.panel.type_edit

    def keys(self, text):
        for ch in text:                                         # QTest knows only Latin
            for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
                TT.APP.sendEvent(self.e, QKeyEvent(kind, ord(ch.upper()), Qt.KeyboardModifier.NoModifier, ch))

    def test_holding_enter_is_one_enter(self):
        self.panel._show_type()
        self.keys("cat")
        for rep in (False, True, True):
            TT.APP.sendEvent(self.e, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier, "\r", rep))
        self.assertEqual([c for c in self.calls if c[0] == "key"], [("key", HOST, 66)])

    def test_ime_only_what_is_finished_goes(self):
        self.panel._show_type()
        TT.APP.sendEvent(self.e, QInputMethodEvent("にほ", []))
        self.assertEqual(self.calls, [])
        self.panel._tv_field({"value": "x", "password": False, "want": None, "settled": True})     # must not break it off
        ev = QInputMethodEvent("", [])
        ev.setCommitString("日本")
        TT.APP.sendEvent(self.e, ev)
        self.assertEqual(self.calls, [("to", HOST, "日本")])

    def test_backspace_takes_a_whole_emoji(self):
        self.panel._show_type()
        e, back, no, ctrl = self.e, Qt.Key.Key_Backspace, Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ControlModifier
        for sign in (FAMILY, THUMB, FLAG, KEYCAP, "❤\ufe0f", "👍"):
            e.setText("")
            e.insert(f"🎄a{sign}b")
            QTest.keyClick(e, Qt.Key.Key_Left)
            QTest.keyClick(e, back)
            self.assertEqual((e.text(), e.before()), ("🎄ab", "🎄a"), ascii(sign))
            self.assertEqual(self.calls[-1], ("to", HOST, "🎄ab"))
            e.undo()
            self.assertEqual(e.text(), f"🎄a{sign}b")
        e.setText("")
        e.insert("e\u0301")
        QTest.keyClick(e, back)
        self.assertEqual(e.text(), "e")                         # an accent goes alone, there and here
        e.setText("one two" + FAMILY)
        e.setSelection(3, 4)
        QTest.keyClick(e, back)
        self.assertEqual(e.text(), "one" + FAMILY)              # a selection: just that
        e.setText("one two")
        QTest.keyClick(e, back, ctrl)
        self.assertEqual(e.text(), "one ")                      # Ctrl: the word
        e.setText("")
        QTest.keyClick(e, back, no)
        self.assertEqual(e.text(), "")

    def test_the_caret_stays(self):
        self.panel._show_type()
        self.keys("abcdef")
        self.e.setCursorPosition(2)
        self.panel._tv_field({"value": "abcdeF", "password": False, "want": None, "settled": True})
        self.assertEqual((self.e.text(), self.e.cursorPosition()), ("abcdeF", 2))

    def test_a_pasted_line_break_presses_nothing(self):
        self.panel._show_type()
        TT.APP.clipboard().setText("one\ntwo\n")
        self.e.paste()
        self.assertEqual(self.calls, [("to", HOST, "one two")])
        self.assertEqual(self.e.text(), "one two")

    def test_another_tv_ends_it(self):
        self.panel._show_type()
        self.keys("abc")
        self.s.select_device(dict(self.s.devices[1]))
        self.panel.sync()
        self.assertEqual((self.e.isHidden(), self.e.text()), (True, ""))

    def test_the_closed_panel_forgets_the_text(self):
        self.panel._show_type()
        self.keys("abc")
        self.panel.hide()
        QTest.qWait(50)
        self.assertEqual((self.e.isHidden(), self.e.text()), (True, ""))

    def test_the_link_broke_the_line_does_not_go_again(self):
        self.panel._show_type()
        self.keys("abc")
        self.s.atv.cut.emit()
        self.live = False                                      # ADB stands in for the remote now
        QTest.keyClick(self.e, Qt.Key.Key_Return)
        self.assertEqual([c for c in self.calls if c[0] == "line"], [])

    def test_letters_for_the_field_drive_nothing(self):
        self.panel._show_type()
        with mock.patch.object(A.State, "tv_key") as key:
            self.keys("wasd цфыв 123")
            for k in (Qt.Key.Key_Left, Qt.Key.Key_Home, Qt.Key.Key_End, Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
                QTest.keyClick(self.e, k)
            key.assert_not_called()
        self.assertEqual(self.calls[-1], ("to", HOST, self.e.text()))

    def test_a_tv_without_text_says_so(self):
        with mock.patch.object(A.State, "tv_takes_text", lambda s: False):
            self.live = False
            self.panel._show_type()
            self.assertIn("не принимает текст", self.panel.type_note.text())

    def test_who_gets_it_and_the_way_out(self):
        self.panel._show_type()
        self.assertTrue(self.panel.type_head.isVisibleTo(self.panel))
        self.assertEqual(self.panel.type_name.full if hasattr(self.panel.type_name, "full") else self.panel.type_name.text(), "Hall")
        self.panel._escape()
        self.assertTrue(self.e.isHidden() and self.panel.type_head.isHidden())

    def test_a_password_is_dots_here_too(self):
        self.panel._show_type()
        self.panel._tv_field({"value": "pa55", "password": True, "want": None, "settled": True})
        self.assertEqual(self.e.echoMode(), self.e.EchoMode.Password)
        self.panel._hide_type()
        self.assertEqual(self.e.echoMode(), self.e.EchoMode.Normal)


for _n in dir(M.PanelTest):                                     # the panel's own tests run in test_motion
    if _n.startswith("test_") and _n not in OnPanel.__dict__:
        setattr(OnPanel, _n, None)


class Others(unittest.TestCase):
    def test_adb_percent_s_is_not_a_space(self):
        s = types.SimpleNamespace(ip=HOST, bg=lambda fn, done: done(fn(), None), _set=mock.Mock(), _say_for=mock.Mock(), _own_job=None)
        with mock.patch.object(A, "adb_cmd", return_value=types.SimpleNamespace(returncode=0, stdout="", stderr="")) as adb:
            A.State._adb_text(s, "50%sale it's")
        typed = "".join(self.android(c.args[1][3]) for c in adb.call_args_list if c.args[1][1] == "input")
        self.assertEqual(typed, "50%sale it's")

    @staticmethod
    def android(arg):
        import shlex
        return shlex.split(arg)[0].replace("%s", " ")           # what `input text` makes of it

    def test_text_is_not_kept_for_a_link_that_is_down(self):
        import fling_samsung as SV
        hub = types.SimpleNamespace(_quiet=False, _net=lambda: None, samsung=mock.Mock(), _hold=mock.Mock(), _reconnect=mock.Mock())
        hub.samsung.text.return_value = False
        self.assertIs(SV.Hub.text(hub, "secret"), False)
        hub._hold.assert_not_called()
        hub._reconnect.assert_called_once()

    def test_roku_stops_when_another_tv_is_chosen(self):
        import fling_nettv as NT
        r = NT.make_remotes({}, lambda *a: None)["roku"]
        self.addCleanup(r.close)
        sent = []

        def http(method, url, body=None, **k):
            sent.append(url)
            if len(sent) == 2:
                r._gen += 1                                     # what connect_to(another TV) does first
            return b""
        with mock.patch.object(NT, "http", http):
            r.tv = {"ip": HOST, "kind": "roku"}
            r.text("abcdef")
            end = time.time() + 1
            while time.time() < end:
                TT.APP.processEvents()
        self.assertEqual(len(sent), 2)


if __name__ == "__main__":
    unittest.main()
