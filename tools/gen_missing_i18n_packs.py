# SPDX-License-Identifier: MIT
"""One-shot: fill missing desktop/i18n/*.json from fr.json keys + curated maps."""
from __future__ import annotations

import json
from pathlib import Path

DIR = Path(__file__).resolve().parents[1] / "desktop" / "i18n"
fr = json.loads((DIR / "fr.json").read_text(encoding="utf-8"))
KEYS = list(fr["by_en"].keys())

WELCOME = {
    "de": {
        "title": "Willkommen bei FlingPort",
        "body": "Videos und Tabs auf dem TV, die Fernbedienung auf dem Computer.",
        "lang": "Sprache", "start": "Loslegen", "skip": "Überspringen",
    },
    "es": {
        "title": "Bienvenido a FlingPort",
        "body": "Vídeos y pestañas en la TV, el mando en el ordenador.",
        "lang": "Idioma", "start": "Empezar", "skip": "Omitir",
    },
    "it": {
        "title": "Benvenuto in FlingPort",
        "body": "Video e schede sulla TV, il telecomando sul computer.",
        "lang": "Lingua", "start": "Inizia", "skip": "Salta",
    },
    "ja": {
        "title": "FlingPortへようこそ",
        "body": "動画とタブはTVへ、リモコンはパソコンで。",
        "lang": "言語", "start": "始める", "skip": "スキップ",
    },
    "tr": {
        "title": "FlingPort'a hoş geldiniz",
        "body": "Videolar ve sekmeler TV'de, kumanda bilgisayarda.",
        "lang": "Dil", "start": "Başla", "skip": "Atla",
    },
    "nl": {
        "title": "Welkom bij FlingPort",
        "body": "Video's en tabbladen op de TV, de afstandsbediening op de computer.",
        "lang": "Taal", "start": "Aan de slag", "skip": "Overslaan",
    },
    "cs": {
        "title": "Vítejte ve FlingPort",
        "body": "Videa a karty na TV, ovladač na počítači.",
        "lang": "Jazyk", "start": "Začít", "skip": "Přeskočit",
    },
    "sv": {
        "title": "Välkommen till FlingPort",
        "body": "Videor och flikar på TV:n, fjärrkontrollen på datorn.",
        "lang": "Språk", "start": "Kom igång", "skip": "Hoppa över",
    },
    "ro": {
        "title": "Bun venit în FlingPort",
        "body": "Video și file pe TV, telecomanda pe computer.",
        "lang": "Limbă", "start": "Începe", "skip": "Omite",
    },
    "hu": {
        "title": "Üdvözli a FlingPort",
        "body": "Videók és lapok a TV-n, a távirányító a számítógépen.",
        "lang": "Nyelv", "start": "Kezdés", "skip": "Kihagyás",
    },
    "el": {
        "title": "Καλώς ήρθατε στο FlingPort",
        "body": "Βίντεο και καρτέλες στην TV, το τηλεχειριστήριο στον υπολογιστή.",
        "lang": "Γλώσσα", "start": "Έναρξη", "skip": "Παράλειψη",
    },
    "ar": {
        "title": "مرحبًا بك في FlingPort",
        "body": "الفيديوهات والتبويبات على التلفاز، وجهاز التحكم على الكمبيوتر.",
        "lang": "اللغة", "start": "ابدأ", "skip": "تخطّي",
    },
    "hi": {
        "title": "FlingPort में आपका स्वागत है",
        "body": "वीडियो और टैब टीवी पर, रिमोट कंप्यूटर पर।",
        "lang": "भाषा", "start": "शुरू करें", "skip": "छोड़ें",
    },
    "vi": {
        "title": "Chào mừng đến FlingPort",
        "body": "Video và tab trên TV, điều khiển trên máy tính.",
        "lang": "Ngôn ngữ", "start": "Bắt đầu", "skip": "Bỏ qua",
    },
    "id": {
        "title": "Selamat datang di FlingPort",
        "body": "Video dan tab di TV, remote di komputer.",
        "lang": "Bahasa", "start": "Mulai", "skip": "Lewati",
    },
    "th": {
        "title": "ยินดีต้อนรับสู่ FlingPort",
        "body": "วิดีโอและแท็บบนทีวี รีโมตบนคอมพิวเตอร์",
        "lang": "ภาษา", "start": "เริ่มต้น", "skip": "ข้าม",
    },
}

# Shared UI chrome: English → per-lang (subset of fr keys; rest fall back to EN at runtime)
CHROME = {
    "Language": {"de": "Sprache", "es": "Idioma", "it": "Lingua", "ja": "言語", "tr": "Dil", "nl": "Taal", "cs": "Jazyk", "sv": "Språk", "ro": "Limbă", "hu": "Nyelv", "el": "Γλώσσα", "ar": "اللغة", "hi": "भाषा", "vi": "Ngôn ngữ", "id": "Bahasa", "th": "ภาษา"},
    "Settings": {"de": "Einstellungen", "es": "Ajustes", "it": "Impostazioni", "ja": "設定", "tr": "Ayarlar", "nl": "Instellingen", "cs": "Nastavení", "sv": "Inställningar", "ro": "Setări", "hu": "Beállítások", "el": "Ρυθμίσεις", "ar": "الإعدادات", "hi": "सेटिंग्स", "vi": "Cài đặt", "id": "Pengaturan", "th": "การตั้งค่า"},
    "Skip": {"de": "Überspringen", "es": "Omitir", "it": "Salta", "ja": "スキップ", "tr": "Atla", "nl": "Overslaan", "cs": "Přeskočit", "sv": "Hoppa över", "ro": "Omite", "hu": "Kihagyás", "el": "Παράλειψη", "ar": "تخطّي", "hi": "छोड़ें", "vi": "Bỏ qua", "id": "Lewati", "th": "ข้าม"},
    "Get started": {"de": "Loslegen", "es": "Empezar", "it": "Inizia", "ja": "始める", "tr": "Başla", "nl": "Aan de slag", "cs": "Začít", "sv": "Kom igång", "ro": "Începe", "hu": "Kezdés", "el": "Έναρξη", "ar": "ابدأ", "hi": "शुरू करें", "vi": "Bắt đầu", "id": "Mulai", "th": "เริ่มต้น"},
    "Next": {"de": "Weiter", "es": "Siguiente", "it": "Avanti", "ja": "次へ", "tr": "İleri", "nl": "Volgende", "cs": "Další", "sv": "Nästa", "ro": "Înainte", "hu": "Tovább", "el": "Επόμενο", "ar": "التالي", "hi": "आगे", "vi": "Tiếp", "id": "Lanjut", "th": "ถัดไป"},
    "Done": {"de": "Fertig", "es": "Listo", "it": "Fatto", "ja": "完了", "tr": "Bitti", "nl": "Klaar", "cs": "Hotovo", "sv": "Klar", "ro": "Gata", "hu": "Kész", "el": "Έτοιμο", "ar": "تم", "hi": "हो गया", "vi": "Xong", "id": "Selesai", "th": "เสร็จ"},
    "Cancel": {"de": "Abbrechen", "es": "Cancelar", "it": "Annulla", "ja": "キャンセル", "tr": "İptal", "nl": "Annuleren", "cs": "Zrušit", "sv": "Avbryt", "ro": "Anulează", "hu": "Mégse", "el": "Ακύρωση", "ar": "إلغاء", "hi": "रद्द करें", "vi": "Hủy", "id": "Batal", "th": "ยกเลิก"},
    "Apply": {"de": "Übernehmen", "es": "Aplicar", "it": "Applica", "ja": "適用", "tr": "Uygula", "nl": "Toepassen", "cs": "Použít", "sv": "Tillämpa", "ro": "Aplică", "hu": "Alkalmaz", "el": "Εφαρμογή", "ar": "تطبيق", "hi": "लागू करें", "vi": "Áp dụng", "id": "Terapkan", "th": "ใช้"},
    "Menu": {"de": "Menü", "es": "Menú", "it": "Menu", "ja": "メニュー", "tr": "Menü", "nl": "Menu", "cs": "Menu", "sv": "Meny", "ro": "Meniu", "hu": "Menü", "el": "Μενού", "ar": "القائمة", "hi": "मेनू", "vi": "Menu", "id": "Menu", "th": "เมนู"},
    "Remote": {"de": "Fernbedienung", "es": "Mando", "it": "Telecomando", "ja": "リモコン", "tr": "Kumanda", "nl": "Afstandsbediening", "cs": "Ovladač", "sv": "Fjärrkontroll", "ro": "Telecomandă", "hu": "Távirányító", "el": "Τηλεχειριστήριο", "ar": "جهاز التحكم", "hi": "रिमोट", "vi": "Điều khiển", "id": "Remote", "th": "รีโมต"},
    "Casting": {"de": "Übertragung", "es": "Transmisión", "it": "Trasmissione", "ja": "キャスト", "tr": "Yayın", "nl": "Casten", "cs": "Vysílání", "sv": "Casting", "ro": "Difuzare", "hu": "Átvitel", "el": "Μετάδοση", "ar": "البث", "hi": "कास्टिंग", "vi": "Phát", "id": "Casting", "th": "แคสต์"},
    "Select TV": {"de": "TV wählen", "es": "Elegir TV", "it": "Scegli TV", "ja": "TVを選択", "tr": "TV seç", "nl": "TV kiezen", "cs": "Vybrat TV", "sv": "Välj TV", "ro": "Alege TV", "hu": "TV választása", "el": "Επιλογή TV", "ar": "اختر التلفاز", "hi": "टीवी चुनें", "vi": "Chọn TV", "id": "Pilih TV", "th": "เลือกทีวี"},
    "About": {"de": "Info", "es": "Acerca de", "it": "Informazioni", "ja": "情報", "tr": "Hakkında", "nl": "Over", "cs": "O aplikaci", "sv": "Om", "ro": "Despre", "hu": "Névjegy", "el": "Πληροφορίες", "ar": "حول", "hi": "परिचय", "vi": "Giới thiệu", "id": "Tentang", "th": "เกี่ยวกับ"},
    "General": {"de": "Allgemein", "es": "General", "it": "Generale", "ja": "一般", "tr": "Genel", "nl": "Algemeen", "cs": "Obecné", "sv": "Allmänt", "ro": "General", "hu": "Általános", "el": "Γενικά", "ar": "عام", "hi": "सामान्य", "vi": "Chung", "id": "Umum", "th": "ทั่วไป"},
    "Appearance": {"de": "Darstellung", "es": "Apariencia", "it": "Aspetto", "ja": "外観", "tr": "Görünüm", "nl": "Weergave", "cs": "Vzhled", "sv": "Utseende", "ro": "Aspect", "hu": "Megjelenés", "el": "Εμφάνιση", "ar": "المظهر", "hi": "दिखावट", "vi": "Giao diện", "id": "Tampilan", "th": "ลักษณะ"},
    "Theme": {"de": "Design", "es": "Tema", "it": "Tema", "ja": "テーマ", "tr": "Tema", "nl": "Thema", "cs": "Motiv", "sv": "Tema", "ro": "Temă", "hu": "Téma", "el": "Θέμα", "ar": "السمة", "hi": "थीम", "vi": "Chủ đề", "id": "Tema", "th": "ธีม"},
    "Auto": {"de": "Auto", "es": "Auto", "it": "Auto", "ja": "自動", "tr": "Otomatik", "nl": "Auto", "cs": "Auto", "sv": "Auto", "ro": "Auto", "hu": "Auto", "el": "Αυτόματο", "ar": "تلقائي", "hi": "ऑटो", "vi": "Tự động", "id": "Otomatis", "th": "อัตโนมัติ"},
    "Light": {"de": "Hell", "es": "Claro", "it": "Chiaro", "ja": "ライト", "tr": "Açık", "nl": "Licht", "cs": "Světlý", "sv": "Ljust", "ro": "Deschis", "hu": "Világos", "el": "Φωτεινό", "ar": "فاتح", "hi": "हल्का", "vi": "Sáng", "id": "Terang", "th": "สว่าง"},
    "Dark": {"de": "Dunkel", "es": "Oscuro", "it": "Scuro", "ja": "ダーク", "tr": "Koyu", "nl": "Donker", "cs": "Tmavý", "sv": "Mörkt", "ro": "Întunecat", "hu": "Sötét", "el": "Σκοτεινό", "ar": "داكن", "hi": " गहरा", "vi": "Tối", "id": "Gelap", "th": "มืด"},
    "As the system": {"de": "Wie das System", "es": "Como el sistema", "it": "Come il sistema", "ja": "システムに合わせる", "tr": "Sistem gibi", "nl": "Zoals het systeem", "cs": "Podle systému", "sv": "Som systemet", "ro": "Ca în sistem", "hu": "Rendszer szerint", "el": "Όπως το σύστημα", "ar": "مثل النظام", "hi": "सिस्टम के अनुसार", "vi": "Theo hệ thống", "id": "Ikuti sistem", "th": "ตามระบบ"},
    "Match system": {"de": "System folgen", "es": "Seguir el sistema", "it": "Come il sistema", "ja": "システムに合わせる", "tr": "Sistemi izle", "nl": "Systeem volgen", "cs": "Podle systému", "sv": "Följ systemet", "ro": "Urmează sistemul", "hu": "Rendszer szerint", "el": "Ακολούθησε το σύστημα", "ar": "مطابقة النظام", "hi": "सिस्टम से मिलाएँ", "vi": "Theo hệ thống", "id": "Ikuti sistem", "th": "ตามระบบ"},
    "How to use": {"de": "Anleitung", "es": "Cómo usar", "it": "Come si usa", "ja": "使い方", "tr": "Nasıl kullanılır", "nl": "Handleiding", "cs": "Jak na to", "sv": "Så fungerar det", "ro": "Cum se folosește", "hu": "Használat", "el": "Οδηγίες", "ar": "طريقة الاستخدام", "hi": "कैसे उपयोग करें", "vi": "Cách dùng", "id": "Cara pakai", "th": "วิธีใช้"},
    "Mini apps": {"de": "Mini-Apps", "es": "Mini apps", "it": "Mini app", "ja": "ミニアプリ", "tr": "Mini uygulamalar", "nl": "Mini-apps", "cs": "Miniaplikace", "sv": "Miniappar", "ro": "Mini-aplicații", "hu": "Miniappok", "el": "Μίνι εφαρμογές", "ar": "تطبيقات مصغّرة", "hi": "मिनी ऐप", "vi": "Ứng dụng nhỏ", "id": "Mini aplikasi", "th": "มินิแอป"},
    "Online": {"de": "Online", "es": "En línea", "it": "Online", "ja": "オンライン", "tr": "Çevrimiçi", "nl": "Online", "cs": "Online", "sv": "Online", "ro": "Online", "hu": "Online", "el": "Σε σύνδεση", "ar": "متصل", "hi": "ऑनलाइन", "vi": "Trực tuyến", "id": "Online", "th": "ออนไลน์"},
    "Offline": {"de": "Offline", "es": "Sin conexión", "it": "Offline", "ja": "オフライン", "tr": "Çevrimdışı", "nl": "Offline", "cs": "Offline", "sv": "Offline", "ro": "Offline", "hu": "Offline", "el": "Εκτός σύνδεσης", "ar": "غير متصل", "hi": "ऑफ़लाइन", "vi": "Ngoại tuyến", "id": "Offline", "th": "ออฟไลน์"},
    "Pair": {"de": "Koppeln", "es": "Emparejar", "it": "Associa", "ja": "ペアリング", "tr": "Eşleştir", "nl": "Koppelen", "cs": "Spárovat", "sv": "Parkoppla", "ro": "Asociază", "hu": "Párosítás", "el": "Ζεύξη", "ar": "إقران", "hi": "पेयर करें", "vi": "Ghép nối", "id": "Pasangkan", "th": "จับคู่"},
    "Volume": {"de": "Lautstärke", "es": "Volumen", "it": "Volume", "ja": "音量", "tr": "Ses", "nl": "Volume", "cs": "Hlasitost", "sv": "Volym", "ro": "Volum", "hu": "Hangerő", "el": "Ένταση", "ar": "مستوى الصوت", "hi": "आवाज़", "vi": "Âm lượng", "id": "Volume", "th": "เสียง"},
    "Mute": {"de": "Stumm", "es": "Silencio", "it": "Muto", "ja": "ミュート", "tr": "Sessiz", "nl": "Dempen", "cs": "Ztlumit", "sv": "Tysta", "ro": "Mut", "hu": "Némítás", "el": "Σίγαση", "ar": "كتم", "hi": "म्यूट", "vi": "Tắt tiếng", "id": "Bisukan", "th": "ปิดเสียง"},
    "Power": {"de": "Ein/Aus", "es": "Encendido", "it": "Accensione", "ja": "電源", "tr": "Güç", "nl": "Aan/uit", "cs": "Napájení", "sv": "Ström", "ro": "Alimentare", "hu": "Bekapcsolás", "el": "Τροφοδοσία", "ar": "الطاقة", "hi": "पावर", "vi": "Nguồn", "id": "Daya", "th": "เปิด/ปิด"},
    "Back": {"de": "Zurück", "es": "Atrás", "it": "Indietro", "ja": "戻る", "tr": "Geri", "nl": "Terug", "cs": "Zpět", "sv": "Tillbaka", "ro": "Înapoi", "hu": "Vissza", "el": "Πίσω", "ar": "رجوع", "hi": "वापस", "vi": "Quay lại", "id": "Kembali", "th": "กลับ"},
    "Home": {"de": "Start", "es": "Inicio", "it": "Home", "ja": "ホーム", "tr": "Ana sayfa", "nl": "Home", "cs": "Domů", "sv": "Hem", "ro": "Acasă", "hu": "Kezdőlap", "el": "Αρχική", "ar": "الرئيسية", "hi": "होम", "vi": "Trang chủ", "id": "Beranda", "th": "หน้าแรก"},
    "Search": {"de": "Suchen", "es": "Buscar", "it": "Cerca", "ja": "検索", "tr": "Ara", "nl": "Zoeken", "cs": "Hledat", "sv": "Sök", "ro": "Caută", "hu": "Keresés", "el": "Αναζήτηση", "ar": "بحث", "hi": "खोजें", "vi": "Tìm", "id": "Cari", "th": "ค้นหา"},
    "Restarts FlingPort": {"de": "Startet FlingPort neu", "es": "Reinicia FlingPort", "it": "Riavvia FlingPort", "ja": "FlingPortを再起動します", "tr": "FlingPort'u yeniden başlatır", "nl": "Herstart FlingPort", "cs": "Restartuje FlingPort", "sv": "Startar om FlingPort", "ro": "Repornește FlingPort", "hu": "Újraindítja a FlingPortot", "el": "Επανεκκινεί το FlingPort", "ar": "يعيد تشغيل FlingPort", "hi": "FlingPort पुनः आरंभ करता है", "vi": "Khởi động lại FlingPort", "id": "Menyalakan ulang FlingPort", "th": "รีสตาร์ท FlingPort"},
    "Welcome to FlingPort": {"de": "Willkommen bei FlingPort", "es": "Bienvenido a FlingPort", "it": "Benvenuto in FlingPort", "ja": "FlingPortへようこそ", "tr": "FlingPort'a hoş geldiniz", "nl": "Welkom bij FlingPort", "cs": "Vítejte ve FlingPort", "sv": "Välkommen till FlingPort", "ro": "Bun venit în FlingPort", "hu": "Üdvözli a FlingPort", "el": "Καλώς ήρθατε στο FlingPort", "ar": "مرحبًا بك في FlingPort", "hi": "FlingPort में आपका स्वागत है", "vi": "Chào mừng đến FlingPort", "id": "Selamat datang di FlingPort", "th": "ยินดีต้อนรับสู่ FlingPort"},
    "Videos and tabs on the TV, the TV's remote on your computer.": {
        "de": "Videos und Tabs auf dem TV, die Fernbedienung auf dem Computer.",
        "es": "Vídeos y pestañas en la TV, el mando en el ordenador.",
        "it": "Video e schede sulla TV, il telecomando sul computer.",
        "ja": "動画とタブはTVへ、リモコンはパソコンで。",
        "tr": "Videolar ve sekmeler TV'de, kumanda bilgisayarda.",
        "nl": "Video's en tabbladen op de TV, de afstandsbediening op de computer.",
        "cs": "Videa a karty na TV, ovladač na počítači.",
        "sv": "Videor och flikar på TV:n, fjärrkontrollen på datorn.",
        "ro": "Video și file pe TV, telecomanda pe computer.",
        "hu": "Videók és lapok a TV-n, a távirányító a számítógépen.",
        "el": "Βίντεο και καρτέλες στην TV, το τηλεχειριστήριο στον υπολογιστή.",
        "ar": "الفيديوهات والتبويبات على التلفاز، وجهاز التحكم على الكمبيوتر.",
        "hi": "वीडियो और टैब टीवी पर, रिमोट कंप्यूटर पर।",
        "vi": "Video và tab trên TV, điều khiển trên máy tính.",
        "id": "Video dan tab di TV, remote di komputer.",
        "th": "วิดีโอและแท็บบนทีวี รีโมตบนคอมพิวเตอร์",
    },
}

CODES = list(WELCOME.keys())


def build(code: str) -> dict:
    by_en = {}
    for en, langs in CHROME.items():
        if code in langs:
            by_en[en] = langs[code]
    # also map welcome body variants if present in KEYS
    w = WELCOME[code]
    by_en.setdefault("Language", w["lang"])
    by_en.setdefault("Get started", w["start"])
    by_en.setdefault("Skip", w["skip"])
    by_en.setdefault("Welcome to FlingPort", w["title"])
    return {"code": code, "by_en": by_en, "welcome": w}


def main():
    written = []
    for code in CODES:
        path = DIR / f"{code}.json"
        if path.exists() and path.stat().st_size > 2000:
            # keep richer bot packs
            continue
        data = build(code)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written.append((code, len(data["by_en"])))
    print("wrote", written)


if __name__ == "__main__":
    main()
