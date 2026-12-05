"""What the program says about a mistake in config.ini never carries a key, and a space before a line is no mistake.

A message about the settings is shown in a window (and may be read out of a screen that is shared, or copied into
a question for help). It said the wrong value back, whatever that was:

- A line that begins with a space was read as the rest of the line before it. The line of the key, with a space
  before it, under "provider = claude" made the provider "claude" and that whole line: the window said the provider
  was wrong (it was not) and showed the key. The program itself, when it writes a line, takes such a line for what
  it is.
- A key pasted after the wrong name (after "provider", after "model") was said back.
- A line with no "=" in it, or one before the first [section], was quoted whole by the parser's own message.
- An address with a name and a password in it was said back with them.

Now: a line is read without the blanks before it (no setting has a second line). A wrong value is said back only
when it is short, of one line, and nothing like a key; otherwise "…" stands for it. A line the parser cannot read
is named by its number. Of an address, the name and password and what follows a "?" are left out.

No request, no real settings: every file is written into a folder of its own."""
import tempfile
from pathlib import Path
from _app import APP
import settings

KEY = "sk-ant-TEST" + "0aB1cD2eF3gH4iJ5kL6mN7oP8qR9"                 # made up
OTHER = "0123456789abcdef0123456789abcdef" + "." + "AbCdEfGh12345678"   # made up: of a kind the masking of the history does not know
SHORT = "Zx9Kq2Lm7Rt4Vb8Nc1Yd"                                         # made up: 20 characters, no shape at all
WORD = "PASSWORDsecret99"
tmp = Path(tempfile.mkdtemp())
count = [0]


def loaded(body):
    """-> (the settings, None) or (None, what the program says is wrong)"""
    count[0] += 1
    settings.CONFIG_PATH = tmp / ("c%d.ini" % count[0])
    settings.CONFIG_PATH.write_text(body, encoding="utf-8")
    try:
        return settings.load_config(), None
    except settings.ConfigError as e:
        assert e.__cause__ is None and e.__context__ is None or e.__suppress_context__, "the parser's own message, which quotes the line, travels with the error"
        return None, str(e)


def kept_out(said, *secrets):
    low = said.lower()
    for secret in secrets:
        for at in range(0, len(secret) - 9, 3):   # (no ten characters of it in a row, in whatever case)
            assert secret[at:at + 10].lower() not in low, "the message shows %r of a key:\n%s" % (secret[at:at + 10], said)


BASE = settings.DEFAULT_CONFIG
assert "\napi_key =\n" in BASE and "\nprovider = claude\n" in BASE and "\nmodel = claude-sonnet-5-5\n" in BASE

# 1 ---- a space before a line
for blank in (" ", "\t", "    "):
    cfg, said = loaded(BASE.replace("\napi_key =\n", "\n%sapi_key = %s\n" % (blank, KEY)))
    assert said is None, "a blank before the line of the key: the program says\n%s" % said.replace(KEY, "<the key>").replace(KEY.lower(), "<the key, in small letters>")
    assert cfg.api_key == KEY and cfg.provider == "claude", (cfg.provider, len(cfg.api_key))
cfg, said = loaded(BASE.replace("\nmodel = claude-sonnet-5-5\n", "\n  model = claude-haiku-5-5\n").replace("\napi_key =\n", "\napi_key = %s\n" % KEY))
assert said is None and cfg.model == "claude-haiku-5-5" and cfg.api_key == KEY, said
print("1 OK a line with blanks before it is read as the line it is: the key, the provider and the model are right")

# 2 ---- a key after the wrong name
for secret in (KEY, OTHER, SHORT):
    for name, old in (("provider", "provider = claude"), ("model", "model = claude-sonnet-5-5")):
        cfg, said = loaded(BASE.replace("\n%s\n" % old, "\n%s = %s\n" % (name, secret)))
        assert said is not None and name in said, "%s = <a key> is taken as it is" % name
        kept_out(said, secret)
cfg, said = loaded(BASE.replace("\nprovider = claude\n", "\nprovider = openai\n").replace("\nbase_url =\n", "\nbase_url = %s\n" % KEY))
assert said is not None
kept_out(said, KEY)
print("2 OK a key pasted after provider, model or base_url is not said back")

# 3 ---- a line the parser cannot read
body = BASE.replace("\napi_key =\n", "\napi_key %s\n" % KEY)
cfg, said = loaded(body)
number = body.split("\n").index("api_key %s" % KEY) + 1
assert said is not None and str(number) in said, "a line with no '=': %r (it is line %d)" % (said and said.replace(KEY, "<the key>"), number)
kept_out(said, KEY)
cfg, said = loaded("api_key = %s\n" % OTHER + BASE)
assert said is not None and "1" in said
kept_out(said, OTHER)
print("3 OK a line that cannot be read is named by its number (%d), not quoted" % number)

# 4 ---- an address with a name and a password
for url in ("http://someone:%s@example.com/v1" % WORD, "ftp://someone:%s@example.com/v1" % WORD, "https//example.com/v1?key=%s" % SHORT):
    cfg, said = loaded(BASE.replace("\nprovider = claude\n", "\nprovider = openai\n").replace("\nbase_url =\n", "\nbase_url = %s\n" % url))
    assert said is not None and "base_url" in said, url.replace(WORD, "<the password>")
    kept_out(said, WORD, SHORT)
assert "base_url =" in BASE
print("4 OK of an address that is wrong, the name and password and what follows the '?' are not said back")

# 5 ---- what is harmless is still said back
cfg, said = loaded(BASE.replace("\nprovider = claude\n", "\nprovider = claud\n"))
assert said is not None and "claud" in said, said
cfg, said = loaded(BASE.replace("\nmodel = claude-sonnet-5-5\n", "\nmodel = gpt-6.2-sol\n"))
assert said is not None and "gpt-6.2-sol" in said, said
cfg, said = loaded(BASE.replace("\nprovider = claude\n", "\nprovider = openai\n").replace("\nbase_url =\n", "\nbase_url = http://example.com/v1\n"))
assert said is not None and "example.com" in said, said
cfg, said = loaded(BASE.replace("\napi_key =\n", "\napi_key = %s\n" % KEY))
assert said is None and cfg.api_key == KEY and cfg.provider == "claude" and cfg.model == "claude-sonnet-5-5"
print("5 OK a short wrong word, a wrong model name and a wrong address are said back as before; a right file is read as before")
print("ALL OK")
