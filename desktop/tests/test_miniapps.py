"""FlingPort mini-apps (Now / Break / Volume): catalog, package shape, permissions, no auto-panel."""
import json, os, tempfile, unittest

import fling_widgetui as U
import fling_widgets as W

MINI = ("MMM-FlingPortNow", "MMM-FlingPortBreak", "MMM-FlingPortVolume")
TITLES = {
    "MMM-FlingPortNow": ("Сейчас на ТВ", "Now on TV"),
    "MMM-FlingPortBreak": ("Перерыв", "Break"),
    "MMM-FlingPortVolume": ("Громкость", "Volume"),
}


def modules_dir():
    return os.path.join(W.assets(), "modules")


def own_modules():
    with open(os.path.join(modules_dir(), "own.json"), encoding="utf-8") as f:
        return {m["module"]: m for m in json.load(f)["modules"]}


def mac_own_modules():
    root = os.path.abspath(os.path.join(W.assets(), "..", ".."))
    path = os.path.join(root, "macos", "widgets", "modules", "own-mac.json")
    with open(path, encoding="utf-8") as f:
        return {m["module"]: m for m in json.load(f)["modules"]}


class MiniAppsCatalog(unittest.TestCase):
    def test_in_own_json_with_ru_en_titles(self):
        own = own_modules()
        for name, (ru, en) in TITLES.items():
            self.assertIn(name, own, name)
            self.assertEqual(own[name]["title"]["ru"], ru)
            self.assertEqual(own[name]["title"]["en"], en)
            self.assertEqual(own[name].get("hosts"), [])
            self.assertFalse(own[name].get("enabled"))  # not auto-added
            self.assertEqual(U.NAMES[name], (ru, en), name)

    def test_settings_section_is_mini_apps(self):
        self.assertIn(("Мини-приложения", "Mini apps"), U.PHRASES)
        self.assertIn(("Мини-приложений пока нет.", "No mini apps yet."), U.PHRASES)
        self.assertIn(("Добавить мини-приложение", "Add a mini app"), U.PHRASES)
        self.assertIn(("Удалить мини-приложение «{n}» вместе с его данными?",
                       "Remove the mini app “{n}” and its data?"), U.PHRASES)

    def test_in_own_mac_json(self):
        mac = mac_own_modules()
        for name, (ru, en) in TITLES.items():
            self.assertIn(name, mac, name)
            self.assertEqual(mac[name]["title"]["ru"], ru)
            self.assertEqual(mac[name]["title"]["en"], en)

    def test_bundled_start_matches_folder(self):
        for name in MINI:
            path = os.path.join(modules_dir(), name)
            self.assertTrue(os.path.isdir(path), path)
            start = W.bundled_start(path, "en")
            self.assertEqual(start.get("hosts"), [])
            self.assertIn("config", start)


class MiniAppsPackage(unittest.TestCase):
    def test_register_name_matches_file_and_permissions(self):
        expect = {
            "MMM-FlingPortNow": ["state"],
            "MMM-FlingPortBreak": [],
            "MMM-FlingPortVolume": ["state", "volume"],
        }
        for name, perms in expect.items():
            path = os.path.join(modules_dir(), name)
            pkg = W.Package(W.read_package(path))
            self.assertEqual(pkg.name, name)
            self.assertEqual(pkg.permissions, perms)
            self.assertEqual(pkg.hosts, [])
            self.assertFalse(pkg.helper)
            self.assertIn(name + ".js", pkg.files)
            self.assertIn("package.json", pkg.files)
            self.assertIn("translations/en.json", pkg.files)
            self.assertIn("translations/ru.json", pkg.files)

    def test_install_is_manual_not_preenabled_in_empty_library(self):
        """Catalog lists them; an empty library has none until the user adds."""
        root = tempfile.mkdtemp(prefix="fling-mini-")
        lib = W.Library(root)
        self.assertEqual(lib.records, [])
        for name in MINI:
            self.assertIsNone(lib.get(name))
        path = os.path.join(modules_dir(), "MMM-FlingPortNow")
        pkg = W.Package(W.read_package(path))
        start = W.bundled_start(path, "en")
        rec = lib.install(pkg, list(pkg.permissions), [], start)
        self.assertEqual(rec["module"], "MMM-FlingPortNow")
        self.assertTrue(rec["enabled"])  # enabled only after explicit install
        self.assertEqual(rec["permissions"], ["state"])
        self.assertEqual(rec["hosts"], [])


class MiniAppsNoNetwork(unittest.TestCase):
    def test_package_json_hosts_empty_and_no_fetch_hosts_required(self):
        for name in MINI:
            folder = os.path.join(modules_dir(), name)
            with open(os.path.join(folder, "package.json"), encoding="utf-8") as f:
                pj = json.load(f)
            self.assertEqual(pj["flingport"]["hosts"], [])
            for fname in os.listdir(folder):
                if not fname.endswith((".js", ".mjs")):
                    continue
                with open(os.path.join(folder, fname), encoding="utf-8") as f:
                    body = f.read()
                self.assertNotRegex(body, r"https?://", fname)


if __name__ == "__main__":
    unittest.main()
