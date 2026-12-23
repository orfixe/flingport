# SPDX-License-Identifier: MIT
"""Casting from Linux: the firewall's message, programs FlingPort fetches, the update's file and command, a TV
window left by a killed FlingPort, a file sent while another plays. Made-up systems, runs on Windows too.
Run: python -m unittest discover -s desktop/tests"""
import io
import os
import sys
import tarfile
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_library import APP, Base, touch  # noqa: E402

import fling_app as F  # noqa: E402
import fling_firewall as W  # noqa: E402
import fling_platform as P  # noqa: E402
import fling_tools as T  # noqa: E402
import fling_update as U  # noqa: E402

LOST = "Error: Chromecast failed to load media (error code 104)."


def linux():
    return mock.patch.multiple(P, IS_WIN=False, IS_MAC=False, IS_LINUX=True)


class Firewall(Base):
    def test_ufw_is_seen_without_root(self):
        os.makedirs(os.path.join(self.lib, "etc", "ufw"))
        conf = os.path.join(self.lib, "etc", "ufw", "ufw.conf")
        for text, on in (("# x\nENABLED=yes\nLOGLEVEL=low\n", "ufw"), ("#ENABLED=yes\nENABLED=no\n", "")):
            with open(conf, "w") as f:
                f.write(text)
            with mock.patch.object(P, "run", side_effect=OSError):
                self.assertEqual(W._linux_firewall(self.lib), on)

    def test_only_this_tv_is_let_in(self):
        self.assertEqual(W.command("ufw", "192.0.2.50"),
                         "sudo ufw allow proto tcp from 192.0.2.50 to any port 32768:65535")
        self.assertIn('source address="192.0.2.50"', W.command("firewalld", "192.0.2.50"))
        self.assertEqual(W.command("ufw", "192.0.2.50; reboot"), "")

    def test_said_only_after_a_failure(self):
        with linux(), mock.patch.object(W, "_linux_firewall", lambda: "ufw"):
            self.assertIsNone(W.check())
            self.assertEqual(W.check(failed=True)["name"], "ufw")

    def cast(self, error):
        st = self.state()
        st.adb_ok = lambda: False
        st.adb_push = lambda *a, **k: None
        st.ip = "192.0.2.50"
        m = st.media
        m.items, m.order, m.pos, m.phase = [{"src": touch(self.lib, "film.mp4")}], [0], 0, "playing"
        with linux(), mock.patch.object(W, "_linux_firewall", lambda: "ufw"):
            m._exited(m.gen, m.items[0], "video", 1, error)
        return st.last_error

    def test_the_message_and_its_button(self):
        msg = self.cast(LOST)
        self.assertTrue(W.said(msg))
        self.assertNotIn("Windows", msg)
        words, do = W.button(msg)
        self.assertEqual(words, "Скопировать команду")
        do()
        self.assertEqual(APP.clipboard().text(), W.command("ufw", "192.0.2.50"))

    def test_a_tv_that_is_off_is_not_the_firewalls_fault(self):
        self.assertFalse(W.said(self.cast("Error: No device found at 192.0.2.50.")))

    def test_a_tv_that_took_the_order_and_gave_up(self):
        self.assertTrue(W.said(self.cast("Casting local file /x/film.mp4...\nError: Waiting for the media session to "
                                         "become active timed out after 30 seconds")))


class Programs(unittest.TestCase):
    def test_links_beside_the_file_only(self):
        made = []
        with tempfile.TemporaryDirectory() as d:
            real = os.path.join(d, "libav.so.63.1")
            open(real, "w").close()
            at = lambda n: os.path.join(d, n)
            with mock.patch.object(T.os, "symlink", lambda to, where: made.append((to, os.path.basename(where)))):
                T._link_names(d, [(at("libav.so.63"), "libav.so.63.1"), (at("a"), "../x"), (at("b"), "/etc/passwd"),
                                  (at("c"), "nothing"), (at("d"), "..")])
        self.assertEqual(set(made), {("libav.so.63.1", "libav.so.63")})

    @unittest.skipIf(os.name == "nt", "links need rights on Windows")
    def test_an_archive_with_links(self):
        with tempfile.TemporaryDirectory() as d:
            arc = os.path.join(d, "x.tar.xz")
            with tarfile.open(arc, "w:xz") as t:
                for name, to in (("p/lib/libav.so", "libav.so.63"), ("p/lib/libav.so.63", "libav.so.63.1"),
                                 ("p/lib/bad", "../../../etc/passwd")):
                    i = tarfile.TarInfo(name)
                    i.type, i.linkname = tarfile.SYMTYPE, to
                    t.addfile(i)
                i = tarfile.TarInfo("p/lib/libav.so.63.1")
                i.size = 2
                t.addfile(i, io.BytesIO(b"ok"))
            out = os.path.join(d, "out")
            T._unpack(arc, out, T.Job("ffmpeg", "install"))
            self.assertEqual(open(os.path.join(out, "p", "lib", "libav.so")).read(), "ok")
            self.assertFalse(os.path.lexists(os.path.join(out, "p", "lib", "bad")))

    def test_no_x86_build_for_another_processor(self):
        for m, name in (("x86_64", "scrcpy-linux-x86_64-"), ("aarch64", None), ("armv7l", None), ("riscv64", None)):
            with linux(), mock.patch("platform.machine", return_value=m):
                self.assertEqual(P.scrcpy_asset_prefix(), name)

    def test_the_command_of_this_linux(self):
        def has(*names):
            return mock.patch.object(P.shutil, "which", lambda n: "/usr/bin/" + n if n in names else None)
        text = "x (sudo apt install adb)"
        with linux():
            with has("pacman"):
                self.assertEqual(P.from_packages(text), "x (sudo pacman -S android-tools)")
                self.assertEqual(P.from_packages("(sudo apt install scrcpy)"), "(sudo pacman -S scrcpy)")
            with has("apt-get", "dnf"):
                self.assertEqual(P.from_packages(text), text)


class Update(unittest.TestCase):
    REL = {"version": "1.0.0", "page": U.WEB + "/releases/tag/v1.0.0",
           "assets": {"Flingport-Setup-1.0.0-linux.run":
                      U.WEB + "/releases/download/v1.0.0/Flingport-Setup-1.0.0-linux.run"}}

    def step(self, rel=None, app_dir=None, here=True, down="Downloads"):
        with tempfile.TemporaryDirectory() as home, linux(), mock.patch.dict(os.environ), \
                mock.patch.object(P, "HOME", home), \
                mock.patch.object(P, "downloads_dir", lambda: home + "/" + down):
            os.environ.pop("FLING_APP_DIR", None)
            if app_dir:
                os.environ["FLING_APP_DIR"] = app_dir
            f = os.path.join(home, ".local", "share", "fling", "fling_update.py") if here else U.__file__
            with mock.patch.object(U, "__file__", f), mock.patch.object(os.path, "join", lambda *a: "/".join(a)):
                return U.linux_step(rel or self.REL)

    def test_the_file_and_one_command(self):
        url, cmd = self.step()
        self.assertTrue(url.endswith("/v1.0.0/Flingport-Setup-1.0.0-linux.run"))
        self.assertEqual(cmd, "bash ~/Downloads/Flingport-Setup-1.0.0-linux.run")
        self.assertEqual(self.step(down="My files")[1], "bash ~/'My files/Flingport-Setup-1.0.0-linux.run'")

    def test_other_installs_go_to_the_page(self):
        self.assertIsNone(self.step(app_dir="/opt/flingport/app"))
        self.assertIsNone(self.step(here=False))
        self.assertIsNone(self.step({**self.REL, "assets": {}}))
        self.assertIsNone(self.step({**self.REL, "assets": {"Flingport-Setup-1.0.0-linux.run": "https://example.org/x"}}))


class LeftWindow(unittest.TestCase):
    def test_only_a_scrcpy_whose_flingport_is_gone(self):
        with tempfile.TemporaryDirectory() as proc:
            def one(pid, env, cmd):
                os.mkdir(os.path.join(proc, pid))
                for name, b in (("environ", env), ("cmdline", cmd)):
                    with open(os.path.join(proc, pid, name), "wb") as f:
                        f.write(b)
            one("10", b"A=1\0", b"python\0fling_app.py\0")
            one("11", b"FLING_OWNER=10\0", b"/usr/bin/scrcpy\0-s\0")
            one("12", b"X=1\0FLING_OWNER=9\0", b"/usr/bin/scrcpy\0-s\0")
            one("13", b"FLING_OWNER=9\0", b"adb\0")
            one("14", b"X=1\0", b"scrcpy\0")
            killed = []
            self.assertEqual(P._reap_linux(proc, lambda pid, sig: killed.append(pid)), 1)
            self.assertEqual(killed, [12])


class SecondFile(unittest.TestCase):
    def test_the_old_ones_end_is_not_the_new_ones(self):
        try:
            from catt import controllers as C
        except ImportError:
            self.skipTest("catt lives in a Python of its own")
        import fling_cast_files as CF
        mc = NS(status=None)
        with mock.patch.object(C, "MediaStatusListener", C.MediaStatusListener), \
                mock.patch.object(C.DefaultCastController, "play_media_url", lambda self, url, **kw: None):
            CF.own_session()
            c = NS(_cast=NS(media_controller=mc))
            C.DefaultCastController.play_media_url(c, "http://192.0.2.10/new")
            say = lambda state, why=None, url="http://192.0.2.10/new": NS(player_state=state, idle_reason=why, content_id=url)
            mc.status = say("PLAYING", url="old")
            w = C.MediaStatusListener("PLAYING", ["UNKNOWN", "IDLE"])
            w.new_media_status(say("IDLE", "INTERRUPTED"))
            self.assertFalse(w.wait_for_states(0))
            w.new_media_status(say("PLAYING"))
            w.new_media_status(say("IDLE", "INTERRUPTED"))            # now it is the new one that was replaced
            self.assertTrue(w.wait_for_states(0))
            C.DefaultCastController.play_media_url(c, "http://192.0.2.10/third")
            w = C.MediaStatusListener("PLAYING", ["UNKNOWN", "IDLE"])
            w.new_media_status(say("IDLE", "ERROR"))
            self.assertTrue(w.wait_for_states(0))


if __name__ == "__main__":
    unittest.main()
