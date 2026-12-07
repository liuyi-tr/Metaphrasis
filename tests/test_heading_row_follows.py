"""What stands right after a heading on its row, with the sign before it, follows the heading when that comes out
shorter: "Opinión destacada · hace 3 días · Compra verificada".

The OCR reads such a row as two lines (a heading in bold, then in another weight and colour what is said of it,
begun with a dot), and the model gives two blocks. Each was written where it stood: a heading translated shorter
("精选评价" for "Opinión destacada") left an empty stretch after it, and the dot and "3 天前 · 已验证购买" stood
far off on their own (the product page of 2026-12-04, tools/local/gap2/replay5.py product).

Now a single line that begins a little after the end of a line written before it on its row (no more than its size
off, on the ground of the row, nothing else between but a small sign) begins as far after where that now ends as it
did in the picture, with its sign: the sign is cut out and put where it now stands. Only to the left: a heading
translated longer is made smaller to fit as it was, and pushes nothing. Items of a row further apart (a bar of
links) stay where they are. (A chip on a patch of its own goes along with the text before it as it did: a framed tag
carried along, render._carried.)

1. a heading translated shorter: what follows it, with its dot, keeps the gap it had to the heading
2. a heading translated longer: what follows it stays where it was
3. a row of links further apart: the second stays where it was
4. a chip on a patch of colour after a heading goes along with it as before, once: its text is in its patch
5. a form, its values in one column after labels of different lengths (a file's properties): the labels
   translated shorter, the values stay in their column (the one after the longest label went along with it
   at first, and the column was broken: the review of 2026-12-07, tools/local/review_1207/form_cols.py)

The lines are drawn by Windows and read by the computer's own OCR; nothing is sent."""
from _app import APP  # noqa: F401

from types import SimpleNamespace as NS
from PIL import Image, ImageDraw

import gdi_text
import ocr_win
import render

WHITE, DARK, GREY = (255, 255, 255), (30, 30, 30), (120, 120, 120)


class Font:
    """A GDI font of a weight, as gdi_text.draw takes it."""
    def __init__(self, size, weight, face="Segoe UI"):
        self.size, self.face, self.bold = size, face, weight >= 600
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)
        self.ascent, self.descent = round(size * 0.9), round(size * 0.25)


def ink_columns(img, x0, x1, y0, y1, ground=WHITE):
    return [x for x in range(max(0, x0), min(img.width, x1)) if any(max(abs(a - b) for a, b in zip(img.getpixel((x, y)), ground)) > 60 for y in range(y0, y1))]


def heading_row(gap, patch=False):
    """A heading in bold and, `gap` pixels after it, a dot and what is said of it in grey (on a patch of colour of
    its own when patch). -> (the picture, its lines, the line of the heading, the line after it)"""
    img = Image.new("RGB", (760, 70), WHITE)
    width = round(gdi_text._width("Opinión destacada", 18, True, "Segoe UI"))
    after = 60 + width + gap
    if patch:
        ImageDraw.Draw(img).rounded_rectangle((after - 8, 18, after + 62, 50), radius=6, fill=(225, 236, 252))
        rest = [(after, 40, "Nuevo", Font(16, 600), (20, 70, 160))]
    else:
        rest = [(after, 40, "· hace 3 días · Compra verificada", Font(18, 400), GREY)]
    img = gdi_text.draw(img, [(60, 40, "Opinión destacada", Font(18, 700), DARK)] + rest)
    lines = ocr_win.recognize(img, "es")
    assert len(lines) == 2, "the OCR read the row as %r: it was to be two lines" % [l.text for l in lines]
    heading, rest_line = sorted(lines, key=lambda l: l.box[0])
    return img, lines, heading, rest_line


def drawn(img, lines, heading, rest, heading_says, rest_says):
    parts = []
    out = render.render_translation(img, lines, [NS(line_ids=[heading.id], translation=heading_says, align="left", signs=None),
                                                 NS(line_ids=[rest.id], translation=rest_says, align="left", signs=None)], {}, lang="zh", parts=parts)
    return out, parts


def row_ink(img, y0=20, y1=50, x0=0, x1=None):
    """the runs of columns with ink on the row: [(first, one past the last)]"""
    cols = ink_columns(img, x0, x1 or img.width, y0, y1)
    runs = []
    for x in cols:
        if runs and x - runs[-1][1] <= 2:
            runs[-1][1] = x + 1
        else:
            runs.append([x, x + 1])
    return [tuple(r) for r in runs]


# 1 ---- a heading translated shorter: the dot and what follows keep their gap to it
img, lines, heading, rest = heading_row(10)
before = row_ink(img, x0=heading.box[2] + 1)   # (the dot first, then the words)
gap = before[0][0] - heading.box[2]
out, parts = drawn(img, lines, heading, rest, "精选评价", "· 3 天前 · 已验证购买")
head_part = next(p for p in parts if p["key"][0] == heading.id)
x, _, text, font = head_part["lines"][0]
head_end = max(ink_columns(out, int(x), int(x + font.getlength(text)) + 1, 20, 50)) + 1   # (where the ink of the heading ends)
after = row_ink(out, x0=head_end + 1)
assert after, "nothing after the heading"
new_gap = after[0][0] - head_end
assert abs(new_gap - gap) <= 3, "the heading ends at %d now, what follows it begins at %d: %d pixels after it, it was %d (in the picture: %d to %d)" % (
    head_end, after[0][0], new_gap, gap, heading.box[2], before[0][0])
dot = after[0]
assert dot[1] - dot[0] <= 8 and after[1][0] - dot[1] >= 3, "no dot before the words where they begin now: %r" % after[:3]
rest_part = next(p for p in parts if p["key"][0] == rest.id)
assert any(a < 0 for a, _ in rest_part["stamps"]), "the dot is not in parts as a picture before the text: %r" % rest_part["stamps"]
print("1 OK a heading translated shorter: the dot and what follows it %d pixels after it, as in the picture (%d)" % (new_gap, gap))

# 2 ---- a heading translated longer: what follows stays where it was
out, parts = drawn(img, lines, heading, rest, "精选评价（来自已验证的买家）", "· 3 天前 · 已验证购买")
after = row_ink(out, x0=before[0][0] - 3)
assert abs(after[0][0] - before[0][0]) <= 1, "the dot was at %d, it is at %d now" % (before[0][0], after[0][0])
head_end = max(ink_columns(out, 40, before[0][0] - 2, 20, 50)) + 1
assert head_end <= before[0][0] - 4, "the heading runs into what follows it: it ends at %d, the dot is at %d" % (head_end, before[0][0])
print("2 OK a heading translated longer: what follows stays where it was, the heading ends at %d before it" % head_end)

# 3 ---- a row of links further apart: the second stays where it was
img = Image.new("RGB", (760, 70), WHITE)
items, x = [], 40
for word in ("Inicio", "Productos", "Ofertas", "Ayuda"):
    items.append((x, 40, word, Font(16, 400), DARK))
    x += round(gdi_text._width(word, 16, False, "Segoe UI")) + 40
img = gdi_text.draw(img, items)
lines = sorted(ocr_win.recognize(img, "es"), key=lambda l: l.box[0])
assert len(lines) == 4, [l.text for l in lines]
says = ["首页", "产品", "优惠", "帮助"]
parts = []
out = render.render_translation(img, lines, [NS(line_ids=[l.id], translation=t, align="left", signs=None) for l, t in zip(lines, says)], {}, lang="zh", parts=parts)
for l in lines[1:]:
    part = next(p for p in parts if p["key"][0] == l.id)
    assert abs(part["lines"][0][0] - (part["cover"][0] + 1)) <= 1, "%r of a row of links begins at %d, its place begins at %d" % (
        l.text, part["lines"][0][0], part["cover"][0])
print("3 OK the links of a row stay where they are")

# 4 ---- a chip on a patch of colour after a heading goes along with it as before (render._carried), and only once
img, lines, heading, chip = heading_row(16, patch=True)
out, parts = drawn(img, lines, heading, chip, "精选评价", "新品")
part = next(p for p in parts if p["key"][0] == chip.id)
x, _, text, font = part["lines"][0]
assert part["cover"][0] <= x and x + font.getlength(text) <= part["cover"][2], "the chip's text, %d to %d, is not in its patch, now %r" % (
    x, x + font.getlength(text), part["cover"])
print("4 OK a chip after a heading goes along with it, its text in its patch")

# 5 ---- a form: the values stand in one column after labels of different lengths, and stay in it
LABELS = [("Type of file:", "文件类型："), ("Last modified on:", "修改时间："), ("Location:", "位置："), ("Size:", "大小：")]
VALUES = [("Text Document (.txt)", "文本文档 (.txt)"), ("Notepad", "记事本"), ("Documents", "文档"), ("4.00 KB (4,096 bytes)", "4.00 KB（4,096 字节）")]
SAYS = dict(LABELS + VALUES)
broken = []
for size, gap in ((14, 8), (14, 12), (16, 10), (12, 9)):
    longest = max(gdi_text._width(l, size, False, "Segoe UI") for l, _ in LABELS)
    column = round(40 + longest + gap)
    img = Image.new("RGB", (520, 40 + 34 * len(LABELS)), WHITE)
    items = []
    for k, ((label, _), (value, _)) in enumerate(zip(LABELS, VALUES)):
        items += [(40, 30 + 34 * k, label, Font(size, 400), DARK), (column, 30 + 34 * k, value, Font(size, 400), DARK)]
    img = gdi_text.draw(img, items)
    lines = [l for l in ocr_win.recognize(img, "en") if l.text.strip() in SAYS]
    parts = []
    render.render_translation(img, lines, [NS(line_ids=[l.id], translation=SAYS[l.text.strip()], align="left", signs=None) for l in lines],
                              {}, lang="zh", parts=parts)
    begins = {}
    for p in parts:
        text = next(l.text.strip() for l in lines if l.id == p["key"][0])
        if text in dict(VALUES):
            begins[text] = round(p["lines"][0][0])
    assert len(begins) >= 3, "(size %d: the OCR read the values as %r: nothing is checked)" % (size, [l.text for l in lines])
    if max(begins.values()) - min(begins.values()) > 2:
        broken.append("size %d, %d pixels after the longest label: the values begin at %s (the column at %d)" % (size, gap, begins, column))
assert not broken, "the values of a form after labels translated shorter:\n  " + "\n  ".join(broken)
print("5 OK a form: its values stay in one column after the labels translated shorter")
print("ALL OK")
