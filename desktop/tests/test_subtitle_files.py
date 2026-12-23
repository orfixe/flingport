# SPDX-License-Identifier: MIT
"""Subtitle files as they come: damaged, without a header, beside other episodes."""
import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fling_app  # noqa: E402,F401
import fling_media as M  # noqa: E402

ASS = "[Events]\nFormat: Layer, Start, End, Style, Text\nDialogue: 0,0:00:01.00,0:00:02.00,Default,One\\N\\NTwo\n"


class Files(unittest.TestCase):
    def test_one_bad_byte_keeps_utf8(self):
        raw = "Привет, это субтитры".encode() * 3
        self.assertIn("это субтитры", M.decode_text(raw + b"\xff" + raw))
        self.assertTrue(M.decode_text(raw[:-1]).startswith("Привет"))
        self.assertEqual(M.decode_text("Привет, это субтитры".encode("cp1251")), "Привет, это субтитры")
        self.assertEqual(M.decode_text("Café à la crème".encode("cp1252")), "Café à la crème")

    def test_another_episode(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("Show 1.mkv", "Show 10.srt", "Show 10.ru.srt"):
                open(os.path.join(d, n), "w").close()
            self.assertIsNone(M.find_subtitles(os.path.join(d, "Show 1.mkv")))
            open(os.path.join(d, "Show 1.ru.srt"), "w").close()
            self.assertEqual(os.path.basename(M.find_subtitles(os.path.join(d, "Show 1.mkv"))), "Show 1.ru.srt")

    def test_vtt_without_its_header(self):
        self.assertTrue(M.to_vtt("00:00:01.000 --> 00:00:02.000\nHi\n", "vtt").startswith("WEBVTT\n\n00:00"))
        self.assertEqual(M.to_vtt("WEBVTT\n\nx", "vtt"), "WEBVTT\n\nx")

    def test_an_empty_line_in_ass(self):
        self.assertIn("One\nTwo\n", M.to_vtt(ASS, "ass"))


if __name__ == "__main__":
    unittest.main()
