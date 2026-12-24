# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Linux: system-wide TV keys through the XDG Desktop Portal (org.freedesktop.portal.GlobalShortcuts).

KDE Plasma 6 and GNOME 48+ implement it; the desktop decides which keys are really given and
may ask the person first. Without the portal (or without PyGObject) nothing is shown.

D-Bus goes through Gio (PyGObject, installed by linux/install.sh), not QtDBus: PyQt6 can't
marshal the a(sa{sv}) that BindShortcuts takes. Everything runs on one private GLib thread;
callbacks run there too — hop to the Qt thread yourself."""
from __future__ import annotations

import itertools
import threading

import fling_platform as P

PORTAL = "org.freedesktop.portal.Desktop"
PATH = "/org/freedesktop/portal/desktop"
IFACE = "org.freedesktop.portal.GlobalShortcuts"
REQUEST = "org.freedesktop.portal.Request"
SESSION = "org.freedesktop.portal.Session"

# Windows virtual-key codes (what fling_remote.hotkey_combos speaks) → XDG shortcut key names
KEYS = {0x26: "Up", 0x28: "Down", 0x25: "Left", 0x27: "Right", 0x0D: "Return", 0x08: "BackSpace",
        0x24: "Home", 0x21: "Page_Up", 0x22: "Page_Down", 0x20: "space", 0x23: "End",
        0xB3: "XF86AudioPlay", 0xB0: "XF86AudioNext", 0xB1: "XF86AudioPrev", 0xB2: "XF86AudioStop",
        0xAF: "XF86AudioRaiseVolume", 0xAE: "XF86AudioLowerVolume", 0xAD: "XF86AudioMute"}
MODS = ((2, "CTRL"), (1, "ALT"), (4, "SHIFT"), (8, "LOGO"))

REPEAT_FIRST_MS, REPEAT_MS, REPEAT_MAX = 400, 110, 40     # a held key; the portal sends no repeats

_tokens = itertools.count(1)


def trigger(mods: int, vk: int) -> str | None:
    key = KEYS.get(vk)
    if key is None:
        return None
    return "+".join([n for m, n in MODS if mods & m] + [key])


def shortcut_id(mods: int, action: str) -> str:
    """Stable across sessions: the desktop remembers what the person allowed by these ids.
    A routing prefix on the action ("sys:vol_up") is not part of the id."""
    return ("remote-" if mods else "key-") + action.rsplit(":", 1)[-1]


def shortcuts(combos, describe) -> list[tuple]:
    """(mods, vk, action, repeat) → [(id, trigger, description, action, repeat)], no duplicates."""
    out, seen = [], set()
    for mods, vk, action, repeat in combos:
        t, i = trigger(mods, vk), shortcut_id(mods, action)
        if t and i not in seen:
            seen.add(i)
            out.append((i, t, describe(action), action, repeat))
    return out


class GioBus:
    """The real session bus: Gio on a private GLib main context and thread."""

    def __init__(self):
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
        self.Gio, self.GLib = Gio, GLib
        self.conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.name = self.conn.get_unique_name()
        self.ctx = GLib.MainContext.new()
        self.loop = GLib.MainLoop.new(self.ctx, False)
        ready = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(ready,), daemon=True, name="fling-portal-keys")
        self.thread.start()
        ready.wait(2)

    def _run(self, ready):
        self.ctx.push_thread_default()        # signal subscriptions made here are delivered here
        ready.set()
        try:
            self.loop.run()
        finally:
            self.ctx.pop_thread_default()

    def var(self, sig, value):
        return self.GLib.Variant(sig, value)

    def call(self, iface, method, sig, args, path=PATH, dest=PORTAL, timeout=5000):
        v = self.GLib.Variant(sig, tuple(args)) if sig else None
        r = self.conn.call_sync(dest, path, iface, method, v, None, self.Gio.DBusCallFlags.NONE, timeout, None)
        return r.unpack() if r is not None else ()

    def subscribe(self, iface, member, path, cb):
        return self.conn.signal_subscribe(None, iface, member, path, None, self.Gio.DBusSignalFlags.NONE,
                                          lambda _c, _s, _p, _i, _m, params: cb(params.unpack()))

    def unsubscribe(self, sid):
        self.conn.signal_unsubscribe(sid)

    def _source(self, src, fn):
        src.set_callback(lambda *_: (fn(), False)[1])
        src.attach(self.ctx)
        return src

    def post(self, fn):
        self._source(self.GLib.idle_source_new(), fn)

    def timer(self, ms, fn):
        return self._source(self.GLib.timeout_source_new(ms), fn)

    def cancel(self, handle):
        handle.destroy()

    def close(self):
        self.loop.quit()
        if self.thread is not threading.current_thread():
            self.thread.join(1)


_probe = {"state": None, "waiters": []}     # state: None not asked yet, "busy", True, False
_probe_lock = threading.Lock()


def _ask(bus_factory) -> bool:
    bus = None
    try:
        bus = bus_factory()
        r = bus.call("org.freedesktop.DBus.Properties", "Get", "(ss)", (IFACE, "version"), timeout=1500)
        return int(r[0] if isinstance(r, (tuple, list)) else r) >= 1
    except Exception as e:
        print("portal keys: no GlobalShortcuts portal:", e, flush=True)
        return False
    finally:
        if bus is not None:
            try:
                bus.close()
            except Exception:
                pass


def known() -> bool | None:
    """The portal's answer, or None while nobody has asked yet."""
    s = _probe["state"]
    return s if s in (True, False) else None


def probe_later(done, bus_factory=None) -> None:
    """Ask the portal once, on a thread of its own; `done(ok)` runs on that thread (or right
    here when the answer is already known)."""
    with _probe_lock:
        state = _probe["state"]
        if state not in (True, False):
            _probe["waiters"].append(done)
            if state == "busy":
                return
            _probe["state"] = "busy"
    if state in (True, False):
        done(state)
        return

    def run():
        ok = _ask(bus_factory or GioBus)
        with _probe_lock:
            _probe["state"] = ok
            waiters, _probe["waiters"] = _probe["waiters"], []
        for w in waiters:
            try:
                w(ok)
            except Exception as e:
                print("portal keys:", e, flush=True)

    threading.Thread(target=run, daemon=True, name="fling-portal-probe").start()


class PortalKeys:
    """One GlobalShortcuts session for `combos` (as fling_remote.hotkey_combos gives them).

    on_action(action): a key went down (and again while a repeating key is held).
    on_result(missing): after binding — the names of keys the desktop did not give, or None if
    the person (or the desktop) refused all of them."""

    def __init__(self, combos, on_action, on_result, describe=lambda a: a, bus_factory=None, after=None,
                 target=lambda: None):
        self.items = shortcuts(combos, describe)
        self.on_action, self.on_result = on_action, on_result
        self._bus_factory = bus_factory
        self.bus = None
        self.session = None
        self._subs = []
        self._by_id = {i: (action, repeat) for i, _t, _d, action, repeat in self.items}
        self._held = {}                  # id → [timer, repeats left, whose TV]
        self._target = target            # the chosen TV: a key held while it changes goes to nobody
        self._closed = False
        self._after = after              # the previous session's stop(): bind once it has let go
        self._stopped = threading.Event()

    def start(self) -> bool:
        if not self.items:
            return False
        try:
            self.bus = (self._bus_factory or GioBus)()
        except Exception as e:
            print("portal keys:", e, flush=True)
            return False
        self.bus.post(self._begin)
        return True

    def _request(self, method, sig, args_of, on_ok):
        """Call a portal method that answers with a Request; on_ok(results) on success."""
        token = f"fling{next(_tokens)}"
        sender = self.bus.name.lstrip(":").replace(".", "_")
        path = f"{PATH}/request/{sender}/{token}"
        sid = None

        def answer(params):
            self.bus.unsubscribe(sid)
            if self._closed:
                return
            code, results = params[0], params[1] if len(params) > 1 else {}
            if code == 0:
                on_ok(results or {})
            else:
                print(f"portal keys: {method} answered {code}", flush=True)
                self.on_result(None)

        sid = self.bus.subscribe(REQUEST, "Response", path, answer)
        try:
            self.bus.call(IFACE, method, sig, args_of(token))
        except Exception as e:
            self.bus.unsubscribe(sid)
            print(f"portal keys: {method}:", e, flush=True)
            self.on_result(None)

    def _begin(self):
        if self._after is not None:      # on our own thread: the UI never waits for the old session
            self._after.wait(1.5)
        if self._closed:
            return
        try:                             # portal 1.19+: who we are, before any other portal call
            self.bus.call("org.freedesktop.host.portal.Registry", "Register", "(sa{sv})",
                          (P.desktop_id(), {}))       # the portal knows only names it finds a desktop entry for
        except Exception:
            pass
        v = self.bus.var
        self._request("CreateSession", "(a{sv})",
                      lambda tok: ({"handle_token": v("s", tok), "session_handle_token": v("s", tok)},),
                      self._created)

    def _created(self, results):
        self.session = str(results.get("session_handle") or "")
        if not self.session:
            self.on_result(None)
            return
        for member in ("Activated", "Deactivated"):
            self._subs.append(self.bus.subscribe(IFACE, member, PATH,
                                                 lambda p, m=member: self._signal(m, p)))
        v = self.bus.var
        wanted = [(i, {"description": v("s", d), "preferred_trigger": v("s", t)})
                  for i, t, d, _a, _r in self.items]
        self._request("BindShortcuts", "(oa(sa{sv})sa{sv})",
                      lambda tok: (self.session, wanted, "", {"handle_token": v("s", tok)}),
                      self._bound)

    def _bound(self, results):
        got = {}
        for entry in results.get("shortcuts") or []:
            try:
                sid, opts = entry[0], entry[1]
            except (TypeError, IndexError):
                continue
            got[sid] = str((opts or {}).get("trigger_description") or "")
        if not got:                      # some desktops give no list back: take it as all given
            self.on_result([])
            return
        missing = [t for i, t, _d, _a, _r in self.items if not got.get(i)]
        self.on_result(missing)

    def _signal(self, member, params):
        if self._closed or len(params) < 2 or str(params[0]) != self.session:
            return
        sid = str(params[1])
        if sid not in self._by_id:
            return
        action, repeat = self._by_id[sid]
        if member == "Activated":
            self._release(sid)
            self._fire(action)
            if repeat:
                self._held[sid] = [None, REPEAT_MAX, self._target()]
                self._held[sid][0] = self.bus.timer(REPEAT_FIRST_MS, lambda: self._again(sid, action))
        else:
            self._release(sid)

    def _again(self, sid, action):
        h = self._held.get(sid)
        if not h or self._closed:
            return
        h[1] -= 1
        if h[1] < 0 or self._target() != h[2]:      # no Deactivated came: never a key stuck down
            self._held.pop(sid, None)
            return
        self._fire(action)
        h[0] = self.bus.timer(REPEAT_MS, lambda: self._again(sid, action))

    def _release(self, sid):
        h = self._held.pop(sid, None)
        if h and h[0] is not None:
            try:
                self.bus.cancel(h[0])
            except Exception:
                pass

    def _fire(self, action):
        try:
            self.on_action(action)
        except Exception as e:
            print("portal keys:", e, flush=True)

    def _end(self, done):
        for sid in list(self._held):
            self._release(sid)
        for s in self._subs:
            try:
                self.bus.unsubscribe(s)
            except Exception:
                pass
        self._subs = []
        if self.session:
            try:
                self.bus.call(SESSION, "Close", None, (), path=self.session)
            except Exception as e:
                print("portal keys: close:", e, flush=True)
            self.session = None
        done.set()
        try:
            self.bus.close()             # from its own thread: the loop ends, nobody joins
        except Exception:
            pass

    def stop(self) -> threading.Event:
        """Closes the session (the desktop lets the keys go) and the thread, on that thread:
        the caller does not wait. The event is set once the session is closed."""
        if self.bus is None or self._closed:
            if self.bus is None:
                self._stopped.set()
            return self._stopped
        self._closed = True
        self.bus.post(lambda: self._end(self._stopped))
        return self._stopped
