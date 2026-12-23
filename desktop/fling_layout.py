# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""The panel's layout, chosen by the person: the order of the blocks, which ones show,
tiles per row, the size of the keys and the remote's page, with presets.

fling.json:
    "layout": {"preset": "classic" | "compact" | "big" | null,
               "order":  ["tv", "modes", "volume", "apps", "keyboard", "cast"],
               "hidden": ["quick", ...],
               "tiles":  0 (as FlingPort picks) | 2..5,
               "keys":   "s" | "m" | "l",
               "pad":    null (the tabs) | "dpad" | "media"}

Only the blocks below can move or hide. The panel's header (LIVE, Help, Settings), the
connection and permission rows, warnings, the menu (Connect TV, Quit), the TV chooser,
the version and the authorship lines are not in this list at all, so no fling.json can
move or hide them: `normalize` drops every id it does not know.
"""
from __future__ import annotations

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QGuiApplication
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

import fling_iconfit as FIT

F = None          # the fling_app module (bind)

# id → (Russian, English) name in the editor; this order is the default one
BLOCKS = {
    "tv": ("На телевизоре", "On the TV"),
    "modes": ("Стрелки и режимы", "Arrows and modes"),
    "volume": ("Громкость", "Volume"),
    "apps": ("Приложения", "Apps"),
    "keyboard": ("Клавиатура", "Keyboard"),
    "cast": ("Что играет и трансляция", "Now playing and casting"),
}
# shown or hidden, never moved (they live in the footer)
FIXED = {
    "quick": ("Настройки", "Settings"),
}
MOVABLE = tuple(BLOCKS)
HIDABLE = frozenset(BLOCKS) | frozenset(FIXED)
# never in a layout: documented here, checked by the tests
LOCKED = ("header", "connect", "warnings", "menu", "chooser", "version", "credit")

TILES = (0, 2, 3, 4, 5)          # 0: FlingPort picks (3 with icons, 4 without)
KEYS = {"s": 0.85, "m": 1.0, "l": 1.25}
PANEL_W = {"s": 280, "m": 316, "l": 384}      # the panel's width goes with the keys
PADS = (None, "dpad", "media")   # None: the tabs; else only that page, no tabs
RING_BIG = 1.2                   # the ring on its own ("pad": "dpad"): this much bigger

PRESETS = {
    "classic": {"order": list(MOVABLE), "hidden": [], "tiles": 0, "keys": "m", "pad": None},
    "compact": {"order": ["cast", "tv", "modes", "volume", "apps", "keyboard"],
                "hidden": ["quick"], "tiles": 5, "keys": "s", "pad": None},
    "big": {"order": ["tv", "modes", "volume", "apps", "keyboard", "cast"],
            "hidden": [], "tiles": 3, "keys": "l", "pad": None},
    "dpad": {"order": list(MOVABLE), "hidden": ["apps", "keyboard", "cast", "quick"],
             "tiles": 0, "keys": "l", "pad": "dpad"},
    "media": {"order": ["cast", "tv", "modes", "volume", "apps", "keyboard"],
              "hidden": ["apps", "keyboard"], "tiles": 0, "keys": "l", "pad": "media"},
}
PRESET_NAMES = {"classic": ("Классический", "Classic"), "compact": ("Компактный", "Compact"),
                "big": ("Крупные кнопки", "Big buttons"), "dpad": ("Крестовина", "D-pad"),
                "media": ("Медиа", "Media")}
PAD_NAMES = ("Вкладки", "Крестовина", "Медиа")
DEFAULT = "classic"


def preset(pid: str) -> dict:
    p = PRESETS.get(pid) or PRESETS[DEFAULT]
    return {"preset": pid if pid in PRESETS else DEFAULT, "order": list(p["order"]),
            "hidden": list(p["hidden"]), "tiles": p["tiles"], "keys": p["keys"], "pad": p["pad"]}


def normalize(raw) -> dict:
    """Whatever fling.json holds → a layout the panel can show. Unknown ids, duplicates and
    wrong types are dropped; blocks it does not mention come back at their default place."""
    out = preset(DEFAULT)
    if not isinstance(raw, dict):
        return out
    order = []
    for b in raw.get("order") if isinstance(raw.get("order"), list) else []:
        if isinstance(b, str) and b in BLOCKS and b not in order:
            order.append(b)
    for i, b in enumerate(MOVABLE):            # a block it lacks: after its default neighbour
        if b not in order:
            prev = [order.index(x) for x in MOVABLE[:i] if x in order]
            order.insert(max(prev) + 1 if prev else 0, b)
    out["order"] = order
    hidden = raw.get("hidden") if isinstance(raw.get("hidden"), list) else []
    out["hidden"] = [b for b in dict.fromkeys(h for h in hidden if isinstance(h, str)) if b in HIDABLE]
    t = raw.get("tiles")
    out["tiles"] = t if isinstance(t, int) and not isinstance(t, bool) and t in TILES else 0
    k = raw.get("keys")
    out["keys"] = k if isinstance(k, str) and k in KEYS else "m"
    d = raw.get("pad")
    out["pad"] = d if isinstance(d, str) and d in PADS else None
    p = raw.get("preset")
    out["preset"] = p if isinstance(p, str) and p in PRESETS and same(out, preset(p)) else None
    return out


def same(a: dict, b: dict) -> bool:
    return all(a.get(k) == b.get(k) for k in ("order", "tiles", "keys", "pad")) and \
        set(a.get("hidden", ())) == set(b.get("hidden", ()))


def load(conf: dict) -> dict:
    return normalize(conf.get("layout"))


def store(conf: dict, lay: dict) -> None:
    """Into the settings dict (the caller saves fling.json)."""
    lay = normalize(lay)
    if same(lay, preset(DEFAULT)):
        conf.pop("layout", None)                # the default: nothing to keep
    else:
        conf["layout"] = lay


def move(lay: dict, block: str, step: int) -> dict:
    order = list(lay["order"])
    if block in order:
        i = order.index(block)
        j = max(0, min(len(order) - 1, i + step))
        order.insert(j, order.pop(i))
    return normalize({**lay, "order": order, "preset": None})


def arrange(lay: dict, shown: list) -> dict:
    """These blocks in this order; one that isn't among them (hidden, or beside the remote) keeps
    its place, for when it is back."""
    rest = iter(shown)
    order = [next(rest) if b in shown else b for b in lay["order"]]
    return normalize({**lay, "order": order, "preset": None})


def toggle(lay: dict, block: str) -> dict:
    hidden = list(lay["hidden"])
    if block in hidden:
        hidden.remove(block)
    elif block in HIDABLE:
        hidden.append(block)
    return normalize({**lay, "hidden": hidden, "preset": None})


def key_scale(lay: dict) -> float:
    return KEYS.get(lay.get("keys"), 1.0)


def panel_width(lay: dict) -> int:
    """The panel is as wide as its keys need: it used to be 340 at every key size."""
    return PANEL_W[lay.get("keys") if lay.get("keys") in PANEL_W else "m"]


def ring_scale(lay: dict) -> float:
    return key_scale(lay) * (RING_BIG if lay.get("pad") == "dpad" else 1.0)


# the keys' look: fling.json "keys_style", "keys_shape" (the first value is the default)
STYLES = {"tonal": ("Тональные", "Tonal"), "filled": ("Залитые", "Filled"),
          "outline": ("Контур", "Outline"), "ghost": ("Без фона", "No fill"),
          "soft": ("Объёмные", "Raised"), "glass": ("Стекло", "Glass"),
          "contrast": ("Контрастные", "High contrast")}
SHAPES = {"round": ("Круг", "Round"), "squircle": ("Скруглённые", "Rounded"),
          "square": ("Квадрат", "Square")}


def look(conf) -> dict:
    """{"keys_style", "keys_shape"} from fling.json; unknown values → the default."""
    conf = conf if isinstance(conf, dict) else {}
    out = {}
    for k, names in (("keys_style", STYLES), ("keys_shape", SHAPES)):
        v = conf.get(k)
        out[k] = v if isinstance(v, str) and v in names else next(iter(names))
    return out


def store_look(conf: dict, lk: dict) -> None:
    for k, v in look(lk).items():
        if v == next(iter(STYLES if k == "keys_style" else SHAPES)):
            conf.pop(k, None)
        else:
            conf[k] = v


PHRASES = [(ru, en) for ru, en in (*BLOCKS.values(), *FIXED.values(), *PRESET_NAMES.values(),
                                    *STYLES.values(), *SHAPES.values())] + [
    ("Тема и язык", "Theme and language"),
    ("Кнопки", "Buttons"), ("Форма", "Shape"),
    ("Вид панели", "Panel layout"), ("Шаблон", "Template"), ("Блоки", "Blocks"),
    ("Плиток в ряд", "Tiles per row"), ("Размер кнопок", "Button size"), ("Авто", "Auto"),
    ("Пульт", "Remote"), ("Вкладки", "Tabs"),
    ("Порядок плиток — правый щелчок по плитке в панели.", "Tile order: right-click a tile in the panel."),
    ("Шаг назад", "Undo"), ("Вернуть как было", "Revert"), ("По умолчанию", "Default"),
    ("Выше", "Up"), ("Ниже", "Down"), ("Показать", "Show"), ("Скрыть", "Hide"),
]


def bind(mod) -> None:
    global F
    if F is not None:
        return
    F = mod
    import fling_panelboard as BOARD
    import fling_tiles
    BOARD.F = fling_tiles.F = mod
    mod.EN_PHRASES.extend(PHRASES + BOARD.PHRASES)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


def name(block: str) -> str:
    """A block's name in the interface's language (through the app's tr(): Russian is the key)."""
    ru, _en = BLOCKS.get(block) or FIXED.get(block) or (block, block)
    return F.tr(ru) if F is not None else ru


def _icon(kind: str, size: int, color: QColor, _fit=True) -> QIcon:
    """eye · eye_off · up · down, drawn (crisp at any scale)."""
    scr = QGuiApplication.primaryScreen()
    dpr = (scr.devicePixelRatio() if scr else 1.0) * 2
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if _fit:                                 # optically bigger in the same box (fling_iconfit)
        k = FIT.grow_icon(("layout", kind), lambda n: _icon(kind, n, QColor("black"), _fit=False))
        FIT.scale_about(p, QRectF(0, 0, size, size), k)
    pen = QPen(color, max(1.2, size / 10))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    s = size
    if kind in ("eye", "eye_off"):
        path = QPainterPath(QPointF(s * .1, s * .5))
        path.quadTo(s * .5, s * .1, s * .9, s * .5)
        path.quadTo(s * .5, s * .9, s * .1, s * .5)
        p.drawPath(path)
        p.drawEllipse(QPointF(s * .5, s * .5), s * .12, s * .12)
        if kind == "eye_off":
            p.drawLine(QPointF(s * .18, s * .82), QPointF(s * .82, s * .18))
    elif kind == "up":
        p.drawPolyline([QPointF(s * .28, s * .62), QPointF(s * .5, s * .38), QPointF(s * .72, s * .62)])
    elif kind == "down":
        p.drawPolyline([QPointF(s * .28, s * .38), QPointF(s * .5, s * .62), QPointF(s * .72, s * .38)])
    p.end()
    return QIcon(pm)


def _keys_look(style=None, shape=None):
    """A drawing with this key style / shape instead of the one in use."""
    def deco(draw):
        def go(p, r):
            T = F.T
            keep = T.key_style, T.key_shape
            T.key_style, T.key_shape = style or keep[0], shape or keep[1]
            try:
                draw(p, r)
            finally:
                T.key_style, T.key_shape = keep
        return go
    return deco


def _two_keys(p, r, size=26.0):
    """A plain key and OK, side by side."""
    for i, acc in enumerate((False, True)):
        k = QRectF(r.center().x() - size - 2 + i * (size + 4), r.center().y() - size / 2, size, size)
        bg, fg, _, _, _, line = F.key_colors(acc)
        F.paint_body(p, k, bg, line, F.key_line(acc))
        p.setPen(fg)
        p.setFont(F.font(size * 0.36, QFont.Weight.DemiBold))
        p.drawText(k, Qt.AlignmentFlag.AlignCenter, "OK" if acc else "A")


class LayoutPage(QWidget):
    """Settings → Panel layout: the panel in small to arrange with the mouse (fling_panelboard), the
    templates and the keys' look as pictures. Each change is saved and shown on the panel at once;
    «Шаг назад» steps back one change, «Вернуть как было» restores the layout the page was
    opened with, «По умолчанию» the default."""

    def __init__(self, state, panel, heading, section, note):
        super().__init__()
        import fling_panelboard as BOARD
        import fling_tiles as TL
        self.state, self.panel = state, panel
        self.lay = load(state.conf)
        self.start, self.start_look = dict(self.lay), look(state.conf)
        self.history: list[tuple] = []           # (the layout, the keys' look) before each change
        root = QVBoxLayout(self); root.setContentsMargins(*F.PAGE_MARGINS); root.setSpacing(F.PAGE_SPACING)
        root.addWidget(heading("Вид панели"))
        self.mini_note = note(BOARD.MINI_NOTE)
        root.addWidget(self.mini_note)

        root.addWidget(section("Шаблон"))
        self.presets = TL.Picker([(PRESET_NAMES[pid][0], lambda p, r, pid=pid: BOARD.thumb(p, preset(pid), r)) for pid in PRESETS],
                                 -1, lambda i: self._set(preset(list(PRESETS)[i])), cols=5, pic=(80, 122))
        root.addWidget(self.presets)

        acts = F.SMALL.Flow(8)          # above what they undo: in sight while the panel is arranged
        self.b_undo = self._button("Шаг назад", self.undo)
        self.b_revert = self._button("Вернуть как было", self.revert)
        self.b_default = self._button("По умолчанию", self.default)
        for b in (self.b_undo, self.b_revert, self.b_default):
            acts.addWidget(b)
        root.addLayout(acts)

        body = QHBoxLayout(); body.setSpacing(22)
        left = QVBoxLayout(); left.setSpacing(8)
        left.addWidget(section("Блоки"))
        left.addWidget(note(BOARD.HINT))
        self.board = BOARD.Board(self.lay, lambda ids: self._set(arrange(self.lay, ids)),
                                 lambda b: self._set(toggle(self.lay, b)))
        left.addWidget(self.board)
        left.addWidget(note("Порядок плиток — правый щелчок по плитке в панели."))
        left.addStretch(1)
        body.addLayout(left, 1)

        right = QVBoxLayout(); right.setSpacing(8)
        pick = lambda title, w: (right.addWidget(section(title)), right.addWidget(w), w.setAccessibleName(F.tr(title)))
        edit = lambda key, values: lambda i: self._set({**self.lay, key: values[i], "preset": None})

        def key_of(size):
            return lambda p, r: BOARD.key(p, r, 32 * KEYS[size])

        def page_of(pad):                                # the page alone, without the blocks around it
            return lambda p, r: BOARD.only(p, {**preset(DEFAULT), "pad": pad}, "modes", r)

        def tiles_of(n):
            return lambda p, r: BOARD.tiles(p, r, n)
        self.keys = TL.Picker([(k.upper(), key_of(k)) for k in "sml"], 1, edit("keys", "sml"), cols=3)
        pick("Размер кнопок", self.keys)
        lk = look(state.conf)
        self.style = TL.Picker([(ru, _keys_look(style=st)(_two_keys)) for st, (ru, _) in STYLES.items()],
                               list(STYLES).index(lk["keys_style"]),
                               lambda i: self._look({**look(state.conf), "keys_style": list(STYLES)[i]}), cols=4, pic=(58, 34))
        pick("Кнопки", self.style)
        self.shape = TL.Picker([(ru, _keys_look(shape=sh)(_two_keys)) for sh, (ru, _) in SHAPES.items()],
                               list(SHAPES).index(lk["keys_shape"]),
                               lambda i: self._look({**look(state.conf), "keys_shape": list(SHAPES)[i]}), cols=3, pic=(64, 34))
        pick("Форма", self.shape)
        self.pad = TL.Picker([(t, page_of(d)) for t, d in zip(PAD_NAMES, PADS)], 0, edit("pad", PADS), cols=3, pic=(74, 58))
        pick("Пульт", self.pad)
        self.tiles = TL.Picker([("Авто" if n == 0 else str(n), tiles_of(n)) for n in TILES], 0, edit("tiles", TILES),
                               cols=5, pic=(40, 26))
        pick("Плиток в ряд", self.tiles)

        right.addStretch(1)
        body.addLayout(right, 1)
        root.addLayout(body, 1)
        self._paint()

    def showEvent(self, e):
        super().showEvent(e)
        win = self.window()
        if not getattr(self, "_watching", False):
            win.installEventFilter(self)
            self._watching = True
            self._fresh = True
        lay = load(self.state.conf)
        if self._fresh:                     # the Settings window was opened anew
            self._fresh = False
            self.start, self.start_look, self.history = dict(lay), look(self.state.conf), []
        elif not same(lay, self.lay):       # changed elsewhere (the tiles' menu)
            self._remember()
        self.lay = self._named(lay)
        self._paint()

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Type.Hide and obj is self.window():
            self._fresh = True
        return False

    def _button(self, text, fn):
        b = QPushButton(F.tr(text))
        b.setFont(F.font(12))
        b.setFixedHeight(F.BTN_H)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(F.secondary_css())
        b.clicked.connect(fn)
        return b

    @staticmethod
    def _named(lay):
        lay = normalize(lay)
        if lay.get("preset") is None:
            for pid in PRESETS:
                if same(lay, preset(pid)):
                    lay["preset"] = pid
        return lay

    def _set(self, lay, record=True):
        lay = self._named(lay)
        if same(lay, self.lay) and lay.get("preset") == self.lay.get("preset"):
            return
        if record:
            self._remember()
        self.lay = lay
        c = self.state.conf
        store(c, lay)
        F.save_conf(c)
        if self.panel is not None:
            self.panel.apply_layout(lay)
        self._paint()

    def _look(self, lk: dict, record=True):
        """The keys' look, {"keys_style", "keys_shape"}: saved and drawn everywhere at once."""
        c = self.state.conf
        lk = look(lk)
        if lk == look(c):
            return
        if record:
            self._remember()
        store_look(c, lk)
        F.save_conf(c)
        F.T.key_style, F.T.key_shape = lk["keys_style"], lk["keys_shape"]
        for w in QApplication.allWidgets():
            if isinstance(w, (F.KeyButton, F.DPadRing, F.KeyPill)):
                w.update()
        for w in self.findChildren(QWidget):     # every picture here is drawn with the keys' look
            w.update()
        self._paint()

    def _remember(self):
        self.history.append((self.lay, look(self.state.conf)))

    def _both(self, lay, lk):
        self._set(lay, record=False)
        self._look(lk, record=False)

    def default(self):
        self._remember()
        self._both(preset(DEFAULT), {})
        self._paint()

    def undo(self):
        if self.history:
            self._both(*self.history.pop())
            self._paint()

    def revert(self):
        self._remember()
        self._both(self.start, self.start_look)
        self._paint()

    def _paint(self):
        lay = self.lay
        self.mini_note.setVisible(bool(self.state.conf.get("compact")) and not self.state.conf.get("studio"))
        # casting and the Settings row stand in the second window or in a column of Studio
        beside = getattr(self.panel, "_side", "off") != "off"
        self.board.show_layout(lay, ("cast", *FIXED) if beside else ())
        self.presets._select(list(PRESETS).index(lay["preset"]) if lay.get("preset") in PRESETS else -1)
        self.tiles._select(TILES.index(lay["tiles"]))
        self.keys._select("sml".index(lay["keys"]))
        self.pad._select(PADS.index(lay["pad"]))
        lk = look(self.state.conf)
        self.style._select(list(STYLES).index(lk["keys_style"]))
        self.shape._select(list(SHAPES).index(lk["keys_shape"]))
        self.b_undo.setEnabled(bool(self.history))
        self.b_revert.setEnabled(not same(lay, self.start) or lk != self.start_look)
        self.b_default.setEnabled(not same(lay, preset(DEFAULT)) or lk != look({}))
