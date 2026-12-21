# SPDX-License-Identifier: MIT
"""A TV's own name is never translated, also with the English interface. In a process of its own:
install_translation changes Qt's setters for good."""
import os
import subprocess
import sys
import unittest

DESKTOP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
NAME = "Телевизор в гостиной"
CODE = """
import sys
sys.path.insert(0, sys.argv[1])
from PyQt6.QtWidgets import QApplication, QLabel
import fling_app as F
app = QApplication([])
F.LANG = "en"
F.T = F.Theme(app, {})
F.install_translation()
name = sys.argv[2]
out = []
for w in (F.NameLabel(11), F.OneLine(11, plain=True), F.OneLine(11)):
    for width in (600, 40):
        w.resize(width, 20)
        w.setText(""); w.setText(name)
        w._elide()
        out.append(ascii((w.shown(), w.toolTip())))
print("\\n".join(out))
"""


class Names(unittest.TestCase):
    def test_a_name_is_not_translated(self):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        r = subprocess.run([sys.executable, "-c", CODE, DESKTOP, NAME], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        got = [eval(x) for x in r.stdout.split("\n") if x.startswith("(")]
        for shown, tip in (got[0], got[2]):              # name labels, wide enough
            self.assertEqual((shown, tip), (NAME, ""))
        for shown, tip in (got[1], got[3]):              # too narrow: cut, the whole name in the tooltip
            self.assertTrue(shown.startswith("Т") or shown == "…", shown)
            self.assertEqual(tip, NAME)
        self.assertTrue(got[4][0].startswith("TV"), got[4])  # the interface's own words still are


if __name__ == "__main__":
    unittest.main()
