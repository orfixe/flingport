// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE

/// Port: Russian for the casting & settings features (browser bridge, hotkey, queue,
/// notifications, Settings). Kept apart from L10n.swift's table; `tr()` looks in both.
/// Keys with %@ / %d are formats: `String(format: tr(key), …)`.
enum RUCasting {
    static let exact: [String: String] = [
        // notifications, queue
        "Now on TV": "Сейчас на ТВ",
        "Not a media file: %@": "Не отправлю %@: это не видео, музыка или фото",
        "Nothing to play": "Нечего воспроизвести",
        "The TV hasn't asked for the file. If this Mac's firewall is on, allow FlingPort in it: System Settings → Network → Firewall.":
            "ТВ не запросил файл. Если на этом Mac включён брандмауэр, разрешите в нём FlingPort: Системные настройки → Сеть → Брандмауэр.",
        "No photos in this folder": "В папке нет фото",
        "Slideshow “%@”: a new photo every %d s": "Слайд-шоу «%@»: смена каждые %d с",
        "Queue: %d items — starting with “%@”": "Очередь: %d — начинаю с «%@»",
        "That's the last item in the queue": "Это последний файл в очереди",
        "Slideshow finished": "Слайд-шоу закончилось",
        "Queue finished": "Очередь закончилась",
        "Resuming at %@: %@": "Продолжаю с %@: %@",
        "Couldn't open the picture: %@": "Не удалось открыть изображение: %@",
        "The TV can't play this format or codec": "ТВ не может воспроизвести этот формат или кодек",
        "Couldn't play %@: %@": "Не получилось воспроизвести %@: %@",
        "Skipping %@: %@": "Пропускаю %@: %@",
        "Choose a folder with photos": "Выберите папку с фото",
        "Choose videos, music, photos, playlists or folders": "Выберите видео, музыку, фото, плейлисты или папки",
        "Show": "Показать",
        // panel, menu
        "Cast from %@: %@": "Отправить из %@: %@",
        "Send files…": "Отправить файлы…",
        "Photo slideshow…": "Слайд-шоу из фото…",
        "Previous": "Предыдущий",
        "Next": "Следующий",
        "Resume slideshow": "Продолжить слайд-шоу",
        "Pause slideshow": "Пауза слайд-шоу",
        "Resume the queue": "Продолжить очередь",
        "Clear the queue": "Очистить очередь",
        "Next in queue": "Следующий в очереди",
        "Previous in queue": "Предыдущий в очереди",
        "The queue is waiting — press ▶ to carry on.": "Очередь ждёт — нажмите ▶, чтобы продолжить.",
        "Firefox, Edge, Brave…: add the FlingPort browser extension to cast their tabs, from where the video is.":
            "Firefox, Edge, Brave…: установите расширение FlingPort, чтобы отправлять их вкладки — с того же места видео.",
        "How": "Как",
        "Hide": "Скрыть",
        "Settings…": "Настройки…",
        // Settings
        "FlingPort Settings": "Настройки FlingPort",
        "General": "Общие",
        "Casting": "Трансляция",
        "Files & queue": "Файлы и очередь",
        "Language": "Язык",
        "partial": "частично",   // a language with a thin pack, in the pickers (Lang.menuTitle)
        "As the system": "Как в системе",
        "Restarts FlingPort": "Нужен перезапуск",
        "Casting browser tabs": "Отправка вкладок браузера",
        "The tab, “Cast this tab” and the browser extension hint in the panel.":
            "Вкладка, кнопка «Отправить эту вкладку» и подсказка про расширение в панели.",
        "Browser extension hint": "Подсказка про расширение браузера",
        "Notify when the video changes": "Уведомлять о смене видео",
        "Connection…": "Подключение…",
        "Connect TV": "Подключение ТВ",
        "Tools…": "Инструменты…",
        "More": "Ещё",
        "Clipboard": "Буфер",
        "Files": "Файлы",
        "Slideshow": "Слайд-шоу",
        "Notify about the TV link": "Уведомлять о связи с ТВ",
        "Fold": "Свернуть",
        "Unfold": "Развернуть",
        "Show the side window": "Показать второе окно (вкладки, мини-приложения)",
        "Show what plays on the TV": "Показать, что играет на ТВ",
        "Hide the side window": "Скрыть второе окно",
        "Wake the TV over the network": "Включать ТВ по сети",
        "The box stays online asleep; slightly more power":
            "Приставка не теряет сеть во сне; расход чуть выше",
        "TV lost or back":
            "ТВ пропал или вернулся",
        "“{name}” is reachable": "«{name}» на связи",
        "“{name}” is not responding": "«{name}» не отвечает",
        "FlingPort — {name}": "FlingPort — {name}",
        "{name} · not reachable": "{name} · нет связи",
        "Only with the panel closed":
            "Только при закрытой панели",
        "Cast the current tab": "Отправить вкладку",
        "Works with the panel closed. Other browsers need the extension; ⌘⇧C needs Accessibility access.":
            "Работает и при закрытой панели. Другим браузерам нужно расширение, для ⌘⇧C — Универсальный доступ.",
        "Browser extension": "Расширение браузера",
        "Sees the open tab, keeps the video position, adds a browser button. Needs a restart.":
            "Видит вкладку, помнит место в видео, добавляет кнопку. Нужен перезапуск.",
        "The bridge couldn't start: %@": "Связь с расширением не запустилась: %@",
        "Listening on 127.0.0.1:%d — this Mac only.": "Слушаю 127.0.0.1:%d — только этот Mac.",
        "Let a browser extension into FlingPort?": "Пустить расширение браузера в FlingPort?",
        "It wants to see what is playing and control the TV. Allow it only if you installed the FlingPort extension yourself.": "Оно хочет видеть, что играет, и управлять ТВ. Разрешайте, только если сами установили расширение FlingPort.",
        "Ask about extensions again": "Снова спросить о расширениях",
        "Install the extension": "Установка расширения",
        "Chrome, Edge, Brave, Opera, Vivaldi: open the browser's extensions page, turn on Developer mode, press Load unpacked and choose the “chrome” folder.":
            "Chrome, Edge, Brave, Opera, Vivaldi: откройте страницу расширений браузера, включите режим разработчика, нажмите «Загрузить распакованное» и выберите папку «chrome».",
        "Firefox: about:debugging → This Firefox → Load Temporary Add-on… → manifest.json in the “firefox” folder (until Firefox restarts).":
            "Firefox: about:debugging → Этот Firefox → «Загрузить временное дополнение…» → manifest.json в папке «firefox» (до перезапуска Firefox).",
        "Safari: build it with extension/safari/build-safari.sh on a Mac with Xcode.":
            "Safari: соберите его скриптом extension/safari/build-safari.sh на Mac с Xcode.",
        "Show extension folder": "Показать папку расширения",
        "Open Chrome extensions": "Расширения Chrome",
        "Open Edge extensions": "Расширения Edge",
        "✓ An extension has connected to FlingPort.": "✓ Расширение уже подключалось к FlingPort.",
        "Repeat": "Повтор",
        "Off": "Выкл",
        "The whole queue": "Вся очередь",
        "One item": "Один файл",
        "Shuffle": "Перемешать",
        "Slideshow: next photo after": "Слайд-шоу: следующее фото через",
        "%d s": "%d с",
        "Resume where you left off": "Продолжать с того же места",
        "For videos of 10 minutes or more":
            "Для видео от 10 минут",
        "Videos, music, photos, m3u/pls playlists, folders. Subtitles next to a video load automatically.":
            "Видео, музыка, фото, плейлисты m3u/pls, папки. Субтитры рядом с видео подхватываются сами.",
    ]
}
