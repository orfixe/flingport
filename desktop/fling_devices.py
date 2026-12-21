# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""The TV chooser: a small window instead of a context menu.

Opening it starts a search right away; while Flingport looks for TVs a radar animation
runs and the TVs already known stay listed. Each TV is a card (name, model, address,
remote pairing); a click switches to it. A TV can be added by IP inline, and TVs added
by hand can be removed. The window follows `State.changed`, so a search started
anywhere else (tray, Connect TV) shows here too.
"""
from __future__ import annotations

import math
import time

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

F = None          # fling_app, set by open_picker()

PHRASES = [
    ("Flingport — телевизоры", "Flingport — TVs"),
    ("Телевизоры", "TVs"),
    ("Искать снова", "Search again"),
    ("Ищу телевизоры в этой сети…", "Looking for TVs on this network…"),
    ("До 10 секунд.", "Up to 10 seconds."),
    ("Сеть проверена, ищу экраны Miracast…", "The network is checked, looking for Miracast displays…"),
    ("Нет сети. Подключите компьютер к Wi‑Fi или кабелем к роутеру.",
     "No network. Connect the computer to Wi‑Fi or to the router by cable."),
    ("VPN не пускает к домашней сети. Отключите его или добавьте домашнюю сеть в исключения.",
     "A VPN blocks the home network. Turn it off or add the home network to its exceptions."),
    ("Телевизоры не найдены", "No TVs found"),
    ("Проверьте, что телевизор включён и подключён к той же сети Wi‑Fi, что и компьютер. "
     "Если ТВ в другой подсети, добавьте его по IP-адресу.",
     "Make sure the TV is on and connected to the same Wi‑Fi network as this computer. "
     "If the TV is on another subnet, add it by its IP address."),
    ("Только что найден в сети", "Seen on the network just now"),
    ("Сейчас выбран", "Selected"),
    ("пульт связан", "remote paired"),
    ("добавлен по IP", "added by IP"),
    ("Убрать из списка", "Remove from the list"),
    ("Добавить по IP", "Add by IP"),
    ("Добавить", "Add"),
    ("IP-адрес, например 192.168.1.50", "IP address, for example 192.168.1.50"),
    ("IP-адрес можно найти на ТВ: Настройки → Сеть.", "The TV shows its IP address in Settings → Network."),
    ("Проверяю {ip}…", "Checking {ip}…"),
    ("Найдено: {n}", "Found: {n}"),
    ("Выбрать…", "Choose…"),
    ("через Tailscale", "via Tailscale"),
]


# why a search found nothing (State.search_note)
SAID = {"none": "Телевизоры не найдены",
        "offline": "Нет сети. Подключите компьютер к Wi‑Fi или кабелем к роутеру.",
        "vpn": "VPN не пускает к домашней сети. Отключите его или добавьте домашнюю сеть в исключения."}
BATCH_MS = 250            # changes of the list are shown together, at most this often


def _css(c: QColor) -> str:
    return F.Theme.css(c)


# ---------------------------------------------------------------- radar animation

class Radar(QWidget):
    """Three rings spreading from a TV icon while the search runs (motion off: they stand, lit in turn)."""

    def __init__(self, size: int = 64):
        super().__init__()
        self.setFixedSize(size, size)
        self._timer = F.MO.Beat(self, self.update)

    def start(self):
        self._timer.go()
        self.show()

    def stop(self):
        self._timer.stop()

    def paintEvent(self, _):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.width()
        c = s / 2
        t = self._timer.t()
        for k in range(3):                        # three rings, a third of a period apart
            if self._timer.moving:
                ph = (t / 1.8 + k / 3) % 1.0
                a = 0.55 * (1 - ph)
            else:
                ph = (k + 1) / 3.2
                a = 0.75 if k == self._timer.lit() else 0.2
            r = 10 + ph * (c - 11)
            col = QColor(T.accent)
            col.setAlphaF(max(0.0, a))
            pen = QPen(col, 1.6)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(c - r, c - r, 2 * r, 2 * r))
        dot = QColor(T.accent)
        dot.setAlphaF(0.16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(dot)
        p.drawEllipse(QRectF(c - 15, c - 15, 30, 30))
        F.glyph("tv", 18, T.accent, 1.6).paint(p, int(c - 9), int(c - 9), 18, 18)
        p.end()


class Spinner(QWidget):
    """A small arc turning inside the "Search again" button (motion off: three dots, lit in turn)."""

    def __init__(self, size: int = 14):
        super().__init__()
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._timer = F.MO.Beat(self, self.update)

    def set_running(self, on: bool):
        (self._timer.go if on else self._timer.stop)()
        self.update()

    def paintEvent(self, _):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.width()
        if self._timer.isActive() and not self._timer.moving:
            F.MO.paint_dots(p, QPointF(s / 2, s / 2), 4.5, 1.6, T.accent, self._timer.lit())
            p.end()
            return
        pen = QPen(T.accent, 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        r = QRectF(1.5, 1.5, s - 3, s - 3)
        if self._timer.isActive():
            p.drawArc(r, int(-(self._timer.t() * 560 % 360) * 16), 270 * 16)
        else:                                      # still: a "refresh" arrow
            p.drawArc(r, 60 * 16, 280 * 16)
            a = math.radians(60)
            x, y = s / 2 + (s / 2 - 1.5) * math.cos(a), s / 2 - (s / 2 - 1.5) * math.sin(a)
            p.drawLine(int(x), int(y), int(x + 4), int(y))
            p.drawLine(int(x), int(y), int(x), int(y - 4))
        p.end()


# ---------------------------------------------------------------- one TV

class TvCard(QFrame):
    clicked = pyqtSignal()
    remove = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._shown = None
        self.setObjectName("card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(58)
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 0, 10, 0)
        h.setSpacing(11)
        self.ic = QLabel()
        self.ic.setFixedSize(22, 22)
        self.ic.setStyleSheet("background:transparent;border:none")
        h.addWidget(self.ic)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.setContentsMargins(0, 0, 0, 0)
        # one line each, whole or ending in … with the rest in the tooltip (a plain label was cut
        # mid-letter, and "via Tailscale" at the end of a long line was simply gone)
        T = F.T
        self.name = F.OneLine(13, T.fg, QFont.Weight.DemiBold, plain=True)
        self.sub = F.OneLine(10.5, T.fg_a(0.55), plain=True)
        col.addStretch(1)
        for w in (self.name, self.sub):
            w.setStyleSheet(w.styleSheet() + ";border:none")
            col.addWidget(w)
        col.addStretch(1)
        h.addLayout(col, 1)
        self.dot = QLabel()
        self.dot.setFixedSize(7, 7)
        h.addWidget(self.dot)
        self.mark = QLabel()
        self.mark.setFixedSize(20, 20)
        self.mark.setToolTip(F.tr("Сейчас выбран"))
        self.mark.setStyleSheet(f"background:{_css(T.accent)};border-radius:10px;border:none")
        self.mark.setPixmap(_check_pixmap(20))
        h.addWidget(self.mark)
        self.x = F.IconBtn("close", "Убрать из списка", self.remove.emit, focus=True)
        h.addWidget(self.x)

    def show_tv(self, d: dict, current: bool, paired: bool, fresh: bool, online=None):
        what = (dict(d), current, paired, fresh, online)
        if what == self._shown:
            return
        self._shown = what
        T = F.T
        border = _css(T.accent) if current else _css(T.fg_a(0.10))
        bg = _css(T.acc_a(0.12)) if current else _css(T.fg_a(0.04))
        self.setStyleSheet(f"QFrame#card{{background:{bg};border:1px solid {border};border-radius:10px}}"
                           f"QFrame#card:hover{{background:{_css(T.acc_a(0.18) if current else T.fg_a(0.08))}}}")
        self.ic.setPixmap(F.glyph("tv", 22, T.accent if current else T.fg_a(0.75), 1.6).pixmap(22, 22))
        self.name.setText(F.TA.clean_name(d.get("name") or d["ip"]))
        ip = "" if d["ip"].startswith("wfd:") else d["ip"]      # Miracast: no IP, Wi-Fi Direct
        model = d.get("model") if d.get("model") != d.get("name") else ""
        how = [F.tr("пульт связан")] if paired else []
        if d.get("via") == "tailscale":
            how.append(F.tr("через Tailscale"))
        elif d.get("manual"):
            how.append(F.tr("добавлен по IP"))
        # a narrow card: the model goes first, then the address — how it is reached stays
        forms = [[model, ip, *how], [ip, *how], how]
        forms = [" · ".join(b for b in f if b) for f in forms]
        forms = [f for i, f in enumerate(forms) if f and f not in forms[:i]] or [""]
        self.sub.setText(forms[0], forms[1:])
        self.dot.setVisible(online is not None or fresh)       # reachable now (green) / not (red)
        ok = online if online is not None else True
        self.dot.setToolTip(F.tr("В сети" if online else "Не в сети" if online is False else "Только что найден в сети"))
        self.dot.setStyleSheet(f"background:{_css(T.green if ok else T.red)};border-radius:3px;border:none")
        self.mark.setVisible(current)
        self.x.setVisible(bool(d.get("manual")))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()


def _check_pixmap(s: int):
    from PyQt6.QtGui import QPixmap, QGuiApplication
    dpr = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1
    pm = QPixmap(int(s * dpr), int(s * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor("white"), 2.0)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawPolyline(*[__import__("PyQt6.QtCore", fromlist=["QPointF"]).QPointF(x * s, y * s)
                     for x, y in ((0.29, 0.52), (0.44, 0.66), (0.72, 0.36))])
    p.end()
    return pm


# ---------------------------------------------------------------- the window

class DevicePicker(QWidget):
    def __init__(self, state):
        super().__init__(None, Qt.WindowType.Window)
        T = F.T
        self.state = state
        self.setWindowTitle(F.tr("Flingport — телевизоры"))
        self.setWindowIcon(F.tray_icon())
        pal = self.palette()
        pal.setColor(self.backgroundRole(), T.bg)
        self.setPalette(pal)
        self.setAutoFillBackground(True)
        self.setFixedWidth(380)
        self._cards: dict[str, TvCard] = {}     # ip → its card, in the order shown
        self._groups: dict[str, str] = {}       # ip → the heading it is under
        self._heads: list[QLabel] = []
        self._soon = QTimer(self, singleShot=True, interval=BATCH_MS)
        self._soon.timeout.connect(self._sync_soon)
        self._added_ip = None

        # Everything sits in a scroll area: with the tailnet group and its security note the
        # window can be taller than a small or scaled screen, and must scroll, not overlap.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.body = QWidget()
        self.body.setObjectName("pickbody")
        self.body.setStyleSheet("QWidget#pickbody{background:transparent}")
        self.page = QScrollArea()
        self.page.setWidget(self.body)
        self.page.setWidgetResizable(True)
        self.page.setFrameShape(QFrame.Shape.NoFrame)
        self.page.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.page.setStyleSheet("QScrollArea{background:transparent}"
                                "QWidget#qt_scrollarea_viewport{background:transparent}")
        outer.addWidget(self.page)
        v = QVBoxLayout(self.body)
        v.setContentsMargins(*F.PAGE_MARGINS)
        v.setSpacing(F.PAGE_SPACING)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(F.h1("Телевизоры"), 1)
        self.again = QPushButton()
        self.again.setText("Искать снова")
        self.again.setFont(F.font(12))
        self.again.setCursor(Qt.CursorShape.PointingHandCursor)
        self.again.setFixedHeight(F.BTN_H)
        self.again.setStyleSheet(F.outline_css(pad="padding:0 12px 0 30px;"))
        self.again.clicked.connect(self.search)
        self.spin = Spinner(14)
        self.spin.setParent(self.again)
        self.spin.move(11, 7)
        head.addWidget(self.again)
        v.addLayout(head)

        # searching: radar + text
        self.searching = QWidget()
        sh = QHBoxLayout(self.searching)
        sh.setContentsMargins(4, 0, 0, 0)
        sh.setSpacing(14)
        self.radar = Radar(64)
        sh.addWidget(self.radar)
        st = QVBoxLayout()
        st.setSpacing(2)
        st.addStretch(1)
        st.addWidget(F.label("Ищу телевизоры в этой сети…", 13, T.fg, QFont.Weight.DemiBold))
        self.wait_text = F.label("До 10 секунд.", 11, T.fg_a(0.55))
        st.addWidget(self.wait_text)
        st.addStretch(1)
        sh.addLayout(st, 1)
        v.addWidget(self.searching)

        self.list = QWidget()
        self.list.setStyleSheet("background:transparent")
        self.rows = QVBoxLayout(self.list)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(8)
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.list)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea{background:transparent}")
        v.addWidget(self.scroll, 1)

        # nothing found
        self.empty = QFrame()
        self.empty.setObjectName("empty")
        self.empty.setStyleSheet(f"QFrame#empty{{background:{_css(T.fg_a(0.04))};border-radius:10px}}")
        el = QVBoxLayout(self.empty)
        el.setContentsMargins(14, 12, 14, 12)
        el.setSpacing(4)
        self.empty_text = F.label("Телевизоры не найдены", 13, T.fg, QFont.Weight.DemiBold, wrap=True)
        el.addWidget(self.empty_text)
        el.addWidget(F.label("Проверьте, что телевизор включён и подключён к той же сети Wi‑Fi, что и компьютер. "
                             "Если ТВ в другой подсети, добавьте его по IP-адресу.", 11, T.fg_a(0.6), wrap=True))
        v.addWidget(self.empty)

        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background:{_css(T.fg_a(0.08))}")
        v.addWidget(line)

        # add by IP
        v.addWidget(F.label("Добавить по IP", 12, T.fg, QFont.Weight.DemiBold))
        ar = QHBoxLayout()
        ar.setSpacing(8)
        self.ip = QLineEdit()
        self.ip.setPlaceholderText("IP-адрес, например 192.168.1.50")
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
        self.add.setStyleSheet(
            F.primary_css(pad="padding:0 14px;"))
        self.add.clicked.connect(self.add_ip)
        ar.addWidget(self.add)
        v.addLayout(ar)
        self.hint = F.label("IP-адрес можно найти на ТВ: Настройки → Сеть.", 10.5, T.fg_a(0.5), wrap=True)
        v.addWidget(self.hint)

        # TVs on the tailnet (fling_tailscale): remote control away from home
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background:{_css(T.fg_a(0.08))}")
        v.addWidget(line)
        self.tailnet = F.TS.TailnetSection(state)
        v.addWidget(self.tailnet)

        state.changed.connect(self._later)
        self.sync()

    def _later(self):
        if self.isVisible() and not self._soon.isActive():      # hidden: showEvent catches up
            self._soon.start()

    def _sync_soon(self):
        if self.isVisible():
            self.sync()

    def showEvent(self, e):
        for ip in list(self._cards):                   # a new look at the list: grouped and sorted afresh
            self._drop(ip)
        self.sync()
        super().showEvent(e)

    def _drop(self, ip):
        w = self._cards.pop(ip)
        self._groups.pop(ip, None)
        self.rows.removeWidget(w)
        w.hide()                                       # gone at once, not when deleteLater runs
        w.deleteLater()

    def search(self):
        if not self.state.scanning:
            self.state.scan()
        self.tailnet.refresh()

    def add_ip(self):
        ip = self.ip.text().strip()
        if not ip:
            self.ip.setFocus()
            return
        self.state.last_error = None
        self._added_ip = ip
        if F.TS.wants(ip):                     # a tailnet IP or a MagicDNS name
            F.TS.add(self.state, ip, on_ip=lambda real: setattr(self, "_added_ip", real))
            self.hint.setText(F.tr("Проверяю {ip} через Tailscale…").replace("{ip}", ip))
        else:
            real = self.state.add_device_ip(ip)
            if not real:                       # not an address: the reason is shown at once (sync)
                self.sync()
                return
            self._added_ip = real              # as it will be listed: "192.168.1.050" waited for in vain
            self.hint.setText(F.tr("Проверяю {ip}…").replace("{ip}", real))
        self.hint.setStyleSheet(f"color:{_css(F.T.fg_a(0.6))};background:transparent")

    def pick(self, d):
        self.state.select_device(d)
        self.close()

    def sync(self):
        T = F.T
        s = self.state
        scanning = bool(s.scanning)
        self.searching.setVisible(scanning)
        self.wait_text.setText(F.tr("До 10 секунд." if s.net_scanning else "Сеть проверена, ищу экраны Miracast…"))
        (self.radar.start if scanning else self.radar.stop)()
        self.spin.set_running(scanning)
        self.again.setEnabled(not scanning)
        note = "" if scanning else s.search_note
        self.empty.setVisible(not scanning and (not s.devices or note in ("offline", "vpn")))
        self.empty_text.setText(F.tr(SAID.get(note, SAID["none"])))
        self._sync_rows()
        # add-by-IP feedback
        if self._added_ip:
            err = s.last_error
            if err:
                self.hint.setText(F.tr(err))
                self.hint.setStyleSheet(f"color:{_css(T.red)};background:transparent")
                self._added_ip = None
            elif any(d["ip"] == self._added_ip for d in s.devices):
                self.ip.clear()
                self.hint.setText(F.tr("IP-адрес можно найти на ТВ: Настройки → Сеть."))
                self.hint.setStyleSheet(f"color:{_css(T.fg_a(0.5))};background:transparent")
                self._added_ip = None
        self.adjustSize()

    def _sync_rows(self):
        """The cards follow the list: one per address, changed in place. A TV found while the window
        is open goes to the end, so nothing moves under the pointer."""
        s = self.state
        cur = s.device["ip"] if s.device else None
        now, tvs = time.monotonic(), {}
        for title, ds in s.grouped_devices():
            for d in ds:
                tvs[d["ip"]] = d
                self._groups.setdefault(d["ip"], title)
        gone, new = [ip for ip in self._cards if ip not in tvs], [ip for ip in tvs if ip not in self._cards]
        for ip in gone:
            self._drop(ip)
        for ip in new:
            card = self._cards[ip] = TvCard()
            card.clicked.connect(lambda ip=ip: self._pick_ip(ip))
            card.remove.connect(lambda ip=ip: self._forget_ip(ip))
        for ip, card in self._cards.items():
            d = tvs[ip]
            card.show_tv(d, ip == cur, bool(s.atv.paired(ip)), now - s.seen_at.get(ip, -1e9) < 20, s.tv_status(d))
        if gone or new or not self.rows.count():
            while self.rows.count():                   # the cards stay, only their places are given anew
                self.rows.takeAt(0)
            for h in self._heads:
                h.hide()
                h.deleteLater()
            self._heads, last = [], None
            mixed = len({self._groups[ip] for ip in self._cards}) > 1
            for ip, card in self._cards.items():
                if mixed and self._groups[ip] != last:       # headings only when kinds are mixed
                    last = self._groups[ip]
                    h = F.label(last, 10.5, F.T.fg_a(0.5), QFont.Weight.DemiBold)
                    h.setContentsMargins(4, 6 if self._heads else 0, 0, 0)
                    self.rows.addWidget(h)
                    self._heads.append(h)
                self.rows.addWidget(card)
            self.rows.addStretch(1)
        n = len(self._cards)
        self.scroll.setVisible(n > 0)
        self.scroll.setFixedHeight(min(n, 4) * 66 + min(len(self._heads), 3) * 24 - (8 if n else 0))

    def _tv(self, ip):
        return next((d for d in self.state.devices if d["ip"] == ip), None)

    def _pick_ip(self, ip):
        d = self._tv(ip)
        if d:
            self.pick(d)

    def _forget_ip(self, ip):
        d = self._tv(ip)
        if d:
            self.state.forget_device(d)

    def sizeHint(self):
        """The whole content, but no taller than the screen (the rest scrolls)."""
        w = self.width()
        lay = self.body.layout()
        # measured as if the scroll bar were there: once shown, it only goes away if the
        # narrower text fits too
        sbw = self.page.verticalScrollBar().sizeHint().width()
        h = lay.totalHeightForWidth(w - sbw) if lay.hasHeightForWidth() else -1
        if h <= 0:
            h = self.body.sizeHint().height()
        scr = self.screen()
        if scr is not None:
            h = min(h, scr.availableGeometry().height() - 60)
        return QSize(w, max(h, 240))

    def adjustSize(self):
        """QWidget.adjustSize caps a window at 2/3 of the screen; fit the content instead
        (also called by the tailnet group after it changes)."""
        self.resize(self.sizeHint())

    def closeEvent(self, e):
        self.radar.stop()
        self.spin.set_running(False)
        self.state.stop_scan()                         # nobody is looking at the results any more
        super().closeEvent(e)


def open_picker(app_module, holder, search: bool = True):
    """Open (or raise) the TV chooser for the panel `holder`; starts a search unless one runs."""
    global F
    F = app_module
    win = getattr(holder, "_devices", None)
    if win is None:
        win = DevicePicker(holder.state)
        holder._devices = win
    win.show()
    win.raise_()
    win.activateWindow()
    if search:
        win.search()
    return win
