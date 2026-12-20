# Publishing the extension

Nothing here publishes anything: these are the texts and checks a maintainer needs to submit
the extension by hand.

| File | For |
| --- | --- |
| `listing.en.md`, `listing.ru.md` | store name, summary, description, category, links |
| `privacy.md` | the privacy policy (EN + RU) — link it as the policy URL in both stores |
| `permissions.md` | why each permission is needed (Chrome "Privacy practices", AMO reviewer notes) |
| `AMO-SOURCE.md` | goes into the AMO source package as its README |

## Build and check

```sh
python extension/build.py --source
```

builds Chrome, Firefox and Safari, refuses to build when a store rule is broken (`check_store`:
name and description lengths in every language, icon files and sizes, permissions not listed in
`permissions.md`, a custom CSP, scripts from the network, `eval` / `new Function` / `innerHTML`),
writes `dist/fling-source-<version>.zip` and rebuilds Firefox from it to prove the bytes match.

## Upload

- **Chrome Web Store:** `dist/fling-chrome-<version>.zip`. Fill single purpose and permission
  justifications from `permissions.md`; "Are you using remote code?" → No. Store icon 128×128:
  `src/icons/fling-128.png`. Screenshots 1280×800 (see `listing.en.md`).
- **addons.mozilla.org:** `dist/fling-firefox-<version>.zip`; "Do you need to submit source
  code?" → Yes (comments are stripped by a script), upload `dist/fling-source-<version>.zip`.
  The add-on id is `fling@orfixe.github.io`; data collection: none.
- **Safari:** `extension/safari/build-safari.sh` on a Mac; App Store distribution needs a signed
  app (not set up).

## Not checked by the script

- The stores' own linters (`web-ext lint`, the Chrome Web Store review) — run `npx web-ext lint
  -s extension/dist/firefox` before an AMO upload when Node is at hand.
- Promotional images (Chrome: small tile 440×280) and screenshots.
