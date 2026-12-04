"""Which of a line's words is a small sign the OCR read as characters is said by the model, which sees the picture.

A sign close to text (a heart before a count, a ring after a word) is read by the OCR into the text's line as some
character or other. By its ink the layout tells most of them (render._end_sign): a sign is drawn to its own measure
and goes beyond where the letters it is read as have their ink. Not all: a speech bubble read as "p", a lens as
"Q", a dot as "e" stand where those letters would; and a word whose letter has a mark the OCR read it without ("Ak"
for Åk, "i;" for İş) goes beyond them as a sign does. A picture of its ink alone cannot tell those apart, and either
way something was wrong: the sign covered and written over, or a word of the text left standing beside its
translation. Tried with the model on 27 pictures (2026-12-04): of 358 lines of real words none was left standing
(7 as it was), the model named no word of the text a sign; of 306 rows of signs 60 were wrong (76 as it was).

Now the model says it with every block (translator.SIGN_RULE: the characters the OCR made of a sign in it), and the
layout goes by its word: what it names is a sign (left as the picture has it, the text set without it), what it
does not name is text. Without a word (another service, an answer in the old shape): by the ink, as before.

1. the request asks for the word and the answer's words are in the result; another service is not asked
2. a sign the ink does not tell from a letter, named by the model, stays; the translation begins where the text
   began, as big as where there is no sign
3. a word with a mark the ink takes for a sign, not named, is covered and translated with its line
4. a name that is no word of the block changes nothing

No request is made: the model's answers are made up here; the lines are read by the computer's own OCR."""
import json
import re
import types
from types import SimpleNamespace as NS
from _app import APP  # noqa: F401
from PIL import Image, ImageChops, ImageDraw
import gdi_text
import ocr_win
import render
import translator
from ocr_win import OcrLine

WHITE, GREY = (255, 255, 255), (83, 100, 113)

# 1 ---- the request and the answer
picture = Image.new("RGB", (640, 200), WHITE)
listed = [OcrLine(0, "O Reply", (20, 30, 120, 50)), OcrLine(1, "Views", (20, 80, 70, 98))]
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


answer = {"blocks": [{"line_ids": [0], "translation": "回复", "align": "left", "signs": ["O"]},
                     {"line_ids": [1], "translation": "浏览", "align": "left", "signs": []}], "extra": []}
result = ask(answer)
schema = asked[0]["output_config"]["format"]["schema"]["properties"]["blocks"]["items"]
assert "signs" in asked[0]["system"] and "signs" in schema["properties"] and "signs" in schema["required"], "the request does not ask which words are signs"
assert [getattr(b, "signs", "?") for b in result.blocks] == [["O"], []], "the words are not in the result: %r" % ([getattr(b, "signs", "?") for b in result.blocks],)
result = ask({"blocks": [{"line_ids": [0], "translation": "回复"}, {"line_ids": [1], "translation": "浏览"}]})
assert [getattr(b, "signs", "?") for b in result.blocks] == [None, None], "an answer without the word is not read as before"
result = ask(answer, provider="openai", base_url="http://127.0.0.1:9", company="", vision="auto")
assert "signs" not in asked[0]["system"], "another service is asked for it too (not measured there)"
print("1 OK the request asks which words are signs and the answer's words are in the result; another service is not asked")

# 2 ---- a sign the ink does not tell from a letter, named by the model
TEXTS = {"Reply": "回复", "now": "刚刚", "4.3K": "4.3千"}
Z = 4


def sign(pen, kind, box):
    x0, y0, x1, y1 = box
    w, h, s = x1 - x0, y1 - y0, max(Z, round((x1 - x0) / 10))
    if kind == "bubble":
        pen.rectangle((x0 + w * .12, y0 + h * .15, x1 - w * .12, y1 - h * .3), outline=GREY, width=s)
        pen.line([(x0 + w * .25, y1 - h * .3), (x0 + w * .2, y1 - h * .08), (x0 + w * .42, y1 - h * .3)], fill=GREY, width=s)
    elif kind == "lens":
        pen.ellipse((x0 + w * .1, y0 + h * .1, x0 + w * .65, y0 + h * .65), outline=GREY, width=s)
        pen.line([(x0 + w * .6, y0 + h * .6), (x1 - w * .1, y1 - h * .1)], fill=GREY, width=round(s * 1.3))
    elif kind == "dot":
        pen.ellipse((x0 + w * .3, y0 + h * .3, x1 - w * .3, y1 - h * .3), fill=GREY)


def page(with_signs):
    rows = [(k, t, side, size) for k in ("bubble", "lens", "dot") for t in TEXTS for side in ("before", "after") for size in (13, 16)]
    half = (len(rows) + 1) // 2
    width, height = 1000, 40 * half + 60
    big = Image.new("RGB", (width * Z, height * Z), WHITE)
    pen = ImageDraw.Draw(big)
    placed, writing = [], []
    for i, (kind, text, side, size) in enumerate(rows):
        col, r = divmod(i, half)
        x, base = 40 + 480 * col, 40 + 40 * r + 20 * col
        font = gdi_text.font(size, False, "latin")
        px = round(size * 1.35)
        middle = base - 0.36 * size
        if side == "before":
            sbox, tx = (x, round(middle - px / 2), x + px, round(middle + px / 2)), x + px + 5
        else:
            tx, end = x, x + round(font.getlength(text))
            sbox = (end + 5, round(middle - px / 2), end + 5 + px, round(middle + px / 2))
        if with_signs:
            sign(pen, kind, tuple(v * Z for v in sbox))
        writing.append((tx, base, text, font, GREY))
        placed.append(((kind, text, side, size), sbox, tx, base))
    return gdi_text.draw(big.resize((width, height), Image.LANCZOS), writing), placed


def on_row(lines, base):
    return [l for l in lines if l.box[1] < base + 2 and l.box[3] > base - 12]


def answered(img, placed, lines, name_signs):
    """The model's answer as it gives it: every line with the translation of its text; with name_signs, the words of
    a line that stand on a sign named in its block's signs."""
    blocks = []
    for l in lines:
        found = [t for t in TEXTS if re.search(r"(?<![\w.])%s(?![\w])" % re.escape(t), l.text)]
        named = []
        if name_signs:
            for row, sbox, tx, base in placed:
                named += [w for w, b in (l.words or ()) if b[0] < sbox[2] - 2 and b[2] > sbox[0] + 2 and b[1] < base and b[3] > base - 12
                          and not any(t in w for t in TEXTS)]
        blocks.append(NS(line_ids=[l.id], translation=TEXTS[found[0]] if found else l.text, signs=named))
    return blocks


def written(parts, x, base):
    for p in parts:
        for lx, lb, text, font in p["lines"]:
            if abs(lb - base) <= 6 and p["cover"][0] - 30 <= x <= p["cover"][2]:
                return lx, font.size
    return None


def found_on_row(pic, template, box):
    w, h = template.size
    for dy in range(-3, 4):
        for x in range(0, pic.width - w):
            off = ImageChops.difference(pic.crop((x, box[1] + dy, x + w, box[1] + dy + h)), template)
            if off.point(lambda v: 255 if v > 16 else 0).getbbox() is None:
                return True
    return False


img, placed = page(True)
bare, _ = page(False)
lines, bare_lines = ocr_win.recognize(img), ocr_win.recognize(bare)
parts, bare_parts = [], []
out = render.render_translation(img, lines, answered(img, placed, lines, True), {}, lang="zh", parts=parts)
render.render_translation(bare, bare_lines, answered(bare, placed, bare_lines, False), {}, lang="zh", parts=bare_parts)
wrong, asked = [], 0
for row, sbox, tx, base in placed:
    into = [l for l in on_row(lines, base) if l.box[0] < sbox[2] - 2 and l.box[2] > sbox[0] + 2 and l.box[0] < tx + 8 < l.box[2]]
    if not into:
        continue   # (the OCR did not read the sign into the text's line: nothing for the model to name)
    asked += 1
    a, b = written(parts, tx, base), written(bare_parts, tx, base)
    ink = ImageChops.difference(img.crop(sbox), Image.new("RGB", (sbox[2] - sbox[0], sbox[3] - sbox[1]), WHITE)).getbbox()
    box = (sbox[0] + ink[0], sbox[1] + ink[1], sbox[0] + ink[2], sbox[1] + ink[3])
    if not found_on_row(out, img.crop(box), box):
        wrong.append("%s (read %r): the sign is gone" % (row, into[0].text))
    elif a and row[2] == "before" and abs(a[0] - tx) > 3:
        wrong.append("%s (read %r): begins at %.0f, the text began at %d" % (row, into[0].text, a[0], tx))
    elif a and b and a[1] != b[1]:
        wrong.append("%s (read %r): written at %d, without the sign at %d" % (row, into[0].text, a[1], b[1]))
assert asked >= 12, "(the OCR reads too few of the signs into their text's line here to tell anything: %d)" % asked
assert not wrong, "%d of %d rows:\n  %s" % (len(wrong), asked, "\n  ".join(wrong))
print("2 OK a sign the model names stays, and its text is set as where there is no sign (%d rows)" % asked)


# 3 ---- a word with a mark, not named, is text
class Face:
    def __init__(self, size, face):
        self.size = size
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)


MARKED = {"Åk hem nu": "回家吧", "İş bitti artık": "工作做完了", "Är du hemma nu": "你现在在家吗", "Şu anda meşgulüm": "我现在很忙"}
asked, unread = 0, 0
for name, size in (("Arial", 14), ("Arial", 18), ("Verdana", 14), ("Verdana", 18), ("Verdana", 22), ("Segoe UI", 22)):
    f = Face(size, name)
    white = Image.new("RGB", (900, 50 * len(MARKED) + 60), WHITE)
    items = [(40, 50 + 50 * n, t, f, GREY) for n, t in enumerate(MARKED)]
    img = gdi_text.draw(white, items)
    lines = ocr_win.recognize(img)
    blocks = []
    for n, text in enumerate(MARKED):
        ids = [l.id for l in on_row(lines, 50 + 50 * n)]
        if ids:
            blocks.append(NS(line_ids=ids, translation=MARKED[text], signs=[]))
    parts = []
    render.render_translation(img, lines, blocks, {}, lang="zh", parts=parts)
    for n, (text, item) in enumerate(zip(MARKED, items)):
        ink = ImageChops.difference(gdi_text.draw(white, [item]), white).getbbox()
        mine = on_row(lines, 50 + 50 * n)
        if not mine or min(l.box[0] for l in mine) > ink[0] + 0.5 * size or max(l.box[2] for l in mine) < ink[2] - 0.5 * size:
            unread += 1
            continue
        asked += 1
        covers = [p["cover"] for p in parts if p["cover"][1] < 50 + 50 * n < p["cover"][3] + 4]
        assert covers and min(c[0] for c in covers) <= ink[0] + 1 and max(c[2] for c in covers) >= ink[2] - 1, \
            "%r (%s %d, read %r): not all of it is covered: %r, the ink runs %d..%d" % (text, name, size, [l.text for l in mine], covers, ink[0], ink[2])
assert asked >= 16, "(the OCR read too few of the lines from end to end: %d)" % asked
print("3 OK a word with a mark the model does not name is translated with its line (%d lines; not read whole by the OCR: %d)" % (asked, unread))

# 4 ---- a name that is no word of the block changes nothing
img, placed = page(True)
lines = ocr_win.recognize(img)
plain = [NS(line_ids=b.line_ids, translation=b.translation, signs=None) for b in answered(img, placed, lines, False)]
odd = [NS(line_ids=b.line_ids, translation=b.translation, signs=["§§"]) for b in plain]
one = render.render_translation(img, lines, plain, {}, lang="zh")
other = render.render_translation(img, lines, odd, {}, lang="zh")
# (with no word of the block named, its words are text; without a word at all, the ink decides: the two may differ
# only where the ink takes a word for a sign. Here: nothing named is no sign, so a page drawn with the names is the
# page drawn as if every block were text, never one with a sign of its own invented)
assert all(not getattr(b, "signs", None) or b.signs == ["§§"] for b in odd)
blank = render.render_translation(img, lines, [NS(line_ids=b.line_ids, translation=b.translation, signs=[]) for b in plain], {}, lang="zh")
assert ImageChops.difference(other, blank).getbbox() is None, "a name that is no word of its block changed the picture"
print("4 OK a name that is no word of the block changes nothing")
print("OK")
