# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""The Climate window: Home Assistant's address and token, a test, and what to show from it.

open_climate(app_module, holder, app_hub(app_module, state)) opens it (Settings → General, and
flingport.climate.setup()).
The saved token is never put into the field, and it is only ever tried at the address it was saved
for: another address asks for a token again."""
from __future__ import annotations

import os
import threading

from PyQt6.QtCore import QLocale, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QFont
from PyQt6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLineEdit, QPushButton, QScrollArea, QVBoxLayout,
                             QWidget)

import fling_climate as C
import fling_keys as KV
import fling_layout as LY
import fling_platform as P
import fling_settings as S

F = None          # the fling_app module (open_climate)

# answers after which the next possible address is worth a try (C.addresses): not Home Assistant's own
ELSEWHERE = ("unreachable", "tls", "redirect", "not_ha", "missing")
HTTP_NOTE = "Адрес без шифрования (http): токен могут увидеть те, кто подключён к вашей сети."
NEED_TOKEN = "Вставьте токен для этого адреса."

ERRORS = {
    "address": "Это не похоже на адрес. Пример: http://homeassistant.local:8123",
    "insecure": "Этот адрес не в домашней сети: для него нужен https://, иначе токен уйдёт без шифрования.",
    "unreachable": "Home Assistant не отвечает. Проверьте адрес и порт (обычно :8123) и что компьютер в той же сети.",
    "tls": "Защищённое соединение не установлено: сертификату не доверяет система или по этому адресу нужен http://.",
    "redirect": "Этот адрес перенаправляет на другой. Введите тот, который остаётся в строке браузера.",
    "starting": "Home Assistant ещё запускается или дал сбой. Подождите минуту и проверьте ещё раз.",
    "not_ha": "По этому адресу отвечает не Home Assistant. Проверьте адрес и порт (обычно :8123).",
    "auth": "Home Assistant не принял токен. Создайте новый в профиле и вставьте его целиком.",
    "blocked": "Home Assistant заблокировал этот компьютер после неудачных входов. Уберите его адрес из ip_bans.yaml и перезапустите Home Assistant.",
    "busy": "Home Assistant просит подождать. Повторите через минуту.",
    "locked": "Сохранённый токен не открывается: так бывает после переноса настроек с другого компьютера или "
              "из другой учётной записи. Вставьте токен ещё раз.",
    "unsaved": "Файл с токеном не записывается или не удаляется. Проверьте место на диске и доступ к папке настроек и повторите.",
}

TOKEN_HOW = "Создаётся в Home Assistant: ваш профиль → Безопасность → Долгосрочные токены доступа."
TOKEN_ONCE = "Нажмите там «Создать токен» и сразу скопируйте его: второй раз он не показывается."
# where the token is, as it is: Windows encrypts it, Linux has no such service for every desktop
KEPT = ("Токен хранится на этом компьютере зашифрованным; откроет его только ваша учётная запись Windows." if P.IS_WIN else
        "Токен хранится на этом компьютере в файле, который открывает только ваша учётная запись. Файл не зашифрован.")
FOUND = "Найдено термостатов: {n}, датчиков: {m}."
SILENT = "нет показаний"

EN = [
    ("Климат", "Climate"),
    ("Температура в комнате и термостат из Home Assistant. Их показывает мини-приложение «Климат».",
     "The room temperature and the thermostat from Home Assistant, shown by the Climate mini app."),
    ("Адрес Home Assistant", "Home Assistant address"),
    ("Долгосрочный токен доступа", "Long-lived access token"),
    ("Токен сохранён. Вставьте новый, чтобы заменить.", "The token is saved. Paste a new one to replace it."),
    (TOKEN_HOW,
     "Made in Home Assistant: your profile → Security → Long-lived access tokens."),
    (TOKEN_ONCE, "Press “Create token” there and copy it at once: it is shown only one time."),
    ("Токен хранится на этом компьютере зашифрованным; откроет его только ваша учётная запись Windows.",
     "The token is kept on this computer, encrypted; only your Windows account can open it."),
    ("Токен хранится на этом компьютере в файле, который открывает только ваша учётная запись. Файл не зашифрован.",
     "The token is kept on this computer in a file only your account can open. The file is not encrypted."),
    ("Открыть профиль Home Assistant", "Open the Home Assistant profile"),
    ("Проверить связь", "Test"), ("Проверяю Home Assistant…", "Checking Home Assistant…"),
    ("Связь есть. Выберите, что показывать.", "Connected. Choose what to show."),
    ("Показать", "Show"), ("Скрыть", "Hide"),
    (FOUND, "Thermostats found: {n}, sensors: {m}."), (SILENT, "no reading"),
    ("Связь есть, но в Home Assistant нет ни термостатов, ни датчиков температуры и влажности.",
     "Connected, but Home Assistant has no thermostats and no temperature or humidity sensors."),
    ("Какие термостаты показывать", "Thermostats to show"),
    ("Отдельный датчик температуры", "Separate temperature sensor"),
    ("Отдельный датчик влажности", "Separate humidity sensor"),
    ("Без отдельного датчика", "No separate sensor"),
    ("С одним термостатом значения датчика показываются на нём, иначе отдельно.",
     "With one thermostat, the sensor's values show on it; otherwise on their own."),
    ("Отметьте термостат или выберите датчик.", "Tick a thermostat or choose a sensor."),
    ("Сохранить", "Save"), ("Забыть Home Assistant", "Forget Home Assistant"),
    ("Сохранено. Температура появится в мини-приложении.", "Saved. The temperature will show in the mini app."),
    ("Home Assistant забыт. Токен удалён с этого компьютера; в Home Assistant его можно отозвать в профиле.",
     "Home Assistant is forgotten. The token is deleted from this computer; you can revoke it in your Home Assistant profile."),
    (HTTP_NOTE, "This address isn't encrypted (http): people on your network could see the token."),
    (NEED_TOKEN, "Paste the token for this address."),
    (ERRORS["address"], "That doesn't look like an address. Example: http://homeassistant.local:8123"),
    (ERRORS["insecure"], "This address is outside the home network: it needs https://, or the token would travel unencrypted."),
    (ERRORS["unreachable"], "Home Assistant doesn't answer. Check the address and the port (usually :8123), and that "
                            "this computer is on the same network."),
    (ERRORS["tls"], "No secure connection: the system doesn't trust the certificate, or this address needs http://."),
    (ERRORS["redirect"], "This address redirects to another one. Enter the one that stays in the browser's address bar."),
    (ERRORS["starting"], "Home Assistant is starting or has failed. Wait a minute and test again."),
    (ERRORS["not_ha"], "Something other than Home Assistant answers at this address. Check the address and the port (usually :8123)."),
    (ERRORS["auth"], "Home Assistant didn't accept the token. Make a new one in the profile and paste all of it."),
    (ERRORS["blocked"], "Home Assistant blocked this computer after failed logins. Remove its address from ip_bans.yaml "
                        "and restart Home Assistant."),
    (ERRORS["busy"], "Home Assistant asks to wait. Try again in a minute."),
    (ERRORS["locked"], "The saved token can't be opened: this happens when the settings were copied from another "
                       "computer or user account. Paste the token again."),
    (ERRORS["unsaved"], "The file with the token can't be written or deleted. Check the free disk space and the access "
                        "to the settings folder, then try again."),
]


def bind(mod) -> None:
    global F
    if F is not None:
        return
    F = S.F = mod
    mod.EN_PHRASES.extend(EN)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


def reading(now) -> str:
    """What an entity shows at the moment, for the lists: "21,5 °C", "40 %", or that it shows nothing."""
    if now is None:
        return F.tr(SILENT)
    point = QLocale(F.LANG).decimalPoint()
    return f"{now[0]:g}".replace(".", point if point in (".", ",") else ".") + "\u00a0" + now[1]


class ClimateWindow(QWidget):
    _tested = pyqtSignal(int, object, object)         # run, (url, token), choices or ClimateError

    def __init__(self, hub):
        super().__init__(None, Qt.WindowType.Window)
        self.hub = hub
        self.settings = hub.settings
        self.boxes: list[tuple[S.Toggle, dict]] = []
        self._rows: list[QWidget] = []
        self._run = 0                                 # the test that counts; older answers are dropped
        self._good = None                             # (url, token) of the last good test
        T = F.T
        self.setWindowTitle(F.tr("Климат"))
        self.setWindowIcon(F.tray_icon())
        pal = self.palette(); pal.setColor(self.backgroundRole(), T.bg); self.setPalette(pal)
        self.setAutoFillBackground(True)
        F.fit_window(self, 480, 620, 380, 360)
        self._tall = self.height()                    # with the thermostats listed

        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        body = self.body = QWidget(); body.setObjectName("climate")
        body.setStyleSheet("QWidget#climate{background:transparent}")
        page = QScrollArea(); page.setWidget(body); page.setWidgetResizable(True)
        page.setFrameShape(QFrame.Shape.NoFrame)
        page.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page.setStyleSheet("QScrollArea{background:transparent}QWidget#qt_scrollarea_viewport{background:transparent}")
        outer.addWidget(page)
        self.page = page
        v = QVBoxLayout(body); v.setContentsMargins(*F.PAGE_MARGINS); v.setSpacing(8)
        quiet = T.fg_a(0.58)
        v.addWidget(F.h1("Климат"))
        v.addWidget(F.label("Температура в комнате и термостат из Home Assistant. Их показывает мини-приложение «Климат».",
                            11.5, quiet, wrap=True))

        self.url = self._field(v, "Адрес Home Assistant", "http://homeassistant.local:8123")
        self.http = F.label(HTTP_NOTE, 11, quiet, wrap=True)
        v.addWidget(self.http)
        self.token = self._field(v, "Долгосрочный токен доступа", "", add=False)
        self.eye = F.IconBtn("more", "Показать", self._peek, focus=True)
        typed = QHBoxLayout(); typed.setSpacing(6)
        typed.addWidget(self.token, 1); typed.addWidget(self.eye)
        v.addLayout(typed)
        self._hide_token()
        for text in (TOKEN_HOW, TOKEN_ONCE, KEPT):
            v.addWidget(F.label(text, 11, quiet, wrap=True))
        row = QHBoxLayout(); row.setSpacing(8)
        self.test = self._button("Проверить связь", self.run_test, True)
        self.profile = self._button("Открыть профиль Home Assistant", self._open_profile)
        row.addWidget(self.test); row.addWidget(self.profile); row.addStretch(1)
        v.addLayout(row)
        self.status = F.label("", 11.5, quiet, wrap=True)
        v.addWidget(self.status)

        self.pick = QWidget()
        p = QVBoxLayout(self.pick); p.setContentsMargins(0, 4, 0, 0); p.setSpacing(6)
        self.list_title = F.label("Какие термостаты показывать", 12, T.fg, QFont.Weight.DemiBold)
        p.addWidget(self.list_title)
        self.list = QVBoxLayout(); self.list.setSpacing(4)
        p.addLayout(self.list)
        self.temperature = self._combo(p, "Отдельный датчик температуры")
        self.humidity = self._combo(p, "Отдельный датчик влажности")
        p.addWidget(F.label("С одним термостатом значения датчика показываются на нём, иначе отдельно.", 11, quiet, wrap=True))
        v.addWidget(self.pick)
        v.addStretch(1)
        # under the scrolled part: with many thermostats "Save" was out of sight
        self.end = QWidget()
        end = QHBoxLayout(self.end); end.setSpacing(8)
        end.setContentsMargins(F.PAGE_MARGINS[0], 10, F.PAGE_MARGINS[2], F.PAGE_MARGINS[3])
        self.save = self._button("Сохранить", self.run_save, True)
        self.forget = self._button("Забыть Home Assistant", self.run_forget)
        end.addWidget(self.save); end.addWidget(self.forget); end.addStretch(1)
        outer.addWidget(self.end)

        self._tested.connect(self._show_test)
        self.url.textEdited.connect(self._edited)
        self.token.textEdited.connect(self._edited)
        self.url.returnPressed.connect(self.run_test)
        self.token.returnPressed.connect(self.run_test)
        self.load()

    def _field(self, lay, title, hint, add=True) -> QLineEdit:
        lab = F.label(title, 12, F.T.fg, QFont.Weight.DemiBold)
        e = QLineEdit(); e.setPlaceholderText(hint); e.setFont(F.font(12)); e.setFixedHeight(30)
        e.setStyleSheet(F.field_css()); e.setAccessibleName(F.tr(title))
        lab.setBuddy(e)
        lay.addWidget(lab)
        if add:
            lay.addWidget(e)
        return e

    def _hide_token(self, hidden=True) -> None:
        self.token.setEchoMode(QLineEdit.EchoMode.Password if hidden else QLineEdit.EchoMode.Normal)
        self.eye.set_icon(LY._icon("eye" if hidden else "eye_off", F.ICON_PX, F.T.fg_a(0.75)))
        self.eye.setToolTip(F.tr("Показать" if hidden else "Скрыть"))
        self.eye.setAccessibleName(F.tr("Показать" if hidden else "Скрыть"))

    def _peek(self) -> None:
        self._hide_token(self.token.echoMode() != QLineEdit.EchoMode.Password)

    def _button(self, text, on, primary=False) -> QPushButton:
        b = QPushButton(); b.setText(text); b.setFixedHeight(F.BTN_H)
        b.setFont(F.font(12, QFont.Weight.DemiBold if primary else QFont.Weight.Normal))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(F.primary_css() if primary else F.secondary_css())
        b.clicked.connect(lambda _=False: on())
        return b

    def _combo(self, lay, title) -> QComboBox:
        lab = F.label(title, 12, F.T.fg, QFont.Weight.DemiBold)
        c = QComboBox(); c.setFont(F.font(12)); c.setFixedHeight(28); c.setAccessibleName(F.tr(title))
        c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        T, css = F.T, F.Theme.css
        c.setStyleSheet(f"QComboBox{{border:1px solid {css(T.outline)};border-radius:7px;padding:0 9px;"
                        f"background:{css(T.fg_a(0.05))};color:{css(T.fg)}}}"
                        f"QComboBox:focus{{border-color:{css(T.accent)}}}QComboBox::drop-down{{border:none;width:22px}}"
                        f"QComboBox QAbstractItemView{{background:{css(T.bg)};color:{css(T.fg)};"
                        f"selection-background-color:{css(T.acc_a(0.3))};selection-color:{css(T.fg)}}}")
        lab.setBuddy(c)
        lay.addWidget(lab); lay.addWidget(c)
        return c

    def _say(self, text, bad=False) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color:{F.Theme.css(F.T.red if bad else F.T.fg_a(0.7))};background:transparent")

    def load(self) -> None:
        """What is saved, as the window opens."""
        self._run += 1
        self._good = None
        self.token.clear()
        self._hide_token()
        self._say("")
        try:
            login = self.settings.login()
        except C.ClimateError as e:
            login = None
            self._say(ERRORS[e.code], True)
        self.url.setText(login[0] if login else "")
        self.token.setPlaceholderText("Токен сохранён. Вставьте новый, чтобы заменить." if login else "")
        self.forget.setVisible(login is not None or bool(self.status.text()))
        self._fill(None)
        self._sync()
        if login:
            self.run_test()

    def _edited(self, *_):
        self._run += 1                                # a test of the old text no longer counts
        self._good = None
        self.test.setEnabled(True)
        self._say("")
        self._sync()

    def _sync(self) -> None:
        try:
            url = C.clean_url(self.url.text())
            plain = url.startswith("http:") and not C.is_this_computer(url)
            real = True
        except C.ClimateError:
            plain = real = False
        self.http.setVisible(plain)
        self.eye.setEnabled(bool(self.token.text()))      # the saved token is never put into the field
        self.profile.setEnabled(real)
        self.pick.setVisible(self._good is not None)
        self.save.setVisible(self._good is not None)
        self.end.setVisible(not (self.save.isHidden() and self.forget.isHidden()))
        self._fit()

    def _fit(self) -> None:
        """As tall as what it shows: before Home Assistant answers that is the two fields, and half
        the window stood empty. It grows for the list; under the user's hands it never shrinks."""
        if self._good is not None:
            if self.height() < self._tall:
                self.resize(self.width(), self._tall)
        elif not self.isVisible():
            lay = self.body.layout()
            lay.activate()
            h = lay.totalHeightForWidth(self.width()) if lay.hasHeightForWidth() else lay.totalSizeHint().height()
            self.resize(self.width(), min(self._tall, max(self.minimumHeight(), h + 48 + (0 if self.end.isHidden() else self.end.sizeHint().height()))))   # + a line of status

    def _logins(self) -> list[tuple[str, str]]:
        """The addresses to try and the token for each: the typed one, or the saved one at its own address."""
        urls = C.addresses(self.url.text())
        if self.token.text().strip():
            token = C.clean_token(self.token.text())
            return [(url, token) for url in urls]
        saved = self.settings.login()
        if saved is None or saved[0] not in urls:
            raise LookupError
        return [saved]

    def _open_profile(self) -> None:
        try:
            QDesktopServices.openUrl(QUrl(C.addresses(self.url.text())[0] + "/profile"))
        except C.ClimateError as e:
            self._say(ERRORS[e.code], True)

    def run_test(self) -> None:
        self._run += 1
        self._good = None
        self._sync()
        try:
            logins = self._logins()
            clients = [C.HomeAssistant(*login) for login in logins]
        except C.ClimateError as e:
            return self._say(ERRORS[e.code], True)
        except LookupError:
            self._say(NEED_TOKEN, True)
            return self.token.setFocus()
        self.test.setEnabled(False)
        self._say("Проверяю Home Assistant…")

        def work(run=self._run):
            told = None
            for login, client in zip(logins, clients):
                try:
                    got = client.choices()
                except C.ClimateError as e:
                    got = e
                except Exception:                     # an answer nobody expected
                    got = C.ClimateError("not_ha")
                if not isinstance(got, C.ClimateError) or got.code not in ELSEWHERE:
                    break                             # it is Home Assistant that answered, for good or bad
                if told is None or told[1].code == "unreachable":
                    told = login, got                 # "something else is there" says more than silence
            else:
                login, got = told
            try:
                self._tested.emit(run, login, got)
            except RuntimeError:
                pass                                  # the window is gone
        threading.Thread(target=work, name="climate-test", daemon=True).start()

    def _show_test(self, run, login, got) -> None:
        if run != self._run:
            return
        self.test.setEnabled(True)
        if isinstance(got, C.ClimateError):
            return self._say(ERRORS.get(got.code, ERRORS["not_ha"]), True)
        if not any(got.values()):
            return self._say("Связь есть, но в Home Assistant нет ни термостатов, ни датчиков температуры и влажности.", True)
        self._good = login
        self.url.setText(login[0])                    # the one that answered, port and all
        self._fill(got)
        sensors = {s["entity"] for key in ("temperature", "humidity") for s in got[key]}
        self._say("")
        F.set_verbatim(self.status, F.tr("Связь есть. Выберите, что показывать.") + " " + F.tr(FOUND)
                       .replace("{n}", str(len(got["thermostats"]))).replace("{m}", str(len(sensors))))
        self._sync()
        # on a low screen what can be chosen now would stand below the edge, unseen
        QTimer.singleShot(0, self._show_choices)

    def _show_choices(self) -> None:
        if self._good is not None:
            self.page.ensureWidgetVisible(self._rows[0] if self._rows else self.temperature, 0, 60)

    def _fill(self, got) -> None:
        for row in self._rows:
            self.list.removeWidget(row)
            row.hide(); row.deleteLater()
        self.boxes, self._rows = [], []
        got = got or {"thermostats": [], "temperature": [], "humidity": []}
        chosen = self.settings.chosen()
        ticked = {t["entity"] for t in chosen["thermostats"]}
        only = len(got["thermostats"]) == 1 and not (ticked or chosen["temperature"] or chosen["humidity"])
        for t in got["thermostats"]:
            row = QWidget()
            h = QHBoxLayout(row); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(12)
            name = F.label("", 12)
            F.set_verbatim(F.plain(name), f"{t['name']} · {reading(t.get('now'))}")    # someone's own name: never translated
            box = S.Toggle(only or t["entity"] in ticked)
            box.setAccessibleName(t["name"])
            box.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            h.addWidget(name, 1); h.addWidget(box)
            self.list.addWidget(row)
            self._rows.append(row)
            self.boxes.append((box, t))
        self.list_title.setVisible(bool(self.boxes))
        for combo, key in ((self.temperature, "temperature"), (self.humidity, "humidity")):
            combo.clear()
            combo.addItem(F.tr("Без отдельного датчика"), "")
            for s in got[key]:
                combo.addItem(f"{s['name']} · {reading(s.get('now'))}", s["entity"])
            combo.setCurrentIndex(max(0, combo.findData(chosen[key])))

    def run_save(self) -> None:
        if self._good is None:
            return
        picked = [t for box, t in self.boxes if box.isChecked()]
        temperature, humidity = self.temperature.currentData() or "", self.humidity.currentData() or ""
        if not (picked or temperature or humidity):
            return self._say("Отметьте термостат или выберите датчик.", True)
        try:
            self.settings.store(*self._good, picked, temperature, humidity)
        except C.ClimateError as e:
            return self._say(ERRORS[e.code], True)
        self.hub.reload()
        self.token.clear()
        self._hide_token()
        self.eye.setEnabled(False)
        self.token.setPlaceholderText("Токен сохранён. Вставьте новый, чтобы заменить.")
        self.forget.show()
        self._say("Сохранено. Температура появится в мини-приложении.")

    def run_forget(self) -> None:
        try:
            self.settings.forget()
        except C.ClimateError as e:
            return self._say(ERRORS[e.code], True)
        self.hub.reload()
        self.load()
        self._say("Home Assistant забыт. Токен удалён с этого компьютера; в Home Assistant его можно отозвать в профиле.")

    def closeEvent(self, e):
        self._run += 1
        self.token.clear()
        super().closeEvent(e)


def app_hub(app_module, state):
    """The app's one ClimateHub, made on first use; a widget host sets `on_change` to hear of new readings
    (it runs on the hub's thread). The token is in DATA/keys, protected as the TVs' keys."""
    hub = getattr(state, "climate", None)
    if hub is None:
        secrets = KV.Secrets(os.path.join(app_module.DATA, "keys"))
        hub = C.ClimateHub(C.ClimateSettings(state.conf, app_module.save_conf, secrets),
                           lambda: state.climate.on_change())
        hub.on_change = lambda: None
        state.climate = hub
    return hub


class WidgetClimate:
    """flingport.climate for the widgets (fling_widgets.register_provider), on the app's one hub."""

    def __init__(self, hub, setup):
        self.setup = setup
        self.get, self.set, self.snapshot = hub.get, hub.set, hub.snapshot
        self.opened, self.closed = hub.opened, hub.closed


def register(app_module, state, holder):
    import fling_widgets
    import fling_widgetui
    hub = app_hub(app_module, state)
    hub.on_change = lambda: fling_widgetui.provider_changed("climate")
    fling_widgets.register_provider("climate", WidgetClimate(hub, lambda: open_climate(app_module, holder, hub)))


def open_climate(app_module, holder, hub):
    """Open (or raise) the Climate window; `holder` (the panel) keeps it alive. UI thread only."""
    bind(app_module)
    win = getattr(holder, "_climate", None)
    if win is None:
        win = ClimateWindow(hub)
        holder._climate = win
    elif not win.isVisible():
        win.load()
    win.show(); win.raise_(); win.activateWindow()
    return win
