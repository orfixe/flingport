#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Checks that only comments changed: each file parses to the same syntax tree as in git HEAD.
    python tools/same_code.py desktop/fling_x.py ...      → "same" per file, exit 1 on any change"""
import ast
import subprocess
import sys

bad = 0
for f in sys.argv[1:]:
    old = subprocess.run(["git", "show", f"HEAD:{f.replace(chr(92), '/')}"], capture_output=True,
                         text=True, encoding="utf-8").stdout
    new = open(f, encoding="utf-8").read()
    same = ast.dump(ast.parse(old)) == ast.dump(ast.parse(new))
    print(("same     " if same else "CHANGED  ") + f)
    bad += not same
sys.exit(1 if bad else 0)
