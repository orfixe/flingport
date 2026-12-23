// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE

/// Port: the TV connection's words (remote errors, offline TVs, pairing), kept
/// apart from the main table in L10n.swift. Russian as in the Windows / Linux build.
enum PlainWords {
    /// Upstream messages shown in plainer English too (they stay the keys in FlingKit).
    static let english: [String: String] = [
        "No device selected": "No TV found yet — check that the TV is on and on the same Wi-Fi as this Mac.",
    ]

    static let russian: [String: String] = [
        "Online": "В сети",
        "Offline": "Не в сети",
        "“{name}” doesn't answer: it is off or asleep, or on another network.":
            "«{name}» не отвечает: выключен, спит или в другой сети.",
        // why it is silent (FlingKit/TVSilence.swift), in the PC build's words
        "The TV seems to be on another network. Connect the computer and the TV to the same router.":
            "Похоже, ТВ в другой сети. Подключите компьютер и ТВ к одному роутеру.",
        "The TV is off or a VPN is in the way. Check the TV, then allow local network access in the VPN.":
            "ТВ выключен или его закрывает VPN. Проверьте ТВ, затем разрешите в VPN доступ к локальной сети.",
        "This computer's network is fine. The TV is probably off or has lost its connection.":
            "Сеть компьютера в порядке. Скорее всего, ТВ выключен или отключился от сети.",
        "Wake": "Разбудить",
        "Wake-on-LAN and Cast wake: works when the TV sleeps on this network":
            "Wake-on-LAN и пробуждение Cast: сработает, если ТВ спит в этой сети",
        "Check again": "Проверить снова",
        "Other TV": "Другой ТВ",
        "Offline — FlingPort can't reach this TV": "Не в сети — FlingPort не может связаться с этим ТВ",
        "Checking…": "Проверяю связь…",
        "“{a}” is offline — switch to “{b}”": "«{a}» не в сети — переключиться на «{b}»",
        "There's no link on the clipboard.": "В буфере обмена нет ссылки.",
        "No TV found yet — check that the TV is on and on the same Wi-Fi as this Mac.":
            "Телевизор пока не найден — проверьте, что он включён и в той же сети Wi-Fi, что и этот Mac.",
        "The TV has forgotten this Mac — it happens after a TV reset or update. Click “Pair” and type the code from the TV screen.":
            "Телевизор забыл этот Mac — так бывает после сброса или обновления ТВ. Нажмите «Связать» и введите код с экрана телевизора.",
        "The remote isn't paired with the TV. Click “Pair” and type the code from the TV screen.":
            "Пульт не связан с телевизором. Нажмите «Связать» и введите код с экрана ТВ.",
        "The remote isn't answering: the TV is off or on another network. Try again when the TV is on.":
            "Пульт не отвечает: телевизор выключен или в другой сети. Попробуйте ещё раз, когда ТВ включится.",
        "The connection to the TV remote dropped — connecting again…":
            "Связь с пультом ТВ прервалась — подключаюсь снова…",
        // the error line's fixes and the link state (TVStatusUI.swift, TVErrorFix.swift)
        "Choose TV": "Выбрать ТВ",
        "Retry": "Повторить",
        "Reconnect": "Переподключить",
        "Pair again": "Связать заново",
        "Fixes the problem above": "Исправляет то, что написано выше",
        "Connecting to the TV…": "Подключаюсь к ТВ…",
        "The TV isn't answering": "ТВ не отвечает",
        "The TV didn't answer in time. Try again.": "Телевизор не ответил вовремя. Попробуйте ещё раз.",
        "Reconnecting to the TV…": "Подключаюсь к ТВ заново…",
        "FlingPort couldn't prepare this Mac's remote key. Try “Pair” again.":
            "FlingPort не смог подготовить ключ пульта на этом Mac. Нажмите «Связать» ещё раз.",
        "The TV remote didn't work this time. Try again.": "Пульт ТВ сейчас не сработал. Попробуйте ещё раз.",
    ]
}
