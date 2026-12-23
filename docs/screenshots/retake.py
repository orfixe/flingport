# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Every picture of the PC panel and the browser extension again, from the code as it is now.

    python docs/screenshots/retake.py                 # all of them, one to two minutes
    python docs/screenshots/retake.py docs gifs       # some parts: docs, guide, extension, gifs, hero
    python docs/screenshots/retake.py --jobs 2        # fewer at once (default 4)

Python with the app's packages and Pillow; Chrome or Edge for the extension. Windows only: the panel is
drawn with its fonts. Demo data, temporary profiles, no window on the screen, no TV contacted.
  docs       panel, settings*, tray-menu, tv-chooser, catalog (en, ru)
  guide      desktop/fling_help_shots.py (the pictures in "How to use"), then guide-*.png
  extension  extension-popup-*.png
  gifs       hero, controls, extension, windows
  hero       hero.png, from the new panel and popup
Not here: the phone (make_hero_gif.py --phone), the Mac (shoot_mac.sh, shoot_mac_hero.sh), the
widgets' GIFs (make_widget_gifs.py). Look at every picture before it goes to GitHub."""
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = ("docs", "guide", "extension", "gifs", "hero")
GIFS = ("hero", "controls", "extension", "windows")


def run(name, script, *args, **env):
    """One script in its own process: (its name, seconds, what went wrong or "")."""
    t = time.time()
    base = {k: v for k, v in os.environ.items() if not k.startswith(("FLING_", "QT_"))}
    r = subprocess.run([sys.executable, os.path.join(HERE, script), *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=600, env=dict(base, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1", **env))
    bad = "" if r.returncode == 0 else (r.stdout[-600:] + r.stderr[-1500:]).strip() or f"exit code {r.returncode}"
    print(f"{'FAILED' if bad else 'ok':6} {name} ({time.time() - t:.0f} s)", flush=True)
    return name, bad


def main():
    args = sys.argv[1:]
    jobs = int(args.pop(args.index("--jobs") + 1)) if "--jobs" in args else 4
    args = [a for a in args if a != "--jobs"]
    if set(args) - set(PARTS):
        sys.exit("parts: " + ", ".join(PARTS))
    want, start = set(args or PARTS), time.time()
    stage = dict(FLING_SHOT_STAGE="1", FLING_SHOT_BOTH="1", FLING_SHOT_ICONS=os.path.join(HERE, "app-icons"))
    first, then = [], []                                 # `then` needs pictures of `first`
    for lang in ("en", "ru"):
        if "docs" in want:
            first.append((f"docs {lang}", ("shoot.py", lang, "panel", "settings", "settings-remote", "settings-access",
                                           "tray", "tv-chooser", "catalog"), stage))
        if "extension" in want:
            first.append((f"extension {lang}", ("shoot_popup.py", "dark", os.path.join(HERE, f"extension-popup-{lang}.png"),
                                                "idle", lang), {}))
        if "guide" in want:
            then.append((f"guide {lang}", ("shoot.py", lang, "guide"), {"FLING_SHOT_SCALE": "1"}))
    if "guide" in want:
        first.insert(0, ("guide's pictures", ("make_help.py",), {"FLING_SHOT_JOBS": "2"}))
    if "gifs" in want:
        first += [(f"{g}.gif", ("make_hero_gif.py", g), {"FLING_SHOT_JOBS": "3" if g == "hero" else "1"}) for g in GIFS]
    if "hero" in want:
        then.append(("hero.png", ("make_hero.py",), {}))
    bad = []
    for group in (first, then):
        with ThreadPoolExecutor(jobs) as pool:
            done = [pool.submit(run, name, *cmd, **env) for name, cmd, env in group]
            bad += [f.result() for f in done if f.result()[1]]
    for lang in ("en", "ru"):                            # shoot.py's note of where the windows are: only the GIFs need it
        note = os.path.join(HERE, f"panel-windows-{lang}.json")
        if os.path.isfile(note):
            os.remove(note)
    for name, why in bad:
        print(f"\n{name}:\n{why}")
    print(f"\n{'NOT everything was retaken' if bad else 'All retaken'}, {time.time() - start:.0f} s")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
