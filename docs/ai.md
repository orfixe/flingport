# Commands by voice, text and AI

**English** · [Русский](ai.ru.md) · [Examples](../examples/ai/README.md)

Only in the app for computers (Windows; Linux has the same code, but it wasn't tried there).

## What it is

There is a line at the top of the panel. Type “quieter”, “open youtube” or “turn off in 30 minutes” in it and press Enter.
Flingport does it and says in one line what it did. If it can be undone, there is a Revert button.

There are three levels. Each works without the next ones:

1. **Simple commands.** They work at once: no account, no key, no internet.
2. **Voice.** Press the microphone to the right of the line.
3. **An AI.** For things like “make it like a cinema”. It has to be turned on: a free one on this PC, or a paid one over the internet.

## Voice

1. Press the microphone. The first time, Flingport asks whether it may download speech recognition: 44 MB for English
   (73 MB for Russian).
2. When it is there, press again and speak. Stop speaking and Flingport carries the command out. You can also hold the
   button while you speak.

Speech is recognised on your computer. The recording isn't kept or sent anywhere. The microphone never turns on by
itself, and it is off while the panel is closed.

## The AI

Settings → Commands and AI. Choose where it runs:

**On this PC**: free, with no key and no other program. Press “Download and turn on”: it downloads 1.3 GB, the engine
[llama.cpp](https://github.com/ggml-org/llama.cpp) and the model [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B). No
graphics card is needed, but while the model runs it takes about 2 GB of memory; it stops after 5 minutes without a command.
The model is small: in our test on a simulated TV 50 of 56 Russian phrases were carried out right, and two did the wrong thing.
Flingport itself checks the direction of a seek, the minutes and a “don't” against the words of the command. It can't open links, type, run scenes or switch TVs.

**Claude** (from Anthropic)

1. Press “Get a key”. The Claude Console site opens. It is a separate account: a Claude subscription doesn't count here.
2. Put money on that account (at least $5): <https://platform.claude.com/spending/billing>.
3. Create a key. Where it says Scope, choose one workspace, not Organization. The key is a password that spends your
   money: show it to nobody.
4. Copy the key, paste it into Flingport and press “Test and turn on”. If all is well, the AI is on.

**OpenRouter** is a go-between with models of many companies. The steps are the same with its own account and key:
<https://openrouter.ai/keys>.

**LM Studio** runs the model on your computer, for free. It needs a powerful computer. Download a model marked tool use
in LM Studio, turn on “Start server” in its Developer tab, then press “Test and turn on” in Flingport.

### What it costs

About $0.023 a command with Claude Opus 5.5, around 40 commands for a dollar. This is an estimate from the prices on
7 December 2026 ($4 per million tokens in, $20 out), not a measurement. Smaller models cost less. Exact prices:
<https://platform.claude.com/docs/en/about-claude/pricing>. Simple commands aren't sent to the AI and cost nothing.
Each command shows what it used, and the settings show the month.

## Other programs

Claude Desktop, Claude Code or LM Studio can control the TV too. Switch it on in Settings → Commands and AI → Other
programs, press the button with the program's name and paste what was copied where Flingport tells you. Flingport writes
nothing into other programs' settings.

## What is sent where

| | What | Where |
|---|---|---|
| Simple commands | nothing | — |
| Voice | the recording isn't sent; a model is downloaded once | huggingface.co |
| The AI | the text of a command Flingport didn't understand itself, the list of its actions and their answers: what is playing, for example, or the names of TVs, apps and scenes; also details of the connecting software, such as the Windows and Python versions | Anthropic; or OpenRouter and the company of the chosen model; with LM Studio and “On this PC” nowhere (the model is downloaded once from github.com and huggingface.co) |
| Other programs | what they asked for: what is playing, for example, or the names of TVs, apps and scenes | the program, which may pass it to its AI |

The addresses in your network, the keys to your TVs, the log and your files aren't sent. The AI key is kept on this
computer and is sent only to the service it belongs to.

## What it can't do

- Control the lights, the kettle or other things at home.
- Install programs, open this computer's files or change Flingport's settings.
- Open a link that wasn't in your command, another TV or a scene because the AI wants to, without your Yes.
- Dim the picture if the TV has no Fling Agent.
- Hear you before you press the microphone.

## If it doesn't work

| What you see | What to do |
|---|---|
| “I didn't understand this command” | Say it more simply: “quieter”, “volume 20”. The Examples button shows how. |
| It heard something else | Click the line: what it heard is there. Correct it and press Enter. |
| “The microphone gives no sound” | The button “Microphone settings…”: allow desktop apps to use it. |
| The key doesn't work | Copy the whole key again or create a new one. |
| There is no money on the account | Add some. What you pay for a Claude subscription doesn't count here. |
| LM Studio doesn't answer | Open LM Studio and turn on “Start server” in its Developer tab. |
| Another program doesn't see Flingport | Check the switch in Flingport's settings and restart that program completely. |

To turn it all off, use the two delete buttons in Settings → Commands and AI: one for the AI and its keys, one for the
speech recognition.
