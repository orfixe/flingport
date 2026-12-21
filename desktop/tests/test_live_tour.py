# SPDX-License-Identifier: MIT
"""The first LIVE's two tips (fling_welcome.LiveTips): shown once, whole at every size, in both languages.
In a process of its own: it needs a QApplication and a home that isn't the user's."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

DESKTOP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def child(lang: str, home: str, shots: str) -> None:
    for k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        os.environ[k] = home                         # never the user's fling.json
    sys.path.insert(0, DESKTOP)
    from PyQt6.QtGui import QFont
    from PyQt6.QtWidgets import QApplication
    import fling_app as F
    app = QApplication([])
    if sys.platform == "win32":                      # the offscreen platform has no system font
        app.setFont(QFont("Segoe UI", 9))
    app.setQuitOnLastWindowClosed(False)
    conf = F.load_conf()
    conf["lang"] = lang
    F.LANG = lang
    F.T = F.Theme(app, conf)
    app.setStyleSheet(F.app_css())
    F.install_translation()
    F.P.force_foreground = lambda *a: True
    F.cast_scan = lambda *a, **k: []
    for n in ("refresh", "scan", "check_online"):
        setattr(F.State, n, lambda *a, **k: None)
    F.LiveWindow.start = lambda self: None           # no scrcpy, no TV
    bad, seen = [], []
    for size in ("S", "M", "L"):
        st = F.State()
        st.conf.pop("live_tour_done", None)
        st.conf["live_size"] = size
        F.open_live(st)
        w = st._live
        app.processEvents(); app.processEvents()
        tips = w.tips
        if tips is None:
            bad.append(f"{size}: no tips")
            continue
        height = w.height()
        for i in range(2):
            app.processEvents()
            seen.append(tips.title.text())
            if tips.body.heightForWidth(tips.body.width()) > tips.body.height():
                bad.append(f"{size} {i}: text is cut")
            if tips.title.fontMetrics().horizontalAdvance(tips.title.text()) > tips.title.width():
                bad.append(f"{size} {i}: title is cut")
            if w.height() != height:
                bad.append(f"{size} {i}: the window jumped")
            if not tips.spot.isVisible():
                bad.append(f"{size} {i}: nothing is outlined")
            if shots:
                F.time.sleep(0.4); app.processEvents()
                w.grab().save(os.path.join(shots, f"live-{lang}-{size}-{i + 1}.png"))
            bottom = w.frameGeometry().bottom()
            tips.go_next()
        app.processEvents()
        if w.tips is not None or not st.conf.get("live_tour_done"):
            bad.append(f"{size}: not finished")
        if w.height() >= height or not w.hint_row.isVisible() or w.frameGeometry().bottom() != bottom:
            bad.append(f"{size}: the strip left a gap")
        w.show_tips()
        if w.tips is not None:
            bad.append(f"{size}: shown twice")
        m = w.more_btn.menu()
        w._more_menu(m)
        seen += [a.text() for x in (m, *(a.menu() for a in m.actions() if a.menu())) for a in x.actions()]
        for b in w.findChildren(F.QToolButton):
            if b.isVisible() and b.width() < b.sizeHint().width() and b.text():
                bad.append(f"{size}: {b.text()} is cut")
        if shots:
            app.processEvents()
            w.grab().save(os.path.join(shots, f"live-{lang}-{size}-plain.png"))
            m.adjustSize(); m.grab().save(os.path.join(shots, f"menu-{lang}-{size}.png"))
        w.hide()
    print("RESULT " + json.dumps({"bad": bad, "seen": seen}))
    sys.stdout.flush()
    os._exit(0)


class LiveTour(unittest.TestCase):
    def run_in(self, lang):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8")
            if sys.platform == "win32":
                env.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
            r = subprocess.run([sys.executable, os.path.abspath(__file__), "child", lang, home],
                               capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
        line = next((x for x in (r.stdout or "").splitlines() if x.startswith("RESULT ")), None)
        self.assertIsNotNone(line, r.stderr[-2000:])
        got = json.loads(line[7:])
        self.assertEqual(got["bad"], [])
        return got["seen"]

    def test_russian(self):
        self.assertIn("1/2 · Управляйте прямо по картинке", [t.replace("\u00a0", " ") for t in self.run_in("ru")])

    def test_english(self):
        for title in self.run_in("en"):
            self.assertFalse(any("а" <= c <= "я" for c in title.lower()), title)


if __name__ == "__main__":
    if len(sys.argv) > 3 and sys.argv[1] == "child":
        child(sys.argv[2], sys.argv[3], os.environ.get("LIVE_SHOTS", ""))
    unittest.main()
