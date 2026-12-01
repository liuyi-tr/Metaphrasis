"""Esc during the translation of a selection: the request is dropped, at once.

Esc closes the window over the selection and calls the job off. The request itself was only dropped when the next
piece of the translation's own text arrived: a job called off before its request was sent still sent it; a model that
thinks first went on thinking, and being paid for it, until its first word; and after three refusals, when the lines
are sent a few at a time, nothing was asked at all: every one of those requests was made. (Converting what was typed
in an input box has dropped its request at any piece that arrives, thinking included, all along.)

Everything outside this process is stood in for: a server on this computer for the companies with an
OpenAI-compatible API, a stand-in for Claude's client. No key, no cost."""
import json
import os
import tempfile
import threading
import time
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from _app import APP

os.environ["NO_PROXY"] = "127.0.0.1,localhost"
import i18n
import settings

settings.CONFIG_PATH = Path(tempfile.mkdtemp()) / "config.ini"
i18n.set_language("zh")

from PIL import Image
import translator as T
from ocr_win import OcrLine

SEEN = []                                                    # every request that reached the server
REPLY = {"thinking": 0, "pause": 0.0, "refuse": 0, "since": 0}  # pieces of thinking before the answer and the pause after each; how many requests (counted from "since") are refused
ANSWER = json.dumps({"blocks": [{"line_ids": [], "translation": "译文"}]}, ensure_ascii=False)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        SEEN.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        mine = len(SEEN) - REPLY["since"]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

        def piece(delta, finish=None):
            self.wfile.write(("data: " + json.dumps({"choices": [{"delta": delta, "finish_reason": finish}]}) + "\n\n").encode())
            self.wfile.flush()

        try:
            if mine <= REPLY["refuse"]:
                piece({}, "content_filter")
            else:
                for _ in range(REPLY["thinking"]):  # a model that thinks first: pieces with no text in them
                    piece({"reasoning_content": "hm"})
                    time.sleep(REPLY["pause"])
                for i in range(0, len(ANSWER), 9):
                    piece({"content": ANSWER[i:i + 9]})
                piece({}, "stop")
            self.wfile.write(b"data: [DONE]\n\n")
        except OSError:
            pass  # (the program has hung up)


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
deep = types.SimpleNamespace(provider="openai", base_url=f"http://127.0.0.1:{srv.server_address[1]}/v1", api_key="test", model="deepseek-flash",
                             vision="auto", proxy="", effort="off", company="deepseek", target_language="中文")
image = Image.new("RGB", (300, 120), (255, 255, 255))
lines = [OcrLine(i, "Line number %d of the text" % i, (10, 10 + 20 * i, 200, 26 + 20 * i)) for i in range(12)]

# 0 ---- not called off: the translation comes back (the stand-in works)
result = T.translate(deep, image, lines[:3], cancelled=lambda: False)
assert result.translation_text == "译文" and len(SEEN) == 1, (result.translation_text, len(SEEN))
print("0 OK a job that is not called off gets its translation")

# 1 ---- called off before the request is sent (Esc while the text was still being read): nothing is sent
n = len(SEEN)
try:
    T.translate(deep, image, lines[:3], cancelled=lambda: True)
    raise SystemExit("a job that was called off got a translation")
except T.Cancelled:
    pass
assert len(SEEN) == n, "called off before anything was sent, and yet %d request(s) went out" % (len(SEEN) - n)
print("1 OK called off before the request: nothing is sent")

# 2 ---- called off while the model is still thinking: the request is dropped at the next piece of thinking
REPLY.update(thinking=40, pause=0.05)  # two seconds of thinking before the first word
n = len(SEEN)
began = time.monotonic()
try:
    T.translate(deep, image, lines[:3], cancelled=lambda: len(SEEN) > n)  # Esc as soon as the request is out
    raise SystemExit("a job that was called off got a translation")
except T.Cancelled:
    took = time.monotonic() - began
REPLY.update(thinking=0, pause=0.0)
assert took < 1.0, "called off as soon as the request was out, and the model was left thinking for %.1f s more, to its first word" % took
print("2 OK called off while the model thinks: the request is dropped at once (%.2f s)" % took)

# 3 ---- refused three times, the lines go a few at a time: called off during the first of those requests, the others are not made
n = len(SEEN)
REPLY.update(refuse=2, since=n)  # with the picture: refused; the text alone: refused; then four lines at a time
try:
    T.translate(deep, image, lines, cancelled=lambda: len(SEEN) - n >= 3)  # Esc when the first few lines are out
    made = len(SEEN) - n
    raise SystemExit("called off during the first of the small requests, and all the same %d requests were made and a translation handed back" % made)
except T.Cancelled:
    made = len(SEEN) - n
REPLY.update(refuse=0, since=0)
assert made == 3, "called off during the first of the small requests: %d requests were made in all, not 3" % made
print("3 OK called off while the lines go a few at a time: no further request is made")

# 4 ---- Claude: called off before the request, nothing is asked; and the question "called off?" is handed down, to be asked at every piece
calls, handed = [], []


def fake_stream(client, params, on_text, alive=None):
    calls.append(params)
    handed.append(alive is not None)
    if alive:
        alive()
    on_text(ANSWER)
    return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text=ANSWER)], stop_reason="end_turn", usage=None)


T._stream = fake_stream
T._client = lambda cfg: None
claude = types.SimpleNamespace(provider="claude", model="claude-fable-5-1", effort="low", api_key="k", proxy="", company="claude", target_language="中文")
assert T.translate(claude, image, lines[:3], cancelled=lambda: False).translation_text == "译文" and len(calls) == 1
problems = []
if handed != [True]:
    problems.append("the question is not handed down: thinking is not interrupted")
try:
    T.translate(claude, image, lines[:3], cancelled=lambda: True)
    raise SystemExit("a job that was called off got a translation")
except T.Cancelled:
    if len(calls) != 1:
        problems.append("called off before anything was sent, and yet the request was made")
assert not problems, "Claude: " + "; ".join(problems)
print("4 OK Claude: nothing is asked for a job already called off, and thinking can be interrupted")
print("ALL OK")
