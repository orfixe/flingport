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
            "Work with the panel closed. Click a field, press keys; Esc cancels, ⌫ clears.":
                "Работают и при закрытой панели. Нажмите на поле и клавиши; Esc — отмена, ⌫ — очистить.",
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
            "Go to the chosen TV. With no TV, or with ⌘ ⌥ ⌃ ⇧ held, they work on the Mac.":
                "Уходят на выбранный ТВ. Без ТВ или с ⌘ ⌥ ⌃ ⇧ — работают на Маке.",
            "Needs Accessibility access to take the keys from the Mac.": "Чтобы забирать клавиши у Мака, нужен «Универсальный доступ».",
            "FlingPort was updated, and macOS forgot the permission. In Privacy & Security → Accessibility (macOS 27: Device Control and Data Access) select FlingPort, press −, then allow it here again.":
                "FlingPort обновился, и macOS забыла разрешение. В «Конфиденциальность и безопасность» → «Универсальный доступ» (macOS 27: «Управление устройством и доступ к данным») выберите FlingPort, нажмите «−» и снова разрешите здесь.",
            "Allow…": "Разрешить…",
            "macOS did not let FlingPort take the keys. Switch the setting off and on again.":
                "macOS не дала FlingPort забрать клавиши. Выключите и снова включите настройку.",
            "Find devices": "Найти устройства",
            "FlingPort: cast the current tab": "FlingPort: отправить текущую вкладку",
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
