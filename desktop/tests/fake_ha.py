# SPDX-License-Identifier: MIT
"""A fake Home Assistant for test_climate: /api/config, /api/states and the two climate services,
with the checks the real one makes (climate/services.py of 2026.12) and switches for its failures."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = "demo.token-for-tests_0123456789"


def ecobee(entity="climate.demo_hallway", name="Demo hallway", mode="heat", **attrs):
    """An ecobee as the HomeKit Device integration shows it (attributes of Home Assistant's own
    ecobee3 test snapshot). Others: target_temp_step=0.1, current_temperature=... (none at all), mode="auto"."""
    a = {"hvac_modes": ["off", "heat", "cool", "heat_cool", *(["auto"] if mode == "auto" else [])], "temperature_unit": "°C", "min_temp": 7.2,
         "max_temp": 33.3, "current_temperature": 21.8, "temperature": 22.2, "target_temp_high": None,
         "target_temp_low": None, "current_humidity": 34, "humidity": 36, "supported_features": 391,
         "friendly_name": name}
    a.update(attrs)
    a = {k: v for k, v in a.items() if v is not ...}        # `...`: a thermostat without this attribute
    return {"entity_id": entity, "state": mode, "attributes": a}


class MemorySecrets(dict):
    """fling_keys.Secrets without files."""
    set = dict.__setitem__

    def delete(self, name):
        self.pop(name, None)


def sensor(entity, kind, value, unit, name="Demo shelf"):
    return {"entity_id": entity, "state": value,
            "attributes": {"device_class": kind, "unit_of_measurement": unit, "friendly_name": name}}


class FakeHA:
    def __init__(self, states=(), unit="°C"):
        self.states = {s["entity_id"]: s for s in states}
        self.unit = unit
        self.log = []            # (time, method, path, body)
        self.auth = []           # every Authorization header that arrived
        self.status = None       # answer everything with this
        self.codes = {}          # {path: status}: only these paths fail
        self.delay = 0.0
        self.location = None     # with status 30x
        self.raw = None          # answer everything with these bytes
        self.lag = False         # services run, the state stays as it was (a slow thermostat)
        self.service_status = None
        self.state = "RUNNING"   # of Home Assistant itself; else its entities aren't there yet
        self.hang_up = False     # takes the request and closes, as Docker's port does during a restart
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _answer(self, status, obj, raw=None):
                data = raw if raw is not None else json.dumps(obj).encode()
                self.send_response(status)
                if outer.location:
                    self.send_header("Location", outer.location)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _do(self, method):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                outer.log.append((time.monotonic(), method, self.path, body))
                outer.auth.append(self.headers.get("Authorization"))
                if outer.hang_up:
                    self.close_connection = True
                    return
                if outer.delay:
                    time.sleep(outer.delay)
                try:
                    if outer.status or self.path in outer.codes:
                        return self._answer(outer.status or outer.codes[self.path], {})
                    if outer.raw is not None:
                        return self._answer(200, None, outer.raw)
                    if self.headers.get("Authorization") != "Bearer " + TOKEN:
                        return self._answer(401, None, b"401: Unauthorized")
                    self._answer(*outer.handle(method, self.path, body))
                except OSError:
                    pass                                  # the client gave up (the timeout test)

            def do_GET(self):
                self._do("GET")

            def do_POST(self):
                self._do("POST")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def lose(self, entity):
        """The device drops off while Home Assistant runs: the state goes, and most attributes with it."""
        s = self.states[entity]
        keep = {k: v for k, v in s["attributes"].items() if k in ("friendly_name", "supported_features", "hvac_modes",
                                                                  "min_temp", "max_temp", "device_class", "unit_of_measurement")}
        self.states[entity] = {**s, "state": "unavailable", "attributes": keep}

    def sent(self):
        """The bodies of the service calls."""
        return [(p.rsplit("/", 1)[1], b) for _, m, p, b in self.log if m == "POST"]

    def handle(self, method, path, body):
        if path == "/api/config":
            return 200, {"unit_system": {"temperature": self.unit}, "version": "2026.12.0", "state": self.state}
        if path == "/api/states":
            return 200, list(self.states.values())
        if path.startswith("/api/states/"):
            s = self.states.get(path[len("/api/states/"):]) if self.state == "RUNNING" else None
            return (200, s) if s else (404, {"message": "Entity not found."})
        if method == "POST" and path.startswith("/api/services/climate/"):
            return self.service(path.rsplit("/", 1)[1], body)
        return 404, {}

    def service(self, name, body):
        if self.service_status:
            return self.service_status, {"message": "demo"}
        s = self.states.get(body.get("entity_id"))
        if not s:
            return 200, []                                # Home Assistant only logs an unknown entity
        a = s["attributes"]
        if name == "set_hvac_mode":
            if body["hvac_mode"] not in a["hvac_modes"]:
                return 400, {"message": "not a valid mode"}
            new = {}
        else:
            new = {k: body[k] for k in ("temperature", "target_temp_low", "target_temp_high") if k in body}
            if any(not a["min_temp"] <= v <= a["max_temp"] for v in new.values()):
                return 400, {"message": "out of range"}
        if self.lag:
            return 200, []
        self.states[s["entity_id"]] = {**s, "state": body.get("hvac_mode", s["state"]), "attributes": {**a, **new}}
        return 200, [self.states[s["entity_id"]]]
