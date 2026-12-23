# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""widgets-<android|linux|apple>-<en|ru>.gif: the phone's home-screen widgets, the PC's mini apps and the Mac's desktop widgets,
on demo data.

    python docs/screenshots/make_widget_gifs.py <folder> [android linux apple] [--shoot]

android/<lang>/ in that folder: files/shots of a debug build, which draws them itself for each language:
    adb shell am broadcast -n app.fling.debug/app.fling.WidgetShots --es lang ru --es tv "'ТВ в гостиной'"
kde/<lang>-<dark|light>-<volume>/: --shoot takes them (the mini apps' own pages, KDE's colours).
apple/<lang>/<small|medium|large>-<volume>-<day|night>.png come from a Mac.
Nothing here shows a real TV."""
import os
import sys

if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")          # off screen Qt finds no fonts by itself

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPen
from PyQt6.QtWidgets import QApplication

import make_hero_gif as G

COL, GAP, M, HEAD, NAME, FOOT = 400, 34, 50, 74, 38, 84
TEXT = {
    "android": {
        "en": ("TV remote on your home screen", "Tap + and the TV gets louder", "Light or dark, in your colour",
               ["Remote", "One row", "Apps", "Arrows", "Volume", "Power, pause", "Player", "Square", "Power"]),
        "ru": ("Пульт ТВ на домашнем экране", "Нажали «+», и ТВ стал громче", "Светлые и тёмные, в вашем цвете",
               ["Пульт", "В одну строку", "Приложения", "Стрелки", "Громкость", "Питание, пауза", "Плеер", "Квадрат", "Питание"])},
    "linux": {
        "en": ("Mini apps next to the remote", "One press sets the volume", "Light or dark, like your desktop",
               ["Now on TV", "Volume", "Quick keys", "TV tools", "Sleep timer", "Break", "Favourites"]),
        "ru": ("Мини-приложения рядом с пультом", "Громкость одним нажатием", "Светлые и тёмные, как ваш рабочий стол",
               ["Сейчас на ТВ", "Громкость", "Быстрые кнопки", "Инструменты ТВ", "Таймер сна", "Перерыв", "Избранное"])},
    "apple": {
        "en": ("TV remote on your desktop", "Click + and the TV gets louder", "Light or dark, like your Mac", ["Medium", "Small", "Large"]),
        "ru": ("Пульт ТВ на рабочем столе", "Нажали «+», и ТВ стал громче", "Светлые и тёмные, как ваш Мак", ["Средний", "Маленький", "Большой"])}}
# column → rows → (shot, its share of the column's width, the number of its name)
BOARD = {"android": [[[("remote", 1, 0)], [("strip", 1, 1)], [("apps", 1, 2)]],
                     [[("pad", 1, 3)], [("volume", .477, 4), ("power", .477, 5)]],
                     [[("media", 1, 6)], [("square", .477, 7), ("one", .216, 8)]]],
         "linux": [[[("Now", 1, 0)], [("Volume", 1, 1)]], [[("Keys", 1, 2)], [("Tools", 1, 3)], [("Sleep", 1, 4)]],
                   [[("Break", 1, 5)], [("Favorites", 1, 6)]]],
         "apple": [[[("medium", 1, 0)], [("small", .47, 1)]], [[("large", 1, 2)]]]}
LEVELS = {"android": [10, 11, 12, 13, 14], "linux": [25, 50], "apple": [40, 44, 48, 52, 56]}
PRESS = {"android": ("remote", .902, .737), "linux": ("Volume", .82, .53), "apple": ("medium", .8825, .754)}      # where the finger or the mouse lands
MARK = {"android": ("android", "#3DDC84"), "linux": ("kde", "#1D99F3"), "apple": ("apple", "#f5f5f7")}


def shot(src, kind, lang, name, dark, vol):
    if kind == "android":
        end = ("-night" if dark else "-day") + ".png"
        f = os.path.join(src, "android", lang, name + (f"-{vol}" if name in ("remote", "strip", "pad", "volume", "square", "media") else "") + end)
    elif kind == "apple":
        f = os.path.join(src, "apple", lang, f"{name}-{vol}-{'night' if dark else 'day'}.png")
    else:
        if name not in ("Now", "Volume"):
            vol = 25
        f = os.path.join(src, "kde", f"{lang}-{'dark' if dark else 'light'}-{vol}", f"MMM-FlingPort{name}.png")
    img = QImage(f)
    assert not img.isNull(), f
    return img


def board(src, kind, lang, dark, vol):
    """One still of all of them: [(x, y, picture, name)], and how tall it is."""
    out, tall = [], 0
    for c, rows in enumerate(BOARD[kind]):
        y = 0
        for row in rows:
            x, h = M + c * (COL + GAP), 0
            for name, share, label in row:
                img = shot(src, kind, lang, name, dark, vol)
                w = round(COL * share)
                img = G.rounded(img, w) if kind == "linux" else img.scaledToWidth(w, Qt.TransformationMode.SmoothTransformation)
                out.append((x, y, img, label, name))
                x += w + round(COL * .046)
                h = max(h, img.height())
            y += h + NAME + 16
        tall = max(tall, y - 16)
    return out, tall


def make(src, kind, lang):
    title, loud, looks, names = TEXT[kind][lang]
    vols = LEVELS[kind]
    still = {(d, v): board(src, kind, lang, d, v) for d in (False, True) for v in vols if not d or kind != "apple" or v == vols[-1]}
    tall = max(h for _, h in still.values())
    cols = len(BOARD[kind])
    W, H = 2 * M + cols * COL + (cols - 1) * GAP, M + HEAD + tall + FOOT + 24
    who, fx, fy = PRESS[kind]
    accent = QColor("#0a84ff")

    def frame(a, b, t, caption, press=0.0):
        img, p = G.canvas(W, H)
        p.setPen(QColor("#ffffff"))
        p.setFont(G.font(38, True))
        p.drawText(QRectF(M, 34, W - 2 * M, 52), Qt.AlignmentFlag.AlignCenter, title)
        for (x, y, old, n, name), (_, _, new, _, _) in zip(still[a][0], still[b][0]):
            y += M + HEAD
            G.wipe(p, x, y, old, new, t, accent) if a[0] != b[0] and t < 1 else p.drawImage(x, y, new)
            p.setPen(QColor(255, 255, 255, 215))
            p.setFont(G.font(21))
            p.drawText(QRectF(x - 20, y + new.height() + 5, new.width() + 40, 30), Qt.AlignmentFlag.AlignCenter, names[n])
            if press and name == who:
                r = 16 + 12 * press
                p.setPen(QPen(QColor(10, 132, 255, round(255 * (1 - press * .6))), 4))
                p.setBrush(QColor(10, 132, 255, round(90 * (1 - press))))
                p.drawEllipse(QRectF(x + new.width() * fx - r, y + new.height() * fy - r, 2 * r, 2 * r))
                p.setBrush(Qt.BrushStyle.NoBrush)
        p.setFont(G.font(28, True))
        wide = p.fontMetrics().horizontalAdvance(caption)
        x0, y0 = (W - wide - 62) // 2, H - FOOT
        p.drawImage(x0, y0 + 2, G.mark(*MARK[kind], 46))
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(x0 + 62, y0, wide + 10, 50), Qt.AlignmentFlag.AlignVCenter, caption)
        p.end()
        return img

    frames, delays = [], []

    def add(ms, *a, **k):
        frames.append(frame(*a, **k))
        delays.append(ms)
    for dark, way in ((False, vols), (True, vols[::-1])):          # dark: only the last level is shown
        a = (dark, way[0])
        add(1500, a, a, 1, looks if dark else loud)
        for v in way[1:] if not dark else []:                       # the presses, only in the light half
            b = (dark, v)
            for pr in (.05, .5, 1.0):
                add(60, b if pr > .3 else a, b if pr > .3 else a, 1, loud, press=pr)
            a = b
            add(200, a, a, 1, loud)
        if not dark:
            add(1300, a, a, 1, loud)
        b = (not dark, a[1] if not dark else vols[0])
        if dark:
            add(900, a, a, 1, looks)
        for s in range(1, 8):
            add(40, a, b, s / 7, looks if not dark else (looks if s < 4 else loud))
    G.save_gif(frames, delays, f"widgets-{kind}-{lang}.gif", palette_of=None)


def shoot(src):
    import shoot_widgets as S
    every = [f"MMM-FlingPort{name}" for rows in BOARD["linux"] for row in rows for name, _, _ in row]
    for lang, tv in (("en", "Living room"), ("ru", "Гостиная")):
        for scheme, accent in (("dark", "#3daee9"), ("light", "#2980b9")):
            for vol in LEVELS["linux"]:
                S.shoot(os.path.join(src, "kde", f"{lang}-{scheme}-{vol}"), 300, scheme, accent,
                        every if vol == 25 else ["MMM-FlingPortNow", "MMM-FlingPortVolume"], lang, tv, vol)


if __name__ == "__main__":
    app = QApplication(sys.argv[:1])
    args = [a for a in sys.argv[1:] if a != "--shoot"]
    langs = [a for a in args if a in ("en", "ru")] or ["en", "ru"]
    args = [a for a in args if a not in ("en", "ru")]
    if "--shoot" in sys.argv:
        shoot(args[0])
    for kind in args[1:] or list(BOARD):
        for lang in langs:
            make(args[0], kind, lang)
