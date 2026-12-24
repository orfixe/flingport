# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""The TV chooser: a small popover above "Choose" in the panel, the panel stays in sight.

Opening it starts a search; TVs join the list as they answer (`State.changed`), new ones last. A
row is a TV: is it on, its name, what it is; a click switches to it and closes the list. "+" opens
the address field and the Tailscale devices in the same place. One line at the bottom says how the
search goes. When nothing was found: what to check, with the TV's menus as a moving picture (the
phone app's own). Esc or a click elsewhere closes it, and that ends the search."""
from __future__ import annotations

import os
import sys
import time

from PyQt6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QMovie, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

F = None          # fling_app, set by it before the first window

PHRASES = [
    ("FlingPort — устройства", "FlingPort — devices"),
    ("Устройства", "Devices"),
    ("Искать снова", "Search again"), ("Не найдено", "Not found"),
    ("Ищу устройства…", "Looking for devices…"),
    ("Ищу ещё…", "Still looking…"),
    ("Ищу экраны Miracast…", "Looking for Miracast displays…"),
    ("Устройства не найдены", "No devices found"),
    ("Нет сети. Подключите компьютер к Wi‑Fi или кабелем к роутеру.",
     "No network. Connect the computer to Wi‑Fi or to the router by cable."),
    ("VPN не пускает в домашнюю сеть. Разрешите в нём доступ к локальной сети.",
     "A VPN blocks the home network. Allow access to the local network in it."),
    ("1. Включите телевизор.", "1. Turn the TV on."),
    ("2. Подключите его к той же сети, что и компьютер.", "2. Connect it to the same network as this computer."),
    ("3. На Android TV включите отладку: Система → Об устройстве → 7 раз «Сборка», затем Для разработчиков → "
     "«Отладка по USB».",
     "3. On Android TV turn on debugging: System → About → press “Build” 7 times, then Developer options → “USB "
     "debugging”."),
    ("4. Или нажмите «+» и впишите адрес телевизора.", "4. Or press “+” and type the TV's address."),
    ("не в сети", "offline"),
    ("нет связи", "no connection"),
    ("Убрать из списка", "Remove from the list"),
    ("Добавить устройство", "Add a device"),
    ("Назад к списку", "Back to the list"),
    ("Добавить", "Add"),
    ("IP-адрес ТВ", "The TV's IP address"),
    ("Адрес — на ТВ: Настройки → Сеть.", "The address is on the TV: Settings → Network."),
    ("Проверяю {ip}…", "Checking {ip}…"),
    ("через Tailscale", "via Tailscale"),
]

# why a search found nothing (State.search_note)
SAID = {"none": "Устройства не найдены",
        "offline": "Нет сети. Подключите компьютер к Wi‑Fi или кабелем к роутеру.",
        "vpn": "VPN не пускает в домашнюю сеть. Разрешите в нём доступ к локальной сети."}
STEPS = ("1. Включите телевизор.", "2. Подключите его к той же сети, что и компьютер.",
         "3. На Android TV включите отладку: Система → Об устройстве → 7 раз «Сборка», затем Для разработчиков → "
         "«Отладка по USB».",
         "4. Или нажмите «+» и впишите адрес телевизора.")
HOWTO_STEP = 2            # the picture shows this step
TYPES = {"androidtv": "Android TV", "chromecast": "Chromecast", "samsung": "Samsung", "miracast": "Miracast"}

WIDTH = 300
ROW_H = 40
MAX_ROWS = 6              # more scroll
BATCH_MS = 250            # changes of the list are shown together, at most this often
HOWTO = {"ru": "tv_adb_howto.webp"}          # the TV's menus in Russian; for everyone else in English
HOWTO_EN = "tv_adb_howto_en.webp"


def _css(c: QColor) -> str:
    return F.Theme.css(c)


class Spinner(QWidget):
    """A small arc that turns while a search runs (motion off: three dots, lit in turn)."""

    def __init__(self, size: int = 14):
        super().__init__()
        self.setFixedSize(size, size)
        self._timer = F.MO.Beat(self, self.update)

    def set_running(self, on: bool):
        (self._timer.go if on else self._timer.stop)()
        self.setVisible(on)

    def paintEvent(self, _):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.width()
        if not self._timer.moving:
            F.MO.paint_dots(p, QPointF(s / 2, s / 2), 4.5, 1.6, T.accent, self._timer.lit())
        else:
            pen = QPen(T.accent, 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(QRectF(1.5, 1.5, s - 3, s - 3), int(-(self._timer.t() * 560 % 360) * 16), 270 * 16)
        p.end()


class Howto(QWidget):
    """The TV's menus on the way to debugging (the phone app's picture). Read only while it is on
    screen; with animations off it is the first picture, standing."""

    def __init__(self, width: int):
        super().__init__()
        self.setFixedSize(width, width * 9 // 16)
        self.full = width
        self.movie = None
        self.hide()

    @staticmethod
    def path() -> str | None:
        here = os.path.dirname(os.path.abspath(__file__))
        name = HOWTO.get(F.LANG, HOWTO_EN)
        return next((p for p in (os.path.join(getattr(sys, "_MEIPASS", "") or here, "assets", name),
                                 os.path.join(os.path.dirname(sys.executable), "assets", name),
                                 os.path.join(here, name),
                                 os.path.join(here, "..", "android", "res", "raw", name)) if os.path.isfile(p)), None)

    def play(self):
        """Show it; when the picture can't be read here (no file, no WebP in this Qt), stay hidden."""
        if self.movie is None:
            m = QMovie(self.path() or "", parent=self)
            if not m.isValid() or not m.jumpToFrame(0):
                m.deleteLater()
                self.hide()
                return
            self.movie = m
            m.frameChanged.connect(lambda _n: self.update())
            if F.motion():
                m.start()
        self.show()

    def stop(self):
        if self.movie is not None:
            self.movie.stop()
            self.movie.deleteLater()
            self.movie = None
        self.hide()

    def paintEvent(self, _):
        if self.movie is None:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(r, 8, 8)
        p.setClipPath(clip)
        pm = self.movie.currentPixmap()
        p.drawPixmap(r, pm, QRectF(pm.rect()))
        p.end()


# ---------------------------------------------------------------- one TV

class TvRow(QAbstractButton):
    """Dot, name, what it is (or that it is off), ✓ on the chosen one; the address in the tooltip.
    A TV that is off or was added by hand can be taken off the list: ✕ while the pointer or the
    focus is on the row."""
    remove = pyqtSignal()

    def __init__(self):
        super().__init__()
        T = F.T
        self._shown = None
        self.current = self.leaves = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setFixedHeight(ROW_H)
        self.setProperty("ringRadius", F.BTN_R)
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 0, 8, 0)
        h.setSpacing(9)
        self.dot = QLabel()
        self.dot.setFixedSize(8, 8)
        self.name = F.OneLine(13, T.fg, plain=True)
        self.kind = F.label("", 11, T.fg_a(0.6))
        self.mark = QLabel()
        self.mark.setFixedSize(16, 16)
        self.mark.setPixmap(_check(16, T.accent))
        for w in (self.dot, self.name, self.kind, self.mark):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            h.addWidget(w, 1 if w is self.name else 0)
        self.x = F.IconBtn("close", "Убрать из списка", self.remove.emit)
        h.addWidget(self.x)
        self.x.hide()

    def show_tv(self, d: dict, kind: str, current: bool, online):
        what = (d["ip"], d.get("name"), d.get("manual"), kind, current, online)
        if what == self._shown:
            return
        self._shown = what
        T = F.T
        self.current, self.leaves = current, bool(d.get("manual")) or online is False
        name = F.TA.clean_name(d.get("name") or d["ip"])
        self.name.setText(name)
        self.kind.setText(kind)
        col = T.green_dot if online else T.fg_a(0.35)
        self.dot.setStyleSheet(f"background:{_css(col)};border-radius:4px")
        self.mark.setVisible(current)
        ip = "" if d["ip"].startswith("wfd:") else d["ip"]      # Miracast: no IP, Wi-Fi Direct
        self.setToolTip("\n".join(x for x in (name, ip) if x))
        self.setAccessibleName(", ".join(x for x in (name, kind) if x))
        self.update()

    def _hover(self):
        self.x.setVisible(self.leaves and (self.underMouse() or self.hasFocus()))
        self.update()

    def enterEvent(self, e):
        super().enterEvent(e)
        self._hover()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self._hover()

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self._hover()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self._hover()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
        elif e.key() == Qt.Key.Key_Delete and self.leaves:
            self.remove.emit()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _):
        a = 0.14 if self.isDown() else 0.09 if self.underMouse() or self.hasFocus() else 0.07 if self.current else 0
        if a:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(F.T.fg_a(a))
            p.drawRoundedRect(QRectF(self.rect()), F.BTN_R, F.BTN_R)
            p.end()


def _check(s: int, color: QColor) -> QPixmap:
    scr = QGuiApplication.primaryScreen()
    k = scr.devicePixelRatio() if scr else 1.0
    pm = QPixmap(int(s * k), int(s * k))
    pm.setDevicePixelRatio(k)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(color, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPolyline(*[QPointF(x * s, y * s) for x, y in ((0.18, 0.54), (0.41, 0.76), (0.84, 0.28))])
    p.end()
    return pm


# ---------------------------------------------------------------- the window

class DevicePicker(QWidget):
    closed = pyqtSignal()

    def __init__(self, state):
        super().__init__(None, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        T = F.T
        self.state = state
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)     # the click that closes it does nothing else
        self.setWindowTitle(F.tr("FlingPort — устройства"))
        self.round = F.P.translucent_ok(state.conf)
        if self.round:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(WIDTH)
        self.closed_at = -1e9
        self._by = None                         # the widget it opened from
        self._added_ip = None                   # being checked, as it will be listed
        self._error = None                      # why the last address typed wasn't added
        self._rows: dict[str, TvRow] = {}       # ip → its row, in the order shown
        self._soon = QTimer(self, singleShot=True, interval=BATCH_MS)
        self._soon.timeout.connect(self._sync_soon)

        # all of it scrolls: with the Tailscale devices it can be taller than a small screen
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        self.body = QWidget()
        # as tall as its lines are at this width, not as their narrowest wrap would be (a scroll area
        # otherwise holds the body to that taller size and cuts the last line)
        self.body.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
        self.area = _scroll(self.body)
        outer.addWidget(self.area)
        v = QVBoxLayout(self.body)
        v.setContentsMargins(8, 6, 8, 8)
        v.setSpacing(4)

        head = QHBoxLayout()
        head.setContentsMargins(10, 0, 2, 0)
        head.setSpacing(8)
        head.addWidget(F.label("Устройства", 14, weight=QFont.Weight.DemiBold), 1)
        self.spin = Spinner(14)
        self.spin.hide()
        head.addWidget(self.spin)
        self.again = F.IconBtn(F.line_icon("refresh", F.ICON_PX, T.accent), "Искать снова", self.search, focus=True)
        head.addWidget(self.again)
        self.plus = F.IconBtn(F.R.icon("plus", F.ICON_PX, T.accent), "Добавить устройство",
                              lambda: self.show_add(self.add_box.isHidden()), focus=True)
        head.addWidget(self.plus)
        v.addLayout(head)

        self.list = QWidget()
        self.rows = QVBoxLayout(self.list)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(2)
        self.scroll = _scroll(self.list)
        v.addWidget(self.scroll)

        # nothing found: what to check
        self.empty = QWidget()
        el = QVBoxLayout(self.empty)
        el.setContentsMargins(6, 2, 6, 2)
        el.setSpacing(5)
        self.nothing = F.label(SAID["none"], 12.5, weight=QFont.Weight.DemiBold, wrap=True)     # what happened comes first
        el.addWidget(self.nothing)
        self.howto = Howto(WIDTH - 2 - 16 - 12)
        for i, t in enumerate(STEPS):
            el.addWidget(F.label(t, 11.5, T.fg_a(0.8), wrap=True))
            if i == HOWTO_STEP:
                el.addWidget(self.howto)
        again = QPushButton()
        again.setText("Искать снова")
        again.setFont(F.font(12))
        again.setFixedHeight(F.BTN_H)
        again.setCursor(Qt.CursorShape.PointingHandCursor)
        again.setStyleSheet(F.outline_css())
        again.clicked.connect(self.search)
        el.addWidget(again, 0, Qt.AlignmentFlag.AlignLeft)
        v.addWidget(self.empty)

        # "+": an address, or a Tailscale device
        self.add_box = QWidget()
        av = QVBoxLayout(self.add_box)
        av.setContentsMargins(6, 2, 6, 2)
        av.setSpacing(8)
        ar = QHBoxLayout()
        ar.setSpacing(8)
        self.ip = QLineEdit()
        self.ip.setPlaceholderText("IP-адрес ТВ")
        self.ip.setFont(F.font(12))
        self.ip.setFixedHeight(F.BTN_H)
        self.ip.setStyleSheet(F.field_css())
        self.ip.returnPressed.connect(self.add_ip)
        ar.addWidget(self.ip, 1)
        self.add = QPushButton()
        self.add.setText("Добавить")
        self.add.setFont(F.font(12, QFont.Weight.DemiBold))
        self.add.setFixedHeight(F.BTN_H)
        self.add.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add.setStyleSheet(F.primary_css(pad="padding:0 14px;"))
        self.add.clicked.connect(self.add_ip)
        ar.addWidget(self.add)
        av.addLayout(ar)
        av.addWidget(F.label("Адрес — на ТВ: Настройки → Сеть.", 10.5, T.fg_a(0.55), wrap=True))
        self.tailnet = None                     # TVs on the tailnet (fling_tailscale): made on the first "+"
        self.add_box.hide()
        v.addWidget(self.add_box)

        self.status = F.plain(F.label("", 11.5, wrap=True))
        self.status.setContentsMargins(10, 2, 10, 2)
        v.addWidget(self.status)
        v.addStretch(1)
        state.changed.connect(self._later)

    # -- opening and closing

    def open_by(self, by):
        """Above the button `by`, at the right edge of its window; or over the window `by`."""
        self._by = by
        for ip in list(self._rows):             # a new look at the list: sorted afresh
            self._drop(ip)
        self._added_ip = None
        self.ip.clear()
        self.show_add(False)                    # … and shown as things are now
        self.winId()
        top = by.window().windowHandle()
        if top is not None and by.window().isVisible():
            self.windowHandle().setTransientParent(top)       # Wayland places a popup by its parent only
        self._place()
        self.show()
        self.raise_()
        self.activateWindow()

    def _place(self):
        by = self._by
        if by is None:
            return
        w = by.window()
        scr = (w.screen() if w.isVisible() else None) or QGuiApplication.primaryScreen()
        av = scr.availableGeometry()
        if w.isVisible() and isinstance(by, QAbstractButton):
            x = w.geometry().right() - 8 - self.width() + 1
            y = by.mapToGlobal(QPoint(0, 0)).y() - 4 - self.height()
        else:                                   # asked for by a window, or no panel in sight
            mid = w.geometry().center() if w.isVisible() else av.center()
            x, y = mid.x() - self.width() // 2, mid.y() - self.height() // 2
        self.move(max(av.left() + 4, min(x, av.right() - self.width() - 4)),
                  max(av.top() + 4, min(y, av.bottom() - self.height() - 4)))

    def hideEvent(self, e):
        super().hideEvent(e)
        self.closed_at = time.monotonic()
        self._soon.stop()
        self.spin.set_running(False)
        self.howto.stop()
        self.state.stop_scan()                  # nobody is looking at the results any more
        self.closed.emit()

    def showEvent(self, e):
        super().showEvent(e)
        self.sync()

    # -- what it does

    def search(self):
        self.state.scan()
        self.sync()

    def show_add(self, on: bool):
        self.add_box.setVisible(on)
        self._error = None
        if on:
            if self.tailnet is None:
                self.tailnet = F.TS.TailnetSection(self.state)
                self.add_box.layout().addWidget(self.tailnet)
            self.tailnet.refresh()
            self.ip.setFocus()
        self.plus.set_icon("close" if on else F.R.icon("plus", F.ICON_PX, F.T.accent))
        self.plus.setToolTip(F.tr("Назад к списку" if on else "Добавить устройство"))
        self.sync()
        if self.isVisible():
            self.state.changed.emit()           # the panel gives the keyboard to the field, or takes it back

    def add_ip(self):
        ip = self.ip.text().strip()
        if not ip:
            self.ip.setFocus()
            return
        self.state.last_error = self._error = None
        self._added_ip = ip
        if F.TS.wants(ip):                     # a tailnet IP or a MagicDNS name
            F.TS.add(self.state, ip, on_ip=lambda real: setattr(self, "_added_ip", real))
        else:
            # as it will be listed ("192.168.1.050" was waited for in vain); None: not an address, said at once
            self._added_ip = self.state.add_device_ip(ip) or ip
        self.sync()

    def _tv(self, ip):
        return next((d for d in self.state.devices if d["ip"] == ip), None)

    def _pick(self, ip):
        d = self._tv(ip)
        if d:
            self.state.select_device(d)
            self.hide()

    def _forget(self, ip):
        d = self._tv(ip)
        if d:
            self.state.forget_device(d)

    # -- what it shows

    def _later(self):
        if self.isVisible() and not self._soon.isActive():      # hidden: opening it catches up
            self._soon.start()

    def _sync_soon(self):
        if self.isVisible():
            self.sync()

    def sync(self):
        s = self.state
        if self._added_ip:
            if s.last_error:
                self._error, self._added_ip = s.last_error, None
            elif any(d["ip"] == self._added_ip and d.get("manual") for d in s.devices):
                self._added_ip = None
                self.ip.clear()
                self.show_add(False)
                return
        self._sync_rows()
        adding = not self.add_box.isHidden()
        nothing = not s.devices and not s.scanning and s.search_note == "none" and not adding
        self.empty.setVisible(nothing)
        (self.howto.play if nothing and self.isVisible() else self.howto.stop)()
        self.spin.set_running(s.scanning)
        self.again.setVisible(not s.scanning and not nothing and not adding)   # the empty list has its own button
        text, col = self._say()
        self.status.setText(F.typo_ru(F.tr(text)))
        self.status.setStyleSheet(f"color:{_css(col)};background:transparent")
        self.status.setVisible(bool(text) and not (nothing and text == SAID["none"]))      # it is the heading there
        self.adjustSize()
        if self._error and self.area.verticalScrollBar().maximum() > 0:       # below the edge of a low screen
            self.area.ensureWidgetVisible(self.status)

    def _say(self) -> tuple[str, QColor]:
        """The one line at the bottom: an address being added, else how the search goes."""
        s, T = self.state, F.T
        if self._error:
            return self._error, T.red
        if self._added_ip:
            return F.tr("Проверяю {ip}…").replace("{ip}", self._added_ip), T.fg_a(0.7)
        if s.search_note in ("offline", "vpn") and not s.net_scanning:
            return SAID[s.search_note], T.orange
        if s.scanning:
            return ("Ищу экраны Miracast…" if not s.net_scanning else "Ищу ещё…" if s.devices
                    else "Ищу устройства…"), T.fg_a(0.7)
        if s.search_note and s.devices and not any(s.tv_status(d) for d in s.devices):
            return "Не найдено", T.fg_a(0.7)          # none of the TVs on the list answers either
        return (SAID["none"] if s.search_note and not s.devices else ""), T.fg_a(0.7)

    def _kind(self, d, online) -> str:
        if online is False:
            return F.tr("нет связи" if self.state.search_note == "vpn" else "не в сети")
        if d.get("via"):
            return F.TS.net_name(d)
        k = self.state.device_kind(d)
        what = TYPES.get(k) or F.SV.NT.KINDS.get(k, "")
        # two of one name: the address tells them apart, or a click goes to the wrong room
        if not d["ip"].startswith("wfd:") and sum(x.get("name") == d.get("name") for x in self.state.devices) > 1:
            return " · ".join(x for x in (what, d["ip"]) if x)
        return what

    def _sync_rows(self):
        """The rows follow the list: one per address, changed in place. A TV found while the window
        is open goes to the end, so nothing moves under the pointer."""
        s = self.state
        cur = s.device["ip"] if s.device else None
        tvs = {d["ip"]: d for _title, ds in s.grouped_devices() for d in ds}
        for ip in [ip for ip in self._rows if ip not in tvs]:
            self._drop(ip)
        for ip in tvs:
            if ip not in self._rows:
                row = self._rows[ip] = TvRow()
                row.clicked.connect(lambda _=False, ip=ip: self._pick(ip))
                row.remove.connect(lambda ip=ip: self._forget(ip))
                self.rows.addWidget(row)
        for ip, row in self._rows.items():
            on = s.tv_status(tvs[ip])
            row.show_tv(tvs[ip], self._kind(tvs[ip], on), ip == cur, on)
        n = len(self._rows)
        self.scroll.setVisible(n > 0)
        self.scroll.setFixedHeight(min(n, MAX_ROWS) * (ROW_H + 2) - 2 if n else 0)

    def _drop(self, ip):
        w = self._rows.pop(ip)
        self.rows.removeWidget(w)
        w.hide()                                # gone at once, not when deleteLater runs
        w.deleteLater()

    def _whole(self) -> int:
        """The height of all of it at the window's width."""
        lay = self.body.layout()
        lay.activate()
        h = lay.totalHeightForWidth(WIDTH - 2) if lay.hasHeightForWidth() else lay.totalSizeHint().height()
        return h + 2

    def sizeHint(self):
        """The whole content, but no taller than the screen (the rest scrolls)."""
        h, scr = self._whole(), self.screen()
        return QSize(WIDTH, min(h, scr.availableGeometry().height() - 60) if scr else h)

    def adjustSize(self):
        """Its bottom edge stays by the button (also called by the Tailscale group after it changes)."""
        size = self.sizeHint()
        # with a scroll bar beside it the picture gives way by as much, not the edges of the lines
        w = self.howto.full - (10 if size.height() < self._whole() else 0)
        self.howto.setFixedSize(w, w * 9 // 16)
        # a scroll bar only when the screen is too low for it all: one shown for a moment while the text
        # grew made the lines narrower, so longer, and then it stayed and the last line was cut
        P_ = Qt.ScrollBarPolicy
        self.area.setVerticalScrollBarPolicy(P_.ScrollBarAsNeeded if size.height() < self._whole() else P_.ScrollBarAlwaysOff)
        if size != self.size():
            self.resize(size)
            self._place()

    def paintEvent(self, _):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(T.fg_a(0.16), 1))
        p.setBrush(T.surface2)
        r = F.CARD_R if self.round else 0
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), r, r)
        p.end()


def _scroll(w: QWidget) -> QScrollArea:
    a = QScrollArea()
    a.setWidget(w)
    a.setWidgetResizable(True)
    a.setFrameShape(QFrame.Shape.NoFrame)
    a.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    a.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return a


def open_picker(panel, by=None, search: bool = True):
    """Open the chooser of the panel `panel`: above its "Choose" button, or over the window `by`
    that asked for it. Starts a search unless one runs."""
    panel._picker_toggle(True, by, search)
    return panel._devices
