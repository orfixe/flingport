"""FlingPort mini-apps: catalog, package shape, permissions, no auto-panel."""
import json, os, re, tempfile, unittest

import fling_widgetui as U
import fling_widgets as W

MINI = (
    "MMM-FlingPortNow", "MMM-FlingPortBreak", "MMM-FlingPortVolume",
    "MMM-FlingPortMute",
    "MMM-FlingPortChannels", "MMM-FlingPortHome", "MMM-FlingPortBack",
    "MMM-FlingPortPlay", "MMM-FlingPortVolStep", "MMM-FlingPortInfo",
    "MMM-FlingPortSource", "MMM-FlingPortSleep", "MMM-FlingPortTools", "MMM-FlingPortAgent",
    "MMM-FlingPortDim",
)
TITLES = {
    "MMM-FlingPortNow": ("Сейчас на ТВ", "Now on TV"),
    "MMM-FlingPortBreak": ("Перерыв", "Break"),
    "MMM-FlingPortVolume": ("Громкость", "Volume"),
    "MMM-FlingPortMute": ("Без звука", "Mute"),
    "MMM-FlingPortChannels": ("Каналы", "Channels"),
    "MMM-FlingPortHome": ("Главный экран", "TV Home"),
    "MMM-FlingPortBack": ("Назад", "Back"),
    "MMM-FlingPortPlay": ("Пауза / Играть", "Play / Pause"),
    "MMM-FlingPortVolStep": ("Громкость ±", "Volume ±"),
    "MMM-FlingPortInfo": ("Инфо", "Info"),
    "MMM-FlingPortSource": ("Источник", "Input"),
    "MMM-FlingPortSleep": ("Таймер сна", "Sleep timer"),
    "MMM-FlingPortTools": ("Инструменты ТВ", "TV tools"),
    "MMM-FlingPortAgent": ("Fling Agent", "Fling Agent"),
    "MMM-FlingPortDim": ("Затемнение", "Dimming"),
}


def modules_dir():
    return os.path.join(W.assets(), "modules")


def own_modules():
    return {m["module"]: m for m in W.load_catalog(os.path.join(modules_dir(), "own.json"))}


def mac_own_modules():
    root = os.path.abspath(os.path.join(W.assets(), "..", ".."))
    path = os.path.join(root, "macos", "widgets", "modules", "own-mac.json")
    return {m["module"]: m for m in W.load_catalog(path)}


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
            self.assertEqual(own[name].get("kind"), "miniapp", name)
            self.assertIs(own[name].get("offline"), True, name)

    def test_own_json_kind_miniapp_offline(self):
        """Catalog v2: Now / Break / Volume are mini apps that need no network hosts."""
        own = own_modules()
        loaded = {m["module"]: m for m in W.load_catalog(os.path.join(modules_dir(), "own.json"))}
        for name in MINI:
            self.assertEqual(own[name].get("kind"), "miniapp", name)
            self.assertIs(own[name].get("offline"), True, name)
            self.assertEqual(loaded[name].get("kind"), "miniapp", name)
            self.assertIs(loaded[name].get("offline"), True, name)

    def test_settings_section_is_mini_apps(self):
        self.assertIn(("Мини-приложения", "Mini apps"), U.PHRASES)
        self.assertIn(("Мини-приложений пока нет", "No mini apps yet"), U.PHRASES)
        self.assertIn(("Добавить мини-приложение", "Add a mini app"), U.PHRASES)
        self.assertIn(("Удалить мини-приложение «{n}» вместе с его данными?",
                       "Remove the mini app “{n}” and its data?"), U.PHRASES)

    def test_in_own_mac_json(self):
        mac = {**own_modules(), **mac_own_modules()}         # it reads both lists (WidgetsUI.bundled)
        for name, (ru, en) in TITLES.items():
            self.assertIn(name, mac, name)
            self.assertEqual(mac[name]["title"]["ru"], ru)
            self.assertEqual(mac[name]["title"]["en"], en)
            self.assertEqual(mac[name].get("kind"), "miniapp", name)
            self.assertIs(mac[name].get("offline"), True, name)

    def test_bundled_start_matches_folder(self):
        for name in MINI:
            path = os.path.join(modules_dir(), name)
            self.assertTrue(os.path.isdir(path), path)
            start = W.bundled_start(path, "en")
            self.assertEqual(start.get("hosts"), [])
            self.assertIn("config", start)
            self.assertEqual(start.get("kind"), "miniapp", name)
            self.assertIs(start.get("offline"), True, name)

    def test_komplekte_list_offers_everything_in_order(self):
        """«В комплекте» offers every bundled module that is not installed, once, as the catalogs order them."""
        lib = W.Library(tempfile.mkdtemp(prefix="fling-mini-"))
        names = [os.path.basename(p) for p in U.offered(lib)]
        self.assertEqual(sorted(names), sorted(os.path.basename(p) for p in W.bundled()))
        self.assertEqual(len(names), len(set(names)))
        for name in own_modules():                           # all of own.json, mini app or not
            self.assertIn(name, names)
        self.assertNotIn("weather", names)                   # no longer comes with FlingPort (0.13.6)
        mini = [n for n in names if U.catalog_entry(n).get("kind") == "miniapp"]
        self.assertEqual(names, [m["module"] for m in W.catalog_entries()])
        for m in W.catalog_entries():                        # each with a short line about it
            for lang in ("en", "ru"):
                self.assertTrue(0 < len(m["desc"][lang]) <= 60, (m["module"], lang))
                self.assertFalse(m["desc"][lang].endswith("."), m["module"])
        self.assertTrue(set(MINI) <= set(mini))
        for name in MINI:
            self.assertEqual(U.catalog_entry(name).get("kind"), "miniapp", name)
        for name in ("MMM-FlingPortKeys", "MMM-FlingPortClimate", "MMM-FlingPortAbout", "MMM-FlingPortFavorites"):
            self.assertEqual(U.catalog_entry(name).get("kind"), "module", name)
        self.assertIsNone(U.catalog_entry("not-in-catalog").get("kind"))
        path = os.path.join(modules_dir(), "MMM-FlingPortKeys")
        pkg = W.Package(W.read_package(path))
        lib.install(pkg, [], [], W.bundled_start(path, "en"))
        left = [os.path.basename(p) for p in U.offered(lib)]
        self.assertEqual(left, [n for n in names if n != "MMM-FlingPortKeys"])


class MiniAppsPackage(unittest.TestCase):
    def test_register_name_matches_file_and_permissions(self):
        expect = {
            "MMM-FlingPortNow": ["state"],
            "MMM-FlingPortBreak": [],
            "MMM-FlingPortVolume": ["state", "volume"],
            "MMM-FlingPortMute": ["state", "keys"],
            "MMM-FlingPortChannels": ["state", "keys"],
            "MMM-FlingPortHome": ["state", "keys"],
            "MMM-FlingPortBack": ["state", "keys"],
            "MMM-FlingPortPlay": ["state", "keys"],
            "MMM-FlingPortVolStep": ["state", "keys"],
            "MMM-FlingPortInfo": ["state", "keys"],
            "MMM-FlingPortSource": ["state", "keys"],
            "MMM-FlingPortSleep": ["state", "sleep"],
            "MMM-FlingPortTools": ["tools"],
            "MMM-FlingPortAgent": ["agent"],
            "MMM-FlingPortDim": ["dim"],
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

    def test_keys_are_names_every_bridge_knows(self):
        """A key a card sends must be a name of the PC's table and of the Mac's (WidgetKeys): the same
        module files run in both. VOL_UP and CH_UP are the PC's only."""
        sent = {}
        build = os.path.join(os.path.dirname(W.__file__), "..", "macos", "build.sh")
        if os.path.isfile(build):                            # the Mac's build takes every folder
            with open(build, encoding="utf-8") as f:
                script = f.read()
            self.assertNotIn('widgets/modules/MMM-FlingPort', script)     # none is taken out
        for name in MINI:
            with open(os.path.join(modules_dir(), name, name + ".js"), encoding="utf-8") as f:
                src = f.read()
            keys = re.findall(r'(?:flingport\.key|this\.press)\("([^"]+)"\)', src)
            self.assertEqual("flingport.key(" in src, bool(keys), name)   # no key built at run time
            if keys:
                sent[name] = sorted(keys)
        self.assertEqual(sent, {
            "MMM-FlingPortBack": ["BACK"], "MMM-FlingPortHome": ["HOME"], "MMM-FlingPortInfo": ["INFO"],
            "MMM-FlingPortSource": ["INPUT"],
            "MMM-FlingPortMute": ["MUTE"], "MMM-FlingPortPlay": ["PLAY_PAUSE"],
            "MMM-FlingPortChannels": ["CHANNEL_DOWN", "CHANNEL_UP"],
            "MMM-FlingPortVolStep": ["VOLUME_DOWN", "VOLUME_UP"]})
        mac = os.path.join(os.path.dirname(W.__file__), "..", "macos", "Sources", "FlingKit", "Widgets",
                           "WidgetState.swift")
        mac_keys = None
        if os.path.isfile(mac):                              # a source tree; a built app has no Swift
            with open(mac, encoding="utf-8") as f:
                table = f.read().split("enum WidgetKeys", 1)[1].split("public static func code", 1)[0]
            mac_keys = set(re.findall(r'"([A-Z_0-9]+)":', table))
            self.assertIn("HOME", mac_keys)
        for name, keys in sent.items():
            for key in keys:
                self.assertIn(key, W.KEYS, name)
                if mac_keys is not None:
                    self.assertIn(key, mac_keys, name)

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
        self.assertEqual(start.get("kind"), "miniapp")
        rec = lib.install(pkg, list(pkg.permissions), [], start)
        self.assertEqual(rec["module"], "MMM-FlingPortNow")
        self.assertTrue(rec["enabled"])  # enabled only after explicit install
        self.assertEqual(rec["permissions"], ["state"])
        self.assertEqual(rec["hosts"], [])
        self.assertNotIn("kind", rec)  # UI metadata; not part of the installed record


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
