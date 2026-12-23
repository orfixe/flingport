<p align="right"><a href="install.md">English</a> &nbsp;·&nbsp; <b>Русский</b></p>

# Установка и удаление

← [Назад к README](../README.ru.md)

Для Windows есть подробный гайд: [по шагам](install-windows.ru.md).

Файл для своей системы берите на странице **[последнего релиза](https://github.com/orfixe/flingport/releases/latest)**.
К релизу приложен подписанный список контрольных сумм `SHA256SUMS.txt`:
[как проверить файл](../SECURITY.md#is-my-copy-the-real-flingport) (на английском).

Расширение для браузера лежит внутри приложений. Отдельного zip расширения на странице релиза нет.

| Система | Нужно | Файл |
|---|---|---|
| <img src="screenshots/os/windows.svg" width="14" alt=""> **Windows** | 10 (1809+) или 11, 64-разрядная. На ARM нужна Windows 11 | [`Flingport-Setup-<версия>.exe`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="screenshots/os/linux.svg" width="14" alt=""> **Linux** | x86-64. Проверена среда KDE Plasma | [`Flingport-Setup-<версия>-linux.run`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="screenshots/os/apple.svg" width="14" alt=""> **macOS** | 14 или новее, Intel и Apple Silicon | [`Flingport-<версия>-mac.zip`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="screenshots/os/android.svg" width="14" alt=""> **Android** | 8.0 или новее | [`Flingport.apk`](https://github.com/orfixe/flingport/releases/latest/download/Flingport.apk) |

На странице релиза есть ещё три файла, открывать их не нужно: `Flingport.app.zip` — приложение для Mac
для установки из Терминала, `SHA256SUMS.txt` и `SHA256SUMS.txt.minisig` — подписанные контрольные суммы.

## Windows

Скачайте **`Flingport-Setup-<версия>.exe`** и запустите. FlingPort ставится только для вашего пользователя,
права администратора не нужны. Python, Qt, catt, yt-dlp и scrcpy уже внутри. Удалить его можно в «Параметры →
Приложения».

SmartScreen может предупредить о неизвестной программе: у установщика нет платного сертификата
Windows. Нажмите *Подробнее → Выполнить в любом случае*. Если Windows 11 пишет, что файл заблокировал
**«Интеллектуальное управление приложениями»**, такой кнопки нет: см. [гайд для Windows](install-windows.ru.md#smart-app-control).
Перед установкой можно
[проверить файл](../SECURITY.md#is-my-copy-the-real-flingport). Установленные файлы FlingPort сверяет с
подписанным списком программа `fling-guard`.

Пошагово — в [гайде для Windows](install-windows.ru.md).

Windows один раз спрашивает, можно ли FlingPort пользоваться сетью: отметьте «Частные сети» и нажмите «Разрешить». Если вы нажали «Отмена», смотрите [«Файлы с компьютера не доходят до ТВ»](install-windows.ru.md#windows-firewall).

## Linux

1. Скачайте **`Flingport-Setup-<версия>-linux.run`**. При желании [проверьте файл](../SECURITY.md#is-my-copy-the-real-flingport).
2. Выполните в терминале `bash Flingport-Setup-*-linux.run`. Или разрешите запуск в свойствах файла
   (*Права → Исполняемый*) и откройте его двойным щелчком.
3. Запустите **FlingPort** из меню приложений. Значок появится в системном трее.

FlingPort ставится в `~/.local` только для вашего пользователя, root не нужен. Сочетание **Meta+Shift+C**
заработает после повторного входа в систему. Недостающие программы установщик берёт из официальных
источников: PyQt6 и lz4 с PyPI, adb от Google, scrcpy с GitHub, [uv](https://docs.astral.sh/uv/) и catt из их проектов.

На Debian/Ubuntu, Arch, Fedora и openSUSE он сначала предложит поставить недостающие системные пакеты и
спросит пароль. Можно отказаться или запустить его с `--no-system`: эти пакеты нужны только для
уведомлений KDE и Bluetooth-пульта.

GNOME показывает значки в трее только с расширением AppIndicator. Без него FlingPort оставляет панель
открытой как окно, а Esc закрывает FlingPort. На ARM (например, Raspberry Pi) adb и scrcpy берите из пакетов
системы: adb от Google собран только для x86-64.

- Обновить: FlingPort сообщит о новой версии. «Настройки → О программе → Скачать», затем выполните показанную там команду. Настройки останутся.
- После обновления системы с новым Python FlingPort попросит запустить установщик ещё раз. Настройки останутся.
- Удалить: `~/.local/bin/fling uninstall` или `bash Flingport-Setup-*-linux.run --uninstall`. FlingPort закроется и удалится вместе
  со связью с телевизорами, добавленными мини-приложениями и тем, что принёс установщик. Настройки останутся
  (`~/.config/fling.json`, `~/.config/tools.json`), как и системные пакеты, на которые вы согласились, и ключ adb в `~/.android`:
  ими могут пользоваться другие программы.
- Только распаковать: `--extract ПАПКА`.
- Без рабочего стола (сервер, NAS, Raspberry Pi): пульт в терминале для Chromecast / Google TV есть как
  образ контейнера, `docker run -it --rm --network host ghcr.io/orfixe/flingport`. Одна команда вместо
  пульта: добавьте `cast <ссылка>`, `pause`, `volume 30`. `-e FLING_DEVICE="Гостиная"` выбирает ТВ по имени.

## macOS

1. Скачайте `Flingport-<версия>-mac.zip` и откройте «FlingPort Installer».
2. macOS его заблокирует, потому что у приложения нет Apple Developer ID. Нажмите «Готово», затем откройте
   *Системные настройки → Конфиденциальность и безопасность* и внизу нажмите «Все равно открыть».
3. Нажмите «Установить». Значок FlingPort появится в строке меню.

Установщик ставит приложение, которое лежит в этом же архиве, и только если файлы совпадают с подписанным
`SHA256SUMS.txt`. С Homebrew: `brew install --cask orfixe/tap/flingport`. Установка из Терминала описана в
[macos/README.md](../macos/README.md#install-on-a-mac-with-terminal) (на английском).

Чтобы обновить или удалить FlingPort, снова откройте «FlingPort Installer» и нажмите «Обновить» или «Удалить…». Вместе
с программой удаляются её настройки. Останется то, что может быть нужно другим программам: снимки экрана в `~/Pictures/Fling`,
ключ ADB `~/.android/adbkey`, `catt` и `uv`. На телевизоре останутся сопряжение и Fling Agent, если вы его ставили: удалите их на ТВ.

## Android

Скачайте [`Flingport.apk`](https://github.com/orfixe/flingport/releases/latest/download/Flingport.apk) на телефон,
откройте его и разрешите установку из этого источника. Google Play Services не нужны.

### Установка с 2027 года

Google вводит проверку того, кто сделал приложение. С 30 сентября 2026 года она работает в Бразилии, Индонезии, Сингапуре и
Таиланде, пока только для установок из некоторых магазинов. В 2027 году, по словам Google, она охватит все приложения на
телефонах с её сервисами по всему миру; точный день не назван. У FlingPort нет регистрации в Google: та, что позволяет
раздавать приложение всем, платная и требует документ. Когда проверка дойдёт до вашего телефона, FlingPort и его обновления перестанут
ставиться обычным способом. Останутся два бесплатных:

- **Один раз разрешить на телефоне.** Включите режим разработчика, разрешите там приложения незарегистрированных
  разработчиков, перезагрузите телефон, подождите 24 часа и подтвердите. Разрешить можно на 7 дней или насовсем. Android и после этого
  предупредит, но кнопка «Всё равно установить» сработает.
- **Поставить с компьютера через ADB:** `adb install -r Flingport.apk`. Без регистрации и ожидания.

Проверка касается установки и обновления. Описание Google:
[проверка разработчиков Android](https://developer.android.com/developer-verification/guides/faq) (на английском, прочитано
23 декабря 2026 года; правила могут измениться).
