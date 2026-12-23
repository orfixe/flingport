# Packaging licences

What each FlingPort build carries, under which licence, and what that means for every way the
builds are (or could be) distributed. Checked on 2026-12-20 against the tree at `a44d6d9`, the
installed 0.13.1 Windows build and the PyPI metadata of the exact versions the Windows build
resolves. This is an engineering review, not legal advice.

The per-component list with links is [THIRD-PARTY-NOTICES.md](../THIRD-PARTY-NOTICES.md); how to
publish each package is [packages.md](packages.md).

## Summary

| Build / channel | Verdict | Conditions |
|---|---|---|
| Windows setup (`Flingport-Setup-<v>.exe`) | **OK, with one open problem** | GPL-3.0 as a whole (PyQt6); licence texts in `licenses\` (added here); **Google's platform-tools inside: not licensed for redistribution** (see 1) |
| winget (links to the same setup) | OK as far as the setup is | the same; winget only points at the GitHub asset |
| Linux `.run` | OK | ships only the port's own code (MIT) and the two TV helpers built from it |
| Linux .deb / AppImage / AUR (recipes) | OK | they redistribute PyPI packages (catt, pychromecast, zeroconf, androidtvremote2, protobuf, cryptography, pyytlounge, …: MIT / Apache-2.0 / BSD / LGPL-2.1 for zeroconf) with their licence files in `*.dist-info`; the AppImage also CPython (PSF) and PyQt6 + Qt (GPL-3.0 / LGPL-3.0: the image as a whole is then GPL-3.0, like the Windows setup) |
| Docker image (ghcr.io) | OK | Debian/Python base image: their sources are Debian's and python.org's |
| macOS `Flingport-<v>-mac.zip` / `Flingport.app.zip` | OK | BSL-1.0 (original Fling) + MIT; licence texts now inside the app (added here) |
| Homebrew tap | OK | points at the same zip |
| Android APK (GitHub), Play bundle | OK | Apache-2.0 / BSD texts now inside the APK (added here) |
| F-Droid | OK legally; **not buildable as is** | the `fdroid` flavour (added) + prebuilt files rebuilt or removed, see packages.md |
| IzzyOnDroid | OK | takes the GitHub APK as it is |
| Browser stores (Chrome, Edge, Firefox) | OK | the extension is the port's own code only |

## 1. Problems found

1. **Android platform-tools (adb) in the Windows setup.** `windows/build.ps1` downloads
   `platform-tools-latest-windows.zip` from Google and puts `platform-tools\` (adb.exe,
   AdbWinApi.dll, AdbWinUsbApi.dll, fastboot.exe, …) into every setup. Those binaries come under the
   [Android SDK License Agreement](https://developer.android.com/studio/terms) (2021-07-27), whose
   §3.4 says: *"Except to the extent required by applicable third party licenses, you may not copy
   (except for backup purposes), modify, adapt, redistribute … the SDK or any part of the SDK."*
   §3.5 carves out "components of the SDK licensed under an open source software license", and adb's
   source in AOSP is Apache-2.0 — that is the argument projects such as scrcpy (whose Windows zip also
   carries Google's adb.exe) rely on. It is an argument, not a grant: Google ships these particular
   binaries under the SDK licence, and `AdbWinUsbApi.dll` / `AdbWinApi.dll` (the USB driver API) are not
   obviously AOSP-built. **The safe choice is not to bundle them.** This branch adds
   `windows\build.ps1 -NoPlatformTools`: the build leaves the folder out, and FlingPort already
   downloads the official zip from dl.google.com for the user (Connection / Tools, SHA-1 checked
   against Google's repository index) the first time ADB is needed — the user then gets it from Google
   under Google's terms. The default build is unchanged until the maintainer decides; the decision
   carries over to winget, which installs the same setup.
   The zip also holds GPL-2.0 programs (`mke2fs.exe` from e2fsprogs, `make_f2fs*.exe` from
   f2fs-tools, per its `NOTICE.txt`): shipping them would oblige the release to offer their source
   (GPLv2 §3). FlingPort only runs adb, so `build.ps1` now keeps just `adb.exe`, `AdbWinApi.dll`,
   `AdbWinUsbApi.dll`, `NOTICE.txt` and `source.properties` — that removes the GPL obligation, not
   the SDK-licence question.
   scrcpy's own copy of adb is already left out of the setup. The Linux `.run`, the Mac app and the
   Android app never bundle adb (the Android app has its own ADB client).

2. **Most licence texts were missing from the Windows build.** `THIRD-PARTY-NOTICES.md` said "the full
   license texts come with each package (inside `_internal`)", but PyInstaller keeps the `.dist-info`
   of only a few packages: the installed 0.13.1 has texts for catt, yt-dlp, cryptography, lz4, attrs,
   click — and none for PyQt6 (GPL-3.0, which must be accompanied by its text), Qt (LGPL-3.0),
   zeroconf (LGPL-2.1), certifi (MPL-2.0), the Apache-2.0 packages (androidtvremote2, aiohttp & co,
   requests; Apache §4(a) requires a copy of the licence) or Python itself. **Fixed:**
   `tools/collect_licenses.py` (run by `build.ps1`) copies every package's own licence files and
   Python's `LICENSE.txt` into `licenses\` with an `INDEX.txt`; `fling.iss` treats `licenses` as one of
   FlingPort's own folders, so an update replaces it whole (fling-guard would count a stale file as
   tampering). Checked against a venv of the exact versions: 40 packages, none without a licence file.

3. **The Android APK carried no licence texts** for AndroidX / Material (Apache-2.0), the bundled
   `scrcpy-server` (Apache-2.0) or openscreen's Cast root certificates (BSD-3-Clause, whose clause 2
   asks for the notice "in the documentation and/or other materials" of a binary distribution);
   `packaging { resources.excludes += "META-INF/**/LICENSE*" }` drops the libraries' own copies.
   **Fixed:** `build.gradle.kts` generates `assets/licenses/` (LICENSE, NOTICE, CREDITS.md,
   THIRD-PARTY-NOTICES.md, `android/licenses/Apache-2.0.txt`, `android/licenses/openscreen-BSD-3-Clause.txt`).
   Still recommended (app code, not done here): an "Open-source licences" item in Settings → About that
   shows them.

4. **The macOS app carried no LICENSE / NOTICE.** BSL-1.0 does not require its notice in
   machine-executable form, but the port's MIT licence and the bundled MIT/OFL mini app files do.
   **Fixed:** `macos/build.sh` copies LICENSE, NOTICE, CREDITS.md, THIRD-PARTY-NOTICES.md and
   `LICENSE-fling.txt` into `Contents/Resources/licenses/` (before signing, so the signature covers them).

5. **THIRD-PARTY-NOTICES.md was out of date.** It said the Android app *downloads* scrcpy-server and
   "contains no scrcpy code"; the APK has carried `assets/scrcpy-server` since 0.8.5. The ~25
   transitive Python packages in Fling.exe (aiohttp, cryptography + OpenSSL, protobuf, requests,
   certifi, …), Python's own bundled libraries and the VC++ runtime were not listed, nor the Mac app's
   contents. CREDITS.md called platform-tools Apache-2.0. **Fixed** in both files.

6. **`LICENSE` said "Public release of this port is pending their permission"**, while NOTICE,
   CREDITS.md and the README say the port is made with the authors' permission and the original is
   BSL-1.0 since 2026-11-26. **Fixed:** LICENSE now says the port is made and released with their
   permission.

7. **platform-tools (adb) stays in the Windows setup** — the maintainer's decision (2026-12-20). Only
   `adb.exe`, its two DLLs and `NOTICE.txt` are shipped; `-NoPlatformTools` remains for a build
   without it. **Since 2026-12-23 the app is ready for that build:** *Connect* fetches adb from Google by itself
   when there is none and goes on, a PC without internet is told so in plain words, and after an update that took the bundled
   adb away it is fetched once for people who used ADB (`need_adb`, `adb_after_update` in `fling_tools.py`). A setup built
   this way has not been tried yet; the default build is unchanged.

## 2. Per component

### Windows setup

| Part | Licence | Redistribution |
|---|---|---|
| Port's code (`desktop/`, `guard/`, `windows/`) | MIT | yes |
| PyQt6 6.12 | GPL-3.0-only | yes, under GPL-3.0: the whole Fling.exe is then conveyed under GPL-3.0 (MIT is compatible). Corresponding source: this repository (tag) + the PyPI sdists of the versions in `licenses\INDEX.txt`. GPLv3 §6(d) allows pointing to them; keeping a copy for each release is the stricter choice |
| Qt 6 (PyQt6-Qt6 wheel) | LGPL-3.0 (+ Qt's third-party parts: harfbuzz, freetype, libpng, pcre2, zlib, md4c, …) | yes: separate DLLs in `_internal\PyQt6\Qt6\bin` the user can replace; LGPL text in `licenses\`; source at download.qt.io. The wheel ships only the LGPL text, not Qt's third-party attributions: THIRD-PARTY-NOTICES links [Licenses used in Qt](https://doc.qt.io/qt-6/licenses-used-in-qt.html) |
| PyQt6-sip | BSD-2-Clause | yes |
| python-zeroconf | LGPL-2.1-or-later | yes: it is in the PYZ archive, but the whole application's source and build script are public, so a user can rebuild with a modified zeroconf (LGPL-2.1 §6(a)) |
| certifi | MPL-2.0 | yes, unmodified; the source form is `cacert.pem` itself |
| catt | BSD-2-Clause (its PyPI classifiers also say "Other/Proprietary", a metadata slip; the LICENSE file is BSD-2) | yes |
| yt-dlp | Unlicense | yes |
| pychromecast, pyytlounge, casttube, ifaddr, attrs, urllib3, charset-normalizer, sounddevice + PortAudio | MIT | yes |
| androidtvremote2, aiohttp (+ llhttp MIT), aiosignal, frozenlist, multidict, propcache, yarl, aiofiles, requests | Apache-2.0 | yes, with the licence text and NOTICE files (now in `licenses\`) |
| cryptography (+ OpenSSL 3, statically linked) | Apache-2.0 OR BSD-3-Clause; OpenSSL Apache-2.0 | yes |
| protobuf, click, idna, pycparser, lz4 | BSD-3-Clause | yes |
| cffi | MIT-0 | yes |
| typing_extensions, aiohappyeyeballs | PSF-2.0 | yes |
| Python 3.12 (+ OpenSSL, libffi, SQLite, expat, zlib, bzip2, xz) | PSF-2.0 and theirs | yes, `LICENSE.txt` now in `licenses\` |
| VCRUNTIME140(_1).dll | Microsoft Visual C++ redistributable terms | yes (listed as redistributable code) |
| PyInstaller bootloader | GPL-2.0 with the bootloader exception | yes, the exception covers any licence for the app |
| WebView2Loader.dll | BSD-3-Clause, © Microsoft | yes, licence file already shipped (`_internal\mm\WebView2Loader-LICENSE.txt`) |
| scrcpy win64 release (scrcpy, scrcpy-server, SDL3, FFmpeg, libusb) | Apache-2.0 (scrcpy, scrcpy-server); Zlib (SDL3); LGPL-2.1-or-later (FFmpeg, libusb) | yes, unmodified as released (separate DLLs; sources at their projects); `scrcpy\LICENSE.txt` shipped |
| **Android platform-tools** | **Android SDK License** | **see problem 1** |
| fling-guard (Rust: minisign-verify, sha2, windows-sys, …) | MIT / Apache-2.0 / MIT OR Apache-2.0 | yes (statically linked; all permissive) |
| Inno Setup | Inno Setup License | yes, the setup stub may be distributed freely |
| Mini apps' page and modules (`mm\`) | MIT, BSD-2, OFL-1.1 (fonts), BSL-1.0 | yes, texts in `mm\licenses\` and each module's folder |

### Linux `.run`

Only `desktop/*.py`, `desktop/mm/` (with its licence texts), `linux/*`, `tv-icons.dex`, `tv-agent.apk`
(built from `android/tvtool`, `android/tvagent`, MIT), `tv_adb_howto.webp`, `tv_adb_howto_en.webp` (from `android/res/raw`) and the four notice files. `install.sh` installs
PyQt6, lz4, adb, scrcpy from the user's own distribution or PyPI / the publishers, on the user's
machine — FlingPort does not redistribute them. Fine for any channel that ships this file.

### Docker image (`linux/Dockerfile`, ghcr.io/orfixe/flingport)

`python:3.13-slim` (Debian 13 + CPython) + `less` + catt from PyPI + `fling-tui` (MIT). Publishing the
image is distributing Debian's GPL packages in binary form; their sources are in Debian's archive
(snapshot.debian.org keeps every version), which is the accepted practice for images built on
official bases. Minor: the image carries no copy of LICENSE / NOTICE (the build context is `linux/`);
`fling-tui` has the SPDX header.

### macOS

The original Fling sources (BSL-1.0, pinned commit) with the port's patched files (MIT), no Swift
package dependencies, plus the extension, the TV helpers and the mini apps' files. adb, scrcpy, catt
and minisign are not bundled. BSL-1.0 and MIT allow any redistribution, including through a
Homebrew tap. Ad-hoc signing is not a licence matter, but it decides which channels accept the app
(packages.md).

### Android

AndroidX Core/AppCompat/Activity/WebKit and Material Components (Apache-2.0, no Google Play
Services, no Firebase, no proprietary SDK), the mini apps' JS/CSS/fonts (MIT, BSD-2, OFL-1.1),
scrcpy-server (Apache-2.0, unmodified), the TV helpers (MIT, built from this repository), public
Cast root certificates (BSD-3), Flipper-IRDB codes (CC0). All free software: suitable for F-Droid's
inclusion policy as far as licences go. The obstacles there are about building from source, not
licences (packages.md → F-Droid).

### Browser extension

`extension/src` is the port's own code and icons; no third-party libraries. Any store is fine.

## 3. Trademarks and names

"Chromecast", "Google TV", "Android", "YouTube", "Samsung", "LG", "Roku", "Philips", "Panasonic" are
used only to say what FlingPort works with (nominative use); store listings must not use their logos
or suggest endorsement. The Android robot attribution (CC BY 3.0) is in CREDITS.md. "Fling" and the
Fling logo are the original authors'; the port uses them with their permission (CREDITS.md) — keep
that credit in every store listing (the drafts in this branch do).
