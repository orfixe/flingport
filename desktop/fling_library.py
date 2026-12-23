# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The Library window: the folders a person adds, the videos, music and pictures in them, search,
series by season and episode, "Continue watching" and "Recently cast".

fling_media opens it (open_library) and plays what is chosen here; positions, recent casts and
"played to the end" marks are its own (fling.json). This module never writes to, renames or deletes
anything in the person's folders, and nothing comes from the internet: a cover is a picture beside
the file, the one inside it, or a frame if ffmpeg is on this computer already.

Three layers:
- plain functions (episode names, scan_folder_tree, Catalog, continue_rows), no Qt windows;
- Engine: scans on worker threads, one per drive, so a drive that doesn't answer holds up only
  itself; closing the window stops them. What was found is kept in DATA/library.json, which can be
  deleted: the next look through the folders writes it again. The folder list is in fling.json;
- LibraryWindow: list views over the catalog; covers are read only for what is on the screen."""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import stat
import subprocess
import threading
import time
from collections import Counter, OrderedDict

from PyQt6.QtCore import (QAbstractListModel, QEvent, QModelIndex, QObject, QPointF, QRect, QRectF, QSize, Qt,
                          QTimer, pyqtSignal)
from PyQt6.QtGui import (QAction, QColor, QFont, QFontMetrics, QImage, QImageReader, QPainter, QPainterPath, QPen,
                         QPixmap)
from PyQt6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QLineEdit, QListView, QMenu, QPushButton, QStyle,
                             QStyledItemDelegate, QVBoxLayout, QWidget)

INTRO = "Добавьте папки с фильмами, музыкой и фото. FlingPort только читает их и ничего в них не меняет."
BUSY_TIP = "На ТВ сейчас другое видео. Кнопка «На ТВ» заменит его."
CLEAR_INFO = "Исчезнут недавнее, места остановки и отметки о просмотре. Сами файлы останутся на месте."

PHRASES = [
    ("Медиатека…", "Library…"), ("Медиатека", "Library"),
    ("Видеофайлы", "Videos"), ("Сериалы", "Series"), ("Музыка", "Music"), ("Фотографии", "Photos"),
    ("Продолжить просмотр", "Continue watching"), ("Недавно на экране", "Recently cast"),
    ("Добавить в очередь", "Add to queue"), ("Включить отсюда и до конца", "Play from here to the end"),
    ("Следующая серия", "Next episode"),
    ("Сезон {n}", "Season {n}"), ("Серия {n}", "Episode {n}"), ("Спецвыпуски", "Specials"),
    ("Серий: {n}", "Episodes: {n}"), ("Файлов: {n}", "Files: {n}"),
    ("Просматриваю папки… Файлов: {n}", "Looking through the folders… Files: {n}"),
    ("Показаны первые {n} файлов", "Showing the first {n} files"),
    ("Папка недоступна: {name}", "Folder unavailable: {name}"), ("недоступно", "unavailable"),
    ("просмотрено", "watched"),
    ("Здесь пока пусто", "Nothing here yet"),
    (INTRO, "Add folders with films, music and photos. FlingPort only reads them and changes nothing in them."),
    ("Удалить из истории", "Remove from history"),
    ("Очистить историю", "Clear history"), ("Очистить историю просмотра?", "Clear the watch history?"),
    (CLEAR_INFO, "Recent casts, resume positions and watched marks will be gone. The files themselves stay where they are."),
    ("Показать в папке", "Show in folder"),
    (BUSY_TIP, "The TV is playing something else. “To the TV” will replace it."),
]

import fling_media as M  # noqa: E402  (below PHRASES: fling_media reads them while it loads this module)

INDEX = "library.json"            # in FlingPort's data folder
INDEX_VERSION = 1
MAX_FILES = 100_000               # in one folder: a whole system drive must not fill the memory
MAX_DEPTH = 16
SLOW = 6.0                        # s without an answer: the folder is shown as unavailable meanwhile
RECHECK = 15_000                  # ms: has an unavailable folder come back (only while the window is open)
WATCHED = 0.92                    # this far in, an episode is over: the credits
SKIP_DIRS = {"$recycle.bin", "system volume information", "node_modules", "@eadir", "lost+found"}
SKIP_ON_DRIVE = {"windows", "program files", "program files (x86)", "programdata"}
TS_MIN = 1 << 20                  # .ts / .mts under 1 MB are TypeScript, not video
TV_AUDIO = {"wma", "ape", "ac3", "dts"}


# ---------------------------------------------------------------- names

_KINDS: dict[str, str] = {}


def kinds() -> dict[str, str]:
    """extension → video | audio | image | tv (what only the TV's own player can show)"""
    if not _KINDS:
        for e in M.VIDEO | M.AUDIO | M.IMAGE | M.IMAGE_CONVERT | M.TV_PLAYER:
            k = M.media_kind("x." + e)
            if k:
                _KINDS[e] = k
    return _KINDS


def printable(name: str) -> str:
    """A file name as it can be drawn: no control characters, line breaks, direction overrides
    or the stray halves a badly encoded name leaves."""
    if name.isprintable():
        return name
    return "".join(c if c.isprintable() or c == "\u200d" else " " for c in name).strip() or "?"


_JUNK = re.compile(r"(?i)(?<![a-z0-9])(?:2160p|1440p|1080[pi]|720p|576p|480p|4k|uhd|hdr10?|web-?dl|web-?rip|b[dr]-?rip|"
                   r"blu-?ray|dvd-?rip|dvd-?scr|hdtv(?:rip)?|remux|x26[45]|h[ .]?26[45]|hevc|xvid|divx|10bit)(?![a-z0-9])")


def tidy(name: str) -> str:
    """'The.Film.2019.1080p.BluRay.x264' → 'The Film 2019'; a name with nothing else in it stays."""
    s = printable(name)
    m = _JUNK.search(s)
    if m and m.start() > 1:
        s = s[:m.start()]
    if " " not in s.strip():
        s = re.sub(r"[._]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" -–—_.[(")
    return s if any(c.isalnum() for c in s) else printable(name)


_STRONG = (
    re.compile(r"(?<![a-z0-9])s(\d{1,2})[ ._-]*ep?(\d{1,3})(?:[ ._-]*ep?\d{1,3}|-\d{1,3}(?![\dpx]))*(?!\d)", re.I),
    re.compile(r"(?<![\dxх])(\d{1,2})[xх](\d{2,3})(?![\dxх])", re.I),
    re.compile(r"(?:season|сезон)[ ._-]*(\d{1,2})[ ._,-]+(?:episode|ep|серия|эпизод)[ ._-]*(\d{1,3})(?!\d)", re.I),
    re.compile(r"(?<!\d)(\d{1,2})[ ._-]*(?:й[ ._-]*)?(?:season|сезон)[ ._,-]*(\d{1,3})[ ._-]*(?:я[ ._-]*)?"
               r"(?:episode|серия|эпизод)", re.I),
)
_WEAK = (
    re.compile(r"(?<![a-zа-яё0-9])(?:ep?|(?:episode|серия|эпизод)[ ._-]*)(\d{1,3})(?!\d)", re.I),
    re.compile(r"(?<!\d)(\d{1,3})[ ._-]*(?:я[ ._-]*)?(?:серия|эпизод)", re.I),
    re.compile(r"(?<=\S)[ _]-[ _](\d{1,3})(?:v\d)?(?=[ _.\[(]|$)"),        # [Group] Show - 05 [1080p]
)
_LEADING = re.compile(r"(\d{1,3})(?=[ ._)-]|$)")
_SEASON_DIR = re.compile(r"(?i)(?<![a-zа-яё0-9])(?:(?:season|сезон)[ ._-]*(\d{1,2})|s(\d{1,2})|"
                         r"(\d{1,2})[ ._-]*(?:й[ ._-]*)?(?:season|сезон))(?![a-zа-яё0-9])")
_SPECIALS = re.compile(r"(?i)^(?:specials?|спецвыпуски|спешлы)$")


def season_dir(name: str) -> tuple[int, str] | None:
    """'Season 2' → (2, ''), 'Show.S02.1080p' → (2, 'Show'), anything else → None"""
    if _SPECIALS.match(name):
        return 0, ""
    m = _SEASON_DIR.search(name)
    if not m:
        return None
    before = name[:m.start()].strip(" ._-([")
    return int(m[1] or m[2] or m[3]), tidy(before) if before else ""


def parse_episode(name: str, folders: list[str]) -> tuple[str, int, int, str, bool] | None:
    """(show, season, episode, title, sure) from a file name and the folders above it (outermost
    first), None for a film. Not `sure`: only counts when the folder has several of them, since
    'Star Wars Episode 4' alone is a film."""
    stem = re.sub(r"^\s*\[[^\]]*\]\s*", "", os.path.splitext(name)[0])       # [Group]
    seas = season_dir(folders[-1]) if folders else None
    shows = folders[:-1] if seas else folders
    above = (seas[1] if seas else "") or (tidy(shows[-1]) if shows else "")
    for rx in _STRONG:
        m = rx.search(stem)
        if m:
            show, season, ep, sure = stem[:m.start()], int(m[1]), int(m[2]), True
            break
    else:
        for rx in _WEAK:
            m = rx.search(stem)
            if m:
                break
        else:
            m = _LEADING.match(stem) if seas else None
        if not m:
            return None
        show, season, ep, sure = stem[:m.start()], seas[0] if seas else 1, int(m[1]), bool(seas)
    show = tidy(show) if any(c.isalpha() for c in show) else above
    if not show:
        return None
    rest = stem[m.end():]
    junk = _JUNK.search(rest)
    title = tidy(rest[:junk.start()] if junk else rest) if any(c.isalpha() for c in (rest[:junk.start()] if junk else rest)) else ""
    return show, season, ep, title, sure


def show_key(show: str) -> str:
    return " ".join(re.findall(r"\w+", show.casefold())) or show.casefold()


_ART_NAMES = re.compile(r"(?i)^(?:cover|folder|poster|front|movie|fanart|backdrop|banner|logo|clearlogo|landscape|"
                        r"thumb|albumart.*|season\d+-poster|season-all-poster)\d?$")
_ART_BEST = ("poster", "cover", "folder", "front", "movie", "albumart", "thumb", "landscape", "fanart", "backdrop")
_ART_TAIL = re.compile(r"(?i)[-.](?:poster|cover|thumb|fanart|banner|landscape|clearlogo)$")


def split_art(names: list[str]) -> tuple[list[str], list[str]]:
    """(things to play, covers): cover.jpg, folder.jpg, film.jpg beside film.mkv are no photos."""
    ks = kinds()
    stems = {os.path.splitext(n)[0].casefold() for n in names if ks.get(M.ext_of(n)) in ("video", "audio", "tv")}
    files, art = [], []
    for n in names:
        if ks.get(M.ext_of(n)) == "image":
            stem = os.path.splitext(n)[0]
            if stem.casefold() in stems or _ART_TAIL.sub("", stem).casefold() in stems or _ART_NAMES.match(stem):
                art.append(n)
                continue
        files.append(n)
    return files, art


# ---------------------------------------------------------------- looking through a folder

def _hidden(e) -> bool:
    if e.name.startswith("."):
        return True
    if os.name != "nt":
        return False
    try:                                          # from the folder listing itself: no extra disk access
        a = e.stat(follow_symlinks=False).st_file_attributes
    except (OSError, ValueError):
        return True
    return bool(a & stat.FILE_ATTRIBUTE_HIDDEN)


def scan_folder_tree(root: str, alive=lambda: True, beat=lambda n, dirs: None,
                     limit: int = MAX_FILES) -> tuple[str, dict]:
    """→ (how it went, {folder relative to root: (files, covers)}).
    "ok" | "full" (more than `limit` files) | "away" (the folder doesn't open) | "stopped" (alive()
    said no: what was read by then). beat(files so far, folders so far) is called all the time. Links and junctions are not followed, so there are no loops;
    a folder that can't be read is passed over."""
    ks = kinds()
    dirs: dict[str, tuple] = {}
    seen: set = set()
    n = 0
    drive = os.path.dirname(root) == root
    todo = [("", 0)]
    while todo:
        if not alive():
            return "stopped", dirs
        rel, depth = todo.pop()
        here = os.path.join(root, rel) if rel else root
        if os.name != "nt":                       # a bind mount can hold itself
            try:
                st = os.stat(here)
            except OSError:
                if not rel:
                    return "away", {}
                continue
            if (st.st_dev, st.st_ino) in seen:
                continue
            seen.add((st.st_dev, st.st_ino))
        names, subs, art = [], [], []
        try:
            with os.scandir(here) as it:
                for i, e in enumerate(it):
                    if i % 512 == 511:
                        beat(n + len(names), dirs)
                        if not alive():
                            return "stopped", dirs
                    kind = ks.get(M.ext_of(e.name))
                    try:
                        if e.is_dir(follow_symlinks=False):
                            low = e.name.casefold()
                            if (depth < MAX_DEPTH and not M._is_junction(e) and low not in SKIP_DIRS
                                    and not (drive and not rel and low in SKIP_ON_DRIVE) and not _hidden(e)):
                                subs.append(e.name)
                        elif kind and e.is_file() and not M._is_junction(e):
                            if _hidden(e):        # Windows Media Player hides the Folder.jpg it saves
                                if kind == "image" and not e.name.startswith(".") \
                                        and _ART_NAMES.match(os.path.splitext(e.name)[0]):
                                    art.append(e.name)
                            elif kind != "tv" or M.ext_of(e.name) not in ("ts", "mts") \
                                    or e.stat().st_size >= TS_MIN:
                                names.append(e.name)
                    except (OSError, ValueError):
                        continue
        except (OSError, ValueError):
            if not rel or not os.path.isdir(root):          # unplugged on the way
                return "away", {}
            continue
        names.sort(key=M.natural_key)
        files, more = split_art(names)
        if files or more or art:
            dirs[rel] = (tuple(files[:max(0, limit - n)]), tuple(art + more))
            n += len(files)
        beat(n, dirs)
        if n > limit:
            return "full", dirs
        subs.sort(key=M.natural_key, reverse=True)
        todo += [(os.path.join(rel, s) if rel else s, depth + 1) for s in subs]
    return "ok", dirs


def load_index(path: str) -> dict:
    """{root: {"dirs": {rel: (files, covers)}, "full": bool}}; {} for a missing or damaged file."""
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if d["v"] != INDEX_VERSION:
            return {}
        for root, r in d["folders"].items():
            dirs = {}
            for rel, (files, art) in r["dirs"].items():
                if not all(isinstance(n, str) for n in files + art):
                    return {}
                dirs[rel] = (tuple(files), tuple(art))
            out[root] = {"dirs": dirs, "full": bool(r.get("full"))}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {}
    return out


def save_index(path: str, index: dict) -> bool:
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        # ASCII: a file name that isn't valid Unicode still has to go through
        text = json.dumps({"v": INDEX_VERSION, "folders": index}, separators=(",", ":"))
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            f.write(text)
        for attempt in range(5):                  # an antivirus holds a new file for a moment
            try:
                os.replace(tmp, path)
                return True
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.2)
    except OSError as e:
        print("library: the index was not saved:", repr(e), flush=True)
        try:
            os.remove(tmp)
        except OSError:
            pass
    return False


# ---------------------------------------------------------------- the catalog

class Item:
    """One file."""
    __slots__ = ("path", "key", "kind", "title", "folder", "root", "rel", "show", "season", "episode", "find")

    def __init__(self, root, rel, name, kind, folder):
        self.path = os.path.join(root, rel, name) if rel else os.path.join(root, name)
        self.key = os.path.normcase(self.path)     # the same as fling_media.resume_key
        self.kind, self.root, self.rel, self.folder = kind, root, rel, folder
        stem = os.path.splitext(name)[0]
        self.title = tidy(stem) if kind in ("video", "tv") else printable(stem)
        self.show, self.season, self.episode = None, 0, 0
        self.find = f"{name} {folder}".casefold()


class Show:
    __slots__ = ("key", "name", "episodes", "seasons")

    def __init__(self, key, name):
        self.key, self.name, self.episodes, self.seasons = key, name, [], []

    def after(self, item: Item) -> Item | None:
        """The next episode; a second copy of the same one is not the next."""
        at = (item.season, item.episode)
        return next((e for e in self.episodes if (e.season, e.episode) > at), None) if item.season else None


def folder_items(root: str, rel: str, files) -> list[Item]:
    ks = kinds()
    base = os.path.basename(root.rstrip("\\/")) or root
    parts = [base] + (rel.split(os.sep) if rel else [])
    label = " / ".join(printable(p) for p in parts[1:][-2:]) or printable(base)
    out, maybe = [], []
    for name in files:
        ext = M.ext_of(name)
        kind = ks.get(ext)
        if kind is None:                          # an index from a build that knew more formats
            continue
        it = Item(root, rel, name, "tvaudio" if ext in TV_AUDIO else kind, label)
        out.append(it)
        if it.kind in ("video", "tv"):
            if len(parts) > 1 and tidy(parts[-1]) == it.title:       # Films/Film/Film.mkv: "Films" says more
                it.folder = " / ".join(printable(p) for p in parts[:-1][-2:])
            ep = parse_episode(name, parts)
            if ep:
                maybe.append((it, ep))
    many = Counter(show_key(ep[0]) for _, ep in maybe)
    for it, (show, season, ep, title, sure) in maybe:
        if sure or many[show_key(show)] > 1:
            it.show, it.season, it.episode, it.title = show, season, ep, title
            it.find += " " + show.casefold()
    return out


class Catalog:
    """Everything found, sorted, as the window shows it. Built on a worker thread; `cache` keeps the
    items of folders whose files are the same, so a second look costs little."""

    def __init__(self, index: dict, roots: list[str], cache: dict | None = None):
        cache = {} if cache is None else cache
        self.videos: list[Item] = []
        self.music: list[Item] = []
        self.photos: list[Item] = []
        self.by_key: dict[str, Item] = {}
        self.art: dict[tuple, tuple] = {}
        self.full = any(index.get(r, {}).get("full") for r in roots)
        shows: dict[str, Show] = {}
        fresh, done = {}, set()
        for root in roots:
            for rel, (files, art) in index.get(root, {}).get("dirs", {}).items():
                where = os.path.normcase(os.path.join(root, rel) if rel else root)
                if where in done:                 # a folder inside another added one
                    continue
                done.add(where)
                self.art[root, rel] = art
                hit = cache.get((root, rel))
                items = hit[1] if hit and hit[0] == files else folder_items(root, rel, files)
                fresh[root, rel] = (files, items)
                for it in items:
                    self.by_key[it.key] = it
                    if it.show:
                        k = show_key(it.show)
                        if k not in shows:
                            shows[k] = Show(k, it.show)
                        shows[k].episodes.append(it)
                    else:
                        (self.music if it.kind in ("audio", "tvaudio") else
                         self.photos if it.kind == "image" else self.videos).append(it)
        cache.clear()
        cache.update(fresh)
        self.videos.sort(key=lambda i: M.natural_key(i.title))
        for s in shows.values():
            s.episodes.sort(key=lambda i: (i.season == 0, i.season, i.episode, i.path))   # specials last
            s.seasons = sorted({i.season for i in s.episodes}, key=lambda n: (n == 0, n))
        self.shows: dict[str, Show] = dict(sorted(shows.items(), key=lambda kv: M.natural_key(kv[1].name)))
        self.count = len(self.by_key)

    def show_of(self, it: Item) -> Show | None:
        return self.shows.get(show_key(it.show)) if it.show else None

    def search(self, text: str) -> tuple[list, list, list, list]:
        """(shows, videos and episodes, music, photos) with every word of `text` in the name or folder."""
        words = text.casefold().split()

        def hit(s):
            return all(w in s for w in words)
        shows = [s for s in self.shows.values() if hit(s.name.casefold())]
        named = {s.key for s in shows}
        eps = [e for s in self.shows.values() if s.key not in named for e in s.episodes if hit(e.find)]
        return (shows, [i for i in self.videos if hit(i.find)] + eps, [i for i in self.music if hit(i.find)],
                [i for i in self.photos if hit(i.find)])


# ---------------------------------------------------------------- history

class Entry:
    """A row of "Continue watching" or "Recently cast"."""
    __slots__ = ("src", "key", "item", "title", "sub", "progress", "start", "history", "keys", "badge")

    def __init__(self, src, key, item=None, title="", sub="", progress=0.0, start=None, history=None, keys=(), badge=""):
        self.src, self.key, self.item, self.title, self.sub = src, key, item, title, sub
        self.progress, self.start, self.history, self.keys = progress, start, history, tuple(keys) or (key,)
        self.badge = badge


def _position(v) -> tuple[float, float, float] | None:
    try:
        pos, dur, at = float(v[0]), float(v[1]), float(v[2]) if len(v) > 2 else 0.0
    except (TypeError, ValueError, IndexError, KeyError):
        return None
    return (pos, dur, at) if 0 < pos < dur else None


def progress_of(conf: dict, key: str) -> float:
    book = conf.get("positions")
    p = _position(book.get(key)) if isinstance(book, dict) else None
    return p[0] / p[1] if p else 0.0


def episode_name(it: Item, show: Show | None, with_show=True) -> str:
    """'Show · Season 1 · Episode 3'; the season is left out where there is only one."""
    bits = [it.show] if with_show else []
    if it.season == 0:
        bits.append(M._t("Спецвыпуски"))
    elif show is None or len(show.seasons) > 1:
        bits.append(M._t("Сезон {n}", n=it.season))
    bits.append(M._t("Серия {n}", n=it.episode))
    return " · ".join(bits)


def continue_rows(conf: dict, cat: Catalog, limit: int = 24) -> list[Entry]:
    """What was left in the middle, latest first; of a series only its latest episode, or the one
    after it when that was watched to the end."""
    book = conf.get("positions") if isinstance(conf.get("positions"), dict) else {}
    seen = conf.get("seen") if isinstance(conf.get("seen"), dict) else {}
    clock = M.F.clock
    names = {}
    for h in history(conf):
        names.setdefault(M.resume_key(h["src"]), h)
    marks = {}                                    # key → (when, position or None)
    for k, at in seen.items():
        if isinstance(at, (int, float)):
            marks[k] = (at, None)
    for k, v in book.items():
        p = _position(v)
        if p and p[2] >= marks.get(k, (0, None))[0]:
            marks[k] = (p[2], p)
    out, shown = [], set()
    for k, (_at, p) in sorted(marks.items(), key=lambda kv: -kv[1][0]):
        if len(out) >= limit:
            break
        it = cat.by_key.get(k)
        show = cat.show_of(it) if it else None
        over = p is None or p[0] / p[1] >= WATCHED
        keys = [k]
        if show is not None:
            if show.key in shown:
                continue
            shown.add(show.key)
            keys = [e.key for e in show.episodes]
            if over:
                nxt = show.after(it)
                if nxt is not None:
                    out.append(Entry(nxt.path, nxt.key, nxt, nxt.show, episode_name(nxt, show, False),
                                     keys=keys, badge=M._t("Следующая серия")))
                continue
        if over:
            continue
        left = f"{clock(p[0])} / {clock(p[1])}"
        h = names.get(k)
        if show is not None:
            out.append(Entry(it.path, k, it, it.show, episode_name(it, show, False) + " · " + left, p[0] / p[1], p[0], h, keys))
        elif k.startswith("yt:"):
            url = h["src"] if h else "https://www.youtube.com/watch?v=" + k[3:]
            out.append(Entry(url, k, None, (h or {}).get("title") or url, "YouTube · " + left, p[0] / p[1], p[0], h))
        elif M.is_web(k):
            out.append(Entry(k if h is None else h["src"], k, None, (h or {}).get("title") or k,
                             f"{M.F.host_of(k)} · {left}", p[0] / p[1], p[0], h))
        else:
            src = it.path if it else h["src"] if h else k
            out.append(Entry(src, k, it, it.title if it else tidy(M.pretty_title(src)), left, p[0] / p[1], p[0], h))
    return out


def history(conf: dict) -> list[dict]:
    h = conf.get("history")
    return [x for x in h if isinstance(x, dict) and isinstance(x.get("src"), str) and x["src"]] if isinstance(h, list) else []


def recent_rows(conf: dict, cat: Catalog) -> list[Entry]:
    out = []
    for h in history(conf):
        src = h["src"]
        web = M.is_web(src)
        key = M.resume_key(src)
        it = None if web else cat.by_key.get(key)
        sub = {"folder": M._t("папка"), "playlist": M._t("плейлист"), "slideshow": M._t("слайд-шоу")}.get(
            h.get("kind")) or (M.F.host_of(src) if web else it.folder if it else
                               printable(os.path.basename(os.path.dirname(src))) or M._t("файл"))
        out.append(Entry(src, key, it, printable(str(h.get("title") or src)), sub, progress_of(conf, key), None, h))
    return out


def forget(media, keys) -> None:
    """These things out of recent casts, resume positions and watched marks."""
    keys = set(keys)
    c = media.conf
    c["history"] = [h for h in history(c) if M.resume_key(h["src"]) not in keys]
    for name in ("positions", "seen"):
        if isinstance(c.get(name), dict):
            c[name] = {k: v for k, v in c[name].items() if k not in keys}
    media._save()
    media.state.changed.emit()


def forget_all(media) -> None:
    media.conf.pop("positions", None)
    media.conf.pop("seen", None)
    media.clear_history()


# ---------------------------------------------------------------- covers

COVER_FILE_MAX = 40 << 20
EMBEDDED_MAX = 16 << 20
_RECALL = 0x1000 | 0x40000 | 0x400000             # offline, recall on open, recall on data access


def on_disk(path: str) -> int:
    """The size of a regular file that is really here, else 0. A OneDrive file that is only in the
    cloud would be downloaded by reading it: its cover isn't worth that."""
    try:
        st = os.stat(path)
    except (OSError, ValueError):
        return 0
    if not stat.S_ISREG(st.st_mode) or getattr(st, "st_file_attributes", 0) & _RECALL:
        return 0
    return st.st_size


def _scaled(r: QImageReader, side: int) -> QImage | None:
    r.setAutoTransform(True)
    size = r.size()
    if size.isValid() and max(size.width(), size.height()) > side * 2:
        size.scale(side * 2, side * 2, Qt.AspectRatioMode.KeepAspectRatio)
        r.setScaledSize(size)
    img = r.read()
    if img.isNull():
        return None
    if max(img.width(), img.height()) > side:
        img = img.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return img


def read_picture(path: str, side: int) -> QImage | None:
    if not 0 < on_disk(path) <= COVER_FILE_MAX:
        return None
    r = QImageReader(path)
    r.setDecideFormatFromContent(True)
    return _scaled(r, side)


def decode_picture(data: bytes, side: int) -> QImage | None:
    from PyQt6.QtCore import QBuffer, QByteArray
    raw = QByteArray(data)
    buf = QBuffer(raw)
    buf.open(QBuffer.OpenModeFlag.ReadOnly)
    return _scaled(QImageReader(buf), side)


def _id3_cover(f) -> bytes | None:
    head = f.read(10)
    if len(head) < 10 or head[:3] != b"ID3" or head[3] not in (2, 3, 4):
        return None

    def safe(b):
        return (b[0] & 127) << 21 | (b[1] & 127) << 14 | (b[2] & 127) << 7 | b[3] & 127
    ver, flags, size = head[3], head[5], safe(head[6:10])
    data = f.read(min(size, EMBEDDED_MAX))
    if flags & 0x80 and ver < 4:
        data = data.replace(b"\xff\x00", b"\xff")
    at = 0
    if flags & 0x40 and ver > 2 and len(data) > 4:
        at = safe(data[:4]) if ver == 4 else int.from_bytes(data[:4], "big") + 4
    hl, idl = (6, 3) if ver == 2 else (10, 4)
    while at + hl <= len(data):
        fid, raw = data[at:at + idl], data[at + idl:at + (6 if ver == 2 else 8)]
        n = safe(raw) if ver == 4 else int.from_bytes(raw, "big")
        body = data[at + hl:at + hl + n]
        if not fid.strip(b"\0") or n <= 0:
            return None
        if fid in (b"APIC", b"PIC"):
            if ver == 4 and data[at + 9] & 2:                # unsynchronised frame
                body = body.replace(b"\xff\x00", b"\xff")
            if ver == 4 and data[at + 9] & 1:                # its length once more in front
                body = body[4:]
            for sig in (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF8", b"RIFF", b"BM"):
                i = body[:600].find(sig)                      # after the type and a description
                if i >= 0:
                    return body[i:]
            return None
        at += hl + n
    return None


def _flac_picture(b: bytes) -> bytes | None:
    try:
        at = 4
        for _ in range(2):                                    # the type and the description
            at += 4 + int.from_bytes(b[at:at + 4], "big")
        at += 16
        n = int.from_bytes(b[at:at + 4], "big")
        return b[at + 4:at + 4 + n] or None
    except IndexError:
        return None


def _flac_cover(f) -> bytes | None:
    if f.read(4) != b"fLaC":
        return None
    for _ in range(128):
        h = f.read(4)
        if len(h) < 4:
            return None
        n = int.from_bytes(h[1:], "big")
        if h[0] & 127 == 6 and n <= EMBEDDED_MAX:
            return _flac_picture(f.read(n))
        if h[0] & 128:
            return None
        f.seek(n, 1)
    return None


def _ogg_cover(f) -> bytes | None:
    data = f.read(2 << 20)
    i = data.upper().find(b"METADATA_BLOCK_PICTURE=")
    if i < 0:
        return None
    # the comment runs over Ogg pages: put their bodies together first
    at, body = 0, bytearray()
    while data[at:at + 4] == b"OggS" and at + 27 <= len(data):
        segs = data[at + 27:at + 27 + data[at + 26]]
        start = at + 27 + len(segs)
        body += data[start:start + sum(segs)]
        at = start + sum(segs)
    i = bytes(body).upper().find(b"METADATA_BLOCK_PICTURE=")
    if i < 4:
        return None
    n = int.from_bytes(body[i - 4:i], "little")
    try:
        return _flac_picture(base64.b64decode(bytes(body[i + 23:i + n]) + b"=="))
    except ValueError:
        return None


def _mp4_cover(f, size: int) -> bytes | None:
    def find(kind, at, end):
        for _ in range(4096):
            if at + 8 > end:
                return None
            f.seek(at)
            h = f.read(16)
            if len(h) < 8:
                return None
            n, head = int.from_bytes(h[:4], "big"), 8
            if n == 1 and len(h) == 16:
                n, head = int.from_bytes(h[8:], "big"), 16
            elif n == 0:
                n = end - at
            if n < head:
                return None
            if h[4:8] == kind:
                return at + head, min(end, at + n)
            at += n
        return None
    box = (0, size)
    for kind in (b"moov", b"udta", b"meta", b"ilst", b"covr", b"data"):
        box = find(kind, *box)
        if box is None:
            return None
        if kind == b"meta":
            box = (box[0] + 4, box[1])
    n = box[1] - box[0] - 8
    if not 0 < n <= EMBEDDED_MAX:
        return None
    f.seek(box[0] + 8)
    return f.read(n)


def embedded_cover(path: str) -> bytes | None:
    ext = M.ext_of(path)
    size = on_disk(path)
    if not size:
        return None
    try:
        with open(path, "rb") as f:
            if ext in ("mp3", "aac"):
                return _id3_cover(f)
            if ext == "flac":
                return _flac_cover(f)
            if ext in ("ogg", "oga", "opus"):
                return _ogg_cover(f)
            if ext in ("m4a", "mp4", "m4v", "mov"):
                return _mp4_cover(f, size)
    except (OSError, ValueError, MemoryError):
        pass
    return None


def find_ffmpeg() -> str | None:
    """ffmpeg if it is here already (from the Catalog or installed by hand); never downloaded for this."""
    own = os.path.join(M.F.DATA, "ffmpeg", "bin", "ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if os.path.isfile(own):
        return own
    p = shutil.which("ffmpeg")
    return p if p and os.path.isabs(p) else None      # not one lying in the current folder


def video_frame(exe: str, path: str, alive=lambda: True) -> str | None:
    """A frame one minute in (or an early one, of a short clip) as a JPEG in the temp folder."""
    if not on_disk(path):
        return None
    out = M._tmp_name(path, ".frame.jpg")
    if os.path.isfile(out):
        return out if os.path.getsize(out) else None
    part = f"{out}.{threading.get_ident()}.jpg"
    for at in ("60", "2", "0"):
        # only local files: a playlist called .mp4 must not make ffmpeg open its links
        cmd = [exe, "-v", "error", "-nostdin", "-y", "-protocol_whitelist", "file", "-threads", "1", "-ss", at,
               "-i", "file:" + path, "-an", "-sn", "-frames:v", "1", "-vf", "scale=480:-2", "-f", "image2", part]
        try:
            p = M.F.P.popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return None
        end = time.monotonic() + 15
        while p.poll() is None and alive() and time.monotonic() < end:
            time.sleep(0.03)
        if p.poll() is None:
            p.kill()
            p.wait()
            break
        if os.path.isfile(part) and os.path.getsize(part):
            os.replace(part, out)
            return out
    try:
        os.remove(part)
    except OSError:
        pass
    if alive():                                       # no frame in it: don't try again at every scroll
        try:
            open(out, "wb").close()
        except OSError:
            pass
    return None


def cover_files(cat: Catalog, it: Item) -> list[str]:
    """Pictures beside the file, the best first: named like it, then the folder's own; for an
    episode also the ones of the folder above the season."""
    here = cat.art.get((it.root, it.rel), ())
    stem = M.pretty_title(it.path).casefold()
    own = [a for a in here if _ART_TAIL.sub("", M.pretty_title(a)).casefold() == stem]
    folder = os.path.dirname(it.path)
    out = [os.path.join(folder, a) for a in own]

    def general(names):
        def rank(n):
            low = M.pretty_title(n).casefold()
            return next((i for i, b in enumerate(_ART_BEST) if low.startswith(b)), len(_ART_BEST))
        return sorted((n for n in names if _ART_NAMES.match(M.pretty_title(n))
                       and not re.match(r"(?i)banner|logo|clearlogo", n)), key=rank)
    # poster.jpg in a folder with a hundred films is the poster of none of them
    alone = it.kind in ("audio", "tvaudio") or it.show or len(cat_films(cat, it)) <= 2
    if alone:
        out += [os.path.join(folder, a) for a in general(here)]
    if it.show and it.rel and season_dir(os.path.basename(it.rel)):
        up = os.path.dirname(it.rel)
        out += [os.path.join(os.path.dirname(folder), a) for a in general(cat.art.get((it.root, up), ()))]
    return out


def cat_films(cat: Catalog, it: Item) -> list:
    films = getattr(cat, "_films", None)
    if films is None:
        films = {}
        for v in list(cat.videos):
            films.setdefault((v.root, v.rel), []).append(v)
        cat._films = films
    return films.get((it.root, it.rel), [])


def make_cover(cat: Catalog, it: Item, side: int, ffmpeg: str | None, alive=lambda: True) -> QImage | None:
    if it.kind == "image":
        return read_picture(it.path, side)
    for p in cover_files(cat, it):
        img = read_picture(p, side)
        if img is not None:
            return img
    data = embedded_cover(it.path)
    img = decode_picture(data, side) if data else None
    if img is None and ffmpeg and it.kind in ("video", "tv"):
        p = video_frame(ffmpeg, it.path, alive)
        img = read_picture(p, side) if p else None
    return img


# ---------------------------------------------------------------- worker threads

def volume_of(path: str) -> str:
    """Folders on one drive are read one after another; on Linux each is on its own (telling the
    drive would mean asking it, and a dead network mount never answers)."""
    drive = os.path.splitdrive(path)[0].casefold()
    if drive or os.name == "nt":
        return drive
    return "/".join(path.split("/")[:4])


class Lanes:
    """One worker thread per drive, alive only while it has jobs. A drive that hangs keeps its own
    thread and nothing else; `clear` drops what waits, and the running job is to look at alive()."""

    def __init__(self, work, newest_first=False, name="library"):
        self._work, self._newest, self._name = work, newest_first, name
        self._lock = threading.Lock()
        self._todo: dict[str, list] = {}
        self._live: set[str] = set()

    def put(self, lane: str, job) -> None:
        with self._lock:
            self._todo.setdefault(lane, []).append(job)
            if lane in self._live:
                return
            self._live.add(lane)
        threading.Thread(target=self._run, args=(lane,), daemon=True, name="fling-" + self._name).start()

    def clear(self) -> None:
        with self._lock:
            self._todo.clear()

    def busy(self, lane: str | None = None) -> bool:
        with self._lock:
            return bool(self._live) if lane is None else lane in self._live

    def _run(self, lane):
        while True:
            with self._lock:
                jobs = self._todo.get(lane)
                if not jobs:
                    self._todo.pop(lane, None)
                    self._live.discard(lane)
                    return
                job = jobs.pop(-1 if self._newest else 0)
            try:
                self._work(job)
            except Exception as e:                    # one odd file must not end the lane
                print("library:", self._name, repr(e), flush=True)


class Engine(QObject):
    """The folders, what is in them, and the covers. Signals arrive on the UI thread."""
    found = pyqtSignal(int, object)                   # run, Catalog
    moved = pyqtSignal()                              # a folder's state or the count changed
    cover = pyqtSignal(int, str, object)              # run, key, QImage or None
    checked = pyqtSignal(int, str, bool)              # run, key, is the file there

    def __init__(self, state):
        super().__init__()
        self.state = state
        self.path = os.path.join(M.F.DATA, INDEX)
        self.run = 0                                  # grows with every open / close: older work is dropped
        self.turn = 0                                 # the same for scans, also with the Stop button
        self.open = False
        self.index: dict | None = None
        self.cache: dict = {}
        self.lock = threading.RLock()                 # index, cache, saving
        self.where: dict[str, str] = {}               # root → scanning | ok | away
        self.beats: dict[str, tuple[float | None, int]] = {}     # last sign of life (None: waits its turn), files
        self.scans = Lanes(self._scan, name="library-scan")
        self.covers = Lanes(self._cover, newest_first=True, name="library-cover")
        self.checks = Lanes(self._check, name="library-check")
        self._ffmpeg: str | None = None

    # --- the folder list (fling.json)
    @property
    def folders(self) -> list[str]:
        lib = self.state.conf.get("library")
        f = lib.get("folders") if isinstance(lib, dict) else None
        # \\server\share never: see fling_media.is_unc
        return [p for p in f if isinstance(p, str) and p and not M.is_unc(p)] if isinstance(f, list) else []

    def _set_folders(self, folders):
        self.state.conf["library"] = {"folders": folders}
        M.F.save_conf(self.state.conf)

    def add(self, path: str) -> bool:
        if M.is_unc(path):
            return False
        path = os.path.abspath(path)
        have = self.folders
        if os.path.normcase(path) not in map(os.path.normcase, have):
            self._set_folders(have + [path])
        self.scan([path])
        return True

    def remove(self, path: str) -> None:
        """Out of the list and the index; the folder itself is not touched."""
        self._set_folders([p for p in self.folders if p != path])
        self.where.pop(path, None)
        self.beats.pop(path, None)
        run = self.run
        threading.Thread(target=lambda: self._publish(run, save=True), daemon=True, name="fling-library").start()

    # --- opening, scanning, closing
    def start(self) -> None:
        self.run += 1
        self.turn += 1
        self.open = True
        run, turn, folders = self.run, self.turn, self.folders
        kinds()                                       # asks Qt for its picture formats: here, not on a worker
        for f in folders:
            self._begin(f)

        def boot():
            self._ffmpeg = find_ffmpeg()
            self._publish(run)                        # what is known from last time, at once
            for f in folders:
                if self.turn == turn:
                    self.scans.put(volume_of(f), (turn, f))
        threading.Thread(target=boot, daemon=True, name="fling-library").start()

    def scan(self, folders) -> None:
        for f in folders:
            if self.where.get(f) != "scanning":
                self._begin(f)
                self.scans.put(volume_of(f), (self.turn, f))
        self.moved.emit()

    def _begin(self, f):
        self.where[f] = "scanning"
        self.beats[f] = (None, 0)

    def stop_scan(self) -> None:
        """The Stop button: what was found so far stays."""
        self.turn += 1
        self.scans.clear()
        for f, w in list(self.where.items()):
            if w == "scanning":
                self.where[f] = "ok"
        self.moved.emit()

    def close(self) -> None:
        self.run += 1
        self.open = False
        self.stop_scan()
        self.covers.clear()
        self.checks.clear()
        with self.lock:                               # nothing is held in memory for a closed window
            self.index, self.cache = None, {}

    def _emit(self, sig, *a):
        try:
            sig.emit(*a)
        except RuntimeError:                          # FlingPort is closing
            pass

    def _publish(self, run, save=False):
        with self.lock:
            if self.run != run or not self.open:
                return
            folders = self.folders
            if self.index is None:
                self.index = load_index(self.path)
            for gone in [r for r in self.index if r not in folders]:
                del self.index[gone]
            if save:
                save_index(self.path, self.index)
            cat = Catalog(self.index, folders, self.cache)
        self._emit(self.found, run, cat)

    def _scan(self, job):
        turn, root = job
        if self.turn != turn or root not in self.folders:
            return
        t0 = told = shown = time.monotonic()
        with self.lock:
            first = not (self.index or {}).get(root, {}).get("dirs")

        def beat(n, dirs):
            nonlocal told, shown
            now = time.monotonic()
            self.beats[root] = (now, n)
            if now - told > 0.25 and self.turn == turn:
                told = now
                self._emit(self.moved)
                if first and n and now - shown > 2:   # a slow folder seen for the first time: show what there is
                    with self.lock:
                        if self.index is not None and self.turn == turn:
                            self.index[root] = {"dirs": dict(dirs), "full": False}
                    self._publish(self.run)
                    shown = time.monotonic()
        beat(0, {})
        how, dirs = scan_folder_tree(root, lambda: self.turn == turn, beat)
        with self.lock:
            closed = not self.open                    # closed meanwhile: what was read is kept, nothing is shown
            if root not in self.folders or closed and not dirs:
                return
            if self.index is None:
                self.index = load_index(self.path)
            old = self.index.get(root, {"dirs": {}, "full": False})
            if how == "ok" and not dirs and old["dirs"] and self._empty_mount(root):
                how = "away"
            changed = False
            if how != "away":
                if how == "stopped":
                    dirs = {**old["dirs"], **dirs}
                new = {"dirs": dirs, "full": how == "full" or how == "stopped" and old["full"]}
                changed = new != old
                self.index[root] = new
                changed = changed or first            # partial results were shown, never saved
            if closed:
                if changed:
                    save_index(self.path, self.index)
                self.index = None
                return
        n = sum(len(f) for f, _ in dirs.values())
        if how != "away" or self.where.get(root) != "away":
            print(f"library: folder looked through: {how}, {n} files, {time.monotonic() - t0:.1f} s", flush=True)
        if changed:
            self._publish(self.run, save=True)        # before "ok": the page must not say "nothing here" in between
        if self.turn == turn:
            self.where[root] = "away" if how == "away" else "ok"
            self.beats[root] = (time.monotonic(), n)
        self._emit(self.moved)

    @staticmethod
    def _empty_mount(root) -> bool:
        """Linux keeps an unplugged drive's folder, empty: not a reason to forget what was on it."""
        if os.name == "nt":
            return False
        try:
            return not os.listdir(root) and not os.path.ismount(root) and root.startswith(("/media/", "/mnt/", "/run/media/"))
        except OSError:
            return True

    # --- what the window asks
    def busy(self) -> bool:
        return any(w == "scanning" for w in self.where.values())

    def away(self, root: str) -> bool:
        w = self.where.get(root)
        if w != "scanning":
            return w == "away"
        at = self.beats[root][0]
        if at is None:                                # waits for another folder of the same drive
            at = min((b for f, (b, _) in list(self.beats.items())
                      if b and self.where.get(f) == "scanning" and volume_of(f) == volume_of(root)), default=None)
        return at is not None and time.monotonic() - at > SLOW     # silent for long: a sleeping or lost drive

    def recheck(self) -> None:
        """Has an unavailable folder come back? One that still hangs keeps its thread and is not asked twice."""
        for f in self.folders:
            if self.where.get(f) == "away" and not self.scans.busy(volume_of(f)):
                self.scans.put(volume_of(f), (self.turn, f))

    def want_cover(self, cat, item, key, side):
        self.covers.put(volume_of(item.path), (self.run, cat, item, key, side))

    def _cover(self, job):
        run, cat, item, key, side = job
        if self.run != run:
            return
        try:
            img = make_cover(cat, item, side, self._ffmpeg, lambda: self.run == run)
        except Exception as e:
            print("library: cover:", repr(e), flush=True)
            img = None
        if self.run == run:
            self._emit(self.cover, run, key, img)

    def want_check(self, key, path):
        self.checks.put(volume_of(path), (self.run, key, path))

    def _check(self, job):
        run, key, path = job
        if self.run == run:
            self._emit(self.checked, run, key, os.path.exists(path))


# ---------------------------------------------------------------- lists

ROW_H = 52
CARD_W, PIC_H, CARD_H = 176, 99, 150
COVER_SIDE = 400                                      # px of the kept picture: a card at 200 %
COVERS_KEPT = 500


class Rows(QAbstractListModel):
    """Headings (str), Item, Show and Entry, as they are; the delegate knows how each looks."""

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.rows: list = []

    def put(self, rows) -> None:
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def flags(self, i):
        if isinstance(self.rows[i.row()], str):
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable

    def data(self, i, role=Qt.ItemDataRole.DisplayRole):
        if not i.isValid():
            return None
        row = self.rows[i.row()]
        if role == Qt.ItemDataRole.UserRole:
            return row
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole):
            if isinstance(row, str):
                return row
            title, sub, *_ = self.view.win.look(row)      # a screen reader reads the whole line
            sub = ", ".join(t for t in (getattr(row, "badge", ""), sub) if t)
            return title if role == Qt.ItemDataRole.DisplayRole else f"{title}, {sub}" if sub else title
        if role == Qt.ItemDataRole.ToolTipRole and not isinstance(row, str):
            it = row if isinstance(row, Item) else getattr(row, "item", None)
            return printable(it.path) if it else None
        return None


class Drawer(QStyledItemDelegate):
    def __init__(self, view):
        super().__init__(view)
        self.view, self.win = view, view.win
        self.f1, self.f2 = M.F.font(12.5), M.F.font(11)
        self.fh = M.F.font(12.5, QFont.Weight.DemiBold)
        self.m1, self.m2 = QFontMetrics(self.f1), QFontMetrics(self.f2)

    def sizeHint(self, opt, index):
        return self.view.cell()

    def paint(self, p, opt, index):
        row = index.data(Qt.ItemDataRole.UserRole)
        F, T = M.F, M.F.T
        p.save()
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        r = opt.rect
        if isinstance(row, str):
            p.setFont(self.fh)
            p.setPen(T.fg)
            p.drawText(r.adjusted(8, 0, -8, -8), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                       self.m1.elidedText(row, Qt.TextElideMode.ElideRight, r.width() - 24))
            p.restore()
            return
        title, sub, progress, away, seen = self.win.look(row)
        picked = bool(opt.state & QStyle.StateFlag.State_Selected)
        box = QRectF(r.x(), r.y(), r.width(), CARD_H).adjusted(3, 3, -3, -1) if self.view.cards else QRectF(r).adjusted(0, 1, -2, -1)
        if picked or opt.state & QStyle.StateFlag.State_MouseOver:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(T.primary_container if picked else T.fg_a(0.06))
            p.drawRoundedRect(box, 10, 10)
        if opt.state & QStyle.StateFlag.State_HasFocus and self.view.keys:
            p.setPen(QPen(T.accent, 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 9, 9)
        if self.view.cards:
            pic = QRectF(box.x() + 5, box.y() + 5, box.width() - 10, PIC_H)
            text = QRect(int(pic.x()) + 3, int(pic.bottom()) + 5, int(pic.width()) - 6, 34)
        else:
            pic = QRectF(box.x() + 6, box.y() + 5, 64, box.height() - 10)
            text = QRect(int(pic.right()) + 12, r.y() + 7, r.width() - int(pic.width()) - 34, 38)
            if not (sub or away or seen):
                text.translate(0, 9)
        if away:
            p.setOpacity(0.45)
        self._picture(p, row, pic)
        p.setOpacity(1.0)
        badge = getattr(row, "badge", "")
        if badge:
            badge = self.m2.elidedText(badge, Qt.TextElideMode.ElideRight, int(pic.width()) - 24)
            chip = QRectF(pic.x() + 5, pic.y() + 5, self.m2.horizontalAdvance(badge) + 13, self.m2.height() + 5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(T.primary)
            p.drawRoundedRect(chip, 6, 6)
            p.setPen(T.on_primary)
            p.setFont(self.f2)
            p.drawText(chip, Qt.AlignmentFlag.AlignCenter, badge)
        if progress > 0:
            bar = QRectF(pic.x() + 4, pic.bottom() - 7, pic.width() - 8, 3)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 150) if T.dark else QColor(255, 255, 255, 215))
            p.drawRoundedRect(bar.adjusted(-1, -1, 1, 1), 2, 2)
            p.setBrush(T.accent)
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(3.0, bar.width() * min(1.0, progress)), bar.height()), 1.5, 1.5)
        ink = QColor(T.on_primary_container if picked else T.fg)
        soft = QColor(ink)
        soft.setAlphaF(F.QUIET_MIN)
        p.setPen(soft if away else ink)
        p.setFont(self.f1)
        line = QRect(text.x(), text.y(), text.width(), self.m1.height())
        p.drawText(line, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   self.m1.elidedText(title, Qt.TextElideMode.ElideRight, line.width()))
        if away or seen:
            word = F.tr("недоступно" if away else "просмотрено")
            sub = f"{word} · {sub}" if sub else word
        if sub:
            p.setPen(soft)
            p.setFont(self.f2)
            line = QRect(text.x(), line.bottom() + 2, text.width(), self.m2.height())
            p.drawText(line, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       self.m2.elidedText(sub, Qt.TextElideMode.ElideRight, line.width()))
        p.restore()

    def _picture(self, p, row, box):
        T = M.F.T
        path = QPainterPath()
        path.addRoundedRect(box, 7, 7)
        p.fillPath(path, T.tonal)
        pm, crop = self.win.cover(row)
        if pm is None:
            self._mark(p, row, box)
            return
        s, k = pm.size(), max if crop or pm.width() > pm.height() * 1.4 else min
        z = k(box.width() / s.width(), box.height() / s.height())
        w, h = s.width() * z, s.height() * z
        p.save()
        p.setClipPath(path)
        p.drawPixmap(QRectF(box.center().x() - w / 2, box.center().y() - h / 2, w, h), pm, QRectF(pm.rect()))
        p.restore()

    @staticmethod
    def _mark(p, row, box):
        """A quiet sign of what it is where there is no cover."""
        c = QColor(M.F.T.on_tonal)
        c.setAlphaF(0.55)
        n = min(26, int(box.height() * 0.5))
        at = box.center() - QPointF(n / 2, n / 2)
        item = row if isinstance(row, Item) else getattr(row, "item", None)
        kind = item.kind if item else M.media_kind(getattr(row, "src", "")) if not isinstance(row, Show) else "show"
        if kind in ("audio", "tvaudio"):                 # a note
            s = n / 26
            p.setPen(QPen(c, 2 * s))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolyline([at + QPointF(9, 20) * s, at + QPointF(9, 5) * s, at + QPointF(21, 3) * s, at + QPointF(21, 18) * s])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawEllipse(at + QPointF(6, 20.5) * s, 3.6 * s, 2.9 * s)
            p.drawEllipse(at + QPointF(18, 18.5) * s, 3.6 * s, 2.9 * s)
            return
        h = getattr(row, "history", None) or {}
        if h.get("kind") in ("folder", "playlist", "slideshow"):
            icon = M._icon("folder", n, c)
        else:
            icon = M.F.glyph("camera" if kind == "image" else "tv" if kind == "show" else "play", n, c)
        icon.paint(p, QRect(int(at.x()), int(at.y()), n, n))


class Shelf(QListView):
    """A grid of cards, a list of rows, or (`strip`) one line of cards that scrolls sideways."""

    def __init__(self, win, cards: bool, strip=False, name=""):
        super().__init__()
        self.win, self.cards, self.strip = win, cards, strip
        self.keys = False                                 # the focus ring only after a key, as elsewhere
        self.setAccessibleName(M._t(name) if name else "")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if strip else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet("QListView{background:transparent;border:none;outline:none}")
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        if cards:
            self.setFlow(QListView.Flow.LeftToRight)
            self.setWrapping(not strip)
            self.setResizeMode(QListView.ResizeMode.Adjust)
        if strip:
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setFixedHeight(CARD_H + 12)
        self.model_ = Rows(self)
        self.setModel(self.model_)
        self.setItemDelegate(Drawer(self))
        self.doubleClicked.connect(lambda i: win.act(self))
        self.clicked.connect(lambda i: win.clicked(self, i))
        self.customContextMenuRequested.connect(lambda pos: win.menu_for(self, self.viewport().mapToGlobal(pos)))
        self.selectionModel().selectionChanged.connect(lambda *_: win.picked(self))
        self.model_.modelReset.connect(lambda: win.picked(self))

    def cell(self) -> QSize:
        if not self.cards:
            return QSize(max(100, self.viewport().width()), ROW_H)
        if self.strip:
            return QSize(CARD_W, CARD_H)
        # the cards share what is left of the line; the scroll bar's room is kept, or it would come and go
        w = max(CARD_W, self.maximumViewportSize().width() - self.style().pixelMetric(
            QStyle.PixelMetric.PM_ScrollBarExtent, None, self) - 4)
        return QSize(w // max(1, w // CARD_W), CARD_H)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.cards and not self.strip and self.gridSize() != self.cell():
            self.setGridSize(self.cell())

    def chosen(self) -> list:
        rows = self.model_.rows
        return [rows[i] for i in sorted(x.row() for x in self.selectionModel().selectedIndexes()) if i < len(rows)]

    def keyPressEvent(self, e):
        self.keys = True
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.win.act(self)
            return
        super().keyPressEvent(e)

    def mousePressEvent(self, e):
        self.keys = False
        super().mousePressEvent(e)

    def wheelEvent(self, e):
        if self.strip and not e.angleDelta().x() and self.horizontalScrollBar().maximum():
            bar = self.horizontalScrollBar()
            bar.setValue(bar.value() - e.angleDelta().y())
            e.accept()
            return
        super().wheelEvent(e)


# ---------------------------------------------------------------- the window

RECENT, VIDEOS, SERIES, MUSIC, PHOTOS = range(5)


class LibraryWindow(QWidget):
    def __init__(self, state):
        super().__init__(None, Qt.WindowType.Window)
        F, T = M.F, M.F.T
        self.state, self.media = state, state.media
        self.engine = Engine(state)
        self.cat = Catalog({}, [])
        self.ready = False                                # the first catalog has come
        self.tab, self.show_open, self._live = RECENT, None, None
        self.pix: OrderedDict = OrderedDict()             # key → QPixmap, or None: there is no cover
        self.asked: set = set()
        self.there: dict[str, bool] = {}                  # files of the recent page outside the folders
        self._note = ""
        self._sent = None                                 # (what was sent, the panel's error before that)
        F.window_base(self, F.tr("Медиатека"))
        F.fit_window(self, 900, 640, 560, 400)

        v = QVBoxLayout(self)
        v.setContentsMargins(*F.PAGE_MARGINS)
        v.setSpacing(F.PAGE_SPACING)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.back = F.IconBtn("back", "Назад", lambda: self.open_show(None), focus=True)
        self.head = F.OneLine(F.H1_PX, T.fg, QFont.Weight.Bold, plain=True)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Искать")
        self.find.setAccessibleName(F.tr("Искать"))
        self.find.setClearButtonEnabled(True)
        self.find.setFont(F.font(12))
        self.find.setFixedHeight(30)
        self.find.setFixedWidth(230)
        self.find.setStyleSheet(F.field_css())
        self.plus = self._button("Добавить папку…", self.add_folder)
        self.more = F.IconBtn("more", "Ещё", self._folders_menu, focus=True)
        top.addWidget(self.back)
        top.addWidget(self.head, 1)
        for w in (self.find, self.plus, self.more):
            top.addWidget(w)
        v.addLayout(top)
        self.tabs = F.Segmented([F.tr(t) for t in ("Недавнее", "Видеофайлы", "Сериалы", "Музыка", "Фотографии")], 0,
                                self.go, focus=True)
        line = QHBoxLayout()
        line.addWidget(self.tabs)
        line.addStretch(1)
        v.addLayout(line)

        self.strip_head = F.label("Продолжить просмотр", 12.5, T.fg, QFont.Weight.DemiBold)
        self.strip = Shelf(self, True, strip=True, name="Продолжить просмотр")
        self.grid = Shelf(self, True, name="Медиатека")
        self.list = Shelf(self, False, name="Медиатека")
        self.empty = QWidget()
        e = QVBoxLayout(self.empty)
        e.setContentsMargins(0, 0, 0, 0)
        e.setSpacing(14)
        e.addStretch(1)
        self.empty_text = F.label("", 12.5, T.fg_a(0.7), wrap=True)
        self.empty_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_text.setFixedWidth(min(420, self.width() - F.PAGE_MARGINS[0] - F.PAGE_MARGINS[2]))
        e.addWidget(self.empty_text, 0, Qt.AlignmentFlag.AlignHCenter)
        self.empty_add = self._button("Добавить папку…", self.add_folder, True)
        e.addWidget(self.empty_add, 0, Qt.AlignmentFlag.AlignHCenter)
        e.addStretch(1)
        for w, s in ((self.strip_head, 0), (self.strip, 0), (self.grid, 1), (self.list, 1), (self.empty, 1)):
            v.addWidget(w, s)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        words = QVBoxLayout()
        words.setSpacing(1)
        self.name = F.OneLine(12.5, T.fg, plain=True)
        self.status = F.OneLine(11, T.fg_a(0.7), plain=True)
        words.addWidget(self.name)
        words.addWidget(self.status)
        bar.addLayout(words, 1)
        self.stop = self._button("Стоп", self.engine.stop_scan)
        self.to_tv = self._button("На ТВ", lambda: self.act(self._live), True)
        self.queue = self._button("Добавить в очередь", self.add_to_queue)
        self.opts = F.IconBtn("more", "Ещё", lambda: self.menu_for(
            self._live, self.opts.mapToGlobal(self.opts.rect().topLeft())), focus=True)
        for w in (self.stop, self.to_tv, self.queue, self.opts):
            bar.addWidget(w)
        v.addLayout(bar)
        self.setTabOrder(self.find, self.plus)

        self._later = QTimer(self, singleShot=True, interval=120)      # a word is typed, then looked for
        self._later.timeout.connect(self.fill)
        self.find.textChanged.connect(lambda _: self._later.start())
        self._again = QTimer(self, interval=RECHECK)
        self._again.timeout.connect(self.engine.recheck)
        self._pulse = QTimer(self, interval=1000)          # while folders are looked through: is one silent?
        self._pulse.timeout.connect(self._moved)
        self.engine.found.connect(self._found)
        self.engine.moved.connect(self._moved)
        self.engine.cover.connect(self._cover)
        self.engine.checked.connect(self._checked)
        state.changed.connect(self._state)

    def _button(self, text, on, primary=False) -> QPushButton:
        F = M.F
        b = QPushButton()
        b.setText(text)
        b.setFixedHeight(F.BTN_H)
        b.setFont(F.font(12, QFont.Weight.DemiBold if primary else QFont.Weight.Normal))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(F.primary_css() if primary else F.secondary_css())
        b.clicked.connect(lambda _=False: on())
        return b

    # --- open and close
    def start(self):
        if self.engine.open:
            return
        self.ready = False
        self.there.clear()
        self.engine.start()
        self._again.start()
        self._pulse.start()
        self.fill()

    def closeEvent(self, e):
        """Nothing goes on behind a closed window: no scan, no covers, no timers, no kept lists."""
        self._again.stop()
        self._pulse.stop()
        self._later.stop()
        self.engine.close()
        self.show_open = None
        self.cat = Catalog({}, [])
        for s in (self.strip, self.grid, self.list):
            s.model_.put([])
        self.pix.clear()
        self.asked.clear()
        super().closeEvent(e)

    # --- what is shown
    def go(self, tab):
        self.show_open = None
        self.tab = tab
        if self.find.text():
            self.find.clear()                            # with its signals: the field hides its "×" by them
            self._later.stop()
        self.fill(top=True)

    def open_show(self, show: Show | None):
        self.show_open = show.key if show else None
        self.fill(top=True)
        (self.list if show else self.grid).setFocus()

    def fill(self, top=False):
        """The current page from the catalog and the history."""
        c, words = self.cat, self.find.text().strip()
        show = c.shows.get(self.show_open) if self.show_open else None
        strip, view, rows, empty = [], self.list, [], "Здесь пока пусто"
        tr = M.F.tr
        if words:
            shows, videos, music, photos = c.search(words)
            for head, got in (("Сериалы", shows), ("Видеофайлы", videos), ("Музыка", music), ("Фотографии", photos)):
                if got:
                    rows += [tr(head), *got]
            empty = "Ничего не нашлось."
        elif show is not None:
            for s in show.seasons:
                if len(show.seasons) > 1:
                    rows.append(tr("Спецвыпуски") if s == 0 else M._t("Сезон {n}", n=s))
                rows += [e for e in show.episodes if e.season == s]
        elif self.tab == RECENT:
            strip = continue_rows(self.state.conf, c)
            rows = recent_rows(self.state.conf, c)
            for e in strip + rows:
                self._ask(e)
            rows = [tr("Недавно на экране"), *rows] if rows else []
        elif self.tab == MUSIC:
            at = None
            for i in c.music:
                if (i.root, i.rel) != at:
                    at = (i.root, i.rel)
                    rows.append(i.folder)
                rows.append(i)
        else:
            view = self.grid
            rows = {VIDEOS: c.videos, PHOTOS: c.photos}.get(self.tab) or []
            if self.tab == SERIES:
                rows = list(c.shows.values())
        self._put(self.strip, strip, top)
        for v in (self.grid, self.list):
            self._put(v, rows if v is view else [], top)
            v.setVisible(v is view and bool(rows))
        self.strip.setVisible(bool(strip))
        self.strip_head.setVisible(bool(strip))
        nothing = not rows and not strip
        self.empty.setVisible(nothing)
        no_folders = not self.engine.folders
        self.empty_text.setText(INTRO if no_folders and not words else "" if self._waiting() else empty)
        self.empty_text.setMinimumHeight(self.empty_text.heightForWidth(self.empty_text.width()))
        self.empty_add.setVisible(no_folders and not words)
        self.plus.setVisible(not (nothing and no_folders and not words))
        self.back.setVisible(show is not None and not words)
        self.head.setText(show.name if show is not None and not words else tr("Медиатека"))
        self._bar()

    def _waiting(self) -> bool:
        return not self.ready or self.engine.busy() and not self.cat.count

    @staticmethod
    def _same(row):
        return row if isinstance(row, str) else row.key

    def _put(self, view, rows, top):
        """New rows; the same ones in the same order keep the selection and the place."""
        m = view.model_
        if len(rows) == len(m.rows) and all(self._same(a) == self._same(b) for a, b in zip(rows, m.rows)):
            m.rows = rows
            view.viewport().update()
            return
        at = view.verticalScrollBar().value()
        kept = {r.key for r in view.chosen()}
        m.put(rows)
        if top:
            view.scrollToTop()
            return
        if kept:
            sel = view.selectionModel()
            for n, r in enumerate(rows):
                if not isinstance(r, str) and r.key in kept:
                    sel.select(m.index(n), sel.SelectionFlag.Select)
        view.doItemsLayout()
        view.verticalScrollBar().setValue(at)

    def look(self, row) -> tuple[str, str, float, bool, bool]:
        """(title, line under it, progress, unavailable, watched) of a row"""
        conf = self.state.conf
        if isinstance(row, Show):
            away = all(self.engine.away(e.root) for e in (row.episodes[0], row.episodes[-1]))
            return row.name, M._t("Серий: {n}", n=len(row.episodes)), 0.0, away, False
        if isinstance(row, Entry):
            away = self.engine.away(row.item.root) if row.item else self.there.get(row.key) is False
            return row.title, row.sub, row.progress, away, False
        done = progress_of(conf, row.key)
        away = self.engine.away(row.root)
        if row.show:
            show = self.cat.show_of(row)
            seen = not done and row.key in (conf.get("seen") or ())
            name = episode_name(row, show, False)
            if self.show_open and not self.find.text():
                n = M._t("Серия {n}", n=row.episode)
                return (f"{row.episode}. {row.title}" if row.title else n), "", done, away, seen
            return row.show, name + (f" · {row.title}" if row.title else ""), done, away, seen
        under = "" if self.tab == MUSIC and not self.find.text() else row.folder      # there it is the heading
        return row.title, under, done, away, False

    # --- covers
    def cover(self, row) -> tuple[QPixmap | None, bool]:
        """(the picture if it is here, crop it to the frame); asks for it the first time a row is drawn."""
        item = row if isinstance(row, Item) else row.episodes[0] if isinstance(row, Show) else row.item
        if item is None:
            return None, False
        key = item.key
        if key in self.pix:
            self.pix.move_to_end(key)
            return self.pix[key], item.kind == "image"
        if key not in self.asked and self.engine.open and not self.engine.away(item.root):
            self.asked.add(key)
            self.engine.want_cover(self.cat, item, key, COVER_SIDE)
        return None, False

    def _cover(self, run, key, img):
        if run != self.engine.run:
            return
        self.asked.discard(key)
        self.pix[key] = QPixmap.fromImage(img) if img is not None else None
        while len(self.pix) > COVERS_KEPT:
            self.pix.popitem(last=False)
        for v in (self.strip, self.grid, self.list):
            if v.isVisible():
                v.viewport().update()

    # --- news from the worker threads and from the TV
    def _found(self, run, cat):
        if run != self.engine.run or not self.engine.open:
            return
        self.cat, self.ready = cat, True
        for k in [k for k, p in self.pix.items() if p is None]:     # a cover may have been put beside it
            del self.pix[k]
        self.asked.clear()
        self.fill()

    def _moved(self):
        if not self.engine.open:
            return
        self._bar()
        if self.empty.isVisible():
            self.fill()
        for v in (self.strip, self.grid, self.list):
            if v.isVisible():
                v.viewport().update()

    def _ask(self, e: Entry):
        """Is a recent file outside the folders still there? Never \\\\server\\share."""
        if e.item is None and not M.is_web(e.src) and not M.is_unc(e.src) and e.key not in self.there:
            self.there[e.key] = True
            self.engine.want_check(e.key, e.src)

    def _checked(self, run, key, there):
        if run == self.engine.run:
            self.there[key] = there
            self._moved()

    def _state(self):
        if not self.isVisible():
            return
        if self._sent:
            title, before = self._sent
            error = self.state.last_error
            if error and error != before:
                self._sent, self._note = None, M.F.tr(error)
            elif self.media.phase in ("playing", "showing"):
                self._sent, self._note = None, M.F.tr("На ТВ: ") + title
        if self.tab == RECENT and not self.find.text() and not self.show_open:
            self.fill()
        else:
            self._bar()

    # --- the line at the bottom
    def picked(self, view):
        if view.chosen():
            for v in (self.strip, self.grid, self.list):
                if v is not view and v.selectionModel().hasSelection():
                    v.clearSelection()
            self._live = view
        elif self._live is view:
            self._live = None
        self._note = ""
        self._bar()

    def _chosen(self) -> list:
        return self._live.chosen() if self._live is not None else []

    def _bar(self):
        got = self._chosen()
        e = self.engine
        name = ""
        if len(got) == 1:
            title, sub, *_ = self.look(got[0])
            name = f"{title} · {sub}" if sub else title
        elif got:
            name = M._t("Файлов: {n}", n=len(got))
        self.name.setText(name)
        lost = [f for f in e.folders if e.away(f)]
        busy = e.busy()
        if self._note:
            text = self._note
        elif lost:
            text = " · ".join(M._t("Папка недоступна: {name}", name=printable(f)) for f in lost)
        elif busy:
            text = M._t("Просматриваю папки… Файлов: {n}", n=max(self.cat.count, sum(
                n for f, (_, n) in list(e.beats.items()) if f in e.where)))
        elif self.cat.full:
            text = M._t("Показаны первые {n} файлов", n=self.cat.count)
        else:
            text = M._t("Файлов: {n}", n=self.cat.count) if self.cat.count else ""
        self.status.setText(text)
        self.stop.setVisible(busy)
        self.to_tv.setText("Открыть" if len(got) == 1 and isinstance(got[0], Show) else "На ТВ")
        self.to_tv.setEnabled(bool(got))
        self.opts.setEnabled(bool(got))
        why = self._no_queue()
        self.queue.setEnabled(bool(self._queueable(got)) and why is None)
        self.queue.setToolTip(why or "")

    def _no_queue(self) -> str | None:
        """Why nothing can be queued now: a TV that takes one file at a time, or one that plays
        something FlingPort's queue doesn't know about."""
        if M.F.SV.is_sv(self.state.device):
            return ""
        return BUSY_TIP if self.state.has_media and not self.media.count else None

    def say(self, text):
        self._note = text
        self._bar()

    def _sending(self, title):
        self._sent = (title, self.state.last_error)
        self.say(M.F.tr("Отправляю на ТВ: ") + title)

    # --- actions
    def clicked(self, view, index):
        row = index.data(Qt.ItemDataRole.UserRole)
        from PyQt6.QtWidgets import QApplication
        if isinstance(row, Show) and QApplication.keyboardModifiers() == Qt.KeyboardModifier.NoModifier:
            self._open_found(row)

    def _open_found(self, show):
        """A series, also from the search results."""
        self.tab = SERIES
        self.tabs.select(SERIES)
        self.find.clear()                            # with its signals: the field hides its "×" by them
        self._later.stop()
        self.open_show(show)

    @staticmethod
    def _files(rows) -> list[Item]:
        out = []
        for r in rows:
            if isinstance(r, Show):
                out += r.episodes
            elif isinstance(r, Item):
                out.append(r)
            elif isinstance(r, Entry) and r.item:
                out.append(r.item)
        return out

    def _queueable(self, rows) -> list[Item]:
        return [i for i in self._files(rows) if i.kind in ("video", "audio", "image")]

    def act(self, view, start_at=None):
        """Double click, Enter, the main button."""
        rows = view.chosen() if view is not None else []
        if not rows:
            return
        if len(rows) == 1:
            r = rows[0]
            if isinstance(r, Show):
                self._open_found(r)
                return
            if isinstance(r, Entry):
                self.cast_entry(r, start_at)
                return
        files = self._files(rows)
        if files:
            self.cast(files, start_at)

    def _present(self, paths, then):
        """The files that are there now, found off the UI thread (a lost drive takes its time)."""
        if not self.state.ip:
            self.say(M.F.tr("ТВ не выбран. Нажмите «Выбрать ТВ»."))
            return
        self.say("")

        def done(there, _e):
            if there:
                then(set(there))
            else:
                self.say(M._t("Файл не найден: {name}", name=printable(os.path.basename(paths[0].rstrip("\\/")))))
        self.state.bg(lambda: [p for p in paths if os.path.exists(p)], done, own=True)

    def cast(self, items: list[Item], start_at=None, ordered=False):
        def go(there):
            left = [i for i in items if i.path in there]
            m, first = self.media, left[0]
            self._sending(self.look(first)[0])
            if M.F.SV.is_sv(self.state.device):       # takes one file, by DLNA or in its own player
                self.state.send_files([first.path])
                m._remember({"src": first.path, "title": M.pretty_title(first.path), "kind": "file"})
                return
            play = self._queueable(left)
            if not play:                              # for the TV's own player: copied over ADB
                m.send([first.path])
                return
            photos = len(play) > 1 and all(i.kind == "image" for i in play)
            one = {"src": play[0].path, "title": M.pretty_title(play[0].path), "kind": "file"}
            m.play([{"src": i.path, "title": None} for i in play], origin=one if len(play) > 1 else None,
                   slideshow=photos, start_at=start_at, ordered=ordered)
        self._present([i.path for i in items], go)

    def cast_entry(self, e: Entry, start_at=None):
        start = e.start if start_at is None else start_at
        if e.item is not None and (e.history or {}).get("kind") not in ("folder", "playlist", "slideshow"):
            self.cast([e.item], start)
        elif M.is_web(e.src):
            if not self.state.ip:
                self.say(M.F.tr("ТВ не выбран. Нажмите «Выбрать ТВ»."))
                return
            self._sending(e.title)
            self.state.cast(e.src, start=start, title=(e.history or {}).get("title"))
        elif not M.is_unc(e.src):
            h = e.history or {"src": e.src, "kind": "file"}

            def go(_):
                self._sending(e.title)
                if h.get("kind") in ("folder", "playlist", "slideshow") or M.F.SV.is_sv(self.state.device) \
                        or M.media_kind(e.src) not in ("video", "audio", "image"):
                    self.media.recast(h)
                else:
                    self.media.play([{"src": e.src, "title": None}], start_at=start)
            self._present([e.src], go)

    def add_to_queue(self):
        items = self._queueable(self._chosen())
        if not items or self._no_queue() is not None:
            return

        def go(there):
            self.media.add([{"src": i.path, "title": None} for i in items if i.path in there])
            self.say(M.F.tr("Очередь") + f": {self.media.count}")
        self._present([i.path for i in items], go)

    def rest_of(self, it: Item) -> list[Item]:
        """This one and what follows it on the page: the series, the album's folder, the photo folder."""
        show = self.cat.show_of(it)
        if show:
            row = show.episodes
        elif it.kind in ("audio", "tvaudio", "image"):
            row = [i for i in (self.cat.photos if it.kind == "image" else self.cat.music) if (i.root, i.rel) == (it.root, it.rel)]
        else:
            return []
        return self._queueable(row[row.index(it):]) if it in row else []

    def menu_for(self, view, pos):
        rows = view.chosen() if view is not None else []
        if not rows:
            return
        F = M.F
        m = QMenu(self)
        one = rows[0] if len(rows) == 1 else None
        item = one if isinstance(one, Item) else one.item if isinstance(one, Entry) else None
        if isinstance(one, Show):
            m.addAction(F.tr("Открыть"), lambda: self._open_found(one))
        m.addAction(F.tr("На ТВ"), lambda: self.act(view) if not isinstance(one, Show) else self.cast(one.episodes, ordered=True))
        if (progress_of(self.state.conf, one.key) if isinstance(one, (Item, Entry)) else 0) > 0:
            m.addAction(F.tr("Начать сначала"), lambda: self.act(view, 0))
        sv = F.SV.is_sv(self.state.device)
        rest = self.rest_of(item) if item and not sv else []
        if len(rest) > 1:
            m.addAction(F.tr("Включить отсюда и до конца"), lambda: self.cast(rest, ordered=True))
        if self._queueable(rows):
            m.addAction(F.tr("Добавить в очередь"), self.add_to_queue).setEnabled(self._no_queue() is None)
        if item:
            m.addSeparator()
            m.addAction(F.tr("Показать в папке"), lambda: self._reveal(item))
        keys = self._history_keys(rows)
        if keys:
            m.addSeparator()
            m.addAction(F.tr("Удалить из истории"), lambda: self._forget(keys))
        self._menu = m
        m.popup(pos)

    def _history_keys(self, rows) -> set:
        conf = self.state.conf
        keys = set()
        for r in rows:
            keys.update(r.keys if isinstance(r, Entry) else [i.key for i in self._files([r])])
        known = {M.resume_key(h["src"]) for h in history(conf)} | set(conf.get("positions") or ()) | set(conf.get("seen") or ())
        return keys & known

    def _forget(self, keys):
        forget(self.media, keys)
        self.fill()

    @staticmethod
    def _reveal(item):
        import fling_report
        fling_report.reveal(item.path)

    def _folders_menu(self):
        F = M.F
        m = QMenu(self)
        for f in self.engine.folders:
            name = printable(f).replace("&", "&&") + ("  (" + F.tr("недоступно") + ")" if self.engine.away(f) else "")
            sub = QMenu(name, m)                          # a path is not run through the translation
            sub.addAction(F.tr("Убрать"), lambda f=f: self._remove(f))
            m.addMenu(sub)
        if self.engine.folders:
            m.addSeparator()
            m.addAction(F.tr("Обновить"), lambda: self.engine.scan(self.engine.folders))
        a = QAction(F.tr("Очистить историю"), m)
        a.triggered.connect(self.clear_history)
        c = self.state.conf
        a.setEnabled(bool(c.get("history") or c.get("positions") or c.get("seen")))
        m.addAction(a)
        self._menu = m
        m.popup(self.more.mapToGlobal(self.more.rect().bottomLeft()))

    def _remove(self, folder):
        self.engine.remove(folder)
        self._bar()

    def clear_history(self):
        F = M.F
        if F.ask(self, F.tr("Очистить историю просмотра?"), "Очистить", F.tr(CLEAR_INFO), title=F.tr("Медиатека")):
            forget_all(self.media)
            self.fill()

    def add_folder(self):
        from PyQt6.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(self, M.F.tr("Выберите папку"),
                                             self.state.conf.get("media_dir") or os.path.expanduser("~"))
        if d:
            self.add_path(d)

    def add_path(self, d):
        if not self.engine.add(d):
            self.say(M.F.tr(M.UNC_ERROR))
            return
        if self.tab == RECENT:                            # to where the files will appear
            self.tab = VIDEOS
            self.tabs.select(VIDEOS)
        self.fill()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            if self.find.text():
                self.find.clear()
            elif self.show_open:
                self.open_show(None)
            else:
                self.close()
            return
        if e.key() == Qt.Key.Key_F and e.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.find.setFocus()
            return
        super().keyPressEvent(e)

    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and self.engine.open:
            self.engine.recheck()                         # back from Explorer, maybe with the drive plugged in
        super().changeEvent(e)


def open_library(app_module, state) -> LibraryWindow:
    """Open (or raise) the Library window; State keeps it. UI thread only."""
    win = getattr(state, "_library", None)
    if win is None:
        win = state._library = LibraryWindow(state)
    win.start()
    win.show()
    win.raise_()
    win.activateWindow()
    return win
