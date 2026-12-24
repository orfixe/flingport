# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The lists of "Optimise TV": sound, and the same on the PC, Android and the Mac."""
import unittest
from collections import Counter
from pathlib import Path

import fling_tvtweaks as W

ROOT = Path(__file__).resolve().parents[2]


class Lists(unittest.TestCase):
    def test_android_and_the_mac_have_the_same_lists(self):
        got = (ROOT / "android/assets/tv-cleanup.json").read_text("utf-8")
        self.assertTrue(got == W.catalogue(), "run: python desktop/fling_tvtweaks.py")

    def test_each_app_is_there_once(self):
        for what in ("pkg", "name"):
            twice = [k for k, n in Counter(getattr(t, what) for t in W.TWEAKS).items() if n > 1]
            self.assertEqual(twice, [], what)

    def test_every_entry_can_be_offered(self):
        for t in W.TWEAKS:
            with self.subTest(t.pkg):
                self.assertTrue(W.valid_pkg(t.pkg.removesuffix(".*")))
                self.assertFalse(W.is_protected(t.pkg))
                self.assertIn(t.risk, W.RISKS)
                self.assertIn(t.vendor, W.VENDORS)
                self.assertTrue(t.ru and t.en and t.src and set(t.src) <= set(W.SOURCES))

    def test_what_a_tv_cannot_start_without(self):
        """Each of these left a real TV without a picture or in a restart loop (CleanYourTV's reports)."""
        for p in ("com.cltv.mal", "com.mediatek.tis", "com.mediatek.tv.service", "com.mediatek.tv.agent", "android.ext.services",
                  "com.android.location.fused", "com.google.android.permissioncontroller", "com.tianci.movieplatform",
                  "com.google.android.overlay.modules.ext.services", "com.android.providers.media", "com.google.android.sdksandbox"):
            self.assertTrue(W.is_protected(p), p)

    def test_apps_people_watch_are_never_in_the_safe_group(self):
        """"All" ticks that whole group."""
        for p in ("com.amazon.amazonvideo.livingroom", "com.netflix.ninja", "com.disney.disneyplus", "com.spotify.tv.android"):
            self.assertEqual(W.tweak_for(p).risk, W.CAUTION, p)

    def test_only_its_own_permissions_count(self):
        ask = "      android.permission.TV_INPUT_HARDWARE\n"
        self.assertTrue(W.drives_inputs("    requested permissions:\n      android.permission.INTERNET\n" + ask + "    install permissions:\n"))
        self.assertFalse(W.drives_inputs("    requested permissions:\n      android.permission.INTERNET\n    install permissions:\n" + ask))
        self.assertFalse(W.drives_inputs(""))


if __name__ == "__main__":
    unittest.main()
