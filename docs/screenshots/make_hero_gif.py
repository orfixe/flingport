# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""docs/screenshots/hero.gif, extension.gif and controls.gif from real shots of every FlingPort.

    python docs/screenshots/make_hero_gif.py           # shoot the PC panel and the extension, then build them
    python docs/screenshots/make_hero_gif.py --phone   # only shoot the phone (emulator) and android-en.png
    python docs/screenshots/make_hero_gif.py --kde     # only shoot the panel on KDE (WSL)
    python docs/screenshots/make_hero_gif.py --reuse   # build from the shots of the last run
retake.py (every PC picture at once) calls this too.

Without shots of the phone (.hero-gif/phone, /ctl) its cards are cut from the current hero.gif /
controls.gif (saved to .hero-gif/old/ on the first run), with their shadows, and wiped in place.
The KDE card is there only when .hero-gif/kde has the shots; without them the PC's panel, the same
program, carries both marks.

hero.gif: Windows panel, the Mac's panel (when .hero-gif/mac/ has it), Android app and KDE Plasma
panel side by side (CARDS), going through the 11 desktop themes in random order. The phone has no such
presets: it takes the nearest of its own (light / dark / AMOLED and an accent); so does the Mac
(light / dark and the nearest system accent, see shoot_mac_hero.sh).
extension.gif: the panel before the browser extension ("Install") and after, with the popup.
controls.gif: the PC panel and the phone, mode by mode: which control suits which task.
windows.gif: the remote is the main window; the second one (casting, widgets) comes out beside it,
and the panel's corner button hides it. The widgets are pictures from shoot_widgets.py.
Only some of them: name them, e.g. `make_hero_gif.py hero windows`.

Sources (all on demo data, nothing is contacted):
  Windows   shoot.py here
  KDE       shoot.py in WSL (FLING_HERO_WSL, default Ubuntu-26.04, with PyQt6 + plasma-integration;
            FLING_HERO_WSL_PY: its python with catt and androidtvremote2)
  extension shoot_popup.py (headless Chrome / Edge)
  Android   a debug build on an emulator (FLING_HERO_ADB, default emulator-5554), demo mode
  macOS     shoot_mac_hero.sh on a Mac (not run from here): .hero-gif/mac/<theme>.png, kept in git
App tiles get the icons in app-icons/ (or FLING_SHOT_ICONS).
Shots are kept in docs/screenshots/.hero-gif/. Needs Pillow.
"""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from xml.sax.saxutils import escape

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QApplication
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "desktop"))
import fling_themes as TH  # noqa: E402

SHOTS = os.path.join(HERE, ".hero-gif")
ICONS = os.environ.get("FLING_SHOT_ICONS") or os.path.join(HERE, "app-icons")
WSL = os.environ.get("FLING_HERO_WSL", "Ubuntu-26.04")
WSL_PY = os.environ.get("FLING_HERO_WSL_PY", "~/fling-shot-venv/bin/python")
ADB_SERIAL = os.environ.get("FLING_HERO_ADB", "emulator-5554")
STAGE = QColor("#1f2147")
RADIUS = 16
STEP_MS, STEPS = 40, 7
SEED = 7
WIDGETS = ["MMM-FlingPortKeys", "MMM-FlingPortFavorites"]   # windows.gif: the widgets in the second window

# the phone's nearest look for each desktop preset: (theme, amoled, accent)
PHONE = {"dark": ("dark", False, "blue"), "midnight": ("dark", False, "blue"), "oled": ("dark", True, "blue"),
         "nord": ("dark", False, "teal"), "mocha": ("dark", False, "purple"), "forest": ("dark", False, "green"),
         "light": ("light", False, "blue"), "frost": ("light", False, "blue"), "paper": ("light", False, "amber"),
         "latte": ("light", False, "purple"), "sage": ("light", False, "green")}
TILES = {"com.google.android.youtube.tv": "YouTube", "com.netflix.ninja": "Netflix",
         "com.amazon.amazonvideo.livingroom": "Prime Video", "com.google.android.youtube.tvmusic": "YouTube Music",
         "org.videolan.vlc": "VLC", "com.valvesoftware.steamlink": "Steam Link",
         "com.nvidia.geforcenow": "GeForce NOW", "com.google.android.videos": "Google TV",
         "com.plexapp.android": "Plex", "com.limelight": "Moonlight"}

# controls.gif: (device, mode, task, how)
CONTROLS = [("pc", "dpad", "Menus and apps", "Arrows: the keyboard drives the TV"),
            ("phone", 0, "Menus and apps", "Buttons under the thumb"),
            ("pc", "mouse", "Web pages on the TV", "Mouse: the PC's mouse is the TV's cursor"),
            ("phone", 1, "Long lists", "Touchpad: swipe for arrows, tap for OK"),
            ("pc", "num", "Channels and inputs", "Numbers, CH, Input, Guide"),
            ("phone", 2, "A cursor from the sofa", "Mouse: slide to move, tap to click"),
            ("pc", "media", "Films and series", "Media: seek, subtitles, audio track"),
            ("pc", "media", "TV behind a box", "One smart slider for the TV and the box")]


def path(*p):
    out = os.path.join(SHOTS, *p)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    return out


def phone_file(look):
    return "-".join(map(str, look)) + ".png"


# ------------------------------------------------------------------ shooting

def shoot_pc(theme, pad, out, noext=False, both=False, widgets=None):
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, FLING_SHOT_DIR=tmp, FLING_SHOT_THEME=theme, FLING_SHOT_ACCENT="theme",
                   FLING_SHOT_STAGE="1", FLING_SHOT_PAD=pad, FLING_SHOT_NOEXT="1" if noext else "",
                   FLING_SHOT_BOTH="1" if both else "")
        if os.path.isdir(ICONS):
            env["FLING_SHOT_ICONS"] = ICONS
        if widgets:
            env.update(FLING_SHOT_WIDGETS=widgets, FLING_SHOT_WIDGET_ORDER=",".join(WIDGETS))
        subprocess.run([sys.executable, os.path.join(HERE, "shoot.py"), "en", "panel"], env=env, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.copy(os.path.join(tmp, "panel-en.png"), out)
        if noext:
            shutil.copy(os.path.join(tmp, "panel-install-en.json"), out.replace(".png", ".json"))
        if both:
            shutil.copy(os.path.join(tmp, "panel-windows-en.json"), out.replace(".png", "-windows.json"))


def wsl_path(p):
    p = os.path.abspath(p).replace("\\", "/")
    return f"/mnt/{p[0].lower()}{p[2:]}"


def shoot_kde(theme, out):
    icons = f"FLING_SHOT_ICONS={wsl_path(ICONS)} " if os.path.isdir(ICONS) else ""
    d = "/tmp/fling-kde-shot"      # no shell variables: wsl.exe hands the line to one more shell
    cmd = (f"set -e; rm -rf {d}; mkdir -p {d}; cd {wsl_path(ROOT)}; QT_QPA_PLATFORM=offscreen QT_QPA_PLATFORMTHEME=kde "
           f"FLING_SHOT_DIR={d} FLING_SHOT_THEME={theme} FLING_SHOT_ACCENT=theme FLING_SHOT_STAGE=1 {icons}"
           f"{WSL_PY} docs/screenshots/shoot.py en panel >/dev/null 2>&1; cp {d}/panel-en.png {wsl_path(out)}")
    subprocess.run(["wsl", "-d", WSL, "--", "bash", "-lc", cmd], check=True)


def adb(*args):
    exe = shutil.which("adb") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk", "platform-tools", "adb.exe")
    return subprocess.run([exe, "-s", ADB_SERIAL, *args], check=True, capture_output=True).stdout


def phone_prefs(theme, amoled, accent, pad, lang="en"):
    have = [p for p in TILES if os.path.isfile(os.path.join(ICONS, p + ".png"))]
    apps = json.dumps([{"name": TILES[p], "pkg": p} for p in have])
    fling = f"""<?xml version='1.0' encoding='utf-8' standalone='yes' ?>
<map>
    <boolean name="welcome_done" value="true" />
    <boolean name="help_seen" value="true" />
    <boolean name="setup_shown" value="true" />
    <long name="upd_checked" value="4102444800000" />
    <string name="lang">{lang}</string>
    <string name="tv_helper">yes</string>
    <string name="theme">{theme}</string>
    <boolean name="amoled" value="{'true' if amoled else 'false'}" />
    <string name="accent">{accent}</string>
    <int name="padMode" value="{pad}" />
    <string name="apps:{'Гостиная' if lang == 'ru' else 'Living room'}">{escape(apps, {'"': '&quot;'})}</string>
</map>
"""
    names = ("<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n<map>\n    <int name=\"_version\" value=\"2\" />\n"
             + "".join(f"    <string name=\"{p}\">{escape(TILES[p])}</string>\n" for p in have) + "</map>\n")
    return have, {"fling": fling, "tv-icons": names}


_icons_pushed = False


PKG = "app.fling.debug"   # the debug build (applicationIdSuffix ".debug"): demo mode is debug-only


def shoot_phone(theme, amoled, accent, pad, out, lang="en"):
    global _icons_pushed
    have, prefs = phone_prefs(theme, amoled, accent, pad, lang)
    adb("shell", "am", "force-stop", PKG)
    if not _icons_pushed:
        adb("shell", "run-as", PKG, "mkdir", "-p", "files/tv-icons")
        for p in have:
            adb("push", os.path.join(ICONS, p + ".png"), f"/data/local/tmp/{p}.png")
            adb("shell", f"run-as {PKG} cp /data/local/tmp/{p}.png files/tv-icons/{p}.png")
        _icons_pushed = True
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in prefs.items():
            f = os.path.join(tmp, name + ".xml")
            with open(f, "w", encoding="utf-8") as fh:
                fh.write(text)
            adb("push", f, f"/data/local/tmp/{name}.xml")
            adb("shell", f"run-as {PKG} cp /data/local/tmp/{name}.xml shared_prefs/{name}.xml")
    adb("shell", "am", "start", "-n", f"{PKG}/app.fling.Flingport", "--ez", "demo", "true")
    time.sleep(4)
    with open(out, "wb") as f:
        f.write(adb("exec-out", "screencap", "-p"))




def have_phone():
    """All of the phone's shots of this app are there (--phone); else its cards come from the GIFs in git."""
    return all(os.path.isfile(os.path.join(SHOTS, "phone", phone_file(v))) for v in PHONE.values()) and all(
        os.path.isfile(os.path.join(SHOTS, "ctl", f"phone-{m}.png")) for d, m, *_ in CONTROLS if d == "phone")


def have_kde(ids):
    return all(os.path.isfile(os.path.join(SHOTS, "kde", pid + ".png")) for pid in ids)


def shoot_phones():
    for look in sorted(set(PHONE.values())):
        print("phone", look, flush=True)
        shoot_phone(*look, 0, path("phone", phone_file(look)))
    for dev, mode, *_ in CONTROLS:
        if dev == "phone":
            print("controls", dev, mode, flush=True)
            shoot_phone("dark", False, "blue", mode, path("ctl", f"phone-{mode}.png"))
    for lang in ("en", "ru"):                            # the docs' pictures: without the system's bars
        shoot_phone("dark", False, "blue", 0, path("phone", f"docs-{lang}.png"), lang)
        img = QImage(path("phone", f"docs-{lang}.png"))
        k = img.width() / 1080
        img.copy(0, round(84 * k), img.width(), round(2140 * k)).save(os.path.join(HERE, f"android-{lang}.png"))


def shoot_jobs(ids, want):
    """What the wanted GIFs need, as independent calls (retake.py runs them side by side)."""
    import shoot_popup
    jobs = []
    if "hero" in want:
        jobs += [(shoot_pc, (pid, "dpad", path("win", pid + ".png"))) for pid in ids]
    if "extension" in want:
        jobs += [(shoot_popup.shoot, ("dark", path("ext", "dark.png"))),
                 (shoot_pc, ("dark", "dpad", path("ctl", "pc-noext.png"), True, True)),      # the tab block is in
                 (shoot_pc, ("dark", "dpad", path("ctl", "pc-ext.png"), False, True))]       # the second window
    if "controls" in want:
        jobs += [(shoot_pc, ("dark", mode, path("ctl", f"pc-{mode}.png")))
                 for mode in dict.fromkeys(m for d, m, *_ in CONTROLS if d == "pc")]
    if "windows" in want:
        jobs.append((shoot_two, ()))
    return jobs


def shoot_two():
    """windows.gif: both windows, two mini apps on the left."""
    import shoot_widgets
    pages = os.path.dirname(path("widgets", "x"))
    shoot_widgets.shoot(pages, 280, "dark", TH.PRESETS["dark"][5], WIDGETS)
    shoot_pc("dark", "dpad", path("two", "both.png"), both=True, widgets=pages)


def shoot_all(ids, want):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(int(os.environ.get("FLING_SHOT_JOBS") or 2)) as pool:
        for f in [pool.submit(fn, *args) for fn, args in shoot_jobs(ids, want)]:
            f.result()


# ------------------------------------------------------------------ drawing

def rounded(img: QImage, width: int, crop=None) -> QImage:
    if crop:
        img = img.copy(*crop)
    img = img.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
    out = QImage(img.size(), QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, img.width(), img.height()), RADIUS, RADIUS)
    p.setClipPath(clip)
    p.drawImage(0, 0, img)
    p.end()
    return out


def phone_card(file, width):
    img = QImage(file)
    k = img.width() / 1080
    return rounded(img, width, (0, round(84 * k), img.width(), round(2150 * k)))


def shadow(p, x, y, w, h):
    for k in range(10, 0, -1):
        sh = QPainterPath()
        sh.addRoundedRect(QRectF(x - k, y - k + 10, w + 2 * k, h + 2 * k), RADIUS + k, RADIUS + k)
        p.fillPath(sh, QColor(0, 0, 0, 9))


def ease(t):
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def wipe(p, x, y, old, new, t, line):
    if t <= 0:
        p.drawImage(x, y, old)
        return
    p.drawImage(x, y, old)
    cut = round(new.height() * ease(t))
    p.drawImage(x, y, new, 0, 0, new.width(), cut)
    if t < 1:
        p.fillRect(x, y + cut - 2, new.width(), 4, line)


def mark(name, colour, size):
    with open(os.path.join(HERE, "os", f"{name}.svg"), encoding="utf-8") as f:
        svg = f.read()
    svg = svg.replace('fill="#ffffff"', "").replace("<svg ", f'<svg fill="{colour}" ', 1)
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(svg.encode("utf-8")).render(p, QRectF(0, 0, size, size))
    p.end()
    return img


def font(px, bold=False):
    f = QFont("Segoe UI", 1)
    f.setPixelSize(px)
    f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    return f


def canvas(w, h):
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(STAGE)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    return img, p


def to_pil(img):
    img = img.convertToFormat(QImage.Format.Format_RGB888)
    ptr = img.constBits()
    ptr.setsize(img.sizeInBytes())
    return Image.frombuffer("RGB", (img.width(), img.height()), bytes(ptr), "raw", "RGB", img.bytesPerLine(), 1)


def save_gif(frames, delays, name, palette_of=None, comment=""):
    """palette_of: the index of a frame whose palette all frames share (smaller: frames differ less)."""
    if palette_of is not None:
        pal = to_pil(frames[palette_of]).quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        pil = [to_pil(f).quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    else:
        pil = [to_pil(f).quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f in frames]
    out = os.path.join(HERE, name)
    pil[0].save(out, save_all=True, append_images=pil[1:], duration=delays, loop=0, optimize=True,
                comment=comment.encode("ascii"))
    print(out, len(pil), "frames", os.path.getsize(out) // 1024, "KB", flush=True)


# ------------------------------------------------------------------ the phone from the GIFs in git

def old_gif(name):
    """The GIF as it is in git, kept in .hero-gif/old/ before it is rebuilt."""
    src = path("old", name)
    if not os.path.isfile(src):
        shutil.copy(os.path.join(HERE, name), src)
    return src


def old_frame(name, n):
    """Frame n of the old GIF, as a QImage."""
    with Image.open(old_gif(name)) as im:
        im.seek(n)
        rgb = im.convert("RGB")
    return QImage(rgb.tobytes("raw", "RGB"), rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888).copy()


def old_strip(name, n, x, y, w, h):
    """A card of an old frame with its shadow: 10 px round it, 20 below."""
    return old_frame(name, n).copy(x - 10, y, w + 20, h + 20)


def card_span(img):
    """The rows of a strip that differ from the stage (the card and its shadow), down its middle."""
    x, rows = img.width() // 2, []
    for y in range(img.height()):
        c = QColor(img.pixel(x, y))
        if abs(c.red() - STAGE.red()) + abs(c.green() - STAGE.green()) + abs(c.blue() - STAGE.blue()) > 24:
            rows.append(y)
    return (rows[0], rows[-1]) if rows else (0, img.height())


def wipe_strip(p, x, y, old, new, t, line):
    """wipe() for old strips: the cut runs over the cards only, the line keeps off the shadow."""
    p.drawImage(x, y, old)
    if t <= 0 or old is new:
        p.drawImage(x, y, new)
        return
    (a0, a1), (b0, b1) = card_span(old), card_span(new)
    top, bot = min(a0, b0), max(a1, b1)
    cut = top + round((bot - top) * ease(t)) if t < 1 else new.height()
    p.drawImage(x, y, new, 0, 0, new.width(), cut)
    if t < 1:
        p.fillRect(x + 10, y + cut - 2, new.width() - 20, 4, line)


# ------------------------------------------------------------------ hero.gif

def order():
    ids = list(TH.PRESETS)
    rnd = random.Random(SEED)
    while True:
        rnd.shuffle(ids)
        dark = [TH.PRESETS[i][2] for i in ids]
        if all(dark[i] != dark[i + 1] or dark[i] != dark[i + 2] for i in range(len(ids) - 2)):
            return ids


# the cards from left to right; the GIF's comment keeps the order it was built in (old frames are cut by it)
CARDS = ("windows", "apple", "android", "kde")
CARD_W = {"windows": 300, "apple": 290, "android": 290, "kde": 300}
MARK_COLOUR = {"windows": "#0078D4", "apple": "#f5f5f7", "android": "#3DDC84", "kde": "#1D99F3"}


def hero(ids):
    # the Mac's panels (shoot_mac_hero.sh, on a Mac) and KDE's make cards of their own when they are there
    mac = all(os.path.isfile(os.path.join(SHOTS, "mac", pid + ".png")) for pid in ids)
    kde, phone = have_kde(ids), have_phone()
    names = [n for n in CARDS if (mac or n != "apple") and (kde or n != "kde")]
    CW = [CARD_W[n] for n in names]
    GAP, M, MARK, LABEL = 40, 50, 46, 56
    cut, h0 = {}, 0                                              # card → (its x, its width) in the GIF in git
    if not phone:
        with Image.open(old_gif("hero.gif")) as im:
            h0 = im.size[1] - (50 + 30 + MARK + 26 + LABEL + 30)
            said = im.info.get("comment", b"").decode("ascii", "replace").split()
        x = 50
        for n in said:
            cut[n] = (x, CARD_W[n])
            x += CARD_W[n] + 40

    def card(name, n, pid, width):
        if name != "android":
            return rounded(QImage(os.path.join(SHOTS, {"windows": "win", "apple": "mac", "kde": "kde"}[name], pid + ".png")), width)
        if phone:
            return phone_card(os.path.join(SHOTS, "phone", phone_file(PHONE[pid])), width)
        x, w = cut[name]                       # theme n ends frame 7n+6; the card and its 10 px shadow each side
        return old_strip("hero.gif", STEPS * n + STEPS - 1, x, 50, w, h0)

    xs = [M + sum(CW[:i]) + GAP * i for i in range(len(CW))]
    cards = {pid: [card(name, n, pid, w) for name, w in zip(names, CW)] for n, pid in enumerate(ids)}
    strips = {i for i, name in enumerate(names) if name == "android" and not phone}
    H0 = max(c.height() - (20 if i in strips else 0) for v in cards.values() for i, c in enumerate(v))
    W = sum(CW) + GAP * (len(CW) - 1) + 2 * M
    H = M + H0 + 30 + MARK + 26 + LABEL + 30
    marks = [[mark(m, MARK_COLOUR[m], MARK) for m in ((name, "kde") if name == "windows" and not kde else (name,))]
             for name in names]

    def frame(old, new, t):
        img, p = canvas(W, H)
        line = QColor(TH.PRESETS[new][5])
        for i in range(len(CW)):
            a, b = cards[old][i], cards[new][i]
            if i in strips:
                pad = round(10 * CW[i] / cut[names[i]][1])
                wipe_strip(p, xs[i] - pad, M + (H0 + 20 - a.height()) // 2, a, b, t * 1.3 - i * 0.1, line)
            else:
                hh = max(a.height(), b.height())
                y = M + (H0 - hh) // 2
                shadow(p, xs[i], y, CW[i], hh)
                wipe(p, xs[i], y, a, b, t * 1.3 - i * 0.1, line)
            row = marks[i]
            mx = xs[i] + (CW[i] - len(row) * MARK - (len(row) - 1) * 18) // 2
            for m in row:
                p.drawImage(mx, M + H0 + 30, m)
                mx += MARK + 18
        cur = new if t >= 0.5 else old
        _, en, dark, bg, fg, acc = TH.PRESETS[cur]
        ly = M + H0 + 30 + MARK + 26
        p.setFont(font(26, True))
        label = f"Theme: {en}"
        tw = p.fontMetrics().horizontalAdvance(label)
        total = 44 + tw + 28 + len(ids) * 16
        x0 = (W - total) // 2
        pill = QPainterPath()
        pill.addRoundedRect(QRectF(x0 - 18, ly, total + 36, LABEL), LABEL / 2, LABEL / 2)
        p.fillPath(pill, QColor(255, 255, 255, 26))
        sw = QPainterPath()
        sw.addRoundedRect(QRectF(x0, ly + 12, 32, 32), 9, 9)
        p.fillPath(sw, QColor(bg))
        p.setPen(QColor(255, 255, 255, 70))
        p.drawPath(sw)
        dot = QPainterPath()
        dot.addEllipse(QRectF(x0 + 9, ly + 21, 14, 14))
        p.fillPath(dot, QColor(acc))
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(x0 + 44, ly, tw + 4, LABEL), Qt.AlignmentFlag.AlignVCenter, label)
        dx = x0 + 44 + tw + 28
        k = ids.index(cur)
        p.setPen(Qt.PenStyle.NoPen)
        for n in range(len(ids)):
            r = 5 if n == k else 3.5
            p.setBrush(QColor(255, 255, 255, 230 if n == k else 70))
            p.drawEllipse(QRectF(dx + n * 16 + 8 - r, ly + LABEL / 2 - r, 2 * r, 2 * r))
        p.end()
        return img

    frames, delays = [], []
    for n, new in enumerate(ids):
        old = ids[n - 1]
        for s in range(1, STEPS + 1):
            frames.append(frame(old, new, s / STEPS))
            delays.append(STEP_MS)
        delays[-1] = 1100
    save_gif(frames, delays, "hero.gif", comment=" ".join(names))


# ------------------------------------------------------------------ controls.gif

def controls():
    PCW, PHW, M, MID, GAP = 330, 320, 50, 420, 44
    pc = {m: rounded(QImage(os.path.join(SHOTS, "ctl", f"pc-{m}.png")), PCW) for d, m, *_ in CONTROLS if d == "pc"}
    W = M + PCW + GAP + MID + GAP + PHW + M
    phone = have_phone()
    if not phone:                              # the old GIF: phone mode m is shown in full at the end of its step
        oh = Image.open(old_gif("controls.gif")).size[1]
        ph = {m: old_strip("controls.gif", STEPS * n + STEPS - 1, W - M - PHW, M, PHW, oh - M - 30 - 46 - M)
              for n, (d, m, *_) in enumerate(CONTROLS) if d == "phone"}
    else:
        ph = {m: phone_card(os.path.join(SHOTS, "ctl", f"phone-{m}.png"), PHW) for d, m, *_ in CONTROLS if d == "phone"}
    H0 = max([c.height() for c in pc.values()] + [c.height() - (0 if phone else 20) for c in ph.values()])
    H = M + H0 + 30 + 46 + M
    xpc, xmid, xph = M, M + PCW + GAP, M + PCW + GAP + MID + GAP
    ROW = 84
    ly = M + (H0 - ROW * len(CONTROLS)) // 2
    accent = QColor("#0a84ff")
    win, android = mark("windows", "#0078D4", 46), mark("android", "#3DDC84", 46)

    def frame(step, t, pc_old, pc_new, ph_old, ph_new):
        img, p = canvas(W, H)
        if not phone:
            a = ph[ph_old]
            wipe_strip(p, xph - 10, M + (H0 + 20 - a.height()) // 2, a, ph[ph_new], t, accent)
        for x, old, new, w in ((xpc, pc[pc_old], pc[pc_new], PCW),) + (((xph, ph[ph_old], ph[ph_new], PHW),) if phone else ()):
            hh = max(old.height(), new.height())
            y = M + (H0 - hh) // 2
            shadow(p, x, y, w, hh)
            wipe(p, x, y, old, new, t if old is not new else 1, accent)
        p.drawImage(xpc + (PCW - 46) // 2, M + H0 + 30, win)
        p.drawImage(xph + (PHW - 46) // 2, M + H0 + 30, android)
        prev = (step - 1) % len(CONTROLS)
        y0, y1 = ly + prev * ROW, ly + step * ROW
        py = y0 + (y1 - y0) * ease(t)
        pill = QPainterPath()
        pill.addRoundedRect(QRectF(xmid, py + 4, MID, ROW - 8), 16, 16)
        p.fillPath(pill, QColor(255, 255, 255, 30))
        cur = step if t >= 0.5 else prev
        for n, (dev, mode, task, how) in enumerate(CONTROLS):
            y = ly + n * ROW
            on = n == cur
            al = Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignLeft if dev == "pc" else Qt.AlignmentFlag.AlignRight)
            p.setFont(font(22, True))
            p.setPen(QColor(255, 255, 255, 255 if on else 120))
            p.drawText(QRectF(xmid + 20, y + 12, MID - 40, 32), al, f"←  {task}" if dev == "pc" else f"{task}  →")
            p.setFont(font(17))
            p.setPen(QColor(255, 255, 255, 200 if on else 90))
            p.drawText(QRectF(xmid + 20, y + 44, MID - 40, 28), al, how)
        p.end()
        return img

    frames, delays = [], []
    pc_cur, ph_cur = "media", 2
    for n, (dev, mode, *_) in enumerate(CONTROLS):
        pc_new = mode if dev == "pc" else pc_cur
        ph_new = mode if dev == "phone" else ph_cur
        for s in range(1, STEPS + 1):
            frames.append(frame(n, s / STEPS, pc_cur, pc_new, ph_cur, ph_new))
            delays.append(STEP_MS)
        delays[-1] = 1500
        pc_cur, ph_cur = pc_new, ph_new
    save_gif(frames, delays, "controls.gif")


# ------------------------------------------------------------------ extension.gif

# (caption, the panel's shot, popup shown, ring round "Install")
EXT_STEPS = [("FlingPort can't see the browser's tabs yet", "pc-noext", False, True),
             ("Install: FlingPort adds its extension to Chrome or Edge", "pc-noext", True, True),
             ("Any tab to the TV in one click: from the panel or the browser", "pc-ext", True, False),
             ("Win+Shift+C from any app; change it in Settings → Casting", "pc-ext", True, False)]


def extension():
    PW, POPW, M, GAP, CAP = 440, 330, 50, 70, 64
    with open(os.path.join(SHOTS, "ctl", "pc-noext.json")) as f:
        ring = json.load(f)                                   # "Install", then the second window
    sx, top, sw = ring[4], ring[5], ring[6]
    ring = [ring[0] - sx, ring[1], ring[2], ring[3]]
    crops = {}
    for name in ("pc-noext", "pc-ext"):                       # the second window: its title and the tab block
        img = QImage(os.path.join(SHOTS, "ctl", name + ".png"))
        crops[name] = rounded(img, PW, (sx, top, sw, ring[1] - top + ring[3] + 176))
    k = PW / sw
    popup = rounded(QImage(os.path.join(SHOTS, "ext", "dark.png")), POPW)
    H0 = max(popup.height(), crops["pc-ext"].height())
    W = M + PW + GAP + POPW + M
    H = M + CAP + 24 + H0 + 30 + 46 + M
    browsers = [mark("chrome", "#4285F4", 46), mark("firefox", "#FF7139", 46)]
    win = mark("windows", "#0078D4", 46)
    accent = QColor("#0a84ff")
    xp, xq, y0 = M, M + PW + GAP, M + CAP + 24

    def frame(step, t, pulse):
        cap, shot, show, ringed = EXT_STEPS[step]
        _, pshot, was, pring = EXT_STEPS[step - 1]
        img, p = canvas(W, H)
        new = crops[shot]
        py = y0 + (H0 - new.height()) // 2
        shadow(p, xp, py, PW, new.height())
        wipe(p, xp, py, crops[pshot], new, t if pshot != shot else 1, accent)
        if ringed and (t >= 1 or pring):
            c = QColor(accent)
            c.setAlpha(int(110 + 145 * pulse))
            p.setPen(QPen(c, 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(xp + 6, py + (ring[1] - top) * k - 5, PW - 12, ring[3] * k + 10), 12, 12)
        a = (1.0 if was else ease(t)) if show else ((1 - ease(t)) if was else 0.0)
        qy = y0 + (H0 - popup.height()) // 2
        if a < 1:                                              # where the popup goes: an outline
            box = QPainterPath()
            box.addRoundedRect(QRectF(xq, qy, POPW, popup.height()), RADIUS, RADIUS)
            p.setPen(QPen(QColor(255, 255, 255, 60), 2, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(box)
            p.setFont(font(20))
            p.setPen(QColor(255, 255, 255, 110))
            p.drawText(QRectF(xq, qy, POPW, popup.height()), Qt.AlignmentFlag.AlignCenter, "Browser extension")
        if a > 0:
            p.setOpacity(a)
            dx = round((1 - a) * 60)
            shadow(p, xq + dx, qy, POPW, popup.height())
            p.drawImage(xq + dx, qy, popup)
            p.setOpacity(1)
        p.drawImage(xp + (PW - 46) // 2, y0 + H0 + 30, win)
        mx = xq + (POPW - 2 * 46 - 18) // 2
        for m in browsers:
            p.drawImage(mx, y0 + H0 + 30, m)
            mx += 46 + 18
        cur = step if t >= 0.5 else (step - 1) % len(EXT_STEPS)
        p.setFont(font(26, True))
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(M, M, W - 2 * M, CAP), Qt.AlignmentFlag.AlignCenter,
                   f"{cur + 1}.  {EXT_STEPS[cur][0]}")
        p.end()
        return img

    frames, delays = [], []
    for n in range(len(EXT_STEPS)):
        for s in range(1, STEPS + 1):
            frames.append(frame(n, s / STEPS, 1.0))
            delays.append(STEP_MS)
        for pulse in (0.2, 1.0, 0.2, 1.0):
            frames.append(frame(n, 1.0, pulse))
            delays.append(450)
    save_gif(frames, delays, "extension.gif")


# ------------------------------------------------------------------ windows.gif

WIN_STEPS = ["The remote is the main window",
             "A second window opens beside it: casting and your mini apps",
             "Open or hide it with this button"]


def windows():
    """The remote alone, then the second window coming out from beside it, then the button that hides it."""
    RW, SW, GAP, M, CAP, LAB, W = 380, 330, 50, 50, 64, 40, 1060
    src = QImage(path("two", "both.png"))
    with open(path("two", "both-windows.json")) as f:
        geo = json.load(f)
    px, py, pw, ph = geo["panel"]
    sx0, sy0, sw0, sh0 = geo["side"]
    remote, side = rounded(src, RW, geo["panel"]), rounded(src, SW, geo["side"])
    kr, ks = RW / pw, SW / sw0
    H0 = remote.height()
    y0 = M + CAP + 24
    H = y0 + H0 + 26 + LAB + M
    x_alone = (W - RW) // 2
    x_side = (W - (SW + GAP + RW)) // 2
    x_rem = x_side + SW + GAP
    side_y = y0 + (H0 - side.height()) // 2
    accent = QColor(TH.PRESETS["dark"][5])
    bx, by, bw, bh = geo["button"]
    wx, wy, ww, wh = geo["widgets"]

    def ring(p, rect, pulse, radius):
        c = QColor(accent)
        c.setAlpha(int(110 + 145 * pulse))
        p.setPen(QPen(c, 3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, radius, radius)

    def label(p, x, w, text, alpha, bold):
        p.setFont(font(20, bold))
        p.setPen(QColor(255, 255, 255, int(alpha)))
        p.drawText(QRectF(x - 40, y0 + H0 + 26, w + 80, LAB), Qt.AlignmentFlag.AlignCenter, text)

    def frame(step, shown, dim, pulse=1.0, ringed=None):
        """shown: how far the second window is out (0 behind the remote, 1 beside it); dim: its opacity."""
        img, p = canvas(W, H)
        rx = round(x_alone + (x_rem - x_alone) * ease(shown) if shown < 1 else x_rem)
        sx = round(rx - (SW + GAP) * ease(shown) if shown < 1 else x_side)
        if shown > 0:
            p.setOpacity(min(1.0, shown * 1.6) * dim)
            shadow(p, sx, side_y, SW, side.height())
            p.drawImage(sx, side_y, side)
            p.setOpacity(1)
            label(p, sx, SW, "Second window", 200 * min(1.0, shown * 1.6) * dim, False)
            if ringed == "widgets":
                ring(p, QRectF(sx + (wx - sx0) * ks - 6, side_y + (wy - sy0) * ks - 6, ww * ks + 12, wh * ks + 12),
                     pulse, 14)
        shadow(p, rx, y0, RW, H0)
        p.drawImage(rx, y0, remote)
        label(p, rx, RW, "The remote: the main window", 255, True)
        if ringed == "button":
            box = QRectF(rx + (bx - px) * kr - 5, y0 + (by - py) * kr - 5, bw * kr + 10, bh * kr + 10)
            ring(p, box, pulse, box.height() / 2)              # the button is a pill
        p.setFont(font(26, True))
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(M, M, W - 2 * M, CAP), Qt.AlignmentFlag.AlignCenter, f"{step + 1}.  {WIN_STEPS[step]}")
        p.end()
        return img

    frames, delays = [], []

    def add(img, ms):
        frames.append(img)
        delays.append(ms)

    n = 6
    add(frame(0, 0, 1), 1800)                                   # 1: the remote alone
    for s in range(1, n + 1):                                   # 2: it comes out beside it
        add(frame(1, s / n, 1), STEP_MS)
    for pulse in (0.2, 1.0, 0.2):
        add(frame(1, 1, 1, pulse, "widgets"), 550)
    for s in range(1, n + 1):                                   # 3: the button; the window dims
        add(frame(2, 1, 1 - 0.5 * s / n, 1.0, "button"), STEP_MS)
    for pulse in (0.2, 1.0):
        add(frame(2, 1, 0.5, pulse, "button"), 500)
    for s in range(1, n + 1):                                   # hidden with it...
        add(frame(2, 1 - s / n, 0.5, 1.0, "button"), STEP_MS)
    add(frame(2, 0, 0.5, 1.0, "button"), 900)
    for s in range(1, n + 1):                                   # ...and back
        add(frame(2, s / n, 0.5, 1.0, "button"), STEP_MS)
    for pulse in (0.2, 1.0):
        add(frame(2, 1, 0.5, pulse, "button"), 500)
    for s in range(1, n + 1):                                   # round again: back behind the remote
        add(frame(0 if s > n // 2 else 2, 1 - s / n, 0.5), STEP_MS)
    save_gif(frames, delays, "windows.gif", palette_of=9)


TARGETS = {"hero", "extension", "controls", "windows"}


def main():
    app = QApplication(sys.argv)   # noqa: F841
    sys.path.insert(0, HERE)
    ids = order()
    if "--phone" in sys.argv:
        return shoot_phones()
    if "--kde" in sys.argv:
        for pid in ids:
            shoot_kde(pid, path("kde", pid + ".png"))
        return
    want = {a for a in sys.argv[1:] if a in TARGETS} or TARGETS   # e.g. `hero windows`
    if "--reuse" not in sys.argv:
        shoot_all(ids, want)
    if "hero" in want:
        hero(ids)
    if "extension" in want:
        extension()
    if "controls" in want:
        controls()
    if "windows" in want:
        windows()


if __name__ == "__main__":
    main()
