# Architecture

## Overview

Four programs share one design and the same TV protocols:

- **Desktop** — `desktop/fling_app.py`, one PyQt6 app for Windows and Linux.
  OS differences live in `desktop/fling_platform.py`. The Bluetooth remote
  (`linux/bt_remote.py`) is a separate process and only runs on Linux.
  Casting uses `catt`; the TV remote uses `androidtvremote2`; YouTube Lounge
  uses `pyytlounge`; now-playing uses the `adb` CLI.
- **Browser extension** — `extension/src`, one source built for Chrome, Firefox
  and Safari. It talks only to the desktop app, on `127.0.0.1`.
- **Android** — `android/src/app/fling/*.java`, plain Java, its own clients for
  every protocol, no third-party libraries.
- **macOS** — `macos/Sources`, the original Fling in Swift with this port's changes: its own remote
  client, `catt` for casting and the `adb` program ([protocols-mac.md](protocols-mac.md)).

## Desktop app (Linux and Windows)

`desktop/fling_app.py` is one PyQt6 program for both systems. It never calls an OS tool
directly: paths, subprocesses (no console windows on Windows), process checks, notifications,
autostart (KDE autostart file / `HKCU\…\Run`), the system-wide shortcut (KDE kglobalaccel from
`install.sh` / `RegisterHotKey` on a private thread), the microphone (`parecord`/`pw-record` /
`sounddevice` with resampling to 8 kHz mono) and the Pictures folder live in
`desktop/fling_platform.py`. The Bluetooth remote is Linux-only and hidden on Windows.

| | Linux | Windows |
|---|---|---|
| Settings | `~/.config/fling.json` | `%APPDATA%\Fling\fling.json` |
| Pairing, venv, adb | `~/.local/share/fling/` | `%LOCALAPPDATA%\Fling\` |
| Log | `~/.cache/fling/app.log` | `%LOCALAPPDATA%\Fling\logs\app.log` |

Larger features live in their own modules; `fling_app.py` only calls into them through small hooks:

| Module | Role |
|---|---|
| `fling_settings.py` | Settings window (Appearance, General, Remote, Casting, About) |
| `fling_themes.py` | Theme presets and accents; "As the system" follows the system's light / dark and accent colour |
| `fling_devices.py` | TV chooser window: discovery, cards, add by IP |
| `fling_tailscale.py` | Remote access over Tailscale: tailnet TVs (read-only `tailscale status`), keep-alive, Settings page |
| `fling_remote.py` | Remote modes, favourite apps, scenes, sleep timer, system-wide keys |
| `fling_scenes.py` | Running a scene: a time limit and a plain reason per step, cancel, start at a time of day |
| `fling_groups.py` | Several TVs at once: volume, mute, pause, off, each on its own thread with its own result |
| `fling_transfer.py` | Settings file for another computer (no keys): checked values, preview, a copy first, the way back |
| `fling_smallfit.py` | Windows on a small screen or at a large scaling: rows that wrap, pages that scroll down, lists of pages as icons, line breaks for Thai |
| `fling_media.py` | Formats, queues, playlists, slideshows, subtitles, resume and recent casts |
| `fling_library.py` | The Library window: the person's folders, search, series, continue watching, covers from the disk |
| `fling_tools.py` | Registry of outside tools (adb, scrcpy): detection, choice in `tools.json`, verified install |
| **Connections** | |
| `fling_probes.py` | Which TVs answer: the batch of checks, two misses in a row before "not responding", its statistics. No Qt |
| `fling_finder.py` | The search for TVs, without Qt: who searches, what is on the list, when it is over |
| `fling_nettv.py` | LG webOS, Roku, Philips, Panasonic, Kodi and DLNA remotes; connections past a VPN by the home network card |
| `fling_nettv_brands.py` | Vizio, Sony Bravia and Hisense VIDAA protocol text (not offered yet) |
| `fling_samsung.py` | Smart View: the Samsung remote, Miracast mirroring, DLNA; the hub that picks the remote for each TV |
| `fling_cast_client.py` | Cast transport shared by the panel and the `--catt` helper process, which loads no interface |
| `fling_fastkeys.py` | Fast keys over ADB: one long-lived control-only scrcpy session per TV |
| `fling_typing.py` | Typing into the TV's own text field |
| `fling_keys.py` | The key vault: what lets FlingPort into each TV |
| `fling_keyfile.py` | The `*.flingkeys` file, the same format on every platform |
| `fling_gateway.py` | This computer as a gateway to the TVs at home, over Tailscale |
| **The TV** | |
| `fling_tvagent.py`, `fling_agentui.py` | Fling Agent on the TV: installing it, its state and problems; what is said of it, with Install, Update and Remove |
| `fling_tvaudio.py` | The TV's own volume: of a TV behind an Android TV box, and of a TV chosen itself |
| `fling_cec.py` | HDMI-CEC settings of a box |
| `fling_keepawake.py` | A box reachable while it sleeps; Wake-on-LAN |
| `fling_tvicons.py` | Names and icons of the TV's apps |
| `fling_tvtweaks.py` | TV cleanup: ad and telemetry preinstalls off and back on |
| `fling_live.py`, `fling_live_youtube.py` | LIVE: the codec and scrcpy flags; the YouTube companion |
| **The program itself** | |
| `fling_conf.py` | `fling.json` that is damaged, empty, held or read-only: the copy of the last start (`fling.json.bak`), values of the wrong kind left out |
| `fling_instance.py` | Hands a command to the FlingPort that is already running, before any interface is loaded |
| `fling_actions.py` | Actions other programs may bind to their keys |
| `fling_update.py` | Updates |
| `fling_ytdlp.py` | yt-dlp between releases: signature check, import from memory, one step back; plain words for its errors |
| `fling_report.py` | The report for the developer |
| `fling_portalkeys.py` | Linux: system-wide keys through the XDG portal |
| `fling_mpris.py` | Linux: what plays on the TV in the desktop's media controls (MPRIS); on the bus only while something plays |
| **Windows and looks** | |
| `fling_layout.py`, `fling_mini.py`, `fling_side.py`, `fling_deck.py`, `fling_browsercard.py`, `fling_cardmenu.py`, `fling_tvapps.py`, `fling_notice.py`, `fling_offers.py`, `fling_wifiadb.py`, `fling_keepask.py`, `fling_pin.py`, `fling_volkeys.py` | The panel's layout, the compact view, the second window, what it offers around the mini apps, the Browser card, the cards' one menu, the list of the TV's apps, messages at the top, the order of the panel's quiet offers, the question before Wireless debugging is switched on, the question before a TV's network sleep is turned off, the pinned remote, the volume keys |
| `fling_studio.py` | The app view (Mini, Standard, Studio) and the Studio window, which borrows the panel's own widgets |
| `fling_reflow.py` | Settings pages that fit their width: rows and grids stack when the words are long |
| `fling_nowcard.py` | The "another video plays" notice |
| `fling_smtc.py` | Windows: what plays on the TV in the system's media controls (WinRT through ctypes) |
| `fling_firewall.py` | Windows: whether Windows Firewall keeps the TV from the files we serve. Reads the rules, never writes them |
| `fling_explorer.py` | Windows: "Cast to TV with FlingPort" in Explorer's menu |
| `fling_access.py` | Tab through the panel's controls, names for a screen reader |
| `fling_keys_ui.py`, `fling_climate_ui.py`, `fling_welcome.py` | Settings → Keys, the Climate window, the first run |
| `fling_help.py`, `fling_help_shots.py` | The built-in guide and its pictures |
| `fling_motion.py`, `fling_iconfit.py`, `fling_flags.py`, `fling_trayicon.py` | Whether anything moves; icon sizes; flags; the icon by the clock on Windows (`tools/tray_check.py` looks at the real one) |
| `fling_langs.py`, `fling_i18n_packs.py` | Interface languages and their packs (`desktop/i18n/*.json`) |
| `fling_catalog.py` | The Catalog of extra modules |
| **Mini apps** | |
| `fling_widgets.py`, `fling_widgetui.py` | What a mini app is and may do (no Qt); its cards and settings page |
| `fling_webview2.py`, `fling_widgetqt.py` | The web view: WebView2 on Windows, WebEngine on Linux |
| `fling_widgetnet.py` | The proxy every request of a mini app goes through |
| `fling_widgetdrag.py`, `fling_widgetplaces.py` | Cards dragged into the panel, and where they stand |
| `fling_climate.py` | Home Assistant: temperature and thermostats |

On Windows, `fling-guard.exe` (Rust, `guard/`) starts with FlingPort, checks the install against
`fling.manifest` signed with the release key, and keeps FlingPort's child processes to listed or
trusted files; see [SECURITY.md](../SECURITY.md).

## Media: files, queues, slideshows

`desktop/fling_media.py` decides what can be cast and how; `fling_app.py` only calls into it.

- **Formats.** Played as they are: mp4, m4v, mov, webm, mkv; mp3, m4a, aac, flac, wav, ogg, opus;
  jpg, png, gif, bmp. Re-encoded to JPEG first: webp, tiff, heic/avif (when Qt can read them)
  and photos larger than 4K. Chromecast can't play avi, wmv, flv, mpg, ts and similar: a single
  such file is copied to the TV over ADB and opened in the TV's own player.
- **Queue.** Several files, a folder (natural order, three levels deep, up to 1000 files) or an
  m3u / m3u8 / pls playlist play one after another, with shuffle and repeat (all / one).
  Each item is one lasting `catt cast` process: catt serves a local file over HTTP only while
  the TV plays it, `-b` keeps it alive for web links. When the process ends, the media status
  pushed over the in-process Cast link says why the TV went idle: `FINISHED` moves to the next
  item, anything else (stopped on the TV, another app took over) pauses the queue.
- **Slideshow.** Pictures change every N seconds (3–60, 7 by default); play/pause pauses the timer.
- **Subtitles.** `film.srt`, `film.ru.srt`, `Subs/film.srt` next to a video are found
  automatically (the interface language wins) or chosen in the *More* menu. They are converted to
  UTF-8 WebVTT first: catt reads SRT only as UTF-8 or Latin-1 (Windows-1251 subtitles turned
  into mojibake) and can't read ASS/SSA.
- **Start position.** A browser's position, then `?t=` / `#t=` in the link (YouTube, Twitch,
  Vimeo, media fragments), then the remembered position: for anything 10 minutes or longer
  FlingPort remembers where it was stopped (`positions` in `fling.json`, 150 entries) and forgets
  it once watched to the end.
- **Recent.** The last 25 casts (links, files, folders, playlists, slideshows) are in
  *File to TV* in the panel and the tray menu.
- **Library.** `fling_library.py` lists the folders the person adds (`library.folders` in `fling.json`) and never
  writes to them. One worker thread per drive looks through them while the window is open; closing it stops
  the scan. Every folder is listed again each time (FAT and network drives don't report a changed folder
  reliably), only folders with other files are parsed again. The result is `library.json` in the data folder; it
  can be deleted. Watched-to-the-end marks are `seen` in `fling.json` (1000 entries), next to `positions`.
- **Speed.** 0.5×–2× for media in the Default Media Receiver (`SET_PLAYBACK_RATE`).
- **Safety.** Only `http(s)` links come from outside. Network paths (`\\server\share`,
  `//server/share`, `file://host/…`) are refused before any file call, also inside playlists
  and dropped folders, because touching them sends the Windows login hash to that server.

## Browser bridge

`desktop/fling_bridge.py` serves `http://127.0.0.1:47613` (`"bridge_port"` in `fling.json`,
`"bridge": false` turns it off) on a background thread; every request is executed on the Qt
thread and answered with a JSON snapshot of the state.

- `GET /v1/status` — device, devices, now playing, volume (`cast_volume`: whether the Cast slider
  applies), remote state (`ready`, `paired`, the package of the app on the TV), the remote's app chips `tv_apps [{name, pkg}]` (this TV's favourites), last error.
  For the extension (`desktop/fling_browser.py`): `browser_api`, `device.online` and `device.why` (`no_network`,
  `other_network`, `vpn`, `off`: `fling_nettv.why_silent`), and `queue {items, index, count, phase}`, which is
  `null` when the TV isn't a Cast one.
- `GET /v1/recent` — the recent casts of `fling_media`. A local file goes by its name; its path is never sent.
- `POST /v1/tab` — the extension reports the active tab `{url, title, browser, media}` on tab
  switches, page loads, window focus and once a minute; a report older than 3 minutes counts
  as "browser closed" and FlingPort falls back to Firefox's session store.
- `POST /v1/action` — `cast {url, title, start, media_src}`, `play_pause`, `seek {seconds}`,
  `stop`, `next`, `prev`, `volume {level}`, `key {key}`, `launch {pkg, app}`, `text {text}`, `wake`,
  `select_device {ip}`, `rescan`, `refresh`, `open_panel`, `open_setup`, `pair_remote`, `notify_track {on}`;
  `queue_add {url, title, start, …}` (starts at once when nothing plays: `"started": true`), `queue_play {id}`,
  `queue_move {id, by}`, `queue_remove {id}`, `queue_clear`, `recast {id}`, `recent_clear`. `cast` and `queue_add`
  take `private: true`: neither the recent list nor the resume position is written.

The queue is the one in `fling_media.py`. A link cast on its own isn't in it, so adding something behind
such a link makes the link its first item, and `fling_browser.Queue` watches the TV until it is over.

Only browser extensions and local tools get in: the Host header must be the loopback address
(DNS rebinding), an Origin, if present, must be `chrome-extension://`, `moz-extension://` or
`safari-web-extension://`, and POSTs need the custom `X-Fling: 1` header, which forces a CORS
preflight that web origins are refused. What a page loads without an Origin (an image, a script, a frame) is
refused by the browser's `Sec-Fetch-*` headers. Bodies are at most 64 KB; addresses are web ones only, so a file
of this computer can't be named; a request answered "busy" is not carried out later.

Which extension it is, `fling_extgate.py` decides. The browser puts the extension's ID in the Origin of every POST.
FlingPort asks once about each ID it doesn't know ("Don't allow" is the default
button) and refuses it until then; the unpacked Chrome/Edge extension it came with is known by the ID Chrome makes from its
folder. A GET carries no ID, so the extension reads `/v1/status` and `/v1/recent` with POST; a browser's GET is answered only for
an older allowed extension, until the newer one has been here once (a refused one gets a `200` of `/v1/status` with
`"code": "not_allowed"`, the reason in `error` and nothing about the TV: its popup calls any other refusal "isn't running"), and `/v1/ping` then says no more than that FlingPort is here.
There is no token: any program of this user can send the same commands.

An extension that may change headers (`declarativeNetRequest`) can rewrite its own Origin and take `Sec-Fetch-*` away. So
`fling_peer.py` asks the system which process holds the other end: a browser's request without the browser's marks is
refused, and so is one from another account signed in on the computer, `/v1/ping` included, so that each account's
extension finds its own FlingPort. After three questions not answered with "Allow" FlingPort asks no more until the next start or
"Ask about extensions again". **Not stopped:** an extension that writes the ID of an allowed one into its Origin. That needs a
secret between the extension and FlingPort. The 17th connection takes the place of the one that has been silent longest.

The extension (`extension/src`) is Manifest V3: a service worker in Chrome/Edge, an event page
in Firefox and Safari. When it casts, it injects a small probe into the page (`activeTab`) to read
the main `<video>`/`<audio>` position and its `http(s)` source, so the TV can resume at the same
spot and play streams yt-dlp doesn't know. The popup lists the page's players when there are several.

`browser_api` (`API` in `fling_browser.py`, `BROWSER_API` in `background.js` and `popup.js`) says which of the two is
older. Raise all three together when the extension can't work without something new; a new optional ability
goes into `features` instead. After an update of FlingPort an unpacked extension has its new popup at once and
its old background until it is restarted: the popup asks the background for its number and offers the restart.

## Linux app

| Component | Role |
|---|---|
| `State` | All app state (`QObject`). Blocking I/O runs on a `ThreadPoolExecutor` with 4 workers; results come back to the Qt thread through a `Bridge` signal. |
| `Panel` | Frameless `Qt.Popup` window, 340 px wide, placed above the tray. Wheel / touchpad scrolling over it drives the TV d-pad. |
| `Tray` | `QSystemTrayIcon` and its context menu. A 2-second timer refreshes while the panel is open or something is casting. |
| `SetupWindow` | The **Connect TV** window: find, remote pairing, ADB, YouTube, Bluetooth. |
| `ATV` | Android TV Remote session (`androidtvremote2`) on an asyncio loop in a background thread. |
| `Lounge` | YouTube Lounge client (`pyytlounge`) on the same asyncio loop. |

The app runs under XWayland (`QT_QPA_PLATFORM=xcb`) so the popup can be placed
next to the tray; the scale factor comes from `[Xwayland] Scale` in `~/.config/kwinrc`,
and KWin blur is requested with the `_KDE_NET_WM_BLUR_BEHIND_REGION` property.

A `QLocalServer` in `/run/user/<uid>/fling-panel` (without that folder: `~/.local/share/fling/`) keeps one instance; `fling <command>` forwards
`show`, `toggle`, `cast-tab`, `clip`, `setup`, `screenshot` and `quit` to it.

The current Firefox tab is read from `sessionstore-backups/recovery.jsonlz4`
(a `mozLz40` header followed by an LZ4 block).

## Bluetooth remote service

`bt_remote.py` (system `python3`, `dbus-python`, GLib) registers a BlueZ GATT
application with a HID service `0x1812` — report 1 is a keyboard, report 2 a
consumer control — and a Battery service `0x180F`. It advertises as
**FlingPort Remote** (appearance `0x0180`) and is discoverable only during a
180-second pairing window; the desktop's own Bluetooth agent confirms pairing.
Key presses are sent to the TV as notifications on the HID report characteristics.

It is controlled over `$XDG_RUNTIME_DIR/fling-bt.sock`:
`key <name>`, `text <ascii>`, `pair [seconds]`, `status`.

## Android app

| Class | Role |
|---|---|
| `MainActivity` | UI and state. Cast status every 1.5 s; ADB now-playing every 3 s, backing off to 30 s while ADB is off or waiting for approval. |
| `Ui` | Custom views and Path-drawn icons. |
| `Atv` | Android TV Remote v2: pairing and session. |
| `Tls` | Self-signed RSA-2048 client certificate (minimal DER encoder); TLS sockets that accept the TV's self-signed certificate. |
| `Cast` | Cast v2 client. |
| `Discovery` | `NsdManager` discovery of `_googlecast._tcp`, holding a `MulticastLock`. |
| `Adb` | ADB-over-TCP client (now-playing, screenshots). |
| `Proto` | Minimal protobuf encoder / decoder. |
| `L` | English / Russian strings. |
| `PauseTile` | Quick Settings tile. |
| `MediaServer` | LAN HTTP server (per-run token, byte ranges) for photos, videos and music shared from the phone. |
| `CastService` | Foreground service: playback notification, MediaSession, TV volume from the phone's keys. |
| `SleepTimer` | Alarm receiver that turns the TV off if it is still on. |
| `SettingsActivity` | Theme, accent (Material You on Android 12+), notification and volume-key switches, language, updates. |

## Fling Agent on the TV

`android/tvagent` (package `app.fling.tv`): a service without network access, with one page on the TV
(Settings → Apps → Fling Agent → Open, or its notification; no icon among the apps). FlingPort talks to it only
over ADB; its two abstract sockets let in the shell, root and the system.

- `fling-agent`: one JSON object per line. The agent says `hello` first (`features`, `perm`); requests carry an `id`:
  `ping`, `now`, `launch`, `volume`, `health`, `info`, `dim`, `dim_hours`, `sub`. After `sub` it says when the app in front, what
  plays, the volume, the screen or the installed apps change. The protocol only grows: ask `features`, not the version.
- Dimming by the hour (`dim_hours`: `on`, `level` 1–80, `from` and `to` in minutes of the TV's day) is the agent's own:
  it works with the computer and the phone off. A level set by hand stays until the next `from` or `to`. One timer, for
  that moment, only while the screen is on. Rules: `tvagent/Hours.java`, checked by `test/AgentHours.java`.
- `fling-cursor`: the exact cursor for LIVE (`M x y`, `H`, `P`).
- `content://app.fling.tv.state/health`: the state and the problems as rows.

At most 8 clients per socket, 16 KB per line and 30 requests a second (more wait). Nobody subscribed: it only checks
the TV every 10 minutes. Without the agent every platform falls back to shell commands.

Its APK (`android/assets/tv-agent.apk`) is signed with the release key and committed; `tvagent/build.sh` says what
to raise when it changes. Its words in other languages: `tvagent/i18n/xx.json`, by the English phrase. An older agent on a TV is updated in place when its ADB comes up (`pm install -r`: its
permissions stay); it is taken off first only when Android says it is signed with another key. On Android one try per
TV and version, not while something plays; the button in the TV window stays.

## Now playing

Sources, highest priority first:

1. **YouTube Lounge** (Linux, if linked) — exact video and position in the YouTube app.
2. **ADB media session** — title, artist, state and position of whatever app is playing.
3. **Cast status** — what a Cast sender reported.

Native YouTube on Google TV often leaves a *frozen* Cast session behind
(`BUFFERING`, position 0, old artwork) and ignores Cast pause. FlingPort treats that
session as stale: its artwork and title are hidden, play / pause is sent as remote
key 85 and seeking as keys 89 / 90 (about 10 s per press).

When a source has a title but no artwork, the first YouTube search result for that
title supplies the thumbnail and duration (cached per title).

## Files

| Path | Contents |
|---|---|
| `~/.config/fling.json` | Found devices, chosen device, YouTube link, language |
| `~/.local/share/fling/keys/vault.json` | Remote certificates, Samsung tokens, LG keys, one record per TV (`fling_keys.py`) |
| `~/.local/share/fling/keys/adb/` | ADB keys for FlingPort's own adb server |
| `~/.local/share/fling/atv/<ip>/` | Remote pairings of versions before the vault; copied, no longer used |
| `~/.local/share/fling/venv/` | Python environment created by `install.sh` |
| `~/.cache/fling/app.log`, `bt.log` | Logs |
| `~/Pictures/Fling/` | TV screenshots |
| Android app storage | Client certificates, ADB key, preferences |
