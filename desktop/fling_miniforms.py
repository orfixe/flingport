# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""FlingPort's own forms for the settings of two bundled mini apps, and the notice of a third.

  * "Favourites for the TV": a list of links (name, address, colour);
  * "Quick keys": a list of buttons, each with its steps;
  * "Break": the page cannot speak while the panel is closed, so FlingPort says that it is over.

The list in a form is the card itself: its tiles, dragged into order, a minus on the chosen one, and
the fields of that tile below. The forms write the same `config` the modules have always read (their first lines describe it), keep
every field they do not know, and lead to the JSON editor for the rest. fling_widgetui opens them."""
from __future__ import annotations

import copy
import json
import re
import time

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, QUrl
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import QButtonGroup, QHBoxLayout, QLineEdit, QMenu, QToolButton, QVBoxLayout, QWidget

import fling_minicards as MC
import fling_remote as R
import fling_settings as S
import fling_widgets as W
import fling_widgetui as U

FAVORITES, KEYS, BREAK = "MMM-FlingPortFavorites", "MMM-FlingPortKeys", "MMM-FlingPortBreak"

PHRASES = [
    ("Ссылки, которые открываются на ТВ одним нажатием. До 12.", "Links that open on the TV with one press. Up to 12."),
    ("Добавить ссылку", "Add a link"), ("Ссылка", "Link"), ("Цвет", "Colour"),
    ("Ссылка должна начинаться с https://.", "The link must start with https://."),
    ("Каждая кнопка выполняет свои шаги по порядку. До 8 кнопок.", "Each button runs its steps in order. Up to 8 buttons."),
    ("Добавить кнопку", "Add a button"), ("Новая кнопка", "New button"), ("Значок", "Icon"), ("Шаги", "Steps"),
    ("Открыть ссылку…", "Open a link…"), ("Тише и обратно…", "Quieter and back…"), ("Тише и обратно: ", "Quieter and back: "),
    ("Перерыв окончен.", "The break is over."),
]


def form_for(name: str):
    """The form of this mini app's settings, or None: the JSON editor."""
    return {W.key_of(FAVORITES): FavoritesDialog, W.key_of(KEYS): KeysDialog}.get(W.key_of(name))


# ---------------------------------------------------------------- the card's tiles, and what is in the chosen one

class ItemsDialog(U._Dialog):
    MORE = 2                                          # done(): the person asked for the full settings
    FIELD, MOST, HINT, ADD = "", 0, "", ""
    HIGH = 48                                         # px: a tile

    def __init__(self, library: W.Library, record: dict, parent=None):
        super().__init__(parent, U.title_of(record["module"]), "Сохранить")
        F = U.F
        self.library, self.record = library, record
        got = record["config"].get(self.FIELD)
        if not isinstance(got, list):                 # never set up: what the card shows now
            got = W.find_defaults(library.source(record["module"])).get(self.FIELD)
        self.items = [copy.deepcopy(i) for i in got if isinstance(i, dict)] if isinstance(got, list) else []
        self._was = copy.deepcopy(self.items)
        self._filling = False
        self.body.addWidget(S.note(self.HINT, 11.5))
        self.list = MC.TileList(lambda p, r, i, on: self.draw_tile(p, r, self.items[i], on), 3, self.HIGH, ground=True)
        self.list.setAccessibleName(U.title_of(record["module"]))
        self.list.moved.connect(self._move_to)
        self.list.removed.connect(self._remove_at)
        self.body.addWidget(self.list)
        self.add_, self.up, self.down, self.rm = self._tools(self.ADD, self._add, self.list, self._move, self._remove)
        self.editor = QWidget()
        self.form = QVBoxLayout(self.editor); self.form.setContentsMargins(0, 2, 0, 0); self.form.setSpacing(6)
        self.body.addWidget(self.editor)
        self.build()
        self.error = F.label("", 11.5, F.T.red, wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.row.insertWidget(0, S.button("Другие настройки…", lambda: self.done(self.MORE)))
        self.list.currentRowChanged.connect(self._chosen)
        self.body.addStretch(1)
        self.fill(0)

    # --- what a form has of its own
    def twin(self, i: int) -> int | None:
        """The tile before this one that is the same thing."""

    def build(self) -> None:
        """The fields of one item, into self.form."""

    def show_item(self, item: dict) -> None:
        """`item` into the fields."""

    def text_of(self, item: dict) -> str:
        """Its name in the list."""
        return ""

    def draw_tile(self, p, r, item: dict, chosen: bool) -> None:
        """The item as its card shows it."""

    def cols(self) -> int:
        return 3

    def new_item(self) -> dict:
        return {}

    def blank(self, item: dict) -> bool:
        """Added and left empty: not saved, not an error."""
        return False

    def wrong(self, item: dict) -> str:
        """Why it can't be saved, or ""."""
        return ""

    def saved(self, item: dict) -> dict:
        return item

    # --- parts
    def _tools(self, add_text, add, lst, move, remove):
        F = U.F
        row = QHBoxLayout(); row.setSpacing(4)
        plus = S.button(add_text, lambda: add())
        row.addWidget(plus); row.addStretch(1)
        out = [plus]
        for kind, tip, fn in (("up", "Выше", lambda: move(-1)), ("down", "Ниже", lambda: move(1)),
                              ("close", "Удалить", remove)):
            icon = kind if kind == "close" else F.LY._icon(kind, F.ICON_PX, F.T.fg_a(0.75))
            b = F.IconBtn(icon, tip, lambda _=False, fn=fn: fn(), focus=True)
            b.setAccessibleName(F.tr(tip))
            row.addWidget(b)
            out.append(b)
        self.body.addLayout(row) if lst is self.list else self.form.addLayout(row)
        return out

    def field(self, title, most) -> QLineEdit:
        F = U.F
        lab = F.label(title, 12, F.T.fg, QFont.Weight.DemiBold)
        e = QLineEdit(); e.setFont(F.font(12)); e.setFixedHeight(30); e.setMaxLength(most)
        e.setStyleSheet(F.field_css()); e.setAccessibleName(F.tr(title))
        lab.setBuddy(e)
        self.form.addWidget(lab); self.form.addWidget(e)
        return e

    # --- the list
    def current(self) -> dict | None:
        i = self.list.currentRow()
        return self.items[i] if 0 <= i < len(self.items) else None

    def fill(self, row: int) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        for i in self.items:
            self.list.addItem(self.text_of(i))
        self.list.blockSignals(False)
        self.list.set_cols(self.cols())
        self.list.setCurrentRow(min(row, len(self.items) - 1))
        self._chosen()

    def _chosen(self, *_) -> None:
        item, i = self.current(), self.list.currentRow()
        self.editor.setEnabled(item is not None)
        self._filling = True
        self.show_item(item or {})
        self._filling = False
        self.add_.setEnabled(len(self.items) < self.MOST)
        self.up.setEnabled(i > 0)
        self.down.setEnabled(0 <= i < len(self.items) - 1)
        self.rm.setEnabled(item is not None)
        self.error.hide()

    def changed(self) -> None:
        """The fields have changed the item: its line in the list follows."""
        item = self.current()
        if item is not None:
            self.list.currentItem().setText(self.text_of(item))
            self.list.viewport().update()             # a colour or a picture is no text
        self.error.hide()

    def _add(self) -> None:
        if len(self.items) < self.MOST:
            self.items.append(self.new_item())
            self.fill(len(self.items) - 1)
            self.first.setFocus()
            self.grow()

    def _move(self, d: int) -> None:
        self._move_to(self.list.currentRow(), self.list.currentRow() + d)

    def _move_to(self, i: int, to: int) -> None:
        if 0 <= i < len(self.items) and 0 <= to < len(self.items):
            self.items.insert(to, self.items.pop(i))
            self.fill(to)

    def _remove(self) -> None:
        self._remove_at(self.list.currentRow())

    def _remove_at(self, i: int) -> None:
        if 0 <= i < len(self.items):
            del self.items[i]
            self.fill(i)

    def accept(self) -> None:
        for i, item in enumerate(self.items):
            why = "" if self.blank(item) else self.wrong(item)
            if why:
                self.list.setCurrentRow(i)
                self.error.setText(why)
                self.error.show()
                self.grow()
                return
            first = self.twin(i)
            if first is not None:                     # the one that is there already is shown instead
                name = self.text_of(self.items[first])
                del self.items[i]
                self.fill(first)
                self.error.setText(U.F.tr("Уже есть: {n}").replace("{n}", name))
                self.error.show()
                self.grow()
                return
        new = [self.saved(i) for i in self.items if not self.blank(i)]
        if new != self._was:                          # untouched: the module's own defaults stay its own
            self.library.update(self.record["module"], config={**self.record["config"], self.FIELD: new})
        super().accept()


def choice_button(icon: QIcon, name: str) -> QToolButton:
    """One of a few pictures to choose from."""
    F, c = U.F, U.F.Theme.css
    b = QToolButton()
    b.setCheckable(True); b.setFixedSize(32, 32); b.setIcon(icon); b.setIconSize(QSize(18, 18))
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setToolTip(name); b.setAccessibleName(name)
    b.setStyleSheet(f"QToolButton{{border:2px solid transparent;border-radius:8px;background:{c(F.T.fg_a(0.06))}}}"
                    f"QToolButton:hover{{background:{c(F.T.fg_a(0.12))}}}"
                    f"QToolButton:checked{{border-color:{c(F.T.accent)}}}")
    return b


def picture(draw, size: int = 18) -> QIcon:
    pm = QPixmap(size * 3, size * 3)
    pm.setDevicePixelRatio(3)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    draw(p, QRectF(0, 0, size, size))
    p.end()
    return QIcon(pm)


# ---------------------------------------------------------------- Favourites for the TV

def clean_link(text: str) -> str:
    """What the person typed → a link the card may open (https), or ""."""
    text = (text or "").strip()
    if text and "://" not in text:
        text = "https://" + text
    url = bytes(QUrl(text).toEncoded()).decode("ascii", "replace")          # /wiki/Кино → /wiki/%D0%9A…
    return url if W.web_link(url) else ""


def link_key(url: str):
    """Equal for two links that open one place: "www." and the last "/" make no other. A link into an app
    (a video, a profile) is compared whole, its parameters too."""
    u = QUrl(clean_link(url))
    if not u.isValid() or not u.host():
        return None
    port = f":{u.port()}" if u.port() not in (-1, 443) else ""
    return (u.host().lower().removeprefix("www.") + port, u.path(QUrl.ComponentFormattingOption.FullyEncoded).removesuffix("/"),
            u.query(QUrl.ComponentFormattingOption.FullyEncoded), u.fragment(QUrl.ComponentFormattingOption.FullyEncoded))


class FavoritesDialog(ItemsDialog):
    FIELD, MOST = "items", 12                          # MMM-FlingPortFavorites shows the first twelve
    HINT, ADD = "Ссылки, которые открываются на ТВ одним нажатием. До 12.", "Добавить ссылку"
    COLOURS = ("#c4302b", "#831010", "#c25e00", "#1e7a3c", "#1a66c8", "#6a3ab2", "#45474d")

    def build(self):
        F = U.F
        self.items = [x for i, x in enumerate(self.items) if self.twin(i) is None]      # doubles an older FlingPort kept
        self.link = self.first = self.field("Ссылка", 2048)
        self.link.setPlaceholderText("https://")
        self.name = self.field("Название", 60)
        self.form.addWidget(F.label("Цвет", 12, F.T.fg, QFont.Weight.DemiBold))
        row = F.SMALL.Flow(6)
        self.group = QButtonGroup(self)
        self.colours: dict[str, QToolButton] = {}
        own = [str(i.get("color")).lower() for i in self.items if re.fullmatch(r"#[0-9a-fA-F]{6}", str(i.get("color")))]
        for c in dict.fromkeys(("", *self.COLOURS, *own)):
            b = choice_button(self._swatch(c), c or F.tr("Цвет темы"))
            b.clicked.connect(lambda _=False, c=c: self._colour(c))
            self.group.addButton(b)
            self.colours[c] = b
            row.addWidget(b)
        dots = QWidget(); dots.setLayout(row)
        self.form.addWidget(dots)
        self.link.textEdited.connect(lambda t: self._set("url", t.strip()))
        self.name.textEdited.connect(lambda t: self._set("name", t))

    def draw_tile(self, p, r, item, chosen):
        MC.link_tile(p, r, self.text_of(item), str(item.get("color") or ""), chosen)

    @staticmethod
    def _swatch(c: str) -> QIcon:
        def draw(p, r):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c) if c else U.F.T.acc_a(0.35))
            p.drawEllipse(r.adjusted(1, 1, -1, -1))
        return picture(draw)

    def _set(self, key, value):
        item = self.current()
        if item is not None and not self._filling:
            item[key] = value
            self.changed()

    def _colour(self, c):
        item = self.current()
        if item is not None:
            item.pop("color", None)
            if c:
                item["color"] = c
            self.changed()

    def show_item(self, item):
        self.link.setText(str(item.get("url") or ""))
        self.link.setCursorPosition(0)
        self.name.setText(str(item.get("name") or ""))
        self.colours.get(str(item.get("color") or "").lower(), self.colours[""]).setChecked(True)

    def text_of(self, item):
        url = str(item.get("url") or "")
        return str(item.get("name") or "").strip() or QUrl(clean_link(url)).host().removeprefix("www.") or url or "https://"

    def blank(self, item):
        return not str(item.get("url") or "").strip() and not str(item.get("name") or "").strip()

    def wrong(self, item):
        return "" if clean_link(str(item.get("url") or "")) else "Ссылка должна начинаться с https://."

    def twin(self, i):
        k = link_key(str(self.items[i].get("url") or ""))
        return next((j for j in range(i) if k and link_key(str(self.items[j].get("url") or "")) == k), None)

    def saved(self, item):
        out = {**item, "url": clean_link(str(item["url"]))}
        out["name"] = str(item.get("name") or "").strip() or self.text_of(item)
        return out


# ---------------------------------------------------------------- Quick keys

def key_code(name) -> str | None:
    """A key as a config may spell it ("HOME", "keycode_home") → fling_remote's name."""
    return W.KEYS.get(name.upper().removeprefix("KEYCODE_")) if isinstance(name, str) else None


def step_icon(st: dict) -> str:
    """What a step does, as a picture."""
    if st.get("key"):
        return {"home": "home", "back": "back", "play_pause": "playpause", "mute": "spk_slash", "vol_up": "spk_plus",
                "vol_down": "spk_minus", "power": "power", "sleep": "moon"}.get(key_code(st["key"]) or "", "remote")
    return "link" if st.get("launch") else "spk_wave" if "volume" in st else "spk_minus" if "quiet" in st else "dot"


def step_text(st: dict) -> str:
    tr = U.F.tr
    if st.get("key"):
        k = key_code(st["key"])
        return tr("Кнопка: ") + (tr(dict(R.SCENE_KEYS)[k]) if k in dict(R.SCENE_KEYS) else str(st["key"]))
    if st.get("launch"):
        return tr("Открыть: ") + str(st["launch"])
    for key, text in (("volume", "Громкость ТВ: "), ("quiet", "Тише и обратно: ")):
        if type(st.get(key)) in (int, float):
            return tr(text) + f"{st[key]:g}%"
    if type(st.get("wait")) in (int, float):
        return tr("Подождать, секунд:") + f" {st['wait'] / 1000:g}"
    return json.dumps(st, ensure_ascii=False)


class KeysDialog(ItemsDialog):
    FIELD, MOST = "keys", 8                            # MMM-FlingPortKeys shows the first eight
    HINT, ADD = "Каждая кнопка выполняет свои шаги по порядку. До 8 кнопок.", "Добавить кнопку"
    HIGH = 70
    STEPS = 20                                         # and runs the first twenty steps
    ICONS = ("dot", "film", "play", "home", "moon")    # its `icons`

    def build(self):
        F = U.F
        # names in capitals are the module's own words ("HOME"): shown and kept as the card shows them
        self.words = MC.own_words(self.record["module"], F.LANG)
        self.name = self.first = self.field("Название", 40)
        self.name.textEdited.connect(self._name)
        self.form.addWidget(F.label("Значок", 12, F.T.fg, QFont.Weight.DemiBold))
        top = QHBoxLayout(); top.setSpacing(6)
        self.group = QButtonGroup(self)
        self.icons: dict[str, QToolButton] = {}
        named = {"film": "MOVIE", "play": "PLAY", "home": "HOME", "moon": "QUIET"}
        for name in self.ICONS:
            b = choice_button(self._icon(name), self.words.get(named.get(name, ""), "") or F.tr("Значок"))
            b.clicked.connect(lambda _=False, n=name: self._set_icon(n))
            self.group.addButton(b); self.icons[name] = b
            top.addWidget(b)
        top.addStretch(1)
        self.form.addLayout(top)
        self.form.addWidget(F.label("Шаги", 12, F.T.fg, QFont.Weight.DemiBold))
        self.steps = MC.TileList(self._draw_step, 1, 36)
        self.steps.setAccessibleName(F.tr("Шаги"))
        self.steps.moved.connect(self._step_to)
        self.steps.removed.connect(self._step_off)
        self.form.addWidget(self.steps)
        self.add_step, self.step_up, self.step_down, self.step_rm = self._tools(
            "Добавить шаг", lambda: None, self.steps, self._move_step, self._remove_step)
        self.menu = QMenu(self.add_step)
        self._fill_menu(self.menu)
        self.add_step.setMenu(self.menu)
        self.steps.currentRowChanged.connect(self._step_buttons)

    @staticmethod
    def _icon(name: str) -> QIcon:
        F = U.F
        if name == "home":
            return F.glyph("home", 18, F.T.fg_a(0.85))
        if name == "moon":
            return S.icon("moon", 18, F.T.fg_a(0.85))

        def draw(p, r):
            c = F.T.fg_a(0.85)
            if name == "dot":
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(c)
                p.drawEllipse(r.center(), 3.4, 3.4)
                return
            p.setPen(QPen(c, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            if name == "film":
                p.drawRoundedRect(QRectF(2, 3.5, 14, 11), 2.5, 2.5)
                p.drawPolygon(QPolygonF([QPointF(7.5, 6.8), QPointF(11, 9), QPointF(7.5, 11.2)]))
                return
            p.drawPolygon(QPolygonF([QPointF(2.5, 4), QPointF(9.5, 9), QPointF(2.5, 14)]))
            p.drawLine(QPointF(12.5, 4), QPointF(12.5, 14)); p.drawLine(QPointF(15.5, 4), QPointF(15.5, 14))
        return picture(draw)

    # --- a button
    def shown(self, name) -> str:
        name = str(name or "")
        return self.words.get(name, name) if re.fullmatch(r"[A-Z]+", name) else name

    def _name(self, text):
        item = self.current()
        if item is None or self._filling:
            return
        text = text.strip()
        if text != self.shown(item.get("name")):       # retyped as it was: the module's word stays one
            item["name"] = text
        self.changed()

    def _set_icon(self, name):
        item = self.current()
        if item is not None:
            item["icon"] = name
            self.changed()

    def draw_tile(self, p, r, item, chosen):
        icon = item.get("icon")
        MC.key_tile(p, r, self.text_of(item), icon if isinstance(icon, str) else "", chosen)

    def cols(self):
        return MC.KEY_COLS

    def _draw_step(self, p, r, i, chosen):
        F = U.F
        steps = self._steps(self.current() or {})
        if i >= len(steps):
            return
        MC.tile(p, r, chosen)
        x = -1 if self.isRightToLeft() else 1
        at = lambda left, w: QRectF(r.left() + left, r.top(), w, r.height()) if x > 0 else \
            QRectF(r.right() - left - w, r.top(), w, r.height())
        MC.number(p, at(6, 20), str(i + 1), 11, F.T.fg_a(0.55))
        c = at(30, 18)
        MC.icon(p, step_icon(steps[i]), QRectF(c.x(), c.center().y() - 9, 18, 18), F.T.on_tonal)
        MC.lines(p, at(56, r.width() - 56 - 26).adjusted(0, 1, 0, -1), step_text(steps[i]), 11.5, F.T.on_tonal, center=False)

    def new_item(self):
        return {"name": "", "icon": "dot", "steps": []}

    def text_of(self, item):
        steps = self._steps(item)
        return self.shown(item.get("name")) or (step_text(steps[0]) if steps else U.F.tr("Новая кнопка"))

    @staticmethod
    def _steps(item) -> list:
        """The item's own list of steps, made when there is none."""
        got = item.get("steps")
        if not isinstance(got, list):
            got = item["steps"] = []
        got[:] = [s for s in got if isinstance(s, dict)]
        return got

    def show_item(self, item):
        self.name.setText(self.shown(item.get("name")))
        self.icons.get(item.get("icon"), self.icons["dot"]).setChecked(True)
        self._fill_steps(0)

    def blank(self, item):
        return not self._steps(item) and not str(item.get("name") or "").strip()

    def wrong(self, item):
        return "" if self._steps(item) else "Добавьте хотя бы один шаг."

    def saved(self, item):
        if str(item.get("name") or "").strip():
            return item
        quiet = "quiet" in self._steps(item)[0]        # the card turns this word into "As before" and back
        return {**item, "name": "QUIET" if quiet else self.text_of(item)}

    # --- its steps
    def _fill_steps(self, row):
        item = self.current()
        steps = self._steps(item) if item else []
        self.steps.clear()
        for i, st in enumerate(steps, 1):
            self.steps.addItem(f"{i}.  {step_text(st)}")
        self.steps.setCurrentRow(min(row, len(steps) - 1))
        self._step_buttons()
        self.grow()

    def _step_buttons(self, *_):
        i, n = self.steps.currentRow(), self.steps.count()
        self.add_step.setEnabled(n < self.STEPS)
        self.step_up.setEnabled(i > 0)
        self.step_down.setEnabled(0 <= i < n - 1)
        self.step_rm.setEnabled(i >= 0)

    def _step(self, st: dict):
        item = self.current()
        if item is not None:
            steps = self._steps(item)
            steps.append(st)
            self._fill_steps(len(steps) - 1)
            self.changed()

    def _move_step(self, d):
        self._step_to(self.steps.currentRow(), self.steps.currentRow() + d)

    def _step_to(self, i, to):
        steps = self._steps(self.current() or {})
        if 0 <= i < len(steps) and 0 <= to < len(steps):
            steps.insert(to, steps.pop(i))
            self._fill_steps(to)
            self.changed()

    def _remove_step(self):
        self._step_off(self.steps.currentRow())

    def _step_off(self, i):
        steps = self._steps(self.current() or {})
        if 0 <= i < len(steps):
            del steps[i]
            self._fill_steps(i)
            self.changed()

    def _fill_menu(self, m: QMenu):
        tr = U.F.tr
        keys = m.addMenu("Кнопка пульта")
        for k, title in R.SCENE_KEYS:
            R.act(keys, tr(title), lambda k=k: self._step({"key": k.upper()}))
        R.act(m, tr("Открыть ссылку…"), self._ask_link)
        R.act(m, tr("Громкость…"), lambda: self._ask_level("volume", 25))
        R.act(m, tr("Тише и обратно…"), lambda: self._ask_level("quiet", 10))
        R.act(m, tr("Подождать…"), self._ask_wait)

    def _ask_level(self, key, start):
        n, ok = R._input(self, "FlingPort", U.F.tr("Громкость, % от максимума:"), num=(start, 0, 100, 5))
        if ok:
            self._step({key: n})

    def _ask_wait(self):
        n, ok = R._input(self, "FlingPort", U.F.tr("Подождать, секунд:"), num=(2, 1, 10, 1))      # the card waits ten at most
        if ok:
            self._step({"wait": n * 1000})

    def _ask_link(self):
        text, ok = R._input(self, "FlingPort", U.F.tr("Ссылка"), text="https://")
        if not ok:
            return
        url = clean_link(text)
        if url:
            self._step({"launch": url})
        else:
            self.error.setText("Ссылка должна начинаться с https://.")
            self.error.show()


# ---------------------------------------------------------------- Break

class BreakNotice:
    """Says that the break is over when the card can't: the panel is closed, its page asleep or gone.
    The card keeps the end of the break in its store ("break": {phase, endsAt …}); with the panel open
    it is the card that says it."""
    LATE = 600.0                                      # s: the computer slept or FlingPort was off: old news by then

    def __init__(self, cards):
        self.cards = cards
        self.timer = QTimer(cards, singleShot=True)
        self.timer.timeout.connect(self.arm)

    def _store(self) -> W.Store | None:
        r = self.cards.library.get(BREAK)
        return W.Store(self.cards.library.store_file(r["module"])) if r and r["enabled"] else None

    @staticmethod
    def _on_screen(cards) -> bool:
        """The card is there to say it itself: open, not folded, with its page."""
        c = cards.cards.get(BREAK)
        return cards.open and c is not None and (c.view is not None or c.native and c.fit and not c.folded())

    def arm(self) -> None:
        """The panel has closed, the card was folded, or the time has come: speak, or wait for the end."""
        self.timer.stop()
        store = None if any(self._on_screen(c) for c in U.ALL) else self._store()
        saved = store.get("break") if store else None
        if not isinstance(saved, dict) or saved.get("phase") != "running" or type(saved.get("endsAt")) not in (int, float):
            return
        left = saved["endsAt"] / 1000 - time.time()
        if left > 0:                                  # in parts: the clock may be set, the computer may sleep
            self.timer.start(int(min(left, 30.0) * 1000) + 50)
            return
        try:                                          # as the card itself would have written it: said once
            store.set("break", {**saved, "phase": "done", "endsAt": None, "remainingMs": 0})
        except W.ApiError:
            pass
        if left > -self.LATE:
            U.F.notify_send("Перерыв окончен.")

    def stop(self) -> None:
        self.timer.stop()
