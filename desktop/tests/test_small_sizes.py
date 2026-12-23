# SPDX-License-Identifier: MIT
"""Small windows: every text of Settings (all pages) and of Studio fits, in every language, at the
sizes a 1024×600 or a 1366×768 screen leaves at 100…200 % scaling. Nothing is cut or pushed out,
nothing scrolls sideways; an ellipsis only in names and titles from outside, whole in the tooltip.

The windows are the real ones, off screen, on demo data. One process per language.
The panel, its second window and Mini at their narrowest: test_text_fits.
Run: python -m unittest tests.test_small_sizes"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fit_font  # noqa: E402

DESKTOP = os.path.dirname(HERE)
# logical pixels: 720 is Settings' own least; the others are what fit_window leaves on
# 1366×768 at 200 % and on 1024×600 at 200 %
SETTINGS = ((720, 460), (587, 330), (440, 258))
SETUP = ((590, 620), (500, 400), (440, 258))
TOOLS = ((600, 700), (520, 400), (440, 258))
STUDIO = ((900, 560), (660, 400), (512, 300), (338, 300))


def _widest(lay, room) -> list:
    """The innermost rows and widgets that need more than `room`: whose fault the width is."""
    m = lay.contentsMargins()
    if lay.parentWidget() is not None and lay.parentWidget().objectName() != "page":
        room -= m.left() + m.right()
    out = []
    for i in range(lay.count()):
        it = lay.itemAt(i)
        w = it.widget()
        if w is not None and w.isHidden():
            continue
        if it.minimumSize().width() > room:
            inner = it.layout() or (w.layout() if w is not None else None)
            text = getattr(w, "text", lambda: "")() or type(it.layout() or w).__name__
            out += (_widest(inner, room) if inner is not None else []) or [(it.minimumSize().width(), room, text[:50])]
    if not out and lay.minimumSize().width() > room:
        texts = [getattr(w, "text", lambda: "")() for w in (lay.itemAt(i).widget() for i in range(lay.count())) if w]
        out = [(lay.minimumSize().width(), room, type(lay).__name__, texts[:4])]
    return out


def audit(F, top, where) -> list:
    """What does not fit in the shown window `top`."""
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtWidgets import QAbstractButton, QLabel, QScrollArea, QWidget
    bad, wide = [], []
    for a in top.findChildren(QScrollArea):
        over = a.horizontalScrollBar().maximum()
        if a.isVisibleTo(top) and over > 0 and a.widget() is not None:
            wide.append(a)                           # …and who asks for that width
            room = a.viewport().width() - F.PAGE_MARGINS[0] - F.PAGE_MARGINS[2]
            who = _widest(a.widget().layout(), room)
            bad.append(f"{where}: scrolls sideways by {over} (room {room}): {who}")
    for w in top.findChildren(QWidget):
        if not w.isVisibleTo(top) or w.window() is not top:
            continue
        name = getattr(w, "text", lambda: "")() if isinstance(w, (QLabel, QAbstractButton, F.OneLine)) else ""
        name = name or w.objectName() or type(w).__name__
        x = w.mapTo(top, QPoint(0, 0)).x()
        if w.width() > 1 and not any(a.isAncestorOf(w) for a in wide) and (x < 0 or x + w.width() > top.width()):
            bad.append(f"{where}: {name!r} is {max(-x, x + w.width() - top.width())} px outside")
        if isinstance(w, F.OneLine):
            if w.shown().endswith("…") and not w.text().endswith("…"):
                if not (getattr(w, "_plain", False) or isinstance(w, F.NameLabel)):
                    bad.append(f"{where}: cut line {w.text()!r} -> {w.shown()!r}")
        elif isinstance(w, F.R.Tile):
            continue
        elif hasattr(w, "cut"):                      # a picture with a painted name (fling_tiles, fling_panelboard)
            if w.cut():
                bad.append(f"{where}: {w.name!r} is cut: {w.width()}×{w.height()}, needs {w.sizeHint().width()}×{w.sizeHint().height()}")
        elif isinstance(w, QAbstractButton) and w.text():
            under = getattr(w, "toolButtonStyle", lambda: None)() == Qt.ToolButtonStyle.ToolButtonTextUnderIcon
            need = max(w.fontMetrics().horizontalAdvance(x) for x in w.text().replace("&", "").split("\n")) \
                + (w.iconSize().width() + 4 if not w.icon().isNull() and not under else 0)
            if need > w.width() - (2 if sys.platform == "win32" else 0):       # Linux' fonts are wider: the word is whole
                bad.append(f"{where}: button {w.text()!r} needs {need}, has {w.width()}")
        elif isinstance(w, QLabel) and w.text():
            box = w.contentsRect()
            if w.wordWrap():
                if w.heightForWidth(w.width()) > w.height() + 2:
                    bad.append(f"{where}: {w.text()[:60]!r} needs {w.heightForWidth(w.width())} px of height, has {w.height()}")
            elif "<" not in w.text():
                need = max(w.fontMetrics().horizontalAdvance(line) for line in w.text().split("\n"))
                if need > box.width() + 1:
                    bad.append(f"{where}: label {w.text()[:80]!r} needs {need}, has {box.width()}")
    return bad


def child(lang: str, out: str, home: str) -> None:
    for k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        os.environ[k] = home                         # never the user's fling.json / TVs
    sys.path.insert(0, DESKTOP)
    import time
    from PyQt6.QtGui import QFont, QFontMetricsF
    from PyQt6.QtWidgets import QApplication
    import fling_app as F
    import fling_settings as S

    app = QApplication([])
    fit_font.use(app)
    app.setQuitOnLastWindowClosed(False)
    conf = F.load_conf()
    F.apply_color_scheme(app, conf)
    F.T = F.Theme(app, conf)
    app.setStyleSheet(F.app_css())
    F.install_translation()
    F.P.RemoteKeyHook.start = lambda self, *a, **k: None          # never the real keyboard
    F.P.GlobalHotkey.start = lambda self, *a, **k: None
    F.P.force_foreground = lambda *a: True
    F.cast_scan = lambda *a, **k: []
    F.adb_cmd = lambda *a, **k: (_ for _ in ()).throw(OSError("demo"))
    F.P.build_info = lambda: {"commit": "0123456789ab", "date": "2026-12-23", "dirty": True, "kind": "source"}
    for n in ("refresh", "scan", "check_online", "warm_keys"):
        setattr(F.State, n, lambda *a, **k: None)

    def pump(sec):
        end = time.time() + sec
        while time.time() < end:
            app.processEvents()
            time.sleep(0.005)

    def settled(win, where):
        """What is wrong once the layout has come to rest: a busy PC needs a moment longer, a real
        misfit stays."""
        for wait in (0.12, 0.4, 1.0):
            pump(wait)
            found = audit(F, win, where)
            if not found:
                break
        return found
    st = F.State()
    tv = {"name": "Living room", "ip": "192.0.2.20"}
    st.devices = [tv, {"name": "Samsung Q80 (55)", "ip": "192.0.2.30", "model": "QE55Q80", "kind": "samsung"}]
    st.device, st.online = tv, {"192.0.2.20": False, "192.0.2.30": True}
    st.atv.paired = lambda host: True
    st.catt_ok = True
    st.probe_summary = lambda: {"checks": 60, "errors": 1, "stale": 2, "p95_ms": 1250}
    import fling_gateway as GW
    st.gateway = GW.Gateway(st.conf, lambda ip: None, lambda: None)
    st.media.items = [{"src": "C:/x/1.mp4", "title": "One"}, {"src": "C:/x/2.mp4", "title": "Two"}]
    st.media.order, st.media.phase = [0, 1], "playing"
    p = F.Panel(st)
    st._panel_ref = p
    st.panel_visible = p.on_screen
    F.PANEL[:] = [p]
    bad = []
    F.open_settings(p, "appearance")
    w = p._settings
    m = QFontMetricsF(F.font(11, QFont.Weight.DemiBold))
    bad += [f"{lang}: theme {c.title()!r} is cut" for c in w.findChildren(S.ThemeCard) if m.horizontalAdvance(c.title()) > c.width()]
    w = p._settings
    w.findChildren(S.NetworkStats)[0].fold.click()
    w.setMinimumSize(0, 0)
    for size in SETTINGS:
        w.resize(*size)
        for key, *_ in S.PAGES:
            w.show_page(key)
            found = settled(w, f"{lang} settings/{key} {size[0]}×{size[1]}")
            if (w.width(), w.height()) != size:
                bad.append(f"{lang} settings: asked {size}, is {w.width()}×{w.height()}")
            bad += found
    w.hide()
    # "Connect TV" with a TV that answered, and the programs with two copies found of one
    import fling_tools as K
    F.adb_tv_info = lambda ip: {"maker": "Xiaomi", "model": "MiTV-AFKR0", "android": "14", "sdk": "34", "screen": "3840x2160",
                                "total": "4.3G", "free": "1.0G", "patch": "2026-09-01", "mem_total": 1992294 * 1024,
                                "mem_free": 461824 * 1024, "uptime": 100923, "apps": 146}
    K.scan = lambda k: [K.Copy(f"C:/Tools/{n}/adb.exe", src, version=v) for n, src, v in
                        (("one", "path", "36.0.0"), ("two", "sdk", "35.0.1"))] if k == "adb" else []
    K.latest = lambda k, *a, **kw: None
    st.adb_ok = lambda *a, **k: True
    p.open_setup()
    tools = K.open_window(tab="tools")
    tools.hide()
    for w, name, sizes in ((p._setup, "connect", SETUP), (tools, "tools", TOOLS)):
        w.show()
        w.setMinimumSize(0, 0)
        for size in sizes:
            w.resize(*size)
            bad += settled(w, f"{lang} {name} {size[0]}×{size[1]}")
            if w.width() != size[0]:                  # "Connect TV" fits its height to its steps
                bad.append(f"{lang} {name}: asked {size}, is {w.width()}×{w.height()}")
        w.hide()
    F.ST.choose(p, "studio", show=True)
    w = p._studio
    for scenes in ([], [{"name": "Night", "steps": []}]):
        st.conf["scenes"] = scenes
        st.changed.emit()
        for size in STUDIO:
            w.setMinimumSize(0, 0)
            w.resize(*size)
            bad += settled(w, f"{lang} studio {size[0]}×{size[1]}")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(bad, f, ensure_ascii=False)
    os._exit(0)


@unittest.skipIf(sys.platform == "darwin", "desktop/ is the Windows and Linux app (macOS has its own); the widths are measured with their fonts")
@unittest.skipUnless(fit_font.there(), fit_font.WHY)
class SmallSizes(unittest.TestCase):
    def run_case(self, lang, scale="1"):
        with tempfile.TemporaryDirectory(prefix="fling-small-") as tmp:
            os.makedirs(os.path.join(tmp, "Fling"))
            with open(os.path.join(tmp, "Fling", "fling.json"), "w", encoding="utf-8") as f:
                json.dump({"welcome_done": "9.9.9", "theme": "dark", "lang": lang, "check_updates": False,
                           "upd_check": False, "motion": "off"}, f)
            with open(os.path.join(tmp, "screen.json"), "w", encoding="utf-8") as f:
                json.dump({"screens": [{"name": "demo", "x": 0, "y": 0, "width": 2560, "height": 1600,
                                        "logicalDpi": 96, "dpr": 1}]}, f)
            out = os.path.join(tmp, "bad.json")
            env = dict(os.environ, FLING_NO_GUARD="1", FLING_PROFILE=tmp,
                       QT_QPA_PLATFORM="offscreen:configfile=screen.json",   # by name: Qt splits the value at ":"
                       QT_ENABLE_HIGHDPI_SCALING="0", QT_SCALE_FACTOR=scale, PYTHONIOENCODING="utf-8")
            if sys.platform == "win32":
                env.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
            r = subprocess.run([sys.executable, os.path.abspath(__file__), "--child", lang, out, tmp], env=env,
                               cwd=tmp, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
            if not os.path.exists(out):
                self.fail(f"{lang}: the windows were not drawn\n{(r.stderr or r.stdout)[-1500:]}")
            with open(out, encoding="utf-8") as f:
                bad = json.load(f)
            self.assertEqual(bad, [], f"{lang} ×{scale}: {len(bad)} text(s) that do not fit:\n" + "\n".join(bad[:60]))

    def test_other_scalings(self):
        """The same logical sizes, letters rounded to other pixels."""
        for lang, scale in (("ru", "1.25"), ("de", "1.5"), ("th", "2")):
            with self.subTest(lang=lang, scale=scale):
                self.run_case(lang, scale)

    def test_every_language(self):
        from concurrent.futures import ThreadPoolExecutor
        langs = ["ru", "en"] + sorted(n[:-5] for n in os.listdir(os.path.join(DESKTOP, "i18n")) if n.endswith(".json"))
        self.assertEqual(len(langs), 31)

        def one(lang):
            try:
                self.run_case(lang)
            except (AssertionError, subprocess.TimeoutExpired) as e:
                return str(e)
            return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            bad = [b for b in pool.map(one, langs) if b]
        self.assertEqual(bad, [], "\n\n".join(bad))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--child":
        child(*sys.argv[2:5])
    else:
        unittest.main()
