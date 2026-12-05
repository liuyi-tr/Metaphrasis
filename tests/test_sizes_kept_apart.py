"""Lines of two sizes close to each other on one page are not put into one size.

The lines of a page are put into groups of one size (render._row_sizes): lines within a few per cent of each other
take the size of the middle one of them. That is for lines of one size that measure a little differently because
of the letters they happen to have (a line with a g measured with the ratio for a g). Two lines whose letters are
of one kind, measured with one ratio, whose ink is not as many rows tall, are of two sizes; within a few per cent
of each other (15 and 16, 18 and 20), they were put into one, and one of the two was written a size or two off.
(An outside look at the measures of 400 made pages, 2026-12-05: of the blocks of groups with more than one true size
in them, 47 of 526 were written ten per cent or more off, where of the others 6 of 1754; 18 with 20 and 15 with 16
most of all. Checked here on the same pages: written two sizes or more off, 369 blocks before, 334 after; written
otherwise when the page is drawn a little lighter or darker, 16 before, 12 after.)

Now two lines measured with one ratio whose ink is not as many rows are never of one group, on a row or on the page;
lines measured with different ratios are put into one within a few per cent as before.

1. on one page, lines of 15 and of 16 (of 18 and 20, of 13 and 14) whose letters are of one kind: each measured
   within a size of its own
2. lines of one size whose letters are of different kinds (with and without letters that hang, of capitals only):
   one size, as before

The lines are drawn by Windows and read by the computer's own OCR; nothing is sent."""
from _app import APP  # noqa: F401

from PIL import Image

import gdi_text
import ocr_win
import render

GREY = (40, 40, 40)
SAME_KIND = ("Keep your ticket with you", "Ask your guide for maps", "Pick up your badge today", "Bring your laptop along")


def measured(rows, face):
    """[the size measured of each row, or None where no line was read on it] of a page of rows (text, size), drawn
    one under the other in face."""
    img = Image.new("RGB", (700, 60 + 48 * len(rows)), (255, 255, 255))
    items, bases, y = [], [], 50
    for text, size in rows:
        f = gdi_text.Font(size, False, "latin")
        f.face, f.handle = face, gdi_text._hfont(size, False, face)
        items.append((30, y, text, f, GREY))
        bases.append((y, size))
        y += 48
    img = gdi_text.draw(img, items)
    lines = ocr_win.recognize(img)
    memo = {}
    render._begin(img, lines, memo, True)
    out = []
    for base, size in bases:   # (the widest line on the row: the OCR's reading of the words is no matter here)
        on = [l for l in lines if l.box[1] < base and l.box[3] > base - 0.6 * size]
        if not on:
            out.append(None)
            continue
        line = max(on, key=lambda l: l.box[2] - l.box[0])
        ink = render._ink_rows(img, line.box)
        out.append((memo["sizes"][line.id], render._size(line, ink, render._mark_rows(img, line, ink))))
    return out


# 1 ---- two sizes close to each other, letters of one kind
# (Each pair of sizes as Windows draws them: at 13 and 14 the ink of these lines is as many rows in both typefaces,
# and nothing tells them apart; where it is not, as Arial's at 15 and 16, the two are not to be made one)
wrong, asked = [], 0
for face in ("Segoe UI", "Arial"):
    for a, b in ((15, 16), (18, 20), (13, 14)):
        rows = [(SAME_KIND[0], a), (SAME_KIND[1], b), (SAME_KIND[2], a), (SAME_KIND[3], b)]
        got = measured(rows, face)
        smaller = [g for (text, size), g in zip(rows, got) if g and size == a]
        bigger = [g for (text, size), g in zip(rows, got) if g and size == b]
        for s in smaller:
            for t in bigger:
                if s[1] < t[1]:   # (measured by themselves, the smaller below the bigger)
                    asked += 1
                    if not s[0] < t[0]:
                        wrong.append("%s %d and %d: measured by themselves %.2f and %.2f, written at %.2f and %.2f" % (face, a, b, s[1], t[1], s[0], t[0]))
assert asked >= 8, "(too few pairs of lines of two sizes told apart by their ink to tell anything: %d)" % asked
assert not wrong, "%d of %d pairs of lines of two sizes are made one size:\n  %s" % (len(wrong), asked, "\n  ".join(sorted(set(wrong))))
print("1 OK lines of two sizes close to each other, told apart by their ink, are kept apart (%d pairs)" % asked)

# 2 ---- one size, letters of different kinds: one size
for face in ("Segoe UI", "Arial"):
    for size in (14, 16, 20):
        got = measured([("Keep your ticket", size), ("Sign in to continue", size), ("Recent orders", size), ("TOTAL", size)], face)
        values = sorted({round(v[0], 2) for v in got if v is not None})
        assert len(values) == 1 and abs(values[0] - size) <= 1, "%s %d: %r" % (face, size, got)
print("2 OK lines of one size whose letters are of different kinds are of one size, as before")
print("ALL OK")
