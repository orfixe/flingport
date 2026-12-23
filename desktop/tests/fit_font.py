# SPDX-License-Identifier: MIT
"""The letters the tests of widths are measured with: Windows' own font there; on Linux Noto Sans, KDE's
(every desktop has another one, and a test needs one it can count on).
FLING_FIT="DejaVu Sans": that font; FLING_FIT=1: the one this system gives."""
import os
import subprocess
import sys

ASKED = os.environ.get("FLING_FIT", "")
LINUX = ASKED if ASKED not in ("", "1") else "Noto Sans"
WHY = "the widths are measured with Noto Sans on Linux, and it isn't installed (fonts-noto-core)"


def there() -> bool:
    if not sys.platform.startswith("linux") or ASKED:
        return True
    try:
        r = subprocess.run(["fc-match", "-f", "%{family}", LINUX], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return LINUX in r.stdout.split(",")


def use(app) -> None:
    from PyQt6.QtGui import QFont
    if sys.platform == "win32":                      # the offscreen platform has no system font
        app.setFont(QFont("Segoe UI", 9))
    elif sys.platform.startswith("linux") and ASKED != "1":
        app.setFont(QFont(LINUX, 10))
