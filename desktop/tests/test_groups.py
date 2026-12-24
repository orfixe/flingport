# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Several TVs at once: whose command it is, what waits, what is refused, what became of it. Nothing is
sent anywhere: the connections are stand-ins.  From desktop/:
    python3 -m unittest tests.test_groups"""
import json
import os
import sys
import unittest
from types import SimpleNamespace as NS
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tests.test_tv_switch as T                                    # noqa: E402
from PyQt6.QtCore import QObject                                    # noqa: E402

import fling_groups as G                                            # noqa: E402

F = T.A


def tv(n, name, **kw):
    return {"ip": f"192.0.2.{n}", "name": name, "uuid": f"id-{name}", **kw}


A, B, C = tv(1, "A"), tv(2, "B"), tv(3, "C")
SAM = {"ip": "192.0.2.9", "name": "Samsung", "kind": "samsung", "mac": "02:00:00:00:00:09"}


class Sound:
    """fling_tvaudio.TvAudio as a group uses it. The TV answers when a test calls show()."""
    def __init__(self):
        self.level, self.muted, self.want, self.on, self.of, self.done = 40, False, None, True, None, None
        self.ok, self.set, self.keys, self.by = True, [], [], []

    def active(self):
        return self.on

    def tv(self):
        return self.of

    def lost(self):
        return None

    def takes(self):
        return self.of is not None

    def mode(self):
        return "net" if self.of else None

    def volume(self):
        return {"level": self.level, "max": 100, "muted": self.muted}

    def _new(self, done):
        self.end(None)
        self.done = done
        return True

    def end(self, ok):
        done, self.done = self.done, None
        if done:
            done(ok)

    def set_level(self, n, done=None):
        if not self.ok:
            return False
        self.set.append(n)
        self.want = n
        return self._new(done)

    def change(self, by, done=None):
        self.by.append(by)
        return self.ok and self._new(done)

    def key(self, code, done=None):
        self.keys.append(code)
        self.sent = done
        return self.ok

    def show(self):
        self.level, self.want = self.want if self.want is not None else self.level, None
        self.end(True)


class Case(unittest.TestCase):
    def setUp(self):
        self.sent, self.threads = [], []

        class Thread:
            def __init__(t, target=None, **_kw):
                t.start = lambda: self.threads.append(target)
        for p in (mock.patch.object(G.threading, "Thread", Thread), mock.patch.object(F, "save_conf", lambda c: None),
                  mock.patch.object(F, "LANG", "ru")):
            p.start()
            self.addCleanup(p.stop)
        self.s = s = QObject()
        s.devices, s.conf, s.ip = [dict(A), dict(B), dict(C)], {}, None
        s.tva, s.sv = Sound(), NS(_off_marked=lambda ip: None)
        self.g = self.group("A", "B")

    def group(self, *names):
        g = G.Group(self.s)
        self.addCleanup(g._look.stop)
        for d in self.s.devices:
            if d["name"] in names:
                g.tick(d, True)
        return g

    def running(self):
        """What each TV is being told now: {name: command}."""
        return {j["tv"]["name"]: j["cmd"] for j in self.g._busy.values()}

    def answer(self, ip, res="ok"):
        self.g._on_result(self.g._busy[ip], res)

    def said(self, ip):
        return next((t["result"], t["state"], t["why"]) for t in self.g.status()["tvs"] if t["ip"] == ip)


class Unticked(Case):
    def test_what_waited_for_it_is_not_sent_and_the_others_go_on(self):
        self.g.run("pause")
        self.g.run("off")
        self.g.tick(A, False)
        self.assertEqual(self.g.word(A["ip"]), "Отменено.")
        self.assertEqual([c["name"] for c in self.g.status()["cancelled"]], ["A"])
        self.answer(A["ip"])
        self.answer(B["ip"])
        self.assertEqual(self.running(), {"B": "off"})
        self.assertNotIn(A["ip"], self.g.results)

    def test_ticked_again_it_does_not_get_the_old_ones(self):
        self.g.run("pause")
        self.g.run("off")
        self.g.tick(A, False)
        self.g.tick(A, True)
        self.answer(A["ip"])
        self.assertNotIn("A", self.running())
        self.assertNotIn(A["ip"], self.g.results)              # and the late answer is no news of anything

    def test_its_address_is_another_tvs_now(self):
        self.g.run("pause")
        self.g.run("off")
        self.s.devices[0] = tv(1, "Neighbour")
        self.answer(A["ip"])
        self.assertNotIn(A["ip"], self.g._busy)
        self.assertEqual(self.said(A["ip"]), ("failed", "refused", "gone"))
        self.answer(B["ip"])
        self.assertEqual(self.running(), {"B": "off"})

    def test_a_twin_without_ids_is_not_taken_for_it(self):
        self.s.devices = [{"ip": "192.0.2.50", "name": "TV"}]
        self.s.conf["tv_group"] = [{"ip": "192.0.2.51", "name": "TV"}]
        self.assertEqual((self.g.tvs(), self.g.run("off"), self.g.why, self.threads), ([], False, "away", []))

    def test_no_answer_ends_what_waited_and_a_late_one_says_nothing(self):
        self.g.run("pause")
        first = self.g._busy[A["ip"]]
        self.g.run("off")
        self.g._on_result(first, "silent")
        self.assertEqual(self.said(A["ip"]), ("silent", "unknown", ""))
        self.g._on_result(first, "ok")
        self.assertEqual(self.said(A["ip"])[0], "silent")
        self.assertEqual(self.running(), {"B": "pause"})


class Full(Case):
    def fill(self):
        self.g.run("pause")
        for _ in range(G.WAITING):
            self.assertTrue(self.g.run("up"))

    def drain(self, ip):
        got = []
        while ip in self.g._busy:
            got.append(self.g._busy[ip]["cmd"])
            self.answer(ip)
        return got

    def test_off_is_never_lost_and_goes_last_and_once(self):
        self.fill()
        self.assertTrue(self.g.run("off"))
        self.assertTrue(self.g.run("off"))
        self.assertEqual(self.said(A["ip"]), ("busy", "waiting", ""))
        self.assertEqual(self.drain(A["ip"]), ["pause", *["up"] * G.WAITING, "off"])
        self.assertEqual(self.said(A["ip"]), ("ok", "sent", ""))

    def test_one_too_many_is_refused_aloud(self):
        self.fill()
        self.assertFalse(self.g.run("mute"))
        self.assertEqual((self.g.why, self.said(A["ip"])), ("busy", ("failed", "refused", "queue")))
        self.assertEqual(self.g.word(A["ip"]), "Не принято: ТВ занят")
        self.assertNotIn("mute", self.drain(A["ip"]))
        self.assertEqual(self.said(A["ip"]), ("failed", "refused", "queue"))   # an older one that worked isn't its success

    def test_some_take_it_and_some_do_not(self):
        self.fill()
        self.drain(B["ip"])
        self.assertTrue(self.g.run("mute"))
        self.assertEqual((self.said(A["ip"])[1], self.said(B["ip"])[1]), ("refused", "waiting"))
        self.answer(B["ip"], "cant")
        self.assertEqual((self.said(A["ip"])[0], self.said(B["ip"])[0]), ("failed", "cant"))

    def test_nothing_goes_after_off(self):
        self.g.run("pause")
        self.g.run("off")
        self.assertFalse(self.g.run("up"))
        self.assertEqual(self.said(A["ip"]), ("failed", "refused", "queue"))
        self.assertEqual(self.drain(A["ip"]), ["pause", "off"])

    def test_off_under_way_is_not_sent_twice(self):
        self.g.run("off")
        self.g.run("off")
        self.assertEqual(self.drain(A["ip"]), ["off"])
        self.assertEqual(self.said(A["ip"])[0], "ok")

    def test_another_program_hears_why(self):
        import fling_actions as ACT
        self.s._tv_group = self.g
        self.fill()
        with self.assertRaises(ACT.Bad) as e:
            ACT.run(F, self.s, None, {"action": "group_mute"})
        self.assertEqual((e.exception.code, e.exception.http), ("group_busy", 409))

    def test_the_old_fields_of_the_status_stay(self):
        self.g.run("pause")
        st = self.g.status()
        json.dumps(st)
        self.assertLessEqual({"command", "busy", "tvs"}, st.keys())
        self.assertLessEqual({"name", "ip", "result"}, st["tvs"][0].keys())
        self.assertIn(st["tvs"][0]["result"], G.WORDS)


class Twins(unittest.TestCase):
    """Settings are kept by the TV's name; two of one name must not share the TV behind the box."""
    def test_each_has_its_own(self):
        conf = {"tv_prefs": {"TV": {"audio_tv": "192.0.2.9", "apps": [{"name": "YouTube", "pkg": "y"}]}}}
        one, two = tv(1, "TV", uuid="one"), tv(2, "TV", uuid="two")
        key = G.R.tv_key
        self.assertEqual(key(conf, one), "TV")
        other = key(conf, two)
        self.assertNotIn(other, ("TV", ""))
        self.assertNotIn("two", other)                         # no id of a TV in the name
        self.assertEqual(conf["tv_prefs"][other], {"apps": [{"name": "YouTube", "pkg": "y"}]})
        self.assertEqual((key(conf, dict(two, ip="192.0.2.70")), key(conf, one)), (other, "TV"))
        self.assertEqual(key(conf, {"ip": "192.0.2.3", "name": "TV"}), "TV")       # tells no id: as before


class Away(Case):
    def names(self):
        return [d["name"] for d in self.s.conf["tv_group"]]

    def test_a_tv_that_is_not_on_the_list_keeps_its_tick(self):
        self.s.devices = [dict(A), dict(C)]
        self.g.tick(C, True)
        self.assertEqual(self.names(), ["A", "B", "C"])
        self.g.tick(C, False)
        self.assertEqual((self.names(), self.g.status(), [d["name"] for d in self.g.absent()]), (["A", "B"], None, ["B"]))

    def test_it_comes_back_at_another_address_without_old_commands(self):
        self.s.devices = [dict(A)]
        self.g.run("off")
        self.s.devices.append(dict(B, ip="192.0.2.77"))
        self.assertEqual([d["ip"] for d in self.g.tvs()], ["192.0.2.1", "192.0.2.77"])
        self.assertEqual(self.running(), {"A": "off"})
        self.g.tick(dict(B, ip="192.0.2.77"), True)            # ticked once more: one line of it
        self.assertEqual(self.names(), ["A", "B"])
        self.assertEqual(G.Group(self.s).tvs()[1]["ip"], "192.0.2.77")        # after a restart too

    def test_two_of_one_name(self):
        self.s.devices = [dict(A), tv(8, "A", uuid="other")]
        self.g.tick(self.s.devices[1], True)
        self.g.tick(self.s.devices[1], False)
        self.assertEqual([d["uuid"] for d in self.s.conf["tv_group"]], ["id-A", "id-B"])

    def test_the_window_lets_it_be_taken_out(self):
        F.T = F.Theme(T.APP, {})
        self.s = s = NSState(self.s)
        g = s._tv_group = G.Group(s)
        s.devices = [dict(A)]
        w = G.GroupWindow(s)
        self.addCleanup(w.deleteLater)
        rows = [w.rows.itemAt(i).widget() for i in range(w.rows.count())]
        box = next(r for r in rows if isinstance(r, G.SF.WrapCheck) and "B" in (r.accessibleName() or r.text()))
        self.assertTrue(box.isChecked())
        box.click()
        self.assertEqual([d["name"] for d in s.conf["tv_group"]], ["A"])
        self.assertEqual(g.absent(), [])


def NSState(old):
    s = _State()
    s.devices, s.conf, s.ip, s.tva, s.sv = old.devices, old.conf, old.ip, old.tva, old.sv
    return s


class _State(QObject):
    changed = T.A.pyqtSignal()


class Slider(Case):
    """The chosen TV is a box, and the TV behind it is what is heard."""
    def setUp(self):
        super().setUp()
        self.s.ip, self.t = A["ip"], self.s.tva
        self.g = self.group("A")
        self.g.tick(B, False)

    def test_a_refused_key_is_not_done(self):
        self.t.ok = False
        for cmd in ("mute", "up"):
            self.assertTrue(self.g.run(cmd))
            self.assertEqual(self.said(A["ip"]), ("failed", "refused", ""))
            self.assertEqual(self.g.word(A["ip"]), "Не получилось")
        self.assertEqual(self.threads, [])                     # nor is another sound changed instead

    def test_sent_then_done(self):
        self.g.run("up")
        self.assertEqual((self.said(A["ip"])[1], self.g.word(A["ip"])), ("sent", "Отправлено"))
        self.t.show()
        self.assertEqual((self.said(A["ip"])[1], self.g.word(A["ip"])), ("confirmed", "Готово"))

    def test_an_error_that_comes_later(self):
        self.g.run("up")
        self.t.end(False)
        self.assertEqual(self.said(A["ip"])[:2], ("failed", "refused"))
        self.t.end(None)
        self.g.run("mute")
        self.t.sent(False)                                     # the key never went out
        self.assertEqual((self.said(A["ip"])[:2], self.g._hush), (("failed", "refused"), None))

    def test_the_end_of_an_older_one_says_nothing_of_the_newer(self):
        self.g.run("up")
        first = self.t.done
        self.g.run("up")
        first(False)
        self.assertEqual(self.said(A["ip"])[1], "sent")
        self.g.run("up")
        self.assertEqual(self.t.set, [45, 50, 55])

    def test_a_tv_whose_level_is_not_known_is_asked_first(self):
        self.t.on, self.t.of = False, {"ip": "192.0.2.60"}
        self.g.run("up")
        self.g.run("up")
        self.assertEqual((self.t.by, self.t.set, self.threads), ([5, 10], [], []))
        self.t.end(False)
        self.assertEqual(self.said(A["ip"])[0], "failed")      # and the box is not turned up instead
        self.g.run("mute")
        self.assertEqual((self.said(A["ip"])[0], self.t.keys), ("cant", []))

    def test_clicks_add_up_before_the_tv_answers(self):
        for cmds, want in ((("up", "up", "up"), [45, 50, 55]), (("up", "up", "down"), [45, 50, 45])):
            self.t.set.clear()
            for c in cmds:
                self.g.run(c)
            self.assertEqual(self.t.set, want)
            self.t.show()
            self.t.level = 40
        self.g.run("set", 98)
        self.g.run("up")
        self.g.run("up")
        self.g.run("down")
        self.assertEqual(self.t.set[-4:], [98, 100, 100, 95])

    def test_the_sum_starts_over(self):
        self.g.run("up")
        self.t.show()
        self.t.level = 20                                      # by the TV's own remote
        self.g.run("up")
        self.assertEqual(self.t.set[-1], 25)
        self.t.of = {"ip": "192.0.2.60"}                       # another TV behind the box
        self.g.run("up")
        self.assertEqual(self.t.set[-1], 25)
        self.t.ok = False
        self.g.run("up")
        self.t.ok = True
        self.g.run("up")
        self.assertEqual(self.t.set[-1], 25)

    def test_mute_is_not_toggled_blindly(self):
        self.g.run("mute")
        self.g.run("mute")
        self.assertEqual(self.t.keys, [164])
        self.g.run("unmute")                                   # waits until the TV shows the first
        self.assertEqual(self.t.keys, [164])
        self.t.muted = True
        self.g._watch()
        self.assertEqual(self.t.keys, [164, 164])
        self.t.muted = False
        self.g._watch()
        self.assertEqual(self.said(A["ip"])[1], "confirmed")

    def test_a_tv_that_never_shows_its_mute_is_not_toggled_again(self):
        self.g.run("mute")
        self.g._hush["until"] = 0
        self.g._watch()
        self.assertEqual(self.said(A["ip"])[1], "sent")
        self.g.run("mute")
        self.assertEqual((self.t.keys, self.said(A["ip"])[0]), ([164], "cant"))
        self.g._unsure, self.t.muted = None, None              # one that doesn't say at all
        self.g.run("unmute")
        self.assertEqual((self.t.keys, self.said(A["ip"])[0]), ([164], "cant"))

    def test_the_box_and_its_tv_are_one_sound(self):
        self.s.devices.append(dict(SAM))
        self.g.tick(SAM, True)
        self.t.of = dict(SAM)
        self.g.run("up")
        self.assertEqual((self.t.set, self.threads), ([45], []))
        self.t.show()
        self.assertEqual([self.said(ip)[1] for ip in (A["ip"], SAM["ip"])], ["confirmed", "confirmed"])
        self.t.takes = self.t.active = lambda: False           # not known as the box's any more: the TV itself, once
        self.g.run("up")
        self.assertEqual(self.running(), {"Samsung": "up"})
        self.answer(SAM["ip"])
        self.assertEqual([self.said(ip)[0] for ip in (A["ip"], SAM["ip"])], ["ok", "ok"])
        self.g.run("pause")                                    # not a matter of sound: both
        self.assertEqual(self.running(), {"A": "pause", "Samsung": "pause"})

    def test_a_box_that_waited_while_its_tv_went_silent(self):
        self.s.devices.append(dict(SAM))
        self.g.tick(SAM, True)
        self.t.of = dict(SAM)
        self.g.run("pause")
        self.g.run("up")
        self.answer(SAM["ip"])
        self.t.takes = self.t.active = lambda: False
        self.answer(A["ip"])
        self.assertEqual((self.running(), self.t.set), ({"Samsung": "up"}, []))


if __name__ == "__main__":
    unittest.main()
