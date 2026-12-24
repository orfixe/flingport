# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Smart View for Samsung TVs (Tizen, 2016 and later), with FlingPort's extras.

Samsung's Smart View is three things, and FlingPort does all three plus more:

  * Screen mirroring. On a Samsung TV this is plain Miracast (Wi-Fi Display), which the
    computer's own OS speaks: Windows through its Cast panel (Win+K), Linux through
    gnome-network-displays (its daemon's D-Bus API; FlingPort runs it, it doesn't link it).
  * The remote. Tizen TVs take keys, text and app launches over a local WebSocket
    (wss://TV:8002, older sets ws://TV:8001). The first time, the TV asks "Allow?" and
    then hands out a token that FlingPort keeps, so it never asks again.
  * Media. Videos, photos and music from this computer and web links go to the TV's
    DLNA renderer (UPnP AVTransport), so the TV plays them itself at full quality while
    the computer stays free.

Extras over Smart View: turn the TV on over the network (Wake-on-LAN) and mirror in
one step, the installed apps list, typing into the TV, opening a link in the TV's
browser, the keyboard as a remote while the window is focused, and a check whether this
computer can mirror at all (Wi-Fi + graphics drivers).

Nothing here is a VPN, proxy or open port to the internet: the file server answers only
the selected TV's address, serves only the one file picked, and stops with the window.

There is no window of its own: Samsung and Miracast TVs are listed in the main TV chooser
and driven from the main panel through `Hub` (State.sv).

fling_app binds itself as F right after the import (like fling_tailscale)."""
from __future__ import annotations

import base64
import html
import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal

import fling_firewall as FW           # is Windows keeping the TV from the files?
import fling_finder as FF            # the search itself
import fling_keepawake as KA
import fling_keys as KV              # the key vault: Samsung tokens, LG keys
import fling_nettv as NT            # LG, Roku, Philips, Panasonic: their own network remotes
import fling_platform as P
import fling_tvtrust as TR           # where a kept key may be sent

F = None          # fling_app, set by fling_app right after the import

WS_PORT_TLS, WS_PORT = 8002, 8001
DLNA_PORT = 9197
CHANNEL = "/api/v2/channels/samsung.remote.control"
LINK_RETRY_S = 30     # the TV answers but its remote is down: one reconnect at most this often (Hub.link_up)
HELD_S = 4.0          # a key pressed while the remote's link was down goes once it is back this soon

BROWSER_APP = "org.tizen.browser"

NO_KEY = "На этом ТВ нет такой кнопки"
ONLY_ANDROID = "Это работает только на Android TV."
REFUSED = "ТВ отклонил команду"
# A Samsung that doesn't say whether it is on (no PowerState in its description: UE50NU7002) goes
# on answering for a while after it was turned off, and takes the remote's link: seen from 10 to
# 95 s after the key, nothing by 136 s. To FlingPort it looked on. For this long after FlingPort's
# own "off" such a TV counts as off (Hub.off_lately).
OFF_WINDOW_S = 120
AFTERGLOW_S = 180
SAYS_POWER: dict[str, bool] = {}    # address → its description tells PowerState (device_info)
NO_ANSWER = "ТВ не отвечает — он выключен или в другой сети."
VPN_IN_THE_WAY = "VPN не пускает в домашнюю сеть. Разрешите в нём доступ к локальной сети."     # fling_devices' text
# why a TV that was paired asks again (fling_tvtrust)
AGAIN = "У ТВ новый адрес или новый сертификат. Разрешите подключение на его экране ещё раз."
PHRASES = [
    ("FlingPort — Smart View", "FlingPort — Smart View"),
    ("Smart View…", "Smart View…"),
    ("Телевизор Samsung", "Samsung TV"),
    ("Искать", "Search"),
    ("Ищу телевизоры Samsung…", "Looking for Samsung TVs…"),
    ("Телевизоры Samsung не найдены. Проверьте, что ТВ включён и в той же сети, или добавьте его по IP.",
     "No Samsung TVs found. Make sure the TV is on and on the same network, or add it by IP."),
    ("Телевизоры не найдены ни в сети, ни по Wi‑Fi Direct. Включите ТВ и на нём «Screen Mirroring» («Зеркальное отображение»).",
     "No TVs found on the network or over Wi‑Fi Direct. Turn the TV on and open “Screen Mirroring” on it."),
    ("Найдено телевизоров Samsung: {n}", "Samsung TVs found: {n}"),
    ("Найдено: {n} в сети, {m} по Wi‑Fi Direct", "Found: {n} on the network, {m} over Wi‑Fi Direct"),
    ("{name} найден по Wi‑Fi Direct: доступен только повтор экрана. Для пульта, приложений и файлов нужна общая сеть с ТВ.",
     "{name} was found over Wi‑Fi Direct: only screen mirroring is available. The remote, apps and "
     "files need a shared network with the TV."),
    ("Повтор экрана", "Mirror screen"),
    ("Остановить повтор экрана", "Stop mirroring"),
    ("Экран компьютера на ТВ по Miracast — как Smart View.",
     "This computer's screen on the TV over Miracast, like Smart View."),
    ("В окне «Трансляция» выберите {name}. Если ТВ спросит разрешение — нажмите «Разрешить» пультом.",
     "In the “Cast” panel, choose {name}. If the TV asks for permission, press “Allow” on its remote."),
    ("Этот компьютер не поддерживает Miracast: нужен Wi‑Fi и драйверы с «Wireless Display». Пульт, приложения и файлы работают и так.",
     "This computer can't do Miracast: it needs Wi‑Fi and drivers with “Wireless Display”. The remote, apps and files work anyway."),
    ("Для повтора экрана на Linux нужен gnome-network-displays. Установите его из магазина приложений или Flathub.",
     "Mirroring on Linux needs gnome-network-displays. Install it from your app store or Flathub."),
    ("Открываю gnome-network-displays — выберите в нём {name}.",
     "Opening gnome-network-displays — choose {name} there."),
    ("Подключаюсь к {name}…", "Connecting to {name}…"),
    ("Повтор экрана на {name} запущен.", "Mirroring to {name} started."),
    ("Включить", "Turn on"),
    ("Выключить", "Turn off"),
    ("Источник", "Input"),
    ("Пульт", "Remote"),
    ("Приложения", "Apps"),
    ("На ТВ", "To the TV"),
    ("Видео, фото, музыка…", "Video, photo, music…"),
    ("Ссылка из буфера", "Link from clipboard"),
    ("Ссылку в браузер", "Link to the browser"),
    ("Текст — Enter отправляет", "Text — Enter sends"),
    ("IP-адрес Samsung, например 192.168.1.60", "Samsung's IP address, e.g. 192.168.1.60"),
    ("Добавить", "Add"),
    ("Подключено к {name}", "Connected to {name}"),
    ("Нажмите «Разрешить» на экране ТВ", "Press “Allow” on the TV screen"),
    ("ТВ не разрешил подключение. Разрешите Fling на ТВ: Общие → Диспетчер внешних устройств → Диспетчер "
     "подключения устройств.",
     "The TV refused the connection. Allow Fling on the TV: General → External Device Manager → Device Connection "
     "Manager."),
    ("ТВ не отвечает — он выключен или в другой сети.", "The TV doesn't answer — it's off or on another network."),
    ("Включаю {name}…", "Turning {name} on…"),
    ("FlingPort ещё не знает, как включить этот ТВ. Включите его пультом один раз.",
     "FlingPort can't turn this TV on yet. Turn it on with its remote once."),
    ("Чтобы включать по сети, на ТВ: Общие → Сеть → Экспертные настройки → «Включение с моб. устройства».",
     "To turn on over the network, on the TV: General → Network → Expert Settings → “Power On with Mobile”."),
    ("В буфере обмена нет ссылки.", "There's no link on the clipboard."),
    ("Отправляю на ТВ: {title}", "Sending to the TV: {title}"),
    ("ТВ не принял файл: {err}", "The TV didn't accept the file: {err}"),
    ("ТВ не поддерживает DLNA или он выключен.", "The TV doesn't support DLNA or it's off."),
    ("Пауза", "Pause"), ("Играть", "Play"), ("Стоп", "Stop"),
    ("Miracast · Wi‑Fi Direct — только повтор экрана", "Miracast · Wi‑Fi Direct — screen mirroring only"),
("Подключаюсь к ТВ…", "Connecting to the TV…"),
    ("Samsung · ТВ не отвечает", "Samsung · the TV doesn't answer"),
    (" · ТВ не отвечает", " · the TV doesn't answer"),
    ("Подтвердите на экране ТВ", "Confirm on the TV screen"),
    (AGAIN, "The TV has a new address or a new certificate. Allow the connection on its screen once more."),
    ("ТВ не разрешил подключение", "The TV didn't allow the connection"),
    (REFUSED, "The TV refused the command"),
    (ONLY_ANDROID, "This works only on Android TV."),
    ("Этот ТВ не принимает текст", "This TV doesn't take text"),
    ("Этот ТВ не открывает ссылки", "This TV doesn't open links"),
    ("Этот ТВ не принимает файлы", "This TV doesn't take files"),
    ("Этот ТВ не включается по сети", "This TV can't be turned on over the network"),
    ("Этого приложения нет на ТВ.", "This app isn't on the TV."),
    (NO_KEY, "This TV has no such key"),
    ("Нет соединения с ТВ", "No connection to the TV"),
    ("На этот ТВ можно отправить видео, музыку или фото.", "This TV takes videos, music and photos."),
    ("На Samsung это приложение открывается только пультом ТВ.",
     "On a Samsung this app opens only with the TV's own remote."),
    ("По Wi‑Fi Direct доступен только повтор экрана — нажмите «Повтор экрана».",
     "Over Wi‑Fi Direct only screen mirroring works — press “Mirror screen”."),
    ("На Samsung можно отправить видео, музыку или фото.", "You can send videos, music or photos to a Samsung."),
    ("Экран ТВ: {w}×{h}, без растяжения.", "The TV's screen: {w}×{h}, not stretched."),
    ("Играть / пауза", "Play / Pause"), ("Без звука", "Mute"), ("Тише", "Volume down"),
    ("Громче", "Volume up"), ("Канал назад", "Channel down"), ("Канал вперёд", "Channel up"),
    ("Гр −", "Vol −"), ("Гр +", "Vol +"), ("Назад", "Back"), ("Домой", "Home"), ("Меню", "Menu"),
    ("Клавиши пульта: стрелки, Enter, Backspace — назад, Home, +/− — громкость.",
     "Keyboard as a remote: arrows, Enter, Backspace = back, Home, +/− = volume."),
    ("Медиа (*.mp4 *.mkv *.mov *.avi *.webm *.m4v *.ts *.mp3 *.m4a *.flac *.wav *.ogg *.aac *.jpg *.jpeg *.png *.gif *.bmp *.webp);;Все файлы (*)",
     "Media (*.mp4 *.mkv *.mov *.avi *.webm *.m4v *.ts *.mp3 *.m4a *.flac *.wav *.ogg *.aac *.jpg *.jpeg *.png *.gif *.bmp *.webp);;All files (*)"),
]
PHRASES += NT.PHRASES                     # Kodi, DLNA


def _t(ru: str, **kw) -> str:
    s = F.tr(ru) if F else ru
    return s.format(**kw) if kw else s


# ---- discovery

_SSDP_ST = ("urn:samsung.com:device:RemoteControlReceiver:1",
            "urn:schemas-upnp-org:device:MediaRenderer:1")


_power_at: dict[str, float] = {}    # address → when FlingPort last sent its power key, any way
_back_at: dict[str, float] = {}     # address → when it answered again after a silence
_silent: set[str] = set()


def power_sent(ip: str):
    _power_at[ip] = time.monotonic()


def heard(ip: str, answers: bool | None):
    """What the regular check (State.check_online) found: a TV that goes off is silent for some seconds, then
    answers again from its standby."""
    if answers is False:
        _silent.add(ip)
    elif answers and ip in _silent:
        _silent.discard(ip)
        _back_at[ip] = time.monotonic()


def afterglow(ip: str) -> bool:
    """A TV without PowerState answers, but perhaps from its standby: FlingPort sent its power key, or it came
    back from a silence, less than AFTERGLOW_S ago. "Off" is a toggle there: nobody who isn't looking sends it.
    What can't be seen: that somebody has just turned it off with its own remote."""
    now = time.monotonic()
    return SAYS_POWER.get(ip) is False and any(now - at.get(ip, -1e9) < AFTERGLOW_S for at in (_power_at, _back_at))


def device_info(ip: str, timeout: float = 2.5) -> dict | None:
    """The TV's own description from http://TV:8001/api/v2/ — None if it isn't a Tizen TV."""
    try:
        d = json.loads(NT.http("GET", f"http://{ip}:{WS_PORT}/api/v2/", timeout=timeout))
    except Exception:
        return None
    dev = d.get("device") or {}
    if not dev:
        return None
    name = html.unescape(dev.get("name") or d.get("name") or "Samsung TV")
    SAYS_POWER[ip] = bool(dev.get("PowerState"))
    return {
        "ip": ip,
        "name": name,
        "model": dev.get("modelName") or dev.get("model") or "",
        "mac": (dev.get("wifiMac") or "").lower(),
        "power": dev.get("PowerState") or "on",
        "tls": str(dev.get("TokenAuthSupport", "")).lower() == "true",
        "os": dev.get("OS") or "Tizen",
    }


def search(emit, stop, dlna: dict) -> tuple[list[dict], str]:
    """Every TV with a network remote of its own (Samsung, LG, Roku, Philips, Panasonic, Vizio,
    Bravia, VIDAA, Kodi, DLNA): each goes to `emit([tv])` as soon as it said what it is.
    SSDP first; then mDNS (Vizio SmartCast) and ARP neighbours on brand ports (:7345 / :36669).
    `dlna`: gets the renderers' addresses {ip: location}.
    → (all of them, "" or why there may be none: "offline" | "vpn")."""
    def answers():
        seen = set()
        for text, ip in NT.ssdp_search(dict.fromkeys(_SSDP_ST + NT.SSDP_ST), stop=stop):
            seen.add(ip)
            loc = re.search(r"(?im)^location:\s*(\S+)", text)
            if loc and re.search(r"(?im)^st:.*MediaRenderer", text):
                dlna[ip] = loc.group(1)
            yield text, ip
        # Vizio / VIDAA often skip SSDP: mDNS + ARP brand-port fingerprint
        if not stop.is_set():
            for text, ip in NT.brand_extra_answers_live(skip=seen, stop=stop):
                seen.add(ip)
                yield text, ip
    seen, out = FF.net_search(emit, stop, answers(), look, NT.fakes_connects, NT.says_webos)
    if out or stop.is_set():
        return out, ""
    return out, "offline" if not NT.home_cards() else "vpn" if NT.shut_out(
        seen, lambda ip: NT.arp_nudge(ip) or KA.neighbour_mac(ip)) else ""


def look(ip: str, hints: str = "", location: str = "", faked=None) -> dict | None:
    """What kind of TV with its own network remote is at this address (NT.identify, and Samsung)."""
    def samsung():
        info = device_info(ip)
        return info and dict(info, kind="samsung")
    d = NT.identify(ip, hints, location, faked, more={"samsung": samsung})
    if d and not d.get("mac") and (hw := KA.neighbour_mac(ip)):
        d["hw"] = hw                                    # the card seen at its address: fling_app.moved_device
    return d


def discover(timeout: float = 3.0) -> list[dict]:
    """The Samsung TVs that answer an SSDP search."""
    ips = {ip for text, ip in NT.ssdp_search(_SSDP_ST, timeout) if re.search("samsung|MediaRenderer", text, re.I)}
    return [tv for tv in map(device_info, sorted(ips)[:64]) if tv]


# ---- Wake-on-LAN

wake = NT.wake


# ---- mirroring (Miracast)


# Windows' own list of Wi-Fi Direct (Miracast) displays, as its Cast panel shows; no shared network
# needed. Only those in range (IsPresent): Windows remembers every display it ever connected to.
_WFD_PS = r"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$m = ([System.WindowsRuntimeSystemExtensions].GetMethods() | ? { $_.Name -eq 'AsTask' -and
      $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
[void][Windows.Devices.Enumeration.DeviceInformation, Windows.Devices.Enumeration, ContentType = WindowsRuntime]
[void][Windows.Devices.Enumeration.DeviceInformationCollection, Windows.Devices.Enumeration, ContentType = WindowsRuntime]
$p = [System.Collections.Generic.List[string]]::new(); $p.Add('System.Devices.Aep.DeviceAddress')
$op = [Windows.Devices.Enumeration.DeviceInformation]::FindAllAsync(
  'System.Devices.Aep.ProtocolId:="{0407d24e-53de-4c9a-9ba1-9ced54641188}" AND System.Devices.Aep.IsPresent:=System.StructuredQueryType.Boolean#True', $p,
  [Windows.Devices.Enumeration.DeviceInformationKind]::AssociationEndpoint)
$t = $m.MakeGenericMethod([Windows.Devices.Enumeration.DeviceInformationCollection]).Invoke($null, @($op))
[void]$t.Wait(12000)
$out = @(foreach ($d in $t.Result) { @{ name = $d.Name; addr = [string]$d.Properties['System.Devices.Aep.DeviceAddress'] } })
ConvertTo-Json -Compress -InputObject $out
"""


def miracast_sinks(stop=None) -> list[dict]:
    """Windows: Miracast displays in range over Wi-Fi Direct, as [{name, addr}]. `stop` (a
    threading.Event) ends PowerShell at once."""
    if not P.IS_WIN or P.UPDATING:
        return []
    try:
        ps = P.popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                      "-Command", _WFD_PS], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        end, out = time.monotonic() + 25, b""
        while True:
            try:
                out = ps.communicate(timeout=0.3)[0]
                break
            except subprocess.TimeoutExpired:
                if (stop and stop.is_set()) or time.monotonic() > end:
                    ps.kill()
                    ps.communicate()
                    return []
        data = json.loads(out.decode("utf-8", errors="replace").strip() or "[]")
    except Exception as e:
        print("smartview: miracast list", e, flush=True)
        return []
    if isinstance(data, dict):
        data = [data]
    seen, sinks = set(), []
    for d in data or []:
        name = (d.get("name") or "").strip()
        if name and name not in seen:
            seen.add(name)
            sinks.append({"name": name, "addr": d.get("addr") or "", "kind": "miracast", "ip": ""})
    return sinks


# Windows often gives a Miracast TV a 4:3 mode such as 1152x864: the picture is huge and
# stretched. After "Mirror", FlingPort watches for the display that appears and moves it to the
# largest 16:9 mode it offers (4K or 2K when the TV and Windows allow it, usually 1920x1080).
# Displays that were there before are never touched.

def _devmode_type():
    import ctypes
    from ctypes import wintypes

    class DEVMODE(ctypes.Structure):
        _fields_ = [("dmDeviceName", wintypes.WCHAR * 32), ("dmSpecVersion", wintypes.WORD),
                    ("dmDriverVersion", wintypes.WORD), ("dmSize", wintypes.WORD),
                    ("dmDriverExtra", wintypes.WORD), ("dmFields", wintypes.DWORD),
                    ("dmPositionX", ctypes.c_long), ("dmPositionY", ctypes.c_long),
                    ("dmDisplayOrientation", wintypes.DWORD), ("dmDisplayFixedOutput", wintypes.DWORD),
                    ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short),
                    ("dmYResolution", ctypes.c_short), ("dmTTOption", ctypes.c_short),
                    ("dmCollate", ctypes.c_short), ("dmFormName", wintypes.WCHAR * 32),
                    ("dmLogPixels", wintypes.WORD), ("dmBitsPerPel", wintypes.DWORD),
                    ("dmPelsWidth", wintypes.DWORD), ("dmPelsHeight", wintypes.DWORD),
                    ("dmDisplayFlags", wintypes.DWORD), ("dmDisplayFrequency", wintypes.DWORD),
                    ("dmICMMethod", wintypes.DWORD), ("dmICMIntent", wintypes.DWORD),
                    ("dmMediaType", wintypes.DWORD), ("dmDitherType", wintypes.DWORD),
                    ("dmReserved1", wintypes.DWORD), ("dmReserved2", wintypes.DWORD),
                    ("dmPanningWidth", wintypes.DWORD), ("dmPanningHeight", wintypes.DWORD)]
    return DEVMODE


_DEVMODE = None


def _devmode(dev: str, mode: int):
    import ctypes
    global _DEVMODE
    _DEVMODE = _DEVMODE or _devmode_type()
    dm = _DEVMODE()
    dm.dmSize = ctypes.sizeof(dm)
    return dm if ctypes.windll.user32.EnumDisplaySettingsW(dev, mode, ctypes.byref(dm)) else None


def win_displays() -> dict:
    """Windows: displays on the desktop, {device: (width, height, [modes])}."""
    if not P.IS_WIN:
        return {}
    import ctypes
    from ctypes import wintypes

    class DISPLAY_DEVICE(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("DeviceName", wintypes.WCHAR * 32),
                    ("DeviceString", wintypes.WCHAR * 128), ("StateFlags", wintypes.DWORD),
                    ("DeviceID", wintypes.WCHAR * 128), ("DeviceKey", wintypes.WCHAR * 128)]
    u = ctypes.windll.user32
    out, i = {}, 0
    while True:
        dd = DISPLAY_DEVICE()
        dd.cb = ctypes.sizeof(dd)
        if not u.EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
            break
        i += 1
        if not dd.StateFlags & 0x1:                       # DISPLAY_DEVICE_ATTACHED_TO_DESKTOP
            continue
        cur = _devmode(dd.DeviceName, -1)
        if not cur:
            continue
        modes, j = set(), 0
        while True:
            m = _devmode(dd.DeviceName, j)
            if not m:
                break
            modes.add((m.dmPelsWidth, m.dmPelsHeight))
            j += 1
        out[dd.DeviceName] = (cur.dmPelsWidth, cur.dmPelsHeight, sorted(modes))
    return out


def _is_wide(w: int, h: int) -> bool:
    return bool(h) and abs(w / h - 16 / 9) < 0.02


def best_tv_mode(modes) -> tuple | None:
    """The largest 16:9 mode up to 3840x2160 (4K, 2K or 1080p — whatever is offered)."""
    wide = [(w, h) for w, h in modes if _is_wide(w, h) and w <= 3840]
    return max(wide, default=None)


def set_display_mode(dev: str, w: int, h: int) -> bool:
    import ctypes
    dm = _devmode(dev, -1)
    if not dm:
        return False
    dm.dmPelsWidth, dm.dmPelsHeight = w, h
    dm.dmFields = 0x00080000 | 0x00100000                 # DM_PELSWIDTH | DM_PELSHEIGHT
    return ctypes.windll.user32.ChangeDisplaySettingsExW(dev, ctypes.byref(dm), None, 0x1, None) == 0


def fix_display(dev: str) -> tuple | None:
    """Move `dev` to its best 16:9 mode. (device, w, h, changed) or None if it's gone."""
    d = win_displays().get(dev)
    if not d:
        return None
    w, h, modes = d
    best = best_tv_mode(modes)
    if best and (w, h) != best and set_display_mode(dev, *best):
        return dev, best[0], best[1], True
    return dev, w, h, False


def fix_new_tv_display(before: set) -> tuple | None:
    """The display that appeared since `before`, moved to 16:9; None while none has."""
    for dev in win_displays():
        if dev not in before:
            return fix_display(dev)
    return None


# Picks the TV in Windows' Cast panel (opened by Win+K) through UI Automation, so mirroring
# is one click in FlingPort. Skips when the panel already shows a connection (no accidental
# disconnect) and never clicks anything but an item named exactly like the TV.
_CAST_PICK_PS = r"""
param([string]$Name)
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$root = [System.Windows.Automation.AutomationElement]::RootElement
$deadline = (Get-Date).AddSeconds(15)
while ((Get-Date) -lt $deadline) {
  $all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants,
    (New-Object System.Windows.Automation.PropertyCondition(
      [System.Windows.Automation.AutomationElement]::NameProperty, $Name)))
  foreach ($e in $all) {
    $ct = $e.Current.ControlType.ProgrammaticName
    if ($ct -notmatch 'ListItem|Button') { continue }
    $panel = [System.Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($e)
    $busy = $false
    foreach ($word in 'Disconnect','Отключить','Отключиться','Connected','Подключено') {
      $hit = $panel.FindFirst([System.Windows.Automation.TreeScope]::Subtree,
        (New-Object System.Windows.Automation.PropertyCondition(
          [System.Windows.Automation.AutomationElement]::NameProperty, $word)))
      if ($hit) { $busy = $true }
    }
    if ($busy) { 'already'; exit 0 }
    $p = $null
    if ($e.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$p)) { $p.Invoke(); 'picked'; exit 0 }
    if ($e.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$p)) { $p.Select(); 'picked'; exit 0 }
  }
  Start-Sleep -Milliseconds 400
}
'notfound'
"""


def cast_pick(name: str) -> str:
    """'picked' / 'already' / 'notfound' / 'error'."""
    if not P.IS_WIN or not name:
        return "error"
    try:
        # The name comes from the TV (Wi-Fi Direct): it reaches PowerShell as data in an
        # environment variable, never inside the command text. Doubling ' was not enough:
        # PowerShell also ends a '…' string at the typographic quotes ‘ ’ ‚ ‛.
        env = {**os.environ, "FLING_CAST_NAME": name}
        out = P.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                     "-Command", f"& {{{_CAST_PICK_PS}}} -Name $env:FLING_CAST_NAME"],
                    capture_output=True, timeout=25, env=env)
        res = out.stdout.decode("utf-8", errors="replace").strip().splitlines()
        return res[-1] if res else "error"
    except Exception as e:
        print("smartview: cast pick", e, flush=True)
        return "error"


def _send_win_k() -> bool:
    try:
        import ctypes
        u = ctypes.windll.user32
        VK_LWIN, VK_K, UP = 0x5B, 0x4B, 0x0002
        u.keybd_event(VK_LWIN, 0, 0, 0)
        u.keybd_event(VK_K, 0, 0, 0)
        u.keybd_event(VK_K, 0, UP, 0)
        u.keybd_event(VK_LWIN, 0, UP, 0)
        return True
    except Exception as e:
        print("smartview: Win+K", e, flush=True)
        return False


_GND_DEST = "org.gnome.NetworkDisplays.Manager"
_GND_PATH = "/org/gnome/NetworkDisplays/Manager"


def _gnd_displays() -> list[dict] | None:
    """Sinks the gnome-network-displays daemon sees: [{uuid, name, state, protocol}]."""
    gdbus = shutil.which("gdbus")
    if not gdbus:
        return None
    try:
        out = P.run([gdbus, "call", "--session", "--dest", _GND_DEST, "--object-path", _GND_PATH,
                     "--method", "org.freedesktop.DBus.Properties.Get", _GND_DEST, "Displays"],
                    capture_output=True, text=True, timeout=5)
    except Exception:
        return None
    if out.returncode != 0:
        return None
    sinks = []
    for chunk in re.findall(r"\{([^{}]*)\}", out.stdout):
        uuid = re.search(r"'uuid':\s*<'([^']*)'>", chunk)
        name = re.search(r"'display-name':\s*<'([^']*)'>", chunk)
        proto = re.search(r"'protocol':\s*<(?:uint32\s+)?(\d+)>", chunk)
        state = re.search(r"'state':\s*<(?:uint32\s+)?(\d+)>", chunk)
        if uuid:
            sinks.append({"uuid": uuid.group(1), "name": name.group(1) if name else "",
                          "protocol": int(proto.group(1)) if proto else 0,
                          "state": int(state.group(1)) if state else 0})
    return sinks


def _gnd_call(method: str, arg: str) -> str | None:
    gdbus = shutil.which("gdbus")
    if not gdbus:
        return None
    try:
        out = P.run([gdbus, "call", "--session", "--dest", _GND_DEST, "--object-path", _GND_PATH,
                     "--method", f"{_GND_DEST}.{method}", arg], capture_output=True, text=True, timeout=20)
    except Exception:
        return None
    if out.returncode != 0:
        return None
    m = re.search(r"'([^']*)'", out.stdout)
    return m.group(1) if m else ""


def _name_match(a: str, b: str) -> bool:
    a, b = re.sub(r"\W+", "", a.lower()), re.sub(r"\W+", "", b.lower())
    return bool(a and b) and (a in b or b in a)


def mirror_linux(tv_name: str) -> tuple[str, str | None]:
    """('started', unit) / ('opened', None) / ('missing', None)."""
    sinks = _gnd_displays()
    if sinks:
        # Miracast first (P2P = 1, MICE = 2); Chromecast (3) only if nothing else matches.
        for proto in ((1, 2), (3,)):
            for s in sinks:
                if s["protocol"] in proto and _name_match(s["name"], tv_name):
                    unit = _gnd_call("StartStream", s["uuid"])
                    if unit is not None:
                        return "started", unit
    for cmd in (["gnome-network-displays"], ["flatpak", "run", "org.gnome.NetworkDisplays"]):
        if shutil.which(cmd[0]):
            if cmd[0] == "flatpak":
                chk = P.run(["flatpak", "info", "org.gnome.NetworkDisplays"], capture_output=True)
                if chk.returncode != 0:
                    continue
            P.popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "opened", None
    return "missing", None


def stop_mirror_linux(unit: str) -> None:
    if unit:
        _gnd_call("StopStream", unit)


# ---- the remote (WebSocket)

def always_checked(ws) -> None:
    """No authority vouches for a TV: without a list of them every certificate comes to sslErrors."""
    c = ws.sslConfiguration()
    c.setCaCertificates([])
    ws.setSslConfiguration(c)



class SamsungRemote(QObject):
    """One WebSocket to the TV's remote-control channel. States: off, connecting, waiting
    (the TV shows "Allow?"), ready, denied, error."""
    state_changed = pyqtSignal(str)
    apps_changed = pyqtSignal(list)
    said = pyqtSignal(str)                      # the TV refused what was sent

    def __init__(self, tokens: dict, save_tokens):
        super().__init__()
        from PyQt6.QtWebSockets import QWebSocket
        self._QWebSocket = QWebSocket
        self.ws = None
        self.tv: dict | None = None
        self.state = "off"
        self.tokens = tokens
        self._save_tokens = save_tokens
        self._tried_plain = False
        self._ask = self._changed = False
        self.again = False               # paired before, but its key isn't sent to where it is now
        self._heartbeat = QTimer(self)
        self._heartbeat.setInterval(5000)
        self._heartbeat.timeout.connect(self._probe)
        self._pending_pings = None
        self._wait_timer = QTimer(self)
        self._wait_timer.setSingleShot(True)
        self._wait_timer.timeout.connect(self._on_wait)

    def _set(self, st: str):
        if st != self.state:
            if st == "ready":
                self._heartbeat.start()
            else:
                self._heartbeat.stop()
                self._pending_pings = None
            self.state = st
            self.state_changed.emit(st)

    def connect_to(self, tv: dict, plain: bool = False, ask: bool = False):
        """`ask`: without the key kept for this TV, so that the TV itself asks (fling_tvtrust)."""
        self.close()
        self.tv = tv
        self._ask, self._changed = ask, False
        self._tried_plain = plain
        name = base64.b64encode(P.CLIENT_NAME.encode()).decode()
        q = {"name": name}
        tok = None if ask or plain else KV.fetch(self.tokens, tv)
        self.again = not tok and KV.knows(self.tokens, tv)
        if tok:
            q["token"] = tok
        want = KV.pin(self.tokens, tv) if tok else ""
        scheme, port = ("ws", WS_PORT) if plain else ("wss", WS_PORT_TLS)
        url = f"{scheme}://{tv['ip']}:{port}{CHANNEL}?{urllib.parse.urlencode(q)}"
        ws = self._QWebSocket("", parent=self)
        always_checked(ws)
        ws.sslErrors.connect(lambda _errs, w=ws: self._on_certificate(w, want))
        ws.pong.connect(self._on_pong)
        ws.disconnected.connect(self._on_closed)
        ws.textMessageReceived.connect(self._on_message)
        err = getattr(ws, "errorOccurred", None) or getattr(ws, "error", None)
        if err is not None:                 # refused / unreachable: no "disconnected" without a connect
            err.connect(lambda *_a, w=ws: self._on_error(w))
        self.ws = ws
        self._set("connecting")
        ws.open(QUrl(url))
        # No answer in 4 s: the TV is asking "Allow?" or is off. A TV that already allowed FlingPort
        # (a token) asks nothing — it is only slow (seen > 4 s while a video plays): wait longer
        # instead of telling the user to press Allow.
        self._wait_timer.start(15000 if tok else 4000)

    def _on_certificate(self, ws, want: str):
        """The TV's certificate is self-signed: taken as it is, unless this address showed another one when
        the TV took its key. The key is part of the request that comes next, so the connection ends here."""
        if want and TR.qt_pin(ws) != want:
            print("smartview: the TV's certificate is another one, its key isn't sent", flush=True)
            self._changed = True
            return
        ws.ignoreSslErrors()

    def close(self):
        self._wait_timer.stop()
        if self.ws is not None:
            ws, self.ws = self.ws, None
            try:
                ws.disconnected.disconnect(self._on_closed)
            except TypeError:
                pass
            ws.abort()
            ws.deleteLater()
        self._set("off")

    def _fallback_or_error(self):
        tv = self.tv
        # A TV with the TLS port (or one that already gave FlingPort a token) must stay on TLS: the
        # plain port 8001 carries no token, so falling back there on a slow answer (a video
        # playing) put a new "Allow?" on the TV every time. Retry TLS once instead.
        if tv and self._changed:                       # another certificate at its address: the TV has to ask
            self.connect_to(tv, ask=True)
            return
        tls_tv = bool(tv and (tv.get("tls") or KV.knows(self.tokens, tv)))
        if tv and tls_tv:
            if not getattr(self, "_tls_retry", False):
                self._tls_retry = True
                self.connect_to(tv, ask=self._ask)
                return
            self._tls_retry = False
            self._set("error")
        elif not self._tried_plain and tv:
            self.connect_to(tv, plain=True)            # a 2016 set without the TLS port
        else:
            self._set("error")

    def _on_error(self, ws):
        if ws is self.ws and self.state == "connecting" and ws.state().name != "ConnectedState":
            self._fallback_or_error()

    def _on_wait(self):
        if self.state == "connecting":
            if self.ws is not None and self.ws.state().name == "ConnectedState":
                self._set("waiting")
                self._wait_timer.start(30000)
            else:
                self._fallback_or_error()
        elif self.state == "waiting":
            self._set("error")

    def _on_pong(self, elapsed, payload):
        if self.sender() is self.ws and self.state == "ready":
            self._pending_pings = 0

    def _probe(self):
        if self.ws is None or self.state != "ready":
            return
        # Some sets never reply to ping. Only enforce a timeout after the first pong.
        # Count actual probes so a suspended computer gets a chance to hear back.
        if self._pending_pings is not None:
            if self._pending_pings >= 3:
                self.close()
                return
            self._pending_pings += 1
        self.ws.ping()

    def _on_closed(self):
        if self.state == "connecting":
            self._fallback_or_error()
            return
        if self.state not in ("denied",):
            self._set("error" if self.state != "ready" else "off")

    def _on_message(self, text: str):
        if self.sender() is not self.ws:
            return
        if self._pending_pings is not None:
            self._pending_pings = 0
        try:
            msg = NT.loads(text)
        except ValueError:
            return
        ev = msg.get("event", "")
        data = msg.get("data") or {}
        if ev == "ms.channel.connect":
            self._wait_timer.stop()
            tok = data.get("token") if isinstance(data, dict) else None
            pin = "" if self._tried_plain else TR.qt_pin(self.ws)
            if tok and self.tv:
                KV.put(self.tokens, self.tv, str(tok), pin)
                self._save_tokens()
            elif self.tv and not self.again:
                KV.good(self.tokens, self.tv, pin)
            self._tls_retry = False
            self._set("ready")
            self.request_apps()
        elif ev == "ms.channel.unauthorized":
            self._wait_timer.stop()
            self._set("denied")
        elif ev == "ms.channel.timeOut":
            self._set("error")
        elif ev == "ms.error" and self.state == "ready":
            # the link is up and the TV takes no keys over it (sets of 2014–2015 answer
            # "unrecognized method value : ms.remote.control"): every press did nothing, without a word
            print("samsung: refused:", str(data.get("message") if isinstance(data, dict) else data)[:120], flush=True)
            self.said.emit(REFUSED)
        elif ev == "ed.installedApp.get":
            apps = []
            for a in (data.get("data") if isinstance(data, dict) else None) or []:
                if a.get("appId") and a.get("name"):
                    apps.append((a["name"], a["appId"], a.get("app_type", 2)))
            if apps:
                self.apps_changed.emit(apps)

    def _send(self, obj: dict) -> bool:
        if self.ws is None or self.state != "ready":
            return False
        self.ws.sendTextMessage(json.dumps(obj))
        return True

    def key(self, code: str, cmd: str = "Click") -> bool:
        ok = self._send({"method": "ms.remote.control", "params": {
            "Cmd": cmd, "DataOfCmd": code, "Option": "false", "TypeOfRemote": "SendRemoteKey"}})
        if ok and code == "KEY_POWER" and self.tv:
            power_sent(self.tv["ip"])
        return ok

    def text(self, s: str) -> bool:
        ok = self._send({"method": "ms.remote.control", "params": {
            "Cmd": base64.b64encode(s.encode()).decode(), "DataOfCmd": "base64",
            "TypeOfRemote": "SendInputString"}})
        if ok:
            self._send({"method": "ms.remote.control", "params": {"TypeOfRemote": "SendInputEnd"}})
        return ok

    def launch(self, app_id: str, app_type: int = 2, meta: str = "") -> bool:
        return self._send({"method": "ms.channel.emit", "params": {
            "event": "ed.apps.launch", "to": "host",
            "data": {"appId": app_id, "action_type": "NATIVE_LAUNCH" if app_type == 4 else "DEEP_LINK",
                     "metaTag": meta}}})

    def request_apps(self) -> bool:
        return self._send({"method": "ms.channel.emit", "params": {
            "event": "ed.installedApp.get", "to": "host"}})


# ---- DLNA (files and links)

_AVT = "urn:schemas-upnp-org:service:AVTransport:1"
_DLNA_FEATURES = "DLNA.ORG_OP=01;DLNA.ORG_CI=0;DLNA.ORG_FLAGS=01700000000000000000000000000000"


def avtransport_url(ip: str, location: str | None) -> str | None:
    """The AVTransport control URL from the renderer's description."""
    def on_tv(u: str) -> bool:
        # LOCATION comes from any SSDP answer on the LAN: http(s) on the TV itself only —
        # file:////host/share would make Windows send the NTLM hash, other hosts are SSRF.
        p = urllib.parse.urlparse(u)
        return p.scheme in ("http", "https") and p.hostname == ip

    import xml.etree.ElementTree as ET
    for loc in filter(None, (location, f"http://{ip}:{DLNA_PORT}/dmr")):
        if not on_tv(loc):
            continue
        try:
            root = ET.fromstring(NT.http("GET", loc, timeout=3))
        except Exception:
            continue
        for svc in root.iter():
            if not svc.tag.endswith("service"):
                continue
            kids = {c.tag.split("}")[-1]: (c.text or "").strip() for c in svc}
            if "AVTransport" in kids.get("serviceType", ""):
                control = urllib.parse.urljoin(loc, kids.get("controlURL", ""))
                return control if on_tv(control) else None
    return None


def soap(control: str, action: str, args: str = "") -> str:
    body = (f'<?xml version="1.0" encoding="utf-8"?>'
            f'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            f's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
            f'<u:{action} xmlns:u="{_AVT}"><InstanceID>0</InstanceID>{args}</u:{action}>'
            f'</s:Body></s:Envelope>').encode()
    req = urllib.request.Request(control, data=body, method="POST", headers={
        "Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": f'"{_AVT}#{action}"'})
    with NT.lan_open(req, 8) as r:
        return r.read(1 << 20).decode(errors="replace")


def _didl(url: str, title: str, mime: str) -> str:
    cls = ("object.item.imageItem.photo" if mime.startswith("image/") else
           "object.item.audioItem.musicTrack" if mime.startswith("audio/") else
           "object.item.videoItem")
    return ('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
            f'<item id="0" parentID="-1" restricted="1"><dc:title>{html.escape(title)}</dc:title>'
            f'<upnp:class>{cls}</upnp:class>'
            f'<res protocolInfo="http-get:*:{mime}:{_DLNA_FEATURES}">{html.escape(url)}</res>'
            '</item></DIDL-Lite>')


def _why_refused(play, ip: str, location, mime: str):
    """play(); a TV that said no is asked what it plays, so that the person reads "can't play this format"
    and not a number. Its own list is not asked before: some play more than they tell."""
    try:
        return play()
    except (NT.Refused, urllib.error.HTTPError):
        if not NT.plays_format(NT.dlna_formats(ip, location()), mime):
            raise RuntimeError("ТВ не воспроизводит такой формат") from None
        raise


PLAY_WAIT = 6          # seconds a TV may go on saying "not yet" (UPnP error 701)


def play_url(control: str, url: str, title: str, mime: str) -> None:
    try:
        soap(control, "Stop")
    except Exception:
        pass
    soap(control, "SetAVTransportURI",
         f"<CurrentURI>{html.escape(url)}</CurrentURI>"
         f"<CurrentURIMetaData>{html.escape(_didl(url, title, mime))}</CurrentURIMetaData>")
    end = time.monotonic() + PLAY_WAIT
    while True:
        try:
            soap(control, "Play", "<Speed>1</Speed>")
            return
        except urllib.error.HTTPError as e:
            # 701, "transition not available": the TV is still opening the file and will take it in a moment
            if b"<errorCode>701<" not in e.read(1 << 16) or time.monotonic() >= end:
                raise
        time.sleep(0.5)


def local_ip_for(ip: str) -> str:
    """This computer's address as the TV can reach it: the home card's, when a VPN has the route."""
    card = NT.detour(ip)
    if card:
        return card["ip"]
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((ip, 9))
        return s.getsockname()[0]
    finally:
        s.close()


class FileServer:
    """Serves one picked file to one TV address, with Range (seeking) and DLNA headers."""

    def __init__(self):
        self.httpd: ThreadingHTTPServer | None = None
        self.path = ""
        self.token = ""
        self.client = ""
        self.fetched = False                   # the TV has asked for the file shared last

    def share(self, path: str, tv_ip: str) -> str:
        self.path, self.client, self.fetched = path, tv_ip, False
        self.token = secrets.token_urlsafe(12)
        if self.httpd is None:
            outer = self

            class H(BaseHTTPRequestHandler):
                protocol_version = "HTTP/1.1"

                def log_message(self, *a):
                    pass

                def _ok(self) -> bool:
                    if self.client_address[0] != outer.client or not outer.path \
                            or not self.path.startswith(f"/{outer.token}/"):
                        self.send_error(404)
                        return False
                    return True

                def do_HEAD(self):
                    self._serve(head=True)

                def do_GET(self):
                    self._serve(head=False)

                def _serve(self, head: bool):
                    if not self._ok():
                        return
                    outer.fetched = True
                    try:
                        size = os.path.getsize(outer.path)
                    except OSError:
                        self.send_error(404)
                        return
                    start, end = 0, size - 1
                    rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
                    if rng and (rng.group(1) or rng.group(2)):
                        if rng.group(1):
                            start = int(rng.group(1))
                            if rng.group(2):
                                end = min(int(rng.group(2)), size - 1)
                        else:
                            start = max(0, size - int(rng.group(2)))
                        if start > end:
                            self.send_error(416)
                            return
                        self.send_response(206)
                        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                    else:
                        self.send_response(200)
                    mime = mimetypes.guess_type(outer.path)[0] or "application/octet-stream"
                    self.send_header("Content-Type", mime)
                    self.send_header("Content-Length", str(end - start + 1))
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("transferMode.dlna.org",
                                     "Interactive" if mime.startswith("image/") else "Streaming")
                    self.send_header("contentFeatures.dlna.org", _DLNA_FEATURES)
                    self.end_headers()
                    if head:
                        return
                    try:
                        with open(outer.path, "rb") as f:
                            f.seek(start)
                            left = end - start + 1
                            while left > 0:
                                chunk = f.read(min(256 * 1024, left))
                                if not chunk:
                                    break
                                self.wfile.write(chunk)
                                left -= len(chunk)
                    except (ConnectionError, OSError):
                        pass

            self.httpd = ThreadingHTTPServer(("0.0.0.0", 0), H)
            self.httpd.daemon_threads = True
            threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        host = local_ip_for(tv_ip)
        port = self.httpd.server_address[1]
        name = urllib.parse.quote(os.path.basename(path))
        return f"http://{host}:{port}/{self.token}/{name}"

    def stop(self):
        """Stops serving at once (path cleared: every request is refused); the server thread
        is shut down in the background — shutdown() waits ~200 ms for serve_forever's poll,
        and this runs on the UI thread when another TV is chosen."""
        self.path = ""
        h, self.httpd = self.httpd, None
        if h is not None:
            threading.Thread(target=lambda: (h.shutdown(), h.server_close()), daemon=True,
                             name="fling-sv-files-stop").start()


# ---- the hub (inside the main panel)

class _Bridge(QObject):
    """Delivers results from worker threads to the UI thread."""
    done = pyqtSignal(object, object)          # (callback, result)

    def __init__(self):
        super().__init__()
        self.done.connect(lambda cb, res: cb(res))

    def run(self, work, cb):
        threading.Thread(target=lambda: self.done.emit(cb, _safe(work)), daemon=True).start()


def _later(ms: int, fn):
    QTimer.singleShot(int(ms), fn)


def _safe(work):
    try:
        return work()
    except Exception as e:
        return e


def not_listed(apps, own) -> bool:
    """A tile of the TV's own app (`own`: parse_tizen) whose id the TV's list, once read, doesn't have."""
    return bool(own and apps and all(a[1] != own[0] for a in apps))


def is_sv(d) -> bool:
    """A TV the Hub drives instead of the Android TV remote: a Samsung, an LG / Roku / Philips /
    Panasonic (fling_nettv), or a Miracast display (mirroring only)."""
    return bool(d) and (d.get("kind") in ("samsung", "miracast") or NT.is_net(d))


def is_miracast(d) -> bool:
    return bool(d) and d.get("kind") == "miracast"


def no_adb(d) -> bool:
    """A TV that has no debugging (ADB) at all, so "connect ADB" would send the person looking for
    nothing. Kodi and a DLNA player may be programs on an Android TV box: there it can be on."""
    return is_sv(d) and d.get("kind") not in ("kodi", "dlna")


# Android key codes (what the panel's remote sends) → Samsung remote keys
ANDROID_KEYS = {
    19: "KEY_UP", 20: "KEY_DOWN", 21: "KEY_LEFT", 22: "KEY_RIGHT", 23: "KEY_ENTER", 66: "KEY_ENTER",
    4: "KEY_RETURN", 111: "KEY_RETURN", 3: "KEY_HOME", 82: "KEY_MENU", 24: "KEY_VOLUP", 25: "KEY_VOLDOWN",
    164: "KEY_MUTE", 26: "KEY_POWER", 223: "KEY_POWER", 85: "KEY_PLAY", 126: "KEY_PLAY",
    127: "KEY_PAUSE", 86: "KEY_STOP", 89: "KEY_REWIND", 90: "KEY_FF", 87: "KEY_FF", 88: "KEY_REWIND",
    166: "KEY_CHUP", 167: "KEY_CHDOWN", 178: "KEY_SOURCE", 165: "KEY_INFO", 172: "KEY_GUIDE",
    183: "KEY_RED", 184: "KEY_GREEN", 185: "KEY_YELLOW", 186: "KEY_CYAN",
    175: "KEY_CAPTION", 176: "KEY_MENU", 84: "KEY_SEARCH",
    **{7 + i: f"KEY_{i}" for i in range(10)},
}
WAKEUP = 224

# Words in a Google TV app link / package → the Tizen app (by its name on the TV or a known id)
TIZEN = "tizen:"            # a tile of one of the TV's own apps: tizen:<appId>:<type>


def tizen_link(app_id, app_type=2) -> str:
    return f"{TIZEN}{app_id}:{int(app_type or 2)}"


def parse_tizen(link) -> tuple[str, int] | None:
    """(appId, type) of a tile made from the TV's own app list, else None."""
    if not isinstance(link, str) or not link.startswith(TIZEN):
        return None
    aid, sep, typ = link[len(TIZEN):].rpartition(":")
    if not sep:
        aid, typ = typ, "2"
    if not re.fullmatch(r"[\w.\-]{1,120}", aid):
        return None
    return aid, int(typ) if typ.isdigit() else 2


APP_WORDS = [
    ("youtube", "YouTube", "111299001912"), ("netflix", "Netflix", "3201907018807"),
    ("amazon", "Prime Video", "3201910019365"), ("primevideo", "Prime Video", "3201910019365"),
    ("disney", "Disney+", "3201901017640"), ("spotify", "Spotify", "3201606009684"),
    ("plex", "Plex", "3201512006963"), ("apple", "Apple TV", "3201807016597"),
    ("twitch", "Twitch", "3202203026841"), ("kinopoisk", "Кинопоиск", ""), ("ivi", "ivi", ""),
    ("okko", "Okko", ""), ("wink", "Wink", ""), ("vk", "VK Видео", ""),
]

_MEDIA_EXT = (".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".ts", ".m3u8", ".mp3", ".m4a",
              ".flac", ".wav", ".ogg", ".aac", ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp")


class Hub(QObject):
    """Samsung / Miracast TVs as ordinary TVs of the main panel: State routes keys, typing,
    apps, casting and files here when such a TV is selected; the panel shows Mirror and the
    screen-layout buttons for them."""

    def __init__(self, state):
        super().__init__()
        self.state = state
        conf = state.conf.setdefault("samsung", {})
        conf.pop("layout", None)       # the old TV only / extend / duplicate choice: that's Win+P's now
        self.conf = conf
        self.bridge = _Bridge()
        self.server = FileServer()
        self.samsung = SamsungRemote(KV.store(conf, "tokens"), self._save)
        # LG, Roku, Philips, Panasonic: one remote per system; LG's key lives in the same settings
        self.net = NT.make_remotes(conf, self._save)
        for r in self.net.values():
            r.state_changed.connect(lambda st, r=r: self._on_net(r, st))
            r.said.connect(self._say)
            r.off_sent.connect(self.off_went)
        self.samsung.state_changed.connect(self._on_remote)
        self.samsung.apps_changed.connect(self._on_apps)
        self.samsung.said.connect(self._say)
        self.apps: list[tuple] = []
        self._apps_of = None                      # the TV `apps` came from
        self.dlna_loc: dict[str, str] = {}
        self.tv_dev = None               # the TV's display once mirroring is on (Windows)
        self.mira_seen: dict[str, float] = {}   # Miracast name → when the last search saw it
        self._gnd_unit = None
        self._msg = None                 # the last status line FlingPort showed for this TV
        self._pause_next = True          # play / pause is two keys on a Samsung: the next press pauses
        self._off_busy = False           # power_off is asking the TV whether it is on
        self._off_when_ready = None      # (ip, until): turn it off as soon as its link is back (Samsung, LG)
        self._off_sent: dict[str, float] = {}   # address → when FlingPort turned off a Samsung that tells no PowerState
        self._off_again: set = set()     # addresses asked to go off once more inside that window
        self._on_when_ready = None       # (ip, until): the power key once the link to such a TV in standby is up
        self._held: list[tuple] = []     # (ip, "key" | "text" | "launch" | "cast", value, when): pressed while the link was down
        self._asked: set = set()         # addresses of TVs that put "Allow?" up and weren't answered yet

    def _save(self):
        F.save_conf(self.state.conf)

    def _say(self, text):
        self._msg = F.tr(text) if text else None
        self.state._set(last_error=self._msg)
        if text == NT.DOESNT_SAY:
            F.R.controller(self.state).not_off()

    def off_went(self):
        """An "off" has gone out to the chosen TV: the sleep timer may say so (Remote.off_went)."""
        F.R.controller(self.state).off_went((self.device or {}).get("ip"))

    def _clear(self):
        if self._msg and self.state.last_error == self._msg:
            self._msg = None
            self.state._set(last_error=None)

    def _net(self):
        """The remote of the selected LG / Roku / Philips / Panasonic, or None."""
        d = self.state.device
        return self.net.get(d.get("kind")) if NT.is_net(d) else None

    @property
    def remote(self):
        """The remote of the selected TV (state, connect_to, close): Samsung's unless the TV is
        one of fling_nettv's."""
        r = self._net()
        return r if r is not None else self.samsung

    def reconnect(self):
        """Settings → Keys changed the Samsung tokens / LG keys: every session starts again with them."""
        self.samsung.close()
        for r in self.net.values():
            r.close()
        self._save()
        if self.device:
            self.select(self.device)

    @property
    def device(self):
        d = self.state.device
        return d if is_sv(d) else None

    @property
    def ready(self) -> bool:
        d = self.device
        r = self._net()
        if r is not None:
            return r.state == "ready"
        return bool(d) and d.get("kind") == "samsung" and self.samsung.state == "ready"

    def keys_busy(self) -> bool:
        """Keys pressed before have not reached the TV yet: its link is down (they wait for it) or
        its remote sends them one by one and is behind."""
        r = self.remote
        jobs = getattr(r, "_q", None)
        return r.state != "ready" or bool(getattr(r, "_pending", None)) or bool(jobs is not None and jobs.qsize())

    def status_text(self) -> str:
        d = self.device
        if not d:
            return ""
        if is_miracast(d):
            return "Miracast · Wi‑Fi Direct — только повтор экрана"
        r = self._net()
        if r is not None:
            return NT.status_text(d["kind"], r.state)
        return {"ready": "Samsung", "waiting": "Нажмите «Разрешить» на экране ТВ",
                "connecting": "Подключаюсь к ТВ…"}.get(self.samsung.state, "Samsung · ТВ не отвечает")

    def select(self, d):
        self._clear()
        # nobody pressed a key: a TV that doesn't answer is the dot's and the status line's to
        # show, not an error line (_on_remote, _on_net)
        self._quiet = True
        if (d or {}).get("ip") != self._apps_of:        # another TV: its apps are not the last one's
            self.apps, self._apps_of = [], (d or {}).get("ip")
        self._pause_next = True
        self._off_when_ready = None
        self._on_when_ready = None
        getattr(self, "_off_again", set()).clear()      # an "off" that waited was the last TV's
        self._held = []
        self.samsung._tls_retry = False  # the last TV's one retry doesn't cost this TV its own
        self.server.stop()               # the file shared with the previous TV stops being served
        for r in self.net.values():
            r.close()
        if d and d.get("kind") == "samsung":
            self.samsung.connect_to(d)
        else:
            self.samsung.close()
            if NT.is_net(d):
                self.net[d["kind"]].connect_to(d)
        self.state.changed.emit()

    def has_token(self) -> bool:
        """The chosen Samsung already let FlingPort in: connecting asks nothing on its screen."""
        d = self.device
        return bool(d and d.get("kind") == "samsung" and KV.fetch(self.samsung.tokens, d))

    def asks_nothing(self) -> bool:
        """Connecting now puts no "Allow?" on the TV: a Samsung or an LG whose key FlingPort has, unless
        it asked all the same since (it forgot this computer); the others never ask."""
        d = self.device
        if not d or is_miracast(d):
            return False
        if d["kind"] in ("samsung", "webos") and d["ip"] in getattr(self, "_asked", ()):
            return False
        return self.has_token() if d["kind"] == "samsung" else \
            bool(NT._webos_key(d, self.conf)) if d["kind"] == "webos" else True

    def link_lost(self):
        """The TV stopped answering, or this computer slept: a lasting link from before is dead, even
        if its socket hasn't noticed. It said "connected", and the first presses went nowhere."""
        self._link_try = -1e9
        if self.device and self.device["kind"] in ("samsung", "webos") and self.remote.state == "ready":
            print(f"smartview: {self.device.get('ip')}: the link is old, dropped", flush=True)
            self._quiet = True
            self.remote.close()

    def link_up(self, again: bool = False):
        """The TV answers on the network again: a remote that is not connected connects now,
        not at the next key press (its keys are hidden until then).
        `again`: the TV has answered all along, but its remote session is down (the TV went to
        standby and back, Wi-Fi dropped for a moment). No "TV is back" ever comes for that, so
        the remote stayed down and the setup window said "the TV doesn't answer" until
        "Try again" was pressed. Every online check now brings it back, at most once in
        LINK_RETRY_S: a TV in standby that keeps its network may refuse each try. Only when that
        puts no question on the TV's screen (asks_nothing)."""
        d = self.device
        if d and not is_miracast(d) and self.remote.state in ("off", "error"):
            now = time.monotonic()
            if again and (not self.asks_nothing() or now - getattr(self, "_link_try", -1e9) < LINK_RETRY_S):
                return
            self._link_try = now
            if again:
                print(f"smartview: {d.get('ip')} answers, its remote is {self.remote.state}: reconnecting",
                      flush=True)
            self._reconnect()
            self._quiet = True

    def _on_net(self, r, st):
        if r is not self._net():
            return
        off, self._off_when_ready = (self._off_when_ready, None) if st in ("ready", "error", "denied") \
            else (None, self._off_when_ready)
        if st == "ready" and off and off[0] == self.device.get("ip") and time.monotonic() < off[1]:
            self.power_off()                            # the sleep timer found the link down
        if st in ("denied", "error"):
            self._held = []                             # never sent: the line below says why
        if st == "ready":
            self._asked.discard(self.device.get("ip"))
            self._clear()
            self._send_held()
        elif st == "waiting":
            self._asked.add(self.device.get("ip"))
            self._say(AGAIN if getattr(r, "again", False) is True else "Подтвердите на экране ТВ")
        elif st == "denied":
            self._say("ТВ не разрешил подключение")
        elif st == "error" and not getattr(self, "_quiet", False):
            self._say(NO_ANSWER)
            self._kept_away()
        self.state.changed.emit()

    def _on_remote(self, st):
        if not self.device or is_miracast(self.device):
            return
        off, self._off_when_ready = (self._off_when_ready, None) if st in ("ready", "error", "denied") \
            else (None, self._off_when_ready)
        if st == "ready" and off and off[0] == self.device.get("ip") and time.monotonic() < off[1]:
            # the sleep timer found the link down and the TV on. Asked again now: a TV that went
            # to standby meanwhile still takes the link, and the key would turn it on
            self.power_off()
        on, self._on_when_ready = (getattr(self, "_on_when_ready", None), None) if st == "ready" \
            else (None, getattr(self, "_on_when_ready", None))
        if on and on[0] == self.device.get("ip") and time.monotonic() < on[1] and Hub.off_lately(self, on[0]):
            Hub._off_over(self, on[0])                  # "turn on" found it in standby with the link down
            self.samsung.key("KEY_POWER")
        if st in ("denied", "error"):
            self._held = []                             # never sent: the line below says why
        if st == "ready":
            self._asked.discard(self.device.get("ip"))
            self._clear()
            self._send_held()
        elif st == "waiting":
            self._asked.add(self.device.get("ip"))
            self._say(AGAIN if getattr(self.samsung, "again", False) is True else "Нажмите «Разрешить» на экране ТВ")
        elif st == "denied":
            self._say("ТВ не разрешил подключение. Разрешите Fling на ТВ: Общие → Диспетчер внешних устройств → "
                      "Диспетчер подключения устройств.")
        elif st == "error" and not getattr(self, "_quiet", False):
            self._say(NO_ANSWER)
            self._kept_away()
        self.state.changed.emit()

    def _kept_away(self):
        """The link to a Samsung or an LG didn't come up, and "it is off" was said. Qt's WebSocket
        can't be sent by the home network card: when a VPN has the route and the TV does answer
        by the card (NT.kept_away, off this thread), the line names the VPN instead."""
        d = self.device or {}
        ports = {"samsung": (WS_PORT, WS_PORT_TLS), "webos": NT.PORTS["webos"][::-1]}.get(d.get("kind"))
        ip = d.get("ip")
        if not ports or not ip:
            return

        def told(yes):
            now = self.device
            if yes is True and now and now.get("ip") == ip and self.remote.state == "error" \
                    and self._msg == F.tr(NO_ANSWER):
                self._say(VPN_IN_THE_WAY)
        self.bridge.run(lambda: NT.kept_away(ip, ports), told)

    def _on_apps(self, apps):
        self.apps = apps
        self.state.changed.emit()                   # the tiles made from this list

    def _reconnect(self):
        self._quiet = False                             # asked for by a key, a tile, a link
        d = self.device
        r = self._net()
        if self.remote.state == "denied":               # the press goes nowhere: say why again, not nothing
            (self._on_remote("denied") if r is None else self._on_net(r, "denied"))
            return
        if r is not None:
            if r.state in ("off", "error"):
                r.connect_to(d)
            return
        if d and d.get("kind") == "samsung" and self.samsung.state in ("off", "error"):
            self.samsung.connect_to(d)

    def key(self, code: int):
        d = self.device
        if not d or is_miracast(d):
            return
        self._quiet = False                             # a key was pressed: no answer is said
        r = self._net()
        if code != WAKEUP and not (NT.has_key(d["kind"], int(code)) if r is not None else int(code) in ANDROID_KEYS):
            if int(code) not in (66, 67, 111):          # typing keys: nobody pressed them on the remote
                self._say(NO_KEY)
            return
        if self._msg == F.tr(NO_KEY):
            self._clear()
        if r is not None:
            if code == WAKEUP or (code == 26 and r.state in ("off", "error")):
                self.power_on()
            elif not r.key(code):
                self._hold("key", code)
                self._reconnect()
            return
        if code == WAKEUP or (code == 26 and self.samsung.state in ("off", "error")):
            self.power_on()
            return
        if int(code) == 26 and Hub.off_lately(self, d["ip"]):
            Hub._off_over(self, d["ip"])                # the power button on a TV FlingPort has just turned off: on
        if int(code) == 85:                       # one play / pause button here, two keys on the TV
            name = "KEY_PAUSE" if self._pause_next else "KEY_PLAY"
        else:
            name = ANDROID_KEYS[int(code)]
        if not self.samsung.key(name):
            self._hold("key", code)
            self._reconnect()
        elif int(code) == 85:
            self._pause_next = not self._pause_next

    def takes_text(self) -> bool:
        r = self._net()
        return r is None or r.takes_text

    def text(self, s: str) -> bool:
        """False: the link is down. The text is not kept for later (by then another field may be open);
        the caller still has it."""
        self._quiet = False
        r = self._net()
        if not s or (self.samsung if r is None else r).text(s):
            return True
        self._reconnect()
        return False

    def _hold(self, what: str, value):
        """A key, an app or a page the remote couldn't send: its link was down (the TV dropped it in
        standby, Wi-Fi blinked). The press starts the reconnect and goes once the link is back,
        if that is within HELD_S: it used to start the reconnect and vanish, so the first press
        after every drop did nothing. Power never waits: a toggle that lands late turns the TV
        back on (or off). Nor do Enter, Backspace and Esc of typing: the text they belong to isn't kept
        either (see text), and alone they would press something on the TV."""
        d = self.device
        if not d or (what == "key" and int(value) in (26, 223, 224, 66, 67, 111)):
            return
        self._held = (self._held + [(d["ip"], what, value, time.monotonic())])[-8:]

    def _send_held(self):
        """The link is up: what was pressed while it was down goes now, once, in order."""
        held, self._held = self._held, []
        ip, now = (self.device or {}).get("ip"), time.monotonic()
        for at_ip, what, value, at in held:
            if at_ip != ip or now - at > HELD_S:
                continue                            # another TV now, or no longer what the person wants
            if what == "key":
                self.key(value)
            elif what == "launch":
                self.launch(value)
            elif what == "cast":
                self.cast_url(value)

    def no_link(self, kind: str) -> str | None:
        """Why this TV can't take the open tab, before it is sent; None when it can (or may).
        `kind`: fling_app.classify's."""
        d = self.device
        if is_miracast(d):
            return "Этот ТВ не открывает ссылки"
        r = self._net()
        if r is None or kind == "none":
            return None
        if kind == "direct":
            return "Этот ТВ не принимает файлы" if d["kind"] == "philips" else None
        return None if d["kind"] in ("webos", "roku", "kodi") else "Этот ТВ не открывает ссылки"

    def tv_apps(self) -> list[tuple[str, str]]:
        """(name, tile link) of the apps the Samsung says it has, by name; [] until it answers."""
        d = self.device
        r = self._net()
        if r is not None:                           # an LG or a Roku: (name, id), the id opens it
            return sorted(r.apps, key=lambda x: x[0].lower())
        if not d or d.get("kind") != "samsung":
            return []
        if not self.apps and self.samsung.state == "ready" and time.monotonic() - getattr(self, "_apps_asked", 0) > 10:
            self._apps_asked = time.monotonic()
            self.samsung.request_apps()             # asked once at connect; some sets answer late
        return sorted(((n, tizen_link(aid, typ)) for n, aid, typ in self.apps), key=lambda x: x[0].lower())

    def lacks(self, link) -> bool:
        """True only when the TV's own app list is read and has nothing this tile could open."""
        r = self._net()
        if r is not None:
            find = {"roku": NT.roku_launch, "webos": NT.webos_launch}.get(r.kind)
            return bool(find and r.apps and find(link, r.apps) is None)
        return not_listed(self.apps, parse_tizen(link))

    def _app_for(self, link: str):
        low = (link or "").lower()
        for word, name, app_id in APP_WORDS:
            if word in low:
                for n, aid, typ in self.apps:              # the TV's own list first
                    if name.lower() in n.lower() or word in n.lower():
                        return aid, typ
                if app_id:
                    return app_id, 2
        return None, None

    def launch(self, link: str):
        self._quiet = False
        r = self._net()
        if r is not None:
            if not r.launch(link):
                self._hold("launch", link)
                self._reconnect()
            return
        own = parse_tizen(link)
        if not_listed(getattr(self, "apps", ()), own):
            self._say("Этого приложения нет на ТВ.")
            return
        aid, typ = (None, None) if own else self._app_for(link)
        if own:                                     # a tile of the TV's own app: its id, as the TV gave it
            sent = self.samsung.launch(*own)
        elif aid:
            sent = self.samsung.launch(aid, typ or 2)
        elif re.match(r"https?://", link or ""):
            sent = self.samsung.launch(BROWSER_APP, 4, link)
        else:
            self._say("На Samsung это приложение открывается только пультом ТВ.")
            return
        if sent:
            self._pause_next = True                 # something new plays: the next press pauses
        else:
            self._hold("launch", link)              # the link dropped: opened once it is back
            self._reconnect()

    def power_on(self):
        d = self.device
        if not d:
            return
        self._quiet = True                              # the connects while it wakes are not errors
        r = self._net()
        if r is not None:
            if d["kind"] == "viera":
                self._say("Этот ТВ не включается по сети")
                return
            if d["kind"] == "roku":
                r.key(NT.WAKEUP)                          # a Roku TV that sleeps lightly answers this
            if not NT.wake(d.get("mac") or "", d["ip"]):
                if d["kind"] in ("kodi", "dlna"):         # they never tell a MAC address
                    self._say("Этот ТВ не включается по сети")
                elif d["kind"] != "roku":
                    self._say("FlingPort ещё не знает, как включить этот ТВ. Включите его пультом один раз.")
                return
            self._say(_t("Включаю {name}…", name=d["name"]))
            tries = {"n": 0}

            def again():
                tries["n"] += 1
                if self._net() is not r or self.state.device is not d or r.state == "ready":
                    return
                if r.state in ("off", "error"):
                    r.connect_to(d)
                if tries["n"] < 8:
                    QTimer.singleShot(2500, again)
                elif r.state not in ("waiting", "denied"):
                    self._say("ТВ не включился по сети. Включите его пультом и разрешите включение по сети в настройках ТВ.")
            QTimer.singleShot(2500, again)
            return
        if Hub.off_lately(self, d["ip"]):
            return Hub._on_from_standby(self, d)
        if not d.get("mac"):
            self._say("FlingPort ещё не знает, как включить этот ТВ. Включите его пультом один раз.")
            return
        wake(d["mac"], d["ip"])
        self._say(_t("Включаю {name}…", name=d["name"]))
        tries = {"n": 0}

        def still():                               # another TV was chosen meanwhile: not its remote
            return (self.device or {}).get("ip") == d["ip"]

        def poll():
            tries["n"] += 1
            if not still():
                return

            def done(info):
                if not still():
                    return
                if isinstance(info, dict) and info.get("power", "on") == "on":
                    self._clear()
                    self.samsung.connect_to(d)
                elif tries["n"] < 10:
                    QTimer.singleShot(1500, poll)
                else:
                    self._say("Чтобы включать по сети, на ТВ: Общие → Сеть → Экспертные настройки → "
                              "«Включение с моб. устройства».")
            self.bridge.run(lambda: device_info(d["ip"], 1.5), done)
        QTimer.singleShot(1500, poll)

    def off_lately(self, ip: str | None = None) -> bool:
        """FlingPort itself turned this TV off less than OFF_WINDOW_S ago, and it is a Samsung that
        tells no PowerState: it may answer and take the link all the same, and it is off."""
        ip = ip or (self.device or {}).get("ip")
        at = (getattr(self, "_off_sent", None) or {}).get(ip)
        return at is not None and 0 <= time.monotonic() - at < OFF_WINDOW_S

    def _off_over(self, ip: str):
        """This TV is not "just turned off" any more: FlingPort turns it on, or the time is up."""
        self._off_sent.pop(ip, None)
        self._off_again.discard(ip)
        self.state.changed.emit()

    def _off_marked(self, ip: str):
        """The power key went to a TV that was on and tells no PowerState: off from now, for
        OFF_WINDOW_S. After that an answer means "on" again, and an "off" asked meanwhile (the
        sleep timer, when somebody turned the TV on by its own remote) is sent then."""
        at = self._off_sent[ip] = time.monotonic()

        def over():
            if self._off_sent.get(ip) != at:
                return                                  # turned on by FlingPort, or off once more, since
            again = ip in self._off_again
            Hub._off_over(self, ip)
            if again and (self.device or {}).get("ip") == ip:
                self.power_off()
        _later(OFF_WINDOW_S * 1000 + 500, over)
        self.state.changed.emit()

    def _on_from_standby(self, d):
        """"Turn on" for a TV FlingPort turned off a moment ago (off_lately). While it still
        answers it is in standby with its network up: there the power key turns it on, and a
        wake packet does nothing. With the link up the key goes at once; with the link down the
        TV is asked first, without a wake packet, so that an answer can only mean that standby —
        then the link, then the key. No answer for 6 s (its ports are dead for some 5 s right
        after "off"): it is off for good, and the usual wake over the network takes over."""
        ip = d["ip"]
        self._off_when_ready = None
        self._say(_t("Включаю {name}…", name=d["name"]))
        if self.samsung.state == "ready":
            Hub._off_over(self, ip)
            self.samsung.key("KEY_POWER")
            return
        self._on_when_ready = (ip, time.monotonic() + 20)
        tries = {"n": 0}

        def poll():
            tries["n"] += 1
            if (self.device or {}).get("ip") != ip or not Hub.off_lately(self, ip):
                return

            def done(info):
                if (self.device or {}).get("ip") != ip or not Hub.off_lately(self, ip):
                    return
                if isinstance(info, dict):
                    if self.samsung.state in ("off", "error"):
                        self.samsung.connect_to(d)      # _on_remote("ready") sends the key
                elif tries["n"] < 4:
                    _later(1500, poll)
                else:
                    self._on_when_ready = None
                    Hub._off_over(self, ip)
                    self.power_on()
            self.bridge.run(lambda: device_info(ip, 1.5), done)
        poll()

    def power_off(self, sure: bool = False) -> bool:
        """Turn the TV off — the sleep timer, a scene's step, the "⋯" menu. Never turns on a TV
        that already sleeps: the discrete key where the TV has one, and a Samsung (its power key
        toggles) is asked first whether it is in standby. False: this TV can't be turned off.
        `sure`: nobody is looking (the sleep timer, a scene): a Samsung that may be answering from its
        standby (afterglow) is left alone, and it is said."""
        d = self.device
        if not d or is_miracast(d):
            return False
        r = self._net()
        if r is not None and not NT.has_key(d["kind"], 223):
            return False                              # Kodi, DLNA: no such key, and nothing said so
        if r is not None and d["kind"] == "webos" and r.state != "ready":
            # its link dropped: the off went nowhere, without a word. Back up first, then off
            if r.state in ("denied", "waiting") or not NT._webos_key(d, self.conf):
                self._say(NT.status_text("webos", "waiting" if r.state == "waiting" else "denied"))    # not let in
                return True
            self._off_when_ready = (d["ip"], time.monotonic() + 20)
            if r.state in ("off", "error"):
                self._quiet = True                    # no answer: the TV is off already
                r.connect_to(d)
            return True
        if r is not None:
            r.key(223)                                # Roku: "off"; LG and Philips are asked first whether they are on
            return True
        if Hub.off_lately(self, d["ip"]):
            # FlingPort has just turned it off, and it can't say that it is: a second key would
            # turn it on. Asked again when the time is up — an answer then is a TV that is on
            if not sure:
                self._off_again.add(d["ip"])
            self._on_when_ready = None
            return True
        if self._off_busy:
            return True                               # one question at a time: two keys would toggle it back
        self._off_busy = True

        def done(info):
            self._off_busy = False
            # only a TV that says it is on: no answer means off or away, and a key sent on a
            # guess would turn a sleeping TV on
            if not isinstance(info, dict) or info.get("power") != "on" or (self.device or {}).get("ip") != d["ip"]:
                return
            if sure and afterglow(d["ip"]):
                self._say(NT.DOESNT_SAY)
                return
            if self.samsung.state == "ready":
                if self.samsung.key("KEY_POWER"):
                    if SAYS_POWER.get(d["ip"]) is False:
                        Hub._off_marked(self, d["ip"])
                    if isinstance(self, Hub):
                        self.off_went()
            else:                                     # it is on, the link dropped: off once it is back
                self._off_when_ready = (d["ip"], time.monotonic() + 20)
                if self.samsung.state in ("off", "error"):
                    self.samsung.connect_to(d)
        self.bridge.run(lambda: device_info(d["ip"], 1.5), done)
        return True

    def cast_url(self, url: str, title: str | None = None):
        d = self.device
        if not d or is_miracast(d):
            self._say("Miracast · Win+K" if P.IS_WIN else
                      "По Wi‑Fi Direct доступен только повтор экрана — нажмите «Повтор экрана».")
            return
        r = self._net()
        if r is not None:
            path = urllib.parse.urlparse(url).path.lower()
            if path.endswith(_MEDIA_EXT):
                self._play_net(r, url, title or urllib.parse.urlparse(url).netloc, mimetypes.guess_type(path)[0] or "video/mp4")
            else:                                         # YouTube → its app; a page → the TV's browser, if it has one
                self.launch(url)
            return
        path = urllib.parse.urlparse(url).path.lower()
        if path.endswith(_MEDIA_EXT):
            mime = mimetypes.guess_type(path)[0] or "video/mp4"
            self._dlna(url, title or urllib.parse.urlparse(url).netloc, mime)
            return
        yid = re.search(r"(?:v=|youtu\.be/|/shorts/)([\w-]{11})", url)
        if yid and self.samsung.launch("111299001912", 2, f"v={yid.group(1)}"):
            return
        if not self.samsung.launch(BROWSER_APP, 4, url):
            self._hold("cast", url)
            self._reconnect()

    def send_files(self, paths):
        d = self.device
        if not d or is_miracast(d):
            self._say("Miracast · Win+K" if P.IS_WIN else
                      "По Wi‑Fi Direct доступен только повтор экрана — нажмите «Повтор экрана».")
            return
        files = [p for p in paths if os.path.isfile(p) and p.lower().endswith(_MEDIA_EXT)]
        r = self._net()
        if not files:
            self._say("На этот ТВ можно отправить видео, музыку или фото." if r is not None
                      else "На Samsung можно отправить видео, музыку или фото.")
            return
        path = files[0]
        try:
            url = self.server.share(path, d["ip"])
        except OSError as e:                              # no network at all: there is no way to the TV
            print("samsung: no way to the TV:", e, flush=True)
            self._say("Нет сети. Подключите компьютер к Wi‑Fi или кабелем к роутеру.")
            return
        token = self.server.token
        _later(10_000, lambda: self._walled(token))
        if r is not None:
            self._play_net(r, url, os.path.basename(path), mimetypes.guess_type(path)[0] or "video/mp4")
            return
        self._dlna(url, os.path.basename(path), mimetypes.guess_type(path)[0] or "video/mp4")

    def _walled(self, token: str):
        """The TV took the order but never came for the file: is this computer's firewall in the way?"""
        if self.server.token == token and self.server.path and not self.server.fetched:
            wall = FW.text(FW.check(failed=True), F.tr, getattr(self.server, "client", ""))
            if wall:
                self._say(wall)
                F.notify_send(F.NT.failed(wall))

    def _play_net(self, r, url, title, mime):
        """A file or a stream in the TV's own player (LG, Roku, Panasonic)."""
        self._say(_t("Отправляю на ТВ: {title}", title=title))
        tv = self.device or {}
        ip = tv.get("ip")
        loc = tv.get("location") if r.kind == "dlna" else f"http://{ip}:55000/dmr/ddd.xml" if r.kind == "viera" else ""

        def done(res):
            if (self.device or {}).get("ip") != ip:        # another TV chosen meanwhile
                return
            if isinstance(res, Exception):
                self._say(_t("ТВ не принял файл: {err}", err=F.tr(str(res))))
            else:
                self._clear()
        if r.kind == "webos":                              # over its open socket: on this thread
            done(_safe(lambda: r.play(url, title, mime)))
        else:
            self.bridge.run(lambda: _why_refused(lambda: r.play(url, title, mime), ip, lambda: tv.get("location") or loc, mime), done)

    def _dlna(self, url, title, mime):
        d = self.device
        self._say(_t("Отправляю на ТВ: {title}", title=title))
        loc = self.dlna_loc.get(d["ip"])

        def work():
            control = d.get("dlna") or avtransport_url(d["ip"], loc)
            if not control:
                raise RuntimeError(F.tr("ТВ не поддерживает DLNA или он выключен."))
            d["dlna"] = control
            _why_refused(lambda: play_url(control, url, title, mime), d["ip"],
                         lambda: loc or f"http://{d['ip']}:{DLNA_PORT}/dmr", mime)

        def done(res):
            if (self.device or {}).get("ip") != d["ip"]:   # another TV chosen meanwhile
                return
            if isinstance(res, Exception):
                self._say(_t("ТВ не принял файл: {err}", err=F.tr(str(res))))
            else:
                self._clear()
        self.bridge.run(work, done)

    def mirror(self):
        d = self.device or {}
        name = d.get("name") or "Samsung"
        if d.get("power") == "standby" and d.get("mac"):
            wake(d["mac"], d["ip"])
        if P.IS_WIN:
            self._watch_tv_display()
            if not _send_win_k():
                try:
                    os.startfile("ms-settings-connectabledevices:devicediscovery")
                except OSError:
                    pass
            self._say(_t("Подключаюсь к {name}…", name=name))

            def picked(res):
                if (self.device or {}).get("ip") != d.get("ip"):       # another TV was chosen meanwhile
                    return
                if res in ("picked", "already"):       # Windows took over: "Connecting…" is not left standing
                    self._clear()
                else:
                    self._say(_t("В окне «Трансляция» выберите {name}. Если ТВ спросит разрешение — "
                                 "нажмите «Разрешить» пультом.", name=name))
            self.bridge.run(lambda: cast_pick(name), picked)
            return
        if self._gnd_unit:
            stop_mirror_linux(self._gnd_unit)
            self._gnd_unit = None
            self.state.changed.emit()
            return

        def done(res):
            if isinstance(res, Exception):
                self._say(str(res))
                return
            how, unit = res
            if how == "started":
                self._gnd_unit = unit
                self._say(_t("Повтор экрана на {name} запущен.", name=name))
            elif how == "opened":
                self._say(_t("Открываю gnome-network-displays — выберите в нём {name}.", name=name))
            else:
                self._say("Для повтора экрана на Linux нужен gnome-network-displays. "
                          "Установите его из магазина приложений или Flathub.")
            self.state.changed.emit()
        self.bridge.run(lambda: mirror_linux(name), done)

    @property
    def mirroring(self) -> bool:
        return bool(self._gnd_unit) or (P.IS_WIN and bool(self.tv_dev) and self.tv_dev in win_displays())

    def _watch_tv_display(self):
        """After Mirror: the TV's display gets its largest 16:9 mode as soon as it shows up."""
        before = set(win_displays())
        tries = {"n": 0}

        def poll():
            tries["n"] += 1

            def done(res):
                if isinstance(res, tuple):
                    self.tv_dev = res[0]
                    if res[3]:
                        self._say(_t("Экран ТВ: {w}×{h}, без растяжения.", w=res[1], h=res[2]))
                    else:
                        self._clear()
                    self.state.changed.emit()
                    return
                if tries["n"] < 60:                       # up to 2 minutes
                    QTimer.singleShot(2000, poll)
            self.bridge.run(lambda: fix_new_tv_display(before), done)
        QTimer.singleShot(2000, poll)

    def close(self):
        self.samsung.close()
        for r in self.net.values():
            r.close()
        self.server.stop()
