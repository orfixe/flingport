#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Build the FlingPort browser extension for every browser from one source tree.

    python extension/build.py            → extension/dist/{chrome,firefox,safari}/ + .zip files
    python extension/build.py --source   → also extension/dist/fling-source-<version>.zip, what
                                           addons.mozilla.org asks for (see store/AMO-SOURCE.md)

* chrome  — Chrome, Edge, Brave, Opera, Vivaldi, Yandex (Manifest V3, service worker)
* firefox — Firefox 128+ (Manifest V3, event page, gecko id)
* safari  — Safari 17+ web-extension folder; turn it into an app on a Mac with
            extension/safari/build-safari.sh (needs Xcode)

The zips are reproducible: the same source gives the same bytes (sorted names, a fixed date and
mode), so a reviewer can rebuild from the source package and compare. Each build is also checked
against what the Chrome Web Store and addons.mozilla.org ask (check_store below).

Standard library only.
"""
from __future__ import annotations

import json
import re
import shutil
import struct
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
import strip_comments  # noqa: E402
SRC = HERE / "src"
DIST = HERE / "dist"
VERSION = "0.13.6"

BASE = {
    "manifest_version": 3,
    "name": "__MSG_extName__",
    "short_name": "FlingPort",
    "description": "__MSG_extDesc__",
    "version": VERSION,
    "default_locale": "en",
    "icons": {str(n): f"icons/fling-{n}.png" for n in (16, 32, 48, 96, 128)},
    "action": {
        "default_title": "FlingPort",
        "default_popup": "popup.html",
        "default_icon": {str(n): f"icons/fling-{n}.png" for n in (16, 19, 32, 38)},
    },
    "options_ui": {"page": "options.html", "open_in_tab": True},
    # tabs: read the active tab's address for the app; scripting + activeTab: read the
    # page's player (resume position) only when you cast; contextMenus: the right-click
    # "Cast…" items; storage: settings and recent casts; alarms: heartbeat to the app.
    "permissions": ["tabs", "activeTab", "scripting", "storage", "contextMenus", "alarms"],
    # the FlingPort desktop app on this computer — nothing else
    "host_permissions": ["http://127.0.0.1/*"],
    # only if the person turns on "Offer to cast YouTube videos" (the popup asks the browser then):
    # a small "Cast to <TV>?" card on YouTube's video pages
    "optional_host_permissions": ["https://www.youtube.com/*", "https://m.youtube.com/*",
                                  "https://music.youtube.com/*"],
    # Only "cast-tab" gets a default key (fewer clashes with sites and other extensions);
    # the rest are assigned on the browser's shortcuts page, which the options page opens.
    "commands": {
        "cast-tab": {
            "suggested_key": {"default": "Alt+Shift+C", "mac": "Alt+Shift+C"},
            "description": "__MSG_cmdCastTab__",
        },
        "cast-tab-now": {"description": "__MSG_cmdCastNow__"},
        "play-pause": {"description": "__MSG_cmdPlayPause__"},
        "seek-back": {"description": "__MSG_cmdSeekBack__"},
        "seek-forward": {"description": "__MSG_cmdSeekForward__"},
        "volume-up": {"description": "__MSG_cmdVolUp__"},
        "volume-down": {"description": "__MSG_cmdVolDown__"},
    },
}


def manifest(target: str) -> dict:
    m = json.loads(json.dumps(BASE))
    if target == "chrome":
        m["background"] = {"service_worker": "background.js"}
        m["minimum_chrome_version"] = "116"
    elif target == "firefox":
        m["background"] = {"scripts": ["background.js"]}
        m["browser_specific_settings"] = {
            "gecko": {
                "id": "fling@orfixe.github.io",
                "strict_min_version": "128.0",
                "data_collection_permissions": {"required": ["none"]},
            }
        }
        m["options_ui"] = {"page": "options.html", "open_in_tab": True}
    elif target == "safari":
        m["background"] = {"scripts": ["background.js"], "persistent": False}
        m["browser_specific_settings"] = {"safari": {"strict_min_version": "17.0"}}
    return m


# What the extension may ask for, and nothing more: a new permission must be added here and to
# store/permissions.md (the store forms ask why each one is needed).
ALLOWED_PERMISSIONS = {"tabs", "activeTab", "scripting", "storage", "contextMenus", "alarms"}
ALLOWED_HOSTS = {"http://127.0.0.1/*"}
ALLOWED_OPTIONAL_HOSTS = {"https://www.youtube.com/*", "https://m.youtube.com/*", "https://music.youtube.com/*"}
ZIP_DATE = (2026, 1, 1, 0, 0, 0)


def png_size(path: Path) -> tuple[int, int] | None:
    head = path.read_bytes()[:24]
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", head[16:24])


def check_store(out: Path, m: dict) -> list[str]:
    """What the stores refuse or flag, found before upload: names and descriptions over their
    limits in any language, icons missing or of the wrong size, permissions nobody has
    justified, code loaded from the network or built from strings at run time."""
    bad = []
    for loc in sorted((out / "_locales").iterdir()):
        msgs = json.loads((loc / "messages.json").read_text(encoding="utf-8"))
        name, desc = msgs.get("extName", {}).get("message", ""), msgs.get("extDesc", {}).get("message", "")
        if not 0 < len(name) <= 45:
            bad.append(f"{loc.name}: extName is {len(name)} characters (1-45)")
        if not 0 < len(desc) <= 132:
            bad.append(f"{loc.name}: extDesc is {len(desc)} characters (Chrome Web Store: 132 at most)")
    if len(m.get("short_name", "")) > 12:
        bad.append("short_name over 12 characters")
    icons = dict(m["icons"])
    icons.update({f"action {k}": v for k, v in m["action"]["default_icon"].items()})
    if "128" not in m["icons"]:
        bad.append("no 128 px icon (both stores need it)")
    for size, rel in icons.items():
        want = int(str(size).split()[-1])
        got = png_size(out / rel) if (out / rel).is_file() else None
        if got != (want, want):
            bad.append(f"icon {rel}: {got or 'missing'}, the manifest says {want}x{want}")
    if set(m.get("permissions", [])) - ALLOWED_PERMISSIONS:
        bad.append(f"permissions not in ALLOWED_PERMISSIONS: {set(m['permissions']) - ALLOWED_PERMISSIONS}")
    if set(m.get("host_permissions", [])) - ALLOWED_HOSTS:
        bad.append(f"host_permissions not in ALLOWED_HOSTS: {set(m['host_permissions']) - ALLOWED_HOSTS}")
    if set(m.get("optional_host_permissions", [])) - ALLOWED_OPTIONAL_HOSTS:
        bad.append("optional_host_permissions not in ALLOWED_OPTIONAL_HOSTS")
    if "content_security_policy" in m:
        bad.append("content_security_policy set: the default MV3 policy is the one to keep")
    for f in sorted(out.rglob("*")):
        if f.suffix == ".html":
            html = f.read_text(encoding="utf-8")
            if re.search(r"<script[^>]+src=[\"']?(https?:)?//", html, re.I):
                bad.append(f"{f.name}: a script from the network")
            if re.search(r"<script(?![^>]*\bsrc=)[^>]*>\s*\S", html, re.I) or re.search(r"\son[a-z]+=", html, re.I):
                bad.append(f"{f.name}: inline script or on…= handler (MV3 refuses them)")
        elif f.suffix == ".js":
            js = f.read_text(encoding="utf-8")
            for what, rx in (("eval", r"\beval\s*\("), ("new Function", r"\bnew\s+Function\s*\("),
                             ("innerHTML/outerHTML", r"\.(inner|outer)HTML\s*="), ("insertAdjacentHTML", r"insertAdjacentHTML"),
                             ("document.write", r"document\.write"), ("remote import", r"import\s*\(\s*[\"']https?:"),
                             ("string setTimeout", r"setTimeout\(\s*[\"'`]")):
                if re.search(rx, js):
                    bad.append(f"{f.name}: {what}")
    return bad


def write_zip(src_dir: Path, z: Path, prefix: str = "") -> Path:
    """Same files → same bytes: sorted names, one date, one mode."""
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(src_dir.rglob("*"), key=lambda p: p.relative_to(src_dir).as_posix()):
            if f.is_file():
                info = zipfile.ZipInfo(prefix + f.relative_to(src_dir).as_posix(), ZIP_DATE)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                info.create_system = 3                     # the same on Windows, macOS and Linux
                zf.writestr(info, f.read_bytes(), compresslevel=9)
    return z


def build(target: str) -> Path:
    out = DIST / target
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SRC, out)
    if strip_comments.main([str(out)]):                # people get the code without the notes
        sys.exit("extension: comments could not be removed")
    for f in out.rglob("*"):                           # LF everywhere: a Windows checkout (CRLF) and a
        if f.suffix in (".js", ".css", ".html", ".json"):    # Linux one build the same bytes
            b = f.read_bytes()
            if b"\r\n" in b:
                f.write_bytes(b.replace(b"\r\n", b"\n"))
    (out / "manifest.json").write_text(json.dumps(manifest(target), indent=2, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
    bad = check_store(out, manifest(target))
    if bad:
        sys.exit(f"extension ({target}) is not ready for the stores:\n  " + "\n  ".join(bad))
    return write_zip(out, DIST / f"fling-{target}-{VERSION}.zip")


# The source package for addons.mozilla.org: the shipped files have their comments taken out by
# tools/strip_comments.py, which AMO counts as generated code, so reviewers get these files and
# rebuild with the same command (store/AMO-SOURCE.md).
SOURCE_FILES = ["extension/build.py", "extension/src", "extension/tests", "tools/strip_comments.py",
                "LICENSE", "NOTICE", "CREDITS.md"]


def source_package() -> Path:
    root = HERE.parent
    with tempfile.TemporaryDirectory(prefix="fling-src-") as tmp:
        stage = Path(tmp) / "src"
        for rel in SOURCE_FILES:
            src, dst = root / rel, stage / rel
            if src.is_dir():
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
        shutil.copy2(HERE / "store" / "AMO-SOURCE.md", stage / "README.md")
        return write_zip(stage, DIST / f"fling-source-{VERSION}.zip")


def verify_source(src_zip: Path, built: Path) -> bool:
    """Unpack the source package elsewhere, build Firefox there, compare with `built`."""
    import subprocess
    with tempfile.TemporaryDirectory(prefix="fling-verify-") as tmp:
        with zipfile.ZipFile(src_zip) as zf:
            zf.extractall(tmp)
        subprocess.run([sys.executable, "-I", str(Path(tmp) / "extension" / "build.py"), "firefox"],
                       check=True, capture_output=True, cwd=tmp)
        again = Path(tmp) / "extension" / "dist" / built.name
        return again.read_bytes() == built.read_bytes()


def main(argv: list[str]) -> int:
    with_source = "--source" in argv
    targets = [a for a in argv if a != "--source"] or ["chrome", "firefox", "safari"]
    if with_source and "firefox" not in targets:
        targets.append("firefox")
    DIST.mkdir(exist_ok=True)
    built = {}
    for t in targets:
        if t not in ("chrome", "firefox", "safari"):
            print(f"unknown target {t}", file=sys.stderr)
            return 2
        built[t] = build(t)
        print(f"{t:8} -> {built[t].relative_to(HERE.parent)}")
    if with_source:
        z = source_package()
        print(f"{'source':8} -> {z.relative_to(HERE.parent)}")
        if not verify_source(z, built["firefox"]):
            print("the source package does not rebuild the same Firefox zip", file=sys.stderr)
            return 1
        print("         rebuilt from the source package: the same bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
