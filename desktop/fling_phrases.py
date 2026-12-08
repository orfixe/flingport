# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Commands in Russian and English by rules: no account, no network, no model.

    parse("тише и включи ютуб", Names(apps=["YouTube"]))
        → [("change_volume", {"by": -5}), ("open_app", {"name": "YouTube"})]

A rule has to fit every word of the command. One word that isn't known ("выключи свет"), a "не", a
name that could be two things: None, and nothing is done. Several commands in one text are carried out
only if each of them is understood. The actions are those of fling_actions, which checks them again."""
from __future__ import annotations

import re
from dataclasses import dataclass

from fling_actions import APP_NAMES, plain

Step = tuple[str, dict]

MAX_WORDS = 40                   # longer than any command here (text to type is not counted)
MAX_STEPS = 6


@dataclass
class Names:
    """What a name in a command can mean on this PC."""
    apps: list | tuple = ()
    scenes: list | tuple = ()
    tvs: list | tuple = ()


# ---------------------------------------------------------------- numbers in words

_ONES = {w: n for n, ws in {
    0: "ноль нуль zero", 1: "один одну одна раз one", 2: "два две two", 3: "три three", 4: "четыре four", 5: "пять five",
    6: "шесть six", 7: "семь seven", 8: "восемь eight", 9: "девять nine"}.items() for w in ws.split()}
_TEENS = {w: n for n, ws in {
    10: "десять ten", 11: "одиннадцать eleven", 12: "двенадцать twelve", 13: "тринадцать thirteen",
    14: "четырнадцать fourteen", 15: "пятнадцать fifteen", 16: "шестнадцать sixteen", 17: "семнадцать seventeen",
    18: "восемнадцать eighteen", 19: "девятнадцать nineteen"}.items() for w in ws.split()}
_TENS = {w: n for n, ws in {
    20: "двадцать twenty", 30: "тридцать thirty", 40: "сорок forty", 50: "пятьдесят fifty", 60: "шестьдесят sixty",
    70: "семьдесят seventy", 80: "восемьдесят eighty", 90: "девяносто ninety"}.items() for w in ws.split()}
_HUNDREDS = {"сто": 100, "двести": 200, "триста": 300, "hundred": 100}


def numbers(words: list[str]) -> list[str]:
    """"двадцать пять" → "25". Words that don't make one number stay two ("пять десять" → "5 10")."""
    out, i = [], 0
    while i < len(words):
        n, j = None, i
        if words[j] in _HUNDREDS:
            n, j = _HUNDREDS[words[j]], j + 1
        elif words[j] in ("one", "a") and words[j + 1:j + 2] == ["hundred"]:
            n, j = 100, j + 2
        if j < len(words) and words[j] in _TEENS:
            n, j = (n or 0) + _TEENS[words[j]], j + 1
        else:
            if j < len(words) and words[j] in _TENS:
                n, j = (n or 0) + _TENS[words[j]], j + 1
            if j < len(words) and words[j] in _ONES and not (n is not None and _ONES[words[j]] == 0) \
                    and not (words[j] == "раз" and n is not None):
                n, j = (n or 0) + _ONES[words[j]], j + 1
        if n is None or words[i] == "раз":               # "раз" counts presses: "вниз 3 раза", "ещё раз"
            out.append(words[i])
            i += 1
        else:
            out.append(str(n))
            i = j
    return out


# ---------------------------------------------------------------- the text, tidied up

# said to be polite or by habit; they change nothing
_POLITE = re.compile(
    r"(?<!\w)(?:пожалуйста|плиз|будь добра?|будьте добры|давай(?:те)?|ну ка|ну|слушай|эй|окей|"
    r"ты можешь|можешь|можно|не мог(?:ла)? бы ты|"
    r"please|could you|can you|would you|hey|just|flingport|флингпорт)(?!\w)")
_NO = re.compile(r"(?<!\w)(?:не|ни|нет|нельзя|никогда|don t|dont|do not|not|never|no|doesn t|won t|"
                 r"если|когда|if|when|unless|until|пока)(?!\w)")
_URL = re.compile(r"https?://\S+", re.I)


def tidy(text: str) -> str:
    s = text.casefold().replace("ё", "е").replace("%", " процентов ")
    s = re.sub(r"(?<![\w])\+\s?(?=\d)", " plus ", s)
    s = re.sub(r"(?<![\w])[-−–](?=\d)", " minus ", s)         # "громкость - 20" has a dash, not a minus
    s = re.sub(r"(\d)[.,:](?=\d)", r"\1_", s)             # 1.5 and 22:30 are no whole numbers: no rule takes them
    s = re.sub(r"\d{5,}", "_", s)
    s = re.sub(r"(\d)(?=[^\W\d_])", r"\1 ", s)            # 30мин
    s = re.sub(r"[^\w,;]+", " ", s)
    s = re.sub(r"\s*[,;]+\s*", " , ", s)
    s = re.sub(r"\s+", " ", _POLITE.sub(" ", s))
    return " ".join(numbers(re.sub(r"^(?: ,)+|(?:, ?)+$", "", s.strip(" ,")).split()))


# ---------------------------------------------------------------- the rules

TV = r"(?:телевизор|телик|телек|тв|tv|television|the tv|the television)"
AT = r"(?: на (?:телевизоре|телике|тв)| on (?:the )?(?:tv|television))?"
VOL = r"(?:громкость|звук|the volume|volume|the sound|sound)"
PCT = r"(?: (?:процент(?:а|ов)?|percent))?"
MIN = r"(?:минут(?:у|ы|а)?|мин|minutes?|mins?)"
SEC = r"(?:секунд(?:у|ы|а)?|сек|seconds?|secs?)"
HOUR = r"(?:час(?:а|ов)?|hours?)"
TIME = (rf"(?:полчаса|пол часа|half an hour|half hour|полтора часа|an hour and a half|(?:1 |an )?{HOUR}(?: (?:и |and )?\d+ {MIN})?|"
        rf"\d+ {HOUR}(?: (?:и |and )?\d+ {MIN})?|\d+ с половиной часа|\d+ and a half hours|(?:\d+ |a )?{MIN}|"
        rf"\d+ {MIN} (?:и |and )?\d+ {SEC}|(?:\d+ |a )?{SEC})")
ON = r"(?:включи(?:те|ть)?|вруби|turn on|switch on)"
OFF = r"(?:выключи(?:те|ть)?|отключи(?:те|ть)?|выруби|turn off|switch off)"
OPEN = r"(?:включи(?:те|ть)?|открой(?:те)?|открыть|запусти(?:те|ть)?|вруби|поставь|open|launch|start|play|turn on|put on)"
SET = r"(?:сделай(?:те)?|сделать|поставь(?:те)?|установи(?:те)?|set|turn|make)"


def seconds(t: str) -> int | None:
    """How long `TIME` is; None: not a time."""
    if t in ("полчаса", "пол часа", "half an hour", "half hour"):
        return 1800
    if t in ("полтора часа", "an hour and a half"):
        return 5400
    m = re.fullmatch(r"(\d+) (?:с половиной часа|and a half hours)", t)
    if m:
        return int(m[1]) * 3600 + 1800
    m = re.fullmatch(rf"(?:(?:(\d+) |an )?({HOUR}))?(?: ?(?:и |and )?(?:(\d+) |a )?({MIN}))?(?: ?(?:и |and )?(?:(\d+) |a )?({SEC}))?", t)
    if not m or not t:
        return None
    return sum(int(m[i] or 1) * k for i, k in ((1, 3600), (3, 60), (5, 1)) if m[i + 1])


def _vol(level):
    n = int(level)
    return ("set_volume", {"level": n}) if n <= 100 else None


def _by(sign):
    def f(m, names):
        g = m.groupdict()
        n = int(g["n"]) if g.get("n") else 15 if g.get("much") else 5
        return ("change_volume", {"by": sign * n}) if 0 < n <= 100 else None
    return f


def _sleep(m, names):
    s = seconds(m["t"])
    return ("sleep_timer", {"minutes": s // 60}) if s and s % 60 == 0 and 60 <= s <= 86400 else None


def _seek(sign):
    def f(m, names):
        s = seconds(m["t"]) if m["t"] else 30
        return ("seek", {"seconds": sign * s}) if s and s <= 3600 else None
    return f


def _key(key):
    def f(m, names):
        n = int(m.groupdict().get("n") or 1)
        return ("press_key", {"key": key, "times": n}) if 1 <= n <= 20 else None
    return f


def _does(name, **args):
    return lambda m, names: (name, dict(args))


def _ends(w: str) -> str:
    """A Russian word without its ending: "спальню" and "спальня" are one name."""
    return re.sub(r"(?<=[а-я]{3})(?:ую|юю|ая|яя|ой|ей|ом|ем|[аеиоуыьюя])$", "", w)


def _find(said: str, names) -> str | None:
    """The one name that was said, as it is written; None: none or several."""
    said = re.sub(r"^(?:the|my) ", "", said)
    key = plain(APP_NAMES.get(plain(said), said))
    if not key:
        return None
    hit = [n for n in names if plain(" ".join(numbers(n.casefold().replace("ё", "е").split()))) == key or plain(n) == key]
    if not hit and re.search(r"[а-я]", said):
        stem = [_ends(w) for w in said.split()]
        hit = [n for n in names if [_ends(w) for w in re.sub(r"\W+", " ", n.casefold().replace("ё", "е")).split()] == stem]
    return hit[0] if len(hit) == 1 else None


def _app(said: str, names) -> str | None:
    """An app by its name on this TV, or a usual one by how people say it; its own ending may differ ("ютубе")."""
    got = _find(said, names.apps)
    if got or sum(plain(n) == plain(said) for n in names.apps) > 1:
        return got
    stem = plain(_ends(said))
    usual = APP_NAMES.get(plain(said)) or APP_NAMES.get(stem)
    return (_find(usual, names.apps) or usual) if usual else None


def _open(m, names):
    """"включи X": an app or a scene of that name, not both."""
    app, scene = _app(m["x"], names), _find(m["x"], names.scenes)
    if bool(app) == bool(scene):
        return None
    return ("open_app", {"name": app}) if app else ("run_scene", {"name": scene})


def _scene(m, names):
    x = _find(m["x"], names.scenes)
    return ("run_scene", {"name": x}) if x else None


def _switch(m, names):
    """"переключись на X": a TV or an app of that name, not both."""
    tv, app = _find(m["x"], names.tvs), _app(m["x"], names)
    if bool(tv) == bool(app):
        return None
    return ("select_tv", {"name": tv}) if tv else ("open_app", {"name": app})


def _tv(m, names):
    x = _find(m["x"], names.tvs)
    return ("select_tv", {"name": x}) if x else None


def _dim(m, names):
    n = int(m["n"] or 40)
    return ("dim", {"percent": n}) if n <= 80 else None


TIMES = r"(?: (?:на )?(?P<n>\d+)(?: (?:раза?|times|шага?|шагов|steps?))?)?"
PRESS = r"(?:(?:нажми(?:те)?|жми|press|go|hit)(?: на)?(?: кнопку)? )?"
MUCH = r"(?:(?P<much>намного|сильно|гораздо|much|a lot) |(?:(?:еще|чуть|чуть чуть|немного|немножко|a bit|a little|a little bit) )*)?"
LESS = r"(?: (?:еще|чуть|чуть чуть|немного|немножко|a bit|a little|a little bit))?"

RULES: list[tuple[re.Pattern, object]] = [(re.compile(p), f) for p, f in (
    # volume
    (rf"(?:{SET} )?{VOL}(?: на| to| at)? (?P<n>\d+){PCT}", lambda m, n: _vol(m["n"])),
    (rf"(?:{SET} )?{VOL} (?:на |to )?(?:максимум|полную|всю|maximum|max|full)", lambda m, n: _vol(100)),
    (rf"(?:{SET} )?{VOL} (?:на |to )?(?:минимум|minimum|min)", lambda m, n: _vol(5)),
    (rf"(?:{SET} )?(?:{VOL} )?{MUCH}(?:погромче|громче|louder)(?: (?:на|by) (?P<n>\d+){PCT})?{LESS}", _by(1)),
    (rf"(?:{SET} )?(?:{VOL} )?{MUCH}(?:потише|тише|quieter)(?: (?:на|by) (?P<n>\d+){PCT})?{LESS}", _by(-1)),
    (rf"(?:прибавь|добавь|увеличь|подними|increase|raise|turn up)(?: {VOL}| громкости| звука)(?: (?:на|by) (?P<n>\d+){PCT})?{LESS}", _by(1)),
    (rf"(?:убавь|уменьши|понизь|decrease|lower|reduce|turn down)(?: {VOL}| громкости| звука)(?: (?:на|by) (?P<n>\d+){PCT})?{LESS}", _by(-1)),
    (rf"(?:turn )?(?:(?:it|{VOL}) )?up by (?P<n>\d+){PCT}|turn (?:it|{VOL}) up|volume up|{VOL} plus (?P<k>\d+)",
     lambda m, n: _by(1)(_G(n=m["n"] or m["k"]), n)),
    (rf"(?:turn )?(?:(?:it|{VOL}) )?down by (?P<n>\d+){PCT}|turn (?:it|{VOL}) down|volume down|{VOL} minus (?P<k>\d+)",
     lambda m, n: _by(-1)(_G(n=m["n"] or m["k"]), n)),
    (rf"{OFF} (?:{VOL})|без звука|заглуши(?: {VOL}| {TV})?|mute(?: {VOL}| {TV})?|mute it", _does("mute", on=True)),
    (rf"{ON} {VOL}(?: обратно| снова)?|верни {VOL}|со звуком|unmute(?: {VOL}| {TV})?|unmute it", _does("mute", on=False)),
    # playback
    (rf"(?:поставь (?:на )?|нажми )?пауз[ау]|включи паузу|поставь (?:фильм|видео|музыку|кино) на паузу|приостанови|"
     rf"pause(?: it| the (?:movie|film|video|music))?", _does("playback", do="pause")),
    (r"продолжи(?:ть|м|те)?(?: (?:фильм|видео|просмотр|воспроизведение))?|играй|сними с паузы|убери паузу|воспроизведи|"
     r"play|resume(?: it| the (?:movie|film|video|music))?|continue|unpause", _does("playback", do="play")),
    (r"стоп|останови(?: (?:фильм|видео|музыку|воспроизведение))?|stop(?: it| the (?:movie|film|video|music)| playing)?",
     _does("playback", do="stop")),
    (rf"(?:{OPEN} )?следующ(?:ее|ая|ий|ую)(?: (?:видео|песн[яю]|серию|серия|трек|фото|ролик))?|дальше|"
     rf"(?:play )?(?:the )?next(?: (?:1|video|song|episode|track|photo))?", _does("playback", do="next")),
    (rf"(?:{OPEN} )?предыдущ(?:ее|ая|ий|ую)(?: (?:видео|песн[яю]|серию|серия|трек|фото|ролик))?|"
     rf"(?:play )?(?:the )?previous(?: (?:1|video|song|episode|track|photo))?", _does("playback", do="previous")),
    (rf"(?:перемотай(?:те)? |промотай )?вперед на (?P<t>{TIME})", _seek(1)),
    (rf"(?:перемотай(?:те)? |промотай )на (?P<t>{TIME}) вперед", _seek(1)),
    (rf"(?:(?:skip|go|fast forward|jump)(?: forward| ahead)?|forward)(?: by)? (?P<t>{TIME})", _seek(1)),
    (r"(?:перемотай|промотай) вперед(?P<t>)|fast forward", lambda m, n: ("seek", {"seconds": 30})),
    (rf"(?:(?:перемотай(?:те)?|промотай|отмотай) )?назад на (?P<t>{TIME})|отмотай на (?P<u>{TIME})",
     lambda m, n: _seek(-1)({"t": m["t"] or m["u"]}, n)),
    (rf"(?:перемотай(?:те)?|промотай|отмотай) на (?P<t>{TIME}) назад", _seek(-1)),
    (rf"(?:rewind|(?:go|skip|jump) back)(?: by)? (?P<t>{TIME})", _seek(-1)),
    (r"(?:перемотай|промотай|отмотай) назад|rewind", lambda m, n: ("seek", {"seconds": -30})),
    # off later, off and on now
    (rf"(?:{OFF}|выключись|усни|turn off|switch off|sleep)(?: {TV})? (?:через|in|after) (?P<t>{TIME})", _sleep),
    (rf"(?:через|in) (?P<t>{TIME}) (?:{OFF}|выключись)(?: {TV})?", _sleep),
    (rf"turn {TV} off in (?P<t>{TIME})", _sleep),
    (rf"(?:(?:{SET}|{ON}) )?(?:a )?(?:таймер(?: сна| выключения)?|sleep timer)(?: на| for| to)? (?P<t>{TIME})", _sleep),
    (rf"(?:отмени(?:те|ть)?|убери|сбрось|{OFF}|cancel|stop) (?:the )?(?:таймер(?: сна| выключения)?|sleep timer)",
     _does("sleep_timer", minutes=0)),
    (rf"{OFF}(?: {TV})?|{TV} {OFF}|выключись|turn {TV} off|{TV} off", _does("tv_power", on=False)),
    (rf"{ON} {TV}|{TV} {ON}|включись|turn {TV} on|wake up {TV}|{TV} on", _does("tv_power", on=True)),
    # a darker picture
    (r"приглуши(?:те|ть)? (?:звук|громкость)(?: на (?P<n>\d+)" + PCT + ")?", _by(-1)),
    (rf"(?:затемни(?:те|ть)?|приглуши(?:те|ть)?(?= экран| картинку)|dim)(?: экран| картинку| {TV}| the (?:screen|picture))?(?: (?:на|to|by) (?P<n>\d+){PCT})?", _dim),
    (rf"(?:(?:{SET}|{ON}) )?(?:затемнение|dimming)(?: на| to)? (?P<n>\d+){PCT}", _dim),
    (rf"(?:убери|{OFF}) затемнение|{OFF} dimming|stop dimming", _does("dim", percent=0)),
    # the remote's keys
    (PRESS + r"(?:домой|на главную|главный экран|главная|home|(?:the )?home screen)", _key("home")),
    (PRESS + r"(?:назад|вернись|back)(?: (?P<n>\d+) (?:раза?|times))?", _key("back")),
    (PRESS + r"(?:ок|ok|okay|выбрать|select)", _key("ok")),
    (PRESS + r"(?:вверх|наверх|up)" + TIMES, _key("up")),
    (PRESS + r"(?:вниз|down)" + TIMES, _key("down")),
    (PRESS + r"(?:влево|налево|left)" + TIMES, _key("left")),
    (PRESS + r"(?:вправо|направо|right)" + TIMES, _key("right")),
    (rf"(?:{OPEN} |{PRESS})?(?:следующий канал|канал вверх|(?:the )?next channel|channel up)", _key("ch_up")),
    (rf"(?:{OPEN} |{PRESS})?(?:предыдущий канал|канал вниз|(?:the )?previous channel|channel down)", _key("ch_down")),
    (rf"(?:{ON} |{OFF} )?(?:субтитры|subtitles|captions)", _key("captions")),
    (r"(?:открой |open )?(?:настройки телевизора|настройки тв|tv settings|the tv settings)", _key("settings")),
    # what is going on
    (r"что (?:сейчас |там )?(?:играет|идет|включено|на экране)(?: сейчас)?|какая (?:сейчас )?громкость|"
     rf"{TV} (?:включен|работает)|what s (?:playing|on)(?: now)?|what is (?:playing|on)(?: now)?|what s the volume|is {TV} on",
     _does("tv_status")),
    (r"(?:какие|покажи|список) (?:есть )?(?:телевизоры|телевизоров)|(?:list|show) (?:the |my )?tvs|which tvs(?: are there)?",
     _does("list_tvs")),
    (r"(?:какие|покажи|список) (?:есть )?(?:приложения|приложений)|(?:list|show) (?:the |my )?apps|which apps(?: are there)?",
     _does("list_apps")),
    (r"(?:какие|покажи|список) (?:есть )?(?:сцены|сцен)|(?:list|show) (?:the |my )?scenes|which scenes(?: are there)?",
     _does("list_scenes")),
    # names, last: a word above is never a name
    (rf"(?:{OPEN} |{PRESS})?(?:сцен[ау]|scene) (?P<x>.+)|(?:run|start) (?:the )?scene (?P<y>.+)",
     lambda m, n: _scene({"x": m["x"] or m["y"]}, n)),
    (rf"(?:выбери|переключи(?:сь)?(?: на)?|select|switch to|choose) {TV} (?P<x>.+)", _tv),
    (r"(?:переключи(?:сь|те)?|перейди|switch|go) (?:на|в|to) (?P<x>.+)", _switch),
    (r"(?:выбери|choose|select) (?P<x>.+)", _tv),
    (rf"{OPEN} (?:приложение |the app |app )?(?P<x>.+?)", _open),
    (r"run (?P<x>.+)", _open),
)]


class _G(dict):
    """Groups made by hand, for the rules that name one group twice."""

    def groupdict(self):
        return self


def _one(s: str, names: Names, asks: bool) -> Step | None:
    """One command, every word of it; the first rule that fits decides."""
    for t in (s, re.sub(AT + "$", "", s)) if s else ():
        for rx, f in RULES:
            m = rx.fullmatch(t)
            if m:
                if asks and re.match(r"\w+ть ", t + " "):      # "выключить телевизор?": asks, doesn't tell
                    return None
                got = f(m, names)
                if got:
                    return got
                break                                          # a number out of range, an unknown name
    return None


def _split(s: str, names: Names, asks: bool) -> list[Step] | None:
    whole = _one(s, names, asks)
    if whole:
        return [whole]
    for m in re.finditer(r" (?:, )?(?:и потом|а потом|и затем|а затем|and then|потом|затем|then|и|and|,) ", s):
        first = _one(s[:m.start()].strip(" ,"), names, asks)
        rest = _split(s[m.end():].strip(" ,"), names, asks) if first else None
        if rest:
            return [first, *rest]
    return None


def parse(text: str, names: Names | None = None) -> list[Step] | None:
    """The actions the text asks for, in order; None: not (surely) understood."""
    names = names or Names()
    raw = re.sub(r"\s+", " ", text or "").strip()
    m = re.fullmatch(r"(?:напиши|напечатай|введи|type)(?: (?-i:in)(?=[ :]))?(?: в (?:поиске?|строк[уе] поиска)(?=[ :]))?(?:(?: текст| the text)?\s*:\s*| (?:текст |the text )?)(.+)", raw, re.I)
    if m:                                                    # the person's own text, as it is
        t = m[1].strip()
        q = re.fullmatch(r"[«\"“'](.+)[»\"”']", t)
        if not q and re.search(r"[ ,](?:и|and|потом|затем|then) (?:нажми|press|hit)(?!\w)", t, re.I):
            return None                                      # where the text ends isn't sure
        t = q[1] if q else t
        return [("type_text", {"text": t})] if len(t) <= 500 else None
    links = _URL.findall(raw)
    if links:
        rest = tidy(_URL.sub(" ", raw))
        ok = not rest or re.fullmatch(rf"(?:{OPEN}|покажи|show|cast)(?: (?:ссылку|видео|это|это видео|this|(?:the |this )?(?:link|video)))?{AT}", rest)
        return [("open_link", {"url": links[0].rstrip(".,;!»\"'")})] if ok and len(links) == 1 else None
    s = tidy(raw)
    if not s or len(s.split()) > MAX_WORDS or _NO.search(s):
        return None
    asks = raw.endswith("?") and not re.search(r"(?<!\w)(?:можешь|можете|мог(?:ла)? бы)(?!\w)", raw.casefold())
    lead = re.match(r"(ок|ok|okay|right) , (?=\w)", s)        # "ok, pause": said by habit, not a key
    rest = _split(s[lead.end():], names, asks) if lead else None
    if rest and (lead[1] != "right" or rest[0][0] != "press_key"):
        return rest if len(rest) <= MAX_STEPS else None
    out = _split(s, names, asks)
    return out if out and len(out) <= MAX_STEPS else None
