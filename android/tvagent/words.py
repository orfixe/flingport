# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The agent's words in the app's other languages, for build.sh: words.py <copy of res> writes values-xx/strings.xml
from tvagent/i18n/xx.json, {"<English as in res/values>": "<translation>"}. What isn't there stays English."""
import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape, unescape

HERE = Path(__file__).parent
FOLDER = {"id": "in", "he": "iw"}            # Android's old names for them


def english() -> dict:
    x = (HERE / "res/values/strings.xml").read_text(encoding="utf-8")
    return {k: unescape(v).replace("\\'", "'") for k, v in re.findall(r'<string name="(\w+)">(.*?)</string>', x)}


def marks(s: str) -> list:
    return sorted(re.findall(r"%\d\$s", s))


def table(pack: dict, code: str = "") -> str:
    rows = ""
    for k, en in english().items():
        t = pack.get(en)
        if not t or t == en:
            continue
        if marks(t) != marks(en):
            sys.exit(f"tvagent/i18n/{code}.json: {en!r} lost its %1$s")
        t = escape(t).replace("\\", "\\\\").replace("'", "\\'").replace('"', '\\"')
        rows += f'<string name="{k}">{t}</string>'
    return f'<?xml version="1.0" encoding="utf-8"?><resources>{rows}</resources>' if rows else ""


if __name__ == "__main__":
    for f in sorted((HERE / "i18n").glob("*.json")):
        xml = table(json.loads(f.read_text(encoding="utf-8")), f.stem)
        if xml:
            d = Path(sys.argv[1]) / ("values-" + FOLDER.get(f.stem, f.stem))
            d.mkdir()
            (d / "strings.xml").write_text(xml, encoding="utf-8")
