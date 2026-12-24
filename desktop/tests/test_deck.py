# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""What stands around the mini apps (fling_deck) and the list of the TV's apps (fling_tvapps): every
empty state with what its button opens, the first runs, "Actions" kept as the person left them.
Fakes stand in for the TVs: nothing here talks to a network."""
import os
import shutil
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6 import sip
from PyQt6.QtCore import QEvent, QObject, QPoint, QRect, Qt  # noqa: E402
from PyQt6.QtGui import QContextMenuEvent, QShowEvent  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QMenu, QWidget  # noqa: E402

import fling_browsercard as BC  # noqa: E402
import fling_cardgroups as G  # noqa: E402
import fling_cardmenu as CM  # noqa: E402
import fling_deck as DK  # noqa: E402
import fling_minicards as MC  # noqa: E402
import fling_studio as ST  # noqa: E402
import fling_tvapps as TA  # noqa: E402
import fling_widgetplain as WPL  # noqa: E402
import fling_widgets as W  # noqa: E402
import fling_widgetui as U  # noqa: E402

F = M.F
R = F.R
ATV = {"name": "TV", "ip": "192.0.2.20", "model": "Google TV"}
CC = {"name": "Chromecast", "ip": "192.0.2.21", "model": "Chromecast"}
SAM = {"name": "[TV] Samsung", "ip": "192.0.2.30", "model": "QE55", "kind": "samsung"}
LG = {"name": "LG", "ip": "192.0.2.31", "model": "C2", "kind": "webos"}
VIZIO = {"name": "Vizio", "ip": "192.0.2.32", "model": "V", "kind": "vizio"}
MIRA = {"name": "Projector", "ip": "wfd:1", "kind": "miracast"}
PLAY = {"state": "PLAYING", "title": "Film", "elapsed": 9.0, "duration": 90.0, "app": "Default Media Receiver"}
BROWSER, YOUTUBE = BC.NAME, "https://www.youtube.com/"
NOW, KEYS, SLEEP, TOOLS, AGENT = "MMM-FlingPortNow", "MMM-FlingPortKeys", "MMM-FlingPortSleep", "MMM-FlingPortTools", "MMM-FlingPortAgent"
FAVORITES = "MMM-FlingPortFavorites"


def setUpModule():
    """The texts looked for here are the Russian ones, whatever this computer speaks."""
    p = mock.patch.object(F, "LANG", "ru")
    p.start()
    unittest.addModuleCleanup(p.stop)


class Page(QWidget):
    def __init__(self, *_): super().__init__()
    def start(self): pass
    def stop(self): pass
    def run(self, *_): pass


class Engine(U.Engine):
    def problem(self): return None
    def make_view(self, page): return Page()
    def idle(self): pass


class Deck(M.PanelTest):
    CARDS = True

    def setUp(self):
        p = mock.patch.object(W, "START_SET", (NOW, KEYS, SLEEP, TOOLS, AGENT))      # whatever the first set is today
        p.start()
        self.addCleanup(p.stop)
        shutil.rmtree(W.ROOT, ignore_errors=True)            # the tests' own empty profile
        self.addCleanup(shutil.rmtree, W.ROOT, True)
        if self.CARDS:
            W.start_set()
        self.saved, self.asked = {}, []
        self.scan = False
        for p in (mock.patch.object(U, "make_engine", lambda lib: Engine(lib)),
                  mock.patch.object(F, "save_conf", lambda conf: self.saved.update({"deck_actions": conf.get("deck_actions")})),
                  mock.patch.object(F.State, "scanning", property(lambda s: self.scan)),
                  mock.patch.object(F.State, "net_scanning", property(lambda s: self.scan)),
                  mock.patch.object(F.State, "scan", lambda s, *a, **k: self.asked.append("scan")),
                  mock.patch.object(F.State, "stop_scan", lambda s: self.asked.append("stop_scan")),
                  mock.patch.object(F.State, "check_online", lambda s, *a, **k: self.asked.append("online"))):
            p.start()
            self.addCleanup(p.stop)
        super().setUp()
        self.s = s = self.panel.state
        p = mock.patch.object(type(self.panel.screen()), "availableGeometry", lambda _s: QRect(0, 0, 1707, 1019))
        p.start()
        self.addCleanup(p.stop)
        self.ws.append(self.panel.side)
        s.catt_ok, s.search_note = True, None
        s.conf.pop("compact", None)
        s.conf.pop("deck_actions", None)
        s.conf["kb_mode"] = "off"
        self.deck = self.panel.deck
        self.tv(None)
        self.lay(pad="dpad")                                 # without the page that has Input and Settings

    def tv(self, d, online=True, paired=False, adb=False, ready=False):
        s = self.s
        s.device, s.devices, s.status = d, [d] if d else [], {}
        s.online = {d["ip"]: online} if d else {}
        s.caps = {ATV["ip"]: (6466, 8009), CC["ip"]: (8009,)}
        s.atv.paired = lambda host: paired
        s.adb_ok = lambda *a, **k: adb
        s.tv_pairing, s.last_error = "idle", None
        s.sv.server.path = ""
        if d and F.SV.is_sv(d) and not F.SV.is_miracast(d):
            s.sv.remote.state = "ready" if ready else "off"
        s.changed.emit()
        self.panel.sync()

    def _open(self):
        self.panel.show_panel()
        for _ in range(100):                                 # a busy machine: the fade takes its time
            QTest.qWait(50)
            if self.panel.windowOpacity() == 1.0:
                break
        self.assertEqual(self.panel.windowOpacity(), 1.0)

    # --- what is seen
    def hint(self):
        h = self.deck.hint
        return None if h.isHidden() or self.deck.top.isHidden() else (h.text.text(), list(h.buttons))

    def acts(self):
        return [] if self.deck.acts.isHidden() else list(self.deck.tiles)

    def none(self):
        n = self.deck.none
        return "" if n.isHidden() or self.deck.low.isHidden() else n.text()

    def cards(self, browser=False):
        """The mini apps on the screen, without FlingPort's own "Browser" unless asked."""
        c = self.panel.widgets
        return [] if c.isHidden() else [n for n, w in c.cards.items() if not w.isHidden() and (browser or n != BROWSER)]

    def menu(self, button, pick=None):
        """The names in the menu a button opens; `pick` is chosen."""
        got = []

        def shown(m, *_):
            for a in m.actions():
                if not a.isSeparator():
                    got.append((a.text(), a.isEnabled()))
            if pick:
                sub = [x for a in m.actions() if a.menu() for x in a.menu().actions()]
                next(a for a in [*m.actions(), *sub] if a.text() == pick).trigger()
        CM._closed_at = -1e9
        with mock.patch.object(QMenu, "exec", shown):
            button.click() if hasattr(button, "click") else button()
        return got

    # --- the empty states, row by row
    def test_no_tv_one_line_and_the_search_with_the_address(self):
        self._open()
        self.assertEqual(self.hint(), ("Выберите телевизор, чтобы увидеть действия", ["find"]))
        self.assertTrue(self.panel.side.cast_card.isHidden())              # one line for all of it
        self.assertEqual(self.none(), "")
        self.assertTrue(self.deck.b_add.isVisible() and self.deck.b_set.isVisible())
        self.assertEqual((self.acts(), self.cards()), ([], []))
        self.deck.hint.buttons["find"].click()
        w = self.panel._devices
        self.assertTrue(w.isVisible())
        self.assertTrue(any(e.isVisible() for e in w.findChildren(F.QLineEdit)))
        self.assertIn("scan", self.asked)
        w.hide()

    def test_searching_can_be_stopped_and_ends_in_words(self):
        self.scan = True
        self.panel.sync()
        self.assertEqual(self.hint(), ("Ищу устройства…", ["stop_search"]))
        self.deck.hint.buttons["stop_search"].click()
        self.assertIn("stop_scan", self.asked)
        self.scan = False
        for note, text in (("none", "Устройства не найдены"), ("offline", "Нет сети"), ("vpn", "VPN")):
            self.s.search_note = note
            self.panel.sync()
            self.assertTrue(self.hint()[0].startswith(text))
            self.assertEqual(self.hint()[1], ["find"])

    def test_a_tv_being_asked_has_an_end(self):
        clock = [100.0]
        with mock.patch.object(DK.time, "monotonic", lambda: clock[0]):
            self.tv(LG)
            self.s.sv.remote.state = "connecting"
            self.panel.sync()
            self.assertEqual(self.hint(), ("Проверяю связь…", ["give_up"]))
            self.assertTrue(self.deck._late.isActive())                    # it looks again by itself
            clock[0] += DK.WAIT_S + 1
            self.deck._late.timeout.emit()
            self.assertEqual(self.hint(), ("LG: нет ответа", ["retry", "check"]))
            with mock.patch.object(self.panel, "check_connection") as f:
                self.deck.hint.buttons["check"].click()
            f.assert_called_once_with()
            with mock.patch.object(self.s.sv, "link_up") as f:
                self.deck.hint.buttons["retry"].click()                    # and it is asked anew, from the start
            f.assert_called_once_with()
            self.assertEqual(self.hint()[1], ["give_up"])
            self.deck.hint.buttons["give_up"].click()
            self.assertEqual(self.hint()[1], ["retry", "check"])

    def test_pairing_is_the_one_this_tv_has(self):
        self.tv(ATV)
        self.assertEqual(self.hint(), ("Нажмите «Подключить»: на ТВ появится код, введите его в пульте рядом.", ["connect"]))
        self.assertEqual((self.acts(), self.cards()), ([], []))
        self.assertEqual(self.cards(True), [BROWSER])                      # a file can go there all the same
        with mock.patch.object(self.s, "start_pairing") as f:
            self.deck.hint.buttons["connect"].click()
        f.assert_called_once_with()
        self.s.tv_pairing = "starting"
        self.panel.sync()
        self.assertEqual(self.hint()[1], ["stop_pairing"])
        with mock.patch.object(self.s.atv, "cancel_pairing") as f:
            self.deck.hint.buttons["stop_pairing"].click()
        f.assert_called_once_with()
        self.s.tv_pairing = "pin"
        self.panel.sync()
        self.assertEqual(self.hint(), ("Код с экрана ТВ введите в пульте рядом.", []))
        self.assertFalse(self.panel.r_pin.isHidden())
        self.tv(LG)
        self.assertEqual(self.hint(), ("Нажмите «Подключить» и подтвердите на экране ТВ.", ["connect"]))
        with mock.patch.object(self.s.sv, "_reconnect") as f:
            self.deck.hint.buttons["connect"].click()
        f.assert_called_once_with()
        self.tv(VIZIO)
        with mock.patch.object(self.panel, "open_setup") as f:             # a code typed in "Connection…"
            self.deck.hint.buttons["connect"].click()
        f.assert_called_once_with()

    def test_not_needed_is_not_asked_again(self):
        self.tv(ATV)
        with mock.patch.dict(self.s.conf, {"pair_not_needed": [ATV["ip"]]}):
            self.panel.sync()
            self.assertIsNone(self.hint())

    def test_a_tv_that_does_not_answer(self):
        self.tv(ATV, online=False, paired=True, adb=True)
        self.assertEqual(self.hint(), ("TV: нет ответа", ["retry", "change"]))
        self.assertEqual((self.acts(), self.cards()), ([], []))            # nothing from before it went
        self.assertEqual(self.cards(True), [])
        with mock.patch.object(self.s.atv, "connect") as f:
            self.deck.hint.buttons["retry"].click()
        f.assert_called_once_with(ATV["ip"])
        self.assertIn("online", self.asked)
        self.assertNotIn("нет ответа", (self.hint() or ("",))[0])          # not known until it answers this time
        self.tv(ATV, online=False, paired=True)
        self._open()
        self.deck.hint.buttons["change"].click()
        self.assertTrue(self.panel._devices.isVisible())
        self.panel._devices.hide()

    def test_no_command_that_suits(self):
        self.tv(CC)                                                        # it takes files: that is what is there
        self.assertIsNone(self.hint())
        self.assertIn(BROWSER, self.cards(True))
        self.assertFalse(self.panel.i_open.isHidden())
        self.tv(MIRA)
        self.assertEqual((self.hint()[1], self.acts()), ([], ["mirror"]))
        with mock.patch.object(self.s.sv, "mirror") as f:
            self.deck.tiles["mirror"].click()
        f.assert_called_once_with()
        self.tv(LG, ready=True)
        with mock.patch.object(DK, "can", lambda s: []), mock.patch.object(DK, "sends", lambda s: False), \
                mock.patch.object(self.deck, "on_screen", lambda: []):
            self.panel.sync()
            self.assertEqual(self.hint()[1], ["check"])
            with mock.patch.object(self.panel, "check_connection") as f:
                self.deck.hint.buttons["check"].click()
            f.assert_called_once_with()

    def off(self, *names):
        lib = self.panel.widgets.library
        for r in list(lib.records):
            if not names or r["module"] in names:
                lib.update(r["module"], enabled=False)
        self.panel.sync()

    def test_actions_taken_off_stay_off(self):
        self.off()
        self.tv(ATV, paired=True)
        self.assertEqual(self.acts(), ["source", "apps", "sleep", "settings"])
        for a in list(self.deck.tiles):
            DK.turn(self.s, a, False)
        DK.turn(self.s, "mirror", False)                                   # another TV's, in the list all the same
        self.assertEqual((self.saved["deck_actions"], self.acts()), ([], []))
        self.panel.sync()
        self.assertEqual(DK.chosen({"deck_actions": self.saved["deck_actions"]}), [])     # as read after a restart
        self.assertEqual(self.acts(), [])
        add = self.deck.b_add
        names = [n for n, _on in self.menu(add)][:4]
        self.assertEqual(set(names), {"Источник", "Приложения ТВ", "Таймер сна", "Настройки ТВ"})     # no screenshot: no ADB
        self.menu(add, "Таймер сна")
        self.assertEqual((self.acts(), self.saved["deck_actions"]), (["sleep"], ["sleep"]))

    def test_the_set_is_shown_before_it_comes_back(self):
        self.off(*W.START_SET[1:])                                         # one card stays: only the actions are empty
        self.tv(ATV, paired=True)
        self.s.conf["deck_actions"] = []
        self.panel.sync()
        self.assertEqual(self.none(), "")
        self.assertEqual(self.menu(self.deck.b_add)[-1], ("Вернуть набор", True))
        m = QMenu()
        self.deck.fill_back(m, True, False)
        self.assertEqual([(a.text(), a.isEnabled()) for a in m.actions() if not a.isSeparator()],
                         [("Вернётся", False), ("Источник", False), ("Приложения ТВ", False), ("Таймер сна", False),
                          ("Настройки ТВ", False), ("Вернуть", True)])
        self.assertEqual(self.acts(), [])                                  # looking changes nothing
        self.menu(self.deck.b_add, "Вернуть")
        self.assertEqual(self.acts(), ["source", "apps", "sleep", "settings"])
        self.assertNotIn("deck_actions", self.s.conf)

    def test_every_card_taken_off(self):
        self.tv(ATV, paired=True)
        self.panel.widgets.library.update(SLEEP, config={"minutes": [5, 10, 20]})
        self.off()
        self.assertEqual((self.cards(True), self.none()), ([], "Все мини-приложения выключены"))
        self.assertFalse(self.deck.b_add.isHidden() or self.deck.b_set.isHidden())
        with mock.patch.object(F, "open_settings") as f:
            self.menu(self.deck.b_set, "Настроить мини-приложения…")
        f.assert_called_once_with(self.panel, "widgets")
        lib = self.panel.widgets.library
        lib.remove(KEYS)                                                   # one was deleted, the others only off
        self.menu(self.deck.b_add, "Вернуть")
        self.assertEqual({r["module"] for r in lib.records if r["enabled"]}, set(W.START_SET))
        self.assertEqual(lib.get(SLEEP)["config"].get("minutes"), [5, 10, 20])       # as the person had it
        self.assertEqual(self.none(), "")

    def test_an_emptied_list_stays_empty_after_a_restart(self):
        lib = self.panel.widgets.library
        self.tv(ATV, paired=True)
        for n in W.START_SET:
            lib.remove(n)
        lib.update(BROWSER, enabled=False)
        self.panel.sync()
        self.assertEqual(self.none(), "Мини-приложений пока нет")
        self.assertFalse(W.start_set())                                    # FlingPort starts again
        again = W.Library(drawn=(BROWSER,))
        self.assertEqual([(r["module"], r["enabled"]) for r in again.records], [(BROWSER, False)])
        self.assertEqual(W.Library().records, [])                          # as 1.0.0 reads the file

    # --- first runs
    def test_first_run_with_a_chromecast(self):
        self.tv(CC)
        self.assertEqual((self.hint(), self.acts()), (None, []))
        self.assertNotIn(AGENT, self.cards())
        self.assertNotIn(NOW, self.cards())                                # nothing plays
        self.s.status = dict(PLAY)
        self.panel.sync()
        self.assertFalse(self.panel.casting.isHidden())
        self.assertTrue(self.panel.idle.isHidden())
        self.assertIn(BROWSER, self.cards(True))                           # another tab can go there meanwhile
        self.assertTrue(self.panel.c_bar.keys[-1].isHidden())              # and its key isn't there twice
        p, card = self.panel, self.panel.widgets.cards[BROWSER]
        rows = lambda: [w.isHidden() for w in (p.c_clip, p.c_open)]
        self.assertEqual(rows(), [True, True])                             # nor the clipboard and the files
        for _ in range(2):
            self.s.changed.emit()
            self.assertEqual(rows(), [True, True])
        card.fold()
        self.assertEqual(rows(), [False, False])
        card.fold()
        self.assertEqual(rows(), [True, True])
        p.widgets.library.update(BROWSER, enabled=False); p.widgets.sync(); p.sync()
        self.assertEqual(rows(), [False, False])                           # without the card they are here
        p.widgets.library.update(BROWSER, enabled=True); p.widgets.sync(); p.sync()
        self.assertNotIn(NOW, self.cards())                                # one session, one card

    def test_first_run_with_a_paired_tv(self):
        self.tv(ATV, paired=True)
        self.assertIsNone(self.hint())
        self.assertIn("apps", self.acts())
        self.assertTrue(set(self.acts()) & {"shot", "optimize"} == set())  # no ADB
        self.assertTrue(set(self.acts()).isdisjoint(DK.on_cards(self.s, self.deck.on_screen())))
        self.off()
        self.assertEqual(self.acts(), ["source", "apps", "sleep", "settings"])
        with mock.patch.object(DK.CAPS, "state", lambda st, op, tv=None: "no" if op == "inputs" else "yes"):
            self.panel.sync()                                              # a box: nothing to switch to
            self.assertNotIn("source", self.acts())

    def test_first_run_with_another_make(self):
        self.off()
        self.tv(LG, ready=True)
        self.assertIsNone(self.hint())
        self.assertIn("apps", self.acts())
        self.assertNotIn("mirror", self.acts())

    def test_a_card_and_an_action_are_not_the_same_thing_twice(self):
        self.tv(ATV, paired=True)
        self.assertEqual(self.acts(), ["apps"])                            # the timer, the inputs, the settings: cards
        self.off(SLEEP)
        self.assertEqual(self.acts(), ["apps", "sleep"])
        lib = self.panel.widgets.library
        self.off(TOOLS)
        self.assertIn("source", self.acts())
        lib.update(KEYS, config={"keys": [{"name": "In", "icon": "tv", "steps": [{"key": "INPUT"}]}]})
        self.panel.sync()
        self.assertNotIn("source", self.acts())
        lib.update(KEYS, config={"keys": [{"name": "Film", "icon": "tv", "steps": [{"key": "INPUT"}, {"volume": 9}]}]})
        self.panel.sync()
        self.assertIn("source", self.acts())                               # more than the input: another thing

    def test_no_action_the_remote_has_on_any_page(self):
        self.off()
        self.tv(ATV, paired=True)
        self.lay(pad="tabs")
        for page in ("dpad", "num"):
            self.panel.modes.set_mode(page, False)
            self.panel.sync()
            self.assertEqual(self.acts(), ["apps", "sleep"], page)
        self.panel.modes.set_mode("dpad", False)

    # --- the row
    def test_order_by_the_menu_and_no_more_than_four(self):
        self.off()
        self.tv(ATV, paired=True, adb=True)
        DK.step(self.s, "apps", -1)
        self.assertEqual(self.acts(), ["apps", "source", "sleep", "settings"])
        self.assertFalse(self.deck.b_more.isHidden())
        self.assertEqual([n for n, _ in self.menu(self.deck.b_more)], ["Снимок экрана", "Оптимизация ТВ"])
        self.assertTrue(all(not on for n, on in self.menu(self.deck.b_add) if n in ("Снимок экрана", "Мест больше нет: уберите одно действие")))
        DK.turn(self.s, "source", False)
        DK.turn(self.s, "shot", True)
        self.assertEqual(self.acts(), ["apps", "sleep", "settings", "shot"])
        kept = list(self.s.conf["deck_actions"])
        self.tv(CC)                                                        # another TV: another view, the same list
        self.assertEqual((self.acts(), self.s.conf["deck_actions"]), ([], kept))
        self.tv(ATV, paired=True, adb=True)
        self.assertEqual(self.acts(), ["apps", "sleep", "settings", "shot"])

    def test_a_press_goes_to_the_tv_once(self):
        self.off()
        self.tv(ATV, paired=True)
        with mock.patch.object(self.s, "tv_key") as f:
            self.deck.tiles["source"].click()
        f.assert_called_once_with(R.K["input"])
        rx = R.controller(self.s)
        with mock.patch.object(rx, "set_sleep") as f:
            self.menu(self.deck.tiles["sleep"], "30 мин")
        f.assert_called_once_with(30)
        with mock.patch("fling_widgettv.run_tool") as f:
            self.deck.tiles["settings"].click()
        self.assertEqual(f.call_args[0][1], "settings")
        with mock.patch.object(DK.CAPS, "state", lambda *a, **k: "down"), mock.patch.object(self.s, "tv_key") as f:
            self.deck.run("source")                                        # gone since the row was drawn
        f.assert_not_called()
        self.assertTrue(self.s.last_error)

    def test_focus_and_place_survive_a_refresh(self):
        self.off()
        self.tv(ATV, paired=True)
        self._open()
        self.panel.side.windowHandle().requestActivate()
        QTest.qWait(100)
        t = self.deck.tiles["sleep"]
        t.setFocus(Qt.FocusReason.TabFocusReason)
        self.assertTrue(t.hasFocus())
        at = {a: w.geometry() for a, w in self.deck.tiles.items()}
        for _ in range(3):
            self.s.changed.emit()
        self.assertIs(self.deck.tiles["sleep"], t)
        self.assertEqual({a: w.geometry() for a, w in self.deck.tiles.items()}, at)
        DK.step(self.s, "sleep", -1)
        self.assertTrue(self.deck.tiles["sleep"].hasFocus())
        for w in self.deck.tiles.values():
            self.assertGreaterEqual(w.height(), 32)

    def test_scroll_survives_a_refresh(self):
        self.tv(ATV, paired=True, adb=True)
        with mock.patch.object(type(self.panel.screen()), "availableGeometry", lambda _s: QRect(0, 0, 1024, 540)):
            self._open()
            bar = self.panel.side.scroll.verticalScrollBar()
            self.assertGreater(bar.maximum(), 40)
            bar.setValue(40)
            for _ in range(3):
                self.s.changed.emit()
                QTest.qWait(20)
            self.assertEqual(bar.value(), 40)

    def test_a_file_on_its_way(self):
        self.tv(CC)
        m = self.s.media
        m.items, m.order, m.pos, m.phase = [{"src": "C:/x/Holiday.mp4", "title": "Holiday"}], [0], 0, "loading"
        self.addCleanup(lambda: setattr(m, "phase", "idle"))
        self.panel.sync()
        self.assertEqual((self.deck.sent.name.text(), self.deck.sent.state.text()), ("Holiday", "Отправляю…"))
        with mock.patch.object(m, "stop") as f:
            self.deck.sent.stop.click()
        f.assert_called_once_with()
        m.phase, self.s.status = "playing", dict(PLAY)
        self.panel.sync()
        self.assertTrue(self.deck.sent.isHidden())                         # the casting card has it now
        self.tv(SAM, ready=True)
        self.s.sv.server.path = "C:/x/Holiday.mp4"
        self.panel.sync()
        self.assertEqual(self.deck.sent.state.text(), "Отправлено на ТВ")  # it doesn't say that it plays: neither do we

        with mock.patch.object(self.s, "stop") as f:                       # it stops, and the file is no longer given out
            self.deck.sent.stop.click()
        f.assert_called_once_with()
        self.assertEqual(self.s.sv.server.path, "")
        self.assertTrue(self.deck.sent.isHidden())

    def test_set_up_and_the_tools_behind_more(self):
        self.off()
        self.tv(ATV, paired=True, adb=True)
        got = self.menu(self.deck.b_set, "Источник")                       # ticked: a press takes it out
        self.assertEqual([n for n, _ in got], ["Действия", "Источник", "Приложения ТВ", "Таймер сна", "Настройки ТВ",
                                               "Настроить мини-приложения…"])
        self.assertEqual(self.acts(), ["apps", "sleep", "settings"])
        self.assertIn("Вернуть набор", [n for n, _ in self.menu(self.deck.b_set, "Вернуть набор")])
        self.assertEqual(self.acts(), ["source", "apps", "sleep", "settings"])
        with mock.patch.object(F, "open_settings") as f:
            self.menu(self.deck.b_set, "Настроить мини-приложения…")
        f.assert_called_once_with(self.panel, "widgets")
        with mock.patch.object(self.s, "tv_screenshot") as f:
            self.menu(self.deck.b_more, "Снимок экрана")
        f.assert_called_once_with()
        with mock.patch("fling_widgettv.run_tool") as f:
            self.menu(self.deck.b_more, "Оптимизация ТВ")
        self.assertEqual(f.call_args[0][1], "optimize")

    # --- one key once
    def put(self, *names):
        """These modules of FlingPort's, added."""
        lib = self.panel.widgets.library
        for n in names:
            pkg = W.Package(W.read_package(os.path.join(W.assets(), "modules", n)))
            lib.install(pkg, list(pkg.permissions), [], W.bundled_start(os.path.join(W.assets(), "modules", n), "ru"))
        self.panel.sync()

    def lay(self, *hidden, **more):
        p = self.panel
        was = p.layout_now
        self.addCleanup(p.apply_layout, was)
        p.apply_layout({**was, "hidden": list(hidden), **more})
        p.sync()

    SOUND = ["MMM-FlingPortVolume"]
    SINGLES = sorted(G.GONE)

    def test_no_volume_card_beside_the_volume_row(self):
        self.put(*self.SOUND)
        p, lib = self.panel, self.panel.widgets.library
        self.tv(ATV, paired=True)
        self._open()
        self.assertEqual([n for n in self.cards() if n in self.SOUND], [])
        self.assertTrue(all(lib.get(n)["enabled"] for n in self.SOUND))                  # still the person's
        self.assertTrue(all(p.widgets.cards[n].view is None for n in self.SOUND))        # and no page runs
        self.lay("volume")                                                               # taken off the panel
        self.assertFalse(p.b_vol.isVisible())
        self.assertEqual([n for n in self.cards() if n in self.SOUND], self.SOUND)
        self.lay()
        self.assertEqual([n for n in self.cards() if n in self.SOUND], [])

    def test_no_volume_card_among_the_remotes_keys(self):
        self.put(self.SOUND[0])
        p = self.panel
        self.tv(ATV, paired=True)
        self._open()
        self.addCleanup(p.widgets.to_side, self.SOUND[0])
        p.widgets.to_panel(self.SOUND[0], "bottom")
        p.sync()
        self.assertTrue(p.widgets.in_panel(self.SOUND[0]))
        self.assertEqual([h.slot for h in p.slot_hosts.values() if not h.isHidden()], [])     # no gap either
        self.lay("volume")
        self.assertEqual([h.slot for h in p.slot_hosts.values() if not h.isHidden()], ["bottom"])

    def test_the_volume_of_a_chromecast_is_in_its_card(self):
        self.put(self.SOUND[0])
        self.tv(CC)
        self.assertFalse(self.panel.i_vol.isHidden())
        self.assertNotIn(self.SOUND[0], self.cards())
        self.lay("cast")
        self.assertIn(self.SOUND[0], self.cards())

    def test_no_volume_card_in_studio_or_the_small_view(self):
        self.put(*self.SOUND)
        p = self.panel
        self.tv(ATV, paired=True)
        ST.choose(p, "studio", show=True)
        self.ws.append(p._studio)
        self.assertEqual([n for n in self.cards() if n in self.SOUND], [])
        ST.choose(p, "standard", show=True)
        with mock.patch.dict(self.s.conf, {"compact": True}):
            p.sync()
            self.assertTrue(G.SOUND | {"HOME", "BACK"} <= DK.beside(p))
            self.assertEqual([n for n in self.cards() if n in self.SOUND], [])
        p.sync()

    def test_settings_offer_no_double(self):
        import fling_settings as S
        S.F = F
        S._register_phrases()
        self.tv(ATV, paired=True)
        page = U.WidgetsPage(self.s, self.panel.widgets)
        self.addCleanup(page.deleteLater)
        tiles = lambda: {t.title for t in page.more.findChildren(U.MC.AddTile) if t.isVisibleTo(page.more)}
        names = {U.title_of(n) for n in self.SOUND}
        self.assertEqual(tiles() & names, set())
        self.lay("volume")
        self.s.changed.emit()
        QTest.qWait(50)
        self.assertEqual(tiles() & names, names)                                         # offered with the page open
        self.lay()
        page.showEvent(QShowEvent())                                                     # arranged on another page
        QTest.qWait(50)
        self.assertEqual(tiles() & names, set())
        self.put(self.SOUND[0])
        self.assertFalse(page.beside.isHidden())                                         # added before: why it isn't seen
        self.assertIn(U.title_of(self.SOUND[0]), page.beside.text())

    def test_the_singles_are_only_where_the_remote_lost_their_key(self):
        """1.1.0 hid the one-key cards for good, also from who had taken the remote's volume row or its pages off the
        panel: their keys were nowhere then. They are shown and offered where the remote hasn't their key."""
        own = lambda *names: {"MMM-FlingPort" + n for n in names}
        there = lambda: set(self.cards()) & set(self.SINGLES)
        self.addCleanup(G.follow, None)
        self.tv(ATV, paired=True)
        self.lay(pad=None)                                                               # the remote with all its pages
        self.assertFalse(set(CM.offers(self.panel.widgets)) & set(self.SINGLES))         # the remote has every key
        self.lay("volume", pad=None)
        self.assertEqual(set(CM.offers(self.panel.widgets)) & set(self.SINGLES), own("VolStep", "Mute"))
        self.lay(pad=None)
        self.put(*self.SINGLES)
        self.assertEqual(there(), set())
        self.assertFalse(set(CM.offers(self.panel.widgets)) & set(self.SINGLES))
        self.lay("volume", pad=None)                                                               # the row with the level and − / +
        self.assertEqual(there(), own("VolStep", "Mute"))
        self.lay("volume", "modes", "keyboard", pad=None)                                          # and the pages of keys
        self.assertEqual(there(), set(self.SINGLES))
        self.lay(pad="dpad")                                                             # a layout with the arrows alone
        self.assertEqual(there(), own("Play", "Source", "Info", "Channels"))
        self.lay(pad=None)
        self.assertEqual(there(), set())
        lib = self.panel.widgets.library
        self.assertTrue(all(lib.get(n)["enabled"] for n in self.SINGLES))                # the file is as it was

    def test_quick_keys_by_all_pages_of_the_remote(self):
        self.tv(ATV, paired=True)
        p, lib, d = self.panel, self.panel.widgets.library, self.deck
        key = lambda *steps: {"name": "k", "icon": "play", "steps": list(steps)}
        info, pause, home, quiet = ({"key": k} for k in ("INFO", "PLAY_PAUSE", "HOME", "MUTE"))
        lib.update(KEYS, config={"keys": [key(info), key(pause), key(home), key(quiet), key(home, info), key({"launch": "https://example.com/"})]})
        self.addCleanup(p.modes.set_mode, p.modes.mode, False)
        self.lay(pad="tabs")
        for page in ("dpad", "num", "media", "mouse"):                                   # the person's own keys too
            p.modes.set_mode(page, False)
            p.sync()
            self.assertEqual(p.widgets.twice(lib.get(KEYS)), [0, 1, 2, 3], page)
            self.assertIn(KEYS, self.cards())
        self.lay(pad="dpad")                                                             # the one page this layout has
        self.assertEqual(p.widgets.twice(lib.get(KEYS)), [2, 3])

    def test_quick_keys_placed_by_flingport_need_two_of_their_own(self):
        self.tv(ATV, paired=True)
        lib, w = self.panel.widgets.library, self.panel.widgets
        r = lib.get(KEYS)
        r["auto"] = True                                                                 # as the first set brings it
        self.lay(pad="tabs")
        w.refit(); self.panel.sync()
        self.assertNotIn(KEYS, self.cards())                                             # YouTube alone is no card
        self.lay("modes", "volume")                                                      # no remote: Pause and Home are of use
        self.assertIn(KEYS, self.cards())
        self.lay(pad="tabs")
        lib.update(KEYS, config={"keys": [{"name": "k", "steps": [{"launch": "https://example.com/a"}]}]})
        self.assertNotIn("auto", lib.get(KEYS))
        self.panel.sync()
        self.assertIn(KEYS, self.cards())                                                # the person's one key stays

    def test_keys_made_in_an_earlier_flingport_all_stay(self):
        self.tv(ATV, paired=True)
        lib, w = self.panel.widgets.library, self.panel.widgets
        lib.update(KEYS, config={"keys": [{"name": "k", "steps": [{"key": "HOME"}]}]})
        self.assertTrue(w.repeats(KEYS))
        lib.get(KEYS)["kept"] = True
        self.assertEqual(w.twice(lib.get(KEYS)), [])
        w.refit(); self.panel.sync()
        self.assertIn(KEYS, self.cards())
        lib.update(KEYS, height=120)
        self.assertTrue(W.clean_record(lib.get(KEYS)).get("kept"))

    def test_a_quick_key_is_one_size_however_many(self):
        """Its picture; of the page itself, the rule it stands by."""
        css = open(os.path.join(W.assets(), "modules", KEYS, KEYS + ".css"), encoding="utf-8").read()
        self.assertIn("repeat(auto-fill,", css)                                          # auto-fit would stretch a lone key
        seen = []
        for n in (1, 2, 5, 8):
            cfg = {"keys": [{"name": f"Key {i}", "icon": "film", "steps": []} for i in range(n)]}
            with mock.patch.object(MC, "key_tile", lambda p, r, name, pic, chosen=False: seen.append((n, r.width(), r.height(), name))):
                MC.CardPicture(KEYS, cfg).grab()
            self.assertEqual(MC.picture_height(KEYS, cfg), -(-n // 3) * (MC.KEY_H + MC.GAP) - MC.GAP)
        self.assertEqual([sum(s[0] == n for s in seen) for n in (1, 2, 5, 8)], [1, 2, 5, 8])
        self.assertEqual(len({(round(w, 1), h) for _n, w, h, _ in seen}), 1)
        self.assertLess(seen[0][1], MC.WIDE / 2)
        self.assertEqual(seen[0][3], "Key 0")                                            # and its name is on it

    def test_quick_keys_with_nothing_left(self):
        self.tv(ATV, paired=True)
        lib, cards = self.panel.widgets.library, self.panel.widgets
        lib.update(KEYS, config={"keys": [{"name": "k", "steps": [{"key": "HOME"}]}]})
        self.panel.sync()
        self.assertNotIn(KEYS, self.cards())
        self.assertTrue(lib.get(KEYS)["enabled"])
        self.assertIn("quick", CM.offers(cards))                                         # and "Add" opens its settings
        with mock.patch.object(cards, "open_setup") as f:
            self.menu(self.deck.b_add, "Быстрые кнопки")
        f.assert_called_once_with(KEYS)

    def test_a_favourite_beside_and_the_same_app_in_quick_keys(self):
        self.tv(ATV, paired=True)
        keys = [{"name": "YouTube", "steps": [{"launch": YOUTUBE}]}]
        yt = U.TV.app_of(YOUTUBE)["pkg"]
        self.assertEqual(G.twice(keys, {"app:" + yt}), [0])
        self.assertEqual(G.twice(keys, {"app:org.videolan.vlc"}), [])

    def test_a_favourite_in_the_same_card_and_the_same_app_in_quick_keys(self):
        """The person's own "Favourites" stand in the card of the quick keys: YouTube is a tile there, not a key too."""
        self.tv(ATV, paired=True)
        w, lib = self.panel.widgets, self.panel.widgets.library
        key = lambda name, url: {"name": name, "icon": "film", "steps": [{"launch": url}]}
        lib.update(KEYS, config={"keys": [key("YouTube", YOUTUBE), key("A video", YOUTUBE + "watch?v=dQw4w9WgXcQ"),
                                          key("A site", "https://example.com/a")]})
        self.assertEqual(w.twice(lib.get(KEYS)), [])                                     # no tile of it anywhere yet
        self.put(FAVORITES)                                                              # they come with YouTube and a video
        self.assertEqual(lib.get(FAVORITES)["config"]["items"][0]["url"], YOUTUBE)
        self.assertEqual({n for n in self.cards() if G.of(n) == "quick"}, {KEYS, FAVORITES})
        self.assertEqual(w.twice(lib.get(KEYS)), [0])                                    # the video and the site are no tiles
        self.assertEqual(U.AppLink(self.s, w.cards[KEYS]).state().get("twice"), [0])     # what its page is told
        self.assertEqual([n for n, _ in WPL.buttons(w.cards[KEYS])], ["A video", "A site"])   # and the keys without a page
        lib.update(FAVORITES, config={"items": [{"name": "A site", "url": "https://example.com/a"}, {"name": "YT", "url": "https://youtube.com"}]})
        self.assertEqual(w.twice(lib.get(KEYS)), [0])                                    # a link to a page is not an app
        lib.update(KEYS, config={"keys": [key("YouTube", YOUTUBE)]})
        self.panel.sync()
        self.assertEqual({n for n in self.cards() if G.of(n) == "quick"}, {FAVORITES})   # nothing left of the keys: the tiles
        lib.update(FAVORITES, enabled=False)                                             # the tile is gone: the key is back
        self.panel.sync()
        self.assertEqual(w.twice(lib.get(KEYS)), [])
        self.assertIn(KEYS, self.cards())

    def test_the_first_keys_are_the_modules(self):
        with open(os.path.join(W.assets(), "modules", KEYS, KEYS + ".js"), encoding="utf-8") as f:
            js = f.read()
        self.assertEqual([k["name"] for k in DK.FIRST_KEYS], ["MOVIE", "PAUSE", "HOME"])
        self.assertTrue(all(f'name: "{k["name"]}"' in js for k in DK.FIRST_KEYS))

    # --- "Browser"
    def tabs(self, **urls):
        """What the extension told of: browser=url."""
        now = DK.time.monotonic()
        self.addCleanup(self.s.browser_tabs.clear)
        for b, url in urls.items():
            self.s.browser_tab = self.s.browser_tabs[b] = {"url": url, "title": b + " page", "browser": b, "media": None, "at": now}
            self.s.tab = self.s.browser_tab
        self.addCleanup(lambda: setattr(self.s, "browser_tab", None))
        self.addCleanup(lambda: setattr(self.s, "tab", None))
        for p in (mock.patch.object(BC, "exe_of", lambda b: ("x", "y")),
                  mock.patch.object(F.P, "firefox_session_files", lambda: [])):
            p.start()
            self.addCleanup(p.stop)
        self.panel.sync()

    def test_browser_whose_tab_goes(self):
        self.tv(ATV, paired=True)
        self._open()
        self.tabs(Chrome="https://example.com/a", Opera="https://example.com/b")
        b = self.panel.browse
        self.assertTrue(b.isVisible())
        self.assertEqual(list(b.keys), ["Chrome", "Edge", "Opera"])
        self.assertEqual((b.title.text(), b.keys["Opera"].tone), ("Opera page", "tonal"))           # the one used last
        b.keys["Chrome"].click()
        self.assertEqual((b.title.text(), b.keys["Chrome"].tone, b.keys["Opera"].tone), ("Chrome page", "tonal", "quiet"))
        with mock.patch.object(self.s, "cast") as f, mock.patch.object(self.s, "bg", lambda work, done: done(work(), None)):
            b.send.click()
            self.assertEqual(f.call_args[0][0], "https://example.com/a")
            self.s.cast_tab()                                              # the global key: the browser used last
            self.assertEqual(f.call_args[0][0], "https://example.com/b")
        b.keys["Edge"].click()
        self.assertEqual(b.title.text(), "Нет открытой страницы")
        self.assertFalse(b.send.isVisible())
        self.assertTrue(b.ext.isVisible())                                 # asked for: why nothing comes from it
        with mock.patch.object(F, "install_extension") as f:
            b.ext_add.click()
        self.assertEqual(f.call_args[0][2], "Edge")

    def test_browser_reads_the_clipboard_on_its_key_only(self):
        self.tv(ATV, paired=True)
        read = []
        clip = mock.Mock(text=lambda: read.append(1) or "https://example.com/v.mp4")
        with mock.patch.object(F.QApplication, "clipboard", lambda *_: clip), mock.patch.object(self.s, "cast") as f:
            self._open()
            self.tabs(Chrome="https://example.com/a")
            self.panel.browse.keys["Chrome"].click()
            self.assertEqual(read, [])
            self.panel.i_clip.click()
        self.assertEqual((len(read), f.call_args[0][0]), (1, "https://example.com/v.mp4"))

    def test_a_card_put_into_the_panel_stays_there_without_the_second_window(self):
        """1.1.0: where there is no second window (a screen too narrow for it, the compact view) a card the person had
        dragged among the remote's keys was hidden with the rest of the first set, while the list of cards was still
        FlingPort's own. 1.0.0 showed it there."""
        self.tv(ATV, paired=True)
        p, w = self.panel, self.panel.widgets
        first = (NOW, KEYS, SLEEP, TOOLS, AGENT)
        seen = lambda: [n for n in first if n in w.cards and p.isAncestorOf(w.cards[n]) and w.cards[n].isVisibleTo(p)]
        self.addCleanup(w.to_side, SLEEP)
        w.to_panel(SLEEP, "bottom")
        self.assertTrue(w.library.untouched)                                             # a place is no change of the list
        self._open()
        self.assertEqual((p._side, seen()), ("open", [SLEEP]))
        with mock.patch.object(type(p.screen()), "availableGeometry", lambda _s: QRect(0, 0, 600, 1019)):
            p.sync()
            QTest.qWait(30)
            self.assertEqual((p._side, seen()), ("off", [SLEEP]))                        # the others stay away, unasked
            self.assertFalse(p.slot_hosts["bottom"].isHidden())
        with mock.patch.dict(self.s.conf, {"compact": True}):
            p.sync()
            QTest.qWait(30)
            self.assertEqual((p._side, seen()), ("off", [SLEEP]))
        p.sync()
        w.to_side(SLEEP)
        with mock.patch.object(type(p.screen()), "availableGeometry", lambda _s: QRect(0, 0, 600, 1019)):
            p.sync()
            QTest.qWait(30)
            self.assertEqual((p._side, seen()), ("off", []))                             # back with the first set: not under the remote

    def test_browser_keys_all_have_a_tip(self):
        self.tv(ATV, paired=True)
        self._open()
        self.tabs(Chrome="https://example.com/a", Edge="https://example.com/b")
        b = self.panel.browse
        keys = [*b.keys.values(), b.b_clip]
        self.assertEqual(len(keys), 3)
        for k in keys:                                   # the copied link had one, the tabs beside it had none
            self.assertTrue(k.toolTip())
            self.assertEqual(k.toolTip(), k.accessibleName())

    def test_browser_is_a_card_like_the_others(self):
        self.tv(ATV, paired=True)
        self._open()
        p, c = self.panel, self.panel.widgets
        body = p.browse
        self.assertTrue(p.side.isAncestorOf(body) and body.isVisible())
        c.to_panel(BROWSER, "bottom")
        self.assertTrue(p.slot_hosts["bottom"].isAncestorOf(body) and body.isVisible())
        c.to_side(BROWSER)
        self.assertTrue(p.side.isAncestorOf(body) and body.isVisible())
        c.cards[BROWSER].fold()
        self.assertFalse(body.isVisible())
        c.cards[BROWSER].fold()
        self.assertTrue(body.isVisible())
        self.menu(lambda: CM.show(c.cards[BROWSER]), "Скрыть карточку")
        self.assertNotIn(BROWSER, self.cards(True))
        self.assertFalse(body.isVisible())
        self.s.status = dict(PLAY)
        p.sync()
        self.assertTrue(p.casting.isVisible())                             # what plays keeps its keys
        self.menu(p.deck.b_add, "Браузер")
        self.assertTrue(body.isVisible())
        c.step(BROWSER, 1)
        order = [r["module"] for r in W.Library(drawn=(BROWSER,)).records]
        self.assertEqual(order.index(BROWSER), 1)                          # its place outlives a restart

    def test_browser_without_tabs_keeps_the_clipboard_and_files(self):
        self.tv(ATV, paired=True)
        self._open()
        self.tabs(Chrome="https://example.com/a")
        with mock.patch.dict(self.s.conf, {"hide_tabs": True}):
            self.panel.sync()
            b = self.panel.browse
            self.assertEqual((list(b.keys), b.send.isVisible(), b.tab_box.isVisible(), b.ext.isVisible()), ([], False, False, False))
            self.assertTrue(b.b_clip.isVisible() and b.open.isVisible())
        self.panel.sync()

    # --- one menu for every card
    def test_a_refresh_after_the_panel_is_gone(self):
        """The panel is made anew (theme, language) while the second window's refresh is on its way."""
        self.tv(ATV, paired=True)
        self._open()
        p, wrong = F.Panel(F.State()), []
        p.state.devices, p.state.device = [ATV], ATV
        p.sync()
        cards, deck, side = p.widgets, p.deck, p.side
        self.assertIn(BROWSER, cards.cards)
        with mock.patch.object(sys, "excepthook", lambda *a: wrong.append(a[1])):
            cards.changed()
            sip.delete(p)
            QTest.qWait(400)                                                # the refresh that was on its way
            deck.sync()
            if not sip.isdeleted(cards):
                cards.cards[BROWSER].stop()
                cards.push()
        self.assertEqual(wrong, [])
        if not sip.isdeleted(side):
            side.deleteLater()

    def test_no_card_is_ever_a_window_of_its_own(self):
        """Shown before it has its place, a card flashed on the screen and closed whatever menu was open."""
        seen = []

        class Watch(QObject):
            def eventFilter(self, o, e):
                if e.type() == QEvent.Type.Show and isinstance(o, (U.Cards, U.Card, U.GroupCard, F.BC.Body)) and o.isWindow():
                    seen.append(type(o).__name__)
                return False
        w = Watch()
        F.QApplication.instance().installEventFilter(w)
        self.addCleanup(F.QApplication.instance().removeEventFilter, w)
        self.tv(ATV, paired=True)
        self._open()
        lib = self.panel.widgets.library
        for n in (BROWSER, SLEEP):
            lib.switch(n, False)
            lib.switch(n, True)
        QTest.qWait(50)
        p = F.Panel(F.State())
        self.ws.append(p)
        self.assertEqual(seen, [])

    def test_the_menu(self):
        self.tv(ATV, paired=True)
        self._open()
        c = self.panel.widgets
        names = lambda n: [t for t, _ in self.menu(lambda: CM.show(c.units[n]))]
        self.assertEqual(names(SLEEP), ["Выше", "Ниже", "Перенести в панель", "Свернуть мини-приложение", "Настройки мини-приложения",
                                        "Скрыть карточку", "Добавить", "Скрыть второе окно"])
        self.assertNotIn("Обновить", names(BROWSER))                       # no page in either
        self.assertIn("Обновить", [x.text() for x in c.cards[NOW].menu().actions()])
        with mock.patch.object(c.units[SLEEP], "menu", wraps=c.units[SLEEP].menu) as f:
            ev = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(5, 5), c.units[SLEEP].mapToGlobal(QPoint(5, 5)))
            CM._closed_at = -1e9
            with mock.patch.object(QMenu, "exec", lambda *a: None):
                F.QApplication.sendEvent(c.units[SLEEP].title, ev)         # anywhere on it
                CM.from_page(c.units[SLEEP])                               # and the page tells of the same press
            f.assert_called_once_with()

    def test_the_menu_by_keyboard(self):
        import fling_access as ACC
        self.tv(ATV, paired=True)
        self._open()
        p, seen = self.panel, []
        card = p.widgets.cards[BROWSER]
        with mock.patch.object(CM, "show", lambda c, at=None: seen.append(c)), \
                mock.patch.object(ACC, "current", lambda _p: p.i_clip):
            self.assertTrue(ACC.hook_key(p, 0x5D, False, False))
            self.assertTrue(ACC.hook_key(p, 0x79, True, False))
            self.assertFalse(ACC.hook_key(p, 0x79, False, False))          # F10 alone is not ours
            self.assertEqual(seen, [card, card])
        with mock.patch.object(ACC, "current", lambda _p: p.widgets.units[SLEEP].more):
            self.assertIn(p.widgets.units[SLEEP].more, ACC.controls(p))    # Tab reaches "…", and the keys of the card
            self.assertIn(p.i_clip, ACC.controls(p))

    def test_hiding_takes_the_whole_group(self):
        self.tv(ATV, paired=True, adb=True)
        lib = self.panel.widgets.library
        CM.hide(self.panel.widgets, TOOLS)
        self.assertEqual([lib.get(n)["enabled"] for n in (TOOLS, AGENT)], [False, False])
        self.assertIn("tv", CM.offers(self.panel.widgets))
        CM.add(self.panel.widgets, "tv")
        self.assertEqual([lib.get(n)["enabled"] for n in (TOOLS, AGENT)], [True, True])

    def stand(self):
        """(the cards of the second window from the top, {a place in the panel: its cards}), as they are seen."""
        w = self.panel.widgets
        seen = lambda lay: [n for i in range(lay.count()) for n, u in w.units.items() if lay.itemAt(i).widget() is u and not u.isHidden()]
        return seen(w.lay), {slot: seen(h.lay) for slot, h in self.panel.slot_hosts.items() if seen(h.lay)}

    def test_a_hidden_card_comes_back_to_its_place(self):
        self.tv(ATV, paired=True, adb=True)
        p, w, lib = self.panel, self.panel.widgets, self.panel.widgets.library
        self.addCleanup(lambda: [w.to_side(n) for n in (BROWSER, KEYS, SLEEP)])
        self.lay("modes")                                                                # the quick keys have work then
        again = ((KEYS, "quick"), (BROWSER, BROWSER), (SLEEP, "night"))
        self.assertEqual(self.stand(), ([BROWSER, KEYS, SLEEP, TOOLS], {}))
        for name, unit in again:                                                         # in the second window
            CM.hide(w, name)
            self.assertNotIn(name, self.stand()[0])
            CM.add(w, unit)
            self.assertEqual(self.stand(), ([BROWSER, KEYS, SLEEP, TOOLS], {}), name)
        w.to_panel(SLEEP, "top"); w.to_panel(BROWSER, "top"); w.to_panel(KEYS, "top", before=BROWSER)
        w.to_panel(TOOLS, "bottom")
        there = ([], {"top": [SLEEP, KEYS, BROWSER], "bottom": [TOOLS]})
        self.assertEqual(self.stand(), there)
        for name, unit in again:                                                         # in the panel, where the person put it
            CM.hide(w, name)
            self.assertEqual(self.stand(), ([], {"top": [n for n in there[1]["top"] if n != name], "bottom": [TOOLS]}), name)
            CM.add(w, unit)
            self.assertEqual(self.stand(), there, name)
        CM.hide(w, KEYS)
        self.assertEqual(U.WP.Places.load(self.s.conf).slot_of(KEYS), "top")             # in the settings: after a restart too
        lib.remove(KEYS)                                                                 # deleted with its data: no place is kept
        self.assertIsNone(U.WP.Places.load(self.s.conf).slot_of(KEYS))

    def test_the_timer_is_told_once(self):
        self.tv(ATV, paired=True)
        self._open()
        p, rx = self.panel, R.controller(self.s)
        with mock.patch.object(type(rx), "sleep_left", property(lambda _s: 900.0)):
            p.sync()
            self.assertTrue(p.widgets.cards[SLEEP].isVisible())
            self.assertFalse(p.r_sleep.isVisible() or p.r_sleep_alone.isVisible())
            p.widgets.units[SLEEP].fold()
            self.assertTrue(p.r_sleep.isVisible())
            p.widgets.units[SLEEP].fold()
            self.assertFalse(p.r_sleep.isVisible())
        p.sync()

    def test_now_on_tv_says_no_volume_beside_the_row(self):
        self.tv(ATV, paired=True)
        self.s.tv_volume = {"level": 20, "max": 100, "muted": False}
        api = U.AppLink(self.s, self.panel.widgets.cards[NOW])
        self.assertEqual((api.state()["volume"], api.state()["sound"]), (None, None))
        self.lay("volume")
        self.assertEqual(api.state()["volume"], 20)

    # --- the window and its words
    def test_the_window_is_as_tall_as_its_cards_and_keeps_still(self):
        p = self.panel
        self.tv(ATV, online=False, paired=True)
        self._open()
        QTest.qWait(200)
        self.assertLess(p.side.height(), p.height())
        self.assertEqual(p.side.geometry().bottom(), p.geometry().bottom())
        at, seen = p.side.geometry(), set()
        for _ in range(8):
            self.s.changed.emit()
            QTest.qWait(30)
            seen.add(p.side.geometry().getRect())
        self.assertEqual(seen, {at.getRect()})

    def test_one_word_for_one_thing(self):
        p, b = self.panel, self.deck.hint.buttons
        self.tv(None)
        self.assertEqual((p.switch.text().strip(), b["find"].text()), ("Найти ТВ", "Найти ТВ"))
        self.assertEqual(b["find"].tone, "quiet")                                        # the filled one is the panel's
        self.tv(ATV)
        b = self.deck.hint.buttons
        self.assertEqual((p.r_setup_pair.text().strip(), b["connect"].text()), ("Подключить", "Подключить"))
        self.assertEqual(b["connect"].tone, "quiet")

    def test_turn_on_for_a_device_that_is_only_cast_to(self):
        p = self.panel
        self.tv(CC)
        self.assertFalse(p.r_setup_wake.isHidden())
        sent = []
        with mock.patch.object(F, "catt_run", lambda a, **k: sent.append(a)), \
                mock.patch.object(self.s, "bg", lambda work, done: work()):
            self.s.wake()                                                                # a page on, and off again
        self.assertEqual([a[2] for a in sent], ["cast_site", "stop"])
        self.s.status = dict(PLAY)
        p.sync()
        self.assertTrue(p.r_setup_wake.isHidden())                                       # it would end what plays
        self.tv({**CC, "name": "Kitchen", "model": "Nest Mini"})
        self.assertTrue(p.r_setup_wake.isHidden())

    def test_studio_shows_the_same(self):
        p = self.panel
        self.tv(None)
        ST.choose(p, "studio", show=True)
        w = p._studio
        self.ws.append(w)
        self.assertTrue(w.hint.isAncestorOf(self.deck.hint) and self.deck.hint.isVisible())
        self.assertTrue(w.parts["tvs"].none.isHidden() and w.cast.isHidden())
        self.assertEqual(self.cards(True), [])
        self.tv(ATV, paired=True)
        self.assertTrue(w.acts.isVisible() and w.apps.isVisible())
        self.assertIn(TOOLS, self.cards())                                 # the first set: it was a heading over nothing
        ST.choose(p, "standard", show=True)
        self.assertTrue(p.side.isAncestorOf(self.deck.acts) and p.side.isAncestorOf(self.deck.low))


class Apps(Deck):
    """The TV's apps: what is known, what isn't and why."""

    def sheet(self, got=None, error=None):
        self._open()
        rx = R.controller(self.s)
        self.calls = []

        def tv_apps(on_done):
            self.calls.append(on_done)
            rx._tv_apps[self.s.ip] = got                     # None: on its way, as the remote keeps it
            return got
        p = mock.patch.object(rx, "tv_apps", tv_apps)
        p.start()
        self.addCleanup(p.stop)
        self.panel.open_apps(self.panel.dev_name)
        w = self.panel._tvapps
        self.addCleanup(w.hide)
        if error is not None:
            self.calls[0]([], error)
        return w

    def names(self, w):
        return [(R.tile_name(r.app), r.pinned) for r in w.rows]

    def favs(self, *apps):
        R.set_fav_apps(self.s, list(apps))

    def test_no_favourites_open_the_list(self):
        self.tv(ATV, paired=True)
        self.favs()
        self.panel.sync()
        b = self.panel.grid_box.plus
        self.assertEqual(b.text().strip(), "Выбрать приложения")
        self._open()
        b.click()
        w = self.panel._tvapps
        self.assertTrue(w.isVisible())
        name = self.names(w)[0][0]
        w.rows[0].star.click()
        self.assertEqual(self.names(w)[0], (name, True))                   # marked, not there twice
        self.assertEqual([n for n, _ in self.names(w)].count(name), 1)
        self.assertEqual([R.tile_name(a) for a in R.fav_apps(self.s)], [name])
        w.rows[0].star.click()
        self.assertEqual(R.fav_apps(self.s), [])
        w.hide()

    def test_the_whole_list_pinned_first_then_by_name(self):
        self.tv(ATV, paired=True, adb=True)
        self.favs({"name": "VLC", "pkg": "org.videolan.vlc"})
        w = self.sheet(["zz.example.zebra", "org.videolan.vlc", "aa.example.apple"])
        self.assertEqual(self.names(w), [("VLC", True), ("Apple", False), ("Zebra", False)])
        with mock.patch.object(R.controller(self.s), "launch") as f:
            w.rows[1].click()
        self.assertEqual(f.call_args[0][0]["pkg"], "aa.example.apple")
        f.call_args[0][1](None)                                            # asked, the TV doesn't say
        self.assertEqual(w.foot.text(), "Отправлено на ТВ: Apple")
        f.call_args[0][1](True)
        self.assertEqual(w.foot.text(), "Открыто: Apple")

    def test_why_there_is_no_list(self):
        self.tv(ATV)                                                       # no permission yet
        self.favs()
        w = self.sheet()
        self.assertEqual((w.lst.state, w.fix.text()), ("ask", "Подключить"))
        self.assertTrue(w.pack.isHidden())                                 # nothing could open what is added
        with mock.patch.object(self.s, "start_pairing") as f:
            w.fix.click()
        f.assert_called_once_with()

    def test_an_empty_answer_a_failure_and_the_wait(self):
        self.tv(ATV, paired=True, adb=True)
        self.favs({"name": "VLC", "pkg": "org.videolan.vlc"})
        w = self.sheet()
        self.assertEqual(w.lst.state, "load")
        self.assertTrue(w.pack.isHidden())
        self.calls[0]([], None)
        self.assertEqual((w.lst.state, w.fix.text(), self.names(w)), ("empty", "Повторить", [("VLC", True)]))
        self.assertFalse(w.pack.isHidden())                                # ADB opens any package
        w.fix.click()
        self.assertEqual((len(self.calls), w.lst.state), (2, "load"))
        self.calls[1]([], RuntimeError("x"))
        self.assertEqual((w.lst.state, w.say.text()), ("fail", "Список приложений не получен."))
        self.assertEqual(R.fav_apps(self.s)[0]["pkg"], "org.videolan.vlc") # a failure takes nothing away

    def test_a_tv_that_opens_nothing(self):
        self.tv(CC)
        self.assertEqual(TA.listing(self.s).state, "no")
        self.assertIsNone(TA.listing(self.s).button)

    def test_a_samsung_that_sent_no_list(self):
        self.tv(SAM, ready=True)
        with mock.patch.object(self.s.sv, "tv_apps", lambda: []):
            self.assertEqual(TA.listing(self.s, waited=0).state, "load")
            late = TA.listing(self.s, waited=99)
            self.assertEqual((late.state, late.button), ("usual", "retry"))
        with mock.patch.object(self.s.sv, "tv_apps", lambda: [("YouTube", "111299001912")]):
            self.assertEqual([a["name"] for a in TA.listing(self.s).apps], ["YouTube"])

    def test_nothing_found_and_back(self):
        self.tv(ATV, paired=True, adb=True)
        self.favs({"name": "VLC", "pkg": "org.videolan.vlc"})
        pk = [f"aa.example.app{i}" for i in range(12)]
        w = self.sheet(pk)
        n = len(w.rows)
        self.assertFalse(w.find.isHidden())
        w.find.setText("app3")
        self.assertEqual(self.names(w), [("App3", False)])
        w.find.setText("nothing")
        self.assertEqual((w.rows, w.fix.text(), w.say.text()), ([], "Сбросить фильтры", "Среди приложений такого нет"))
        w.fix.click()
        self.assertEqual((len(w.rows), w.find.text(), self.names(w)[0]), (n, "", ("VLC", True)))

    def test_another_tv_meanwhile(self):
        self.tv(ATV, paired=True, adb=True)
        self.favs()
        w = self.sheet()
        first = self.calls[0]
        self.tv({**ATV, "ip": "192.0.2.77"}, paired=True, adb=True)
        w.sync()
        first(["org.videolan.vlc"], None)                                  # the first TV's answer comes late
        self.assertNotIn("org.videolan.vlc", [r.app.get("pkg") for r in w.rows if not r.pinned])

    def test_the_remote_asked_first(self):
        """Its answer goes to the remote's own row: the list here must not wait for ever."""
        self.tv(ATV, paired=True, adb=True)
        self.favs()
        w = self.sheet()
        rx = R.controller(self.s)
        self.assertTrue(w._late.isActive())
        rx._tv_apps[self.s.ip] = ["aa.example.apple"]
        w.sync()
        self.assertEqual([n for n, _ in self.names(w)], ["Apple"])
        w.hide()
        w.closed_at = -1e9                                   # not the click that closed it: a new one
        w = self.sheet()
        rx._tv_apps.pop(self.s.ip)
        w.sync()
        self.assertEqual(w.lst.state, "fail")

    def test_one_app_once_and_a_page_of_it_apart(self):
        self.tv(ATV, paired=True, adb=True)
        yt = "com.google.android.youtube.tv"
        self.favs({"name": "Cartoons", "pkg": yt, "link": "https://www.youtube.com/watch?v=1"})
        w = self.sheet([yt, "com.google.android.youtube.tvmusic", "a.b.player", "c.d.player"])
        self.assertEqual(self.names(w)[0], ("Cartoons", True))
        self.assertEqual(sorted(r.app["pkg"] for r in w.rows[1:]), ["a.b.player", "c.d.player", yt, "com.google.android.youtube.tvmusic"])


def load_tests(loader, _tests, _pattern):
    """The base classes' own tests run in their files."""
    out = unittest.TestSuite()
    for cls, base in ((Deck, M.PanelTest), (Apps, Deck)):
        for n in loader.getTestCaseNames(cls):
            if n not in dir(base):
                out.addTest(cls(n))
    return out


if __name__ == "__main__":
    unittest.main()
