# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Copies the licence texts of every Python package in this environment into one folder.

    python tools/collect_licenses.py OUT_DIR

Run it with the Python of the build venv (windows/build.ps1 does): PyInstaller bundles those
packages into Fling.exe, but keeps the licence files of only a few of them. Each package gets
OUT_DIR/<name>-<version>/ with the files its metadata lists (License-File) or that its
.dist-info holds (LICENSE*, LICENCE*, COPYING*, NOTICE*, AUTHORS*), and OUT_DIR/INDEX.txt
lists them all with the licence the package declares. Python's own LICENSE.txt goes to
OUT_DIR/Python-<version>/. A package without any licence file is named on stderr; with
--strict that fails the run.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
from importlib import metadata

PATTERN = re.compile(r"^(LICEN[CS]E|COPYING|NOTICE|AUTHORS)", re.I)


def declared(dist: metadata.Distribution) -> str:
    m = dist.metadata
    expr = m.get("License-Expression")
    if expr:
        return expr
    lic = (m.get("License") or "").strip()
    if lic and "\n" not in lic and len(lic) < 80:
        return lic
    cls = [c.split("::")[-1].strip() for c in (m.get_all("Classifier") or []) if c.startswith("License ::")]
    return "; ".join(cls) or "(not declared)"


def licence_files(dist: metadata.Distribution) -> list[tuple[str, str]]:
    """(source path, name inside the package folder) of every licence file found."""
    found: dict[str, tuple[str, str]] = {}
    files = list(dist.files or [])
    # wheels keep them in the .dist-info (licenses/ since metadata 2.4); vendored copies deeper in
    # the package (setuptools/_vendor/...) are not the package's own licence
    for f in files:
        if f.parts and f.parts[0].endswith((".dist-info", ".egg-info")) and PATTERN.match(f.name):
            src = str(dist.locate_file(f))
            if os.path.isfile(src):
                found[os.path.normcase(src)] = (src, "/".join(f.parts[1:]))
    if not found:   # an old-style package: a licence file next to its modules
        for f in files:
            if len(f.parts) <= 2 and PATTERN.match(f.name):
                src = str(dist.locate_file(f))
                if os.path.isfile(src):
                    found[os.path.normcase(src)] = (src, f.name)
    return sorted(found.values(), key=lambda t: t[1])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out")
    ap.add_argument("--strict", action="store_true", help="fail if a package has no licence file")
    a = ap.parse_args()

    shutil.rmtree(a.out, ignore_errors=True)
    os.makedirs(a.out)
    index = ["Licences of the Python packages bundled in this build (tools/collect_licenses.py).",
             "Name, version, the licence the package declares, and its files in this folder.", ""]
    missing = []
    seen = set()
    for dist in sorted(metadata.distributions(), key=lambda d: (d.metadata["Name"] or "").lower()):
        name = dist.metadata["Name"]
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        folder = f"{re.sub(r'[^A-Za-z0-9_.-]', '_', name)}-{dist.version}"
        files = licence_files(dist)
        index.append(f"{name} {dist.version}: {declared(dist)}")
        if not files:
            missing.append(name)
            index.append("    (no licence file in the package; see its project page)")
            continue
        for src, rel in files:
            dst = os.path.join(a.out, folder, *rel.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            index.append(f"    {folder}/{rel}")

    py = os.path.join(sys.base_prefix, "LICENSE.txt")
    if os.path.isfile(py):
        ver = ".".join(map(str, sys.version_info[:3]))
        os.makedirs(os.path.join(a.out, f"Python-{ver}"))
        shutil.copyfile(py, os.path.join(a.out, f"Python-{ver}", "LICENSE.txt"))
        index.append(f"Python {ver}: PSF-2.0 (with the licences of the libraries it bundles)")
        index.append(f"    Python-{ver}/LICENSE.txt")
    else:
        missing.append("Python")

    with open(os.path.join(a.out, "INDEX.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(index) + "\n")
    if missing:
        print("no licence file found for: " + ", ".join(missing), file=sys.stderr)
        if a.strict:
            return 1
    print(f"{len(seen)} packages -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
