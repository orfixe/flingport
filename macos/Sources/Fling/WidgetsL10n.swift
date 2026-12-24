// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: Russian for widgets: the cards, Settings → Mini apps and the texts of FlingKit/Widgets.
enum WidgetsRU {
    static let exact: [String: String] = [
        "Mini apps": "Мини-приложения",
        "No mini apps yet.": "Мини-приложений пока нет.",
        "Add": "Добавить",
        "Sleep and screen": "Сон и экран",
        "Hide this card": "Убрать карточку",
        "Add anyway": "Всё равно добавить",
        "Replace": "Заменить",
        "Remove": "Удалить",
        "Save": "Сохранить",
        "Reload": "Перезагрузить",
        "Turn off": "Выключить",
        "Set up…": "Настроить…",
        "Choose another…": "Выбрать другой…",
        "Undo changes": "Отменить правки",
        "Mini app settings…": "Настройки мини-приложений…",
        "Mini app menu": "Меню мини-приложения",
        "The mini app wants to connect to the internet": "Мини-приложение хочет подключиться к интернету",
        "Wants to connect to %@: Allow": "Хочет подключиться к %@: разрешить",
        "Included with FlingPort": "В комплекте с FlingPort",
        "Choose a module's zip file or folder": "Выберите zip-файл или папку модуля",
        "Needs a MagicMirror server part, may not work.": "Нужна серверная часть MagicMirror, может не работать.",
        "Mini apps can't see your files, your home network or your TVs' logins, and connect only to the addresses you allow.":
            "Мини-приложения не видят ваши файлы, домашнюю сеть и ключи телевизоров и подключаются только к разрешённым вами адресам.",
        "Add %@?": "Добавить %@?",
        "Replace %@?": "Заменить %@?",
        "Remove the mini app “%@” and its data?": "Удалить мини-приложение «%@» вместе с его данными?",
        // port: Settings → Mini apps as on the PC (fling_widgetui.WidgetsPage)
        "MagicMirror² modules (zip or folder) in the side window. Not affiliated with the project.":
            "Модули MagicMirror² (zip или папка) во втором окне. FlingPort с проектом не связан.",
        "On the panel": "На панели",
        "On the desktop": "На рабочем столе",
        "Got it": "Понятно",
        "Degrees": "Градусы", "As on the thermostat": "Как у термостата",
        "Install and start Fling Agent on the TV, see what it reports, clear memory and cache": "Ставить и запускать Fling Agent на ТВ, видеть его сообщения, очищать память и кэш",
        "Dim the TV's picture and install Fling Agent for that": "Затемнять картинку ТВ и ставить для этого Fling Agent",
        "New: a TV remote on your desktop": "Новое: пульт ТВ на рабочем столе",
        "Right-click the desktop → Edit Widgets… → FlingPort. Three sizes: power, volume, arrows.":
            "Правый щелчок по рабочему столу → «Изменить виджеты…» → FlingPort. Три размера: питание, громкость, стрелки.",
        "Delete": "Удалить",
        "Add a zip…": "Добавить zip…",
        "Add a folder…": "Добавить папку…",
        "Find modules…": "Найти модули…",
        "How to make your own mini app": "Как сделать своё мини-приложение",
        "The module's folder": "Папка модуля",
        "Module in a zip": "Модуль в zip",
        "Set up climate…": "Настроить климат…",
        "This module has a server part (node_helper.js) for a MagicMirror. FlingPort never runs it, so the module may not work.":
            "У модуля есть серверная часть (node_helper.js) для MagicMirror. FlingPort её не запускает, поэтому модуль может не работать.",
        "It can't control the TV or see what is playing.": "Он не может управлять телевизором и не видит, что играет.",
        "It will be able to:": "Он сможет:",
        "Addresses found in it. Tick the ones it may connect to; you can do it later too.":
            "Адреса, найденные в модуле. Отметьте те, к которым ему можно подключаться; это можно сделать и позже.",
        "Settings of the module (its “config” in MagicMirror²), as JSON:": "Настройки модуля («config» в MagicMirror²) в виде JSON:",
        "Height fits the content": "Высота по содержимому",
        "Height: %d": "Высота: %d",
        "May connect to:": "Может подключаться к:",
        // permissions
        "See the TV's name, the app and the title that is playing": "Видеть имя ТВ, приложение и название того, что играет",
        "Press the remote's keys": "Нажимать кнопки пульта",
        "Change the volume": "Менять громкость",
        "Open links and apps on the TV": "Открывать ссылки и приложения на ТВ",
        "See the room temperature": "Видеть температуру в комнате",
        "See the Wi-Fi networks saved on this Mac and, after you enter your password, their passwords":
            "Видеть сети Wi-Fi, сохранённые на этом Mac, и — после ввода вашего пароля — их пароли",
        "Change the thermostat": "Управлять термостатом",
        "Turn the TV off on a timer": "Выключать ТВ по таймеру",
        "TV tools": "Инструменты ТВ",
        // problems
        "This is not a MagicMirror² module: no file in it calls Module.register.":
            "Это не модуль MagicMirror²: ни один файл в нём не вызывает Module.register.",
        "The module's main file is missing:": "Нет главного файла модуля:",
        "FlingPort can't use a module with this name:": "FlingPort не может использовать модуль с таким именем:",
        "The module's zip file is damaged.": "Zip-файл модуля повреждён.",
        "The module is too big: at most 5 MB packed, 20 MB unpacked and 200 files.":
            "Модуль слишком большой: не больше 5 МБ в архиве, 20 МБ без сжатия и 200 файлов.",
        "The module has a file with a forbidden name:": "В модуле есть файл с недопустимым именем:",
        "The module contains a link to another file:": "В модуле есть ссылка на другой файл:",
        "The module asks for something this FlingPort doesn't know:": "Модуль просит то, чего этот FlingPort не знает:",
        "The module couldn't be saved:": "Не удалось сохранить модуль:",
        "The settings must be JSON in curly braces: {\"name\": \"value\"}.": "Настройки должны быть JSON в фигурных скобках: {\"имя\": \"значение\"}.",
        "This macOS can't keep mini apps apart from the home network, so they stay off.":
            "Эта macOS не может отделить мини-приложения от домашней сети, поэтому они выключены.",
        "This FlingPort was installed without its mini app files. Install it again from the app's zip file.":
            "FlingPort установлен без файлов для мини-приложений. Установите его заново из zip-файла приложения.",
        "The mini app stopped working.": "Мини-приложение перестало работать.",
        "The mini app doesn't respond.": "Мини-приложение не отвечает.",
        "The mini app couldn't be opened.": "Не удалось открыть мини-приложение.",
    ]
}
