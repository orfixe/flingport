<p align="right"><b>English</b> &nbsp;·&nbsp; <a href="from-source.ru.md">Русский</a></p>

# From source, and how it works

← [Back to the README](../README.md)

For people who build FlingPort or want to know what is inside.

## Run from source

Build and test commands for each system are in [CONTRIBUTING.md](../CONTRIBUTING.md). How a release is
checked is in [SECURITY.md](../SECURITY.md). Report a vulnerability privately as that page says.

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

## How it works

FlingPort connects to the TV over several protocols and uses the ones that are available:

| Channel | Used for | Library / implementation |
|---|---|---|
| **Google Cast v2** (TLS :8009) | casting media, play/pause/seek/volume | [catt](https://github.com/skorokithakis/catt) on Windows, Linux and macOS; own Java client on Android |
| **Android TV Remote v2** (TLS :6466/:6467) | power, keys, app links, typing, voice | [androidtvremote2](https://github.com/tronikos/androidtvremote2) on Windows/Linux; own clients on macOS (Swift) and Android (Java) |
| **ADB over network** (:5555) | what is *really* playing (`dumpsys media_session`) | platform-tools `adb` on Windows, Linux and macOS; own Java ADB client on Android |
| **YouTube Lounge API** | exact video and position in the YouTube TV app | [pyytlounge](https://github.com/FabioGNR/pyytlounge) on Windows/Linux; own Java client on Android |
| **Bluetooth LE HID** | keys when the network remote isn't paired (Linux) | BlueZ D-Bus (`linux/bt_remote.py`) |
| **Local bridge** (HTTP, 127.0.0.1:47613) | browser extension ↔ desktop app | `desktop/fling_bridge.py`, `extension/` |

Cast alone is not enough: when YouTube is open on Google TV, Cast often returns old data and ignores pause.
FlingPort then controls the TV through the remote protocol and takes the title, artwork and time from ADB or
YouTube Lounge.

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
  fling_firewall.py  Windows: does the firewall keep the TV from our files (reads only)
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
