// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import FlingKit

/// Port: Russian for the TV helper (Fling Agent, the TV's app names and icons, dimming);
/// wording follows desktop/fling_remote.py and fling_tvagent.py.
enum TVHelperRU {
    static let exact: [String: String] = [
        AgentAbout.what: "Затемняет экран ТВ, держит его на связи во сне и предупреждает о неполадках.",
        AgentAbout.without: "Пульт работает и без него. Меньше 110 КБ, без интернета, можно удалить.",
        "Remove Fling Agent…": "Удалить Fling Agent…",
        "Remove Fling Agent": "Удалить Fling Agent",
        "Remove Fling Agent from {name}?": "Удалить Fling Agent с {name}?",
        "Names and icons of the TV's apps": "Названия и значки приложений ТВ",
        "Read over ADB": "Читаются через ADB",
        TVHelperText.noRemoval: "ТВ не удалил Fling Agent. Удалите его в настройках ТВ, в разделе приложений.",
        "Add an app": "Добавить приложение",
        "Fill with the TV's apps": "Заполнить приложениями с ТВ",
        "Every app on the TV has a tile already": "Все приложения с ТВ уже на плитках",
        "Dimming": "Затемнение",
        "Dims the picture with a black layer over it. The TV's backlight stays as it is.":
            "Затемняет картинку чёрным слоем поверх неё. Подсветку ТВ это не меняет.",
        "TV details…": "Сведения о ТВ…",
        "Memory": "Память",
        "Storage": "Хранилище",
        "Screen": "Экран",
        "Up for": "Работает",
        "GB": "ГБ",
        "Close": "Закрыть",
        "{free} free of {total}": "свободно {free} из {total}",
        "patch {date}": "патч {date}",
        "{n} Hz": "{n} Гц",
        "{d} d {h} h": "{d} д {h} ч",
        "{h} h {m} min": "{h} ч {m} мин",
        "Asking the TV…": "Спрашиваю ТВ…",
        "Install Fling Agent": "Поставить Fling Agent",
        "Update Fling Agent": "Обновить Fling Agent",
        "not installed": "не установлен",
        "running ✓": "работает ✓",
        "low storage": "мало места",
        "low memory": "мало памяти",
        "overheating": "перегрев",
        "weak Wi‑Fi": "слабый Wi‑Fi",
        "Close app": "Закрыть приложение",
        "Reboot…": "Перезагрузить…",
        "Reboot the TV?": "Перезагрузить телевизор?",
        "It goes dark for about a minute, and whatever is playing stops.": "Он выключится примерно на минуту, а то, что сейчас играет, остановится.",
        "Reboot": "Перезагрузить",
        "TV is rebooting…": "ТВ перезагружается…",
        "Opened TV settings": "Открыл настройки ТВ",
        "No foreground app found": "Не вижу активного приложения",
        TVHelperText.dimNeedsAgent: "Затемнение работает через Fling Agent на ТВ — нужен ADB.",
        TVHelperText.noOverlay: "ТВ не разрешил Fling Agent рисовать поверх приложений.",
    ]

    static let patterns: [(NSRegularExpression, String)] = [
        (#"^(.+) isn't installed on the TV\.$"#, "$1 не установлено на ТВ."),
        (#"^Fling Agent didn't install: (.*)$"#, "Fling Agent не установился: $1"),
    ].map { (try! NSRegularExpression(pattern: $0.0, options: [.dotMatchesLineSeparators]), $0.1) }
}
