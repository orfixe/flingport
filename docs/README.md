# Documentation

The short start is in the [root README](../README.md). Guides for users come first, notes for contributors after them.

| Document | What it covers |
|---|---|
| [Install and remove](install.md) · [RU](install.ru.md) | Windows, Linux, macOS, Android; installing on Android from 2027 |
| [Connecting the TV, use, problems](usage.md) · [RU](usage.ru.md) | The three steps, what can be sent, the `fling` commands, troubleshooting |
| [What FlingPort can do](features.md) · [RU](features.ru.md) | Every feature with pictures, the table by system, what it was tried on |
| [Browser extension](extension.md) · [RU](extension.ru.md) | Browsers, installing, what it does |
| [Privacy](../PRIVACY.md) · [RU](../PRIVACY.ru.md) | What goes to the internet, what is kept and where, how to delete everything |
| [Windows install guide](install-windows.md) · [RU](install-windows.ru.md) | Installing the Windows app and the browser extension (from the app: **Install the extension…**), step by step |
| [Remote access over Tailscale](tailscale.md) · [RU](tailscale.ru.md) | Controlling the TV away from home: setup, ACLs, what works remotely |
| [Smart View — Samsung and Miracast](smart-view.md) · [RU](smart-view.ru.md) | Screen mirroring (also over Wi‑Fi Direct), the Samsung remote, DLNA, resolution |
| [Make your own mini app](widgets-guide.md) · [RU](widgets-guide.ru.md) | A card for the second window, step by step: the first module, trying it in a browser, the TV, the internet, the look, sharing |
| [Optimise TV](tv-cleanup.md) · [RU](tv-cleanup.ru.md) | Switching off the maker's ad / telemetry preinstalls on Android TV, reversibly; the sources |
| [From source, and how it works](from-source.md) · [RU](from-source.ru.md) | Running from source, the channels to the TV, the project's folders |
| [What works where](parity.md) | Each feature by system, taken from the code |
| [Architecture](architecture.md) | Desktop app, extension bridge, Android app, where now-playing comes from |
| [Protocols](protocols.md) | Cast v2, Android TV Remote v2, ADB over TCP, YouTube Lounge, Bluetooth LE HID; how each app talks to each kind of TV: [Windows and Linux](protocols-desktop.md), [Android](protocols-android.md), [macOS](protocols-mac.md) |
| [Development](development.md) | Building, checking, testing on a real TV, translations, releases |
| [Contributing](../CONTRIBUTING.md) | How to build and run the tests on each system |
| [Security](../SECURITY.md) | How to report a vulnerability, verifying downloads, what protects you after the install |
| [Threat model](threat-model.md) | What is protected from whom, across all parts, and the known limits |
| [Packages](packages.md) | winget, Homebrew tap, F-Droid / IzzyOnDroid, browser stores: what is prepared and how a maintainer submits it |
| [Packaging licences](packaging-licenses.md) | What each build bundles, under which licence, and what that allows for each package format |

## In short

FlingPort for Windows, Linux, macOS and Android (with a browser extension inside the apps) is a port, made with the authors' permission, of
[Fling](https://github.com/tatianathevisionary/fling) by Damion Rashford and Tatiana.
On Windows and Linux it is one PyQt6 app (`desktop/`, plus a Bluetooth service on Linux); casting goes through
`catt`, TV control through `androidtvremote2`. On Android it is plain Java with
its own small clients for every protocol and no third-party libraries. The macOS build is
Fling itself, in Swift, with this port's changes. The browser
extension talks to the desktop app over a local, loopback-only bridge.
The TV is controlled over the local network. What does go to the internet, and when: [Privacy](../PRIVACY.md).
