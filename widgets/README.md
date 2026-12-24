# Mini apps

[Русский](README.ru.md)

A FlingPort mini app is a [MagicMirror²](https://github.com/MagicMirrorOrg/MagicMirror) module, loaded without changes and shown as
a card on the panel. Modules that run entirely in the browser can work; about a quarter of the official list is like that, and
not all of those do ([what works](#what-works)). FlingPort is not connected with the MagicMirror² project.

## Install one

1. Get the module as a zip or a folder: on GitHub, **Code → Download ZIP**. For an example from this folder:
   `python widgets/pack.py OUT_FOLDER`, or add its folder from `widgets/examples/`.
2. In FlingPort: **Settings → Mini apps**, add the zip or the folder.
3. Look at what it asks for. Tick only the sites it needs; with none ticked it has no internet access.
4. Edit its settings. They are the `config: {…}` part of the module's own README, written as JSON: names in double quotes, no
   comments, no comma after the last item.

Limits: 5 MB zipped, 20 MB unpacked, 200 files. `node_helper.js` is never run and npm packages are not installed.

## Examples

All are in `examples/`, unmodified, with their licence and a `SOURCE.md` (repository, commit, files left out).
`examples/catalog.json` has settings for each in English and Russian (`config`).

| Module | Shows | Licence | Sends over the network |
|---|---|---|---|
| [MMM-WiFiPassword](https://github.com/TeraTech/MMM-WiFiPassword) | a QR code for guests to join the Wi-Fi. The labels "Network" and "Password" are English only | MIT | nothing |

**What's on** (`MMM-FlingportAbout`, FlingPort's own) sends the title of what plays on the TV to `en.wikipedia.org` or
`ru.wikipedia.org`, only when you press its button. `{"auto": true}` looks up every title by itself.

**Favourites for the TV** (`MMM-FlingportFavorites`, FlingPort's own) has up to 12 tiles in its settings. `color` may be left out;
a YouTube video shows its picture from `i.ytimg.com`:

    {"items": [{"name": "YouTube", "url": "https://www.youtube.com/", "color": "#c4302b"},
               {"name": "Big Buck Bunny", "url": "https://www.youtube.com/watch?v=aqz-KE-bpKQ"}]}

**MMM-WiFiPassword** keeps the password as plain text in its settings and shows it on the card (`"showPassword": false` hides the
text, the QR code still holds it). A name or password with `\ ; , : "` in it may give a QR code that does not work.

## What works

In December 2026 the [official list](https://modules.magicmirror.builders/) had 1546 modules, 1533 of them on GitHub.
1177 (77 %) have a `node_helper.js`; of the 100 with the most stars, 75. They need a MagicMirror server, so most of them will show
nothing. 356 (23 %) have none.

We tried modules from those 356 in headless Chrome with a stand-in for the app, not in the app itself. "Works" means that it drew
its content there with suitable settings; not every option was tried.

| | Works | Partly | Not known: needs a key or an address | No |
|---|---|---|---|---|
| 20 with the most stars | 8 | 2 | 3 | 7 |
| 16 picked at random | 6 | 1 | 3 | 6 |

So roughly 4 in 10 modules without a server part work, at best 6 in 10. That is **about one in ten of the whole list** (9 to 14 %).
With 16 random modules this is a rough estimate.

| Module | Result | Why, or what it needs |
|---|---|---|
| MMM-WiFiPassword | works | in `examples/` |
| clock, compliments (MagicMirror²'s own), MMM-WeeklySchedule, calendar_monthly, MMM-CountDown | works | clock and compliments are not counted above |
| [MMM-RAIN-MAP](https://github.com/jalibu/MMM-RAIN-MAP) | works | sites: the map and RainViewer. Its default map server does not allow use in apps without consent, and the module hides the credits that map and radar require |
| [MMM-EyeCandy](https://github.com/mykle1/MMM-EyeCandy) | works | site: media.giphy.com |
| MMM-Globe | works | Google Fonts sites; without them another font |
| MMM-AlarmClock | works | the alarm sound was not tried |
| MMM-Worldclock | works | flags from cdnjs.cloudflare.com. No licence file |
| MMM-UselessFacts | works | site: uselessfacts.jsph.pl |
| MMM-TrainConnections | works | site: transport.opendata.ch. No licence file |
| MMM-Videoplayer, MMM-WaterReminder, MMM-Nixie-Clock | works | |
| MMM-DailyPokemon, MMM-Facts, MMM-GameOfLife, MMM-OClock, MMM-CoupleDays, MMM-Year-Progress | works | picked by us, not counted above |
| MMM-MonthlyCalendar | partly | the grid is tall and its day names overlap; events come from another module |
| MMM-page-indicator | partly | draws its dots, but needs a pages module |
| MMM-EnergyMonitor | partly | draws, but its values come from other modules |
| MMM-Traffic, MMM-forecast-io, MMM-google-route, MMM-uv-index, MMM-Unsplash, MMM-Grocy | not known | a key, coordinates or your own server |
| MMM-pages (two modules; only the one with more stars was run), MMM-Carousel, MMM-MagicMover, MMM-PersonalConfig | no | they arrange other modules; a card holds one |
| MMM-iFrame, MMM-EventHorizon | no | other sites in a frame are blocked |
| MMM-ApexCharts, MMM-FlipClock, MMM-QRCode | no | need npm packages |
| MMM-chromecast | no | Google's Cast script did not load |
| MMM-CountEvents | no | stayed empty; needs another module |
| MMM-OddEven | no | an error in its start (`TemplateData is not defined`) |
| MMM-FF-digital-rain, MMM-FF-Evan-Roth-Red-Lines | no | stayed empty; cause not found |
| mmpm, MM-Remote | no | on the list, but not modules |

## Make your own

Step by step, with a complete example: **[the mini app guide](../docs/widgets-guide.md)**. The reference follows.

A folder `MMM-Hello/` with `MMM-Hello.js`:

```js
Module.register("MMM-Hello", {
	defaults: { text: "Hello" },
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

and a `package.json` that says what it needs. The user approves it when adding the module; without this block it gets nothing.

```json
{"name": "mmm-hello", "version": "1.0.0", "license": "MIT", "flingport": {"permissions": ["state"], "hosts": ["api.example.com"]}}
```

| In `flingport` | Meaning |
|---|---|
| `permissions` | `state`, `keys`, `volume`, `launch`, `climate` (read), `climate.set` (change), `sleep` (the sleep timer). `tools`, `agent` and `dim` are only for FlingPort's own "TV tools", "Fling Agent" and "Dimming" cards |
| `hosts` | sites it connects to, over https only. No home network addresses |

The name in `Module.register` is the module's name and the name of its main file: letters, digits, `.`, `_`, `-`, up to 64.
MagicMirror²'s [module documentation](https://docs.magicmirror.builders/module-development/introduction.html) covers the rest.

What FlingPort keeps for each module, outside its folder:

| Field | Meaning |
|---|---|
| `v` | 1 |
| `module` | its name |
| `config` | the settings, as JSON |
| `height` | 0: as tall as the content; or 40 to 400 |
| `hosts`, `permissions` | what the user approved |
| `enabled` | on or off |

### `window.flingport`

It exists only in FlingPort, so check `if (window.flingport)`. Every call but `on` returns a Promise, which fails without the permission.

| Call | Permission | |
|---|---|---|
| `flingport.state()` | `state` | `{tv: {name, online}, app, title, playing, volume, lang, theme: {dark, accent}, motion}` |
| `(await flingport.state()).can` | `state` | What the chosen TV takes: `{keys: ["HOME", …], volume: true/false, launch: true/false/"page"}`; `"page"`: a video's page, not a site's front page. Hide what can't work. Missing with no TV, on the Mac and in older FlingPorts: then show everything. Holds only what the module's own permissions allow |
| `(await flingport.state()).sound` | `state` | The volume that is heard, as its own output counts it: `{level, max, muted: true/false/null, of}`; `of` names the TV behind a box. Missing when nobody tells the level: then show no number |
| `(await flingport.state()).tv.id` | `state` | A sign of the chosen TV, another one after a restart; two TVs may share a name. A command that began for one TV is refused with the code `"switched"` once another is chosen |
| `flingport.on("state", fn)` | `state` | `fn(state)` at each change |
| `flingport.key("HOME")` | `keys` | a remote key, at most 20 a second |
| `flingport.volume(25)` | `volume` | 0 to 100 |
| `flingport.launch("https://…")` | `launch` | opens a link on the TV |
| `flingport.store.get(key)`, `.set(key, value)` | none | the module's own storage, 64 KiB in all |
| `flingport.climate.get()` | `climate` | `{configured, sources: [{id, name, current, target, low, high, min, max, step, unit, humidity, mode, modes, canSet, readAt, error}]}` |
| `flingport.climate.set(id, {target})`, or `{low, high}`, or `{mode}` | `climate.set` | the new source |
| `flingport.climate.setup()` | `climate` | opens FlingPort's climate settings |
| `flingport.on("climate", fn)` | `climate` | `fn` gets the same as `climate.get()` |
| `flingport.sleep.get()` | `sleep` | `{until, fired}`: when the TV turns off (ms since 1970) or `null`; `fired` after the timer turned it off. FlingPort's own timer, the one in the panel's menu. Windows, Linux, macOS |
| `flingport.sleep.set(30)` | `sleep` | minutes, 1 to 600; 0 cancels. Gives the same as `sleep.get()` |
| `flingport.on("sleep", fn)` | `sleep` | `fn` gets the same as `sleep.get()` when the timer changes, from the menu too |

Take colours from `--color-text`, `--color-text-dimmed`, `--color-text-bright`, `--color-background` and `--color-accent`, so that
the card fits the dark and the light theme. It is 300 to 400 px wide. With `motion` false, do not animate.

### Try it in a browser

    python widgets/mm-runtime/mock/serve.py FOLDER_WITH_MODULES --hosts api.example.com

then open `http://127.0.0.1:8765/mock/cards.html?module=MMM-Hello`. More in [mm-runtime/README.md](mm-runtime/README.md).
