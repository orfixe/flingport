<p align="right"><b>English</b> &nbsp;·&nbsp; <a href="usage.ru.md">Русский</a></p>

# Connecting the TV, everyday use, problems

← [Back to the README](../README.md)

The same help is inside the app: *Menu → How to use* at the top of the panel; on the phone, the “?” button.

## Connecting the TV

On Windows and Linux press **Connection** in the panel's last row, or *Connection…* in the tray menu.
The window has three steps, and each says how it is going and what to press on the TV. **Connect “…”** at the top does steps 2 and 3
in one go.

1. **TV on the network** — FlingPort looks for TVs by itself; pick yours if you have several.
2. **Remote** — the TV shows a 6-character code; type it (any keyboard layout will do). Samsung and LG ask
   *Allow?* on their screen instead.
3. **Debugging (ADB)**, optional: for LIVE and for what is playing. The TV asks *"Allow debugging?"*: choose **Always allow**. If ADB is off:
   *Settings → System → About → tap "Android TV OS build" 7×*, then
   *Settings → System → Developer options → USB debugging + Wireless debugging*.

   <img src="screenshots/tv-debugging-en.gif" width="560" alt="The TV's menus on the way to USB debugging and Wireless debugging">

   If the TV shows a pairing code, type its 6 digits in the window.

Two more things are in the panel itself:

- **YouTube on the TV** *(optional)* — while YouTube plays and FlingPort can't tell what, the panel offers to link it. On the TV:
  *YouTube → Settings → Link with TV code*, then type the 12 digits.
- **Bluetooth remote** *(backup, Linux)* — *Connect as Bluetooth remote…*, shown while the remote isn't paired. On the TV:
  *Settings → Remotes & Accessories → Pair accessory → "FlingPort Remote"*. KDE asks you to confirm pairing.

## Usage

- **The panel** opens with a click on the tray icon; Esc closes it. With *Control from the keyboard* on, the arrows move the selection on the TV
  and Enter opens; F1 lists the keys. Ctrl+. stops casting.
- **The last row** has the TV's name (click it to pick another TV), *Connection*, *Theme* and *Settings*. The *Casting*
  button at the top shows and hides the second window.
- **The Browser card** in the second window has the browsers' keys and the clipboard in one row: a browser's key shows
  its open tab, *Clipboard* sends the copied link and is read only on that press.
- **Every card** has one menu: right-click it, press *…*, or Shift+F10 when Tab stands on it. It moves the card, takes it
  to the panel and back, folds or hides it; *Add* brings a hidden card back.
- **Browser tab:** with the [extension](extension.md) FlingPort takes the open tab. Without it this
  works only in Firefox: FlingPort reads the tab from the session file. To have it updated faster, set
  `browser.sessionstore.interval` to `2000` in `about:config`. The extension is optional: *Don't show* puts its offer away, and it can
  be installed later in *Settings → Casting*.
- **Files and folders:** drop them on the panel or press *File to TV*. Subtitles next
  to a video are picked up automatically. *File to TV → Library…* keeps your folders with films, series, music and photos.
- **Scenes, the sleep timer, dimming and several TVs at once** are in the *More* menu. *Power* turns the TV on and off.
- **Android:** in YouTube, a browser or the gallery press *Share* and choose *Cast to TV*. The phone's volume
  keys control the TV while the app is open. You can add a *Pause on TV* tile to Quick Settings.

What can be sent:

- YouTube: the video opens in the YouTube app on the TV;
- links to files: mp4, mkv, mov, webm, mp3, opus, m3u8, mpd and others;
- photos, videos, music and playlists from the computer; heic, webp and tiff are converted;
- pages of most sites that yt-dlp supports.

Netflix and other services with DRM can't be sent. You can start them on the TV and control them with the remote.

<details>
<summary><b>Commands</b> (the same on Windows, in PowerShell / cmd)</summary>

```text
fling             open the panel (starts FlingPort if needed)
fling tray        start only the tray icon
fling setup       open the Connect TV window
fling screen      LIVE: the TV's screen (needs ADB)
fling settings    open Settings (themes, remote, casting)
fling about       open Settings → About
fling tools       find, install or update adb and scrcpy
fling catalog     open the Catalog of TV apps
fling help        open the "How to use" guide
fling screenshot  save a TV screenshot (needs ADB)
fling install-apk app.apk   install an APK on the TV (needs ADB; no file = choose one)
fling cast-tab    cast the current browser tab
fling clip        cast the link from the clipboard
fling send file…  to the TV: APKs install, media play, the rest goes to Download
fling play [file|folder|playlist|link…]   play on the TV as a queue (no argument = choose files)
fling slideshow [folder] [seconds]       photo slideshow (default 7 s per photo)
fling next / fling prev                  next / previous item of the queue
fling scene "Name"                       run a scene (e.g. from Task Scheduler / cron)
fling sleep-timer N                      turn the TV off in N minutes
fling tv-on / fling tv-off               turn the TV on / off
fling quit        exit
fling tui         terminal remote (Linux)
```

</details>

## If something doesn't work

| Symptom | Fix |
|---|---|
| Pause does nothing on YouTube | Pair the TV remote (Connect TV → step 2); Cast pause is ignored by native YouTube. |
| Old artwork / wrong title | That's the TV's frozen Cast session; connect ADB (step 3) for the real one. |
| The TV doesn't answer | *Settings → About → Network diagnostics* names the likely reason: no home network, another network, a VPN, the TV off. |
| "Not a video page" | Plain web pages can't be cast; open the video page itself. |
| Files from a Windows PC don't reach the TV | Windows Firewall blocks FlingPort: see [what to press](install-windows.md#windows-firewall). |
| Files from a Linux computer don't reach the TV | A firewall (ufw, firewalld) is on. FlingPort shows the command that lets this one TV in; run it in a terminal and send the file again. With ufw: `sudo ufw allow proto tcp from <TV address> to any port 32768:65535`. |
| Can't type the TV code | Press **Connect** in the panel: there are keys to click under the field. |
| TV screenshot is black | DRM: video surfaces are protected; FlingPort uses media metadata instead. |
| Bluetooth remote not visible (Linux) | Press *Connect as Bluetooth remote* again (the window lasts 3 min); check `bluetoothctl show` lists *Human Interface Device*. |
| Panel is tiny / blurry (Linux) | FlingPort reads the XWayland scale from `~/.config/kwinrc`; set `QT_SCALE_FACTOR` to override. |
| Windows: TV not found, extension offline, mic, shortcuts, black corners | See the [Windows guide](install-windows.md#troubleshooting). |

Logs: `~/.cache/fling/app.log`, `~/.cache/fling/bt.log` (Linux), `%LOCALAPPDATA%\Fling\logs\app.log` (Windows).
