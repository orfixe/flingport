# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Running a scene ("turn on, open an app, volume 20 %") and starting one at a time of day.

A step ends when the TV shows that it is done, or stops the scene: every step has a time limit, and
the line that is shown names the step and the reason. Only "Turn on" turns a TV on: a TV that says
it is off stops any step that would wake it (a cast, Home, an app).

One scene runs at a time. One that a person starts takes over from the running one; a scheduled one
waits for it. The runner is one timer and one generator per step, so a stopped scene has nothing
left that could still press a key.

A scene in fling.json: {"name", "steps": [{"do", …}], "tv": the TV's name, "tv_ref": its ids,
"at": "HH:MM" to start it every day}. The step list itself is described in fling_remote (step_text).
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta

from PyQt6.QtCore import QObject, QTimer

import fling_groups as G

F = None          # the fling_app module (bind)
R = None          # fling_remote

# seconds a step may take; the wake-up over the network alone is given 60 (fling_keepawake)
LIMITS = {"wake": 90, "off": 20, "app": 20, "volume": 20, "key": 25, "text": 15, "shot": 45, "live": 10,
          "cast": 135, "cast_tab": 145, "cast_clip": 135}
LOST_S = 12           # a TV that stopped answering is waited for this long
SLEPT_S = 60          # the clock on the wall ran this much ahead of the step's own wait: the PC slept
AGAIN_S = 10          # the TV still says "off" this long after "turn on": asked once more
GRACE_S = 300         # a scheduled scene is still started this late, not later
CHECK_S = 60          # the schedule looks at the clock at least this often (a timer stands still asleep)
AT_RE = re.compile(r"([01]\d|2[0-3]):([0-5]\d)")

PHRASES = [
    ("Сцена «{name}» запущена.", "Scene “{name}” started."),
    ("Сцена «{name}» не найдена.", "Scene “{name}” not found."),
    ("Сцена «{name}» остановлена на шаге {n} ({step}): {why}", "Scene “{name}” stopped at step {n} ({step}): {why}"),
    ("Сцена «{name}» не запущена в {time}: {why}", "Scene “{name}” didn't start at {time}: {why}"),
    ("ТВ «{name}» не найден, сцена не запущена. Нажмите «Найти ТВ».",
     "TV “{name}” wasn't found, the scene didn't run. Click “Find a TV”."),
    ("Сцена «{name}»: шаг {n} из {total}", "Scene “{name}”: step {n} of {total}"),
    ("выбран другой ТВ.", "another TV was selected."),
    ("остановлена вами.", "you stopped it."),
    ("запущена другая сцена.", "another scene was started."),
    ("выполнялась другая сцена.", "another scene was running."),
    ("компьютер спал.", "the computer was asleep."),
    ("ТВ не включился.", "the TV didn't turn on."),
    ("ТВ не выключился.", "the TV didn't turn off."),
    ("ТВ выключен. Чтобы сцена его включала, добавьте шаг «Включить».",
     "the TV is off. For the scene to turn it on, add the “Turn on” step."),
    ("приложение не открылось.", "the app didn't open."),
    ("слишком долго.", "it took too long."),
    ("ТВ не поменял громкость — шаг пропущен.", "the TV didn't change its volume — step skipped."),
    ("Остановить", "Stop"),
    ("Запускать каждый день в", "Start every day at"),
    ("Компьютер должен быть включён, FlingPort — запущен.", "The computer has to be on, with FlingPort running."),
]


def bind(app, remote) -> None:
    global F, R
    F, R = app, remote
    have = {ru for ru, _ in app.EN_PHRASES}
    app.EN_PHRASES.extend(p for p in PHRASES if p[0] not in have)


class Stop(Exception):
    """The scene ends here; the text (translated later) says why."""


def same_scene(a: dict, b: dict) -> bool:
    return a.get("name") == b.get("name") and a.get("steps") == b.get("steps")


# ---------------------------------------------------------------- the runner

class _Run:
    def __init__(self, sc: dict, tv: dict):
        self.sc, self.name, self.ip = sc, sc["name"], tv["ip"]
        self.steps = [st for st in sc.get("steps") or [] if isinstance(st, dict)]
        self.i, self.gen = -1, None
        self.limit_at = self.wall = 0.0
        self.limit_why = "слишком долго."


class Runner(QObject):
    """Lives on fling_remote.Remote (`rx.runner`)."""

    def __init__(self, rx):
        super().__init__(rx)
        self.rx, self.s = rx, rx.s
        self.run: _Run | None = None
        self.last: dict = {}                       # how the last scene ended (status)
        self.t = QTimer(self, singleShot=True)
        self.t.timeout.connect(self._turn)
        self.ended = lambda: None                  # the schedule: another one may start now
        self.wall = time.time                      # replaced by the tests

    # ---- start, stop, what is going on
    def start(self, sc: dict) -> bool:
        s = self.s
        if self.run is not None and same_scene(self.run.sc, sc):
            return True                            # pressed twice: it is running already
        want, tv = sc.get("tv"), s.device
        if want:
            tv = G.find_tv(s.devices, dict(sc.get("tv_ref") or {}, name=want), s.device)
            if tv is None:
                self._say(F.trf("ТВ «{name}» не найден, сцена не запущена. Нажмите «Найти ТВ».", name=want))
                return False
        if tv is None:
            self._say(F.tr("ТВ не выбран. Нажмите «Найти ТВ»."))
            return False
        if self.run is not None:
            self.stop("запущена другая сцена.")
        run = self.run = _Run(sc, tv)
        if not s.panel_visible():
            R.tell(F.trf("Сцена «{name}» запущена.", name=run.name))
        run.gen, run.limit_at = self._switch(tv), time.monotonic() + 20
        if s.ip != tv["ip"]:
            s.select_device(tv)
        run.wall = self.wall()
        self._turn(started=True)
        s.changed.emit()
        return True

    def stop(self, why: str, show=True, note=True):
        """End the scene now. `show`: on the panel too (not for a TV that isn't chosen any more)."""
        run, self.run = self.run, None
        self.t.stop()
        if run is None:
            return
        n = max(0, min(run.i, len(run.steps) - 1))
        step = self.rx.step_text(run.steps[n]) if run.steps else ""
        text = F.trf("Сцена «{name}» остановлена на шаге {n} ({step}): {why}",
                     name=run.name, n=n + 1, step=step, why=F.tr(why))
        self.last = {"name": run.name, "state": "stopped", "step": n + 1, "steps": len(run.steps), "text": text}
        print("scene: stopped at step", n + 1, "of", len(run.steps), run.steps[n].get("do") if run.steps else "", flush=True)
        if show and note:
            self._say(text)
        elif note:
            R.tell(text)
        self.s.changed.emit()
        self.ended()

    def status(self) -> dict | None:
        """For the program that started it (GET /v1/status): running, done or stopped, and where."""
        run = self.run
        if run is None:
            return dict(self.last) or None
        return {"name": run.name, "state": "running", "step": max(1, run.i + 1), "steps": len(run.steps), "text": ""}

    def line(self) -> str:
        st = self.status() if self.run is not None else None
        return F.trf("Сцена «{name}»: шаг {n} из {total}", name=st["name"], n=st["step"], total=st["steps"]) if st else ""

    def _say(self, text: str):
        self.s._set(last_error=text)
        if not self.s.panel_visible():
            R.tell(text)

    # ---- one turn of the timer
    def _turn(self, started=False):
        run = self.run
        if run is None:
            return
        if self.s.ip != run.ip:
            return self.stop("выбран другой ТВ.", show=False)
        if not started and self.wall() - run.wall > SLEPT_S:
            # hours later "turn off" or "open an app" is not what the person wants any more
            return self.stop("компьютер спал.")
        if time.monotonic() > run.limit_at:
            return self.stop(run.limit_why)
        try:
            delay = next(run.gen)
        except StopIteration:
            if self.run is run:
                self._next(run)
            return
        except Stop as e:
            if self.run is run:
                self.stop(str(e))
            return
        except Exception as e:                     # a step must not leave the scene hanging
            print("scene:", repr(e), flush=True)
            if self.run is run:
                self.stop(str(e) or type(e).__name__)
            return
        if self.run is run:
            self._sleep(run, delay)

    def _sleep(self, run, delay: float):
        run.wall = self.wall() + delay
        self.t.start(int(delay * 1000))

    def _next(self, run):
        run.i += 1
        if run.i >= len(run.steps):
            self.run = None
            self.last = {"name": run.name, "state": "done", "step": len(run.steps), "steps": len(run.steps), "text": ""}
            self.s.changed.emit()
            self.ended()
            return
        st = run.steps[run.i]
        do = st.get("do")
        run.limit_why = {"wake": "ТВ не включился.", "off": "ТВ не выключился.",
                         "app": "приложение не открылось."}.get(do, "слишком долго.")
        limit = LIMITS.get(do)
        run.limit_at = time.monotonic() + limit if limit else float("inf")
        fn = getattr(self, "_do_" + str(do), None) if do in STEPS else None
        run.gen = fn(st) if fn else iter(())
        self.s.changed.emit()                      # "step 2 of 4"
        self._sleep(run, 0)

    # ---- what the steps share
    def _heard(self) -> str | None:
        """The error line this step has caused. A Samsung or an LG also says there what it is doing."""
        s = self.s
        e = s.last_error
        if not e:
            return None
        for doing in ("Включаю {name}…", "Отправляю на ТВ: {title}"):
            rx = re.sub(r"\\\{\w+\\\}", ".*", re.escape(F.tr(doing)))
            if re.fullmatch(rx, e, re.S):
                return None
        return e

    def _quiet(self):
        """The line on the panel from before is not this step's."""
        if self.s.last_error:
            self.s._set(last_error=None)

    def _ask(self, fn):
        """fn() on a worker thread; the step goes on with its result (None when it failed)."""
        got = []
        self.s.bg(fn, lambda r, e: got.append(None if e else r), own=True)
        while not got:
            yield 0.1
        return got[0]

    def _switch(self, tv):
        """The scene's TV was just chosen: its remote is given a moment to connect."""
        s, end = self.s, time.monotonic() + 8
        while s.tv_paired and not (s.atv.connected and s.atv.host == s.ip) and time.monotonic() < end:
            yield 0.25

    def _there(self):
        """Before a step that needs the TV: it is on, and it answers."""
        s, end = self.s, time.monotonic() + LOST_S
        while True:
            on = yield from self._is_on()
            if on is False:
                raise Stop("ТВ выключен. Чтобы сцена его включала, добавьте шаг «Включить».")
            if on:
                return
            linked = s.sv.ready if F.SV.is_sv(s.device) else (s.tv_paired and s.atv.connected and s.atv.host == s.ip)
            if linked or s.online.get(s.ip) is not False:
                return
            if time.monotonic() >= end:
                raise Stop("ТВ не отвечает")
            s.check_online()
            yield 0.5

    # ---- the steps
    def _do_wake(self, _st):
        s, rx, ip = self.s, self.rx, self.s.ip
        d, sv = s.device, F.SV.is_sv(s.device)
        self._quiet()
        s.check_online(force=True)
        on = yield from self._is_on()
        if on:
            return
        # what can be woken: a TV whose network card is known, a Roku by its key, a Samsung in the standby
        # FlingPort has just put it into. The others say at once why not
        kind = (d or {}).get("kind")
        can = not sv or kind == "roku" or s.sv.off_lately(ip) or (
            bool(d.get("mac")) and kind not in ("kodi", "dlna", "viera", "miracast"))
        if sv and on is False and not s.sv.off_lately(ip):
            s.sv.power_on()                        # linked in its standby: tv_on() would take that for "on"
        elif rx.tv_on() is False:
            raise Stop(self._heard() or "Этот ТВ не включается по сети")
        if not can:
            raise Stop(self._heard() or "Этот ТВ не включается по сети")
        asked, looked, over_lan, again = time.monotonic(), time.monotonic(), False, False
        gave_up = F.tr("ТВ не включился по сети. Включите его пультом — в следующий раз FlingPort сможет сам.")
        while True:
            yield 0.5
            on = yield from self._is_on()
            if on:
                break
            now = time.monotonic()
            if s.last_error and F.tr(s.last_error) == gave_up:
                raise Stop(s.last_error)
            if now - looked > 4:
                looked = now
                s.check_online(force=True)
            if not sv and not over_lan and s.online.get(ip) is False and not s.adb_ok() and not s.atv.connected:
                over_lan = True                    # it looked reachable a moment ago, but its network is off
                if not rx.wake_box():
                    raise Stop(self._heard() or "ТВ не включился.")
            if on is False and not sv and s.tv_paired and not again and now - asked > AGAIN_S:
                again = True                       # the key went before the session was up, or got lost
                s.atv.set_power(ip, True)
        self._quiet()                              # "the remote doesn't answer" from while it was waking
        yield 1.5

    def _is_on(self):
        """True: the TV says it is on · False: says it is off · None: no answer yet."""
        s, d = self.s, self.s.device
        ip = s.ip
        if not F.SV.is_sv(d):
            if s.tv_paired:
                if s.atv.connected and s.atv.host == ip and s.tv_on is not None:
                    return bool(s.tv_on)
                if not s.adb_ok():
                    return None
            elif not s.adb_ok():
                # a plain Chromecast is on whenever it answers; an Android TV without a remote can't tell
                return True if s.online.get(ip) is True and ip not in s._atv_seen() else None
        elif s.sv.off_lately(ip):
            return False
        got = yield from self._ask(lambda: G.awake(d, s.conf))
        if got == G.UNKNOWN:                       # it answers, and has no word for on or off
            return True if not F.SV.is_sv(d) or s.sv.ready else None
        if got is True and F.SV.is_sv(d) and d.get("kind") in ("samsung", "webos") and not s.sv.ready:
            if s.sv.remote.state in ("off", "error"):
                s.sv.remote.connect_to(d)          # on, but its remote isn't connected yet
            return None
        return got

    def _do_off(self, _st):
        s = self.s
        self._quiet()
        if F.SV.is_sv(s.device) and not s.sv.off_lately(s.ip):
            on = yield from self._ask(lambda d=s.device: G.awake(d, s.conf))
            if on is False:
                return                             # off already
            if G.doubtful(s.device, on):
                raise Stop(F.SV.NT.DOESNT_SAY)
        if self.rx.tv_off(sure=True) is False:
            raise Stop(self._heard() or "Этот ТВ не выключается по сети.")
        yield 1.0
        while not F.SV.is_sv(s.device) and s.tv_paired and s.tv_on is True:
            yield 0.5

    def _do_app(self, st):
        s = self.s
        yield from self._there()
        self._quiet()
        pkg, before, out = st.get("pkg"), s.tv_app, []
        self.rx.launch(st, out.append)
        t0 = time.monotonic()
        while True:
            yield 0.25
            age = time.monotonic() - t0
            if out and out[0] not in (True, None):
                raise Stop(str(out[0]))
            if not out and self._heard():
                raise Stop(self._heard())
            if F.SV.is_sv(s.device):               # tells nothing; an app asked for while the link
                if s.sv.ready and age > 2.5:       # was down is opened once it is back
                    return
            elif not out:                          # ADB is still at it
                continue
            elif age > 2.5 and (out[0] is True or not pkg or not s.tv_app
                                or s.tv_app == pkg or s.tv_app != before):
                return                             # else: the TV still shows what it showed before

    def _do_volume(self, st):
        s, d = self.s, self.s.device
        pct = R.step_num(st, "pct", 20, 0, 100)
        yield from self._there()
        if F.SV.is_sv(d):
            ok = yield from self._ask(lambda: G.set_level(d, s.conf, pct))
            if not ok:
                self._note("ТВ не сообщает громкость — шаг пропущен.")
            return
        s.tva.opened()                             # the panel may be closed: nobody asked the TV yet
        end = time.monotonic() + 6
        while F.tv_volume_known(s) is None and time.monotonic() < end and (s.tv_paired or s.tva.active()):
            yield 0.25
        if s.tva.takes() is True and not s.tva.active():     # the TV behind the box is away: not the box's volume instead
            if s.tva.set_level(pct) is False:
                self._note("Громкость телевизора: ТВ не ответил по сети.")
            yield 1.0
            return
        v = F.tv_volume_known(s)
        if not v:
            if s.tv_paired or s.tva.keys_only() or s.tva.takes():   # the TV behind the box: not the box's own volume
                self._note("ТВ не сообщает громкость — шаг пропущен.")
            else:                                  # a Chromecast or a TV over ADB: State knows the way
                self._quiet()
                s.set_volume(pct)
                yield 1.5
                if self._heard():
                    self._note(self._heard())
            return
        top = int(v["max"])
        want = max(0, min(top, round(top * pct / 100)))
        if s.tva.active():                         # a box: the TV behind it is what is heard
            s.tva.set_level(pct)
        else:
            s.atv.set_volume(s.ip, want)
        end = time.monotonic() + 10
        while time.monotonic() < end:
            yield 0.25
            v = F.tv_volume_known(s)
            if v and abs(v["level"] - want) <= 1:
                yield 0.5
                return
        self._note("ТВ не поменял громкость — шаг пропущен.")

    def _note(self, msg: str):
        """The scene goes on, and the line says what it did without."""
        self._say(self.run.name + ": " + F.tr(msg))

    def _do_key(self, st):
        key = st.get("key")
        if key not in R.K or key in ("power", "sleep", "wakeup"):
            return                                 # a hand-made scene: power is only "Turn on" and "Turn off"
        yield from self._there()
        self._quiet()
        for _ in range(R.step_num(st, "n", 1, 1, 20)):
            self.rx.key(R.K[key])
            yield 0.3                              # the TV drops keys sent faster
        yield 0.2
        if self._heard():
            raise Stop(self._heard())

    def _do_text(self, st):
        if not st.get("text"):
            return
        yield from self._there()
        self._quiet()
        self.s.tv_text(str(st["text"])[:500], whole=True)
        yield 1.0
        if self._heard():
            raise Stop(self._heard())

    def _cast(self, go):
        s = self.s
        yield from self._there()
        self._quiet()
        go()
        t0 = time.monotonic()
        while not s.cast_in_flight and time.monotonic() - t0 < 4:      # the tab is read first
            if self._heard():
                raise Stop(self._heard())
            yield 0.25
        while s.cast_in_flight:
            yield 0.5
        if self._heard():
            raise Stop(self._heard())
        yield 1.0

    def _do_cast(self, st):
        if R.scene_link_ok(st.get("url")):
            yield from self._cast(lambda: self.s.cast(st["url"]))

    def _do_cast_tab(self, _st):
        yield from self._cast(self.s.cast_tab)

    def _do_cast_clip(self, _st):
        yield from self._cast(self.s.cast_clipboard)

    def _do_shot(self, _st):
        yield from self._there()
        self._quiet()
        out = []
        self.s.tv_screenshot(show=False, then=out.append)
        while not out:
            if self._heard():
                raise Stop(self._heard())
            yield 0.25
        if out[0]:
            raise Stop(str(out[0]))

    def _do_live(self, _st):
        yield from self._there()
        F.open_live(self.s)
        yield 1.0

    def _do_wait(self, st):
        end = time.monotonic() + R.step_num(st, "s", 1, 0, 600)
        while (left := end - time.monotonic()) > 0:
            yield min(left, 5)

    def _do_sleep(self, st):
        self._quiet()
        self.rx.set_sleep(R.step_num(st, "min", 30, 1, 1440))
        if self.rx.sleep_at is None:
            raise Stop(self._heard() or F.SV.NT.DOESNT_SAY)
        yield 0.2


STEPS = frozenset(n[4:] for n in vars(Runner) if n.startswith("_do_"))


# ---------------------------------------------------------------- the time of day

def at_of(sc: dict) -> str:
    """"HH:MM" of a scene that starts by itself, "" for the others."""
    at = sc.get("at")
    return at if isinstance(at, str) and AT_RE.fullmatch(at) else ""


def last_time(at: str, now: float) -> float:
    """The latest moment up to `now` when the clock on the wall showed `at`."""
    h, m = map(int, at.split(":"))
    day = datetime.fromtimestamp(now).replace(hour=h, minute=m, second=0, microsecond=0, fold=0)
    t = day.timestamp()
    return t if t <= now else (day - timedelta(days=1)).timestamp()


def due(scenes: list[dict], since: float, now: float) -> list[tuple[dict, float]]:
    """The scenes whose time came after `since`, each once, with that time. The computer may have
    slept for days in between: only the latest time counts."""
    out = [(sc, last_time(at_of(sc), now)) for sc in scenes if at_of(sc)]
    return sorted((x for x in out if x[1] > since), key=lambda x: x[1])


class Schedule(QObject):
    """Starts the scenes that have a time. Asleep across it: started when the computer wakes within
    GRACE_S, otherwise not at all, and said so. A time that passed before FlingPort was started is
    nobody's miss."""

    def __init__(self, runner: Runner, scenes):
        super().__init__(runner)
        self.runner, self.scenes = runner, scenes
        self.now = time.time                       # replaced by the tests
        self.since = self.now()
        self.ran: dict = {}                        # (name, its "HH:MM") → the day it was started: the clock may go back
        self.waiting: list = []                    # (scene, its time): another one is running
        self.t = QTimer(self, singleShot=True)
        self.t.timeout.connect(self.tick)
        runner.ended = lambda: QTimer.singleShot(500, self._go)
        self.arm()

    def arm(self):
        """The timer runs only while some scene has a time."""
        now, times = self.now(), [at_of(sc) for sc in self.scenes() if at_of(sc)]
        if not times:
            self.t.stop()
            self.since = now
            return
        left = min(last_time(at, now + 86400) - now for at in times)
        self.t.start(int(max(0.2, min(left + 0.2, CHECK_S)) * 1000))

    def changed(self):
        """A scene was saved: a time set for a minute ago is tomorrow's."""
        self.since = max(self.since, self.now())
        self.arm()

    def tick(self):
        now = self.now()
        if now < self.since:                       # the clock was set back
            self.since = now
        for sc, at in due(self.scenes(), self.since, now):
            day = datetime.fromtimestamp(at).date()
            key = sc["name"], at_of(sc)              # moved to a later hour of the same day, it starts again
            if self.ran.get(key) == day:
                continue
            self.ran[key] = day
            if now - at > GRACE_S:
                self._missed(sc, "компьютер спал.")
            else:
                self.waiting.append((sc, at))
        self.since = now
        self._go()
        self.arm()

    def _go(self):
        while self.waiting and self.runner.run is None:
            sc, at = self.waiting.pop(0)
            if self.now() - at > GRACE_S:
                self._missed(sc, "выполнялась другая сцена.")
            else:
                self.runner.start(sc)

    def _missed(self, sc, why: str):
        self.runner._say(F.trf("Сцена «{name}» не запущена в {time}: {why}", name=sc["name"], time=at_of(sc), why=F.tr(why)))
