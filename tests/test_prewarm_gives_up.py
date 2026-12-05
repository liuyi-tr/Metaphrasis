"""The connection made ready while a selection is dragged gives up after ten seconds with Claude too, and is not tried again.

When the capture hotkey is pressed, the program connects to the server while the user is still dragging the
selection (translator.prewarm: a free request, the answer to which does not matter), so that the translation itself
does not wait for the greeting. With the companies of an OpenAI-compatible API it is given up after ten seconds.
With Claude it was asked with the client's own waits: two minutes for an answer, and two more tries. Found by a
stress check (2026-12-05, tools/local/stress/stress.py): on a server that took requests and never answered, every
selection left a thread behind that asked three times and ended six minutes later, its connection held all that time
among the hundred the translations have. Pressing the hotkey and Esc again and again on a bad way out, the
translation that comes next can find them all taken.

Now with Claude too it is one request, given up after ten seconds.

Stood in for: Claude's server, by servers on this computer (one never answers, one answers 503 at once, which the
client would try again). No key, no cost.

1. a server that never answers: given up within 15 seconds (it went on for six minutes)
2. a server too busy: asked once (it was asked three times)"""
import json
import os
import socket
import tempfile
import threading
import time
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from _app import APP  # noqa: F401

os.environ["NO_PROXY"] = "127.0.0.1,localhost"
import i18n
import settings

settings.CONFIG_PATH = Path(tempfile.mkdtemp()) / "config.ini"
i18n.set_language("zh")

import translator as T

claude = types.SimpleNamespace(provider="claude", model="claude-sonnet-5-5", effort="low", api_key="no-key", proxy="",
                               company="claude", target_language="中文")

# 1 ---- a server that takes the request and never says a word
silent = socket.socket()
silent.bind(("127.0.0.1", 0))
silent.listen(16)
held = []  # (kept open, never answered)


def take():
    while True:
        held.append(silent.accept())


threading.Thread(target=take, daemon=True).start()
T.API_BASE_URL = "http://127.0.0.1:%d" % silent.getsockname()[1]
T._client_cache = None
began = time.monotonic()
done = threading.Event()
threading.Thread(target=lambda: (T.prewarm(claude), done.set()), daemon=True).start()
assert done.wait(20), "a server that never answers: the connection made ready was still waiting %d seconds later, after %d connection(s)" % (
    time.monotonic() - began, len(held))
took = time.monotonic() - began
assert took < 15, "a server that never answers: given up after %.0f seconds, not within 15" % took
print("1 OK a server that never answers: given up after %.1f seconds" % took)

# 2 ---- a server too busy: not tried again
SEEN = []


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        SEEN.append(self.path)
        body = json.dumps({"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}).encode()
        self.send_response(503)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


busy = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=busy.serve_forever, daemon=True).start()
T.API_BASE_URL = "http://127.0.0.1:%d" % busy.server_address[1]
T._client_cache = None
T.prewarm(claude)
assert len(SEEN) == 1, "a server too busy: asked %d times, not once" % len(SEEN)
print("2 OK a server too busy: asked once")
print("ALL OK")
