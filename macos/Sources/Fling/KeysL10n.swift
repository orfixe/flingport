// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import FlingKit

/// Port: Russian for Settings → Keys (KeysSettings.swift).
enum KeysRU {
    static let exact: [String: String] = [
        "TV keys": "Ключи ТВ",
        "Restore": "Восстановить",
        "Later": "Позже",
        "Forget": "Забыть",
        "Replace": "Заменить",
        "Keep mine": "Оставить мои",
        "TV": "ТВ",
        "login": "логин",
        "No TVs yet": "Пока нет телевизоров",
        "ADB keys": "Ключи ADB",
        "Android TV remote": "Пульт Android TV",
        "Export…": "Экспорт…",
        "Import…": "Импорт…",
        "Import": "Импортировать",
        "Passphrase": "Пароль",
        "Once more": "Ещё раз",
        "Passphrase for the file": "Пароль для файла",
        "The file's passphrase": "Пароль файла",
        "Forget the keys of %@?": "Забыть ключи %@?",
        "The TV will ask to allow this Mac again.": "ТВ снова попросит разрешить этот Mac.",
        "Kodi will ask for its login again.": "Kodi снова спросит логин.",
        "The keys are in the file.": "Ключи сохранены в файл.",
        "TVs in the file: %d.": "Телевизоров в файле: %d.",
        "These TVs already have other keys here:": "У этих ТВ здесь уже есть другие ключи:",
        KeysText.unreadable: "Flingport не может прочитать сохранённые ключи телевизоров.",
        KeysText.unreadableMore:
            "Файл сохранён. «Восстановить» отложит его и возьмёт ключи прежних версий; ТВ, связанные позже, спросят снова.",
        KeysText.badIdentity: "Ключ этого Mac для Android TV не читается.",
        KeysText.badIdentityMore:
            "Файл сохранён. «Восстановить» отложит его и возьмёт копию прежней версии; если её нет, свяжите ТВ заново.",
        KeysText.about: "Телевизоры, которые разрешили этот Mac. Flingport узнаёт их по новому адресу и не спрашивает снова.",
        KeysText.storage: "Хранятся на этом Mac в файлах, доступных только вашей учётной записи. Логины Kodi — в Связке ключей.",
        KeysText.file: "В файле всё, что нужно для управления этими ТВ. Он зашифрован вашим паролем; логинов Kodi в нём нет.",
        KeysText.wrong: "Неверный пароль, или файл изменён.",
        KeysText.notAFile: "Это не файл ключей Flingport, или он повреждён.",
        KeysText.newer: "Файл от более новой версии Flingport. Обновите Flingport на этом Mac.",
        KeysText.tooBig: "Файл слишком большой для файла ключей.",
        KeysText.short: "В пароле должно быть не меньше 8 символов.",
        KeysText.notSame: "Пароли не совпадают.",
        KeysText.nothing: "Пока нечего экспортировать.",
        KeysText.notSaved: "Не удалось сохранить ключи. Проверьте место на диске и попробуйте ещё раз.",
        KeysText.failed: "Не получилось. Попробуйте ещё раз.",
        KeysText.adbLater: "Ключи ADB заработают после перезапуска Flingport.",
    ]
}
