import sys
import unittest
from unittest import mock

from PyQt6.QtWidgets import QApplication, QPushButton

import fling_app as F

app = QApplication.instance() or QApplication(sys.argv)
if F.T is None:
    F.T = F.Theme(app, {"theme": "dark"})


class SegmentedLang(unittest.TestCase):
    def test_item_texts_go_through_the_translated_setter(self):
        seen = []
        orig = QPushButton.setText

        def spy(self, text):
            seen.append(text)
            return orig(self, text)

        with mock.patch.object(QPushButton, "setText", spy):
            F.Segmented(["Пульт", "Стрелки"], 0, lambda i: None)
        self.assertIn("Пульт", seen)
        self.assertIn("Стрелки", seen)


if __name__ == "__main__":
    unittest.main()
