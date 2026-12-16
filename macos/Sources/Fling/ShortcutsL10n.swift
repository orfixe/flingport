// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import FlingKit

/// Port: Settings → Shortcuts and the Touch Bar, in Russian. The actions' own names come from
/// BridgeActions (the same words as the PC's).
enum ShortcutsRU {
    static let exact: [String: String] = {
        var t: [String: String] = [
            "Shortcuts": "Сочетания клавиш",
            "Shortcuts work everywhere, even with the panel closed. Click a field, then press the combination; Esc cancels, ⌫ clears.":
                "Сочетания работают везде, даже при закрытой панели. Нажмите на поле, затем нужные клавиши; Esc — отмена, ⌫ — очистить.",
            "Press keys…": "Нажмите клавиши…",
            "Not set": "Не задано",
            "Click, then press the combination": "Нажмите, затем нужное сочетание",
            "Reset": "Сбросить",
            "Another app already uses this combination.": "Это сочетание уже занято другой программой.",
            "{c}: add ⌃ or ⌥ (or ⌘ with another key) — alone it would take typing.":
                "{c}: добавьте ⌃ или ⌥ (или ⌘ вместе с ещё одной клавишей) — иначе сочетание мешало бы печатать.",
            "{c} is taken: {who}.": "{c} уже занято: {who}.",
            "{c} is already set for “{a}”.": "{c} уже назначено на «{a}».",
            "Scene: ": "Сцена: ",
            "Find TVs": "Найти ТВ",
            "Flingport: cast the current tab": "Flingport: отправить текущую вкладку",
            "macOS: screenshot": "macOS: снимок экрана",
            "macOS: Spotlight": "macOS: Spotlight",
            "macOS: input source": "macOS: смена раскладки",
            "macOS: emoji": "macOS: эмодзи",
            "macOS: app switcher": "macOS: переключение программ",
            "macOS: lock screen": "macOS: блокировка экрана",
            "macOS: force quit": "macOS: принудительное завершение",
            "macOS: full screen": "macOS: полный экран",
            "macOS: Mission Control": "macOS: Mission Control",
            "macOS: app windows": "macOS: окна программы",
            "macOS: Spaces": "macOS: рабочие столы",
        ]
        for a in BridgeActions.all where t[a.en] == nil { t[a.en] = a.ru }
        return t
    }()
}
