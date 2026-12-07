"""A paragraph set at the left stays at the left.

A paragraph of three full rows set at the left, its second row beginning with a few Chinese characters quoted in
the English (the name of a button: “不再提醒”), the rows ending within a few pixels of each other. Its translation
came back with the last row at the right (the review of 2026-12-07; the same page drawn by Windows and read by the
OCR: tools/local/review_1207/drafts/right_probe2.py). Two ways led there:

1. the model said "right" of it, and the word was taken, though every row of it begins at one place. A paragraph
   of two rows and more that begin at one place is set at the left (or flush on both sides), whatever the word:
   "right" and "center" are not taken for it.
2. a paragraph that is set at the right is found so as before, with the word or without it: its rows begin at
   several places with nothing before them.
3. the OCR left out the Chinese at the head of the second row and read that row as beginning further right: rows
   that end at one place and begin at several were a paragraph set at the right. A row that is read as beginning
   to the right of where its paragraph begins, with ink on its row before that, now begins where its ink begins:
   at the quote mark that opens it, too (looked for in the middle half of the row's height only, that row began
   at the first Chinese character, five pixels on: the review of 2026-12-07).
4. a centred paragraph of two rows of nearly one length (as a heading is often broken into two even rows), said to
   be centred, is centred; and one at the right, said to be at the right, is at the right. Their rows begin a few
   pixels apart, and were taken by 1 for rows that begin at one place: the translation began at the left (the
   review of 2026-12-07, tools/local/review_1207/center_even.py). Rows begin at one place (within that little)
   where they begin within 2 pixels of each other, or no further apart than their middles stand ("center"), than
   they end ("right").

The rows are drawn by Windows; the lines are given as the OCR gave them on such a page, with boxes that hug the
text drawn here. No request and no OCR."""
from _app import APP  # noqa: F401

import random
from types import SimpleNamespace as NS

from PIL import Image, ImageChops

import gdi_text
import render
from ocr_win import OcrLine

WHITE, INK = (255, 255, 255), (20, 20, 20)
SIZE, LEFT, WIDTH, PAGE = 15, 43, 664, (784, 130)
WORDS = ("the list of items you saw on this page and pick it after a few days app usually stops showing them can also "
         "hide words in settings like name topic or site they use so less long press on what is when that will be "
         "more your often").split()
TRANSLATION = "想让列表短一些，可以打开帖子的菜单，选择“不再提醒”，这样做几次以后，这类内容通常就会少很多。你也可以在设置里隐藏某些词，比如名字、话题或网站。"


class Font:
    def __init__(self, size, weight=400, face="Segoe UI"):
        self.size, self.face, self.bold = size, face, weight >= 600
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)
        self.ascent, self.descent = round(size * 0.9), round(size * 0.25)


FONT = Font(SIZE)


def width(text, size=SIZE):
    return gdi_text._width(text, size, False, "Segoe UI")


def fill(start, rng):
    """start and words after it, to end no more than two pixels short of WIDTH."""
    for _ in range(20000):
        row = start
        while True:
            w = rng.choice(WORDS)
            if width(row + " " + w) > WIDTH:
                break
            row += " " + w
        if WIDTH - 2 <= width(row) <= WIDTH:
            return row
    raise SystemExit("no row found")


def ink_box(img, area=None):
    """The box of what is drawn in img (in area only, when given)."""
    part = img.crop(area) if area else img
    box = ImageChops.difference(part, Image.new("RGB", part.size, WHITE)).getbbox()
    return (box[0] + area[0], box[1] + area[1], box[2] + area[0], box[3] + area[1]) if area else box


def paragraph(rows, starts, skip=None, size=SIZE):
    """(the picture, its lines): rows drawn one under another, each from its x in starts. skip: (the row whose head
    the OCR left out, that head)."""
    font = FONT if size == SIZE else Font(size)
    placed = [(x, 34 + round(size * 1.6) * k, row) for k, (x, row) in enumerate(zip(starts, rows))]
    img = gdi_text.draw(Image.new("RGB", PAGE, WHITE), [(x, base, row, font, INK) for x, base, row in placed])
    lines = []
    for n, (x, base, row) in enumerate(placed):
        alone = gdi_text.draw(Image.new("RGB", PAGE, WHITE), [(x, base, row, font, INK)])
        box, text = ink_box(alone), row
        if skip and skip[0] == n:
            box = ink_box(alone, (x + round(width(skip[1])) + 2, 0, PAGE[0], PAGE[1]))
            text = row[len(skip[1]):].strip()
        lines.append(OcrLine(n, text, box))
    return img, lines


def drawn(img, lines, said, translation=TRANSLATION):
    """[(where the ink of each row of the translation begins, where it ends)], the model saying `said`."""
    parts = []
    render.render_translation(img, lines, [NS(line_ids=[l.id for l in lines], translation=translation, align=said, signs=None)], {}, lang="zh", parts=parts)
    out = []
    for part in parts:
        for x, _, text, font in part["lines"]:
            before, after = render._ends_blank(font, text)
            out.append((round(x + before), round(x + render._length(font, text) - after)))
    return out


rng = random.Random(7)
HEAD = "“不再提醒”"
ROWS = [fill("To keep the list short, open the menu of a post and", rng), fill(HEAD + " and", rng), fill("hide the", rng)]
assert max(LEFT + width(r) for r in ROWS) - min(LEFT + width(r) for r in ROWS) <= 3, "(the rows do not end at one place: nothing is checked)"

# 1 ---- every row begins at one place: "right" and "center" are not taken
img, lines = paragraph(ROWS, [LEFT] * 3)
left = min(l.box[0] for l in lines)
assert max(l.box[0] for l in lines) - left <= 2, "(the rows are not read as beginning at one place: nothing is checked) %r" % ([l.box for l in lines],)
plain = drawn(img, lines, None)
assert len(plain) >= 2 and all(abs(a - left) <= 3 for a, _ in plain), "(the paragraph is not set at the left without a word: nothing is checked) %r" % (plain,)
for said in ("right", "center"):
    got = drawn(img, lines, said)
    assert all(abs(a - left) <= 3 for a, _ in got), "a paragraph whose rows begin at one place, said to be %r: the rows of its translation begin at %r, the source's at %d" % (
        said, [a for a, _ in got], left)
print("1 OK a paragraph whose rows begin at one place stays at the left, though the model says right or center")

# 2 ---- a paragraph set at the right: as before
END = 700
RIGHT = ["More than eighty publishers from twelve countries", "bring their newest titles to the", "fair this year."]
img, lines = paragraph(RIGHT, [END - round(width(r)) for r in RIGHT])
end = max(l.box[2] for l in lines)
for said in (None, "right"):
    got = drawn(img, lines, said)
    assert len(got) >= 2 and all(abs(b - end) <= 3 for _, b in got), "a paragraph at the right (the model saying %r): the rows of its translation end at %r, the source's at %d" % (
        said, [b for _, b in got], end)
print("2 OK a paragraph at the right is still set at the right")

# 3 ---- the head of a row left out by the OCR: the row begins where its ink begins
img, lines = paragraph(ROWS, [LEFT] * 3, skip=(1, HEAD))
left = min(l.box[0] for l in lines)
assert lines[1].box[0] - left > 2 * SIZE, "(the second row is not read as beginning further right: nothing is checked) %r" % ([l.box for l in lines],)
head = paragraph(ROWS, [LEFT] * 3)[1][1].box[0]   # (where the ink of the second row begins: its quote mark)
begins = [b[0] for b in render._ink_begins(img.load(), img.size, render._row_boxes(lines), WHITE, SIZE)]
assert abs(begins[1] - head) <= 1, "the row whose head the OCR left out is taken to begin at %d, its ink (a quote mark) at %d" % (begins[1], head)
for said in (None, "left", "right"):
    got = drawn(img, lines, said)
    assert len(got) >= 2 and all(abs(a - left) <= 3 for a, _ in got), "a paragraph at the left, the head of its second row not read (the model saying %r): the rows of its translation begin at %r, the source's at %d" % (
        said, [a for a, _ in got], left)
print("3 OK a row whose head the OCR left out begins where its ink begins: the paragraph stays at the left")
# 4 ---- two rows of nearly one length, centred or at the right: the word is taken
MIDDLE, END = 392, 700
PAIRS = [("Your files are synced and ready to", "open on any of the devices you use"),
         ("Thank you for joining our community", "We hope you enjoy every single day")]
near = 0   # (how many of them begin as near together as rows taken by 1 for rows that begin at one place)
for size in (16, 20):
    for rows in PAIRS:
        img, lines = paragraph(rows, [round(MIDDLE - width(r, size) / 2) for r in rows], size=size)
        apart = abs(lines[0].box[0] - lines[1].box[0])
        assert 0 < apart <= size, "(the two rows do not begin a few pixels apart: nothing is checked) %r" % ([l.box for l in lines],)
        near += apart <= 2 * max(3, 0.15 * size)
        mid = (min(l.box[0] for l in lines) + max(l.box[2] for l in lines)) / 2
        got = drawn(img, lines, "center", "欢迎加入，祝你每天开心")
        assert all(abs((a + b) / 2 - mid) <= 3 for a, b in got), "a centred paragraph of two even rows (size %d, %d pixels apart), said to be centred: its translation stands about %r, the source about %.0f" % (
            size, apart, [round((a + b) / 2) for a, b in got], mid)
        img, lines = paragraph(rows, [round(END - width(r, size)) for r in rows], size=size)
        end = max(l.box[2] for l in lines)
        got = drawn(img, lines, "right", "欢迎加入，祝你每天开心")
        assert all(abs(b - end) <= 3 for _, b in got), "a paragraph at the right of two even rows (size %d), said to be at the right: its translation ends at %r, the source at %d" % (
            size, [b for _, b in got], end)
assert near, "(no two rows begin as near together as rows that begin at one place: nothing is checked)"
print("4 OK two rows of nearly one length, said to be centred or at the right, are set so")
print("ALL OK")
