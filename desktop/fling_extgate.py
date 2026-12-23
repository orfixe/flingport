# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Which browser extensions may use FlingPort.

Any extension allowed to read "all sites" reaches 127.0.0.1 too: without this it could press keys on
the TV and read what is watched. A browser names the extension in the Origin of every POST, so FlingPort
asks once about each one it doesn't know. An extension with the right to change headers can remove that
name (refused: fling_peer) or write another in its place: made-up ones bring no more than ASKS questions, but
one that knows the ID of an allowed extension is not told apart. The one that came with FlingPort
is known without asking: Chrome makes an unpacked extension's ID from its folder.

A GET carries no name (Chrome, Edge and Firefox leave the Origin out). FlingPort's extension reads
with POST; the older one, which reads with GET, is answered only until the newer one has been here.
After an update of FlingPort the browser runs the older one until it is restarted, and with "tell
FlingPort the open tab" off a GET is all it ever sends: so a GET without a name is asked about too, a
little later: with that setting on, the name comes meanwhile, and FlingPort's own needs no question.

fling.json: "ext_allowed" and "ext_denied" (IDs), "ext_named" (the newer extension has been here)."""
from __future__ import annotations

import hashlib
import os
import re

from fling_peer import BROWSERS, CHROMIUM

NAMELESS = "?"          # a browser's request without the extension's name
KEPT = 40               # IDs remembered in each list
NAMELESS_MS = 4000      # how long the name is waited for before a question without one
ASKS = 3                # questions not answered with "Allow" until the next start: names are easily made up

F = None                # the fling_app module (bind)

EN = [
    ("Разрешить расширению управлять ТВ?", "Let this extension control the TV?"),
    ("Расширение в браузере {b} подключается к FlingPort. Разрешите, только если вы сами поставили расширение FlingPort: "
     "чужое смогло бы нажимать кнопки на ТВ и видеть, что вы смотрите.",
     "An extension in {b} is connecting to FlingPort. Allow it only if you installed the FlingPort extension yourself: "
     "any other could press keys on the TV and see what you watch."),
    ("Код расширения: {id}", "Extension ID: {id}"),
    ("Разрешить", "Allow"),
    ("Не разрешать", "Don't allow"),
    ("FlingPort не знает это расширение. Разрешите его в окне FlingPort или нажмите в настройках «Спросить о расширениях заново».",
     "FlingPort doesn't know this extension. Allow it in FlingPort's window, or press “Ask about extensions again” in Settings."),
    ("Спросить о расширениях заново", "Ask about extensions again"),
]


def bind(mod) -> None:
    global F
    if F is not None:
        return
    F = mod
    have = {ru for ru, _ in mod.EN_PHRASES}
    mod.EN_PHRASES.extend(p for p in EN if p[0] not in have)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


def unpacked_id(folder: str, windows: bool) -> str:
    """The ID Chrome and Edge give an extension loaded from this folder."""
    if windows and folder[1:2] == ":":
        folder = folder[0].upper() + folder[1:]
    raw = folder.encode("utf-16-le" if windows else "utf-8", "surrogatepass")
    return "".join(chr(97 + int(c, 16)) for c in hashlib.sha256(raw).hexdigest()[:32])


def own_ids(folder: str) -> set:
    """The IDs of the extension that came with FlingPort. The ID hangs on every letter of the path as the
    browser got it: FlingPort's own path may be written in other case (a shortcut, the login entry), in
    the short form (USERNA~1) or through a link, the folder picked in the browser's window is not."""
    return {unpacked_id(f, os.name == "nt") for f in (folder, os.path.realpath(folder))}


def browser(agent: str) -> str:
    for mark, name in (("Edg/", "Edge"), ("YaBrowser/", "Yandex"), ("OPR/", "Opera"), ("Vivaldi", "Vivaldi"),
                       ("Firefox/", "Firefox"), ("Chrome/", "Chrome"), ("Safari/", "Safari")):
        if mark in (agent or ""):
            return name
    return "Browser"


class Gate:
    def __init__(self, state, on_ui, folder: str | None = None):
        self.state, self.on_ui = state, on_ui
        self.own = own_ids(folder) if folder else set()
        self.later: set[str] = set()        # closed without an answer: not again until the next start
        self.turned_down = 0
        self._box = None
        self._waits = False                 # for the name (ask_nameless)

    def _ids(self, key) -> list:
        return [x for x in self.state.conf.get(key) or () if isinstance(x, str)]

    def refusal(self, who: str = "") -> dict:
        """`answered`: no question is on the screen and none will come. The extension then shows this text, which
        names the way back, instead of sending the person to a window that isn't there."""
        over = who in self._ids("ext_denied") or who in self.later or (self._box is None and self.turned_down >= ASKS)
        return {"ok": False, "code": "not_allowed", "error": F.tr(EN[5][0]), "answered": over}

    def older(self) -> dict:
        """The same for an extension of 0.13.6, which reads with GET. Its popup says "FlingPort isn't running" at any
        refusal and shows only the error of a good answer: so it gets one with this text and nothing about the TV."""
        return {"ok": True, "app": "fling", "version": F.VERSION, "os": F.P.OS_NAME, "code": "not_allowed",
                "error": F.tr(EN[5][0]), "device": None, "devices": [], "scanning": True}

    def check(self, who: str, agent: str = "", program=lambda: "") -> bool:
        """May this extension go on? On the server's thread; the question comes up by itself.
        `program` finds out which program really asks: the User-Agent is what the extension likes to say."""
        if who == NAMELESS:
            if self.state.conf.get("ext_named"):
                return False
            if self._ids("ext_allowed"):
                return True
            if self._box is None and not self._waits and self.turned_down < ASKS and who not in self._ids("ext_denied") and who not in self.later:
                name = BROWSERS.get(program()) or browser(agent)
                self._waits = True
                self.on_ui(lambda: self.ask_nameless(name))
            return False
        if who in self.own or who in self._ids("ext_allowed"):
            if who not in self._ids("ext_allowed"):
                self.on_ui(lambda: self._keep("ext_allowed", who))
            return True
        if not re.fullmatch(r"[\w.@{}-]{1,80}", who) or who in self._ids("ext_denied") or who in self.later:
            return False
        if self._box is not None or self.turned_down >= ASKS:
            return False
        exe = program()
        if who == "null" and exe in CHROMIUM:           # these always say the name: it was taken away
            return False
        self.on_ui(lambda: self.ask(who, BROWSERS.get(exe) or browser(agent)))
        return False

    def named(self):
        """The extension that reads with POST has been here: a GET without a name isn't answered any more."""
        if not self.state.conf.get("ext_named"):
            self.on_ui(lambda: self._save(ext_named=True))

    def _save(self, **kw):
        self.state.conf.update(kw)
        F.save_conf(self.state.conf)
        self.state.changed.emit()

    def _keep(self, key, who):
        other = "ext_denied" if key == "ext_allowed" else "ext_allowed"
        self._save(**{key: ([x for x in self._ids(key) if x != who] + [who])[-KEPT:],
                      other: [x for x in self._ids(other) if x != who]})

    def forget(self):
        self.later.clear()
        self.turned_down = 0
        self._save(ext_allowed=[], ext_denied=[], ext_named=False)

    def ask_nameless(self, name: str):
        def now():
            self._waits = False
            if not self._ids("ext_allowed"):            # else it has said its name, and was let in
                self.ask(NAMELESS, name)
        if NAMELESS_MS:
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(NAMELESS_MS, now)
        else:
            now()

    def ask(self, who: str, name: str):
        """One question at a time; "Don't allow" is what Enter and Esc press."""
        if self._box is not None or self.turned_down >= ASKS or who in self.later or who in self._ids("ext_allowed") + self._ids("ext_denied"):
            return
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QMessageBox
        box = self._box = QMessageBox()
        box.setWindowTitle("FlingPort")
        box.setWindowIcon(F.tray_icon())
        box.setIcon(QMessageBox.Icon.Question)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(F.tr(EN[0][0]))
        box.setInformativeText(F.tr(EN[1][0]).replace("{b}", name) +
                               ("" if who == NAMELESS else "\n\n" + F.tr(EN[2][0]).replace("{id}", who)))
        yes = box.addButton(F.tr("Разрешить"), QMessageBox.ButtonRole.AcceptRole)
        no = box.addButton(F.tr("Не разрешать"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(no); box.setEscapeButton(no)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        box.pressed_no = False
        no.pressed.connect(lambda: setattr(box, "pressed_no", True))      # closed by its cross: no answer

        def done(_):
            self._box = None
            if box.clickedButton() is yes:
                self._keep("ext_allowed", who)
                return
            self.turned_down += 1
            if box.pressed_no:
                self._keep("ext_denied", who)
            else:
                self.later.add(who)
        box.finished.connect(done)
        box.show()
