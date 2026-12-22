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

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QFont
from PyQt6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLineEdit, QPushButton, QScrollArea, QVBoxLayout,
                             QWidget)

import fling_climate as C
import fling_keys as KV
import fling_settings as S

F = None          # the fling_app module (open_climate)

HTTP_NOTE = "Адрес без шифрования (http): токен могут увидеть те, кто подключён к вашей сети."
NEED_TOKEN = "Вставьте токен для этого адреса."

ERRORS = {
    "address": "Это не похоже на адрес. Пример: http://homeassistant.local:8123",
    "insecure": "Этот адрес не в домашней сети: для него нужен https://, иначе токен уйдёт без шифрования.",
    "unreachable": "Home Assistant не отвечает. Проверьте адрес и порт (обычно :8123) и что компьютер в той же сети.",
    "tls": "Защищённое соединение не установлено: сертификату не доверяет система или по этому адресу нужен http://.",
    "redirect": "Этот адрес перенаправляет на другой. Введите тот, который остаётся в строке браузера.",
    "not_ha": "По этому адресу отвечает не Home Assistant.",
    "auth": "Home Assistant не принял токен. Создайте новый в профиле и вставьте его целиком.",
    "blocked": "Home Assistant заблокировал этот компьютер после неудачных входов. Уберите его адрес из ip_bans.yaml и перезапустите Home Assistant.",
    "busy": "Home Assistant просит подождать. Повторите через минуту.",
    "locked": "Сохранённый токен не открывается: так бывает после переноса настроек с другого компьютера или "
              "из другой учётной записи. Вставьте токен ещё раз.",
    "unsaved": "Файл с токеном не записывается или не удаляется. Проверьте место на диске и доступ к папке настроек и повторите.",
}

EN = [
    ("Климат", "Climate"),
    ("Температура в комнате и термостат из Home Assistant. Их показывает мини-приложение «Климат».",
     "The room temperature and the thermostat from Home Assistant, shown by the Climate mini app."),
    ("Адрес Home Assistant", "Home Assistant address"),
    ("Долгосрочный токен доступа", "Long-lived access token"),
    ("Токен сохранён. Вставьте новый, чтобы заменить.", "The token is saved. Paste a new one to replace it."),
    ("Создаётся в Home Assistant: ваш профиль → Безопасность → Долгосрочные токены доступа.",
     "Made in Home Assistant: your profile → Security → Long-lived access tokens."),
    ("Открыть профиль Home Assistant", "Open the Home Assistant profile"),
    ("Проверить связь", "Test"), ("Проверяю Home Assistant…", "Checking Home Assistant…"),
    ("Связь есть. Выберите, что показывать.", "Connected. Choose what to show."),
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
    (ERRORS["not_ha"], "Something other than Home Assistant answers at this address."),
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
        v = QVBoxLayout(body); v.setContentsMargins(*F.PAGE_MARGINS); v.setSpacing(8)
        quiet = T.fg_a(0.58)
        v.addWidget(F.h1("Климат"))
        v.addWidget(F.label("Температура в комнате и термостат из Home Assistant. Их показывает мини-приложение «Климат».",
                            11.5, quiet, wrap=True))

        self.url = self._field(v, "Адрес Home Assistant", "http://homeassistant.local:8123")
        self.http = F.label(HTTP_NOTE, 11, quiet, wrap=True)
        v.addWidget(self.http)
        self.token = self._field(v, "Долгосрочный токен доступа", "")
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        v.addWidget(F.label("Создаётся в Home Assistant: ваш профиль → Безопасность → Долгосрочные токены доступа.",
                            11, quiet, wrap=True))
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
        end = QHBoxLayout(); end.setSpacing(8)
        self.save = self._button("Сохранить", self.run_save, True)
        self.forget = self._button("Забыть Home Assistant", self.run_forget)
        end.addWidget(self.save); end.addWidget(self.forget); end.addStretch(1)
        v.addLayout(end)

        self._tested.connect(self._show_test)
        self.url.textEdited.connect(self._edited)
        self.token.textEdited.connect(self._edited)
        self.url.returnPressed.connect(self.run_test)
        self.token.returnPressed.connect(self.run_test)
        self.load()

    def _field(self, lay, title, hint) -> QLineEdit:
        lab = F.label(title, 12, F.T.fg, QFont.Weight.DemiBold)
        e = QLineEdit(); e.setPlaceholderText(hint); e.setFont(F.font(12)); e.setFixedHeight(30)
        e.setStyleSheet(F.field_css()); e.setAccessibleName(F.tr(title))
        lab.setBuddy(e)
        lay.addWidget(lab); lay.addWidget(e)
        return e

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
            plain = C.clean_url(self.url.text()).startswith("http:")
            real = True
        except C.ClimateError:
            plain = real = False
        self.http.setVisible(plain)
        self.profile.setEnabled(real)
        self.pick.setVisible(self._good is not None)
        self.save.setVisible(self._good is not None)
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
            self.resize(self.width(), min(self._tall, max(self.minimumHeight(), h + 48)))   # + a line of status

    def _login(self) -> tuple[str, str]:
        """The address and the token to use: the typed one, or the saved one at its own address."""
        url = C.clean_url(self.url.text())
        if self.token.text().strip():
            return url, C.clean_token(self.token.text())
        saved = self.settings.login()
        if saved is None or saved[0] != url:
            raise LookupError
        return saved

    def _open_profile(self) -> None:
        try:
            QDesktopServices.openUrl(QUrl(C.clean_url(self.url.text()) + "/profile"))
        except C.ClimateError as e:
            self._say(ERRORS[e.code], True)

    def run_test(self) -> None:
        self._run += 1
        self._good = None
        self._sync()
        try:
            login = self._login()
            client = C.HomeAssistant(*login)
        except C.ClimateError as e:
            return self._say(ERRORS[e.code], True)
        except LookupError:
            self._say(NEED_TOKEN, True)
            return self.token.setFocus()
        self.test.setEnabled(False)
        self._say("Проверяю Home Assistant…")

        def work(run=self._run):
            try:
                got = client.choices()
            except C.ClimateError as e:
                got = e
            except Exception:                         # an answer nobody expected
                got = C.ClimateError("not_ha")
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
        self._fill(got)
        self._say("Связь есть. Выберите, что показывать.")
        self._sync()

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
            F.set_verbatim(name, t["name"])           # someone's own name: never translated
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
                combo.addItem(s["name"], s["entity"])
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
