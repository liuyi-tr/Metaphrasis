"""The number of an entry in a numbered list stands in no frame: it stays where it is, whole.

A word or two in a small frame of their own beside other text (a tag, a key) are carried along with the text as a
picture (ocr_win._frames). A frame is seen as a line of ink above the word and another below it. Of the three
entries of a numbered list, the "2." of the second had such lines: the foot of the "1" above it and the top of
the "3" below it, each a stroke some pixels long, one over the other. So the "2" was a tag in a frame as tall as
three rows: it was cut out with the foot of the "1" and the top of the "3", and set down after its own full stop,
before the translation, which began a word's width too far to the right. ("The numbers and the dots of the
numbered list are out of place": seen 2026-12-04 on a page made to try the program on.)

A frame holds its words: its lines run over all of the word, from its beginning to its end. The two strokes were
as long as the digit and did not reach over the full stop after it. Now such lines are no frame.

1. no word of an entry of a numbered list stands in a frame, in nine typefaces, four sizes and three spacings
   (two of them did before: Verdana and Tahoma at 18 pixels, the rows close together)
2. a word in a real frame is still found in it: a line drawn round it with square and with round corners, a
   patch of colour behind it
3. the list drawn again: the three numbers are as they were, to the pixel, and each entry begins where it began

No request and no OCR: the list is drawn by Windows itself and its words given as the OCR gives them."""
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import gdi_text
import ocr_win
import render
from ocr_win import OcrLine

WHITE, INK = (255, 255, 255), (31, 39, 51)
ROWS = ["Ein Rechner mit mindestens 4 GB Arbeitsspeicher", "Eine Internetverbindung für den ersten Start", "Etwa 200 MB freier Speicherplatz"]
SAID = ["A computer with at least 4 GB of RAM", "An internet connection for the first launch", "About 200 MB of free disk space"]


class Face:
    def __init__(self, size, weight=400, face="Segoe UI"):
        self.size, self.face = size, face
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)


def listed(face, size, pitch):
    """-> (the picture, for each entry the words of its row with their boxes: [(word, box)])"""
    f, bare = Face(size, 400, face), Image.new("RGB", (900, 300), WHITE)
    rows = []
    for n, text in enumerate(ROWS):
        base, x = 60 + n * round(size * pitch), 38 + gdi_text._width("%d." % (n + 1), size, False, face) + round(size * 0.75)
        words = [("%d." % (n + 1), 38)]   # (the number, and far enough after it for the OCR to give the two apart, the entry)
        for word in text.split():
            words.append((word, x))
            x += gdi_text._width(word + " ", size, False, face)
        rows.append((base, words))
    img = gdi_text.draw(bare, [(x, base, word, f, INK) for base, words in rows for word, x in words])
    return img, [[(word, ImageChops.difference(gdi_text.draw(bare, [(x, base, word, f, INK)]), bare).getbbox()) for word, x in words] for base, words in rows]


# 1 ---- no frame about a number
framed = []
for face in ("Segoe UI", "Arial", "Verdana", "Tahoma", "Georgia", "Calibri", "Trebuchet MS", "Times New Roman", "Consolas"):
    for size in (16, 18, 21, 24):
        for pitch in (1.3, 1.5, 1.7):
            img, rows = listed(face, size, pitch)
            for words in rows:
                frames = ocr_win._frames(img, [box for _, box in words])
                framed += ["%r in %s at %d, rows %.1f apart: %r" % (word, face, size, pitch, frame) for (word, _), frame in zip(words, frames) if frame]
assert not framed, "words of a numbered list taken to stand in a frame: %s" % "; ".join(framed[:4])
print("1 OK no word of an entry of a numbered list stands in a frame (9 typefaces, 4 sizes, 3 spacings)")

# 2 ---- a real frame is a frame
for kind in ("square", "round", "patch"):
    for size in (14, 16, 20):
        f, bare = Face(size), Image.new("RGB", (700, 160), WHITE)
        words, x = [], 40
        for word in "Press the key Ctrl to open the list".split():
            words.append((word, x))
            x += gdi_text._width(word + " ", size, False, "Segoe UI") + (14 if word in ("key", "Ctrl") else 0)
        tag = next(x for word, x in words if word == "Ctrl")
        wide, pad = gdi_text._width("Ctrl", size, False, "Segoe UI"), 7
        box = (tag - pad, 80 - size - 3, tag + wide + pad, 80 + round(size * 0.35) + 2)
        draw = ImageDraw.Draw(bare)
        if kind == "patch":
            draw.rounded_rectangle(box, 6, fill=(226, 232, 240))
        else:
            draw.rounded_rectangle(box, 0 if kind == "square" else 6, outline=(150, 160, 175), width=1)
        img = gdi_text.draw(bare, [(x, 80, word, f, INK) for word, x in words])
        plain = Image.new("RGB", bare.size, WHITE)
        boxes = [ImageChops.difference(gdi_text.draw(plain, [(x, 80, word, f, INK)]), plain).getbbox() for word, x in words]
        frames = ocr_win._frames(img, boxes)
        got = [word for (word, _), frame in zip(words, frames) if frame]
        assert got == ["Ctrl"], "a key in a frame (%s, text of %d): the words found in a frame are %r" % (kind, size, got)
print("2 OK a word in a real frame is found in it: a line round it with square and round corners, a patch behind it")

# 3 ---- the list drawn again
for face, size in (("Verdana", 18), ("Tahoma", 18), ("Segoe UI", 21)):
    img, rows = listed(face, size, 1.3)
    lines = []
    for words in rows:
        boxes = [box for _, box in words]
        for text, part, frame in ocr_win._stretches([w for w, _ in words], boxes, " ".join(w for w, _ in words), ocr_win._frames(img, boxes)):
            box = (min(b[0] for b in part), min(b[1] for b in part), max(b[2] for b in part), max(b[3] for b in part))
            lines.append(OcrLine(len(lines), text, box, frame))
    for n, words in enumerate(rows):   # (stretches of one row know each other, as the OCR gives them)
        mine = [l for l in lines if l.box[1] < words[0][1][3] and l.box[3] > words[0][1][1]]
        for a, b in zip(mine, mine[1:]):
            a.before, b.after = b.id, a.id
    numbers = [l for l in lines if l.text in ("1.", "2.", "3.")]
    texts = [l for l in lines if l not in numbers]
    assert len(numbers) == 3 and len(texts) == 3, [l.text for l in lines]
    blocks = [NS(line_ids=[l.id], translation=l.text) for l in numbers] + [NS(line_ids=[l.id], translation=t) for l, t in zip(texts, SAID)]
    parts = []
    out = render.render_translation(img, lines, blocks, {}, lang="en", parts=parts)
    for l in numbers:
        area = (l.box[0] - 2, l.box[1] - 2, l.box[2] + 2, l.box[3] + 2)
        assert ImageChops.difference(img.crop(area), out.crop(area)).getbbox() is None, "%s at %d: the number %r is not as it was" % (face, size, l.text)
    begins = {part["key"][0]: part["lines"][0][0] for part in parts}
    for l in texts:
        assert l.id in begins and abs(begins[l.id] - l.box[0]) <= 3, "%s at %d: the entry %r began at %d and its translation begins at %r" % (face, size, l.text[:20], l.box[0], begins.get(l.id))
print("3 OK the list drawn again: the three numbers are as they were, and each entry begins where it began")
print("ALL OK")
