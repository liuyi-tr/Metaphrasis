"""A model that refuses one picture for what the picture is (too large, too small, of a format it does not take) is
not taken for one that cannot see pictures.

A model of a company with an OpenAI-compatible API may not take pictures. The program finds that out when a request
with a picture is refused with words about pictures ("image", "vision", "multimodal", "content type"), remembers it
for the rest of the run, and sends the OCR's lines without the picture from then on; with no lines to send, it says
"this model cannot see pictures; choose one that can" and sends nothing (883c956). A model that can see pictures
refuses one now and then for the picture itself: "Image too large", too small, too narrow, a format it does not take.
Those words are about pictures too: such a model was told to be blind, the user was told to change a model that was
the right one, and for the rest of the run no picture went to it. (Found in a review of 883c956 with a service stood
in for on this computer, 2026-12-05.)

Now a refusal that is about the picture itself is not remembered: that request is sent again without the picture
when there are lines to send, and with none the user is told what the service said about the picture. The next
selection is sent with its picture. A refusal that says the model takes no pictures is as before.

Stood in for the company: a server on this computer. No key, no cost.

1. a refusal for the picture's size, no lines: the service's words are said, not "choose a model that can see"; the
   next selection is sent with its picture
2. the same refusal, with lines: sent again without the picture, translated; the next one is sent with its picture
3. "image_url is only supported by certain models": remembered as before (no lines: the program says this model
   cannot see pictures; with lines: they are sent without the picture)
4. a model that takes no pictures, whose words have a word about a picture inside another word: "For more
   information" ("format"), "for this operation" ("ratio"): remembered as one that takes no pictures (the words
   were looked for inside other words too: the review of 2026-12-07)"""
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

SEEN = []
ANSWER = json.dumps({"blocks": [{"line_ids": [0], "translation": "译文"}]}, ensure_ascii=False)
REFUSALS = {"picky": "Image too large: the image must be at most 1000 pixels on its longest side.",
            "blind": "Invalid content type. image_url is only supported by certain models.",
            "blind2": "This model does not support image input. For more information see the docs.",
            "blind3": "Image input is not supported for this operation."}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        picture = any(isinstance(m.get("content"), list) and any(p.get("type") == "image_url" for p in m["content"]) for m in body["messages"])
        SEEN.append(picture)
        if picture and body["model"] in REFUSALS:
            said = json.dumps({"error": {"message": REFUSALS[body["model"]]}}).encode()
            self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(said)))
            self.end_headers()
            self.wfile.write(said)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        try:
            for i in range(0, len(ANSWER), 9):
                self.wfile.write(("data: " + json.dumps({"choices": [{"delta": {"content": ANSWER[i:i + 9]}, "finish_reason": None}]}) + "\n\n").encode())
            self.wfile.write(("data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": "stop"}]}) + "\n\n").encode())
            self.wfile.write(b"data: [DONE]\n\n")
        except OSError:
            pass


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def cfg(model):
    return types.SimpleNamespace(provider="openai", base_url="http://127.0.0.1:%d/v1" % srv.server_port, api_key="sk-made-up-0000000000",
                                 model=model, vision="auto", proxy="", target_language="简体中文", effort="", company="custom")


picture = Image.new("RGB", (900, 300), "white")
LINES = [OcrLine(0, "Hello world", (10, 10, 200, 40))]


def ask(model, lines):
    """(what the user is told, or None when it was translated; whether each request had the picture)"""
    before = len(SEEN)
    try:
        T.translate(cfg(model), picture, lines)
        return None, SEEN[before:]
    except T.TranslateError as e:
        return str(e), SEEN[before:]


# 1 ---- refused for the picture's size, no lines
said, sent = ask("picky", [])
assert said is not None and "Image too large" in said and "看不了图" not in said, "the user was told: %r" % said
said, sent = ask("picky", [])
assert sent[:1] == [True], "the next selection went without its picture: %r" % sent
print("1 OK refused for its size with no lines: the service's words are said; the next selection is sent with its picture")

# 2 ---- the same refusal, with lines
T._vision_known.clear()
said, sent = ask("picky", LINES)
assert said is None and sent == [True, False], (said, sent)
said, sent = ask("picky", LINES)
assert sent[:1] == [True], "the next request went without its picture: %r" % sent
print("2 OK refused for its size with lines: sent again without it and translated; the next one is sent with its picture")

# 3 ---- a model that takes no pictures: as before
said, sent = ask("blind", [])
assert said is not None and "看不了图" in said, said
said, sent = ask("blind", LINES)
assert said is None and sent == [False], (said, sent)
print("3 OK a model that says it takes no pictures is remembered as before")

# 4 ---- words about a picture inside other words
for model in ("blind2", "blind3"):
    said, sent = ask(model, [])
    assert said is not None and "看不了图" in said, "refused with %r, the user was told: %r" % (REFUSALS[model], said)
print("4 OK a model that takes no pictures is known for one, though its words have \"format\" or \"ratio\" inside other words")
srv.shutdown()
print("ALL OK")
