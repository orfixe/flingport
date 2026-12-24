# SPDX-License-Identifier: MIT
"""Not a test by itself: test_widget_engine runs it in a process of its own.

    python widget_keys.py <webview2|qt>

The real page in the real web view on the real panel, walked with Tab, with a stand-in for the TV that counts
what it is sent. On Windows it all happens on a desktop of its own, so neither a window nor the keyboard of
whoever sits at this computer is touched; what is typed are key messages to the page's own window.
Prints JSON: {"steps": …, "sent": what the TV got}."""
import ctypes
import json
import os
import sys
import tempfile
from ctypes import wintypes

ENGINE = sys.argv[1]


def on_own_desktop() -> int:
    """This program again, on a new desktop that nobody sees. Its answer comes through a file."""
    class Startup(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("r1", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR), ("title", wintypes.LPWSTR),
                    *((n, wintypes.DWORD) for n in ("x", "y", "w", "h", "cw", "ch", "fill", "flags")),
                    ("show", wintypes.WORD), ("n2", wintypes.WORD), ("r2", ctypes.c_void_p),
                    ("i", wintypes.HANDLE), ("o", wintypes.HANDLE), ("e", wintypes.HANDLE)]

    class Info(ctypes.Structure):
        _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE), ("pid", wintypes.DWORD), ("tid", wintypes.DWORD)]
    user, kernel = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    user.CreateDesktopW.restype = wintypes.HANDLE
    user.CreateDesktopW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    user.CloseDesktop.argtypes = [wintypes.HANDLE]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    name = f"fling-test-{os.getpid()}"
    desk = user.CreateDesktopW(name, None, None, 0, 0x10000000, None)
    if not desk:
        print("no desktop", ctypes.get_last_error(), file=sys.stderr)
        return 3
    out = os.path.join(tempfile.mkdtemp(prefix="fling-test-"), "out.txt")
    s, i = Startup(), Info()
    s.cb, s.lpDesktop = ctypes.sizeof(s), name
    line = ctypes.create_unicode_buffer(f'"{sys.executable}" "{os.path.abspath(__file__)}" {ENGINE} "{out}"')
    try:
        if not kernel.CreateProcessW(None, line, None, None, False, 0x08000000, None, None, ctypes.byref(s), ctypes.byref(i)):
            print("no process", ctypes.get_last_error(), file=sys.stderr)
            return 3
        if kernel.WaitForSingleObject(i.process, 100_000):
            kernel.TerminateProcess(i.process, 9)
        for h in (i.process, i.thread):
            kernel.CloseHandle(h)
        with open(out, encoding="utf-8") as f:
            text = f.read()
        print(text.strip().splitlines()[-1] if '{"steps"' in text else text, file=sys.stdout if '{"steps"' in text else sys.stderr)
        return 0
    finally:
        user.CloseDesktop(desk)


if sys.platform == "win32" and ENGINE == "webview2" and len(sys.argv) < 3:
    sys.exit(on_own_desktop())
if len(sys.argv) > 2:
    sys.stdout = sys.stderr = open(sys.argv[2], "w", encoding="utf-8", buffering=1)

HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "FLING_PROFILE"):
    os.environ[_k] = HOME
os.environ["FLING_NO_GUARD"] = "1"
os.environ.pop("QT_QPA_PLATFORM", None) if ENGINE == "webview2" else None
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fling_platform as P  # noqa: E402

P.RemoteKeyHook.start = P.GlobalHotkey.start = lambda *a, **k: None          # no hook is ever put into this computer's keyboard
import fling_widgets as W  # noqa: E402
import fling_cardgroups as CG  # noqa: E402
import fling_widgetui as U  # noqa: E402

# Break as a page of its own, the way a module from elsewhere is one; the cards the app draws are test_cardnative's
CG.GROUPS.update({k: g._replace(native=False) for k, g in CG.GROUPS.items()})
FORM = """
Module.register("MMM-Form", { getDom() {
  const d = document.createElement("div"), log = (x) => { d.dataset.log = (d.dataset.log || "") + x; };
  d.id = "form"; d.innerHTML = '<button id="a">A</button><input id="t"><input id="r" type="range" min="0" max="10" value="5"><button id="z" hidden>Z</button><button id="b">B</button>';
  d.querySelector("#a").addEventListener("click", () => log("a")); d.querySelector("#b").addEventListener("click", () => log("b"));
  d.querySelector("#r").addEventListener("change", () => log("r")); return d; } });
"""
SENT: list = []


def main():
    if ENGINE == "qt":
        assert U.prepare_qt([])
    import fling_app as A
    import fling_access as ACC
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    A.State.refresh = A.State.scan = A.State.check_online = lambda *a, **k: None
    A.save_conf = lambda conf: None
    A.T = A.Theme(app, {})
    A.install_focus_ring(app)
    for n in ("tv_key", "tv_text", "tv_typed", "open_on_tv", "toggle_play", "seek"):
        if hasattr(A.State, n):
            setattr(A.State, n, lambda s, *a, n=n, **k: SENT.append([n, *map(str, a)]))
    A.State.remote_ready = property(lambda s: True)
    st = A.State()
    st.catt_ok, st.devices = True, [{"name": "Demo TV", "ip": "192.0.2.20"}]
    st.device = st.devices[0]
    st.adb_ok = st.atv.paired = lambda *a, **k: True
    st.conf.update(compact=False, ext_seen=True, side_window=True)
    lib = W.Library(os.path.join(HOME, "widgets"))
    for r in list(lib.records):
        lib.remove(r["module"])
    lib.install(W.Package({"MMM-Form.js": FORM.encode()}), [], [])
    for name in ("MMM-FlingPortKeys", "MMM-FlingPortBreak"):
        path = next(b for b in W.bundled() if os.path.basename(b) == name)
        pkg = W.Package(W.read_package(path))
        lib.install(pkg, pkg.permissions, [], start=W.bundled_start(path, "en"))
        if name == "MMM-FlingPortKeys":                   # keys of several steps: a single one the remote has isn't shown
            r = next(r for r in lib.records if r["module"] == name)
            r["config"] = {"keys": [{"name": n, "icon": "play", "steps": [{"key": "HOME"}, {"wait": 100}]} for n in ("One", "Two", "Three")]}
    real = U.W.Library
    U.W.Library = lambda *a, **k: lib
    panel = A.Panel(st)
    U.W.Library = real
    panel.show()
    panel.sync()
    cards, steps = panel.widgets.cards, {}

    def until(cond, ms=20000):
        while ms > 0 and not cond():
            QTest.qWait(20)
            ms -= 20
        return bool(cond())

    def ask(card, js):
        got = []
        card.view.run(js, got.append)
        until(lambda: got, 3000)
        return json.loads(got[0]) if got and ENGINE == "webview2" else got[0] if got else None

    def settle(card=None):
        QTest.qWait(150)
        until(lambda: all(c.walking is None for c in cards.values()), 3000)

    def key(vk, shift=False, repeat=False):
        """Through the hook when it would take the key, else to whichever window has the keyboard."""
        h = panel._keyhook
        if h.active and (h.swallow_all or vk in h.keys):
            panel._hook_key(vk, shift, repeat)
        else:
            type_(vk)
        settle()

    def type_(vk, ch=None):
        g, kids = GUI(ctypes.sizeof(GUI)), []             # the page's window is of another process
        user.EnumChildWindows(wintypes.HWND(int(form.view.winId())), EACH(lambda h, _: kids.append(h) or True), 0)
        user.GetGUIThreadInfo(user.GetWindowThreadProcessId(wintypes.HWND(kids[0]), None), ctypes.byref(g))
        steps["window"] = bool(g.focus)
        if ch:                                            # the letter as Windows hands it over
            user.PostMessageW(g.focus, 0x102, ord(ch), 1)
            return
        user.PostMessageW(g.focus, 0x100, vk, 1)
        user.PostMessageW(g.focus, 0x101, vk, 0xC0000001)

    class GUI(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("flags", wintypes.DWORD), *((n, wintypes.HWND) for n in ("active", "focus", "c", "m", "s", "caret")),
                    ("r", wintypes.RECT)]
    user = ctypes.windll.user32 if sys.platform == "win32" else None
    EACH = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM) if user else None
    TAB, ENTER, ESC, RIGHT = 9, 13, 27, 0x27
    form, keys, brk = (cards[n] for n in ("MMM-Form", "MMM-FlingPortKeys", "MMM-FlingPortBreak"))
    try:
        steps["loaded"] = until(lambda: form.there and keys.there and brk.there and ask(form, "!!document.querySelector('#form button')"))
        at = "(document.querySelector('.flingport-focus')||{}).id||''"
        QTest.qWait(500)

        def into(card, back=False):
            for _ in range(120):
                if ACC.current(panel) is card.view:
                    return True
                if ENGINE == "webview2":
                    key(TAB, back)
                else:
                    panel._hook_key(TAB, back, False)
                    settle()
            return False
        steps["into form"], steps["first"] = into(form), ask(form, at)
        steps["ring"] = ask(form, "getComputedStyle(document.querySelector('.flingport-focus')).outlineStyle")
        key(ENTER); key(ENTER, repeat=True); key(ENTER, repeat=True)
        steps["enter"] = ask(form, "document.querySelector('#form').dataset.log")
        key(TAB)
        steps["field"], steps["typing"] = ask(form, at), form.typing
        steps["page has the keyboard"] = ask(form, "document.hasFocus()")
        steps["hook off"] = not panel._keyhook.active
        if user:
            for vk in (0x57, 0x41, 0x53, 0x44, 0x20, 0x31, 0x51, 0x4D):      # W A S D, Space, 1, Q, M: on any layout
                type_(vk)
            for ch in "цфыв":
                type_(0, ch)
            for vk in (0x25, 0x26, 0x24, 0x25, 0x23, 0x08):                  # arrows, Home, End, Backspace
                type_(vk)
            QTest.qWait(400)
            steps["typed"] = ask(form, "document.querySelector('#t').value")
            steps["sent while typing"] = list(SENT)
            type_(TAB)                                  # the browser's own Tab, out of the field
            QTest.qWait(500)
            steps["after field"], steps["typing after"], steps["hook on"] = ask(form, at), form.typing, panel._keyhook.active
            key(RIGHT)
            steps["slider"] = ask(form, "document.querySelector('#r').value")
            key(TAB)
            steps["last"] = ask(form, at)
            key(TAB)
            steps["out"], steps["mark gone"] = ACC.current(panel) is not form.view, ask(form, at) == ""
            key(TAB, shift=True)
            steps["back in"] = [ACC.current(panel) is form.view, ask(form, at)]
            key(TAB, shift=True); key(TAB, shift=True)
            steps["field again"] = [ask(form, at), form.typing]
            type_(ESC)
            QTest.qWait(700)
            steps["esc leaves the field"] = [form.typing, panel.isVisible(), ACC.current(panel) is form.view]
            key(ESC)
            steps["esc leaves the card"] = [ACC.current(panel) is None, panel.isVisible(), ask(form, at)]
        steps["into own"] = into(brk)
        for _ in range(12):
            if ask(brk, "(document.querySelector('.flingport-focus')||{}).ariaPressed!=null&&document.querySelector('.flingport-focus').hasAttribute('data-escape')"):
                break
            key(TAB)
        key(ENTER)
        steps["own open"] = ask(brk, "!!document.querySelector('[data-escape=\"1\"]')")
        key(ESC)
        steps["own closed"] = [ask(brk, "!!document.querySelector('[data-escape=\"1\"]')"), ACC.current(panel) is brk.view, panel.isVisible()]
        steps["keys"] = ask(keys, "[...document.querySelectorAll('button')].filter((b)=>b.getClientRects().length).length")
    except Exception as e:
        steps["error"] = repr(e)
    print(json.dumps({"steps": steps, "sent": SENT}, ensure_ascii=True), flush=True)
    os._exit(0)


main()
