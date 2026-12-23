# SPDX-License-Identifier: MIT
"""YouTube audio track and captions (fling_app): a tab cast with a dub picked in the browser asks the TV's
YouTube app for the same track — the id is checked against the video being cast, and the
command goes out in the form the YouTube Lounge API takes (setAudioTrack, videoId + audioTrackId).
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_app as A  # noqa: E402

URL = "https://www.youtube.com/watch?v=demoVideo01"


class TrackFromTabTest(unittest.TestCase):
    def test_the_tabs_track(self):
        self.assertEqual(A.yt_audio_track({"id": "ru.3", "video": "demoVideo01"}, URL), "ru.3")
        self.assertEqual(A.yt_audio_track({"id": "es-419.10", "video": "demoVideo01"},
                                          "https://youtu.be/demoVideo01?t=5"), "es-419.10")

    def test_another_video_or_no_track(self):
        self.assertIsNone(A.yt_audio_track({"id": "ru.3", "video": "otherVideo2"}, URL))
        self.assertIsNone(A.yt_audio_track({"id": "ru.3"}, URL))
        self.assertIsNone(A.yt_audio_track({"id": "ru.3", "video": "demoVideo01"}, "https://example.com/watch?v=demoVideo01"))
        self.assertIsNone(A.yt_audio_track(None, URL))
        self.assertIsNone(A.yt_audio_track("ru.3", URL))

    def test_only_a_plain_id(self):
        for bad in ("", "und", "ru.3&x=1", "ru 3", "a" * 41, 3, None, ["ru.3"]):
            self.assertIsNone(A.yt_audio_track({"id": bad, "video": "demoVideo01"}, URL), bad)


class CaptionsFromTabTest(unittest.TestCase):
    def test_the_tabs_captions(self):
        self.assertEqual(A.yt_captions({"lang": "ru", "video": "demoVideo01"}, URL), "ru")
        self.assertEqual(A.yt_captions({"lang": "zh-Hans", "video": "demoVideo01"}, URL), "zh-Hans")
        self.assertEqual(A.yt_captions({"lang": "es-419", "video": "demoVideo01"}, URL), "es-419")

    def test_another_video_or_off(self):
        self.assertIsNone(A.yt_captions({"lang": "ru", "video": "otherVideo2"}, URL))
        self.assertIsNone(A.yt_captions({"lang": "ru"}, URL))
        self.assertIsNone(A.yt_captions(None, URL))
        self.assertIsNone(A.yt_captions({"lang": "ru", "video": "demoVideo01"}, "https://example.com/watch?v=demoVideo01"))

    def test_only_a_language_code(self):
        for bad in ("", "r", "russian", "ru&x=1", "ru ru", "ru-" + "a" * 30, 3, None, ["ru"]):
            self.assertIsNone(A.yt_captions({"lang": bad, "video": "demoVideo01"}, URL), bad)


class CommandsTest(unittest.TestCase):
    def test_track_and_captions(self):
        self.assertEqual(A.yt_tab_commands("ru.3", "en", "demoVideo01"), [
            ("setAudioTrack", {"videoId": "demoVideo01", "audioTrackId": "ru.3"}),
            ("setSubtitlesTrack", {"videoId": "demoVideo01", "languageCode": "en"})])
        self.assertEqual(A.yt_tab_commands(None, "en", "demoVideo01"),
                         [("setSubtitlesTrack", {"videoId": "demoVideo01", "languageCode": "en"})])
        self.assertEqual(A.yt_tab_commands(None, None, "demoVideo01"), [])


class Reply:
    status_code = 200

    def __init__(self, content=b"", js=None):
        self.content, self._js = content, js

    def json(self):
        return self._js

    def raise_for_status(self):
        pass


class LoungeCommandTest(unittest.TestCase):
    def test_set_audio_track_as_casttube_sends_commands(self):
        posts = []

        def post(url, headers=None, data=None, params=None, timeout=None):
            posts.append((url, headers, data, params))
            if "get_lounge_token_batch" in url:
                return Reply(js={"screens": [{"loungeToken": "demo-token"}]})
            return Reply(content=b'[[0,["c","demoSID","",8]],[1,["S","demoGS"]]]')
        with mock.patch("requests.post", post):
            A.yt_lounge_command("demo-screen", "setAudioTrack", {"videoId": "demoVideo01", "audioTrackId": "ru.3"})
        self.assertEqual(len(posts), 3)                       # the lounge token, the bind, the command
        self.assertEqual(posts[0][2], {"screen_ids": "demo-screen"})
        url, headers, data, params = posts[2]
        self.assertTrue(url.endswith("/api/lounge/bc/bind"))
        self.assertEqual(headers["X-YouTube-LoungeId-Token"], "demo-token")
        self.assertEqual(data, {"req0__sc": "setAudioTrack", "count": 1,
                                "req0_videoId": "demoVideo01", "req0_audioTrackId": "ru.3"})
        self.assertEqual((params["SID"], params["gsessionid"]), ("demoSID", "demoGS"))


class FakeCast:
    available = True

    def __init__(self, ids, screen="demo-screen"):
        self.ids, self.screen, self.asked = list(ids), screen, 0

    def info(self, ip):
        self.asked += 1
        cid = self.ids.pop(0) if len(self.ids) > 1 else self.ids[0]
        if cid is OSError:
            raise OSError("no answer")
        return {"state": "BUFFERING", "content_id": cid} if cid else {"state": "IDLE"}

    def youtube_screen(self, ip):
        return self.screen


class SendTest(unittest.TestCase):
    def send(self, cast, wait=15.0):
        clock = [0.0]

        def sleep(s):
            clock[0] += s
        with mock.patch.object(A, "CAST", cast), mock.patch.object(A, "yt_lounge_command") as cmd, \
                mock.patch.object(A.time, "sleep", sleep), mock.patch.object(A.time, "monotonic", lambda: clock[0]):
            return A.yt_send_audio_track("192.0.2.10", "demoVideo01", "ru.3", wait), cmd, clock[0]

    def test_sent_once_the_tv_reports_the_video(self):
        cast = FakeCast([None, OSError, "otherVideo2", "demoVideo01"])
        sent, cmd, _ = self.send(cast)
        self.assertTrue(sent)
        self.assertEqual(cast.asked, 4)
        cmd.assert_called_once_with("demo-screen", "setAudioTrack", {"videoId": "demoVideo01", "audioTrackId": "ru.3"})

    def test_sent_after_the_wait_when_the_tv_reports_nothing(self):
        sent, cmd, took = self.send(FakeCast([None]), wait=5.0)
        self.assertTrue(sent)
        self.assertLessEqual(took, 6.0)
        cmd.assert_called_once()

    def test_track_and_captions_both_sent(self):
        clock = [0.0]
        cmds = A.yt_tab_commands("ru.3", "en", "demoVideo01")
        with mock.patch.object(A, "CAST", FakeCast(["demoVideo01"])), mock.patch.object(A, "yt_lounge_command") as cmd, \
                mock.patch.object(A.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s)), \
                mock.patch.object(A.time, "monotonic", lambda: clock[0]):
            self.assertTrue(A.yt_send_after_start("192.0.2.10", "demoVideo01", cmds))
        self.assertEqual([c.args[1] for c in cmd.call_args_list], ["setAudioTrack", "setSubtitlesTrack"])
        cmd.assert_called_with("demo-screen", "setSubtitlesTrack", {"videoId": "demoVideo01", "languageCode": "en"})

    def test_nothing_to_send(self):
        with mock.patch.object(A, "CAST", FakeCast(["demoVideo01"])), mock.patch.object(A, "yt_lounge_command") as cmd:
            self.assertFalse(A.yt_send_after_start("192.0.2.10", "demoVideo01", []))
        cmd.assert_not_called()

    def test_not_sent_when_youtube_is_not_what_runs(self):
        sent, cmd, _ = self.send(FakeCast(["demoVideo01"], screen=None))
        self.assertFalse(sent)
        cmd.assert_not_called()

    def test_not_sent_without_a_cast_connection_here(self):
        cast = FakeCast(["demoVideo01"])
        cast.available = False
        sent, cmd, _ = self.send(cast)
        self.assertFalse(sent)
        self.assertEqual(cast.asked, 0)
        cmd.assert_not_called()


class CastTabTest(unittest.TestCase):
    def tab(self, media):
        return {"url": URL, "title": "Demo video", "browser": "Chrome", "media": media, "at": time.monotonic()}

    def cast_tab(self, media):
        st = types.SimpleNamespace(ip="192.0.2.20", browser_tab=self.tab(media), cast=mock.Mock(),
                                   bg=lambda fn, done: done(fn(), None))
        A.State.cast_tab(st)
        return st.cast.call_args

    def test_the_tabs_dub_goes_with_the_cast(self):
        call = self.cast_tab({"time": 0, "duration": 600, "src": "",
                              "audio_track": {"id": "ru.3", "video": "demoVideo01"}})
        self.assertEqual(call.kwargs["audio_track"], "ru.3")

    def test_the_tabs_captions_go_with_the_cast(self):
        call = self.cast_tab({"time": 0, "duration": 600, "src": "",
                              "captions": {"lang": "de", "video": "demoVideo01"}})
        self.assertEqual(call.kwargs["captions"], "de")
        self.assertIsNone(call.kwargs["audio_track"])

    def test_no_track_without_a_dub(self):
        self.assertIsNone(self.cast_tab({"time": 0, "duration": 600, "src": ""}).kwargs["audio_track"])
        self.assertIsNone(self.cast_tab(None).kwargs["audio_track"])


class AfterCastTest(unittest.TestCase):
    """State.cast: the track is asked for after catt has started the video, on that TV."""

    def cast(self, url, track, error=None, captions=None):
        st = types.SimpleNamespace(
            device={"ip": "192.0.2.10", "name": "Demo TV"}, ip="192.0.2.10", cast_in_flight=False,
            last_error=None, media=mock.Mock(), changed=mock.Mock(), _set=mock.Mock(), _yt_audio=mock.Mock())
        st.media.start_for.return_value = None

        def catt(args, timeout=25, after=None, run=None):
            st.last_error = error
            after()
        st._catt = catt
        with mock.patch.object(A.SV, "is_sv", lambda d: False), mock.patch.object(A.TS, "cast_blocked", lambda d: None):
            A.State.cast(st, url, audio_track=track, captions=captions)
        return st._yt_audio

    def test_asked_after_a_youtube_cast(self):
        self.cast(URL, "ru.3").assert_called_once_with("192.0.2.10", "demoVideo01", "ru.3", None)

    def test_asked_for_captions_alone(self):
        self.cast(URL, None, captions="ru").assert_called_once_with("192.0.2.10", "demoVideo01", None, "ru")

    def test_not_asked_without_a_track_or_after_a_failure(self):
        self.cast(URL, None).assert_not_called()
        self.cast(URL, "ru.3", error="Телевизор не ответил.").assert_not_called()
        self.cast("https://example.com/video.mp4", "ru.3").assert_not_called()


class WithoutYtdlpTest(unittest.TestCase):
    """youtube_play: YouTube breaks yt-dlp every few months, and catt asks it before it starts the TV's own
    YouTube app, which needs the video's id alone. No TV and no network: catt and the Cast link are stand-ins."""
    ARGS = ["cast", URL]

    def play(self, error=None, cast=None, start=None):
        cast = cast or mock.Mock(available=True)
        with mock.patch.object(A, "catt_run", side_effect=A.CattError(error) if error else None) as catt, \
                mock.patch.object(A, "CAST", cast):
            try:
                A.youtube_play("192.0.2.10", self.ARGS, "demoVideo01", start)
                said = None
            except A.CattError as e:
                said = str(e)
        catt.assert_called_once_with(["-d", "192.0.2.10", *self.ARGS], timeout=120)
        return cast.play_youtube, said

    def test_catt_alone_when_it_works(self):
        direct, said = self.play()
        direct.assert_not_called()
        self.assertIsNone(said)

    def test_the_tv_is_asked_when_ytdlp_fails(self):
        for error in ("Remote resource not found", "yt-dlp extractor failed"):
            direct, said = self.play(error, start=42)
            direct.assert_called_once_with("192.0.2.10", "demoVideo01", 42)
            self.assertIsNone(said)

    def test_other_errors_stay(self):
        direct, said = self.play("ТВ не ответил. Включите его и попробуйте ещё раз.")
        direct.assert_not_called()
        self.assertIn("не ответил", said)

    def test_the_first_error_is_told_when_both_fail(self):
        cast = mock.Mock(available=True)
        cast.play_youtube.side_effect = OSError("no route")
        self.assertEqual(self.play("yt-dlp extractor failed", cast)[1], "yt-dlp extractor failed")
        self.assertEqual(self.play("yt-dlp extractor failed", mock.Mock(available=False))[1], "yt-dlp extractor failed")

    def test_catts_words_are_the_ones_looked_for(self):
        """The errors are told apart by catt's own text: a new catt that says it otherwise shows here."""
        import inspect
        from catt import stream_info
        for text in A.YTDLP_FAILED:
            self.assertIn(text, inspect.getsource(stream_info))

    def link(self, states):
        cc, link = mock.Mock(), A.CastLink()
        link.ip, link.cc = "192.0.2.10", cc
        link.info = mock.Mock(side_effect=[{}] + states)
        return link, cc

    def test_the_id_and_the_position_go_to_the_tv(self):
        link, cc = self.link([{"content_id": "old", "state": "PLAYING"}, {"content_id": "demoVideo01", "state": "BUFFERING"},
                              {"content_id": "demoVideo01", "state": "PLAYING"}])
        with mock.patch("pychromecast.controllers.youtube.YouTubeController") as yt, mock.patch.object(A.time, "sleep"):
            link.play_youtube("192.0.2.10", "demoVideo01", 42.7)
        yt().play_video.assert_called_once_with("demoVideo01")
        cc.media_controller.seek.assert_called_once_with(42)
        cc.unregister_handler.assert_called_once_with(yt())

    def test_from_the_beginning_nothing_is_waited_for(self):
        link, cc = self.link([])
        with mock.patch("pychromecast.controllers.youtube.YouTubeController"):
            link.play_youtube("192.0.2.10", "demoVideo01")
        cc.media_controller.seek.assert_not_called()


if __name__ == "__main__":
    unittest.main()
