# Binding keys of another program to FlingPort

[Русский](bridge.ru.md)

FlingPort drives the TV. A keyboard's own software, a macro pad or a launcher drives FlingPort:
it catches its wheel and keys itself and tells FlingPort what to do. FlingPort on a PC does not
listen to a wheel or to extra keys.

There are two ways in, with the same actions.

## Over the local bridge

- Address: `http://127.0.0.1:47613`. If that port is taken, FlingPort uses the next free one up to
  `47622`; `GET /v1/ping` answers `"app": "fling"` on the right one.
- Only this computer can reach it. A `POST` needs the header `X-Fling: 1` and a JSON body.
- `GET /v1/status` — what FlingPort is doing. `"protocol": 2` and `"features": [...]` say what this
  version can do. No `features`: an older FlingPort, use `volume` and `key` only.
- `browser_api`, `queue` and `/v1/recent` are for FlingPort's own browser extension (see
  [Architecture](architecture.md#browser-bridge)).
- `GET /v1/actions` — the list to show to the user. It answers without a TV chosen as well.
- `POST /v1/action` — carry one out.

```
curl http://127.0.0.1:47613/v1/actions
curl -H "X-Fling: 1" -d '{"action":"volume_step","delta":1}' http://127.0.0.1:47613/v1/action
curl -H "X-Fling: 1" -d '{"action":"mute"}' http://127.0.0.1:47613/v1/action
curl -H "X-Fling: 1" -d '{"action":"scene","name":"Movie night"}' http://127.0.0.1:47613/v1/action
```

### The list

```json
{"ok": true, "protocol": 2, "actions": [
  {"id": "mute", "ru": "Без звука", "en": "Mute", "group": "volume", "body": {"action": "mute"}},
  {"id": "tv_off", "ru": "Выключить", "en": "Turn off", "group": "power", "notable": true,
   "body": {"action": "tv_off"}},
  {"id": "dim", "ru": "Затемнение", "en": "Dim", "group": "picture", "body": {"action": "dim"},
   "param": {"name": "level", "type": "int", "min": 0, "max": 100}},
  {"id": "launch", "ru": "Открыть приложение", "en": "Open an app", "group": "apps",
   "body": {"action": "launch"},
   "param": {"name": "pkg", "type": "choice", "values": [{"value": "…", "ru": "YouTube", "en": "YouTube"}]}}
]}
```

To send an action, take its `body`; if it has a `param`, add a field named `param.name` with the
value. Nothing else is needed. Keep the `id` and the value: ids do not change. `notable` marks
power actions. An action with no choices yet (no saved scenes) stays in the list with empty `values`.

| id | parameter |
|---|---|
| `play_pause` `stop` `next` `prev` `rewind` `ffwd` | — |
| `vol_up` `vol_down` `mute` | — |
| `up` `down` `left` `right` `ok` `back` `home` `settings` | — |
| `power` `tv_on` `tv_off` | — |
| `open_panel` `toggle_panel` `cast_tab` | — |
| `volume_step` | `delta`: whole number −10…10, not 0 |
| `volume` | `level`: 0…100 |
| `dim` | `level`: 0…100, 0 turns it off |
| `sleep_timer` | `minutes`: 0…600, 0 cancels |
| `launch` | `pkg`: one of the apps on the remote |
| `scene` | `name`: a saved scene |
| `scene_stop` | — |
| `group_up` `group_down` `group_mute` `group_unmute` `group_pause` `group_off` | — (the TVs ticked in “Several TVs…”) |
| `group_volume` | `level`: 0…100 |

`GET /v1/status` tells how it went. `"scene"`: `{"name", "state": "running" / "done" / "stopped", "step",
"steps", "text"}`; `text` says why it stopped. `"group"`: `{"command", "busy", "tvs": [{"name", "ip", "result"}]}`,
where `result` is `ok`, `busy`, `silent`, `off` (already), `cant`, `unpaired` or `failed`. Both are `null` until used.
Since 1.1.0 each of `tvs` also has `command`, `state`: `waiting`, `sent` (the TV was told), `confirmed` (it shows it),
`refused` or `unknown` (no answer: it may have got it), and `why` of a refusal: `queue` (too many commands wait),
`gone` (the TV left the list), `replaced` or empty. Beside `tvs`: `op` (the command's number), `cancelled` (TVs unticked
while commands waited for them) and `absent` (names of ticked TVs that are not on the list now).

Installing an APK, the ADB console, files and typing are not in this list.

### Volume by clicks

`{"action": "volume_step", "delta": N}` — N clicks of a wheel, not per cent. FlingPort chooses the
way: one volume key of the TV for a click when the remote works, otherwise 2 points of the Cast
volume. Fast clicks add up (at most 30 wait each way). The answer has `"volume"` (0…100, or `null`
when the TV does not report its level) and `"muted"`.

`{"action": "volume", "level": N}` is a slider's move from the `"volume"` that `/v1/status` gave last.
That number can be minutes old, so FlingPort asks the TV first: if somebody turned it down with its
own remote meanwhile, "a little quieter" does not make it louder — nothing is sent, and the next
status has the TV's real level. With `"volume": null` the level is set as it is.

### Which TV

An action goes to the TV chosen in FlingPort at that moment. A program that shows the TV's name may add
`"tv": "<the ip from the status>"` to any action: when another TV has been chosen since, nothing is done and the
answer is `other_tv`. `"for_tv"` in `features` says that this FlingPort knows it; an older one ignores the field.

### Answers

An action answers with the status and `"message"`: a short line in FlingPort's language for a hint
on screen. It means "asked", not "done": the TV may open an app or wake a moment later.

A request that is not carried out is `{"ok": false, "error": "…", "code": "…"}`:

| code | HTTP | meaning |
|---|---|---|
| `unknown_action` | 400 | no such action |
| `bad_param` | 400 | a value is missing, out of range, or names a scene / app that is gone |
| `no_device` | 409 | no TV is chosen in FlingPort |
| `other_tv` | 409 | the action was for another TV than the one chosen now (`tv`) |
| `no_group` | 409 | no TVs are ticked in “Several TVs…”, or none of them is on the list now |
| `group_busy` | 409 | every ticked TV still has as many commands waiting as it takes |
| `unavailable` | 409 | the TV does not take keys now |
| `too_fast` | 429 | more than 60 volume steps in a second |

## From a command

For programs that can only start a command (`Fling.exe` on Windows, `fling` on Linux):

```
fling do mute
fling do home
fling do scene "Movie night"
fling do dim 40
fling volume +1        clicks, with a sign
fling volume 30        a level, without one
```

A command always ends with code 0: what went wrong is written only to FlingPort's log. A program
that needs the answer uses the bridge.

`fling tv-on`, `tv-off`, `scene`, `dim`, `sleep-timer` and `toggle` work as before.
