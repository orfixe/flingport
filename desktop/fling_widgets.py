# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Widgets on the panel: MagicMirror² modules in a locked-down web view. This half has no Qt:
packages, records, the files of a widget's page, its storage and the API. The web views are in
fling_widgetui, the network rules in fling_widgetnet.

On the disk (ROOT = <FlingPort's data>/widgets):
    widgets.json          the records, in the order of the cards:
                          {"v":1,"module":"MMM-Name","config":{},"height":0,"hosts":[],
                           "permissions":[],"enabled":true}
    files/<key>/…         the module's own files, as they came
    store/<key>.json      flingport.store of that widget (64 KiB)

A module is untrusted code. Its page has an origin of its own (`origin`), gets only the files
`page_file` gives it, and reaches FlingPort only through `Api.call`, which checks every call
against the record the user approved. node_helper.js is never run."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import stat
import sys
import time
import zipfile
from urllib.parse import unquote, urlsplit

import fling_cardgroups as CG
import fling_conf as CF
import fling_platform as P

ROOT = os.path.join(P.DATA, "widgets")
MAX_ZIP, MAX_UNPACKED, MAX_FILES = 5 << 20, 20 << 20, 200
MAX_STORE, MAX_CONFIG, MAX_CALL = 64 << 10, 64 << 10, 128 << 10
MIN_H, MAX_H = 40, 400
MAX_HOSTS = 32
NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")
PERMISSIONS = ("state", "keys", "volume", "launch", "climate", "climate.set", "sleep", "tools", "agent", "dim")
OWN_ONLY = ("tools", "agent", "dim")      # only for a module that comes with FlingPort, file for file (genuine)
TOOLS = ("screenshot", "input", "settings", "optimize", "reboot", "connect")      # all that "tools" can do
AGENT = ("connect", "install", "start", "refresh", "clean")   # all that "agent" can do, beside dimming to one of DIMS
DIMS = (0, 20, 40, 60, 80)
# what a new user finds in the second window, in this order (start_set): what works on nearly every TV and needs
# nothing set up. The rest is one click away in Settings.
VOLUME_CARDS = ("MMM-FlingPortVolume", "MMM-FlingPortVolStep", "MMM-FlingPortMute")     # for a panel without its volume row
# what "Quick keys" came with in 1.0.0: a set nobody touched gets today's, where "Quieter" gave way to "Home"
KEYS_100 = {"keys": [{"name": "YouTube", "icon": "film", "steps": [{"launch": "https://www.youtube.com/"}]},
                     {"name": "PAUSE", "icon": "play", "steps": [{"key": "PLAY_PAUSE"}]},
                     {"name": "QUIET", "icon": "moon", "steps": [{"quiet": 10}]}]}


def why(e: BaseException) -> str:
    """An error for the log. Most say in their text what they choked on, and a card's settings may hold a
    Wi-Fi password: of those only the kind and the place are written down."""
    if isinstance(e, (OSError, json.JSONDecodeError)):
        return repr(e)
    at, tb = "", e.__traceback__
    while tb is not None:
        at, tb = f" {os.path.basename(tb.tb_frame.f_code.co_filename)}:{tb.tb_lineno}", tb.tb_next
    return type(e).__name__ + at


START_SET = ("MMM-FlingPortNow", "MMM-FlingPortKeys", "MMM-FlingPortSleep")
SLEEP_CARD = "MMM-FlingPortSleep"
AGENT_CARD, DIM_CARD = "MMM-FlingPortAgent", "MMM-FlingPortDim"      # one card up to 1.0.0 (Library._split_dim)
RELEASED_100 = 1798065312.0        # when 1.0.0 was made: an empty list older than that no start set ever filled (left_empty)
MAX_SLEEP = 600                    # minutes, as the "Sleep timer" action


class WidgetError(Exception):
    """A package or a setting that can't be used (Russian text; the UI translates it)."""


class ApiError(Exception):
    """A refused call; the page sees the code: denied · rate · bad · full · unavailable · failed."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def assets() -> str:
    """index.html, runtime/, vendor/ (the shared runtime) and modules/ that come with FlingPort."""
    here = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, "mm")


def good_name(name) -> bool:
    return isinstance(name, str) and bool(NAME_RE.fullmatch(name)) and name[-1] != "."


def key_of(name: str) -> str:
    """The module's folder / file name here: two names that differ only in case are one widget."""
    return "m-" + name.lower()


# FlingPort's own modules were "MMM-Flingport…" up to 0.13.4: the name then → (the name now,
# what folder_digest gives for the folder those versions installed)
OWN_RENAMED = {
    "MMM-FlingportKeys": ("MMM-FlingPortKeys", "a13670c86b51efd05c3572a67186638dce9a18b67a17fa68ec636fc91b7036f6"),
    "MMM-FlingportClimate": ("MMM-FlingPortClimate", "14a6e56e8a6953303599271e5a248d2fdaa5c0bb700f2838884a55dbfdebaec1"),
    "MMM-FlingportAbout": ("MMM-FlingPortAbout", "82bbeb26500f10bbe79a87ba4554d111bc30918ce097f8536a2ef829a492f344"),
    "MMM-FlingportFavorites": ("MMM-FlingPortFavorites",
                               "45466cc7a88db9b67c7f997d9cd358eba235a8b39e4b17c6e4bf211c6972abe5"),
}


def name_now(name: str) -> str:
    """The name FlingPort's own module has today, for the one it had up to 0.13.4 (that exact
    spelling only); any other name as it is."""
    return OWN_RENAMED[name][0] if name in OWN_RENAMED else name


def folder_digest(files: dict[str, bytes]) -> str:
    """One hash of a module's files, names and contents (line ends aside)."""
    rows = sorted(p + "\0" + hashlib.sha256(d.replace(b"\r\n", b"\n")).hexdigest() for p, d in files.items())
    return hashlib.sha256("\n".join(rows).encode("utf-8", "surrogatepass")).hexdigest()


def origin(name: str) -> str:
    """A site of its own per widget (a name that never resolves), so cookies, storage and the
    renderer process are never shared."""
    return "https://w" + hashlib.sha256(name.lower().encode()).hexdigest()[:24] + ".invalid"


_TOO_BIG = "Мини-приложение слишком большое: архив до 5 МБ, распакованный до 20 МБ и 200 файлов."
_BAD_ZIP = "Это не zip-архив, или он повреждён."


def _parts(name: str) -> list[str]:
    """A path in a package → its parts; an error for anything that could leave the folder."""
    bad = WidgetError("В архиве опасные пути, мини-приложение не установлено.")
    n = name.replace("\\", "/")
    if n.startswith("/"):
        raise bad
    parts = [p for p in n.rstrip("/").split("/") if p not in ("", ".")]
    for p in parts:
        # ":" is a drive or a Windows stream; a trailing dot or space is dropped by Windows (".. " is "..")
        if p != p.rstrip(". ") or any(ord(c) < 32 or c in '<>:"|?*' for c in p) or \
                re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", p):
            raise bad
    return parts


def read_package(path: str) -> dict[str, bytes]:
    """{"a/b.js": bytes} of a zip or a folder, within the limits."""
    if path.startswith(("\\\\", "//")):
        raise WidgetError("Мини-приложение из сетевой папки не устанавливается: скопируйте его на этот компьютер.")
    try:
        return _read_folder(path) if os.path.isdir(path) else _read_zip(path)
    except OSError as e:
        raise WidgetError("Не удалось прочитать файл: " + (e.strerror or str(e))) from e


def _put(files: dict, seen: set, parts: list[str], data: bytes) -> None:
    name = "/".join(parts)
    if name.lower() in seen:
        raise WidgetError("В архиве два файла с одним именем, мини-приложение не установлено.")
    seen.add(name.lower())
    files[name] = data


def _read_zip(path: str) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    seen: set[str] = set()
    total = 0
    if os.path.getsize(path) > MAX_ZIP:
        raise WidgetError(_TOO_BIG)
    try:
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()
            if len(infos) > 4 * MAX_FILES or sum(not i.is_dir() for i in infos) > MAX_FILES:
                raise WidgetError(_TOO_BIG)
            for i in infos:
                parts = _parts(i.filename)
                if stat.S_IFMT(i.external_attr >> 16) not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise WidgetError("В архиве есть ссылки на другие файлы, мини-приложение не установлено.")
                if i.is_dir() or not parts:
                    continue
                with z.open(i) as f:                     # counted as it unpacks: the header may lie
                    data = f.read(MAX_UNPACKED - total + 1)
                total += len(data)
                if total > MAX_UNPACKED:
                    raise WidgetError(_TOO_BIG)
                _put(files, seen, parts, data)
    except WidgetError:
        raise
    except Exception as e:                               # BadZipFile, zlib.error, a password, an unknown method…
        raise WidgetError(_BAD_ZIP) from e
    return files


def _read_folder(path: str) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    seen: set[str] = set()
    total = 0
    todo = [(path, [])]
    while todo:
        folder, parts = todo.pop()
        with os.scandir(folder) as it:
            for e in it:
                if e.name in (".git", "node_modules"):   # a checkout: not part of the module
                    continue
                if e.is_symlink() or (hasattr(e, "is_junction") and e.is_junction()):
                    raise WidgetError("В папке есть ссылки на другие файлы, мини-приложение не установлено.")
                here = parts + _parts(e.name)
                if e.is_dir():
                    if len(here) > 12:
                        raise WidgetError(_TOO_BIG)
                    todo.append((e.path, here))
                    continue
                if len(files) >= MAX_FILES:
                    raise WidgetError(_TOO_BIG)
                with open(e.path, "rb") as f:
                    data = f.read(MAX_UNPACKED - total + 1)
                total += len(data)
                if total > MAX_UNPACKED:
                    raise WidgetError(_TOO_BIG)
                _put(files, seen, here, data)
    return files


_REGISTER = re.compile(r"""\bModule\s*\.\s*register\s*\(\s*(["'`])([^"'`\\\r\n]{1,64})\1""")
_COMMENT = re.compile(r"/\*.*?\*/|(?<![:\"'`\\])//[^\n]*", re.S)


class Package:
    """A module read from a zip or a folder, not installed yet."""

    def __init__(self, files: dict[str, bytes]):
        found = {}                                           # folder → the module's name
        for path, data in files.items():
            folder, _, base = path.rpartition("/")
            if not base.endswith(".js") or folder.count("/") > 1 or len(data) > 4 << 20:
                continue
            for m in _REGISTER.finditer(_COMMENT.sub(" ", data.decode("utf-8", "replace"))):
                if m.group(2) == base[:-3] and good_name(m.group(2)):
                    found[folder] = m.group(2)
        if not found:
            raise WidgetError("Здесь нет модуля MagicMirror²: нужен файл «Имя.js» с вызовом Module.register(\"Имя\").")
        depth = min(f.count("/") + bool(f) for f in found)
        tops = [f for f in found if f.count("/") + bool(f) == depth]
        if len(tops) > 1:
            raise WidgetError("В архиве несколько модулей. Добавляйте их по одному.")
        top = tops[0]
        self.name = found[top]
        cut = len(top) + 1 if top else 0
        self.files = {p[cut:]: d for p, d in files.items() if not top or p.startswith(top + "/")}
        self.helper = "node_helper.js" in self.files         # its server part: never run
        try:
            pj = json.loads(self.files.get("package.json", b"{}").decode("utf-8-sig"))
        except (ValueError, RecursionError):
            pj = {}
        pj = pj if isinstance(pj, dict) else {}
        own = pj.get("flingport") if isinstance(pj.get("flingport"), dict) else {}
        self.version = pj["version"][:40] if isinstance(pj.get("version"), str) else ""
        asked = clean_permissions(own.get("permissions"))
        if any(p in OWN_ONLY for p in asked) and not genuine(self.name, self.files):
            asked = [p for p in asked if p not in OWN_ONLY]
        self.permissions = asked
        # suggestions; nothing is allowed by itself
        self.hosts = clean_hosts([*clean_hosts(own.get("hosts")), *find_hosts(self.files)])


def genuine(name: str, files: dict[str, bytes]) -> bool:
    """Is this the module that comes with FlingPort, every file as it is there? Its name says nothing:
    anybody can give a package any name."""
    src = next((p for p in bundled() if os.path.basename(p) == name), None)
    try:
        return src is not None and folder_digest(files) == folder_digest(_read_folder(src))
    except (OSError, WidgetError):
        return False


def clean_permissions(v) -> list[str]:
    return [p for p in PERMISSIONS if isinstance(v, list) and p in v]


def good_host(h) -> bool:
    """A public-looking DNS name: no addresses, no single labels, no local names."""
    if not isinstance(h, str) or len(h) > 253 or not re.fullmatch(
            r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]", h):
        return False
    return not h.endswith((".local", ".localhost", ".invalid", ".internal", ".lan", ".home.arpa", ".onion"))


def clean_hosts(v) -> list[str]:
    out = [h.strip().lower().rstrip(".") for h in v if isinstance(h, str)] if isinstance(v, list) else []
    return [h for h in dict.fromkeys(out) if good_host(h)][:MAX_HOSTS]


def find_hosts(files: dict[str, bytes], config=None) -> list[str]:
    """https hosts named in the module's code, templates and config: suggested to the user."""
    texts = []
    for p, d in files.items():
        if p.endswith((".js", ".mjs", ".njk", ".html", ".css")) and not p.endswith("node_helper.js") and len(d) < 2 << 20:
            t = d.decode("utf-8", "replace")
            texts.append(_COMMENT.sub(" ", t) if p.endswith(("js", "css")) else t)
    if config:
        texts.append(json.dumps(config))
    got = [h for t in texts for h in re.findall(r"https://([A-Za-z0-9.-]+)(?=[/:?#\"'`\s\\)]|$)", t)]
    return [h for h in clean_hosts(got) if h not in ("www.w3.org", "github.com")]


# the module's `defaults`, read without running it

class _Skip(Exception):
    pass


class _Literal:
    """A JavaScript object literal → Python, as far as it is plain data. Values that are code
    (functions, variables) are left out: the module fills them in itself."""

    TOKEN = re.compile(r"""\s*(?:(?P<n>0[xX][0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)"""
                       r"""|(?P<w>[A-Za-z_$][\w$]*)|(?P<s>"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\$]|\\.)*`)"""
                       r"""|(?P<p>\S))""", re.S)

    def __init__(self, text: str, at: int):
        self.t, self.i = text, at

    def peek(self):
        m = self.TOKEN.match(self.t, self.i)
        if not m:
            raise _Skip
        return m.lastgroup, m.group(m.lastgroup), m.end()

    def take(self, want=None):
        k, v, end = self.peek()
        if want is not None and v != want:
            raise _Skip
        self.i = end
        return k, v

    def skip_value(self):
        depth = 0
        while True:
            k, v, end = self.peek()
            if k == "p" and v in "([{":
                depth += 1
            elif k == "p" and v in ")]}":
                if not depth:
                    return
                depth -= 1
            elif k == "p" and v == "," and not depth:
                return
            self.i = end

    def value(self, depth):
        """(True, value), or (False, None) after skipping something that is not plain data."""
        start = self.i
        try:
            if depth > 12:
                raise _Skip
            v = self._sum(depth)
            if self.peek()[1] not in (",", "}", "]"):
                raise _Skip
            return True, v
        except (_Skip, ArithmeticError, ValueError):
            self.i = start
            self.skip_value()
            return False, None

    @staticmethod
    def _numbers(*v):
        if not all(type(x) in (int, float) and abs(x) < 1e15 for x in v):
            raise _Skip

    def _sum(self, depth):
        v = self._product(depth)
        while self.peek()[1] in ("+", "-"):
            op, w = self.take()[1], self._product(depth)
            if not (op == "+" and isinstance(v, str) and isinstance(w, str)):
                self._numbers(v, w)
            v = v + w if op == "+" else v - w
        return v

    def _product(self, depth):
        v = self._one(depth)
        while self.peek()[1] in ("*", "/"):
            op, w = self.take()[1], self._one(depth)
            self._numbers(v, w)
            v = v * w if op == "*" else v / w
        return v

    def _one(self, depth):
        k, v = self.take()
        if k == "n":
            return int(v, 16) if v[:2] in ("0x", "0X") else float(v) if re.search(r"[.eE]", v) else int(v)
        if k == "s":
            return self.string(v)
        if k == "w" and v in ("true", "false", "null"):
            return {"true": True, "false": False, "null": None}[v]
        if v == "-":
            n = self._one(depth)
            self._numbers(n)
            return -n
        if v == "(":
            n = self._sum(depth)
            self.take(")")
            return n
        if v == "[":
            out = []
            while self.peek()[1] != "]":
                ok, x = self.value(depth + 1)
                if not ok:
                    raise _Skip                      # an array with code in it is left out as a whole
                out.append(x)
                if self.peek()[1] == ",":
                    self.take()
            self.take("]")
            return out
        if v == "{":
            return self.object(depth)
        raise _Skip

    @staticmethod
    def string(v: str) -> str:
        table = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "\n": ""}

        def one(m):
            e = m.group(1)
            return chr(int(e[1:], 16)) if e[0] in "ux" and len(e) > 1 else table.get(e, e)
        return re.sub(r"\\(u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|.)", one, v[1:-1], flags=re.S)

    def object(self, depth=0) -> dict:
        """After the opening brace."""
        out = {}
        while self.peek()[1] != "}":
            k, name = self.take()
            if k == "p":
                raise _Skip
            name = self.string(name) if k == "s" else name
            if self.peek()[1] == ":":
                self.take()
                ok, v = self.value(depth + 1)
                if ok:
                    out[name] = v
            else:
                self.skip_value()                    # a method or a shorthand
            if self.peek()[1] == ",":
                self.take()
        self.take("}")
        return out


def find_defaults(source: str) -> dict:
    """The module's `defaults: {…}`, the starting point of its config."""
    text = _COMMENT.sub(" ", source)
    reg = _REGISTER.search(text)
    m = re.compile(r"""(?<![\w$.])["']?defaults["']?\s*:\s*\{""").search(text, reg.end() if reg else 0)
    if not m:
        return {}
    try:
        s = json.dumps(_Literal(text, m.end()).object(), allow_nan=False)
        return json.loads(s) if len(s) < MAX_CONFIG else {}
    except (_Skip, ValueError, RecursionError, OverflowError):
        return {}


def parse_config(text: str) -> dict:
    """The config field in Settings → an object, or a WidgetError that says where it is wrong."""
    def no(_):
        raise ValueError
    if len(text.encode("utf-8", "replace")) > MAX_CONFIG:
        raise WidgetError("Настройки мини-приложения больше 64 КБ.")
    try:
        c = json.loads(text.strip() or "{}", parse_constant=no)
    except json.JSONDecodeError as e:
        raise WidgetError(f"Ошибка в JSON: строка {e.lineno}, символ {e.colno}.") from e
    except (ValueError, RecursionError) as e:
        raise WidgetError("Ошибка в JSON.") from e
    if not isinstance(c, dict):
        raise WidgetError("Настройки мини-приложения должны быть объектом: { … }.")
    return c


def clean_record(r) -> dict | None:
    """Whatever widgets.json holds → a record with every field sane, or None."""
    if not isinstance(r, dict) or not good_name(r.get("module")):
        return None
    h = r.get("height") if type(r.get("height")) is int else 0
    # "auto": FlingPort put the card there, the person never touched it
    # "kept": quick keys the person had made before the remote's own were left out: none of them is (fling_deck.twice)
    return {**{k: True for k in ("auto", "kept") if r.get(k) is True}, "v": 1, "module": r["module"], "config": r["config"] if isinstance(r.get("config"), dict) else {},
            "height": 0 if h <= 0 else max(MIN_H, min(MAX_H, h)), "hosts": clean_hosts(r.get("hosts")),
            "permissions": clean_permissions(r.get("permissions")), "enabled": r.get("enabled") is True,
            **({"back": True} if r.get("back") is True and r.get("enabled") is not True else {})}      # fling_cardgroups.switched


def write_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8",
              errors="surrogatepass") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:                              # an antivirus has it open for a moment
            if attempt == 4:
                raise
            time.sleep(0.05)


class Library:
    """The installed widgets. Used on the Qt thread."""

    def __init__(self, root: str | None = None, drawn=()):
        self.root = root or ROOT
        self.drawn = tuple(drawn)                            # cards FlingPort draws itself: no package, not in "widgets"
        self._drawn_was: dict = {}                           # name → {"on", "at"}, as the file has it
        self.listeners: list = []                            # fn(): the list or a record changed
        self.untouched = False                               # still start_set's list: the user has changed nothing
        self.damaged = self._held = False                    # the list can't be read; it was put aside, as .bad
        self.records = self._with_drawn(self._load())

    def _with_drawn(self, records: list) -> list:
        """The cards that aren't packages, each at its place among the others; first and on until the person says
        otherwise. An older FlingPort reads "widgets" as ever and drops this."""
        for name in self.drawn:
            was = self._drawn_was.get(name)
            was = was if isinstance(was, dict) else {}
            at = was.get("at")
            records.insert(at if type(at) is int and 0 <= at <= len(records) else 0,
                           clean_record({"module": name, "enabled": was.get("on") is not False}))
        return records

    def packages(self) -> list[dict]:
        return [r for r in self.records if r["module"] not in self.drawn]

    @property
    def _file(self) -> str:
        return os.path.join(self.root, "widgets.json")

    def _load(self) -> list[dict]:
        try:
            data = json.loads(CF.read_held(self._file).decode("utf-8", "surrogatepass"))   # as write_json
            rows, self.untouched = data["widgets"], data.get("start") is True
            self._drawn_was = data["drawn"] if isinstance(data.get("drawn"), dict) else {}
            if not isinstance(rows, list):
                raise ValueError("no list")
        except FileNotFoundError:
            self.damaged = os.path.lexists(self._file + ".bad")
            return []
        except OSError as e:                                 # held by another program: it is whole, and not ours to move
            print("widgets.json:", why(e), flush=True)
            self.damaged = self._held = True
            return []
        except Exception as e:
            print("widgets.json:", why(e), flush=True)
            self.damaged = True
            try:                                             # keep what can't be read
                os.replace(self._file, self._file + ".bad")
            except OSError:
                pass
            return []
        out, seen, renamed = [], set(), False
        had = {key_of(r["module"]) for r in map(clean_record, rows) if r}
        for r in map(clean_record, rows):
            if r and self._renamed_own(r):
                renamed = True
            if r:
                self._missing_own(r["module"])
            dim = self._split_dim(r) if r and key_of(DIM_CARD) not in had else None
            if r and self._newer_own(r):
                renamed = True
            if r and key_of(r["module"]) not in seen and os.path.isfile(
                    os.path.join(self.folder(r["module"]), r["module"] + ".js")):
                seen.add(key_of(r["module"]))
                out.append(r)
                if dim:
                    renamed = True
                    out.append(dim)
        if renamed:
            try:                                             # not written: the next start does it again
                self._write(out, start=self.untouched)
            except OSError as e:
                print("widgets.json:", why(e), flush=True)
        return out

    def _renamed_own(self, r: dict) -> bool:
        """FlingPort's own module under the name it had up to 0.13.4: FlingPort does not offer that
        name any more, so nothing would ever update it. If its files are still exactly the ones
        FlingPort put there, they are replaced by today's and the record takes today's name. Its
        config, height, place, storage (the key is the same) and on/off stay; it keeps the sites and
        the access the user approved and gets nothing new. A copy somebody changed, and any other
        module, is left as it is. True if `r` was changed."""
        name, digest = OWN_RENAMED.get(r["module"], (None, None))
        src = next((p for p in bundled() if os.path.basename(p) == name), None) if name else None
        if src is None:
            return False
        try:
            folder = self.folder(name)                       # the old name's too: one key
            if not os.path.isdir(folder) and os.path.isdir(folder + ".old"):
                os.replace(folder + ".old", folder)          # stopped between the two moves of _put
            have = os.listdir(folder)                        # exact names: Windows finds either spelling
            if name + ".js" in have:                         # the files were replaced, the record was not saved
                pkg = Package(_read_folder(folder))
            elif r["module"] + ".js" in have and folder_digest(_read_folder(folder)) == digest:
                pkg = Package(read_package(src))
                if pkg.name == name:
                    self._put(pkg)
            else:
                return False
            if pkg.name != name:
                return False
        except (OSError, WidgetError) as e:
            print("widgets:", r["module"], why(e), flush=True)
            return False
        r["module"] = name
        r["permissions"] = [p for p in r["permissions"] if p in pkg.permissions]
        return True

    def _missing_own(self, name: str) -> None:
        """FlingPort's own card whose files are gone (a cleaner, an antivirus) gets them again: its record,
        with the settings and the place, would be dropped otherwise."""
        folder = self.folder(name)
        if not name.startswith("MMM-FlingPort") or os.path.isdir(folder):
            return
        src = next((p for p in bundled() if os.path.basename(p) == name), None)
        try:
            if src is not None:
                self._put(Package(read_package(src)))
        except (OSError, WidgetError) as e:
            print("widgets:", name, why(e), flush=True)

    def _split_dim(self, r: dict) -> dict | None:
        """Up to 1.0.0 the Fling Agent card dimmed the picture too. Whoever has that card gets the dimming
        card beside it, once: when the old card is replaced by today's (_newer_own)."""
        if r["module"] != AGENT_CARD or "agent" not in r["permissions"]:
            return None
        src = next((p for p in bundled() if os.path.basename(p) == DIM_CARD), None)
        try:
            if src is None or b"flingport.agent.dim" not in _read_folder(self.folder(AGENT_CARD)).get(AGENT_CARD + ".js", b""):
                return None
            pkg = Package(read_package(src))
            self._put(pkg)
        except (OSError, WidgetError) as e:
            print("widgets:", DIM_CARD, why(e), flush=True)
            return None
        if self.untouched:
            r["auto"] = True                                 # it came with the first set, unasked (fling_widgettv.fits)
        return clean_record({"module": DIM_CARD, "permissions": pkg.permissions, "enabled": r["enabled"], "auto": True})

    def _write(self, records: list, start=False) -> None:
        """"emptied": the person took the last card off. An empty list without it is an old FlingPort's."""
        mine = {r["module"]: {"on": r["enabled"], "at": i} for i, r in enumerate(records) if r["module"] in self.drawn}
        records = [r for r in records if r["module"] not in self.drawn]
        self._drawn_was = {**self._drawn_was, **mine}
        write_json(self._file, {"v": 1, "widgets": records, **({"start": True} if start else {}),
                                **({} if records else {"emptied": True}), **({"drawn": self._drawn_was} if self._drawn_was else {})})

    def save(self) -> None:
        self.untouched = self.damaged = False
        if self._held:                                       # never read: a new list doesn't take its place unseen
            self._held = False
            try:
                os.replace(self._file, self._file + ".bad")
            except OSError:
                pass
        try:
            self._write(self.records)
        except OSError as e:
            print("widgets.json:", why(e), flush=True)
        for fn in list(self.listeners):
            fn()

    def folder(self, name: str) -> str:
        return os.path.join(self.root, "files", key_of(name))

    def store_file(self, name: str) -> str:
        return os.path.join(self.root, "store", key_of(name) + ".json")

    def get(self, name: str) -> dict | None:
        return next((r for r in self.records if key_of(r["module"]) == key_of(name)), None)

    def source(self, name: str) -> str:
        """The module's main file as text ("" when it can't be read)."""
        try:
            with open(os.path.join(self.folder(name), name + ".js"), encoding="utf-8", errors="replace") as f:
                return f.read(4 << 20)
        except OSError:
            return ""

    def suggested_hosts(self, name: str) -> list[str]:
        """Hosts the module names in its code and config and may not reach yet."""
        r = self.get(name)
        if not r:
            return []
        try:
            files = _read_folder(self.folder(name))
        except (OSError, WidgetError):
            files = {}
        return [h for h in find_hosts(files, r["config"]) if h not in r["hosts"]]

    def _newer_own(self, r: dict) -> bool:
        """FlingPort's own module that was added by an earlier FlingPort: its files are a copy, so a
        better card in a new FlingPort would never reach whoever already has it. When the one that
        comes with FlingPort has a higher version, its files replace the copy. Config, height, place,
        storage and on/off stay; it keeps the sites and the access the user approved and gets nothing
        new. Other modules are never touched. True if `r` was changed."""
        name = r["module"]
        if not name.startswith("MMM-FlingPort"):
            return False
        src = next((p for p in bundled() if os.path.basename(p) == name), None)
        if src is None:
            return False

        def ver(v: str) -> tuple:
            return tuple(int(x) if x.isdigit() else 0 for x in (v or "0").split(".")[:4])
        try:
            folder = self.folder(name)
            if not os.path.isfile(os.path.join(folder, name + ".js")):
                return False
            new = Package(read_package(src))
            if new.name != name:
                return False
            have = _read_folder(folder)
            # its access needs the very files of this FlingPort (genuine): an older one put back brings its own
            own = any(p in OWN_ONLY for p in r["permissions"]) and folder_digest(have) != folder_digest(new.files)
            if not own and ver(new.version) <= ver(Package(have).version):
                return False
            self._put(new)
        except (OSError, WidgetError) as e:
            print("widgets:", name, why(e), flush=True)
            return False
        kept = [p for p in r["permissions"] if p in new.permissions]
        changed = kept != r["permissions"]
        r["permissions"] = kept
        if r["config"] == KEYS_100:
            r["config"], changed = bundled_start(src, "en").get("config", {}), True
            r["auto"] = True                                 # nobody's own: it stands while it has two keys of use (fling_deck.repeats)
        elif name == "MMM-FlingPortKeys" and r["config"].get("keys"):
            r["kept"] = changed = True                       # a set of the person's own from an earlier FlingPort: shown whole
        print(f"widgets: {name} updated to {new.version}", flush=True)
        return changed

    def install(self, pkg: Package, permissions: list, hosts: list, start: dict | None = None) -> dict:
        """The user has seen `permissions` and `hosts` and said yes. A module that is already here
        is replaced: its config, place and storage stay, the approvals are the new ones. `start`:
        config and height of a module that is new here (bundled_start)."""
        old = self.get(pkg.name)
        first = old or start or {}
        self._put(pkg)
        r = clean_record({"module": pkg.name, "config": first.get("config", {}),
                          "height": first.get("height", 0), "enabled": True,
                          "permissions": [p for p in pkg.permissions if p in permissions], "hosts": list(hosts)})
        if old:
            self.records[self.records.index(old)] = r
        else:
            self.records.append(r)
        self.save()
        return r

    def _put(self, pkg: Package) -> None:
        """The package's files in place of the module's folder: all of them, or the folder as it was."""
        final = self.folder(pkg.name)
        new, aside = final + ".new", final + ".old"
        for d in (new, aside):
            shutil.rmtree(d, ignore_errors=True)
        try:
            for path, data in pkg.files.items():
                p = os.path.join(new, *_parts(path))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as f:
                    f.write(data)
            if os.path.isdir(final):
                os.replace(final, aside)
            os.replace(new, final)
        except OSError as e:
            if os.path.isdir(aside) and not os.path.isdir(final):
                os.replace(aside, final)
            shutil.rmtree(new, ignore_errors=True)
            raise WidgetError("Не удалось записать файлы мини-приложения: " + (e.strerror or str(e))) from e
        shutil.rmtree(aside, ignore_errors=True)

    def update(self, name: str, **kw) -> None:
        r = self.get(name)
        if not r:
            return
        new = clean_record({**r, **kw, "module": r["module"]})
        if new is None or new == r:                  # (what follows makes it the person's own card)
            return                                   # no-op: fill() must not re-enter via save→listeners
        new.pop("auto", None)
        self.records[self.records.index(r)] = new
        self.save()

    def move(self, name: str, step: int) -> None:
        r = self.get(name)
        if r:
            i = self.records.index(r)
            self.records.insert(max(0, min(len(self.records) - 1, i + step)), self.records.pop(i))
            self.save()

    def put_before(self, name: str, before: str | None) -> None:
        """The whole card of `name` right before the card of `before`, or last without one."""
        self._become(CG.moved(self.records, name, before))

    def switch(self, name: str, on: bool) -> None:
        """The whole card of `name` (a module, or a group's id) off, or on again as it was."""
        self._become(CG.switched(self.records, name, on))

    def _become(self, records: list) -> None:
        if records != self.records:
            self.records = records
            self.save()

    def remove(self, name: str) -> None:
        r = self.get(name)
        if not r:
            return
        self.records.remove(r)
        self.save()                                          # the card lets go of the files first
        shutil.rmtree(self.folder(name), ignore_errors=True)
        try:
            os.remove(self.store_file(name))
        except OSError:
            pass


def left_empty(root: str | None = None) -> bool:
    """An empty list from the time before there was a start set (0.13.6 and older): FlingPort had nothing to
    offer then. From 1.1.0 on a list the person emptied says so ("emptied"); 1.0.0 wrote no such mark, so
    a list saved since 1.0.0 is taken for the person's own choice. A list that can't be read is neither."""
    path = os.path.join(root or ROOT, "widgets.json")
    try:
        if os.path.getmtime(path) >= RELEASED_100:
            return False
        data = json.loads(CF.read_held(path).decode("utf-8", "surrogatepass"))
        return data["widgets"] == [] and "emptied" not in data and "start" not in data
    except Exception:
        return False


def _start_records(lib: Library, names) -> list[dict]:
    folders = {os.path.basename(p): p for p in bundled()}
    out = []
    for name in names:
        pkg, start = Package(read_package(folders[name])), bundled_start(folders[name], "en")
        lib._put(pkg)
        out.append(clean_record({"module": name, "config": start.get("config", {}), "height": start.get("height", 0),
                                 "permissions": pkg.permissions, "hosts": [], "enabled": True, "auto": True}))
    return out


def start_set(root: str | None = None) -> bool:
    """The first mini apps, for somebody who has never had a list of them. Whoever has one keeps it,
    one they emptied too: a card taken off stays off. All or nothing: a list is written only once every
    module is there, so a start that was cut short does it again. True: they were added."""
    lib = Library(root)
    if lib.records or os.path.lexists(lib._file) and not left_empty(root) or os.path.lexists(lib._file + ".bad"):
        return False
    lib._write(_start_records(lib, START_SET), start=True)
    return True


def restore_start(lib: Library) -> None:
    """The person asks for the first set again: what is missing of it is added, what is off is switched on,
    in front of the cards they have. Settings of a card that is still here stay."""
    lost = _start_records(lib, [n for n in START_SET if lib.get(n) is None])
    first = {r["module"]: r for r in lost}
    first = [first.get(n) or {**lib.get(n), "enabled": True} for n in START_SET]
    keys = {key_of(n) for n in START_SET}
    lib.records = first + [r for r in lib.records if key_of(r["module"]) not in keys]
    lib.save()


CATALOGS = ("own.json", "catalog.json")          # FlingPort's own, then other people's


def catalog_entries() -> list[dict]:
    """What the catalogs say of the modules that come with FlingPort, in the catalogs' order: the order of the list."""
    return [m for c in CATALOGS for m in load_catalog(os.path.join(assets(), "modules", c))]


def bundled() -> list[str]:
    """Folders of the modules that come with FlingPort, as the catalogs order them; one they don't
    name comes last."""
    d = os.path.join(assets(), "modules")
    place = {m["module"]: i for i, m in enumerate(catalog_entries())}
    try:
        return [os.path.join(d, n) for n in sorted(os.listdir(d), key=lambda n: (place.get(n, len(place)), n.lower()))
                if os.path.isfile(os.path.join(d, n, n + ".js"))]
    except OSError:
        return []


def read_catalog(doc) -> list[dict]:
    """own.json / catalog.json object → module entries. Accepts `v` missing, 1, or 2;
    unknown fields are ignored. [] when the document can't be used."""
    if not isinstance(doc, dict):
        return []
    v = 1 if "v" not in doc else doc["v"]
    if type(v) is not int or v not in (1, 2):
        return []
    modules = doc.get("modules")
    if not isinstance(modules, list):
        return []
    return [m for m in modules if isinstance(m, dict) and good_name(m.get("module"))]


def load_catalog(path: str) -> list[dict]:
    """Read a catalog file (UTF-8); [] if missing, bad JSON, or an unsupported `v`."""
    try:
        with open(path, encoding="utf-8") as f:
            return read_catalog(json.load(f))
    except (OSError, ValueError):
        return []


def bundled_start(path: str, lang: str) -> dict:
    """The settings a bundled module starts with (modules/catalog.json; FlingPort's own: own.json), the hosts it needs and those it
    names but works without; {} for any other folder. Catalog v1 and v2; optional `kind` / `offline` are for the UI only
    (install still takes permissions and hosts from Package + the person's yes)."""
    if path not in bundled():
        return {}
    try:
        own = os.path.basename(path).startswith("MMM-FlingPort")
        catalog = os.path.join(assets(), "modules", "own.json" if own else "catalog.json")
        m = next(x for x in load_catalog(catalog) if x["module"] == os.path.basename(path))
        cfg = m.get("config") if isinstance(m.get("config"), dict) else {}
        picked = cfg.get(lang) if isinstance(cfg.get(lang), dict) else None
        if picked is None:
            picked = cfg.get("en") if isinstance(cfg.get("en"), dict) else {}
        out = {"config": picked, "height": m["height"] if type(m.get("height")) is int else 0,
               "hosts": list(m["hosts"]) if isinstance(m.get("hosts"), list) else [],
               "skip": list(m["hostsNotNeeded"]) if isinstance(m.get("hostsNotNeeded"), list) else []}
        if m.get("kind") in ("miniapp", "module"):
            out["kind"] = m["kind"]
        if type(m.get("offline")) is bool:
            out["offline"] = m["offline"]
        return out
    except (OSError, ValueError, KeyError, StopIteration):
        return {}


_TYPES = {"html": "text/html", "njk": "text/plain", "js": "text/javascript", "mjs": "text/javascript",
          "css": "text/css", "json": "application/json", "svg": "image/svg+xml", "png": "image/png",
          "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp", "ico": "image/x-icon",
          "woff": "font/woff", "woff2": "font/woff2", "ttf": "font/ttf", "otf": "font/otf", "mp3": "audio/mpeg",
          "ogg": "audio/ogg", "wav": "audio/wav", "txt": "text/plain", "md": "text/plain", "xml": "text/xml",
          "csv": "text/csv"}


def policy(hosts: list[str], self_src: str = "'self'") -> str:
    """The page's Content-Security-Policy (mm-runtime's, plus workers and WebRTC off). 'unsafe-eval'
    is for nunjucks, which modules' templates need."""
    own = " ".join([self_src, *("https://" + h for h in hosts if good_host(h))])
    return (f"default-src 'none'; script-src {own} 'unsafe-inline' 'unsafe-eval'; style-src {own} 'unsafe-inline'; "
            f"img-src {own} data: blob:; font-src {own} data:; media-src {own} data: blob:; connect-src {own}; "
            "frame-src 'none'; worker-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; "
            "upgrade-insecure-requests; webrtc 'block'")


def page_file(lib_folder: str, name: str, path: str) -> tuple[str, bytes] | None:
    """(type, bytes) of a path of the widget's origin, or None. Only the runtime page, its
    runtime/ and vendor/, and this module's own files."""
    try:
        parts = [p for p in unquote(path, errors="strict").split("/") if p]      # modules write modules/x//y
        if any(p in (".", "..") or "\\" in p or _parts(p) != [p] for p in parts):
            return None
    except (UnicodeDecodeError, WidgetError):
        return None
    if parts in ([], ["index.html"]):
        base, rel = assets(), ["index.html"]
    elif parts[0] in ("runtime", "vendor") and len(parts) > 1:
        base, rel = assets(), parts
    elif parts[0] == "modules" and len(parts) > 2 and parts[1] == name:
        base, rel = lib_folder, parts[2:]
    else:
        return None
    root = os.path.realpath(base)
    full = os.path.realpath(os.path.join(root, *rel))
    if os.path.commonpath([root, full]) != root or not os.path.isfile(full):
        return None
    with open(full, "rb") as f:
        data = f.read(MAX_UNPACKED)
    return _TYPES.get(full.rsplit(".", 1)[-1].lower(), "application/octet-stream"), data


NO = (403, "Forbidden", {"Content-Type": "text/plain"}, b"")


def file_answer(record: dict, lib_folder: str, path: str, method: str, self_src: str = "'self'"):
    """(status, reason, headers, bytes) for a path of the widget's own origin."""
    got = page_file(lib_folder, record["module"], path) if method in ("GET", "HEAD") else None
    if got is None:
        return 404, "Not Found", {"Content-Type": "text/plain"}, b""
    kind, data = got
    text = kind.startswith("text/") or kind in ("application/json", "image/svg+xml")
    return 200, "OK", {
        "Content-Type": kind + ("; charset=utf-8" if text else ""),
        "Content-Security-Policy": policy(record["hosts"], self_src),
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), display-capture=(), usb=(), serial=(), "
                              "hid=(), bluetooth=(), midi=(), clipboard-read=()"}, data


def may_go_out(record: dict, url: str) -> bool:
    """A request that leaves for the proxy: https to an approved host, the usual port, no login in it."""
    try:
        u = urlsplit(url)
        return u.scheme == "https" and u.port in (None, 443) and u.username is None and u.password is None \
            and good_host(u.hostname) and u.hostname in record["hosts"]
    except ValueError:
        return False


def respond(record: dict, lib_folder: str, url: str, method: str):
    """What the web view does with one request of the widget's page: None lets it out (to the
    proxy), otherwise the answer (status, reason, headers, bytes)."""
    if url.startswith(("data:", "blob:")):
        return None
    home = origin(record["module"])
    if url == home or url.startswith((home + "/", home + "?", home + "#")):
        return file_answer(record, lib_folder, urlsplit(url).path, method)
    return None if may_go_out(record, url) else NO


class Store:
    """flingport.store of one widget: {key: JSON value}, 64 KiB together."""

    def __init__(self, path: str):
        self.path = path
        self._d: dict | None = None

    def _data(self) -> dict:
        if self._d is None:
            self._d = {}
            try:
                with open(self.path, encoding="utf-8", errors="surrogatepass") as f:
                    d = json.load(f)
                self._d = d if isinstance(d, dict) else {}
            except FileNotFoundError:
                pass
            except (OSError, ValueError) as e:
                print("widget store:", why(e), flush=True)
        return self._d

    def get(self, key):
        if not isinstance(key, str):
            raise ApiError("bad")
        return self._data().get(key)

    def set(self, key, value) -> None:
        if not isinstance(key, str) or not 0 < len(key) <= 256:
            raise ApiError("bad")
        d = dict(self._data())
        if value is None:
            d.pop(key, None)
        else:
            d[key] = value
        if len(json.dumps(d, ensure_ascii=False).encode("utf-8", "surrogatepass")) > MAX_STORE:
            raise ApiError("full")
        try:
            write_json(self.path, d)
        except OSError as e:
            print("widget store:", why(e), flush=True)
            raise ApiError("failed") from e
        self._d = d


# flingport.key() names → fling_remote.K; below them Android's own names for the same keys
KEYS = {**{k.upper(): k for k in (
    "power home back up down left right ok vol_up vol_down mute play_pause stop next prev rewind ffwd info ch_up "
    "ch_down guide captions settings input red green yellow blue audio sleep wakeup").split()},
    **{str(d): str(d) for d in range(10)},
    "ENTER": "ok", "SELECT": "ok", "VOLUME_UP": "vol_up", "VOLUME_DOWN": "vol_down", "VOLUME_MUTE": "mute",
    "MEDIA_PLAY_PAUSE": "play_pause", "MEDIA_STOP": "stop", "MEDIA_NEXT": "next", "MEDIA_PREVIOUS": "prev",
    "MEDIA_REWIND": "rewind", "MEDIA_FAST_FORWARD": "ffwd", "CHANNEL_UP": "ch_up", "CHANNEL_DOWN": "ch_down",
    "DPAD_UP": "up", "DPAD_DOWN": "down", "DPAD_LEFT": "left", "DPAD_RIGHT": "right", "DPAD_CENTER": "ok"}


class Rate:
    """At most `n` in any second."""

    def __init__(self, n: int, clock=time.monotonic):
        self.n, self.clock, self.at = n, clock, []

    def take(self) -> None:
        now = self.clock()
        self.at = [t for t in self.at if now - t < 1.0]
        if len(self.at) >= self.n:
            raise ApiError("rate")
        self.at.append(now)


_ADDRESS = re.compile(
    r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])"                                              # IPv4
    r"|(?<![0-9A-Fa-f:-])[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}(?![0-9A-Fa-f:-])"             # MAC
    r"|(?<![0-9A-Za-z:])(?=[0-9A-Fa-f:]*::|(?:[0-9A-Fa-f]{1,4}:){7})[0-9A-Fa-f:]{4,39}(?![0-9A-Za-z:])")   # IPv6


def no_address(text) -> str | None:
    """A name or a title without IP and MAC addresses (a TV added by its address is named after it)."""
    if not isinstance(text, str):
        return None
    if not _ADDRESS.search(text):
        return text[:300]
    return (re.sub(r"\s*[(\[]\s*[)\]]", "", _ADDRESS.sub("", text)).strip(" -·:") or "TV")[:300]


def web_link(url) -> bool:
    """A link a widget may open on the TV: https, a public-looking name, plain characters."""
    if not isinstance(url, str) or len(url) > 2048 or not re.fullmatch(r"https://[A-Za-z0-9\-._~:/?#\[\]@!$&()*+,;=%]+", url):
        return False
    try:
        u = urlsplit(url)
        return u.port in (None, 443) and u.username is None and u.password is None and good_host(u.hostname)
    except ValueError:
        return False


# API that another part of FlingPort answers: method → the permission it needs
CLIMATE = {"climate.get": "climate", "climate.set": "climate.set", "climate.setup": "climate"}
_PROVIDERS: dict[str, object] = {}


def register_provider(namespace: str, provider) -> None:
    """Who answers flingport.<namespace>; "climate" is the one there is. The provider has:
        get(allow_set: bool) -> dict        may block (called on a worker thread)
        set(id: str, change: dict) -> dict  may block (worker thread). To refuse, raise: the
                                            exception's `code` (a short str) goes to the page
        snapshot(allow_set: bool) -> dict   returns at once, Qt thread: the data of the event
        opened() / closed()                 the panel appeared / went, while a widget with the
                                            permission is on it (Qt thread, return at once)
        setup()                             opens FlingPort's own settings for it (Qt thread)
    After new data call fling_widgetui.provider_changed(namespace), from any thread. Permissions
    and the shape of the arguments are checked here, before the provider sees a call; `allow_set`
    says whether the asking widget has climate.set."""
    if namespace != "climate":
        raise ValueError(namespace)
    _PROVIDERS[namespace] = provider


def unregister_provider(namespace: str) -> None:
    _PROVIDERS.pop(namespace, None)


def provider(namespace: str):
    return _PROVIDERS.get(namespace)


def climate_data(record: dict) -> dict:
    """The data of the "climate" event for a widget that has the permission."""
    p = provider("climate")
    return p.snapshot("climate.set" in record["permissions"]) if p else {"configured": False, "sources": []}


class Api:
    """The calls of one widget's page. `app` does them (fling_widgetui.AppLink; a fake in tests):
         state() -> dict · look() -> {lang, theme, motion} · key(name) · volume(n) · launch(url)
         resize(height) · blocked(host) · later(fn, done)  fn() on a worker, done(value, error) here
         sleep() -> {until: epoch ms or None, fired} · set_sleep(minutes)  0 cancels; FlingPort's one sleep timer
         tools() -> {actions, online} · tool(action, done)  done(error or None) once
         agent() -> fling_widgetagent.info · agent_run(action, done) · agent_dim(level, done)  the same done;
         "clean" gives done(None, {ram, disk}) the bytes freed · agent_hours(change, done)  dimming by the hour,
         kept on the TV: {} reads it again
         tv_id() -> a sign of the chosen TV, "" for none (no address in it); a page is `told` of a TV with
         its state, and a press meant for that one is refused ("switched") once another is chosen
    `own`: the page's files are FlingPort's own (genuine); without it nothing of OWN_ONLY is answered."""

    def __init__(self, record: dict, store: Store, app, clock=time.monotonic, own: bool = False):
        self.record, self.store, self.app, self.own = record, store, app, own
        self.told: str | None = None                         # the TV the page knows of
        self.waiting: list = []                              # answers still to come from a TV
        self.tool_calls = Rate(2, clock)
        self.keys, self.writes, self.calls = Rate(20, clock), Rate(20, clock), Rate(200, clock)

    def _need(self, permission: str) -> None:
        if permission not in self.record["permissions"] or permission in OWN_ONLY and not self.own:
            raise ApiError("denied")

    def tv_id(self) -> str | None:
        fn = getattr(self.app, "tv_id", None)
        return fn() if fn else None

    def _tell(self, data: dict) -> dict:
        """`data` of the chosen TV, for the page: from now on its presses are for this one."""
        self.told = self.tv_id()
        return {**data, "tvId": self.told} if self.told else data

    def _same_tv(self) -> None:
        if self.told is not None and self.tv_id() not in (self.told, ""):      # none at all: the app says so itself
            raise ApiError("switched")

    def switched(self) -> None:
        """Another TV is chosen: what the old one is still to answer is no news on this card."""
        waiting, self.waiting = self.waiting, []
        for drop in waiting:
            drop()

    def call(self, method, args_json, reply) -> None:
        """reply(value, code) once; code is None when it worked."""
        said, tell = [], reply

        def reply(value, code):
            if not said:
                said.append(True)
                tell(value, code)
        try:
            self.calls.take()
            if not isinstance(method, str) or not isinstance(args_json, str) or len(args_json) > MAX_CALL:
                raise ApiError("bad")
            try:
                args = json.loads(args_json or "{}", parse_constant=lambda s: None)
            except (ValueError, RecursionError) as e:
                raise ApiError("bad") from e
            if not isinstance(args, dict):
                raise ApiError("bad")
            if method in CLIMATE:
                self._climate(method, args, reply)
                return
            if method == "agent.hours":
                self._hours(args, reply)
                return
            if method in ("agent.run", "agent.dim"):
                self._agent(method, args, reply)
                return
            if method == "volume":
                self._volume(args, reply)
                return
            if method == "tools.run":
                self._tool(args, reply)
                return
            fn = self._METHODS.get(method)
            if fn is None:
                raise ApiError("bad")
            value = fn(self, args)
        except ApiError as e:
            reply(None, e.code)
        except Exception as e:
            print("widget call:", method, why(e), flush=True)
            reply(None, "failed")
        else:
            reply(value, None)

    def _boot(self, a):
        return {"module": self.record["module"], "config": self.record["config"],
                "height": self.record["height"], "tabs": True, **self.app.look()}

    def _menu(self, a):
        """The right button on the page: the card's own menu."""
        self.app.menu()

    def _typing(self, a):
        """A text field of the page has the keyboard, or has it no more (then `kind`: what has it now).
        What is typed is never told."""
        self.app.typing(a.get("on") is True, a.get("kind"))

    def _leave(self, a):
        """Tab went past the page's last control (back: before its first)."""
        self.app.leave(a.get("back") is True)

    def _state(self, a):
        self._need("state")
        self.told = self.tv_id()
        return page_state(self.record, self.app.state(), self.told)

    def _key(self, a):
        self._need("keys")
        name = a.get("key")
        name = KEYS.get(name.upper().removeprefix("KEYCODE_")) if isinstance(name, str) else None
        if name is None:
            raise ApiError("bad")
        self._same_tv()
        self.keys.take()
        self.app.key(name)

    def _volume(self, a, reply):
        self._need("volume")
        v = a.get("level")
        if type(v) not in (int, float) or not math.isfinite(v):
            raise ApiError("bad")
        self._same_tv()
        self.writes.take()
        self.app.volume(max(0, min(100, round(v))), self._once(reply))

    def _launch(self, a):
        self._need("launch")
        if not web_link(a.get("url")):
            raise ApiError("bad")
        self._same_tv()
        self.writes.take()
        self.app.launch(a["url"])

    def _get(self, a):
        return self.store.get(a.get("key"))

    def _set(self, a):
        self.writes.take()
        self.store.set(a.get("key"), a.get("value"))

    def _sleep_get(self, a):
        self._need("sleep")
        return sleep_data(self.app.sleep())

    def _sleep_set(self, a):
        self._need("sleep")
        m = a.get("minutes")
        if type(m) not in (int, float) or not math.isfinite(m) or m != int(m) or not 0 <= m <= MAX_SLEEP:
            raise ApiError("bad")
        if m:                                                # a timer can be cancelled whatever is chosen
            self._same_tv()
        self.writes.take()
        self.app.set_sleep(int(m))
        return sleep_data(self.app.sleep())

    def _tools_get(self, a):
        self._need("tools")
        return self._tell(tools_data(self.app.tools()))

    def _tool(self, a, reply):
        """One of a fixed list, and only what this TV has now. Nothing of the page's goes to the TV."""
        self._need("tools")
        action = a.get("action")
        if not isinstance(action, str) or action not in TOOLS or set(a) != {"action"}:
            raise ApiError("bad")
        self._same_tv()
        if action not in tools_data(self.app.tools())["actions"]:
            raise ApiError("unavailable")
        self.tool_calls.take()
        self.app.tool(action, self._once(reply))

    def _once(self, reply, value=None):
        """The answer of a TV, once: its own, or "switched" when another TV was chosen before it came."""
        said, tv = [], self.tv_id()

        def say(v, code):
            if not said:
                said.append(True)
                if drop in self.waiting:
                    self.waiting.remove(drop)
                reply(v, code)

        def drop():
            say(None, "switched")

        def done(error, got=None):
            if self.tv_id() != tv:
                drop()
                return
            code = getattr(error, "code", None)
            say(None if error else value if got is None else got,
                None if not error else code if code in SAID else "failed")
        self.waiting.append(drop)
        return done

    def _agent_get(self, a):
        self._need("dim" if "dim" in self.record["permissions"] else "agent")
        return self._tell(agent_data(self.app.agent()))

    def _agent(self, method, a, reply):
        """As _tool: one of a fixed list, or one of the five steps of dimming. The dimming card may also put
        the helper there and start it: without it there is nothing to dim with."""
        run = method == "agent.run"
        v = a.get("action" if run else "level")
        dims = "dim" in self.record["permissions"]
        self._need("dim" if dims and (not run or v in ("connect", "install", "start")) else "agent" if run else "dim")
        if len(a) != 1 or not (isinstance(v, str) and v in AGENT if run else type(v) is int and v in DIMS):
            raise ApiError("bad")
        self._same_tv()
        now = self.app.agent() or {}
        if v not in now.get("can", ()) if run else now.get("dims") is not True:
            raise ApiError("unavailable")
        self.tool_calls.take()
        (self.app.agent_run if run else self.app.agent_dim)(v, self._once(reply, True))

    def _hours(self, a, reply):
        """Dimming by the hour, for the "Dimming" card: nothing given: the TV is asked how it is; else any of on, level,
        from and to. The answer comes with the next "agent"."""
        self._need("dim")
        good = {"on": lambda v: type(v) is bool, "level": lambda v: type(v) is int and 1 <= v <= DIMS[-1],
                "from": lambda v: type(v) is int and 0 <= v < 1440}
        good["to"] = good["from"]
        if not all(k in good and good[k](v) for k, v in a.items()):
            raise ApiError("bad")
        self._same_tv()
        if hours_data((self.app.agent() or {}).get("hours")) is None:
            raise ApiError("unavailable")
        if a:
            self.tool_calls.take()
        self.app.agent_hours(a, self._once(reply, True))

    def _resize(self, a):
        h = a.get("height")
        if type(h) not in (int, float) or not math.isfinite(h):
            raise ApiError("bad")
        if not self.record["height"]:
            self.app.resize(max(MIN_H, min(MAX_H, math.ceil(h))))

    def _blocked(self, a):
        h = a.get("host")
        if good_host(h) and h not in self.record["hosts"]:
            self.app.blocked(h)

    _METHODS = {"boot": _boot, "typing": _typing, "leave": _leave, "menu": _menu, "state": _state, "key": _key, "launch": _launch,
                "store.get": _get, "store.set": _set, "resize": _resize, "blocked": _blocked,
                "sleep.get": _sleep_get, "sleep.set": _sleep_set, "tools.get": _tools_get,
                "agent.get": _agent_get}

    def _climate(self, method, a, reply):
        self._need(CLIMATE[method])
        p = provider("climate")
        if p is None:
            if method != "climate.get":
                raise ApiError("unavailable")
            reply(climate_data(self.record), None)
            return
        if method == "climate.setup":
            self.writes.take()
            p.setup()
            reply(None, None)
            return
        if method == "climate.get":
            may_set = "climate.set" in self.record["permissions"]

            def work():
                return p.get(may_set)
        else:
            change = {k: a[k] for k in ("target", "low", "high", "mode") if a.get(k) is not None}
            if not isinstance(a.get("id"), str) or set(change) not in ({"target"}, {"low", "high"}, {"mode"}) or \
                    not all(isinstance(v, str) if k == "mode" else type(v) in (int, float) and math.isfinite(v)
                            for k, v in change.items()):
                raise ApiError("bad")
            self.writes.take()

            def work():
                return p.set(a["id"], change)

        def done(value, error):
            code = getattr(error, "code", None)
            reply(value if error is None else None, None if error is None else
                  code if isinstance(code, str) and re.fullmatch(r"[a-z_]{1,32}", code) else "failed")
        self.app.later(work, done)


SAID = ("overlay", "noway", "bad_hours")      # why a TV refused, as far as a card has words for it


def sleep_data(s) -> dict:
    """The sleep timer as the API gives it: when the TV turns off (epoch ms) or None, and whether the
    last timer has turned it off."""
    s = s if isinstance(s, dict) else {}
    until = s.get("until")
    until = round(until) if type(until) in (int, float) and math.isfinite(until) else None
    return {"until": until, "fired": until is None and s.get("fired") is True}


def tools_data(t) -> dict:
    """What the "TV tools" card may offer on the chosen TV, and whether the TV is there to do it."""
    t = t if isinstance(t, dict) else {}
    name = no_address(t.get("name"))                   # a restart is asked about by name
    return {"actions": [a for a in TOOLS if a in (t.get("actions") or ())], "online": t.get("online") is True,
            **({"name": name} if name else {})}


FACTS = ("ramFree", "ramTotal", "diskFree", "diskTotal", "temp", "rssi", "wired")
AGENT_STATES = ("noadb", "asking", "checking", "missing", "old", "silent", "ok")


def hours_data(h) -> dict | None:
    """Dimming by the hour as the TV told it: {"on", "level", "from", "to": minutes of the TV's day, "skew": how many
    minutes its clock is ahead, 0 for a few}; None: the agent there has no such thing."""
    if not isinstance(h, dict) or any(type(h.get(k)) is not int for k in ("level", "from", "to")):
        return None
    return {"on": h.get("on") is True, **{k: h[k] for k in ("level", "from", "to")}, "skew": h["skew"] if type(h.get("skew")) is int else 0}


def agent_data(d) -> dict:
    """What the "Fling Agent" and "Dimming" cards are told; no addresses."""
    d = d if isinstance(d, dict) else {}
    hours = hours_data(d.get("hours"))
    code, dim = d.get("code"), d.get("dim")
    return {"state": d.get("state") if d.get("state") in AGENT_STATES else "noadb", "code": code if type(code) is int else None,
            "problems": [{"code": str(p["code"]), "detail": no_address(p["detail"]) or ""} for p in d.get("problems") or ()],
            "dim": dim if dim in DIMS else None, "dims": d.get("dims") is True, "busy": d["busy"] if d.get("busy") in ("install", "clean") else "", "online": d.get("online") is not False,
            "again": d.get("again") is True,
            "facts": {k: v for k, v in (d.get("facts") or {}).items() if k in FACTS and type(v) in (int, bool)},
            **({"hours": hours} if hours else {})}


def sleep_moved(was: dict | None, now: dict) -> bool:
    """Is `now` news for a page that was told `was`? The deadline is counted from two clocks, so it
    may differ by a moment from call to call: under two seconds is the same timer."""
    if was is None or was["fired"] != now["fired"] or (was["until"] is None) != (now["until"] is None):
        return True
    return now["until"] is not None and abs(now["until"] - was["until"]) > 2000


def page_state(record: dict, s: dict, tv: str | None = None) -> dict:
    """What the page of `record` is told: keys, levels and links only where it may use them."""
    st, may = public_state(s), record["permissions"]
    if "can" in st:
        c = st["can"]
        st["can"] = {"keys": c["keys"] if "keys" in may else [], "volume": c["volume"] and "volume" in may,
                     "launch": c["launch"] if "launch" in may else False}
    if tv:
        st["tv"]["id"] = tv
        if isinstance(s.get("lasting"), str):    # the same TV after a restart: a sign too, no address
            st["tv"]["key"] = s["lasting"]
    return st


def public_state(s: dict) -> dict:
    """Only the fields of the API, whatever the app put in; no addresses."""
    tv, th = s.get("tv") or {}, s.get("theme") or {}
    v = s.get("volume")
    can, more = s.get("can"), {}
    if isinstance(can, dict):
        more["can"] = {"keys": [k for k in KEYS if k in can.get("keys", ())], "volume": can.get("volume") is True,
                       "launch": "page" if can.get("launch") == "page" else can.get("launch") is True}
    if s.get("told") is True:
        more["told"] = True
    if isinstance(s.get("twice"), list):        # places in config.keys the page doesn't show: the panel has them
        more["twice"] = [i for i in s["twice"] if type(i) is int and 0 <= i < 8]
    snd = s.get("sound")                      # the same volume as its output counts it, and whose it is
    if isinstance(snd, dict) and all(type(snd.get(k)) is int for k in ("level", "max")) and 0 <= snd["level"] <= snd["max"] > 0:
        more["sound"] = {"level": snd["level"], "max": snd["max"], "muted": snd["muted"] if type(snd.get("muted")) is bool else None,
                         "of": no_address(snd.get("of"))}
    return {**more, "tv": {"name": no_address(tv.get("name")), "online": tv.get("online") is True},
            "app": no_address(s.get("app")), "title": no_address(s.get("title")), "playing": s.get("playing") is True,
            "volume": max(0, min(100, round(v))) if type(v) in (int, float) else None,
            "lang": "ru" if s.get("lang") == "ru" else "en",
            "theme": {"dark": th.get("dark") is True, "accent": str(th.get("accent") or "")},
            "motion": s.get("motion") is True}
