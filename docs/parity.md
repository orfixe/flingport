# What each platform can do

Taken from the code on 2026-12-23 (1.0.0) and gone over for 1.1.0 on 2026-12-24, not from the README. "Yes" means that the code is
there and reachable from the interface; it does **not** mean that it was tried on a real TV of that kind.
Paths: `A/` = `android/src/app/fling/`, `K/` = `macos/Sources/FlingKit/`, `F/` = `macos/Sources/Fling/`,
the rest is under `desktop/` unless it says otherwise.

- Windows and Linux are one program, so one column; where they differ, it says so.
- The browser extension has no TV protocol of its own. It works through FlingPort on the same computer
  (Windows, Linux or macOS), with whatever TV is chosen there.

## By kind of TV

Keys = arrows, OK, Back, Home. Level = the volume as a number and a slider; otherwise only − / + / mute.

| TV | | Windows, Linux | macOS | Android |
|---|---|---|---|---|
| **Google TV, Android TV** | keys, text, apps, power | yes, `fling_app.py` | yes, `K/AndroidTVRemote/` | yes, `A/Atv.java` |
| | voice search | yes, `fling_app.py` | yes, `K/AndroidTVRemote/AndroidTVRemote.swift` | dictation: the phone turns speech into text, `A/Dictation.java` |
| | level | yes, `fling_app.py` | yes, `K/TVVolume.swift` | yes, `A/Atv.java` |
| | what plays, over ADB | yes | yes, `K/ADBController.swift` | yes, `A/Adb.java` |
| **Chromecast** | links, files, pause, seek, Cast volume | yes, catt | yes, catt | yes, own client, `A/Cast.java` |
| **Samsung** | keys, text, apps, links, files, off and on | yes, `fling_samsung.py` | yes, but no files, `K/Samsung/SamsungHub.swift` | yes, `A/Samsung.java` |
| | level | yes, `fling_app.py` | yes, UPnP, `K/Samsung/SamsungDLNA.swift` | yes, `A/SamsungLink.java` |
| | mirror the screen | Windows: Miracast; Linux: GNOME Network Displays, `fling_samsung.py` | opens the system's AirPlay, `F/SamsungRows.swift` | opens the system's Cast screen, `A/Samsung.java` |
| **LG webOS** | keys, text, apps, links, files, off and on | yes, `fling_nettv.py` | yes, but no files, `K/NetTV/WebOSSession.swift` | yes, `A/WebOs.java` |
| | level | yes | yes | yes, `A/WebOs.java` |
| **Roku** | keys, text, apps, links, files, off and on | yes, `fling_nettv.py` | yes, but no files | yes, `A/Roku.java` |
| | level | no: the protocol doesn't tell it | no | no |
| **Philips (JointSpace)** | keys, power | yes, `fling_nettv.py` | yes | yes, `A/PhilipsTv.java` |
| | level | yes | yes | yes, `A/PhilipsTv.java` |
| | text, apps, links, files | no | no | no, `A/PhilipsTv.java` |
| **Panasonic Viera** | keys, off | yes, `fling_nettv.py` | yes | yes, `A/Viera.java` |
| | files | yes, `fling_nettv.py` | no, media links only | yes, `A/Viera.java` |
| | level | yes | yes | yes, `A/Viera.java` |
| | text, apps, links, on over the network | no | no | no, `A/Viera.java` |
| **Kodi** | keys, text, links, files | yes, `fling_nettv.py` | yes, but no files, `K/NetTV/KodiProto.swift` | **no** |
| | level | yes, `fling_nettv.py` | yes, `K/NetTV/KodiProto.swift` | no |
| | what plays | **no** | yes, `K/NetTV/KodiProto.swift` | no |
| **DLNA renderer** | files, play / pause / stop, volume keys | yes, `fling_nettv.py` | links, but no files, `K/NetTV/DLNAProto.swift` | **no** (only the volume of a TV behind a box, `A/TvAudio.java`) |
| | level | yes, `fling_nettv.py` | yes | no |
| | what plays | **no** | yes | no |
| **Fire TV** | keys, apps over ADB | yes, treated as an Android TV with ADB, `fling_app.py`, `fling_remote.py` | yes, a kind of its own, `K/NetTV/FireTVProto.swift` | ADB tools and LIVE only, `A/DevicePicker.java` |
| **Miracast screen** | mirroring | yes, also Wi-Fi Direct | no: macOS has no Miracast | the system's screen only |
| **Infrared** | keys | no | no | yes, phones with an emitter, `A/IrRemote.java` |
| **Vizio, Sony Bravia, Hisense VIDAA** | protocol text only, switched off | `fling_nettv.py` | `K/NetTV/NetTVHub.swift` (`unfinished`) | `A/TvLinks.java` |

What each kind can do is one table on every platform: `desktop/fling_caps.py` on the computer, `K/NetTV/NetTVCapabilities.swift` on the
Mac, `A/TvCaps.java` on Android. A button is offered only where the chosen TV has it.

On Windows and Linux the level of a Samsung, LG, Philips, Panasonic, Kodi or DLNA TV is read by the same code whether it is
**chosen by itself** or stands **behind a box** (`tv_volume_known` in `fling_app.py`, `fling_tvaudio.py`, `_BACKENDS` in
`fling_nettv.py`). A TV that tells no level gets −, Mute and + (`fling_volkeys.py`).

## By feature

| | Windows | Linux | macOS | Android | Extension |
|---|---|---|---|---|---|
| Cast the browser's open tab | yes | yes | yes | no: Share instead | yes |
| Continue from the page's position | with the extension | with the extension | with the extension | no | yes |
| Cast a link | yes | yes | yes | Share, clipboard | right-click menu |
| Pause, ±30 s, stop, volume | yes | yes | yes | yes | yes, `extension/src/popup.html` |
| TV remote in its window | yes | yes | yes | yes | no; shortcuts for pause, seek and volume, "Type on TV" for selected text |
| Favourite apps | yes | yes | yes | yes | **no** |
| Files as a queue | yes, `fling_media.py` | yes | yes, to Cast TVs only, `K/MediaQueue.swift` | yes, `A/Cast.java` | links and tabs, in the app's queue |
| m3u / pls playlists, slideshow, subtitles | yes | yes | yes | **no** | no |
| A film goes on from where it was left | yes, `fling_media.py` | yes | yes | films from the phone, `A/Resume.java` | no |
| YouTube link with a TV code | yes, `fling_app.py` | yes | **no** | yes, `A/YtLounge.java` | through the app |
| Notice when the next video starts | yes, `fling_nowcard.py` | yes | yes, `K/TrackNotice.swift` | no | no |
| LIVE | in FlingPort's own window | scrcpy's window | scrcpy's window | in the app, `A/LiveActivity.java` | no |
| TV screenshot, installing APKs | yes, `fling_app.py` | yes | yes | yes, `A/InstallActivity.java` | no |
| All apps of the TV: stop, disable, uninstall, save | no | no | no | yes, `A/AppsActivity.java` | no |
| Optimise TV | yes, `fling_tvtweaks.py` | yes | yes, `K/TVTweaks.swift` | yes, `A/TvCleanup.java` | no |
| Fling Agent: installing and its state | yes, `fling_tvagent.py` | yes | yes, `K/TVAgent.swift` | yes, `A/TvAgent.java` | no |
| Fling Agent: removing it from the TV | yes | yes | yes | yes | no |
| Fling Agent: pushes of what plays | yes | yes | yes | yes, `A/TvAgent.java` | no |
| Fling Agent: dimming | yes | yes | yes | no | no |
| Scenes | yes | yes | yes | **no** (own keys instead, `A/CustomKeys.java`) | no |
| "Check connection": what answers and one next step | yes | yes | yes | yes | no |
| Typing in apps with a keyboard of their own (YouTube) | yes, `fling_ownkeys.py` | yes | yes | yes, `A/OwnKeys.java` | no |
| Sleep timer | yes | yes | yes | yes, `A/SleepTimer.java` | no |
| Mouse on the TV | yes | yes | yes | yes, `A/MouseView.java` | no |
| Gamepad | no | no | no | yes, `A/GamepadActivity.java` | no |
| The TV's sound behind a box | yes, `fling_tvaudio.py` | yes | yes, `K/AudioBehindBox.swift` | yes, `A/TvAudio.java` | no |
| The device's own sound on the TV | no | no | no | yes, `A/SpeakerService.java` | no |
| Bluetooth remote | no | yes, `linux/bt_remote.py` | no | no | no |
| Tailscale: a TV by its own address | yes | yes | yes | yes | no |
| Being the gateway for a TV at home | yes, `fling_gateway.py` | yes | yes, `K/TailnetGateway.swift` | uses one | no |
| Tools and Catalog | yes | yes | yes | no | no |
| Mini apps, climate | yes | yes | yes | no | no |
| Wi-Fi for guests | yes, `MMM-WiFiPassword` | yes | yes, `K/WiFi/WiFiGuest.swift` | no | no |
| Library, several TVs at once, Studio, moving the settings | yes | yes | no | no | no |
| Remotes on the desktop / home screen | no | no | 3, `macos/DesktopWidget/` | 9, `android/AndroidManifest.xml` | no |
| Moving the keys in a file | yes, `fling_keyfile.py` | yes | yes, `K/Keys/KeyFile.swift` | yes, `A/KeyFile.java` | no |
| Self-check of the installed files | fling-guard, `fling_platform.py` | no | yes, `K/Guard/` | the app's signature and its bundled files, `A/Guard.java` | no |
| Updates | found, downloaded, installed | found, downloaded by hand | "Check for updates" only, `K/UpdateCheck.swift` | found and offered | with the app |
| Why a TV is silent (network, VPN, off) | yes, `fling_nettv.py` | yes | yes, `K/AppState+Finder.swift` | yes, `A/Lan.java`, `A/LanRule.java` | no |
| Languages besides English and Russian | 29, 99 % of the phrases | 29, 99 % | 29, about 1060 phrases each | 29, all 910 phrases | none |

## Linux compared with Windows

What the Linux version lacks or does otherwise; everything not named here is the same.

| | Windows | Linux |
|---|---|---|
| LIVE | in FlingPort's window with the remote beside it, quality, diagnostics, typing, the YouTube picture | scrcpy's own window: picture, mouse and keyboard, no FlingPort buttons |
| Updates | installed by FlingPort, signature checked | found; the file is downloaded and run by hand with the command FlingPort shows |
| Self-check of the installed files | fling-guard | none |
| Mirroring the screen | Miracast, built into Windows | needs GNOME Network Displays |
| The "Cast tab" shortcut | chosen in Settings | set in the desktop's own settings |
| Send to TV from the file manager | in Explorer's menu | none: drag the file into the panel, or `fling send FILE` |
| Firewall in the way | the rule is found, also by the diagnostics, with a button to Windows' page | noticed when a TV doesn't come for a file; FlingPort shows the ufw or firewalld command. Other firewalls aren't noticed |
| Tray icon | always | GNOME needs the AppIndicator extension |
| Processors | x86-64 | x86-64; on ARM from source, adb and scrcpy from the system's packages |

Only Linux has the Bluetooth remote and the remote in a terminal (`fling tui`).

## Largest gaps

1. **Windows, Linux:** what plays on a Kodi or a DLNA player isn't shown. The Mac shows it.
2. **Android:** no Kodi, no DLNA renderer, no remote for a Fire TV; no playlists, slideshow or subtitles; no scenes.
3. **macOS:** no YouTube link with a TV code; files go only to Cast TVs (`K/MediaQueue.swift` plays everything through catt).

## Claims that were not true

Corrected on 2026-12-23, in the README, `docs/features.md`, `docs/from-source.md`, `docs/protocols.md` and
`docs/architecture.md`: typing and apps on Philips and Panasonic, the number of interface languages and how much of them is
translated, favourite apps in the extension, catt and adb as if macOS did without them, the ADB client and Lounge headings, and the
Mac missing from the overview. Kodi, DLNA players, Fire TV and Fling Agent are named now.

**Not checked:** claims about places outside this repository (the release page, winget, the Homebrew tap, the
container image, the Android and browser versions it was tested on).
