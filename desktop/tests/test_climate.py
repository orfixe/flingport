# SPDX-License-Identifier: MIT
"""Room temperature and the thermostat (fling_climate) against a fake Home Assistant. No real
thermostat and no real Home Assistant was used.
Run: python -m unittest discover -s desktop/tests"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import fling_climate as C  # noqa: E402
import fling_keys as KV  # noqa: E402
from fake_ha import TOKEN, FakeHA, MemorySecrets, ecobee, sensor  # noqa: E402

HALL = "climate.demo_hallway"
HALL_ID = C.source_id(HALL)


class AddressTest(unittest.TestCase):
    def test_clean(self):
        for text, want in (
                ("homeassistant.local:8123", "http://homeassistant.local:8123"),
                (" http://homeassistant.local:8123/lovelace/0?x=1 ", "http://homeassistant.local:8123"),
                ("HTTP://HA:8123", "http://ha:8123"),
                ("10.0.0.5:8123", "http://10.0.0.5:8123"),
                ("ha.example.com", "https://ha.example.com"),
                ("https://192.0.2.10:8123", "https://192.0.2.10:8123"),
                ("http://[fd00::5]:8123/", "http://[fd00::5]:8123"),
                ("http://100.64.0.9", "http://100.64.0.9")):
            self.assertEqual(C.clean_url(text), want)

    def test_refused(self):
        for text in ("", "  ", "ftp://ha.local", "http://", "http://user:pw@ha.local", "http://ha.local:99999",
                     "http://ha .local", "http://ha.local\\@example.com", "file:///etc/passwd"):
            with self.assertRaises(C.ClimateError) as e:
                C.clean_url(text)
            self.assertEqual(e.exception.code, "address", text)
        for text in ("http://ha.example.com", "http://192.0.2.10:8123", "http://203.0.113.9",
                     "http://[2001:db8::1]", "http://10.0.0.5.example.com"):
            with self.assertRaises(C.ClimateError) as e:
                C.clean_url(text)
            self.assertEqual(e.exception.code, "insecure", text)

    def test_addresses_to_try(self):
        for typed, want in (
                ("homeassistant.local", ["http://homeassistant.local:8123", "http://homeassistant.local"]),
                ("192.0.2.10", ["https://192.0.2.10", "https://192.0.2.10:8123"]),        # not a home address
                ("10.0.0.5", ["http://10.0.0.5:8123", "http://10.0.0.5"]),
                ("10.0.0.5:80", ["http://10.0.0.5:80"]), ("homeassistant.local:8123/lovelace", ["http://homeassistant.local:8123"]),
                ("http://10.0.0.5", ["http://10.0.0.5", "http://10.0.0.5:8123"]),
                ("ha.example.com", ["https://ha.example.com", "https://ha.example.com:8123"]),
                ("[fd00::5]", ["http://[fd00::5]:8123", "http://[fd00::5]"])):
            self.assertEqual(C.addresses(typed), want, typed)
        for url, own in (("http://localhost:8123", True), ("http://127.0.0.2", True), ("http://[::1]:8123", True),
                         ("http://10.0.0.5:8123", False), ("http://homeassistant.local", False)):
            self.assertIs(C.is_this_computer(url), own, url)

    def test_token(self):
        self.assertEqual(C.clean_token(f"  {TOKEN}\n"), TOKEN)
        for bad in ("", "short", "two words here", "line\r\nX-Evil: 1", None):
            with self.assertRaises(C.ClimateError):
                C.clean_token(bad)

    def test_home_name_with_an_outside_address(self):
        """A .local name that resolves outside is not sent the token over plain http."""
        ha = C.HomeAssistant("http://ha.local:8123", TOKEN)
        answer = [(2, 1, 6, "", ("203.0.113.9", 8123))]
        with mock.patch.object(C.socket, "getaddrinfo", return_value=answer), \
                mock.patch.object(C.socket, "create_connection") as connect:
            with self.assertRaises(C.ClimateError) as e:
                ha.unit()
        self.assertEqual(e.exception.code, "insecure")
        connect.assert_not_called()

    def test_home_name_with_both_addresses(self):
        """A public IPv6 address beside the home one: only the home one is used, not neither."""
        c = C._HomeConnection("ha.local", 8123)
        answer = [(23, 1, 6, "", ("2001:db8::9", 8123, 0, 0)), (2, 1, 6, "", ("192.168.77.5", 8123))]
        with mock.patch.object(C.socket, "getaddrinfo", return_value=answer), \
                mock.patch.object(C.socket, "create_connection") as connect:
            c.connect()
        self.assertEqual([a.args[0] for a in connect.call_args_list], [("192.168.77.5", 8123)])


class StateTest(unittest.TestCase):
    def test_ecobee(self):
        s = C.thermostat(ecobee(), "C", 1000)
        self.assertEqual(s, {
            "id": HALL_ID, "kind": "thermostat", "name": "Demo hallway", "current": 21.8, "target": 22.2, "low": None, "high": None,
            "min": 7.2, "max": 33.3, "step": 0.5, "unit": "C", "humidity": 34.0, "mode": "heat",
            "modes": ["off", "heat", "cool", "heat_cool"], "canSet": True, "readAt": 1000, "error": None})
        self.assertNotIn("demo_hallway", s["id"])

    def test_range(self):
        s = C.thermostat(ecobee(mode="heat_cool", temperature=None, target_temp_low=20, target_temp_high=24.5), "C", 1)
        self.assertEqual((s["target"], s["low"], s["high"]), (None, 20.0, 24.5))
        # "auto" on a thermostat with one target stays a single target
        s = C.thermostat(ecobee(mode="auto", supported_features=1), "C", 1)
        self.assertEqual((s["target"], s["low"], s["high"]), (22.2, None, None))

    def test_unavailable_and_odd(self):
        for st in ("unavailable", "unknown", None):
            s = C.thermostat(ecobee(mode=st), "C", 1)
            self.assertEqual((s["error"], s["current"], s["canSet"], s["readAt"]), ("unavailable", None, False, None))
        s = C.thermostat({"entity_id": HALL, "state": "heat", "attributes": None}, "F", 1)
        self.assertEqual((s["min"], s["max"], s["step"], s["unit"], s["canSet"]), (45.0, 95.0, 1.0, "F", False))
        s = C.thermostat(ecobee(current_temperature="nan", current_humidity=True, min_temp=40, max_temp=10), "C", 1)
        self.assertEqual((s["current"], s["humidity"], s["min"], s["max"]), (None, None, 7.0, 35.0))

    def test_steps(self):
        self.assertEqual([C.step_of(*a) for a in ((None, "C"), (None, "F"), (0.1, "C"), (0.5, "F"), (1, "C"),
                                                  (2, "F"), (0, "C"), ("x", "C"))],
                         [0.5, 1.0, 0.5, 1.0, 1.0, 2.0, 0.5, 0.5])

    def test_clamp(self):
        self.assertEqual([C.clamp(*a) for a in ((21.3, 7, 35, .5), (21.25, 7, 35, .5), (99, 7.2, 33.3, .5),
                                                (-5, 7.2, 33.3, .5), (70.4, 45, 92, 1))],
                         [21.5, 21.5, 33.3, 7.2, 70.0])

    def test_sensor(self):
        self.assertEqual(C.sensor_value(sensor("sensor.a", "temperature", "68.0", "°F"), "C", "temperature"), 20.0)
        self.assertEqual(C.sensor_value(sensor("sensor.a", "temperature", "293.15", "K"), "F", "temperature"), 68.0)
        self.assertEqual(C.sensor_value(sensor("sensor.a", "humidity", "41", "%"), "C", "humidity"), 41.0)
        self.assertIsNone(C.sensor_value(sensor("sensor.a", "humidity", "unavailable", "%"), "C", "humidity"))

    def test_changes(self):
        heat = C.thermostat(ecobee(), "C", 1)
        both = C.thermostat(ecobee(mode="heat_cool", temperature=None, target_temp_low=20, target_temp_high=24), "C", 1)
        self.assertEqual(C.check_change(heat, {"target": 100}), {"target": 33.3})
        self.assertEqual(C.check_change(both, {"low": 19.9, "high": 25}), {"low": 20.0, "high": 25.0})
        self.assertEqual(C.check_change(heat, {"mode": "off"}), {"mode": "off"})
        for src, bad in ((heat, {"low": 20, "high": 22}), (both, {"target": 21}), (both, {"low": 25, "high": 21}),
                         (both, {"low": 20}), (heat, {"target": "21"}), (heat, {"target": True}),
                         (heat, {"target": float("nan")}), (heat, {"target": 21, "mode": "off"}),
                         (heat, {"mode": "dry"}), (heat, {"mode": None}), (heat, {}), (heat, None), (heat, [1])):
            with self.assertRaises(C.ClimateError) as e:
                C.check_change(src, bad)
            self.assertEqual(e.exception.code, "invalid", bad)


class ServerCase(unittest.TestCase):
    states = (ecobee(),)
    unit = "°C"

    def setUp(self):
        self.ha = FakeHA(self.states, self.unit)
        self.addCleanup(self.ha.close)
        self.conf, self.saves = {}, 0
        self.settings = C.ClimateSettings(self.conf, self._saved, MemorySecrets())
        self.events = []
        self.hub = C.ClimateHub(self.settings, lambda: self.events.append(1))
        self.addCleanup(self.hub.closed)

    def _saved(self, conf):
        self.saves += 1

    def setup_hub(self, *entities, token=TOKEN, **sensors):
        self.settings.store(self.ha.url, token, [{"entity": e, "name": "Saved name"} for e in entities], **sensors)
        self.hub.reload()

    def open(self):
        self.hub.opened()
        return self.hub.get(True)

    def wait(self, what, timeout=5.0):
        end = time.monotonic() + timeout
        while not what():
            self.assertLess(time.monotonic(), end, "timed out")
            time.sleep(0.01)

    def error(self, code, fn, *a):
        with self.assertRaises(C.ClimateError) as e:
            fn(*a)
        self.assertEqual(e.exception.code, code)


class ClientTest(ServerCase):
    def client(self, token=TOKEN, **kw):
        return C.HomeAssistant(self.ha.url, token, [{"entity": HALL, "name": ""}], **kw)

    def test_statuses(self):
        for status, get, post in ((401, "auth", "auth"), (403, "blocked", "blocked"), (429, "busy", "busy"),
                                  (404, "missing", "refused"), (400, "not_ha", "refused"),
                                  (500, "starting", "refused"), (502, "starting", "starting"), (503, "starting", "starting")):
            self.ha.status = status
            self.error(get, self.client()._state, HALL)
            self.error(post, self.client().send, HALL_ID, {"target": 21.0})

    def test_wrong_token(self):
        self.error("auth", self.client("another-token-1234").choices)

    def test_redirect_is_not_followed(self):
        other = FakeHA(self.states)
        self.addCleanup(other.close)
        for status in (301, 302, 307, 308):
            self.ha.status, self.ha.location = status, other.url + "/api/config"
            self.error("redirect", self.client().unit)
        self.assertEqual(other.log, [])                  # the token went nowhere else

    def test_timeout(self):
        self.ha.delay = 1.0
        t = time.monotonic()
        self.error("unreachable", self.client(timeout=0.3).unit)
        self.assertLess(time.monotonic() - t, 0.9)

    def test_nobody_there(self):
        self.ha.close()
        self.error("unreachable", self.client(timeout=1).unit)

    def test_not_home_assistant(self):
        for raw in (b"<html>router</html>", b"", b"[]", b"{}", b"\xff\xfe", b"[" * 100000):
            self.ha.raw = raw
            self.error("not_ha", self.client().choices)
        self.ha.raw = b" " * (C.ONE_STATE + 10)
        self.error("not_ha", self.client().unit)

    def test_https_address_of_a_plain_server(self):
        c = C.HomeAssistant(self.ha.url.replace("http:", "https:"), TOKEN)
        self.error("tls", c.unit)
        self.assertEqual(self.ha.auth, [])

    def test_no_proxy(self):
        with mock.patch.dict(os.environ, {"http_proxy": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9"}):
            self.assertEqual(self.client().unit(), "C")

    def test_choices(self):
        for s in (sensor("sensor.demo_t", "temperature", "20", "°C", "Shelf"), ecobee("climate.demo_attic", "Attic"),
                  sensor("sensor.demo_h", "humidity", "40", "%"), sensor("sensor.demo_w", "power", "5", "W"),
                  {"entity_id": "light.demo", "state": "on", "attributes": {}}, {"entity_id": "climate.Bad/../x"}):
            self.ha.states[s["entity_id"]] = s
        c = self.client().choices()
        self.assertEqual([t["name"] for t in c["thermostats"]], ["Attic", "Demo hallway"])
        self.assertEqual(c["temperature"], [{"entity": "sensor.demo_t", "name": "Shelf", "now": (20.0, "°C")}])
        self.assertEqual(c["humidity"][0]["now"], (40.0, "%"))
        self.assertEqual([t["now"] for t in c["thermostats"]], [(21.8, "°C")] * 2)
        self.ha.lose("sensor.demo_t")
        self.ha.states[HALL] = ecobee(current_temperature=...)
        c = self.client().choices()
        self.assertIsNone(c["temperature"][0]["now"])
        self.assertEqual([t["now"] for t in c["thermostats"]], [(21.8, "°C"), None])
        self.assertEqual([h["entity"] for h in c["humidity"]], ["sensor.demo_h"])

    def test_token_is_not_shown(self):
        c = self.client()
        self.assertNotIn(TOKEN, repr(c) + str(c))
        for e in C.CODES:
            self.assertNotIn(TOKEN, repr(C.ClimateError(e)))


class SettingsTest(ServerCase):
    def test_round_trip(self):
        self.assertIsNone(self.settings.login())
        self.assertIsNone(self.settings.client())
        self.setup_hub(HALL, temperature="sensor.demo_t")
        self.assertEqual(self.settings.login(), (self.ha.url, TOKEN))
        self.assertEqual(self.settings.chosen()["temperature"], "sensor.demo_t")
        self.assertNotIn(self.ha.url, json.dumps(self.conf["climate"]))
        self.settings.forget()
        self.assertEqual(self.conf, {})

    def test_report_hides_it(self):
        import fling_report
        self.setup_hub(HALL)
        text = json.dumps(fling_report._clean_obj(self.conf))
        self.assertNotIn(TOKEN, text)
        self.assertNotIn(self.ha.url, text)

    def test_bad_conf(self):
        empty = {"thermostats": [], "temperature": "", "humidity": ""}
        for bad in (None, 5, [], {"thermostats": 3, "temperature": 1, "humidity": "light.x"},
                    {"thermostats": [1, {}, {"entity": "climate.x/../../y"}]}):
            self.assertEqual(C.climate_conf({"climate": bad}), empty)

    def test_unreadable_secret(self):
        class Locked:
            def get(self, name):
                raise OSError("demo")
        self.conf["climate"] = {"thermostats": [{"entity": HALL, "name": "Hall"}]}
        hub = C.ClimateHub(C.ClimateSettings(self.conf, self._saved, Locked()))
        got = hub.get(True)
        self.assertTrue(got["configured"])
        self.assertEqual([(s["name"], s["error"]) for s in got["sources"]], [("Hall", "locked")])
        self.error("locked", hub.set, HALL_ID, {"target": 20})


class TokenFileTest(unittest.TestCase):
    """The token in DATA/keys, with the vault's protection (fling_keys.Secrets)."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = os.path.join(folder.name, "keys")
        self.path = os.path.join(self.folder, "climate_token.json")
        self.conf = {}
        self.settings = C.ClimateSettings(self.conf, lambda c: None, KV.Secrets(self.folder))

    def store(self, token=TOKEN):
        self.settings.store("http://ha.local:8123", token, [{"entity": HALL, "name": "Hall"}])

    def raw(self):
        with open(self.path, "rb") as f:
            return f.read()

    def test_round_trip(self):
        self.assertIsNone(self.settings.login())
        self.store()
        self.assertEqual(self.settings.login(), ("http://ha.local:8123", TOKEN))
        head = json.loads(self.raw())
        self.assertEqual(head["protect"], "dpapi" if KV.IS_WIN else "none")
        if KV.IS_WIN:
            self.assertNotIn(TOKEN.encode(), KV.KF.unb64(head["data"]))
        else:
            self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)
        self.assertNotIn(TOKEN, json.dumps(self.conf))
        self.settings.forget()
        self.settings.forget()
        self.assertFalse(os.path.exists(self.path))
        self.assertIsNone(self.settings.login())

    def test_does_not_open(self):
        self.store()
        good = self.raw()
        head = json.loads(good)
        for bad in (b"", b"[]", b"{}", good[:40], json.dumps({**head, "protect": "other"}).encode(),
                    json.dumps({**head, "data": "!"}).encode()):
            with open(self.path, "wb") as f:
                f.write(bad)
            with self.assertRaises(C.ClimateError) as e:
                self.settings.login()
            self.assertEqual(e.exception.code, "locked", bad)
        self.store("demo.another-token")                     # a new token takes its place
        self.assertEqual(self.settings.login()[1], "demo.another-token")

    def test_not_in_an_export(self):
        self.store()
        with mock.patch.object(KV, "VAULT", KV.Vault(self.folder)), \
                mock.patch.object(KV, "ADB", KV.AdbKeys(os.path.join(self.folder, "adb"), os.path.join(self.folder, "no"))):
            content = KV.KF.unseal(KV.export_file("demo passphrase"), "demo passphrase")
        self.assertEqual(sorted(content), ["adb", "tvs"])
        self.assertNotIn(TOKEN, json.dumps(content))


class HubTest(ServerCase):
    def test_not_set_up(self):
        self.assertEqual(self.open(), {"configured": False, "sources": []})
        self.error("missing", self.hub.set, HALL_ID, {"target": 20})

    def test_read(self):
        self.setup_hub(HALL)
        got = self.open()
        self.assertTrue(got["configured"])
        s = got["sources"][0]
        self.assertEqual((s["current"], s["target"], s["humidity"], s["canSet"], s["error"]), (21.8, 22.2, 34.0, True, None))
        self.assertLess(abs(s["readAt"] - time.time() * 1000), 5000)
        self.assertFalse(self.hub.get()["sources"][0]["canSet"])     # a widget without climate.set
        self.assertNotIn("demo_hallway", json.dumps(got))

    def test_nothing_is_read_while_closed(self):
        self.setup_hub(HALL)
        self.assertIsNone(self.hub.get()["sources"][0]["current"])
        self.assertEqual(self.hub.get()["sources"][0]["name"], "Saved name")
        self.assertEqual(self.ha.log, [])
        self.open()
        self.hub.closed()
        n = len(self.ha.log)
        with mock.patch.object(C, "REFRESH", 0.0):
            self.hub.get()
        self.assertEqual(len(self.ha.log), n)

    def test_get_does_not_flood(self):
        self.setup_hub(HALL)
        self.open()
        n = len(self.ha.log)
        for _ in range(50):
            self.hub.get()
        self.assertEqual(len(self.ha.log), n)

    def test_polls_while_open(self):
        self.setup_hub(HALL)
        with mock.patch.object(C, "REFRESH", 0.05), mock.patch.object(C, "RETRY", 0.01):
            self.hub.opened()
            self.hub.opened()                            # twice is still one poller
            self.wait(lambda: len(self.events) >= 4)
            self.hub.closed()
            time.sleep(0.2)
            n = len(self.ha.log)
            time.sleep(0.2)
            self.assertEqual(len(self.ha.log), n)

    def test_wrong_token_stops_the_polling(self):
        self.setup_hub(HALL, token="another-token-1234")
        self.assertEqual(self.open()["sources"][0]["error"], "auth")
        n = len(self.ha.log)
        with mock.patch.object(C, "RETRY", 0.0), mock.patch.object(C, "REFRESH", 0.0):
            self.hub.get()
            self.error("auth", self.hub.set, HALL_ID, {"target": 20})
        self.assertEqual(len(self.ha.log), n)            # every try counts towards Home Assistant's ban
        self.setup_hub(HALL)
        self.assertIsNone(self.hub.get()["sources"][0]["error"])

    def test_stale_then_back(self):
        self.setup_hub(HALL)
        first = self.open()["sources"][0]
        self.ha.status = 502
        with mock.patch.object(C, "REFRESH", 0.0), mock.patch.object(C, "RETRY", 0.0):
            s = self.hub.get(True)["sources"][0]
            self.assertEqual((s["error"], s["current"], s["readAt"], s["canSet"]),
                             ("starting", 21.8, first["readAt"], False))
            self.ha.status = None
            self.ha.states[HALL] = ecobee(mode="unavailable")
            s = self.hub.get(True)["sources"][0]
            self.assertEqual((s["error"], s["current"], s["readAt"]), ("unavailable", 21.8, first["readAt"]))
            self.error("unavailable", self.hub.set, HALL_ID, {"target": 20})
            self.ha.states[HALL] = ecobee(current_temperature=19)
            s = self.hub.get(True)["sources"][0]
            self.assertEqual((s["error"], s["current"], s["canSet"]), (None, 19.0, True))

    def test_a_target_stays_with_its_mode(self):
        self.setup_hub(HALL)
        self.open()
        h = self.hub
        src = h._find(HALL_ID)
        h._expect[HALL_ID] = (h._clock() + C.EXPECT, {"target": 19.0}, src["mode"])     # sent, not reported yet
        self.assertEqual(h.snapshot()["sources"][0]["target"], 19.0)
        other = next(m for m in ("cool", "heat") if m != src["mode"])
        h._sources = [dict(src, mode=other, target=26.0)]
        self.assertEqual(h.snapshot()["sources"][0]["target"], 26.0)

    def test_a_late_reading_does_not_undo_a_refusal(self):
        self.setup_hub(HALL)
        self.open()
        h, read = self.hub, self.hub._client.read

        def late(now):
            got = read(now)
            h._fail(h._gen, "auth")                      # a change was refused while this one was on its way
            return got
        with mock.patch.object(h._client, "read", late):
            h._refresh(0.0)
        self.assertEqual(h.snapshot()["sources"][0]["error"], "auth")

    def test_the_answer_to_a_change_is_lost(self):
        self.setup_hub(HALL)
        self.open()
        h, send = self.hub, self.hub._client.send

        def lost(sid, want):
            send(sid, want)
            raise C.ClimateError("unreachable")
        with mock.patch.object(h._client, "send", lost):
            self.error("unreachable", h.set, HALL_ID, {"target": 20})
        self.wait(lambda: h.snapshot()["sources"][0]["target"] == 20.0)      # at once, not a minute later

    def test_restart_of_home_assistant(self):
        """What the real one (2026.12.3 in Docker) answers one after another while it restarts."""
        self.setup_hub(HALL)
        self.open()
        seen = []
        with mock.patch.object(C, "REFRESH", 0.0), mock.patch.object(C, "RETRY", 0.0):
            for hang_up, state in ((True, "RUNNING"), (False, "NOT_RUNNING"), (False, "STARTING"), (False, "RUNNING")):
                self.ha.hang_up, self.ha.state = hang_up, state
                s = self.hub.get(True)["sources"][0]
                seen.append((s["error"], s["current"]))
                if state != "RUNNING":                   # the settings form doesn't say "nothing found"
                    self.error("starting", C.HomeAssistant(self.ha.url, TOKEN).choices)
        self.assertEqual(seen, [("unreachable", 21.8), ("starting", 21.8), ("starting", 21.8), (None, 21.8)])

    def test_missing_entity(self):
        self.setup_hub(HALL, "climate.demo_gone")
        got = self.open()["sources"]
        self.assertEqual([(s["name"], s["error"]) for s in got], [("Demo hallway", None), ("Saved name", "missing")])

    def test_sensor_on_the_only_thermostat(self):
        self.ha.states["sensor.demo_t"] = sensor("sensor.demo_t", "temperature", "68", "°F")
        self.setup_hub(HALL, temperature="sensor.demo_t")
        got = self.open()["sources"]
        self.assertEqual([(s["current"], s["humidity"], s["target"]) for s in got], [(20.0, 34.0, 22.2)])
        self.ha.states["sensor.demo_t"]["state"] = "unavailable"     # back to the thermostat's own value
        with mock.patch.object(C, "REFRESH", 0.0):
            self.assertEqual(self.hub.get()["sources"][0]["current"], 21.8)

    def test_sensor_alone(self):
        self.ha.states["sensor.demo_t"] = sensor("sensor.demo_t", "temperature", "19.5", "°C")
        self.ha.states["sensor.demo_h"] = sensor("sensor.demo_h", "humidity", "41", "%")
        self.setup_hub(temperature="sensor.demo_t", humidity="sensor.demo_h")
        s, = self.open()["sources"]
        self.assertEqual((s["name"], s["current"], s["humidity"], s["target"], s["canSet"]),
                         ("Demo shelf", 19.5, 41.0, None, False))
        self.error("invalid", self.hub.set, s["id"], {"target": 20})

    def test_a_silent_sensor_is_a_sensor(self):
        self.ha.states["sensor.demo_t"] = sensor("sensor.demo_t", "temperature", "19.5", "℃")
        self.ha.states["sensor.demo_h"] = sensor("sensor.demo_h", "humidity", "41", "%")
        self.setup_hub(temperature="sensor.demo_t", humidity="sensor.demo_h")
        s, = self.open()["sources"]
        self.assertEqual((s["kind"], s["current"], s["error"]), ("sensor", 19.5, None))
        first = s["readAt"]
        with mock.patch.object(C, "REFRESH", 0.0), mock.patch.object(C, "RETRY", 0.0):
            self.ha.lose("sensor.demo_h")                        # no humidity: the temperature goes on
            self.ha.states["sensor.demo_t"]["state"] = "20.5"
            s, = self.hub.get()["sources"]
            self.assertEqual((s["current"], s["humidity"], s["error"]), (20.5, None, None))
            self.ha.lose("sensor.demo_t")
            s, = self.hub.get()["sources"]
            self.assertEqual((s["kind"], s["current"], s["error"]), ("sensor", 20.5, "unavailable"))
            self.assertGreaterEqual(s["readAt"], first)
            self.ha.codes["/api/states/sensor.demo_t"] = 404
            self.assertEqual(self.hub.get()["sources"][0]["error"], "missing")

    def test_humidity_alone_that_is_silent(self):
        self.ha.states["sensor.demo_h"] = sensor("sensor.demo_h", "humidity", "unknown", "%")
        self.setup_hub(humidity="sensor.demo_h")
        s, = self.open()["sources"]
        self.assertEqual((s["kind"], s["error"]), ("sensor", "unavailable"))

    def test_one_path_that_fails(self):
        """The thermostat answers, its separate sensor's address gives 500: Home Assistant is in trouble."""
        self.ha.states["sensor.demo_t"] = sensor("sensor.demo_t", "temperature", "20", "°C")
        self.ha.codes["/api/states/sensor.demo_t"] = 500
        self.setup_hub(HALL, temperature="sensor.demo_t")
        self.assertEqual(self.open()["sources"][0]["error"], "starting")

    def test_thermostats_of_other_makes(self):
        self.ha.states[HALL] = ecobee(mode="auto", current_temperature=..., target_temp_step=0.1)
        self.setup_hub(HALL)
        s, = self.open()["sources"]
        self.assertEqual((s["kind"], s["mode"], s["current"], s["target"], s["low"], s["step"], s["canSet"]),
                         ("thermostat", "auto", None, 22.2, None, 0.5, True))
        self.ha.states[HALL] = ecobee(mode="auto", target_temp_step=1, target_temp_low=19.0, target_temp_high=24.0)
        with mock.patch.object(C, "REFRESH", 0.0):
            s, = self.hub.get(True)["sources"]
            self.assertEqual((s["target"], s["low"], s["high"], s["step"]), (None, 19.0, 24.0, 1.0))
            self.ha.lose(HALL)
            s, = self.hub.get(True)["sources"]
            self.assertEqual((s["error"], s["low"], s["canSet"]), ("unavailable", 19.0, False))

    def test_fahrenheit_of_an_older_version(self):
        """No temperature_unit in the state: the unit is taken from /api/config."""
        old = ecobee(temperature=72, current_temperature=71, min_temp=45, max_temp=92, target_temp_step=0.5)
        del old["attributes"]["temperature_unit"]
        self.ha.states[HALL], self.ha.unit = old, "°F"
        self.setup_hub(HALL)
        s = self.open()["sources"][0]
        self.assertEqual((s["unit"], s["step"], s["target"]), ("F", 1.0, 72.0))
        self.assertEqual(self.hub.set(HALL_ID, {"target": 73.4})["target"], 73.0)
        self.assertEqual(self.ha.sent(), [("set_temperature", {"entity_id": HALL, "temperature": 73.0})])

    def test_set(self):
        self.setup_hub(HALL)
        self.open()
        self.assertEqual(self.hub.set(HALL_ID, {"target": 500})["target"], 33.3)
        with mock.patch.object(C, "SET_GAP", 0.0):
            s = self.hub.set(HALL_ID, {"mode": "off"})
        self.assertEqual((s["mode"], s["canSet"]), ("off", True))
        self.assertEqual(self.ha.sent(), [("set_temperature", {"entity_id": HALL, "temperature": 33.3}),
                                          ("set_hvac_mode", {"entity_id": HALL, "hvac_mode": "off"})])
        self.error("missing", self.hub.set, "c123", {"target": 20})

    def test_set_range(self):
        self.ha.states[HALL] = ecobee(mode="heat_cool", temperature=None, target_temp_low=20, target_temp_high=24)
        self.setup_hub(HALL)
        self.open()
        s = self.hub.set(HALL_ID, {"low": 1, "high": 25.1})
        self.assertEqual((s["low"], s["high"], s["target"]), (7.2, 25.0, None))
        self.assertEqual(self.ha.sent(), [("set_temperature", {"entity_id": HALL, "target_temp_low": 7.2,
                                                               "target_temp_high": 25.0})])

    def test_set_before_the_first_reading(self):
        self.setup_hub(HALL)
        self.assertEqual(self.hub.set(HALL_ID, {"target": 20})["target"], 20.0)

    def test_refused(self):
        self.setup_hub(HALL)
        self.open()
        for status in (400, 500):
            self.ha.service_status = status
            with mock.patch.object(C, "SET_GAP", 0.0):
                self.error("refused", self.hub.set, HALL_ID, {"target": 20})
        self.assertEqual(self.hub.snapshot()["sources"][0]["target"], 22.2)

    def test_slow_thermostat_keeps_the_new_target(self):
        self.setup_hub(HALL)
        self.open()
        self.ha.lag = True
        self.assertEqual(self.hub.set(HALL_ID, {"target": 20})["target"], 20.0)
        self.assertEqual(self.hub.get()["sources"][0]["target"], 20.0)
        self.hub._clock = lambda: time.monotonic() + C.EXPECT + 1
        self.assertEqual(self.hub.snapshot()["sources"][0]["target"], 22.2)

    def test_one_change_a_second_and_the_last_wins(self):
        self.setup_hub(HALL)
        self.open()
        done = []
        threads = []
        with mock.patch.object(C, "SET_GAP", 0.4):
            for v in (20, 20.5, 21, 21.5, 22, 23):
                t = threading.Thread(target=lambda v=v: done.append(self.hub.set(HALL_ID, {"target": v})))
                t.start()
                threads.append(t)
                time.sleep(0.03)
            for t in threads:
                t.join(5)
        self.assertEqual(len(done), 6)
        times = [t for t, m, _, _ in self.ha.log if m == "POST"]
        targets = [b["temperature"] for _, b in self.ha.sent()]
        self.assertEqual(targets, [20.0, 23.0])
        self.assertGreaterEqual(times[1] - times[0], 0.39)
        self.assertEqual(self.hub.snapshot()["sources"][0]["target"], 23.0)

    def test_settings_changed_while_waiting(self):
        self.setup_hub(HALL)
        self.open()
        self.hub.set(HALL_ID, {"target": 20})
        got = []

        def late():
            try:
                self.hub.set(HALL_ID, {"target": 25})
            except C.ClimateError as e:
                got.append(e.code)
        t = threading.Thread(target=late)
        t.start()
        time.sleep(0.1)
        self.settings.forget()
        self.hub.reload()
        t.join(3)
        self.assertEqual(got, ["missing"])
        self.assertEqual(len(self.ha.sent()), 1)

    def test_odd_answers_do_not_end_the_polling(self):
        self.setup_hub(HALL)
        self.ha.states[HALL] = {"entity_id": HALL, "state": {"a": 1}, "attributes": []}
        self.assertEqual(len(self.open()["sources"]), 1)


if __name__ == "__main__":
    unittest.main()
