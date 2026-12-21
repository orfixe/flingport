#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A key written twice in a Swift [String: String] literal crashes the app the first time the
table is read ("Dictionary literal contains duplicate keys"), so a translation table would take
FlingPort down in Russian only. build.sh runs this over the overlay and stops on such a key.

    python3 macos/tools/check_dict_keys.py macos/Sources"""
import collections
import pathlib
import re
import sys

LITERAL = re.compile(r'\[String: String\]\s*=\s*\[(.*?)\n\s*\]', re.S)
KEY = re.compile(r'^\s*"((?:[^"\\]|\\.)*)"\s*:', re.M)


def duplicates(text: str) -> list[str]:
    out = []
    for m in LITERAL.finditer(text):
        counts = collections.Counter(KEY.findall(m.group(1)))
        out += [k for k, n in counts.items() if n > 1]
    return out


def main(roots: list[str]) -> int:
    bad = 0
    for root in roots:
        for p in sorted(pathlib.Path(root).rglob("*.swift")):
            for k in duplicates(p.read_text(encoding="utf-8")):
                print(f"{p}: key written twice: {k!r}", file=sys.stderr)
                bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["."]))
