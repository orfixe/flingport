# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Fling Agent in words: what it is, why one would put it on the TV, and the keys to install, update and remove it.
The same few lines everywhere: the panel's one offer, Connect TV, Settings, the dimming menu, LIVE's cursor and the
"TV" card. What is known of the TV and what is done to it: fling_widgetagent."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout

import fling_widgetagent as WA
import fling_widgets as W

F = None                        # the fling_app module, set by it

NAME = "Fling Agent"
LINE = "Затемняет экран ТВ, держит его на связи во сне и предупреждает о неполадках."
REST = "Пульт работает и без него. Меньше 110 КБ, без интернета, можно удалить."
INSTALL, UPDATE, REMOVE = "Установить", "Обновить Fling Agent", "Удалить"
FOR_DIM = "Для затемнения нужен Fling Agent на ТВ."
FOR_CURSOR = "Без Fling Agent курсор на ТВ может не совпадать с мышью."
NEEDS_ADB = "Сначала включите отладку (ADB) на ТВ."
STATES = {"missing": "не установлен", "ok": "установлен", "old": "есть обновление", "silent": "не запущен",
          "checking": "проверяю…", "busy": "устанавливаю…"}
PROBLEMS = {"disk_low": "мало места", "ram_low": "мало памяти", "hot": "перегрев", "wifi_weak": "слабый Wi‑Fi"}
DONE = "Fling Agent установлен."
FAILED = "Fling Agent не установился. Посмотрите, не спрашивает ли что-нибудь ТВ, и попробуйте ещё раз в «Подключении ТВ»."
ASK_REMOVE = "Удалить Fling Agent с «{name}»?"
LOSES = ("Перестанут работать затемнение, точный курсор и замер отклика в LIVE, предупреждения о месте и нагреве. "
         "Пульт, громкость, ввод текста и трансляция останутся.")
REMOVED = "Fling Agent удалён с ТВ."
NOT_REMOVED = "Fling Agent не удалился: ТВ не ответил."
PHRASES = [
    (LINE, "Dims the TV's screen, keeps it reachable while it sleeps and warns about problems."),
    (REST, "The remote works without it. Under 110 KB, no internet access, can be removed."),
    (UPDATE, "Update Fling Agent"),
    (FOR_DIM, "Dimming needs Fling Agent on the TV."),
    (FOR_CURSOR, "Without Fling Agent the cursor on the TV may not match the mouse."),
    (NEEDS_ADB, "Turn on debugging (ADB) on the TV first."),
    (STATES["missing"], "not installed"), (STATES["ok"], "installed"), (STATES["old"], "update available"),
    (STATES["silent"], "not running"), (STATES["checking"], "checking…"), (STATES["busy"], "installing…"),
    ("мало места", "low storage"), ("мало памяти", "low memory"), ("перегрев", "overheating"), ("слабый Wi‑Fi", "weak Wi‑Fi"),
    (DONE, "Fling Agent is installed."),
    (FAILED, "Fling Agent wasn't installed. See if the TV is asking something, and try again in Connect TV."),
    (ASK_REMOVE, "Remove Fling Agent from “{name}”?"),
    (LOSES, "Dimming, the exact cursor and the response time in LIVE, and the warnings about space and heat stop working. "
            "The remote, volume, typing and casting stay."),
    (REMOVED, "Fling Agent was removed from the TV."),
    (NOT_REMOVED, "Fling Agent wasn't removed: the TV didn't answer."),
]


def lines() -> str:
    """The two lines, in the person's language."""
    return F.tr(LINE) + "\n" + F.tr(REST)


def install(state, then=lambda: None) -> None:
    """The person pressed Install, Update or Run. How it went is said once, in the panel or by the system."""
    now = (WA.info(state) or {}).get("state")

    def done(err, *_):
        F.P.notify(F.NT.failed(F.tr(FAILED)) if err else F.NT.done(F.tr(DONE)))
        if not err:
            then()
    try:
        WA.run(state, "start" if now == "silent" else "install", None, done)
    except W.ApiError:
        F.P.notify(F.NT.failed(F.tr(NEEDS_ADB)))
        return
    if now != "silent":
        F.P.notify(F.tr("Установка Fling Agent на ТВ. Если появится окно Play Protect — подтвердите пультом."))


def remove(state, parent) -> None:
    ip, name = state.ip, F.TA.clean_name((state.device or {}).get("name") or state.ip or "")
    if not F.ask(parent, F.tr(ASK_REMOVE).replace("{name}", name), REMOVE, F.tr(LOSES)) or state.ip != ip:
        return
    try:
        WA.remove(state, lambda err: F.P.notify(F.NT.failed(F.tr(NOT_REMOVED)) if err else F.NT.done(F.tr(REMOVED))))
    except W.ApiError:
        F.P.notify(F.NT.failed(F.tr(NEEDS_ADB)))


class Box(QFrame):
    """`kind`: "offer" (the panel's: Install, Not needed), "place" (Connect TV and Settings: how it is, install, update,
    remove) or "live" (LIVE's cursor page). `setup`: opens Connect TV."""

    def __init__(self, state, kind: str, setup=None, installed=lambda: None):
        super().__init__()
        self.state, self.kind, self.setup, self.installed = state, kind, setup, installed
        self._key, self._ip = None, None
        T, quiet = F.T, kind == "offer"
        self.setObjectName("agentbox")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        if kind == "place":
            self.setStyleSheet(F.card_css("agentbox"))
        else:
            self.setStyleSheet(f"QFrame#agentbox{{background:{F.Theme.css(T.acc_a(0.10))};border:none;border-radius:8px}}")
        v = QVBoxLayout(self)
        v.setContentsMargins(*((14, 12, 14, 12) if kind == "place" else (10, 8, 10, 8))); v.setSpacing(5)
        px = 11.5 if kind == "place" else 11
        head = QHBoxLayout(); head.setContentsMargins(0, 0, 0, 0); head.setSpacing(8)
        self.name = F.plain(F.label(NAME, 12.5 if kind == "place" else 12, weight=QFont.Weight.DemiBold))
        self.how = F.label("", px, T.fg_a(0.7))
        head.addWidget(self.name); head.addWidget(self.how)
        if F.LANG != "ar":
            head.addStretch(1)
        self.need = F.label(FOR_CURSOR if kind == "live" else NEEDS_ADB, px, T.fg_a(0.9), wrap=True)
        self.line = F.label(LINE, px + quiet, T.fg_a(0.75), wrap=True)
        self.rest = F.label(REST, px, T.fg_a(0.6 if quiet else 0.75), wrap=True)
        if kind == "live":
            v.addWidget(self.need); v.addLayout(head)
        else:
            v.addLayout(head); v.addWidget(self.need)
        v.addWidget(self.line); v.addWidget(self.rest)
        if F.LANG == "ar":
            head.insertStretch(0, 1); head.insertWidget(1, self.how)     # as the lines under it
            for lab in (self.need, self.line, self.rest):
                lab.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute)
        keys = F.SMALL.Flow(6); keys.setContentsMargins(0, 2, 0, 0)
        self.go = F.small_button(INSTALL, self._go)
        self.no = F.small_button("Не нужно", self._no)
        self.off = F.small_button(REMOVE, lambda: self._mine() and remove(self.state, self.window()))
        for b in (self.go, self.no, self.off):
            if quiet or kind == "live":
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)         # the panel's keys are the TV's; Tab: fling_access
            keys.addWidget(b)
        keys.addStretch(1)
        v.addLayout(keys)
        self.no.setVisible(quiet); self.how.setVisible(kind == "place"); self.need.setVisible(kind == "live")
        self.off.hide()

    def _mine(self) -> bool:
        """The TV these keys were drawn for is still the chosen one."""
        return self._ip == self.state.ip

    def _go(self):
        if not self._mine():
            return
        if self._key and self._key[0] in ("noadb", "asking"):
            if self.setup:
                self.setup()
            return
        install(self.state, self.installed)

    def _no(self):
        if self._mine():
            WA.keep(self.state, self.state.ip, "no")
            F.save_conf(self.state.conf)
            self.state.changed.emit()

    def sync(self) -> bool:
        """As things stand now. True: something changed."""
        d = WA.info(self.state)
        st = d["state"] if d else ""
        kv = ((self.state.tv_health.get(self.state.ip) or {}).get("kv") or {}) if d else {}
        key = d and (st, d["busy"], d["online"], kv.get("version"), tuple((p["code"], p["detail"]) for p in d["problems"]), self.state.ip,
                     (self.state.device or {}).get("name"))
        if key == self._key:
            return False
        self._key, self._ip = key, self.state.ip
        if not d:
            return True
        here, busy, adb = st in ("ok", "old", "silent"), bool(d["busy"]), st not in ("noadb", "asking")
        words = [F.tr(STATES["busy"] if d["busy"] == "install" else STATES.get(st, ""))]
        if here and kv.get("version"):
            words.append(kv["version"])
        words += [F.tr(PROBLEMS[p["code"]]) + (f" ({p['detail']})" if p["detail"] else "") for p in d["problems"] if p["code"] in PROBLEMS]
        F.set_verbatim(self.how, " · ".join(x for x in words if x))
        if self.kind == "place":
            self.need.setVisible(not adb)
        if self.kind != "offer":
            self.go.setText({"old": UPDATE, "silent": "Запустить"}.get(st, INSTALL) if adb else "Подключить ADB")
            self.go.setVisible(st in ("missing", "old", "silent") and d["online"] or not adb and self.setup is not None)
            self.off.setVisible(self.kind == "place" and here and d["online"])
        for b in (self.go, self.off):
            b.setEnabled(not busy)
        name = (self.state.device or {}).get("name") or ""
        for b in (self.go, self.no, self.off):
            b.setAccessibleName(f"{b.text()}: {NAME}" + (f", {name}" if name else ""))
            b.setAccessibleDescription(lines())
        return True

    def fit(self, width: int) -> None:
        """At this width all its words show: the panel's rows have fixed heights."""
        self.setFixedWidth(width)
        self.layout().invalidate()
        self.setFixedHeight(self.layout().totalHeightForWidth(width))
