# SPDX-License-Identifier: MIT
"""The model on this PC (fling_local): the stand-in for the Messages API answers instead of llama.cpp, and small
files stand in for the downloads.  Run: python -m unittest discover -s desktop/tests"""
import hashlib
import io
import os
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from unittest import mock

import test_ai as TAI
import test_ai_ui as TU
from fake_claude import call, text

A, U, AI = TU.A, TU.U, TU.AI
import fling_local as L  # noqa: E402
import fling_platform as P  # noqa: E402
import fling_tools as T  # noqa: E402


@unittest.skipUnless(TAI.HAS_SDK, "the anthropic package is not installed")
class Commands(TU.Base):
    def local(self, *script):
        f = self.fake(*script)
        s, tv = self.make()
        s.ai = AI.AiSettings(s.conf, A.save_conf, TU.MemorySecrets())
        s.ai.store("local", AI.Model(L.NAME, L.NAME, False, (0.0, 0.0, 0.0)), None)
        for p in (mock.patch.object(L, "_server", lambda stopped: (f.url, TU.KEY)), mock.patch.object(L, "_later")):
            p.start()
            self.addCleanup(p.stop)
        return f, s, tv

    def test_one_request_and_flingports_own_words(self):
        f, s, tv = self.local([call("set_volume", 0, level=20), call("sleep_timer", 1, minutes=90)])
        self.say("сделай как в кино, через полтора часа я усну")
        self.assertEqual(self.com.text.replace("\xa0", " "), "Громкость 20%. ТВ выключится через 90 мин.")
        self.assertEqual(len(f.paths), 1)

    def test_nothing_does_nothing_even_beside_an_action(self):
        f, s, tv = self.local([call("tv_power", 0, on=False), call("nothing", 1)])
        self.say("погаси-ка лампу на кухне")
        self.assertEqual((tv.keys, self.com.kind), ([], "ok"))
        self.assertIn("Не понял", self.com.text)

    def test_an_action_that_is_not_offered(self):
        f, s, tv = self.local([call("open_link", 0, url="https://example.com/")])
        self.say("покажи мне что-то такое эдакое")
        self.assertEqual((self.com.question, tv.keys), (None, []))

    def test_words_instead_of_an_action(self):
        f, s, tv = self.local([text("I turned off the TV.")])
        self.say("сделай как в кино")
        self.assertEqual((self.com.kind, tv.keys), ("error", []))
        self.assertNotIn("turned off", self.com.text)


@unittest.skipUnless(TAI.HAS_SDK, "the anthropic package is not installed")
class Page(TU.Page):
    """Settings; the tests of the other places run here once more, with nothing to download."""

    def test_download_progress_cancel_and_on(self):
        f, s, p = self.page([call("change_volume", 0, by=-10)])
        got = L.Load(T.Job("localai", "install"), before=L.SIZE // 2 + 1)
        with mock.patch.object(L, "load", None), mock.patch.object(L, "ready", lambda: got.ended and not got.why),                 mock.patch.object(L, "_server", lambda stopped: (f.url, TU.KEY)), mock.patch.object(L, "_later"),                 mock.patch.object(L, "start_download", lambda: setattr(L, "load", got)):
            p._pick("local")
            self.assertEqual((p.test.text().replace(" ", " "), p.key.isHidden(), p.get.isHidden()), ("Скачать и включить (1,3 ГБ)", True, True))
            p.test.click()
            self.assertIn("50%", p.status.text())
            p.test.click()
            self.assertTrue(got.job.cancel.is_set())
            got.ended = True
            self.assertTrue(TU.spin(lambda: s.ai.ready, 10))
            self.assertEqual((s.ai.data["place"], p.get.isHidden()), ("local", False))


class Checked(unittest.TestCase):
    def test_the_words_count(self):
        for say, chosen, want in (
                ("отмотай минуты на две назад", [("seek", {"seconds": 120})], [("seek", {"seconds": -120})]),
                ("перемотай рекламу, секунд тридцать", [("seek", {"seconds": -30})], [("seek", {"seconds": 30})]),
                ("чтобы погас минут через сорок", [("sleep_timer", {"minutes": 60})], [("sleep_timer", {"minutes": 40})]),
                ("через полтора часа выключи", [("sleep_timer", {"minutes": 60}), ("tv_power", {"on": False})], [("sleep_timer", {"minutes": 90})]),
                ("гаси телек, идём спать", [("tv_power", {"on": False}), ("sleep_timer", {"minutes": 1440})], [("tv_power", {"on": False})]),
                ("не делай громче", [("change_volume", {"by": -10})], []),
                ("don't turn it off", [("tv_power", {"on": False})], []),
                ("ничего не разобрать, прибавь", [("change_volume", {"by": 15})], [("change_volume", {"by": 15})]),
                ("телек не выключать", [("tv_power", {"on": False})], []),
                ("не слышу, сделай погромче", [("change_volume", {"by": -10})], [("change_volume", {"by": 10})]),
                ("не расслышал, верни на десять секунд", [("seek", {"seconds": 10})], [("seek", {"seconds": -10})]),
                ("отмени таймер", [("sleep_timer", {"minutes": 0})], [("sleep_timer", {"minutes": 0})]),
                ("включи ютуб", [("open_app", {"name": "YouTube"})], [("open_app", {"name": "YouTube"})])):
            with self.subTest(say):
                self.assertEqual(L.checked(say, chosen), want)

    def test_odd_arguments_are_left_for_the_check_of_the_actions(self):
        for args in ({}, {"x": 5}, {"seconds": "ten"}, [], None, {"seconds": 5, "x": 1}):
            self.assertEqual(L.checked("назад", [("seek", args)]), [("seek", args)])


class Files(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("llama-server.exe" if P.IS_WIN else "llama-server", "x")
        self.web = {"https://x.invalid/e": b.getvalue(), "https://x.invalid/m": b"model" * 100}
        rel = [T.Release("1", u, n, len(self.web[u]), hashlib.sha256(self.web[u]).hexdigest())
               for u, n in (("https://x.invalid/e", "e.zip"), ("https://x.invalid/m", "m.gguf"))]

        def opened(url, timeout=30, headers=None):
            r = io.BytesIO(self.web[url])
            r.headers, r.status = {"Content-Length": str(len(self.web[url]))}, 200
            return r
        for p in (mock.patch.object(T, "ROOT", d.name), mock.patch.object(L, "ENGINE", rel[0]), mock.patch.object(L, "MODEL", rel[1]),
                  mock.patch.object(T, "_open", opened), mock.patch.object(L, "load", None)):
            p.start()
            self.addCleanup(p.stop)

    def fetch(self):
        d = L.start_download()
        end = time.monotonic() + 10
        while not d.ended and time.monotonic() < end:
            time.sleep(0.01)
        return d

    def test_download_and_remove(self):
        self.assertFalse(L.ready())
        self.assertIsNone(self.fetch().why)
        self.assertTrue(L.ready())
        L.remove()
        self.assertFalse(L.ready() or os.path.exists(L.root()))

    def test_another_file_is_not_taken(self):
        self.web["https://x.invalid/m"] = b"other" * 100
        self.assertIn("контрольная сумма", self.fetch().why)
        self.assertFalse(L.ready())

    def test_without_the_files(self):
        with self.assertRaises(AI.AiError) as e:
            L.choose("сделай потише", [], AI.Usage())
        self.assertEqual(e.exception.code, "local_gone")


class Ends(unittest.TestCase):
    @unittest.skipUnless(P.IS_WIN, "Windows only")
    def test_the_server_ends_with_a_killed_flingport(self):
        here = os.path.dirname(P.__file__)
        code = ("import sys, subprocess, time; sys.path.insert(0, sys.argv[1]); import fling_platform as P; "
                "p = P.popen([sys.executable, '-c', 'import time; time.sleep(60)']); P.die_with_us(p); print(p.pid, flush=True); time.sleep(60)")
        p = subprocess.Popen([sys.executable, "-c", code, here], stdout=subprocess.PIPE, text=True, creationflags=0x08000000)
        pid = int(p.stdout.readline())
        import ctypes
        k = ctypes.WinDLL("kernel32")
        k.OpenProcess.restype = ctypes.c_void_p
        h = k.OpenProcess(0x00100000, False, pid)
        self.assertTrue(h)
        p.kill()
        p.wait()
        p.stdout.close()
        self.assertEqual(k.WaitForSingleObject(ctypes.c_void_p(h), 5000), 0)
        k.CloseHandle(ctypes.c_void_p(h))


if __name__ == "__main__":
    unittest.main()
