# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Mini apps as pictures: Settings → Mini apps shows the cards themselves, and so do their forms.

The pictures are painted, not web pages: seventeen web views for one settings page would cost more
memory than the rest of FlingPort, and the page must open without WebView2 too. They follow the
cards' own style sheets (mm/modules/*/*.css): when a card changes there, its picture changes here.

  * `CardPicture`: one card with the settings it is given, live in a form;
  * `Board`: the cards that are on. Dragged by themselves into another order, or moved with the
    arrow keys; the minus takes one off;
  * `AddTile`: a card that can be added: one click;
  * `TileList`: a list whose rows are tiles (the links, the buttons, a button's steps)."""
from __future__ import annotations

import functools
import json
import os
import re
import unicodedata

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF, QTextLayout, QTextOption
from PyQt6.QtWidgets import (QAbstractButton, QApplication, QFrame, QHBoxLayout, QListWidget, QSizePolicy, QStyle,
                             QStyledItemDelegate, QVBoxLayout, QWidget)

import fling_i18n_packs
import fling_widgets as W

F = None          # the fling_app module (fling_widgetui.bind)

GAP = 6
WIDE = 216        # px: a card's inside in the narrowest panel; the pictures are drawn at this size
OWN = "MMM-FlingPort"


# ---------------------------------------------------------------- the cards' own words

def own_words(name: str, lang: str) -> dict:
    """The texts of FlingPort's own mini app `name` in the interface's language, as the card itself
    has them: Russian and English from its translations/, the rest from the runtime's words/."""
    path = os.path.join(W.assets(), "modules", W.name_now(name), "translations", ("ru" if lang == "ru" else "en") + ".json")
    return translated(_texts(path), lang)


def _texts(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in d.items() if isinstance(v, str)} if isinstance(d, dict) else {}


@functools.lru_cache(maxsize=2)
def card_words(lang: str) -> dict:
    """{English line: the same in `lang`}: what the cards' page reads (mm/runtime/main.js)."""
    return _texts(os.path.join(W.assets(), "runtime", "words", lang + ".json")) if re.fullmatch("[a-z]{2}", lang) else {}


def translated(words: dict, lang: str) -> dict:
    """{key: English line} → the same in `lang`; a line without a translation stays English."""
    if lang in ("ru", "en"):
        return words
    known = card_words(lang)
    return {k: known.get(v) or fling_i18n_packs.translate_en(lang, v) or v for k, v in words.items()}


# ---------------------------------------------------------------- painting

def icon(p: QPainter, name: str, r: QRectF, color: QColor) -> None:
    """A line icon in `r`: the app's own, and the few that only the cards have."""
    import fling_settings as S
    p.save()
    if name in ("film", "playpause", "dot", "drop", "flame", "flake", "restart", "bin"):
        k = r.width() / 24
        p.translate(r.topLeft()); p.scale(k, k)
        p.setPen(QPen(color, 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if name == "film":
            p.drawRoundedRect(QRectF(3, 5, 18, 14), 3, 3)
            p.drawPolygon(QPolygonF([QPointF(10, 9), QPointF(15, 12), QPointF(10, 15)]))
        elif name == "playpause":
            p.drawPolygon(QPolygonF([QPointF(5, 6), QPointF(13, 12), QPointF(5, 18)]))
            p.drawLine(QPointF(17, 6), QPointF(17, 18)); p.drawLine(QPointF(21, 6), QPointF(21, 18))
        elif name == "bin":
            p.drawLine(QPointF(3, 7), QPointF(21, 7)); p.drawLine(QPointF(9, 3), QPointF(15, 3))
            p.drawPolyline(QPolygonF([QPointF(6, 7), QPointF(7, 21), QPointF(17, 21), QPointF(18, 7)]))
        elif name == "drop":
            path = QPainterPath(QPointF(12, 3.5))
            path.cubicTo(15, 7, 17.5, 10, 17.5, 13.5); path.cubicTo(17.5, 16.6, 15, 19, 12, 19)
            path.cubicTo(9, 19, 6.5, 16.6, 6.5, 13.5); path.cubicTo(6.5, 10, 9, 7, 12, 3.5)
            p.drawPath(path)
        elif name == "flame":
            path = QPainterPath(QPointF(12, 3))
            path.cubicTo(13, 7, 17, 8.5, 17, 13); path.cubicTo(17, 15.8, 14.8, 18, 12, 18)
            path.cubicTo(9.2, 18, 7, 15.8, 7, 13); path.cubicTo(7, 11, 8, 9.5, 9, 8.5)
            path.cubicTo(9, 10.5, 10, 11.5, 11, 11.5); path.cubicTo(12.5, 9.5, 12, 6, 12, 3)
            p.drawPath(path)
        elif name == "restart":                    # the arrow of the card's own CSS
            path = QPainterPath(); path.arcMoveTo(4, 4, 16, 16, 45); path.arcTo(4, 4, 16, 16, 45, 315)
            path.moveTo(20, 3); path.lineTo(20, 7.5); path.lineTo(15.5, 7.5)
            p.drawPath(path)
        elif name == "flake":
            for x, y in ((0, 9), (7.8, 4.5), (7.8, -4.5)):
                p.drawLine(QPointF(12 - x, 12 - y), QPointF(12 + x, 12 + y))
        else:
            p.drawEllipse(QPointF(12, 12), 4, 4)
    elif name in S.ICONS or name == "widgets":
        S.paint_icon(p, name, r, color)
    else:
        size = max(8, round(r.width()))
        dpr = p.device().devicePixelRatioF() if p.device() is not None else 1.0
        p.drawPixmap(r, F.glyph(name, size, color).pixmap(QSize(size, size), dpr * 2), QRectF())
    p.restore()


def tile(p: QPainter, r: QRectF, chosen=False, color: QColor | None = None, radius=11.0) -> None:
    """A tile's ground: the accent's soft tone; `chosen` has the accent round it."""
    T = F.T
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(T.accent, 2) if chosen else Qt.PenStyle.NoPen)
    p.setBrush(color or T.tonal)
    p.drawRoundedRect(r.adjusted(1, 1, -1, -1) if chosen else r, radius, radius)
    p.restore()


def key(p, r, name, k=1.0, chosen=False, size=22):
    """A tile with a picture and, below, a line where its word stands on the card."""
    T = F.T
    tile(p, r, chosen, radius=11 * k)
    s = min(size * k, r.width() * 0.6, r.height() * 0.55)
    icon(p, name, QRectF(r.center().x() - s / 2, r.center().y() - s / 2 - 5 * k, s, s), T.on_tonal)
    word(p, r.center().x(), r.bottom() - 13 * k, min(r.width() * 0.5, 40 * k), k)


def word(p, x, y, w, k=1.0, color=None):
    p.save()
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(color or F.T.fg_a(0.35))
    p.drawRoundedRect(QRectF(x - w / 2, y, w, 4 * k), 2 * k, 2 * k)
    p.restore()


def bar(p, r: QRectF, level: float):
    """An amount of 0…1."""
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    h = r.height() / 2
    p.setBrush(F.T.fg_a(0.16)); p.drawRoundedRect(r, h, h)
    if level > 0:
        p.setBrush(F.T.primary)
        p.drawRoundedRect(QRectF(r.x(), r.y(), max(r.height(), r.width() * min(1.0, level)), r.height()), h, h)
    p.restore()


def number(p, r: QRectF, text: str, px: float, color=None, bold=True):
    p.setPen(color or F.T.fg)
    p.setFont(F.font(px, QFont.Weight.DemiBold if bold else QFont.Weight.Light))
    p.drawText(r, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextDontClip, text)


def _rtl(text: str) -> bool:
    """Does it start with an Arabic or Hebrew letter? (Digits and marks say nothing.)"""
    way = next((b for b in map(unicodedata.bidirectional, text) if b in ("L", "R", "AL")), "L")
    return way != "L"


def lines(p, r: QRectF, text: str, px: float, color: QColor, most=2, center=True, bottom=False, bold=False) -> None:
    """`text` in `r` on at most `most` lines, as the card itself cuts it."""
    font = F.font(px, QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    fm = QFontMetricsF(font)
    opt = QTextOption(Qt.AlignmentFlag.AlignHCenter if center else Qt.AlignmentFlag.AlignLeading)
    opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    lay = QTextLayout(text, font)
    lay.setTextOption(opt)
    lay.beginLayout()
    rows = []
    while True:
        ln = lay.createLine()
        if not ln.isValid():
            break
        ln.setLineWidth(r.width())
        rows.append(text[ln.textStart():ln.textStart() + ln.textLength()].strip())
    lay.endLayout()
    if len(rows) > most:
        rows = [*rows[:most - 1], fm.elidedText(" ".join(rows[most - 1:]), Qt.TextElideMode.ElideRight, r.width())]
    h = fm.height()
    y = r.bottom() - h * len(rows) if bottom else r.top() + (r.height() - h * len(rows)) / 2
    p.setFont(font); p.setPen(color)
    side = Qt.AlignmentFlag.AlignHCenter if center else \
        Qt.AlignmentFlag.AlignRight if _rtl(text) else Qt.AlignmentFlag.AlignLeft
    for i, t in enumerate(rows):
        p.drawText(QRectF(r.x(), y + i * h, r.width(), h), side | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine, t)


KEY_ICONS = {"film": "film", "play": "playpause", "home": "home", "moon": "moon", "dot": "dot"}
COLOUR = re.compile(r"#[0-9a-fA-F]{6}")


def key_tile(p, r: QRectF, name: str, pic: str, chosen=False) -> None:
    """A button of "Quick keys" as its card shows it."""
    tile(p, r, chosen)
    icon(p, KEY_ICONS.get(pic, "dot"), QRectF(r.center().x() - 10, r.top() + 6, 20, 20), F.T.on_tonal)
    lines(p, r.adjusted(3, 26, -3, -1), name, 11, F.T.on_tonal)


def link_tile(p, r: QRectF, name: str, color: str, chosen=False) -> None:
    """A link of "Favourites for the TV" as its card shows it (a video's picture comes from the net: not here)."""
    own = QColor(color) if COLOUR.fullmatch(color or "") else None
    tile(p, r, chosen, own)
    pale = own is not None and own.red() * .299 + own.green() * .587 + own.blue() * .114 > 170
    fg = F.T.on_tonal if own is None else QColor("#1c1b1f") if pale else QColor("white")
    lines(p, r.adjusted(7, 5, -7, -5), name, 11, fg, center=False, bottom=True, bold=True)


def grid(n: int, cols: int, w: float, h: float, gap=GAP) -> list[QRectF]:
    cols = max(1, cols)
    one = (w - gap * (cols - 1)) / cols
    return [QRectF(i % cols * (one + gap), i // cols * (h + gap), one, h) for i in range(n)]


KEY_COLS, KEY_H = 3, 56    # MMM-FlingPortKeys: tiles of one size, a short row keeps its empty places


def key_name(k: dict) -> str:
    """What stands on a quick key: a name in capitals is one of the card's own words."""
    name = str(k.get("name") or "")
    return own_words(OWN + "Keys", F.LANG).get(name, name) if name.isupper() else name


def _rows(n, cols, h):
    n = max(1, -(-n // max(1, cols)))
    return n * h + (n - 1) * GAP


def listed(config, field, most) -> list[dict]:
    got = config.get(field) if isinstance(config, dict) else None
    return [i for i in got if isinstance(i, dict)][:most] if isinstance(got, list) else []


def level(config, name, default) -> int:
    v = config.get(name) if isinstance(config, dict) else None
    return max(0, min(100, round(v))) if type(v) in (int, float) and v == v and abs(v) < 1e9 else default


SINGLE = {"Mute": "spk_slash", "Play": "play", "Source": "login", "Home": "home", "Back": "back", "Info": "info"}


def _kind(name: str) -> str:
    name = W.name_now(name)
    return name[len(OWN):] if name.startswith(OWN) else "WiFi" if W.key_of(name) == W.key_of("MMM-WiFiPassword") else ""


def known(name: str) -> bool:
    """Is there a picture of this very card?"""
    return bool(_kind(name))


def picture_height(name: str, config: dict) -> int:
    """How high the card's picture is at WIDE."""
    kind = _kind(name)
    if kind == "Keys":
        n = len(listed(config, "keys", 8)) or 3
        return _rows(n, KEY_COLS, KEY_H)
    if kind == "Favorites":
        return _rows(len(listed(config, "items", 12)) or 3, 3, 46)
    return {"Now": 46, "Volume": 94, "VolStep": 76, "Sleep": 93, "Tools": 110, "Agent": 96, "Dim": 58, "Break": 92, "About": 70, "WiFi": 84,
            "Climate": 146 if not isinstance(config, dict) or config.get("showMode") is not False else 94}.get(kind, 58)


def paint_card(p: QPainter, name: str, config: dict) -> None:
    """The card's inside, WIDE × picture_height, from (0, 0)."""
    T, w, h, kind = F.T, float(WIDE), float(picture_height(name, config)), _kind(name)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    if kind in SINGLE:
        key(p, QRectF(0, 0, w, h), SINGLE[kind], chosen=kind == "Play")
    elif kind == "Channels":
        for r, i in zip(grid(2, 2, w, h), ("down", "up")):
            key(p, r, i)
    elif kind == "VolStep":
        bar(p, QRectF(0, 2, w, 6), .25)
        for r, i in zip(grid(2, 2, w, 58), ("spk_minus", "spk_plus")):
            key(p, r.translated(0, 18), i)
    elif kind == "Volume":
        mid = level(config, "normal", 25)
        bar(p, QRectF(0, 2, w, 6), mid / 100)
        for r, i, n, d in zip(grid(3, 3, w, 76), ("spk", "spk_wave", "spk_wave"), ("quiet", "normal", "loud"), (10, 25, 50)):
            r = r.translated(0, 18)
            tile(p, r, n == "normal")
            icon(p, i, QRectF(r.center().x() - 10, r.top() + 8, 20, 20), T.on_tonal)
            number(p, QRectF(r.x(), r.top() + 30, r.width(), 20), str(level(config, n, d)), 14, T.on_tonal)
            word(p, r.center().x(), r.bottom() - 15, 32)
    elif kind == "Browser":                            # whose tab, the clipboard
        for r, i in zip(grid(3, 3, w, 58), ("play_on_tv", "play_on_tv", "clipboard")):
            key(p, r, i)
    elif kind == "Now":
        r = QRectF(0, 2, 42, 42)
        tile(p, r, True)
        icon(p, "play", r.adjusted(11, 11, -11, -11), T.on_tonal)
        for y, n, a in ((6, 60, .25), (17, 140, .6), (29, 90, .25)):
            word(p, 54 + n / 2, y, n, 1.3, T.fg_a(a))
    elif kind == "Keys":
        got = listed(config, "keys", 8) or [{"icon": i, "name": n} for i, n in (("film", "MOVIE"), ("play", "PAUSE"), ("home", "HOME"))]
        for r, k in zip(grid(len(got), KEY_COLS, w, KEY_H), got):
            key_tile(p, r, key_name(k), k.get("icon") if isinstance(k.get("icon"), str) else "")
    elif kind == "Favorites":
        got = listed(config, "items", 12) or [{"color": c} for c in ("#c4302b", "#831010", "")]
        for r, i in zip(grid(len(got), 3, w, 46), got):
            link_tile(p, r, str(i.get("name") or ""), str(i.get("color") or ""))
    elif kind == "Sleep":
        for y, wide in ((0, 90), (50, 70)):                # "Sleep and screen": minutes, then how dark
            word(p, wide / 2, y, wide, 1.0, T.fg_a(.5))
        for i, (r, n) in enumerate(zip(grid(5, 5, w, 32), ("15", "30", "60", "90", ""))):
            tile(p, r.translated(0, 10))
            if n:
                number(p, r.translated(0, 10), n, 13, T.on_tonal)
            else:
                icon(p, "sliders", QRectF(r.center().x() - 8, r.top() + 18, 16, 16), T.on_tonal)
            tile(p, r.translated(0, 60), i == 0)
            word(p, r.center().x(), r.top() + 74, 18, .9)
    elif kind == "Tools":                              # three above two, the restart in red (its CSS)
        top, low = grid(3, 3, w, 52), [r.translated(0, 58) for r in grid(2, 2, w, 52)]
        for r, i in zip([*top, *low], ("camera", "login", "sliders", "bolt", "restart")):
            key(p, r, i, size=20)
            if i == "restart":
                red = QColor("#d9483b"); red.setAlphaF(0.22)
                tile(p, r, color=red)
    elif kind == "Agent":                              # the dot and its name, the TV's four numbers
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#34a853"))
        p.drawEllipse(QRectF(0, 4, 9, 9))
        word(p, 18 + 46, 8, 92, 1.3)
        for i, r in enumerate(grid(4, 2, w, 34)):
            r = r.translated(0, 22)
            tile(p, r, color=T.fg_a(.07))
            word(p, r.left() + 31, r.top() + 9, 42, .9, T.fg_a(.35))
            if i < 2:
                bar(p, QRectF(r.left() + 10, r.bottom() - 13, r.width() - 20, 5), (.7, .45)[i])
            elif i == 2:
                number(p, QRectF(r.left() + 4, r.top() + 12, 54, 20), "136°" if config.get("units") == "F" else "58°", 13)
            else:
                p.setPen(Qt.PenStyle.NoPen)
                for n in range(4):
                    p.setBrush(T.fg_a(.8 if n < 3 else .3))
                    p.drawRoundedRect(QRectF(r.left() + 10 + n * 7, r.bottom() - 9 - n * 3, 4, 4 + n * 3), 1, 1)
    elif kind == "Dim":                                # Off and four levels, the line about it
        for i, r in enumerate(grid(5, 5, w, 40)):
            tile(p, r, i == 0)
            word(p, r.center().x(), r.center().y(), 20, .9)
        word(p, 80, 51, 160, .9, T.fg_a(.35))
    elif kind == "Break":
        minutes = config.get("minutes") if isinstance(config, dict) else None
        minutes = max(1, min(180, round(minutes))) if type(minutes) in (int, float) and 0 < minutes < 1e6 else 10
        r = QRectF(4, 6, 80, 80)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(T.primary, 6)); p.drawEllipse(r)
        number(p, r, f"{minutes}:00", 17, bold=False)
        for q, n in zip(grid(4, 2, w - 98, 43), (5, 10, 15, 0)):
            q = q.translated(98, 0)
            tile(p, q, n == minutes or (n == 0 and minutes not in (5, 10, 15)))
            if n:
                number(p, q, str(n), 15, T.on_tonal)
            else:
                icon(p, "sliders", QRectF(q.center().x() - 9, q.center().y() - 9, 18, 18), T.on_tonal)
    elif kind == "About":
        r = QRectF(0, 0, 48, h)
        tile(p, r)
        icon(p, "film", QRectF(14, h / 2 - 10, 20, 20), T.on_tonal)
        for y, n, a in ((6, 110, .6), (20, 148, .25), (31, 148, .25), (42, 90, .25)):
            word(p, 60 + n / 2, y, n, 1.2, T.fg_a(a))
        icon(p, "search", QRectF(60, h - 16, 15, 15), T.accent)
    elif kind == "Climate":
        fahrenheit = config.get("units") == "F"
        p.setPen(T.fg)
        p.setFont(F.font(28, QFont.Weight.Light))
        p.drawText(QRectF(0, -2, 110, 36), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter
                   | Qt.TextFlag.TextDontClip,
                   "71°" if fahrenheit else "22°")
        if config.get("showHumidity") is not False:
            icon(p, "drop", QRectF(w - 66, 9, 16, 16), T.fg_a(.7))
            word(p, w - 23, 15, 46, 1.2, T.fg_a(.35))
        for x, t in ((0, "−"), (w - 52, "+")):
            tile(p, QRectF(x, 40, 52, 40))
            number(p, QRectF(x, 39, 52, 40), t, 19, T.on_tonal, bold=False)
        number(p, QRectF(52, 40, w - 104, 40), "72°" if fahrenheit else "23°", 17)
        bar(p, QRectF(0, 88, w, 6), .6)
        if config.get("showMode") is not False:
            for r, i in zip(grid(3, 3, w, 44), ("power", "flame", "flake")):
                key(p, r.translated(0, 102), i, .8, i == "flame", size=24)
    elif kind == "WiFi":
        s = h / 11
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("white"))
        x0 = (w - h) / 2
        p.drawRoundedRect(QRectF(x0, 0, h, h), 8, 8)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setBrush(QColor("#1c1b1f"))
        art = ("111010111", "101001101", "111011111", "010110010", "110101101", "001011010", "111010110", "101101001", "111011011")
        for y, row in enumerate(art):
            for x, c in enumerate(row):
                if c == "1":
                    p.drawRect(QRectF(x0 + (x + 1) * s, (y + 1) * s, s, s))
    else:                                              # a module from elsewhere: what is on it only its page knows
        tile(p, QRectF(0, 0, w, h))
        icon(p, "widgets", QRectF(w / 2 - 14, h / 2 - 14, 28, 28), T.on_tonal)


class CardPicture(QWidget):
    """One card, painted with the settings it is given."""

    def __init__(self, name: str, config: dict, most=WIDE + 40, ground=False):
        super().__init__()
        self.name, self.config, self.most, self.ground = name, config, most, ground
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        sp = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)

    PAD = 12

    def show_config(self, config: dict) -> None:
        self.config = config
        self.updateGeometry()
        self.update()

    def _k(self, w: int) -> float:
        pad = 2 * self.PAD if self.ground else 0
        return max(0.3, min(w - pad, self.most) / WIDE)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return round(picture_height(self.name, self.config) * self._k(w)) + (2 * self.PAD if self.ground else 0)

    def sizeHint(self):
        w = self.most + (2 * self.PAD if self.ground else 0)
        return QSize(w, self.heightForWidth(w))

    def minimumSizeHint(self):
        return QSize(110, self.heightForWidth(110))

    def paintEvent(self, e):
        p = QPainter(self)
        k = self._k(self.width())
        w, h = WIDE * k, picture_height(self.name, self.config) * k
        x, y = (self.width() - w) / 2, max(0.0, (self.height() - h) / 2)
        if self.ground:                                # the card itself round its inside
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(F.T.surface1)
            p.drawRoundedRect(QRectF(x - self.PAD, 0, w + 2 * self.PAD, self.height()), F.CARD_R, F.CARD_R)
        p.translate(x, y)
        p.scale(k, k)
        paint_card(p, self.name, self.config if isinstance(self.config, dict) else {})
        p.end()


# ---------------------------------------------------------------- the cards that are on

class Tile(QFrame):
    """One card on the board: the dots, its name, its settings, the minus, and the card itself."""

    def __init__(self, board: "Board", name: str, title: str, config: dict, tips: dict):
        super().__init__()
        self.board, self.name, self.title = board, name, title
        self.setObjectName("mtile")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        v = QVBoxLayout(self); v.setContentsMargins(10, 6, 8, 12); v.setSpacing(8)
        head = QHBoxLayout(); head.setSpacing(4)
        self.dots = _Dots()
        head.addWidget(self.dots)
        lab = F.label("", 12.5, weight=QFont.Weight.DemiBold, wrap=True)
        F.set_verbatim(F.plain(lab), title)
        lab.setMinimumWidth(30)
        head.addWidget(lab, 1)
        self.set_up = F.IconBtn(_gear(), tips["setup"], lambda: board.opened.emit(name), focus=True)
        self.minus = F.IconBtn(_minus(), tips["minus"], lambda: board.taken.emit(name), focus=True)
        for b, t in ((self.set_up, tips["setup"]), (self.minus, tips["minus"])):
            b.setAccessibleName(f"{F.tr(t).rstrip('…')}: {title}")
            head.addWidget(b)
        v.addLayout(head)
        self.pic = CardPicture(name, config, WIDE)
        v.addWidget(self.pic)
        v.addStretch(1)
        self.setToolTip(tips["drag"])
        self.setAccessibleDescription(F.tr(tips["drag"]))
        self._press = None
        self.paint(False)

    def paint(self, lifted: bool) -> None:
        c, T = F.Theme.css, F.T
        edge = T.accent if lifted or self.hasFocus() else T.surface1
        self.setStyleSheet(f"QFrame#mtile{{background:{c(T.surface2 if lifted else T.surface1)};border:2px solid {c(edge)};"
                           f"border-radius:{F.CARD_R}px}}")

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.paint(False)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.paint(False)

    # --- the mouse (and a finger, which Qt gives as one)
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = e.position().toPoint()

    def mouseMoveEvent(self, e):
        if self._press is None:
            return
        if self.board.lifted is None:
            if (e.position().toPoint() - self._press).manhattanLength() < QApplication.startDragDistance():
                return
            self.board.lift(self, self._press)
        self.board.drag(self.mapToParent(e.position().toPoint()))

    def mouseReleaseEvent(self, e):
        self._press = None
        if self.board.lifted is self:
            self.board.drop()

    def keyPressEvent(self, e):
        d = {Qt.Key.Key_Up: -1, Qt.Key.Key_Left: -1, Qt.Key.Key_Down: 1, Qt.Key.Key_Right: 1}.get(Qt.Key(e.key()))
        if e.key() == Qt.Key.Key_Escape and self.board.lifted is not None:
            self.board.cancel()
        elif d is not None:
            if self.isRightToLeft() and e.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                d = -d
            self.board.step(self.name, d)
        elif e.isAutoRepeat():
            return                                   # held: one card is taken, one window is opened
        elif e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Minus):
            self.board.taken.emit(self.name)
        elif e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.board.opened.emit(self.name)
        else:
            super().keyPressEvent(e)


class _Dots(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(14, 22)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        dots(p, QPointF(7, 11))
        p.end()


def dots(p, c: QPointF):
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(F.T.fg_a(0.45))
    for x in (-3, 3):
        for y in (-5.5, 0, 5.5):
            p.drawEllipse(c + QPointF(x, y), 1.4, 1.4)


def _picture(draw, size=18):
    from PyQt6.QtGui import QIcon, QPixmap
    pm = QPixmap(size * 3, size * 3); pm.setDevicePixelRatio(3)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    draw(p, QRectF(0, 0, size, size))
    p.end()
    return QIcon(pm)


def _gear():
    import fling_settings as S
    return S.icon("gear", 18, F.T.fg_a(0.75))


def _minus():
    def draw(p, r):
        badge(p, r)
    return _picture(draw)


def badge(p, r: QRectF, plus=False):
    """The round minus (or plus) of a tile."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(F.T.primary if plus else F.T.fg_a(0.62))
    p.drawEllipse(r)
    ink = F.T.on_primary if plus else F.T.surface1
    p.setPen(QPen(ink, r.width() / 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    c, d = r.center(), r.width() * .24
    p.drawLine(c - QPointF(d, 0), c + QPointF(d, 0))
    if plus:
        p.drawLine(c - QPointF(0, d), c + QPointF(0, d))
    p.restore()


class Board(QWidget):
    """The cards in their order, side by side where there is room. `ordered(name, before)`: dropped or
    moved with the keys to stand before `before` ("" = last)."""
    ordered = pyqtSignal(str, str)
    taken = pyqtSignal(str)
    opened = pyqtSignal(str)
    LEAST, GAP = 230, 10

    def __init__(self):
        super().__init__()
        self.tiles: list[Tile] = []
        self.lifted: Tile | None = None
        self._at = QPoint()
        self._start = 0
        sp = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)

    def fill(self, cards, tips: dict) -> None:
        """cards: [(name, title, config)]"""
        held = next((t.name for t in self.tiles if t.isAncestorOf(QApplication.focusWidget() or self) or t.hasFocus()), None)
        at = next((i for i, t in enumerate(self.tiles) if t.name == held), 0)
        for t in self.tiles:
            t.hide()
            t.deleteLater()
        self.lifted = None
        self.tiles = []
        for name, title, config in cards:
            t = Tile(self, name, title, config, tips)
            t.setParent(self)
            t.show()
            self.tiles.append(t)
        n = len(self.tiles)
        for i, t in enumerate(self.tiles):
            t.setAccessibleName(f"{t.title}, {i + 1} / {n}")
            if i:
                QWidget.setTabOrder(self.tiles[i - 1].minus, t)
            QWidget.setTabOrder(t, t.set_up); QWidget.setTabOrder(t.set_up, t.minus)
        if held is not None and self.tiles:            # the keyboard stays where it was
            (next((t for t in self.tiles if t.name == held), None) or self.tiles[min(at, n - 1)]).setFocus()
        self._place()
        self.updateGeometry()

    def names(self) -> list[str]:
        return [t.name for t in self.tiles]

    # --- where they stand
    def _spots(self, w: int) -> list[QRect]:
        cols = max(1, min(3, (w + self.GAP) // (self.LEAST + self.GAP)))
        one = (w - self.GAP * (cols - 1)) // cols
        out, y = [], 0
        for i in range(0, len(self.tiles), cols):
            row = self.tiles[i:i + cols]
            h = max(self._high(t, one) for t in row)
            for j in range(len(row)):
                x = j * (one + self.GAP)
                out.append(QRect(w - x - one if self.isRightToLeft() else x, y, one, h))
            y += h + self.GAP
        return out

    @staticmethod
    def _high(t: Tile, w: int) -> int:
        t.ensurePolished()
        lay = t.layout()
        lay.invalidate()
        return lay.totalHeightForWidth(w) if lay.hasHeightForWidth() else lay.totalSizeHint().height()

    def _place(self) -> None:
        for t, r in zip(self.tiles, self._spots(self.width())):
            if t is not self.lifted:
                t.setGeometry(r)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        spots = self._spots(max(w, 120))
        return spots[-1].bottom() + 1 if spots else 0

    def sizeHint(self):
        return QSize(self.LEAST * 2, self.heightForWidth(self.LEAST * 2))

    def minimumSizeHint(self):
        return QSize(150, 0)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()
        self.setMinimumHeight(self.heightForWidth(self.width()))

    # --- a drag
    def lift(self, t: Tile, press: QPoint) -> None:
        self.lifted, self._at, self._start = t, press, self.tiles.index(t)
        t.raise_()
        t.setFocus()
        t.setCursor(Qt.CursorShape.ClosedHandCursor)
        t.paint(True)

    def drag(self, pos: QPoint) -> None:
        t = self.lifted
        t.move(pos - self._at)
        area = self._area()
        if area is not None:
            area.ensureVisible(self.mapTo(area.widget(), pos).x(), self.mapTo(area.widget(), pos).y(), 0, 40)
        i = next((i for i, r in enumerate(self._spots(self.width())) if r.contains(pos)), None)
        if i is not None and self.tiles[i] is not t:
            self.tiles.insert(i, self.tiles.pop(self.tiles.index(t)))
            self._place()

    def _area(self):
        from PyQt6.QtWidgets import QScrollArea
        w = self.parentWidget()
        while w is not None and not isinstance(w, QScrollArea):
            w = w.parentWidget()
        return w

    def _release(self) -> Tile:
        t, self.lifted = self.lifted, None
        t._press = None
        t.setCursor(Qt.CursorShape.OpenHandCursor)
        t.paint(False)
        self._place()
        return t

    def drop(self) -> None:
        t = self._release()
        i = self.tiles.index(t)
        if i != self._start:
            self._tell(t.name, self.tiles[i + 1].name if i + 1 < len(self.tiles) else "")

    def cancel(self) -> None:
        self.tiles.insert(self._start, self.tiles.pop(self.tiles.index(self.lifted)))
        self._release()

    def _tell(self, name, before) -> None:
        # not from inside the tile's own event: the answer builds the tiles anew
        F.soon(self, 0, lambda: self.ordered.emit(name, before))

    def step(self, name: str, d: int) -> None:
        names = self.names()
        i = names.index(name) + d
        if 0 <= i < len(names):
            names.remove(name)
            self._tell(name, names[i] if i < len(names) else "")


# ---------------------------------------------------------------- the cards that can be added

class AddTile(QAbstractButton):
    """A card to add: its picture, name and one line about it; one click. `erase`: it was added once
    and is only off, so a small cross can remove it with its data."""

    def __init__(self, name: str, title: str, about: str, config: dict, on, erase=None):
        super().__init__()
        self.setObjectName("add-" + name)
        self.title, self.about = title, about
        self.setText(title)
        self.setAccessibleName(f"{F.tr('Добавить')}: {title}")
        self.setAccessibleDescription(about)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setProperty("ringRadius", F.CARD_R)
        self.clicked.connect(lambda: on())
        v = QVBoxLayout(self); v.setContentsMargins(12, 10, 12, 12); v.setSpacing(4)
        head = QHBoxLayout(); head.setSpacing(4)
        self.words = []
        for text, px, col, weight in ((title, 12.5, F.T.fg, QFont.Weight.DemiBold), (about, 11, F.T.fg_a(0.58), QFont.Weight.Normal)):
            lab = F.label("", px, col, weight, wrap=True)
            F.set_verbatim(F.plain(lab), F.SMALL.soft_thai(text))
            lab.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lab.setMinimumWidth(40)
            self.words.append(lab)
        head.addWidget(self.words[0], 1)
        self.erase = None
        if erase is not None:
            self.erase = F.IconBtn("close", "Удалить", lambda: erase(), focus=True)
            self.erase.setAccessibleName(f"{F.tr('Удалить')}: {title}")
            head.addWidget(self.erase)
        self.plus = _Plus()
        head.addWidget(self.plus, 0, Qt.AlignmentFlag.AlignTop)
        v.addLayout(head)
        self.words[1].setVisible(bool(about))
        v.addWidget(self.words[1])
        v.addStretch(1)
        v.addSpacing(4)
        self.pic = CardPicture(name, config, 170)
        v.addWidget(self.pic)

    def sizeHint(self):
        w = Shelf.LEAST
        return QSize(w, self.layout().totalHeightForWidth(w))

    def enterEvent(self, e):
        super().enterEvent(e)
        self.update()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.update()

    def paintEvent(self, e):
        T = F.T
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        k = 0.12 if self.isDown() else 0.06 if self.underMouse() else 0.0
        p.setBrush(F.Theme.mix(T.surface1, T.fg, k))
        p.drawRoundedRect(QRectF(self.rect()), F.CARD_R, F.CARD_R)
        p.end()


class _Plus(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(20, 20)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, e):
        p = QPainter(self)
        badge(p, QRectF(1, 1, 18, 18), plus=True)
        p.end()


class Shelf(QWidget):
    """The tiles to add, side by side where there is room, each row as high as its highest."""
    LEAST, GAP = 190, 10

    def __init__(self):
        super().__init__()
        self.tiles: list[AddTile] = []
        sp = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)

    def fill(self, tiles: list[AddTile]) -> None:
        for t in self.tiles:
            t.hide()
            t.deleteLater()
        self.tiles = tiles
        for t in tiles:
            t.setParent(self)
            t.show()
        self._place()
        self.updateGeometry()

    def _spots(self, w: int) -> list[QRect]:
        cols = max(1, min(4, (w + self.GAP) // (self.LEAST + self.GAP)))
        one = (w - self.GAP * (cols - 1)) // cols
        out, y = [], 0
        for i in range(0, len(self.tiles), cols):
            row = self.tiles[i:i + cols]
            h = max(Board._high(t, one) for t in row)
            for j in range(len(row)):
                x = j * (one + self.GAP)
                out.append(QRect(w - x - one if self.isRightToLeft() else x, y, one, h))
            y += h + self.GAP
        return out

    def _place(self) -> None:
        for t, r in zip(self.tiles, self._spots(self.width())):
            t.setGeometry(r)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        spots = self._spots(max(w, 120))
        return spots[-1].bottom() + 1 if spots else 0

    def sizeHint(self):
        return QSize(self.LEAST * 2, self.heightForWidth(self.LEAST * 2))

    def minimumSizeHint(self):
        return QSize(150, 0)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()
        self.setMinimumHeight(self.heightForWidth(self.width()))


# ---------------------------------------------------------------- a list of tiles

class TileList(QListWidget):
    """A list whose items are tiles: dragged into another place, taken off with the minus on the
    chosen one; Alt + arrows and Delete do the same. `draw(painter, rect, index, chosen)` paints one."""
    moved = pyqtSignal(int, int)                      # from, to
    removed = pyqtSignal(int)

    def __init__(self, draw, cols=1, high=36, ground=False):
        super().__init__()
        self.draw, self.cols, self.high = draw, cols, high
        self._press, self._drag = None, None
        self._pad = 10 if ground else 0
        self.setFont(F.font(12))
        self.setMouseTracking(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setMovement(QListWidget.Movement.Static)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setUniformItemSizes(True)
        self.setSpacing(0)
        self.setDragEnabled(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        c = F.Theme.css
        self.setStyleSheet(f"QListWidget{{background:{c(F.T.surface1) if ground else 'transparent'};border:none;outline:none;"
                           f"border-radius:{F.CARD_R}px;padding:{self._pad}px}}")
        self.setItemDelegate(_TileDelegate(self))
        self.setToolTip("Перетащите плитку, чтобы переставить")
        self.model().rowsInserted.connect(self._fit); self.model().rowsRemoved.connect(self._fit)
        self.model().modelReset.connect(self._fit)

    def set_cols(self, cols: int) -> None:
        if cols != self.cols:
            self.cols = cols
        self._fit()

    def cell(self) -> QSize:
        w = max(60, self.width() - 2 * self._pad)
        return QSize(max(40, (w - 1) // max(1, self.cols)), self.high + GAP)

    def _fit(self, *_):
        self.setGridSize(self.cell())
        rows = max(1, -(-self.count() // max(1, self.cols)))
        self.setFixedHeight(rows * (self.high + GAP) + 2 * self._pad + 2)

    def resizeEvent(self, e):
        self.setGridSize(self.cell())
        super().resizeEvent(e)

    def sizeHint(self):
        return QSize(240, self.height())

    def minimumSizeHint(self):
        return QSize(120, 0)

    # --- the minus on the chosen tile
    def badge_rect(self, r: QRect) -> QRectF:
        x = r.left() + 3 if self.isRightToLeft() else r.right() - GAP - 19
        y = r.top() + 3 if self.cols > 1 else r.top() + (r.height() - GAP - 18) / 2
        return QRectF(x, y, 18, 18)

    def _row_at(self, pos: QPoint) -> int:
        i = self.indexAt(pos)
        return i.row() if i.isValid() else -1

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        pos = e.position().toPoint()
        row = self._row_at(pos)
        if e.button() != Qt.MouseButton.LeftButton or row < 0:
            return
        if self.badge_rect(self.visualRect(self.model().index(row, 0))).adjusted(-3, -3, 3, 3).contains(QPointF(pos)):
            QTimer.singleShot(0, lambda: self.removed.emit(row))
            return
        self._press = pos

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        if self._press is None:
            super().mouseMoveEvent(e)
            return
        if self._drag is None:
            if (pos - self._press).manhattanLength() < QApplication.startDragDistance():
                return
            self._drag = self._row_at(self._press)
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
        row = self._row_at(pos)
        if row >= 0 and row != self._drag:
            was, self._drag = self._drag, row
            self.moved.emit(was, row)

    def mouseReleaseEvent(self, e):
        self._press = self._drag = None
        self.viewport().unsetCursor()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        row = self.currentRow()
        if e.key() == Qt.Key.Key_Delete and row >= 0:
            if e.isAutoRepeat():
                return
            self.removed.emit(row)
            return
        d = {Qt.Key.Key_Up: -self.cols, Qt.Key.Key_Down: self.cols, Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(Qt.Key(e.key()))
        if d is not None and e.modifiers() & Qt.KeyboardModifier.AltModifier:
            if 0 <= row < self.count() and 0 <= row + d < self.count():
                self.moved.emit(row, row + d)
            return
        super().keyPressEvent(e)


class _TileDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return self.parent().cell()

    def paint(self, p, option, index):
        lst = self.parent()
        on = bool(option.state & QStyle.StateFlag.State_Selected)
        r = QRectF(option.rect).adjusted(0, 0, -GAP, -GAP)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        lst.draw(p, r, index.row(), on)
        if on or option.state & QStyle.StateFlag.State_MouseOver:
            badge(p, lst.badge_rect(option.rect))
        p.restore()
