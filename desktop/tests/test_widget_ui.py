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
from PyQt6.QtWidgets import QApplication, QDialog, QLabel, QWidget  # noqa: E402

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
            if k.startswith("MMM-FlingPort"):
                self.assertEqual(own[k], v, k)
        for mini in ("MMM-FlingPortNow", "MMM-FlingPortBreak", "MMM-FlingPortVolume"):
            self.assertIn(mini, own)
            self.assertIn(mini, U.NAMES)
            self.assertEqual(U.NAMES[mini], own[mini], mini)
            self.assertIn(mini, installed)
        self.assertIn(("Мини-приложения", "Mini apps"), U.PHRASES)
        self.assertIn(("Мини-приложений пока нет.", "No mini apps yet."), U.PHRASES)
        self.assertNotIn(("Виджеты", "Widgets"), U.PHRASES)
        self.assertNotIn(("Виджетов пока нет.", "No widgets yet."), U.PHRASES)
        self.assertEqual(self.lib.get("weather")["config"]["weatherProvider"], "openmeteo")     # catalog.json
        self.assertEqual(self.lib.get("weather")["hosts"], ["api.open-meteo.com"])              # without it there is no weather
        climate = self.lib.get("MMM-FlingPortClimate")
        self.assertIsNotNone(climate)
        self.assertEqual(set(climate["permissions"]), {"climate", "climate.set"})
        self.assertEqual(self.lib.get("MMM-WiFiPassword")["hosts"], [])
        self.assertFalse(page.more_box.isVisibleTo(page))

    def test_komplekte_lists_everything_not_installed(self):
        """Empty library: «В комплекте» shows every bundled module, mini apps first."""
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
        self.assertEqual(page.more.count(), len(offered))
        self.assertTrue(page.more_box.isVisibleTo(page))
        self.assertEqual(self.lib.records, [])  # listed ≠ installed
        self.assertEqual(offered[:12], [
            "MMM-FlingPortBack", "MMM-FlingPortBreak", "MMM-FlingPortChannels",
            "MMM-FlingPortHome", "MMM-FlingPortInfo", "MMM-FlingPortMute", "MMM-FlingPortNow", "MMM-FlingPortPlay",
            "MMM-FlingPortSleep", "MMM-FlingPortSource", "MMM-FlingPortVolStep", "MMM-FlingPortVolume"])   # the mini apps, then the rest
        self.assertNotIn("miniapp", [U.catalog_kind(os.path.join(W.assets(), "modules", n)) for n in offered[12:]])
        with open(os.path.join(W.assets(), "modules", "own.json"), encoding="utf-8") as f:
            for m in json.load(f)["modules"]:
                self.assertIn(m["module"], offered)
        self.assertIn("weather", offered)
        shown = [w.text() for i in range(page.more.count())
                 for w in page.more.itemAt(i).widget().findChildren(QLabel)]
        self.assertEqual(shown, [U.title_of(n) for n in offered])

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
        self.assertEqual((own[0][1:3], own[0][-1]), (["pip", "install"], "PyQt6-WebEngine==6.12.*"))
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
