# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""An AI that runs on this PC without any other program: llama.cpp's server (MIT) and Qwen3.5-2B (Apache-2.0).

Both are downloaded once, after the person pressed the button that says the size, from fixed versions with
the SHA-256 written here. The processor does the work; no graphics card is needed.

A model this small gets lost in the long way of fling_ai.Brain (look, act, look again, answer). Here it gets
one request: the sentence, the few actions below and `nothing`, and has to choose. Its words are never shown:
the actions say what was done. Nothing that opens a link, types, switches the TV or runs a scene is offered.

The server starts with the first command and ends after IDLE seconds without one, or with Flingport. It listens
on 127.0.0.1 only and wants a key made for that start: other programs and web pages can't use it."""
from __future__ import annotations

import os
import re
import secrets
import shutil
import socket
import threading
import time
import urllib.request
from dataclasses import dataclass

import fling_ai as AI
import fling_phrases as PH
import fling_platform as P
import fling_tools as T

BUILD = "b13051"
_GH = f"https://github.com/ggml-org/llama.cpp/releases/download/{BUILD}/"
ENGINE = {
    True: T.Release(BUILD, _GH + f"llama-{BUILD}-bin-win-cpu-x64.zip", f"llama-{BUILD}-win.zip", 25634401,
                    "fbe67495ef89fa46be8b5134f5bb1ff87fbd55035d9bc3a618bdcb343e9150ac"),
    False: T.Release(BUILD, _GH + f"llama-{BUILD}-bin-ubuntu-x64.tar.gz", f"llama-{BUILD}-linux.tar.gz", 23820733,
                     "352b5b6c525cde33d81b36395f18f72937faa34c0381ad95919f88ac3a69f9d7"),
}[P.IS_WIN]
MODEL = T.Release("3.5", "https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/f6d5376be1edb4d416d56da11e5397a961aca8ae/"
                  "Qwen3.5-2B-Q4_K_M.gguf", "Qwen3.5-2B-Q4_K_M.gguf", 1280835840,
                  "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223")
NAME = "Qwen3.5-2B"
SIZE = ENGINE.size + MODEL.size
START_TIME = 90.0                # s for the server to load the model from a slow disk
ASK_TIME = 60.0                  # s for an answer on a slow processor
IDLE = 300.0
MAX_APPS = 40

USE = ("set_volume", "change_volume", "mute", "playback", "seek", "open_app", "tv_power", "sleep_timer", "dim")
NOTHING = {"name": "nothing", "description": "Do nothing. For everything that is not a request to control this TV: lights, kettle and "
           "other devices, questions, talk, and when the person says NOT to do something.",
           "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}}
SYSTEM = """You turn a person's Russian or English sentence into actions for their TV. Call only the actions the sentence asks for, \
each once. If it isn't about controlling this TV, call nothing.

Apps on the TV: %s.

Examples:
"сделай чуть тише" -> change_volume(by=-10)
"плохо слышно" -> change_volume(by=15)
"выключи телевизор через час" -> sleep_timer(minutes=60), and not tv_power
"назад на минуту" -> seek(seconds=-60)
"вперёд на минуту" -> seek(seconds=60)
"слишком ярко" -> dim(percent=40)
"открой ютуб и поставь громкость 15" -> open_app(name="YouTube"), set_volume(level=15)
"выключи лампу" -> nothing()
"не выключай" -> nothing()
"как дела?" -> nothing()"""


# ---------------------------------------------------------------- on the disk

def root() -> str:
    return os.path.join(T.ROOT, "localai")


def model_path() -> str:
    return os.path.join(root(), MODEL.name)


def engine_path() -> str | None:
    """The server; the Linux archive has a folder of its own in it."""
    name = "llama-server.exe" if P.IS_WIN else "llama-server"
    for d, _, files in os.walk(os.path.join(root(), BUILD)):
        if name in files:
            return os.path.join(d, name)
    return None


def ready() -> bool:
    try:
        return os.path.getsize(model_path()) == MODEL.size and engine_path() is not None
    except OSError:
        return False


@dataclass
class Load:
    """The download under way; Settings looks at it, and may be closed meanwhile."""
    job: T.Job
    before: int = 0              # bytes of the files that are done
    ended: bool = False
    why: str | None = None       # it failed: the reason, Russian

    @property
    def percent(self) -> int:
        return min(99, 100 * (self.before + (self.job.done if self.job.phase == "download" else 0)) // SIZE)


load: Load | None = None


def start_download() -> Load:
    global load
    if load and not load.ended:
        return load
    here = load = Load(T.Job("localai", "install"))

    def work():
        try:
            _download(here)
        except T.Cancelled:
            here.why = "отменено"
        except T.ToolError as e:
            here.why = str(e)
        except Exception as e:                                   # the disk is full, the connection broke
            print("local ai: download:", type(e).__name__, getattr(e, "errno", ""), flush=True)
            here.why = "загрузка прервалась"
        here.ended = True
    threading.Thread(target=work, name="localai-download", daemon=True).start()
    return here


def _download(here: Load) -> None:
    os.makedirs(root(), exist_ok=True)
    have = ENGINE.size if engine_path() else 0
    if shutil.disk_usage(root()).free < SIZE - have + (500 << 20):
        raise T.ToolError("мало места на диске: нужно 2 ГБ")
    if not have:
        part, _ = T._download(ENGINE, here.job)
        new = os.path.join(root(), BUILD + ".new")
        shutil.rmtree(new, ignore_errors=True)
        T._unpack(part, new, here.job)
        shutil.rmtree(os.path.join(root(), BUILD), ignore_errors=True)
        os.replace(new, os.path.join(root(), BUILD))
        os.remove(part)
    here.before = ENGINE.size
    here.job.done = 0
    if not ready():
        part, _ = T._download(MODEL, here.job, MODEL.size)
        os.replace(part, model_path())


def remove() -> None:
    stop()
    shutil.rmtree(root(), ignore_errors=True)


# ---------------------------------------------------------------- the server

_lock = threading.RLock()        # one command at a time
_srv = None                      # (process, address, key)
_timer: threading.Timer | None = None
_closing = False


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _server(stopped) -> tuple[str, str]:
    """Its address and key; starts it if it isn't running. Under _lock."""
    global _srv
    if _srv and _srv[0].poll() is None:
        return _srv[1:]
    exe = engine_path()
    if not exe or not ready():
        raise AI.AiError("local_gone")
    import subprocess
    port, key = _free_port(), secrets.token_urlsafe(24)
    env = {k: v for k, v in os.environ.items() if not k.startswith("LLAMA_")}
    env["LLAMA_API_KEY"] = key                                   # not on the command line, where others can read it
    threads = max(1, min(4, (os.cpu_count() or 2) - 1))
    try:
        p = P.popen([exe, "-m", model_path(), "--host", "127.0.0.1", "--port", str(port), "-t", str(threads), "-c", "4096", "-np", "1",
                     "--jinja", "--temp", "0", "--reasoning-budget", "0", "--offline", "--no-webui", "--no-slots"],
                    cwd=os.path.dirname(exe), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        print("local ai:", type(e).__name__, e.errno, flush=True)
        raise AI.AiError("local_off") from None
    _srv = (p, f"http://127.0.0.1:{port}", key)
    P.die_with_us(p)
    end, web = time.monotonic() + START_TIME, urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while not _closing and not stopped() and p.poll() is None and time.monotonic() < end:
        try:
            with web.open(_srv[1] + "/health", timeout=2):
                return _srv[1:]
        except OSError:
            time.sleep(0.2)
    code = p.poll()
    _end()
    if stopped():
        raise AI.AiError("cancelled")
    print("local ai: the server didn't start:", code, flush=True)
    raise AI.AiError("local_off")


def _end() -> None:
    global _srv
    s, _srv = _srv, None
    if s and s[0].poll() is None:
        s[0].kill()
        try:
            s[0].wait(5)
        except Exception:
            pass


def _later() -> None:
    """Ends the server when nothing is asked for a while."""
    global _timer

    def idle(mine):
        with _lock:
            if _timer is mine[0]:
                _end()
    if _timer:
        _timer.cancel()
    mine: list = []
    _timer = threading.Timer(IDLE, idle, (mine,))
    mine.append(_timer)
    _timer.daemon = True
    _timer.start()


def stop() -> None:
    """At once, also in the middle of an answer."""
    _end()


def close() -> None:
    """Flingport quits."""
    global _closing
    _closing = True
    if load:
        load.job.cancel.set()
    if _timer:
        _timer.cancel()
    _end()


# ---------------------------------------------------------------- what the sentence itself says

_DONT = re.compile(r"(?<!\w)(?:не (?:надо|нужно|стоит|смей|вздумай|(?:вы|в)?ключать|делать|трогать|(?!\w+ть(?!\w))\w+(?:ай|яй|ей|уй|ь|и)(?:те)?)|(?:don t|dont|do not|never) \w+)(?!\w)")
_BACK = re.compile(r"(?<!\w)(?:назад|обратно|верни\w*|отмотай\w*|rewind|back)(?!\w)")
_AHEAD = re.compile(r"(?<!\w)(?:вперед|дальше|перемотай\w*|промотай\w*|пропусти\w*|проскочи\w*|skip|forward|ahead)(?!\w)")
_QUIET = re.compile(r"(?<!\w)(?:по)?(?:тише|quieter)(?!\w)")
_LOUD = re.compile(r"(?<!\w)(?:по)?(?:громче|louder)(?!\w)")
_UNITS = ((PH.HOUR, 3600), (PH.MIN, 60), (PH.SEC, 1))


def times(s: str) -> list[int]:
    """The lengths of time in a tidied sentence, in seconds: also "минут через 40", "минуты на 2"."""
    out = []

    def take(pattern, sec):
        nonlocal s
        for m in re.finditer(pattern, s):
            out.append(sec if isinstance(sec, int) else sec(m))
        s = re.sub(pattern, " | ", s)
    take(r"(?<!\w)(?:полтора часа|an hour and a half)(?!\w)", 5400)
    take(r"(?<!\w)(?:полчаса|пол часа|half an hour|half hour)(?!\w)", 1800)
    take(rf"(?<!\w)(\d+) {PH.HOUR} (?:и |and )?(\d+) {PH.MIN}(?!\w)", lambda m: int(m[1]) * 3600 + int(m[2]) * 60)
    for unit, sec in _UNITS:
        take(rf"(?<!\w)(\d+) {unit}(?!\w)", lambda m: int(m[1]) * sec)
        take(rf"(?<!\w){unit} (?:через |на |in )?(\d+)(?!\w)", lambda m: int(m[1]) * sec)
    take(r"(?<!\w)(?:через|на|in|an) (?:час|hour)(?!\w)", 3600)
    take(r"(?<!\w)(?:минут(?:у|ку|очку)|a minute)(?!\w)", 60)
    return out


def checked(text: str, calls: list[tuple[str, dict]]) -> list[tuple[str, dict]]:
    """A small model mixes up back and ahead, 40 and 60 minutes, "do" and "don't". Where the sentence says it in
    plain words, the words count. Only what the model chose is changed or left out; nothing is added."""
    s = PH.tidy(text)
    if _DONT.search(s):
        return []
    long, out = times(s), []
    back, ahead, quiet, loud = (bool(x.search(s)) for x in (_BACK, _AHEAD, _QUIET, _LOUD))
    later = long and any(n == "sleep_timer" for n, _ in calls)
    for name, args in calls:
        n = next(iter(args.values()), None) if isinstance(args, dict) and len(args) == 1 else None
        number = isinstance(n, (int, float)) and not isinstance(n, bool)
        if name == "seek" and number:
            n = long[0] if len(long) == 1 else abs(n)
            args = {"seconds": -n if back else n if ahead else n if args["seconds"] > 0 else -n} if "seconds" in args else args
        elif name == "sleep_timer" and number:
            if n and not long:
                continue                                         # nobody said when
            if n and len(long) == 1:
                args = {"minutes": max(1, round(long[0] / 60))}
        elif name == "tv_power" and n is False and later:
            continue                                             # later, not now
        elif name == "change_volume" and number and quiet != loud:
            args = {"by": -abs(n) if quiet else abs(n)} if "by" in args else args
        out.append((name, args))
    return out


# ---------------------------------------------------------------- one command

def choose(text: str, apps: list[str], usage: AI.Usage, stopped=lambda: False) -> list[tuple[str, dict]]:
    """The actions the model picks; [] for `nothing`. Blocks."""
    with _lock:
        if stopped():
            raise AI.AiError("cancelled")
        base, key = _server(stopped)
        c = AI.client("local", key, ASK_TIME, base)
        try:
            names = ", ".join(" ".join(a.split())[:40] for a in apps[:MAX_APPS]) or "YouTube"
            r = AI._ask(c, "local", model="local", max_tokens=200, system=SYSTEM % names, tool_choice={"type": "any"},
                        tools=[t for t in AI.tools() if t["name"] in USE] + [NOTHING], messages=[{"role": "user", "content": text[:AI.MAX_TEXT]}])
            content = AI._blocks(r)
        finally:
            c.close()
            _later()
    usage.add(getattr(r, "usage", None))
    if r.stop_reason != "tool_use":                              # half an answer may hold half a call
        raise AI.AiError("cut_off" if r.stop_reason == "max_tokens" else "odd")
    calls = [(b.name, b.input) for b in content if getattr(b, "type", "") == "tool_use"]
    if any(n not in USE for n, _ in calls):                      # `nothing`, alone or beside others: it isn't sure
        return []
    return checked(text, calls)


def run(text: str, act, stopped=lambda: False) -> AI.Answer:
    """As fling_ai.Brain.run. No words: what was done is said by the actions."""
    usage = AI.Usage()
    try:
        got = act("list_apps", {})
        for name, args in choose(text, (got.data or {}).get("apps", []) if got.ok else [], usage, stopped):
            if stopped():
                raise AI.AiError("cancelled")
            res = act(name, args)
            if not res.ok:
                return AI.Answer(res.text, usage)
        return AI.Answer("", usage)
    except AI.AiError as e:
        e.usage = usage
        raise


def test() -> AI.Usage:
    """It starts and turns a sentence into the right action."""
    u = AI.Usage()
    if not any(n in ("change_volume", "set_volume", "mute") for n, _ in choose("сделай потише", [], u)):
        raise AI.AiError("odd", u)
    return u
