# Packages

Where Flingport can be installed from besides GitHub Releases, what is prepared in this repository
for each, and what a maintainer does to publish it. Nothing here is submitted automatically: every
store or package index is a deliberate, manual step. The licence side of each format is in
[packaging-licenses.md](packaging-licenses.md).

Every package below reuses the files of a GitHub release as they are — the ones `windows/release.ps1`
signed in `SHA256SUMS.txt` — so a package never carries a build of its own (F-Droid is the one
exception: it builds from source).

| Format | Status | In the repository | Uses the release file |
|---|---|---|---|
| **winget** | ready to submit | `windows/winget/` | `Flingport-Setup-<v>.exe` |
| **Homebrew** (own tap) | ready to publish | `macos/homebrew/flingport.rb` | `Flingport-<v>-mac.zip` |
| **IzzyOnDroid** | ready to request | `android/fastlane/` (store texts) | `Flingport.apk` |
| **F-Droid** | draft, needs a test build | `android/fdroid/app.fling.yml`, flavour `fdroid` | builds from the tag |
| **Chrome Web Store / Edge Add-ons / Firefox AMO** | ready to upload | — | `flingport-chrome-<v>.zip`, `flingport-firefox-<v>.zip` |
| Google Play | existing (flavour `play`) | `android/flavors/play` | `Fling-play.aab` |
| Docker / GHCR | existing (`docker.yml`) | `linux/Dockerfile` | — |

## Filling in the manifests

The templates hold `${VERSION}`, `${VERSION_CODE}` and `${SHA256:<release file>}`.
`tools/package_manifests.py` fills them from a release's `SHA256SUMS.txt` and writes the result to
`dist/packages/` (git-ignored):

```sh
# after windows/release.ps1 (it runs this itself at the end, from dist/release/SHA256SUMS.txt)
python tools/package_manifests.py
# for a release already on GitHub: downloads SHA256SUMS.txt and checks its signature with
# fling-guard (built here, on PATH or the installed Flingport) or minisign
python tools/package_manifests.py --tag v0.13.1
```

```
dist/packages/winget/manifests/o/orfixe/Flingport/<v>/*.yaml
dist/packages/homebrew/Casks/flingport.rb
dist/packages/fdroid/metadata/app.fling.yml
```

A hash is only ever taken from the signed list, never computed from a download, so a package can't
point at a file the release key did not sign.

## winget (Windows)

Prepared: `windows/winget/` — version, installer and en-US / ru-RU locale manifests (schema 1.10).
The installer manifest says what the setup is: Inno Setup, per-user (`Scope: user`, no UAC), product
code `{6F1C2B9E-…}_is1` from `fling.iss`, the `fling` command and the `.apk` menu. Flingport keeps
updating itself after a winget install (it runs the same setup over the same uninstall entry), and
winget sees the new version there.

Before the first submission:
- Decide about Google's platform-tools in the setup (packaging-licenses.md, problem 1): winget
  distributes whatever the setup contains. To leave them out, build the release with
  `windows\release.ps1 -NoPlatformTools` (it passes the switch to `build.ps1`).
- The setup is not Authenticode-signed. winget accepts that, but its validation pipeline and
  SmartScreen may hold it up; a code-signing certificate fixes both.

To publish a version:
1. `python tools/package_manifests.py --tag v<v>` (or take `dist/packages` from `release.ps1`).
2. Check it: `winget validate --manifest dist\packages\winget\manifests\o\orfixe\Flingport\<v>` and,
   once, `winget settings --enable LocalManifestFiles` (admin) then
   `winget install --manifest <that folder>` on a test machine.
3. Fork [microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs), copy the folder to
   `manifests/o/orfixe/Flingport/<v>/`, open a pull request (one version per PR). The first one gets a
   human review; later ones are usually merged by the bots.
   For later versions `wingetcreate update orfixe.Flingport --version <v> --urls <setup URL> --submit`
   does steps 1–3 in one go (it hashes the download itself — compare with `SHA256SUMS.txt`).

## Homebrew (macOS, own tap)

Prepared: `macos/homebrew/flingport.rb`, a cask for a tap of the project's own. It downloads
`Flingport-<v>-mac.zip` and runs the installer script that is inside it (`macos/install.sh`), the same
way "Flingport Installer.app" does: the app is checked against the release's signed `SHA256SUMS.txt`
and installed to `~/Applications/Flingport.app` with its install receipt, so the macOS guard enforces
as after a normal install. `brew uninstall` quits and removes the app; `brew uninstall --zap` also
removes settings, caches and logs (the Keychain items only `macos/uninstall.sh` removes).

Not for the main `homebrew/cask` repository: Homebrew requires casks there to pass Gatekeeper, and
Flingport is signed ad hoc, not with a Developer ID and notarized. That needs an Apple Developer
Program membership; until then, a tap.

To publish:
1. Once: create the public repository `orfixe/homebrew-tap` with a `Casks/` folder.
2. Each release: `python tools/package_manifests.py --tag v<v>`, copy
   `dist/packages/homebrew/Casks/flingport.rb` into the tap, commit, push.
3. Test on a Mac: `brew tap orfixe/tap && brew install --cask flingport`, then
   `brew audit --cask --strict orfixe/tap/flingport` and `brew style orfixe/tap`.

Users then install with `brew install --cask orfixe/tap/flingport`.

## IzzyOnDroid (Android)

[IzzyOnDroid](https://apt.izzysoft.de/fdroid/) is an F-Droid repository that ships the developer's own
APK from GitHub Releases, signed with the project's key. It fits Flingport as it is: free licences, no
proprietary libraries or trackers, the APK attached to every release. The GitHub APK's self-update
stays (IzzyOnDroid allows it and may tag it); the guard's signer pin keeps working because the APK is
the same.

Prepared: `android/fastlane/metadata/android/` — title, short and full description (en-US, ru-RU),
the changelog for versionCode 61 and a phone screenshot. IzzyOnDroid (and F-Droid) read these from the
tag. For each new release add `changelogs/<versionCode>.txt` (500 characters at most).

To publish: open an "app inclusion request" in IzzyOnDroid's
[GitLab repository](https://gitlab.com/IzzyOnDroid/repo/-/issues) with the repository URL and the
APK's asset name (`Flingport.apk`). Updates then come by themselves from new releases.

## F-Droid (Android)

F-Droid builds the app from source on its own server and signs it with its own key. Licences are not
the obstacle (all of the APK is free software); building is:

- **Flavour.** The GitHub build updates itself from GitHub and pins its signing key (Guard), and the
  Play build drops user widgets and the exact alarm. This branch adds a flavour `fdroid` to
  `android/build.gradle.kts`: the Play build's no-op Updater, no REQUEST_INSTALL_PACKAGES, user widgets
  on, exact alarm kept, and an empty signer pin (F-Droid's key would otherwise be refused). Not built
  here (no Android SDK on this machine): run `./gradlew assembleFdroidRelease` once before submitting.
- **Prebuilt files in `android/assets/`.** F-Droid's scanner refuses binaries in the source.
  The draft `android/fdroid/app.fling.yml` removes them and:
  - `scrcpy-server` — leaves it out: the app then downloads exactly v5.0.1 from scrcpy's GitHub
    release on first LIVE use and checks the pinned SHA-256 (`Scrcpy.java`). F-Droid reviewers may ask
    for it to be built from scrcpy's source instead; a rebuilt server would not match the pinned hash.
  - `tv-icons.dex`, `tv-agent.apk` — rebuilds them from `android/tvtool` and `android/tvagent`.
    Caveats: `tvagent/build.sh` calls `python` (F-Droid's server may have only `python3`), and the
    rebuilt Fling Agent is signed with a throw-away key, so on a TV that already has the agent signed
    with the release key (installed by the GitHub APK or the PC app) Android refuses it as an update
    — the app has to uninstall the old agent first, which it does not do today.
- **Anti-feature.** The draft declares `NonFreeNet` (YouTube's Lounge service).

To publish: build locally with `fdroid build -v -l app.fling` in a checkout of
[fdroiddata](https://gitlab.com/fdroid/fdroiddata) with `metadata/app.fling.yml` from
`dist/packages/fdroid/`, fix what fails, then open a merge request there. Until the two caveats are
solved, IzzyOnDroid is the simpler Android store.

## Browser stores

The extension zips of every release are store-ready (Manifest V3; Firefox 128+ with its gecko id).
- **Chrome Web Store** — a developer account (one-time fee), upload `flingport-chrome-<v>.zip`, fill
  the privacy form: the permissions are `tabs`, `activeTab`, `scripting`, `storage`, `contextMenus`,
  `alarms`, the host `http://127.0.0.1/*` (the Flingport app on the same computer) and optional
  YouTube hosts; no data leaves the computer.
- **Microsoft Edge Add-ons** — the same zip, through Partner Center (free).
- **Firefox AMO** — upload `flingport-firefox-<v>.zip`. `extension/build.py` strips comments, which AMO
  counts as processed code: attach a source zip of `extension/` and `tools/strip_comments.py` with
  the one-line build command. AMO can also sign it "unlisted" for self-distribution, which would make
  the GitHub zip installable permanently in release Firefox.

## Not packaged, and why

| Format | Why not (now) |
|---|---|
| **Scoop** | Scoop unpacks installers instead of running them. Flingport's setup does real work (Start menu, Send to, the `.apk` menu, PATH, autostart, moving the old version aside for the guard), and the app updates itself by running the setup, which would install a second copy outside Scoop's folder. Legally fine; winget covers the same users without these problems. |
| **Chocolatey** | Legally fine, but it duplicates winget, every version goes through human moderation, and Chocolatey runs elevated while the setup is per-user (it would install into the admin's profile when that is another account). Worth it only if users ask. |
| **Microsoft Store** | Needs an Authenticode-signed installer (EXE/MSI submission) or an MSIX package; Flingport has no code-signing certificate. |
| **homebrew/cask** (main repo), **Mac App Store** | Homebrew's main repository and Apple require a Developer ID signature and notarization; the App Store also requires the sandbox, which rules out running adb, scrcpy and catt. |
| **Linux: .deb, .rpm, AUR, AppImage, Flatpak, Snap** | No licence problem — everything involved is free software. Technical: the Linux app assumes the per-user install of `linux/install.sh` — it restarts itself and writes its autostart entry as `~/.local/bin/fling` (`fling_platform.py`), keeps catt in `~/.local/share/fling/venv`, and its Python dependencies catt, pychromecast, androidtvremote2 and pyytlounge are not in Debian/Fedora repositories. A system package needs those paths made configurable first (app code); Flatpak also needs host networking for mDNS, D-Bus access to BlueZ, read access to the Firefox profile and KDE's shortcut settings, which Flathub reviews closely. The `.run` and the Docker image cover Linux meanwhile. |
| **Any channel that would ship Google's platform-tools elsewhere** | See packaging-licenses.md, problem 1: Flingport downloads them from Google for the user instead. |
