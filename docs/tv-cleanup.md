# Optimise TV (TV cleanup)

*Russian: [tv-cleanup.ru.md](tv-cleanup.ru.md)*

**Connection… → the TV's card → Optimise…** (with ADB connected; also in the Android TV keys behind the Android icon) shows which of the maker's ad, promo and telemetry
preinstalls are on the selected Android TV / Google TV, and lets you switch the ones you choose off.

> **Everything you do here is at your own risk.** FlingPort has not been tested on your TV, and things
> may go wrong. Any change can be undone with **Restore all**.

## What FlingPort does

- **Looks (read-only).** `getprop` (maker, brand, model, device), `pm list packages`,
  `pm list packages -d` (already off), the apps that answer the Home button and the keyboard in use.
  Opening the window only looks, and only over an ADB link that already works.
- **Offers only what is installed** and is on the lists for this TV's maker (plus the general
  Android TV / Google TV list). Never offered, whatever a list says: the system, Home apps, the
  setup wizard, Settings, the apps that open the HDMI inputs and channels, the package installer, keyboards, the remote service, Play services /
  Play Store, network / Bluetooth / HDMI / tuner services, DRM, Chromecast built-in (FlingPort casts
  through it) and FlingPort's own TV apps.
- **Nothing is ticked.** You choose (“Select all” ticks the Safe group); a confirmation repeats the warning and lists the packages.
- **Switches off, never removes:** `pm disable-user --user 0 <package>`, one package per command,
  the name checked against a strict package-name pattern and against the lists. No `pm uninstall`,
  no `pm clear`.
- **Remembers** each change in `fling.json` under the TV (maker, model, serial). **Restore all**
  runs `pm enable --user 0 <package>` for exactly those (`cmd package install-existing` first if the
  package went missing for the user).
- **Faster animations (optional):** window / transition / animator scales 0.5; the old values are
  kept and put back by Restore all.
- Failures are shown, not hidden (some system modules refuse to be disabled — that's harmless).
- **HDMI stays.** An app that asks for `TV_INPUT_HARDWARE` is never disabled: without it an input can stay black.
- **Checked afterwards.** The TV's own list says what is really off.
- **After a firmware update** the window names what the TV turned back on; **Disable again** switches just that off.
- **“Disabled on N TVs”** counts CleanYourTV's lists, one per TV model (552 of them).

## Risk levels

| Level | Meaning |
|---|---|
| **Safe** | Ads, promos, telemetry, demo modes, unused preinstalls: what you use keeps working. |
| **Caution** | A feature goes away (USB player, Miracast, a remote button, screensaver…) — the description says which. |
| **Expert** | System pieces some TVs rely on, or updaters. Folded and red in the window. |

## Coverage (501 entries)

| Profile | Safe | Caution | Expert |
|---|---|---|---|
| Android TV / Google TV (any maker, incl. Chromecast with Google TV, Google TV Streamer) | 67 | 73 | 3 |
| Xiaomi (Mi Box, Mi TV Stick, Mi TV / PatchWall) | 14 | 30 | 3 |
| TCL | 18 | 37 | 3 |
| Sony BRAVIA | 31 | 33 | 3 |
| Philips (TP Vision) | 10 | 25 | 0 |
| SHARP | 4 | 1 | 0 |
| NVIDIA SHIELD | 5 | 4 | 1 |
| Amazon Fire TV (Fire OS — a separate system; Amazon protects some services and updates may re-enable apps) | 21 | 37 | 0 |
| Hisense, Toshiba, Vidda (Google TV sets) | 16 | 16 | 0 |
| Skyworth / Coocaa | 15 | 5 | 0 |
| Changhong / CHiQ | 5 | 5 | 0 |
| Haier | 5 | 3 | 0 |
| Vestel and the brands it builds TVs for | 4 | 1 | 0 |
| XGIMI projectors | 2 | 1 | 0 |

Hisense TVs with VIDAA are not Android and have no ADB — not covered. Sponsored rows on the Google TV home come
from the launcher itself, which FlingPort never touches; Google TV's own *Apps only mode* (Settings →
Accounts) hides them.

The maker is matched from `ro.product.manufacturer` / `ro.product.brand` / `ro.product.model` /
`ro.product.device` and from marker packages (e.g. `com.sony.dtv.*`, `org.droidtv.*`).

## Sources

Each entry in `desktop/fling_tvtweaks.py` names its own sources, shown as links in the window.

- Universal Android Debloater Next Generation, package list with removal levels (Recommended /
  Advanced / Expert / Unsafe):
  <https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation/blob/main/resources/assets/uad_lists.json>
- CleanYourTV (Gathin23/cleanyourtv, MIT) — per-TV disable lists tested on real sets, pinned at
  commit `2e51b292`: <https://github.com/Gathin23/cleanyourtv/tree/2e51b2920d3c1162cdc1cbbcb760ff745a34e29a/examples>
  — notably `xiaomi-mi-box-s-2nd-gen` (MiTV-AFKR0), `xiaomi-mi-box-s`, `xiaomi-mitv-axfr0`,
  `google-chromecast-gtv-4k`, `google-tv-streamer-4k-kirkwood`, `sony-xr-65a80j`, `sony-bravia-4k-vh21`,
  `tcl-65c7k-google-tv`, `tcl-55c725`, `philips-65oled807`, `philips-google-tv-ta1`,
  `sharp-aquos-tve23a`, `nvidia-shield-tv-2019`, `amazon-fire-tv-stick-4k-max-2023`.
- Android TV Debloat Toolkit (TCL / Google lists, safe / caution / critical ratings):
  <https://github.com/seun-novodev/android-tv-debloat-toolkit>
- “Minimal Mi TV launcher” — an owner's Mi TV cleanup and what to keep:
  <https://bhupixb.github.io/blog/11-minimal-mitv-launcher/>
- Android AdServices / On-device personalization modules:
  <https://source.android.com/docs/core/ota/modular-system/adservices>,
  <https://source.android.com/docs/core/ota/modular-system/ondevicepersonalization>
- Animation scales (Developer options): <https://developer.android.com/studio/debug/dev-options>

The lists were cross-checked against a real Xiaomi Mi TV Stick 4K (MiTV-AFKR0, Android 14) with
read-only commands only. Nothing has been disabled on a real TV by FlingPort's authors while building this.
