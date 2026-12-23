# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Someone else's words stay words. Tooltips, questions and labels take rich text by themselves (Qt's AutoText),
and rich text opens files: a video called `<img src=//host/share/x>` made Windows send the user's login hash to
that host as soon as its tooltip came up. Titles come from any page and from any device on the Wi-Fi.

FlingPort has no rich tooltip and no rich question, so there every markup is shown as it is written. A label
may hold the program's own links and fonts: only markup that opens a file is refused. guard() goes before
anything keeps Qt's setters under a name of its own (fling_app: _SET_TIP, _LABEL_SET)."""
import re

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QMessageBox, QWidget

_OPENS = re.compile(r"<\s*(?:img|link|style)\b|\bbackground\b|\burl\s*\(|@import", re.I)
_done = False


def words(text: str) -> str:
    """`text` for a setter that may read it as rich text: the same words, no markup."""
    if text and "<" in text and Qt.mightBeRichText(text):
        return Qt.convertFromPlainText(text, Qt.WhiteSpaceMode.WhiteSpaceNormal)
    return text


def guard() -> None:
    global _done
    if _done:
        return
    _done = True

    def wrap(cls, name, clean):
        orig = getattr(cls, name)

        def f(self, text, *a):
            return orig(self, clean(self, text) if isinstance(text, str) else text, *a)
        f.__name__ = name
        setattr(cls, name, f)

    def on_label(lbl, text):
        if "<" in text and _OPENS.search(text) and lbl.textFormat() != Qt.TextFormat.PlainText:
            return words(text)
        return text

    wrap(QWidget, "setToolTip", lambda w, t: words(t))
    wrap(QMessageBox, "setText", lambda w, t: words(t))
    wrap(QMessageBox, "setInformativeText", lambda w, t: words(t))
    wrap(QLabel, "setText", on_label)
