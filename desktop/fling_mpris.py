# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Linux: what plays on the TV in the desktop's own media controls (MPRIS, org.mpris.MediaPlayer2):
the player in the panel and on the lock screen of KDE and GNOME, the keyboard's play / next keys,
`playerctl`. Over Qt's own D-Bus, so nothing new is needed; no session bus, nothing happens.

FlingPort is on the bus only while something plays on the TV (and LINGER_MS after): an idle player
would take the keyboard's play key from the music on this computer. Off by default, as on Windows; on: "media_controls": true."""
from __future__ import annotations

import os
import time

from PyQt6.QtCore import QMetaType, QObject, QTimer, QVariant, pyqtClassInfo, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import QDBusAbstractAdaptor, QDBusConnection, QDBusMessage, QDBusObjectPath

import fling_platform as P

NAME = "org.mpris.MediaPlayer2.flingport"
PATH = "/org/mpris/MediaPlayer2"
ROOT = "org.mpris.MediaPlayer2"
PLAYER = ROOT + ".Player"
NO_TRACK = "/org/mpris/MediaPlayer2/TrackList/NoTrack"
LINGER_MS = 6000          # between two videos the TV says "nothing" for a moment: the player stays
JUMP_S = 3.0              # the TV's clock this far from ours: somebody moved the video


def _typed(value, kind) -> QVariant:
    """The value with exactly this D-Bus type: a length that fits 32 bits would go out as "i"."""
    v = QVariant(value)
    v.convert(QMetaType(kind.value))
    return v


def _us(seconds) -> int:
    return int(round((seconds or 0) * 1e6))


def look(F, s) -> dict | None:
    """What plays on the chosen TV, as the media controls want it; None: nothing."""
    st = s.status or {}
    if not s.device or st.get("state") not in ("PLAYING", "PAUSED", "BUFFERING"):
        return None
    m = s.media
    queue = m.count > 1 and m.phase in ("loading", "playing", "showing")
    known = F.tv_volume_known(s)
    level = 100 * int(known["level"]) / int(known["max"]) if known else s.volume
    length = st.get("duration") or 0
    return {"playing": not m.slide_paused if m.slideshow else st["state"] != "PAUSED",
            "title": (st.get("title") or "").strip() or F.tr("Сейчас на ТВ"),
            "artist": (st.get("subtitle") or "").strip(),
            "tv": F.TA.clean_name(s.device.get("name") or ""),
            "art": F.cover_url(st) or "",
            "id": st.get("content_id") or "",
            "length": length, "elapsed": st.get("elapsed"),
            "queue": queue,
            "skip": bool(queue or s.yt_live or s.remote_ready),
            "seek": bool(length and st.get("elapsed") is not None and not F.SV.is_sv(s.device)),
            "volume": max(0.0, min(1.0, (level or 0) / 100))}


@pyqtClassInfo("D-Bus Interface", ROOT)
class _Root(QDBusAbstractAdaptor):
    def __init__(self, c):
        super().__init__(c)
        self.c = c

    CanQuit = pyqtProperty(bool, lambda self: False)
    CanRaise = pyqtProperty(bool, lambda self: True)
    HasTrackList = pyqtProperty(bool, lambda self: False)
    Identity = pyqtProperty(str, lambda self: "FlingPort")
    DesktopEntry = pyqtProperty(str, lambda self: P.desktop_id())
    SupportedUriSchemes = pyqtProperty("QStringList", lambda self: [])
    SupportedMimeTypes = pyqtProperty("QStringList", lambda self: [])

    @pyqtSlot()
    def Raise(self):
        self.c.show()

    @pyqtSlot()
    def Quit(self):
        pass


@pyqtClassInfo("D-Bus Interface", PLAYER)
class _Player(QDBusAbstractAdaptor):
    Seeked = pyqtSignal("qlonglong")

    def __init__(self, c):
        super().__init__(c)
        self.c = c

    PlaybackStatus = pyqtProperty(str, lambda self: self.c.prop("PlaybackStatus"))
    Metadata = pyqtProperty("QVariantMap", lambda self: self.c.prop("Metadata"))
    CanGoNext = pyqtProperty(bool, lambda self: self.c.prop("CanGoNext"))
    CanGoPrevious = pyqtProperty(bool, lambda self: self.c.prop("CanGoPrevious"))
    CanPlay = pyqtProperty(bool, lambda self: self.c.prop("CanPlay"))
    CanPause = pyqtProperty(bool, lambda self: self.c.prop("CanPause"))
    CanSeek = pyqtProperty(bool, lambda self: self.c.prop("CanSeek"))
    CanControl = pyqtProperty(bool, lambda self: True)
    MinimumRate = pyqtProperty(float, lambda self: 1.0)
    MaximumRate = pyqtProperty(float, lambda self: 1.0)
    Position = pyqtProperty("qlonglong", lambda self: _us(self.c.position()))
    Rate = pyqtProperty(float, lambda self: 1.0, lambda self, v: None)
    Volume = pyqtProperty(float, lambda self: self.c.prop("Volume"), lambda self, v: self.c.set_volume(v))

    @pyqtSlot()
    def Next(self):
        self.c.skip("next")

    @pyqtSlot()
    def Previous(self):
        self.c.skip("prev")

    @pyqtSlot()
    def Play(self):
        self.c.play(True)

    @pyqtSlot()
    def Pause(self):
        self.c.play(False)

    @pyqtSlot()
    def PlayPause(self):
        self.c.play(None)

    @pyqtSlot()
    def Stop(self):
        if self.c.now:
            self.c.state.stop()

    @pyqtSlot("qlonglong")
    def Seek(self, offset):
        self.c.go_to(self.c.position() + offset / 1e6)

    @pyqtSlot(QDBusObjectPath, "qlonglong")
    def SetPosition(self, track, pos):
        # another track by now, or a place it doesn't have: ignored, as the specification asks
        if track.path() == self.c.track and 0 <= pos <= _us((self.c.now or {}).get("length")):
            self.c.go_to(pos / 1e6)

    @pyqtSlot(str)
    def OpenUri(self, uri):
        pass


class Controls(QObject):
    """The player on the bus. `sync` runs on every change of the state and sends only what differs."""

    def __init__(self, F, state, panel, bus: QDBusConnection, linger=LINGER_MS):
        super().__init__()
        self.F, self.state, self.panel, self.bus = F, state, panel, bus
        self.now: dict | None = None
        self.track, self._count = NO_TRACK, 0
        self._raw, self._at = None, (0.0, 0.0)         # the TV's last answer; (position, when) by our clock
        self._sent: dict = {}
        self.name = ""                                 # on the bus under it; "": not there
        self._gone = QTimer(self, singleShot=True, interval=linger)
        self._gone.timeout.connect(self._leave)
        self._root, self._player = _Root(self), _Player(self)
        bus.registerObject(PATH, self, QDBusConnection.RegisterOption.ExportAdaptors)
        state.changed.connect(self.sync)
        self.sync()

    # --- what others read
    def prop(self, name):
        return self._props()[name]

    def _props(self) -> dict:
        n = self.now or {}
        return {"PlaybackStatus": "Stopped" if not n else "Playing" if n["playing"] else "Paused",
                "Metadata": self._metadata(),
                "CanGoNext": bool(n.get("skip")), "CanGoPrevious": bool(n.get("skip")),
                "CanPlay": bool(n), "CanPause": bool(n), "CanSeek": bool(n.get("seek")),
                "Volume": float(n.get("volume", 0.0))}

    def _metadata(self) -> dict:
        n = self.now
        if not n:
            return {"mpris:trackid": QVariant(QDBusObjectPath(NO_TRACK))}
        d = {"mpris:trackid": QVariant(QDBusObjectPath(self.track)), "xesam:title": n["title"]}
        if n["length"]:
            d["mpris:length"] = _typed(_us(n["length"]), QMetaType.Type.LongLong)
        if n["artist"]:
            d["xesam:artist"] = _typed([n["artist"]], QMetaType.Type.QStringList)
        if n["tv"]:
            d["xesam:album"] = n["tv"]                 # the line under the artist: which TV it is
        if n["art"]:
            d["mpris:artUrl"] = n["art"]
        return d

    def position(self) -> float:
        n = self.now
        if not n:
            return 0.0
        pos, at = self._at
        if n["playing"]:
            pos += time.monotonic() - at
        return max(0.0, min(pos, n["length"]) if n["length"] else pos)

    # --- what the TV does
    def sync(self):
        s = self.state
        new = look(self.F, s) if s.conf.get("media_controls") is True else None
        if new is None:
            if self.now is None:
                return
            if s.conf.get("media_controls") is not True:
                self._leave()
            elif not self._gone.isActive():
                self._gone.start()
            return
        self._gone.stop()
        old, jumped = self.now, False
        was = self.position()
        # the same video: its id may come a moment after its title, or the other way round
        same = old is not None and (new["title"] == old["title"] or bool(new["id"]) and new["id"] == old["id"])
        self.now = new
        if not same:
            self._count += 1
            self.track = f"/app/fling/track/{self._count}"
            self._raw, self._at = new["elapsed"], (new["elapsed"] or 0.0, time.monotonic())
        elif new["elapsed"] != self._raw:              # a fresh answer; an old one repeated tells nothing
            self._raw, self._at = new["elapsed"], (new["elapsed"] or 0.0, time.monotonic())
            jumped = abs(self.position() - was) > JUMP_S
        elif new["playing"] != old["playing"]:
            self._at = (was, time.monotonic())
        self._send()
        if jumped:
            self._player.Seeked.emit(_us(self.position()))

    def _key(self) -> dict:
        """What the properties are made of, comparable (QVariants are not)."""
        n = {k: v for k, v in (self.now or {}).items() if k not in ("elapsed", "id", "queue")}
        n["volume"] = round(n.get("volume", 0.0), 2)
        return dict(n, track=self.track)

    def _send(self):
        key, old = self._key(), self._sent
        if key == old and self.name:
            return
        self._sent = key
        if not self.name:                              # comes to the bus: whoever sees it asks for everything
            for name in (NAME, f"{NAME}.instance{os.getpid()}"):       # a second FlingPort (another profile)
                if self.bus.registerService(name):
                    self.name = name
                    return
            return
        diff = {k for k in key if key[k] != old.get(k)}
        props, out = self._props(), {}
        for parts, names in (({"playing"}, ("PlaybackStatus",)), ({"volume"}, ("Volume",)),
                             ({"title", "artist", "tv", "art", "length", "track"}, ("Metadata",)),
                             ({"skip"}, ("CanGoNext", "CanGoPrevious")), ({"seek"}, ("CanSeek",))):
            if diff & parts:
                out.update((k, props[k]) for k in names)
        m = QDBusMessage.createSignal(PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged")
        m.setArguments([PLAYER, out, _typed([], QMetaType.Type.QStringList)])
        self.bus.send(m)

    def _leave(self):
        self._gone.stop()
        self.now, self._raw, self._sent = None, None, {}
        self.track = NO_TRACK
        if self.name:
            self.bus.unregisterService(self.name)
            self.name = ""

    def close(self):
        self._leave()
        self.bus.unregisterObject(PATH)

    # --- what others ask for
    def show(self):
        self.panel.show_panel()

    def play(self, want: bool | None):
        n = self.now
        if n and (want is None or want != n["playing"]):
            self.state.toggle_play()

    def skip(self, way: str):
        n = self.now
        if not n or not n["skip"]:
            return
        if n["queue"]:
            getattr(self.state.media, way)()
        else:
            self.F.R.controller(self.state).hotkey(way)          # YouTube's queue, else the TV's own key

    def go_to(self, pos: float):
        n = self.now
        if not n or not n["seek"]:
            return
        was = self.position()
        pos = max(0.0, min(pos, n["length"] - 1))
        by = int(round(pos - was))
        if not by:
            return
        self._at = (pos, time.monotonic())
        self.state.seek(by)
        self._player.Seeked.emit(_us(pos))

    def set_volume(self, v: float):
        if self.now and v == v:                        # v != v: NaN. The desktop's slider: a move from what it shows
            self.F.set_loudness(self.state, round(100 * max(0.0, min(1.0, v))), self.F.told_loudness(self.state))


def attach(F, state, panel) -> Controls | None:
    """On the session bus, or None: there is none (Qt would start one of its own through dbus-launch)."""
    if not (os.environ.get("DBUS_SESSION_BUS_ADDRESS") or os.path.exists(f"/run/user/{os.getuid()}/bus")):
        return None
    bus = QDBusConnection.connectToBus(QDBusConnection.BusType.SessionBus, "fling-mpris")
    if not bus.isConnected():
        print("media controls:", bus.lastError().message(), flush=True)
        return None
    return Controls(F, state, panel, bus)
