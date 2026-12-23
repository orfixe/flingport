# SPDX-License-Identifier: MIT
"""What makes the start and the open panel light: work done only when it is needed, with the same result."""
import json
import os
import random
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
DESKTOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESKTOP))
import fling_app as F  # noqa: E402
import fling_i18n_packs as PK  # noqa: E402
import fling_iconfit as FIT  # noqa: E402
import fling_langs as L  # noqa: E402
from PyQt6.QtGui import QImage, QPixmap  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

APP = QApplication.instance() or QApplication([])


class Start(unittest.TestCase):
    def test_what_a_start_leaves_alone(self):
        """A fresh process: no language pack and no TV library before they are asked for."""
        code = ("import json, sys, fling_app as F, fling_i18n_packs as P\n"
                "a = F.ATV()\n"
                "out = [len(P._FILES), 'androidtvremote2' in sys.modules, 'fling_help_shots' in sys.modules]\n"
                "P.translate_en('de', 'Language')\n"
                "out.append(len(P._FILES))\n"
                "print('OUT' + json.dumps(out)); sys.stdout.flush(); import os; os._exit(0)\n")
        with tempfile.TemporaryDirectory() as prof:
            os.makedirs(os.path.join(prof, "Fling"))
            Path(prof, "Fling", "fling.json").write_text('{"lang": "en"}', encoding="utf-8")
            env = {**os.environ, "FLING_PROFILE": prof, "QT_QPA_PLATFORM": "offscreen", "PYTHONUTF8": "1"}
            r = subprocess.run([sys.executable, "-c", code], cwd=DESKTOP, env=env, capture_output=True,
                               text=True, encoding="utf-8", timeout=120)
        line = next((x for x in r.stdout.splitlines() if x.startswith("OUT")), None)
        self.assertIsNotNone(line, r.stderr[-800:])
        packs = len(L.CODES) - len(L.WHOLE)
        self.assertEqual(json.loads(line[3:]), [packs, False, False, packs - 1])


class Packs(unittest.TestCase):
    def setUp(self):
        PK._load_packs()
        self.addCleanup(PK._load_packs)

    def test_one_language_at_a_time(self):
        n = len(PK._FILES)
        self.assertTrue(PK.WELCOME.get("fr"))
        self.assertIn("de", PK.PACKS)
        self.assertEqual(PK.PACKS["de"]["Language"], "Sprache")
        self.assertEqual(len(PK._FILES), n - 2)
        for code in ("ru", "en", "xx", "", None):
            self.assertIsNone(PK.PACKS.get(code))
            self.assertNotIn(code, PK.PACKS)
        with self.assertRaises(KeyError):
            PK.PACKS["xx"]
        self.assertEqual(len(PK._FILES), n - 2)
        self.assertEqual(sorted(PK.PACKS), sorted(L.CODES - set(L.WHOLE)))      # the whole: all of them
        self.assertFalse(PK._FILES)

    def test_already_translated_is_known_without_a_look_before(self):
        self.assertTrue(PK.is_packed("de", "Sprache"))

    def test_a_look_keeps_nothing(self):
        n = len(PK._FILES)
        got = PK.look("de")
        self.assertEqual(len(PK._FILES), n)
        self.assertEqual(got, PK.get_pack("de"))
        self.assertIs(PK.look("de"), PK.get_pack("de"))        # in use: the same one
        self.assertEqual(PK.look("xx"), {})

    def test_asked_from_several_threads(self):
        for _ in range(5):
            PK._load_packs()
            gate, got = threading.Barrier(8), []

            def ask():
                gate.wait()
                got.append((PK.translate_en("ja", "Language"), PK.is_packed("ja", PK.translate_en("ja", "Language"))))
            ts = [threading.Thread(target=ask) for _ in range(8)]
            [t.start() for t in ts]
            [t.join() for t in ts]
            self.assertEqual(set(got), {(PK.PACKS["ja"]["Language"], True)})


class SameResult(unittest.TestCase):
    def test_english(self):
        """The phrases passed over are ones that could not have matched."""
        self.assertTrue(all(len(a[0]) >= len(b[0]) for a, b in zip(F.EN_PHRASES, F.EN_PHRASES[1:])))
        for ru, en in F.EN_PHRASES:                     # a text without Russian is given back as it is
            if ru.isascii():
                self.assertEqual(ru, en)

        def plain(text):
            for ru, en in F.EN_PHRASES:
                if ru in text:
                    text = text.replace(ru, en)
            for rx, rep in F.EN_REGEX:
                text = rx.sub(rep, text)
            return text
        rnd = random.Random(3)
        both = [x for p in F.EN_PHRASES for x in p]
        texts = [rnd.choice(both) for _ in range(500)] + ["", "…", "12 с", "OK"]
        texts += [rnd.choice(both) + rnd.choice([" ", "", ": ", "»"]) + rnd.choice(both) for _ in range(500)]
        for t in texts:
            self.assertEqual(F._to_en(t), plain(t), t)

    def test_ink(self):
        def plain(img):
            w, h, far = img.width(), img.height(), 0.0
            for y in range(h):
                xs = [x for x in range(w) if img.pixelColor(x, y).alpha() > 24]
                if xs:
                    far = max(far, abs(y + .5 - h / 2) / (h / 2),
                              abs(xs[0] - w / 2) / (w / 2), abs(xs[-1] + 1 - w / 2) / (w / 2))
            return far
        rnd = random.Random(4)
        for n in (0, 1, 1, 2, 5):
            img = QImage(24, 20, QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(0)
            for _ in range(n):
                img.setPixel(rnd.randrange(24), rnd.randrange(20), rnd.choice((24, 25, 255)) << 24)
            self.assertEqual(FIT._ink(img), plain(img))


class VolumeOverAdb(unittest.TestCase):
    """The panel reads the level over ADB (an adb.exe start) only when the TV doesn't say it itself."""

    def reads(self, known):
        s = SimpleNamespace(_refreshing=False, starting=False, device={"ip": "192.0.2.10"}, ip="192.0.2.10",
                            adb_ok=lambda: True, browser_tab=None, _cast_missed=0, _cast_status={}, _scanned=True,
                            volume=50, _yt_learn=lambda *_: None, media=mock.Mock(), changed=mock.Mock(),
                            _vol_timer=mock.Mock(), _vol_busy=False)
        s._vol_timer.isActive.return_value = False
        s.bg = lambda fn, done: done(fn(), None)
        with mock.patch.object(F, "tv_volume_known", lambda _s: known), \
                mock.patch.object(F, "current_tab", lambda _t: None), \
                mock.patch.object(F, "CAST", SimpleNamespace(available=True, info=lambda ip: {"volume": 30})), \
                mock.patch.object(F, "adb_volume", return_value=(3, 15)) as adb:
            F.State.refresh(s)
        return adb.call_count, s.volume

    def test_the_tv_says_it(self):
        self.assertEqual(self.reads({"level": 5, "max": 15, "muted": False}), (0, 30))

    def test_it_does_not(self):
        self.assertEqual(self.reads(None), (1, 20))


class Memory(unittest.TestCase):
    def test_covers_are_kept_by_size(self):
        with mock.patch.dict(F.Artwork.cache, clear=True):
            for i in range(30):                                     # YouTube's own: as many as fit
                F.Artwork.keep(f"y{i}", QPixmap(480, 360))
            self.assertEqual(list(F.Artwork.cache), [f"y{i}" for i in range(12, 30)])
            F.Artwork.keep("poster", QPixmap(2000, 2000))           # larger than all there is room for
            self.assertEqual(list(F.Artwork.cache), ["poster"])
            F.Artwork.keep("small", QPixmap(64, 64))
            self.assertEqual(list(F.Artwork.cache), ["small"])
            for i in range(40):
                F.Artwork.keep(f"s{i}", QPixmap(64, 64))
            self.assertEqual(len(F.Artwork.cache), F.Artwork.CACHE_MAX)

    def test_the_closed_guide_goes(self):
        F.T = F.Theme(APP, {})
        self.addCleanup(setattr, F.HelpWindow, "last", None)
        holder = SimpleNamespace(_help=None, _view=None)
        with mock.patch.object(F, "PANEL", []):
            F.open_help(holder)
            w = holder._help
            self.assertFalse(w._unused.isActive())
            key = w.topics[2]["key"]
            w.show_topic(key)
            w._let_go()                                             # on the screen: stays
            self.assertIs(holder._help, w)
            w.hide()
            self.assertTrue(w._unused.isActive())
            holder._view = w                                        # sliding in the panel: not yet
            w._let_go()
            self.assertIs(holder._help, w)
            holder._view = None
            w._let_go()
            self.assertIsNone(holder._help)
            self.assertFalse(F._HELP_PM)
            F.open_help(holder)                                     # opened again: where it was
            self.assertIsNot(holder._help, w)
            self.assertEqual(holder._help._key, key)
            self.assertTrue(holder._help.nav[key].isChecked())
            holder._help.hide()
            holder._help.deleteLater()


if __name__ == "__main__":
    unittest.main()
