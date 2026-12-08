# SPDX-License-Identifier: MIT
"""fling_phrases: commands by rules, and what must not be taken for one.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fling_actions as AC  # noqa: E402
import fling_phrases as PH  # noqa: E402

NAMES = PH.Names(apps=["YouTube", "Netflix", "Prime Video", "Disney+", "Кинопоиск", "VLC", "Photos and Videos", "Channel 5"],
                 scenes=["Вечер кино", "Movie night", "Новости"], tvs=["Living room", "Спальня", "Кухня"])


def vol(n): return [("set_volume", {"level": n})]
def by(n): return [("change_volume", {"by": n})]
def mute(on): return [("mute", {"on": on})]
def play(do): return [("playback", {"do": do})]
def seek(n): return [("seek", {"seconds": n})]
def power(on): return [("tv_power", {"on": on})]
def sleep(n): return [("sleep_timer", {"minutes": n})]
def app(n): return [("open_app", {"name": n})]
def scene(n): return [("run_scene", {"name": n})]
def tv(n): return [("select_tv", {"name": n})]
def key(k, n=1): return [("press_key", {"key": k, "times": n})]
def dim(n): return [("dim", {"percent": n})]
def text(t): return [("type_text", {"text": t})]
def link(u): return [("open_link", {"url": u})]


DOES = [
    # volume
    ("тише", by(-5)), ("Тише!", by(-5)), ("сделай тише", by(-5)), ("потише, пожалуйста", by(-5)), ("чуть тише", by(-5)),
    ("намного тише", by(-15)), ("тише на 20", by(-20)), ("сделай звук потише", by(-5)), ("громче", by(5)), ("еще громче", by(5)),
    ("ещё громче", by(5)), ("сделай погромче", by(5)), ("громче на десять процентов", by(10)), ("убавь звук", by(-5)),
    ("убавь громкость на 10", by(-10)), ("прибавь громкость", by(5)), ("сделай громче на двадцать пять", by(25)),
    ("не мог бы ты сделать тише", by(-5)), ("можешь выключить телевизор?", power(False)), ("можешь сделай тише?", by(-5)),
    ("громкость 20", vol(20)), ("громкость двадцать", vol(20)), ("громкость двадцать пять процентов", vol(25)),
    ("поставь громкость на 30%", vol(30)), ("громкость ноль", vol(0)), ("громкость сто", vol(100)), ("звук на 15", vol(15)),
    ("громкость на максимум", vol(100)), ("громкость +10", by(10)), ("громкость -10", by(-10)),
    ("quieter", by(-5)), ("louder please", by(5)), ("a bit louder", by(5)), ("much quieter", by(-15)), ("turn it down", by(-5)),
    ("turn the volume up", by(5)), ("volume up", by(5)), ("turn down the volume by ten percent", by(-10)), ("turn it up by 7", by(7)),
    ("volume 20", vol(20)), ("set the volume to thirty five", vol(35)), ("set volume to 40%", vol(40)), ("volume to max", vol(100)),
    ("выключи звук", mute(True)), ("без звука", mute(True)), ("включи звук", mute(False)), ("верни звук", mute(False)),
    ("mute", mute(True)), ("mute the tv", mute(True)), ("unmute", mute(False)), ("turn off the sound", mute(True)),
    # playback
    ("пауза", play("pause")), ("Поставь на паузу", play("pause")), ("поставь паузу", play("pause")), ("включи паузу", play("pause")),
    ("поставь фильм на паузу", play("pause")), ("pause", play("pause")), ("pause the movie", play("pause")),
    ("продолжи", play("play")), ("продолжить", play("play")), ("сними с паузы", play("play")), ("play", play("play")),
    ("resume", play("play")), ("стоп", play("stop")), ("stop", play("stop")), ("останови видео", play("stop")),
    ("следующее видео", play("next")), ("включи следующую серию", play("next")), ("дальше", play("next")), ("next", play("next")),
    ("next one", play("next")), ("play the next episode", play("next")), ("предыдущая песня", play("previous")),
    ("previous", play("previous")),
    ("перемотай вперёд на 30 секунд", seek(30)), ("перемотай на две минуты вперед", seek(120)), ("вперед на минуту", seek(60)),
    ("назад на 10 секунд", seek(-10)), ("отмотай на полторы минуты", None), ("отмотай назад на пять минут", seek(-300)),
    ("отмотай на 5 минут", seek(-300)), ("перемотай вперед на 1 минуту 30 секунд", seek(90)), ("перемотай назад", seek(-30)),
    ("перемотай вперед", seek(30)), ("skip 30 seconds", seek(30)), ("skip ahead two minutes", seek(120)), ("rewind a minute", seek(-60)),
    ("go back ten seconds", seek(-10)), ("fast forward 5 minutes", seek(300)), ("rewind", seek(-30)),
    # off, on, later
    ("выключи телевизор", power(False)), ("выключи", power(False)), ("телевизор выключи", power(False)), ("выключить тв", power(False)),
    ("включи телевизор", power(True)), ("включи телик", power(True)), ("turn off the tv", power(False)), ("turn the tv off", power(False)),
    ("switch on the tv", power(True)), ("please turn the TV on", power(True)), ("tv off", power(False)),
    ("выключи через 30 минут", sleep(30)), ("выключи телевизор через полчаса", sleep(30)), ("выключи через тридцать минут", sleep(30)),
    ("через 45 минут выключи телевизор", sleep(45)), ("выключись через час", sleep(60)), ("выключи через полтора часа", sleep(90)),
    ("выключи через 2 часа", sleep(120)), ("выключи через 1 час 20 минут", sleep(80)), ("выключи через час и десять минут", sleep(70)),
    ("выключи через два с половиной часа", sleep(150)), ("таймер сна 40 минут", sleep(40)), ("поставь таймер на час", sleep(60)),
    ("таймер на 30мин", sleep(30)), ("отмени таймер", sleep(0)), ("отмени таймер сна", sleep(0)),
    ("turn off in 30 minutes", sleep(30)), ("turn the tv off in an hour", sleep(60)), ("turn off the tv in half an hour", sleep(30)),
    ("sleep timer 20 minutes", sleep(20)), ("set a sleep timer for 45 minutes", sleep(45)), ("turn off in two and a half hours", sleep(150)),
    ("cancel the sleep timer", sleep(0)),
    # apps, scenes, TVs
    ("включи ютуб", app("YouTube")), ("открой YouTube", app("YouTube")), ("включи ютуб на телевизоре", app("YouTube")),
    ("запусти нетфликс", app("Netflix")), ("открой приложение кинопоиск", app("Кинопоиск")), ("открой дисней плюс", app("Disney+")),
    ("включи прайм видео", app("Prime Video")), ("open youtube", app("YouTube")), ("open Netflix on the TV", app("Netflix")),
    ("launch prime video", app("Prime Video")), ("play disney plus", app("Disney+")), ("open photos and videos", app("Photos and Videos")),
    ("переключись на ютуб", app("YouTube")), ("включи спотифай", app("Spotify")),                     # usual, not on this TV: it says so
    ("включи вечер кино", scene("Вечер кино")), ("запусти сцену вечер кино", scene("Вечер кино")), ("сцена новости", scene("Новости")),
    ("run movie night", scene("Movie night")), ("start the scene movie night", scene("Movie night")),
    ("переключись на спальню", tv("Спальня")), ("переключи на кухню", tv("Кухня")), ("выбери телевизор спальня", tv("Спальня")),
    ("выбери спальню", tv("Спальня")), ("switch to the living room", tv("Living room")), ("switch to tv living room", tv("Living room")),
    # keys
    ("домой", key("home")), ("назад", key("back")), ("нажми назад", key("back")), ("ок", key("ok")), ("вниз", key("down")),
    ("вниз 3 раза", key("down", 3)), ("вправо пять раз", key("right", 5)), ("вверх на два", key("up", 2)), ("нажми вниз два раза", key("down", 2)),
    ("home", key("home")), ("go back", key("back")), ("press ok", key("ok")), ("left four times", key("left", 4)),
    ("следующий канал", key("ch_up")), ("channel down", key("ch_down")), ("субтитры", key("captions")),
    # dimming
    ("затемни экран", dim(40)), ("затемни на 60 процентов", dim(60)), ("убери затемнение", dim(0)), ("dim the screen to 30%", dim(30)),
    # questions
    ("что играет?", [("tv_status", {})]), ("что сейчас идет", [("tv_status", {})]), ("what's playing?", [("tv_status", {})]),
    ("какая громкость?", [("tv_status", {})]), ("какие есть приложения", [("list_apps", {})]), ("show my tvs", [("list_tvs", {})]),
    ("приглуши экран", dim(40)), ("приглуши звук", by(-5)), ("громкость - 20", vol(20)), ("громкость — 20", vol(20)), ("громкость – 20", vol(20)),
    # said by habit before the command
    ("ок, выключи телевизор", power(False)), ("ok, pause", play("pause")), ("okay, open youtube", app("YouTube")),
    ("right, turn it down", by(-5)), ("right, down, ok", key("right") + key("down") + key("ok")),
    # the person's own text stays as it is
    ("type in hello", text("hello")), ("type In Bruges", text("In Bruges")), ("type \"in hello\"", text("in hello")),
    ("введи в поиск котики", text("котики")), ("напиши в поиске: котики", text("котики")), ("введи в поисках Немо", text("в поисках Немо")),
    ("type cats and press ok", None), ("напиши котики и нажми ок", None), ("приглуши телевизор", None), ("приглуши свет", None),
    ("напиши Кот, и пёс!", text("Кот, и пёс!")), ("напиши «не выключай свет»", text("не выключай свет")), ("type Hello World", text("Hello World")),
    ("введи текст: 25 ёлок", text("25 ёлок")),
    ("https://example.com/Film.mp4", link("https://example.com/Film.mp4")),
    ("открой https://example.com/a?b=C на телевизоре", link("https://example.com/a?b=C")),
    ("play this video https://example.com/a.", link("https://example.com/a")),
    # several
    ("тише и включи ютуб", by(-5) + app("YouTube")), ("включи телевизор, открой нетфликс и громкость 20", power(True) + app("Netflix") + vol(20)),
    ("пауза, потом домой", play("pause") + key("home")), ("open youtube and then volume 15", app("YouTube") + vol(15)),
    ("переключись на спальню и выключи через час", tv("Спальня") + sleep(60)), ("вниз 2 раза и ок", key("down", 2) + key("ok")),
]
DOES, UNSURE = [x for x in DOES if x[1]], [x[0] for x in DOES if not x[1]]

NOTHING = UNSURE + [
    "", " ", "?", "...", "и", "не", "на", "5", "сто",
    # no
    "не выключай", "не выключай телевизор", "не надо тише", "тише не надо", "не включай ютуб", "ни в коем случае не выключай",
    "don't turn off the tv", "do not pause", "don’t stop", "never mute", "нет, не громче", "пауза не нужна", "нельзя выключить",
    # something else in the house
    "выключи свет", "включи свет", "выключи свет и телевизор", "выключи телевизор и свет", "включи чайник", "turn off the lights",
    "turn off the tv and the lights", "выключи компьютер", "выключи звук на телефоне", "включи музыку на кухне", "выключи кондиционер через час",
    # about a TV, not to it
    "я выключил телевизор", "кто выключил телевизор", "он сказал пауза", "почему так тихо", "мне кажется громче не бывает", "выключить телевизор?",
    "купи телевизор", "когда выключится телевизор", "если будет поздно выключи телевизор", "turn it off when the movie ends", "тихо", "звук",
    "громкость", "ютуб ютуб", "телевизор", "what is a tv", "stop by the shop", "play with me", "go home and sleep", "next week", "next channel 5 times a day",
    # not sure enough
    "громкость 150", "громкость 1.5", "громкость пять десять", "громче на 500", "выключи в 22:30", "выключи через 1.5 часа", "выключи в 11", "выключи через 3",
    "выключи через 10 секунд", "выключи через 100 часов", "перемотай на 10 минут", "вниз 50 раз", "затемни на 100", "перемотай вперед на 5 часов",
    "включи", "открой", "включи что-нибудь", "включи фильм про котов", "найди котиков на ютубе", "включи ютуб и найди котиков", "включи спальню",
    "переключись на ванную", "выключи ютуб", "включи через 10 минут", "выключи звук через 10 минут", "пауза через минуту", "тише тише тише а",
    "включи ютуб в спальне", "открой com.android.vending", "open settings of flingport", "удали ютуб", "установи ютуб", "adb shell reboot",
    "сравни https://example.com/a и https://example.com/b", "что это https://example.com/a", "не открывай https://example.com/a",
    "напиши", "type", "слово " * 50,
]


class Phrases(unittest.TestCase):
    def test_understood(self):
        for said, want in DOES:
            with self.subTest(said):
                self.assertEqual(PH.parse(said, NAMES), want)

    def test_not_taken_for_a_command(self):
        for said in NOTHING:
            with self.subTest(said):
                self.assertIsNone(PH.parse(said, NAMES))

    def test_every_step_passes_the_actions_own_check(self):
        for said, steps in DOES:
            for name, args in steps:
                with self.subTest(said):
                    self.assertEqual(AC.check(AC.ACTIONS[name].schema, args), args)

    def test_a_name_that_is_two_things(self):
        two = PH.Names(apps=["YouTube", "News"], scenes=["News"], tvs=["YouTube", "Den", "Den"])
        for said in ("open news", "switch to youtube", "switch to den"):
            self.assertIsNone(PH.parse(said, two), said)
        self.assertEqual(PH.parse("scene news", two), scene("News"))

    def test_without_names(self):
        self.assertEqual(PH.parse("включи ютуб"), app("YouTube"))
        self.assertIsNone(PH.parse("переключись на спальню"))

    def test_long_and_odd_text_is_quick(self):
        import time
        t = time.monotonic()
        for s in ("и " * 40, "выключи и " * 20, "a" * 100000, "еще " * 39 + "громче", "час и " * 13, "🙂" * 500, "\x00\ud800", "9" * 5000, "громкость " + "9" * 5000):
            PH.parse(s, NAMES)
        self.assertLess(time.monotonic() - t, 2)


if __name__ == "__main__":
    unittest.main()
