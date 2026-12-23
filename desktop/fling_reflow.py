# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""A page that fits its width: rows whose words no longer fit side by side stand one under another,
grids lose columns, a segmented control stands up. Which ones is worked out from the page itself,
in every language and at every size, so a page needs no list of its rows and never scrolls sideways.

`fit(layout, room)` is called for the page on each change of width (fling_settings.SettingsScroll);
wide enough again, everything stands as it was built.
"""
from __future__ import annotations

from PyQt6.QtWidgets import QAbstractButton, QBoxLayout, QGridLayout, QScrollArea, QSizePolicy

Dir = QBoxLayout.Direction
F = None                 # the fling_app module (Segmented)


def fit(lay, room: int, kept: dict) -> None:
    """`room`: the width inside the layout's margins. `kept`: how rows and grids were built (the
    caller keeps it as long as the page lives)."""
    items = [lay.itemAt(i) for i in range(lay.count())]
    for it in items:
        w, inner = it.widget(), it.layout()
        if w is not None and w.isHidden():
            continue
        if w is not None and isinstance(w, F.Segmented):
            w.stand(w.wide() > room)
            continue
        if isinstance(w, QAbstractButton):       # its icon and word are one thing
            continue
        if isinstance(w, QScrollArea) and w.widget() is not None and w.widget().layout() is not None:
            fit(w.widget().layout(), room - w.verticalScrollBar().sizeHint().width(), kept)
            continue
        inner = inner or (w.layout() if w is not None else None)
        if inner is None or not isinstance(inner, (QBoxLayout, QGridLayout)):
            continue
        m = inner.contentsMargins()
        fit(inner, room - m.left() - m.right(), kept)
        if w is not None:
            inner.activate()
    if isinstance(lay, QBoxLayout):
        if lay not in kept:
            kept[lay] = lay.direction()
        if kept[lay] in (Dir.LeftToRight, Dir.RightToLeft):
            live = [it for it in items if not it.isEmpty() or it.spacerItem() is not None]
            need = sum(it.minimumSize().width() for it in live) + max(0, lay.spacing()) * (len(live) - 1)
            want = Dir.TopToBottom if need > room else kept[lay]
            if lay.direction() != want:
                lay.setDirection(want)
    elif isinstance(lay, QGridLayout):
        _fit_grid(lay, room, kept)


def _width(w) -> int:
    ignored = w.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Ignored
    return max(w.minimumWidth(), w.minimumSizeHint().width()) if ignored or w.minimumWidth() == 0 else w.minimumWidth()


def _fit_grid(grid, room: int, kept: dict) -> None:
    if grid not in kept:
        cells = []
        for i in range(grid.count()):
            r, c, rs, cs = grid.getItemPosition(i)
            it = grid.itemAt(i)
            if it.widget() is None or rs != 1:
                cells = None                     # not a plain table: left as it is
                break
            cells.append((r, c, it.widget(), it.alignment(), cs))
        if cells:
            cells.sort(key=lambda x: x[:2])
        n = max((c for _r, c, *_ in cells), default=0) + 1 if cells else 0
        if any(x[4] not in (1, n) for x in cells or ()):
            cells = None                         # only a cell across the whole row besides the plain ones
        kept[grid] = (cells, n, [grid.columnStretch(c) for c in range(grid.columnCount())])
        grid.setProperty("cols", n)
    cells, n, stretch = kept[grid]
    if not cells or n < 2:
        return
    gap = max(0, grid.horizontalSpacing())

    def need(k):                                 # each column as wide as its widest cell
        cols, i = [0] * k, 0
        for _r, _c, w, _al, span in cells:
            if span == 1:
                cols[i % k] = max(cols[i % k], _width(w))
                i += 1
        return sum(cols) + gap * (k - 1)
    k = next((k for k in range(n, 1, -1) if need(k) <= room), 1)
    if k == grid.property("cols"):
        return
    grid.setProperty("cols", k)
    at = 0
    for r, c, w, al, span in cells:
        if k == n:
            grid.addWidget(w, r, c, 1, span, al)
            continue
        at = -(-at // k) * k if span > 1 else at          # across the row: from its start
        grid.addWidget(w, *divmod(at, k), 1, k if span > 1 else 1, al)
        at += k if span > 1 else 1
    for c, s in enumerate(stretch):
        grid.setColumnStretch(c, s if c < k or c >= n else 0)
