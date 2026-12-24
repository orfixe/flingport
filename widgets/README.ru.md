# Мини-приложения

[English](README.md)

Мини-приложение FlingPort — это модуль [MagicMirror²](https://github.com/MagicMirrorOrg/MagicMirror): оно загружается без изменений и
показывается карточкой на панели. Работать могут модули, которым хватает браузера. В официальном списке таких около четверти,
и работают из них не все ([что работает](#что-работает)). FlingPort не связан с проектом MagicMirror².

## Как установить

1. Скачайте модуль архивом или папкой: на GitHub это **Code → Download ZIP**. Пример отсюда можно упаковать командой
   `python widgets/pack.py ПАПКА` или добавить его папку из `widgets/examples/`.
2. В FlingPort откройте **Настройки → Мини-приложения** и добавьте архив или папку.
3. Посмотрите, что модуль просит. Отметьте только нужные ему сайты: без них у него нет доступа в интернет.
4. Измените его настройки. Это часть `config: {…}` из описания модуля, записанная как JSON: имена в двойных кавычках, без
   комментариев и без запятой после последнего элемента.

Ограничения: архив до 5 МБ, распакованный до 20 МБ, до 200 файлов. `node_helper.js` никогда не запускается, пакеты npm не ставятся.

## Примеры

Все лежат в `examples/` без изменений, с лицензией и файлом `SOURCE.md` (репозиторий, коммит, какие файлы не взяты).
Готовые настройки на русском и английском — в `examples/catalog.json` (`config`).

| Модуль | Что показывает | Лицензия | Что отправляет в сеть |
|---|---|---|---|
| [MMM-WiFiPassword](https://github.com/TeraTech/MMM-WiFiPassword) | QR-код, чтобы гости подключились к Wi-Fi. Подписи «Network» и «Password» только на английском | MIT | ничего |

**Что это за фильм** (`MMM-FlingportAbout`, мини-приложение самого FlingPort) отправляет название того, что играет на ТВ, на
`ru.wikipedia.org` или `en.wikipedia.org`, только когда вы нажмёте кнопку. С `{"auto": true}` оно ищет каждое название само.

**Избранное для ТВ** (`MMM-FlingportFavorites`, мини-приложение самого FlingPort): до 12 плиток в настройках. `color` можно не указывать;
у видео с YouTube видна его картинка с `i.ytimg.com`:

    {"items": [{"name": "YouTube", "url": "https://www.youtube.com/", "color": "#c4302b"},
               {"name": "Big Buck Bunny", "url": "https://www.youtube.com/watch?v=aqz-KE-bpKQ"}]}

**MMM-WiFiPassword** хранит пароль в настройках открытым текстом и показывает его на карточке (`"showPassword": false` убирает
текст, но в QR-коде пароль остаётся). Если в имени сети или пароле есть `\ ; , : "`, QR-код может не сработать.

## Что работает

В декабре 2026 года в [официальном списке](https://modules.magicmirror.builders/) было 1546 модулей, из них 1533 на GitHub.
У 1177 (77 %) есть `node_helper.js`, среди ста самых популярных — у 75. Им нужен сервер MagicMirror, поэтому большинство из них
ничего не покажет. У 356 (23 %) его нет.

Модули из этих 356 мы пробовали в Chrome без окна, с заменой приложения, а не в самом приложении. «Работает» значит, что с
подходящими настройками модуль показал там своё содержимое; все его возможности не проверялись.

| | Работает | Частично | Неизвестно: нужен ключ или адрес | Нет |
|---|---|---|---|---|
| 20 самых популярных | 8 | 2 | 3 | 7 |
| 16 случайных | 6 | 1 | 3 | 6 |

Итого из модулей без серверной части работают примерно 4 из 10, в лучшем случае 6 из 10. Это **около десятой части всего списка**
(9–14 %). Случайных модулей было всего 16, так что оценка грубая.

| Модуль | Итог | Почему или что нужно |
|---|---|---|
| MMM-WiFiPassword | работает | есть в `examples/` |
| clock, compliments (из самого MagicMirror²), MMM-WeeklySchedule, calendar_monthly, MMM-CountDown | работает | clock и compliments в подсчёт не вошли |
| [MMM-RAIN-MAP](https://github.com/jalibu/MMM-RAIN-MAP) | работает | сайты карты и RainViewer. Сервер карты по умолчанию не разрешает использование в приложениях без согласия, а модуль скрывает обязательные подписи карты и радара |
| [MMM-EyeCandy](https://github.com/mykle1/MMM-EyeCandy) | работает | сайт media.giphy.com |
| MMM-Globe | работает | сайты Google Fonts; без них другой шрифт |
| MMM-AlarmClock | работает | сам сигнал не проверяли |
| MMM-Worldclock | работает | флаги с cdnjs.cloudflare.com. Нет файла лицензии |
| MMM-UselessFacts | работает | сайт uselessfacts.jsph.pl |
| MMM-TrainConnections | работает | сайт transport.opendata.ch. Нет файла лицензии |
| MMM-Videoplayer, MMM-WaterReminder, MMM-Nixie-Clock | работает | |
| MMM-DailyPokemon, MMM-Facts, MMM-GameOfLife, MMM-OClock, MMM-CoupleDays, MMM-Year-Progress | работает | выбрали сами, в подсчёт не вошли |
| MMM-MonthlyCalendar | частично | сетка высокая, названия дней налезают друг на друга; события даёт другой модуль |
| MMM-page-indicator | частично | рисует точки, но нужен модуль страниц |
| MMM-EnergyMonitor | частично | рисует, но значения приходят от других модулей |
| MMM-Traffic, MMM-forecast-io, MMM-google-route, MMM-uv-index, MMM-Unsplash, MMM-Grocy | неизвестно | нужен ключ, координаты или свой сервер |
| MMM-pages (два модуля; запускали только более популярный), MMM-Carousel, MMM-MagicMover, MMM-PersonalConfig | нет | управляют другими модулями, а в карточке он один |
| MMM-iFrame, MMM-EventHorizon | нет | чужие сайты во фрейме закрыты |
| MMM-ApexCharts, MMM-FlipClock, MMM-QRCode | нет | нужны пакеты npm |
| MMM-chromecast | нет | не загрузился скрипт Google Cast |
| MMM-CountEvents | нет | остался пустым; нужен другой модуль |
| MMM-OddEven | нет | ошибка при запуске (`TemplateData is not defined`) |
| MMM-FF-digital-rain, MMM-FF-Evan-Roth-Red-Lines | нет | остались пустыми, причину не нашли |
| mmpm, MM-Remote | нет | есть в списке, но это не модули |

## Как сделать своё

По шагам, с полным примером: **[руководство по мини-приложениям](../docs/widgets-guide.ru.md)**. Ниже — справка.

Папка `MMM-Hello/` с файлом `MMM-Hello.js`:

```js
Module.register("MMM-Hello", {
	defaults: { text: "Привет" },
	start () {
		this.tv = null;
		if (window.flingport) {
			flingport.state().then((s) => { this.tv = s; this.updateDom(); }).catch(() => {});
			flingport.on("state", (s) => { this.tv = s; this.updateDom(); });
		}
	},
	getDom () {
		const div = document.createElement("div");
		div.className = "bright medium";
		div.textContent = this.tv && this.tv.title ? this.tv.title : this.config.text;
		return div;
	}
});
```

и `package.json`, где сказано, что ему нужно. Пользователь разрешает это при добавлении; без этого блока модуль не получит ничего.

```json
{"name": "mmm-hello", "version": "1.0.0", "license": "MIT", "flingport": {"permissions": ["state"], "hosts": ["api.example.com"]}}
```

| В `flingport` | Значение |
|---|---|
| `permissions` | `state` (состояние ТВ), `keys` (кнопки пульта), `volume` (громкость), `launch` (открыть ссылку), `climate` (температура), `climate.set` (менять её), `sleep` (таймер сна). `tools`, `agent` и `dim` — только для карточек «Инструменты ТВ», «Fling Agent» и «Затемнение» из самого FlingPort |
| `hosts` | сайты, к которым он подключается, только по https. Адреса домашней сети нельзя |

Имя в `Module.register` — это имя модуля и его главного файла: латинские буквы, цифры, `.`, `_`, `-`, до 64 знаков.
Остальное есть в [документации MagicMirror²](https://docs.magicmirror.builders/module-development/introduction.html).

Что FlingPort хранит о каждом модуле, вне его папки:

| Поле | Значение |
|---|---|
| `v` | 1 |
| `module` | имя |
| `config` | настройки, JSON |
| `height` | 0 — по содержимому, или от 40 до 400 |
| `hosts`, `permissions` | что разрешил пользователь |
| `enabled` | включён или нет |

### `window.flingport`

Есть только во FlingPort, поэтому проверяйте `if (window.flingport)`. Все вызовы, кроме `on`, возвращают Promise; без разрешения он завершится ошибкой.

| Вызов | Разрешение | |
|---|---|---|
| `flingport.state()` | `state` | `{tv: {name, online}, app, title, playing, volume, lang, theme: {dark, accent}, motion}` |
| `(await flingport.state()).can` | `state` | Что умеет выбранный ТВ: `{keys: ["HOME", …], volume: true/false, launch: true/false/"page"}`; `"page"` — страницу видео, но не главную страницу сайта. Прячьте то, что не сработает. Без ТВ, на Mac и в старых FlingPort поля нет: тогда показывайте всё. Внутри только то, на что у модуля есть разрешение |
| `(await flingport.state()).sound` | `state` | Громкость, которую слышно, в делениях самого выхода: `{level, max, muted: true/false/null, of}`; `of` — имя ТВ за приставкой. Поля нет, если уровень неизвестен: тогда не показывайте число |
| `(await flingport.state()).tv.id` | `state` | Метка выбранного ТВ, после перезапуска другая; имена у двух ТВ могут совпасть. Команда, начатая для одного ТВ, после выбора другого отклоняется с кодом `"switched"` |
| `flingport.on("state", fn)` | `state` | `fn(state)` при каждом изменении |
| `flingport.key("HOME")` | `keys` | кнопка пульта, не больше 20 в секунду |
| `flingport.volume(25)` | `volume` | от 0 до 100 |
| `flingport.launch("https://…")` | `launch` | открывает ссылку на ТВ |
| `flingport.store.get(key)`, `.set(key, value)` | не нужно | своё хранилище модуля, всего 64 КиБ |
| `flingport.climate.get()` | `climate` | `{configured, sources: [{id, name, current, target, low, high, min, max, step, unit, humidity, mode, modes, canSet, readAt, error}]}` |
| `flingport.climate.set(id, {target})`, или `{low, high}`, или `{mode}` | `climate.set` | новое состояние источника |
| `flingport.climate.setup()` | `climate` | открывает настройки климата во FlingPort |
| `flingport.on("climate", fn)` | `climate` | `fn` получает то же, что `climate.get()` |
| `flingport.sleep.get()` | `sleep` | `{until, fired}`: когда ТВ выключится (мс с 1970 года) или `null`; `fired` — таймер уже выключил ТВ. Это таймер самого FlingPort, тот же, что в меню панели. Windows, Linux, macOS |
| `flingport.sleep.set(30)` | `sleep` | минуты, от 1 до 600; 0 отменяет. Возвращает то же, что `sleep.get()` |
| `flingport.on("sleep", fn)` | `sleep` | `fn` получает то же, что `sleep.get()`, когда таймер меняется, в том числе из меню |

Берите цвета из `--color-text`, `--color-text-dimmed`, `--color-text-bright`, `--color-background` и `--color-accent`, тогда карточка
подойдёт и к тёмной, и к светлой теме. Её ширина 300–400 px. Если `motion` равно false, не показывайте анимацию.

### Попробовать в браузере

    python widgets/mm-runtime/mock/serve.py ПАПКА_С_МОДУЛЯМИ --hosts api.example.com

и откройте `http://127.0.0.1:8765/mock/cards.html?module=MMM-Hello`. Подробнее в [mm-runtime/README.md](mm-runtime/README.md).
