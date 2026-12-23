# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The "another video plays" notice. TrackWatch decides when: once a video has really been playing for
a while. NowCard is how it looks on Windows: a small card with the whole cover, above the tray (the
system's own notice shrinks the picture to an icon). A new card takes the place of the old one."""
from __future__ import annotations

import time

from PyQt6.QtCore import QPointF, QPropertyAnimation, QRectF, Qt, QTimer, QUrl
from PyQt6.QtGui import QFont, QFontMetrics, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PyQt6.QtNetwork import QNetworkReply, QNetworkRequest
from PyQt6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

import fling_platform as P

F = None              # fling_app, set by it

HOLD = 8.0            # s a video plays before it is told: a preview in the TV's list, an ad, a skipped one isn't
GAP = 60.0            # s between two notices
FORGET = 1800.0       # s a video that was on isn't told again
SHOWN_MS = 6000
WAIT_MS = 2500        # for the cover
COVER = (128, 72)
WIDTH = 372


class TrackWatch:
    """see() every time the TV was asked: True once, when a new video is worth a notice."""

    def __init__(self):
        self.tv = None
        self.now = None                          # what plays, already told or known
        self.new = None                          # (video, since when)
        self.told = -1e9
        self.seen: dict[str, float] = {}

    def see(self, tv, title: str, cid: str | None, playing: bool, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        if tv != self.tv:
            self.__init__()
            self.tv = tv
        name = " ".join((title or "").split()).casefold()
        if not name or not playing:              # nothing, or paused: the clock starts anew
            self.new = None
            return False
        if self.now is None:                     # the first one: it played before FlingPort looked
            self._known(name, cid, now)
            return False
        if name == self.now[0] or cid and cid == self.now[1]:
            self.new = None
            self.seen[name] = now
            return False
        if self.new is None or name != self.new[0]:
            self.new = (name, now)
        if now - self.new[1] < HOLD:
            return False
        again = now - self.seen.get(name, -1e9) < FORGET      # the TV names one video in two ways, or goes back
        self._known(name, cid, now)
        if again or now - self.told < GAP:
            return False
        self.told = now
        return True

    def _known(self, name, cid, now):
        self.now, self.new = (name, cid), None
        self.seen = {k: t for k, t in self.seen.items() if now - t < FORGET}
        self.seen[name] = now


def cut(pic: QPixmap) -> QPixmap:
    """The middle of a picture in 16:9: YouTube's covers come with black bars above and below."""
    w, h = pic.width(), pic.height()
    if w * 9 > h * 16:
        w = h * 16 // 9
    else:
        h = w * 9 // 16
    return pic.copy((pic.width() - w) // 2, (pic.height() - h) // 2, w, h)


def wanted_now() -> bool:
    """Not over a game, a film or a presentation on the whole screen (Windows says so)."""
    if not P.IS_WIN:
        return True
    try:
        import ctypes
        st = ctypes.c_int(5)
        ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(st))
        return st.value == 5
    except Exception:
        return True


class _Cover(QWidget):
    def __init__(self, pic: QPixmap | None, icon: QPixmap | None):
        super().__init__()
        self.setFixedSize(*COVER)
        self.pic, self.icon = pic, icon

    def paintEvent(self, _):
        T = F.T
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(r, 8, 8)
        p.setClipPath(clip)
        p.fillRect(r, T.fg_a(0.08))
        if self.pic is not None:
            p.drawPixmap(r, self.pic, QRectF(self.pic.rect()))
        elif self.icon is not None:
            s = 40.0
            p.drawPixmap(QRectF((r.width() - s) / 2, (r.height() - s) / 2, s, s), self.icon, QRectF(self.icon.rect()))
        else:                                    # neither came: the "plays" mark of an empty cover, not a blank box
            c, k = r.center(), 11.0
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(T.fg_a(0.35))
            p.drawPolygon(QPolygonF([QPointF(c.x() - k * 0.75, c.y() - k), QPointF(c.x() + k, c.y()),
                                     QPointF(c.x() - k * 0.75, c.y() + k)]))
        p.end()


def two_lines(text: str, font: QFont, width: int) -> str:
    """The text in at most two lines, the second one cut with "…"."""
    m = QFontMetrics(font)
    if m.horizontalAdvance(text) <= width:
        return text
    words, first = text.split(" "), ""
    while words and m.horizontalAdvance((first + " " + words[0]).strip()) <= width:
        first = (first + " " + words.pop(0)).strip()
    if not first:                                # one endless word
        return m.elidedText(text, Qt.TextElideMode.ElideRight, width)
    return first + "\n" + m.elidedText(" ".join(words), Qt.TextElideMode.ElideRight, width)


class NowCard(QWidget):
    current = None

    def __init__(self, title: str, text: str, pic: QPixmap | None, icon: QPixmap | None, on_click):
        T = F.T
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("FlingPort")
        self.setAccessibleName(f"{title}. {text}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.on_click = on_click
        h = QHBoxLayout(self); h.setContentsMargins(12, 12, 14, 12); h.setSpacing(12)
        h.addWidget(_Cover(pic, icon))
        col = QVBoxLayout(); col.setSpacing(4)
        col.addStretch(1)
        room = WIDTH - 12 - COVER[0] - 12 - 14
        self.title = F.plain(F.label("", 13, T.fg, QFont.Weight.DemiBold))
        self.title.setText(two_lines(title, self.title.font(), room))
        self.text = F.plain(F.label("", 11.5, T.fg_a(0.7)))
        self.text.setText(QFontMetrics(self.text.font()).elidedText(text, Qt.TextElideMode.ElideRight, room))
        col.addWidget(self.title); col.addWidget(self.text)
        col.addStretch(1)
        h.addLayout(col, 1)
        self.setFixedSize(WIDTH, COVER[1] + 24)
        self.life = QTimer(self, singleShot=True, interval=SHOWN_MS)
        self.life.timeout.connect(self.leave)
        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setEasingCurve(F.EASE)                 # one motion for every fade (fling_app)

    def paintEvent(self, _):
        T = F.T
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(T.surface2); p.setPen(QPen(T.outline, 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
        p.end()

    def appear(self):
        old, NowCard.current = NowCard.current, self
        if old is not None:
            old.close()
        av = QGuiApplication.primaryScreen().availableGeometry()
        self.move(av.right() - self.width() - 11, av.bottom() - self.height() - 11)
        if F.MO.on():
            self.setWindowOpacity(0.0)
            self._to(1.0, F.ANIM_MS)
        self.show()
        self.life.start()

    def _to(self, end: float, ms: int):
        self.fade.stop()
        self.fade.setDuration(ms)
        self.fade.setStartValue(self.windowOpacity()); self.fade.setEndValue(end)
        self.fade.start()

    def leave(self):
        if not F.MO.on():
            self.close()
            return
        self.fade.finished.connect(self.close)
        self._to(0.0, F.ANIM_MS)

    def closeEvent(self, e):
        if NowCard.current is self:
            NowCard.current = None
        super().closeEvent(e)

    def enterEvent(self, e):                     # being read: it waits
        self.life.stop()

    def leaveEvent(self, e):
        self.life.start(2000)

    def mouseReleaseEvent(self, e):
        inside, left = self.rect().contains(e.position().toPoint()), e.button() == Qt.MouseButton.LeftButton
        self.close()                             # any other button only closes it
        if inside and left:
            self.on_click()


def show(title: str, text: str, url: str | None, icon: str | None, on_click) -> None:
    """The card, with the cover once it has come (WAIT_MS at most; without it the app's icon)."""
    if not wanted_now():
        return
    Art = F.Artwork
    done = []

    def card(pic):
        if done:
            return
        done.append(1)
        small = QPixmap(icon) if icon else None
        NowCard(title, text, cut(pic) if pic is not None and not pic.isNull() else None,
                small if small is not None and not small.isNull() else None, on_click).appear()

    got = Art.cache.get(url or "")
    # the TV names the cover: file:////host/share would give that host the Windows login hash (F.Artwork.set_url)
    if not url or got is not None or QUrl(url).scheme() not in ("http", "https"):
        card(got)
        return
    if Art.nam is None:
        from PyQt6.QtNetwork import QNetworkAccessManager
        Art.nam = QNetworkAccessManager()
    r = Art.nam.get(QNetworkRequest(QUrl(url)))
    Art.asked.add(r)                                 # else garbage before it answers (F.Artwork._fetch)

    def came():
        Art.asked.discard(r)
        pic = QPixmap()
        if r.error() == QNetworkReply.NetworkError.NoError:
            pic.loadFromData(r.readAll())
        r.deleteLater()
        card(pic)
    r.finished.connect(came)
    QTimer.singleShot(WAIT_MS, lambda: card(None))
