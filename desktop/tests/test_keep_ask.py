# SPDX-License-Identifier: MIT
"""Before FlingPort turns off a TV's network sleep it asks, once for each TV; until a yes nothing is written there,
and a TV it kept reachable before this question came is not asked. The adb is a stand-in that counts the writes:
no real TV. Run: desktop/tests/run-windows.sh test_keep_ask"""
import json
import os
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
import test_wifi_debugging as TW  # noqa: E402   the panel, the fake TVs and their adb
import fling_keepask as K  # noqa: E402
import fling_keepawake as KA  # noqa: E402
import fling_settings as ST  # noqa: E402

F, P, APP = TW.F, TW.P, TW.APP
setUpModule = TW.setUpModule
A_, B_ = TW.A_, TW.B_
SHOTS = os.environ.get("KEEP_SHOTS")
KEEPS = len(KA.KEEP_CMDS)


class Adb(TW.Adb):
    """…and what fling_keepawake sends: each `settings put` and each switch of Xiaomi's is a write."""
    def run(self, cmd, **kw):
        ip, line = cmd[2].split(":")[0], " ".join(cmd[4:])
        tv = None if self.dead else self.tvs.get(ip)
        if tv is not None and "settings put" in line and "adb_wifi" not in line:
            self.writes.append((ip, line))
        r = super().run(cmd, **kw)
        if tv is not None and line == K._READ:
            r.stdout = f"id={tv.id}\nsn={tv.sn}\n"
        return r


class Base(TW.Base):
    def setUp(self):
        super().setUp()
        s = self.s
        self.adb.__class__ = Adb
        self.adb.tvs[A_] = TW.FakeTv(on="1")                   # Wireless debugging is on: that question is not due
        for p in (mock.patch.dict(K.TVS, clear=True), mock.patch.object(KA, "neighbour_mac", lambda ip: ""),
                  mock.patch.object(F, "adb_firetv", lambda ip: None), mock.patch.object(F.CEC, "apply", lambda *a: []),
                  mock.patch.object(F.KV, "ADB", None), mock.patch.object(s, "_agent_check", lambda *a, **k: None)):
            p.start(); self.addCleanup(p.stop)
        for k in (K.CONF, K.BEFORE, "tv_keep_net", "adb_ports", "macs"):
            s.conf.pop(k, None)
        K.start(s.conf)                                        # a new installation: nobody was kept reachable yet

    def up(self, ip=A_):
        """This TV's ADB comes up."""
        self.s._on_adb_up(ip)

    def asked(self):
        return self.panel.keep_ask.box.isVisibleTo(self.panel.body)

    def open(self):
        super().open()
        return self.panel.keep_ask

    def say(self):
        return [v.get("say") for v in (self.s.conf.get(K.CONF) or {}).values()]


class Consent(Base):
    def test_nothing_is_written_before_the_answer(self):
        for _ in range(3):
            self.up()
        self.open()
        self.assertTrue(self.asked())
        self.assertEqual(self.panel.keep_ask.line.text.text(), F.tr(K.ASK) + "\n" + F.tr(K.WHY))
        self.panel.hide()
        for _ in range(3):
            self.up(); self.open()
        self.assertEqual((self.adb.writes, self.say()), ([], []))

    def test_the_cec_profile_waits_for_the_same_yes(self):
        """1.1.1: the box's HDMI-CEC settings were put back at every link, asked or not."""
        put = []
        with mock.patch.object(F.CEC, "apply", lambda adb, chosen=False: put.append(chosen) or []):
            self.up()
            self.assertEqual(put, [])                          # no answer yet: nothing of the TV's is touched
            self.open().line.no.click()
            self.assertEqual(self.say(), ["no"])
            self.up()
            self.assertEqual(put, [])
            with mock.patch.object(self.s.tva, "cec_chosen", lambda: True):     # HDMI-CEC chosen for its volume: that is a yes to CEC
                self.up()
            self.assertEqual(put, [True])
            self.s.conf[K.CONF] = {k: {**v, "say": "yes"} for k, v in self.s.conf[K.CONF].items()}
            self.up()
            self.assertEqual(put, [True, False])

    def test_yes_is_written_now_and_with_each_link(self):
        self.up(); w = self.open()
        w.line.yes.click()
        self.assertEqual((len(self.adb.writes), {ip for ip, _ in self.adb.writes}, self.say()), (KEEPS, {A_}, ["yes"]))
        self.assertIn((A_, "settings put global low_power_standby_enabled 0"), self.adb.writes)
        self.panel.sync()
        self.assertFalse(self.asked())
        F._adb_remember(A_, "offline"); self.up()              # some boxes put the settings back: sent again
        self.assertEqual(len(self.adb.writes), 2 * KEEPS)
        self.open()
        self.assertFalse(self.asked())

    def test_no_writes_nothing_later_either(self):
        self.up(); self.open().line.no.click()
        self.assertEqual(self.say(), ["no"])
        self.s.conf = json.loads(json.dumps(self.s.conf))      # another start
        K.TVS.clear()
        self.adb.tvs[B_] = self.adb.tvs.pop(A_)                # …and another address, another name
        self.choose(B_, "Bedroom")
        for _ in range(3):
            self.up(B_); self.open()
            self.assertFalse(self.asked())
        self.assertEqual((self.adb.writes, F.KQ.allowed(self.s.conf, B_)), ([], False))   # `allowed`: Fling Agent's fix

    def test_a_tv_from_before_the_question_goes_on_as_it_was(self):
        s = self.s
        s.conf.pop(K.BEFORE)
        s.conf["adb_ports"] = {A_: 5555}                       # 1.1.0 had ADB with it
        K.start(s.conf)
        self.up(); self.open()
        self.assertFalse(self.asked())
        self.assertEqual((len(self.adb.writes), self.say(), s.conf[K.BEFORE]), (KEEPS, ["yes"], []))
        self.adb.tvs[B_] = TW.FakeTv("ffeeddccbbaa0099", on="1")   # a TV bought since is asked about
        self.choose(B_, "Bedroom"); self.up(B_); self.open()
        self.assertTrue(self.asked())
        self.assertEqual({ip for ip, _ in self.adb.writes}, {A_})
        K.start(s.conf)                                        # the next start doesn't count the new one as an old one
        self.assertEqual(s.conf[K.BEFORE], [])

    def test_the_switch_in_settings_is_over_all_of_it(self):
        s = self.s
        s.conf["tv_keep_net"] = False
        self.up(); self.open()
        self.assertFalse(self.asked())                         # off: nobody is asked…
        s.conf[K.CONF] = {K._id(A_): {"say": "yes"}}
        F._adb_remember(A_, "offline"); self.up()
        self.assertEqual(self.adb.writes, [])                  # …and nothing is written, not even after a yes
        s.conf.pop(K.CONF)
        with mock.patch.object(F, "save_conf", lambda conf: None):
            s.adb_ok = lambda *a, **k: False
            ST.SettingsWindow._set_keep_net(types.SimpleNamespace(state=s), True)
            self.assertEqual((self.say(), self.adb.writes), ([], []))   # no link to the chosen TV: no answer made up
            s.adb_ok = lambda *a, **k: True
            ST.SettingsWindow._set_keep_net(types.SimpleNamespace(state=s), False)
            ST.SettingsWindow._set_keep_net(types.SimpleNamespace(state=s), True)   # by hand, this TV chosen: a yes
        self.assertEqual((self.say(), len(self.adb.writes)), (["yes"], KEEPS))
        self.open()
        self.assertFalse(self.asked())

    def test_the_answer_goes_to_the_tv_it_was_given_for(self):
        self.up(); w = self.open()
        self.now = False
        w.line.yes.click()
        self.adb.tvs[A_] = TW.FakeTv("ffeeddccbbaa0099", on="1")   # another one got the address before it went out
        self.jobs.pop()()
        self.assertEqual(self.adb.writes, [])

    def test_one_question_at_a_time_wireless_debugging_first(self):
        self.adb.tvs[A_] = TW.FakeTv()                         # Wireless debugging is off there: both are due
        self.up(); self.ready(); TW.Base.open(self)
        self.assertEqual((TW.Base.asked(self), self.asked()), (True, False))
        self.panel.wifi_ask.line.no.click()
        self.panel.sync()
        self.assertFalse(self.asked())                         # the next one waits for the panel to open again
        self.open()
        self.assertTrue(self.asked())
        self.assertEqual(self.adb.writes, [])

    def test_the_words_are_in_every_language(self):
        en = dict(F.EN_PHRASES)
        for name in sorted(n for n in os.listdir(os.path.join(HERE, "..", "i18n")) if n.endswith(".json")):
            with open(os.path.join(HERE, "..", "i18n", name), encoding="utf-8") as f:
                by = json.load(f)["by_en"]
            for ru, _en in K.PHRASES:
                self.assertEqual(en[ru], _en)
                self.assertIn(_en, by, name)

    def test_seen(self):
        """What a person gets: the line with both buttons inside the panel, in Russian and in English."""
        self.up(); line = self.open().line
        for _ in range(5):
            APP.processEvents()
        self.assertTrue(line.isVisible())
        self.assertGreaterEqual(line.text.height(), line.text.heightForWidth(line.text.width()))
        self.assertLessEqual(max(line.no.geometry().right(), line.yes.geometry().right()), line.width() - 8)
        self.assertEqual((line.yes.text(), line.no.text()), (F.tr(K.YES), F.tr(K.NO)))
        for b in (line.yes, line.no):
            self.assertIn(b, F.ACCESS.controls(self.panel))    # Tab, then Enter or Space
            self.assertIn("Living room", b.accessibleName())
        if SHOTS:
            self.panel.setWindowOpacity(1.0)
            self.panel.grab().save(os.path.join(SHOTS, f"panel-{F.LANG}.png"))


if __name__ == "__main__":
    unittest.main()
