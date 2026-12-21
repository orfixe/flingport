#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Writes macos/DesktopWidget/FlingportDot.ttf: a font of our own whose even digits are a dot and whose
odd ones are empty. A widget can't run an animation, but the system itself moves a timer's text on every
second: the last digit in this font is a dot that blinks (Looks.swift, Dot).
    python3 macos/tools/make_dot_font.py macos/DesktopWidget/FlingportDot.ttf"""
import math, struct, sys

UPM, R = 1000, 400
CHARS = "0123456789:"


def circle():
    """A TrueType circle: 8 on-curve points with the off-curve ones between them."""
    pts, k = [], R / math.cos(math.pi / 8)
    for i in range(8):
        for ang, rad, on in ((i * math.pi / 4, R, 1), ((i + .5) * math.pi / 4, k, 0)):
            pts.append((round(500 + rad * math.cos(-ang)), round(400 + rad * math.sin(-ang)), on))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    out = struct.pack(">hhhhh", 1, min(xs), min(ys), max(xs), max(ys)) + struct.pack(">HH", len(pts) - 1, 0)
    out += bytes(p[2] for p in pts)
    for axis in (0, 1):
        last = 0
        for p in pts:
            out += struct.pack(">h", p[axis] - last)
            last = p[axis]
    return out + b"\0" * (-len(out) % 4)


glyphs = [b""] + [circle() if c in "02468" else b"" for c in CHARS]
widths = [UPM] + [UPM if c != ":" else 0 for c in CHARS]
n = len(glyphs)
loca, glyf = [0], b""
for g in glyphs:
    glyf += g
    loca.append(len(glyf))
box = (100, 0, 900, 800)
seg = struct.pack(">HHHHHHH", 4, 32, 0, 4, 4, 1, 0) + struct.pack(">HHH", 0x3A, 0xFFFF, 0) + struct.pack(">HH", 0x30, 0xFFFF) \
    + struct.pack(">HH", (1 - 0x30) & 0xFFFF, 1) + struct.pack(">HH", 0, 0)
names = [(1, "Flingport Dot"), (2, "Regular"), (3, "FlingportDot"), (4, "Flingport Dot"), (5, "Version 1.0"), (6, "FlingportDot")]
store = b"".join(t.encode("utf-16-be") for _, t in names)
recs, at = b"", 0
for i, t in names:
    size = len(t) * 2
    recs += struct.pack(">HHHHHH", 3, 1, 0x409, i, size, at)
    at += size
T = {
    b"OS/2": struct.pack(">HhHHHhhhhhhhhhhh10sIIII4sHHHhhhHHIIhhHHH", 4, 909, 400, 5, 0, 650, 600, 0, 75, 650, 600, 0, 350, 50, 250, 0,
                         b"\0" * 10, 1, 0, 0, 0, b"FLNG", 0x40, 0x30, 0x3A, 800, -200, 0, 800, 200, 1, 0, 500, 800, 0, 0x20, 1),
    b"cmap": struct.pack(">HHHHI", 0, 1, 3, 1, 12) + seg,
    b"glyf": glyf,
    b"head": struct.pack(">IIIIHHQQhhhhHHhhh", 0x10000, 0x10000, 0, 0x5F0F3CF5, 3, UPM, 0, 0, *box, 0, 8, 2, 1, 0),
    b"hhea": struct.pack(">IhhhHhhhhhhhhhhhH", 0x10000, 800, -200, 0, UPM, 0, 0, 900, 1, 0, 0, 0, 0, 0, 0, 0, n),
    b"hmtx": b"".join(struct.pack(">Hh", w, 100 if g else 0) for w, g in zip(widths, glyphs)),
    b"loca": struct.pack(f">{n + 1}I", *loca),
    b"maxp": struct.pack(">IHHHHHHHHHHHHHH", 0x10000, n, 16, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0),
    b"name": struct.pack(">HHH", 0, len(names), 6 + 12 * len(names)) + recs + store,
    b"post": struct.pack(">IIhhIIIII", 0x30000, 0, 0, 0, 1, 0, 0, 0, 0),
}


def total(b):
    b += b"\0" * (-len(b) % 4)
    return sum(struct.unpack(f">{len(b) // 4}I", b)) & 0xFFFFFFFF


p = 1 << int(math.log2(len(T)))
head = struct.pack(">IHHHH", 0x10000, len(T), p * 16, int(math.log2(p)), len(T) * 16 - p * 16)
offset, body = 12 + 16 * len(T), b""
for tag in sorted(T):
    d = T[tag]
    head += tag + struct.pack(">III", total(d), offset + len(body), len(d))
    body += d + b"\0" * (-len(d) % 4)
font = bytearray(head + body)
i = font.index(struct.pack(">I", 0x5F0F3CF5)) - 4
font[i:i + 4] = struct.pack(">I", (0xB1B0AFBA - total(bytes(font))) & 0xFFFFFFFF)
open(sys.argv[1], "wb").write(font)
