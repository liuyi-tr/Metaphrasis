"""How a block is set comes from the model. The program measures the middle and the right end, and does not decide.

The model already says left, center or right for every block (translator.ALIGN_RULE). The layout used to guess
that itself, from empty room, shared middles and shared ends, and took the model's word only where it had found
nothing. Now, when the model says how a block is set, that is how it is set. Without the word (another service),
the fallback is only the margins of the source: about as much room on the left as on the right is centred, a
small margin on the right and a large one on the left is at the right, anything else is at the left.

1. the model says center: the translation stands about the middle of the source, even where the old guess said left
2. the model says right: the translation ends where the source ended, even with another item on the same row
3. the model says left: the translation begins where the source began, even where the old guess said centred
4. no align: the margin fallback, and nothing else

No request is made: translator._call is stood in for, and the answer is made up here."""
from types import SimpleNamespace as NS
from _app import APP

import json
import types

from PIL import Image, ImageChops

import gdi_text
import render
import translator
from ocr_win import OcrLine

WHITE, INK = (255, 255, 255), (31, 31, 31)


def F(px):
    return gdi_text.font(px, False, "latin")


def width_of(text, font):
    one = gdi_text.draw(Image.new("RGB", (900, 60), WHITE), [(0, 40, text, font, INK)])
    return ImageChops.difference(one, Image.new("RGB", one.size, WHITE)).getbbox()[2]


def page(size, items):
    """items: (x, baseline, text, px). Lines hug the ink, as the OCR gives them."""
    bare = Image.new("RGB", size, WHITE)
    placed = []
    for x, base, text, px in items:
        font = F(px)
        placed.append((x, base, text, font))
    img = gdi_text.draw(bare, [(x, base, text, font, INK) for x, base, text, font in placed])
    lines = [OcrLine(n, text, ImageChops.difference(gdi_text.draw(bare, [(x, base, text, font, INK)]), bare).getbbox())
             for n, (x, base, text, font) in enumerate(placed)]
    return img, lines


def answered(img, lines, blocks, **how):
    """The blocks as translate() reads them from a made-up answer. how: provider and the rest of the settings."""
    cfg = types.SimpleNamespace(model="claude-fable-5-2", effort="low", target_language="简体中文", provider="claude", api_key="x", proxy="")
    for k, v in how.items():
        setattr(cfg, k, v)
    data = {"blocks": blocks, "extra": []}

    def fake_call(c, params, on_text, plain=False, alive=None):
        text = json.dumps(data, ensure_ascii=False)
        on_text(text)
        return translator._Resp(text, "end_turn", {"prompt_tokens": 10, "completion_tokens": 10})

    real = translator._call
    translator._call = fake_call
    try:
        return translator.translate(cfg, img, lines).blocks
    finally:
        translator._call = real


def ink(img, lines, blocks):
    parts = []
    render.render_translation(img, lines, blocks, {}, lang="zh", parts=parts)
    out = {}
    for part in parts:
        rows = []
        for x, _, text, font in part["lines"]:
            before, after = render._ends_blank(font, text)
            rows.append((x + before, x + render._length(font, text) - after))
        out[part["key"][0]] = rows
    return out


def middle(box):
    return (box[0] + box[2]) / 2


# 1 ---- the model says center. The line is not in the middle of the picture, and no other line shares its middle:
# the old guess left it at the left.
font = F(16)
text = "Thank you"
w = width_of(text, font)
img, lines = page((640, 160), [(80, 70, text, 16)])
told = ink(img, lines, answered(img, lines, [{"line_ids": [0], "translation": "谢谢", "align": "center", "signs": []}]))
a, b = told[0][0]
assert abs((a + b) / 2 - middle(lines[0].box)) <= 3, "said to be centred: the translation stands about %.0f, the source about %.0f" % (
    (a + b) / 2, middle(lines[0].box))
print("1 OK the model says center: the translation is set about the middle of the source")

# 2 ---- the model says right. A label stands to the left on the same row, and nothing above or below ends where
# this line ends: the old guess left the number where it began.
img, lines = page((640, 160), [(40, 70, "Amount", 16), (400, 70, "1284", 16)])
told = ink(img, lines, answered(img, lines, [{"line_ids": [0], "translation": "金额", "align": "left", "signs": []},
                                            {"line_ids": [1], "translation": "一千二百八十四", "align": "right", "signs": []}]))
a, b = told[1][0]
assert abs(b - lines[1].box[2]) <= 3, "said to be at the right: the translation ends at %.0f, the source at %d" % (b, lines[1].box[2])
print("2 OK the model says right: the translation ends where the source ended")

# 3 ---- the model says left. Three lines share a middle, which the old guess took for centred.
texts = ["Welcome back", "Sign in to continue", "Sign in"]
items = []
for i, words in enumerate(texts):
    ww = width_of(words, font)
    items.append((320 - ww // 2, 50 + i * 36, words, 16))
img, lines = page((640, 200), items)
told = ink(img, lines, answered(img, lines, [{"line_ids": [i], "translation": t, "align": "left", "signs": []}
                                            for i, t in enumerate(["欢迎回来", "登录后继续", "登录"])]))
for i in range(3):
    assert abs(told[i][0][0] - lines[i].box[0]) <= 4, "said to be at the left: line %d begins at %.0f, the source at %d" % (
        i, told[i][0][0], lines[i].box[0])
print("3 OK the model says left: the translation begins where the source began")

# 4 ---- no align: margins only (another service is not asked for the word)
other = dict(provider="openai", base_url="http://127.0.0.1:9", company="", vision="auto")
# centred on the picture: about as much room on the left as on the right
ww = width_of("Open hours", font)
img, lines = page((640, 140), [((640 - ww) // 2, 60, "Open hours", 16)])
plain = ink(img, lines, answered(img, lines, [{"line_ids": [0], "translation": "开放时间"}], **other))
a, b = plain[0][0]
assert abs((a + b) / 2 - middle(lines[0].box)) <= 4, "no align, equal margins: the translation stands about %.0f, the source about %.0f" % (
    (a + b) / 2, middle(lines[0].box))
# at the right of the picture: little room after it, much before it
ww = width_of("Printed today", font)
img, lines = page((640, 140), [(640 - 24 - ww, 60, "Printed today", 16)])
plain = ink(img, lines, answered(img, lines, [{"line_ids": [0], "translation": "今日打印"}], **other))
a, b = plain[0][0]
assert abs(b - lines[0].box[2]) <= 4, "no align, small right margin: the translation ends at %.0f, the source at %d" % (b, lines[0].box[2])
# at the left: the translation begins where the source began
img, lines = page((640, 140), [(36, 60, "Order summary for Saturday", 16)])
plain = ink(img, lines, answered(img, lines, [{"line_ids": [0], "translation": "周六订单摘要"}], **other))
assert abs(plain[0][0][0] - lines[0].box[0]) <= 4, "no align, text at the left: the translation begins at %.0f, the source at %d" % (
    plain[0][0][0], lines[0].box[0])
print("4 OK without align: equal margins are centred, a small right margin is at the right, otherwise at the left")
print("ALL OK")
