# SPDX-License-Identifier: MIT
"""The first run and the panel's top row, on demo data — to look at, not for the README.

    python docs/screenshots/shoot_first_run.py OUTDIR            # ru/en × dark/light, at 2x
    FLING_SHOT_SCALE=0.85 python docs/screenshots/shoot_first_run.py OUTDIR toprow

Each language and theme runs in its own process with its own temporary fling.json (FLING_PROFILE),
on a big virtual offscreen screen. The demo TV is on a documentation address (192.0.2.20): nothing
is contacted (scans, online checks and the remote's connection are stubbed). Pictures:
welcome, step-tv, step-tv-list, step-pair, step-pin, tour-remote, tour-side, tour-settings (the panel,
its second window and the guide's card as they stand on the screen), toprow-open / -closed /
-playing (the corner), toprow-narrow-<scale> (the smallest keys)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.join(os.path.dirname(os.path.dirname(HERE)), "desktop")
TV = {"ip": "192.0.2.20", "model": "Mi TV Stick 4K", "kind": "androidtv"}
NAMES = {"ru": "Гостиная", "en": "Living room"}


def child(out, lang, theme, what):
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
    os.environ.setdefault("QT_SCALE_FACTOR", os.environ.get("FLING_SHOT_SCALE", "2"))
    os.environ["FLING_NO_GUARD"] = "1"
    os.environ["FLING_NO_MOTION"] = "1"                 # each picture in its final state
    sys.path.insert(0, DESKTOP)
    from PyQt6.QtCore import QRect
    from PyQt6.QtGui import QFont, QImage, QPainter
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication
    import fling_app as A
    import fling_platform as P
    import fling_welcome as W
    P.RemoteKeyHook.start = lambda self, *a, **k: None
    P.GlobalHotkey.start = lambda self, *a, **k: None
    app = QApplication(sys.argv[:1])
    app.setFont(QFont("Segoe UI", 9))
    app.setQuitOnLastWindowClosed(False)
    conf = A.load_conf()
    A.apply_color_scheme(app, conf)
    A.T = A.Theme(app, conf)
    app.setStyleSheet(A.app_css())
    tag = f"{lang}-{theme}"
    save = lambda img, name: (img.save(os.path.join(out, f"{name}-{tag}.png")), print("saved", name, tag, flush=True))
    W.F = A
    if what == "welcome":
        w = W.Welcome(lang)
        w.show()
        QTest.qWait(400)
        save(w.grab(), "welcome")
        os._exit(0)
    A.install_translation()
    A.State.refresh = lambda self, *a, **k: None
    state = A.State()
    state.catt_ok = True
    state.check_online = lambda *a, **k: None
    state.scan = lambda *a, **k: None
    state.atv.connect = lambda *a, **k: None
    state.atv.start_pairing = lambda host: state._set(tv_pairing="pin")
    state.online[TV["ip"]] = True
    panel = A.Panel(state)
    state._panel_ref = panel
    A.PANEL.append(panel)
    state.panel_visible = panel.isVisible

    def both(extra=()):
        wins = [w for w in (panel, panel.side, *extra) if w is not None and w.isVisible()]
        box = QRect()
        for w in wins:
            box = box.united(w.geometry())
        k = panel.grab().width() / panel.width()
        img = QImage(round(box.width() * k), round(box.height() * k), QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        for w in wins:
            shot = w.grab().toImage()
            shot.setDevicePixelRatio(1)
            p.drawImage(round((w.x() - box.x()) * k), round((w.y() - box.y()) * k), shot)
        p.end()
        return img

    def top():
        """The corner row as it looks on the panel (the row alone is see-through)."""
        from PyQt6.QtCore import QPoint
        c = panel.corner
        return panel.grab(QRect(c.mapTo(panel, QPoint(0, 0)), c.size()).adjusted(-1, -1, 1, 4))

    def device():
        d = dict(TV, name=NAMES[lang])
        state.devices = [d]
        state.select_device(d)
        state.changed.emit()

    if what == "guide":
        panel.show_panel()
        QTest.qWait(600)
        c = W.start_tour(A, panel)
        QTest.qWait(500)
        save(both([c]), "step-tv")
        c.act()                                         # the chooser in the panel's place
        QTest.qWait(1200)
        save(both([c]), "step-tv-list")
        device()
        QTest.qWait(1200)
        panel.sync()
        QTest.qWait(300)
        save(both([c]), "step-pair")
        c.act()
        QTest.qWait(400)
        panel.sync()
        QTest.qWait(300)
        save(both([c]), "step-pin")
        A.State.tv_paired = property(lambda s: True)     # the TV took the code
        state._set(tv_pairing="idle")
        QTest.qWait(400)
        panel.sync()
        QTest.qWait(400)
        for key in W.TOUR:
            if c.step != key:
                continue
            save(both([c]), f"tour-{key}")
            c.act()
            QTest.qWait(400)
        print("guide ended:", c.ended, state.conf.get("first_run_done"), flush=True)
        os._exit(0)
    if what == "toprow":
        device()
        A.State.tv_paired = property(lambda s: True)
        panel.show_panel()
        QTest.qWait(900)
        scale = os.environ.get("QT_SCALE_FACTOR")
        if os.environ.get("FLING_SHOT_NARROW") == "1":
            import fling_layout as LY
            panel.apply_layout({**LY.preset("classic"), "keys": "s"})
            panel.place()
            QTest.qWait(500)
            QTest.qWait(800)
            panel.sync()
            QTest.qWait(300)
            save(top(), f"toprow-narrow-x{scale}")
            save(panel.grab(), f"panel-narrow-x{scale}")
            os._exit(0)
        save(top(), "toprow-open")
        save(both(), "panel-open")
        panel.show_side(False)
        QTest.qWait(400)
        save(top(), "toprow-closed")
        type(state).panel = property(lambda self: "casting")
        state.status = {"state": "PLAYING", "app": "YouTube", "title": "Big Buck Bunny", "elapsed": 10.0,
                        "duration": 600.0}
        panel.sync()
        QTest.qWait(300)
        save(top(), "toprow-playing")
        save(both(), "panel-closed-playing")
        os._exit(0)


def main():
    args = sys.argv[1:]
    if args and args[0] == "--child":
        return child(*args[1:])
    out = os.path.abspath(args[0])
    whats = args[1:] or ["welcome", "guide", "toprow"]
    os.makedirs(out, exist_ok=True)
    for lang in ("ru", "en"):
        for theme in ("dark", "light"):
            for what in whats:
                with tempfile.TemporaryDirectory(prefix="fling-first-run-") as tmp:
                    os.makedirs(os.path.join(tmp, "Fling"))
                    conf = {"lang": lang, "theme": theme, "check_updates": False, "upd_check": False,
                            "ext_seen": True}
                    with open(os.path.join(tmp, "Fling", "fling.json"), "w", encoding="utf-8") as f:
                        json.dump(conf, f, ensure_ascii=False)
                    with open(os.path.join(tmp, "screen.json"), "w") as f:
                        json.dump({"screens": [{"name": "s", "x": 0, "y": 0, "width": 2560, "height": 1600,
                                                "logicalDpi": 96, "dpr": 1}]}, f)
                    env = dict(os.environ, FLING_PROFILE=tmp, QT_QPA_PLATFORM="offscreen:configfile=screen.json",
                               FLING_PANEL_NO_CAP="1", PYTHONIOENCODING="utf-8")
                    if sys.platform == "win32":
                        env.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
                    r = subprocess.run([sys.executable, os.path.abspath(__file__), "--child", out, lang, theme, what],
                                       env=env, cwd=tmp, timeout=180, capture_output=True, text=True,
                                       encoding="utf-8", errors="replace")
                    lines = [x for x in (r.stdout or "").splitlines() if x.startswith(("saved", "guide"))]
                    print(lang, theme, what, r.returncode, *lines[-3:], (r.stderr or "")[-800:], sep="\n  ")


if __name__ == "__main__":
    main()
