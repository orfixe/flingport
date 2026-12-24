# Security

FlingPort is open source: anyone can read it, build it and change it. That is a feature —
but it also means anyone can build a copy with something bad inside and call it "FlingPort".
This page explains how to tell the real releases apart, what FlingPort does to protect
itself on your computer, and how to report a problem.

## Report a vulnerability

Please **do not open a public issue**. Report it privately through GitHub Security
Advisories: *Security → Report a vulnerability* on the repository page. You will get an
answer within a few days. Please include the version, the OS and the steps to reproduce.
Do not attach TV keys, passwords, or logs that contain them.

## Supported versions

Fixes go into the latest release; older versions are not patched. If you found the
problem in an older version, please check that the latest release still has it.

## Is my copy the real FlingPort?

Only files from the **Releases page of `orfixe/flingport`** are official. Every release
carries `SHA256SUMS.txt` and its signature `SHA256SUMS.txt.minisig`, made with the
FlingPort release key. The secret half of that key exists only on the maintainer's machine —
not in this repository, not in CI, not in any cloud. A second, spare key has its place in
[`security/fling-spare.pub`](security/fling-spare.pub); while that file holds no key, it accepts
nothing (see [The spare key](#the-spare-key)).

Release public key (minisign / Ed25519):

```
untrusted comment: minisign public key: 2532E17649C7EA66
RWRm6sdJduEyJc2SZt5ee5tDKKaWvAoJcDttUeHJh1wve7upw8c0p5AJ
```

Check a download on **any OS** with [minisign](https://jedisct1.github.io/minisign/)
(`winget install jedisct1.minisign`, `brew install minisign`, `apt install minisign`):

```sh
minisign -Vm SHA256SUMS.txt -p fling-release.pub   # the list is genuine
sha256sum -c SHA256SUMS.txt --ignore-missing       # your file is on the list
```

or with FlingPort's own tool: `fling-guard verify SHA256SUMS.txt`. On a Mac, `macos/install.sh`
does this by itself before it installs anything (see below).

A copy that fails this check — or comes from anywhere else — is not FlingPort, whatever it
calls itself. Forks are welcome, but they are signed with *their* key (or none), and
they must not use the FlingPort release key or claim to be the official build.

## What protects you after the install (Windows)

`fling-guard.exe`, "FlingPort Guard" in Task Manager (source in [`guard/`](guard/), Rust, ~0.5 MB on disk, ~2 MB of RAM)
starts together with FlingPort:

1. **Signed file list.** The setup contains `fling.manifest` — the SHA-256 of *every*
   file of the install — signed with the release key. On every start the guard checks the
   signature, then compares all files in the background at low priority. A changed file,
   an added DLL or script, or a junction → FlingPort is closed and you are told what changed.
   FlingPort checks the guard itself against the same list before starting it.
2. **Every program FlingPort starts is checked.** FlingPort runs inside a Windows Job Object;
   Windows reports each new process to the guard at once. It may run only if it is
   - a file of the signed list with the same hash (adb, scrcpy…), or
   - in a folder only an administrator can write (System32, Program Files), or
   - a tool from the Tools window (adb, scrcpy) registered with its exact path and
     SHA-256 when it was installed with the publisher's checksum, found in a standard
     place (Android SDK, PATH, WinGet…) or picked by you — the same bytes only, or
   - signed by its publisher (Authenticode).

   Anything else — a miner dropped into `%TEMP%`, an unsigned helper — is stopped
   immediately and you get a warning. Processes cannot leave the job.
3. **CPU watchdog.** A process started by FlingPort that keeps more than 30% of the whole
   machine for 90 s is stopped (FlingPort itself is only reported, never killed).
4. Log: `%LOCALAPPDATA%\Fling\logs\guard.log`.

Builds from source (no signed list) run the same checks in **report-only** mode.

### Honest limits

- Software running as *your* Windows user can, in principle, replace all of FlingPort's
  files at once, the guard included. The guard detects partial tampering, bad updates and
  programs dropped next to FlingPort — it is not an antivirus. Keep Windows Defender on.
- If a release key ever leaked, its signatures would no longer prove anything. What happens then is
  described in [The spare key](#the-spare-key).
- Code signing with an Authenticode certificate (SmartScreen reputation) is planned.

## yt-dlp between releases (Windows and Linux)

Sites change more often than FlingPort is released, so yt-dlp, which finds the video on a page, is
updated on its own (`desktop/fling_ytdlp.py`). About once a day FlingPort looks for a new release:

1. **Only yt-dlp's stable releases**, from `github.com/yt-dlp/yt-dlp`. Nightly builds and forks are
   refused, also when they are signed with the same key.
2. **Signature and checksum.** `SHA2-256SUMS` must carry a good OpenPGP signature (RSA-4096) of
   yt-dlp's own release key, whose fingerprint is written in the code:
   `AC0C BBE6 848D 6A87 3464 AF4E 57CF 6593 3B5A 7581`. The file must have the SHA-256 from that list,
   and the version inside it must be the one that was announced. If the key changes, updates stop until
   a FlingPort release brings the new one.
3. **Nothing unchecked runs.** The file is Python source in a zip. It is read into memory, checked, and
   imported from those same bytes; the check is repeated for every cast. It runs inside the `Fling.exe`
   helper that casts links anyway, so there is no new program for the guard to allow, and the guard's
   rules and the signed file list are unchanged.
4. **Two days of waiting** after a release was signed, so that a bad one can be noticed and withdrawn.
   *Check for updates* in Settings doesn't wait.
5. **One step back.** A version that doesn't start here is dropped. When it fails on a link that the
   version before it can open, that one plays the link; the second time FlingPort goes back to it for good.

Off switch: *Settings → About → Update the video finder for websites*. It deletes the downloaded copy, and
the yt-dlp of the FlingPort release is used again.

Honest limits:

- This trusts yt-dlp's release key in addition to FlingPort's. yt-dlp signs in its own GitHub Actions, so
  whoever takes over that project can sign a release. The two days are the only protection against that.
- yt-dlp has the rights of your user account, as before.
- The download itself is not in FlingPort's signed list. Software running as your user can delete it or
  put an older signed yt-dlp there (not older than the built-in one), but not a changed one.

## What protects you after the install (macOS)

There is no separate guard process on the Mac: the checks are built into FlingPort itself
(Swift, `macos/Sources/FlingKit/Guard/`) and use what macOS provides — code signatures
(Security framework), the hardened runtime and the process tree (libproc).

1. **Checked install.** `macos/install.sh` downloads `Fling` + `Info.plist` (or the zip),
   `SHA256SUMS.txt` and `SHA256SUMS.txt.minisig`, checks the signature with the release key
   above and every file's SHA-256 against the list. Anything that doesn't match → nothing is
   installed. The check uses `minisign` (installed with Homebrew when it's missing), or the
   FlingPort that is already installed and verified (`Fling --verify-release`, a built-in
   minisign verifier: Ed25519 from CryptoKit, BLAKE2b in Swift). It also refuses a release
   older than the installed one. `FLING_PORT_UNVERIFIED=1` skips the check for a build you made
   yourself.
2. **Self check at every start.** The whole app bundle must pass a strict code-signature check
   (a changed, added or removed file breaks it), signed ad-hoc or by this Mac's own
   "FlingPort Local" identity. A verified install carries a sealed receipt, and the SHA-256 of
   the signed program is kept in `~/Library/Application Support/Fling Port/install.plist`;
   the program on disk must still have it. A problem → you are told what is wrong and FlingPort
   Port quits.
3. **Every program FlingPort starts is checked first** — catt, osascript, openssl, and the
   tools added later (adb, scrcpy, tailscale, brew). The path is resolved to the real file
   (links in `~/.local/bin` or `/opt/homebrew/bin` are judged by what they point to). It may run
   only if it is
   - in a folder only an administrator can change (owned by root all the way up: `/usr/bin`,
     `/bin`, root-installed `/usr/local/bin`…), or
   - signed by Apple, a Developer ID or the Mac App Store (checked offline), or
   - a program you allowed: unsigned programs (Homebrew builds, uv's Python…) are shown with
     their path and SHA-256 and run only after you click *Allow*; FlingPort remembers those
     exact bytes and asks again when they change (after `brew upgrade`). The Tools window
     registers the tools it installs the same way, with the publisher's checksum where there is
     one. List: `~/Library/Application Support/Fling Port/trusted-tools.json`.
   - Scripts: the interpreter (`#!`, also `/usr/bin/env python3`) passes the same rules, and the
     script file itself must be in an admin-only folder or allowed by its hash — `catt` (a
     Python script from uv) is allowed together with its Python.

   Unsigned code in a temporary folder (`/tmp`, `/var/folders`, `~/Downloads`, caches, the
   Trash, other volumes) is refused outright. Every 5 s FlingPort also looks at all processes
   below it: one started *by* its programs that these rules refuse is stopped (except below an
   installer run such as `brew install`).
4. **CPU watchdog.** A process started by FlingPort that keeps more than 30% of the whole
   machine (all cores) busy for 90 s is stopped and you are told. FlingPort itself is never
   stopped.
5. **Hardened runtime.** The app is signed with `--options runtime`: no code injection through
   `DYLD_*` variables, no unsigned libraries, no debugger attach. Only two exceptions are
   granted: the microphone (voice search) and Apple Events (reading the browser's tab).
6. Log: `~/Library/Logs/Fling Port/guard.log` (1 MB, two older files kept).

Builds from source (`./macos/build.sh`, no verified receipt) run the same checks in
**report-only** mode: everything is logged, nothing is refused or stopped
(`defaults write app.orfixe.flingport guardMode enforce` turns enforcing on).

### Honest limits (macOS)

- Software running as *your* macOS user can replace the whole app, re-sign it ad-hoc, and
  rewrite the receipt, the install record and the list of allowed programs. The checks catch
  partial tampering, bad downloads and programs dropped next to FlingPort's tools — not malware
  that already owns your account. Keep macOS up to date and XProtect on.
- **No Gatekeeper, no notarization.** Those need an Apple Developer ID (a paid Apple
  account), which this port doesn't have: the app is signed ad-hoc or with a self-made local
  identity, so macOS itself vouches for nothing. That's why `install.sh` downloads with
  `curl` (no quarantine) and checks the release signature itself.
- Child processes are checked by the file they start from, not by what they load: a Python
  you allowed can run any Python code, a script's imports aren't hashed. Programs FlingPort
  didn't start are not watched. Checks happen just before the start (and every 5 s for
  grandchildren), so a file swapped in between can slip through once.
- Developer-ID signatures are checked offline: a revoked certificate isn't noticed until
  macOS itself notices.
- If the release key ever leaked, signatures would no longer prove anything: the key would be
  replaced and announced on the Releases page.

## Other safeguards in the code

- The browser bridge listens on `127.0.0.1` only, refuses web pages, rejects DNS rebinding, and
  needs a custom header + JSON body. It has no token: any program on this computer, and any installed
  browser extension (unless `bridge_extension_ids` pins one), can send it the same commands as
  FlingPort's own extension. That includes the names (not the paths) of recently cast files. Firefox may hide
  an extension's ID, so there the list can't tell extensions apart.
- Only `http(s)` links are cast from outside; UNC paths are refused (no NTLM leaks).
- Downloads (scrcpy, platform-tools) use HTTPS and are checked against the publisher's
  checksums where they exist.
- Android updates go through Android's own installer, which refuses an APK signed with a
  different key.
- GitHub Actions are pinned by commit SHA; CI never holds the release key.
- Smart View (Samsung / Miracast): to send a file over DLNA, FlingPort starts a small web server
  that serves only the one file you picked, under a random path, and answers only the
  IP address of the TV it was sent to; every other client gets 404. Picking another file
  replaces it; the server stops when FlingPort quits.
- The Samsung network remote uses the TV's own TLS port (8002), whose certificate is
  self-signed by Samsung, so FlingPort accepts that certificate for the connection to the TV's
  local address (there is nothing to verify it against). Only remote keys, typed text and
  app launches go over it; the access token the TV hands out is kept in `fling.json`.
- Mirroring uses Windows' own Cast panel; FlingPort picks the TV in it through UI Automation
  only by its exact name and never when the panel already shows a connection. Display
  modes are changed only on the display that appeared after *Mirror screen*.

## The Catalog (extra modules)

The Catalog tab of the Tools window installs extra apps on the TV (VLC, Kodi, SmartTube, NewPipe,
F-Droid and others; the full list is in `desktop/fling_catalog.py`) and extra PC programs (FFmpeg).
Only the projects' own channels are used, and nothing is installed unless it passes every
check in the table.

| Source | Where the checksum comes from |
|---|---|
| GitHub Releases | GitHub's `digest` of the uploaded asset, plus the project's checksum file where there is one — both must agree. |
| VideoLAN, Kodi (mirror networks) | `file?sha256` asked from the official host itself (`get.videolan.org`, `mirrors.kodi.tv`) with redirects refused; the file itself may come from any mirror. |
| pkgs.tailscale.com | `file.sha256` next to the APK on Tailscale's own server, redirects refused. |
| F-Droid | `entry.jar`, signed by the F-Droid repository key (fingerprint `43238d51…a9c9ccab`, pinned in the code), gives the SHA-256 of `index-v2.json`; the index gives each APK's SHA-256 and signer. An index older than one already seen is refused. |

On top of that, each APK's **signer certificate** must match the developer's key pinned in
`desktop/fling_catalog.py` (for F-Droid: the signer listed in the signed index), and its
package name must be the expected one; Android verifies the signature itself on install,
and afterwards FlingPort checks that the package really is on the TV. PC programs are
registered with the guard by exact hash, like adb and scrcpy. If a developer changes keys,
the install stops with "not signed with the developer's key" until the pin is updated —
the intended, safe failure.

## Future modules

Third-party modules will have to be signed by their author, shown with the author's key
fingerprint before install, and run in a separate restricted process (Windows
AppContainer: no access to your files, LAN only unless declared) under the same guard.
Unsigned modules will not load.

## For the maintainer: releasing

```powershell
# once: create the key (asks for a password), then commit ONLY the .pub
guard\target\release\fling-sign.exe keygen
copy $env:USERPROFILE\.fling-signing\fling-release.pub security\fling-release.pub

# every release
powershell -ExecutionPolicy Bypass -File windows\release.ps1           # builds, signs both lists, checks them
```

Back up `%USERPROFILE%\.fling-signing\` offline (a USB stick in a drawer). Never put the
secret key or its password into the repository, CI secrets or chat.

### The spare key

FlingPort on Windows and Linux accepts a release signed with **either** of two keys:
`security/fling-release.pub` and `security/fling-spare.pub`. Losing one is then survivable: the next
release is signed with the other. **The spare place is empty until you fill it**, and an empty place
accepts nothing. A copy of FlingPort knows only the keys that were built into it, so the spare helps
only people who already have a release that contains it. Add it long before it is needed.

**Making it** (once, best on a computer that is offline):

```powershell
$env:FLING_SIGNING_KEY = 'E:\fling-spare\fling-spare.key'     # a USB stick, not this computer
guard\target\release\fling-sign.exe keygen                   # with a password of its own
copy E:\fling-spare\fling-spare.pub security\fling-spare.pub   # commit ONLY the .pub
Remove-Item Env:FLING_SIGNING_KEY
```

1. Keep two copies of the `.key` file on separate media, away from the first key: another place, and not
   on the computer that makes releases. Keep its password apart from both. Two keys in one drawer are
   lost, or stolen, together.
2. Try it: sign any file with it and check that `minisign -Vm <file> -p security\fling-spare.pub` accepts it.
3. Publish a normal release, signed with the first key. From this release on, the spare is accepted.
4. Add the spare public key to "Is my copy the real FlingPort?" above, so that people can compare it.

**A key is lost** (nobody else has it): set `FLING_SIGNING_KEY` to the other key and release as usual. In
the same release put a new key in the place of the lost one.

**A key is stolen**: a second key doesn't help by itself, because either key alone is enough. The thief
still needs a way to deliver files, which is the Releases page. So, in this order:

1. Secure the GitHub account: sign out other sessions, change the password and the second factor, revoke
   tokens and deploy keys, and look for releases and files that you didn't make.
2. Release a version signed with the **good** key, in which the stolen key's place is empty or holds a new
   key. That retires the stolen key: copies with this version refuse it.
3. Say it on the Releases page, with the ID of the retired key.

What this can't do: copies that haven't updated yet go on trusting the stolen key. If the thief publishes
first, those copies may take the thief's release. There is no list of revoked keys that old copies would ask.

**Retiring a key** is always the same: a release signed with the key that stays, in which the other
`.pub` file is replaced, or emptied down to its comment line. Don't sign that release with the key
that goes. The first place (`fling-release.pub`) must always hold a key: to retire the first key, move the spare
there and put a new spare, or nothing, in the second place.

**macOS still knows only the first key** (`macos/install.sh` and the verifier inside the app). Until that is
changed, a release signed with the spare can't be installed there by the script. **Android** isn't affected
either way: APKs are signed with their own key, and Android accepts updates only with that one.
