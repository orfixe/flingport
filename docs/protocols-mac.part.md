<!-- Part of docs/protocols.md: how the Mac app talks to each kind of TV. Read from the code at
     mac/keyboard-help; nothing here was measured on a live TV. -->

## macOS: how each link works

One list of devices, one chosen device. What kind it is decides which of the links below carries
keys, text, apps, volume and casting. An address where the Android TV remote answers (6466) is
always an Android TV, even when it also speaks DLNA or DIAL.

### Finding and telling apart (all kinds)

- **Three searches at once**, each reporting a TV as soon as it answers (`TVFinder`): Cast over
  mDNS (`_googlecast._tcp`), Samsung (SSDP and the TV's `:8001/api/v2/`), and the network TVs
  (SSDP: LG, Roku, Panasonic, MediaRenderer, DIAL). A search that fails says nothing about the
  others; one that hears nothing leaves the list as it was.
- **Kept between runs:** the list, the chosen TV, each TV's ids. A TV that doesn't answer stays on
  the list, shown offline.
- **A new address** (the router's lease): the chosen TV is followed by its network card (ARP),
  then by its Cast id, then by name and model when exactly one such TV answers at an address that
  wasn't on the list before. The Android TV pairing, the ADB port, the Samsung token (kept by MAC)
  and the LG key (kept by the TV's id) go along. Another device on the old address is never taken
  for the chosen one: nothing is chosen until the person picks.
- **Removed by hand:** the chosen TV removed from the list leaves none chosen, also after a
  restart and the next search.
- **"Add by IP":** every kind is asked at once and accepted by its own answer, never by an open
  port.
- **Online or not:** one knock every few seconds on the ports of that kind (Cast 8009 / 8008,
  remote 6466, ADB 5555 and the kept ADB port; a Samsung 8001 / 8002; LG 3001 / 3000; Roku 8060;
  Philips 1925; Panasonic 55000; Kodi its port; DLNA its usual ports). "Not answering" needs two
  misses in a row; the second check comes 2 s after the first miss.
- **The Mac slept or changed network:** checks made around it are dropped; 2, 4 and 8 s after
  waking the TV is looked for and its remote connected again.
- **Errors the person sees:** "Not found" (with TVs known), "No devices found", "The Mac isn't on
  a network", "macOS keeps Flingport off the local network" (with the way to allow it), "The VPN
  on this Mac keeps Flingport out of your home network".

### Android TV Remote v2 (Google TV, Android TV)

- **Told by:** its Cast record; by IP, by the certificate it shows on 6466 or 8009, or its Cast description on 8008.
- **Pairing:** TLS to 6467 with this Mac's own certificate (one per TV, in the key vault); the TV
  shows six characters. Errors: "That code doesn't
  match", "The TV rejected the pairing code. Start over.", "Flingport couldn't prepare this Mac's
  remote key".
- **Session:** TLS to 6466. The TV reports power, the app on screen, its volume and whether a
  text field is open. Keys, held keys, text into the TV's own keyboard, app links, voice search
  (the Mac's microphone).
- **Reconnecting:** after a drop, by itself, 1, 2, 4 … 30 s apart; at once when the TV answers
  the online check again or the Mac wakes. It stops for good only on the TV's own "no" (handshake
  refused, not paired).
- **Revoked on the TV** (reset, update): "The TV has forgotten this Mac…" with "Pair". A pairing
  mark Flingport dropped itself gets three quiet attempts per run, nothing on the TV's screen.
- **Not paired:** keys are not sent into the void; the panel says once to pair. Volume keys still
  go to a TV behind the box when that one is reached over its own network remote.

### Google Cast

- **Found by:** mDNS, each record reached once over TCP on the network that answered.
- **Casting and its status:** `catt` (a separate program), always by IP. Play / pause, seek, stop
  and the Cast volume go through it.
- **Reconnecting:** none is kept; each command is its own connection.
- **Errors:** catt's own, put into plain words ("TV … is not responding", the page can't be
  cast, yt-dlp found nothing).

### ADB over TCP

- **Own adb server** on port 15037 (`adb -P`), so Android Studio's server on 5037 is never used
  or stopped.
- **Ports tried on "Connect":** typed, kept for this TV, announced over mDNS (wireless debugging),
  5555.
- **What the TV asks:** "Allow debugging?" (the panel waits 2 minutes and connects when it is
  pressed), or a six-digit code for wireless debugging; with no port open the panel says
  debugging is off and watches 5 minutes for it to come on.
- **Reconnecting:** only to a TV that worked before. Each poll that fails tries one quiet
  `adb connect` on the kept port; when that port is silent, the port the TV announces now (wireless
  debugging takes a new one after a restart). Three missed polls drop the link; a refusal
  ("unauthorized") stops the polling for 5 minutes so the TV isn't asked again and again.
- **Used for:** what plays (media sessions), HDMI-CEC volume state and its switch, where the sound
  goes, screenshots, installing APKs, Latin text and Del / Enter without a paired remote, one-way
  power keys, the TV helper, LIVE (scrcpy).

### Samsung (Tizen, 2016 and later)

- **Told by:** SSDP and `http://TV:8001/api/v2/`.
- **Remote:** one WebSocket, `wss://TV:8002` (the TV's self-signed certificate, accepted for that
  address only), `ws://TV:8001` for a 2016 set. The first time the TV shows "Allow?"; the token it
  gives is kept by the TV's MAC.
- **States the person sees:** "Connecting to the TV…", "Press Allow on the TV screen" (30 s),
  "The TV refused the connection…" with where to allow it on the TV, "The TV doesn't answer".
- **Reconnecting:** by itself only with a kept token, so "Allow?" never appears uninvited: at
  launch for the remembered TV, when the TV answers again, at most once in 30 s while it answers
  and the remote is down.
- **Volume:** read over UPnP RenderingControl (9197), set there or, when the TV refuses that, by
  its volume keys over the open remote.
- **Also:** apps by Tizen id, text, links and files over DLNA, Wake-on-LAN. No voice search.

### LG webOS

- **Told by:** SSDP or its UPnP description, and the SSAP port answering.
- **Remote:** a WebSocket, `wss://TV:3001`, `ws://TV:3000` for older sets. The first time the TV
  asks on its screen; the key it gives is kept under the TV's id.
- **Reconnecting:** by itself only with a kept key. Refused: "The TV refused the connection."
- **Does:** keys, text, apps from the TV's own list, links, the volume as a level, power off,
  Wake-on-LAN.

### Roku, Philips (JointSpace), Panasonic Viera

- **Roku:** ECP over HTTP on 8060. Keys, text letter by letter, apps from its own list. Volume
  keys only.
- **Philips:** JointSpace over HTTP on 1925 (sets without Android TV). Keys, the volume with its
  own range. No text.
- **Panasonic:** SOAP on 55000. Keys, the volume. No text; it can't be turned on over the network.
- **No pairing, nothing kept:** connecting is one question the TV answers. One lost request on
  weak Wi-Fi is asked again before the remote is called down.

### Kodi, DLNA renderers, Fire TV

- **Kodi:** JSON-RPC over HTTP (8080, or the port its renderer names). A login, when Kodi wants
  one, is asked for once and kept in the Keychain. "Kodi asks for its web server login", "Kodi
  didn't take this login…".
- **DLNA / UPnP MediaRenderer:** AVTransport for files and direct links, RenderingControl for
  volume and mute. The volume's own scale is read from the renderer's description (some count to
  30, 50 or 60, not 100). Players on a PC, phone or NAS are not listed. "A DLNA TV plays files and
  direct links to video or music, not web pages."
- **Fire TV:** told by DIAL (or by ADB when added by IP); driven over ADB on 5555. "Allow USB
  debugging on the Fire TV screen", "adb isn't installed".

### Behind a VPN

- **Past the tunnel, through the Mac's own card:** the Android TV remote, the online check, the
  certificate checks, SSDP, plain HTTP to a home address (Roku, Philips, Panasonic, Kodi, DLNA,
  the Samsung and LG descriptions).
- **Not past it:** the two WebSocket remotes (Samsung, LG) and the two outside programs (`catt`,
  `adb`) go the system's way. When a VPN has taken the home network and the TV itself answers, the
  panel names the VPN instead of "off or on another network".

### Known gaps (not fixed here)

1. **Samsung and LG remotes under a VPN that takes the home network** don't connect: their
   WebSocket would have to be carried over a connection bound to the Mac's card.
2. **Casting and ADB under such a VPN** likewise: both are other programs with their own sockets.
3. **Widgets:** a key for a Samsung, LG or Roku counts as sent before the TV answers; the widget
   waits 5 s, the volume up to 12 s.
4. **A TV behind a box with a volume scale that isn't 0–100** is stepped in percent; on a short
   scale a step may round to nothing.
5. **Philips sets with Android TV** (HTTPS on 1926 with its own pairing) are driven only as
   Android TVs.
