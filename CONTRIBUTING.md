# Contributing

Thanks for looking. This is a port of someone else's app, and a TV someone is watching is not a test device — pairing, ADB and Bluetooth all put a prompt on the screen.

You can write issues and pull requests in English or Russian.

## Getting it running

Linux:

```sh
git clone https://github.com/orfixe/flingport.git
cd flingport/linux
./install.sh
```

Windows, from source: double-click `windows\install.cmd`.

macOS: `./macos/build.sh`, then see [macos/README.md](macos/README.md).

Android (needs `ANDROID_HOME`, a JDK 17+, platform android-37):

```sh
cd android
./build.sh
adb install -r Fling.apk
```

The desktop app lives in `desktop/`, not in `linux/`. Linux-only pieces are the installer, the Bluetooth remote and `fling-tui`.

## Tests

Use the commands below. They are the ones in the README, [docs/development.md](docs/development.md) and CI (`.github/workflows/tests.yml`).

### Windows and Linux (the PC app)

```sh
pip install -r windows/requirements.txt catt
cd desktop
bash tests/run-windows.sh             # Windows, in Git Bash; one file: bash tests/run-windows.sh test_keys
bash tests/run-linux.sh               # Linux
```

catt is not in `requirements.txt` (`install.ps1` installs it on its own), but the YouTube Lounge tests import its `casttube`.

On Windows, CI also runs the setup check:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File windows\setup-check.ps1
```

### Linux install and the extra Node tests

CI on Ubuntu also runs:

```sh
node --test extension/tests/urls.test.js
node --test desktop/mm/modules/*/test/*.test.mjs
node desktop/tests/miniapps_ui.mjs
bash linux/make-run.sh "$PWD/dist"
```

Quick checks from [docs/development.md](docs/development.md):

```sh
python3 -m py_compile desktop/*.py linux/*.py
bash -n linux/install.sh linux/make-run.sh linux/fling linux/fling-tui
```

### Android

Plain-JVM checks (no phone, no Android SDK), from the repository root:

```sh
bash android/test/run-checks.sh
```

The app itself (needs the SDK and JDK 17):

```sh
cd android
bash ./gradlew compileGithubDebugJavaWithJavac compilePlayDebugJavaWithJavac processGithubDebugResources
./build.sh
```

### macOS

Needs a Mac. CI builds, then runs the tests in the tree that `build.sh` prepares:

```sh
./macos/build.sh
cd macos/.work/fling
swift test --parallel
```

With the Command Line Tools only (no Xcode), see the `swift test` line in [macos/README.md](macos/README.md).

## Before you send a change

- New text needs both languages. Desktop strings are Russian in `desktop/fling_app.py`, English in `EN_PHRASES` in the same file. The guide is `desktop/fling_help.py`. Android pairs go in `L.java` (and `res/values/strings.xml` plus `res/values-ru/strings.xml` for manifest labels). Extension strings go in every folder of `extension/src/_locales` (the same 31 languages as the app; a word the app has already is taken from `desktop/i18n`).
- Try it on a real TV if you touched casting, the remote, or discovery. Play, pause, volume and the d-pad are the minimum.
- Don't leave a real IP, a TV name, or a home path in code, screenshots or the APK.
- Do not put secrets, signing keys or passwords in the repository, in an issue, or in a pull request.
