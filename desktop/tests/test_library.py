# SPDX-License-Identifier: MIT
"""The Library (fling_library): episode names, looking through folders, the index, covers, "Continue
watching", and the window on generated folders. No TV, no network, a temp folder of its own.
Run: python -m unittest discover -s desktop/tests"""
import base64
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_NO_GUARD", "1")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtCore import QObject, Qt, pyqtSignal  # noqa: E402
from PyQt6.QtGui import QColor, QImage  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QToolButton  # noqa: E402

import fling_app as F  # noqa: E402
import fling_library as L  # noqa: E402
import fling_media as M  # noqa: E402

APP = QApplication.instance() or QApplication([])


def touch(*parts, data=b""):
    p = os.path.join(*parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    return p


def picture(*parts, size=(60, 90), color="#884422"):
    img = QImage(*size, QImage.Format.Format_RGB32)
    img.fill(QColor(color))
    p = touch(*parts)
    assert img.save(p)
    with open(p, "rb") as f:
        return p, f.read()


class State(QObject):
    """What the Library and Media ask of the app's State."""
    changed = pyqtSignal()

    def __init__(self, conf):
        super().__init__()
        self.conf, self.status, self.last_error, self.has_media = conf, {}, None, False
        self.ip = "192.0.2.10"
        self.device = {"ip": self.ip, "name": "Living room"}
        self.casts = []
        self.media = M.Media(self)

    def bg(self, fn, done=None, own=False):
        try:
            r, e = fn(), None
        except Exception as ex:
            r, e = None, ex
        if done:
            done(r, e)

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self.changed.emit()

    def cast(self, url, notify=False, start=None, title=None):
        self.casts.append((url, start, title))

    def panel_visible(self):
        return True


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fling-library-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.data = os.path.join(self.dir, "data")
        self.lib = os.path.join(self.dir, "lib")
        os.makedirs(self.lib)
        if getattr(F, "T", None) is None:
            F.T = F.Theme(APP, {})
        self.toasts = []
        for p in (mock.patch.object(F, "LANG", "ru"), mock.patch.object(F, "DATA", self.data),
                  mock.patch.object(F, "save_conf", lambda c: None), mock.patch.object(M, "TMP", os.path.join(self.dir, "tmp")),
                  mock.patch.object(F, "notify_send", self.toasts.append), mock.patch.object(L, "find_ffmpeg", lambda: None)):
            p.start()
            self.addCleanup(p.stop)

    def state(self, *folders, **conf):
        if folders:
            conf["library"] = {"folders": list(folders)}
        st = State(conf)
        self.started = []
        st.media._start = lambda start_at=None: self.started.append(
            ([M.pretty_title(st.media.items[i]["src"]) for i in st.media.order], start_at))
        return st

    def window(self, st, wait=True):
        w = L.open_library(F, st)
        self.addCleanup(w.close)
        if wait:
            self.until(lambda: w.ready and not w.engine.busy())
        return w

    def until(self, ok, sec=15):
        end = time.monotonic() + sec
        while not ok():
            self.assertLess(time.monotonic(), end, "took too long")
            APP.processEvents()
            time.sleep(0.005)
        APP.processEvents()


class NamesTest(unittest.TestCase):
    def test_episodes(self):
        for name, folders, want in (
                ("Show.Name.S01E02.The.Fog.1080p.WEB-DL.mkv", ["TV"], ("Show Name", 1, 2, "The Fog")),
                ("Show Name - s2e10 - Title.mkv", ["TV"], ("Show Name", 2, 10, "Title")),
                ("Show.S01E01E02.mkv", ["TV"], ("Show", 1, 1, "")),
                ("Show S01E01-02.mkv", ["TV"], ("Show", 1, 1, "")),
                ("Show 1x07.avi", ["TV"], ("Show", 1, 7, "")),
                ("S03E04.mkv", ["TV", "My Show"], ("My Show", 3, 4, "")),
                ("S03E04.mkv", ["TV", "My Show", "Season 3"], ("My Show", 3, 4, "")),
                ("Сериал 2 сезон 5 серия.mkv", ["TV"], ("Сериал", 2, 5, "")),
                ("Сериал. Сезон 2, серия 5.mkv", ["TV"], ("Сериал", 2, 5, "")),
                ("05. Гости.mp4", ["TV", "Станция", "Сезон 1"], ("Станция", 1, 5, "Гости")),
                ("05.mp4", ["TV", "Станция", "2 сезон"], ("Станция", 2, 5, "")),
                ("Серия 3.mp4", ["TV", "Станция", "Season 1"], ("Станция", 1, 3, "")),
                ("e07.mkv", ["TV", "Show.S02.1080p"], ("Show", 2, 7, "")),
                ("01 Pilot.mkv", ["TV", "Show", "Specials"], ("Show", 0, 1, "Pilot")),
                ("[Group] Moon Cats - 05 [720p].mkv", ["Anime"], ("Moon Cats", 1, 5, ""))):
            got = L.parse_episode(name, folders)
            self.assertEqual(got and got[:4], want, name)

    def test_films_are_no_episodes(self):
        for name in ("Film 2019 1920x1080.mkv", "Apollo 13.mkv", "Film.2019.1080p.x264.mkv", "2012.mkv", "Se7en.mkv",
                     "1917 (2019).mkv", "Blade Runner 2049.mkv", "Film 5.1 AC3.mkv", "K-19.mkv", "WALL-E 2008.mkv"):
            self.assertIsNone(L.parse_episode(name, ["Films"]), name)
        # one "Episode 4" is a film; several of a name are a series
        got = L.folder_items("/f", "", ("Star Wars Episode 4.mkv", "Moon - 01.mkv", "Moon - 02.mkv"))
        self.assertEqual([i.show for i in got], [None, "Moon", "Moon"])

    def test_titles(self):
        for name, want in (("The.Film.2019.1080p.BluRay.x264", "The Film 2019"), ("Фильм (2020)", "Фильм (2020)"),
                           ("1080p", "1080p"), ("a\nb\u202egpj.exe", "a b gpj.exe"), ("Mr. Fox", "Mr. Fox"), ("...", "...")):
            self.assertEqual(L.tidy(name), want)
        self.assertEqual(L.printable("bad\udcff\x00name"), "bad  name")

    def test_covers_are_no_photos(self):
        files, art = L.split_art(["film.mkv", "film.jpg", "film-poster.jpg", "cover.jpg", "IMG_1.jpg", "Folder.png"])
        self.assertEqual((files, art), (["film.mkv", "IMG_1.jpg"], ["film.jpg", "film-poster.jpg", "cover.jpg", "Folder.png"]))


class ScanTest(Base):
    def scan(self, **kw):
        L.kinds()
        return L.scan_folder_tree(self.lib, **kw)

    def test_finds_and_skips(self):
        for n in ("b/Film.mkv", "b/Film.jpg", "a10.jpg", "a2.jpg", "notes.txt", ".hidden/x.mp4", "._a.mp4", "node_modules/y.mp4",
                  "code/index.ts", "b/c/song.mp3", "old.avi"):
            touch(self.lib, *n.split("/"))
        with open(touch(self.lib, "clip.ts"), "wb") as f:
            f.truncate(2 << 20)
        how, dirs = self.scan()
        self.assertEqual(how, "ok")
        self.assertEqual(dirs, {"": (("a2.jpg", "a10.jpg", "clip.ts", "old.avi"), ()), "b": (("Film.mkv",), ("Film.jpg",)),
                                os.path.join("b", "c"): (("song.mp3",), ())})

    def test_loops_and_links(self):
        touch(self.lib, "x", "a.mp4")
        loop = os.path.join(self.lib, "x", "loop")
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(self.lib, loop)
            self.addCleanup(os.rmdir, loop)            # the junction itself, before the tree is deleted
        else:
            os.symlink(self.lib, loop)
        self.assertEqual(self.scan(), ("ok", {"x": (("a.mp4",), ())}))

    def test_unreadable_folder_and_gone_root(self):
        touch(self.lib, "bad", "a.mp4")
        touch(self.lib, "good", "b.mp4")
        real = os.scandir

        def scandir(p):
            if str(p).endswith("bad"):
                raise PermissionError(13, "no")
            return real(p)
        with mock.patch.object(L.os, "scandir", scandir):
            self.assertEqual(self.scan(), ("ok", {"good": (("b.mp4",), ())}))
        self.assertEqual(L.scan_folder_tree(os.path.join(self.dir, "none")), ("away", {}))

    def test_unplugged_on_the_way(self):
        touch(self.lib, "a", "a.mp4")
        touch(self.lib, "b", "b.mp4")
        real = os.scandir

        def scandir(p):
            if str(p).endswith("b"):
                raise OSError(21, "not ready")
            return real(p)
        with mock.patch.object(L.os, "scandir", scandir), mock.patch.object(L.os.path, "isdir", lambda p: False):
            self.assertEqual(self.scan(), ("away", {}))

    def test_stop_and_limit(self):
        for i in range(30):
            touch(self.lib, f"d{i}", "a.mp4")
        left = [10]

        def alive():
            left[0] -= 1
            return left[0] > 0
        how, dirs = self.scan(alive=alive)
        self.assertEqual(how, "stopped")
        self.assertTrue(0 < len(dirs) < 30)
        how, dirs = self.scan(limit=5)
        self.assertEqual((how, sum(len(f) for f, _ in dirs.values())), ("full", 5))

    @unittest.skipUnless(os.name == "nt", "attributes of Windows")
    def test_hidden_cover_of_windows(self):
        import ctypes
        touch(self.lib, "song.mp3")
        for n in ("Folder.jpg", "secret.mp4"):
            ctypes.windll.kernel32.SetFileAttributesW(touch(self.lib, n), 2)
        self.assertEqual(self.scan()[1], {"": (("song.mp3",), ("Folder.jpg",))})


class IndexTest(Base):
    def test_round_trip_and_damage(self):
        p = os.path.join(self.data, L.INDEX)
        index = {"X:\\Фильмы": {"dirs": {"": (("a.mp4", "bad\udcff\n.mp4"), ("cover.jpg",))}, "full": False}}
        self.assertTrue(L.save_index(p, index))
        self.assertEqual(L.load_index(p), index)
        self.assertEqual(os.listdir(self.data), [L.INDEX])
        for text in ("", "[]", "{", '{"v":1}', '{"v":99,"folders":{}}', '{"v":1,"folders":{"a":{"dirs":{"":[[1],[]]}}}}',
                     '{"v":1,"folders":{"a":{"dirs":{"":["x"]}}}}', "[" * 100_000):
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(L.load_index(p), {}, text[:40])
        self.assertEqual(L.load_index(p + "none"), {})

    def test_a_folder_that_cannot_be_written(self):
        with mock.patch.object(L.os, "replace", side_effect=OSError(28, "full")):
            self.assertFalse(L.save_index(os.path.join(self.data, L.INDEX), {}))
        self.assertEqual(os.listdir(self.data), [])

    def test_folder_inside_a_folder_counts_once(self):
        touch(self.lib, "kids", "a.mp4")
        inner = os.path.join(self.lib, "kids")
        L.kinds()
        index = {r: {"dirs": L.scan_folder_tree(r)[1], "full": False} for r in (self.lib, inner)}
        self.assertEqual(L.Catalog(index, [self.lib, inner]).count, 1)


class HistoryTest(Base):
    def catalog(self, names):
        index = {self.lib: {"dirs": names, "full": False}}
        L.kinds()
        return L.Catalog(index, [self.lib])

    def key(self, *parts):
        return M.resume_key(os.path.join(self.lib, *parts))

    def test_next_episode(self):
        s1, s2 = os.path.join("Show", "Season 1"), os.path.join("Show", "Season 2")
        cat = self.catalog({s1: (("01.mkv", "02.mkv"), ()), s2: (("01.mkv",), ()), "": (("Film.mkv",), ())})
        k = [self.key(s1, "01.mkv"), self.key(s1, "02.mkv"), self.key(s2, "01.mkv")]

        def rows(**conf):
            return [(r.item.season, r.item.episode, r.badge, r.start) for r in L.continue_rows(conf, cat)]
        nxt = "Следующая серия"
        self.assertEqual(rows(), [])
        self.assertEqual(rows(seen={k[0]: 10}), [(1, 2, nxt, None)])
        self.assertEqual(rows(seen={k[0]: 10, k[1]: 20}), [(2, 1, nxt, None)])       # over to the next season
        self.assertEqual(rows(seen={k[2]: 30, k[0]: 10}), [])                       # the last one: nothing to offer
        self.assertEqual(rows(seen={k[0]: 10}, positions={k[1]: [100, 1000, 20]}), [(1, 2, "", 100.0)])
        self.assertEqual(rows(positions={k[1]: [950, 1000, 20]}), [(2, 1, nxt, None)])   # stopped in the credits
        self.assertEqual(rows(seen={k[1]: 10}, positions={k[0]: [100, 1000, 20]}), [(1, 1, "", 100.0)])  # again

    def test_order_and_odd_data(self):
        cat = self.catalog({"": (("Film.mkv", "Other.mkv"), ())})
        conf = {"positions": {self.key("Film.mkv"): [100, 1000, 5], self.key("Other.mkv"): [200, 1000, 9], "x": "?", "y": [1],
                              "z": [None, 5, 1], "yt:abcdefghijk": [60, 600, 7], "https://example.com/v.mp4": [60, 600]},
                "history": [{"src": "https://youtu.be/abcdefghijk", "title": "Clip"}, "?", {"src": 5}]}
        rows = L.continue_rows(conf, cat)
        self.assertEqual([r.title for r in rows], ["Other", "Clip", "Film", "https://example.com/v.mp4"])
        self.assertAlmostEqual(rows[0].progress, 0.2)
        for bad in ({"positions": [], "seen": "?", "history": {}}, {"seen": {"a": None}}):
            self.assertEqual(L.continue_rows(bad, cat) + L.recent_rows(bad, cat), [])

    def test_forget(self):
        a, b = os.path.join(self.lib, "a.mp4"), os.path.join(self.lib, "b.mp4")
        ka, kb = M.resume_key(a), M.resume_key(b)
        st = self.state(history=[{"src": a}, {"src": b}], positions={ka: [1, 2, 3], kb: [1, 2, 3]}, seen={ka: 1, kb: 2}, volume=5)
        L.forget(st.media, [ka])
        self.assertEqual(st.conf, {"history": [{"src": b}], "positions": {kb: [1, 2, 3]}, "seen": {kb: 2}, "volume": 5})
        L.forget_all(st.media)
        self.assertEqual(st.conf, {"history": [], "volume": 5})


class MediaTest(Base):
    """What fling_media learned for the Library."""

    def test_play_ordered_and_add(self):
        st = self.state(shuffle=True)
        items = [{"src": os.path.join(self.lib, f"{i}.mp4"), "title": None} for i in range(9)]
        st.media.play(items, start_at=12, ordered=True)
        self.assertEqual(self.started, [([str(i) for i in range(9)], 12)])
        st.media.add([{"src": os.path.join(self.lib, "x.mp4"), "title": None}])
        self.assertEqual((st.media.count, len(self.started), st.media.order[-1]), (10, 1, 9))

    def test_add_to_nothing_plays(self):
        st = self.state()
        st.media.add([])
        self.assertEqual(self.started, [])
        st.media.add([{"src": os.path.join(self.lib, "x.mp4"), "title": None}])
        self.assertEqual(self.started, [(["x"], None)])

    def test_add_to_a_lone_picture_goes_on(self):
        st = self.state()
        st.media.play([{"src": os.path.join(self.lib, "a.jpg"), "title": None}])
        st.media.phase = "showing"
        st.media.add([{"src": os.path.join(self.lib, "b.jpg"), "title": None}])
        self.assertTrue(st.media.slide.isActive())
        st.media.slide.stop()

    def test_watched_to_the_end(self):
        st = self.state()
        m, key = st.media, M.resume_key(os.path.join(self.lib, "e1.mkv"))
        m._store_pos(key, 400, 1400)
        self.assertNotIn("seen", st.conf)
        m._store_pos(key, 1390, 1400)
        self.assertEqual((list(st.conf["seen"]), st.conf["positions"]), ([key], {}))
        for other in ("yt:abcdefghijk", "https://example.com/a.mp4", M.resume_key("song.mp3"), None):
            m._mark_seen(other)
        m._store_pos(M.resume_key("short.mp4"), 20, 40)           # half a minute long: 20 s is not its end
        self.assertEqual(list(st.conf["seen"]), [key])
        with mock.patch.object(M, "SEEN_KEEP", 3):
            for i in range(6):
                m._mark_seen(f"v{i}.mkv")
        self.assertEqual(len(st.conf["seen"]), 3)

    def test_report_keeps_what_is_watched_private(self):
        import zipfile

        import fling_report
        conf = os.path.join(self.dir, "fling.json")
        with open(conf, "w", encoding="utf-8") as f:
            json.dump({"history": [{"src": "Private film.mkv"}], "positions": {"private film.mkv": [1, 2, 3]},
                       "seen": {"private film.mkv": 1}, "library": {"folders": ["Private folder"]}, "repeat": "all"}, f)
        with mock.patch.object(fling_report.P, "downloads_dir", lambda: self.dir), \
                mock.patch.object(fling_report.P, "LOG", os.path.join(self.dir, "none.log")), \
                mock.patch.object(fling_report.P, "CACHE", self.dir):
            z = fling_report.make(types.SimpleNamespace(CONF=conf, VERSION="0"))
        with zipfile.ZipFile(z) as f:
            text = f.read("report.txt").decode()
        self.assertNotIn("rivate f", text)
        self.assertIn('"repeat": "all"', text)


class CoverTest(Base):
    def test_beside_the_file(self):
        for n in ("Film.mkv", "Film-poster.jpg", "poster.jpg", "banner.jpg"):
            touch(self.lib, "one", n)
        for n in ("a.mkv", "b.mkv", "c.mkv", "b.jpg", "poster.jpg"):
            touch(self.lib, "many", n)
        touch(self.lib, "Show", "Season 1", "01.mkv")
        touch(self.lib, "Show", "folder.jpg")
        L.kinds()
        cat = L.Catalog({self.lib: {"dirs": L.scan_folder_tree(self.lib)[1], "full": False}}, [self.lib])

        def covers(*p):
            return [os.path.relpath(c, self.lib).replace(os.sep, "/")
                    for c in L.cover_files(cat, cat.by_key[M.resume_key(os.path.join(self.lib, *p))])]
        self.assertEqual(covers("one", "Film.mkv"), ["one/Film-poster.jpg", "one/poster.jpg"])
        self.assertEqual(covers("many", "b.mkv"), ["many/b.jpg"])
        self.assertEqual(covers("many", "a.mkv"), [])             # a poster for a hundred films is nobody's
        self.assertEqual(covers("Show", "Season 1", "01.mkv"), ["Show/folder.jpg"])

    def test_inside_the_file(self):
        _, jpg = picture(self.dir, "c.jpg", size=(300, 200))
        n = len

        def be(x, w=4):
            return x.to_bytes(w, "big")

        def safe(x):
            return bytes((x >> s) & 127 for s in (21, 14, 7, 0))

        def atom(kind, body):
            return be(n(body) + 8) + kind + body
        apic = b"\0image/jpeg\0\3cover\0" + jpg
        frames = b"TIT2" + be(3) + b"\0\0\0Hi" + b"APIC" + be(n(apic)) + b"\0\0" + apic
        frames4 = b"APIC" + safe(n(apic)) + b"\0\0" + apic
        pic2 = b"\0JPG\3\0" + jpg
        frames2 = b"PIC" + be(n(pic2), 3) + pic2
        flac = be(3) + be(10) + b"image/jpeg" + be(0) + be(0) * 4 + be(n(jpg)) + jpg
        ilst = atom(b"ilst", atom(b"covr", atom(b"data", be(13) + be(0) + jpg)))
        mp4 = atom(b"ftyp", b"M4A ") + atom(b"moov", atom(b"mvhd", b"\0" * 20) + atom(b"udta", atom(b"meta", be(0) + ilst)))
        tag = b"METADATA_BLOCK_PICTURE=" + base64.b64encode(flac)
        note = b"\3vorbis" + b"\0" * 4 + (1).to_bytes(4, "little") + n(tag).to_bytes(4, "little") + tag
        ogg = b""
        for i in range(0, n(note), 255 * 200):                    # over several Ogg pages, as in a real file
            part = note[i:i + 255 * 200]
            segs = [255] * (n(part) // 255) + [n(part) % 255]
            ogg += b"OggS" + b"\0" * 22 + bytes([n(segs)]) + bytes(segs) + part
        good = {"3.mp3": b"ID3\3\0\0" + safe(n(frames)) + frames, "4.mp3": b"ID3\4\0\0" + safe(n(frames4)) + frames4,
                "2.mp3": b"ID3\2\0\0" + safe(n(frames2)) + frames2, "a.m4a": mp4, "o.ogg": ogg,
                "f.flac": b"fLaC\0" + be(4, 3) + b"\0" * 4 + b"\x86" + be(n(flac), 3) + flac}
        for name, data in good.items():
            img = L.decode_picture(L.embedded_cover(touch(self.lib, name, data=data)), 100)
            self.assertEqual(img.width(), 100, name)
            self.assertIn(img.height(), (66, 67), name)
            for cut in range(0, n(data), max(1, n(data) // 60)):  # a file cut anywhere, or with rubbish in it
                L.embedded_cover(touch(self.lib, "cut" + name, data=data[:cut]))
                L.embedded_cover(touch(self.lib, "cut" + name, data=data[:cut] + b"\xff" * 40 + data[cut:]))
        self.assertIsNone(L.embedded_cover(self.lib))
        self.assertIsNone(L.embedded_cover(os.path.join(self.lib, "none.mp3")))

    def test_broken_and_cloud_pictures(self):
        self.assertIsNone(L.read_picture(touch(self.lib, "x.jpg", data=b"no picture"), 100))
        p, _ = picture(self.lib, "y.png", size=(3000, 1000))
        self.assertEqual(L.read_picture(p, 100).width(), 100)
        st = types.SimpleNamespace(st_mode=stat.S_IFREG, st_size=100, st_file_attributes=0x400000)
        with mock.patch.object(L.os, "stat", lambda p: st):       # only in OneDrive's cloud: not downloaded for a cover
            self.assertIsNone(L.read_picture(p, 100))

    def test_frame_command_opens_local_files_only(self):
        f = touch(self.lib, "a.mp4", data=b"x")
        ran = []

        def popen(cmd, **kw):
            ran.append(cmd)
            raise OSError
        with mock.patch.object(F.P, "popen", popen):
            self.assertIsNone(L.video_frame("ffmpeg", f))
        cmd = ran[0]
        self.assertEqual(cmd[cmd.index("-protocol_whitelist") + 1], "file")
        self.assertEqual(cmd[cmd.index("-i") + 1], "file:" + f)


class EngineTest(Base):
    def test_incremental_and_deleted_index(self):
        touch(self.lib, "a.mp4")
        st = self.state(self.lib)
        w = self.window(st)
        self.assertEqual(w.cat.count, 1)
        w.close()
        self.assertEqual((w.cat.count, w.engine.index), (0, None))
        touch(self.lib, "b.mp4")
        w = self.window(st)
        self.until(lambda: w.cat.count == 2)
        w.close()
        os.remove(os.path.join(self.data, L.INDEX))
        os.remove(os.path.join(self.lib, "a.mp4"))
        w = self.window(st)
        self.until(lambda: w.cat.count == 1)
        self.assertEqual(w.cat.videos[0].title, "b")

    def test_unplugged_folder_stays_listed_and_comes_back(self):
        usb, away = os.path.join(self.lib, "usb"), os.path.join(self.lib, "elsewhere")
        touch(usb, "Film.mp4")
        st = self.state(usb)
        self.window(st).close()
        os.rename(usb, away)
        w = self.window(st)
        self.assertEqual((w.cat.count, w.engine.away(usb)), (1, True))
        self.assertTrue(w.look(w.cat.videos[0])[3])
        self.assertIn("usb", w.status.text())
        w.go(L.VIDEOS)
        w.grid.setCurrentIndex(w.grid.model_.index(0))
        w.act(w.grid)
        self.assertEqual((self.started, w._note), ([], "Файл не найден: Film.mp4"))
        os.rename(away, usb)
        w.engine.recheck()
        self.until(lambda: not w.engine.away(usb))
        w.act(w.grid)
        self.assertEqual(self.started, [(["Film"], None)])

    def test_a_folder_that_hangs_holds_up_nothing(self):
        dead, good = os.path.join(self.lib, "dead"), os.path.join(self.lib, "good")
        touch(good, "a.mp4")
        real, gate = L.scan_folder_tree, threading.Event()
        self.addCleanup(gate.set)

        def scan(root, *a, **k):
            if root == dead:
                gate.wait(30)
                return "away", {}
            return real(root, *a, **k)
        with mock.patch.object(L, "scan_folder_tree", scan), mock.patch.object(L, "volume_of", lambda p: p), \
                mock.patch.object(L, "SLOW", 0.2):
            st = self.state(dead, good)
            w = self.window(st, wait=False)
            self.until(lambda: w.cat.count == 1 and w.engine.away(dead))
            self.assertFalse(w.engine.away(good))
            for _ in range(3):                                    # opened again and again: no pile of stuck threads
                w.close()
                w = self.window(st, wait=False)
                self.until(lambda: w.cat.count == 1)
            # the good folder's thread may still be on its way out: only the stuck one stays
            self.until(lambda: len([t for t in threading.enumerate() if t.name == "fling-library-scan"]) == 1)
            gate.set()
            self.until(lambda: not w.engine.scans.busy())

    def test_closing_stops_and_keeps_what_was_read(self):
        for i in range(60):
            touch(self.lib, f"d{i:02}", "a.mp4")
        st = self.state(self.lib)
        real = os.scandir

        def slow(p):
            time.sleep(0.01)
            return real(p)
        with mock.patch.object(L.os, "scandir", slow):
            w = self.window(st, wait=False)
            self.until(lambda: w.engine.beats[self.lib][1] > 5)
            w.close()
            self.until(lambda: not w.engine.scans.busy(), 3)
        kept = L.load_index(os.path.join(self.data, L.INDEX))[self.lib]["dirs"]
        self.assertTrue(5 < len(kept) < 60)
        self.assertFalse(w._pulse.isActive() or w._again.isActive())
        time.sleep(0.05)
        self.assertEqual([t.name for t in threading.enumerate() if t.name.startswith("fling-library")], [])

    def test_stop_button(self):
        for i in range(60):
            touch(self.lib, f"d{i:02}", "a.mp4")
        real = os.scandir

        def slow(p):
            time.sleep(0.01)
            return real(p)
        with mock.patch.object(L.os, "scandir", slow):
            w = self.window(self.state(self.lib), wait=False)
            self.until(lambda: w.engine.beats[self.lib][1] > 5)
            w.stop.click()
            self.until(lambda: not w.engine.scans.busy() and w.cat.count > 5, 3)
        self.assertLess(w.cat.count, 60)
        self.assertFalse(w.stop.isVisible())

    def test_network_shares_are_never_touched(self):
        st = self.state("\\\\server\\share", "//server/share")
        with mock.patch.object(L.os, "scandir", side_effect=AssertionError("touched")):
            w = self.window(st)
            self.assertEqual(w.engine.folders, [])
            w.add_path("\\\\server\\films")
            self.assertEqual(w._note, M.UNC_ERROR)
        self.assertEqual(st.conf["library"]["folders"], ["\\\\server\\share", "//server/share"])

    def test_the_files_are_left_alone(self):
        picture(self.lib, "Film", "poster.jpg")
        for n in ("Film/Film.mp4", "Show/Season 1/01.mkv", "x.mp3", "p.jpg"):
            touch(self.lib, *n.split("/"), data=b"data")

        def snapshot():
            return {os.path.join(d, n): (os.stat(os.path.join(d, n)).st_mtime_ns, os.stat(os.path.join(d, n)).st_size)
                    for d, ds, fs in os.walk(self.lib) for n in ds + fs}
        before = snapshot()
        st = self.state(self.lib)
        w = self.window(st)
        for tab in range(5):
            w.go(tab)
            QTest.qWait(60)
        L.forget_all(st.media)
        w._remove(self.lib)
        self.until(lambda: w.cat.count == 0)
        self.assertEqual(snapshot(), before)
        self.assertEqual(L.load_index(os.path.join(self.data, L.INDEX)), {})


class WindowTest(Base):
    def setUp(self):
        super().setUp()
        for n in ("Films/Paper Moons.mp4", "Films/Old.avi", "Show/Season 1/01. One.mkv", "Show/Season 1/02. Two.mkv",
                  "Show/Season 2/01. Three.mkv", "Music/Kites/01 Morning.mp3", "Music/Kites/02 River.mp3", "Photos/a.jpg", "Photos/b.jpg"):
            touch(self.lib, *n.split("/"))

    def pick(self, view, *rows):
        view.clearSelection()
        for r in rows:
            view.selectionModel().select(view.model_.index(r), view.selectionModel().SelectionFlag.Select)

    def test_pages(self):
        w = self.window(self.state(self.lib))
        titles = lambda v: [r if isinstance(r, str) else w.look(r)[0] for r in v.model_.rows]  # noqa: E731
        self.assertTrue(w.empty.isVisible())                      # nothing watched yet
        w.go(L.VIDEOS)
        self.assertEqual(titles(w.grid), ["Old", "Paper Moons"])
        w.go(L.SERIES)
        self.assertEqual(titles(w.grid), ["Show"])
        w.clicked(w.grid, w.grid.model_.index(0))
        self.assertEqual(titles(w.list), ["Сезон 1", "1. One", "2. Two", "Сезон 2", "1. Three"])
        self.assertTrue(w.back.isVisible())
        w.back.click()
        self.assertEqual(titles(w.grid), ["Show"])
        w.go(L.MUSIC)
        self.assertEqual(titles(w.list), ["Music / Kites", "01 Morning", "02 River"])
        w.find.setText("mo")
        w._later.stop()
        w.fill()
        self.assertEqual(titles(w.list), ["Видеофайлы", "Paper Moons", "Музыка", "01 Morning"])
        QTest.keyClick(w.find, Qt.Key.Key_Escape)
        w.fill()
        self.assertEqual(w.find.text(), "")
        w.find.setText("no such thing")
        w.fill()
        self.assertEqual(w.empty_text.text(), "Ничего не нашлось.")

    def test_search_cross_goes_with_the_words(self):
        """Another tab, or a series opened from the results, empties the field: its "×" stayed."""
        w = self.window(self.state(self.lib))
        cross = w.find.findChild(QToolButton)
        shown = lambda: cross.isVisible() and cross.property("opacity") != 0  # noqa: E731
        for leave in (lambda: w.go(L.MUSIC), lambda: w._open_found(next(iter(w.cat.shows.values())))):
            w.find.setText("show")
            QTest.qWait(400)
            self.assertTrue(shown())
            leave()
            QTest.qWait(400)                              # it fades out
            self.assertFalse(shown())
            self.assertFalse(w._later.isActive())
            w.go(L.VIDEOS)

    def test_casting(self):
        st = self.state(self.lib)
        w = self.window(st)
        w.go(L.VIDEOS)
        self.pick(w.grid, 1)
        w.to_tv.click()
        self.assertEqual(self.started.pop(), (["Paper Moons"], None))
        with mock.patch.object(st.media, "send") as send:         # an avi: for the TV's own player
            self.pick(w.grid, 0)
            self.assertFalse(w.queue.isEnabled())
            w.to_tv.click()
            send.assert_called_once()
        w.go(L.PHOTOS)
        self.pick(w.grid, 0, 1)
        QTest.keyClick(w.grid, Qt.Key.Key_Return)
        self.assertEqual(self.started.pop(), (["a", "b"], None))
        st.media.clear()
        st.has_media = True                                       # YouTube from a phone, say
        w._bar()
        self.assertFalse(w.queue.isEnabled())
        self.assertEqual(w.queue.toolTip(), L.BUSY_TIP)
        st.has_media = False
        w._bar()
        w.queue.click()
        self.assertEqual((self.started.pop(), st.media.count), ((["a", "b"], None), 2))
        st.ip = None
        w.to_tv.click()
        self.assertEqual((self.started, w._note), ([], "ТВ не выбран. Нажмите «Выбрать ТВ»."))

    def test_from_here_to_the_end(self):
        st = self.state(self.lib, shuffle=True)
        w = self.window(st)
        show = next(iter(w.cat.shows.values()))
        w.open_show(show)
        self.pick(w.list, 2)
        w.menu_for(w.list, w.pos())
        act = next(a for a in w._menu.actions() if a.text() == "Включить отсюда и до конца")
        act.trigger()
        w._menu.close()
        self.assertEqual(self.started, [(["02. Two", "01. Three"], None)])
        self.assertEqual(st.conf["history"][0]["title"], "02. Two")

    def test_continue_and_remove_from_history(self):
        film = os.path.join(self.lib, "Films", "Paper Moons.mp4")
        gone = os.path.join(self.dir, "gone", "Trip.mp4")
        st = self.state(self.lib, positions={M.resume_key(film): [300, 6000, 50]}, resume=False, history=[
            {"src": film, "title": "Paper Moons", "kind": "file"}, {"src": "https://example.com/v", "title": "Clip", "kind": "web"},
            {"src": gone, "title": "Trip", "kind": "file"}])
        w = self.window(st)
        self.until(lambda: w.there.get(M.resume_key(gone)) is False)
        self.assertEqual(len(w.strip.model_.rows), 1)
        self.assertEqual([w.look(r)[3] for r in w.list.model_.rows[1:]], [False, False, True])
        self.pick(w.strip, 0)
        w.act(w.strip)
        self.assertEqual(self.started, [(["Paper Moons"], 300.0)])   # asked for here, also with resuming switched off
        self.pick(w.list, 2)
        self.assertEqual(w.strip.chosen(), [])
        w.act(w.list)
        self.assertEqual(st.casts, [("https://example.com/v", None, "Clip")])
        self.pick(w.strip, 0)
        w._forget(w._history_keys(w.strip.chosen()))
        self.assertEqual((st.conf["positions"], [h["title"] for h in st.conf["history"]]), ({}, ["Clip", "Trip"]))
        self.assertFalse(w.strip.isVisible())
        with mock.patch.object(F, "ask", return_value=False):
            w.clear_history()
        self.assertEqual(len(st.conf["history"]), 2)
        with mock.patch.object(F, "ask", return_value=True):
            w.clear_history()
        self.assertEqual(st.conf["history"], [])
        self.assertTrue(os.path.exists(film))

    def test_a_tv_without_cast_takes_one_file(self):
        st = self.state(self.lib)
        st.send_files = mock.Mock()
        w = self.window(st)
        w.go(L.VIDEOS)
        self.pick(w.grid, 1)
        with mock.patch.object(F.SV, "is_sv", lambda d: True):
            w._bar()
            self.assertFalse(w.queue.isEnabled())
            w.to_tv.click()
        st.send_files.assert_called_once_with([os.path.join(self.lib, "Films", "Paper Moons.mp4")])
        self.assertEqual((self.started, len(st.conf["history"])), ([], 1))

    def test_in_the_open_menu(self):
        from PyQt6.QtWidgets import QMenu
        st, menu, hidden = self.state(), QMenu(), []
        M.fill_open_menu(menu, st, None, before=lambda: hidden.append(1))
        next(a for a in menu.actions() if a.text() == "Медиатека…").trigger()
        self.addCleanup(st._library.close)
        self.assertTrue(st._library.isVisible() and hidden)
        self.assertIs(L.open_library(F, st), st._library)
        self.assertEqual(st._library.empty_text.text(), L.INTRO)

    def test_every_text_has_english(self):
        with open(L.__file__, encoding="utf-8") as f:
            code = f.read().split("import fling_media as M", 1)[1]
        code = re.sub(r'#.*|(?s:""".*?""")|\br"[^"\n]*"', "", code)      # comments and patterns
        known = {ru for ru, _ in F.EN_PHRASES}
        for text in re.findall(r'"([^"\n]*[а-яё][^"\n]*)"', code):
            self.assertIn(text, known)
        for _, en in L.PHRASES:
            self.assertIsNone(re.search("[а-яё]", en, re.I))


class SpeedTest(Base):
    def test_20000_files(self):
        """Generous limits (a busy test machine); the usual numbers are ten times lower."""
        n = 0
        for i in range(400):
            d = os.path.join(self.lib, ("Films", "Show", "Music", "Photos")[i % 4], f"Group {i // 40}", f"Folder {i}")
            os.makedirs(d)
            for j in range(50):
                name = (f"Film {i} {j}.mkv", f"Show {i}.S01E{j + 1:02}.mkv", f"{j:02} Song.mp3", f"IMG_{j}.jpg")[i % 4]
                open(os.path.join(d, name), "wb").close()
                n += 1
        L.kinds()
        times = {}

        def timed(name, fn):
            t = time.perf_counter()
            r = fn()
            times[name] = round(time.perf_counter() - t, 3)
            return r
        _, dirs = timed("scan", lambda: L.scan_folder_tree(self.lib))
        index, cache = {self.lib: {"dirs": dirs, "full": False}}, {}
        path = os.path.join(self.data, L.INDEX)
        timed("save", lambda: L.save_index(path, index))
        self.assertEqual(timed("load", lambda: L.load_index(path)), index)
        cat = timed("catalog", lambda: L.Catalog(index, [self.lib], cache))
        timed("catalog again", lambda: L.Catalog(index, [self.lib], cache))
        self.assertEqual(cat.count, n)
        timed("search", lambda: cat.search("song 4"))
        st = self.state(self.lib)
        w = self.window(st, wait=False)
        self.until(lambda: w.ready and not w.engine.busy(), 60)
        for tab in range(5):
            timed(f"page {tab}", lambda: (w.go(tab), w.grab()))
        timed("page of results", lambda: (w.find.setText("i"), w._later.stop(), w.fill(), w.grab()))
        size = os.path.getsize(path)
        print(f"\nlibrary, {n} files: {times}, index {size / 1024:.0f} KB")
        self.assertLess(size, 2 << 20)
        self.assertLess(times["scan"], 20)
        for k, t in times.items():
            if k != "scan":
                self.assertLess(t, 5, k)


if __name__ == "__main__":
    unittest.main()
