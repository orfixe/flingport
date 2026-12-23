# SPDX-License-Identifier: MIT
"""Words of the real windows that stayed Russian or English in the other languages: a button that got
its text in the constructor, two phrases joined into one label. A process per language.
Run: python -m unittest discover -s desktop/tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def child(lang: str, home: str) -> None:
    for k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        os.environ[k] = home                                   # never the user's fling.json / TVs
    sys.path.insert(0, os.path.join(HERE, ".."))
    from PyQt6.QtWidgets import QApplication, QLabel
    app = QApplication([])
    import fling_app as F
    import fling_gateway as GW
    F.LANG = lang
    F.T = F.Theme(app, {})
    F.install_translation()
    F.P.RemoteKeyHook.start = lambda *a, **k: None
    for n in ("refresh", "scan", "check_online"):
        setattr(F.State, n, lambda *a, **k: None)
    st = F.State()
    panel = F.Panel(st)
    st._panel_ref = panel
    GW.attach(st)
    F.open_settings(panel, "cast")
    got = {"retry": F.LiveWindow(st).retry.text(), "code": [w.text() for w in panel.yt_box.findChildren(QLabel)],
           "cast": [w.text() for w in panel._settings.pages["cast"].findChildren(QLabel)]}
    print("RESULT " + json.dumps(got), flush=True)
    os._exit(0)


class EveryWord(unittest.TestCase):
    def test_nothing_is_left_in_another_language(self):
        for lang in ("en", "de", "ar", "be"):
            with self.subTest(lang), tempfile.TemporaryDirectory(prefix="fling-test-") as home:
                env = dict(os.environ, FLING_NO_GUARD="1", FLING_PROFILE=home, QT_QPA_PLATFORM="offscreen",
                           PYTHONIOENCODING="utf-8")
                r = subprocess.run([sys.executable, os.path.abspath(__file__), "child", lang, home], env=env,
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
                line = [x for x in r.stdout.splitlines() if x.startswith("RESULT ")]
                self.assertTrue(line, r.stderr[-1500:])
                got = json.loads(line[0][7:])
                self.assertNotEqual(got["retry"], "Повторить")
                words = " ".join(got["code"] + got["cast"])
                for ru in ("Введите 12 цифр", "Горячая клавиша действует"):
                    self.assertNotIn(ru, words)
                if lang != "en":
                    for en in ("Enter the 12 digits", "The hotkey works"):
                        self.assertNotIn(en, words)


if __name__ == "__main__":
    child(*sys.argv[2:4]) if sys.argv[1:2] == ["child"] else unittest.main()
