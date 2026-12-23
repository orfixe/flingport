# Store listing — English

**Name:** FlingPort — cast to TV

**Summary (132 characters at most; the manifest's description):**
Cast this tab to a Chromecast / Google TV and control the TV. Works with the FlingPort app (Windows, macOS, Linux).

**Other languages:** name and summary come from `src/_locales/<language>/messages.json` by themselves. The Chrome
Web Store lists only the languages it knows: az, be, hy, ka, kk, ky, uz are used by the browser, not by the store page.

**Category:** Chrome: Productivity → Tools · Firefox: Photos, Music & Videos

**Description:**

Send the video you are watching in the browser to your TV in one click — and it carries on from
the same moment.

FlingPort is a free, open-source companion for Chromecast, Google TV and Android TV. This
extension adds a "Cast this tab" button to the browser; the FlingPort desktop app on your computer
does the casting.

• One click or Alt+Shift+C: the tab goes to the TV, at the position you were watching
• YouTube plays in the TV's own YouTube app — with the audio track (dub) and the captions
  language you had on
• Twitch VODs, VK Video, Rutube, OK.ru, TED and many other sites yt-dlp knows; plain video files
  and streams too
• A video embedded in an article (YouTube, VK, Rutube, Twitch…) is cast by itself
• Right-click any link, video or page: "Cast to the TV"; selected text can be typed on the TV
• Optional: a small "Cast to the TV?" card on YouTube video pages, with the TV to pick
• Shortcuts for play/pause, ±30 s and volume, assigned in the browser
• A queue: add the tab, a link or one of several videos on the page, and change the order (Windows, Linux)
• Recent casts, one list with the FlingPort app on your computer (Windows, Linux)

**Requires the FlingPort app** (free): https://github.com/orfixe/flingport — Windows, macOS and
Linux. Without it the extension shows how to install it.

**Private by design:** the extension talks only to the FlingPort app on your own computer
(127.0.0.1). No accounts, no analytics, no servers. Privacy policy:
https://github.com/orfixe/flingport/blob/main/extension/store/privacy.md

DRM-protected services (Netflix, Kinopoisk, Disney+ and the like) can't be cast from a tab —
open them in the TV's own app.

FlingPort is a port of Fling by Damion Rashford and Tatiana, with their permission. MIT licence.

**Support / homepage:** https://github.com/orfixe/flingport
**Privacy policy URL:** https://github.com/orfixe/flingport/blob/main/extension/store/privacy.md

**Screenshots (1280×800 or 640×400):** take the popup states with
`python docs/screenshots/shoot_popup.py light out.png <state> en` (casting, resume, embedded) and
place them on a 1280×800 canvas next to a browser window; the store does not accept the bare
320 px popup.
