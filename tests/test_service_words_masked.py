"""What a service answers to a request that failed is shown and logged with the key masked.

When a request is refused, the first 200 characters of the service's own answer go into the message the user sees
and into the log (运行日志.txt). Some services, and many of the gateways people put in front of them, say the key
back in that answer: "Incorrect API key provided: ...". A log is what people paste when they ask for help (item
"light 1" of an outside review of the program, second part; read in the code 2026-12-04).

Now the service's words pass through the masking the history file has always had, and the key of the settings
is taken out whatever it looks like: whole, before the answer is cut to 200 characters.

Stood in for the services: a server on this computer that says back the key it was sent. Nothing leaves this
computer; the keys are made up.

1. a company with an OpenAI-compatible API: 401, 400, 404, 429, each with the key in the answer
2. Claude: 400 and 403 with the key in the answer
3. another key in the answer, of a kind the masking knows, is masked too; the rest of the answer is still shown"""
import json
import logging
import os
import tempfile
import threading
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

ODD = "my-odd-key" + "-7781-" + "pqrs-wxyz"            # made up: of no kind the masking knows
CLAUDE = "sk-ant-TEST" + "Zx9Kq2Lm7Rt4Vb8Nc1YdAb"      # made up
THEIRS = "sk-ant-TEST" + "0aB1cD2eF3gH4iJ5kL6mN7"      # made up: somebody else's, said in an answer
logged = []


class Keep(logging.Handler):
    def emit(self, record):
        logged.append(record.getMessage())


logging.getLogger().addHandler(Keep())
logging.getLogger().setLevel(logging.DEBUG)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        key = (self.headers.get("Authorization") or "").replace("Bearer ", "") or self.headers.get("x-api-key") or ""
        pad, status = map(int, body["model"].rsplit("-", 2)[-2:])   # (the key at the beginning of the answer, or across where it is cut)
        words = "x" * pad + " Incorrect API key provided: %s . The quota of the project is used up; another key seen: %s" % (key, THEIRS)
        if self.path.endswith("/messages"):   # (as Claude's API says an error)
            said = {"type": "error", "error": {"type": "invalid_request_error", "message": words}}
        else:
            said = {"error": {"message": words, "type": "invalid_request_error"}}
        raw = json.dumps(said).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
here = "http://127.0.0.1:%d" % srv.server_address[1]
image = Image.new("RGB", (300, 120), (255, 255, 255))
lines = [OcrLine(0, "Hello there", (10, 10, 120, 30))]


def refused(cfg):
    del logged[:]
    try:
        T.translate(cfg, image, lines)
    except T.TranslateError as e:
        return str(e), list(logged)
    raise SystemExit("the stand-in refused %s, and the program has a translation" % cfg.model)


def kept_out(key, said, log, what):
    for text, where in ((said, "the message"), ("\n".join(log), "the log")):
        for at in range(0, len(key) - 9, 3):
            assert key[at:at + 10] not in text, "%s: %s shows %r of the key:\n%s" % (what, where, key[at:at + 10], text.replace(key, "<THE KEY>")[:600])


# 1 ---- a company with an OpenAI-compatible API
for status in (401, 400, 404, 429):
    for pad in (0, 130, 140, 150):
        cfg = types.SimpleNamespace(provider="openai", base_url=here + "/v1", api_key=ODD, model="model-%d-%d" % (pad, status), vision="auto", proxy="",
                                    effort="off", company="custom", target_language="中文")
        said, log = refused(cfg)
        kept_out(ODD, said, log, "an OpenAI-compatible address, %d, %d before the key" % (status, pad))
        assert str(status) in said, said
print("1 OK an OpenAI-compatible address that says the key back (401, 400, 404, 429): not in the message, not in the log")

# 2 ---- Claude
T.API_BASE_URL = here
for status in (400, 403):
    for pad in (0, 150):
        cfg = types.SimpleNamespace(provider="claude", base_url="", api_key=CLAUDE, model="claude-sonnet-5-%d-%d" % (pad, status), vision="auto", proxy="",
                                    effort="low", company="claude", target_language="中文")
        said, log = refused(cfg)
        kept_out(CLAUDE, said, log, "Claude, %d, %d before the key" % (status, pad))
print("2 OK Claude's address saying the key back (400, 403): not in the message, not in the log")

# 3 ---- another key in the answer; the rest is still shown
cfg = types.SimpleNamespace(provider="openai", base_url=here + "/v1", api_key=ODD, model="model-0-400", vision="auto", proxy="",
                            effort="off", company="custom", target_language="中文")
said, log = refused(cfg)
kept_out(THEIRS, said, log, "a key of a known kind in the answer")
assert "Incorrect API key provided" in said, "the service's own words are no longer shown:\n%s" % said
print("3 OK another key in the answer is masked too, and the service's words are still shown")
print("ALL OK")
