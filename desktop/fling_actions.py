# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""What a command may do to the TV: one list for typed and spoken commands, the AI and MCP programs.
No Qt here: `TvLink` reaches State and Remote, everything runs on the Qt thread.

    runner = Runner(TvLink(app_module, state))
    cmd = runner.command("person", "тише")                 # remembers the TV it is for
    runner.run(cmd, "change_volume", {"by": -5}, done)     # done(Result), once

ACTIONS is the whole list: nothing else can be called, whatever a model asks for. There is no raw ADB,
no installing, no files of this computer, no keys or pairings, no settings of Flingport, no address of
the home network. Arguments are checked here for every caller, whatever the schema promised.

A command belongs to the TV that was chosen when it started: once another one is chosen, what is left
of it is refused (the same TV under a new address goes on: Runner.moved).

A Result never says more than is known: "done" is for what the TV (or Flingport itself) confirmed,
"sent" for a key or a link that got no answer."""
from __future__ import annotations

import re
import time
import weakref
from dataclasses import dataclass, field
from urllib.parse import quote, urlsplit, urlunsplit

import fling_widgets as W

MAX_ACTIONS, MAX_PRESSES, MAX_TEXT, MAX_LINK = 12, 60, 500, 2048      # per command; characters
PER_MINUTE = 90                  # actions of all commands together
KEY_GAP = 300                    # ms between presses of one key: the TV drops keys sent faster
ASK_TIME = 60.0                  # s to answer a question; then it counts as no
TICK = 100                       # ms between looks at what the TV says

# the remote's keys a command may press: not POWER (a toggle: tv_power instead) nor the one-way power keys
KEYS = tuple(sorted(set(W.KEYS.values()) - {"power", "sleep", "wakeup"}))
MEDIA_PLAY, MEDIA_PAUSE = 126, 127          # unlike play_pause they never do the opposite


class ActionError(Exception):
    """Can't be done; the text (translated, formatted) says why and what to do."""


@dataclass
class Result:
    status: str                  # done · sent · nothing (it was so already) · error · declined · cancelled
    text: str = ""               # for the person, in the interface language
    data: dict | None = None     # what a reading action found
    undo: tuple | None = None    # (action, arguments) that puts it back

    @property
    def ok(self) -> bool:
        return self.status in ("done", "sent", "nothing")

    def for_model(self) -> dict:
        """What a model or an MCP program sees: no addresses in it and no folders of this PC, however they got
        into a text."""
        out = {"status": self.status, "message": _scrub(self.text) or ""}
        if self.data is not None:
            out["data"] = _scrub(self.data)
        return out


_FOLDER = re.compile(r"(?:[A-Za-z]:|file:|\\\\[\w.-]+)[\\/][^\"'«»\n]*|/(?:home|Users|root)/[^\"'«»\n]*")      # to its end: names have spaces


def _scrub(v):
    if isinstance(v, str):
        return W.no_address(_FOLDER.sub("…", v))
    if isinstance(v, dict):
        return {k: _scrub(x) for k, x in v.items()}
    return [_scrub(x) for x in v] if isinstance(v, (list, tuple)) else v


@dataclass(eq=False)
class Command:
    """One thing the person (or a program) asked for; it may take several actions."""
    origin: str                  # person · model · mcp
    words: str = ""              # the person's own text: a link in it needs no question
    ip: str | None = None        # the TV it is for
    actions: int = 0
    presses: int = 0
    cancelled: bool = False
    refused: bool = False        # the person said no to something in it: it may not ask again
    log: list = field(default_factory=list)      # (action, arguments, Result)

    def cancel(self) -> None:
        self.cancelled = True


# ---------------------------------------------------------------- arguments

def _obj(**props) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def _int(lo, hi, about) -> dict:
    return {"type": "integer", "minimum": lo, "maximum": hi, "description": about}


def _str(n, about) -> dict:
    return {"type": "string", "minLength": 1, "maxLength": n, "description": about}


def _one(values, about) -> dict:
    return {"type": "string", "enum": list(values), "description": about}


def check(schema: dict, args) -> dict:
    """The arguments, if they fit the schema (the few kinds used here); ValueError with the reason."""
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    props = schema["properties"]
    for k in args:
        if k not in props:
            raise ValueError(f"unknown argument {str(k)[:40]!r}")
    out = {}
    for k, p in props.items():
        if k not in args:
            raise ValueError(f"{k} is missing")
        v = args[k]
        if p["type"] == "integer":
            if isinstance(v, float) and v.is_integer():          # 20.0 from a model that writes numbers so
                v = int(v)
            if type(v) is not int or not p["minimum"] <= v <= p["maximum"]:
                raise ValueError(f"{k} must be a whole number from {p['minimum']} to {p['maximum']}")
        elif p["type"] == "boolean":
            if type(v) is not bool:
                raise ValueError(f"{k} must be true or false")
        elif "enum" in p:
            if not isinstance(v, str) or v not in p["enum"]:
                raise ValueError(f"{k} must be one of: " + ", ".join(p["enum"]))
        else:
            if not isinstance(v, str) or not v.strip() or len(v) > p["maxLength"]:
                raise ValueError(f"{k} must be text of 1 to {p['maxLength']} characters")
            if any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) < 0xE000 for c in v):
                raise ValueError(f"{k} has control characters in it")
        out[k] = v
    return out


def public_link(url: str) -> str | None:
    """A link a command may open, tidied up: http(s), a public-looking name, the usual port, no login."""
    try:
        u = urlsplit((url or "").strip())
        if u.scheme.lower() not in ("http", "https") or u.username is not None or u.password is not None \
                or u.port not in (None, 80, 443) or "\\" in url:
            return None
        host = (u.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
        if not W.good_host(host):
            return None
        safe = "%/:?#[]@!$&'()*+,;=-._~"
        out = urlunsplit((u.scheme.lower(), host + (f":{u.port}" if u.port else ""), quote(u.path, safe=safe),
                          quote(u.query, safe=safe), quote(u.fragment, safe=safe)))
        return out if len(out) <= MAX_LINK else None
    except (ValueError, UnicodeError):
        return None


def _shown(url: str) -> str:
    """A link in a question: the whole name of the site always, a long rest cut."""
    end = len(urlunsplit((*urlsplit(url)[:2], "", "", "")))
    return url if len(url) <= max(200, end + 40) else url[:max(200, end + 40)] + "…"


def links_in(text: str) -> set[str]:
    """The links the person wrote, as public_link gives them."""
    found = re.findall(r"https?://[^\s<>\"'«»]+", text or "", re.I)
    return {x for u in found for x in (public_link(u), public_link(u.rstrip(".,;:!?)"))) if x}


def plain(s: str) -> str:
    """A name as it is compared: case, ё, spaces and signs don't matter."""
    return re.sub(r"[\W_]+", "", (s or "").casefold().replace("ё", "е"))


# how people write and say app names → the name on the tile
APP_NAMES = {"ютуб": "YouTube", "ютюб": "YouTube", "ютьюб": "YouTube", "yt": "YouTube",
             "нетфликс": "Netflix", "нэтфликс": "Netflix", "спотифай": "Spotify", "спотифи": "Spotify",
             "праймвидео": "Prime Video", "амазонпрайм": "Prime Video", "prime": "Prime Video",
             "amazonprime": "Prime Video", "дисней": "Disney+", "диснейплюс": "Disney+", "disneyplus": "Disney+",
             "disney": "Disney+", "плекс": "Plex", "туби": "Tubi", "твич": "Twitch", "коди": "Kodi", "влс": "VLC",
             "иви": "ivi", "окко": "Okko", "kinopoisk": "Кинопоиск", "смарттуб": "SmartTube",
             "ютубмьюзик": "YouTube Music", "ютубмузыка": "YouTube Music", "ютубдетям": "YouTube Kids", "эплтв": "Apple TV"}


def same_name(a: str, b: str) -> bool:
    return bool(plain(a)) and plain(APP_NAMES.get(plain(a), a)) == plain(APP_NAMES.get(plain(b), b))


# ---------------------------------------------------------------- the TV, as State and Remote drive it

class TvLink:
    """State and Remote behind the few calls the widgets and the actions make. Raises
    W.ApiError("unavailable") where there is no way to the TV."""

    def __init__(self, app, state):
        self.app, self.s = app, state

    @property
    def rx(self):
        return self.app.R.controller(self.s)

    @property
    def is_sv(self) -> bool:                  # a Samsung, LG, Roku…: its own remote, no Cast from here
        return self.app.SV.is_sv(self.s.device)

    def state(self) -> dict:
        s = self.s
        st = s.status or {}
        known = s.has_media and not s.cast_stuck
        vol = self.app.tv_volume_known(s)
        return {"tv": {"name": self.app.TA.clean_name(s.device["name"]) if s.device else None,
                       "online": s.tv_status(s.device) is True},
                "app": self.app.app_name(s.tv_app) or st.get("app"), "title": st.get("title") if known else None,
                "playing": bool(s.is_playing),
                "volume": 100 * vol["level"] / vol["max"] if vol else s.volume if s.device else None}

    def key(self, name: str) -> None:
        if not (self.s.device and self.s.remote_ready):
            raise W.ApiError("unavailable")
        self.s.tv_key(self.app.R.K[name])

    def volume(self, v: int) -> None:
        s = self.s
        if not s.device:
            raise W.ApiError("unavailable")
        vol = self.app.tv_volume_known(s)
        if s.tva.active():
            s.tva.set_level(v)
        elif vol:
            s.set_tv_volume(round(v * vol["max"] / 100))
        elif self.is_sv:                      # no Cast volume there: only − and +
            raise W.ApiError("unavailable")
        else:
            s.set_volume(v)

    def launch(self, url: str) -> None:
        s = self.s
        if self.is_sv or (s.ip and s.adb_ok()):
            self.rx.launch({"link": url, "name": urlsplit(url).hostname})
        elif s.ip and s.tv_paired:
            s.tv_launch(url)
        else:
            raise W.ApiError("unavailable")

    # what only the actions need
    def level(self) -> tuple[int | None, bool | None]:
        """(percent, muted) as the TV itself reports them; None: it doesn't."""
        v = self.app.tv_volume_known(self.s)
        if not v or not v.get("max"):
            return None, None
        return round(100 * v["level"] / v["max"]), bool(v.get("muted"))

    def apps(self) -> list[dict]:
        """The apps Flingport can open by name on this TV: its tiles, what the TV told, the usual ones."""
        s, R = self.s, self.app.R
        if self.is_sv:
            own = [{"name": n, "link": link} for n, link in s.sv.tv_apps()]
        else:
            own = [{"name": R.label_for(p), "pkg": p} for p in self.rx._tv_apps.get(s.ip) or ()]
        out, seen = [], set()
        for a in [*R.fav_apps(s), *own, *R.catalog()]:
            name = R.tile_name(a)
            if plain(name) and plain(name) not in seen:
                seen.add(plain(name))
                out.append(dict(a, name=name))
        return out

    def tv_names(self) -> list[tuple[str, dict]]:
        return [(self.app.TA.clean_name(d["name"]), d) for d in self.s.devices]

    def tv_aliases(self) -> list[tuple[str, dict]]:
        """As a model sees them: a TV that is named after its address has a number instead."""
        return [(n if W.no_address(n) == n else f"{W.no_address(n)} {i}", d) for i, (n, d) in enumerate(self.tv_names(), 1)]

    def later(self, ms: int, fn) -> None:
        self.app.QTimer.singleShot(ms, fn)

    def tr(self, s: str) -> str:
        return self.app.tr(s)


# ---------------------------------------------------------------- the actions

NO_TV = "Телевизор не выбран — нажмите «Выбрать» внизу панели."
NO_REMOTE = "Пульт не связан с телевизором: «Подключение ТВ…» в панели."
OTHER_TV = "Выбран другой ТВ, поэтому команда остановлена."
BAD_LINK = "Открыть можно только обычную ссылку http:// или https:// из интернета."
NO = "Вы ответили «нет», ничего не сделано."
FAILED = "Не получилось. Подробности — в журнале Flingport."


@dataclass(frozen=True)
class Action:
    name: str
    risk: str                    # read · safe · ask (a model needs the person's yes)
    about: str                   # for a model
    schema: dict
    run: object                  # fn(Run, args): ends with Run.end(…)


class Run:
    """One action under way: what a handler works with."""

    def __init__(self, runner: "Runner", cmd: Command, done):
        self.runner, self.cmd, self._done = runner, cmd, done
        self.link, self.s = runner.link, runner.link.s
        self.over = False

    def say(self, ru: str, *args) -> str:
        t = self.link.tr(ru)
        return t % args if args else t

    def end(self, status: str, ru: str = "", *args, data=None, undo=None) -> None:
        if not self.over:
            self.over = True
            self._done(Result(status, self.say(ru, *args) if ru else "", data, undo))

    def fail(self, ru: str, *args):
        raise ActionError(self.say(ru, *args))

    def stopped(self) -> bool:
        """Cancelled, or the TV is another one now: ends the action."""
        if self.over:
            return True
        if self.cmd.cancelled:
            self.end("cancelled", "Отменено.")
        elif self.s.ip != self.cmd.ip:
            self.end("error", OTHER_TV)
        return self.over

    def watch(self, seconds: float, sure, then, unsure) -> None:
        """Until `sure()` → then(); an error State shows → that error; time over → unsure()."""
        stop = self.runner.clock() + seconds

        def look():
            if self.stopped():
                return
            if self.s.last_error:
                return self.end("error", "%s", self.link.tr(self.s.last_error))
            if sure is not None and sure():
                return then()
            if self.runner.clock() >= stop:
                return unsure()
            self.link.later(TICK, look)
        look()

    def sent(self, ru: str, *args, undo=None, seconds=0.6) -> None:
        """Nothing will confirm it; an error that comes at once is still told."""
        self.watch(seconds, None, None, lambda: self.end("sent", ru, *args, undo=undo))

    def press(self, keys: list, then) -> None:
        """Names of fling_remote.K or Android key codes, one after another."""
        self.cmd.presses += len(keys)
        if self.cmd.presses > MAX_PRESSES:
            self.fail("Слишком много нажатий в одной команде.")
        if not (self.s.device and self.s.remote_ready):
            self.fail(NO_REMOTE)

        def one(i):
            if self.stopped():
                return
            self.s.tv_key(keys[i] if isinstance(keys[i], int) else self.link.app.R.K[keys[i]])
            if i + 1 < len(keys):
                self.link.later(KEY_GAP, lambda: one(i + 1))
            else:
                then()
        one(0)


def _status(r: Run, a) -> None:
    s, st, rx = r.s, r.link.state(), r.link.rx
    level, muted = r.link.level()
    cast, left = s.status or {}, rx.sleep_left
    known = s.has_media and not s.cast_stuck

    def secs(k):
        v = cast.get(k)
        return round(v) if known and isinstance(v, (int, float)) and 0 <= v < 1e7 else None
    data = {"tv": st["tv"]["name"], "answers": s.tv_status(s.device), "on": s.tv_on, "remote_ready": bool(s.remote_ready),
            "app": st["app"], "title": st["title"],
            "state": ("playing" if s.is_playing else "paused") if known else None,
            "position_seconds": secs("elapsed"), "duration_seconds": secs("duration"),
            "volume": level, "muted": muted, "dimmed": rx.dim_level,
            "turns_off_in_minutes": max(1, round(left / 60)) if left is not None else None}
    words = [data["tv"]]
    if data["on"] is False:
        words.append(r.say("ТВ выключен."))
    elif data["title"] or data["app"]:
        words.append(data["title"] or data["app"])
    if level is not None:
        words.append(r.say("Громкость %s%%.", level))
    if left is not None:
        words.append(r.say("ТВ выключится через %s мин.", data["turns_off_in_minutes"]))
    r.end("done", "%s", " · ".join(w.rstrip(".") for w in words), data=data)


def _tvs(r: Run, a) -> None:
    rows = [{"name": n, "chosen": d["ip"] == r.s.ip, "answers": r.s.tv_status(d)} for n, d in r.link.tv_aliases()]
    r.end("done", "Телевизоры: %s", ", ".join(n for n, _ in r.link.tv_names()) or "—", data={"tvs": rows})


def _apps(r: Run, a) -> None:
    names = [x["name"] for x in r.link.apps()]
    r.end("done", "Приложения: %s", ", ".join(names), data={"apps": names})


def _scenes(r: Run, a) -> None:
    names = [x["name"] for x in r.link.rx.scenes()]
    r.end("done", "Сцены: %s", ", ".join(names) or "—", data={"scenes": names})


def _key(r: Run, a) -> None:
    n = a["times"]
    r.press([a["key"]] * n, lambda: r.sent("Нажато на пульте: %s", a["key"] + (f" ×{n}" if n > 1 else "")))


def _set_volume(r: Run, a) -> None:
    want, (was, _) = a["level"], r.link.level()
    if was == want:
        return r.end("nothing", "Громкость уже %s%%.", want)
    try:
        r.link.volume(want)
    except W.ApiError:
        r.fail("Этот ТВ не сообщает громкость: её можно только прибавить или убавить.")
    if was is None:                                          # the Cast level or ADB: nothing is read back here
        return r.sent("Громкость %s%%: отправлено.", want, seconds=1.0)
    undo = ("set_volume", {"level": was})
    # a TV with 15 steps doesn't have every percent: its nearest step counts
    near = round(want * r.link.app.tv_volume_known(r.s)["max"] / 100)

    def there():
        v = r.link.app.tv_volume_known(r.s)
        return bool(v) and v["level"] == near
    r.watch(8.0, there, lambda: r.end("done", "Громкость %s%%.", r.link.level()[0], undo=undo),
            lambda: r.end("sent", "Громкость %s%%: отправлено, но ТВ этого пока не показал.", want, undo=undo))


def _change_volume(r: Run, a) -> None:
    by, (was, _) = a["by"], r.link.level()
    if by == 0:
        return r.end("nothing", "Громкость не изменилась.")
    if was is not None:
        top = r.link.app.tv_volume_known(r.s)["max"]
        if abs(by) * top < 100:                              # less than one step of this TV: one step
            by = (1 if by > 0 else -1) * -(-100 // top)
        want = max(0, min(100, was + by))
        if want == was:
            return r.end("nothing", "Громкость уже %s%%.", was)
        return _set_volume(r, {"level": want})
    if r.s.remote_ready:
        n = max(1, min(20, round(abs(by) / 5)))
        return r.press(["vol_up" if by > 0 else "vol_down"] * n,
                       lambda: r.sent("Громче, нажатий: %s." if by > 0 else "Тише, нажатий: %s.", n))
    if r.link.is_sv:
        r.fail(NO_REMOTE)
    _set_volume(r, {"level": max(0, min(100, r.s.volume + by))})


def _mute(r: Run, a) -> None:
    on, (_, muted) = a["on"], r.link.level()
    if muted is on:
        return r.end("nothing", "Звук уже выключен." if on else "Звук уже включён.")
    if muted is None:                                        # one key does both, and the TV doesn't say which it did
        return r.press(["mute"], lambda: r.sent("Нажата кнопка «Без звука». ТВ не сообщает, включён ли звук."))
    r.press(["mute"], lambda: r.watch(
        4.0, lambda: r.link.level()[1] is on,
        lambda: r.end("done", "Звук выключен." if on else "Звук включён.", undo=("mute", {"on": not on})),
        lambda: r.end("sent", "Нажата кнопка «Без звука», ТВ пока не ответил.")))


def _playback(r: Run, a) -> None:
    s, do = r.s, a["do"]
    if do in ("play", "pause"):
        play = do == "play"
        already = ("nothing", "Уже играет." if play else "Уже на паузе.")
        text = "Играть: отправлено." if play else "Пауза: отправлено."
        undo = ("playback", {"do": "pause" if play else "play"})
        if s.media.slideshow:
            if bool(s.media.slide_paused) is not play:
                return r.end(*already)
            s.media.toggle_slideshow()
            return r.end("done", "Слайд-шоу идёт." if play else "Слайд-шоу на паузе.", undo=undo)
        # play_pause does the opposite of what the TV is doing, and Flingport may know that wrongly:
        # with a remote the one-way key goes, so "pause" never starts the film again
        only_bt = s.bt_connected and not (s.tv_paired or s.adb_ok() or r.link.is_sv)         # it has no such key
        if s.remote_ready and not s.yt_live and not only_bt:
            return r.press([MEDIA_PLAY if play else MEDIA_PAUSE], lambda: r.sent(text, undo=undo))
        if not s.has_media and not s.remote_ready:
            r.fail("Сейчас ничего не играет.")
        if s.has_media and not s.cast_stuck and bool(s.is_playing) is play:
            return r.end(*already)
        s.toggle_play()
        return r.sent(text, undo=undo, seconds=1.5)
    if do == "stop":
        if r.link.is_sv or (s.remote_ready and not s.has_media):
            return r.press(["stop"], lambda: r.sent("Стоп: отправлено."))
        if not s.has_media:
            r.fail("Сейчас ничего не играет.")
        s.stop()
        return r.sent("Стоп: отправлено.", seconds=1.5)
    nxt = do == "next"
    text = "Следующее: отправлено." if nxt else "Предыдущее: отправлено."
    if s.yt_live:
        (s.yt_next if nxt else s.yt_prev)()
    elif s.media.count and s.media.owns_playback:
        (s.media.next if nxt else s.media.prev)()
    else:
        return r.press(["next" if nxt else "prev"], lambda: r.sent(text))
    r.sent(text)


def _seek(r: Run, a) -> None:
    s, n = r.s, a["seconds"]
    if n == 0:
        return r.end("nothing", "Уже здесь.")
    if r.link.is_sv or (s.remote_ready and not s.has_media):             # no position to count from: the remote's key
        k = max(1, min(12, round(abs(n) / 10)))
        return r.press(["ffwd" if n > 0 else "rewind"] * k,
                       lambda: r.sent("Перемотка кнопкой пульта, нажатий: %s. Точное время этот ТВ не сообщает.", k))
    if not s.has_media:
        r.fail("Сейчас ничего не играет.")
    s.seek(n)
    r.sent("Вперёд на %s с: отправлено." if n > 0 else "Назад на %s с: отправлено.", abs(n),
           undo=("seek", {"seconds": -n}), seconds=1.5)


def _open_app(r: Run, a) -> None:
    app = next((x for x in r.link.apps() if same_name(x["name"], a["name"])), None)
    if app is None:
        r.fail("Не знаю приложения «%s» на этом ТВ. Добавьте его плиткой: «+» под приложениями.", a["name"][:60])
    s, pkgs = r.s, {x.get("pkg") for x in r.link.app.R.firetv_apps(app)} - {None, ""}
    r.link.rx.launch(app)
    r.watch(6.0, lambda: bool(s.tv_app) and s.tv_app in pkgs, lambda: r.end("done", "Открыто: %s", app["name"]),
            lambda: r.end("sent", "Открываю: %s. ТВ пока не подтвердил.", app["name"]))


def _open_link(r: Run, a) -> None:
    url, s = public_link(a["url"]), r.s
    if url is None:
        r.fail(BAD_LINK)
    if s.cast_in_flight:
        r.fail("Предыдущая ссылка ещё отправляется. Подождите немного.")
    s.cast(url)
    host = urlsplit(url).hostname
    if r.link.is_sv:
        return r.sent("Ссылка отправлена: %s", host, seconds=2.0)
    r.watch(45.0, lambda: not s.cast_in_flight, lambda: r.end("done", "Ссылка открыта на ТВ: %s", host),
            lambda: r.end("sent", "Ссылка отправлена, ТВ ещё загружает: %s", host))


def _text(r: Run, a) -> None:
    if not (r.s.device and r.s.remote_ready):
        r.fail(NO_REMOTE)
    r.s.tv_text(a["text"], whole=True)
    r.sent("Текст отправлен. Он появится, если на ТВ открыто поле ввода.", seconds=1.5)


def _power(r: Run, a) -> None:
    s, on, rx = r.s, a["on"], r.link.rx
    told = s.tv_paired and s.atv.connected and not r.link.is_sv              # the TV tells its state by itself
    if told and s.tv_on is on:
        return r.end("nothing", "ТВ уже включён." if on else "ТВ уже выключен.")
    if not (rx.tv_on() if on else rx.tv_off()) and not s.last_error:
        r.fail("Этот ТВ не включить по сети." if on else "Этот ТВ не выключается по сети.")
    r.watch(12.0 if told else 1.5, lambda: told and s.tv_on is on,
            lambda: r.end("done", "ТВ включён." if on else "ТВ выключен.", undo=("tv_power", {"on": not on})),
            lambda: r.end("sent", "Включаю ТВ. Он пока не ответил." if on else "Выключаю ТВ. Он пока не ответил."))


def _sleep(r: Run, a) -> None:
    rx, n = r.link.rx, a["minutes"]
    left = rx.sleep_left
    undo = ("sleep_timer", {"minutes": max(1, min(1440, round(left / 60))) if left is not None else 0})
    quiet = bool(r.s.panel_visible())                        # the panel says it itself
    if not n:
        if left is None:
            return r.end("nothing", "Таймер сна не включён.")
        rx.set_sleep(None, quiet=quiet)
        return r.end("done", "Таймер сна отменён.", undo=undo)
    rx.set_sleep(n, quiet=quiet)
    r.end("done", "ТВ выключится через %s мин.", n, undo=undo)


def _dim(r: Run, a) -> None:
    rx, n, was, ip = r.link.rx, a["percent"], r.link.rx.dim_level, r.s.ip
    if n == was:
        return r.end("nothing", "Затемнение уже такое.")
    rx.set_dim(n)
    r.watch(8.0, lambda: rx._dim.get(ip, 0) == n,
            lambda: r.end("done", *(("Затемнение %s%%.", n) if n else ("Затемнение выключено.",)), undo=("dim", {"percent": was})),
            lambda: r.end("sent", "Затемнение отправлено, ТВ пока не ответил."))


def _scene_named(r: Run, name: str) -> dict:
    sc = next((x for x in r.link.rx.scenes() if plain(x["name"]) == plain(name)), None)
    if sc is None:
        r.fail("Сцены «%s» нет. Сцены — в меню «⋯» панели.", name[:60])
    return sc


def _scene(r: Run, a) -> None:
    sc = _scene_named(r, a["name"])
    r.link.rx.run_scene(sc)                                  # goes on by itself, may choose its own TV
    if r.s.last_error:
        return r.end("error", "%s", r.link.tr(r.s.last_error))
    r.end("sent", "Сцена «%s» запущена.", sc["name"])


def _tv_named(r: Run, name: str) -> dict:
    got = [d for n, d in r.link.tv_names() if plain(n) == plain(name)] \
        or [d for n, d in r.link.tv_aliases() if plain(n) == plain(name)]
    if not got:
        r.fail("Телевизора «%s» нет в списке. Найти его: «Выбрать» внизу панели.", name[:60])
    if len(got) > 1:
        r.fail("Телевизоров с именем «%s» несколько. Выберите нужный внизу панели.", name[:60])
    return got[0]


def _select(r: Run, a) -> None:
    s, d, names = r.s, _tv_named(r, a["name"]), r.link.tv_names()
    clean = r.link.app.TA.clean_name
    name, was = clean(d["name"]), clean(s.device["name"]) if s.device else ""
    if d["ip"] == s.ip:
        return r.end("nothing", "«%s» уже выбран.", name)
    undo = ("select_tv", {"name": was}) if sum(plain(n) == plain(was) for n, _ in names) == 1 else None
    s.select_device(d)
    r.cmd.ip = s.ip                                          # the rest of this command is for the new TV

    def up():
        return s.sv.ready if r.link.is_sv else not s.tv_paired or (s.atv.connected and s.atv.host == s.ip)
    r.watch(8.0, up, lambda: r.end("done", "Выбран ТВ «%s».", name, undo=undo),
            lambda: r.end("done", "Выбран ТВ «%s», но он пока не отвечает.", name, undo=undo))


ACTIONS = {a.name: a for a in (
    Action("tv_status", "read", "What the chosen TV is doing: its name, whether it answers and is on, the app, the title "
           "playing, position, volume, sleep timer. null means the TV doesn't report it.", _obj(), _status),
    Action("list_tvs", "read", "The TVs Flingport knows, and which one is chosen.", _obj(), _tvs),
    Action("list_apps", "read", "The apps open_app can open on the chosen TV.", _obj(), _apps),
    Action("list_scenes", "read", "The person's saved scenes (several steps under one name).", _obj(), _scenes),
    Action("press_key", "safe", "Press a key of the TV remote. Nothing tells what is highlighted on the screen, so keep "
           "to short, certain sequences.",
           _obj(key=_one(KEYS, "ok selects, home opens the start screen"), times=_int(1, 20, "how many presses, usually 1")),
           _key),
    Action("set_volume", "safe", "Set the TV's volume.", _obj(level=_int(0, 100, "percent of the TV's maximum")), _set_volume),
    Action("change_volume", "safe", "Make the TV louder or quieter than it is now.",
           _obj(by=_int(-100, 100, "percentage points, negative is quieter; 5 is a small step, 15 a clear one")), _change_volume),
    Action("mute", "safe", "Turn the TV's sound off or on again.", _obj(on={"type": "boolean", "description": "true: no sound"}),
           _mute),
    Action("playback", "safe", "Play, pause, stop, or go to the next or previous item.",
           _obj(do=_one(("play", "pause", "stop", "next", "previous"), "what to do")), _playback),
    Action("seek", "safe", "Jump forward or back in what is playing.",
           _obj(seconds=_int(-3600, 3600, "seconds from the current position, negative is back")), _seek),
    Action("open_app", "safe", "Open an app on the TV by its name (list_apps has the names).",
           _obj(name=_str(80, "the app's name, for example YouTube")), _open_app),
    Action("open_link", "ask", "Play or open a public web link on the TV. Only a link the person gave or one you are sure "
           "exists; never make one up.", _obj(url=_str(MAX_LINK, "http:// or https://")), _open_link),
    Action("type_text", "safe", "Type text into the field that is open on the TV, for example a search field.",
           _obj(text=_str(MAX_TEXT, "the text")), _text),
    Action("tv_power", "safe", "Turn the TV on or off now.", _obj(on={"type": "boolean", "description": "true: on"}), _power),
    Action("sleep_timer", "safe", "Turn the TV off after some minutes; 0 cancels the timer.",
           _obj(minutes=_int(0, 1440, "minutes from now")), _sleep),
    Action("dim", "safe", "Darken the picture with a black layer; 0 is the normal picture.",
           _obj(percent=_int(0, 80, "how dark")), _dim),
    Action("run_scene", "ask", "Run one of the person's saved scenes by its name.", _obj(name=_str(80, "the scene's name")), _scene),
    Action("select_tv", "ask", "Choose another of the known TVs; everything after it goes to that TV.",
           _obj(name=_str(80, "the TV's name from list_tvs")), _select),
)}


# ---------------------------------------------------------------- running them

class Runner:
    """`ask(cmd, question, reply)` shows the person a question and calls reply(True / False) once; with the
    question None it takes it away again. Set by whoever has a window: without it a model's action that
    needs a yes is refused."""

    def __init__(self, link: TvLink, clock=time.monotonic):
        self.link, self.clock = link, clock
        self.ask = None
        self._at: list[float] = []
        self._open: weakref.WeakSet = weakref.WeakSet()

    def command(self, origin: str, words: str = "") -> Command:
        c = Command(origin, words, self.link.s.ip)
        self._open.add(c)
        return c

    def moved(self, old: str, new: str) -> None:
        """The chosen TV got a new address from the router: still the same TV."""
        for c in list(self._open):
            if c.ip == old:
                c.ip = new

    def _question(self, r: Run, a: Action, args: dict) -> str | None:
        """What the person is asked before a model does this; None: no question needed."""
        if a.risk != "ask" or r.cmd.origin == "person":
            return None
        if a.name == "open_link":
            url = public_link(args["url"])
            if url is None:
                r.fail(BAD_LINK)
            return None if url in links_in(r.cmd.words) else r.say("Открыть на ТВ ссылку %s ?", _shown(url))
        if a.name == "select_tv":
            return r.say("Переключиться на ТВ «%s»?", r.link.app.TA.clean_name(_tv_named(r, args["name"])["name"]))
        # a scene may turn the TV off, choose another one, send the open browser tab or the clipboard: the
        # person sees the steps first
        sc = _scene_named(r, args["name"])
        steps = [r.link.rx.step_text(st) for st in sc["steps"]]
        if sc.get("tv") and sc["tv"] != (r.s.device or {}).get("name"):
            steps.insert(0, r.say("Переключиться на ТВ «%s»", r.link.app.TA.clean_name(str(sc["tv"]))))
        return r.say("Запустить сцену «%s»? Шаги: %s", sc["name"], "; ".join(steps))

    def run(self, cmd: Command, name: str, args, done) -> None:
        """done(Result) exactly once, now or later, on this thread."""
        def finish(res: Result):
            cmd.log.append((name, args, res))
            done(res)
        r = Run(self, cmd, finish)
        self._safely(r, name, lambda: self._start(r, name, args))

    @staticmethod
    def _safely(r: Run, name, fn) -> None:
        try:
            fn()
        except ActionError as e:
            r.end("error", "%s", str(e))
        except Exception as e:
            print("command:", name, repr(e), flush=True)
            r.end("error", FAILED)

    def _start(self, r: Run, name, args) -> None:
        a, cmd = ACTIONS.get(name) if isinstance(name, str) else None, r.cmd
        if a is None:
            r.fail("Flingport такого не умеет.")
        try:
            args = check(a.schema, args)
        except ValueError as e:
            r.fail("Неверные данные команды: %s", e)
        cmd.actions += 1
        now = self.clock()
        self._at = [t for t in self._at if now - t < 60]
        if cmd.actions > MAX_ACTIONS or len(self._at) >= PER_MINUTE:
            r.fail("Слишком много действий подряд. Подождите минуту.")
        self._at.append(now)
        if r.stopped():
            return
        if self.link.s.device is None and name not in ("list_tvs", "select_tv"):
            r.fail(NO_TV)
        q = self._question(r, a, args)
        if q is None:
            self._go(r, a, args)
        elif cmd.refused:
            r.end("declined", NO)
        elif self.ask is None:
            r.end("declined", "Нужно ваше согласие, а окна Flingport нет.")
        else:
            self._ask(r, a, args, q)

    def _go(self, r: Run, a: Action, args: dict) -> None:
        if a.risk != "read":
            self.link.s.last_error = None                    # what comes now belongs to this action
        a.run(r, args)

    def _ask(self, r: Run, a: Action, args: dict, q: str) -> None:
        answered = []
        stop = self.clock() + ASK_TIME

        def reply(yes: bool):
            if answered:
                return
            answered.append(yes)
            if r.stopped():
                return
            if yes is not True:
                r.cmd.refused = True
                return r.end("declined", NO)
            self._safely(r, a.name, lambda: self._go(r, a, args))

        def wait():
            if answered:
                return
            if not r.stopped():
                if self.clock() < stop:
                    return self.link.later(TICK, wait)
                r.cmd.refused = True
                r.end("declined", "Ответа не было, ничего не сделано.")
            answered.append(False)
            self.ask(r.cmd, None, None)
        self.ask(r.cmd, q, reply)
        wait()

    def run_all(self, cmd: Command, steps: list[tuple[str, dict]], done) -> None:
        """One after another until one fails; done(list of Results)."""
        out: list[Result] = []

        def got(res):
            out.append(res)
            if res.ok and len(out) < len(steps):
                self.link.later(0, nxt)
            else:
                done(out)

        def nxt():
            self.run(cmd, *steps[len(out)], got)
        nxt()


def runner(app, state) -> Runner:
    """The app's one Runner."""
    if getattr(state, "actions", None) is None:
        app.R.controller(state)                              # tells Runner.moved
        state.actions = Runner(TvLink(app, state))
    return state.actions


def bind(mod) -> None:
    """Called once by fling_app: the English phrases of this module."""
    mod.EN_PHRASES.extend(EN)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


EN = [
    ("Телевизоры: %s", "TVs: %s"), ("Приложения: %s", "Apps: %s"), ("Сцены: %s", "Scenes: %s"),
    ("Нажато на пульте: %s", "Pressed on the remote: %s"), ("Громкость уже %s%%.", "The volume is already %s%%."),
    ("Этот ТВ не сообщает громкость: её можно только прибавить или убавить.",
     "This TV doesn't report its volume: it can only be turned up or down."),
    ("Громкость %s%%: отправлено, но ТВ этого пока не показал.", "Volume %s%%: sent, but the TV hasn't shown it yet."),
    ("Громкость %s%%: отправлено.", "Volume %s%%: sent."), ("Громкость %s%%.", "Volume %s%%."),
    ("Громкость не изменилась.", "The volume stays as it is."),
    ("Громче, нажатий: %s.", "Louder, presses: %s."), ("Тише, нажатий: %s.", "Quieter, presses: %s."),
    ("Звук уже выключен.", "The sound is already off."), ("Звук уже включён.", "The sound is already on."),
    ("Звук выключен.", "Sound off."), ("Звук включён.", "Sound on."),
    ("Нажата кнопка «Без звука». ТВ не сообщает, включён ли звук.",
     "Pressed Mute. The TV doesn't say whether the sound is on."),
    ("Нажата кнопка «Без звука», ТВ пока не ответил.", "Pressed Mute; the TV hasn't answered yet."),
    ("Уже играет.", "Already playing."), ("Уже на паузе.", "Already paused."),
    ("Играть: отправлено.", "Play: sent."), ("Пауза: отправлено.", "Pause: sent."), ("Стоп: отправлено.", "Stop: sent."),
    ("Слайд-шоу идёт.", "The slideshow is running."), ("Слайд-шоу на паузе.", "The slideshow is paused."),
    ("Сейчас ничего не играет.", "Nothing is playing now."),
    ("Следующее: отправлено.", "Next: sent."), ("Предыдущее: отправлено.", "Previous: sent."), ("Уже здесь.", "Already there."),
    ("Перемотка кнопкой пульта, нажатий: %s. Точное время этот ТВ не сообщает.",
     "Skipped with the remote's key, presses: %s. This TV doesn't report the exact time."),
    ("Вперёд на %s с: отправлено.", "Forward %s s: sent."), ("Назад на %s с: отправлено.", "Back %s s: sent."),
    ("Не знаю приложения «%s» на этом ТВ. Добавьте его плиткой: «+» под приложениями.",
     "I don't know an app called “%s” on this TV. Add it as a tile: “+” under the apps."),
    ("Открыто: %s", "Opened: %s"), ("Открываю: %s. ТВ пока не подтвердил.", "Opening %s. The TV hasn't confirmed it yet."),
    (BAD_LINK, "Only an ordinary http:// or https:// link from the internet can be opened."),
    ("Предыдущая ссылка ещё отправляется. Подождите немного.", "The previous link is still being sent. Wait a moment."),
    ("Ссылка отправлена, ТВ ещё загружает: %s", "The link was sent, the TV is still loading it: %s"),
    ("Ссылка отправлена: %s", "Link sent: %s"), ("Ссылка открыта на ТВ: %s", "The link is open on the TV: %s"),
    ("Текст отправлен. Он появится, если на ТВ открыто поле ввода.",
     "The text was sent. It shows up if a text field is open on the TV."),
    ("ТВ уже включён.", "The TV is already on."), ("ТВ уже выключен.", "The TV is already off."),
    ("ТВ включён.", "The TV is on."), ("ТВ выключен.", "The TV is off."),
    ("Этот ТВ не включить по сети.", "This TV can't be turned on over the network."),
    ("Включаю ТВ. Он пока не ответил.", "Turning the TV on. It hasn't answered yet."),
    ("Выключаю ТВ. Он пока не ответил.", "Turning the TV off. It hasn't answered yet."),
    ("Таймер сна не включён.", "The sleep timer isn't on."), ("ТВ выключится через %s мин.", "The TV turns off in %s min."),
    ("Затемнение %s%%.", "Dimmed by %s%%."), ("Затемнение выключено.", "Dimming is off."),
    ("Затемнение уже такое.", "It is dimmed that much already."),
    ("Затемнение отправлено, ТВ пока не ответил.", "Dimming was sent; the TV hasn't answered yet."),
    ("Сцены «%s» нет. Сцены — в меню «⋯» панели.", "There is no scene “%s”. Scenes are in the panel's “⋯” menu."),
    ("Сцена «%s» запущена.", "The scene “%s” has started."),
    ("Телевизора «%s» нет в списке. Найти его: «Выбрать» внизу панели.",
     "The TV “%s” isn't in the list. Find it: “Select” at the bottom of the panel."),
    ("Телевизоров с именем «%s» несколько. Выберите нужный внизу панели.",
     "Several TVs are called “%s”. Choose the right one at the bottom of the panel."),
    ("«%s» уже выбран.", "“%s” is already chosen."),
    ("Выбран ТВ «%s», но он пока не отвечает.", "Chose the TV “%s”, but it doesn't answer yet."),
    ("Выбран ТВ «%s».", "Chose the TV “%s”."),
    (NO_REMOTE, "The remote isn't paired with the TV: “Connect TV…” in the panel."),
    (OTHER_TV, "Another TV was chosen, so the command stopped."),
    ("Слишком много нажатий в одной команде.", "Too many key presses in one command."),
    ("Слишком много действий подряд. Подождите минуту.", "Too many actions in a row. Wait a minute."),
    ("Flingport такого не умеет.", "Flingport can't do that."),
    ("Неверные данные команды: %s", "The command has wrong data: %s"),
    (FAILED, "It didn't work. The details are in Flingport's log."),
    ("Открыть на ТВ ссылку %s ?", "Open this link on the TV: %s ?"), ("Переключиться на ТВ «%s»?", "Switch to the TV “%s”?"),
    ("Переключиться на ТВ «%s»", "Switch to the TV “%s”"),
    ("Запустить сцену «%s»? Шаги: %s", "Run the scene “%s”? Steps: %s"),
    ("Нужно ваше согласие, а окна Flingport нет.", "This needs your yes, and Flingport has no window to ask in."),
    (NO, "You answered no; nothing was done."),
    ("Ответа не было, ничего не сделано.", "There was no answer; nothing was done."), ("Отменено.", "Cancelled."),
]
