# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The mini apps without a web view: WebView2 or PyQt6-WebEngine is missing, so no page can be shown, but
most of FlingPort's own cards are a few keys. Those are here as ordinary buttons, until the engine is
there. They go through the card's own bridge (fling_widgets.Api): the same permissions, the same limits,
the same refusal when another TV was chosen meanwhile."""
from __future__ import annotations

import json
import time

import fling_minicards as MC
import fling_widgets as W
import fling_widgettv as TV

LEVELS, MINUTES = (("quiet", 10), ("normal", 25), ("loud", 50)), (15, 30, 60)


def buttons(card) -> list[tuple]:
    """[(what stands on it, its steps)] for the chosen TV; steps as in "Quick keys", or a call of the bridge."""
    F, s, r = MC.F, card.cards.state, card.record
    kind, config, may = r["module"].removeprefix("MMM-FlingPort"), r["config"], r["permissions"]
    c = TV.can(s)
    if not c:
        return []
    words = MC.own_words(r["module"], F.LANG)
    if kind in TV.ONE_KEY:
        both = {"VolStep": ("UP", "DOWN"), "Channels": ("UP", "DOWN")}.get(kind)
        names = [words.get(k, k) for k in both][::-1] if both else [_title(r["module"])]
        keys = TV.ONE_KEY[kind][::-1] if both else TV.ONE_KEY[kind]
        return [(n, [{"key": k}]) for n, k in zip(names, keys) if k in c["keys"]] if "keys" in may else []
    if kind == "Volume":
        return [(f"{words.get(k.upper(), k)} · {MC.level(config, k, d)}", [{"volume": MC.level(config, k, d)}])
                for k, d in LEVELS] if c["volume"] and "volume" in may else []
    if kind == "Keys":
        got = config.get("keys")
        twice = card.cards.twice(r)
        if lowered(s, _store(card)):
            words = {**words, "QUIET": words.get("LOUD", "")}
        return [(_named(k, words), [st for st in k["steps"][:20] if isinstance(st, dict)])
                for i, k in enumerate((got if isinstance(got, list) else [])[:8])
                if i not in twice and isinstance(k, dict) and isinstance(k.get("steps"), list) and TV.key_works(k["steps"], c)]
    if kind == "Favorites":
        return [(str(i.get("name") or i["url"])[:40], [{"launch": i["url"]}]) for i in MC.listed(config, "items", 12)
                if isinstance(i.get("url"), str) and TV.key_works([{"launch": i["url"]}], c)]
    if kind == "Sleep" and "sleep" in may:
        if F.R.controller(s).sleep_left is not None:
            return [(words.get("CANCEL", "0"), [{"call": ("sleep.set", {"minutes": 0})}])]
        return [(words.get("SHORT", "{value}").replace("{value}", str(m)), [{"call": ("sleep.set", {"minutes": m})}])
                for m in MINUTES]
    if kind == "Tools" and "tools" in may:             # a restart is asked about on the page: not here
        return [(words.get(a.upper(), a), [{"call": ("tools.run", {"action": a})}]) for a in TV.tools(s)
                if a not in ("reboot", "connect")]
    return []


def _store(card):
    return W.Store(card.cards.library.store_file(card.record["module"]))


def _kept(store) -> dict:
    got = store.get("before")
    got = got.get("tvs") if isinstance(got, dict) else None
    return {k: e for k, e in got.items() if isinstance(e, dict) and all(type(e.get(n)) in (int, float) for n in ("level", "quiet", "at"))} \
        if isinstance(got, dict) else {}


def _keep(store, tv: str, entry: dict | None) -> None:
    all_ = {k: e for k, e in _kept(store).items() if k != tv} | ({tv: entry} if entry else {})
    last = sorted(all_.items(), key=lambda i: -i[1]["at"])[:12]
    try:
        store.set("before", {"tvs": dict(last)} if last else None)
    except W.ApiError:
        pass


def _level(s) -> tuple:
    """(what is heard now, 0-100, or None; one step of it; whose it is)"""
    v = TV.sound(s)
    return (100 * v["level"] / v["max"], 100 / v["max"], v["of"]) if v and v["max"] else (None, 5, None)


def lowered(s, store) -> dict | None:
    """What "quiet" took the chosen TV from, as the card's page keeps it (MMM-FlingPortKeys.lowered: the same rule,
    the same store); None once somebody else has set the volume."""
    tv = TV.lasting(s)
    e, (v, one, of) = _kept(store).get(tv), _level(s)
    if e is None or v is None:
        return e
    seen, near, fresh = e.get("seen"), abs(v - e["quiet"]) <= one + .01, 0 <= time.time() * 1000 - e["at"] < 10000
    same = abs(v - seen) < .01 or fresh and near if type(seen) in (int, float) else near or fresh and e["quiet"] <= v <= e["level"] + .01
    if not same or (e.get("of") or None) != (of or None):
        _keep(store, tv, None)
        return None
    if near and seen != v:
        e = {**e, "seen": v}
        _keep(store, tv, e)
    return e


def _title(name: str) -> str:
    import fling_widgetui as U
    return U.title_of(name)


def _named(k: dict, words: dict) -> str:
    name = str(k.get("name") or "")
    return words.get(name, name) if name.isupper() else name


def fill(card, got) -> None:
    F, lay = MC.F, card.plain.layout()
    while lay.count():
        w = lay.takeAt(0).widget()
        if w is not None:
            w.hide(); w.deleteLater()
    for name, steps in got:
        b = F.small_button("", lambda _=False, st=steps: run(card, st))
        b.setText(name)
        b.setAccessibleName(name)
        b.setFixedHeight(32)
        lay.addWidget(b)
    card.plain.updateGeometry()


def run(card, steps: list, tv: str | None = None) -> None:
    """The steps in order. A refusal, or another TV, ends them."""
    import fling_widgetui as U
    F, s = MC.F, card.cards.state
    now = TV.tv_id(s)
    if not steps or tv is not None and now != tv:
        return
    c, st = TV.can(s), steps[0]
    link = U.AppLink(s, card)
    api = W.Api(card.record, W.Store(card.cards.library.store_file(card.record["module"])), link, own=card._own(card.cards.library))

    def after(value, code):
        if code is None:
            run(card, steps[1:], now)
        elif code != "switched":
            s._set(last_error=MC.own_words("MMM-FlingPortHome", F.LANG).get("FAILED", ""))

    def call(method, args):
        api.call(method, json.dumps(args), after)
    if "call" in st:
        call(*st["call"])
    elif type(st.get("wait")) in (int, float):
        F.soon(card, max(0, min(10000, int(st["wait"]))), lambda: run(card, steps[1:], now))
    elif not TV.key_works([st], c):                    # this TV can't: passed over, as the card does
        run(card, steps[1:], now)
    elif st.get("key"):
        call("key", {"key": st["key"]})
    elif st.get("launch"):
        call("launch", {"url": st["launch"]})
    elif "volume" in st or type(st.get("quiet")) not in (int, float):
        call("volume", {"level": st.get("volume")})
    else:
        store, tv, (was, _one, of) = api.store, TV.lasting(s), _level(s)
        back = lowered(s, store)
        if back is None and was is not None and was <= st["quiet"]:      # quieter than that already: it isn't made louder
            run(card, steps[1:], now)
            return
        entry = None if back or was is None else {"level": was, "quiet": st["quiet"], "seen": None, "of": of, "at": round(time.time() * 1000)}
        api.call("volume", json.dumps({"level": back["level"] if back else st["quiet"]}),
                 lambda value, code: (code is None and _keep(store, tv, entry), after(value, code)))
