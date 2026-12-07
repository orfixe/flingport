# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Settings → Keys: which TVs Flingport is let into, forget one, export, import (fling_keys has the keys)."""
from __future__ import annotations

import os

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout, QWidget)

import fling_keyfile as KF
import fling_keys as KV
import fling_platform as P

KIND_NAMES = {"atv": "пульт Android TV", "samsung": "разрешение Samsung", "lg": "разрешение LG"}

ERRORS = {
    "locked": "Windows не отдаёт ключи ТВ: их зашифровал другой пользователь или другая установка Windows. "
              "Файл с ключами не тронут." if P.IS_WIN else
              "Файл с ключами ТВ не читается: проверьте права на него. Он не тронут.",
    "damaged": "Файл с ключами ТВ повреждён. Он не тронут.",
    "newer": "Ключи ТВ сохранила более новая версия Flingport. Обновите Flingport — файл не тронут.",
}
FILE_ERRORS = {
    "auth": "Пароль не подходит, или файл изменён.",
    "format": "Это не файл ключей Flingport, или он повреждён.",
    "version": "Файл сделан более новой версией Flingport. Обновите Flingport.",
    "size": "Файл слишком большой для файла ключей.",
    "short": "Нужно не меньше 8 символов.",
}

PHRASES = [
    ("Ключи ТВ не открываются — исправить…", "TV keys can't be opened — fix…"),
    ("Ключи ТВ не открываются: сначала откройте «Настройки → Ключи».",
     "TV keys can't be opened: go to “Settings → Keys” first."),
    ("Ключи ТВ не открываются", "TV keys can't be opened"),
    ("Windows не отдаёт ключи ТВ: их зашифровал другой пользователь или другая установка Windows. "
     "Файл с ключами не тронут.",
     "Windows doesn't give out the TV keys: another user or another Windows installation encrypted them. "
     "The key file is untouched."),
    ("Файл с ключами ТВ не читается: проверьте права на него. Он не тронут.",
     "The file with the TV keys can't be read: check its permissions. It is untouched."),
    ("Файл с ключами ТВ повреждён. Он не тронут.", "The file with the TV keys is damaged. It is untouched."),
    ("Ключи ТВ сохранила более новая версия Flingport. Обновите Flingport — файл не тронут.",
     "A newer version of Flingport saved the TV keys. Update Flingport; the file is untouched."),
    ("Пароль не подходит, или файл изменён.", "The passphrase doesn't fit, or the file was changed."),
    ("Это не файл ключей Flingport, или он повреждён.", "This isn't a Flingport key file, or it is damaged."),
    ("Файл сделан более новой версией Flingport. Обновите Flingport.",
     "A newer version of Flingport made this file. Update Flingport."),
    ("Файл слишком большой для файла ключей.", "The file is too big for a key file."),
    ("Нужно не меньше 8 символов.", "At least 8 characters are needed."),
    ("Пароли не совпадают.", "The passphrases differ."),
    ("пульт Android TV", "Android TV remote"), ("разрешение Samsung", "Samsung permission"),
    ("разрешение LG", "LG permission"), ("ТВ больше не принимает этот ключ", "the TV no longer accepts this key"),
    ("Телевизоры", "TVs"),
    ("Flingport узнаёт эти телевизоры и по новому адресу, повторно связывать их не нужно.",
     "Flingport knows these TVs under a new address too; they don't need pairing again."),
    ("Пока пусто: ключ появится, когда вы свяжете Flingport с телевизором.",
     "Nothing yet: a key appears when you pair Flingport with a TV."),
    ("Забыть…", "Forget…"), ("Телевизор без имени", "Unnamed TV"),
    ("Забыть этот телевизор?", "Forget this TV?"),
    ("Чтобы снова управлять им, нужно будет связать Flingport с ТВ заново.",
     "To control it again, Flingport has to be paired with the TV anew."),
    ("Ключи ADB", "ADB keys"), ("Сохранено ключей: ", "Keys kept: "),
    ("Flingport держит свои копии и запускает свой сервер adb, не трогая общий. Ключ ~/.android/adbkey, общий "
     "для всех программ с adb, остаётся на месте.",
     "Flingport keeps its own copies and runs its own adb server without touching the shared one. "
     "~/.android/adbkey, the key all programs with adb share, stays where it is."),
    ("Эта версия adb слишком старая для своего сервера Flingport: работает общий, и ключи из файла он не видит. "
     "Обновите adb в «Инструментах».",
     "This adb is too old for a server of Flingport's own: the shared one works, and it doesn't see keys "
     "from a file. Update adb in “Tools”."),
    ("Инструменты…", "Tools…"), ("Забыть копии…", "Forget the copies…"),
    ("Забыть ключи ADB, которые хранит Flingport?", "Forget the ADB keys Flingport keeps?"),
    ("Телевизоры, которые разрешили только их, снова спросят «Разрешить отладку?». Общий ключ этого компьютера "
     "остаётся. Чтобы его отозвать, на ТВ: Для разработчиков → «Отозвать доступ для отладки».",
     "TVs that allowed only those ask “Allow debugging?” again. This computer's shared key stays. To revoke "
     "it, on the TV: Developer options → “Revoke debugging authorisations”."),
    ("Перенос на другой компьютер или телефон", "Moving to another computer or phone"),
    ("Файл под паролем: ключи телевизоров и ADB. Кто знает пароль, тот войдёт на ваши телевизоры и на все "
     "устройства, где разрешена отладка с этого компьютера.",
     "A file under a passphrase: the TVs' keys and the ADB keys. Whoever knows the passphrase gets into your TVs "
     "and every device that allowed debugging from this computer."),
    ("Экспорт…", "Export…"), ("Импорт…", "Import…"), ("Попробовать снова", "Try again"),
    ("Начать заново…", "Start over…"),
    ("Начать с пустого списка ключей?", "Start with an empty key list?"),
    ("Старый файл останется рядом под другим именем. Телевизоры нужно будет связать заново или взять ключи "
     "из файла экспорта.",
     "The old file stays beside it under another name. The TVs have to be paired anew, or the keys taken from "
     "an exported file."),
    ("Пароль для файла", "Passphrase for the file"), ("Пароль файла", "The file's passphrase"),
    ("Пароль, не меньше 8 символов", "Passphrase, at least 8 characters"), ("Ещё раз", "Once more"),
    ("Восстановить забытый пароль нельзя.", "A forgotten passphrase can't be recovered."),
    ("Дальше", "Next"), ("Ключи Flingport", "Flingport keys"),
    ("Ключи сохранены в файл.", "The keys are saved to the file."),
    ("Не удалось сохранить: ", "Couldn't save: "), ("Не удалось прочитать файл: ", "Couldn't read the file: "),
    ("Добавлено ключей: ", "Keys added: "), ("Все ключи из файла уже есть.", "All keys from the file are here already."),
    ("Для этих телевизоров в файле другой ключ:", "The file has a different key for these TVs:"),
    ("Оставить мои", "Keep mine"), ("Заменить", "Replace"),
    ("Если телевизор сейчас работает с Flingport, оставьте свои.",
     "If a TV works with Flingport now, keep yours."),
    ("Ключи", "Keys"),
]


def _restart_sessions(F, state, adb: bool = False) -> None:
    """The keys changed: every session starts again with the ones there are now."""
    state.atv.close(timeout=1.5)
    state.atv._auth_fail.clear()
    state.tv_volume = None
    state.tv_pairing = "idle"                         # the panel offers "Pair with TV" again
    state.tva.remote.close()
    state.sv.reconnect()                              # saves the settings, too
    if not F.SV.is_sv(state.device):
        state.atv.connect(state.ip)
    if adb:
        state.fastkeys_stop()

        def work():
            if KV.adb_env(F._ADB):                    # our own server only: it reads the keys when it starts
                P.run([F._ADB, "kill-server"], capture_output=True, timeout=8)
            F._ADB_HOST.clear()                       # forget "unauthorized" & co: ask the TV afresh
        state.bg(work, lambda r, e: state.refresh(with_tab=False))
    state.changed.emit()


class PassDialog(QDialog):
    """The passphrase of a file: typed twice for a new one, once for an existing one."""

    def __init__(self, F, S, parent, new: bool, error: str = ""):
        super().__init__(parent)
        self.setWindowTitle(F.tr("Ключи Flingport"))
        self.new = new
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)
        v.addWidget(F.label("Пароль для файла" if new else "Пароль файла", 13, weight=QFont.Weight.DemiBold))
        self.fields = []
        for hint in ("Пароль, не меньше 8 символов", "Ещё раз") if new else ("Пароль файла",):
            e = QLineEdit()
            e.setEchoMode(QLineEdit.EchoMode.Password)
            e.setPlaceholderText(F.tr(hint))
            e.setStyleSheet(F.field_css())
            e.setMinimumSize(320, 30)
            v.addWidget(e)
            self.fields.append(e)
        if new:
            v.addWidget(S.note("Восстановить забытый пароль нельзя."))
        self.err = F.label(error, 11, F.T.red, wrap=True)
        self.err.setVisible(bool(error))
        v.addWidget(self.err)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(S.button("Отменить", self.reject))
        ok = S.button("Дальше", self._check, primary=True)
        ok.setDefault(True)
        row.addWidget(ok)
        v.addLayout(row)

    def _check(self):
        texts = [e.text() for e in self.fields]
        bad = ""
        if self.new and len(texts[0]) < KF.MIN_PASS:
            bad = FILE_ERRORS["short"]
        elif self.new and texts[0] != texts[1]:
            bad = "Пароли не совпадают."
        elif not texts[0]:
            return
        if bad:
            self.err.setText(bad)
            self.err.show()
            return
        self.accept()

    @property
    def passphrase(self) -> str:
        return self.fields[0].text()


class KeysPage:
    def __init__(self, win):
        import fling_settings as S
        self.win, self.state, self.S, self.F = win, win.state, S, S.F
        F = self.F
        self.page, v = win._page()
        v.addWidget(S.heading("Ключи"))
        # the vault can't be opened: what happened and the ways out
        self.bad, lay = S.card()
        lay.addWidget(F.label("Ключи ТВ не открываются", 12.5, F.T.red, QFont.Weight.DemiBold))
        self.why = S.note("")
        lay.addWidget(self.why)
        row = QHBoxLayout()
        row.setSpacing(8)
        for text, fn in (("Попробовать снова", self._retry), ("Импорт…", self.import_),
                         ("Начать заново…", self._start_over)):
            row.addWidget(S.button(text, fn))
        row.addStretch(1)
        lay.addLayout(row)
        v.addWidget(self.bad)
        # the TVs
        self.box, lay = S.card()
        lay.addWidget(F.label("Телевизоры", 12.5, weight=QFont.Weight.DemiBold))
        self.hint = S.note("")
        lay.addWidget(self.hint)
        self.list = QVBoxLayout()
        self.list.setSpacing(6)
        lay.addLayout(self.list)
        v.addWidget(self.box)
        # ADB
        box, lay = S.card()
        row = QHBoxLayout()
        row.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(F.label("Ключи ADB", 12.5, weight=QFont.Weight.DemiBold))
        self.adb_n = S.note("")
        self.adb_note = S.note("")
        col.addWidget(self.adb_n)
        col.addWidget(self.adb_note)
        row.addLayout(col, 1)
        self.adb_tools = S.button("Инструменты…", lambda: F.fling_tools.open_window())
        self.adb_forget = S.button("Забыть копии…", self._forget_adb)
        row.addWidget(self.adb_tools, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self.adb_forget, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(row)
        v.addWidget(box)
        # export / import
        box, lay = S.card()
        lay.addWidget(F.label("Перенос на другой компьютер или телефон", 12.5, weight=QFont.Weight.DemiBold))
        lay.addWidget(S.note("Файл под паролем: ключи телевизоров и ADB. Кто знает пароль, тот войдёт на ваши "
                             "телевизоры и на все устройства, где разрешена отладка с этого компьютера."))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.exp = S.button("Экспорт…", self.export)
        row.addWidget(self.exp)
        row.addWidget(S.button("Импорт…", self.import_))
        row.addStretch(1)
        lay.addLayout(row)
        self.said = S.note("")
        self.said.hide()
        lay.addWidget(self.said)
        v.addWidget(box)
        v.addStretch(1)
        self.refresh()

    # ---- what is shown
    def refresh(self):
        F, vault = self.F, KV.VAULT
        vault.name_from(self.state.devices)
        self.bad.setVisible(bool(vault.error))
        self.why.setText(ERRORS.get(vault.error or "", ""))
        self.box.setVisible(not vault.error)
        while self.list.count():
            w = self.list.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        for rec in list(vault.tvs):
            self.list.addWidget(self._row(rec))
        self.hint.setText("Flingport узнаёт эти телевизоры и по новому адресу, повторно связывать их не нужно."
                          if vault.tvs else "Пока пусто: ключ появится, когда вы свяжете Flingport с телевизором.")
        n = len(KV.ADB.prints()) if KV.ADB else 0
        old = bool(KV.ADB) and P.adb_available() and not KV.own_server_possible(F._ADB)
        self.adb_n.setText(F.tr("Сохранено ключей: ") + str(n))
        self.adb_note.setText(
            "Эта версия adb слишком старая для своего сервера Flingport: работает общий, и ключи из файла он не "
            "видит. Обновите adb в «Инструментах»." if old else
            "Flingport держит свои копии и запускает свой сервер adb, не трогая общий. Ключ ~/.android/adbkey, "
            "общий для всех программ с adb, остаётся на месте.")
        self.adb_tools.setVisible(old)
        self.adb_forget.setVisible(n > 0)
        self.exp.setEnabled(not vault.error and bool(vault.tvs or n))

    def _row(self, rec) -> QWidget:
        F, S = self.F, self.S
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 2, 0, 2)
        h.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(1)
        name = F.label("", 12.5)
        F.set_verbatim(name, rec.get("name") or rec.get("ip") or F.tr("Телевизор без имени"))
        col.addWidget(name)
        what = [F.tr(t) for k, t in KIND_NAMES.items() if k in rec]
        if rec.get("ip"):
            what.append(rec["ip"])
        if "atv" in rec and not rec["atv"].get("paired"):
            what.append(F.tr("ТВ больше не принимает этот ключ"))
        col.addWidget(S.note(" · ".join(what)))
        h.addLayout(col, 1)
        h.addWidget(S.button("Забыть…", lambda _=False, r=rec: self._forget(r)), 0, Qt.AlignmentFlag.AlignVCenter)
        return w

    def say(self, text: str, bad: bool = False):
        T = self.F.T
        self.said.setText(text)
        self.said.setStyleSheet(f"color:{self.F.Theme.css(T.red if bad else T.fg_a(0.6))};background:transparent")
        self.said.show()

    def _ask(self, title: str, text: str) -> bool:
        tr, B = self.F.tr, QMessageBox.StandardButton
        return QMessageBox.question(self.win, "Flingport", tr(title) + "\n\n" + tr(text), B.Yes | B.Cancel,
                                    B.Cancel) == B.Yes

    # ---- forget
    def _forget(self, rec):
        if not self._ask("Забыть этот телевизор?",
                         "Чтобы снова управлять им, нужно будет связать Flingport с ТВ заново."):
            return
        KV.forget_old(self.F.DATA, self.state.conf, rec)          # before the record is emptied
        KV.VAULT.forget(rec)
        _restart_sessions(self.F, self.state)
        self.refresh()

    def _forget_adb(self):
        if self._ask("Забыть ключи ADB, которые хранит Flingport?",
                     "Телевизоры, которые разрешили только их, снова спросят «Разрешить отладку?». Общий ключ этого "
                     "компьютера остаётся. Чтобы его отозвать, на ТВ: Для разработчиков → «Отозвать доступ для "
                     "отладки»."):
            KV.ADB.forget()
            _restart_sessions(self.F, self.state, adb=True)
            self.refresh()

    # ---- the vault can't be opened
    def _retry(self):
        if KV.VAULT.load():
            KV.VAULT.migrate(self.F.DATA, self.state.conf)
            _restart_sessions(self.F, self.state)
        self.refresh()

    def _start_over(self) -> bool:
        if not self._ask("Начать с пустого списка ключей?",
                         "Старый файл останется рядом под другим именем. Телевизоры нужно будет связать заново или "
                         "взять ключи из файла экспорта."):
            return False
        try:
            KV.VAULT.start_over()
        except OSError as e:
            self.say(self.F.tr("Не удалось сохранить: ") + str(e), bad=True)
            return False
        self.state.changed.emit()
        self.refresh()
        return True

    # ---- export / import
    def export(self):
        d = PassDialog(self.F, self.S, self.win, new=True)
        if d.exec() != QDialog.DialogCode.Accepted:
            return
        path, _ = QFileDialog.getSaveFileName(self.win, self.F.tr("Ключи Flingport"),
                                              os.path.join(P.downloads_dir(), "Flingport.flingkeys"),
                                              "Flingport (*.flingkeys)")
        if not path:
            return
        if not path.lower().endswith(".flingkeys"):
            path += ".flingkeys"

        def done(_r, e):
            if e:
                self.say(self.F.tr("Не удалось сохранить: ") + str(e), bad=True)
            else:
                self.say("Ключи сохранены в файл.")
        self.state.bg(lambda: KV._write(path, KV.export_file(d.passphrase)), done)

    def import_(self):
        if KV.VAULT.error and not self._start_over():
            return
        path, _ = QFileDialog.getOpenFileName(self.win, self.F.tr("Ключи Flingport"), P.downloads_dir(),
                                              "Flingport (*.flingkeys)")
        if path:
            self._open(path)

    def _open(self, path: str, error: str = ""):
        d = PassDialog(self.F, self.S, self.win, new=False, error=error)
        if d.exec() != QDialog.DialogCode.Accepted:
            return

        def work():
            with open(path, "rb") as f:
                return KF.unseal(f.read(KF.MAX_FILE + 1), d.passphrase)

        def done(content, e):
            code = getattr(e, "code", None)
            if code == "auth":
                self._open(path, FILE_ERRORS["auth"])             # ask again right there
            elif e:
                self.say(FILE_ERRORS.get(code) or self.F.tr("Не удалось прочитать файл: ") + str(e), bad=True)
            else:
                self._merge(content)
        self.state.bg(work, done)

    def _merge(self, content: dict):
        replace = False
        clash = KV.VAULT.conflicts(content)
        if clash:
            replace = self._ask_replace(clash)
            if replace is None:
                return
        try:
            n = KV.VAULT.merge(content, replace)
            adb = KV.ADB.merge(content) if KV.ADB else 0
        except OSError as e:
            self.say(self.F.tr("Не удалось сохранить: ") + str(e), bad=True)
            return
        if n or adb:
            _restart_sessions(self.F, self.state, adb=bool(adb))
            self.say(self.F.tr("Добавлено ключей: ") + str(n + adb))
        else:
            self.say("Все ключи из файла уже есть.")
        self.refresh()

    def _ask_replace(self, clash) -> bool | None:
        """True: replace · False: keep mine · None: cancelled."""
        tr = self.F.tr
        m = QMessageBox(self.win)
        m.setWindowTitle("Flingport")
        m.setText(tr("Для этих телевизоров в файле другой ключ:"))
        m.setInformativeText("\n".join(f"{name} — {tr(KIND_NAMES[k])}" for name, k in clash[:12]) + "\n\n"
                             + tr("Если телевизор сейчас работает с Flingport, оставьте свои."))
        keep = m.addButton(tr("Оставить мои"), QMessageBox.ButtonRole.AcceptRole)
        swap = m.addButton(tr("Заменить"), QMessageBox.ButtonRole.DestructiveRole)
        m.addButton(tr("Отменить"), QMessageBox.ButtonRole.RejectRole)
        m.setDefaultButton(keep)
        m.exec()
        return {id(keep): False, id(swap): True}.get(id(m.clickedButton()))


def settings_page(win) -> QWidget:
    page = KeysPage(win)
    page.page._keys = page
    return page.page
