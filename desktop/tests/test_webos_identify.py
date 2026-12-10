import http.server
import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_nettv as NT

ECHO = ("HTTP/1.1 200 OK\r\nLOCATION: http://127.0.0.1:1/d.xml\r\nSERVER: Linux/5.4 UPnP/1.0 Cling/2.0\r\n"
        "ST: urn:lge-com:service:webos-second-screen:1\r\n"
        "USN: uuid:77aa::urn:lge-com:service:webos-second-screen:1\r\n\r\n")
LG = "HTTP/1.1 200 OK\r\nSERVER: WebOS/4.1.0 UPnP/1.0\r\nST: urn:lge-com:service:webos-second-screen:1\r\n\r\n"


class SaysWebos(unittest.TestCase):
    def test_server_header_only(self):
        self.assertTrue(NT.says_webos(LG))
        self.assertTrue(NT.says_webos(LG.lower()))
        self.assertTrue(NT.says_webos("Server: Linux/i686 UPnP/1,0 DLNADOC/1.50 LGE WebOS TV/Version 0.9\r\n"))
        self.assertFalse(NT.says_webos(ECHO))
        self.assertFalse(NT.says_webos(ECHO.lower()))
        self.assertFalse(NT.says_webos(""))


class Identify(unittest.TestCase):
    """A phone with a web page on port 3000 that repeats the search target in its SSDP answer."""

    def setUp(self):
        xml = self.xml = {"body": ""}

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = (xml["body"] if self.path == "/d.xml" else "<html></html>").encode()
                self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.port = self.srv.server_address[1]
        self.open_ports = {3000}
        for name, fake in (("_open", lambda ip, port, timeout=0.6: port in self.open_ports),
                           ("_ws_hello", lambda ip, timeout=2.5: False),
                           ("kodi_identify", lambda *a, **k: None),
                           ("dlna_identify", lambda *a, **k: None),
                           ("_not_cast", lambda ip: False)):
            self.addCleanup(setattr, NT, name, getattr(NT, name))
            setattr(NT, name, fake)

    def loc(self):
        return f"http://127.0.0.1:{self.port}/d.xml"

    def test_phone_is_not_an_lg(self):
        self.xml["body"] = "<root><device><friendlyName>OnePlus 9</friendlyName><manufacturer>OnePlus</manufacturer></device></root>"
        self.assertIsNone(NT.identify("127.0.0.1", ECHO.lower(), self.loc()))

    def test_lg_by_its_description(self):
        self.xml["body"] = ("<root><device><friendlyName>[LG] webOS TV</friendlyName><manufacturer>LG Electronics</manufacturer>"
                            "<modelNumber>OLED55C1</modelNumber></device></root>")
        d = NT.identify("127.0.0.1", ECHO.lower(), self.loc())
        self.assertEqual((d["kind"], d["name"], d["model"]), ("webos", "[LG] webOS TV", "LG OLED55C1"))

    def test_lg_by_server_header_keeps_its_own_name(self):
        self.xml["body"] = "<root><device><friendlyName>Media box</friendlyName><manufacturer>Other</manufacturer></device></root>"
        d = NT.identify("127.0.0.1", LG.lower(), self.loc())
        self.assertEqual((d["kind"], d["name"]), ("webos", "LG webOS TV"))

    def test_adb_or_android_remote_port_means_not_lg(self):
        for port in (5555, 6466):
            self.open_ports = {3000, port}
            self.assertIsNone(NT.identify("127.0.0.1", LG.lower(), ""))


if __name__ == "__main__":
    unittest.main()
