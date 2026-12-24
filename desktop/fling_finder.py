# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The search for TVs, without Qt and without a network of its own: who searches, what is on the
list, and when it is over. fling_app.State gives it the sources (Cast by mDNS, the other TVs by
SSDP, Miracast displays) and the UI thread; the tests give it stand-ins.

  * every source works on a thread of its own and hands over each TV as it finds it: a slow one
    (the Miracast list can take 25 s) holds up nobody;
  * the search is on while any source is still at work; a second one doesn't start on top of it;
  * a cancelled search says nothing more, and a source still winding down delays only itself."""
from __future__ import annotations

import re
import threading
from concurrent.futures import ThreadPoolExecutor, wait


class _Run:
    def __init__(self, names):
        self.stop, self.left = threading.Event(), set(names)


class Finder:
    """`post(f)`: runs f on the UI thread; `found(name, tvs)`: some TVs of one source;
    `ended(name, result, error)`: that source is through. All methods: the UI thread."""

    def __init__(self, post, found, ended):
        self._post, self._found, self._ended = post, found, ended
        self._run: _Run | None = None
        self._locks: dict[str, threading.Lock] = {}

    @property
    def running(self) -> bool:
        return self._run is not None

    def busy(self, *names) -> bool:
        return bool(self._run and self._run.left & set(names))

    def start(self, sources: dict) -> bool:
        """`sources`: {name: search(emit, stop) → result}. False: a search is already on."""
        if self._run or not sources:
            return False
        run = self._run = _Run(sources)
        for name, src in sources.items():
            lock = self._locks.setdefault(name, threading.Lock())
            threading.Thread(target=self._work, args=(run, name, src, lock), daemon=True, name=f"fling-find-{name}").start()
        return True

    def cancel(self) -> bool:
        run, self._run = self._run, None
        if run:
            run.stop.set()
        return bool(run)

    def _work(self, run, name, src, lock):
        got = err = None
        with lock:                                      # the same source of a cancelled search ends first
            if run.stop.is_set():
                return
            try:
                got = src(lambda tvs: self._post(lambda: self._run is run and self._found(name, tvs)), run.stop)
            except Exception as e:
                err = e
        self._post(lambda: self._done(run, name, got, err))

    def _done(self, run, name, got, err):
        if self._run is not run:                        # cancelled meanwhile
            return
        run.left.discard(name)
        if not run.left:
            self._run = None
        self._ended(name, got, err)


def merge(devices: list[dict], new: list[dict], own, same=lambda a, b: None) -> list[dict]:
    """`new` put into the list by address: a TV already there keeps its place, others go to the
    end. `own(d)`: the TV has a network remote of its own, which says more than Cast does (an LG
    with Chromecast built in is one line). `same(a, b)`: False when their ids say two TVs: the router
    gave the address to another one, which takes nothing over from the first."""
    out = list(devices)
    at = {d["ip"]: i for i, d in enumerate(out)}
    for d in new:
        i = at.get(d["ip"])
        if i is None:
            at[d["ip"]] = len(out)
            out.append(d)
        elif out[i].get("kind") == d.get("kind") and same(out[i], d) is False:
            out[i] = {**d, **({"manual": True} if out[i].get("manual") else {})}
        elif out[i].get("kind") == d.get("kind"):
            out[i] = {**out[i], **d}                    # what was learnt earlier (its MAC) stays
        elif own(d) or not own(out[i]):
            out[i] = d
    return out


def one_each(devices: list[dict], here, same, chosen: str | None = None) -> list[dict]:
    """A TV on the cable and on Wi-Fi at once answers at two addresses: one line, the chosen address
    or the one listed first. Only between addresses that have just answered (`here`), only by ids
    (`same`), and not what the person added by hand."""
    out: list[dict] = []
    for d in sorted(devices, key=lambda d: d["ip"] != chosen):
        if d["ip"] in here and not d.get("manual") and any(
                x["ip"] in here and x.get("kind") == d.get("kind") and same(x, d) for x in out):
            continue
        out.append(d)
    kept = {id(d) for d in out}
    return [d for d in devices if id(d) in kept]


def _kinds(said: str) -> set:
    return set(re.findall(r"(?m)^st:\s*(\S+)", said))


def net_search(emit, stop, answers, look, fakes, better, workers: int = 8, settle: float = 0.3):
    """The TVs behind SSDP `answers` [(text, ip)]: each address is asked what it is as soon as it
    has answered, `workers` at a time. `look(ip, said, location, faked)` → the TV or None;
    `fakes(ip)`: whether connections are faked on the way, asked once for the whole search;
    `better(text)`: this answer's description is the one to read. → ([addresses], [TVs])."""
    said: dict[str, list[str]] = {}
    asked: dict[str, set] = {}
    got: dict[str, dict] = {}
    lock, fake = threading.Lock(), []

    def faked(ip):
        with lock:
            if not fake:
                fake.append(bool(fakes(ip)))
            return fake[0]

    def one(ip, pause):
        if stop.wait(pause):                            # its other answers come right behind the first
            return
        text, loc = said[ip]
        asked[ip] = _kinds(text)
        d = look(ip, text, loc, lambda: faked(ip))
        if d and d != got.get(ip) and not stop.is_set():
            got[ip] = d
            emit([d])

    def through(jobs):
        while jobs and not stop.is_set():
            jobs = wait(jobs, timeout=0.2).not_done

    pool = ThreadPoolExecutor(workers, "fling-look")
    try:
        jobs = []
        for text, ip in answers:
            if ip not in said and len(said) >= 64:
                continue
            new, had = ip not in said, said.setdefault(ip, ["", ""])
            loc = re.search(r"(?im)^location:\s*(\S+)", text)
            if loc and (better(text) or not had[1]):
                had[1] = loc.group(1)
            if len(had[0]) < 65536:
                had[0] += text.lower() + "\n"
            if new:
                jobs.append(pool.submit(one, ip, settle))
        through(jobs)
        # what an address said only later (another kind of TV) may say what it is after all
        through([pool.submit(one, ip, 0) for ip in said if got.get(ip, {}).get("kind") in (None, "dlna")
                 and _kinds(said[ip][0]) - asked.get(ip, set())])
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return list(said), list(got.values())
