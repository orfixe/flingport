# SPDX-License-Identifier: MIT
"""Every word on the panel, its second window and the windows shown in the panel fits: no label or
button is cut, in Russian and in English, at each key size and at two Windows scalings; the second
window is as tall as the panel, and a window shown in the panel keeps the size it asked for.

The windows are the real ones, drawn off screen on demo data (documentation addresses, no TV, no
network). One process per language and scaling: FlingPort reads both once, at start.
Run: python -m unittest discover -s desktop/tests"""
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
KEYS = ("s", "m", "l")
CASES = [(lang, scale) for lang in ("ru", "en") for scale in ("1", "1.5")]


def child(lang: str, out: str, home: str, keys_only: str | None = None) -> None:
    # set here, not by the parent: the interpreter itself may live under the real LOCALAPPDATA
    for k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        os.environ[k] = home                         # never the user's fling.json / TVs
    sys.path.insert(0, DESKTOP)
    import time
    from unittest import mock
    from PyQt6.QtWidgets import QAbstractButton, QApplication, QLabel, QWidget
    import fling_app as F
    import fling_widgetui as U

    app = QApplication([])
    fit_font.use(app)
    app.setQuitOnLastWindowClosed(False)
    conf = F.load_conf()
    F.apply_color_scheme(app, conf)
    F.T = F.Theme(app, conf)
    app.setStyleSheet(F.app_css())
    F.install_translation()

    class NoHook:                                    # never the real keyboard
        KEYS = set()

        def __init__(self, *a, **k):
            self.active, self.keys, self.swallow_all = False, set(), False

        def start(self, *a):
            pass

        def stop(self, *a):
            pass
    F.P.RemoteKeyHook = NoHook
    F.P.foreground_foreign = lambda *a: False
    F.P.outside_click = lambda: False
    F.P.force_foreground = lambda *a: True
    F.cast_scan = lambda *a, **k: []
    for n in ("refresh", "scan", "check_online"):
        setattr(F.State, n, lambda *a, **k: None)
    F.adb_cmd = lambda *a, **k: (_ for _ in ()).throw(OSError("demo"))

    class NoEngine(U.Engine):                        # no web view in a test
        def problem(self):
            return None

        def make_view(self, page):
            return QLabel("demo")

        def idle(self):
            pass
    U.make_engine = lambda lib: NoEngine(lib)

    def pump(sec):
        end = time.time() + sec
        while time.time() < end:
            app.processEvents()
            time.sleep(0.01)

    bad = []

    def audit(tops, where):
        for top in tops:
            for w in top.findChildren(QWidget):
                if not w.isVisibleTo(top):
                    continue
                if isinstance(w, F.OneLine):
                    if w.shown().endswith("…") and not w.text().endswith("…") and not getattr(w, "_plain", False) \
                            and not isinstance(w, F.NameLabel):
                        bad.append(f"{where}: cut line {w.text()!r} -> {w.shown()!r}")
                elif isinstance(w, F.R.Tile):
                    if w.text() != w.name:
                        bad.append(f"{where}: tile {w.name!r} -> {w.text()!r}")
                elif isinstance(w, QAbstractButton) and w.text():
                    under = getattr(w, "toolButtonStyle", lambda: None)() == F.Qt.ToolButtonStyle.ToolButtonTextUnderIcon
                    need = w.fontMetrics().horizontalAdvance(w.text().replace("&", "")) \
                        + (w.iconSize().width() + 4 if not w.icon().isNull() and not under else 0)
                    if need > w.width() - 2:
                        bad.append(f"{where}: button {w.text()!r} needs {need}, has {w.width()}")
                elif isinstance(w, QLabel) and w.text() and not w.wordWrap() and "<" not in w.text() \
                        and w.textFormat() != F.Qt.TextFormat.PlainText:
                    need = w.fontMetrics().horizontalAdvance(w.text())
                    if need > w.contentsRect().width() + 1:
                        bad.append(f"{where}: label {w.text()!r} needs {need}, has {w.contentsRect().width()}")

    tv = {"name": "Mi TV Stick 4K", "ip": "192.0.2.20"}
    for keys in ((keys_only,) if keys_only else KEYS):
        for paired in (True, False):
            where = f"{lang} keys={keys} {'paired' if paired else 'unpaired'}"
            st = F.State()
            st.conf["layout"] = {"preset": None, "order": ["tv", "modes", "volume", "apps", "keyboard", "cast"],
                                 "hidden": [], "tiles": 0, "keys": keys}
            st.devices = [tv, {"name": "Samsung Q80 (55)", "ip": "192.0.2.30", "model": "QE55Q80", "kind": "samsung"}]
            st.device = tv
            st.online = {d["ip"]: True for d in st.devices}
            st.atv.paired = lambda host, paired=paired: paired
            st.adb_ok = lambda *a, **k: True
            st.catt_ok = True                        # without catt there is only the first setup, no remote
            st.tv_on, st.tv_app = True, "com.google.android.youtube.tv"
            st.tv_volume = {"level": 20, "max": 100, "muted": False}
            p = F.Panel(st)
            st._panel_ref = p
            # long names on the tiles, and the sleep timer's line
            st.conf["tv_prefs"] = {F.R.tv_id(st): {"apps": [{"name": n, "pkg": "app." + str(i)} for i, n in enumerate(
                ("YouTube", "YouTube Music", "Кинопоиск", "Prime Video", "Gallery"))]}}
            F.R.Remote.sleep_left = property(lambda self: 125 * 60)
            F.PANEL[:] = [p]
            p.show_panel(fade=False)
            pump(1.2)
            tops = [w for w in (p, getattr(p, "side", None)) if w is not None and w.isVisible()]
            audit(tops, where)
            side = getattr(p, "side", None)
            # as tall as what is in it, up to the panel's height, at the panel's lower edge
            if side is not None and side.isVisible() and (
                    side.height() - p.height() > 2 or abs(side.geometry().bottom() - p.geometry().bottom()) > 2
                    or side.height() < p.height() - 2 and side.scroll.verticalScrollBar().maximum() > 0):
                bad.append(f"{where}: second window {side.height()} px tall beside a panel of {p.height()}")
            for mode in ("num", "media", "mouse"):
                p.modes.set_mode(mode)
                pump(0.25)
                audit(tops, f"{where} mode={mode}")
            p.modes.set_mode("pad")
            p._kb_help(True)                         # the key guide (F1), its keys two in a row
            pump(0.3)
            audit(tops, f"{where} key guide")
            p._kb_help(False)
            pump(0.2)
            if paired:                               # one edge for the keys down each side of the panel
                left = {n: w.mapTo(p, w.rect().topLeft()).x() for n, w in
                        (("tabs", p.modes.seg), ("keyboard switch", p.kb_switch.card), ("type", p.kb_btn))}
                right = {n: w.mapTo(p, w.rect().topRight()).x() for n, w in
                         (("power", p.r_power), ("tabs", p.modes.seg), ("keyboard switch", p.kb_switch.card), ("type", p.kb_btn))}
                if len(set(left.values())) > 1 or len(set(right.values())) > 1:
                    bad.append(f"{where}: the keys' edges differ: {left} {right}")
                p._show_type()
                pump(0.3)
                audit(tops, f"{where} typing")
                p._hide_type()
                p._adb_pad_toggle()                  # the ADB keys under the remote
                pump(0.4)
                audit(tops, f"{where} adb keys")
                p._adb_pad_toggle()
            if keys == "m" and paired:
                p._picker_toggle(True)               # the TV chooser, in each of its states
                w = p._devices
                known, st.devices = st.devices, []
                for note in ("none", "vpn", "offline"):
                    st.search_note = note
                    w.sync()
                    pump(0.2)
                    audit([w], f"{where} no TVs: {note}")
                st.devices = known
                w.sync()
                w.show_add(True)
                pump(0.5)
                audit([w], f"{where} add a TV")
                w.hide()
                pump(0.3)
                # windows shown in place of the panel keep the size they asked for
                TW = F.tvtweaks()
                TW.ADB_READY = lambda ip: None

                def detect(run, ip=""):
                    d = TW.Detection(ip=ip)
                    d.props = {"maker": "Demo", "model": "Box", "android": "14", "device": "demo", "serial": "abc123"}
                    d.anim = {k: "1.0" for k in TW.ANIM_KEYS}
                    d.vendors = list(TW.VENDORS)
                    d.key = TW.tv_key(d.props, ip)
                    d.offers = [TW.Offer(t.pkg, t, i % 3 == 0) for i, t in enumerate(TW.TWEAKS[:30])]
                    return d
                TW.detect = detect
                TW._WINDOW.clear()
                w = TW.open_window(st)
                w.refresh(force=True)
                pump(1.5)
                if w.det is None:
                    bad.append(f"{where}: Optimise read nothing")
                audit([p], f"{where} optimise")
                if p.size() != p._view_rect.size():
                    bad.append(f"{where}: Optimise window is {p.width()}x{p.height()}, asked "
                               f"{p._view_rect.width()}x{p._view_rect.height()}")
                p.close_view(animate=False)
                pump(0.3)
            st.conf["compact"] = True                # the compact view: idle, playing, a queue, no TV
            for name, cast, queue, dev in (("idle", 0, 0, 1), ("playing", 1, 0, 1), ("queue", 1, 1, 1), ("no TV", 0, 0, 0)):
                with mock.patch.object(F.State, "panel", property(lambda s: "casting" if cast else "idle")), \
                        mock.patch.object(F.State, "yt_live", property(lambda s: bool(queue))), \
                        mock.patch.object(F.State, "status", property(lambda s: {
                            "state": "PLAYING", "title": "Big Buck Bunny", "subtitle": "Blender", "elapsed": 9.0,
                            "duration": 36000.0})):
                    st.device = tv if dev else None
                    st.tab = {"title": "Big Buck Bunny", "url": "https://vimeo.com/1084537"}
                    for vol in ({"level": 100, "max": 100, "muted": False}, None):
                        st.tv_volume = vol
                        p.sync()
                        pump(0.15)
                        at = f"{where} compact {name}{'' if vol else ', volume keys'}"
                        audit([p], at)
                        if p.width() != F.MINI.W[keys] + 2:
                            bad.append(f"{at}: {p.width()} px wide")
                        k = p.mini.keys
                        row = sorted((b for b in k.all if b.isVisibleTo(p)), key=lambda b: b.x())
                        if row and (row[0].x() < 0 or row[-1].geometry().right() >= k.width()):
                            bad.append(f"{at}: the row runs past the panel's edge")
                        for a, b in zip(row, row[1:]):
                            if b.x() - a.geometry().right() - 1 < 3:
                                bad.append(f"{at}: {a.toolTip()} and {b.toolTip()} touch")
                        if min([b.width() for b in row] or [24]) < 24:
                            bad.append(f"{at}: a key under 24 px")
                        if cast and not queue and abs(2 * k.play.x() + k.play.width() - k.width()) > 1:
                            bad.append(f"{at}: Pause is off the middle")
            p.hide()
            if side is not None:
                side.hide()
            pump(0.1)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(bad, f, ensure_ascii=False)
    os._exit(0)


@unittest.skipUnless(fit_font.there(), fit_font.WHY)
class TextFits(unittest.TestCase):
    def run_case(self, lang, scale, keys=None):
        with tempfile.TemporaryDirectory(prefix="fling-fit-") as tmp:
            os.makedirs(os.path.join(tmp, "Fling"))
            conf = {"welcome_done": "9.9.9", "theme": "dark", "lang": lang, "check_updates": False, "upd_check": False,
                    "stay_open": True}               # Linux: another window of the test would close the panel
            with open(os.path.join(tmp, "Fling", "fling.json"), "w", encoding="utf-8") as f:
                json.dump(conf, f)
            screen = os.path.join(tmp, "screen.json")
            with open(screen, "w", encoding="utf-8") as f:
                json.dump({"screens": [{"name": "demo", "x": 0, "y": 0, "width": 2560, "height": 1600,
                                        "logicalDpi": 96, "dpr": 1}]}, f)
            out = os.path.join(tmp, "bad.json")
            # FLING_PROFILE: tmp/Fling/fling.json is the config on every OS; on macOS and Linux
            # the app ignores XDG_CONFIG_HOME and would read (and write) ~/.config/fling.json
            env = dict(os.environ, FLING_NO_GUARD="1", FLING_PROFILE=tmp,
                       QT_QPA_PLATFORM="offscreen:configfile=screen.json",   # by name: Qt splits the value at ":"
                       QT_ENABLE_HIGHDPI_SCALING="0", QT_SCALE_FACTOR=scale, PYTHONIOENCODING="utf-8")
            if sys.platform == "win32":
                env.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
            cmd = [sys.executable, os.path.abspath(__file__), "--child", lang, out, tmp]
            if keys:
                cmd.append(keys)
            r = subprocess.run(cmd, env=env,
                               cwd=tmp, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=300)
            if not os.path.exists(out):
                self.fail(f"{lang} x{scale}: the windows were not drawn\n{(r.stderr or r.stdout)[-1500:]}")
            with open(out, encoding="utf-8") as f:
                bad = json.load(f)
            self.assertEqual(bad, [], f"{lang} x{scale}: {len(bad)} cut text(s) or wrong size(s):\n" + "\n".join(bad[:40]))

    def test_russian(self):
        self.run_case("ru", "1")

    def test_russian_at_150_percent(self):
        self.run_case("ru", "1.5")

    def test_english(self):
        self.run_case("en", "1")

    def test_english_at_150_percent(self):
        self.run_case("en", "1.5")

    @unittest.skipUnless(sys.platform == "win32" or fit_font.ASKED, "with Linux' wider fonts a few words in hy, kk, be, es, uz "
                                                                    "are cut at the smallest keys (FLING_FIT=1 lists them)")
    def test_every_language_pack_on_the_narrow_panel(self):
        """Each machine-translated pack (desktop/i18n) on the panel with the small keys, the
        narrowest one. A few at a time: every case is its own process."""
        from concurrent.futures import ThreadPoolExecutor
        packs = sorted(n[:-5] for n in os.listdir(os.path.join(DESKTOP, "i18n")) if n.endswith(".json"))
        self.assertEqual(len(packs), 29)

        def one(lang):
            try:
                self.run_case(lang, "1", keys="s")
            except AssertionError as e:
                return str(e)
            except subprocess.TimeoutExpired:
                return f"{lang}: no answer in 300 s"
            return None
        with ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 2)) as pool:
            bad = [b for b in pool.map(one, packs) if b]
        self.assertEqual(bad, [], "\n\n".join(bad))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--child":
        child(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5] if len(sys.argv) > 5 else None)
    else:
        unittest.main()
