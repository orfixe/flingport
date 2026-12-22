// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE

/// Thin extra UI packs for a few non-Russian languages (desktop has fuller `fling_i18n_packs`).
/// `tr()` asks here when `Lang.current` is not `ru` / `en`; missing keys stay English.
enum ExtraL10n {
    static func lookup(_ text: String, lang: String) -> String? {
        tables[lang]?[text]
    }

    /// There is a pack for this language.
    static func has(_ lang: String) -> Bool { tables[lang] != nil }

    /// Small chrome set: language row, Settings, first-run welcome.
    private static let tables: [String: [String: String]] = [
        "uk": [
            "Language": "Мова",
            "As the system": "Як у системі",
            "Restarts FlingPort": "Перезапускає FlingPort",
            "Welcome to FlingPort": "Ласкаво просимо до FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Відео та вкладки на ТВ, пульт — на Mac.",
            "Get started": "Почати",
            "Skip": "Пропустити",
        ],
        "de": [
            "Language": "Sprache",
            "As the system": "Wie im System",
            "Restarts FlingPort": "Startet FlingPort neu",
            "Welcome to FlingPort": "Willkommen bei FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Videos und Tabs auf dem TV, die Fernbedienung auf dem Mac.",
            "Get started": "Loslegen",
            "Skip": "Überspringen",
        ],
        "fr": [
            "Language": "Langue",
            "As the system": "Comme le système",
            "Restarts FlingPort": "Redémarre FlingPort",
            "Welcome to FlingPort": "Bienvenue dans FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Vidéos et onglets sur la TV, la télécommande sur votre Mac.",
            "Get started": "Commencer",
            "Skip": "Passer",
        ],
        "es": [
            "Language": "Idioma",
            "As the system": "Como el sistema",
            "Restarts FlingPort": "Reinicia FlingPort",
            "Welcome to FlingPort": "Bienvenido a FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Vídeos y pestañas en la TV, el mando en tu Mac.",
            "Get started": "Empezar",
            "Skip": "Omitir",
        ],
        "pl": [
            "Language": "Język",
            "As the system": "Jak w systemie",
            "Restarts FlingPort": "Uruchamia ponownie FlingPort",
            "Welcome to FlingPort": "Witamy w FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Filmy i karty na TV, pilot na Macu.",
            "Get started": "Zaczynamy",
            "Skip": "Pomiń",
        ],
    ]
}
