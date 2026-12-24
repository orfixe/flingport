# SPDX-License-Identifier: MIT
"""TV cleanup: switch off the maker's ad, promo and telemetry preinstalls on an Android TV /
Google TV, reversibly, only when the user asks.

What FlingPort does here, and nothing else:
  - looks (read-only): `getprop`, `settings get`, `pm list packages`, `pm list packages -d` and
    which apps answer the Home button, then offers only the packages from the lists below that
    are actually installed on this TV — never a launcher that is Home, the keyboard in use, or
    anything in PROTECTED;
  - switches off: `pm disable-user --user 0 <pkg>`, one package per command, the name checked
    against PKG_RE and against these lists. Never uninstall, never `pm clear`;
  - remembers every change in fling.json under the TV ("tv_tweaks" → TV key), so "Restore all"
    turns exactly those back on with `pm enable --user 0 <pkg>` (`cmd package install-existing`
    when the package went missing for the user);
  - optional: window / transition / animator animation scales 0.5, the old values kept and put back.

The lists are curated from public sources (each entry names its own): Universal Android
Debloater Next Generation's package list and removal levels, CleanYourTV's per-TV lists
(Gathin23/cleanyourtv, MIT, tested on real sets), the Android TV Debloat Toolkit and
owners' write-ups. Risk here: safe (ads, promos, telemetry, demo modes — nothing a person
uses stops working), caution (a feature goes away: it says which), expert (system pieces
some TVs lean on; collapsed and red in the window). See docs/tv-cleanup.md.

Everything that talks to the TV runs on State.bg (off the UI thread) through fling_app's
adb_cmd; tests swap ADB / ADB_READY for fakes.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Callable

# ---- sources

CYT_COMMIT = "2e51b2920d3c1162cdc1cbbcb760ff745a34e29a"


def _cyt(profile: str) -> str:
    return f"https://github.com/Gathin23/cleanyourtv/blob/{CYT_COMMIT}/examples/{profile}/debloat.txt"


SOURCES: dict[str, tuple[str, str]] = {   # key → (short name, URL)
    "uad": ("UAD-ng", "https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation"
                      "/blob/main/resources/assets/uad_lists.json"),
    "cyt": ("CleanYourTV", f"https://github.com/Gathin23/cleanyourtv/tree/{CYT_COMMIT}/examples"),
    "cyt-mibox2": ("CleanYourTV: Mi Box S 2", _cyt("xiaomi-mi-box-s-2nd-gen")),
    "cyt-mibox": ("CleanYourTV: Mi Box S", _cyt("xiaomi-mi-box-s")),
    "cyt-mitv": ("CleanYourTV: Mi TV", _cyt("xiaomi-mitv-axfr0")),
    "cyt-ccgtv": ("CleanYourTV: Chromecast GTV", _cyt("google-chromecast-gtv-4k")),
    "cyt-streamer": ("CleanYourTV: Google TV Streamer", _cyt("google-tv-streamer-4k-kirkwood")),
    "cyt-sony": ("CleanYourTV: BRAVIA XR A80J", _cyt("sony-xr-65a80j")),
    "cyt-sony2": ("CleanYourTV: BRAVIA VH21", _cyt("sony-bravia-4k-vh21")),
    "cyt-tcl": ("CleanYourTV: TCL C7K", _cyt("tcl-65c7k-google-tv")),
    "cyt-tcl2": ("CleanYourTV: TCL C725", _cyt("tcl-55c725")),
    "cyt-philips": ("CleanYourTV: Philips OLED807", _cyt("philips-65oled807")),
    "cyt-philips2": ("CleanYourTV: Philips Google TV", _cyt("philips-google-tv-ta1")),
    "cyt-sharp": ("CleanYourTV: SHARP AQUOS", _cyt("sharp-aquos-tve23a")),
    "cyt-shield": ("CleanYourTV: SHIELD TV 2019", _cyt("nvidia-shield-tv-2019")),
    "cyt-fire": ("CleanYourTV: Fire TV Stick 4K Max", _cyt("amazon-fire-tv-stick-4k-max-2023")),
    "atvdt": ("Android TV Debloat Toolkit", "https://github.com/seun-novodev/android-tv-debloat-toolkit"),
    "mitv-blog": ("Minimal Mi TV launcher", "https://bhupixb.github.io/blog/11-minimal-mitv-launcher/"),
    "aosp-ads": ("source.android.com", "https://source.android.com/docs/core/ota/modular-system/adservices"),
    "aosp-odp": ("source.android.com",
                 "https://source.android.com/docs/core/ota/modular-system/ondevicepersonalization"),
    "devopts": ("developer.android.com", "https://developer.android.com/studio/debug/dev-options"),
}

# ---- the lists

RISKS = ("safe", "caution", "expert")


@dataclass(frozen=True)
class Tweak:
    pkg: str            # exact package, or "prefix.*" for a family (android.autoinstalls.config.*)
    vendor: str         # VENDORS key
    risk: str           # safe | caution | expert
    name: str           # what people call it
    ru: str             # what it does and what stops working without it
    en: str
    src: tuple[str, ...]

    @property
    def tvs(self) -> int:
        """On how many TVs of CleanYourTV's lists it is switched off."""
        return SEEN.get(self.pkg, 0)

    def desc(self, en: bool) -> str:
        return self.en if en else self.ru

    def matches(self, pkg: str) -> bool:
        if self.pkg.endswith(".*"):
            return pkg.startswith(self.pkg[:-1]) and len(pkg) > len(self.pkg) - 1
        return pkg == self.pkg


def _t(vendor: str, risk: str, pkg: str, name: str, ru: str, en: str, *src: str) -> Tweak:
    return Tweak(pkg, vendor, risk, name, ru, en, tuple(src))


# What FlingPort never offers and never switches off, whatever a list says: the system itself,
# Home, setup, the keyboard, the remote, Play, network / Bluetooth / HDMI / tuner, DRM, Cast
# (FlingPort itself casts through it), Fire OS's own core, and FlingPort's own TV apps.
PROTECTED = frozenset({
    "android", "com.android.systemui", "com.android.settings", "com.android.tv.settings",
    "com.android.shell", "com.android.phone", "com.android.bluetooth", "com.android.se",
    "com.android.vending", "com.google.android.gms", "com.google.android.gsf",
    "com.google.android.packageinstaller", "com.android.packageinstaller",
    "com.google.android.permissioncontroller", "com.android.permissioncontroller",
    "com.google.android.ext.services", "com.android.ext.services", "com.android.location.fused",
    "com.android.keychain", "com.android.externalstorage", "com.android.mtp", "com.android.wifi.dialog",
    "com.android.tv.frameworkpackagestubs", "com.google.android.tv.frameworkpackagestubs",
    "com.google.android.webview", "com.android.webview", "com.google.android.modulemetadata",
    "com.google.android.tv.remote.service", "com.google.android.tv.remote",
    "com.google.android.apps.mediashell", "com.google.android.gms.cast.receiver",
    "com.google.android.apps.tv.launcherx", "com.google.android.tvlauncher",
    "com.google.android.leanbacklauncher", "com.google.android.tungsten.setupwraith",
    "com.google.android.tv.axel", "com.google.android.tv.dfuservice", "com.google.android.speech.pumpkin",
    "com.google.android.tv.setupwraith", "com.android.tv", "com.android.tv.settings.overlay",
    "com.google.android.youtube.tv",
    # vendors: launchers, inputs, remotes, setup, framework
    "com.mitv.tvhome", "mitv.service", "com.mi.bluetooth", "com.xiaomi.bluetooth", "com.xiaomi.mitv.res",
    "com.xiaomi.gtv.settings", "com.xiaomi.mitv.settings",
    "com.tcl.tv", "com.tcl.tvinput", "com.tcl.suspension", "com.tcl.autopair", "com.tcl.tcl_bt_rcu_service",
    "com.tcl.initsetup", "com.tcl.framework.custom", "com.tcl.android.launcher", "com.tcl.cyberui",
    "com.tcl.inputmethod.international", "com.tcl.keycustomfunctionservice",
    "com.sony.dtv.tvx", "com.sony.dtv.systemupdate", "com.sony.dtv.tvlauncher",
    "com.nvidia.shield.remote.server", "com.nvidia.shield.ask", "com.nvidia.benchmarkblocker",
    "com.amazon.tv.launcher", "com.amazon.tv.oobe", "com.amazon.device.software.ota",
    "com.amazon.device.software.ota.override", "com.amazon.tcomm", "com.amazon.tcomm.client",
    "com.amazon.whisperlink.core.android", "com.amazon.tv.settings", "com.amazon.tv.settings.v2",
    "com.amazon.vizzini", "com.amazon.tv.inputpreference.service", "com.amazon.device.crashmanager",
    "com.amazon.device.logmanager", "com.amazon.device.metrics", "com.fireos.usagestats.proxy",
    "org.droidtv.playtv", "org.droidtv.settings", "org.droidtv.nettv_launcherapp",
    # what TVs did not start or show a picture without (CleanYourTV's owners: #321, #884, #1578, #2803)
    "android.ext.services", "android.ext.shared", "com.android.ext.shared", "com.google.android.ext.shared",
    "com.android.sdksandbox", "com.google.android.sdksandbox", "com.android.modulemetadata",
    "com.cltv.mal", "com.mediatek.tis", "com.tianci.movieplatform",
})
PROTECTED_PREFIXES = (
    "com.android.providers.", "com.google.android.inputmethod", "com.android.inputmethod",
    "com.android.networkstack", "com.google.android.networkstack", "com.android.server.",
    "com.droidlogic", "com.mediatek.tv", "com.mediatek.wwtv", "com.mediatek.dtv",
    "com.android.tv.overlay", "com.google.android.overlay", "com.nvidia.shieldtech",
    "app.fling.", "com.android.cts.",
)

_A, _X, _TC, _S, _P, _SH, _N, _F_ = "android", "xiaomi", "tcl", "sony", "philips", "sharp", "nvidia", "amazon"
SAFE, CAUTION, EXPERT = RISKS

TWEAKS: list[Tweak] = [
    # Android TV / Google TV (any maker)
    _t(_A, SAFE, "com.google.android.feedback", "Google Feedback",
       "Отправляет в Google отзывы и отчёты о сбоях приложений. Без него пропадёт только форма «Отправить отзыв».",
       "Sends feedback and app crash reports to Google. Only the “Send feedback” form goes away.",
       "uad", "cyt-ccgtv"),
    _t(_A, SAFE, "com.android.tv.feedbackconsent", "Feedback consent",
       "Окно согласия на отправку отзывов и диагностики. Ничего видимого не ломает.",
       "The consent dialog for sending feedback and diagnostics. Nothing visible breaks.",
       "cyt-ccgtv", "cyt-sharp"),
    _t(_A, SAFE, "com.google.android.tv.bugreportsender", "Bug report sender",
       "Отправляет отчёты об ошибках системы. Нужен только если об этом попросит поддержка.",
       "Uploads system bug reports. Only needed if support asks for one.",
       "uad", "cyt-mibox"),
    _t(_A, SAFE, "com.google.android.apps.tv.netoscope", "Connectivity diagnostics",
       "Диагностика сети с отчётами в Google. Сеть работает и без него.",
       "Network diagnostics that report to Google. The network works without it.",
       "uad", "cyt-ccgtv"),
    _t(_A, SAFE, "com.android.adservices.api", "Android AdServices",
       "Рекламные службы Privacy Sandbox (рекламные темы и измерение рекламы). Android может не дать "
       "отключить системный модуль — тогда FlingPort покажет ошибку.",
       "Privacy Sandbox ad services (ad topics, ad measurement). Android may refuse to disable this "
       "system module; FlingPort then shows an error.",
       "uad", "aosp-ads", "cyt-sharp"),
    _t(_A, SAFE, "com.android.ext.adservices.api", "Android AdServices (ext)",
       "Вторая часть рекламных служб Privacy Sandbox (Android 14).",
       "The second part of the Privacy Sandbox ad services (Android 14).", "uad", "aosp-ads"),
    _t(_A, SAFE, "com.google.android.adservices.api", "Google AdServices",
       "Рекламные службы Privacy Sandbox в сборке Google.",
       "Privacy Sandbox ad services, Google's build.", "uad", "aosp-ads", "cyt-ccgtv"),
    _t(_A, SAFE, "com.google.android.ext.adservices.api", "Google AdServices (ext)",
       "Вторая часть рекламных служб Privacy Sandbox в сборке Google.",
       "The second part of Google's Privacy Sandbox ad services.", "cyt-ccgtv", "cyt-streamer"),
    _t(_A, SAFE, "com.android.ondevicepersonalization.services", "On-device personalization",
       "Персонализация рекламы на самом устройстве (часть Privacy Sandbox).",
       "On-device ad personalization (part of the Privacy Sandbox).", "uad", "aosp-odp", "cyt-sharp"),
    _t(_A, SAFE, "com.google.android.ondevicepersonalization.services", "On-device personalization (Google)",
       "Персонализация рекламы на устройстве, сборка Google.",
       "On-device ad personalization, Google's build.", "uad", "aosp-odp", "cyt-ccgtv"),
    _t(_A, SAFE, "com.android.federatedcompute.services", "Federated compute",
       "Обучение моделей на данных об использовании устройства (для персонализации).",
       "Trains models on how the device is used (for personalization).", "uad", "aosp-odp", "cyt-sharp"),
    _t(_A, SAFE, "com.google.android.federatedcompute", "Federated compute (Google)",
       "То же, сборка Google.", "The same, Google's build.", "uad", "cyt-ccgtv"),
    _t(_A, SAFE, "android.autoinstalls.config.*", "Partner auto-installs",
       "Список приложений партнёров, которые Google Play сам доустанавливает на этот ТВ. После отключения "
       "Play перестанет ставить их сам; уже установленные останутся.",
       "The list of partner apps Google Play installs on this TV by itself. Once off, Play stops "
       "installing them; apps already installed stay.", "cyt-mibox2", "cyt-tcl", "cyt-sony"),
    _t(_A, SAFE, "com.google.android.play.games", "Google Play Games",
       "Предустановленное приложение Play Игры. Игры работают без него.",
       "The preinstalled Play Games app. Games run without it.", "uad", "cyt-ccgtv"),
    _t(_A, SAFE, "com.google.android.syncadapters.calendar", "Calendar sync",
       "Синхронизация Google Календаря — на ТВ нет приложения календаря.",
       "Google Calendar sync — a TV has no calendar app.", "cyt-sony", "cyt-philips"),
    _t(_A, SAFE, "com.google.android.onetimeinitializer", "One-time initializer",
       "Срабатывает один раз при первой настройке, потом не нужен.",
       "Runs once at first setup, not needed afterwards.", "cyt-shield", "cyt-philips"),
    _t(_A, SAFE, "com.android.printspooler", "Print spooler",
       "Служба печати. С ТВ никто не печатает.", "The print service. Nobody prints from a TV.",
       "uad", "cyt-ccgtv"),
    _t(_A, SAFE, "com.google.android.apps.nbu.smartconnect.tv", "Google data saver VPN",
       "Экономия трафика через VPN Google. Без неё интернет работает как обычно.",
       "Google's data-saver VPN. The internet works as usual without it.", "cyt-shield", "atvdt"),
    _t(_A, SAFE, "tv.samba.ssm", "Samba TV",
       "Samba TV: распознаёт, что идёт на экране (ACR), и продаёт эти данные рекламодателям.",
       "Samba TV: recognises what is on screen (ACR) and sells that data to advertisers.",
       "cyt-sony", "cyt-philips2"),
    _t(_A, SAFE, "tv.samba.ssm.ui", "Samba TV (UI)",
       "Экран настроек Samba TV.", "Samba TV's settings screen.", "cyt-sony"),
    _t(_A, SAFE, "tv.anoki.acr.anokiacroptin", "Anoki ACR",
       "Anoki: распознавание того, что на экране, для рекламы.",
       "Anoki: recognises what is on screen, for ads.", "cyt-sharp"),
    _t(_A, SAFE, "tv.anoki.acr.controller", "Anoki ACR controller",
       "Служба распознавания контента Anoki.", "Anoki's content recognition service.", "cyt"),
    _t(_A, SAFE, "tv.alphonso.alphonso_eula", "Alphonso",
       "Рекламный трекер Alphonso: читает статистику использования приложений.",
       "Alphonso ad tracking: reads app usage stats.", "cyt-mibox"),
    _t(_A, SAFE, "tv.inscape.tvclient.inscapeacr", "Inscape ACR",
       "Inscape: распознавание того, что на экране, для рекламы.",
       "Inscape: recognises what is on screen, for ads.", "cyt"),
    _t(_A, SAFE, "fusion.android.tv.demo", "Store demo mode",
       "Демо-режим для витрины магазина.", "The shop-window demo mode.", "cyt-sharp"),
    _t(_A, CAUTION, "com.amazon.amazonvideo.livingroom", "Prime Video",
       "Предустановленный Prime Video. Отключайте, если не пользуетесь; некоторые прошивки включают его обратно.",
       "The preinstalled Prime Video. Disable it if unused; some firmware turns it back on.",
       "uad", "cyt-mibox2"),
    _t(_A, CAUTION, "com.google.android.videos", "Google TV (movies)",
       "Магазин фильмов Google TV / Play Фильмы. Пропадёт доступ к купленным в нём фильмам и вкладка магазина.",
       "Google TV / Play Movies store. Films bought there and the store tab go away.",
       "uad", "cyt-sony2", "cyt-ccgtv"),
    _t(_A, CAUTION, "com.google.android.youtube.tvmusic", "YouTube Music",
       "Предустановленный YouTube Music. Отключайте, если не слушаете музыку на ТВ.",
       "The preinstalled YouTube Music. Disable it if you don't play music on the TV.", "uad", "mitv-blog"),
    _t(_A, CAUTION, "com.netflix.ninja", "Netflix",
       "Предустановленный Netflix. Кнопка Netflix на пульте перестанет работать.",
       "The preinstalled Netflix. The remote's Netflix button stops working.", "atvdt", "cyt-philips"),
    _t(_A, CAUTION, "com.google.android.partnersetup", "Google Partner Setup",
       "Партнёрские настройки и учёт установок (RLZ). Иногда работает в фоне.",
       "Partner customisations and install attribution (RLZ). Sometimes runs in the background.",
       "uad", "cyt-mibox2", "cyt-sony"),
    _t(_A, CAUTION, "com.google.android.apps.tv.dreamx", "Ambient mode",
       "Заставка Google TV с фото и подсказками (~190 МБ памяти). Без неё ТВ покажет простую заставку.",
       "Google TV's screensaver with photos and tips (~190 MB). The TV falls back to a basic screensaver.",
       "uad", "cyt-ccgtv", "cyt-philips2"),
    _t(_A, CAUTION, "com.google.android.backdrop", "Backdrop screensaver",
       "Заставка Android TV с фотографиями. Без неё заставка станет простой.",
       "Android TV's photo screensaver. The screensaver becomes a basic one.", "uad", "cyt-ccgtv"),
    _t(_A, CAUTION, "com.google.android.marvin.talkback", "TalkBack",
       "Экранный диктор для незрячих. Не отключайте, если им кто-то пользуется.",
       "The screen reader for blind users. Keep it if anyone relies on it.", "uad", "cyt-ccgtv"),
    _t(_A, CAUTION, "com.google.android.tts", "Google text-to-speech",
       "Синтез речи Google: без него TalkBack и чтение вслух замолчат.",
       "Google's speech engine: TalkBack and read-aloud go silent without it.", "cyt-sony2", "cyt-sharp"),
    _t(_A, CAUTION, "com.google.android.tv.remotecontrol.logging", "Remote usage logging",
       "Журнал использования пульта (Chromecast, Google TV Streamer). Пульт работает и без него.",
       "Logs how the remote is used (Chromecast, Google TV Streamer). The remote works without it.",
       "cyt-ccgtv", "cyt-streamer", "uad"),
    _t(_A, CAUTION, "com.google.android.leanbacklauncher.recommendations", "Launcher recommendations",
       "Рекомендации для строк старого главного экрана Android TV.",
       "Recommendations for the old Android TV home screen rows.", "atvdt", "mitv-blog"),
    _t(_A, CAUTION, "com.google.android.sss.authbridge", "Set up from phone",
       "Помощник «настроить ТВ с телефона». После первой настройки не нужен.",
       "The “set up with your phone” helper. Not needed after first setup.", "cyt-philips"),
    _t(_A, EXPERT, "com.google.android.tvrecommendations", "Android TV Core Services",
       "Рекомендации главного экрана. На некоторых ТВ от этой службы зависят строки и уведомления "
       "главного экрана — после отключения главный экран может работать с ошибками.",
       "Home screen recommendations. On some TVs the home screen rows and notifications depend on it — "
       "the home screen may misbehave without it.", "uad", "atvdt", "cyt-mibox"),
    _t(_A, EXPERT, "com.google.android.katniss", "Google Assistant / voice search",
       "Google Ассистент и голосовой поиск (~230 МБ памяти). Кнопка микрофона и поиск на главном экране перестанут работать.",
       "Google Assistant and voice search (~230 MB). The mic button and home-screen search stop working.",
       "uad", "cyt-philips2", "cyt-tcl"),
    _t(_A, EXPERT, "com.google.android.tv", "Live Channels",
       "Приложение «Live Channels». На ТВ с антенной или кабелем не трогайте — может пропасть эфирное ТВ.",
       "The “Live Channels” app. Leave it on a TV with antenna or cable — broadcast TV may go away.",
       "uad", "cyt-shield", "cyt-mibox"),

    # Xiaomi (Mi Box, Mi TV Stick, Mi TV / PatchWall)
    _t(_X, SAFE, "com.miui.tv.analytics", "Mi Analytics",
       "Аналитика Xiaomi: читает журналы и статистику приложений и отправляет их.",
       "Xiaomi analytics: reads logs and app usage and sends them.", "uad", "cyt-mibox", "cyt-mibox2"),
    _t(_X, SAFE, "com.xiaomi.statistic", "Xiaomi statistics",
       "Отправка статистики использования в Xiaomi.", "Uploads usage statistics to Xiaomi.",
       "cyt-mibox2", "cyt-mitv"),
    _t(_X, SAFE, "com.miui.analytics", "MIUI Analytics",
       "Аналитика MIUI.", "MIUI analytics.", "cyt"),
    _t(_X, SAFE, "com.mitv.tvhome.oemtab", "Xiaomi ad row",
       "Рекламная строка Xiaomi на главном экране.", "Xiaomi's ad row on the home screen.", "cyt-mibox2"),
    _t(_X, SAFE, "com.mitv.tvhome.michannel", "Mi Channel",
       "Строки рекомендаций Mi Channel на главном экране.", "Mi Channel recommendation rows on the home screen.",
       "uad", "cyt-mibox"),
    _t(_X, SAFE, "com.mitv.tvhome.mitvplus", "Xiaomi TV+",
       "Бесплатные каналы Xiaomi TV+ с рекламой. Кнопка Xiaomi TV+ на пульте перестанет работать.",
       "Xiaomi TV+ ad-funded channels. The remote's Xiaomi TV+ button stops working.",
       "cyt-mibox2", "mitv-blog"),
    _t(_X, SAFE, "com.xiaomi.mitv.handbook", "Mi TV handbook",
       "Встроенное руководство пользователя.", "The built-in user manual.", "cyt"),
    _t(_X, SAFE, "com.xiaomi.mitv.manualhelp", "Mi TV manual",
       "Справка по ТВ.", "TV help pages.", "cyt"),
    _t(_X, SAFE, "com.mitv.shoplugin", "Mi shop plugin",
       "Магазин Xiaomi на главном экране.", "Xiaomi's shop on the home screen.", "cyt"),
    _t(_X, SAFE, "com.xiaomi.mitv.shop", "Mi shop",
       "Магазин Xiaomi.", "Xiaomi's shop.", "cyt"),
    _t(_X, CAUTION, "com.mitv.tvhome.atv", "PatchWall",
       "Оболочка PatchWall с рекомендациями Xiaomi. Если PatchWall у вас главный экран, FlingPort её не предложит.",
       "Xiaomi's PatchWall with its recommendations. If PatchWall is your home screen, FlingPort won't offer it.",
       "uad", "cyt-mibox2", "mitv-blog"),
    _t(_X, CAUTION, "com.xm.webcontent", "Xiaomi web content",
       "Веб-промо Xiaomi. По данным UAD-ng через него же идут некоторые сообщения вроде «Устанавливается приложение».",
       "Xiaomi web promos. UAD-ng says some messages like “App installing” go through it too.",
       "uad", "cyt-mibox2", "mitv-blog"),
    _t(_X, CAUTION, "com.xiaomo.tv.milegal", "Xiaomi legal",
       "Юридические тексты и согласия Xiaomi.", "Xiaomi's legal texts and consents.", "cyt-mitv"),
    _t(_X, CAUTION, "com.xiaomi.mitv.tvmanager", "Mi TV Manager",
       "«Менеджер» Xiaomi: очистка и ускорение. После отключения пропадёт его плитка.",
       "Xiaomi's cleaner / booster. Its tile goes away.", "cyt-mitv", "mitv-blog"),
    _t(_X, CAUTION, "com.xiaomi.mitv.tvpush.tvpushservice", "Mi push service",
       "Push-уведомления и промо от Xiaomi.", "Push messages and promos from Xiaomi.", "cyt"),
    _t(_X, CAUTION, "com.xiaomi.gamecenter.sdk.service.mibox", "Mi game center",
       "Игровой центр Xiaomi.", "Xiaomi's game centre.", "cyt"),
    _t(_X, CAUTION, "com.duokan.videodaily", "Duokan video daily",
       "Видео-рекомендации Duokan.", "Duokan video recommendations.", "cyt"),
    _t(_X, CAUTION, "com.mitv.dream", "Mi screensaver",
       "Заставка Xiaomi. ТВ перейдёт на другую заставку.", "Xiaomi's screensaver. The TV uses another one.",
       "cyt"),
    _t(_X, CAUTION, "com.mitv.download.service", "Mi download service",
       "Помощник загрузок службы обновлений Xiaomi.", "The download helper of Xiaomi's update service.",
       "uad", "cyt-mibox"),
    _t(_X, CAUTION, "com.xiaomi.android.tvsetup.partnercustomizer", "Remote shortcut buttons",
       "Кнопки Netflix / YouTube / Prime Video на пульте перестанут работать. При первой настройке "
       "доустанавливает партнёрские приложения.",
       "The remote's Netflix / YouTube / Prime Video buttons stop working. At first setup it installs "
       "partner apps.", "cyt-mibox2", "uad"),
    _t(_X, CAUTION, "com.mitv.milinkservice", "MiLink",
       "Трансляция с телефонов Xiaomi (MiLink). Chromecast работает отдельно.",
       "Casting from Xiaomi phones (MiLink). Chromecast is separate.", "uad", "cyt-mibox"),
    _t(_X, CAUTION, "com.xiaomi.mitv.smartshare", "Miracast (Smart Share)",
       "Повтор экрана по Miracast. Перестанет работать «Трансляция экрана» с телефонов и ноутбуков по Miracast.",
       "Miracast screen mirroring from phones and laptops stops working.", "cyt-mitv"),
    _t(_X, CAUTION, "com.xiaomi.wfdsinkhelperservice", "Miracast helper",
       "Помощник Miracast (Wi-Fi Display). Отключайте вместе со Smart Share.",
       "Miracast (Wi-Fi Display) helper. Goes with Smart Share.", "cyt-mitv"),
    _t(_X, CAUTION, "com.xiaomi.mimusic2", "Mi Music",
       "Музыкальный плеер Xiaomi для USB-накопителей.", "Xiaomi's music player for USB drives.",
       "cyt-mitv", "mitv-blog"),
    _t(_X, CAUTION, "com.mitv.gallery", "Mi Gallery",
       "Просмотр фото с USB-накопителей.", "Photo viewer for USB drives.", "mitv-blog"),
    _t(_X, CAUTION, "com.xiaomi.mitv.mediaexplorer", "Mi Media Explorer",
       "Проводник медиафайлов на USB. Без него встроенный просмотр флешек пропадёт.",
       "The USB media browser. Built-in USB playback goes away.", "mitv-blog"),
    _t(_X, CAUTION, "com.mitv.videoplayer", "Mi Video Player",
       "Видеоплеер Xiaomi (с рекламой Google). Им пользуются MiLink и просмотр флешек.",
       "Xiaomi's video player (with Google ads). MiLink and USB playback use it.", "uad", "cyt-mibox"),
    _t(_X, CAUTION, "com.xiaomi.amazon.alexa", "Alexa (Xiaomi)",
       "Управление ТВ через Alexa.", "TV control through Alexa.", "cyt"),
    _t(_X, EXPERT, "com.xiaomi.mitv.updateservice", "Xiaomi update service",
       "Обновления прошивки и PatchWall. Пока отключено — обновлений не будет; включите перед проверкой обновлений.",
       "Firmware and PatchWall updates. No updates while it's off; turn it on to check for one.",
       "cyt-mibox2", "cyt-mibox"),
    _t(_X, EXPERT, "com.xiaomi.tvqs.overseas", "Xiaomi log uploader",
       "По разбору CleanYourTV — загрузчик журналов и отчётов о сбоях, но отключённым не проверялся.",
       "Per CleanYourTV's look inside, a log and crash uploader — but not tested disabled.", "cyt-mibox2"),
    _t(_X, EXPERT, "com.mitv.cloudcontrol", "Xiaomi cloud control",
       "Удалённое управление настройками ТВ со стороны Xiaomi. Что именно от него зависит — не изучено.",
       "Xiaomi's remote control of TV settings. What depends on it is not well known.", "cyt"),

    # TCL
    _t(_TC, SAFE, "com.tcl.esticker", "TCL store sticker",
       "Демо-наклейка для витрины магазина.", "The shop-window demo sticker.", "cyt-tcl", "cyt-tcl2"),
    _t(_TC, SAFE, "com.tcl.exhibit", "TCL demo mode",
       "Переключатель демо-режима для магазина.", "The shop demo-mode switcher.", "cyt-tcl"),
    _t(_TC, SAFE, "com.tcl.messagebox", "TCL MessageBox",
       "Push-сообщения и промо TCL.", "TCL's push messages and promos.", "cyt-tcl", "atvdt"),
    _t(_TC, SAFE, "com.tcl.bi", "TCL analytics",
       "Аналитика TCL.", "TCL analytics.", "cyt-tcl2"),
    _t(_TC, SAFE, "com.tcl.logkit", "TCL log kit",
       "Сбор и отправка журналов.", "Collects and uploads logs.", "cyt-tcl"),
    _t(_TC, SAFE, "com.tcl.tv.tclhome_passive", "TCL home push",
       "Подкладывает контент TCL на главный экран при загрузке.", "Pushes TCL content to the home screen at boot.",
       "cyt-tcl", "cyt-tcl2"),
    _t(_TC, SAFE, "com.tcl.overseasappshow", "TCL app ads",
       "Реклама приложений от TCL.", "TCL's app ads.", "atvdt", "cyt-tcl2"),
    _t(_TC, SAFE, "com.tcl.bootadservice", "TCL boot ads",
       "Реклама при включении ТВ.", "Ads at power-on.", "atvdt"),
    _t(_TC, SAFE, "com.tcl.screenadservice", "TCL screen ads",
       "Рекламная служба экрана TCL.", "TCL's screen ad service.", "atvdt"),
    _t(_TC, SAFE, "com.tcl.ocean.instructions", "TCL e-manual",
       "Электронное руководство.", "The e-manual.", "cyt-tcl", "cyt-tcl2"),
    _t(_TC, SAFE, "com.tcl.repairguide", "TCL repair guide",
       "Справка по ремонту.", "Repair guide.", "cyt-tcl"),
    _t(_TC, CAUTION, "com.tcl.waterfall.overseas", "TCL Channel",
       "Браузер фильмов и сериалов TCL с рекомендациями.", "TCL's movie and show recommendation browser.",
       "cyt-tcl", "cyt-tcl2"),
    _t(_TC, CAUTION, "com.tcl.channelplus", "TCL Live (FAST)",
       "Бесплатные каналы TCL Live с рекламой.", "TCL Live ad-funded channels.", "cyt-tcl", "cyt-tcl2"),
    _t(_TC, CAUTION, "com.tcl.partnercustomizer", "TCL home rows",
       "Настройки TCL для строк главного экрана Google TV.", "TCL's tweaks to the Google TV home rows.",
       "cyt-tcl", "cyt-tcl2"),
    _t(_TC, CAUTION, "com.tcl.usercenter", "TCL account",
       "Вход в аккаунт TCL и напоминания о нём.", "TCL account sign-in and its nags.", "cyt-tcl", "atvdt"),
    _t(_TC, CAUTION, "com.tcl.useragreement", "TCL user agreement",
       "Пользовательское соглашение TCL.", "TCL's user agreement.", "cyt-tcl2"),
    _t(_TC, CAUTION, "com.tcl.guard", "TCL Guard",
       "«Очистка» и менеджер приложений TCL.", "TCL's cleaner and app manager.", "cyt-tcl", "atvdt"),
    _t(_TC, CAUTION, "com.tcl.tvweishi", "TCL antivirus",
       "Антивирус TCL.", "TCL's antivirus.", "atvdt"),
    _t(_TC, CAUTION, "com.tcl.smartalexa", "TCL Alexa",
       "Управление через Alexa.", "Alexa control.", "cyt-tcl"),
    _t(_TC, CAUTION, "com.tcl.interactive", "TCL TIAS",
       "Фоновая служба TCL TIAS.", "TCL's TIAS background service.", "cyt-tcl"),
    _t(_TC, CAUTION, "com.tcl.hotelmenu", "TCL hotel menu",
       "Гостиничный режим.", "Hotel mode.", "cyt-tcl"),
    _t(_TC, CAUTION, "com.tcl.ui_mediaCenter", "TCL Media Center",
       "Плеер для USB-накопителей. Без него флешки встроенным плеером не открыть.",
       "The USB media player. USB drives won't open in the built-in player.", "cyt-tcl", "cyt-tcl2"),
    _t(_TC, CAUTION, "com.tcl.gallery", "TCL Gallery",
       "Фото с USB и заставка TCL.", "USB photos and TCL's screensaver.", "cyt-tcl", "atvdt"),
    _t(_TC, CAUTION, "com.tcl.MultiScreenInteraction_TV", "TCL T-Cast",
       "Трансляция и пульт с телефона через T-Cast. Chromecast работает отдельно.",
       "Casting and phone remote through T-Cast. Chromecast is separate.", "cyt-tcl2", "atvdt"),
    _t(_TC, CAUTION, "com.tcl.appmarket2", "TCL App Market",
       "Магазин приложений TCL.", "TCL's app store.", "atvdt"),
    _t(_TC, CAUTION, "com.tcl.browser", "TCL Browser",
       "Браузер TCL.", "TCL's browser.", "atvdt"),
    _t(_TC, CAUTION, "com.tcl.notereminder", "TCL Notes",
       "Заметки и напоминания.", "Notes and reminders.", "atvdt"),
    _t(_TC, EXPERT, "com.tcl.ttvs", "TCL TCSCore",
       "Сразу и слежка Samba TV, и аналитика, и основа Alexa и T-Cast. Многие оставляют включённым.",
       "Samba TV tracking, analytics, the Alexa core and T-Cast in one. Many keep it on.", "cyt-tcl", "uad"),
    _t(_TC, EXPERT, "com.tcl.dashboard", "TCL quick settings",
       "Панель быстрых настроек (кнопка с шестерёнкой на пульте). Без неё кнопка перестанет открывать панель.",
       "The quick-settings panel (the remote's gear key). The key stops opening it.", "cyt-tcl2", "atvdt"),
    _t(_TC, EXPERT, "com.tcl.versionUpdateApp", "TCL firmware updater",
       "Обновления прошивки TCL. Пока отключено — обновлений не будет.",
       "TCL firmware updates. No updates while it's off.", "cyt-tcl2"),

    # Sony BRAVIA
    _t(_S, SAFE, "com.sony.dtv.promos", "Sony promos",
       "Промо-предложения Sony.", "Sony's promotional offers.", "uad", "cyt-sony2"),
    _t(_S, SAFE, "com.sony.dtv.sonyselect", "Sony Select",
       "Плитка с рекомендуемыми подписками и приложениями.", "The tile pushing subscriptions and apps.",
       "uad", "cyt-sony"),
    _t(_S, SAFE, "com.sony.dtv.smarthelp", "Sony help",
       "Справка по Smart TV.", "Smart TV help.", "uad", "cyt-sony"),
    _t(_S, SAFE, "com.sony.dtv.helpguidecontents", "Help guide contents",
       "Содержимое справки.", "Help guide contents.", "cyt-sony2"),
    _t(_S, SAFE, "com.sony.dtv.customersupport", "Customer support tile",
       "Плитка поддержки Sony.", "Sony's support tile.", "cyt-sony", "cyt-sony2"),
    _t(_S, SAFE, "com.sony.dtv.notificationcenter", "BRAVIA notifications",
       "Напоминания пользоваться приложениями Sony. Обычные уведомления остаются.",
       "Reminders to use Sony's apps. Other notifications stay.", "uad", "cyt-sony"),
    _t(_S, SAFE, "com.sony.dtv.demosupport", "Demo support",
       "Демо-режим для магазина.", "Shop demo mode.", "cyt-sony", "cyt-sony2"),
    _t(_S, SAFE, "com.sony.dtv.demosystemsupport", "Demo system support",
       "Демо-режим для магазина.", "Shop demo mode.", "cyt-sony", "cyt-sony2"),
    _t(_S, SAFE, "com.sony.dtv.multiscreendemo", "Multi-screen demo",
       "Демо для магазина.", "Shop demo.", "cyt-sony", "cyt-sony2"),
    _t(_S, SAFE, "com.sony.dtv.demomode", "Demo mode",
       "Демо-режим для магазина.", "Shop demo mode.", "cyt"),
    _t(_S, SAFE, "com.sony.dtv.imanual", "i-Manual",
       "Встроенное руководство.", "The built-in manual.", "cyt"),
    _t(_S, SAFE, "com.sonyericsson.idd.agent", "Sony IDD agent",
       "Сбор данных об использовании для Sony.", "Usage-data agent for Sony.", "cyt-sony", "cyt-sony2"),
    _t(_S, SAFE, "com.sony.dtv.sonybugreportsys", "Sony bug reports",
       "Отправка отчётов об ошибках в Sony.", "Sends bug reports to Sony.", "cyt-sony", "cyt-sony2"),
    _t(_S, SAFE, "com.sony.dtv.livingfit", "Living Fit",
       "Режим «ТВ как картина». На обычную заставку не влияет.",
       "The “TV as a picture” mode. The usual screensaver is not affected.", "uad", "cyt-sony2"),
    _t(_S, SAFE, "com.sony.dtv.recapp", "Reminders viewer",
       "Просмотр напоминаний и таймеров.", "Shows reminders and timers.", "uad"),
    _t(_S, CAUTION, "com.sony.dtv.sonytab", "Sony tab",
       "Вкладка Sony на главном экране Google TV.", "Sony's tab on the Google TV home screen.",
       "cyt-sony", "cyt-sony2"),
    _t(_S, CAUTION, "com.qterics.da.product", "Qterics device agent",
       "Агент удалённой поддержки.", "Remote-support device agent.", "cyt-sony", "cyt-sony2"),
    _t(_S, CAUTION, "com.sony.dtv.da.service", "Sony remote support",
       "Сеансы удалённой поддержки Sony.", "Sony's remote-support sessions.", "cyt-sony", "cyt-sony2"),
    _t(_S, CAUTION, "com.sony.dtv.usercontext", "User context",
       "Сбор контекста пользователя, работает при загрузке.", "User-context providers, run at boot.",
       "cyt-sony2"),
    _t(_S, CAUTION, "com.sony.dtv.seeds.iot", "BRAVIA Connect / smart speakers",
       "Управление ТВ с умных колонок и из приложения Sony (включение по сети).",
       "TV control from smart speakers and Sony's phone app (power-on over the network).", "uad", "cyt-sony2"),
    _t(_S, CAUTION, "com.sony.dtv.osat.music", "Sony Music player",
       "Музыкальный плеер для файлов.", "Music player for files.", "uad"),
    _t(_S, CAUTION, "com.sony.dtv.timers", "Sony timers",
       "Часы и таймеры Sony. На некоторых главных экранах перестанет работать кнопка таймера.",
       "Sony's clock and timers. On some home screens the timer button stops working.", "uad"),
    _t(_S, CAUTION, "com.sony.dtv.b2b.hotelmode", "Hotel mode",
       "Гостиничный режим, служба работает всегда.", "Hotel mode, an always-running service.", "cyt-sony"),
    _t(_S, CAUTION, "com.sony.dtv.b2b.noderuntime.normal", "Hotel apps runtime",
       "Node.js для гостиничных приложений.", "Node.js runtime for hotel apps.", "cyt-sony"),
    _t(_S, CAUTION, "com.sony.dtv.b2b.noderuntime.privilege", "Hotel apps runtime (privileged)",
       "Node.js для гостиничных приложений.", "Node.js runtime for hotel apps.", "cyt-sony"),
    _t(_S, CAUTION, "com.sony.dtv.gestureapp", "BRAVIA CAM gestures",
       "Жесты BRAVIA CAM. Без камеры не нужны.", "BRAVIA CAM gestures. Useless without the camera.",
       "cyt-sony", "cyt-sony2"),
    _t(_S, CAUTION, "com.sony.dtv.distancealert", "BRAVIA CAM distance alert",
       "Предупреждение «слишком близко» от BRAVIA CAM.", "BRAVIA CAM's “too close” alert.", "cyt-sony2"),
    _t(_S, CAUTION, "com.sony.dtv.sensingcamera.fwupdate", "BRAVIA CAM updater",
       "Обновления камеры BRAVIA CAM. Обновления самого ТВ — отдельно.",
       "BRAVIA CAM firmware updates. The TV's own updates are separate.", "cyt-sony2"),
    _t(_S, CAUTION, "com.uei.quicksetsdk.sony", "UEI QuickSet",
       "ИК-управление приставками и саундбарами. HDMI-CEC работает отдельно.",
       "IR control of set-top boxes and soundbars. HDMI-CEC is separate.", "cyt-sony2"),
    _t(_S, EXPERT, "com.sony.dtv.launcherxcustomizer", "Sony home config",
       "Настройки Sony для главного экрана Google TV — главный экран может измениться.",
       "Sony's config for the Google TV home — the home screen may change.", "cyt-sony"),
    _t(_S, EXPERT, "com.sony.dtv.ecodashboard", "Eco dashboard",
       "Эко-настройки. По UAD-ng без него ломаются некоторые пункты настроек.",
       "Eco settings. UAD-ng: some settings break without it.", "uad", "cyt-sony2"),
    _t(_S, EXPERT, "com.sony.dtv.hbbtvplayer", "HbbTV",
       "Красная кнопка (HbbTV) на эфирных каналах.", "The red button (HbbTV) on broadcast channels.",
       "cyt-sony"),

    # Philips (TP Vision)
    _t(_P, SAFE, "org.droidtv.candeebug", "Philips DAC analytics",
       "Отправка аналитики TP Vision.", "TP Vision's analytics uploader.", "cyt-philips", "cyt-philips2"),
    _t(_P, SAFE, "org.droidtv.gel", "Philips metrics",
       "Сбор метрик для аналитики.", "Metrics collector for the analytics.", "cyt-philips", "cyt-philips2"),
    _t(_P, SAFE, "org.droidtv.usagelogger", "Philips usage logger",
       "Статистика загрузок и нажатий пульта.", "Boot stats and remote keypress counts.", "cyt-philips"),
    _t(_P, SAFE, "org.droidtv.customautologservice", "Philips log collector",
       "Сбор журналов TP Vision.", "TP Vision's log collector.", "cyt-philips2"),
    _t(_P, SAFE, "org.droidtv.demome", "Philips demo",
       "Демо-режим для магазина.", "Shop demo mode.", "cyt-philips2"),
    _t(_P, SAFE, "org.droidtv.android.fitness", "Fitness Buddy",
       "Предустановленное фитнес-приложение.", "The preinstalled fitness app.", "cyt-philips"),
    _t(_P, SAFE, "com.tpv.nftgallery", "NFT gallery",
       "Предустановленная NFT-галерея.", "The preinstalled NFT gallery.", "cyt-philips2"),
    _t(_P, SAFE, "com.boosteroidtv.streaming", "Boosteroid",
       "Предустановленный облачный гейминг.", "Preinstalled cloud gaming.", "cyt-philips"),
    _t(_P, CAUTION, "org.droidtv.nettvrecommender", "Top Picks row",
       "Строка «Top Picks» на главном экране.", "The “Top Picks” home row.", "cyt-philips"),
    _t(_P, CAUTION, "org.droidtv.recommendation", "Top Picks backend",
       "Основа строки «Top Picks» — отключайте после неё.", "Backend of the “Top Picks” row — disable it after the row.",
       "cyt-philips"),
    _t(_P, CAUTION, "org.droidtv.nettv.market", "Smart TV Collection",
       "Витрина приложений Philips.", "Philips' app storefront.", "cyt-philips"),
    _t(_P, CAUTION, "org.droidtv.nettvapps", "Gallery preload installer",
       "Доустанавливает веб-приложения витрины.", "Installs the storefront's preloaded web apps.", "cyt-philips"),
    _t(_P, CAUTION, "org.droidtv.tv.frameworklogger", "Framework logger",
       "Передаёт причины перезагрузок и записи об обновлениях в журнал Philips.",
       "Hands reboot reasons and firmware records to the Philips logger.", "cyt-philips"),
    _t(_P, CAUTION, "org.droidtv.amazonalexa", "Alexa bridge",
       "Управление ТВ через Alexa.", "TV control through Alexa.", "cyt-philips2"),
    _t(_P, CAUTION, "io.mimi.tvapp", "Mimi sound",
       "Персонализация звука Mimi.", "Mimi sound personalisation.", "cyt-philips"),
    _t(_P, CAUTION, "io.mimi.sdk.service", "Mimi service",
       "Служба Mimi.", "Mimi's service.", "cyt-philips", "cyt-philips2"),
    _t(_P, CAUTION, "com.phorus.playfi.softap", "Play-Fi helper",
       "Точка доступа для Play-Fi. Без неё не получится настроить колонки Play-Fi.",
       "Play-Fi soft access point. Play-Fi speaker setup goes away.", "cyt-philips"),

    # SHARP
    _t(_SH, SAFE, "jp.co.sharp.av.android.storedemoapplication", "SHARP store demo",
       "Демо для магазина.", "Shop demo.", "cyt"),
    _t(_SH, SAFE, "umc.com.emanual", "E-manual",
       "Электронное руководство.", "The e-manual.", "cyt-sharp"),
    _t(_SH, SAFE, "com.sharplabs.dmt.aas.analyticsservice", "SHARP analytics",
       "Аналитика SHARP.", "SHARP analytics.", "cyt"),
    _t(_SH, SAFE, "jp.co.sharp.av.android.analyticsservice", "SHARP analytics (JP)",
       "Аналитика SHARP.", "SHARP analytics.", "cyt"),
    _t(_SH, CAUTION, "com.mediatek.android.leanbacklauncher.partnercustomizer", "SHARP partner rows",
       "Партнёрские строки SHARP на главном экране.", "SHARP partner rows for the home screen.", "cyt-sharp"),

    # NVIDIA SHIELD
    _t(_N, SAFE, "com.nvidia.stats", "NVIDIA stats",
       "Анонимная статистика использования.", "Anonymous usage statistics.", "cyt-shield"),
    _t(_N, SAFE, "com.nvidia.feedback", "NVIDIA feedback",
       "Отчёты о сбоях и форма отзыва.", "Crash reports and the feedback form.", "cyt-shield"),
    _t(_N, SAFE, "com.nvidia.shield.registration", "Product registration",
       "Регистрация устройства.", "Product registration.", "cyt-shield"),
    _t(_N, SAFE, "com.nvidia.shield.welcome", "SHIELD welcome",
       "Промо при первом запуске.", "First-run promo.", "cyt-shield"),
    _t(_N, SAFE, "com.nvidia.factorybundling", "Bundle offers",
       "Предложения аксессуаров и бонусов.", "Accessory bundle offers.", "cyt-shield"),
    _t(_N, CAUTION, "com.nvidia.diagtools", "NVIDIA diag tools",
       "Сборщик журналов — включите обратно, если попросит поддержка NVIDIA.",
       "Log collector — turn it back on if NVIDIA support asks for logs.", "cyt-shield"),
    _t(_N, CAUTION, "com.nvidia.tegrazone3", "NVIDIA Games",
       "Приложение и строка «NVIDIA Games». GeForce NOW — отдельное приложение.",
       "The “NVIDIA Games” app and row. GeForce NOW is a separate app.", "cyt-shield"),
    _t(_N, CAUTION, "com.nvidia.shield.beta", "SHIELD beta",
       "Программа бета-тестирования.", "The beta programme.", "cyt-shield"),
    _t(_N, CAUTION, "com.nvidia.shieldbeta", "SHIELD beta (old)",
       "Программа бета-тестирования.", "The beta programme.", "cyt-shield"),
    _t(_N, EXPERT, "com.nvidia.ota", "SHIELD updates",
       "Обновления прошивки SHIELD. Пока отключено — обновлений не будет.",
       "SHIELD firmware updates. No updates while it's off.", "cyt-shield"),

    # Amazon Fire TV (Fire OS)
    _t(_F_, SAFE, "com.amazon.sneakpeek", "Sneak Peek",
       "Спонсорские превью на главном экране.", "Sponsored “Sneak Peek” previews.", "cyt-fire"),
    _t(_F_, SAFE, "com.amazon.kso.blackbird", "Launcher ad sync",
       "Синхронизация и торги рекламы для главного экрана.", "Launcher ad sync and bidding.", "cyt-fire"),
    _t(_F_, SAFE, "com.amazon.hybridadidservice", "Advertising ID",
       "Служба рекламного идентификатора.", "Advertising ID service.", "cyt-fire"),
    _t(_F_, SAFE, "com.amazon.tv.acr", "Fire TV ACR",
       "Распознавание того, что на экране.", "Automatic content recognition.", "cyt-fire"),
    _t(_F_, SAFE, "com.amazon.ftvspatial", "Presence sensing",
       "Определение присутствия и положения в комнате.", "Presence and indoor-location sensing.", "cyt-fire"),
    _t(_F_, SAFE, "com.amazon.tv.easyupgrade", "Upgrade promos",
       "Реклама «обновите свой Fire TV».", "“Upgrade your Fire TV” promos.", "cyt-fire"),
    _t(_F_, SAFE, "com.amazon.tv.releasenotes", "Release notes",
       "Экран «что нового».", "The “what's new” screen.", "cyt-fire"),
    _t(_F_, SAFE, "com.amazon.tmm.tutorial", "Remote tutorial",
       "Обучение работе с пультом.", "Remote tutorial.", "cyt-fire"),
    _t(_F_, SAFE, "com.amazon.storm.lightning.tutorial", "Remote app tutorial",
       "Обучение приложению-пульту.", "Remote app tutorial.", "cyt-fire"),
    _t(_F_, SAFE, "com.amazon.dp.logger", "DP logger",
       "Журналирование для Amazon.", "Logging for Amazon.", "cyt-fire"),
    _t(_F_, SAFE, "com.amazon.wirelessmetrics.service", "Wireless metrics",
       "Метрики Wi-Fi для Amazon.", "Wi-Fi metrics for Amazon.", "cyt-fire"),
    _t(_F_, SAFE, "com.amazon.perfcollection", "Performance collection",
       "Сбор данных о производительности.", "Performance data collection.", "cyt-fire"),
    _t(_F_, SAFE, "com.amazon.ceviche", "Data pipelines",
       "Конвейеры сбора данных.", "Data collection pipelines.", "cyt-fire"),
    _t(_F_, SAFE, "com.amazon.device.telemetry.emitter", "Telemetry emitter",
       "Телеметрия Fire OS 8.", "Fire OS 8 telemetry.", "cyt-fire"),
    _t(_F_, CAUTION, "com.amazon.wifilocker", "Wi-Fi locker",
       "Сохраняет пароли Wi-Fi в аккаунте Amazon. Новые устройства Amazon не получат их сами.",
       "Saves Wi-Fi passwords to the Amazon account. New Amazon devices won't get them automatically.",
       "cyt-fire"),
    _t(_F_, CAUTION, "com.amazon.client.metrics.api", "Client metrics",
       "Метрики приложений Amazon.", "Amazon apps' metrics.", "cyt-fire"),
    _t(_F_, CAUTION, "com.amazon.tv.developer.dataservice", "Personalization data",
       "Данные персонализации для сторонних приложений.", "Personalization data for third-party apps.",
       "cyt-fire"),
    _t(_F_, CAUTION, "com.amazon.media.recommendations", "Recommendations",
       "Рекомендации на главном экране.", "Home screen recommendations.", "cyt-fire"),
    _t(_F_, CAUTION, "com.amazon.shoptv.client", "Amazon Shopping",
       "Покупки на Amazon с ТВ.", "Amazon Shopping on the TV.", "cyt-fire"),
    _t(_F_, CAUTION, "com.amazon.gamehub", "Luna / Game Hub",
       "Игровой хаб Amazon Luna.", "Amazon Luna game hub.", "cyt-fire"),
    _t(_F_, CAUTION, "com.amazon.hedwig", "Fire TV Channels",
       "Каналы Fire TV.", "Fire TV Channels.", "cyt-fire"),
    _t(_F_, CAUTION, "com.amazon.systemnotices", "System notices",
       "Системные объявления Amazon.", "Amazon's system notices.", "cyt-fire"),
    _t(_F_, CAUTION, "com.amazon.uxnotification", "UX notifications",
       "Всплывающие подсказки интерфейса.", "UX notification pop-ups.", "cyt-fire"),
]


def _many(vendor: str, risk: str, ru: str, en: str, *apps: tuple[str, str]) -> list[Tweak]:
    """Several apps that do the same thing, all from CleanYourTV's lists."""
    return [_t(vendor, risk, pkg, name, ru, en, "cyt") for pkg, name in apps]


_H, _SK, _CH, _HA, _V, _XG = "hisense", "skyworth", "changhong", "haier", "vestel", "xgimi"
_DEMO = ("Демо для магазина.", "Shop demo.")
_FACTORY = ("Заводской тест. Дома не нужен.", "A factory test. Not needed at home.")
_REPORT = ("Собирает и отправляет статистику.", "Collects and sends usage data.")
_ACR = ("Распознаёт, что идёт на экране, для рекламы.", "Recognises what is on screen, for ads.")
_ADS = ("Показывает рекламу.", "Shows ads.")
_ROWS = ("Рекомендации и промо на главном экране.", "Recommendations and promos on the home screen.")
_MANUAL = ("Электронное руководство.", "The e-manual.")
_BOOST = ("«Ускоритель» памяти. Android справляется сам.", "A memory “booster”. Android manages by itself.")
_APP = ("Отключайте, если не пользуетесь.", "Disable it if you don't use it.")
_USB = ("Файлы с USB этим приложением не откроются.", "It no longer opens files from USB.")
_MIRROR = ("Показ экрана телефона или ноутбука. Chromecast останется.",
           "Screen mirroring from a phone or laptop. Chromecast stays.")
_AIRPLAY = ("AirPlay: показ с iPhone, iPad и Mac.", "AirPlay: casting from iPhone, iPad and Mac.")
_VOICE = ("Голосовой помощник производителя.", "The maker's voice assistant.")
_HOTEL = ("Для гостиниц и витрин.", "For hotels and shop displays.")
_SAVER = ("Заставка. ТВ перейдёт на другую.", "A screensaver. The TV uses another one.")
_HBB = ("Интерактивное ТВ (красная кнопка) на эфирных каналах.", "Interactive TV (the red button) on broadcast channels.")
_FAST = ("Бесплатные каналы с рекламой.", "Free channels with ads.")
_KARAOKE = ("Караоке.", "Karaoke.")
_WEATHER = ("Погода на главном экране и в заставке.", "Weather on the home screen and screensaver.")
_INSTALLER = ("Ставит приложения без вопроса.", "Installs apps without asking.")
_PUSH = ("Сообщения и промо от производителя.", "Messages and promos from the maker.")
_SETUP = ("Помощник первой настройки. После неё не нужен.", "A first-setup helper. Not needed afterwards.")
_HOMEIOT = ("Умный дом с ТВ.", "Smart home control on the TV.")
_ALEXA = ("Часть Alexa на ТВ.", "A part of Alexa on the TV.")
_ROOMS = ("Музыка в нескольких комнатах.", "Multi-room music.")

TWEAKS += [
    # any maker
    *_many(_A, SAFE, *_REPORT, ("com.softwinner.awlogsettings", "Allwinner logs")),
    *_many(_A, SAFE, *_ADS, ("com.cvte.wonder.cloud.service", "UniAdService"), ("com.apps.mk.wd", "MK ads"),
           ("com.zeasn.services.general", "Zeasn services"), ("com.cvte.tv.pictorial", "CVTE Pictorial")),
    *_many(_A, SAFE, *_ROWS, ("com.google.android.leanbacklauncher.partnercustomizer", "Partner rows"),
           ("com.realtek.leanbacklauncher.partnercustomizer", "Partner rows (Realtek)"),
           ("com.nes.leanbacklauncher.partnercustomizer", "Partner rows (Nokia)"), ("com.apps.channels", "S-Channel")),
    *_many(_A, SAFE, *_DEMO, ("com.apps.esticker", "Demo stickers"), ("com.apps.eshow", "E-Show")),
    *_many(_A, SAFE, *_FACTORY, ("com.at.factory.factorymanager", "Factory manager"),
           ("com.at.factory.androidtvaidlservice", "Factory service"), ("com.oem.qa", "Box factory test"),
           ("com.utsmta.app", "UTS factory test"), ("com.nes.dvb.playtest", "DVB play test"),
           ("com.mediatek.testpq", "MediaTek picture test"), ("com.cvte.tv.at", "CVTE auto-test"),
           ("com.htc.hyk_test", "Factory test"), ("com.softwinner.agingdragonbox", "Burn-in test"),
           ("com.sdt.producttest", "Product test")),
    *_many(_A, SAFE, *_MANUAL, ("com.Smartdevice.emanual", "On-screen manual"), ("com.electronic.manual", "Electronic manual")),
    *_many(_A, SAFE, *_BOOST, ("com.apps.clear", "TV Booster"), ("com.cvte.tv.steward", "TV Steward")),
    *_many(_A, SAFE, *_SETUP, ("com.mstar.android.tv.disclaimercustomization", "First-run disclaimer"),
           ("com.google.android.tvtutorials", "Android TV tutorials"),
           ("com.android.onetimeinitializer", "One-time initializer (AOSP)")),
    *_many(_A, SAFE, "Для телефонов: на ТВ этого нет.", "Made for phones: a TV has no use for it.",
           ("com.android.wallpaperbackup", "Wallpaper backup"), ("com.android.wallpaper.livepicker", "Live wallpapers"),
           ("com.android.health.connect.backuprestore", "Health Connect backup"),
           ("com.android.healthconnect.controller", "Health Connect"), ("com.android.smspush", "SMS push"),
           ("com.android.soundpicker", "Ringtone picker"), ("com.android.bips", "Default print service"),
           ("com.android.printservice.recommendation", "Print recommendations"),
           ("com.google.android.syncadapters.contacts", "Contacts sync"), ("com.android.egg", "Android easter egg")),
    *_many(_A, SAFE, "Сервис закрыт, приложение не работает.", "The service is closed; the app no longer works.",
           ("com.google.android.music", "Google Play Music")),
    *_many(_A, SAFE, "Инструмент разработчиков.", "A developers' tool.",
           ("com.android.dynsystem", "Dynamic System Updates"), ("org.chromium.webview_shell", "WebView shell"),
           ("com.opera.sdk.example", "Opera TV sample")),
    *_many(_A, CAUTION, *_APP, ("com.disney.disneyplus", "Disney+"), ("com.wbd.stream", "Max"),
           ("com.hbo.hbonow", "Max (HBO)"), ("com.apple.atve.androidtv.appletv", "Apple TV"),
           ("com.spotify.tv.android", "Spotify"), ("tv.wuaki.apptv", "Rakuten TV"), ("tv.pluto.android", "Pluto TV"),
           ("com.tubitv", "Tubi"), ("com.tubitv.ott", "Tubi (OTT)"), ("com.iqiyi.i18n.tv", "iQIYI"),
           ("com.nousguide.android.rbtv", "Red Bull TV"), ("com.ted.android.tv", "TED"),
           ("com.google.android.youtube.tvkids", "YouTube Kids"),
           ("com.google.android.youtube.tvunplugged", "YouTube TV"), ("tv.twitch.android.app", "Twitch"),
           ("com.cbs.ott", "Paramount+"), ("com.cbs.ca", "Paramount+ (CA)"),
           ("com.crunchyroll.crunchyroid", "Crunchyroll"), ("au.com.stan.and", "Stan"), ("com.sonyliv", "Sony LIV"),
           ("in.startv.hotstar", "Hotstar"), ("tv.airtel.xstream.tvapp", "Airtel Xstream"),
           ("com.jio.media.stb.ondemand", "JioCinema"), ("com.google.android.apps.tachyon", "Google Meet"),
           ("com.apps.networkspeed", "Speed test"), ("com.htc.storeos", "HTC app store")),
    *_many(_A, CAUTION, *_USB, ("com.android.gallery3d", "Gallery (AOSP)"), ("com.android.music", "Music (AOSP)"),
           ("com.rtk.mediabrowser", "Realtek media browser"), ("com.apps.usbmediaplayer", "USB media player")),
    *_many(_A, CAUTION, *_MIRROR, ("com.softwinner.miracastReceiver", "Miracast (Allwinner)"),
           ("screnmirroring.com", "Screen mirroring"), ("com.creative.fastscreen.tv", "FastCast"),
           ("com.apps.scast", "SCast")),
    *_many(_A, CAUTION, *_AIRPLAY, ("com.mediatek.AirplayAPK", "AirPlay (MediaTek)"),
           ("com.mediatek.airplaydaemon", "AirPlay service (MediaTek)")),
    *_many(_A, CAUTION, *_HBB, ("com.vewd.core.service", "Vewd"), ("com.vewd.core.integration.dia", "Vewd integration"),
           ("com.seraphic.hbbtv.app", "HbbTV (Seraphic)"), ("tv.mopa.ginga", "Ginga"), ("org.obs.mhegservice", "MHEG")),
    *_many(_A, CAUTION, *_FAST, ("com.cltv.fast", "FAST channels"), ("com.zeasn.whalelive", "WhaleLive")),
    *_many(_A, CAUTION, *_KARAOKE, ("com.realtek.kara", "Karaoke (Realtek)"),
           ("com.realtek.karaoke.userguide", "Karaoke guide")),
    *_many(_A, CAUTION, "Простая заставка. Оставьте, если отключаете другую.",
           "A basic screensaver. Keep it if you disable the other one.",
           ("com.android.dreams.basic", "Colors screensaver"), ("com.android.dreams.phototable", "Photo table")),
    *_many(_A, CAUTION, "Камера. Без камеры не нужна.", "Camera. Useless without one.",
           ("com.android.camera2", "Camera"), ("com.android.cameraextensions", "Camera extensions")),
    *_many(_A, CAUTION, *_WEATHER, ("com.cvte.tv.weather", "CVTE Weather")),
    _t(_A, CAUTION, "com.apps.wifihotspot", "Wi-Fi hotspot", "Раздача Wi-Fi с ТВ.", "The TV as a Wi-Fi hotspot.", "cyt"),
    _t(_A, CAUTION, "com.android.hotspot2.osulogin", "Hotspot sign-in", "Вход в точки доступа Passpoint.",
       "Sign-in to Passpoint hotspots.", "cyt"),
    _t(_A, CAUTION, "com.android.htmlviewer", "HTML viewer", "Показ HTML-файлов, например лицензий.",
       "Shows HTML files such as licences.", "cyt"),
    _t(_A, CAUTION, "com.android.settings.intelligence", "Settings suggestions", "Подсказки и поиск в Настройках.",
       "Suggestions and search in Settings.", "cyt"),
    _t(_A, CAUTION, "com.android.managedprovisioning", "Work profiles", "Рабочие профили компаний.",
       "Company work profiles.", "cyt"),
    _t(_A, CAUTION, "com.google.android.tv.assistant", "Assistant light", "Индикатор Google Ассистента.",
       "Google Assistant's indicator light.", "cyt"),
    _t(_A, CAUTION, "com.oemservice", "Operator service", "Удалённое обслуживание для операторов.",
       "Remote service for operators.", "cyt"),
    *_many(_A, CAUTION, "Диагностика MediaTek.", "MediaTek diagnostics.",
           ("com.mediatek.dmagent", "MediaTek DM agent"), ("com.mediatek.agent", "MediaTek agent")),
    *_many(_A, CAUTION, "Режим переговорной.", "Meeting-room mode.",
           ("com.mk.tv.meeting.service", "Meeting service"), ("com.meetingroom", "Meeting room")),

    # Xiaomi
    *_many(_X, SAFE, *_REPORT, ("com.xiaomi.tvqs", "Xiaomi quality reports"),
           ("com.xiaomi.tvqs.overseas.y24", "Xiaomi quality reports (2024)")),
    *_many(_X, SAFE, *_ROWS, ("com.xiaomi.floatingframe", "Floating promos"), ("co.sensara.tv.mitv", "Sensara guide")),
    *_many(_X, CAUTION, *_APP, ("com.mitv.toolhouse", "Mi toolbox"), ("com.xiaomi.mitv.calendar", "Mi Calendar"),
           ("com.xiaomi.screenrecorder", "Mi screen recorder"), ("com.xiaomi.mitv.health", "Mi Health"),
           ("com.xiaomi.mitv.healthdiagnosis", "Mi TV self-check")),
    *_many(_X, CAUTION, *_HOMEIOT, ("com.xiaomi.smarthome.tv", "Mi Home"), ("com.xiaomi.mitv.smartpanel", "Mi smart panel")),
    *_many(_X, CAUTION, *_SAVER, ("com.xiaomi.tv.gallery", "Mi Pictorial"), ("com.mitv.screensaver", "Mi screensaver (old)")),
    *_many(_X, CAUTION, *_WEATHER, ("com.xiaomi.tweather", "Mi Weather")),
    *_many(_X, CAUTION, *_KARAOKE, ("com.xiaomi.mitv.karaoke.service", "Mi karaoke")),
    _t(_X, CAUTION, "com.mitv.tvlock", "Mi TV lock", "Замок и родительский пароль.", "TV lock and parental password.", "cyt"),

    # TCL
    *_many(_TC, SAFE, *_ACR, ("com.tcl.recognize.service", "TCL recognition")),
    *_many(_TC, SAFE, *_REPORT, ("com.tcl.profilemanager", "TCL audience profile")),
    *_many(_TC, SAFE, *_ROWS, ("com.tcl.atomic.servicecenter", "TCL cards"), ("com.tcl.wholenetsearch", "TCL search promos"),
           ("com.tcl.playskill", "TCL tips")),
    *_many(_TC, SAFE, *_INSTALLER, ("com.tcl.smartlink.core", "TCL SmartLink")),
    _t(_TC, SAFE, "com.tcl.keyhelp", "TCL key help", "Подсказки к кнопкам пульта.", "Hints for the remote's keys.", "cyt"),
    *_many(_TC, CAUTION, *_VOICE, ("com.tcl.assistant", "TCL assistant"), ("com.tcl.eva", "TCL Eva")),
    *_many(_TC, CAUTION, *_USB, ("com.tcl.audioplayer", "TCL audio player"), ("com.tcl.imageplayer", "TCL photo viewer"),
           ("com.tcl.videoplayer", "TCL video player")),
    *_many(_TC, CAUTION, *_MIRROR, ("com.tcl.miracast", "TCL Miracast"), ("com.tcl.magiconnectfree", "TCL MagiConnect")),
    *_many(_TC, CAUTION, *_AIRPLAY, ("com.tcl.airplay2", "TCL AirPlay")),
    *_many(_TC, CAUTION, *_FAST, ("com.tcl.tv.plus", "TCL TV+")),
    *_many(_TC, CAUTION, *_KARAOKE, ("com.tcl.ffkaraoke", "TCL karaoke")),
    *_many(_TC, CAUTION, *_SAVER, ("com.tcl.appreciate.art", "TCL Art")),
    *_many(_TC, CAUTION, *_WEATHER, ("com.tcl.common.weather", "TCL Weather")),
    *_many(_TC, CAUTION, *_PUSH, ("com.tcl.c2dm.client", "TCL push")),
    *_many(_TC, CAUTION, *_APP, ("com.tcl.ffeducation", "TCL Kids"), ("com.tcl.weixin", "TV WeChat"),
           ("com.tcl.copydatatotv", "TCL data transfer")),
    _t(_TC, CAUTION, "com.tcl.t_solo", "TCL T-Solo", "Звук только в Bluetooth-наушники.", "Sound to Bluetooth headphones only.", "cyt"),
    _t(_TC, CAUTION, "com.tcl.UpdatePeripheral", "TCL soundbar updates", "Обновления саундбара TCL.", "TCL soundbar updates.", "cyt"),
    _t(_TC, CAUTION, "com.tcl.hearaid", "TCL hearing aid", "Настройка звука для слабослышащих.", "Sound tuning for the hard of hearing.", "cyt"),
    _t(_TC, CAUTION, "com.tcl.gamebar", "TCL Game Bar", "Игровая панель поверх картинки.", "The game overlay.", "cyt"),
    _t(_TC, CAUTION, "com.tcl.micmanager", "TCL microphone", "Микрофон пульта для служб TCL.", "The remote's microphone for TCL services.", "cyt"),

    # Sony
    *_many(_S, SAFE, *_REPORT, ("com.sony.dtv.sonyloglevelsettingsys", "Sony logs"),
           ("com.sony.dtv.sonyloglevelsettingvnd", "Sony logs (vendor)")),
    *_many(_S, SAFE, *_ROWS, ("com.sony.dtv.discovery", "Sony Discover"), ("com.sony.dtv.bivlinfo", "Sony content list"),
           ("com.sony.dtv.tvlaunchercustomizer", "Sony home rows"), ("com.sony.dtv.sonyselect.overlay", "Sony Select row"),
           ("com.sony.dtv.recommendationservice", "Sony recommendations"),
           ("com.sony.dtv.networkrecommendation", "Sony network picks"),
           ("com.sony.dtv.watchtvrecommendation", "Sony TV picks"), ("com.sony.dtv.sonyshelf", "Sony Shelf"),
           ("com.sony.dtv.woprecommendation", "What's on"), ("com.sony.dtv.irbrecommendation", "Sony IRB picks"),
           ("com.sony.dtv.bravialifehack", "BRAVIA tips")),
    *_many(_S, SAFE, *_DEMO, ("com.sony.dtv.shopsettings", "Sony shop settings")),
    *_many(_S, SAFE, *_SETUP, ("com.sony.dtv.touchpad.tutorial", "Touchpad tutorial"),
           ("com.sony.dtv.QuickSetupCustomizer", "Quick setup partner")),
    *_many(_S, CAUTION, *_HOTEL, ("com.sony.dtv.b2b.prosettings", "Pro mode"),
           ("com.sony.dtv.b2b.importexport", "Pro settings copy"), ("com.sony.dtv.b2b.frameworkextension", "Pro framework"),
           ("com.sony.dtv.b2b.webappruntimedrm", "Pro web apps"), ("com.sony.dtv.b2b.adminpassword", "Pro password"),
           ("com.sony.dtv.b2b.deviceadminsettings", "Pro admin")),
    *_many(_S, CAUTION, "Управление ТВ из систем умного дома.", "TV control from home automation systems.",
           ("com.sony.dtv.b2b.vendorprotocol", "Control4 discovery"), ("com.sony.dtv.b2b.rs232csupport", "RS-232C control"),
           ("com.sony.dtv.seeds.iot.remotestart", "Remote start")),
    *_many(_S, CAUTION, "Показ на ТВ по DLNA, в том числе из FlingPort.", "DLNA casting to the TV, FlingPort's too.",
           ("com.sonyericsson.dlna", "Sony DLNA"), ("com.sony.huey.dlna.module", "Sony DLNA renderer"),
           ("com.sony.huey.dlna.renderersettings", "Sony DLNA settings")),
    *_many(_S, CAUTION, *_USB, ("com.sony.dtv.smartmediaapp", "Sony Media Player"), ("com.sony.dtv.osat.album", "Sony Album"),
           ("com.sony.dtv.osat.video", "Sony Video")),
    *_many(_S, CAUTION, *_APP, ("com.sonypicturescore", "Sony Pictures Core")),
    _t(_S, CAUTION, "com.sony.dtv.networkapp.wifidirect", "Wi-Fi Direct", "Прямое подключение по Wi-Fi.", "Direct Wi-Fi connections.", "cyt"),
    _t(_S, CAUTION, "com.sony.dtv.sensingcamera.settings", "BRAVIA CAM settings", "Настройки BRAVIA CAM. Без камеры не нужны.",
       "BRAVIA CAM settings. Useless without the camera.", "cyt"),
    _t(_S, CAUTION, "com.sony.dtv.voicesearch", "Sony voice search", "Кнопка микрофона на пульте перестанет работать.",
       "The remote's mic button stops working.", "cyt"),

    # Philips
    *_many(_P, SAFE, *_DEMO, ("org.droidtv.sticker", "Philips e-sticker")),
    *_many(_P, SAFE, *_APP, ("org.droidtv.twittershare", "Twitter share")),
    *_many(_P, CAUTION, *_APP, ("org.droidtv.nettvapp4546", "MEGOGO"), ("org.droidtv.nettvapp5512", "Fishing TV"),
           ("org.droidtv.nettvapp5326", "Toon Goggles"), ("org.droidtv.nettvapp1814", "ARTE"),
           ("org.droidtv.nettvapp1984", "Dailymotion"), ("org.droidtv.nettvapp4932", "Free Games"),
           ("org.droidtv.nettvapp20004410", "Couchplay Games")),
    *_many(_P, CAUTION, "Приложение спутникового оператора. Оставьте, если есть подписка.",
           "A satellite operator's app. Keep it if you subscribe.",
           ("org.droidtv.astrahdplus", "HD+"), ("org.droidtv.m7opapp", "M7")),
    *_many(_P, CAUTION, "Управление ТВ из систем умного дома.", "TV control from home automation systems.",
           ("org.droidtv.control4app", "Control4"), ("org.droidtv.control4adapterservice", "Control4 adapter"),
           ("org.droidtv.control4sddp", "Control4 search"), ("org.droidtv.control4UcService", "Control4 service")),
    _t(_P, CAUTION, "org.droidtv.ipcontrol", "Philips IP control", "Управление звуком и Ambilight по сети.",
       "Sound and Ambilight control over the network.", "cyt"),
    _t(_P, CAUTION, "org.droidtv.nettvregistration", "Philips registration", "Вход в учётную запись Philips.",
       "Philips account sign-in.", "cyt"),
    _t(_P, CAUTION, "com.phorus.playfi.tv", "Play-Fi", "Звук на колонки Play-Fi.", "Sound to Play-Fi speakers.", "cyt"),

    # Amazon Fire TV
    *_many(_F_, SAFE, *_REPORT, ("com.amazon.perfc", "Performance telemetry"), ("com.amazon.neo.minerva", "Minerva metrics"),
           ("com.amazon.neo.minerva.logcat", "Minerva logs"), ("com.amazon.tv.fw.metrics", "Fire TV metrics"),
           ("com.amazon.livedeviceservice", "Live device reports")),
    *_many(_F_, SAFE, *_DEMO, ("com.amazon.tv.democontent.provider", "Fire TV demo")),
    *_many(_F_, SAFE, "Предложения тестовых программ.", "Preview programme offers.", ("com.amazon.tv.earlyaccess", "Early access")),
    *_many(_F_, CAUTION, *_APP, ("com.amazon.bueller.music", "Amazon Music"), ("com.amazon.bueller.photos", "Amazon Photos"),
           ("com.amazon.minitv.android.app", "Amazon miniTV"), ("com.amazon.tahoe", "Amazon Kids"),
           ("com.amazon.cloud9", "Silk browser"), ("com.amazon.tv.website_launcher", "Website shortcuts (Silk)"),
           ("com.amazon.shoptv.firetv.client", "Amazon Shopping (new)"), ("com.amazon.tv.localgallery", "Fire TV Gallery"),
           ("com.amazon.spiderpork", "Amazon Luna")),
    *_many(_F_, CAUTION, *_ALEXA, ("com.amazon.alexamediaplayer.runtime.ftv", "Alexa media player"),
           ("com.amazon.alexa.externalmediaplayer.fireos", "Alexa music"), ("com.amazon.tv.alexaalerts", "Alexa timers"),
           ("com.amazon.tv.alexanotifications", "Alexa notifications"), ("com.amazon.aca", "Alexa hints"),
           ("com.amazon.rtcsessioncontroller", "Alexa calls"), ("com.amazon.ods.kindleconnect", "Show on Fire TV")),
    *_many(_F_, CAUTION, *_ROOMS, ("com.amazon.audiohome", "Alexa Home Theater"), ("com.amazon.wha.mediabrowserservice", "Music groups"),
           ("com.amazon.whad", "Whole-home audio"), ("com.amazon.whasettings", "Whole-home audio settings")),
    *_many(_F_, CAUTION, *_HOMEIOT, ("com.amazon.tv.mattercohost", "Matter"), ("com.amazon.smarthomemapviewapp", "Smart home map")),
    *_many(_F_, CAUTION, "Быстрая настройка новых устройств Amazon.", "Quick setup of new Amazon devices.",
           ("com.amazon.tv.ffsprovisioneeclient", "Simple setup"), ("com.amazon.whisperjoin.middleware.np", "Simple setup (devices)"),
           ("com.amazon.whisperjoin.middleware.v2.np", "Simple setup (devices 2)")),
    *_many(_F_, CAUTION, "Вкладка «Эфир» и программа передач.", "The Live tab and guide.",
           ("com.amazon.tv.livetv", "Live TV"), ("com.amazon.franktvinput", "Live TV source")),
    *_many(_F_, CAUTION, *_MIRROR, ("com.amazon.cast.sink", "Fire TV Miracast")),

    # Hisense (Google TV sets, Toshiba and Vidda of the same make)
    *_many(_H, SAFE, *_ADS, ("com.hisense.service.ad", "Hisense ads"), ("com.hisense.business.ad", "Hisense ad SDK"),
           ("com.jamdeo.screensaver", "Ad screensaver")),
    *_many(_H, SAFE, *_ACR, ("com.hisense.evservice", "Hisense ACR"), ("com.vt.tv.evservice", "VIDAA ACR")),
    *_many(_H, SAFE, *_REPORT, ("com.hisense.hitv.das", "Hisense reports"), ("com.hisense.logupload", "Hisense log upload"),
           ("com.hisense.platformreport", "Hisense usage reports")),
    *_many(_H, SAFE, *_DEMO, ("com.hisense.demonstrate", "Hisense demo"), ("com.hisense.storemode", "Hisense store mode"),
           ("com.vt.storemode", "VIDAA store mode")),
    *_many(_H, SAFE, *_FACTORY, ("com.hisense.autotest", "Hisense auto-test")),
    *_many(_H, SAFE, *_MANUAL, ("com.hisense.electronictutorial", "Hisense e-manual")),
    *_many(_H, SAFE, *_ROWS, ("com.vidaa.oemtabcontentprovider", "VIDAA rows")),
    *_many(_H, SAFE, *_PUSH, ("com.hisense.service.message", "Hisense messages")),
    *_many(_H, SAFE, *_BOOST, ("com.vt.tv.protector", "Device Assistant")),
    *_many(_H, CAUTION, *_SETUP, ("com.jamdeo.tv.fte", "Hisense first setup"), ("com.hisense.fte", "Hisense setup hooks"),
           ("com.vt.fte", "VIDAA setup hooks")),
    *_many(_H, CAUTION, *_HOTEL, ("com.hisense.hotelmenu", "Hisense hotel mode")),
    *_many(_H, CAUTION, *_FAST, ("net.vidaatv.hisense.android.tv", "Hisense Channels")),
    *_many(_H, CAUTION, *_WEATHER, ("com.hisense.tv.weather", "Hisense Weather")),
    *_many(_H, CAUTION, *_SAVER, ("com.vt.hishow", "Family Moment")),
    *_many(_H, CAUTION, *_VOICE, ("com.vt.alexa", "VIDAA Alexa")),
    *_many(_H, CAUTION, *_APP, ("com.jamdeo.calendar", "Hisense Calendar"), ("com.hisense.odinbrowser", "Hisense browser"),
           ("com.hisense.ar.baike", "AR encyclopedia"), ("com.hisense.tv.videoconference", "Video conference"),
           ("com.hisense.tv.videochat.social", "Video chat"), ("com.hisense.tv.fitmirror", "Fitness mirror"),
           ("com.hisense.tv.foodmanage", "Recipes"), ("com.vision.aibook", "AI picture book")),

    # Skyworth / Coocaa
    *_many(_SK, SAFE, *_ADS, ("com.tianci.ad", "Coocaa ads")),
    *_many(_SK, SAFE, *_ACR, ("com.smartdevice.acr.recommendation", "Skyworth ACR")),
    *_many(_SK, SAFE, *_REPORT, ("com.smartdevice.recordactivation", "Skyworth activation"), ("com.coocaa.sysreport", "Coocaa reports")),
    *_many(_SK, SAFE, *_ROWS, ("com.smartdevice.leanbacklauncher.customizer", "Skyworth rows"),
           ("com.smartdevice.recommendation", "Coocaa recommendations"), ("com.sdt.customization", "Skyworth channels")),
    *_many(_SK, SAFE, *_DEMO, ("com.coocaa.demonow.lightining", "Demo Now"), ("com.smartdevice.common.demonow", "Demo Now (common)"),
           ("com.smartdevice.epopplayer", "ePop player")),
    *_many(_SK, SAFE, *_INSTALLER, ("com.smartdevice.aftersale", "Skyworth after-sale"), ("com.tianci.autoinstaller", "Coocaa installer")),
    *_many(_SK, SAFE, *_PUSH, ("com.tianci.push", "Coocaa push")),
    *_many(_SK, SAFE, *_SETUP, ("com.coocaa.guide", "Coocaa guide")),
    *_many(_SK, SAFE, *_BOOST, ("com.smartdevice.dailymanage", "TV Guard")),
    *_many(_SK, CAUTION, *_APP, ("com.smartdevice.myapp", "Skyworth apps"), ("com.coocaa.app_browser", "Coocaa browser"),
           ("com.tianci.appstore", "Coocaa store")),
    *_many(_SK, CAUTION, *_PUSH, ("com.coocaa.messageprovider", "Coocaa messages")),
    *_many(_SK, CAUTION, *_MIRROR, ("com.smartdevice.dtv.icast", "Skyworth iCast")),

    # Changhong / CHiQ
    *_many(_CH, SAFE, *_ROWS, ("com.homwee.store", "Changhong store"), ("com.homwee.aipont", "AI PONT")),
    *_many(_CH, SAFE, *_MANUAL, ("com.homwee.help", "Changhong e-manual")),
    *_many(_CH, SAFE, *_INSTALLER, ("com.homwee.chinstallapk", "Changhong installer")),
    *_many(_CH, SAFE, *_BOOST, ("com.homwee.chtvmanager", "Changhong TV Manager")),
    *_many(_CH, CAUTION, *_MIRROR, ("com.homwee.multiscreenshare", "Changhong screen share"),
           ("com.homwee.mmp.screenshare", "Changhong mirroring")),
    *_many(_CH, CAUTION, *_USB, ("com.homwee.mmp.fileexplorer", "Changhong media player")),
    *_many(_CH, CAUTION, *_VOICE, ("com.homwee.alexacontrol", "Changhong Alexa")),
    _t(_CH, CAUTION, "com.homwee.upgrade", "Changhong app updates", "Обновления приложений Changhong.", "Updates of Changhong's apps.", "cyt"),

    # Haier
    *_many(_HA, SAFE, *_ROWS, ("com.haier.apps", "Haier promos"), ("com.haier.apps.evoSmart", "Haier evoSmart"),
           ("com.haier.oemtabprovider", "Haier tab")),
    *_many(_HA, SAFE, *_BOOST, ("com.haier.tvhousekeeper", "TV Housekeeper")),
    _t(_HA, SAFE, "com.cvte.haier.tv.appmanager", "Haier app manager", "При каждом включении ТВ возвращает отключённые приложения.",
       "Turns disabled apps back on every time the TV starts.", "cyt"),
    *_many(_HA, CAUTION, *_HOMEIOT, ("com.haierubic.usmartdevice", "Haier smart devices"), ("it.hon.service", "Haier hOn")),
    *_many(_HA, CAUTION, *_APP, ("com.haier.launcher.haiermatrix", "Haier Matrix")),

    # Vestel (and the many brands it builds TVs for)
    *_many(_V, SAFE, *_REPORT, ("com.vestel.vestelreporter", "Vestel reporter"), ("com.vestel.smartlogger", "Vestel logger")),
    *_many(_V, SAFE, *_MANUAL, ("com.vestel.tv.eib", "Vestel e-manual")),
    *_many(_V, SAFE, *_BOOST, ("com.vestel.tv.speedup", "Vestel Speed Up")),
    _t(_V, CAUTION, "com.vestel.smartcenter", "Smart Center", "Пульт Vestel на телефоне.", "Vestel's phone remote.", "cyt"),

    # XGIMI projectors
    *_many(_XG, SAFE, *_REPORT, ("com.xgimi.bugreportsender", "XGIMI bug reports")),
    *_many(_XG, SAFE, *_FACTORY, ("com.xgimi.atvwifiverify", "XGIMI Wi-Fi test")),
    *_many(_XG, CAUTION, *_APP, ("com.xgimi.doubanfm", "XGIMI music")),
]

# On how many of CleanYourTV's 552 TVs (at CYT_COMMIT) each one is switched off
SEEN: dict[str, int] = {
    "android.autoinstalls.config.*": 271, "au.com.stan.and": 5, "co.sensara.tv.mitv": 4,
    "com.Smartdevice.emanual": 32, "com.amazon.aca": 8, "com.amazon.alexa.externalmediaplayer.fireos": 12,
    "com.amazon.alexamediaplayer.runtime.ftv": 12, "com.amazon.amazonvideo.livingroom": 68, "com.amazon.audiohome": 9,
    "com.amazon.bueller.music": 16, "com.amazon.bueller.photos": 16, "com.amazon.cast.sink": 6,
    "com.amazon.ceviche": 15, "com.amazon.client.metrics.api": 16, "com.amazon.cloud9": 11,
    "com.amazon.device.telemetry.emitter": 7, "com.amazon.dp.logger": 19, "com.amazon.franktvinput": 7,
    "com.amazon.ftvspatial": 1, "com.amazon.gamehub": 18, "com.amazon.hedwig": 14, "com.amazon.hybridadidservice": 16,
    "com.amazon.kso.blackbird": 16, "com.amazon.livedeviceservice": 15, "com.amazon.media.recommendations": 12,
    "com.amazon.minitv.android.app": 15, "com.amazon.neo.minerva": 9, "com.amazon.neo.minerva.logcat": 11,
    "com.amazon.ods.kindleconnect": 14, "com.amazon.perfc": 16, "com.amazon.perfcollection": 18,
    "com.amazon.rtcsessioncontroller": 6, "com.amazon.shoptv.client": 18, "com.amazon.shoptv.firetv.client": 10,
    "com.amazon.smarthomemapviewapp": 5, "com.amazon.sneakpeek": 16, "com.amazon.spiderpork": 6,
    "com.amazon.storm.lightning.tutorial": 18, "com.amazon.systemnotices": 16, "com.amazon.tahoe": 14,
    "com.amazon.tmm.tutorial": 19, "com.amazon.tv.acr": 16, "com.amazon.tv.alexaalerts": 12,
    "com.amazon.tv.alexanotifications": 12, "com.amazon.tv.democontent.provider": 11,
    "com.amazon.tv.developer.dataservice": 15, "com.amazon.tv.earlyaccess": 4, "com.amazon.tv.easyupgrade": 16,
    "com.amazon.tv.ffsprovisioneeclient": 12, "com.amazon.tv.fw.metrics": 10, "com.amazon.tv.livetv": 5,
    "com.amazon.tv.localgallery": 7, "com.amazon.tv.mattercohost": 7, "com.amazon.tv.releasenotes": 15,
    "com.amazon.tv.website_launcher": 12, "com.amazon.uxnotification": 16, "com.amazon.wha.mediabrowserservice": 7,
    "com.amazon.whad": 5, "com.amazon.whasettings": 5, "com.amazon.whisperjoin.middleware.np": 8,
    "com.amazon.whisperjoin.middleware.v2.np": 5, "com.amazon.wifilocker": 16,
    "com.amazon.wirelessmetrics.service": 18, "com.android.adservices.api": 101, "com.android.bips": 10,
    "com.android.camera2": 17, "com.android.cameraextensions": 10, "com.android.dreams.basic": 45,
    "com.android.dreams.phototable": 4, "com.android.dynsystem": 27, "com.android.egg": 5,
    "com.android.ext.adservices.api": 2, "com.android.federatedcompute.services": 90, "com.android.gallery3d": 21,
    "com.android.health.connect.backuprestore": 42, "com.android.healthconnect.controller": 41,
    "com.android.hotspot2.osulogin": 23, "com.android.htmlviewer": 30, "com.android.managedprovisioning": 11,
    "com.android.music": 10, "com.android.ondevicepersonalization.services": 93, "com.android.onetimeinitializer": 4,
    "com.android.printservice.recommendation": 5, "com.android.printspooler": 168,
    "com.android.settings.intelligence": 17, "com.android.smspush": 7, "com.android.soundpicker": 6,
    "com.android.tv.feedbackconsent": 116, "com.android.wallpaper.livepicker": 10, "com.android.wallpaperbackup": 44,
    "com.apple.atve.androidtv.appletv": 7, "com.apps.channels": 8, "com.apps.clear": 7, "com.apps.eshow": 9,
    "com.apps.esticker": 11, "com.apps.mk.wd": 4, "com.apps.networkspeed": 7, "com.apps.scast": 4,
    "com.apps.usbmediaplayer": 7, "com.apps.wifihotspot": 17, "com.at.factory.androidtvaidlservice": 5,
    "com.at.factory.factorymanager": 6, "com.boosteroidtv.streaming": 6, "com.cbs.ca": 4, "com.cbs.ott": 4,
    "com.cltv.fast": 11, "com.coocaa.app_browser": 5, "com.coocaa.demonow.lightining": 14, "com.coocaa.guide": 4,
    "com.coocaa.messageprovider": 5, "com.coocaa.sysreport": 4, "com.creative.fastscreen.tv": 4,
    "com.crunchyroll.crunchyroid": 4, "com.cvte.haier.tv.appmanager": 4, "com.cvte.tv.at": 4,
    "com.cvte.tv.pictorial": 5, "com.cvte.tv.steward": 5, "com.cvte.tv.weather": 4,
    "com.cvte.wonder.cloud.service": 4, "com.disney.disneyplus": 17, "com.duokan.videodaily": 7,
    "com.electronic.manual": 9, "com.google.android.adservices.api": 3,
    "com.google.android.apps.nbu.smartconnect.tv": 40, "com.google.android.apps.tachyon": 5,
    "com.google.android.apps.tv.dreamx": 80, "com.google.android.apps.tv.netoscope": 1,
    "com.google.android.backdrop": 114, "com.google.android.ext.adservices.api": 3,
    "com.google.android.federatedcompute": 3, "com.google.android.feedback": 414, "com.google.android.katniss": 149,
    "com.google.android.leanbacklauncher.partnercustomizer": 25,
    "com.google.android.leanbacklauncher.recommendations": 49, "com.google.android.marvin.talkback": 100,
    "com.google.android.music": 29, "com.google.android.ondevicepersonalization.services": 3,
    "com.google.android.onetimeinitializer": 94, "com.google.android.partnersetup": 215,
    "com.google.android.play.games": 321, "com.google.android.sss.authbridge": 10,
    "com.google.android.syncadapters.calendar": 178, "com.google.android.syncadapters.contacts": 15,
    "com.google.android.tts": 44, "com.google.android.tv": 4, "com.google.android.tv.assistant": 37,
    "com.google.android.tv.bugreportsender": 77, "com.google.android.tv.remotecontrol.logging": 3,
    "com.google.android.tvrecommendations": 206, "com.google.android.tvtutorials": 12,
    "com.google.android.videos": 212, "com.google.android.youtube.tvkids": 7,
    "com.google.android.youtube.tvmusic": 168, "com.google.android.youtube.tvunplugged": 5, "com.haier.apps": 9,
    "com.haier.apps.evoSmart": 4, "com.haier.launcher.haiermatrix": 5, "com.haier.oemtabprovider": 5,
    "com.haier.tvhousekeeper": 10, "com.haierubic.usmartdevice": 11, "com.hbo.hbonow": 7, "com.hisense.ar.baike": 5,
    "com.hisense.autotest": 5, "com.hisense.business.ad": 9, "com.hisense.demonstrate": 8,
    "com.hisense.electronictutorial": 8, "com.hisense.evservice": 4, "com.hisense.fte": 4, "com.hisense.hitv.das": 9,
    "com.hisense.hotelmenu": 9, "com.hisense.logupload": 9, "com.hisense.odinbrowser": 6,
    "com.hisense.platformreport": 8, "com.hisense.service.ad": 10, "com.hisense.service.message": 12,
    "com.hisense.storemode": 6, "com.hisense.tv.fitmirror": 5, "com.hisense.tv.foodmanage": 5,
    "com.hisense.tv.videochat.social": 4, "com.hisense.tv.videoconference": 5, "com.hisense.tv.weather": 8,
    "com.homwee.aipont": 11, "com.homwee.alexacontrol": 5, "com.homwee.chinstallapk": 4, "com.homwee.chtvmanager": 5,
    "com.homwee.help": 23, "com.homwee.mmp.fileexplorer": 5, "com.homwee.mmp.screenshare": 6,
    "com.homwee.multiscreenshare": 6, "com.homwee.store": 23, "com.homwee.upgrade": 7, "com.htc.hyk_test": 4,
    "com.htc.storeos": 5, "com.iqiyi.i18n.tv": 7, "com.jamdeo.calendar": 8, "com.jamdeo.screensaver": 6,
    "com.jamdeo.tv.fte": 8, "com.jio.media.stb.ondemand": 9, "com.mediatek.AirplayAPK": 8, "com.mediatek.agent": 4,
    "com.mediatek.airplaydaemon": 7, "com.mediatek.android.leanbacklauncher.partnercustomizer": 27,
    "com.mediatek.dmagent": 4, "com.mediatek.testpq": 6, "com.meetingroom": 4, "com.mitv.cloudcontrol": 8,
    "com.mitv.download.service": 2, "com.mitv.dream": 9, "com.mitv.gallery": 26, "com.mitv.milinkservice": 9,
    "com.mitv.screensaver": 4, "com.mitv.shoplugin": 10, "com.mitv.toolhouse": 9, "com.mitv.tvhome.atv": 32,
    "com.mitv.tvhome.michannel": 25, "com.mitv.tvhome.mitvplus": 25, "com.mitv.tvhome.oemtab": 10,
    "com.mitv.tvlock": 5, "com.mitv.videoplayer": 15, "com.miui.analytics": 8, "com.miui.tv.analytics": 45,
    "com.mk.tv.meeting.service": 5, "com.mstar.android.tv.disclaimercustomization": 62, "com.nes.dvb.playtest": 5,
    "com.nes.leanbacklauncher.partnercustomizer": 4, "com.netflix.ninja": 34, "com.nousguide.android.rbtv": 7,
    "com.nvidia.diagtools": 3, "com.nvidia.factorybundling": 3, "com.nvidia.feedback": 4, "com.nvidia.shield.beta": 3,
    "com.nvidia.shield.registration": 3, "com.nvidia.shield.welcome": 3, "com.nvidia.shieldbeta": 3,
    "com.nvidia.stats": 4, "com.nvidia.tegrazone3": 4, "com.oem.qa": 7, "com.oemservice": 5,
    "com.opera.sdk.example": 4, "com.phorus.playfi.softap": 9, "com.phorus.playfi.tv": 4,
    "com.qterics.da.product": 46, "com.realtek.kara": 5, "com.realtek.karaoke.userguide": 6,
    "com.realtek.leanbacklauncher.partnercustomizer": 17, "com.rtk.mediabrowser": 6, "com.sdt.customization": 4,
    "com.sdt.producttest": 8, "com.seraphic.hbbtv.app": 4, "com.sharplabs.dmt.aas.analyticsservice": 2,
    "com.smartdevice.acr.recommendation": 6, "com.smartdevice.aftersale": 19, "com.smartdevice.common.demonow": 6,
    "com.smartdevice.dailymanage": 14, "com.smartdevice.dtv.icast": 8, "com.smartdevice.epopplayer": 11,
    "com.smartdevice.leanbacklauncher.customizer": 28, "com.smartdevice.myapp": 11,
    "com.smartdevice.recommendation": 20, "com.smartdevice.recordactivation": 13, "com.softwinner.agingdragonbox": 4,
    "com.softwinner.awlogsettings": 4, "com.softwinner.miracastReceiver": 4, "com.sony.dtv.QuickSetupCustomizer": 5,
    "com.sony.dtv.b2b.adminpassword": 4, "com.sony.dtv.b2b.deviceadminsettings": 4,
    "com.sony.dtv.b2b.frameworkextension": 6, "com.sony.dtv.b2b.hotelmode": 17, "com.sony.dtv.b2b.importexport": 15,
    "com.sony.dtv.b2b.noderuntime.normal": 13, "com.sony.dtv.b2b.noderuntime.privilege": 13,
    "com.sony.dtv.b2b.prosettings": 15, "com.sony.dtv.b2b.rs232csupport": 16, "com.sony.dtv.b2b.vendorprotocol": 25,
    "com.sony.dtv.b2b.webappruntimedrm": 6, "com.sony.dtv.bivlinfo": 24, "com.sony.dtv.bravialifehack": 4,
    "com.sony.dtv.customersupport": 36, "com.sony.dtv.da.service": 46, "com.sony.dtv.demomode": 18,
    "com.sony.dtv.demosupport": 37, "com.sony.dtv.demosystemsupport": 24, "com.sony.dtv.discovery": 24,
    "com.sony.dtv.distancealert": 8, "com.sony.dtv.ecodashboard": 5, "com.sony.dtv.gestureapp": 15,
    "com.sony.dtv.hbbtvplayer": 2, "com.sony.dtv.helpguidecontents": 10, "com.sony.dtv.imanual": 23,
    "com.sony.dtv.irbrecommendation": 4, "com.sony.dtv.launcherxcustomizer": 3, "com.sony.dtv.livingfit": 7,
    "com.sony.dtv.multiscreendemo": 41, "com.sony.dtv.networkapp.wifidirect": 9,
    "com.sony.dtv.networkrecommendation": 5, "com.sony.dtv.notificationcenter": 4, "com.sony.dtv.osat.album": 4,
    "com.sony.dtv.osat.music": 16, "com.sony.dtv.osat.video": 4, "com.sony.dtv.promos": 27, "com.sony.dtv.recapp": 1,
    "com.sony.dtv.recommendationservice": 5, "com.sony.dtv.seeds.iot": 6, "com.sony.dtv.seeds.iot.remotestart": 5,
    "com.sony.dtv.sensingcamera.fwupdate": 7, "com.sony.dtv.sensingcamera.settings": 8,
    "com.sony.dtv.shopsettings": 4, "com.sony.dtv.smarthelp": 39, "com.sony.dtv.smartmediaapp": 7,
    "com.sony.dtv.sonybugreportsys": 29, "com.sony.dtv.sonyloglevelsettingsys": 5,
    "com.sony.dtv.sonyloglevelsettingvnd": 4, "com.sony.dtv.sonyselect": 43, "com.sony.dtv.sonyselect.overlay": 7,
    "com.sony.dtv.sonyshelf": 4, "com.sony.dtv.sonytab": 16, "com.sony.dtv.touchpad.tutorial": 8,
    "com.sony.dtv.tvlaunchercustomizer": 14, "com.sony.dtv.usercontext": 13, "com.sony.dtv.voicesearch": 4,
    "com.sony.dtv.watchtvrecommendation": 5, "com.sony.dtv.woprecommendation": 4, "com.sony.huey.dlna.module": 14,
    "com.sony.huey.dlna.renderersettings": 13, "com.sonyericsson.dlna": 14, "com.sonyericsson.idd.agent": 22,
    "com.sonyliv": 4, "com.sonypicturescore": 7, "com.spotify.tv.android": 12,
    "com.tcl.MultiScreenInteraction_TV": 13, "com.tcl.UpdatePeripheral": 21, "com.tcl.airplay2": 6,
    "com.tcl.appmarket2": 16, "com.tcl.appreciate.art": 7, "com.tcl.assistant": 29, "com.tcl.atomic.servicecenter": 4,
    "com.tcl.audioplayer": 11, "com.tcl.bi": 45, "com.tcl.bootadservice": 9, "com.tcl.browser": 31,
    "com.tcl.c2dm.client": 7, "com.tcl.channelplus": 38, "com.tcl.common.weather": 4, "com.tcl.copydatatotv": 22,
    "com.tcl.dashboard": 39, "com.tcl.esticker": 86, "com.tcl.eva": 6, "com.tcl.exhibit": 28,
    "com.tcl.ffeducation": 8, "com.tcl.ffkaraoke": 7, "com.tcl.gallery": 17, "com.tcl.gamebar": 17,
    "com.tcl.guard": 55, "com.tcl.hearaid": 17, "com.tcl.hotelmenu": 20, "com.tcl.imageplayer": 11,
    "com.tcl.interactive": 21, "com.tcl.keyhelp": 13, "com.tcl.logkit": 43, "com.tcl.magiconnectfree": 14,
    "com.tcl.messagebox": 69, "com.tcl.micmanager": 16, "com.tcl.miracast": 18, "com.tcl.notereminder": 16,
    "com.tcl.ocean.instructions": 40, "com.tcl.overseasappshow": 18, "com.tcl.partnercustomizer": 59,
    "com.tcl.playskill": 6, "com.tcl.profilemanager": 4, "com.tcl.recognize.service": 5, "com.tcl.repairguide": 32,
    "com.tcl.smartalexa": 44, "com.tcl.smartlink.core": 7, "com.tcl.t_solo": 27, "com.tcl.ttvs": 19,
    "com.tcl.tv.plus": 9, "com.tcl.tv.tclhome_passive": 51, "com.tcl.tvweishi": 18, "com.tcl.ui_mediaCenter": 41,
    "com.tcl.useragreement": 33, "com.tcl.usercenter": 61, "com.tcl.versionUpdateApp": 9, "com.tcl.videoplayer": 9,
    "com.tcl.waterfall.overseas": 64, "com.tcl.weixin": 4, "com.tcl.wholenetsearch": 6, "com.ted.android.tv": 11,
    "com.tianci.ad": 10, "com.tianci.appstore": 4, "com.tianci.autoinstaller": 5, "com.tianci.push": 5,
    "com.tpv.nftgallery": 5, "com.tubitv": 4, "com.tubitv.ott": 5, "com.uei.quicksetsdk.sony": 5, "com.utsmta.app": 6,
    "com.vestel.smartcenter": 5, "com.vestel.smartlogger": 5, "com.vestel.tv.eib": 4, "com.vestel.tv.speedup": 8,
    "com.vestel.vestelreporter": 10, "com.vewd.core.integration.dia": 9, "com.vewd.core.service": 14,
    "com.vidaa.oemtabcontentprovider": 4, "com.vision.aibook": 5, "com.vt.alexa": 5, "com.vt.fte": 4,
    "com.vt.hishow": 5, "com.vt.storemode": 5, "com.vt.tv.evservice": 5, "com.vt.tv.protector": 4,
    "com.wbd.stream": 10, "com.xgimi.atvwifiverify": 6, "com.xgimi.bugreportsender": 9, "com.xgimi.doubanfm": 7,
    "com.xiaomi.amazon.alexa": 5, "com.xiaomi.android.tvsetup.partnercustomizer": 2, "com.xiaomi.floatingframe": 12,
    "com.xiaomi.gamecenter.sdk.service.mibox": 11, "com.xiaomi.mimusic2": 29, "com.xiaomi.mitv.calendar": 8,
    "com.xiaomi.mitv.handbook": 10, "com.xiaomi.mitv.health": 4, "com.xiaomi.mitv.healthdiagnosis": 5,
    "com.xiaomi.mitv.karaoke.service": 6, "com.xiaomi.mitv.manualhelp": 5, "com.xiaomi.mitv.mediaexplorer": 7,
    "com.xiaomi.mitv.shop": 8, "com.xiaomi.mitv.smartpanel": 4, "com.xiaomi.mitv.smartshare": 11,
    "com.xiaomi.mitv.tvmanager": 31, "com.xiaomi.mitv.tvpush.tvpushservice": 7, "com.xiaomi.mitv.updateservice": 10,
    "com.xiaomi.screenrecorder": 9, "com.xiaomi.smarthome.tv": 7, "com.xiaomi.statistic": 36,
    "com.xiaomi.tv.gallery": 7, "com.xiaomi.tvqs": 9, "com.xiaomi.tvqs.overseas": 6,
    "com.xiaomi.tvqs.overseas.y24": 4, "com.xiaomi.tweather": 6, "com.xiaomi.wfdsinkhelperservice": 10,
    "com.xiaomo.tv.milegal": 17, "com.xm.webcontent": 43, "com.zeasn.services.general": 6, "com.zeasn.whalelive": 4,
    "fusion.android.tv.demo": 97, "in.startv.hotstar": 4, "io.mimi.sdk.service": 5, "io.mimi.tvapp": 3,
    "it.hon.service": 4, "jp.co.sharp.av.android.analyticsservice": 1,
    "jp.co.sharp.av.android.storedemoapplication": 2, "net.vidaatv.hisense.android.tv": 6,
    "org.chromium.webview_shell": 8, "org.droidtv.amazonalexa": 12, "org.droidtv.android.fitness": 6,
    "org.droidtv.astrahdplus": 6, "org.droidtv.candeebug": 21, "org.droidtv.control4UcService": 4,
    "org.droidtv.control4adapterservice": 4, "org.droidtv.control4app": 4, "org.droidtv.control4sddp": 4,
    "org.droidtv.customautologservice": 1, "org.droidtv.demome": 15, "org.droidtv.gel": 20,
    "org.droidtv.ipcontrol": 4, "org.droidtv.m7opapp": 5, "org.droidtv.nettv.market": 15,
    "org.droidtv.nettvapp1814": 6, "org.droidtv.nettvapp1984": 4, "org.droidtv.nettvapp20004410": 4,
    "org.droidtv.nettvapp4546": 8, "org.droidtv.nettvapp4932": 4, "org.droidtv.nettvapp5326": 6,
    "org.droidtv.nettvapp5512": 7, "org.droidtv.nettvapps": 10, "org.droidtv.nettvrecommender": 15,
    "org.droidtv.nettvregistration": 5, "org.droidtv.recommendation": 9, "org.droidtv.sticker": 6,
    "org.droidtv.tv.frameworklogger": 11, "org.droidtv.twittershare": 4, "org.droidtv.usagelogger": 15,
    "org.obs.mhegservice": 5, "screnmirroring.com": 7, "tv.airtel.xstream.tvapp": 5, "tv.alphonso.alphonso_eula": 4,
    "tv.anoki.acr.anokiacroptin": 40, "tv.anoki.acr.controller": 22, "tv.inscape.tvclient.inscapeacr": 4,
    "tv.mopa.ginga": 8, "tv.pluto.android": 13, "tv.samba.ssm": 40, "tv.samba.ssm.ui": 19, "tv.twitch.android.app": 7,
    "tv.wuaki.apptv": 15, "umc.com.emanual": 3,
}

# Who made the TV: props (maker, brand, model, device) and marker packages. "android" is everyone.
VENDORS: dict[str, dict] = {
    "android": {"title": "Android TV / Google TV", "props": None, "markers": ()},
    "xiaomi": {"title": "Xiaomi", "props": r"xiaomi|redmi|\bmitv|\bmibox",
               "markers": ("com.mitv.", "com.xiaomi.mitv", "com.miui.tv.")},
    "tcl": {"title": "TCL", "props": r"\btcl\b", "markers": ("com.tcl.tv", "com.tcl.esticker")},
    "sony": {"title": "Sony BRAVIA", "props": r"\bsony\b|bravia", "markers": ("com.sony.dtv.",)},
    "philips": {"title": "Philips (TP Vision)", "props": r"philips|tp ?vision|tpvision", "markers": ("org.droidtv.",)},
    "sharp": {"title": "SHARP", "props": r"\bsharp\b|aquos", "markers": ("jp.co.sharp.av.",)},
    "nvidia": {"title": "NVIDIA SHIELD", "props": r"nvidia|shield", "markers": ("com.nvidia.shield",)},
    "amazon": {"title": "Amazon Fire TV (Fire OS)", "props": r"\bamazon\b|\baft[a-z0-9]",
               "markers": ("com.amazon.tv.launcher",)},
    "hisense": {"title": "Hisense", "props": r"hisense|\bvidda\b", "markers": ("com.hisense.", "com.jamdeo.", "com.vidaa.", "net.vidaatv.")},
    "skyworth": {"title": "Skyworth / Coocaa", "props": r"skyworth|coocaa",
                 "markers": ("com.smartdevice.", "com.coocaa.", "com.tianci.", "com.sdt.")},
    "changhong": {"title": "Changhong / CHiQ", "props": r"changhong|\bchiq\b", "markers": ("com.homwee.",)},
    "haier": {"title": "Haier", "props": r"\bhaier\b", "markers": ("com.haier.", "com.haierubic.", "com.cvte.haier.", "it.hon.")},
    "vestel": {"title": "Vestel", "props": r"vestel", "markers": ("com.vestel.",)},
    "xgimi": {"title": "XGIMI", "props": r"xgimi", "markers": ("com.xgimi.",)},
}



def catalogue() -> str:
    """android/assets/tv-cleanup.json, for Android and the Mac: `python fling_tvtweaks.py` writes it."""
    import json
    return json.dumps({
        "vendors": [{"id": k, "title": v["title"], "props": v["props"] or "", "markers": list(v["markers"])}
                    for k, v in VENDORS.items()],
        "protected": sorted(PROTECTED), "protectedPrefixes": list(PROTECTED_PREFIXES),
        "tweaks": [{"pkg": t.pkg, "vendor": t.vendor, "risk": t.risk, "name": t.name, "ru": t.ru, "en": t.en, "tvs": t.tvs}
                   for t in TWEAKS]}, ensure_ascii=False, separators=(",", ":"))


# ---- checks

PKG_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")
ANIM_KEYS = ("window_animation_scale", "transition_animation_scale", "animator_duration_scale")
ANIM_FAST = "0.5"
_ANIM_VAL = re.compile(r"\d{1,2}(?:\.\d{1,3})?")


def valid_pkg(pkg) -> bool:
    return isinstance(pkg, str) and len(pkg) <= 255 and bool(PKG_RE.fullmatch(pkg))


def is_protected(pkg: str, extra: set | frozenset = frozenset()) -> bool:
    return pkg in PROTECTED or pkg in extra or pkg.startswith(PROTECTED_PREFIXES)


def tweak_for(pkg: str, vendors: list[str] | None = None) -> Tweak | None:
    """The list entry that covers this package (exact names win over a family)."""
    best = None
    for t in TWEAKS:
        if (vendors is None or t.vendor in vendors) and t.matches(pkg):
            if not t.pkg.endswith(".*"):
                return t
            best = best or t
    return best


# ---- reading the TV (read-only)

Run = Callable[[list, int], object]     # (adb args after `-s serial`, timeout) → CompletedProcess-like

# one fixed command line for the TV's sh (nothing from outside goes into it): key=value lines
_PROBE = "; ".join(
    [f"echo {k}=$(getprop {p})" for k, p in (
        ("maker", "ro.product.manufacturer"), ("brand", "ro.product.brand"), ("model", "ro.product.model"),
        ("device", "ro.product.device"), ("chars", "ro.build.characteristics"),
        ("android", "ro.build.version.release"), ("serial", "ro.serialno"),
        ("osname", "ro.build.version.name"))]
    + ["echo ime=$(settings get secure default_input_method)"]
    + [f"echo {k}=$(settings get global {k})" for k in ANIM_KEYS])
_HOME = "cmd package query-activities --brief -a android.intent.action.MAIN -c android.intent.category.HOME"
# who opens the HDMI inputs and channels, and who opens Settings: without them the TV shows no input, or no way back
_OPENS = ("cmd package query-activities --brief -a android.intent.action.VIEW -t vnd.android.cursor.item/channel; "
          "cmd package query-activities --brief -a android.settings.SETTINGS")


@dataclass
class Offer:
    pkg: str
    tweak: Tweak
    disabled: bool          # already off on the TV (by anyone)


@dataclass
class Detection:
    ip: str = ""
    props: dict = field(default_factory=dict)
    vendors: list = field(default_factory=list)
    fire_os: bool = False
    installed: set = field(default_factory=set)
    disabled: set = field(default_factory=set)
    said_disabled: bool = False                      # the TV answered that question: an empty list means "none"
    protected: set = field(default_factory=set)      # Home, inputs, Settings, the keyboard in use (this TV)
    offers: list = field(default_factory=list)
    anim: dict = field(default_factory=dict)          # key → value ("null" = never set)
    key: str = ""
    error: str = ""

    def offer(self, pkg: str) -> Offer | None:
        return next((o for o in self.offers if o.pkg == pkg), None)

    @property
    def title(self) -> str:
        maker = self.props.get("maker") or self.props.get("brand") or ""
        model = self.props.get("model") or ""
        if maker and maker.lower() in model.lower():
            return model
        return " ".join(x for x in (maker, model) if x)


def _out(r) -> str:
    return ((getattr(r, "stdout", "") or "") + (getattr(r, "stderr", "") or "")).replace("\r", "")


def parse_kv(text: str) -> dict:
    out = {}
    for line in (text or "").replace("\r", "").splitlines():
        k, sep, v = line.partition("=")
        if sep and k.strip():
            out[k.strip()] = v.strip()
    return out


def parse_packages(text: str) -> set:
    return {l.strip()[8:] for l in (text or "").replace("\r", "").splitlines()
            if l.strip().startswith("package:") and valid_pkg(l.strip()[8:])}


def parse_home(text: str) -> set:
    """Packages of the activities that answer Home (`pkg/.Activity` lines)."""
    out = set()
    for line in (text or "").replace("\r", "").splitlines():
        m = re.fullmatch(r"\s*([A-Za-z][\w.]*)/[\w.$]+\s*", line)
        if m and valid_pkg(m.group(1)):
            out.add(m.group(1))
    return out


def match_vendors(props: dict, installed: set) -> list[str]:
    hay = " ".join(props.get(k, "") for k in ("maker", "brand", "model", "device")).lower()
    out = ["android"]
    for key, v in VENDORS.items():
        if key == "android":
            continue
        if (v["props"] and re.search(v["props"], hay)) or \
                any(p.startswith(m) for m in v["markers"] for p in installed):
            out.append(key)
    return out


def tv_key(props: dict, ip: str) -> str:
    """Where this TV's changes are kept: maker|model|serial (or the address when the TV hides it)."""
    serial = props.get("serial") or ""
    if not re.fullmatch(r"[\w.:-]{3,64}", serial):
        serial = ip
    parts = [re.sub(r"[^\w.-]+", "_", props.get(k) or "?")[:40] for k in ("maker", "model")]
    return "|".join(parts + [serial])


def build_offers(installed: set, disabled: set, vendors: list[str], protected: set) -> list[Offer]:
    offers = []
    for pkg in sorted(installed):
        if is_protected(pkg, protected):
            continue
        t = tweak_for(pkg, vendors)
        if t:
            offers.append(Offer(pkg, t, pkg in disabled))
    order = {r: i for i, r in enumerate(RISKS)}
    vorder = {v: i for i, v in enumerate(VENDORS)}
    offers.sort(key=lambda o: (order[o.tweak.risk], vorder.get(o.tweak.vendor, 99), o.pkg))
    return offers


def detect(run: Run, ip: str = "") -> Detection:
    """Read-only look at the TV: who made it, what's installed / already off, what answers Home."""
    d = Detection(ip=ip)
    r = run(["shell", _PROBE], 15)
    if getattr(r, "returncode", 1) != 0:
        d.error = _out(r).strip()[:200] or "no answer"
        return d
    kv = parse_kv(r.stdout)
    d.props = {k: kv.get(k, "") for k in ("maker", "brand", "model", "device", "chars", "android",
                                           "serial", "osname")}
    d.anim = {k: kv.get(k, "null") or "null" for k in ANIM_KEYS}
    r = run(["shell", "pm", "list", "packages"], 20)
    if getattr(r, "returncode", 1) != 0:
        d.error = _out(r).strip()[:200] or "pm list packages failed"
        return d
    d.installed = parse_packages(r.stdout)
    r = run(["shell", "pm", "list", "packages", "-d"], 20)
    d.disabled = parse_packages(getattr(r, "stdout", ""))
    d.said_disabled = getattr(r, "returncode", 1) == 0
    home = run(["shell", _HOME], 15)
    d.protected = parse_home(getattr(home, "stdout", ""))
    d.protected |= parse_home(getattr(run(["shell", _OPENS], 15), "stdout", ""))
    ime = kv.get("ime", "").split("/")[0]
    if valid_pkg(ime):
        d.protected.add(ime)
    d.vendors = match_vendors(d.props, d.installed)
    d.fire_os = "amazon" in d.vendors or "fire os" in d.props.get("osname", "").lower()
    if d.fire_os and "amazon" not in d.vendors:
        d.vendors.append("amazon")
    d.key = tv_key(d.props, ip)
    d.offers = build_offers(d.installed, d.disabled, d.vendors, d.protected)
    return d


# ---- changing the TV (only on request)

@dataclass
class Result:
    pkg: str
    ok: bool
    msg: str = ""
    sent: bool = True              # False: no command went to the TV, so nothing has changed there


def disable_args(pkg: str) -> list[str]:
    if not valid_pkg(pkg):
        raise ValueError(f"bad package name: {pkg!r}")
    return ["shell", "pm", "disable-user", "--user", "0", pkg]


def enable_args(pkg: str) -> list[str]:
    if not valid_pkg(pkg):
        raise ValueError(f"bad package name: {pkg!r}")
    return ["shell", "pm", "enable", "--user", "0", pkg]


def install_existing_args(pkg: str) -> list[str]:
    if not valid_pkg(pkg):
        raise ValueError(f"bad package name: {pkg!r}")
    return ["shell", "cmd", "package", "install-existing", "--user", "0", pkg]


def drives_inputs(dump: str) -> bool:
    """`dumpsys package`: the app itself asks for TV_INPUT_HARDWARE, so HDMI and the tuner may go black without it.
    Only its own "requested permissions": apps with a shared id show the others' further down."""
    m = re.search(r"^( *)requested permissions:\n((?:\1 +.*\n?)*)", dump, re.M)
    return bool(m) and "android.permission.TV_INPUT_HARDWARE" in m.group(2)


def came_back(det: Detection, mine) -> list[str]:
    """Switched off by FlingPort, on again now: a firmware update does that."""
    if det.error or not det.said_disabled:
        return []
    return [o.pkg for o in det.offers if o.pkg in mine and not o.disabled]


def disable(run: Run, det: Detection, pkg: str) -> Result:
    """Switch one offered package off. Refuses anything not offered for this TV."""
    if not valid_pkg(pkg):
        return Result(str(pkg)[:80], False, "bad package name")
    o = det.offer(pkg)
    if not o or is_protected(pkg, det.protected):
        return Result(pkg, False, "not offered for this TV")
    if o.disabled:
        return Result(pkg, True, "already off")
    about = _out(run(["shell", "dumpsys", "package", pkg], 20))
    if f"Package [{pkg}]" not in about:                  # cut off or refused: nobody knows whether the inputs need it
        return Result(pkg, False, _tr("ТВ не ответил. Попробуйте ещё раз."), sent=False)
    if drives_inputs(about):
        return Result(pkg, False, _tr("нужно для входов HDMI"), sent=False)
    r = run(disable_args(pkg), 20)
    out = _out(r).strip()
    ok = getattr(r, "returncode", 1) == 0 and "disabled-user" in out and "Error" not in out \
        and "Exception" not in out
    return Result(pkg, ok, out.splitlines()[-1][:200] if out else "")


def stayed_on(results, new: Detection, had=()) -> list[str]:
    """What needs no way back: still on, by the TV's own list, even when the TV had said "disabled". Without that
    list (the link broke) nobody knows, so all that was sent stays in "Restore all"; what was never sent goes, unless
    an earlier try had noted it (`had`)."""
    if new.error or not new.said_disabled:
        return [r.pkg for r in results if not r.sent and r.pkg not in had]
    return [r.pkg for r in results if r.pkg not in new.disabled]


def anim_untouched(results, new: Detection, saved: dict) -> bool:
    """No way back is needed for the animation speeds: no command worked, and the TV says they are as they were.
    When the answer was lost with the link, the change may have been made all the same."""
    return not any(r.ok for r in results) and not new.error \
        and all(new.anim.get(k, "null") == saved.get(k, "null") for k in ANIM_KEYS)


def enable(run: Run, pkg: str) -> Result:
    """Turn a package FlingPort switched off back on (install-existing first if it went missing)."""
    if not valid_pkg(pkg):
        return Result(str(pkg)[:80], False, "bad package name")
    r = run(enable_args(pkg), 20)
    out = _out(r).strip()
    if getattr(r, "returncode", 1) == 0 and "new state: enabled" in out:
        return Result(pkg, True, out.splitlines()[-1][:200])
    r2 = run(install_existing_args(pkg), 30)
    out2 = _out(r2).strip()
    r3 = run(enable_args(pkg), 20)
    out3 = _out(r3).strip()
    ok = getattr(r3, "returncode", 1) == 0 and "new state: enabled" in out3
    return Result(pkg, ok, (out3 or out2 or out).splitlines()[-1][:200] if (out3 or out2 or out) else "")


def anim_apply_args(key: str) -> list[str]:
    if key not in ANIM_KEYS:
        raise ValueError(key)
    return ["shell", "settings", "put", "global", key, ANIM_FAST]


def anim_restore_args(key: str, old) -> list[str]:
    if key not in ANIM_KEYS:
        raise ValueError(key)
    if old in (None, "", "null"):
        return ["shell", "settings", "delete", "global", key]
    if not isinstance(old, str) or not _ANIM_VAL.fullmatch(old):
        raise ValueError(f"bad value: {old!r}")
    return ["shell", "settings", "put", "global", key, old]


def anim_apply(run: Run) -> list[Result]:
    out = []
    for k in ANIM_KEYS:
        r = run(anim_apply_args(k), 10)
        out.append(Result(k, getattr(r, "returncode", 1) == 0 and not _out(r).strip(), _out(r).strip()[:200]))
    return out


def anim_restore(run: Run, saved: dict) -> list[Result]:
    out = []
    for k in ANIM_KEYS:
        if k not in saved:
            continue
        try:
            args = anim_restore_args(k, saved[k])
        except ValueError as e:
            out.append(Result(k, False, str(e)))
            continue
        r = run(args, 10)
        msg = _out(r).strip()
        ok = getattr(r, "returncode", 1) == 0 and "Error" not in msg and "Exception" not in msg
        out.append(Result(k, ok, msg[:200]))
    return out


# ---- what FlingPort changed (fling.json)

def _book(conf: dict) -> dict:
    b = conf.get("tv_tweaks")
    if not isinstance(b, dict):
        b = conf["tv_tweaks"] = {}
    return b


def rec(conf: dict, key: str) -> dict:
    r = _book(conf).get(key)
    if not isinstance(r, dict):
        r = _book(conf)[key] = {}
    r.setdefault("pkgs", {})
    return r


def rec_add(conf: dict, det: Detection, pkgs: list[str], now: float | None = None) -> None:
    """Note the packages before they are switched off: a crash halfway still leaves a way back
    (turning on a package that was on before is harmless)."""
    r = rec(conf, det.key)
    r["model"] = det.title
    r["ip"] = det.ip
    r["serial"] = det.props.get("serial", "")
    at = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now if now is not None else time.time()))
    for p in pkgs:
        if valid_pkg(p) and p not in r["pkgs"]:
            r["pkgs"][p] = {"at": at, "prev": "enabled"}


def rec_drop(conf: dict, key: str, pkgs) -> None:
    r = _book(conf).get(key)
    if not isinstance(r, dict):
        return
    for p in pkgs:
        (r.get("pkgs") or {}).pop(p, None)
    rec_prune(conf, key)


def rec_pkgs(conf: dict, key: str) -> list[str]:
    r = _book(conf).get(key) if isinstance(conf.get("tv_tweaks"), dict) else None
    pk = (r or {}).get("pkgs") or {}
    return sorted(p for p in pk if valid_pkg(p))


def rec_anim(conf: dict, key: str) -> dict:
    r = _book(conf).get(key) if isinstance(conf.get("tv_tweaks"), dict) else None
    a = (r or {}).get("anim")
    return dict(a) if isinstance(a, dict) else {}


def rec_anim_save(conf: dict, det: Detection) -> None:
    """Keep the values from before FlingPort's first change (never overwrite them with 0.5)."""
    r = rec(conf, det.key)
    a = r.setdefault("anim", {})
    r["model"] = det.title
    for k in ANIM_KEYS:
        a.setdefault(k, det.anim.get(k, "null"))


def rec_anim_clear(conf: dict, key: str) -> None:
    r = _book(conf).get(key)
    if isinstance(r, dict):
        r.pop("anim", None)
    rec_prune(conf, key)


def rec_prune(conf: dict, key: str) -> None:
    b = _book(conf)
    r = b.get(key)
    if isinstance(r, dict) and not r.get("pkgs") and not r.get("anim"):
        b.pop(key, None)


# ---- the window (fling_app hands over its look)

_F = None        # fling_app: label(), font(), line_icon(), T / Theme, tr(), LANG, save_conf, adb helpers


def bind_ui(app_module) -> None:
    global _F
    _F = app_module


def _tr(text: str) -> str:
    return _F.tr(text) if _F else text


def _en() -> bool:
    return bool(_F) and _F.LANG != "ru"


def _adb(ip: str, args: list, timeout: int = 20):
    return _F.adb_cmd(ip, args, timeout)


def _adb_ready(ip: str) -> str | None:
    return _F._adb_ready_error(ip, "Оптимизация ТВ")


# Tests replace these with fakes (no real TV is touched).
ADB: Callable = _adb
ADB_READY: Callable = _adb_ready

ANIM_WORD = {"window_animation_scale": ("окна", "windows"), "transition_animation_scale": ("переходы", "transitions"),
             "animator_duration_scale": ("анимации", "animator")}
RISK_WORD = {SAFE: "Безопасно", CAUTION: "Осторожно", EXPERT: "Для опытных"}
RISK_HINT = {
    SAFE: "Реклама, промо, телеметрия и демо-режимы: то, чем вы пользуетесь, продолжит работать.",
    CAUTION: "Какая функция пропадёт, сказано в описании.",
    EXPERT: "Системные части, на которые опираются некоторые ТВ. Только если понимаете, что делаете.",
}
WARNING = ("FlingPort не проверялся на этом ТВ, возможны сбои. Любое изменение отменяет кнопка «Вернуть всё».")
DISCLAIMER = ("Все изменения вы вносите на свой риск. FlingPort и его авторы не несут ответственности "
              "за последствия любых ваших действий с телевизором, включая сбои в работе и потерю функций.")


def _risk_color(risk: str):
    T = _F.T
    return {SAFE: T.green, CAUTION: T.orange, EXPERT: T.red}.get(risk, T.fg_a(0.5))


def _src_html(t: Tweak) -> str:
    import html
    T = _F.T
    links = []
    for k in t.src:
        name, url = SOURCES.get(k, (k, ""))
        if url.startswith("https://"):
            links.append(f'<a href="{html.escape(url)}" style="color:{_F.Theme.css(T.acc_a(0.9))}">'
                         f'{html.escape(name)}</a>')
    return html.escape(_tr("Источник: ")) + ", ".join(links) if links else ""


def _make_window_class():
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QFont
    from PyQt6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                                 QScrollArea, QToolButton, QVBoxLayout, QWidget)

    class TvTweaksWindow(QWidget):
        """Optimise the TV: what this TV is, a red warning, the offered packages grouped by risk
        (nothing ticked, the expert group folded), "Disable selected" (asks first) and "Restore all".
        All ADB work runs on State.bg."""

        def __init__(self, state):
            super().__init__(None, Qt.WindowType.Window)
            F, T = _F, _F.T
            self.state = state
            self.det: Detection | None = None
            self.busy = False
            self._rows: dict[str, tuple] = {}          # pkg → (checkbox, state label)
            self.again_btn = None
            self.anim_box = None
            _F.window_base(self, _tr("FlingPort — оптимизация ТВ"))
            _F.fit_window(self, 620, 700, 540)
            outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
            area = QScrollArea(); area.setWidgetResizable(True)
            area.setFrameShape(QFrame.Shape.NoFrame)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            body = QWidget(); body.setObjectName("tweaksBody")
            area.setStyleSheet(f"QScrollArea,QWidget#tweaksBody{{background:{F.Theme.css(T.bg)}}}")
            v = QVBoxLayout(body); v.setContentsMargins(*F.PAGE_MARGINS); v.setSpacing(F.PAGE_SPACING)

            head = QHBoxLayout(); head.setSpacing(10)
            ic = QLabel(); ic.setPixmap(F.line_icon("bolt", 20, T.accent).pixmap(20, 20))
            head.addWidget(ic)
            head.addWidget(F.label("Оптимизация ТВ", 18, weight=QFont.Weight.Bold), 1)
            v.addLayout(head)
            self.dev = F.plain(F.label("", 12, T.fg_a(0.75), QFont.Weight.DemiBold, wrap=True))
            v.addWidget(self.dev)
            self.vend = F.label("", 11, T.fg_a(0.55), wrap=True)
            v.addWidget(self.vend)
            self.dev.hide(); self.vend.hide()            # empty until the TV is read: no gap above the warning

            # the red warning, always on top
            ban = QFrame(); ban.setObjectName("warn")
            ban.setStyleSheet(f"QFrame#warn{{background:{F.Theme.css(_alpha(T.red, 0.13))};"
                              f"border:1.5px solid {F.Theme.css(_alpha(T.red, 0.75))};border-radius:10px}}")
            bl = QHBoxLayout(ban); bl.setContentsMargins(12, 10, 12, 10); bl.setSpacing(10)
            wi = QLabel(); wi.setPixmap(F.line_icon("exclaim", 22, T.red).pixmap(22, 22))
            bl.addWidget(wi, 0, Qt.AlignmentFlag.AlignTop)
            bt = QVBoxLayout(); bt.setSpacing(3)
            bt.addWidget(F.label("Внимание", 13, T.red, QFont.Weight.Bold))
            bt.addWidget(F.label(WARNING, 12, T.red, QFont.Weight.DemiBold, wrap=True))
            bt.addWidget(F.label(DISCLAIMER, 11.5, T.red, wrap=True))
            bt.addWidget(F.label("FlingPort только отключает то, что вы выберете: ничего не удаляет и не стирает "
                                 "данные.",
                                 11, T.fg_a(0.7), wrap=True))
            bl.addLayout(bt, 1)
            v.addWidget(ban)
            self.note = F.label("", 11.5, T.orange, QFont.Weight.DemiBold, wrap=True)
            self.note.hide()
            v.addWidget(self.note)
            self.status = F.plain(F.label("", 11.5, T.fg_a(0.65), wrap=True))
            v.addWidget(self.status)
            self.groups = QVBoxLayout(); self.groups.setSpacing(10)
            v.addLayout(self.groups)
            v.addStretch(1)
            area.setWidget(body)
            outer.addWidget(area, 1)

            # footer: result, then the buttons (outside the scroll)
            foot = QFrame(); foot.setObjectName("foot")
            foot.setStyleSheet(f"QFrame#foot{{background:{F.Theme.css(T.fg_a(0.04))};"
                               f"border-top:1px solid {F.Theme.css(T.fg_a(0.1))}}}")
            fl = QVBoxLayout(foot); fl.setContentsMargins(18, 10, 18, 12); fl.setSpacing(8)
            self.summary = F.plain(F.label("", 11.5, T.fg_a(0.8), wrap=True))
            self.summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.summary.hide()
            fl.addWidget(self.summary)
            row = _F.SMALL.Flow(8)                       # 1024×600 at 200 %: the red button goes on the next line, whole
            self.check_btn = self._button("Проверить", "refresh", lambda: self.refresh(force=True))
            self.restore_btn = self._button("Вернуть всё", "refresh", self.restore_all)
            self.apply_btn = self._button("Отключить выбранное", "xmark", self.apply, danger=True)
            row.addWidget(self.check_btn); row.addStretch()
            row.addWidget(self.restore_btn); row.addWidget(self.apply_btn)
            fl.addLayout(row)
            outer.addWidget(foot)
            self._sync_buttons()

        def _button(self, text, icon, on, danger=False):
            F, T = _F, _F.T
            b = QPushButton(); b.setText(_tr(text))
            b.setFixedHeight(F.BTN_H); b.setFont(F.font(12, QFont.Weight.DemiBold))
            F.lead_icon(b, F.line_icon(icon, 14, QColor_white() if danger else T.fg_a(0.8)), 14)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            if danger:
                b.setStyleSheet(f"QPushButton{{border:none;border-radius:{F.BTN_R}px;padding:0 16px;"
                                f"background:{F.Theme.css(T.red_fill)};color:white}}"
                                f"QPushButton:hover{{background:{F.Theme.css(_alpha(T.red_fill, 0.85))}}}"
                                f"QPushButton:pressed{{background:{F.Theme.css(_alpha(T.red_fill, 0.7))}}}"
                                f"QPushButton:disabled{{background:{F.Theme.css(_alpha(T.red_fill, 0.3))}}}")
            else:
                b.setStyleSheet(F.secondary_css())
            b.clicked.connect(on)
            return b

        def _badge(self, risk):
            F = _F
            c = _risk_color(risk)
            b = F.label(RISK_WORD[risk], 10.5, c, QFont.Weight.DemiBold)
            b.setStyleSheet(f"color:{F.Theme.css(c)};background:{F.Theme.css(_alpha(c, 0.14))};"
                            "border-radius:4px;padding:1px 6px")
            return b

        def _row(self, o: Offer, mine: bool):
            F, T = _F, _F.T
            t = o.tweak
            fr = QFrame(); fr.setObjectName("row")
            fr.setStyleSheet(f"QFrame#row{{background:{F.Theme.css(T.fg_a(0.035))};border-radius:8px}}")
            h = QHBoxLayout(fr); h.setContentsMargins(10, 8, 10, 8); h.setSpacing(10)
            cb = QCheckBox(); cb.setChecked(False)              # nothing is ever ticked for you
            cb.setCursor(Qt.CursorShape.PointingHandCursor)
            cb.setEnabled(not o.disabled)
            cb.toggled.connect(self._sync_buttons)
            h.addWidget(cb, 0, Qt.AlignmentFlag.AlignTop)
            col = QVBoxLayout(); col.setSpacing(2)
            top = QHBoxLayout(); top.setSpacing(8)
            top.addWidget(F.plain(F.label(t.name, 12.5, T.fg, QFont.Weight.DemiBold)))
            top.addWidget(self._badge(t.risk))
            top.addStretch(1)
            st = F.plain(F.label("", 11, T.fg_a(0.55), QFont.Weight.DemiBold))
            if o.disabled:
                st.setText(_tr("отключено FlingPort") if mine else _tr("уже отключено"))
                st.setStyleSheet(f"color:{F.Theme.css(T.green if mine else T.fg_a(0.7))};background:transparent")
            top.addWidget(st)
            col.addLayout(top)
            pk = F.plain(QLabel(o.pkg + (" · " + _tr("отключают на {n} ТВ").format(n=t.tvs) if t.tvs else ""))); pk.setFont(F.font(10.5, mono=True))
            pk.setStyleSheet(f"color:{F.Theme.css(T.fg_a(0.7))};background:transparent")
            pk.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            col.addWidget(pk)
            col.addWidget(F.plain(F.label(t.desc(_en()), 11.5, T.fg_a(0.78), wrap=True)))
            src = F.label(_src_html(t), 10.5, T.fg_a(0.5), wrap=True)
            src.setTextFormat(Qt.TextFormat.RichText)
            src.setOpenExternalLinks(True)
            col.addWidget(src)
            h.addLayout(col, 1)
            self._rows[o.pkg] = (cb, st)
            return fr

        def _head_button(self, text, c):
            F = _F
            b = QToolButton(); b.setText(_tr(text))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(F.font(11.5, QFont.Weight.DemiBold))
            b.setStyleSheet(f"QToolButton{{border:1px solid {F.Theme.css(_alpha(c, 0.6))};border-radius:6px;"
                            f"padding:2px 10px;color:{F.Theme.css(c)};background:transparent}}")
            return b

        def _back_group(self, pkgs):
            """After a firmware update: what is on again, and one button to switch it off again."""
            F, T = _F, _F.T
            box = QFrame(); box.setObjectName("back")
            box.setStyleSheet(f"QFrame#back{{background:{F.Theme.css(_alpha(T.orange, 0.12))};border-radius:8px}}")
            h = QHBoxLayout(box); h.setContentsMargins(12, 8, 10, 8); h.setSpacing(10)
            names = ", ".join(self.det.offer(p).tweak.name for p in pkgs)
            h.addWidget(F.plain(F.label(_tr("ТВ включил обратно: {names}").format(names=names), 12, T.fg,
                                        QFont.Weight.DemiBold, wrap=True)), 1)
            self.again_btn = self._button("Отключить снова", "xmark", lambda: self.apply(only=pkgs))
            h.addWidget(self.again_btn, 0, Qt.AlignmentFlag.AlignVCenter)
            return box

        def _group(self, risk, offers, mine):
            F, T = _F, _F.T
            box = QWidget(); gl = QVBoxLayout(box); gl.setContentsMargins(0, 4, 0, 0); gl.setSpacing(6)
            head = QHBoxLayout(); head.setSpacing(8)
            c = _risk_color(risk)
            head.addWidget(F.label(f"{_tr(RISK_WORD[risk])} · {len(offers)}", 14, c, QFont.Weight.Bold))
            head.addStretch(1)
            content = QWidget(); cl = QVBoxLayout(content); cl.setContentsMargins(0, 0, 0, 0); cl.setSpacing(6)
            cl.addWidget(F.label(RISK_HINT[risk], 11, c if risk == EXPERT else T.fg_a(0.55), wrap=True))
            for o in offers:
                cl.addWidget(self._row(o, o.pkg in mine))
            if risk == SAFE and any(not o.disabled for o in offers):     # the whole safe group with one press, as on Android
                every = self._head_button("Все", c)
                every.setAccessibleName(_tr("Безопасно") + ": " + _tr("Все"))

                def tick(_=False, pkgs=tuple(o.pkg for o in offers)):
                    boxes = [self._rows[p][0] for p in pkgs if self._rows[p][0].isEnabled()]
                    want = not all(b.isChecked() for b in boxes)
                    for b in boxes:
                        b.setChecked(want)
                every.clicked.connect(tick)
                head.addWidget(every)
            if risk == EXPERT:                                   # folded and red
                tog = self._head_button("Показать", c)
                content.hide()

                def flip(_=False, w=content, b=tog):
                    w.setVisible(not w.isVisible())
                    b.setText(_tr("Скрыть") if w.isVisible() else _tr("Показать"))
                tog.clicked.connect(flip)
                head.addWidget(tog)
            gl.addLayout(head)
            gl.addWidget(content)
            return box

        def _anim_group(self, det: Detection, saved: dict):
            F, T = _F, _F.T
            box = QFrame(); box.setObjectName("anim")
            box.setStyleSheet(f"QFrame#anim{{background:{F.Theme.css(T.fg_a(0.035))};border-radius:8px}}")
            h = QHBoxLayout(box); h.setContentsMargins(10, 8, 10, 8); h.setSpacing(10)
            cb = QCheckBox(); cb.setChecked(False); cb.toggled.connect(self._sync_buttons)
            fast = all(det.anim.get(k) == ANIM_FAST for k in ANIM_KEYS)
            cb.setEnabled(not fast)
            h.addWidget(cb, 0, Qt.AlignmentFlag.AlignTop)
            col = QVBoxLayout(); col.setSpacing(2)
            top = QHBoxLayout(); top.setSpacing(8)
            top.addWidget(F.label("Анимации быстрее (×0,5)", 12.5, T.fg, QFont.Weight.DemiBold))
            top.addWidget(self._badge(SAFE)); top.addStretch(1)
            if fast:
                top.addWidget(F.label("изменено FlingPort" if saved else "уже 0,5", 11,
                                      T.green if saved else T.fg_a(0.5), QFont.Weight.DemiBold))
            col.addLayout(top)
            now = ", ".join(f"{ANIM_WORD[k][_en()]} {det.anim.get(k) if det.anim.get(k) != 'null' else '1'}"
                            for k in ANIM_KEYS)
            col.addWidget(F.label(_tr("Окна, переходы и анимации интерфейса в два раза короче. Сейчас: ") + now + _tr(". Прежние значения FlingPort запомнит и "
                                      "вернёт кнопкой «Вернуть всё»."), 11.5, T.fg_a(0.78), wrap=True))
            src = F.label(_src_html(Tweak("", "android", SAFE, "", "", "", ("devopts", "atvdt"))), 10.5,
                          T.fg_a(0.5), wrap=True)
            src.setTextFormat(Qt.TextFormat.RichText); src.setOpenExternalLinks(True)
            col.addWidget(src)
            h.addLayout(col, 1)
            self.anim_box = cb
            return box

        def _mine(self) -> set:
            return set(rec_pkgs(self.state.conf, self.det.key)) if self.det and self.det.key else set()

        def _selected(self) -> list[str]:
            return [p for p, (cb, _st) in self._rows.items() if cb.isChecked() and cb.isEnabled()]

        def _sync_buttons(self, *_):
            n = len(self._selected()) + (1 if self.anim_box is not None and self.anim_box.isChecked() else 0)
            mine = len(self._mine()) + (1 if self.det and rec_anim(self.state.conf, self.det.key) else 0)
            self.apply_btn.setText(_tr("Отключить выбранное") + (f" ({n})" if n else ""))
            self.restore_btn.setText(_tr("Вернуть всё") + (f" ({mine})" if mine else ""))
            self.apply_btn.setEnabled(bool(n) and not self.busy)
            self.restore_btn.setEnabled(bool(mine) and not self.busy)
            self.check_btn.setEnabled(not self.busy)
            if self.again_btn is not None:
                self.again_btn.setEnabled(not self.busy)

        def _say(self, text: str, color=None):
            T = _F.T
            self.status.setText(_tr(text))
            self.status.setStyleSheet(f"color:{_F.Theme.css(color or T.fg_a(0.7))};background:transparent")

        def _result(self, text: str, color=None):
            T = _F.T
            self.summary.setText(text)
            self.summary.setStyleSheet(f"color:{_F.Theme.css(color or T.fg_a(0.8))};background:transparent")
            self.summary.setVisible(bool(text))

        def showEvent(self, e):
            # Looking is read-only, and only over a link that already works (never a fresh connect)
            if self.det is None and not self.busy:
                self.refresh(force=False)
            super().showEvent(e)

        def refresh(self, force: bool = True):
            s = self.state
            ip = s.ip
            if self.busy:
                return
            if not ip:
                self._say("ТВ не выбран. Нажмите «Найти ТВ» в панели.", _F.T.orange)
                return
            if not force and not s.adb_ok():
                self._say("ADB не подключён. Откройте «Подключение…» → шаг 3, затем нажмите «Проверить».", _F.T.orange)
                return
            self.busy = True
            self._sync_buttons()
            self._say("Смотрю, что установлено на ТВ…")

            def work():
                err = ADB_READY(ip)
                if err:
                    return err
                return detect(lambda a, t: ADB(ip, a, t), ip)

            def done(r, e):
                self.busy = False
                if e or isinstance(r, str) or r is None:
                    self._say(str(r or e or "ТВ не ответил"), _F.T.red)
                elif r.error:
                    self._say(_tr("ТВ не ответил: ") + r.error, _F.T.red)
                else:
                    self.det = r
                    self._render()
                self._sync_buttons()
            s.bg(work, done)

        def _render(self):
            F, T = _F, _F.T
            det = self.det
            while self.groups.count():
                it = self.groups.takeAt(0)
                if it.widget():
                    it.widget().hide()
                    it.widget().deleteLater()
            self._rows.clear()
            self.anim_box = self.again_btn = None
            android = det.props.get("android")
            self.dev.setText(" · ".join(x for x in (det.title or _tr("Неизвестный ТВ"),
                                                    f"Android {android}" if android else "",
                                                    det.props.get("device", "")) if x))
            self.vend.setText(_tr("Профили: ") + ", ".join(_tr(VENDORS[v]["title"]) for v in det.vendors))
            self.dev.show(); self.vend.setVisible(bool(det.vendors))
            notes = []
            if det.fire_os:
                notes.append(_tr("Это Fire OS (Amazon), а не Google TV. Часть служб Amazon защищена и не "
                                 "отключится, а обновление Fire OS может включить отключённое обратно."))
            back = came_back(det, self._mine())
            if not back:
                notes.append(_tr("После обновления прошивки ТВ может включить приложения обратно — отключите их снова."))
            self.note.setText("\n".join(notes))
            self.note.setVisible(bool(notes))
            mine = self._mine()
            by = {r: [o for o in det.offers if o.tweak.risk == r] for r in RISKS}
            on = sum(1 for o in det.offers if not o.disabled)
            if det.offers:
                self._say(_tr("Найдено: {n}, включено: {on}. Отметьте, что отключить.")
                          .format(n=len(det.offers), on=on))
            else:
                self._say("На этом ТВ нет приложений из списков FlingPort — чистить нечего.")
            if back:
                self.groups.addWidget(self._back_group(back))
            for r in RISKS:
                if by[r]:
                    self.groups.addWidget(self._group(r, by[r], mine))
            head = F.label("Ускорение интерфейса", 14, T.fg, QFont.Weight.Bold)
            head.setContentsMargins(0, 4, 0, 0)
            self.groups.addWidget(head)
            self.groups.addWidget(self._anim_group(det, rec_anim(self.state.conf, det.key)))
            self._sync_buttons()

        def _same_tv(self) -> bool:
            if not self.det or self.det.ip != self.state.ip:
                self._say("Выбран другой телевизор — нажмите «Проверить».", _F.T.orange)
                return False
            return True

        def apply(self, _checked=False, only=None):
            """Switch off what is ticked, or just `only` (what the TV turned back on). Asks first either way."""
            if self.busy or not self._same_tv():
                return
            det = self.det
            pkgs = self._selected() if only is None else list(only)
            anim = only is None and self.anim_box is not None and self.anim_box.isChecked() and self.anim_box.isEnabled()
            if not pkgs and not anim:
                self._say("Ничего не выбрано.")
                return
            lines = [f"• {det.offer(p).tweak.name} — {p}" for p in pkgs]
            if anim:
                lines.append("• " + _tr("Анимации быстрее (×0,5)"))
            shown = lines[:25] + ([_tr("…и ещё {n}").format(n=len(lines) - 25)] if len(lines) > 25 else [])
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle("FlingPort")
            box.setText(_tr("Отключить на «{tv}»: {n}?").format(tv=det.title, n=len(lines)))
            box.setInformativeText(_tr(WARNING) + "\n" + _tr(DISCLAIMER) + "\n\n" + "\n".join(shown))
            go = box.addButton(_tr("Отключить"), QMessageBox.ButtonRole.DestructiveRole)
            cancel = box.addButton(_tr("Отмена"), QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(cancel)
            box.exec()
            if box.clickedButton() is not go:
                return
            conf = self.state.conf
            had, had_anim = rec_pkgs(conf, det.key), rec_anim(conf, det.key)   # from an earlier try: may be changed already
            rec_add(conf, det, pkgs)                       # noted first: a crash halfway is still undoable
            if anim:
                rec_anim_save(conf, det)
            _F.save_conf(conf)
            for p in pkgs:
                self._rows[p][1].setText(_tr("ждёт…"))
            self.busy = True
            self._sync_buttons()
            self._result("")
            ip, total = det.ip, len(pkgs)
            run = lambda a, t: ADB(ip, a, t)
            emit = self.state.bridge.call.emit

            def work():
                err = ADB_READY(ip)
                if err:
                    return {"error": err}
                res = []
                for i, p in enumerate(pkgs, 1):
                    emit(lambda i=i, p=p: self._say(_tr("Отключаю {i} из {n}: {pkg}…").format(i=i, n=total, pkg=p)))
                    r = disable(run, det, p)
                    res.append(r)
                    emit(lambda r=r: self._row_state(r, "✓ отключено", "✗ не вышло"))
                anim_res = anim_apply(run) if anim else []
                return {"res": res, "anim": anim_res, "det": detect(run, ip)}

            def done(r, e):
                self.busy = False
                if e or not r or r.get("error"):
                    if r and r.get("error"):            # nothing ran: forget what was noted now
                        rec_drop(conf, det.key, [p for p in pkgs if p not in had])
                        if anim and not had_anim:
                            rec_anim_clear(conf, det.key)
                        _F.save_conf(conf)
                    self._say(str((r or {}).get("error") or e or "ТВ не ответил"), _F.T.red)
                    self._sync_buttons()
                    return
                new = r["det"]
                off = new.disabled if not new.error else set()
                for x in r["res"]:                       # "disabled", yet on in the TV's own list a moment later
                    if x.ok and new.said_disabled and not new.error and x.pkg not in off:
                        x.ok, x.msg = False, _tr("ТВ сразу включил обратно")
                failed = [x for x in r["res"] if not x.ok and x.pkg not in off]
                rec_drop(conf, det.key, stayed_on(r["res"], new, had))
                if anim and anim_untouched(r["anim"], new, rec_anim(conf, det.key)):
                    rec_anim_clear(conf, det.key)
                _F.save_conf(conf)
                ok_n = len(r["res"]) - len(failed)
                text = _tr("Отключено: {ok} из {n}.").format(ok=ok_n, n=len(r["res"]))
                if anim:
                    text += " " + (_tr("Анимации: 0,5.") if all(x.ok for x in r["anim"])
                                   else _tr("Анимации: не вышло."))
                if failed:
                    text += "\n" + _tr("Не вышло:") + "\n" + "\n".join(f"✗ {x.pkg} — {x.msg or '?'}" for x in failed)
                text += "\n" + _tr("Если что-то работает не так — нажмите «Вернуть всё».")
                self._result(text, _F.T.red if failed else _F.T.green)
                if not new.error:
                    self.det = new
                    self._render()
                self._say("Готово." if not failed else "Получилось не всё — подробности ниже.",
                          _F.T.orange if failed else None)
                self._sync_buttons()
            self.state.bg(work, done)

        def _row_state(self, r: Result, ok_word: str, bad_word: str):
            row = self._rows.get(r.pkg)
            if not row:
                return
            T = _F.T
            row[1].setText(_tr(ok_word if r.ok else bad_word))
            row[1].setStyleSheet(f"color:{_F.Theme.css(T.green if r.ok else T.red)};background:transparent")

        def restore_all(self):
            if self.busy or not self._same_tv():
                return
            det, conf = self.det, self.state.conf
            pkgs = rec_pkgs(conf, det.key)
            saved = rec_anim(conf, det.key)
            if not pkgs and not saved:
                self._say("FlingPort ничего не менял на этом ТВ.")
                return
            n = len(pkgs) + (1 if saved else 0)
            if not _F.ask(self, _tr("Включить обратно всё, что FlingPort изменил на «{tv}» ({n})?")
                          .format(tv=det.title, n=n), "Вернуть всё", risky=False):
                return
            for p in pkgs:
                if p in self._rows:
                    self._rows[p][1].setText(_tr("ждёт…"))
            self.busy = True
            self._sync_buttons()
            self._result("")
            ip = det.ip
            run = lambda a, t: ADB(ip, a, t)
            emit = self.state.bridge.call.emit

            def work():
                err = ADB_READY(ip)
                if err:
                    return {"error": err}
                res = []
                for i, p in enumerate(pkgs, 1):
                    emit(lambda i=i, p=p: self._say(_tr("Включаю {i} из {n}: {pkg}…").format(i=i, n=len(pkgs), pkg=p)))
                    r = enable(run, p)
                    res.append(r)
                    emit(lambda r=r: self._row_state(r, "✓ включено", "✗ не вышло"))
                anim_res = anim_restore(run, saved) if saved else []
                return {"res": res, "anim": anim_res, "det": detect(run, ip)}

            def done(r, e):
                self.busy = False
                if e or not r or r.get("error"):
                    self._say(str((r or {}).get("error") or e or "ТВ не ответил"), _F.T.red)
                    self._sync_buttons()
                    return
                failed = [x for x in r["res"] if not x.ok]
                rec_drop(conf, det.key, [x.pkg for x in r["res"] if x.ok])
                anim_ok = bool(r["anim"]) and all(x.ok for x in r["anim"])
                if anim_ok:
                    rec_anim_clear(conf, det.key)
                _F.save_conf(conf)
                text = _tr("Включено обратно: {ok} из {n}.").format(ok=len(r["res"]) - len(failed), n=len(r["res"]))
                if saved:
                    text += " " + (_tr("Анимации: как было.") if anim_ok else _tr("Анимации: не вышло."))
                if failed:
                    text += "\n" + _tr("Не вышло:") + "\n" + "\n".join(f"✗ {x.pkg} — {x.msg or '?'}" for x in failed)
                bad = failed or (saved and not anim_ok)
                self._result(text, _F.T.red if bad else _F.T.green)
                if not r["det"].error:
                    self.det = r["det"]
                    self._render()
                self._say("Готово.")
                self._sync_buttons()
            self.state.bg(work, done)

    return TvTweaksWindow


def _alpha(c, a: float):
    from PyQt6.QtGui import QColor
    c = QColor(c); c.setAlphaF(a)
    return c


def QColor_white():
    from PyQt6.QtGui import QColor
    return QColor("white")


_WINDOW: list = []
_CLASS: list = []


def window_class():
    if not _CLASS:
        _CLASS.append(_make_window_class())
    return _CLASS[0]


def open_window(state):
    """Open (or raise) the one "Optimise TV" window. Opening only looks; nothing changes until
    the user ticks something and confirms."""
    if not _WINDOW:
        _WINDOW.append(window_class()(state))
    w = _WINDOW[0]
    _F.present(w)
    return w


if __name__ == "__main__":
    from pathlib import Path
    (Path(__file__).resolve().parent.parent / "android/assets/tv-cleanup.json").write_text(catalogue(), "utf-8", newline="")
