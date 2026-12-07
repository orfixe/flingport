# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Settings → Commands and AI: where the model is, its key, a test that says what is wrong in plain words
and opens the place where it is put right. A test that went well saves the choice; nothing else does.

The saved key is never put into the field and goes only to the place it was saved for (fling_ai)."""
from __future__ import annotations

import os
import threading

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

import fling_ai as AI
import fling_keys as KV

F = S = None                     # the fling_app and fling_settings modules (bind, settings_page)

PLACES = ("anthropic", "openrouter", "server")
NAMES = ("Claude", "OpenRouter", "Свой сервер")
KEYS_URL = {"anthropic": "https://platform.claude.com/keys/api-keys", "openrouter": "https://openrouter.ai/keys"}
GUIDE = {"ru": "https://github.com/orfixe/flingport/blob/main/docs/ai.ru.md#свой-сервер", "en": "https://github.com/orfixe/flingport/blob/main/docs/ai.md#your-own-server"}
MONEY_URL = {"anthropic": "https://platform.claude.com/spending/billing", "openrouter": "https://openrouter.ai/settings/credits"}
PRICE_URL = {"anthropic": "https://platform.claude.com/docs/en/about-claude/pricing", "openrouter": "https://openrouter.ai/models"}
ABOUT = {
    "anthropic": "Claude от Anthropic. Нужны ключ и деньги на счёте Claude Console: это отдельный счёт, не подписка "
                 "Claude. Создайте ключ для одного рабочего пространства (Scope — не Organization), скопируйте его и вставьте сюда.",
    "openrouter": "Посредник, через которого доступны модели разных компаний. Нужны его ключ и деньги на его счёте. "
                  "Команды видят OpenRouter и компания, чья модель выбрана.",
    "server": "Программа с ИИ, которая уже работает на этом компьютере или в вашей сети: LM Studio, Ollama, llama.cpp, vLLM. Команды "
              "видит только она. Укажите её адрес; модель должна уметь вызывать инструменты (tool use). Ключ нужен, только если вы включили "
              "его на сервере.",
}
SENT = ("Что отправляется: текст команды, список того, что умеет Flingport, и ответы на его действия, например название "
        "фильма или имя ТВ. Не отправляются адреса, ключи, журнал, файлы и звук. Простые команды («тише», «включи ютуб») "
        "выполняет сам Flingport, их не видит никто.")
USED = "В этом месяце: команд — %s, токенов — %s"

# what went wrong, and what to do about it
ERRORS = {
    "not_set_up": "ИИ не настроен.",
    "no_key": "Вставьте ключ.",
    "auth": "Ключ не подошёл. Скопируйте его целиком ещё раз; если срок ключа вышел или он удалён, создайте новый.",
    "money": "На счёте нет денег. Пополните его и повторите.",
    "limit": "Достигнут месячный предел расходов, который стоит на вашем счёте. Поднимите его или подождите до нового месяца.",
    "forbidden": "Этому ключу не разрешена такая работа. Создайте новый ключ с обычными правами.",
    "model": "Этой модели больше нет или ключ её не открывает. Выберите другую.",
    "rejected": "Модель не приняла запрос. Выберите другую модель.",
    "no_tools": "Связь есть, но эта модель не умеет управлять программами (tool use). Выберите другую.",
    "busy": "Слишком много запросов. Повторите через минуту.",
    "down": "Сервис сейчас не работает или перегружен. Повторите через несколько минут.",
    "offline": "Нет связи с сервисом. Проверьте интернет, VPN и повторите.",
    "slow": "Модель не ответила вовремя. Повторите или выберите модель побыстрее.",
    "odd": "Пришёл непонятный ответ: так бывает в сети гостиницы, за VPN или когда по этому адресу отвечает другая программа.",
    "server_off": "Сервер не отвечает по этому адресу. Проверьте адрес и порт, и что сервер запущен. Если он на другом компьютере, он должен "
                  "быть открыт для вашей сети.",
    "server_old": "Сервер отвечает, но не знает запросов /v1/messages. Обновите его программу или проверьте адрес.",
    "address": "Это не похоже на адрес сервера. Пример: http://127.0.0.1:1234",
    "open": "Этот сервер не в вашей домашней сети, а по http команды и ключ можно прочитать по дороге. Укажите адрес с https://.",
    "no_models": "На сервере нет ни одной модели. Скачайте или загрузите в нём модель, которая умеет вызывать инструменты (tool use).",
    "refused": "Модель отказалась выполнять эту команду.",
    "cut_off": "Ответ модели оборвался, поэтому он не выполнен. Скажите короче.",
    "too_long": "Команда заняла слишком много шагов и остановлена. Разделите её на несколько.",
    "cancelled": "Отменено.",
    "locked": "Сохранённый ключ не открывается: так бывает после переноса настроек с другого компьютера. Вставьте ключ ещё раз.",
    "unsaved": "Файл с ключом не записывается или не удаляется. Проверьте место на диске и доступ к папке настроек и повторите.",
    "missing": "В этой установке Flingport нет части для ИИ. Установите Flingport заново с его страницы.",
}
REPO = "https://github.com/orfixe/flingport/releases"


def fix_of(code: str, place: str) -> tuple[str, str] | None:
    """(what the button says, the page it opens) for an error that is put right outside Flingport."""
    if code in ("auth", "forbidden", "no_key") and place in MONEY_URL:
        return "Открыть страницу ключей", KEYS_URL[place]
    if code in ("money", "limit") and place in MONEY_URL:
        return "Открыть страницу счёта", MONEY_URL[place]
    return ("Открыть страницу Flingport", REPO) if code == "missing" else None


def bind(mod) -> None:
    """Called once by fling_app."""
    global F
    F = mod
    mod.EN_PHRASES.extend(EN)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


def settings_of(state) -> AI.AiSettings:
    """The app's one AiSettings."""
    if getattr(state, "ai", None) is None:
        state.ai = AI.AiSettings(state.conf, F.save_conf, KV.Secrets(os.path.join(F.DATA, "keys")))
    return state.ai


def money(usd: float) -> str:
    return f"${usd:.2f}" if usd >= 0.095 or usd == 0 else f"${usd:.3f}" if usd >= 0.0005 else "<$0.001"


def count(n: int) -> str:
    return f"{n:,}".replace(",", " ")


TYPICAL = AI.Usage(2, input=4400, output=250)        # a command: the actions twice, a call and an answer (fling_ai.tools, counted by hand)


def model_text(m: AI.Model) -> str:
    """A model in the list: its name and what a command costs with it, about."""
    c = TYPICAL.cost(m.price)
    if c is None:
        return m.name
    return f"{m.name} · " + (F.tr("бесплатно") if c == 0 else F.tr("команда ≈ %s") % money(c))


class AiPage(QWidget):
    _came = pyqtSignal(int, object)                  # run, (models, model) or AiError

    def __init__(self, win):
        super().__init__()
        self.state = win.state
        self.set = settings_of(win.state)
        self._run = 0                                # the test that counts; older answers are dropped
        self._models: list[AI.Model] = []
        T = F.T
        v = self.v = QVBoxLayout(self); v.setContentsMargins(*F.PAGE_MARGINS); v.setSpacing(F.PAGE_SPACING)
        v.addWidget(S.heading("Команды и ИИ"))
        v.addWidget(S.note("Простые команды в строке панели работают сразу, без счёта и интернета. ИИ нужен для остальных, "
                           "например «сделай потемнее и потише, как в кино»."))
        box, b = S.card()
        self.box = b
        b.addWidget(F.label("Где работает ИИ", 12.5, weight=F.QFont.Weight.DemiBold))
        self.seg = F.MiniSeg(list(NAMES), 0, lambda i: self._pick(PLACES[i]))
        b.addWidget(self.seg, 0, Qt.AlignmentFlag.AlignLeft)
        self.about = S.note("", 11.5)
        b.addWidget(self.about)
        self.server = QWidget()
        sv = QVBoxLayout(self.server); sv.setContentsMargins(0, 0, 0, 0); sv.setSpacing(6)
        self.addr = QLineEdit(); self.addr.setFont(F.font(12)); self.addr.setFixedHeight(30); self.addr.setStyleSheet(F.field_css())
        self.addr.setMaxLength(300); self.addr.setAccessibleName(F.tr("Адрес сервера"))
        self.addr.setPlaceholderText(F.tr("Адрес, например http://127.0.0.1:1234"))
        self.addr.textEdited.connect(self._edited)
        self.addr.returnPressed.connect(self.run_test)
        row = QHBoxLayout(); row.setSpacing(6)
        self.known = [S.button(name, lambda *_, u=url: (self.addr.setText(u), self._edited())) for name, url in AI.SERVERS]
        for x in self.known:
            row.addWidget(x)
        row.addStretch(1)
        sv.addWidget(self.addr); sv.addLayout(row)
        b.addWidget(self.server)
        self.key = QLineEdit(); self.key.setFont(F.font(12)); self.key.setFixedHeight(30); self.key.setStyleSheet(F.field_css())
        self.key.setEchoMode(QLineEdit.EchoMode.Password); self.key.setAccessibleName(F.tr("Ключ"))
        self.key.setMaxLength(500)
        self.key.textEdited.connect(self._edited)
        self.key.returnPressed.connect(self.run_test)
        b.addWidget(self.key)
        self.model = QComboBox(); self.model.setFont(F.font(12)); self.model.setFixedHeight(28)
        self.model.setAccessibleName(F.tr("Модель")); self.model.setMaxVisibleItems(16)
        self.model.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        css = F.Theme.css
        self.model.setStyleSheet(
            f"QComboBox{{border:1px solid {css(T.outline)};border-radius:7px;padding:0 9px;background:{css(T.fg_a(0.05))};color:{css(T.fg)}}}"
            f"QComboBox:focus{{border-color:{css(T.accent)}}}QComboBox::drop-down{{border:none;width:22px}}"
            f"QComboBox QAbstractItemView{{background:{css(T.bg)};color:{css(T.fg)};"
            f"selection-background-color:{css(T.acc_a(0.3))};selection-color:{css(T.fg)}}}")
        self.model.activated.connect(lambda _: self.run_test())
        b.addWidget(self.model)
        row = QHBoxLayout(); row.setSpacing(8)
        self.test = S.button("Проверить и включить", lambda: self.run_test(), True)
        self.get = S.button("", lambda: self._open(KEYS_URL.get(self.place) or GUIDE["en" if F.LANG == "en" else "ru"]))
        self.fix = S.button("", lambda: self._open(self._fix))
        self._fix = ""
        row.addWidget(self.test); row.addWidget(self.get); row.addWidget(self.fix); row.addStretch(1)
        b.addLayout(row)
        self.status = F.plain(F.label("", 11.5, T.fg_a(0.7), wrap=True))
        b.addWidget(self.status)
        self.price = S.note("")
        self.price.setOpenExternalLinks(True)
        self.price.setTextFormat(Qt.TextFormat.RichText)
        b.addWidget(self.price)
        v.addWidget(box)
        box, b = S.card()
        b.addWidget(S.note(SENT, 11.5))
        self.used = F.label("", 11.5, T.fg_a(0.7), wrap=True)
        b.addWidget(self.used)
        end = QHBoxLayout()
        self.forget = S.button("Выключить ИИ и удалить ключи", lambda: self.run_forget())
        end.addWidget(self.forget); end.addStretch(1)
        b.addLayout(end)
        v.addWidget(box)
        self._voice(v)
        self._other_programs(v)
        v.addStretch(1)
        self._came.connect(self._show)
        self.refresh()

    def _voice(self, v) -> None:
        box, b = S.card()
        b.addWidget(S.section("Голосовые команды"))
        b.addWidget(S.note("Микрофон в строке команд превращает речь в текст на этом компьютере. Запись не сохраняется и никуда не "
                           "отправляется. Если ИИ включён, он получает текст команды, которую Flingport не понял сам.", 11.5))
        self.voice_note = S.note("Распознавание речи скачается, когда вы впервые нажмёте на микрофон.", 11.5)
        self.voice_del = S.button("", lambda *_: (F.VO.remove(), self._voice_state()))
        row = QHBoxLayout(); row.addWidget(self.voice_del); row.addStretch(1)
        b.addWidget(self.voice_note); b.addLayout(row)
        v.addWidget(box)

    def _voice_state(self) -> None:
        mb = sum(round(m.size / 1e6) for lang, m in F.VO.MODELS.items() if F.VO.ready(lang))
        self.voice_note.setVisible(not mb)
        self.voice_del.setVisible(bool(mb))
        self.voice_del.setText(F.tr("Удалить распознавание речи (%s МБ)") % mb)

    def _other_programs(self, v) -> None:
        M = F.MCP
        box, b = S.card()
        b.addWidget(S.section("Другие программы"))
        self.mcp = S.toggle_row("Разрешить другим программам с ИИ управлять ТВ",
                                "Например, Claude Desktop сможет прибавить громкость или открыть приложение. Ссылки, другой ТВ и сцены "
                                "Flingport сначала спросит в своём окне. Программа видит название того, что играет, и имена ТВ, "
                                "приложений и сцен.", self.state.conf.get("mcp") is True, self._set_mcp)
        b.addWidget(self.mcp)
        self.mcp_box = QWidget()
        m = QVBoxLayout(self.mcp_box); m.setContentsMargins(0, 0, 0, 0); m.setSpacing(6)
        m.addWidget(F.label("Скопировать настройку для:", 12))
        row = QHBoxLayout(); row.setSpacing(6)
        self.mcp_buttons = []
        for name, text, where in M.setups(F.P.self_command("mcp")):
            x = S.button(name, lambda _=False, t=text, w=where: self._copy(t, w))
            row.addWidget(x); self.mcp_buttons.append(x)
        row.addStretch(1)
        m.addLayout(row)
        self.mcp_note = S.note("", 11.5)
        self.mcp_note.hide()
        m.addWidget(self.mcp_note)
        b.addWidget(self.mcp_box)
        self.mcp_box.setVisible(self.state.conf.get("mcp") is True)
        v.addWidget(box)

    def _set_mcp(self, on: bool) -> None:
        self.state.conf["mcp"] = bool(on)
        F.save_conf(self.state.conf)
        self.mcp_box.setVisible(bool(on))

    def _copy(self, text: str, where: str) -> None:
        F.QApplication.clipboard().setText(text)
        self.mcp_note.setText(F.tr("Скопировано. ") + F.tr(where) + (F.tr(F.MCP.ALREADY) if text.startswith("{") else ""))
        self.mcp_note.show()

    # --- what is saved, what is chosen
    def refresh(self) -> None:
        """The page is shown."""
        self._voice_state()
        self._run += 1
        self._pick(self.set.data.get("place") or "anthropic")

    def _pick(self, place: str) -> None:
        self._run += 1
        self.place = place
        self.seg._select(PLACES.index(place))
        self.about.setText(F.typo_ru(ABOUT[place]))
        self.key.clear()
        self.test.setEnabled(True)
        self.get.setText("Инструкция" if place == "server" else "Получить ключ")
        self.server.setVisible(place == "server")
        self.addr.setText(self.set.base)
        d = self.set.data if self.set.data.get("place") == place else {}
        self._models = [AI.Model(d["model"], str(d.get("name") or d["model"]), bool(d.get("effort")), tuple(d["price"]) if d.get("price") else None)] if d else []
        self._fill(0)
        self._say("Включено. Эта модель выполняет команды, которых не понял сам Flingport." if d else "")
        self._sync()

    def _edited(self, *_):
        self._run += 1                               # a test of the old key no longer counts
        self.test.setEnabled(True)
        self._say("")

    def _sync(self) -> None:
        saved = self.set.has_key(self.place)
        self.key.setPlaceholderText(F.tr("Ключ сохранён. Вставьте новый, чтобы заменить." if saved else
                                         "Ключ, если он включён на сервере" if self.place == "server" else "Вставьте ключ сюда"))
        self.test.setText("Проверить" if self.set.data.get("place") == self.place else "Проверить и включить")
        u = self.set.used()
        t = F.tr(USED) % (count(u["commands"]), count(u["tokens"]))
        self.used.setText(t + (F.tr(", примерно %s") % money(u["usd"]) if u["usd"] else "") + ".")
        self.used.setVisible(bool(u["commands"]))
        self.forget.setVisible(self.set.ready or any(self.set.has_key(p) for p in PLACES))
        url = PRICE_URL.get(self.place)
        self.price.setVisible(url is not None)
        if url:
            self.price.setText(
                F.tr("Проверка и каждая команда оплачиваются с вашего счёта. Рядом с моделью — примерная цена одной команды%s. ")
                % (F.tr(" на %s") % AI.PRICES_DATE if self.place == "anthropic" else "")
                + f'<a style="color:{F.T.accent.name()}" href="{url}">{F.tr("Точные цены")}</a>')

    def _fill(self, at: int) -> None:
        self.model.clear()
        for m in self._models:
            self.model.addItem(model_text(m), m.id)
        self.model.setCurrentIndex(at)
        self.model.setVisible(bool(self._models))

    def _say(self, text, code: str | None = None) -> None:
        self.status.setText(F.typo_ru(text))
        self.status.setStyleSheet(f"color:{F.Theme.css(F.T.red if code else F.T.fg_a(0.7))};background:transparent")
        self.status.setVisible(bool(text))
        fix = fix_of(code, self.place) if code else None
        self._fix = fix[1] if fix else ""
        self.fix.setText(fix[0] if fix else "")
        self.fix.setVisible(bool(fix))
        self.get.setVisible(not fix)      # three buttons don't fit in a row

    @staticmethod
    def _open(url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))

    # --- the test
    def run_test(self) -> None:
        self._run += 1
        typed, place, wanted = self.key.text().strip(), self.place, self.model.currentData()
        try:
            base = AI.address(self.addr.text()) if place == "server" else ""
            # a saved key goes only to the server it was saved for
            key = typed or (self.set.key(place) if place != "server" or base == self.set.base else None)
        except AI.AiError as e:
            return self._say(ERRORS[e.code], e.code)
        if not key and place in MONEY_URL:
            self._say(ERRORS["no_key"], "no_key")
            return self.key.setFocus()
        self.test.setEnabled(False)
        self._say("Проверяю…")
        self._login = (place, typed or None, base)

        def work(run=self._run):
            found, model = [], None
            try:
                found = AI.models(place, key, base)
                model = next((m for m in found if m.id == wanted), None) or AI.default_model(place, found)
                got = (found, model, AI.test(place, key, model, base), None)
            except AI.AiError as e:
                got = (found, model, e.usage, e.code)
            except Exception as e:
                print("ai test:", type(e).__name__, flush=True)
                got = (found, model, None, "odd")
            self._emit(run, got)
        threading.Thread(target=work, name="ai-test", daemon=True).start()

    def _emit(self, run, got) -> None:
        try:
            self._came.emit(run, got)
        except RuntimeError:
            pass                                     # the window is gone

    def _show(self, run, got) -> None:
        found, model, usage, code = got
        if run != self._run:
            return
        self.test.setEnabled(True)
        if found:
            self._models = found
            self._fill(found.index(model))
        if code:
            return self._say(ERRORS[code], code)
        place, typed, base = self._login
        try:
            self.set.store(place, model, typed, base)
        except AI.AiError as e:
            return self._say(ERRORS[e.code], e.code)
        self.key.clear()
        if place == "server":
            self.addr.setText(base)
        self._sync()
        self._say("Работает. ИИ включён: теперь в строке панели можно писать сложные команды.")

    def run_forget(self) -> None:
        self._run += 1
        try:
            self.set.forget()
        except AI.AiError as e:
            return self._say(ERRORS[e.code], e.code)
        self._pick(self.place)
        self._say("ИИ выключен, ключи удалены с этого компьютера. Отозвать их совсем можно на странице ключей.")

    def hideEvent(self, e):
        self.key.clear()
        super().hideEvent(e)


def settings_page(win) -> QWidget:
    global S
    import fling_settings
    S = fling_settings
    return AiPage(win)


EN = [
    ("Команды и ИИ", "Commands and AI"),
    ("Простые команды в строке панели работают сразу, без счёта и интернета. ИИ нужен для остальных, например «сделай потемнее "
     "и потише, как в кино».",
     "Simple commands in the panel's command line work at once, with no account and no internet. The AI is for the others, for "
     "example “make it darker and quieter, like in a cinema”."),
    ("Где работает ИИ", "Where the AI runs"),
    (ABOUT["anthropic"], "Claude by Anthropic. It needs a key and money on a Claude Console account: that is a separate account, not "
     "a Claude subscription. Create a key for one workspace (Scope: not Organization), copy it and paste it here."),
    (ABOUT["openrouter"], "A go-between that offers models of many companies. It needs its own key and money on its account. "
     "OpenRouter and the company whose model you choose see the commands."),
    (ABOUT["server"], "A program with an AI that already runs on this computer or in your network: LM Studio, Ollama, llama.cpp, vLLM. Only "
     "it sees the commands. Enter its address; the model has to be able to call tools (tool use). A key is needed only if you turned it on in "
     "the server."),
    ("Свой сервер", "My server"), ("Адрес сервера", "The server's address"), ("Инструкция", "Guide"),
    ("Адрес, например http://127.0.0.1:1234", "The address, for example http://127.0.0.1:1234"),
    (SENT, "What is sent: the command's text, the list of what Flingport can do, and what its actions answer, for example the title of "
     "a film or the TV's name. Not sent: addresses, keys, the log, files and sound. Simple commands (“quieter”, “open youtube”) are "
     "carried out by Flingport itself, and nobody sees them."),
    (USED, "This month: commands — %s, tokens — %s"), (", примерно %s", ", about %s"),
    ("команда ≈ %s", "a command ≈ %s"), ("бесплатно", "free"), ("Модель", "Model"),
    ("Проверка и каждая команда оплачиваются с вашего счёта. Рядом с моделью — примерная цена одной команды%s. ",
     "The test and every command are paid from your account. Next to a model is about what one command costs%s. "),
    (" на %s", " as of %s"), ("Точные цены", "Exact prices"),
    ("Проверить и включить", "Test and turn on"), ("Получить ключ", "Get a key"),
    ("Открыть страницу ключей", "Open the keys page"),
    ("Открыть страницу счёта", "Open the account page"), ("Открыть страницу Flingport", "Open Flingport's page"),
    ("Ключ сохранён. Вставьте новый, чтобы заменить.", "The key is saved. Paste a new one to replace it."),
    ("Ключ, если он включён на сервере", "A key, if the server asks for one"),
    ("Вставьте ключ сюда", "Paste the key here"),
    ("Выключить ИИ и удалить ключи", "Turn the AI off and delete the keys"),
    ("Включено. Эта модель выполняет команды, которых не понял сам Flingport.",
     "On. This model carries out the commands Flingport itself didn't understand."),
    ("Работает. ИИ включён: теперь в строке панели можно писать сложные команды.",
     "It works. The AI is on: you can now type complex commands in the panel's command line."),
    ("ИИ выключен, ключи удалены с этого компьютера. Отозвать их совсем можно на странице ключей.",
     "The AI is off and the keys are deleted from this computer. You can revoke them for good on the keys page."),
    (ERRORS["not_set_up"], "The AI isn't set up."), (ERRORS["no_key"], "Paste a key."),
    (ERRORS["auth"], "The key was refused. Copy the whole of it again; if it has expired or was deleted, create a new one."),
    (ERRORS["money"], "There is no money on the account. Top it up and try again."),
    (ERRORS["limit"], "Your account's monthly spending limit is reached. Raise it or wait for the next month."),
    (ERRORS["forbidden"], "This key isn't allowed to do this. Create a new key with the usual rights."),
    (ERRORS["model"], "This model is gone, or the key doesn't open it. Choose another one."),
    (ERRORS["rejected"], "The model didn't accept the request. Choose another model."),
    (ERRORS["no_tools"], "There is a connection, but this model can't control programs (tool use). Choose another one."),
    (ERRORS["busy"], "Too many requests. Try again in a minute."),
    (ERRORS["down"], "The service is down or overloaded. Try again in a few minutes."),
    (ERRORS["offline"], "No connection to the service. Check the internet and the VPN and try again."),
    (ERRORS["slow"], "The model didn't answer in time. Try again or choose a faster model."),
    (ERRORS["odd"], "The answer made no sense: this happens on a hotel network, behind a VPN, or when another program answers at "
     "this address."),
    (ERRORS["server_off"], "The server doesn't answer at this address. Check the address and the port, and that the server is running. If it is on "
     "another computer, it has to be open to your network."),
    (ERRORS["server_old"], "The server answers but doesn't know /v1/messages requests. Update its program or check the address."),
    (ERRORS["address"], "This doesn't look like a server's address. Example: http://127.0.0.1:1234"),
    (ERRORS["open"], "This server isn't in your home network, and over http the commands and the key could be read on the way. Enter an address "
     "with https://."),
    (ERRORS["no_models"], "The server has no model. Download or load one in it that can call tools (tool use)."),
    (ERRORS["refused"], "The model refused to carry out this command."),
    (ERRORS["cut_off"], "The model's answer was cut off, so it wasn't carried out. Say it shorter."),
    (ERRORS["too_long"], "The command took too many steps and was stopped. Split it into several."),
    (ERRORS["locked"], "The saved key can't be opened: this happens after moving the settings from another computer. Paste the key again."),
    (ERRORS["unsaved"], "The file with the key can't be written or deleted. Check the disk space and the access to the settings folder, "
     "and try again."),
    (ERRORS["missing"], "This installation of Flingport has no AI part. Install Flingport again from its page."),
]
