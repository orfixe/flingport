# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The chosen TV in "Connect TV", while ADB works: what it is, its facts in cards (memory and storage
with a bar of what is taken), what can be done with it as tiles. What is used most stands first,
what is needed rarely is smaller below, and the restart stands apart, in red.

SetupWindow (fling_app) asks the TV and does the actions; here is what is asked and how it looks."""
from __future__ import annotations

import re
import unicodedata

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

import fling_tiles as TL

F = None          # the fling_app module (bind)

PHRASES = [
    ("Работает", "Up for"), ("патч %s", "patch %s"), ("ГБ", "GB"),
    ("%d д %d ч", "%d d %d h"), ("%d ч %d мин", "%d h %d min"), ("%d мин", "%d min"),
]

# (action, icon, title): State.adb_action / adb_tool; "info" is SetupWindow's own
MAIN = (("screenshot", "camera", "Снимок экрана"), ("apk", "install", "Установить APK…"),
        ("apps", "apps", "Приложения"), ("settings", "gear", "Настройки ТВ"),
        ("home", "home", "Домой"), ("force_stop", "app_x", "Закрыть приложение"),
        ("wake", "sun", "Разбудить"), ("sleep", "moon", "Усыпить"))
RARE = (("tvtweaks", "bolt", "Оптимизация…"), ("console", "terminal", "ADB-консоль…"),
        ("devopts", "code", "Для разработчиков"), ("reconnect", "refresh", "Переподключить"),
        ("disconnect", "unlink", "Отключить ADB"))
RISKY = (("reboot", "power", "Перезагрузить…"),)

# after fling_app's own questions, in the same adb call; a TV that doesn't know one leaves it empty
MORE_CMD = ("; echo patch=$(getprop ro.build.version.security_patch)"
            "; echo mem=$(grep -e MemTotal: -e MemAvailable: /proc/meminfo 2>/dev/null)"
            "; echo up=$(cut -d. -f1 /proc/uptime 2>/dev/null)")
# asked by itself, after the facts are on the screen: a slow TV takes seconds to list its packages,
# and one call that runs out of time loses all that it had answered
APPS_CMD = "echo apps=$(pm list packages 2>/dev/null | wc -l)"


def bind(mod) -> None:
    global F
    if F is not None:
        return
    F = mod
    have = {ru for ru, _ in mod.EN_PHRASES}
    mod.EN_PHRASES.extend(p for p in PHRASES if p[0] not in have)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


def more(stdout: str) -> dict:
    """The answers to MORE_CMD: {"patch", "mem_total", "mem_free" (bytes), "uptime" (s), "apps"}."""
    out = {}
    for line in (stdout or "").splitlines():
        k, _, v = line.partition("=")
        v = v.strip()
        if k == "patch" and re.fullmatch(r"\d{4}-\d\d-\d\d", v):
            out["patch"] = v
        elif k == "mem":
            for name, key in (("MemTotal", "mem_total"), ("MemAvailable", "mem_free")):
                m = re.search(name + r":\s*(\d+)", v)
                if m:
                    out[key] = int(m.group(1)) * 1024
        elif k in ("up", "apps") and v.isdigit() and int(v) > 0:
            out["uptime" if k == "up" else k] = int(v)
    return out


def count_apps(ip: str) -> int | None:
    r = F.adb_cmd(ip, ["shell", APPS_CMD], timeout=20)
    return more(r.stdout or "").get("apps")


def size_of(text) -> int | None:
    """`df -h`'s "4.3G", "812M" → bytes."""
    m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*([KMGT]?)i?B?\s*", str(text or ""), re.I)
    return round(float(m.group(1).replace(",", ".")) * 1024 ** " KMGT".index(m.group(2).upper() or " ")) if m else None


def size_text(n: int) -> str:
    import fling_tools
    if n >= 1 << 30:
        return fling_tools._num(n / (1 << 30)) + "\u00a0" + F.tr("ГБ")        # a number never parts from its unit
    return f"{round(n / (1 << 20))}\u00a0" + F.tr("МБ")


def uptime(s: int) -> str:
    d, h, m = s // 86400, s % 86400 // 3600, s % 3600 // 60
    return F.tr("%d д %d ч") % (d, h) if d else F.tr("%d ч %d мин") % (h, m) if h else F.tr("%d мин") % m


def _arabic(text: str) -> bool:
    return any(unicodedata.bidirectional(c) in ("R", "AL") for c in text)


def _room(name: str, free, total):
    if not total or free is None or free > total:
        return None
    line = F.tr("свободно {free} из {total}")
    if _arabic(line):                    # read from the right, each amount in one piece with its number first
        line = "\u200f" + line.replace("{free}", "\u2066{free}\u2069").replace("{total}", "\u2066{total}\u2069")
    return (F.tr(name), line.format(free=size_text(free), total=size_text(total)),
            1 - free / total)


def facts(i: dict, address: str) -> list:
    """(name, value, how much is taken or None): only what the TV has told."""
    out = [_room("Память", i.get("mem_free"), i.get("mem_total")),
           _room("Хранилище", size_of(i.get("free")), size_of(i.get("total")))]
    if i.get("screen"):
        out.append((F.tr("Экран"), i["screen"].replace("x", " × "), None))
    if i.get("uptime"):
        out.append((F.tr("Работает"), uptime(i["uptime"]), None))
    if i.get("apps"):
        out.append((F.tr("Приложения"), str(i["apps"]), None))
    out.append((F.tr("Адрес"), address, None))
    return [x for x in out if x]


def about(i: dict) -> str:
    """Its maker and model, Android and the date of its security patch, in a line."""
    maker, model = i.get("maker") or "", i.get("model") or ""
    patch = F.tr("патч %s")
    if _arabic(patch):                   # else its date turns round: 01-09-2026
        patch = "\u2067" + patch.replace("%s", "\u2066%s\u2069") + "\u2069"
    who = model if model.lower().startswith(maker.lower()) else f"{maker} {model}"
    return " · ".join(x for x in (who.strip(), "Android " + i["android"] if i.get("android") else "",
                                  patch % i["patch"] if i.get("patch") else "") if x)


class Card(QFrame):
    """`act(action)` is called by a tile."""

    def __init__(self, act):
        super().__init__()
        T = F.T
        self.setObjectName("tools")
        self.setStyleSheet(F.card_css("tools"))
        v = QVBoxLayout(self); v.setContentsMargins(14, 12, 14, 14); v.setSpacing(8)
        head = QHBoxLayout(); head.setSpacing(10)
        ic = QLabel(); ic.setPixmap(F.line_icon("tv", 26, T.accent).pixmap(QSize(26, 26)))
        head.addWidget(ic, 0, Qt.AlignmentFlag.AlignTop)
        who = QVBoxLayout(); who.setSpacing(1)
        self.name = F.plain(F.label("", 14, weight=QFont.Weight.DemiBold, wrap=True))
        self.what = F.plain(F.label("", 11.5, T.fg_a(0.6), wrap=True))
        self.what.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        who.addWidget(self.name); who.addWidget(self.what)
        head.addLayout(who, 1)
        self.again = F.IconBtn(F.line_icon("refresh", F.ICON_PX, T.fg_a(0.6)), "Обновить", lambda: act("info"), focus=True)
        head.addWidget(self.again, 0, Qt.AlignmentFlag.AlignTop)
        v.addLayout(head)
        self.facts = TL.Facts()
        v.addWidget(self.facts)

        def tiles(group, **kw):
            return [TL.Tile(icon, F.tr(title), lambda a=a: act(a), **kw) for a, icon, title in group]
        main, rare = tiles(MAIN), tiles(RARE, tone="quiet", row=True)
        risky = tiles(RISKY, tone="danger", row=True)
        self.cmds = main + rare + risky
        v.addWidget(TL.grid(main, 4))
        v.addWidget(TL.grid(rare, 3))
        v.addSpacing(8)
        line = QHBoxLayout(); line.addStretch(1); line.addWidget(risky[0]); line.addStretch(1)
        v.addLayout(line)
        self.hide()

    def show_tv(self, name: str, i, address: str):
        """`i`: what the TV said; None while it is asked, {} when it didn't answer."""
        F.set_verbatim(self.name, name)
        self.name.setVisible(bool(name))
        F.set_verbatim(self.what, about(i) if i else
                       F.tr("Узнаю у ТВ…" if i is None else "ТВ не ответил на запрос сведений."))
        self.again.setEnabled(i is not None)
        self.facts.show_facts(facts(i, address) if i else [])
        self.facts.setVisible(bool(i))
