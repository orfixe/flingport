# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""«Проверить подключение»: is the TV seen, which service answers, is it paired, what works, and one
next step (Panel.check_connection, Settings → About).

It looks with the checks FlingPort makes anyway (State._probe_once, NT.why_silent, fling_caps) and brings
back only a link the TV has already allowed. It never switches debugging on, never asks the TV for a code
and sends no key: pairing starts when the person presses the button for it."""
from __future__ import annotations

import platform
import time

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication, QGridLayout, QHBoxLayout, QPushButton, QWidget

import fling_caps as CAPS
import fling_firewall as FW
import fling_settings as S
import fling_smallfit as SMALL

F = None                    # the fling_app module (open_for)

LIMIT_S = 12.0              # the whole check: then it says what it knows
LINK_S = 6.0                # of these, for a remote that is coming back
POLL_MS = 250

PHRASES = [
    ("Проверить подключение", "Check connection"),
    ("ТВ в сети", "TV on the network"), ("Чем отвечает", "What answers"),
    ("Отвечает", "Answers"), ("Неизвестно", "Unknown"),
    ("Ничего знакомого", "Nothing FlingPort knows"),
    ("Работает по ADB", "Works over ADB"),
    ("Нужно подтверждение на ТВ", "The TV has to allow it"), ("Не связан", "Not paired"),
    ("Нет у этого ТВ", "This TV has none"),
    ("Доступно", "Available"), ("Нужно разрешение", "Needs permission"), ("Сейчас недоступно", "Not available now"),
    ("Не поддерживается", "Not supported"), ("Каналы", "Channels"), ("Настройки ТВ", "TV settings"),
    ("Адрес ТВ мог измениться. Посмотрите его на ТВ: Настройки → Сеть.",
     "The TV's address may have changed. Look it up on the TV: Settings → Network."),
    ("Ввести адрес", "Enter the address"),
    ("Подключите FlingPort к ТВ: на его экране появится код.", "Connect FlingPort to the TV: a code comes up on its screen."),
    ("ТВ в сети, но пульт пока не отвечает.", "The TV is on the network, but its remote doesn't answer yet."),
    ("Всё в порядке. На этот ТВ можно отправлять видео и файлы.", "All is well. You can send videos and files to this TV."),
    ("Скопировать отчёт", "Copy report"),
    ("Без имён и адресов", "Without names and addresses"),
]
# what a person would look for, in this order; the words are the buttons' own
OPS = (("media", "Пауза"), ("volstep", "Громкость"), ("apps", "Приложения"), ("inputs", "Источник"),
       ("channels", "Каналы"), ("settings", "Настройки ТВ"), ("off", "Питание"), ("cast", "Трансляция"))
GROUPS = (("yes", "Доступно"), ("ask", "Нужно разрешение"), ("down", "Сейчас недоступно"),
          ("unknown", "Не проверено"), ("no", "Не поддерживается"))
SERVICE = {6466: "Android TV Remote", 6467: "Android TV Remote", 8008: "Google Cast", 8009: "Google Cast", 5555: "ADB"}


def services(app, d, ports) -> list[str]:
    """The names of what answered."""
    NT = app.SV.NT
    kind = d.get("kind")
    if app.SV.is_miracast(d):
        return ["Miracast"]
    if app.SV.is_sv(d):
        return [NT.LABEL.get(kind, "Samsung" if kind == "samsung" else str(kind))] if ports else []
    return list(dict.fromkeys(SERVICE[p] for p in sorted(ports, key=lambda p: (p not in (6466, 6467), p == 5555, p))
                              if p in SERVICE))


def look(app, st, seen, ports, why=None, again=0, wall="") -> dict:
    """What there is to say, from what is known now. rows: [(caption, mark, words)], step: (words, button,
    action). `again`: how many checks in a row the TV did not answer. The words are not translated yet."""
    d = st.device
    if not d:
        return {"rows": [], "step": ("Телевизор не выбран", "Найти ТВ", "pick")}
    rows = [("ТВ в сети", "ok" if seen else "fail" if seen is False else "off",
             "Отвечает" if seen else "Не отвечает" if seen is False else "Неизвестно")]
    if app.SV.is_miracast(d):
        return {"rows": rows, "step": ("Miracast · Wi‑Fi Direct — только повтор экрана", "Проверить снова", "again")}
    if not seen:                                    # nothing older is passed off as how things are now
        if seen is None:
            return {"rows": rows, "step": ("Состояние ТВ пока неизвестно", "Проверить снова", "again")}
        if again > 1 and why in (None, "off", "vpn_or_off"):
            return {"rows": rows, "step": ("Адрес ТВ мог измениться. Посмотрите его на ТВ: Настройки → Сеть.",
                                           "Ввести адрес", "address")}
        return {"rows": rows, "step": (S.WHY_SILENT.get(why)
                                       or "ТВ не отвечает — он выключен или в другой сети.", "Проверить снова", "again")}
    got = services(app, d, ports)
    rows.append(("Чем отвечает", "ok" if got else "off", " · ".join(got) or "Ничего знакомого"))
    can = {op: CAPS.state(st, op) for op, _ in OPS}
    remote, link = CAPS.state(st, "remote"), st.remote_link()
    if link == "run":
        rows.append(("Пульт", "run", "Подключаюсь к ТВ…"))
    elif remote == "no":
        rows.append(("Пульт", "off", "Нет у этого ТВ"))
    elif link == "ok":
        rows.append(("Пульт", "ok", "Подключено"))
    elif remote == "yes" and st.adb_ok():
        rows.append(("Пульт", "ok", "Работает по ADB"))
    elif remote == "ask" or link == "need":
        rows.append(("Пульт", "need", "Нужно подтверждение на ТВ" if app.SV.is_sv(d) or link == "need" else "Не связан"))
    else:
        rows.append(("Пульт", "fail", "Не отвечает"))
    mark = rows[-1][1]
    if mark in ("fail", "run"):                     # paired, so "yes" as far as FlingPort knows; not at this moment
        can = {op: "down" if v == "yes" and op != "cast" else v for op, v in can.items()}
    for key, title in GROUPS:
        words = [w for op, w in OPS if can[op] == key]
        if words:
            rows.append((title, {"yes": "ok", "ask": "need", "down": "fail"}.get(key, "off"), words))
    return {"rows": rows, "step": _step(app, st, d, mark, can, wall)}


def _step(app, st, d, mark, can, wall) -> tuple:
    if mark == "need":
        if app.SV.is_sv(d):
            state = st.sv.remote.state
            if state == "waiting":
                return "Подтвердите на ТВ его пультом.", "Проверить снова", "again"
            tip = app.SetupWindow._NET_HELP.get(d.get("kind"), ())
            return (tip[0] if tip else "ТВ не разрешил подключение."), "Подключить", "link"
        if st.tv_pairing == "pin":
            return "Введите код с экрана ТВ:", "Подключить", "setup"
        return "Подключите FlingPort к ТВ: на его экране появится код.", "Подключить", "pair"
    if mark in ("fail", "run"):
        return "ТВ в сети, но пульт пока не отвечает.", "Проверить снова", "again"
    if wall and can["cast"] in ("yes", "unknown"):
        return wall, FW.button(wall)[0], "wall"
    return ("Всё в порядке. На этот ТВ можно отправлять видео и файлы." if mark == "off" and can["cast"] == "yes"
            else "Всё в порядке."), "Готово", "close"


def report(app, st, seen, ports, why) -> str:
    """For a bug report: no name, no address, nothing of the home network."""
    d = st.device
    out = [f"FlingPort {app.VERSION}, {platform.system()} {platform.release()}"]
    if not d:
        return "\n".join(out + ["tv: none"])
    out += [f"tv: {st.device_kind(d)}, answers: {seen}" + (f", {why}" if why else ""),
            "ports: " + (", ".join(map(str, sorted(ports))) or "none"),
            f"remote: {st.remote_link()}, paired: {bool(app.SV.is_sv(d) or st.tv_paired)}",
            "can: " + ", ".join(f"{op}={CAPS.state(st, op)}" for op in CAPS.OPS)]
    n = st.probe_summary()
    return "\n".join(out + ["checks: " + ", ".join(f"{k}={v}" for k, v in n.items())])


class Check(QWidget):
    """The window. One check at a time; an answer of the last one, or for the last TV, is dropped."""

    def __init__(self, panel):
        super().__init__(None, Qt.WindowType.Window)
        T = F.T
        self.panel, self.state = panel, panel.state
        F.window_base(self, "FlingPort — " + F.tr("Проверить подключение"))
        self.run, self.turn, self.busy, self.silent = 0, -1, False, 0
        self.seen, self.ports, self.why, self.wall = None, (), None, ""
        self._probed = False
        self._key = self._act = None
        v = SMALL.page(self)
        v.addWidget(F.h1("Проверить подключение", wrap=True))
        self.name = F.OneLine(12.5, T.fg_a(0.7), plain=True)        # a long name is cut here, never the status
        v.addWidget(self.name)
        self.grid_box = QWidget()
        self.grid = QGridLayout(self.grid_box)
        self.grid.setContentsMargins(0, 4, 0, 4)
        self.grid.setHorizontalSpacing(8)
        self.grid.setVerticalSpacing(8)
        self.grid.setColumnStretch(2, 1)
        v.addWidget(self.grid_box)
        self.say = F.label("", 12.5, wrap=True)
        v.addWidget(self.say)
        self.main = QPushButton()
        self.main.setFont(F.font(12.5, QFont.Weight.DemiBold))
        self.main.setFixedHeight(32)
        self.main.setStyleSheet(F.primary_css())
        self.main.clicked.connect(self.act)
        self.copy = QPushButton()
        self.copy.setFont(F.font(12))
        self.copy.setFixedHeight(32)
        self.copy.setStyleSheet(F.outline_css())
        self.copy.setToolTip(F.tr("Без имён и адресов"))
        self.copy.clicked.connect(self.copy_report)
        for b in (self.main, self.copy):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        row = SMALL.Flow(8)
        row.addWidget(self.main)
        row.addWidget(self.copy)
        v.addLayout(row)
        v.addStretch(1)
        self.timer = QTimer(self, interval=POLL_MS)
        self.timer.timeout.connect(self._tick)
        self._copied = QTimer(self, singleShot=True, interval=1800)
        self._copied.timeout.connect(lambda: self.copy.setText(F.tr("Скопировать отчёт")))
        self.copy.setText(F.tr("Скопировать отчёт"))
        self.state.changed.connect(self._changed)

    # -- the check
    def start(self):
        st, d = self.state, self.state.device
        if self.turn != st.turn:
            self.silent = 0
        self.run += 1
        self.turn, self.t0 = st.turn, time.monotonic()
        self.seen, self.ports, self.why, self._probed, self.busy = None, (), None, False, bool(d)
        if not d:
            self.timer.stop()
            return self.show_now()
        run, d, mira = self.run, dict(d), dict(st.sv.mira_seen)
        probe = type(st)._probe_once

        def work():
            seen, ports = probe(d, mira)
            if seen is False:                       # one lost packet is not "off"
                time.sleep(0.5)
                seen, ports = probe(d, mira)
            why = F.SV.NT.why_silent(d["ip"]) if seen is False and not F.SV.is_miracast(d) else None
            return seen, ports, why, FW.text(FW.check(), F.tr) if seen else ""
        self.timer.start()
        st.bg(work, lambda r, e: self._answer(run, r), own=True)
        self.show_now()

    def _answer(self, run, r):
        if run != self.run or not self.busy:        # another check, another TV, cancelled, or too late
            return
        st, d = self.state, self.state.device
        self.seen, self.ports, self.why, self.wall = r or (None, (), None, "")
        self._probed = True
        if self.seen and st.sv.off_lately(d["ip"]):
            self.seen = False                       # its standby answers for a while
        self.silent = self.silent + 1 if self.seen is False else 0
        if not self.seen or F.SV.is_miracast(d):
            return self.finish()
        st.mark_online(d["ip"])
        if self.ports:
            st.caps[d["ip"]] = self.ports
        # only a link the TV has allowed before: nothing comes up on its screen
        if F.SV.is_sv(d):
            if st.sv.asks_nothing():
                st.sv.link_up()
        elif not st.atv.connected and st.tv_pairing in ("idle", "failed"):
            st.atv.connect(d["ip"])                 # does nothing for a TV that isn't paired
        self.linked = time.monotonic()
        self._tick()

    def _tick(self):
        """While it runs: a remote on its way is waited for, not longer than there is time."""
        if not self.busy:
            self.timer.stop()
            return
        now = time.monotonic()
        if now - self.t0 > LIMIT_S:
            return self.finish()
        if self._probed and (now - self.linked > LINK_S or now - self.linked > POLL_MS / 1000 * 0.9
                             and self.state.remote_link() != "run"):
            self.finish()

    def finish(self):
        self.busy = False
        self.timer.stop()
        self.show_now()

    def _changed(self):
        if not self.isVisible():
            return
        if self.turn != self.state.turn:            # another TV: about that one, from the start
            return self.start()
        if not self.busy:
            known = self.state.tv_status(self.state.device)
            if self.seen is not None and known is not None and known != self.seen:
                return self.start()
            self.show_now()

    # -- what it shows
    def show_now(self):
        st, d = self.state, self.state.device
        self.name.setText(F.TA.clean_name(d.get("name") or "") if d else "")
        self.name.setVisible(bool(d))
        if self.busy:
            now = {"rows": [("ТВ в сети", "run", "Проверяю…")], "step": ("", "Отменить", "stop")}
        else:
            now = look(F, st, self.seen, self.ports, self.why, self.silent, self.wall)
        self._act = now["step"][2]
        key = repr(now)
        self.copy.setVisible(not self.busy and bool(d))
        if key == self._key:
            return
        self._key = key
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        for i, (title, mark, words) in enumerate(now["rows"]):
            m = F.label({"ok": "✓", "need": "!", "fail": "✕", "run": "…"}.get(mark, "–"), 13,
                        F._step_color(mark), QFont.Weight.Bold)
            m.setFixedWidth(16)
            m.setAccessibleName(F.tr(F._STEP_WORD.get(mark, "Неизвестно")))
            a = F.label(title, 12.5, F.T.fg_a(0.7))
            text = ", ".join(F.tr(w) for w in words) if isinstance(words, list) else F.tr(words)
            b = F.label("", 12.5, wrap=True)
            F.set_verbatim(b, F.typo_ru(text))
            for c, w in enumerate((m, a, b)):
                self.grid.addWidget(w, i, c, Qt.AlignmentFlag.AlignTop)
        text, button, _ = now["step"]
        self.say.setText(F.typo_ru(F.tr(text)))
        self.say.setVisible(bool(text))
        self.main.setText(F.tr(button))
        self.setAccessibleDescription(self.say.text())
        QTimer.singleShot(0, self._fit)

    def _fit(self):
        if self.isVisible():
            SMALL.open_at(F, self, 440, 200)

    # -- what it does
    def act(self):
        st, p, what = self.state, self.panel, self._act
        if what == "again":
            self.start()
        elif what == "stop":
            self.run += 1
            self.finish()
        elif what == "close":
            self.close()
        elif what in ("pick", "address"):
            p._picker_toggle(True, self, what == "pick")
            if what == "address" and p._devices is not None:
                p._devices.show_add(True)
        elif what in ("pair", "setup"):
            p.open_setup()                          # the code is typed there
            if what == "pair" and st.tv_pairing in ("idle", "failed"):
                st.start_pairing()
        elif what == "link":
            st.sv.remote.connect_to(st.device)
            self.start()
        elif what == "wall":
            FW.button(self.wall)[1]()

    def copy_report(self):
        QApplication.clipboard().setText(report(F, self.state, self.seen, self.ports, self.why))
        self.copy.setText(F.tr("Скопировано"))
        self._copied.start()

    def hideEvent(self, e):
        self.run += 1                               # nobody looks: the answer is not waited for
        self.busy = False
        self.timer.stop()
        super().hideEvent(e)


def open_for(app, panel) -> Check:
    """Open it (or bring it up) and check now."""
    global F
    F = S.F = app
    S._register_phrases()                       # the reasons are worded there
    w = getattr(panel, "_linkcheck", None)
    if w is None:
        w = panel._linkcheck = Check(panel)
    w.start()
    w.show()
    w._fit()
    w.raise_()
    w.activateWindow()
    return w
