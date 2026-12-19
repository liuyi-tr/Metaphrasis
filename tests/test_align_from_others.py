"""Another service that is shown the picture is asked how each block is set, as Claude is.

How a block is set (left, centred, at the right) was told by the program, from what it could measure about the
lines, and Claude said it besides (translator.ALIGN_RULE); the layout goes by the word now, and has the margins of
the source only where there is none (render, 2026-12-19). Another service was not asked: with it, a centred
heading, the label of a button and a column of numbers were all set at the left. He chose (2026-12-19, "3") to have
the services that are shown the picture asked as well; one that is not shown it (it cannot see pictures: DeepSeek)
would only guess from the words, and is not asked.

1. shown the picture, another service is told the rule and shown "align" in the form of its answer; not shown it,
   or asked for plain text (a converted message), it is told neither
2. what it says comes back with the blocks: its word for each, as Claude's

No request is made: the answers are made up here."""
from _app import APP
import json
import types

from PIL import Image

import ocr_win
import translator

asked = []


def answering(data):
    def fake_call(cfg, params, on_text, plain=False, alive=None):
        asked.append(params)
        text = json.dumps(data, ensure_ascii=False)
        on_text(text)
        return translator._Resp(text, "end_turn", {"prompt_tokens": 10, "completion_tokens": 10})
    return fake_call


cfg = types.SimpleNamespace(model="gpt-x", effort="low", target_language="简体中文", provider="openai", api_key="x", proxy="",
                            skip_chinese=False)
picture = Image.new("RGB", (400, 60), (255, 255, 255))
lines = [ocr_win.OcrLine(0, "Welcome to the fair", (120, 20, 280, 40)), ocr_win.OcrLine(1, "Total", (330, 20, 380, 40))]

# 1 ---- what it is told
real = translator._call
translator._call = answering({"blocks": [{"line_ids": [0], "translation": "欢迎", "align": "center"}, {"line_ids": [1], "translation": "合计", "align": "right"}]})
try:
    result = translator.translate(cfg, picture, lines)
finally:
    translator._call = real
params = asked[-1]
shown = translator._to_openai_messages(params, True)[0]["content"]
blind = translator._to_openai_messages(params, False)[0]["content"]
plain = translator._to_openai_messages(params, True, plain=True)[0]["content"]
assert "对齐方式" in shown and '"align"' in shown, "shown the picture, another service is not asked how each block is set"
assert "对齐方式" not in blind and '"align"' not in blind, "not shown the picture, another service is asked how each block is set"
assert "对齐方式" not in plain and '"align"' not in plain, "asked for plain text, another service is asked how each block is set"
print("1 OK shown the picture, another service is asked how each block is set; not shown it, or asked for plain text, it is not")

# 2 ---- what it says comes back with the blocks
assert [b.align for b in result.blocks] == ["center", "right"], [b.align for b in result.blocks]
# ... written otherwise than Claude writes it ("Center", " right", "centre": the review of 2026-12-19, ninth round),
# it is the same word; what is no one word of the three (the example copied) is none
for word, meant in (("Center", "center"), (" right ", "right"), ("centre", "center"), ("LEFT", "left"), ("left 或 center 或 right", None), (3, None)):
    assert translator._said({"align": word}) == meant, (word, translator._said({"align": word}), meant)
print("2 OK its word comes back with each block, however it is written")
print("ALL OK")
