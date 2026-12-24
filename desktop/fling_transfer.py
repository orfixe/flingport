# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Moving FlingPort's settings to another computer: one *.flingsettings file with the looks, the
panel's layout, scenes, app tiles and the TV list.

fling.json also holds what must never leave this computer in the open: TV tokens and keys, the
Home Assistant token, the linked YouTube. So the file is not a copy of it: every value is picked by
name and checked (clean()), on the way out as well as on the way in. TV keys have a file of their own
under a password (fling_keyfile).

Importing shows what changes, copies fling.json first, adds TVs and scenes and deletes none.
"Put it back" returns the same settings, and only them, from that copy.

    {"format": "flingport-settings", "v": 1, "data": {…}, "sum": sha256 of data}
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import time
import urllib.parse

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QDialog, QFileDialog

import fling_groups as GR
import fling_layout as LY
import fling_motion as MO
import fling_nettv as NT
import fling_platform as P
import fling_samsung as SV
import fling_scenes as SC
import fling_smallfit as SF
import fling_themes as TH

FORMAT, VERSION = "flingport-settings", 1
EXT = ".flingsettings"
MAX_FILE = 1024 * 1024
MAX_SCENES, MAX_STEPS, MAX_TVS = 200, 100, 200
KEEP_COPIES = 3
UNDO = "import_undo"           # fling.json: {"file": the copy's name, "tvs": [addresses the import added]}

ERRORS = {
    "damaged": "Это не файл настроек FlingPort, или он повреждён.",
    "version": "Файл сделан более новой версией FlingPort. Обновите FlingPort.",
}
PHRASES = [
    ("Перенос настроек", "Move settings"),
    ("Оформление, вид панели, сцены, приложения и список ТВ — одним файлом. Ключей ТВ в нём нет: они в «Ключах».",
     "Appearance, panel layout, scenes, apps and the TV list in one file. TV keys aren't in it: they are in “Keys”."),
    ("Тексты и ссылки из сцен попадут в файл как есть.", "Texts and links in your scenes go into the file as they are."),
    ("Это не файл настроек FlingPort, или он повреждён.", "This isn't a FlingPort settings file, or it is damaged."),
    ("В файле нет ничего нового.", "There is nothing new in the file."),
    ("Изменится на этом компьютере:", "This will change on this computer:"),
    ("Импортировать", "Import"),
    ("{name} (заменится)", "{name} (replaced)"),
    ("Не подходит этой версии: {names}", "Not for this version: {names}"),
    ("Время запуска сцен не переносится: задайте его здесь.", "Scene start times aren't moved: set them here."),
    ("Вернуть как до импорта?", "Go back to the settings from before the import?"),
    ("Сделанное после импорта в этих разделах пропадёт.", "What you changed in them after the import will be lost."),
]


class Bad(ValueError):
    def __init__(self, code: str):
        super().__init__(ERRORS[code])
        self.code = code


# ---------------------------------------------------------------- what may be in the file

def _text(v, longest: int) -> str:
    """A string without control characters, "" for anything else."""
    return v if isinstance(v, str) and 0 < len(v) <= longest and v.isprintable() else ""


def _app(a) -> dict | None:
    if not isinstance(a, dict):
        return None
    out = {k: _text(a.get(k), n) for k, n in (("name", 80), ("link", 500), ("pkg", 200))}
    if out["pkg"] and not re.fullmatch(r"[\w.\-]+", out["pkg"]):
        return None
    out = {k: v for k, v in out.items() if v}
    return out if out.get("link") or out.get("pkg") else None


def _step(st) -> dict | None:
    import fling_remote as R
    if not isinstance(st, dict) or st.get("do") not in SC.STEPS:
        return None
    do = st["do"]
    if do == "app":
        a = _app(st)
        return {"do": do, **a} if a else None
    if do == "key":
        if st.get("key") not in dict(R.SCENE_KEYS):
            return None
        n = R.step_num(st, "n", 1, 1, 20)
        return {"do": do, "key": st["key"], **({"n": n} if n > 1 else {})}
    if do == "cast":
        return {"do": do, "url": st["url"]} if R.scene_link_ok(st.get("url")) and _text(st["url"], R.SCENE_LINK_MAX) else None
    if do == "text":
        return {"do": do, "text": st["text"][:500]} if isinstance(st.get("text"), str) and st["text"] else None
    num = {"volume": ("pct", 20, 0, 100), "wait": ("s", 1, 0, 600), "sleep": ("min", 30, 1, 1440)}.get(do)
    return {"do": do, **({num[0]: R.step_num(st, *num)} if num else {})}


def _ref(d) -> dict:
    d = d if isinstance(d, dict) else {}
    out = {"name": _text(d.get("name"), 100), "ip": _ip(d.get("ip"))}
    if isinstance(d.get("mac"), str) and re.fullmatch(r"[0-9A-Fa-f]{2}([:-][0-9A-Fa-f]{2}){5}", d["mac"]):
        out["mac"] = d["mac"]
    if isinstance(d.get("uuid"), str) and re.fullmatch(r"[\w\-]{8,64}", d["uuid"]):
        out["uuid"] = d["uuid"]
    return {k: v for k, v in out.items() if v}


def _scene(sc) -> dict | None:
    """The whole scene or none of it: one without its "wait" or its "turn on" is another scene."""
    if not isinstance(sc, dict) or not _text(sc.get("name"), 100) or not isinstance(sc.get("steps"), list):
        return None
    steps = [_step(st) for st in sc["steps"]]
    if not steps or len(steps) > MAX_STEPS or None in steps:
        return None
    out = {"name": sc["name"], "steps": steps}
    if _text(sc.get("tv"), 100):
        out["tv"] = sc["tv"]
        if _ref(sc.get("tv_ref")):
            out["tv_ref"] = _ref(sc["tv_ref"])
    return out


def _ip(v) -> str:
    """An address at home (or in a private network such as Tailscale), "" for the others: a file must
    not make FlingPort talk to a computer somewhere on the internet."""
    try:
        ip = ipaddress.ip_address(v if isinstance(v, str) else "")
    except ValueError:
        return ""
    return "" if ip.is_global or ip.is_loopback or ip.is_multicast or ip.is_unspecified else str(ip)


def _tv(d) -> dict | None:
    d = d if isinstance(d, dict) else {}
    out = _ref(d)
    kind = d.get("kind")
    if "ip" not in out or "name" not in out or (kind and kind != "samsung" and not (isinstance(kind, str) and kind in NT.KINDS)):
        return None
    if kind:
        out["kind"] = kind
    if _text(d.get("model"), 100):
        out["model"] = d["model"]
    if isinstance(d.get("via"), str) and re.fullmatch(r"[a-z]{1,20}", d["via"]):
        out["via"] = d["via"]
    for k, hi in (("port", 65535), ("api", 9)):
        if type(d.get(k)) is int and 1 <= d[k] <= hi:
            out[k] = d[k]
    for k in ("tls", "firetv", "manual"):
        if d.get(k) is True:
            out[k] = True
    loc = _text(d.get("location"), 300)
    try:
        if loc and urllib.parse.urlparse(loc).scheme == "http" and urllib.parse.urlparse(loc).hostname == out["ip"]:
            out["location"] = loc
    except ValueError:
        pass
    return out


def _look(c: dict) -> dict:
    """Appearance: every key, None for "the default"."""
    acc = lambda v: v if isinstance(v, str) and (v in TH.ACCENT_NAMES or TH.is_custom(v)) else None      # noqa: E731
    one = lambda v, names: v if isinstance(v, str) and v in names else None                              # noqa: E731
    return {"theme": one(c.get("theme"), ("auto", *TH.PRESETS)), "theme_dark": one(c.get("theme_dark"), TH.DARK_IDS),
            "theme_light": one(c.get("theme_light"), TH.LIGHT_IDS), "accent": acc(c.get("accent")),
            "accent_custom": c["accent_custom"] if TH.is_custom(c.get("accent_custom")) else None,
            "amoled": True if c.get("amoled") is True else None, "icon_set": one(c.get("icon_set"), TH.ICON_SETS),
            "keys_style": one(c.get("keys_style"), LY.STYLES), "keys_shape": one(c.get("keys_shape"), LY.SHAPES),
            "motion": one(c.get("motion"), MO.MODES)}


def _panel(c: dict) -> dict:
    import fling_remote as R
    pad = c.get("remote_pad")
    return {"layout": LY.normalize(c["layout"]) if isinstance(c.get("layout"), dict) else None,
            "remote_pad": pad if isinstance(pad, str) and pad in dict(R.MODES) else None,
            **{k: True if c.get(k) is True else None for k in ("compact", "hide_tabs", "stay_open")}}


def _apps(got) -> list | None:
    import fling_remote as R
    return R.one_each(a for a in map(_app, got) if a)[:R.MAX_APPS] if isinstance(got, list) else None


def _lst(v) -> list:
    return v if isinstance(v, list) else []


def clean(raw: dict) -> tuple[dict, list[str]]:
    """Only what is known and well-formed, and the names of the scenes left out."""
    dic = lambda k: raw[k] if isinstance(raw.get(k), dict) else {}                                      # noqa: E731
    out, left, names = {}, [], set()
    for key, fn in (("look", _look), ("panel", _panel)):
        if key in raw:
            out[key] = fn(dic(key))
    out["scenes"] = []
    for sc in _lst(raw.get("scenes"))[:MAX_SCENES]:
        good = _scene(sc)
        if good is None:
            left.append(_text(sc.get("name"), 100) or "?" if isinstance(sc, dict) else "?")
        elif good["name"].casefold() not in names:
            names.add(good["name"].casefold())
            out["scenes"].append(good)
    out["apps"] = {k: _apps(v) for k, v in list(dic("apps").items())[:MAX_TVS] if _text(k, 100) and _apps(v) is not None}
    out["tvs"] = [d for d in map(_tv, _lst(raw.get("tvs"))[:MAX_TVS]) if d]
    out["group"] = [d for d in map(_ref, _lst(raw.get("group"))[:MAX_TVS]) if d]
    return out, left


# ---------------------------------------------------------------- the file

def _canon(data) -> bytes:
    return json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()


def pack(conf: dict, devices: list) -> bytes:
    prefs = conf.get("tv_prefs") if isinstance(conf.get("tv_prefs"), dict) else {}
    data, _ = clean({"look": conf, "panel": conf, "scenes": conf.get("scenes"), "group": conf.get("tv_group"),
                     "apps": {k: v.get("apps") for k, v in prefs.items() if isinstance(v, dict)},
                     "tvs": [d for d in devices if not SV.is_miracast(d)]})
    whole = {"format": FORMAT, "v": VERSION, "data": data, "sum": hashlib.sha256(_canon(data)).hexdigest()}
    return json.dumps(whole, ensure_ascii=False, indent=1).encode("utf-8")


def unpack(raw: bytes) -> tuple[dict, list[str]]:
    """(data, scenes this version can't run). Bad for a file that isn't one, is damaged or newer."""
    if len(raw) > MAX_FILE:
        raise Bad("damaged")
    try:
        whole = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        raise Bad("damaged") from None
    if not isinstance(whole, dict) or whole.get("format") != FORMAT or type(whole.get("v")) is not int or whole["v"] < 1:
        raise Bad("damaged")
    if whole["v"] > VERSION:
        raise Bad("version")
    data = whole.get("data")
    if not isinstance(data, dict) or whole.get("sum") != hashlib.sha256(_canon(data)).hexdigest():
        raise Bad("damaged")
    return clean(data)


# ---------------------------------------------------------------- what changes

def plan(conf: dict, devices: list, data: dict) -> dict:
    """The part of `data` that differs from what is here: {"look", "panel", "scenes", "apps", "tvs", "group"}."""
    out = {}
    for key, fn in (("look", _look), ("panel", _panel)):
        if key in data and data[key] != fn(conf):
            out[key] = data[key]
    mine = {sc["name"].casefold(): _scene(sc) for sc in _lst(conf.get("scenes"))
            if isinstance(sc, dict) and isinstance(sc.get("name"), str)}
    out["scenes"] = [sc for sc in data["scenes"] if mine.get(sc["name"].casefold()) != sc]
    prefs = conf.get("tv_prefs") if isinstance(conf.get("tv_prefs"), dict) else {}
    out["apps"] = {k: v for k, v in data["apps"].items()
                   if _apps((prefs.get(k) or {}).get("apps") if isinstance(prefs.get(k), dict) else None) != v}
    known = list(devices)
    out["tvs"] = []
    for d in data["tvs"]:                      # one that is here already keeps what this computer knows of it
        if not any(GR.F.same_device(d, x) or d["ip"] == x.get("ip") for x in known):
            out["tvs"].append(d)
            known.append(d)
    if data["group"] and data["group"] != [_ref(d) for d in _lst(conf.get("tv_group"))]:
        out["group"] = data["group"]
    return {k: v for k, v in out.items() if v}


def lines(F, conf: dict, change: dict, left: list[str]) -> list[str]:
    """What the person reads before saying yes."""
    here = {sc["name"].casefold() for sc in _lst(conf.get("scenes")) if isinstance(sc, dict) and isinstance(sc.get("name"), str)}

    def some(names):
        names = list(names)
        return ", ".join(names[:12]) + (f" … +{len(names) - 12}" if len(names) > 12 else "")
    out = [F.tr(t) for k, t in (("look", "Оформление"), ("panel", "Вид панели")) if k in change]
    for key, title, names in (
            ("scenes", "Сцены", [F.trf("{name} (заменится)", name=sc["name"]) if sc["name"].casefold() in here else sc["name"]
                                 for sc in change.get("scenes", ())]),
            ("apps", "Приложения", change.get("apps", ())),
            ("tvs", "Телевизоры", [d["name"] for d in change.get("tvs", ())]),
            ("group", "Несколько ТВ", [d.get("name") or d.get("ip") or "?" for d in change.get("group", ())])):
        if key in change:
            out.append(F.tr(title) + ": " + some(names))
    if left:
        out.append(F.trf("Не подходит этой версии: {names}", names=some(left)))
    if "scenes" in change:
        out.append(F.tr("Время запуска сцен не переносится: задайте его здесь."))
    return out


# ---------------------------------------------------------------- the copy, the change, the way back

def _copies(path: str) -> list[str]:
    folder, name = os.path.split(path)
    try:
        return sorted(n for n in os.listdir(folder) if re.fullmatch(re.escape(name) + r"\.before-import-[\d-]+", n))
    except OSError:
        return []


def _copy(F, conf: dict) -> str:
    """fling.json as it is now, beside itself and as private as it is. Raises OSError."""
    stem = f"{os.path.basename(F.CONF)}.before-import-{time.strftime('%Y%m%d-%H%M%S')}-"
    n = 1 + max((int(x[len(stem):]) for x in _copies(F.CONF) if x[len(stem):].isdigit() and x.startswith(stem)), default=0)
    name = f"{stem}{n:03d}"                    # a second copy within one second comes after the first
    path = os.path.join(os.path.dirname(F.CONF), name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump(conf, f, indent=1, ensure_ascii=False)
    for old in _copies(F.CONF)[:-KEEP_COPIES]:
        try:
            os.remove(os.path.join(os.path.dirname(F.CONF), old))
        except OSError:
            pass
    return name


def _put(conf: dict, part: dict):
    for k, v in part.items():
        if v is None:
            conf.pop(k, None)
        else:
            conf[k] = v


def _prefs(conf: dict) -> dict:
    """conf["tv_prefs"], with a dict for each TV (a damaged fling.json may hold anything)."""
    got = conf.get("tv_prefs")
    got = conf["tv_prefs"] = {k: v for k, v in got.items() if isinstance(v, dict)} if isinstance(got, dict) else {}
    return got


def _save(F, state, new: dict, devices: list):
    """`new` becomes the settings, or nothing does: save_conf reports no failure, so it is read back."""
    old = dict(state.conf)
    state.conf.clear()
    state.conf.update(new)
    F.save_conf(state.conf)
    if F.load_conf() != json.loads(json.dumps(new)):
        state.conf.clear()
        state.conf.update(old)
        F.save_conf(state.conf)
        raise OSError(F.CONF)
    state.devices = devices
    state.changed.emit()


def apply(F, state, change: dict):
    """Raises OSError, with the settings unchanged, when the copy or the settings can't be written."""
    conf = json.loads(json.dumps(state.conf))
    copy = _copy(F, conf)
    _put(conf, change.get("look", {}))
    _put(conf, change.get("panel", {}))
    if change.get("scenes"):
        scenes = [x for x in _lst(conf.get("scenes"))]
        at = {x["name"].casefold(): i for i, x in enumerate(scenes) if isinstance(x, dict) and isinstance(x.get("name"), str)}
        for sc in change["scenes"]:
            i = at.get(sc["name"].casefold())
            if i is None:
                scenes.append(sc)
            else:                                  # replaced, and still started at the hour set here
                time_here = SC.at_of(scenes[i])
                scenes[i] = {**sc, **({"at": time_here} if time_here else {})}
        conf["scenes"] = scenes
    for tv, apps in change.get("apps", {}).items():
        _prefs(conf).setdefault(tv, {})["apps"] = apps
    new = [dict(d) for d in change.get("tvs", ())]
    devices = [*state.devices, *new]
    if new:
        conf["devices"] = [d for d in devices if not SV.is_miracast(d)]
        by_hand = [d for d in new if d.get("manual")]
        if by_hand:
            conf["manual"] = [*_lst(conf.get("manual")), *by_hand]
    if "group" in change:
        conf["tv_group"] = change["group"]
    conf[UNDO] = {"file": copy, "tvs": [d["ip"] for d in new]}
    _save(F, state, conf, devices)


def undo_file(F, conf: dict) -> str | None:
    """The copy "Put it back" would use, if it is still there."""
    u = conf.get(UNDO)
    name = u.get("file") if isinstance(u, dict) else None
    return os.path.join(os.path.dirname(F.CONF), name) if name in _copies(F.CONF) else None


def undo(F, state):
    """The settings an import can change, as they were before it. Everything else, the keys and the
    chosen TV among it, stays as it is now. Raises OSError or ValueError."""
    path = undo_file(F, state.conf)
    if path is None:
        raise OSError(UNDO)
    with open(path, encoding="utf-8") as f:
        old = json.load(f)
    if not isinstance(old, dict):
        raise ValueError(UNDO)
    conf = json.loads(json.dumps(state.conf))
    _copy(F, conf)
    for k in (*_look({}), *_panel({}), "scenes", "tv_group"):
        _put(conf, {k: old.get(k)})
    was, now = _prefs(old), _prefs(conf)
    for tv in {*was, *now}:
        apps = was.get(tv, {}).get("apps")
        if apps is not None:
            now.setdefault(tv, {})["apps"] = apps
        else:
            now.get(tv, {}).pop("apps", None)
    added = {ip for ip in _lst(conf.pop(UNDO).get("tvs")) if ip != state.ip}
    kept = lambda lst: [d for d in _lst(lst) if not (isinstance(d, dict) and d.get("ip") in added)]     # noqa: E731
    for k in ("devices", "manual"):
        if k in conf:
            conf[k] = kept(conf[k])
    _save(F, state, conf, kept(state.devices))


# ---------------------------------------------------------------- Settings → General

class Card:
    def __init__(self, win, S):
        self.win, self.state, self.F, self.S = win, win.state, S.F, S
        F = self.F
        self.box, lay = S.card()
        lay.addWidget(F.label("Перенос настроек", 12.5, weight=QFont.Weight.DemiBold))
        lay.addWidget(S.note("Оформление, вид панели, сцены, приложения и список ТВ — одним файлом. "
                             "Ключей ТВ в нём нет: они в «Ключах»."))
        lay.addWidget(S.note("Тексты и ссылки из сцен попадут в файл как есть."))
        row = SF.Flow(8)
        row.addWidget(S.button("Экспорт…", self.export))
        row.addWidget(S.button("Импорт…", self.import_))
        self.back = S.button("Вернуть как было", self.put_back)
        self.back.setVisible(undo_file(F, self.state.conf) is not None)
        row.addWidget(self.back)
        lay.addLayout(row)
        self.said = S.note("")
        self.said.hide()
        lay.addWidget(self.said)

    def say(self, text: str, bad=False):
        T = self.F.T
        self.said.setText(text)
        self.said.setStyleSheet(f"color:{self.F.Theme.css(T.red if bad else T.fg_a(0.7))};background:transparent")
        self.said.show()

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self.win, self.F.tr("Настройки FlingPort"),
                                              os.path.join(P.downloads_dir(), "FlingPort" + EXT), f"FlingPort (*{EXT})")
        if path:
            self.write(path if path.lower().endswith(EXT) else path + EXT)

    def write(self, path: str):
        import fling_keys as KV
        try:
            KV._write(path, pack(self.state.conf, self.state.devices))
        except OSError as e:
            self.say(self.F.tr("Не удалось сохранить: ") + str(e), bad=True)
        else:
            self.say("Готово")

    def import_(self):
        path, _ = QFileDialog.getOpenFileName(self.win, self.F.tr("Настройки FlingPort"), P.downloads_dir(),
                                              f"FlingPort (*{EXT})")
        if path:
            self.read(path)

    def read(self, path: str):
        F = self.F
        try:
            with open(path, "rb") as f:
                data, left = unpack(f.read(MAX_FILE + 1))
        except Bad as e:
            return self.say(str(e), bad=True)
        except OSError as e:
            return self.say(F.tr("Не удалось прочитать файл: ") + str(e), bad=True)
        change = plan(self.state.conf, self.state.devices, data)
        if not change:
            return self.say(F.trf("Не подходит этой версии: {names}", names=", ".join(left[:12])) if left
                            else "В файле нет ничего нового.", bad=bool(left))
        if not self.agree("Изменится на этом компьютере:", lines(F, self.state.conf, change, left), "Импортировать"):
            return
        self._do(lambda: apply(F, self.state, change))

    def put_back(self):
        if self.agree("Вернуть как до импорта?", [self.F.tr("Сделанное после импорта в этих разделах пропадёт.")],
                      "Вернуть как было"):
            self._do(lambda: undo(self.F, self.state))

    def _do(self, fn):
        try:
            fn()
        except (OSError, ValueError) as e:
            return self.say(self.F.tr("Не удалось сохранить: ") + str(e), bad=True)
        self.win._restart_into("general")          # a theme and a layout are read at the start

    def question(self, title: str, rows: list[str], action: str) -> QDialog:
        """What will change, a line each: a long list scrolls. The names come from a file: plain
        text, never markup."""
        F = self.F
        d = QDialog(self.win)
        F.window_base(d, "FlingPort")
        v = SF.page(d)
        v.addWidget(F.label(title, 14, weight=QFont.Weight.Bold, wrap=True))
        for text in (*rows, F.tr("Нужен перезапуск")):
            line = F.label("", 12, wrap=True)
            F.set_verbatim(line, text)
            line.setTextFormat(Qt.TextFormat.PlainText)
            SF.rtl_room(line)
            v.addWidget(line)
        v.addStretch(1)
        buttons = SF.Flow()
        buttons.addStretch()
        go, no = F.small_button(action, d.accept), F.small_button("Отмена", d.reject)
        go.setStyleSheet(F.primary_css(6, "padding:0 10px;"))
        go.setAutoDefault(False)
        no.setDefault(True)
        F.add_confirm(buttons, go, no)
        v.addLayout(buttons)
        SF.open_at(F, d, 420)
        return d

    def agree(self, title: str, rows: list[str], action: str) -> bool:
        d = self.question(title, rows, action)
        yes = d.exec() == QDialog.DialogCode.Accepted
        d.deleteLater()
        return yes


def card(win):
    import fling_settings as S
    c = win._transfer = Card(win, S)
    return c.box
