# SPDX-License-Identifier: MIT
"""A stand-in for the Messages API (platform.claude.com/docs, December 2026) for test_ai: it answers what a
test scripted, and checks every request as the documentation says the real one does. No model is behind it."""
import copy
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = "sk-ant-demo-key-for-tests-0123456789"
MODELS = [("claude-opus-5-5", "Claude Opus 5.5", True, "active"), ("claude-sonnet-5-5", "Claude Sonnet 5.5", True, "active"),
          ("claude-haiku-4-5-20251001", "Claude Haiku 4.5", False, "active"), ("claude-old", "Claude Old", False, "retired")]


def text(t):
    return {"type": "text", "text": t}


def call(tool, n=1, /, **args):
    return {"type": "tool_use", "id": f"toolu_demo_{n}", "name": tool, "input": args}


THINKING = {"type": "thinking", "thinking": "", "signature": "demo-signature=="}


class FakeClaude:
    """`script`: one entry per request to /v1/messages: a list of content blocks, (stop_reason, blocks), an
    error (status, type, details) or a function of the request's body that gives one of these."""

    def __init__(self, *script):
        self.script = list(script)
        self.requests, self.headers, self.paths, self.wrong = [], [], [], []
        self.delay, self.raw, self.location = 0.0, None, None
        self.key = KEY
        self.list = None                 # the whole answer of /v1/models instead of MODELS
        self._said = []                  # the answers given in this conversation
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, status, body):
                data = outer.raw if outer.raw is not None else json.dumps(body).encode()
                self.send_response(status)
                if outer.location:
                    self.send_header("Location", outer.location)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except OSError:
                    pass                 # the client gave up waiting

            def error(self, status, kind, details=None):
                # the words quote the request, as some services do: they must not get into Flingport's texts
                e = {"type": kind, "message": "demo words " + (self.headers.get("Authorization") or "")}
                if details:
                    e["details"] = details
                self.reply(status, {"type": "error", "error": e, "request_id": "req_demo"})

            def start(self):
                outer.paths.append(f"{self.command} {self.path}")
                outer.headers.append(dict(self.headers))
                time.sleep(outer.delay)
                if outer.location:
                    self.reply(307, {})
                    return False
                if outer.key and self.headers.get("Authorization") != f"Bearer {outer.key}" and self.headers.get("X-Api-Key") != outer.key:
                    self.error(401, "authentication_error")
                    return False
                return True

            def do_GET(self):
                if not self.start():
                    return
                if not self.path.split("?")[0].endswith("/v1/models"):
                    return self.error(404, "not_found_error")
                self.reply(200, outer.list or {"data": [
                    {"type": "model", "id": i, "display_name": n, "created_at": "2026-09-01T00:00:00Z", "lifecycle": life,
                     "capabilities": {"effort": {"supported": e}}} for i, n, e, life in MODELS],
                    "has_more": False, "first_id": MODELS[0][0], "last_id": MODELS[-1][0]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
                if not self.start():
                    return
                if not self.path.split("?")[0].endswith("/v1/messages"):
                    return self.error(404, "not_found_error")
                outer.requests.append(copy.deepcopy(body))
                bad = outer.check(body)
                if bad:
                    outer.wrong.append(bad)
                    return self.error(400, "invalid_request_error")
                if not outer.script:
                    outer.wrong.append("more requests than the test expected")
                    return self.error(500, "api_error")
                a = outer.script.pop(0)
                a = a(body) if callable(a) else a
                if isinstance(a, tuple) and isinstance(a[0], int):
                    return self.error(*a)
                stop, blocks = a if isinstance(a, tuple) else ("tool_use" if any(b["type"] == "tool_use" for b in a) else "end_turn", a)
                outer._said.append(copy.deepcopy(blocks))
                self.reply(200, {"id": "msg_demo", "type": "message", "role": "assistant", "model": body["model"], "content": blocks,
                                 "stop_reason": stop, "stop_sequence": None,
                                 "stop_details": {"type": "refusal", "category": None, "explanation": None} if stop == "refusal" else None,
                                 "usage": {"input_tokens": 1000, "output_tokens": 50, "cache_creation_input_tokens": 0,
                                           "cache_read_input_tokens": 0}})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def check(self, b) -> str | None:
        """What the API would answer 400 to."""
        if set(b) - {"model", "max_tokens", "messages", "system", "tools", "output_config"} - ({"tool_choice"} if b.get("model") == "local" else set()):
            return f"fields {sorted(b)}"                 # no temperature, no forced tool_choice, no thinking switch on Opus 5.5
        if not isinstance(b.get("max_tokens"), int) or b["max_tokens"] < 1:
            return "max_tokens"
        if "output_config" in b and "haiku-4-5" in b["model"]:
            return "effort on a model without it"
        names = [t["name"] for t in b.get("tools", [])]
        if len(set(names)) != len(names) or any(t["input_schema"].get("type") != "object" for t in b["tools"]):
            return "tools"
        ms = b["messages"]
        if not ms or [m["role"] for m in ms] != ["user", "assistant"] * (len(ms) // 2) + ["user"]:
            return "roles"
        if len(ms) == 1:
            self._said = []
        for i in range(1, len(ms), 2):
            if ms[i]["content"] != self._said[i // 2]:
                return "the assistant's blocks came back changed"
            want = [x["id"] for x in ms[i]["content"] if x["type"] == "tool_use"]
            got = [x.get("tool_use_id") for x in ms[i + 1]["content"] if x["type"] == "tool_result"]
            if want != got or len(got) != len(ms[i + 1]["content"]):
                return "every tool_use needs its tool_result in the next message"
        return None
