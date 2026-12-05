"""Esc during a translation by Claude: Claude's client does not ask again for a translation the user has called off.

Claude's client tries a request again by itself, twice, when no answer comes or the server says it is too busy.
Those tries were made for a translation that had been called off too: whether it was called off was asked only as
each piece of the answer arrived. Found by a stress check (2026-12-05, tools/local/stress/stress.py): 30
translations waiting on a server that never answered, Esc on each. The client asked each of them twice more, 60
requests after the user had called them all off, every one with its screenshot, and the 30 threads waited six
minutes before they ended. On a slow way out each of those can reach Claude and be paid for. (The other companies'
requests have never been tried again after Esc: test_cancel_translation.py 3.)

Now the client asks before every try, the first included: a translation called off is not tried again.

Stood in for: Claude's server, by a server on this computer that answers every request at once with 503 (too
busy), which the client tries again, as it does a request that is not answered in time. No key, no cost.

1. not called off: the client tries three times (the stand-in works, and the client does try again)
2. called off as soon as the first try has reached the server: no second try
3. a server that answers: the translation comes back through the client as before"""
import json
import os
import tempfile
import threading
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from _app import APP  # noqa: F401

os.environ["NO_PROXY"] = "127.0.0.1,localhost"
import i18n
import settings

settings.CONFIG_PATH = Path(tempfile.mkdtemp()) / "config.ini"
i18n.set_language("zh")

from PIL import Image
import translator as T
from ocr_win import OcrLine

SEEN = []  # the path of every request that reached the server
REPLY = {"answer": False}  # False: 503 at once; True: a translation, streamed as Claude streams it
ANSWER = json.dumps({"blocks": [{"line_ids": [0, 1, 2], "translation": "译文"}]}, ensure_ascii=False)


def events():
    yield "message_start", {"type": "message_start", "message": {"id": "msg_1", "type": "message", "role": "assistant", "content": [],
                                                                 "model": "claude-sonnet-5-5", "stop_reason": None, "stop_sequence": None,
                                                                 "usage": {"input_tokens": 10, "output_tokens": 1}}}
    yield "content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}
    for i in range(0, len(ANSWER), 9):
        yield "content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": ANSWER[i:i + 9]}}
    yield "content_block_stop", {"type": "content_block_stop", "index": 0}
    yield "message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 20}}
    yield "message_stop", {"type": "message_stop"}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        SEEN.append(self.path)
        if REPLY["answer"]:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for name, data in events():
                self.wfile.write(("event: %s\ndata: %s\n\n" % (name, json.dumps(data, ensure_ascii=False))).encode())
            self.wfile.flush()
            return
        body = json.dumps({"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}).encode()
        self.send_response(503)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
T.API_BASE_URL = "http://127.0.0.1:%d" % srv.server_address[1]
T._client_cache = None
claude = types.SimpleNamespace(provider="claude", model="claude-sonnet-5-5", effort="low", api_key="no-key", proxy="",
                               company="claude", target_language="中文")
image = Image.new("RGB", (300, 120), (255, 255, 255))
lines = [OcrLine(i, "Line number %d of the text" % i, (10, 10 + 20 * i, 200, 26 + 20 * i)) for i in range(3)]

# 1 ---- not called off: three tries, then the error
try:
    T.translate(claude, image, lines, cancelled=lambda: False)
    raise SystemExit("the stand-in answered with a translation")
except T.TranslateError:
    pass
assert len(SEEN) == 3, "not called off: %d tries, not 3 (the stand-in does not work as meant here)" % len(SEEN)
print("1 OK not called off: the client tries three times")

# 2 ---- called off once the first try has reached the server: it is not tried again
n = len(SEEN)
try:
    T.translate(claude, image, lines, cancelled=lambda: len(SEEN) > n)
    raise SystemExit("a translation that was called off got one")
except T.Cancelled:
    pass
except T.TranslateError as e:
    raise SystemExit("called off during the first try, and all the same it was tried %d times in all (%s)" % (len(SEEN) - n, e))
assert len(SEEN) - n == 1, "called off during the first try: %d tries in all, not 1" % (len(SEEN) - n)
print("2 OK called off during the first try: it is not tried again")

# 3 ---- a server that answers: the translation comes back as before
REPLY["answer"] = True
n = len(SEEN)
result = T.translate(claude, image, lines, cancelled=lambda: False)
assert [b.translation for b in result.blocks] == ["译文"] and len(SEEN) - n == 1, ([b.translation for b in result.blocks], len(SEEN) - n)
print("3 OK a server that answers: the translation comes back")
print("ALL OK")
