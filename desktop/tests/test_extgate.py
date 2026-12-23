# SPDX-License-Identifier: MIT
"""Only the browser extension the person allowed uses FlingPort (fling_extgate)."""
import http.client
import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PyQt6.QtWidgets import QApplication  # noqa: E402

APP = QApplication.instance() or QApplication([])
import fling_app as F  # noqa: E402
import fling_bridge as B  # noqa: E402
import fling_extgate as G  # noqa: E402
import fling_peer as PEER  # noqa: E402

FOLDER = r"C:\Users\Demo\AppData\Local\Programs\Fling\extension\chrome"
OTHER = "chrome-extension://" + "a" * 32
EDGE = "Mozilla/5.0 Chrome/159.0 Safari/537.36 Edg/159.0"
POST = {"X-Fling": "1", "Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "cors", "User-Agent": EDGE}
GET = {"Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "cors", "User-Agent": EDGE}


class Gate(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.state = SimpleNamespace(conf={}, changed=mock.Mock())
        p = mock.patch.object(F, "save_conf")
        p.start(); self.addCleanup(p.stop)
        p = mock.patch.object(G, "NAMELESS_MS", 0)           # asked at once: these requests come on the server's thread
        p.start(); self.addCleanup(p.stop)

        def handler(path, body):
            self.calls.append(path)
            return {"ok": True, "title": "Film"}
        self.gate = handler.gate = G.Gate(self.state, lambda f: f(), FOLDER)
        self.asked = []
        self.gate.ask = lambda who, name: self.asked.append((who, name))
        self.br = B.BrowserBridge(handler, lambda f: f(), port=0)
        self.assertTrue(self.br.start())
        self.addCleanup(self.br.stop)

    def req(self, method, path, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.br.port, timeout=5)
        c.request(method, path, headers={"Host": f"127.0.0.1:{self.br.port}", **(headers or {})})
        r = c.getresponse()
        d = json.loads(r.read() or b"null")
        c.close()
        return r.status, d

    def read(self):
        """The older extension's GET of the status → 200, or 403 when it was refused. The refusal comes as a good answer,
        the only one whose error that extension shows: nothing of FlingPort's own may be in it."""
        before = len(self.calls)
        st, d = self.req("GET", "/v1/status", GET)
        if "code" not in d:
            self.assertEqual(len(self.calls), before + 1)
            return st
        self.assertEqual((st, d.pop("version"), d.pop("os"), d.pop("error")), (200, F.VERSION, F.P.OS_NAME, F.tr(G.EN[5][0])))
        self.assertEqual(d, {"ok": True, "app": "fling", "code": "not_allowed", "device": None, "devices": [], "scanning": True})
        self.assertEqual(len(self.calls), before)
        return 403

    def test_the_id_chrome_makes_from_a_folder(self):
        """Measured in Edge 159: an extension loaded from this folder said this ID."""
        self.assertEqual(G.unpacked_id(r"c:\x", True), G.unpacked_id(r"C:\x", True))
        self.assertRegex(G.unpacked_id(FOLDER, True), r"^[a-p]{32}$")

    @unittest.skipUnless(os.name == "nt", "a Windows folder")
    def test_its_own_extension_is_never_asked_about(self):
        own = "chrome-extension://" + G.unpacked_id(FOLDER, True)
        self.assertEqual(self.req("POST", "/v1/action", {**POST, "Origin": own})[0], 200)
        self.assertEqual((self.asked, len(self.state.conf["ext_allowed"])), ([], 1))

    def test_a_stranger_does_nothing_and_learns_nothing(self):
        for path in ("/v1/action", "/v1/tab", "/v1/status", "/v1/recent"):
            st, d = self.req("POST", path, {**POST, "Origin": OTHER})
            self.assertEqual((st, d["code"]), (403, "not_allowed"))
            self.assertNotIn("title", d)
        for path in ("/v1/recent", "/v1/actions"):
            self.assertEqual(self.req("GET", path, GET)[0], 403)
        self.assertEqual(self.read(), 403)
        self.assertEqual(self.req("GET", "/v1/ping", GET), (200, {"ok": True, "app": "fling"}))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.asked[0], ("a" * 32, "Edge"))

    def test_allowed_then_refused_then_asked_again(self):
        self.gate._keep("ext_allowed", "a" * 32)
        self.assertEqual(self.req("POST", "/v1/action", {**POST, "Origin": OTHER})[0], 200)
        self.gate._keep("ext_denied", "a" * 32)
        self.assertEqual(self.state.conf["ext_allowed"], [])
        st, d = self.req("POST", "/v1/action", {**POST, "Origin": OTHER})
        self.assertEqual((st, d["answered"]), (403, True))        # the extension says where to change it
        self.assertEqual(self.asked, [])                          # said no: not asked at every press
        self.gate.forget()
        self.assertFalse(self.req("POST", "/v1/action", {**POST, "Origin": OTHER})[1]["answered"])
        self.assertEqual(len(self.asked), 1)

    def test_the_older_extension_reads_until_the_newer_one_comes(self):
        self.gate._keep("ext_allowed", "a" * 32)
        self.assertEqual(self.read(), 200)
        self.assertEqual(self.req("POST", "/v1/status", {**POST, "Origin": OTHER})[0], 200)
        self.assertEqual(self.read(), 403)

    def test_an_older_extension_that_only_reads_is_asked_about(self):
        """0.13.6's extension with "tell FlingPort the open tab" off sends GETs alone: it was refused for
        good, and told to press "Allow" in a window that never came."""
        self.assertEqual(self.read(), 403)
        self.assertEqual(self.asked, [(G.NAMELESS, "Edge")])
        self.gate._keep("ext_denied", G.NAMELESS)
        self.assertEqual(self.read(), 403)
        self.assertEqual(len(self.asked), 1)
        self.gate._keep("ext_allowed", G.NAMELESS)
        self.assertEqual(self.read(), 200)
        self.assertEqual(self.req("POST", "/v1/action", {**POST, "Origin": OTHER})[0], 403)      # that yes is for reading
        self.gate._save(ext_named=True)
        self.assertEqual(self.read(), 403)

    def test_no_question_without_a_name_when_the_name_comes_right_after(self):
        """The older extension's popup reads (GET) before it tells the tab (POST): FlingPort asked about its own
        extension, or asked twice about one."""
        from PyQt6.QtTest import QTest
        with mock.patch.object(G, "NAMELESS_MS", 50):
            for allowed, asked in (([], [G.NAMELESS]), (["a" * 32], [])):
                self.state.conf.clear()
                self.asked.clear()
                self.assertFalse(self.gate.check(G.NAMELESS, EDGE))
                self.assertFalse(self.gate.check(G.NAMELESS, EDGE))        # the popup reads every second
                self.assertEqual(self.asked, [])
                self.state.conf["ext_allowed"] = allowed
                QTest.qWait(200)
                self.assertEqual([w for w, _ in self.asked], asked)

    def test_the_question_without_a_name_shows_no_empty_id(self):
        gate = G.Gate(self.state, lambda f: f())
        gate.ask(G.NAMELESS, "Chrome")
        self.assertNotIn(G.NAMELESS, gate._box.informativeText().splitlines()[-1][-3:])
        self.assertNotIn("\n\n", gate._box.informativeText())
        gate._box.close()
        APP.processEvents()

    @unittest.skipUnless(os.name == "nt", "Windows paths")
    def test_its_own_folder_written_another_way(self):
        with tempfile.TemporaryDirectory() as d:
            real = os.path.join(os.path.realpath(d), "Fling", "extension", "chrome")
            os.makedirs(real)
            for said in (real, real.lower(), real.upper(), real[0].lower() + real[1:]):
                self.assertIn(G.unpacked_id(real, True), G.own_ids(said), said)

    def test_a_local_tool_is_not_a_browser(self):
        self.assertEqual(self.req("GET", "/v1/status")[0], 200)
        self.assertEqual(self.req("POST", "/v1/action", {"X-Fling": "1"})[0], 200)

    def test_a_browser_without_its_marks_is_an_extension_in_disguise(self):
        """declarativeNetRequest removes Origin and Sec-Fetch-*: seen in Edge 159 and Firefox 162."""
        self.gate._keep("ext_allowed", "a" * 32)
        for exe in ("msedge", "firefox"):
            with mock.patch.object(PEER, "program", return_value=exe):
                self.assertEqual(self.req("GET", "/v1/ping")[1].get("title"), None)
                self.assertEqual(self.req("GET", "/v1/status")[0], 403)
                self.assertEqual(self.req("POST", "/v1/action", {"X-Fling": "1"})[0], 403)
        self.assertEqual((self.calls, self.asked), ([], []))

    def test_no_question_about_a_name_that_was_taken_away(self):
        with mock.patch.object(PEER, "program", return_value="chrome"):      # it always says its name
            self.assertEqual(self.req("POST", "/v1/status", POST)[0], 403)
        self.assertEqual(self.asked, [])
        with mock.patch.object(PEER, "program", return_value="firefox"):     # this one may not; and it isn't Edge
            self.assertEqual(self.req("POST", "/v1/status", POST)[0], 403)
        self.assertEqual(self.asked, [("null", "Firefox")])

    def test_the_newer_one_is_known_by_its_first_tab(self):
        self.gate._keep("ext_allowed", "a" * 32)
        for body, get in (("{}", 200), ('{"reads": "post"}', 403)):
            c = http.client.HTTPConnection("127.0.0.1", self.br.port, timeout=5)
            c.request("POST", "/v1/tab", body, {**POST, "Origin": OTHER})
            self.assertEqual(c.getresponse().status, 200)
            c.close()
            self.assertEqual(self.read(), get)

    def test_made_up_names_bring_a_few_questions_only(self):
        gate = G.Gate(self.state, lambda f: f())
        shown = 0
        for i in range(10):
            self.assertFalse(gate.check(f"{i:032d}", EDGE))
            if gate._box is not None:
                shown += 1
                next(b for b in gate._box.buttons() if b.text() == F.tr("Не разрешать")).click()
                APP.processEvents()
        self.assertEqual(shown, G.ASKS)
        gate.forget()                                             # "Ask about extensions again"
        gate.check("d" * 32, EDGE)
        self.assertIsNotNone(gate._box)
        gate._box.close()
        APP.processEvents()

    def test_the_question(self):
        gate = G.Gate(self.state, lambda f: f())
        for label, key in (("Не разрешать", "ext_denied"), ("Разрешить", "ext_allowed")):
            gate.ask("b" * 32, "Edge")
            box = gate._box
            self.assertIn("b" * 32, box.informativeText())
            self.assertIn("Edge", box.informativeText())
            self.assertEqual(box.defaultButton().text(), F.tr("Не разрешать"))
            next(b for b in box.buttons() if b.text() == F.tr(label)).click()
            APP.processEvents()
            self.assertEqual(self.state.conf[key], ["b" * 32])
            if key == "ext_denied":
                gate.forget()
        gate.forget()
        gate.ask("c" * 32, "Edge")
        gate._box.close()                                         # closed by its cross: no answer
        APP.processEvents()
        self.assertEqual((self.state.conf["ext_allowed"], self.state.conf["ext_denied"]), ([], []))
        gate.ask("c" * 32, "Edge")
        self.assertIsNone(gate._box)


if __name__ == "__main__":
    unittest.main()
