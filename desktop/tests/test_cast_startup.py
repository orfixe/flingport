# SPDX-License-Identifier: MIT
"""Exercise the real entry point in a child, with a stub CLI and no TV."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid

ENTRY = Path(__file__).resolve().parents[1] / "fling_app.py"
CHILD = """
import os, runpy, sys, types
entry = sys.argv[1]
sys.argv = [entry, "--catt", "cast", "film with spaces.mp4", "--title", "Кино"]
cli = types.ModuleType("catt.cli")
def main():
    assert sys.argv == ["catt", "cast", "film with spaces.mp4", "--title", "Кино"]
    assert "fling_widgetui" not in sys.modules
    assert "fling_remote" not in sys.modules
    assert "fling_settings" not in sys.modules
    assert "fling_cast_client" in sys.modules
    from pychromecast import dial, socket_client
    from fling_cast_client import _CastSockets
    assert isinstance(socket_client.socket, _CastSockets)
    assert dial._fling_direct
    print("helper ready")
    return 17
cli.main = main
sys.modules["catt"] = types.ModuleType("catt")
sys.modules["catt.cli"] = cli
runpy.run_path(entry, run_name="__main__")
"""


class CastStartup(unittest.TestCase):
    def child(self, *args):
        env = dict(os.environ, PYTHONUTF8="1", QT_QPA_PLATFORM="offscreen",
                   FLING_PROFILE=str(Path(tempfile.gettempdir()) / ("cast-test-" + uuid.uuid4().hex)))
        return subprocess.run([sys.executable, "-B", *args], env=env, encoding="utf-8",
                              capture_output=True, timeout=30)

    def test_helper_preserves_arguments_and_exit_code(self):
        result = self.child("-c", CHILD, str(ENTRY))
        self.assertEqual(result.returncode, 17, result.stderr)
        self.assertEqual(result.stdout.strip(), "helper ready")

    def test_real_version(self):
        result = self.child(str(ENTRY), "--catt", "--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("catt", result.stdout.lower())

    def test_import_does_not_dispatch(self):
        result = self.child("-c", """
import sys
sys.path.insert(0, sys.argv[1])
sys.argv = ["fling_app.py", "--catt", "--version"]
import fling_app
assert callable(fling_app.main)
print("panel imported")
""", str(ENTRY.parent))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("panel imported", result.stdout)
