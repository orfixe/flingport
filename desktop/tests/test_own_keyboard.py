# SPDX-License-Identifier: MIT
"""Apps with a keyboard of their own (YouTube, Kinopoisk). The TVs are stand-ins: YouTube behaves as measured on a
real box (both counters 0, Cyrillic swallowed, signs mangled, a DEL on the empty line closes it), Kinopoisk's screens
are made up as uiautomator would give them and were NOT measured.
Run: python -m unittest discover -s desktop/tests"""
import contextlib
import io
import os
import shlex
import subprocess
import sys
import time
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit
from xml.sax.saxutils import quoteattr

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
import test_tv_typing as TT  # noqa: E402
from test_tv_typing import HOST, RemoteMessage  # noqa: E402
from PyQt6.QtCore import QEvent, Qt  # noqa: E402
from PyQt6.QtGui import QKeyEvent  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

A = TT.A
YT, KP = "com.google.android.youtube.tv", "ru.kinopoisk.tv"
HARD = """где "мой" & дом's $HOME `id` ; х"""


def setUpModule():
    """The texts looked for here are the Russian ones, whatever this computer speaks."""
    p = mock.patch.object(M.F, "LANG", "ru")
    p.start()
    unittest.addModuleCleanup(p.stop)


class OwnTV:
    """An app with its own keyboard behind the paired remote, as measured in YouTube for TV."""
    def __init__(self, atv, app=YT):
        self.atv, self.current_app = atv, app
        self.text, self.sent, self.links, self.closed, self.field = "", [], [], False, False
        self._remote_message_protocol = object()
        self.volume_info, self.is_on = None, True

    def send_text(self, s):
        self.sent.append(("text", s))
        if self.field:
            self.text += s
            self.tell()
            return
        self.text += "".join(c for c in s.lower().translate({45: "½", 46: "¾", 38: "7"}) if ord(c) < 256)

    def send_key_command(self, code, direction=None):
        self.sent.append(("key", int(code)))
        if int(code) == 67:
            self.closed |= not self.text
            self.text = self.text[:-1]
            if self.field:
                self.tell()

    def send_launch_app_command(self, link):
        self.links.append(link)

    def tell(self):
        m = RemoteMessage()
        st = m.remote_ime_show_request.remote_text_field_status
        st.value, st.counter_field = self.text, 5
        self.atv.loop.call_soon_threadsafe(self.atv._field_msg, self._remote_message_protocol, m)

    def front(self, app, field=None):
        """What the TV sends when an app comes forward: with no field both counters are 0."""
        self.current_app = app
        m = RemoteMessage()
        ki = m.remote_ime_key_inject
        ki.app_info.app_package = app
        ki.text_field_status.value = ""
        if field is not None:
            ki.app_info.counter = ki.text_field_status.counter_field = 3
            ki.text_field_status.value = self.text = field
            self.field = True

        def run():
            if hasattr(self.atv, "_fronted"):
                self.atv._fronted(app)
            self.atv._field_msg(self._remote_message_protocol, m)
        self.atv.loop.call_soon_threadsafe(run)


class Board:
    """A TV's shell with an app that draws its own keyboard, as uiautomator would show it."""
    RU, EN, NUM = "абвгдежзийклмнопрстуфхцчшщъыьэюя", "abcdefghijklmnopqrstuvwxyz", "1234567890-.,"

    def __init__(self, pages, page, touch=True, child=False, upper=False, space="пробел", pkg=KP, switches=None):
        self.pages, self.page, self.touch, self.child, self.upper, self.space = pages, page, touch, child, upper, space
        self.pkg, self.password, self.extra, self.typed, self.commands, self.at = pkg, False, "", "", [], 0
        self.switches = switches or {"en": "ENG", "ru": "РУС", "123": "?123"}
        self.leave_after = self.stuck = None
        self.shown = self.unread = False

    def keys(self):
        cells = list(self.pages[self.page]) + [self.switches[p] for p in self.pages if p != self.page] + ([self.space] if self.space else [])
        return [(c, (100 + i % 8 * 100, 300 + i // 8 * 100)) for i, c in enumerate(cells)]

    def xml(self):
        out = [f'<node class="V" text="" bounds="[0,0][1920,1080]" clickable="false" focusable="false">'
               f'<node class="T" text="Поиск фильмов" bounds="[100,50][700,120]"/>{self.extra}']
        if self.shown:
            out.append(f'<node class="T" text={quoteattr(self.typed)} bounds="[100,150][700,220]"/>')
        for i, (c, (x, y)) in enumerate(self.keys()):
            c = c.upper() if self.upper and len(c) == 1 else c
            box = f'bounds="[{x},{y}][{x + 90},{y + 90}]"'
            on = f'focused="{str(i == self.at).lower()}" clickable="{str(self.touch).lower()}" focusable="true"'
            out.append(f'<node class="K" text="" {on} {box}><node class="T" text={quoteattr(c)} bounds="[{x + 20},{y + 20}][{x + 70},{y + 70}]"/></node>'
                       if self.child else f'<node class="K" text={quoteattr(c)} content-desc={quoteattr(c)} {on} {box}/>')
        if self.password:
            out.append('<node class="E" text="" password="true" bounds="[0,900][100,950]"/>')
        return "<?xml version='1.0' ?><hierarchy rotation=\"0\">" + "".join(out) + "</node></hierarchy>"

    def hit(self, i):
        c = self.keys()[i][0]
        back = {v: k for k, v in self.switches.items() if k != self.page}
        if c in back:
            self.page, self.at = back[c], 0
        else:
            self.typed += " " if c == self.space else c

    def __call__(self, command, timeout=12):
        self.commands.append(command)
        first = command.split(";")[0].split()
        if "uiautomator" in command:
            return 0, self.window() + ("ERROR: could not get idle state." if self.unread
                                       else self.xml() + "UI hierchary dumped") + "\n" + self.window()
        if first[:2] == ["input", "tap"]:
            x, y = int(first[2]), int(first[3])
            if self.touch:
                for i, (_, (kx, ky)) in enumerate(self.keys()):
                    if kx <= x <= kx + 90 and ky <= y <= ky + 90:
                        self.hit(i)
                        break
        elif first[:2] == ["input", "keyevent"]:
            code, n = int(first[2]), len(self.keys())
            if code == 23:
                self.hit(self.at)
            elif not self.stuck or len(self.commands) < self.stuck:
                to = self.at + {19: -8, 20: 8, 21: -1, 22: 1}[code]
                self.at = to if 0 <= to < n else self.at
        if self.leave_after and sum("input" in c for c in self.commands) >= self.leave_after:
            self.pkg = "org.other"
        return 0, self.window()

    def window(self):
        return f"  mCurrentFocus=Window{{1a u0 {self.pkg}/{self.pkg}.Main}}\n"


ALL = {"ru": Board.RU, "en": Board.EN, "123": Board.NUM}


@unittest.skipUnless(hasattr(A, "OWN"), "no such code")
class Presses(unittest.TestCase):
    def press(self, b, line, **kw):
        p = A.OWN.Presser(b, KP, sleep=lambda s: None, **kw)
        try:
            return p.line(line), p
        except A.OWN.Halt as e:
            return str(e), p

    def test_russian_by_touch(self):
        for child in (False, True):
            for upper in (False, True):
                b = Board({"ru": Board.RU}, "ru", child=child, upper=upper)
                self.assertEqual((self.press(b, "Кино про дом")[0], b.typed), ("check", "кино про дом"))
                self.assertEqual(sum("uiautomator" in c for c in b.commands), 2)       # read once, and the result

    def test_the_screen_says_it(self):
        b = Board({"ru": Board.RU}, "ru")
        b.shown = True
        self.assertEqual(self.press(b, "кино")[0], "done")

    def test_layouts_and_digits(self):
        for start in ALL:
            for touch in (True, False):
                b = Board(ALL, start, touch=touch)
                self.assertEqual((self.press(b, "дом 2 top")[0], b.typed), ("check", "дом 2 top"), (start, touch))

    def test_one_key_goes_round_the_layouts(self):
        b = Board({"ru": Board.RU, "en": Board.EN}, "en", switches={"ru": "🌐", "en": "🌐"})
        self.assertEqual((self.press(b, "дом")[0], b.typed), ("check", "дом"))

    def test_by_the_arrows(self):
        b = Board({"ru": Board.RU}, "ru", touch=False)
        self.assertEqual((self.press(b, "яблоко")[0], b.typed), ("check", "яблоко"))
        self.assertFalse([c for c in b.commands if "tap" in c or " 66" in c])
        arrows = [i for i, c in enumerate(b.commands) if "keyevent" in c]
        self.assertTrue(all("uiautomator" in b.commands[i + 1] for i in arrows))       # the focus read after each

    def test_an_arrow_that_leads_nowhere(self):
        b = Board({"ru": Board.RU}, "ru", touch=False)
        b.stuck = 4                                             # from here on nothing moves
        self.assertEqual((self.press(b, "яблоко")[0], b.typed), ("still", ""))
        self.assertFalse([c for c in b.commands if "keyevent 23" in c])

    def test_no_yo(self):
        b = Board(ALL, "en")
        self.assertEqual((self.press(b, "подъём")[0], b.typed), ("letter", ""))      # before the first letter, no "е" instead
        b = Board({"ru": Board.RU + "ё"}, "ru")
        self.assertEqual((self.press(b, "подъём")[0], b.typed), ("check", "подъём"))

    def test_no_space_key(self):
        b = Board({"ru": Board.RU}, "ru", space="")
        how, p = self.press(b, "кино про")
        self.assertEqual((how, b.typed, p.no_space), ("check", "кинопро", True))

    def test_what_it_does_not_touch(self):
        twice = '<node class="K" text="к" clickable="true" bounds="[900,300][990,390]"/>'
        for change, why in (({"password": True}, "password"), ({"extra": twice}, "alike"), ({"unread": True}, "unread"),
                            ({"pkg": "org.other"}, "moved"), ({"pages": {"ru": "аб"}}, "unread")):
            b = Board({"ru": Board.RU}, "ru")
            for k, v in change.items():
                setattr(b, k, v)
            self.assertEqual((self.press(b, "кино")[0], b.typed), (why, ""))
            self.assertFalse([c for c in b.commands if "input" in c])

    def test_both_cases_of_a_letter_are_two_keys(self):
        b = Board({"ru": Board.RU}, "ru")
        b.extra = '<node class="K" text="К" clickable="true" bounds="[900,300][990,390]"/>'
        for line in ("кино", "Кино"):                           # no guess by the case
            self.assertEqual((self.press(b, line)[0], b.typed), ("alike", ""))

    def test_a_lone_letter_elsewhere_is_no_key(self):
        lone = '<node class="A" text="%s" clickable="true" bounds="[1700,40][1790,130]"/>'
        b = Board({"ru": Board.RU}, "ru")
        b.extra = lone % "К"                                    # a profile's picture
        self.assertEqual((self.press(b, "кино")[0], b.typed), ("check", "кино"))
        b = Board({"en": Board.EN}, "en")
        b.extra = lone % "к"
        self.assertEqual((self.press(b, "к")[0], [c for c in b.commands if "input" in c]), ("letter", []))

    def test_the_window_changes_midway(self):
        b = Board({"ru": Board.RU}, "ru")
        b.leave_after = 2
        self.assertEqual((self.press(b, "кинотеатр")[0], b.typed), ("moved", "ки"))
        self.assertEqual(sum("input" in c for c in b.commands), 2)

    def test_stopped_by_the_person(self):
        b = Board({"ru": Board.RU}, "ru")
        self.assertEqual((self.press(b, "кинотеатр", alive=lambda: len(b.typed) < 3)[0], b.typed), ("stopped", "кин"))

    def test_the_link(self):
        link = A.OWN.search_link(HARD)
        self.assertRegex(link, r"^https://www\.youtube\.com/results\?search_query=[\w%.~-]+$")
        self.assertEqual(parse_qs(urlsplit(link).query)["search_query"], [HARD])
        self.assertEqual(shlex.split(" ".join(A.OWN.view_args(link, YT)[1:]))[-3], link)       # through the TV's sh


class Panel(M.PanelTest):
    """From the panel's field to the TV, through the real State and ATV."""
    def setUp(self):
        super().setUp()
        self.s = s = self.panel.state
        s.devices = [{"ip": HOST, "name": "Hall", "model": "Google TV"}, {"ip": "192.0.2.20", "name": "Kitchen", "model": "Google TV"}]
        s.atv.connect = lambda *a, **k: None
        s.check_online = lambda *a, **k: None
        self.adb, self.board, self.calls = False, None, []

        def adb_cmd(ip, args, timeout=20):
            self.calls.append(args)
            rc, out = self.board(args[1]) if self.board and len(args) == 2 else (0, "")
            return subprocess.CompletedProcess(args, rc, out, "")
        for target, name, value in ((A.State, "tv_paired", property(lambda st: True)), (A.State, "adb_ok", lambda st, *a: self.adb),
                                    (A, "adb_cmd", adb_cmd), *([(A.OWN.Presser, "WAIT", 0.01)] if hasattr(A, "OWN") else [])):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        s.select_device(dict(s.devices[0]))

        async def connected(host):
            pass
        s.atv._connect = connected
        self.wait(0.05)
        self.panel.show()
        self.panel.activateWindow()
        QTest.qWait(150)
        self.panel.sync()
        self.e = self.panel.type_edit

    def wait(self, sec, until=lambda: False):
        end = time.time() + sec
        while time.time() < end and not until():
            TT.APP.processEvents()
            time.sleep(0.005)

    def tv(self, app=YT, ago=5.0):
        tv, atv = OwnTV(self.s.atv, app), self.s.atv
        atv.remote, atv.host, atv.connected = tv, HOST, True

        def run():
            if hasattr(atv, "_fronted"):
                atv._fronted(app)
                atv._front_at -= ago
        atv.loop.call_soon_threadsafe(run)
        self.wait(0.05)
        for _ in range(20):
            self.panel.activateWindow()
            self.wait(0.1, self.panel.isActiveWindow)
            self.panel._show_type()
            self.wait(0.05)
            if self.e.hasFocus():
                return tv
        self.fail("the field has no focus")

    def keys(self, text):
        for ch in text:
            TT.APP.sendEvent(self.e, QKeyEvent(QEvent.Type.KeyPress, ord(ch.upper()), Qt.KeyboardModifier.NoModifier, ch))
            self.wait(0.01)
        self.wait(0.05)

    def back(self, n=1):
        for _ in range(n):
            QTest.keyClick(self.e, Qt.Key.Key_Backspace)
        self.wait(0.05)

    def enter(self, sec=0.2):
        QTest.keyClick(self.e, Qt.Key.Key_Return)
        self.wait(0.1)
        self.wait(sec, lambda: getattr(self.s, "_own_job", 1) is None)
        self.wait(0.05)

    def note(self):
        return self.panel.type_note.text()

    def test_only_what_arrives_is_typed(self):
        tv = self.tv()
        self.keys("aBc 1")
        self.assertEqual(tv.text, "abc 1")                      # small there: harmless in a search
        self.keys("где-B")
        self.assertEqual((tv.text, self.e.text()), ("abc 1", "aBc 1где-B"))
        self.back(5)
        self.keys("2")
        self.assertEqual(tv.text, "abc 12")

    def test_never_a_delete_too_many(self):
        tv = self.tv()
        self.keys("ab")
        self.back(6)
        self.assertEqual((tv.text, tv.closed), ("", False))
        self.keys("где")
        self.back(5)
        self.assertFalse(tv.closed)
        self.keys("abc")
        self.s.tv_key(20)                                       # the focus went elsewhere
        self.wait(0.05)
        tv.text = ""
        self.back(3)
        self.assertFalse(tv.closed)
        self.keys("xyz")
        self.assertEqual(tv.text, "xyz")

    def test_enter_searches_on_youtube(self):
        tv = self.tv()
        self.keys(HARD)
        self.assertEqual(self.note(), "Enter — искать на YouTube")
        self.enter()
        self.assertEqual([parse_qs(urlsplit(x).query)["search_query"][0] for x in tv.links], [HARD])
        self.assertNotIn(("key", 66), tv.sent)
        self.assertEqual((self.note(), self.e.text()), ("Проверьте на экране ТВ.", HARD))

    def test_latin_searches_too(self):
        tv = self.tv()
        self.keys("cats")
        self.enter()
        self.assertEqual((len(tv.links), ("key", 66) in tv.sent), (1, False))

    def test_the_paired_remote_opens_it_even_with_adb(self):
        self.adb = True                                         # the way proven on a real box
        tv = self.tv()
        self.keys("кино")
        self.calls.clear()
        self.enter()
        self.assertEqual((len(tv.links), [c for c in self.calls if "am" in c]), (1, []))

    def test_kinopoisk_presses_the_letters(self):
        self.adb, self.board = True, Board(ALL, "en")
        tv = self.tv(KP, ago=0)
        self.keys("top дом")
        self.assertEqual(tv.text, "top ")
        self.enter(3)
        self.assertEqual((tv.text + self.board.typed, self.note()), ("top дом", "Проверьте на экране ТВ."))
        self.enter()                                            # a second Enter types nothing twice
        self.assertEqual(self.board.typed, "дом")
        self.assertEqual((tv.links, ("key", 66) in tv.sent), ([], False))

    def test_kinopoisk_without_adb_keeps_the_line(self):
        tv = self.tv(KP, ago=0)
        self.keys("кино")
        self.enter()
        self.assertIn("таких букв и знаков оно с пульта не принимает", self.note())
        self.assertEqual((self.e.text(), tv.sent), ("кино", []))

    def test_a_screen_that_cannot_be_read(self):
        self.adb, self.board = True, Board(ALL, "ru")
        self.board.unread = True
        self.tv(KP)
        self.keys("кино")
        self.enter(2)
        self.assertIn("не удалось прочитать", self.note())
        self.assertEqual(self.e.text(), "кино")

    def test_leaving_the_field_stops_the_pressing(self):
        real = Board(ALL, "ru")
        self.adb, self.board = True, lambda c, t=12: (time.sleep(0.05), real(c))[1]
        self.tv(KP)
        self.keys("кинотеатр")
        QTest.keyClick(self.e, Qt.Key.Key_Return)
        self.wait(3, lambda: real.typed)
        self.panel._hide_type()
        self.wait(0.15)
        n = len(real.typed)
        self.wait(0.4)
        self.assertEqual(len(real.typed), n)
        self.assertTrue(0 < n < 9)

    def test_a_tv_that_never_tells_of_fields(self):
        """Its silence says nothing about the app in front: typed as in 1.0.0, Enter too."""
        tv = self.tv("org.example.tv", ago=5)
        self.keys("где")
        self.wait(3, lambda: "".join(x for k, x in tv.sent if k == "text") == "где")
        self.assertEqual(("".join(x for k, x in tv.sent if k == "text"), self.note()), ("где", ""))
        self.enter()
        self.assertIn(("key", 66), tv.sent)

    def test_a_field_reported_late(self):
        tv = self.tv("org.example.tv", ago=5)
        tv.atv._speak.add(tv.atv.host)                      # it told of one in another app
        self.keys("abc где")
        self.assertEqual(tv.text, "abc ")
        tv.front("org.example.tv", field="abc ")
        self.wait(1.0)
        self.assertEqual((tv.text, self.e.text()), ("abc где", "abc где"))
        self.keys("!")
        self.wait(0.3)
        self.assertEqual(tv.text, "abc где!")
        self.enter()
        self.assertIn(("key", 66), tv.sent)

    def test_just_connected_it_waits_for_the_first_word(self):
        tv = self.tv("org.example.tv", ago=0)
        self.keys("где")
        self.assertEqual(tv.sent, [])
        tv.front("org.example.tv", field="")
        self.wait(1.2)
        self.assertEqual((tv.text, tv.sent), ("где", [("text", "где")]))

    def test_another_app(self):
        tv = self.tv()
        self.keys("abc")
        tv.front(KP)
        self.wait(0.1)
        tv.text = ""
        self.back(3)
        self.assertEqual((tv.closed, tv.text), (False, ""))

    def test_the_bridge_and_scenes(self):
        tv = self.tv(KP)
        self.assertIs(self.s.tv_text("кино"), False)
        self.assertIn("не принимает", self.s.last_error)
        tv.front(YT)
        self.wait(0.1)
        self.assertIsNot(self.s.tv_text("кино"), False)
        self.wait(0.2)
        self.assertEqual((len(tv.links), tv.sent, self.s.text_went), (1, [], "check"))

    def test_live_opens_no_search(self):
        tv = self.tv()
        self.s.tv_text("ф", live=True)
        self.wait(0.2)
        self.assertEqual((tv.links, tv.sent), ([], []))
        self.assertIn("Ввести текст", self.s.last_error)

    def test_over_adb_alone(self):
        self.adb = True
        said = "  mCurrentFocus=Window{1 u0 %s/.Main}\n    mInputShown=false\n      inputType=0x0 imeOptions=0x0\n"
        with mock.patch.object(A.State, "tv_paired", property(lambda st: False)):
            self.board = lambda c: (0, said % YT)
            self.s.tv_text("кино")
            self.wait(1.0, lambda: any("am" in c for c in self.calls))
            self.wait(0.1)
            self.assertTrue(any("am" in c and "search_query" in c[-3] for c in self.calls))
            keys = Board(ALL, "ru")
            self.board = lambda c: (0, said % KP) if "input_method" in c else keys(c)
            self.s.tv_text("кино")
            self.wait(2.0, lambda: keys.typed == "кино")
            self.assertEqual(keys.typed, "кино")

    def test_nothing_typed_is_written_down(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.tv()
            self.keys("тайна")
            self.enter()
            self.adb, self.board = True, Board(ALL, "ru")
            self.board.unread = True
            self.tv(KP)
            self.keys("тайна")
            self.enter(2)
        self.assertNotIn("тайна", out.getvalue())
        self.assertNotIn("search_query", out.getvalue())
        self.assertNotIn("тайна", self.s.last_error or "")


for _n in dir(M.PanelTest):                                     # the panel's own tests run in test_motion
    if _n.startswith("test_") and _n not in Panel.__dict__:
        setattr(Panel, _n, None)


if __name__ == "__main__":
    unittest.main()
