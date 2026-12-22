# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Built-in "How to use" guide. Shown by `fling help`, the panel's "?" and the tray menu.

Written by task (connect, cast, remote, LIVE, the agent, away from home), each with a line on how it
works underneath. Button names are the ones on screen: if a label changes in fling_app.py, change it
here too. Linux is the base text; WINDOWS replaces sections by title.
"""
import re

# Each language: list of [section title, body]. Body lines start with "• "; "• [name] " ties a line to
# a part of the section's picture (fling_help_shots: the part is outlined and numbered, the line
# gets the same number).
HELP = {
 "ru": [
  [
   "С чего начать",
   "• FlingPort работает в трее у часов. Наберите `fling` в терминале или откройте его из меню приложений.\n"
   "• Точка на значке показывает связь: зелёная — ТВ на связи, красная — ТВ не отвечает, без точки — ещё не проверено. Пока идёт трансляция, значок движется.\n"
   "• Щелчок по значку — панель. Правый щелчок — меню: сверху три быстрые кнопки (питание ТВ, пауза, без звука), ниже отправка видео, файлы и настройки.\n"
   "• [tabs] «Пульт» и «● LIVE»: пульт или экран ТВ на компьютере.\n"
   "• [remote] Пульт: стрелки, OK, громкость.\n"
   "• [apps] Плитки открывают приложения ТВ.\n"
   "• [send] Отправка на ТВ: вкладка браузера, ссылка, файлы.\n"
   "• [setup] «Подключение…» — три шага. В первый раз начните отсюда.\n"
   "• [tv] Выбранный ТВ и связь с ним. «Выбрать ТВ» — другой ТВ.\n"
   "• [side] Кнопка с двумя окнами открывает и прячет второе окно: отправка на ТВ, что играет и виджеты. Точка на ней — на ТВ что-то играет.\n"
   "• «Меню» вверху панели — настройки, каталог приложений и эта справка. Внизу справки — «Пройти знакомство снова»."
  ],
  [
   "Подключить телевизор",
   "• «Подключение…» — три шага. У каждого видно состояние: «Готово», «Идёт…», «Ждёт вас» (написано, что нажать на ТВ) или «Не вышло» (кнопка повторит).\n"
   "• [step1] Телевизор в сети. FlingPort сам ищет Android TV, Google TV, Chromecast, Samsung, LG, Roku и другие. Не нашёлся — «Выбрать ТВ» → «+» (адрес — в настройках сети ТВ).\n"
   "• [step2] Пульт. ТВ покажет код из 6 знаков — наберите его. Samsung и LG вместо кода спрашивают разрешение на своём экране.\n"
   "• [step3] Отладка (ADB) — для Android TV. Даёт настоящее «что играет», LIVE, снимки экрана, установку приложений и Fling Agent. На ТВ: Настройки → Система → Об устройстве → 7 раз нажмите «Сборка», затем в «Для разработчиков» включите «Отладка по USB». Когда ТВ спросит — «Разрешить», лучше с галочкой «Всегда»."
  ],
  [
   "Отправить видео на ТВ",
   "• [cast] «Отправить эту вкладку» — то, что открыто в браузере. Из любой программы — Meta+Shift+C.\n"
   "• [clip] «Отправить скопированную ссылку» — YouTube, прямые файлы (mp4, mkv, mp3, m3u8) и большинство видеосайтов.\n"
   "• [files] Файлы и папки с компьютера: перетащите их на панель или нажмите «Отправить файлы…». Видео, музыка и фото играют по очереди, APK устанавливается.\n"
   "• Netflix, Кинопоиск и похожие так не отправить — их видео защищено. Откройте приложение плиткой и управляйте пультом."
  ],
  [
   "Пульт",
   "• [power] Питание ТВ. Спящий ТВ FlingPort будит по сети.\n"
   "• [pad] Стрелки, OK, «Назад», «Домой». Режимы: «Стрелки», «Мышь», «Цифры», «Медиа». Пока панель открыта, работают и клавиши клавиатуры; колёсико мыши над панелью листает меню ТВ.\n"
   "• «Мышь»: щелчок по полю отдаёт мышь компьютера телевизору — на ТВ появляется курсор, левая кнопка щёлкает, правая — «Назад», колёсико прокручивает. Alt или Esc — вернуть мышь. Нужна отладка (шаг 3).\n"
   "• [vol] Громкость ТВ.\n"
   "• [apps] Плитки открывают приложения ТВ, со значками самого ТВ. «+» — добавить плитку.\n"
   "• [kb] «Ввести текст» печатает на ТВ на любом языке, микрофон — голосовой поиск."
  ],
  [
   "LIVE — экран ТВ на компьютере",
   "• [tabs] Вкладка «● LIVE» вверху панели открывает экран ТВ в отдельном окне. Видео идёт через scrcpy, "
   "FlingPort скачает его сам. Нужна отладка (шаг 3).\n"
   "• Мышь: щёлкните по картинке, и мышью управляется ТВ. Левый Alt возвращает её компьютеру.\n"
   "• Клавиатура, пока окно активно, печатает на ТВ; стрелки и Enter работают как на пульте.\n"
   "• Звук остаётся на телевизоре.\n"
   "• Видео YouTube и Netflix может быть чёрным — защита от записи; меню видно."
  ],
  [
   "Fling Agent на телевизоре",
   "• [agent] Приложение FlingPort на ТВ (app.fling.tv). Устанавливается из панели: строка «Fling Agent» под приложениями → «Установить». "
   "Если Play Protect на ТВ попросит подтвердить — нажмите «Установить».\n"
   "• Держит ТВ на связи во сне и возвращает нужные настройки, если прошивка их сбросит.\n"
   "• Следит за местом, памятью, нагревом, Wi‑Fi и отладкой. Проблема — уведомление на ТВ; то же видно "
   "в FlingPort: «Настройки → Пульт».\n"
   "• Рисует точный курсор в LIVE и замеряет отклик."
  ],
  [
   "Приставка в телевизоре",
   "• Если Android-приставка (Mi TV Stick и т. п.) вставлена в телевизор, громкость есть у обоих: "
   "у телевизора (0–100, по сети) и у приставки.\n"
   "• FlingPort настраивает HDMI‑CEC на приставке: она просыпается — включается ТВ, засыпает — ТВ гаснет.\n"
   "• Samsung громкость по HDMI не принимает — FlingPort ставит её по сети; большой шаг занимает пару секунд."
  ],
  [
   "Вне дома",
   "• «Настройки → Удалённый доступ», режимы:\n"
   "  - «Через этот компьютер» — Tailscale только на компьютере и телефоне. Компьютер дома открывает "
   "путь к ТВ, но только для устройств вашей сети Tailscale. Компьютер должен быть включён — пока шлюз "
   "работает, FlingPort не даёт ему уснуть.\n"
   "  - «Напрямую к ТВ» — Tailscale на самом телевизоре, компьютер не нужен.\n"
   "• Под режимом — шаги. Они отмечаются сами и подсказывают, чего не хватает."
  ],
  [
   "Bluetooth-пульт",
   "• «Подключить как Bluetooth-пульт…» — когда пульт не связать. На ТВ: Настройки → Пульты и "
   "аксессуары → Добавить аксессуар → «FlingPort Remote».\n"
   "• Окно сопряжения открыто 3 минуты. По Bluetooth печатаются только латиница и цифры."
  ],
  [
   "Настройки и команды",
   "• «Меню» → «Настройки»: «Оформление», «Вид панели», «Мини-приложения», «Основные», «Пульт», «Ключи», «Трансляция», «Удалённый доступ», «О программе».\n"
   "• «Инструменты…» в меню значка: adb и scrcpy, а во вкладке «Каталог» — VLC, Kodi, Tailscale и "
   "другие приложения для ТВ из официальных источников.\n"
   "• Команды:\n"
   "  - `fling` — панель, `fling setup` — подключение ТВ\n"
   "  - `fling cast-tab` / `fling clip` — отправить вкладку / ссылку из буфера\n"
   "  - `fling send файл…`, `fling play файл|папка|ссылка…`, `fling next` / `fling prev`\n"
   "  - `fling screen` — LIVE, `fling screenshot` — снимок экрана ТВ\n"
   "  - `fling tv-on` / `fling tv-off` — включить / выключить ТВ\n"
   "  - `fling gateway on|off|status` — шлюз к ТВ\n"
   "  - `fling adb` — ADB-консоль, `fling log` — журнал, `fling quit` — выход"
  ],
  [
   "Если что-то не так",
   "• ТВ не находится — компьютер и ТВ в одной сети? Иначе «Выбрать ТВ» → «+».\n"
   "• Пульт не слушается — «Связать» ещё раз; код на экране ТВ.\n"
   "• Нет LIVE, снимков, «что играет» — не включена отладка (шаг 3) или ТВ её не разрешил.\n"
   "• YouTube в LIVE: официальное приложение даёт чёрный экран (DRM). Свяжите YouTube по коду — FlingPort покажет тот же ролик в окне. По умолчанию звук на ТВ; «Из компьютера» — звук тоже здесь. Netflix и др. по-прежнему только пульт.\n"
   "• «Отчёт для разработчика…» в меню значка собирает всё нужное в один файл.\n"
   "• Журнал: `~/.cache/fling/app.log`."
  ]
 ],
 "en": [
  [
   "Getting started",
   "• FlingPort runs in the tray by the clock. Type `fling` in a terminal or open it from the app menu.\n"
   "• The dot on the icon shows the link: green — the TV is reachable, red — it isn't responding, no dot — not checked yet. While something is cast, the icon moves.\n"
   "• Click the icon for the panel. Right-click for the menu: three quick keys on top (TV power, pause, mute), then casting, files and settings.\n"
   "• [tabs] “Remote” and “● LIVE”: the remote, or the TV's screen on the computer.\n"
   "• [remote] The remote: arrows, OK, volume.\n"
   "• [apps] Tiles open the TV's apps.\n"
   "• [send] Casting: the browser tab, a link, files.\n"
   "• [setup] “Connection…” — three steps. Start here the first time.\n"
   "• [tv] The chosen TV and its link. “Select TV” picks another one.\n"
   "• [side] The two-windows button shows and hides the second window: casting, what plays and widgets. A dot on it: something is playing on the TV.\n"
   "• “Menu” at the top of the panel holds Settings, the app catalog and this guide. At the bottom of this guide: “Take the tour again”."
  ],
  [
   "Connect your TV",
   "• “Connection…” has three steps, each showing where it stands: “Done”, “Working…”, “Needs you” (it says what to press on the TV) or “Failed” (its button tries again).\n"
   "• [step1] The TV on the network. FlingPort finds Android TV, Google TV, Chromecast, Samsung, LG, Roku and others. Not found? “Select TV” → “+” (the address is in the TV's network settings).\n"
   "• [step2] The remote. The TV shows a 6-character code — type it. Samsung and LG ask for permission on their own screen instead.\n"
   "• [step3] Debugging (ADB), for Android TV. It brings the real “now playing”, LIVE, screenshots, app installs and Fling Agent. On the TV: Settings → System → About → press “Build” 7 times, then turn on “USB debugging” in Developer options. When the TV asks, “Allow”, ideally with “Always”."
  ],
  [
   "Cast video to TV",
   "• [cast] “Cast this tab” sends what's open in the browser. From any app: Meta+Shift+C.\n"
   "• [clip] “Cast copied link” — YouTube, direct files (mp4, mkv, mp3, m3u8) and most video sites.\n"
   "• [files] Files and folders from the computer: drag them onto the panel, or press “Send files…”. Videos, music and photos play one after another, an APK installs.\n"
   "• Netflix and the like can't go this way — their video is protected. Open the app with its tile and use the remote."
  ],
  [
   "Remote",
   "• [power] TV power. FlingPort wakes a sleeping TV over the network.\n"
   "• [pad] Arrows, OK, “Back”, “Home”. Modes: “Arrows”, “Mouse”, “Numbers”, “Media”. While the panel is open, the keyboard's keys work too; the mouse wheel over the panel moves through the TV's menus.\n"
   "• “Mouse”: a click on the pad hands the computer's mouse to the TV — a pointer shows there, the left button clicks, the right one is “Back”, the wheel scrolls. Alt or Esc gives the mouse back. Needs debugging (step 3).\n"
   "• [vol] The TV's volume.\n"
   "• [apps] Tiles open the TV's apps, with the TV's own icons. “+” adds a tile.\n"
   "• [kb] “Type text” types on the TV in any language; the mic is voice search."
  ],
  [
   "LIVE — the TV's screen on the computer",
   "• [tabs] The “● LIVE” tab at the top of the panel opens the TV's screen in a window of its own. The video comes "
   "through scrcpy; FlingPort downloads it. Needs debugging (step 3).\n"
   "• Mouse: click the picture and the mouse controls the TV. The left Alt key gives it back to the computer.\n"
   "• The keyboard types on the TV while the window is active; the arrows and Enter work as on the remote.\n"
   "• The sound stays on the TV.\n"
   "• YouTube and Netflix video may be black — copy protection; menus show."
  ],
  [
   "Fling Agent",
   "• [agent] The FlingPort app on the TV (app.fling.tv). Installed from the panel: the “Fling Agent” row under "
   "the apps → “Install”. Play Protect on the TV may ask to confirm — press “Install”.\n"
   "• Keeps the TV reachable while it sleeps and puts the needed settings back if the firmware resets them.\n"
   "• Watches storage, memory, heat, Wi‑Fi and debugging. A problem means a notification on the TV; "
   "FlingPort shows the same in “Settings → Remote”.\n"
   "• Draws the exact cursor in LIVE and measures the response time."
  ],
  [
   "A box in a TV",
   "• When an Android box (Mi TV Stick and the like) is plugged into a TV, both have a volume: the "
   "TV's (0–100, over the network) and the box's.\n"
   "• FlingPort sets the box's HDMI‑CEC: the box wakes — the TV turns on; the box sleeps — the TV goes off.\n"
   "• A Samsung ignores volume over HDMI, so FlingPort sets it over the network; a big step takes a couple of seconds."
  ],
  [
   "Away from home",
   "• “Settings → Remote access”, the modes:\n"
   "  - “Through this computer”: Tailscale only on the computer and the phone. The computer at home "
   "opens the way to the TV, only for devices in your tailnet. It has to stay on — while the gateway "
   "serves, FlingPort keeps it from sleeping.\n"
   "  - “Directly to the TV”: Tailscale on the TV itself, no computer needed.\n"
   "• Under the mode: steps. They tick themselves and show what is missing."
  ],
  [
   "Bluetooth remote",
   "• “Connect as Bluetooth remote…” — when the remote can't be paired. On the TV: Settings → "
   "Remotes & accessories → Add accessory → “FlingPort Remote”.\n"
   "• Pairing stays open 3 minutes. Over Bluetooth only Latin letters and digits type."
  ],
  [
   "Settings and commands",
   "• “Menu” → “Settings”: “Appearance”, “Panel layout”, “Mini apps”, “General”, “Remote”, “Keys”, “Casting”, “Remote access”, “About”.\n"
   "• “Tools…” in the icon menu: adb and scrcpy, and on the “Catalog” tab VLC, Kodi, Tailscale and other "
   "TV apps from official sources.\n"
   "• Commands:\n"
   "  - `fling` — the panel, `fling setup` — Connect TV\n"
   "  - `fling cast-tab` / `fling clip` — cast the tab / the copied link\n"
   "  - `fling send file…`, `fling play file|folder|link…`, `fling next` / `fling prev`\n"
   "  - `fling screen` — LIVE, `fling screenshot` — a TV screenshot\n"
   "  - `fling tv-on` / `fling tv-off` — turn the TV on / off\n"
   "  - `fling gateway on|off|status` — the TV gateway\n"
   "  - `fling adb` — ADB console, `fling log` — the log, `fling quit` — quit"
  ],
  [
   "If something's wrong",
   "• TV not found — are the computer and the TV on the same network? Otherwise “Select TV” → “+”.\n"
   "• The remote doesn't respond — “Pair” again; the code is on the TV's screen.\n"
   "• No LIVE, screenshots or “now playing” — debugging is off (step 3) or the TV didn't allow it.\n"
   "• YouTube in LIVE: the official app goes black (DRM). Link YouTube by code — FlingPort shows the same video in the window. Sound stays on the TV by default; “This computer” plays it here too. Netflix etc. stay remote-only.\n"
   "• “Report for the developer…” in the icon menu puts everything needed in one file.\n"
   "• Log: `~/.cache/fling/app.log`."
  ]
 ],
}


# Windows replaces a section by its title. None drops the section (no Bluetooth remote on Windows).
WINDOWS = {
 "ru": {
  "LIVE — экран ТВ на компьютере":
   "• [tabs] Вкладка «● LIVE» вверху панели. Видео идёт с ТВ (через scrcpy, FlingPort скачает его сам), мышь и "
   "клавиатура управляют ТВ. Нужна отладка (шаг 3).\n"
   "• Мышь: щелчок по картинке нажимает в этом месте, правая кнопка — «Назад», колёсико листает. Клавиатура — "
   "пульт; буквы печатаются, когда на ТВ открыто поле ввода. Рядом — тот же пульт, что в панели.\n"
   "• «Экран и звук» под пультом: где слышно звук, размер окна, курсор на экране ТВ и качество. «Авто» "
   "(1280 px · 60 к/с) само снижается до 960 px · 30 к/с, если сеть не успевает.\n"
   "• В меню качества: отклик — на сколько мс видео в окне отстаёт от ТВ (замеряет Fling Agent), "
   "пинг — только сеть.\n"
   "• «Диагностика LIVE…» в меню качества или `fling live-diagnose`: отклик, пинг, кадры/с, кодек и совет, что улучшить.\n"
   "• Официальный YouTube в LIVE даёт чёрный экран (DRM). Свяжите YouTube по коду — тот же ролик в окне, звук по умолчанию на ТВ. Netflix по-прежнему чёрный; меню видно.",
  "С чего начать":
   "• FlingPort работает в трее у часов. Откройте его из меню Пуск или наберите `fling` в PowerShell.\n"
   "• Значка не видно — нажмите стрелку ^ у часов и перетащите его на панель задач.\n"
   "• Точка на значке показывает связь: зелёная — ТВ на связи, красная — ТВ не отвечает, без точки — ещё не проверено. Пока идёт трансляция, значок движется.\n"
   "• Щелчок по значку — панель. Правый щелчок — меню: сверху три быстрые кнопки (питание ТВ, пауза, без звука), ниже отправка видео, файлы и настройки.\n"
   "• [tabs] «Пульт» и «● LIVE»: пульт или экран ТВ на компьютере.\n"
   "• [remote] Пульт: стрелки, OK, громкость.\n"
   "• [apps] Плитки открывают приложения ТВ.\n"
   "• [send] Отправка на ТВ: вкладка браузера, ссылка, файлы.\n"
   "• [setup] «Подключение…» — три шага. В первый раз начните отсюда.\n"
   "• [tv] Выбранный ТВ и связь с ним. «Выбрать ТВ» — другой ТВ.\n"
   "• [side] Кнопка с двумя окнами открывает и прячет второе окно: отправка на ТВ, что играет и виджеты. Точка на ней — на ТВ что-то играет.\n"
   "• «Меню» вверху панели — настройки, каталог приложений и эта справка. Внизу справки — «Пройти знакомство снова».",
  "Отправить видео на ТВ":
   "• Поставьте расширение FlingPort в браузер (Chrome, Edge, Firefox). Оно сообщает FlingPort, какая вкладка открыта, и продолжает видео на ТВ с того же места.\n"
   "• [cast] «Отправить эту вкладку» в панели или кнопка FlingPort в браузере. Из любой программы — Win+Shift+C (если занято — Ctrl+Alt+Shift+C; в панели написано, какое работает). Сменить: Настройки → Трансляция.\n"
   "• [clip] «Отправить скопированную ссылку» — YouTube, прямые файлы (mp4, mkv, mp3, m3u8) и большинство видеосайтов.\n"
   "• [files] Файлы и папки: перетащите на панель, нажмите «Отправить файлы…» или в Проводнике правый щелчок → «Отправить» → «FlingPort — на ТВ». Видео, музыка и фото играют по очереди, APK устанавливается.\n"
   "• Netflix, Кинопоиск и похожие так не отправить — их видео защищено. Откройте приложение плиткой и управляйте пультом.",
  "Bluetooth-пульт": None,
  "Если что-то не так":
   "• ТВ не находится — компьютер и ТВ в одной сети? При первом запуске Windows спросит про брандмауэр — "
   "разрешите FlingPort в частной сети. Иначе «Выбрать ТВ» → «+».\n"
   "• Пульт не слушается — «Связать» ещё раз; код на экране ТВ.\n"
   "• Нет LIVE, снимков, «что играет» — не включена отладка (шаг 3) или ТВ её не разрешил.\n"
   "• «Отправить эту вкладку» серая — нет расширения или в его окошке не горит зелёная точка.\n"
   "• Микрофон молчит — Параметры → Конфиденциальность и защита → Микрофон → разрешите классическим "
   "приложениям.\n"
   "• YouTube в LIVE: официальное приложение даёт чёрный экран (DRM). Свяжите YouTube по коду — FlingPort покажет тот же ролик в окне. По умолчанию звук на ТВ; «Из компьютера» — звук тоже здесь. Netflix и др. по-прежнему только пульт.\n"
   "• «Отчёт для разработчика…» в меню значка собирает всё нужное в один файл.\n"
   "• Журнал: `%LOCALAPPDATA%\\Fling\\logs\\app.log`.",
 },
 "en": {
  "LIVE — the TV's screen on the computer":
   "• [tabs] The “● LIVE” tab at the top of the panel. The video comes from the TV (via scrcpy; FlingPort downloads "
   "it), the mouse and keyboard control the TV. Needs debugging (step 3).\n"
   "• Mouse: a click on the picture presses there, the right button is Back, the wheel scrolls. The keyboard "
   "is the remote; letters are typed when a text field is open on the TV. Beside it is the same remote as in the panel.\n"
   "• “Screen and sound” under the remote: where the sound plays, window size, the cursor on the TV and quality. "
   "“Auto” (1280 px · 60 fps) steps down to 960 px · 30 fps when the network can't keep up.\n"
   "• In the quality menu: response — how many ms the video in the window is behind the TV (Fling "
   "Agent measures it), ping — the network alone.\n"
   "• “LIVE diagnostics…” in the quality menu or `fling live-diagnose`: response, ping, fps, codec and a tip.\n"
   "• Official YouTube in LIVE goes black (DRM). Link YouTube by code — the same video plays in the window; sound stays on the TV by default. Netflix stays black; menus show.",
  "Getting started":
   "• FlingPort runs in the tray by the clock. Open it from the Start menu or type `fling` in PowerShell.\n"
   "• Can't see the icon? Click the ^ arrow by the clock and drag it onto the taskbar.\n"
   "• The dot on the icon shows the link: green — the TV is reachable, red — it isn't responding, no dot — not checked yet. While something is cast, the icon moves.\n"
   "• Click the icon for the panel. Right-click for the menu: three quick keys on top (TV power, pause, mute), then casting, files and settings.\n"
   "• [tabs] “Remote” and “● LIVE”: the remote, or the TV's screen on the computer.\n"
   "• [remote] The remote: arrows, OK, volume.\n"
   "• [apps] Tiles open the TV's apps.\n"
   "• [send] Casting: the browser tab, a link, files.\n"
   "• [setup] “Connection…” — three steps. Start here the first time.\n"
   "• [tv] The chosen TV and its link. “Select TV” picks another one.\n"
   "• [side] The two-windows button shows and hides the second window: casting, what plays and widgets. A dot on it: something is playing on the TV.\n"
   "• “Menu” at the top of the panel holds Settings, the app catalog and this guide. At the bottom of this guide: “Take the tour again”.",
  "Cast video to TV":
   "• Add the FlingPort extension to the browser (Chrome, Edge, Firefox). It tells FlingPort which tab is open and continues the video on the TV from the same spot.\n"
   "• [cast] “Cast this tab” in the panel or the FlingPort button in the browser. From any app: Win+Shift+C (if taken, Ctrl+Alt+Shift+C; the panel says which one works). To change it: Settings → Casting.\n"
   "• [clip] “Cast copied link” — YouTube, direct files (mp4, mkv, mp3, m3u8) and most video sites.\n"
   "• [files] Files and folders: drag them onto the panel, press “Send files…”, or in Explorer right-click → “Send to” → “FlingPort - to the TV”. Videos, music and photos play one after another, an APK installs.\n"
   "• Netflix and the like can't go this way — their video is protected. Open the app with its tile and use the remote.",
  "Bluetooth remote": None,
  "If something's wrong":
   "• TV not found — are the computer and the TV on the same network? On first start Windows asks about "
   "the firewall — allow FlingPort on private networks. Otherwise “Select TV” → “+”.\n"
   "• The remote doesn't respond — “Pair” again; the code is on the TV's screen.\n"
   "• No LIVE, screenshots or “now playing” — debugging is off (step 3) or the TV didn't allow it.\n"
   "• “Cast this tab” greyed out — no extension, or its popup doesn't show a green dot.\n"
   "• Mic silent — Settings → Privacy & security → Microphone → allow desktop apps.\n"
   "• YouTube in LIVE: the official app goes black (DRM). Link YouTube by code — FlingPort shows the same video in the window. Sound stays on the TV by default; “This computer” plays it here too. Netflix etc. stay remote-only.\n"
   "• “Report for the developer…” in the icon menu puts everything needed in one file.\n"
   "• Log: `%LOCALAPPDATA%\\Fling\\logs\\app.log`.",
 },
}


# The sections in HELP's order: key, the sidebar icon and its colour (fling_settings.tile_icon; None is
# the logo), and the picture: (window in fling_help_shots, the parts the picture is cut to; () is
# the whole window).
TOPICS = (
    ("start", "info", None, ("panel", ())),
    ("connect", "link", "#30b158", ("setup", ())),
    ("cast", "cast", "#ff9f0a", ("panel", ("send",))),
    ("remote", "remote", "#0a84ff", ("panel", ("now", "pad", "vol", "apps", "kb"))),
    ("live", "copy", "#ff375f", ("panel", ("tabs", "keys"))),
    ("agent", "install", "#30b158", ("panel", ("apps",))),
    ("box", "chain", "#5e5ce6", None),
    ("away", "globe", "#5e5ce6", None),
    ("bt", "wifi", "#0a84ff", None),
    ("settings", "gear", "#8e8e93", None),
    ("trouble", "exclaim", "#ff9f0a", None),
)
TAG = "[%s] "


def topics(lang: str, windows: bool = False) -> list[dict]:
    """The guide as the window shows it: key, title, icon, tint, picture, and the lines as
    (part or None, text). A line that goes on from the one before ("  - …") keeps its indent."""
    out = []
    over = WINDOWS.get(lang, {}) if windows else {}
    for (title, body), (key, icon, tint, picture) in zip(HELP[lang], TOPICS):
        if title in over:
            if over[title] is None:
                continue
            body = over[title]
        lines = []
        for line in body.split("\n"):
            m = re.match(r"• \[(\w+)\] ", line)
            if m:
                lines.append((m.group(1), line[m.end():]))
            elif line.startswith("• "):
                lines.append((None, line[2:]))
            elif lines:
                lines[-1] = (lines[-1][0], lines[-1][1] + "\n" + line)
        out.append({"key": key, "title": title, "icon": icon, "tint": tint, "picture": picture, "lines": lines})
    return out


def sections(lang: str, windows: bool = False):
    """The guide for one language, with the Windows variants applied."""
    out = []
    over = WINDOWS.get(lang, {}) if windows else {}
    for title, body in HELP[lang]:
        if title in over:
            if over[title] is None:
                continue
            body = over[title]
        out.append((title, re.sub(r"• \[\w+\] ", "• ", body)))
    return out
