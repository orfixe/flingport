<p align="right"><b>English</b> &nbsp;·&nbsp; <a href="PRIVACY.ru.md">Русский</a></p>

# Privacy

*Checked against the code on 23 December 2026. It covers FlingPort for Windows, Linux, macOS and Android, Fling Agent
on the TV, the browser extension and the mini apps.*

**In short.** FlingPort has no accounts, no ads, no analytics and no server of its own. The developer receives nothing.
FlingPort talks to your TV over your home network. It goes to the internet only for what is listed below, and the sites
it asks see your internet address, as they do when you open them in a browser.

## What leaves your device

| When | Who is asked | What they get |
|---|---|---|
| Something from YouTube plays, or something whose picture the TV doesn't give | YouTube (Google) | the video's number, or the title and artist as a search, to find the picture, title and length |
| You linked YouTube on the TV with its code (Windows, Linux, Android) | YouTube (Google) | your commands (pause, seek, next) and the link's key; it answers with what plays |
| You change the audio track or captions of a YouTube video | YouTube (Google) | the video and the language |
| LIVE while the TV shows YouTube (Windows) | `youtube-nocookie.com` (Google) | the panel plays the same video, because the TV doesn't let its picture be copied |
| You send a page to the TV (computers) | that page's site | yt-dlp opens the page to find the video, as a browser without your sign-ins would |
| The TV or the player gives a link to a cover | the server in that link | a request for the picture |
| Once a day: is there a new version? (Windows, Linux, Android) | GitHub | the name FlingPort, its version and your system's name. On the Mac only when you press *Check for updates* |
| A new version is downloaded | GitHub | the same. Windows installs it by itself; Android too, if you let FlingPort install apps |
| yt-dlp, which finds videos on pages, gets old between releases (Windows, Linux) | GitHub | a request for the new version; its signature is checked. The switch is in *Settings → About* |
| You install adb, scrcpy, FFmpeg or an app from the Catalog | Google, GitHub, F-Droid, VideoLAN, Kodi, Tailscale | a request for the file. On Windows and Linux adb is also downloaded when you press *Connect* and there is none, or after an update if you used it before |
| You use a mini app with a service of its own | the sites you allowed for it | what the mini app sends: “What's on” sends the title to Wikipedia, favourites load pictures from YouTube. See [widgets/README.md](widgets/README.md) |
| You set up the climate card (computers and Mac) | your own Home Assistant, at the address you typed | your token and the commands |

**The TV is not part of FlingPort.** The apps on it (YouTube, Netflix and the rest) and its maker have privacy rules of
their own. A link you send is opened by the TV, so the site also sees the TV.

**Inside your home network** the keys, the text you type and your files go straight to the TV. The computer or phone lends
the TV only the files you send. Files travel unencrypted, so use a network you trust. Away from home
everything goes through the VPN you chose, for example Tailscale; FlingPort only reads its state.

## Microphone and screen

- **Computer and Mac:** the microphone is on only while voice search is on. The sound goes to the TV, and the TV
  recognises it with its own service (on Google TV, Google's). FlingPort keeps no recording.
- **Phone, voice typing:** the phone's own speech service listens (usually Google's or the phone maker's) and may send the
  sound to its servers. FlingPort gets only the text.
- **Phone, “Phone sound on the TV”:** Android asks for the microphone permission and shows its screen-recording question each
  time. FlingPort takes only the sound of music, video and games, not the microphone, the picture or calls, and sends it
  to the TV.
- **LIVE** shows the TV's screen on your device. It is not recorded.
- **Mirroring a computer's screen** is done by the system's own feature (Windows, GNOME, macOS or Android), not by FlingPort.
- **A screenshot of the TV** is taken when you ask, and stays in your pictures, in the `Fling` folder.

## What is kept, and where

| | Where |
|---|---|
| **Windows** | settings and a copy of them (`fling.json`, `fling.json.bak`): `%APPDATA%\Fling`; keys, logs, mini apps, downloaded tools: `%LOCALAPPDATA%\Fling` |
| **Linux** | settings: `~/.config/fling.json`; a copy of them: `~/.config/fling.json.bak`; keys, mini apps, tools: `~/.local/share/fling`; logs: `~/.cache/fling` |
| **macOS** | `~/Library/Application Support/Fling Port`, `~/Library/Logs/Fling Port`, `~/Library/Logs/Fling.log`, the app's preferences, and entries named “Flingport” in the Keychain |
| **Android** | the app's private storage. It is left out of Google's backup and of the move to a new phone |
| **Browser** | the extension's options; with an older FlingPort or on the Mac also up to 8 recent casts |

It holds:

- **Your TVs:** names, addresses and network card numbers, and the keys the TVs gave to FlingPort. On Windows the key
  vault is encrypted for your Windows user, on Android by the phone's own key store. On Linux and the Mac the files are
  open only to your user. ADB keys are plain files on computers, because the `adb` program reads them. The settings and
  their copy `fling.json.bak` can hold TV keys as well; *Forget* removes them from both.
- **Passwords you typed:** the Home Assistant token is kept like the keys (on the Mac, in the Keychain). Kodi's password is in the
  Keychain on the Mac, but as plain text in the settings on Windows and Linux. So is what you type into a mini app's settings.
- **What you sent:** on Windows and Linux the last 25 links and files (the triangle beside *File to TV* → *Clear recent*), where you stopped in
  long videos, and the list of videos in the folders you added to the library. On the phone, the last 5 links and,
  for up to 150 long films sent from it, where you stopped, without their names.
- **A log** for finding faults. It can hold names of files, links and TVs, and stays on your device.
- **Temporary copies** of converted pictures, in the system's temporary folder; older than two days, they are deleted.

Any program you run as the same user can read these files, as it can your other documents.

**The report for the developer** is made only when you press the button. Passwords, keys, e-mail addresses and
public internet addresses are taken out. It is saved or shared by you; FlingPort sends it nowhere. Look at it before you post
it: it still has home network addresses, and may have names of files and TVs.

## What each part sees

- **The computer app** knows your open browser tab if you use the extension. It keeps it in memory only. Without the
  extension it reads Firefox's session file, and on the Mac it asks the browser in front (macOS asks you first).
- **The extension** gives the address and title of the open tab only to FlingPort on the same computer: when you switch
  tabs and once a minute. *Let FlingPort see which tab is open* turns this off. Private windows are never reported. When you cast,
  it also gives the video's position and file address. Its popup loads the cover of what plays from the internet. Details: [the extension's page](extension/store/privacy.md).
- **Fling Agent** is a small app that FlingPort can put on an Android TV, if you allow it. It sees which app is in front, what
  plays, the volume, the TV's free space, memory, heat and Wi-Fi. It has no internet permission. It answers only over ADB, that is to a
  computer or phone you allowed on the TV. It reads no notifications, though Android lists it among the apps that may:
  Android shows what plays only to such apps.
- **Wi-Fi for guests:** on Windows and Linux you type the password, and it stays in the mini app's settings. On the Mac the password comes from the Mac's Keychain after macOS asks for an administrator, and is
  used only for the QR code.
- **Mini apps** run in a closed box: no access to your files, and only the sites and permissions you ticked.
  On Windows they, and YouTube in LIVE, are drawn by Microsoft's WebView2, which has Microsoft's own privacy rules.

## How to delete everything

1. **Windows:** *Settings → Apps → FlingPort → Uninstall*, then delete `%APPDATA%\Fling` and `%LOCALAPPDATA%\Fling`
   (paste each into the address bar of Explorer). The uninstaller leaves them, so that a new install remembers your TVs.
   Installed from source: `windows\uninstall.cmd` removes all of it.
2. **Linux:** `bash Flingport-Setup-*-linux.run --uninstall`, then `rm -rf ~/.config/fling.json ~/.config/fling.json.bak ~/.cache/fling`.
3. **macOS:** open the installer → *Uninstall…*. It removes the settings, keys and logs too.
4. **Android:** uninstall the app, or *Clear storage* in its Android settings.
5. **Browser:** remove the extension on the browser's extensions page.
6. **TV:** remove FlingPort (“Fling (Windows)” and the like) from the TV's list of remotes; in *Developer options* press
   *Revoke debugging authorisations*; uninstall *Fling Agent* in the TV's apps (on Windows and Linux also in FlingPort: *Settings → Remote*). If you linked YouTube, unlink the device in the TV's
   YouTube settings.
7. **Left on purpose:** pictures in the `Fling` folder, reports in Downloads, and `.android/adbkey` in your home folder, which other
   programs use too.

To forget only one TV: *Settings → Keys → Forget…*.

Questions: [Issues](https://github.com/orfixe/flingport/issues). A security problem: [SECURITY.md](SECURITY.md).
