<p align="right"><b>English</b> &nbsp;·&nbsp; <a href="features.ru.md">Русский</a></p>

# What FlingPort can do

← [Back to the README](../README.md)

[Which systems and TVs it was tried on](#compatibility) is at the end.

<p align="center">
  <img src="screenshots/windows.gif" width="100%" alt="The remote is the main window; a second window with casting and your mini apps opens beside it">
</p>

<p align="center">
  <img src="screenshots/extension.gif" width="100%" alt="The browser extension: install it from the FlingPort panel, then cast any tab">
</p>

<p align="center">
  <img src="screenshots/controls.gif" width="100%" alt="The PC panel and the phone: arrows, mouse, numbers, media, touchpad, one per task">
</p>

<table>
  <tr>
    <td align="center" colspan="3"><img src="screenshots/panel-en.png" width="646" alt="The panel with the remote and its second window"><br><sub>The remote, and a second window beside it: casting, files, mini apps</sub></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="screenshots/tv-chooser-en.png" alt="The TV chooser with TVs on Tailscale"><br><sub>Device list: TVs, boxes and players at home and on Tailscale</sub></td>
    <td align="center" colspan="2"><img width="342" src="screenshots/catalog-en.png" alt="Tools: the Catalog of official TV apps"><br><sub>Catalog: official TV apps, verified before install</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><img src="screenshots/settings-en.png" width="560" alt="Settings: themes with a live preview"><br><sub>Settings: 11 themes with a live preview</sub></td>
    <td align="center"><img src="screenshots/extension-popup-en.png" alt="The browser extension popup"><br><sub>The browser extension</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><img src="screenshots/settings-remote-en.png" width="560" alt="Settings: Remote"><br><sub>Settings → Remote: the TV behind a box, keys and permissions</sub></td>
    <td align="center"><img src="screenshots/android-en.png" alt="FlingPort for Android"><br><sub>Android</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><img src="screenshots/settings-access-en.png" width="560" alt="Settings: Remote access with the step-by-step check"><br><sub>Settings → Remote access: three modes and a checklist that ticks itself</sub></td>
    <td align="center"><img src="screenshots/tray-menu-en.png" width="260" alt="The tray icon's menu with the quick keys on top"><br><sub>The tray icon's menu: power, pause and mute on top</sub></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="screenshots/mac-panel-en.png" width="316" alt="FlingPort for macOS: the menu bar panel with the remote"><br><sub>macOS: the menu bar panel</sub></td>
    <td align="center" colspan="2"><img src="screenshots/mac-key-styles-en-light.png" width="560" alt="The remote in each of the seven key styles"><br><sub>Seven key styles (Settings → Panel layout → Keys)</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="3"><img src="screenshots/mac-keyboard-en.gif" width="306" alt="A key of the Mac goes down, rises to the TV, and the TV answers: arrows move, Return opens, Space pauses, − and + change the volume, Delete goes back"><br><sub>macOS: the TV from the Mac's keyboard while the panel is open (“?” beside the arrow keys and WASD)</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="3"><img src="screenshots/mac-shortcuts-en.png" width="560" alt="macOS Settings → Shortcuts: the Mac's media keys can control the TV"><br><sub>macOS Settings → Shortcuts: the Mac's media and volume keys can control the TV (off by default)</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="3"><img src="screenshots/guide-en.png" width="760" alt="The “How to use” window: topics on the left, a picture of the panel with numbers, and the lines that explain them"><br><sub>“How to use”: pictures of the real windows, numbered</sub></td>
  </tr>
</table>

## Remote
- Power, arrows, volume, apps, voice search through the microphone.
- Arrows, Mouse, Numbers and Media modes. The mouse wheel and swipes work as arrows.
- Typing in any language, with your eyes on the TV: when the TV opens a text field, the PC's typing field opens by itself and every letter appears on the TV as you type it, in the keyboard the TV already has. Enter is the TV's Enter. What is typed on the TV itself shows on the computer and the phone.
- App tiles with the icons from the TV itself. Each TV has its own set: you can pin, reorder and rename tiles.
- Scenes and a sleep timer.
- Panel layout: arranged on a picture of the remote. Drag a block to its place, take it off with the minus, put it back with the plus.
  Three presets, tiles per row and key size. Seven key looks (Tonal, Filled, Outline, Ghost, Raised, Glass, High contrast) in three shapes, and the whole interface scaled from 85 to 200 %.
- One volume slider that is gentle with the room: a click beside the knob moves it by 5 %, louder goes up in steps, quieter at once.
- *Control from the keyboard* under the arrows (in the compact view too): the computer's keys drive the TV while the panel is open.
- Power, pause and mute are also in the tray icon's menu.
- On Linux the laptop can act as a Bluetooth remote if the network remote isn't paired.
- *Settings → Keys*: the list of paired TVs, and moving the keys to another computer in a
  password-protected file.

## Casting
- A browser tab, or a link from the clipboard, the share sheet or the right-click menu.
- Sent with the extension, the video continues from where you were. Timestamps in YouTube and Twitch links are kept.
- Works with most sites that [yt-dlp](https://github.com/yt-dlp/yt-dlp) supports. On Windows and Linux yt-dlp is also updated between releases, with its signature checked (switch: *Settings → About*).
- Vimeo and Dailymotion don't give their videos to other programs at the moment: open them in their app on the TV or mirror the screen. On a device without the YouTube app, such as a speaker, YouTube gives only the sound.
- Queues, m3u and pls playlists, photo slideshows, subtitles next to the video.
- Photos, videos and music from the phone. A film of 10 minutes or more goes on from where you left it.
- A notification when the next video starts on the TV.

## Library, several TVs, Studio (Windows and Linux)
- **Library** (*File to TV → Library…*): your folders with films, series, music and photos. It has a search, remembers where you stopped
  and offers the next episode.
- **Several TVs at once** (*More → Several TVs…*): volume, mute, pause and off, with a result for each TV.
- **Scenes** can start by themselves every day, have a Stop button and say at which step they stopped and why.
- **Mini, Standard, Studio** (*Settings → Appearance*, or *Menu → App view*): a small panel, the usual one, or a wide window with TVs, remote,
  what plays, queue, scenes and mini apps side by side.
- **The system's media controls** show what plays on the TV and control it (*Settings → Casting*, off by default).
- **Move settings** (*Settings → General*): appearance, panel layout, scenes, apps and the TV list in one file, without keys.
- **Network diagnostics** (*Settings → About*): why the TV doesn't answer and what to do.

## LIVE: the TV's screen
- The TV's screen with mouse and keyboard control, through scrcpy. It opens in the panel on Windows, in a
  separate window on Linux and macOS, and in the app on Android.
- TV screenshots and APK installs over ADB.
- *Tools* finds, installs and updates adb and scrcpy.
- *Catalog* installs TV apps from their official sources: VLC, Kodi, Jellyfin, Moonlight, Tailscale and others.

## Samsung and Miracast (Smart View)
- The network remote, apps and DLNA for Samsung TVs.
- Screen mirroring over Miracast, including Wi‑Fi Direct without a shared network.
  See [smart-view.md](smart-view.md).

## LG, Roku, Philips, Panasonic
- **LG webOS, Roku TVs and boxes:** keys, typing, apps, sending files and power.
- On the Mac these TVs and Samsung take links, not files: files go only to Chromecast, Google TV and Android TV there.
- **Panasonic Viera:** keys, volume, sending files, turning off. No typing and no apps, and FlingPort can't turn it on over the network.
- **Philips without Android TV (JointSpace):** keys, volume and power. No typing, apps, links or files.
- **The code is there, but it has not been tried on real TVs of these brands yet.** If you have one, tell
  us in [Issues](https://github.com/orfixe/flingport/issues) what works and what doesn't.

## Kodi, DLNA players and Fire TV
- On the computer and the Mac. Kodi is controlled over the network, DLNA players take files (not from the Mac) and links, Fire TV works
  over ADB. What each kind can do: [parity.md](parity.md).

## Fling Agent on the TV
- Dims the TV's screen, keeps it reachable while it sleeps and warns about problems.
  The remote works without it. Under 110 KB, no internet access, can be removed.
- It is put on an Android TV over ADB only when you press *Install*, for each TV. *Connection…* and *Settings → Remote*
  show whether it is there, and install, update or remove it (Windows, Linux).
- What it sees: [Privacy](../PRIVACY.md#what-each-part-sees).

## Android TV box on a TV
- One slider for what you hear, the TV's volume. On Windows and Linux the box's own is under *Other outputs*,
  folded until you open it; FlingPort never raises it by itself. Many TVs don't let a box change their volume over
  HDMI‑CEC, so FlingPort talks to the TV over the network. Samsung, LG, Philips, Panasonic, Roku and TVs
  with UPnP are supported.
- *Optimise TV* switches off the maker's ad and tracking apps. They are not removed, and *Restore all*
  switches them back on. See [tv-cleanup.md](tv-cleanup.md).

## Away from home (Tailscale)
- **Through this computer:** Tailscale runs on the home computer and the phone; the TV needs nothing installed.
- **Directly to the TV:** Tailscale runs on the TV itself.
- **Home only:** no remote access.

The mode is chosen in *Settings → Remote access*, which also shows the steps still to do. Other VPNs work
too: ZeroTier, NetBird, WireGuard. See [tailscale.md](tailscale.md).

## Windows and appearance
- On the computer the main panel holds the remote; casting, files and mini apps are in a second window
  beside it. The *Casting* button at the top of the panel shows and hides that window. The panel's last row has the TV's name, *Connection*,
  *Theme* and *Settings*.
- Messages stand at the top of the panel: what went wrong, what is being sent, what is done. With the panel closed they come as the system's notifications.
- Mini apps beside the remote (on the computer and the Mac, *Settings → Mini apps*). On Windows and Linux that page shows the cards as
  they look: a click adds one, dragging changes the order. Thirteen are cards with one
  or two large keys: Now on TV, Break, Sleep timer, TV tools, Fling Agent, Volume, Mute, Channels, TV Home, Back,
  Input, Play / Pause, Volume ± and Info. There are also quick keys, climate, “What's on”, favourites, Wi-Fi for guests
  and [MagicMirror²](../widgets/README.md) modules.
- On the Mac: remotes for the desktop and Notification Center — three widgets, small to large.
- On Android: remotes for the home screen — nine widgets with a few large keys and a dot for whether the TV answers.
- 11 themes on the computer, Material You on Android.
- English and Russian interface, and 29 more languages translated by machine: almost all texts of the computer app, the Mac app, the Android app and the browser extension. A translation may be inaccurate, and a text without one stays in English. Arabic text is shown, and the layout stays left to right; in the browser extension, and on a Mac set to Arabic, it goes from right to left.
- A “How to use” guide with pictures of the windows: *Menu → How to use* in the panel.

<p align="center">
  <img src="screenshots/widgets-android-en.gif" width="100%" alt="Nine Android home-screen widgets: remote, arrows, player, volume, apps; light and dark">
</p>
<p align="center">
  <img src="screenshots/widgets-apple-en.gif" alt="Three desktop widgets on the Mac: small, medium and large; light and dark">
</p>
<p align="center">
  <img src="screenshots/widgets-linux-en.gif" width="100%" alt="Mini apps next to the remote on Linux: what plays, volume, quick keys, TV tools, sleep timer, break, favourites">
</p>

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
| **Connect TV** window | ✓ | ✓ | ✓ *first run* | ✓ *First steps* | — |
| Scroll / swipe anywhere = d-pad | ✓ | ✓ | ✓ | ✓ | — ⁸ |
| Phone volume keys, Quick Settings tile | — | — | — | ✓ | — |
| Remote modes (mouse, numbers, media keys), favourite apps, scenes | ✓ | ✓ | ✓ | touchpad, mouse, own keys, app tiles | — |
| Sleep timer for the TV | ✓ | ✓ | ✓ | ✓ | — |
| Queue, playlists (m3u / pls), photo slideshow, subtitles, resume | ✓ | ✓ | ✓ | queue ³, resume | the app's queue |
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
| 29 more languages, machine-translated (a text without a translation is in English) | ✓ | ✓ | ✓ | ✓ | ✓ |
| TV screenshot over ADB (saved to Pictures/Fling) | ✓ | ✓ | ✓ | ✓ | — |
| Install an APK on the TV over ADB (pick a file, or right-click it in Explorer) | ✓ | ✓ pick a file | ✓ pick a file, drop it, or “Open With” in Finder | ✓ pick files on the phone | — |
| The TV's apps: list, stop, disable, uninstall, save the APK | — | — | — | ✓ | — |
| Gamepad on the phone screen for games on the TV (over ADB) | — | — | — | ✓ | — |
| Infrared remote on phones with an IR emitter ⁷ | — | — | — | ✓ | — |
| Mini apps beside the remote: quick keys, climate, favourites, MagicMirror² modules; drag one into the panel | ✓ | ✓ | ✓ | — | — |
| **Wi-Fi for guests**: a QR code to join your network | ✓ you type the password | ✓ you type the password | ✓ from the Keychain | — | — |
| **Library**, several TVs at once, **Studio**, moving the settings in a file | ✓ | ✓ | — | — | — |
| **Home-screen remotes**: nine widgets on Android, three on the Mac's desktop; a dot for whether the TV answers | — | — | ✓ | ✓ | — |
| Touch Bar strip | — | — | ✓ | — | — |

<sub>¹ when the extension casts the tab. ² Windows doesn't let apps act as a Bluetooth keyboard / remote.
³ several shared files play one after another. ⁴ since 0.4.1, not yet tested on many devices.
⁵ since 0.5.0; see [smart-view.md](smart-view.md). Mirroring over Wi‑Fi Direct was tested on a
Samsung hotel TV; the Samsung network remote and DLNA were tested against a protocol simulator, not a real TV yet.
⁶ since 0.7.9. ⁷ not yet tried on a phone with an IR emitter.
⁸ since 0.13.2 the remote is in the FlingPort panel only, so the extension does not steer the TV. While something is cast, Space pauses and ← / → seek in its popup.</sub>

</details>

## Compatibility

| | Supported | Tested on |
|---|---|---|
| **Windows** | 10 (1809+) and 11, 64-bit. ARM computers need Windows 11 | Windows 11 with Edge and Chrome |
| **Linux** | x86-64. Made for KDE Plasma; other desktops with a system tray should work (the global shortcut and blur are KDE-specific). GNOME needs the AppIndicator extension for the tray icon. On ARM, take adb from the system's packages | Kubuntu 26.04, CachyOS (Plasma 6, Wayland) |
| **macOS** | 14 or newer, Intel and Apple Silicon | a MacBook with a Mi Box; not yet with Samsung, LG or Roku |
| **Android** | 8.0+ | Android 17 |
| **Browsers** | Chrome, Edge, Brave, Opera, Vivaldi, Yandex; Firefox 128+; Safari 17+ | Edge, Chrome (Firefox and Safari not yet) |
| **TVs** | Chromecast, Google TV, Android TV; Samsung (Smart View); LG webOS, Roku, Philips, Panasonic Viera; Fire TV over ADB (on Android only LIVE and the ADB tools); Kodi and DLNA players (Windows, Linux, macOS); Miracast screens (not from a Mac) | a Google TV box in a Samsung TV |
