"""A socks proxy that comes from the system's settings, not from config.ini, is said in the program's own words.

With no proxy in config.ini, the program goes the way the system's settings say: environment variables such as
HTTP_PROXY and ALL_PROXY among them (README). A socks proxy cannot be used by it. Written into config.ini, that is
said as the file is read (8baf552); set in an environment variable, as some set ALL_PROXY=socks5://… for the tools
they use on the command line, it was the network library's own complaint at the first translation, in English:
"Using SOCKS proxy, but the 'socksio' package is not installed … pip install httpx[socks]", which nobody who
downloaded the program can do, and on the way that is meant for a crash ("翻译时出错"). (Found in a review of
8baf552 with ALL_PROXY set in the process only, 2026-12-05.)

Now: with no proxy in config.ini and a socks proxy from the system's settings, the program says so, and what to write
into config.ini instead (a proxy written there is used, and the system's settings are not followed). With a proxy in
config.ini, the system's settings are not looked at.

The environment is set in this process only; nothing leaves this computer (the address the program is pointed at
does not exist, and the proxy in config.ini is a port on this computer that nothing listens on)."""
from _app import APP  # noqa: F401

import os
import tempfile
import types
from pathlib import Path

import i18n
import settings

settings.CONFIG_PATH = Path(tempfile.mkdtemp()) / "config.ini"
i18n.set_language("zh")
from PIL import Image
import translator as T
from ocr_win import OcrLine

for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy", "NO_PROXY", "no_proxy"):
    os.environ.pop(k, None)
os.environ["ALL_PROXY"] = "socks5://127.0.0.1:1080"
picture, lines = Image.new("RGB", (300, 60), "white"), [OcrLine(0, "Hello", (5, 5, 100, 30))]


def cfg(provider, proxy=""):
    return types.SimpleNamespace(provider=provider, base_url="https://api.example.invalid/v1", api_key="sk-made-up-0000000000",
                                 model="claude-fable-5-2" if provider == "claude" else "m", vision="false", proxy=proxy,
                                 target_language="简体中文", effort="low", company="custom")


def said(c):
    try:
        T.translate(c, picture, lines)
    except T.TranslateError as e:
        return "TranslateError", str(e)
    except Exception as e:   # (what it was: an ImportError from the network library, a crash to the program)
        return type(e).__name__, str(e)
    return None, ""


# 1 ---- a socks proxy from the system, nothing in config.ini: said in the program's words, for both kinds of service
for provider in ("openai", "claude"):
    kind, text = said(cfg(provider))
    assert kind == "TranslateError" and "socks" in text and "config.ini" in text and "pip" not in text, (provider, kind, text[:200])
print("1 OK a socks proxy from the system's settings is said in the program's own words, with what to write instead")

# 2 ---- a proxy in config.ini: the system's settings are not looked at
T._openai_clients.clear()
T._client_cache = None
kind, text = said(cfg("openai", proxy="http://127.0.0.1:9"))
assert kind == "TranslateError" and "socks" not in text, (kind, text[:200])
print("2 OK with a proxy in config.ini, a socks proxy of the system's is not said")
os.environ.pop("ALL_PROXY", None)
print("ALL OK")
