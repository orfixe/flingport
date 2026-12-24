# The runtime for MagicMirror² modules

Plain JavaScript, no build step, the same files on every platform. One page shows one module, loaded without changes.
The code in `runtime/` is partly MagicMirror²'s own (2.38.0, MIT). FlingPort is not connected with the MagicMirror² project.

**Copy into the app:** `index.html`, `runtime/`, `vendor/`, `licenses/` (about 1.2 MB, 0.5 MB packed). `mock/` is for development only.

## What native code does

Each mini app gets its own origin that serves only `/index.html`, `/runtime/…`, `/vendor/…` and `/modules/<name>/…`, with
correct MIME types (`text/javascript`, `text/css`, `application/json`, `image/svg+xml`, `font/woff2`, `font/woff`).
The module's main file is `/modules/<name>/<name>.js`, where `<name>` is the name in its `Module.register` call (case-sensitive).
A file that is not there answers 404.

### Content-Security-Policy

`mock/serve.py`, function `policy()`, builds it. `'unsafe-eval'` is needed by nunjucks templates, `'unsafe-inline'` by the
modules' own styles and handlers; both run inside the mini app's private origin. Approved hosts are added as `https://host` to
script, style, img, font, media and connect. `upgrade-insecure-requests` lets modules with an old `http://` address work
over https. Frames stay closed even for approved hosts: a web view may inject the bridge into frames too. With a custom scheme, check that `'self'` matches it in that web view; else name the scheme.

### Bridge

Inject before the page's scripts run (the runtime waits up to 5 s for it):

    __flingportCall(method, jsonArgs) -> Promise<json>     both are JSON strings; reject the promise to report an error

| method | arguments | result |
|---|---|---|
| `boot` | `{}` | `{module, config, lang: any language code of the app ("de", "ar"…), theme: {dark, accent: "#rrggbb"}, motion, height}`; `height` 0 = fit the content |
| `resize` | `{height}` | nothing. CSS px, not limited: native code clamps to 40..400. Not sent when `boot.height` is set |
| `blocked` | `{host}` | nothing. Optional: the policy stopped a request to `host`. Any module can send it, so only show it, never allow it unasked |
| `state` | `{}` | section B of the contract |
| `key` | `{key: "HOME"}` | |
| `volume` | `{level: 0..100}` | |
| `launch` | `{url}` | |
| `store.get` | `{key}` | the value, or `null` |
| `store.set` | `{key, value}` | `value` is any JSON |
| `climate.get` | `{}` | `{configured, sources}`, section D |
| `climate.set` | `{id, target}` or `{id, low, high}` or `{id, mode}` | the new source |
| `climate.setup` | `{}` | |
| `sleep.get` | `{}` | `{until, fired}`: `until` is when the TV turns off, in ms since 1970, or `null` with no timer; `fired` is `true` after the last timer turned the TV off, until a new timer is set or cancelled |
| `sleep.set` | `{minutes: 1..600}`, `{minutes: 0}` cancels | as `sleep.get`, after the change |
| `tools.get` | `{}` | `{actions, online}`: which of `screenshot`, `input`, `settings`, `optimize`, `reboot`, `connect` the chosen TV has now, and whether it answers |
| `tools.run` | `{action}`, nothing else | `null` when done; rejects with `unavailable` for an action that `tools.get` does not list. Two calls at once at most, then a limit |

`sleep.*` is the app's own sleep timer, the one its menu sets: native code keeps it (a page is unloaded soon after the panel
closes) and there is one for the app, so the menu and every mini app show the same time. Both methods need the `sleep`
permission. A platform without the timer rejects them as any unknown method.

`tools.*` is for the app's own "TV tools" card. The `tools` permission counts only while the module's files are, byte for byte,
those that come with the app; the name of a package proves nothing. The page can only name an action from the fixed list.
Windows and Linux.

`state` may have `can`, `{keys, volume, launch}`: what the chosen TV takes, and `told: true` when another card says already
that the TV is away. Without `can` every key is shown.
`sound`, `{level, max, muted, of}`, is the volume as its output counts it; no `sound` and no `volume`: no number is shown.
`tv.id` tells two TVs of one name apart. After another TV is chosen, `key`, `volume`, `launch`, `sleep.set`, `tools.run`
and `agent.*` meant for the last one reject with `"switched"`, and so do its answers still on their way.
`agent.dim` needs `dim` (the "Dimming" card), which may also run `connect`, `install` and `start`.
`agent.hours` needs `dim` too: `{}` asks the TV again, any of `{on, level, from, to}` changes dimming by the hour, which Fling
Agent 10 keeps on the TV. `from` and `to` are minutes of the TV's day. How it is comes with `agent`: `hours`, `{on, level, from,
to, skew}`, `skew` the minutes its clock is ahead (0: under four); no `hours`: the agent there can't, show nothing. Refused:
`"overlay"`, `"noway"`, `"bad_hours"` (`from` equals `to`).

`boot` and `resize` need no permission. An unknown method rejects. Modules can call the bridge directly, so every check is native.

Native code calls `window.__flingportEvent(name, json)`, with `json` a JSON string, if the function exists yet:

| event | data | to whom |
|---|---|---|
| `theme` | `{theme, motion, lang}` | every mini app, when the theme or the Animations setting changes |
| `visible` | `{visible: true/false}` | every mini app, when the panel opens or closes; calls the module's `resume()` / `suspend()` |
| `state` | as `state` | only with the `state` permission |
| `climate` | as `climate.get` | only with the `climate` permission |
| `sleep` | as `sleep.get` | only with the `sleep` permission, when the timer is set, changed, cancelled or has fired, whoever did it |
| `tools` | as `tools.get` | only the app's own "TV tools" card, when another TV is chosen or what this one can do changes |

A change of language, config or approved hosts: reload the page.

## What the runtime does with a module

- MagicMirror²'s `Module`, `MM`, `Log`, `Translator`, `config`, `moment` and so on, as modules expect them. The module is at position `top_center`.
- `getScripts` / `getStyles` names served from `vendor/`: moment.js, moment-timezone.js (about ten years of data), nunjucks.js,
  suncalc.js, croner.js, font-awesome.css (with the version 4 names), weather-icons.css, weather-icons-wind.css.
- `Class` and `performWebRequest`, which MagicMirror² dropped after 2.33 and older modules use.
- `sendSocketNotification` goes nowhere and is logged once per name: `node_helper.js` never runs.
- Colours come through `--color-text`, `--color-text-dimmed`, `--color-text-bright`, `--color-background` (and `--color-accent`).
  A module that writes its text in a fixed white gets a dark card in the light theme too.
- A module wider than the card is scaled down, to half size at most. One taller than the card scrolls.
- With motion off, fades are skipped and CSS animations and transitions end at once. A module's own JavaScript animation cannot be
  stopped from outside; one written for FlingPort looks at `flingport.state()`.
- Left out: `custom.css`, animate.css effects, Roboto, the other modules a module may want to talk to.

## Trying a module in a browser

    python mock/serve.py FOLDER_WITH_MODULES --hosts api.example.com
    http://127.0.0.1:8765/mock/cards.html?module=MMM-Name&lang=en&config={"a":1}

`node mock/check.mjs` does the same without a window and saves screenshots; its first lines say how.

## Vendor files

Unchanged files from the npm packages. Licence texts are in `licenses/`.

| Package | Version | Licence |
|---|---|---|
| moment | 2.31.0 | MIT |
| moment-timezone | 0.6.4 | MIT |
| nunjucks | 3.2.4 | BSD-2-Clause |
| croner | 10.0.1 | MIT |
| suncalc | 1.9.0 (2.x is only an ES module) | BSD-2-Clause |
| Font Awesome Free | 7.3.1 | fonts OFL-1.1, CSS MIT |
| Weather Icons | 2.1.0 | font OFL-1.1, CSS MIT |
| MagicMirror² parts in `runtime/` | 2.38.0, commit f138f5b690ceab6450f55c852ac81d268363f563; `legacy.js` 2.33.0, commit b0c592401953662b74da6984fd5d87acd158376f | MIT |
