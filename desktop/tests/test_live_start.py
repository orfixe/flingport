# SPDX-License-Identifier: MIT
"""LIVE from the click to the first frame: every start ends in the picture or in a reason with
"Try again"; a change of codec looks for one window; "Large" fits a zoomed 1080p screen.
In a process of its own (a QApplication, a home that isn't the user's); scrcpy and the TV are played here."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

DESKTOP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def app_module(lang: str, home: str):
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
    F.P.RemoteKeyHook.start = lambda self: None      # the real keyboard stays alone
    return app, F


def sizes(lang: str, home: str) -> dict:
    app, F = app_module(lang, home)
    F.LiveWindow.start = lambda self: None
    av = F.QGuiApplication.primaryScreen().availableGeometry()
    got = {}
    for tips in (True, False):
        for size in ("S", "M", "L"):
            st = F.State()
            st.conf["live_size"] = size
            st.conf["live_tour_done"] = not tips
            F.open_live(st)
            w = st._live
            app.processEvents(); app.processEvents()
            g = w.frameGeometry()
            got[f"{size}{' with tips' if tips else ''}"] = [av.contains(g), g.width(), g.height()]
            w.hide()
    return got


def keys(lang: str, home: str) -> dict:
    app, F = app_module(lang, home)
    F.LiveWindow.start = lambda self: None
    F.P.LiveKeyHook.active = property(lambda self: self.on, lambda self, v: None)   # LIVE is in front
    from PyQt6.QtTest import QTest
    paired = [False]
    F.State.tv_paired = property(lambda self: paired[0])
    st = F.State()
    st.conf["live_tour_done"] = True
    st.conf["live_size"] = "S"
    F.open_live(st)
    w = st._live
    app.processEvents()
    h, sent = w._keyhook, []
    h.on_key = lambda vk, shift, rep: sent.append(vk)

    def taken():
        """W, E, comma, Z, 1 and then the arrow, Enter, Backspace, Esc: which ones the hook takes."""
        out = []
        for vk in (0x57, 0x45, 0xBC, 0x5A, 0x31, 0x25, 0x0D, 0x08, 0x1B):
            out.append(int(h._event(vk, True, lambda: False, lambda: False)))
            h._event(vk, False, lambda: False, lambda: False)
        return "".join(map(str, out))
    got = {"adb": taken(), "adb hint": w.hint.text().replace("\u00a0", " ")}
    paired[0] = True
    st.changed.emit()
    got["paired"] = taken()
    got["paired hint"] = w.hint.text().replace("\u00a0", " ")
    seen = []

    def in_menu():
        m = app.activePopupWidget()
        seen.append(taken())
        st.changed.emit()                            # news from the TV doesn't switch it on again
        seen.append(taken())
        m.close()
        seen.append(taken())                         # the Enter that chose is still held
    w.show_page(1)
    F.QTimer.singleShot(50, in_menu)
    w._quality_popup()
    QTest.qWait(200)
    seen.append(taken())
    m = w.health.menu()
    m.popup(w.pos())
    seen.append(taken())
    m.close()
    QTest.qWait(200)
    seen.append(taken())
    got["menus"] = seen
    return got


def start(lang: str, home: str) -> dict:
    app, F = app_module(lang, home)
    from PyQt6 import QtCore
    got: dict = {}

    class Proc(QtCore.QObject):
        """scrcpy, as far as TvScreen and LiveWindow see it."""
        ProcessState = QtCore.QProcess.ProcessState
        ProcessError = QtCore.QProcess.ProcessError
        ProcessChannelMode = QtCore.QProcess.ProcessChannelMode
        readyReadStandardOutput = QtCore.pyqtSignal()
        finished = QtCore.pyqtSignal(int, object)
        errorOccurred = QtCore.pyqtSignal(object)
        all: list = []
        broken = False

        def __init__(self, parent=None):
            super().__init__(parent)
            self.st, self.text, self.args = self.ProcessState.NotRunning, b"", []
            Proc.all.append(self)

        def __getattr__(self, name):                 # setProgram, setWorkingDirectory…
            if name.startswith("set"):
                return lambda *a: None
            raise AttributeError(name)

        def setArguments(self, a): self.args = a
        def state(self): return self.st
        def errorString(self): return "E2"
        def readAllStandardOutput(self): return self.text

        def start(self):
            if Proc.broken:
                self.errorOccurred.emit(self.ProcessError.FailedToStart)
                return
            self.st = self.ProcessState.Running

        def say(self, text):
            self.text = text.encode()
            self.readyReadStandardOutput.emit()

        def end(self, code):
            self.st = self.ProcessState.NotRunning
            self.finished.emit(code, None)

        def terminate(self): self.end(1)
        kill = terminate

    real = QtCore.QProcess
    Proc.__name__ = "QProcess"
    QtCore.QProcess = Proc
    looked, win = [], [0, False]

    def window_by_title(title):
        looked.append(title)
        return tuple(win)
    F.P.window_by_title = window_by_title
    F.P.find_scrcpy = lambda: os.path.join(home, "scrcpy.exe")
    F.P.ping_ms = lambda ip: 1.0
    F._adb_quick = lambda ip: False
    F._probe_encoders = lambda ip: {"h264": False, "h265": True}
    jobs = []
    F.State.bg = lambda self, fn, done=None, own=False: jobs.append((fn, done))

    def run_jobs():
        while jobs:
            fn, done = jobs.pop(0)
            try:
                r, e = fn(), None
            except Exception as ex:
                r, e = None, ex
            if done:
                done(r, e)

    def wait(ms):
        loop = QtCore.QEventLoop()
        QtCore.QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def live():
        jobs.clear(); looked.clear(); Proc.all.clear(); Proc.broken = False
        win[:] = [0, False]
        st = F.State()
        st.conf["live_tour_done"] = True
        st.device = {"name": "TV", "ip": "192.0.2.7"}
        F.open_live(st)
        wait(120)                                    # showEvent starts it after 50 ms
        return st, st._live

    def told(w):
        return [w.retry.isVisible(), w.msg.isVisible(), w.msg.text().replace("\u00a0", " ")]

    # no ADB on the TV: the reason, and another try
    F._adb_ready_error = lambda ip, what: what + " работает через ADB — включите его: «Подключение…» → ADB."
    st, w = live()
    run_jobs()
    got["no adb"] = told(w)
    # closed and opened again while the first check still runs: its answer is told as well
    w.close()
    F.open_live(st); wait(120)
    w.close()
    F.open_live(st); wait(120)
    got["jobs"] = len(jobs)
    run_jobs()
    got["reopened"] = told(w)
    w.close()

    F._adb_ready_error = lambda ip, what: None
    # closed while it was connecting: no picture without its window
    st, w = live()
    w.close()
    run_jobs()
    got["closed meanwhile"] = [p.state() == p.ProcessState.Running for p in Proc.all]
    # scrcpy itself doesn't start
    st, w = live()
    Proc.broken = True
    run_jobs()
    got["broken"] = told(w)
    w.close()

    # the window exists, hidden: the message stays; shown: adopted
    st, w = live()
    run_jobs()
    hwnd = 0x7FFFFFF0                                # nobody's
    win[:] = [hwnd, False]
    wait(150)
    got["hidden"] = [w.container, w._owned == hwnd, w.msg.isVisible()]
    # ~20 s: said so, but the picture is taken when it comes after all
    w._tries = 499
    wait(100)
    got["late"] = told(w)
    win[1] = True
    wait(350)
    got["shown"] = [w.container == hwnd, w.msg.isVisible(), w.retry.isVisible()]
    # no frame for some seconds: said under the picture; the first frame takes it away
    w._status(""); w._blank = 0
    for _ in range(3):
        w._check_health()
    got["blank"] = w.status_text
    Proc.all[-1].say("INFO: 0 fps\nINFO: 24 fps\n")
    w._check_health()
    got["frames"] = w.status_text
    Proc.all[-1].say("INFO: 0 fps\n")
    for _ in range(4):
        w._check_health()
    got["still"] = w.status_text

    # the TV's H.265 encoder fails: H.264 instead, no "closed" in between, one search, the new window
    fails = []
    fail, w._fail = w._fail, lambda text: (fails.append(text), fail(text))
    first = Proc.all[-1]
    win[:] = [0, False]
    first.say("ERROR: Capture/encoding error: android.media.MediaCodec$CodecException\n")
    looked.clear()
    got["codec"] = [any("h265" in a for a in first.args), any("h265" in a for a in Proc.all[-1].args),
                    len(Proc.all), list(fails), w.container, w.msg.isVisible()]
    wait(300)
    got["one search"] = [len(set(looked)), looked[:1] == [w.title], len(looked) <= 9]
    # scrcpy gives up: its own words
    Proc.all[-1].say("ERROR: E42\n")
    Proc.all[-1].end(1)
    got["gave up"] = told(w)
    w.close()
    QtCore.QProcess = real
    return got


@unittest.skipUnless(sys.platform == "win32", "the LIVE window is Windows only")
class LiveStart(unittest.TestCase):
    maxDiff = None

    def run_in(self, what, lang, width=1920, height=1080):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
            with open(os.path.join(home, "screen.json"), "w", encoding="utf-8") as f:
                json.dump({"screens": [{"name": "test", "x": 0, "y": 0, "width": width, "height": height,
                                        "logicalDpi": 96, "dpr": 1}]}, f)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen:configfile=screen.json", PYTHONIOENCODING="utf-8")
            env.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
            r = subprocess.run([sys.executable, os.path.abspath(__file__), "child", what, lang, home],
                               capture_output=True, text=True, encoding="utf-8", env=env, cwd=home, timeout=120)
        line = next((x for x in (r.stdout or "").splitlines() if x.startswith("RESULT ")), None)
        self.assertIsNotNone(line, r.stderr[-2000:])
        return json.loads(line[7:])

    def check(self, lang, adb, late, broken, gave_up, blank):
        got = self.run_in("start", lang)
        self.assertEqual(got, {
            "no adb": [True, True, adb], "jobs": 1, "reopened": [True, True, adb],
            "closed meanwhile": [False], "broken": [True, True, broken],
            "hidden": [None, True, True], "late": [True, True, late], "shown": [True, False, False],
            "blank": blank, "frames": "", "still": "",
            "codec": [True, False, 2, [], None, True], "one search": [1, True, True],
            "gave up": [True, True, gave_up]})

    def test_russian(self):
        self.check("ru", "Экран работает через ADB — включите его: «Подключение…» → ADB.", "Экран ТВ не появился.",
                   "Экран ТВ не открылся: E2", "Экран ТВ закрылся: E42",
                   "ТВ пока не передаёт картинку. Если он спит, включите его.")

    def test_english(self):
        self.check("en", "Screen works over ADB — turn it on: “Connection…” → ADB.", "The TV screen didn't appear.",
                   "The TV screen didn't open: E2", "The TV screen closed: E42",
                   "The TV isn't sending a picture yet. If it's asleep, turn it on.")

    def test_letters_type_without_a_paired_remote_and_menus_keep_their_keys(self):
        all_, none = "111111111", "000000000"
        for lang, adb, paired in (("ru", "Буквы печатают на ТВ.", "стрелки или WASD"),
                                  ("en", "Letters type on the TV.", "arrows or WASD")):
            got = self.run_in("keys", lang)
            self.assertEqual((got["adb"], got["paired"]), ("000001111", all_))
            self.assertIn(adb, got["adb hint"])      # whole at the smallest size
            self.assertIn(paired, got["paired hint"])
            self.assertEqual(got["menus"], [none, none, none, all_, none, all_])

    def test_every_size_fits_a_zoomed_1080p_screen(self):
        for width, height in ((1536, 816), (1280, 672)):      # 125 % and 150 %, less the taskbar
            for name, (fits, w, h) in self.run_in("sizes", "ru", width, height).items():
                self.assertTrue(fits, f"{name}: {w}x{h} on {width}x{height}")


if __name__ == "__main__":
    if len(sys.argv) > 4 and sys.argv[1] == "child":
        print("RESULT " + json.dumps({"start": start, "sizes": sizes, "keys": keys}[sys.argv[2]](sys.argv[3], sys.argv[4])))
        sys.stdout.flush()
        os._exit(0)
    unittest.main()
