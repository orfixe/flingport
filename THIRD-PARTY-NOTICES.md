# Third-party notices

The Fling port uses, and its builds bundle, the software below. Each part keeps its own
license; the full license texts come with each package (in the Windows setup: inside the
`_internal` folder next to each package's metadata, and `scrcpy\LICENSE.txt`).

## Bundled in the Windows setup (Fling.exe)

| Software | Used for | License |
|---|---|---|
| [Python](https://www.python.org/) | the runtime | PSF-2.0 |
| [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) / [Qt 6](https://www.qt.io/) | the UI | GPL-3.0 (PyQt6), LGPL-3.0 (Qt) |
| [catt](https://github.com/skorokithakis/catt) | casting | BSD-2-Clause |
| [PyChromecast](https://github.com/home-assistant-libs/pychromecast) | the lasting Cast connection | MIT |
| [python-zeroconf](https://github.com/python-zeroconf/python-zeroconf) | finding TVs | LGPL-2.1-or-later |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | video links for casting | Unlicense |
| [androidtvremote2](https://github.com/tronikos/androidtvremote2) | the Android TV Remote protocol | Apache-2.0 |
| [pyytlounge](https://github.com/FabioGNR/pyytlounge) | YouTube on the TV | MIT |
| [python-sounddevice](https://github.com/spatialaudio/python-sounddevice) / [PortAudio](http://www.portaudio.com/) | the microphone | MIT |
| [anthropic](https://github.com/anthropics/anthropic-sdk-python) | asking an AI model about commands, once it is set up | Apache-2.0 |
| [httpx2](https://pypi.org/project/httpx2/), [httpcore2](https://pypi.org/project/httpcore2/) (for anthropic) | HTTP | BSD-3-Clause |
| [pydantic, pydantic-core](https://github.com/pydantic/pydantic), [jiter](https://github.com/pydantic/jiter), [truststore](https://github.com/sethmlarson/truststore), [anyio](https://github.com/agronholm/anyio), [docstring-parser](https://github.com/rr-/docstring_parser), [annotated-types](https://github.com/annotated-types/annotated-types), [typing-inspection](https://github.com/pydantic/typing-inspection) (for anthropic) | data and connections | MIT |
| [opentelemetry-api](https://github.com/open-telemetry/opentelemetry-python) (for anthropic; switched off) | required by the package | Apache-2.0 |
| [mcp, mcp-types](https://github.com/modelcontextprotocol/python-sdk) | letting other programs with an AI control the TV (`fling mcp`), once it is switched on | MIT |
| [starlette](https://github.com/Kludex/starlette), [uvicorn](https://github.com/Kludex/uvicorn), [sse-starlette](https://github.com/sysid/sse-starlette) (for mcp; no web server is started) | required by the package | BSD-3-Clause |
| [jsonschema, jsonschema-specifications, referencing](https://github.com/python-jsonschema), [rpds-py](https://github.com/crate-py/rpds), [PyJWT](https://github.com/jpadilla/pyjwt) (for mcp) | required by the package | MIT |
| [python-multipart](https://github.com/Kludex/python-multipart) (for mcp) | required by the package | Apache-2.0 |
| [pywin32](https://github.com/mhammond/pywin32) (for mcp) | Windows handles | PSF-2.0 |
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | spoken commands become text on this computer | Apache-2.0 |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) (inside sherpa-onnx) | runs the speech model | MIT |
| [vosk-model-ru 0.54](https://huggingface.co/alphacep/vosk-model-ru) (not in the installer: downloaded when the microphone is first used) | Russian speech | Apache-2.0 |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) (not in the installer: downloaded when the AI on this PC is switched on) | runs the model below | MIT |
| [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B), [GGUF by Unsloth](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF) (downloaded in the same way) | complex commands on this computer | Apache-2.0 |
| [Moonshine tiny, English](https://github.com/moonshine-ai/moonshine) (not in the installer: downloaded when the microphone is first used) | English speech | MIT |
| [python-lz4](https://github.com/python-lz4/python-lz4) | reading Firefox's session file | BSD-3-Clause |
| [Android platform-tools](https://developer.android.com/tools/releases/platform-tools) (adb) | ADB | [Android SDK License](https://developer.android.com/studio/terms) (the binaries; adb's source is Apache-2.0) |
| [scrcpy](https://github.com/Genymobile/scrcpy) | LIVE: the TV screen and the mouse | Apache-2.0 |
| [SDL 3](https://www.libsdl.org/) (inside scrcpy) | scrcpy's window | Zlib |
| [FFmpeg](https://ffmpeg.org/) (inside scrcpy) | video decoding | LGPL-2.1-or-later |
| [libusb](https://libusb.info/) (inside scrcpy) | USB devices | LGPL-2.1-or-later |
| [WebView2 loader](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.4370.26) (`WebView2Loader.dll`, from the pinned NuGet package) | opening the system's web view for widgets; the WebView2 runtime is part of Windows and not bundled | BSD-3-Clause, © Microsoft Corporation |
| [PyInstaller](https://pyinstaller.org/) bootloader | Fling.exe | GPL-2.0 with the bootloader exception |
| [Inno Setup](https://jrsoftware.org/isinfo.php) | the installer | Inno Setup License |

The Windows build bundles PyQt6 under GPL-3.0; the complete corresponding source of
this port is this repository. scrcpy, SDL, FFmpeg and libusb are shipped unmodified, as
released by the scrcpy project (scrcpy-win64 release zip, checked against its SHA256 sums).
The Android APK carries `scrcpy-server` from the same release, unmodified (Apache-2.0).

## Downloaded on request (Tools window)

When a tool is missing, the Tools window (`desktop/fling_tools.py`) can download it for
the current user into Fling's data folder (`%LOCALAPPDATA%\Fling`, `~/.local/share/fling`).
Flingport does not change these programs and does not redistribute them itself: each archive
comes straight from its publisher over HTTPS and is checked before anything in it runs.

| Software | From | Checked against | License |
|---|---|---|---|
| [Android platform-tools](https://developer.android.com/tools/releases/platform-tools) (adb) | dl.google.com (Google's SDK repository) | the SHA-1 Google lists in `repository2-3.xml` | [Android SDK License](https://developer.android.com/studio/terms) |
| [scrcpy](https://github.com/Genymobile/scrcpy) (with SDL, FFmpeg, libusb and its own adb inside) | the GitHub release | the release's `SHA256SUMS.txt` (and GitHub's asset digest) | Apache-2.0 (scrcpy); see above for the parts inside |

Copies found already installed (PATH, Android SDK, WinGet, Scoop, Chocolatey, Homebrew,
system packages) are only run, or copied into Flingport's folder when the user asks; their own
licenses apply.

## Bundled in the Android app (Fling.apk, Play bundle)

| Software | Used for | License |
|---|---|---|
| [AndroidX](https://developer.android.com/jetpack/androidx) Core, AppCompat, Activity, WebKit | system UI compatibility | Apache-2.0 |
| [Material Components for Android](https://github.com/material-components/material-components-android) | themes and widgets | Apache-2.0 |
| [Material Icons](https://github.com/google/material-design-icons) — "settings" (outlined) | the Settings gear | Apache-2.0 |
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

## Downloaded on first use (Android app, LIVE)

| Software | From | Checked against | License |
|---|---|---|---|
| [scrcpy-server](https://github.com/Genymobile/scrcpy) v5.0.1 (`scrcpy-server-v5.0.1`) | the [GitHub release](https://github.com/Genymobile/scrcpy/releases/tag/v5.0.1) | SHA-256 pinned in the app (`ScrcpyProto.SERVER_SHA256`, from the release's `SHA256SUMS.txt`), checked before every use | Apache-2.0, © Genymobile and Romain Vimont |

The Android app keeps the file in its private storage and uploads it, unmodified, to the TV
(`/data/local/tmp/`), where it runs the screen capture for LIVE. A file that doesn't match
the pinned hash is deleted and never run. The scrcpy client in the app (`Scrcpy.java`,
`ScrcpyProto.java`) is Flingport's own code speaking the scrcpy protocol; the APK contains no
scrcpy code. Downloaded rather than bundled: the server (~720 KB) is several times the
size of the whole APK, and the repository stays free of binaries — the pinned hash makes
the check exactly as strict as bundling would.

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
| [MMM-APOD](https://github.com/grenagit/MMM-APOD) | e1aaee3 | MIT (code); the pictures come from NASA's site when shown and belong to the owners it names |
| [MMM-SolarPicture](https://github.com/grenagit/MMM-SolarPicture) | b662c69 | MIT (code); pictures: courtesy of NASA/SDO and the AIA, EVE, and HMI science teams |
| [MMM-WiFiPassword](https://github.com/TeraTech/MMM-WiFiPassword), with [QRCode.js](https://github.com/davidshimjs/qrcodejs) | 8a5b71d | MIT |
| [MMM-MCHF-Luna](https://github.com/FoggEyez/MMM-MCHF-Luna), with code from [MMM-NightSky](https://github.com/charleswest775/MMM-NightSky) and a Moon image from [NASA's CGI Moon Kit](https://svs.gsfc.nasa.gov/4720/) | 8f06da5 | MIT (code); NASA image: Ernie Wright / NASA / LRO / LROC, no endorsement implied |

## Used by other parts

| Software | Used for | License |
|---|---|---|
| [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) | widgets on Windows: the system's copy; if it is missing Flingport offers Microsoft's own installer (go.microsoft.com, its Microsoft signature is checked) | Microsoft's licence terms |
| [PyQt6-WebEngine](https://www.riverbankcomputing.com/software/pyqtwebengine/) / [Qt WebEngine](https://doc.qt.io/qt-6/qtwebengine-index.html) | widgets on Linux: optional, installed on request | GPL-3.0 (PyQt6-WebEngine), LGPL-3.0 (Qt WebEngine, with Chromium's licences) |
| [uv](https://github.com/astral-sh/uv) | Python and catt install (install.ps1, Linux) | Apache-2.0 / MIT |
| [BlueZ](http://www.bluez.org/) | Bluetooth LE remote (Linux) | GPL-2.0 |
| Android SDK build tools | building the Android app | Apache-2.0 |
