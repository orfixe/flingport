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
    F.P.RemoteKeyHook.start = lambda self: None      # the real keyboard stays alone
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
        # the column's two pages: every key has its name, whole, and nothing hangs below the picture
        for page in (0, 1):
            w.show_page(page)
            app.processEvents()
            for b in w.findChildren(F.QAbstractButton):
                if not b.isVisible() or not b.text():
                    continue
                seen.append(b.text())
                if b.fontMetrics().horizontalAdvance(b.text()) > b.width() - 6:
                    bad.append(f"{size} page {page}: {b.text()} is cut")
            if w.side.height() > w.host.height():
                bad.append(f"{size} page {page}: the column is {w.side.height()} px, the picture {w.host.height()}")
            if shots:
                F.time.sleep(0.4); app.processEvents()
                w.grab().save(os.path.join(shots, f"live-{lang}-{size}-page{page}.png"))
        w.show_page(0)
        # the keyboard switch: arrows and WASD are the remote; off, or a text field on the TV: typing
        if w.hint.text().endswith("…"):
            bad.append(f"{size}: the line under the picture is cut: {w.hint.text()}")
        keys = []
        st.tv_key = keys.append
        for vk in (0x57, 0x25, 0x45, 0x51, 0x1B + 0x40):       # W, left, E, Q, [
            w._live_key(vk, False)
        w._live_key(0x45, True)                      # OK held: once
        if keys != [F.KEY[k] for k in ("up", "left", "ok", "back")]:
            bad.append(f"{size}: keys {keys}")
        on = [w._keyhook.on]
        st.tv_field = {"value": ""}
        st.field_changed.emit(st.tv_field)
        on.append(w._keyhook.on)
        st.tv_field = None
        st.field_changed.emit(None)
        w.kb_switch.sw.click()
        on += [w._keyhook.on, st.conf["live_keys"]]
        w.kb_switch.sw.click()
        if on + [w._keyhook.on] != [True, False, False, False, True]:
            bad.append(f"{size}: the switch {on}")
        # a start that fails before scrcpy says why and offers another try
        w._opening = True
        st._set(last_error="E42")
        if not w.retry.isVisible() or "E42" not in w.msg.text():
            bad.append(f"{size}: a failed start is not told")
        keys = []
        st.tv_key = keys.append
        w._escape()
        if keys or w.isVisible():
            bad.append(f"{size}: Esc without a picture closes the window")
        w.show()
        w.container = 1
        w._escape()
        w.container = None
        if keys != [F.KEY["back"]]:
            bad.append(f"{size}: Esc over the picture is Back")
        w.hide()
    print("RESULT " + json.dumps({"bad": bad, "seen": seen}))
    sys.stdout.flush()
    os._exit(0)


class LiveTour(unittest.TestCase):
    def run_in(self, lang):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
            with open(os.path.join(home, "screen.json"), "w", encoding="utf-8") as f:   # room for "Large"
                json.dump({"screens": [{"name": "test", "x": 0, "y": 0, "width": 1920, "height": 1080,
                                        "logicalDpi": 96, "dpr": 1}]}, f)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen:configfile=screen.json", PYTHONIOENCODING="utf-8")
            if sys.platform == "win32":
                env.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
            r = subprocess.run([sys.executable, os.path.abspath(__file__), "child", lang, home],
                               capture_output=True, text=True, encoding="utf-8", env=env, cwd=home, timeout=120)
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
