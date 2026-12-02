"""A small sign before a word that is to be translated: a ring before "Reply", a triangle before "Like".

Where the OCR reads the sign and the word as one line ("O Reply", "V Reply"), the sign was covered with the word
and gone from the translated picture; and where the sign stands taller than the letters, the word came back a size
bigger than its neighbours, because the size was measured from sign and word together. (Seen on a row drawn like
the row of actions under a post, 2026-12-02; of the same kind as the bullets, the little arrows and the counts
that were repaired before it, one picture at a time.)

The picture shows what it is: a blot that stands out above the tallest letters of the text after it (or below a
text of which nothing hangs under the baseline), then a gap, then the text. Neither a letter nor a digit stands out
like that. Such a line is laid out from where its text begins, the sign is left as the picture has it, and the size
is that of the text alone. Every other line is measured as it was before.

1. the sign stays, the word is translated where the word stood, in the size of the words beside it
2. what is no sign is not taken for one: a first word of one letter, a count before its noun
3. a list mark before a line is found as before

No request. The row of 1 is read by the computer's own OCR; in 2 and 3 the lines are given as it gives them."""
import re
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import gdi_text
import ocr_win
import render
from ocr_win import OcrLine

WHITE, GREY = (255, 255, 255), (83, 100, 113)

# 1 ---- the sign stays; the word is translated where it stood, as big as the words beside it
row = Image.new("RGB", (700, 190), WHITE)
f, pen = gdi_text.font(14, False, "latin"), ImageDraw.Draw(row)
words = {"Reply": (60, "回复"), "Repost": (200, "转发"), "Like": (350, "喜欢"), "Views": (480, "查看")}
signs = {}   # {(word, the baseline of its row): where its sign is}
for y in (115, 165):
    for text, (x, _) in words.items():
        if text == "Views":
            continue
        signs[text, y] = (x - 24, y - 14, x - 8, y + 2)   # (16 high beside letters of 14: as the signs of a page are)
        if y == 115:
            pen.ellipse(signs[text, y], outline=GREY, width=2)                      # a ring
        else:
            pen.polygon([(x - 24, y - 14), (x - 8, y - 14), (x - 16, y + 2)], outline=GREY)   # a triangle
row = gdi_text.draw(row, [(20, 50, "All four papers are available here", gdi_text.font(17, False, "latin"), (15, 20, 25))]
                    + [(x, y, text, f, GREY) for y in (115, 165) for text, (x, _) in words.items()])
lines = ocr_win.recognize(row)
joined = [l for l in lines if re.fullmatch(r"\S{1,3} (Reply|Repost|Like)", l.text)]
assert joined, "(the OCR reads every sign apart from its word here: nothing is checked) %r" % [l.text for l in lines]
blocks = [NS(line_ids=[l.id], translation=zh) for l in lines for text, (x, zh) in words.items() if l.text.split()[-1] == text]
parts = []
out = render.render_translation(row, lines, blocks, {}, lang="zh", parts=parts)
by_key = {p["key"]: p for p in parts}
alone = [p["lines"][0][3].size for p in parts if len(p["key"]) == 1 and next(l for l in lines if l.id == p["key"][0]).text in words]
assert alone and len(set(alone)) == 1, "(the words that stand without a sign are not written in one size: nothing to hold the others to) %r" % alone
for l in joined:
    word = l.text.split()[-1]
    y = 115 if l.box[1] < 140 else 165
    x = words[word][0]
    a, b, c, d = signs[word, y]
    sign_box = (a - 2, b - 2, c + 2, d + 2)
    assert ImageChops.difference(out.crop(sign_box), row.crop(sign_box)).getbbox() is None, "the sign before %r is not as the picture has it" % l.text
    part = by_key[(l.id,)]
    assert part["cover"][0] >= c + 1, "what is covered for %r begins on its sign: %r, the sign ends at %d" % (l.text, part["cover"], c)
    first_x, _, written, font = part["lines"][0]
    assert written == words[word][1] and abs(first_x - x) <= 3, "the translation of %r does not begin where the word began: %r at %.1f, the word at %d" % (l.text, written, first_x, x)
    assert font.size == alone[0], "the translation of %r is written in size %d, the words beside it in %d" % (l.text, font.size, alone[0])
print("1 OK the sign stays and the word is translated in the size of its neighbours: %s" % [l.text for l in joined])


# 2 ---- no sign: a first word of one letter, a count before its noun, a letter that is the first of a list
class Face:
    """A typeface of the computer by its name, in the shape gdi_text draws with."""
    def __init__(self, size, face):
        self.size = size
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)


def drawn(text, size=16, sign=None, gap=0, face=None):
    """(the picture, the line as the OCR gives it, where the text begins): `text` at x 60, with a ring before it
    when sign is given (then the OCR's line begins at the ring and reads it as `sign`)."""
    img = Image.new("RGB", (500, 80), WHITE)
    font = Face(size, face) if face else gdi_text.font(size, False, "latin")
    left = 60
    if sign:   # (a ring a little taller than the capitals, standing a little below the line)
        ImageDraw.Draw(img).ellipse((left - gap - size, 50 - size + 2, left - gap, 52), outline=GREY, width=2)
    img = gdi_text.draw(img, [(left, 50, text, font, GREY)])
    ink = ImageChops.difference(img, Image.new("RGB", img.size, WHITE)).getbbox()
    return img, OcrLine(0, (sign + " " if sign else "") + text, (ink[0] - 1, ink[1] - 1, ink[2] + 1, ink[3] + 1)), left


for text in ("A good day to all", "I agree with this", "O Canada, our home", "X Close this window", "3 items in the cart", "0 replies so far",
             "a note on the side", "V for victory", "( optional ) fields", "3 of 12 selected", "3 more comments from last week",
             "O no, not again", "5 new messages", "X marks the spot", "; any language works", ") and so on"):
    for size in (11, 12, 13, 14, 16, 20, 28):
        for face in (None, "Georgia", "Verdana", "Arial", "Times New Roman"):   # (Georgia: figures that hang under the line)
            img, line, _ = drawn(text, size, face=face)
            assert render._text_start(img, line) is None, "the first word of %r is taken for a sign (size %d, %s)" % (text, size, face or "Segoe UI")
print("2 OK a first word of one letter and a count are text")

# 3 ---- a sign is found by how it stands out from the text after it; a list mark as before
img, line, left = drawn("Reply to all", sign="O", gap=8)
start = render._text_start(img, line)
assert start is not None and abs(start - left) <= 3, "the ring before the word is not found: %r, the text begins at %d" % (start, left)
img, line, left = drawn("Reply to all", sign="0", gap=8)
assert render._text_start(img, line) is not None, "the ring read as a nought is not found"
img, line, left = drawn("Reply to all", sign="Oh", gap=8)
assert render._text_start(img, line) is None, "a word of two letters before the text is taken for a sign"
bullet = Image.new("RGB", (500, 80), WHITE)
bullet = gdi_text.draw(bullet, [(40, 50, "•", gdi_text.font(16, False, "latin"), GREY), (60, 50, "Weekly digest", gdi_text.font(16, False, "latin"), GREY)])
ink = ImageChops.difference(bullet, Image.new("RGB", bullet.size, WHITE)).getbbox()
start = render._text_start(bullet, OcrLine(0, "• Weekly digest", (ink[0] - 1, ink[1] - 1, ink[2] + 1, ink[3] + 1)))
assert start is not None and abs(start - 60) <= 3, "the list mark is no longer found: %r" % start
print("3 OK a sign is told by how it stands out from the text after it; a list mark is found as before")
print("OK")
