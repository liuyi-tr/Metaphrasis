"""A whole page is measured no more slowly than it was: what is measured of each line, once.

A screenshot of a whole screen has hundreds of lines, and they are measured before the first block of the
translation can be drawn. Three changes of 2026-12-05 made that 0.8 seconds slower on a page of 1920 by 1080 of
395 lines (the review of 2026-12-07, tools/local/review_1207/darktime.py, measuretime.py, rowtime.py; one commit
for each):
- the strokes of the text on a dark ground (9395236) measured every line of the page once more, as the strokes of
  the regular text did already: the colours and strokes of each line twice, 590 ms more, on a white page too
- what the characters of a line stand on (_ink_foot, 92d0f49) was looked for once for its size and once more for
  its baseline: sizes 42 -> 171 ms, baselines 1 -> 50 ms
- putting lines of one size together (c56a3d0) worked out the lines of one size with each line over again at every
  turn: 600 lines of ten sizes 106 -> 422 ms

1. the colours and strokes of each line of a page are measured once for the page (and once more as its block's)
2. what the characters of each line stand on is looked for once

The lines are drawn by Windows and read by the computer's own OCR; nothing is sent."""
from _app import APP  # noqa: F401

from collections import Counter
from types import SimpleNamespace as NS
from PIL import Image

import gdi_text
import ocr_win
import render


class Font:
    """A GDI font of a weight, as gdi_text.draw takes it."""
    def __init__(self, size, weight, face="Segoe UI"):
        self.size, self.face, self.bold = size, face, weight >= 600
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)
        self.ascent, self.descent = round(size * 0.9), round(size * 0.25)


img = Image.new("RGB", (980, 420), (255, 255, 255))
items = [(20 + c * 480, 20 + r * 22, "Settings and privacy for item %d of the list" % (r * 2 + c), Font(14, 400), (30, 30, 30))
         for r in range(16) for c in range(2)]
img = gdi_text.draw(img, items)
lines = ocr_win.recognize(img, "en")
assert len(lines) >= 24, "(the OCR read %d lines: nothing is checked)" % len(lines)
blocks = [NS(line_ids=[l.id], translation="设置和隐私", align="left", signs=None) for l in lines]

strokes, feet = Counter(), Counter()
real_stroke, real_foot = render._stroke_width, render._ink_foot


def counted_stroke(img, box, bg, fg):
    strokes[tuple(box)] += 1
    return real_stroke(img, box, bg, fg)


def counted_foot(img, line, ink):
    feet[line.id] += 1
    return real_foot(img, line, ink)


render._stroke_width, render._ink_foot = counted_stroke, counted_foot
try:
    render.render_translation(img, lines, blocks, {}, lang="zh", parts=[])
finally:
    render._stroke_width, render._ink_foot = real_stroke, real_foot

# 1 ---- the strokes of each line, once for the page and once for its block
most = max(strokes[tuple(l.box)] for l in lines)
assert most <= 2, "the strokes of a line are measured %d times for one picture (once for the page, once as its block's, at most)" % most
print("1 OK the strokes of each line are measured once for the page, once for its block")

# 2 ---- what each line stands on, once
most = max(feet[l.id] for l in lines)
assert most <= 1, "what the characters of a line stand on is looked for %d times for one picture" % most
print("2 OK what each line stands on is looked for once")
print("ALL OK")
