# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The panel's command line: what was typed → fling_phrases → fling_actions, and one line that says what
was done, with Undo where there is one. Nothing is sent to the TV that the rules don't surely understand.

Commander holds what goes on (one per app); CommandBar shows it in the panel. A question that needs a yes
is in the panel while it is open, otherwise in a small window that doesn't take the keyboard."""
from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QHBoxLayout, QMenu, QPushButton, QSizePolicy, QVBoxLayout, QWidget

import fling_actions as AC
import fling_phrases as PH

F = None                         # the fling_app module (bind)

NOT_UNDERSTOOD = "Не понял команду, поэтому ничего не сделано."
WORKING = "Выполняю…"
# what the examples menu offers: every one of them is understood without a model (tests/test_command.py)
EXAMPLES = {"ru": ("тише", "громкость 20", "пауза", "перемотай вперёд на 2 минуты", "включи ютуб", "выключи через 30 минут",
                   "что играет?", "вниз 3 раза и ок"),
            "en": ("quieter", "volume 20", "pause", "skip ahead 2 minutes", "open youtube", "turn off in 30 minutes",
                   "what's playing?", "down 3 times and ok")}


def bind(mod) -> None:
    """Called once by fling_app."""
    global F
    F = mod
    mod.EN_PHRASES.extend(EN)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


def names(link: AC.TvLink) -> PH.Names:
    """What the names in a command can mean now."""
    return PH.Names(apps=[a["name"] for a in link.apps()], scenes=[x["name"] for x in link.rx.scenes()],
                    tvs=[n for n, _ in link.tv_names()])


class Commander(QObject):
    changed = pyqtSignal()

    def __init__(self, state):
        super().__init__()
        self.s = state
        self.runner = AC.runner(F, state)
        self.runner.ask = self._ask
        self.cmd: AC.Command | None = None       # under way, or the last one (for its Undo)
        self.busy = False
        self.text, self.kind = "", ""            # the line under the field; kind: work · ok · error · hint
        self.undo_steps: list = []
        self.questions: list = []                # (command, question, reply)
        self._window = None
        state.changed.connect(self._other_tv)

    # --- a command
    def submit(self, text: str) -> None:
        text = " ".join((text or "").split())
        if not text or self.busy:
            return
        steps = PH.parse(text, names(self.runner.link) if self.s.device else PH.Names(tvs=[n for n, _ in self.runner.link.tv_names()]))
        if steps is None:
            return self._say("hint", F.tr(NOT_UNDERSTOOD))
        self.run(self.runner.command("person", text), steps)

    def run(self, cmd: AC.Command, steps: list) -> None:
        self.cmd, self.busy, self.undo_steps = cmd, True, []
        self._say("work", F.tr(WORKING))
        self.runner.run_all(cmd, steps, lambda out: self._ended(cmd, out))

    def _ended(self, cmd, out) -> None:
        if cmd is not self.cmd:
            return
        self.busy = False
        self.undo_steps = undo_of(out)
        bad = not out[-1].ok
        if bad and self.s.last_error and F.tr(self.s.last_error) == out[-1].text:
            self.s._set(last_error=None)         # said here: not a second time under the remote
        self._say("error" if bad else "ok", " ".join(r.text for r in out if r.text))

    def undo(self) -> None:
        if self.undo_steps and not self.busy:
            self.run(self.runner.command("person"), self.undo_steps)

    def cancel(self) -> None:
        if self.busy and self.cmd:
            self.cmd.cancel()

    def clear(self) -> None:
        """The line goes; a command under way stays."""
        if not self.busy:
            self.undo_steps = []
            self._say("", "")

    def _say(self, kind, text) -> None:
        self.kind, self.text = kind, text
        self.changed.emit()

    def _other_tv(self) -> None:
        if self.undo_steps and self.cmd and self.cmd.ip != self.s.ip:      # it would undo it on this TV
            self.undo_steps = []
            self.changed.emit()

    # --- questions (fling_actions.Runner.ask)
    def _ask(self, cmd, question, reply) -> None:
        if question is None:
            self.questions = [q for q in self.questions if q[0] is not cmd]
        else:
            self.questions.append((cmd, question, reply))
        self.show_question()

    @property
    def question(self) -> str | None:
        return self.questions[0][1] if self.questions else None

    def answer(self, yes: bool) -> None:
        if self.questions:
            _, _, reply = self.questions.pop(0)
            self.show_question()
            reply(yes)

    def show_question(self) -> None:
        """In the panel while it shows its command line, else in a window of its own."""
        bar = getattr(self, "bar", None)
        alone = self.question is not None and not (bar is not None and bar.isVisible())
        if alone and self._window is None:
            self._window = AskWindow(self)
        if self._window is not None:
            self._window.sync(alone)
        self.changed.emit()


def undo_of(out: list) -> list:
    """The steps that put everything back, last first; [] when something can't be."""
    did = [r for r in out if r.status in ("done", "sent") and r.data is None]
    return [r.undo for r in reversed(did)] if did and all(r.undo for r in did) else []


def commander(state) -> Commander:
    if getattr(state, "commander", None) is None:
        state.commander = Commander(state)
    return state.commander


# ---------------------------------------------------------------- on the screen

def _text_label(px, color):
    lbl = F.plain(F.label("", px, color, wrap=True))
    lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
    return lbl


def _yes_no(com, yes: bool):
    # not through tr(): it replaces parts of words, and "Да" is in "Данные"
    return _button({True: ("Да", "Yes"), False: ("Нет", "No")}[yes][F.LANG == "en"], lambda: com.answer(yes))


def _button(text, on):
    b = F.small_button(text, lambda *_: on())
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)             # Space and Enter belong to the field and to the TV
    return b


class AskWindow(QWidget):
    """A question while the panel is closed (an MCP program, a panel closed meanwhile). It never takes the
    keyboard: an Enter meant for another program must not be a yes."""

    def __init__(self, com: Commander):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setObjectName("askwin")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        c = F.Theme.css
        self.setStyleSheet(f"QWidget#askwin{{background:{c(F.T.surface1)};border:1px solid {c(F.T.outline)}}}")
        self.com = com
        v = QVBoxLayout(self); v.setContentsMargins(16, 12, 16, 12); v.setSpacing(8)
        v.addWidget(F.label("Flingport: нужно ваше согласие", 12.5, weight=F.QFont.Weight.DemiBold))
        self.q = _text_label(12, F.T.fg)
        v.addWidget(self.q)
        row = QHBoxLayout(); row.setSpacing(6); row.addStretch(1)
        self.no, self.yes = _yes_no(com, False), _yes_no(com, True)
        row.addWidget(self.no); row.addWidget(self.yes)
        v.addLayout(row)
        self.setFixedWidth(340)

    def sync(self, on: bool) -> None:
        if not on:
            return self.hide()
        F.set_verbatim(self.q, self.com.question)
        self.setFixedHeight(self.layout().totalHeightForWidth(340))
        scr = QGuiApplication.primaryScreen()
        a = scr.availableGeometry() if scr else QRect(0, 0, 800, 600)
        self.move(a.right() - self.width() - 16, a.bottom() - self.height() - 16)
        self.show()


class CommandBar(QWidget):
    """One row in the panel. It looks like a field and becomes one on a click: a field that is always there
    would take the keyboard from the TV (Panel._update_keyhook)."""

    def __init__(self, panel, state):
        super().__init__()
        self.panel = panel
        self.com = commander(state)
        self.com.bar = self
        v = QVBoxLayout(self); v.setContentsMargins(12, 4, 12, 6); v.setSpacing(5)
        row = self.row = QHBoxLayout(); row.setSpacing(5)
        c, T = F.Theme.css, F.T
        self.open_btn = QPushButton("Напишите команду: «тише», «включи ютуб»…")
        self.open_btn.setFont(F.font(12))
        self.open_btn.setFixedHeight(26)
        self.open_btn.setCursor(Qt.CursorShape.IBeamCursor)
        self.open_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.open_btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.open_btn.setStyleSheet(
            f"QPushButton{{border:1px solid {c(T.outline)};border-radius:6px;padding:0 8px;text-align:left;"
            f"background:{c(T.surface1)};color:{c(T.fg_a(0.55))}}}QPushButton:hover{{border-color:{c(T.accent)}}}")
        self.open_btn.clicked.connect(lambda: self.open())
        self.edit = F.field("Команда, затем Enter")
        self.edit.setMaxLength(600)
        self.edit.returnPressed.connect(self._enter)
        self.edit.hide()
        row.addWidget(self.open_btn, 1); row.addWidget(self.edit, 1)
        v.addLayout(row)
        self.line = _text_label(11, T.fg_a(0.7))
        v.addWidget(self.line)
        self.keys = QWidget()
        kl = self.keys_l = QHBoxLayout(self.keys); kl.setContentsMargins(0, 0, 0, 0); kl.setSpacing(6)
        kl.addStretch(1)
        self.b_yes, self.b_no = _yes_no(self.com, True), _yes_no(self.com, False)
        self.b_cancel = _button("Отменить", self.com.cancel)
        self.b_undo = _button("Вернуть как было", self.com.undo)
        self.b_examples = _button("Примеры", self._examples)
        for b in (self.b_examples, self.b_undo, self.b_cancel, self.b_no, self.b_yes):
            kl.addWidget(b)
        v.addWidget(self.keys)
        self._gone = QTimer(self, singleShot=True, interval=20000)         # what was done is no news any more
        self._gone.timeout.connect(self.com.clear)
        self.com.changed.connect(self.sync)
        self.sync()

    # --- the field
    def open(self, text: str = "") -> None:
        self.open_btn.hide()
        self.edit.show()
        if text:
            self.edit.setText(text)
        self.edit.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.panel._ungrab_keys()
        self.panel._update_keyhook()

    def close_field(self) -> None:
        self.edit.clear()
        self.edit.clearFocus()
        self.edit.hide()
        self.open_btn.show()
        self.panel.setFocus(Qt.FocusReason.OtherFocusReason)
        self.panel._grab_keys()
        self.panel._update_keyhook()

    @property
    def is_open(self) -> bool:
        return not self.edit.isHidden()

    def _enter(self) -> None:
        if self.com.busy:
            return
        self.com.submit(self.edit.text())
        if self.com.kind == "hint":
            self.edit.selectAll()                # say it another way
        else:
            self.edit.clear()

    def _examples(self) -> None:
        m = QMenu(self)
        for t in EXAMPLES["en" if F.LANG == "en" else "ru"]:
            m.addAction(t).triggered.connect(lambda _=False, t=t: self.open(t))
        m.exec(self.b_examples.mapToGlobal(self.b_examples.rect().bottomLeft()))
        m.deleteLater()

    # --- what goes on → the widgets
    def sync(self) -> None:
        com, T = self.com, F.T
        q = com.question
        F.set_verbatim(self.line, F.typo_ru(q or com.text))
        self.line.setStyleSheet(f"color:{F.Theme.css(T.red if com.kind == 'error' and not q else T.fg_a(0.8))};background:transparent")
        self.line.setVisible(bool(q or com.text))
        self.b_yes.setVisible(bool(q)); self.b_no.setVisible(bool(q))
        self.b_cancel.setVisible(com.busy and not q)
        self.b_undo.setVisible(bool(com.undo_steps) and not com.busy and not q)
        self.b_examples.setVisible(com.kind == "hint" and not q)
        self.keys.setVisible(any(not b.isHidden() for b in (self.b_yes, self.b_cancel, self.b_undo, self.b_examples)))
        self._gone.stop()
        if com.text and not com.busy and not q:
            self._gone.start()

    def event(self, e):
        if e.type() in (QEvent.Type.Show, QEvent.Type.Hide) and self.com.questions:
            QTimer.singleShot(0, self.com.show_question)         # the question follows: here or in its window
        return super().event(e)


EN = [
    (NOT_UNDERSTOOD, "I didn't understand this command, so nothing was done."), (WORKING, "Working on it…"),
    ("Напишите команду: «тише», «включи ютуб»…", "Type a command: “quieter”, “open youtube”…"),
    ("Команда, затем Enter", "A command, then Enter"),
    ("Flingport: нужно ваше согласие", "Flingport needs your yes"), ("Примеры", "Examples"),
]
