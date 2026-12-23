# SPDX-License-Identifier: MIT
"""Pictures of the bundled widgets' pages on demo data, for shoot.py (FLING_SHOT_WIDGETS).

    python docs/screenshots/shoot_widgets.py <out folder> [width] [dark|light] [accent]

Offscreen Qt draws no web view, so the pages are rendered here instead: each module's real page
(desktop/mm: index.html, the runtime and the module) from a local server on 127.0.0.1, in
headless Chrome / Edge, with a demo bridge in place of Flingport's (a TV that is on, no network:
the modules picked here need none). <out>/<module>.png at 2x, cut to the page's height."""
import http.server
import json
import os
import socketserver
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.join(os.path.dirname(HERE), "..", "desktop")
sys.path.insert(0, os.path.abspath(DESKTOP))
import fling_widgets as W  # noqa: E402
from shoot_popup import BROWSERS  # noqa: E402

# module → its English config (as Settings → Widgets adds it)
MODULES = ["MMM-FlingPortKeys", "MMM-FlingPortFavorites"]


def config(name):
    folder = os.path.join(W.assets(), "modules")
    for f in ("own.json", "catalog.json"):
        with open(os.path.join(folder, f), encoding="utf-8") as fh:
            for m in json.load(fh)["modules"]:
                if m["module"] == name:
                    return m["config"].get("en") or {}
    return {}


BRIDGE = """<style>html,body{width:%(w)dpx!important;overflow:hidden}</style><script>
(() => {
const look = %(look)s, cfg = %(cfg)s, name = %(name)s;
const state = Object.assign({tv: {name: %(tv)s, online: true}, app: "YouTube", title: "Big Buck Bunny",
                             playing: true, volume: %(vol)d}, look);
const answers = {boot: () => Object.assign({module: name, config: cfg, height: 0}, look),
                 state: () => state, "store.get": () => null, "climate.get": () => ({configured: false, sources: []}),
                 "sleep.get": () => ({until: null, fired: false}),
                 "tools.get": () => ({actions: ["screenshot", "input", "settings", "optimize", "reboot"], online: true})};
globalThis.__flingportCall = async (method, args) => JSON.stringify(answers[method] ? answers[method]() : null);
})();
</script>"""


def shoot(out_dir, width=280, scheme="dark", accent="#4a7dd6", modules=MODULES, lang="en", tv="Living room", vol=24):
    os.makedirs(out_dir, exist_ok=True)
    look = {"lang": lang, "theme": {"dark": scheme == "dark", "accent": accent}, "motion": False}
    current = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            name = current["name"]
            got = W.page_file(os.path.join(W.assets(), "modules", name), name, self.path.split("?")[0])
            if got is None:
                self.send_error(404)
                return
            kind, data = got
            if kind.startswith("text/html"):
                bridge = BRIDGE % {"look": json.dumps(look), "cfg": json.dumps(config(name)), "name": json.dumps(name), "w": width, "tv": json.dumps(tv), "vol": vol}
                data = data.decode("utf-8").replace("<script", bridge + "<script", 1).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    exe = next(b for b in BROWSERS if os.path.isfile(b))
    from PyQt6.QtGui import QImage
    try:
        for name in modules:
            current["name"] = name
            with tempfile.TemporaryDirectory(prefix="fling-widget-") as tmp:
                raw = os.path.join(tmp, "raw.png")
                subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                                f"--user-data-dir={os.path.join(tmp, 'profile')}", "--lang=en-US",
                                "--force-device-scale-factor=2", f"--window-size={max(width, 600)},600", "--virtual-time-budget=4000",
                                f"--screenshot={raw}", f"http://127.0.0.1:{port}/index.html"],
                               check=True, capture_output=True, timeout=60)
                img = QImage(raw)
                bg = img.pixel(4, img.height() - 4)
                y = img.height() - 1
                while y > 0 and all(img.pixel(x, y) == bg for x in range(0, img.width(), 3)):
                    y -= 1
                out = os.path.join(out_dir, name + ".png")
                img.copy(0, 0, min(img.width(), 2 * width), min(img.height(), y + 12)).save(out)
                print("widget", out, flush=True)
    finally:
        srv.shutdown()


if __name__ == "__main__":
    a = sys.argv[1:]
    shoot(a[0], int(a[1]) if len(a) > 1 else 280, *(a[2:4]))
