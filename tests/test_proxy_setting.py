"""A proxy written by hand into config.ini: what can be mended is mended, what cannot be used is said in the
program's own words.

The proxy has no place in any window: it is typed into the file, and the program took whatever stood there. What
came of a slip was the network library's own complaint, in English, at the first translation (item 10 of an
outside review of the program; tried on a copy 2026-12-04):
- "127.0.0.1:7890", without "http://" before it: "Unknown scheme for proxy URL ..."
- "socks5://127.0.0.1:1080": "Using SOCKS proxy, but the 'socksio' package is not installed ... pip install
  httpx[socks]", which nobody who downloaded the program can do.

Now, as the file is read: an address with no "http://" before it gets one; a socks proxy is said to be of no use
here, and what to write in its place; anything else that is no address of a proxy is said to be wrong, with the
way to write it. A name and password in the address are never said back.

No request: the settings are read from files written into a folder of their own."""
import tempfile
from pathlib import Path
from _app import APP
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


# 1 ---- an address with nothing before it
for written, read in (("127.0.0.1:7890", "http://127.0.0.1:7890"), ("localhost:7890", "http://localhost:7890"),
                      ("someone:word@10.0.0.2:8080", "http://someone:word@10.0.0.2:8080"), ("proxy.example.com:3128", "http://proxy.example.com:3128")):
    cfg, said = loaded(written)
    assert said is None, "proxy = %s: the program says\n%s" % (written, said)
    assert cfg.proxy == read, "proxy = %s is read as %r" % (written, cfg.proxy)
import translator
cfg, _ = loaded("127.0.0.1:7890")
translator._openai_client(cfg)   # (the network library takes it: it raised "Unknown scheme for proxy URL" here)
translator._client(cfg)
print("1 OK an address with no http:// before it gets one, and the network library takes it")

# 2 ---- a socks proxy
for written in ("socks5://127.0.0.1:1080", "socks5h://127.0.0.1:1080", "SOCKS4://10.0.0.2:1080", "socks://127.0.0.1:1080"):
    cfg, said = loaded(written)
    assert said is not None, "proxy = %s is taken as it is (the network library cannot use it)" % written
    assert "proxy" in said and "socks" in said.lower() and "http://" in said and "pip" not in said, said
print("2 OK a socks proxy: the program says it cannot use one, and what to write instead")

# 3 ---- what is no address of a proxy
WORD = "PASSWORDsecret99"
for written in ("htp://127.0.0.1:7890", "http://127.0.0.1:port", "http://", "ftp://someone:%s@10.0.0.2:21" % WORD, "http://someone:%s@:8080" % WORD):
    cfg, said = loaded(written)
    assert said is not None, "proxy = %s is taken as it is" % written.replace(WORD, "<the password>")
    assert "proxy" in said and "http://127.0.0.1:7890" in said, said.replace(WORD, "<the password>")
    assert WORD.lower() not in said.lower(), "the message shows the password of the proxy"
print("3 OK what is no address of a proxy is said to be wrong, with the way to write one, and without its password")

# 4 ---- what is right is as it was
for written in ("", "http://127.0.0.1:7890", "https://proxy.example.com:8443", "http://someone:word@10.0.0.2:8080", "HTTP://127.0.0.1:7890"):
    cfg, said = loaded(written)
    assert said is None and cfg.proxy == written, (written, said, cfg and cfg.proxy)
print("4 OK no proxy, and a proxy written as it should be, are read as before")
print("ALL OK")
