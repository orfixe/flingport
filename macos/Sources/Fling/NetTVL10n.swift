// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import FlingKit

/// Port: Russian for the LG / Roku / Philips / Panasonic strings (FlingKit/NetTV/); wording
/// follows desktop/fling_nettv.py and the Android app.
enum NetTVRU {
    static let exact: [String: String] = [
        "LG": "LG",
        "Roku": "Roku",
        "Philips": "Philips",
        "Panasonic": "Panasonic",
        "LG · webOS": "LG · webOS",
        "Philips · JointSpace": "Philips · JointSpace",
        "Panasonic · Viera": "Panasonic · Viera",
        "Vizio asks for the code shown on the TV.": "Vizio просит код с экрана ТВ.",
        "Enter the Bravia Pre-Shared Key (Settings → Network → IP control).": "Укажите Pre-Shared Key Bravia (Настройки → Сеть → IP-управление).",
        "For VIDAA set paths to your own client certificate and key (FlingPort does not ship app certificates).":
            "Для VIDAA укажите пути к своему клиентскому сертификату и ключу (FlingPort не поставляет сертификаты приложения).",
        "Apps on this TV": "Приложения на этом ТВ",
        NetTVText.pressAllow: "Подтвердите на экране ТВ",
        TVKeyText.again: "У ТВ новый адрес или новый сертификат. Разрешите подключение на его экране ещё раз.",
        NetTVText.denied: "ТВ не разрешил подключение.",
        NetTVText.noAnswer: "ТВ не отвечает — он выключен или в другой сети.",
        NoSuchKey.line: "На этом ТВ нет такой кнопки",
        NetTVText.refused: "ТВ отклонил команду.",
        NetTVText.noText: "Этот ТВ не принимает текст по сети.",
        NetTVText.noApp: "Этого приложения нет на ТВ.",
        NetTVText.noApps: "У этого ТВ нет списка приложений по сети — откройте приложение его пультом.",
        NetTVText.noLinks: "Этот ТВ не открывает ссылки.",
        NetTVText.noWake: "Этот ТВ не включается по сети.",
        NetTVText.noMAC: "Не знаю MAC-адрес ТВ — включите его один раз пультом, чтобы FlingPort его запомнил.",
        NetTVText.notAnIP: "Это не похоже на IP-адрес (пример: 192.168.1.50).",
        NetTVText.noSuchTVAddress: "Такого адреса не бывает у телевизора (пример: 192.168.1.50).",
        NetTVText.ownAddress: "Это адрес самого Мака, а не ТВ. IP телевизора — на ТВ: Настройки → Сеть.",
        "The TV answers, but its remote didn't connect.": "ТВ отвечает, но пульт не подключился.",
        "Connect again and choose “Accept” on the TV's screen with the TV's own remote.":
            "Подключитесь снова и на экране ТВ выберите «Принять» пультом от телевизора.",
        "On the Roku: Settings → System → Advanced system settings → Control by mobile apps → Network access: Default.":
            "На Roku: Settings → System → Advanced system settings → Control by mobile apps → Network access: Default.",
        "On the Philips: while watching TV, type 5646877223 on the TV remote — that turns JointSpace on.":
            "На Philips: при включённом эфире наберите на пульте ТВ 5646877223 — так включается JointSpace.",
        "On the TV: Menu → Network → TV Remote App Settings → TV Remote: On.":
            "На ТВ: Меню → Сеть → Настройки приложения TV Remote → TV Remote: Вкл.",
        "In Kodi: Settings → Services → Control → “Allow remote control via HTTP”.":
            "В Kodi: Настройки → Сервисы → Управление → «Разрешить удалённое управление по HTTP».",
        "The TV's IP address (Settings → Network on the TV):": "IP-адрес телевизора (Настройки → Сеть на ТВ):",
    ]

    static let patterns: [(NSRegularExpression, String)] = [
        (#"^(LG|Roku|Philips|Panasonic|Vizio|Sony|Hisense) · not allowed on the TV$"#, "$1 · ТВ не разрешил подключение"),
        (#"^(LG|Roku|Philips|Panasonic|Vizio|Sony|Hisense) · the TV doesn't answer$"#, "$1 · ТВ не отвечает"),
        (#"^(Samsung|LG|Roku|Philips|Panasonic|Vizio|Sony|Hisense|Kodi|DLNA|Fire TV) · the TV answers, its remote is off$"#, "$1 · ТВ отвечает, пульт выключен"),
        (#"^No Samsung, LG, Roku, Philips, Panasonic, Kodi, Fire TV or DLNA renderer answers at (.+)\. No Google TV or Chromecast answers there either\.$"#,
         "По адресу $1 не отвечает ни Samsung, ни LG, Roku, Philips, Panasonic, Kodi, Fire TV или DLNA-плеер. Google TV и Chromecast там тоже нет."),
    ].map { (try! NSRegularExpression(pattern: $0.0), $0.1) }
}
