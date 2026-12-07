# Commands for the TV: examples

**English** · [Русский](README.ru.md) · How to set it up: [docs/ai.md](../../docs/ai.md)

A test runs every example on this page against a simulated TV (`desktop/tests/test_examples.py`). The simulated
TV is on, its volume is 30%, and there is a second one called Bedroom. A real TV can answer a little
differently: some don't report their volume, for example.

## Without an AI: no account, no internet

Type it in the command line at the top of the panel, or press the microphone and say it.

| You say | Flingport answers |
|---|---|
| `quieter` | Volume 25%. |
| `volume 20` | Volume 20%. |
| `mute` | Sound off. |
| `pause` | Pause: sent. |
| `open youtube` | Opened: YouTube |
| `quieter and open youtube` | Volume 25%. Opened: YouTube |
| `turn off in 30 minutes` | The TV turns off in 30 min. |
| `type hello world` | The text was sent. It shows up if a text field is open on the TV. |
| `switch to Bedroom` | Chose the TV “Bedroom”. |
| `turn off the tv` | The TV is off. |
| `don't turn off the tv` | I didn't understand this command, so nothing was done. An AI understands complex commands, but it isn't set up. |
| `turn off the lights` | I didn't understand this command, so nothing was done. An AI understands complex commands, but it isn't set up. |

## With an AI

The model chooses actions from Flingport's fixed list. The middle column is one possible choice, written by hand for
the test: no real model was asked, and a model can choose differently.

| You say | What the AI may choose | Flingport answers |
|---|---|---|
| `make it like a cinema, I'll be asleep in an hour and a half` | `set_volume(level=20)` `sleep_timer(minutes=90)` | Volume 20%. The TV turns off in 90 min. |
| `the kids want cartoons, but not too loud` | `open_app(name="YouTube")` `set_volume(level=15)` | Opened: YouTube Volume 15%. |

If the AI wants to open a link that wasn't in your command, switch to another TV or run a scene, Flingport asks you first.

## From other programs (MCP)

First switch it on in Flingport: Settings → Commands and AI → Other programs. The buttons there copy the same
text with the right path already in it. In the files here, replace `YOUR-NAME` with the name of your Windows user folder.

| Program | File |
|---|---|
| Claude Desktop | [mcp/claude-desktop.json](mcp/claude-desktop.json) |
| Claude Code | [mcp/claude-code.txt](mcp/claude-code.txt) |
| LM Studio | [mcp/lm-studio.json](mcp/lm-studio.json) |

## A small script

[good_night.py](good_night.py) makes the TV quieter and sets the sleep timer, without any AI. It needs Python and
the MCP package:

```
pip install "mcp>=2.3,<3"
python good_night.py
```
