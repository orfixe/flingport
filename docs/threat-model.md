# Threat model

What FlingPort protects, from whom, and where it does not. For contributors; how to report a hole is in
[SECURITY.md](../SECURITY.md). The faults named here have tests in `desktop/tests/test_security_borders.py`,
`test_tvtrust.py` and `test_release_mac.py`, and in `android/test/KeysCheck.java`.

## What is worth taking

| What | Where it is | What it gives |
|---|---|---|
| ADB key | key vault | everything on an Android TV: apps, files, the screen |
| Samsung token, LG key, Android TV certificate, Bravia key | key vault; the Bravia key is in the settings | the remote: keys, typing, apps |
| Files being cast | the computer's or the phone's small server | the film, the photos |
| Links, titles, names, addresses | settings, log, the report for the developer | what the household watches |
| The Windows login hash | sent by Windows to any `\\host\share` a program opens | the account's password, by guessing |
| Release key and its password | the maintainer's computer only | every installed copy |

## Who is not trusted, and what stops them

| Who | Reaches | Rule |
|---|---|---|
| A web page, a video's title | extension → bridge → labels, tooltips, questions, the TV | text is never markup (`fling_safetext`); links are http(s) only |
| A device on the Wi-Fi, a TV's answer | search, names, covers, UPnP addresses | an address from an answer is asked only when it is http(s) on the TV itself (`fling_nettv.lan_open`, `_on_tv`); replies have a size limit |
| Anyone else on the network | the servers for cast files | a random part in the address (`fling_cast_files`, `MediaServer.java`); Samsung files go to the TV's address only |
| A playlist, subtitles, an APK from a stranger | the media queue, "Install on TV" | no network paths; an APK is installed only by the person |
| A mini app | its web view and proxy | the hosts and permissions the person ticked |
| Another account on the computer | `/tmp`, local sockets | copies are in the account's own folder; the bridge refuses connections of another account's programs (`fling_peer`) |
| Another program of the same account | everything the account has | not stopped: DPAPI, the Keychain and file rights end here |
| A device on the tailnet | the gateway's ports | off by default; only the VPN's own addresses. Cast and Roku have no login: whoever is let in can use them |
| Other apps on the phone | FlingPort's exported screens | `content:` files of others only; host and port come from FlingPort's own calls only |
| Other apps on the TV | Fling Agent's sockets and state | only adb's shell, root and the system |
| A copied file of the site, a false release | the updater | signature, version and SHA-256 before anything runs; Android checks the APK's certificate |
| A device that calls itself your TV | the search, the key vault | it is found by its MAC or name, but a Samsung token or an LG key goes only to the address where the TV last took it, and only to the certificate seen there (`fling_tvtrust`, `KeyBook.sendable`); otherwise the TV asks on its screen again |
| Whoever can change a file on its way into a release | the Mac files signed on the maintainer's PC | GitHub's attestation of the exact commit, a code read off the Mac, or an earlier signed list (`windows/mac-files.ps1`) |
| Code used in the build | the release password | only `fling-sign` gets it, not pip, cargo or PyInstaller |
| The reader of a public issue | the report | names, links, logins, keys and public addresses are taken out; how many links there were stays |

## Known limits

**Who is this TV.** A TV says its own MAC and Cast id, and its certificate doesn't tell it from others: Samsung sets
of one generation show the same "SmartViewSDK" certificate, and LG ships one certificate with its private key on every
webOS TV. So a device that takes the TV's own address while the TV is off and shows the same certificate still gets
the key; one that shows up at any other address doesn't. A pretender there can still let FlingPort in without asking
anything, and then gets what is typed. The key opens only that TV's remote. ADB's private key is never sent.

**A cast file's address can be asked from the TV.** Cast tells any device on the network what plays, the
address with its random part included. The random part keeps out scanners and web pages, not someone who
speaks Cast.

**A stolen phone or an open session.** The keys open without a further question. On the TV, remove the device
(Android TV: revoke USB debugging authorisations and unpair the remote; Samsung: Device Connection Manager;
LG: reset the mobile connections).

**The bridge** has no password: a program of the same account can ask it to cast. Web pages cannot. A strange browser
extension is asked about first, but one that may change headers and knows the ID of the allowed extension can pass for it.
And the extension can't tell FlingPort from a program that took port 47613 first and answers like it: that program would
get the address and title of the open tab (no cookies, no login from the address).
