# SPDX-License-Identifier: MIT
"""Actions another program may bind to its own keys, a wheel or a macro pad.

FlingPort drives the TV; what drives FlingPort is the keyboard's own software (or any launcher).
FlingPort does not listen to a wheel or to HID keys itself. Such a program asks the local bridge
(fling_bridge, 127.0.0.1) for the list below, shows it to its user and sends back the chosen
entry's body:

    GET  /v1/actions                                   the list, with names in Russian and English
    POST /v1/action {"action": "<id>", …}              one of them; header X-Fling: 1
    POST /v1/action {"action": "volume_step", "delta": N}

or starts `fling do <id> [value]` / `fling volume +2`, which end up in the same run().

The ids are the bridge's action names and stay as they are. What is not here on purpose: installing
an APK, the ADB console, files. Typing, casting a link and choosing a TV are the browser extension's
and go through the same address (fling_app), but are not in the list.
"""
import time

from PyQt6.QtCore import QObject, QTimer

import fling_samsung as SV

PROTOCOL = 2
FEATURES = ["actions", "volume_step", "keys_as_actions", "scene", "dim", "sleep_timer", "tv_power",
            "toggle_panel", "cast_tab", "scene_stop", "tv_group", "for_tv"]

MAX_DELTA = 10          # clicks in one request
MAX_PENDING = 30        # clicks waiting to be sent as keys, each way
KEY_GAP_MS = 70         # between two volume keys: as a held key of the panel
CAST_STEP = 2           # points of the Cast volume for one click: the one place to change it
MAX_PER_SECOND = 60     # volume_step requests
FRESH_S = 4.0           # the Cast level read from the TV is trusted this long after the last click

# id, group, Russian, English. The id is the body's "action".
SIMPLE = [
    ("play_pause", "media", "Пауза / Играть", "Play / Pause"),
    ("stop", "media", "Стоп", "Stop"),
    ("next", "media", "Следующее", "Next"),
    ("prev", "media", "Предыдущее", "Previous"),
    ("rewind", "media", "Назад на 10 с", "Rewind"),
    ("ffwd", "media", "Вперёд на 10 с", "Fast forward"),
    ("vol_up", "volume", "Громче", "Volume up"),
    ("vol_down", "volume", "Тише", "Volume down"),
    ("mute", "volume", "Без звука", "Mute"),
    ("up", "keys", "Вверх", "Up"),
    ("down", "keys", "Вниз", "Down"),
    ("left", "keys", "Влево", "Left"),
    ("right", "keys", "Вправо", "Right"),
    ("ok", "keys", "OK", "OK"),
    ("back", "keys", "Назад", "Back"),
    ("home", "keys", "Домой", "Home"),
    ("settings", "keys", "Настройки", "Settings"),
    ("power", "power", "Питание", "Power"),
    ("tv_on", "power", "Включить", "Turn on"),
    ("tv_off", "power", "Выключить", "Turn off"),
    ("open_panel", "app", "Открыть пульт", "Open the remote"),
    ("toggle_panel", "app", "Открыть / скрыть пульт", "Show / hide the remote"),
    ("cast_tab", "app", "Отправить вкладку браузера", "Cast the browser tab"),
    ("scene_stop", "scenes", "Остановить сцену", "Stop the scene"),
    # the TVs ticked in "Several TVs…"; what became of each is in GET /v1/status, "group"
    ("group_up", "group", "Все отмеченные: громче", "Ticked TVs: louder"),
    ("group_down", "group", "Все отмеченные: тише", "Ticked TVs: quieter"),
    ("group_mute", "group", "Все отмеченные: без звука", "Ticked TVs: mute"),
    ("group_unmute", "group", "Все отмеченные: вернуть звук", "Ticked TVs: unmute"),
    ("group_pause", "group", "Все отмеченные: пауза", "Ticked TVs: pause"),
    ("group_off", "group", "Все отмеченные: выключить", "Ticked TVs: turn off"),
]
# id, group, Russian, English, parameter name, lowest, highest
NUMBERS = [
    ("volume_step", "volume", "Громкость щелчками", "Volume by clicks", "delta", -MAX_DELTA, MAX_DELTA),
    ("volume", "volume", "Громкость: уровень", "Volume: level", "level", 0, 100),
    ("dim", "picture", "Затемнение", "Dim", "level", 0, 100),
    ("sleep_timer", "power", "Таймер сна, минут", "Sleep timer, minutes", "minutes", 0, 600),
    ("group_volume", "group", "Все отмеченные: громкость", "Ticked TVs: volume", "level", 0, 100),
]
NOTABLE = {"power", "tv_on", "tv_off", "group_off"}
# these don't need a chosen TV: the ticked ones, the scene's own
NO_TV = {"open_panel", "toggle_panel", "cast_tab", "scene", "scene_stop"} | {
    a[0] for a in SIMPLE + NUMBERS if a[0].startswith("group_")}
# …nor do these of the bridge's own (fling_app.bridge_handler, fling_browser)
TV_FREE = {"select_device", "rescan", "refresh", "open_setup", "recent_clear", "notify_track"}
TV_KEYS = {"rewind", "ffwd", "mute", "up", "down", "left", "right", "ok", "back", "home", "settings", "power"}
IDS = {a[0] for a in SIMPLE} | {a[0] for a in NUMBERS} | {"launch", "scene"}
TITLE = {a[0]: (a[2], a[3]) for a in SIMPLE + NUMBERS}
TITLE.update(launch=("Открыть приложение", "Open an app"), scene=("Сцена", "Scene"))


class Bad(ValueError):
    """A request FlingPort does not carry out: the client gets `code` and the text, not a 500."""
    def __init__(self, code: str, text: str, http: int = 400):
        super().__init__(text)
        self.code, self.http = code, http

    def reply(self) -> dict:
        return {"ok": False, "error": str(self), "code": self.code, "http": self.http}


def unknown(a) -> Bad:
    return Bad("unknown_action", f"unknown action {a!r}: GET /v1/actions lists them")


def need_tv(state, keys=False):
    """Say why nothing would happen, in a code the other program can tell apart."""
    if not state.device:
        raise Bad("no_device", "no TV is chosen in FlingPort", 409)
    if not keys and not state.remote_ready and state.online.get(state.device.get("ip")) is False:
        raise Bad("unavailable", "the TV does not answer", 409)
    if keys and not state.remote_ready:
        raise Bad("unavailable", "the TV does not take keys now: it is off, away or not paired", 409)


def for_tv(state, body: dict):
    """"tv": the address of the TV the other program showed when its button was pressed. Another one may have
    been chosen since, in the panel or in another window: then nothing is done, rather than to the wrong TV."""
    tv = body.get("tv")
    if not tv or body.get("action") in NO_TV | TV_FREE:
        return
    if not state.device:
        raise Bad("no_device", "no TV is chosen in FlingPort", 409)
    if tv != state.device.get("ip"):
        raise Bad("other_tv", "another TV is chosen in FlingPort now", 409)


def number(body: dict, name: str, lo: int, hi: int) -> int:
    v = body.get(name)
    if isinstance(v, str) and v.strip().lstrip("+-").isdigit():
        v = int(v)
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise Bad("bad_param", f'"{name}" must be a whole number from {lo} to {hi}')
    return v


class Nudge(QObject):
    """The Cast volume by a few points, from the level the TV has now.

    State.volume is the last number FlingPort saw, not the TV's level: 50 until the first answer,
    and not read again while the panel is closed, which is when a wheel is turned. Adding to it
    could jump the TV from 10 to 52 on one click. So the first click of a run reads the level,
    clicks meanwhile add up, and "read + sum" is sent. No answer: nothing is sent."""
    def __init__(self, F, state):
        super().__init__(state)
        self.F, self.s, self.pending, self.busy, self.fresh_at = F, state, 0, False, 0.0
        self.turn = 0
        self.ip = self.reading = None                     # the TV all this is about; the read under way

    def add(self, points: int):
        s, now = self.s, time.monotonic()
        turn = getattr(s, "turn", 0)
        if s.ip != self.ip or turn != self.turn:          # another TV, or back on it: neither its level nor its clicks
            self.ip, self.turn, self.pending, self.busy, self.fresh_at = s.ip, turn, 0, False, 0.0
            self.reading = None
        if SV.is_sv(s.device) or s.tva.takes() is True:   # what is heard is not the Cast volume
            self._heard(points)
            return
        if now - self.fresh_at < FRESH_S and not self.busy:
            self.fresh_at = now
            s.set_volume(s.volume + points)
            return
        self.pending = max(-100, min(100, self.pending + points))
        if self.busy:
            return
        self.busy, ip, F = True, s.ip, self.F
        this = self.reading = object()

        def read():
            st = F.CAST.info(ip) if F.CAST.available else F.catt_info(ip)
            return (st or {}).get("volume")

        def done(v, e):
            if this is not self.reading:                  # a TV chosen since has its own read
                return
            self.busy = False
            points, self.pending = self.pending, 0
            if e or v is None or ip != s.ip or turn != getattr(s, "turn", 0):
                return                                    # not known: better silent than loud
            self.fresh_at = s._vol_at = time.monotonic()
            s.volume = int(v)
            s.set_volume(s.volume + points)
        s.bg(read, done)

    def _heard(self, points: int):
        """The same for the TV itself, or the one behind the box: TvAudio reads its level first."""
        tva = self.s.tva
        # still being read: this click and those before it; on its way already: from where it goes
        self.pending = total = points if tva.want is not None else self.pending + points
        this = self.reading = object()

        def done(_ok):
            if this is self.reading:
                self.pending = 0
        if tva.change(total, done) is False:
            self.pending = 0
            self.s._set(last_error="Громкость телевизора: ТВ не ответил по сети.")


def nudge(F, state) -> Nudge:
    n = getattr(state, "_nudge", None)
    if n is None:
        n = state._nudge = Nudge(F, state)
    return n


class Steps(QObject):
    """Volume by clicks. Fast clicks add up: the keys go out one after another, none is lost
    up to MAX_PENDING and none is sent twice."""
    def __init__(self, F, state):
        super().__init__(state)
        self.F, self.s, self.keys, self.pending, self.seen = F, state, F.KEY, 0, []
        self.ip = None                              # the TV the waiting clicks were made for
        self.t = QTimer(self)
        self.t.setInterval(KEY_GAP_MS)
        self.t.timeout.connect(self._tick)

    def add(self, n: int):
        now = time.monotonic()
        self.seen = [t for t in self.seen if now - t < 1.0]
        if len(self.seen) >= MAX_PER_SECOND:
            raise Bad("too_fast", "too many volume steps in a second", 429)
        self.seen.append(now)
        s = self.s
        if not s.remote_ready:                      # no keys to this TV: the Cast volume (as the hotkeys)
            nudge(self.F, s).add(CAST_STEP * n)
            return
        if s.ip != self.ip:
            self.ip, self.pending = s.ip, 0
        self.pending = max(-MAX_PENDING, min(MAX_PENDING, self.pending + n))
        if not self.t.isActive():
            self._tick()
            self.t.start()

    def _tick(self):
        if not self.pending or not self.s.remote_ready or self.s.ip != self.ip:
            self.pending = 0
            self.t.stop()
            return
        up = self.pending > 0
        self.pending -= 1 if up else -1
        self.s.tv_key(self.keys["vol_up" if up else "vol_down"])


def steps(F, state) -> Steps:
    st = getattr(state, "_steps", None)
    if st is None:
        st = state._steps = Steps(F, state)
    return st


def level(state) -> tuple:
    """(volume 0…100 or None, muted or None): what the TV itself reports, else the Cast volume."""
    tva = getattr(state, "tva", None)
    sv = SV.is_sv(state.device)                     # a Samsung, an LG…: no Cast volume, and never the 50 of it
    if tva is not None and (state.remote_ready or sv):      # a box: the TV behind it is what is heard
        if tva.active() is True:
            v = tva.volume()
            return v["level"], bool(v["muted"])
        if tva.asking() is True or tva.silent() is True:     # not the box's own level in its place
            return None, None
    tv = state.tv_volume
    if state.remote_ready or sv:
        if isinstance(tv, dict) and tv.get("max"):
            return round(100 * tv.get("level", 0) / tv["max"]), bool(tv.get("muted"))
        return None, None
    muted = (state.status or {}).get("muted")
    n = getattr(state, "_nudge", None)
    if n is not None and n.busy and n.ip == state.ip:        # being read from the TV: not known yet
        return None, None
    if getattr(state, "volume_told", True) is False:         # this TV hasn't said it: the number is nobody's
        return None, None
    return state.volume, (bool(muted) if muted is not None else None)


def scene_names(F, state) -> list:
    return [sc["name"] for sc in F.R.controller(state).scenes()]


def listing(F, state) -> dict:
    """The list a keyboard program shows: body is sent as it is, plus `param.name` when there is one."""
    out = []
    for i, group, ru, en in SIMPLE:
        e = {"id": i, "ru": ru, "en": en, "group": group, "body": {"action": i}}
        if i in NOTABLE:
            e["notable"] = True
        out.append(e)
    for i, group, ru, en, name, lo, hi in NUMBERS:
        out.append({"id": i, "ru": ru, "en": en, "group": group, "body": {"action": i},
                    "param": {"name": name, "type": "int", "min": lo, "max": hi}})
    apps = [{"value": a.get("pkg") or "", "ru": n, "en": n}
            for a in F.R.fav_apps(state) for n in [a.get("name") or F.R.label_for(a.get("pkg") or "")] if a.get("pkg")]
    out.append({"id": "launch", "ru": TITLE["launch"][0], "en": TITLE["launch"][1], "group": "apps",
                "body": {"action": "launch"}, "param": {"name": "pkg", "type": "choice", "values": apps}})
    out.append({"id": "scene", "ru": TITLE["scene"][0], "en": TITLE["scene"][1], "group": "scenes",
                "body": {"action": "scene"},
                "param": {"name": "name", "type": "choice",
                          "values": [{"value": n, "ru": n, "en": n} for n in scene_names(F, state)]}})
    return {"ok": True, "protocol": PROTOCOL, "actions": out}


def run(F, state, panel, body: dict) -> bool:
    """Carry out one of this module's actions. False: not one of ours (the bridge has its own)."""
    a = body.get("action")
    ctl = lambda: F.R.controller(state)                       # noqa: E731
    if a in IDS and a not in NO_TV:
        if a in TV_KEYS and a != "power":
            need_tv(state, keys=a != "mute" or not F.VK.mute_way(state))
        elif a in ("volume_step", "vol_up", "vol_down", "volume"):
            need_tv(state)
        elif not state.device:
            raise Bad("no_device", "no TV is chosen in FlingPort", 409)
    if a == "volume_step":
        n = number(body, "delta", -MAX_DELTA, MAX_DELTA)
        if n == 0:
            raise Bad("bad_param", '"delta" must not be 0')
        steps(F, state).add(n)
    elif a in ("vol_up", "vol_down"):
        steps(F, state).add(1 if a == "vol_up" else -1)
    elif a in TV_KEYS:
        state.tv_key(F.KEY[a])
    elif a in ("tv_on", "tv_off"):
        (ctl().tv_on if a == "tv_on" else ctl().tv_off)()
    elif a == "scene":
        name = str(body.get("name") or "").strip()
        if name.casefold() not in [n.casefold() for n in scene_names(F, state)]:
            raise Bad("bad_param", f"no scene named {name!r}")
        if ctl().run_scene_named(name) is False:
            raise Bad("no_device", "the scene has no TV to run on", 409)
    elif a == "scene_stop":
        ctl().stop_scene()
    elif isinstance(a, str) and a in IDS and a.startswith("group_"):
        cmd = a[len("group_"):]
        level = number(body, "level", 0, 100) if cmd == "volume" else 0
        g = F.R.GR.group(state)
        if not g.run("set" if cmd == "volume" else cmd, level):
            if g.why == "busy":
                raise Bad("group_busy", "the TVs are still busy with the commands before this one", 409)
            raise Bad("no_group", "no TVs are ticked in “Several TVs…”", 409)
    elif a == "dim":
        ctl().set_dim(number(body, "level", 0, 100))
    elif a == "sleep_timer":
        ctl().set_sleep(number(body, "minutes", 0, 600) or None)
    elif a == "toggle_panel":
        panel.toggle()
    elif a == "cast_tab":
        state.cast_tab(notify=not panel.on_screen())
    else:
        return False
    return True


def message(F, state, body: dict) -> str:
    """A short line for the other program's own hint: what was asked, in FlingPort's language."""
    a = body.get("action")
    if a == "key":
        a = body.get("key")
    if a not in TITLE:
        return ""
    ru, en = TITLE[a]
    text = en if F.LANG != "ru" else ru
    if a in ("volume", "volume_step", "vol_up", "vol_down"):
        v = level(state)[0]
        word = "Volume" if F.LANG != "ru" else "Громкость"
        return f"{word} {v}" if v is not None else word
    if a == "scene":
        return f"{text}: {str(body.get('name') or '').strip()}"
    if a == "launch":
        return text
    if a in ("dim", "sleep_timer", "group_volume"):
        return f"{text}: {body.get('minutes' if a == 'sleep_timer' else 'level')}"
    return text


def from_cli(F, state, panel, words: list) -> dict:
    """`fling do <id> [value]` and `fling volume +2 | -1 | 30` → the same body the bridge takes."""
    verb, rest = words[0], [w for w in words[1:] if w]
    if verb == "volume":
        arg = rest[0] if rest else ""
        if not arg.lstrip("+-").isdigit():
            raise Bad("bad_param", "fling volume +2 | -1 | 30")
        return ({"action": "volume_step", "delta": int(arg)} if arg[0] in "+-"
                else {"action": "volume", "level": int(arg)})
    if not rest or rest[0] not in IDS:
        raise unknown(rest[0] if rest else "")
    body = {"action": rest[0]}
    value = " ".join(rest[1:]).strip().strip('"')
    name = next((n[4] for n in NUMBERS if n[0] == rest[0]), {"launch": "pkg", "scene": "name"}.get(rest[0]))
    if name:
        body[name] = value
    return body
