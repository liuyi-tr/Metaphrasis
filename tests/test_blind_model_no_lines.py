"""A model that is not shown the picture is not asked to read it: with no lines to go by, nothing is sent.

Where this computer reads no text out of a selection, or reads a script it has no pack for (the lines then are
scraps), the model is to read the picture itself: "OCR found no text; read the screenshot". A model of a company
with an OpenAI-compatible API may not take pictures (vision = false in config.ini, or found out when it refused
one). The picture was then left out, and the words that tell the model to read it were sent all the same: a
request with nothing in it to translate, paid for, and answered with whatever the model made up (item 11 of an
outside review of the program; seen in the request the program builds, 2026-12-04).

Now such a request is not sent. The program says that this model cannot see the picture and that the text could
not be read here, and to choose a model that can. With lines to go by, everything is as it was: the lines are
sent without the picture.

Stood in for the company: a server on this computer. No key, no cost.

1. vision = false and no lines: no request, and the program says why
2. vision = false and lines that are scraps (a script with no pack): the same
3. vision = auto, a model that refuses its first picture: with no lines, it stops there (it used to go on and
   send the words alone); the next time nothing is sent at all
4. with lines to go by, as before: sent without the picture, the translation comes back"""
import json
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

SEEN = []   # of every request that reached the server: whether a picture was in it
ANSWER = json.dumps({"blocks": [{"line_ids": [0], "translation": "译文"}]}, ensure_ascii=False)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        picture = any(isinstance(m.get("content"), list) and any(p.get("type") == "image_url" for p in m["content"]) for m in body["messages"])
        SEEN.append(picture)
        if picture and "blind" in body["model"]:
            said = json.dumps({"error": {"message": "This model does not support image input."}}).encode()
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


def company(model, vision):
    return types.SimpleNamespace(provider="openai", base_url="http://127.0.0.1:%d/v1" % srv.server_address[1], api_key="test", model=model,
                                 vision=vision, proxy="", effort="off", company="custom", target_language="中文")


image = Image.new("RGB", (300, 120), (255, 255, 255))
lines = [OcrLine(0, "Hello there", (10, 10, 120, 30))]


def asked(cfg, given, unreliable=False):
    """-> (the translation or None, what the program said instead or None, how many requests went out, with a picture)"""
    before = len(SEEN)
    try:
        return T.translate(cfg, image, given, unreliable=unreliable).translation_text, None, len(SEEN) - before, sum(SEEN[before:])
    except T.TranslateError as e:
        return None, str(e), len(SEEN) - before, sum(SEEN[before:])


# 1 ---- vision = false, no lines
text, said, sent, _ = asked(company("some-model", "false"), [])
assert text is None and said, "no lines and no picture: the model was asked all the same, and answered %r" % text
assert sent == 0, "%d request(s) went out with neither lines nor picture" % sent
assert "看不了图" in said and "vision" in said, said
print("1 OK vision = false and no lines: nothing is sent, and the program says why")

# 2 ---- vision = false, lines that are scraps
text, said, sent, _ = asked(company("some-model", "false"), lines, unreliable=True)
assert text is None and said and sent == 0, "scraps for lines and no picture: %r, %d request(s)" % (text, sent)
print("2 OK vision = false and lines that are scraps: nothing is sent")

# 3 ---- vision = auto, a model that refuses its first picture
text, said, sent, pictures = asked(company("blind-model", "auto"), [])
assert text is None and said, "a model that refused the picture was then asked to read it without one, and answered %r" % text
assert (sent, pictures) == (1, 1), "%d request(s) went out, %d with the picture" % (sent, pictures)
assert "看不了图" in said and "vision" not in said, said
text, said, sent, _ = asked(company("blind-model", "auto"), [])
assert text is None and said and sent == 0, "the second time: %r, %d request(s)" % (text, sent)
print("3 OK a model that refuses its first picture, with no lines: it stops there, and the next time nothing is sent")

# 4 ---- with lines to go by, as before
text, said, sent, pictures = asked(company("some-model", "false"), lines)
assert text == "译文" and (sent, pictures) == (1, 0), (text, said, sent, pictures)
text, said, sent, pictures = asked(company("blind-two", "auto"), lines)
assert text == "译文" and (sent, pictures) == (2, 1), (text, said, sent, pictures)
text, said, sent, pictures = asked(company("seeing-model", "auto"), [])
assert said is None and (sent, pictures) == (1, 1), (text, said, sent, pictures)
print("4 OK with lines to go by the lines are sent without the picture as before; a model that sees is sent the picture as before")
print("ALL OK")
