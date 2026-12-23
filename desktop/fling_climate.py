# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Room temperature and the thermostat, read and changed through Home Assistant's REST API.

ClimateHub is what the rest of FlingPort talks to (get, set, snapshot, opened, closed, reload).
It never hands out an address, a token or an entity id: a thermostat is an opaque id, an error is
one of the CODES. HomeAssistant is the only class that knows the network.

The API was checked against developers.home-assistant.io/docs/api/rest and the climate component
of Home Assistant 2026.12. Temperatures in a state are already in the unit of the user's Home
Assistant (`temperature_unit`, or `unit_system` of /api/config in versions without it), and
set_temperature takes the same unit. Nothing here has run against a real thermostat:
desktop/tests/test_climate.py uses a fake server.

No Qt in this file. The settings form is fling_climate_ui."""
from __future__ import annotations

import hashlib
import http.client
import ipaddress
import json
import math
import re
import socket
import ssl
import threading
import time
from urllib.parse import urlsplit

REFRESH = 60.0           # s between readings while the panel is open
RETRY = 5.0              # s before a failed reading may be tried again
SET_GAP = 1.0            # s between two changes sent to the thermostat
EXPECT = 20.0            # s a new target is shown while the thermostat still reports the old one
TIMEOUT = 6.0            # s for one request, all of it
ONE_STATE = 1 << 20      # bytes: the largest answer about one entity
ALL_STATES = 32 << 20    # bytes: the largest list of all entities

SECRET = "climate_token"   # its name in the secret store: {"url", "token"} as JSON

# what ClimateError.code and a source's "error" can be
CODES = ("address",       # not an address
         "insecure",      # plain http to an address outside the home network
         "unreachable",   # no answer in time
         "starting",      # it answers 5xx: Home Assistant (or the proxy before it) is starting or has failed
         "tls",           # https with a certificate the system doesn't trust
         "redirect",      # the address sends elsewhere; the token is not sent after it
         "not_ha",        # something answers, but not Home Assistant
         "auth",          # the token is wrong or revoked
         "blocked",       # Home Assistant banned this computer after failed logins
         "busy",          # too many requests
         "missing",       # no such entity any more
         "unavailable",   # Home Assistant lost the thermostat
         "refused",       # the change was not accepted
         "invalid",       # the change makes no sense for this thermostat
         "locked",        # the stored token can't be read
         "unsaved")       # the token can't be written or deleted (only the form sees this one)

_HALT = ("auth", "blocked")      # asking again only gets this computer banned
_ENTITY = re.compile(r"(climate|sensor)\.[a-z0-9_]{1,200}")
_TOKEN = re.compile(r"[A-Za-z0-9._~+/=-]{8,4096}")
_LOCAL_NAMES = (".local", ".lan", ".home", ".home.arpa", ".internal")
PORT = 8123                      # Home Assistant's own; people leave it out when they type the address
_TAILNET = ipaddress.ip_network("100.64.0.0/10")
_HOME_NETS = [ipaddress.ip_network(n) for n in
              ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16",
               "::1/128", "fc00::/7", "fe80::/10")] + [_TAILNET]


class ClimateError(Exception):
    """`code` is one of CODES. The text is the code too: never an address or a token."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# Address and token

def is_home_ip(text: str) -> bool:
    """A loopback, private, link-local or Tailscale address."""
    try:
        ip = ipaddress.ip_address(text.split("%")[0])
    except ValueError:
        return False
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return any(ip.version == n.version and ip in n for n in _HOME_NETS)


def is_home_name(host: str) -> bool:
    """A host that can only be meant for the home network. What a name resolves to is checked
    again when connecting."""
    host = host.lower().rstrip(".")
    try:
        ipaddress.ip_address(host.split("%")[0])
        return is_home_ip(host)
    except ValueError:
        return bool(host) and ("." not in host or host.endswith(_LOCAL_NAMES))


def clean_url(text: str) -> str:
    """What the user typed → "scheme://host[:port]". A page's path is dropped (people copy the
    address of a dashboard). Without a scheme: http at home, https elsewhere."""
    text = (text or "").strip()
    if not text or re.search(r"[\s\\\x00-\x1f]", text):
        raise ClimateError("address")
    bare = "://" not in text
    try:
        u = urlsplit("http://" + text if bare else text)
        host, port = (u.hostname or "").rstrip("."), u.port
    except ValueError:
        raise ClimateError("address") from None
    if u.scheme not in ("http", "https") or not host or u.username is not None or port == 0:
        raise ClimateError("address")
    if ":" not in host:
        try:
            host = host.encode("idna").decode("ascii").lower()
        except UnicodeError:
            raise ClimateError("address") from None
        if not re.fullmatch(r"[a-z0-9._-]+", host):
            raise ClimateError("address")
    home = is_home_name(host)
    scheme = ("http" if home else "https") if bare else u.scheme
    if scheme == "http" and not home:
        raise ClimateError("insecure")
    shown = f"[{host}]" if ":" in host else host
    return f"{scheme}://{shown}" + (f":{port}" if port else "")


def addresses(text: str) -> list[str]:
    """What the user typed → the addresses to try, the likeliest first. "homeassistant.local" without
    a port means :8123 far more often than :80; an address typed with a scheme is tried as typed first."""
    url = clean_url(text)
    if urlsplit(url).port is not None:
        return [url]
    typed = "://" in text
    more = f"{url}:{PORT}"
    return [url, more] if typed or url.startswith("https:") else [more, url]


def is_this_computer(url: str) -> bool:
    """An address of clean_url() that never leaves this computer: nobody on the network sees the token."""
    host = urlsplit(url).hostname or ""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return False


def clean_token(text: str) -> str:
    text = (text or "").strip()
    if not _TOKEN.fullmatch(text):
        raise ClimateError("auth")
    return text


# Numbers and states

def num(v):
    """A finite number (Home Assistant sends sensor values as text), else None."""
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        return None
    try:
        f = float(v)
    except ValueError:
        return None
    return round(f, 2) if math.isfinite(f) else None


def unit_of(text) -> str | None:
    return {"°C": "C", "C": "C", "℃": "C", "°F": "F", "F": "F", "℉": "F"}.get(text) if isinstance(text, str) else None


def convert(v, src: str, dst: str):
    if v is None or src == dst:
        return v
    return round(v * 9 / 5 + 32, 1) if dst == "F" else round((v - 32) * 5 / 9, 1)


def step_of(raw, unit: str) -> float:
    """The step of − / +. Home Assistant gives it in the thermostat's own unit, unconverted, and
    rounds °F to whole degrees by default: a smaller step would not move the target at all."""
    s = num(raw)
    least = 1.0 if unit == "F" else 0.5
    return max(s, least) if s and s > 0 else least


def clamp(v: float, lo: float, hi: float, step: float) -> float:
    """`v` on the step's grid and inside lo…hi (halves go up, the same on every platform)."""
    v = math.floor(v / step + 0.5) * step
    return round(min(max(v, lo), hi), 2)


def source_id(entity: str) -> str:
    return "c" + hashlib.sha256(("ha|" + entity).encode()).hexdigest()[:12]


def empty_source(sid: str, name: str, error=None, kind: str = "thermostat") -> dict:
    """`kind`: "thermostat", or "sensor" for a card of its own made of the separate sensors."""
    return {"id": sid, "kind": kind, "name": name, "current": None, "target": None, "low": None, "high": None,
            "min": None, "max": None, "step": None, "unit": "C", "humidity": None, "mode": None,
            "modes": [], "canSet": False, "readAt": None, "error": error}


def thermostat(state: dict, unit: str, now_ms: int, name: str = "") -> dict:
    """A climate.* state → the widget's source object."""
    entity = str(state.get("entity_id") or "")
    a = state.get("attributes")
    a = a if isinstance(a, dict) else {}
    title = a.get("friendly_name")
    s = empty_source(source_id(entity), (title if isinstance(title, str) and title else name) or entity)
    mode = state.get("state")
    if not isinstance(mode, str) or mode in ("unavailable", "unknown"):
        s["error"] = "unavailable"
        return s
    unit = unit_of(a.get("temperature_unit")) or unit
    feats = a.get("supported_features")
    feats = feats if isinstance(feats, int) else 0
    modes = [m for m in a["hvac_modes"] if isinstance(m, str)] if isinstance(a.get("hvac_modes"), list) else []
    lo, hi = num(a.get("min_temp")), num(a.get("max_temp"))
    if lo is None or hi is None or lo >= hi:
        lo, hi = (7.0, 35.0) if unit == "C" else (45.0, 95.0)      # Home Assistant's own defaults
    low, high = num(a.get("target_temp_low")), num(a.get("target_temp_high"))
    ranged = bool(feats & 2) and mode in ("heat_cool", "auto") and low is not None and high is not None
    s.update(current=num(a.get("current_temperature")), humidity=num(a.get("current_humidity")), unit=unit,
             min=lo, max=hi, step=step_of(a.get("target_temp_step"), unit), mode=mode, modes=modes,
             low=low if ranged else None, high=high if ranged else None,
             target=None if ranged or not feats & 1 else num(a.get("temperature")), readAt=now_ms)
    s["canSet"] = bool(feats & 3) or len(modes) > 1
    return s


def sensor_value(state: dict, unit: str, kind: str):
    """A sensor.* state → its number (a temperature in `unit`), or None."""
    v = num(state.get("state"))
    if v is None or kind == "humidity":
        return v
    a = state.get("attributes")
    raw = a.get("unit_of_measurement") if isinstance(a, dict) else None
    if raw == "K":
        return convert(round(v - 273.15, 1), "C", unit)
    return convert(v, unit_of(raw) or unit, unit)


def check_change(src: dict, change) -> dict:
    """{target} | {low, high} | {mode}, checked against the thermostat and clamped."""
    if not isinstance(change, dict):
        raise ClimateError("invalid")
    keys = set(change)
    if not src["canSet"] or src["error"] in ("unavailable", "missing"):
        raise ClimateError(src["error"] or "invalid")
    if keys == {"mode"}:
        if not isinstance(change["mode"], str) or change["mode"] not in src["modes"]:
            raise ClimateError("invalid")
        return {"mode": change["mode"]}
    if keys not in ({"target"}, {"low", "high"}) or any(src[k] is None for k in keys):
        raise ClimateError("invalid")                    # e.g. one target while it keeps a range
    out = {}
    for k in keys:
        v = change[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ClimateError("invalid")
        out[k] = clamp(v, src["min"], src["max"], src["step"])
    if len(out) == 2 and out["low"] > out["high"]:
        raise ClimateError("invalid")
    return out


# Home Assistant

class _HomeConnection(http.client.HTTPConnection):
    """Plain http: the name is resolved once, and only its addresses at home are used. A computer
    in the house often has a public IPv6 address beside the home one: that one is left alone."""

    def connect(self):
        infos = [i for i in socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM) if is_home_ip(i[4][0])]
        if not infos:
            raise ClimateError("insecure")
        last = None
        for i in infos:
            try:
                self.sock = socket.create_connection(i[4][:2], self.timeout)
                return
            except OSError as e:
                last = e
        raise last


class HomeAssistant:
    """One Home Assistant and the entities chosen in it. Blocking; used by one thread at a time
    (ClimateHub sees to it). Goes past any proxy and follows no redirect: the token reaches only
    the address it was entered for."""

    def __init__(self, url: str, token: str, thermostats=(), temperature: str = "", humidity: str = "",
                 timeout: float = TIMEOUT):
        self.url = clean_url(url)
        self._token = clean_token(token)
        self.thermostats = [t for t in thermostats if _ENTITY.fullmatch(t["entity"])]
        self.temperature = temperature if _ENTITY.fullmatch(temperature or "") else ""
        self.humidity = humidity if _ENTITY.fullmatch(humidity or "") else ""
        self.timeout = timeout
        self._unit = None

    def __repr__(self):
        return "HomeAssistant(…)"                        # a traceback or a log line shows no token

    def _call(self, method: str, path: str, body=None, limit: int = ONE_STATE):
        u = urlsplit(self.url)
        end = time.monotonic() + self.timeout
        if u.scheme == "https":
            con = http.client.HTTPSConnection(u.hostname, u.port, timeout=self.timeout,
                                              context=ssl.create_default_context())
        else:
            con = _HomeConnection(u.hostname, u.port, timeout=self.timeout)
        head = {"Authorization": "Bearer " + self._token, "Accept": "application/json", "User-Agent": "FlingPort"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            head["Content-Type"] = "application/json"
        try:
            con.request(method, path, data, head)
            r = con.getresponse()
            self._check(r.status, method)
            raw = b""
            while True:                                  # the timeout is for the whole answer
                if time.monotonic() > end:
                    raise ClimateError("unreachable")
                part = r.read1(65536)
                if not part:
                    break
                raw += part
                if len(raw) > limit:
                    raise ClimateError("not_ha")
        except ssl.SSLError:
            raise ClimateError("tls") from None
        except http.client.RemoteDisconnected:           # Docker's port while Home Assistant restarts
            raise ClimateError("unreachable") from None
        except http.client.HTTPException:
            raise ClimateError("not_ha") from None
        except (OSError, UnicodeError):
            raise ClimateError("unreachable") from None
        finally:
            con.close()
        try:
            return json.loads(raw)
        except (ValueError, RecursionError):
            raise ClimateError("not_ha") from None

    @staticmethod
    def _check(status: int, method: str) -> None:
        if 200 <= status < 300:
            return
        if 300 <= status < 400:
            raise ClimateError("redirect")
        code = {401: "auth", 403: "blocked", 429: "busy", 502: "starting", 503: "starting", 504: "starting"}.get(status)
        if code is None:
            if method == "POST":                         # 400 a rule of the thermostat, 500 the device failed
                code = "refused"
            else:
                code = "missing" if status == 404 else "starting" if status >= 500 else "not_ha"
        raise ClimateError(code)

    def _state(self, entity: str) -> dict:
        try:
            s = self._call("GET", "/api/states/" + entity)
        except ClimateError as e:
            if e.code == "missing":
                self._config()                           # still starting: not known yet, not gone
            raise
        if not isinstance(s, dict) or s.get("entity_id") != entity:
            raise ClimateError("not_ha")
        return s

    def _config(self) -> dict:
        """Its unit system. After a start Home Assistant answers before it has its thermostats."""
        c = self._call("GET", "/api/config")
        system = c.get("unit_system") if isinstance(c, dict) else None
        if not isinstance(system, dict):
            raise ClimateError("not_ha")
        if c.get("state", "RUNNING") != "RUNNING":
            raise ClimateError("starting")
        return system

    def unit(self) -> str:
        if self._unit is None:
            self._unit = unit_of(self._config().get("temperature")) or "C"
        return self._unit

    def _unit_for(self, state: dict) -> str:
        a = state.get("attributes")
        return (unit_of(a.get("temperature_unit")) if isinstance(a, dict) else None) or self.unit()

    # -- for the settings form
    def choices(self) -> dict:
        """What can be chosen: {"thermostats", "temperature", "humidity"}: lists of {"entity", "name", "now"};
        `now` is what it shows at the moment, (number, "°C" | "°F" | "%"), or None when it gives nothing."""
        self._config()                                   # is this Home Assistant at all, and is it ready
        found = {"thermostats": [], "temperature": [], "humidity": []}
        states = self._call("GET", "/api/states", limit=ALL_STATES)
        if not isinstance(states, list):
            raise ClimateError("not_ha")
        for s in states:
            entity = s.get("entity_id") if isinstance(s, dict) else None
            if not isinstance(entity, str) or not _ENTITY.fullmatch(entity):
                continue
            a = s.get("attributes")
            a = a if isinstance(a, dict) else {}
            group = "thermostats" if entity.startswith("climate.") else a.get("device_class")
            if group in found:
                name = a.get("friendly_name")
                found[group].append({"entity": entity, "name": name if isinstance(name, str) and name else entity,
                                     "now": self._now(s, group)})
        for group in found.values():
            group.sort(key=lambda c: (c["name"].lower(), c["entity"]))
        return found

    def _now(self, state: dict, group: str):
        if group == "thermostats":
            s = thermostat(state, self._unit_for(state), 0)
            v, unit = s["current"], s["unit"]
        else:
            unit = self.unit()
            v = sensor_value(state, unit, group)
        return None if v is None else (v, "%" if group == "humidity" else "°" + unit)

    # -- for ClimateHub
    def blank(self) -> list[dict]:
        """The chosen sources before anything was read."""
        out = [empty_source(source_id(t["entity"]), t.get("name") or t["entity"]) for t in self.thermostats]
        if (self.temperature or self.humidity) and len(out) != 1:
            out.append(empty_source(source_id(self.temperature or self.humidity), "", kind="sensor"))
        return out

    def read(self, now_ms: int) -> list[dict]:
        """All chosen sources. A problem with one of them is its "error"; a problem with Home
        Assistant itself is raised."""
        out = []
        for t in self.thermostats:
            out.append(self._read_one(t, now_ms))
        if not (self.temperature or self.humidity):
            return out
        # one thermostat: the sensor's values show on it; otherwise the sensor is a card of its own
        alone = len(out) != 1
        s = empty_source(source_id(self.temperature or self.humidity), "", kind="sensor") if alone else out[0]
        if not alone and s["error"]:
            return out
        for entity, key in ((self.temperature, "temperature"), (self.humidity, "humidity")):
            if not entity:
                continue
            try:
                state = self._state(entity)
                if alone and not s["name"]:
                    title = (state.get("attributes") or {}).get("friendly_name")
                    s["name"] = title if isinstance(title, str) else entity
                if alone and key == "temperature":
                    s["unit"] = self.unit()
                v = sensor_value(state, s["unit"], key)
                if v is None:
                    raise ClimateError("unavailable")
                s["current" if key == "temperature" else "humidity"] = v
                s["readAt"] = now_ms
            except ClimateError as e:
                if e.code not in ("missing", "unavailable"):
                    raise
                # a thermostat keeps its own value instead; a card of sensors is out of order only when
                # the temperature is: without its humidity it is a good thermometer
                if alone and entity == (self.temperature or self.humidity):
                    s["error"] = e.code
        if alone:
            out.append(s)
        return out

    def _read_one(self, t: dict, now_ms: int) -> dict:
        try:
            state = self._state(t["entity"])
        except ClimateError as e:
            if e.code != "missing":
                raise
            return empty_source(source_id(t["entity"]), t.get("name") or t["entity"], "missing")
        return thermostat(state, self._unit_for(state), now_ms, t.get("name") or "")

    def send(self, sid: str, change: dict) -> None:
        """One checked change (check_change). Home Assistant answers when the action has run."""
        entity = next((t["entity"] for t in self.thermostats if source_id(t["entity"]) == sid), None)
        if entity is None:
            raise ClimateError("missing")
        body = {"entity_id": entity}
        if "mode" in change:
            service, body["hvac_mode"] = "set_hvac_mode", change["mode"]
        elif "target" in change:
            service, body["temperature"] = "set_temperature", change["target"]
        else:
            service = "set_temperature"
            body.update(target_temp_low=change["low"], target_temp_high=change["high"])
        self._call("POST", "/api/services/climate/" + service, body)


# Settings and the token

def climate_conf(conf: dict) -> dict:
    """conf["climate"] with every field checked: {"thermostats": [{"entity", "name"}], "temperature",
    "humidity"}. The address is not here: it is kept with the token it belongs to."""
    c = conf.get("climate")
    c = c if isinstance(c, dict) else {}
    out = {"thermostats": [], "temperature": "", "humidity": ""}
    raw = c.get("thermostats")
    for t in raw if isinstance(raw, list) else []:
        if isinstance(t, dict) and isinstance(t.get("entity"), str) and _ENTITY.fullmatch(t["entity"]):
            out["thermostats"].append({"entity": t["entity"], "name": str(t.get("name") or "")})
    for k in ("temperature", "humidity"):
        if isinstance(c.get(k), str) and _ENTITY.fullmatch(c[k]):
            out[k] = c[k]
    return out


class ClimateSettings:
    """What the form reads and writes. `secrets` has get(name) → text or None, set(name, text) and
    delete(name), and raises when it can't: fling_keys.Secrets."""

    def __init__(self, conf: dict, save, secrets):
        self._conf, self._save = conf, save
        self.secrets = secrets

    def login(self) -> tuple[str, str] | None:
        """(address, token), None when not set up; ClimateError("locked") when it can't be read."""
        try:
            raw = self.secrets.get(SECRET)
        except Exception:
            raise ClimateError("locked") from None
        if not raw:
            return None
        try:
            d = json.loads(raw)
            return str(d["url"]), str(d["token"])
        except (ValueError, KeyError, TypeError):
            raise ClimateError("locked") from None

    def chosen(self) -> dict:
        return climate_conf(self._conf)

    def store(self, url: str, token: str, thermostats, temperature: str = "", humidity: str = "") -> None:
        login = json.dumps({"url": clean_url(url), "token": clean_token(token)})
        try:
            self.secrets.set(SECRET, login)
        except Exception:
            raise ClimateError("unsaved") from None
        self._conf["climate"] = climate_conf({"climate": {
            "thermostats": list(thermostats), "temperature": temperature, "humidity": humidity}})
        self._save(self._conf)

    def forget(self) -> None:
        try:
            self.secrets.delete(SECRET)
        except Exception:
            raise ClimateError("unsaved") from None
        self._conf.pop("climate", None)
        self._save(self._conf)

    def client(self) -> HomeAssistant | None:
        """The configured Home Assistant, or None: nothing is set up or nothing is chosen."""
        login, c = self.login(), self.chosen()
        if login is None or not (c["thermostats"] or c["temperature"] or c["humidity"]):
            return None
        return HomeAssistant(*login, c["thermostats"], c["temperature"], c["humidity"])


# The hub

class ClimateHub:
    """The provider behind flingport.climate.

    get() and set() block (the network, and set() its turn): call them from a worker thread.
    snapshot(), opened(), closed() and reload() return at once and may be called from any thread.
    `changed` is called with no arguments from a worker thread after every new reading; ask
    snapshot() for the data."""

    def __init__(self, settings, changed=None, clock=time.monotonic, wall=time.time):
        self.settings = settings
        self._changed = changed or (lambda: None)
        self._clock, self._wall = clock, wall
        self._cv = threading.Condition()         # guards everything below
        self._reading = threading.Lock()         # one reading at a time
        self._gen = 0                            # settings version
        self._writes = 0                         # changes sent: a reading that began before one is old
        self._loaded = False
        self._client = None
        self._broken = None                      # why there is no client although it is set up
        self._sources: list[dict] = []
        self._tried = None                       # when the last reading ended
        self._failed = False
        self._halted = False
        self._expect: dict[str, tuple[float, dict]] = {}
        self._sending = False
        self._next_send = 0.0
        self._turn: dict[tuple, int] = {}
        self._stop: threading.Event | None = None

    def opened(self) -> None:
        """The panel is on the screen: read now and every minute until closed()."""
        with self._cv:
            if self._stop is not None:
                return
            stop = self._stop = threading.Event()
        threading.Thread(target=self._poll, args=(stop,), name="climate", daemon=True).start()

    def closed(self) -> None:
        with self._cv:
            stop, self._stop = self._stop, None
        if stop is not None:
            stop.set()

    def _poll(self, stop: threading.Event) -> None:
        self._refresh(RETRY)
        while not stop.wait(REFRESH):
            self._refresh(RETRY)

    def reload(self) -> None:
        """The settings have changed: forget the readings and, with the panel open, read again."""
        with self._cv:
            self._gen += 1
            self._loaded = self._failed = self._halted = False
            self._client = self._broken = self._tried = None
            self._sources = []
            self._expect.clear()
            is_open = self._stop is not None
            self._cv.notify_all()
        if is_open:
            threading.Thread(target=self._refresh, args=(0.0,), name="climate", daemon=True).start()
        else:
            self._changed()

    # -- the widget API
    def get(self, allow_set: bool = False) -> dict:
        """flingport.climate.get(). Reads only when the panel is open and the last reading is old.
        `allow_set`: the widget has the climate.set permission (otherwise canSet is false)."""
        with self._cv:
            is_open, wait = self._stop is not None, RETRY if self._failed else REFRESH
        if is_open:
            self._refresh(wait)
        return self.snapshot(allow_set)

    def snapshot(self, allow_set: bool = False) -> dict:
        """The same object without touching the network."""
        with self._cv:
            self._load()
            return {"configured": self._client is not None or self._broken is not None,
                    "sources": [self._public(s, allow_set) for s in self._sources]}

    def set(self, sid: str, change: dict) -> dict:
        """flingport.climate.set(); the caller has checked the climate.set permission. Returns the
        new source object or raises ClimateError. At most one change a second goes out; a change
        overtaken by a newer one of the same kind is not sent and returns the source as it is."""
        with self._cv:
            self._load()
            gen, client = self._gen, self._client
            src = self._find(sid)
            if client is None or src is None:
                raise ClimateError(self._broken or "missing")
            kind = (sid, "mode" if isinstance(change, dict) and "mode" in change else "temp")
            known = src["readAt"] is not None
        if not known:
            self._refresh(RETRY)
        with self._cv:
            src = self._find(sid)
            if src is None or gen != self._gen:
                raise ClimateError("missing")
            check_change(src, change)                    # wrong ones don't wait for a turn
            turn = self._turn[kind] = self._turn.get(kind, 0) + 1
            self._cv.notify_all()                        # an older one of this kind gives up now
            while self._sending or self._clock() < self._next_send:
                self._cv.wait(None if self._sending else max(0.0, self._next_send - self._clock()) + 0.001)
                if gen != self._gen:
                    raise ClimateError("missing")
                if self._turn[kind] != turn:
                    break
            src = self._find(sid)
            if src is None:
                raise ClimateError("missing")
            if self._turn[kind] != turn:
                return self._public(src, True)
            if self._halted:
                raise ClimateError(src["error"] or "auth")
            want = check_change(src, change)             # the thermostat may have changed meanwhile
            self._sending = True
        try:
            client.send(sid, want)
            with self._cv:
                self._writes += 1
                if "mode" not in want and gen == self._gen:
                    self._expect[sid] = (self._clock() + EXPECT, want, src["mode"])
        except ClimateError as e:
            if e.code in _HALT:
                self._fail(gen, e.code)
                self._changed()
            else:                                        # only the answer may be lost: see what it is set to
                threading.Thread(target=self._refresh, args=(0.0,), name="climate", daemon=True).start()
            raise
        finally:
            with self._cv:
                self._sending = False
                self._next_send = self._clock() + SET_GAP
                self._cv.notify_all()
        self._refresh(0.0)
        if "mode" in want:                               # some thermostats report a new mode a moment later
            with self._cv:
                now = self._find(sid)
            if now is not None and now["mode"] != want["mode"]:
                time.sleep(SET_GAP)
                self._refresh(0.0)
        with self._cv:
            src = self._find(sid)
            if src is None or gen != self._gen:
                raise ClimateError("missing")
            return self._public(src, True)

    # -- inside (the caller holds _cv where it says so)
    def _load(self) -> None:                             # with _cv
        if self._loaded:
            return
        self._loaded = True
        try:
            self._client = self.settings.client()
        except ClimateError as e:
            self._broken = e.code
            self._sources = [empty_source(source_id(t["entity"]), t["name"] or t["entity"], e.code)
                             for t in self.settings.chosen()["thermostats"]] or [empty_source("c0", "", e.code, "sensor")]
        if self._client is not None:
            self._sources = self._client.blank()

    def _find(self, sid) -> dict | None:                 # with _cv
        return next((s for s in self._sources if s["id"] == sid), None)

    def _public(self, src: dict, allow_set: bool) -> dict:     # with _cv
        s = dict(src, modes=list(src["modes"]))
        until, want, mode = self._expect.get(s["id"], (0.0, {}, None))
        # a target belongs to the mode it was set in: another mode has its own
        if want and (self._clock() > until or s["mode"] != mode or all(s[k] == v for k, v in want.items())):
            self._expect.pop(s["id"], None)
        elif all(s[k] is not None for k in want):        # None: the mode has changed since
            s.update(want)
        s["canSet"] = bool(allow_set and s["canSet"] and not s["error"])
        return s

    def _refresh(self, older_than: float) -> None:
        """Read unless the last reading is younger than that, or the token was refused."""
        with self._reading:
            with self._cv:
                self._load()
                client, gen, writes = self._client, self._gen, self._writes
                if client is None or self._halted:
                    return
                if older_than and self._tried is not None and self._clock() - self._tried < older_than:
                    return
            try:
                new = client.read(int(self._wall() * 1000))
            except ClimateError as e:
                self._fail(gen, e.code)
            except Exception as e:                       # a surprise in an answer must not end the polling
                print("climate:", type(e).__name__, flush=True)
                self._fail(gen, "not_ha")
            else:
                with self._cv:
                    if gen != self._gen or writes != self._writes or self._halted:     # refused meanwhile
                        return
                    old = {s["id"]: s for s in self._sources}
                    self._sources = [self._merge(old.get(s["id"]), s) for s in new]
                    self._tried, self._failed = self._clock(), any(s["error"] for s in new)
        self._changed()

    @staticmethod
    def _merge(old: dict | None, new: dict) -> dict:
        """A thermostat that dropped off keeps its last values, with their old readAt."""
        if new["error"] == "unavailable" and old is not None and old["readAt"] is not None:
            return dict(old, error="unavailable")
        return new

    def _fail(self, gen: int, code: str) -> None:
        with self._cv:
            if gen != self._gen:
                return
            self._tried, self._failed, self._halted = self._clock(), True, code in _HALT
            self._sources = [dict(s, error=code) for s in self._sources]
