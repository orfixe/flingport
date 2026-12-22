# MMM-FlingPortClimate

[По-русски](README.ru.md)

A mini app for [FlingPort](https://github.com/orfixe/flingport) that shows the room temperature and humidity and changes the
thermostat's target.

**It has not been tried with a real thermostat.** It was tested with a simulated Home Assistant and made-up readings. If you
try it with yours, please open an issue and say whether it works and which model you have.

## What it does

- Shows the temperature, humidity, mode and target. In heat / cool mode it shows the low and high targets.
- − and + change the target. If you tap several times quickly, only the last value is sent.
- Works with several thermostats, °C and °F, in English and Russian, from the keyboard and with a screen reader.
- If the connection is lost, it keeps the last values and says what time they are from.

The mini app asks for two permissions: to see the temperature (`climate`) and to change the thermostat (`climate.set`). Without
the second one it is view only.

It is written as a MagicMirror² module, the format FlingPort mini apps use. In MagicMirror² itself it only shows a note that it
needs FlingPort. This project is not connected with the MagicMirror² project.

## Install

You need a FlingPort version with mini apps and climate settings.

1. Get `MMM-FlingPortClimate.zip`, or make it with `python scripts/pack.py`.
2. In FlingPort: Settings → Mini apps → add from file.
3. Press **Set up** on the mini app and connect Home Assistant or, on a Mac, Shortcuts.

## Home Assistant (Windows, Linux, Android, macOS)

1. Add your thermostat to Home Assistant, if it isn't there yet.
2. In Home Assistant, open your profile → Security → Long-lived access tokens, and create a token.
3. In FlingPort's Climate window, enter the address, for example `http://homeassistant.local:8123`, and paste the token.
   If the `.local` name isn't found, use the IP address.
4. Press **Test**, choose the thermostats and, if you like, a separate temperature or humidity sensor. Save.

A long-lived token can do whatever your Home Assistant user can do. Consider a separate Home Assistant user without
administrator rights. FlingPort sends the token only to the address you entered. Plain `http` is allowed only for home network
addresses, and people on that network could read the token; `https` avoids that.

Where FlingPort keeps the token:

- **Windows**: a file encrypted for your Windows account.
- **Android**: a file encrypted with a key in Android Keystore. On the rare phone whose Keystore can't make a key, only the
  app's private folder protects it.
- **macOS**: the Keychain.
- **Linux**: a file only your user can read. It is not encrypted.

The token is not part of FlingPort's key export. On a new device, paste it again or make another one.

### ecobee

Home Assistant has two ways to connect an ecobee. Neither was tried for this project.

- **HomeKit Device**: works over your home network without the ecobee cloud. A HomeKit accessory pairs with one controller,
  so a thermostat that is already in Apple Home has to be removed from it first. In Home Assistant: Settings → Devices &
  services → HomeKit Device, then enter the pairing code. The thermostat may show the code on its screen.
- **ecobee**: works through the ecobee cloud and leaves Apple Home as it is. Since Home Assistant 2026.3 it signs in with your
  ecobee account and needs no developer key.

## Shortcuts (macOS only)

This way needs no Home Assistant: your own shortcut asks Apple Home and gives the answer to FlingPort.

**Reading.** Make a shortcut that gets the current temperature from the Home app and ends with **Stop and Output**. The output
can be plain text:

    21.5 °C, 34 %

or JSON, if you also want the target:

    {"name": "Hallway", "current": "21.5 °C", "humidity": 34, "target": 22, "mode": "heat"}

Only `current` is required. `min`, `max`, `step` and `unit` (`"C"` or `"F"`) are optional.

**Changing.** This is optional. Make a second shortcut that takes text as its input and sets the thermostat to it. FlingPort
gives it just the number, such as `22.5`. The − and + buttons appear only if the first shortcut also returns `target`.

Run both once in the Shortcuts app, so that macOS can ask for its permissions. While the panel is open, the first shortcut runs
every minute.

Not confirmed: whether the Home action in Shortcuts accepts a number from the input as the target temperature. If it doesn't,
the temperature can be shown but not changed this way. The mode can't be changed through Shortcuts.

## Options

They are the module's `config`:

| Option | Default | |
|---|---|---|
| `units` | `"source"` | `"C"` or `"F"` shows the temperature in that unit whatever the thermostat uses |
| `showHumidity` | `true` | |
| `showMode` | `true` | |

## Development

There is no build step and there are no dependencies. You need Node 22 or newer, and Python for the zip.

    node mock/serve.mjs PATH_TO_MM_RUNTIME      the mini app in a browser with made-up thermostats
    node --test test/model.test.mjs             the logic
    npm test                                    the logic, and the mini app in headless Chrome or Edge
    python scripts/pack.py                      dist/MMM-FlingPortClimate.zip

`PATH_TO_MM_RUNTIME` is FlingPort's mini app runtime, with its `mock` folder. `npm test` takes it from the `MM_RUNTIME` variable
and skips the browser tests without it. The made-up states are listed in `mock/climate.js`: open `/index.html?climate=range`,
and add `&lang=ru`, `&dark=0` or `&perms=climate`.

## Licence

[Boost Software License 1.0](LICENSE).
