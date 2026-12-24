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

<a id="smart-app-control"></a>
**"Smart App Control blocked…"** Some Windows 11 PCs have Smart App Control on. It blocks unsigned programs
it doesn't know, and it has no *Run anyway* and no exception for one program. What you can do:

- Leave it on and use FlingPort on the [phone](../README.md#android) or on another computer.
- Turn it off for the whole PC: *Windows Security → App & browser control → Smart App Control settings*.
  That weakens the protection against every other program too. Not every Windows 11 can turn it on
  again without a reinstall: older versions can't, up-to-date ones can.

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
   **Private networks** → **Allow**. Pressed Cancel? See
   [Files from the PC don't reach the TV](#windows-firewall).
2. The FlingPort icon appears **bottom right, next to the clock** (click **^** if hidden and drag it
   onto the taskbar).
3. **Left-click** opens the panel, **right-click** the menu.
4. After ~10 s the TV's name shows in the panel's last row with a green dot. If not, press **Find a TV** there.
5. **Pair the remote once:** "Connect" → type the 6-character code shown on the TV.
   For the real title and artwork of whatever plays on the TV, open **Connection…** (the icon of a TV with a plus in the
   panel's last row) and turn on debugging as step 3 explains.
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
It is optional. In FlingPort press **Install** in the panel's *Browser extension* card, or *Settings → Casting → Install the extension…*. The app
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
FlingPort asks once whether to let it in: press **Allow**.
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
- **Remember recent casts** — the list under the FlingPort button. FlingPort keeps it on this computer; nothing from private windows.

## Everyday use

| What | How |
|---|---|
| Cast the tab | the extension's button, **Alt+Shift+C** in the browser, or **Win+Shift+C** anywhere (**Ctrl+Alt+Shift+C** if another app owns it — the panel shows which; change it in Settings → Casting) |
| Cast a link | copy it → "Cast copied link", or right-click the link → "Cast link to TV" |
| Pause / seek | Space, **<** / **>** in the panel; Space, ← / → in the extension popup |
| Cast a file from Explorer | select files, right-click → *Send to* → *FlingPort - to the TV*; or switch on *An item in the file menu* in Settings → Casting, then right-click a video, a song or a picture → *Cast to TV with FlingPort* (in Windows 11 both are under *Show more options*) |
| Windows media controls | Settings → Casting → *Show the TV in Windows media controls*: what plays on the TV stands next to the Windows volume, and the media keys control it while it plays |
| Install an app on the TV | *Connection* in the panel's last row → *Install APK…*, or right-click an `.apk` in Explorer → *Install on TV (FlingPort)*. Needs ADB (step 3 there) |
| TV arrows | the arrow keys or W A S D while the panel is open (the switch *Control from the keyboard*), the arrows in the panel, or scroll over the panel |
| Another TV | click the TV's name in the panel's last row; **+** there adds one by its address |
| Panel without a mouse | **Tab** / **Shift+Tab** walk through its buttons, **Enter** presses, **← / →** move the volume, **Esc** leaves. Not with *Only the remote's keys*: Tab stays with the other program then |
| Remote modes | above the arrows: Arrows, Mouse (click the pad: the mouse drives the TV's pointer; Alt or Esc gives it back), Numbers, Media |
| Favourite apps, scenes, sleep timer | pin apps per TV; the *More* menu in the remote has scenes, the sleep timer, dimming and *Several TVs…*. *Power* turns the TV on and off |
| Files, playlists, slideshows | drop files or folders on the panel, or press *File to TV*: they play as a queue with shuffle / repeat; subtitles next to a video are found automatically. *File to TV → Library…*: your folders with films, series, music and photos |
| TV screen (LIVE) | **LIVE** at the top of the panel: the TV's screen, with the remote's named keys beside it; a click presses there, the right button is Back (scrcpy, needs ADB) |
| Apps for the TV | *Tools… → Catalog* (or `fling catalog`): install, update, open or remove VLC, Kodi, Jellyfin, Tailscale and more, from official sources |
| Away from home | remote access over Tailscale: *Settings → Remote access* and the **Via Tailscale** group in the TV chooser — see [Remote access over Tailscale](tailscale.md) |
| Settings, themes | *Settings* in the panel's last row, *Menu* at the top or *Settings* in the tray menu: 11 themes, accent colour, "As the system", remote and casting options, About |
| Next-video notifications | on by default; *Notify when the video changes* in the tray menu or Settings → Casting turns them off |
| Guide | *Menu → How to use* at the top of the panel |
| Mini, Standard, Studio | *Menu → App view*, or Settings → Appearance. Mini is a small panel: what plays, *File to TV* and *Link to TV* when nothing does, Back, Home, Power, the volume, *Control from the keyboard* and one line with the TV, LIVE, *Menu* and the way back to the full view. Studio is a wide window with everything side by side |
| Language | Settings → General |
| Light / dark | *Theme* in the panel's last row: Auto, Light or Dark |
| Start with Windows | *Start at login* in the tray menu |
| Commands | `fling`, `fling setup`, `fling settings`, `fling about`, `fling tools`, `fling catalog`, `fling cast-tab`, `fling clip`, `fling screenshot`, `fling install-apk app.apk`, `fling send file…`, `fling play file/folder/playlist…`, `fling slideshow folder`, `fling next` / `fling prev`, `fling scene "Name"`, `fling sleep-timer 30`, `fling tv-on` / `fling tv-off`, `fling help`, `fling quit` |

<a id="windows-firewall"></a>
## Files from the PC don't reach the TV

Windows asks about the network once. If you answered *Cancel*, or the account you use is not an administrator's, Windows
writes rules that keep FlingPort closed, and it does not ask again
([Microsoft](https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/rules)).
The remote and links work then, but the TV can't fetch photos, music and videos from the computer. FlingPort says so in the
panel and in *Settings → About → Network diagnostics*. To open the way:

1. Press **Open Windows Firewall** there. Or: *Start → Windows Security → Firewall & network protection → Allow an app
   through firewall*.
2. Press **Change settings**. Windows may ask for an administrator's password; FlingPort never does this by itself.
3. Tick **fling.exe** and the box beside it in the column FlingPort names: **Private** or **Public**. Then **OK**.
4. Send the file again.

There is no fling.exe in the list? Press *Allow another app…* and choose `%LOCALAPPDATA%\Programs\Fling\Fling.exe`. If your home
network is marked Public, make it Private: *Settings → Network & internet → your network*. *Block all incoming
connections* in the firewall must be off. On a work computer these rules may belong to the administrator.

## Troubleshooting

| Symptom | Fix |
|---|---|
| "No TV selected" | Same network? Allow FlingPort/Python on **Private** networks in [Windows Firewall](#windows-firewall); set your network profile to **Private**. VPNs, guest Wi-Fi and router "client isolation" block discovery — add the TV by its address (**Find a TV** in the panel's last row → **+**) |
| Extension says the app isn't running | Start FlingPort. A taken port is no problem: FlingPort takes the next free one and the extension finds it. If you once set a port by hand, it must be the same in `"bridge_port"` in `fling.json` and in the extension settings |
| The extension says FlingPort asks whether to let it in | Press **Allow** in FlingPort's question; closed it? *Settings → Casting → Ask about extensions again* |
| "Cast this tab" is grey | Install the extension (Part 2) and open a video tab |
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

No analytics, no accounts, no server of ours. What goes to the internet and when, what is kept on the PC and how to delete it:
[Privacy](../PRIVACY.md).
