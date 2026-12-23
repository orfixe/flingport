<p align="right"><b>English</b> &nbsp;·&nbsp; <a href="install.ru.md">Русский</a></p>

# Install and remove

← [Back to the README](../README.md)

Windows has a longer guide of its own: [step by step](install-windows.md).

Pick the file for your system on the **[latest release](https://github.com/orfixe/flingport/releases/latest)**
page. Each release has a signed list of checksums, `SHA256SUMS.txt`:
[how to check a file](../SECURITY.md#is-my-copy-the-real-flingport).

The browser extension comes inside the apps. There is no separate extension zip on the release page.

| System | Needs | File |
|---|---|---|
| <img src="screenshots/os/windows.svg" width="14" alt=""> **Windows** | 10 (1809+) or 11, 64-bit. On ARM, Windows 11 | [`Flingport-Setup-<version>.exe`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="screenshots/os/linux.svg" width="14" alt=""> **Linux** | x86-64. KDE Plasma is the desktop that was checked | [`Flingport-Setup-<version>-linux.run`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="screenshots/os/apple.svg" width="14" alt=""> **macOS** | 14 or newer, Intel and Apple Silicon | [`Flingport-<version>-mac.zip`](https://github.com/orfixe/flingport/releases/latest) |
| <img src="screenshots/os/android.svg" width="14" alt=""> **Android** | 8.0 or newer | [`Flingport.apk`](https://github.com/orfixe/flingport/releases/latest/download/Flingport.apk) |

The release page has three more files, and you don't need to open them: `Flingport.app.zip` is the Mac
app for the install from Terminal, `SHA256SUMS.txt` and `SHA256SUMS.txt.minisig` are the signed checksums.

## Windows

Download **`Flingport-Setup-<version>.exe`** and run it. FlingPort installs for your user only and needs no
admin rights. Python, Qt, catt, yt-dlp and scrcpy are included. To remove it, use *Settings → Apps*.

SmartScreen may warn about an unknown app, because the setup has no paid Windows certificate. Press *More
info → Run anyway*. If Windows 11 says **Smart App Control** blocked it, there is no such button: see the
[Windows guide](install-windows.md#smart-app-control). You can [check the file](../SECURITY.md#is-my-copy-the-real-flingport) first. Once
installed, `fling-guard` checks FlingPort's files against the signed list.

Step by step: [Windows guide](install-windows.md).

Windows asks once whether FlingPort may use the network: tick *Private networks* and press *Allow*. If you pressed Cancel, see [Files from the PC don't reach the TV](install-windows.md#windows-firewall).

## Linux

1. Download **`Flingport-Setup-<version>-linux.run`**. [Check the file](../SECURITY.md#is-my-copy-the-real-flingport) if you like.
2. Run `bash Flingport-Setup-*-linux.run` in a terminal. Or allow running it in the file's properties
   (*Permissions → Is executable*) and double-click it.
3. Start **FlingPort** from the app menu. The icon appears in the system tray.

FlingPort installs into `~/.local` for your user only, without root. The **Meta+Shift+C** shortcut works
after you log in again. The installer takes missing programs from their official sources: PyQt6 and lz4 from
PyPI, adb from Google, scrcpy from GitHub, [uv](https://docs.astral.sh/uv/) and catt from their projects.

On Debian/Ubuntu, Arch, Fedora and openSUSE it first offers to install missing system packages and asks for
your password. You can say no or run it with `--no-system`: these packages are only needed for KDE
notifications and the Bluetooth remote.

GNOME shows tray icons only with the AppIndicator extension. Without it FlingPort keeps its panel open as
a window, and Esc quits FlingPort. On ARM (for example a Raspberry Pi) take adb and scrcpy from the system's packages:
the ready-made ones are built for x86-64 only.

- Update: FlingPort tells about a new version. *Settings → About → Download*, then run the command shown there. The settings stay.
- After a system upgrade with a newer Python, FlingPort asks for its installer again. Your settings stay.
- Remove: `~/.local/bin/fling uninstall`, or `bash Flingport-Setup-*-linux.run --uninstall`. It closes FlingPort and removes it with
  its pairings with TVs, the mini apps you added and the parts the installer brought. Your settings stay
  (`~/.config/fling.json`, `~/.config/tools.json`), and so do system packages you agreed to and adb's key in `~/.android`,
  which other programs may use.
- Unpack only: `--extract DIR`.
- Without a desktop (a server, a NAS, a Raspberry Pi): the terminal remote for Chromecast / Google TV is a
  container image, `docker run -it --rm --network host ghcr.io/orfixe/flingport`. One command instead of the
  remote: add `cast <URL>`, `pause`, `volume 30`. `-e FLING_DEVICE="Living room"` chooses the TV by name.

## macOS

1. Download `Flingport-<version>-mac.zip` and open “FlingPort Installer”.
2. macOS blocks it, because the app has no Apple Developer ID. Press **Done**, then open *System Settings →
   Privacy & Security* and press **Open Anyway** at the bottom.
3. Press **Install**. The FlingPort icon appears in the menu bar.

The installer installs the app that comes in the same archive, and only if the files match the signed
`SHA256SUMS.txt`. With Homebrew: `brew install --cask orfixe/tap/flingport`. Installing from Terminal is described in
[macos/README.md](../macos/README.md#install-on-a-mac-with-terminal).

To update or remove FlingPort, open “FlingPort Installer” again and press **Update** or **Uninstall…**. Uninstalling also deletes
FlingPort's settings. These stay, because other programs may use them: your screenshots in `~/Pictures/Fling`, the ADB key
`~/.android/adbkey`, `catt` and `uv`. The TV keeps its pairing and, if you installed it, Fling Agent: remove those on the TV.

## Android

Download [`Flingport.apk`](https://github.com/orfixe/flingport/releases/latest/download/Flingport.apk) to the
phone, open it and allow installing from that source. Google Play Services are not needed.

### Installing from 2027

Google is adding a check of who made an app. It has worked since 30 September 2026 in Brazil, Indonesia, Singapore and
Thailand, so far only for installs from some app stores, and Google says it will cover all apps on phones with its services
worldwide in 2027, without naming a day. FlingPort has no registration with Google: the kind that lets an app be given
to everyone costs money and asks for an ID. When the check reaches your phone, FlingPort and its updates will not install the
usual way. Two free ways stay open:

- **Allow it once on the phone.** Turn on developer mode, allow apps from unregistered developers there, restart the phone,
  wait 24 hours and confirm. You can allow it for 7 days or for good. Android then still warns, and *Install anyway* works.
- **Install over ADB from a computer:** `adb install -r Flingport.apk`. No registration and no waiting.

The check concerns installing and updating. Google's own description:
[Android developer verification](https://developer.android.com/developer-verification/guides/faq) (read on 23 December 2026;
the rules may change).
