# Third-party notices

The Fling port uses, and its builds bundle, the software below. Each part keeps its own
license. Where the license texts are in each build:

- Windows setup: `licenses\` (every bundled Python package's own license files and Python's
  `LICENSE.txt`, listed in `licenses\INDEX.txt`, collected by `tools/collect_licenses.py`),
  `scrcpy\LICENSE.txt`, `platform-tools\NOTICE.txt` and this file.
- macOS app: `Flingport.app/Contents/Resources/licenses/` (this file, LICENSE, NOTICE, CREDITS.md and
  the original Fling's `LICENSE-fling.txt`) and `Resources/widgets/licenses/`.
- Android app: `assets/licenses/` (this file, LICENSE, NOTICE, CREDITS.md, the Apache-2.0 text and
  openscreen's BSD license) and `assets/mm/licenses/`.
- Linux `.run`: only this port's own code (and the two TV helpers built from it, below); the Python
  packages, Qt, adb and scrcpy come from the system or straight from PyPI / their publishers.

How each package format may be redistributed, and what to watch: [docs/packaging-licenses.md](docs/packaging-licenses.md).

## Bundled in the Windows setup (Fling.exe)

| Software | Used for | License |
|---|---|---|
| [Python](https://www.python.org/) (with OpenSSL, libffi, SQLite, expat, zlib, bzip2, xz inside) | the runtime | PSF-2.0 (OpenSSL: Apache-2.0; libffi, expat: MIT; SQLite: public domain; zlib: Zlib; bzip2: bzip2-1.0.6; xz: 0BSD/public domain) |
| Microsoft Visual C++ runtime (`VCRUNTIME140.dll`, `VCRUNTIME140_1.dll`) | needed by Python | Microsoft's redistributable-code terms (Visual Studio) |
| `fling-guard.exe` (this project's Rust code) with the crates [minisign-verify](https://github.com/jedisct1/rust-minisign-verify), [sha2](https://github.com/RustCrypto/hashes) and [windows-sys](https://github.com/microsoft/windows-rs) linked in | checks that the installed files are the released ones | MIT (minisign-verify), MIT OR Apache-2.0 (sha2 and its RustCrypto parts, windows-sys) |
| [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) / [Qt 6](https://www.qt.io/) | the UI | GPL-3.0 (PyQt6), LGPL-3.0 (Qt, with the licenses of its own third-party parts: [Licenses used in Qt](https://doc.qt.io/qt-6/licenses-used-in-qt.html)) |
| [PyQt6-sip](https://pypi.org/project/PyQt6-sip/) | PyQt6's binding layer | BSD-2-Clause |
| [catt](https://github.com/skorokithakis/catt) | casting | BSD-2-Clause |
| [PyChromecast](https://github.com/home-assistant-libs/pychromecast) | the lasting Cast connection | MIT |
| [python-zeroconf](https://github.com/python-zeroconf/python-zeroconf) | finding TVs | LGPL-2.1-or-later |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | video links for casting | Unlicense |
| [androidtvremote2](https://github.com/tronikos/androidtvremote2) | the Android TV Remote protocol | Apache-2.0 |
| [pyytlounge](https://github.com/FabioGNR/pyytlounge) | YouTube on the TV | MIT |
| [python-sounddevice](https://github.com/spatialaudio/python-sounddevice) / [PortAudio](http://www.portaudio.com/) | the microphone | MIT |
| [python-lz4](https://github.com/python-lz4/python-lz4) (with LZ4) | reading Firefox's session file | BSD-3-Clause (LZ4: BSD-2-Clause) |
| [protobuf](https://github.com/protocolbuffers/protobuf) | androidtvremote2's messages | BSD-3-Clause |
| [cryptography](https://github.com/pyca/cryptography) (with OpenSSL), [cffi](https://github.com/python-cffi/cffi), [pycparser](https://github.com/eliben/pycparser) | androidtvremote2's TLS pairing | Apache-2.0 OR BSD-3-Clause (OpenSSL: Apache-2.0); MIT-0; BSD-3-Clause |
| [aiohttp](https://github.com/aio-libs/aiohttp) (with llhttp), [aiohappyeyeballs](https://github.com/aio-libs/aiohappyeyeballs), [aiosignal](https://github.com/aio-libs/aiosignal), [frozenlist](https://github.com/aio-libs/frozenlist), [multidict](https://github.com/aio-libs/multidict), [propcache](https://github.com/aio-libs/propcache), [yarl](https://github.com/aio-libs/yarl), [aiofiles](https://github.com/Tinche/aiofiles), [attrs](https://github.com/python-attrs/attrs) | pyytlounge's network layer | Apache-2.0 (aiohttp: Apache-2.0 AND MIT; aiohappyeyeballs: PSF-2.0; attrs: MIT) |
| [requests](https://github.com/psf/requests), [urllib3](https://github.com/urllib3/urllib3), [idna](https://github.com/kjd/idna), [charset-normalizer](https://github.com/jawah/charset_normalizer) | catt's and pychromecast's HTTP | Apache-2.0; MIT; BSD-3-Clause; MIT |
| [certifi](https://github.com/certifi/python-certifi) | the CA certificates for HTTPS | MPL-2.0 (the source form is the file itself, `certifi\cacert.pem`) |
| [click](https://github.com/pallets/click), [casttube](https://github.com/ur1katz/casttube), [ifaddr](https://github.com/ydkn/ifaddr), [typing_extensions](https://github.com/python/typing_extensions) | catt, pychromecast and zeroconf | BSD-3-Clause; MIT; MIT; PSF-2.0 |
| [Android platform-tools](https://developer.android.com/tools/releases/platform-tools): `adb.exe`, `AdbWinApi.dll`, `AdbWinUsbApi.dll` and `NOTICE.txt` only | ADB | [Android SDK License](https://developer.android.com/studio/terms) (the binaries; adb's source is Apache-2.0). That license does not grant the right to pass the binaries on: a build with `windows\build.ps1 -NoPlatformTools` leaves them out, see docs/packaging-licenses.md |
| [scrcpy](https://github.com/Genymobile/scrcpy) | LIVE: the TV screen and the mouse | Apache-2.0 |
| [SDL 3](https://www.libsdl.org/) (inside scrcpy) | scrcpy's window | Zlib |
| [FFmpeg](https://ffmpeg.org/) (inside scrcpy) | video decoding | LGPL-2.1-or-later |
| [libusb](https://libusb.info/) (inside scrcpy) | USB devices | LGPL-2.1-or-later |
| [WebView2 loader](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.4370.26) (`WebView2Loader.dll`, from the pinned NuGet package) | opening the system's web view for widgets; the WebView2 runtime is part of Windows and not bundled | BSD-3-Clause, © Microsoft Corporation |
| [PyInstaller](https://pyinstaller.org/) bootloader | Fling.exe | GPL-2.0 with the bootloader exception |
| [Inno Setup](https://jrsoftware.org/isinfo.php) | the installer | Inno Setup License |

The Windows build bundles PyQt6 under GPL-3.0, so Fling.exe as a whole is offered under
GPL-3.0 (the port's own code stays MIT); the complete corresponding source of this port is this
repository, and the sources of PyQt6, Qt and every other package are those of the exact versions
listed in `licenses\INDEX.txt` (PyPI for the Python packages, [download.qt.io](https://download.qt.io/official_releases/qt/)
for Qt). The Qt libraries are separate DLLs in `_internal\PyQt6\Qt6\bin`, so they can be replaced
with a modified build of the same version, as LGPL-3.0 requires. scrcpy, SDL, FFmpeg and libusb are shipped unmodified, as
released by the scrcpy project (scrcpy-win64 release zip, checked against its SHA256 sums).
The Android APK carries `scrcpy-server` from scrcpy's release, unmodified (Apache-2.0; see below).

## Downloaded on request (Tools window)

When a tool is missing, the Tools window (`desktop/fling_tools.py`) can download it for
the current user into Fling's data folder (`%LOCALAPPDATA%\Fling`, `~/.local/share/fling`).
Flingport does not change these programs and does not redistribute them itself: each archive
comes straight from its publisher over HTTPS and is checked before anything in it runs.

| Software | From | Checked against | License |
|---|---|---|---|
| [Android platform-tools](https://developer.android.com/tools/releases/platform-tools) (adb) | dl.google.com (Google's SDK repository) | the SHA-1 Google lists in `repository2-3.xml` | [Android SDK License](https://developer.android.com/studio/terms) |
| [scrcpy](https://github.com/Genymobile/scrcpy) (with SDL, FFmpeg, libusb and its own adb inside) | the GitHub release | the release's `SHA256SUMS.txt` (and GitHub's asset digest) | Apache-2.0 (scrcpy); see above for the parts inside |
| [FFmpeg](https://ffmpeg.org/), the "gpl-shared" build of [BtbN/FFmpeg-Builds](https://github.com/BtbN/FFmpeg-Builds) | the GitHub release | the release's `checksums.sha256` (and GitHub's asset digest) | GPL-3.0-or-later (this build; the FFmpeg libraries are separate files) |

Copies found already installed (PATH, Android SDK, WinGet, Scoop, Chocolatey, Homebrew,
system packages) are only run, or copied into Flingport's folder when the user asks; their own
licenses apply.

## Bundled in the Android app (Fling.apk, Play bundle)

| Software | Used for | License |
|---|---|---|
| [AndroidX](https://developer.android.com/jetpack/androidx) Core, AppCompat, Activity, WebKit | system UI compatibility | Apache-2.0 |
| [Material Components for Android](https://github.com/material-components/material-components-android) | themes and widgets | Apache-2.0 |
| [Material Icons](https://github.com/google/material-design-icons) — "settings" (outlined) | the Settings gear | Apache-2.0 |
| [scrcpy-server](https://github.com/Genymobile/scrcpy) v5.0.1, unmodified (`assets/scrcpy-server`) | LIVE and the gamepad: runs on the TV, pushed there over ADB | Apache-2.0, © Genymobile and Romain Vimont |
| Fling Agent (`assets/tv-agent.apk`) and the TV helper (`assets/tv-icons.dex`), built from this repository (`android/tvagent`, `android/tvtool`) | installed / run on the TV only after the person allows it; also in the PC and Mac builds | MIT (this port) |
| Cast Root CA and Eureka Root CA certificates, from [openscreen](https://chromium.googlesource.com/openscreen/) `cast/common/certificate/` | checking that a Cast device is genuine (`CastAuth.java`) | BSD-3-Clause, © The Chromium Authors (public certificates) |
| TV infrared codes (protocol, address, command) from [Flipper-IRDB](https://github.com/Lucaslhm/Flipper-IRDB) `TVs/` | the IR remote's code sets after Haier 2 (`IrProto.java`) | CC0-1.0 |
| Parts of [MagicMirror²](https://github.com/MagicMirrorOrg/MagicMirror) 2.38.0 and 2.33.0 (`legacy.js`), changed (`assets/mm/runtime/`) | runs MagicMirror² modules as widgets; no link to or endorsement by that project | MIT, © Michael Teeuw and contributors |
| The modules of `desktop/mm/modules/`, unmodified | the widgets that come with the app | as listed for `widgets/examples/` below; MMM-FlingportClimate: BSL-1.0 |
| moment 2.31.0 (`assets/mm/vendor/`) | libraries that widgets use | MIT |
| moment-timezone 0.6.4 (`assets/mm/vendor/`) | libraries that widgets use | MIT |
| nunjucks 3.2.4 (`assets/mm/vendor/`) | libraries that widgets use | BSD-2-Clause |
| croner 10.0.1 (`assets/mm/vendor/`) | libraries that widgets use | MIT |
| suncalc 1.9.0 (`assets/mm/vendor/`) | libraries that widgets use | BSD-2-Clause |
| Font Awesome Free 7.3.1 (`assets/mm/vendor/`) | libraries that widgets use | fonts OFL-1.1, CSS MIT |
| Weather Icons 2.1.0 (`assets/mm/vendor/`) | libraries that widgets use | font OFL-1.1, CSS MIT |

The licence texts of the widget parts are in the app too: `android/assets/mm/licenses/`.

The unit test data in `android/test/castauth/` (real Cast device certificate chains and a
signature) also comes from openscreen's `test/data/cast/common/certificate/`, BSD-3-Clause;
it is not part of the app.

## Downloaded only if missing (Android app, LIVE)

| Software | From | Checked against | License |
|---|---|---|---|
| [scrcpy-server](https://github.com/Genymobile/scrcpy) v5.0.1 (`scrcpy-server-v5.0.1`) | the [GitHub release](https://github.com/Genymobile/scrcpy/releases/tag/v5.0.1) | SHA-256 pinned in the app (`ScrcpyProto.SERVER_SHA256`, from the release's `SHA256SUMS.txt`), checked before every use | Apache-2.0, © Genymobile and Romain Vimont |

Since 0.8.5 the APK carries this file itself (`assets/scrcpy-server`, the table above); the
download is only the fallback for a build without it (for example one whose prebuilt files were
removed, as F-Droid does). The app uploads the file, unmodified, to the TV (`/data/local/tmp/`),
where it runs the screen capture for LIVE. A file that doesn't match the pinned hash is deleted
and never run. The scrcpy client in the app (`Scrcpy.java`, `ScrcpyProto.java`) is Flingport's
own code speaking the scrcpy protocol; the only scrcpy code in the APK is that unmodified server.

## Bundled in the macOS app (Flingport.app)

| Software | Used for | License |
|---|---|---|
| [Fling](https://github.com/tatianathevisionary/fling) (the original Swift sources, pinned in `macos/UPSTREAM_REF`, with this port's changes from `macos/Sources/`) | the app itself | BSL-1.0 (the original, `LICENSE-fling.txt`); the port's changes: MIT |
| The browser extension (`Resources/extension/`) | Chrome-family and Firefox builds to install | MIT (this port) |
| Fling Agent and the TV helper (`tv-agent.apk`, `tv-icons.dex`), `tv-cleanup.json` | the TV helper | MIT (this port) |
| The widgets' page and modules (`Resources/widgets/`) | widgets | as in the next section |

The Mac app has no Swift package dependencies. adb, scrcpy, catt and minisign are not bundled:
it uses copies already on the Mac or installs them on request (Homebrew, uv, or minisign's pinned
release, checked by SHA-256).

## Widgets

The page that runs widgets (`widgets/mm-runtime/`) contains the files below; the license texts are
in its `licenses/` folder. Flingport is not connected with the MagicMirror² project.

| Software | Used for | License |
|---|---|---|
| [MagicMirror²](https://github.com/MagicMirrorOrg/MagicMirror) 2.38.0 (commit f138f5b) and 2.33.0 (commit b0c5924), parts, changed | the module API | MIT |
| [Moment.js](https://momentjs.com/) 2.31.0, [Moment Timezone](https://momentjs.com/timezone/) 0.6.4 | dates | MIT |
| [Nunjucks](https://mozilla.github.io/nunjucks/) 3.2.4 | templates | BSD-2-Clause |
| [Croner](https://github.com/hexagon/croner) 10.0.1 | schedules | MIT |
| [SunCalc](https://github.com/mourner/suncalc) 1.9.0 | sun and moon times | BSD-2-Clause |
| [Font Awesome Free](https://fontawesome.com/) 7.3.1 | icons | OFL-1.1 (fonts), MIT (CSS) |
| [Weather Icons](https://github.com/erikflowers/weather-icons) 2.1.0 | icons | OFL-1.1 (font), MIT (CSS) |

The example modules in `widgets/examples/` are unmodified; each folder has its license and a `SOURCE.md`.

| Module | Commit | License |
|---|---|---|
| [weather](https://github.com/MagicMirrorOrg/MagicMirror) | b0c5924 | MIT |
| [MMM-WiFiPassword](https://github.com/TeraTech/MMM-WiFiPassword), with [QRCode.js](https://github.com/davidshimjs/qrcodejs) | 8a5b71d | MIT |
| MMM-FlingportWiFi (this project's own; macOS, `macos/widgets/modules/`) | — | BSL-1.0 |

## Used by other parts

| Software | Used for | License |
|---|---|---|
| [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) | widgets on Windows: the system's copy; if it is missing Flingport offers Microsoft's own installer (go.microsoft.com, its Microsoft signature is checked) | Microsoft's licence terms |
| [PyQt6-WebEngine](https://www.riverbankcomputing.com/software/pyqtwebengine/) / [Qt WebEngine](https://doc.qt.io/qt-6/qtwebengine-index.html) | widgets on Linux: optional, installed on request | GPL-3.0 (PyQt6-WebEngine), LGPL-3.0 (Qt WebEngine, with Chromium's licences) |
| [uv](https://github.com/astral-sh/uv) | Python and catt install (install.ps1, Linux) | Apache-2.0 / MIT |
| [BlueZ](http://www.bluez.org/) | Bluetooth LE remote (Linux) | GPL-2.0 |
| Android SDK build tools | building the Android app | Apache-2.0 |
