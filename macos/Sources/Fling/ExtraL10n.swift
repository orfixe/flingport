// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE

/// Thin extra UI packs for non-Russian languages (desktop has fuller `fling_i18n_packs`).
/// `tr()` asks here when `Lang.current` is not `ru` / `en`; missing keys stay English.
/// Machine-translated chrome: language row, Settings, first-run welcome. Not a full localization.
enum ExtraL10n {
    static func lookup(_ text: String, lang: String) -> String? {
        tables[lang]?[text]
    }

    /// There is a pack for this language.
    static func has(_ lang: String) -> Bool { tables[lang] != nil }

    /// The English phrases this language has words for (Lang.coverage).
    static func phrases(_ lang: String) -> Set<String> { Set((tables[lang] ?? [:]).keys) }

    /// Small chrome set: language row, Settings, first-run welcome.
    private static let tables: [String: [String: String]] = [
        "uk": [
            "partial": "частково",
            "Language": "Мова",
            "As the system": "Як у системі",
            "Restarts FlingPort": "Перезапускає FlingPort",
            "Welcome to FlingPort": "Ласкаво просимо до FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Відео та вкладки на ТВ, пульт — на Mac.",
            "Get started": "Почати",
            "Skip": "Пропустити"
        ],
        "pl": [
            "partial": "częściowo",
            "Language": "Język",
            "As the system": "Jak w systemie",
            "Restarts FlingPort": "Uruchamia ponownie FlingPort",
            "Welcome to FlingPort": "Witamy w FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Filmy i karty na TV, pilot na Macu.",
            "Get started": "Zaczynamy",
            "Skip": "Pomiń"
        ],
        "de": [
            "partial": "teilweise",
            "Language": "Sprache",
            "As the system": "Wie im System",
            "Restarts FlingPort": "Startet FlingPort neu",
            "Welcome to FlingPort": "Willkommen bei FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Videos und Tabs auf dem TV, die Fernbedienung auf dem Mac.",
            "Get started": "Loslegen",
            "Skip": "Überspringen"
        ],
        "fr": [
            "partial": "partiel",
            "Language": "Langue",
            "As the system": "Comme le système",
            "Restarts FlingPort": "Redémarre FlingPort",
            "Welcome to FlingPort": "Bienvenue dans FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Vidéos et onglets sur la TV, la télécommande sur votre Mac.",
            "Get started": "Commencer",
            "Skip": "Passer"
        ],
        "es": [
            "partial": "parcial",
            "Language": "Idioma",
            "As the system": "Como el sistema",
            "Restarts FlingPort": "Reinicia FlingPort",
            "Welcome to FlingPort": "Bienvenido a FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Vídeos y pestañas en la TV, el mando en tu Mac.",
            "Get started": "Empezar",
            "Skip": "Omitir"
        ],
        "pt": [
            "partial": "parcial",
            "Language": "Idioma",
            "As the system": "Como no sistema",
            "Restarts FlingPort": "Reinicia o FlingPort",
            "Welcome to FlingPort": "Bem-vindo ao FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Vídeos e abas na TV, o controle remoto da TV no computador.",
            "Get started": "Começar",
            "Skip": "Pular"
        ],
        "it": [
            "partial": "parziale",
            "Language": "Lingua",
            "As the system": "Come il sistema",
            "Restarts FlingPort": "Riavvia FlingPort",
            "Welcome to FlingPort": "Benvenuto in FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Video e schede sul TV, il telecomando del TV sul computer.",
            "Get started": "Inizia",
            "Skip": "Salta"
        ],
        "nl": [
            "partial": "gedeeltelijk",
            "Language": "Taal",
            "As the system": "Zoals het systeem",
            "Restarts FlingPort": "Herstart FlingPort",
            "Welcome to FlingPort": "Welkom bij FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Video's en tabbladen op de tv, de afstandsbediening van de tv op je computer.",
            "Get started": "Aan de slag",
            "Skip": "Overslaan"
        ],
        "cs": [
            "partial": "částečně",
            "Language": "Jazyk",
            "As the system": "Jako systém",
            "Restarts FlingPort": "Restartuje FlingPort",
            "Welcome to FlingPort": "Vítejte ve FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Videa a karty na televizi, ovladač televize na počítači.",
            "Get started": "Začít",
            "Skip": "Přeskočit"
        ],
        "tr": [
            "partial": "kısmi",
            "Language": "Dil",
            "As the system": "Sistem gibi",
            "Restarts FlingPort": "FlingPort'u yeniden başlatır",
            "Welcome to FlingPort": "FlingPort'a hoş geldiniz",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Videolar ve sekmeler TV'de, TV kumandası bilgisayarınızda.",
            "Get started": "Başla",
            "Skip": "Atla"
        ],
        "sv": [
            "partial": "delvis",
            "Language": "Språk",
            "As the system": "Som systemet",
            "Restarts FlingPort": "Startar om FlingPort",
            "Welcome to FlingPort": "Välkommen till FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Videor och flikar på TV:n, fjärrkontrollen på din Mac.",
            "Get started": "Kom igång",
            "Skip": "Hoppa över"
        ],
        "ro": [
            "partial": "parțial",
            "Language": "Limbă",
            "As the system": "Ca sistemul",
            "Restarts FlingPort": "Repornește FlingPort",
            "Welcome to FlingPort": "Bun venit în FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Videoclipuri și file pe TV, telecomanda pe Mac.",
            "Get started": "Începe",
            "Skip": "Omite"
        ],
        "hu": [
            "partial": "részleges",
            "Language": "Nyelv",
            "As the system": "Rendszer szerint",
            "Restarts FlingPort": "Újraindítja a FlingPortot",
            "Welcome to FlingPort": "Üdvözöl a FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Videók és lapok a TV-n, a távirányító a Macen.",
            "Get started": "Kezdés",
            "Skip": "Kihagyás"
        ],
        "el": [
            "partial": "μερικώς",
            "Language": "Γλώσσα",
            "As the system": "Όπως το σύστημα",
            "Restarts FlingPort": "Επανεκκινεί το FlingPort",
            "Welcome to FlingPort": "Καλώς ήρθατε στο FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Βίντεο και καρτέλες στην TV, το τηλεχειριστήριο στο Mac σας.",
            "Get started": "Ξεκινήστε",
            "Skip": "Παράλειψη"
        ],
        "ar": [
            "partial": "جزئي",
            "Language": "اللغة",
            "As the system": "كما في النظام",
            "Restarts FlingPort": "يعيد تشغيل FlingPort",
            "Welcome to FlingPort": "مرحبًا بك في FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "الفيديوهات وعلامات التبويب على التلفاز، وجهاز التحكم على جهاز Mac.",
            "Get started": "ابدأ",
            "Skip": "تخطِّ"
        ],
        "hi": [
            "partial": "आंशिक",
            "Language": "भाषा",
            "As the system": "सिस्टम के अनुसार",
            "Restarts FlingPort": "FlingPort रीस्टार्ट करता है",
            "Welcome to FlingPort": "FlingPort में आपका स्वागत है",
            "Videos and tabs on the TV, its remote on your Mac.":
                "वीडियो और टैब टीवी पर, उसका रिमोट आपके Mac पर।",
            "Get started": "शुरू करें",
            "Skip": "छोड़ें"
        ],
        "zh": [
            "partial": "部分",
            "Language": "语言",
            "As the system": "跟随系统",
            "Restarts FlingPort": "重新启动 FlingPort",
            "Welcome to FlingPort": "欢迎使用 FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "视频和标签页投到电视，电视遥控器在电脑上。",
            "Get started": "开始使用",
            "Skip": "跳过"
        ],
        "ja": [
            "partial": "一部",
            "Language": "言語",
            "As the system": "システムと同じ",
            "Restarts FlingPort": "FlingPortを再起動します",
            "Welcome to FlingPort": "FlingPortへようこそ",
            "Videos and tabs on the TV, its remote on your Mac.":
                "動画やタブはテレビへ、テレビのリモコンはパソコンへ。",
            "Get started": "はじめる",
            "Skip": "スキップ"
        ],
        "ko": [
            "partial": "일부",
            "Language": "언어",
            "As the system": "시스템과 동일",
            "Restarts FlingPort": "FlingPort를 다시 시작함",
            "Welcome to FlingPort": "FlingPort에 오신 것을 환영합니다",
            "Videos and tabs on the TV, its remote on your Mac.":
                "동영상과 탭은 TV로, 리모컨은 Mac으로.",
            "Get started": "시작하기",
            "Skip": "건너뛰기"
        ],
        "vi": [
            "partial": "một phần",
            "Language": "Ngôn ngữ",
            "As the system": "Theo hệ thống",
            "Restarts FlingPort": "Khởi động lại FlingPort",
            "Welcome to FlingPort": "Chào mừng đến FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Video và tab trên TV, điều khiển TV trên máy tính.",
            "Get started": "Bắt đầu",
            "Skip": "Bỏ qua"
        ],
        "id": [
            "partial": "sebagian",
            "Language": "Bahasa",
            "As the system": "Ikuti sistem",
            "Restarts FlingPort": "Menyalakan ulang FlingPort",
            "Welcome to FlingPort": "Selamat datang di FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "Video dan tab di TV, remote TV di komputer Anda.",
            "Get started": "Mulai",
            "Skip": "Lewati"
        ],
        "th": [
            "partial": "บางส่วน",
            "Language": "ภาษา",
            "As the system": "ตามระบบ",
            "Restarts FlingPort": "รีสตาร์ท FlingPort",
            "Welcome to FlingPort": "ยินดีต้อนรับสู่ FlingPort",
            "Videos and tabs on the TV, its remote on your Mac.":
                "วิดีโอและแท็บบนทีวี รีโมตทีวีบนคอมพิวเตอร์ของคุณ",
            "Get started": "เริ่มต้น",
            "Skip": "ข้าม"
        ]
    ]
}
