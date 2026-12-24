# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Remote-control modes for the FlingPort panel (the "On the TV" section).

  * favourite apps: pin / reorder / rename / remove, add the app that is open on the TV,
    a catalog app or any installed app (list over ADB) — remembered per TV;
  * modes under the app grid: Arrows (the round d-pad), Touchpad (drag = arrows,
    click = OK), Numbers (digits, channels, input, guide…) and Media keys;
  * scenes ("Movie night": turn on the TV → open an app → volume 20 %) — also from the
    panel's ⋯ menu and the command line (`fling scene "Movie night"`);
  * a sleep timer (turn the TV off in N minutes), explicit Turn on / Turn off;
  * optional system-wide TV keys (Windows RegisterHotKey; Linux: the desktop portal), off by default.

fling_app.py is a monolith; this module keeps the new remote features out of it and talks
to it through `F` (the fling_app module, set by `bind()`), so widgets here reuse its
theme, translation and helpers. Only safe ADB commands are used here (input keyevent,
monkey / am start to open an app, listing packages) — nothing that removes or resets."""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import threading
import time

from PyQt6.QtCore import QEvent, QObject, QPoint, QPointF, QRectF, QSize, Qt, QTime, QTimer
from PyQt6.QtGui import QAction, QColor, QCursor, QFont, QFontMetrics, QGuiApplication, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PyQt6.QtWidgets import (QWidgetAction, QAbstractButton, QApplication, QGridLayout, QHBoxLayout, QInputDialog, QLabel,
                             QListWidget, QMenu, QPushButton, QSizePolicy, QStackedWidget, QStyle,
                             QStyleOptionButton, QTimeEdit, QVBoxLayout, QWidget)

import fling_caps as CAPS        # what this TV can do
import fling_appid as ID          # which tiles are one app
import fling_fastkeys as FK      # the TV's mouse over the fast-keys session
import fling_groups as GR         # several TVs at once
import fling_iconfit as FIT       # drawn icons optically bigger inside their boxes
import fling_portalkeys as PK     # Linux: system-wide keys through the desktop portal
import fling_scenes as SC         # running a scene, starting one at a time of day
import fling_smallfit as SF       # windows that fit a small screen
import fling_tvicons as TI        # names and icons of the TV's apps (the helper on the TV)

F = None          # the fling_app module (bind)

# Android key codes (the Android TV Remote protocol uses the same numbers)
K = dict(power=26, home=3, back=4, up=19, down=20, left=21, right=22, ok=23, vol_up=24, vol_down=25,
         mute=164, play_pause=85, stop=86, next=87, prev=88, rewind=89, ffwd=90,
         info=165, ch_up=166, ch_down=167, guide=172, captions=175, settings=176, input=178,
         red=183, green=184, yellow=185, blue=186, audio=222, sleep=223, wakeup=224)
K.update({str(d): 7 + d for d in range(10)})

MAX_APPS = 15
NAMES = "Названия и значки приложений ТВ"
NAMES_HOW = "Читаются через ADB: FlingPort кладёт для этого маленький файл во временную папку ТВ. Fling Agent для них не нужен."
LINK_RE = r"[A-Za-z][\w+.-]*://[\w\-./?=&%:#~+]*"         # goes through the TV's shell in quotes
PKG_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+")
SLEEP_CHOICES = (15, 30, 45, 60, 90, 120)
MODES = (("dpad", "Стрелки"), ("mouse", "Мышь"), ("num", "Цифры"), ("media", "Медиа"))

# Names for packages found on the TV over ADB (only used to label them)
KNOWN_APPS = {
    "com.google.android.youtube.tvmusic": "YouTube Music", "com.google.android.youtube.tvkids": "YouTube Kids",
    "org.xbmc.kodi": "Kodi", "org.videolan.vlc": "VLC", "tv.twitch.android.app": "Twitch",
    "org.jellyfin.androidtv": "Jellyfin", "tv.pluto.android": "Pluto TV", "com.apple.atve.androidtv.appletv": "Apple TV",
    "com.wbd.stream": "Max", "com.hulu.livingroomplus": "Hulu", "com.cbs.ott": "Paramount+",
    "com.teamsmart.videomanager.tv": "SmartTube", "com.liskovsoft.smarttubetv.beta": "SmartTube",
    "ru.ivi.client": "ivi", "ru.more.play": "Okko", "com.android.tv.settings": "Настройки",
    "com.google.android.videos": "Google TV", "com.google.android.play.games": "Play Игры",
    "com.android.vending": "Google Play",
}
_GENERIC = {"tv", "android", "app", "apps", "atv", "androidtv", "leanback", "livingroom", "ott", "client",
            "mobile", "player", "ninja", "launcher", "com", "org", "net", "ru", "beta", "free", "stream"}
_HIDDEN = {"com.google.android.tvlauncher", "com.google.android.apps.tv.launcherx",
           "com.google.android.apps.tv.launcher", "com.google.android.leanbacklauncher",
           "com.android.tv.settings", "com.mitv.tvhome.atv",          # as the phone app: no tiles for these
           "app.fling.keyboard", "app.fling.padtest"}
# Fire TV: the same apps under Amazon's own packages, tried before the Google TV ones
FIRETV_PKGS = {"com.google.android.youtube.tv": ("com.amazon.firetv.youtube",),
               "com.amazon.amazonvideo.livingroom": ("com.amazon.avod",)}
KNOWN_APPS.update({"com.amazon.firetv.youtube": "YouTube", "com.amazon.avod": "Prime Video"})
_HIDDEN.add("com.amazon.tv.launcher")

EN = [
    # modes
    ("Стрелки", "Arrows"), ("Цифры", "Numbers"), ("Медиа", "Media"),
    ("Нужна отладка (ADB)", "Needs debugging (ADB)"), ("«Подключение…» → шаг 3", "“Connection…” → step 3"),
    ("Мышь управляет", "The mouse is in control"), ("Alt или Esc — отпустить", "Alt or Esc lets it go"),
    ("Щёлкните, чтобы управлять мышью", "Click to control with the mouse"),
    ("Левая — щелчок, правая — назад, колёсико — прокрутка", "Left clicks, right goes back, the wheel scrolls"),
    ("Скорость курсора", "Cursor speed"),
    ("Скорость %s · правый щелчок — изменить", "Speed %s · right-click to change"),
    ("Ведите по панели — стрелки\nЩелчок — OK\nПравая кнопка — Назад",
     "Drag on the pad for arrows\nClick for OK\nRight-click for Back"),
    ("Канал +", "Channel +"), ("Канал −", "Channel −"), ("Источник", "Input"), ("Телегид", "Guide"),
    ("Инфо", "Info"), ("Источник сигнала (HDMI, антенна…)", "Input source (HDMI, antenna…)"),
    ("Телепрограмма", "TV guide"), ("Сведения о передаче", "Programme info"), ("Настройки ТВ", "TV settings"),
    ("Настройки", "Settings"), ("Субтитры", "Subtitles"), ("Звуковая дорожка", "Audio track"),
    ("Предыдущий трек", "Previous track"), ("Следующий трек", "Next track"),
    ("Перемотка назад", "Rewind"), ("Перемотка вперёд", "Fast-forward"),
    ("Пауза / Играть", "Play / Pause"), ("Стоп", "Stop"),
    ("Красная кнопка", "Red button"), ("Зелёная кнопка", "Green button"),
    ("Жёлтая кнопка", "Yellow button"), ("Синяя кнопка", "Blue button"),
    ("Цветные кнопки — для телеканалов и телетекста", "Colour buttons — for TV channels and teletext"),
    # favourite apps
    ("Добавить приложение", "Add an app"), ("Сдвинуть влево", "Move left"), ("Сдвинуть вправо", "Move right"),
    ("Переименовать…", "Rename…"), ("Убрать", "Remove"),
    ("Щелчок — открыть на ТВ, правая кнопка — изменить", "Click to open on the TV, right-click to edit"),
    ("Открытое сейчас: ", "Open now: "), ("Приложения", "Apps"),
    ("Нужен ADB — «Подключение…»", "Needs ADB — “Connection…”"), ("Загружаю список…", "Loading the list…"),
    ("Не удалось получить список", "Couldn't get the list"), ("Все приложения уже добавлены", "All apps are already added"),
    ("Указать пакет…", "Enter a package…"), ("Вернуть стандартный набор", "Restore the default set"),
    ("Мест больше нет — уберите какое-нибудь приложение", "No more room — remove an app first"),
    ("Имя пакета приложения (например, org.videolan.vlc):", "App package name (for example, org.videolan.vlc):"),
    ("Название на кнопке:", "Button label:"), ("FlingPort — приложение", "FlingPort — app"),
    ("Это не похоже на имя пакета Android.", "That doesn't look like an Android package name."),
    ("Не удалось открыть приложение: ", "Couldn't open the app: "),
    ("Открыть приложение можно, когда пульт связан с ТВ или подключён ADB.",
     "Apps open once the remote is paired with the TV or ADB is connected."),
    ("приложение не найдено на ТВ", "the app isn't on the TV"),
    ("%s не установлено на ТВ.", "%s isn't installed on the TV."),
    ("%s открывается через ADB: «Подключение…» → шаг 3.",
     "%s opens over ADB: “Connection…” → step 3."),
    # tiles
    ("Перетащите плитку, чтобы переставить", "Drag a tile to move it"),
    ("Щелчок — открыть на ТВ, долгое нажатие — изменить", "Click: open on the TV · long press: arrange"),
    ("По умолчанию", "Default"), ("Изменить плитки", "Arrange tiles"),
    ("Fling Agent", "Fling Agent"), (NAMES, "Names and icons of the TV's apps"),
    (NAMES_HOW, "Read over ADB, by a small file put in the TV's temporary folder. Fling Agent isn't needed for it."),
    ("Добавить приложение", "Add an app"),
    ("Добавить приложения на панель", "Add apps to the panel"), ("Добавить стандартный набор", "Add the default set"),
    ("Уже на панели: {name}", "Already on the panel: {name}"),
    ("Все приложения с ТВ уже на плитках", "Every app on the TV has a tile already"),
    # more menu, power, sleep timer
    ("Ещё: сцены, таймер сна, затемнение, включение", "More: scenes, sleep timer, dimming, power"),
    ("Выключить ТВ через", "Turn off the TV in"), ("Темнее картинка, не подсветка", "Darkens the picture, not the backlight"),
    ("Клавиатура компьютера", "Computer keyboard"), ("Несколько действий одной кнопкой", "Several actions, one button"),
    ("Сцены, таймер сна, затемнение", "Scenes, sleep timer, dimming"),
    ("Включить", "Turn on"), ("Выключить", "Turn off"),
    ("Таймер сна", "Sleep timer"), ("Отменить таймер", "Cancel the timer"),
    ("Затемнение", "Dimming"), ("Выкл.", "Off"),
    ("Затемняет картинку чёрным слоем поверх неё. Подсветку ТВ это не меняет.",
     "Dims the picture with a black layer over it. The TV's backlight stays as it is."),
    ("Для затемнения нужны Fling Agent на ТВ и ADB.",
     "Dimming needs Fling Agent on the TV, and ADB."),
    ("ТВ не разрешил Fling Agent рисовать поверх приложений.",
     "The TV didn't let Fling Agent draw over other apps."),
    ("Выключится через ", "Turns off in "), ("Выкл. через ", "Off in "),
    ("Через минуту ТВ выключится по таймеру сна.", "The sleep timer turns the TV off in a minute."),
    ("Таймер сна: ТВ выключится через ", "Sleep timer: the TV turns off in "),
    ("Выключаю ТВ по таймеру сна.", "Sleep timer: turning the TV off."),
    ("Таймер сна отменён: выбран другой ТВ.", "Sleep timer cancelled: another TV was selected."),
    ("Таймер сна отменён.", "Sleep timer cancelled."),
    ("Отменить", "Cancel"),
    ("ТВ не выключился: нет связи ни по пульту, ни по ADB.",
     "The TV didn't turn off: neither the remote nor ADB is connected."),
    ("Не могу включить ТВ: нет связи ни с пультом, ни с ADB.",
     "Can't turn the TV on: neither the remote nor ADB is connected."),
    ("Клавиши пульта в любой программе", "Remote keys in any app"),
    ("Ctrl+Alt+Shift и стрелки, Enter, Backspace, Home — пульт; Page Up / Page Down — громкость; Пробел — пауза; "
     "End — без звука.",
     "Ctrl+Alt+Shift with arrows, Enter, Backspace, Home — the remote; Page Up / Page Down — volume; Space — "
     "pause; End — mute."),
    ("Медиаклавиши управляют ТВ", "Media keys control the TV"),
    ("«Пауза / Играть», «Следующий», «Предыдущий» и «Стоп» — для ТВ, а не для плееров на компьютере.",
     "Play/Pause, Next, Previous and Stop go to the TV, not to players on the computer."),
    ("Клавиши громкости управляют ТВ", "Volume keys control the TV"),
    ("Пока ТВ на связи, клавиши громкости меняют звук ТВ, а не компьютера.",
     "While the TV is reachable, the volume keys change its sound, not the computer's."),
    ("Эти сочетания уже заняты другой программой: ", "These shortcuts are already taken by another app: "),
    ("Система не дала FlingPort сочетания клавиш.", "The system did not give FlingPort its shortcuts."),
    ("Система не назначила эти сочетания: ", "The system did not assign these shortcuts: "),
    (". Их можно назначить в настройках системы.", ". You can assign them in the system settings."),
    ("Пульт ТВ: ", "TV remote: "),
    # scenes
    ("Сцены", "Scenes"), ("Новая сцена…", "New scene…"), ("Изменить", "Edit"), ("Сцен пока нет", "No scenes yet"),
    ("Вечер кино", "Movie night"), ("Сцена «", "Scene “"), ("»: ", "”: "), ("» не найдена.", "” not found."),
    ("» запущена.", "” started."),
    ("ТВ не сообщает громкость — шаг пропущен.", "the TV doesn't report its volume — step skipped."),
    ("ТВ «", "TV “"), ("» не найден, сцена не запущена. Нажмите «Найти ТВ».",
     "” wasn't found, the scene didn't run. Click “Find a TV”."),
    ("» остановлена: выбран другой ТВ.", "” stopped: another TV was selected."),
    ("FlingPort — сцена", "FlingPort — scene"), ("Сцена", "Scene"),
    ("Сцена выполняет шаги по порядку. Запуск: «⋯» на панели или команда ",
     "A scene runs its steps in order. Start it from “⋯” on the panel or with the command "),
    ("Название", "Name"), ("Сначала переключиться на ТВ: ", "Switch to this TV first: "),
    ("Добавить шаг", "Add a step"), ("Выше", "Up"), ("Ниже", "Down"), ("Удалить шаг", "Delete step"),
    ("Удалить сцену", "Delete scene"), ("Сохранить", "Save"), ("Запустить", "Run"),
    ("Открыть приложение", "Open an app"), ("Громкость…", "Volume…"), ("Кнопка пульта", "Remote button"),
    ("Подождать…", "Wait…"), ("Громкость, % от максимума:", "Volume, % of the maximum:"),
    ("Подождать, секунд:", "Wait, seconds:"), ("Открыть: ", "Open: "), ("Громкость ТВ: ", "TV volume: "),
    ("Кнопка: ", "Button: "), ("Подождать ", "Wait "), ("Таймер сна: ", "Sleep timer: "),
    ("Добавьте хотя бы один шаг.", "Add at least one step."), ("Дайте сцене название.", "Give the scene a name."),
    ("Удалить сцену «", "Delete the scene “"), ("»?", "”?"),
    ("Домой", "Home"), ("Назад", "Back"), ("Без звука", "Mute"), ("Play Игры", "Play Games"),
    ("ТВ ещё не прислал свои приложения", "The TV hasn't sent its apps yet"),
    # scenes for work: what is on the computer goes to the TV, what is on the TV comes back
    ("Готовые сцены", "Ready-made scenes"),
    ("Отправить вкладку браузера", "Cast the browser tab"),
    ("Снимок экрана", "Screenshot"), ("Проверка приложения", "App check"),
    ("Открыть LIVE", "Open LIVE"), ("Конец работы", "End of work"),
    ("Отправить вкладку браузера", "Cast the browser tab"), ("Отправить скопированную ссылку", "Cast copied link"),
    ("Отправить ссылку…", "Cast a link…"), ("Напечатать текст…", "Type text…"),
    ("Сделать снимок экрана", "Take a screenshot"), ("Открыть LIVE", "Open LIVE"),
    ("Ссылка (http:// или https://):", "Link (http:// or https://):"), ("Текст:", "Text:"),
    ("Сколько раз нажать:", "How many presses:"),
    ("Отправить: ", "Cast: "), ("Напечатать: ", "Type: "), ("Снимок экрана ТВ в «Изображения»", "TV screenshot to Pictures"),
    ("Ссылка должна начинаться с http:// или https://.", "The link must start with http:// or https://."),
    ("Ссылка слишком длинная.", "The link is too long."),
    ("Этот ТВ не выключается по сети.", "This TV can't be turned off over the network."),
    ("Вверх", "Up"), ("Вниз", "Down"), ("Влево", "Left"), ("Вправо", "Right"),
    ("Следующее", "Next"), ("Предыдущее", "Previous"), ("Громче", "Volume up"), ("Тише", "Volume down"),
    ("Субтитры", "Captions"), ("Сведения", "Info"), ("Стоп", "Stop"),
    # whole lines with a place for the number (fling_app.trf). The pieces they were glued from stay
    # above while the language packs still hold them
    ("{n} мин", "{n} min"), ("Подождать {n} с", "Wait {n} s"), ("Таймер сна: {n} мин", "Sleep timer: {n} min"),
    ("Выключится через {n} мин", "Turns off in {n} min"), ("Выкл. через {n} мин", "Off in {n} min"),
    ("Таймер сна: ТВ выключится через {n} мин", "Sleep timer: the TV turns off in {n} min"),
    ("Таймер сна отменён: компьютер спал.", "Sleep timer cancelled: the computer was asleep."),
    ("Удалить сцену «{name}»?", "Delete the scene “{name}”?"),
]


def bind(mod) -> None:
    """Called once by fling_app: shared helpers + the English phrases of this module."""
    global F
    if F is not None:
        return
    F = mod
    mod.EN_PHRASES.extend(EN)
    SC.bind(mod, sys.modules[__name__])
    GR.bind(mod, sys.modules[__name__])
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))
    mod.EN_REGEX.append((re.compile(r"(\d+) мин\b"), r"\1 min"))


def tr(s: str) -> str:
    return F.tr(s)


# Qt's own setters, taken before install_translation wraps them. A line that is translated already,
# or holds someone's own words (a scene's or an app's name), must not be translated again: in
# Kazakh "Сценарийлер" came out as "Sceneрийлер", the Russian «Сцена» inside it turned English.
_ACTION_TEXT, _BUTTON_TEXT = QAction.setText, QAbstractButton.setText


def act(m: QMenu, text: str, fn=None, arrow: bool = False) -> QAction:
    """A menu line that says `text` as it is. `arrow`: the line leads further, "›" at the right
    edge (after a tab Qt draws it in the shortcuts' column, as a submenu's arrow stands)."""
    a = m.addAction("") if fn is None else m.addAction("", fn)
    _ACTION_TEXT(a, text + ("\t›" if arrow else ""))
    return a


def tell(text: str) -> None:
    """A notification whose text is ready: translated piece by piece, the names in it as they are."""
    F.P.notify(text)



def _input(parent, title: str, label: str, *, text: str = None, num: tuple = None):
    """Qt's input box with our words on its buttons (Qt's own stay "OK" and "Cancel" in every
    language). `num` = (value, least, most, step) asks for a whole number, otherwise a line of text.
    Returns (value, ok) as QInputDialog.getText / getInt do."""
    d = QInputDialog(parent)
    d.setWindowTitle(title)
    d.setLabelText(label)
    if num is None:
        d.setInputMode(QInputDialog.InputMode.TextInput)
        d.setTextValue(text or "")
    else:
        d.setInputMode(QInputDialog.InputMode.IntInput)
        d.setIntRange(num[1], num[2])
        d.setIntStep(num[3])
        d.setIntValue(num[0])
    d.setOkButtonText(tr("Готово"))                  # after the mode: changing it makes the buttons anew
    d.setCancelButtonText(tr("Отмена"))
    ok = d.exec() == QInputDialog.DialogCode.Accepted
    val = d.textValue() if num is None else d.intValue()
    d.deleteLater()
    return val, ok

def _dpr() -> float:
    scr = QGuiApplication.primaryScreen()
    return scr.devicePixelRatio() if scr else 1.0


def icon(name: str, size: int = 16, color: QColor | None = None, _fit=True) -> QIcon:
    """Small drawn icons this module needs and fling_app doesn't have (crisp at any DPI)."""
    dpr = _dpr() * 2
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if _fit:                                 # optically bigger in the same box (fling_iconfit)
        k = FIT.grow_icon(("remote", name), lambda n: icon(name, n, QColor("black"), _fit=False))
        FIT.scale_about(p, QRectF(0, 0, size, size), k)
    col = QColor(color or F.T.fg)
    s = float(size)
    if name == "more":                               # three dots
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(col)
        r = s * 0.075                                # a dot just over the line icons' stroke
        for x in (0.25, 0.5, 0.75):
            p.drawEllipse(QPointF(s * x, s / 2), r, r)
    elif name == "moon":                             # crescent
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(col)
        a = QPainterPath(); a.addEllipse(QRectF(s * .14, s * .14, s * .72, s * .72))
        b = QPainterPath(); b.addEllipse(QRectF(s * .38, s * .02, s * .62, s * .62))
        p.drawPath(a.subtracted(b))
    elif name == "plus":
        pen = QPen(col, s * 0.11); pen.setCapStyle(Qt.PenCapStyle.RoundCap); p.setPen(pen)
        p.drawLine(QPointF(s / 2, s * .25), QPointF(s / 2, s * .75))
        p.drawLine(QPointF(s * .25, s / 2), QPointF(s * .75, s / 2))
    p.end()
    return QIcon(pm)


# ---- favourite apps (per TV)

def catalog() -> list[dict]:
    return [{"name": n, "link": l, "pkg": p} for n, l, p in F.TV_APPS]


def label_for(pkg: str) -> str:
    for n, _, p in F.TV_APPS:
        if p == pkg:
            return n
    if pkg in KNOWN_APPS:
        return tr(KNOWN_APPS[pkg])
    parts = [x for x in pkg.split(".") if x.lower() not in _GENERIC]
    tail = parts[-1] if parts else pkg.split(".")[-1]
    return tail[:1].upper() + tail[1:]


def app_ids(tiles=()) -> ID.Ids:
    """What decides whether two tiles are one app (fling_appid), with what this TV's `tiles` confirm."""
    return ID.Ids(catalog(), tiles)


def _made_names(a: dict) -> tuple:
    """The names FlingPort itself gives this tile: any other one is the person's."""
    link, pkg = a.get("link") or "", a.get("pkg") or ""
    return tuple(c["name"] for c in catalog() if c["link"] == link) + ((label_for(pkg),) if pkg else ())


def one_each(tiles) -> list[dict]:
    """The tiles without doubles, in their order; a double gives the first what it lacked."""
    tiles = [t for t in tiles if isinstance(t, dict)]
    return app_ids(tiles).unique(tiles, _made_names)


def find_app(s, app: dict) -> int | None:
    """The place of this app's tile on the panel, None when it has none."""
    apps = fav_apps(s)
    return app_ids([*apps, app]).find(apps, app)


def put_app(s, app: dict) -> tuple[int | None, bool]:
    """Adds a tile: (its place, is it new). An app that has one keeps it, and the tile learns the ways
    to start that `app` brought. (None, False): no room."""
    apps = fav_apps(s)
    ids = app_ids([*apps, app])
    at = ids.find(apps, app)
    if at is not None:
        one = ids.merge(apps[at], app)                      # the tile keeps its name
        if one != apps[at]:
            apps[at] = one
            set_fav_apps(s, apps)
        return at, False
    if len(apps) >= MAX_APPS:
        return None, False
    set_fav_apps(s, apps + [app])
    return len(apps), True


def tv_id(s) -> str:
    """Per-TV settings are kept under the TV's name: it survives a new IP from the router."""
    return tv_key(s.conf, s.device) if s.device else s.ip or ""


def tv_key(conf: dict, d: dict) -> str:
    """The name; a second TV of the same name gets settings of its own, starting with the tiles it had with
    the first. One entry for both meant that the box in one room turned up the TV in the other."""
    import hashlib
    name = d.get("name") or d.get("ip") or ""
    mine = {k: d[k] for k in ("mac", "uuid") if d.get(k)}
    if not mine:
        return name
    if not isinstance(conf.get("tv_owner"), dict):
        conf["tv_owner"] = {}
    owner = conf["tv_owner"].setdefault(name, dict(mine))
    if not isinstance(owner, dict) or F.same_device(owner, d) is not False:
        return name
    key = f"{name} #{hashlib.sha256(str(sorted(mine.items())[-1]).encode()).hexdigest()[:6]}"
    prefs = conf.get("tv_prefs")
    if isinstance(prefs, dict) and key not in prefs and isinstance(prefs.get(name), dict) and prefs[name].get("apps"):
        prefs[key] = {"apps": [dict(a) for a in prefs[name]["apps"] if isinstance(a, dict)]}
    return key


def own_link(link: str) -> bool:
    """An app's own link (vnd.youtube.launch://, netflix://): the only kind the remote protocol opens."""
    return "://" in (link or "") and not link.startswith(("http://", "https://", "market://"))


def launch_way(s) -> str:
    """How this TV opens apps: "adb", "remote" (the Android TV remote, no ADB), "own" (a Samsung,
    LG or Roku: by its own app list) or "none" (it opens no apps for FlingPort)."""
    d = s.device
    if not d:
        return "none"
    if F.SV.is_sv(d):
        return "own" if d.get("kind") in ("samsung", "webos", "roku") else "none"
    if s.adb_ok():
        return "adb"
    return "remote" if s.tv_paired else "none"


# what a TV's list may add to a usual app's name and still mean that app: "Netflix HD", "Spotify (US)", "Prime Video - UK"
_SAME_APP = re.compile(r"[\s\-–—:|,.®™]*(?:[(\[]?(?:tv|smart ?tv|android ?tv|hd|uhd|4k|app|"
                       r"us|usa|uk|gb|eu|de|fr|es|it|pl|ua|kz|by|ru|br|mx|in|jp|kr|ca|au|"
                       r"music and podcasts|"                              # Spotify's own name on a Roku
                       r"россия|казахстан|беларусь|украина|international|global)[)\]]?(?:[\s\-–—:|,.®™]+|$))*", re.I)


def same_app(name: str, usual: str) -> bool:
    """`name`, as a TV lists it, is the usual app and not another one of its maker ("Netflix Games")."""
    name, usual = name.strip().casefold(), usual.casefold()
    if not name.startswith(usual):
        return False
    rest = name[len(usual):]
    if rest and rest[0].isalnum() or (usual, rest.strip()) == ("youtube", "tv"):      # YouTube TV: paid channels, an app of its own
        return False
    return bool(_SAME_APP.fullmatch(rest))


def auto_tiles(way: str, own=(), seen=()) -> list[dict]:
    """The tiles nobody chose: only apps this TV is known to have. "adb": none here, AppGrid
    makes them from the TV's list. "remote": the usual apps the TV once named as the one in
    front, with a link the remote opens. "own" (`own`: the TV's (name, link) list): the usual
    apps it lists, two different ones of that name: neither. Nothing is known: no tiles."""
    if way == "remote":
        return [c for c in catalog() if c["pkg"] in seen and own_link(c["link"])]
    if way != "own":
        return []
    own = [(a["name"], a["link"]) for a in one_each({"name": n, "link": l} for n, l in own)]    # listed twice: one app
    out = []
    for c in catalog():
        word = c["name"].casefold()
        hit = [a for a in own if a[0].casefold() == word] or [a for a in own if same_app(a[0], word)]
        if len(hit) == 1:
            out.append({"name": hit[0][0], "link": hit[0][1]})
    return out


def usual_set(s) -> list[dict]:
    """The usual apps as tiles the user asks for in one go (the "+" menu). They are then the user's
    own tiles: shown before the TV names any app, and gone one by one when the TV says it has none."""
    way = launch_way(s)
    if way in ("none", "own"):                         # a TV with a list of its own offers that list
        return []
    return [c for c in catalog() if way != "remote" or own_link(c["link"])]


def seen_apps(s) -> list[str]:
    got = ((s.conf.get("tv_prefs") or {}).get(tv_id(s)) or {}).get("seen")
    return [p for p in got if isinstance(p, str)] if isinstance(got, list) else []


def note_seen(s, pkg) -> None:
    """The TV named the app in front: it has it. Kept for the usual apps only (auto_tiles)."""
    if not pkg or not tv_id(s) or pkg in seen_apps(s) or all(p != pkg for _, _, p in F.TV_APPS):
        return
    s.conf.setdefault("tv_prefs", {}).setdefault(tv_id(s), {})["seen"] = seen_apps(s) + [pkg]
    F.save_conf(s.conf)


def fav_apps(s) -> list[dict]:
    got = saved_apps(s)
    if got is not None:
        return got
    way = launch_way(s)
    return auto_tiles(way, s.sv.tv_apps() if way == "own" else (), seen_apps(s) if way == "remote" else ())


def apps_shown(s) -> bool:
    """The app tiles have a use on this TV: it opens apps, or tiles were chosen for it."""
    return launch_way(s) != "none" or bool(saved_apps(s))


def drop_tile(s, app: dict) -> None:
    """The TV said it has no such app: its tile goes."""
    apps = saved_apps(s) or []
    ids = app_ids([*apps, app])
    kept = [a for a in apps if not ids.same(a, app)]
    if len(kept) != len(apps):
        set_fav_apps(s, kept)


def set_fav_apps(s, apps: list[dict] | None) -> None:
    prefs = s.conf.setdefault("tv_prefs", {})
    mine = prefs.setdefault(tv_id(s), {})
    if apps is None:
        mine.pop("apps", None)
    else:
        mine["apps"] = [{k: v for k, v in a.items() if k in ("name", "link", "pkg") and v} for a in one_each(apps)][:MAX_APPS]
    F.save_conf(s.conf)
    s.changed.emit()


def _app_lists(conf: dict) -> dict:
    prefs = conf.get("tv_prefs")
    return {tv: p["apps"] for tv, p in (prefs if isinstance(prefs, dict) else {}).items()
            if isinstance(p, dict) and isinstance(p.get("apps"), list)}


def tidy_apps(conf: dict) -> bool:
    """Once per old profile: the doubles 1.0 let in become one tile each. The lists as they were go into
    fling.json.apps-before beside the settings first (restore_apps); no copy, no change."""
    change = {tv: one for tv, apps in _app_lists(conf).items() for one in [one_each(apps)] if one != apps}
    if not change:
        return False
    path = F.CONF + ".apps-before"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            json.dump(_app_lists(conf), f, indent=1, ensure_ascii=False)
    except FileExistsError:                                  # the oldest one is the one worth keeping
        pass
    except OSError as e:
        print("fling: app tiles left as they are, no copy:", type(e).__name__, file=sys.stderr)
        return False
    for tv, apps in change.items():
        conf["tv_prefs"][tv]["apps"] = apps
    F.save_conf(conf)
    return True


def restore_apps(conf: dict) -> bool:
    """The tile lists as they were before tidy_apps, for a return to FlingPort 1.0."""
    try:
        with open(F.CONF + ".apps-before", encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        return False
    for tv, apps in (old.items() if isinstance(old, dict) else ()):
        if isinstance(apps, list):
            conf.setdefault("tv_prefs", {}).setdefault(tv, {})["apps"] = apps
    F.save_conf(conf)
    return True


def inside_link(app: dict) -> str:
    """The link of a tile that opens something inside its app (a profile, a title); "" when it opens the app."""
    link = app.get("link") or ""
    return link if app.get("pkg") and "://" in link and not app_ids().is_home(app) else ""


def adb_launch_args(app: dict) -> list[list[str]]:
    """ADB ways to open an app, tried in order. Package names are validated: the args go
    through the TV's shell."""
    pkg, link = app.get("pkg") or "", app.get("link") or ""
    out = []
    if PKG_RE.fullmatch(pkg):
        if re.fullmatch(LINK_RE, inside_link(app)):          # what the tile is for, then at least its app
            out.append(["shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", f"'{link}'", "-p", pkg])
        out.append(["shell", "monkey", "-p", pkg, "-c", "android.intent.category.LEANBACK_LAUNCHER", "1"])
        out.append(["shell", "monkey", "-p", pkg, "-c", "android.intent.category.LAUNCHER", "1"])
    elif link and re.fullmatch(LINK_RE, link):
        out.append(["shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", f"'{link}'"])
    return out


def firetv_apps(app: dict) -> list[dict]:
    """The app as a Fire TV has it: Amazon's package first, then the usual one."""
    return [dict(app, pkg=p) for p in FIRETV_PKGS.get(app.get("pkg") or "", ())] + [app]


def agent_launch(ip: str, app: dict) -> str | None:
    """Opens the app through Fling Agent 6+: None (opened), "missing", or why not (then ADB's ways)."""
    pkg, link = app.get("pkg") or "", app.get("link") or ""
    lk = F.AG.link_for(F._ADB, F._adb_serial(ip))
    if lk is None or not lk.has("launch"):
        return "no-agent"
    if not F.AG.answering(F._adb_serial(ip), lk):          # frozen by the TV: ADB opens it now, not in 8 s
        return "no-agent"
    if inside_link(app) and lk.launch(uri=link) is None:
        return None
    if PKG_RE.fullmatch(pkg):
        return lk.launch(pkg=pkg)
    if "://" in link:
        return lk.launch(uri=link)
    return "no-target"


def launch_verdict(outs) -> str | None:
    """adb's answers to the ways tried, [(exit code, text)] → None: opened; "missing": the TV said
    it has nothing to open; else adb's last line (no answer from the TV says nothing about the app)."""
    none = ("No activities found", "unable to resolve Intent")
    if any(rc == 0 and "Error" not in out and not any(w in out for w in none) for rc, out in outs):
        return None
    if outs and all(any(w in out for w in none) for _, out in outs):
        return "missing"
    lines = [l.strip() for _, out in outs for l in out.splitlines() if l.strip()]
    return lines[-1][:200] if lines else "adb"


def adb_twice(run):
    """run() once more after a timeout: only for what is safe to repeat."""
    try:
        return run()
    except subprocess.TimeoutExpired:
        return run()


def parse_launcher_apps(text: str) -> list[str]:
    """`cmd package query-activities --brief …` / `pm list packages` → package names."""
    pkgs = []
    for line in (text or "").splitlines():
        line = line.strip()
        m = re.match(r"(?:package:)?([A-Za-z][\w.]*\.[\w.]+)(?:/|$)", line)
        if m and PKG_RE.fullmatch(m[1]) and m[1] not in pkgs and m[1] not in _HIDDEN:
            pkgs.append(m[1])
    return pkgs


# ---- controller: power, sleep timer, scenes, hotkeys

class Remote(QObject):
    """Lives on State (`state.rx`). No polling: timers run only while a sleep timer or a
    scene is running."""

    def __init__(self, state):
        super().__init__()
        self.s = state
        self.sleep_at = None             # monotonic deadline
        self.sleep_ip = None
        self.sleep_done = None           # the TV this timer's "off" has gone out to; until the next timer or "Turn on"
        self._sleep_off = None           # (its address, until when): the timer is over, its "off" may still wait for the TV
        self._sleep_t = QTimer(self, singleShot=True)
        self._sleep_t.timeout.connect(self._sleep_tick)
        self._warned = False
        self._dim: dict[str, int] = {}   # ip → how far its picture is dimmed
        self._tv_apps: dict[str, list[str] | None] = {}     # ip → installed launcher apps (ADB), None = loading
        self._sleep_wall = 0.0           # the same deadline by the clock on the wall
        self._sleep_due = None           # the clock's time the sleep timer's next tick is due at
        self.runner = SC.Runner(self)                        # the running scene
        self.schedule = SC.Schedule(self.runner, self.scenes)
        self._hotkeys = None
        tidy_apps(state.conf)
        state.changed.connect(self._watch_device)
        self._vol_live = ""
        if F.P.IS_LINUX:
            PK.probe_later(lambda ok: ok and self.s.bridge.call.emit(self._portal_known))
        elif F.P.IS_WIN and self._keys_wanted():
            QTimer.singleShot(0, self.restart_hotkeys)
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._quit_hotkeys)

    def _keys_wanted(self) -> bool:
        c = self.s.conf
        return bool(c.get("tv_hotkeys") or c.get("tv_media_keys") or c.get("tv_volume_keys"))

    def _portal_known(self):
        if self._keys_wanted():
            self.restart_hotkeys()

    def key(self, code: int):
        if self.s.ip:
            self.s.tv_key(code)

    @property
    def _run(self):
        return self.runner.run

    def stop_scene(self):
        self.runner.stop("остановлена вами.", note=False)

    def launch(self, app: dict, then=lambda r: None):
        """Open an app. `then`: True, it opened (the TV said so) · None, asked, the TV doesn't say ·
        a text, why it didn't."""
        s = self.s

        def sorry(text):
            s._set(last_error=text)
            then(text)
        if not s.ip:
            return sorry("ТВ не выбран. Нажмите «Найти ТВ».")
        name = app.get("name") or label_for(app.get("pkg") or "")
        if F.SV.is_sv(s.device):                              # Samsung: its own remote knows the apps
            link = app.get("link") or app.get("pkg")
            gone = s.sv.lacks(link)
            s.tv_launch(link)
            if gone:
                drop_tile(s, app)
                return then(tr("%s не установлено на ТВ.") % name)
            return then(None)
        # ADB first: it opens any installed app by its package. Over the remote protocol many TVs
        # (Google TV on Xiaomi, for one) refuse market://launch?id=… and https:// links: only an
        # app's own link (vnd.youtube.launch://, netflix://) opens there.
        link = app.get("link") or ""
        own_link = "://" in link and not link.startswith(("http://", "https://", "market://"))
        if s.adb_ok():
            tries = firetv_apps(app) if (s.device or {}).get("firetv") else [app]
            ip, ways = s.ip, [w for a in tries for w in adb_launch_args(a)]

            def work():
                for a in tries:
                    err = agent_launch(ip, a)
                    if err != "missing":
                        break
                if err in (None, "missing"):
                    return err
                for again in (False, True):                   # opening an app twice is opening it once
                    outs = []
                    for args in ways:
                        r = adb_twice(lambda: F.adb_cmd(ip, args, timeout=12))
                        outs.append((r.returncode, (r.stdout or "") + (r.stderr or "")))
                        if launch_verdict(outs[-1:]) is None:
                            return None
                    err = launch_verdict(outs)
                    if err == "missing" or again:
                        break
                    F.P.run([F._ADB, "connect", F._adb_serial(ip)], capture_output=True, timeout=8)
                return err

            def done(err, e):
                if not (e or err) or s.ip != ip:             # opened, or another TV chosen meanwhile
                    return then(True)
                if s.tv_paired and own_link:                  # ADB couldn't: the remote may still
                    s.atv.launch(ip, link)
                    then(None)
                elif err == "missing":
                    drop_tile(s, app)
                    sorry(tr("%s не установлено на ТВ.") % name)
                else:
                    sorry(tr("Не удалось открыть приложение: ") + tr(str(e or err)))
            s.bg(work, done)
            return
        if s.tv_paired and own_link:
            s.atv.launch(s.ip, link)
            return then(None)
        sorry(tr("%s открывается через ADB: «Подключение…» → шаг 3.") % name)

    def tv_apps(self, on_done) -> list[str] | None:
        """Launcher apps installed on the TV (ADB). Cached per TV; None while loading."""
        ip = self.s.ip
        if ip in self._tv_apps:
            return self._tv_apps[ip]
        self._tv_apps[ip] = None

        def work():
            r = F.adb_cmd(ip, ["shell", "cmd", "package", "query-activities", "--brief", "-a",
                               "android.intent.action.MAIN", "-c", "android.intent.category.LEANBACK_LAUNCHER"], timeout=15)
            pkgs = parse_launcher_apps(r.stdout) if r.returncode == 0 else []
            if not pkgs:
                r = F.adb_cmd(ip, ["shell", "pm", "list", "packages", "-3"], timeout=15)
                pkgs = parse_launcher_apps(r.stdout) if r.returncode == 0 else []
            return sorted(pkgs, key=lambda p: label_for(p).lower())

        def done(pkgs, e):
            self._tv_apps[ip] = pkgs or []
            if e or not pkgs:
                self._tv_apps.pop(ip, None)
            on_done(pkgs or [], e)
        self.s.bg(work, done)
        return None

    # POWER toggles, so it is sent only when the TV itself has just reported the opposite state
    # over the remote session; otherwise the one-way WAKEUP / SLEEP keys.
    def wake_box(self) -> bool:
        """The box doesn't answer (asleep, network off): Wake-on-LAN to it and to the TV it's
        plugged into, then wait for ADB and turn it on properly. False when no MAC is known."""
        import fling_keepawake as KA
        import fling_nettv as NT
        s = self.s
        ip = s.ip
        if not ip or ":" in ip:
            return False
        sent = KA.wake(s.conf, ip, s.tva.tv(), NT.wake)
        if not sent:
            s._set(last_error="FlingPort ещё не знает, как включить приставку. Включите её пультом один раз.")
            return False
        F.P.notify(tr("Включаю ТВ по сети…"))

        # a box with the paired remote and no ADB: the green dot (check_online) says it is back
        by_remote = s.tv_paired

        def work():
            return KA.wait_for(lambda: F.adb_wake_probe(ip) or (by_remote and s.online.get(ip) is True))

        def done(ok, e):
            if s.ip != ip:
                return
            if ok:
                F.P.notify(F.NT.done(tr("ТВ включён")))
                s.mark_online(ip)                       # the green dot at once
                if s.adb_ok():
                    s.bg(lambda: F.adb_cmd(ip, ["shell", "input", "keyevent", "KEYCODE_WAKEUP"], timeout=8))
                else:
                    s.atv.set_power(ip, True)
                s.changed.emit()
            else:
                s._set(last_error="ТВ не включился по сети. Включите его пультом — в следующий раз FlingPort "
                                  "сможет сам.")
        s.bg(work, done)
        return True

    def tv_on(self):
        s = self.s
        self.sleep_done = self._sleep_off = None
        if F.SV.is_sv(s.device):               # a Samsung, LG, Roku, Philips, Panasonic: its own way
            if F.SV.is_miracast(s.device):
                return False
            # a Samsung's and an LG's link is a lasting one: "ready" is "on". A Roku's and a
            # Philips's only says the last request was answered — it may be off since.
            # And a Samsung that FlingPort has just turned off takes the link from its standby.
            lasting = (s.device or {}).get("kind") in ("samsung", "webos", "viera")
            if not (s.sv.ready and lasting) or s.sv.off_lately():
                s.sv.power_on()
            return True
        if s.ip and s.online.get(s.ip) is False and not s.adb_ok():
            return self.wake_box()             # asleep with its network off: wake it over the LAN
        if s.tv_paired and s.ip:
            s.atv.set_power(s.ip, True)            # by what the TV says once the session is up
        elif s.adb_ok():
            ip = s.ip
            s.bg(lambda: F.adb_cmd(ip, ["shell", "input", "keyevent", "KEYCODE_WAKEUP"], timeout=8))
        else:
            return self.wake_box() or False    # no remote, no ADB: maybe it sleeps with the network off
        return True

    def tv_off(self, sure=False):
        """`sure`: from the sleep timer or a scene: only a TV that is known to be on (Hub.power_off)."""
        s = self.s
        if F.SV.is_sv(s.device):               # no Android TV remote and no ADB on these: their own key
            if not (s.sv.power_off(sure=True) if sure else s.sv.power_off()):
                s._set(last_error="Этот ТВ не выключается по сети.")
                return False
            return True
        if s.tv_paired and s.ip:
            s.atv.set_power(s.ip, False)
        elif s.adb_ok():
            ip = s.ip
            s.bg(lambda: F.adb_cmd(ip, ["shell", "input", "keyevent", "KEYCODE_SLEEP"], timeout=8),
                 lambda r, e: self.off_went(ip) if e is None and r is not None and r.returncode == 0 else None)
        else:
            s._set(last_error="ТВ не выключился: нет связи ни по пульту, ни по ADB.")
            return False
        return True

    # dimming needs Fling Agent 7+: a black layer over the picture
    @property
    def dim_level(self) -> int:
        return self._dim.get(self.s.ip, 0)

    def dim_is(self, ip: str, level: int):
        """What the agent on the TV itself says (the Fling Agent mini app)."""
        self._dim[ip] = level

    def set_dim(self, level: int):
        s, ip = self.s, self.s.ip
        if F.SV.is_sv(s.device):
            s._set(last_error=F.SV.ONLY_ANDROID)
            return
        import fling_widgetagent as WA                 # the "Dimming" card goes the same way
        WA.F = WA.F or F
        if not ip or not (s.adb_ok() or WA.may_connect(ip)):
            s._set(last_error="Для затемнения нужны Fling Agent на ТВ и ADB.")
            return

        def work():
            try:
                return WA.put_dim(ip, level, lambda: s.ip == ip)
            except WA.NoLayer:
                return "overlay"
            except WA.NoWay:
                return "away"
            except F.AG.AgentError:
                return "agent"

        def done(r, e=None):
            if isinstance(r, int):
                self._dim[ip] = r
            elif s.ip != ip:                                  # another TV chosen meanwhile
                return
            elif r == "overlay":
                s._set(last_error="ТВ не разрешил Fling Agent рисовать поверх приложений.")
            elif r == "away":
                s._set(last_error="ТВ не отвечает — он выключен или в другой сети.")
            else:
                s._set(last_error="Для затемнения нужны Fling Agent на ТВ и ADB.")
        s.bg(work, done)

    @property
    def sleep_left(self) -> float | None:
        return max(0.0, self.sleep_at - time.monotonic()) if self.sleep_at else None

    def set_sleep(self, minutes: int | None, quiet=False):
        """The one sleep timer: the panel's menu, scenes, actions and the "Sleep timer" mini app all set it here."""
        self.sleep_done = self._sleep_off = None
        if not minutes:
            was = self.sleep_at is not None
            self.sleep_at = self.sleep_ip = None
            self._sleep_t.stop()
            if was and not quiet:
                F.notify_send("Таймер сна отменён.")
            self.s.changed.emit()
            return
        if not self.s.ip:                         # no TV: it would turn off one chosen later
            self.s._set(last_error="ТВ не выбран. Нажмите «Найти ТВ».")
            return
        if F.SV.is_sv(self.s.device) and GR.wont_say(self.s.device):     # said now, not when the person sleeps
            self.s._set(last_error=F.SV.NT.DOESNT_SAY)
            return
        self.sleep_at = time.monotonic() + minutes * 60
        self._sleep_wall = time.time() + minutes * 60
        self.sleep_ip = self.s.ip
        self._warned = minutes <= 1
        self._arm()
        if not quiet:
            tell(F.trf("Таймер сна: ТВ выключится через {n} мин", n=minutes))
        self.s.changed.emit()

    def _arm(self):
        left = self.sleep_left
        if left is None:
            return
        wait = min(left - 60 if not self._warned and left > 60 else left, 3600)
        self._sleep_due = time.time() + wait
        self._sleep_t.start(int(wait * 1000) + 50)

    def _sleep_tick(self):
        left = self.sleep_left
        if left is None:
            return
        late = time.time() - self._sleep_due if self._sleep_due else 0
        self._sleep_due = None
        if late > SC.GRACE_S:
            # the computer slept. In the morning nobody wants the TV off by last night's timer; one
            # whose time hasn't come yet keeps to the clock (Linux doesn't count the time asleep)
            left = min(left, self._sleep_wall - time.time())
            if left < -SC.GRACE_S:
                self.set_sleep(None, quiet=True)
                F.notify_send("Таймер сна отменён: компьютер спал.")
                return
            left = max(0.0, left)
            self.sleep_at = time.monotonic() + left
        if left > 0.5:
            if not self._warned and left <= 61:
                self._warned = True
                F.notify_send("Через минуту ТВ выключится по таймеру сна.")
            self._arm()
            self.s.changed.emit()                 # the "turns off in N min" line
            return
        if self.sleep_ip != self.s.ip:            # another TV by now, and _watch_device hasn't heard of it yet
            self.set_sleep(None, quiet=True)
            F.notify_send("Таймер сна отменён: выбран другой ТВ.")
            return
        ip, self.sleep_at, self.sleep_ip = self.sleep_ip, None, None
        F.notify_send("Выключаю ТВ по таймеру сна.")
        self._sleep_off = ip, time.monotonic() + 40       # the link has 20 s to come back, the TV some to answer
        if not self.tv_off(sure=True):
            self._sleep_off = None
        self.s.changed.emit()

    def _sleep_waits(self) -> str | None:
        ip, until = self._sleep_off or (None, 0)
        return ip if time.monotonic() < until else None

    def off_went(self, ip: str | None):
        """An "off" has really gone out to this TV. Only now is there something to say of the sleep timer: a TV
        that doesn't let FlingPort in, doesn't answer or was off already was not turned off by it."""
        if ip and ip == self._sleep_waits():
            self.sleep_done, self._sleep_off = ip, None
            self.s.changed.emit()

    def not_off(self):
        """The TV doesn't say whether it is on, so "off" wasn't sent: the sleep timer has turned nothing off."""
        if self._sleep_waits():
            self._sleep_off = None
            F.notify_send(F.SV.NT.DOESNT_SAY)
            self.s.changed.emit()

    def moved(self, old: str, new: str):
        """The chosen TV got a new address from the router: still the same TV."""
        if self.sleep_ip == old:
            self.sleep_ip = new
        if self.sleep_done == old:
            self.sleep_done = new
        if self._sleep_off and self._sleep_off[0] == old:
            self._sleep_off = new, self._sleep_off[1]
        if self._run is not None and self._run.ip == old:
            self._run.ip = new

    def _watch_device(self):
        # the keyboard's volume keys are the TV's only while a TV takes them. Windows: register
        # them again (silent and cheap). Linux: the portal session stays — a new one may make
        # the desktop ask again — and hotkey() routes the keys by the state instead.
        if F.P.IS_WIN and hotkeys_supported() and self.s.conf.get("tv_volume_keys") is not None \
                and self.volume_keys_live() != getattr(self, "_vol_live", ""):
            self.restart_hotkeys()
        if self._run is not None and self.s.ip != self._run.ip:
            self.runner.stop("выбран другой ТВ.", show=False)
        if self.sleep_at and self.sleep_ip and self.s.ip != self.sleep_ip:
            self.set_sleep(None, quiet=True)
            F.notify_send("Таймер сна отменён: выбран другой ТВ.")

    def scenes(self) -> list[dict]:
        """The saved scenes that can be read: one damaged scene doesn't take the menu with it."""
        got = self.s.conf.get("scenes")
        return [dict(x, steps=[st for st in x["steps"] if isinstance(st, dict)])
                for x in (got if isinstance(got, list) else [])
                if isinstance(x, dict) and isinstance(x.get("name"), str) and x["name"]
                and isinstance(x.get("steps"), list)]

    def save_scenes(self, scenes: list[dict]):
        self.s.conf["scenes"] = scenes
        F.save_conf(self.s.conf)
        self.schedule.changed()

    def run_scene_named(self, name: str):
        name = (name or "").strip().strip('"').strip()
        for sc in self.scenes():
            if sc["name"].casefold() == name.casefold():
                return self.run_scene(sc)
        tell(F.trf("Сцена «{name}» не найдена.", name=name))

    def run_scene(self, sc: dict):
        """Every step goes to the TV the scene started on: "wait 10 min, turn off" must not turn
        off a TV chosen during the wait. Choosing another TV stops the scene."""
        return self.runner.start(sc)

    def step_text(self, st: dict) -> str:
        do = st.get("do")
        if do == "wake":
            return tr("Включить")
        if do == "off":
            return tr("Выключить")
        if do == "app":
            return tr("Открыть: ") + (st.get("name") or st.get("pkg") or st.get("link") or "?")
        if do == "volume":
            return tr("Громкость ТВ: ") + f"{step_num(st, 'pct', 20, 0, 100)}%"
        if do == "key":
            n = step_num(st, "n", 1, 1, 20)
            return tr("Кнопка: ") + tr(dict(SCENE_KEYS).get(st.get("key"), st.get("key") or "?")) + (f" ×{n}" if n > 1 else "")
        if do == "cast_tab":
            return tr("Отправить вкладку браузера")
        if do == "cast_clip":
            return tr("Отправить скопированную ссылку")
        if do == "cast":
            return tr("Отправить: ") + str(st.get("url") or "?")[:60]
        if do == "text":
            return tr("Напечатать: ") + str(st.get("text") or "")[:40]
        if do == "shot":
            return tr("Снимок экрана ТВ в «Изображения»")
        if do == "live":
            return tr("Открыть LIVE")
        if do == "wait":
            return F.trf("Подождать {n} с", n=step_num(st, "s", 1, 0, 600))
        if do == "sleep":
            return F.trf("Таймер сна: {n} мин", n=step_num(st, "min", 30, 1, 1440))
        return str(do)

    def volume_keys_live(self) -> str:
        """Which of the keyboard's volume keys go to the TV now: "" none, "volume", "all" with mute.
        Without a TV that would take them they stay the computer's own."""
        s = self.s
        if not s.conf.get("tv_volume_keys") or not s.device:
            return ""
        if s.remote_ready:
            return "all"
        if s.online.get(s.device.get("ip")) is not True:
            return ""
        return "all" if F.VK.mute_way(s) else "volume"

    def hotkey_combos(self) -> list:
        combos = []
        if self.s.conf.get("tv_hotkeys"):
            m = TvHotkeys.CAS
            combos += [(m, 0x26, "up", True), (m, 0x28, "down", True), (m, 0x25, "left", True),
                       (m, 0x27, "right", True), (m, 0x0D, "ok", False), (m, 0x08, "back", False),
                       (m, 0x24, "home", False), (m, 0x21, "vol_up", True), (m, 0x22, "vol_down", True),
                       (m, 0x20, "play_pause", False), (m, 0x23, "mute", False)]
        if self.s.conf.get("tv_media_keys"):
            combos += [(0, 0xB3, "play_pause", False), (0, 0xB0, "next", False),
                       (0, 0xB1, "prev", False), (0, 0xB2, "stop", False)]
        live = self._vol_live = self.volume_keys_live()
        if not F.P.IS_WIN and self.s.conf.get("tv_volume_keys"):
            # the portal: bound for good, "sys:" = hotkey() gives them to the computer while no TV takes them
            return combos + [(0, 0xAF, "sys:vol_up", True), (0, 0xAE, "sys:vol_down", True),
                             (0, 0xAD, "sys:mute", False)]
        if live:
            combos += [(0, 0xAF, "vol_up", True), (0, 0xAE, "vol_down", True)]
            if live == "all":
                combos.append((0, 0xAD, "mute", False))
        return combos

    def restart_hotkeys(self):
        gone = self.stop_hotkeys()
        if not hotkeys_supported():
            return
        combos = self.hotkey_combos()
        if not combos:
            return
        emit = self.s.bridge.call.emit
        if not F.P.IS_WIN:
            self._hotkeys = PK.PortalKeys(combos, lambda a: emit(lambda: self.hotkey(a)),
                                          lambda missing: emit(lambda: self._portal_bound(missing)),
                                          describe=hotkey_description, after=gone, target=lambda: self.s.ip)
            self._hotkeys.start()
            return
        self._hotkeys = TvHotkeys(combos, lambda a: emit(lambda: self.hotkey(a)))
        failed = self._hotkeys.start()
        if failed:
            self.s._set(last_error=tr("Эти сочетания уже заняты другой программой: ") + ", ".join(failed))

    def _portal_bound(self, missing):
        if missing is None:
            self.s._set(last_error=tr("Система не дала FlingPort сочетания клавиш."))
        elif missing:
            self.s._set(last_error=tr("Система не назначила эти сочетания: ") + ", ".join(missing)
                        + tr(". Их можно назначить в настройках системы."))

    def stop_hotkeys(self):
        """The portal's session closes on its own thread; the returned event says when."""
        k, self._hotkeys = self._hotkeys, None
        return k.stop() if k else None

    def _quit_hotkeys(self):
        gone = self.stop_hotkeys()
        if gone is not None:
            gone.wait(1)                 # quitting anyway: let the desktop hear the session close

    def _own_queue(self) -> bool:
        """FlingPort's own queue is what plays: Next and Previous move it (fling_mpris.look has the same rule)."""
        s = self.s
        return bool(s.device and s.media.count > 1 and s.media.phase in ("loading", "playing", "showing")
                    and (s.status or {}).get("state") in ("PLAYING", "PAUSED", "BUFFERING"))

    def hotkey(self, action: str):
        s = self.s
        self.hotkey_at = (action, time.monotonic())      # fling_smtc: Windows may tell the same press
        if action.startswith("sys:"):    # Linux: the keyboard's own volume keys, always bound
            action = action[4:]
            live = self.volume_keys_live()
            if not live or (action == "mute" and live != "all"):
                system_volume(action)
                return
        casting = s.panel == "casting"
        if action == "play_pause" and (casting or not s.remote_ready):
            s.toggle_play() if casting else None
        elif action in ("next", "prev") and self._own_queue():
            getattr(s.media, action)()
        elif action in ("next", "prev") and s.yt_live:
            s.yt_next() if action == "next" else s.yt_prev()
        elif action in ("vol_up", "vol_down") and not s.remote_ready:
            F.ACT.nudge(F, s).add(5 if action == "vol_up" else -5)    # from the TV's level, not a remembered one
        elif action in ("vol_up", "vol_down"):
            try:
                F.ACT.steps(F, s).add(1 if action == "vol_up" else -1)    # one after another: a wheel is fast
            except F.ACT.Bad:
                pass                                                      # a stuck key: the rest is dropped
        elif action in K and (s.remote_ready or action == "mute" and F.VK.mute_way(s)):
            s.tv_key(K[action])


class TvHotkeys:
    """Windows RegisterHotKey for several keys on one private message-loop thread (not a
    keyboard hook: Windows hands us only these combinations)."""
    MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 1, 2, 4, 0x4000
    CAS = MOD_CONTROL | MOD_ALT | MOD_SHIFT
    NAMES = {0x26: "↑", 0x28: "↓", 0x25: "←", 0x27: "→", 0x0D: "Enter", 0x08: "Backspace", 0x24: "Home",
             0x21: "Page Up", 0x22: "Page Down", 0x20: "Space", 0x23: "End", 0xB3: "Play/Pause",
             0xB0: "Next", 0xB1: "Previous", 0xB2: "Stop",
             0xAF: "Volume Up", 0xAE: "Volume Down", 0xAD: "Mute"}

    def __init__(self, combos, on_action):
        self.combos, self.on_action = combos, on_action
        self._tid = None
        self._failed: list[str] = []
        self._ready = threading.Event()

    def start(self) -> list[str]:
        self._thread = threading.Thread(target=self._loop, daemon=True, name="fling-tv-keys")
        self._thread.start()
        self._ready.wait(2)
        return self._failed

    def _loop(self):
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        self._tid = kernel32.GetCurrentThreadId()
        ids = {}
        for i, (mods, vk, action, repeat) in enumerate(self.combos, start=100):
            if user32.RegisterHotKey(None, i, mods | (0 if repeat else self.MOD_NOREPEAT), vk):
                ids[i] = action
            else:
                self._failed.append(("Ctrl+Alt+Shift+" if mods else "") + self.NAMES.get(vk, hex(vk)))
        self._ready.set()
        msg = wintypes.MSG()
        while ids and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312 and msg.wParam in ids:      # WM_HOTKEY
                try:
                    self.on_action(ids[msg.wParam])
                except Exception as e:
                    print("tv keys:", e, flush=True)
        for i in ids:
            user32.UnregisterHotKey(None, i)

    def stop(self):
        if self._tid:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)    # WM_QUIT
            self._thread.join(1)          # its keys are free again before a new set registers them


def hotkeys_supported() -> bool:
    """System-wide TV keys: Windows always, Linux only with the desktop portal for them."""
    return F.P.IS_WIN or (F.P.IS_LINUX and PK.known() is True)


def system_volume(action: str):
    """Linux: a volume key the portal took while no TV wants it goes to the computer's sound
    (PipeWire's wpctl, else PulseAudio's pactl). Never waits for them."""
    import shutil
    if shutil.which("wpctl"):
        sink = "@DEFAULT_AUDIO_SINK@"
        cmd = {"vol_up": ["wpctl", "set-volume", "-l", "1.0", sink, "5%+"],
               "vol_down": ["wpctl", "set-volume", sink, "5%-"],
               "mute": ["wpctl", "set-mute", sink, "toggle"]}.get(action)
    elif shutil.which("pactl"):
        sink = "@DEFAULT_SINK@"
        cmd = {"vol_up": ["pactl", "set-sink-volume", sink, "+5%"],
               "vol_down": ["pactl", "set-sink-volume", sink, "-5%"],
               "mute": ["pactl", "set-sink-mute", sink, "toggle"]}.get(action)
    else:
        cmd = None
    if not cmd:
        return
    try:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        print("system volume:", e, flush=True)


def hotkey_description(action: str) -> str:
    action = action.rsplit(":", 1)[-1]
    label = dict(SCENE_KEYS).get(action, action)
    return tr("Пульт ТВ: ") + tr(label)


def controller(state) -> Remote:
    rx = getattr(state, "rx", None)
    if rx is None:
        rx = state.rx = Remote(state)
    return rx


SCENE_KEYS = (("home", "Домой"), ("back", "Назад"), ("ok", "OK"),
              ("up", "Вверх"), ("down", "Вниз"), ("left", "Влево"), ("right", "Вправо"),
              ("play_pause", "Пауза / Играть"), ("stop", "Стоп"), ("next", "Следующее"), ("prev", "Предыдущее"),
              ("vol_up", "Громче"), ("vol_down", "Тише"), ("mute", "Без звука"),
              ("captions", "Субтитры"), ("info", "Сведения"), ("input", "Источник"), ("settings", "Настройки ТВ"))


SCENE_LINK_MAX = 2000


def step_num(st: dict, key: str, default: int, lo: int, hi: int) -> int:
    """A number of a saved step, inside its limits; the default when it isn't one."""
    try:
        return max(lo, min(hi, int(float(st.get(key, default)))))
    except (TypeError, ValueError, OverflowError):
        return default


def scene_link_ok(url) -> bool:
    """A scene casts only a web link of a sane length."""
    return isinstance(url, str) and url.startswith(("http://", "https://")) and len(url) <= SCENE_LINK_MAX


def scene_templates(state) -> list[dict]:
    """Ready-made scenes for work at a computer: each opens in the editor, nothing is saved or
    run until the person says so. Only what FlingPort already does by hand, in one go."""
    apps = fav_apps(state)
    app = next((a for a in apps if a.get("pkg") == state.tv_app), apps[0] if apps else None)
    check = [{"do": "wake"}]
    if app:
        check.append({"do": "app", **{k: app[k] for k in ("name", "link", "pkg") if app.get(k)}})
    check += [{"do": "wait", "s": 5}, {"do": "shot"}]
    return [
        {"name": tr("Отправить вкладку браузера"), "steps": [{"do": "wake"}, {"do": "cast_tab"}, {"do": "volume", "pct": 15}]},
        {"name": tr("Отправить скопированную ссылку"), "steps": [{"do": "wake"}, {"do": "cast_clip"}]},
        {"name": tr("Снимок экрана"), "steps": [{"do": "shot"}]},
        {"name": tr("Проверка приложения"), "steps": check},
        {"name": tr("Открыть LIVE"), "steps": [{"do": "wake"}, {"do": "live"}]},
        {"name": tr("Конец работы"), "steps": [{"do": "key", "key": "home"}, {"do": "wait", "s": 1}, {"do": "off"}]},
    ]


# ---- menus (panel "⋯" and the tray)

DIM_CHOICES = (0, 20, 40, 60, 80)


class PagedMenu(QMenu):
    """A menu that turns its pages in place: a line that leads further ("Сцены ›", "‹ Назад", a
    switch) fills the same open menu again. Closing it and opening the next one flashed, and on
    Windows the panel saw a click outside itself in between. `fill(menu, page, go)` draws a page."""
    def __init__(self, parent, fill, page="main"):
        super().__init__(parent)
        self._fill, self._next = fill, None
        self.show_page(page)

    def show_page(self, page):
        self.clear()
        self._fill(self, page, lambda p: setattr(self, "_next", p))
        if self.isVisible():
            self.resize(self.width(), self.sizeHint().height())
            # a longer or wider list than the one the menu was placed with: still all on the screen
            full, g = self.screen().geometry(), self.geometry()
            self.move(max(full.left(), min(g.x(), full.right() + 1 - g.width())),
                      max(full.top(), min(g.y(), full.bottom() + 1 - g.height())))

    def _turn(self, a) -> bool:
        """Run a line that leads to another page here, the menu staying open."""
        if a is None or not a.isEnabled() or not a.property("stay"):
            return False
        self._next = None
        a.trigger()
        if self._next is not None:
            self.show_page(self._next)
        return True

    def mouseReleaseEvent(self, e):
        if not self._turn(self.actionAt(e.position().toPoint())):
            super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self._turn(self.activeAction()):
            return
        super().keyPressEvent(e)


def stay(a):
    """Mark a menu line that leads to another page of the same menu (PagedMenu)."""
    a.setProperty("stay", True)
    return a


def names_answer(conf: dict, on: bool) -> None:
    conf[F.AUI.WA.ANSWERS] = dict(F.AUI.WA.answers(conf))    # up to 1.1.0 this answer was Fling Agent's as well
    conf["tv_helper"] = "yes" if on else "no"
    F.save_conf(conf)


def fill_more_menu(m: QMenu, state, panel, page="main", go=None):
    """"Ещё", one flat list at a time: a line that leads further ("Сцены ›") opens its own list in
    the same place, with "‹ Назад" on top, instead of menus over menus. `go(page)`: that list next."""
    rx = controller(state)
    go = go or (lambda page: None)
    m.setToolTipsVisible(True)

    def head(text):                                  # a quiet line that isn't a command
        act(m, tr(text)).setEnabled(False)

    def door(text, page, now=""):                    # the state now; the arrow at the right edge
        stay(act(m, tr(text) + (": " + now if now else ""), lambda: go(page), arrow=True))

    if page not in ("main", "keys"):                 # "keys" is a list of the panel's "Меню": its own way back
        stay(act(m, "‹  " + tr("Назад"), lambda: go({"scene_edit": "scenes", "dim_hours": "dim"}.get(page, "main"))))
        m.addSeparator()
    if page == "main":
        # only what the panel doesn't show already: Power turns the TV on and off by itself, and a
        # running sleep timer has its own line there, with the time left and "Отменить"
        door("Сцены", "scenes")
        door("Таймер сна", "sleep")
        door("Затемнение", "dim", f"{rx.dim_level} %" if rx.dim_level else "")
        if len(state.devices) > 1:
            act(m, tr("Несколько ТВ") + "…", lambda: GR.open_window(state, panel))
    elif page == "scenes":
        scenes = rx.scenes()
        if scenes:
            for sc in scenes:
                at = SC.at_of(sc)                    # its time stands where a shortcut would
                act(m, sc["name"].replace("&", "&&") + ("\t" + at if at else ""), lambda sc=sc: rx.run_scene(sc))
            m.addSeparator()
            door("Изменить", "scene_edit")
        else:
            head("Несколько действий одной кнопкой")
        act(m, tr("Новая сцена…"), lambda: open_scene_editor(state, panel, None))
        m.addSeparator()
        head("Готовые сцены")
        for t in scene_templates(state):
            act(m, t["name"], lambda t=t: open_scene_editor(state, panel, None, t))
    elif page == "scene_edit":
        for i, sc in enumerate(rx.scenes()):
            act(m, sc["name"].replace("&", "&&"), lambda i=i: open_scene_editor(state, panel, i))
    elif page == "sleep":
        head("Выключить ТВ через")
        for mins in SLEEP_CHOICES:
            act(m, F.trf("{n} мин", n=mins), lambda n=mins: rx.set_sleep(n))
    elif page == "dim" and _no_agent(state):
        AUI, st = F.AUI, _no_agent(state)
        w = QLabel()
        words = [tr(AUI.FOR_DIM), AUI.lines()]
        F.set_verbatim(w, "\n".join(words + ([tr(AUI.NEEDS_ADB)] if st == "noadb" else [])))
        w.setTextFormat(Qt.TextFormat.PlainText)
        w.setWordWrap(True)
        w.setFont(F.font(11.5))
        w.setFixedWidth(270)
        w.setContentsMargins(12, 4, 12, 6)
        w.setStyleSheet(f"color:{F.Theme.css(F.T.fg_a(0.8))};background:transparent")
        if F.LANG == "ar":
            w.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute)
        w.setFixedHeight(w.heightForWidth(270))
        a = QWidgetAction(m)
        a.setDefaultWidget(w)
        a.setEnabled(False)
        m.addAction(a)
        go_on = act(m, tr({"noadb": "Подключить ADB", "old": AUI.UPDATE}.get(st, AUI.INSTALL)),
                    panel.open_setup if st == "noadb" else lambda: AUI.install(state))
        go_on.setToolTip(w.text())
    elif page == "dim":
        head("Темнее картинка, не подсветка")
        steps = {}
        for pct in DIM_CHOICES:
            a = act(m, tr("Выкл.") if pct == 0 else f"{pct} %", lambda p=pct: rx.set_dim(p))
            a.setCheckable(True)
            a.setChecked(rx.dim_level == pct)
            steps[pct] = a
        if F.AUI.WA.info(state):                         # a TV the agent could be on
            import fling_cardnative as CN
            CN.F, CN.U = F, F.WG
            CN.MenuHours(state, m, QWidgetAction(m), told=lambda: [a.setChecked(rx.dim_level == pct) for pct, a in steps.items()])
    elif page == "dim_hours":
        import fling_cardnative as CN
        CN.MenuHours(state, m, QWidgetAction(m), opened=True)
    elif page == "keys":
        _hotkey_items(m, state, lambda: go("keys"))  # a switch: the list stays, with its new state


def _no_agent(state) -> str:
    """Why this TV can't be dimmed now: "missing", "old" or "noadb"; "" when it can, or isn't known yet."""
    d = F.AUI.WA.info(state)
    if not d or d["dims"] or d["busy"]:
        return ""
    st = "noadb" if d["state"] == "asking" else d["state"]
    return st if st in ("missing", "noadb") or st == "old" and (d["code"] or 0) < F.AUI.WA.DIMS_FROM else ""


def _hotkey_items(m: QMenu, state, after=lambda: None):
    if hotkeys_supported():
        for key, title, tip in (
                ("tv_hotkeys", "Клавиши пульта в любой программе",
                 "Ctrl+Alt+Shift и стрелки, Enter, Backspace, Home — пульт; Page Up / Page Down — громкость; "
                 "Пробел — пауза; End — без звука."),
                ("tv_media_keys", "Медиаклавиши управляют ТВ",
                 "«Пауза / Играть», «Следующий», «Предыдущий» и «Стоп» — для ТВ, а не для плееров на компьютере."),
                ("tv_volume_keys", "Клавиши громкости управляют ТВ",
                 "Пока ТВ на связи, клавиши громкости меняют звук ТВ, а не компьютера.")):
            a = stay(act(m, tr(title), lambda k=key: (_toggle_conf(state, k), after())))
            a.setCheckable(True); a.setChecked(bool(state.conf.get(key)))
            a.setToolTip(tr(tip))
    elif F.P.IS_LINUX:                               # neither Plasma 6 nor GNOME 48, or no PyGObject
        for text in ("Этот рабочий стол не даёт программам общих клавиш.", "Назначьте их сами в настройках клавиатуры:",
                     "{0} do up · {0} do ok · {0} volume +2".format(F.P.desktop_id())):
            act(m, tr(text)).setEnabled(False)


def _toggle_conf(state, key):
    state.conf[key] = not state.conf.get(key)
    F.save_conf(state.conf)
    controller(state).restart_hotkeys()


MORE_W = 112                     # px: the widest "More" that leaves the TV's app its place beside it


def more_button(panel) -> QPushButton:
    """"More ▾" beside Power, a key like the remote's own: what the TV does by itself (scenes, the
    sleep timer, dimming), nothing the panel shows already. One list at a time, in the panel's own width."""
    b = F.KeyPill(pad="padding:0 11px;")
    b.setFont(F.font(12, QFont.Weight.DemiBold))
    b.setFixedHeight(32)
    b.setIconSize(QSize(16, 16))
    word = tr("Ещё")
    looks = []                              # (width, font, px at both sides): the usual one, then a smaller one
    for px, pad in ((12, 11), (11, 4)):
        f = F.font(px, QFont.Weight.DemiBold)
        looks.append((QFontMetrics(f).horizontalAdvance(word + " ▾") + 2 * pad, f, pad))

    def fit(room: int):
        """Its word where `room` px allow, else drawn dots ("⋯" in a font is a speck)."""
        look = next((x for x in looks if x[0] <= min(room, MORE_W)), None)
        if look is not b.look or b.maximumWidth() > MORE_W:
            b.look = look
            b.setText(word + " ▾" if look else "")
            b.setIcon(QIcon() if look else F.glyph("more", 16))
            if look:
                b.setFont(look[1])
                b._pad = f"padding:0 {look[2]}px;"
                b._css()
            b.setFixedWidth(look[0] if look else 32)
    b.look = None
    fit(MORE_W)
    b.fit = fit
    b.setToolTip("Сцены, таймер сна, затемнение")
    b.setAccessibleName(word + ": " + tr("Сцены, таймер сна, затемнение"))

    def show():
        m = PagedMenu(b.window(), lambda m, page, go: fill_more_menu(m, panel.state, panel, page, go))
        # as wide as the panel's own rows, inside the panel: it covers nothing else
        left = panel.body.mapToGlobal(QPoint(11, 0)).x()
        m.setFixedWidth(max(m.sizeHint().width(), panel.body.width() - 22))
        m.exec(QPoint(left, b.mapToGlobal(b.rect().bottomLeft()).y() + 4))
        m.deleteLater()
    b.clicked.connect(show)
    return b


class SleepRow(QWidget):
    """What the TV is about to do by itself, under the remote header: "Turns off in 25 min [Cancel]",
    and above it the running scene: "Scene “Movie night”: step 2 of 4 [Stop]"."""

    def __init__(self, state):
        super().__init__()
        self.s = state
        v = QVBoxLayout(self); v.setContentsMargins(F.EDGE_KEY, 0, F.EDGE_KEY, 6); v.setSpacing(4)
        self.scene_row, self.scene_text = self._line("play", "Остановить", lambda: controller(state).stop_scene())
        self.row, self.text = self._line("moon", "Отменить", lambda: controller(state).set_sleep(None))
        v.addWidget(self.scene_row)
        v.addWidget(self.row)
        self.hide()

    def _line(self, sign: str, word: str, stop):
        row = QWidget()
        row.setObjectName("sleeprow")
        row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row.setStyleSheet(f"QWidget#sleeprow{{background:{F.Theme.css(F.T.acc_a(0.12))};border-radius:6px}}")
        h = QHBoxLayout(row); h.setContentsMargins(8, 3, 4, 3); h.setSpacing(6)
        drawn = icon if sign == "moon" else F.glyph
        pic = QLabel(); pic.setPixmap(drawn(sign, 12, F.T.accent).pixmap(12, 12)); pic.setFixedSize(12, 12)
        text = F.OneLine(10.5, F.T.accent, QFont.Weight.DemiBold, plain=True)      # whole translated lines (trf)
        cancel = QPushButton()
        cancel.setText(word)
        cancel.setFont(F.font(10.5, QFont.Weight.DemiBold))
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        cancel.setFixedHeight(22)
        cancel.setStyleSheet(
            f"QPushButton{{border:none;border-radius:5px;padding:0 8px;color:{F.Theme.css(F.T.accent)};"
            f"background:{F.Theme.css(F.T.fg_a(0.07))}}}")
        F.Wash(cancel, F.T.acc_a(0.22), 5)
        cancel.clicked.connect(stop)
        h.addWidget(pic, 0, Qt.AlignmentFlag.AlignVCenter); h.addWidget(text, 1); h.addWidget(cancel)
        return row, text

    def sync(self):
        rx = controller(self.s)
        left, scene = rx.sleep_left, rx.runner.line()
        if scene:
            # too long for the row: the step first, so that only the scene's own name is cut
            st = rx.runner.status()
            self.scene_text.setText(scene, (f"{st['step']}/{st['steps']} · {st['name']}",))
        if left is not None:
            n = max(1, math.ceil(left / 60 - 0.001))         # 7200.0000001 s is 120 min, not 121
            self.text.setText(F.trf("Выключится через {n} мин", n=n), (F.trf("Выкл. через {n} мин", n=n), F.trf("{n} мин", n=n)))
        self.scene_row.setVisible(bool(scene))
        here = left is not None and not F.WG.sleep_told(self.s)      # an open card shows the same clock
        self.row.setVisible(here)
        self.setVisible(bool(scene) or here)


# ---- the favourite-apps grid
# The tiles above the remote, as on the phone: each TV has its own, by default the apps it really
# has (well-known first). Names and icons come from FlingPort's helper on the TV (fling_tvicons).

AUTO_APPS = 8                      # tiles FlingPort makes by itself
LIST_RETRY_S = 20                  # a failed read of the TV's apps is tried again this much later
_ICONS: dict = {}                  # (package, pixels, icons version) → QIcon


def saved_apps(s) -> list[dict] | None:
    """The tiles the person (or FlingPort, once) chose for this TV; None: nothing chosen yet."""
    got = ((s.conf.get("tv_prefs") or {}).get(tv_id(s)) or {}).get("apps")
    return one_each(got) if isinstance(got, list) else None


def tile_name(a: dict) -> str:
    pkg = a.get("pkg") or ""
    made = label_for(pkg) if pkg else ""
    name = a.get("name") or made
    own = TI.label(pkg)
    return own if own and name == made else name     # a name made from the package → the TV's own


def tile_icon(pkg: str | None, size: int = 16) -> QIcon | None:
    """The app's icon from the TV, corners rounded like a launcher icon; None when not read yet."""
    path = TI.icon_file(pkg)
    if not path:
        return None
    key = (pkg, size, TI.version)
    if key not in _ICONS:
        src = QPixmap(path)
        if src.isNull():
            return None
        dpr = _dpr()
        px = max(1, int(size * dpr))
        src = src.scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        pm = QPixmap(px, px)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, px, px), px * 0.22, px * 0.22)
        p.setClipPath(clip)
        p.drawPixmap((px - src.width()) // 2, (px - src.height()) // 2, src)
        p.end()
        pm.setDevicePixelRatio(dpr)
        _ICONS[key] = QIcon(pm)
    return _ICONS[key]


class Tile(QPushButton):
    """One app: a click opens it on the TV; a long press (or a drag while arranging) moves it."""
    HOLD_MS = 450

    def __init__(self, grid, index: int, app: dict):
        super().__init__()
        self.grid, self.index, self.app = grid, index, app
        self.pkg = app.get("pkg")
        self.name = tile_name(app)
        self.setFixedHeight(grid.tile_h)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        ic = tile_icon(self.pkg)
        self.has_icon = ic is not None
        if ic is not None:
            self.setIcon(ic)
            self.setIconSize(QSize(16, 16))
        self._active = self._target = self._lifted = False
        self._press = None
        self._moved = False
        self._hold = QTimer(self, singleShot=True, interval=self.HOLD_MS)
        self._hold.timeout.connect(self._held)
        self._tint = F.Tint(self)
        self.badge = QPushButton(self)                      # take the tile off: only while arranging
        self.badge.setIcon(F.glyph("close", 8, QColor("white"), 2.2))   # drawn: the ✕ character costs a font search
        self.badge.setIconSize(QSize(8, 8))
        self.badge.setFixedSize(14, 14)
        self.badge.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.badge.setStyleSheet(f"QPushButton{{border:none;border-radius:7px;color:white;background:{F.Theme.css(F.T.red_fill)}}}")
        self.badge.setToolTip(tr("Убрать"))
        self.badge.clicked.connect(lambda: grid._remove(self.index))
        self.badge.setVisible(grid.edit)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: grid._chip_menu(self.index, self.mapToGlobal(pos)))
        self._opened = 0.0
        self.clicked.connect(self._open)
        self._paint()
        self._tip()

    def _open(self):
        now = time.monotonic()                   # a double click, out of habit: the app once
        if now - self._opened > QApplication.doubleClickInterval() / 1000:
            self._opened = now
            controller(self.grid.s).launch(self.app)

    def _tip(self):
        self.setToolTip(self.name + "\n" + (tr("Перетащите плитку, чтобы переставить") if self.grid.edit
                                           else tr("Щелчок — открыть на ТВ, долгое нажатие — изменить")))

    def set_active(self, a: bool):
        if a != self._active:
            self._active = a
            self._paint()

    def mark(self, target=False, lifted=False):
        if (target, lifted) != (self._target, self._lifted):
            self._target, self._lifted = target, lifted
            self._paint()

    def _paint(self):
        on = self._active or self._target
        self.setFont(F.font(10.5, QFont.Weight.DemiBold if on else QFont.Weight.Normal))
        pad = "padding:0 4px;text-align:left;" if self.has_icon else ""
        st = f"QPushButton{{border:none;border-radius:6px;{pad}background:transparent}}"   # the rest: paintEvent
        if st != getattr(self, "_st", None):         # a new style sheet re-styles the tile: only on a change
            self._st = st
            self.setStyleSheet(st)
        self._elide()

    def _elide(self):
        room = self.width() - (30 if self.has_icon else 10) - (10 if self.grid.edit else 0)   # the ✕ badge
        fm = QFontMetrics(self.font())
        QPushButton.setText(self, fm.elidedText(self.name, Qt.TextElideMode.ElideRight, max(room, 20)))

    def paintEvent(self, e):
        T = F.T
        if self._target or self.isDown():
            bg, fg, hv = T.primary, T.on_primary, T.primary
        elif self._active:
            bg, fg = T.primary_container, T.on_primary_container
            hv = F.Theme.mix(bg, fg, 0.10)
        else:
            bg, fg, hv = T.tonal, T.on_tonal, T.tonal_hover
        bg, fg = self._tint.colors(bg, fg, hv, self.isEnabled())
        if self._lifted:
            fg = T.fg_a(0.35)
        elif not self.isEnabled():
            fg = QColor(fg); fg.setAlphaF(0.4)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(self.rect()), 6, 6)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        opt.palette.setColor(QPalette.ColorRole.ButtonText, fg)
        self.style().drawControl(QStyle.ControlElement.CE_PushButton, opt, p, self)
        p.end()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.badge.move(self.width() - self.badge.width(), 0)
        self._elide()

    def _held(self):
        if self._press is not None:
            self._moved = True                    # no launch on release
            self.grid.set_edit(True)
            self.grid._drag_over(self.index, self.mapToGlobal(self._press))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press, self._moved = e.position().toPoint(), False
            if not self.grid.edit:
                self._hold.start()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._press is not None:
            far = (e.position().toPoint() - self._press).manhattanLength() >= QApplication.startDragDistance()
            if self.grid.edit and (far or self._moved):
                self._moved = True
                self.grid._drag_over(self.index, e.globalPosition().toPoint())
                return
            if far:
                self._hold.stop()                 # the pointer left: not a long press
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._hold.stop()
        pressed, self._press = self._press is not None, None
        quiet = pressed and (self._moved or self.grid.edit)      # arranging: nothing opens on the TV
        if quiet:
            self.blockSignals(True)
        super().mouseReleaseEvent(e)
        if quiet:
            self.blockSignals(False)
            if self._moved:
                self.grid._drop(self.index, e.globalPosition().toPoint())
        self._moved = False


class AppGrid(QWidget):
    """The app tiles of the remote: this TV's own, plus a "+" tile."""

    def __init__(self, state, panel):
        super().__init__()
        self.s, self.panel = state, panel
        self.edit = False
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 6, 12, 6)      # the same 10 px to the block above and to the one below
        v.setSpacing(4)
        self.grid = QGridLayout()
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(4)
        v.addLayout(self.grid)

        def link(text, on, accent=False, last=False):       # `last`: its word ends where the panel's others do
            b = QPushButton(); b.setText(text)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(F.font(10.5, QFont.Weight.DemiBold if accent else QFont.Weight.Normal))
            b.setFixedHeight(24)
            b.setStyleSheet(f"QPushButton{{border:none;background:transparent;padding:0 {2 if last else 6}px 0 6px;"
                            f"color:{F.Theme.css(F.T.accent if accent else F.T.fg_a(0.7))}}}"
                            f"QPushButton:hover{{color:{F.Theme.css(F.T.accent)}}}")
            b.clicked.connect(on)
            return b

        # while arranging: what to do, back to FlingPort's own choice, done
        self.bar = QWidget()
        bl = QHBoxLayout(self.bar)
        bl.setContentsMargins(F.EDGE_TEXT - F.EDGE_KEY, 0, 0, 0)
        bl.setSpacing(2)
        hint = F.OneLine(10, F.T.fg_a(0.7))                    # cut in the middle of a word on a narrow panel
        hint.setText("Перетащите плитку, чтобы переставить")
        bl.addWidget(hint, 1)
        bl.addWidget(link(tr("По умолчанию"), self._reset))
        bl.addWidget(link(tr("Готово"), lambda: self.set_edit(False), accent=True, last=True))
        self.bar.setVisible(False)
        v.addWidget(self.bar)

        # Fling Agent: offered once for each TV, nothing goes onto the TV before that
        self.ask = F.AUI.Box(state, "offer")
        self.ask.setVisible(False)
        v.addWidget(self.ask)

        self.chips: list = []
        self.plus = None
        self.per_row = 0                  # tiles per row from the panel layout; 0: as below
        self.tile_h = 24
        self._key = None
        self._active = object()
        self._listed: set = set()         # TVs whose app list was read in this run
        self._list_wait: dict = {}        # ip → not before this time: the last read failed
        self._installed: dict = {}        # ip → every package on that TV (for "+")
        self._icons_asked: set = set()
        self.sync()

    def _fit_cols(self, apps) -> int:
        """As many tiles in a row as leave every name whole: four at most, two at least."""
        fm = QFontMetrics(F.font(10.5, QFont.Weight.DemiBold))
        need = max((fm.horizontalAdvance(tile_name(a)) + (32 if TI.icon_file(a.get("pkg")) else 12) for a in apps), default=0)
        room = getattr(self.panel, "body_w", 316) - 24
        most = 3 if any(TI.icon_file(a.get("pkg")) for a in apps) else 4
        return next((n for n in range(most, 2, -1) if (room - 4 * (n - 1)) / n >= need), 2)

    def _build(self, apps):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)        # gone from the panel now, freed on the next loop turn
                w.deleteLater()
        self.chips = []
        cols = self.per_row or self._fit_cols(apps)
        for c in range(max(cols, self.grid.columnCount(), 4)):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)
        for i, a in enumerate(apps):
            ch = Tile(self, i, a)
            self.chips.append(ch)
            self.grid.addWidget(ch, i // cols, i % cols)
        plus = F.Chip("" if apps else " " + tr("Добавить приложения на панель"), lambda: None)
        plus.setIcon(icon("plus", 12, F.T.on_tonal))
        plus.setIconSize(QSize(12, 12))
        plus.setFixedHeight(self.tile_h)
        plus.setToolTip(tr("Добавить приложение"))
        plus.clicked.disconnect()
        plus.clicked.connect(lambda: self._add_menu(plus.mapToGlobal(plus.rect().bottomLeft())))
        self.plus = plus
        n = len(apps)
        if not n:                                     # no tile yet: the offer in words, the row wide
            self.grid.addWidget(plus, 0, 0, 1, cols)
        elif n < MAX_APPS:
            self.grid.addWidget(plus, n // cols, n % cols)
        else:
            plus.setParent(self)
            plus.hide()
        for i in range(self.grid.count()):            # now: Qt shows them a loop turn later, and the panel grew twice
            self.grid.itemAt(i).widget().show()
        self._active = object()

    def sync(self):
        s = self.s
        if self.edit and not self.panel.isVisible():
            self.set_edit(False, place=False)                # the panel was closed while arranging
        apps = fav_apps(s)
        key = (tv_id(s), TI.version, tuple((a.get("name"), a.get("pkg"), a.get("link")) for a in apps),
               getattr(self.panel, "body_w", 0))          # a panel of another width: the tiles are counted again
        if key != self._key:
            self._key = key
            self._build(apps)
        if self._active != s.tv_app:
            self._active = s.tv_app
            for ch in self.chips:
                ch.set_active(bool(ch.pkg) and ch.pkg == s.tv_app)
        adb = s.adb_ok()
        offers = getattr(self.panel, "offers", None)             # the pinned remote offers nothing
        ask = offers is not None and offers.shows("agent")       # one offer at a time (fling_offers)
        if ask:
            self.ask.sync()
            self.ask.fit(getattr(self.panel, "body_w", 316) - 2 * F.EDGE_KEY)
        if ask != self.ask.isVisibleTo(self):
            self.ask.setVisible(ask)
        if adb and self.panel.isVisible():
            self._read_tv()
            self._want_icons(apps)

    def set_layout(self, per_row: int, tile_h: int = 24):
        """Tiles per row (0: FlingPort picks) and the tile height, from the panel layout."""
        if (per_row, tile_h) != (self.per_row, self.tile_h):
            self.per_row, self.tile_h = per_row, tile_h
            self._key = None
            self.sync()

    def set_edit(self, on: bool, place=True):
        if on == self.edit:
            return
        self.edit = on
        self.bar.setVisible(on)
        for ch in self.chips:
            ch.badge.setVisible(on)
            ch.mark()
            ch._elide()
            ch._tip()
        if place and self.panel.isVisible():
            QTimer.singleShot(0, self.panel.place)           # the panel grows / shrinks by one line

    def _read_tv(self):
        """Once per TV and run, over ADB: the TV's launcher apps (with names and icons when the
        helper may run) and every installed package. Nothing chosen yet → FlingPort's own tiles;
        tiles of apps the TV no longer has go. A short or failed answer changes nothing."""
        s, ip = self.s, self.s.ip
        if not ip or ip in self._listed or time.monotonic() < self._list_wait.get(ip, 0):
            return
        self._listed.add(ip)
        helper = TI.allowed(s.conf) and TI.available()
        mine = [a["pkg"] for a in saved_apps(s) or () if PKG_RE.fullmatch(a.get("pkg") or "")]

        def there(pkg) -> bool:
            """Asked by itself before its tile goes: a list cut short must not take the person's tiles."""
            r = F.adb_cmd(ip, ["shell", "pm", "path", pkg], timeout=15)
            if (r.stdout or "").strip().startswith("package:"):
                return True
            if (r.stderr or "").strip() or r.returncode not in (0, 1):
                raise OSError("no answer about a package")
            return False

        def work():
            r = F.adb_cmd(ip, ["shell", "pm", "list", "packages"], timeout=15)
            installed = {l.strip()[8:] for l in (r.stdout or "").splitlines() if l.strip().startswith("package:")}
            if r.returncode != 0 or len(installed) < 10:
                raise OSError("no package list")
            installed |= {p for p in mine if any(q in installed or there(q) for q in (p, *FIRETV_PKGS.get(p, ())))}
            listed = []
            if helper:
                try:
                    listed = TI.all_apps(F.adb_cmd, ip)       # the helper: names and icons too
                except Exception as e:
                    print("tv icons:", repr(e), flush=True)
            q = F.adb_cmd(ip, ["shell", "cmd", "package", "query-activities", "--brief", "-a",
                               "android.intent.action.MAIN", "-c", "android.intent.category.LEANBACK_LAUNCHER"], timeout=15)
            tv = parse_launcher_apps(q.stdout) if q.returncode == 0 else []
            if tv:                                            # the TV launcher's own list: only those become tiles
                listed = [p for p in listed if p in tv] + [p for p in tv if p not in listed]
            return installed, [p for p in listed if p in installed and p not in _HIDDEN]

        def done(r, e):
            if e or not r:
                self._listed.discard(ip)                     # the TV was asleep: again in a while
                self._list_wait[ip] = time.monotonic() + LIST_RETRY_S
                return
            installed, have = r
            self._installed[ip] = have
            if ip != s.ip:
                return
            chosen = saved_apps(s)
            if chosen is not None:
                kept = [a for a in chosen if not a.get("pkg") or a["pkg"] in installed
                        or not PKG_RE.fullmatch(a["pkg"])]
                if len(kept) != len(chosen):
                    set_fav_apps(s, kept)
                else:
                    s.changed.emit()                         # the names and icons that just came
                return
            if not have:
                return
            links = {p: l for _, l, p in F.TV_APPS}
            order = [p for _, _, p in F.TV_APPS if p in have]                 # well-known first
            order += [p for p in KNOWN_APPS if p in have and p not in order]
            order += sorted((p for p in have if p not in order), key=lambda p: (TI.label(p) or label_for(p)).lower())
            set_fav_apps(s, [{"name": label_for(p), "pkg": p, "link": links.get(p, "")} for p in order[:AUTO_APPS]])
        s.bg(work, done)

    def _want_icons(self, apps):
        """Icons of the tiles the helper hasn't read yet: once per set of missing ones."""
        s, ip = self.s, self.s.ip
        if not ip or not TI.allowed(s.conf) or not TI.available():
            return
        need = TI.missing(a.get("pkg") for a in apps)
        mark = (ip, tuple(need))
        if not need or mark in self._icons_asked or time.monotonic() < self._list_wait.get(mark, 0):
            return
        self._icons_asked.add(mark)

        def done(got, e):
            if e:
                self._icons_asked.discard(mark)              # the TV was asleep: try again later
                self._list_wait[mark] = time.monotonic() + LIST_RETRY_S
                print("tv icons:", repr(e), flush=True)
            elif got:
                s.changed.emit()
        s.bg(lambda: TI.fetch(F.adb_cmd, ip, need), done)

    def names_from_tv(self, on: bool):
        """The apps' own names and icons, read on the TV (fling_tvicons): yes or no."""
        names_answer(self.s.conf, on)
        self._listed.clear()                                 # read the TVs again, with the helper this time
        self._icons_asked.clear()
        self.s.changed.emit()

    def _tile_at(self, gpos):
        for ch in self.chips:
            if ch.rect().contains(ch.mapFromGlobal(gpos)):
                return ch.index
        return None

    def _drag_over(self, i, gpos):
        at = self._tile_at(gpos)
        for ch in self.chips:
            ch.mark(target=ch.index == at and at != i, lifted=ch.index == i)

    def _drop(self, i, gpos):
        at = self._tile_at(gpos)
        for ch in self.chips:
            ch.mark()
        apps = fav_apps(self.s)
        if at is not None and at != i and 0 <= i < len(apps) and 0 <= at < len(apps):
            apps.insert(at, apps.pop(i))
            set_fav_apps(self.s, apps)

    def _reset(self):
        set_fav_apps(self.s, None)
        self._listed.discard(self.s.ip)                      # FlingPort's own choice, from what the TV has now

    def _chip_menu(self, i, at):
        m = QMenu(self.window())
        if not self.edit:
            m.addAction(tr("Изменить плитки"), lambda: self.set_edit(True))
        m.addAction(tr("Переименовать…"), lambda: self._rename(i))
        m.addSeparator()
        m.addAction(tr("Убрать"), lambda: self._remove(i))
        m.exec(at)

    def _remove(self, i):
        apps = fav_apps(self.s)
        if 0 <= i < len(apps):
            del apps[i]
            set_fav_apps(self.s, apps)

    def _ask(self, prompt, text=""):
        """Text input over the popup panel: hide it, ask, bring it back."""
        self.panel.hide()
        val, ok = _input(None, tr("FlingPort — приложение"), tr(prompt), text=text)
        QTimer.singleShot(0, self.panel.show_panel)
        return val.strip() if ok else None

    def _rename(self, i):
        apps = fav_apps(self.s)
        if not 0 <= i < len(apps):
            return
        name = self._ask("Название на кнопке:", tile_name(apps[i]))
        if name:
            apps[i]["name"] = name[:40]
            set_fav_apps(self.s, apps)

    def _add(self, app: dict):
        at, new = put_app(self.s, app)
        if at is None:
            self.s._set(last_error="Мест больше нет — уберите какое-нибудь приложение")
        elif not new:
            AppGrid._point(self, at)

    def _point(self, at: int):
        """The app has a tile: it is lit for a moment, and the panel says so."""
        tell(F.trf("Уже на панели: {name}", name=tile_name(fav_apps(self.s)[at])))
        tile = next((ch for ch in getattr(self, "chips", ()) if ch.index == at), None)
        if tile is None:                                    # hidden, or not laid out yet
            return
        tile.mark(target=True)
        t = QTimer(tile, singleShot=True, interval=2500)     # the tile's: gone with it
        t.timeout.connect(tile.mark)
        t.start()

    def _add_package(self):
        pkg = self._ask("Имя пакета приложения (например, org.videolan.vlc):")
        if not pkg:
            return
        if not PKG_RE.fullmatch(pkg):
            self.s._set(last_error="Это не похоже на имя пакета Android.")
            return
        self._add({"name": label_for(pkg), "pkg": pkg})

    def _add_menu(self, at):
        """The TV's apps that have no tile yet, with their icons."""
        s, rx = self.s, controller(self.s)
        apps = fav_apps(s)
        ids = app_ids(apps)
        have = {ids.key(a) for a in apps}

        def has(app) -> bool:
            return ids.key(app) in have
        m = QMenu(self.window())
        full = len(apps) >= MAX_APPS
        if full:
            m.addAction(tr("Мест больше нет — уберите какое-нибудь приложение")).setEnabled(False)
            m.addSeparator()

        if s.tv_app and not has({"pkg": s.tv_app}) and s.tv_app not in _HIDDEN:
            a = act(m, tr("Открытое сейчас: ") + (TI.label(s.tv_app) or label_for(s.tv_app)),
                    lambda p=s.tv_app: self._add({"name": label_for(p), "pkg": p}))
            a.setEnabled(not full)
            m.addSeparator()
        links = {p: l for _, l, p in F.TV_APPS}
        if s.adb_ok():
            sep = m.addSeparator()
            m.addAction(tr("Указать пакет…"), self._add_package)    # with no room too: it may have a tile
            if TI.available() and not TI.allowed(s.conf):
                act(m, tr(NAMES), lambda: self.names_from_tv(True)).setToolTip(tr(NAMES_HOW))
                m.setToolTipsVisible(True)
            shown: list = []

            def line(text):
                a = QAction(tr(text), m)
                a.setEnabled(False)
                return a

            def one(p):
                a = QAction(TI.label(p) or label_for(p), m)
                ic = tile_icon(p, 18)
                if ic is not None:
                    a.setIcon(ic)
                a.setEnabled(not full)
                a.triggered.connect(lambda _=False: self._add({"name": label_for(p), "pkg": p, "link": links.get(p, "")}))
                return a

            def fill(pkgs, err=None):
                for a in shown:
                    m.removeAction(a)
                shown.clear()
                if pkgs is None:
                    acts = [line("Загружаю список…")]
                elif err or not pkgs:
                    acts = [line("Не удалось получить список")]
                else:
                    free = sorted((p for p in dict.fromkeys(pkgs) if not has({"pkg": p}) and p not in _HIDDEN),
                                  key=lambda p: (TI.label(p) or label_for(p)).lower())
                    acts = [one(p) for p in free] or [line("Все приложения с ТВ уже на плитках")]
                m.insertActions(sep, acts)
                shown.extend(acts)

            def loaded(pkgs, err):
                try:
                    fill(pkgs or [], err)                    # the menu may still be open: fill it in place
                except RuntimeError:                         # …or already gone
                    pass

            known = self._installed.get(s.ip)
            fill(known if known else rx.tv_apps(loaded))
        else:
            own = s.sv.tv_apps() if F.SV.is_sv(s.device) else []
            # by what a tile opens, not by its name: a tile can be renamed, two apps can share a title
            for a in one_each({"name": n, "link": l} for n, l in own):      # the apps the TV says it has
                if not has(a):
                    m.addAction(a["name"], lambda a=a: self._add(a)).setEnabled(not full)
            way = launch_way(s)
            for c in ([] if own or way == "none" else catalog()):   # no list from the TV, no ADB: the usual ones
                if way == "remote" and not own_link(c["link"]):
                    continue                                  # the remote can't open it
                if not has(c):
                    m.addAction(c["name"], lambda c=c: self._add(c)).setEnabled(not full)
            if (s.device or {}).get("kind") == "samsung" and not own:
                m.addSeparator()
                m.addAction(tr("ТВ ещё не прислал свои приложения")).setEnabled(False)
            if not F.SV.is_sv(s.device):
                m.addSeparator()
                m.addAction(tr("Нужен ADB — «Подключение…»")).setEnabled(False)
        usual = [c for c in usual_set(s) if not has(c)]
        if usual and not full:
            m.addSeparator()
            act(m, tr("Добавить стандартный набор") + " (" + ", ".join(c["name"] for c in usual[:2]) + "…)",
                lambda: set_fav_apps(s, (apps + usual)[:MAX_APPS]))
        if not self.edit and apps:
            m.addSeparator()
            m.addAction(tr("Изменить плитки"), lambda: self.set_edit(True))
        m.exec(at)


# ---- modes: arrows · touchpad · numbers · media

def _text_key(text, tip, on, w=None, h=26):
    """A key with a word on it, in the keys' look (the Pill without an icon)."""
    b = F.KeyPill(text, "padding:0 8px;")
    b.setToolTip(tip or "")
    b.setFont(F.font(11))
    b.setFixedHeight(h)
    b.setProperty("baseH", h)          # grows with the round keys beside it (Panel.apply_layout)
    if w:
        b.setFixedWidth(w)
    b.clicked.connect(on)
    return b


def _color_key(color: str, tip: str, on):
    b = QPushButton()
    b.setFixedSize(40, 18)
    b.setToolTip(tip)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    c = QColor(color)
    hov = QColor(c); hov = hov.lighter(125)
    b.setStyleSheet(f"QPushButton{{border:none;border-radius:9px;background:{c.name()}}}"
                    f"QPushButton:hover{{background:{hov.name()}}}"
                    f"QPushButton:pressed{{background:{c.darker(125).name()}}}")
    b.clicked.connect(on)
    return b


class MousePad(QWidget):
    """The remote's "Мышь" mode: a click captures the computer's mouse, and its moves, buttons and
    wheel drive a real mouse plugged into the TV — UHID over the fast-keys scrcpy session, as the
    Android app's MouseView. Android TV draws its own pointer. Alt or Esc (or closing the panel)
    gives the mouse back; the TV's mouse is unplugged then and its pointer goes."""
    GAIN = 1.0                                   # TV counts per logical pixel the mouse moves

    def __init__(self, state, w=300, h=150):
        super().__init__()
        self.s = state
        self.setFixedSize(w, h)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.captured = False
        self._center = None
        self._res = [0.0, 0.0]
        self._wheel = 0.0
        self._buttons = 0
        self._fk = None
        self._alt = QTimer(self)
        self._alt.setInterval(50)
        self._alt.timeout.connect(self._alt_check)

    def _alt_check(self):
        """Alt gives the mouse back even while another window has the keyboard (the panel on
        Windows is often not the active window, so its key events never come)."""
        if self.captured and QGuiApplication.queryKeyboardModifiers() & Qt.KeyboardModifier.AltModifier:
            self.release()

    def _send(self, dx=0, dy=0, wheel=0):
        fk = self._fk
        if fk is not None:
            fk.send(FK.uhid_input(FK.MOUSE_ID, FK.mouse_report(self._buttons, dx, dy, wheel)))

    def capture(self):
        if self.captured:
            return
        if not self.s.adb_ok():
            self.update()
            return
        self._fk = self.s._fastkeys_for(self.s.ip)
        if self._fk is None:
            return
        self._fk.plug(FK.MOUSE_ID, FK.uhid_create(FK.MOUSE_ID, "FlingPort Mouse", FK.HID_MOUSE))
        self.captured = True
        self._res, self._wheel, self._buttons = [0.0, 0.0], 0.0, 0
        self._center = self.mapToGlobal(self.rect().center())
        self.grabMouse()
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.BlankCursor)
        QCursor.setPos(self._center)
        QApplication.instance().installEventFilter(self)
        self._alt.start()
        print("mouse: captured", flush=True)
        self.update()

    def release(self):
        if not self.captured:
            return
        self.captured = False
        self._alt.stop()
        QApplication.instance().removeEventFilter(self)
        self.releaseMouse()
        self.setMouseTracking(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if self._buttons:
            self._buttons = 0
            self._send()
        if self._fk is not None:
            self._fk.unplug(FK.MOUSE_ID)
        if self._center is not None:
            QCursor.setPos(self._center)
        print("mouse: released", flush=True)
        self.update()

    def eventFilter(self, obj, e):
        if self.captured and e.type() == QEvent.Type.KeyPress and e.key() in (Qt.Key.Key_Alt, Qt.Key.Key_Escape):
            self.release()
            return True
        return False

    def hideEvent(self, e):
        self.release()
        super().hideEvent(e)

    _MASK = {Qt.MouseButton.LeftButton: FK.LEFT, Qt.MouseButton.RightButton: FK.RIGHT,
             Qt.MouseButton.MiddleButton: FK.MIDDLE}

    def mousePressEvent(self, e):
        if not self.captured:
            if e.button() == Qt.MouseButton.LeftButton:
                self.capture()
            elif e.button() == Qt.MouseButton.RightButton:
                self._speed_menu(e.globalPosition().toPoint())
            return
        m = self._MASK.get(e.button())
        if m:
            self._buttons |= m
            self._send()

    def mouseReleaseEvent(self, e):
        if not self.captured:
            return
        m = self._MASK.get(e.button())
        if m:
            self._buttons &= ~m
            self._send()

    def mouseMoveEvent(self, e):
        if not self.captured or self._center is None:
            return
        g = e.globalPosition()
        dx, dy = g.x() - self._center.x(), g.y() - self._center.y()
        if dx == 0 and dy == 0:
            return
        k = self.GAIN * float(self.s.conf.get("pc_mouse_speed", 1.0))
        self._res[0] += dx * k
        self._res[1] += dy * k
        cx, cy = int(self._res[0]), int(self._res[1])
        self._res[0] -= cx
        self._res[1] -= cy
        while cx or cy:                              # a report carries at most 127 each way
            sx, sy = max(-127, min(127, cx)), max(-127, min(127, cy))
            self._send(sx, sy)
            cx -= sx
            cy -= sy
        QCursor.setPos(self._center)                 # back to the middle: the pointer never leaves

    SPEEDS = (0.5, 0.75, 1.0, 1.5, 2.0)

    def _speed_menu(self, at):
        cur = float(self.s.conf.get("pc_mouse_speed", 1.0))
        m = QMenu(self)
        m.addSection(F.tr("Скорость курсора"))
        for v in self.SPEEDS:
            a = m.addAction(f"{v:g}×".replace(".", ","), lambda v=v: self._set_speed(v))
            a.setCheckable(True); a.setChecked(abs(v - cur) < 1e-6)
        m.exec(at)

    def _set_speed(self, v):
        self.s.conf["pc_mouse_speed"] = v
        F.save_conf(self.s.conf)
        self.update()

    def wheelEvent(self, e):
        if not self.captured:
            e.ignore()                               # the panel's own wheel: the TV's menus
            return
        self._wheel += e.angleDelta().y() / 120.0
        n = int(self._wheel)
        self._wheel -= n
        if n:
            self._send(wheel=n)
        e.accept()

    def paintEvent(self, e):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(T.accent if self.captured else T.fg_a(0.12), 1.5))
        p.setBrush(T.acc_a(0.10) if self.captured else T.surface1)
        p.drawRoundedRect(r, 14, 14)
        if F.SV.is_sv(self.s.device):
            lines = (F.tr(F.SV.ONLY_ANDROID), "")
        elif not self.s.adb_ok():
            lines = (F.tr("Нужна отладка (ADB)"), F.tr("«Подключение…» → шаг 3"))
        elif self.captured:
            lines = (F.tr("Мышь управляет"), F.tr("Alt или Esc — отпустить"))
        else:
            sp = float(self.s.conf.get("pc_mouse_speed", 1.0))
            lines = (F.tr("Щёлкните, чтобы управлять мышью"),
                     F.tr("Левая — щелчок, правая — назад, колёсико — прокрутка") + "\n"
                     + F.tr("Скорость %s · правый щелчок — изменить") % f"{sp:g}×".replace(".", ","))
        p.setPen(T.accent if self.captured else T.fg)
        p.setFont(F.font(11.5, QFont.Weight.DemiBold))
        p.drawText(r.adjusted(14, 0, -14, -r.height() / 2 + 4), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom
                   | Qt.TextFlag.TextWordWrap, lines[0])
        p.setPen(T.fg_a(0.7))
        p.setFont(F.font(10))
        p.drawText(r.adjusted(14, r.height() / 2 + 6, -14, 0), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop
                   | Qt.TextFlag.TextWordWrap, lines[1])


class ModeStack(QWidget):
    """Tabs (Arrows · Touchpad · Numbers · Media) over pages of the same height, so the
    panel doesn't jump when switching. The choice is remembered."""

    def __init__(self, state, dpad: QWidget):
        super().__init__()
        self.s = state
        rx = controller(state)
        key = lambda n: F.VK.key(state, K[n]) if K[n] in F.VK.HELD else (lambda: rx.key(K[n]))
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        # a segmented control, so it doesn't read as one more row of app chips
        self.tabs_box = QWidget()
        ol = QHBoxLayout(self.tabs_box); ol.setContentsMargins(12, 4, 12, 0); ol.setSpacing(0)
        self.seg = F.Segmented([t for _, t in MODES], -1, lambda i: self.set_mode(MODES[i][0]),
                               stretch=True, follow=False)
        self.tabs = {m: b for (m, _), b in zip(MODES, self.seg._b)}
        ol.addWidget(self.seg)
        v.addWidget(self.tabs_box)
        self.stack = QStackedWidget()
        v.addWidget(self.stack)
        self.pages = {"dpad": dpad, "mouse": self._mouse_page(),
                      "num": self._num_page(key), "media": self._media_page(key)}
        for m, _ in MODES:
            self.stack.addWidget(self.pages[m])
        self.mode = None
        self.pinned = None                # the panel layout's one page ("pad"), no tabs
        self._fitted = None
        # conf "remote_pad"; until 0.8.5 it shared "remote_mode" with Remote access (off / gateway /
        # direct), so a tab click overwrote that setting: an old tab name there still counts here
        self.set_mode(self._chosen(), save=False)

    def _chosen(self):
        old = self.s.conf.get("remote_mode")
        return self.s.conf.get("remote_pad") or (old if old in self.pages else "dpad")

    def pin(self, mode):
        """Only this page, without the tabs (fling_layout "pad"); None: the tabs again."""
        mode = mode if mode in self.pages else None
        if mode == self.pinned:
            return
        self.pinned = mode
        self.set_mode(mode or self._chosen(), save=False)
        self._fit(mode)
        self.tabs_box.setVisible(mode is None)

    def _fit(self, only):
        """Pages of the same height, or the height of `only` alone."""
        if only == self._fitted:
            return
        self._fitted = only
        P = QSizePolicy.Policy
        for m, page in self.pages.items():
            page.setSizePolicy(*((P.Ignored, P.Ignored) if only and m != only else (P.Preferred, P.Preferred)))
        self.stack.layout().invalidate()     # hidden pages don't tell the stack themselves
        self.stack.updateGeometry()

    def set_mode(self, mode, save=True):
        if mode not in self.pages:
            mode = "dpad"
        if self.pinned and mode != self.pinned:
            if save:                         # `fling mouse` with one page pinned: kept for the tabs
                self.s.conf["remote_pad"] = mode
                F.save_conf(self.s.conf)
            return
        if mode == self.mode:
            return
        old = self.pages.get(self.mode)
        self.mode = mode
        self.stack.setCurrentWidget(self.pages[mode])
        if old is not None and getattr(old, "_fade_end", None):
            old._fade_end()                       # switched away mid-fade: nothing left half-shown
        page = self.pages[mode]
        if save and self.isVisible() and not any(a.graphicsEffect() is not None for a in F._ancestors(page)):
            F.fade_in(page)                       # the pages are one height: the new one fades in in place
        self.seg.select([m for m, _ in MODES].index(mode))
        if save and self.s.conf.get("remote_pad") != mode:
            self.s.conf["remote_pad"] = mode
            if self.s.conf.get("remote_mode") in self.pages:   # the old shared key: a tab, not access
                self.s.conf.pop("remote_mode", None)
            F.save_conf(self.s.conf)
        if save:
            self.s.changed.emit()        # the panel re-reads which keys the keyboard hook takes

    def sync(self, bt_only=False):
        """Bluetooth-only remote: just the arrows (it knows only the basic keys)."""
        self.tabs_box.setVisible(not bt_only and not self.pinned)
        for w, op in self._only:
            w.setVisible(CAPS.state(self.s, op) != "no")
        if self.pinned:
            self._fit("dpad" if bt_only else self.pinned)
        if bt_only and self.mode != "dpad":
            self.stack.setCurrentWidget(self.pages["dpad"])
        elif not bt_only:
            self.stack.setCurrentWidget(self.pages[self.mode])

    def _mouse_page(self):
        w = QWidget()
        row = QHBoxLayout(w); row.setContentsMargins(12, 8, 12, 4)
        self.mouse_pad = MousePad(self.s)
        row.addStretch(1); row.addWidget(self.mouse_pad); row.addStretch(1)
        return w

    def _num_page(self, key):
        w = QWidget()
        # one grid, so the word keys stand level with the digits at every key size: digits, channels, words
        g = QGridLayout(w); g.setContentsMargins(12, 8, 12, 4); g.setSpacing(8)
        mid = Qt.AlignmentFlag.AlignCenter
        for i, d in enumerate("123456789"):
            g.addWidget(F.KeyButton(text=d, size=30, on=key(d)), 1 + i // 3, 1 + i % 3, mid)
        back = F.KeyButton("back", size=30, on=key("back")); back.setToolTip("Назад")
        ok = F.KeyButton(text="OK", size=30, accented=True, on=key("ok")); ok.setToolTip("OK")
        g.addWidget(back, 4, 1, mid); g.addWidget(F.KeyButton(text="0", size=30, on=key("0")), 4, 2, mid)
        g.addWidget(ok, 4, 3, mid)
        ch = QVBoxLayout(); ch.setSpacing(5)
        up = F.KeyButton("up", size=30, on=key("ch_up"), repeat=True); up.setToolTip("Канал +")
        dn = F.KeyButton("down", size=30, on=key("ch_down"), repeat=True); dn.setToolTip("Канал −")
        lab = F.label("CH", 10, F.T.fg_a(0.5), QFont.Weight.Bold)
        lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ch.addStretch(1); ch.addWidget(up); ch.addWidget(lab); ch.addWidget(dn); ch.addStretch(1)
        self._only = [(x, "channels") for x in (up, lab, dn)]        # not on a box: it has no tuner, no inputs
        g.addLayout(ch, 1, 5, 4, 1)
        for i, (title, tip, name) in enumerate((("Источник", "Источник сигнала (HDMI, антенна…)", "input"),
                                                ("Телегид", "Телепрограмма", "guide"),
                                                ("Инфо", "Сведения о передаче", "info"),
                                                ("Настройки ТВ", "Настройки ТВ", "settings"))):
            b = _text_key(title, tip, key(name), w=96, h=30)
            g.addWidget(b, 1 + i, 7, mid)
            if name == "input":
                self._only.append((b, "inputs"))
        for c in (0, 8):                      # in the middle of the page, the keys 8 px apart
            g.setColumnStretch(c, 1)
        for c in (4, 6):                      # the three groups a little apart
            g.setColumnMinimumWidth(c, 8)
        for r in (0, 5):
            g.setRowStretch(r, 1)
        return w

    def _media_page(self, key):
        w = QWidget()
        v = QVBoxLayout(w); v.setContentsMargins(12, 10, 12, 4); v.setSpacing(10)
        v.addStretch(1)                       # in the middle of the page, like the digits
        r1 = QHBoxLayout(); r1.setSpacing(10)
        play = self.s.play_pause
        r1.addStretch(1)
        for g, tip, fn, size, acc in (("prev", "Предыдущий трек", key("prev"), 30, False),
                                      ("rew", "Перемотка назад", key("rewind"), 34, False),
                                      ("pause", "Пауза / Играть", play, 44, True),
                                      ("fwd", "Перемотка вперёд", key("ffwd"), 34, False),
                                      ("next", "Следующий трек", key("next"), 30, False)):
            b = F.KeyButton(g, size=size, accented=acc, on=fn); b.setToolTip(tip)
            r1.addWidget(b, 0, Qt.AlignmentFlag.AlignVCenter)
        r1.addStretch(1)
        v.addLayout(r1)
        r2 = QHBoxLayout(); r2.setSpacing(6)
        stop = F.KeyButton("stop", size=28, on=key("stop")); stop.setToolTip("Стоп")
        r2.addStretch(1)
        r2.addWidget(stop)
        r2.addWidget(_text_key("Субтитры", "", key("captions"), h=28))
        r2.addWidget(_text_key("Звуковая дорожка", "", key("audio"), h=28))
        r2.addStretch(1)
        v.addLayout(r2)
        r3 = QHBoxLayout(); r3.setSpacing(8)
        r3.addStretch(1)
        for color, tip, name in (("#e5483f", "Красная кнопка", "red"), ("#34b55a", "Зелёная кнопка", "green"),
                                 ("#e8c22e", "Жёлтая кнопка", "yellow"), ("#3a7be0", "Синяя кнопка", "blue")):
            r3.addWidget(_color_key(color, tip, key(name)))
        r3.addStretch(1)
        v.addLayout(r3)
        hint = F.label("Цветные кнопки — для телеканалов и телетекста", 9.5, F.T.fg_a(0.4), wrap=True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(hint)
        v.addStretch(1)
        return w


# ---- Numbers mode: the laptop's digit keys type digits

DIGIT_VK = {**{0x30 + i: str(i) for i in range(10)}, **{0x60 + i: str(i) for i in range(10)}}   # top row, numpad


def numbers_mode(panel) -> bool:
    m = getattr(panel, "modes", None)
    return bool(m and m.mode == "num" and not m.tabs_box.isHidden() and panel.state.remote_ready)


def digit_key(panel, key: int) -> bool:
    """Qt key → TV digit while the Numbers page is open (otherwise 8/4/6/2 stay arrows)."""
    k0 = Qt.Key.Key_0.value
    if numbers_mode(panel) and k0 <= int(key) <= k0 + 9:
        panel.state.tv_key(K[str(int(key) - k0)])
        return True
    return False


def hook_digit(panel, vk: int) -> bool:
    """The same for the Windows keyboard hook (virtual-key codes)."""
    if vk in DIGIT_VK and numbers_mode(panel):
        panel.state.tv_key(K[DIGIT_VK[vk]])
        return True
    return False


# ---- scene editor

def open_scene_editor(state, panel, index, template=None):
    if panel is not None and panel.isVisible():
        panel.hide()
    w = getattr(state, "_scene_editor", None)
    if w is not None:
        w.close()
    w = state._scene_editor = SceneEditor(state, index, template)
    w.show(); w.raise_(); w.activateWindow()


def check_css() -> str:
    T = F.T
    return (f"QCheckBox{{color:{F.Theme.css(T.fg)};spacing:8px}}"
            f"QCheckBox::indicator{{width:13px;height:13px;border-radius:4px;"
            f"border:1px solid {F.Theme.css(T.fg_a(0.35))};background:{F.Theme.css(T.fg_a(0.06))}}}"
            f"QCheckBox::indicator:checked{{background:{F.Theme.css(T.accent)};"
            f"border:1px solid {F.Theme.css(T.accent)}}}")


class SceneEditor(QWidget):
    def __init__(self, state, index=None, template=None):
        super().__init__(None, Qt.WindowType.Window)
        self.s, self.rx, self.index = state, controller(state), index
        self._given = template
        T = F.T
        scenes = self.rx.scenes()
        if index is not None and 0 <= index < len(scenes):
            sc = dict(scenes[index])
        else:
            self.index = None
            sc = dict(self._given) if self._given else self._template()
        self.steps = [dict(x) for x in sc.get("steps") or []]
        self.setWindowTitle(tr("FlingPort — сцена"))
        pal = self.palette(); pal.setColor(self.backgroundRole(), T.bg); self.setPalette(pal)
        self.setAutoFillBackground(True)
        v = SF.page(self)
        v.addWidget(F.label("Сцена", 17, weight=QFont.Weight.Bold))
        hint = F.label("", 11.5, T.fg_a(0.6), wrap=True)     # translated once, then the command as it is typed
        F.set_verbatim(hint, tr(F.typo_ru("Сцена выполняет шаги по порядку. Запуск: «⋯» на панели или команда "))
                       + "fling scene \"…\".")
        v.addWidget(hint)
        v.addWidget(F.label("Название", 11, T.fg_a(0.6), QFont.Weight.DemiBold))
        self.name = F.field("Вечер кино")
        self.name.setFixedHeight(28)
        self.name.setText(sc.get("name") or "")
        v.addWidget(self.name)
        cur = (state.device or {}).get("name")
        self.tv = SF.WrapCheck(F, tr("Сначала переключиться на ТВ: ") + (sc.get("tv") or cur or "—"))   # the TV's name as it is
        self.tv.setChecked(bool(sc.get("tv")))
        self.tv.setEnabled(bool(sc.get("tv") or cur))
        self.tv.setStyleSheet(check_css())
        self._tv_name = sc.get("tv") or cur
        self._tv_ref = (sc.get("tv_ref") if sc.get("tv") else GR.ref(state.device) if cur else None)
        self.tv.setVisible(len(state.devices) > 1 or bool(sc.get("tv")))
        v.addWidget(self.tv)
        self.list = QListWidget()
        self.list.setFont(F.font(12))
        self.list.setMinimumHeight(120)
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setStyleSheet(
            f"QListWidget{{background:{F.Theme.css(T.fg_a(0.05))};border:none;border-radius:8px;padding:4px;"
            f"color:{F.Theme.css(T.fg)}}}"
            f"QListWidget::item{{padding:5px 6px;border-radius:5px}}"
            f"QListWidget::item:selected{{background:{F.Theme.css(T.acc_a(0.25))};color:{F.Theme.css(T.fg)}}}")
        v.addWidget(self.list, 1)
        row = SF.Flow()
        add = F.small_button("Добавить шаг", lambda: None)
        add.setText(tr("Добавить шаг"))
        add_menu = QMenu(add)
        add_menu.aboutToShow.connect(lambda: self._fill_add(add_menu))
        add.setMenu(add_menu)
        row.addWidget(add)
        row.addStretch(1)
        self.up = F.small_button("Выше", lambda: self._move(-1))
        self.down = F.small_button("Ниже", lambda: self._move(1))
        self.rm = F.small_button("Удалить шаг", self._remove)
        row.addWidget(self.up); row.addWidget(self.down); row.addWidget(self.rm)
        v.addLayout(row)
        at = SC.at_of(sc)
        when = QHBoxLayout(); when.setSpacing(8)
        self.daily = SF.WrapCheck(F, tr("Запускать каждый день в"))
        self.daily.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.daily.setStyleSheet(check_css())
        self.daily.setChecked(bool(at))
        self.at = QTimeEdit(QTime.fromString(at or "21:00", "HH:mm"))
        self.at.setLayoutDirection(Qt.LayoutDirection.LeftToRight)      # before the format: Qt turns it round to 30:21
        self.at.setDisplayFormat("HH:mm")
        self.at.setFont(F.font(12))
        self.at.setFixedHeight(26)
        self.at.setStyleSheet(f"QTimeEdit{{background:{F.Theme.css(T.fg_a(0.07))};border:none;border-radius:6px;"
                              f"padding:0 8px;color:{F.Theme.css(T.fg)}}}"
                              f"QTimeEdit:disabled{{color:{F.Theme.css(T.fg_a(0.35))}}}")
        self.at.setButtonSymbols(QTimeEdit.ButtonSymbols.NoButtons)
        self.at.setAccessibleName(tr("Запускать каждый день в"))
        self.at.setEnabled(bool(at))
        when.addWidget(self.daily); when.addWidget(self.at); when.addStretch(1)
        v.addLayout(when)
        awake = F.label("Компьютер должен быть включён, FlingPort — запущен.", 11, T.fg_a(0.6), wrap=True)
        awake.setVisible(bool(at))
        self.daily.toggled.connect(lambda on: (self.at.setEnabled(on), awake.setVisible(on)))
        v.addWidget(awake)
        self.msg = F.label("", 11, T.red, wrap=True)
        self.msg.hide()
        v.addWidget(self.msg)
        bottom = SF.Flow()
        if self.index is not None:
            bottom.addWidget(F.small_button("Удалить сцену", self._delete))
        bottom.addStretch(1)
        bottom.addWidget(F.small_button("Запустить", self._run))
        save = F.small_button("Сохранить", self._save)
        save.setStyleSheet(F.primary_css(6, "padding:0 10px;"))
        F.add_confirm(bottom, save, F.small_button("Отмена", self.close))
        v.addLayout(bottom)
        self.list.currentRowChanged.connect(lambda _: self._buttons())
        self._refresh()
        SF.open_at(F, self, 460, 520)

    def _template(self) -> dict:
        s = self.s
        apps = fav_apps(s)
        app = next((a for a in apps if a.get("pkg") == s.tv_app), apps[0] if apps else None)
        steps = [{"do": "wake"}]
        if app:
            steps.append({"do": "app", **{k: app[k] for k in ("name", "link", "pkg") if app.get(k)}})
        steps.append({"do": "volume", "pct": 20})
        return {"name": tr("Вечер кино"), "steps": steps}

    def _refresh(self, select=None):
        self.list.clear()
        for i, st in enumerate(self.steps, 1):
            self.list.addItem(f"{i}.  {self.rx.step_text(st)}")
        if select is not None and 0 <= select < len(self.steps):
            self.list.setCurrentRow(select)
        self._buttons()

    def _buttons(self):
        r = self.list.currentRow()
        self.up.setEnabled(r > 0)
        self.down.setEnabled(0 <= r < len(self.steps) - 1)
        self.rm.setEnabled(r >= 0)

    def _insert(self, st):
        r = self.list.currentRow()
        at = r + 1 if r >= 0 else len(self.steps)
        self.steps.insert(at, st)
        self._refresh(at)

    def _fill_add(self, m: QMenu):
        m.clear()
        m.addAction(tr("Включить"), lambda: self._insert({"do": "wake"}))
        am = m.addMenu(tr("Открыть приложение"))
        for a in one_each(fav_apps(self.s) + catalog()):
            am.addAction(a.get("name") or label_for(a.get("pkg") or ""),
                         lambda a=a: self._insert({"do": "app", **{x: a[x] for x in ("name", "link", "pkg") if a.get(x)}}))
        m.addAction(tr("Громкость…"), self._ask_volume)
        km = m.addMenu(tr("Кнопка пульта"))
        for k, title in SCENE_KEYS:
            km.addAction(tr(title), lambda k=k: self._ask_key(k))
        m.addSeparator()
        m.addAction(tr("Отправить вкладку браузера"), lambda: self._insert({"do": "cast_tab"}))
        m.addAction(tr("Отправить скопированную ссылку"), lambda: self._insert({"do": "cast_clip"}))
        m.addAction(tr("Отправить ссылку…"), self._ask_url)
        m.addAction(tr("Напечатать текст…"), self._ask_text)
        m.addAction(tr("Сделать снимок экрана"), lambda: self._insert({"do": "shot"}))
        m.addAction(tr("Открыть LIVE"), lambda: self._insert({"do": "live"}))
        m.addSeparator()
        m.addAction(tr("Подождать…"), self._ask_wait)
        tm = m.addMenu(tr("Таймер сна"))
        for mins in SLEEP_CHOICES:
            act(tm, F.trf("{n} мин", n=mins), lambda n=mins: self._insert({"do": "sleep", "min": n}))
        m.addAction(tr("Выключить"), lambda: self._insert({"do": "off"}))

    def _ask_volume(self):
        n, ok = _input(self, tr("FlingPort — сцена"), tr("Громкость, % от максимума:"), num=(20, 0, 100, 5))
        if ok:
            self._insert({"do": "volume", "pct": n})

    def _ask_key(self, k):
        if k not in ("up", "down", "left", "right", "vol_up", "vol_down", "next", "prev"):
            return self._insert({"do": "key", "key": k})
        n, ok = _input(self, tr("FlingPort — сцена"), tr("Сколько раз нажать:"), num=(1, 1, 20, 1))
        if ok:
            self._insert({"do": "key", "key": k, **({"n": n} if n > 1 else {})})

    def _ask_url(self):
        url, ok = _input(self, tr("FlingPort — сцена"), tr("Ссылка (http:// или https://):"))
        url = (url or "").strip()
        if not ok or not url:
            return
        if not url.startswith(("http://", "https://")):
            self.msg.setText("Ссылка должна начинаться с http:// или https://."); self.msg.show()
            return
        if len(url) > SCENE_LINK_MAX:                # a cut link doesn't open
            self.msg.setText("Ссылка слишком длинная."); self.msg.show()
            return
        self.msg.hide()
        self._insert({"do": "cast", "url": url})

    def _ask_text(self):
        text, ok = _input(self, tr("FlingPort — сцена"), tr("Текст:"))
        if ok and text:
            self._insert({"do": "text", "text": text[:500]})

    def _ask_wait(self):
        n, ok = _input(self, tr("FlingPort — сцена"), tr("Подождать, секунд:"), num=(3, 1, 600, 1))
        if ok:
            self._insert({"do": "wait", "s": n})

    def _move(self, d):
        r = self.list.currentRow()
        j = r + d
        if 0 <= r < len(self.steps) and 0 <= j < len(self.steps):
            self.steps[r], self.steps[j] = self.steps[j], self.steps[r]
            self._refresh(j)

    def _remove(self):
        r = self.list.currentRow()
        if 0 <= r < len(self.steps):
            del self.steps[r]
            self._refresh(min(r, len(self.steps) - 1))

    def _scene(self) -> dict | None:
        name = self.name.text().strip()
        err = None if name else "Дайте сцене название."
        if not err and not self.steps:
            err = "Добавьте хотя бы один шаг."
        if err:
            self.msg.setText(err); self.msg.show()
            return None
        self.msg.hide()
        sc = {"name": name[:60], "steps": self.steps}
        # one that starts by itself belongs to its TV, whichever is chosen at that hour
        if (self.tv.isChecked() or self.daily.isChecked()) and self._tv_name:
            sc["tv"] = self._tv_name
            if self._tv_ref:
                sc["tv_ref"] = self._tv_ref
        if self.daily.isChecked():
            sc["at"] = self.at.time().toString("HH:mm")
        return sc

    def _save(self):
        sc = self._scene()
        if sc is None:
            return
        scenes = self.rx.scenes()
        others = [x for i, x in enumerate(scenes) if i != self.index]
        if any(x["name"].casefold() == sc["name"].casefold() for x in others):
            sc["name"] += " 2"
        if self.index is None:
            scenes.append(sc)
        else:
            scenes[self.index] = sc
        self.rx.save_scenes(scenes)
        self.close()

    def _run(self):
        sc = self._scene()
        if sc is not None:
            self.rx.run_scene(sc)

    def _delete(self):
        name = self.name.text().strip() or "?"
        if not F.ask(self, F.trf("Удалить сцену «{name}»?", name=name), "Удалить сцену", title=tr("FlingPort — сцена")):
            return
        scenes = self.rx.scenes()
        if self.index is not None and 0 <= self.index < len(scenes):
            del scenes[self.index]
            self.rx.save_scenes(scenes)
        self.close()
