# SPDX-License-Identifier: MIT
"""adb for this computer: Google's Linux zip is x86-64 only, so an ARM Linux (a Raspberry Pi) is told
to take adb from its packages instead of getting a program that can't start. No network.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_NO_GUARD", "1")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import fling_platform as P  # noqa: E402
import fling_tools as T  # noqa: E402

REPO_XML = b"""<?xml version="1.0"?>
<sdk:sdk-repository xmlns:sdk="http://schemas.android.com/sdk/android/repo/repository2/03">
  <remotePackage path="platform-tools">
    <revision><major>37</major><minor>0</minor><micro>1</micro></revision>
    <channelRef ref="channel-0"/>
    <archives>
      <archive><complete><size>10</size><checksum type="sha1">AA</checksum>
        <url>platform-tools_r37.0.1-linux.zip</url></complete><host-os>linux</host-os></archive>
      <archive><complete><size>11</size><checksum type="sha1">BB</checksum>
        <url>platform-tools_r37.0.1-win.zip</url></complete><host-os>windows</host-os></archive>
      <archive><complete><size>12</size><checksum type="sha1">CC</checksum>
        <url>platform-tools_r37.0.1-darwin.zip</url></complete><host-os>macosx</host-os></archive>
    </archives>
  </remotePackage>
</sdk:sdk-repository>"""


class AdbForThisProcessor(unittest.TestCase):
    def latest(self, *, win=False, mac=False, linux=False, machine="x86_64"):
        self.asked = []

        def get(url, timeout=30):
            self.asked.append(url)
            return REPO_XML
        with mock.patch.object(P, "IS_WIN", win), mock.patch.object(P, "IS_MAC", mac), \
                mock.patch.object(P, "IS_LINUX", linux), mock.patch("platform.machine", return_value=machine), \
                mock.patch.object(T, "_get_bytes", side_effect=get):
            return T._platform_tools_latest()

    def test_linux_on_arm_is_sent_to_its_packages_and_nothing_is_downloaded(self):
        for machine in ("aarch64", "armv7l", "riscv64"):
            with self.assertRaises(T.ToolError) as e:
                self.latest(linux=True, machine=machine)
            self.assertIn("sudo apt install adb", str(e.exception))
            self.assertEqual(self.asked, [])

    def test_linux_on_x86_64_gets_googles_zip(self):
        for machine in ("x86_64", "AMD64"):
            rel = self.latest(linux=True, machine=machine)
            self.assertEqual((rel.version, rel.name, rel.sha1), ("37.0.1", "platform-tools_r37.0.1-linux.zip", "aa"))

    def test_windows_and_the_mac_on_arm_keep_googles_zip(self):
        # Windows 11 on ARM runs Google's x86 adb.exe, and the Mac zip is built for both processors
        self.assertEqual(self.latest(win=True, machine="ARM64").name, "platform-tools_r37.0.1-win.zip")
        self.assertEqual(self.latest(mac=True, machine="arm64").name, "platform-tools_r37.0.1-darwin.zip")

    def test_the_message_has_its_english(self):
        ru = "Google не выпускает adb для этого процессора — установите его из пакетов (sudo apt install adb)"
        self.assertIn("apt install adb", dict(T.EN_PHRASES)[ru])


if __name__ == "__main__":
    unittest.main()
