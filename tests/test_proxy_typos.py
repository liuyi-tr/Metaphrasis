"""A proxy typed with a Chinese input method, or typed as no proxy at all: mended where it can be, said where not.

The proxy of config.ini is typed into the file by hand (8baf552: an address with no http:// before it gets one, a
socks proxy is said to be of no use). With a Chinese input method on, the colon and the full stop come out as
characters of their own, "：" "。" "．": "127.0.0.1：7890" was said to be wrong, its value shown as "…", and nothing
to tell that the colon was the matter. And what has no http:// before it was taken whatever it was:
"127.0.0.1 7890" (a space for the colon), "无" or "none" (meaning no proxy) were read as "http://127.0.0.1 7890",
"http://无", and the first translation failed with the network library's words. (Found in a review of 8baf552.)

Now the colon and full stops of a Chinese input method are read as ":" and ".". What has no http:// before it is a
host and a port ("127.0.0.1:7890", as proxy software gives it), or is said to be wrong as the file is read: with
what was written, when it is nothing like a key, the way to write it, and that no proxy is an empty proxy. A slash
may stand after the port, as an address is often copied ("127.0.0.1:7890/" was said to be wrong, though
"http://127.0.0.1:7890/" is taken: the review of 2026-12-07).

No request: the settings are read from files written into a folder of their own."""
from _app import APP  # noqa: F401

import tempfile
from pathlib import Path

import i18n
import settings

i18n.set_language("zh")
tmp = Path(tempfile.mkdtemp())
count = [0]
BASE = settings.DEFAULT_CONFIG
assert "\nproxy =\n" in BASE


def loaded(proxy):
    """-> (the settings, None) or (None, what the program says is wrong)"""
    count[0] += 1
    settings.CONFIG_PATH = tmp / ("c%d.ini" % count[0])
    settings.CONFIG_PATH.write_text(BASE.replace("\nproxy =\n", "\nproxy = %s\n" % proxy), encoding="utf-8")
    try:
        return settings.load_config(), None
    except settings.ConfigError as e:
        return None, str(e)


# 1 ---- the colon and full stops of a Chinese input method
for written in ("127.0.0.1：7890", "127。0。0。1:7890", "127．0．0．1：7890", "http://127.0.0.1：7890"):
    cfg, said = loaded(written)
    assert said is None and cfg.proxy == "http://127.0.0.1:7890", (written, said, cfg and cfg.proxy)
print("1 OK a colon and full stops typed with a Chinese input method are read as an address has them")

# 2 ---- what is no host and port
for written in ("127.0.0.1 7890", "无", "none", "localhost", "127.0.0.1:"):
    cfg, said = loaded(written)
    assert said is not None, "proxy = %s is taken: %r" % (written, cfg.proxy)
    assert written in said and "http://127.0.0.1:7890" in said and "空着" in said, said
print("2 OK what is no host and port is said to be wrong as the file is read, with what was written and how to write it")

# 3 ---- a host and port with a slash after it
for written in ("127.0.0.1:7890/", "127.0.0.1：7890/"):
    cfg, said = loaded(written)
    assert said is None and cfg.proxy == "http://127.0.0.1:7890/", (written, said, cfg and cfg.proxy)
print("3 OK a host and port with a slash after it is taken, as it is with http:// before it")
print("ALL OK")
