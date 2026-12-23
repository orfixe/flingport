# SPDX-License-Identifier: MIT
"""Messages at the top of the panel (fling_notice), the words of the last row and of the keys, and the
TV's name as a button."""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
if sys.platform == "win32":                 # the widths of real letters, not of the offscreen platform's boxes
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
import test_mini as MI  # noqa: E402
from PyQt6.QtCore import QPoint, QRect  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QWidget  # noqa: E402

import fling_access as ACCESS  # noqa: E402
import fling_layout as LY  # noqa: E402
import fling_notice as NT  # noqa: E402

F = MI.F


class Notices(MI.Mini):
    """A panel with a TV, on a wide screen with the taskbar below."""
    def setUp(self):
        super().setUp()
        self.system = []
        self.on = True
        for p in (mock.patch.object(F.State, "remote_ready", property(lambda s: self.on)),
                  mock.patch.object(F.P, "system_notify", lambda m, t=None, i=None: self.system.append(str(m))),
                  mock.patch.object(F.P, "announce", lambda w, text: self.said.append(text))):
            p.start()
            self.addCleanup(p.stop)
        self.said = []
        self.st.last_error = None
        self.st.conf["compact"] = False
        self.panel.sync()
        self.bar = self.panel.notice

    def at(self, w):
        return w.mapToGlobal(QPoint(0, 0)).y()

    def test_under_the_header_in_both_views_and_any_order(self):
        p = self.panel
        for compact in (False, True):
            for order in (list(LY.MOVABLE), ["cast", "volume", "tv", "modes", "apps", "keyboard"]):
                self.st.conf["compact"] = compact
                p.apply_layout({**LY.preset("classic"), "order": order, "preset": None})
                self._open()
                self.st._set(last_error="ТВ не отвечает")
                QTest.qWait(400)
                with self.subTest(compact=compact, order=order[0]):
                    self.assertTrue(self.bar.isVisible())
                    top = p.corner.height() if not compact else 0
                    self.assertEqual(self.bar.mapTo(p.body, QPoint(0, 0)).y() - p._pad, top + 8)
                self.st._set(last_error=None)
                self.assertFalse(self.bar.isVisible() or p.err_box.isVisible())
                p.hide()

    def test_no_key_moves(self):
        p = self.panel
        self._open()
        was = self.at(p.b_modes), self.at(p.r_power)
        F.P.notify("one")
        self.st._set(last_error="ТВ не отвечает")
        QTest.qWait(500)
        self.assertFalse(self.bar.over)
        self.assertEqual((self.at(p.b_modes), self.at(p.r_power)), was)

    def test_over_the_keys_where_they_would_move(self):
        p = self.panel
        self._open()
        self.geo = QRect(0, 0, 1707, p.height() + 20)            # as tall as the screen
        p.place()
        was = self.at(p.b_modes), p.geometry()
        self.st._set(last_error="ТВ не отвечает")
        QTest.qWait(400)
        self.assertTrue(self.bar.over and self.bar.isVisible())
        self.assertEqual((self.at(p.b_modes), p.geometry()), was)
        self.bar.cross.click()
        self.assertFalse(self.bar.isVisible())
        self.assertIsNone(self.st.last_error)

    def tray(self):
        t = F.Tray(self.st, self.panel)
        t.timer.stop()
        self.addCleanup(F.P.set_panel_notifier, None)
        self.addCleanup(F.P.set_notifier, None)
        return t

    def test_a_notification_goes_to_the_open_panel_only(self):
        self.tray()
        p = self.panel
        F.P.notify("closed")
        self.assertEqual(self.system, ["closed"])
        self._open()
        F.notify_send(NT.done("На ТВ: film"))
        self.assertEqual((self.bar.text.text(), self.bar.mark.kind, self.said), (F.tr("На ТВ: film"), "done", [F.tr("На ТВ: film")]))
        self.bar.dismiss()
        t = threading.Thread(target=lambda: F.P.notify("from a thread"))
        t.start(); t.join()
        QTest.qWait(50)
        self.assertEqual(self.bar.text.text(), "from a thread")
        self.assertEqual(self.system, ["closed"])
        p.open_view(QWidget())                                   # a window in the panel's place: said by the system
        self.assertEqual(self.system, ["closed", "from a thread"])
        F.P.notify("under a view")
        self.assertEqual(self.system[-1], "under a view")

    def test_nothing_is_lost(self):
        p = self.panel
        self._open()
        self.assertTrue(self.bar.tell("first") and self.bar.tell("second"))
        self.assertEqual(self.bar.text.text(), "first")
        self.st._set(last_error="ТВ не отвечает")                 # an error goes first
        self.assertEqual(self.bar.mark.kind, "error")
        self.st._set(last_error=None)
        self.assertEqual(self.bar.text.text(), "first")
        self.bar.cur["at"] -= 10
        self.bar._over_time()
        self.assertEqual(self.bar.text.text(), "second")
        self.bar.tell("third")
        p.hide()                                                 # nobody could read these two
        self.assertEqual(self.system, ["second", "third"])
        self.assertFalse(self.bar.tell("closed now"))

    def test_a_message_live_went_over_is_said_by_the_system(self):
        self._open()
        with mock.patch.object(F, "LiveWindow", type("Live", (QWidget,), {})):
            self.bar.tell("just now")
            live = F.LiveWindow()
            self.addCleanup(live.deleteLater)
            live.showFullScreen()
            self.bar._over_time()                                # READ_S later
            self.assertEqual((self.system, self.bar.isVisible()), (["just now"], False))
            live.hide()
            self.bar.tell("read")
            self.bar._over_time()
            self.assertTrue(self.bar.cur["read"])
            live.showFullScreen()                                # it was seen before that
            self.bar.cur["at"] -= 60
            self.bar._over_time()
        self.assertEqual((self.system, self.bar.cur), (["just now"], None))

    def test_words_taller_than_the_panel(self):
        self._open()
        full = "ERROR: https://example.org/" + "a long address " * 400
        self.assertTrue(self.bar.tell(NT.failed(full)))
        QTest.qWait(300)
        self.assertTrue(self.bar.over)
        self.assertLessEqual(self.bar.geometry().bottom(), self.panel.body.height())
        self.assertTrue(self.bar.text.text().endswith("…"))
        self.assertEqual((self.bar.text.toolTip(), self.said), (full, [full]))
        self.assertLessEqual(self.bar._stay(self.bar.cur), 45)
        self.bar.dismiss()
        self.bar.tell("short")
        self.assertEqual((self.bar.text.text(), self.bar.text.toolTip()), ("short", ""))

    def test_progress_gives_way_and_nothing_is_said_twice(self):
        self._open()
        self.bar.tell("Sending…")
        self.assertEqual(self.bar.mark.kind, "progress")
        self.bar.tell(NT.done("On TV"))
        self.assertEqual((self.bar.text.text(), self.bar.queue), ("On TV", []))
        self.st._set(last_error="ТВ не отвечает")
        self.assertTrue(self.bar.tell(NT.failed(F.tr("ТВ не отвечает"))))
        self.assertEqual([n["say"] for n in self.bar.queue], ["On TV"])

    def test_the_last_row_s_tools_do_what_they_say(self):
        p = self.panel
        with mock.patch.object(F, "open_settings") as settings, mock.patch.object(F, "SetupWindow") as setup, \
                mock.patch.object(F.QMenu, "exec", lambda m, *a: self.said.append([x.text() for x in m.actions()])):
            self._open()
            p.foot_gear.click()
            settings.assert_called_once()
            p.foot_link.click()
            self.assertTrue(setup.called)
            p.foot_theme.click()
        self.assertEqual(self.said[-1], [F.tr(x) for x in ("Авто", "Светлая", "Тёмная")])

    def test_the_update_notice_opens_its_page(self):
        self._open()
        self.bar.tell(NT.Note("New version", page="about"))
        self.assertTrue(self.bar.act.isVisible() and self.bar.act.text())
        with mock.patch.object(F, "open_settings") as f:
            self.bar.act.click()
        f.assert_called_once_with(self.panel, "about")

    def test_a_short_message_after_a_long_one_is_short(self):
        self._open()
        self.st._set(last_error="слово " * 40)
        tall = self.bar.height()
        self.st._set(last_error=None)
        self.st._set(last_error="ТВ не отвечает")
        self.assertLess(self.bar.height(), tall - 30)
        self.assertTrue(self.bar.rect().contains(self.bar.text.geometry()))

    # --- names instead of bare icons
    def test_the_last_row_says_its_words_or_none(self):
        p = self.panel
        self._open()
        tools = (p.foot_link, p.foot_theme, p.foot_gear)
        self.assertIn({b.px for b in tools}, ({11}, {10}))        # beside the remote's badge too
        self.assertGreaterEqual(p.dev_name.width(), min(p.body_w // 4, p.dev_name.maximumWidth()))
        for b in tools:
            b.word *= 3                                          # a language with very long words
        p.sync()
        self.assertEqual({b.px for b in tools}, {None})
        self.assertTrue(all(b.toolTip() and b.accessibleName() for b in tools))

    def test_a_sign_beside_the_name_takes_no_words(self):
        """The remote's sign shows while it connects: the TV's name gives way, the words stay and no key moves."""
        p = self.panel
        for size in "sm":
            p.apply_layout({**LY.preset("classic"), "keys": size})
            for link in ("ok", "run"):
                with mock.patch.object(F.State, "remote_link", lambda s, x=link: x):
                    self._open()
                    p.sync(); QTest.qWait(60)
                    if link == "ok":
                        was = p.body.height()
                    self.assertEqual(p.remote_badge.isHidden(), link == "ok")
                    self.assertTrue(all(b.px for b in (p.foot_link, p.foot_theme, p.foot_gear)), (size, link))
                    self.assertLessEqual(p.foot_gear.mapTo(p.body, QPoint(p.foot_gear.width(), 0)).x(), p.body_w)
                    self.assertEqual(p.body.height(), was)

    def test_no_tv_is_said_whole_or_in_short(self):
        p = self.panel
        self.st.device, self.on = None, False
        self._open()
        for long in (False, True):
            if long:
                for b in (p.foot_link, p.foot_theme, p.foot_gear):
                    b.word += "mm"
                p.sync()
            self.assertNotIn("…", p.dev_name.shown())
        self.assertEqual(p.dev_name.text(), F.tr("ТВ"))
        self.assertIn(F.tr("ТВ не выбран"), p.dev_name.toolTip())

    def test_the_status_gets_smaller_before_it_is_cut(self):
        p = self.panel
        p.apply_layout({**LY.preset("classic"), "keys": "s"})
        self._open()
        p.r_now.setText("TV")
        tall, px = p.b_tv.height(), p.r_now.font().pixelSize()
        fm = lambda n: F.QFontMetrics(F.font(n, F.QFont.Weight.DemiBold)).horizontalAdvance
        text = "m"
        while fm(14)(text) <= p.r_now.width():
            text += "i"
        p.r_now.setText(text)
        self.assertEqual(p.r_now.shown(), text)
        self.assertLess(p.r_now.font().pixelSize(), px)
        QTest.qWait(30)
        self.assertEqual(p.b_tv.height(), tall)
        p.r_now.setText("TV")
        self.assertEqual(p.r_now.font().pixelSize(), px)

    def test_more_gives_its_word_up_before_the_tv_s_app_is_cut(self):
        p = self.panel
        self._open()
        p.r_now.setText("YouTube")
        self.assertTrue(p.r_more.text())
        p.r_now.setText("W" * 20)
        self.assertEqual((p.r_more.text(), p.r_more.width()), ("", 32))
        self.assertFalse(p.r_more.icon().isNull())
        p.r_now.setText("YouTube")
        self.assertTrue(p.r_more.text())

    def test_the_tv_s_name_is_a_button_for_tab_and_a_screen_reader(self):
        p = self.panel
        for compact in (False, True):
            self.st.conf["compact"] = compact
            self._open()
            self.assertIn(p.dev_name.press, ACCESS.controls(p))
            self.assertIn(MI.TV["name"], p.dev_name.press.accessibleName())
            with mock.patch.object(p, "_picker_toggle") as f:
                p.dev_name.press.clicked.disconnect()
                p.dev_name.press.clicked.connect(lambda: p._picker_toggle())
                p.dev_name.press.click()
            f.assert_called_once_with()
            p.hide()

    def test_no_tv_no_volume_and_one_key_to_choose(self):
        p = self.panel
        self.st.device, self.on = None, False
        self._open()
        self.assertTrue(p.switch.isVisible() and p.switch.text().strip())
        self.assertFalse(p.i_vol.isVisible())

    def test_power_stands_apart_from_stop_and_next(self):
        self.st.conf["compact"] = True
        self.playing = True
        for self.queue, near in ((False, "stop"), (True, "next")):
            self.panel.sync()
            self._open()
            k = self.panel.mini.keys
            b = getattr(k, near)
            self.assertGreaterEqual(k.power.x() - b.x() - b.width(), 10)
            self.panel.hide()

    def test_keys_say_their_words_when_nothing_plays(self):
        self.st.conf["compact"] = True
        self.panel.sync()
        self._open()
        k = self.panel.mini.keys
        self.assertEqual([b.text() for b in (k.back, k.home, k.power)], [F.tr(x) for x in ("Назад", "Домой", "Питание")])
        k.sync(False, False, False, False, 1.0)                  # a TV that isn't paired: no keys, no crash

    def test_the_home_screen_has_a_name(self):
        for pkg in ("com.google.android.apps.tv.launcherx", "com.google.android.tvlauncher"):
            self.assertEqual(F.on_tv(pkg), F.tr("Главный экран"))
        self.assertEqual(F.on_tv("com.google.android.youtube.tv"), "YouTube")

    def test_the_firewall_button_has_room_when_the_words_came_first(self):
        import fling_firewall as FW
        wall = FW.text({"kind": "block", "name": "FlingPort", "net": "Public"}, F.tr)
        self._open()
        self.bar.tell(NT.failed(wall))                           # fling_media._walled: news, then the state
        self.st._set(last_error=wall)
        QTest.qWait(300)
        self.assertTrue(self.bar.act.isVisible())
        self.assertFalse(self.bar.act.geometry().intersects(self.bar.text.geometry()))

    def test_the_offer_of_the_extension_is_translated_without_settings(self):
        self.assertIn(("Расширение браузера", "Browser extension"), F.EN_PHRASES)


for _name in [n for n in dir(MI.Mini) if n.startswith("test_")]:     # Mini's own run in test_mini
    setattr(Notices, _name, None)


if __name__ == "__main__":
    unittest.main()
