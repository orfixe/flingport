# Protocols

What goes over the wire. How each app uses it, for every kind of TV, what it does when a link breaks,
and what is missing:

- [Windows and Linux](protocols-desktop.md): Samsung, LG, Roku, Philips, Panasonic, Kodi, DLNA, Miracast and the rest
- [Android](protocols-android.md)
- [macOS](protocols-mac.md)

Windows and Linux use existing libraries for Cast, Android TV Remote and ADB; the Android app implements each protocol itself.

## Google Cast v2

- **Transport:** TLS, port 8009. Each message is a 4-byte big-endian length followed by a
  `CastMessage` protobuf whose payload is JSON.
- **Namespaces:** `urn:x-cast:com.google.cast.tp.connection` (`CONNECT`),
  `…tp.heartbeat` (`PING` / `PONG`), `urn:x-cast:com.google.cast.receiver`
  (`GET_STATUS`, `LAUNCH`, `SET_VOLUME`, `STOP`), `urn:x-cast:com.google.cast.media`
  (`GET_STATUS`, `LOAD`, `PLAY`, `PAUSE`, `SEEK`, `STOP`).
- **Flow:** connect to `receiver-0` → receiver status gives the running app and its
  transport id → connect to that transport → media status / commands.
  Direct media files are loaded into the Default Media Receiver (`CC1AD845`).
  Media status carries `idleReason` (`FINISHED`, `CANCELLED`, `INTERRUPTED`, `ERROR`), which
  tells a queue whether to move on; `SET_PLAYBACK_RATE` changes the speed.
- **Windows, Linux and macOS** use [catt](https://github.com/skorokithakis/catt), which also handles
  YouTube and sites supported by yt-dlp.

## Android TV Remote v2

- **Pairing — TLS, port 6467.** The client presents a self-signed certificate and
  exchanges varint-framed protobuf messages: pairing request → ack, options → options,
  configuration → ack. The TV then shows a 6-character hex code. The client sends
  `SHA-256(client modulus, client exponent, server modulus, server exponent, code bytes 2–3)`;
  the digest's first byte must equal the code's first byte, which catches typos locally.
- **Session — TLS, port 6466.** The TV opens with `configure` and `set_active`
  (feature negotiation) and sends `ping` regularly. FlingPort sends key injections
  (power 26, home 3, back 4, d-pad 19–23, volume 24/25, mute 164, play/pause 85,
  rewind 89, fast-forward 90), app-link launches, IME batch edits for typing, and
  voice begin / payload / end (8 kHz, 16-bit mono PCM). The TV reports power state
  and the foreground app.
- **Linux** uses [androidtvremote2](https://github.com/tronikos/androidtvremote2).

## ADB over TCP

- **Transport:** TCP. Port 5555 is plain ADB ("USB / network debugging" in Developer options; a Fire TV
  calls it "ADB debugging"). Android 11+ also has **Wireless debugging**: TLS on a port that changes each
  time the TV restarts or the switch is turned off and on.
- **Handshake (5555):** `CNXN` → the TV answers `AUTH` with a token → the client signs it
  (RSA, PKCS#1 with a SHA-1 DigestInfo prefix). If the key is unknown, the client sends
  its public key in Android's mincrypt format and the TV asks **Allow debugging?**
- **Wireless debugging:** the computer is paired once with the 6-digit code the TV shows
  (`adb pair`, on a second, short-lived port). A TV that already knows the key from 5555 accepts it on the
  TLS port without a code.
- **Commands:** `shell` for text output (`dumpsys media_session`, `/proc/uptime`), `exec-out` for
  binary-safe output (`screencap -p`), `push`, `install`, and `forward` to a socket on the TV.
- **Windows and Linux** run the `adb` program (below); macOS runs it too, on a server of its own (`ADBClient.swift`, port 15037); Android has a client of its own (`Adb.java`).

### The adb program and its server (Windows, Linux)

- **Which adb:** the copy chosen in Tools, then `PATH`, the one next to FlingPort, FlingPort's data folder, the
  Android SDK. The answer is kept for 10 s.
- **Its own server:** if that adb knows `ADB_USB=0`, FlingPort starts a server of its own on a port from 5137 up
  (the same one each time for a user), without USB, emulators or mDNS auto-connect. The server on 5037,
  used by Android Studio and others, is left alone: neither a version clash there nor its `kill-server` matters.
  An older adb, or a server address set by hand (`ADB_SERVER_SOCKET`, `ANDROID_ADB_SERVER_PORT`…),
  means the shared server, which FlingPort never kills.
- **Killed server:** any adb command starts it again. It then knows no TV, so the next read or command connects anew.
- **Keys:** adb's own key in `~/.android/adbkey` is used and copied to `keys/adb/` in the data folder; the
  server loads that folder too (`ADB_VENDOR_KEYS`), so a TV that allowed an earlier key stays open.

### Finding the port

`adb_state()` tries, in this order: a port typed by hand, the port that last worked for this TV, the ports the TV
announces now over mDNS (`adb mdns services`: `_adb-tls-connect._tcp`, then `_adb._tcp`), the port
that last worked for any TV, 5555. A TCP check of 1.5 s comes first (twice for a TV whose ADB worked in this run), so a TV that is
off costs no `adb connect`. The port that worked is saved per TV, and moves to the TV's new address when the
search finds the same MAC or Cast id there. `_adb-tls-pairing._tcp` means that the TV shows a code now.

Once per TV, over a working 5555, FlingPort turns Wireless debugging on if it is off (Android 11+): a restart
closes 5555 on many TVs, and that is the second way in. FlingPort says so when it does; switched off on the TV afterwards, it stays off.

### The state of a link

| State | When | What the app does next | What the person sees |
|---|---|---|---|
| `device` | the TV itself answered a command | a read of what plays every 4–6 s with the panel open, every 30 s with Fling Agent's push, once a minute (10 s while something plays) with it closed | ADB features on |
| `offline` | silence after ADB had worked; an open port with no ADB behind it; a read without an answer | tries again after 5, 10, 20 … 120 s, and at once when the TV is back on the network. The first two misses change nothing in the panel | "The TV doesn't answer — it's off or on another network", or "ADB isn't connected" |
| `closed` | the ports refuse, or silence from a TV that never had ADB | 60 s | how to switch debugging on; the window watches mDNS for 5 min and goes on by itself |
| `unauthorized` | the TV asks, or the person refused | 5 min; the read never makes a new connection while the server still lists the question | "Waiting for Allow on the TV"; the window looks every 2.5 s for 2 min. "Check again" makes the TV ask again |
| `missing` | no adb on this computer | until one is installed | "Install ADB" |
| switched off by hand | "Disconnect ADB" | nothing until the person uses ADB again, or FlingPort restarts | ADB features off |

A TV with which debugging never worked, and whose remote isn't paired, is never connected to in the background: it may be a
neighbour's, and the connection would put a question on its screen.

### What goes wrong, and what happens

| Situation | What the app does |
|---|---|
| The TV slept, lost power or left the network | The read times out (6 s) and counts as a miss; the next one drops the link and checks the port. After three misses ADB is off and "Turn on" uses Wake-on-LAN |
| One slow answer from a busy TV | The link is kept: LIVE may be running over it |
| The computer slept | The server still lists the link as `device` or `offline`. Before a command FlingPort asks the TV for an answer (`shell true`); a dead link is dropped and made again once (`adb connect` alone says "already connected"). For 25 s after waking no TV is called "not responding" |
| The TV restarted | 5555 or a new wireless debugging port, whichever is announced or answers |
| A VPN in TUN mode takes the home network in | Its tunnel accepts every connection, so an open port proves nothing. FlingPort asks Windows to look for the TV by the network card (ARP), then tries. If nothing at that address says a word, it names the VPN |
| `adb` hangs | Every call has a limit (connect 8 s, commands 4–20 s, APK 10 min, file 1 h) and is said as "the TV didn't answer" |
| Another TV is chosen meanwhile | The late answer is dropped, or shown as a notification that is not about the new TV |

All of it runs on worker threads: four shared ones; one of its own for ADB keys, for each file or APK, and for LIVE's start.

### What each feature sends

| Feature | Over ADB |
|---|---|
| Keys (only when the network remote isn't paired, or is reconnecting) | A control-only scrcpy session (`forward` + `app_process`), 28 bytes a press, closed after 10 min without one. Until it is up: `input keyevent`; at most four wait, repeats beyond that are dropped |
| Typing | `input text`, Latin letters, digits and signs only; other alphabets need the paired remote |
| Volume | Fling Agent; else `cmd media_session volume --set`, read back, and the volume keys for what is still missing |
| What plays | Fling Agent (`forward` to `fling-agent`, one JSON object a line); else `dumpsys media_session` |
| Power | the state from `dumpsys power`, then `SLEEP` or `WAKEUP`; `POWER` only when the TV doesn't say |
| Apps | Fling Agent, else `monkey` / `am start`; once more after reconnecting |
| Screenshot, APK, file | `exec-out screencap -p`; `install -r` / `install-multiple -r`; `push` to `Download` |
| LIVE | scrcpy with FlingPort's adb and server |
| When ADB comes up | `settings` that keep the network on in standby, the HDMI-CEC profile, Fling Agent if allowed |

## YouTube Lounge (Windows, Linux, Android)

- **Transport:** HTTPS to YouTube's Lounge API (long-polling), not to the TV directly.
- **Linking:** on the TV, *YouTube → Settings → Link with TV code*; the 12-digit code
  is exchanged for a screen id and a lounge token, which FlingPort stores and refreshes.
- **Use:** live `nowPlaying` / state events (video id, position, duration) and commands
  (play, pause, seek, next, previous). Library: [pyytlounge](https://github.com/FabioGNR/pyytlounge)
  on Windows and Linux; Android has a client of its own (`YtLounge.java`).

## Bluetooth LE HID (Linux)

- **Role:** the laptop is a BLE peripheral; the TV pairs with it as a remote
  (*Settings → Remotes & Accessories*).
- **GATT:** HID service `0x1812` with HID Information, Report Map, Control Point,
  Protocol Mode and two Report characteristics (keyboard, consumer control);
  Battery service `0x180F`.
- **Keys:** arrows / Enter / Escape on the keyboard report; Home, Back,
  play/pause, volume, mute, power, menu, next / previous, search on the consumer report.
  Each press is a notification with the key followed by an empty report.
- **Typing:** US-layout keyboard reports, so only Latin letters, digits and basic
  punctuation.
