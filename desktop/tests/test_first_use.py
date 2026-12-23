# SPDX-License-Identifier: MIT
"""What a first-time user runs into: a mistake is said once, in words, with the way on, also with the
panel closed; nothing is lost by backing out; a step done is not offered again.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

if sys.platform == "win32":                                    # the offscreen platform has no fonts of its own
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtCore import QRect  # noqa: E402
from PyQt6.QtGui import QFontDatabase  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

import fling_keys as KV  # noqa: E402
import fling_keys_ui as KUI  # noqa: E402
import fling_smallfit as SM  # noqa: E402
import fling_tools as TO  # noqa: E402
import fling_welcome as W  # noqa: E402

sys.stdout.reconfigure(errors="replace")          # FlingPort's log lines, on a console that has no "→"
F, D, P, APP = M.F, M.D, M.P, M.APP
TV = {"name": "Living room", "ip": "192.0.2.20", "kind": "androidtv"}
NO_TV = "ТВ не выбран. Нажмите «Выбрать ТВ»."


def setUpModule():
    """The texts looked for here are the Russian ones, whatever this computer speaks."""
    p = mock.patch.object(F, "LANG", "ru")
    p.start()
    unittest.addModuleCleanup(p.stop)


class App(M.PanelTest):
    """The panel on demo data: no TV is asked for anything."""
    for _n in [n for n in dir(M.PanelTest) if n.startswith("test_")]:
        locals()[_n] = None                                    # not that file's own tests again

    def setUp(self):
        super().setUp()
        self.said = []
        for p in (mock.patch.object(F, "save_conf", lambda c: None),
                  mock.patch.object(F, "notify_send", self.said.append),
                  mock.patch.object(F.State, "check_online", lambda *a, **k: None),
                  mock.patch.object(F.State, "scan", lambda *a, **k: None),
                  mock.patch.object(F.ATV, "connect", lambda *a, **k: None),
                  mock.patch.object(P, "adb_available", lambda: True)):
            p.start()
            self.addCleanup(p.stop)
        s = self.s = self.panel.state
        s.catt_ok, s.device, s.devices, s.last_error = True, None, [], None
        s.adb_ok = lambda *a, **k: False
        s.panel_visible = self.panel.isVisible
        s._panel_ref = self.panel

    def tv(self, paired=False):
        self.s.devices, self.s.device = [dict(TV)], dict(TV)
        self.s.atv.paired = lambda host: paired


class TrayTold(App):
    def setUp(self):
        super().setUp()
        import fling_update
        with mock.patch.object(fling_update, "Updater", mock.MagicMock()), \
                mock.patch.object(P, "set_notifier", lambda f: None):
            self.tray = F.Tray(self.s, self.panel)
        self.addCleanup(lambda: (self.tray.timer.stop(), self.tray._wave_timer.stop(), self.tray.icon.hide()))
        self.addCleanup(lambda: self.s.changed.disconnect(self.tray.sync))
        F.QApplication.clipboard().clear()

    def pick(self, menu, text):
        next(a for a in menu.actions() if a.text().startswith(text)).trigger()

    def test_an_empty_clipboard_is_said_with_the_panel_closed(self):
        self.tray.build_menu()
        for n in (1, 2):                                     # asked again: answered again
            self.pick(self.tray.menu, "Отправить скопированную ссылку")
            self.assertEqual(self.said, ["В буфере обмена нет ссылки."] * n)

    def test_no_tv_is_said_for_a_link_and_for_files(self):
        F.QApplication.clipboard().setText("https://example.org/video.mp4")
        self.addCleanup(F.QApplication.clipboard().clear)
        self.tray.build_menu()
        self.pick(self.tray.menu, "Отправить скопированную ссылку")
        self.assertEqual(self.said, [NO_TV])
        files = next(a.menu() for a in self.tray.menu.actions() if a.text() == "Файл на ТВ")
        with mock.patch.object(self.s.media, "play_files_dialog", lambda *a, **k: self.s._set(last_error=NO_TV)):
            self.tray.build_menu()
            files = next(a.menu() for a in self.tray.menu.actions() if a.text() == "Файл на ТВ")
            files.actions()[0].trigger()
        self.assertEqual(self.said, [NO_TV, NO_TV])

    def test_a_link_that_cannot_be_cast_is_said_once(self):
        self.tv()
        F.QApplication.clipboard().setText("ftp://example.org/film")
        self.addCleanup(F.QApplication.clipboard().clear)
        self.tray.build_menu()
        self.pick(self.tray.menu, "Отправить скопированную ссылку")
        self.assertEqual(len(self.said), 1, self.said)

    def test_an_answer_that_comes_later_is_said_too_and_only_that_one(self):
        self.tray.ask(lambda: None)
        self.s._set(last_error="Уже отправляю…")             # still busy: not an answer
        self.assertEqual(self.said, [])
        self.s._set(last_error="Не вышло")
        self.s._set(last_error="Другое")
        self.assertEqual(self.said, ["Не вышло"])

    def test_nothing_is_said_for_what_nobody_asked_or_with_the_panel_open(self):
        self.s._set(last_error="Не вышло")
        self.assertEqual(self.said, [])
        self.s.panel_visible = lambda: True
        self.tray.ask(lambda: self.s._set(last_error="Не вышло"))
        self.assertEqual(self.said, [])


class Panel(App):
    def test_a_wrong_code_stands_above_the_button_in_place_of_the_offer(self):
        self.tv()
        self.panel.show_panel(fade=False)
        self.s.tv_pairing, self.s.tv_pairing_msg = "failed", F.ATV.WRONG_CODE
        self.panel.sync()
        QTest.qWait(50)
        p = self.panel
        self.assertTrue(p.r_fail_box.isVisible() and p.r_setup_pair.isVisible())
        self.assertFalse(p.r_setup_hint.isVisible())
        self.assertLess(p.r_fail.mapTo(p, p.r_fail.rect().topLeft()).y(),
                        p.r_setup_pair.mapTo(p, p.r_setup_pair.rect().topLeft()).y())

    def test_the_next_try_starts_with_an_empty_code_field(self):
        """The wrong code stayed: the field was full, so typing did nothing and one key sent it again."""
        self.tv()
        self.panel.show_panel(fade=False)
        p, sent = self.panel, []
        self.s.atv.finish_pairing = sent.append
        for state in ("pin", "verifying"):
            self.s.tv_pairing = state
            p.sync()
            if state == "pin":
                p.pin_edit.setText("000000")
            self.assertEqual(p.pin_edit.text(), "000000", state)
        for state in ("failed", "starting", "pin"):
            self.s.tv_pairing = state
            p.sync()
            self.assertEqual(p.pin_edit.text(), "", state)
        p._pin_key("4")
        QTest.qWait(200)
        self.assertEqual((p.pin_edit.text(), sent), ("4", []))

    def test_a_dropped_pairing_does_not_promise_to_come_back(self):
        atv = self.s.atv
        lost = type("ConnectionClosed", (Exception,), {})()
        self.assertEqual(atv._pair_failed(lost), "ТВ не ответил. Попробуйте ещё раз.")
        self.assertIn("переподключится", atv.message(lost))      # paired already: that one does

    def test_the_panel_is_back_after_the_file_dialog(self):
        import fling_media as M2
        did = []
        menu = F.QMenu()
        self.addCleanup(menu.deleteLater)
        with mock.patch.object(self.s.media, "play_files_dialog", lambda *a, **k: did.append("dialog")), \
                mock.patch.object(M2.fling_library, "open_library", lambda *a: did.append("library")):
            M2.fill_open_menu(menu, self.s, None, before=lambda: did.append("hide"), after=lambda: did.append("show"))
            acts = {a.text(): a for a in menu.actions()}
            acts[F.tr("Видео, музыка или фото…")].trigger()
            acts[F.tr("Медиатека…")].trigger()                   # a window of its own stays in front
        self.assertEqual(did, ["hide", "dialog", "show", "hide", "library"])

    def test_a_tv_that_does_not_answer_is_named_in_words(self):
        self.tv(paired=True)
        p, s = self.panel, self.s
        s.tv_app = "com.google.android.youtube.tv"
        for online, on, want in ((True, True, "YouTube"), (False, None, "ТВ не отвечает"), (None, True, "YouTube")):
            s.online, s.tv_on = {TV["ip"]: online}, on
            p.sync()
            self.assertEqual(p.r_now.text(), want)
        s.online, s.tv_on, s.tv_app = {TV["ip"]: False}, False, None
        p.sync()
        self.assertEqual(p.r_now.text(), "ТВ выключен")        # it said so itself

    def test_the_tour_goes_back_and_ends_once(self):
        W.F = F
        self.tv(paired=True)
        c = W.start_tour(F, self.panel)
        self.ws += [c, self.panel.side]
        self.assertFalse(c.back.isVisibleTo(c))
        c.act()
        second = c.step
        self.assertEqual(c.back.text(), "Назад")
        c.back.click()
        self.assertEqual(c.step, W.TOUR[0])
        c.act()
        self.assertEqual(c.step, second)
        while c.i < len(c.plan) - 1:
            self.assertTrue(c.skip.isVisibleTo(c))
            c.act()
        self.assertFalse(c.skip.isVisibleTo(c))                # "Done" is the one way out
        c.act()
        self.assertEqual(c.ended, "done")

    def test_nothing_found_is_said_first_and_once(self):
        D.F = F
        w = D.DevicePicker(self.s)
        self.s.search_note = "none"
        self.show(w)
        w.sync()
        self.assertTrue(w.nothing.isVisible())
        self.assertFalse(w.status.isVisible())
        w.empty.layout().activate()
        self.assertLess(w.nothing.y(), w.howto.y())
        self.s.search_note = "vpn"
        w.sync()
        self.assertFalse(w.nothing.isVisible())
        self.assertEqual(w.status.text(), F.typo_ru(D.SAID["vpn"]))


class Unplayable(App):
    """A film the TV can't play, and no way to copy it: the reason and the way on, in one message."""

    def setUp(self):
        super().setUp()
        self.tv()
        fd, self.film = tempfile.mkstemp(suffix=".avi")
        os.close(fd)
        self.addCleanup(os.remove, self.film)
        self.name = os.path.basename(self.film)

    def test_without_adb(self):
        window, asked = threading.get_ident(), []

        def no(said):
            asked.append(threading.get_ident())
            return "404"
        with mock.patch.object(P, "adb_available", lambda: False), mock.patch.object(F.fling_tools, "need_adb", no):
            self.s.media.open_in_tv_player(self.film)
            for _ in range(100):
                if self.s.last_error:
                    break
                QTest.qWait(20)
        self.assertNotIn(window, asked)                        # its download would freeze the panel
        self.assertEqual(len(asked), 1)
        self.assertFalse([t for t in self.said if "Копирую" in t])      # not for what can't be copied
        self.assertEqual(self.s.last_error, f"{self.name}: ТВ не воспроизводит такой формат. "
                                            "Отправка файла: ADB не установлен. «Подключение…» → «Установить ADB».")

    def test_a_chromecast_has_no_debugging_to_switch_on(self):
        self.s.device_kind = lambda d: "chromecast"
        self.s.media.open_in_tv_player(self.film)
        self.assertEqual((self.said, self.s.last_error), ([], f"{self.name}: ТВ не воспроизводит такой формат."))

    def test_the_start_is_told_once(self):
        with mock.patch.object(F.threading, "Thread", mock.MagicMock()):
            self.s.media.open_in_tv_player(self.film)
            self.s.adb_push(self.film)
        self.assertEqual(len(self.said), 2)
        self.assertIn("Chromecast не умеет", self.said[0])
        self.assertIn("Копирую на ТВ", self.said[1])


class ConnectWindow(App):
    def window(self):
        w = self.show(F.SetupWindow(self.s))
        w.sync()
        return w

    def test_connect_everything_only_while_both_steps_wait(self):
        self.tv()
        w = self.window()
        self.assertTrue(w.go.isVisible())
        for state in ("pin", "failed"):
            self.s.tv_pairing = state
            w.sync()
            self.assertFalse(w.go.isVisible(), state)
        self.s.tv_pairing = "idle"
        self.s.atv.paired = lambda host: True                  # only ADB is left: its own button is the same
        w.sync()
        self.assertFalse(w.go.isVisible())

    def test_adb_is_optional_and_says_so(self):
        self.tv(paired=True)
        w = self.window()
        self.assertEqual(w.adb_card.pill.text(), "По желанию")
        with mock.patch.object(P, "adb_available", lambda: False):
            w.sync()
            self.assertEqual(w.adb_card.pill.text(), "По желанию")
            self.assertEqual(w.adb_card.buttons[0].text(), "Установить ADB")

    def test_advice_fits_the_reason(self):
        w = self.window()
        w._searched = True
        for note, shown in (("none", True), ("offline", False), ("vpn", False)):
            self.s.search_note = note
            w.sync()
            self.assertEqual(w.find_card.help.isVisible(), shown, note)
        self.tv()
        self.s.tv_pairing, self.s.tv_pairing_msg = "failed", F.ATV.WRONG_CODE
        w.sync()
        self.assertFalse(w.remote_card.help.isVisible())       # the TV is on: it has just shown the code
        self.s.tv_pairing_msg = "ТВ не ответил. Попробуйте ещё раз."
        w.sync()
        self.assertTrue(w.remote_card.help.isVisible())

    @unittest.skipUnless("Segoe UI" in QFontDatabase.families(), "the widths are Windows' own")
    def test_no_command_is_cut(self):
        self.tv(paired=True)
        w = self.window()
        self.s.adb_ok = lambda *a, **k: True
        with mock.patch.object(w, "_fetch_info"):
            w._adb_go("ok")
            QTest.qWait(50)
        for width in (590, 440, 330):
            w.resize(width, 400)
            QTest.qWait(50)
            cut = [b.text() for b in w._cmds if b.sizeHint().width() > b.width()]
            self.assertEqual(cut, [], width)
            self.assertLessEqual(w.body.width(), w.area.viewport().width())


class Keys(App):
    """Import over a vault that does not open: the old file makes way only once the new one is read."""

    def page(self):
        v = types.SimpleNamespace(error="locked", tvs=[], conflicts=lambda c: [], merge=lambda c, r: 0,
                                  name_from=lambda d: None, start_over=mock.Mock())
        v.start_over.side_effect = lambda: setattr(v, "error", None)
        for p in (mock.patch.object(KV, "VAULT", v), mock.patch.object(KV, "ADB", None)):
            p.start()
            self.addCleanup(p.stop)
        import fling_settings as S
        S.F = F
        win = F.QWidget()
        self.ws.append(win)
        win.state = self.s

        def page():
            w = F.QWidget(win)
            return w, F.QVBoxLayout(w)
        win._page = page
        return KUI.KeysPage(win), v

    def test_backing_out_of_the_file_keeps_the_old_keys(self):
        page, v = self.page()
        with mock.patch.object(page, "_ask", return_value=True), \
                mock.patch.object(KUI.QFileDialog, "getOpenFileName", lambda *a: ("", "")):
            page.import_()
            v.start_over.assert_not_called()
            page._merge({"tvs": [], "adb": []})                # the file is read: now it may
            v.start_over.assert_called_once()

    def test_no_to_starting_over_adds_nothing(self):
        page, v = self.page()
        v.merge = mock.Mock()
        with mock.patch.object(page, "_ask", return_value=False):
            page._merge({"tvs": [], "adb": []})
        v.start_over.assert_not_called()
        v.merge.assert_not_called()

    def test_the_tv_to_forget_is_named(self):
        page, _v = self.page()
        asked = []
        with mock.patch.object(F, "ask", lambda *a, **k: asked.append(a) or False):
            page._forget({"name": "Living room", "ip": "192.0.2.20"})
        self.assertIn("Living room · 192.0.2.20", asked[0][3])


class Small(App):
    """1024×600 at 200 %: 512×300 for our windows."""

    def setUp(self):
        super().setUp()
        p = mock.patch.object(type(self.panel.screen()), "availableGeometry", lambda s: QRect(0, 0, 512, 300))
        p.start()
        self.addCleanup(p.stop)

    def test_the_welcome_keeps_its_buttons_on_the_screen(self):
        W.F = F
        w = self.show(W.Welcome("ru"))
        self.assertLessEqual(w.height(), 270)
        self.assertLessEqual(w.start.geometry().bottom(), w.height())
        self.assertGreaterEqual(w.start.y(), w.body.geometry().bottom())

    def test_the_guide_shows_its_list_as_icons_and_scrolls_down_only(self):
        w = self.show(F.HelpWindow())
        QTest.qWait(200)
        for key, b in w.nav.items():
            w.show_topic(key)
            QTest.qWait(30)
            self.assertEqual(b.text(), "")
            self.assertTrue(b.toolTip())
            area = w._pages[key]
            self.assertLessEqual(area.widget().minimumSizeHint().width(), area.viewport().width(), key)
        w.resize(864, 640)
        QTest.qWait(200)
        self.assertTrue(all(b.text() for b in w.nav.values()))

    def test_a_row_of_buttons_goes_on_in_the_next_line(self):
        w = F.QWidget()
        row = SM.Flow(6)
        w.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        bs = [F.QPushButton(t) for t in "abcd"]
        for i, b in enumerate(bs):
            b.setFixedSize(100, 24)
            if i == 3:
                row.addStretch(1)
            row.addWidget(b)
        w.resize(600, 100)
        self.show(w)
        self.assertEqual([b.x() for b in bs], [0, 106, 212, 500])          # the last at the right edge
        self.assertEqual((row.heightForWidth(600), row.heightForWidth(220)), (24, 54))
        bs[1].hide()
        w.resize(220, 100)
        QTest.qWait(20)
        self.assertEqual([(b.x(), b.y()) for b in bs if b.isVisible()], [(0, 0), (106, 0), (0, 30)])

    def test_thai_may_break_and_reads_the_same(self):
        text = "เปิดทีวีและเชื่อมต่อ"
        soft = SM.soft_thai(text)
        self.assertGreater(soft.count("\u200b"), 1)
        self.assertEqual(soft.replace("\u200b", ""), text)
        self.assertEqual(SM.soft_thai(soft), soft)
        self.assertEqual(SM.soft_thai("Turn the TV on"), "Turn the TV on")


class Tools(App):
    def card(self, copies):
        TO.bind_ui(F)
        tool = next(t for t in TO.TOOLS.values() if t.key == "adb")
        c = TO.ToolCard(types.SimpleNamespace(render_all=lambda: None), tool)
        self.show(c)
        with mock.patch.object(TO, "resolve", lambda k: copies[0].path if copies else None), \
                mock.patch.object(TO, "job", lambda k: None):
            c.render(copies, None)
        first = c.actions.itemAt(0).widget()
        return c, first

    def test_a_tool_that_works_is_not_pushed_again(self):
        path = os.path.join(tempfile.gettempdir(), "demo-tools", "adb.exe")
        c, install = self.card([TO.Copy(path, "path", version="37.0.3")])
        quiet = install.styleSheet()
        self.assertFalse(c.path.isVisible())                   # the list below has it
        c, install = self.card([])
        self.assertNotEqual(install.styleSheet(), quiet)       # the one thing to do here
        self.assertFalse(c.info.isVisible())                   # the pill says "not found"


if __name__ == "__main__":
    unittest.main()
