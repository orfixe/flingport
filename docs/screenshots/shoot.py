# SPDX-License-Identifier: MIT
"""README screenshots from the real windows, on demo data — repeatable and with nothing personal.

    python docs/screenshots/shoot.py            # both languages, into docs/screenshots
    python docs/screenshots/shoot.py en panel   # one language, some shots

Each language runs in its own process: Flingport reads the language once, at import. The conf
lives in a temporary APPDATA / LOCALAPPDATA, so the real fling.json is never read or touched.
TVs are on documentation addresses (192.0.2.x, 100.64.0.x) with demo names; nothing is
contacted on purpose (they don't exist), and the gateway is shown on a demo tailnet address.
Shots are taken at device pixel ratio 2. FLING_SHOT_THEME=light gives the light theme (the KDE shot:
run it on Linux with QT_QPA_PLATFORMTHEME=kde). The README's panel, with its second window:
    FLING_SHOT_STAGE=1 FLING_SHOT_BOTH=1 python docs/screenshots/shoot.py panel
All the README's pictures at once: retake.py. On Windows the shots are drawn on a big virtual screen
(offscreen Qt), so no window appears and nothing depends on the real one; FLING_SHOT_REAL=1 uses the real screen.
FLING_SHOT_WIDGETS=<folder of shoot_widgets.py's pictures> puts those widgets on the cards (as pictures:
offscreen Qt has no web view); FLING_SHOT_WIDGET_ORDER=a,b orders them. With FLING_SHOT_BOTH=1 the
places of the two windows, the corner's button and the widgets go to panel-windows-<lang>.json.
FLING_SHOT_KEYS / FLING_SHOT_SHAPE: the key look and shape (keys_style / keys_shape); FLING_SHOT_RING=hover:up,down:right
lights quarters of the d-pad ring as the mouse and a press would.
A widget dragged into the panel, frame by frame (demo widgets, no web view):
    FLING_SHOT_STAGE=1 python docs/screenshots/shoot.py widget-drag
The guide: FLING_SHOT_SCALE=1 python docs/screenshots/shoot.py guide (after make_help.py).
To check other Windows scalings (100–200 %):
    FLING_SHOT_SCALE=1.25 FLING_SHOT_DIR=/tmp/x python docs/screenshots/shoot.py en settings-access"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DESKTOP = os.path.join(ROOT, "desktop")
# By default only the shots that need no staging. panel / settings / tv-chooser / catalog in the
# README are hand-staged (a tab playing, favourite apps, a paired remote): ask for them by name.
SHOTS = ("settings-access", "tray")
MORE = ("panel", "settings", "settings-remote", "tv-chooser", "catalog", "connect", "guide", "widget-drag")

DEMO_TVS = [
    {"name": "Гостиная", "ip": "192.0.2.20", "model": "Mi TV Stick 4K", "kind": None},
    {"name": "Samsung Q80 (55)", "ip": "192.0.2.30", "model": "QE55Q80", "kind": "samsung"},
    {"name": "Спальня", "ip": "100.64.0.21", "model": "Chromecast with Google TV", "via": "tailscale"},
]
# FLING_SHOT_ICONS=<folder with tv-icons/*.png>: app tiles with the TV's icons (the folder Flingport
# keeps them in, %LOCALAPPDATA%/Fling/tv-icons); only these apps are copied into the shot.
ICON_APPS = {"com.google.android.youtube.tv": "YouTube", "com.netflix.ninja": "Netflix",
             "com.amazon.amazonvideo.livingroom": "Prime Video", "com.google.android.youtube.tvmusic": "YouTube Music",
             "org.videolan.vlc": "VLC", "com.valvesoftware.steamlink": "Steam Link",
             "com.nvidia.geforcenow": "GeForce NOW", "com.google.android.videos": "Google TV",
             "com.plexapp.android": "Plex", "com.limelight": "Moonlight"}
DEMO_TVS_EN = [dict(d, name={"Гостиная": "Living room", "Спальня": "Bedroom"}.get(d["name"], d["name"]))
               for d in DEMO_TVS]


def conf_for(lang: str) -> dict:
    tvs = DEMO_TVS if lang == "ru" else DEMO_TVS_EN
    return {"lang": lang, "theme": os.environ.get("FLING_SHOT_THEME", "dark"), "accent": os.environ.get("FLING_SHOT_ACCENT", "blue"), "welcome_done": "9.9.9",
            "devices": tvs, "device": tvs[0], "remote_mode": "gateway",
            "gateway": {"on": True, "tvs": ["192.0.2.20", "192.0.2.30"],
                        "extra": [{"listen": 15555, "tv": "192.0.2.21", "port": 5555}]},
            "gateway_advanced": os.environ.get("FLING_SHOT_ADVANCED") == "1",
            "check_updates": False, "notify_track": True,
            "remote_pad": os.environ.get("FLING_SHOT_PAD", "dpad"),
            **{k: os.environ[e] for k, e in (("keys_style", "FLING_SHOT_KEYS"), ("keys_shape", "FLING_SHOT_SHAPE"))
               if os.environ.get(e)}}


def child(lang: str, shots: list[str]):
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"   # an exact scale, whatever the screen
    os.environ["QT_SCALE_FACTOR"] = os.environ.get("FLING_SHOT_SCALE", "2")
    os.environ["FLING_NO_GUARD"] = "1"
    sys.path.insert(0, DESKTOP)
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication
    import fling_app as A
    import fling_gateway as GW
    import fling_platform as P
    P.RemoteKeyHook.start = lambda self, *a, **k: None   # a picture never takes the real keyboard

    app = QApplication(sys.argv)
    if sys.platform == "win32" and app.platformName() == "offscreen":   # no system font there
        from PyQt6.QtGui import QFont
        app.setFont(QFont("Segoe UI", 9))
    app.setQuitOnLastWindowClosed(False)
    conf = A.load_conf()
    A.apply_color_scheme(app, conf)
    A.T = A.Theme(app, conf)
    app.setStyleSheet(A.app_css())                  # as main() does: without it the panel's body is
    A.install_translation()                         # filled with the system's window colour, not the theme's

    # a demo tailnet: nothing is asked of the real Tailscale
    import fling_tailscale as TS
    demo_net = {"cli": "tailscale", "error": None, "running": True, "state": "Running",
                "self": {"host": "home-pc", "ip": "100.64.0.10"}, "login": "demo@example.com",
                "suffix": "tail0000.ts.net",
                "peers": [{"id": "1", "host": "bedroom-tv", "dns": "", "short": "bedroom-tv", "ip": "100.64.0.21",
                           "os": "android", "online": True, "relay": "", "direct": True, "tv": 2},
                          {"id": "2", "host": "phone", "dns": "", "short": "phone", "ip": "100.64.0.31",
                           "os": "android", "online": True, "relay": "", "direct": True, "tv": 0}]}
    TS.tailnet = lambda cli=None: demo_net
    TS.ping = lambda *a, **k: {"ms": 18.0, "direct": True, "relay": ""}
    GW.firewall_rule_exists = lambda: True
    GW.firewall_current = lambda gw: True
    GW.test = lambda gw, port: 12.0                 # the self-check through the gateway: passed
    import ipaddress
    GW.interfaces = lambda: [
        {"name": "Tailscale", "ip": "100.64.0.10", "net": ipaddress.IPv4Network("100.64.0.0/10"), "vpn": True},
        {"name": "ZeroTier One", "ip": "10.147.17.5", "net": ipaddress.IPv4Network("10.147.17.0/24"), "vpn": True},
        {"name": "Ethernet", "ip": "192.0.2.10", "net": ipaddress.IPv4Network("192.0.2.0/24"), "vpn": False}]

    import fling_samsung as SV                     # no real Miracast / Wi-Fi Direct names in a picture
    SV.miracast_sinks = lambda *a, **k: []
    state = A.State()
    state.devices = [d for d in state.devices if not d["ip"].startswith("wfd:")]
    state.check_online = lambda *a, **k: None
    state.scan = lambda *a, **k: None               # never the real network: its TVs must not get into a picture
    for d in state.devices:
        state.online[d["ip"]] = True
    if os.environ.get("FLING_SHOT_STAGE") == "1":   # the README panel: a tab, a paired remote, a box in a TV
        state.atv.paired = lambda host: True
        state.adb_ok = lambda: True
        state.catt_ok = True                        # not the first setup, whatever this computer has installed
        state.conf["ext_seen"] = True
        state.conf["tv_helper"] = "yes" if os.environ.get("FLING_SHOT_ICONS") else "no"
        tab = {"title": "Big Buck Bunny", "url": "https://vimeo.com/1084537"}
        if os.environ.get("FLING_SHOT_NOEXT") == "1":   # no extension yet: the "Install" line
            state.conf["ext_seen"] = False
            A.current_tab = lambda browser_tab=None: None
            state.tab = None
        else:
            A.current_tab = lambda browser_tab=None: dict(tab)   # what refresh() reads
            state.tab = dict(tab)
        state.tv_on, state.tv_app = True, "com.google.android.youtube.tv"
        tva = state.tva
        tva.active = lambda: True
        tva.keys_only = lambda: False
        tva.volume = lambda: {"level": 24, "max": 100, "muted": False, "tv": "Samsung Q80 (55)"}
        tva.box_volume = lambda: {"level": 15, "max": 15, "muted": False}
    if os.environ.get("FLING_SHOT_CASTING") == "1":  # a video plays on the TV (YouTube)
        type(state).panel = property(lambda self: "casting")
        state.refresh = lambda *a, **k: None       # the demo TV answers nothing: keep the staged video
        state.status = {"state": "PLAYING", "app": "YouTube", "title": os.environ.get("FLING_SHOT_TITLE") or "Big Buck Bunny 60fps 4K",
                        "subtitle": "Blender · YouTube", "elapsed": 154.0, "duration": 634.0,
                        "content_id": os.environ.get("FLING_SHOT_VID", "aqz-KE-bpKQ")}
    pages = os.environ.get("FLING_SHOT_WIDGETS")    # a folder of shoot_widgets.py's pictures: those widgets
    if pages:                                       # on the cards, drawn as pictures (no web view offscreen)
        import shutil
        import fling_widgets as W
        import fling_widgetui as WG
        from PyQt6.QtGui import QImage, QPixmap
        from PyQt6.QtWidgets import QLabel
        names = [n[:-4] for n in sorted(os.listdir(pages)) if n.endswith(".png")]
        order = os.environ.get("FLING_SHOT_WIDGET_ORDER", "").split(",")
        names.sort(key=lambda n: order.index(n) if n in order else len(order))
        lib = W.Library()
        for n in names:
            shutil.copytree(os.path.join(W.assets(), "modules", n), lib.folder(n), dirs_exist_ok=True)
            lib.records.append(W.clean_record({"module": n, "config": W.bundled_start(
                os.path.join(W.assets(), "modules", n), lang).get("config", {}), "enabled": True}))
        lib.save()

        def start(card):
            side = getattr(card.cards.panel, "side", None)
            if card.view is not None or side is None:   # not yet in the second window: it starts again there
                return
            import fling_side as SIDE
            w = side.w - 2 - 2 * SIDE.EDGE - 16
            img = QImage(os.path.join(pages, card.record["module"] + ".png"))
            pm = QPixmap.fromImage(img)
            pm.setDevicePixelRatio(img.width() / w)
            card.view = QLabel()
            card.view.setPixmap(pm)
            card.view.setFixedSize(w, round(img.height() * w / img.width()))
            card.view.stop = card.view.run = lambda *a, **k: None   # no page to talk to
            card.box.addWidget(card.view)
            print("widget card", card.record["module"], w, flush=True)
        WG.Card.start = start
    A.Panel._watch_tick = lambda self: None   # the real mouse of whoever shoots: a click elsewhere hid the panel
    panel = A.Panel(state)
    state._panel_ref = panel
    state.panel_visible = panel.isVisible

    # the gateway as it looks with two TVs served: listening is faked, nothing binds
    gw = GW.Gateway(state.conf, lambda ip: next(((d["name"], state.device_kind(d) if d.get("kind") != "samsung"
                                                  else "samsung", 5555) for d in state.devices if d["ip"] == ip), None),
                    lambda: "100.64.0.10")
    state.gateway = gw
    gw.host = "100.64.0.10"
    for ip in gw.tvs():
        r = gw.resolve(ip)
        kind = r[1] if r[1] in GW.KIND_PORTS else "androidtv"
        for label, lp, tp in GW.ports_for(kind):
            f = GW.Forward(gw, gw.host, lp, ip, tp, label)
            f.sock = object()
            gw.forwards[lp] = f
    for e in gw.extra():
        f = GW.Forward(gw, gw.host, e["listen"], e["tv"], e["port"], "Свой")
        f.sock = object()
        gw.forwards[e["listen"]] = f
    gw.forwards[6466].active, gw.forwards[6466].total = 1, 14
    gw.forwards[6466].last_peer = "100.64.0.31"
    import time as _t
    gw.forwards[6466].last_at = _t.time() - 60
    for i, (peer, port, tv, b, secs, err) in enumerate((
            ("100.64.0.31", 6466, "192.0.2.20:6466", 18_400, 312.0, ""),
            ("100.64.0.31", 5555, "192.0.2.20:5555", 48_300_000, 95.2, ""),
            ("100.64.0.44", 8001, "192.0.2.30:8001", 0, 4.0, "timed out"))):
        gw.log.appendleft({"at": _t.time() - 120 * (i + 1), "peer": peer, "port": port, "tv": tv,
                           "bytes": b, "secs": secs, "error": err})

    outdir = os.environ.get("FLING_SHOT_DIR") or HERE
    out = lambda name: os.path.join(outdir, f"{name}-{lang}.png")
    queue, failed = list(shots), []

    def both():
        """The panel and its second window in one picture, as they stand on the screen."""
        from PyQt6.QtGui import QImage, QPainter
        wins = [w for w in (panel, panel.side) if w.isVisible()]
        box = wins[0].geometry()
        for w in wins[1:]:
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

    def save(w, name):
        (both() if w is panel and os.environ.get("FLING_SHOT_BOTH") == "1" else w.grab()).save(out(name))
        if w is panel and os.environ.get("FLING_SHOT_BOTH") == "1":    # for make_hero_gif's windows.gif
            # {"panel", "side", "button" (the corner's one that hides the second window)}: [x, y, w, h] in the picture
            wins = [x for x in (panel, panel.side) if x.isVisible()]
            ox, oy = min(x.geometry().x() for x in wins), min(x.geometry().y() for x in wins)
            k = panel.grab().width() / panel.width()
            b = panel.corner.side
            g = b.mapToGlobal(b.rect().topLeft())
            box = lambda x, y, ww, hh: [round(v * k) for v in (x - ox, y - oy, ww, hh)]
            wg = panel.widgets
            gw = wg.mapToGlobal(wg.rect().topLeft())
            with open(out("panel-windows").replace(".png", ".json"), "w") as f:
                json.dump({"panel": box(*panel.geometry().getRect()), "button": box(g.x(), g.y(), b.width(), b.height()),
                           "widgets": box(gw.x(), gw.y(), wg.width(), wg.height()) if wg.isVisible() else None,
                           "side": box(*panel.side.geometry().getRect()) if panel.side.isVisible() else None}, f)
        if name == "panel" and os.environ.get("FLING_SHOT_NOEXT") == "1":   # where "Install" is, for make_hero_gif
            # "Install" is in the second window: [x, y, w, h] of it, then of that window, in the picture
            wins = [x for x in (panel, panel.side) if x.isVisible()] if os.environ.get("FLING_SHOT_BOTH") == "1" else [panel]
            ox, oy = min(x.geometry().x() for x in wins), min(x.geometry().y() for x in wins)
            k = panel.grab().width() / panel.width()
            g = panel.i_ext.mapToGlobal(panel.i_ext.rect().topLeft())
            sg = panel.side.geometry()
            with open(out("panel-install").replace(".png", ".json"), "w") as f:
                json.dump([round(v * k) for v in (g.x() - ox, g.y() - oy, panel.i_ext.width(), panel.i_ext.height(),
                                                  sg.x() - ox, sg.y() - oy, sg.width(), sg.height())], f)
        print("saved", out(name), flush=True)

    def ring_state():
        """FLING_SHOT_RING=hover:up,down:right — the d-pad ring's quarters lit as by the mouse / a press."""
        for item in filter(None, os.environ.get("FLING_SHOT_RING", "").split(",")):
            how, arrow = item.split(":")
            for ring in panel.findChildren(A.DPadRing):
                if how == "hover":
                    ring._set_hover(arrow)
                else:
                    ring._arrows[arrow].setDown(True)
        if os.environ.get("FLING_SHOT_RING"):
            end = time.monotonic() + 0.4                  # past the easing
            while time.monotonic() < end:
                app.processEvents()

    def step():
        if not queue:
            app.quit()
            return
        name = queue.pop(0)
        try:
            if name == "panel":
                panel.show_panel()
                wait = 3500 if os.environ.get("FLING_SHOT_STAGE") == "1" else 900   # past the "Connected" flash
                if os.environ.get("FLING_SHOT_CASTING") == "1":
                    wait = 7000                            # and the cover has come
                QTimer.singleShot(wait, lambda: (ring_state(), save(panel, "panel"), panel.hide(), step()))
                return
            if name.startswith("settings"):
                if name == "settings-remote" and os.environ.get("FLING_SHOT_STAGE") == "1":
                    state.tv_health = {state.device["ip"]: {"problems": [], "source": "app"}}   # "Fling Agent ✓"
                    state.tva.tv = lambda: {"name": "Samsung Q80 (55)", "kind": "samsung", "ip": "192.0.2.30"}
                    state.tva.mode = lambda: "net"
                page = {"settings": "appearance", "settings-remote": "remote",
                        "settings-access": "tailscale"}[name]
                A.open_settings(panel, page)
                import fling_settings as S
                win = getattr(panel, "_settings", None) or next(
                    w for w in app.topLevelWidgets() if isinstance(w, S.SettingsWindow))
                win.resize(900, 690 if name == "settings" else (800 if name == "settings-access" else 320))
                if name == "settings-access":
                    win.resize(900, 940)
                QTimer.singleShot(900, lambda: (save(win, name), win.hide(), step()))
                return
            if name == "connect":                  # Connect TV, opened from the open panel: its own window
                panel.show_panel()
                panel.open_setup()
                w = panel._setup
                print("connect: own window", w.isWindow() and panel._view is not w, w.size().width(), w.size().height(), flush=True)
                QTimer.singleShot(1500, lambda: (save(w, name), w.hide(), panel.hide(), step()))
                return
            if name == "tv-chooser":
                import fling_devices as D
                panel.show_panel()
                w = D.open_picker(panel, search=False)
                QTimer.singleShot(3000, lambda: (save(w, name), w.hide(), step()))
                return
            if name == "catalog":
                import fling_tools
                if os.environ.get("FLING_SHOT_STAGE") == "1":   # a demo TV on ADB and demo versions: no network
                    import fling_catalog as CAT
                    tv = state.device
                    CAT.tv_basic = lambda: CAT.TvInfo(tv["ip"], tv["name"], True)
                    CAT.tv_probe = lambda info: CAT.TvInfo(info.ip, info.name, True, ["armeabi-v7a"], "14", 34,
                                                           {"com.limelight": "12.1"})
                    demo = {"vlc": ("3.7.1", 45), "kodi": ("21.3", 65), "jellyfin": ("0.20.1", 29),
                            "moonlight": ("12.2", 11)}
                    CAT.peek = lambda app, abis, fresh=False: fling_tools.Release(
                        demo.get(app.key, ("1.0", 20))[0], "https://example.com/" + app.key + ".apk",
                        app.key + ".apk", demo.get(app.key, ("1.0", 20))[1] << 20, abi="armeabi-v7a")
                w = fling_tools.open_window(tab="catalog")
                if os.environ.get("FLING_SHOT_STAGE") == "1":
                    w.resize(540, 860)
                card = os.environ.get("FLING_SHOT_CARD")   # one app's card (catalog-<key>-<lang>.png)
                if card:
                    import fling_catalog as CAT

                    def one():
                        c = next((x for x in w.findChildren(CAT.AppCard) if x.app.key == card), None)
                        if c is not None:
                            save(c, f"catalog-{card}")
                        w.hide(); step()
                    QTimer.singleShot(1500, one)
                    return
                QTimer.singleShot(1200, lambda: (save(w, name), w.hide(), step()))
                return
            if name == "widget-drag":
                widget_drag(app, panel, out, step)
                return
            if name == "guide":                    # "How to use" (README: FLING_SHOT_SCALE=1, after make_help.py)
                A.open_help(panel)
                w = panel._help
                w.resize(864, 640)
                QTimer.singleShot(1200, lambda: (save(w, name), w.hide(), step()))
                return
            if name == "tray":
                t = A.Tray.__new__(A.Tray)
                from PyQt6.QtCore import QObject
                from PyQt6.QtWidgets import QMenu
                QObject.__init__(t)
                t.state, t.panel = state, panel
                t.menu = QMenu()
                look = t.menu.palette()                    # offscreen Qt knows no dark palette: the keys' icons were black
                look.setColor(t.menu.foregroundRole(), A.T.fg)
                t.menu.setPalette(look)
                type(state).panel = property(lambda self: "casting")   # a video Flingport sent plays: its keys show
                t.build_menu()
                t.menu.popup(panel.screen().availableGeometry().center())
                QTimer.singleShot(900, lambda: (save(t.menu, "tray-menu"), t.menu.hide(), step()))
                return
        except Exception as e:
            import traceback
            traceback.print_exc()
            print("failed", name, e, flush=True)
            failed.append(name)
        step()

    QTimer.singleShot(500, step)
    app.exec()
    os._exit(1 if failed else 0)


def widget_drag(app, panel, out, step):
    """Frames of a drag: before, lifted, over a place in the panel, dropped, and on its way back."""
    from PyQt6.QtCore import QPoint, QPointF, QRect, Qt, QTimer
    from PyQt6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPolygonF
    from PyQt6.QtWidgets import QWidget
    import fling_app as A
    import fling_widgetdrag as WD
    import fling_widgets as W
    import fling_widgetui as U
    en = A.LANG == "en"
    demo = {"MMM-FlingPortNow": (("YouTube", "Playing · Living room") if en else ("YouTube", "Играет · Гостиная")),
            "MMM-WiFiPassword": (("Guest-Net", "password: sunflower42") if en else ("Guest-Net", "пароль: sunflower42")),
            "MMM-FlingportClimate": (("21.5°  →  22°", "Living room · heating") if en else ("21.5°  →  22°", "Гостиная · обогрев"))}

    class View(QWidget):
        def __init__(self, page):
            super().__init__()
            self.big, self.small = demo.get(page.record["module"], ("—", ""))

        def start(self): pass
        def stop(self): pass
        def run(self, js, done=None): pass

        def paintEvent(self, e):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(A.T.fg)
            p.setFont(A.font(20, QFont.Weight.DemiBold))
            p.drawText(QRect(8, 4, self.width() - 16, 36), Qt.AlignmentFlag.AlignVCenter, self.big)
            p.setPen(A.T.fg_a(0.6))
            p.setFont(A.font(11.5))
            p.drawText(QRect(8, 40, self.width() - 16, 22), Qt.AlignmentFlag.AlignVCenter, self.small)
            p.end()

    class Engine(U.Engine):
        def problem(self): return None
        def make_view(self, page): return View(page)

    panel.state.catt_ok = True                     # not the first setup: the remote and its second window
    panel.state.conf.pop("compact", None)
    cards = panel.widgets
    cards.engine = Engine(cards.library)
    for m in demo:
        path = next(x for x in W.bundled() if os.path.basename(x) == m)
        pkg = W.Package(W.read_package(path))
        cards.library.install(pkg, list(pkg.permissions), [], {"height": 70})
    for r in cards.library.records:
        cards.library.update(r["module"], height=70)
    panel.show_panel()
    tag = os.environ.get("FLING_SHOT_THEME", "dark")
    frames = []

    def shot(name, s=None, hand=None):
        wins = [w for w in (panel, panel.side) if w.isVisible()]
        box = wins[0].geometry()
        for w in wins[1:]:
            box = box.united(w.geometry())
        if s is not None:
            box = box.united(s.ghost.geometry().adjusted(14, 14, -14, -14))
        box = box.adjusted(-40, -40, 40, 40)
        k = panel.grab().width() / panel.width()
        img = QImage(round(box.width() * k), round(box.height() * k), QImage.Format.Format_ARGB32_Premultiplied)
        p = QPainter(img)
        g = QLinearGradient(0, 0, img.width(), img.height())
        dark = A.T.dark
        g.setColorAt(0, QColor("#2b3a55" if dark else "#c9d6ea")); g.setColorAt(1, QColor("#3d2b4f" if dark else "#e6d5ee"))
        p.fillRect(img.rect(), g)
        if s is not None:
            wins.append(s.ghost)
        for w in wins:
            pic = w.grab().toImage()
            pic.setDevicePixelRatio(1)
            p.drawImage(round((w.x() - box.x()) * k), round((w.y() - box.y()) * k), pic)
        if hand is not None:
            x, y = (hand.x() - box.x()) * k, (hand.y() - box.y()) * k
            arrow = QPolygonF([QPointF(0, 0), QPointF(0, 17), QPointF(4.5, 13), QPointF(8, 20.5), QPointF(10.5, 19.5),
                               QPointF(7, 12), QPointF(12.5, 12)])
            p.translate(x, y); p.scale(k, k)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QColor("black")); p.setBrush(QColor("white"))
            p.drawPolygon(arrow)
        p.end()
        path = out(f"widget-drag-{len(frames) + 1}-{name}-{tag}")
        img.save(path)
        frames.append(path)
        print("saved", path, flush=True)

    st = {}

    def at(w, x, y):
        return w.mapToGlobal(QPoint(x, y))

    def s1():
        shot("before")
        c = cards.cards["MMM-FlingPortNow"]
        st["s"] = WD.Session(cards, c, at(c.grip, 12, 12))
        QTimer.singleShot(400, s2)

    def s2():
        s = st["s"]
        g = st["s"].ghost
        hand = at(cards.cards["MMM-FlingPortNow"].grip, 12, 12) + QPoint(-60, 30)
        s.move(hand)
        QTimer.singleShot(300, lambda: (shot("lifted", s, hand), s3()))

    def s3():
        s = st["s"]
        t = next(t for t in s.targets if t.where == "after:volume")
        hand = t.mapToGlobal(t.rect().center())
        s.move(hand)
        QTimer.singleShot(350, lambda: (shot("over-panel", s, hand), s.drop(), QTimer.singleShot(600, s4)))

    def s4():
        shot("dropped")
        c = cards.cards["MMM-FlingPortNow"]
        st["s"] = s = WD.Session(cards, c, at(c.grip, 12, 12))
        QTimer.singleShot(300, lambda: s5(s))

    def s5(s):
        other = cards.cards["MMM-WiFiPassword"]
        hand = other.mapToGlobal(QPoint(other.width() // 2, 4))
        s.move(hand)
        QTimer.singleShot(350, lambda: (shot("back-to-side", s, hand), s.cancel(),
                                        QTimer.singleShot(500, lambda: (panel.hide(), step()))))

    QTimer.singleShot(3500, s1)


def main():
    args = sys.argv[1:]
    if args and args[0] == "--child":
        return child(args[1], args[2:])
    langs = [a for a in args if a in ("ru", "en")] or ["ru", "en"]
    shots = [a for a in args if a in SHOTS + MORE] or list(SHOTS)
    for lang in langs:
        with tempfile.TemporaryDirectory(prefix="fling-shots-") as tmp:
            roam, local = os.path.join(tmp, "Roaming"), os.path.join(tmp, "Local")
            os.makedirs(os.path.join(roam, "Fling")); os.makedirs(os.path.join(local, "Fling"))
            os.makedirs(os.path.join(tmp, ".config"))
            for path in (os.path.join(roam, "Fling", "fling.json"),          # Windows
                         os.path.join(tmp, ".config", "fling.json")):        # Linux (~/.config)
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(conf_for(lang), f, ensure_ascii=False)
            icons = os.environ.get("FLING_SHOT_ICONS")
            if icons:
                import shutil
                conf = conf_for(lang)
                tv = conf["device"]["name"]
                have = [p for p in ICON_APPS if os.path.isfile(os.path.join(icons, p + ".png"))]
                conf["tv_prefs"] = {tv: {"apps": [{"name": ICON_APPS[p], "pkg": p} for p in have]}}
                for path in (os.path.join(roam, "Fling", "fling.json"), os.path.join(tmp, ".config", "fling.json")):
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(conf, f, ensure_ascii=False)
                for data in (os.path.join(local, "Fling", "tv-icons"), os.path.join(tmp, ".local", "share", "fling", "tv-icons")):
                    os.makedirs(data, exist_ok=True)
                    for p in have:
                        shutil.copy(os.path.join(icons, p + ".png"), data)
                    with open(os.path.join(data, "names.json"), "w", encoding="utf-8") as f:
                        json.dump({p: ICON_APPS[p] for p in have}, f)
            cap = os.environ.get("FLING_SHOT_CAP")       # a low screen: the panel no taller than this
            env = dict(os.environ, **({"FLING_PANEL_CAP": cap} if cap else {"FLING_PANEL_NO_CAP": "1"}), APPDATA=roam, LOCALAPPDATA=local, HOME=tmp, XDG_CONFIG_HOME=tmp)
            env.pop("FLING_PROFILE", None)               # it would win over the folders above
            env["PYTHONIOENCODING"] = "utf-8"
            if sys.platform == "win32" and os.environ.get("FLING_SHOT_REAL") != "1" or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
                with open(os.path.join(tmp, "screen.json"), "w") as f:       # read from the cwd: a path's colon would split it
                    json.dump({"screens": [{"name": "shot", "x": 0, "y": 0, "width": 3840, "height": 2400,
                                            "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}, f)
                env["QT_QPA_PLATFORM"] = "offscreen:configfile=screen.json"
                if sys.platform == "win32":
                    env["QT_QPA_FONTDIR"] = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
            r = subprocess.run([sys.executable, os.path.abspath(__file__), "--child", lang, *shots],
                               env=env, cwd=tmp, timeout=180)
            if r.returncode:
                sys.exit(f"shoot.py {lang} {' '.join(shots)}: exit code {r.returncode}")


if __name__ == "__main__":
    main()
