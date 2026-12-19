"""What the program says to the model, word for word, is kept beside this file; a change to it is a change that is seen.

The rules the model is given (what to translate and how, how to group the lines, how to answer) are what the
translations are made of. A change of a word there compiles, and every other suite passes it: none of them asks the
model. "The translation of a block is in one line, unless the original lists things line by line" made into "keep
the original's line breaks" passed them all, and every wrapped paragraph would have come back cut where the original
wrapped, and been set row by row (render: a block whose translation has as many lines as the block has rows).

Here what is sent is taken as the program puts it together; translator._call is stood in for, and nothing is sent:
1. a screenshot with lines, of Claude (with what the OCR left out asked for, and a word the OCR read held back)
2. a screenshot where the OCR found no lines
3. a screenshot in a script there is no OCR pack for: of Claude (the model lists the lines), of another service
   (the scraps handed over, and the note that they are scraps)
4. the same screenshot as 1 refused three times: asked again with the text alone
5. the system prompt into the other target languages; the note another service is given besides
6. a message converted in the input box
with the answer's format, the room for it and the model asked. It is compared with said_to_model.txt.

A change meant to be made: run this file with --update, and say in the commit what the model is told now and why.
The diff of said_to_model.txt is then what the reviewer reads."""
from _app import APP

import difflib
import json
import sys
import tempfile
import types
from pathlib import Path

from PIL import Image

import settings

settings.CONFIG_PATH = Path(tempfile.mkdtemp()) / "config.ini"  # (nothing is written to the folder under test)

import translator
from ocr_win import OcrLine

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
KEPT = Path(__file__).resolve().parent / "said_to_model.txt"
PICTURE = Image.new("RGB", (800, 600), (255, 255, 255))
LINES = [OcrLine(0, "Settings", (40, 20, 160, 44)),
         OcrLine(1, "Choose where downloaded files are saved and how", (40, 70, 520, 92)),
         OcrLine(2, "long they are kept before they are removed.", (40, 96, 470, 118)),
         OcrLine(3, "Set DOWNLOAD_DIR to change it.", (40, 140, 380, 162)),
         OcrLine(4, "Cancel", (600, 540, 680, 566))]


class Asked(BaseException):
    """The request that was to be sent: it ends the call there (the program takes no BaseException for its own)."""


def config(**changed):
    return types.SimpleNamespace(**dict(dict(model="claude-fable-5-2", effort="high", target_language="简体中文",
                                             provider="claude", api_key="x", proxy=""), **changed))


def asked(do, refused=False):
    """The request `do` sends; refused: the one sent with no picture, after the ones with a picture are refused."""
    def fake_call(cfg, params, on_text, plain=False, alive=None):
        pictured = any(b["type"] != "text" for m in params["messages"] for b in m["content"])
        if refused and pictured:
            return translator._Resp("", "refusal", {"prompt_tokens": 10, "completion_tokens": 0})
        raise Asked(params)

    translator._call = fake_call
    try:
        do()
    except Asked as sent:
        return sent.args[0]
    raise AssertionError("nothing was sent")


def written(title, params):
    out = [f"===== {title} =====", f"model: {params['model']}", f"max_tokens: {params['max_tokens']}"]
    if "output_config" in params:
        out.append("output_config: " + json.dumps(params["output_config"], ensure_ascii=False, sort_keys=True, indent=1))
    out += ["--- system ---", params["system"]]
    for m in params["messages"]:
        for b in m["content"]:
            out += [f"--- {m['role']} ---", b["text"]] if b["type"] == "text" else [f"--- {m['role']}: a picture ({b['source']['media_type']}) ---"]
    return "\n".join(out)


said = [
    written("1 a screenshot with lines (Claude)",
            asked(lambda: translator.translate(config(), PICTURE, LINES))),
    written("1b a screenshot with lines, the skipping on: the model is asked whether it is the target language already (Claude)",
            asked(lambda: translator.translate(config(skip_chinese=True), PICTURE, LINES))),
    written("1c the same, into English, of another service",
            asked(lambda: translator.translate(config(skip_chinese=True, provider="openai", model="gpt-x", target_language="English"), PICTURE, LINES))),
    written("2 a screenshot where the OCR found no lines (Claude)",
            asked(lambda: translator.translate(config(), PICTURE, []))),
    written("3a no OCR pack for the script (Claude)",
            asked(lambda: translator.translate(config(), PICTURE, LINES, unreliable=True))),
    written("3b no OCR pack for the script (another service)",
            asked(lambda: translator.translate(config(provider="openai", model="gpt-x"), PICTURE, LINES, unreliable=True))),
    written("4 a screenshot with lines refused three times: the text alone",
            asked(lambda: translator.translate(config(), PICTURE, LINES), refused=True)),
]
said += ["===== 5 the system prompt into %s =====\n%s" % (target, translator.system_prompt(target))
         for target in ("繁體中文", "English", "日本語")]
said.append("===== 5 told another service besides =====\n" + translator.JSON_NOTE)
said.append("===== 5 told another service besides, the skipping on =====\n" + translator.JSON_NOTE_ALREADY)
said.append("===== 5 told another service besides, shown the picture =====\n" + translator.ALIGN_RULE_OTHERS + translator.JSON_NOTE.replace(*translator._WITH_ALIGN))
said.append(written("6 a message converted in the input box",
                    asked(lambda: translator.convert_text(config(), "明天下午三点开会，别迟到", "English"))))
now = "\n\n".join(said) + "\n"

if "--update" in sys.argv:
    KEPT.write_text(now, encoding="utf-8", newline="\n")
    print("said_to_model.txt is written anew: say in the commit what the model is told now and why")
    sys.exit(0)
kept = KEPT.read_text(encoding="utf-8")
if now != kept:
    print("\n".join(difflib.unified_diff(kept.splitlines(), now.splitlines(), "said_to_model.txt (kept)", "said now", lineterm="", n=1)))
    raise AssertionError("what the program says to the model has changed (above). Meant so: run this file with --update, "
                         "and say in the commit what the model is told now and why")
print("1 OK what the program says to the model, of a screenshot (with lines, without, in a script with no OCR pack, "
      "refused), into each language, and of a message converted, is what was kept")
print("ALL OK")
