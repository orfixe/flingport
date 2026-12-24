# Оптимизация ТВ (чистка предустановок)

*English: [tv-cleanup.md](tv-cleanup.md)*

**«Подключение…» → карточка ТВ → «Оптимизация…»** (когда ADB подключён; есть и среди клавиш Android TV за значком Android) показывает, какие рекламные, промо- и
телеметрические предустановки производителя есть на выбранном Android TV / Google TV, и позволяет
отключить те, что вы выберете.

> **Всё, что вы делаете здесь, — на ваш страх и риск.** FlingPort не проверялся на вашем телевизоре,
> возможны сбои. Любое изменение можно отменить кнопкой **«Вернуть всё»**.

## Что делает FlingPort

- **Смотрит (только чтение).** `getprop` (производитель, бренд, модель, устройство),
  `pm list packages`, `pm list packages -d` (уже отключённые), какие приложения отвечают на кнопку
  «Домой» и какая клавиатура включена. Открытие окна только смотрит, и только если ADB уже подключён.
- **Предлагает только установленное** и только из списков для производителя этого ТВ (плюс общий
  список Android TV / Google TV). Никогда не предлагается, что бы ни было в списках: система,
  главный экран (лаунчеры, которые сейчас «Домой»), мастер настройки, Настройки, приложения, которые
  открывают входы HDMI и каналы, установщик пакетов, клавиатуры, служба пульта, сервисы и магазин Google Play, сеть / Bluetooth / HDMI / тюнер, DRM,
  Chromecast (FlingPort транслирует через него) и ТВ-приложения самого FlingPort.
- **Ничего не отмечено заранее.** Выбираете вы («Все» отмечает группу «Безопасно»); подтверждение повторяет предупреждение и
  перечисляет пакеты.
- **Отключает, а не удаляет:** `pm disable-user --user 0 <пакет>`, по одному пакету на команду,
  имя проверяется строгим шаблоном и по спискам. Никаких `pm uninstall` и `pm clear`.
- **Запоминает** каждое изменение в `fling.json` под этим ТВ (производитель, модель, серийный номер).
  **«Вернуть всё»** выполняет `pm enable --user 0 <пакет>` ровно для них (сначала
  `cmd package install-existing`, если пакет пропал у пользователя).
- **Анимации быстрее (по желанию):** масштабы анимации окон, переходов и аниматора 0,5; прежние
  значения сохраняются и возвращаются кнопкой «Вернуть всё».
- Ошибки показываются, а не скрываются (некоторые системные модули Android не даёт отключить — это
  не страшно).
- **HDMI не пострадает.** Приложение, которое просит `TV_INPUT_HARDWARE`, не отключается: без него вход может
  остаться чёрным.
- **Проверяет после себя.** Что на самом деле отключено, говорит список самого ТВ.
- **После обновления прошивки** окно назовёт то, что ТВ включил обратно; **«Отключить снова»** отключит только это.
- **«Отключают на N ТВ»** — счёт по спискам CleanYourTV, по одному на модель (их 552).

## Уровни риска

| Уровень | Что значит |
|---|---|
| **Безопасно** | Реклама, промо, телеметрия, демо-режимы, ненужные предустановки: то, чем вы пользуетесь, продолжит работать. |
| **Осторожно** | Пропадёт какая-то функция (USB-плеер, Miracast, кнопка пульта, заставка…) — в описании сказано, какая. |
| **Для опытных** | Системные части, на которые опираются некоторые ТВ, или службы обновлений. В окне свёрнуты и красные. |

## Что покрыто (501 запись)

| Профиль | Безопасно | Осторожно | Для опытных |
|---|---|---|---|
| Android TV / Google TV (любой производитель, в т. ч. Chromecast with Google TV, Google TV Streamer) | 67 | 73 | 3 |
| Xiaomi (Mi Box, Mi TV Stick, Mi TV / PatchWall) | 14 | 30 | 3 |
| TCL | 18 | 37 | 3 |
| Sony BRAVIA | 31 | 33 | 3 |
| Philips (TP Vision) | 10 | 25 | 0 |
| SHARP | 4 | 1 | 0 |
| NVIDIA SHIELD | 5 | 4 | 1 |
| Amazon Fire TV (Fire OS — отдельная система; часть служб Amazon защищена, обновления могут включать приложения обратно) | 21 | 37 | 0 |
| Hisense, Toshiba, Vidda (с Google TV) | 16 | 16 | 0 |
| Skyworth / Coocaa | 15 | 5 | 0 |
| Changhong / CHiQ | 5 | 5 | 0 |
| Haier | 5 | 3 | 0 |
| Vestel и марки, для которых он делает ТВ | 4 | 1 | 0 |
| Проекторы XGIMI | 2 | 1 | 0 |

Телевизоры Hisense с VIDAA — не Android и без ADB, не поддерживаются. Спонсорские строки на главном экране
Google TV рисует сам лаунчер, а его FlingPort не трогает; их скрывает встроенный в Google TV режим
«Только приложения» (Настройки → Аккаунты).

Производитель определяется по `ro.product.manufacturer` / `ro.product.brand` / `ro.product.model` /
`ro.product.device` и по характерным пакетам (например, `com.sony.dtv.*`, `org.droidtv.*`).

## Источники

У каждой записи в `desktop/fling_tvtweaks.py` указаны свои источники — в окне это ссылки.

- Universal Android Debloater Next Generation — список пакетов с уровнями (Recommended / Advanced /
  Expert / Unsafe):
  <https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation/blob/main/resources/assets/uad_lists.json>
- CleanYourTV (Gathin23/cleanyourtv, MIT) — списки для конкретных ТВ, проверенные на реальных
  устройствах, коммит `2e51b292`:
  <https://github.com/Gathin23/cleanyourtv/tree/2e51b2920d3c1162cdc1cbbcb760ff745a34e29a/examples>
  — в первую очередь `xiaomi-mi-box-s-2nd-gen` (MiTV-AFKR0), `xiaomi-mi-box-s`, `xiaomi-mitv-axfr0`,
  `google-chromecast-gtv-4k`, `google-tv-streamer-4k-kirkwood`, `sony-xr-65a80j`, `sony-bravia-4k-vh21`,
  `tcl-65c7k-google-tv`, `tcl-55c725`, `philips-65oled807`, `philips-google-tv-ta1`,
  `sharp-aquos-tve23a`, `nvidia-shield-tv-2019`, `amazon-fire-tv-stick-4k-max-2023`.
- Android TV Debloat Toolkit (списки TCL / Google с оценками safe / caution / critical):
  <https://github.com/seun-novodev/android-tv-debloat-toolkit>
- «Minimal Mi TV launcher» — чистка Mi TV владельцем и что оставить:
  <https://bhupixb.github.io/blog/11-minimal-mitv-launcher/>
- Модули Android AdServices / On-device personalization:
  <https://source.android.com/docs/core/ota/modular-system/adservices>,
  <https://source.android.com/docs/core/ota/modular-system/ondevicepersonalization>
- Масштабы анимации (раздел «Для разработчиков»): <https://developer.android.com/studio/debug/dev-options>

Списки сверены с реальным Xiaomi Mi TV Stick 4K (MiTV-AFKR0, Android 14) только командами чтения.
Пока это делалось, на реальном ТВ ничего не отключалось.
