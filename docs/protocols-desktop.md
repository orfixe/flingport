# Windows and Linux: how the app talks to TVs

ADB has its own section in [Protocols](protocols.md#adb-over-tcp).

## Common to all

- **Who a TV is:** its MAC address, its Cast uuid or its UPnP id (UDN). A new address with the same id is the same
  TV; keys and tokens move with it. One that tells none (Kodi, an LG before its first connection) is followed to a
  new address only if exactly one new entry has the same kind, name, model and network card, as this computer's
  neighbour table shows it. Never by the name alone.
- **One line per TV:** two addresses that have just answered with one id (cable and Wi-Fi) are one line. Another TV
  at a known address takes nothing over from the one before. Two TVs of one name show their addresses and keep
  settings of their own.
- **Search:** mDNS (`_googlecast._tcp`), SSDP from every local address, and direct questions to an address
  typed by hand. A failed or empty search removes no TV from the list.
- **A VPN or a system proxy:** requests to a TV never use the system's proxy. When a VPN has the
  route to the home network, FlingPort connects by the home network card first, and the ordinary
  way if that fails: the Android TV remote (ports 6466 and 6467), Cast (port 8009) and the gateway.
  Wake-on-LAN and the address offered for files use the home card too. In the installed build
  `catt` is FlingPort itself and connects the same way; a separately installed `catt` follows the
  system's settings. A TUN that "accepts" every connection isn't taken for an answer: the TV has
  to say something. `adb` and the Samsung and LG links (Qt WebSocket) can't choose the network
  card. When one of them fails and the TV does answer by the home card, FlingPort says that the
  VPN is in the way.
- **On or off:** ports are tried every 6 s with the panel open, every 25 s otherwise. Two failed checks in a
  row mean "off". A gap of more than 45 s between checks means the computer slept: lasting links are
  dropped, and for 25 s a failed check changes nothing.
- **Coming back:** when the TV answers but its remote is down, FlingPort connects again at most once in 30 s,
  and only if that puts no question on the TV's screen. A key, text, tile or link pressed
  meanwhile is sent if the link is back within 4 s.
- **Keys and tokens** are kept in the key vault: encrypted with DPAPI on Windows, a file only the user can read
  on Linux.
- **Threads:** Samsung and LG WebSockets run on the UI thread (asynchronous); Roku, Philips, Viera, Kodi and
  DLNA have one worker thread each; Android TV Remote and YouTube Lounge have an asyncio thread each. A press
  that waited more than 6 s in a queue is dropped.

## Google Cast

- **Found and known by:** mDNS, port 8009; the Cast uuid.
- **Status:** one lasting [pychromecast](https://github.com/home-assistant-libs/pychromecast) connection.
  After a failure the next try is 20 s later.
- **Commands:** [catt](https://github.com/skorokithakis/catt), one process each. No pairing.
- **Works:** links, files, queue, play / pause / seek / stop, Cast volume. No arrows, no text.
- **On / off:** "on" casts a page for a moment, which wakes the TV over CEC. Cast has no "off".
- **Said when it fails:** "The TV didn't answer. Make sure it is on and try again."

## Android TV Remote v2

- **Pairing:** port 6467, the 6-character code from the TV. **Session:** port 6466, a client certificate
  made on this computer.
- **Kept alive:** the TV pings every 5 s; 16 s of silence end the session and it is opened again.
- **Refused:** a rejected certificate is tried again after 2, 4 and 6 s. Three rejections over more than 60 s
  mean the TV forgot this computer, and pairing is offered again.
- **Works:** keys, power, text, app links, voice, the TV's volume level (set by walking the volume keys).
- **Unpaired, with no ADB and no Bluetooth:** a key or a text says "The remote isn't paired…".

## Samsung (Tizen)

- **Found:** SSDP and `http://TV:8001/api/v2/`, which also tells the MAC address and the power state.
- **Remote:** WebSocket, port 8002 (TLS), or 8001 on 2016 sets. The TV asks *Allow?* once and gives a token.
- **Time limits:** 4 s without a token, 15 s with one, 30 s for the answer on the TV. A TV with a token is never
  tried on 8001: that would ask again.
- **Works:** keys, text, the list of installed apps, links (its browser or the app), one file at a time over DLNA,
  screen mirroring over Miracast.
- **On:** wake-on-LAN. **Off:** `KEY_POWER`, after the TV has said that it is on. If the link is down, "off" is
  sent as soon as it is back, within 20 s. A TV without `PowerState` in its description goes on answering for two
  minutes after it was turned off: one that answers is taken for on, but a group, a scene and the sleep timer
  refuse for three minutes after FlingPort sent its power key or after it came back from a silence.
- **Volume:** the level and mute are read and the level is set over UPnP (port 9197), only while a window shows it,
  once the TV has allowed FlingPort. A TV that doesn't answer there gets − / mute / +.

## LG webOS

- **Found:** SSDP `urn:lge-com:service:webos-second-screen:1`, or an answer on 3001 / 3000.
  The MAC address is learned after the first connection.
- **Remote:** SSAP over WebSocket, 3001 (TLS), then 3000. The TV asks on its screen and gives a client key.
  8 s to connect, 60 s for the answer on the TV. Arrows and buttons use a second, "pointer" socket.
- **Works:** keys, text, app list, links, media files.
- **On:** wake-on-LAN. **Off:** `ssap://system/turnOff`. That request turns *on* a set in standby that kept
  its network, so the sleep timer's "off" asks `getPowerState` first. Older sets lack it and are asked for the app on
  the screen (none in standby); one that tells neither gets nothing, and it is said.
  With the link down FlingPort connects first, for up to 20 s.

## Roku (ECP)

- **Found:** SSDP `roku:ecp`, port 8060; `/query/device-info` tells the name and the MAC addresses.
- **No pairing.** Since Roku OS 14.1 keys need *Settings → System → Advanced system settings → Control by mobile
  apps: Enabled*. On 401 or 403 FlingPort names that setting.
- **Works:** keys, text letter by letter, app list, links, files through *Play on Roku*. `PowerOn` and `PowerOff` go one
  way only, so they are sent once more when nothing came back.
- **Not there:** the volume level; ECP doesn't tell it.

## Philips (JointSpace)

- **Found:** `http://TV:1925/…/system`; the MAC address from `network/devices` (API 5 and newer).
- **Works:** keys, volume. No text, no links, no files; each says so.
- **Off** (menu, group, scene, sleep timer) asks `powerstate` first: `Standby` toggles. API 1 sets don't tell it, so
  they are turned off by the power key only, and it is said.
- **Not supported:** Philips Android sets that want pairing on port 1926. They are driven as Android TV.

## Panasonic Viera

- **Found:** SSDP and `http://TV:55000/nrc/ddd.xml`.
- **Works:** keys (`X_SendKey`), volume and files over UPnP. No text, no links.
- **Not supported:** sets, mostly from 2019 on, that take keys only after pairing with a code. They are
  recognised by `X_GetEncryptSessionId` in `/nrc/sdd_0.xml` and the person is told. Their volume, play and pause
  go over UPnP instead.
- **On over the network:** no; it says so. **Off** is the set's `POWER` key, which toggles, so `GetMute` is asked first:
  a set in standby refuses it. A set without a media player can't tell and gets nothing, and it is said. For 15 s
  after an "off" no second one is sent.

## Kodi

- **Found:** JSON-RPC on port 8080. The web server's login is asked for once and kept by address.
- **Works:** keys, text, links, files, volume.
- **On over the network:** no; it says so.

## DLNA renderers

- **Found:** SSDP `MediaRenderer:1`. The description's address is looked up again when its port changed.
- **Works:** files, play / pause / stop / next / previous, volume where the renderer has RenderingControl.
- **A refused file:** the renderer's own list (`GetProtocolInfo`) is then asked, to tell a format it can't play from
  another refusal. Samsung and Viera the same.
- **The weakest kind:** used only when nothing better answers at that address. A chosen Cast TV never turns into it.

## Miracast

- **Windows:** opens the system's *Cast* window (Win+K) and picks the TV by its name there; if it isn't
  found, the person is asked to pick it. **Linux:** gnome-network-displays, if installed.
- **Only the picture.** No remote and no "off"; the connection belongs to the system.

## YouTube Lounge

- **Linking:** the TV code from YouTube's settings, or by itself while YouTube is cast. The linked TV is kept with its MAC
  address or Cast uuid, so a new address or name doesn't lose it.
- **Goes through the internet**, not the home network.
- **Not there:** a message when the link drops; the panel goes back to the other sources.

## The TV behind a box

- **Which TV:** the box's HDMI-CEC names the maker; of the known TVs of that maker exactly one must answer. Or it is
  chosen in Settings → Remote.
- **Volume:** Samsung over UPnP on port 9197, else by its remote's keys; LG, Philips, Viera and UPnP through their own
  protocols; Roku by keys only. HDMI-CEC only if the person picks it, never behind a Samsung.
- **On / off:** the box wakes or sleeps and the TV follows over CEC.

## Wake-on-LAN

- **Sent:** the magic packet, three times, to ports 9 and 7, by the system's own route and by every home card, to that
  network's broadcast address.
- **Needs** the MAC address and the TV's own setting for turning on over the network. LG, Philips and Roku sets that
  didn't answer after about 20 s: "The TV didn't turn on over the network…".

## Capabilities

| | Keys | On | Off | Volume level | Text | Apps | Links | Files |
|---|---|---|---|---|---|---|---|---|
| Google Cast | no | by casting | no | yes (Cast) | no | no | yes | yes |
| Android TV Remote | yes | yes | yes | yes | yes | by link | by Cast | by Cast |
| Samsung | yes | WoL | yes | yes | yes | yes | yes | one |
| LG webOS | yes | WoL | yes | yes | yes | yes | yes | one |
| Roku | yes | key + WoL | yes | no | yes | yes | yes | one |
| Philips | yes | WoL | yes | yes | no | no | no | no |
| Viera | yes | no | yes | yes | no | no | media only | one |
| Kodi | yes | no | no | yes | yes | no | yes | one |
| DLNA | playback | no | no | yes | no | no | media only | one |
| Miracast | no | no | no | no | no | no | no | no |

"Behind a box": the level is shown when the TV is driven through the box's panel; chosen by itself it has − / mute / +.
"Off" on Kodi and DLNA, and "on" on Viera, Kodi and DLNA, say that the TV can't do it over the network.

## What happens when something breaks

| | TV asleep or gone | TV back, or PC woke | New address | Refused on the TV |
|---|---|---|---|---|
| Google Cast | said; next try in 20 s | by itself | by uuid | – |
| Android TV Remote | said | by itself | by MAC / uuid | pairing offered |
| Samsung, LG | said; link dropped | by itself, if a key is kept | by MAC | said at every press; "Try again" |
| Roku | said | by itself | by MAC | the setting is named |
| Philips | said | by itself | by MAC, API 5+ | said |
| Viera | said | by itself | by UPnP id | code pairing is named |
| Kodi | said | by itself | by name and network card; the login is asked again | login window |
| DLNA | said | by itself | by UPnP id | said |
| Miracast | the system's window | by hand | by name (no other id) | the system's window |
