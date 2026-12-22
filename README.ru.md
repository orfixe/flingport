<p align="center">
  <a href="https://boosty.to/orfixe"><img src="https://img.shields.io/badge/%D0%9F%D0%BE%D0%B4%D0%B4%D0%B5%D1%80%D0%B6%D0%B0%D1%82%D1%8C%20%D0%BD%D0%B0-Boosty-F15F2C?style=for-the-badge&logo=boosty&logoColor=white" alt="Поддержать на Boosty"></a>
  <br><sub>FlingPort бесплатный. Если он вам пригодился — поддержите разработку на <a href="https://boosty.to/orfixe">Boosty</a>.</sub>
</p>

<p align="right">
  <a href="README.md">English</a> &nbsp;·&nbsp; <b>Русский</b>
</p>

<p align="center">
  <img src="docs/screenshots/logo.png" width="96" alt="Логотип FlingPort">
</p>

<h1 align="center">FlingPort</h1>

<p align="center">
  <b>Пульт для ТВ и трансляция видео с компьютера, телефона или из браузера.</b><br>
  Отправляйте видео из браузера на телевизор, меняйте громкость, печатайте на своей клавиатуре. Бесплатно, без аккаунтов и аналитики.<br>
  Windows, Linux, macOS, Android. Работает с Chromecast, Google TV, Android TV, Samsung, LG, Roku, Philips и Panasonic.<br>
  <sub>Порт приложения <a href="https://github.com/tatianathevisionary/fling">Fling</a>, сделанный с разрешения его авторов. До версии 0.8.8 назывался <i>Fling</i>.</sub>
</p>

<p align="center">
  <a href="https://github.com/orfixe/flingport/releases/latest"><img src="https://img.shields.io/github/v/release/orfixe/flingport?sort=semver&label=%D1%80%D0%B5%D0%BB%D0%B8%D0%B7" alt="Последний релиз"></a>
  <a href="#скачать"><img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white" alt="Windows 10 | 11"></a>
  <a href="#скачать"><img src="https://img.shields.io/badge/Linux-KDE%20Plasma-1D99F3?logo=kde&logoColor=white" alt="Linux KDE Plasma"></a>
  <a href="#скачать"><img src="https://img.shields.io/badge/macOS-14%2B-000000?logo=apple&logoColor=white" alt="macOS 14+"></a>
  <a href="#скачать"><img src="https://img.shields.io/badge/Android-8%2B-3DDC84?logo=android&logoColor=white" alt="Android 8+"></a>
  <a href="#расширение-для-браузера"><img src="https://img.shields.io/badge/%D1%80%D0%B0%D1%81%D1%88%D0%B8%D1%80%D0%B5%D0%BD%D0%B8%D0%B5-Chrome%20%7C%20Edge%20%7C%20Firefox%20%7C%20Safari-4285F4?logo=googlechrome&logoColor=white" alt="Расширение для браузера"></a>
  <a href="https://github.com/orfixe/flingport/actions/workflows/tests.yml"><img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Forfixe%2Fflingport%2Fbadges%2Ftests.json" alt="Тесты"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/orfixe/flingport?color=lightgrey" alt="Лицензия: MIT"></a>
  <img src="https://komarev.com/ghpvc/?username=orfixe-fling-port&label=%D0%BF%D1%80%D0%BE%D1%81%D0%BC%D0%BE%D1%82%D1%80%D1%8B&color=8a63d2&style=flat" alt="Просмотры">
</p>

<p align="center">
  <img src="docs/screenshots/hero.gif" width="100%" alt="FlingPort в Windows, macOS, Android и Linux (KDE Plasma), во всех темах">
</p>

<p align="center">
  <img src="docs/screenshots/windows.gif" width="100%" alt="Пульт — основное окно; рядом открывается второе окно с трансляцией и вашими виджетами, кнопка в верхнем ряду пульта открывает и скрывает его">
</p>

<p align="center">
  <img src="docs/screenshots/extension.gif" width="100%" alt="Расширение для браузера: «Установить» прямо в панели FlingPort, затем любая вкладка на ТВ">
</p>

<p align="center">
  <img src="docs/screenshots/controls.gif" width="100%" alt="Панель на ПК и телефон: стрелки, мышь, цифры, медиа, тачпад — под каждую задачу">
</p>

> [!WARNING]
> **FlingPort в разработке.** От версии к версии многое меняется. Меньше всего отлажены LIVE,
> ADB-консоль, сценарии, очереди и окно «Инструменты». Что-то не работает — напишите в
> [Issues](https://github.com/orfixe/flingport/issues).

> [!NOTE]
> **Авторство.** Автор кода Fling для macOS — **[Damion Rashford](https://github.com/damionrashford)**,
> репозиторий ведёт **[Tatiana](https://github.com/tatianathevisionary)**. Им принадлежат идея, дизайн, тексты,
> каталог приложений и работа с протоколами. Исходный код Fling открыт под Boost Software License 1.0,
> а этот порт сделан с разрешения авторов. Версии для Windows, Linux, Android и браузера написаны
> заново на Python/Qt, Java и JavaScript. Версия для macOS — это сам Fling на Swift с изменениями
> порта. Подробнее — в [CREDITS.md](CREDITS.md).

## Что умеет

- **Отправляет видео на телевизор:** вкладку браузера, ссылку, файлы, плейлисты. Через расширение
  видео продолжится с того же места.
- **Заменяет пульт:** питание, стрелки, громкость, приложения, ввод текста, голосовой поиск.
- **Показывает, что играет:** название, обложку и время. Нужен ADB или связь с YouTube на ТВ.
- **Показывает экран телевизора** на компьютере или телефоне, с мышью и клавиатурой (LIVE, нужен ADB).
- **Работает вне дома** через Tailscale. На телевизор ничего ставить не нужно, если дома включён компьютер с FlingPort.
- **Показывает, отвечает ли телевизор:** зелёная или красная точка на значке в трее или строке меню.

## Скачать

Все файлы лежат на странице **[последнего релиза](https://github.com/orfixe/flingport/releases/latest)**.
К релизу приложен подписанный список контрольных сумм `SHA256SUMS.txt`:
[как проверить файл](SECURITY.md#is-my-copy-the-real-flingport) (на английском).

| Платформа | Файл | Как |
|---|---|---|
| <img src="docs/screenshots/os/windows.svg" width="14" alt=""> **Windows 10 / 11** | `Flingport-Setup-<версия>.exe` | Запустите. Права администратора не нужны. [Гайд](docs/install-windows.ru.md) |
| <img src="docs/screenshots/os/linux.svg" width="14" alt=""> **Linux** (KDE Plasma) | `Flingport-Setup-<версия>-linux.run` | Выполните `bash Flingport-Setup-*-linux.run`. [Подробнее](#linux) |
| <img src="docs/screenshots/os/apple.svg" width="14" alt=""> **macOS 14+** | `Flingport-<версия>-mac.zip` | Откройте установщик и один раз разрешите его в настройках macOS. [Подробнее](#macos) |
| <img src="docs/screenshots/os/android.svg" width="14" alt=""> **Android 8+** | [`Flingport.apk`](https://github.com/orfixe/flingport/releases/latest/download/Flingport.apk) | Откройте на телефоне и разрешите установку из этого источника |
| 🧩 **Расширение для браузера** | `flingport-chrome-<версия>.zip`, `flingport-firefox-<версия>.zip` | Сначала поставьте приложение, затем [расширение](#расширение-для-браузера) |

Компьютер или телефон должен быть в одной сети с телевизором. Как управлять ТВ не из дома —
в гайде по [Tailscale](docs/tailscale.ru.md).

## Быстрый старт

1. **Установите FlingPort.** Если брандмауэр Windows спросит про доступ, разрешите **частные сети**,
   иначе FlingPort не найдёт телевизор.
2. **Откройте панель** значком в трее или приложение на телефоне. Через несколько секунд внизу
   появится телевизор с зелёной точкой.
3. **Свяжите пульт:** нажмите «Связать» и введите код из 6 символов с экрана телевизора. Это
   нужно сделать один раз.
4. **Отправьте видео:** откройте его в браузере и нажмите **Win+Shift+C** в Windows, **Meta+Shift+C**
   в KDE или **Alt+Shift+C** в браузере с расширением.

Для LIVE, снимков экрана и точных данных о том, что играет, нужен ещё ADB: «Подключение…» →
«Найти и подключить всё». По шагам — в разделе [Подключение ТВ](#подключение-тв).

## Скриншоты

<table>
  <tr>
    <td align="center" colspan="3"><img src="docs/screenshots/panel-ru.png" width="684" alt="Панель с пультом и второе окно"><br><sub>Пульт и второе окно рядом: трансляция, файлы, виджеты</sub></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="docs/screenshots/tv-chooser-ru.png" alt="Выбор ТВ, в том числе через Tailscale"><br><sub>Список устройств: телевизоры, приставки и плееры дома и через Tailscale</sub></td>
    <td align="center" colspan="2"><img width="342" src="docs/screenshots/catalog-ru.png" alt="Инструменты: каталог официальных приложений"><br><sub>Каталог: официальные приложения для ТВ с проверкой перед установкой</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><img src="docs/screenshots/settings-ru.png" width="560" alt="Настройки: темы с предпросмотром"><br><sub>Настройки: 11 тем с живым предпросмотром</sub></td>
    <td align="center"><img src="docs/screenshots/extension-popup-en.png" alt="Окошко расширения для браузера"><br><sub>Расширение для браузера</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><img src="docs/screenshots/settings-remote-ru.png" width="560" alt="Настройки: Пульт"><br><sub>Настройки → Пульт: телевизор за приставкой, ключи и разрешения</sub></td>
    <td align="center"><img src="docs/screenshots/android-en.png" alt="FlingPort для Android"><br><sub>Android</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><img src="docs/screenshots/settings-access-ru.png" width="560" alt="Настройки: Удалённый доступ с проверкой по шагам"><br><sub>Настройки → Удалённый доступ: три режима и проверка, которая отмечает шаги сама</sub></td>
    <td align="center"><img src="docs/screenshots/tray-menu-ru.png" width="260" alt="Меню значка в трее с быстрыми кнопками сверху"><br><sub>Меню значка в трее: питание, пауза и без звука сверху</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="3"><img src="docs/screenshots/mac-keyboard-ru.gif" width="306" alt="На Mac нажимается клавиша, поднимается к телевизору, и телевизор отвечает: стрелки двигают выбор, Enter открывает, пробел ставит на паузу, − и + меняют громкость, Backspace возвращает назад"><br><sub>macOS: телевизор с клавиатуры Mac, пока открыта панель («?» рядом со стрелками и WASD)</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="3"><img src="docs/screenshots/guide-ru.png" width="760" alt="Окно «Как пользоваться»: темы слева, снимок панели с номерами и пояснения"><br><sub>«Как пользоваться»: снимки настоящих окон с номерами</sub></td>
  </tr>
</table>

## Возможности

### Пульт
- Питание, стрелки, громкость, запуск приложений, голосовой поиск через микрофон.
- Режимы «Стрелки», «Мышь», «Цифры» и «Медиа». Колёсико мыши и свайп работают как стрелки.
- Ввод текста на любом языке, глядя на телевизор: когда ТВ открывает поле ввода, поле на компьютере открывается само, и каждая буква появляется на ТВ сразу, в той клавиатуре, которая на ТВ уже есть. Enter — это «Ввод» на ТВ. То, что набрано на самом ТВ, видно на компьютере и телефоне.
- Плитки приложений со значками с самого ТВ. Для каждого телевизора свой набор: плитки можно
  закреплять, переставлять и переименовывать.
- Сценарии и таймер сна.
- Вид панели: три шаблона, порядок блоков, число плиток в ряду и размер кнопок.
- Питание, пауза и «без звука» есть и в меню значка в трее.
- В Linux ноутбук может работать как Bluetooth-пульт, если пульт по сети не связан.
- «Настройки → Ключи»: список связанных телевизоров и перенос ключей на другой компьютер в файле под паролем.

### Трансляция
- Вкладка браузера, ссылка из буфера обмена, из «Поделиться» или из меню правой кнопки.
- При отправке через расширение видео продолжается с того же места. Метки времени в ссылках YouTube, Twitch и Vimeo учитываются.
- Работает с большинством сайтов, которые поддерживает [yt-dlp](https://github.com/yt-dlp/yt-dlp).
- Очереди, плейлисты m3u и pls, слайд-шоу из фото, субтитры рядом с видео.
- Фото, видео и музыка с телефона.
- Уведомление, когда на ТВ началось следующее видео.

### LIVE: экран телевизора
- Экран ТВ с управлением мышью и клавиатурой, через scrcpy. В Windows он открывается в панели, в Linux и
  macOS — в отдельном окне, на Android — в приложении.
- Снимки экрана ТВ и установка APK через ADB.
- «Инструменты» находят, ставят и обновляют adb и scrcpy.
- «Каталог» ставит на ТВ приложения из официальных источников: VLC, Kodi, Jellyfin, Moonlight, Tailscale и другие.

### Samsung и Miracast (Smart View)
- Пульт по сети, приложения и DLNA для телевизоров Samsung.
- Зеркалирование экрана по Miracast, в том числе по Wi‑Fi Direct без общей сети.
  Подробнее — в [docs/smart-view.ru.md](docs/smart-view.ru.md).

### LG, Roku, Philips, Panasonic, Vizio, Bravia, VIDAA
- LG webOS, телевизоры и приставки Roku, Philips без Android TV (JointSpace) и Panasonic Viera: кнопки,
  ввод текста, приложения, отправка файлов и питание.
- Vizio SmartCast (HTTPS :7345), Sony Bravia REST/IRCC (Pre-Shared Key; если уже отвечает Android TV Remote на :6466 — берётся он), Hisense VIDAA MQTT :36669 (только со **своими** клиентскими сертификатами; FlingPort их не поставляет).
- **Код есть; на живых комплектах этих марок ещё не проверялось.** Если у вас такой, напишите в
  [Issues](https://github.com/orfixe/flingport/issues), что работает, а что нет.

### Приставка Android TV в телевизоре
- Отдельные ползунки громкости для телевизора и для приставки. Многие телевизоры не дают приставке
  менять громкость по HDMI‑CEC, поэтому FlingPort обращается к телевизору по сети. Поддерживаются Samsung, LG,
  Philips, Panasonic, Roku и телевизоры с UPnP.
- «Оптимизация ТВ» отключает рекламные и следящие приложения производителя. Они не удаляются, «Вернуть
  всё» включает их обратно. Подробнее — в [docs/tv-cleanup.ru.md](docs/tv-cleanup.ru.md).

### Вне дома (Tailscale)
- **«Через этот компьютер»:** Tailscale нужен на домашнем компьютере и телефоне, на ТВ ничего ставить не надо.
- **«Напрямую к ТВ»:** Tailscale стоит на самом телевизоре.
- **«Только дома»:** удалённого доступа нет.

Режим выбирается в «Настройки → Удалённый доступ», там же видно, какие шаги осталось сделать. Можно
использовать и другой VPN: ZeroTier, NetBird, WireGuard. Подробнее — в [docs/tailscale.ru.md](docs/tailscale.ru.md).

### Окна и оформление
- На компьютере пульт в основной панели, а трансляция, файлы и виджеты — во втором окне рядом. Его
  можно скрыть кнопкой «Трансляция» вверху панели.
- Виджеты (на компьютере и на Маке): быстрые кнопки, климат, «Что это за фильм», избранное, погода, Wi-Fi для гостей (на Маке) и модули
  [MagicMirror²](widgets/README.ru.md).
- На Маке: пульты на рабочем столе и в Центре уведомлений — три виджета, от маленького до большого.
- На Android: пульты на главном экране — девять виджетов с несколькими крупными кнопками и точкой «отвечает ли ТВ».
- 11 тем на компьютере, Material You на Android.
- Русский и английский интерфейс. Интерфейс также переведён машинно на 22 языка; возможны неточности, недостающие строки остаются на английском. Арабский текст показывается, раскладка остаётся слева направо.
- Справка «Как пользоваться» со снимками окон: кнопка «?» в панели.

<details>
<summary><b>Полная таблица возможностей</b></summary>

| | Windows | Linux (KDE) | macOS | Android | Расширение |
|---|:---:|:---:|:---:|:---:|:---:|
| Панель в стиле оригинального Fling | ✓ | ✓ | ✓ строка меню | ✓ | ✓ окошко |
| Отправить текущую вкладку | ✓ **Win+Shift+C** | ✓ **Meta+Shift+C** | ✓ **⌃⌥⌘C** | — | ✓ **Alt+Shift+C** |
| Продолжить на ТВ с того же места | ✓ ¹ | ✓ ¹ | ✓ ¹ | — | ✓ |
| Ссылка из буфера / «Поделиться» / меню правой кнопки | ✓ | ✓ | ✓ из буфера | ✓ | ✓ |
| Пауза, ±30 с, громкость, стоп | ✓ | ✓ | ✓ | ✓ | ✓ |
| **Настоящее «что играет»** (название, обложка, время) через ADB | ✓ | ✓ | ✓ | ✓ | ✓ |
| Уведомление о смене видео / трека (отключается) | ✓ | ✓ | ✓ | — | — |
| YouTube «Связать с ТВ по коду» | ✓ | ✓ | — | ✓ | — |
| Пульт: питание, приложения, стрелки, громкость, ввод текста | ✓ | ✓ | ✓ | ✓ | — ⁸ |
| Голосовой поиск через микрофон | ✓ | ✓ | ✓ | голосовой ввод: телефон распознаёт речь и печатает текст на ТВ | — |
| Ноутбук как **Bluetooth-пульт** | — ² | ✓ | — | — | — |
| Окно «Подключение ТВ» в один клик | ✓ | ✓ | ✓ *при первом запуске* | ✓ «Первые шаги» | — |
| Стрелки колёсиком мыши или свайпом | ✓ | ✓ | ✓ | ✓ | — ⁸ |
| Громкость кнопками телефона, плитка в быстрых настройках | — | — | — | ✓ | — |
| Режимы пульта (мышь, цифры, медиаклавиши), избранные приложения, сценарии | ✓ | ✓ | ✓ | тачпад, мышь, свои кнопки, плитки приложений | избранные приложения |
| Таймер сна для ТВ | ✓ | ✓ | ✓ | ✓ | — |
| Очередь, плейлисты (m3u / pls), слайд-шоу из фото, субтитры, продолжение просмотра | ✓ | ✓ | ✓ | очередь ³ | — |
| Фото, видео и музыка с телефона («Поделиться» → «На телевизор») | — | — | — | ✓ | — |
| Уведомление с кнопками управления, в том числе на экране блокировки | — | — | — | ✓ | — |
| Настройки с темами и предпросмотром | ✓ 11 тем | ✓ 11 тем | ✓ как в системе | ✓ и Material You | ✓ параметры |
| **LIVE** — экран ТВ с мышью и клавиатурой (scrcpy) | ✓ в панели | ✓ окно scrcpy | ✓ окно scrcpy | ✓ ⁴ | — |
| Удалённый доступ через **Tailscale** (пульт, ADB, LIVE вне дома) | ✓ | ✓ | ✓ | ✓ | — |
| **Этот компьютер — шлюз** к ТВ через Tailscale (на ТВ Tailscale не нужен) | ✓ | ✓ | ✓ | пользуется | — |
| **Быстрые кнопки** в меню значка в трее (питание, пауза, без звука) | ✓ | ✓ | ✓ | — | — |
| **Своя раскладка панели**: варианты, порядок блоков, плиток в ряду, размер кнопок | ✓ | ✓ | ✓ | ✓ | — |
| **LG webOS, Roku, Philips, Panasonic, Vizio, Bravia, VIDAA** через их сетевые пульты ⁶ | ✓ | ✓ | ✓ | ✓ | — |
| **Smart View**: телевизоры Samsung (пульт, приложения, DLNA) и зеркалирование по Miracast, в том числе по Wi‑Fi Direct | ✓ ⁵ | ✓ зеркалирование через GNOME Network Displays ⁵ | ✓ Samsung; зеркалирование — системный AirPlay | ✓ Samsung; зеркалирование через системную «Трансляцию» ⁵ | — |
| Приставка Android TV в телевизоре: громкость ТВ и приставки | ✓ | ✓ | ✓ | ✓ | — |
| **«Оптимизация ТВ»**: отключить рекламные и следящие приложения производителя | ✓ | ✓ | ✓ | ✓ | — |
| Первый запуск: приветствие, выбор ТВ, связывание при необходимости, знакомство с панелью в 3 шага (можно пропустить) | ✓ | ✓ | ✓ | ✓ язык + подсказки | — |
| Окно **«Инструменты»**: найти, установить и обновить adb / scrcpy | ✓ | ✓ | ✓ через Homebrew | — | — |
| **Каталог**: официальные приложения для ТВ с проверкой перед установкой | ✓ | ✓ | ✓ | — | — |
| Подписанные релизы, защита от посторонних процессов | ✓ | — | ✓ | — | — |
| Английский / русский интерфейс | ✓ | ✓ | ✓ | ✓ | ✓ |
| Машинный перевод интерфейса (22 языка; недостающие строки на английском) | ✓ | ✓ | ✓ | ✓ | — |
| Снимок экрана ТВ через ADB (сохраняется в «Изображения/Fling») | ✓ | ✓ | ✓ | ✓ | — |
| Установка APK на ТВ через ADB (выбрать файл или правый клик по нему в Проводнике) | ✓ | ✓ | ✓ выбрать файл, перетащить или «Открыть в программе» в Finder | ✓ выбрать файлы на телефоне | — |
| Приложения ТВ: список, остановить, отключить, удалить, сохранить APK | — | — | — | ✓ | — |
| Геймпад на экране телефона для игр на ТВ (через ADB) | — | — | — | ✓ | — |
| ИК-пульт на телефонах с ИК-передатчиком ⁷ | — | — | — | ✓ | — |
| Виджеты рядом с пультом: быстрые кнопки, климат, избранное, модули MagicMirror²; виджет можно перетащить в панель | ✓ | ✓ | ✓ | — | — |
| **Wi-Fi для гостей**: QR-код сохранённой сети | — | — | ✓ | — | — |
| **Пульты на главном экране**: девять виджетов на Android, три на рабочем столе Мака; точка — отвечает ли ТВ | — | — | ✓ | ✓ | — |
| Полоса Touch Bar | — | — | ✓ | — | — |

<sub>¹ когда вкладку отправляет расширение. ² Windows не позволяет программам быть Bluetooth-клавиатурой / пультом.
³ несколько отправленных файлов играют друг за другом. ⁴ с версии 0.4.1, пока проверено на немногих устройствах.
⁵ с версии 0.5.0, подробнее — [docs/smart-view.ru.md](docs/smart-view.ru.md). Зеркалирование по Wi‑Fi Direct проверено
на гостиничном ТВ Samsung; сетевой пульт Samsung и DLNA — на имитаторе протокола, на настоящем ТВ ещё нет.
⁶ с версии 0.7.9 (Vizio / Bravia / VIDAA — код есть, на живых комплектах ещё не проверялось). ⁷ на телефоне с ИК-передатчиком ещё не проверялось.
⁸ с версии 0.13.2 пульт есть только в панели FlingPort, поэтому расширение не забирает клавиатуру и колёсико.</sub>

</details>

## Совместимость

| | Поддерживается | Проверено на |
|---|---|---|
| **Windows** | 10 (1809+) и 11, 64-бит; ноутбуки на ARM — через эмуляцию x64 | Windows 11 с Edge и Chrome |
| **Linux** | KDE Plasma (другие среды с системным треем должны работать; глобальное сочетание и размытие — только в KDE) | Kubuntu 26.04, CachyOS (Plasma 6, Wayland) |
| **macOS** | 14 и новее | MacBook с приставкой Mi Box; с Samsung, LG и Roku — ещё нет |
| **Android** | 8.0+ | Android 17 |
| **Браузеры** | Chrome, Edge, Brave, Opera, Vivaldi, Яндекс; Firefox 128+; Safari 17+ | Edge, Chrome (Firefox и Safari — ещё нет) |
| **Телевизоры** | Chromecast, Google TV, Android TV; Samsung (Smart View); LG webOS, Roku, Philips, Panasonic Viera, Vizio, Bravia, VIDAA; экраны Miracast | приставка Google TV в телевизоре Samsung |

## Установка

### Windows

Скачайте **`Flingport-Setup-<версия>.exe`** и запустите. FlingPort ставится только для вашего пользователя,
права администратора не нужны. Python, Qt, catt, yt-dlp и scrcpy уже внутри. Удалить его можно в «Параметры →
Приложения».

SmartScreen может предупредить о неизвестной программе: у установщика нет платного сертификата
Windows. Нажмите *Подробнее → Выполнить в любом случае*. Перед этим можно
[проверить файл](SECURITY.md#is-my-copy-the-real-flingport). Установленные файлы FlingPort сверяет с
подписанным списком программа `fling-guard`.

**Из исходников:** запустите **`windows\install.cmd`**. Он поставит [uv](https://docs.astral.sh/uv/),
отдельный Python 3.12, PyQt6, catt и ADB в `%LOCALAPPDATA%\Fling`; `windows\uninstall.cmd`
удаляет всё. Пошагово — в [гайде для Windows](docs/install-windows.ru.md).

### Linux

1. Скачайте **`Flingport-Setup-<версия>-linux.run`**. При желании [проверьте файл](SECURITY.md#is-my-copy-the-real-flingport).
2. Выполните в терминале `bash Flingport-Setup-*-linux.run`. Или разрешите запуск в свойствах файла
   (*Права → Исполняемый*) и откройте его двойным щелчком.
3. Запустите **FlingPort** из меню приложений. Значок появится в системном трее.

FlingPort ставится в `~/.local` только для вашего пользователя, root не нужен. Сочетание **Meta+Shift+C**
заработает после повторного входа в систему. Недостающие программы установщик берёт из официальных
источников: PyQt6 и lz4 с PyPI, adb от Google, scrcpy с GitHub, [uv](https://docs.astral.sh/uv/) и catt из их проектов.

На Debian/Ubuntu, Arch, Fedora и openSUSE он сначала предложит поставить недостающие системные пакеты и
спросит пароль. Можно отказаться или запустить его с `--no-system`: эти пакеты нужны только для
уведомлений KDE и Bluetooth-пульта.

- Обновить: запустите более новый `.run`.
- Удалить: `bash Flingport-Setup-*-linux.run --uninstall`.
- Только распаковать: `--extract ПАПКА`.
- Поставить из исходников: `git clone https://github.com/orfixe/flingport.git && flingport/linux/install.sh`.
- Собрать свой `.run`: `linux/make-run.sh`, файл появится в `dist/`.
- Без рабочего стола (сервер, NAS, Raspberry Pi): пульт в терминале для Chromecast / Google TV есть как
  образ контейнера, `docker run -it --rm --network host ghcr.io/orfixe/flingport`. Одна команда вместо
  пульта: добавьте `cast <ссылка>`, `pause`, `volume 30`. `-e FLING_DEVICE="Гостиная"` выбирает ТВ по имени.

### macOS

1. Скачайте `Flingport-<версия>-mac.zip` и откройте «FlingPort Installer».
2. macOS его заблокирует, потому что у приложения нет Apple Developer ID. Нажмите «Готово», затем откройте
   *Системные настройки → Конфиденциальность и безопасность* и внизу нажмите «Все равно открыть».
3. Нажмите «Установить». Значок FlingPort появится в строке меню.

Установщик ставит приложение, которое лежит в этом же архиве, и только если файлы совпадают с подписанным
`SHA256SUMS.txt`. С Homebrew: `brew install --cask orfixe/tap/flingport`. Он же обновляет и удаляет FlingPort. Установка из Терминала описана в
[macos/README.md](macos/README.md#install-on-a-mac-with-terminal) (на английском).

### Android

Скачайте [`Flingport.apk`](https://github.com/orfixe/flingport/releases/latest/download/Flingport.apk) на телефон,
откройте его и разрешите установку из этого источника. Google Play Services не нужны.

Сборка из исходников:

```sh
cd android
./build.sh        # нужны ANDROID_HOME (платформа android-37, build-tools) и JDK 17
adb install -r Flingport.apk
```

### Расширение для браузера

Работает в Chrome, Edge, Яндекс Браузере, Brave, Opera, Vivaldi и Firefox; сборка для Safari ещё не
проверялась. Нужно установленное приложение FlingPort.

- Кнопка «Отправить эту вкладку», а если видео уже идёт — «Возобновить на ТВ» с того же места.
- Что играет, пауза, перемотка, громкость и пульт.
- Отправка ссылки, видео или страницы из меню правой кнопки.
- **Alt+Shift+C** и сочетания, которые можно назначить самому.

С расширением FlingPort знает, какая вкладка открыта, поэтому «Отправить эту вкладку» в панели и общее
сочетание клавиш работают с любым из этих браузеров. Расширение обменивается данными только с FlingPort на
этом же компьютере (`http://127.0.0.1:47613`), веб-страницам доступ закрыт.

| Браузер | Установка |
|---|---|
| Chrome, Edge, Яндекс, Brave, Opera, Vivaldi | страница расширений → «Режим разработчика» → **«Загрузить распакованное»** → папка `extension\chrome` установленного приложения или распакованный `flingport-chrome-….zip` из Releases |
| Firefox | `about:debugging` → **«Загрузить временное дополнение»** → `flingport-firefox-….zip` (постоянная установка — в Developer Edition, пока расширения нет на AMO) |
| Safari (Mac) | `extension/safari/build-safari.sh` на Mac с Xcode; нужен FlingPort (сборка для macOS или `desktop/fling_app.py`) на этом же Mac (пока не проверялось) |

Подробно — в [гайде, часть 2](docs/install-windows.ru.md#часть-2-расширение-для-браузера).

## Подключение ТВ

Откройте **«Подключение…»** в панели или в меню значка и нажмите **«Найти и подключить всё»**.
Рядом с каждым шагом виден его статус: ✓ готово, ⏳ идёт, ! нужно что-то сделать на ТВ, ✗ ошибка.

1. **Поиск ТВ в сети** — обнаружение по mDNS/Cast; если устройств несколько, выберите нужное.
2. **Пульт (по сети)** — на ТВ появится код из 6 символов; введите его или нажимайте кнопки
   0–9 / A–F на экране (русская раскладка переводится сама).
3. **ADB** — ТВ спросит *«Разрешить отладку?»*: выберите **«Всегда разрешать»**. Если ADB выключен:
   *Настройки → Система → Об устройстве → 7 раз нажмите «Сборка ОС Android TV»*, затем
   *Настройки → Система → Для разработчиков → Отладка по USB + Беспроводная отладка*.
   Если ТВ показывает порт и код сопряжения, введите их в окне (`adb pair`).
4. **YouTube на ТВ** *(по желанию)* — *YouTube → Настройки → Связать с ТВ по коду*, введите 12 цифр.
5. **Bluetooth-пульт** *(запасной, Linux)* — на ТВ: *Настройки → Пульты и аксессуары → Добавить аксессуар →
   «FlingPort Remote»*. KDE попросит подтвердить сопряжение.

## Как пользоваться

- **Панель** открывается щелчком по значку в трее. Пробел — пауза, ←/→ — перемотка на 30 с, Ctrl+. —
  стоп, Esc — закрыть.
- **Вкладка браузера:** с [расширением](#расширение-для-браузера) FlingPort берёт открытую вкладку. Без
  расширения это работает только в Firefox: FlingPort читает вкладку из файла сессии. Чтобы она обновлялась
  быстрее, поставьте `browser.sessionstore.interval` = `2000` в `about:config`. Подсказку про
  расширение можно скрыть, а вернуть — в «Настройки → Основные → Отправка вкладок браузера».
- **Файлы и папки** перетащите на панель или выберите через «Отправить файлы…». Субтитры,
  которые лежат рядом с видео, подхватываются сами.
- **Сценарии, таймер сна, «Включить ТВ» и «Выключить ТВ»** — в меню **…**.
- **Android:** в YouTube, браузере или галерее нажмите «Поделиться» и выберите FlingPort. Кнопки
  громкости телефона управляют ТВ, пока приложение открыто. В быстрые настройки можно добавить плитку
  «Пауза на ТВ».

Что можно отправить:

- YouTube: видео откроется в приложении YouTube на ТВ;
- ссылки на файлы: mp4, mkv, mov, webm, mp3, opus, m3u8, mpd и другие;
- фото, видео, музыку и плейлисты с компьютера; heic, webp и tiff конвертируются;
- страницы большинства сайтов, которые поддерживает yt-dlp.

Netflix и другие сервисы с защитой DRM отправить нельзя. Их можно запустить на ТВ и управлять ими с пульта.

<details>
<summary><b>Команды</b> (одинаковы в Linux и Windows, в PowerShell / cmd)</summary>

```text
fling             открыть панель (и запустить FlingPort, если нужно)
fling tray        запустить только значок в трее
fling setup       окно «Подключение ТВ»
fling settings    настройки (темы, пульт, трансляция)
fling about       настройки → «О программе»
fling tools       найти, установить или обновить adb и scrcpy
fling catalog     открыть каталог приложений для ТВ
fling help        встроенная инструкция
fling screenshot  снимок экрана ТВ (нужен ADB)
fling install-apk app.apk   установить APK на ТВ (нужен ADB; без файла — выбрать)
fling cast-tab    отправить текущую вкладку браузера
fling clip        отправить ссылку из буфера обмена
fling send файл…  на ТВ: APK устанавливаются, медиа играют, остальное — в папку Download
fling play [файл|папка|плейлист|ссылка…]   играть на ТВ по очереди (без аргументов — выбрать файлы)
fling slideshow [папка] [секунды]          слайд-шоу из фото (по умолчанию 7 с на фото)
fling next / fling prev                    следующий / предыдущий элемент очереди
fling scene "Название"                     запустить сценарий (например, из Планировщика заданий / cron)
fling sleep-timer N                        выключить ТВ через N минут
fling tv-on / fling tv-off                 включить / выключить ТВ
fling quit        выйти
fling tui         пульт в терминале (Linux)
```

</details>

## Как это работает

FlingPort связывается с телевизором по нескольким протоколам и использует те, которые доступны:

| Канал | Для чего | Библиотека / реализация |
|---|---|---|
| **Google Cast v2** (TLS :8009) | трансляция, пауза/перемотка/громкость | [catt](https://github.com/skorokithakis/catt) в Windows/Linux; свой клиент на Java в Android |
| **Android TV Remote v2** (TLS :6466/:6467) | питание, кнопки, ссылки на приложения, ввод текста, голос | [androidtvremote2](https://github.com/tronikos/androidtvremote2) в Windows/Linux; свой клиент на Java в Android |
| **ADB по сети** (:5555) | что *на самом деле* играет (`dumpsys media_session`) | `adb` из platform-tools в Windows/Linux; свой ADB-клиент на Java в Android |
| **YouTube Lounge API** | точное видео и позиция в приложении YouTube на ТВ | [pyytlounge](https://github.com/FabioGNR/pyytlounge) |
| **Bluetooth LE HID** | кнопки, когда сетевой пульт не связан (Linux) | BlueZ D-Bus (`linux/bt_remote.py`) |
| **Локальный мост** (HTTP, 127.0.0.1:47613) | расширение браузера ↔ приложение | `desktop/fling_bridge.py`, `extension/` |

Одного Cast не хватает: когда на Google TV открыт YouTube, Cast часто отдаёт старые данные и не
реагирует на паузу. В таком случае FlingPort управляет через протокол пульта, а название, обложку и
время берёт из ADB или YouTube Lounge.

## Если что-то не работает

| Что видите | Что сделать |
|---|---|
| Пауза на YouTube не срабатывает | Свяжите пульт («Подключение ТВ» → шаг 2): родной YouTube игнорирует паузу по Cast. |
| Старая обложка / не то название | Это замёрзшая Cast-сессия ТВ; подключите ADB (шаг 3) — будет настоящее. |
| «Not a video page» | Обычные страницы отправить нельзя; откройте саму страницу с видео. |
| Не получается ввести код ТВ | Нажимайте кнопки на экране под полем. |
| Снимок экрана ТВ чёрный | DRM: видео защищено; FlingPort показывает данные о медиа вместо картинки. |
| Bluetooth-пульт не виден (Linux) | Нажмите «Подключить как Bluetooth-пульт» ещё раз (окно открыто 3 мин); проверьте, что `bluetoothctl show` показывает *Human Interface Device*. |
| Панель крошечная / размытая (Linux) | FlingPort берёт масштаб XWayland из `~/.config/kwinrc`; задайте `QT_SCALE_FACTOR`, чтобы переопределить. |
| Windows: ТВ не найден, расширение не видит приложение, микрофон, сочетания, чёрные углы | См. [гайд для Windows](docs/install-windows.ru.md#если-что-то-не-работает). |

Журналы: `~/.cache/fling/app.log`, `~/.cache/fling/bt.log` (Linux), `%LOCALAPPDATA%\Fling\logs\app.log` (Windows).

## Приватность

Аккаунт не нужен, аналитики нет. С телевизором FlingPort связывается напрямую по вашей сети, а в интернет
обращается в таких случаях:

- **YouTube:** названия и обложки видео, поиск, а также YouTube Lounge, если вы связали YouTube на ТВ.
- **Отправка ссылок:** чтобы найти видео на странице, yt-dlp открывает её сайт.
- **Обновления:** в Windows, Linux и на Android приложение примерно раз в сутки проверяет новую версию на GitHub. В Windows оно по
  умолчанию и само ставит обновление. На компьютере и то и другое отключается в «Настройки → О программе».
- **«Инструменты» и «Каталог»:** скачивают adb, scrcpy и приложения для ТВ, когда вы их ставите.
- **Виджеты:** погода и некоторые другие обращаются к своим сервисам. Список — в
  [widgets/README.ru.md](widgets/README.ru.md).

Расширение передаёт адрес вкладки только приложению FlingPort на этом же компьютере. Из приватных окон
оно адреса не передаёт.

Ключи телевизоров хранятся на вашем устройстве: `~/.local/share/fling/keys/` в Linux,
`%LOCALAPPDATA%\Fling\keys\` в Windows, личное хранилище приложения на Android.

## Документация

| Документ | О чём |
|---|---|
| [Гайд для Windows](docs/install-windows.ru.md) · [EN](docs/install-windows.md) | Пошагово: приложение, расширение, первый запуск, проблемы |
| [Удалённый доступ через Tailscale](docs/tailscale.ru.md) · [EN](docs/tailscale.md) | Управление ТВ вне дома: настройка, правила доступа (ACL), что работает удалённо |
| [Smart View — Samsung и Miracast](docs/smart-view.ru.md) · [EN](docs/smart-view.md) | Зеркалирование экрана (и в отеле по Wi‑Fi Direct), пульт Samsung, DLNA, разрешение |
| [Architecture](docs/architecture.md) (англ.) | Компоненты, потоки, мост для браузера, источники «что играет», файлы |
| [Protocols](docs/protocols.md) (англ.) | Cast v2, Android TV Remote v2, ADB, YouTube Lounge, Bluetooth LE HID, API моста |
| [Development](docs/development.md) (англ.) | Сборка, проверки, тесты на настоящем ТВ, переводы, релизы |
| [Security](SECURITY.md) (англ.) | Проверка загрузок, что защищает после установки |
| [Changelog](CHANGELOG.md) (англ.) | Изменения по версиям |

<details>
<summary><b>Структура проекта</b></summary>

```text
desktop/             общий код Windows и Linux (PyQt6)
  fling_app.py       трей + панель + окно «Подключение ТВ» + окно инструкции
  fling_platform.py  всё, что зависит от ОС: пути, процессы, автозапуск, горячая клавиша, микрофон
  fling_bridge.py    локальный HTTP-мост для расширений браузера (только 127.0.0.1)
  fling_help.py      тексты встроенной инструкции (EN + RU, варианты для Windows)
  sf_icons.py        линейные значки в стиле SF Symbols
  fling_remote.py    режимы пульта (мышь, цифры, медиа), избранные приложения, сценарии, таймер сна
  fling_media.py     что и как можно отправить: форматы, очереди, плейлисты, слайд-шоу, субтитры
  fling_settings.py  окно настроек (Оформление, Основные, Пульт, Трансляция, О программе)
  fling_themes.py    готовые темы и режим «Как в системе»
  fling_devices.py   окно выбора ТВ (поиск, карточки, добавление по IP)
  fling_tailscale.py удалённый доступ через Tailscale: ТВ в tailnet, поддержание связи, страница настроек
  fling_tools.py     окно «Инструменты»: найти / установить / обновить adb и scrcpy
  fling_samsung.py   Smart View: пульт Samsung, зеркалирование Miracast / Wi-Fi Direct, DLNA, разрешение ТВ
  fling_tvaudio.py   телевизор Samsung за приставкой Android TV: его собственная громкость
  fling_fastkeys.py  кнопки пульта по ADB: один открытый сеанс scrcpy (только управление) на ТВ
  fling_live.py      экран ТВ (LIVE): кодек, который ТВ сжимает аппаратно, флаги scrcpy
  fling_welcome.py   первый запуск: приветствие с языком, затем тур в 3 шага
guard/               fling-guard и fling-sign (Rust): подписанный список файлов, разрешённые процессы, сторож нагрузки
security/            открытый ключ релизов (fling-release.pub)
windows/
  install.ps1        установка из исходников / обновление / удаление (install.cmd, uninstall.cmd)
  build.ps1          отдельный Fling.exe + zip релиза (PyInstaller)
  setup-shortcuts.ps1  ярлык в «Пуске» + команда `fling` для отдельной сборки
linux/
  bt_remote.py       служба Bluetooth LE HID-пульта (BlueZ D-Bus)
  fling              запуск (один экземпляр, команды)
  fling-tui          пульт в терминале (bash + catt)
  install.sh         установка / удаление
macos/               оригинальное приложение на Swift с изменениями этого порта, install.sh
extension/
  src/               фоновая часть, окошко, настройки, переводы — один исходник для всех браузеров
  build.py           → dist/chrome, dist/firefox, dist/safari + zip-архивы
  safari/            скрипт-обёртка Xcode для Safari
android/
  src/app/fling/     MainActivity, Ui, L (переводы), SettingsActivity; Atv (пульт), Cast (Cast v2), Adb (ADB-клиент),
                     Discovery (mDNS); Samsung, WebOs, Roku, PhilipsTv, Viera, VizioTv, BraviaTv, Vidaa (сетевые пульты других ТВ);
                     LiveActivity + Scrcpy (LIVE), FastKeys, GamepadActivity, IrRemote, TvAudio (ТВ за приставкой),
                     AppsActivity, InstallActivity, CleanupActivity (приложения ТВ), MediaServer (файлы телефона)
  flavors/           github: самообновление (Updater); play: без самообновления
  tvagent/, tvtool/               то, что FlingPort ставит или запускает на ТВ: Fling Agent, помощник
  res/, AndroidManifest.xml, build.gradle.kts, build.sh
docs/                гайды, архитектура, протоколы, скриншоты
```

</details>

## Благодарности

- **[Fling](https://github.com/tatianathevisionary/fling)** — оригинальное приложение для macOS. Код:
  **[Damion Rashford](https://github.com/damionrashford)**, публикация:
  **[Tatiana](https://github.com/tatianathevisionary)**. Без их работы этого порта бы не было.

- [catt](https://github.com/skorokithakis/catt) (BSD-2-Clause),
  [androidtvremote2](https://github.com/tronikos/androidtvremote2) (Apache-2.0),
  [pyytlounge](https://github.com/FabioGNR/pyytlounge) (MIT),
  [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) (GPL-3.0),
  [python-sounddevice](https://github.com/spatialaudio/python-sounddevice) (MIT),
  [PyInstaller](https://pyinstaller.org/), BlueZ, Android platform-tools.

Подробнее — в [CREDITS.md](CREDITS.md).

## Лицензия

Код порта — [MIT](LICENSE), © 2026 orfixe и участники порта. Оригинальный Fling, его дизайн, тексты и
идея принадлежат Damion Rashford и Tatiana, см. [NOTICE](NOTICE) и [CREDITS.md](CREDITS.md). Сборка для
macOS сделана из исходников Fling под Boost Software License 1.0.

В сборку для Windows входят сторонние программы со своими лицензиями: PyQt6 (GPL-3.0, полный исходный
код — в этом репозитории), scrcpy (Apache-2.0) и другие. Список — в [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

Если распространяете порт, сохраните эти файлы и строку об авторстве в приложении.
