// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;

import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/** Tiny localization: Russian strings are the keys, English is looked up;
 *  other languages map from the Russian key via {@link LangPacks}.
 *  Pref "lang" in prefs "fling": auto, or one of LangPacks.CODES. */
final class L {
    private L() {}

    /** Resolved language code (never "auto"). */
    private static String code = "en";
    private static final Map<String, String> EN = new HashMap<>();

    static void init(Context ctx) {
        Context app = ctx.getApplicationContext() != null ? ctx.getApplicationContext() : ctx;   // kept for good: never a screen
        LangPacks.setJsonSource(lang -> readPack(app, lang));
        Tailnet.init(ctx);
        Diag.init(ctx);                                    // every screen, service and receiver calls init first
        String pref = ctx.getSharedPreferences("fling", Context.MODE_PRIVATE).getString("lang", "auto");
        code = resolve(pref);
    }

    /** Pack JSON from assets/i18n, or null when the file is missing. */
    private static String readPack(Context ctx, String lang) {
        try (java.io.InputStream in = ctx.getAssets().open("i18n/" + lang + ".json")) {
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            byte[] buf = new byte[4096];
            for (int n; (n = in.read(buf)) > 0; ) out.write(buf, 0, n);
            return out.toString(java.nio.charset.StandardCharsets.UTF_8.name());
        } catch (Exception e) {
            return null;
        }
    }

    /** Resolved UI language code (e.g. "de"); never "auto". */
    static String code() { return code; }

    /** Kept for existing callers: anything other than Russian. */
    static boolean english() { return !"ru".equals(code); }

    /** Stored preference: "auto" or a concrete code. */
    static String lang(Context ctx) {
        return ctx.getSharedPreferences("fling", Context.MODE_PRIVATE).getString("lang", "auto");
    }

    static void setLang(Context ctx, String lang) {
        if (lang == null || lang.isEmpty()) lang = "auto";
        ctx.getSharedPreferences("fling", Context.MODE_PRIVATE).edit().putString("lang", lang).apply();
        init(ctx);
    }

    /** Map pref or system language tag to a supported code; unknown → en. */
    static String resolve(String pref) {
        if (pref == null || pref.isEmpty() || "auto".equals(pref))
            return LangPacks.fromSystem(systemTags());
        return LangPacks.supported(pref) ? pref : "en";
    }

    /** The phone's languages, first the one it shows itself in. */
    private static java.util.List<String> systemTags() {
        java.util.List<String> out = new java.util.ArrayList<>();
        try {
            android.os.LocaleList all = android.os.LocaleList.getDefault();
            for (int i = 0; i < all.size(); i++) out.add(all.get(i).toLanguageTag());
        } catch (Throwable ignored) {}                       // a JVM without Android: the default below
        if (out.isEmpty()) out.add(Locale.getDefault().toLanguageTag());
        return out;
    }

    static String t(String ru) {
        if ("ru".equals(code)) return ru;
        String en = EN.get(ru);
        if ("en".equals(code) || en == null) return en != null ? en : ru;
        String pack = LangPacks.of(code, ru);
        return pack != null ? pack : en;
    }

    static String f(String ru, Object... args) { return String.format(t(ru), args); }

    /** Is this language ("auto": the system's) translated only in part? Counted from its pack. */
    static boolean partial(String lang) {
        return LangPacks.partial("auto".equals(lang) ? resolve(lang) : lang, EN.keySet());
    }

    /** The quiet word beside such a language in a list, in the interface's language; "" for a whole
     *  one. Only shown: never a part of the name or of what is saved. */
    static String partialMark(String lang) { return partial(lang) ? t("частично") : ""; }

    private static void e(String ru, String en) { EN.put(ru, en); }

    static {
        // first-run tips (Tour)
        e("Пропустить", "Skip");
        // messages (MainActivity.notice)
        e("Ошибка", "Error");
        e("Только для Android TV", "Android TV only");
        e("видеофайл", "video file");
        e("Это не адрес. Пример: 192.168.1.50", "That's not an address. Example: 192.168.1.50");
        e("Адрес — четыре числа от 0 до 255 через точку. Пример: 192.168.1.50", "An address is four numbers from 0 to 255 with dots. Example: 192.168.1.50");
        e("Адрес 0.x.x.x не бывает у устройства. Возьмите адрес из настроек сети ТВ.", "No device has a 0.x.x.x address. Use the address from the TV's network settings.");
        e("127.x.x.x — это сам телефон. Возьмите адрес из настроек сети ТВ.", "127.x.x.x is the phone itself. Use the address from the TV's network settings.");
        e("Это групповой (multicast) адрес, а не адрес устройства. Возьмите адрес из настроек сети ТВ.", "That's a multicast address, not a device's. Use the address from the TV's network settings.");
        e("Это служебный адрес, а не адрес устройства. Возьмите адрес из настроек сети ТВ.", "That's a reserved address, not a device's. Use the address from the TV's network settings.");
        e("По адресу %s нет ТВ, которым FlingPort умеет управлять.", "There's no TV FlingPort can control at %s.");
        e("Не удалось проверить %s. Попробуйте ещё раз.", "Couldn't check %s. Try again.");
        e("Включить на ТВ «Беспроводную отладку»? С ней FlingPort подключится по ADB и после перезагрузки ТВ. Ответ можно изменить в окне «Проверить связь».",
                "Turn on Wireless debugging on the TV? With it FlingPort can connect over ADB after the TV restarts too. You can change the answer in Check connection.");
        e("Не включать", "Don't turn on");
        e("Выключить её можно на ТВ: «Для разработчиков» → «Беспроводная отладка».", "You can turn it off on the TV: Developer options → Wireless debugging.");
        e("«Беспроводная отладка» на ТВ включена.", "The TV has Wireless debugging turned on.");
        e("FlingPort не включает на этом ТВ «Беспроводную отладку». После перезагрузки ТВ отладку, возможно, придётся включить заново.",
                "FlingPort doesn't turn on Wireless debugging on this TV. After the TV restarts you may have to turn debugging on again.");
        e("Вы разрешили «Беспроводную отладку», но сейчас на ТВ она выключена.", "You allowed Wireless debugging, but it is off on the TV now.");
        e("Если ТВ спросит — подтвердите на его экране.", "If the TV asks, confirm on its screen.");
        e("ТВ не дал включить «Беспроводную отладку». По ADB всё работает как раньше.", "The TV didn't let Wireless debugging be turned on. ADB works as before.");
        // typing into apps with a keyboard of their own (OwnTyping)
        e("У этого приложения своя клавиатура: таких букв и знаков оно с пульта не принимает.", "This app has a keyboard of its own and takes no such letters or signs from a remote.");
        e("Набрано на ТВ.", "Typed on the TV.");
        e("Измените строку и нажмите Enter.", "Change the line and press Enter.");
        e("Наберите их стрелками.", "Pick them with the arrows.");
        e("Проверьте на экране ТВ.", "Check on the TV screen.");
        e("Набираю на экране ТВ…", "Typing on the TV's screen…");
        e("Сотрите набранное на ТВ и нажмите Enter ещё раз.", "Clear the text on the TV and press Enter again.");
        e("Набрано без пробелов: на клавиатуре приложения пробел не нашёлся.", "Typed without spaces: the app's keyboard shows no space key.");
        e("Жду ответа ТВ…", "Waiting for the TV…");
        e("Буквы ещё не на ТВ. Enter — отправить.", "The letters aren't on the TV yet. Enter: send them.");
        e("Enter — искать на YouTube", "Enter: search on YouTube");
        e("Enter — набрать на клавиатуре ТВ", "Enter: type it on the TV's own keyboard");
        e("На ТВ открылся другой экран: набор остановлен.", "The TV moved to another screen: typing stopped.");
        e("Экранную клавиатуру этого приложения не удалось прочитать.", "This app's on-screen keyboard can't be read.");
        e("На клавиатуре ТВ нет такой буквы.", "The TV's keyboard has no such letter.");
        e("На экране ТВ две одинаковые клавиши: FlingPort не стал гадать.", "Two keys on the TV look the same: FlingPort didn't guess.");
        e("На экране ТВ пароль: FlingPort его не набирает.", "The TV shows a password: FlingPort doesn't type it.");
        e("Клавиша на экране ТВ не нашлась стрелками: набор остановлен.", "The arrows didn't lead to the key on the TV: typing stopped.");
        e("Этот ТВ не принимает текст", "This TV doesn't take text");
        e("Печать на ТВ:", "Typing on:");
        e("Только латиница:", "Latin only:");
        e("По ADB печатаются только латиница и цифры. Свяжите пульт, чтобы вводить любой текст.",
                "Over ADB only Latin letters and digits can be typed. Pair the remote to type any text.");
        e("ТВ не говорит, включён ли он. Выключите его кнопкой питания.", "The TV doesn't say whether it is on. Turn it off with the power key.");
        e("ТВ не выключился. Выключите его кнопкой питания.", "The TV didn't turn off. Turn it off with the power key.");
        e("Этот ТВ не открывает ссылки", "This TV doesn't open links");
        e("Этот ТВ не принимает файлы", "This TV doesn't take files");
        e("Этот ТВ не включается по сети", "This TV can't be turned on over the network");
        e("ТВ отклонил команду", "The TV refused the command");
        e("Для VIDAA укажите пути к своему клиентскому сертификату и ключу (FlingPort не поставляет сертификаты приложения).",
          "For VIDAA set paths to your own client certificate and key (FlingPort does not ship app certificates).");
        e("Vizio просит код с экрана ТВ.", "Vizio asks for the code shown on the TV.");
        e("Укажите Pre-Shared Key Bravia (Настройки → Сеть → IP-управление).",
          "Enter the Bravia Pre-Shared Key (Settings → Network → IP control).");
        e("Tailscale включён. Добавьте ТВ по адресу из Tailscale.", "Tailscale is on. Add the TV by its Tailscale address.");
        e("Проверяю связь с ТВ…", "Checking the connection to the TV…");
        // updates (Updater)
        e("Обновление не скачалось", "The update didn't download");
        e("Скачать в браузере", "Download in the browser");
        e("Обновление уже скачивается — ход загрузки в уведомлении.", "The update is already downloading — see the notification.");
        e("Установлена %s. Загрузка идёт в фоне, ход — в уведомлении. Связь с ТВ и настройки сохранятся.",
          "You have %s. The update downloads in the background; the progress is in the notification. Pairing and settings are kept.");
        e("Чтобы FlingPort мог поставить своё обновление, разрешите ему «Установку неизвестных приложений». Когда вернётесь, FlingPort сразу предложит обновиться.",
          "To install its update, FlingPort needs “Install unknown apps”. Allow it — when you come back, FlingPort offers the update right away.");
        e("Скачиваю обновление в фоне — ход загрузки в уведомлении.", "Downloading the update in the background — see the notification.");
        e("установка отменена.", "the installation was cancelled.");
        e("Обновления FlingPort", "FlingPort updates");
        e("Новая версия вышла, скачана или не скачалась.", "A new version is out, downloaded, or didn't download.");
        e("Загрузка обновления", "Update download");
        e("Ход загрузки новой версии.", "The progress of a new version's download.");
        e("Новая версия FlingPort %s", "New version: FlingPort %s");
        e("Что нового", "What's new");
        e("Гостиная", "Living room");
        e("Установлена %s.", "Installed: %s.");
        e("Обновление скачано", "Update downloaded");
        e("FlingPort %s скачан", "FlingPort %s is downloaded");
        e("Готово к установке.", "Ready to install.");
        e("Подключаюсь к GitHub…", "Connecting to GitHub…");
        e("Обновление FlingPort", "FlingPort update");
        e("Обновление FlingPort %s", "FlingPort %s update");
        e("Сообщать о новых версиях", "Tell me about new versions");
        e("Пропустить эту версию", "Skip this version");
        e("Отчёт для разработчика", "Report for the developer");
        e("Отправить отчёт", "Send the report");
        e("Отчёт не получился: ", "The report failed: ");
        e("Связь оборвалась, повторяю (%d из %d)…", "The connection dropped, trying again (%d of %d)…");
        e("Не найден сервер %s: нет интернета или DNS не отвечает.", "Can't find the server %s: no internet, or DNS isn't answering.");
        e("Сервер %s не ответил вовремя. Попробуйте ещё раз или в другой сети.", "The server %s didn't answer in time. Try again, or on another network.");
        e("Соединение с %s обрывается: возможно, его блокирует сеть или провайдер. Попробуйте другую сеть (Wi‑Fi ↔ мобильный интернет) или VPN, либо скачайте в браузере.",
          "The connection to %s keeps dropping: the network or the provider may be blocking it. Try another network (Wi‑Fi ↔ mobile data) or a VPN, or download in the browser.");
        // Smart View for Samsung (Samsung.java)
        e("Повтор экрана", "Mirror screen");
        e("Включить по сети", "Turn on over the network");
        e("Выберите телевизор в списке «Smart View»", "Choose the TV in the Smart View list");
        e("Нажмите «Разрешить» на экране ТВ", "Press Allow on the TV screen");
        e("Не знаю MAC-адрес ТВ — включите его один раз пультом, чтобы FlingPort его запомнил.", "FlingPort doesn't know the TV's MAC address yet — turn the TV on once with its remote so FlingPort can remember it.");
        e("Связь с ТВ прервалась.", "The connection to the TV was lost.");
        e("ТВ не ответил на запрос разрешения.", "The TV didn't answer the permission request.");
        e("ТВ не отвечает", "The TV doesn't answer");
        e("ТВ не отвечает — он выключен или в другой сети.", "The TV doesn't answer — it's off or on another network.");
        e("ТВ не поддерживает DLNA или он выключен.", "The TV doesn't support DLNA or it's off.");
        e("ТВ не принял ссылку: %s", "The TV didn't accept the link: %s");
        e("ТВ не принял файл: %s", "The TV didn't accept the file: %s");
        e("ТВ не разрешил подключение", "The TV refused the connection");
        e("ТВ не разрешил подключение. На ТВ: Общие → Диспетчер внешних устройств → Диспетчер подключения устройств — разрешите Fling.", "The TV refused the connection. On the TV: General → External Device Manager → Device Connection Manager — allow Fling.");
        e("Этого приложения нет на Samsung или FlingPort не знает, как его открыть.", "This app isn't on the Samsung, or FlingPort doesn't know how to open it.");
        // Settings → About
        e("Показать подсказки снова", "Show the tips again");
        e("Сборка", "Build");
        e("Далее", "Next");
        e("Готово", "Done");
        e("Полная инструкция", "Full guide");
        e("Ваш телевизор", "Your TV");
        e("FlingPort находит ТВ в той же сети Wi‑Fi. Нажмите на имя ТВ — другой ТВ или добавить по IP.", "FlingPort finds TVs on the same Wi‑Fi. Tap the TV’s name to pick another TV or add one by IP.");
        e("Нажмите, и на ТВ появится код из 6 символов. После этого работают пауза, приложения и стрелки.", "Tap it and the TV shows a 6‑character code. Then pause, apps and the d‑pad work.");
        e("Пульт", "Remote");
        e("Отправить видео", "Cast a video");
        e("В YouTube или браузере: «Поделиться» → «На телевизор». Или скопируйте ссылку и вставьте её здесь.", "In YouTube or a browser: Share → “Cast to TV”. Or copy a link and paste it here.");
        e("Что играет", "Now playing");
        e("Пауза, ±30 секунд и громкость того, что идёт на ТВ.", "Pause, ±30 seconds and volume for whatever is playing on the TV.");
        e("Язык", "Language");
        e("Подсказки", "Tips");
        e("Подсказки повторяет кнопка «?».", "The “?” button shows these tips again.");
        e("Как пользоваться", "How to use");
        e("Понятно", "Got it");
        e("Адрес устройства", "The device's address");
        e("Добавить", "Add");
        // remote access (Tailscale) and the path chip
        e("Удалённый доступ", "Remote access");
        e("Чтобы управлять ТВ вне дома, выберите сеть и установите её на телефон и на домашний компьютер. Все три бесплатны для дома.", "To control the TV away from home, choose a network and install it on the phone and on the computer at home. All three are free for home use.");
        e("Установить %s", "Install %s");
        e("Включите %s и добавьте ТВ по его адресу в этой сети.", "Turn %s on and add the TV by its address in that network.");
        e("Tailscale выключен. Включите его, чтобы управлять телевизором вне дома.", "Tailscale is off. Turn it on to control the TV away from home.");
        e("Добавить по адресу…", "Add by address…");
        e("Открыть %s", "Open %s");
        e("Связь с ТВ через %s", "Connected to the TV via %s");
        e("Связь с ТВ через %s · %d мс", "Connected to the TV via %s · %d ms");
        e("Экран на телефоне", "Screen on the phone");
        e("Экран ТВ на телефоне: смотрите и управляйте — дома и через Tailscale.", "The TV screen on your phone: watch and control it, at home or over Tailscale.");
        e("Снимок экрана", "Screenshot");
        e("Сделать снимок", "Take screenshot");
        e("Делаю снимок экрана…", "Taking a screenshot…");
        e("Сохранить", "Save");
        e("Добавить приложение", "Add an app");
        e("Заменить на…", "Replace with…");
        e("Убрать %s", "Remove %s");
        e("Перетащите плитку, чтобы переставить", "Drag a tile to move it");
        e("Плитки сброшены", "Tiles reset");
        e("Ещё %d", "%d more");
        e("Свернуть", "Show less");
        e("По умолчанию", "Default");
        e("Загружаю приложения с ТВ…", "Loading the TV's apps…");
        e("Для списка приложений нужна отладка на ТВ.", "The app list needs debugging on the TV.");
        e("Не удалось получить список приложений с ТВ.", "Couldn't get the TV's app list.");
        e("Все приложения с ТВ уже на плитках.", "All the TV's apps are already on tiles.");
        e("ТВ ещё не прислал свои приложения", "The TV hasn't sent its apps yet");
        e("%s не установлено на ТВ. Плитка убрана.", "%s isn't installed on the TV. Tile removed.");
        e("ТВ не открыл %s.", "The TV didn't open %s.");
        e("Чтобы открыть %s, нужна отладка на ТВ.", "Opening %s needs debugging on the TV.");
        e("Снимок сохранён в «Скриншоты»", "Saved to Screenshots");
        e("Не удалось сохранить снимок", "Couldn't save the screenshot");
        e("Для снимка нужна отладка на ТВ.", "A screenshot needs debugging on the TV.");
        e("Снимок экрана не получился: ", "Screenshot failed: ");
        // errors: Cast / Atv
        e("Устройство не выбрано", "No device selected");
        e("ТВ не отвечает.", "The TV doesn't answer.");
        e("Соединение с ТВ потеряно.", "Lost the connection to the TV.");
        e("Нет соединения с ТВ", "Not connected to the TV");
        e("Телевизор не смог открыть это видео.", "The TV couldn't open this video.");
        e("Телевизор не запустил проигрыватель (%s).", "The TV didn't start the player (%s).");
        e("На ТВ сейчас ничего не играет.", "Nothing is playing on the TV.");
        e("Телевизор не запустил проигрыватель вовремя.", "The TV didn't start the player in time.");
        e("Сначала нажмите «Связать»", "Tap “Pair” first");
        e("ТВ отвечает.", "The TV answers.");
        e("Работает: %s", "Works: %s");
        e("Не проверено: %s", "Not checked: %s");
        e("Нужно разрешение: %s", "Needs permission: %s");
        e("Сейчас не отвечает: %s", "Doesn't answer now: %s");
        e("Нет на этом ТВ: %s", "Not on this TV: %s");
        e("Скопировать отчёт", "Copy the report");
        e("Отчёт скопирован. В нём нет имён и адресов.", "The report is copied. It has no names or addresses in it.");
        e("На этом ТВ такого нет", "This TV has no such thing");
        e("Код не совпадает — посмотрите на экран ТВ ещё раз.", "That code doesn't match — check the TV screen again.");
        e("Телевизор закрыл соединение.", "The TV closed the connection.");
        e("Телевизор отклонил код (статус %s). Начните заново.", "The TV rejected the code (status %s). Start over.");
        e("Код должен состоять из 6 символов", "The code must be 6 characters");
        e("Код состоит из цифр 0–9 и букв A–F", "The code uses digits 0–9 and letters A–F");
        // main screen
        e("В отправленном нет ссылки.", "There's no link in what was shared.");
        e("Чтобы открыть YouTube на ТВ, один раз нажмите «Связать» ниже.", "To open YouTube on the TV, tap “Pair” below once.");
        e("Эту страницу можно открыть на ТВ после того, как вы нажмёте «Связать» ниже.", "This page opens on the TV once you tap “Pair” below.");
        e("Отмена", "Cancel");
        e("Без доступа к микрофону голосовой ввод не работает.", "Voice typing needs microphone access.");
        e("Микрофон недоступен.", "The microphone is unavailable.");
        e("Остановить трансляцию", "Stop casting");
        e("Ссылка", "Link");
        e("Трансляция", "Casting");
        e("Отправить", "Cast");
        e("Вставить ссылку из буфера", "Paste copied link");
        e("В буфере обмена нет ссылки.", "There's no link on the clipboard.");
        e("Связываюсь с ТВ…", "Contacting the TV…");
        e("Введите код с экрана телевизора", "Enter the code from the TV screen");
        e("Связать", "Pair");
        e("Телевизор", "TV");
        // Settings → TV keys (KeysActivity, KeyVault)
        e("Ключи телевизоров", "TV keys");
        e("Ключи телевизоров не открываются", "The TV keys don't open");
        e("Ключи телевизоров не открываются.", "The TV keys don't open.");
        e("Телефон не может расшифровать сохранённые ключи. Файл с ними цел, новые ключи без вас не создаются. Загрузите ключи из файла или начните с новых.",
          "The phone can't decrypt the saved keys. Their file is kept, and no new keys are made without you. Load the keys from a file or start with new ones.");
        e("Открыть «Ключи телевизоров»", "Open “TV keys”");
        e("Исправить", "Fix");
        e("Не получилось", "That didn't work");
        e("Так бывает, если данные перенесли с другого телефона или Android удалил ключ шифрования. Файл с ключами цел и останется на телефоне.",
          "This happens when the data was copied from another phone or Android deleted the encryption key. The file with the keys stays on the phone.");
        e("Загрузить из файла", "Load from a file");
        e("Сохранить в файл", "Save to a file");
        e("Начать с новых ключей", "Start with new keys");
        e("Начать с новых ключей?", "Start with new keys?");
        e("Телевизоры, ключи которых не нашлись на телефоне, снова спросят разрешение или код. Старый файл останется на телефоне.",
          "TVs whose keys aren't found on the phone ask for permission or a code again. The old file stays on the phone.");
        e("Здесь появятся телевизоры, которые разрешили этому телефону управлять ими.", "TVs that have let this phone control them show up here.");
        e("Ключ ADB", "ADB key");
        e("Один для всех ТВ.", "One for all TVs.");
        e("Свой и прежние: ТВ пустит с любым.", "The current one and earlier ones: a TV lets in any of them.");
        e("Пока нечего сохранять.", "Nothing to save yet.");
        e("Для нового телефона, компьютера или переустановки: телевизоры не попросят связать их заново. Файл зашифрован вашим паролем. Кто знает пароль и получит файл, сможет управлять вашими ТВ.",
          "For a new phone, a computer or a reinstall: the TVs won't ask to be paired again. The file is encrypted with your password. Anyone with the file and the password can control your TVs.");
        e("Забыть ключи «%s»?", "Forget the keys of “%s”?");
        e("Чтобы снова управлять этим телевизором, его нужно будет связать заново. Остальные ТВ не изменятся.",
          "To control this TV again you'll have to pair it again. Other TVs don't change.");
        e("Пароль", "Password");
        e("Пароль для файла", "Password for the file");
        e("Не короче 8 символов. Без него файл не открыть, восстановить пароль нельзя.",
          "At least 8 characters. The file doesn't open without it, and it can't be recovered.");
        e("Пароль слишком короткий.", "The password is too short.");
        e("Пароли не совпали.", "The passwords don't match.");
        e("Шифрую…", "Encrypting…");
        e("Сохраняю…", "Saving…");
        e("сохраните ещё раз.", "save it once more.");
        e("Ключи сохранены в файл.", "The keys are saved to the file.");
        e("Ключи не загружены", "The keys weren't loaded");
        e("Этот файл сделан более новой версией FlingPort. Обновите приложение.", "This file was made by a newer FlingPort. Update the app.");
        e("Это не файл ключей FlingPort (.flingkeys), или он повреждён.", "This isn't a FlingPort key file (.flingkeys), or it's damaged.");
        e("Файл не прочитался.", "The file couldn't be read.");
        e("Выбрать другой файл", "Choose another file");
        e("Пароль от файла", "The file's password");
        e("Тот, с которым файл сохраняли.", "The one the file was saved with.");
        e("Расшифровываю…", "Decrypting…");
        e("Пароль не подошёл, или файл изменён. Попробуйте ещё раз.", "Wrong password, or the file was changed. Try again.");
        e("В файле нет ключей.", "The file has no keys.");
        e("Начать с ключей из файла?", "Start with the keys from the file?");
        e("Старый файл с ключами, который не открывается, останется на телефоне.", "The old key file that doesn't open stays on the phone.");
        e("Взять ключ ADB из файла?", "Use the ADB key from the file?");
        e("У телефона уже есть свой ключ ADB. С ключом из файла телефон войдёт в телевизоры, которые разрешили отладку тому устройству. Прежний ключ останется запасным.",
          "This phone already has its own ADB key. With the key from the file it gets into the TVs that allowed debugging for that device. The current key stays as a spare.");
        e("Оставить свой", "Keep mine");
        e("Взять из файла", "Use the file's");
        e("Заменить ключ «%s»?", "Replace the key of “%s”?");
        e("Для этого ТВ на телефоне уже есть другой ключ (%s). Если телевизор сейчас слушается телефона, оставьте свой.",
          "This phone already has a different key for this TV (%s). If the phone controls the TV now, keep yours.");
        e("Новых ключей в файле нет.", "The file has no new keys.");
        e("Загружено ключей: %d", "Keys loaded: %d");
        // Settings → Keys and permissions
        e("Ключи и разрешения", "Keys and permissions");
        e("Сбросить связь пульта", "Reset the remote pairing");
        e("Сбросить связь пульта?", "Reset the remote pairing?");
        e("FlingPort сделает новый ключ пульта и забудет связанные ТВ. Чтобы снова управлять телевизором, нажмите «Связать» и введите код с его экрана.",
          "FlingPort makes a new remote key and forgets the paired TVs. To control a TV again, tap “Pair” and enter the code from its screen.");
        e("Сбросить", "Reset");
        e("Сбросить ключ отладки", "Reset the debugging key");
        e("Сбросить ключ отладки?", "Reset the debugging key?");
        e("Старый ключ будет удалён. При следующем подключении ТВ снова спросит «Разрешить отладку?», а для беспроводной отладки понадобится новый код.",
          "The old key is deleted. On the next connection the TV asks “Allow debugging?” again, and Wireless debugging needs a new code.");
        e("Забыть разрешения", "Forget permissions");
        e("Забыть разрешения телевизоров?", "Forget TV permissions?");
        e("При следующем подключении телевизор снова спросит разрешение на своём экране.",
          "On the next connection the TV asks for permission on its screen again.");
        e("Это другой ТВ? Настройки → «Забыть разрешения».", "Is this another TV? Settings → “Forget permissions”.");
        e("Подтвердите на экране ТВ", "Confirm on the TV screen");
        e("Разрешите на ТВ", "Allow on the TV");
        e("Телевизор спросит разрешение на своём экране.", "The TV asks for permission on its screen.");
        e("Этого приложения нет на ТВ.", "This app isn't on the TV.");
        e("На этом ТВ нет такой кнопки", "This TV has no such key");
        e("Забыть", "Forget");
        // Updater
        e("У вас последняя версия (%s).", "You have the latest version (%s).");
        e("Не удалось проверить обновления: ", "Couldn't check for updates: ");
        e("В версии %s нет файла Flingport.apk.", "Version %s has no Flingport.apk file.");
        e("Позже", "Later");
        e("Токен не подошёл", "The token didn't work");
        e("Страница FlingPort на GitHub не открывается: обновлений пока не будет. Программа работает как раньше. Не скачивайте FlingPort с других сайтов.", "FlingPort's page on GitHub can't be found, so there are no updates for now. The program keeps working. Don't download FlingPort from other sites.");
        e("Нужен токен GitHub", "A GitHub token is needed");
        e("GitHub не отдаёт обновление без токена: так бывает с приватной копией репозитория. github.com → Settings → Developer settings → Fine-grained tokens → Generate: Repository access — только этот репозиторий, Permissions → Contents — Read-only. Токен хранится только на этом телефоне.", "GitHub doesn't give the update without a token: that happens with a private copy of the repository. github.com → Settings → Developer settings → Fine-grained tokens → Generate: Repository access — only this repository, Permissions → Contents — Read-only. The token is kept on this phone only.");
        e("Сохранить и проверить", "Save and check");
        e("Открыть GitHub", "Open GitHub");
        e("Разрешите установку", "Allow installation");
        e("Открыть настройки", "Open settings");
        e("Скачиваю…", "Downloading…");
        e("Скачиваю… %d%%", "Downloading… %d%%");
        e("Открываю установку…", "Opening the installer…");
        e("файл скачался не полностью", "the file didn't download completely");
        e("подпись нового APK не совпадает с установленным — удалите старый FlingPort и поставьте новый вручную.", "the new APK's signature doesn't match the installed one — uninstall the old FlingPort and install the new one manually.");
        e("Обновление не установилось: ", "The update didn't install: ");
        e("Телевизор ещё не найден.", "No TV found yet.");
        e("На телевизоре", "On the TV");
        e("Сейчас", "Now");
        e("Кнопки", "Buttons");
        e("Тачпад", "Touchpad");
        e("Без звука", "Mute");
        e("Введите текст", "Type text");
        e("Говорите — текст напечатается.", "Speak — the text gets typed.");
        e("Голосовой ввод", "Voice typing");
        e("На телефоне нет распознавания речи.", "This phone has no speech recognition.");
        e("Речь не распознана.", "The speech wasn't recognised.");
        e("Распознаванию речи нужен интернет.", "Speech recognition needs the internet.");
        e("Для этого языка на телефоне нет распознавания речи.", "The phone has no speech recognition for this language.");
        e("Распознавание речи не сработало (код %d).", "Speech recognition failed (code %d).");
        e("Сменить", "Switch");
        e("Воспроизводится", "Playing");
        e("видеофайл · Chromecast", "video file · Chromecast");
        e("откроется в YouTube", "opens in YouTube");
        e("сначала «Связать»", "tap “Pair” first");
        e("откроется на ТВ", "opens on the TV");
        e("Отправить вместо текущего", "Cast this instead");
        e("Недавние", "Recent");
        e("ТВ выключен", "TV is off");
        e("Подключаюсь…", "Connecting…");
        e("Главный экран", "Home screen");
        e("ТВ", "TV");
        e("Откройте FlingPort", "Open FlingPort");
        e("Обновить", "Update");
        e("Обновить данные", "Refresh");
        e("Свайп — стрелки · касание — OK", "Swipe — arrows · tap — OK");
        e("долгое нажатие — назад", "long press for Back");

        // 0.4: phone files, playback notification, sleep timer, settings
        e("Сейчас на ТВ", "Now on TV");
        e("Не удалось открыть файл.", "Couldn't open the file.");
        e("Пропущено файлов: %d — %s", "Files skipped: %d — %s");
        e("Назад на 30 с", "Back 30 s");
        e("Вперёд на 30 с", "Forward 30 s");
        e("Закрыть", "Close");
        e("На «%s»", "On “%s”");
        e("Предыдущий", "Previous");
        e("Следующий", "Next");
        e("Пауза", "Pause");
        e("Воспроизвести", "Play");
        e("Отправляю на ТВ…", "Sending to the TV…");
        e("Продолжаю с %s: %s", "Resuming at %s: %s");
        e("Отправляю файлы на ТВ (%d)…", "Sending %d files to the TV…");
        e("На телефоне нет приложения для выбора файлов.", "This phone has no app for picking files.");
        e("Файл на ТВ", "File to TV");
        e("На ТВ уходят только видео, музыка и фото.", "Only video, music and photos go to the TV.");
        e("Не удалось прочитать фото.", "Couldn't read the photo.");
        e("Таймер сна", "Sleep timer");
        e("Действия", "Actions");
        e("Настройки ТВ", "TV settings");
        e("Сменить ТВ", "Switch TV");
        e("Выключить таймер", "Cancel the timer");
        e("Таймер сна выключен", "Sleep timer cancelled");
        e("ТВ выключится в %s", "The TV will turn off at %s");
        e("Через %d мин", "In %d min");
        e("Через 1 час", "In 1 hour");
        e("Через 1,5 часа", "In 1.5 hours");
        e("Через %d часа", "In %d hours");
        e("в %s", "at %s");
        e("выкл.", "off");
        e("Настройки", "Settings");
        e("Play Игры", "Play Games");                       // TV app names (TvApps.KNOWN_APPS)
        e("%s Гц", "%s Hz");
        e("Назад", "Back");
        e("Светлая", "Light");
        e("Тёмная", "Dark");
        e("Авто", "Auto");
        e("Цвет акцента", "Accent colour");
        e("Синий", "Blue");
        e("Индиго", "Indigo");
        e("Фиолетовый", "Purple");
        e("Розовый", "Pink");
        e("Бирюзовый", "Teal");
        e("Зелёный", "Green");
        e("Графит", "Graphite");
        e("Свой цвет", "Your own colour");
        e("Субтитры", "Subtitles");
        e("Первые шаги", "First steps");
        e("Тема", "Theme");
        e("Сведения", "Info");
        e("Сведения о ТВ и действия с ним работают через отладку по Wi‑Fi.", "TV details and actions work over Wireless debugging.");
        e("Спрашиваю ТВ…", "Asking the TV…");
        e("ТВ не ответил: ", "The TV didn't answer: ");
        e("Модель", "Model");
        e("патч %s", "patch %s");
        e("Экран", "Screen");
        e("Память", "Memory");
        e("Хранилище", "Storage");
        e("свободно %s из %s", "%s free of %s");
        e("Работает", "Up for");
        e("Приложений", "Apps");
        e("Закрыть «%s»", "Close %s");
        e("«%s» закрыто", "%s closed");
        e("Очистить кэш приложений", "Clear the apps' cache");
        e("Перезагрузить ТВ", "Restart the TV");
        e("Скрыть громкость приставки", "Hide the box's volume");
        e("Громкость %s: %s из %s", "%s volume: %s of %s");
        e("Скрыть громкость других устройств", "Hide the other devices' volume");
        e("Телевизор %s", "%s TV");
        e("Звуковая система", "Audio system");
        e("Звуковая система %s", "%s audio system");
        e("Громкость: %s", "Volume: %s");
        e("Звук идёт через «%s». Его громкость FlingPort меняет, когда приставка передаёт громкость по HDMI-CEC.",
                "The sound goes through %s. FlingPort changes its volume when the box passes the volume on over HDMI-CEC.");
        e("Перезагрузить ТВ?", "Restart the TV?");
        // the TV's apps (AppsActivity)
        e("Приложения ТВ", "TV apps");
        e("Установить APK", "Install APK");
        e("Недоступно в этой версии", "Not in this version");
        e("Поиск", "Search");
        e("Пользовательские", "User");
        e("Системные", "System");
        e("Отключённые", "Disabled");
        e("Порядок", "Sort by");
        e("Имя", "Name");
        e("Дата", "Date");
        e("Размер", "Size");
        e("Загружаю список…", "Loading the list…");
        e("Нет приложений", "No apps");
        e("Ничего не нашлось", "Nothing found");
        e("Сбросить фильтры", "Reset filters");
        e("ТВ прислал пустой список приложений.", "The TV sent an empty list of apps.");
        e("На пульт", "Add to remote");
        e("На пульте", "On the remote");
        e("Убрать с пульта", "Remove from remote");
        e("Другие выходы", "Other outputs");
        e("Ввести адрес ТВ", "Enter the TV's address");
        e("Перетащите плитку или нажмите на неё", "Drag a tile or tap it");
        e("Выбрать приложения", "Choose apps");
        e("Убрано: %s", "Removed: %s");
        e("Порядок изменён", "Order changed");
        e("На пульте помещается приложений: %d", "Apps the remote has room for: %d");
        e("Уже на пульте: %s", "Already on the remote: %s");
        e("Одинаковые плитки объединены: %d", "Duplicate tiles merged: %d");
        e("Вернуть прежние плитки", "Bring back the old tiles");
        e("Приложений: %d", "Apps: %d");
        e("Выбрано: %d", "Selected: %d");
        e("Все", "All");
        e("КБ", "KB");
        e("Версия", "Version");
        e("Установлено", "Installed");
        e("Обновлено", "Updated");
        e("Системное", "System");
        e("Пользовательское", "User");
        e("Отключено", "Disabled");
        e("Удалено", "Removed");
        e("Остановить", "Stop");
        e("Очистить", "Clear");
        e("Очистить данные", "Clear data");
        e("Очистить данные «%s»?", "Clear the data of %s?");
        e("Настройки и файлы приложения удалятся.", "Its settings and files will be deleted.");
        e("Настройки и файлы приложений удалятся.", "Their settings and files will be deleted.");
        e("Отключить", "Disable");
        e("Отключить «%s»?", "Disable %s?");
        e("Приложение скроется с ТВ, пока его не включат.", "The app is hidden on the TV until enabled.");
        e("Удалить", "Uninstall");
        e("Удалить «%s»?", "Uninstall %s?");
        e("Системное приложение: ТВ может работать хуже. Вернуть можно здесь же.", "A system app: the TV may work worse. You can restore it here.");
        e("Среди них системные: ТВ может работать хуже. Вернуть можно здесь же.", "Some are system apps: the TV may work worse. You can restore them here.");
        e("Вернуть", "Restore");
        e("готово", "done");
        e("Не удалось: %s", "Failed: %s");
        e("%s: %d из %d…", "%s: %d of %d…");
        e("%s: %d из %d", "%s: %d of %d");
        e("Разрешения", "Permissions");
        e("Нет разрешений", "No permissions");
        e("Скачать APK", "Download APK");
        e("APK не найден", "APK not found");
        e("Скачиваю · %d%%", "Downloading · %d%%");
        e("Скачиваю %d из %d · %d%%", "Downloading %d of %d · %d%%");
        e("Сохранено в «Загрузки/Fling»", "Saved to Downloads/Fling");
        e("Нет доступа к памяти", "No storage access");
        e("Телевизор выключится и включится снова — около минуты.", "The TV turns off and on again — about a minute.");
        e("Перезагрузить", "Restart");
        e("ТВ перезагружается…", "The TV is restarting…");
        e("Очищаю кэш…", "Clearing the cache…");
        e("Освобождено %s", "Freed %s");
        e("Кэш уже был пуст", "The cache was already empty");
        e("ГБ", "GB");
        e("МБ", "MB");
        e("%d д %d ч", "%d d %d h");
        e("%d ч %d мин", "%d h %d min");
        e("%d мин", "%d min");
        e("Введите 6 цифр из окна на ТВ.", "Type the 6 digits from the window on the TV.");
        e("Код — 6 цифр с экрана ТВ.", "The code is the 6 digits on the TV screen.");
        e("Связываю…", "Pairing…");
        e("Не получилось.", "Didn't work.");
        e("На ТВ включена «Беспроводная отладка»: с ней ADB работает и после перезагрузки ТВ. Выключить её можно в настройках ТВ «Для разработчиков».",
                "“Wireless debugging” was turned on for the TV, so ADB keeps working after the TV restarts. You can turn it off in the TV's Developer options.");
        e("Сопряжение по коду требует Android 12 или новее.", "Pairing with a code needs Android 12 or newer.");
        e("Введите код с экрана YouTube на ТВ.", "Type the code from YouTube on the TV.");
        e("YouTube не ответил, попробуйте ещё раз.", "YouTube didn't answer, try again.");
        e("Быстрые кнопки", "Fast keys");
        e("Закрепить пульт", "Pin the remote");
        e("Пульт закреплён", "Remote pinned");
        e("Пульт откреплён", "Remote unpinned");
        e("Оптимизация ТВ", "Optimise TV");
        e("Оптимизация", "Optimise");
        e("Отключить выбранное", "Disable selected");
        e("Вернуть всё", "Restore all");
        e("Смотрю, что установлено на ТВ…", "Looking at what's installed on the TV…");
        e("Неизвестный ТВ", "Unknown TV");
        e("FlingPort не проверялся на этом ТВ, возможны сбои. Любое изменение отменяет кнопка «Вернуть всё».", "FlingPort hasn't been tested on this TV; things may break. “Restore all” undoes any change.");
        e("Безопасно", "Safe");
        e("Осторожно", "Caution");
        e("Для опытных", "Expert");
        e("Показать", "Show");
        e("Скрыть", "Hide");
        e("Реклама, промо, телеметрия и демо-режимы: то, чем вы пользуетесь, продолжит работать.", "Ads, promos, telemetry and demo modes: what you use keeps working.");
        e("Какая функция пропадёт, сказано в описании.", "Some feature goes away — the description says which.");
        e("Системные части, на которые опираются некоторые ТВ. Только если понимаете, что делаете.", "System parts some TVs rely on. Only if you know what you are doing.");
        e("отключено FlingPort", "disabled by FlingPort");
        e("отключают на %d ТВ", "disabled on %d TVs");
        e("Отключить снова", "Disable again");
        e("ТВ включил обратно: %s", "The TV turned back on: %s");
        e("нужно для входов HDMI", "needed for the HDMI inputs");
        e("ТВ сразу включил обратно", "the TV turned it right back on");
        e("уже отключено", "already off");
        e("изменено FlingPort", "changed by FlingPort");
        e("Анимации", "Animations");
        e("Как в системе", "As in the system");
        e("частично", "partial");
        e("сейчас: ", "now: ");                         // Settings → Language, beside "As the system": "now: Русский"
        e("Всегда", "Always");
        e("Выключены", "Off");
        e("Показать анимацию", "Play the animation");
        e("Анимации быстрее (×0,5)", "Faster animations (×0.5)");
        e("Окна, переходы и анимации интерфейса в два раза короче. Сейчас: ", "Window, transition and UI animations take half as long. Now: ");
        e(". Прежние значения FlingPort запомнит и вернёт кнопкой «Вернуть всё».", ". FlingPort keeps the old values and puts them back with “Restore all”.");
        e("окна", "windows");
        e("переходы", "transitions");
        e("анимации", "animator");
        e("Это Fire OS (Amazon), а не Google TV. Часть служб Amazon защищена и не отключится, а обновление Fire OS может включить отключённое обратно.", "This is Fire OS (Amazon), not Google TV. Some Amazon services are protected and won't disable, and a Fire OS update may turn disabled apps back on.");
        e("После обновления прошивки ТВ может включить приложения обратно — отключите их снова.", "After a firmware update the TV may turn apps back on — disable them again.");
        e("Найдено на ТВ: %d, из них включено: %d. Ничего не отмечено — выберите сами.", "Found on the TV: %d, still on: %d. Nothing is ticked — choose yourself.");
        e("На этом ТВ нет приложений из списков FlingPort — чистить нечего.", "This TV has none of the apps on FlingPort's lists — nothing to clean up.");
        e("…и ещё %d", "…and %d more");
        e("Отключить на «%s»: %d?", "Disable on “%s”: %d?");
        e("Да, отключить", "Yes, disable");
        e("Отключаю %d из %d: %s…", "Disabling %d of %d: %s…");
        e("Включаю %d из %d: %s…", "Enabling %d of %d: %s…");
        e("Отключено: %d из %d.", "Disabled: %d of %d.");
        e("Анимации: 0,5.", "Animations: 0.5.");
        e("Анимации: не вышло.", "Animations: failed.");
        e("Анимации: как было.", "Animations: as before.");
        e("Не вышло:", "Failed:");
        e("Если что-то работает не так — нажмите «Вернуть всё».", "If something misbehaves, press “Restore all”.");
        e("Включить обратно всё, что FlingPort изменил на «%s» (%d)?", "Turn back on everything FlingPort changed on “%s” (%d)?");
        e("Включено обратно: %d из %d.", "Turned back on: %d of %d.");
        e("Спросить ещё раз", "Ask again");
        e("Названия и значки приложений ТВ", "Names and icons of the TV's apps");
        e("Янтарный", "Amber");
        e("Телефон не подключён к домашней сети. Включите Wi‑Fi.", "The phone isn't on your home network. Turn on Wi‑Fi.");
        e("ТВ выключен или его закрывает VPN. Проверьте ТВ, затем разрешите в VPN доступ к локальной сети.",
                "The TV is off or a VPN is in the way. Check the TV, then allow local network access in the VPN.");
        e("Похоже, ТВ в другой сети. Подключите телефон и ТВ к одному роутеру.", "The TV seems to be on another network. Connect the phone and the TV to the same router.");
        e("ТВ не отвечает: выключен или спит.", "The TV doesn't answer: off or asleep.");
        e("ТВ не отвечает через %s.", "The TV doesn't answer over %s.");
        e("Без помощника", "Skip the helper");
        e("Выберите ТВ", "Choose the TV");
        e("Включаю ТВ…", "Turning the TV on…");
        e("На этот ТВ уходит только первый файл", "Only the first file goes to this TV");
        e("Поставить", "Install");
        e("Чёткая картинка в LIVE", "Sharper picture in LIVE");
        e("Вибрация", "Vibration");
        e("Подключаю геймпад…", "Connecting the gamepad…");
        e("Геймпад работает через отладку по Wi‑Fi.", "The gamepad works over Wi‑Fi debugging.");
        e("Геймпад", "Gamepad");
        e("Мышь", "Mouse");
        e("ЛКМ", "Left");
        e("ПКМ", "Right");
        e("Подключаю мышь…", "Connecting the mouse…");
        e("Мышь работает через отладку по Wi‑Fi.", "The mouse works over Wi‑Fi debugging.");
        e("Мышь работает через отладку по Wi‑Fi — Настройки → «Первые шаги».", "The mouse works over Wi‑Fi debugging — Settings → \"First steps\".");
        e("Нужна отладка по Wi‑Fi", "Needs Wi‑Fi debugging");
        e("Ведите пальцем — курсор, касание — клик", "Slide to move, tap to click");
        e("Два пальца — прокрутка и «Назад»", "Two fingers: scroll and Back");
        e("без звука", "muted");
        e("Громкость — на ТВ за приставкой", "Volume on the TV behind the box");
        e("Громкость меняет сам телевизор.", "The TV itself changes the volume.");
        e("Выберите телевизор", "Choose the TV");
        e("Телефон и ТВ — в одной сети Wi‑Fi.", "The phone and the TV on the same Wi‑Fi.");
        e("На ТВ появится код из 6 символов.", "The TV will show a 6-character code.");
        e("Жду код на ТВ…", "Waiting for the code on the TV…");
        e("Проверяю код…", "Checking the code…");
        e("Не получилось. Попробуйте ещё раз.", "Didn't work. Try again.");
        e("Ещё раз", "Try again");
        e("Включите отладку на ТВ", "Turn on debugging on the TV");
        e("Отладка работает.", "Debugging works.");
        e("Ставлю помощник на ТВ…", "Installing the helper on the TV…");
        e("Как на картинке: 7 раз «Сборка», затем «Отладка по USB» или «Отладка по Wi‑Fi» → «Подключить по коду».", "As in the picture: \"Build\" 7 times, then \"USB debugging\" or \"Wireless debugging\" → \"Pair with code\".");
        e("На ТВ: «Разрешить отладку?» → «Всегда разрешать» → «Разрешить».", "On the TV: \"Allow debugging?\" → \"Always allow\" → \"Allow\".");
        e("Проверяю…", "Checking…");
        e("Окна на ТВ нет? Выключите и включите «Отладка по USB», затем «Проверить».", "No window on the TV? Turn \"USB debugging\" off and on, then \"Check\".");
        e("ТВ не ответил: отладка выключена.", "The TV didn't answer: debugging is off.");
        e("На ТВ: «Отладка по Wi‑Fi» → «Подключить устройство с помощью кода».", "On the TV: \"Wireless debugging\" → \"Pair device with pairing code\".");
        e("Остальное — потом: Настройки → «Первые шаги».", "The rest later: Settings → \"First steps\".");
        e("Выбрать", "Choose");
        e("Свяжите пульт", "Pair the remote");
        e("Введите код с экрана ТВ.", "Type the code from the TV screen.");
        e("Показать код", "Show the code");
        e("Всё готово", "All set");
        e("Начать", "Start");
        e("Проверить", "Check");
        e("Кнопками ±30 с", "Keys ±30 s");
        e("Точно, по коду", "Exact, with a code");
        e("Подключить YouTube на ТВ", "Link YouTube on the TV");
        e("На телевизоре откройте YouTube → Настройки → «Подключить телевизор по коду» и введите код с экрана.", "On the TV open YouTube → Settings → \"Link with TV code\" and type the code from the screen.");
        e("Подключить", "Link");
        e("Не получилось: ", "Didn't work: ");
        e("Точно — перемотка до секунды и скорость.", "Exact: seek to the second, and speed.");
        e("Отключить YouTube", "Unlink YouTube");
        e("YouTube на ТВ не ответил: ", "YouTube on the TV didn't answer: ");
        e("YouTube на ТВ не подключён", "YouTube on the TV isn't linked");
        e("Код не подошёл — проверьте его на экране ТВ.", "The code didn't work — check it on the TV screen.");
        e("На телефоне", "On the phone");
        e("С начала", "From the start");
        e("Скорость", "Speed");
        e("Ссылка с текущим моментом скопирована.", "Link to this moment copied.");
        e("Ссылка скопирована.", "Link copied.");
        e("Уведомление о воспроизведении", "Playback notification");
        e("Пульт ТВ", "TV remote");
        e("Питание", "Power");
        e("Тише", "Volume down");
        e("Громче", "Volume up");
        e("Пауза / пуск", "Play / pause");
        e("Кнопки громкости телефона", "Phone volume keys");
        e("О программе", "About");
        // Settings → About → Open-source licences (Licences)
        e("Лицензии открытого ПО", "Open-source licences");
        e("FlingPort распространяется по лицензии MIT и использует компоненты с открытым кодом. Нажмите на файл, чтобы прочитать его.",
                "FlingPort is released under the MIT licence and uses open-source components. Tap a file to read it.");
        e("Тексты лицензий не найдены в этой сборке.", "This build has no licence texts.");
        e("Лицензия FlingPort (MIT)", "FlingPort's licence (MIT)");
        e("Уведомление об авторстве", "Attribution notice");
        e("Авторы и благодарности", "Credits");
        e("Сторонние компоненты", "Third-party notices");
        e("Apache 2.0: AndroidX, Material, scrcpy-server", "Apache 2.0: AndroidX, Material, scrcpy-server");
        e("BSD 3-Clause: корневые сертификаты Cast (openscreen)", "BSD 3-Clause: Cast root certificates (openscreen)");
        e("Не удалось открыть файл", "Couldn't open the file");
        e("FlingPort — порт Fling (Damion Rashford, Tatiana). Разработка: orfixe. Лицензия MIT.",
          "FlingPort is a port of Fling (Damion Rashford, Tatiana). Developed by orfixe. MIT licence.");
        e("Проверить обновления", "Check for updates");

        // TV chooser (DevicePicker)
        e("GitHub ограничил число проверок с этого адреса. Попробуйте через час.", "GitHub limited checks from this address. Try again in an hour.");
        e("Tailscale включён", "Tailscale is on");
        e("Tailscale выключен", "Tailscale is off");
        e("Вне дома", "Away from home");
        e("В сети", "Online");
        e("Wi‑Fi", "Wi‑Fi");
        e("Искать снова", "Search again");
        e("Ищу устройства…", "Looking for devices…");
        e("Вернуть название ТВ", "Use the TV's own name");
        e("Открыть", "Open");
        e("ТВ включён и подключён к той же сети Wi‑Fi, что и телефон. Гостевая сеть не подходит.",
                "The TV is on and on the same Wi‑Fi as the phone. A guest network won't do.");
        e("VPN на телефоне выключен.",
                "The VPN on the phone is off.");
        e("Android TV и Google TV: Настройки → Система → Об устройстве → 7 раз «Сборка ОС Android TV». Затем Система → Для разработчиков → «Отладка по USB» или «Отладка по Wi‑Fi».",
                "Android TV and Google TV: Settings → System → About → press “Android TV OS build” 7 times. Then System → Developer options → “USB debugging” or “Wireless debugging”.");
        e("Проверяю %s…", "Checking %s…");
        e("Сейчас выбран", "Selected");
        e("Добавить устройство", "Add a device");
        e("Назад к списку", "Back to the list");
        e("IP-адрес ТВ", "The TV's IP address");
        e("Найти", "Find");
        e("не в сети", "offline");
        e("Адрес и название", "Address and name");
        e("Телевизоры", "TVs");
        e("Устройства", "Devices");
        e("Устройства не найдены", "No devices found");
        e("Устройства из списка не отвечают: выключены или спят.", "The devices in the list don't answer: off or asleep.");
        e("Убрать из списка", "Remove from the list");
        e("Установить", "Install");
        e("Устройство Android", "Android device");
        // infrared remote (IrRemote, IrUi)
        e("ИК", "IR");
        e("Добавить по ИК", "Add by IR");
        e("Наведите телефон на ТВ и нажмите «Питание»", "Point the phone at the TV and tap “Power”");
        e("Вариант %d из %d", "Option %d of %d");
        e("Сработало", "It worked");
        e("Следующий вариант", "Next option");
        e("Название", "Name");
        e("Канал −", "Channel −");
        e("Канал +", "Channel +");
        e("Меню", "Menu");
        e("По ИК трансляции нет", "No casting over IR");

        // Cast device authentication (CastAuth)
        e("Устройство не подтвердило, что это настоящий Chromecast, поэтому FlingPort не стал с ним соединяться.", "The device didn't prove it is a genuine Chromecast, so FlingPort didn't connect to it.");

        // LIVE: scrcpy session (Scrcpy)
        e("Файл scrcpy-server не совпал с контрольной суммой, поэтому он не запущен.", "The scrcpy-server file didn't match its checksum, so it wasn't started.");
        e("Для LIVE нужна отладка на ТВ.", "LIVE needs debugging on the TV.");
        e("Для LIVE нужна отладка: Настройки → «Первые шаги».", "LIVE needs debugging: Settings → \"First steps\".");
        // an error's repair, on the bar beside it
        e("ТВ не принимает пульт.", "The TV doesn't accept the remote.");
        e("Связать заново", "Pair again");
        e("Переподключить", "Reconnect");
        e("Проверить связь", "Check connection");
        e("%s. Нажмите, чтобы проверить связь с этим ТВ.", "%s. Tap to check this TV.");
        e("Спросить", "Ask");
        e("Разрешить", "Allow");
        e("Как включить", "How to turn it on");
        e("Отладка разрешена.", "Debugging allowed.");
        e("Отладка на ТВ выключена.", "Debugging is off on the TV.");
        e("ТВ не ответил на запрос отладки.", "The TV didn't answer the debugging request.");
        e("ТВ снова спрашивает разрешение на отладку.", "Asking the TV for debugging permission again.");
        e("ТВ отключил видео.", "The TV turned the video off.");
        e("ТВ не смог настроить видео.", "The TV couldn't set up the video.");
        e("ТВ не запустил scrcpy: %s", "The TV didn't start scrcpy: %s");
        e("Не удалось скачать scrcpy-server: ", "Couldn't download scrcpy-server: ");

        // LIVE: screen and mini remote (LiveActivity)
        e("ТВ больше не выбран. Закройте LIVE и откройте снова из пульта.",
          "No TV is selected. Close LIVE and open it again from the remote.");
        e("Выбран другой ТВ. Закройте LIVE и откройте снова из пульта.",
          "Another TV is selected. Close LIVE and open it again from the remote.");
        e("Подключение…", "Connecting…");
        e("Переподключение…", "Reconnecting…");
        e("Снижаю качество…", "Lowering the quality…");
        e("Повторить", "Retry");
        e("Видео с ТВ прервалось.", "The video from the TV stopped.");
        e("Телефон не может показать видео с этого ТВ.", "This phone can't play the video from this TV.");
        e("Здесь видна задержка. Чёрное видео в YouTube или Netflix — защита от записи, меню при этом видно.", "The delay shows here. Black video in YouTube or Netflix is copy protection; the menus still show.");
        e("Касание — OK, свайп — стрелки, удержание — «Назад»", "Tap for OK, swipe for the arrows, press and hold for Back");
        e("Домой", "Home");
        e("Вверх", "Up");
        e("Вниз", "Down");
        e("Влево", "Left");
        e("Вправо", "Right");
        e("Пауза / воспроизведение", "Play/pause");
        e("Клавиатура", "Keyboard");
        e("мс", "ms");
        // installing apps on the TV (InstallActivity)
        e("Установка на ТВ", "Install on TV");
        e("Выбрать файлы", "Choose files");
        e("Установить (%d)", "Install (%d)");
        e("Разрешить откат версии", "Allow downgrade");
        e("Выдать разрешения", "Grant permissions");
        e("Читаю файл…", "Reading the file…");
        e("В очереди", "Queued");
        e("Подключаюсь к ТВ…", "Connecting to the TV…");
        e("Устанавливаю…", "Installing…");
        e("Копирую OBB…", "Copying OBB…");
        e("Отменено", "Cancelled");
        e("%s из %s МБ · %s МБ/с", "%s of %s MB · %s MB/s");
        e("частей: %d", "%d parts");
        e("Не APK-файл", "Not an APK file");
        e("Файл не открылся", "Can't open the file");
        e("Зашифрованный .apkm — установить нельзя", "Encrypted .apkm can't be installed");
        e("Подтвердите на ТВ «Разрешить отладку» и повторите", "Accept “Allow debugging” on the TV and retry");
        e("Нужен ADB: «Отладка по сети» на ТВ", "Needs ADB: network debugging on the TV");
        e("Связь прервалась", "Connection lost");
        e("Другая подпись — удалите старую версию", "Different signature — uninstall the old version");
        e("На ТВ версия новее — разрешите откат", "Newer version on the TV — allow downgrade");
        e("Нужен более новый Android", "Needs a newer Android");
        e("Слишком старое для этого Android", "Too old for this Android");
        e("Не для процессора этого ТВ", "Not for this TV's CPU");
        e("Мало места на ТВ", "Not enough space on the TV");
        e("Не хватает частей приложения", "Parts of the app are missing");
        e("Конфликт с другим приложением", "Conflicts with another app");
        e("Нет нужной библиотеки на ТВ", "A required library is missing on the TV");
        e("ТВ запретил установку", "The TV blocked the install");
        e("Установка прервана", "Installation aborted");
        e("Файл повреждён", "The file is damaged");
    }

    static {
        // arranging the remote (MainActivity, RemoteLayout)
        e("Классический", "Classic");
        e("Компактный", "Compact");
        e("Крупные кнопки", "Large keys");
        e("Плиток в ряд", "Tiles per row");
        e("Размер кнопок", "Button size");
        e("Все изменения вы вносите на свой риск. FlingPort и его авторы не несут ответственности за последствия любых ваших действий с телевизором, включая сбои в работе и потерю функций.",
                "You make all changes at your own risk. FlingPort and its authors accept no liability for the consequences of anything you do to your TV, including malfunctions and lost features.");
        e("Аналоговый пульт", "Analog remote");
        // Settings → the remote keys' look (the same words as the desktop app)
        // Settings → the main screen's layout (the desktop app's "Вид панели")
        e("Вид панели", "Panel layout");
        e("Шаблон", "Template");
        e("Наборы", "Presets");
        e("Стиль кнопок", "Button style");
        e("Форма кнопок", "Button shape");
        e("Сбросить вид панели", "Reset panel layout");
        e("Блоки можно перетаскивать и на главном экране: карандаш над пультом.", "Blocks can also be dragged on the main screen: the pencil above the remote.");
        e("Стиль", "Style");
        e("Форма", "Shape");
        e("Тональные", "Tonal");
        e("Залитые", "Filled");
        e("Контур", "Outline");
        e("Без фона", "No fill");
        e("Круг", "Round");
        e("Скруглённые", "Rounded");
        e("Квадрат", "Square");
        e("Край круга — стрелки, центр — OK, удержание — «Назад». Кнопки возвращаются в Настройках → «Пульт».",
                "The edge of the circle is the arrows, the centre is OK, hold it for Back. The keys come back in Settings → Remote.");
        e("Плитки приложений ТВ. Удерживайте плитку и тяните, чтобы переставить.", "Tiles of the TV's apps. Hold a tile and drag to move it.");
        e("Тачпад: свайп — стрелки, касание — OK. Мышь: курсор на ТВ, нужна отладка.", "Touchpad: swipe for the arrows, tap for OK. Mouse: a pointer on the TV, needs debugging.");
        e("Кнопки громкости телефона тоже работают.", "The phone's volume keys work too.");
        e("Текст уходит в поле, открытое на ТВ. Микрофон: удерживайте и говорите.", "The text goes into the field open on the TV. Mic: hold and speak.");
        e("Клавиша пульта, приложение, текст или уровень громкости. Добавляются в настройке пульта — карандаш.", "A remote key, an app, text or a volume level. Added while arranging the remote (the pencil).");
        e("Пульт сохранён", "Remote saved");
        e("Изменения не сохранены", "Changes not saved");
        e("Выше", "Up");
        e("Ниже", "Down");
        e("Приложения", "Apps");
        e("Кнопки · Тачпад · Мышь", "Buttons · Touchpad · Mouse");
        e("Стрелки", "Arrow keys");
        e("Громкость", "Volume");
        e("Ползунки громкости", "Volume sliders");
        e("Свои кнопки", "Own keys");
        e("пинг %d мс", "ping %d ms");
        e("пинг <1 мс", "ping <1 ms");
        e("пинг —", "ping —");
        e("кадры —", "fps —");
        e("нет ответа", "no answer");
        e("не установлен", "not installed");
        e("Поставить Fling Agent", "Install Fling Agent");
        e("Обновить Fling Agent", "Update Fling Agent");
        e("Ставлю Fling Agent. Если ТВ спросит — подтвердите на его экране.", "Installing Fling Agent. If the TV asks, confirm on its screen.");
        e("Fling Agent работает", "Fling Agent is running");
        e("Fling Agent не установился: ", "Fling Agent didn't install: ");
        e("Держит ТВ на связи во сне и предупреждает о неполадках.", "Keeps the TV reachable while it sleeps and warns about problems.");
        e("Пульт работает и без него. Меньше 110 КБ, без интернета, можно удалить.", "The remote works without it. Under 110 KB, no internet access, can be removed.");
        e("Удалить Fling Agent с ТВ «%s»?", "Remove Fling Agent from the TV “%s”?");
        e("ТВ может пропадать из сети во сне, а предупреждений о месте и нагреве не будет. Затемнение, включённое с компьютера, снимется. Пульт и трансляция останутся.",
                "The TV may drop off the network while it sleeps, and there will be no warnings about space and heat. Dimming switched on from a computer goes off. The remote and casting stay.");
        e("Fling Agent удалён", "Fling Agent removed");
        e("Fling Agent не удалился: ", "Fling Agent wasn't removed: ");
        e("мало места", "low storage");
        e("мало памяти", "low memory");
        e("перегрев", "overheating");
        e("слабый Wi‑Fi", "weak Wi‑Fi");
        e("отладка выключена", "debugging off");
        e("работает ✓", "running ✓");
        e("Показать значки приложений?", "Show the apps' icons?");
        e("FlingPort поставит на ТВ помощник: он только читает названия и значки.",
                "FlingPort installs a helper on the TV: it only reads the apps' names and icons.");
        e("Не нужно", "No, thanks");
        e("Быстрый жест уводит курсор дальше, медленный — точно.", "A quick swipe goes further, a slow one is precise.");
        e("Мышь: касание — щелчок, два пальца — прокрутка. Удерживайте значок мыши — скорость.",
                "Mouse: tap to click, two fingers to scroll. Hold the mouse icon for its speed.");
        e("Скорость курсора: %s×", "Pointer speed: %s×");
        e("Ускорение", "Acceleration");
        e("При медленном движении пальца курсор идёт точно за ним.",
                "With a slow move the pointer follows the finger exactly.");
        e("Связь с ТВ прервалась — подключаюсь снова.", "The link to the TV dropped. Connecting again.");
        e("ТВ не ответил вовремя — подключаюсь снова.", "The TV didn't answer in time. Connecting again.");
        e("ТВ не принял подключение. Он включён?", "The TV refused the connection. Is it on?");
        e("Добавить кнопку", "Add a key");
        e("Переименовать", "Rename");
        e("Сдвинуть левее", "Move left");
        e("Сдвинуть правее", "Move right");
        e("Название кнопки", "Key name");
        e("Навигация", "Navigation");
        e("Воспроизведение", "Playback");
        e("Каналы и цифры", "Channels and digits");
        e("Цветные кнопки", "Colour keys");
        e("Другое", "Other");
        e("Играть / пауза", "Play / pause");
        e("Стоп", "Stop");
        e("Назад 10 с", "Back 10 s");
        e("Вперёд 10 с", "Forward 10 s");
        e("Предыдущее", "Previous");
        e("Следующее", "Next");
        e("Аудиодорожка", "Audio track");
        e("Источник", "Input");
        e("Телегид", "Guide");
        e("Инфо", "Info");
        e("Красная", "Red");
        e("Зелёная", "Green");
        e("Жёлтая", "Yellow");
        e("Синяя", "Blue");
        e("Вкл / выкл", "On / off");
        e("Включить", "Turn on");
        e("Сон", "Sleep");
        e("Приложение", "App");
        e("Свой текст", "Own text");
        e("Громкость на уровень", "Volume to a level");
        e("Нужно число от 0 до 100.", "Enter a number from 0 to 100.");
        e("Громкость %s", "Volume %s");
        e("Ввод текста", "Typing");
        // self-check (Guard)
        e("Эта копия FlingPort изменена и не работает с ТВ.", "This copy of FlingPort was modified and won't work with a TV.");
        e("Скачать FlingPort с GitHub", "Get FlingPort from GitHub");
        e("Файл %s повреждён — переустановите FlingPort", "The file %s is damaged — reinstall FlingPort");
        e("Файл обновления повреждён", "The update file is damaged");
        e("Файл обновления не от FlingPort", "The update file isn't from FlingPort");
        // the TV as the phone's speaker (SpeakerService)
        e("Звук телефона на ТВ", "Phone sound on the TV");
        e("Вернуть звук на телефон", "Sound back to the phone");
        e("Звук вернулся на телефон", "The sound is back on the phone");
        e("Звук остался на телефоне", "The sound stays on the phone");
        e("Нужен Android 10 или новее на телефоне.", "This needs Android 10 or newer on the phone.");
        e("Без звука на телефоне", "Silent phone");
        e("Музыка и игры с телефона зазвучат из телевизора. Звонки, уведомления и будильники останутся на телефоне. "
                        + "Android спросит разрешение на запись или трансляцию — так он даёт доступ к звуку. "
                        + "Видео на телефоне будет отставать от звука, а приложения, которые запрещают запись звука, на ТВ не слышны.",
                "Music and games from the phone will play through the TV. Calls, notifications and alarms stay on the phone. "
                        + "Android will ask to allow recording or casting — that's how it gives access to the sound. "
                        + "Video on the phone will run behind its sound, and apps that forbid sound recording stay silent on the TV.");
        e("Музыка", "Music");
        e("Подключаю звук к ТВ…", "Connecting the sound to the TV…");
        e("Без доступа к записи звука Android не отдаёт звук музыки и игр.", "Without the audio recording permission Android doesn't give out the sound of music and games.");
        e("Android не дал записать звук", "Android didn't allow capturing the sound");
        e("Помощник на ТВ устарел — обновите FlingPort", "The helper on the TV is outdated — update FlingPort");
        e("Помощник FlingPort на ТВ выключен.", "FlingPort's helper on the TV is turned off.");
        e("ТВ не может играть звук: %s", "The TV can't play the sound: %s");
        e("Играет на ТВ · %s", "Playing on the TV · %s");
        e("ТВ закрыл соединение", "The TV closed the connection");
        e("Звук на ТВ остановлен: %s", "Sound on the TV stopped: %s");
        e("Звук телефона на «%s»", "Phone sound on “%s”");
        e("Android с отладкой", "Android with debugging");
        e("Не появился — нажмите «+» и введите адрес ТВ.", "Still missing? Tap “+” and enter the TV's address.");
        e("Название недоступно", "Title unavailable");
        e("Для паузы и перемотки нажмите «Связать» ниже.", "Tap Pair below for pause and seek.");
        e("Для паузы нажмите «Связать» ниже.", "Tap Pair below to pause.");
        e("Для перемотки нажмите «Связать» ниже.", "Tap Pair below to seek.");
        e("Свяжите телефон с ТВ — заработают пульт, текст и ссылки.", "Pair the phone with the TV for the remote, text and links.");
        e("Связь с ТВ добавит ссылки и текст на любом языке.", "Pairing adds links and text in any language.");
        e("В YouTube или браузере: «Поделиться» → «На телевизор».", "In YouTube or a browser: Share → “Cast to TV”.");
        e("Кнопки телефона: %s", "Phone keys: %s");
        e("Работают и кнопки телефона", "Phone keys work too");
        e("Если ТВ молчит — выключите.", "Turn off if the TV is silent.");
        e("Игры", "Games");
        e("Снимок чёрный: это видео защищено.", "Black screenshot: this video is protected.");
        e("Здесь видна задержка. Чёрное видео в YouTube или Netflix — защита от записи, меню при этом видно.",
          "Latency shows here. Black video in YouTube or Netflix is copy protection; menus still show.");
        e("Добавьте кнопку — «+»", "Add a button with +");
        e("Край — стрелки · центр — OK · удержание — «Назад»", "Edge — arrows · centre — OK · hold — Back");
        e("Кнопка напечатает его на ТВ.", "The button types it on the TV.");
        e("От 0 до 100.", "0 to 100.");
        e("Сначала добавьте приложение на плитки.", "Add the app to the tiles first.");
        e("На связи", "Connected");
        e("ТВ забыл этот телефон.", "The TV forgot this phone.");
        e("ТВ не отвечает. Он включён и в той же сети?", "The TV isn't answering. Is it on and on the same network?");
        e("Откройте Smart View в шторке телефона.", "Open Smart View in the phone's quick settings.");
        e("Порядок блоков, размер и свои кнопки.", "The order of blocks, their size and your own buttons.");
        e("Тема, язык и поведение пульта.", "Theme, language and how the remote behaves.");
        e("Не гасить экран", "Keep the screen on");
        e("Автообновление", "Auto-update");
        e("Чётче, но менее плавно.", "Sharper, less smooth.");
        e("Нажатия доходят сразу. На ТВ должна быть включена отладка.", "Presses arrive at once. Debugging must be on on the TV.");
        e("Чувствительность", "Sensitivity");
        e("Подключено: %s", "Connected: %s");
        e("Если ТВ перестал слушаться.", "If the TV stopped responding.");
        e("Цвета обоев — с Android 12.", "Wallpaper colours need Android 12.");
        e("Цвета обоев", "Wallpaper colours");
        e("ТВ просит код сопряжения.", "The TV asks for a pairing code.");
        e("Пока нет", "None yet");
        e("ТВ не выбран", "No TV selected");
        e("Адрес из настроек сети ТВ", "Address from the TV's network settings");
        e("В системе анимации выключены.", "Animations are off in the system.");
        e("Обновления", "Updates");
        e("Справка", "Help");
        e("Не отвечает", "Not answering");
        e("Нет Wi-Fi", "No Wi-Fi");
        e("Свяжите ТВ в приложении", "Pair the TV in the app");
        e("Не отправлено", "Not sent");
        e("У ТВ нет такой кнопки", "This TV has no such key");
        e("Выключен", "Off");
        e("Включён", "On");
        e("Выключаю…", "Turning off…");
        e("Включаю…", "Turning on…");
        e("Питание…", "Power…");
        e("Отправлено: %s", "Sent: %s");
        e("Кнопка", "Key");
        e("Перемотка назад", "Rewind");
        e("Перемотка вперёд", "Fast forward");
        e("Список приложений появится после связи с ТВ.", "The app list appears once the TV is connected.");
        e("Сообщать о нажатиях", "Say when a key was sent");
        e("Короткое сообщение, когда кнопка ушла на ТВ.", "A short message once a key has left for the TV.");
        e("Раз в сутки.", "Once a day.");
        e("Карточка плеера", "Player card");
        e("Значок приложения", "App icon");
        e("Слева с краю", "Far left");
        e("Слева от паузы", "Left of pause");
        e("Справа от паузы", "Right of pause");
        e("Справа с краю", "Far right");
        e("Как обложка", "As the cover");
        e("Оттенок", "Hue");
        e("Название ролика", "Video title");
        e("Плеер", "Player");
        e("Пусто", "Empty");
        e("Вид кнопки", "Button look");
        e("Значок на рабочем столе может переехать в конец: перетащите его обратно.",
                "The icon may move to the end of the home screen: drag it back.");
        e("Авторская", "Original");
        e("Системная", "System");
        e("Значок сменится, когда вы выйдете из приложения.", "The icon changes once you leave the app.");
        e("Ночь", "Night");
        e("Бумага", "Paper");
        e("Море", "Sea");
        e("Закат", "Sunset");
        e("Лес", "Forest");
        e("Включено", "On");
        e("Выключено", "Off");
        e("Перемотка", "Seek");
        e("Открепить пульт", "Unpin the remote");
        e("Скорость курсора", "Pointer speed");
        e("Сердце", "Heart");
        e("Молния", "Lightning");
        e("Луна", "Moon");
        e("Звезда", "Star");
        e("Введите текст, который напечатает кнопка.", "Enter the text the key will type.");
        e("Заменить на «%s»?", "Replace with “%s”?");
        e("Заменить", "Replace");
        e("Сбросить вид панели?", "Reset the panel layout?");
        e("Ваш порядок блоков, скрытые блоки и размер кнопок не сохранятся.", "Your block order, hidden blocks and button size will be lost.");
        // a home-screen widget's own setup (WidgetConfigActivity)
        e("Настроить виджет", "Set up the widget");
        e("Виджеты", "Widgets");
        e("Как в приложении", "As in the app");
        e("Выделенная кнопка", "Highlighted button");
        e("Кнопка питания", "Power button");
        e("Назад и Домой", "Back and Home");
        e("Любимые приложения", "Favourite apps");
        e("До четырёх. Ничего не выбрано — как в приложении.", "Up to four. None chosen: the same as in the app.");
        e("Показывать", "Show");
        e("Название ТВ", "TV name");
        e("Подключение", "Connection");
        e("Что открыто", "What is open");
        e("Оформление", "Appearance");
        e("Цвет", "Colour");
        e("Прозрачность фона", "Background transparency");
        e("Компактный вид", "Compact view");
        e("Без подписей, текст мельче.", "No labels, smaller text.");
        e("%s не отвечает",
                "%s doesn't answer");
        e("Тот, что выбран в приложении",
                "The one chosen in the app");
        e("Чёрный фон",
                "Pure black");
        e("Чтобы управлять ТВ не из дома, нужно бесплатное приложение на телефоне и домашнем компьютере.",
                "To control the TV away from home, you need a free app on the phone and on a home computer.");
        e("Телевизор только что включили? Подождите минуту и нажмите «Искать снова».",
                "Just turned the TV on? Wait a minute and tap “Search again”.");
        e("Этого ТВ больше нет в приложении", "This TV is no longer in the app");
        e("Тему и цвет виджета можно менять с Android 12.", "The widget's theme and colour can be changed from Android 12.");
        e("Виджетов на экране пока нет.", "No widgets on the home screen yet.");
        e("Чтобы добавить, подержите палец на пустом месте главного экрана и выберите «Виджеты» → FlingPort.", "To add one, touch and hold an empty spot on the home screen, then choose Widgets → FlingPort.");
    }
}
