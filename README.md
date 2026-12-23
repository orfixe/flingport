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
  Free, no sign-up, no data collected. It talks straight to the TV over your home network.<br>
  Windows, Linux, macOS, Android. Works with Chromecast, Google TV, Android TV, Samsung, LG, Roku, Philips and Panasonic.<br>
  <sub>A port of <a href="https://github.com/tatianathevisionary/fling">Fling</a>, made with its authors' permission. Called <i>Fling</i> until version 0.8.8.</sub>
</p>

<p align="center">
  <a href="https://github.com/orfixe/flingport/releases/latest"><img src="https://img.shields.io/github/v/release/orfixe/flingport?sort=semver&label=release" alt="Latest release"></a>
  <a href="#download"><img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white" alt="Windows 10 | 11"></a>
  <a href="#download"><img src="https://img.shields.io/badge/Linux-KDE%20Plasma-1D99F3?logo=kde&logoColor=white" alt="Linux KDE Plasma"></a>
  <a href="#download"><img src="https://img.shields.io/badge/macOS-14%2B-000000?logo=apple&logoColor=white" alt="macOS 14+"></a>
  <a href="#download"><img src="https://img.shields.io/badge/Android-8%2B-3DDC84?logo=android&logoColor=white" alt="Android 8+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/orfixe/flingport?color=lightgrey" alt="License: MIT"></a>
</p>

<p align="center">
  <img src="docs/screenshots/hero.gif" width="100%" alt="FlingPort on Windows and Linux, on a Mac and on an Android phone, in each theme">
</p>

<a id="quick-start"></a>
## Start in three steps

1. **Install FlingPort** on a computer or phone that is on the same network as the TV: [pick your file](#download).
   If Windows asks about the network, tick **Private networks** and press **Allow**.
2. **Open FlingPort and choose the TV.** On a computer it is the icon in the tray or the menu bar. If the panel offers
   *Pair*, press it and type the code from the TV screen. You do this once.
3. **Press an arrow.** The selection on the TV moves: it works.

To send a video, open it in the browser and press **Win+Shift+C** on Windows, **Meta+Shift+C** on KDE,
**⌃⌥⌘C** on a Mac. For Chrome, Edge and other browsers except Firefox this needs the [extension](#browser-extension) on Windows and Linux. On the phone: *Share* → *Cast to TV*.

**Something didn't work?** [Connecting the TV and common problems](docs/usage.md). LIVE and TV screenshots also need ADB: [how to turn it on](docs/usage.md#connecting-the-tv).

## Download

| System | Needs | File |
|---|---|---|
| <img src="docs/screenshots/os/windows.svg" width="14" alt=""> **Windows** | 10 (1809+) or 11, 64-bit. On ARM, Windows 11 | [`Flingport-Setup-<version>.exe`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="docs/screenshots/os/linux.svg" width="14" alt=""> **Linux** | x86-64. KDE Plasma is the desktop that was checked | [`Flingport-Setup-<version>-linux.run`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="docs/screenshots/os/apple.svg" width="14" alt=""> **macOS** | 14 or newer, Intel and Apple Silicon | [`Flingport-<version>-mac.zip`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="docs/screenshots/os/android.svg" width="14" alt=""> **Android** | 8.0 or newer | [`Flingport.apk`](https://github.com/orfixe/flingport/releases/latest/download/Flingport.apk) |

All files are on the [latest release](https://github.com/orfixe/flingport/releases/latest) page. [How to check a file](SECURITY.md#is-my-copy-the-real-flingport).

<p align="center">
  <a href="https://boosty.to/orfixe"><img src="https://img.shields.io/badge/Support%20on-Boosty-F15F2C?style=for-the-badge&logo=boosty&logoColor=white" alt="Support on Boosty"></a>
  <br><sub>FlingPort is free. If it helps you, support its development on <a href="https://boosty.to/orfixe">Boosty</a>.</sub>
</p>

### Windows

Run the file. Windows may warn about an unknown app, because the setup has no paid certificate: press *More info → Run
anyway*. No admin rights needed. [Step by step](docs/install-windows.md) · [blocked by Smart App Control](docs/install-windows.md#smart-app-control)

### Linux

`bash Flingport-Setup-*-linux.run`, then start **FlingPort** from the app menu. [More about Linux](docs/install.md#linux)

### macOS

Open “FlingPort Installer” from the archive. macOS blocks it the first time: *System Settings → Privacy & Security → Open
Anyway*, then **Install**. [More about the Mac](docs/install.md#macos)

### Android

Open the file on the phone and allow installing from that source. [More, and what changes in
2027](docs/install.md#android)

<a id="features"></a>
## What it does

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

[Everything it can do, with pictures](docs/features.md)

## Browser extension

Optional: the remote, files and links work without it. It sends the open tab to the TV, and the video continues from the same
place. It comes inside the app: *Settings → Casting → Install the extension…*. [Browsers and steps](docs/extension.md)

> [!NOTE]
> LIVE, the ADB console, scenes, queues and the Tools window are newer than the rest and may still stumble
> on some TVs. Something doesn't work? Open an [issue](https://github.com/orfixe/flingport/issues).

## More

| | |
|---|---|
| <a id="questions-and-problems"></a><a id="connecting-the-tv"></a><a id="usage"></a><a id="if-something-doesnt-work"></a>[Connecting the TV, use, commands, problems](docs/usage.md) | The three steps, what can be sent, the `fling` command, what to do when something fails |
| <a id="compatibility"></a>[Features and compatibility](docs/features.md) | Everything by system, and [what it was tried on](docs/features.md#compatibility) |
| [Install and remove](docs/install.md) | Every system, [Windows step by step](docs/install-windows.md) |
| [Away from home](docs/tailscale.md) | Tailscale: setup and what works remotely |
| [Samsung and Miracast](docs/smart-view.md) | Screen mirroring (also in hotels), the Samsung remote, resolution |
| [Optimise TV](docs/tv-cleanup.md) | Switching off the maker's ad and tracking apps |
| [Mini apps](widgets/README.md) | Cards beside the remote, [make your own](docs/widgets-guide.md) |
| [What's new](CHANGELOG.md) | Changes in each version |

## Privacy

No accounts, no ads, no analytics, and no server of ours. Keys and files go straight to the TV. FlingPort goes to the internet for
YouTube titles and pictures, for the page you send, for its own updates (Windows installs them by itself, Android if you allow it), for tools and TV apps you
install, and for mini apps with a service of their own. The extension tells the open tab only to FlingPort on the same computer, never from private windows. TV keys stay on your device.

**[What goes where, what is kept, and how to delete it](PRIVACY.md)**

<a id="how-it-works"></a><a id="documentation"></a>
## For developers

FlingPort's Windows and Linux app is Python and Qt, the Mac app is Swift, the Android app is plain Java.
Start with [building from source and how it works](docs/from-source.md) and [CONTRIBUTING.md](CONTRIBUTING.md). Then:
[architecture](docs/architecture.md), [protocols](docs/protocols.md), [development](docs/development.md),
[what works where, from the code](docs/parity.md), [all documents](docs/README.md). Report a vulnerability privately,
as [SECURITY.md](SECURITY.md) says.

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

> [!NOTE]
> **Authorship.** Fling for macOS was written by **[Damion Rashford](https://github.com/damionrashford)**
> and published by **[Tatiana](https://github.com/tatianathevisionary)**. The idea, design, wording, app
> catalog and protocol work are theirs. Fling is open under the Boost Software License 1.0, and this port
> is made with the authors' permission. The Windows, Linux, Android and browser versions were written
> from scratch in Python/Qt, Java and JavaScript. The macOS version is Fling itself, in Swift, with this
> port's changes. Details are in [CREDITS.md](CREDITS.md).

## License

The port's code is [MIT](LICENSE), © 2026 orfixe and the port's contributors. The original Fling, its
design, texts and idea belong to Damion Rashford and Tatiana, see [NOTICE](NOTICE) and
[CREDITS.md](CREDITS.md). The macOS build is made from Fling's sources under the Boost Software License 1.0.

The Windows build includes third-party programs under their own licenses: PyQt6 (GPL-3.0, the complete
source is this repository), scrcpy (Apache-2.0) and others. The list is in
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

If you redistribute the port, keep these files and the credit line in the app.
