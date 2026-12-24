# SPDX-License-Identifier: MIT
"""The pinned remote: the panel's d-pad, volume, power and app tiles in a small window of
their own that stays where the user puts it. Saved in fling.json as "pinned"."""
from __future__ import annotations

import math

from PyQt6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLayout, QToolButton, QVBoxLayout, QWidget

F = None          # the fling_app module (bind)

MIN_W, MIN_H = 190, 250
TILE_K = 1.5      # an app tile grows this much at most: its name stays the same size
EDGE = 6          # the resize band along the window's edges
HEAD_H = 30

EN = [
    ("Закрепить пульт", "Pin the remote"),
    ("Открепить пульт", "Unpin the remote"),
    ("Поверх окон", "Always on top"),
]


def bind(mod) -> None:
    global F
    if F is not None:
        return
    F = mod
    mod.EN_PHRASES.extend(EN)
    mod.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


# Geometry: pure functions, rects are (x, y, w, h) tuples
def pin_conf(conf: dict) -> dict:
    """conf["pinned"] with every field checked; missing or bad ones are None / False."""
    p = conf.get("pinned")
    p = p if isinstance(p, dict) else {}
    num = lambda v: int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None
    return {"x": num(p.get("x")), "y": num(p.get("y")), "w": num(p.get("w")), "h": num(p.get("h")),
            "top": p.get("top") is True, "on": p.get("on") is True}


def clamp_geometry(p: dict, screens: list, size: tuple) -> tuple | None:
    """The saved window rect, kept whole on the visible screens. `screens`: available rects,
    the primary first; `size`: the default (w, h). None when no position was saved."""
    if not screens:
        return None
    w = p.get("w") or size[0]
    h = p.get("h") or size[1]
    if p.get("x") is None or p.get("y") is None:
        return None
    x, y = p["x"], p["y"]

    def overlap(s):
        ox = min(x + w, s[0] + s[2]) - max(x, s[0])
        oy = min(y + h, s[1] + s[3]) - max(y, s[1])
        return max(ox, 0) * max(oy, 0)

    best = max(screens, key=overlap)
    if overlap(best) == 0:
        best = screens[0]                    # its screen is gone: onto the primary one
    sx, sy, sw, sh = best
    w = max(MIN_W, min(w, sw))
    h = max(MIN_H, min(h, sh))
    x = max(sx, min(x, sx + sw - w))
    y = max(sy, min(y, sy + sh - h))
    return x, y, w, h


def _screens() -> list:
    pri = QGuiApplication.primaryScreen()
    out = []
    for s in [pri] + [s for s in QGuiApplication.screens() if s is not pri]:
        if s is not None:
            g = s.availableGeometry()
            out.append((g.x(), g.y(), g.width(), g.height()))
    return out


class PinnedRemote(QWidget):
    """Frameless, moved by its header, resized by its edges; the keys scale with the size."""

    def __init__(self, state):
        T = F.T
        self.state = state
        self.conf = pin_conf(state.conf)
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint
        if self.conf["top"]:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.setWindowTitle("FlingPort")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.translucent = F.P.translucent_ok(state.conf)
        if self.translucent:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._drag = None
        root = QVBoxLayout(self)
        root.setContentsMargins(EDGE - 1, 2, EDGE - 1, EDGE)
        root.setSpacing(0)
        root.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)    # the window sets the size, not the keys

        self.head = QWidget()
        self.head.setFixedHeight(HEAD_H)
        self.head.setCursor(Qt.CursorShape.SizeAllCursor)
        hl = QHBoxLayout(self.head); hl.setContentsMargins(8, 2, 4, 0); hl.setSpacing(4)
        k = lambda n: F.VK.key(state, F.KEY[n])
        self.power = F.PowerKey(size=24, on=k("power"))          # red, as on the panel
        hl.addWidget(self.power)
        hl.addStretch(1)
        css = (f"QToolButton{{border:none;border-radius:6px;padding:2px}}"
               f"QToolButton:hover{{background:{F.Theme.css(T.acc_a(0.2))}}}"
               f"QToolButton:checked{{background:{F.Theme.css(T.acc_a(0.28))}}}")
        self.top = QToolButton()
        self.top.setCheckable(True)
        self.top.setChecked(self.conf["top"])
        self.top.setIcon(F.glyph("ontop", 15, T.fg_a(0.6))); self.top.setIconSize(QSize(15, 15))
        self.top.setToolTip("Поверх окон")
        self.top.toggled.connect(self._set_top)
        self.clip = QToolButton()
        self.clip.setIcon(F.glyph("clip", 15, T.accent)); self.clip.setIconSize(QSize(15, 15))
        self.clip.setToolTip("Открепить пульт")
        self.clip.clicked.connect(self.unpin)
        for b in (self.top, self.clip):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setStyleSheet(css)
            hl.addWidget(b)
        root.addWidget(self.head)

        self.body = QWidget()
        v = QVBoxLayout(self.body); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        self.pad, self._dpad = F.build_dpad(k)
        v.addStretch(1)
        v.addWidget(self.pad)
        self.vol_keys = QWidget()
        vk = QHBoxLayout(self.vol_keys); vk.setContentsMargins(12, 6, 12, 4); vk.setSpacing(10)
        vk.addStretch(1)
        self._vkeys = []
        for g, tip, name, rep in (("spk_minus", "Громкость −  (− / [)", "vol_down", True),
                                  ("spk_slash", "Без звука  (M)", "mute", False),
                                  ("spk_plus", "Громкость +  (+ / ])", "vol_up", True)):
            b = F.KeyButton(g, size=30, on=None if rep else k(name))
            if rep:
                b.setAutoRepeat(True); b.setAutoRepeatDelay(350); b.setAutoRepeatInterval(110)
                b.hold = F.VK.Hold(state, b, F.KEY[name])
            b.setToolTip(tip)
            vk.addWidget(b)
            if name == "mute":
                self.b_mute, self._mute_tip = b, tip
            self._vkeys.append(b)
        vk.addStretch(1)
        v.addWidget(self.vol_keys)
        self.vol = F.VolumeRow(state)
        self.vol.slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)    # the arrows go to the TV
        self.vol.layout().setContentsMargins(14, 4, 14, 4)
        v.addWidget(self.vol)
        self.grid = F.R.AppGrid(state, self)
        self.grid.layout().setContentsMargins(12, 6, 12, 4)
        v.addWidget(self.grid)
        v.addStretch(1)
        root.addWidget(self.body, 1)

        self._k = None
        self._fit = self._measure()
        self._save_t = QTimer(self, singleShot=True, interval=500)
        self._save_t.timeout.connect(self._save)
        QApplication.instance().installEventFilter(self)
        state.changed.connect(self.sync)
        self.sync()

    # --- the size: keys scale with the window
    def _keys(self):
        return [b for b in self.pad.findChildren(F.KeyButton) if not isinstance(b.parent(), F.DPadRing)] + self._vkeys

    def _set_scale(self, k):
        for b in self._keys():
            b.set_scale(k)
        for ring in self.pad.findChildren(F.DPadRing):
            ring.set_scale(k)

    def _measure(self):
        """Width and height of the pad and of the volume keys as a * k + b, from k = 1 and k = 2."""
        out = {}
        for k in (1.0, 2.0):
            self._set_scale(k)
            for w in (self.pad, self.vol_keys):
                _invalidate(w.layout())             # a row inside keeps the size it had at the last k
                out.setdefault(w, []).append((w.sizeHint().width(), w.sizeHint().height()))
        lin = lambda v1, v2: (v2 - v1, 2 * v1 - v2)
        return {w: (lin(a[0], b[0]), lin(a[1], b[1])) for w, (a, b) in out.items()}

    def _per_row(self, w):
        """Tiles in a row: 74 px each at least, and fewer while a name would be cut (two at least)."""
        room = w - 2 * EDGE - 24
        n = max(2, min(6, room // 74))
        fm = QFontMetrics(F.font(10.5, QFont.Weight.DemiBold))
        need = max((fm.horizontalAdvance(c.name) + (32 if c.has_icon else 12) for c in self.grid.chips), default=0)
        while n > 2 and (room - 4 * (n - 1)) / n < need:
            n -= 1
        return n

    def _rescale(self):
        w, h = self.width(), self.height()
        per = self._per_row(w)
        n = len(self.grid.chips) + (1 if self.grid.plus is not None and not self.grid.plus.isHidden() else 0)
        rows = max(1, math.ceil(n / per)) if self.grid.isVisibleTo(self) else 0
        parts = [self.pad] + ([self.vol_keys] if self.vol_keys.isVisibleTo(self) else [])
        aw = max(self._fit[x][0][0] for x in parts); bw = max(self._fit[x][0][1] for x in parts)
        ah = sum(self._fit[x][1][0] for x in parts); bh = sum(self._fit[x][1][1] for x in parts)
        vol = self.vol.sizeHint().height() if self.vol.isVisibleTo(self) else 0
        fixed = HEAD_H + EDGE + 2 + vol + bh + rows * 4 + 10 + (self._lines() if rows else 0)
        least = max(MIN_H, math.ceil(fixed + 0.6 * ah + rows * 20))    # the smallest keys still whole
        if least != self.minimumHeight():
            self.setMinimumSize(MIN_W, least)
        free = h - fixed
        kh = free / max(1, ah + rows * 24)
        if kh > TILE_K:                                     # the tiles stop growing: the keys take the rest
            kh = (free - rows * 24 * TILE_K) / max(1, ah)
        kw = (w - 2 * EDGE - bw) / max(1, aw)
        k = round(max(0.6, min(2.4, kh, kw)), 2)
        if k != self._k:
            self._k = k
            self._set_scale(k)
        self.grid.set_layout(per, max(20, round(24 * min(k, TILE_K))))

    def _lines(self) -> int:
        """The height of the lines under the tiles (the helper's question, "drag a tile")."""
        g = self.grid
        return sum(x.sizeHint().height() + g.layout().spacing() for x in (g.bar, g.ask) if not x.isHidden())

    def default_size(self):
        (aw, bw), (ah, bh) = self._fit[self.pad]
        (_, _), (vh, vb) = self._fit[self.vol_keys]
        w = aw + bw + 2 * EDGE + 16
        rows = max(1, math.ceil((len(self.grid.chips) + 1) / self._per_row(w)))
        return int(w), int(HEAD_H + EDGE + 2 + ah + bh + vh + vb + rows * 28 + 24 + self._lines())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._rescale()
        self._save_t.start()

    def showEvent(self, e):
        super().showEvent(e)
        self.state.tva.watch(self)               # the level here is kept fresh while the panel is closed

    def moveEvent(self, e):
        super().moveEvent(e)
        self._save_t.start()

    def sync(self):
        s = self.state
        ready = s.remote_ready
        sv = F.SV.is_sv(s.device)
        bt_only = ready and not s.tv_paired and not s.adb_ok() and not sv
        self.grid.setVisible(not bt_only)
        if self.isVisible():
            self.grid.sync()
        tv_vol = F.tv_volume_known(s) is not None or F.volume_asked(s)
        if self.isVisible() and tv_vol == self.vol.isHidden():
            QTimer.singleShot(0, self._rescale)              # the slider is lower than the keys
        self.vol.setVisible(tv_vol)
        self.vol_keys.setVisible(not tv_vol)
        if tv_vol:
            self.vol.sync()
        else:
            F.VK.dress(self.b_mute, s, self._mute_tip)
        self.body.setEnabled(bool(ready))
        self.power.setEnabled(bool(ready))
        self.power.setToolTip({True: "Выключить", False: "Включить"}.get(s.tv_on, "Питание")
                              if s.tv_paired else "Питание")

    # --- what AppGrid asks of its panel
    def place(self):
        QTimer.singleShot(0, self._rescale)

    def show_panel(self):
        self.show(); self.raise_(); self.activateWindow()

    def _save(self):
        if not self.isVisible():
            return
        g = self.geometry()
        self._store(on=True, x=g.x(), y=g.y(), w=g.width(), h=g.height())

    def _store(self, **kw):
        c = self.state.conf
        p = c.get("pinned") if isinstance(c.get("pinned"), dict) else {}
        p.update(kw)
        c["pinned"] = p
        F.save_conf(c)

    def _set_top(self, on):
        g = self.geometry()
        shown = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on)
        if shown:
            self.setGeometry(g)
            self.show()
        self._store(top=bool(on))

    def apply_geometry(self, near: QRect | None = None):
        """The saved rect (clamped to the screens), or the default size at `near`'s bottom right."""
        size = self.default_size()
        r = clamp_geometry(pin_conf(self.state.conf), _screens(), size)
        if r is None:
            w, h = size
            if near is not None:
                x, y = near.right() + 1 - w, near.bottom() + 1 - h
            else:
                s = _screens()[0] if _screens() else (0, 0, 800, 600)
                x, y = s[0] + s[2] - w - 8, s[1] + s[3] - h - 8
            r = clamp_geometry({"x": x, "y": y, "w": w, "h": h}, _screens(), size) or (x, y, w, h)
        self.setGeometry(QRect(*r))
        self._rescale()

    def show_from(self, panel):
        a, ra = panel.grab(), panel.frameGeometry()
        self.apply_geometry(ra)
        self.sync()
        self.layout().activate()
        rb = self.geometry()
        b = self.grab()
        panel.hide()

        def done():
            self.setGeometry(rb)
            self.show(); self.raise_(); self.activateWindow()
            F.P.force_foreground(int(self.winId()))
            self.grid.sync()
            self._save()
        self._morph = F.Morph(a, b, ra, rb, done)
        self._morph.start()

    def unpin(self):
        panel = getattr(self.state, "_panel_ref", None)
        a, ra = self.grab(), self.frameGeometry()
        self._save()
        self._store(on=False)
        self.hide()
        if panel is None:
            return
        if self.state.conf.get("studio") is True:        # no panel to grow into
            panel.show_panel()
            return
        panel.sync()
        panel.place()
        rb = QRect(panel.pos(), panel.size())
        b = panel.grab()
        # the morph's last frame is the panel itself: shown at once, not faded in a second time under it
        self._morph = F.Morph(a, b, ra, rb, lambda: panel.show_panel(fade=False))
        self._morph.start()

    def closeEvent(self, e):                  # Alt+F4: closed, not back into the panel
        self._save()
        self._store(on=False)
        super().closeEvent(e)

    # --- keys: like the panel's while this window has the focus
    def eventFilter(self, obj, e):
        if e.type() == QEvent.Type.KeyPress and self.isVisible() and self.isActiveWindow():
            fw = QApplication.focusWidget()
            panel = getattr(self.state, "_panel_ref", None)
            if panel is not None and (fw is None or fw is self or self.isAncestorOf(fw)):
                if e.key() == Qt.Key.Key_Escape:            # unpin; Esc again in the panel closes it
                    self.unpin()
                    return True
                if panel._handle_key(e):
                    self._flash(panel._lit(e.key(), e.text()))
                    return True
        return super().eventFilter(obj, e)

    def _flash(self, name):
        b = self._dpad.get(name)
        if b is None or not b.isVisible():
            return
        b.setDown(True)
        F.soon(b, 120, lambda: b.setDown(False))

    def wheelEvent(self, e):
        panel = getattr(self.state, "_panel_ref", None)
        if panel is not None:
            panel.wheelEvent(e)

    def _edges(self, pos):
        x, y, w, h = pos.x(), pos.y(), self.width(), self.height()
        c = 14                                      # the bottom-right corner: a larger grip
        ed = Qt.Edge(0)
        if x < EDGE:
            ed |= Qt.Edge.LeftEdge
        if x >= w - EDGE or (x >= w - c and y >= h - c):
            ed |= Qt.Edge.RightEdge
        if y < 2:
            ed |= Qt.Edge.TopEdge
        if y >= h - EDGE or (x >= w - c and y >= h - c):
            ed |= Qt.Edge.BottomEdge
        return ed

    _CURSORS = {Qt.Edge.LeftEdge: Qt.CursorShape.SizeHorCursor, Qt.Edge.RightEdge: Qt.CursorShape.SizeHorCursor,
                Qt.Edge.TopEdge: Qt.CursorShape.SizeVerCursor, Qt.Edge.BottomEdge: Qt.CursorShape.SizeVerCursor}

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(e)
        pos = e.position().toPoint()
        ed = self._edges(pos)
        wh = self.windowHandle()
        if ed and wh is not None and wh.startSystemResize(ed):
            return
        if self.head.geometry().contains(pos) and not ed:
            if wh is not None and wh.startSystemMove():
                return
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)
            return
        ed = self._edges(e.position().toPoint())
        if ed in (Qt.Edge.LeftEdge | Qt.Edge.TopEdge, Qt.Edge.RightEdge | Qt.Edge.BottomEdge):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif ed in (Qt.Edge.RightEdge | Qt.Edge.TopEdge, Qt.Edge.LeftEdge | Qt.Edge.BottomEdge):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif ed in self._CURSORS:
            self.setCursor(self._CURSORS[ed])
        else:
            self.unsetCursor()

    def mouseReleaseEvent(self, e):
        self._drag = None

    def paintEvent(self, e):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        bg = QColor(T.bg); bg.setAlphaF(1.0)
        if not self.translucent:
            p.fillRect(self.rect(), bg)
        p.setPen(QPen(T.fg_a(0.16), 1)); p.setBrush(bg)
        p.drawRoundedRect(r, 10, 10)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(T.fg_a(0.25))     # the resize grip
        for dx, dy in ((5, 9), (9, 9), (9, 5)):
            p.drawEllipse(QPointF(self.width() - dx - 1, self.height() - dy - 1), 1.1, 1.1)


def _invalidate(layout) -> None:
    """A layout's cached size, and that of the layouts inside it, forgotten: sizeHint() of a widget
    that is not shown yet otherwise answers with what its inner rows measured before."""
    for i in range(layout.count()):
        inner = layout.itemAt(i).layout()
        if inner is not None:
            _invalidate(inner)
    layout.invalidate()


def window(state) -> PinnedRemote:
    w = getattr(state, "_pinned", None)
    if w is None:
        w = state._pinned = PinnedRemote(state)
    return w


def pin(panel) -> None:
    window(panel.state).show_from(panel)


def bring_forward(state) -> bool:
    """The tray click while pinned: the pinned window comes to the front instead of the panel."""
    w = getattr(state, "_pinned", None)
    if w is None or not w.isVisible():
        return False
    w.showNormal(); w.raise_(); w.activateWindow()
    F.P.force_foreground(int(w.winId()))
    return True


def restore(state) -> None:
    """On start: open it again where it was, if it was open."""
    if not pin_conf(state.conf)["on"]:
        return
    w = window(state)
    w.apply_geometry()
    w.show()
    w.grid.sync()
