"""A connection that is taken and never answered is given up after a quarter of a minute, not after two minutes.

Where the way out needs a proxy and none is set, or a wall on the way takes connections and drops what follows,
the other end takes the connection and then says nothing. The program waited as long for that as it waits for an
answer that is being thought about: 120 seconds, and with Claude three times over. Measured on a copy of the
program against a listener on this computer (2026-12-04, item 9 of an outside review): 362 seconds before it said
"the connection timed out", with nothing but the waiting light to be seen all that time.

Now making the connection has a wait of its own, 15 seconds (translator.CONNECT_WAIT). The wait for the answer is
as it was: a model that thinks may be silent for long.

Stood in for the other end: a listener on this computer that takes every connection and never says a word. The
program is pointed at it over https, as it speaks to every company: what never comes is the other end's half of
the greeting that begins such a connection. Nothing leaves this computer; the key is no key.

1. Claude: the second try comes within 20 seconds of the first (it came after 121)
2. the companies with an OpenAI-compatible API: the error is there within 20 seconds, and says it is the connection"""
import os
import socket
import tempfile
import threading
import time
from pathlib import Path
from _app import APP

os.environ["NO_PROXY"] = "127.0.0.1,localhost"
import i18n
import settings

tmp = Path(tempfile.mkdtemp())
settings.CONFIG_PATH = tmp / "config.ini"
i18n.set_language("zh")

from PIL import Image
import translator as T
from ocr_win import OcrLine


def listener():
    """-> (the port, the times at which a connection was taken)"""
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(16)
    taken, held = [], []

    def run():
        while True:
            conn, _ = server.accept()
            taken.append(time.perf_counter())
            held.append(conn)   # (kept open, never answered)

    threading.Thread(target=run, daemon=True).start()
    return server.getsockname()[1], taken


def asked(cfg, out):
    began = time.perf_counter()
    try:
        T.translate(cfg, Image.new("RGB", (200, 80), (255, 255, 255)), [OcrLine(0, "Hello", (10, 10, 60, 30))])
        out.append((time.perf_counter() - began, "no error"))
    except Exception as e:
        out.append((time.perf_counter() - began, "%s: %s" % (type(e).__name__, e)))


KEY = "sk-ant-TEST" + "0" * 24
body = settings.DEFAULT_CONFIG.replace("\napi_key =\n", "\napi_key = %s\n" % KEY)

port1, taken1 = listener()
T.API_BASE_URL = "https://127.0.0.1:%d" % port1
settings.CONFIG_PATH.write_text(body, encoding="utf-8")
claude = settings.load_config()
port2, taken2 = listener()
settings.CONFIG_PATH = tmp / "other.ini"
settings.CONFIG_PATH.write_text(body.replace("\nprovider = claude\n", "\nprovider = openai\n").replace("\nmodel = claude-sonnet-5-5\n", "\nmodel = some-model\n")
                                .replace("\nbase_url =\n", "\nbase_url = https://127.0.0.1:%d/v1\n" % port2), encoding="utf-8")
other = settings.load_config()
assert claude.provider == "claude" and other.provider == "openai" and not claude.proxy and not other.proxy

said1, said2 = [], []
began = time.perf_counter()
threading.Thread(target=asked, args=(claude, said1), daemon=True).start()
threading.Thread(target=asked, args=(other, said2), daemon=True).start()
while time.perf_counter() - began < 24 and (len(taken1) < 2 or not said2):
    time.sleep(0.2)

# 1 ---- Claude
assert taken1, "the listener was never reached"
assert len(taken1) >= 2, "24 seconds after it began, the program is still waiting on its first connection to Claude (%d taken)" % len(taken1)
gap = taken1[1] - taken1[0]
assert gap <= 20, "the second try came %.0f seconds after the first" % gap
print("1 OK Claude: a connection that is never answered is given up after %.0f seconds, and tried again" % gap)

# 2 ---- the others
assert taken2, "the second listener was never reached"
assert said2, "24 seconds after it began, the program is still waiting on its connection to the other company's address"
took, message = said2[0]
assert took <= 20 and message.startswith("TranslateError") and "超时" in message, "after %.0f seconds: %s" % (took, message)
assert KEY not in message
print("2 OK an OpenAI-compatible address: after %.0f seconds the program says the connection timed out" % took)
assert 5 <= getattr(T, "CONNECT_WAIT", 0) <= 20, "the wait for a connection is %r seconds" % (getattr(T, "CONNECT_WAIT", None),)
print("ALL OK")
