"""A line of the OCR keeps the engine's own words, each with its own box.

The engine reads a row as words, each in a box of its own; a line of the program was made of a run of them and kept
only the box round all of them. What one of those words is (the text, or a small sign the engine read as a
character beside it) the picture can tell only where each word stands: the layout asks that of a line's first and
last word (render._end_sign), and needs their boxes for it.

1. every line read by the OCR has its words, in order, each in its own box within the line's: together they are
   the line's text and its box
2. a line made otherwise (from ink, by hand) has none

No request: the row is read by the computer's own OCR."""
from _app import APP  # noqa: F401
from PIL import Image, ImageDraw
import gdi_text
import ocr_win
from ocr_win import OcrLine

WHITE, GREY = (255, 255, 255), (83, 100, 113)

# 1 ---- the words of every line, each in its own box
img = Image.new("RGB", (900, 120), WHITE)
pen = ImageDraw.Draw(img)
pen.ellipse((40, 30, 58, 48), outline=GREY, width=2)                     # a ring before a count
font = gdi_text.font(14, False, "latin")
img = gdi_text.draw(img, [(64, 45, "4.3K", font, GREY), (300, 45, "Reply to all of them", font, GREY), (40, 95, "A short note under it", font, GREY)])
lines = ocr_win.recognize(img)
assert len(lines) >= 3, "(the OCR reads too little of the row to tell anything: %r)" % [l.text for l in lines]
for l in lines:
    assert l.words, "the line %r has no words" % l.text
    texts = [t for t, _ in l.words]
    assert " ".join(texts) == l.text or "".join(texts) == l.text.replace(" ", ""), "the words of %r are %r" % (l.text, texts)
    boxes = [b for _, b in l.words]
    assert all(b[0] >= l.box[0] and b[1] >= l.box[1] and b[2] <= l.box[2] and b[3] <= l.box[3] for b in boxes), \
        "a word of %r stands outside its line: %r, the line %r" % (l.text, boxes, l.box)
    joined = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    assert joined == tuple(l.box), "the words of %r are not all of the line: %r, the line %r" % (l.text, joined, l.box)
    assert all(a[0] <= b[0] for a, b in zip(boxes, boxes[1:])), "the words of %r are not in their order: %r" % (l.text, boxes)
print("1 OK every line has its words, each in its own box: %r" % [[t for t, _ in l.words] for l in lines])

# 2 ---- a line made otherwise has none
assert OcrLine(0, "made by hand", (0, 0, 10, 10)).words is None, "a line made by hand has words"
print("2 OK a line made otherwise has no words")
print("OK")
