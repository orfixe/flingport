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


if __name__ == "__main__":
    unittest.main()
