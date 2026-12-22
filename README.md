<p align="center">
  <a href="https://boosty.to/orfixe"><img src="https://img.shields.io/badge/Support%20on-Boosty-F15F2C?style=for-the-badge&logo=boosty&logoColor=white" alt="Support on Boosty"></a>
  <br><sub>FlingPort is free. If it helps you, support its development on <a href="https://boosty.to/orfixe">Boosty</a>.</sub>
</p>

<p align="right">
  <b>English</b> &nbsp;·&nbsp; <a href="README.ru.md">Русский</a>
</p>

<p align="center">
  <img src="docs/screenshots/logo.png" width="96" alt="FlingPort logo">
</p>

<h1 align="center">FlingPort</h1>

<p align="center">
  <b>FlingPort turns your computer and phone into a remote for your TV.</b><br>
  Pause and change the volume without reaching for the remote, type on a real keyboard, send a video from the browser or a file from your disk to the TV.<br>
  Free, no sign-up, no data collected: everything goes over your home network, straight to the TV.<br>
  Windows, Linux, macOS, Android. Works with Chromecast, Google TV, Android TV, Samsung, LG, Roku, Philips and Panasonic.<br>
  <sub>A port of <a href="https://github.com/tatianathevisionary/fling">Fling</a>, made with its authors' permission. Called <i>Fling</i> until version 0.8.8.</sub>
</p>

<p align="center">
  <a href="https://github.com/orfixe/flingport/releases/latest"><img src="https://img.shields.io/github/v/release/orfixe/flingport?sort=semver&label=release" alt="Latest release"></a>
  <a href="#download"><img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white" alt="Windows 10 | 11"></a>
  <a href="#download"><img src="https://img.shields.io/badge/Linux-KDE%20Plasma-1D99F3?logo=kde&logoColor=white" alt="Linux KDE Plasma"></a>
  <a href="#download"><img src="https://img.shields.io/badge/macOS-14%2B-000000?logo=apple&logoColor=white" alt="macOS 14+"></a>
  <a href="#download"><img src="https://img.shields.io/badge/Android-8%2B-3DDC84?logo=android&logoColor=white" alt="Android 8+"></a>
  <a href="#browser-extension"><img src="https://img.shields.io/badge/extension-Chrome%20%7C%20Edge%20%7C%20Firefox%20%7C%20Safari-4285F4?logo=googlechrome&logoColor=white" alt="Browser extension"></a>
  <a href="https://github.com/orfixe/flingport/actions/workflows/tests.yml"><img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Forfixe%2Fflingport%2Fbadges%2Ftests.json" alt="Tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/orfixe/flingport?color=lightgrey" alt="License: MIT"></a>
  <img src="https://komarev.com/ghpvc/?username=orfixe-fling-port&label=views&color=8a63d2&style=flat" alt="Views">
</p>

<p align="center">
  <img src="docs/screenshots/hero.gif" width="100%" alt="FlingPort on Windows, macOS, Android and Linux (KDE Plasma), in each theme">
</p>

<p align="center">
  <img src="docs/screenshots/windows.gif" width="100%" alt="The remote is the main window; a second window with casting and your mini apps opens beside it, and a button in the remote's top row opens or hides it">
</p>

<p align="center">
  <img src="docs/screenshots/extension.gif" width="100%" alt="The browser extension: Install from the FlingPort panel, then cast any tab">
</p>

<p align="center">
  <img src="docs/screenshots/controls.gif" width="100%" alt="The PC panel and the phone: arrows, mouse, numbers, media, touchpad, one per task">
</p>

> [!WARNING]
> **FlingPort is in development.** Things change between releases. LIVE, the ADB console, scenes,
> queues and the Tools window are the least finished. Something doesn't work? Open an
> [issue](https://github.com/orfixe/flingport/issues).

> [!NOTE]
> **Authorship.** Fling for macOS was written by **[Damion Rashford](https://github.com/damionrashford)**
> and published by **[Tatiana](https://github.com/tatianathevisionary)**. The idea, design, wording, app
> catalog and protocol work are theirs. Fling is open under the Boost Software License 1.0, and this port
> is made with the authors' permission. The Windows, Linux, Android and browser versions were written
> from scratch in Python/Qt, Java and JavaScript. The macOS version is Fling itself, in Swift, with this
> port's changes. Details are in [CREDITS.md](CREDITS.md).

## What it is

FlingPort sits in the tray, the menu bar, or on the phone. It talks to the TV on your home network.

- **Sends video to the TV:** a browser tab, a link, files, playlists. Sent with the extension, it
  continues from where you were.
- **Replaces the remote:** power, arrows, volume, apps, typing, voice search.
- **Shows what is playing:** title, artwork and time. Needs ADB or YouTube linked on the TV.
- **Shows the TV's screen** on your computer or phone, with mouse and keyboard (LIVE, needs ADB).
- **Works away from home** over Tailscale. Nothing to install on the TV while a home computer runs FlingPort.
- **Shows whether the TV answers:** a green or red dot on the tray or menu bar icon.

The computer or phone must be on the same network as the TV. To control the TV away from home, see
[Tailscale](docs/tailscale.md).

## Download

Pick the file for your system on the **[latest release](https://github.com/orfixe/flingport/releases/latest)**
page. Each release has a signed list of checksums, `SHA256SUMS.txt`:
[how to check a file](SECURITY.md#is-my-copy-the-real-flingport).

The browser extension comes inside the apps. There is no separate extension zip on the release page.

| System | Needs | File |
|---|---|---|
| <img src="docs/screenshots/os/windows.svg" width="14" alt=""> **Windows** | 10 (1809+) or 11, 64-bit. On ARM, Windows 11 | [`Flingport-Setup-<version>.exe`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="docs/screenshots/os/linux.svg" width="14" alt=""> **Linux** | x86-64. KDE Plasma is the desktop that was checked | [`Flingport-Setup-<version>-linux.run`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="docs/screenshots/os/apple.svg" width="14" alt=""> **macOS** | 14 or newer, Intel and Apple Silicon | [`Flingport-<version>-mac.zip`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="docs/screenshots/os/android.svg" width="14" alt=""> **Android** | 8.0 or newer | [`Flingport.apk`](https://github.com/orfixe/flingport/releases/latest/download/Flingport.apk) |

The release page has three more files, and you don't need to open them: `Flingport.app.zip` is the Mac
app for the install from Terminal, `SHA256SUMS.txt` and `SHA256SUMS.txt.minisig` are the signed checksums.

### Windows

Download **`Flingport-Setup-<version>.exe`** and run it. FlingPort installs for your user only and needs no
admin rights. Python, Qt, catt, yt-dlp and scrcpy are included. To remove it, use *Settings → Apps*.

SmartScreen may warn about an unknown app, because the setup has no paid Windows certificate. Press *More
info → Run anyway*. You can [check the file](SECURITY.md#is-my-copy-the-real-flingport) first. Once
installed, `fling-guard` checks FlingPort's files against the signed list.

Step by step: [Windows guide](docs/install-windows.md).

### Linux

1. Download **`Flingport-Setup-<version>-linux.run`**. [Check the file](SECURITY.md#is-my-copy-the-real-flingport) if you like.
2. Run `bash Flingport-Setup-*-linux.run` in a terminal. Or allow running it in the file's properties
   (*Permissions → Is executable*) and double-click it.
3. Start **FlingPort** from the app menu. The icon appears in the system tray.

FlingPort installs into `~/.local` for your user only, without root. The **Meta+Shift+C** shortcut works
after you log in again. The installer takes missing programs from their official sources: PyQt6 and lz4 from
PyPI, adb from Google, scrcpy from GitHub, [uv](https://docs.astral.sh/uv/) and catt from their projects.

On Debian/Ubuntu, Arch, Fedora and openSUSE it first offers to install missing system packages and asks for
your password. You can say no or run it with `--no-system`: these packages are only needed for KDE
notifications and the Bluetooth remote.

GNOME shows tray icons only with the AppIndicator extension. Without it FlingPort keeps its panel open as
a window, and Esc quits FlingPort. On ARM (for example a Raspberry Pi) take adb from the system's packages:
Google's adb is built for x86-64 only.

- Update: run a newer `.run`.
- Remove: `bash Flingport-Setup-*-linux.run --uninstall`.
- Unpack only: `--extract DIR`.
- Without a desktop (a server, a NAS, a Raspberry Pi): the terminal remote for Chromecast / Google TV is a
  container image, `docker run -it --rm --network host ghcr.io/orfixe/flingport`. One command instead of the
  remote: add `cast <URL>`, `pause`, `volume 30`. `-e FLING_DEVICE="Living room"` chooses the TV by name.

### macOS

1. Download `Flingport-<version>-mac.zip` and open “FlingPort Installer”.
2. macOS blocks it, because the app has no Apple Developer ID. Press **Done**, then open *System Settings →
   Privacy & Security* and press **Open Anyway** at the bottom.
3. Press **Install**. The FlingPort icon appears in the menu bar.

The installer installs the app that comes in the same archive, and only if the files match the signed
`SHA256SUMS.txt`. With Homebrew: `brew install --cask orfixe/tap/flingport`. It also updates and removes FlingPort. Installing from Terminal is described in
[macos/README.md](macos/README.md#install-on-a-mac-with-terminal).

### Android

Download [`Flingport.apk`](https://github.com/orfixe/flingport/releases/latest/download/Flingport.apk) to the
phone, open it and allow installing from that source. Google Play Services are not needed.

## Quick start

1. **Install FlingPort** from the file for your system. If the Windows firewall asks, allow **Private
   networks**, otherwise FlingPort can't find the TV.
2. **Open the panel** from the tray icon, the menu bar, or the app on the phone. When the TV appears,
   press *Pair* and type the 6-character code from the TV screen. You do this once.
3. **Use the remote, or send a video.** Open the video in the browser and press **Win+Shift+C** on
   Windows, **Meta+Shift+C** on KDE, or **Alt+Shift+C** in a browser with the extension.

LIVE, TV screenshots and exact details of what is playing also need ADB: *Connection…* → *Find and
connect everything*. The steps are in [Connecting the TV](#connecting-the-tv).

## Features

<table>
  <tr>
    <td align="center" colspan="3"><img src="docs/screenshots/panel-en.png" width="684" alt="The panel with the remote and its second window"><br><sub>The remote, and a second window beside it: casting, files, mini apps</sub></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="docs/screenshots/tv-chooser-en.png" alt="The TV chooser with TVs on Tailscale"><br><sub>Device list: TVs, boxes and players at home and on Tailscale</sub></td>
    <td align="center" colspan="2"><img width="342" src="docs/screenshots/catalog-en.png" alt="Tools: the Catalog of official TV apps"><br><sub>Catalog: official TV apps, verified before install</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><img src="docs/screenshots/settings-en.png" width="560" alt="Settings: themes with a live preview"><br><sub>Settings: 11 themes with a live preview</sub></td>
    <td align="center"><img src="docs/screenshots/extension-popup-en.png" alt="The browser extension popup"><br><sub>The browser extension</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><img src="docs/screenshots/settings-remote-en.png" width="560" alt="Settings: Remote"><br><sub>Settings → Remote: the TV behind a box, keys and permissions</sub></td>
    <td align="center"><img src="docs/screenshots/android-en.png" alt="FlingPort for Android"><br><sub>Android</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><img src="docs/screenshots/settings-access-en.png" width="560" alt="Settings: Remote access with the step-by-step check"><br><sub>Settings → Remote access: three modes and a checklist that ticks itself</sub></td>
    <td align="center"><img src="docs/screenshots/tray-menu-en.png" width="260" alt="The tray icon's menu with the quick keys on top"><br><sub>The tray icon's menu: power, pause and mute on top</sub></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="docs/screenshots/mac-panel-en.png" width="316" alt="FlingPort for macOS: the menu bar panel with the remote"><br><sub>macOS: the menu bar panel</sub></td>
    <td align="center" colspan="2"><img src="docs/screenshots/mac-key-styles-en-light.png" width="560" alt="The remote in each of the seven key styles"><br><sub>Seven key styles (Settings → Panel layout → Keys)</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="3"><img src="docs/screenshots/mac-keyboard-en.gif" width="306" alt="A key of the Mac goes down, rises to the TV, and the TV answers: arrows move, Return opens, Space pauses, − and + change the volume, Delete goes back"><br><sub>macOS: the TV from the Mac's keyboard while the panel is open (“?” beside the arrow keys and WASD)</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="3"><img src="docs/screenshots/mac-shortcuts-en.png" width="560" alt="macOS Settings → Shortcuts: the Mac's media keys can control the TV"><br><sub>macOS Settings → Shortcuts: the Mac's media and volume keys can control the TV (off by default)</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="3"><img src="docs/screenshots/guide-en.png" width="760" alt="The “How to use” window: topics on the left, a picture of the panel with numbers, and the lines that explain them"><br><sub>“How to use”: pictures of the real windows, numbered</sub></td>
  </tr>
</table>

### Remote
- Power, arrows, volume, apps, voice search through the microphone.
- Arrows, Mouse, Numbers and Media modes. The mouse wheel and swipes work as arrows.
- Typing in any language, with your eyes on the TV: when the TV opens a text field, the PC's typing field opens by itself and every letter appears on the TV as you type it, in the keyboard the TV already has. Enter is the TV's Enter. What is typed on the TV itself shows on the computer and the phone.
- App tiles with the icons from the TV itself. Each TV has its own set: you can pin, reorder and rename tiles.
- Scenes and a sleep timer.
- Panel layout: three presets, block order, tiles per row and key size. Seven key looks (Tonal, Filled, Outline, Ghost, Raised, Glass, High contrast) in three shapes, and the whole interface scaled from 85 to 200 %.
- One volume slider that is gentle with the room: a click beside the knob moves it by 5 %, louder goes up in steps, quieter at once.
- Power, pause and mute are also in the tray icon's menu.
- On Linux the laptop can act as a Bluetooth remote if the network remote isn't paired.
- *Settings → Keys*: the list of paired TVs, and moving the keys to another computer in a
  password-protected file.

### Casting
- A browser tab, or a link from the clipboard, the share sheet or the right-click menu.
- Sent with the extension, the video continues from where you were. Timestamps in YouTube, Twitch and Vimeo links are kept.
- Works with most sites that [yt-dlp](https://github.com/yt-dlp/yt-dlp) supports.
- Queues, m3u and pls playlists, photo slideshows, subtitles next to the video.
- Photos, videos and music from the phone.
- A notification when the next video starts on the TV.

### LIVE: the TV's screen
- The TV's screen with mouse and keyboard control, through scrcpy. It opens in the panel on Windows, in a
  separate window on Linux and macOS, and in the app on Android.
- TV screenshots and APK installs over ADB.
- *Tools* finds, installs and updates adb and scrcpy.
- *Catalog* installs TV apps from their official sources: VLC, Kodi, Jellyfin, Moonlight, Tailscale and others.

### Samsung and Miracast (Smart View)
- The network remote, apps and DLNA for Samsung TVs.
- Screen mirroring over Miracast, including Wi‑Fi Direct without a shared network.
  See [docs/smart-view.md](docs/smart-view.md).

### LG, Roku, Philips, Panasonic
- LG webOS, Roku TVs and boxes, Philips without Android TV (JointSpace) and Panasonic Viera: keys,
  typing, apps, sending files and power.
- **The code is there, but it has not been tried on real TVs of these brands yet.** If you have one, tell
  us in [Issues](https://github.com/orfixe/flingport/issues) what works and what doesn't.

### Android TV box on a TV
- One slider for the TV's volume, and the box's own level beside it when the box is quieter than its top:
  *Even out* lowers the TV once and raises the box. Many TVs don't let a box change their volume over
  HDMI‑CEC, so FlingPort talks to the TV over the network. Samsung, LG, Philips, Panasonic, Roku and TVs
  with UPnP are supported.
- *Optimise TV* switches off the maker's ad and tracking apps. They are not removed, and *Restore all*
  switches them back on. See [docs/tv-cleanup.md](docs/tv-cleanup.md).

### Away from home (Tailscale)
- **Through this computer:** Tailscale runs on the home computer and the phone; the TV needs nothing installed.
- **Directly to the TV:** Tailscale runs on the TV itself.
- **Home only:** no remote access.

The mode is chosen in *Settings → Remote access*, which also shows the steps still to do. Other VPNs work
too: ZeroTier, NetBird, WireGuard. See [docs/tailscale.md](docs/tailscale.md).

### Windows and appearance
- On the computer the main panel holds the remote; casting, files and mini apps are in a second window
  beside it. The *Casting* button at the top of the panel hides that window.
- Mini apps beside the remote (on the computer and the Mac, *Settings → Mini apps*). Twelve are cards with one
  or two large keys: Now on TV, Break, Sleep timer (Windows and Linux), Volume, Mute, Channels, TV Home, Back,
  Input, Play / Pause, Volume ± and Info. There are also quick keys, climate, “What's on”, favourites, Wi-Fi for guests (on the Mac)
  and [MagicMirror²](widgets/README.md) modules.
- On the Mac: remotes for the desktop and Notification Center — three widgets, small to large.
- On Android: remotes for the home screen — nine widgets with a few large keys and a dot for whether the TV answers.
- 11 themes on the computer, Material You on Android.
- English and Russian interface. 22 more languages are partly machine-translated: on Windows and Linux from an eighth to a quarter of the texts (the panel, the menus, the first steps), on Android about a hundred common words, on the Mac the welcome and the language row. The rest stays in English, and the translation may be inaccurate. Arabic text is shown, and the layout stays left to right.
- A “How to use” guide with pictures of the windows: the “?” button in the panel.

<details>
<summary><b>Full feature matrix</b></summary>

| | Windows | Linux (KDE) | macOS | Android | Browser extension |
|---|:---:|:---:|:---:|:---:|:---:|
| Tray/panel UI modelled on the original Fling popover | ✓ | ✓ | ✓ menu bar | ✓ | ✓ popup |
| Cast the current browser tab | ✓ **Win+Shift+C** | ✓ **Meta+Shift+C** | ✓ **⌃⌥⌘C** | — | ✓ **Alt+Shift+C** |
| Resume on the TV where the page's video is | ✓ ¹ | ✓ ¹ | ✓ ¹ | — | ✓ |
| Cast a link: clipboard / share sheet / right-click menu | ✓ | ✓ | ✓ clipboard | ✓ | ✓ |
| Play / pause, ±30 s, volume, stop | ✓ | ✓ | ✓ | ✓ | ✓ |
| **Real now-playing** (title, artist, artwork, time) via ADB | ✓ | ✓ | ✓ | ✓ | ✓ |
| Notification when the TV moves to the next video / track (can be turned off) | ✓ | ✓ | ✓ | — | — |
| YouTube "Link with TV code" (live video + position) | ✓ | ✓ | — | ✓ | — |
| TV remote: power, app launcher, d-pad, volume, typing | ✓ | ✓ | ✓ | ✓ | — ⁸ |
| Voice search through the microphone | ✓ | ✓ | ✓ | voice typing: the phone recognises the speech and types it on the TV | — |
| Laptop as a **Bluetooth LE remote** (HID over GATT) | — ² | ✓ | — | — | — |
| One-click **Connect TV** window | ✓ | ✓ | ✓ *first run* | ✓ *First steps* | — |
| Scroll / swipe anywhere = d-pad | ✓ | ✓ | ✓ | ✓ | — ⁸ |
| Phone volume keys, Quick Settings tile | — | — | — | ✓ | — |
| Remote modes (mouse, numbers, media keys), favourite apps, scenes | ✓ | ✓ | ✓ | touchpad, mouse, own keys, app tiles | favourite apps |
| Sleep timer for the TV | ✓ | ✓ | ✓ | ✓ | — |
| Queue, playlists (m3u / pls), photo slideshow, subtitles, resume | ✓ | ✓ | ✓ | queue ³ | — |
| Cast photos, videos and music from the phone (Share → Cast to TV) | — | — | — | ✓ | — |
| Playback notification with lock-screen controls | — | — | — | ✓ | — |
| Settings with themes and a live preview | ✓ 11 themes | ✓ 11 themes | ✓ follows the system | ✓ incl. Material You | ✓ options |
| **LIVE** — the TV's screen with mouse and keyboard (scrcpy) | ✓ in the panel | ✓ scrcpy window | ✓ scrcpy window | ✓ ⁴ | — |
| Remote access over **Tailscale** (remote, ADB, LIVE away from home) | ✓ | ✓ | ✓ | ✓ | — |
| **This computer as a gateway** to the TV over Tailscale (no Tailscale on the TV) | ✓ | ✓ | ✓ | uses it | — |
| **Quick keys** in the tray icon's menu (power, pause, mute) | ✓ | ✓ | ✓ | — | — |
| **Arrange the panel**: presets, block order, tiles per row, key size | ✓ | ✓ | ✓ | ✓ | — |
| **LG webOS, Roku, Philips, Panasonic** over their network remotes ⁶ | ✓ | ✓ | ✓ | ✓ | — |
| **Smart View**: Samsung TVs (remote, apps, DLNA) and Miracast mirroring, incl. Wi‑Fi Direct | ✓ ⁵ | ✓ mirroring via GNOME Network Displays ⁵ | ✓ Samsung; mirroring is the system's AirPlay | ✓ Samsung; mirroring via the system Cast screen ⁵ | — |
| Android TV box on a TV: the TV's and the box's volume | ✓ | ✓ | ✓ | ✓ | — |
| **Optimise TV**: switch off the maker's ad / telemetry apps | ✓ | ✓ | ✓ | ✓ | — |
| First run: welcome, choose the TV, pair if needed, a 3-step tour of the panel (skippable) | ✓ | ✓ | ✓ | ✓ language + tips | — |
| **Tools** window: find, install and update adb / scrcpy | ✓ | ✓ | ✓ via Homebrew | — | — |
| **Catalog**: official TV apps, checked before install | ✓ | ✓ | ✓ | — | — |
| Signed releases, guard against foreign processes | ✓ | — | ✓ | — | — |
| English / Russian UI | ✓ | ✓ | ✓ | ✓ | ✓ |
| 22 more languages, partly machine-translated (the rest in English) | ✓ part of the texts | ✓ part of the texts | ✓ the welcome only | ✓ common words | — |
| TV screenshot over ADB (saved to Pictures/Fling) | ✓ | ✓ | ✓ | ✓ | — |
| Install an APK on the TV over ADB (pick a file, or right-click it in Explorer) | ✓ | ✓ | ✓ pick a file, drop it, or “Open With” in Finder | ✓ pick files on the phone | — |
| The TV's apps: list, stop, disable, uninstall, save the APK | — | — | — | ✓ | — |
| Gamepad on the phone screen for games on the TV (over ADB) | — | — | — | ✓ | — |
| Infrared remote on phones with an IR emitter ⁷ | — | — | — | ✓ | — |
| Mini apps beside the remote: quick keys, climate, favourites, MagicMirror² modules; drag one into the panel | ✓ | ✓ | ✓ | — | — |
| **Wi-Fi for guests**: a QR code of a saved network | — | — | ✓ | — | — |
| **Home-screen remotes**: nine widgets on Android, three on the Mac's desktop; a dot for whether the TV answers | — | — | ✓ | ✓ | — |
| Touch Bar strip | — | — | ✓ | — | — |

<sub>¹ when the extension casts the tab. ² Windows doesn't let apps act as a Bluetooth keyboard / remote.
³ several shared files play one after another. ⁴ since 0.4.1, not yet tested on many devices.
⁵ since 0.5.0; see [docs/smart-view.md](docs/smart-view.md). Mirroring over Wi‑Fi Direct was tested on a
Samsung hotel TV; the Samsung network remote and DLNA were tested against a protocol simulator, not a real TV yet.
⁶ since 0.7.9. ⁷ not yet tried on a phone with an IR emitter.
⁸ since 0.13.2 the remote is in the FlingPort panel only, so the extension never takes the keyboard or the mouse wheel.</sub>

</details>

## Compatibility

| | Supported | Tested on |
|---|---|---|
| **Windows** | 10 (1809+) and 11, 64-bit. ARM computers need Windows 11 | Windows 11 with Edge and Chrome |
| **Linux** | x86-64. Made for KDE Plasma; other desktops with a system tray should work (the global shortcut and blur are KDE-specific). GNOME needs the AppIndicator extension for the tray icon. On ARM, take adb from the system's packages | Kubuntu 26.04, CachyOS (Plasma 6, Wayland) |
| **macOS** | 14 or newer, Intel and Apple Silicon | a MacBook with a Mi Box; not yet with Samsung, LG or Roku |
| **Android** | 8.0+ | Android 17 |
| **Browsers** | Chrome, Edge, Brave, Opera, Vivaldi, Yandex; Firefox 128+; Safari 17+ | Edge, Chrome (Firefox and Safari not yet) |
| **TVs** | Chromecast, Google TV, Android TV; Samsung (Smart View); LG webOS, Roku, Philips, Panasonic Viera; Miracast screens | a Google TV box in a Samsung TV |

## Browser extension

Works in Chrome, Edge, Brave, Opera, Vivaldi, Yandex Browser and Firefox; the Safari build hasn't been
tested yet. The FlingPort app must be installed. The extension comes inside the app; install it from
the app's `extension` folder.

- A *Cast this tab* button, or *Resume on TV* from the same point if the video is already playing.
- What is playing, pause, seek and volume. The remote stays in the FlingPort panel, so the extension never takes the keyboard or the mouse wheel.
- The video goes to the TV with the audio track you chose, in any language.
- Sending a link, video or page from the right-click menu.
- **Alt+Shift+C** and shortcuts you can assign yourself.

With the extension FlingPort knows which tab is open, so *Cast this tab* in the panel and the system-wide
shortcut work with any of these browsers. The extension talks only to FlingPort on the same computer
(`http://127.0.0.1:47613`); web pages are refused.

| Browser | Install |
|---|---|
| Chrome, Edge, Brave, Opera, Vivaldi, Yandex | Windows and Linux: **Install the extension…** in FlingPort (on Windows it loads the extension into Chrome or Edge for you; elsewhere it opens the folder and shows the steps). By hand: `chrome://extensions` → Developer mode → **Load unpacked** → the `extension\chrome` folder of the installed app (Windows: `%LOCALAPPDATA%\Programs\Fling\extension\chrome`; Linux: `~/.local/share/fling/extension/chrome`; macOS: *Settings → Casting → Show extension folder*) |
| Firefox | `about:debugging` → **Load Temporary Add-on** → the Firefox zip that the installed app keeps in its `extension` folder (macOS: `manifest.json` in its `firefox` folder). A permanent install needs Developer Edition until it's on AMO |
| Safari (Mac) | `extension/safari/build-safari.sh` on a Mac with Xcode; needs FlingPort (the macOS build or `desktop/fling_app.py`) running on that Mac (not tested yet) |

Details: [Windows guide → Part 2](docs/install-windows.md#part-2-the-browser-extension).

## Questions and problems

### Connecting the TV

Open **Connection…** in the panel or the tray menu and press **Find and connect everything**.
Each step shows its state: ✓ done, ⏳ working, ! something to do on the TV, ✗ failed.

1. **Find TV on local network** — mDNS/Cast discovery; pick a device if you have several.
2. **TV remote (network)** — the TV shows a 6-character code; type it or click the on-screen
   0–9 / A–F keys (a Russian keyboard layout is translated automatically).
3. **ADB** — the TV asks *"Allow debugging?"*: choose **Always allow**. If ADB is off:
   *Settings → System → About → tap "Android TV OS build" 7×*, then
   *Settings → System → Developer options → USB debugging + Wireless debugging*.
   If the TV shows a pairing port and code, enter them in the window (`adb pair`).
4. **YouTube on the TV** *(optional)* — *YouTube → Settings → Link with TV code*, enter the 12 digits.
5. **Bluetooth remote** *(backup, Linux)* — on the TV: *Settings → Remotes & Accessories → Pair accessory →
   "FlingPort Remote"*. KDE asks you to confirm pairing.

### Usage

- **The panel** opens with a click on the tray icon. Space pauses, ←/→ seek by 30 s, Ctrl+. stops, Esc closes.
- **Browser tab:** with the [extension](#browser-extension) FlingPort takes the open tab. Without it this
  works only in Firefox: FlingPort reads the tab from the session file. To have it updated faster, set
  `browser.sessionstore.interval` to `2000` in `about:config`. You can hide the hint about the extension and
  bring it back in *Settings → General → Casting browser tabs*.
- **Files and folders:** drop them on the panel or use *Send files…*. Subtitles next
  to a video are picked up automatically.
- **Scenes, the sleep timer, Turn on and Turn off** are in the **…** menu.
- **Android:** in YouTube, a browser or the gallery press Share and choose FlingPort. The phone's volume
  keys control the TV while the app is open. You can add a *Pause on TV* tile to Quick Settings.

What can be sent:

- YouTube: the video opens in the YouTube app on the TV;
- links to files: mp4, mkv, mov, webm, mp3, opus, m3u8, mpd and others;
- photos, videos, music and playlists from the computer; heic, webp and tiff are converted;
- pages of most sites that yt-dlp supports.

Netflix and other services with DRM can't be sent. You can start them on the TV and control them with the remote.

<details>
<summary><b>Commands</b> (the same on Windows, in PowerShell / cmd)</summary>

```text
fling             open the panel (starts FlingPort if needed)
fling tray        start only the tray icon
fling setup       open the Connect TV window
fling settings    open Settings (themes, remote, casting)
fling about       open Settings → About
fling tools       find, install or update adb and scrcpy
fling catalog     open the Catalog of TV apps
fling help        open the "How to use" guide
fling screenshot  save a TV screenshot (needs ADB)
fling install-apk app.apk   install an APK on the TV (needs ADB; no file = choose one)
fling cast-tab    cast the current browser tab
fling clip        cast the link from the clipboard
fling send file…  to the TV: APKs install, media play, the rest goes to Download
fling play [file|folder|playlist|link…]   play on the TV as a queue (no argument = choose files)
fling slideshow [folder] [seconds]       photo slideshow (default 7 s per photo)
fling next / fling prev                  next / previous item of the queue
fling scene "Name"                       run a scene (e.g. from Task Scheduler / cron)
fling sleep-timer N                      turn the TV off in N minutes
fling tv-on / fling tv-off               turn the TV on / off
fling quit        exit
fling tui         terminal remote (Linux)
```

</details>

### If something doesn't work

| Symptom | Fix |
|---|---|
| Pause does nothing on YouTube | Pair the TV remote (Connect TV → step 2); Cast pause is ignored by native YouTube. |
| Old artwork / wrong title | That's the TV's frozen Cast session; connect ADB (step 3) for the real one. |
| "Not a video page" | Plain web pages can't be cast; open the video page itself. |
| Can't type the TV code | Use the on-screen keys under the field. |
| TV screenshot is black | DRM: video surfaces are protected; FlingPort uses media metadata instead. |
| Bluetooth remote not visible (Linux) | Press *Connect as Bluetooth remote* again (the window lasts 3 min); check `bluetoothctl show` lists *Human Interface Device*. |
| Panel is tiny / blurry (Linux) | FlingPort reads the XWayland scale from `~/.config/kwinrc`; set `QT_SCALE_FACTOR` to override. |
| Windows: TV not found, extension offline, mic, shortcuts, black corners | See the [Windows guide](docs/install-windows.md#troubleshooting). |

Logs: `~/.cache/fling/app.log`, `~/.cache/fling/bt.log` (Linux), `%LOCALAPPDATA%\Fling\logs\app.log` (Windows).

### Privacy

There are no accounts and no analytics. FlingPort connects to the TV directly over your network and goes to
the internet in these cases:

- **YouTube:** video titles and artwork, search, and YouTube Lounge if you linked YouTube on the TV.
- **Sending links:** to find the video on a page, yt-dlp opens its site.
- **Updates:** on Windows, Linux and Android the app checks GitHub for a new version about once a day. On
  Windows it also installs the update by default. On the computer both can be turned off in *Settings → About*.
- **Tools and Catalog:** adb, scrcpy and TV apps are downloaded when you install them.
- **Mini apps:** “What's on” and modules you add yourself contact their own services. The list is in
  [widgets/README.md](widgets/README.md).

The extension passes the tab's address only to the FlingPort app on the same computer, and never from
private windows.

TV keys are stored on your device: `~/.local/share/fling/keys/` on Linux, `%LOCALAPPDATA%\Fling\keys\` on
Windows, the app's private storage on Android.

## For developers

Build and test commands for each system are in [CONTRIBUTING.md](CONTRIBUTING.md). How a release is
checked is in [SECURITY.md](SECURITY.md). Report a vulnerability privately as that page says.

**Windows, from source:** run **`windows\install.cmd`**. It installs [uv](https://docs.astral.sh/uv/), a separate
Python 3.12, PyQt6, catt and ADB into `%LOCALAPPDATA%\Fling`; `windows\uninstall.cmd` removes everything.

**Linux, from source:** `git clone https://github.com/orfixe/flingport.git && flingport/linux/install.sh`.
Build your own `.run`: `linux/make-run.sh`, the file goes to `dist/`.

**Android, from source:**

```sh
cd android
./build.sh        # needs ANDROID_HOME (platform android-37, build-tools) and JDK 17
adb install -r Fling.apk
```

### How it works

FlingPort connects to the TV over several protocols and uses the ones that are available:

| Channel | Used for | Library / implementation |
|---|---|---|
| **Google Cast v2** (TLS :8009) | casting media, play/pause/seek/volume | [catt](https://github.com/skorokithakis/catt) on Windows/Linux; own Java client on Android |
| **Android TV Remote v2** (TLS :6466/:6467) | power, keys, app links, typing, voice | [androidtvremote2](https://github.com/tronikos/androidtvremote2) on Windows/Linux; own Java client on Android |
| **ADB over network** (:5555) | what is *really* playing (`dumpsys media_session`) | platform-tools `adb` on Windows/Linux; own Java ADB client on Android |
| **YouTube Lounge API** | exact video and position in the YouTube TV app | [pyytlounge](https://github.com/FabioGNR/pyytlounge) |
| **Bluetooth LE HID** | keys when the network remote isn't paired (Linux) | BlueZ D-Bus (`linux/bt_remote.py`) |
| **Local bridge** (HTTP, 127.0.0.1:47613) | browser extension ↔ desktop app | `desktop/fling_bridge.py`, `extension/` |

Cast alone is not enough: when YouTube is open on Google TV, Cast often returns old data and ignores pause.
FlingPort then controls the TV through the remote protocol and takes the title, artwork and time from ADB or
YouTube Lounge.

### Documentation

| Document | What it covers |
|---|---|
| [Windows install guide](docs/install-windows.md) · [RU](docs/install-windows.ru.md) | Step by step: app, browser extension, first start, troubleshooting |
| [Remote access over Tailscale](docs/tailscale.md) · [RU](docs/tailscale.ru.md) | Control the TV away from home: setup, ACLs, what works remotely |
| [Smart View — Samsung and Miracast](docs/smart-view.md) · [RU](docs/smart-view.ru.md) | Screen mirroring (also in hotels over Wi‑Fi Direct), the Samsung remote, DLNA, resolution |
| [Architecture](docs/architecture.md) | Components, threading, the browser bridge, now-playing sources, files |
| [Protocols](docs/protocols.md) | Cast v2, Android TV Remote v2, ADB, YouTube Lounge, Bluetooth LE HID, the bridge API |
| [Development](docs/development.md) | Building, checks, testing on a real TV, translations, releases |
| [Contributing](CONTRIBUTING.md) | How to build and run the tests |
| [Security](SECURITY.md) | How to report a vulnerability, verifying downloads, what protects you after the install |
| [Changelog](CHANGELOG.md) | What changed in each version |

<details>
<summary><b>Project layout</b></summary>

```text
desktop/             shared by Windows and Linux (PyQt6)
  fling_app.py       tray + panel + Connect TV window + help window
  fling_platform.py  everything OS-specific: paths, processes, autostart, hotkey, microphone
  fling_bridge.py    local HTTP bridge for the browser extensions (127.0.0.1 only)
  fling_help.py      texts of the built-in "How to use" guide (EN + RU, Windows variants)
  sf_icons.py        line icons in SF-Symbols style
  fling_remote.py    remote modes (mouse, numbers, media), favourite apps, scenes, sleep timer
  fling_media.py     what can be cast and how: formats, queues, playlists, slideshows, subtitles
  fling_settings.py  Settings window (Appearance, General, Remote, Casting, About)
  fling_themes.py    theme presets and the "As the system" resolution
  fling_devices.py   TV chooser window (search, cards, add by IP)
  fling_tailscale.py remote access over Tailscale: tailnet TVs, keep-alive, Settings page
  fling_tools.py     Tools window: find / install / update adb and scrcpy
  fling_samsung.py   Smart View: Samsung remote, Miracast / Wi-Fi Direct mirroring, DLNA, TV resolution
  fling_tvaudio.py   the Samsung TV behind an Android TV box: its own volume
  fling_fastkeys.py  remote keys over ADB: one open control-only scrcpy session per TV
  fling_live.py      TV screen (LIVE): the codec the TV encodes in hardware, scrcpy flags
  fling_welcome.py   first run: welcome with the language, then a 3-step tour
guard/               fling-guard and fling-sign (Rust): signed file list, process allowlist, CPU watchdog
security/            the release public key (fling-release.pub)
windows/
  install.ps1        install from source / update / uninstall (install.cmd, uninstall.cmd)
  build.ps1          standalone Fling.exe + release zip (PyInstaller)
  setup-shortcuts.ps1  Start menu + `fling` command for the standalone build
linux/
  bt_remote.py       Bluetooth LE HID remote service (BlueZ D-Bus)
  fling              launcher (single instance, commands)
  fling-tui          terminal remote (bash + catt)
  install.sh         installer / uninstaller
macos/               the original Swift app with this port's changes, install.sh
extension/
  src/               background, popup, options, locales — one source for every browser
  build.py           → dist/chrome, dist/firefox, dist/safari + zips
  safari/            Xcode wrapper script for Safari
android/
  src/app/fling/     MainActivity, Ui, L (i18n), SettingsActivity; Atv (TV remote), Cast (Cast v2), Adb (ADB client),
                     Discovery (mDNS); Samsung, WebOs, Roku, PhilipsTv, Viera (network remotes of other TVs);
                     LiveActivity + Scrcpy (LIVE), FastKeys, GamepadActivity, IrRemote, TvAudio (TV behind a box),
                     AppsActivity, InstallActivity, CleanupActivity (the TV's apps), MediaServer (phone files)
  flavors/           github: self-update (Updater); play: no self-update
  tvagent/, tvtool/               what FlingPort installs or runs on the TV: Fling Agent, the helper
  res/, AndroidManifest.xml, build.gradle.kts, build.sh
docs/                guides, architecture, protocols, screenshots
```

</details>

## Credits

- **[Fling](https://github.com/tatianathevisionary/fling)**, the original macOS app. Code by
  **[Damion Rashford](https://github.com/damionrashford)**, published by
  **[Tatiana](https://github.com/tatianathevisionary)**. Without their work there would be no port.

- [catt](https://github.com/skorokithakis/catt) (BSD-2-Clause),
  [androidtvremote2](https://github.com/tronikos/androidtvremote2) (Apache-2.0),
  [pyytlounge](https://github.com/FabioGNR/pyytlounge) (MIT),
  [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) (GPL-3.0),
  [python-sounddevice](https://github.com/spatialaudio/python-sounddevice) (MIT),
  [PyInstaller](https://pyinstaller.org/), BlueZ, Android platform-tools.

Details in [CREDITS.md](CREDITS.md).

## License

The port's code is [MIT](LICENSE), © 2026 orfixe and the port's contributors. The original Fling, its
design, texts and idea belong to Damion Rashford and Tatiana, see [NOTICE](NOTICE) and
[CREDITS.md](CREDITS.md). The macOS build is made from Fling's sources under the Boost Software License 1.0.

The Windows build includes third-party programs under their own licenses: PyQt6 (GPL-3.0, the complete
source is this repository), scrcpy (Apache-2.0) and others. The list is in
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

If you redistribute the port, keep these files and the credit line in the app.
