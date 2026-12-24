# SPDX-License-Identifier: MIT
"""The forms of "Favourites for the TV" and "Quick keys", and the notice that the break is over.
Run: python -m unittest discover -s desktop/tests"""
import copy
import os
import sys
import tempfile
import time
import unittest
import unittest.mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME                                   # never the user's fling.json / TVs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtWidgets import QApplication, QDialog  # noqa: E402

APP = QApplication.instance() or QApplication([])
import fling_app as A  # noqa: E402
import fling_miniforms as M  # noqa: E402
import fling_remote as R  # noqa: E402
import fling_settings as S  # noqa: E402
import fling_widgets as W  # noqa: E402
import fling_widgetui as U  # noqa: E402
sys.path.insert(0, os.path.dirname(__file__))
from test_widget_ui import FakeEngine  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        for p in (unittest.mock.patch.object(A.State, "refresh", lambda *a, **k: None),
                  unittest.mock.patch.object(A.State, "scan", lambda *a, **k: None),
                  unittest.mock.patch.object(A, "LANG", "ru")):
            p.start()
            self.addCleanup(p.stop)
        A.T = A.Theme(APP, A.load_conf())
        S.F = A
        S._register_phrases()
        self.lib = W.Library(tempfile.mkdtemp(prefix="fling-test-"))

    def install(self, name, config=None):
        path = next(p for p in W.bundled() if os.path.basename(p) == name)
        start = W.bundled_start(path, "ru")
        if config is not None:
            start = {**start, "config": config}
        return self.lib.install(W.Package(W.read_package(path)), [], [], start)

    def form(self, name, config=None):
        d = M.form_for(name)(self.lib, self.install(name, config))
        self.addCleanup(d.deleteLater)
        return d

    @staticmethod
    def type(field, text):
        field.setText(text)
        field.textEdited.emit(text)                          # as typed: setText alone is the program's own

    @staticmethod
    def lines(lst):
        return [lst.item(i).text() for i in range(lst.count())]


class Favorites(Base):
    def test_starts_with_what_the_card_shows_and_changes_nothing_by_itself(self):
        d = self.form(M.FAVORITES)
        before = copy.deepcopy(self.lib.get(M.FAVORITES)["config"])
        self.assertGreater(d.list.count(), 0)
        d.accept()
        self.assertEqual(self.lib.get(M.FAVORITES)["config"], before)

    def test_add_edit_colour_move_remove(self):
        mine = {"items": [{"name": "Кино", "url": "https://example.com/kino", "color": "#123456", "extra": 1},
                          {"name": "Два", "url": "https://example.com/2"}], "columns": 2}
        d = self.form(M.FAVORITES, mine)
        self.assertEqual(self.lines(d.list), ["Кино", "Два"])
        self.assertTrue(d.colours["#123456"].isChecked())    # a colour of one's own keeps its place in the row
        d.add_.click()
        self.assertEqual(d.current(), {})
        self.type(d.link, "ru.wikipedia.org/wiki/Кино")
        self.assertEqual(d.list.currentItem().text(), "ru.wikipedia.org")
        d.colours["#1a66c8"].click()
        d.up.click()
        self.assertEqual(self.lines(d.list), ["Кино", "ru.wikipedia.org", "Два"])
        d.list.setCurrentRow(2)
        d.rm.click()
        d.add_.click()                                       # added and left empty: simply not there
        d.accept()
        self.assertEqual(d.result(), QDialog.DialogCode.Accepted)
        got = self.lib.get(M.FAVORITES)["config"]
        self.assertEqual(got["columns"], 2)
        self.assertEqual(got["items"], [mine["items"][0], {
            "url": "https://ru.wikipedia.org/wiki/%D0%9A%D0%B8%D0%BD%D0%BE", "color": "#1a66c8", "name": "ru.wikipedia.org"}])
        for i in got["items"]:
            self.assertTrue(W.web_link(i["url"]))

    def test_a_link_the_card_cannot_open_is_not_saved(self):
        for bad in ("http://example.com/", "javascript:alert(1)", "file:///C:/x", "https://"):
            with self.subTest(bad):
                if self.lib.get(M.FAVORITES):
                    self.lib.remove(M.FAVORITES)
                d = self.form(M.FAVORITES, {"items": [{"name": "A", "url": "https://example.com/"}, {"name": "B", "url": bad}]})
                d.accept()
                self.assertEqual(d.list.currentRow(), 1)
                self.assertFalse(d.error.isHidden())
                self.assertEqual(self.lib.get(M.FAVORITES)["config"]["items"][1]["url"], bad)

    def test_twelve_at_most(self):
        d = self.form(M.FAVORITES, {"items": [{"name": str(i), "url": f"https://example.com/{i}"} for i in range(11)]})
        d.add_.click()
        self.assertEqual(d.list.count(), 12)
        self.assertFalse(d.add_.isEnabled())

    def test_one_link_is_one_tile(self):
        """Doubles kept by an older FlingPort are one tile in the form; adding a link again leads to the first."""
        yt = {"name": "Мой YouTube", "url": "https://www.youtube.com/", "color": "#123456"}
        d = self.form(M.FAVORITES, {"items": [yt, {"name": "YouTube", "url": "https://youtube.com"},
                                              {"name": "A", "url": "https://example.com/x?profile=1"},
                                              {"name": "B", "url": "https://example.com/x?profile=2"}]})
        self.assertEqual(self.lines(d.list), ["Мой YouTube", "A", "B"])
        d.add_.click()
        self.type(d.link, "youtube.com")
        d.accept()
        self.assertNotEqual(d.result(), QDialog.DialogCode.Accepted)
        self.assertEqual((self.lines(d.list), d.list.currentRow()), (["Мой YouTube", "A", "B"], 0))
        self.assertIn("Мой YouTube", d.error.text())
        d.accept()
        self.assertEqual([i["name"] for i in self.lib.get(M.FAVORITES)["config"]["items"]], ["Мой YouTube", "A", "B"])

    def test_strange_config(self):
        for items in (None, "x", 5, [1, None, {"name": 7, "url": None}], []):
            with self.subTest(items):
                self.form(M.FAVORITES, {"items": items})


class Keys(Base):
    def test_defaults_are_shown_in_words_and_stay_codes(self):
        d = self.form(M.KEYS)
        self.assertNotIn("MOVIE", self.lines(d.list))
        d.list.setCurrentRow(d.list.count() - 1)
        self.type(d.name, d.name.text())                     # retyped as it was
        self.assertTrue(d.current()["name"].isupper())
        self.type(d.name, "Своя")
        self.assertEqual(d.current()["name"], "Своя")

    def test_a_button_and_its_steps(self):
        d = self.form(M.KEYS, {"keys": []})
        self.assertFalse(d.editor.isEnabled())
        d.add_.click()
        self.assertEqual(self.lines(d.list), ["Новая кнопка"])
        d.accept()
        self.assertEqual(self.lib.get(M.KEYS)["config"]["keys"], [])          # left empty: not there
        d.add_.click() if not d.items else None
        self.type(d.name, "Вечер")
        d.accept()
        self.assertFalse(d.error.isHidden())                                  # a name and no step
        with unittest.mock.patch.object(R, "_input", lambda *a, **k: ("youtube.com", True)):
            d._ask_link()
        with unittest.mock.patch.object(R, "_input", lambda *a, **k: (3, True)):
            d._ask_wait()
            d._ask_level("volume", 25)
        with unittest.mock.patch.object(R, "_input", lambda *a, **k: (3, False)):
            d._ask_wait()                                                     # "Cancel"
        d._step({"key": "PLAY_PAUSE"})
        d.step_up.click()
        d.icons["moon"].click()
        self.assertEqual(self.lines(d.steps), ["1.  Открыть: https://youtube.com", "2.  Подождать, секунд: 3",
                                               "3.  Кнопка: Пауза / Играть", "4.  Громкость ТВ: 3%"])
        d.accept()
        self.assertEqual(self.lib.get(M.KEYS)["config"]["keys"], [{"name": "Вечер", "icon": "moon", "steps": [
            {"launch": "https://youtube.com"}, {"wait": 3000}, {"key": "PLAY_PAUSE"}, {"volume": 3}]}])

    def test_name_from_the_first_step(self):
        d = self.form(M.KEYS, {"keys": []})
        d.add_.click()
        d._step({"quiet": 10})
        d.add_.click()
        d._step({"key": "HOME"})
        d.accept()
        self.assertEqual([k["name"] for k in self.lib.get(M.KEYS)["config"]["keys"]], ["QUIET", "Кнопка: Домой"])

    def test_unknown_step_is_kept(self):
        mine = [{"name": "X", "icon": "later", "motion": True, "steps": [{"later": 1}, {"key": "keycode_home"}]}]
        d = self.form(M.KEYS, {"keys": copy.deepcopy(mine)})
        self.assertEqual(self.lines(d.steps), ['1.  {"later": 1}', "2.  Кнопка: Домой"])
        d.add_.click()
        d._step({"key": "HOME"})
        d.accept()
        self.assertEqual(self.lib.get(M.KEYS)["config"]["keys"][0], mine[0])

    def test_every_key_of_the_menu_is_one_the_card_may_press(self):
        for k, _title in R.SCENE_KEYS:
            self.assertEqual(M.key_code(k.upper()), k)

    def test_limits(self):
        d = self.form(M.KEYS, {"keys": [{"name": str(i), "steps": [{"wait": 1000}] * 20} for i in range(8)]})
        self.assertFalse(d.add_.isEnabled())
        self.assertFalse(d.add_step.isEnabled())


class Opening(Base):
    def test_settings_opens_the_form_and_the_form_leads_to_the_json(self):
        cards = U.Cards(A.State(), None, self.lib, FakeEngine(self.lib))
        self.addCleanup(U.ALL.remove, cards)
        page = U.WidgetsPage(cards.state, cards)
        self.addCleanup(page.deleteLater)
        seen = []

        class Json:
            def __init__(self, *a):
                pass

            def exec(self):
                seen.append("json")
                return 0
        for name, form in ((M.FAVORITES, M.FavoritesDialog), (M.KEYS, M.KeysDialog), (M.BREAK, None)):
            self.install(name)
            for answer in (0, 1, M.ItemsDialog.MORE):
                seen.clear()
                with unittest.mock.patch.object(U, "SetupDialog", Json), \
                        unittest.mock.patch.object(M.ItemsDialog, "exec", lambda s: seen.append(type(s)) or answer):
                    page.setup_one(name)
                self.assertEqual(seen, ([form] if form else []) + (["json"] if not form or answer == 2 else []))


class Break(Base):
    def setUp(self):
        super().setUp()
        self.state = A.State()
        self.cards = U.Cards(self.state, None, self.lib, FakeEngine(self.lib))
        self.addCleanup(self.drop)
        self.said = []
        p = unittest.mock.patch.object(A, "notify_send", self.said.append)
        p.start()
        self.addCleanup(p.stop)

    def drop(self):
        U.ALL.remove(self.cards)
        self.cards.close_all()
        self.cards.break_notice.stop()
        self.cards.deleteLater()

    def running(self, left):
        self.install(M.BREAK)
        self.cards.hide()                                    # the panel is closed
        self.assertFalse(self.cards.open)
        self.store = W.Store(self.lib.store_file(M.BREAK))
        self.store.set("break", {"phase": "running", "durationMs": 600000, "endsAt": (time.time() + left) * 1000,
                                 "remainingMs": 600000})

    def test_says_it_once_when_the_panel_is_closed(self):
        self.running(1.5)
        n = self.cards.break_notice
        n.arm()
        self.assertTrue(n.timer.isActive())
        self.assertEqual(self.said, [])
        end = time.time() + 5
        while not self.said and time.time() < end:
            APP.processEvents()
            time.sleep(0.01)
        self.assertEqual(self.said, ["Перерыв окончен."])
        self.assertEqual(W.Store(self.lib.store_file(M.BREAK)).get("break"),
                         {"phase": "done", "durationMs": 600000, "endsAt": None, "remainingMs": 0})
        n.arm()
        self.assertEqual(len(self.said), 1)
        self.assertFalse(n.timer.isActive())

    def test_the_card_says_it_when_the_panel_is_open(self):
        self.running(60)
        n = self.cards.break_notice
        n.arm()
        self.assertTrue(n.timer.isActive())
        self.cards._opened()
        self.assertFalse(n.timer.isActive())
        n.arm()                                              # a card added meanwhile, say
        self.assertFalse(n.timer.isActive())
        self.cards._closed()
        self.assertTrue(n.timer.isActive())

    def test_old_news_and_a_removed_card_stay_quiet(self):
        self.running(-3600)
        self.cards.break_notice.arm()
        self.assertEqual(self.said, [])
        self.running(-1)
        self.lib.update(M.BREAK, enabled=False)
        self.cards.break_notice.arm()
        self.assertEqual(self.said, [])
        self.lib.remove(M.BREAK)
        self.cards.break_notice.arm()
        self.assertFalse(self.cards.break_notice.timer.isActive())

    def test_paused_or_broken_store(self):
        self.running(-1)
        for v in ({"phase": "paused", "remainingMs": 5}, {"phase": "running", "endsAt": None}, "x", None, 5):
            self.store.set("break", v)
            self.cards.break_notice.arm()
        self.assertEqual(self.said, [])
        self.running(-1)
        self.cards.break_notice.arm()
        self.assertEqual(self.said, ["Перерыв окончен."])    # just over when FlingPort started again


if __name__ == "__main__":
    unittest.main()
