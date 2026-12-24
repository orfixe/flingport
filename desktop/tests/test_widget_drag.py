# SPDX-License-Identifier: MIT
"""Widgets dragged from the second window into the panel and back (fling_widgetplaces,
fling_widgetdrag). Run: python -m unittest discover -s desktop/tests"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtCore import QPoint, QRect  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QWidget  # noqa: E402

import fling_layout as LY  # noqa: E402
import fling_widgetdrag as WD  # noqa: E402
import fling_widgetplaces as WP  # noqa: E402
import fling_widgets as W  # noqa: E402
import fling_widgetui as U  # noqa: E402

F = M.F


class PlacesTest(unittest.TestCase):
    def test_store_and_read_back(self):
        conf = {}
        p = WP.Places()
        p.place("A", "after:modes")
        p.place("B", "top")
        p.place("C", "after:modes")
        p.save(conf)
        self.assertEqual(conf["panelWidgetPlaces"], {"entries": [
            {"id": "A", "slot": "after:modes"}, {"id": "C", "slot": "after:modes"}, {"id": "B", "slot": "top"}]})
        back = WP.Places.load(json.loads(json.dumps(conf)))
        self.assertEqual(back.ids("after:modes"), ["A", "C"])
        back.remove("A"); back.remove("B"); back.remove("C")
        back.save(conf)
        self.assertNotIn("panelWidgetPlaces", conf)            # empty: the key goes

    def test_junk_and_unknown_slots(self):
        p = WP.Places.load({"panelWidgetPlaces": {"entries": [
            {"id": "A", "slot": "after:nowhere"}, {"id": "B", "slot": "bottom"}, {"id": "B", "slot": "top"},
            "x", {"id": 5, "slot": "top"}, {"id": "", "slot": "top"}]}})
        self.assertEqual(p.entries, [{"id": "B", "slot": "bottom"}])
        for junk in (None, 5, [], {"entries": "x"}):
            self.assertEqual(WP.Places.load({"panelWidgetPlaces": junk}).entries, [])
        p.place("C", "after:nowhere")
        self.assertEqual(p.slot_of("C"), "bottom")

    def test_before_and_back(self):
        p = WP.Places()
        for w in "ABC":
            p.place(w, "after:tv")
        p.place("C", "after:tv", before="A")
        self.assertEqual(p.ids("after:tv"), ["C", "A", "B"])
        p.place("A", "after:tv", before="Z")                    # not in the slot: last
        self.assertEqual(p.ids("after:tv"), ["C", "B", "A"])
        p.remove("B")
        self.assertNotIn("B", p)
        self.assertTrue(p.keep_only({"A"}))
        self.assertEqual(p.ids("after:tv"), ["A"])

    def test_a_place_not_on_screen_shows_at_the_bottom(self):
        p = WP.Places()
        p.place("A", "after:apps"); p.place("B", "bottom"); p.place("C", "top")
        view = p.shown({"after:tv"})
        self.assertEqual((view["bottom"], view["top"], view["after:apps"]), (["A", "B"], ["C"], []))
        self.assertEqual(p.slot_of("A"), "after:apps")          # the place is kept
        self.assertEqual(p.shown({"after:apps"})["after:apps"], ["A"])

    def test_up_and_down(self):
        p = WP.Places()
        p.place("A", "after:tv"); p.place("B", "after:tv")
        on = {"after:tv", "after:apps"}
        self.assertTrue(p.step("B", -1, on))
        self.assertEqual(p.ids("after:tv"), ["B", "A"])
        self.assertTrue(p.step("B", -1, on))                    # first in its slot: into the one above
        self.assertEqual((p.slot_of("B"), p.ids("after:tv")), ("top", ["A"]))
        self.assertFalse(p.step("B", -1, on))                   # nowhere higher
        self.assertTrue(p.step("A", 1, on))
        self.assertEqual(p.slot_of("A"), "after:apps")

    def test_what_a_drag_carries(self):
        self.assertEqual(WP.dragged(WP.drag_text("MMM-x")), "MMM-x")
        for junk in ("MMM-x", "flingport-widget:", None, 3, "https://flingport-widget:x"):
            self.assertIsNone(WP.dragged(junk))


class LibraryOrderTest(unittest.TestCase):
    def test_put_before(self):
        lib = W.Library(tempfile.mkdtemp(prefix="fling-test-"))
        for n in "ABC":
            lib.install(W.Package({n + ".js": f'Module.register("{n}", {{}})'.encode()}), [], [])
        lib.put_before("C", "A")
        self.assertEqual([r["module"] for r in lib.records], ["C", "A", "B"])
        lib.put_before("C", None)
        self.assertEqual([r["module"] for r in W.Library(lib.root).records], ["A", "B", "C"])


class FakeView(QWidget):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setStyleSheet("background:#3a6")

    def start(self):
        pass

    def stop(self):
        pass

    def run(self, js, done=None):
        pass


class FakeEngine(U.Engine):
    def problem(self):
        return None

    def make_view(self, page):
        return FakeView(page)


class DragTest(M.Base):
    def setUp(self):
        super().setUp()
        P = M.P
        for p in (mock.patch.object(P.RemoteKeyHook, "start", lambda self, *a, **k: None),
                  mock.patch.object(P.GlobalHotkey, "start", lambda self, *a, **k: None),
                  mock.patch.object(P, "foreground_foreign", lambda *a: False),
                  mock.patch.object(P, "outside_click", lambda: False),
                  mock.patch.object(F.State, "refresh", lambda self, *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)
        self.panel = F.Panel(F.State())
        self.ws.append(self.panel)
        self.saved = 0
        for p in (mock.patch.object(F, "save_conf", lambda conf: setattr(self, "saved", self.saved + 1)),
                  mock.patch.object(type(self.panel.screen()), "availableGeometry", lambda s: QRect(0, 0, 1707, 1019))):
            p.start()
            self.addCleanup(p.stop)
        p = self.panel
        self.ws.append(p.side)
        p.state.catt_ok = True
        p.state.conf.pop("compact", None)
        p.state.conf.pop("panelWidgetPlaces", None)
        c = self.cards = p.widgets
        c.library.update(F.BC.NAME, enabled=False)                       # only the two below
        c.places = WP.Places()
        c.engine = FakeEngine(c.library)
        self.addCleanup(lambda: [c.library.remove(r["module"]) for r in list(c.library.records)])
        for n in ("A", "B"):
            c.library.install(W.Package({n + ".js": f'Module.register("{n}", {{}})'.encode()}), [], [])
        p.sync()
        p.show_panel()
        QTest.qWait(400)

    def where(self, name):
        card = self.cards.cards[name]
        host = card.parentWidget()
        return host.slot if isinstance(host, WD.SlotHost) else "side" if self.panel.side.isAncestorOf(card) else None

    def test_to_the_panel_and_back(self):
        p, c = self.panel, self.cards
        self.assertEqual((self.where("A"), self.where("B")), ("side", "side"))
        c.to_panel("A", "top")
        self.assertEqual(self.where("A"), "top")
        self.assertTrue(p.body.isAncestorOf(c.cards["A"]))
        self.assertEqual(p.state.conf["panelWidgetPlaces"], {"entries": [{"id": "A", "slot": "top"}]})
        self.assertTrue(c.cards["A"].view is not None)          # loaded again in the panel
        c.to_side("A")
        self.assertEqual(self.where("A"), "side")
        self.assertNotIn("panelWidgetPlaces", p.state.conf)

    def test_all_in_the_panel_leave_no_empty_column(self):
        c = self.cards
        c.to_panel("A"); c.to_panel("B")
        self.assertFalse(c.isVisible())
        self.assertTrue(c.open)                                  # the panel's cards still run
        self.assertEqual(c.places.ids("bottom"), ["A", "B"])

    def test_a_hidden_block_sends_its_widgets_to_the_bottom(self):
        p, c = self.panel, self.cards
        c.to_panel("A", "after:keyboard")
        p.blocks["keyboard"].hide()                              # hidden in the layout, or no TV yet
        c.place()
        self.assertEqual((self.where("A"), c.places.slot_of("A")), ("bottom", "after:keyboard"))
        p.blocks["keyboard"].show()
        c.place()
        self.assertEqual(self.where("A"), "after:keyboard")

    def test_menu_has_the_way_without_a_mouse(self):
        c = self.cards
        texts = [a.text() for a in c.cards["A"].menu().actions()]
        # the menu's texts go through tr() in QMenu.addAction once the app installs its translation:
        # alone this test has them as written, after a test that started the app on an English
        # system it has them in English
        self.assertTrue({"Перенести в панель", "Move to the panel"} & set(texts), texts)
        c.to_panel("A")
        m = c.cards["A"].menu()
        back = next(a for a in m.actions()
                    if a.text() in ("Вернуть во второе окно", "Back to the second window"))
        back.trigger()
        self.assertEqual(self.where("A"), "side")
        c.step("A", 1)                                           # ↓ in the second window
        self.assertEqual(c.side_names(), ["B", "A"])
        self.assertFalse(c.can_step("A", 1))

    def drag(self, name):
        card = self.cards.cards[name]
        s = WD.Session(self.cards, card, card.grip.mapToGlobal(card.grip.rect().center()))
        return s

    def test_drag_into_a_slot(self):
        self.panel.blocks["volume"].show()                       # as with a TV that answers
        for self.os in (False, True):
            c = self.cards
            s = self.drag("B")
            self.assertTrue(WD.active())
            QTest.qWait(250)
            target = next(t for t in s.targets if t.where == "after:volume")
            s.move(target.mapToGlobal(target.rect().center()))
            self.assertTrue(target.hot)
            QTest.qWait(200)
            self.assertEqual(target.height(), WD.TARGET_HOT_H)
            frame = self.panel.grab()                            # it draws (smoke)
            self.assertFalse(frame.isNull() or s.ghost.grab().isNull())
            s.drop()
            QTest.qWait(300)
            self.assertFalse(WD.active())
            self.assertEqual(c.places.slot_of("B"), "after:volume")
            self.assertEqual(self.where("B") in ("after:volume", "bottom"), True)
            self.assertFalse(any(isinstance(w, WD.Target) for w in self.panel.findChildren(WD.Target)
                                 if not w.isHidden()))
            c.to_side("B")

    def test_drag_back_to_the_side_window_in_order(self):
        c = self.cards
        c.to_panel("B", "top")
        self.os = False
        s = self.drag("B")
        a = c.cards["A"]
        s.move(a.mapToGlobal(QPoint(10, 2)))                     # above A's middle: before A
        self.assertIs(s.hot, s.side_target)
        s.drop()
        self.assertEqual((self.where("B"), c.side_names()), ("side", ["B", "A"]))

    def test_esc_cancels(self):
        c = self.cards
        self.os = True
        s = self.drag("A")
        target = next(t for t in s.targets if t.where == "top")
        QTest.qWait(200)
        s.move(target.mapToGlobal(target.rect().center()))
        self.assertTrue(self.panel._escape is not None and WD.cancel_active())
        QTest.qWait(400)
        self.assertFalse(WD.active())
        self.assertEqual((self.where("A"), c.places.entries), ("side", []))
        self.assertEqual(c.cards["A"].maximumHeight(), WD.MAX_H)
        self.assertTrue(self.panel.isVisible())                  # Esc took the drag, not the panel

    def test_a_drop_elsewhere_puts_it_back(self):
        self.os = False
        s = self.drag("A")
        s.move(QPoint(-500, -500))
        self.assertIsNone(s.hot)
        s.drop()
        self.assertEqual(self.where("A"), "side")
        self.assertEqual(self.cards.places.entries, [])


if __name__ == "__main__":
    unittest.main()
