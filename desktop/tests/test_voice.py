# SPDX-License-Identifier: MIT
"""Spoken commands: the microphone button, the download it asks for, when speech ends, the recogniser's process.
No microphone is opened and nothing is downloaded here. `Real` runs the real recogniser on speech made by a
synthesiser, if FLING_VOICE_TEST names a folder with ru/ and en/ (the files of fling_voice.MODELS under their
names here) and speech-ru.wav ("сделай тише") and speech-en.wav ("open youtube"), 16 kHz mono.
Run: python -m unittest discover -s desktop/tests"""
import array
import hashlib
import io
import math
import os
import random
import shutil
import sys
import threading
import unittest
import wave
from unittest import mock

import test_command as TC

import fling_platform as P  # noqa: E402

A, C, spin = TC.A, TC.C, TC.spin
import fling_tools as T  # noqa: E402
import fling_voice as V  # noqa: E402

REAL = os.environ.get("FLING_VOICE_TEST", "")


def sound(seconds, loud, seed=1):
    r = random.Random(seed)
    return array.array("h", [int(loud * math.sin(i / 9) + r.gauss(0, 12)) for i in range(int(seconds * V.RATE))]).tobytes()


def blocks(pcm, ms=100):
    n = V.RATE * 2 * ms // 1000
    return [pcm[i:i + n] for i in range(0, len(pcm), n)]


class FakeRec:
    """P.MicRecorder that "hears" what the test gives it."""
    made: list = []

    def __init__(self):
        self.on, self.feed, self.hz = False, None, 0
        FakeRec.made.append(self)

    available = staticmethod(lambda: None)

    def start(self, on_chunk, hz=8000):
        self.feed, self.hz, self.on = on_chunk, hz, True

    def stop(self):
        self.on = False


class FakeEar:
    says = "сделай тише"
    made: list = []

    def __init__(self, lang, hint):
        self.lang, self.hint, self.closed, self.got = lang, hint, False, b""
        FakeEar.made.append(self)

    def text(self, pcm):
        self.got = pcm
        if isinstance(self.says, Exception):
            raise self.says
        return self.says

    def close(self):
        self.closed = True


class Base(TC.Base):
    def setUp(self):
        super().setUp()
        FakeRec.made, FakeEar.made, FakeEar.says = [], [], "сделай тише"
        for what in (mock.patch.object(P, "MicRecorder", FakeRec), mock.patch.object(V, "Ear", FakeEar),
                     mock.patch.object(T, "ROOT", self.data), mock.patch.dict(sys.modules, sherpa_onnx=mock.MagicMock(__spec__=mock.Mock()))):
            what.start()
            self.addCleanup(what.stop)
        self.have = mock.patch.object(V, "ready", lambda lang: True)

    def listen(self, **conf):
        self.have.start(); self.addCleanup(self.have.stop)
        s, tv = self.make(**conf)
        self.bar.b_mic.pressed.emit(); self.bar.b_mic.released.emit()            # a click
        self.assertTrue(spin(lambda: FakeRec.made and FakeRec.made[-1].on and self.com.voice.ear and self.com.text in ("Слушаю… Скажите команду.", "Listening… Say a command.")))
        return s, tv, FakeRec.made[-1]

    def speak(self, rec, pcm=None):
        for b in blocks(pcm if pcm is not None else sound(0.5, 0) + sound(1, 4000) + sound(1.5, 0)):
            rec.feed(b)


class Button(Base):
    def test_spoken_done_and_said(self):
        s, tv, rec = self.listen()
        self.assertEqual((rec.hz, self.com.voice.state, self.com.text), (16000, "listen", "Слушаю… Скажите команду."))
        self.assertEqual(self.shown(), {"cancel"})
        self.speak(rec)                                        # silence ends it: no second click
        self.assertTrue(spin(lambda: tv.volume_info["level"] == 25 and not self.com.busy))
        self.assertTrue(spin(lambda: not rec.on))
        self.assertEqual(self.bar.line.text(), "«сделай тише»\nГромкость 25%.")
        self.assertEqual(self.shown(), {"undo"})
        self.assertGreater(len(FakeEar.made[0].got), V.RATE * 2)
        self.bar.b_undo.click()
        self.assertTrue(spin(lambda: not self.com.busy))
        self.assertEqual((tv.volume_info["level"], self.com.heard), (30, ""))

    def test_a_second_click_and_letting_go_end_it_too(self):
        s, tv, rec = self.listen()
        self.speak(rec, sound(0.3, 0) + sound(0.6, 4000))
        self.assertEqual(self.com.voice.state, "listen")
        self.bar.b_mic.pressed.emit()
        self.assertTrue(spin(lambda: tv.volume_info["level"] == 25 and not self.com.busy))
        self.bar.b_mic.pressed.emit()
        self.assertTrue(spin(lambda: FakeRec.made[-1] is not rec and FakeRec.made[-1].on and self.com.voice.ear))
        self.speak(FakeRec.made[-1], sound(0.3, 0) + sound(0.6, 4000))
        self.com.voice.held_from -= 1                          # held for a second
        self.bar.b_mic.released.emit()
        self.assertTrue(spin(lambda: tv.volume_info["level"] == 20 and not self.com.busy))

    def test_nothing_said(self):
        s, tv, rec = self.listen()
        self.speak(rec, sound(V.NO_SPEECH + 0.2, 0))
        self.assertTrue(spin(lambda: self.com.voice.state == ""))
        self.assertEqual((self.com.kind, self.com.text, tv.keys), ("hint", V.NOTHING, []))
        self.assertTrue(FakeEar.made[0].closed)

    def test_a_microphone_that_is_off(self):
        s, tv, rec = self.listen()
        self.speak(rec, bytes(int(V.RATE * 2 * (V.NO_SPEECH + 0.2))))
        self.assertTrue(spin(lambda: self.com.kind == "error"))
        self.assertIn("Микрофон не даёт звука", self.com.text)
        if P.IS_WIN:
            self.assertEqual(self.com.fix[1], "ms-settings:privacy-microphone")

    def test_cancel_and_a_closed_panel_turn_the_microphone_off(self):
        s, tv, rec = self.listen()
        self.bar.b_cancel.click()
        self.assertTrue(spin(lambda: not rec.on))
        self.assertEqual((self.com.voice.state, self.com.text), ("", "Отменено."))
        self.bar.b_mic.pressed.emit()
        self.assertTrue(spin(lambda: FakeRec.made[-1] is not rec and FakeRec.made[-1].on))
        self.panel.hide()
        self.assertTrue(spin(lambda: not FakeRec.made[-1].on))
        self.assertEqual((self.com.voice.state, self.com.text, tv.volume_info["level"]), ("", "", 30))

    def test_not_understood_is_there_to_correct(self):
        FakeEar.says = "сделай тишу"
        s, tv, rec = self.listen()
        self.speak(rec)
        self.assertTrue(spin(lambda: self.com.kind == "hint"))
        self.assertTrue(self.bar.line.text().replace("\xa0", " ").startswith("«сделай тишу»\nНе понял"), self.bar.line.text())
        self.bar.open_btn.click()
        self.assertEqual(self.bar.edit.text(), "сделай тишу")

    def test_a_wrong_command_is_there_to_correct_too(self):
        s, tv, rec = self.listen()
        self.speak(rec)
        self.assertTrue(spin(lambda: tv.volume_info["level"] == 25 and not self.com.busy))
        self.bar.open_btn.click()
        self.assertEqual((self.bar.edit.text(), self.bar.edit.selectedText()), ("сделай тише",) * 2)

    def test_a_microphone_that_goes_away(self):
        with mock.patch.object(V, "STALL", 0.3), mock.patch.object(V, "OPENING", 0.3):
            s, tv, rec = self.listen()
            self.assertTrue(spin(lambda: self.com.kind == "error", 5))             # not one block came
            self.assertTrue(spin(lambda: not rec.on and FakeEar.made[0].closed))
            self.bar.b_mic.pressed.emit()
            self.assertTrue(spin(lambda: FakeRec.made[-1] is not rec and FakeRec.made[-1].on and self.com.voice.ear))
            self.speak(FakeRec.made[-1], sound(0.3, 0) + sound(0.6, 4000))         # unplugged in mid-sentence
            self.assertTrue(spin(lambda: tv.volume_info["level"] == 25 and not self.com.busy, 5))
            self.assertTrue(spin(lambda: not FakeRec.made[-1].on))

    def test_the_rest_of_a_word_doesnt_turn_the_tv_off(self):
        FakeEar.says = "выключи"
        s, tv, rec = self.listen()
        self.speak(rec)
        self.assertTrue(spin(lambda: self.com.question))
        self.assertEqual((self.com.question, tv.keys), (C.OFF_HEARD, []))
        self.bar.b_no.click()
        self.assertEqual((tv.keys, self.com.question), ([], None))

    def test_a_recogniser_that_fails(self):
        FakeEar.says = OSError("x")
        s, tv, rec = self.listen()
        self.speak(rec)
        self.assertTrue(spin(lambda: self.com.kind == "error"))
        self.assertIn("Не получилось распознать", self.com.text)


class Download(Base):
    def setUp(self):
        super().setUp()
        self.web = {"a/one": b"x" * 300000, "two": b"y" * 10}
        m = V.Model("demo", "https://example.com/rev/", tuple(
            (p.split("/")[-1], p, len(b), hashlib.sha256(b).hexdigest()) for p, b in self.web.items()))
        self.asked = []

        def get(url, timeout=30, headers=None):
            self.asked.append(url)
            r = io.BytesIO(self.web[url.removeprefix("https://example.com/rev/")])
            r.headers, r.status = {"Content-Length": str(len(r.getvalue()))}, 200
            return r
        for what in (mock.patch.dict(V.MODELS, ru=m), mock.patch.object(T, "_open", get)):
            what.start()
            self.addCleanup(what.stop)

    def press(self, yes):
        self.make()
        self.bar.b_mic.pressed.emit(); self.bar.b_mic.released.emit()
        self.assertIn("0 МБ с huggingface.co", self.com.question)
        self.assertEqual((self.asked, FakeRec.made), ([], []))
        (self.bar.b_yes if yes else self.bar.b_no).click()

    def test_only_after_a_yes_and_once(self):
        self.press(True)
        self.assertTrue(spin(lambda: self.com.voice.state == "" and self.com.kind == "ok"))
        self.assertTrue(V.ready("ru"))
        self.assertEqual(len(self.asked), 2)
        self.assertEqual(FakeRec.made, [])                     # it doesn't listen by itself
        self.bar.b_mic.pressed.emit()
        self.assertEqual(self.com.voice.state, "listen")
        self.com.cancel()
        V.remove()
        self.assertFalse(V.ready("ru"))

    def test_a_command_meanwhile(self):
        go = threading.Event()
        self.addCleanup(go.set)
        real = T._open

        def slow(*a, **k):
            go.wait(10)
            return real(*a, **k)
        with mock.patch.object(T, "_open", slow):
            self.press(True)
            self.assertEqual(self.com.voice.state, "load")
            self.say("тише")
            self.assertEqual((self.com.voice.state, self.com.text), ("load", "Громкость 25%."))
            go.set()
            self.assertTrue(spin(lambda: V.ready("ru") and self.com.voice.state == ""))

    def test_no(self):
        self.press(False)
        self.assertEqual((self.asked, self.com.voice.state, V.ready("ru")), ([], "", False))

    def test_a_file_that_isnt_the_one_is_not_kept(self):
        self.web["two"] = b"z" * 10
        self.press(True)
        self.assertTrue(spin(lambda: self.com.kind == "error"))
        self.assertIn("Не удалось скачать распознавание речи", self.com.text)
        self.assertFalse(V.ready("ru"))
        self.web["two"] = b"y" * 10
        self.asked.clear()
        self.bar.b_mic.pressed.emit(); self.bar.b_yes.click()
        self.assertTrue(spin(lambda: V.ready("ru")))
        self.assertEqual(len(self.asked), 1)                   # the good one wasn't downloaded again

    def test_a_closed_panel_takes_the_question_away(self):
        self.make()
        self.bar.b_mic.pressed.emit()
        self.panel.hide()
        spin(lambda: False, 0.05)
        self.assertEqual((self.com.question, self.com.voice.state), (None, ""))
        self.panel.show()                                      # its Yes stayed there and did nothing
        self.assertEqual((self.bar.b_yes.isHidden(), self.bar.line.isHidden()), (True, True))


class Sound(unittest.TestCase):
    def test_when_speech_ends(self):
        for quiet, loud in ((0, 4000), (0, 300), (500, 5000)):                  # a room with noise too
            e = V.Ending()
            got = [e.feed(b) for b in blocks(sound(0.5, quiet) + sound(1.5, loud) + sound(0.6, quiet) + sound(0.5, loud) + sound(2, quiet))]
            self.assertIn("end", got, (quiet, loud))
            self.assertAlmostEqual(got.index("end") / 10, 0.5 + 1.5 + 0.6 + 0.5 + V.QUIET_END, delta=0.25, msg=str((quiet, loud)))

    def test_who_speaks_at_once_is_heard(self):
        for quiet in (0, 300):
            e = V.Ending()
            got = [e.feed(b) for b in blocks(sound(0.9, 5000) + sound(2, quiet))]
            self.assertIn("end", got, quiet)
            self.assertGreater(e.spoke, 0.7)

    def test_it_ends_in_any_case(self):
        e = V.Ending()
        got = [e.feed(b) for b in blocks(sound(0.3, 0) + sound(V.LONGEST, 4000))]
        self.assertAlmostEqual(got.index("end") / 10, V.LONGEST, delta=0.15)

    def test_any_microphone_gives_16_khz(self):
        for rate, ch in ((16000, 1), (44100, 1), (48000, 2)):
            r, tone = P._Resampler(rate, ch, 16000), array.array("h")
            for i in range(rate):
                tone.extend([int(8000 * math.sin(2 * math.pi * 440 * i / rate))] * ch)
            b = tone.tobytes()
            out = array.array("h", b"".join(r.feed(b[i:i + 1920 * ch]) for i in range(0, len(b), 1920 * ch)))
            self.assertAlmostEqual(len(out), 16000, delta=5)
            crossings = sum(x < 0 <= y for x, y in zip(out, out[1:]))
            self.assertAlmostEqual(crossings, 440, delta=2)

    def test_hints(self):
        h = V.hints(C.PH.Names(apps=["Окко", "Netflix", "ТВ 24"], scenes=["Кино вечером"], tvs=["Living room"])).split("/")
        self.assertTrue({"окко", "кино вечером"} <= set(h))
        self.assertFalse({"netflix", "тв 24", "living room"} & set(h))

    def test_both_languages(self):
        for ru, en in V.EN:
            self.assertEqual(ru.count("%"), en.count("%"), ru)
            self.assertFalse(any("а" <= c <= "я" for c in en.lower()), en)


@unittest.skipUnless(REAL, "FLING_VOICE_TEST: the real recogniser and speech for it")
class Real(unittest.TestCase):
    def test_the_process(self):
        import tempfile
        root = tempfile.mkdtemp(prefix="Профиль Анны ")         # the library can't open its word list by such a path
        self.addCleanup(shutil.rmtree, root, True)
        app = os.path.join(os.path.dirname(os.path.abspath(V.__file__)), "fling_app.py")
        w = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")                      # no console, as Fling.exe
        cmd = [w if os.path.exists(w) else sys.executable, app]
        with mock.patch.object(T, "ROOT", root), mock.patch.object(P, "self_command", lambda *a: [*cmd, *a]):
            for lang, want in (("ru", "сделай тише"), ("en", "open youtube")):
                shutil.copytree(os.path.join(REAL, lang), V.folder(lang))
                self.assertTrue(V.ready(lang))
                for name, _, _, sha in V.MODELS[lang].files:
                    self.assertEqual(V._sha(os.path.join(V.folder(lang), name)), sha)
                with wave.open(os.path.join(REAL, f"speech-{lang}.wav")) as f:
                    pcm = f.readframes(f.getnframes())
                got = V.Ear(lang, "/".join(V.HINTS)).text(pcm)
                self.assertEqual(got.casefold().strip(" ."), want)
            os.remove(os.path.join(V.folder("ru"), "words.vocab"))                            # it ends its process, not ours
            with self.assertRaises(OSError):
                V.Ear("ru", "").text(pcm)


if __name__ == "__main__":
    unittest.main()
