// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;

/** Supported UI languages and English→locale maps for non-ru/en.
 *  Missing keys fall back to English in {@link L#t}. */
final class LangPacks {
    private LangPacks() {}

    /** code → native name (picker labels, never translated). */
    static final Map<String, String> NATIVE;
    /** Ordered list of supported codes (same order as NATIVE). */
    static final String[] CODES;
    /** code → “Continue in …” for the welcome screen. */
    static final Map<String, String> CONTINUE;
    private static final Map<String, Map<String, String>> BY_EN = new HashMap<>();

    static {
        Map<String, String> nativeNames = new LinkedHashMap<>();
        nativeNames.put("en", "English");
        nativeNames.put("ru", "Русский");
        nativeNames.put("uk", "Українська");
        nativeNames.put("pl", "Polski");
        nativeNames.put("de", "Deutsch");
        nativeNames.put("fr", "Français");
        nativeNames.put("es", "Español");
        nativeNames.put("pt", "Português");
        nativeNames.put("it", "Italiano");
        nativeNames.put("nl", "Nederlands");
        nativeNames.put("cs", "Čeština");
        nativeNames.put("tr", "Türkçe");
        nativeNames.put("sv", "Svenska");
        nativeNames.put("ro", "Română");
        nativeNames.put("hu", "Magyar");
        nativeNames.put("el", "Ελληνικά");
        nativeNames.put("ar", "العربية");
        nativeNames.put("hi", "हिन्दी");
        nativeNames.put("zh", "中文");
        nativeNames.put("ja", "日本語");
        nativeNames.put("ko", "한국어");
        nativeNames.put("vi", "Tiếng Việt");
        nativeNames.put("id", "Bahasa Indonesia");
        nativeNames.put("th", "ไทย");
        NATIVE = Collections.unmodifiableMap(nativeNames);
        CODES = nativeNames.keySet().toArray(new String[0]);

        Map<String, String> cont = new HashMap<>();
        cont.put("en", "Continue in English");
        cont.put("ru", "Продолжить на русском");
        cont.put("uk", "Продовжити українською");
        cont.put("pl", "Kontynuuj po polsku");
        cont.put("de", "Weiter auf Deutsch");
        cont.put("fr", "Continuer en français");
        cont.put("es", "Continuar en español");
        cont.put("pt", "Continuar em português");
        cont.put("it", "Continua in italiano");
        cont.put("nl", "Doorgaan in het Nederlands");
        cont.put("cs", "Pokračovat česky");
        cont.put("tr", "Türkçe devam et");
        cont.put("sv", "Fortsätt på svenska");
        cont.put("ro", "Continuă în română");
        cont.put("hu", "Folytatás magyarul");
        cont.put("el", "Συνέχεια στα ελληνικά");
        cont.put("ar", "المتابعة بالعربية");
        cont.put("hi", "हिन्दी में जारी रखें");
        cont.put("zh", "用中文继续");
        cont.put("ja", "日本語で続ける");
        cont.put("ko", "한국어로 계속");
        cont.put("vi", "Tiếp tục bằng tiếng Việt");
        cont.put("id", "Lanjutkan dalam Bahasa Indonesia");
        cont.put("th", "ดำเนินการต่อเป็นภาษาไทย");
        CONTINUE = Collections.unmodifiableMap(cont);
    }

    /** Shared English keys (index-aligned with each language array). */
    private static final String[] KEYS = {
            "Language", "Settings", "Skip", "Continue…", "Remote", "Tips", "Done", "Next", "Cancel",
            "Add", "Close", "Back", "Home", "Volume", "Mute", "Pause", "Play", "Search", "Apps",
            "Theme", "Light", "Dark", "Auto", "Error", "Save", "Open", "Install", "Update", "Help",
            "About the project", "Power", "Up", "Down", "Left", "Right", "Pair", "Link", "Cast",
            "TV", "Wi‑Fi", "Retry", "Later", "Forget", "Reset", "Password", "Name", "Size", "Version",
            "Stop", "Clear", "Uninstall", "Show", "Hide", "Always", "Off", "On", "Music", "Games",
            "Mouse", "Keyboard", "Gamepad", "Screenshot", "Online", "Not answering", "Connecting…",
            "Got it", "How to use", "First steps", "Appearance", "Updates", "Info", "Model", "Screen",
            "Memory", "Storage", "Permissions", "All", "User", "System", "Disabled", "Choose",
            "Start", "Check", "Allow", "Ask again", "Reconnect", "As in the system", "Accent colour",
            "Subtitles", "Sleep timer", "Now playing", "Cast a video", "Your TV", "Full guide",
            "Show the tips again", "Check for updates", "Open-source licences", "What's new",
            "Remote access", "Menu"
    };

    private static final String[] DE = {
            "Sprache", "Einstellungen", "Überspringen", "Weiter…", "Fernbedienung", "Tipps", "Fertig", "Weiter", "Abbrechen",
            "Hinzufügen", "Schließen", "Zurück", "Startseite", "Lautstärke", "Stumm", "Pause", "Wiedergeben", "Suche", "Apps",
            "Design", "Hell", "Dunkel", "Auto", "Fehler", "Speichern", "Öffnen", "Installieren", "Aktualisieren", "Hilfe",
            "Über das Projekt", "Ein/Aus", "Hoch", "Runter", "Links", "Rechts", "Koppeln", "Link", "Senden",
            "TV", "WLAN", "Erneut", "Später", "Vergessen", "Zurücksetzen", "Passwort", "Name", "Größe", "Version",
            "Stopp", "Leeren", "Deinstallieren", "Anzeigen", "Ausblenden", "Immer", "Aus", "An", "Musik", "Spiele",
            "Maus", "Tastatur", "Gamepad", "Screenshot", "Online", "Keine Antwort", "Verbinden…",
            "Verstanden", "So geht’s", "Erste Schritte", "Erscheinungsbild", "Updates", "Info", "Modell", "Bildschirm",
            "Arbeitsspeicher", "Speicher", "Berechtigungen", "Alle", "Benutzer", "System", "Deaktiviert", "Auswählen",
            "Start", "Prüfen", "Erlauben", "Nochmal fragen", "Neu verbinden", "Wie im System", "Akzentfarbe",
            "Untertitel", "Schlaf-Timer", "Gerade läuft", "Video senden", "Ihr Fernseher", "Vollständige Anleitung",
            "Tipps erneut zeigen", "Nach Updates suchen", "Open-Source-Lizenzen", "Neuigkeiten",
            "Fernzugriff", "Menü"
    };
    private static final String[] FR = {
            "Langue", "Réglages", "Passer", "Continuer…", "Télécommande", "Astuces", "Terminé", "Suivant", "Annuler",
            "Ajouter", "Fermer", "Retour", "Accueil", "Volume", "Muet", "Pause", "Lecture", "Recherche", "Applis",
            "Thème", "Clair", "Sombre", "Auto", "Erreur", "Enregistrer", "Ouvrir", "Installer", "Mettre à jour", "Aide",
            "À propos du projet", "Marche/Arrêt", "Haut", "Bas", "Gauche", "Droite", "Associer", "Lien", "Diffuser",
            "TV", "Wi‑Fi", "Réessayer", "Plus tard", "Oublier", "Réinitialiser", "Mot de passe", "Nom", "Taille", "Version",
            "Arrêt", "Effacer", "Désinstaller", "Afficher", "Masquer", "Toujours", "Désactivé", "Activé", "Musique", "Jeux",
            "Souris", "Clavier", "Manette", "Capture d’écran", "En ligne", "Ne répond pas", "Connexion…",
            "Compris", "Mode d’emploi", "Premiers pas", "Apparence", "Mises à jour", "Infos", "Modèle", "Écran",
            "Mémoire", "Stockage", "Autorisations", "Tout", "Utilisateur", "Système", "Désactivé", "Choisir",
            "Démarrer", "Vérifier", "Autoriser", "Redemander", "Reconnecter", "Comme le système", "Couleur d’accent",
            "Sous-titres", "Minuteur de veille", "En cours", "Envoyer une vidéo", "Votre TV", "Guide complet",
            "Réafficher les astuces", "Rechercher des mises à jour", "Licences open source", "Nouveautés",
            "Accès distant", "Menu"
    };
    private static final String[] ES = {
            "Idioma", "Ajustes", "Omitir", "Continuar…", "Mando", "Consejos", "Listo", "Siguiente", "Cancelar",
            "Añadir", "Cerrar", "Atrás", "Inicio", "Volumen", "Silencio", "Pausa", "Reproducir", "Buscar", "Apps",
            "Tema", "Claro", "Oscuro", "Auto", "Error", "Guardar", "Abrir", "Instalar", "Actualizar", "Ayuda",
            "Sobre el proyecto", "Encendido", "Arriba", "Abajo", "Izquierda", "Derecha", "Emparejar", "Enlace", "Enviar",
            "TV", "Wi‑Fi", "Reintentar", "Más tarde", "Olvidar", "Restablecer", "Contraseña", "Nombre", "Tamaño", "Versión",
            "Detener", "Borrar", "Desinstalar", "Mostrar", "Ocultar", "Siempre", "Desactivado", "Activado", "Música", "Juegos",
            "Ratón", "Teclado", "Mando de juego", "Captura", "En línea", "No responde", "Conectando…",
            "Entendido", "Cómo usar", "Primeros pasos", "Apariencia", "Actualizaciones", "Info", "Modelo", "Pantalla",
            "Memoria", "Almacenamiento", "Permisos", "Todo", "Usuario", "Sistema", "Desactivado", "Elegir",
            "Empezar", "Comprobar", "Permitir", "Preguntar otra vez", "Reconectar", "Como el sistema", "Color de acento",
            "Subtítulos", "Temporizador de sueño", "Reproduciendo", "Enviar un vídeo", "Tu televisor", "Guía completa",
            "Mostrar consejos otra vez", "Buscar actualizaciones", "Licencias de código abierto", "Novedades",
            "Acceso remoto", "Menú"
    };
    private static final String[] PT = {
            "Idioma", "Definições", "Saltar", "Continuar…", "Comando", "Dicas", "Concluído", "Seguinte", "Cancelar",
            "Adicionar", "Fechar", "Voltar", "Início", "Volume", "Mudo", "Pausa", "Reproduzir", "Pesquisar", "Apps",
            "Tema", "Claro", "Escuro", "Auto", "Erro", "Guardar", "Abrir", "Instalar", "Atualizar", "Ajuda",
            "Sobre o projeto", "Ligar", "Cima", "Baixo", "Esquerda", "Direita", "Emparelhar", "Ligação", "Enviar",
            "TV", "Wi‑Fi", "Tentar de novo", "Mais tarde", "Esquecer", "Repor", "Palavra-passe", "Nome", "Tamanho", "Versão",
            "Parar", "Limpar", "Desinstalar", "Mostrar", "Ocultar", "Sempre", "Desligado", "Ligado", "Música", "Jogos",
            "Rato", "Teclado", "Comando", "Captura de ecrã", "Online", "Sem resposta", "A ligar…",
            "Entendi", "Como usar", "Primeiros passos", "Aspeto", "Atualizações", "Info", "Modelo", "Ecrã",
            "Memória", "Armazenamento", "Permissões", "Tudo", "Utilizador", "Sistema", "Desativado", "Escolher",
            "Começar", "Verificar", "Permitir", "Perguntar outra vez", "Religar", "Como no sistema", "Cor de destaque",
            "Legendas", "Temporizador de sono", "A reproduzir", "Enviar um vídeo", "A sua TV", "Guia completo",
            "Mostrar dicas outra vez", "Procurar atualizações", "Licenças open source", "Novidades",
            "Acesso remoto", "Menu"
    };
    private static final String[] IT = {
            "Lingua", "Impostazioni", "Salta", "Continua…", "Telecomando", "Suggerimenti", "Fatto", "Avanti", "Annulla",
            "Aggiungi", "Chiudi", "Indietro", "Home", "Volume", "Muto", "Pausa", "Riproduci", "Cerca", "App",
            "Tema", "Chiaro", "Scuro", "Auto", "Errore", "Salva", "Apri", "Installa", "Aggiorna", "Aiuto",
            "Sul progetto", "Accensione", "Su", "Giù", "Sinistra", "Destra", "Associa", "Link", "Invia",
            "TV", "Wi‑Fi", "Riprova", "Più tardi", "Dimentica", "Reimposta", "Password", "Nome", "Dimensione", "Versione",
            "Stop", "Cancella", "Disinstalla", "Mostra", "Nascondi", "Sempre", "Spento", "Acceso", "Musica", "Giochi",
            "Mouse", "Tastiera", "Gamepad", "Screenshot", "Online", "Non risponde", "Connessione…",
            "Capito", "Come si usa", "Primi passi", "Aspetto", "Aggiornamenti", "Info", "Modello", "Schermo",
            "Memoria", "Archiviazione", "Autorizzazioni", "Tutto", "Utente", "Sistema", "Disattivato", "Scegli",
            "Inizia", "Verifica", "Consenti", "Chiedi di nuovo", "Riconnetti", "Come nel sistema", "Colore accento",
            "Sottotitoli", "Timer di spegnimento", "In riproduzione", "Invia un video", "La tua TV", "Guida completa",
            "Mostra di nuovo i suggerimenti", "Cerca aggiornamenti", "Licenze open source", "Novità",
            "Accesso remoto", "Menu"
    };
    private static final String[] PL = {
            "Język", "Ustawienia", "Pomiń", "Kontynuuj…", "Pilot", "Wskazówki", "Gotowe", "Dalej", "Anuluj",
            "Dodaj", "Zamknij", "Wstecz", "Start", "Głośność", "Wycisz", "Pauza", "Odtwórz", "Szukaj", "Aplikacje",
            "Motyw", "Jasny", "Ciemny", "Auto", "Błąd", "Zapisz", "Otwórz", "Zainstaluj", "Aktualizuj", "Pomoc",
            "O projekcie", "Zasilanie", "W górę", "W dół", "W lewo", "W prawo", "Sparuj", "Link", "Wyślij",
            "TV", "Wi‑Fi", "Ponów", "Później", "Zapomnij", "Resetuj", "Hasło", "Nazwa", "Rozmiar", "Wersja",
            "Stop", "Wyczyść", "Odinstaluj", "Pokaż", "Ukryj", "Zawsze", "Wył.", "Wł.", "Muzyka", "Gry",
            "Mysz", "Klawiatura", "Gamepad", "Zrzut ekranu", "Online", "Brak odpowiedzi", "Łączenie…",
            "Rozumiem", "Jak korzystać", "Pierwsze kroki", "Wygląd", "Aktualizacje", "Info", "Model", "Ekran",
            "Pamięć", "Pamięć masowa", "Uprawnienia", "Wszystkie", "Użytkownika", "Systemowe", "Wyłączone", "Wybierz",
            "Start", "Sprawdź", "Zezwól", "Zapytaj ponownie", "Połącz ponownie", "Jak w systemie", "Kolor akcentu",
            "Napisy", "Wyłącznik czasowy", "Teraz odtwarzane", "Wyślij wideo", "Twój telewizor", "Pełny przewodnik",
            "Pokaż wskazówki ponownie", "Sprawdź aktualizacje", "Licencje open source", "Nowości",
            "Dostęp zdalny", "Menu"
    };
    private static final String[] UK = {
            "Мова", "Налаштування", "Пропустити", "Продовжити…", "Пульт", "Підказки", "Готово", "Далі", "Скасувати",
            "Додати", "Закрити", "Назад", "Додому", "Гучність", "Без звуку", "Пауза", "Відтворити", "Пошук", "Програми",
            "Тема", "Світла", "Темна", "Авто", "Помилка", "Зберегти", "Відкрити", "Встановити", "Оновити", "Довідка",
            "Про проєкт", "Живлення", "Вгору", "Вниз", "Ліворуч", "Праворуч", "Зв’язати", "Посилання", "Надіслати",
            "ТВ", "Wi‑Fi", "Повторити", "Пізніше", "Забути", "Скинути", "Пароль", "Назва", "Розмір", "Версія",
            "Стоп", "Очистити", "Видалити", "Показати", "Сховати", "Завжди", "Вимк.", "Увімк.", "Музика", "Ігри",
            "Миша", "Клавіатура", "Геймпад", "Знімок екрана", "В мережі", "Не відповідає", "Підключення…",
            "Зрозуміло", "Як користуватися", "Перші кроки", "Оформлення", "Оновлення", "Відомості", "Модель", "Екран",
            "Пам’ять", "Сховище", "Дозволи", "Усі", "Користувацькі", "Системні", "Вимкнені", "Вибрати",
            "Почати", "Перевірити", "Дозволити", "Запитати ще раз", "Перепідключити", "Як у системі", "Колір акценту",
            "Субтитри", "Таймер сну", "Зараз грає", "Надіслати відео", "Ваш телевізор", "Повна інструкція",
            "Показати підказки знову", "Перевірити оновлення", "Ліцензії відкритого ПЗ", "Що нового",
            "Віддалений доступ", "Меню"
    };
    private static final String[] TR = {
            "Dil", "Ayarlar", "Atla", "Devam…", "Kumanda", "İpuçları", "Bitti", "İleri", "İptal",
            "Ekle", "Kapat", "Geri", "Ana sayfa", "Ses", "Sessiz", "Duraklat", "Oynat", "Ara", "Uygulamalar",
            "Tema", "Açık", "Koyu", "Otomatik", "Hata", "Kaydet", "Aç", "Yükle", "Güncelle", "Yardım",
            "Proje hakkında", "Güç", "Yukarı", "Aşağı", "Sol", "Sağ", "Eşleştir", "Bağlantı", "Gönder",
            "TV", "Wi‑Fi", "Yeniden dene", "Sonra", "Unut", "Sıfırla", "Parola", "Ad", "Boyut", "Sürüm",
            "Durdur", "Temizle", "Kaldır", "Göster", "Gizle", "Her zaman", "Kapalı", "Açık", "Müzik", "Oyunlar",
            "Fare", "Klavye", "Oyun kolu", "Ekran görüntüsü", "Çevrimiçi", "Yanıt yok", "Bağlanıyor…",
            "Anladım", "Nasıl kullanılır", "İlk adımlar", "Görünüm", "Güncellemeler", "Bilgi", "Model", "Ekran",
            "Bellek", "Depolama", "İzinler", "Tümü", "Kullanıcı", "Sistem", "Devre dışı", "Seç",
            "Başla", "Kontrol et", "İzin ver", "Yeniden sor", "Yeniden bağlan", "Sistemdeki gibi", "Vurgu rengi",
            "Altyazılar", "Uyku zamanlayıcısı", "Şimdi oynatılıyor", "Video gönder", "Televizyonunuz", "Tam kılavuz",
            "İpuçlarını yeniden göster", "Güncellemeleri denetle", "Açık kaynak lisansları", "Yenilikler",
            "Uzaktan erişim", "Menü"
    };
    private static final String[] ZH = {
            "语言", "设置", "跳过", "继续…", "遥控器", "提示", "完成", "下一步", "取消",
            "添加", "关闭", "返回", "主页", "音量", "静音", "暂停", "播放", "搜索", "应用",
            "主题", "浅色", "深色", "自动", "错误", "保存", "打开", "安装", "更新", "帮助",
            "关于项目", "电源", "上", "下", "左", "右", "配对", "链接", "投送",
            "电视", "Wi‑Fi", "重试", "稍后", "忘记", "重置", "密码", "名称", "大小", "版本",
            "停止", "清除", "卸载", "显示", "隐藏", "始终", "关", "开", "音乐", "游戏",
            "鼠标", "键盘", "手柄", "截图", "在线", "无响应", "正在连接…",
            "知道了", "使用方法", "第一步", "外观", "更新", "信息", "型号", "屏幕",
            "内存", "存储", "权限", "全部", "用户", "系统", "已禁用", "选择",
            "开始", "检查", "允许", "再问一次", "重新连接", "跟随系统", "强调色",
            "字幕", "睡眠定时", "正在播放", "发送视频", "您的电视", "完整指南",
            "再次显示提示", "检查更新", "开源许可", "更新内容",
            "远程访问", "菜单"
    };
    private static final String[] JA = {
            "言語", "設定", "スキップ", "続ける…", "リモコン", "ヒント", "完了", "次へ", "キャンセル",
            "追加", "閉じる", "戻る", "ホーム", "音量", "ミュート", "一時停止", "再生", "検索", "アプリ",
            "テーマ", "ライト", "ダーク", "自動", "エラー", "保存", "開く", "インストール", "更新", "ヘルプ",
            "プロジェクトについて", "電源", "上", "下", "左", "右", "ペアリング", "リンク", "キャスト",
            "テレビ", "Wi‑Fi", "再試行", "後で", "忘れる", "リセット", "パスワード", "名前", "サイズ", "バージョン",
            "停止", "消去", "アンインストール", "表示", "非表示", "常に", "オフ", "オン", "音楽", "ゲーム",
            "マウス", "キーボード", "ゲームパッド", "スクリーンショット", "オンライン", "応答なし", "接続中…",
            "了解", "使い方", "最初の手順", "外観", "アップデート", "情報", "モデル", "画面",
            "メモリ", "ストレージ", "権限", "すべて", "ユーザー", "システム", "無効", "選択",
            "開始", "確認", "許可", "もう一度尋ねる", "再接続", "システムに合わせる", "アクセントカラー",
            "字幕", "スリープタイマー", "再生中", "動画を送信", "テレビ", "完全ガイド",
            "ヒントを再表示", "アップデートを確認", "オープンソースライセンス", "新着情報",
            "リモートアクセス", "メニュー"
    };
    private static final String[] KO = {
            "언어", "설정", "건너뛰기", "계속…", "리모컨", "팁", "완료", "다음", "취소",
            "추가", "닫기", "뒤로", "홈", "볼륨", "음소거", "일시정지", "재생", "검색", "앱",
            "테마", "밝게", "어둡게", "자동", "오류", "저장", "열기", "설치", "업데이트", "도움말",
            "프로젝트 정보", "전원", "위", "아래", "왼쪽", "오른쪽", "연결", "링크", "전송",
            "TV", "Wi‑Fi", "다시 시도", "나중에", "잊기", "초기화", "비밀번호", "이름", "크기", "버전",
            "중지", "지우기", "제거", "표시", "숨기기", "항상", "끔", "켬", "음악", "게임",
            "마우스", "키보드", "게임패드", "스크린샷", "온라인", "응답 없음", "연결 중…",
            "알겠어요", "사용 방법", "첫 단계", "모양", "업데이트", "정보", "모델", "화면",
            "메모리", "저장공간", "권한", "전체", "사용자", "시스템", "사용 안 함", "선택",
            "시작", "확인", "허용", "다시 묻기", "다시 연결", "시스템 따름", "강조 색",
            "자막", "절전 타이머", "지금 재생 중", "동영상 보내기", "내 TV", "전체 안내",
            "팁 다시 보기", "업데이트 확인", "오픈소스 라이선스", "새로운 기능",
            "원격 액세스", "메뉴"
    };
    private static final String[] NL = {
            "Taal", "Instellingen", "Overslaan", "Doorgaan…", "Afstandsbediening", "Tips", "Klaar", "Volgende", "Annuleren",
            "Toevoegen", "Sluiten", "Terug", "Home", "Volume", "Dempen", "Pauze", "Afspelen", "Zoeken", "Apps",
            "Thema", "Licht", "Donker", "Auto", "Fout", "Opslaan", "Openen", "Installeren", "Bijwerken", "Help",
            "Over het project", "Aan/uit", "Omhoog", "Omlaag", "Links", "Rechts", "Koppelen", "Link", "Casten",
            "TV", "Wi‑Fi", "Opnieuw", "Later", "Vergeten", "Resetten", "Wachtwoord", "Naam", "Grootte", "Versie",
            "Stop", "Wissen", "Verwijderen", "Tonen", "Verbergen", "Altijd", "Uit", "Aan", "Muziek", "Games",
            "Muis", "Toetsenbord", "Gamepad", "Screenshot", "Online", "Geen antwoord", "Verbinden…",
            "Begrepen", "Hoe te gebruiken", "Eerste stappen", "Uiterlijk", "Updates", "Info", "Model", "Scherm",
            "Geheugen", "Opslag", "Machtigingen", "Alles", "Gebruiker", "Systeem", "Uitgeschakeld", "Kiezen",
            "Start", "Controleren", "Toestaan", "Opnieuw vragen", "Opnieuw verbinden", "Zoals in het systeem", "Accentkleur",
            "Ondertitels", "Slaaptimer", "Nu afspelen", "Video verzenden", "Uw tv", "Volledige gids",
            "Tips opnieuw tonen", "Controleren op updates", "Open-sourcelicenties", "Nieuw",
            "Extern toegang", "Menu"
    };
    private static final String[] CS = {
            "Jazyk", "Nastavení", "Přeskočit", "Pokračovat…", "Ovladač", "Tipy", "Hotovo", "Další", "Zrušit",
            "Přidat", "Zavřít", "Zpět", "Domů", "Hlasitost", "Ztlumit", "Pauza", "Přehrát", "Hledat", "Aplikace",
            "Motiv", "Světlý", "Tmavý", "Auto", "Chyba", "Uložit", "Otevřít", "Nainstalovat", "Aktualizovat", "Nápověda",
            "O projektu", "Napájení", "Nahoru", "Dolů", "Doleva", "Doprava", "Spárovat", "Odkaz", "Odeslat",
            "TV", "Wi‑Fi", "Znovu", "Později", "Zapomenout", "Obnovit", "Heslo", "Název", "Velikost", "Verze",
            "Stop", "Vymazat", "Odinstalovat", "Zobrazit", "Skrýt", "Vždy", "Vypnuto", "Zapnuto", "Hudba", "Hry",
            "Myš", "Klávesnice", "Gamepad", "Snímek obrazovky", "Online", "Neodpovídá", "Připojování…",
            "Rozumím", "Jak používat", "První kroky", "Vzhled", "Aktualizace", "Info", "Model", "Obrazovka",
            "Paměť", "Úložiště", "Oprávnění", "Vše", "Uživatelské", "Systémové", "Zakázáno", "Vybrat",
            "Start", "Zkontrolovat", "Povolit", "Zeptat se znovu", "Znovu připojit", "Podle systému", "Barva zvýraznění",
            "Titulky", "Časovač spánku", "právě hraje", "Odeslat video", "Váš televizor", "Úplný návod",
            "Zobrazit tipy znovu", "Zkontrolovat aktualizace", "Licence open source", "Novinky",
            "Vzdálený přístup", "Menu"
    };
    private static final String[] SV = {
            "Språk", "Inställningar", "Hoppa över", "Fortsätt…", "Fjärrkontroll", "Tips", "Klar", "Nästa", "Avbryt",
            "Lägg till", "Stäng", "Tillbaka", "Hem", "Volym", "Ljud av", "Paus", "Spela", "Sök", "Appar",
            "Tema", "Ljust", "Mörkt", "Auto", "Fel", "Spara", "Öppna", "Installera", "Uppdatera", "Hjälp",
            "Om projektet", "Ström", "Upp", "Ner", "Vänster", "Höger", "Parkoppla", "Länk", "Skicka",
            "TV", "Wi‑Fi", "Försök igen", "Senare", "Glöm", "Återställ", "Lösenord", "Namn", "Storlek", "Version",
            "Stopp", "Rensa", "Avinstallera", "Visa", "Dölj", "Alltid", "Av", "På", "Musik", "Spel",
            "Mus", "Tangentbord", "Handkontroll", "Skärmbild", "Online", "Svarar inte", "Ansluter…",
            "Jag förstår", "Så här använder du", "Första stegen", "Utseende", "Uppdateringar", "Info", "Modell", "Skärm",
            "Minne", "Lagring", "Behörigheter", "Alla", "Användare", "System", "Inaktiverad", "Välj",
            "Starta", "Kontrollera", "Tillåt", "Fråga igen", "Anslut igen", "Som i systemet", "Accentfärg",
            "Undertexter", "Vilolägestimer", "Spelas nu", "Skicka en video", "Din TV", "Fullständig guide",
            "Visa tips igen", "Sök efter uppdateringar", "Licenser för öppen källkod", "Nyheter",
            "Fjärråtkomst", "Meny"
    };
    private static final String[] RO = {
            "Limbă", "Setări", "Omite", "Continuă…", "Telecomandă", "Sfaturi", "Gata", "Înainte", "Anulează",
            "Adaugă", "Închide", "Înapoi", "Acasă", "Volum", "Mute", "Pauză", "Redă", "Caută", "Aplicații",
            "Temă", "Deschis", "Întunecat", "Auto", "Eroare", "Salvează", "Deschide", "Instalează", "Actualizează", "Ajutor",
            "Despre proiect", "Alimentare", "Sus", "Jos", "Stânga", "Dreapta", "Asociază", "Link", "Trimite",
            "TV", "Wi‑Fi", "Reîncearcă", "Mai târziu", "Uită", "Resetează", "Parolă", "Nume", "Dimensiune", "Versiune",
            "Stop", "Șterge", "Dezinstalează", "Arată", "Ascunde", "Întotdeauna", "Oprit", "Pornit", "Muzică", "Jocuri",
            "Mouse", "Tastatură", "Gamepad", "Captură de ecran", "Online", "Nu răspunde", "Se conectează…",
            "Am înțeles", "Cum se folosește", "Primii pași", "Aspect", "Actualizări", "Info", "Model", "Ecran",
            "Memorie", "Stocare", "Permisiuni", "Toate", "Utilizator", "Sistem", "Dezactivat", "Alege",
            "Pornește", "Verifică", "Permite", "Întreabă din nou", "Reconectează", "Ca în sistem", "Culoare accent",
            "Subtitrări", "Temporizator somn", "Se redă acum", "Trimite un video", "Televizorul tău", "Ghid complet",
            "Arată din nou sfaturile", "Verifică actualizările", "Licențe open-source", "Noutăți",
            "Acces de la distanță", "Meniu"
    };
    private static final String[] HU = {
            "Nyelv", "Beállítások", "Kihagyás", "Folytatás…", "Távirányító", "Tippek", "Kész", "Tovább", "Mégse",
            "Hozzáadás", "Bezárás", "Vissza", "Kezdőlap", "Hangerő", "Némítás", "Szünet", "Lejátszás", "Keresés", "Appok",
            "Téma", "Világos", "Sötét", "Auto", "Hiba", "Mentés", "Megnyitás", "Telepítés", "Frissítés", "Súgó",
            "A projektről", "Bekapcsolás", "Fel", "Le", "Balra", "Jobbra", "Párosítás", "Link", "Küldés",
            "TV", "Wi‑Fi", "Újra", "Később", "Elfelejtés", "Visszaállítás", "Jelszó", "Név", "Méret", "Verzió",
            "Stop", "Törlés", "Eltávolítás", "Megjelenítés", "Elrejtés", "Mindig", "Ki", "Be", "Zene", "Játékok",
            "Egér", "Billentyűzet", "Gamepad", "Képernyőkép", "Online", "Nem válaszol", "Csatlakozás…",
            "Értem", "Használat", "Első lépések", "Megjelenés", "Frissítések", "Infó", "Modell", "Képernyő",
            "Memória", "Tárhely", "Engedélyek", "Összes", "Felhasználói", "Rendszer", "Letiltva", "Választás",
            "Indítás", "Ellenőrzés", "Engedélyezés", "Újra kérdez", "Újracsatlakozás", "A rendszer szerint", "Kiemelő szín",
            "Feliratok", "Alvásidőzítő", "Most játszódik", "Videó küldése", "A TV-je", "Teljes útmutató",
            "Tippek újra", "Frissítések keresése", "Nyílt forráskódú licencek", "Újdonságok",
            "Távoli hozzáférés", "Menü"
    };
    private static final String[] EL = {
            "Γλώσσα", "Ρυθμίσεις", "Παράλειψη", "Συνέχεια…", "Τηλεχειριστήριο", "Συμβουλές", "Έτοιμο", "Επόμενο", "Ακύρωση",
            "Προσθήκη", "Κλείσιμο", "Πίσω", "Αρχική", "Ένταση", "Σίγαση", "Παύση", "Αναπαραγωγή", "Αναζήτηση", "Εφαρμογές",
            "Θέμα", "Φωτεινό", "Σκοτεινό", "Αυτόματο", "Σφάλμα", "Αποθήκευση", "Άνοιγμα", "Εγκατάσταση", "Ενημέρωση", "Βοήθεια",
            "Σχετικά με το έργο", "Ισχύς", "Πάνω", "Κάτω", "Αριστερά", "Δεξιά", "Ζεύξη", "Σύνδεσμος", "Αποστολή",
            "TV", "Wi‑Fi", "Επανάληψη", "Αργότερα", "Λήθη", "Επαναφορά", "Κωδικός", "Όνομα", "Μέγεθος", "Έκδοση",
            "Διακοπή", "Εκκαθάριση", "Απεγκατάσταση", "Εμφάνιση", "Απόκρυψη", "Πάντα", "Ανενεργό", "Ενεργό", "Μουσική", "Παιχνίδια",
            "Ποντίκι", "Πληκτρολόγιο", "Χειριστήριο", "Στιγμιότυπο", "Σε σύνδεση", "Δεν απαντά", "Σύνδεση…",
            "Κατάλαβα", "Πώς να το χρησιμοποιήσετε", "Πρώτα βήματα", "Εμφάνιση", "Ενημερώσεις", "Πληροφορίες", "Μοντέλο", "Οθόνη",
            "Μνήμη", "Αποθήκευση", "Άδειες", "Όλα", "Χρήστη", "Συστήματος", "Απενεργοποιημένο", "Επιλογή",
            "Έναρξη", "Έλεγχος", "Αποδοχή", "Ρώτα ξανά", "Επανασύνδεση", "Όπως στο σύστημα", "Χρώμα έμφασης",
            "Υπότιτλοι", "Χρονοδιακόπτης ύπνου", "Παίζει τώρα", "Αποστολή βίντεο", "Η TV σας", "Πλήρης οδηγός",
            "Εμφάνιση συμβουλών ξανά", "Έλεγχος ενημερώσεων", "Άδειες ανοιχτού κώδικα", "Νέα",
            "Απομακρυσμένη πρόσβαση", "Μενού"
    };
    private static final String[] AR = {
            "اللغة", "الإعدادات", "تخطي", "متابعة…", "جهاز التحكم", "تلميحات", "تم", "التالي", "إلغاء",
            "إضافة", "إغلاق", "رجوع", "الرئيسية", "الصوت", "كتم", "إيقاف مؤقت", "تشغيل", "بحث", "التطبيقات",
            "المظهر", "فاتح", "داكن", "تلقائي", "خطأ", "حفظ", "فتح", "تثبيت", "تحديث", "مساعدة",
            "حول المشروع", "الطاقة", "أعلى", "أسفل", "يسار", "يمين", "اقتران", "رابط", "إرسال",
            "تلفزيون", "Wi‑Fi", "إعادة المحاولة", "لاحقًا", "نسيان", "إعادة ضبط", "كلمة المرور", "الاسم", "الحجم", "الإصدار",
            "إيقاف", "مسح", "إلغاء التثبيت", "إظهار", "إخفاء", "دائمًا", "إيقاف", "تشغيل", "موسيقى", "ألعاب",
            "الماوس", "لوحة المفاتيح", "ذراع التحكم", "لقطة شاشة", "متصل", "لا يستجيب", "جارٍ الاتصال…",
            "حسنًا", "طريقة الاستخدام", "الخطوات الأولى", "المظهر", "التحديثات", "معلومات", "الطراز", "الشاشة",
            "الذاكرة", "التخزين", "الأذونات", "الكل", "المستخدم", "النظام", "معطّل", "اختيار",
            "بدء", "تحقق", "سماح", "اسأل مجددًا", "إعادة الاتصال", "حسب النظام", "لون التمييز",
            "الترجمة", "مؤقت النوم", "يُشغَّل الآن", "إرسال فيديو", "تلفازك", "الدليل الكامل",
            "إظهار التلميحات مجددًا", "التحقق من التحديثات", "تراخيص مفتوحة المصدر", "الجديد",
            "الوصول عن بُعد", "القائمة"
    };
    private static final String[] HI = {
            "भाषा", "सेटिंग्स", "छोड़ें", "जारी रखें…", "रिमोट", "सुझाव", "हो गया", "अगला", "रद्द करें",
            "जोड़ें", "बंद करें", "वापस", "होम", "वॉल्यूम", "म्यूट", "पॉज़", "चलाएँ", "खोजें", "ऐप्स",
            "थीम", "लाइट", "डार्क", "ऑटो", "त्रुटि", "सेव करें", "खोलें", "इंस्टॉल", "अपडेट", "मदद",
            "प्रोजेक्ट के बारे में", "पावर", "ऊपर", "नीचे", "बाएँ", "दाएँ", "पेयर", "लिंक", "कास्ट",
            "टीवी", "Wi‑Fi", "फिर से कोशिश", "बाद में", "भूलें", "रीसेट", "पासवर्ड", "नाम", "आकार", "संस्करण",
            "रोकें", "साफ़ करें", "अनइंस्टॉल", "दिखाएँ", "छिपाएँ", "हमेशा", "बंद", "चालू", "संगीत", "गेम्स",
            "माउस", "कीबोर्ड", "गेमपैड", "स्क्रीनशॉट", "ऑनलाइन", "जवाब नहीं", "कनेक्ट हो रहा है…",
            "समझ गया", "कैसे इस्तेमाल करें", "पहले कदम", "दिखावट", "अपडेट", "जानकारी", "मॉडल", "स्क्रीन",
            "मेमोरी", "स्टोरेज", "अनुमतियाँ", "सभी", "उपयोगकर्ता", "सिस्टम", "अक्षम", "चुनें",
            "शुरू", "जाँचें", "अनुमति दें", "फिर पूछें", "फिर कनेक्ट करें", "सिस्टम के अनुसार", "एक्सेंट रंग",
            "सबटाइटल", "स्लीप टाइमर", "अभी चल रहा है", "वीडियो भेजें", "आपका टीवी", "पूरी गाइड",
            "सुझाव फिर दिखाएँ", "अपडेट जाँचें", "ओपन-सोर्स लाइसेंस", "नया क्या है",
            "रिमोट ऐक्सेस", "मेनू"
    };
    private static final String[] VI = {
            "Ngôn ngữ", "Cài đặt", "Bỏ qua", "Tiếp tục…", "Điều khiển", "Mẹo", "Xong", "Tiếp", "Hủy",
            "Thêm", "Đóng", "Quay lại", "Trang chủ", "Âm lượng", "Tắt tiếng", "Tạm dừng", "Phát", "Tìm kiếm", "Ứng dụng",
            "Giao diện", "Sáng", "Tối", "Tự động", "Lỗi", "Lưu", "Mở", "Cài đặt", "Cập nhật", "Trợ giúp",
            "Về dự án", "Nguồn", "Lên", "Xuống", "Trái", "Phải", "Ghép nối", "Liên kết", "Gửi",
            "TV", "Wi‑Fi", "Thử lại", "Để sau", "Quên", "Đặt lại", "Mật khẩu", "Tên", "Kích thước", "Phiên bản",
            "Dừng", "Xóa", "Gỡ cài đặt", "Hiện", "Ẩn", "Luôn luôn", "Tắt", "Bật", "Nhạc", "Trò chơi",
            "Chuột", "Bàn phím", "Tay cầm", "Ảnh chụp màn hình", "Trực tuyến", "Không phản hồi", "Đang kết nối…",
            "Đã hiểu", "Cách dùng", "Bước đầu", "Giao diện", "Cập nhật", "Thông tin", "Model", "Màn hình",
            "Bộ nhớ", "Lưu trữ", "Quyền", "Tất cả", "Người dùng", "Hệ thống", "Đã tắt", "Chọn",
            "Bắt đầu", "Kiểm tra", "Cho phép", "Hỏi lại", "Kết nối lại", "Theo hệ thống", "Màu nhấn",
            "Phụ đề", "Hẹn giờ ngủ", "Đang phát", "Gửi video", "TV của bạn", "Hướng dẫn đầy đủ",
            "Hiện lại mẹo", "Kiểm tra cập nhật", "Giấy phép nguồn mở", "Có gì mới",
            "Truy cập từ xa", "Menu"
    };
    private static final String[] ID = {
            "Bahasa", "Pengaturan", "Lewati", "Lanjut…", "Remot", "Tips", "Selesai", "Berikutnya", "Batal",
            "Tambah", "Tutup", "Kembali", "Beranda", "Volume", "Bisukan", "Jeda", "Putar", "Cari", "Aplikasi",
            "Tema", "Terang", "Gelap", "Otomatis", "Kesalahan", "Simpan", "Buka", "Pasang", "Perbarui", "Bantuan",
            "Tentang proyek", "Daya", "Atas", "Bawah", "Kiri", "Kanan", "Pasangkan", "Tautan", "Kirim",
            "TV", "Wi‑Fi", "Coba lagi", "Nanti", "Lupakan", "Atur ulang", "Kata sandi", "Nama", "Ukuran", "Versi",
            "Berhenti", "Hapus", "Copot pemasangan", "Tampilkan", "Sembunyikan", "Selalu", "Mati", "Nyala", "Musik", "Game",
            "Mouse", "Keyboard", "Gamepad", "Tangkapan layar", "Online", "Tidak menjawab", "Menghubungkan…",
            "Mengerti", "Cara memakai", "Langkah pertama", "Tampilan", "Pembaruan", "Info", "Model", "Layar",
            "Memori", "Penyimpanan", "Izin", "Semua", "Pengguna", "Sistem", "Dinonaktifkan", "Pilih",
            "Mulai", "Periksa", "Izinkan", "Tanya lagi", "Hubungkan lagi", "Ikuti sistem", "Warna aksen",
            "Subtitle", "Timer tidur", "Sedang diputar", "Kirim video", "TV Anda", "Panduan lengkap",
            "Tampilkan tips lagi", "Periksa pembaruan", "Lisensi sumber terbuka", "Yang baru",
            "Akses jarak jauh", "Menu"
    };
    private static final String[] TH = {
            "ภาษา", "การตั้งค่า", "ข้าม", "ดำเนินการต่อ…", "รีโมต", "เคล็ดลับ", "เสร็จ", "ถัดไป", "ยกเลิก",
            "เพิ่ม", "ปิด", "กลับ", "หน้าแรก", "เสียง", "ปิดเสียง", "หยุดชั่วคราว", "เล่น", "ค้นหา", "แอป",
            "ธีม", "สว่าง", "มืด", "อัตโนมัติ", "ข้อผิดพลาด", "บันทึก", "เปิด", "ติดตั้ง", "อัปเดต", "ช่วยเหลือ",
            "เกี่ยวกับโปรเจกต์", "เปิด/ปิด", "ขึ้น", "ลง", "ซ้าย", "ขวา", "จับคู่", "ลิงก์", "ส่ง",
            "ทีวี", "Wi‑Fi", "ลองอีกครั้ง", "ภายหลัง", "ลืม", "รีเซ็ต", "รหัสผ่าน", "ชื่อ", "ขนาด", "เวอร์ชัน",
            "หยุด", "ล้าง", "ถอนการติดตั้ง", "แสดง", "ซ่อน", "เสมอ", "ปิด", "เปิด", "เพลง", "เกม",
            "เมาส์", "แป้นพิมพ์", "เกมแพด", "ภาพหน้าจอ", "ออนไลน์", "ไม่ตอบสนอง", "กำลังเชื่อมต่อ…",
            "เข้าใจแล้ว", "วิธีใช้", "ขั้นตอนแรก", "ลักษณะ", "การอัปเดต", "ข้อมูล", "รุ่น", "หน้าจอ",
            "หน่วยความจำ", "ที่เก็บข้อมูล", "สิทธิ์", "ทั้งหมด", "ผู้ใช้", "ระบบ", "ปิดใช้งาน", "เลือก",
            "เริ่ม", "ตรวจสอบ", "อนุญาต", "ถามอีกครั้ง", "เชื่อมต่อใหม่", "ตามระบบ", "สีเน้น",
            "คำบรรยาย", "ตั้งเวลาปิด", "กำลังเล่น", "ส่งวิดีโอ", "ทีวีของคุณ", "คู่มือฉบับเต็ม",
            "แสดงเคล็ดลับอีกครั้ง", "ตรวจสอบการอัปเดต", "สัญญาอนุญาตโอเพนซอร์ส", "มีอะไรใหม่",
            "การเข้าถึงระยะไกล", "เมนู"
    };

    static {
        // After KEYS / locale arrays so fields are initialized (textual order).
        pack("de", KEYS, DE);
        pack("fr", KEYS, FR);
        pack("es", KEYS, ES);
        pack("pt", KEYS, PT);
        pack("it", KEYS, IT);
        pack("pl", KEYS, PL);
        pack("uk", KEYS, UK);
        pack("tr", KEYS, TR);
        pack("zh", KEYS, ZH);
        pack("ja", KEYS, JA);
        pack("ko", KEYS, KO);
        pack("nl", KEYS, NL);
        pack("cs", KEYS, CS);
        pack("sv", KEYS, SV);
        pack("ro", KEYS, RO);
        pack("hu", KEYS, HU);
        pack("el", KEYS, EL);
        pack("ar", KEYS, AR);
        pack("hi", KEYS, HI);
        pack("vi", KEYS, VI);
        pack("id", KEYS, ID);
        pack("th", KEYS, TH);
    }

    private static void pack(String code, String[] keys, String[] vals) {
        Map<String, String> out = new HashMap<>(keys.length * 2);
        int n = Math.min(keys.length, vals.length);
        for (int i = 0; i < n; i++) out.put(keys[i], vals[i]);
        if (out.containsKey("As in the system"))
            out.put("As the system", out.get("As in the system"));
        out.remove("Link");                // one English word for «Ссылка» and «Подключить»: it stays English
        BY_EN.put(code, out);
    }

    /** Same-size emoji flag for every language code (and a globe for auto). */
    static String flag(String code) {
        if (code == null) return "🌐";
        switch (code) {
            case "auto": return "🌐";
            case "en": return "🇬🇧";
            case "ru": return "🇷🇺";
            case "uk": return "🇺🇦";
            case "pl": return "🇵🇱";
            case "de": return "🇩🇪";
            case "fr": return "🇫🇷";
            case "es": return "🇪🇸";
            case "pt": return "🇧🇷";
            case "it": return "🇮🇹";
            case "nl": return "🇳🇱";
            case "cs": return "🇨🇿";
            case "tr": return "🇹🇷";
            case "sv": return "🇸🇪";
            case "ro": return "🇷🇴";
            case "hu": return "🇭🇺";
            case "el": return "🇬🇷";
            case "ar": return "🇸🇦";
            case "hi": return "🇮🇳";
            case "zh": return "🇨🇳";
            case "ja": return "🇯🇵";
            case "ko": return "🇰🇷";
            case "vi": return "🇻🇳";
            case "id": return "🇮🇩";
            case "th": return "🇹🇭";
            default: return "🌐";
        }
    }
    static boolean supported(String code) {
        return code != null && NATIVE.containsKey(code);
    }

    /** ISO language → supported code; unknown → en. */
    static String mapLanguage(String lang) {
        if (lang == null || lang.isEmpty()) return "en";
        String primary = lang.toLowerCase(Locale.ROOT).replace('-', '_');
        int u = primary.indexOf('_');
        if (u > 0) primary = primary.substring(0, u);
        if ("in".equals(primary)) return "id";             // Indonesian, as older Android names it
        // only the whole code: by its first two letters Konkani (kok) would be Korean
        return NATIVE.containsKey(primary) ? primary : "en";
    }

    static String of(String code, String english) {
        if (code == null || english == null) return null;
        Map<String, String> pack = BY_EN.get(code);
        return pack == null ? null : pack.get(english);
    }

    static String nativeName(String code) {
        String n = NATIVE.get(code);
        return n != null ? n : code;
    }

    static String continueIn(String code) {
        String s = CONTINUE.get(code);
        return s != null ? s : CONTINUE.get("en");
    }
}
