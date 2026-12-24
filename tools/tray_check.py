#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""How FlingPort's icon by the clock really looks on this Windows: shows the five pictures there one after another,
photographs only the icon's own square and compares it with what was drawn, pixel by pixel. It is not FlingPort: no
settings, no network, and its icon goes away at the end. Changes nothing in Windows.

  python tools/tray_check.py --out DIR            the five states now (needs PyQt6)
  python tools/tray_check.py --out DIR --watch    the same again after each change of scale, light / dark, taskbar
                                                  or Explorer's restart, until Ctrl+C

An icon among the hidden ones can't be photographed: open them (the arrow by the clock) while it runs, or drag the
icon "FlingPort tray check" beside the clock. What to go through by hand, on Windows 10 and 11: scales of 100, 125,
150, 175 and 200 %, a light and a dark taskbar, two monitors of different scale with the taskbar on each,
`taskkill /f /im explorer.exe & start explorer`, sleep. Every line has to end with "exact", with one icon there."""
import argparse
import ctypes
import json
import os
import sys
import time
import winreg
from ctypes import wintypes

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "desktop"))
from PyQt6.QtCore import QEventLoop, QRect, Qt, QTimer  # noqa: E402
from PyQt6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: E402
import fling_trayicon as TI  # noqa: E402

NAME = "FlingPort tray check"
COLORS = ("#3E8BFF", "#5B4DFF", "#FFFFFF")
user32, gdi32, shell32 = (ctypes.WinDLL(n) for n in ("user32", "gdi32", "shell32"))
H = ctypes.c_void_p
for f, res, args in ((user32.GetDC, H, [H]), (user32.ReleaseDC, ctypes.c_int, [H, H]), (gdi32.CreateCompatibleDC, H, [H]),
                     (gdi32.CreateCompatibleBitmap, H, [H, ctypes.c_int, ctypes.c_int]), (gdi32.SelectObject, H, [H, H]),
                     (gdi32.BitBlt, wintypes.BOOL, [H, *[ctypes.c_int] * 4, H, ctypes.c_int, ctypes.c_int, wintypes.DWORD]),
                     (gdi32.GetDIBits, ctypes.c_int, [H, H, wintypes.UINT, wintypes.UINT, H, H, wintypes.UINT]),
                     (gdi32.DeleteDC, wintypes.BOOL, [H]), (gdi32.DeleteObject, wintypes.BOOL, [H]),
                     (user32.PostMessageW, wintypes.BOOL, [H, wintypes.UINT, H, H]), (user32.FindWindowExW, H, [H, H, wintypes.LPCWSTR, wintypes.LPCWSTR]),
                     (user32.WindowFromPoint, H, [wintypes.POINT]), (user32.GetAncestor, H, [H, wintypes.UINT]),
                     (user32.GetClassNameW, ctypes.c_int, [H, wintypes.LPWSTR, ctypes.c_int])):
    f.restype, f.argtypes = res, args


class Ident(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", H), ("uID", wintypes.UINT), ("guid", ctypes.c_byte * 16)]


def own_window():
    """Qt's hidden window for the tray icon, of this process."""
    h, pid = None, wintypes.DWORD()
    while h := user32.FindWindowExW(None, h, None, "QTrayIconMessageWindow"):
        user32.GetWindowThreadProcessId(H(h), ctypes.byref(pid))
        if pid.value == os.getpid():
            return h
    return None


def icon_rect():
    """The icon's square on the screen in real pixels, or None."""
    h = own_window()
    for uid in range(0, 3) if h else ():
        r, i = wintypes.RECT(), Ident(ctypes.sizeof(Ident), h, uid)
        if shell32.Shell_NotifyIconGetRect(ctypes.byref(i), ctypes.byref(r)) == 0:
            return r.left, r.top, r.right - r.left, r.bottom - r.top
    return None


def grab(x, y, w, h) -> QImage:
    dc = user32.GetDC(None); mem = gdi32.CreateCompatibleDC(dc); bmp = gdi32.CreateCompatibleBitmap(dc, w, h)
    old = gdi32.SelectObject(mem, bmp)
    gdi32.BitBlt(mem, 0, 0, w, h, dc, x, y, 0x00CC0020)
    gdi32.SelectObject(mem, old)
    head = (ctypes.c_int32 * 10)(40, w, -h, 1 | 32 << 16); buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mem, bmp, 0, h, buf, head, 0)
    gdi32.DeleteObject(bmp); gdi32.DeleteDC(mem); user32.ReleaseDC(None, dc)
    return QImage(buf.raw, w, h, w * 4, QImage.Format.Format_RGB32).copy()


def differs(shot: QImage, pic: QImage):
    """(share of the picture's whole pixels that are another colour in the photo, the place), at the best place."""
    n = pic.width()
    want = [(x, y, pic.pixelColor(x, y)) for y in range(n) for x in range(n) if pic.pixelColor(x, y).alpha() == 255]
    best = (1.0, (0, 0))
    for oy in range(shot.height() - n + 1):
        for ox in range(shot.width() - n + 1):
            bad = 0
            for k, (x, y, c) in enumerate(want):
                s = shot.pixelColor(ox + x, oy + y)
                bad += max(abs(s.red() - c.red()), abs(s.green() - c.green()), abs(s.blue() - c.blue())) > 6
                if bad > best[0] * len(want):
                    break
            else:
                best = min(best, (bad / len(want), (ox, oy)))
    return best


def light() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return bool(winreg.QueryValueEx(k, "SystemUsesLightTheme")[0])
    except OSError:
        return False


def on_taskbar(r) -> str:
    """The class of the window the icon is seen in: the taskbar's, or that of the hidden icons."""
    h = user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(r[0] + r[2] // 2, r[1] + r[3] // 2)), 2)
    b = ctypes.create_unicode_buffer(80); user32.GetClassNameW(h, b, 80)
    return b.value


def wait(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--out", required=True); a.add_argument("--watch", action="store_true")
    a.add_argument("--wait", type=float, default=0, help="seconds to open the hidden icons first")
    o = a.parse_args(); os.makedirs(o.out, exist_ok=True)
    app = QApplication([]); app.setQuitOnLastWindowClosed(False)
    pics = TI.Pictures(lambda: COLORS)
    icon = QSystemTrayIcon(pics.icon("none")); icon.setToolTip(NAME); icon.show()
    all_ok, was, rows = True, None, []
    try:
        wait(1000 + int(o.wait * 1000))
        while True:
            bar = user32.FindWindowExW(None, None, "Shell_TrayWnd", None)
            now = (bar, TI.small_icon_px(), light())
            if now != was and bar:
                was = now
                wait(1500 if rows else 0)
                user32.PostMessageW(own_window(), user32.RegisterWindowMessageW("TaskbarCreated"), None, None)   # to itself only:
                wait(700)                                                       # as after Explorer's restart
                sheet = []
                for what in TI.LOOKS:
                    icon.setIcon(pics.icon(what)); wait(500)
                    n, r = TI.small_icon_px(), icon_rect()
                    row = {"build": sys.getwindowsversion().build, "px": n, "light": now[2], "state": what, "rect": r}
                    if r is None:
                        row["result"] = "no icon"
                    else:
                        row["window"] = on_taskbar(r)
                        shot = grab(*r); shot.save(os.path.join(o.out, f"{n}px-{'light' if now[2] else 'dark'}-{what}.png")); sheet.append(shot)
                        far, at = differs(shot, TI.draw(n, what, None, COLORS).toImage())
                        row["result"] = "exact" if far == 0 else f"differs in {far:.0%} of pixels"
                        row["at"] = at
                    all_ok &= row["result"] == "exact"
                    rows.append(row); print(json.dumps(row), flush=True)
                if sheet:
                    w, h = max(s.width() for s in sheet), max(s.height() for s in sheet)
                    out = QImage((w * 9 + 8) * len(sheet), h * 8, QImage.Format.Format_RGB32); out.fill(QColor("#808080"))
                    p = QPainter(out)
                    for i, s in enumerate(sheet):
                        x = i * (w * 9 + 8)
                        p.drawImage(x, 0, s.scaled(s.width() * 8, s.height() * 8)); p.drawImage(x + w * 8, 0, s)
                    p.end(); out.save(os.path.join(o.out, f"{n}px-{'light' if now[2] else 'dark'}-all.png"))
            if not o.watch:
                break
            wait(500)
    except KeyboardInterrupt:
        pass
    finally:
        icon.hide(); app.processEvents()
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
