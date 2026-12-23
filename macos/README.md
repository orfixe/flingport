# Private macOS build (keyboard icon)

Port build of FlingPort for macOS with the keyboard-icon `RemoteView` change, and the
Mac keyboard as the TV remote while the panel is open (`KeyRemote.swift`).
Fling is by Damion Rashford and Tatiana, see [CREDITS.md](../CREDITS.md).
This build is not affiliated with them.

## Why Safari deletes the zip

Browser downloads get a **quarantine** flag. Ad-hoc-signed apps (same as upstream
Fling without Developer ID) are often blocked or removed as “malware”. Upstream
avoids this by installing via `curl` / Terminal — we do the same.

## Install on a Mac without Terminal / Установка без Терминала

`Flingport-<version>-mac.zip` from the release, the one Mac file: "Flingport Installer.app"
with FlingPort inside. It installs it only if it matches the release's signed `SHA256SUMS.txt`
(the same `install.sh` as below; only that small list is downloaded) and starts FlingPort.
Run it again to update or to remove FlingPort: an installer older than the FlingPort you have
downloads the latest release.

There is no Apple Developer ID, so macOS asks once before the installer runs:

1. Download `Flingport-<version>-mac.zip` (Safari unpacks it; in Chrome / Firefox open the zip).
2. Open "FlingPort Installer" → "Not opened" → **Done**.
3. System Settings → Privacy & Security → at the bottom: "FlingPort Installer" was blocked →
   **Open Anyway** → **Open Anyway** → Touch ID or password.
4. **Install**. FlingPort appears in the menu bar.

Remove: open the installer again → **Uninstall…** → **Uninstall**. Removed: the app,
`~/Library/Application Support/Fling Port` and `…/Fling` (settings, TV keys), logs, caches,
FlingPort's Keychain items. Kept: `~/Pictures/Fling`, `~/.android/adbkey`, catt and uv.
By hand: `bash macos/uninstall.sh`.

RU: `Flingport-<версия>-mac.zip` из релиза, один файл, FlingPort внутри. Без Developer ID macOS один раз спрашивает:
открыть установщик → «Готово»; Системные настройки → Конфиденциальность и безопасность →
внизу «Все равно открыть» → «Все равно открыть» → Touch ID или пароль; затем **Установить**.
Удаление: снова открыть установщик → **Удалить…** → **Удалить**.

Build: `./macos/build.sh`, then `./macos/build-installer.sh` → `macos/dist/Flingport-<version>-mac.zip`
(CI does it too). The release also carries the same app as `Flingport.app.zip`: for `install.sh`
in Terminal and for installers of 0.11.1–0.12.x, which download it.

## Install on a Mac with Terminal

```sh
curl -fsSL https://raw.githubusercontent.com/orfixe/flingport/main/macos/install.sh \
  -o /tmp/install-fling-port.sh
bash /tmp/install-fling-port.sh
```

Or from a clone:

```sh
./macos/install.sh
```

Installs to `~/Applications/Flingport.app` (until 0.8.9 `Fling Port.app`: renamed in place), re-signs locally, strips quarantine.
Nothing is installed unless the files match the release's signed `SHA256SUMS.txt`
(checked with `minisign` or an already installed, verified FlingPort).
`FLING_PORT_UNVERIFIED=1` installs your own build without the check (the guard then only
reports); `FLING_PORT_FROM_DIR=<folder>` takes the release files from a folder.

## Guard

`Sources/FlingKit/Guard/` — self check at start, a check of every program FlingPort starts,
CPU watchdog, `~/Library/Logs/Fling Port/guard.log`. See
[SECURITY.md → macOS](../SECURITY.md#what-protects-you-after-the-install-macos).
Code that starts programs uses `GuardedProcess.run` / `GuardedProcess.launch` (or
`SystemProcessRunner`, which is already checked); a tool installer calls
`ToolTrust.register(path:expectedSHA256:)` after installing.

```sh
Fling.app/Contents/MacOS/Fling --guard-check /opt/homebrew/bin/scrcpy   # what the guard thinks
Fling.app/Contents/MacOS/Fling --guard-selfcheck
Fling.app/Contents/MacOS/Fling --verify-release SHA256SUMS.txt Fling Info.plist
```

## What this build adds to upstream Fling

- the **browser extension** bridge (`127.0.0.1:47613`, or the next free port up to 47622, same protocol as Windows / Linux) —
  `Sources/FlingKit/BrowserBridge.swift`, handler in `Sources/Fling/PortServices.swift`. The
  unpacked Chrome / Firefox builds of `extension/` ship in `Fling.app/Contents/Resources/extension`;
  *Settings → Casting → Show extension folder* copies them to
  `~/Library/Application Support/Fling Port/extension` to load from there
  (Chrome / Edge / Brave: Developer mode → Load unpacked; Firefox: about:debugging → Load
  Temporary Add-on). The extension talks HTTP to the app, so there is no native-messaging
  manifest to install. Safari: `extension/safari/build-safari.sh` needs full Xcode
  (`safari-web-extension-converter`), which the Command Line Tools don't have.
- **⌃⌥⌘C** casts the current tab from anywhere (Carbon hot key, no Accessibility permission);
  upstream's ⌘⇧C works in FlingPort's own windows, and in other apps once allowed
  (*Settings → Casting → Allow ⌘⇧C in other apps…*);
- files / folders / m3u / pls as a **queue**, **photo slideshows**, subtitles, resume
  (`MediaFiles.swift`, `MediaQueue.swift` — one lasting `catt cast` per item; the files go out through `CastFileServer.swift`);
- "Now on TV" **notifications** when the video / track changes; a **Settings** window.
- TV chooser: **+** adds a TV by its address or from Tailscale, a right click forgets one (any kind);
- **Kodi** (JSON-RPC; its web server login kept in the Keychain), any other **DLNA renderer** and
  **Fire TV** over ADB as TVs of their own, each with only the remote blocks it can use
  (`Sources/FlingKit/NetTV/KodiProto.swift`, `DLNAProto.swift`, `FireTVProto.swift`, `MediaTVDriver.swift`);
- the **TV helper** (asked once, Settings → General): Fling Agent and `tv-icons.dex` over ADB —
  the TV's own app names and icons on the tiles, "Add an app from the TV", **Dimming** in "⋯"
  (`TVAgent.swift`, `TVIcons.swift`, `TVHelper.swift`);
- **Optimise TV…** in the ADB block: `pm disable-user` only, Safe / Caution / Expert, Restore all
  (`TVTweaks.swift`, lists in `android/assets/tv-cleanup.json`);
- **desktop remotes** (`DesktopWidget/`, WidgetKit; built by `build-widget.sh`, which needs full Xcode: without it
  the app is built without them): right click on the desktop → Edit Widgets → FlingPort. The widget is a sandboxed
  extension with no keys of its own; it asks the app (`FlingKit/DeskRemote.swift`, `Fling/DeskRemotes.swift`) on
  127.0.0.1, a port of 47631–47640 that is open only while a widget is placed. The app answers only its own widget:
  it looks up which process holds the other end of the connection and compares its running code with the widget
  inside the app (`WidgetCaller.swift`). What this can't stop: a program that already runs as you and replaces the
  app's files, or clicks the widget in your place.
- **widgets** (Settings → Widgets, none until one is added): MagicMirror² modules as cards in the panel's second window
  (`Sources/FlingKit/Widgets/`, `WidgetsUI.swift`; the page is `widgets/mm-runtime/`). A module is untrusted:
  a web view of its own with an in-memory data store, files only from its own origin, https only to the
  hosts the person allowed (CSP, content rules and a filtering proxy that also refuses names pointing into
  the home network), WebRTC off, and every bridge call checked in `WidgetBridge.swift`. Widgets get no
  keyboard: the Mac's keys stay with the TV;
- **the panel's two windows** (as on PC): the remote, as wide as its keys (S 280, M 316, L 384 pt), and
  beside it the browser tab, what plays and the widgets, shown or hidden by the button in the panel's
  corner (`FlingPanel.swift`, `FlingKit/PanelGeometry.swift`);
- **Settings → Panel layout** (presets, block order, hidden blocks, tiles per row, key size) and
  the **pinned remote** window ("⋯" → Pin the remote).

Tests: `macos/Tests/` (swift-testing). With the Command Line Tools only (no Xcode) upstream's
XCTest suite can't build; run the port's tests against a package of `FlingKit` with
`SDKROOT=<MacOSX26.x.sdk> swift test -Xswiftc -plugin-path -Xswiftc
/Library/Developer/CommandLineTools/usr/lib/swift/host/plugins/testing`.

## Layout

- `UPSTREAM_REF` — the upstream Fling commit the build uses.
- `Sources/` — this port's files, laid over upstream `Sources/` (changed copies + new files).
- `upstream-base/` — upstream's version of each changed file, for merging a newer upstream.
- `Sources/FlingKit/Samsung/` — Smart View for Samsung TVs (remote, apps, DLNA, SSDP, Wake-on-LAN);
  see [docs/smart-view.md](../docs/smart-view.md#on-a-mac).
- `Tests/` — the port's tests (Swift Testing), laid over upstream `Tests/`.
- `Fling.entitlements` — the hardened-runtime exceptions (microphone, Apple Events).
- `update-upstream.sh [ref]` — three-way merges upstream `ref` (default `main`) into `Sources/`.

## Build on a Mac

```sh
./macos/build.sh
# → macos/dist/Fling.app.zip + Fling + Info.plist
```

CI: `.github/workflows/macos-fling.yml`.
