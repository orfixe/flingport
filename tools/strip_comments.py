#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Removes comments from the files Flingport ships (the Linux setup, the browser extension).
The source keeps them; what people install doesn't need them.

    python tools/strip_comments.py <file or folder>...

.py: a comment goes, the code stays as it was. The result must parse to the same syntax tree,
     or the file is left alone and the run fails. Shebang, coding line and the licence lines
     at the top (SPDX, Copyright, Port of Fling…) stay: the MIT licence wants them in copies.
.js/.css: // and /* */ comments go, outside strings, template literals and regular
     expressions; /*! … */ (a licence) stays.
Standard library only."""
from __future__ import annotations

import ast
import io
import sys
import tokenize
from pathlib import Path

KEEP = ("SPDX-License-Identifier", "Copyright", "Port of Fling")


def _keep_py(text: str, row: int) -> bool:
    return row <= 2 and (text.startswith("#!") or "coding" in text) or any(k in text for k in KEEP)


def strip_py(src: str) -> str:
    cuts: dict[int, int] = {}                         # row → column where its comment starts
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.COMMENT and not _keep_py(tok.string, tok.start[0]):
            cuts[tok.start[0]] = tok.start[1]
    out = []
    for row, line in enumerate(src.splitlines(keepends=True), 1):
        if row in cuts:
            end = "\n" if line.endswith("\n") else ""
            code = line[:cuts[row]].rstrip()
            if not code:
                continue                              # a line that was only a comment
            line = code + end
        out.append(line)
    text = "".join(out)
    if ast.dump(ast.parse(src)) != ast.dump(ast.parse(text)):
        raise ValueError("the code changed")
    return text


_REGEX_AFTER = set("(,=:[!&|?{};+-*%~^<>")
_REGEX_WORDS = {"return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw",
                "instanceof", "yield", "await"}


def strip_js(src: str, css: bool = False) -> str:
    out, i, n = [], 0, len(src)
    prev = ""                                         # the last thing that wasn't space or a comment
    word = ""                                         # the last word, for "return /re/"
    braces: list[int] = []                            # template literals: open ${ depth per level
    while i < n:
        c = src[i]
        two = src[i:i + 2]
        if two == "/*":
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            if src.startswith("/*!", i):
                out.append(src[i:j])
            elif out and not out[-1][-1:].isspace() and j < n and not src[j].isspace():
                out.append(" ")                       # a/**/b must not become ab
            elif out and out[-1][-1:] in (" ", "\t"):
                while j < n and src[j] in " \t":      # "{ /* x */ }" → "{ }", not "{  }"
                    j += 1
                if j < n and src[j] == "\n":
                    out[-1] = out[-1].rstrip(" \t")
            i = j
            continue
        if two == "//" and not css:
            j = src.find("\n", i)
            i = n if j < 0 else j
            while out and out[-1] and out[-1][-1] in " \t":
                out[-1] = out[-1][:-1]
            continue
        if c in "'\"" or (c == "`" and not css):
            j = i + 1
            while j < n and src[j] != c:
                if src[j] == "\\":
                    j += 1
                elif c == "`" and src.startswith("${", j):
                    break
                j += 1
            if c == "`" and j < n and src.startswith("${", j):
                out.append(src[i:j + 2]); i = j + 2
                braces.append(0)
                prev, word = "{", ""
                continue
            out.append(src[i:j + 1]); i = j + 1
            prev, word = c, ""
            continue
        if not css and braces:
            if c == "{":
                braces[-1] += 1
            elif c == "}":
                if braces[-1] == 0:                   # the end of ${ … }: back into the template
                    braces.pop()
                    j = i + 1
                    while j < n and src[j] != "`":
                        if src[j] == "\\":
                            j += 1
                        elif src.startswith("${", j):
                            break
                        j += 1
                    if j < n and src.startswith("${", j):
                        out.append(src[i:j + 2]); i = j + 2
                        braces.append(0)
                        prev, word = "{", ""
                        continue
                    out.append(src[i:j + 1]); i = j + 1
                    prev, word = "`", ""
                    continue
                braces[-1] -= 1
        if c == "/" and not css and (prev == "" or prev in _REGEX_AFTER or word in _REGEX_WORDS):
            j, cls = i + 1, False
            while j < n and src[j] != "\n":
                if src[j] == "\\":
                    j += 2; continue
                if src[j] == "[":
                    cls = True
                elif src[j] == "]":
                    cls = False
                elif src[j] == "/" and not cls:
                    break
                j += 1
            j += 1
            while j < n and (src[j].isalnum()):
                j += 1                                # flags
            out.append(src[i:j]); i = j
            prev, word = "/", ""
            continue
        out.append(c)
        if not c.isspace():
            if c.isalnum() or c in "_$":
                word = word + c if (prev.isalnum() or prev in "_$") else c
            else:
                word = ""
            prev = c
        i += 1
    text = "".join(out)
    lines, blank = [], False                          # comment-only lines leave blank ones behind
    for line in text.split("\n"):
        line = line.rstrip()
        if not line:
            if blank:
                continue
            blank = True
        else:
            blank = False
        lines.append(line)
    return "\n".join(lines).strip("\n") + "\n"


def strip_file(path: Path) -> bool:
    if path.suffix not in (".py", ".js", ".mjs", ".css"):
        return False
    src = path.read_text(encoding="utf-8")
    if path.suffix == ".py":
        text = strip_py(src)
    elif path.suffix in (".js", ".mjs"):
        text = strip_js(src)
    elif path.suffix == ".css":
        text = strip_js(src, css=True)
    else:
        return False
    if text != src:
        path.write_text(text, encoding="utf-8", newline="\n")
    return True


def main(args: list[str]) -> int:
    if not args:
        print(__doc__)
        return 64
    files: list[Path] = []
    for a in args:
        p = Path(a)
        files += sorted(x for x in p.rglob("*") if x.is_file()) if p.is_dir() else [p]
    done = 0
    for f in files:
        if "vendor" in f.parts or f.name.endswith(".min.js") or f.name.endswith(".min.css"):
            continue                                  # other people's code: as they ship it
        try:
            done += strip_file(f)
        except (ValueError, SyntaxError, UnicodeDecodeError) as e:
            print(f"strip_comments: {f}: {e}", file=sys.stderr)
            return 1
    print(f"strip_comments: {done} file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
