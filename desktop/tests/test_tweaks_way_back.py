# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""An app switched off just before the link broke must stay in "Restore all"."""
import unittest

import fling_tvtweaks as W


class WayBack(unittest.TestCase):
    RES = [W.Result("a.off", True, "disabled-user"), W.Result("b.refused", False, "Exception"), W.Result("c.silent", False, "")]

    @staticmethod
    def tv(error="", disabled=(), said=True):
        d = W.Detection()
        d.error, d.disabled, d.said_disabled = error, set(disabled), said
        return d

    def test_the_link_broke(self):
        self.assertEqual(W.stayed_on(self.RES, self.tv(error="device offline")), [])

    def test_the_link_broke_at_the_last_question(self):
        self.assertEqual(W.stayed_on(self.RES, self.tv(said=False)), [])

    def test_what_was_never_sent_needs_no_way_back(self):
        res = [*self.RES, W.Result("d.unsent", False, "", sent=False), W.Result("e.earlier", False, "", sent=False)]
        for tv in (self.tv(error="device offline"), self.tv(said=False)):
            self.assertEqual(W.stayed_on(res, tv, ["e.earlier"]), ["d.unsent"])

    def test_the_question_that_failed_is_noticed(self):
        class R:
            stdout, stderr = "", ""

            def __init__(self, code):
                self.returncode = code
        for code in (0, 1):
            d = W.detect(lambda a, t: R(code if a[-1] == "-d" else 0))
            self.assertEqual((d.error, d.said_disabled), ("", code == 0))

    def test_the_tv_says_what_is_off(self):
        self.assertEqual(W.stayed_on(self.RES, self.tv(disabled=["a.off", "c.silent"])), ["b.refused"])


if __name__ == "__main__":
    unittest.main()
