# Commands by voice, text and AI

**English** · [Русский](ai.ru.md) · [Examples](../examples/ai/README.md)

Only in the app for computers (Windows; Linux has the same code, but it wasn't tried there).

## What it is

There is a line at the top of the panel. Type “quieter”, “open youtube” or “turn off in 30 minutes” in it and press Enter.
Flingport does it and says in one line what it did. If it can be undone, there is a Revert button.

There are three levels. Each works without the next ones:

1. **Simple commands.** They work at once: no account, no key, no internet.
2. **Voice.** Press the microphone to the right of the line.
3. **The AI.** For phrases like “make it like in a cinema”. You connect it: Claude, OpenRouter or your own server.

## Voice

1. Press the microphone. The first time, Flingport asks whether it may download speech recognition: 44 MB for English
   (73 MB for Russian).
2. When it is there, press again and speak. Stop speaking and Flingport carries the command out. You can also hold the
   button while you speak.

Speech is recognised on your computer. The recording isn't kept or sent anywhere. The microphone never turns on by
itself, and it is off while the panel is closed.

## The AI

Flingport has no AI of its own inside. It connects to the one you choose. Without it, everything else works as usual.

| | What you need | What it costs | Who sees the commands |
|---|---|---|---|
| [Claude](#claude) | a key and money on a Claude Console account | each command | Anthropic |
| [OpenRouter](#openrouter) | a key and money on an OpenRouter account | each command, depending on the model | OpenRouter and the model's company |
| [Your own server](#your-own-server) | LM Studio, Ollama, llama.cpp or vLLM on your computer or in your network | nothing | only your server |

It is set up in one place: **the gear in the panel → Commands and AI → Where the AI runs**.

### Claude

1. Choose **Claude** and press “Get a key”. The Claude Console site opens. It is a separate account: a Claude subscription
   doesn't count here.
2. Put money on that account (at least $5): <https://platform.claude.com/spending/billing>.
3. Create a key. Where it says Scope, choose one workspace, not Organization. The key is a password that spends your
   money: show it to nobody.
4. Copy the key, paste it into Flingport and press “Test and turn on”.
5. It says “It works. The AI is on”. Below you can choose another model: next to each is about what a command costs.

### OpenRouter

A go-between with models of many companies. The steps are the same with its own account and key: <https://openrouter.ai/keys>.
Flingport lists only models that can call tools.

### Your own server

For those who already have a program with a local AI. Flingport downloads and starts nothing, it only asks that program at its
address.

**What the server needs:**
- the address `/v1/messages` (the Anthropic Messages format). LM Studio 0.4.1 and newer, Ollama, llama.cpp and vLLM have it.
  Servers that only have the OpenAI format (`/v1/chat/completions`) don't work;
- a model that can call tools (**tool use**, **function calling**);
- a context of at least **16384** tokens: the list of Flingport's actions is part of the request.

**How to connect it:**
1. Start the server as described below.
2. In Flingport open Commands and AI and choose **My server**.
3. Press LM Studio, Ollama or llama.cpp to fill in the usual address. Or type your own, for example `http://192.0.2.50:11434`.
   Flingport removes a `/v1` at the end.
4. Paste a key only if you turned one on in the server.
5. Press “Test and turn on”. The first test can take up to two minutes while the server loads the model.
6. If there are several models, choose one in the list: Flingport tests that one too.

#### LM Studio

1. Download a model marked tool use in LM Studio. When you load it, set Context Length to 16384 or more.
2. Turn on “Start server” on the Developer tab.
3. The address: `http://127.0.0.1:1234`.

A key is needed if Require Authentication is on in Server Settings.

#### Ollama

1. Download a model marked tools on <https://ollama.com/search?c=tools>: `ollama pull model-name`.
2. Make the context larger: the Ollama app has a slider in its settings. With less than 24 GB of video memory the default is 4096,
   which is too little. Without the app:
   ```sh
   OLLAMA_CONTEXT_LENGTH=16384 ollama serve
   ```
3. The address: `http://127.0.0.1:11434`. No key is needed.

#### llama.cpp

```sh
llama-server -m model.gguf -c 16384 --port 9931
```

The address: `http://127.0.0.1:9931`. Older versions used port 8080 by default, so it is given here. To make the server ask for a
key, add `--api-key your-key`.

#### vLLM

```sh
vllm serve model-name --enable-auto-tool-choice --tool-call-parser parser
```

Which parser your model needs is in [vLLM's documentation](https://docs.vllm.ai/en/stable/features/tool_calling/). The address:
`http://127.0.0.1:8000`.

#### A server on another computer

1. Open the server to your network. LM Studio: `lms server start --bind 0.0.0.0` or the Serve on Local Network switch. Ollama: the
   variable `OLLAMA_HOST=0.0.0.0`. llama.cpp: `--host 0.0.0.0`.
2. Turn on a key there if the server can do that: otherwise anyone in your network can use it.
3. Allow the port in that computer's firewall.
4. In Flingport enter that computer's address: `http://192.0.2.50:1234`.

Over `http://` Flingport only talks to this computer, the home network and Tailscale. An address on the internet needs `https://`:
otherwise the commands and the key could be read on the way. Don't open a server without a key to the internet.

#### Which model

The larger the model, the fewer mistakes it makes. As a check we connected llama.cpp with a very small Qwen3.5-2B (Q4, 1.3 GB) to a
simulated TV: 14 of 18 Russian phrases were carried out right, each in 3–14 seconds on the processor. The mistakes were real ones:
it rewound in the wrong direction, for example. Take a larger model if your computer can run it. We haven't tried Flingport with LM
Studio, Ollama or vLLM; their steps come from their documentation.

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
| The AI | the text of a command Flingport didn't understand itself, the list of its actions and their answers: what is playing, for example, or the names of TVs, apps and scenes; also details of the connecting software, such as the Windows and Python versions | Anthropic; or OpenRouter and the company of the chosen model; with your own server only to it |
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
| “The server doesn't answer” | Open the server's address with `/v1/models` at the end in a browser on this computer. If it doesn't open, the server is off, the port is another one, or a firewall is in the way. |
| “Doesn't know /v1/messages requests” | Update the server's program. If it only has the OpenAI format, it doesn't work with Flingport. |
| “The server has no model” | Download or load a model in the server's program. |
| “Can't control programs (tool use)” | Take a model marked tools. With vLLM check `--enable-auto-tool-choice` and the parser. |
| “The model didn't accept the request”, “The model's answer was cut off” | Make the server's context 16384 or larger. |
| “The model didn't answer in time” | Try again: the first time the model is being loaded. If it happens again, take a smaller model. |
| Another program doesn't see Flingport | Check the switch in Flingport's settings and restart that program completely. |

To turn it all off, use the two delete buttons in Settings → Commands and AI: one for the AI and its keys, one for the
speech recognition.
