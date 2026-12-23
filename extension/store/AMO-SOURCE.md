# FlingPort browser extension — source for review

This is the source of the FlingPort extension as submitted to addons.mozilla.org. The submitted
files are the same code with its comments removed by `tools/strip_comments.py`; nothing is
minified, bundled or transpiled, and there are no third-party libraries.

## Rebuild

Requirements: Python 3.9 or newer (standard library only). Any OS.

```sh
python extension/build.py firefox
```

The result is `extension/dist/fling-firefox-<version>.zip` (and the unpacked
`extension/dist/firefox/`). The zip is reproducible — sorted names, a fixed date and mode — so it
is byte-for-byte the submitted file:

```sh
sha256sum extension/dist/fling-firefox-*.zip      # macOS: shasum -a 256 …
```

## What is where

| Path | What |
| --- | --- |
| `extension/src/` | the extension: `background.js` (event page), `popup.*`, `options.*`, `_locales/`, `icons/` |
| `extension/build.py` | writes `manifest.json` for each browser, strips comments, checks store rules, zips |
| `tools/strip_comments.py` | removes `//` and `/* */` comments from `.js` and `.css` (keeps licence headers) |
| `extension/tests/` | `node --test extension/tests/*.test.js` — addresses, messages, the page's player, texts |

## What the extension does

It talks only to the FlingPort desktop app on the same computer (`http://127.0.0.1:47613`, or the
next free port up to 47622) and asks it to play the current tab on a TV (Chromecast / Google TV).
It sends no data anywhere else; the popup loads the cover of what plays from the address the TV or the app gives. See `extension/store/privacy.md` in the repository:
https://github.com/orfixe/flingport/tree/main/extension/store
