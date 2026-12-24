# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The panel's quiet offers: one at a time, and never beside something the panel needs an answer to.

Each time the panel opens, one offer has its turn: the first in ORDER that is due. The others wait for a later
opening, also when that one is answered at once. If none was due, the first to become due gets the turn (the ADB link
takes a few seconds). A new version and other news aren't here: they are messages, with nothing to answer."""
from __future__ import annotations

F = None                        # the fling_app module, set by it

# The one place that says who goes first: the first-run guide, "Turn on Wireless debugging on the TV?",
# "Keep this TV reachable while it sleeps?", Fling Agent, the browser extension.
ORDER = ("tour", "wireless", "keep", "agent", "extension")


class Turn:
    def __init__(self, panel):
        self.panel, self.state = panel, panel.state
        self.now = None                                      # whose turn it is until the panel opens again

    def opening(self, wireless=True) -> None:
        """Before the panel's rows are laid out. `wireless`: the questions about the TV can stand in this window."""
        self.now = None
        asks = {"wireless": self.panel.wifi_ask, "keep": self.panel.keep_ask}
        for ask in asks.values():
            ask.opening() if wireless else ask.closed()
        self.sync()
        for name, ask in asks.items():
            if self.now != name:
                ask.closed()

    def sync(self) -> None:
        if self._tour():                                     # its card stands beside the panel until it ends
            self.now = "tour"
        elif self.now is None and not self.needed():
            self.now = next((k for k in ORDER if self.due(k)), None)

    def shows(self, name: str) -> bool:
        return self.now == name and self.due(name) and not self.needed()

    def needed(self) -> bool:
        """The panel asks for something itself: to pair, a code, another TV, the link with YouTube."""
        s, p = self.state, self.panel
        # a Chromecast has nothing to pair: that row only turns it on, and stands there always
        pair = p._pair_row()[0] and s.device_kind(s.device) != "chromecast"
        return bool(s.tv_pairing != "idle" or s.bt_setup or pair or s.suggest and s.device
                    or s.panel == "casting" and (p._yt_ask() or s.yt_pairing in ("entry", "linking")))

    def due(self, name: str) -> bool:
        return getattr(self, "_" + name)()

    def _tour(self) -> bool:
        return F.fling_welcome.tour_pending(self.state.conf)

    def _wireless(self) -> bool:
        return self.panel.wifi_ask.due()

    def _keep(self) -> bool:
        return self.panel.keep_ask.due()

    def _agent(self) -> bool:
        s = self.state
        return bool(s.panel != "setup" and not F.MINI.on(s) and F.R.apps_shown(s) and F.AUI.WA.offer_due(s))

    def _extension(self) -> bool:
        s = self.state
        # its line stands in the Browser card, after the first thing sent (fling_deck.offers_tabs)
        return not (F.P.IS_MAC or s.tab or F.MINI.on(s) or not F.DK.offers_tabs(s)
                    or any(s.conf.get(k) for k in ("ext_seen", "ext_no", "hide_tabs")))
