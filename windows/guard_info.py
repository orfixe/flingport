# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Gives fling-guard.exe FlingPort's name, version and icon: Task Manager showed a bare "fling-guard.exe",
like a program of somebody else. Run by build.ps1 with the build's Python, before the file list is made and signed.

    guard_info.py <fling-guard.exe> <version> <fling.ico>"""
import os
import re
import sys

from PyInstaller import config
from PyInstaller.utils.win32 import icon, versioninfo as V


def info(ver: str) -> V.VSVersionInfo:
    nums = tuple((*(int(n) for n in re.findall(r"\d+", ver)[:3]), 0, 0, 0, 0)[:4])
    texts = {"CompanyName": "FlingPort for Windows (port by orfixe)", "FileDescription": "FlingPort Guard", "FileVersion": ver,
             "ProductName": "FlingPort", "ProductVersion": ver, "OriginalFilename": "fling-guard.exe"}
    return V.VSVersionInfo(ffi=V.FixedFileInfo(filevers=nums, prodvers=nums), kids=[
        V.StringFileInfo([V.StringTable("040904B0", [V.StringStruct(k, v) for k, v in texts.items()])]),
        V.VarFileInfo([V.VarStruct("Translation", [1033, 1200])])])


if __name__ == "__main__":
    exe, ver, ico = sys.argv[1:4]
    config.CONF["workpath"] = os.path.dirname(os.path.abspath(ico))
    icon.CopyIcons(exe, [ico])
    V.write_version_info_to_executable(exe, info(ver))
