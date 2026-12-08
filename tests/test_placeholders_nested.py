"""What is put away behind a placeholder comes back whole, also where one pattern took in what another had put away.

Before a picture's text is sent, what sets the provider's safety filter off and needs no translating (keys, the names
of settings, paths, a tool's permission such as Bash(...)) is put away behind a placeholder ⟦n⟧, and put back into
the translation afterwards. The patterns are gone through one after another over the same line. A tool's permission
takes everything between its brackets, and so took in a placeholder an earlier pattern had made there: of
"Allow Bash(echo $ANTHROPIC_API_KEY)?" the name of the key became ⟦1⟧, and then "Bash(echo $⟦1⟧)" became ⟦2⟧. Only
⟦2⟧ was put back, once, and the translation showed "Bash(echo $⟦1⟧)": a placeholder where the name had been, and the
name lost. The same with a file's name ("Read(README_CN.md)" came back as "Read(⟦1⟧.md)"), in the text the model
names that the OCR had left out, and in the pieces the model drops and that are added after the translation.

1. a whole request: the lines with such a permission come back in the translation as they were
2. the text the OCR had left out, as the model names it, comes back the same way
3. a placeholder the model dropped is added after the translation as it was
4. what has no permission round it is put away and comes back as before

No request is made: the model's answers are made up here. It keeps the placeholders as it is told to."""
from _app import APP

import json
import re
import types

from PIL import Image

import translator
from ocr_win import OcrLine

ORIGINALS = ["Allow Bash(echo $ANTHROPIC_API_KEY)?", "Allow Read(README_CN.md)?", "Allow Edit(src/MY_APP/main.py)?"]
LINES = [OcrLine(i, text, (20, 20 + 40 * i, 400, 44 + 40 * i)) for i, text in enumerate(ORIGINALS)]
PERMISSIONS = [re.search(r"\w+\([^)]*\)", text).group(0) for text in ORIGINALS]


def sent_lines(params):
    """What each line said in the request: {id: text}."""
    said = {}
    for message in params["messages"]:
        for part in message["content"] if isinstance(message["content"], list) else [{"type": "text", "text": message["content"]}]:
            for row in part.get("text", "").splitlines() if part.get("type") == "text" else []:
                m = re.match(r"(\d+) \| [\d,]+ \| (.*)$", row)
                if m:
                    said[int(m.group(1))] = m.group(2)
    return said


def keeping(make):
    """A model that keeps every placeholder of a line where it was, as it is told to (MASK_NOTE)."""
    def fake_call(cfg, params, on_text, plain=False, alive=None):
        text = json.dumps(make(sent_lines(params)), ensure_ascii=False)
        on_text(text)
        return translator._Resp(text, "end_turn", {"prompt_tokens": 10, "completion_tokens": 10})
    return fake_call


def ask(make, lines=LINES):
    cfg = types.SimpleNamespace(model="claude-fable-5-2", effort="low", target_language="简体中文", provider="claude", api_key="x", proxy="")
    real = translator._call
    translator._call = keeping(make)
    try:
        return translator.translate(cfg, Image.new("RGB", (640, 200), "white"), lines)
    finally:
        translator._call = real


def allow(said):
    """允许 <what the line had in place of the permission> 吗？"""
    return "允许 " + said[len("Allow "):-1] + " 吗？"


# 1 ---- a whole request
result = ask(lambda said: {"blocks": [{"line_ids": [i], "translation": allow(said[i])} for i in sorted(said)], "extra": []})
got = [b.translation for b in result.blocks]
wrong = [(want, out) for want, out in zip(PERMISSIONS, got) if out != "允许 " + want + " 吗？"]
assert not wrong, "a permission did not come back as it was (it was, it came back as): %r" % wrong
assert not re.search("⟦", result.translation_text), result.translation_text
print("1 OK lines with a tool's permission come back in the translation as they were")

# 2 ---- the text the OCR had left out, as the model names it (EXTRA_RULES)
listed = [OcrLine(0, "Your changes have been saved.", (20, 20, 300, 44))]
named = "Allow Bash(echo $ANTHROPIC_API_KEY)?"


def with_extra(said):
    # the model names a line the OCR left out; in it, the placeholders of what was sent stand for the same things
    away = re.findall(r"⟦\d+⟧", " ".join(said.values()))
    return {"blocks": [{"line_ids": [0], "translation": "你的更改已保存。"}],
            "extra": [{"lines": [{"left": 20, "top": 60, "right": 400, "bottom": 84, "text": named}],
                       "translation": "允许 " + (away[0] if away else "Bash(echo $ANTHROPIC_API_KEY)") + " 吗？"}]}


masked, table = translator._mask_lines([OcrLine(0, "see Bash(echo $ANTHROPIC_API_KEY) and Read(README_CN.md)", (0, 0, 10, 10))])
for key, value in table.items():
    assert "⟦" not in value, "what a placeholder stands for holds another placeholder (%s: %r)" % (key, value)
result = ask(with_extra, lines=listed + [OcrLine(1, "Bash(echo $ANTHROPIC_API_KEY)", (20, 100, 300, 124))])
assert [m.translation for m in result.extra] == ["允许 Bash(echo $ANTHROPIC_API_KEY) 吗？"], [m.translation for m in result.extra]
print("2 OK what a placeholder stands for is the line's own text; the text the OCR left out comes back the same way")

# 3 ---- a placeholder the model dropped
result = ask(lambda said: {"blocks": [{"line_ids": [i], "translation": "允许吗？"} for i in sorted(said)], "extra": []})
got = [b.translation for b in result.blocks]
assert got == ["允许吗？（%s）" % p for p in PERMISSIONS], got
print("3 OK a dropped placeholder is added after the translation as it was")

# 4 ---- as before: what has no permission round it
plain = [OcrLine(0, "Set ANTHROPIC_API_KEY in ~/.config/app/settings.json", (20, 20, 500, 44))]
result = ask(lambda said: {"blocks": [{"line_ids": [0], "translation": "在 %s 里设置 %s" % tuple(reversed(re.findall(r"⟦\d+⟧", said[0])))}], "extra": []},
             lines=plain)
assert result.blocks[0].translation == "在 ~/.config/app/settings.json 里设置 ANTHROPIC_API_KEY", result.blocks[0].translation
print("4 OK what has no permission round it is put away and comes back as before")
print("ALL OK")
