"""A line that is set at the right stays at the right.

On a page whose text begins at a left margin, one line stands at the right: it ends at the right margin (a note,
a price, a date). Its translation came back begun where the source began; shorter than the source, it ended a long
way before the margin (seen 2026-12-02, with the centred lines that came back at the left).

There was no "at the right" in the layout at all: a line began at the left of its room or was set about a middle.
Now a single line is at the right when the other lines of the picture say so: two of them end where it ends and
begin elsewhere; or the text of the picture begins at a margin, and this line ends as far from the right edge of the
picture as that margin is from the left edge, far to the right of the margin itself. Its translation ends where the
source ended.

1. lines that end at one place: each translation ends there
2. a line at the right margin of a page: its translation ends at the margin
3. what is not at the right begins where it began: a line by itself somewhere, a block of text that is flush on
   both sides, a line with only one other that ends where it ends
4. a translation longer than the source runs back to the left, and still ends at the right
6. a line, or a paragraph, at the right end of the ground it stands on: a card, a cell, a box. No other line need
   end where it ends: its ground ends close after it and far before it, and that says enough (the other
   conversation measured it on 32 pages made for the purpose, 2026-12-03: of 104 lines set at the right the
   program took 58 for it, nearly all the rest stood in a card by themselves or were paragraphs). The two ends of
   the ground are found first, then the line is judged by where it stands between them. Not so: a line at the
   left of its card, a line in the middle of it, a line that fills it, a line with something else on its row, a
   paragraph whose first line is set in
5. a translation that ends with a full-width mark ("。"): its ink ends where the source ended, not half a
   character before it (the mark's place is half empty)

No request and no OCR: the lines are given as the OCR gives them, with boxes that hug the text drawn here."""
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops
import gdi_text
import render
from ocr_win import OcrLine

WHITE, INK = (255, 255, 255), (31, 31, 31)


class F:
    def __init__(self, size, weight=400, face="Segoe UI"):
        self.size = size
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)


def width_of(text, font):
    one = gdi_text.draw(Image.new("RGB", (1400, 80), WHITE), [(0, 50, text, font, INK)])
    return ImageChops.difference(one, Image.new("RGB", one.size, WHITE)).getbbox()[2]


def page(size, texts):
    """(the picture, its lines). texts: (a number for where it begins, or ("r", x) for ended at x; its baseline; the
    text; its size in px)."""
    img, placed = Image.new("RGB", size, WHITE), []
    for how, base, text, px in texts:
        font = F(px)
        placed.append((how if isinstance(how, int) else how[1] - width_of(text, font), base, text, font, px))
    img = gdi_text.draw(img, [(x, base, text, font, INK) for x, base, text, font, _ in placed])
    lines = []
    for n, (x, base, text, font, px) in enumerate(placed):
        area = (max(0, x - 3), base - px - 1, size[0], base + px // 2)
        ink = ImageChops.difference(img.crop(area), Image.new("RGB", (area[2] - area[0], area[3] - area[1]), WHITE)).getbbox()
        lines.append(OcrLine(n, text, (area[0] + ink[0], area[1] + ink[1], area[0] + ink[2], area[1] + ink[3])))
    return img, lines


def written(img, lines, said):
    """{line id: [(where a line of its translation begins, where it ends)]} for each line translated by itself."""
    parts = []
    render.render_translation(img, lines, [NS(line_ids=[i], translation=t) for i, t in said.items()], {}, lang="zh", parts=parts)
    found = {}
    for part in parts:
        rows = {}
        for x, base, text, font in part["lines"]:
            a, b = rows.get(base, (x, x))
            rows[base] = (min(a, x), max(b, x + render._length(font, text)))
        found[part["key"][0]] = [rows[base] for base in sorted(rows)]
    return found


# 1 ---- lines that end at one place
END = 820
img, lines = page((900, 300), [(60, 60, "Opening hours of the fair", 18), (("r", END), 120, "Free entry for children under twelve", 16),
                               (("r", END), 160, "Doors open at nine", 16), (("r", END), 200, "Members only", 16)])
got = written(img, lines, {1: "十二岁以下儿童免费入场", 2: "九点开门", 3: "仅限会员"})
for i in (1, 2, 3):
    assert len(got[i]) == 1 and abs(got[i][0][1] - lines[i].box[2]) <= 3, "the translation of %r ends at %.1f, the source at %d (it begins at %.1f, the source at %d)" % (
        lines[i].text, got[i][0][1], lines[i].box[2], got[i][0][0], lines[i].box[0])
print("1 OK lines that end at one place: each translation ends there")

# 2 ---- a line at the right margin of a page whose text begins at the left margin
img, lines = page((900, 300), [(60, 60, "Opening hours", 20), (60, 100, "The fair is open from nine in the morning until seven.", 16),
                               (60, 124, "The last visitors are let in half an hour before closing.", 16),
                               (("r", 840), 200, "Free entry for children under twelve", 16)])
got = written(img, lines, {0: "开放时间", 3: "十二岁以下儿童免费入场"})
assert abs(got[3][0][1] - lines[3].box[2]) <= 3, "the line at the right margin: its translation ends at %.1f, the source at %d" % (got[3][0][1], lines[3].box[2])
assert abs(got[0][0][0] - lines[0].box[0]) <= 3, "the heading at the left margin begins at %.1f, the source at %d" % (got[0][0][0], lines[0].box[0])
print("2 OK a line at the right margin of the page ends at the margin")

# 3 ---- not at the right: begun where it began
img, lines = page((900, 300), [(60, 60, "Opening hours", 20), (60, 100, "The fair is open from nine in the morning until seven.", 16),
                               (60, 124, "The last visitors are let in half an hour before closing.", 16),
                               (("r", 700), 200, "Free entry for children under twelve", 16)])          # (it ends nowhere in particular)
got = written(img, lines, {3: "十二岁以下儿童免费入场"})
assert abs(got[3][0][0] - lines[3].box[0]) <= 3, "a line by itself is set at the right: it begins at %.1f, the source at %d" % (got[3][0][0], lines[3].box[0])
img, lines = page((900, 300), [(60, 60, "Opening hours", 20), (("r", 820), 120, "Free entry for children under twelve", 16),
                               (("r", 820), 200, "Doors open at nine", 16)])                              # (one other line ends there: chance)
got = written(img, lines, {1: "十二岁以下儿童免费入场"})
assert abs(got[1][0][0] - lines[1].box[0]) <= 3, "one other line that ends there makes a line set at the right: it begins at %.1f, the source at %d" % (got[1][0][0], lines[1].box[0])
block = "The fair is open from nine in the morning until"
img, lines = page((900, 300), [(60, 60, block, 16), (60, 84, block, 16), (60, 108, block, 16), (60, 132, block, 16)])   # flush on both sides
got = written(img, lines, {0: "书展上午九点开放", 2: "书展上午九点开放"})
for i in (0, 2):
    assert abs(got[i][0][0] - lines[i].box[0]) <= 3, "a line of a block that is flush on both sides is set at the right: it begins at %.1f" % got[i][0][0]
long_line = "You can meet the authors, listen to them read, and have your copy signed at the stand."
img, lines = page((900, 300), [(60, 60, "Opening hours", 20), (60, 100, "The fair is open from nine in the morning until seven.", 16),
                               (60, 124, "The last visitors are let in half an hour before closing.", 16), (("r", 840), 200, long_line, 16)])
assert lines[3].box[0] - 60 > 60 and lines[3].box[2] - lines[3].box[0] > 420, "(the long line is not long enough, or not indented: nothing is checked) %r" % (lines[3].box,)
got = written(img, lines, {3: "短"})
assert abs(got[3][0][0] - lines[3].box[0]) <= 3, "an indented sentence that fills its row is set at the right: it begins at %.1f, the source at %d" % (got[3][0][0], lines[3].box[0])
print("3 OK a line by itself, a line with one other that ends there, a block flush on both sides and a long indented line begin where they began")

# 4 ---- a longer translation runs back to the left and still ends at the right
img, lines = page((900, 300), [(60, 60, "Opening hours of the fair", 18), (("r", END), 120, "Free entry", 16),
                               (("r", END), 160, "Doors open at nine", 16), (("r", END), 200, "Members only", 16)])
got = written(img, lines, {1: "十二岁以下的儿童和六十五岁以上的老人一律免费入场"})
assert all(abs(end - lines[1].box[2]) <= 3 for _, end in got[1]) and got[1][0][0] < lines[1].box[0] - 40 and all(begin >= 0 for begin, _ in got[1]), \
    "a longer translation of a line at the right: %r, the source from %d to %d" % (got[1], lines[1].box[0], lines[1].box[2])
print("4 OK a longer translation runs back to the left and ends at the right")

# 5 ---- a full-width mark at the end: the ink ends where the source ended (measured in the picture)
img, lines = page((900, 300), [(60, 60, "Opening hours of the fair", 18), (("r", END), 120, "Free entry for children under twelve", 16),
                               (("r", END), 160, "Doors open at nine", 16), (("r", END), 200, "Members only", 16)])
said = {1: "十二岁以下儿童免费入场。", 2: "九点开门！", 3: "仅限会员"}
out = render.render_translation(img, lines, [NS(line_ids=[i], translation=t) for i, t in said.items()], {}, lang="zh")
for i in (1, 2, 3):
    band = (0, lines[i].box[1] - 5, 900, lines[i].box[3] + 6)
    ink = ImageChops.difference(out.crop(band), Image.new("RGB", (900, band[3] - band[1]), WHITE)).getbbox()
    assert abs(ink[2] - lines[i].box[2]) <= 3, "the translation %r of a line at the right: its ink ends at %d, the source at %d" % (said[i], ink[2], lines[i].box[2])
print("5 OK a translation with a full-width mark at its end: its ink ends where the source ended")

# 6 ---- at the right end of its ground, with no other line to go by
from PIL import ImageDraw

CARD, RIM = (244, 246, 249), (205, 210, 218)


def card_page(size, cards, texts):
    """(the picture, its lines): cards (left, top, right, bottom) drawn first, each with a rim; texts as page() takes them."""
    bare = Image.new("RGB", size, WHITE)
    pen = ImageDraw.Draw(bare)
    for box in cards:
        pen.rectangle(box, fill=CARD, outline=RIM)
    placed = []
    for how, base, text, px in texts:
        font = F(px)
        placed.append((how if isinstance(how, int) else how[1] - width_of(text, font), base, text, font, px))
    img = gdi_text.draw(bare, [(x, base, text, font, INK) for x, base, text, font, _ in placed])
    lines = []
    for n, (x, base, text, font, px) in enumerate(placed):
        alone = gdi_text.draw(bare, [(x, base, text, font, INK)])
        lines.append(OcrLine(n, text, ImageChops.difference(alone, bare).getbbox()))
    return img, lines


def ink_ends(out, bare_like, line):
    """(where the ink in a line's rows begins, where it ends) in a finished picture, the ground left out."""
    band = (0, line.box[1] - 4, out.width, line.box[3] + 5)
    box = ImageChops.difference(out.crop(band), bare_like.crop(band)).convert("L").point(lambda v: 255 if v > 60 else 0).getbbox()
    return box[0], box[2]


SIZE, CARDS = (700, 330), [(40, 30, 520, 300)]
img, lines = card_page(SIZE, CARDS, [(58, 70, "Order summary", 20), (58, 110, "Two tickets for the Saturday reading", 15),
                                     (("r", 502), 170, "Sign in to continue", 15), (58, 230, "Questions? Write to the desk.", 15)])
bare = card_page(SIZE, CARDS, [])[0]
said = {0: "订单摘要", 1: "周六朗读会门票两张", 2: "登录后继续", 3: "有问题？请写信给服务台。"}
out = render.render_translation(img, lines, [NS(line_ids=[i], translation=t) for i, t in said.items()], {}, lang="zh")
begin, end = ink_ends(out, bare, lines[2])
assert abs(end - lines[2].box[2]) <= 3, "a line by itself at the right end of its card: the translation's ink runs from %d to %d, the source ended at %d (began at %d); the card ends at 520" % (
    begin, end, lines[2].box[2], lines[2].box[0])
for i in (0, 1, 3):
    begin, end = ink_ends(out, bare, lines[i])
    assert abs(begin - lines[i].box[0]) <= 4, "a line at the left of its card no longer begins where it began: %r from %d, the source from %d" % (said[i], begin, lines[i].box[0])
print("6a OK a line by itself at the right end of its card ends where it ended; the lines at the left of the card begin where they began")

# ... a paragraph set at the right: every line of its translation ends there
img, lines = card_page(SIZE, CARDS, [(58, 70, "Order summary", 20), (("r", 502), 130, "More than eighty publishers from twelve", 15),
                                     (("r", 502), 152, "countries are bringing their newest titles", 15), (("r", 502), 174, "this year.", 15)])
long = "今年有来自十二个国家的八十多家出版社带来了他们最新出版的图书，欢迎前来。"
parts = []
out = render.render_translation(img, lines, [NS(line_ids=[1, 2, 3], translation=long)], {}, lang="zh", parts=parts)
ends = [round(x + render._length(font, text) - render._ends_blank(font, text)[1]) for x, _, text, font in parts[0]["lines"]]
assert len(ends) >= 2 and all(abs(e - lines[1].box[2]) <= 3 for e in ends), "a paragraph set at the right of its card: the lines of its translation end at %r, the source's at %d" % (ends, lines[1].box[2])
# ... and one of two rows, the first as long as its card is wide, the second short and at the right
img, lines = card_page(SIZE, CARDS, [(58, 70, "Order summary", 20), (("r", 502), 130, "More than eighty publishers from twelve countries are bringing", 15),
                                     (("r", 502), 152, "their newest titles.", 15)])
assert lines[1].box[0] <= 100 and lines[2].box[0] >= 300, "(the first row is not as long as the card, or the second not short: nothing is checked) %r %r" % (lines[1].box, lines[2].box)
parts = []
render.render_translation(img, lines, [NS(line_ids=[1, 2], translation="今年有来自十二个国家的八十多家出版社。")], {}, lang="zh", parts=parts)
ends = [round(x + render._length(font, text) - render._ends_blank(font, text)[1]) for x, _, text, font in parts[0]["lines"]]
assert all(abs(e - lines[1].box[2]) <= 3 for e in ends), "a paragraph of two rows set at the right, its first row as long as the card: the translation ends at %r, the source at %d" % (ends, lines[1].box[2])
print("6b OK a paragraph set at the right of its card: every line of the translation ends where the source's lines ended")

# ... not so: in the middle of its card; filling it; something else on its row; a paragraph with its first line set in
img, lines = card_page(SIZE, CARDS, [(("c", 280) if False else 190, 90, "Welcome back to the fair", 18), (58, 160, "Opening hours", 15),
                                     (("r", 502), 160, "from nine until seven", 15), (76, 220, "The fair is open from nine in the morning until", 15),
                                     (58, 242, "seven in the evening on all three days of it.", 15)])
bare = card_page(SIZE, CARDS, [])[0]
parts = []
render.render_translation(img, lines, [NS(line_ids=[1], translation="开放时间"), NS(line_ids=[2], translation="九点到七点"),
                                       NS(line_ids=[3, 4], translation="书展三天均为上午九点至晚上七点开放，欢迎光临。")], {}, lang="zh", parts=parts)
by_key = {part["key"][0]: part for part in parts}
assert abs(by_key[1]["lines"][0][0] - lines[1].box[0]) <= 4, "a line at the left with another thing on its row begins at %.0f, the source at %d" % (by_key[1]["lines"][0][0], lines[1].box[0])
assert abs(by_key[2]["lines"][0][0] - lines[2].box[0]) <= 4, "the thing at the right of a row that has a line at its left: it was as before (begun where it began, %d); now it begins at %.0f" % (
    lines[2].box[0], by_key[2]["lines"][0][0])
assert all(abs(x - lines[4].box[0]) <= 4 for x, _, _, _ in by_key[3]["lines"]), "a paragraph whose first line is set in is taken for set at the right: its lines begin at %r, the source's second line at %d" % (
    [round(x) for x, _, _, _ in by_key[3]["lines"]], lines[4].box[0])
tight = [(40, 30, 234, 62)]
img, lines = card_page((700, 120), tight, [(48, 52, "Keyboard shortcuts in full", 16)])
assert lines[0].box[2] >= 218, "(the line does not fill its box: nothing is checked) %r" % (lines[0].box,)
parts = []
render.render_translation(img, lines, [NS(line_ids=[0], translation="快捷键")], {}, lang="zh", parts=parts)
x, _, text, font = parts[0]["lines"][0]
assert not abs(x + render._length(font, text) - lines[0].box[2]) <= 3 or abs(x - lines[0].box[0]) <= 4, "a line that fills its box is set at the right: it runs from %.0f to %.0f" % (x, x + render._length(font, text))
print("6c OK not set at the right: a line with another thing on its row, a paragraph whose first line is set in, a line that fills its box")
print("OK")
