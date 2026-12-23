import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import fling_platform as P


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def loads(clock, values, last):
    it = iter(values)

    def load(interval):
        clock.t += interval
        return next(it, last)
    return load


class WaitLoginQuiet(unittest.TestCase):
    def test_calm_system_waits_the_least(self):
        c = Clock()
        self.assertEqual(P.wait_login_quiet(least=15, most=120, load=loads(c, [], 0.05), clock=c), 15)

    def test_busy_then_calm(self):
        c = Clock()
        w = P.wait_login_quiet(least=15, most=120, need=4, load=loads(c, [0.9] * 40, 0.1), clock=c)
        self.assertEqual(w, 44)

    def test_a_spike_restarts_the_count(self):
        c = Clock()
        w = P.wait_login_quiet(least=5, most=120, need=4, load=loads(c, [0.1] * 3 + [0.8], 0.1), clock=c)
        self.assertEqual(w, 8)

    def test_never_calm_stops_at_most(self):
        c = Clock()
        self.assertEqual(P.wait_login_quiet(least=15, most=60, load=loads(c, [], 0.9), clock=c), 60)

    def test_unreadable_load_is_the_fixed_delay(self):
        c = Clock()
        self.assertEqual(P.wait_login_quiet(least=15, most=120, load=loads(c, [], None), clock=c), 15)

    @unittest.skipIf(sys.platform == "darwin", "no processor counters on macOS: the login start is Windows / Linux")
    def test_cpu_load_reads(self):
        v = P.cpu_load(0.2)
        self.assertIsNotNone(v)
        self.assertTrue(0.0 <= v <= 1.0)


class TrayIcon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import fling_app as F
        from PyQt6.QtWidgets import QApplication
        cls.F = F
        cls.app = QApplication.instance() or QApplication([])

    def px(self, x, y, **kw):
        c = self.F.logo_pixmap(64, **kw).toImage().pixelColor(x, y)
        return c.red(), c.green(), c.blue()

    def test_body_colour_follows_the_link(self):
        r, g, b = self.px(4, 32, link=True)
        self.assertGreater(b, r + 80)
        for link in (None, False):
            r, g, b = self.px(4, 32, link=link)
            self.assertLess(abs(b - r), 30)

    def test_dot(self):
        self.assertEqual(self.px(37, 35, link=True), (255, 255, 255))
        self.assertEqual(self.px(37, 35, link=None), (255, 255, 255))
        r, g, b = self.px(37, 35, link=False)
        self.assertTrue(r > 200 and g < 120)
        r, g, b = self.px(37, 35, casting=True)
        self.assertTrue(g > 180 and r < 100)

    def test_tray_dot_is_green_while_the_tv_answers(self):
        r, g, b = self.px(37, 35, link=True, tray=True)
        self.assertTrue(g > 180 and r < 100)
        self.assertEqual(self.px(37, 35, link=None, tray=True), (255, 255, 255))
        r, g, b = self.px(37, 35, link=False, tray=True)
        self.assertTrue(r > 200 and g < 120)


    def test_small_tray_states_are_distinct(self):
        for size in (16, 20, 24, 32):
            icons = [self.F.logo_pixmap(size, link=link, tray=True).toImage()
                     for link in (None, False, True)]
            self.assertNotEqual(icons[0], icons[1])
            self.assertNotEqual(icons[1], icons[2])
            self.assertNotEqual(icons[0], icons[2])


    def test_icon_sets_have_distinct_art_and_offline_stays_recognisable(self):
        F = self.F
        images = []
        for key in F.fling_themes.ICON_SETS:
            image = F.logo_pixmap(32, icon_set=key).toImage()
            self.assertNotIn(image, images)
            images.append(image)
            self.assertEqual(F.logo_pixmap(16, link=False, tray=True, icon_set=key).toImage(),
                             F.logo_pixmap(16, link=False, tray=True, icon_set="fling").toImage())
        self.assertEqual(len(images), 8)


class Wave(TrayIcon):
    def test_frames_differ_and_still_logo_is_unchanged(self):
        F = self.F
        shots = [F.logo_pixmap(64, wave=w).toImage() for w in (None, *range(F.WAVE_FRAMES))]
        for i in range(len(shots)):
            for j in range(i + 1, len(shots)):
                self.assertNotEqual(shots[i], shots[j], (i, j))
        self.assertEqual(F.logo_pixmap(64).toImage(), F.logo_pixmap(64, wave=None).toImage())

    def test_lit_dot_moves_to_the_tv(self):
        for w, (x, y) in enumerate(((16, 12), (23, 16), (30, 21))):
            c = self.F.logo_pixmap(64, wave=w).toImage().pixelColor(x, y)
            self.assertEqual((c.red(), c.green(), c.blue()), (255, 255, 255), w)


class LinkStep(unittest.TestCase):
    def run_checks(self, checks, known=None):
        import fling_app as F
        fails, said = 0, []
        for on in checks:
            known, fails, say = F.link_step(known, fails, on)
            said.append(say)
        return said

    def test_first_state_is_silent(self):
        self.assertEqual(self.run_checks([True, True]), [None, None])
        self.assertEqual(self.run_checks([False, False, False]), [None, None, None])

    def test_down_after_two_failed_checks_then_up(self):
        self.assertEqual(self.run_checks([True, False, False, False, True, True]),
                         [None, None, False, None, True, None])

    def test_one_failed_check_is_nothing(self):
        self.assertEqual(self.run_checks([True, False, True, False, True]), [None] * 5)

    def test_unknown_changes_nothing(self):
        self.assertEqual(self.run_checks([True, None, False, None, False]), [None, None, None, None, False])

    def test_up_after_a_start_with_the_tv_off(self):
        self.assertEqual(self.run_checks([False, False, True]), [None, None, True])

    def test_english(self):
        import fling_app as F
        old = F.LANG
        F.LANG = "en"
        try:
            self.assertEqual(F.tr("«Living Room» не отвечает"), "“Living Room” is not responding")
            self.assertEqual(F.tr("«{name}» не отвечает"), "“{name}” is not responding")
            self.assertEqual(F.tr("«Living Room» на связи"), "“Living Room” is reachable")
        finally:
            F.LANG = old


if __name__ == "__main__":
    unittest.main()
