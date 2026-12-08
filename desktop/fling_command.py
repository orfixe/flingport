# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The panel's command line: what was typed → fling_phrases → fling_actions, and one line that says what
was done, with Undo where there is one. What the rules don't surely understand goes to the model the person
set up (fling_ai), or does nothing and says so.

Commander holds what goes on (one per app); CommandBar shows it in the panel. A question that needs a yes
is in the panel while it is open, otherwise in a small window that doesn't take the keyboard."""
from __future__ import annotations

import re
import threading
import time

from PyQt6.QtCore import QEvent, QObject, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QHBoxLayout, QMenu, QPushButton, QSizePolicy, QVBoxLayout, QWidget

import fling_actions as AC
import fling_ai as AI
import fling_ai_ui as AIU
import fling_phrases as PH

F = None                         # the fling_app module (bind)

NOT_UNDERSTOOD = "Не понял команду, поэтому ничего не сделано."
NO_AI = "Не понял команду, поэтому ничего не сделано. Сложные команды понимает ИИ, но он не настроен."
OFF_HEARD = "Услышал только «выключи». Выключить ТВ?"
READ_TIME = 0.7                  # s: a yes sooner after the question came was a click meant for something else
WORKING, THINKING = "Выполняю…", "Думаю…"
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
        self.heard = ""                          # the command was spoken: what was understood
        self.note = ""                           # what the model used
        self.fix: tuple | None = None            # (button, page to open; "" is Settings → Commands and AI)
        self.undo_steps: list = []
        self.questions: list = []                # (command, question, reply)
        self._asked, self._asked_at = None, 0.0  # the question on the screen, since when
        self._window = None
        self.voice = F.VO.Voice(self)
        state.changed.connect(self._other_tv)

    # --- a command
    def submit(self, text: str, heard: bool = False) -> None:
        text = " ".join((text or "").split())
        if not text or self.busy:
            return
        if self.voice.state in ("listen", "hear"):
            self.voice.cancel()
        self.voice.hush = time.monotonic() + F.VO.HUSH           # a download goes on
        self.heard = text if heard else ""
        steps = PH.parse(text, names(self.runner.link) if self.s.device else PH.Names(tvs=[n for n, _ in self.runner.link.tv_names()]))
        if steps is None:
            if AIU.settings_of(self.s).ready:
                return self._think(text)
            return self._say("hint", F.tr(NO_AI), fix=("Настроить ИИ…", ""))
        cmd = self.runner.command("person", text)
        if heard and steps == [("tv_power", {"on": False})] and not any(w in text.casefold() for w in ("тв", "тел", "tv", "t.v", "t. v", "tel")):
            # "выключи" alone can be what was left of "выключи звук"
            self._say("", "")
            return self._ask(self.voice, F.tr(OFF_HEARD), lambda yes: yes and not self.busy and self.run(cmd, steps))
        self.run(cmd, steps)

    # --- the model: it thinks on a thread of its own, every action runs here
    def _think(self, text: str) -> None:
        cmd = self.cmd = self.runner.command("model", text)
        self.busy, self.undo_steps = True, []
        ai, here = AIU.settings_of(self.s), self.s.bridge.call.emit
        self._say("work", F.tr(THINKING))

        def act(name, args):
            done, out = threading.Event(), []

            def got(res):
                out.append(res)
                if cmd is self.cmd and not cmd.cancelled:
                    self._say("work", F.tr(THINKING))
                done.set()

            def start():
                if cmd is self.cmd and not cmd.cancelled:
                    self._say("work", F.tr(WORKING))
                self.runner.run(cmd, name, args, got)
            here(start)
            done.wait(AC.ASK_TIME + 90)
            return out[0] if out else AC.Result("error", "no answer")

        def work():
            try:
                a = AI.Brain(ai).run(text, act, lambda: cmd.cancelled)
                got = (a.text, a.usage, None)
            except AI.AiError as e:
                got = ("", e.usage, e.code)
            except Exception as e:
                print("ai:", type(e).__name__, flush=True)
                got = ("", None, "odd")
            here(lambda: self._thought(cmd, *got))
        threading.Thread(target=work, name="ai", daemon=True).start()

    def _thought(self, cmd, words, usage, code) -> None:
        ai = AIU.settings_of(self.s)
        ai.count(usage)                          # also what a cancelled command used
        if cmd is not self.cmd or cmd.cancelled:
            return
        self.busy = False
        out = [(AC.ACTIONS[n].risk, r) for n, _, r in cmd.log if n in AC.ACTIONS]
        did = [r for risk, r in out if risk != "read" and r.status not in ("error", "declined")]
        self.undo_steps = undo_of(did)
        if self.s.last_error and any(F.tr(self.s.last_error) == r.text for _, r in out):
            self.s._set(last_error=None)
        # what failed and wasn't done by a later try
        acts = [(n, r) for n, _, r in cmd.log if n not in AC.ACTIONS or AC.ACTIONS[n].risk != "read"]
        bad = [r for i, (n, r) in enumerate(acts) if not r.ok and not any(m == n and x.ok for m, x in acts[i + 1:])]
        # what was done and what wasn't is said by the actions themselves; the model's words only where they say more
        told = " ".join(dict.fromkeys(r.text for r in did + bad if r.text))
        if code or not bad and (not did or len(did) < len(out)):
            told = " ".join(x for x in (told, F.tr(AIU.ERRORS[code]) if code else words) if x)
        note = ""
        if usage and usage.requests:
            note = F.tr("ИИ: токенов — %s") % AIU.count(usage.tokens)
            usd = usage.cost(ai.data.get("price"))
            note += F.tr(", примерно %s") % AIU.money(usd) if usd else ""
        place = ai.data.get("place", "")
        fix = None
        if code and code not in ("cancelled", "refused", "cut_off", "too_long", "busy", "down", "slow"):
            fix = AIU.fix_of(code, place) if code in ("money", "limit") else None
            fix = fix or ("Настройки ИИ…", "")
        failed = not did and any(r.status == "error" for r in bad)
        self._say("error" if code or failed else "ok", told or F.tr(NOT_UNDERSTOOD), note, fix)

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
            self.heard = ""
            self.run(self.runner.command("person"), self.undo_steps)

    def cancel(self) -> None:
        if self.voice.active and not self.busy:
            return self.voice.cancel()
        if self.busy and self.cmd:
            self.cmd.cancel()
            if self.cmd.origin == "model":       # its answer may take a while to come: nobody waits for it
                self.busy = False
                self.undo_steps = undo_of([r for n, _, r in self.cmd.log if n in AC.ACTIONS and AC.ACTIONS[n].risk != "read"])
                self._say("ok", " ".join([r.text for _, _, r in self.cmd.log if r.ok and r.data is None] + [F.tr("Отменено.")]))

    def clear(self) -> None:
        """The line goes; a command under way stays."""
        if not self.busy and not self.voice.active:
            self.undo_steps, self.heard = [], ""
            self._say("", "")

    def told(self, text: str, res: AC.Result) -> None:
        """What another program did (fling_mcp): said here too, unless the person's own command is under way."""
        if not self.busy and not self.voice.active:
            self.undo_steps, self.heard = [], ""
            self._say("ok" if res.ok else "error", text)

    def _say(self, kind, text, note="", fix=None) -> None:
        self.kind, self.text, self.note, self.fix = kind, text, note, fix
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
        if self.questions and not (yes and time.monotonic() - self._asked_at < READ_TIME):
            _, _, reply = self.questions.pop(0)
            self.show_question()
            reply(yes)

    def show_question(self) -> None:
        """In the panel while it shows its command line, else in a window of its own."""
        now = self.questions[0] if self.questions else None
        if now is not self._asked:
            self._asked, self._asked_at = now, time.monotonic()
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


def breakable(text: str) -> str:
    """A long link wraps instead of going on past the edge, where its site couldn't be read."""
    return re.sub(r"\S{24}(?=\S)", lambda m: m[0] + "\u200b", F.typo_ru(text))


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
        F.set_verbatim(self.q, breakable(self.com.question))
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
        self.b_mic = _button("", lambda: None)
        self.b_mic.setFixedSize(34, 26)
        self.b_mic.setToolTip("Сказать команду: нажмите и говорите")
        self.b_mic.setAccessibleName(F.tr("Сказать команду: нажмите и говорите"))
        self.b_mic.pressed.connect(self.com.voice.press)
        self.b_mic.released.connect(self.com.voice.release)
        row.addWidget(self.b_mic)
        v.addLayout(row)
        self.line = _text_label(11, T.fg_a(0.7))
        v.addWidget(self.line)
        self.note = _text_label(10, T.fg_a(0.5))
        v.addWidget(self.note)
        self.keys = QWidget()
        kl = self.keys_l = QHBoxLayout(self.keys); kl.setContentsMargins(0, 0, 0, 0); kl.setSpacing(6)
        kl.addStretch(1)
        self.b_yes, self.b_no = _yes_no(self.com, True), _yes_no(self.com, False)
        self.b_cancel = _button("Отменить", self.com.cancel)
        self.b_undo = _button("Вернуть как было", self.com.undo)
        self.b_examples = _button("Примеры", self._examples)
        self.b_fix = _button("", self._fix)
        for b in (self.b_examples, self.b_fix, self.b_undo, self.b_cancel, self.b_no, self.b_yes):
            kl.addWidget(b)
        v.addWidget(self.keys)
        self._gone = QTimer(self, singleShot=True, interval=20000)         # what was done is no news any more
        self._gone.timeout.connect(self.com.clear)
        self.com.changed.connect(self.sync)
        self.sync()

    # --- the field
    def open(self, text: str = "") -> None:
        heard = not text and not self.edit.text() and self.com.heard
        text = text or heard                     # heard wrong: it is there to correct
        self.open_btn.hide()
        self.edit.show()
        if text:
            self.edit.setText(text)
        if heard:
            self.edit.selectAll()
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

    def _fix(self) -> None:
        if self.com.fix and self.com.fix[1]:
            AIU.AiPage._open(self.com.fix[1])
        elif self.com.fix:
            F.open_settings(self.panel, "ai")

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
        said = f"«{com.heard}»" if F.LANG != "en" else f"“{com.heard}”"
        F.set_verbatim(self.line, breakable(q) if q else F.typo_ru((said + "\n" if com.heard and com.text else "") + com.text))
        on = com.voice.state == "listen"
        self.b_mic.setIcon(F.glyph("mic", 14, T.red if on else T.on_tonal))
        self.line.setStyleSheet(f"color:{F.Theme.css(T.red if com.kind == 'error' and not q else T.fg_a(0.8))};background:transparent")
        self.line.setVisible(bool(q or com.text))
        self.b_yes.setVisible(bool(q)); self.b_no.setVisible(bool(q))
        self.b_cancel.setVisible((com.busy or com.voice.active) and not q)
        self.b_undo.setVisible(bool(com.undo_steps) and not com.busy and com.voice.state not in ("listen", "hear") and not q)
        self.b_examples.setVisible(com.kind == "hint" and not q)
        self.b_fix.setText(com.fix[0] if com.fix else "")
        self.b_fix.setVisible(bool(com.fix) and not q)
        F.set_verbatim(self.note, com.note)
        self.note.setVisible(bool(com.note) and not q)
        self.keys.setVisible(any(not b.isHidden() for b in (self.b_yes, self.b_cancel, self.b_undo, self.b_examples, self.b_fix)))
        self._gone.stop()
        if com.text and not com.busy and not com.voice.active and not q:
            self._gone.start()

    def event(self, e):
        if e.type() == QEvent.Type.Hide:
            self.com.voice.panel_hidden()
            if self.is_open:                     # an open field would take the keyboard when the panel comes back
                self.edit.hide()                 # what was typed stays in it
                self.open_btn.show()
        if e.type() in (QEvent.Type.Show, QEvent.Type.Hide) and self.com.questions:
            QTimer.singleShot(0, self.com.show_question)         # the question follows: here or in its window
        return super().event(e)


EN = [
    (NOT_UNDERSTOOD, "I didn't understand this command, so nothing was done."), (WORKING, "Working on it…"),
    (NO_AI, "I didn't understand this command, so nothing was done. An AI understands complex commands, but it isn't set up."),
    (OFF_HEARD, "I only heard “turn off”. Turn off the TV?"), (THINKING, "Thinking…"), ("Настроить ИИ…", "Set up the AI…"), ("Настройки ИИ…", "AI settings…"),
    ("ИИ: токенов — %s", "AI: tokens — %s"),
    ("Напишите команду: «тише», «включи ютуб»…", "Type a command: “quieter”, “open youtube”…"),
    ("Команда, затем Enter", "A command, then Enter"),
    ("Flingport: нужно ваше согласие", "Flingport needs your yes"), ("Примеры", "Examples"),
]
