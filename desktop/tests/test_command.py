# SPDX-License-Identifier: MIT
"""The panel's command line: typed → done → said, Undo, questions, and who has the keyboard.
Run: python -m unittest discover -s desktop/tests"""
import unittest
from unittest import mock

import test_actions as TA                                     # the simulated TV
import test_tv_switch as SW

import fling_platform as P  # noqa: E402

A, spin, TV_A, TV_B = TA.A, TA.spin, TA.TV_A, TA.TV_B
import fling_actions as AC  # noqa: E402
import fling_command as C  # noqa: E402
import fling_phrases as PH  # noqa: E402


class Base(TA.Base):
    def setUp(self):
        super().setUp()
        for what in (mock.patch.object(P.RemoteKeyHook, "start", lambda s, *a, **k: None),
                     mock.patch.object(P.GlobalHotkey, "start", lambda s, *a, **k: None),
                     mock.patch.object(P, "force_foreground", lambda *a: None),
                     mock.patch.object(P, "outside_click", lambda: False, create=True),
                     mock.patch.object(P, "foreground_foreign", lambda *a: False, create=True),
                     mock.patch.object(C, "READ_TIME", 0),
                     mock.patch.object(A.State, "refresh", lambda s, *a, **k: None)):
            what.start()
            self.addCleanup(what.stop)
        A.T = A.Theme(SW.APP, A.load_conf())

    def make(self, **conf):
        s, tv = self.ready(**conf)
        s.status = {}
        panel = A.Panel(s)
        self.addCleanup(panel.deleteLater)
        self.addCleanup(panel.hide)
        s.panel_visible = panel.isVisible
        panel.show_panel(fade=False)
        self.bar, self.com, self.panel = panel.command, panel.command.com, panel
        return s, tv

    def say(self, text):
        self.bar.open()
        self.bar.edit.setText(text)
        self.bar.edit.returnPressed.emit()
        self.assertTrue(spin(lambda: not self.com.busy, 15))

    def shown(self):
        return {n for n in ("yes", "no", "cancel", "undo", "examples") if not getattr(self.bar, "b_" + n).isHidden()}


class Line(Base):
    def test_typed_done_said_and_put_back(self):
        s, tv = self.make()
        self.say("тише")
        self.assertEqual((tv.volume_info["level"], self.com.kind, self.bar.line.text()), (25, "ok", "Громкость 25%."))
        self.assertEqual((self.bar.edit.text(), self.shown()), ("", {"undo"}))
        self.bar.b_undo.click()
        self.assertTrue(spin(lambda: not self.com.busy))
        self.assertEqual(tv.volume_info["level"], 30)

    def test_two_steps_are_put_back_in_reverse(self):
        s, tv = self.make()
        self.say("громкость 33 и выключи звук")
        self.assertEqual(self.com.undo_steps, [("mute", {"on": False}), ("set_volume", {"level": 30})])
        self.say("громкость 35 и вниз")                        # an arrow can't be taken back
        self.assertEqual(self.com.undo_steps, [])

    def test_not_understood_does_nothing_and_says_so(self):
        s, tv = self.make()
        self.say("выключи свет")
        self.assertEqual((tv.keys, self.com.kind, self.com.text), ([], "hint", C.NO_AI))
        self.assertEqual((self.bar.edit.text(), self.shown()), ("выключи свет", {"examples"}))

    def test_an_error_is_said_once(self):
        s, tv = self.make()
        self.say("затемни экран")
        self.assertEqual(self.com.kind, "error")
        self.assertIn("ADB", self.bar.line.text())
        self.assertIsNone(s.last_error)

    def test_cancel(self):
        s, tv = self.make()
        self.bar.open()
        self.bar.edit.setText("вниз 10 раз")
        self.bar.edit.returnPressed.emit()
        self.assertEqual(self.shown(), {"cancel"})
        self.bar.b_cancel.click()
        self.assertTrue(spin(lambda: not self.com.busy))
        self.assertLess(len(tv.keys), 3)

    def test_undo_goes_when_another_tv_is_chosen(self):
        s, tv = self.make()
        self.say("громкость 40")
        s.select_device(s.devices[1])
        self.assertTrue(spin(lambda: not self.com.undo_steps))
        self.assertNotIn("undo", self.shown())

    def test_the_examples_are_understood(self):
        for lang, phrases in C.EXAMPLES.items():
            for t in phrases:
                self.assertIsNotNone(PH.parse(t, PH.Names(apps=["YouTube"])), t)

    def test_titles_are_plain_text_and_not_translated(self):
        s, tv = self.make()
        s.status = {"state": "PLAYING", "title": "<b>Пауза</b>", "app": "Demo"}
        self.say("что играет")
        self.assertIn("<b>Пауза</b>", self.bar.line.text())
        self.assertEqual(self.bar.line.textFormat(), A.Qt.TextFormat.PlainText)


class English(unittest.TestCase):
    def test_the_interface_translates_every_phrase_whole(self):
        with mock.patch.object(A, "LANG", "en"):
            for ru, en in (*AC.EN, *C.EN):
                self.assertEqual(A.tr(ru), en)


class Keyboard(Base):
    def test_closed_the_keyboard_is_the_tvs(self):
        s, tv = self.make()
        self.assertFalse(self.panel._visible_field())
        self.bar.open_btn.click()
        self.assertTrue(self.panel._visible_field())
        self.panel._escape()
        self.assertFalse(self.panel._visible_field())
        self.assertTrue(self.panel.isVisible())                # Esc closed the field, not the panel

    def test_hidden_by_the_layout_and_in_compact_mode(self):
        s, tv = self.make()
        self.assertTrue(self.bar.isVisible())
        self.panel.apply_layout({"hidden": ["command"]})
        self.assertFalse(self.bar.isVisible())
        self.panel.apply_layout({})
        s.conf["compact"] = True
        self.panel.sync()
        self.assertFalse(self.bar.isVisible())


class Reopened(Base):
    def test_the_field_is_closed_and_keeps_its_text(self):
        s, tv = self.make()
        self.bar.open()
        self.bar.edit.setText("громк")
        self.panel.hide()
        self.panel.show_panel(fade=False)
        self.assertFalse(self.bar.is_open)
        self.bar.open()
        self.assertEqual(self.bar.edit.text(), "громк")


class Questions(Base):
    def ask(self, cmd=None):
        got = []
        self.runner.run(cmd or self.runner.command("mcp"), "select_tv", {"name": "Bedroom"}, got.append)
        return got

    def test_in_the_panel(self):
        s, tv = self.make()
        got = self.ask()
        self.assertEqual((self.shown(), self.com.question), ({"yes", "no"}, "Переключиться на ТВ «Bedroom»?"))
        self.bar.b_no.click()
        self.assertEqual((got[0].status, s.ip), ("declined", TV_A["ip"]))
        self.assertEqual(self.shown(), set())

    def test_in_its_own_window_while_the_panel_is_closed(self):
        s, tv = self.make()
        self.panel.hide()
        got = self.ask()
        w = self.com._window
        self.assertTrue(w.isVisible())
        self.assertTrue(w.windowFlags() & A.Qt.WindowType.WindowDoesNotAcceptFocus)
        w.yes.click()
        self.assertTrue(spin(lambda: got, 12))
        self.assertEqual((got[0].status, s.ip, w.isVisible()), ("done", TV_B["ip"], False))

    def test_it_follows_the_panel(self):
        s, tv = self.make()
        got = self.ask()
        self.panel.hide()
        self.assertTrue(spin(lambda: self.com._window is not None and self.com._window.isVisible()))
        self.panel.show_panel(fade=False)
        self.assertTrue(spin(lambda: not self.com._window.isVisible()))
        self.assertIn("yes", self.shown())
        self.bar.b_no.click()
        self.assertEqual(got[0].status, "declined")

    def test_one_after_another(self):
        s, tv = self.make()
        first, second = self.ask(), self.ask()
        self.bar.b_no.click()
        self.assertEqual((len(first), len(second), "yes" in self.shown()), (1, 0, True))
        self.bar.b_no.click()
        self.assertEqual(len(second), 1)

    def test_a_double_click_answers_one_question(self):
        s, tv = self.make()
        with mock.patch.object(C, "READ_TIME", 0.3):
            first, second = self.ask(), self.ask()
            self.bar.b_yes.click()                             # it has only just come
            self.assertEqual(len(self.com.questions), 2)
            spin(lambda: False, 0.35)
            self.bar.b_yes.click(); self.bar.b_yes.click()
            self.assertEqual(len(self.com.questions), 1)
            self.bar.b_no.click()                              # no is always taken
        self.assertEqual((len(self.com.questions), second[0].ok), (0, False))


if __name__ == "__main__":
    unittest.main()
