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
            "The Mac's media and volume keys control the TV": "Медиаклавиши и громкость Мака управляют телевизором",
            "Play/pause, previous, next, volume and mute go to the chosen TV instead of the Mac. With no TV chosen, or with ⌘ ⌥ ⌃ or ⇧ held, they work on the Mac as before.":
                "Пауза, предыдущее, следующее, громкость и «без звука» уходят на выбранный телевизор, а не на Мак. Если телевизор не выбран или зажата ⌘ ⌥ ⌃ или ⇧, клавиши работают на Маке как обычно.",
            "Needs Accessibility access to take the keys from the Mac.": "Чтобы забирать клавиши у Мака, нужен «Универсальный доступ».",
            "Allow…": "Разрешить…",
            "macOS did not let Flingport take the keys. Switch the setting off and on again.":
                "macOS не дала Flingport забрать клавиши. Выключите и снова включите настройку.",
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
