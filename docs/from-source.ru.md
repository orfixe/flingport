<p align="right"><a href="from-source.md">English</a> &nbsp;·&nbsp; <b>Русский</b></p>

# Из исходников и как это устроено

← [Назад к README](../README.ru.md)

Для тех, кто собирает FlingPort сам или хочет знать, что внутри.

## Запуск из исходников

Как собрать проект и запустить тесты на каждой системе — в [CONTRIBUTING.md](../CONTRIBUTING.md) (на английском).
Как проверяется релиз — в [SECURITY.md](../SECURITY.md). Об уязвимости пишите закрыто, как сказано на той странице.

**Windows, из исходников:** запустите **`windows\install.cmd`**. Он поставит [uv](https://docs.astral.sh/uv/),
отдельный Python 3.12, PyQt6, catt и ADB в `%LOCALAPPDATA%\Fling`; `windows\uninstall.cmd`
удаляет всё.

**Linux, из исходников:** `git clone https://github.com/orfixe/flingport.git && flingport/linux/install.sh`.
Собрать свой `.run`: `linux/make-run.sh`, файл появится в `dist/`.

**Android, из исходников:**

```sh
cd android
./build.sh        # нужны ANDROID_HOME (платформа android-37, build-tools) и JDK 17
adb install -r Fling.apk
```

## Как это работает

FlingPort связывается с телевизором по нескольким протоколам и использует те, которые доступны:

| Канал | Для чего | Библиотека / реализация |
|---|---|---|
| **Google Cast v2** (TLS :8009) | трансляция, пауза/перемотка/громкость | [catt](https://github.com/skorokithakis/catt) в Windows, Linux и macOS; свой клиент на Java в Android |
| **Android TV Remote v2** (TLS :6466/:6467) | питание, кнопки, ссылки на приложения, ввод текста, голос | [androidtvremote2](https://github.com/tronikos/androidtvremote2) в Windows/Linux; свои клиенты в macOS (Swift) и Android (Java) |
| **ADB по сети** (:5555) | что *на самом деле* играет (`dumpsys media_session`) | `adb` из platform-tools в Windows, Linux и macOS; свой ADB-клиент на Java в Android |
| **YouTube Lounge API** | точное видео и позиция в приложении YouTube на ТВ | [pyytlounge](https://github.com/FabioGNR/pyytlounge) в Windows/Linux; свой клиент на Java в Android |
| **Bluetooth LE HID** | кнопки, когда сетевой пульт не связан (Linux) | BlueZ D-Bus (`linux/bt_remote.py`) |
| **Локальный мост** (HTTP, 127.0.0.1:47613) | расширение браузера ↔ приложение | `desktop/fling_bridge.py`, `extension/` |

Одного Cast не хватает: когда на Google TV открыт YouTube, Cast часто отдаёт старые данные и не
реагирует на паузу. В таком случае FlingPort управляет через протокол пульта, а название, обложку и
время берёт из ADB или YouTube Lounge.

<details>
<summary><b>Структура проекта</b></summary>

```text
desktop/             общий код Windows и Linux (PyQt6)
  fling_app.py       трей + панель + окно «Подключение ТВ» + окно инструкции
  fling_platform.py  всё, что зависит от ОС: пути, процессы, автозапуск, горячая клавиша, микрофон
  fling_bridge.py    локальный HTTP-мост для расширений браузера (только 127.0.0.1)
  fling_help.py      тексты встроенной инструкции (EN + RU, варианты для Windows)
  sf_icons.py        линейные значки в стиле SF Symbols
  fling_remote.py    режимы пульта (мышь, цифры, медиа), избранные приложения, сцены, таймер сна
  fling_media.py     что и как можно отправить: форматы, очереди, плейлисты, слайд-шоу, субтитры
  fling_settings.py  окно настроек (Оформление, Основные, Пульт, Трансляция, О программе)
  fling_themes.py    готовые темы и режим «Как в системе»
  fling_devices.py   окно выбора ТВ (поиск, карточки, добавление по IP)
  fling_tailscale.py удалённый доступ через Tailscale: ТВ в tailnet, поддержание связи, страница настроек
  fling_tools.py     окно «Инструменты»: найти / установить / обновить adb и scrcpy
  fling_samsung.py   Smart View: пульт Samsung, зеркалирование Miracast / Wi-Fi Direct, DLNA, разрешение ТВ
  fling_tvaudio.py   телевизор Samsung за приставкой Android TV: его собственная громкость
  fling_fastkeys.py  кнопки пульта по ADB: один открытый сеанс scrcpy (только управление) на ТВ
  fling_firewall.py  Windows: не закрывает ли брандмауэр наши файлы от ТВ (только чтение)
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
                     Discovery (mDNS); Samsung, WebOs, Roku, PhilipsTv, Viera (сетевые пульты других ТВ);
                     LiveActivity + Scrcpy (LIVE), FastKeys, GamepadActivity, IrRemote, TvAudio (ТВ за приставкой),
                     AppsActivity, InstallActivity, CleanupActivity (приложения ТВ), MediaServer (файлы телефона)
  flavors/           github: самообновление (Updater); play: без самообновления
  tvagent/, tvtool/               то, что FlingPort ставит или запускает на ТВ: Fling Agent, помощник
  res/, AndroidManifest.xml, build.gradle.kts, build.sh
docs/                гайды, архитектура, протоколы, скриншоты
```

</details>
