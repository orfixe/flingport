# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Spoken commands: the microphone button of the command line → text → Commander, as if it was typed.

Speech becomes text on this PC (sherpa-onnx); no sound is sent or kept. The button starts it and nothing
else does: there is no wake word. The model for the app's language is downloaded once, after a question
that says its size, from a fixed revision, and each file has to have the SHA-256 written here.

The recogniser runs in a process of its own (`Fling.exe hear ru`, hear_main), started in the model's
folder. The library ends the process on a file it can't open, and it can't open its word list by a path
with Russian letters. It also gives the memory back."""
from __future__ import annotations

import array
import json
import os
import shutil
import sys
import threading
import time
from dataclasses import dataclass

import fling_platform as P

F = None                         # the fling_app module (bind)

RATE = 16000
LONGEST = 15.0                   # s of one command
QUIET_END = 1.1                  # s of silence after speech: the command is over
NO_SPEECH = 6.0                  # s without any speech: nobody is talking
HOLD = 0.45                      # s: a longer press is "hold while speaking"
HEAR_TIME = 30                   # s for the recogniser
HINT_WEIGHT = 2.5

HF = "https://huggingface.co/"


@dataclass(frozen=True)
class Model:
    key: str
    base: str                    # a fixed revision
    files: tuple                 # (name here, path there, size, SHA-256)

    @property
    def size(self) -> int:
        return sum(f[2] for f in self.files)


MODELS = {
    # Vosk 0.54, Apache-2.0
    "ru": Model("ru-zipformer-0.54", HF + "alphacep/vosk-model-ru/resolve/df6a54a4d8e5d43e82675e4f5dba2d507731a0d1/", (
        ("encoder.onnx", "am-onnx/encoder.int8.onnx", 70876638, "eb6c12fbad810d5bc3e427802e604604c69b5943a91feebc43424dd09d9ec407"),
        ("decoder.onnx", "am-onnx/decoder.onnx", 2093080, "dcbe1ffa0211e77ca6d3a80164df13fbda3ec00e47d12b9f449f89572df12136"),
        ("joiner.onnx", "am-onnx/joiner.int8.onnx", 259417, "93f2e1d12b78d53e7802f1606488c14bb3d764b15fadf5ef6c022f6ba1fa40f7"),
        ("tokens.txt", "lang/tokens.txt", 6388, "93bbbc0bae6b78c0bbb743d4aa9fded3bb5ff3aac5f0200e3a769a5a05e0fdf6"),
        ("words.vocab", "lang/unigram_500.vocab", 8891, "b159479dd209823a82698ea4092b2627272d96fbe616b91409ed02bc6cfb8df4"))),
    # Moonshine tiny, MIT (its English models)
    "en": Model("en-moonshine-tiny-2026-02", HF + "csukuangfj2/sherpa-onnx-moonshine-tiny-en-quantized-2026-02-27/resolve/"
                "d1e6c30921780b8508d04b492dfb3ce8a51605d4/", (
        ("encoder.ort", "encoder_model.ort", 13281600, "94e90a4654fc45cdfedb77c4c08e1739f48862998e58fada384b25118134f221"),
        ("decoder.ort", "decoder_model_merged.ort", 30412256, "cf524c4862d36e9e5ab032eddc73637efd822d70e868ac575cf1a46e1e4708a0"),
        ("tokens.txt", "tokens.txt", 549350, "2870d843e14c1e187bf1913a521562a63b53933814bd7f2145120468f494a049"))),
}

# what is said most: the Russian recogniser prefers these where the sound allows it
HINTS = ("тише", "громче", "пауза", "продолжи", "громкость", "вверх", "вниз", "влево", "вправо", "домой", "назад",
         "затемни экран", "убери затемнение", "включи звук", "выключи звук", "отмени таймер",
         "перемотай", "переключись", "следующее видео", "включи ютуб", "ютуб", "нетфликс", "кинопоиск")


def bind(mod) -> None:
    """Called once by fling_app."""
    global F
    F = mod
    mod.EN_PHRASES.extend(EN)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


# ---------------------------------------------------------------- the model on the disk

def folder(lang: str) -> str:
    return os.path.join(F.fling_tools.ROOT, "voice", MODELS[lang].key)


def ready(lang: str) -> bool:
    try:
        return all(os.path.getsize(os.path.join(folder(lang), n)) == size for n, _, size, _ in MODELS[lang].files)
    except OSError:
        return False


def download(lang: str, job, step=lambda done, total: None) -> None:
    """Every file checked, then all of them at once into their folder. Blocks; a cancelled one goes on later."""
    T, m = F.fling_tools, MODELS[lang]
    dst, new = folder(lang), folder(lang) + ".new"
    os.makedirs(new, exist_ok=True)
    before = 0
    for name, path, size, sha in m.files:
        here = os.path.join(new, name)
        if not (os.path.exists(here) and _sha(here) == sha):
            stop = threading.Event()

            def watch(base=before):
                while not stop.wait(0.3):
                    if job.phase == "download":
                        step(base + job.done, m.size)
            threading.Thread(target=watch, daemon=True).start()
            try:
                part, _ = T._download(T.Release(m.key, m.base + path, f"voice-{m.key}-{name}", size, sha), job)
            finally:
                stop.set()
            os.replace(part, here)
        before += size
        step(before, m.size)
    shutil.rmtree(dst, ignore_errors=True)
    os.replace(new, dst)


def _sha(path: str) -> str:
    import hashlib
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def remove() -> None:
    shutil.rmtree(os.path.join(F.fling_tools.ROOT, "voice"), ignore_errors=True)


# ---------------------------------------------------------------- sound → text

def hints(names) -> str:
    """The usual words and the names on this PC, for the Russian recogniser; it knows small Russian letters only."""
    out = list(HINTS)
    for n in [*names.apps, *names.scenes, *names.tvs]:
        n = " ".join(n.casefold().split())
        if n and len(n) < 40 and all("а" <= ch <= "я" or ch in "ё " for ch in n) and n not in out:
            out.append(n)
    return "/".join(out[:120])


def recogniser(lang: str):
    """In the model's folder: the library gets plain file names."""
    import sherpa_onnx as so
    if lang == "ru":
        return so.OfflineRecognizer.from_transducer(
            encoder="encoder.onnx", decoder="decoder.onnx", joiner="joiner.onnx", tokens="tokens.txt", num_threads=2,
            decoding_method="modified_beam_search", hotwords_score=HINT_WEIGHT, modeling_unit="bpe", bpe_vocab="words.vocab")
    return so.OfflineRecognizer.from_moonshine_v2(encoder="encoder.ort", decoder="decoder.ort", tokens="tokens.txt", num_threads=2)


def to_text(rec, lang: str, pcm: bytes, hint: str = "") -> str:
    a = array.array("h", pcm[:len(pcm) // 2 * 2])
    top = max((abs(x) for x in a), default=0)
    if top < 30:
        return ""
    k = min(0.7 / top, 1 / 1000)                             # a quiet microphone is made louder, at most 33 times
    s = rec.create_stream(hotwords=hint) if lang == "ru" and hint else rec.create_stream()
    s.accept_waveform(RATE, [x * k for x in a])
    rec.decode_stream(s)
    return " ".join(s.result.text.split())


def hear_main(lang: str) -> int:
    """`Fling.exe hear ru` in the model's folder. stdin: {"hints": …}\\n and the sound (16 kHz, 16 bit, mono) to
    its end; stdout: {"text": …}. It loads the model while the person is still speaking."""
    F.MCP._stdio()
    inp = sys.stdin.buffer
    hint = json.loads(inp.readline() or b"{}").get("hints", "")
    rec = recogniser(lang)
    text = to_text(rec, lang, inp.read(int(LONGEST + 5) * RATE * 2), hint)
    sys.stdout.write(json.dumps({"text": text}) + "\n")
    sys.stdout.flush()
    return 0


class Ear:
    """The recogniser's process for one command."""

    def __init__(self, lang: str, hint: str):
        import subprocess
        self.p = P.popen(P.self_command("hear", lang), cwd=folder(lang), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL)
        self.p.stdin.write(json.dumps({"hints": hint}).encode() + b"\n")
        self.p.stdin.flush()

    def text(self, pcm: bytes) -> str:
        """Blocks. An OSError, a ValueError or a TimeoutExpired when it didn't work."""
        try:
            out, _ = self.p.communicate(pcm, timeout=HEAR_TIME)
        finally:
            self.close()
        return json.loads(out.decode("utf-8").strip().splitlines()[-1])["text"] if out.strip() else _none(self.p.returncode)

    def close(self) -> None:
        if self.p.poll() is None:
            self.p.kill()


def _none(code):
    raise OSError(f"recogniser ended with {code}")


STALL, OPENING = 3.0, 10.0       # s without sound from a microphone that worked / that is being opened
HUSH = 6.0


class Ending:
    """When the person has stopped speaking, by loudness. feed() → "" (go on) · "end" · "none" (nobody spoke)."""

    def __init__(self):
        self.floor, self.t, self.spoke, self.quiet, self.top = 0.0, 0.0, 0.0, 0.0, 0
        self.all: list = []                      # (seconds, loudness) of every block

    def feed(self, pcm: bytes) -> str:
        a = array.array("h", pcm[:len(pcm) // 2 * 2])
        if not a:
            return ""
        dt = len(a) / RATE
        loud = (sum(x * x for x in a) / len(a)) ** 0.5
        self.top = max(self.top, max(a), -min(a))
        self.t += dt
        self.floor = loud if self.t == dt else min(loud, self.floor * (1 + 0.15 * dt) + 1 * dt)
        # everything again by the floor known now: who speaks at once is the floor until the first pause
        self.all.append((dt, loud))
        self.spoke = self.quiet = 0.0
        for d, x in self.all:
            if x > max(60.0, self.floor * 2.5):
                self.spoke += d
                self.quiet = 0.0
            else:
                self.quiet += d
        if self.spoke >= 0.2 and self.quiet >= QUIET_END or self.t >= LONGEST:
            return "end"
        return "none" if self.spoke < 0.2 and self.t >= NO_SPEECH else ""


# ---------------------------------------------------------------- the button

class Voice:
    """What the microphone button does; on the Qt thread. state: "" · ask · load · listen · hear."""

    def __init__(self, com):
        self.com, self.s = com, com.s
        self.state = ""
        self.job = self.rec = self.ear = None
        self.run = 0                             # what comes late from an earlier one is ignored
        self.held_from = 0.0
        self.hush = 0.0                          # until then a download doesn't speak over a command's answer

    @property
    def active(self) -> bool:
        return self.state in ("load", "listen", "hear")

    def _to(self, state, kind, text, fix=None) -> None:
        self.state = state
        self.com._say(kind, text, fix=fix)

    # --- pressed, released
    def press(self) -> None:
        self.held_from = 0.0
        if self.state == "listen":
            return self.finish()
        if self.state or self.com.busy or self.com.questions:
            return
        lang = "en" if F.LANG == "en" else "ru"
        self.com.heard = ""
        import importlib.util
        why = P.MicRecorder.available() or (None if importlib.util.find_spec("sherpa_onnx") else NO_ENGINE)
        if why:
            return self._to("", "error", F.tr(why))
        if not ready(lang):
            return self._offer(lang)
        self.held_from = time.monotonic()
        self._listen(lang)

    def release(self) -> None:
        """Held while speaking: letting go is the end. A short press: silence is."""
        if self.state == "listen" and self.held_from and time.monotonic() - self.held_from > HOLD:
            self.finish()

    def cancel(self) -> None:
        self.run += 1
        if self.job:
            self.job.cancel.set()
        self._quiet()
        if self.ear:
            self.ear.close()
            self.ear = None
        if self.active:
            self._to("", "ok", F.tr("Отменено."))

    def panel_hidden(self) -> None:
        """Nobody sees that the microphone is on: it goes off. A download goes on."""
        asked = len(self.com.questions)
        self.com.questions = [q for q in self.com.questions if q[0] is not self]
        if self.state == "ask":
            self.state = ""
        elif self.state in ("listen", "hear"):
            self.cancel()
            self.com.clear()
        if len(self.com.questions) != asked:
            self.com.changed.emit()              # else the panel opens with a question whose Yes does nothing

    def _quiet(self) -> None:
        rec, self.rec = self.rec, None
        if rec:
            threading.Thread(target=rec.stop, daemon=True).start()

    # --- the model
    def _offer(self, lang) -> None:
        self.state = "ask"
        mb = round(MODELS[lang].size / 1e6)

        def reply(yes):
            self.state = ""
            if yes:
                self._load(lang)
        self.com._ask(self, F.tr("Чтобы понимать голос, нужно один раз скачать распознавание речи: %s МБ с huggingface.co. Голос "
                                 "распознаётся на этом компьютере, запись никуда не отправляется. Скачать?") % mb, reply)

    def _load(self, lang) -> None:
        T, here = F.fling_tools, self.s.bridge.call.emit
        self.run += 1
        run, job = self.run, T.Job("voice", "install")
        self.job = job
        self._to("load", "work", F.tr(LOADING) % 0)

        def step(done, total):
            here(lambda: run == self.run and self.state == "load" and told(F.tr(LOADING) % (100 * done // total)))

        def told(text):
            if self.com.busy:
                self.hush = time.monotonic() + HUSH
            elif time.monotonic() >= self.hush:
                self._to("load", "work", text)

        def ended(why):
            if run != self.run:
                return
            self.job = None
            if self.com.busy:                    # a command typed meanwhile has the line
                self.state = ""
            elif why is None:
                self._to("", "ok", F.tr("Готово. Нажмите на микрофон и скажите команду."))
            else:
                self._to("", "error", F.tr("Не удалось скачать распознавание речи: %s. Нажмите на микрофон, чтобы продолжить.") % F.tr(why))

        def work():
            why = None
            try:
                download(lang, job, step)
            except T.Cancelled:
                return
            except T.ToolError as e:
                why = str(e)
            except Exception as e:               # the disk is full, the connection broke, half an answer
                print("voice: download:", type(e).__name__, getattr(e, "errno", ""), flush=True)
                why = "загрузка прервалась"
            here(lambda: ended(why))
        threading.Thread(target=work, name="voice-download", daemon=True).start()

    # --- listening
    def _listen(self, lang) -> None:
        here = self.s.bridge.call.emit
        self.run += 1
        run, rec, end = self.run, P.MicRecorder(), Ending()
        self.rec, self.pcm, self.end = rec, bytearray(), end
        self._to("listen", "work", F.tr("Включаю микрофон…"))
        hint = hints(F.CMD.names(self.com.runner.link)) if lang == "ru" and self.s.device else "/".join(HINTS)
        pcm = self.pcm

        def chunk(data):
            if run != self.run or self.state != "listen":
                return
            pcm.extend(data)
            over = end.feed(data)
            if over:
                here(lambda: run == self.run and self.finish())

        def work():
            try:
                ear = Ear(lang, hint)
                here(lambda: self._has_ear(run, ear))
                rec.start(chunk, RATE)
                here(lambda: run == self.run and self.state == "listen" and self._to("listen", "work", F.tr("Слушаю… Скажите команду.")))
            except Exception as e:
                print("voice:", type(e).__name__, e, flush=True)
                here(lambda: run == self.run and self._no_mic())
                return
            if run != self.run or self.rec is not rec:           # cancelled while the microphone was opening
                rec.stop()
        threading.Thread(target=work, name="voice", daemon=True).start()
        self._watch(run, end, -1.0, time.monotonic())

    def _watch(self, run, end, t, since) -> None:
        """A microphone that was unplugged sends nothing more: the limits in Ending never come."""
        if run != self.run or self.state != "listen":
            return
        now = time.monotonic()
        if end.t != t:
            t, since = end.t, now
        elif now - since > (STALL if t > 0 else OPENING):
            return self.finish() if end.spoke else self._no_mic()
        F.QTimer.singleShot(250, lambda: self._watch(run, end, t, since))

    def _has_ear(self, run, ear) -> None:
        if run == self.run and self.state == "listen":
            self.ear = ear
        else:
            ear.close()

    def _no_mic(self) -> None:
        self.cancel()
        self._to("", "error", F.tr("Микрофон не даёт звука. Проверьте, что он подключён и что программам разрешён доступ к нему."),
                 fix=("Настройки микрофона…", "ms-settings:privacy-microphone") if P.IS_WIN else None)

    def finish(self) -> None:
        """The person is done speaking (or never began)."""
        if self.state != "listen":
            return
        self._quiet()
        ear, self.ear = self.ear, None
        end, pcm, run = self.end, bytes(self.pcm), self.run
        here = self.s.bridge.call.emit
        if ear is None or not (end.spoke or end.top > 1000):     # loud all the time: the recogniser knows better
            if ear:
                ear.close()
            self.run += 1
            if end.t > 1 and end.top < 5:                    # not even noise: the microphone is off or not allowed
                return self._no_mic()
            return self._to("", "hint", F.tr(NOTHING))
        self._to("hear", "work", F.tr("Распознаю…"))

        def work():
            try:
                text = ear.text(pcm)
            except Exception as e:
                print("voice: recogniser:", type(e).__name__, flush=True)
                text = None
            here(lambda: run == self.run and self._heard(text))
        self.ear = ear
        threading.Thread(target=work, name="voice-text", daemon=True).start()

    def _heard(self, text) -> None:
        self.ear = None
        if text is None:
            return self._to("", "error", F.tr("Не получилось распознать речь. Попробуйте ещё раз или напишите команду."))
        if len(text.strip(" .,!?")) < 2:
            return self._to("", "hint", F.tr(NOTHING))
        self.state = ""
        self.com.submit(text, heard=True)


NO_ENGINE = "В этой установке Flingport нет распознавания речи. Команду можно написать."
LOADING = "Скачиваю распознавание речи… %s%%"
NOTHING = "Ничего не расслышал. Нажмите на микрофон и скажите команду, например «тише»."

EN = [
    (NO_ENGINE, "This installation of Flingport has no speech recognition. You can type the command."),
    (LOADING, "Downloading the speech recognition… %s%%"),
    (NOTHING, "I didn't hear a command. Press the microphone and say one, for example “quieter”."),
    ("Чтобы понимать голос, нужно один раз скачать распознавание речи: %s МБ с huggingface.co. Голос "
     "распознаётся на этом компьютере, запись никуда не отправляется. Скачать?",
     "To understand your voice, Flingport has to download speech recognition once: %s MB from huggingface.co. Your voice is "
     "recognised on this computer, the recording isn't sent anywhere. Download it?"),
    ("Готово. Нажмите на микрофон и скажите команду.", "Ready. Press the microphone and say a command."),
    ("Не удалось скачать распознавание речи: %s. Нажмите на микрофон, чтобы продолжить.",
     "The speech recognition couldn't be downloaded: %s. Press the microphone to go on."),
    ("Включаю микрофон…", "Turning the microphone on…"), ("Слушаю… Скажите команду.", "Listening… Say a command."), ("Распознаю…", "Recognising…"),
    ("Микрофон не даёт звука. Проверьте, что он подключён и что программам разрешён доступ к нему.",
     "The microphone gives no sound. Check that it is connected and that programs are allowed to use it."),
    ("Настройки микрофона…", "Microphone settings…"),
    ("Не получилось распознать речь. Попробуйте ещё раз или напишите команду.",
     "The speech couldn't be recognised. Try again or type the command."),
    ("Сказать команду: нажмите и говорите", "Say a command: press and speak"),
    ("Голосовые команды", "Voice commands"), ("загрузка прервалась", "the download was interrupted"),
    ("Микрофон в строке команд превращает речь в текст на этом компьютере. Запись не сохраняется и никуда не отправляется. Если "
     "ИИ включён, он получает текст команды, которую Flingport не понял сам.",
     "The microphone in the command line turns speech into text on this computer. The recording isn't kept or sent anywhere. If "
     "the AI is on, it gets the text of a command Flingport didn't understand by itself."),
    ("Удалить распознавание речи (%s МБ)", "Delete the speech recognition (%s MB)"),
    ("Распознавание речи скачается, когда вы впервые нажмёте на микрофон.",
     "The speech recognition is downloaded when you first press the microphone."),
]
