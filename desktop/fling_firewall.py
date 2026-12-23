# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Does Windows Firewall keep the TV away from the files FlingPort serves?

A file from this computer is fetched by the TV: the TV connects to the computer. Windows asks about that
once. "Cancel", or any answer without admin rights, leaves a block rule that stays until it is changed, and
Windows doesn't ask again (learn.microsoft.com: Windows Firewall rules, "Applications rules"). The remote
goes on working, so nothing pointed at the firewall.

Linux: ufw and firewalld ask nothing at all, a TV simply gets no answer. Their rules can't be read without the
password, so only "it is on" is known. That counts when the TV took the order and never came for the file; the
person gets the one command that lets this TV in.

Only reads, needs no admin rights and changes nothing: the person changes it on Windows' own page, which
open_settings() brings up. Rules come from the registry: netsh prints them in Windows' language and takes seconds.
"""
from __future__ import annotations

import ipaddress
import os
import re
import sys

import fling_platform as P

_POLICY = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy"
_RULES = (_POLICY + r"\FirewallRules", _POLICY + r"\Mdm\FirewallRules",
          r"SOFTWARE\Policies\Microsoft\WindowsFirewall\FirewallRules")
# INetFwPolicy2.CurrentProfileTypes → (the name in a rule, the settings' key)
_PROFILES = {1: ("Domain", "DomainProfile"), 2: ("Private", "StandardProfile"), 4: ("Public", "PublicProfile")}
# a block rule with anything else in it (a port, an address, a service…) may not concern us: not counted
_PLAIN = {"action", "active", "dir", "protocol", "profile", "app", "name", "desc", "embedctxt", "defer", "edge"}
_FILE_PORTS = (45000, 65535)                   # catt's file server and the DLNA one listen in here

PHRASES = [
    ("Брандмауэр Windows не пускает ТВ к файлам на этом компьютере. Откройте его, нажмите «Изменить параметры» "
     "и отметьте «{name}» и рядом колонку «{net}».",
     "Windows Firewall keeps the TV away from the files on this computer. Open it, press “Change settings”, "
     "then tick “{name}” and the “{net}” box beside it."),
    ("Брандмауэр Windows блокирует все входящие подключения, и файлы с этого компьютера не доходят до ТВ. "
     "Выключите эту блокировку.",
     "Windows Firewall blocks all incoming connections, so files from this computer don't reach the TV. "
     "Turn that blocking off."),
    ("Открыть брандмауэр Windows", "Open Windows Firewall"),
    ("Похоже, ТВ не пускает брандмауэр этого компьютера ({name}). Выполните в терминале и отправьте файл ещё раз: {cmd}",
     "It looks like this computer's firewall ({name}) keeps the TV out. Run this in a terminal, then send the file "
     "again: {cmd}"),
    ("Скопировать команду", "Copy the command"),
    ("Частная", "Private"), ("Публичная", "Public"),
]


def parse(rule: str) -> dict[str, list[str]]:
    """ "v2.10|Action=Block|Dir=In|Profile=Public|App=C:\\…|" → {"action": ["Block"], …}"""
    out: dict[str, list[str]] = {}
    for part in rule.split("|")[1:]:
        k, eq, v = part.partition("=")
        if eq:
            out.setdefault(k.lower(), []).append(v)
    return out


def _path(p: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.expandvars(p)))


def _ports_reach(r: dict) -> bool:
    """The rule has no local ports, or some of ours."""
    given = [v for k, vs in r.items() if k.startswith("lport") for v in vs]
    if not given:
        return True
    for v in given:
        a, _, b = v.partition("-")
        if a.isdigit() and int(a) <= _FILE_PORTS[1] and int(b if b.isdigit() else a) >= _FILE_PORTS[0]:
            return True
    return False


def judge(rules, apps, profile: str) -> tuple[str, str]:
    """("allow" | "block" | "none", the name on Windows' list) for incoming TCP to `apps` on this kind of
    network. "none": no rule either way, so Windows' default holds, and that is to block. As in Windows,
    a block rule beats every allow rule."""
    apps = {_path(a) for a in apps}
    found, name = "none", ""
    for text in rules:
        r = parse(text)
        if [v.lower() for v in r.get("dir", [])] != ["in"] or r.get("active", ["TRUE"])[0].upper() != "TRUE":
            continue
        if r.get("protocol", ["6"])[0] not in ("6", "256", "*"):
            continue
        ours = "app" in r and _path(r["app"][0]) in apps
        if "app" in r and not ours or "svc" in r or any(k.startswith("apppkgid") for k in r):
            continue
        if ours:
            name = name or r.get("name", [""])[0]
        if "profile" in r and profile not in r["profile"]:
            continue
        action = r.get("action", [""])[0].lower()
        if action == "block" and ours and not set(r) - _PLAIN:
            return "block", r.get("name", [""])[0]
        if action != "block" and _ports_reach(r):
            found = "allow"
    return found, name


def _apps() -> set[str]:
    """The programs that serve files: Fling.exe itself, or this Python when run from source."""
    return {sys.executable} if P.FROZEN else {sys.executable, getattr(sys, "_base_executable", sys.executable)}


def _read_rules() -> list[str]:
    import winreg as W
    out = []
    for key in _RULES:
        try:
            with W.OpenKey(W.HKEY_LOCAL_MACHINE, key) as k:
                for i in range(W.QueryInfoKey(k)[1]):
                    v = W.EnumValue(k, i)[1]
                    if isinstance(v, str):
                        out.append(v)
        except OSError:                              # no such policy here
            pass
    return out


def _setting(profile_key: str, name: str) -> int | None:
    import winreg as W
    for root in (r"SOFTWARE\Policies\Microsoft\WindowsFirewall", _POLICY):     # a policy wins
        try:
            with W.OpenKey(W.HKEY_LOCAL_MACHINE, root + "\\" + profile_key) as k:
                return int(W.QueryValueEx(k, name)[0])
        except (OSError, ValueError, TypeError):
            pass
    return None


def _active_profiles() -> int:
    """INetFwPolicy2.CurrentProfileTypes: the kinds of the networks connected now (1 | 2 | 4), 0: not told."""
    import ctypes
    import uuid
    ole = ctypes.OleDLL("ole32")
    begun = ctypes.windll.ole32.CoInitializeEx(None, 0) in (0, 1)       # else: this thread has COM already
    obj = ctypes.c_void_p()
    try:
        cls = uuid.UUID("e2b3c97f-6ae1-41ac-817a-f6f92166d7dd").bytes_le
        iid = uuid.UUID("98325047-c671-4174-8d81-defcd3f03186").bytes_le
        ole.CoCreateInstance(cls, None, 1, iid, ctypes.byref(obj))
        table = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        kinds = ctypes.c_long()
        # 0–2 IUnknown, 3–6 IDispatch, 7 get_CurrentProfileTypes
        ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, ctypes.POINTER(ctypes.c_long))(table[7])(
            obj, ctypes.byref(kinds))
        return kinds.value
    except OSError:
        return 0
    finally:
        if obj:
            table = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(obj)
        if begun:
            ctypes.windll.ole32.CoUninitialize()


def _linux_firewall(root: str = "/") -> str:
    """"ufw", "firewalld" or "": which one is on, as far as a user may know."""
    try:
        with open(os.path.join(root, "etc/ufw/ufw.conf"), encoding="utf-8", errors="replace") as f:
            if re.search(r"^\s*ENABLED\s*=\s*[\"']?yes", f.read(1 << 16), re.M | re.I):
                return "ufw"
    except OSError:
        pass
    try:
        if P.run(["systemctl", "is-active", "--quiet", "firewalld"], capture_output=True, timeout=3).returncode == 0:
            return "firewalld"
    except Exception:                                # no systemd here
        pass
    return ""


def command(name: str, tv: str) -> str:
    """What lets this one TV fetch files, and nothing else: the ports FlingPort's file servers get from the system."""
    ports = (32768, 65535)
    try:
        tv = str(ipaddress.IPv4Address(tv))
    except ValueError:
        return ""
    if name == "ufw":
        return "sudo ufw allow proto tcp from %s to any port %d:%d" % (tv, *ports)
    rule = 'rule family="ipv4" source address="%s" port port="%d-%d" protocol="tcp" accept' % (tv, *ports)
    return f"sudo firewall-cmd --permanent --add-rich-rule='{rule}' && sudo firewall-cmd --reload"


def check(failed: bool = False) -> dict | None:
    """What stands between the TV and our files: {"kind": "block" | "none" | "all", "name", "net"}; None: nothing
    seen, or it can't be told. ~10 ms, on any thread.

    failed: a file has just not reached the TV. Then a missing permission counts too, and so does a block on one
    of several networks. Unasked (the diagnostics) only what is certain: a block on every connected network."""
    if P.IS_LINUX:
        name = _linux_firewall() if failed else ""
        return {"kind": "linux", "name": name, "net": ""} if name else None
    if not P.IS_WIN:
        return None
    try:
        now = _active_profiles()
        kinds = [v for bit, v in _PROFILES.items() if now & bit]
        rules = _read_rules()
        if not kinds or not rules:
            return None
        seen = []
        for net, key in kinds:
            if _setting(key, "EnableFirewall") == 0:
                seen.append(None)
            elif _setting(key, "DoNotAllowExceptions") == 1:
                seen.append({"kind": "all", "name": "", "net": net})
            else:
                kind, name = judge(rules, _apps(), net)
                # from source the server may run in another Python than ours: a missing rule tells nothing
                bad = kind == "block" or (kind == "none" and failed and P.FROZEN)
                seen.append({"kind": kind, "name": name, "net": net} if bad else None)
        bad = [s for s in seen if s]
        return bad[0] if bad and (failed or len(bad) == len(seen)) else None
    except Exception as e:                           # a hint must never break a cast
        print("firewall:", repr(e), flush=True)
        return None


def text(found: dict | None, tr, tv: str = "") -> str:
    """check()'s answer in plain words, translated; "" for None. tv: the address of the TV that didn't come."""
    if not found:
        return ""
    if found["kind"] == "linux":
        cmd = command(found["name"], tv)
        if not cmd:
            return ""
        s = tr(PHRASES[3][0]).format(name=found["name"], cmd=cmd)
        SAID.add(s)
        COMMANDS[s] = cmd
        return s
    if found["kind"] == "all":
        s = tr(PHRASES[1][0])
    else:
        net = tr("Публичная" if found["net"] == "Public" else "Частная")
        s = tr(PHRASES[0][0]).format(name=found["name"] or os.path.basename(sys.executable), net=net)
    SAID.add(s)
    return s


SAID: set[str] = set()            # messages of ours, so that the panel can put the button under them


COMMANDS: dict[str, str] = {}     # Linux: message → the command in it


def said(msg: str | None) -> bool:
    return bool(msg) and msg in SAID


def button(msg: str | None) -> tuple:
    """(its words, what it does) for the button under a message of ours."""
    cmd = COMMANDS.get(msg or "")
    if not cmd:
        return "Открыть брандмауэр Windows", open_settings

    def copy():
        from PyQt6.QtWidgets import QApplication
        QApplication.clipboard().setText(cmd)
    return "Скопировать команду", copy


def open_settings() -> None:
    """Windows' own "Allowed apps" page. Its "Change settings" asks for the admin's consent itself."""
    if not P.IS_WIN:
        return
    exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "control.exe")
    try:                             # learn.microsoft.com: Canonical Names of Control Panel Items
        os.startfile(exe, "open", "/name Microsoft.WindowsFirewall /page pageConfigureApps")
    except OSError as e:
        print("firewall page:", e, flush=True)
