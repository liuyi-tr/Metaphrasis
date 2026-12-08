"""A choice from the tray menu (settings.set_option) lands where the program reads it: in [options], whatever the
user wrote by hand around it. Free, no network.

1  a key spelled another way (Target_Language) or written with ":" is the one changed: the choice is read back
   (a second line was added at the top of the section, and the user's own line, read after it, won)
2  "[options]" said in a comment is no section: a choice that has no line yet goes under the real one, and the
   file can be read (the line went into the comment, before any section: the whole file could not be read)
3  the same key under another section is left alone: the line in [options] is changed (the first one in the
   file was changed, and the choice was not read back)
4  a file with no [options] but a comment naming it gets the section at its end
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


def loads():
    return settings.load_config()


# 1 ---- the key as the user spelled it, or with ":"
for written in ("Target_Language = English", "TARGET_LANGUAGE=English", "target_language: English", "  Target_Language : English"):
    put("[api]\napi_key = x\n\n[options]\n; 译文语言\n" + written + "\nuse_cache = true\n")
    settings.set_option("target_language", "日本語")
    assert loads().target_language == "日本語", (written, now())
    text = now()
    said = [l for l in text.split("\n") if re.match(r"[ \t]*target_language[ \t]*[=:]", l, re.I)]
    assert said == ["target_language = 日本語"], (written, text)
    assert "; 译文语言\n" in text and "use_cache = true\n" in text and "api_key = x\n" in text, (written, text)
print("1 OK a key spelled another way, or written with \":\", is the one changed, and the choice is read back")

# 2 ---- "[options]" said in a comment above everything
head = "; 托盘里的选择写在下面的 [options] 里，也可以手改\r\n"
put(head + "[api]\r\napi_key = x\r\n\r\n[options]\r\ntarget_language = 中文\r\n")
settings.set_option("convert_typing", "false")
text = now()
assert text == head + "[api]\r\napi_key = x\r\n\r\n[options]\r\nconvert_typing = false\r\ntarget_language = 中文\r\n", text
cfg = loads()
assert cfg.convert_typing is False and cfg.target_language == "中文", now()
print("2 OK \"[options]\" said in a comment is no section: the choice goes under the real one, and the file is read")

# 3 ---- the same key under another section
put("[api]\napi_key = x\ntarget_language = 中文\n\n[options]\ntarget_language = English\n")
settings.set_option("target_language", "Deutsch")
assert loads().target_language == "Deutsch", now()
assert "[api]\napi_key = x\ntarget_language = 中文\n" in now(), now()
print("3 OK the same key under another section is left alone; the one in [options] is changed")

# 4 ---- no [options], only a comment naming it
put("; 没有 [options] 的旧文件\n[api]\napi_key = x\n")
settings.set_option("ui_language", "English")
assert settings._get_in(now(), "options", "ui_language") == "English" and now().startswith("; 没有 [options] 的旧文件\n[api]\n"), now()
assert loads().ui_language == "English", now()
print("4 OK a file with no [options] but a comment naming it gets the section at its end")

# 5 ---- a header with something after the ]: to the parser it is [options] all the same (another [options] was added
# at the end with the choice, and the file was left with two)
for header in ("[options] ; mine", "[options]\u3000", "[options]\u00a0"):
    put("[api]\r\napi_key = x\r\n\r\n" + header + "\r\ntarget_language = English\r\n")
    settings.set_option("target_language", "Deutsch")
    settings.set_option("convert_typing", "false")
    assert now() == "[api]\r\napi_key = x\r\n\r\n" + header + "\r\nconvert_typing = false\r\ntarget_language = Deutsch\r\n", (header, now())
    assert loads().target_language == "Deutsch" and loads().convert_typing is False, (header, now())
print("5 OK a header with a comment or a full-width or no-break space after it is [options], as the parser reads it")

# 6 ---- a line the parser reads the choice from that is not found to be changed (a full-width space before its =,
# or at its start): the choice is read all the same (the line put in was read before the user's, which won)
for start in ("[api]\napi_key = x\n\n[options]\ntarget_language\u3000= English\nuse_cache = true\n",
              "[api]\napi_key = x\n\n[options]\n\u3000target_language = English\nuse_cache = true\n",
              "[saved.x]\n\u3000[options]\ntarget_language = English\n[api]\napi_key = x\n"):
    put(start)
    settings.set_option("target_language", "Deutsch")
    assert loads().target_language == "Deutsch", (start, now())
    assert now().startswith(start) or now().count("Deutsch") == 1, (start, now())
print("6 OK a line the choice is read from that is not found: the choice is read all the same")
print("ALL OK")
