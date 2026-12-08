"""The options a config.ini lacks are added where the program reads them, and one it has is not added again,
whatever the user wrote by hand. Free, no network.

1  a key spelled another way (Target_Language) or written with ":" is there: nothing is added for it, and the
   user's own choice is read (a default line was added after it, read last, and the choice became the default)
2  [options] that is not the last section: what is added goes under [options] (it went into the section after
   it, where nothing reads it: a line added there and then changed by hand did nothing)
3  "[options]" said only in a comment: the section is added with the lines (the lines went into the section that
   was last, where nothing reads them)
4  a file read twice is changed once
"""
import re, tempfile
from pathlib import Path
from _app import APP
import settings

tmp = Path(tempfile.mkdtemp())
P = tmp / "config.ini"
settings.CONFIG_PATH = P


def put(text):
    P.write_bytes(text.encode("utf-8"))


def now():
    return P.read_bytes().decode("utf-8")


def changed_by_hand(old, new):
    """The user changes a line the program added (the last one of its kind) and saves the file."""
    text = now()
    at = text.rindex(old)
    put(text[:at] + new + text[at + len(old):])


# 1 ---- the key as the user spelled it, or with ":"
for written in ("Target_Language = English", "TARGET_LANGUAGE=English", "target_language: English", "  Target_Language : English"):
    put("[api]\napi_key = x\n\n[options]\n" + written + "\n")
    assert settings.load_config().target_language == "English", (written, now())
    said = [l for l in now().split("\n") if re.match(r"[ \t]*target_language[ \t]*[=:]", l, re.I)]
    assert said == [written], (written, now())
print("1 OK a key spelled another way, or written with \":\", is there: nothing is added for it, and the choice is read")

# 2 ---- a section after [options]
put("[api]\napi_key = x\n\n[options]\ntarget_language = English\n\n[saved.deepseek]\napi_key = y\n")
settings.load_config()
assert settings._get_in(now(), "saved.deepseek", "save_images") is None, now()
changed_by_hand("save_images = false", "save_images = true")
cfg = settings.load_config()
assert cfg.save_images is True and cfg.target_language == "English", now()
assert settings._get_in(now(), "saved.deepseek", "api_key") == "y", now()
print("2 OK [options] that is not the last section: what is added goes under [options]")

# 3 ---- "[options]" said only in a comment
put("; 选项在 [options] 里\n[api]\napi_key = x\n")
settings.load_config()
assert settings._get_in(now(), "api", "save_images") is None, now()
changed_by_hand("save_images = false", "save_images = true")
assert settings.load_config().save_images is True, now()
print("3 OK \"[options]\" said only in a comment: the section is added with the lines")

# 4 ---- read twice, changed once
for start in ("[api]\napi_key = x\n\n[options]\nTarget_Language = English\n\n[saved.deepseek]\napi_key = y\n",
              "; 选项在 [options] 里\n[api]\napi_key = x\n"):
    put(start)
    settings.load_config()
    once = now()
    settings.load_config()
    assert now() == once, (start, once, now())
print("4 OK a file read twice is changed once")

# 5 ---- a header with something after the ]: a comment, a full-width space, a no-break space. To the parser it is
# [options] all the same (a whole section of defaults was added after it, read last: the user's choices were gone)
for header in ("[options] ; mine", "[options]\u3000", "[options]\u00a0", "  [options]\t"):
    put("[api]\r\napi_key = x\r\n\r\n" + header + "\r\ntarget_language = English\r\nsave_images = true\r\n")
    cfg = settings.load_config()
    assert (cfg.target_language, cfg.save_images) == ("English", True) and now().count("[options]") == 1, (header, now())
    assert "\r\n" + header + "\r\ntarget_language = English\r\nsave_images = true\r\n" in now() and "\r\r" not in now(), (header, now())
print("5 OK a header with a comment or a full-width or no-break space after it is [options], as the parser reads it")

# 6 ---- what the parser reads the user's choice from, however it is written: a full-width space before the [ of the
# header right after another header, or before the = of the line; a line begun with one, first under the header; the
# choice set under [DEFAULT]. (No default line is added after it, read last in its place)
for start in ("[saved.x]\n\u3000[options]\ntarget_language = English\nsave_images = true\n[api]\napi_key = x\n",
              "[api]\napi_key = x\n\n[options]\ntarget_language\u3000= English\nsave_images\u00a0= true\n",
              "[api]\napi_key = x\n\n[options]\n\u3000target_language = English\nsave_images = true\n",
              "[DEFAULT]\ntarget_language = English\nsave_images = true\n\n[api]\napi_key = x\n\n[options]\nconvert_typing = true\n"):
    put(start)
    cfg = settings.load_config()
    assert (cfg.target_language, cfg.save_images) == ("English", True), (start, now())
    assert now().startswith(start) and settings.load_config().target_language == "English", (start, now())
    assert len(re.findall(r"target_language", now())) == 1, (start, now())
print("6 OK the choice is read where the parser reads it, however it is written; no default is added after it")
print("ALL OK")
