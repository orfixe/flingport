# Development

## Layout

```text
desktop/    the app Windows and Linux both run (fling_app.py, fling_platform.py, fling_bridge.py, fling_help.py, sf_icons.py)
windows/    install from source, and the script that builds Fling.exe
linux/      installer, tray launcher, Bluetooth remote, terminal remote
extension/  one source for the Chrome, Firefox and Safari builds
android/    src/app/fling/*.java, flavors/, res/, AndroidManifest.xml, build.gradle.kts, build.sh
docs/       guides and these notes
```

## Windows

```powershell
windows\install.cmd                  # from source into %LOCALAPPDATA%\Fling (uv, Python 3.12, PyQt6, catt, adb)
fling quit; fling                    # restart after copying desktop\*.py to %LOCALAPPDATA%\Fling\app
powershell -ExecutionPolicy Bypass -File windows\build.ps1   # dist\Fling-Setup-<ver>.exe (PyInstaller + Inno Setup)
```

The standalone build runs catt in-process: `Fling.exe --catt <args>` is the bundled catt CLI.

## Browser extension

```sh
python extension/build.py              # dist/chrome, dist/firefox, dist/safari + zips
./extension/safari/build-safari.sh     # on a Mac with Xcode: Safari app wrapper
```

Load `extension/dist/chrome` unpacked in Chrome/Edge, or the Firefox zip from the same
build in `about:debugging`. The installed app already carries the extension in its
`extension` folder. With the desktop app running the popup shows the TV; `curl
http://127.0.0.1:47613/v1/status` shows what the extension sees.

## Pictures

```sh
python docs/screenshots/retake.py          # every picture of the PC panel and the extension, about a minute
```

On Windows, with the app's Python packages, Pillow, and Chrome or Edge. Demo data only. Look at every picture before
it goes to GitHub. The phone: `make_hero_gif.py --phone` with a debug build on an emulator. The Mac: `shoot_mac.sh` and `shoot_mac_hero.sh`.

## Linux

```sh
cd linux && ./install.sh      # packages, catt, venv, launchers, shortcut
fling                          # run (logs: ~/.cache/fling/app.log)
fling quit && fling            # restart after editing ~/.local/share/fling/fling_app.py
```

Quick checks before committing:

```sh
python3 -m py_compile desktop/*.py linux/*.py
bash -n linux/install.sh linux/make-run.sh linux/fling linux/fling-tui
linux/make-run.sh                      # dist/Flingport-Setup-<version>-linux.run
```

The Bluetooth service runs on its own: `python3 linux/bt_remote.py serve`, then
`python3 linux/bt_remote.py status` (log: `~/.cache/fling/bt.log`).

## Android

Requirements: JDK 17 and the Android SDK with `platforms/android-37` and
current build-tools (`ANDROID_HOME`, default `~/Android/Sdk`).

```sh
cd android && ./build.sh       # Gradle (assembleGithubRelease) → zipalign → apksigner
adb install -r Fling.apk
```

On Windows the same script runs in Git Bash with a portable JDK 17 and the SDK in
`%LOCALAPPDATA%\Android\Sdk` (found automatically).

An emulator (AVD) is enough for layout and crash checks: `adb logcat -b crash`.
Note that the emulator reaches devices on your network, so it can trigger prompts on
a real TV.

## Tests

The automated tests are the ones CI runs (`.github/workflows/tests.yml`). Commands for
each system are in [CONTRIBUTING.md](../CONTRIBUTING.md).

## Testing on a real TV

When testing against a TV, remember that several
steps show something on its screen — the pairing code, *Allow debugging?*, Bluetooth
pairing — and that play / pause / stop affect whoever is watching.

## Translations

Every new user-visible string needs English and Russian:

- **Desktop:** strings are written in Russian in `desktop/fling_app.py`; add the English text to
  `EN_PHRASES` in the same file. The built-in guide is `desktop/fling_help.py`.
- **Extension:** `extension/src/_locales/*/messages.json`, all 31 languages of the app: the tests refuse a missing one. `pt_BR` and
  `pt_PT` are the same file, and so are `zh_CN` and `zh` (browsers set to another kind of Chinese fall back to it).
- **Android:** wrap the string in `L.t(...)` and add the pair to `L.java`; labels used
  in the manifest live in `res/values/strings.xml` and `res/values-ru/strings.xml`.

## Releasing

1. Update `CHANGELOG.md` (move items from *Unreleased* to a new version).
   Bump `VERSION` in `desktop/fling_app.py` and `extension/build.py`, and the
   Android `versionName` / `versionCode` in `android/build.gradle.kts`. The same version goes into
   `macos/Info.plist` (with the versionCode as its build number), `linux/aur/PKGBUILD`, the metainfo file
   in `linux/` and `android/fastlane/…/changelogs/<versionCode>.txt` (en-US, ru-RU): `test_versions.py` checks them.
2. Build what you are shipping and open it: `windows\build.ps1 -Official` for the setup
   (builds fling-guard and signs `fling.manifest`), `linux/make-run.sh` for the Linux
   installer, `macos/build-installer.sh` for the Mac zip, `python extension/build.py` so the
   apps can carry the extension, `windows\android-key.ps1 -Build` for the APK (runs
   `android/build.sh` with the release key — keep it, or phones can't update).
   `windows\release.ps1` signs the Mac files only with a proof of their origin: the CI build with
   GitHub's attestation (the `attest` job of `macos-fling.yml`), files built on a Mac with the commit
   and code that `bash macos/tools/release-code.sh` shows there (`-MacDir … -MacCommit … -MacCode …`). It gives no code if a file, or an archive inside it, holds `/Users/<name>` other than Shared and runner.
   Then sign `SHA256SUMS.txt` with `fling-sign` — see
   [SECURITY.md → For the maintainer](../SECURITY.md#for-the-maintainer-releasing).
3. Make sure no personal data is in the code, screenshots or the APK
   (IP addresses, device names, home paths).
4. Attach the seven release files (`windows\release.ps1` gives them these names): `Flingport-Setup-<version>.exe`,
   `Flingport-Setup-<version>-linux.run`, `Flingport-<version>-mac.zip`, `Flingport.apk`,
   `Flingport.app.zip`, `SHA256SUMS.txt` and `SHA256SUMS.txt.minisig`. The extension zips
   stay in the build; they are not release files since 0.13.5.
   Write the notes as you would tell a friend what changed. Do not paste the changelog verbatim if it still mentions drafts, models or review tools.
