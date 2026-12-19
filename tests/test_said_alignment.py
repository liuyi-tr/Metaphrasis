"""How a block is set (at the left, centred, at the right) is said by the model, which sees the picture.

The model says it with every block (translator.ALIGN_RULE: left, center, right), and the layout goes by that
word. The program measures the place: the middle of the block's own text, the end of it. Without the word
(another service, an answer in the old shape), the fallback is the margins of the source against the picture.

1. the request asks for the word and the answer's words are in the result; another service is not asked
2. a centred line with nothing to go by; a line at the right with nothing to go by; without the word, the margins
3. a paragraph that is centred, one that is set at the right
4. "left" is at the left; centred against right goes by the word
5. the lines the model names itself carry the word too

No request is made: the model's answers are made up here."""
from types import SimpleNamespace as NS
from _app import APP

import json
import types

from PIL import Image, ImageChops, ImageDraw

import gdi_text
import ocr_win
import render
import translator
from ocr_win import OcrLine

WHITE, INK, CARD, RIM = (255, 255, 255), (31, 31, 31), (244, 246, 249), (205, 210, 218)


def F(px, bold=False):
    return gdi_text.font(px, bold, "latin")


def width_of(text, font):
    one = gdi_text.draw(Image.new("RGB", (1400, 80), WHITE), [(0, 50, text, font, INK)])
    return ImageChops.difference(one, Image.new("RGB", one.size, WHITE)).getbbox()[2]


def page(size, texts, cards=()):
    """(the picture, its lines, the picture without text). texts: (where: a number for its left end, ("c", x) centred
    about x, ("r", x) ended at x; baseline; text; px)."""
    bare = Image.new("RGB", size, WHITE)
    pen = ImageDraw.Draw(bare)
    for box in cards:
        pen.rectangle(box, fill=CARD, outline=RIM)
    placed = []
    for how, base, text, px in texts:
        font = F(px)
        w = width_of(text, font)
        x = how if isinstance(how, int) else how[1] - w // 2 if how[0] == "c" else how[1] - w
        placed.append((x, base, text, font))
    img = gdi_text.draw(bare, [(x, base, text, font, INK) for x, base, text, font in placed])
    lines = [OcrLine(n, text, ImageChops.difference(gdi_text.draw(bare, [(x, base, text, font, INK)]), bare).getbbox())
             for n, (x, base, text, font) in enumerate(placed)]
    return img, lines, bare


def drawn(img, lines, blocks):
    """{the first line id of a block: [(where the ink of each line of its translation begins, where it ends)]}"""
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


# 1 ---- the request and the answer
picture = Image.new("RGB", (640, 300), WHITE)
listed = [OcrLine(0, "Your changes have been saved.", (20, 30, 260, 50)), OcrLine(1, "Close", (20, 80, 70, 98)), OcrLine(2, "Total", (500, 80, 560, 98))]
asked = []


def ask(data, **how):
    cfg = types.SimpleNamespace(model="claude-fable-5-2", effort="low", target_language="简体中文", provider="claude", api_key="x", proxy="")
    for k, v in how.items():
        setattr(cfg, k, v)
    del asked[:]

    def fake_call(c, params, on_text, plain=False, alive=None):
        asked.append(params)
        text = json.dumps(data, ensure_ascii=False)
        on_text(text)
        return translator._Resp(text, "end_turn", {"prompt_tokens": 10, "completion_tokens": 10})

    real = translator._call
    translator._call = fake_call
    try:
        return translator.translate(cfg, picture, listed)
    finally:
        translator._call = real


answer = {"blocks": [{"line_ids": [0], "translation": "你的更改已保存。", "align": "center"}, {"line_ids": [1], "translation": "关闭", "align": "left"},
                     {"line_ids": [2], "translation": "合计", "align": "sideways"}],
          "extra": [{"lines": [{"left": 300, "top": 200, "right": 420, "bottom": 216, "text": "Sign out"}], "translation": "退出", "align": "right"}]}
result = ask(answer)
schema = asked[0]["output_config"]["format"]["schema"]["properties"]
assert "align" in asked[0]["system"] and "align" in schema["blocks"]["items"]["properties"] and "align" in schema["extra"]["items"]["properties"], \
    "the request does not ask how each block is set"
assert [getattr(b, "align", "?") for b in result.blocks] == ["center", "left", None], "the words are not in the result: %r" % ([getattr(b, "align", "?") for b in result.blocks],)
assert getattr(result.extra[0], "align", "?") == "right", result.extra
result = ask({"blocks": [{"line_ids": [0], "translation": "你的更改已保存。"}, {"line_ids": [1, 2], "translation": "关闭"}]})
assert [getattr(b, "align", "?") for b in result.blocks] == [None, None], "an answer without the word is not read as before"
result = ask(answer, provider="openai", base_url="http://127.0.0.1:9", company="", vision="auto")
assert "align" not in asked[0]["system"] and asked[0]["system"] == translator.system_prompt("简体中文"), "another service is asked for it too (not measured there)"
print("1 OK the request asks how each block is set and the answer's words are in the result; a word that is none is no word; another service is not asked")

# 2 ---- a line with nothing to go by
SIZE = (760, 330)
texts = [(40, 60, "Order summary for the Saturday reading", 20), (40, 100, "Two tickets, row twelve, seats four and five", 15),
         (("c", 420), 170, "Thank you for booking with us", 15), (40, 230, "Questions? Write to the desk at any time.", 15),
         (("r", 700), 280, "Printed on the ninth", 15)]
img, lines, bare = page(SIZE, texts)
said = {0: "周六朗读会订单摘要", 1: "两张票，第十二排四号和五号座", 2: "感谢预订", 3: "有问题？随时写信给服务台。", 4: "九日打印"}
plain = drawn(img, lines, [NS(line_ids=[i], translation=t) for i, t in said.items()])
assert abs(plain[2][0][0] - lines[2].box[0]) <= 4 and abs(plain[4][0][0] - lines[4].box[0]) <= 4, \
    "(without the word the two lines are not begun where they began: the margin fallback took them) %r %r" % (plain[2], plain[4])
words = {0: "left", 1: "left", 2: "center", 3: "left", 4: "right"}
told = drawn(img, lines, [NS(line_ids=[i], translation=t, align=words[i]) for i, t in said.items()])
a, b = told[2][0]
assert abs((a + b) / 2 - middle(lines[2].box)) <= 3, "said to be centred: the ink of the translation runs from %.0f to %.0f, about %.0f; the source stood about %.0f" % (
    a, b, (a + b) / 2, middle(lines[2].box))
a, b = told[4][0]
assert abs(b - lines[4].box[2]) <= 3, "said to be at the right: the ink of the translation ends at %.0f, the source's at %d" % (b, lines[4].box[2])
for i in (0, 1, 3):
    assert abs(told[i][0][0] - lines[i].box[0]) <= 4 and told[i] == plain[i], "a line said to be at the left is not where it was: %r, before %r" % (told[i], plain[i])
print("2 OK a centred line and a line at the right with nothing else to go by are set as the model says; without the word the margins leave them at the left")

# 3 ---- paragraphs
texts = [(40, 50, "Opening hours", 20),
         (("c", 380), 110, "The fair is open from nine in the morning", 15), (("c", 380), 132, "until seven in the evening on all three", 15), (("c", 380), 154, "days of it.", 15),
         (("r", 700), 220, "More than eighty publishers from twelve", 15), (("r", 700), 242, "countries bring their newest", 15), (("r", 700), 264, "titles this year.", 15)]
img, lines, bare = page(SIZE, texts)
long1, long2 = "书展三天均为上午九点至晚上七点开放，欢迎大家届时前来参观选购。", "今年有来自十二个国家的八十多家出版社带来了最新出版的图书，敬请期待。"
told = drawn(img, lines, [NS(line_ids=[0], translation="开放时间", align="left"), NS(line_ids=[1, 2, 3], translation=long1, align="center"),
                           NS(line_ids=[4, 5, 6], translation=long2, align="right")])
mid = middle((min(l.box[0] for l in lines[1:4]), 0, max(l.box[2] for l in lines[1:4]), 0))
assert len(told[1]) >= 2 and all(abs((a + b) / 2 - mid) <= 4 for a, b in told[1]), "a paragraph said to be centred: its lines stand about %r, the source about %.0f" % (
    [round((a + b) / 2) for a, b in told[1]], mid)
end = max(l.box[2] for l in lines[4:7])
assert len(told[4]) >= 2 and all(abs(b - end) <= 3 for _, b in told[4]), "a paragraph said to be at the right: its lines end at %r, the source's at %d" % ([round(b) for _, b in told[4]], end)
print("3 OK a paragraph said to be centred has every line about its middle; one said to be at the right has every line end where it ended")

# 4 ---- "left" is at the left; the model's word is taken even where a card's end might have been guessed
texts = [(("c", 380), 60, "Welcome back to the fair", 22), (("c", 380), 110, "Sign in to see your tickets and your seats", 15), (("c", 380), 150, "Sign in now", 15)]
img, lines, bare = page(SIZE, texts)
said = {0: "欢迎回到书展", 1: "登录后查看门票和座位", 2: "立即登录"}
told = drawn(img, lines, [NS(line_ids=[i], translation=t, align="left") for i, t in said.items()])
for i in said:
    assert abs(told[i][0][0] - lines[i].box[0]) <= 4, "said to be at the left: line %d begins at %.0f, the source at %d" % (i, told[i][0][0], lines[i].box[0])
card = [(40, 30, 520, 300)]
texts = [(58, 70, "Order summary", 20), (58, 110, "Two tickets for the Saturday reading", 15), (("r", 502), 170, "Sign in to continue", 15)]
img, lines, bare = page((700, 330), texts, card)
told = drawn(img, lines, [NS(line_ids=[2], translation="登录后继续", align="center")])
a, b = told[2][0]
assert abs((a + b) / 2 - middle(lines[2].box)) <= 3, "said to be centred: the translation stands about %.0f, the source about %.0f" % ((a + b) / 2, middle(lines[2].box))
print("4 OK the word 'left' sets the lines at the left; the word 'center' sets a line about its middle")

# 5 ---- the lines the model names itself carry the word
bare = Image.new("RGB", (700, 200), WHITE)
F15 = F(15)
item = (("r", 660), 120, "Signed in on three devices", 15)
x = 660 - width_of(item[2], F15)
img = gdi_text.draw(bare, [(40, 60, "Your account", F(20), INK), (x, 120, item[2], F15, INK)])
box = ImageChops.difference(gdi_text.draw(bare, [(x, 120, item[2], F15, INK)]), bare).getbbox()
taken = ocr_win.missed_lines(img, [OcrLine(0, "Your account", (40, 40, 170, 66))], [translator.Missed([((box[0] + 3, box[1] - 2, box[2] - 4, box[3] + 2), item[2])], "已在三台设备上登录", "right")])
assert len(taken) == 1 and len(taken[0]) == 3 and taken[0][2] == "right", "the word of a block the model named itself is lost: %r" % (taken,)
print("5 OK a block the model names itself keeps its word")
print("ALL OK")
