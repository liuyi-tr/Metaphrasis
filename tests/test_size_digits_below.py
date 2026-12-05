"""A line whose figures hang below the line (Georgia, Constantia) is measured at its size, not a fifth bigger.

How big the text of a line is, is measured from how tall its ink is, and how far its ink reaches above the line
and below it is told by its letters as the OCR read them (render._size: a g, a p, a bracket hang below; an l, a d
reach above). Some typefaces have figures of the old style, as letters are: 3, 4, 5, 7 and 9 hang below the line as
g and p do (Georgia, Constantia, Candara). A line with such a figure and no letter that hangs was taken to hang not
at all, and its ink, a fifth again as tall, was measured as text a fifth bigger: "3 of 12 selected" of 36 pixels in
Georgia came out 45 (seen by an outside look at the program's measures of 400 made pages, 2026-12-05: of the 37
blocks measured 15 per cent or more too big, 33 were in Georgia).

Now how far a line hangs below is told by its ink: most of its characters stand on one row of pixels, the line it
is written on; what reaches below that hangs, whatever the OCR read it as.

1. three lines with such figures, in two typefaces with figures that hang and two without, at four sizes: each is
   measured within 7 per cent of its size
2. lines with letters that hang (g, p, y) and lines with none: measured as before, within 7 per cent

The lines are drawn by Windows and read by the computer's own OCR; nothing is sent."""
from _app import APP  # noqa: F401

from PIL import Image

import gdi_text
import ocr_win
import render

FACES = ("Georgia", "Constantia", "Segoe UI", "Arial")


def measured(text, face, size):
    """The size the program measures a line of text at, drawn alone in face at size (None when the OCR reads no line)."""
    font = gdi_text.Font(size, False, "latin")
    font.face, font.handle = face, gdi_text._hfont(size, False, face)
    img = Image.new("RGB", (40 + int(size * len(text) * 0.75), size * 3), (255, 255, 255))
    img = gdi_text.draw(img, [(20, round(size * 1.9), text, font, (40, 40, 40))])
    lines = ocr_win.recognize(img)
    if not lines:
        return None, ""
    line = max(lines, key=lambda l: l.box[2] - l.box[0])
    memo = {}
    render._begin(img, lines, memo, True)
    return memo["sizes"][line.id], line.text


def check(texts, what):
    wrong, asked = [], 0
    for face in FACES:
        for text in texts:
            for size in (14, 16, 24, 36):
                got, read = measured(text, face, size)
                if got is None:
                    continue
                asked += 1
                if abs(got - size) > 0.07 * size:
                    wrong.append("%s %d %r (read %r): measured %.1f" % (face, size, text, read, got))
    assert asked >= 40, "(too few lines read to tell anything: %d)" % asked
    assert not wrong, "%d of %d %s are measured more than 7%% off their size:\n  %s" % (len(wrong), asked, what, "\n  ".join(wrong))
    return asked


# 1 ---- figures that hang below the line
n = check(("3 of 12 selected", "Total: 1,284 items", "Page 4 of 9"), "lines with figures")
print("1 OK lines with figures that hang in some typefaces are measured at their size (%d lines)" % n)

# 2 ---- as before: letters that hang, and none
n = check(("Keep your ticket", "Sign in to continue", "Recent orders"), "lines of letters")
print("2 OK lines of letters that hang and of none are measured as before (%d lines)" % n)
print("ALL OK")
