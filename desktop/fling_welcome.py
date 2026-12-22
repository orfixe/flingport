# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""The first run: a welcome, then a short guide over the real panel. Every step can be skipped.

1. `Welcome` (before the rest of the UI is built, fling_app.main): the language and «Начать».
   Copy is local (ru/en UI, else fling_i18n_packs.WELCOME / English); translation installs after.
2. `Coach` (once the panel is up): a small card beside the panel that walks through
   - the TV: the real chooser, above the panel's button; the step ends by itself once a TV is chosen;
   - pairing the remote, if this TV asks for it (the panel's own code field takes the code);
   - three spots of the panel, each outlined: the remote, the second window's button, Settings.
   Its texts go through tr() (PHRASES below).

fling.json "first_run_done" (as the Mac's port.firstRunDone): true once the guide ends or is skipped,
or the welcome is skipped — then it is never shown again by itself; "tour": "pending" between
«Начать» and that (quit halfway: it goes on at the next start). Help («Пройти знакомство снова») and Settings → About run it again
(`replay`). Motion: WINDOW_MS fades, none with animations off (fling_motion)."""
from __future__ import annotations

from PyQt6.QtCore import QEasingCurve, QEventLoop, QPointF, QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (QAbstractButton, QComboBox, QHBoxLayout, QLabel, QPushButton,
                             QStyledItemDelegate, QVBoxLayout, QWidget)

import fling_i18n_packs
import fling_langs
import fling_flags

F = None          # fling_app, set by run() / start_tour()

# Built-in welcome copy: Russian / English. Other codes use fling_i18n_packs.WELCOME, else English.
UI = {
    "title": ("Добро пожаловать в FlingPort", "Welcome to FlingPort"),
    "body": ("Видео и вкладки\u00a0— на телевизор, пульт ТВ\u00a0— на компьютере.",
             "Videos and tabs on the TV, the TV's remote on your computer."),
    "lang": ("Язык", "Language"),
    "start": ("Начать", "Get started"), "skip": ("Пропустить", "Skip"),
}

# The guide over the panel: key → (title, text). Russian here, English through tr().
STEPS = {
    "tv": ("Выберите телевизор",
           "Выберите ТВ из списка или добавьте по IP."),
    "pair": ("Свяжите пульт",
             "Введите в панели код с экрана ТВ. Это нужно один раз."),
    "remote": ("Пульт — в главном окне",
               "Стрелки, громкость и приложения ТВ. Пока панель открыта, клавиатура тоже управляет ТВ."),
    "side": ("Трансляция и мини-приложения",
             "Эта кнопка открывает второе окно: вкладки, файлы и мини-приложения."),
    "settings": ("Настройки",
                 "Нажмите «Меню»: тема, язык, вид панели, справка."),
}
PIN_TEXT = "Введите в панели код с экрана ТВ."
ACTIONS = {"tv": "Выбрать ТВ", "pair": "Связать"}
HEADS = {"tv": "Телевизор", "pair": "Пульт"}
TOUR = ("remote", "side", "settings")

PHRASES = [
    ("Выберите телевизор", "Choose your TV"),
    ("Выберите ТВ из списка или добавьте по IP.", "Pick your TV from the list or add it by IP."),
    ("Свяжите пульт", "Pair the remote"),
    ("Введите в панели код с экрана ТВ. Это нужно один раз.",
     "Enter the code from the TV screen in the panel. Only once."),
    ("Пульт — в главном окне", "The remote is the main window"),
    ("Стрелки, громкость и приложения ТВ. Пока панель открыта, клавиатура тоже управляет ТВ.",
     "Arrows, volume and the TV's apps. While the panel is open, the keyboard drives the TV too."),
    ("Трансляция и мини-приложения", "Casting and mini apps"),
    ("Эта кнопка открывает второе окно: вкладки, файлы и мини-приложения.",
     "This button opens the second window: tabs, files and mini apps."),
    ("Нажмите «Меню»: тема, язык, вид панели, справка.", "Click “Menu”: theme, language, layout, the guide."),
    ("Введите в панели код с экрана ТВ.", "Enter the code from the TV screen in the panel."),
    ("Выбрать ТВ", "Select TV"), ("Позже", "Later"), ("Далее", "Next"), ("Телевизор", "TV"), ("Пульт", "Remote"),
    ("Готово", "Done"), ("Пропустить", "Skip"), ("Пропустить знакомство", "Skip the tour"),
    ("Пройти знакомство снова", "Take the tour again"),
    ("Управляйте прямо по картинке", "Control it on the picture"),
    ("Звук, размер и качество — здесь", "Sound, size and quality are here"),
    ("Тормозит — снизьте качество. Чёрное видео YouTube и Netflix — защита от записи.",
     "Lagging? Lower the quality. Black YouTube or Netflix video is copy protection."),
]


def _css(c: QColor) -> str:
    return F.Theme.css(c)


# ---------------------------------------------------------------- the welcome window

class Art(QWidget):
    """A looping drawing: a video flies from the laptop to the TV and plays there.
    Motion off: one telling moment of the loop, still."""
    STILL = 2.2

    def __init__(self):
        super().__init__()
        self.t = 0.0                    # loop time, seconds
        self.enter = 1.0                # 0 → 1 as the window comes in
        self.setFixedHeight(150)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._moved = True
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(F.WINDOW_MS * 2)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_enter)

    def _tick(self):
        if not self.isVisible():
            return
        if F.motion():
            if not self._moved:
                self._moved, self.t = True, 0.0
            self._timer.setInterval(16)
            self.t += 0.016
            self.update()
        elif self._moved:
            self._still()

    def _still(self):
        self._moved = False
        self._timer.setInterval(250)                     # only to see the switch change
        self._anim.stop()
        self.enter, self.t = 1.0, self.STILL
        self.update()

    def _on_enter(self, v):
        self.enter = float(v)
        self.update()

    def showEvent(self, e):
        if F.motion():
            self._anim.setStartValue(0.0)
            self._anim.setEndValue(1.0)
            self._anim.start()
            self._timer.start(16)
        else:
            self._still()
            self._timer.start(250)
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _c(self, a=1.0, accent=False):
        c = QColor(F.T.accent if accent else F.T.fg)
        c.setAlphaF(max(0.0, min(1.0, a * self.enter)))
        return c

    def _play(self, p, c: QPointF, r: float, color: QColor):
        path = QPainterPath()
        path.moveTo(c.x() - r * 0.45, c.y() - r * 0.6)
        path.lineTo(c.x() + r * 0.65, c.y())
        path.lineTo(c.x() - r * 0.45, c.y() + r * 0.6)
        path.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawPath(path)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        p.translate((1 - self.enter) * 24, 0)
        # the laptop
        lw = min(W * 0.28, 150)
        lx, ly, lh = W * 0.5 - lw * 1.45, H * 0.38, lw * 0.62
        p.setPen(QPen(self._c(0.7), 2.2))
        p.setBrush(self._c(0.05))
        p.drawRoundedRect(QRectF(lx, ly, lw, lh), 6, 6)
        p.drawLine(QPointF(lx - lw * 0.1, ly + lh + 6), QPointF(lx + lw * 1.1, ly + lh + 6))
        lap = QRectF(lx + 6, ly + 6, lw - 12, lh - 12)
        # the TV
        tw = lw * 1.3
        tx, ty, th = W * 0.5 + lw * 0.2, H * 0.06, tw * 0.58
        p.setPen(QPen(self._c(0.85), 2.4))
        p.setBrush(self._c(0.06))
        p.drawRoundedRect(QRectF(tx, ty, tw, th), 7, 7)
        p.drawLine(QPointF(tx + tw / 2, ty + th), QPointF(tx + tw / 2, ty + th + 10))
        p.drawLine(QPointF(tx + tw / 2 - 20, ty + th + 10), QPointF(tx + tw / 2 + 20, ty + th + 10))
        tv = QRectF(tx + 7, ty + 7, tw - 14, th - 14)
        white = QColor(F.T.on_accent)               # the play mark on the accent: dark on a near-white one
        white.setAlphaF(self.enter)
        k = (self.t % 2.6) / 2.6
        start, end = lap.center(), tv.center()
        ctrl = QPointF((start.x() + end.x()) / 2, -H * 0.05)
        if k < 0.7:                                      # the video flies along an arc
            e = 1 - (1 - k / 0.7) ** 3
            pt = QPointF((1 - e) ** 2 * start.x() + 2 * (1 - e) * e * ctrl.x() + e * e * end.x(),
                         (1 - e) ** 2 * start.y() + 2 * (1 - e) * e * ctrl.y() + e * e * end.y())
            path = QPainterPath(start)
            path.quadTo(ctrl, end)
            p.setPen(QPen(self._c(0.2, accent=True), 2, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self._c(0.95, accent=True))
            p.drawRoundedRect(QRectF(pt.x() - 16, pt.y() - 11, 32, 22), 6, 6)
            self._play(p, pt, 7, white)
            self._play(p, lap.center(), 12, self._c(0.35, accent=True))
        else:                                            # it plays on the TV
            u = (k - 0.7) / 0.3
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self._c(0.25 + 0.5 * u, accent=True))
            p.drawRoundedRect(tv, 4, 4)
            self._play(p, tv.center(), 16, white)
            p.setBrush(self._c(0.7))
            p.drawRect(QRectF(tv.left() + 8, tv.bottom() - 10, (tv.width() - 16) * u, 3))
        p.end()


MARK_ROLE = Qt.ItemDataRole.UserRole + 7      # a row's pale "partial"; UserRole itself is the code


def _mark_word(lang: str) -> str:
    """"partial" in the language the window speaks now (not yet the program's own)."""
    if lang == "ru":
        return fling_langs.MARK
    en = dict(F.EN_PHRASES).get(fling_langs.MARK, "partial")
    return fling_i18n_packs.translate_en(lang, en) or en


class _LangRows(QStyledItemDelegate):
    """A row of the language list with the pale word at its right edge. The row itself is drawn
    by the list's own delegate, so it looks as it did."""
    GAP, PAD, PX = 14, 8, 11

    def __init__(self, combo):
        super().__init__(combo)
        self._own = combo.view().itemDelegate()

    def sizeHint(self, opt, idx):
        return self._own.sizeHint(opt, idx)

    def paint(self, p, opt, idx):
        self._own.paint(p, opt, idx)
        mark = idx.data(MARK_ROLE)
        if not mark:
            return
        p.save()
        p.setFont(F.font(self.PX))
        p.setPen(F.ink(F.T.fg_a(0.58)))
        p.drawText(opt.rect.adjusted(0, 0, -self.PAD, 0),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, mark)
        p.restore()


class Welcome(QWidget):
    """One page: what FlingPort is, the language, «Начать» or «Пропустить»."""
    W, H = 520, 410

    def __init__(self, lang: str | None):
        super().__init__(None, Qt.WindowType.Window)
        T = F.T
        self.lang = fling_langs.resolve(lang)        # what the system speaks, unless a choice was saved
        # what is saved if the person changes nothing: "as the system" stays "as the system"
        self.pref = lang if fling_langs.known(lang) else "auto"
        self.result = None
        self._loop: QEventLoop | None = None
        self.setWindowIcon(F.tray_icon())
        pal = self.palette()
        pal.setColor(self.backgroundRole(), T.bg)
        self.setPalette(pal)
        self.setAutoFillBackground(True)
        self.setFixedSize(self.W, self.H)

        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 22)
        v.setSpacing(0)
        head = QHBoxLayout()
        head.setSpacing(10)
        logo = QLabel()
        logo.setStyleSheet("background:transparent")
        logo.setPixmap(F.logo_pixmap(30, dpr=self.devicePixelRatioF() or 1.0))
        head.addWidget(logo)
        name = QLabel("FlingPort")
        name.setFont(F.font(15, QFont.Weight.DemiBold))
        name.setStyleSheet(f"color:{_css(T.fg)};background:transparent")
        head.addWidget(name)
        head.addStretch(1)
        self.lang_label = QLabel()
        self.lang_label.setFont(F.font(12))
        self.lang_label.setStyleSheet(f"color:{_css(T.fg_a(0.7))};background:transparent")
        head.addWidget(self.lang_label)
        self.langs = self._lang_combo()
        head.addWidget(self.langs)
        v.addLayout(head)
        v.addSpacing(14)

        self.art = Art()
        v.addWidget(self.art)
        v.addSpacing(16)
        self.title = QLabel()
        self.title.setFont(F.font(22, QFont.Weight.Bold))
        self.title.setStyleSheet(f"color:{_css(T.fg)};background:transparent")
        self.title.setWordWrap(True)
        v.addWidget(self.title)
        v.addSpacing(8)
        self.body = QLabel()
        self.body.setFont(F.font(13.5))
        self.body.setStyleSheet(f"color:{_css(T.fg_a(0.75))};background:transparent")
        self.body.setWordWrap(True)
        self.body.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        v.addWidget(self.body, 1)

        nav = QHBoxLayout()
        nav.setSpacing(8)
        self.skip = QPushButton()
        self.skip.setFont(F.font(12.5))
        self.skip.setFixedHeight(36)
        self.skip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.skip.setStyleSheet(f"QPushButton{{border:none;border-radius:{F.BTN_R}px;background:transparent;"
                                f"color:{_css(T.fg_a(0.7))};padding:0 12px}}"
                                f"QPushButton:hover{{color:{_css(T.fg)}}}")
        self.skip.clicked.connect(lambda: self._finish(skipped=True))
        nav.addWidget(self.skip)
        nav.addStretch(1)
        self.start = QPushButton()
        self.start.setFont(F.font(13, QFont.Weight.DemiBold))
        self.start.setFixedHeight(36)
        self.start.setMinimumWidth(140)
        self.start.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start.setStyleSheet(F.primary_css(F.BTN_R + 2, "padding:0 20px;"))
        self.start.clicked.connect(lambda: self._finish(skipped=False))
        self.start.setDefault(True)
        nav.addWidget(self.start)
        v.addLayout(nav)
        self._fill()

    def _auto_word(self) -> str:
        """"As the system" in the language the window speaks now."""
        ru = fling_langs.choices(include_auto=True)[0][1]
        if self.lang == "ru":
            return ru
        en = dict(F.EN_PHRASES).get(ru, "Match system")
        return en if self.lang == "en" else (fling_i18n_packs.translate_en(self.lang, en) or en)

    def _lang_combo(self) -> QComboBox:
        """"As the system" first, then all fling_langs.LANGS by native name — the same list in the
        same order as Settings → General (fling_langs.choices); flags when F.flag_icon exists."""
        T = F.T
        css = _css
        c = QComboBox()
        c.setFont(F.font(12))
        c.setFixedHeight(28)
        c.setMinimumWidth(168)
        c.setMaxVisibleItems(12)
        c.setStyleSheet(
            # combobox-popup:0 — a list of 12 rows that scrolls; the style's own menu shows all the rows
            # at once and is taller than a small screen
            f"QComboBox{{combobox-popup:0;border:1px solid {css(T.fg_a(0.18))};border-radius:7px;padding:0 8px;"
            f"background:{css(T.fg_a(0.05))};color:{css(T.fg)}}}"
            f"QComboBox:focus{{border-color:{css(T.accent)}}}"
            f"QComboBox::drop-down{{border:none;width:22px}}"
            f"QComboBox QAbstractItemView{{background:{css(T.bg)};color:{css(T.fg)};"
            f"selection-background-color:{css(T.acc_a(0.3))};selection-color:{css(T.fg)};"
            f"outline:none;padding:2px}}")
        flag = getattr(F, "flag_icon", None)
        for code, native in fling_langs.choices(include_auto=True):
            if code == "auto":
                native = self._auto_word()
            if flag is not None:
                c.addItem(flag(code, fling_flags.ICON_W, fling_flags.ICON_H), native, code)
            else:
                c.addItem(native, code)
        c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)   # "as the system" is long in some languages
        c.setIconSize(QSize(fling_flags.ICON_W, fling_flags.ICON_H))
        c.view().setItemDelegate(_LangRows(c))     # the view's: the box would delete its own
        c.view().setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._mark_langs(c)
        # nothing chosen by hand yet: "as the system" is the row that is on, as it will be saved
        idx = next((i for i in range(c.count()) if c.itemData(i) == self._row()), 0)
        c.blockSignals(True)
        c.setCurrentIndex(idx)
        c.blockSignals(False)
        c.currentIndexChanged.connect(self._on_lang_combo)
        return c

    def _mark_langs(self, c=None):
        """The pale "partial" of each row, in the window's language (it changes with the choice)."""
        c = c or self.langs
        word = _mark_word(self.lang)
        wide = 0
        fm, fm_mark = QFontMetrics(c.font()), QFontMetrics(F.font(_LangRows.PX))
        for i in range(c.count()):
            code = c.itemData(i)
            mark = word if F.lang_partial(code) else ""
            c.setItemData(i, mark, MARK_ROLE)
            wide = max(wide, fling_flags.ICON_W + 26 + fm.horizontalAdvance(c.itemText(i))
                       + (_LangRows.GAP + fm_mark.horizontalAdvance(mark) if mark else 0) + _LangRows.PAD)
        c.view().setMinimumWidth(max(wide + 16, c.minimumWidth()))

    def _row(self) -> str:
        """The list's row that is on: "auto" until a language is chosen by hand."""
        return "auto" if self.pref == "auto" else self.lang

    def _on_lang_combo(self, i: int):
        code = self.langs.itemData(i)
        if isinstance(code, str) and code:
            self.pref = code if fling_langs.known(code) else "auto"      # chosen by hand: this very language
            # "as the system": the window speaks the system's language at once, like any other row
            self._pick_lang(fling_langs.system_code() if self.pref == "auto" else code)

    def _s(self, key) -> str:
        if self.lang == "ru":
            return UI[key][0]
        if self.lang == "en":
            return UI[key][1]
        pack = fling_i18n_packs.WELCOME.get(self.lang) or {}
        if key in pack:
            return pack[key]
        return UI[key][1]

    def _fill(self):
        self.setWindowTitle(self._s("title"))
        self.title.setText(self._s("title"))
        self.body.setText(self._s("body"))
        self.lang_label.setText(self._s("lang"))
        if self.langs.itemData(0) == "auto":
            self.langs.setItemText(0, self._auto_word())
        self.skip.setText(self._s("skip"))
        self.start.setText(self._s("start"))

    def _pick_lang(self, code):
        if not code or code == self.lang:
            return
        if not fling_langs.known(code):
            code = fling_langs.resolve(code)
        self.lang = code
        if hasattr(self, "langs"):
            idx = next((i for i in range(self.langs.count()) if self.langs.itemData(i) == self._row()), -1)
            if idx >= 0 and self.langs.currentIndex() != idx:
                self.langs.blockSignals(True)
                self.langs.setCurrentIndex(idx)
                self.langs.blockSignals(False)
            self._mark_langs()
        self._fill()
        for w in (self.title, self.body):
            F.fade_in(w, F.WINDOW_MS)

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            b = self.focusWidget()                # Enter on «Пропустить» is Skip, not Start
            if isinstance(b, QAbstractButton) and b.isVisible() and b.isEnabled():
                b.click()
            else:
                self._finish(skipped=False)
        elif k == Qt.Key.Key_Escape:
            self._finish(skipped=True)
        else:
            super().keyPressEvent(e)

    def _finish(self, skipped):
        self.result = {"lang": self.lang, "pref": self.pref, "skipped": skipped}
        self.close()

    def closeEvent(self, e):
        if self.result is None:                     # closed with the window's ×: same as Skip
            self.result = {"lang": self.lang, "pref": self.pref, "skipped": True}
        if self._loop is not None:
            self._loop.quit()
        super().closeEvent(e)

    def run(self) -> dict:
        self._loop = QEventLoop()
        self.show()
        self.raise_()
        self.activateWindow()
        self._loop.exec()
        return self.result or {"lang": self.lang, "pref": self.pref, "skipped": True}


def needed(conf: dict) -> bool:
    """First run: not done yet on this computer and no TV remembered — whoever updates from an older
    FlingPort (TVs in fling.json, or the old welcome seen) is not asked again."""
    if conf.get("first_run_done") or conf.get("welcome_done"):
        return False
    return not conf.get("device") and not conf.get("devices")


def run(app_module, conf: dict) -> dict:
    """The welcome. Returns {"lang": the language it was read in, "pref": what to save ("auto" when the
    person left the system's language as it stood), "skipped"}; the caller saves it, see `after_welcome`."""
    global F
    F = app_module
    w = Welcome(conf.get("lang"))
    res = w.run()
    w.deleteLater()
    return res


def after_welcome(conf: dict, res: dict, version: str) -> dict:
    """What the welcome leaves in fling.json: the language, and whether the guide over the panel follows."""
    conf["lang"] = res.get("pref") or res["lang"]
    conf["welcome_done"] = version
    if res.get("skipped"):
        conf["first_run_done"] = True
        conf.pop("tour", None)
    else:
        conf["tour"] = "pending"
    return conf


# ---------------------------------------------------------------- the guide over the panel

def tour_pending(conf: dict) -> bool:
    return conf.get("tour") == "pending" and not conf.get("first_run_done")


def pair_wanted(state) -> bool:
    """This TV pairs (Google TV / Android TV) and has not been paired, nor declined."""
    d = state.device
    if not d or F.SV.is_sv(d) or state.device_kind(d) == "chromecast" or state.tv_paired:
        return False
    return state.ip not in (state.conf.get("pair_not_needed") or [])


class Spot(QWidget):
    """An accent outline round a part of the panel; it fades in (WINDOW_MS), none with motion off.
    A child of the target's window, over it, letting the mouse through."""
    PAD = 4

    def __init__(self, host: QWidget):
        super().__init__(host)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.targets: list = []
        self.dim = False                           # the tour: the rest of the panel darker
        self.hole = QRect()
        self.tw = F.Tween(self, lambda _: self.update(), 0.0, ms=F.WINDOW_MS)
        self.hide()

    def point(self, targets, dim=False):
        targets = [t for t in targets if t is not None]
        if not targets:
            self.targets = []
            self.hide()
            return
        if targets != self.targets or dim != self.dim:
            self.dim = dim
            self.targets = targets
            self.tw.stop()
            self.tw.v = 0.0
            self.follow()
            self.tw.to(1.0)
        else:
            self.follow()

    def box(self) -> QRect | None:
        host = self.parentWidget()
        r = QRect()
        for t in self.targets:
            try:
                if t.isVisible() and t.window() is host:
                    r = r.united(QRect(t.mapTo(host, t.rect().topLeft()), t.size()))
            except RuntimeError:
                continue
        return r if not r.isNull() else None

    def follow(self):
        r = self.box()
        if r is None:
            self.hide()
            return
        host = self.parentWidget().rect()
        hole = r.adjusted(-self.PAD, -self.PAD, self.PAD, self.PAD).intersected(host.adjusted(2, 2, -2, -2))
        g = host if self.dim else hole
        self.hole = hole.translated(-g.topLeft())
        if g != self.geometry():
            self.setGeometry(g)
        self.update()
        if not self.isVisible():
            self.show()
        self.raise_()

    def paintEvent(self, e):
        k = self.tw.v
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill = QColor(F.T.accent)
        fill.setAlphaF(0.10 * k)
        line = QColor(F.T.accent)
        line.setAlphaF(k)
        r = QRectF(self.hole).adjusted(1, 1, -1, -1)
        rad = min(12.0, r.height() / 2)
        if self.dim:                               # the panel darker round the part it is about
            shade = QPainterPath()
            shade.addRoundedRect(QRectF(self.rect()), F.PANEL_R, F.PANEL_R)
            cut = QPainterPath()
            cut.addRoundedRect(r, rad, rad)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, round((110 if F.T.dark else 80) * k)))
            p.drawPath(shade.subtracted(cut))
        p.setBrush(fill)
        p.setPen(QPen(line, 2))
        p.drawRoundedRect(r, rad, rad)
        p.end()


class Coach(QWidget):
    """The card beside the panel: one step at a time. Hides with the panel and comes back with it."""
    WIDTH = 304
    GAP = 12

    def __init__(self, panel, on_done=None):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.panel, self.state = panel, panel.state
        self.on_done = on_done
        self.ended = None                        # "done" or "skipped"
        self.plan = (["tv"] if not self.state.device else []) + ["pair", *TOUR]
        self.i = 0
        self.spot = Spot(panel)
        T = F.T
        self.setFixedWidth(self.WIDTH)

        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 12, 14)
        v.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(6)
        self.count = QLabel()
        self.count.setFont(F.font(11, QFont.Weight.DemiBold))
        self.count.setStyleSheet(f"color:{_css(T.accent)};background:transparent")
        head.addWidget(self.count)
        head.addStretch(1)
        self.skip = self._flat(self.skip_all)
        self.skip.setText("Пропустить")
        self.skip.setToolTip("Пропустить знакомство")
        head.addWidget(self.skip)
        v.addLayout(head)
        self.content = QWidget()
        cv = QVBoxLayout(self.content)
        cv.setContentsMargins(0, 0, 4, 0)
        cv.setSpacing(6)
        self.title = F.label("", 15, T.fg, QFont.Weight.Bold, wrap=True)
        cv.addWidget(self.title)
        self.body = F.label("", 12.5, T.fg_a(0.78), wrap=True)
        cv.addWidget(self.body)
        v.addWidget(self.content)
        v.addSpacing(6)
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 0, 4, 0)
        foot.setSpacing(6)
        self.back = self._flat(self.go_back)
        foot.addWidget(self.back)
        foot.addStretch(1)
        self.primary = QPushButton()
        self.primary.setFont(F.font(12.5, QFont.Weight.DemiBold))
        self.primary.setFixedHeight(F.BTN_H + 2)
        self.primary.setCursor(Qt.CursorShape.PointingHandCursor)
        self.primary.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.primary.setStyleSheet(F.primary_css(F.BTN_R, "padding:0 16px;"))
        self.primary.clicked.connect(self.act)
        foot.addWidget(self.primary)
        v.addLayout(foot)

        self._timer = QTimer(self)                # follows the panel: its place, its size, shown or not
        self._timer.timeout.connect(self.follow)
        self._timer.start(120)
        self.state.changed.connect(self._state_changed)
        panel.destroyed.connect(self._panel_gone)

    def _panel_gone(self, *_):
        """The panel went away first (the app quits): stop, quietly, without saving."""
        self.ended = "gone"
        self._unhook()

    def _unhook(self):
        for sig, slot in ((self.state.changed, self._state_changed), (self.panel.destroyed, self._panel_gone)):
            try:
                sig.disconnect(slot)
            except (TypeError, RuntimeError):
                pass
        try:
            self._timer.stop()
        except RuntimeError:
            pass

    def _flat(self, on) -> QPushButton:
        T = F.T
        b = QPushButton()
        b.setFont(F.font(12))
        b.setFixedHeight(F.BTN_H)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setStyleSheet(f"QPushButton{{border:none;border-radius:{F.BTN_R}px;background:transparent;"
                        f"color:{_css(T.fg_a(0.7))};padding:0 8px}}"
                        f"QPushButton:hover{{color:{_css(T.fg)};background:{_css(T.fg_a(0.06))}}}")
        b.clicked.connect(on)
        return b

    # -- steps

    @property
    def step(self) -> str | None:
        return self.plan[self.i] if 0 <= self.i < len(self.plan) else None

    def applies(self, key) -> bool:
        p = self.panel
        if key == "tv":
            return not self.state.device
        if key == "pair":
            return pair_wanted(self.state)
        if key == "side":
            return p.corner.side.isVisibleTo(p)
        return True

    def targets(self, key) -> list:
        p = self.panel
        if p._view is not None:                    # a window in the panel's place (the TV list): nothing to ring
            return []
        if key == "tv":
            return [p.mini.pick if p.mini.pick.isVisibleTo(p) else getattr(p, "switch", None)]
        if key == "pair":
            return [p.r_pin] if p.r_pin.isVisibleTo(p) else [p.r_setup]
        if key == "remote":
            blocks = [w for w in (p.mini.keys, p.b_tv, p.b_modes, p.b_vol) if w.isVisibleTo(p)]
            return blocks or [p.scroll]
        if key == "side":
            return [p.corner.side]
        if key == "settings":
            return [p.mini.tools.menu if p.mini.tools.isVisibleTo(p) else p.corner.menu]
        return []

    def start(self):
        while self.step is not None and not self.applies(self.step):
            del self.plan[self.i]
        if self.step is None:
            self.end("done")
            return
        self.show_step(animate=False)

    def show_step(self, animate=True):
        key = self.step
        title, body = STEPS[key]
        if key == "pair" and self.state.tv_pairing in ("pin", "verifying"):
            body = PIN_TEXT
        tour = [k for k in self.plan if k in TOUR]
        if key in TOUR:
            n, m = tour.index(key) + 1, len(tour)
            self.count.setText(f"Шаг {n} из {m}" if F.LANG == "ru" else f"Step {n} of {m}")
        else:
            self.count.setText(HEADS[key])
        self.title.setText(F.typo_ru(title))
        self.body.setText(F.typo_ru(body))
        last = self.i == len(self.plan) - 1
        if key in ACTIONS:
            self.primary.setText(ACTIONS[key])
            self.back.setText("Позже")
            self.back.setVisible(True)
        else:
            self.primary.setText("Готово" if last else "Далее")
            self.back.setVisible(False)
        self.primary.setEnabled(not (key == "pair" and self.state.tv_pairing in ("starting", "pin", "verifying")))
        self.adjustSize()
        self.spot.point(self.targets(key), dim=key in TOUR)
        self.follow()
        if animate:
            F.fade_in(self.content, F.WINDOW_MS)

    def act(self):
        key = self.step
        if key == "tv":
            self.panel._picker_toggle(True)        # the real chooser, above the panel's button
        elif key == "pair":
            self.state.start_pairing()
            self.show_step(animate=False)
        else:
            self.go_next()

    def go_next(self):
        self.i += 1
        while self.step is not None and not self.applies(self.step):
            del self.plan[self.i]
        if self.step is None:
            self.end("done")
            return
        self.show_step()

    def go_back(self):
        """«Позже»: this step stays undone, on to the next."""
        self.go_next()

    def skip_all(self):
        self.end("skipped")

    def _state_changed(self):
        if self.ended:
            return
        key = self.step
        if key == "tv" and self.state.device:
            self.panel._picker_toggle(False)       # chosen: the chooser goes
            QTimer.singleShot(F.WINDOW_MS + 100, self._after_tv)
        elif key == "pair":
            if self.state.tv_paired:
                self.go_next()
            else:
                self.show_step(animate=False)

    def _after_tv(self):
        if not self.ended and self.step == "tv":
            self.go_next()

    def end(self, how: str):
        if self.ended:
            return
        self.ended = how
        self._unhook()
        conf = self.state.conf
        conf["first_run_done"] = True
        conf.pop("tour", None)
        F.save_conf(conf)
        print(f"first run: guide {how}", flush=True)
        self.spot.hide()
        self.spot.deleteLater()
        self.hide()
        self.deleteLater()
        if self.on_done is not None:
            self.on_done(how)

    # -- where it stands

    def follow(self):
        if self.ended:
            return
        try:
            self._follow()
        except RuntimeError:                         # a window of it is already gone (quitting)
            self._panel_gone()

    def _follow(self):
        p = self.panel
        if not p.isVisible():
            if self.isVisible():
                self.hide()
            self.spot.hide()
            return
        if self.step is not None:
            self.spot.point(self.targets(self.step), dim=self.step in TOUR)
        g = self.place_for()
        if g != self.geometry():
            self.setGeometry(g)
        if not self.isVisible():
            self.show()
            F.fade_in(self.content, F.WINDOW_MS)

    def place_for(self) -> QRect:
        p = self.panel
        box = p.geometry()
        side = getattr(p, "side", None)
        if side is not None and side.isVisible():
            box = box.united(side.geometry())
        scr = p.screen()
        av = scr.availableGeometry() if scr is not None else box.adjusted(-2000, -2000, 2000, 2000)
        w, h = self.WIDTH, self.sizeHint().height()
        r = self.spot.hole.translated(self.spot.pos()) if self.spot.isVisible() else None
        cy = p.mapToGlobal(r.center()).y() if r is not None else box.top() + 60
        y = max(av.top() + 8, min(cy - h // 2, av.bottom() - h - 8))
        if box.left() - self.GAP - w >= av.left():
            x = box.left() - self.GAP - w
        elif box.right() + self.GAP + w <= av.right():
            x = box.right() + self.GAP
        else:                                        # no room beside it: over the panel's top
            x = max(av.left(), box.left() + 8)
        return QRect(x, y, w, h)

    def paintEvent(self, e):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(T.acc_a(0.45), 1))
        p.setBrush(T.surface1)
        p.drawRoundedRect(r, F.CARD_R, F.CARD_R)
        p.end()


class LiveTips(QWidget):
    """LIVE's own guide, once (fling.json "live_tour_done"): two short steps in a strip under the keys.
    Not a card over the picture: that is scrcpy's window, nothing of ours can be drawn on it."""

    def __init__(self, live):
        super().__init__()
        self.live, self.i = live, 0
        self.spot = Spot(live)
        T = F.T
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 6, 8, 10)
        h.setSpacing(8)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.title = F.label("", 12.5, T.fg, QFont.Weight.DemiBold)
        self.body = F.label("", 12, T.fg_a(0.78), wrap=True)
        self.body.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        text.addWidget(self.title)
        text.addWidget(self.body)
        h.addLayout(text, 1)
        self.skip = QPushButton(F.tr("Пропустить"))
        self.skip.setStyleSheet(f"QPushButton{{border:none;border-radius:{F.BTN_R}px;background:transparent;"
                                f"color:{_css(T.fg_a(0.7))};padding:0 8px}}"
                                f"QPushButton:hover{{color:{_css(T.fg)};background:{_css(T.fg_a(0.06))}}}")
        self.skip.clicked.connect(self.end)
        keep = self.skip.sizePolicy()
        keep.setRetainSizeWhenHidden(True)                    # gone on the last step, the text stays where it was
        self.skip.setSizePolicy(keep)
        self.next = QPushButton()
        self.next.setStyleSheet(F.primary_css(F.BTN_R, "padding:0 14px;"))
        self.next.clicked.connect(self.go_next)
        for b in (self.skip, self.next):
            b.setFont(F.font(12))
            b.setFixedHeight(F.BTN_H)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)          # typing goes on to the TV
            h.addWidget(b, 0, Qt.AlignmentFlag.AlignBottom)
        self.fit()

    def steps(self) -> list:
        w = self.live
        return [("Управляйте прямо по картинке", w.HELP, [w.host]),
                ("Звук, размер и качество — здесь", "Тормозит — снизьте качество. "
                 "Чёрное видео YouTube и Netflix — защита от записи.", [w.screen_btn])]

    def fit(self):
        """As wide as the picture, and one height for every step: the window doesn't jump."""
        wide = 90
        for t in ("Далее", "Готово"):
            self.next.setText(F.tr(t))
            wide = max(wide, self.next.sizeHint().width())
        self.next.setFixedWidth(wide)
        w = 8 + self.live.host.width() + self.live.SIDE_W
        self.setFixedWidth(w)
        free = w - 14 - 8 - 2 * 8 - self.skip.sizeHint().width() - wide
        tall = 0
        for _, body, _ in self.steps():
            self.body.setText(F.typo_ru(F.tr(body)))
            tall = max(tall, self.body.heightForWidth(free))
        self.body.setFixedSize(free, tall)
        self.show_step()

    def show_step(self):
        steps = self.steps()
        title, body, at = steps[self.i]
        self.title.setText(f"{self.i + 1}/{len(steps)} · {F.typo_ru(F.tr(title))}")
        self.body.setText(F.typo_ru(F.tr(body)))
        last = self.i == len(steps) - 1
        self.next.setText(F.tr("Готово" if last else "Далее"))
        self.skip.setVisible(not last)
        self.spot.point(at)

    def go_next(self):
        if self.i + 1 >= len(self.steps()):
            self.end()
            return
        self.i += 1
        self.show_step()

    def end(self):
        self.spot.hide()
        self.spot.deleteLater()
        self.live.tips_done()


def start_tour(app_module, panel, on_done=None) -> Coach:
    """The guide over the panel, now: the panel is shown first."""
    global F
    F = app_module
    old = getattr(panel, "_coach", None)
    if old is not None and not old.ended:
        old.end("skipped")
    if not panel.isVisible():
        panel.show_panel()
    c = panel._coach = Coach(panel, on_done)
    conf = panel.state.conf
    conf["tour"] = "pending"                      # quit halfway: it goes on at the next start
    F.save_conf(conf)
    c.start()
    return c


def replay(app_module, parent=None):
    """Help and Settings → About: the guide again, over the panel (the window asking is put away)."""
    global F
    F = app_module
    panel = F.PANEL[0] if F.PANEL else None
    if panel is None:
        return None
    panel.state.conf.pop("live_tour_done", None)      # LIVE's own tips too, when it is opened next
    if panel._view is not None:
        panel.close_view(animate=False)
    for name in ("_help", "_settings"):
        w = getattr(panel, name, None)
        if w is not None and w.isVisible() and w is not parent:
            w.hide()
    if parent is not None and parent.isWindow():
        parent.hide()
    return start_tour(app_module, panel)
