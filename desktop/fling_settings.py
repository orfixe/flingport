# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""The Settings window of the desktop app: Appearance (themes and accent colours with a
live preview of the panel), General, Remote, Casting and About.

fling_app binds itself in open_settings() (it runs as __main__, so this module never
imports it). UI strings are Russian and go through fling_app.tr() like everywhere else;
their English pairs are in PHRASES below."""
from __future__ import annotations

import json
import os
import platform
import shlex
import sys
import time

from PyQt6.QtCore import Qt, QRectF, QPointF, QSize, QUrl, QTimer, pyqtSignal
from PyQt6.QtGui import (QColor, QConicalGradient, QDesktopServices, QFont, QFontMetricsF, QGuiApplication,
                         QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap)
from PyQt6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup, QFrame, QGridLayout,
                             QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QScrollArea, QSizePolicy,
                             QStackedWidget, QToolButton, QVBoxLayout, QWidget)

import fling_firewall as FW
import fling_iconfit as FIT
import fling_langs
import fling_flags
import fling_platform as P
import fling_reflow as RF
import fling_themes as TH
import fling_tiles as TL
import fling_transfer as TF
import fling_tvaudio as TA

F = None          # the fling_app module, set by open_settings()

REPO = "https://github.com/orfixe/flingport"
ORIGINAL = "https://github.com/tatianathevisionary/fling"
LINKS = {
    "repo": REPO,
    "issues": REPO + "/issues",
    "releases": REPO + "/releases",
    "changelog": REPO + "/blob/main/CHANGELOG.md",
    "license": REPO + "/blob/main/LICENSE",
    "notices": REPO + "/blob/main/THIRD-PARTY-NOTICES.md",
    "credits": REPO + "/blob/main/CREDITS.md",
}
LATEST_API = "https://api.github.com/repos/orfixe/flingport/releases/latest"

PAGES = (   # key, sidebar title, icon, tile colour
    ("appearance", "Оформление", "palette", "#af52de"),
    ("layout", "Вид панели", "layout", "#ff9f0a"),
    ("widgets", "Мини-приложения", "widgets", "#ff375f"),
    ("general", "Основные", "gear", "#8e8e93"),
    ("remote", "Пульт", "remote", "#0a84ff"),
    ("keys", "Ключи", "key", "#ff375f") ,
    ("cast", "Трансляция", "cast", "#30b158"),
    ("tailscale", "Удалённый доступ", "globe", "#5e5ce6"),
    ("about", "О программе", "info", None),          # None: the FlingPort logo
)

PHRASES = [
    ("ТВ в системном плеере", "TV in the system's media controls"),
    ("Что идёт на ТВ — рядом с громкостью и на экране блокировки. Медиаклавиши управляют ТВ.",
     "What plays on the TV, next to the volume and on the lock screen. Media keys control the TV."),
    ("Диагностика сети", "Network diagnostics"), ("нет данных", "no data"),
    ("Телевизор не выбран", "No TV selected"),
    ("Выбранный ТВ на связи", "Selected TV is reachable"),
    ("Выбранный ТВ не отвечает", "Selected TV is not responding"),
    ("Состояние ТВ пока неизвестно", "TV status is unknown"),
    ("Компьютер не подключён к домашней сети. Включите Wi-Fi или подключите кабель.",
     "This computer isn't connected to a home network. Turn on Wi-Fi or plug in the cable."),
    ("Похоже, ТВ в другой сети. Подключите компьютер и ТВ к одному роутеру.",
     "The TV seems to be on another network. Connect the computer and the TV to the same router."),
    ("Домашнюю сеть перехватывает VPN. Разрешите в нём доступ к локальной сети или выключите его.",
     "A VPN has taken over the home network. Allow local network access in it or turn it off."),
    ("ТВ выключен или его закрывает VPN. Проверьте ТВ, затем разрешите в VPN доступ к локальной сети.",
     "The TV is off or a VPN is in the way. Check the TV, then allow local network access in the VPN."),
    ("Сеть компьютера в порядке. Скорее всего, ТВ выключен или отключился от сети.",
     "This computer's network is fine. The TV is probably off or has lost its connection."),
    ("Последние проверки (до 60)", "Recent checks (up to 60)"),
    ("Ошибки проверки", "Check errors"),
    ("Пропущено, пока компьютер спал", "Skipped while the computer slept"),
    ("Проверка всех ТВ занимает не больше (секунд)", "Checking all TVs takes up to (seconds)"),
    ("Пока нет завершённых проверок.", "No completed checks yet."),
    ("Подробности", "Details"),
    ("Скопировать статистику", "Copy statistics"),
    ("FlingPort — настройки", "FlingPort — Settings"),
    ("Оформление", "Appearance"), ("Основные", "General"), ("Пульт", "Remote"),
    ("Вид панели", "Panel layout"),
    ("Мини-приложения", "Mini apps"),
    ("Трансляция", "Casting"),
    ("Климат", "Climate"), ("Настроить климат…", "Set up climate…"),
    ("Температура из Home Assistant в мини-приложении", "Home Assistant's temperature in a mini app"),
    # Appearance
    ("Тема", "Theme"), ("Тёмные", "Dark"), ("Светлые", "Light"), ("Как в системе", "Match system"),
    ("Меняется вместе с системой", "Follows the system"),
    ("Днём:", "Day:"), ("Ночью:", "Night:"),
    ("Цвет акцента", "Accent colour"),
    ("Наборы", "Presets"), ("Значок приложения", "App icon"),
    ("Авторская", "Original"), ("Системная", "System"),
    ("Тема, цвет и значок сразу. Потом каждое можно поменять отдельно.",
     "A theme, a colour and an icon in one click. Each can be changed on its own afterwards."), ("Ночь", "Night"), ("Бумага", "Paper"),
    ("Лес", "Forest"), ("Море", "Sea"), ("Закат", "Sunset"), ("Графит", "Graphite"),
    ("Цвет акцента системы", "The system's accent"), ("Цвет темы", "Theme colour"),
    ("Из темы", "From the theme"),
    ("Синий", "Blue"), ("Фиолетовый", "Purple"), ("Розовый", "Pink"), ("Красный", "Red"),
    ("Оранжевый", "Orange"), ("Жёлтый", "Yellow"), ("Зелёный", "Green"), ("Бирюзовый", "Teal"),
    ("Графитовый", "Graphite"), ("Свой цвет", "Custom colour"),
    ("Нажмите на радугу или введите код цвета.", "Click the rainbow or type a colour code."),
    ("Только в тёмной теме.", "Dark themes only."),
    ("Чисто чёрный фон для OLED-экранов", "Pure black background for OLED screens"),
    # the themes' names (fling_themes.PRESETS; Graphite, Paper and Forest are above, Light is the app's)
    ("Полночь", "Midnight"), ("Чёрная", "Black"), ("Фьорд", "Fjord"), ("Мокко", "Mocha"),
    ("Иней", "Frost"), ("Латте", "Latte"), ("Шалфей", "Sage"),
    ("Предпросмотр", "Preview"),
    ("Наведите на тему для предпросмотра", "Hover a theme to preview"),
    ("Применить", "Apply"), ("Отменить", "Cancel"),
    ("Применится после перезапуска", "Applies after a restart"),
    ("Все окна и текст", "All windows and text"),
    ("Масштаб", "Scale"),
    # the preview's sample content
    ("Лоу-фай для работы и учёбы", "Lo-fi beats to work and study to"),
    ("YouTube · Гостиная", "YouTube · Living room"),   # the TV name alone is not a phrase: real TV names stay as they are
    # General
    ("Язык", "Language"),
    ("Нужен перезапуск", "Restarts FlingPort"),
    ("Панель, меню и окна. Названия ТВ и видео не переводятся.",
     "The panel, menus and windows. Names of TVs and videos are not translated."),
    ("Нужен перезапуск. «Как в системе» сейчас: ", "Restarts FlingPort. “Match system” is now: "),
    ("Значок в трее", "Icon in the tray"),
    ("Компактный вид", "Compact view"),
    ("Не закрывать по щелчку мимо", "Stay open when I click elsewhere"),
    ("Панель остаётся на экране, пока не нажмёте на значок в трее.",
     "The panel stays on the screen until you click the tray icon."),
    ("Уведомлять о связи", "Notify about the connection"),
    ("ТВ пропал или вернулся", "TV lost or back"),
    ("Отправка вкладок браузера", "Casting browser tabs"),
    ("Кнопка «Отправить эту вкладку» в панели", "The “Cast this tab” button in the panel"),
    ("Сборка ", "Build "), ("из исходников", "from source"), ("есть несохранённые изменения", "uncommitted changes"),
    ("Пройти знакомство снова", "Take the tour again"),
    ("Маленькая панель: что играет, главные кнопки, громкость.", "A small panel: what's playing, the main buttons, the volume."),
    ("Как пользоваться", "How to use"), ("Журнал FlingPort", "FlingPort log"), ("Папка настроек", "Settings folder"),
    # Remote
    ("ТВ не выбран", "No TV selected"),
    ("пульт связан", "remote paired"), ("пульт не связан", "remote not paired"),
    ("ADB подключён", "ADB connected"),
    ("Связь с ТВ, клавиатура и громкость приставки.",
     "TV link, keyboard and the box's volume."),
    ("Управлять с клавиатуры", "Control from the keyboard"),
    ("Fling Agent не установлен",
     "Fling Agent isn't installed"),
    ("Fling Agent: проверяю…", "Fling Agent: checking…"),
    ("проверка по ADB", "ADB check"),
    (" (вернул настройки сна)", " (put the sleep settings back)"),
    ("мало места", "low storage"), ("мало памяти", "low memory"), ("перегрев", "overheating"),
    ("слабый Wi‑Fi", "weak Wi‑Fi"), ("отладка выключена", "debugging off"),
    ("Только пока панель открыта; список клавиш — F1.",
     "Only while the panel is open; F1 lists the keys."),
    ("Во сне приставка остаётся в сети; расход чуть выше.",
     "Asleep, the box stays on the network; slightly more power."),
    ("ADB-консоль…", "ADB console…"),
    # Casting
    ("Горячая клавиша, уведомления и расширение браузера.",
     "Hotkey, notices and the browser extension."),
    ("Отправить вкладку", "Cast the tab"),
    ("Горячая клавиша действует и при закрытой панели.",
     "The hotkey works with the panel closed."),
    (" Нажмите, чтобы сменить.", " Click to change it."),
    ("Назначьте сочетание в настройках системы для команды:", "Set a shortcut in the system settings for the command:"),
    ("Нажмите сочетание…", "Press the keys…"), ("Нужен Win, Ctrl или Alt", "Needs Win, Ctrl or Alt"),
    (" занято другой программой, работает ", " is taken by another app; working: "),
    ("Не назначено", "Not set"),
    ("Все сочетания заняты другими программами.", "Every shortcut is taken by other apps."),
    ("Уведомлять о смене видео", "Notify when the video changes"),
    ("Только при закрытой панели", "Only with the panel closed"),
    ("Читает открытую вкладку и добавляет кнопку в браузер. Нужен перезапуск.",
     "Reads the open tab and adds a browser button. Needs a restart."),
    ("Установить расширение…", "Install the extension…"),
    # About
    ("Версия ", "Version "),
    ("Видео и вкладки — на ТВ, пульт — на компьютере.", "Videos and tabs on the TV, its remote on your computer."),
    ("Авторы", "Authors"),
    ("© 2026 orfixe и участники порта Fling", "© 2026 orfixe and the Fling port contributors"),
    ("Оригинальный Fling для macOS создали {a} и {b}", "The original Fling for macOS was made by {a} and {b}"),
    ("Лицензия MIT — для кода этого порта.", "MIT License, for the code of this port."),
    ("Лицензия", "License"), ("Сторонние компоненты", "Third-party notices"), ("Благодарности", "Credits"),
    ("Ссылки", "Links"), ("Исходный код", "Source code"), ("Сообщить о проблеме", "Report a problem"),
    ("Выпуски", "Releases"), ("Что нового", "What's new"),
    ("Проверить обновления", "Check for updates"), ("Проверяю…", "Checking…"),
    ("У вас последняя версия.", "You have the latest version."),
    ("Доступна версия ", "Version available: "), ("Скачать", "Download"),
    ("Скачайте и выполните в терминале:", "Download it, then run in a terminal:"),
    ("Проверить не удалось. Откройте «Выпуски» ниже.",
     "Couldn't check. Open “Releases” below."),
    ("Нет связи с GitHub. Попробуйте позже.", "GitHub can't be reached. Try again later."),
    ("Анимации", "Animations"), ("Всегда", "Always"), ("Выключены", "Off"),
    ("Выключены переменной FLING_NO_MOTION",
     "Turned off by the FLING_NO_MOTION variable"),
    ("Кроме открытия окон — оно как в системе", "Except window open/close, which follows the system"),
    ("В системе сейчас включены", "On in the system now"),
    ("В системе сейчас выключены", "Off in the system now"),
    ("Скопировать сведения", "Copy details"), ("Скопировано", "Copied"),
    ("Версии для отчёта о проблеме", "Versions for a bug report"),
]

_registered = False


def _register_phrases():
    global _registered
    if _registered or F is None:
        return
    _registered = True
    F.EN_PHRASES.extend(PHRASES + TF.PHRASES)
    F.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))     # tr() replaces the longest first


# ---------------------------------------------------------------- icons

def _dpr():
    s = QGuiApplication.primaryScreen()
    return s.devicePixelRatio() if s else 1.0


def icon(name, size=14, color=None, weight=1.6) -> QIcon:
    """Line icons for Settings (same drawing style as fling_app.glyph)."""
    color = QColor(color) if color is not None else QColor("#888")
    k = _dpr() * 2
    pm = QPixmap(int(size * k), int(size * k)); pm.setDevicePixelRatio(k)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint_icon(p, name, QRectF(0, 0, size, size), color, weight)
    p.end()
    return QIcon(pm)


def paint_icon(p: QPainter, name, r: QRectF, color: QColor, weight=1.6):
    """Icon `name` in `r`, optically bigger about its middle like every line icon (fling_iconfit)."""
    k = FIT.grow(("settings", name, weight),
                 lambda q, n: _paint_icon(q, name, QRectF(0, 0, n, n), QColor("black"), weight))
    p.save()
    FIT.scale_about(p, r, k)
    _paint_icon(p, name, r, color, weight)
    p.restore()


def _paint_icon(p: QPainter, name, r: QRectF, color: QColor, weight=1.6):
    import math
    s = r.width(); x0, y0 = r.x(), r.y()
    c = QPointF(x0 + s / 2, y0 + s / 2)
    # Home's stroke (fling_app.LINE: 1.4 px at 18 px) for every line icon; weight 1.6 = that line
    pen = QPen(color, 1.4 / 18 * s * weight / 1.6); pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.save(); p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)

    def at(fx, fy):
        return QPointF(x0 + s * fx, y0 + s * fy)

    if name == "gear":
        # a real cog: one outline (teeth to .41: with fling_iconfit's growth as big as the round
        # icons beside it, the ? in its circle)
        # 8 trapezoid teeth on a round body, and the hub hole
        teeth, R, r = 8, s * .41, s * .305          # tooth tips / body (root) radius
        tip, root = math.radians(11), math.radians(19)   # half-widths of a tooth at tip / root
        pt = lambda ang, rad: QPointF(c.x() + math.cos(ang) * rad, c.y() + math.sin(ang) * rad)
        cog = QPainterPath()
        step = 2 * math.pi / teeth
        for i in range(teeth):
            a = i * step - math.pi / 2
            if i == 0:
                cog.moveTo(pt(a - root, r))
            cog.lineTo(pt(a - tip, R))
            cog.lineTo(pt(a + tip, R))
            cog.lineTo(pt(a + root, r))
            nxt = a + step - root                    # along the body to the next tooth
            for k in range(1, 5):
                cog.lineTo(pt(a + root + (nxt - a - root) * k / 4, r))
        cog.closeSubpath()
        p.drawPath(cog)
        p.drawEllipse(c, s * .12, s * .12)
    elif name == "palette":
        pa = QPainterPath()
        pa.moveTo(at(.5, .1))
        pa.cubicTo(at(.82, .1), at(.92, .36), at(.88, .52))
        pa.cubicTo(at(.84, .66), at(.66, .6), at(.6, .7))
        pa.cubicTo(at(.54, .8), at(.66, .9), at(.5, .9))
        pa.cubicTo(at(.22, .9), at(.1, .7), at(.1, .5))
        pa.cubicTo(at(.1, .28), at(.28, .1), at(.5, .1))
        p.drawPath(pa)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
        for fx, fy in ((.32, .42), (.46, .28), (.64, .32), (.3, .62)):
            p.drawEllipse(at(fx, fy), s * .065, s * .065)
    elif name == "sliders":
        for fy, fx in ((.28, .66), (.5, .34), (.72, .58)):
            p.drawLine(at(.12, fy), at(.88, fy))
            p.setBrush(color); p.drawEllipse(at(fx, fy), s * .07, s * .07); p.setBrush(Qt.BrushStyle.NoBrush)
    elif name == "remote":
        p.drawRoundedRect(QRectF(x0 + s * .3, y0 + s * .08, s * .4, s * .84), s * .14, s * .14)
        p.drawEllipse(at(.5, .32), s * .1, s * .1)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
        for fy in (.58, .72):
            p.drawEllipse(at(.42, fy), s * .04, s * .04); p.drawEllipse(at(.58, fy), s * .04, s * .04)
    elif name == "cast":
        p.drawRoundedRect(QRectF(x0 + s * .1, y0 + s * .2, s * .8, s * .56), s * .08, s * .08)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
        tri = QPainterPath(); tri.moveTo(at(.42, .35)); tri.lineTo(at(.42, .61)); tri.lineTo(at(.63, .48))
        tri.closeSubpath(); p.drawPath(tri)
        p.setPen(pen); p.drawLine(at(.34, .88), at(.66, .88))
    elif name == "globe":
        p.drawEllipse(c, s * .38, s * .38)
        p.drawEllipse(c, s * .16, s * .38)
        p.drawLine(at(.13, .5), at(.87, .5))
    elif name == "moon":
        pa = QPainterPath()
        pa.addEllipse(c, s * .36, s * .36)
        cut = QPainterPath(); cut.addEllipse(at(.66, .34), s * .3, s * .3)
        p.drawPath(pa.subtracted(cut))
    elif name == "widgets":
        for fx in (.16, .55):
            for fy in (.16, .55):
                p.drawRoundedRect(QRectF(x0 + s * fx, y0 + s * fy, s * .29, s * .29), s * .06, s * .06)
    elif name == "layout":
        p.drawRoundedRect(QRectF(x0 + s * .2, y0 + s * .14, s * .6, s * .72), s * .1, s * .1)
        p.drawLine(at(.34, .36), at(.66, .36))
        p.drawLine(at(.34, .5), at(.66, .5))
        p.drawLine(at(.34, .64), at(.54, .64))
    elif name == "folder":
        pa = QPainterPath(); pa.moveTo(at(.12, .78)); pa.lineTo(at(.12, .24)); pa.lineTo(at(.4, .24)); pa.lineTo(at(.5, .36))
        pa.lineTo(at(.88, .36)); pa.lineTo(at(.88, .78)); pa.closeSubpath(); p.drawPath(pa)
    elif name == "info":
        p.drawEllipse(c, s * .38, s * .38)
        p.drawLine(at(.5, .46), at(.5, .7))
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(color); p.drawEllipse(at(.5, .32), s * .06, s * .06)
    elif name == "link":
        pa = QPainterPath(); pa.moveTo(at(.44, .2)); pa.lineTo(at(.2, .2)); pa.lineTo(at(.2, .8))
        pa.lineTo(at(.8, .8)); pa.lineTo(at(.8, .56)); p.drawPath(pa)
        p.drawLine(at(.5, .5), at(.82, .18))
        pa = QPainterPath(); pa.moveTo(at(.6, .18)); pa.lineTo(at(.82, .18)); pa.lineTo(at(.82, .4)); p.drawPath(pa)
    elif name == "refresh":
        p.drawArc(QRectF(x0 + s * .18, y0 + s * .18, s * .64, s * .64), 60 * 16, 270 * 16)
        pa = QPainterPath(); pa.moveTo(at(.56, .1)); pa.lineTo(at(.68, .22)); pa.lineTo(at(.54, .32)); p.drawPath(pa)
    elif name == "copy":
        p.drawRoundedRect(QRectF(x0 + s * .32, y0 + s * .3, s * .5, s * .56), s * .08, s * .08)
        pa = QPainterPath(); pa.moveTo(at(.2, .66)); pa.lineTo(at(.2, .2)); pa.lineTo(at(.6, .2))
        p.drawPath(pa)
    elif name == "check":
        pa = QPainterPath(); pa.moveTo(at(.24, .52)); pa.lineTo(at(.42, .7)); pa.lineTo(at(.76, .32))
        p.drawPath(pa)
    elif name == "chevron":
        pa = QPainterPath(); pa.moveTo(at(.28, .4)); pa.lineTo(at(.5, .62)); pa.lineTo(at(.72, .4))
        p.drawPath(pa)
    elif name == "search":
        p.drawEllipse(at(.43, .43), s * .27, s * .27)
        p.drawLine(at(.63, .63), at(.86, .86))
    elif name == "install":
        p.drawLine(at(.5, .12), at(.5, .6))
        pa = QPainterPath(); pa.moveTo(at(.32, .43)); pa.lineTo(at(.5, .61)); pa.lineTo(at(.68, .43)); p.drawPath(pa)
        pa = QPainterPath(); pa.moveTo(at(.16, .64)); pa.lineTo(at(.16, .84)); pa.lineTo(at(.84, .84))
        pa.lineTo(at(.84, .64)); p.drawPath(pa)
    elif name == "terminal":
        p.drawRoundedRect(QRectF(x0 + s * .1, y0 + s * .18, s * .8, s * .64), s * .1, s * .1)
        pa = QPainterPath(); pa.moveTo(at(.27, .38)); pa.lineTo(at(.39, .5)); pa.lineTo(at(.27, .62)); p.drawPath(pa)
        p.drawLine(at(.47, .63), at(.7, .63))
    elif name in ("chain", "unlink"):
        apart = name == "unlink"
        d, ln = (.2, .4) if apart else (.12, .5)          # centre offset from the middle, link length
        for k in (-1, 1):
            p.save()
            p.translate(at(.5 + k * d, .5 - k * d)); p.rotate(-45)
            p.drawRoundedRect(QRectF(-s * ln / 2, -s * .13, s * ln, s * .26), s * .13, s * .13)
            p.restore()
        if apart:                                          # sparks where the links parted
            p.drawLine(at(.36, .36), at(.27, .27)); p.drawLine(at(.64, .64), at(.73, .73))
    elif name == "sun":
        p.drawEllipse(c, s * .15, s * .15)
        for i in range(8):
            a = math.radians(i * 45)
            p.drawLine(QPointF(c.x() + math.cos(a) * s * .27, c.y() + math.sin(a) * s * .27),
                       QPointF(c.x() + math.cos(a) * s * .38, c.y() + math.sin(a) * s * .38))
    elif name == "apps":
        for fx, fy in ((.16, .16), (.56, .16), (.16, .56), (.56, .56)):
            p.drawRoundedRect(QRectF(x0 + s * fx, y0 + s * fy, s * .28, s * .28), s * .07, s * .07)
    elif name == "store":
        pa = QPainterPath(); pa.moveTo(at(.2, .34)); pa.lineTo(at(.8, .34)); pa.lineTo(at(.76, .86))
        pa.lineTo(at(.24, .86)); pa.closeSubpath(); p.drawPath(pa)
        p.drawArc(QRectF(x0 + s * .35, y0 + s * .12, s * .3, s * .4), 0, 180 * 16)
    elif name == "app_x":
        p.drawRoundedRect(QRectF(x0 + s * .12, y0 + s * .16, s * .76, s * .68), s * .1, s * .1)
        p.drawLine(at(.39, .39), at(.61, .61)); p.drawLine(at(.61, .39), at(.39, .61))
    elif name == "code":
        pa = QPainterPath(); pa.moveTo(at(.32, .3)); pa.lineTo(at(.12, .5)); pa.lineTo(at(.32, .7)); p.drawPath(pa)
        pa = QPainterPath(); pa.moveTo(at(.68, .3)); pa.lineTo(at(.88, .5)); pa.lineTo(at(.68, .7)); p.drawPath(pa)
        p.drawLine(at(.56, .22), at(.44, .78))
    elif name == "wifi":
        for rr in (.14, .3, .46):
            p.drawArc(QRectF(x0 + s * (.5 - rr), y0 + s * (.8 - rr), s * rr * 2, s * rr * 2), 45 * 16, 90 * 16)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(color); p.drawEllipse(at(.5, .8), s * .06, s * .06)
    elif name == "bolt":
        pa = QPainterPath(); pa.moveTo(at(.58, .08)); pa.lineTo(at(.22, .56)); pa.lineTo(at(.48, .56))
        pa.lineTo(at(.42, .92)); pa.lineTo(at(.78, .42)); pa.lineTo(at(.52, .42)); pa.closeSubpath()
        p.drawPath(pa)
    elif name == "exclaim":
        p.drawLine(at(.5, .2), at(.5, .58))
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(color); p.drawEllipse(at(.5, .78), s * .07, s * .07)
    elif name == "key":
        p.drawEllipse(at(.3, .5), s * .18, s * .18)
        p.drawLine(at(.48, .5), at(.92, .5)); p.drawLine(at(.88, .5), at(.88, .68)); p.drawLine(at(.7, .5), at(.7, .64))
    elif name == "xmark":
        p.drawLine(at(.3, .3), at(.7, .7)); p.drawLine(at(.7, .3), at(.3, .7))
    p.restore()


# every name paint_icon draws (fling_app falls back to its own glyph() for the others)
ICONS = frozenset({"gear", "palette", "sliders", "remote", "cast", "globe", "moon", "info", "link", "refresh",
                   "copy", "check", "chevron", "search", "install", "terminal", "chain", "unlink", "sun",
                   "apps", "app_x", "code", "wifi", "bolt", "exclaim", "xmark", "store", "key", "folder", "layout"})


def tile_icon(name, tint, size=22) -> QIcon:
    """macOS-like sidebar tile: a white line icon on a coloured rounded square
    (tint None = the FlingPort logo)."""
    k = _dpr() * 2
    pm = QPixmap(int(size * k), int(size * k)); pm.setDevicePixelRatio(k)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if tint is None:
        p.drawPixmap(QRectF(0, 0, size, size), F.logo_pixmap(size, dpr=k), QRectF(0, 0, size * k, size * k))
    else:
        g = QLinearGradient(0, 0, 0, size)
        top = QColor(tint).lighter(118); g.setColorAt(0, top); g.setColorAt(1, QColor(tint))
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(g)
        p.drawRoundedRect(QRectF(0, 0, size, size), size * .24, size * .24)
        m = size * .18
        paint_icon(p, name, QRectF(m, m, size - 2 * m, size - 2 * m), QColor("white"), 1.9)
    p.end()
    return QIcon(pm)


# ---------------------------------------------------------------- small widgets

def _css(c):
    return F.Theme.css(c)


def _a(c: QColor, a: float) -> QColor:
    c = QColor(c); c.setAlphaF(a); return c


def heading(text, px=None):
    return F.label(text, px or F.H1_PX, weight=QFont.Weight.Bold)


def section(text):
    l = F.label(text, 11, F.T.fg_a(0.55), QFont.Weight.DemiBold)
    l.setContentsMargins(2, 6, 0, 0)
    return l


def note(text, px=11):
    l = F.label(text, px, F.T.fg_a(0.58), wrap=True)
    return l


def card():
    box = QFrame(); box.setObjectName("card")
    box.setStyleSheet(F.card_css("card"))
    lay = QVBoxLayout(box); lay.setContentsMargins(14, 12, 14, 12); lay.setSpacing(8)
    return box, lay


def button(text, on, primary=False, icon_name=None):
    b = QPushButton()
    b.setText(text)
    b.setFont(F.font(12, QFont.Weight.DemiBold if primary else QFont.Weight.Normal))
    b.setFixedHeight(F.BTN_H)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    T = F.T
    b.setStyleSheet(F.primary_css() if primary else F.secondary_css())
    if icon_name:
        F.lead_icon(b, icon(icon_name, 14, T.on_primary if primary else T.on_tonal), 14)
    b.clicked.connect(on)
    return b


WHY_SILENT = {
    "no_network": "Компьютер не подключён к домашней сети. Включите Wi-Fi или подключите кабель.",
    "other_network": "Похоже, ТВ в другой сети. Подключите компьютер и ТВ к одному роутеру.",
    "vpn": "Домашнюю сеть перехватывает VPN. Разрешите в нём доступ к локальной сети или выключите его.",
    "vpn_or_off": "ТВ выключен или его закрывает VPN. Проверьте ТВ, затем разрешите в VPN доступ к локальной сети.",
    "off": "Сеть компьютера в порядке. Скорее всего, ТВ выключен или отключился от сети.",
}


class NetworkStats(QFrame):
    """Show the current session's rolling summary without starting any network requests."""
    def __init__(self, state):
        super().__init__()
        self.state = state
        self.setObjectName("card")
        self.setStyleSheet(F.card_css("card"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        layout.addWidget(F.label(F.tr("Диагностика сети"), 12.5, weight=QFont.Weight.DemiBold))
        self.status = F.label("", 12, wrap=True)
        layout.addWidget(self.status)
        self.reason = F.label("", 12, wrap=True)        # why it doesn't answer, and what to do
        self.reason.hide()
        layout.addWidget(self.reason)
        # the numbers are for a bug report: folded away until somebody asks for them
        self.fold = button("", lambda: self._fold(self.details.isHidden()))
        self.fold.setAccessibleName(F.tr("Подробности"))
        layout.addWidget(self.fold, 0, Qt.AlignmentFlag.AlignLeft)
        self.details = F.label("", 12, F.T.fg_a(0.75), wrap=True)
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.details)
        self.wall = F.label("", 12, wrap=True)          # Windows Firewall keeps our files from the TV
        self.wall_button = button(F.tr("Открыть брандмауэр Windows"), FW.open_settings, icon_name="gear")   # shown on Windows only
        for w in (self.wall, self.wall_button):
            w.hide()
        self._wall_at = 0.0
        layout.addWidget(self.wall)
        layout.addWidget(self.wall_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.copy_button = button(F.tr("Скопировать статистику"), self.copy_stats, icon_name="copy")
        layout.addWidget(self.copy_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.timer = QTimer(self, interval=2000)
        self.timer.timeout.connect(self.refresh)
        self.feedback = QTimer(self, interval=1800, singleShot=True)
        self.feedback.timeout.connect(lambda: self.copy_button.setText(F.tr("Скопировать статистику")))
        self._fold(False)

    def _fold(self, show: bool):
        self.fold.setText(F.tr("Подробности") + (" ▴" if show else " ▾"))
        self.details.setVisible(show)
        self.copy_button.setVisible(show)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def refresh(self):
        device = getattr(self.state, "device", None)
        online = self.state.tv_status(device) if device else None
        status = "Телевизор не выбран" if not device else {
            True: "Выбранный ТВ на связи", False: "Выбранный ТВ не отвечает"
        }.get(online, "Состояние ТВ пока неизвестно")
        self.status.setText(F.tr(status))
        why = WHY_SILENT.get(F.SV.NT.why_silent(device["ip"])) if device and online is False else None
        self.reason.setText(F.tr(why) if why else "")
        self.reason.setVisible(bool(why))
        if time.monotonic() - self._wall_at > 10:       # the rules are read anew after a trip to Windows' page
            self._wall_at = time.monotonic()
            wall = FW.text(FW.check(), F.tr)
            F.set_verbatim(self.wall, wall)
            for w in (self.wall, self.wall_button):
                w.setVisible(bool(wall))
        data = self.state.probe_summary()
        self.copy_button.setEnabled(bool(data["checks"]))
        if not data["checks"]:
            self.details.setText(F.tr("Пока нет завершённых проверок."))
            return
        fields = (("Последние проверки (до 60)", "checks"), ("Ошибки проверки", "errors"),
                  ("Пропущено, пока компьютер спал", "stale"))
        lines = [F.tr(label) + " — " + str(data[key]) for label, key in fields]
        ms = data["p95_ms"]                              # 95 % of the checks were as quick as this
        lines.append(F.tr("Проверка всех ТВ занимает не больше (секунд)") + " — "
                     + (F.tr("нет данных") if ms is None else f"{ms / 1000:.2f}"))
        F.set_verbatim(self.details, "\n".join(lines))     # translated above, piece by piece: once is enough

    def copy_stats(self):
        QApplication.clipboard().setText(
            "\n".join(w.text() for w in (self.status, self.reason, self.wall, self.details) if w.text()).replace("\u200b", ""))   # Thai: fling_smallfit
        self.copy_button.setText(F.tr("Скопировано"))
        self.feedback.start()


class HotkeyButton(QPushButton):
    """The "Cast tab" key: click, then press the new combination (Esc: keep the old one)."""
    MODS = ((Qt.KeyboardModifier.MetaModifier, 8), (Qt.KeyboardModifier.ControlModifier, 2),
            (Qt.KeyboardModifier.AltModifier, 1), (Qt.KeyboardModifier.ShiftModifier, 4))
    picked = pyqtSignal(str)
    cancelled = pyqtSignal()
    listening_now = pyqtSignal()

    def __init__(self, text):
        super().__init__(text)
        self.shown = text
        self.listening = False
        fm = self.fontMetrics()
        self.setFixedWidth(max(fm.horizontalAdvance(F.tr(t)) for t in
                                 ("Нажмите сочетание…", "Нужен Win, Ctrl или Alt", "Ctrl+Alt+Shift+F12")) + 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(F.font(12, QFont.Weight.DemiBold))
        T = F.T
        self.setStyleSheet(f"QPushButton{{color:{_css(T.fg)};background:{_css(T.fg_a(0.08))};"
                           f"border:1px solid {_css(T.fg_a(0.14))};border-radius:6px;padding:3px 8px}}"
                           f"QPushButton:hover{{border-color:{_css(T.accent)}}}")
        self.clicked.connect(self.listen)

    def set_key(self, text):
        self.shown = text
        self.setText(text)

    def listen(self):
        if self.listening:
            return
        self.listening = True
        self.listening_now.emit()          # the old key is let go, or Windows would keep it from us
        self.setText("Нажмите сочетание…")
        self.grabKeyboard()

    def _done(self, picked=None):
        self.listening = False
        self.releaseKeyboard()
        self.setText(self.shown)
        if picked:
            self.picked.emit(picked)
        else:
            self.cancelled.emit()

    def focusOutEvent(self, e):
        if self.listening:
            self._done()
        super().focusOutEvent(e)

    def keyPressEvent(self, e):
        if not self.listening:
            return super().keyPressEvent(e)
        if e.key() == Qt.Key.Key_Escape:
            return self._done()
        mods = 0
        for qm, m in self.MODS:
            if e.modifiers() & qm:
                mods |= m
        vk = e.nativeVirtualKey()           # the key's place, so the Russian layout gives the same letter
        if not (0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A or 0x70 <= vk <= 0x87):
            names = [n for n, m in P.HOTKEY_MODS if mods & m]
            self.setText("+".join(names) + "+…" if names else "Нажмите сочетание…")
            return
        text = P.hotkey_label(mods, vk)
        if P.hotkey_parse(text) is None:
            self.setText("Нужен Win, Ctrl или Alt")
            return
        self._done(text)

    def keyReleaseEvent(self, e):
        if not self.listening:
            super().keyReleaseEvent(e)


def link_button(text, url_or_fn, icon_name="link"):
    """Flat accent-coloured link with a small icon."""
    b = QPushButton()
    b.setText(text)
    b.setFont(F.font(12))
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setIcon(icon(icon_name, 13, F.T.accent)); b.setIconSize(QSize(13, 13))
    b.setFixedHeight(26)
    b.setStyleSheet(f"QPushButton{{border:none;border-radius:6px;padding:0 8px;text-align:left;"
                    f"background:transparent;color:{_css(F.T.accent)};{F.T.link_css}}}"
                    f"QPushButton:hover{{background:{_css(F.T.acc_a(0.14))}}}")
    if isinstance(url_or_fn, str):
        b.setToolTip(url_or_fn)
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(url_or_fn)))
    else:
        b.clicked.connect(url_or_fn)
    return b


class Toggle(QAbstractButton):
    """An on/off switch (macOS style)."""

    def __init__(self, on=False):
        super().__init__()
        self.setCheckable(True); self.setChecked(bool(on))
        self.setFixedSize(36, 21)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._knob = F.Tween(self, lambda _: self.update(), 1.0 if on else 0.0)
        self.toggled.connect(lambda c: self._knob.to(1.0 if c else 0.0, now=not self.isVisible()))

    def sizeHint(self):
        return QSize(36, 21)

    def paintEvent(self, e):
        T = F.T
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        on = self.isChecked()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.accent if on else T.fg_a(0.2 if self.underMouse() else 0.16))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 4
        k = self._knob.v
        if 0 < k < 1:                                   # the track takes the accent on the way
            p.setBrush(T.fg_a(0.16)); p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            p.setOpacity(k); p.setBrush(T.accent); p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            p.setOpacity(1.0)
        x = r.left() + 2 + (r.width() - 4 - d) * k
        p.setBrush(QColor(0, 0, 0, 40)); p.drawEllipse(QRectF(x, r.top() + 2.6, d, d))
        # white, but on a near-white track (a colourless accent on a dark theme) the knob is dark
        p.setBrush(F.Theme.mix(QColor("white"), T.on_accent, k)); p.drawEllipse(QRectF(x, r.top() + 2, d, d))
        if self.hasFocus():
            p.setPen(QPen(T.acc_a(0.5), 1.5)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)


def agent_line(state, ip: str) -> str:
    """Fling Agent on this TV in a few words, for the TV line in Settings → Remote:
    "Fling Agent ✓", "Fling Agent: мало места (348 MB)", "Fling Agent не установлен"…"""
    if not ip:
        return ""
    import fling_tvagent as AG
    res = (getattr(state, "tv_health", None) or {}).get(ip)
    if not res:
        if not state.adb_ok():
            return ""
        import fling_tvicons as TI
        return F.tr("Fling Agent не установлен") if not TI.allowed(state.conf)             else F.tr("Fling Agent: проверяю…")
    probs = [(c, d) for c, d in res["problems"] if c not in AG.FIXABLE]
    name = "Fling Agent" if res.get("source") == "app" else F.tr("проверка по ADB")
    if not probs:
        return name + " ✓" + (F.tr(" (вернул настройки сна)") if res.get("fixed") else "")
    short = {"disk_low": "мало места", "ram_low": "мало памяти", "hot": "перегрев", "wifi_weak": "слабый Wi‑Fi",
             "adb_off": "отладка выключена"}
    return name + ": " + ", ".join(F.tr(short.get(c, c)) + (f" ({d})" if d else "") for c, d in probs)


def toggle_row(title, desc, on, changed, weight=QFont.Weight.DemiBold):
    """A titled switch with a quiet description under it. `weight`: the title's (a row that stands
    among section headings, not in a card of its own, is plain: bold it would outweigh them)."""
    w = QWidget()
    h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(12)
    v = QVBoxLayout(); v.setSpacing(2); v.setContentsMargins(0, 0, 0, 0)
    t = F.label(title, 12.5, weight=weight)
    t.setWordWrap(True)
    v.addWidget(t)
    w.desc = None
    if desc:
        w.desc = note(desc)
        v.addWidget(w.desc)
    h.addLayout(v, 1)
    sw = Toggle(on)
    sw.setAccessibleName(F.tr(title))
    if desc:
        sw.setAccessibleDescription(F.tr(desc))
    sw.toggled.connect(changed)
    h.addWidget(sw, 0, Qt.AlignmentFlag.AlignTop)
    w.toggle = sw
    return w


# ---------------------------------------------------------------- the panel, in miniature

class PreviewPanel(QWidget):
    """A small drawing of the FlingPort panel in a given palette: header, what is on the TV,
    the modes, the d-pad, volume, the keyboard key and the footer."""

    W, H = 256, 390

    def __init__(self):
        super().__init__()
        self.setFixedSize(self.W, self.H)
        self.r = None

    def set_palette(self, r: dict):
        self.r = r
        self.update()

    def paintEvent(self, e):
        if not self.r:
            return
        r = self.r
        bg, fg, acc, dark = r["bg"], r["fg"], r["accent"], r["dark"]
        tr = F.tr
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        W = self.W
        panel = QRectF(6.5, 4.5, W - 13, self.H - 13)
        # soft shadow, then the panel itself
        for i, a in ((6, 10), (4, 16), (2, 24)):
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(0, 0, 0, a))
            p.drawRoundedRect(panel.adjusted(-i / 2, -i / 4, i / 2, i), 12 + i / 2, 12 + i / 2)
        p.setPen(QPen(_a(fg, 0.16), 1)); p.setBrush(bg)
        p.drawRoundedRect(panel, 10, 10)
        L, R = panel.left() + 12, panel.right() - 12

        # the same colour roles as the panel's keys take (fling_themes.tonal): what is shown here is
        # what "Apply" gives, whatever the accent (a pale pink key stays pale, graphite stays grey)
        tn = {k: QColor(v) for k, v in TH.tonal(acc.name(), bg.name(), dark).items()}

        def width(s, px, weight=QFont.Weight.Normal):
            return QFontMetricsF(F.font(px, weight)).horizontalAdvance(tr(s))

        def text(x, y, w, h, s, px, col, weight=QFont.Weight.Normal, align=Qt.AlignmentFlag.AlignLeft,
                 underline=False):
            f = F.font(px, weight)
            f.setUnderline(underline)
            t, fm = tr(s), QFontMetricsF(f)
            if fm.horizontalAdvance(t) > w:               # a longer language: cut at the end with "…", never both sides
                t = fm.elidedText(t, Qt.TextElideMode.ElideRight, w)
            p.setPen(col); p.setFont(f)
            p.drawText(QRectF(x, y, w, h), int(align | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine), t)

        def glyph(name, x, y, size, col, weight=1.7):
            pm = F.glyph(name, size, col, weight).pixmap(QSize(int(size), int(size)))
            p.drawPixmap(QRectF(x, y, size, size), pm, QRectF(pm.rect()))

        # the panel's smallest words, drawn at its size and shrunk: a font this small is not to be had
        def word_w(s, weight=QFont.Weight.Normal):
            return QFontMetricsF(F.font(11, weight)).horizontalAdvance(s)

        def small(need, room):
            return min(0.8, room / need)

        def words(cx, cy, s, u, col, weight=QFont.Weight.Normal):
            n = word_w(s, weight) + 4
            p.save(); p.translate(cx, cy); p.scale(u, u)
            p.setPen(col); p.setFont(F.font(11, weight))
            p.drawText(QRectF(-n / 2, -9, n, 18), int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextSingleLine), s)
            p.restore()

        y = panel.top() + 9
        # header: "Remote | ● LIVE", the panel's segmented control, the second window, "Menu"
        key, on_key = tn["tonal"], tn["on_tonal"]                     # every key
        pill, on_pill = tn["primary_container"], tn["on_primary_container"]   # the chosen item, OK
        mw = min(70.0, width(tr("Меню") + " ▾", 9) + 12)              # "Menu" takes its own width…
        live_w = width("LIVE", 9.5) + 16
        pw = min(max(44.0, width("Пульт", 9.5, QFont.Weight.DemiBold) + 14), R - mw - 8 - 26 - 8 - L - 4 - live_w)
        cast = tr(F.SidePill.LABEL[0])                               # its word too, where there is room
        cast_w = word_w(cast, QFont.Weight.DemiBold)
        u = small(cast_w, R - mw - 8 - 8 - (L + pw + live_w + 4) - 12)
        side_w = cast_w * u + 12 if u >= 0.65 else 26
        side_x = R - mw - 8 - side_w
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(tn["surface2"])      # …and "Remote" what is left of the row
        p.drawRoundedRect(QRectF(L, y, pw + live_w + 4, 22), F.SEG_R, F.SEG_R)
        p.setBrush(pill); p.drawRoundedRect(QRectF(L + 2, y + 2, pw, 18), F.SEG_PILL_R, F.SEG_PILL_R)
        text(L + 5, y + 2, pw - 6, 18, "Пульт", 9.5, on_pill, QFont.Weight.DemiBold, Qt.AlignmentFlag.AlignHCenter)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#ff453a"))
        p.drawEllipse(QPointF(L + pw + 9, y + 11), 2.5, 2.5)
        text(L + pw + 15, y + 2, live_w - 12, 18, "LIVE", 9.5, _a(fg, 0.7), QFont.Weight.Normal)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(_a(acc, 0.13))       # the second window's button, hidden state
        p.drawRoundedRect(QRectF(side_x, y, side_w, 22), F.SEG_R, F.SEG_R)
        ink = acc if dark else F.Theme.mix(acc, fg, 0.25)
        if u >= 0.65:
            words(side_x + side_w / 2, y + 11, cast, u, ink, QFont.Weight.DemiBold)
        else:
            glyph("casting", side_x + 7, y + 5, 12, ink)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(tn["surface2"])
        p.drawRoundedRect(QRectF(R - mw, y, mw, 22), F.SEG_R, F.SEG_R)
        text(R - mw, y + 2, mw, 18, tr("Меню") + " ▾", 9, _a(fg, 0.8), align=Qt.AlignmentFlag.AlignHCenter)
        y += 30
        # the remote: what is on the TV with "More" and the power key, the modes, the ring, volume, keyboard
        text(L, y, 120, 12, "На телевизоре", 9, _a(fg, 0.6))
        text(L, y + 13, 120, 16, "YouTube", 11.5, fg, QFont.Weight.DemiBold)
        red = QColor(F.PowerKey.RED)
        solid = TH.is_reddish(acc)                       # as PowerKey: among reddish keys the power key is solid
        kw_ = min(max(60.0, width("Питание", 9, QFont.Weight.DemiBold) + 32), 96.0)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(key)
        more = tr("Ещё") + " ▾"
        mo = width(more, 9, QFont.Weight.DemiBold) + 16
        if mo <= 66:                                     # its word, or dots, as in the panel
            p.drawRoundedRect(QRectF(R - kw_ - 12 - mo, y + 3, mo, 24), 12, 12)
            text(R - kw_ - 12 - mo, y + 3, mo, 24, more, 9, on_key, QFont.Weight.DemiBold, Qt.AlignmentFlag.AlignHCenter)
        else:
            p.drawEllipse(QRectF(R - kw_ - 36, y + 3, 24, 24))
            glyph("more", R - kw_ - 30, y + 9, 12, on_key)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(F.PowerKey.DEEP) if solid else _a(red, 0.16))
        p.drawRoundedRect(QRectF(R - kw_, y + 3, kw_, 24), 12, 12)
        ink = QColor("white") if solid else red
        glyph("power", R - kw_ + 8, y + 9, 12, ink)
        text(R - kw_ + 23, y + 3, kw_ - 30, 24, "Питание", 9, ink, QFont.Weight.DemiBold, Qt.AlignmentFlag.AlignHCenter)
        y += 40
        # the modes: Arrows chosen; a longer word takes a wider tab, as in the panel
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(tn["surface2"])
        p.drawRoundedRect(QRectF(L, y, R - L, 22), F.SEG_R, F.SEG_R)
        modes = ("Стрелки", "Мышь", "Цифры", "Медиа")
        need = [width(m, 8.5, QFont.Weight.DemiBold if i == 0 else QFont.Weight.Normal) for i, m in enumerate(modes)]
        room = R - L - 4
        spare = (room - sum(need)) / len(modes)
        tabs = [n + spare for n in need] if spare >= 6 else [room * (n + 6) / (sum(need) + 6 * len(modes)) for n in need]
        x = L + 2
        for i, (name, tw) in enumerate(zip(modes, tabs)):
            if i == 0:
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(pill)
                p.drawRoundedRect(QRectF(x, y + 2, tw, 18), F.SEG_PILL_R, F.SEG_PILL_R)
            text(x + 2, y + 2, tw - 4, 18, name, 8.5, on_pill if i == 0 else _a(fg, 0.7),
                 QFont.Weight.DemiBold if i == 0 else QFont.Weight.Normal, Qt.AlignmentFlag.AlignHCenter)
            x += tw
        y += 32
        # the ring with OK
        cx = (L + R) / 2
        d = 118
        ring = QRectF(cx - d / 2, y, d, d)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(tn["surface1"]); p.drawEllipse(ring)
        rc = ring.center()
        for name, ox, oy in (("up", 0, -1), ("down", 0, 1), ("left", -1, 0), ("right", 1, 0)):
            q = QPointF(rc.x() + ox * 40, rc.y() + oy * 40)          # chevrons on the ring, as in the panel
            glyph(name, q.x() - 7, q.y() - 7, 14, _a(fg, 0.66), 2.0)
        p.setBrush(pill); p.drawEllipse(rc, 18, 18)
        text(rc.x() - 18, rc.y() - 18, 36, 36, "OK", 9.5, on_pill, QFont.Weight.DemiBold, Qt.AlignmentFlag.AlignHCenter)
        y += d + 10
        # Back · Home: both as wide as the longer word needs
        bw = min(max(80.0, max(width(w_, 9.5, QFont.Weight.DemiBold) for w_ in ("Назад", "Домой")) + 40), (R - L - 8) / 2)
        for name, word, x in (("back", "Назад", cx - 4 - bw), ("home", "Домой", cx + 4)):
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(key); p.drawRoundedRect(QRectF(x, y, bw, 24), 12, 12)
            ww = min(width(word, 9.5, QFont.Weight.DemiBold), bw - 34)
            x0 = x + (bw - ww - 17) / 2
            glyph(name, x0, y + 6, 12, on_key)
            text(x0 + 17, y, ww + 1, 24, word, 9.5, on_key, QFont.Weight.DemiBold)
        y += 36
        # volume
        glyph("spk_wave", L, y, 14, _a(fg, 0.6), 1.3)
        bar = QRectF(L + 24, y + 5, R - L - 62, 4)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(key); p.drawRoundedRect(bar, 2, 2)
        p.setBrush(tn["primary"]); p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * .2, 4), 2, 2)
        p.drawEllipse(QPointF(bar.left() + bar.width() * .2, bar.center().y()), 4.5, 4.5)
        text(R - 34, y, 34, 14, "20%", 9, _a(fg, 0.75), QFont.Weight.DemiBold, Qt.AlignmentFlag.AlignRight)
        y += 26
        # keyboard
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(key); p.drawRoundedRect(QRectF(L, y, R - L, 24), 6, 6)
        kw = min(width("Ввести текст", 10), R - L - 40)
        glyph("type", cx - kw / 2 - 12, y + 6, 12, on_key)
        text(cx - kw / 2 + 6, y, kw + 2, 24, "Ввести текст", 10, on_key)
        y += 36
        p.fillRect(QRectF(L, y, R - L, 1), _a(fg, 0.13)); y += 8
        # footer: status dot · TV name · Connection, theme, Settings with their words
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#30d158") if dark else QColor("#28c840"))
        p.drawEllipse(QPointF(L + 3, y + 11), 3, 3)
        name = ("Гостиная" if F.LANG == "ru" else "Living room") + " ▾"
        tools = (("gear", tr("Настройки")), ("palette", tr("Тема")), ("tv_plus", tr("Подключение…").rstrip(".…")))
        room = R - L - 12 - width(name, 10.5) - 8 - 2 * 5
        x = R
        for icon_name, word in tools:
            ww = small(sum(word_w(w_) for _, w_ in tools), room) * word_w(word)
            F.line_icon(icon_name, 14, _a(fg, 0.75)).paint(p, QRectF(x - ww / 2 - 7, y - 1, 14, 14).toRect())
            words(x - ww / 2, y + 19.5, word, ww / word_w(word), _a(fg, 0.75))
            x -= ww + 5
        text(L + 12, y + 2, x - L - 12, 18, name, 10.5, fg)
        p.end()


class ThemeCard(QWidget):
    """A theme to pick: a swatch that looks like a tiny panel, and its name."""

    picked = pyqtSignal(str)
    hovered = pyqtSignal(str)        # "" when the mouse leaves

    W, H = 100, 68

    def __init__(self, pid: str, swatch):
        super().__init__()
        self.pid = pid
        self.swatch = swatch            # () -> list of palette dicts (two for "as the system")
        self.selected = False
        # "Match system" is wider than a swatch in some languages
        name = QFontMetricsF(F.font(11, QFont.Weight.DemiBold)).horizontalAdvance(self.title())
        self.setFixedSize(max(self.W, round(name) + 2), self.H)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def set_selected(self, on):
        if on != self.selected:
            self.selected = on
            self.update()

    def title(self):
        return F.tr("Как в системе") if self.pid == "auto" else TH.name(self.pid, tr=F.tr)

    def enterEvent(self, e):
        self.hovered.emit(self.pid); self.update()

    def leaveEvent(self, e):
        self.hovered.emit(""); self.update()

    def focusInEvent(self, e):
        self.hovered.emit(self.pid); self.update()

    def focusOutEvent(self, e):
        self.hovered.emit(""); self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.picked.emit(self.pid)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.picked.emit(self.pid)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        T = F.T
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        sw = QRectF((self.width() - self.W) // 2 + 3, 3, self.W - 6, 44)
        pals = self.swatch()
        clip = QPainterPath(); clip.addRoundedRect(sw, 8, 8)
        p.save(); p.setClipPath(clip)
        if len(pals) == 2:                    # as the system: dark and light halves, on a diagonal
            self._mini(p, sw, pals[1])
            half = QPainterPath(); half.moveTo(sw.topLeft()); half.lineTo(sw.right() - 20, sw.top())
            half.lineTo(sw.left() + 20, sw.bottom()); half.lineTo(sw.bottomLeft()); half.closeSubpath()
            p.setClipPath(half, Qt.ClipOperation.IntersectClip)
            self._mini(p, sw, pals[0])
        else:
            self._mini(p, sw, pals[0])
        p.restore()
        hover = self.underMouse() or self.hasFocus()
        if self.selected:
            p.setPen(QPen(T.accent, 2.2)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(sw.adjusted(-1.6, -1.6, 1.6, 1.6), 9.5, 9.5)
        else:
            p.setPen(QPen(T.fg_a(0.32 if hover else 0.14), 1)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(sw.adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        p.setPen(T.accent if self.selected else T.fg_a(0.85 if hover else 0.72))
        p.setFont(F.font(11, QFont.Weight.DemiBold if self.selected else QFont.Weight.Normal))
        p.drawText(QRectF(0, sw.bottom() + 3, self.width(), self.H - sw.bottom() - 3),
                   int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter), self.title())
        p.end()

    @staticmethod
    def _mini(p, r: QRectF, pal):
        bg, fg, acc = pal["bg"], pal["fg"], pal["accent"]
        p.fillRect(r, bg)
        x, y = r.left() + 8, r.top() + 8
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(acc.darker(115) if pal["dark"] else acc)
        p.drawRoundedRect(QRectF(x, y, 22, 16), 3, 3)              # artwork
        p.setBrush(_a(fg, 0.85)); p.drawRoundedRect(QRectF(x + 28, y + 1, 40, 4), 2, 2)
        p.setBrush(_a(fg, 0.4)); p.drawRoundedRect(QRectF(x + 28, y + 9, 26, 3.5), 1.75, 1.75)
        y2 = r.top() + 31
        p.setBrush(_a(fg, 0.16)); p.drawRoundedRect(QRectF(x, y2, r.width() - 18, 3), 1.5, 1.5)
        p.setBrush(acc); p.drawRoundedRect(QRectF(x, y2, (r.width() - 18) * .45, 3), 1.5, 1.5)
        p.setBrush(_a(fg, 0.1)); p.drawEllipse(QPointF(r.right() - 15, r.top() + 16), 7, 7)
        p.setBrush(acc); p.drawEllipse(QPointF(r.right() - 15, r.top() + 16), 2.6, 2.6)


class AccentDot(QAbstractButton):
    """One accent colour to pick: a filled circle, ringed when chosen."""

    hovered = pyqtSignal(str)

    def __init__(self, key: str, color_fn):
        super().__init__()
        self.key, self.color_fn = key, color_fn
        self.setCheckable(True)
        self.setFixedSize(27, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def enterEvent(self, e):
        self.hovered.emit(self.key)

    def leaveEvent(self, e):
        self.hovered.emit("")

    def paintEvent(self, e):
        T = F.T
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        rad = 9
        if self.key == "auto":                          # the system's colour with a screen mark
            sys_c = self.color_fn()
            fill = sys_c if sys_c is not None else T.fg_a(0.25)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(fill); p.drawEllipse(c, rad, rad)
            ink = QColor("black") if QColor(fill).lightness() > 150 else QColor("white")
            p.setPen(QPen(ink, 1.3)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(c.x() - 5, c.y() - 4, 10, 6.5), 1.2, 1.2)
            p.drawLine(QPointF(c.x() - 2.5, c.y() + 4.6), QPointF(c.x() + 2.5, c.y() + 4.6))
        elif self.key == "custom":                      # any colour: a rainbow, the chosen one inside
            g = QConicalGradient(c, 90)
            for i, col in enumerate(RAINBOW):
                g.setColorAt(i / (len(RAINBOW) - 1), QColor(col))
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(g); p.drawEllipse(c, rad, rad)
            own = self.color_fn()
            p.setBrush(T.bg); p.drawEllipse(c, 5.4, 5.4)
            if own is not None:
                p.setBrush(own); p.drawEllipse(c, 4, 4)
            else:
                p.setPen(QPen(T.fg_a(0.8), 1.5))
                p.drawLine(QPointF(c.x() - 2.6, c.y()), QPointF(c.x() + 2.6, c.y()))
                p.drawLine(QPointF(c.x(), c.y() - 2.6), QPointF(c.x(), c.y() + 2.6))
        elif self.key == "theme":                       # the theme's own colour, on the theme
            own, bg = self.color_fn()
            p.setPen(QPen(T.fg_a(0.2), 1)); p.setBrush(bg); p.drawEllipse(c, rad, rad)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(own); p.drawEllipse(c, 5, 5)
        else:
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(self.color_fn()); p.drawEllipse(c, rad, rad)
        if self.isChecked():
            p.setPen(QPen(T.fg_a(0.85), 2)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, rad + 3, rad + 3)
        elif self.underMouse():
            p.setPen(QPen(T.fg_a(0.3), 1.5)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, rad + 3, rad + 3)
        p.end()


RAINBOW = ("#ff3b30", "#ff9500", "#ffcc00", "#34c759", "#00c7be", "#007aff", "#5856d6",
           "#af52de", "#ff2d55", "#ff3b30")


class ColorField(QWidget):
    """Hue left to right, saturation top to bottom; click or drag to pick."""

    picked = pyqtSignal(str)
    W, H = 300, 96

    def __init__(self):
        super().__init__()
        self.setFixedSize(self.W, self.H)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.hue, self.sat = 210, 220
        self._img = None

    def set_color(self, hex_color: str):
        h, s, _, _ = QColor(hex_color).getHsl()
        self.hue, self.sat = max(h, 0), max(s, 40)
        self.update()

    def _image(self):
        if self._img is None or self._img.size() != self.size():
            w, h = self.width(), self.height()
            img = QImage(w, h, QImage.Format.Format_RGB32)
            # at lightness 128 the HSL colour is grey blended with the full hue by saturation
            hue = QLinearGradient(0.5, 0, max(1, w - 1) + 0.5, 0)
            for d in (0, 60, 120, 180, 240, 300, 359):
                hue.setColorAt(d / 359, QColor.fromHsl(d, 255, 128))
            grey = QLinearGradient(0, 0.5, 0, max(1, h - 1) + 0.5)
            grey.setColorAt(0, QColor(128, 128, 128, 0))
            grey.setColorAt(1, QColor(128, 128, 128, 255 - 40))
            p = QPainter(img)
            p.fillRect(img.rect(), hue)
            p.fillRect(img.rect(), grey)
            p.end()
            self._img = img
        return self._img

    def _at(self, pos):
        x = min(max(pos.x(), 0), self.width() - 1)
        y = min(max(pos.y(), 0), self.height() - 1)
        self.hue = round(359 * x / max(1, self.width() - 1))
        self.sat = round(255 - (255 - 40) * y / max(1, self.height() - 1))
        self.update()
        self.picked.emit(QColor.fromHsl(self.hue, self.sat, 128).name())

    def mousePressEvent(self, e):
        self._at(e.position())

    def mouseMoveEvent(self, e):
        if e.buttons():
            self._at(e.position())

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QPainterPath(); clip.addRoundedRect(QRectF(self.rect()), 8, 8)
        p.setClipPath(clip)
        p.drawImage(0, 0, self._image())
        p.setClipping(False)
        x = self.hue / 359 * (self.width() - 1)
        y = (255 - self.sat) / (255 - 40) * (self.height() - 1)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 120), 3)); p.drawEllipse(QPointF(x, y), 7, 7)
        p.setPen(QPen(QColor("white"), 2)); p.drawEllipse(QPointF(x, y), 7, 7)
        p.end()


# ---------------------------------------------------------------- the window

class SettingsScroll(QScrollArea):
    """A page: it scrolls down, never sideways (fling_reflow puts what is too wide under one another)."""

    def __init__(self):
        super().__init__()
        self._kept, self._tried = {}, None
        self.horizontalScrollBar().rangeChanged.connect(self._too_wide)

    def _too_wide(self, _lo, hi):
        """A row that came later, or longer words in it: once more, one try for each such width."""
        now = (self.viewport().width(), hi)
        if hi > 0 and now != self._tried:
            self._tried = now
            QTimer.singleShot(0, self.fit)

    def fit(self):
        page = self.widget()
        if page is None or page.layout() is None:
            return
        RF.F = F
        m = page.layout().contentsMargins()
        RF.fit(page.layout(), self.viewport().width() - m.left() - m.right(), self._kept)
        page.layout().activate()

    def resizeEvent(self, event):
        self.fit()                       # before the area gives the page its size: else it keeps the old, wider one
        super().resizeEvent(event)


class SettingsWindow(QWidget):
    def __init__(self, state, holder=None):
        super().__init__(None, Qt.WindowType.Window)
        T = F.T
        self.state, self.holder = state, holder
        self.setWindowTitle(F.tr("FlingPort — настройки"))
        self.setWindowIcon(F.tray_icon())
        pal = self.palette(); pal.setColor(self.backgroundRole(), T.bg); self.setPalette(pal)
        self.setAutoFillBackground(True)
        F.fit_window(self, 940, 680, 720, 460)      # smaller screens / bigger scaling: it shrinks, pages scroll

        root = QHBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        # sidebar
        side = QFrame(); side.setObjectName("side"); side.setFixedWidth(200)
        side.setStyleSheet(f"QFrame#side{{background:{_css(T.fg_a(0.035))};"
                           f"border-right:1px solid {_css(T.fg_a(0.08))}}}")
        sl = QVBoxLayout(side); sl.setContentsMargins(10, 14, 10, 12); sl.setSpacing(2)
        brand = QHBoxLayout(); brand.setContentsMargins(6, 0, 0, 10); brand.setSpacing(9)
        logo = QLabel(); logo.setPixmap(F.logo_pixmap(30, dpr=_dpr()))
        logo.setFixedSize(30, 30)
        brand.addWidget(logo)
        self.brand_text = QWidget()
        bt = QVBoxLayout(self.brand_text); bt.setContentsMargins(0, 0, 0, 0); bt.setSpacing(0)
        bt.addWidget(F.label("FlingPort", 14, weight=QFont.Weight.Bold))
        bt.addWidget(F.label(F.tr("Версия ") + F.VERSION, 10.5, T.fg_a(0.5)))
        brand.addWidget(self.brand_text, 1)
        sl.addLayout(brand)
        self.nav = {}
        group = QButtonGroup(self); group.setExclusive(True)
        for key, title, ic, tint in PAGES:
            b = QPushButton()
            b.setText(title)
            b.setAccessibleName(F.tr(title))
            b.setIcon(tile_icon(ic, tint, 20)); b.setIconSize(QSize(20, 20))
            b.setCheckable(True)
            b.setFont(F.font(12.5))
            b.setFixedHeight(32)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setStyleSheet(
                f"QPushButton{{border:none;border-radius:7px;padding:0 8px;text-align:left;"
                f"background:transparent;color:{_css(T.fg)}}}"
                f"QPushButton:hover{{background:{_css(T.fg_a(0.06))}}}"
                f"QPushButton:checked{{background:{_css(T.acc_a(0.2))};color:{_css(T.fg)}}}")
            b.clicked.connect(lambda _=False, k=key: self.show_page(k))
            group.addButton(b)
            sl.addWidget(b)
            self.nav[key] = b
        sl.addStretch(1)
        # "Remote access" is long in Greek: the list is as wide as its longest name
        self._side_w = max(200, max(b.sizeHint().width() for b in self.nav.values()) + 24)
        side.setFixedWidth(self._side_w)
        self._side = F.SMALL.side_scroll(side)
        root.addWidget(self._side)

        self.stack = QStackedWidget()
        self.pages = {}
        for key, *_ in PAGES:
            page = getattr(self, "_page_" + key)()
            self.pages[key] = page
            self.stack.addWidget(self._scroll(page))
        main = QVBoxLayout(); main.setContentsMargins(0, 0, 0, 0); main.setSpacing(0)
        main.addWidget(self.stack, 1)
        main.addWidget(self.look_bar)
        root.addLayout(main, 1)
        self.show_page("appearance")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        F.SMALL.side_icons(self._side, self._side_w, self.nav.values(), [self.brand_text],
                           self.width() < F.SMALL.NARROW)

    @staticmethod
    def _scroll(w):
        area = SettingsScroll(); area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        w.setObjectName("page")
        area.setStyleSheet("QScrollArea{background:transparent;border:none}"
                           "QWidget#qt_scrollarea_viewport{background:transparent}"
                           "QWidget#page{background:transparent}")
        area.setWidget(w)
        return area

    @staticmethod
    def _page():
        w = QWidget()
        v = QVBoxLayout(w); v.setContentsMargins(*F.PAGE_MARGINS); v.setSpacing(F.PAGE_SPACING)
        return w, v

    def show_page(self, key):
        if key not in self.pages:
            key = "appearance"
        self.nav[key].setChecked(True)
        F.turn_page(self.stack, self.stack.widget([k for k, *_ in PAGES].index(key)))
        self._sync_bar()
        if key == "remote":
            self._sync_remote()
        elif key == "tailscale":
            self.pages[key]._tailnet.refresh()
        elif key == "keys":
            self.pages[key]._keys.refresh()

    def _save(self, **kw):
        conf = self.state.conf
        for k, v in kw.items():
            if v is None:
                conf.pop(k, None)
            else:
                conf[k] = v
        F.save_conf(conf)

    def _restart_into(self, page):
        self._save(reopen_settings=page)
        F.restart_ui()

    def _page_layout(self):
        import fling_layout as LY
        return LY.LayoutPage(self.state, self.holder, heading, section, note)

    def _view_switch(self, lay):
        """Mini, Standard or Studio (fling_studio): at once, no restart and no "Apply"."""
        panel = getattr(self.state, "_panel_ref", None)
        if panel is None:
            return
        import fling_panelboard as BOARD
        ST = F.ST
        lay.addWidget(section("Вид приложения"))
        now = ST.MODES.index(ST.mode(self.state.conf))
        about = note(ST.ABOUT[ST.MODES[now]][0])

        def pick(i):
            about.setText(ST.ABOUT[ST.MODES[i]][0])
            ST.choose(panel, ST.MODES[i])
        self.view_seg = TL.Picker([(ST.NAMES[m][0], lambda p, r, m=m: BOARD.view(p, r, m)) for m in ST.MODES],
                                  now, pick, cols=3, pic=(84, 52))
        self.view_seg.setAccessibleName(F.tr("Вид приложения"))
        self.view_seg.setMaximumWidth(420)
        lay.addWidget(self.view_seg)
        lay.addWidget(about)

    AMOLED_HINT = "Чисто чёрный фон для OLED-экранов"

    def _page_appearance(self):
        T = F.T
        w, v = self._page()
        v.addWidget(heading("Оформление"))
        c = self.state.conf
        self.saved = {k: c.get(k, d) for k, d in (("theme", "auto"), ("theme_dark", "dark"),
                                                  ("theme_light", "light"), ("accent", "auto"),
                                                  ("amoled", False))}
        self.saved["amoled"] = bool(self.saved["amoled"])
        key = c.get("icon_set")
        self.saved["icon_set"] = key if isinstance(key, str) and key in TH.ICON_SETS else "fling"
        self.saved["ui_scale"] = P.ui_scale(c)
        self.custom = c["accent"] if TH.is_custom(c.get("accent")) else \
            (c.get("accent_custom") if TH.is_custom(c.get("accent_custom")) else None)
        self.saved_custom = self.custom
        self.pend = dict(self.saved)
        self.hover_theme = self.hover_accent = ""
        self.sys_accent = F.system_accent()
        self.sys_dark = F.system_dark(QApplication.instance())

        body = QHBoxLayout(); body.setSpacing(22); body.setContentsMargins(0, 0, 0, 0)
        left = QVBoxLayout(); left.setSpacing(8); left.setContentsMargins(0, 0, 0, 0)
        self.cards = {}

        self._view_switch(left)

        # the ready sets first: one click gives a theme, an accent and an icon that go together
        left.addWidget(section("Наборы"))
        sets = QGridLayout(); sets.setSpacing(4); sets.setContentsMargins(0, 0, 0, 0)
        self.set_keys = {}
        for n, (key, (title, *_)) in enumerate(TH.ICON_SETS.items()):
            b = QToolButton()
            b.setCheckable(True)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.setText(" " + F.tr(title))
            b.setFont(F.font(11))
            b.setIconSize(QSize(20, 20))
            b.setFixedHeight(32)
            # the columns share the width equally whatever the words are (the grid's stretch below);
            # a button's own width only counts where the row is too narrow for four equal ones
            b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            b.setAccessibleName(F.tr("Наборы") + " · " + F.tr(title))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"QToolButton{{border:1px solid {_css(T.fg_a(0.10))};border-radius:9px;"
                            f"padding:0 4px;color:{_css(T.fg)};background:{_css(T.fg_a(0.04))}}}"
                            f"QToolButton:hover{{background:{_css(T.fg_a(0.09))}}}"
                            f"QToolButton:checked{{border-color:{_css(T.accent)};background:{_css(T.acc_a(0.14))}}}")
            b.clicked.connect(lambda _, k=key: self._pick_set(k))
            self.set_keys[key] = b
            sets.addWidget(b, n // 4, n % 4)
            sets.setColumnStretch(n % 4, 1)
        sets_box = QWidget(); sets_box.setLayout(sets); sets_box.setMaximumWidth(420)
        left.addWidget(sets_box)
        left.addWidget(note("Тема, цвет и значок сразу. Потом каждое можно поменять отдельно."))

        # as the system: the card, and which theme to use by day / by night
        left.addWidget(section("Тема"))
        auto_row = QHBoxLayout(); auto_row.setSpacing(14)
        auto_row.addWidget(self._card("auto"), 0, Qt.AlignmentFlag.AlignTop)
        av = QVBoxLayout(); av.setSpacing(6); av.setContentsMargins(0, 2, 0, 0)
        av.addWidget(note("Меняется вместе с системой"))
        self.pick_dark = self._variant_button("theme_dark", TH.DARK_IDS)
        self.pick_light = self._variant_button("theme_light", TH.LIGHT_IDS)
        g = QGridLayout(); g.setHorizontalSpacing(8); g.setVerticalSpacing(5)
        g.addWidget(F.label("Днём:", 11.5, T.fg_a(0.7)), 0, 0)
        g.addWidget(self.pick_light, 0, 1)
        g.addWidget(F.label("Ночью:", 11.5, T.fg_a(0.7)), 1, 0)
        g.addWidget(self.pick_dark, 1, 1)
        g.setColumnStretch(2, 1)
        av.addLayout(g)
        av.addStretch(1)
        auto_row.addLayout(av, 1)
        left.addLayout(auto_row)

        for title, ids in (("Тёмные", TH.DARK_IDS), ("Светлые", TH.LIGHT_IDS)):
            left.addWidget(section(title))
            grid = QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(8)
            for i, pid in enumerate(ids):
                grid.addWidget(self._card(pid), i // 3, i % 3)
            grid.setColumnStretch(3, 1)
            left.addLayout(grid)
            if ids is TH.DARK_IDS:
                self.amoled_row = toggle_row("AMOLED", self.AMOLED_HINT, self.pend["amoled"],
                                             self._pick_amoled, weight=QFont.Weight.Normal)
                self.amoled_row.setContentsMargins(2, 4, 0, 0)
                left.addWidget(self.amoled_row)

        icons = QHBoxLayout()
        icons.setSpacing(3)
        self.icon_keys = {}
        for key, (title, *_) in TH.ICON_SETS.items():
            b = QToolButton()
            b.setCheckable(True)
            b.setFixedSize(32, 32)
            b.setIconSize(QSize(22, 22))
            b.setToolTip(F.tr(title))
            b.setAccessibleName(F.tr("Значок приложения") + " · " + F.tr(title))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet("QToolButton{border:1px solid transparent;border-radius:8px;}"
                            f"QToolButton:hover{{background:{_css(T.fg_a(0.08))}}}"
                            f"QToolButton:checked{{border-color:{_css(T.accent)};background:{_css(T.acc_a(0.14))}}}")
            b.clicked.connect(lambda _, k=key: self._pick_icon(k))
            self.icon_keys[key] = b
            icons.addWidget(b)
        icons.addStretch(1)
        left.addWidget(section("Значок приложения"))
        left.addLayout(icons)
        left.addWidget(section("Цвет акцента"))
        ar = QHBoxLayout(); ar.setSpacing(0); ar.setContentsMargins(0, 0, 0, 0)
        self.dots = {}
        tips = {"auto": "Цвет акцента системы", "theme": "Цвет темы"}
        tips["custom"] = "Свой цвет"
        for key in ("auto", "theme", *TH.ACCENTS, "custom"):
            d = AccentDot(key, self._dot_color(key))
            d.setToolTip(tips.get(key) or TH.ACCENT_NAMES[key])
            d.clicked.connect(lambda _=False, k=key: self._pick_accent(k))
            d.hovered.connect(self._hover_accent)
            ar.addWidget(d)
            self.dots[key] = d
        ar.addStretch(1)
        left.addLayout(ar)
        self.custom_box = QWidget()
        cb = QVBoxLayout(self.custom_box); cb.setContentsMargins(2, 4, 0, 0); cb.setSpacing(8)
        self.field = ColorField()
        self.field.picked.connect(self._pick_custom)
        cb.addWidget(self.field)
        hr = QHBoxLayout(); hr.setSpacing(8)
        self.hex = QLineEdit()
        self.hex.setFont(F.font(12, mono=True))
        self.hex.setFixedSize(96, F.BTN_H)
        self.hex.setMaxLength(7)
        self.hex.setPlaceholderText("#3a8dde")
        self.hex.setStyleSheet(F.field_css())
        self.hex.editingFinished.connect(self._hex_entered)
        hr.addWidget(self.hex)
        hr.addWidget(note("Нажмите на радугу или введите код цвета."), 1)
        cb.addLayout(hr)
        self.custom_box.setVisible(TH.is_custom(self.pend["accent"]))
        left.addWidget(self.custom_box)

        # the size of everything: the panel, its keys, every other window (applied by a restart)
        left.addWidget(section("Масштаб"))
        sw = QWidget()
        sv = QVBoxLayout(sw); sv.setContentsMargins(2, 0, 0, 0); sv.setSpacing(6)
        sr = QHBoxLayout(); sr.setContentsMargins(0, 0, 0, 0)
        self.scales = self._scales()
        self.scale_seg = F.Segmented([f"{round(k * 100)}%" for k in self.scales],
                                     self.scales.index(self.pend["ui_scale"]), self._pick_scale, focus=True)
        sr.addWidget(self.scale_seg); sr.addStretch(1)
        sv.addLayout(sr)
        sv.addWidget(note("Все окна и текст"))
        left.addWidget(sw)

        left.addWidget(section("Анимации"))
        left.addWidget(self._motion_row())
        left.addStretch(1)
        body.addLayout(left, 1)

        right = QVBoxLayout(); right.setSpacing(6); right.setContentsMargins(0, 0, 0, 0)
        self.preview_title = F.label("", 11, T.fg_a(0.55), QFont.Weight.DemiBold)
        self.preview_title.setContentsMargins(8, 6, 0, 0)
        self.preview_title.setWordWrap(True)
        self.preview_title.setFixedWidth(PreviewPanel.W)
        right.addWidget(self.preview_title)
        self.preview = PreviewPanel()
        right.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignHCenter)
        hint = note("Наведите на тему для предпросмотра", 10.5)
        hint.setFixedWidth(PreviewPanel.W - 12)
        hint.setContentsMargins(8, 0, 0, 0)
        right.addWidget(hint)
        right.addStretch(1)
        body.addLayout(right, 0)
        v.addLayout(body, 1)

        self.look_bar = QFrame(); self.look_bar.setObjectName("lookbar")
        self.look_bar.setStyleSheet(f"QFrame#lookbar{{background:{_css(T.surface1)};"
                                    f"border-top:1px solid {_css(T.fg_a(0.08))}}}")
        bar = QHBoxLayout(self.look_bar); bar.setSpacing(8)
        m = F.PAGE_MARGINS
        bar.setContentsMargins(m[0], 10, m[2], 10)
        bar.addWidget(note("Применится после перезапуска", 11), 1)
        self.b_cancel = button("Отмена", self._cancel)
        self.b_apply = button("Применить", self._apply, primary=True)
        F.add_confirm(bar, self.b_apply, self.b_cancel)
        self.look_bar.setVisible(False)
        self._refresh_look()
        return w

    def _motion_row(self):
        """Works at once, unlike the theme above: no restart."""
        w = QWidget()
        v = QVBoxLayout(w); v.setContentsMargins(2, 0, 0, 0); v.setSpacing(6)
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0)
        self.motion_seg = F.Segmented([F.tr("Как в системе"), F.tr("Всегда"), F.tr("Выключены")],
                                      F.MO.MODES.index(F.MO.mode()), self._set_motion, focus=True)
        self.motion_seg.setEnabled(not F.MO.forced_off())
        row.addWidget(self.motion_seg); row.addStretch(1)
        v.addLayout(row)
        self.motion_note = note("")
        v.addWidget(self.motion_note)
        self._motion_text()
        t = QTimer(w, interval=1000)                       # the system's switch may change meanwhile
        t.timeout.connect(lambda: self.motion_note.isVisible() and self._motion_text())
        t.start()
        return w

    def _motion_text(self):
        m = F.MO.mode()
        if F.MO.forced_off():
            s = "Выключены переменной FLING_NO_MOTION"
        elif m == "off":
            s = ""                                         # nothing to add
        elif m == "on":
            s = "Кроме открытия окон — оно как в системе"
        elif F.MO.system():
            s = "В системе сейчас включены"
        else:
            s = "В системе сейчас выключены"
        s = F.tr(s)
        if self.motion_note.text() != s:
            self.motion_note.setText(s)
        self.motion_note.setVisible(bool(s))                # «Выключены»: nothing to say

    def _set_motion(self, i):
        m = F.MO.MODES[i]
        self._save(motion=None if m == "system" else m)
        F.MO.set_mode(m)
        self._motion_text()

    def _card(self, pid):
        card_ = ThemeCard(pid, lambda pid=pid: self._card_palettes(pid))
        card_.picked.connect(self._pick_theme)
        card_.hovered.connect(self._hover_theme)
        self.cards[pid] = card_
        return card_

    def _variant_button(self, key, ids):
        T = F.T
        b = QToolButton()
        b.setFont(F.font(11.5))
        b.setFixedHeight(24)
        b.setMinimumWidth(116)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        b.setStyleSheet(F.outline_css(6, "padding:0 22px 0 9px;", "QToolButton", extra="text-align:left")
                        + "QToolButton::menu-indicator{image:none;width:0}")
        chev = QLabel(b); chev.setPixmap(icon("chevron", 12, T.fg_a(0.6)).pixmap(QSize(12, 12)))
        chev.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        b._chev = chev
        m = QMenu(b)
        for pid in ids:
            a = m.addAction(TH.name(pid, tr=F.tr), lambda pid=pid: self._pick_variant(key, pid))
            a.hovered.connect(lambda pid=pid: self._hover_theme(pid))
        m.aboutToHide.connect(lambda: self._hover_theme(""))
        b.setMenu(m)
        old_resize = b.resizeEvent

        def resize(e, b=b):
            b._chev.move(b.width() - 19, (b.height() - 12) // 2)
            old_resize(e)
        b.resizeEvent = resize
        return b

    def _dot_color(self, key):
        if key == "auto":
            return lambda: self.sys_accent
        if key == "custom":
            def mine():
                if not self.custom:
                    return None
                dark = TH.PRESETS[TH.preset_for(self._look(), self.sys_dark)][2]
                return TH.readable(QColor(self.custom), dark)
            return mine
        if key == "theme":
            def own():
                pid = TH.preset_for(self._look(), self.sys_dark)
                pr = TH.PRESETS[pid]
                return QColor(pr[5]), QColor(pr[3])
            return own
        def col():
            dark = TH.PRESETS[TH.preset_for(self._look(), self.sys_dark)][2]
            return QColor(TH.ACCENTS[key][0 if dark else 1])
        return col

    def _look(self, theme=None, accent=None):
        c = dict(self.pend)
        if theme:
            c["theme"] = theme
        if accent:
            c["accent"] = accent
        return c

    def _resolve(self, conf):
        return TH.resolve(conf, self.sys_dark, self.sys_accent)

    def _card_palettes(self, pid):
        if pid == "auto":                       # by night | by day
            return [TH.resolve(self._look("auto"), True, self.sys_accent),
                    TH.resolve(self._look("auto"), False, self.sys_accent)]
        return [self._resolve(self._look(pid))]

    def _pick_icon(self, key):
        self.pend["icon_set"] = key
        self._refresh_look()

    def _pick_set(self, key):
        _, theme, accent, *_ = TH.ICON_SETS[key]
        self.pend.update(icon_set=key, theme=theme, accent=accent, amoled=key == "night")
        self.custom_box.hide()
        self._refresh_look()

    def _pick_theme(self, pid):
        self.pend["theme"] = pid
        self._refresh_look()

    def _pick_variant(self, key, pid):
        self.pend[key] = pid
        self.pend["theme"] = "auto"           # choosing the day / night theme means "as the system"
        self._refresh_look()

    def _pick_accent(self, key):
        if key == "custom":
            self.custom_box.setVisible(True)
            if not self.custom:
                return
            key = self.custom
        else:
            self.custom_box.setVisible(False)
        self.pend["accent"] = key
        self._refresh_look()

    def _pick_custom(self, hex_color):
        self.custom = hex_color
        self.pend["accent"] = hex_color
        self.hex.setText(hex_color)
        self._refresh_look()

    def _hex_entered(self):
        t = self.hex.text().strip()
        if t and not t.startswith("#"):
            t = "#" + t
        if TH.is_custom(t):
            self.field.set_color(t)
            self._pick_custom(t.lower())
        elif self.custom:
            self.hex.setText(self.custom)

    def _pick_amoled(self, on):
        self.pend["amoled"] = bool(on)
        self._refresh_look()

    def _scales(self):
        """The scales on offer: those at which the Settings window still fits this screen
        (so there is a way back), and the one in use."""
        now = self.saved["ui_scale"]
        scr = QGuiApplication.primaryScreen()
        av = scr.availableGeometry() if scr else None
        fits = [k for k in P.UI_SCALES
                if k <= 1.0 or av is None
                or (av.width() * now / k >= 720 and av.height() * now / k >= 460)]   # fit_window's least
        return sorted({*fits, now})

    def _pick_scale(self, i):
        self.pend["ui_scale"] = self.scales[i]
        self._refresh_look()

    def _hover_theme(self, pid):
        self.hover_theme = pid
        self._refresh_preview()

    def _hover_accent(self, key):
        self.hover_accent = key
        self._refresh_preview()

    def _refresh_preview(self):
        look = self._look(self.hover_theme or None, self.hover_accent or None)
        r = self._resolve(look)
        self.preview.set_palette(r)
        shown = self.hover_theme or self.pend["theme"]
        name = TH.name(r["id"], tr=F.tr)
        if shown == "auto":
            name = F.tr("Как в системе") + " · " + name
        F.set_verbatim(self.preview_title, F.tr("Предпросмотр") + " · " + name)     # translated already

    def _refresh_look(self):
        accent = self._resolve({**self.pend, "accent": "auto"})["accent"]
        for key, b in self.icon_keys.items():
            b.setIcon(QIcon(F.logo_pixmap(22, dpr=_dpr(), icon_set=key, accent=accent)))
            b.setChecked(key == self.pend["icon_set"])
            _, theme, acc, *_ = TH.ICON_SETS[key]
            sb = self.set_keys[key]
            sb.setIcon(b.icon())
            if not sb.minimumWidth():                  # its word and icon never cut: the least it can be
                sb.setMinimumWidth(sb.sizeHint().width())
            sb.setChecked(key == self.pend["icon_set"] and theme == self.pend["theme"] and acc == self.pend["accent"]
                          and (key == "night") == bool(self.pend["amoled"]))
        for pid, c in self.cards.items():
            c.set_selected(pid == self.pend["theme"])
            c.update()
        is_custom = TH.is_custom(self.pend["accent"])
        for key, d in self.dots.items():
            d.setChecked(key == ("custom" if is_custom else self.pend["accent"]))
            d.update()
        if self.custom and self.hex.text() != self.custom:
            self.hex.setText(self.custom)
            self.field.set_color(self.custom)
        light_only = self.pend["theme"] in TH.LIGHT_IDS
        self.amoled_row.setEnabled(not light_only)
        # what the switch does; on a light theme, why it is off
        self.amoled_row.desc.setText("Только в тёмной теме." if light_only else self.AMOLED_HINT)
        if self.amoled_row.toggle.isChecked() != self.pend["amoled"]:
            self.amoled_row.toggle.blockSignals(True)
            self.amoled_row.toggle.setChecked(self.pend["amoled"])
            self.amoled_row.toggle.blockSignals(False)
        self.pick_dark.setText(TH.name(self.pend["theme_dark"], tr=F.tr))
        self.pick_light.setText(TH.name(self.pend["theme_light"], tr=F.tr))
        self._sync_bar()
        self._refresh_preview()

    def _sync_bar(self):
        if hasattr(self, "look_bar") and hasattr(self, "stack"):
            on_page = self.stack.currentIndex() == 0
            self.look_bar.setVisible(on_page and self.pend != self.saved)

    def _cancel(self):
        self.pend = dict(self.saved)
        self.custom = self.saved_custom
        if not self.custom:
            self.hex.clear()
        self.custom_box.setVisible(TH.is_custom(self.pend["accent"]))
        self.scale_seg._select(self.scales.index(self.pend["ui_scale"]))
        self._refresh_look()

    def _apply(self):
        if self.pend == self.saved:
            return
        extra = {"accent_custom": self.custom} if self.custom else {}
        pend = dict(self.pend)
        if not pend["amoled"]:
            pend["amoled"] = None
        if abs(pend["ui_scale"] - 1.0) < 0.001:          # the default: nothing of ours to keep
            pend["ui_scale"] = None
        self._save(**pend, **extra)
        self._restart_into("appearance")

    def _page_general(self):
        T = F.T
        w, v = self._page()
        v.addWidget(heading("Основные"))
        box, outer = card()
        top = QHBoxLayout(); top.setSpacing(12)
        top.addWidget(F.label("Язык", 12.5, weight=QFont.Weight.DemiBold), 1)
        now_key = QPushButton()                         # the flag and the name, readable in any language
        now_key.setFont(F.font(12)); now_key.setFixedHeight(F.BTN_H)
        now_key.setCursor(Qt.CursorShape.PointingHandCursor)
        now_key.setStyleSheet(F.outline_css(pad="padding:0 12px;"))
        top.addWidget(now_key)
        outer.addLayout(top)
        fold = QWidget()                                # chosen once, in the way every other time
        lay = QVBoxLayout(fold); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(8)
        fold.hide()
        outer.addWidget(fold)
        lay.addWidget(note("Панель, меню и окна. Названия ТВ и видео не переводятся."))
        # saved pref (auto vs explicit code), not the resolved F.LANG
        cur = self.state.conf.get("lang") or "auto"
        if cur != "auto" and not fling_langs.known(cur):     # a tag ("de-DE") or a code we no longer have
            cur = fling_langs.from_tag(cur) or "auto"
        flag = getattr(F, "flag_icon", None)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setFixedHeight(7 * F.BTN_H + 6 * 6)
        area.setStyleSheet("QScrollArea{background:transparent;border:none}"
                           "QWidget#qt_scrollarea_viewport{background:transparent}")
        wrap = QWidget()
        grid = QGridLayout(wrap)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        self.lang_keys = {}
        for i, (code, title) in enumerate(fling_langs.choices(include_auto=True)):
            b = QPushButton()
            self.lang_keys[code] = b
            # The flag, the name and the pale "partial" are labels on the key, centred together: a
            # key's own text has one colour. The resolved language is already shown below.
            title = F.tr(title) if code == "auto" else title
            mark = F.lang_mark(code)
            on = code == cur
            row = QHBoxLayout(b)
            row.setContentsMargins(10, 0, 10, 0)
            row.setSpacing(0)
            row.addStretch(1)
            if flag is not None:
                pic = QLabel()
                pic.setPixmap(flag(code, fling_flags.ICON_W, fling_flags.ICON_H).pixmap(
                    QSize(fling_flags.ICON_W, fling_flags.ICON_H), b.devicePixelRatioF()))
                row.addWidget(pic)
                row.addSpacing(8)
            name = F.label("", 12, T.fg,
                           QFont.Weight.DemiBold if on else QFont.Weight.Normal)
            F.set_verbatim(name, title)
            row.addWidget(name)
            b.lang_name, b.lang_mark, b.lang_on = title, mark, on
            if mark:
                row.addSpacing(7)
                tag = F.label("", 11, T.fg_a(0.58))
                F.set_verbatim(tag, mark)
                row.addWidget(tag)
                b.setToolTip("Переведена часть текстов, остальное по-английски")
            row.addStretch(1)
            for kid in b.findChildren(QLabel):
                kid.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            b.setAccessibleName(f"{title}, {mark}" if mark else title)
            b.setMinimumWidth(row.sizeHint().width())
            b.setFixedHeight(F.BTN_H)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(F.outline_css(pad="padding:0 10px;") + (
                f"QPushButton{{background:{_css(T.acc_a(0.16))};border-color:{_css(T.accent)};"
                f"color:{_css(T.accent)}}}" if on else ""))
            if not on:
                b.clicked.connect(lambda _=False, c=code: self._set_lang(c))
            grid.addWidget(b, i // 2, i % 2)
        area.setWidget(wrap)
        wrap.setAutoFillBackground(False)              # the scroll area turns it on: the card must show through
        lay.addWidget(area)
        on_key = self.lang_keys.get(cur)
        if on_key is not None:                         # the chosen one is in sight, not somewhere below
            def center_language():
                bar = area.verticalScrollBar()
                bar.setSingleStep(F.BTN_H + grid.verticalSpacing())
                bar.setValue(on_key.y() - 3 * bar.singleStep())
            F.soon(area, 0, center_language)
            F._BTN_TEXT(now_key, " " + on_key.lang_name + " ▾")      # a name: as it is, not through tr()
            now_key.setAccessibleName(F.tr("Язык") + ": " + on_key.lang_name)
            if flag is not None:
                now_key.setIcon(flag(cur, fling_flags.ICON_W, fling_flags.ICON_H))
                now_key.setIconSize(QSize(fling_flags.ICON_W, fling_flags.ICON_H))

            def open_languages():
                fold.setVisible(fold.isHidden())
                F.soon(area, 0, center_language)
            now_key.clicked.connect(open_languages)
        sys_name = fling_langs.native(fling_langs.system_code())
        lay.addWidget(note(F.tr("Нужен перезапуск. «Как в системе» сейчас: ") + sys_name))
        v.addWidget(box)

        box, lay = card()
        self.t_login = toggle_row(
            "Запускать при входе",
            "Значок в трее",
            F.login_enabled(), lambda on: on != F.login_enabled() and F.toggle_login())
        lay.addWidget(self.t_login)
        lay.addWidget(self._hr())
        lay.addWidget(toggle_row("Уведомлять о связи", "ТВ пропал или вернулся",
                                 bool(self.state.conf.get("notify_tv", True)), self._set_notify_tv))
        lay.addWidget(self._hr())
        lay.addWidget(toggle_row("Не закрывать по щелчку мимо",
                                 "Панель остаётся на экране, пока не нажмёте на значок в трее.",
                                 bool(self.state.conf.get("stay_open")), self._set_stay_open))
        lay.addWidget(self._hr())
        lay.addWidget(toggle_row("Отправка вкладок браузера",
                                 "Кнопка «Отправить эту вкладку» в панели",
                                 not self.state.conf.get("hide_tabs"), self._set_tabs))
        v.addWidget(box)

        box, lay = card()
        row = QHBoxLayout(); row.setSpacing(12)
        col = QVBoxLayout(); col.setSpacing(2)
        col.addWidget(F.label("Климат", 12.5, weight=QFont.Weight.DemiBold))
        col.addWidget(note("Температура из Home Assistant в мини-приложении"))
        row.addLayout(col, 1)
        row.addWidget(button("Настроить климат…", self._open_climate), 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(row)
        v.addWidget(box)
        v.addWidget(TF.card(self))

        v.addWidget(TL.grid([TL.Tile(ic, F.tr(title), on) for ic, title, on in (
            ("help", "Как пользоваться", lambda: F.open_help(self.holder or self)),
            ("layout", "Журнал FlingPort", lambda: F.P.open_path(F.P.LOG)),
            ("exclaim", "Отчёт для разработчика…", lambda: F.make_report(self.state)),
            ("folder", "Папка настроек", lambda: F.P.open_path(os.path.dirname(F.CONF))))], 4, gap=8))
        v.addStretch(1)
        return w

    def _hr(self):
        line = QFrame(); line.setFixedHeight(1)
        line.setStyleSheet(f"background:{_css(F.T.fg_a(0.08))}")
        return line

    def _open_climate(self):
        import fling_climate_ui
        fling_climate_ui.open_climate(F, self.holder or self, fling_climate_ui.app_hub(F, self.state))

    def _set_lang(self, code):
        """Save lang pref: 'auto' or any fling_langs code, then restart into General."""
        if code != "auto" and not fling_langs.known(code):
            code = fling_langs.from_tag(code) or "auto"
        self._save(lang=code)
        self._restart_into("general")

    def _set_notify_tv(self, on):
        self._save(notify_tv=bool(on))

    def _set_stay_open(self, on):
        self._save(stay_open=bool(on))

    def _set_tabs(self, on):
        self._save(hide_tabs=not on, **({"ext_no": False} if on else {}))     # on again: the extension is offered again too
        self.state.changed.emit()

    def _page_remote(self):
        w, v = self._page()
        v.addWidget(heading("Пульт"))
        v.addWidget(note("Связь с ТВ, клавиатура и громкость приставки."))
        box, lay = card()
        top = QHBoxLayout(); top.setSpacing(10)
        tv = QLabel(); tv.setPixmap(F.glyph("tv", 26, F.T.fg_a(0.7)).pixmap(QSize(26, 26)))
        top.addWidget(tv, 0, Qt.AlignmentFlag.AlignTop)
        tl = QVBoxLayout(); tl.setSpacing(1)
        self.tv_name = F.plain(F.label("", 13, weight=QFont.Weight.DemiBold))
        self.tv_info = note("")
        tl.addWidget(self.tv_name); tl.addWidget(self.tv_info)
        top.addLayout(tl, 1)
        top.addWidget(button("Подключение…", self._open_setup), 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(top)
        v.addWidget(box)

        box, lay = card()
        lay.addWidget(toggle_row(
            "Управлять с клавиатуры",
            "Только пока панель открыта; список клавиш — F1.",
            self._kb_on(), self._set_kb))
        lay.addWidget(self._hr())
        lay.addWidget(toggle_row(                     # fling_keepawake: the box stays on the network asleep
            "Включать ТВ по сети",
            "Во сне приставка остаётся в сети; расход чуть выше.",
            self.state.conf.get("tv_keep_net", True), self._set_keep_net))
        v.addWidget(box)
        # an Android TV box plugged into a TV: the TV's own volume (fling_tvaudio)
        box, lay = card()
        h = QHBoxLayout(); h.setSpacing(12)
        tv_col = QVBoxLayout(); tv_col.setSpacing(2)
        tv_col.addWidget(F.label("Громкость телевизора за приставкой", 12.5, wrap=True, weight=QFont.Weight.DemiBold))
        self.tva_note = note("")
        tv_col.addWidget(self.tva_note)
        h.addLayout(tv_col, 1)
        self.tva_btn = button("", lambda: self._tva_menu())
        h.addWidget(self.tva_btn, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(h)
        v.addWidget(box)
        v.addWidget(TL.grid([
            TL.Tile("terminal", F.tr("ADB-консоль…"), lambda: F.open_adb_console(self.holder or self, self.state)),
            TL.Tile("key", F.tr("Ключи…"), lambda: self.show_page("keys"))], 4, gap=8))
        v.addStretch(1)
        return w

    def _sync_remote(self):
        s = self.state
        dev = s.device
        self.tv_name.setText(dev["name"] if dev else F.tr("ТВ не выбран"))
        bits = []
        if dev:
            bits.append(dev.get("ip", ""))
            try:
                bits.append(F.tr("пульт связан" if s.tv_paired else "пульт не связан"))
                if s.adb_ok():
                    bits.append(F.tr("ADB подключён"))
            except Exception:
                pass
        if dev:
            line = agent_line(s, dev.get("ip", ""))
            if line:
                bits.append(line)
        self.tv_info.setText(" · ".join(b for b in bits if b))
        self.tv_info.setVisible(bool(bits))
        tva = s.tva
        pref = tva._pref()
        t = tva.tv()
        mode = tva.mode()
        if not tva._box():
            self.tva_note.setText(F.tr("Для приставок Android TV, вставленных в телевизор."))
        elif mode == "off":
            self.tva_note.setText(F.tr("− / + меняют громкость приставки."))
        elif t and mode == "net":
            text = F.tr("Ползунок и − / + меняют громкость «%s».") % TA.clean_name(t.get("name", ""))
            if t.get("kind") == "samsung":
                text += " " + F.tr("Samsung не принимает громкость по HDMI-CEC.")
            self.tva_note.setText(text)
        elif t:
            self.tva_note.setText(F.tr("«%s»: только − / + и без звука, без ползунка.") % TA.clean_name(t.get("name", "")))
        elif mode == "cec":
            self.tva_note.setText(F.tr("HDMI-CEC: − / + через приставку, без ползунка"))
        elif pref == "cec":
            self.tva_note.setText(F.tr("HDMI-CEC на приставке не включился: нужен ADB («Подключение…»)."))
        else:
            text = F.tr("ТВ не найден. Добавьте его: нажмите на название ТВ внизу панели, затем «+».")
            if tva.cec_offered():                            # not behind a Samsung alone: it ignores CEC volume
                text += " " + F.tr("Не управляется по сети — выберите HDMI-CEC.")
            self.tva_note.setText(text)
        avr = tva.audio_system()
        if avr and tva._box() and mode != "cec":             # the sound's volume is the receiver's, not the TV's
            self.tva_note.setText(self.tva_note.text() + " " + (
                F.tr("Звук идёт через «%s»: его громкость — по HDMI-CEC.") if avr.get("active")
                else F.tr("К приставке подключён «%s»: его громкость — по HDMI-CEC."))
                % (avr.get("name") or "HDMI"))
        self.tva_btn.setText(F.tr("Авто") if pref is None else F.tr("Выкл.") if pref == "off" else "HDMI-CEC" if pref == "cec"
                             else TA.clean_name((t or {}).get("name", pref))[:22])
        self.tva_btn.setEnabled(bool(tva._box()))

    def _tva_menu(self):
        from PyQt6.QtWidgets import QMenu
        tva = self.state.tva
        pref = tva._pref()
        m = QMenu(self)
        a = m.addAction(F.tr("Авто"), lambda: (tva.set_pref(None), self._sync_remote()))
        a.setCheckable(True); a.setChecked(pref is None)
        for c in tva.candidates():
            a = m.addAction(TA.clean_name(c.get("name") or c["ip"]), lambda c=c: (tva.set_pref(c.get("mac") or c["ip"]), self._sync_remote()))
            a.setCheckable(True); a.setChecked(pref in (c.get("ip"), c.get("mac")))
        m.addSeparator()
        if tva.cec_offered() or pref == "cec":
            a = m.addAction(F.tr("HDMI-CEC — − / + передаёт приставка"), lambda: (tva.set_pref("cec"), self._sync_remote()))
            a.setCheckable(True); a.setChecked(pref == "cec")
        a = m.addAction(F.tr("Выкл. — громкость приставки"), lambda: (tva.set_pref("off"), self._sync_remote()))
        a.setCheckable(True); a.setChecked(pref == "off")
        m.exec(self.tva_btn.mapToGlobal(self.tva_btn.rect().bottomLeft()))

    def _open_setup(self):
        h = self.holder
        if h is not None and hasattr(h, "open_setup"):
            h.open_setup()

    def _set_keep_net(self, on):
        self.state.conf["tv_keep_net"] = bool(on)
        F.save_conf(self.state.conf)
        ip = self.state.ip
        if on and ip and self.state.adb_ok():         # apply now, not at the next connection
            import fling_keepawake as KA
            self.state.bg(lambda: KA.keep(lambda a, t: F.adb_cmd(ip, a, timeout=t), ip))

    def _kb_on(self) -> bool:
        """The keyboard drives the TV (the panel's "Capture" mode is not "off"). The mode is
        conf "kb_mode"; "kb_capture" is the older on/off switch, gone once a mode is chosen."""
        p = self.holder
        if p is not None and hasattr(p, "_kb_capture"):
            return p._kb_capture()
        c = self.state.conf
        m = c.get("kb_mode")
        return m != "off" if m in ("all", "remote", "off") else bool(c.get("kb_capture", True))

    def _set_kb(self, on):
        p = self.holder
        if p is not None and hasattr(p, "_set_kb_mode"):
            if p._kb_capture() != bool(on):
                p._switch_kb(on)                         # also grabs / frees the keys right away
        else:
            c = self.state.conf
            was = c.get("kb_was") if c.get("kb_mode") == "off" else c.get("kb_mode")
            was = "remote" if was == "remote" else None  # on again, the keyboard is as it was
            self._save(kb_mode=(was or "all") if on else "off", kb_was=None if on else was, kb_capture=None)

    def _page_cast(self):
        T = F.T
        w, v = self._page()
        v.addWidget(heading("Трансляция"))
        v.addWidget(note("Горячая клавиша, уведомления и расширение браузера."))
        box, lay = card()
        row = QHBoxLayout(); row.setSpacing(10)
        col = QVBoxLayout(); col.setSpacing(2)
        col.addWidget(F.label("Отправить вкладку", 12.5, weight=QFont.Weight.DemiBold))
        if P.IS_WIN or F.SHORTCUT_LABEL:
            col.addWidget(note(F.tr_join("Горячая клавиша действует и при закрытой панели.",
                                         *([" Нажмите, чтобы сменить."] if P.IS_WIN else []))))
        else:                                        # Linux without a key for it: how to get one
            col.addWidget(note("Назначьте сочетание в настройках системы для команды:"))
            cmd = F.plain(note(""))
            cmd.setText(shlex.join(P.self_command("cast-tab")))
            cmd.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            col.addWidget(cmd)
        row.addLayout(col, 1)
        if P.IS_WIN:
            key = HotkeyButton(F.SHORTCUT_LABEL or "Не назначено")
            why = note("")
            why.hide()

            def show(wanted, got):
                key.set_key(got or "Не назначено")
                if not got:
                    why.setText("Все сочетания заняты другими программами.")
                elif got != wanted:
                    why.setText(f"{wanted} занято другой программой, работает {got}.")
                why.setVisible(not got or got != wanted)

            def picked(wanted):
                show(wanted, F.set_cast_hotkey(self.state, wanted))

            key.picked.connect(picked)
            hk = getattr(self.state, "hotkey", None)
            if hk is not None:
                def cancelled():                 # the old key again, and whatever Windows gave now
                    wanted = self.state.conf.get("cast_hotkey") or P.GlobalHotkey.DEFAULT
                    got = hk.restart(wanted)
                    panel = getattr(self.state, "main_panel", None)
                    if panel is not None:
                        F.show_cast_hotkey(panel, got)
                    show(wanted, got)

                key.listening_now.connect(hk.stop)
                key.cancelled.connect(cancelled)
            controls = QHBoxLayout()
            controls.setSpacing(8)
            controls.addWidget(key)
            controls.addWidget(button("По умолчанию", lambda: picked(P.GlobalHotkey.DEFAULT)))
            row.addLayout(controls)
        elif F.SHORTCUT_LABEL:
            key = F.label(F.SHORTCUT_LABEL, 12, T.fg, QFont.Weight.DemiBold)
            key.setStyleSheet(f"color:{_css(T.fg)};background:{_css(T.fg_a(0.08))};"
                              f"border:1px solid {_css(T.fg_a(0.14))};border-radius:6px;padding:3px 8px")
            row.addWidget(key, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(row)
        if P.IS_WIN:
            lay.addWidget(why)
        v.addWidget(box)

        box, lay = card()
        lay.addWidget(toggle_row("Уведомлять о смене видео",
                                 "Только при закрытой панели",
                                 self.state.conf.get("notify_track", True),
                                 lambda on: (self._save(notify_track=bool(on)), self.state.changed.emit())))
        lay.addWidget(self._hr())
        if P.IS_LINUX:                                       # fling_mpris
            lay.addWidget(toggle_row("ТВ в системном плеере",
                                     "Что идёт на ТВ — рядом с громкостью и на экране блокировки. "
                                     "Медиаклавиши управляют ТВ.",
                                     self.state.conf.get("media_controls") is True,
                                     lambda on: (self._save(media_controls=bool(on)), self.state.changed.emit())))
            lay.addWidget(self._hr())
        lay.addWidget(toggle_row("Расширение браузера",
                                 "Читает открытую вкладку и добавляет кнопку в браузер. Нужен перезапуск.",
                                 self.state.conf.get("bridge", not P.PROFILE),
                                 lambda on: self._save(bridge=bool(on))))
        row = QHBoxLayout()                              # with the switch it belongs to
        row.addWidget(button("Установить расширение…", lambda: F.install_extension(self, self.state)))
        row.addStretch(1)
        lay.addLayout(row)
        gate = getattr(self.state, "ext_gate", None)
        if gate and (gate.later or self.state.conf.get("ext_allowed") or self.state.conf.get("ext_denied")):
            row = QHBoxLayout()
            again = button("Спросить о расширениях заново", lambda: (gate.forget(), again.setEnabled(False)))
            row.addWidget(again)
            row.addStretch(1)
            lay.addLayout(row)
        v.addWidget(box)
        if P.IS_WIN:
            box, lay = card()
            for i, r in enumerate(F.EXPLORER.settings_rows(F, sys.modules[__name__], self)):
                if i:
                    lay.addWidget(self._hr())
                lay.addWidget(r)
            v.addWidget(box)
        v.addStretch(1)
        return w

    def _page_widgets(self):
        return F.WG.WidgetsPage(self.state, getattr(self.holder, "widgets", None))

    def _page_tailscale(self):
        import fling_tailscale
        return fling_tailscale.settings_page(self)

    def _page_keys(self):
        import fling_keys_ui
        return fling_keys_ui.settings_page(self)

    def _page_about(self):
        T = F.T
        w, v = self._page()
        v.setSpacing(12)
        top = QHBoxLayout(); top.setSpacing(18)
        logo = QLabel(); logo.setPixmap(F.logo_pixmap(84, dpr=_dpr())); logo.setFixedSize(84, 84)
        top.addWidget(logo, 0, Qt.AlignmentFlag.AlignTop)
        tv = QVBoxLayout(); tv.setSpacing(3)
        tv.addWidget(F.label("FlingPort", 26, weight=QFont.Weight.Bold))
        tv.addWidget(F.label(F.tr("Версия ") + F.VERSION + " · " + F.P.OS_NAME, 12, T.fg_a(0.6), wrap=True))
        b = F.P.build_info()
        parts = [F.tr("Сборка ") + (b["commit"] or "?")]
        if b["date"]:
            parts.append(b["date"])
        if b["kind"] == "source":
            parts.append(F.tr("из исходников"))
        if b["dirty"]:
            parts.append(F.tr("есть несохранённые изменения"))
        bl = F.label(" · ".join(parts), 11, T.fg_a(0.6), wrap=True)
        bl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        tv.addWidget(bl)
        tour = button("Пройти знакомство снова", lambda: __import__("fling_welcome").replay(F, self))
        tour_row = QHBoxLayout(); tour_row.setContentsMargins(0, 6, 0, 0)
        tour_row.addWidget(tour); tour_row.addStretch(1)
        tv.addLayout(tour_row)
        d = F.label("Видео и вкладки — на ТВ, пульт — на компьютере.", 12.5, T.fg_a(0.85), wrap=True)
        d.setContentsMargins(0, 4, 0, 0)
        tv.addWidget(d)
        top.addLayout(tv, 1)
        v.addLayout(top)

        # updates
        box, lay = card()
        ur = QHBoxLayout(); ur.setSpacing(10)
        up = self._upd = getattr(self.state, "updater", None)
        self.b_update = button("Проверить обновления",
                               (lambda: up.check(manual=True)) if up else self._check_updates, icon_name="refresh")
        ur.addWidget(self.b_update)
        self.update_msg = F.label("", 11.5, T.fg_a(0.7), wrap=True)
        self.update_msg.setOpenExternalLinks(True)
        self.update_msg.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        ur.addWidget(self.update_msg, 1)
        lay.addLayout(ur)
        if up is not None:
            br = QHBoxLayout(); br.setSpacing(8)
            self.b_install = button("Установить", self._upd_install, primary=True)
            self.b_skip = button("Пропустить эту версию", self._upd_skip)
            br.addWidget(self.b_install)
            self.b_command = None
            if P.IS_LINUX:                       # the installer is run by hand there
                self.b_command = button("Скопировать команду", self._upd_copy, icon_name="copy")
                self.b_command.hide()
                br.addWidget(self.b_command)
            br.addWidget(self.b_skip); br.addStretch(1)
            lay.addLayout(br)
            lay.addWidget(self._hr())
            conf = self.state.conf
            lay.addWidget(toggle_row("Проверять обновления",
                                     "Раз в день",
                                     conf.get("upd_check", True), lambda on: self._upd_set("upd_check", on)))
            if up.can_install():
                lay.addWidget(self._hr())
                lay.addWidget(toggle_row("Автообновление",
                                         "В фоне, с проверкой подписи; ставится при закрытой панели",
                                         conf.get("upd_auto", True), lambda on: self._upd_set("upd_auto", on)))
            import fling_ytdlp
            if fling_ytdlp.possible():
                lay.addWidget(self._hr())
                lay.addWidget(toggle_row("Обновлять поиск видео на сайтах",
                                         "yt-dlp с проверкой подписи; если новая версия хуже, вернётся прежняя",
                                         conf.get("ytdlp_auto", True), up.set_ytdlp))
            up.status.connect(self._upd_status)
            self._upd_status("found" if up.rel else ("ready" if up.ready else ""))
        v.addWidget(box)

        if callable(getattr(self.state, "probe_summary", None)):
            v.addWidget(NetworkStats(self.state))

        # authors
        box, lay = card()
        lay.addWidget(F.label("Авторы", 12.5, weight=QFont.Weight.DemiBold))
        lay.addWidget(F.label("© 2026 orfixe и участники порта Fling", 12, T.fg_a(0.85), wrap=True))
        deco = "underline" if T.mono else "none"         # no colour to tell a link by: a line under it
        a = lambda url, text: f'<a href="{url}" style="color:{_css(T.accent)};text-decoration:{deco}">{text}</a>'
        orig = F.label(F.tr("Оригинальный Fling для macOS создали {a} и {b}").format(
                           a=a("https://github.com/damionrashford", "Damion Rashford"),
                           b=a("https://github.com/tatianathevisionary", "Tatiana"))
                       + " · " + a(ORIGINAL, "github.com/tatianathevisionary/fling"), 12, T.fg_a(0.85), wrap=True)
        orig.setOpenExternalLinks(True)
        orig.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        lay.addWidget(orig)
        lay.addWidget(self._hr())
        lay.addWidget(F.label("Лицензия MIT — для кода этого порта.", 12, T.fg_a(0.85), wrap=True))
        lr = QHBoxLayout(); lr.setSpacing(2); lr.setContentsMargins(-8, 0, 0, 0)
        for title, fname, key in (("Лицензия", "LICENSE", "license"),
                                  ("Сторонние компоненты", "THIRD-PARTY-NOTICES.md", "notices"),
                                  ("Благодарности", "CREDITS.md", "credits")):
            lr.addWidget(link_button(title, lambda _=False, f=fname, k=key: self._open_doc(f, k)))
        lr.addStretch(1)
        lay.addLayout(lr)
        v.addWidget(box)

        # links
        box, lay = card()
        lay.addWidget(F.label("Ссылки", 12.5, weight=QFont.Weight.DemiBold))
        g = QGridLayout(); g.setHorizontalSpacing(4); g.setVerticalSpacing(0); g.setContentsMargins(-8, 0, 0, 0)
        for i, (title, key) in enumerate((("Исходный код", "repo"), ("Сообщить о проблеме", "issues"),
                                          ("Выпуски", "releases"), ("Что нового", "changelog"))):
            g.addWidget(link_button(title, LINKS[key]), i // 2, i % 2)
        g.setColumnStretch(2, 1)
        lay.addLayout(g)
        v.addWidget(box)

        row = QHBoxLayout(); row.setSpacing(10)
        self.b_copy = button("Скопировать сведения", self._copy_info, icon_name="copy")
        self.b_copy.setToolTip("Версии для отчёта о проблеме")
        row.addWidget(self.b_copy)
        row.addStretch(1)
        v.addLayout(row)
        v.addStretch(1)
        return w

    def _open_doc(self, fname, key):
        """The copy that ships with the program if there is one, else the page on GitHub."""
        here = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else \
            os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        path = os.path.join(here, fname)
        if os.path.isfile(path):
            F.P.open_path(path)
        else:
            QDesktopServices.openUrl(QUrl(LINKS[key]))

    @staticmethod
    def system_info() -> str:
        from PyQt6.QtCore import QT_VERSION_STR, PYQT_VERSION_STR
        osname = f"{platform.system()} {platform.release()} ({platform.version()})"
        return (f"FlingPort {F.VERSION} · {osname} · Python {platform.python_version()} · "
                f"Qt {QT_VERSION_STR} · PyQt {PYQT_VERSION_STR} · {F.LANG} · "
                f"build {F.P.build_info()['commit'] or '?'}"
                + (" · frozen" if getattr(sys, "frozen", False) else ""))

    def _copy_info(self):
        QApplication.clipboard().setText(self.system_info())
        self.b_copy.setText("Скопировано")
        F.soon(self.b_copy, 1800, lambda: self.b_copy.setText("Скопировать сведения"))

    def _check_updates(self):
        """Ask GitHub for the latest release. Anonymous, no token: while the repository
        is private GitHub answers 404, and we say so."""
        from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
        if not hasattr(self, "_nam"):
            self._nam = QNetworkAccessManager(self)
        req = QNetworkRequest(QUrl(LATEST_API))
        req.setRawHeader(b"Accept", b"application/vnd.github+json")
        req.setRawHeader(b"User-Agent", F.P.UA.encode())
        req.setTransferTimeout(10000)
        self.b_update.setEnabled(False)
        self.update_msg.setText(F.tr("Проверяю…"))
        reply = self._asked = self._nam.get(req)      # held, else garbage before it answers (F.Artwork._fetch)

        def done():
            reply.deleteLater()
            self.b_update.setEnabled(True)
            code = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if code == 404:
                self.update_msg.setText(F.tr("Проверить не удалось. Откройте «Выпуски» ниже."))
                return
            if reply.error() != QNetworkReply.NetworkError.NoError or code != 200:
                self.update_msg.setText(F.tr("Нет связи с GitHub. Попробуйте позже."))
                return
            try:
                data = json.loads(bytes(reply.readAll()))
                tag = str(data.get("tag_name") or "").lstrip("vV")
                url = str(data.get("html_url") or LINKS["releases"])
            except Exception:
                self.update_msg.setText(F.tr("Нет связи с GitHub. Попробуйте позже."))
                return
            self.update_msg.setText(self.update_text(tag, url))
        reply.finished.connect(done)

    # updates (fling_update.Updater on the tray)
    def _upd_set(self, key, on):
        self.state.conf[key] = bool(on)
        F.save_conf(self.state.conf)

    def _upd_install(self):
        up = self._upd
        if up.ready:
            up.install()
        elif up.can_install():
            up.download(now=True)
        elif up.rel:
            step = __import__("fling_update").linux_step(up.rel)
            QDesktopServices.openUrl(QUrl(step[0] if step else up.rel["page"]))

    def _upd_copy(self):
        step = __import__("fling_update").linux_step(self._upd.rel)
        if step:
            QApplication.clipboard().setText(step[1])

    def _upd_skip(self):
        self._upd.skip()
        self._upd_status("found")

    def _upd_status(self, st: str):
        up = self._upd
        try:
            self.update_msg.text()
        except RuntimeError:                     # the window is gone
            return
        rel = up.rel
        self.b_update.setEnabled(st not in ("checking", "downloading"))
        show = bool(rel) and st in ("found", "ready", "") or st.startswith("error") and bool(rel)
        self.b_install.setVisible(show and st != "downloading")
        skipped = bool(rel) and rel["version"] == self.state.conf.get("upd_skip")
        self.b_skip.setVisible(show and not skipped and not up.ready)
        if up.ready:
            self.b_install.setText(F.tr("Установить сейчас"))
        else:
            self.b_install.setText(F.tr("Установить") if up.can_install() else F.tr("Скачать"))
        if st == "checking":
            text = F.tr("Проверяю…")
        elif st == "downloading":
            text = F.tr("Скачиваю и проверяю подпись…")
        elif st == "latest":
            text = F.tr("У вас последняя версия.")
        elif st == "gone":
            text = F.tr(__import__("fling_update").GONE)
        elif st.startswith("error:"):
            text = F.tr("Не получилось: ") + st[6:][:200]
        elif up.ready:
            text = F.tr("Версия %s готова. Установится, когда панель закрыта.") % up.ready[0]
        elif rel:
            url = rel["page"] if rel["page"].startswith("https://github.com/") else LINKS["releases"]
            text = (F.tr("Доступна версия ") + rel["version"] + " · "
                    f'<a href="{url}" style="color:{_css(F.T.accent)}">{F.tr("Что нового")}</a>')
            if skipped:
                text += " · " + F.tr("пропущена")
            step = __import__("fling_update").linux_step(rel)
            if step:
                import html
                text += f'<br>{F.tr("Скачайте и выполните в терминале:")}<br>{html.escape(step[1])}'
        else:
            text = ""
        if self.b_command is not None:
            self.b_command.setVisible(show and bool(__import__("fling_update").linux_step(rel)))
        self.update_msg.setText(text)

    @staticmethod
    def update_text(tag: str, url: str) -> str:
        if _ver(tag) > _ver(F.VERSION):
            if not url.startswith("https://github.com/"):
                url = LINKS["releases"]
            return (F.tr("Доступна версия ") + tag + " · "
                    f'<a href="{url}" style="color:{_css(F.T.accent)}">{F.tr("Скачать")}</a>')
        return F.tr("У вас последняя версия.")


def _ver(s: str) -> tuple:
    out = []
    for part in s.split("."):
        num = "".join(ch for ch in part if ch.isdigit())
        out.append(int(num) if num else 0)
    return tuple(out)


def open_settings(app_module, holder=None, page=None):
    """Open (or raise) the single Settings window. `holder` (the panel) keeps it alive."""
    global F
    F = app_module
    _register_phrases()
    state = getattr(holder, "state", None)
    for name in ("_help", "_setup"):                 # don't stack extra windows on each other
        other = getattr(holder, name, None)
        if other is not None and other.isVisible():
            other.hide()
    win = getattr(holder, "_settings", None)
    if win is None:
        win = SettingsWindow(state, holder)
        if holder is not None:
            holder._settings = win
    if page:
        win.show_page(page)
    win.show(); win.raise_(); win.activateWindow()
    return win
