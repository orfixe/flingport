# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""The "What to download" block for the top of a release's notes: one file per system, each a
direct link, and one line on what the other files are for.

    python tools/release_downloads.py [dist/release] [--out FILE]

GitHub lists a release's files by name, so the four people need are mixed with the files only
the installers read (Flingport.app.zip, SHA256SUMS.txt and its signature). The notes say which
is which. The folder is the one windows/release.ps1 fills; the version comes from the setup's
name. Nothing is published. Standard library only.
"""
from __future__ import annotations

import argparse
import os
import re
import sys

REPO = "https://github.com/orfixe/flingport"

# (file name with {v}, English, Russian)
ROWS = [
    ("Flingport-Setup-{v}.exe", "**Windows** 10 (1809+) / 11, 64-bit", "**Windows** 10 (1809+) / 11, 64-разрядная"),
    ("Flingport-{v}-mac.zip", "**macOS** 14+, Apple silicon and Intel", "**macOS** 14+, Apple silicon и Intel"),
    ("Flingport-Setup-{v}-linux.run", "**Linux**", "**Linux**"),
    ("Flingport.apk", "**Android** 8+", "**Android** 8+"),
]
# files of a release nobody downloads by hand: (name with {v}, English, Russian)
OTHER = [
    ("Flingport.app.zip", "the Mac app for the Terminal install and for updates",
     "приложение для Mac: установка из Терминала и обновления"),
    ("SHA256SUMS.txt", "the signed checksums the installers check (with `SHA256SUMS.txt.minisig`)",
     "подписанные контрольные суммы, их сверяют установщики (вместе с `SHA256SUMS.txt.minisig`)"),
    ("flingport-chrome-{v}.zip", "the browser extension for Chrome, Edge and others; it also comes inside the app",
     "расширение для Chrome, Edge и других; оно есть и внутри приложения"),
    ("flingport-firefox-{v}.zip", "the browser extension for Firefox; it also comes inside the app",
     "расширение для Firefox; оно есть и внутри приложения"),
]


def version_of(names) -> str:
    for n in names:
        m = re.fullmatch(r"Flingport-Setup-(\d+(?:\.\d+)+)\.exe", n)
        if m:
            return m.group(1)
    raise SystemExit("no Flingport-Setup-<version>.exe in the release folder")


def size(n: int) -> str:
    mb = n / (1 << 20)
    return f"{mb:.0f} MB" if mb >= 10 else f"{mb:.1f} MB"


def block(files: dict[str, int]) -> str:
    """files: name -> size in bytes. Markdown, English then Russian."""
    v = version_of(files)
    base = f"{REPO}/releases/download/v{v}/"
    out = []
    for lang, (head, cols, rest) in enumerate((
            ("### 📦 What to download", "| System | File | Size |", "The other files are not for downloading by hand: "),
            ("### 📦 Что скачать", "| Система | Файл | Размер |", "Остальные файлы вручную скачивать не нужно: "))):
        out += [head, "", cols, "|---|---|---|"]
        for row in ROWS:
            name = row[0].format(v=v)
            if name in files:
                out.append(f"| {row[1 + lang]} | [`{name}`]({base}{name}) | {size(files[name])} |")
        notes = [f"`{o[0].format(v=v)}` — {o[1 + lang]}" for o in OTHER if o[0].format(v=v) in files]
        if notes:
            out += ["", rest + "; ".join(notes) + "."]
        out.append("")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", nargs="?", default=os.path.join(os.path.dirname(__file__), "..", "dist", "release"))
    ap.add_argument("--out", help="write the block to this file instead of printing it")
    a = ap.parse_args(argv)
    files = {n: os.path.getsize(os.path.join(a.folder, n)) for n in sorted(os.listdir(a.folder))
             if os.path.isfile(os.path.join(a.folder, n))}
    text = block(files)
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(a.out)
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
