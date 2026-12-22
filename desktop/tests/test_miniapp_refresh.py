"""An own mini app added by an earlier FlingPort gets the newer files that come with this one."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fling_widgets as W

NAME = "MMM-FlingPortBack"


class Refresh(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        src = next(p for p in W.bundled() if os.path.basename(p) == NAME)
        self.new = W.Package(W.read_package(src))
        lib = W.Library(self.root)
        lib.install(self.new, self.new.permissions, [], {"config": {"a": 1}, "height": 0})
        self.folder = lib.folder(NAME)

    def _age(self, version):
        p = os.path.join(self.folder, "package.json")
        with open(p, encoding="utf-8") as f:
            pj = json.load(f)
        pj["version"] = version
        with open(p, "w", encoding="utf-8") as f:
            json.dump(pj, f)
        with open(os.path.join(self.folder, NAME + ".css"), "ab") as f:
            f.write(b"\n/* old */\n")

    def _css(self):
        with open(os.path.join(self.folder, NAME + ".css"), "rb") as f:
            return f.read()

    def test_an_older_copy_is_replaced_and_keeps_its_settings(self):
        self._age("0.9.0")
        lib = W.Library(self.root)
        self.assertNotIn(b"/* old */", self._css())
        self.assertEqual(lib.get(NAME)["config"], {"a": 1})

    def test_the_same_version_is_left_alone(self):
        self._age(self.new.version)
        W.Library(self.root)
        self.assertIn(b"/* old */", self._css())

    def test_a_newer_copy_is_left_alone(self):
        self._age("99.0.0")
        W.Library(self.root)
        self.assertIn(b"/* old */", self._css())


if __name__ == "__main__":
    unittest.main()
