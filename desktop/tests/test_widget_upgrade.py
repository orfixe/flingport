# SPDX-License-Identifier: MIT
"""A person who had FlingPort 0.13.4: its own modules were "MMM-Flingport…" then, and their cards are
installed under those names. Run: python -m unittest discover -s desktop/tests"""
import json
import os
import shutil
import sys
import tempfile
import unittest
import unittest.mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME                                   # never the user's fling.json / TVs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtWidgets import QApplication, QLabel, QWidget  # noqa: E402

APP = QApplication.instance() or QApplication([])
import fling_app as A  # noqa: E402
import fling_settings as S  # noqa: E402
import fling_widgets as W  # noqa: E402
import fling_widgetui as U  # noqa: E402

OLD = {"MMM-FlingportKeys": ("Быстрые кнопки", "Quick keys"), "MMM-FlingportClimate": ("Климат", "Climate"),
       "MMM-FlingportAbout": ("Что это за фильм", "What's on"),
       "MMM-FlingportFavorites": ("Избранное для ТВ", "Favourites for the TV")}
MINI = ["MMM-FlingPortBreak", "MMM-FlingPortNow", "MMM-FlingPortVolume"]         # bundled mini apps


class NoEngine(U.Engine):
    def problem(self):
        return "Нет", "Ок", lambda: None                     # no pages in these tests

    def idle(self):
        pass


def old_files(old: str) -> dict:
    """The module as 0.13.4 had it: today's files under the old name (not the same bytes as then)."""
    new = W.OWN_RENAMED[old][0]
    files = W.read_package(os.path.join(W.assets(), "modules", new))
    return {p.replace(new, old): d.replace(new.encode(), old.encode()).replace(b"FlingPort", b"Flingport")
            for p, d in files.items()}


def root_with(records: list, files: dict | None = None) -> str:
    """A widgets folder as 0.13.4 left it: widgets.json and files/<key>/ of each record."""
    root = tempfile.mkdtemp(prefix="fling-test-")
    for r in records:
        for path, data in (files or old_files(r["module"])).items():
            p = os.path.join(root, "files", W.key_of(r["module"]), *path.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data)
    W.write_json(os.path.join(root, "widgets.json"), {"v": 1, "widgets": records})
    return root


def record(old: str, **kw) -> dict:
    return {"v": 1, "module": old, "config": {"mine": old}, "height": 120, "hosts": ["i.ytimg.com"],
            "permissions": ["state"], "enabled": False, **kw}


def as_shipped(root: str):
    """These tests' old files count as the ones FlingPort installed."""
    table = {old: (new, W.folder_digest(old_files(old))) for old, (new, _) in W.OWN_RENAMED.items()}
    return unittest.mock.patch.dict(W.OWN_RENAMED, table)


def on_disk(root: str) -> list:
    with open(os.path.join(root, "widgets.json"), encoding="utf-8") as f:
        return json.load(f)["widgets"]


class LibraryUpgrade(unittest.TestCase):
    def test_the_table_names_todays_modules(self):
        bundled = [os.path.basename(p) for p in W.bundled()]
        self.assertEqual(set(W.OWN_RENAMED), set(OLD))
        for old, (new, digest) in W.OWN_RENAMED.items():
            self.assertIn(new, bundled)
            self.assertEqual(old.lower(), new.lower())
            self.assertNotEqual(old, new)
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
            self.assertEqual(W.name_now(old), new)
            self.assertEqual(W.name_now(new), new)
        for other in ("MMM-FlingportOther", "mmm-flingportkeys", "MMM-FLINGPORTKEYS", "weather"):
            self.assertEqual(W.name_now(other), other)

    def test_digest_is_of_names_and_contents(self):
        a = {"a.js": b"1\n2\n", "t/en.json": b"{}"}
        self.assertEqual(W.folder_digest(a), W.folder_digest({"t/en.json": b"{}", "a.js": b"1\r\n2\r\n"}))
        self.assertNotEqual(W.folder_digest(a), W.folder_digest({**a, "a.js": b"1\n3\n"}))
        self.assertNotEqual(W.folder_digest(a), W.folder_digest({**a, "b.js": b""}))
        self.assertNotEqual(W.folder_digest(a), W.folder_digest({"A.js": b"1\n2\n", "t/en.json": b"{}"}))

    def test_own_modules_take_todays_files_and_name(self):
        rows = [record(old, enabled=old.endswith("Keys")) for old in OLD]
        rows.insert(2, record("MMM-Other"))
        root = root_with(rows[:2] + rows[3:])
        root2 = root_with([rows[2]], {"MMM-Other.js": b'Module.register("MMM-Other", {})'})
        shutil.copytree(os.path.join(root2, "files"), os.path.join(root, "files"), dirs_exist_ok=True)
        W.write_json(os.path.join(root, "widgets.json"), {"v": 1, "widgets": rows})
        store = os.path.join(root, "store", "m-mmm-flingportkeys.json")
        W.write_json(store, {"k": 1})
        with as_shipped(root):
            lib = W.Library(root)
            self.assertEqual([r["module"] for r in lib.records],
                             ["MMM-FlingPortKeys", "MMM-FlingPortClimate", "MMM-Other", "MMM-FlingPortAbout",
                              "MMM-FlingPortFavorites"])
            for old in OLD:
                new = W.OWN_RENAMED[old][0]
                r = lib.get(old)
                self.assertIs(r, lib.get(new))
                self.assertEqual(r["config"], {"mine": old})
                self.assertEqual(r["height"], 120)
                self.assertEqual(r["hosts"], ["i.ytimg.com"])            # as approved: none added, none taken
                self.assertEqual(r["enabled"], old.endswith("Keys"))
                have = sorted(os.listdir(lib.folder(new)))
                self.assertIn(new + ".js", have)
                self.assertNotIn(old + ".js", have)
                self.assertEqual(W.folder_digest(W._read_folder(lib.folder(new))),
                                 W.folder_digest(W.read_package(os.path.join(W.assets(), "modules", new))))
                self.assertEqual(W.Package(W._read_folder(lib.folder(new))).name, new)
            # the access: what the person approved and today's module still asks for, nothing more
            self.assertEqual(lib.get("MMM-FlingPortKeys")["permissions"], ["state"])
            self.assertEqual(lib.get("MMM-FlingPortClimate")["permissions"], [])     # it never asked for "state"
            self.assertEqual(lib.store_file("MMM-FlingPortKeys"), store)
            self.assertEqual(W.Store(store).get("k"), 1)
            self.assertEqual(sorted(os.listdir(os.path.join(root, "files"))),
                             sorted(W.key_of(r["module"]) for r in rows))
            self.assertEqual(on_disk(root), lib.records)
            before = os.path.getmtime(os.path.join(root, "widgets.json"))
            again = W.Library(root)                          # nothing left to do
            self.assertEqual(again.records, lib.records)
            self.assertEqual(os.path.getmtime(os.path.join(root, "widgets.json")), before)

    def test_the_real_table_leaves_other_files_alone(self):
        """Without as_shipped the files here are not what 0.13.4 installed: a copy somebody changed."""
        root = root_with([record("MMM-FlingportKeys", enabled=True)])
        lib = W.Library(root)
        self.assertEqual([r["module"] for r in lib.records], ["MMM-FlingportKeys"])
        self.assertIn("MMM-FlingportKeys.js", os.listdir(lib.folder("MMM-FlingportKeys")))
        self.assertEqual(on_disk(root)[0]["module"], "MMM-FlingportKeys")
        self.assertEqual(lib.records[0]["permissions"], ["state"])

    def test_other_names_are_never_touched(self):
        for name in ("MMM-FlingportOther", "mmm-flingportkeys", "MMM-FlingPortKeys2"):
            js = {name + ".js": f'Module.register("{name}", {{}})'.encode()}
            root = root_with([record(name)], js)
            with unittest.mock.patch.object(W.Library, "_put", side_effect=AssertionError):
                lib = W.Library(root)
            self.assertEqual([r["module"] for r in lib.records], [name])
            self.assertEqual(os.listdir(lib.folder(name)), [name + ".js"])
            self.assertEqual(on_disk(root)[0], record(name))

    def test_files_that_cannot_be_written_change_nothing(self):
        root = root_with([record("MMM-FlingportKeys")])
        with as_shipped(root):
            with unittest.mock.patch.object(W.os, "replace", side_effect=PermissionError(13, "busy")), \
                    unittest.mock.patch("builtins.print"):
                lib = W.Library(root)
            self.assertEqual(lib.records, [record("MMM-FlingportKeys")])
            self.assertEqual(on_disk(root), [record("MMM-FlingportKeys")])
            self.assertEqual(sorted(os.listdir(os.path.join(root, "files"))), ["m-mmm-flingportkeys"])
            self.assertIn("MMM-FlingportKeys.js", os.listdir(lib.folder("MMM-FlingportKeys")))
            self.assertEqual(W.Library(root).records[0]["module"], "MMM-FlingPortKeys")   # the next start does it

    def test_a_record_that_was_not_saved_is_renamed_next_time(self):
        root = root_with([record("MMM-FlingportKeys")])
        with as_shipped(root):
            with unittest.mock.patch.object(W, "write_json", side_effect=OSError(28, "full")), \
                    unittest.mock.patch("builtins.print"):
                lib = W.Library(root)
            self.assertEqual(lib.records[0]["module"], "MMM-FlingPortKeys")      # this run already has it
            self.assertEqual(on_disk(root)[0]["module"], "MMM-FlingportKeys")
        lib = W.Library(root)                                # the real table: today's files are recognised by name
        self.assertEqual(lib.records, [{**record("MMM-FlingportKeys"), "module": "MMM-FlingPortKeys"}])
        self.assertEqual(on_disk(root), lib.records)

    def test_a_move_that_stopped_halfway_is_undone(self):
        root = root_with([record("MMM-FlingportKeys")])
        folder = os.path.join(root, "files", "m-mmm-flingportkeys")
        os.replace(folder, folder + ".old")
        with as_shipped(root):
            lib = W.Library(root)
        self.assertEqual(lib.records[0]["module"], "MMM-FlingPortKeys")
        self.assertEqual(lib.records[0]["config"], {"mine": "MMM-FlingportKeys"})
        self.assertFalse(os.path.exists(folder + ".old"))

    def test_both_spellings_in_the_file_are_one_card(self):
        rows = [record("MMM-FlingportKeys"), record("MMM-FlingPortKeys", config={"second": 1})]
        root = root_with(rows[:1])
        W.write_json(os.path.join(root, "widgets.json"), {"v": 1, "widgets": rows})
        with as_shipped(root):
            lib = W.Library(root)
        self.assertEqual([(r["module"], r["config"]) for r in lib.records],
                         [("MMM-FlingPortKeys", {"mine": "MMM-FlingportKeys"})])


class UiUpgrade(unittest.TestCase):
    def setUp(self):
        for p in (unittest.mock.patch.object(A.State, "refresh", lambda *a, **k: None),
                  unittest.mock.patch.object(A.State, "scan", lambda *a, **k: None),
                  unittest.mock.patch.object(A, "save_conf", lambda *a, **k: None),
                  unittest.mock.patch.object(A, "LANG", A.LANG)):
            p.start()
            self.addCleanup(p.stop)
        A.T = A.Theme(APP, A.load_conf())
        U.bind(A)
        self.state = A.State()

    def titles(self, name, ru, en):
        for lang, want in (("ru", ru), ("en", en)):
            A.LANG = lang
            self.assertEqual(U.title_of(name), want)

    def test_titles_of_old_names(self):
        for old, (ru, en) in OLD.items():
            self.titles(old, ru, en)
            self.titles(W.OWN_RENAMED[old][0], ru, en)
            self.assertEqual(U.NAMES[W.OWN_RENAMED[old][0]], (ru, en))
        for other in ("MMM-FlingportOther", "mmm-flingportkeys", "MMM-FLINGPORTKEYS"):
            self.titles(other, other, other)                 # not FlingPort's own: its name as it is

    def cards(self, lib):
        cards = U.Cards(self.state, None, lib, NoEngine(lib))

        def drop():
            U.ALL.remove(cards)
            cards.close_all()
            cards.deleteLater()
        self.addCleanup(drop)
        return cards

    def page(self, cards):
        S.F = A
        S._register_phrases()
        p = U.WidgetsPage(self.state, cards)
        self.addCleanup(p.deleteLater)
        return p

    def offered(self, page):
        return [w.text() for i in range(page.more.count()) for w in page.more.itemAt(i).widget().findChildren(QLabel)]

    def test_after_the_update(self):
        """The whole way: 0.13.4's cards, one of them in the panel and one folded."""
        root = root_with([record("MMM-FlingportKeys", enabled=True), record("MMM-FlingportFavorites", enabled=True)])
        self.state.conf["panelWidgetPlaces"] = {"entries": [{"id": "MMM-FlingportKeys", "slot": "after:modes"}]}
        self.state.conf["widgets_min"] = ["MMM-FlingportFavorites", "Gone"]
        with as_shipped(root):
            lib = W.Library(root)
        cards = self.cards(lib)
        self.assertEqual(sorted(cards.cards), ["MMM-FlingPortFavorites", "MMM-FlingPortKeys"])
        self.assertEqual(len(lib.records), 2)
        r = lib.get("MMM-FlingportKeys")
        self.assertEqual((r["module"], r["config"], r["height"], r["enabled"]),
                         ("MMM-FlingPortKeys", {"mine": "MMM-FlingportKeys"}, 120, True))
        self.assertEqual(self.state.conf["panelWidgetPlaces"],
                         {"entries": [{"id": "MMM-FlingPortKeys", "slot": "after:modes"}]})
        self.assertEqual(cards.places.slot_of("MMM-FlingPortKeys"), "after:modes")
        self.assertEqual(self.state.conf["widgets_min"], ["MMM-FlingPortFavorites", "Gone"])
        self.assertTrue(cards.cards["MMM-FlingPortFavorites"].folded())
        self.assertFalse(cards.cards["MMM-FlingPortKeys"].folded())
        for lang, keys in (("ru", "Быстрые кнопки"), ("en", "Quick keys")):
            A.LANG = lang
            self.assertEqual(U.Card(cards, r).title.text(), keys)
            page = self.page(cards)
            mine = [w.findChildren(QLabel)[0].text() for w in page.findChildren(QWidget)
                    if w.objectName().startswith("w-")]
            self.assertEqual(mine, [keys, U.NAMES["MMM-FlingPortFavorites"][lang == "en"]])
            left = self.offered(page)
            offered = [os.path.basename(p) for p in U.offered(lib)]
            mini = [n for n in offered if U.catalog_kind(os.path.join(W.assets(), "modules", n)) == "miniapp"]
            self.assertEqual(left[:len(mini)], [U.title_of(n) for n in mini])
            self.assertTrue(set(MINI) <= set(mini))
            self.assertEqual(len(left), len(set(left)))
            self.assertNotIn(keys, left)                     # not a second time
            self.assertEqual(len(left), len(W.bundled()) - 2)
        offered = [os.path.basename(p) for p in U.offered(lib)]
        mini = [n for n in offered if U.catalog_kind(os.path.join(W.assets(), "modules", n)) == "miniapp"]
        self.assertEqual(offered[:len(mini)], mini)
        self.assertTrue(set(MINI) <= set(mini))

    def test_a_changed_copy_keeps_its_name_title_and_place(self):
        """Not the files FlingPort installed (the real table): nothing is replaced, and it is still
        «Быстрые кнопки», in its place, not offered again."""
        root = root_with([record("MMM-FlingportKeys", enabled=True)])
        places = {"entries": [{"id": "MMM-FlingportKeys", "slot": "top"}]}
        self.state.conf["panelWidgetPlaces"] = json.loads(json.dumps(places))
        self.state.conf["widgets_min"] = ["MMM-FlingportKeys"]
        lib = W.Library(root)
        cards = self.cards(lib)
        self.assertEqual(list(cards.cards), ["MMM-FlingportKeys"])
        self.assertEqual(self.state.conf["panelWidgetPlaces"], places)
        self.assertTrue(cards.cards["MMM-FlingportKeys"].folded())
        A.LANG = "ru"
        self.assertEqual(U.Card(cards, lib.records[0]).title.text(), "Быстрые кнопки")
        names = [os.path.basename(p) for p in U.offered(lib)]
        self.assertNotIn("MMM-FlingPortKeys", names)
        mini = [n for n in names if U.catalog_kind(os.path.join(W.assets(), "modules", n)) == "miniapp"]
        self.assertEqual(names[:len(mini)], mini)
        self.assertTrue(set(MINI) <= set(mini))
        # added again by hand from «В комплекте» is not possible, from a folder it is: one record, the place follows
        path = os.path.join(W.assets(), "modules", "MMM-FlingPortKeys")
        lib.install(W.Package(W.read_package(path)), ["state"], [])
        self.assertEqual([r["module"] for r in lib.records], ["MMM-FlingPortKeys"])
        self.assertEqual(self.state.conf["panelWidgetPlaces"], {"entries": [{"id": "MMM-FlingPortKeys", "slot": "top"}]})
        self.assertEqual(self.state.conf["widgets_min"], ["MMM-FlingPortKeys"])
        self.assertEqual(lib.records[0]["config"], {"mine": "MMM-FlingportKeys"})


if __name__ == "__main__":
    unittest.main()
