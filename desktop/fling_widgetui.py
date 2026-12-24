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

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QObject, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QFont
from PyQt6.QtWidgets import (QDialog, QFileDialog, QFrame, QHBoxLayout, QLineEdit, QMenu, QMessageBox,
                             QPlainTextEdit, QSpinBox, QVBoxLayout, QWidget)

import fling_browsercard as BC
import fling_cardgroups as CG
import fling_cardmenu as CM
import fling_deck as DK
import fling_i18n_packs
import fling_minicards as MC
import fling_platform as P
import fling_webview2 as WV2
import fling_widgetdrag as WD
import fling_widgetkeys as WK
import fling_widgetplaces as WP
import fling_widgetnet as NET
import fling_widgets as W
import fling_widgetagent as WA
import fling_widgettv as TV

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
         "MMM-FlingPortSource": ("Источник", "Input"), "MMM-FlingPortSleep": ("Таймер сна", "Sleep timer"),
         "MMM-FlingPortTools": ("Инструменты ТВ", "TV tools"),
         "MMM-FlingPortAgent": ("Fling Agent", "Fling Agent"), "MMM-FlingPortBrowser": ("Браузер", "Browser"),
         "MMM-FlingPortDim": ("Затемнение", "Dimming")}
PERMISSION_TEXT = {
    "state": "Видеть, что играет на ТВ, его название и громкость",
    "keys": "Нажимать кнопки пульта",
    "volume": "Менять громкость",
    "launch": "Открывать ссылки на ТВ",
    "climate": "Видеть температуру в комнате",
    "climate.set": "Менять температуру на термостате",
    "sleep": "Выключать ТВ по таймеру",
    "tools": "Делать снимок экрана ТВ, открывать его входы, настройки и оптимизацию, перезагружать его",
    "agent": "Устанавливать и запускать Fling Agent на ТВ, видеть его сообщения, очищать память и кэш",
    "dim": "Затемнять картинку ТВ и устанавливать для этого Fling Agent",
}
MODULES_URL = "https://modules.magicmirror.builders/"
GUIDE_URL = "https://github.com/orfixe/flingport/blob/main/docs/widgets-guide{}.md"
RELEASES_URL = P.PROJECT_URL + "/releases"
RUNTIME_URL = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"      # Microsoft's small WebView2 installer
KEYS, ABOUT = "MMM-FlingPortKeys", "MMM-FlingPortAbout"
# Settings → Mini apps: "Quick keys" are on and the remote has every one of them, so no card is seen
HOW_KEYS = ("«{n}» не видно, пока все эти кнопки уже есть в пульте. "
            "Чтобы карточка появилась, дайте ей другие кнопки: шестерёнка на её плитке выше.")
KEEP_MS = 120_000                     # the pages stay loaded this long after the panel closed
PING_MS, HUNG_PINGS = 5000, 3         # no answer to three pings in a row: the page hangs

PHRASES = [
    ("Мини-приложения", "Mini apps"), ("На панели", "On the panel"), ("В комплекте с FlingPort", "Included with FlingPort"),
    (PERMISSION_TEXT["state"], "See what plays on the TV, its name and volume"),
    (PERMISSION_TEXT["keys"], "Press remote keys"), (PERMISSION_TEXT["volume"], "Change the volume"),
    (PERMISSION_TEXT["launch"], "Open links on the TV"), (PERMISSION_TEXT["climate"], "See the room temperature"),
    (PERMISSION_TEXT["climate.set"], "Change the temperature on the thermostat"),
    (PERMISSION_TEXT["sleep"], "Turn the TV off on a timer"),
    ("Не для выбранного ТВ: {n}", "Not for the chosen TV: {n}"),
    (PERMISSION_TEXT["tools"], "Take a screenshot of the TV, open its inputs, settings and optimisation, restart it"),
    (PERMISSION_TEXT["agent"], "Install and start Fling Agent on the TV, see what it reports, clear memory and cache"),
    (PERMISSION_TEXT["dim"], "Dim the TV's picture and install Fling Agent for that"),
    ("Уже есть в пульте: {n}", "Already on the remote: {n}"),
    ("Что показать в карточке", "What the card shows"),
    ("Выключит ТВ по таймеру, затемнит картинку, напомнит о перерыве.", "Turns the TV off on a timer, dims the picture, reminds of a break."),
    ("Память, место и сеть ТВ, снимок экрана, настройки, перезагрузка.", "The TV's memory, storage and network, a screenshot, settings, a restart."),
    ("После подключения ТВ: {n}", "Once the TV is connected: {n}"),
    ("Вернуть стартовый набор", "Restore the starting set"),
    ("Список мини-приложений не прочитался. Копия сохранена.", "The list of mini apps could not be read. A copy is kept."),
    ("Показать QR-код", "Show the QR code"), ("Уже есть: {n}", "Already here: {n}"),
    ("Модули MagicMirror² (zip или папка) во втором окне. FlingPort с проектом не связан.",
     "MagicMirror² modules (zip or folder) in the second window. Not affiliated with the project."),
    ("Мини-приложений пока нет", "No mini apps yet"),
    ("Все мини-приложения выключены", "All mini apps are turned off"),
    ("Встроенные мини-приложения и модули MagicMirror² (zip или папка) — во втором окне панели.",
     "Built-in mini apps and MagicMirror² modules (zip or folder) — in the panel's second window."),
    ("FlingPort с проектом MagicMirror не связан; свои модули можно добавить ниже.",
     "FlingPort is not tied to the MagicMirror project; you can add your own modules below."), ("Найти модули…", "Find modules…"),
    ("Добавить zip…", "Add a zip…"), ("Добавить папку…", "Add a folder…"),
    ("Модуль в zip (*.zip)", "Module in a zip (*.zip)"), ("Папка модуля", "The module's folder"),
    ("Добавить мини-приложение", "Add a mini app"), ("Добавить", "Add"),
    ("Обновить мини-приложение", "Update the mini app"),
    ("Мини-приложение не добавлено", "The mini app was not added"),
    ("Мини-приложение может не работать: ему нужна серверная часть MagicMirror (node_helper.js), а во FlingPort её нет.",
     "The module may not work: it needs MagicMirror's server part (node_helper.js), which FlingPort doesn't have."),
    ("Мини-приложение сможет:", "The mini app will be able to:"),
    ("Доступа к ТВ мини-приложение не просит.", "The mini app asks for no access to the TV."),
    ("Сайты, которые упоминает мини-приложение. Отметьте, куда ему можно подключаться:",
     "Sites the module mentions. Tick the ones it may connect to:"),
    ("Сайты, куда мини-приложению можно подключаться:", "Sites the mini app may connect to:"),
    ("Без отмеченных сайтов у мини-приложения нет доступа в интернет.",
     "With no site ticked the mini app has no internet access."),
    ("Настройки мини-приложения (JSON)", "Mini app settings (JSON)"),
    ("Вставить исходные настройки", "Insert the module's defaults"),
    ("Высота карточки", "Card height"), ("по содержимому", "fits the content"),
    ("Настроить…", "Set up…"), 
    (HOW_KEYS, "“{n}” is out of sight while the remote already has every one of its keys. "
               "To see the card, give it other keys: the gear on its tile above."),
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
    ("Искать самому, как только сменится фильм", "Look up every new title by itself"),
    ("Градусы", "Degrees"), ("Как у термостата", "As on the thermostat"),
    ("Показывать влажность", "Show the humidity"), ("Показывать режим", "Show the mode"),
]


def bind(mod) -> None:
    global F
    if F is not None:
        return
    F = MC.F = TV.F = WA.F = WK.F = mod
    WK.U = sys.modules[__name__]
    BC.bind(mod)
    CM.bind(mod, WK.U)
    import fling_miniforms                            # it stands on this module, so not at the top
    mod.EN_PHRASES.extend(PHRASES + fling_miniforms.PHRASES)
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
        return in_language(*found)
    return plain_title(name)


def in_language(ru: str, en: str) -> str:
    """The catalogs give Russian and English; the other languages have the English in their pack."""
    if F.LANG == "ru":
        return ru
    return fling_i18n_packs.translate_en(F.LANG, en) or en


def catalog_entry(name: str) -> dict:
    return next((m for m in W.catalog_entries() if m["module"] == name), {})


def desc_of(name: str) -> str:
    """One line about a bundled module, "" for any other."""
    d = catalog_entry(name).get("desc")
    return in_language(d["ru"], d["en"]) if isinstance(d, dict) and all(isinstance(d.get(k), str) for k in ("ru", "en")) else ""


def unit_title(name: str) -> str:
    """The heading of the card `name` is in: its group's (fling_cardgroups), or its own."""
    g = CG.GROUPS.get(name if name in CG.GROUPS else CG.of(name))
    return in_language(*g.title) if g else title_of(name)


def unit_desc(name: str) -> str:
    """One line about what "Add" brings: a group's id, or a module."""
    if name == "night":
        return F.tr("Выключит ТВ по таймеру, затемнит картинку, напомнит о перерыве.")
    if name == "tv":
        return F.tr("Память, место и сеть ТВ, снимок экрана, настройки, перезагрузка.")
    return desc_of(CG.GROUPS[name].base[0] if name in CG.GROUPS else name)


def spare(cards, name: str) -> bool:
    """A volume card while the panel shows its own volume row: a plain double. The card itself, if there is
    one, is never taken off the list."""
    return name in W.VOLUME_CARDS and cards is not None and cards.repeats(name)


def offered(library) -> list[str]:
    """Settings → Mini apps «В комплекте»: the folder of every bundled module that is not installed
    (under any spelling of its name), each once, in the catalogs' order."""
    return [p for p in W.bundled() if library.get(os.path.basename(p)) is None]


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
            F.soon(self, 0, lambda: self.gone or self.page.card.failed("hung" if kind == WV2.FAIL_HUNG else "crash"))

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

    def take_keys(self):
        """The page gets the keyboard itself: for a text field."""
        if self.view is not None and not self.gone:
            self.view.focus()

    def give_keys(self):
        WV2.focus_window(int(self.window().winId()))

    def has_keys(self) -> bool:
        """The page can only have the keyboard while its window is the active one."""
        return WV2.active_window() == int(self.window().winId())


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


def first_cards(root: str | None = None, argv=None) -> bool:
    """The first mini apps (fling_widgets.start_set), when FlingPort itself starts and the system can show
    them. Without a web view nothing is added and nothing is said: nobody asked for these cards. The next
    start looks again. A list an old FlingPort left empty counts as none (fling_widgets.left_empty)."""
    argv = sys.argv[1:] if argv is None else argv
    if P.IS_MAC or argv and argv[0] not in ("show", "toggle", "tray", "background"):
        return False                                  # `fling volume +2`, the installer's --make-icon…
    lib = os.path.join(root or W.ROOT, "widgets.json")
    try:
        if os.path.lexists(lib) and not W.left_empty(root) or not engine_here():
            return False
        return W.start_set(root)
    except Exception as e:                            # a full disk, a missing file: FlingPort starts all the same
        print("widgets: the first cards:", repr(e), flush=True)
        return False


def engine_here() -> bool:
    if P.IS_WIN:
        v = WV2.version() if WV2.loader_path() else None
        return v is not None and F.fling_tools.parse_version(v) >= F.fling_tools.parse_version(WV2.MIN_VERSION)
    try:                                              # installed is not enough: a library of it may be missing
        from PyQt6 import QtWebEngineWidgets  # noqa: F401
    except ImportError:
        return False
    return True


def before_app(root: str | None = None) -> None:
    """main(), before QApplication: the first cards; on Linux, with a widget switched on, the web engine."""
    first_cards(root)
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
        major, minor = (int(re.match(r"\d+", x)[0]) for x in qt_version.split(".")[:2])
        # from Qt 6.12 on the engine is numbered after its Chromium (6.140 …) and names the PyQt6 it needs:
        # with ours held the installer finds the one that belongs to it
        pkgs = [f"PyQt6-WebEngine=={major}.{minor}.*"] if (major, minor) < (6, 12) else \
            ["PyQt6-WebEngine", f"PyQt6=={qt_version}"]
        uv, own = which("uv"), os.path.join(P.HOME, ".local", "bin", "uv")     # own: linux/install.sh's
        uv = uv or (own if os.path.isfile(own) else None)
        if uv:
            return [uv, "pip", "install", "--python", sys.executable, *pkgs], pkgs[0]
        return [sys.executable, "-m", "pip", "install", *pkgs], pkgs[0]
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

    def tv_id(self) -> str:
        return TV.tv_id(self.s)

    def typing(self, on: bool, kind=None):
        self.card.page_typing(on, kind)

    def leave(self, back: bool):
        self.card.leave(back)

    def menu(self):
        self.card.cards.state.bridge.call.emit(lambda: CM.from_page(self.card))      # not inside the page's own call

    def look(self) -> dict:
        theme = {"dark": bool(F.T.dark), "accent": F.T.accent.name()}
        if not F.T.dark:
            theme["surface"] = card_bg()             # the page and its card are one surface
        return {"lang": F.LANG, "theme": theme, "motion": bool(F.motion())}

    def state(self) -> dict:
        s = self.s
        st = s.status or {}
        known = s.has_media and not s.cast_stuck
        cards, name = self.card.cards, self.card.record["module"]
        vol, twice = TV.sound(s), cards.twice(self.card.record)
        if name == DK.NOW and "VOLUME" in cards.on_remote():        # the panel's own volume row is right there
            vol = None
        return {**({"twice": twice} if twice else {}), **({"lasting": TV.lasting(s)} if name == DK.KEYS and s.device else {}),
                "tv": {"name": F.TA.clean_name(s.device["name"]) if s.device else None,
                       "online": tv_online(s)},
                "app": F.app_name(s.tv_app) or st.get("app"), "title": st.get("title") if known else None,
                "playing": bool(s.is_playing),
                "volume": 100 * vol["level"] / vol["max"] if vol else None, "sound": vol,
                "can": TV.can(s), "told": self.card.cards.away_told(self.card),
                **self.look()}

    def key(self, name):
        s = self.s
        if not s_ready(s) and not (name == "mute" and F.VK.mute_way(s)):
            if name != "play_pause" or not s.device or F.SV.is_sv(s.device) or not s.has_media:
                raise W.ApiError("unavailable")
            s.toggle_play()                           # a Chromecast has no remote: what is cast is paused
            return
        s.tv_key(F.R.K[name])

    def volume(self, v, done=lambda err: None):
        if not self.s.device:
            raise W.ApiError("unavailable")
        TV.set_sound(self.s, v, done)

    def launch(self, url):
        s = self.s
        app = TV.app_of(url)
        if app and s.ip and not F.SV.is_sv(s.device) and (s.adb_ok() or s.tv_paired):
            F.R.controller(s).launch(app)
        elif F.SV.is_sv(s.device) or (s.ip and s.adb_ok()):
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

    def tools(self) -> dict:
        d = self.s.device
        return {"actions": TV.tools(self.s), "online": tv_online(self.s), "name": F.TA.clean_name(d["name"]) if d else None}

    def tool(self, action: str, done):
        TV.run_tool(self.s, action, self.card.cards.panel, done)

    def agent(self) -> dict | None:
        d = WA.info(self.s)
        return d and {**d, "can": WA.allowed(d)}

    def agent_run(self, action: str, done):
        WA.run(self.s, action, self.card.cards.panel, done)

    def agent_dim(self, level: int, done):
        WA.dim(self.s, level, done)

    def agent_hours(self, change: dict, done):
        WA.hours(self.s, change, done)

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
    """One widget: its name, a ⋯ menu, and the page (or what is wrong and the button that fixes it).
    `inside`: it stands in the card of its group (GroupCard), under that one's name."""

    def __init__(self, cards: "Cards", record: dict, inside=False):
        super().__init__()
        T = F.T
        self.cards, self.record, self.inside = cards, record, inside
        self.native = record["module"] in cards.library.drawn    # FlingPort's own widget inside, no page
        self.view = self.body = None
        self.api = None
        self.blocked: list[str] = []
        self.fit = True                               # it has something to do on the chosen TV (refit)
        self.problem = None                           # why there is no page: "open" | "crash" | "hung" | "engine" | "setup" | "covered"
        self.uncovered = False                        # the person asked to see the guests' QR code; until the panel closes
        self._pings = 0
        self.there = False                            # the page has come
        self.typing = False                           # a text field on the page has the keyboard
        self.walking, self.stop_kind = None, ""       # Tab inside the page (fling_widgetkeys)
        if inside:
            v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(2)
        else:
            v = card_frame(self, record["module"])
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
        self.plain = QWidget()                        # without a web view: the card's keys as ordinary buttons
        self.plain.setLayout(F.SMALL.Flow(6))
        self.plain.layout().setContentsMargins(4, 0, 4, 4)
        self.plain.hide()
        v.addWidget(self.plain)
        self._plain_names = None
        self._fix_fn = None
        self._paint_more()

    def start(self):
        """Load the page, or say what is missing. Folded, a card is its name and nothing runs."""
        if self.view is not None or not self.fit or self.folded() or self.problem in ("crash", "hung", "open"):
            return
        if self.native:
            if self.body is None:
                self.body = self.cards.panel.browse
                self.box.addWidget(self.body)
                self.body.show()
            return
        wrong = self.cards.engine_problem()
        if wrong:
            self.problem = "engine"
            if self.cards.first_there() is self:      # one reason, one line: the other cards needn't repeat it
                self._say(*wrong)
            else:
                self.say.hide()
            self._plain_keys()
            return
        self.plain.hide()
        ask = setup_invite(self.record)
        if ask:                                       # nothing true to show yet: ask, in the card's place
            self.problem = "setup"
            self._say(*ask, lambda: self.cards.open_setup(self.record["module"]))
            return
        if is_wifi(self.record["module"]) and not self.uncovered:      # a password isn't for whoever passes by
            self.problem = "covered"
            self._say("Гости наводят камеру телефона на QR-код и подключаются к Wi-Fi.", "Показать QR-код", self.uncover)
            return
        self.problem = None
        self.say.hide()
        lib = self.cards.library
        self.api = W.Api(self.record, W.Store(lib.store_file(self.record["module"])), AppLink(self.cards.state, self),
                         own=self._own(lib))
        self._pings, self.there = 0, False
        self._look = self._state = self._climate = self._sleep = self._tools = self._agent = None
        self.view = self.cards.engine.make_view(Page(self, self.record, lib.folder(self.record["module"])))
        self.view.setFixedHeight(self.record["height"] or 80)
        self.box.addWidget(self.view)
        self.view.start()

    def uncover(self):
        self.uncovered = True
        self.start()

    def cover(self):
        if self.uncovered:
            self.uncovered = False
            self.stop()

    def _plain_keys(self):
        """No web view: what this card does, as far as plain buttons can (fling_widgetplain)."""
        import fling_widgetplain as WP2
        got = WP2.buttons(self)
        names = [n for n, _ in got]
        if names != self._plain_names:
            self._plain_names = names
            WP2.fill(self, got)
        self.plain.setVisible(bool(names))

    def _own(self, lib) -> bool:
        """Only looked at for a card that has such a permission: the files are read for it."""
        if not any(p in W.OWN_ONLY for p in self.record["permissions"]):
            return False
        try:
            return W.genuine(self.record["module"], W.read_package(lib.folder(self.record["module"])))
        except W.WidgetError:
            return False

    def refit(self) -> bool:
        """Is the card there on the chosen TV (fling_widgettv.fits)? True when that has changed."""
        cards = self.cards
        name = self.record["module"]
        fit = TV.fits(cards.state, cards.trimmed(self.record), [n for n in cards.cards if n != name]) and not self._twice() \
            and not cards.covers(name) and (name != ABOUT or cards.state.has_media)      # nothing plays: nothing to tell about
        if fit == self.fit:
            return False
        self.fit = fit
        self.setVisible(fit)
        if not fit:
            self.stop()
        elif cards.open or self.native:
            self.start()
        return True

    def _twice(self) -> bool:
        """What plays has a card of its own there, with its keys: "Now on TV" that nobody asked for steps aside."""
        cards, p = self.cards, self.cards.panel
        return bool(self.record["module"] == "MMM-FlingPortNow" and (self.record.get("auto") or cards.library.untouched)
                    and isinstance(getattr(p, "layout_now", None), dict) and "cast" not in p.layout_now.get("hidden", ())
                    and cards.state.panel == "casting")

    def stop(self):
        self.set_typing(False)
        self.walking, self.stop_kind = None, ""
        self.there = False
        if self.body is not None:                     # the panel's: kept for the next time
            body, self.body = self.body, None
            if DK.gone(body):
                pass
            elif DK.gone(body.panel):
                body.deleteLater()
            else:
                self.box.removeWidget(body)
                body.hide()
                body.setParent(body.panel)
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
        self.there = self.there or ok
        if not self.there:
            F.soon(self, 0, lambda: self.failed("open"))

    def escape(self):
        """Esc while the page itself has the keyboard: what is open on it closes, then a field is left,
        and otherwise the panel closes, as anywhere on it."""
        def on():
            if self.typing:
                self.set_typing(False)
                self.back_to_panel()
            else:
                self.cards.escape()
        if self.view is not None:
            WK.escape(self, on)
        else:
            self.cards.escape()

    def set_typing(self, on: bool):
        if on != self.typing:
            self.typing = on
            if on and self.view is not None:
                WK.stand(self.view)                   # and Tab goes on from this field
            p = self.cards.panel
            if p is not None and hasattr(p, "_update_keyhook"):
                (p._ungrab_keys if on else p._grab_keys)()
                p._update_keyhook()

    def page_typing(self, on: bool, kind=None):
        """The page says so. One that hasn't the keyboard can't take it from the TV by saying it."""
        if self.view is not None and (not on or self.view.has_keys()):
            self.set_typing(on)
            self.stop_kind = kind if kind in ("text", "range", "button") else ""

    def back_to_panel(self):
        """The keyboard is the panel's again."""
        if self.view is not None:
            self.view.give_keys()

    def leave(self, back: bool):
        view, p = self.view, self.cards.panel
        if view is None or p is None or not view.has_keys():
            return
        self.set_typing(False)
        self.back_to_panel()
        F.ACCESS.go(p, back, view)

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
        if self.problem == "engine" and self.fit and not self.folded():
            self._plain_keys()
        if self.view is None or self.api is None:
            return
        tv = self.api.tv_id()
        if self.api.told is not None and tv != self.api.told:
            self.api.switched()
        self.api.told = tv
        look = self.api.app.look()
        if look != self._look:
            if self._look is not None:
                self.tell("theme", look)
            self._look = look
        if "state" in self.record["permissions"]:
            st = W.page_state(self.record, self.api.app.state(), tv)
            if st != self._state:
                self._state = st
                self.tell("state", st)
        if "sleep" in self.record["permissions"]:
            sl = W.sleep_data(self.api.app.sleep())
            if W.sleep_moved(self._sleep, sl):
                self._sleep = sl
                self.tell("sleep", sl)
        if "tools" in self.record["permissions"] and self.api.own:
            tl = self.api._tell(W.tools_data(self.api.app.tools()))
            if tl != self._tools:
                self._tools = tl
                self.tell("tools", tl)
        if ("agent" in self.record["permissions"] or "dim" in self.record["permissions"]) and self.api.own:
            ag = self.api._tell(W.agent_data(self.api.app.agent()))
            if ag != self._agent:
                self._agent = ag
                self.tell("agent", ag)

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
        if self.inside:
            return
        T = F.T
        want = bool(self.blocked)
        self.more.set_icon("more", T.accent if want else None, T.acc_a(0.16) if want else None)
        self.more.setToolTip(F.tr("Хочет подключиться к {h}: разрешить").replace("{h}", self.blocked[0]) if want else F.tr("Ещё"))

    def menu(self) -> QMenu:
        return unit_menu(self)

    def _menu(self):
        CM.show(self)

    def contextMenuEvent(self, e):
        if self.inside:                               # the group's card has the menu
            e.ignore()
            return
        CM.show(self, e.globalPos())
        e.accept()

    # --- folded to its title
    def folded(self) -> bool:
        return self.cards.folded(self.record["module"])

    def fold(self):
        self.cards.fold(self.record["module"])

    def after_fold(self):
        if self.folded():                             # nothing runs behind a name; what a card keeps is in its store
            self.stop()
            self.say.hide()
            self.plain.hide()
        elif self.cards.open or self.native:
            if self.problem in ("crash", "hung", "open"):
                self.problem = None
            self.start()


def card_frame(card, name: str) -> QVBoxLayout:
    """A card's ground and its one heading: the name, the grip, ⋯. What follows goes into the layout given back."""
    T = F.T
    card.setObjectName("wcard")
    # the runtime's own background (mm-runtime, flingport.js): the page and its frame are one card
    card.setStyleSheet(f"QFrame#wcard{{background:{card_bg()};border-radius:{F.CARD_R}px}}")
    v = QVBoxLayout(card); v.setContentsMargins(8, 4, 8, 8); v.setSpacing(2)
    head = QHBoxLayout(); head.setContentsMargins(4, 0, 0, 0); head.setSpacing(4)
    card.title = F.OneLine(10.5, T.fg_a(0.6), QFont.Weight.DemiBold)
    if F.LANG == "ar":                                # as every line in a card: also a name in Latin letters
        card.title.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter)
    card.title.setText(unit_title(name))
    head.addWidget(card.title, 1)
    card.grip = WD.make_grip(card)
    head.addWidget(card.grip)
    card.more = F.IconBtn("more", "Ещё", card._menu)     # named for every card, not only for a page's (1.1.0: two had none)
    head.addWidget(card.more)
    v.addLayout(head)
    return v


class GroupCard(QFrame):
    """Modules that belong together (fling_cardgroups) in one card: one heading, one place, one fold. The parts are
    Cards without a frame of their own, or drawn by the app (fling_cardnative)."""
    view, problem, blocked = None, None, ()

    def __init__(self, cards: "Cards", gid: str):
        super().__init__()
        self.cards, self.gid, self.record, self.parts, self.fit = cards, gid, None, [], True
        v = card_frame(self, gid)
        self.body = QWidget()
        self.box = QVBoxLayout(self.body); self.box.setContentsMargins(4, 2, 4, 2); self.box.setSpacing(12)
        v.addWidget(self.body); v.addStretch(1)       # spare height stays at the bottom, not in the parts

    def set_parts(self, lead: dict, parts: list):
        self.record = lead
        if parts != self.parts:
            for i, p in enumerate(parts):
                self.box.insertWidget(i, p)
                p.setVisible(p.fit)
            self.parts = parts
        self.body.setVisible(not self.folded())

    @property
    def native(self) -> bool:
        """No page in it: nothing to load again."""
        return all(p.native for p in self.parts)

    def refit(self) -> bool:
        changed = any([p.refit() for p in self.parts])
        fit = any(p.fit for p in self.parts)
        if fit != self.fit:
            self.fit, changed = fit, True
            self.setVisible(fit)
        return changed

    def folded(self) -> bool:
        return self.cards.folded(self.record["module"])

    def fold(self):
        self.cards.fold(self.record["module"])

    def restart(self):
        for p in self.parts:
            p.restart()

    def menu(self) -> QMenu:
        return unit_menu(self)

    def _menu(self):
        CM.show(self)

    def contextMenuEvent(self, e):
        CM.show(self, e.globalPos())
        e.accept()


def unit_menu(card) -> QMenu:
    """The menu of a card (a Card or a GroupCard): fling_cardmenu."""
    m = QMenu(card)
    CM.fill(card, m)
    return m


class Cards(QWidget):
    """The widgets' place on the panel. Empty and free of cost until the first one is added. `cards` has every
    module that is on, by its name; `units` what stands on the screen, by the name whose place it has: a card of
    one module, or of a group (fling_cardgroups)."""
    deck = None                  # fling_deck: what the window around the cards says already

    def __init__(self, state, panel=None, library=None, engine=None):
        super().__init__(panel if isinstance(panel, QWidget) else None)
        self.state, self.panel = state, panel
        self.library = library or W.Library(drawn=(BC.NAME,) if hasattr(panel, "browse") else ())
        self.engine = engine                          # made with the first card
        self.cards: dict[str, Card] = {}
        self.units: dict[str, Card | GroupCard] = {}
        self._groups: dict[str, GroupCard] = {}
        self._leads: dict[str, str] = {}              # group → whose place it had
        self._dim = W.clean_record({"module": W.DIM_CARD, "enabled": True, "auto": True, "permissions": ["dim"]})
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
        import fling_miniforms
        self.break_notice = fling_miniforms.BreakNotice(self)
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

    def first_there(self):
        """The first card there is to see: it speaks for all of them."""
        return next((p for u in self.units.values() for p in self.parts(u) if not p.native and p.fit and not p.folded()), None)

    def restore_start(self) -> None:
        """The first set again (Settings, the second window): fling_widgets.restore_start."""
        W.restore_start(self.library)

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

    @staticmethod
    def parts(unit) -> list:
        return unit.parts if isinstance(unit, GroupCard) else [unit]

    def lead(self, name: str) -> str:
        """The name whose place, order and fold the card of `name` has."""
        return CG.lead(self.library.records, name) or name

    def _drop(self, c):
        WD.card_gone(c)
        c.hide()
        c.setParent(None)
        c.deleteLater()

    def _follow_leads(self, units) -> None:
        """The first of a group was turned off, or another one moved before it: the card stays where it is. And a place
        in the panel under another part's name (1.0.0, where each was a card of its own) is the whole card's."""
        for lead, rs in units:
            mine = [e for e in self.places.entries if e["id"] in {r["module"] for r in rs}] if CG.of(lead) else []
            if mine and [e["id"] for e in mine] != [lead] and self._leads.get(CG.of(lead), lead) == lead:
                keep = next((e for e in mine if e["id"] == lead), mine[0])
                self.places = WP.Places([{**e, "id": lead} if e is keep else e for e in self.places.entries
                                         if e is keep or e not in mine])
                self._store()
        leads = {CG.of(n): n for n, _ in units if CG.of(n)}
        was, self._leads = self._leads, {**self._leads, **leads}
        moved = [(was[g], n) for g, n in leads.items() if g in was and was[g] != n]
        conf = getattr(self.state, "conf", None)
        for old, new in moved:
            slot = old in self.places
            rest = [e for e in self.places.entries if e["id"] != new]
            self.places = WP.Places([{**e, "id": new} if e["id"] == old else e for e in rest] if slot else rest)
            if isinstance(conf, dict):
                folds = [n for n in conf.get("widgets_min", ()) if n != new]
                conf["widgets_min"] = [new if n == old else n for n in folds]
        if moved and isinstance(conf, dict):
            self._store()

    def sync(self):
        import fling_cardnative as CN
        CN.F, CN.U = F, sys.modules[__name__]
        self._follow_names()
        p = self.panel                                # the one-key cards come back where the remote lost their key
        CG.follow(CG.on_remote(p) if isinstance(getattr(p, "layout_now", None), dict) and hasattr(p, "grid_box") else None)
        units = CG.units(self.library.records)
        self._follow_leads(units)
        on = {r["module"]: r for r in self.library.records if r["enabled"]}
        plan = []                                     # (lead, its group's id if a GroupCard holds it, [records from the top])
        for lead, rs in units:
            g = CG.GROUPS.get(CG.of(lead))
            if g is not None:
                if W.SLEEP_CARD in on and g.id == "night" and g.native and self.library.get(W.DIM_CARD) is None:
                    rs = [*rs, self._dim]             # the starting set has no record of it, 1.0.0's neither
                rs = sorted(rs, key=lambda r: g.modules.index(r["module"]))
            plan.append((lead, g.id if g is not None and (g.native or len(rs) > 1) else None, rs))
        want = {r["module"]: (r, gid) for _, gid, rs in plan for r in rs}
        for name in [n for n, c in self.cards.items()
                     if n not in want or want[n][0] is not c.record or bool(want[n][1]) != c.inside]:
            c = self.cards.pop(name)                  # gone, off, or changed: changed ones start afresh
            c.stop()
            self._drop(c)
        for name, (r, gid) in want.items():
            if name not in self.cards:
                native = gid is not None and CG.GROUPS[gid].native
                self.cards[name] = CN.PARTS[name](self, r) if native else Card(self, r, inside=gid is not None)
                self.cards[name].setParent(self)      # shown without a parent it would be a window for a moment
        self.units = {}
        for lead, gid, rs in plan:
            if gid is None:
                self.units[lead] = self.cards[lead]
                continue
            g = self._groups.get(gid)
            if g is None:
                g = self._groups[gid] = GroupCard(self, gid)
                g.setParent(self)
            g.set_parts(on[lead], [self.cards[r["module"]] for r in rs])
            self.units[lead] = g
        for gid in [g for g, c in self._groups.items() if c not in self.units.values()]:
            self._drop(self._groups.pop(gid))
        for c in self.units.values():
            c.refit()
            c.setVisible(c.fit)
        for n in self.library.drawn:
            if n in self.cards:
                self.cards[n].start()
        # a card that is hidden keeps its place in the panel: "Add" brings it back there, not under the others
        if self.places.keep_only(r["module"] for r in self.library.records) and isinstance(getattr(self.state, "conf", None), dict):
            self._store()
        self.place()
        if self.open:
            for c in self.cards.values():
                c.start()
        self._eval()
        self._providers()
        if self.engine is not None and all(c.native for c in self.cards.values()):
            self.engine.idle()
        self.break_notice.arm()                       # FlingPort started again, or the card was added or removed

    want = True                                       # the panel has room for widgets (not compact, no setup)

    def show_if(self, want: bool):
        self.want = want
        self.setVisible(bool(want and self._side_shown()) or WD.active())      # as in place() and refit()
        for h in self._hosts().values():
            h.refresh(want)
        self._eval()

    # --- where each card stands: the second window, or a place in the panel (fling_widgetplaces)
    def _hosts(self) -> dict:
        return getattr(self.panel, "slot_hosts", None) or {}

    def in_panel(self, name: str) -> bool:
        return bool(self._hosts()) and self.lead(name) in self.places

    def side_names(self) -> list[str]:
        return [n for n in self.units if not self.in_panel(n)]

    # --- folded to its heading
    def folded(self, name: str) -> bool:
        return self.lead(name) in (getattr(self.state, "conf", None) or {}).get("widgets_min", ())

    def fold(self, name: str) -> None:
        name = self.lead(name)
        conf = self.state.conf
        was = [n for n in conf.get("widgets_min", ()) if n != name]
        conf["widgets_min"] = was if self.folded(name) else [*was, name]
        F.save_conf(conf)
        unit = self.units[name]
        if isinstance(unit, GroupCard):
            unit.body.setVisible(not unit.folded())
        for p in self.parts(unit):
            p.after_fold()
        if self.deck is not None:
            self.panel.sync()                         # what an open card says, the panel needn't (sleep_told)
        self.break_notice.arm()                       # a break that runs under a fold is told as with the panel closed

    # --- no key twice (fling_cardgroups): all pages of the remote count, so no card comes and goes with its tabs
    def on_remote(self) -> set:
        p = self.panel
        return DK.beside(p) if isinstance(getattr(p, "layout_now", None), dict) and hasattr(p, "grid_box") else set()

    def _there(self) -> set:
        """What a quick key would only repeat: the remote, and the tiles of the favourites in its own card."""
        return self.on_remote() | DK.tiles(self.library.records)

    def twice(self, record: dict) -> list[int]:
        """Places of the quick keys that the remote has, or the favourites under them."""
        return DK.twice(record, self._there())

    def trimmed(self, record: dict) -> dict:
        """The record without them: what is left decides whether the card is there."""
        out = self.twice(record)
        return {**record, "config": {**record["config"], "keys": [k for i, k in enumerate(DK.keys_of(record)) if i not in out]}} \
            if out else record

    def repeats(self, name: str) -> bool:
        """Would the card only repeat what the panel has?"""
        r = self.library.get(name) or {"module": name, "config": {}}
        return DK.repeats(self.state, r, self._there())

    def covers(self, name: str) -> bool:
        """The window around the cards says or does it already."""
        return self.repeats(name) or bool(self.deck and self.deck.covered(name))

    def _side_shown(self) -> bool:
        """Something to see in the second window: a card that is off this TV takes no room. FlingPort's own
        first set stays in that window: under the small remote it would be in the way of who never asked.
        The compact view has none of that window's cards: it is what plays, the volume and the TV, and with
        them under it it was as tall as the screen. A card the person put among the remote's keys is the panel's."""
        under = getattr(self.panel, "_side", "") == "off" and getattr(self.panel, "studio", False) is not True
        if under and (getattr(self.state, "conf", None) or {}).get("compact"):
            return False
        if self.deck is None and self.library.untouched and under:           # Studio has a column of their own
            return False
        return any(self.units[n].fit for n in self.side_names())

    def refit(self):
        """Another TV, or the same one with ADB on: the cards that have something to do there."""
        if WD.active() or DK.gone(self.panel):
            return
        if any([c.refit() for c in list(self.units.values())]):
            self.setVisible(bool(self.want and self._side_shown()))
            for h in self._hosts().values():
                h.refresh(self.want)
            self._eval()
            if self.open:
                self._recheck()                       # another card may be the first now

    def away_told(self, card) -> bool:
        """"Now on TV" says already that the TV is away: the other cards needn't."""
        if self.deck and self.deck.telling == "away":
            return True
        now = self.cards.get("MMM-FlingPortNow")
        return bool(now is not None and now is not card and now.fit and not now.folded() and now.problem is None)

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
                for i, name in enumerate(n for n in ids if n in self.units):
                    moves.append((self.units[name], hosts[slot].lay, i))
        for i, name in enumerate(self.side_names()):
            moves.append((self.units[name], self.lay, i))
        for c, lay, i in moves:
            if lay.indexOf(c) == i:
                continue
            was = c.window()
            lay.insertWidget(i, c)
            c.setVisible(c.fit)
            for p in self.parts(c) if c.window() is not was else ():
                if p.view is not None:
                    p.stop()
                    if self.open:
                        p.start()
        self.setVisible(bool(self.want and self._side_shown()))
        for h in hosts.values():
            h.refresh(self.want)
        self.changed()                                # the panel may have another row now: _twice, covers

    def _store(self):
        self.places.save(self.state.conf)
        F.save_conf(self.state.conf)

    def to_panel(self, name: str, slot: str = "bottom", before: str | None = None, place=True):
        name = self.lead(name)
        for r in CG.members(self.library.records, name, on=False):
            self.places.remove(r["module"])           # what stood apart in 1.0.0 is one card now
        self.places.place(name, slot, self.lead(before) if before else None)
        self._store()
        if place:
            self.place()
        self._eval()

    def to_side(self, name: str, before: str | None = None, last=False, place=True):
        """Back to the second window: before `before` there (or `last`), else where it was."""
        name = self.lead(name)
        for r in CG.members(self.library.records, name, on=False):
            self.places.remove(r["module"])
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
        name = self.lead(name)
        if self.in_panel(name):
            trial = WP.Places(self.places.entries)
            return trial.step(name, d, self._on_screen(), set(self.units))
        return self._side_step(name, d) is not None

    def step(self, name: str, d: int):
        """⋯ → Up / Down."""
        name = self.lead(name)
        if self.in_panel(name):
            if self.places.step(name, d, self._on_screen(), set(self.units)):
                self._store()
                self.place()
            return
        to = self._side_step(name, d)
        if to is not None:
            self.library.put_before(name, to or None)

    def _eval(self):
        """The pages run while the cards are on screen: in the second window, or in the panel."""
        p = self.panel
        on = self.isVisible() or bool(p is not None and p.isVisible() and any(self.in_panel(n) for n in self.units))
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
        self.break_notice.arm()                       # the card says it, when it is there to
        self.push()
        self._providers()

    def _closed(self):
        self.open = False
        self._ping.stop()
        self._rest.start()
        for c in self.cards.values():
            c.tell("visible", {"visible": False})
            c.cover()
        self._providers()
        self.break_notice.arm()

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
        if self.cards and not self._push.isActive():      # closed too: another TV may have other cards
            self._push.start()

    def push(self):
        self.refit()
        if not self.open:
            return
        for c in list(self.cards.values()):
            c.push()

    def escape(self):
        if self.panel is not None:
            self.panel._escape()

    def settings_page(self):
        """Settings → Mini apps, opened."""
        F.open_settings(self.panel, "widgets")
        return getattr(getattr(self.panel, "_settings", None), "pages", {}).get("widgets")

    def open_setup(self, name):
        if name in self.library.drawn:                # its switch is with the browser's: Settings → General
            F.open_settings(self.panel, "general")
            return
        page = self.settings_page()
        if page is not None:
            page.setup(name)


ALL: list[Cards] = []


def sleep_told(state) -> bool:
    """An open card shows the sleep timer's clock: the panel's line needn't."""
    p = next((c.cards[W.SLEEP_CARD] for c in ALL if not sip.isdeleted(c) and c.state is state and W.SLEEP_CARD in c.cards), None)
    return p is not None and p.native and p.isVisible()


def provider_changed(namespace: str) -> None:
    """New data from a provider (fling_widgets.register_provider): tell the widgets. Any thread."""
    if namespace == "climate":
        for cards in list(ALL):
            cards.state.bridge.call.emit(lambda cards=cards: [c.push_climate() for c in list(cards.cards.values())]
                                         if cards.open else None)


# ---------------------------------------------------------------- Settings → Mini apps

def _check(text, on):
    b = F.SMALL.WrapCheck(F, F.tr(text), 12)
    c, T = F.Theme.css, F.T                    # the dialog's background is the theme's: so is the box
    b.setStyleSheet(f"QCheckBox::indicator{{width:13px;height:13px;border-radius:4px;"
                    f"border:1px solid {c(T.fg_a(0.45))};background:transparent}}"
                    f"QCheckBox::indicator:checked{{background:{c(T.accent)};border:1px solid {c(T.accent)}}}")
    b.setChecked(on)
    return b


def quiet_line(text: str):
    """A quiet line under a name, already in the reader's language."""
    import fling_settings as S
    lab = S.note("", 11)
    F.set_verbatim(F.plain(lab), text)
    return lab


class _Dialog(QDialog):
    """A window about one mini app. What doesn't fit the screen scrolls down; rows too wide for it stack."""
    WIDTH = 480

    def __init__(self, parent, title, button):
        super().__init__(parent)
        import fling_settings as S
        self.setWindowTitle("FlingPort")
        pal = self.palette(); pal.setColor(self.backgroundRole(), F.T.bg); self.setPalette(pal)
        area = self.page_area = S.SettingsWindow._scroll(QWidget())
        inner = area.widget()
        v = QVBoxLayout(inner); v.setContentsMargins(*F.PAGE_MARGINS); v.setSpacing(F.PAGE_SPACING)
        out = QVBoxLayout(self); out.setContentsMargins(0, 0, 0, 0)
        out.addWidget(area)
        head = S.heading(title)
        head.setWordWrap(True)
        v.addWidget(F.plain(head))
        self.body = QVBoxLayout(); self.body.setSpacing(6)
        v.addLayout(self.body, 1)
        row = QHBoxLayout(); row.addStretch(1)
        self.ok = S.button(button, self.accept, primary=True)
        self.ok.setDefault(True)
        F.add_confirm(row, self.ok, S.button("Отмена", self.reject))
        self.row = row
        v.addLayout(row)

    def exec(self):
        self.fit()
        app = F.QApplication.instance()
        app.installEventFilter(self)
        try:
            return super().exec()
        finally:
            app.removeEventFilter(self)

    def eventFilter(self, o, e):
        """Enter held since the button that opened this window must not close it with "Save"."""
        return bool(e.type() == QEvent.Type.KeyPress and e.isAutoRepeat() and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                    and isinstance(o, QWidget) and self.isAncestorOf(o) and not isinstance(o, QPlainTextEdit))

    def fit(self):
        """As high as its page, within the screen."""
        F.SMALL.open_at(F, self, self.WIDTH)
        self.page_area.fit()
        self.grow()

    def grow(self):
        """Something more is shown: the window follows while the screen has room."""
        inner = self.page_area.widget()
        inner.layout().activate()
        need = max(inner.layout().totalHeightForWidth(self.width()), inner.layout().totalMinimumSize().height())
        room = self.screen().availableGeometry().height() * 86 // 100 if self.screen() else need
        if need > self.height():
            self.resize(self.width(), min(need, room))

    def ticks(self, items, names=None) -> dict:
        """{key: checkbox}; items: [(key, ticked)]"""
        out = {}
        for key, on in items:
            out[key] = _check((names or {}).get(key, key), on)
            self.body.addWidget(out[key])
        return out


class GroupDialog(_Dialog):
    """A card of several modules: a tick for each, and the settings of each. `asked`: whose settings to open next."""

    def __init__(self, library: W.Library, gid: str, parent=None):
        super().__init__(parent, unit_title(gid), "Сохранить")
        import fling_settings as S
        self.asked = None
        self.body.addWidget(S.section("Что показать в карточке"))
        self.boxes = {}
        for m in CG.GROUPS[gid].modules:
            r = library.get(m)
            on = r["enabled"] if r else m == W.DIM_CARD and gid == "night"       # it comes with the timer (Cards.sync)
            row = QHBoxLayout(); row.setSpacing(8)
            self.boxes[m] = b = _check(title_of(m), on)
            row.addWidget(b, 1)
            if r and (not CG.GROUPS[gid].native or setup_fields(m, {})):      # a drawn card has no height and no JSON
                set_ = S.button("Настроить…", lambda _=False, m=m: self._ask(m))
                set_.setAccessibleName(f"{F.tr('Настроить…')} {title_of(m)}")
                row.addWidget(set_)
            self.body.addLayout(row)

    def _ask(self, m: str):
        self.asked = m
        self.accept()

    def ticked(self) -> dict:
        return {m: b.isChecked() for m, b in self.boxes.items()}


class AddDialog(_Dialog):
    """What the module is and what it asks for; nothing is written before "Add"."""

    def __init__(self, pkg: W.Package, old: dict | None, parent=None, start: dict | None = None):
        super().__init__(parent, title_of(pkg.name),
                         "Обновить мини-приложение" if old else "Добавить")
        import fling_settings as S
        known = pkg.name in NAMES or W.name_now(pkg.name) in NAMES
        if pkg.version and not known:                 # built-in cards keep the version off the title
            self.body.addWidget(S.note(pkg.version, 11))
        if known and desc_of(W.name_now(pkg.name)):
            self.body.addWidget(quiet_line(desc_of(W.name_now(pkg.name))))
        if pkg.helper:
            self.body.addWidget(F.label("Мини-приложение может не работать: ему нужна серверная часть MagicMirror "
                                        "(node_helper.js), а во FlingPort её нет.", 12, F.T.orange, wrap=True))
        self.body.addWidget(S.section("Мини-приложение сможет:" if pkg.permissions
                                      else "Доступа к ТВ мини-приложение не просит."))
        self.perms = self.ticks([(p, True) for p in pkg.permissions], PERMISSION_TEXT)
        start = start or {}                           # a bundled module: what it needs is ticked already
        allowed = (old or start).get("hosts", [])
        hosts = [*allowed, *(h for h in pkg.hosts if h not in allowed and h not in start.get("skip", []))]
        self.hosts = {}
        if hosts:
            self.body.addWidget(S.note("Сайты, которые упоминает мини-приложение. Отметьте, куда ему можно подключаться:", 11.5))
            self.hosts = self.ticks([(h, h in allowed) for h in hosts])
            self.body.addWidget(S.note("Без отмеченных сайтов у мини-приложения нет доступа в интернет."))

    def approved(self) -> tuple[list, list]:
        return ([p for p, b in self.perms.items() if b.isChecked()], [h for h, b in self.hosts.items() if b.isChecked()])


def setup_fields(name: str, defaults: dict) -> list[tuple]:
    """What the settings window asks about a mini app: [(key, title, kind, more)], titles in the
    reader's language. FlingPort's own are listed here; for a module from elsewhere, each of its
    settings that is a yes / no, a number or a line of text (the rest is in its JSON)."""
    own = W.name_now(name)
    if own.startswith(MC.OWN):
        words = MC.own_words(own, F.LANG)
        tr = F.tr
        return {
            "MMM-FlingPortVolume": [(k, words.get(k.upper(), k), "amount", (0, 100, "{}")) for k in ("quiet", "normal", "loud")],
            "MMM-FlingPortBreak": [("minutes", words.get("DURATION", "minutes"), "amount",
                                    (1, 180, words.get("SHORT", "{value}").replace("{value}", "{}")))],
            "MMM-FlingPortAbout": [("auto", tr("Искать самому, как только сменится фильм"), "yes", None)],
            "MMM-FlingPortAgent": [("units", tr("Градусы"), "one", (("C", "\u200e°C"), ("F", "\u200e°F")))],
            "MMM-FlingPortClimate": [("units", tr("Градусы"), "one", (("source", tr("Как у термостата")), ("C", "\u200e°C"), ("F", "\u200e°F"))),
                                     ("showHumidity", tr("Показывать влажность"), "yes", None),
                                     ("showMode", tr("Показывать режим"), "yes", None)],
        }.get(own, [])
    if is_wifi(name):                                  # its own form has the network; the rest is the module's
        defaults = {k: v for k, v in defaults.items() if k not in ("network", "password", "authType")}
    out = []
    for k, v in defaults.items():
        kind = "yes" if type(v) is bool else "number" if type(v) in (int, float) else "text" if isinstance(v, str) else ""
        if kind and len(out) < 40:
            out.append((k, plain_title(k), kind, None))
    return out


class SetupDialog(_Dialog):
    """The settings of an installed mini app: a picture of its card, a field for each setting, height,
    access and sites. The JSON is one press away; it and the fields always say the same."""

    def __init__(self, library: W.Library, record: dict, parent=None):
        super().__init__(parent, title_of(record["module"]), "Сохранить")
        import fling_settings as S
        self.S, self.library, self.record = S, library, record
        name = record["module"]
        try:
            asks = W.Package(W.read_package(library.folder(name))).permissions
        except W.WidgetError:
            asks = []
        self.defaults = W.find_defaults(library.source(name))
        config = self._last = self._now()             # `_last`: the settings when the JSON was last whole
        self.pic = None
        if MC.known(name):
            self.pic = MC.CardPicture(name, config, ground=True)
            self.body.addWidget(self.pic)
            self.body.addSpacing(4)
        self.set_: dict = {}                          # key → what puts a value into its field
        self._bad: set = set()                        # fields that hold no number yet
        self._mine = False
        for f in setup_fields(name, {**self.defaults, **config}):
            self._field(*f, config)
        self.edit = QPlainTextEdit()
        self.edit.setFont(F.font(12, mono=True))
        self.edit.setStyleSheet(F.field_css(sel="QPlainTextEdit", pad="4px"))   # as the other fields, in any theme
        self.edit.setMinimumHeight(170)
        self.edit.setAccessibleName(F.tr("Настройки мини-приложения (JSON)"))
        self.edit.setPlainText(self._text(config))
        self.edit.textChanged.connect(self._typed)
        self.raw = QWidget()
        rl = QVBoxLayout(self.raw); rl.setContentsMargins(0, 0, 0, 0); rl.setSpacing(6)
        rl.addWidget(self.edit)
        if self.defaults:
            rl.addWidget(S.button("Вставить исходные настройки",
                                  lambda: self.edit.setPlainText(self._text(self.defaults))),
                         0, Qt.AlignmentFlag.AlignLeft)
        self.raw.hide()
        self.error = F.label("", 11.5, F.T.red, wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        row = QHBoxLayout()
        row.addWidget(F.label("Высота карточки", 12))
        self.height_ = QSpinBox()
        self.height_.setRange(W.MIN_H - 1, W.MAX_H)               # one below the least: "fits the content"
        self.height_.setSpecialValueText(F.tr("по содержимому"))
        self.height_.setMinimumWidth(170)
        self.height_.setFixedHeight(26)
        self.height_.setFont(F.font(12))
        self.height_.setAccessibleName(F.tr("Высота карточки"))
        # the theme's field, not Qt's white one; its two arrows go, the wheel and the arrow keys stay
        self.height_.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.height_.setStyleSheet(F.field_css(6, sel="QSpinBox"))
        self.height_.setValue(record["height"] or W.MIN_H - 1)
        row.addStretch(1); row.addWidget(self.height_)
        self.body.addLayout(row)
        self.perms = {}
        if asks:
            self.body.addWidget(S.section("Мини-приложение сможет:"))
            self.perms = self.ticks([(p, p in record["permissions"]) for p in asks], PERMISSION_TEXT)
        hosts = [*record["hosts"], *library.suggested_hosts(name)][:W.MAX_HOSTS]
        self.hosts = {}
        if hosts:
            self.body.addWidget(S.section("Сайты, куда мини-приложению можно подключаться:"))
            self.hosts = self.ticks([(h, h in record["hosts"]) for h in hosts])
        if config or self.defaults:                   # nothing to set: nothing to open
            self.more = S.button("Настройки мини-приложения (JSON)", self._show_raw)
            self.body.addWidget(self.more, 0, Qt.AlignmentFlag.AlignLeft)
            self.body.addWidget(self.raw)
        else:
            self.raw.setParent(self)
        self.body.addStretch(1)

    # --- what the card goes by now
    def _store(self) -> W.Store:
        return W.Store(self.library.store_file(self.record["module"]))

    def _now(self) -> dict:
        """The settings to start from. Levels changed on the "Volume" card itself count more than the file's."""
        config = self.record["config"] or self.defaults
        if W.name_now(self.record["module"]) == "MMM-FlingPortVolume":
            got = self._store().get("levels")
            got = got if isinstance(got, dict) else {}
            config = {**config, **{k: v for k, v in got.items() if k in ("quiet", "normal", "loud") and type(v) in (int, float)}}
        return config

    def _forget(self, was: dict, now: dict) -> None:
        """What the card had written down itself gives way to what is set here."""
        name, store = W.name_now(self.record["module"]), self._store()
        try:
            if name == "MMM-FlingPortVolume" and store.get("levels") is not None:
                store.set("levels", None)
            elif name == "MMM-FlingPortBreak" and was.get("minutes") != now.get("minutes"):
                b = store.get("break")
                if isinstance(b, dict) and b.get("phase") not in ("running", "paused"):
                    store.set("break", None)          # a break that is on goes on
        except W.ApiError:
            pass

    # --- the fields
    def _field(self, key, title, kind, more, config):
        S = self.S
        v = config.get(key, self.defaults.get(key))
        if kind == "yes":
            row = QHBoxLayout(); row.setSpacing(10)
            lab = F.label("", 12.5, wrap=True); F.set_verbatim(F.plain(lab), title)
            sw = S.Toggle(v is True); sw.setAccessibleName(title)
            sw.toggled.connect(lambda on: self._put(key, on))
            row.addWidget(lab, 1); row.addWidget(sw, 0, Qt.AlignmentFlag.AlignVCenter)
            self.body.addLayout(row)
            self.set_[key] = lambda v: sw.setChecked(v is True)
            return
        if kind == "one":
            keys = [k for k, _ in more]
            lab = F.label("", 12, F.T.fg, QFont.Weight.DemiBold); F.set_verbatim(lab, title)
            seg = F.Segmented([t for _, t in more], keys.index(v) if v in keys else 0, lambda i: self._put(key, keys[i]), focus=True)
            seg.setAccessibleName(title)
            self.body.addWidget(lab); self.body.addWidget(seg, 0, Qt.AlignmentFlag.AlignLeft)
            self.set_[key] = lambda v: seg.select(keys.index(v) if v in keys else 0)
            return
        lab = F.label("", 12, F.T.fg, QFont.Weight.DemiBold, wrap=True); F.set_verbatim(F.plain(lab), title)
        if kind == "amount":
            lo, hi, unit = more
            row = QHBoxLayout(); row.setSpacing(8)
            num = F.label("", 12, F.T.fg_a(0.75))
            sl = F.SlimSlider()
            sl.setRange(lo, hi); sl.setFixedHeight(22)
            sl.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            sl.setAccessibleName(title)

            def put(v):
                if type(v) in (int, float) and v == v and abs(v) < 1e9:
                    sl.setValue(max(lo, min(hi, round(v))))
                F.set_verbatim(num, unit.replace("{}", str(sl.value())))
            put(v)
            sl.valueChanged.connect(lambda n: (put(n), self._put(key, n)))
            row.addWidget(lab, 1); row.addWidget(num)
            self.body.addLayout(row); self.body.addWidget(sl)
            self.set_[key] = put
            return
        e = QLineEdit(); e.setFont(F.font(12)); e.setFixedHeight(30)
        e.setStyleSheet(F.field_css()); e.setAccessibleName(title)

        def fill(v):
            t = "" if v is None else f"{v:g}" if type(v) is float else str(v)
            if e.text() != t:
                e.setText(t); e.setCursorPosition(0)
        fill(v)

        def typed(t):
            if kind == "text":
                self._put(key, t)
                return
            try:
                n = float(t.strip().replace(",", "."))
                n = int(n) if n == int(n) else n
            except (ValueError, OverflowError):
                self._bad.add(key)
                self._valid()
                return
            self._bad.discard(key)
            self._put(key, n)
        e.textEdited.connect(typed)
        self.body.addWidget(lab); self.body.addWidget(e)
        self.set_[key] = fill

    def _put(self, key, value) -> None:
        """A field has changed: the JSON follows."""
        if self._mine:
            return
        try:
            c = W.parse_config(self.edit.toPlainText())
        except W.WidgetError:                         # half-typed JSON: the fields are what counts now
            c = self._last
        self._mine = True
        self.edit.setPlainText(self._text({**c, key: value}))
        self._mine = False
        self._valid()

    def _typed(self) -> None:
        """The JSON was typed in: the fields follow."""
        if self._mine:
            return
        c = self._valid()
        if c is not None:
            self._mine = True
            self._bad.clear()
            for key, put in self.set_.items():
                put(c.get(key, self.defaults.get(key)))
            self._mine = False
            self._valid()

    def _show_raw(self) -> None:
        self.raw.setVisible(self.raw.isHidden())
        self.grow()
        F.soon(self, 0, lambda: self.page_area.ensureWidgetVisible(self.raw if not self.raw.isHidden() else self.more))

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
        self.ok.setEnabled(c is not None and not self._bad)
        if c is not None:
            self._last = c
            if self.pic is not None:
                self.pic.show_config(c)
        return c

    def accept(self):
        c = self._valid()
        if c is None or self._bad:
            return
        h = self.height_.value()
        self._forget(self.record["config"], c)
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
        self.body.addWidget(MC.CardPicture(record["module"], record["config"], ground=True))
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
        self.S, self.state, self.cards = S, state, cards
        self.library = cards.library if cards is not None else W.Library()
        v = QVBoxLayout(self); v.setContentsMargins(*F.PAGE_MARGINS); v.setSpacing(F.PAGE_SPACING)
        v.addWidget(S.heading("Мини-приложения"))
        v.addWidget(S.note("Встроенные мини-приложения и модули MagicMirror² (zip или папка) — во втором окне панели."))
        v.addWidget(S.section("На панели"))
        self.mine = MC.Board()
        self.mine.ordered.connect(self._order)
        self.mine.taken.connect(lambda m: QTimer.singleShot(0, lambda: self.library.switch(m, False)))
        self.mine.opened.connect(self.setup)
        v.addWidget(self.mine)
        self.none = S.note("Мини-приложений пока нет")
        v.addWidget(self.none)
        self.again = S.button("Вернуть стартовый набор", lambda: QTimer.singleShot(0, lambda: W.restore_start(self.library)))
        self.again_what = quiet_line(", ".join(unit_title(n) for n in W.START_SET))
        v.addWidget(self.again, 0, Qt.AlignmentFlag.AlignLeft)
        v.addWidget(self.again_what)
        self.elsewhere = S.note("")                    # on, and nothing to do on the chosen TV: why it isn't seen
        v.addWidget(self.elsewhere)
        self.later = S.note("")                        # on, and waiting for the TV to be connected
        v.addWidget(self.later)
        self.beside = S.note("")                       # on, and the panel has the same keys (Cards.repeats)
        v.addWidget(self.beside)
        self.beside_how = S.note("")                   # and what to do about it: "Quick keys" can be given other keys
        v.addWidget(self.beside_how)
        self._twice: list[str] = []
        state.changed.connect(self._changed)
        self.more_title = S.section("Добавить")
        v.addWidget(self.more_title)
        self.more = MC.Shelf()
        v.addWidget(self.more)
        v.addSpacing(6)
        v.addWidget(S.note("FlingPort с проектом MagicMirror не связан; свои модули можно добавить ниже."))
        row = QHBoxLayout(); row.setSpacing(8)
        row.addWidget(S.button("Добавить zip…", self._pick_zip))
        row.addWidget(S.button("Добавить папку…", self._pick_folder))
        row.addStretch(1)
        v.addLayout(row)
        links = QHBoxLayout()
        links.setSpacing(4)
        links.addWidget(S.link_button("Найти модули…", MODULES_URL))
        links.addWidget(S.link_button("Как сделать своё мини-приложение", GUIDE_URL.format(".ru" if F.LANG == "ru" else "")))
        links.addStretch(1)
        v.addLayout(links)
        v.addStretch(1)
        self.library.listeners.append(self.fill)
        self.fill()

    def fill(self):
        lib = self.library
        on = CG.units(lib.records)                     # one tile for one card (fling_cardgroups)
        self.mine.fill([(n, unit_title(n), rs[0]["config"]) for n, rs in on],
                       {"setup": "Настроить…", "minus": "Убрать", "drag": "Перетащите плитку, чтобы переставить"})
        self.mine.setVisible(bool(on))
        self.none.setText("Список мини-приложений не прочитался. Копия сохранена." if lib.damaged else
                          "Все мини-приложения выключены" if lib.packages() else "Мини-приложений пока нет")
        self.none.setVisible(not on)
        for w in (self.again, self.again_what):
            w.setVisible(all(n in lib.drawn for n, _ in on))
        self._say_elsewhere()
        tiles, self._twice, self._spare = [], self._repeats(), self._spares()
        paths = {os.path.basename(p): p for p in W.bundled()}
        have = {W.key_of(r["module"]) for r in lib.records}
        names = CG.offers(lib.records, [m for m in paths if W.key_of(m) not in have or CG.of(m)])
        # One that is on and shows nothing (the remote has its keys) is in the list above, with the gear on its tile
        # and a line that says why: offered here as well, it was to the eye the same card twice.
        for n in names:
            m = CG.GROUPS[n].base[0] if n in CG.GROUPS else n
            if m in W.VOLUME_CARDS and spare(self.cards, m):
                continue
            r = lib.get(m)                             # added once and off now: its settings wait for it
            config = r["config"] if r else W.bundled_start(paths[m], "en" if F.LANG != "ru" else "ru").get("config", {})
            old = any(not x["enabled"] for x in CG.members(lib.records, n, on=False)) and m not in self._twice
            tiles.append(MC.AddTile(m, unit_title(n), unit_desc(n), config,
                                    lambda n=n: QTimer.singleShot(0, lambda: self.add_unit(n)),
                                    (lambda n=n: self._remove(n)) if old and m not in lib.drawn else None))
        self.more.fill(tiles)
        self.more_title.setVisible(bool(tiles)); self.more.setVisible(bool(tiles))

    def _repeats(self) -> list[str]:
        """Modules that are on and only repeat what the panel has."""
        return [r["module"] for r in self.library.records if CG.shown(r) and self.cards is not None and self.cards.repeats(r["module"])]

    def _spares(self) -> list[str]:
        return [*self._repeats(), *(m for m in W.VOLUME_CARDS if spare(self.cards, m))]

    def _changed(self):
        """The TV, or the panel's volume row, may have come or gone."""
        if self._spare != self._spares():
            self.fill()
        else:
            self._say_elsewhere()

    def showEvent(self, e):                            # the panel may have been arranged on another page meanwhile
        super().showEvent(e)
        self._changed()

    def _say_elsewhere(self):
        twice, on = self._repeats(), [r for r in self.library.records if CG.shown(r)]
        # the card of "Quick keys" is said in its own words below: it can be given other keys
        keys = next((n for n, rs in CG.units(on) if any(r["module"] == KEYS for r in rs)), None)
        fits = lambda r: TV.fits(self.state, {**r, "auto": False}, [o["module"] for o in on if o is not r])
        off = [n for n, rs in CG.units(on) if not any(r["module"] in twice or fits(r) for r in rs)] if self.state.device else []
        same = [n for n, rs in CG.units(on) if all(r["module"] in twice for r in rs)]
        later = [m for m in off if TV.not_yet(self.state, m)]
        for lab, line, names in ((self.elsewhere, "Не для выбранного ТВ: {n}", [m for m in off if m not in later]),
                                 (self.later, "После подключения ТВ: {n}", later),
                                 (self.beside, "Уже есть в пульте: {n}", [n for n in same if n != keys])):
            text = F.tr(line).replace("{n}", ", ".join(map(unit_title, names))) if names else ""
            if text != lab.text():
                lab.setText(text)
            lab.setVisible(bool(names))
        how = F.tr(HOW_KEYS).replace("{n}", unit_title(keys)) if keys in same else ""
        if how != self.beside_how.text():
            self.beside_how.setText(how)
        self.beside_how.setVisible(bool(how))

    def _order(self, name: str, before: str) -> None:
        """Dropped before another card, or last: among those that are on; the others keep their places."""
        if not before:
            mine = {r["module"] for r in CG.members(self.library.records, name, on=False)}
            names = [r["module"] for r in self.library.records if r["module"] not in mine]
            on = [r["module"] for r in self.library.records if CG.shown(r) and r["module"] not in mine]
            i = names.index(on[-1]) + 1 if on else len(names)
            before = names[i] if i < len(names) else ""
        self.library.put_before(name, before or None)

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

    def add_unit(self, n: str):
        """"Add" in the list: a module, or a group's id with what it comes with. One that is on and has nothing to
        show, since the remote has it all, asks what else it should do."""
        lib = self.library
        if n not in CG.GROUPS:
            r = lib.get(n)
            if r is None:
                self.add_included(next(p for p in W.bundled() if os.path.basename(p) == n))
            else:
                lib.switch(n, True)
            return
        if CG.lead(lib.records, n) is None:
            known, lack = CG.members(lib.records, n, on=False), CG.missing(lib.records, n)
            if known:
                lib.switch(n, True)
            if not known or n == "tv":
                self._install([m for m in lack if m != W.DIM_CARD])      # dimming comes with the timer
        name = CG.GROUPS[n].base[0]
        if self.cards is not None and self.cards.repeats(name):
            self.setup_one(name)

    def _install(self, names: list):
        for n in names:
            for p in W.bundled():
                if os.path.basename(p) == n:
                    self._add_own(p) or self.add(p)

    def add_included(self, path: str):
        """"Add" in the list. One that can show nothing before it is set up (Wi-Fi for guests) asks right away."""
        r = self._add_own(path) or self.add(path)
        if r is not None and setup_invite(r):
            self.setup(r["module"])

    def _add_own(self, path: str) -> dict | None:
        """FlingPort's own card that needs no site: nothing to ask about, it is FlingPort itself that
        would press the keys. One with sites, and any other module, asks first (add)."""
        try:
            return CM.install(self.library, path)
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
        if name in self.library.drawn and self.cards is not None:
            self.cards.open_setup(name)
            return
        gid = CG.of(name)
        if gid is None:
            self.setup_one(name)
            return
        dlg = GroupDialog(self.library, gid, self.window())
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        self.set_group(dlg.ticked())
        if dlg.asked:
            self.setup_one(dlg.asked)

    def set_group(self, want: dict):
        """{module: shown}. A module without a record gets one only when that says something new."""
        lib = self.library
        gid = CG.of(next(iter(want), ""))
        if gid and not any(want.values()):
            if CG.lead(lib.records, gid) is not None:
                lib.switch(gid, False)                 # nothing is left of it: hidden, and "Add" brings back what was on
            return
        for m, on in want.items():
            if lib.get(m) is None and on != (m == W.DIM_CARD):
                self._install([m])
            r = lib.get(m)
            if r is not None and r["enabled"] != on:
                lib.update(m, enabled=on)

    def setup_one(self, name: str):
        r = self.library.get(name)
        import fling_miniforms
        form = WifiDialog if is_wifi(name) else fling_miniforms.form_for(name)
        if r and form and form(self.library, r, self.window()).exec() != form.MORE:
            return
        r = self.library.get(name)
        if r:
            SetupDialog(self.library, r, self.window()).exec()

    def _remove(self, name: str):
        q = F.tr("Удалить мини-приложение «{n}» вместе с его данными?").replace("{n}", unit_title(name))
        if F.ask(self.window(), q, "Удалить"):
            for r in CG.members(self.library.records, name, on=False):
                self.library.remove(r["module"])
