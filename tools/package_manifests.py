# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Fills the package manifests of a release from its SHA256SUMS.txt.

    python tools/package_manifests.py [--sums dist/release/SHA256SUMS.txt | --tag v0.13.1]
                                      [--out dist/packages]

The templates live next to the build they describe:

    windows/winget/*.yaml       -> OUT/winget/manifests/o/orfixe/Flingport/<version>/
    macos/homebrew/flingport.rb -> OUT/homebrew/Casks/flingport.rb
    android/fdroid/app.fling.yml-> OUT/fdroid/metadata/app.fling.yml

In a template ${VERSION} is the release's version (desktop/fling_app.py), ${VERSION_CODE} the
Android versionCode (android/build.gradle.kts) and ${SHA256:<file>} that file's SHA-256 from
SHA256SUMS.txt. The leading comment block of a template (how it is used) is left out.

--sums takes the list windows/release.ps1 has just signed and checked. --tag downloads it from
the GitHub release instead; its signature (SHA256SUMS.txt.minisig) is checked with fling-guard
(guard/target/release, PATH or the installed Flingport), else with minisign when it is on PATH, else the run stops
(--unverified goes on without). Nothing is published: the files are for a maintainer to submit,
see docs/packages.md. Standard library only.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = "orfixe/flingport"
RELEASE_KEY = "RWRm6sdJduEyJc2SZt5ee5tDKKaWvAoJcDttUeHJh1wve7upw8c0p5AJ"   # SECURITY.md

TEMPLATES = [   # (template, output path under OUT; {v} = version)
    ("windows/winget/orfixe.Flingport.yaml", "winget/manifests/o/orfixe/Flingport/{v}/orfixe.Flingport.yaml"),
    ("windows/winget/orfixe.Flingport.installer.yaml",
     "winget/manifests/o/orfixe/Flingport/{v}/orfixe.Flingport.installer.yaml"),
    ("windows/winget/orfixe.Flingport.locale.en-US.yaml",
     "winget/manifests/o/orfixe/Flingport/{v}/orfixe.Flingport.locale.en-US.yaml"),
    ("windows/winget/orfixe.Flingport.locale.ru-RU.yaml",
     "winget/manifests/o/orfixe/Flingport/{v}/orfixe.Flingport.locale.ru-RU.yaml"),
    ("macos/homebrew/flingport.rb", "homebrew/Casks/flingport.rb"),
    ("android/fdroid/app.fling.yml", "fdroid/metadata/app.fling.yml"),
]


def read(path: str) -> str:
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def version() -> str:
    return re.search(r'^VERSION = "(.+)"', read("desktop/fling_app.py"), re.M).group(1)


def version_code() -> str:
    return re.search(r"versionCode = (\d+)", read("android/build.gradle.kts")).group(1)


def parse_sums(text: str) -> dict[str, str]:
    sums = {}
    for line in text.splitlines():
        m = re.fullmatch(r"([0-9a-fA-F]{64}) [ *]?(.+)", line.strip())
        if m:
            sums[m.group(2)] = m.group(1).lower()
    return sums


def verify(sums: str, sig: str) -> bool:
    exe = "fling-guard" + (".exe" if os.name == "nt" else "")
    # the one built here, one on PATH, or the installed Flingport's (Windows)
    for guard in (os.path.join(ROOT, "guard", "target", "release", exe), shutil.which(exe) or "",
                  os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Fling", exe)):
        if guard and os.path.isfile(guard):
            return subprocess.run([guard, "verify", sums]).returncode == 0
    if shutil.which("minisign"):
        keys = [RELEASE_KEY] + [l.strip() for l in read("security/fling-spare.pub").splitlines() if l.startswith("RW")]
        return any(subprocess.run(["minisign", "-Vm", sums, "-x", sig, "-P", k]).returncode == 0 for k in keys)
    raise SystemExit("neither fling-guard (guard/target/release) nor minisign is here to check "
                     "SHA256SUMS.txt.minisig; build the guard, install minisign, or pass --unverified")


def download_sums(tag: str, unverified: bool) -> str:
    tmp = tempfile.mkdtemp(prefix="flingport-sums-")
    base = f"https://github.com/{REPO}/releases/download/{tag}/"
    for name in ("SHA256SUMS.txt", "SHA256SUMS.txt.minisig"):
        req = urllib.request.Request(base + name, headers={"User-Agent": "flingport-package-manifests"})
        with urllib.request.urlopen(req, timeout=60) as r, open(os.path.join(tmp, name), "wb") as f:
            f.write(r.read())
    path = os.path.join(tmp, "SHA256SUMS.txt")
    if not unverified and not verify(path, path + ".minisig"):
        raise SystemExit(f"the signature of {tag}'s SHA256SUMS.txt does not verify")
    return path


def render(text: str, values: dict[str, str], sums: dict[str, str], name: str) -> str:
    lines = text.splitlines(keepends=True)
    while lines and lines[0].startswith("#") and "yaml-language-server" not in lines[0]:
        lines.pop(0)                                   # the template's own notes
    text = "".join(lines)
    for k, v in values.items():
        text = text.replace("${" + k + "}", v)

    def sha(m: re.Match) -> str:
        f = m.group(1)
        if f not in sums:
            raise SystemExit(f"{name}: {f} is not in SHA256SUMS.txt (files: {', '.join(sorted(sums))})")
        return sums[f]
    text = re.sub(r"\$\{SHA256:([^}]+)\}", sha, text)
    left = re.findall(r"\$\{[A-Z0-9_]+(?::[^}]*)?\}", text)
    if left:
        raise SystemExit(f"{name}: unknown placeholders {left}")
    return text


def main() -> int:
    ap = argparse.ArgumentParser(description="Fill the package manifests of a release (docs/packages.md).")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--sums", help="SHA256SUMS.txt of the release (default dist/release/SHA256SUMS.txt)")
    src.add_argument("--tag", help="download SHA256SUMS.txt of this GitHub release (v<version>)")
    ap.add_argument("--unverified", action="store_true", help="with --tag: skip the signature check")
    ap.add_argument("--version", help="the version (default: desktop/fling_app.py; with --tag: the tag)")
    ap.add_argument("--out", default=os.path.join(ROOT, "dist", "packages"))
    a = ap.parse_args()

    ver = a.version or (a.tag[1:] if a.tag and a.tag.startswith("v") else None) or version()
    if a.tag:
        sums_path = download_sums(a.tag, a.unverified)
    else:
        sums_path = a.sums or os.path.join(ROOT, "dist", "release", "SHA256SUMS.txt")
    with open(sums_path, encoding="utf-8") as f:
        sums = parse_sums(f.read())
    values = {"VERSION": ver, "VERSION_CODE": version_code()}

    for tpl, out in TEMPLATES:
        dst = os.path.join(a.out, *out.format(v=ver).split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "w", encoding="utf-8", newline="\n") as f:
            f.write(render(read(tpl), values, sums, tpl))
        print(dst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
