<p align="right"><a href="install-windows.md">🇬🇧 English</a> &nbsp;·&nbsp; <a href="install-windows.ru.md">🇷🇺 Русский</a></p>

# FlingPort for Windows and the browser extension — step-by-step install

← [Back to the README](../README.md)

FlingPort is an icon next to the clock that sends videos from your browser to the TV
(Chromecast / Google TV) and turns the PC into a remote: power, apps, d-pad, volume,
typing. It's a port, made with the authors' permission, of the macOS app
[Fling](https://github.com/tatianathevisionary/fling) by Damion Rashford and Tatiana.

Two parts:

1. **The FlingPort app** on the PC — it talks to the TV.
2. **The FlingPort extension** in the browser — tells the app which tab is open and adds a
   "cast" button to the browser. FlingPort works without it (clipboard links, remote), but then
   "Cast this tab" only knows about Firefox.

## Requirements

| | |
|---|---|
| Windows | 10 (1809 or newer) or 11, 64-bit. ARM laptops (Snapdragon) too, via Windows 11's x64 emulation |
| TV | Chromecast, Google TV, or a TV with Android TV / Google TV built in |
| Network | PC and TV on the **same** network (same router / Wi-Fi) |
| Rights | no administrator needed — installs for your user only |

## Part 1. The app

### Option A — ready-made build (easiest)

1. Download **`Flingport-Setup-….exe`** from [Releases](https://github.com/orfixe/flingport/releases).
   *Optional:* **verify your download** — every release has `SHA256SUMS.txt` signed with the
   FlingPort release key; [SECURITY.md](../SECURITY.md#is-my-copy-the-real-flingport) shows the two
   commands. Only files that pass this check are the real FlingPort.
2. Run it. **SmartScreen** may say "Windows protected your PC" — the setup isn't signed with a
   paid certificate. Click **More info → Run anyway**.
3. Pick the extras (desktop icon, start with Windows, *Install on TV* for `.apk` files, the `fling`
   command) and finish — FlingPort starts. It installs for your user only, no admin rights needed.
4. To remove it: *Settings → Apps → FlingPort → Uninstall*. Your settings stay in `%APPDATA%\Fling`.
   Some antivirus products are wary of unsigned apps; if Fling.exe or fling-guard.exe lands in
   quarantine, add `%LOCALAPPDATA%\Programs\Fling` to the exclusions.

No Python needed — everything is bundled, scrcpy for LIVE included. Next to FlingPort runs
**fling-guard**: it checks FlingPort's files against the signed list and lets only those programs
(and trusted system ones) run as FlingPort's helpers; see
[SECURITY.md](../SECURITY.md#what-protects-you-after-the-install-windows).

### Option B — from source

1. **Code → Download ZIP** (or `git clone https://github.com/orfixe/flingport.git`).
2. Double-click **`windows\install.cmd`**. It installs [uv](https://docs.astral.sh/uv/), a
   private Python 3.12, Qt, [catt](https://github.com/skorokithakis/catt) and Google's ADB
   (≈300 MB, 2–5 min) and starts FlingPort.

Everything lives in `%LOCALAPPDATA%\Fling`; settings in `%APPDATA%\Fling\fling.json`.
Update: run `install.cmd` again. Remove: `uninstall.cmd`.

### First start

1. **Windows Firewall** asks whether FlingPort (or Python) may use the network — tick
   **Private networks** → **Allow**. Without it FlingPort can't find the TV.
2. The FlingPort icon appears **bottom right, next to the clock** (click **^** if hidden and drag it
   onto the taskbar).
3. **Left-click** opens the panel, **right-click** the menu.
4. After ~10 s the TV's name shows at the bottom of the panel with a green dot.
5. **Pair the remote once:** "Pair" → type the 6-character code shown on the TV.
   For the real title and artwork of whatever plays on the TV, open **Connection… → Find and
   connect everything** and enable ADB as the window explains.
6. If adb or scrcpy is missing (a source install, or you prefer your own copy), open **Tools…**
   in the tray menu (or `fling tools`): it lists the copies found on the PC, lets you pick one
   and installs or updates them with a progress bar. Its **Catalog** tab installs free apps on the
   TV over ADB (VLC, Kodi, Jellyfin, Moonlight, LocalSend, Tailscale, Material Files, F-Droid) and
   FFmpeg on the PC, from official sources only, each file checked before it is installed.

## Part 2. The browser extension

A FlingPort button in the toolbar (cast, pause, seek, volume), "Cast … to TV" in the
right-click menu on links and videos, and **Alt+Shift+C**. If the page's video is already
playing, the TV resumes at the same spot. The TV remote stays in the FlingPort panel.

The extension comes **inside the app**. There is no separate zip on the GitHub release.
In FlingPort open **Install the extension…** (the panel, or Settings → Casting). The app
opens the browser and walks you through it. Files it uses: `%LOCALAPPDATA%\Programs\Fling\extension`
after the setup, `%LOCALAPPDATA%\Fling\extension` after a source install. The folder holds `chrome`
(for Chrome, Edge and the others) and the Firefox zip.

### Chrome, Edge, Brave, Opera, Vivaldi, Yandex

Prefer **Install the extension…**. If you finish by hand:

1. Open `chrome://extensions` (Edge: `edge://extensions`).
2. Turn on **Developer mode**.
3. **Load unpacked** → choose the **`extension\chrome`** folder.
4. Pin FlingPort via the puzzle icon 🧩. Click it: a green dot and your TV's name mean it works.

Keep the folder where it is — the browser loads the extension from it.

### Firefox

Until the extension is on addons.mozilla.org, regular Firefox loads it temporarily (until restart):
`about:debugging#/runtime/this-firefox` → **Load Temporary Add-on…** → `fling-firefox-…zip` in the
app's `extension` folder (not a download from the GitHub release).
Permanently: Firefox Developer Edition / Nightly with `xpinstall.signatures.required = false`,
then `about:addons` → ⚙ → **Install Add-on From File…**.

### Safari (Mac)

Safari is Mac-only, so its extension works with FlingPort running on that Mac
(`python3 desktop/fling_app.py`). Build with Xcode: `./extension/safari/build-safari.sh`, open
the resulting `extension/dist/safari-app/FlingPort.app` once, allow unsigned extensions in Safari's Develop menu, and enable
FlingPort in Safari → Settings → Extensions.

### Extension settings

- **Let FlingPort see which tab is open** — the address goes only to FlingPort on this computer
  (127.0.0.1). Private windows are never shared.
- **Pause the video here after casting.**
- **Notify when the video changes** — same switch as in the panel.
- **Remember recent casts** — the list under the FlingPort button; kept only in this browser.

## Everyday use

| What | How |
|---|---|
| Cast the tab | the extension's button, **Alt+Shift+C** in the browser, or **Win+Shift+C** anywhere (**Ctrl+Alt+Shift+C** if another app owns it — the panel shows which; change it in Settings → Casting) |
| Cast a link | copy it → "Cast copied link", or right-click the link → "Cast link to TV" |
| Pause / seek | Space, ← / → in the panel or the extension popup |
| Install an app on the TV | Android badge in the panel → *Install APK…*, or right-click an `.apk` in Explorer → *Install on TV (FlingPort)*. Needs ADB (*Connection…* → ADB) |
| TV arrows | the arrow keys or W A S D while the panel is open (the switch *Control from the keyboard*), the arrows in the panel, or scroll over the panel |
| Remote modes | under the app grid: Arrows, Mouse (click the pad: the mouse drives the TV's pointer; Alt or Esc gives it back), Numbers, Media |
| Favourite apps, scenes, sleep timer | pin apps per TV; the **…** menu in the remote has scenes, the sleep timer and Turn on / Turn off |
| Files, playlists, slideshows | drop files or folders on the panel, or *Send files…*: they play as a queue with shuffle / repeat; subtitles next to a video are found automatically |
| TV screen (LIVE) | **LIVE** at the top of the panel: the TV's screen, with the remote's named keys beside it; a click presses there, the right button is Back (scrcpy, needs ADB) |
| Apps for the TV | *Tools… → Catalog* (or `fling catalog`): install, update, open or remove VLC, Kodi, Jellyfin, Tailscale and more, from official sources |
| Away from home | remote access over Tailscale: *Settings → Remote access* and the **Via Tailscale** group in the TV chooser — see [Remote access over Tailscale](tailscale.md) |
| Settings, themes | *Menu* at the top of the panel or *Settings…* in the tray menu: 11 themes, accent colour, "As the system", remote and casting options, About |
| Next-video notifications | on by default (green bell); click "Notify when the video changes" to turn off (red bell) |
| Guide, compact view | *Menu* at the top of the panel. Compact view is a small panel: what plays, Back, Home, ⏪ ⏯ ⏩ ⏹, Power, the volume and one line with the TV, LIVE, *Menu* and the way back to the full view — labels show on hover |
| Language, light / dark | the globe (RU \| EN) and the moon (Auto \| Light \| Dark) at the bottom of the panel |
| Start with Windows | "Start at login" |
| Commands | `fling`, `fling setup`, `fling settings`, `fling about`, `fling tools`, `fling catalog`, `fling cast-tab`, `fling clip`, `fling screenshot`, `fling install-apk app.apk`, `fling send file…`, `fling play file/folder/playlist…`, `fling slideshow folder`, `fling next` / `fling prev`, `fling scene "Name"`, `fling sleep-timer 30`, `fling tv-on` / `fling tv-off`, `fling help`, `fling quit` |

## Troubleshooting

| Symptom | Fix |
|---|---|
| "No TV selected" | Same network? Allow FlingPort/Python on **Private** networks in Windows Firewall; set your network profile to **Private**. VPNs, guest Wi-Fi and router "client isolation" block discovery — add the TV by IP (**Select** in the panel footer → Add by IP) |
| Extension says the app isn't running | Start FlingPort. If port 47613 is taken, set `"bridge_port"` in `fling.json` and the same port in the extension settings |
| "Cast this tab" is grey | Use **Install the extension…** in FlingPort and open a video tab |
| Pause ignored on YouTube | Pair the remote — YouTube on the TV ignores Cast pause |
| Mic silent | Settings → Privacy & security → Microphone → allow desktop apps. On laptops with vendor audio effects (Realtek, Intel, AMD, Dolby) try turning noise suppression off in the vendor's app |
| Win+Shift+C does nothing | Another app (often vendor laptop utilities or GPU overlays) owns it; FlingPort falls back to Ctrl+Alt+Shift+C; pick another key in Settings → Casting |
| Black panel corners (Remote Desktop, VM, old graphics driver) | Usually detected automatically; otherwise add `"solid_panel": true` to `fling.json` |
| "ADB is not installed", LIVE doesn't start | Open **Tools…** in the tray menu and install adb / scrcpy, or pick a copy you already have |
| A TV added over Tailscale doesn't answer | Is Tailscale on and signed in on both the PC and the TV? The footer shows *via Tailscale · no connection* until it is back; see [Remote access over Tailscale](tailscale.md) |
| Antivirus removed Fling.exe or fling-guard.exe | Restore it and add an exclusion, or use Option B |
| Not sure the download is genuine | Check it as [SECURITY.md](../SECURITY.md#is-my-copy-the-real-flingport) explains; a file that fails the check is not FlingPort |

Log: `%LOCALAPPDATA%\Fling\logs\app.log` — attach the last lines when you report a problem.

## Updating and removing

- **Setup:** run the new `Flingport-Setup-….exe` over the old one; it closes FlingPort, updates it and
  keeps pairing and settings. To remove: *Settings → Apps → FlingPort → Uninstall*; to also forget
  pairing and settings, delete `%APPDATA%\Fling` and `%LOCALAPPDATA%\Fling`.
- **From source:** update with `git pull` and `windows\install.cmd`; remove with `windows\uninstall.cmd`.
- Remove the extension on the browser's extensions page.
- The TV keeps "Fling (Windows)" in its list of remotes; you can remove it in the TV's settings.

## Privacy

The remote and your files stay on your network. FlingPort goes to the internet for YouTube (titles,
artwork), for the sites of links you send, and for mini apps you add that have a service of their own
(“What's on” asks Wikipedia). Once a day it asks GitHub for a new version and, on Windows, downloads and installs it;
both are switches in Settings. Only when you ask, it downloads adb / scrcpy and the Catalog's apps from
their official publishers. Over Tailscale it only reads the Tailscale status and never changes its settings.
The extension sends the tab address only to FlingPort on the same computer.
No analytics, no accounts, no servers.
