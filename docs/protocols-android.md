# The Android app: how it talks to TVs

See also [Protocols](protocols.md). Everything here is the app's own code (`android/src/app/fling`), with no
protocol libraries. The class that does the work is in brackets.

## Finding a TV

- **mDNS** (`Discovery`): `_googlecast._tcp`, while the app is on screen. One service is resolved at a
  time, a busy resolver is asked again after 0.3 s, and only the IPv4 address is kept. A speaker
  group is told apart from the speaker at the same address by its port (`CastBook`).
- **SSDP** (`Ssdp`): one search for Samsung, LG, Roku, Philips and Panasonic at once, 3 s, sent twice.
  An answer counts only after the TV's own description or API confirms the system.
- **Sweep** (`TvFinder`): the phone's /24 on port 5555, 16 connects at once, 0.6 s each, for TVs that
  announce nothing; at most 32 are taken. Not done when a VPN answers for every address.
- **By address:** every protocol is asked at once, 4 s in all. Only an answer in the protocol counts,
  not an open port, because a VPN may accept any connection itself (`TalkBack`, `Tailnet`).
- **Tailscale and similar VPNs:** addresses of the VPN are used as they are; mDNS and SSDP don't cross
  it, so such a TV is added by address.

## Which TV it is

- A TV is followed to a new address by what it says about itself, never by name or model: the Cast id,
  the MAC (Samsung, Roku, Philips when it tells one), the uuid (LG), the serial or MAC (a TV known only
  over ADB). A Panasonic Viera tells none of these to FlingPort and has to be found anew.
- When the chosen TV is removed, no other is chosen.
- **Certificates:** those on ports 6466, 6467, 8002 and 3001 are remembered on the first connection; a
  changed one is refused. A Cast device proves itself with Google's device certificate instead (`CastAuth`).
- **Keys and tokens** are in the app's encrypted store (`KeyVault`): the ADB keys, the remote's
  certificate, the Samsung token, the LG key, the YouTube link. Certificate pins and ports are not secret
  and are kept in ordinary app files. Copies made by versions up to 0.10.9 stay in the app's private
  files until the person resets that key.

## The network the connection goes over

- A connection to an address in the phone's own Wi‑Fi or cable network is bound to that network
  (`Lan`, `Network.bindSocket`), so mobile data or a full VPN doesn't take it away. This covers
  the TCP, TLS, UDP and HTTP connections to TVs.
- It is not bound when a VPN itself routes that home network, and never for 100.64.0.0/10.
- When the VPN refuses (`EPERM`), the ordinary route is used.
- A TV that doesn't answer gets a reason from the phone's own networks alone (`LanRule.whySilent`); nothing is
  sent for it:

  | The phone | The app says |
  | --- | --- |
  | has no Wi‑Fi or cable network | turn Wi‑Fi on |
  | is in another network than the TV | put both on one router |
  | is in the TV's network, but a VPN refuses the bound connection or routes that network itself | the TV is off or a VPN is in the way |
  | is in the TV's network, and the check went out by it | the TV is off or asleep |

  The VPN alone is never blamed: that takes proof that the TV is there, and since Android 10 an app can't read
  the neighbour table. For a name, a 100.64.0.0/10 address or a TV reached through a VPN no reason is given.
- News of the network (`NetWatch`, `NetNews`): another default network, or none, clears the misses counted so far
  and checks the TV again; a change of what the same network can do only checks; a change of signal does nothing.

## Staying connected

| | Notices a dead link | Reconnects |
| --- | --- | --- |
| Android TV Remote | 16 s without a word (the TV pings) | after 2, 4, 6 s, then 1 → 30 s while on screen |
| Google Cast | 16 s without a word (FlingPort pings every 5 s) | with the next command or status poll |
| Samsung | 12 s (ping every 5 s) | 1 → 30 s |
| LG webOS | 12 s (ping every 5 s), once the TV has answered a ping | after 3.2 s, then when the TV answers again |
| Roku, Philips, Viera | no lasting link: each request has 4 s | the next request; keys within 3 s of a failure are skipped |
| ADB, single commands | 8 s per answer | a new connection per command |
| ADB, long-lived | about 20 s of silence (TCP keep-alive, Android 10+), 15 s for a write | fast keys after 30 s, LIVE 6 times, 1 → 8 s |

- **On screen** the chosen TV is checked every 10 s; two misses in a row show it as away, then the
  checks slow down to 30 s. A change of network checks at once.
- **In the background** the search, the polls and the fast channel stop. What was cast from the phone
  keeps playing: `CastService` holds a media notification and serves the file, and ends 20 s after
  playback does.
- **Home-screen remote:** its own short session, closed 8 s after the last key. A key that waited
  more than 2 s is dropped.
- **Turning on:** Wake-on-LAN, three packets to ports 9 and 7, for a TV whose MAC is known.
  Android TV gets its power key over the remote or `KEYCODE_WAKEUP` over ADB.

## ADB (`Adb`, `AdbLink`, `AdbPair`)

- **Ports:** 5555 (2.5 s, tried twice). When it is closed, the wireless debugging port found over
  `_adb-tls-connect._tcp`, or the last one known.
- **Port 5555:** `CNXN` → `AUTH`: each key of the phone signs in turn. The public key, which makes
  the TV ask **Allow debugging?**, is sent only when the person asked for it; the answer is waited for
  90 s, and after a refusal the TV isn't asked for 5 minutes. The home-screen remote never asks.
- **Wireless debugging:** `STLS`, then TLS 1.3 with the ADB key as the client certificate. Pairing with
  the 6-digit code (`_adb-tls-pairing._tcp`, SPAKE2, AES-128-GCM) needs Android 12 on the phone.
- **After a TV restart** 5555 may stay closed. When ADB works, FlingPort turns wireless debugging on
  as the way back, once per TV, and says so.
- **One command** is one connection. **`AdbLink`** is one connection with many streams: `shell:`,
  `sync:`, and the scrcpy server's `localabstract:` sockets.
- **States told to the person:** debugging is off, the TV is asking, not allowed, a pairing code is
  needed. A TV that is only unreachable also reads as "off" until it answers again.
- **Used for** app list, icons and installing, screenshots, the playing title, sleep and wake-up,
  HDMI-CEC information, keys when the remote isn't paired, LIVE, mouse and gamepad, the phone's sound.

## LIVE, fast keys, mouse, gamepad (`Scrcpy`, `ControlSession`)

- The scrcpy server is pushed to the TV and its SHA-256 is checked before use. LIVE opens video and control;
  fast keys, mouse and gamepad share a control-only session that closes 5 s after the last user.
- LIVE is 1280 px, 8 Mbit/s, 60 fps at home and 1024 px, 3 Mbit/s over a VPN; three stalls in 20 s
  lower the quality.
- When the control session fails, keys go over the paired remote or plain ADB.

## Samsung (`Samsung`, `SamsungLink`)

- WebSocket on 8002 (TLS); 8001 only when 8002 is refused and no token is known. The TV asks
  **Allow** once and gives a token, kept by the TV's MAC.
- Keys, typing, apps, links and power go over the WebSocket; the volume level and files over UPnP on
  port 9197. Keys pressed while the link opens wait up to 15 s, 40 at most.
- The link closes after 10 minutes without use. Screen mirroring opens Android's own screen for it.

## LG webOS (`WebOs`)

- SSAP over a WebSocket on 3001 (TLS), then 3000. The TV asks once and gives a key.
- A second socket carries the keys and the pointer. Volume is a subscription; apps, links, files, typing and
  power off are requests. When the TV refuses to open an app, a link or a file, the app says so.

## Roku, Philips, Panasonic (`NetTv`)

- **Roku:** ECP over HTTP, port 8060. Keys, typing, apps, files in *Play on Roku*. No volume level.
- **Philips without Android TV:** JointSpace over HTTP, port 1925. Keys and the volume on the TV's own
  scale. No typing, apps or files.
- **Panasonic Viera:** SOAP over HTTP, port 55000. Keys, volume, files. Sets that demand an encrypted
  session (about 2018 and later) refuse, and Wake-on-LAN isn't possible: the MAC is unknown.

## Google Cast (`Cast`, `MediaServer`)

- Media status, play, pause, seek, speed, queue, volume, and loading into the Default Media Receiver
  (20 s for it to start). YouTube links go to the TV's own app or over the Lounge API.
- **Files from the phone** come from a small HTTP server in the app: a random port, a random token
  in the path, ranges, up to 6 requests at once, on the address of the network the TV is in.

## The TV behind a box (`TvAudio`, `AudioChain`)

- The box's `dumpsys hdmi_control`, read over ADB, names the maker of the TV. Volume goes to that
  TV only when FlingPort knows exactly one TV of that maker. Without ADB on the box the TV
  is unknown, and the volume keys go to the box.
- Samsung, LG, Philips, Viera and Roku are driven by their own protocol; others (Sony) over UPnP
  `RenderingControl`. The minimum and maximum of its volume are read from the service's own description;
  0–100 when it gives none.

## YouTube Lounge and infrared

- **Lounge** (`YtLounge`): the same link by TV code as on the PC, in the app's own client.
- **Infrared** (`IrRemote`): phones with an emitter only. Nothing comes back, so nothing is confirmed.

## Where the PC differs

- The PC uses the `adb` program, catt, androidtvremote2 and pyytlounge; the app has its own clients.
- The PC picks the route itself on its side; the app relies on Android's `bindSocket`.
- Only on the PC: Kodi and DLNA renderers as remotes, Miracast, the Bluetooth remote.
- Only in the app: infrared, the home-screen remote, the phone's own sound played on the TV.
- Both read the UPnP volume range. Both ping Samsung and LG every 5 s and drop a link that went
  silent, once the TV has answered a ping: the app after 12 s, the PC after 15 to 20 s.
