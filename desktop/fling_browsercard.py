# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The "Browser" card: the browsers' keys and the clipboard in one row, below them the open tab and
"send", a file for the TV. It is a card like the mini apps (moved, folded, hidden, added again:
fling_widgetui.Card) but FlingPort draws it itself: no package, no web page. Where it stands is kept
beside the mini apps' list (fling_widgets.Library `drawn`), which an older FlingPort reads as before.

A tab comes from FlingPort's extension (/v1/tab → State.browser_tabs) or, for Firefox, from its own
session file. Whose tab is sent: the browser used last, or the one whose key was pressed, until the
card is out of sight. The clipboard is read on its key and at no other time."""
from __future__ import annotations

import os
import shutil
import time

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

import fling_deck as DK
import fling_tiles as TL

F = None          # the fling_app module (bind)

NAME = "MMM-FlingPortBrowser"
CHROMIUM = ("Chrome", "Edge")          # the ones the extension is loaded into for the person
FIREFOX_S = 5                          # Firefox's file is read again no sooner than this

EN = [
    ("Браузер", "Browser"), ("Буфер", "Clipboard"),
    ("Вкладка браузера, скопированная ссылка или файл — на ТВ", "A browser tab, a copied link or a file to the TV"),
    ("Вкладка {b}", "The {b} tab"),
]


def bind(mod) -> None:
    global F
    if F is not None:
        return
    F = mod
    have = {ru for ru, _ in mod.EN_PHRASES}
    mod.EN_PHRASES.extend(p for p in EN if p[0] not in have)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


# ---------------------------------------------------------------- the browsers

_looked: dict = {}                     # what the disk said, for a minute: the card asks at every refresh


def _lately(key, look):
    at, got = _looked.get(key, (-1e9, None))
    if time.monotonic() - at > 60:
        got = look()
        _looked[key] = time.monotonic(), got
    return got


def exe_of(browser: str) -> tuple[str, str] | None:
    """(its program, its extensions page); None: it isn't on this computer."""
    return _lately((browser, os.environ.get("LOCALAPPDATA")), lambda: _find(browser))


def _find(browser: str) -> tuple[str, str] | None:
    P = F.P
    if P.IS_LINUX:
        names = {"Chrome": ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser"),
                 "Edge": ("microsoft-edge-stable", "microsoft-edge")}.get(browser, ())
        exe = next((p for p in map(shutil.which, names) if p), None)
        return (exe, "chrome://extensions") if exe else None
    rel, page = {"Chrome": (r"Google\Chrome\Application\chrome.exe", "chrome://extensions"),
                 "Edge": (r"Microsoft\Edge\Application\msedge.exe", "edge://extensions")}.get(browser, ("", ""))
    for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        p = os.path.join(os.environ.get(k, ""), rel)
        if rel and os.environ.get(k) and os.path.isfile(p):
            return p, page
    return None


def browsers(s) -> list[str]:
    """Those that are here, then any other whose extension has told of a tab."""
    here = [b for b in CHROMIUM if exe_of(b)] + (["Firefox"] if _lately(F.P.firefox_session_files, lambda: bool(F.P.firefox_session_files())) else [])
    return here + sorted(b for b in s.browser_tabs if b not in here)


def reported(s, browser: str) -> dict | None:
    """The tab its extension told of, while that is still true."""
    t = s.browser_tabs.get(browser)
    return t if t and time.monotonic() - t.get("at", 0) < F.BROWSER_TAB_TTL else None


def tab_of(s, browser: str) -> dict | None:
    """Its open tab now. May read a file: not on the Qt thread."""
    t = reported(s, browser)
    if t is None and browser == "Firefox":
        try:
            t = F.read_firefox_tab()
        except Exception:                               # half written, or none
            t = None
    return t


# ---------------------------------------------------------------- the card's inside

class Body(QWidget):
    """`panel` keeps it and has its rows under their old names (i_cast, i_clip, i_open…)."""

    def __init__(self, state, panel):
        super().__init__(panel)
        self.hide()
        self.s, self.panel = state, panel
        self.pick = None                                # whose key was pressed
        self.got = None                                 # Firefox's tab, read for the pick
        self._read_at = -1e9
        self.keys: dict[str, TL.Tile] = {}
        T, pad = F.T, 6                                  # the card has 8 px of its own
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)

        self.row, self.flow = DK._row(6)
        self.flow.setContentsMargins(4, 2, 4, 4)
        self.b_clip = TL.Tile("clipboard", F.tr("Буфер"), state.cast_clipboard, tone="quiet", row=True)
        self.b_clip.setAccessibleName(F.tr("Отправить скопированную ссылку"))
        self.b_clip.setToolTip(F.tr("Отправить скопированную ссылку"))
        self.flow.addWidget(self.b_clip)
        v.addWidget(self.row)

        self.art = F.Artwork(108, on_refresh=panel._refresh_now, on_click=panel._open_screen)
        self.art.click_ok = state.adb_ok
        self.art_box = F.padded(self.art, 4, 4, 4, 0)
        v.addWidget(self.art_box)
        self.tab_box = QWidget()
        b = QVBoxLayout(self.tab_box); b.setContentsMargins(pad, 4, pad, 4); b.setSpacing(3)
        self.title = F.plain(F.label("", 12.5, weight=QFont.Weight.DemiBold, wrap=True))
        self.host = F.plain(F.label("", 11, T.fg_a(0.55)))
        self.kind = F.label("", 11, T.green)
        b.addWidget(self.title)
        self.host_row = QWidget()
        h = QHBoxLayout(self.host_row); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(4)
        h.addWidget(self.host); h.addWidget(F.label("·", 11, T.fg_a(0.55))); h.addWidget(self.kind); h.addStretch(1)
        b.addWidget(self.host_row)
        v.addWidget(self.tab_box)
        self.send = F.MenuRow("Отправить эту вкладку", icon="play_on_tv", shortcut=F.SHORTCUT_LABEL, accented=True,
                              on=self.send_tab)
        self.send.layout().setContentsMargins(pad, 3, pad, 3)
        v.addWidget(self.send)
        self.why = F.label("", 11, T.fg_a(0.6), wrap=True)
        self.why_box = F.padded(self.why, pad, 0, pad, 6)
        v.addWidget(self.why_box)
        self.open = F.M.OpenRow(state, panel)           # files, folders, slideshow, recent casts
        self.open.row.layout().setContentsMargins(pad, 3, pad, 3)
        v.addWidget(self.open)
        # an offer, not what one comes here for: last, one quiet line
        self.ext = QWidget()
        h = QHBoxLayout(self.ext); h.setContentsMargins(pad, 2, 0, 0); h.setSpacing(6)
        what = F.OneLine(11.5, T.fg_a(0.7))
        what.setText("Расширение браузера")
        self.ext.setToolTip("Необязательно: только чтобы отправлять вкладки на ТВ")
        self.ext_add = F.small_button("Установить", lambda: F.install_extension(panel, state, self.pick))
        self.ext_no = F.IconBtn("close", "Не показывать", self._no_ext)
        h.addWidget(what, 1); h.addWidget(self.ext_add); h.addWidget(self.ext_no)
        v.addWidget(self.ext)

    # --- whose tab
    def choose(self, browser: str):
        self.pick, self.got, self._read_at = browser, None, -1e9
        self.panel.sync()

    def tab(self) -> dict | None:
        if self.pick is None:
            return self.s.tab
        return reported(self.s, self.pick) or (self.got if self.pick == "Firefox" else None)

    def _read(self):
        """Firefox was asked for: its file, away from the Qt thread and not at every repaint."""
        if self.pick != "Firefox" or not self.isVisible() or time.monotonic() - self._read_at < FIREFOX_S:
            return
        self._read_at = time.monotonic()

        def done(tab, _err):
            if self.pick == "Firefox" and tab != self.got:
                self.got = tab
                self.panel.sync()
        self.s.bg(lambda: tab_of(self.s, "Firefox"), done)

    def send_tab(self):
        self.s.cast_tab(browser=self.pick)

    def hideEvent(self, e):
        super().hideEvent(e)
        self.pick = self.got = None                     # next time: the browser used last

    def _no_ext(self):
        if self.pick is not None:                       # the line it asked for by pressing the browser's key
            self.pick = None
        self.panel._no_ext()

    # --- the rows
    def _row(self, names: list[str], on: str | None):
        if list(self.keys) != names:
            had = next((b for b, t in self.keys.items() if t.hasFocus()), None)
            self.flow.removeWidget(self.b_clip)
            DK._empty(self.flow)
            self.keys = {}
            for n in names:
                t = self.keys[n] = TL.Tile("globe", n, lambda n=n: self.choose(n), tone="quiet", row=True)
                t.setFocusPolicy(Qt.FocusPolicy.TabFocus)
                self.flow.addWidget(t)
                t.show()
            self.flow.addWidget(self.b_clip)
            if had in self.keys:
                self.keys[had].setFocus(Qt.FocusReason.TabFocusReason)
        for n, t in self.keys.items():
            tone = "tonal" if n == on else "quiet"
            if t.tone != tone:
                t.tone = tone
                t.update()
            t.setAccessibleName(F.trf("Вкладка {b}", b=n))
            t.setToolTip(t.accessibleName())             # as the key beside them ("Send the copied link") has one
            t.setAccessibleDescription(F.tr("Выбрано") if n == on else "")

    def sync(self):
        s = self.s
        tabs = not s.conf.get("hide_tabs")
        self._read()
        tab = self.tab() if tabs else None
        self._row(browsers(s) if tabs else [], self.pick or (tab or {}).get("browser"))
        url = tab["url"] if tab else None
        yid = F.youtube_id(url) if url else None
        self.art_box.setVisible(bool(yid))
        self.art.set_url(f"https://img.youtube.com/vi/{yid}/hqdefault.jpg" if yid else None)
        silent = not tab and not s.conf.get("ext_seen") and not F.P.IS_MAC      # no extension has ever talked to us
        asked = self.pick in CHROMIUM and self.pick not in s.browser_tabs       # its key was pressed, and nothing came
        self.tab_box.setVisible(tabs and (bool(self.pick) or not silent))
        if tab and tab.get("title"):
            F.set_verbatim(self.title, tab["title"])
        else:
            self.title.setText(url or "Нет открытой страницы")
        self.host.setText(F.host_of(url))
        self.host_row.setVisible(bool(tab))
        kind, reason = F.classify(url)
        if reason is None and s.device and F.SV.is_sv(s.device):
            reason = s.sv.no_link(kind)
        ok = reason is None
        self.kind.setText(reason or ("можно попробовать" if kind == "maybe" else "можно отправить"))
        self.kind.setStyleSheet(f"color:{F.Theme.css(F.T.green if ok and kind != 'maybe' else F.T.fg_a(0.7))}")
        self.send.setVisible(bool(tab) and not s.conf.get("compact"))      # there the small view has its own
        self.send.setText("Отправляю…" if s.cast_in_flight else "Отправить эту вкладку")
        self.send.set_accented(ok)
        self.send.setEnabled(ok and not s.cast_in_flight)
        why = "" if not tab or ok else reason
        self.why.setText(why)
        self.why_box.setVisible(bool(why))
        DK.offers_tabs(s)                               # something is being sent: remembered, whoever's turn it is
        self.ext.setVisible(tabs and (asked or silent and not self.pick and self.panel.offers.shows("extension")))
        self.open.sync()
