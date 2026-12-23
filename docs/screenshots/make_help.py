# SPDX-License-Identifier: MIT
"""Pictures for the built-in "How to use" guide, from the real windows on demo data.

    python docs/screenshots/make_help.py        # writes desktop/fling_help_shots.py

Run it again after the panel or "Connect TV" changes. One process per language and theme
(Flingport reads both once, at import). The conf lives in a temporary APPDATA / LOCALAPPDATA,
the real fling.json is never read. The demo TV is on a documentation address (192.0.2.10)
and nothing is contacted. Besides each picture the module keeps where its parts are (the
panel's tabs, the remote, the tiles…), so the guide can outline and number them itself."""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DESKTOP = os.path.join(ROOT, "desktop")
OUT = os.path.join(DESKTOP, "fling_help_shots.py")
SCALE = 2
LANGS, THEMES = ("ru", "en"), ("dark", "light")
TV = {"ip": "192.0.2.10", "kind": "androidtv"}
NAMES = {"ru": "Гостиная", "en": "Living room"}
APPS = [{"name": "YouTube", "pkg": "com.google.android.youtube.tv"}, {"name": "Netflix", "pkg": "com.netflix.ninja"},
        {"name": "Spotify", "pkg": "com.spotify.tv.android"}, {"name": "Plex", "pkg": "com.plexapp.android"}]
PAGE = {"ru": "Демо-ролик", "en": "Demo clip"}


def child(lang: str, theme: str, out: str):
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
    os.environ["QT_SCALE_FACTOR"] = str(SCALE)
    os.environ["FLING_NO_GUARD"] = "1"
    os.environ["FLING_PANEL_NO_CAP"] = "1"
    sys.path.insert(0, DESKTOP)
    import time
    from PyQt6.QtCore import QBuffer, QIODevice, QPoint, QRect
    from PyQt6.QtGui import QFont, QImage, QPainter
    from PyQt6.QtWidgets import QApplication, QLabel
    import fling_tailscale as TS
    TS.find_cli = lambda *a, **k: None
    import fling_app as F
    import fling_remote as R

    app = QApplication(sys.argv[:1])
    app.setFont(QFont("Segoe UI", 9))
    app.setQuitOnLastWindowClosed(False)
    conf = F.load_conf()
    F.apply_color_scheme(app, conf)
    F.T = F.Theme(app, conf)
    app.setStyleSheet(F.app_css())
    F.install_translation()
    F.cast_scan = lambda *a, **k: []

    class NoHook:
        KEYS = ()

        def __init__(self, *a, **k):
            self.active = False

        def __getattr__(self, n):
            return lambda *a, **k: None
    F.P.RemoteKeyHook = NoHook
    F.CAST._connect = lambda *a, **k: None
    F.adb_state = lambda *a, **k: "device"
    state = F.State()
    state.catt_ok = True
    state.refresh = lambda *a, **k: None
    state.check_online = lambda *a, **k: None
    F.State.tv_paired = property(lambda s: True)
    state.adb_ok = lambda *a, **k: True
    state.online[TV["ip"]] = True
    state.tv_on = True
    state.tv_app = "com.google.android.youtube.tv"
    state.tv_volume = {"level": 12, "max": 30, "muted": False}
    state.tab = {"url": "https://example.org/demo.mp4", "title": PAGE[lang]}
    R.set_fav_apps(state, APPS)
    F.GW.attach(state)
    panel = F.Panel(state)
    state._panel_ref = panel
    F.PANEL.append(panel)
    state.panel_visible = panel.isVisible

    def pump(s):
        t = time.time() + s
        while time.time() < t:
            app.processEvents()
            time.sleep(0.02)

    def both(panel) -> tuple[str, QRect]:
        """The panel and its second window in one picture, as they stand on the screen."""
        wins = [panel] + ([panel.side] if panel.side.isVisible() else [])
        box = QRect()
        for w in wins:
            box = box.united(w.geometry())
        img = QImage(box.width() * SCALE, box.height() * SCALE, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        for w in wins:
            at = w.pos() - box.topLeft()
            shot = w.grab().toImage()
            shot.setDevicePixelRatio(1)
            p.drawImage(at.x() * SCALE, at.y() * SCALE, shot)
        p.end()
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG", 0)
        return base64.b64encode(bytes(buf.data())).decode(), box

    def rect(top, *ws) -> list[int]:
        """Where the widgets are in `top`; in the picture of both windows when top is the panel."""
        r = QRect()
        for w in ws:
            if w is not None and w.isVisibleTo(w.window()):
                at = w.mapToGlobal(QPoint(0, 0)) - box.topLeft() if top is panel else w.mapTo(top, QPoint(0, 0))
                r = r.united(QRect(at, w.size()))
        return [r.x(), r.y(), r.width(), r.height()]

    def by_text(top, kind, text):
        for w in top.findChildren(kind):
            t = w.t.text() if hasattr(w, "t") else w.text()
            if t == F.tr(text) and w.isVisibleTo(top):
                return w
        return None

    panel.sync()
    panel.show()
    pump(1.2)
    panel.sync()
    pump(0.4)
    agent = by_text(panel, QLabel, "Fling Agent")
    files = by_text(panel.side, F.MenuRow, "Файл на ТВ")
    tabs = next((w for w in panel.corner.children() if type(w).__name__ == "SectionSwitch"), None)
    picture, box = both(panel)
    shots = {"panel": {
        "size": [box.width(), box.height()], "png": picture,
        "rects": {
            "win_remote": rect(panel, panel), "win_side": rect(panel, panel.side),
            "tabs": rect(panel, tabs), "side": rect(panel, panel.corner.side), "menu": rect(panel, panel.corner.menu),
            "keys": rect(panel, panel.kb_switch), "now": rect(panel, panel.b_tv), "power": rect(panel, panel.r_power),
            "pad": rect(panel, panel.b_modes), "vol": rect(panel, panel.b_vol), "apps": rect(panel, panel.grid_box),
            "agent": rect(panel, agent.parentWidget() if agent else None), "kb": rect(panel, panel.b_kb),
            "remote": rect(panel, panel.b_tv, panel.b_modes, panel.b_vol),
            "cast": rect(panel, panel.i_cast), "clip": rect(panel, panel.i_clip), "files": rect(panel, files),
            "send": rect(panel, panel.i_tabbox, panel.i_cast, panel.i_clip, files),
            "setup": rect(panel, panel.foot_link), "tv": rect(panel, panel.dot, panel.dev_name, panel.switch),
        }}}
    panel.hide()
    pump(0.1)
    w = F.SetupWindow(state)
    w.tools.setVisible = lambda on: None    # the TV's own tools stay away: the picture is about the three steps
    w.tools.hide()
    w.show()
    pump(1.2)
    body = w.body                       # the content itself: no scroll bar, nothing cut by the window
    top = rect(body, w.find_card, w.remote_card, w.adb_card)
    size = [body.width(), min(body.height(), top[1] + top[3] + 16)]
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    body.grab(QRect(0, 0, *size)).toImage().save(buf, "PNG", 0)
    shots["setup"] = {"size": size, "png": base64.b64encode(bytes(buf.data())).decode(),
                      "rects": {"step1": rect(body, w.find_card), "step2": rect(body, w.remote_card),
                                "step3": rect(body, w.adb_card)}}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(shots, f)
    os._exit(0)


def main():
    from concurrent.futures import ThreadPoolExecutor

    def take(lang, theme):
        with tempfile.TemporaryDirectory(prefix="fling-help-") as tmp:
            roam, local = os.path.join(tmp, "roam"), os.path.join(tmp, "local")
            os.makedirs(os.path.join(roam, "Fling"))
            os.makedirs(local)
            tv = dict(TV, name=NAMES[lang])
            conf = {"lang": lang, "theme": theme, "accent": "blue", "welcome_done": "9.9.9", "check_updates": False,
                    "device": tv, "devices": [tv], "ext_seen": True, "login_asked": True}
            with open(os.path.join(roam, "Fling", "fling.json"), "w", encoding="utf-8") as f:
                json.dump(conf, f)
            out, screen = os.path.join(tmp, "shots.json"), os.path.join(tmp, "screen.json")
            with open(screen, "w", encoding="utf-8") as f:       # room for a whole window at SCALE
                json.dump({"screens": [{"name": "S", "x": 0, "y": 0, "width": 1920 * SCALE, "height": 1200 * SCALE,
                                        "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}, f)
            env = dict(os.environ, APPDATA=roam, LOCALAPPDATA=local, HOME=tmp, XDG_CONFIG_HOME=tmp,
                       QT_QPA_PLATFORM="offscreen:configfile=screen.json",     # read from the cwd
                       PYTHONIOENCODING="utf-8")
            if sys.platform == "win32":
                env["QT_QPA_FONTDIR"] = "C:/Windows/Fonts"
            subprocess.run([sys.executable, os.path.abspath(__file__), "--child", lang, theme, out],
                           env=env, cwd=tmp, timeout=300, check=True, stdout=subprocess.DEVNULL)
            with open(out, encoding="utf-8") as f:
                return f"{lang}-{theme}", json.load(f)
    with ThreadPoolExecutor(int(os.environ.get("FLING_SHOT_JOBS") or 2)) as pool:
        got = dict(x.result() for x in [pool.submit(take, a, b) for a in LANGS for b in THEMES])
    empty = [f"{k}: {n}" for k, shots in got.items() for s in shots.values() for n, r in s["rects"].items() if not all(r[2:])]
    if empty:                               # the guide would number a part that is not in the picture
        sys.exit("make_help.py: not found in the window: " + ", ".join(empty))
    lines = ["# SPDX-License-Identifier: MIT",
             "# Copyright (c) 2026 orfixe and the Fling port contributors",
             "# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE",
             '"""Pictures for the "How to use" guide (PNG, base64) and where their parts are.',
             'Written by docs/screenshots/make_help.py from the real windows on demo data: run it again',
             'after the panel or "Connect TV" changes, never edit by hand."""', "",
             f"SCALE = {SCALE}", "", "SHOTS = {"]
    for key, shots in got.items():
        lines.append(f' "{key}": {{')
        for name, s in shots.items():
            lines.append(f'  "{name}": {{')
            lines.append(f'   "size": {tuple(s["size"])},')
            lines.append('   "rects": {' + ", ".join(f'"{k}": {tuple(v)}' for k, v in s["rects"].items()) + "},")
            lines.append('   "png": (')
            b = s["png"]
            lines += [f'    "{b[i:i + 112]}"' for i in range(0, len(b), 112)]
            lines.append("   )},")
        lines.append(" },")
    lines.append("}")
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(OUT, os.path.getsize(OUT) // 1024, "KB")


if __name__ == "__main__":
    if "--child" in sys.argv:
        child(*sys.argv[2:5])
    else:
        main()
