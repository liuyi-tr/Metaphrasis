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
print("OK")
