// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import FlingKit

/// Port: Russian for Kodi, DLNA renderers and Fire TV (FlingKit/NetTV/MediaTVDriver.swift);
/// wording follows desktop/fling_nettv.py.
enum MediaTVRU {
    static let exact: [String: String] = [
        "Kodi · JSON-RPC": "Kodi · JSON-RPC",
        "DLNA · MediaRenderer": "DLNA · MediaRenderer",
        "Fire TV · ADB": "Fire TV · ADB",
        MediaTVText.kodiLogin: "Kodi просит пароль веб-сервера.",
        MediaTVText.kodiWrongLogin: "Kodi не принял этот логин — проверьте его в Kodi: Настройки → Службы → Управление.",
        MediaTVText.noVolume: "Этот ТВ не меняет громкость по сети.",
        MediaTVText.onlyFiles: "DLNA-ТВ играет файлы и прямые ссылки на видео или музыку, а не веб-страницы.",
        MediaTVText.allowADB: "Разрешите отладку по USB на экране Fire TV.",
        MediaTVText.adbOff: "На Fire TV: Настройки → My Fire TV → Параметры разработчика → Отладка ADB: Вкл.",
        MediaTVText.noADB: "Fire TV управляется через ADB, а adb не установлен — установите его на вкладке «Инструменты».",
        MediaTVText.noPower: "Это устройство не включается и не выключается по сети.",
        "Login": "Логин",
        "Password": "Пароль",
        "Sign in": "Войти",
        "Kept in the Keychain on this Mac.": "Хранится в Связке ключей этого Mac.",
        "Playing": "Играет",
        "−10 s": "−10 с",
        "+10 s": "+10 с",
    ]

    static let patterns: [(NSRegularExpression, String)] = [
        (#"^(Kodi|DLNA|Fire TV) · not allowed on the TV$"#, "$1 · нет доступа"),
        (#"^(Kodi|DLNA|Fire TV) · the TV doesn't answer$"#, "$1 · не отвечает"),
    ].map { (try! NSRegularExpression(pattern: $0.0), $0.1) }
}
