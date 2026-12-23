<p align="right"><b>English</b> &nbsp;·&nbsp; <a href="extension.ru.md">Русский</a></p>

# Browser extension

← [Back to the README](../README.md)

What it may see: [privacy](../extension/store/privacy.md).

Optional: without it the remote, files and copied links work as before; the panel's *Don't show* puts its offer away.

Works in Chrome, Edge, Brave, Opera, Vivaldi, Yandex Browser and Firefox; the Safari build hasn't been
tested yet. The FlingPort app must be installed; the extension comes inside it.

- A *Cast this tab* button, or *Resume on TV* from the same point if the video is already playing.
- What is playing, pause, seek and volume. While its popup is open, Space pauses and ← / → seek. The TV remote is in the FlingPort panel.
- The video goes to the TV with the audio track you chose, in any language.
- Sending a link, video or page from the right-click menu.
- A queue: add the tab, a link or one of the page's videos, change the order. It is the queue of the FlingPort panel.
- Recent casts, the same list as in FlingPort. Nothing from private windows is kept.
- **Alt+Shift+C** and shortcuts you can assign yourself.
- The same 31 languages as the app, chosen by the browser's language.

With the extension FlingPort knows which tab is open, so *Cast this tab* in the panel and the system-wide
shortcut work with any of these browsers. The extension talks only to FlingPort on the same computer
(`http://127.0.0.1:47613`, or the next free port up to 47622); web pages are refused. FlingPort asks you once before
it lets in an extension it doesn't know: press **Allow** only if you installed the FlingPort extension yourself. In Chrome and Edge its own is let
in without a question; Firefox gives the extension a new ID, so there the question comes. Answered wrong? *Settings → Casting → Ask about
extensions again*.

| Browser | Install |
|---|---|
| Chrome, Edge, Brave, Opera, Vivaldi, Yandex | Windows and Linux: *Settings → Casting →* **Install the extension…**, or **Install** in the panel's *Browser extension* card (on Windows it loads the extension into Chrome or Edge for you; elsewhere it opens the folder and shows the steps). By hand: `chrome://extensions` → Developer mode → **Load unpacked** → the `extension\chrome` folder of the installed app (Windows: `%LOCALAPPDATA%\Programs\Fling\extension\chrome`; Linux: `~/.local/share/fling/extension/chrome`; macOS: *Settings → Casting → Show extension folder*) |
| Firefox | `about:debugging` → **Load Temporary Add-on** → the Firefox zip that the installed app keeps in its `extension` folder (macOS: `manifest.json` in its `firefox` folder). A permanent install needs Developer Edition until it's on AMO |
| Safari (Mac) | `extension/safari/build-safari.sh` on a Mac with Xcode; needs FlingPort (the macOS build or `desktop/fling_app.py`) running on that Mac (not tested yet) |

Details: [Windows guide → Part 2](install-windows.md#part-2-the-browser-extension).
