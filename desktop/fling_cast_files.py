# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""A file cast from this computer is for the TV. catt serves it on a port anyone on the network can ask: every
path gave the whole file to any device (and, with "Access-Control-Allow-Origin: *", to a page open in any
browser at home), and one request that never finished kept the TV waiting. Here the address gets a random
part, without which the answer is 404, and several requests are served at once.

guard() changes catt inside the helper process only (fling_cast_client.catt_main). If a later catt is built
otherwise, casting goes on as catt does it."""
import hmac
import secrets
import socketserver
import types

IDLE_S = 60.0          # a connection that sends no request for so long is closed


def _server(token: str):
    class Server(socketserver.ThreadingTCPServer):
        daemon_threads = True

        def __init__(self, address, handler):
            self.served = 0

            class Asked(handler):
                def do_GET(self):
                    # catt's own part of the address stays: "/?loaded_from_catt&<token>", "/subs.vtt?<token>"
                    given = self.path.partition("?")[2].rpartition("&")[2]
                    if not hmac.compare_digest(given.encode(), token.encode()):
                        self.send_error(404)
                        return
                    self.connection.settimeout(None)       # a paused TV takes nothing for as long as it likes
                    try:
                        super().do_GET()
                    finally:
                        self.server.served += 1
            Asked.timeout = IDLE_S
            super().__init__(address, Asked)

        def handle_request(self):
            """catt serves a photo and subtitles once: once to the TV, whoever else knocks before it."""
            self.timeout = 0.5
            while not self.served:
                super().handle_request()
    return Server


def own_session() -> None:
    """A file sent while another one plays. The TV first tells that the old one was interrupted, and catt took
    that for the end of the new one: it left, its file server with it, and the TV was cut off after what it had
    loaded. Such a word counts only once the new one has been seen playing. Everything else is as catt does it."""
    from catt import controllers
    play, listener = controllers.DefaultCastController.play_media_url, controllers.MediaStatusListener
    now = {"url": None, "seen": True, "of": None}      # until something is sent every word counts

    def old_ones(status) -> bool:
        state = getattr(status, "player_state", None)
        if state in ("PLAYING", "BUFFERING", "PAUSED") and getattr(status, "content_id", None) == now["url"]:
            now["seen"] = True
        return not now["seen"] and state == "IDLE" and getattr(status, "idle_reason", None) == "INTERRUPTED"

    class Listener(listener):
        def __init__(self, current_state, *a, **kw):
            of = now["of"]
            if current_state == "IDLE" and of is not None and old_ones(of.status):
                current_state = "BUFFERING"
            super().__init__(current_state, *a, **kw)

        def new_media_status(self, status):
            if not old_ones(status):
                super().new_media_status(status)

    def play_media_url(self, video_url, **kw):
        now.update(url=video_url, seen=False, of=self._cast.media_controller)
        return play(self, video_url, **kw)
    controllers.MediaStatusListener = Listener
    controllers.DefaultCastController.play_media_url = play_media_url


def guard() -> None:
    from catt import http_server, stream_info, subs_info
    token = secrets.token_urlsafe(16)
    video, subs = stream_info.StreamInfo.video_url, subs_info.SubsInfo.url
    if not (isinstance(video, property) and isinstance(subs, property) and http_server.socketserver is socketserver):
        return

    def video_url(self):
        u = video.fget(self)
        return f"{u}&{token}" if self.is_local_file else u

    def subs_url(self):
        # the TV was also told the file's whole path here, the user's name with it
        return f"http://{self.local_ip}:{self.port}/subs.vtt?{token}" if self.local_subs else subs.fget(self)

    http_server.socketserver = types.SimpleNamespace(TCPServer=_server(token))
    stream_info.StreamInfo.video_url = property(video_url)
    subs_info.SubsInfo.url = property(subs_url)
