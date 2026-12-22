# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Widgets on the panel: the cards, their web views and Settings → Mini apps. What a widget is and
what it may do: fling_widgets; its way to the internet: fling_widgetnet.

The web view is the system's, never bundled:
  * Windows: the Microsoft Edge WebView2 runtime (fling_webview2), part of Windows 11;
  * Linux: PyQt6-WebEngine, an optional package.
Nothing is loaded until the panel opens with a widget switched on, and two minutes after the
panel closed the browser processes are gone again. When the engine is missing the card says so
and installs it."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from PyQt6.QtCore import QObject, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QFont
from PyQt6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLineEdit, QMenu, QMessageBox,
                             QPlainTextEdit, QSpinBox, QVBoxLayout, QWidget)

import fling_platform as P
import fling_webview2 as WV2
import fling_widgetdrag as WD
import fling_widgetplaces as WP
import fling_widgetnet as NET
import fling_widgets as W

F = None          # the fling_app module (bind)

NAMES = {"MMM-FlingPortKeys": ("Быстрые кнопки", "Quick keys"),
         "MMM-FlingPortClimate": ("Климат", "Climate"), "MMM-FlingPortAbout": ("Что это за фильм", "What's on"),
         "MMM-FlingPortFavorites": ("Избранное для ТВ", "Favourites for the TV"),
         "MMM-FlingPortNow": ("Сейчас на ТВ", "Now on TV"), "MMM-FlingPortBreak": ("Перерыв", "Break"),
         "MMM-FlingPortVolume": ("Громкость", "Volume"), "weather": ("Погода", "Weather"),
         "MMM-APOD": ("Астрофото дня", "Astronomy picture of the day"), "MMM-SolarPicture": ("Солнце сейчас", "The Sun now"),
         "MMM-WiFiPassword": ("Wi-Fi для гостей", "Wi-Fi for guests"), "MMM-MCHF-Luna": ("Луна сейчас", "The Moon now"),
         "MMM-FlingPortMute": ("Без звука", "Mute"), "MMM-FlingPortChannels": ("Каналы", "Channels"),
         "MMM-FlingPortHome": ("Главный экран", "TV Home"), "MMM-FlingPortBack": ("Назад", "Back"),
         "MMM-FlingPortPlay": ("Пауза / Играть", "Play / Pause"),
         "MMM-FlingPortVolStep": ("Громкость ±", "Volume ±"), "MMM-FlingPortInfo": ("Инфо", "Info"),
         "MMM-FlingPortSource": ("Источник", "Input"), "MMM-FlingPortSleep": ("Таймер сна", "Sleep timer")}
PERMISSION_TEXT = {
    "state": "Видеть, что играет на ТВ, его название и громкость",
    "keys": "Нажимать кнопки пульта",
    "volume": "Менять громкость",
    "launch": "Открывать ссылки на ТВ",
    "climate": "Видеть температуру в комнате",
    "climate.set": "Менять температуру на термостате",
    "sleep": "Выключать ТВ по таймеру",
}
MODULES_URL = "https://modules.magicmirror.builders/"
GUIDE_URL = "https://github.com/orfixe/flingport/blob/main/docs/widgets-guide{}.md"
RELEASES_URL = P.PROJECT_URL + "/releases"
RUNTIME_URL = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"      # Microsoft's small WebView2 installer
KEEP_MS = 120_000                     # the pages stay loaded this long after the panel closed
PING_MS, HUNG_PINGS = 5000, 3         # no answer to three pings in a row: the page hangs

PHRASES = [
    ("Мини-приложения", "Mini apps"), ("На панели", "On the panel"), ("В комплекте с FlingPort", "Included with FlingPort"),
    (PERMISSION_TEXT["state"], "See what plays on the TV, its name and volume"),
    (PERMISSION_TEXT["keys"], "Press remote keys"), (PERMISSION_TEXT["volume"], "Change the volume"),
    (PERMISSION_TEXT["launch"], "Open links on the TV"), (PERMISSION_TEXT["climate"], "See the room temperature"),
    (PERMISSION_TEXT["climate.set"], "Change the temperature on the thermostat"),
    (PERMISSION_TEXT["sleep"], "Turn the TV off on a timer"),
    ("Модули MagicMirror² (zip или папка) во втором окне. FlingPort с проектом не связан.",
     "MagicMirror² modules (zip or folder) in the second window. Not affiliated with the project."),
    ("Мини-приложений пока нет.", "No mini apps yet."),
    ("Встроенные мини-приложения и модули MagicMirror² (zip или папка) — во втором окне панели.",
     "Built-in mini apps and MagicMirror² modules (zip or folder) — in the panel's second window."),
    ("FlingPort с проектом MagicMirror не связан; свои модули можно добавить ниже.",
     "FlingPort is not tied to the MagicMirror project; you can add your own modules below."), ("Найти модули…", "Find modules…"),
    ("Добавить zip…", "Add a zip…"), ("Добавить папку…", "Add a folder…"),
    ("Модуль в zip (*.zip)", "Module in a zip (*.zip)"), ("Папка модуля", "The module's folder"),
    ("Добавить мини-приложение", "Add a mini app"), ("Добавить", "Add"),
    ("Обновить мини-приложение", "Update the mini app"),
    ("Мини-приложение не добавлено", "The mini app was not added"),
    ("Модуль может не работать: ему нужна серверная часть MagicMirror (node_helper.js), а во FlingPort её нет.",
     "The module may not work: it needs MagicMirror's server part (node_helper.js), which FlingPort doesn't have."),
    ("Мини-приложение сможет:", "The mini app will be able to:"),
    ("Доступа к ТВ мини-приложение не просит.", "The mini app asks for no access to the TV."),
    ("Сайты, которые упоминает модуль. Отметьте, куда ему можно подключаться:",
     "Sites the module mentions. Tick the ones it may connect to:"),
    ("Сайты, куда мини-приложению можно подключаться:", "Sites the mini app may connect to:"),
    ("Без отмеченных сайтов у мини-приложения нет доступа в интернет.",
     "With no site ticked the mini app has no internet access."),
    ("Настройки мини-приложения (JSON)", "Mini app settings (JSON)"),
    ("Вставить настройки модуля", "Insert the module's defaults"),
    ("Высота карточки", "Card height"), ("по содержимому", "fits the content"),
    ("Настроить…", "Set up…"), ("Выключить мини-приложение", "Turn the mini app off"), ("Свернуть мини-приложение", "Collapse the mini app"), ("Развернуть мини-приложение", "Expand the mini app"), ("Загрузить мини-приложение заново", "Reload the mini app"),
    ("Хочет подключиться к {h}: разрешить", "Wants to connect to {h}: Allow"),
    ("Удалить мини-приложение «{n}» вместе с его данными?", "Remove the mini app “{n}” and its data?"),
    ("Мини-приложение загружается…", "The mini app is loading…"), ("Запустить снова", "Start again"),
    ("Мини-приложение остановилось.", "The mini app stopped."), ("Мини-приложение перестало отвечать и остановлено.", "The mini app hung and was stopped."),
    ("Не удалось открыть мини-приложение.", "The mini app could not be opened."),
    ("Для мини-приложений нужен Microsoft Edge WebView2, а его нет в системе.",
     "Mini apps need Microsoft Edge WebView2, and this computer doesn't have it."),
    ("Microsoft Edge WebView2 слишком старый для мини-приложений.", "Microsoft Edge WebView2 is too old for mini apps."),
    ("В этой копии FlingPort нет файла WebView2Loader.dll.", "This copy of FlingPort has no WebView2Loader.dll."),
    ("Установить WebView2", "Install WebView2"), ("Устанавливаю WebView2…", "Installing WebView2…"),
    ("Для мини-приложений нужен пакет PyQt6-WebEngine.", "Mini apps need the PyQt6-WebEngine package."),
    ("Устанавливаю PyQt6-WebEngine…", "Installing PyQt6-WebEngine…"),
    ("Мини-приложения появятся после перезапуска FlingPort.", "Mini apps appear after FlingPort restarts."),
    ("Перезапустить FlingPort", "Restart FlingPort"), ("Скачать FlingPort", "Download FlingPort"),
    ("подпись Microsoft не подтвердилась, установка отменена", "Microsoft's signature did not check out, nothing was installed"),
    ("установщик WebView2 не справился", "the WebView2 installer failed"),
    ("не удалось установить пакет {p}: установите его сами", "the package {p} could not be installed: install it yourself"),
    ("Не удалось записать файлы мини-приложения: ", "The mini app's files could not be written: "),
    ("Не удалось прочитать файл: ", "The file could not be read: "),
    ("Мини-приложение слишком большое: архив до 5 МБ, распакованный до 20 МБ и 200 файлов.",
     "The mini app is too big: up to 5 MB zipped, 20 MB unpacked and 200 files."),
    ("Это не zip-архив, или он повреждён.", "This is not a zip file, or it is damaged."),
    ("В архиве опасные пути, мини-приложение не установлено.", "The archive has unsafe paths, the mini app was not installed."),
    ("В архиве есть ссылки на другие файлы, мини-приложение не установлено.",
     "The archive has links to other files, the mini app was not installed."),
    ("В папке есть ссылки на другие файлы, мини-приложение не установлено.",
     "The folder has links to other files, the mini app was not installed."),
    ("В архиве два файла с одним именем, мини-приложение не установлено.",
     "The archive has two files with one name, the mini app was not installed."),
    ("В архиве несколько модулей. Добавляйте их по одному.", "The archive has several modules. Add them one at a time."),
    ("Здесь нет модуля MagicMirror²: нужен файл «Имя.js» с вызовом Module.register(\"Имя\").",
     "There is no MagicMirror² module here: it needs a file Name.js that calls Module.register(\"Name\")."),
    ("Мини-приложение из сетевой папки не устанавливается: скопируйте его на этот компьютер.",
     "A mini app can't be added from a network folder: copy it to this computer."),
    ("Настройки мини-приложения больше 64 КБ.", "The mini app's settings are over 64 KB."),
    ("Ошибка в JSON: строка ", "JSON error: line "), (", символ ", ", column "), ("Ошибка в JSON.", "JSON error."),
    ("Настройки мини-приложения должны быть объектом: { … }.", "The mini app's settings must be an object: { … }."),
    ("Укажите сеть и пароль — гости подключатся по QR-коду.", "Enter the network and password, and guests join by QR code."),
    ("Гости наводят камеру телефона на QR-код и подключаются к Wi-Fi.",
     "Guests point their phone's camera at the QR code and join the Wi-Fi."),
    ("Название сети", "Network name"), ("Сеть без пароля", "The network has no password"),
    ("В пароле Wi-Fi не меньше 8 символов.", "A Wi-Fi password has at least 8 characters."),
    ("Пароль хранится на этом компьютере в настройках мини-приложения и виден на карточке.",
     "The password is kept on this computer, in the mini app's settings, and shows on the card."),
    ("Другие настройки…", "More settings…"),
]


def bind(mod) -> None:
    global F
    if F is not None:
        return
    F = mod
    mod.EN_PHRASES.extend(PHRASES)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


def plain_title(name: str) -> str:
    """A name people can read: "MMM-FlingPortKeys" → "FlingPort Keys", "weather" → "Weather"."""
    m = name[4:] if name[:4].upper() == "MMM-" else name     # the prefix in any case
    m = m.replace("-", " ").replace("_", " ")
    out = []
    for i, ch in enumerate(m):
        if i and ch.isupper() and out and out[-1].islower():
            out.append(" ")
        out.append(ch)
    s = "".join(out)
    for spelled in ("Fling Port", "Flingport"):
        if s.startswith(spelled):
            s = "FlingPort" + s[len(spelled):]
            break
    return (s[:1].upper() + s[1:]) if s else name


def title_of(name: str) -> str:
    found = NAMES.get(name) or NAMES.get(W.name_now(name))    # one added before 0.13.5
    if found:
        ru, en = found
        return en if F.LANG != "ru" else ru
    return plain_title(name)


def catalog_kind(path: str) -> str | None:
    """Catalog `kind` for a bundled folder, or None when missing / unreadable (v1)."""
    name = os.path.basename(path)
    own = name.startswith("MMM-FlingPort")
    catalog = os.path.join(W.assets(), "modules", "own.json" if own else "catalog.json")
    m = next((x for x in W.load_catalog(catalog) if x["module"] == name), None)
    kind = None if m is None else m.get("kind")
    return kind if kind in ("miniapp", "module") else None


def offered(library) -> list[str]:
    """Settings → Mini apps «В комплекте»: the folder of every bundled module that is not installed
    (under any spelling of its name), each once; mini apps first, then the rest."""
    left = [p for p in W.bundled() if library.get(os.path.basename(p)) is None]
    return sorted(left, key=lambda p: catalog_kind(p) != "miniapp")


# ---------------------------------------------------------------- Wi-Fi for guests: what its form reads and writes
# MMM-WiFiPassword (third-party, unchanged) puts `network` and `password` as they are into the QR
# code and onto the card. It comes with a demo network; until the person names their own, the card
# asks for it instead of showing a QR code for a network that is not there.

WIFI = "MMM-WiFiPassword"
WIFI_DEMO = ("Demo-WiFi", "demo-password")             # catalog.json
WIFI_UNSET = ("", "REQUIRED")                          # nothing typed, or what the module itself starts with
_QR_SPECIAL = re.compile(r'([\\;,:"])')                # these carry a backslash inside a Wi-Fi QR code


def is_wifi(name: str) -> bool:
    return W.key_of(name) == W.key_of(WIFI)


def wifi_unset(config: dict) -> bool:
    """No network of the person's own yet: nothing, the module's placeholder, or the untouched demo."""
    n, p = config.get("network"), config.get("password")
    return not isinstance(n, str) or n.strip() in WIFI_UNSET or (n, p) == WIFI_DEMO


def setup_invite(record: dict) -> tuple[str, str] | None:
    """(what to say, the button) for a card that can show nothing true before it is set up."""
    if is_wifi(record["module"]) and wifi_unset(record["config"]):
        return "Укажите сеть и пароль — гости подключатся по QR-коду.", "Настроить…"
    return None


def _qr(s: str) -> str:
    return _QR_SPECIAL.sub(r"\\\1", s)


def _unqr(s: str) -> str:
    return re.sub(r'\\([\\;,:"])', r"\1", s)


def _showable(s: str) -> bool:
    """The card can print it as typed: nothing escaped for the QR code, nothing HTML would eat."""
    return _qr(s) == s and not any(c in s for c in "<>&")


def wifi_values(config: dict) -> tuple[str, str, bool]:
    """(network, password, no password) for the form, as the person typed them."""
    if wifi_unset(config):
        return "", "", False
    p = config.get("password")
    p = _unqr(p) if isinstance(p, str) and p != "REQUIRED" else ""
    return _unqr(config["network"]), p, str(config.get("authType", "")).upper() == "NONE" or not p


def wifi_config(old: dict, network: str, password: str, no_password: bool) -> dict:
    """`old` with the form's answers. Every other setting stays. A name or password the card can't
    print as typed is left off the card; the QR code holds it either way."""
    password = "" if no_password else password
    c = dict(old)
    was = {"network": old.get("network"), "password": old.get("password")}
    c["network"], c["password"] = _qr(network), _qr(password)
    c["authType"] = "NONE" if no_password else old["authType"] if old.get("authType") in ("WPA", "WEP") else "WPA"
    for key, text, flag in (("network", network, "showNetwork"), ("password", password, "showPassword")):
        if not text or not _showable(text):
            c[flag] = False
        elif not (isinstance(was[key], str) and was[key] and _showable(_unqr(was[key]))):
            c.pop(flag, None)                           # it was off only because the old text could not be shown
    return c


def ssid_from_netsh(text: str) -> str:
    """The connected network's name in what `netsh wlan show interfaces` prints ("" when there is none)."""
    m = re.search(r"^[ \t]*SSID[ \t]*:[ \t]?(.*)$", text or "", re.M)
    name = m.group(1).strip() if m else ""
    return "" if "\ufffd" in name or "?" in name or len(name.encode("utf-8")) > 32 else name


def console_text(out: bytes, oem: str = "oem") -> str:
    """What a Windows console program printed into a pipe. netsh of a newer Windows 11 writes UTF-8
    there, an older one the console's own code page: read as that page, a UTF-8 name in Cyrillic
    came out as "╨Ф╨╛╨╝" and was offered as the network's name. Text of the old page with
    anything but Latin in it is not valid UTF-8, so UTF-8 is tried first."""
    try:
        return out.decode("utf-8")
    except UnicodeDecodeError:
        return out.decode(oem, "replace")


def current_ssid() -> str:
    """The name of the Wi-Fi this computer is on, to save typing; "" when it can't be told. Only the
    name: no saved password is read, here or anywhere, and nothing needs administrator rights."""
    try:
        if P.IS_WIN:
            out = P.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, timeout=3).stdout
            return ssid_from_netsh(console_text(out))
        if shutil.which("iwgetid"):
            out = P.run(["iwgetid", "-r"], capture_output=True, timeout=3).stdout
            return ssid_from_netsh("SSID: " + out.decode("utf-8", "replace").strip())
    except (OSError, subprocess.SubprocessError, LookupError):
        pass
    return ""


# The bridge of mm-runtime: __flingportCall(method, json) -> Promise<json>. A module may overwrite or
# call any of this: it only carries text, fling_widgets.Api decides.
def bridge_script(send: str) -> str:
    # WebRTC is no part of the API, and its UDP would pass by the proxy (the switches stop that too)
    return ("(()=>{for(const k of ['RTCPeerConnection','webkitRTCPeerConnection','RTCDataChannel','WebTransport'])"
            "try{Object.defineProperty(window,k,{value:undefined,writable:false,configurable:false})}catch(e){}"
            "if(window!==window.top)return;const w=new Map();let n=0;const send=%s;"
            "globalThis.__flingportCall=(m,a)=>new Promise((ok,no)=>{const i=++n;w.set(i,[ok,no]);"
            "try{send(JSON.stringify([i,String(m),String(a)]))}catch(e){w.delete(i);no(e)}});"
            "globalThis.__flingportReply=(i,v,e)=>{const p=w.get(i);if(!p)return;w.delete(i);"
            "e?p[1](Object.assign(new Error(e),{code:e})):p[0](v)}})()" % send)


# ---------------------------------------------------------------- engines

class Engine(QObject):
    """What both web views share: the proxy with the hosts of the widgets that are on."""

    def __init__(self, library):
        super().__init__()
        self.library = library
        self._hosts: frozenset = frozenset()          # read on the proxy's threads
        self.proxy = None
        library.listeners.append(self._refresh)
        self._refresh()

    def _refresh(self):
        self._hosts = frozenset(h for r in self.library.records if r["enabled"] for h in r["hosts"])

    def start_proxy(self) -> int:
        if self.proxy is None:
            self.proxy = NET.Proxy(lambda h: h in self._hosts)
        return self.proxy.port

    def problem(self) -> tuple[str, str, object] | None:
        """(text, button, what the button does) when there is no engine to show widgets with."""
        return None

    def make_view(self, page: "Page") -> QWidget:
        raise NotImplementedError

    def idle(self) -> None:
        """No pages are left: give the memory back."""


class Page:
    """One widget's page as its web view sees it; the Card behind it decides."""

    def __init__(self, card: "Card", record: dict, folder: str):
        self.card, self.record, self.folder = card, record, folder
        self.url = W.origin(record["module"]) + "/index.html"

    def request(self, url: str, method: str):
        got = W.respond(self.record, self.folder, url, method)
        if got is W.NO:
            self.card.refused(url)
        return got


class WebView2Engine(Engine):
    """Windows. One environment (= one browser process); a view per widget, each in-private."""

    def __init__(self, library):
        super().__init__(library)
        self.env = self._env_new = None
        self._making = False
        self._wait: list = []
        self._tries = 0
        self.extra_args: list[str] = []               # tests

    def problem(self):
        if not WV2.loader_path():
            return ("В этой копии FlingPort нет файла WebView2Loader.dll.", "Скачать FlingPort",
                    lambda: QDesktopServices.openUrl(QUrl(RELEASES_URL)))
        v = WV2.version()
        if v is None or F.fling_tools.parse_version(v) < F.fling_tools.parse_version(WV2.MIN_VERSION):
            return ("Для мини-приложений нужен Microsoft Edge WebView2, а его нет в системе." if v is None else
                    "Microsoft Edge WebView2 слишком старый для мини-приложений.", "Установить WebView2",
                    lambda: install_job("webview2", install_runtime))
        return None

    def with_env(self, fn) -> None:
        """fn(environment, error)"""
        if self.env is not None:
            fn(self.env, None)
            return
        self._wait.append(fn)
        if not self._making:
            self._tries = 0
            self._make()

    def _make(self):
        args = [f'"{a}"' if " " in a else a for a in NET.browser_args(self.start_proxy()) + self.extra_args]
        self._making = True
        try:
            # _made may come before the constructor returns: the flag is its business alone
            self._env_new = WV2.Environment(os.path.join(self.library.root, "web"), " ".join(args), F.LANG, self._made)
        except (OSError, WV2.WebViewError) as e:
            self._made(None, e)

    def _made(self, env, error):
        # the browser of the FlingPort before this one (a restart) may still be closing: its folder
        # is locked to its settings until then
        if error is not None and getattr(error, "hr", 0) == WV2.HR_INVALID_STATE and self._tries < 10:
            self._tries += 1
            QTimer.singleShot(800, self._make)
            return
        if error is None:
            self.env = env
        self._making = False
        wait, self._wait = self._wait, []
        for fn in wait:
            fn(self.env, error)

    def make_view(self, page):
        return WebView2Widget(self, page)

    def idle(self):
        if self.env is not None:
            self._env_new = None
            self.env.close()                          # without views and environment the browser exits
            self.env = None


class WebView2Widget(QWidget):
    """The native child window the page is drawn in."""

    def __init__(self, engine: WebView2Engine, page: Page):
        super().__init__()
        self.engine, self.page = engine, page
        self.view = None
        self.gone = False
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def start(self):
        self.engine.with_env(self._env)

    def _env(self, env, error):
        if self.gone:
            return
        if error is None:
            try:
                name = "w" + W.origin(self.page.record["module"])[9:33]
                self.view = WV2.View(env, int(self.winId()), name,
                                     bridge_script("s=>chrome.webview.postMessage(s)"), self)
                return
            except (OSError, WV2.WebViewError) as e:
                error = e
        self.view_ready(error)

    # --- fling_webview2.View's host
    def view_ready(self, error):
        if self.gone:
            return
        if error is not None:
            print("widget:", self.page.record["module"], error, flush=True)
            if getattr(error, "hr", None) is not None and self.engine.env is not None:
                self.engine.env = None                # its browser may be gone: a new one next time
            self.page.card.failed("open")
            return
        self._fit()
        self.view.navigate(self.page.url)

    def view_request(self, url, method):
        got = self.page.request(url, method)
        return got and (got[0], got[1], "\r\n".join(f"{k}: {v}" for k, v in got[2].items()), got[3])

    def view_navigates(self, url):
        return url == self.page.url

    def view_message(self, text, source):
        if not source.startswith(W.origin(self.page.record["module"]) + "/"):
            return
        self.page.card.message(json.loads(text))

    def view_loaded(self, ok):
        self.page.card.loaded(ok)

    def view_failed(self, kind):
        if kind == WV2.FAIL_BROWSER:
            self.engine.env = None
        if kind in (WV2.FAIL_BROWSER, WV2.FAIL_RENDERER, WV2.FAIL_HUNG):
            # not from inside the browser's own callback
            QTimer.singleShot(0, lambda: self.gone or self.page.card.failed("hung" if kind == WV2.FAIL_HUNG else "crash"))

    def view_key(self, vk):
        if vk == 0x1B:                                # Esc closes the panel, as anywhere on it
            QTimer.singleShot(0, self.page.card.escape)
            return True
        return False

    # --- the card
    def run(self, js, done=None):
        if self.view is not None and not self.gone:
            try:
                self.view.run(js, done)
            except WV2.WebViewError as e:
                print("widget:", e, flush=True)

    def stop(self):
        self.gone = True
        if self.view is not None:
            self.view.close()
            self.view = None

    def _fit(self):
        if self.view is not None:
            k = self.devicePixelRatioF()
            self.view.place(round(self.width() * k), round(self.height() * k), k)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def showEvent(self, e):
        super().showEvent(e)
        self._fit()
        if self.view is not None:
            self.view.show(True)

    def hideEvent(self, e):
        super().hideEvent(e)
        if self.view is not None:
            self.view.show(False)


class QtEngine(Engine):
    """Linux: PyQt6-WebEngine. Its scheme and switches must be set before QApplication exists
    (before_app), so a first widget needs one restart of FlingPort."""

    SCHEME = "flingport-widget"
    ready = False                                     # before_app() did its part

    def problem(self):
        if type(self).ready:
            return None
        import importlib.util
        if importlib.util.find_spec("PyQt6.QtWebEngineCore") is None:
            return ("Для мини-приложений нужен пакет PyQt6-WebEngine.", "Установить",
                    lambda: install_job("qtwebengine", install_qtwebengine))
        return "Мини-приложения появятся после перезапуска FlingPort.", "Перезапустить FlingPort", F.restart_ui

    _proxy = None

    def start_proxy(self):
        """The proxy was started before this engine knew the widgets (the switches need its port)."""
        if self.proxy is None:
            self.proxy = type(self)._proxy
            self.proxy.allowed = lambda h: h in self._hosts
        return self.proxy.port

    def make_view(self, page):
        self.start_proxy()
        import fling_widgetqt
        return fling_widgetqt.make_view(self, page)


def before_app(root: str | None = None) -> None:
    """main(), before QApplication: Linux only, and only with a widget switched on."""
    if P.IS_WIN or P.IS_MAC or not any(r["enabled"] for r in W.Library(root).records):
        return
    prepare_qt()


def prepare_qt(extra_args=()) -> bool:
    """QtWebEngine's part that must come before QApplication."""
    try:
        import fling_widgetqt
        from PyQt6 import QtWebEngineWidgets  # noqa: F401
    except ImportError as e:
        print("widgets:", e, flush=True)
        return False
    QtEngine._proxy = NET.Proxy(lambda h: False)
    fling_widgetqt.setup(QtEngine.SCHEME, NET.browser_args(QtEngine._proxy.port) + list(extra_args))
    QtEngine.ready = True
    return True


def make_engine(library) -> Engine:
    return (WebView2Engine if P.IS_WIN else QtEngine)(library)


# ---------------------------------------------------------------- installing the engine

def install_job(key: str, worker):
    """On the Tools job board (progress, one at a time); the cards watch it."""
    F.fling_tools.start(key, worker=worker)


def microsoft_signed(exe: str) -> bool:
    """A valid Authenticode signature by Microsoft Corporation."""
    ps = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    cmd = "$s = Get-AuthenticodeSignature -LiteralPath $env:FLING_FILE; \"$($s.Status)|$($s.SignerCertificate.Subject)\""
    env = {k: v for k, v in os.environ.items() if k.lower() != "psmodulepath"}     # PowerShell 7's modules break 5.1
    r = P.run([ps, "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True, timeout=60,
              env={**env, "FLING_FILE": exe})
    status, _, subject = (r.stdout or "").strip().partition("|")
    return status == "Valid" and re.search(r"(^|, )O=Microsoft Corporation(,|$)", subject) is not None


def install_runtime(job) -> str:
    """Microsoft's own WebView2 installer, for this user; it downloads the runtime itself."""
    T = F.fling_tools
    T.step(job, "meta")
    rel = T.Release("", RUNTIME_URL, "MicrosoftEdgeWebview2Setup.exe", trust="signer")
    part, _ = T._download(rel, job)
    exe = part[:-len(".part")]
    os.replace(part, exe)
    try:
        T.step(job, "verify")
        if not microsoft_signed(exe):
            raise T.ToolError("подпись Microsoft не подтвердилась, установка отменена")
        T.step(job, "test")
        P.run([exe, "/silent", "/install"], timeout=900)
    except subprocess.TimeoutExpired:
        pass
    finally:
        for f in (exe, part + ".json"):
            try:
                os.remove(f)
            except OSError:
                pass
    v = WV2.version()
    if not v:
        raise T.ToolError("установщик WebView2 не справился")
    job.message = ""
    return v


LINUX_PACKAGES = (("apt-get", "python3-pyqt6.qtwebengine", ("install", "-y")),
                  ("pacman", "python-pyqt6-webengine", ("-S", "--needed", "--noconfirm")),
                  ("dnf", "python3-pyqt6-webengine", ("install", "-y")),
                  ("zypper", "python3-PyQt6-WebEngine", ("--non-interactive", "install")))


def qtwebengine_command(which, pyqt_file: str, prefix: str, qt_version: str) -> tuple[list[str] | None, str]:
    """(command, package). The web engine must match the PyQt6 in use: from PyPI beside a PyPI
    PyQt6 in FlingPort's own venv, from the distribution beside the distribution's."""
    if os.path.realpath(pyqt_file).startswith(os.path.realpath(prefix) + os.sep):
        pkg = "PyQt6-WebEngine==" + ".".join(qt_version.split(".")[:2]) + ".*"
        uv = which("uv") or os.path.join(P.HOME, ".local", "bin", "uv")
        return [uv, "pip", "install", "--python", sys.executable, pkg], pkg
    for pm, pkg, args in LINUX_PACKAGES:
        if which(pm):
            return (["pkexec", pm, *args, pkg] if which("pkexec") else None), pkg
    return None, "PyQt6-WebEngine"


def install_qtwebengine(job) -> str:
    import importlib
    import shutil
    import PyQt6
    from PyQt6.QtCore import PYQT_VERSION_STR
    T = F.fling_tools
    cmd, pkg = qtwebengine_command(shutil.which, PyQt6.__file__ or "", sys.prefix, PYQT_VERSION_STR)
    T.step(job, "download")
    ok = cmd is not None and P.run(cmd, timeout=1800).returncode == 0
    importlib.invalidate_caches()
    if not ok or importlib.util.find_spec("PyQt6.QtWebEngineCore") is None:
        raise T.ToolError(F.tr("не удалось установить пакет {p}: установите его сами").replace("{p}", pkg))
    job.message = ""
    return ""


# ---------------------------------------------------------------- what the API does

class AppLink:
    """fling_widgets.Api's `app` for one card."""

    def __init__(self, state, card):
        self.s, self.card = state, card

    def look(self) -> dict:
        theme = {"dark": bool(F.T.dark), "accent": F.T.accent.name()}
        if not F.T.dark:
            theme["surface"] = card_bg()             # the page and its card are one surface
        return {"lang": F.LANG, "theme": theme, "motion": bool(F.motion())}

    def state(self) -> dict:
        s = self.s
        st = s.status or {}
        known = s.has_media and not s.cast_stuck
        vol = F.tv_volume_known(s)
        return {"tv": {"name": F.TA.clean_name(s.device["name"]) if s.device else None,
                       "online": tv_online(s)},
                "app": F.app_name(s.tv_app) or st.get("app"), "title": st.get("title") if known else None,
                "playing": bool(s.is_playing),
                "volume": 100 * vol["level"] / vol["max"] if vol
                # a TV driven directly tells no level: s.volume is then the 50 FlingPort starts with, not the TV's
                else s.volume if s.device and not F.volume_asked(s) and not F.SV.is_sv(s.device) else None,
                **self.look()}

    def key(self, name):
        if not s_ready(self.s):
            raise W.ApiError("unavailable")
        self.s.tv_key(F.R.K[name])

    def volume(self, v):
        s = self.s
        if not s.device:
            raise W.ApiError("unavailable")
        F.set_loudness(s, v)

    def launch(self, url):
        s = self.s
        if F.SV.is_sv(s.device) or (s.ip and s.adb_ok()):
            F.R.controller(s).launch({"link": url, "name": QUrl(url).host()})
        elif s.ip and s.tv_paired:
            s.tv_launch(url)
        else:
            raise W.ApiError("unavailable")

    def sleep(self) -> dict:
        """The panel's sleep timer (fling_remote.Remote): the menu, its row and the cards show one."""
        rx = F.R.controller(self.s)
        left = rx.sleep_left
        return {"until": None if left is None else (time.time() + left) * 1000,
                "fired": left is None and rx.sleep_done is not None and rx.sleep_done == self.s.ip}

    def set_sleep(self, minutes: int):
        if minutes and not self.s.ip:
            raise W.ApiError("unavailable")
        F.R.controller(self.s).set_sleep(minutes or None, quiet=True)    # the card says it itself

    def resize(self, h):
        self.card.set_height(h)

    def blocked(self, host):
        self.card.add_blocked(host)

    def later(self, fn, done):
        emit = self.s.bridge.call.emit

        def run():
            try:
                r, e = fn(), None
            except Exception as ex:
                r, e = None, ex
            emit(lambda: done(r, e))
        _WORKERS.submit(run)


_WORKERS = ThreadPoolExecutor(max_workers=3, thread_name_prefix="widget")


def card_bg() -> str:
    """A widget card's colour, the page's too: the runtime's dark one, the cards' surface in light."""
    return "#1d1c20" if F.T.dark else F.T.surface1.name()


def tv_online(s) -> bool:
    """`state.tv.online` for the mini apps. The dot's own check comes every 25 s with the panel
    closed; a Samsung's, an LG's or a Panasonic's link that is up says "on" before it (the link
    is a lasting one, and each change of it is a `changed`, so the cards hear at once). Not for
    a Samsung FlingPort has just turned off: it takes the link from its standby."""
    d = s.device
    if not d:
        return False
    if s.tv_status(d) is True:
        return True
    return bool(F.SV.is_sv(d) and d.get("kind") in ("samsung", "webos", "viera") and s.sv.ready
                and not s.sv.off_lately(d["ip"]))


def s_ready(s) -> bool:
    return bool(s.device and s.remote_ready)


# ---------------------------------------------------------------- a card

class Card(QFrame):
    """One widget: its name, a ⋯ menu, and the page (or what is wrong and the button that fixes it)."""

    def __init__(self, cards: "Cards", record: dict):
        super().__init__()
        T = F.T
        self.cards, self.record = cards, record
        self.view = None
        self.api = None
        self.blocked: list[str] = []
        self.problem = None                           # why there is no page: "open" | "crash" | "hung" | "engine"
        self._pings = 0
        self.setObjectName("wcard")
        # the runtime's own background (mm-runtime, flingport.js): the page and its frame are one card
        self.setStyleSheet(f"QFrame#wcard{{background:{card_bg()};border-radius:{F.CARD_R}px}}")
        v = QVBoxLayout(self); v.setContentsMargins(8, 4, 8, 8); v.setSpacing(2)
        head = QHBoxLayout(); head.setContentsMargins(4, 0, 0, 0); head.setSpacing(4)
        self.title = F.OneLine(10.5, T.fg_a(0.6), QFont.Weight.DemiBold)
        self.title.setText(title_of(record["module"]))
        head.addWidget(self.title, 1)
        self.grip = WD.make_grip(self)
        head.addWidget(self.grip)
        self.more = F.IconBtn("more", "", self._menu)
        head.addWidget(self.more)
        v.addLayout(head)
        self.box = QVBoxLayout(); self.box.setContentsMargins(0, 0, 0, 0)
        v.addLayout(self.box)
        self.say = QWidget()
        sl = QVBoxLayout(self.say); sl.setContentsMargins(4, 4, 4, 4); sl.setSpacing(6)
        self.say_text = F.plain(F.label("", 11, T.fg_a(0.75), wrap=True))
        sl.addWidget(self.say_text)
        self.say_btn = F.small_button("Запустить снова", self._fix)
        sl.addWidget(self.say_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.say.hide()
        v.addWidget(self.say)
        self._fix_fn = None
        self._paint_more()

    def start(self):
        """Load the page, or say what is missing."""
        if self.view is not None or self.problem in ("crash", "hung", "open"):
            return
        wrong = self.cards.engine_problem()
        if wrong:
            self.problem = "engine"
            self._say(*wrong)
            return
        ask = setup_invite(self.record)
        if ask:                                       # nothing true to show yet: ask, in the card's place
            self.problem = "setup"
            self._say(*ask, lambda: self.cards.open_setup(self.record["module"]))
            return
        self.problem = None
        self.say.hide()
        lib = self.cards.library
        self.api = W.Api(self.record, W.Store(lib.store_file(self.record["module"])), AppLink(self.cards.state, self))
        self._pings, self._there = 0, False
        self._look = self._state = self._climate = self._sleep = None
        self.view = self.cards.engine.make_view(Page(self, self.record, lib.folder(self.record["module"])))
        self.view.setFixedHeight(self.record["height"] or 80)
        self.box.addWidget(self.view)
        self.view.setVisible(not self.folded())
        self.view.start()

    def stop(self):
        view, self.view, self.api = self.view, None, None
        if view is not None:
            view.stop()
            self.box.removeWidget(view)
            view.hide()
            view.deleteLater()

    def restart(self):
        self.stop()
        self.problem = None
        self.blocked = []
        self._paint_more()
        self.start()

    def failed(self, why: str):
        if self.view is None:
            return
        self.stop()
        self.problem = why
        self._say({"hung": "Мини-приложение перестало отвечать и остановлено.", "open": "Не удалось открыть мини-приложение."}.get(
            why, "Мини-приложение остановилось."), "Запустить снова", self.restart)

    def _say(self, text, button, fn):
        self._fix_fn = fn
        self.say_text.setText(text)
        self.say_btn.setText(button)
        self.say.show()

    def _fix(self):
        if self._fix_fn:
            self._fix_fn()

    def loaded(self, ok: bool):
        """The page has come, or can't. Later failures are navigations we refused: the page is still there."""
        self._there = self._there or ok
        if not self._there:
            QTimer.singleShot(0, lambda: self.failed("open"))

    def escape(self):
        self.cards.escape()

    # --- the page talks
    def message(self, msg):
        """[id, method, json] as text, from the page: anything may be in it."""
        if not isinstance(msg, str) or len(msg) > 2 * W.MAX_CALL:
            return
        try:
            i, method, args = json.loads(msg)
            if type(i) is not int or self.api is None:
                return
        except (TypeError, ValueError, RecursionError):
            return
        view = self.view

        def reply(value, code):
            if view is self.view and view is not None:
                view.run(f"globalThis.__flingportReply&&__flingportReply({i},{json.dumps(json.dumps(value))},"
                         f"{json.dumps(code)})")
        self.api.call(method, args, reply)

    def tell(self, event: str, data):
        """An event for the page."""
        if self.view is not None:
            self.view.run("globalThis.__flingportEvent&&__flingportEvent("
                          f"{json.dumps(event)},{json.dumps(json.dumps(data))})")

    def push(self):
        """What changed since the last time: the theme for everyone, the TV for who may see it."""
        if self.view is None or self.api is None:
            return
        look = self.api.app.look()
        if look != self._look:
            if self._look is not None:
                self.tell("theme", look)
            self._look = look
        if "state" in self.record["permissions"]:
            st = W.public_state(self.api.app.state())
            if st != self._state:
                self._state = st
                self.tell("state", st)
        if "sleep" in self.record["permissions"]:
            sl = W.sleep_data(self.api.app.sleep())
            if W.sleep_moved(self._sleep, sl):
                self._sleep = sl
                self.tell("sleep", sl)

    def push_climate(self):
        if self.view is not None and "climate" in self.record["permissions"]:
            self.tell("climate", W.climate_data(self.record))

    def ping(self):
        if self.view is None:
            return
        self._pings += 1
        if self._pings > HUNG_PINGS:
            self.failed("hung")
            return
        self.view.run("1", lambda _: setattr(self, "_pings", 0))

    def set_height(self, h: int):
        if self.view is not None and self.view.height() != h:
            self.view.setFixedHeight(h)

    # --- hosts and the menu
    def refused(self, url: str):
        host = QUrl(url).host()
        if url.startswith("https://") and W.good_host(host):
            self.add_blocked(host)

    def add_blocked(self, host: str):
        if host not in self.blocked and len(self.blocked) < 8 and host not in self.record["hosts"]:
            self.blocked.append(host)
            print(f"widget: {self.record['module']} wants {host}", flush=True)
            self._paint_more()

    def _paint_more(self):
        T = F.T
        want = bool(self.blocked)
        self.more.set_icon("more", T.accent if want else None, T.acc_a(0.16) if want else None)
        self.more.setToolTip(F.tr("Хочет подключиться к {h}: разрешить").replace("{h}", self.blocked[0]) if want else "")

    def menu(self) -> QMenu:
        m = QMenu(self)
        name, lib = self.record["module"], self.cards.library
        for h in self.blocked:
            m.addAction(F.tr("Хочет подключиться к {h}: разрешить").replace("{h}", h),
                        lambda h=h: lib.update(name, hosts=[*self.record["hosts"], h]))
        if self.blocked:
            m.addSeparator()
        m.addAction("Развернуть мини-приложение" if self.folded() else "Свернуть мини-приложение", self.fold)
        m.addAction("Загрузить мини-приложение заново", self.restart)
        m.addAction("Настроить…", lambda: self.cards.open_setup(name))
        m.addAction("Выключить мини-приложение", lambda: lib.update(name, enabled=False))
        m.addSeparator()
        c = self.cards
        if c.in_panel(name):
            m.addAction("Вернуть во второе окно", lambda: c.to_side(name))
        elif c.panel is not None:
            m.addAction("Перенести в панель", lambda: c.to_panel(name, "bottom"))
        for text, d in (("Выше", -1), ("Ниже", 1)):
            a = m.addAction(text, lambda d=d: c.step(name, d))
            a.setEnabled(c.can_step(name, d))
        return m

    def _menu(self):
        self.menu().exec(self.more.mapToGlobal(self.more.rect().bottomLeft()))

    # --- folded to its title
    def _conf(self) -> dict:
        return getattr(self.cards.state, "conf", None) or {}

    def folded(self) -> bool:
        return self.record["module"] in self._conf().get("widgets_min", ())

    def fold(self):
        conf, name = self._conf(), self.record["module"]
        was = [n for n in conf.get("widgets_min", ()) if n != name]
        conf["widgets_min"] = was if self.folded() else [*was, name]
        F.save_conf(conf)
        if self.view is not None:
            self.view.setVisible(not self.folded())


class Cards(QWidget):
    """The widgets' place on the panel. Empty and free of cost until the first one is added."""

    def __init__(self, state, panel=None, library=None, engine=None):
        super().__init__()
        self.state, self.panel = state, panel
        self.library = library or W.Library()
        self.engine = engine                          # made with the first card
        self.cards: dict[str, Card] = {}
        self.places = WP.Places.load(getattr(state, "conf", None) or {})
        self.open = False
        self.lay = QVBoxLayout(self); self.lay.setContentsMargins(10, 6, 10, 6); self.lay.setSpacing(6)
        self._push = QTimer(self, singleShot=True, interval=250)
        self._push.timeout.connect(self.push)
        self._ping = QTimer(self, interval=PING_MS)
        self._ping.timeout.connect(lambda: [c.ping() for c in list(self.cards.values())])
        self._rest = QTimer(self, singleShot=True, interval=KEEP_MS)
        self._rest.timeout.connect(self.unload)
        self._job = QTimer(self, interval=500)
        self._job.timeout.connect(self._watch_job)
        self._climate_open = None
        state.changed.connect(self.changed)
        self.library.listeners.append(self.sync)
        ALL.append(self)
        self.sync()

    def any(self) -> bool:
        return bool(self.cards)

    def engine_problem(self):
        if self.engine is None:
            self.engine = make_engine(self.library)
        wrong = self.engine.problem()
        if wrong is None:
            return None
        key = "webview2" if P.IS_WIN else "qtwebengine"
        j = F.fling_tools.job(key)
        if j is not None and j.state == "run":
            self._job.start()
            return ("Устанавливаю WebView2…" if P.IS_WIN else "Устанавливаю PyQt6-WebEngine…"), "Отмена", j.cancel.set
        text, button, fn = wrong
        if j is not None and j.state == "error" and j.message:
            text = F.tr(text) + " " + F.tr(j.message[:1].upper() + j.message[1:]) + "."

        def go():
            fn()
            self._recheck()
        return text, button, go

    def _recheck(self):
        for c in self.cards.values():
            if c.problem == "engine":
                c.start()

    def _watch_job(self):
        j = F.fling_tools.job("webview2" if P.IS_WIN else "qtwebengine")
        if j is None or j.state != "run":
            self._job.stop()
            self._recheck()

    # --- the records → cards
    def _follow_names(self):
        """A module installed again in other letter case (FlingPort's own were renamed after 0.13.4)
        is the same widget: its place in the panel and its fold go to the name it has now."""
        now = {W.key_of(r["module"]): r["module"] for r in self.library.records}

        def fix(n):
            return now.get(W.key_of(n), n) if isinstance(n, str) else n
        conf = getattr(self.state, "conf", None)
        was = conf.get("widgets_min") if isinstance(conf, dict) else None
        folds = list(dict.fromkeys(fix(n) for n in was)) if isinstance(was, list) else was
        places = [{"id": fix(e["id"]), "slot": e["slot"]} for e in self.places.entries]
        if folds == was and places == self.places.entries:
            return
        self.places = WP.Places(places)
        if isinstance(conf, dict):
            if folds != was:
                conf["widgets_min"] = folds
            self._store()

    def sync(self):
        self._follow_names()
        on = {r["module"]: r for r in self.library.records if r["enabled"]}
        for name in [n for n in self.cards if n not in on or on[n] is not self.cards[n].record]:
            c = self.cards.pop(name)                  # gone, off, or changed: changed ones start afresh
            WD.card_gone(c)
            c.stop()
            self.lay.removeWidget(c)
            c.hide()
            c.deleteLater()
        for name, r in on.items():
            if name not in self.cards:
                self.cards[name] = Card(self, r)
            self.cards[name].show()
        if self.places.keep_only(on) and isinstance(getattr(self.state, "conf", None), dict):
            self._store()
        self.place()
        if self.open:
            for c in self.cards.values():
                c.start()
        self._eval()
        self._providers()
        if not on and self.engine is not None:
            self.engine.idle()

    want = True                                       # the panel has room for widgets (not compact, no setup)

    def show_if(self, want: bool):
        self.want = want
        self.setVisible(bool(want and self.side_names()) or WD.active())
        for h in self._hosts().values():
            h.refresh(want)
        self._eval()

    # --- where each card stands: the second window, or a place in the panel (fling_widgetplaces)
    def _hosts(self) -> dict:
        return getattr(self.panel, "slot_hosts", None) or {}

    def in_panel(self, name: str) -> bool:
        return bool(self._hosts()) and name in self.places

    def side_names(self) -> list[str]:
        return [r["module"] for r in self.library.records if r["module"] in self.cards and not self.in_panel(r["module"])]

    def _on_screen(self) -> set:
        return self.panel.slots_on_screen() if self._hosts() else set()

    def place(self):
        """Each card into its place; one that changes windows loads its page again there."""
        if WD.active():
            return
        hosts = self._hosts()
        moves = []
        if hosts:
            for slot, ids in self.places.shown(self._on_screen()).items():
                for i, name in enumerate(n for n in ids if n in self.cards):
                    moves.append((self.cards[name], hosts[slot].lay, i))
        for i, name in enumerate(self.side_names()):
            moves.append((self.cards[name], self.lay, i))
        for c, lay, i in moves:
            if lay.indexOf(c) == i:
                continue
            was = c.window()
            lay.insertWidget(i, c)
            c.show()
            if c.window() is not was and c.view is not None:
                c.stop()
                if self.open:
                    c.start()
        self.setVisible(bool(self.want and self.side_names()))
        for h in hosts.values():
            h.refresh(self.want)

    def _store(self):
        self.places.save(self.state.conf)
        F.save_conf(self.state.conf)

    def to_panel(self, name: str, slot: str = "bottom", before: str | None = None, place=True):
        self.places.place(name, slot, before)
        self._store()
        if place:
            self.place()
        self._eval()

    def to_side(self, name: str, before: str | None = None, last=False, place=True):
        """Back to the second window: before `before` there (or `last`), else where it was."""
        self.places.remove(name)
        self._store()
        if before is not None or last:
            self.library.put_before(name, before)       # its listeners place the cards
        elif place:
            self.place()

    def _side_step(self, name, d):
        side = self.side_names()
        i = side.index(name) if name in side else -1
        j = i + d
        if i < 0 or not 0 <= j < len(side):
            return None
        rest = [n for n in side if n != name]
        return rest[j] if j < len(rest) else ""

    def can_step(self, name: str, d: int) -> bool:
        if self.in_panel(name):
            trial = WP.Places(self.places.entries)
            return trial.step(name, d, self._on_screen(), set(self.cards))
        return self._side_step(name, d) is not None

    def step(self, name: str, d: int):
        """⋯ → Up / Down."""
        if self.in_panel(name):
            if self.places.step(name, d, self._on_screen(), set(self.cards)):
                self._store()
                self.place()
            return
        to = self._side_step(name, d)
        if to is not None:
            self.library.put_before(name, to or None)

    def _eval(self):
        """The pages run while the cards are on screen: in the second window, or in the panel."""
        p = self.panel
        on = self.isVisible() or bool(p is not None and p.isVisible() and any(self.in_panel(n) for n in self.cards))
        if on and not self.open:
            self._opened()
        elif not on and self.open:
            self._closed()

    def reload(self, name: str):
        c = self.cards.get(name)
        if c:
            c.restart()

    # --- the panel
    def showEvent(self, e):
        super().showEvent(e)
        self._eval()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._eval()

    def _opened(self):
        self.open = True
        self._rest.stop()
        self._ping.start()
        for c in self.cards.values():
            c._pings = 0
            c.start()
            c.tell("visible", {"visible": True})
        self.push()
        self._providers()

    def _closed(self):
        self.open = False
        self._ping.stop()
        self._rest.start()
        for c in self.cards.values():
            c.tell("visible", {"visible": False})
        self._providers()

    def stop_views(self):
        """Before the cards move to another window: they load again when shown there."""
        self.open = False
        self._ping.stop()
        for c in self.cards.values():
            c.stop()

    def unload(self):
        """The panel has been closed for a while: no browser processes stay behind."""
        if self.open:
            return
        for c in self.cards.values():
            c.stop()
        if self.engine is not None:
            self.engine.idle()

    def close_all(self):
        self.open = False
        for c in self.cards.values():
            c.stop()
        if self.engine is not None:
            self.engine.idle()

    def _providers(self):
        p = W.provider("climate")
        want = p if self.open and any("climate" in c.record["permissions"] for c in self.cards.values()) else None
        if want is not self._climate_open:
            old, self._climate_open = self._climate_open, want
            for q, what in ((old, "closed"), (want, "opened")):
                if q is not None:
                    getattr(q, what)()

    def changed(self):
        if self.open and self.cards and not self._push.isActive():
            self._push.start()

    def push(self):
        for c in list(self.cards.values()):
            c.push()

    def escape(self):
        if self.panel is not None:
            self.panel._escape()

    def open_setup(self, name):
        F.open_settings(self.panel, "widgets")
        page = getattr(getattr(self.panel, "_settings", None), "pages", {}).get("widgets")
        if page is not None:
            page.setup(name)


ALL: list[Cards] = []


def provider_changed(namespace: str) -> None:
    """New data from a provider (fling_widgets.register_provider): tell the widgets. Any thread."""
    if namespace == "climate":
        for cards in list(ALL):
            cards.state.bridge.call.emit(lambda cards=cards: [c.push_climate() for c in list(cards.cards.values())]
                                         if cards.open else None)


# ---------------------------------------------------------------- Settings → Mini apps

def _check(text, on):
    b = QCheckBox(F.tr(text))
    b.setFont(F.font(12))
    c, T = F.Theme.css, F.T                    # the dialog's background is the theme's: so is the box
    b.setStyleSheet(f"QCheckBox{{color:{c(T.fg)};spacing:8px}}"
                    f"QCheckBox::indicator{{width:13px;height:13px;border-radius:4px;"
                    f"border:1px solid {c(T.fg_a(0.45))};background:transparent}}"
                    f"QCheckBox::indicator:checked{{background:{c(T.accent)};border:1px solid {c(T.accent)}}}")
    b.setChecked(on)
    return b


class _Dialog(QDialog):
    def __init__(self, parent, title, button):
        super().__init__(parent)
        import fling_settings as S
        self.setWindowTitle("FlingPort")
        self.setMinimumWidth(440)
        pal = self.palette(); pal.setColor(self.backgroundRole(), F.T.bg); self.setPalette(pal)
        v = QVBoxLayout(self); v.setContentsMargins(*F.PAGE_MARGINS); v.setSpacing(F.PAGE_SPACING)
        v.addWidget(F.plain(S.heading(title)))
        self.body = QVBoxLayout(); self.body.setSpacing(6)
        v.addLayout(self.body, 1)
        row = QHBoxLayout(); row.addStretch(1)
        self.ok = S.button(button, self.accept, primary=True)
        self.ok.setDefault(True)
        F.add_confirm(row, self.ok, S.button("Отмена", self.reject))
        self.row = row
        v.addLayout(row)

    def ticks(self, items, names=None) -> dict:
        """{key: checkbox}; items: [(key, ticked)]"""
        out = {}
        for key, on in items:
            out[key] = _check((names or {}).get(key, key), on)
            self.body.addWidget(out[key])
        return out


class AddDialog(_Dialog):
    """What the module is and what it asks for; nothing is written before "Add"."""

    def __init__(self, pkg: W.Package, old: dict | None, parent=None, start: dict | None = None):
        super().__init__(parent, title_of(pkg.name),
                         "Обновить мини-приложение" if old else "Добавить")
        import fling_settings as S
        known = pkg.name in NAMES or W.name_now(pkg.name) in NAMES
        if pkg.version and not known:                 # built-in cards keep the version off the title
            self.body.addWidget(S.note(pkg.version, 11))
        if pkg.helper:
            self.body.addWidget(F.label("Модуль может не работать: ему нужна серверная часть MagicMirror "
                                        "(node_helper.js), а во FlingPort её нет.", 12, F.T.orange, wrap=True))
        self.body.addWidget(S.section("Мини-приложение сможет:" if pkg.permissions
                                      else "Доступа к ТВ мини-приложение не просит."))
        self.perms = self.ticks([(p, True) for p in pkg.permissions], PERMISSION_TEXT)
        start = start or {}                           # a bundled module: what it needs is ticked already
        allowed = (old or start).get("hosts", [])
        hosts = [*allowed, *(h for h in pkg.hosts if h not in allowed and h not in start.get("skip", []))]
        self.hosts = {}
        if hosts:
            self.body.addWidget(S.note("Сайты, которые упоминает модуль. Отметьте, куда ему можно подключаться:", 11.5))
            self.hosts = self.ticks([(h, h in allowed) for h in hosts])
        self.body.addWidget(S.note("Без отмеченных сайтов у мини-приложения нет доступа в интернет."))

    def approved(self) -> tuple[list, list]:
        return ([p for p, b in self.perms.items() if b.isChecked()], [h for h, b in self.hosts.items() if b.isChecked()])


class SetupDialog(_Dialog):
    """Config, height, access and sites of an installed widget."""

    def __init__(self, library: W.Library, record: dict, parent=None):
        super().__init__(parent, title_of(record["module"]), "Сохранить")
        import fling_settings as S
        self.library, self.record = library, record
        try:
            asks = W.Package(W.read_package(library.folder(record["module"]))).permissions
        except W.WidgetError:
            asks = []
        self.body.addWidget(S.section("Настройки мини-приложения (JSON)"))
        self.edit = QPlainTextEdit()
        self.edit.setFont(F.font(12, mono=True))
        self.edit.setStyleSheet(F.field_css(sel="QPlainTextEdit", pad="4px"))   # as the other fields, in any theme
        self.edit.setMinimumHeight(170)
        self.defaults = W.find_defaults(library.source(record["module"]))
        self.edit.setPlainText(self._text(record["config"] or self.defaults))
        self.edit.textChanged.connect(self._valid)
        self.body.addWidget(self.edit, 1)
        self.error = F.label("", 11.5, F.T.red, wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        if self.defaults:
            self.body.addWidget(S.button("Вставить настройки модуля",
                                         lambda: self.edit.setPlainText(self._text(self.defaults))),
                                0, Qt.AlignmentFlag.AlignLeft)
        row = QHBoxLayout()
        row.addWidget(F.label("Высота карточки", 12))
        self.height_ = QSpinBox()
        self.height_.setRange(W.MIN_H - 1, W.MAX_H)               # one below the least: "fits the content"
        self.height_.setSpecialValueText(F.tr("по содержимому"))
        self.height_.setMinimumWidth(190)
        self.height_.setFixedHeight(26)
        self.height_.setFont(F.font(12))
        # the theme's field, not Qt's white one; its two arrows go, the wheel and the arrow keys stay
        self.height_.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.height_.setStyleSheet(F.field_css(6, sel="QSpinBox"))
        self.height_.setValue(record["height"] or W.MIN_H - 1)
        row.addWidget(self.height_); row.addStretch(1)
        self.body.addLayout(row)
        self.perms = {}
        if asks:
            self.body.addWidget(S.section("Мини-приложение сможет:"))
            self.perms = self.ticks([(p, p in record["permissions"]) for p in asks], PERMISSION_TEXT)
        hosts = [*record["hosts"], *library.suggested_hosts(record["module"])][:W.MAX_HOSTS]
        self.hosts = {}
        if hosts:
            self.body.addWidget(S.section("Сайты, куда мини-приложению можно подключаться:"))
            self.hosts = self.ticks([(h, h in record["hosts"]) for h in hosts])

    @staticmethod
    def _text(d):
        return json.dumps(d, ensure_ascii=False, indent=2)

    def _valid(self) -> dict | None:
        try:
            c = W.parse_config(self.edit.toPlainText())
            self.error.hide()
        except W.WidgetError as e:
            c = None
            self.error.setText(str(e))
            self.error.show()
        self.ok.setEnabled(c is not None)
        return c

    def accept(self):
        c = self._valid()
        if c is None:
            return
        h = self.height_.value()
        self.library.update(self.record["module"], config=c, height=h if h >= W.MIN_H else 0,
                            permissions=[p for p, b in self.perms.items() if b.isChecked()],
                            hosts=[h for h, b in self.hosts.items() if b.isChecked()])
        super().accept()


class WifiDialog(_Dialog):
    """Wi-Fi for guests: the network's name and password, typed here. FlingPort reads no saved
    password from the system; only the name of the network this computer is on is offered."""
    MORE = 2                                          # done(): the person asked for the full settings
    _ssid = pyqtSignal(str)

    def __init__(self, library: W.Library, record: dict, parent=None, ssid=current_ssid):
        super().__init__(parent, title_of(record["module"]), "Сохранить")
        import fling_settings as S
        self.library, self.record = library, record
        network, password, open_ = wifi_values(record["config"])
        self.body.addWidget(S.note("Гости наводят камеру телефона на QR-код и подключаются к Wi-Fi.", 11.5))
        self.body.addSpacing(4)
        self.network = self._field("Название сети", network, 32)
        self.body.addSpacing(4)
        self.password = self._field("Пароль", password, 64, add=False)
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.eye = F.IconBtn(F.LY._icon("eye", F.ICON_PX, F.T.fg_a(0.75)), "Показать", self._peek, focus=True)
        row = QHBoxLayout(); row.setSpacing(6)
        row.addWidget(self.password, 1); row.addWidget(self.eye)
        self.body.addLayout(row)
        self.error = F.label("В пароле Wi-Fi не меньше 8 символов.", 11.5, F.T.red, wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.body.addSpacing(2)
        self.open_ = _check("Сеть без пароля", open_)
        self.body.addWidget(self.open_)
        self.body.addSpacing(4)
        self.body.addWidget(S.note("Пароль хранится на этом компьютере в настройках мини-приложения и виден на карточке."))
        self.body.addStretch(1)
        self.row.insertWidget(0, S.button("Другие настройки…", lambda: self.done(self.MORE)))
        for w in (self.network, self.password):
            w.textChanged.connect(self._valid)
        self.open_.toggled.connect(self._valid)
        self._valid()
        (self.password if network else self.network).setFocus()
        self._ssid.connect(self._offer)
        if not network and ssid is not None:          # off this thread: netsh may take its time
            _WORKERS.submit(lambda: self._tell(ssid()))

    def _field(self, title, text, most, add=True) -> QLineEdit:
        lab = F.label(title, 12, F.T.fg, QFont.Weight.DemiBold)
        e = QLineEdit(); e.setFont(F.font(12)); e.setFixedHeight(30); e.setMaxLength(most)
        e.setStyleSheet(F.field_css() + f"QLineEdit:disabled{{color:{F.Theme.css(F.T.fg_a(0.35))}}}")
        e.setAccessibleName(F.tr(title))
        e.setText(text)
        lab.setBuddy(e)
        self.body.addWidget(lab)
        if add:
            self.body.addWidget(e)
        return e

    def _tell(self, name):
        try:
            self._ssid.emit(name or "")
        except RuntimeError:                          # the window closed before the answer came
            pass

    def _offer(self, name):
        if name and not self.network.text():
            self.network.setText(name)
            self.network.selectAll()                  # one key replaces it if it is not the guests' network

    def _peek(self):
        hidden = self.password.echoMode() == QLineEdit.EchoMode.Password
        self.password.setEchoMode(QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password)
        self.eye.set_icon(F.LY._icon("eye_off" if hidden else "eye", F.ICON_PX, F.T.fg_a(0.75)))
        self.eye.setToolTip(F.tr("Скрыть" if hidden else "Показать"))

    def values(self) -> tuple[str, str, bool]:
        return self.network.text().strip(), self.password.text(), self.open_.isChecked()

    def _valid(self) -> bool:
        network, password, open_ = self.values()
        self.password.setEnabled(not open_)
        self.eye.setEnabled(not open_)
        wep = self.record["config"].get("authType") == "WEP"
        # a WPA passphrase is 8 to 63 bytes, not letters: «пароль» is twelve
        short = not open_ and len(password.encode("utf-8", "replace")) < (1 if wep else 8)
        self.error.setVisible(short and bool(password))
        ok = bool(network) and not short
        self.ok.setEnabled(ok)
        return ok

    def accept(self):
        if not self._valid():
            return
        self.library.update(self.record["module"], config=wifi_config(self.record["config"], *self.values()))
        super().accept()


class WidgetsPage(QWidget):
    """Settings → Mini apps."""

    def __init__(self, state, cards: Cards | None):
        super().__init__()
        import fling_settings as S
        self.S, self.state = S, state
        self.library = cards.library if cards is not None else W.Library()
        v = QVBoxLayout(self); v.setContentsMargins(*F.PAGE_MARGINS); v.setSpacing(F.PAGE_SPACING)
        v.addWidget(S.heading("Мини-приложения"))
        v.addWidget(S.note("Встроенные мини-приложения и модули MagicMirror² (zip или папка) — во втором окне панели."))
        v.addWidget(S.note("FlingPort с проектом MagicMirror не связан; свои модули можно добавить ниже."))
        v.addWidget(S.section("На панели"))
        box, self.mine = S.card(); v.addWidget(box)
        row = QHBoxLayout(); row.setSpacing(8)
        row.addWidget(S.button("Добавить zip…", self._pick_zip, primary=True))
        row.addWidget(S.button("Добавить папку…", self._pick_folder))
        row.addStretch(1)
        v.addLayout(row)
        links = QHBoxLayout()
        links.setSpacing(4)
        links.addWidget(S.link_button("Найти модули…", MODULES_URL))
        links.addWidget(S.link_button("Как сделать своё мини-приложение", GUIDE_URL.format(".ru" if F.LANG == "ru" else "")))
        links.addStretch(1)
        v.addLayout(links)
        self.adaptive_rows = [(row, 0), (links, 0)]
        self.more_title = S.section("В комплекте с FlingPort")
        v.addWidget(self.more_title)
        self.more_box, self.more = S.card(); v.addWidget(self.more_box)
        v.addStretch(1)
        self.library.listeners.append(self.fill)
        self.fill()

    def _clear(self, lay):
        while lay.count():
            w = lay.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()

    def _tool(self, kind, tip, fn):
        b = F.IconBtn(F.LY._icon(kind, F.ICON_PX, F.T.fg_a(0.75)), tip, fn, focus=True)
        sp = b.sizePolicy(); sp.setRetainSizeWhenHidden(True); b.setSizePolicy(sp)
        return b

    def fill(self):
        S, lib = self.S, self.library
        self._clear(self.mine); self._clear(self.more)
        n = len(lib.records)
        for i, r in enumerate(lib.records):
            name = r["module"]
            w = QWidget(); w.setObjectName("w-" + name)
            h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6)
            lab = F.label("", 12.5, weight=QFont.Weight.DemiBold)
            F.set_verbatim(F.plain(lab), title_of(name))
            h.addWidget(lab, 1)
            up = self._tool("up", "Выше", lambda _=False, m=name: lib.move(m, -1))
            down = self._tool("down", "Ниже", lambda _=False, m=name: lib.move(m, 1))
            h.addWidget(up); h.addWidget(down)
            up.setVisible(i > 0); down.setVisible(i < n - 1)
            h.addWidget(S.button("Настроить…", lambda _=False, m=name: self.setup(m)))
            h.addWidget(S.button("Удалить", lambda _=False, m=name: self._remove(m)))
            sw = S.Toggle(False)
            sw.blockSignals(True)
            sw.setChecked(r["enabled"])
            sw.blockSignals(False)
            sw.toggled.connect(lambda on, m=name: QTimer.singleShot(0, lambda: lib.update(m, enabled=on)))
            h.addWidget(sw)
            self.mine.addWidget(w)
        if not n:
            self.mine.addWidget(S.note("Мини-приложений пока нет."))
        left = offered(lib)
        for path in left:
            w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
            lab = F.label("", 12.5)
            F.set_verbatim(lab, title_of(os.path.basename(path)))
            h.addWidget(lab, 1)
            h.addWidget(S.button("Добавить", lambda _=False, p=path: self.add(p)))
            self.more.addWidget(w)
        self.more_title.setVisible(bool(left)); self.more_box.setVisible(bool(left))

    # --- adding
    def _pick_zip(self):
        d = os.path.join(P.HOME, "Downloads")
        path, _ = QFileDialog.getOpenFileName(self, F.tr("Добавить мини-приложение"),
                                              d if os.path.isdir(d) else P.HOME,
                                              F.tr("Модуль в zip (*.zip)"))
        if path:
            self.add(path)

    def _pick_folder(self):
        path = QFileDialog.getExistingDirectory(self, F.tr("Папка модуля"), P.HOME)
        if path:
            self.add(path)

    def add(self, path: str) -> dict | None:
        try:
            pkg = W.Package(W.read_package(path))
            start = W.bundled_start(path, "en" if F.LANG != "ru" else "ru")
            dlg = AddDialog(pkg, self.library.get(pkg.name), self.window(), start)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return None
            return self.library.install(pkg, *dlg.approved(), start)
        except W.WidgetError as e:
            self._refuse(str(e))
            return None

    def _refuse(self, text: str):
        """Why not, and another file right there."""
        m = QMessageBox(QMessageBox.Icon.Warning, "FlingPort", F.tr("Мини-приложение не добавлено"),
                        parent=self.window())
        m.setInformativeText(F.tr(text))
        other = m.addButton(F.tr("Добавить zip…"), QMessageBox.ButtonRole.AcceptRole)
        m.addButton(F.tr("Отмена"), QMessageBox.ButtonRole.RejectRole)
        m.exec()
        if m.clickedButton() is other:
            QTimer.singleShot(0, self._pick_zip)

    def setup(self, name: str):
        r = self.library.get(name)
        if r and is_wifi(name) and WifiDialog(self.library, r, self.window()).exec() != WifiDialog.MORE:
            return
        r = self.library.get(name)
        if r:
            SetupDialog(self.library, r, self.window()).exec()

    def _remove(self, name: str):
        q = F.tr("Удалить мини-приложение «{n}» вместе с его данными?").replace("{n}", title_of(name))
        if F.ask(self.window(), q, "Удалить"):
            self.library.remove(name)
