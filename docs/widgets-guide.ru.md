# Как сделать свой виджет

[English](widgets-guide.md)

Виджет — это карточка во втором окне FlingPort, рядом с пультом (на macOS её можно перетащить и в саму панель). Внутри это модуль
[MagicMirror²](https://github.com/MagicMirrorOrg/MagicMirror): один файл JavaScript, который рисует немного HTML. Если вы
немного пишете на JavaScript, виджет делается за вечер. FlingPort не связан с проектом MagicMirror².

Здесь путь от пустой папки до виджета, установленного во FlingPort, а затем — что виджет может делать с телевизором, как ему
выглядеть правильно в обеих темах, как ходить в интернет и как поделиться им с другими. Справочные таблицы — в
[widgets/README.ru.md](../widgets/README.ru.md).

**Содержание:** [1. Первый виджет](#1-первый-виджет) · [2. Проверка в браузере](#2-проверка-в-браузере) ·
[3. Установка во FlingPort](#3-установка-во-flingport) · [4. Настройки](#4-настройки) ·
[5. Связь с телевизором](#5-связь-с-телевизором) · [6. Интернет](#6-интернет) · [7. Внешний вид](#7-внешний-вид) ·
[8. Хранение данных](#8-хранение-данных) · [9. Полный пример](#9-полный-пример) · [10. Ограничения](#10-ограничения) ·
[11. Если что-то не так](#11-если-что-то-не-так) · [12. Как поделиться](#12-как-поделиться)

## 1. Первый виджет

Создайте папку с именем виджета и в ней файл `.js` с тем же именем. Имя: латинские буквы, цифры, `.`, `_`, `-`, до 64 знаков;
модули MagicMirror² обычно начинаются с `MMM-`.

```
MMM-Hello/
├── MMM-Hello.js
└── package.json
```

`MMM-Hello.js`:

```js
Module.register("MMM-Hello", {
	// настройки и их значения, пока пользователь ничего не менял
	defaults: { text: "Привет от FlingPort" },

	// рисует карточку; вызывается снова после каждого this.updateDom()
	getDom () {
		const div = document.createElement("div");
		div.className = "bright medium";
		div.textContent = this.config.text;
		return div;
	}
});
```

Имя в `Module.register("…")` должно точно совпадать с именем папки и файла, включая регистр букв.

`package.json` говорит, что нужно виджету. Этому — ничего:

```json
{"name": "mmm-hello", "version": "1.0.0", "license": "MIT", "flingport": {"permissions": [], "hosts": []}}
```

Это уже рабочий виджет.

## 2. Проверка в браузере

Нужны Python 3 и этот репозиторий (`git clone https://github.com/orfixe/flingport`). Положите папку виджета в любую папку,
например `~/widgets/`, и запустите:

    python widgets/mm-runtime/mock/serve.py ~/widgets

Откройте <http://127.0.0.1:8765/mock/cards.html?module=MMM-Hello>: карточка в тёмной и светлой теме рядом, шириной 320 px, как во
FlingPort. На вызовы из раздела 5 отвечает ненастоящий телевизор. Меняйте файл и обновляйте страницу.

Что можно добавить к адресу:

| | |
|---|---|
| `&lang=ru` | язык, который получит карточка (`en` или `ru`) |
| `&config={"text":"Привет"}` | настройки, как их ввёл бы пользователь |
| `&perms=state,keys` | только эти права — посмотреть, как виджет обходится без остальных |
| `&title=Фильм` | что «играет» на ненастоящем ТВ |

`--hosts api.example.com,cdn.example.com` пускает страницу на эти сайты, как это сделало бы разрешение пользователя (раздел 6).

Снимки без окна: `node widgets/mm-runtime/mock/check.mjs` (как — написано в первых строках файла).

## 3. Установка во FlingPort

**Настройки → Виджеты → Добавить папку…** и выберите `MMM-Hello`. Или упакуйте в zip — так, чтобы внутри лежала сама папка, как
делает GitHub в **Code → Download ZIP**:

- macOS: правый щелчок по папке → **Сжать «MMM-Hello»**, или `zip -r MMM-Hello.zip MMM-Hello`
- Windows: правый щелчок по папке → **Отправить → Сжатая ZIP-папка**
- Linux: `zip -r MMM-Hello.zip MMM-Hello`

и **Добавить zip…**. FlingPort покажет, что просит виджет (разделы 5 и 6), пользователь разрешает. Карточка появится во втором
окне. Если снова добавить папку или zip с тем же именем, виджет обновится, а его настройки сохранятся.

Установленная копия отдельна от вашей папки: после изменений добавьте виджет снова.

## 4. Настройки

`defaults` — настройки виджета, пока их никто не менял. Во FlingPort **Настройки → Виджеты → Настроить…** открывает их как JSON,
и значения пользователя по одному заменяют значения по умолчанию:

```js
defaults: { text: "Привет", size: "medium", showClock: false }
```

```json
{"text": "Здравствуйте", "showClock": true}
```

даёт `this.config.text === "Здравствуйте"`, `this.config.size === "medium"`, `this.config.showClock === true`.

Опишите каждую настройку в README с примером в JSON (двойные кавычки, без комментариев, без запятой после последнего элемента):
именно его люди и вставляют. Настройки — не больше 64 КБ.

## 5. Связь с телевизором

`window.flingport` есть только во FlingPort (и в проверке в браузере). Проверяйте его, чтобы модуль работал и в MagicMirror²:

```js
start () {
	this.tv = null;
	if (window.flingport) {
		flingport.state().then((s) => { this.tv = s; this.updateDom(); }).catch(() => {});
		flingport.on("state", (s) => { this.tv = s; this.updateDom(); });
	}
},
```

Каждому вызову нужно право: оно указывается в `package.json`, а пользователь одобряет его при добавлении виджета:

```json
{"flingport": {"permissions": ["state", "keys"]}}
```

| Право | Позволяет виджету | Вызов |
|---|---|---|
| `state` | видеть имя ТВ, отвечает ли он, приложение, название, пауза или воспроизведение, громкость | `flingport.state()`, `flingport.on("state", fn)` |
| `keys` | нажимать кнопки пульта | `flingport.key("HOME")` |
| `volume` | менять громкость | `flingport.volume(25)` (от 0 до 100) |
| `launch` | открывать ссылку на ТВ | `flingport.launch("https://…")` |
| `climate` | видеть температуру в комнате из Home Assistant | `flingport.climate.get()`, `flingport.on("climate", fn)`, `flingport.climate.setup()` |
| `climate.set` | менять температуру на термостате | `flingport.climate.set(id, {target: 21})` |

Просите только то, чем виджет пользуется: люди читают этот список, прежде чем согласиться. Без права Promise вызова отклоняется.

`flingport.state()` возвращает:

```json
{"tv": {"name": "Гостиная", "online": true}, "app": "YouTube", "title": "Big Buck Bunny", "playing": true,
 "volume": 25, "lang": "ru", "theme": {"dark": true, "accent": "#4a7dd6"}, "motion": true}
```

`app`, `title` и `volume` могут быть `null`. Адресов, логинов и списка установленных приложений виджет не видит никогда.

Имена кнопок для `flingport.key`: `HOME`, `BACK`, `OK` (или `ENTER`), `UP`, `DOWN`, `LEFT`, `RIGHT`, `POWER`, `VOLUME_UP`,
`VOLUME_DOWN`, `MUTE`, `PLAY_PAUSE`, `STOP`, `NEXT`, `PREVIOUS`, `REWIND`, `FAST_FORWARD`, `INFO`, `GUIDE`, `CAPTIONS`, `SETTINGS`,
`INPUT`, `CHANNEL_UP`, `CHANNEL_DOWN`, `RED`, `GREEN`, `YELLOW`, `BLUE`, от `0` до `9`. Подходят и имена Android
(`KEYCODE_HOME`, `DPAD_UP`, `MEDIA_NEXT`).

Как часто: не больше 20 кнопок, 10 изменений громкости и 100 вызовов всего в секунду; 2 ссылки за 2 секунды. Сверх этого вызов
отклоняется.

`launch` принимает только ссылки `https://` на публичные сайты.

## 6. Интернет

Виджет ходит только на сайты из `hosts`, только по https и только на те, что отметил пользователь:

```json
{"flingport": {"hosts": ["api.open-meteo.com"]}}
```

```js
async load () {
	const r = await fetch("https://api.open-meteo.com/v1/forecast?latitude=55.75&longitude=37.62&current=temperature_2m");
	this.temp = (await r.json()).current.temperature_2m;
	this.updateDom();
},
```

- Называйте каждый сайт полностью (`api.example.com`, не `*.example.com`). Адреса домашней сети (`192.168.…`, `.local`) не
  разрешаются никогда.
- Адрес `http://` пробуется по https.
- Запрос на неразрешённый сайт останавливается; FlingPort показывает в меню ⋯ виджета «Хочет подключиться к …: разрешить».
- Чужие сайты во фрейме (`<iframe>`) не открываются.
- Спрашивайте сервер не чаще, чем меняются данные, и останавливайтесь, пока панель закрыта (раздел 7, `suspend`). Соблюдайте
  условия сайта; ключ API в настройках виден каждому, у кого есть виджет.

## 7. Внешний вид

Карточка шириной от 300 до 400 px; высота — по содержимому (или от 40 до 400 px, если задал пользователь). FlingPort передаёт
карточке тему панели. Берите цвета из этих переменных CSS, а не задавайте свои, — тогда карточка подойдёт к тёмной и светлой теме
и к акцентному цвету:

| Переменная | Для чего |
|---|---|
| `--color-text` | обычный текст |
| `--color-text-bright` | заголовки, главное число |
| `--color-text-dimmed` | пояснения, единицы, время |
| `--color-background` | фон карточки |
| `--color-accent` | кнопки, выделение |

Работают и классы MagicMirror²: `bright`, `dimmed`, `small`, `medium`, `large`, `xsmall`. Свои стили положите в файл `.css` и
назовите его:

```js
getStyles () { return ["MMM-Hello.css"]; },
```

```css
.hello-button { background: var(--color-accent); color: #fff; border: 0; border-radius: 8px; padding: 4px 12px; }
```

Библиотеки, которые уже есть — по имени, без загрузки: `moment.js`, `moment-timezone.js`, `nunjucks.js`, `suncalc.js`,
`croner.js`, `font-awesome.css` (`<i class="fa fa-tv"></i>`), `weather-icons.css`, `weather-icons-wind.css`:

```js
getScripts () { return ["moment.js"]; },
```

**Анимация.** Если `state.motion` равно `false` (пользователь выключил анимацию, или включено «Уменьшить движение» в системе), не
анимируйте. Переходы CSS остановятся сами, свою анимацию на JavaScript останавливайте сами.

**Язык.** `state.lang` — `"en"` или `"ru"`. Или пользуйтесь `getTranslations()` и `this.translate("KEY")` из MagicMirror².

**Панель открывается и закрывается.** FlingPort вызывает `suspend()`, когда она закрывается, и `resume()`, когда открывается:
там останавливайте и запускайте таймеры.

```js
suspend () { clearInterval(this.timer); },
resume () { this.load(); this.timer = setInterval(() => this.load(), 10 * 60 * 1000); },
```

## 8. Хранение данных

`flingport.store` хранит небольшие данные между запусками, отдельно для каждого виджета, всего до 64 КБ:

```js
await flingport.store.set("last", {count: 3});
const last = await flingport.store.get("last");      // null, если ничего нет
```

Права не нужно. Секреты там не храните.

## 9. Полный пример

Виджет, который показывает, что играет, и даёт три кнопки. `MMM-NowPlaying/MMM-NowPlaying.js`:

```js
Module.register("MMM-NowPlaying", {
	defaults: { showVolume: true },

	start () {
		this.tv = null;
		if (!window.flingport) return;
		flingport.state().then((s) => { this.tv = s; this.updateDom(); }).catch(() => {});
		flingport.on("state", (s) => { this.tv = s; this.updateDom(); });
	},

	getStyles () { return ["MMM-NowPlaying.css", "font-awesome.css"]; },

	getDom () {
		const box = document.createElement("div");
		box.className = "np";
		const tv = this.tv;
		if (!tv || !tv.tv.online) {
			box.innerHTML = '<div class="dimmed small">Телевизор не отвечает</div>';
			return box;
		}
		const title = document.createElement("div");
		title.className = "bright np-title";
		title.textContent = tv.title || tv.app || "Ничего не играет";
		box.appendChild(title);
		if (this.config.showVolume && tv.volume !== null) {
			const vol = document.createElement("div");
			vol.className = "dimmed xsmall";
			vol.textContent = "Громкость " + tv.volume;
			box.appendChild(vol);
		}
		const keys = document.createElement("div");
		keys.className = "np-keys";
		for (const [key, icon] of [["PREVIOUS", "fa-backward"], ["PLAY_PAUSE", tv.playing ? "fa-pause" : "fa-play"],
		                           ["NEXT", "fa-forward"]]) {
			const b = document.createElement("button");
			b.innerHTML = `<i class="fa ${icon}"></i>`;
			b.addEventListener("click", () => flingport.key(key).catch(() => {}));
			keys.appendChild(b);
		}
		box.appendChild(keys);
		return box;
	}
});
```

`MMM-NowPlaying/MMM-NowPlaying.css`:

```css
.np { padding: 8px 4px; text-align: left; }
.np-title { font-size: 15px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.np-keys { display: flex; gap: 8px; margin-top: 8px; }
.np-keys button { flex: 1; height: 32px; border: 0; border-radius: 8px; cursor: pointer;
                  background: color-mix(in srgb, var(--color-text) 10%, transparent); color: var(--color-text-bright); }
.np-keys button:hover { background: var(--color-accent); color: #fff; }
```

`MMM-NowPlaying/package.json`:

```json
{"name": "mmm-nowplaying", "version": "1.0.0", "license": "MIT",
 "flingport": {"permissions": ["state", "keys"], "hosts": []}}
```

Проверка: `python widgets/mm-runtime/mock/serve.py ~/widgets`, затем
<http://127.0.0.1:8765/mock/cards.html?module=MMM-NowPlaying&lang=ru>.

## 10. Ограничения

- Zip не больше 5 МБ, распакованный — не больше 20 МБ и 200 файлов, один модуль в архиве.
- `node_helper.js` (серверная часть MagicMirror²) не запускается, пакеты npm не устанавливаются. Нужные библиотеки положите в
  папку виджета обычными файлами `.js` или возьмите те, что в разделе 7.
- Один модуль на карточку: модули, которые раскладывают другие модули (страницы, карусели), здесь ничего не делают.
- Сообщения между модулями (`sendNotification`) никуда не доходят: каждый виджет один на своей странице.
- Никаких ссылок и ярлыков в папке или архиве, никаких файлов вне её.

## 11. Если что-то не так

| Вы видите | Проверьте |
|---|---|
| «Здесь нет модуля MagicMirror²» | имя в `Module.register` и имя файла `.js`: одинаковые, регистр букв тот же |
| Карточка пустая | проверку в браузере (раздел 2) и её консоль: инструменты разработчика браузера (F12 или ⌥⌘I) |
| Вызов отклоняется с «permission not granted» | право указано в `package.json`; добавьте виджет снова — FlingPort спросит новое право |
| Данные не загружаются | сайт есть в `hosts` и отмечен; в меню ⋯ виджета есть «Хочет подключиться к …» |
| «Виджет перестал отвечать и остановлен» | бесконечный цикл или вся работа разом: разбейте её, используйте таймеры |
| «Нужна серверная часть MagicMirror» | у модуля есть `node_helper.js`: то, что он делает там, нужно перенести в браузер, иначе модуль не заработает |

## 12. Как поделиться

- Выложите на GitHub с лицензией (обычно MIT), README с настройками в JSON и снимком. Тогда виджет ставится через
  **Code → Download ZIP** и **Добавить zip…**.
- Напишите в README, какие права и сайты он просит и зачем.
- Модуль, который работает и в MagicMirror², можно добавить в [список модулей](https://modules.magicmirror.builders/) (его
  открывает кнопка FlingPort **Найти модули…**).
- Если думаете, что он должен идти в комплекте с FlingPort, откройте issue в
  [orfixe/flingport](https://github.com/orfixe/flingport/issues) со ссылкой.
