"""Try a module in a browser:  python serve.py FOLDER_WITH_MODULES [--port 8765] [--hosts api.example.com,...]

Then open http://127.0.0.1:8765/mock/cards.html?module=MMM-Name&lang=en (dark and light side by side, 320 px)
or      http://127.0.0.1:8765/index.html?module=MMM-Name&dark=1&motion=1&config={"key":1}

Serves the runtime page with the mock bridge and the policy a platform should set. Python standard library only.
"""
import argparse, http.server, pathlib, re, urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png",
         ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp", ".ico": "image/x-icon",
         ".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf", ".mp3": "audio/mpeg"}


def policy(hosts):
    """The Content-Security-Policy of a widget page; README.md explains each part."""
    net = "".join(" https://" + h for h in hosts)
    return ("default-src 'none'; script-src 'self' 'unsafe-inline' 'unsafe-eval'%s; style-src 'self' 'unsafe-inline'%s; "
            "img-src 'self' data: blob:%s; font-src 'self' data:%s; media-src 'self' data: blob:%s; connect-src 'self'%s; "
            "frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; upgrade-insecure-requests" % ((net,) * 6))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("modules", type=pathlib.Path)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--hosts", default="")
    a = ap.parse_args()
    hosts = [h for h in a.hosts.split(",") if h]

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
            m = re.match(r"^/(index\.html|runtime/.+|vendor/.+|mock/.+|modules/.+)$", path)
            base = a.modules.resolve() if path.startswith("/modules/") else ROOT
            f = (base / path[len("/modules/") if base != ROOT else 1:]).resolve()
            if not m or base not in f.parents or not f.is_file():
                return self.answer(404, b"", "text/plain")
            body = f.read_bytes()
            if path == "/index.html":
                body = body.replace(b"<body>", b'<body>\n<script src="mock/bridge.js"></script>', 1)
            self.answer(200, body, TYPES.get(f.suffix.lower(), "application/octet-stream"), path != "/mock/cards.html")

        def answer(self, code, body, kind, csp=True):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            if csp:
                self.send_header("Content-Security-Policy", policy(hosts))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    print("http://127.0.0.1:%d/mock/cards.html?module=..." % a.port, flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
