# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Colour themes of the desktop app: the presets, the accent colours, and how the
"as the system" choice resolves against the current Windows / KDE theme.

Pure data and small functions only (no windows), so fling_app can import it at start-up.
Config keys (fling.json):
    theme        "auto" | a preset id below         (default "auto")
    theme_dark   preset used by "auto" on a dark system   (default "dark")
    theme_light  preset used by "auto" on a light system  (default "light")
    accent       "auto" (system) | "theme" | an ACCENTS key | "#rrggbb"   (default "auto")
    amoled       true: dark themes on a pure black background       (default false)
"""
from __future__ import annotations

import math

from PyQt6.QtCore import QObject, QTimer, QEvent
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication, QWidget

# id: (Russian name, English name, dark?, background, text, the theme's own accent)
# "dark" and "light" keep their old ids: fling.json from 0.3.3 still means the same.
PRESETS: dict[str, tuple[str, str, bool, str, str, str]] = {
    "dark":     ("Графит",   "Graphite", True,  "#2a2a2c", "#f2f2f7", "#0a84ff"),
    "midnight": ("Полночь",  "Midnight", True,  "#151b28", "#e4eaf4", "#5b8cff"),
    "oled":     ("Чёрная",   "Black",    True,  "#000000", "#f5f5f7", "#0a84ff"),
    "nord":     ("Фьорд",    "Fjord",    True,  "#2e3440", "#eceff4", "#88c0d0"),
    "mocha":    ("Мокко",    "Mocha",    True,  "#1e1e2e", "#cdd6f4", "#cba6f7"),
    "forest":   ("Лес",      "Forest",   True,  "#17211b", "#e3ede6", "#4cc38a"),
    "light":    ("Светлая",  "Light",    False, "#f6f6f6", "#1c1c1e", "#007aff"),
    "frost":    ("Иней",     "Frost",    False, "#edf2f8", "#1b2430", "#2f6fde"),
    "paper":    ("Бумага",   "Paper",    False, "#f5efe3", "#3a3026", "#b5651d"),
    "latte":    ("Латте",    "Latte",    False, "#eff1f5", "#4c4f69", "#8839ef"),
    "sage":     ("Шалфей",   "Sage",     False, "#ecf2ec", "#1f2a22", "#2f8a57"),
}
DARK_IDS = [k for k, v in PRESETS.items() if v[2]]
LIGHT_IDS = [k for k, v in PRESETS.items() if not v[2]]

# accent: (on dark, on light). "auto" = the system's, "theme" = the preset's own.
ACCENTS: dict[str, tuple[str, str]] = {
    "blue": ("#0a84ff", "#007aff"), "purple": ("#bf5af2", "#8e44ad"),
    "pink": ("#ff375f", "#d6204e"), "red": ("#ff453a", "#d70015"),
    "orange": ("#ff9f0a", "#c25e00"), "yellow": ("#ffd60a", "#9a7400"),
    "green": ("#30d158", "#1e8e3e"), "teal": ("#40c8e0", "#0a7f99"),
    "graphite": ("#a1a1a6", "#6e6e73"),
}
ACCENT_NAMES = {   # Russian (the translation key) for the tooltips
    "auto": "Системный", "theme": "Из темы", "blue": "Синий", "purple": "Фиолетовый",
    "pink": "Розовый", "red": "Красный", "orange": "Оранжевый", "yellow": "Жёлтый",
    "green": "Зелёный", "teal": "Бирюзовый", "graphite": "Графитовый",
}


# name, panel preset, accent, gradient endpoints, foreground
ICON_SETS = {
    "fling": ("Авторская", "auto", "blue", "#3E8BFF", "#5B4DFF", "#FFFFFF"),
    "system": ("Системная", "auto", "auto", None, None, None),
    "night": ("Ночь", "midnight", "purple", "#292D46", "#10111D", "#FFFFFF"),
    "paper": ("Бумага", "paper", "blue", "#FFFFFF", "#E6EBFF", "#3655CF"),
    "sea": ("Море", "frost", "teal", "#0DB6AC", "#09698D", "#FFFFFF"),
    "sunset": ("Закат", "latte", "pink", "#FF8A4C", "#D43A78", "#FFFFFF"),
    "forest": ("Лес", "forest", "green", "#5DAA5A", "#1F6B4A", "#FFFFFF"),
    "graphite": ("Графит", "dark", "graphite", "#70747B", "#373B42", "#FFFFFF"),
}


def icon_colors(key, accent):
    if key == "system":
        ink = QColor(accent)
        if ink.lightness() > 142:
            ink.setHsl(ink.hslHue(), ink.hslSaturation(), 115)
        return ink.lighter(115).name(), ink.darker(125).name(), "#FFFFFF"
    return ICON_SETS.get(key, ICON_SETS["fling"])[3:]


def is_custom(acc) -> bool:
    return isinstance(acc, str) and len(acc) == 7 and acc[0] == "#" and QColor(acc).isValid()


def name(pid: str, lang: str = "ru", tr=None) -> str:
    """A theme's name. `tr`: the app's translator (fling_app.tr) — then the name comes in the
    current language, whichever it is; without it `lang` picks Russian or English."""
    p = PRESETS.get(pid)
    if not p:
        return pid
    if tr is not None:
        return tr(p[0])
    return p[0] if lang == "ru" else p[1]


# An accent with (almost) no colour of its own - the graphite one, a grey picked by hand, a grey
# system accent. As a mid grey it says nothing: a switch that is on looks like one that is off,
# the main button like its neighbour, a link like the line beside it. So such an accent works by
# lightness alone: near-white on a dark theme, near-black on a light one.
MONO_CHROMA = 0.03


def is_mono(color) -> bool:
    """True for an accent without a hue to tell it by (OKLCH chroma under MONO_CHROMA)."""
    c = color.name() if isinstance(color, QColor) else color
    return oklch(c)[1] < MONO_CHROMA


def is_reddish(color) -> bool:
    """True for a red or pink accent: next to it the red of a danger control (the power key)
    is just one more key of the same colour and has to be told apart some other way."""
    c = color.name() if isinstance(color, QColor) else color
    _, ch, h = oklch(c)
    deg = math.degrees(h) % 360
    return ch >= 0.09 and (deg >= 345 or deg <= 40)


def readable(c: QColor, dark: bool) -> QColor:
    """Keep an accent legible on the panel: light enough on dark, dark enough on light."""
    h, s, l, _ = c.getHsl()
    if dark and l < 150:
        l = 150
    elif not dark and l > 115:
        l = 115
    return QColor.fromHsl(max(h, 0), s, l, 255)


def preset_for(conf: dict, system_dark: bool) -> str:
    """The preset the panel shows for this config on a system that is dark / light now."""
    t = conf.get("theme", "auto")
    if t in PRESETS:
        return t
    if system_dark:
        d = conf.get("theme_dark", "dark")
        return d if d in DARK_IDS else "dark"
    l = conf.get("theme_light", "light")
    return l if l in LIGHT_IDS else "light"


def resolve(conf: dict, system_dark: bool, system_accent: QColor | None) -> dict:
    """{"id", "dark", "bg", "fg", "accent"} (QColors) for a config — used by the app's
    Theme and by the live preview in Settings."""
    pid = preset_for(conf, system_dark)
    _, _, dark, bg, fg, own = PRESETS[pid]
    acc = conf.get("accent", "auto")
    if dark and conf.get("amoled"):
        bg = "#000000"
    if acc == "auto" and system_accent is not None and system_accent.isValid():
        accent = readable(QColor(system_accent), dark)
    elif is_custom(acc):
        accent = readable(QColor(acc), dark)
    elif acc in ACCENTS:
        accent = QColor(ACCENTS[acc][0 if dark else 1])
    else:                                        # "theme", or "auto" with no system colour
        accent = QColor(own)
    if is_mono(accent):                          # colourless: told by lightness (see MONO_CHROMA)
        _, c, h = oklch(accent.name())
        accent = QColor(at_tone(h, c, 96 if dark else 16))
    return {"id": pid, "dark": dark, "bg": QColor(bg), "fg": QColor(fg), "accent": accent}


# ---------------------------------------------------------------- tonal colours (as on the phone)
# The keys, chips and sliders take their colours from the accent, in tones like the phone
# app: a tone is the CIE L* lightness (0 black … 100 white), so two colours whose tones are
# far apart always read well on each other (tone 30 under tone 90 is a contrast of ~7:1).
# Hue and chroma come from OKLCH, which keeps a hue steady while the tone changes (plain
# L*a*b* turns a light blue purple). Pure arithmetic, cached per (accent, background).

def _lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gam(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _tone_of_y(y: float) -> float:
    f = y ** (1 / 3) if y > 216 / 24389 else (24389 / 27 * y + 16) / 116
    return 116 * f - 16


def _y_of_tone(t: float) -> float:
    f = (t + 16) / 116
    return f ** 3 if f ** 3 > 216 / 24389 else (116 * f - 16) / (24389 / 27)


def tone(hex_color: str) -> float:
    """L* of an sRGB colour, 0…100."""
    r, g, b = (_lin(int(hex_color[i:i + 2], 16) / 255) for i in (1, 3, 5))
    return _tone_of_y(0.2126 * r + 0.7152 * g + 0.0722 * b)


def _oklab_to_lin(L: float, a: float, b: float) -> tuple[float, float, float]:
    l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
            -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
            -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)


def oklch(hex_color: str) -> tuple[float, float, float]:
    """(L, C, hue in radians) of an sRGB colour."""
    r, g, b = (_lin(int(hex_color[i:i + 2], 16) / 255) for i in (1, 3, 5))
    l_ = (0.4122214708 * r + 0.5363026553 * g + 0.0514459929 * b) ** (1 / 3)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    bb = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L, math.hypot(a, bb), math.atan2(bb, a)


def _fit(L: float, c: float, h: float) -> tuple[float, float, float]:
    """The colour at OKLab lightness L and hue h with chroma c, or less if sRGB can't show it."""
    ca, sa = math.cos(h), math.sin(h)
    rgb = _oklab_to_lin(L, c * ca, c * sa)
    if min(rgb) >= -1e-6 and max(rgb) <= 1 + 1e-6:
        return rgb
    lo, hi = 0.0, c
    for _ in range(14):
        mid = (lo + hi) / 2
        rgb = _oklab_to_lin(L, mid * ca, mid * sa)
        if min(rgb) >= -1e-6 and max(rgb) <= 1 + 1e-6:
            lo = mid
        else:
            hi = mid
    return _oklab_to_lin(L, lo * ca, lo * sa)


def at_tone(h: float, c: float, t: float) -> str:
    """Hex colour of hue h / chroma c (OKLCH) at tone t (L*), chroma cut to fit sRGB."""
    t = max(0.0, min(100.0, t))
    if t <= 0.01:
        return "#000000"
    if t >= 99.99:
        return "#ffffff"
    want = _y_of_tone(t)
    lo, hi = 0.0, 1.0
    rgb = (0.0, 0.0, 0.0)
    for _ in range(22):
        mid = (lo + hi) / 2
        rgb = _fit(mid, c, h)
        y = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
        if y < want:
            lo = mid
        else:
            hi = mid
    return "#" + "".join(f"{round(max(0.0, min(1.0, _gam(max(0.0, v)))) * 255):02x}" for v in rgb)


def contrast(a: str, b: str) -> float:
    """WCAG contrast of two sRGB colours, 1…21 (4.5 is the least for a line of text)."""
    la, lb = sorted((sum(k * _lin(int(c[i:i + 2], 16) / 255) for k, i in ((0.2126, 1), (0.7152, 3), (0.0722, 5)))
                     for c in (a, b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def legible(color: str, on: str, need: float = 4.5) -> str:
    """`color` as a colour for text on `on`: the same hue, its tone moved just far enough for a
    contrast of `need` (darker on a light surface, lighter on a dark one). Already enough: as it is."""
    if contrast(color, on) >= need:
        return color
    _, c, h = oklch(color)
    t, step = tone(color), (1.0 if tone(on) < 50 else -1.0)
    while 0.0 < t < 100.0:
        t += step
        x = at_tone(h, c, t)
        if contrast(x, on) >= need:
            return x
    return "#ffffff" if step > 0 else "#000000"


_TONAL: dict = {}


def tonal(accent: str, bg: str, dark: bool) -> dict[str, str]:
    """Colour roles for the keys and controls, from the accent, around this background:
    primary / on_primary (a pressed key), primary_container / on_primary_container (the
    selected chip, the OK key), tonal / on_tonal / tonal_hover (every key), surface1 /
    surface2 (a pad behind keys, a segmented control's groove), outline. The background
    itself is the theme's and stays as it is (Black stays pure black)."""
    key = (accent.lower(), bg.lower(), dark)
    if key in _TONAL:
        return _TONAL[key]
    _, c, h = oklch(accent)
    pc = min(c, 0.16)                  # primary: the accent's own colourfulness
    sc = min(c * 0.35, 0.05)           # keys: the same hue, calmer
    _, bc, bh = oklch(bg)
    nc = min(bc, 0.014)                # pads: the background's own tint, not the accent's
    bt = tone(bg)
    P = lambda t: at_tone(h, pc, t)
    S = lambda t: at_tone(h, sc, t)
    N = lambda t: at_tone(bh, nc, t)
    mono = c < MONO_CHROMA             # no hue to tell "on" by: the tones stand further apart
    if dark:
        kt = max(30.0, bt + 13)
        pr = (P(96), P(12), P(46), P(100)) if mono else (P(80), P(20), P(30), P(90))
        r = dict(primary=pr[0], on_primary=pr[1], primary_container=pr[2], on_primary_container=pr[3],
                 tonal=S(kt), on_tonal=S(92), tonal_hover=S(kt + 7),
                 surface1=N(max(bt + 5, 7)), surface2=N(max(bt + 9, 11)), outline=N(max(bt + 24, 30)))
    else:
        kt = min(89.0, bt - 8)
        pr = (P(16), P(100), P(min(74.0, bt - 20)), P(6)) if mono else (P(40), P(100), P(87), P(10))
        r = dict(primary=pr[0], on_primary=pr[1], primary_container=pr[2], on_primary_container=pr[3],
                 tonal=S(kt), on_tonal=S(12), tonal_hover=S(kt - 6),
                 surface1=N(bt - 4), surface2=N(bt - 7), outline=N(bt - 28))
    _TONAL[key] = r
    return r


def scheme_dark(conf: dict) -> bool | None:
    """Light/dark that Qt's own widgets should use: True / False, or None = the system's."""
    t = conf.get("theme", "auto")
    return PRESETS[t][2] if t in PRESETS else None


class SystemWatch(QObject):
    """"As the system": restart FlingPort when Windows / KDE switches light ↔ dark or changes
    its accent colour — but never under the user's hands: wait until no FlingPort window is
    open. Qt says when the scheme or the palette changes; Windows doesn't always say when
    only the accent changes, so there it is also re-read once a minute (a registry read)."""

    def __init__(self, app, load_conf, restart, read_dark, read_accent):
        super().__init__(app)
        self._load, self._restart = load_conf, restart
        self._read_dark, self._read_accent = read_dark, read_accent
        self._dark0, self._acc0 = read_dark(), self._acc_key()
        self._pending = QTimer(self, interval=15000)
        self._pending.timeout.connect(self._try_now)
        try:
            app.styleHints().colorSchemeChanged.connect(lambda *_: QTimer.singleShot(500, self._check))
        except Exception:
            pass
        # a hidden widget gets ThemeChange / PaletteChange without a costly app-wide event filter
        self._probe = _Probe(lambda: QTimer.singleShot(500, self._check))
        import sys
        if sys.platform.startswith("linux"):
            import fling_linux
            fling_linux.on_scheme(lambda: QTimer.singleShot(500, self._check))
        if sys.platform == "win32":
            self._slow = QTimer(self, interval=60000)
            self._slow.timeout.connect(self._check)
            self._slow.start()

    def _acc_key(self):
        c = self._read_accent()
        return c.name() if c is not None and c.isValid() else None

    def _check(self):
        conf = self._load()
        follow_scheme = conf.get("theme", "auto") == "auto"
        follow_accent = conf.get("accent", "auto") == "auto"
        changed = (follow_scheme and self._read_dark() != self._dark0) or \
                  (follow_accent and self._acc_key() != self._acc0)
        if changed:
            self._try_now()

    def _try_now(self):
        if any(w.isVisible() for w in QApplication.topLevelWidgets() if w.isWindow()):
            if not self._pending.isActive():
                self._pending.start()
            return
        self._pending.stop()
        self._restart()


class _Probe(QWidget):
    def __init__(self, on_change):
        super().__init__()
        self._on = on_change

    # PaletteChange, ApplicationPaletteChange and ThemeChange (210: PyQt6 doesn't name it)
    _TYPES = {QEvent.Type.PaletteChange.value, QEvent.Type.ApplicationPaletteChange.value, 210}

    def event(self, e):
        if e.type().value in self._TYPES:
            self._on()
        return super().event(e)
