#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Writes the three fonts of the desktop widgets into a folder (macos/DesktopWidget). A widget can't run an
animation, and each picture of its timeline is a whole view: a long name moved by them made 21 MB, which macOS
refuses. But the system itself moves a timer's text on every second, so the motion is in the fonts:

FlingPortDot.ttf    even digits are a dot, odd ones empty: the last digit of a timer blinks.
FlingportSlide.ttf  a timer in it is an empty space, 0 to 1 em wide by its seconds: 0-10 none, 10-40 growing,
                    40-50 whole, 50-60 none. A name in front of it, held at the right, glides to the left.
FlingPortBar.ttf    a timer in it is a solid bar, 1/1000 em long for every second: the time of what plays.

    python3 macos/tools/make_widget_fonts.py macos/DesktopWidget"""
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


def block(w, half=500):
    """A solid rectangle, 0 to w, above and below the line alike."""
    if not w:
        return b""
    xs, ys = (0, 0, w, w), (-half, half, half, -half)
    out = struct.pack(">hhhhh", 1, 0, -half, w, half) + struct.pack(">HH", 3, 0) + b"\1" * 4
    for axis in (xs, ys):
        last = 0
        for v in axis:
            out += struct.pack(">h", v - last)
            last = v
    return out + b"\0" * (-len(out) % 4)


def total(b):
    b += b"\0" * (-len(b) % 4)
    return sum(struct.unpack(f">{len(b) // 4}I", b)) & 0xFFFFFFFF


def font(name, glyphs, widths, up, down, extra=None):
    """glyphs[0] is .notdef, 1-11 are CHARS, the rest is only reached through `extra`'s GSUB."""
    n = len(glyphs)
    loca, glyf = [0], b""
    for g in glyphs:
        glyf += g
        loca.append(len(glyf))
    glyf = glyf or b"\0\0\0\0"
    shapes = [struct.unpack(">4h", g[2:10]) for g in glyphs if g]
    box = (min(b[0] for b in shapes), min(b[1] for b in shapes), max(b[2] for b in shapes), max(b[3] for b in shapes)) if shapes else (0, 0, 0, 0)
    seg = struct.pack(">HHHHHHH", 4, 32, 0, 4, 4, 1, 0) + struct.pack(">HHH", 0x3A, 0xFFFF, 0) + struct.pack(">HH", 0x30, 0xFFFF) \
        + struct.pack(">HH", (1 - 0x30) & 0xFFFF, 1) + struct.pack(">HH", 0, 0)
    ps = name.replace(" ", "")
    names = [(1, name), (2, "Regular"), (3, ps), (4, name), (5, "Version 1.0"), (6, ps)]
    store = b"".join(t.encode("utf-16-be") for _, t in names)
    recs, at = b"", 0
    for i, t in names:
        size = len(t) * 2
        recs += struct.pack(">HHHHHH", 3, 1, 0x409, i, size, at)
        at += size
    T = {
        b"OS/2": struct.pack(">HhHHHhhhhhhhhhhh10sIIII4sHHHhhhHHIIhhHHH", 4, 909, 400, 5, 0, 650, 600, 0, 75, 650, 600, 0, 350, 50, 250, 0,
                             b"\0" * 10, 1, 0, 0, 0, b"FLNG", 0x40, 0x30, 0x3A, up, -down, 0, up, down, 1, 0, up * 5 // 8, up, 0, 0x20, 3),
        b"cmap": struct.pack(">HHHHI", 0, 1, 3, 1, 12) + seg,
        b"glyf": glyf,
        b"head": struct.pack(">IIIIHHQQhhhhHHhhh", 0x10000, 0x10000, 0, 0x5F0F3CF5, 3, UPM, 0, 0, *box, 0, 8, 2, 1, 0),
        b"hhea": struct.pack(">IhhhHhhhhhhhhhhhH", 0x10000, up, -down, 0, max(widths), 0, 0, 900, 1, 0, 0, 0, 0, 0, 0, 0, n),
        b"hmtx": b"".join(struct.pack(">Hh", w, struct.unpack(">h", g[2:4])[0] if g else 0) for w, g in zip(widths, glyphs)),
        b"loca": struct.pack(f">{n + 1}I", *loca),
        b"maxp": struct.pack(">IHHHHHHHHHHHHHH", 0x10000, n, 16, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0),
        b"name": struct.pack(">HHH", 0, len(names), 6 + 12 * len(names)) + recs + store,
        b"post": struct.pack(">IIhhIIIII", 0x30000, 0, 0, 0, 1, 0, 0, 0, 0),
        **(extra or {}),
    }
    p = 1 << int(math.log2(len(T)))
    head = struct.pack(">IHHHH", 0x10000, len(T), p * 16, int(math.log2(p)), len(T) * 16 - p * 16)
    offset, body = 12 + 16 * len(T), b""
    for tag in sorted(T):
        d = T[tag]
        head += tag + struct.pack(">III", total(d), offset + len(body), len(d))
        body += d + b"\0" * (-len(d) % 4)
    out = bytearray(head + body)
    i = out.index(struct.pack(">I", 0x5F0F3CF5)) - 4
    out[i:i + 4] = struct.pack(">I", (0xB1B0AFBA - total(bytes(out))) & 0xFFFFFFFF)
    return bytes(out)


def table(fmt, values, parts):
    """`values` packed as `fmt`, with the offsets of `parts` after them, then the parts."""
    at = struct.calcsize(">" + fmt) + 2 * len(parts)
    offs, body = [], b""
    for q in parts:
        offs.append(at + len(body))
        body += q
    return struct.pack(">" + fmt + "H" * len(parts), *values, *offs) + body


def cover(glyphs):
    return struct.pack(f">HH{len(glyphs)}H", 1, len(glyphs), *glyphs)


def chain(back, here, ahead, lookup=None):
    """Chained context, format 3: each argument a list of glyph lists (`back` nearest first)."""
    sets = [cover(g) for g in back + [here] + ahead]
    recs = b"" if lookup is None else struct.pack(">HH", 0, lookup)
    size = 2 + 2 + 2 * len(back) + 2 + 2 + 2 + 2 * len(ahead) + 2 + len(recs)
    offs, body = [], b""
    for c in sets:
        offs.append(size + len(body))
        body += c
    b, h, a = offs[:len(back)], offs[len(back)], offs[len(back) + 1:]
    return struct.pack(f">HH{len(b)}HHHH{len(a)}HH", 3, len(b), *b, 1, h, len(a), *a, len(recs) // 4) + recs + body


def single(pairs):
    c = cover([a for a, _ in pairs])
    out = struct.pack(f">HHH{len(pairs)}H", 2, 6 + 2 * len(pairs), len(pairs), *[b for _, b in pairs])
    return out + c


def slide_rules():
    digit, colon = list(range(1, 11)), 11              # "0"-"9", ":"
    tens = {1: 12, 2: 13, 3: 14, 4: 15}                # of the seconds only
    units = {d: 16 + d for d in range(10)}             # after the tens 1-3
    lookups = [
        # minutes are followed by another colon: left alone
        table("HHH", (6, 0, 2), [chain([[colon]], [d + 1 for d in tens], [digit, [colon]]),
                                 chain([[colon]], [d + 1 for d in tens], [digit], 2)]),
        table("HHH", (6, 0, 1), [chain([[tens[1], tens[2], tens[3]]], digit, [], 3)]),
        table("HHH", (1, 0, 1), [single([(d + 1, g) for d, g in tens.items()])]),
        table("HHH", (1, 0, 1), [single([(d + 1, g) for d, g in units.items()])]),
    ]
    return gsub(lookups, 2)


def gsub(lookups, first):
    """Always on; the `first` lookups run, the others only when these name them."""
    lang = struct.pack(">HHHHHH", 4, 0, 0, 0xFFFF, 1, 0)
    scripts = struct.pack(">H4sH4sH", 2, b"DFLT", 14, b"latn", 14) + lang
    features = struct.pack(">H4sH", 1, b"ccmp", 8) + struct.pack(f">HH{first}H", 0, first, *range(first))
    return table("HH", (1, 0), [scripts, features, table("H", (len(lookups),), lookups)])


BAR = [3600, 600, 60, 10, 1]                           # seconds in a digit, by its place in H:MM:SS


def bar_rules():
    d, c = list(range(1, 11)), [11]
    places = [([d, c, d, d, c], None),                 # tens of hours: nothing plays that long
              ([c, d, d, c], 1), ([d, c], 2), ([c], 3), ([d], 4), ([], 5)]
    lookups = [table("HHH", (6, 0, len(places)), [chain([], d, ahead, to) for ahead, to in places])]
    for p in range(len(BAR)):
        lookups.append(table("HHH", (1, 0, 1), [single([(g, 12 + 10 * p + g - 1) for g in d])]))
    return gsub(lookups, 1)


folder = sys.argv[1]
dots = [b""] + [circle() if c in "02468" else b"" for c in CHARS]
with open(f"{folder}/FlingPortDot.ttf", "wb") as f:
    f.write(font("FlingPort Dot", dots, [UPM] + [UPM if c != ":" else 0 for c in CHARS], 800, 200))
spaces = [0] * 12 + [0, 333, 667, 1000] + [round(d * 1000 / 30) for d in range(10)]
with open(f"{folder}/FlingportSlide.ttf", "wb") as f:       # hardly any height: 1 em can be hundreds of points
    f.write(font("FlingPort Slide", [b""] * len(spaces), spaces, 1, 0, {b"GSUB": slide_rules()}))
bars = [0] * 12 + [n * v for v in BAR for n in range(10)]
with open(f"{folder}/FlingPortBar.ttf", "wb") as f:
    f.write(font("FlingPort Bar", [block(w) for w in bars], bars, 1, 0, {b"GSUB": bar_rules()}))
