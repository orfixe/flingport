<p align="right">
  <a href="README.md">English</a> &nbsp;·&nbsp; <b>Русский</b>
</p>

<p align="center">
  <img src="docs/screenshots/logo.png" width="96" alt="Логотип FlingPort">
</p>

<h1 align="center">FlingPort</h1>

<p align="center">
  <b>FlingPort превращает компьютер и телефон в пульт для телевизора.</b><br>
  Ставьте на паузу и меняйте громкость, не вставая за пультом, печатайте на обычной клавиатуре, отправляйте на ТВ видео из браузера или файл с диска.<br>
  Бесплатно, без регистрации и без сбора данных. С телевизором говорит напрямую, по домашней сети.<br>
  Windows, Linux, macOS, Android. Работает с Chromecast, Google TV, Android TV, Samsung, LG, Roku, Philips и Panasonic.<br>
  <sub>Порт приложения <a href="https://github.com/tatianathevisionary/fling">Fling</a>, сделанный с разрешения его авторов. До версии 0.8.8 назывался <i>Fling</i>.</sub>
</p>

<p align="center">
  <a href="https://github.com/orfixe/flingport/releases/latest"><img src="https://img.shields.io/github/v/release/orfixe/flingport?sort=semver&label=%D1%80%D0%B5%D0%BB%D0%B8%D0%B7" alt="Последний релиз"></a>
  <a href="#скачать"><img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white" alt="Windows 10 | 11"></a>
  <a href="#скачать"><img src="https://img.shields.io/badge/Linux-KDE%20Plasma-1D99F3?logo=kde&logoColor=white" alt="Linux KDE Plasma"></a>
  <a href="#скачать"><img src="https://img.shields.io/badge/macOS-14%2B-000000?logo=apple&logoColor=white" alt="macOS 14+"></a>
  <a href="#скачать"><img src="https://img.shields.io/badge/Android-8%2B-3DDC84?logo=android&logoColor=white" alt="Android 8+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/orfixe/flingport?color=lightgrey" alt="Лицензия: MIT"></a>
</p>

<p align="center">
  <img src="docs/screenshots/hero.gif" width="100%" alt="FlingPort в Windows и Linux, на Маке и на телефоне с Android, во всех темах">
</p>

<a id="быстрый-старт"></a>
## Начать за три шага

1. **Установите FlingPort** на компьютер или телефон в той же сети, что и телевизор: [выберите файл](#скачать).
   Если Windows спросит про сеть, отметьте **«Частные сети»** и нажмите **«Разрешить»**.
2. **Откройте FlingPort и выберите телевизор.** На компьютере это значок в трее или в строке меню. Если панель предлагает
   «Связать», нажмите и введите код с экрана телевизора. Это нужно один раз.
3. **Нажмите стрелку.** Выделение на экране телевизора сдвинулось — всё работает.

Чтобы отправить видео, откройте его в браузере и нажмите **Win+Shift+C** в Windows, **Meta+Shift+C** в KDE,
**⌃⌥⌘C** на Маке. В Windows и Linux для Chrome, Edge и других браузеров, кроме Firefox, нужно [расширение](#расширение-для-браузера). На телефоне: «Поделиться» → «На телевизор».

**Что-то не вышло?** [Подключение ТВ и частые неполадки](docs/usage.ru.md). Для LIVE и снимков экрана ТВ нужен ещё ADB: [как включить](docs/usage.ru.md#подключение-тв).

## Скачать

| Система | Нужно | Файл |
|---|---|---|
| <img src="docs/screenshots/os/windows.svg" width="14" alt=""> **Windows** | 10 (1809+) или 11, 64-разрядная. На ARM нужна Windows 11 | [`Flingport-Setup-<версия>.exe`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="docs/screenshots/os/linux.svg" width="14" alt=""> **Linux** | x86-64. Проверена среда KDE Plasma | [`Flingport-Setup-<версия>-linux.run`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="docs/screenshots/os/apple.svg" width="14" alt=""> **macOS** | 14 или новее, Intel и Apple Silicon | [`Flingport-<версия>-mac.zip`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="docs/screenshots/os/android.svg" width="14" alt=""> **Android** | 8.0 или новее | [`Flingport.apk`](https://github.com/orfixe/flingport/releases/latest/download/Flingport.apk) |

Все файлы — на странице [последнего релиза](https://github.com/orfixe/flingport/releases/latest). [Как проверить файл](SECURITY.md#is-my-copy-the-real-flingport) (на английском).

<p align="center">
  <a href="https://boosty.to/orfixe"><img src="https://img.shields.io/badge/%D0%9F%D0%BE%D0%B4%D0%B4%D0%B5%D1%80%D0%B6%D0%B0%D1%82%D1%8C%20%D0%BD%D0%B0-Boosty-F15F2C?style=for-the-badge&logo=boosty&logoColor=white" alt="Поддержать на Boosty"></a>
  <br><sub>FlingPort бесплатный. Если он вам пригодился — поддержите разработку на <a href="https://boosty.to/orfixe">Boosty</a>.</sub>
</p>

### Windows

Запустите файл. Windows может предупредить о неизвестной программе: у установщика нет платного сертификата. Нажмите
*Подробнее → Выполнить в любом случае*. Права администратора не нужны. [По шагам](docs/install-windows.ru.md) ·
[файл заблокировало «Интеллектуальное управление приложениями»](docs/install-windows.ru.md#smart-app-control)

### Linux

`bash Flingport-Setup-*-linux.run`, затем запустите **FlingPort** из меню приложений. [Подробнее о Linux](docs/install.ru.md#linux)

### macOS

Откройте «FlingPort Installer» из архива. В первый раз macOS его заблокирует: *Системные настройки → Конфиденциальность и
безопасность → Все равно открыть*, затем «Установить». [Подробнее о Маке](docs/install.ru.md#macos)

### Android

Откройте файл на телефоне и разрешите установку из этого источника. [Подробнее и что изменится в
2027 году](docs/install.ru.md#android)

<a id="что-умеет"></a>
## Что это

FlingPort живёт в трее, в строке меню или на телефоне. С телевизором он говорит по домашней сети.

- **Отправляет видео на телевизор:** вкладку браузера, ссылку, файлы, плейлисты. Через расширение
  видео продолжится с того же места.
- **Заменяет пульт:** питание, стрелки, громкость, приложения, ввод текста, голосовой поиск.
- **Показывает, что играет:** название, обложку и время. Нужен ADB или связь с YouTube на ТВ.
- **Показывает экран телевизора** на компьютере или телефоне, с мышью и клавиатурой (LIVE, нужен ADB).
- **Работает вне дома** через Tailscale. На телевизор ничего ставить не нужно, если дома включён компьютер с FlingPort.
- **Показывает, отвечает ли телевизор:** зелёная или красная точка на значке в трее или строке меню.

Компьютер или телефон должен быть в одной сети с телевизором. Как управлять ТВ не из дома —
в гайде по [Tailscale](docs/tailscale.ru.md).

[Всё, что он умеет, с картинками](docs/features.ru.md)

## Расширение для браузера

Необязательно: пульт, файлы и ссылки работают и без него. Отправляет открытую вкладку на телевизор, и видео продолжается с того же
места. Оно лежит внутри приложения: «Настройки → Трансляция → Установить расширение…». [Браузеры и шаги](docs/extension.ru.md)

> [!NOTE]
> LIVE, ADB-консоль, сцены, очереди и окно «Инструменты» новее остального и на некоторых телевизорах ещё
> могут сбоить. Что-то не работает — напишите в [Issues](https://github.com/orfixe/flingport/issues).

## Ещё

| | |
|---|---|
| <a id="вопросы-и-проблемы"></a><a id="подключение-тв"></a><a id="как-пользоваться"></a><a id="если-что-то-не-работает"></a>[Подключение ТВ, работа, команды, неполадки](docs/usage.ru.md) | Три шага, что можно отправить, команда `fling`, что делать при сбоях |
| <a id="совместимость"></a>[Возможности и совместимость](docs/features.ru.md) | Всё по системам и [на чём проверено](docs/features.ru.md#совместимость) |
| [Установка и удаление](docs/install.ru.md) | Все системы, [Windows по шагам](docs/install-windows.ru.md) |
| [Вне дома](docs/tailscale.ru.md) | Tailscale: настройка и что работает удалённо |
| [Samsung и Miracast](docs/smart-view.ru.md) | Экран на телевизор (и в отеле), пульт Samsung, разрешение |
| [Оптимизация ТВ](docs/tv-cleanup.ru.md) | Отключить рекламные и следящие приложения производителя |
| [Мини-приложения](widgets/README.ru.md) | Карточки рядом с пультом, [сделать своё](docs/widgets-guide.ru.md) |
| [Что нового](CHANGELOG.md) | Изменения по версиям (на английском) |

## Приватность

Нет учётных записей, рекламы, аналитики и нашего сервера. Кнопки и файлы идут прямо на телевизор. В интернет FlingPort ходит за
названиями и обложками YouTube, на страницу, которую вы отправляете, за своими обновлениями (в Windows они ставятся сами, на Android — если вы разрешили), за программами и
приложениями для ТВ, которые вы ставите, и для мини-приложений со своим сервисом. Расширение сообщает открытую вкладку только приложению FlingPort на этом же
компьютере и никогда из приватных окон. Ключи телевизоров остаются на вашем устройстве.

**[Что куда уходит, что хранится и как это удалить](PRIVACY.ru.md)**

<a id="как-это-работает"></a><a id="документация"></a>
## Для разработчиков

Приложение для Windows и Linux написано на Python и Qt, для Мака — на Swift, для Android — на чистой Java. Начните со страницы
[«Из исходников и как это устроено»](docs/from-source.ru.md) и [CONTRIBUTING.md](CONTRIBUTING.md). Дальше, на английском:
[архитектура](docs/architecture.md), [протоколы](docs/protocols.md), [разработка](docs/development.md),
[что где работает, по коду](docs/parity.md), [все документы](docs/README.md). Об уязвимости пишите закрыто, как сказано в
[SECURITY.md](SECURITY.md).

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

> [!NOTE]
> **Авторство.** Автор кода Fling для macOS — **[Damion Rashford](https://github.com/damionrashford)**,
> репозиторий ведёт **[Tatiana](https://github.com/tatianathevisionary)**. Им принадлежат идея, дизайн, тексты,
> каталог приложений и работа с протоколами. Исходный код Fling открыт под Boost Software License 1.0,
> а этот порт сделан с разрешения авторов. Версии для Windows, Linux, Android и браузера написаны
> заново на Python/Qt, Java и JavaScript. Версия для macOS — это сам Fling на Swift с изменениями
> порта. Подробнее — в [CREDITS.md](CREDITS.md).

## Лицензия

Код порта — [MIT](LICENSE), © 2026 orfixe и участники порта. Оригинальный Fling, его дизайн, тексты и
идея принадлежат Damion Rashford и Tatiana, см. [NOTICE](NOTICE) и [CREDITS.md](CREDITS.md). Сборка для
macOS сделана из исходников Fling под Boost Software License 1.0.

В сборку для Windows входят сторонние программы со своими лицензиями: PyQt6 (GPL-3.0, полный исходный
код — в этом репозитории), scrcpy (Apache-2.0) и другие. Список — в [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

Если распространяете порт, сохраните эти файлы и строку об авторстве в приложении.
