# SPDX-License-Identifier: MIT
"""Mini apps without a mouse: Tab goes into a card's page and comes out of it, Enter presses once, Esc leaves,
and a text field there keeps every key from the TV. The page here is a stand-in that answers as
runtime/flingport.js does; the real one in the real web view is widget_keys.py (test_widget_engine)."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_mini as MINI  # noqa: E402
import test_miniapp_sleep as SL  # noqa: E402
import test_motion as M  # noqa: E402
from PyQt6.QtCore import QEvent, Qt, QTimer  # noqa: E402
from PyQt6.QtGui import QKeyEvent  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QLineEdit, QPlainTextEdit, QWidget  # noqa: E402

import fling_access as A  # noqa: E402
import fling_widgetkeys as WK  # noqa: E402
import fling_widgetui as U  # noqa: E402
import fling_widgets as W  # noqa: E402

F, APP = M.F, M.APP
Key = Qt.Key
TAB, ENTER, SPACE, ESC, LEFT, RIGHT = 0x09, 0x0D, 0x20, 0x1B, 0x25, 0x27
KEYS, SLEEP = "MMM-FlingPortKeys", "MMM-FlingPortSleep"


class FakeView(QWidget):
    """A page with these controls. `silent`: it hangs."""
    kinds = {KEYS: ["button", "button"], SLEEP: ["text", "range"]}

    def __init__(self, page):
        super().__init__()
        self.card, self.stops = page.card, self.kinds[page.record["module"]]
        self.at, self.did, self.asked, self.open_, self.silent, self.focus_ = None, [], [], False, False, False

    def start(self):
        self.card.loaded(True)

    def stop(self):
        pass

    def take_keys(self):
        self.focus_ = True

    def give_keys(self):
        self.focus_ = False

    def has_keys(self):
        return self.focus_

    def run(self, js, done=None):
        if self.silent:
            return
        say = done or (lambda got: None)
        self.asked.append(js)
        if m := re.search(r"&&__flingportPress\('?\"?(\w+)", js):
            self.did.append((self.at, m[1]))
        elif "__flingportEscape" in js:
            was, self.open_ = self.open_, False
            say(json.dumps(was))
        elif js == "document.hasFocus()":
            say(json.dumps(self.focus_))
        elif "__flingportTab" in js:
            back, enter, *off = re.findall(r"true|false", js)
            back, enter = back == "true", enter == "true"
            n = len(self.stops)
            at = (n if back else -1) if enter or self.at is None else self.at
            at += -1 if back else 1
            self.at = at if not off and 0 <= at < n else None
            say(json.dumps("" if self.at is None else self.stops[self.at]))


class FakeEngine(U.Engine):
    wrong = None

    def problem(self):
        return self.wrong

    def make_view(self, page):
        return FakeView(page)

    def idle(self):
        pass


class CardKeys(MINI.Mini):
    for _n in [n for n in dir(MINI.Mini) if n.startswith("test_")]:
        locals()[_n] = None
    del _n

    def setUp(self):
        F.install_focus_ring(APP)
        super().setUp()
        self.st.conf["compact"] = False
        self.sent = []
        S = F.State
        for p in (mock.patch.object(S, "remote_ready", property(lambda s: True)),
                  mock.patch.object(F.P, "force_foreground", lambda h: True),
                  *(mock.patch.object(S, n, lambda s, *a, n=n, **k: self.sent.append((n, *a)))
                    for n in ("tv_key", "tv_text", "tv_typed", "open_on_tv", "toggle_play", "seek") if hasattr(S, n))):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: F.install_focus_ring(APP).hide())
        SL.as_pages(self)
        p = self.panel
        self.cards = p.widgets
        self.cards.engine = FakeEngine(self.cards.library)
        for r in list(self.cards.library.records):
            self.cards.library.remove(r["module"])
        for name in (KEYS, SLEEP):
            path = next(b for b in W.bundled() if os.path.basename(b) == name)
            pkg = W.Package(W.read_package(path))
            self.cards.library.install(pkg, pkg.permissions, [], start=W.bundled_start(path, "ru"))
        self.st.changed.emit()
        p.show()
        p.sync()
        QTest.qWait(80)
        self.one, self.two = (self.cards.cards[n] for n in (KEYS, SLEEP))
        for c in (self.one, self.two):
            c.start()
        QTest.qWait(30)
        for c in (self.one, self.two):
            self.assertTrue(c.view in A.controls(p), (p._side, c.fit, c.problem, c.there, c.isVisible(), c.view.isVisible(),
                                                     self.cards.isVisible(), p.side.isVisible(), p._w_want))
        self.hook = mock.Mock(KEYS=F.P.RemoteKeyHook.KEYS, TEXT=F.P.RemoteKeyHook.TEXT, active=True)

    def press(self, *vks, shift=False, repeat=False):
        for vk in vks:
            self.panel._hook_key(vk, shift, repeat)

    def into(self, card):
        for _ in range(200):
            if A.current(self.panel) is card.view:
                return
            self.press(TAB)
        self.fail("Tab never came to the card")

    def test_tab_goes_through_and_round(self):
        self.two.view.stops = ["button", "range"]            # in a text field Tab is the browser's own: see below
        p, all_ = self.panel, A.controls(self.panel)
        seen = []
        for _ in range(len(all_) + 2):                       # two pages of two controls: one step more in each
            self.press(TAB)
            seen.append((A.current(p), getattr(A.current(p), "at", None)))
        want = [(w, i) for w in all_ for i in (range(2) if w in (self.one.view, self.two.view) else [None])]
        self.assertEqual(seen, want)
        self.press(TAB)
        self.assertIs(A.current(p), all_[0])
        self.press(TAB, shift=True)
        back = [(A.current(p), getattr(A.current(p), "at", None))]
        for _ in want[1:]:
            self.press(TAB, shift=True)
            back.append((A.current(p), getattr(A.current(p), "at", None)))
        self.assertEqual(back, want[::-1])
        self.assertEqual(self.sent, [])

    def test_enter_and_space_press_once_and_the_arrows_are_the_tvs(self):
        self.into(self.one)
        self.press(ENTER)
        self.press(*[ENTER] * 5, repeat=True)                # held
        self.press(SPACE)
        self.assertEqual(self.one.view.did, [(0, "Enter"), (0, "Enter")])
        self.assertEqual(self.sent, [])
        self.press(LEFT)
        self.assertEqual(self.sent, [("tv_key", F.KEY["left"])])

    def test_arrows_move_a_slider_of_the_page(self):
        self.into(self.two)
        self.two.set_typing(False)
        self.press(TAB)
        self.assertEqual(self.two.view.at, 1)
        self.press(RIGHT, LEFT)
        self.assertEqual(self.two.view.did, [(1, "ArrowRight"), (1, "ArrowLeft")])
        self.assertEqual(self.sent, [])

    def test_escape_closes_what_is_open_then_leaves_then_the_panel(self):
        self.into(self.one)
        self.one.view.open_ = True
        self.press(ESC)
        self.assertIs(A.current(self.panel), self.one.view)
        self.press(ESC)
        self.assertIsNone(A.current(self.panel))
        self.assertIsNone(self.one.view.at)                  # its mark went too
        self.assertTrue(self.panel.isVisible())
        self.press(ESC)
        self.assertFalse(self.panel.isVisible())

    def test_a_page_that_hangs_is_no_trap(self):
        self.one.view.silent = True
        for _ in range(200):
            if self.one.walking is not None:
                break
            self.press(TAB)
        QTest.qWait(WK.WAIT + 80)
        self.assertIsNotNone(A.current(self.panel))
        self.assertIsNot(A.current(self.panel), self.one.view)

    def test_a_late_answer_does_not_take_the_focus_back(self):
        self.one.view.silent = True
        for _ in range(200):
            if self.one.walking is not None:
                break
            self.press(TAB)
        A.leave(self.panel)
        QTest.qWait(WK.WAIT + 80)
        self.assertIsNone(A.current(self.panel))

    def test_nothing_typed_in_a_page_reaches_the_tv(self):
        p = self.panel
        p._keyhook = self.hook
        self.into(self.two)
        self.assertTrue(self.two.typing)
        self.assertTrue(self.two.view.focus_)                # the page has the keyboard itself
        self.assertFalse(self.hook.active)                   # and the key hook lets every key through to it
        for k, text in ((Key.Key_W, "w"), (Key.Key_A, "a"), (Key.Key_S, "s"), (Key.Key_D, "d"), (Key.Key_W, "ц"),
                        (Key.Key_A, "ф"), (Key.Key_S, "ы"), (Key.Key_D, "в"), (Key.Key_Space, " "), (Key.Key_Left, ""),
                        (Key.Key_Up, ""), (Key.Key_Return, "\r"), (Key.Key_Backspace, "\b"), (Key.Key_Home, ""),
                        (Key.Key_1, "1"), (Key.Key_Tab, "\t")):
            e = QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier, text)
            self.assertFalse(p.eventFilter(self.two.view, e), text)     # PyQt6-WebEngine: the page's own event
            self.assertFalse(p._handle_key(e), text)
        self.assertEqual(self.sent, [])
        self.press(ESC)                                      # out of the field, the panel stays
        self.assertFalse(self.two.typing)
        self.assertFalse(self.two.view.focus_)
        self.assertTrue(p.isVisible())
        self.assertTrue(self.hook.active)

    def test_the_page_says_when_a_field_has_the_keyboard(self):
        self.two.message('[1,"typing","{\\"on\\":true}"]')   # it hasn't: a module can't take the TV's keys by saying so
        self.assertFalse(self.two.typing)
        self.two.view.focus_ = True                          # a click into the field
        self.two.message('[2,"typing","{\\"on\\":true}"]')
        self.assertTrue(self.two.typing)
        all_ = A.controls(self.panel)
        self.two.message('[3,"leave","{\\"back\\":false}"]')     # Tab at the page's last control
        self.assertFalse(self.two.typing)
        self.assertIs(A.current(self.panel), all_[(all_.index(self.two.view) + 1) % len(all_)])
        A.leave(self.panel)
        self.two.message('[4,"leave","{\\"back\\":false}"]')     # the page has no keyboard now: nothing to leave
        self.assertIsNone(A.current(self.panel))

    def test_a_card_that_stops_gives_the_keyboard_back(self):
        self.into(self.two)
        self.two.stop()
        self.assertFalse(self.two.typing)
        self.assertIsNone(A.current(self.panel))
        self.press(LEFT)
        self.assertEqual(self.sent, [("tv_key", F.KEY["left"])])

    def test_the_field_that_never_got_the_keyboard(self):
        with mock.patch.object(FakeView, "take_keys", lambda s: None):
            self.into(self.two)
            QTest.qWait(WK.WAIT + 80)
        self.assertFalse(self.two.typing)                    # the keys are not nobody's

    def test_without_a_web_view_the_buttons_are_the_panels(self):
        for c in (self.one, self.two):
            c.stop()
        self.cards.engine.wrong = ("Нет WebView2", "Установить", lambda: None)
        self.cards._eval()
        self.one.start()
        QTest.qWait(30)
        b = next(w for w in A.controls(self.panel) if self.one.plain.isAncestorOf(w))
        for _ in range(200):
            self.press(TAB)
            if A.current(self.panel) is b:
                break
        self.assertIs(A.current(self.panel), b)
        self.assertTrue(b.accessibleName())
        with mock.patch("fling_widgetplain.run") as run:
            b.clicked.disconnect()
            b.clicked.connect(lambda: run())
            self.press(ENTER)
            self.press(ENTER, ENTER, repeat=True)
            self.press(SPACE)
        self.assertEqual(run.call_count, 2)
        self.press(ESC)
        self.assertTrue(self.panel.isVisible())


class Quiet(unittest.TestCase):
    """"Quieter" as an ordinary button: the level to go back to is the TV's own, and outlives a restart."""

    def setUp(self):
        import fling_widgetplain as PL
        import fling_widgettv as TV
        self.PL, self.TV = PL, TV
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        self.level, self.tv, self.sent = 42, "a", []
        lib = SimpleNamespace(store_file=lambda name: os.path.join(root, "store.json"))
        self.card = SimpleNamespace(cards=SimpleNamespace(state=SimpleNamespace(device={"ip": "1"}), library=lib), _own=lambda lib: False,
                                    record={"module": KEYS, "permissions": ["state", "volume"], "config": {}})
        case = self

        class Link:
            def __init__(self, s, card): pass
            def tv_id(self): return case.tv

            def volume(self, v, done):
                case.sent.append(v)
                case.level = v
                done(None)
        for p in (mock.patch.object(U, "AppLink", Link), mock.patch.object(TV, "lasting", lambda s: "key " + self.tv),
                  mock.patch.object(TV, "tv_id", lambda s: self.tv), mock.patch.object(TV, "can", lambda s: {"keys": [], "volume": True, "launch": False}),
                  mock.patch.object(TV, "sound", lambda s: {"level": self.level, "max": 100, "muted": None, "of": None})):
            p.start(); self.addCleanup(p.stop)

    def press(self):
        """Each press reads the file anew, as after a restart."""
        self.sent.clear()
        self.PL.run(self.card, [{"quiet": 10}])
        return list(self.sent)

    def back(self):
        return self.PL.lowered(self.card.cards.state, self.PL._store(self.card))

    def test_the_same_key_after_a_restart_and_another_tv_between(self):
        self.assertEqual(self.press(), [10])
        self.tv, self.level = "b", 30
        self.assertIsNone(self.back())
        self.assertEqual(self.press(), [10])
        self.tv = "a"
        self.assertEqual(self.back()["level"], 42)
        self.assertEqual(self.press(), [42])
        self.assertIsNone(self.back())
        self.tv, self.level = "b", 10
        self.assertEqual(self.press(), [30])

    def test_a_level_set_by_other_means_drops_it(self):
        self.press()
        self.back()                                          # the TV told 10
        self.level = 25
        self.assertIsNone(self.back())
        self.level = 10
        self.assertIsNone(self.back())                       # for good

    def test_it_never_makes_louder(self):
        self.level = 6
        self.assertEqual(self.press(), [])
        self.assertIsNone(self.back())


class Forms(CardKeys):
    """The windows about a card: what is typed there stays there."""
    for _n in [n for n in dir(CardKeys) if n.startswith("test_")]:
        locals()[_n] = None
    del _n

    def type_in(self, dlg):
        self.addCleanup(dlg.deleteLater)
        dlg.show()
        QTest.qWait(20)
        fields = [w for c in (QLineEdit, QPlainTextEdit) for w in dlg.findChildren(c) if w.isVisible() and w.isEnabled()]
        for w in fields:
            w.setFocus()
            for k, ch in ((Key.Key_W, "w"), (Key.Key_A, "a"), (Key.Key_W, "ц"), (Key.Key_A, "ф"), (Key.Key_S, "ы"),
                          (Key.Key_D, "в"), (Key.Key_Space, " "), (Key.Key_M, "m"), (Key.Key_1, "1")):
                APP.sendEvent(w, QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier, ch))
            for k in (Key.Key_Left, Key.Key_Up, Key.Key_Home, Key.Key_End, Key.Key_Backspace):
                QTest.keyClick(w, k)
            QTest.keyClick(w, Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        return fields

    def test_nothing_typed_in_a_form_reaches_the_tv(self):
        import fling_miniforms as MF
        lib = self.cards.library
        for form, name in ((MF.form_for(KEYS), KEYS), (U.SetupDialog, KEYS), (U.WifiDialog, KEYS)):
            dlg = form(lib, lib.get(name), self.panel)
            if form is U.SetupDialog:
                dlg._show_raw()
            fields = self.type_in(dlg)
            self.assertTrue(fields, form.__name__)
            text = "".join(w.text() if isinstance(w, QLineEdit) else w.toPlainText() for w in fields)
            self.assertIn("ц", text, form.__name__)
            dlg.hide()
        self.assertEqual(self.sent, [])

    def test_a_held_enter_does_not_save(self):
        lib = self.cards.library
        dlg = U.SetupDialog(lib, lib.get(KEYS), self.panel)
        self.addCleanup(dlg.deleteLater)
        got = []

        def held():
            for _ in range(5):
                APP.sendEvent(dlg.focusWidget() or dlg.ok, QKeyEvent(
                    QEvent.Type.KeyPress, Key.Key_Return, Qt.KeyboardModifier.NoModifier, "\r", True))
            got.append(dlg.isVisible())
            QTest.keyClick(dlg.ok, Key.Key_Return)
        QTimer.singleShot(50, held)
        self.assertEqual(dlg.exec(), dlg.DialogCode.Accepted)
        self.assertEqual(got, [True])

    def test_a_password_is_not_in_the_log(self):
        import contextlib
        import io
        out, root = io.StringIO(), W.Library().root
        with contextlib.redirect_stdout(out):
            for data in (b'{"widgets":[{"config":{"wifiPassword":"Synthetic-Secret-1\xff"}}]}',
                         b'{"widgets":[{"config":{"wifiPassword":"Synthetic-Secret-1"}}'):
                with open(os.path.join(root, "widgets.json"), "wb") as f:
                    f.write(data)
                W.Library(root)
            api = W.Api(W.clean_record({"module": "A", "permissions": ["state"], "hosts": [], "enabled": True}), None, None)
            with mock.patch.object(W.Api, "_METHODS", {"boot": lambda s, a: {}["Synthetic-Secret-1"]}):
                api.call("boot", "{}", lambda v, c: self.assertEqual(c, "failed"))
        self.assertIn("widgets.json", out.getvalue())
        self.assertNotIn("Synthetic", out.getvalue())


if __name__ == "__main__":
    unittest.main()
