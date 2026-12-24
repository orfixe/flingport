# SPDX-License-Identifier: MIT
"""What FlingPort says of Fling Agent and where: the panel's offer, Connect TV, Settings, the dimming menu, LIVE's
cursor, the "TV" card: two lines, always there. The TV is a stand-in.
Run: desktop/tests/run-windows.sh test_agent_words"""
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_wifi_debugging as WD  # noqa: E402

F, P, APP = WD.F, WD.P, WD.APP
AUI, WA = F.AUI, F.AUI.WA
setUpModule = WD.setUpModule
SHOTS = os.environ.get("AGENT_SHOTS")
A_ = WD.A_
NOW = F.AG.VERSION_CODE                              # the version this FlingPort brings


class Base(WD.Base):
    def setUp(self):
        super().setUp()
        self.known = {"code": 0, "alive": False, "dim": None}
        self.linked = True
        s, self.did = self.s, []
        for p in (mock.patch.object(WA.TV, "android", lambda s: bool(s.device) and s.device["kind"] == "androidtv"),
                  mock.patch.object(WA.TV, "adb_known", lambda s: self.linked),
                  mock.patch.object(F, "_adb_cached", lambda ip: "closed"),
                  mock.patch.object(F.AG, "apk_path", lambda: "x.apk"), mock.patch.object(WA, "_look", lambda *a, **k: None),
                  mock.patch.object(WA, "run", lambda s, what, panel, done: self.did.append((what, done))),
                  mock.patch.dict(WA._KNOWN, {A_: self.known}, clear=True), mock.patch.dict(WA._BUSY, clear=True)):
            p.start(); self.addCleanup(p.stop)
        for k in ("tv_helper", "tv_agent", "tour", "compact"):
            s.conf.pop(k, None)
        s.conf["ext_no"] = True
        s.tab, s.suggest, s.last_error, s.bt_setup, s.status, s.tv_health = None, None, None, False, {}, {}
        s.adb_ok = lambda *a, **k: self.linked
        WD.W.FACTS[A_] = {"id": "", "raw": "", "sdk": 0, "on": None}      # nothing to ask about wireless debugging

    def panel_offer(self):
        self.open()
        for _ in range(4):
            self.panel.sync(); APP.processEvents()
        return self.panel.grid_box.ask

    def whole(self, box):
        """Every word is on the screen, inside the box; both lines are always there."""
        self.assertTrue(box.line.isVisibleTo(box) and box.rest.isVisibleTo(box))
        self.assertEqual([x.text().replace("\xa0", " ") for x in (box.line, box.rest)], [F.tr(AUI.LINE), F.tr(AUI.REST)])
        for lab in (box.need, box.line, box.rest):
            if lab.isVisibleTo(box):
                self.assertGreaterEqual(lab.height(), lab.heightForWidth(lab.width()), lab.text())
        for b in (box.go, box.no, box.off):
            if b.isVisibleTo(box):
                self.assertGreaterEqual(b.width(), b.sizeHint().width(), b.text())
                self.assertTrue(box.rect().contains(b.geometry()), b.text())

    def shot(self, name, w):
        if SHOTS:
            for _ in range(5):
                APP.processEvents()
            self.panel.setWindowOpacity(1.0)
            w.grab().save(os.path.join(SHOTS, name + os.environ.get("AGENT_TAG", "") + ".png"))


class Words(Base):
    def test_the_claims(self):
        apk = os.path.join(HERE, "..", "..", "android", "assets", "tv-agent.apk")
        self.assertLess(os.path.getsize(apk), 110_000)                                    # "Under 110 KB"
        with zipfile.ZipFile(apk) as z:
            m = z.read("AndroidManifest.xml")
        for name, there in (("INTERNET", False), ("ACCESS_NETWORK_STATE", True)):
            word = "android.permission." + name
            self.assertEqual(word.encode() in m or word.encode("utf-16le") in m, there, word)

    def test_the_offer_in_the_panel(self):
        box = self.panel_offer()
        self.assertTrue(box.isVisibleTo(self.panel.body))
        self.assertEqual([b.isVisibleTo(box) for b in (box.go, box.no, box.off)], [True, True, False])
        self.assertLess(box.rest.font().pointSizeF() + box.rest.font().pixelSize(), box.line.font().pointSizeF() + box.line.font().pixelSize())
        self.whole(box); self.shot("panel", self.panel)
        for b in (box.go, box.no):
            self.assertIn(b, F.ACCESS.controls(self.panel))
            self.assertIn("Fling Agent", b.accessibleName())
        box.no.click()
        self.assertEqual((WA.said(self.s, A_), self.s.conf.get("tv_helper")), ("no", None))
        self.assertFalse(self.panel_offer().isVisibleTo(self.panel.body))

    def test_not_offered_where_it_cannot_be(self):
        for known, linked, kind in ((None, True, "androidtv"), ({**self.known, "code": NOW}, True, "androidtv"),
                                    (self.known, False, "androidtv"), (self.known, True, "chromecast")):
            with self.subTest(known=known, linked=linked, kind=kind):
                WA._KNOWN.clear(); WA._KNOWN.update({A_: known} if known else {})
                self.linked, self.s.device["kind"] = linked, kind
                self.assertFalse(WA.offer_due(self.s))

    def test_install_says_once_how_it_goes(self):
        self.panel_offer().go.click()
        self.assertEqual([d[0] for d in self.did], ["install"])
        self.assertIn("Play Protect", self.told[-1])
        self.did[0][1]("INSTALL_FAILED"); self.did[0][1](None)
        self.assertEqual(self.told[1:], [F.tr(AUI.FAILED), F.tr(AUI.DONE)])

    def test_two_separate_answers(self):
        """Fling Agent and the apps' names and icons: neither answer touches the other, whichever comes first."""
        TI, c = F.R.TI, self.s.conf
        for agent in ("yes", "no"):
            for names in (True, False):
                for first in ("agent", "names"):
                    with self.subTest(agent=agent, names=names, first=first):
                        c.pop("tv_agent", None); c.pop("tv_helper", None)
                        steps = [lambda: WA.keep(self.s, A_, agent), lambda: F.R.names_answer(c, names)]
                        for step in steps if first == "agent" else steps[::-1]:
                            step()
                        self.assertEqual((WA.looks_after(self.s, A_), TI.allowed(c)), (agent == "yes", names))
        for was in ("yes", "no"):                              # from 1.0.0: the names' switch leaves the agent's answer
            c.pop("tv_agent", None); c["tv_helper"] = was
            F.R.names_answer(c, was == "no")
            self.assertEqual((WA.looks_after(self.s, A_), WA.said(self.s, A_)), (was == "yes", ""))

    def check(self, code, **conf):
        """What FlingPort does by itself once ADB is up; → the TV's words, whether the agent was put on or started."""
        ran, put = [], []
        self.s.conf.update(conf)

        def adb(ip, args, timeout=20):
            ran.append(" ".join(args))
            out = (f"versionCode={code}\n" if code else "") + "asked\n" if "dumpsys package" in ran[-1] else ""
            return subprocess.CompletedProcess(args, 0, out, "")
        with mock.patch.object(F, "adb_cmd", adb), mock.patch.object(F.AG, "ensure", lambda *a, **k: put.append(1) or "ok"), \
                mock.patch.object(F.AG, "wants_install", lambda *a: False), mock.patch.object(F.AG, "health", lambda *a, **k: None):
            self.s._agent_check(A_, install=True)
        return put

    def test_nothing_is_put_on_a_tv_by_itself(self):
        self.assertEqual(self.check(0, tv_helper="yes"), [])           # the changeover from 1.0.0
        self.assertEqual(self.check(8, tv_helper="yes"), [1])          # one that is there is updated and started
        self.assertEqual(self.check(8, tv_helper="no"), [])
        WA.keep(self.s, A_, "yes")
        self.assertEqual(self.check(8), [1])                           # names switched off don't stop it
        self.assertEqual((self.check(0), WA.said(self.s, A_)), ([], "no"))      # taken off on the TV: it stays off

    def test_connect_tv(self):
        w = F.SetupWindow(self.s)
        self.addCleanup(lambda: (self.s.changed.disconnect(w.sync), w.close()))
        w.resize(520, 1000); w.show(); APP.processEvents(); w.sync(); APP.processEvents()
        box = w.agent
        self.assertEqual([b.isVisible() for b in (box, box.go, box.off, box.no)], [True, True, False, False])
        self.whole(box); self.shot("connect", box)
        self.known.update(code=NOW, alive=True)
        self.s.tv_health[A_] = {"kv": {"version": "0.14.0"}, "problems": [("hot", "88 °C")], "fixed": [], "source": "app"}
        w.sync(); APP.processEvents()
        self.assertEqual([b.isVisible() for b in (box.go, box.off)], [False, True])
        self.assertIn("0.14.0", box.how.text()); self.assertIn("88 °C", box.how.text())
        self.shot("connect-installed", box)
        asked = []
        with mock.patch.object(F, "ask", lambda *a, **k: asked.append(a) or len(asked) > 1), \
                mock.patch.object(WA, "remove", lambda s, done: done(None)):
            box.off.click()
            self.assertEqual(self.told, [])
            box.off.click()
        self.assertIn("Living room", asked[0][1])
        self.assertEqual(self.told, [F.tr(AUI.REMOVED)])
        self.known.update(code=NOW - 1); w.sync()
        self.assertEqual((box.go.isVisible(), box.go.text()), (True, F.tr(AUI.UPDATE)))
        self.linked = False; w.sync()
        self.assertEqual([b.isVisible() for b in (box, box.go, box.off, box.need)], [True, False, False, True])
        self.s.device["kind"] = "chromecast"; w.sync()
        self.assertFalse(box.isVisible())

    def test_settings(self):
        import fling_gateway as GW, fling_settings as FS
        self.s.gateway = GW.Gateway(self.s.conf, lambda ip: None, lambda: None)
        w = FS.open_settings(F, self.panel, "remote")            # the app's own door: it brings the window's phrases
        self.addCleanup(lambda: (w.close(), setattr(self.panel, "_settings", None)))
        APP.processEvents()
        w._sync_remote(); APP.processEvents()
        box = w.agent
        self.assertTrue(box.isVisible() and box.go.isVisible())
        self.whole(box); self.shot("settings", w)
        if F.LANG == "en":
            page = w.pages["remote"]
            self.assertEqual([x.text() for x in page.findChildren(F.QLabel) if re.search("[а-яё]", x.text(), re.I)], [])
        self.linked = False
        w._sync_remote()
        self.assertEqual((box.go.isVisible(), box.go.text()), (True, F.tr("Подключить ADB")))     # leads there, no dead key
        w.names_row.toggle.setChecked(True)
        self.assertEqual((self.s.conf["tv_helper"], WA.said(self.s, A_), WA.looks_after(self.s, A_)), ("yes", "", False))

    def menu(self, page):
        m, gone = F.QMenu(self.panel), []
        F.R.fill_more_menu(m, self.s, self.panel, page, gone.append)
        self.addCleanup(m.deleteLater)
        return m, gone

    def test_dimming(self):
        m, _gone = self.menu("dim")
        words = [a.text() for a in m.actions()]
        self.assertIn(F.tr(AUI.INSTALL), words)
        self.assertFalse([x for x in words if "%" in x])
        said = [w.text() for w in m.findChildren(F.QLabel)]
        self.assertTrue([x for x in said if AUI.lines() in x], said)
        m.adjustSize(); self.shot("dimming", m)
        self.linked = False
        self.assertIn(F.tr("Подключить ADB"), [a.text() for a in self.menu("dim")[0].actions()])
        self.linked = True
        self.known.update(code=NOW, alive=True)
        self.assertIn("40 %", [a.text() for a in self.menu("dim")[0].actions()])

    def test_live(self):
        w = F.LiveWindow(self.s)
        self.addCleanup(w.close)
        box, c = w.agent_box, self.s.conf
        self.addCleanup(lambda: c.pop("live_mouse", None))
        c["live_mouse"] = "sdk"; w.show_page(1)
        self.assertTrue(box.isHidden())
        c["live_mouse"] = "uhid"; w._page_labels()
        self.assertFalse(box.isHidden())
        page = w.side.currentWidget()
        page.resize(w.SIDE_W, 480); APP.processEvents()
        self.whole(box); self.shot("live", page)
        self.known.update(code=NOW, alive=True)
        w._page_labels()
        self.assertTrue(box.isHidden())

    def test_every_language(self):
        for lang, theme in (("en", "light"), ("ru", "dark"), ("de", "light"), ("ar", "dark"), *((("ru", "light"), ("en", "dark"),
                            ("de", "dark"), ("ar", "light")) if SHOTS else ())):
            with self.subTest(lang=lang, theme=theme), tempfile.TemporaryDirectory() as home:
                env = dict(os.environ, AGENT_TAG=f"-{lang}-{theme}",
                           **dict.fromkeys(("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "FLING_CONFIG_HOME"), home))
                r = subprocess.run([sys.executable, os.path.abspath(__file__), "--child", lang, theme], env=env,
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=170)
                self.assertIn("all well", r.stdout, r.stdout[-3000:] + r.stderr[-2000:])


def child(lang: str, theme: str) -> None:
    F.LANG = lang
    look = F.Theme.__init__
    F.Theme.__init__ = lambda self, app, _conf: look(self, app, {"theme": theme})
    F.T = F.Theme(APP, {})
    F.apply_color_scheme(APP, {"theme": theme})
    APP.setStyleSheet(F.app_css())
    F.install_translation()
    if lang in LONG:                                       # the packs' own words come later
        packs, en = F.fling_i18n_packs, dict(F.EN_PHRASES)
        mine, real = {en[ru]: text for ru, text in LONG[lang].items()}, packs.translate_ui
        packs.translate_ui = lambda code, text: mine.get(text) or real(code, text)
    r = unittest.TestResult()
    for name in ("test_the_offer_in_the_panel", "test_connect_tv", "test_settings", "test_dimming", "test_live"):
        Words(name).run(r)
    print("all well" if r.wasSuccessful() else "\n".join(t for _x, t in r.errors + r.failures), flush=True)
    os._exit(0)


LONG = {
    "de": {AUI.LINE: "Dunkelt den TV-Bildschirm ab, hält den TV im Schlaf erreichbar und warnt bei Problemen.",
           AUI.REST: "Die Fernbedienung funktioniert auch ohne ihn. Unter 110 KB, kein Internetzugriff, lässt sich entfernen.",
           AUI.UPDATE: "Fling Agent aktualisieren", AUI.STATES["missing"]: "nicht installiert"},
    "ar": {AUI.LINE: "يعتّم شاشة التلفاز ويُبقيه متصلًا أثناء النوم وينبّه إلى المشكلات.",
           AUI.REST: "يعمل جهاز التحكم من دونه. 50 كيلوبايت، من دون إنترنت، ويمكن إزالته.",
           AUI.UPDATE: "تحديث Fling Agent", AUI.STATES["missing"]: "غير مثبَّت"}}


if __name__ == "__main__" and "--child" in sys.argv:
    sys.stdout.reconfigure(encoding="utf-8")
    child(*sys.argv[-2:])
if __name__ == "__main__":
    unittest.main()
