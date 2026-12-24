# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""api.github.com and github.com for update-check.ps1: one release of FlingPort, from a folder.

    update_check_server.py cert <folder>                                  a certificate for both names
    update_check_server.py serve <cert folder> <files> <version> [port]   HTTPS on 127.0.0.1
    update_check_server.py keys <desktop> <vault folder> <kind>=<ip>=<secret>...   the pairings are kept and usable
"""
import datetime
import http.server
import json
import os
import ssl
import sys

HOSTS = ("api.github.com", "github.com")
WEB = "https://github.com/orfixe/flingport"


def make_cert(folder: str) -> None:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    now = datetime.datetime.now(datetime.timezone.utc)

    def cert(name, key, issuer, signer, ca):
        b = (x509.CertificateBuilder().subject_name(name).issuer_name(issuer).public_key(key.public_key())
             .serial_number(x509.random_serial_number())
             .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=2))
             .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
             .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
             .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), critical=False))
        if not ca:
            b = b.add_extension(x509.SubjectAlternativeName([x509.DNSName(h) for h in HOSTS]), critical=False)
        return b.sign(signer, hashes.SHA256()).public_bytes(serialization.Encoding.PEM)

    def named(s):
        return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, s)])
    ca, key = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
    top = named("FlingPort update check")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "ca.crt"), "wb") as f:
        f.write(cert(top, ca, top, ca, True))
    with open(os.path.join(folder, "server.pem"), "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()))
        f.write(cert(named(HOSTS[1]), key, top, ca, False))


def serve(certs: str, files: str, version: str, port: int = 443) -> None:
    names = sorted(os.listdir(files))
    cuts = [3]                                  # the setup's connection breaks this many times, half-way

    class GitHub(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/repos/orfixe/flingport/releases/latest":
                body = json.dumps({"tag_name": f"v{version}", "html_url": f"{WEB}/releases/tag/v{version}", "body": "",
                                   "assets": [{"id": i, "name": n, "size": os.path.getsize(os.path.join(files, n)),
                                               "browser_download_url": f"{WEB}/releases/download/v{version}/{n}"}
                                              for i, n in enumerate(names, 1)]}).encode()
            elif path == "/orfixe/flingport/releases/latest":
                self.send_response(302)
                self.send_header("Location", f"{WEB}/releases/tag/v{version}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
            elif path.startswith(f"/orfixe/flingport/releases/download/v{version}/") and path.rsplit("/", 1)[1] in names:
                with open(os.path.join(files, path.rsplit("/", 1)[1]), "rb") as f:
                    body = f.read()
            else:
                return self.send_error(404)
            start = int((self.headers.get("Range") or "bytes=0-")[6:].split("-")[0])
            if start >= len(body):
                self.send_response(416)
                self.send_header("Content-Length", "0")
                return self.end_headers()
            body = body[start:]
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if path.endswith(".exe") and cuts[0]:
                cuts[0] -= 1
                body, self.close_connection = body[:len(body) // 2], True
                print(f"CUT after {start + len(body)}", flush=True)
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            print(self.headers.get("Host") if getattr(self, "headers", None) else "-", fmt % args, flush=True)

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(os.path.join(certs, "server.pem"))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), GitHub)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True, do_handshake_on_connect=False)
    srv.serve_forever()


def check_keys(desktop: str, folder: str, wanted: list[str]) -> None:
    """This version opens the vault the old one made and would still send each TV its key (no pairing anew)."""
    sys.path.insert(0, desktop)
    import fling_keys as KV
    vault = KV.Vault(folder)
    if vault.error or not vault.tvs:
        sys.exit(f"the vault of the TVs' keys: {vault.error or 'empty'}")
    for w in wanted:
        kind, ip, secret = w.split("=", 2)
        got = vault.sendable(kind, ip)
        if not got or got[0].get(KV.KINDS[kind]) != secret:
            sys.exit(f"the pairing with {ip} ({kind}) did not survive the update")
    print(f"{len(wanted)} pairings kept", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "cert":
        make_cert(sys.argv[2])
    elif sys.argv[1] == "keys":
        check_keys(sys.argv[2], sys.argv[3], sys.argv[4:])
    else:
        serve(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]) if len(sys.argv) > 5 else 443)
