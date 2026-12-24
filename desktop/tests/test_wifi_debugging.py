# SPDX-License-Identifier: MIT
"""Before FlingPort switches on "Wireless debugging" on a TV it asks, once for each TV; without a yes nothing is
written there. The adb is a stand-in that counts the writes: no real TV.
Run: desktop/tests/run-windows.sh test_wifi_debugging"""
import json
import os
import subprocess
import sys
import tempfile


import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
import test_first_use as FU  # noqa: E402
import fling_conf as CF  # noqa: E402
import fling_wifiadb as W  # noqa: E402

F, P, APP = FU.F, FU.P, FU.APP
setUpModule = FU.setUpModule
A_, B_ = "192.0.2.20", "192.0.2.21"
SHOTS = os.environ.get("WIFI_SHOTS")


class FakeTv:
    def __init__(self, tid="a1b2c3d4e5f60718", on="0", sdk="34", sn="SN12345"):
        self.id, self.on, self.sdk, self.sn, self.takes = tid, on, sdk, sn, True
        self.after = 0                                         # it asks on its screen: allowed after so many looks


class Adb:
    """`adb -s <address>:<port> shell …` for the TVs there are."""
    def __init__(self):
        self.tvs, self.writes, self.reads, self.dead = {}, [], [], False

    def run(self, cmd, **_kw):
        ip, line = cmd[2].split(":")[0], " ".join(cmd[4:])
        tv, out, rc = self.tvs.get(ip), "", 0
        if tv is None or self.dead:
            rc = 1
        elif "settings put global adb_wifi" in line:
            self.writes.append((ip, line))
            if tv.takes and not tv.after:
                tv.on = "1"
            tv.asks = tv.takes
        elif "adb_wifi_enabled" in line:
            self.reads.append(ip)
            if tv.after and getattr(tv, "asks", False):
                tv.after -= 1
                tv.on = "0" if tv.after else "1"
            out = f"id={tv.id}\nsn={tv.sn}\nsdk={tv.sdk}\non={tv.on}\n"
        return subprocess.CompletedProcess(cmd, rc, out, "")


class Base(FU.App):
    def setUp(self):
        super().setUp()
        self.adb, self.told, s = Adb(), [], self.s
        self.adb.tvs[A_] = FakeTv()
        self.now = True                                        # bg jobs end at once; False: they wait in self.jobs
        self.jobs = []

        def bg(work, done=None, own=False):
            def job():
                try:
                    r, e = work(), None
                except Exception as x:
                    r, e = None, x
                done and done(r, e)
            job() if self.now else self.jobs.append(job)
        real = P.run
        for p in (mock.patch.dict(W.FACTS, clear=True), mock.patch.object(W, "WAIT", (0, 15)), mock.patch.object(W, "_waiting", set()), mock.patch.object(W, "_asking", set()),
                  mock.patch.object(P, "run", lambda c, **k: self.adb.run(c, **k) if "shell" in c else real(c, **k)),
                  mock.patch.object(P, "notify", lambda t, *a, **k: self.told.append(t)),
                  mock.patch.object(s, "bg", bg)):
            p.start(); self.addCleanup(p.stop)
        for k in (W.CONF, "adb_wifi_checked"):
            s.conf.pop(k, None)
        s.adb_ok = lambda *a, **k: True
        s.tv_pairing, s.cast_in_flight = "idle", False
        self.choose(A_)
        self.panel.hide()

    def choose(self, ip, name="Living room"):
        self.s.device = {"name": name, "ip": ip, "kind": "androidtv"}

    def ready(self):
        """The link is up and the TV was looked at, the panel closed."""
        W.look(self.s)

    def open(self):
        self.panel.hide()
        self.panel.show_panel(fade=False)
        APP.processEvents()
        self.panel.sync()
        return self.panel.wifi_ask

    def asked(self):
        w = self.panel.wifi_ask
        return w.box.isVisibleTo(self.panel.body)

    def say(self):
        return {k: v.get("say") for k, v in (self.s.conf.get(W.CONF) or {}).items()}


class Consent(Base):
    def test_nothing_is_written_without_a_yes(self):
        self.ready(); self.open()
        self.assertTrue(self.asked())
        self.panel.hide()
        for _ in range(5):
            self.open(); self.ready()
        self.assertEqual((self.adb.writes, len(self.adb.reads)), ([], 1))

    def test_yes_writes_once_and_says_so(self):
        self.ready(); w = self.open()
        w.line.yes.click()
        self.assertEqual(self.adb.writes, [(A_, W._WRITE)])
        self.assertEqual((self.adb.tvs[A_].on, self.told), ("1", [F.tr(W.CONFIRM), F.tr(F.WIFI_ADB_ON)]))
        self.panel.sync()
        self.assertFalse(self.asked())
        self.adb.tvs[A_].on = "0"                              # switched off on the TV since: it stays off
        for _ in range(3):
            W.forget(A_); self.ready(); self.open()
        self.assertEqual(len(self.adb.writes), 1)
        self.assertEqual(W.view(self.s)[0], "off")
        self.assertFalse(self.asked())

    def test_no_is_kept_and_nothing_asks_again(self):
        self.ready(); w = self.open()
        w.line.no.click()
        self.assertEqual(list(self.say().values()), ["no"])
        self.s.conf = json.loads(json.dumps(self.s.conf))      # another start
        W.FACTS.clear()
        self.ready()
        self.choose(A_, "Bedroom")                             # another name
        self.open()
        self.assertFalse(self.asked())
        self.adb.tvs[B_] = self.adb.tvs.pop(A_)                # another address
        self.choose(B_); W.forget(A_); self.ready(); self.open()
        self.assertFalse(self.asked())
        self.assertEqual(self.adb.writes, [])
        self.assertIn(A_, self.s.conf["adb_wifi_checked"])     # 1.0.0, put back, doesn't switch it on either

    def test_another_tv_at_the_same_address_is_another_question(self):
        self.ready(); self.open().line.no.click()
        self.adb.tvs[A_] = FakeTv("ffeeddccbbaa0099")
        F._adb_remember(A_, "offline")                         # the link broke: who answers next is asked who it is
        self.ready(); self.open()
        self.assertTrue(self.asked())

    def test_the_answer_goes_to_the_tv_it_was_given_for(self):
        self.ready(); w = self.open()
        self.now = False
        w.line.yes.click()
        self.adb.tvs[A_] = FakeTv("ffeeddccbbaa0099")          # another one got the address before it went out
        self.jobs.pop()()
        self.assertEqual(self.adb.writes, [])

    def test_a_no_right_after_the_yes(self):
        self.ready(); w = self.open()
        self.now = False
        w.line.yes.click()
        W.answer(self.s, w.line.tv, False)
        for j in self.jobs:
            j()
        self.assertEqual((self.adb.writes, list(self.say().values())), ([], ["no"]))

    def test_nothing_to_ask(self):
        for tv in (FakeTv(on="1"), FakeTv(sdk="29"), FakeTv(on="null"), FakeTv("null", sn="unknown"), FakeTv("", sn="00000000")):
            with self.subTest(**vars(tv)):
                self.panel.hide()
                self.adb.tvs[A_] = tv
                W.FACTS.clear(); self.ready(); self.open()
                self.assertFalse(self.asked())
        self.assertEqual(self.adb.writes, [])

    def test_a_silent_tv_is_not_pestered(self):
        self.adb.dead = True
        for _ in range(4):
            self.ready()
        self.assertEqual((self.adb.writes, W.view(self.s)), ([], None))

    def test_a_tv_that_refuses(self):
        self.adb.tvs[A_].takes = False
        self.ready(); self.open().line.yes.click()
        self.assertEqual((len(self.adb.writes), self.told), (1, [F.tr(W.CONFIRM), F.tr(W.FAILED)]))
        for _ in range(3):                                     # never again by itself: the TV would ask at each link
            W.forget(A_); self.ready()
        self.assertEqual((len(self.adb.writes), W.view(self.s)[0]), (1, "off"))
        self.adb.tvs[A_].takes = True
        W.answer(self.s, W.view(self.s)[1], True)              # Connect TV: the person asks once more
        self.assertEqual((len(self.adb.writes), self.adb.tvs[A_].on), (2, "1"))

    def test_the_tv_asks_on_its_own_screen(self):
        self.adb.tvs[A_].after = 9
        self.ready(); w = self.open()
        self.now = False
        w.line.yes.click()
        self.assertEqual((W.view(self.s)[0], self.told), ("wait", [F.tr(W.CONFIRM)]))       # not "it is off"
        self.jobs.pop()()
        self.assertEqual((len(self.adb.writes), self.told[1:], W.view(self.s)[0]), (1, [F.tr(F.WIFI_ADB_ON)], "yes"))

    def test_allowed_there_later_than_it_was_waited_for(self):
        self.adb.tvs[A_].after = 40
        self.ready(); self.open().line.yes.click()
        self.assertEqual((self.told[-1], W._waiting), (F.tr(W.FAILED), set()))
        self.adb.tvs[A_].on, self.adb.tvs[A_].after = "1", 0
        W.forget(A_); self.ready()
        self.assertEqual((len(self.adb.writes), W.view(self.s)[0]), (1, "yes"))

    def test_a_yes_that_did_not_get_there_goes_out_once(self):
        tv = self.adb.tvs.pop(A_)
        self.s.conf[W.CONF] = {W._facts(f"id={tv.id}")["id"]: {"say": "yes", "asked": True}}
        self.ready()
        self.assertEqual(self.adb.writes, [])
        tv.takes, self.adb.tvs[A_] = False, tv
        for _ in range(3):
            W.forget(A_); self.ready()
        self.assertEqual(len(self.adb.writes), 1)


class Quiet(Base):
    def test_never_in_the_middle_of_something(self):
        self.open()                                            # known only now, the panel is open: not this time
        self.assertIsNotNone(W.view(self.s))
        self.assertFalse(self.asked())
        self.open()
        self.assertTrue(self.asked())

    def test_not_beside_an_error_a_code_or_a_cast(self):
        self.ready()
        for name, busy, idle in (("last_error", "x", None), ("tv_pairing", "pin", "idle"), ("cast_in_flight", True, False)):
            with self.subTest(name):
                setattr(self.s, name, busy)
                self.open()
                self.assertFalse(self.asked())
                setattr(self.s, name, idle)

    def test_seen_once_it_is_not_repeated_but_stays_in_connect(self):
        self.ready(); w = self.open()
        self.assertTrue(w._seen.isActive())
        w._was_seen()
        self.open()
        self.assertFalse(self.asked())
        self.assertEqual((W.view(self.s)[0], self.adb.writes), ("ask", []))

    def test_a_glance_is_not_asked(self):
        self.ready(); w = self.open()
        self.panel.hide()                                      # closed at once
        self.assertFalse(w._seen.isActive())
        self.open()
        self.assertTrue(self.asked())

    def test_another_tv_chosen_takes_it_away(self):
        self.ready(); self.open()
        self.choose(B_)
        self.panel.sync()
        self.assertFalse(self.asked())

    def test_other_ways_never_ask_or_write(self):
        """Groups, scenes, mini apps and the bridge reach a TV through adb_state and adb_cmd."""
        self.s.conf[W.CONF] = {W._facts("id=a1b2c3d4e5f60718")["id"]: {"say": "yes"}}
        with mock.patch.object(P, "adb_available", lambda *a: True), mock.patch.object(F, "_port_answers", lambda *a: True), \
                mock.patch.object(F, "_adb_link", lambda serial: "device"), mock.patch.object(F, "adb_mdns", lambda *a: {}), \
                mock.patch.object(F, "live_conf", lambda: self.s.conf):
            for ip in (A_, B_):
                self.assertEqual(F.adb_state(ip, force=True), "device")
        self.assertEqual((self.adb.writes, self.adb.reads), ([], []))

    def test_one_place_writes_it(self):
        folder, found = os.path.join(HERE, ".."), []
        for n in os.listdir(folder):
            if n.endswith(".py"):
                with open(os.path.join(folder, n), encoding="utf-8") as f:
                    if "adb_wifi_enabled 1" in f.read():
                        found.append(n)
        self.assertEqual(found, ["fling_wifiadb.py"])


class Kept(Base):
    def test_from_1_0_0_and_back(self):
        """1.0.0's file: its list of addresses is no answer, and its links go on. 1.0.0 reads the new one."""
        self.s.conf["adb_wifi_checked"] = [A_]
        self.ready(); self.open()
        self.assertTrue(self.asked())
        self.assertEqual(self.adb.writes, [])
        self.adb.tvs[A_].on = "1"                              # it had been switched on there: nothing to ask, nothing off
        W.forget(A_); self.ready(); self.open()
        self.assertFalse(self.asked())
        self.assertEqual((self.adb.writes, self.adb.tvs[A_].on), ([], "1"))

    def test_a_damaged_file(self):
        self.assertNotIn(W.CONF, CF.sane({W.CONF: ["x"]}))
        tid = W._facts("id=a1b2c3d4e5f60718")["id"]
        for bad in (["x"], {tid: "yes"}, {tid: {"say": 1}}, None):
            with self.subTest(bad=bad):
                self.s.conf[W.CONF] = bad
                W.forget(A_); self.ready(); self.open()
                self.assertTrue(self.asked())
        self.assertEqual(self.adb.writes, [])

    def test_the_tv_s_id_is_not_in_the_file_as_it_is(self):
        self.ready(); self.open().line.no.click()
        self.assertNotIn("a1b2c3d4e5f60718", json.dumps(self.s.conf[W.CONF]))


class Look(Base):
    def setup_window(self):
        w = F.SetupWindow(self.s)
        self.addCleanup(lambda: (self.s.changed.disconnect(w.sync), w.close()))
        w.show(); APP.processEvents(); w.sync(); APP.processEvents()
        return w

    def test_connect_tv_asks_and_lets_one_change_it(self):
        w = self.setup_window()
        shown = lambda: (w.wifi.isVisible(), w.wifi.yes.isVisible(), w.wifi.no.isVisible())
        self.assertEqual((shown(), w.wifi.text.text()), ((True, True, True), W.ASK))
        w.wifi.no.click(); w.sync()
        self.assertEqual((shown(), w.wifi.text.text(), self.adb.writes), ((True, True, False), W.SAID_NO, []))
        w.wifi.yes.click(); w.sync()
        self.assertEqual((shown(), len(self.adb.writes)), ((True, False, True), 1))
        self.assertIn(W.OFF_ON_TV, w.wifi.text.text())         # and how to switch it off there
        w.wifi.no.click(); w.sync()
        self.assertEqual(list(self.say().values()), ["no"])
        self.assertEqual((self.adb.tvs[A_].on, len(self.adb.writes)), ("1", 1))    # nothing is switched off
        self.s.adb_ok = lambda *a, **k: False
        w.sync()
        self.assertFalse(w.wifi.isVisible())

    def test_keyboard_and_names(self):
        self.ready(); line = self.open().line
        for b, word in ((line.yes, W.YES), (line.no, W.NO)):
            self.assertIn(b, F.ACCESS.controls(self.panel))    # Tab, then Enter or Space
            self.assertTrue(b.accessibleName().startswith(word))
            self.assertIn("Living room", b.accessibleName())
            self.assertEqual(b.accessibleDescription(), W.ASK)
        w = self.setup_window()
        for b in (w.wifi.yes, w.wifi.no):
            self.assertTrue(b.focusPolicy() & F.Qt.FocusPolicy.TabFocus)

    def test_every_word_is_seen(self):
        for lang, theme in ((x, t) for t in ("light", "dark") for x in ("ru", "en", "de", "ar")):
            if not SHOTS and (lang in ("ru", "de")) != (theme == "light"):
                continue
            with self.subTest(lang=lang, theme=theme), tempfile.TemporaryDirectory() as home:
                env = dict(os.environ, **dict.fromkeys(("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "FLING_CONFIG_HOME"), home))
                r = subprocess.run([sys.executable, os.path.abspath(__file__), "--child", lang, theme], env=env,
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
                self.assertIn("all words seen", r.stdout, r.stdout[-1500:] + r.stderr[-3000:])


# how long the words get in other languages; the packs' own come later
LONG = {
    "de": {W.ASK: "Kabelloses Debugging auf dem TV einschalten? Damit kann sich FlingPort auch nach einem Neustart des TVs über "
                  "ADB verbinden. Die Antwort lässt sich unter „TV verbinden“ ändern.",
           W.YES: "Einschalten", W.NO: "Nicht einschalten"},
    "ar": {W.ASK: "هل تريد تشغيل «تصحيح الأخطاء اللاسلكي» على التلفاز؟ به يستطيع FlingPort الاتصال عبر ADB حتى بعد إعادة تشغيل "
                  "التلفاز. يمكنك تغيير الإجابة لاحقًا في «توصيل التلفاز».",
           W.YES: "تشغيل", W.NO: "عدم التشغيل"}}


def child(lang: str, theme: str) -> None:
    """One language and one look, as FlingPort starts with them."""
    F.LANG = lang
    look = F.Theme.__init__
    F.Theme.__init__ = lambda self, app, _conf: look(self, app, {"theme": theme})      # whichever one the tests ask for
    F.T = F.Theme(APP, {})
    F.apply_color_scheme(APP, {"theme": theme})
    APP.setStyleSheet(F.app_css())
    if lang in LONG:
        packs, en = F.fling_i18n_packs, dict(F.EN_PHRASES)
        mine, real = {en[ru]: text for ru, text in LONG[lang].items()}, packs.translate_ui
        packs.translate_ui = lambda code, text: mine.get(text) or real(code, text)
    F.install_translation()

    class One(Look):
        def runTest(self):
            self.ready(); line = self.open().line
            for _ in range(5):
                APP.processEvents()
            w = self.setup_window()
            for x in (line, w.wifi):
                self.assertTrue(x.isVisible())
                self.assertGreaterEqual(x.text.height(), x.text.heightForWidth(x.text.width()))
                self.assertLessEqual(max(x.no.geometry().right(), x.yes.geometry().right()), x.width() - 8)
                self.assertEqual(x.text.text(), F.tr(W.ASK))
                self.assertEqual(x.no.text(), F.tr(W.NO))
            if SHOTS:
                self.panel.setWindowOpacity(1.0)
                self.panel.grab().save(os.path.join(SHOTS, f"panel-{lang}-{theme}.png"))
                w.grab().save(os.path.join(SHOTS, f"connect-{lang}-{theme}.png"))
    r = unittest.TestResult()
    One().run(r)
    print("all words seen" if r.wasSuccessful() else "\n".join(t for _x, t in r.errors + r.failures), flush=True)
    os._exit(0)


if __name__ == "__main__" and "--child" in sys.argv:
    sys.stdout.reconfigure(encoding="utf-8")
    child(*sys.argv[-2:])
if __name__ == "__main__":
    unittest.main()
