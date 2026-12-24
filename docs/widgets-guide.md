# Make your own mini app

[Русский](widgets-guide.ru.md)

A mini app is a card in FlingPort's second window, beside the remote (it can also be dragged into the panel on macOS). Under the
hood it is a [MagicMirror²](https://github.com/MagicMirrorOrg/MagicMirror) module: one JavaScript file that draws some HTML. If you
can write a little JavaScript, you can make one in an evening. FlingPort is not connected with the MagicMirror² project.

This guide goes from an empty folder to a mini app installed in FlingPort, then covers what a mini app may do with the TV, how it
looks right in both themes, how it reaches the internet, and how to share it. The reference tables are in
[widgets/README.md](../widgets/README.md#make-your-own).

**Contents:** [1. The first mini app](#1-the-first-mini-app) · [2. Try it in a browser](#2-try-it-in-a-browser) ·
[3. Install it in FlingPort](#3-install-it-in-flingport) · [4. Settings](#4-settings) ·
[5. Talk to the TV](#5-talk-to-the-tv) · [6. The internet](#6-the-internet) · [7. Look right](#7-look-right) ·
[8. Keep data](#8-keep-data) · [9. A complete example](#9-a-complete-example) · [10. Limits](#10-limits) ·
[11. When something is wrong](#11-when-something-is-wrong) · [12. Share it](#12-share-it)

## 1. The first mini app

Make a folder whose name is the mini app's name, and in it a `.js` file of the same name. The name: letters, digits, `.`, `_`,
`-`, up to 64; MagicMirror² modules usually start with `MMM-`.

```
MMM-Hello/
├── MMM-Hello.js
└── package.json
```

`MMM-Hello.js`:

```js
Module.register("MMM-Hello", {
	// the settings and their values when the user has set nothing
	defaults: { text: "Hello from FlingPort" },

	// draws the card; called again after each this.updateDom()
	getDom () {
		const div = document.createElement("div");
		div.className = "bright medium";
		div.textContent = this.config.text;
		return div;
	}
});
```

The name in `Module.register("…")` must be exactly the folder's and the file's name, letters in the same case.

`package.json` says what the mini app needs. This one needs nothing:

```json
{"name": "mmm-hello", "version": "1.0.0", "license": "MIT", "flingport": {"permissions": [], "hosts": []}}
```

That is a working mini app.

## 2. Try it in a browser

You need Python 3 and this repository (`git clone https://github.com/orfixe/flingport`). Put your mini app's folder in any folder,
say `~/widgets/`, and run:

    python widgets/mm-runtime/mock/serve.py ~/widgets

Open <http://127.0.0.1:8765/mock/cards.html?module=MMM-Hello>: the card in the dark and the light theme side by side, 320 px wide,
as in FlingPort. A pretend TV answers the calls of section 5. Change the file and reload the page.

Useful additions to the address:

| | |
|---|---|
| `&lang=ru` | the language the card gets (`en` or `ru`) |
| `&config={"text":"Hi"}` | settings, as the user would type them |
| `&perms=state,keys` | only these permissions, to see how the mini app copes without the others |
| `&title=Some%20film` | what the pretend TV plays |

`--hosts api.example.com,cdn.example.com` lets the page reach those sites, as the user's approval would (section 6).

For screenshots without a window: `node widgets/mm-runtime/mock/check.mjs` (its first lines say how).

## 3. Install it in FlingPort

**Settings → Mini apps → Add a folder…** and choose `MMM-Hello`. Or zip it: the folder itself goes in the zip, the way GitHub's
**Code → Download ZIP** makes one:

- macOS: right-click the folder → **Compress "MMM-Hello"**, or `zip -r MMM-Hello.zip MMM-Hello`
- Windows: right-click the folder → **Send to → Compressed (zipped) folder**
- Linux: `zip -r MMM-Hello.zip MMM-Hello`

and **Add a zip…**. FlingPort shows what the mini app asks for (section 5 and 6); the user approves it. The card appears in the
second window. Adding a folder or zip with the same name again updates the mini app and keeps its settings.

The installed copy is separate from your folder: after a change, add it again.

## 4. Settings

`defaults` are the settings a mini app has before anyone changes them. In FlingPort, **Settings → Mini apps → Set up…** shows
a field for each number, text and yes / no (on Windows and Linux); **Mini app settings (JSON)** there opens all of them as JSON. The user's
values replace the defaults one by one:

```js
defaults: { text: "Hello", size: "medium", showClock: false }
```

```json
{"text": "Привет", "showClock": true}
```

gives `this.config.text === "Привет"`, `this.config.size === "medium"`, `this.config.showClock === true`.

Describe each setting in your README, with an example in JSON (double quotes, no comments, no comma after the last item): that is
what people paste. Settings are at most 64 KB.

## 5. Talk to the TV

`window.flingport` exists only in FlingPort (and in the browser test). Check it, so the module also runs in MagicMirror²:

```js
start () {
	this.tv = null;
	if (window.flingport) {
		flingport.state().then((s) => { this.tv = s; this.updateDom(); }).catch(() => {});
		flingport.on("state", (s) => { this.tv = s; this.updateDom(); });
	}
},
```

Each call needs a permission, listed in `package.json` and approved by the user when adding the mini app:

```json
{"flingport": {"permissions": ["state", "keys"]}}
```

| Permission | Lets the mini app | Call |
|---|---|---|
| `state` | see the TV's name, whether it answers, the app, the title, play / pause and the volume | `flingport.state()`, `flingport.on("state", fn)` |
| `keys` | press remote keys | `flingport.key("HOME")` |
| `volume` | set the volume | `flingport.volume(25)` (0 to 100) |
| `launch` | open a link on the TV | `flingport.launch("https://…")` |
| `climate` | see the room temperature from Home Assistant | `flingport.climate.get()`, `flingport.on("climate", fn)`, `flingport.climate.setup()` |
| `climate.set` | change the thermostat | `flingport.climate.set(id, {target: 21})` |
| `sleep` | turn the TV off on a timer: FlingPort's own sleep timer, the one in the panel's menu | `flingport.sleep.get()`, `flingport.sleep.set(30)` (minutes, 0 cancels), `flingport.on("sleep", fn)` |
| `tools` | only for "TV tools", the card that comes with FlingPort: a screenshot, the inputs, settings, optimising, a restart. FlingPort compares the module's files with its own, so another module that asks for it doesn't get it, whatever its name | — |
| `agent` | the same, only for "Fling Agent": the state of FlingPort's helper on the TV, free memory and storage, temperature and Wi-Fi, installing and starting it, clearing memory and cache | — |
| `dim` | the same, only for "Dimming": dimming the picture, and installing or starting Fling Agent for that | — |

Ask only for what the mini app uses: people read the list before they say yes. Without the permission the call's Promise fails.

`flingport.state()` gives:

```json
{"tv": {"name": "Living room", "online": true}, "app": "YouTube", "title": "Big Buck Bunny", "playing": true,
 "volume": 25, "lang": "en", "theme": {"dark": true, "accent": "#4a7dd6"}, "motion": true}
```

`app`, `title` and `volume` may be `null`. A mini app never sees addresses, logins or the list of installed apps.

Key names for `flingport.key`: `HOME`, `BACK`, `OK` (or `ENTER`), `UP`, `DOWN`, `LEFT`, `RIGHT`, `POWER`, `VOLUME_UP`,
`VOLUME_DOWN`, `MUTE`, `PLAY_PAUSE`, `STOP`, `NEXT`, `PREVIOUS`, `REWIND`, `FAST_FORWARD`, `INFO`, `GUIDE`, `CAPTIONS`, `SETTINGS`,
`INPUT`, `CHANNEL_UP`, `CHANNEL_DOWN`, `RED`, `GREEN`, `YELLOW`, `BLUE`, `0` to `9`. Android's names work too (`KEYCODE_HOME`,
`DPAD_UP`, `MEDIA_NEXT`).

How often: at most 20 keys, 10 volume changes and 100 calls in all a second; 2 links in 2 seconds. Over that, the call fails.

`launch` takes `https://` links to public sites only.

## 6. The internet

A mini app reaches only the sites in `hosts`, over https, and only the ones the user ticked:

```json
{"flingport": {"hosts": ["api.open-meteo.com"]}}
```

```js
async load () {
	const r = await fetch("https://api.open-meteo.com/v1/forecast?latitude=52.52&longitude=13.41&current=temperature_2m");
	this.temp = (await r.json()).current.temperature_2m;
	this.updateDom();
},
```

- Name each site exactly (`api.example.com`, not `*.example.com`). Addresses in the home network (`192.168.…`, `.local`) are
  never allowed.
- An `http://` address is tried over https.
- A request to a site not allowed is stopped; FlingPort shows "Wants to connect to …: Allow" in the mini app's ⋯ menu.
- No frames with other sites (`<iframe>`).
- Ask the server as seldom as the data changes, and stop while the panel is closed (section 7, `suspend`). Mind the site's terms
  and its keys: a key in the settings is visible to whoever has the mini app.

## 7. Look right

The card is 300 to 400 px wide; its height follows the content (or the user sets 40 to 400 px). FlingPort passes the panel's
theme to the card. Take colours from these CSS variables, not fixed values, and the card fits the dark and the light theme and
the accent colour:

| Variable | For |
|---|---|
| `--color-text` | ordinary text |
| `--color-text-bright` | headings, the main number |
| `--color-text-dimmed` | notes, units, times |
| `--color-background` | the card |
| `--color-accent` | buttons, highlights |

MagicMirror²'s classes `bright`, `dimmed`, `small`, `medium`, `large`, `xsmall` work too. Put your styles in a `.css` file and
name it:

```js
getStyles () { return ["MMM-Hello.css"]; },
```

```css
.hello-button { background: var(--color-accent); color: #fff; border: 0; border-radius: 8px; padding: 4px 12px; }
```

Libraries already there, by name, no download: `moment.js`, `moment-timezone.js`, `nunjucks.js`, `suncalc.js`, `croner.js`,
`font-awesome.css` (`<i class="fa fa-tv"></i>`), `weather-icons.css`, `weather-icons-wind.css`:

```js
getScripts () { return ["moment.js"]; },
```

**Motion.** If `state.motion` is `false` (the user turned animations off, or the system's Reduce motion), do not animate.
CSS transitions are stopped for you; your own JavaScript animation you stop yourself.

**Language.** `state.lang` is `"en"` or `"ru"`. Or use MagicMirror²'s `getTranslations()` and `this.translate("KEY")`.

**The panel opens and closes.** FlingPort calls `suspend()` when it closes and `resume()` when it opens: stop and start timers
there.

```js
suspend () { clearInterval(this.timer); },
resume () { this.load(); this.timer = setInterval(() => this.load(), 10 * 60 * 1000); },
```

## 8. Keep data

`flingport.store` keeps small things between launches, separately for each mini app, 64 KB in all:

```js
await flingport.store.set("last", {count: 3});
const last = await flingport.store.get("last");      // null if nothing is kept
```

It needs no permission. Do not keep secrets there.

## 9. A complete example

A mini app that shows what plays and has three buttons. `MMM-NowPlaying/MMM-NowPlaying.js`:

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
			box.innerHTML = '<div class="dimmed small">The TV is not answering</div>';
			return box;
		}
		const title = document.createElement("div");
		title.className = "bright np-title";
		title.textContent = tv.title || tv.app || "Nothing plays";
		box.appendChild(title);
		if (this.config.showVolume && tv.volume !== null) {
			const vol = document.createElement("div");
			vol.className = "dimmed xsmall";
			vol.textContent = "Volume " + tv.volume;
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

Try it: `python widgets/mm-runtime/mock/serve.py ~/widgets`, then
<http://127.0.0.1:8765/mock/cards.html?module=MMM-NowPlaying>.

## 10. Limits

- A zip of at most 5 MB, unpacked at most 20 MB and 200 files, one module per zip.
- `node_helper.js` (MagicMirror²'s server part) is never run, and npm packages are not installed. Put the libraries you need in
  the mini app's folder as plain `.js` files, or use the ones of section 7.
- One module per card: modules that arrange other modules (pages, carousels) do nothing here.
- Notifications between modules (`sendNotification`) reach nobody: each mini app is alone on its page.
- No links or shortcuts inside the folder or zip, no files outside it.

## 11. When something is wrong

| You see | Look at |
|---|---|
| "This is not a MagicMirror² module" | the name in `Module.register` and the `.js` file's name: the same, letters in the same case |
| The card stays empty | the browser test (section 2) and its console: your browser's developer tools (F12 or ⌥⌘I) |
| A call fails with "permission not granted" | the permission is in `package.json`; add the mini app again, and FlingPort asks for the new permission |
| Data does not load | the site is in `hosts` and ticked; the mini app's ⋯ menu shows "Wants to connect to …" |
| "The mini app hung and was stopped" | a loop that never ends, or work done all at once: split it, use timers |
| "Needs a MagicMirror server part" | the module has a `node_helper.js`: the part it does there must move into the browser, or it cannot work |

## 12. Share it

- Put it on GitHub with a licence (MIT is the usual one), a README with its settings in JSON and a screenshot. Then it installs
  with **Code → Download ZIP** and **Add a zip…**.
- Say in the README which permissions and sites it asks for, and why.
- A module that also works in MagicMirror² can go on the [module list](https://modules.magicmirror.builders/) (FlingPort's
  **Find modules…** button opens it).
- If you think it should come with FlingPort, open an issue in [orfixe/flingport](https://github.com/orfixe/flingport/issues)
  with a link.
