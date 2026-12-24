# SPDX-License-Identifier: MIT
"""The widget cards on the panel and Settings → Mini apps, with a web view that only remembers.
Run: python -m unittest discover -s desktop/tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME                                   # never the user's fling.json / TVs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtWidgets import QApplication, QDialog, QWidget  # noqa: E402

APP = QApplication.instance() or QApplication([])
import fling_app as A  # noqa: E402
import fling_settings as S  # noqa: E402
import fling_widgets as W  # noqa: E402
import fling_widgetui as U  # noqa: E402


class FakeView(QWidget):
    def __init__(self, page):
        super().__init__()
        self.page, self.js, self.started, self.stopped = page, [], False, False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def run(self, js, done=None):
        self.js.append(js)


class FakeEngine(U.Engine):
    wrong = None
    idled = 0

    def problem(self):
        return self.wrong

    def make_view(self, page):
        return FakeView(page)

    def idle(self):
        self.idled += 1


class CardsTest(unittest.TestCase):
    def setUp(self):
        for p in (unittest.mock.patch.object(A.State, "refresh", lambda *a, **k: None),
                  unittest.mock.patch.object(A.State, "scan", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)
        A.T = A.Theme(APP, A.load_conf())
        self.state = A.State()
        self.lib = W.Library(tempfile.mkdtemp(prefix="fling-test-"))
        self.engine = FakeEngine(self.lib)
        self.cards = U.Cards(self.state, None, self.lib, self.engine)
        self.addCleanup(self.drop)

    def drop(self):
        U.ALL.remove(self.cards)
        self.cards.close_all()
        self.cards.deleteLater()

    def add(self, name="A", perms=(), hosts=()):
        js = f'Module.register("{name}", {{defaults: {{a: 1}}}}); fetch("https://api.example.com/")'
        pj = json.dumps({"flingport": {"permissions": list(W.PERMISSIONS)}})
        return self.lib.install(W.Package({name + ".js": js.encode(), "package.json": pj.encode()}), list(perms), list(hosts))

    def test_nothing_until_a_widget_is_added(self):
        self.cards.show()
        self.assertFalse(self.cards.any())
        self.cards.sync()
        self.assertFalse(self.cards.isVisible())

    def test_life_of_a_card(self):
        self.add()
        self.cards.show()
        c = self.cards.cards["A"]
        view = c.view
        self.assertTrue(view.started)
        self.cards.hide()
        self.assertIn('"visible","{\\"visible\\": false}"', view.js[-1])
        self.assertFalse(view.stopped)                       # kept for a while, then given back
        before = self.engine.idled
        self.cards.unload()
        self.assertTrue(view.stopped)
        self.assertEqual(self.engine.idled, before + 1)
        self.cards.show()
        self.assertIsNot(c.view, view)
        self.lib.update("A", enabled=False)
        self.assertEqual(self.cards.cards, {})

    def test_calls_are_answered_and_junk_is_not(self):
        self.add()
        self.cards.show()
        c = self.cards.cards["A"]
        for junk in (None, 5, "", "{}", "[1]", '["1","boot","{}"]', '[true,"boot","{}"]', "[" * 9999, "x" * 10 ** 6):
            c.message(junk)
        self.assertFalse([j for j in c.view.js if "Reply" in j])
        c.message('[7,"boot","{}"]')
        c.message('[8,"key","{\\"key\\":\\"HOME\\"}"]')
        a, b = [j for j in c.view.js if "Reply" in j]
        self.assertIn('__flingportReply(7,"{\\"module\\": \\"A\\"', a)
        self.assertTrue(b.endswith('(8,"null","denied")'))

    def test_a_crash_or_a_hang_leaves_a_button(self):
        self.add(); self.add("B")
        self.cards.show()
        c, b = self.cards.cards["A"], self.cards.cards["B"]
        for why in ("crash", "hung", "open"):
            view = c.view
            c.failed(why)
            self.assertTrue(view.stopped and c.say.isVisibleTo(c))
            self.cards.hide(); self.cards.show()
            self.assertIsNone(c.view)                        # it doesn't start by itself again
            self.assertIsNotNone(b.view)
            c.say_btn.click()
            self.assertIsNotNone(c.view)
        for _ in range(U.HUNG_PINGS + 1):                    # nobody answers the pings
            c.ping()
        self.assertEqual(c.problem, "hung")

    def test_no_engine_says_so_and_repairs(self):
        did = []
        self.engine.wrong = ("Для мини-приложений нужен Microsoft Edge WebView2, а его нет в системе.", "Установить WebView2",
                             lambda: did.append(1))
        self.add()
        self.cards.show()
        c = self.cards.cards["A"]
        self.assertIsNone(c.view)
        self.assertIn("WebView2", c.say_text.text())
        self.engine.wrong, fix = None, c.say_btn
        fix.click()
        self.assertEqual(did, [1])
        self.assertIsNotNone(c.view)                         # fixed: the page comes without a restart
        self.assertFalse(c.say.isVisibleTo(c))

    def test_a_host_is_allowed_by_the_person_only(self):
        self.add(hosts=["ok.example.com"])
        self.cards.show()
        c = self.cards.cards["A"]
        page = c.view.page
        self.assertEqual(page.request("https://new.example.com/x", "GET"), W.NO)
        self.assertEqual(page.request("http://192.168.1.1/x", "GET"), W.NO)
        self.assertEqual((c.blocked, self.lib.get("A")["hosts"]), (["new.example.com"], ["ok.example.com"]))
        act = c.menu().actions()[0]
        self.assertIn("new.example.com", act.text())
        act.trigger()
        self.assertEqual(self.lib.get("A")["hosts"], ["ok.example.com", "new.example.com"])
        self.assertIn("new.example.com", self.engine._hosts)
        self.assertIsNot(self.cards.cards["A"], c)           # its page starts again with the new policy

    def test_state_goes_only_to_who_may_see_it(self):
        self.add("A", ["state"]); self.add("B")
        self.cards.show()
        self.cards.push()
        self.assertTrue([j for j in self.cards.cards["A"].view.js if '"state"' in j])
        self.assertFalse([j for j in self.cards.cards["B"].view.js if '"state"' in j])

    def test_climate_provider(self):
        p = unittest.mock.Mock()
        p.snapshot.return_value = {"configured": True, "sources": []}
        W.register_provider("climate", p)
        self.addCleanup(W.unregister_provider, "climate")
        self.add("B")
        self.cards.show()
        p.opened.assert_not_called()                         # nobody there may read it
        self.add("A", ["climate"])
        p.opened.assert_called_once_with()
        U.provider_changed("climate")
        APP.processEvents()
        self.assertTrue([j for j in self.cards.cards["A"].view.js if '"climate"' in j])
        self.assertFalse([j for j in self.cards.cards["B"].view.js if '"climate"' in j])
        p.snapshot.assert_called_once_with(False)
        self.cards.hide()
        p.closed.assert_called_once_with()

    # ---- what the API does with the TV
    def test_keys_and_links_need_a_tv(self):
        link = U.AppLink(self.state, None)
        self.state.device = None
        for call in (lambda: link.key("home"), lambda: link.volume(5), lambda: link.launch("https://example.com/")):
            with self.assertRaises(W.ApiError):
                call()
        for name in set(W.KEYS.values()):
            self.assertIn(name, A.R.K)

    def test_a_link_that_is_up_is_online_before_the_dots_check(self):
        import types
        ip = "192.0.2.30"

        def st(kind, ready, dot, off_lately=False):
            sv = types.SimpleNamespace(ready=ready, off_lately=lambda a=None: off_lately)
            s = types.SimpleNamespace(device={"kind": kind, "ip": ip, "name": "TV"}, sv=sv, online={ip: dot})
            s.tv_status = lambda d: A.State.tv_status(s, d)
            return s
        for kind in ("samsung", "webos", "viera"):
            for dot in (None, False):                        # not checked yet, or the last check found it off
                self.assertIs(U.tv_online(st(kind, True, dot)), True, (kind, dot))
                self.assertIs(U.tv_online(st(kind, False, dot)), False, (kind, dot))
        self.assertIs(U.tv_online(st("samsung", False, True)), True)         # the dot alone, as before
        # a Roku's "ready" is only its last answer; and a Samsung just turned off links from standby
        self.assertIs(U.tv_online(st("roku", True, None)), False)
        self.assertIs(U.tv_online(st("samsung", True, True, off_lately=True)), False)
        s = st("samsung", True, None)
        s.device = None
        self.assertIs(U.tv_online(s), False)

    def test_the_cards_hear_at_once_when_the_link_comes_up(self):
        self.add("A", ["state"])
        self.cards.show()
        self.cards.push()
        tv = {"kind": "samsung", "ip": "192.0.2.30", "name": "TV"}
        js = self.cards.cards["A"].view.js
        with (unittest.mock.patch.object(self.state, "device", tv),
              unittest.mock.patch.object(type(self.state.sv), "ready", True)):
            self.state.online.pop(tv["ip"], None)
            self.cards.push()
            self.assertIn('\\"online\\": true', js[-1])
        seen = len(js)
        self.state.changed.emit()                            # what the link's every change sends (Hub._on_remote)
        self.cards._push.timeout.emit() if self.cards._push.isActive() else self.fail("no push was started")
        self.assertGreater(len(js), seen)
        self.assertIn('\\"online\\": false', js[-1])

    # ---- Settings
    def page(self):
        S.F = A
        S._register_phrases()
        p = U.WidgetsPage(self.state, self.cards)
        self.addCleanup(p.deleteLater)
        return p

    def test_bundled_widgets_install(self):
        page = self.page()
        bundled = W.bundled()
        self.assertTrue(bundled)
        # QMessageBox.exec would hang CI if Package/add refused; mock as a safety net.
        with (unittest.mock.patch.object(U.QMessageBox, "exec", return_value=0),
              unittest.mock.patch.object(U.AddDialog, "exec", lambda d: QDialog.DialogCode.Accepted)):
            for path in bundled:
                self.assertIsNotNone(page.add(path), path)
        installed = {r["module"] for r in self.lib.records}
        self.assertEqual(len(self.lib.records), len(bundled))
        for path in bundled:
            self.assertIn(os.path.basename(path), installed, path)
        fav = self.lib.get("MMM-FlingPortFavorites")
        self.assertIsNotNone(fav)
        self.assertEqual(fav["hosts"], ["i.ytimg.com"])                          # own.json
        if fav.get("config", {}).get("items"):
            self.assertEqual(fav["config"]["items"][0]["name"], "YouTube")
        about = self.lib.get("MMM-FlingPortAbout")
        self.assertIsNotNone(about)
        self.assertIn("en.wikipedia.org", about["hosts"])
        self.assertEqual(about["permissions"], ["state"])
        with open(os.path.join(W.assets(), "modules", "own.json"), encoding="utf-8") as f:
            own = {m["module"]: (m["title"]["ru"], m["title"]["en"]) for m in json.load(f)["modules"]}
        for k, v in U.NAMES.items():
            if k.startswith("MMM-FlingPort") and k != U.BC.NAME:                 # drawn by the app: not a module
                self.assertEqual(own[k], v, k)
        for mini in ("MMM-FlingPortNow", "MMM-FlingPortBreak", "MMM-FlingPortVolume"):
            self.assertIn(mini, own)
            self.assertIn(mini, U.NAMES)
            self.assertEqual(U.NAMES[mini], own[mini], mini)
            self.assertIn(mini, installed)
        self.assertIn(("Мини-приложения", "Mini apps"), U.PHRASES)
        self.assertIn(("Мини-приложений пока нет", "No mini apps yet"), U.PHRASES)
        self.assertNotIn(("Виджеты", "Widgets"), U.PHRASES)
        self.assertNotIn(("Виджетов пока нет.", "No widgets yet."), U.PHRASES)
        self.assertIsNone(self.lib.get("weather"))                                # not bundled since 0.13.6
        climate = self.lib.get("MMM-FlingPortClimate")
        self.assertIsNotNone(climate)
        self.assertEqual(set(climate["permissions"]), {"climate", "climate.set"})
        self.assertEqual(self.lib.get("MMM-WiFiPassword")["hosts"], [])
        self.assertFalse(page.more.isVisibleTo(page))
        self.assertEqual(sorted(page.mine.names()), sorted(n for n, _ in U.CG.units(self.lib.records)))      # a tile for a card

    def test_komplekte_lists_everything_not_installed(self):
        """Empty library: «В комплекте» shows every bundled module, in the catalogs' order, each with a line about it."""
        page = self.page()
        offered = [os.path.basename(p) for p in U.offered(self.lib)]
        self.assertEqual(len(offered), len(W.bundled()))
        for mini in ("MMM-FlingPortNow", "MMM-FlingPortBreak", "MMM-FlingPortVolume"):
            self.assertIn(mini, offered)
            self.assertEqual(U.NAMES[mini], (
                {"MMM-FlingPortNow": "Сейчас на ТВ", "MMM-FlingPortBreak": "Перерыв",
                 "MMM-FlingPortVolume": "Громкость"}[mini],
                {"MMM-FlingPortNow": "Now on TV", "MMM-FlingPortBreak": "Break",
                 "MMM-FlingPortVolume": "Volume"}[mini]))
        self.assertTrue(page.more.isVisibleTo(page))
        self.assertEqual(self.lib.records, [])  # listed ≠ installed
        self.assertEqual(offered, ["MMM-FlingPort" + n for n in (
            "Now", "Volume", "VolStep", "Mute", "Play", "Keys", "Tools", "Agent", "Dim", "Favorites", "Source", "Channels", "Home", "Back",
            "Info", "Sleep", "Break", "About", "Climate")] + ["MMM-WiFiPassword"])       # the most used first
        with open(os.path.join(W.assets(), "modules", "own.json"), encoding="utf-8") as f:
            for m in json.load(f)["modules"]:
                self.assertIn(m["module"], offered)
        self.assertNotIn("weather", offered)
        # one tile for one card (fling_cardgroups), none for a single key the remote has
        self.assertEqual([t.title for t in page.more.tiles],
                         [U.unit_title(n) for n in ("now", "MMM-FlingPortVolume", "quick", "tv", "night", "MMM-FlingPortClimate", "MMM-WiFiPassword")])
        shown = [t for tile in page.more.tiles for t in (tile.title, tile.about)]
        self.assertTrue(all(shown))

    def test_names_and_lines_in_every_language(self):
        """Russian and English come from the catalogs, the rest from the packs; a pack without the line shows
        the English one, not the Russian."""
        name, en = "MMM-FlingPortNow", W.catalog_entries()[0]["desc"]["en"]
        with unittest.mock.patch.object(A, "LANG", "ru"):
            self.assertEqual((U.title_of(name), U.desc_of(name)), ("Сейчас на ТВ", W.catalog_entries()[0]["desc"]["ru"]))
        with unittest.mock.patch.object(A, "LANG", "de"), \
                unittest.mock.patch.object(U.fling_i18n_packs, "translate_en", lambda lang, s: {"Now on TV": "Jetzt im TV"}.get(s)):
            self.assertEqual(U.title_of(name), "Jetzt im TV")
            self.assertEqual(U.desc_of(name), en)
        self.assertEqual(U.desc_of("somebody-elses"), "")

    def test_add_in_the_list_opens_the_wifi_form(self):
        """Wi-Fi for guests has nothing to show before it is set up; the others are just added."""
        page, asked = self.page(), []
        paths = {os.path.basename(p): p for p in W.bundled()}
        with unittest.mock.patch.object(page, "setup", asked.append), \
                unittest.mock.patch.object(U.AddDialog, "exec", lambda d: QDialog.DialogCode.Accepted):
            page.add_included(paths["MMM-FlingPortMute"])
            self.assertEqual(asked, [])
            page.add_included(paths[U.WIFI])
        self.assertEqual(asked, [U.WIFI])
        self.assertIsNotNone(self.lib.get("MMM-FlingPortMute"))

    def test_weather_added_before_0_13_6_stays(self):
        """Weather came with FlingPort up to 0.13.5. The card somebody added then lives in their
        library (its own copy of the files) and goes on as before; it is only not offered any more."""
        root = tempfile.mkdtemp(prefix="fling-test-")
        files = {"weather.js": b'Module.register("weather", {defaults: {type: "current"}});',
                 "current.njk": b"{{ current.temperature }}", "providers/openmeteo.js": b"/* provider */"}
        folder = os.path.join(root, "files", W.key_of("weather"))
        for rel, data in files.items():
            os.makedirs(os.path.dirname(os.path.join(folder, rel)), exist_ok=True)
            with open(os.path.join(folder, rel), "wb") as f:
                f.write(data)
        config = {"weatherProvider": "openmeteo", "type": "current", "lat": 48.86, "lon": 2.35}
        W.write_json(os.path.join(root, "widgets.json"), {"v": 1, "widgets": [
            {"v": 1, "module": "weather", "config": config, "height": 0, "hosts": ["api.open-meteo.com"],
             "permissions": [], "enabled": True}]})
        self.assertNotIn("weather", [os.path.basename(p) for p in W.bundled()])
        lib = W.Library(root)                                # a start of 0.13.6 on that library
        r = lib.get("weather")
        self.assertEqual((r["config"], r["hosts"], r["enabled"]), (config, ["api.open-meteo.com"], True))
        cards = U.Cards(self.state, None, lib, FakeEngine(lib))
        self.addCleanup(lambda: (U.ALL.remove(cards), cards.close_all(), cards.deleteLater()))
        cards.show()
        c = cards.cards["weather"]
        self.assertTrue(c.view.started)                      # the page loads, nothing to repair
        self.assertIsNone(c.problem)
        self.assertEqual(c.title.text(), "Погода" if A.LANG == "ru" else A.tr("Weather"))
        for lang, name in (("ru", "Погода"), ("en", "Weather")):
            with unittest.mock.patch.object(A, "LANG", lang):
                self.assertEqual(U.title_of("weather"), name)
        home = W.origin("weather")                           # its page gets its own files, and may reach its service
        for rel, data in files.items():
            status, _, _, body = W.respond(r, lib.folder("weather"), f"{home}/modules/weather/{rel}", "GET")
            self.assertEqual((status, body), (200, data), rel)
        self.assertEqual(W.respond(r, lib.folder("weather"), home + "/index.html", "GET")[0], 200)
        self.assertIsNone(W.respond(r, lib.folder("weather"), "https://api.open-meteo.com/v1/forecast?latitude=48.86", "GET"))
        self.assertNotIn("weather", [os.path.basename(p) for p in U.offered(lib)])
        lib.update("weather", config={**config, "type": "forecast"})     # and its settings can still be changed
        self.assertEqual(W.Library(root).get("weather")["config"]["type"], "forecast")

    def test_a_fresh_profile_has_no_mini_app_until_one_is_added(self):
        """The first set is added when FlingPort starts (test_miniapp_start), not by the panel or this page."""
        self.assertEqual(self.lib.records, [])
        self.cards.show()
        page = self.page()
        APP.processEvents()
        self.assertEqual((self.lib.records, self.cards.cards), ([], {}))
        self.assertFalse(os.path.exists(os.path.join(self.lib.root, "widgets.json")))
        self.assertEqual(W.Library(self.lib.root).records, [])               # nor at the next start
        self.assertIn("MMM-WiFiPassword", [os.path.basename(p) for p in U.offered(self.lib)])
        self.assertEqual(page.mine.names(), [])
        self.assertTrue(page.none.isVisibleTo(page))                         # just "No mini apps yet."

    # --- Wi-Fi for guests: no QR code for a network that is not there
    def wifi(self, config=None):
        path = next(p for p in W.bundled() if os.path.basename(p) == U.WIFI)
        start = W.bundled_start(path, "ru")
        if config is not None:
            start = {**start, "config": config}
        return self.lib.install(W.Package(W.read_package(path)), [], [], start)

    def test_wifi_demo_values_are_not_a_network(self):
        demo = W.bundled_start(next(p for p in W.bundled() if os.path.basename(p) == U.WIFI), "en")["config"]
        self.assertEqual((demo["network"], demo["password"]), U.WIFI_DEMO)
        for unset in (demo, {}, {"network": "REQUIRED", "password": "REQUIRED"}, {"network": "  "}, {"network": 5},
                      {**demo, "header": "Guests", "qrSize": 90}):
            self.assertTrue(U.wifi_unset(unset), unset)
            self.assertEqual(U.wifi_values(unset), ("", "", False))
        for mine in ({"network": "Demo-WiFi", "password": "another one"}, {"network": "Home", "password": "demo-password"},
                     {"network": "Cafe"}):
            self.assertFalse(U.wifi_unset(mine), mine)
        self.assertIsNone(U.setup_invite({"module": "A", "config": {}}))
        self.assertIsNone(U.setup_invite({"module": "weather", "config": {"lat": 52.52, "lon": 13.41}}))
        self.assertIsNotNone(U.setup_invite({"module": "mmm-wifipassword", "config": {}}))      # any spelling of the name
        text, button = U.setup_invite({"module": U.WIFI, "config": demo})
        known = {ru for ru, _ in U.PHRASES}
        self.assertIn(text, known)
        self.assertIn(button, known)

    def test_wifi_card_asks_first_and_shows_the_page_after(self):
        self.wifi()                                          # added as it comes: the demo network
        self.cards.show()
        c = self.cards.cards[U.WIFI]
        self.assertIsNone(c.view)                            # no page, so no QR code of "Demo-WiFi"
        self.assertEqual(c.problem, "setup")
        self.assertTrue(c.say.isVisibleTo(c))
        self.assertEqual(A.tr(c.say_text.text()), A.tr("Укажите сеть и пароль — гости подключатся по QR-коду."))
        asked = []
        with unittest.mock.patch.object(self.cards, "open_setup", asked.append):
            c.say_btn.click()
        self.assertEqual(asked, [U.WIFI])
        c.restart()                                          # "Reload" does not get past it
        self.assertIsNone(c.view)
        self.lib.update(U.WIFI, config=U.wifi_config(c.record["config"], "Guests", "sunflower42", False))
        c = self.cards.cards[U.WIFI]
        self.assertIsNone(c.view)                            # the password isn't on the screen by itself
        self.assertNotIn("sunflower42", c.say_text.text())
        c.say_btn.click()
        self.assertTrue(c.view.started)
        self.assertIsNone(c.problem)
        self.assertFalse(c.say.isVisibleTo(c))
        self.cards.hide()                                    # covered again with the panel
        self.assertIsNone(c.view)
        self.cards.show()
        self.assertIsNone(c.view)
        self.assertEqual(A.tr(c.say_btn.text()), A.tr("Показать QR-код"))

    def test_wifi_card_of_somebody_who_set_it_up_is_left_alone(self):
        mine = {"network": "Guests", "password": "sunflower42", "header": "Wi-Fi", "showAuthType": False}
        self.wifi(mine)
        self.cards.show()
        self.cards.cards[U.WIFI].say_btn.click()
        self.assertTrue(self.cards.cards[U.WIFI].view.started)
        self.assertEqual(self.lib.get(U.WIFI)["config"], mine)

    def test_wifi_config_from_the_form(self):
        old = {"network": "Demo-WiFi", "password": "demo-password", "header": "Wi-Fi для гостей", "showAuthType": False, "qrSize": 90}
        c = U.wifi_config(old, "Guests", "sunflower42", False)
        self.assertEqual(c, {**old, "network": "Guests", "password": "sunflower42", "authType": "WPA"})
        self.assertEqual(U.wifi_values(c), ("Guests", "sunflower42", False))
        c = U.wifi_config(old, "Cafe", "typed but unused", True)                 # an open network
        self.assertEqual((c["network"], c["password"], c["authType"], c["showPassword"]), ("Cafe", "", "NONE", False))
        self.assertEqual(U.wifi_values(c), ("Cafe", "", True))
        self.assertNotIn("showPassword", U.wifi_config(c, "Cafe", "now-with-a-key", False))
        # the QR code's own marks get a backslash, and the card does not print what it would print wrong
        c = U.wifi_config(old, 'Tom & "Jerry"', r"a;b,c:d\e", False)
        self.assertEqual((c["network"], c["password"]), (r'Tom & \"Jerry\"', r"a\;b\,c\:d\\e"))
        self.assertEqual((c["showNetwork"], c["showPassword"]), (False, False))
        self.assertEqual(U.wifi_values(c), ('Tom & "Jerry"', r"a;b,c:d\e", False))
        back = U.wifi_config(c, "Guests", "sunflower42", False)                  # plain again: shown again
        self.assertNotIn("showNetwork", back)
        self.assertNotIn("showPassword", back)
        hidden = U.wifi_config({**old, "network": "Guests", "password": "sunflower42", "showPassword": False},
                               "Guests", "sunflower43", False)
        self.assertIs(hidden["showPassword"], False)                             # the person's own choice stays
        self.assertEqual(U.wifi_config({**old, "authType": "WEP"}, "Old", "abcde", False)["authType"], "WEP")

    def test_wifi_form(self):
        self.wifi()
        got = []
        d = U.WifiDialog(self.lib, self.lib.get(U.WIFI), None, ssid=lambda: got.append(1) or "Guests-5G")
        self.addCleanup(d.deleteLater)
        self.assertEqual(d.values(), ("", "", False))                            # the demo values are not offered
        self.assertFalse(d.ok.isEnabled())
        for _ in range(200):                                                     # the name comes from another thread
            APP.processEvents()
            if d.network.text():
                break
            __import__("time").sleep(0.01)
        self.assertEqual(d.network.text(), "Guests-5G")
        self.assertEqual(d.password.echoMode(), U.QLineEdit.EchoMode.Password)
        d.eye.click()
        self.assertEqual(d.password.echoMode(), U.QLineEdit.EchoMode.Normal)
        d.password.setText("short")
        self.assertFalse(d.ok.isEnabled())
        self.assertTrue(d.error.isVisibleTo(d))
        d.accept()                                                               # nothing is saved while it is wrong
        self.assertTrue(U.wifi_unset(self.lib.get(U.WIFI)["config"]))
        for text, fits in (("1234567", False), ("12345678", True), ("пар", False), ("пароль", True),    # bytes: 6 and 12
                           ("a" * 63, True), ("0123456789abcdef" * 4, True)):                           # and the key itself, 64 hex
            d.password.setText(text)
            self.assertIs(d.ok.isEnabled(), fits, text)
            self.assertIs(d.error.isVisibleTo(d), not fits, text)
        d.password.setText("short")
        d.open_.setChecked(True)
        self.assertTrue(d.ok.isEnabled())
        self.assertFalse(d.password.isEnabled())
        d.open_.setChecked(False)
        d.password.setText("sunflower42")
        self.assertFalse(d.error.isVisibleTo(d))
        d.accept()
        c = self.lib.get(U.WIFI)["config"]
        self.assertEqual((c["network"], c["password"], c["authType"]), ("Guests-5G", "sunflower42", "WPA"))
        self.assertEqual(c["header"], "Wi-Fi для гостей")                        # the rest of the settings stays
        with open(os.path.join(self.lib.root, "widgets.json"), encoding="utf-8") as f:
            self.assertIn("sunflower42", f.read())                               # plain text, as the form says
        again = U.WifiDialog(self.lib, self.lib.get(U.WIFI), None, ssid=lambda: self.fail("asked for the name again"))
        self.addCleanup(again.deleteLater)
        self.assertEqual(again.values(), ("Guests-5G", "sunflower42", False))

    def test_wifi_settings_open_the_form_and_the_rest_on_request(self):
        page = self.page()
        self.wifi()
        seen = []
        with (unittest.mock.patch.object(U.WifiDialog, "exec", lambda d: seen.append("form") or QDialog.DialogCode.Accepted),
              unittest.mock.patch.object(U.SetupDialog, "exec", lambda d: seen.append("json"))):
            page.setup(U.WIFI)
        self.assertEqual(seen, ["form"])
        seen.clear()
        with (unittest.mock.patch.object(U.WifiDialog, "exec", lambda d: seen.append("form") or U.WifiDialog.MORE),
              unittest.mock.patch.object(U.SetupDialog, "exec", lambda d: seen.append("json"))):
            page.setup(U.WIFI)
            self.add()
            page.setup("A")                                  # any other module: its settings as before
        self.assertEqual(seen, ["form", "json", "json"])

    def test_the_network_name_is_read_and_no_password(self):
        ru = ("\n    Имя                   : Беспроводная сеть\n    Состояние             : подключено\n"
              "    SSID                   : Guests 5G\n    BSSID                  : 00:00:5e:00:53:01\n"
              "    Проверка подлинности   : WPA2-Personal\n")
        self.assertEqual(U.ssid_from_netsh(ru), "Guests 5G")
        self.assertEqual(U.ssid_from_netsh("    State : disconnected\n    BSSID : 00:00:5e:00:53:01\n"), "")
        self.assertEqual(U.ssid_from_netsh("    SSID : ?????\n"), "")           # a name the console could not print
        self.assertEqual(U.ssid_from_netsh(""), "")
        asked = []

        def run(cmd, **kw):
            asked.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, ru.encode("cp866") if cmd[0] == "netsh" else b"Guests 5G\n", b"")
        with (unittest.mock.patch.object(U.P, "run", run), unittest.mock.patch.object(U.shutil, "which", lambda n: n)):
            self.assertEqual(U.current_ssid(), "Guests 5G")
        # a name that is not Latin: netsh writes UTF-8 into a pipe on a newer Windows 11 (seen on
        # build 26300 with the console page 866), the console's page on an older one
        home = ru.replace("Guests 5G", "Дом 5G")
        self.assertEqual(U.ssid_from_netsh(U.console_text(home.encode("utf-8"), "cp866")), "Дом 5G")
        self.assertEqual(U.ssid_from_netsh(U.console_text(home.encode("cp866"), "cp866")), "Дом 5G")
        self.assertEqual(U.ssid_from_netsh(U.console_text("    SSID : Café\r\n".encode("cp850"), "cp850")), "Café")
        self.assertEqual(U.ssid_from_netsh(U.console_text(b"There is no wireless interface on the system.\r\n")), "")
        with unittest.mock.patch.object(U.P, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, home.encode("utf-8"), b"")), \
                unittest.mock.patch.object(U.P, "IS_WIN", True):
            self.assertEqual(U.current_ssid(), "Дом 5G")
        self.assertEqual(len(asked), 1)
        self.assertNotIn("key=clear", " ".join(asked[0]))                        # never the saved passwords
        self.assertNotIn("profile", " ".join(asked[0]))
        with unittest.mock.patch.object(U.P, "run", side_effect=OSError("no netsh")):
            self.assertEqual(U.current_ssid(), "")

    def test_nothing_is_written_without_a_yes(self):
        page = self.page()
        with unittest.mock.patch.object(U.AddDialog, "exec", lambda d: QDialog.DialogCode.Rejected):
            self.assertIsNone(page.add(W.bundled()[0]))
        self.assertEqual(os.listdir(self.lib.root), [])

    def test_unticked_permission_and_hosts_are_not_given(self):
        js = b'Module.register("A", {}); fetch("https://api.example.com/")'
        pj = json.dumps({"flingport": {"permissions": ["state", "keys"]}}).encode()
        d = U.AddDialog(W.Package({"A.js": js, "package.json": pj, "node_helper.js": b""}), None)
        self.addCleanup(d.deleteLater)
        self.assertEqual(d.approved(), (["state", "keys"], []))          # sites are never ticked beforehand
        d.perms["keys"].setChecked(False)
        d.hosts["api.example.com"].setChecked(True)
        self.assertEqual(d.approved(), (["state"], ["api.example.com"]))

    def test_config_editor(self):
        self.add("A", ["keys"])
        d = U.SetupDialog(self.lib, self.lib.get("A"))
        self.addCleanup(d.deleteLater)
        self.assertEqual(json.loads(d.edit.toPlainText()), {"a": 1})     # the module's defaults to start from
        d.edit.setPlainText('{"a": }')
        self.assertFalse(d.ok.isEnabled())
        self.assertTrue(d.error.isVisibleTo(d))
        d.accept()
        self.assertEqual(self.lib.get("A")["config"], {})
        d.edit.setPlainText('{"a": 2}')
        d.height_.setValue(120)
        d.perms["keys"].setChecked(False)
        d.accept()
        r = self.lib.get("A")
        self.assertEqual((r["config"], r["height"], r["permissions"]), ({"a": 2}, 120, []))

    def test_a_field_after_broken_json_keeps_the_others(self):
        S.F = A
        self.add("A")
        self.lib.update("A", config={"a": 1, "b": True, "c": True})
        d = U.SetupDialog(self.lib, self.lib.get("A"))
        self.addCleanup(d.deleteLater)
        d._put("b", False)
        d.edit.setPlainText('{"a": ')
        d._put("c", False)
        self.assertEqual(json.loads(d.edit.toPlainText()), {"a": 1, "b": False, "c": False})

    def test_every_phrase_has_english(self):
        import ast
        with unittest.mock.patch.object(A, "LANG", "en"):
            for mod in (U, W):
                with open(mod.__file__, encoding="utf-8") as f:
                    tree = ast.parse(f.read())
                docs = {id(n.body[0].value) for n in ast.walk(tree)
                        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and isinstance(n.body[0], ast.Expr)}
                names = {ru for ru, _ in U.NAMES.values()}                # title_of picks the language itself
                for n in ast.walk(tree):
                    if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and n.value not in names:
                        self.assertNotRegex(A.tr(n.value), "[а-яё]", n.value)


class RepairTest(unittest.TestCase):
    def test_linux_packages(self):
        def which(*have):
            return lambda n: "/usr/bin/" + n if n in have else None
        sep = os.sep
        own = U.qtwebengine_command(which("uv"), f"{sep}v{sep}lib{sep}PyQt6{sep}__init__.py", f"{sep}v", "6.12.1")
        self.assertEqual((own[0][1:3], own[0][-1]), (["pip", "install"], "PyQt6==6.12.1"))
        self.assertIn("PyQt6-WebEngine", own[0])                       # 6.140.1 is the one for Qt 6.12
        old = U.qtwebengine_command(which("uv"), f"{sep}v{sep}lib{sep}PyQt6{sep}__init__.py", f"{sep}v", "6.11.0")
        self.assertEqual(old[0][-1], "PyQt6-WebEngine==6.11.*")
        with unittest.mock.patch.object(U.P, "HOME", os.path.join(sep, "nowhere")):   # no uv: the venv's own pip
            cmd, _ = U.qtwebengine_command(which(), f"{sep}v{sep}lib{sep}PyQt6{sep}__init__.py", f"{sep}v", "6.12.1")
        self.assertEqual(cmd[:4], [sys.executable, "-m", "pip", "install"])
        for pm, pkg, _ in U.LINUX_PACKAGES:
            cmd, name = U.qtwebengine_command(which(pm, "pkexec"), "/usr/lib/PyQt6/__init__.py", "/v", "6.12.1")
            self.assertEqual((cmd[:2], cmd[-1], name), (["pkexec", pm], pkg, pkg))
        self.assertEqual(U.qtwebengine_command(which("dnf"), "/usr/lib/x", "/v", "6.12.1")[0], None)

    @unittest.skipUnless(sys.platform == "win32", "Windows")
    def test_the_installer_must_be_microsofts(self):
        win = os.environ["SystemRoot"]
        self.assertFalse(U.microsoft_signed(sys.executable))
        self.assertFalse(U.microsoft_signed(__file__))
        edge = os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Microsoft", "EdgeUpdate", "MicrosoftEdgeUpdate.exe")
        if os.path.exists(edge):
            self.assertTrue(U.microsoft_signed(edge), win)


class ProfileTest(unittest.TestCase):
    """FLING_PROFILE: a second FlingPort that shares nothing with the installed one."""

    def test_paths_and_names(self):
        d = tempfile.mkdtemp(prefix="fling-test-")
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import fling_platform as P, fling_tools as T, fling_widgets as W, json; "
                "P.toggle_login(); print(json.dumps([P.DATA, P.CONF, P.LOG, T.ROOT, T.STORE, W.ROOT, P.instance('x'), P.login_enabled()]))")
        here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        r = subprocess.run([sys.executable, "-c", code, here], capture_output=True, text=True, env={**os.environ, "FLING_PROFILE": d})
        *paths, name, login = json.loads(r.stdout)
        for p in paths:
            self.assertTrue(p.startswith(d), p)
        self.assertNotEqual(name, "x")
        self.assertFalse(login)


if __name__ == "__main__":
    unittest.main()
