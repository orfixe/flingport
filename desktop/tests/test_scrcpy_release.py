# SPDX-License-Identifier: MIT
"""Finding the newest scrcpy when api.github.com refuses (60 calls an hour per IP).
No network: every HTTPS call is answered here.
Run: python -m unittest discover -s desktop/tests"""
import io
import os
import sys
import unittest
import urllib.error
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_NO_GUARD", "1")
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, ".."))

import fling_platform as P  # noqa: E402
import fling_tools as T  # noqa: E402

PRE = "scrcpy-linux-x86_64-"
SHA_LINUX = "a" * 64
SHA_WIN = "b" * 64
SUMS = f"{SHA_WIN}  scrcpy-win64-v5.1.zip\n{SHA_LINUX}  scrcpy-linux-x86_64-v5.1.tar.gz\n".encode()
TAG_PAGE = "https://github.com/Genymobile/scrcpy/releases/tag/v5.1"
DOWNLOAD = P.SCRCPY_DOWNLOAD + "v5.1/"


class _Resp(io.BytesIO):
    def __init__(self, url, body=b""):
        super().__init__(body)
        self._url = url

    def geturl(self):
        return self._url


def _rate_limited(url):
    err = urllib.error.HTTPError(url, 403, "rate limit exceeded", {}, None)
    with mock.patch.object(T, "_opener") as op:
        op.return_value.open.side_effect = err
        try:
            T._open(url)
        except T.ToolError as e:
            return e
    raise AssertionError("_open did not turn 403 into ToolError")


class Fallback(unittest.TestCase):
    def setUp(self):
        self.calls = []
        mock.patch.object(P, "scrcpy_asset_prefix", return_value=PRE).start()
        self.addCleanup(mock.patch.stopall)

    def serve(self, *, api_ok=False, redirect=TAG_PAGE, sums=SUMS):
        api_err = _rate_limited(P.SCRCPY_RELEASES)

        def fake_open(url, timeout=30, headers=None):
            self.calls.append(url)
            if url == P.SCRCPY_RELEASES and not api_ok:
                raise api_err
            if url == P.SCRCPY_LATEST_PAGE:
                return _Resp(redirect)
            if url == DOWNLOAD + "SHA256SUMS.txt":
                return _Resp(url, sums)
            raise AssertionError("unexpected URL " + url)
        mock.patch.object(T, "_open", side_effect=fake_open).start()

    def test_the_rate_limit_message_is_russian_and_names_github(self):
        self.assertIn("GitHub временно ограничил", str(_rate_limited(P.SCRCPY_RELEASES)))

    def test_api_refuses_release_page_gives_the_same_archive_and_checksum(self):
        self.serve()
        rel = T._scrcpy_latest()
        self.assertEqual(rel.version, "5.1")
        self.assertEqual(rel.name, "scrcpy-linux-x86_64-v5.1.tar.gz")
        self.assertEqual(rel.url, DOWNLOAD + "scrcpy-linux-x86_64-v5.1.tar.gz")
        self.assertEqual(rel.sha256, SHA_LINUX)
        self.assertEqual(rel.page, TAG_PAGE)
        self.assertEqual(self.calls, [P.SCRCPY_RELEASES, P.SCRCPY_LATEST_PAGE, DOWNLOAD + "SHA256SUMS.txt"])

    def test_both_refuse_the_user_still_reads_the_rate_limit(self):
        self.serve(redirect="https://github.com/login")
        with self.assertRaises(T.ToolError) as cm:
            T._scrcpy_latest()
        self.assertIn("GitHub временно ограничил", str(cm.exception))

    def test_redirect_off_github_is_not_followed_for_files(self):
        self.serve(redirect="https://example.com/Genymobile/scrcpy/releases/tag/v5.1")
        with self.assertRaises(T.ToolError):
            T._scrcpy_latest()
        self.assertNotIn(DOWNLOAD + "SHA256SUMS.txt", self.calls)

    def test_no_checksum_for_this_computer_no_install(self):
        self.serve(sums=f"{SHA_WIN}  scrcpy-win64-v5.1.zip\n".encode())
        with self.assertRaises(T.ToolError):
            T._scrcpy_latest()

    def test_a_malformed_checksum_is_refused(self):
        self.serve(sums=b"not-a-hash  scrcpy-linux-x86_64-v5.1.tar.gz\n")
        with self.assertRaises(T.ToolError):
            T._scrcpy_latest()

    def test_api_answering_means_no_page_request(self):
        api = {"tag_name": "v5.1", "html_url": TAG_PAGE, "assets": [
            {"name": "scrcpy-linux-x86_64-v5.1.tar.gz", "size": 123, "digest": "sha256:" + SHA_LINUX,
             "browser_download_url": DOWNLOAD + "scrcpy-linux-x86_64-v5.1.tar.gz"},
            {"name": "SHA256SUMS.txt", "browser_download_url": DOWNLOAD + "SHA256SUMS.txt"}]}
        import json
        with mock.patch.object(T, "_get_bytes", side_effect=lambda url, *a, **k:
                               json.dumps(api).encode() if url == P.SCRCPY_RELEASES else SUMS) as g:
            rel = T._scrcpy_latest()
        self.assertEqual((rel.size, rel.sha256), (123, SHA_LINUX))
        self.assertNotIn(P.SCRCPY_LATEST_PAGE, [c.args[0] for c in g.call_args_list])


if __name__ == "__main__":
    unittest.main()
