"""The guide says that a company does not take the key only when the company has refused the key.

What it was: the card for the key took every error that the program offers to open config.ini for as a key that was
not taken (translator.TranslateError.open_config). That button is offered for much else: a server that cannot be
reached (no network, a wrong address), a socks proxy from the system's settings, an address with nothing there (404).
So a new user whose network was down, or whose system proxy cannot be used, read "这家公司不认这个 Key。看看是不是
复制全了，公司有没有选对。" and set about copying the key again. And a first translation with Claude whose server could
not be reached sent the guide back to the card for the key, with the same words. (Found in a review of 1.3.0.)

Now: only a refusal of the key itself (401 or 403 from a company; for Claude, a key that is not valid or may not use
the model) is said to be a key not taken. Anything else is said to be a server that cannot be reached, and a first
translation that could not reach the server stays at its card. The error windows offer config.ini as before.

Everything is on this computer: the addresses are a port nothing listens on and a small server of this test's own,
the key is made up. Nothing leaves the computer, nothing costs anything; the windows are far off the screen."""
from _app import APP  # noqa: F401

import json
import os
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy", "NO_PROXY", "no_proxy"):
    os.environ.pop(k, None)
os.environ["NO_PROXY"] = "127.0.0.1,localhost"   # (the system's own proxy, if it has one, is not asked about this computer)

import settings

settings.CONFIG_PATH = Path(tempfile.mkdtemp()) / "config.ini"

import fanyi
import i18n
import ocr_win
import translator
import winapi
from ocr_win import OcrLine
from PIL import Image

i18n.set_language("zh")
KEY = "sk-TEST-cannot-reach-0001"   # (a made-up key)
NOBODY = "http://127.0.0.1:1"         # (a port on this computer that nothing listens on)


class Company(BaseHTTPRequestHandler):
    """A company of this test's own: what it says depends on the address it is asked at."""

    def do_GET(self):    # the list of models
        if self.path.startswith("/refuses/"):
            self._send(401, {"error": {"message": "Incorrect API key provided", "type": "invalid_request_error"}})
        elif self.path.startswith("/nothing-here/"):
            self._send(404, {"error": {"message": "Not Found"}})
        else:
            self._send(200, {"data": [{"id": "m-a"}]})

    def do_POST(self):   # Claude's messages: the key is refused
        self._send(401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})

    def _send(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Company)
threading.Thread(target=server.serve_forever, daemon=True).start()
HERE = "http://127.0.0.1:%d" % server.server_address[1]


class NoHotkeys:
    def __init__(self, bindings, events):
        self.bindings = bindings

    def start(self):
        pass

    def set_esc(self, enabled):
        pass


winapi.HotkeyThread = NoHotkeys
winapi.work_area = lambda x, y: (-3400, -2600, -2400, -1800)   # (where the card is put: a screen that is not there)
app = fanyi.App()
app._start_hotkeys()
errors = []
app.toast = lambda text, *a, **k: None
app.show_error = lambda message, *a, **k: errors.append((message, k.get("open_config")))
app.open_file = lambda path: None
app.root.report_callback_exception = lambda kind, value, trace: errors.append(("%s: %s" % (kind.__name__, value), None))


def settle(seconds=30):
    """Let what the program has under way come to its end: the answers of its helpers, the redrawing of its windows."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while not app.events.empty():
            app._handle(app.events.get_nowait())
        app.root.update()
        if not (app.guide and app.guide.alive and app.guide.busy) and app.events.empty():
            return
        time.sleep(0.01)
    raise SystemExit("the guide was still waiting for an answer after %d s" % seconds)


def fresh():
    """The program at its first start, the guide at its card for the key."""
    if app.guide and app.guide.alive:
        app.guide.close()
    if settings.CONFIG_PATH.exists():
        settings.CONFIG_PATH.unlink()
    settings.load_config()
    settings.set_option("ui_language", "简体中文")
    app.cfg = settings.load_config()
    app._apply_ui_language(i18n.resolve(app.cfg.ui_language))
    app.guide = None
    del errors[:]
    app._first_look()
    settle()
    g = app.guide
    g.next()
    assert g.step == "key", g.step
    return g


def at_address(url):
    """The guide's card for the key, filled in for a company at this address; what the card says when it has been asked."""
    g = fresh()
    g.pick_company("custom")
    g.key.set(KEY)
    g.url.set(url)
    g.next()
    settle()
    return g


# 1 ---- the card for the key, a company that cannot be reached: said as that, and not as a key that is not taken
for url, what in ((NOBODY + "/v1", "nothing listens at the address"), (HERE + "/nothing-here/v1", "nothing there at the address (404)")):
    g = at_address(url)
    assert g.step == "key" and "不认这个 Key" not in g.note, "%s, and the card says the key is not taken: %r" % (what, g.note)
    assert "连不上" in g.note and not errors, (what, g.note, errors)
print("1 OK a company that cannot be reached, or an address with nothing there: the card says it cannot be reached, not that the key is not taken")

# 2 ---- a socks proxy from the system's settings, which the program cannot use: no word of the key either
os.environ["ALL_PROXY"] = "socks5://127.0.0.1:1080"
try:
    g = at_address(HERE + "/through-socks/v1")   # (an address not asked before: its connection is made new, and the proxy looked at)
finally:
    os.environ.pop("ALL_PROXY", None)
assert g.step == "key" and "不认这个 Key" not in g.note, "a socks proxy from the system, and the card says the key is not taken: %r" % g.note
assert "连不上" in g.note and not errors, (g.note, errors)
print("2 OK a socks proxy from the system's settings: the card says the server cannot be reached, not that the key is not taken")

# 3 ---- a company that does refuse the key (401): that is what is said, as before
g = at_address(HERE + "/refuses/v1")
assert g.step == "key" and "不认这个 Key" in g.note and not errors, (g.step, g.note, errors)
g = at_address(HERE + "/v1")   # (and one that takes it goes on)
assert g.step == "translate" and not errors, (g.step, g.note, errors)
print("3 OK a company that refuses the key (401): the card says it does not take the key")

# 4 ---- the first translation, with Claude: its server cannot be reached. The card says so and stays where it is;
# the key that was typed is not what was wrong
kept = translator.API_BASE_URL, ocr_win.inspect, ocr_win.recognize
ocr_win.inspect = lambda img: ocr_win.Inspection(False, False, [])
ocr_win.recognize = lambda img, lang="en": [OcrLine(0, "Hello world", (5, 5, 200, 30))]
app._run_job = lambda job, cfg: None   # (the job is run below, in this thread, by the program's own code)


def first_translation(base_url, guide_up=True):
    """The guide at its card for a translation, with Claude and a made-up key; one selection translated at this address."""
    g = fresh()
    g.pick_company("claude")
    g.key.set(KEY)
    g.next()
    settle()
    assert g.step == "translate", (g.step, g.note)
    if not guide_up:
        g.close()
    translator.API_BASE_URL, translator._client_cache = base_url, None
    job = app._start_job(app.cfg, (-3200, -2400, 320, 120), Image.new("RGB", (320, 120), (255, 255, 255)))
    fanyi.App._run_job(app, job, app.cfg)
    settle()
    return g


try:
    g = first_translation(NOBODY)
    assert g.step == "translate", "Claude's server could not be reached, and the guide went back to the key: %r" % g.note
    assert "没翻成" in g.note and "不认这个 Key" not in g.note and not errors, (g.note, errors)
    print("4 OK a first translation that cannot reach Claude's server: the card says it was not translated and stays where it is")

    # 5 ---- ... and Claude refuses the key: back to the card for the key, as before
    g = first_translation(HERE)
    assert g.step == "key" and "不认这个 Key" in g.note and not errors, (g.step, g.note, errors)
    print("5 OK a first translation whose key Claude refuses: back to the card for the key")

    # 6 ---- without the guide, the window that says the server cannot be reached still offers config.ini (for a proxy)
    first_translation(NOBODY, guide_up=False)
    assert len(errors) == 1 and "连不上" in errors[0][0] and errors[0][1] is True, errors
    print("6 OK without the guide, the error window still offers to open config.ini")
finally:
    translator.API_BASE_URL, ocr_win.inspect, ocr_win.recognize = kept
    translator._client_cache = None
    if app.guide and app.guide.alive:
        app.guide.close()
    server.shutdown()
print("ALL OK")
