"""A line with a capital letter that has a mark above it is as big as it is, not a size bigger.

The size of a line's text is told from the height of its ink, by what letters the line has: capitals and tall
letters reach so far above the baseline, small ones so far. A capital with a mark above it (É, Ó, Ü, Ñ, Š) reaches
further than any of those, and was counted as a tall letter: the line measured 15 to 27 of a hundred too big (in
Verdana up to 42). Of three row titles of one size, "Tägliche Übersicht" came back a size bigger than the two
beside it, and thinner, for the width of its strokes was held against a size it did not have; a small heading in
capitals, "DESCRIPCIÓN", came back half as big again as the headings like it. (Seen 2026-12-04 on pages made to try
the program on.)

Measured on text drawn by Windows in three typefaces: the ink of a capital with an acute, a grave, a circumflex
or a caron reaches 0.90 to 0.94 of the size above the baseline (Verdana to 1.05), one with a dieresis or a tilde
0.85 to 0.89; a capital without, 0.70 to 0.75; a small letter with a mark no further than a tall letter.

Now such a capital is counted for what it is (render._capital_top). Also where the OCR read it as the small
letter, which it does in a word of capitals ("DESCRIPClöN"): there the letter with the mark is a capital.

How far the mark reaches is not the same in every typeface: by its usual reach alone the heading "DESCRIPCIÓN" of
the page it was seen on (drawn by a browser, whose acute reaches 0.98) still came back a size bigger than the
heading like it. So the picture is asked first (render._mark_rows): above the capitals of a line there is nothing
but these marks, a few pixels to a row, and then the letters begin. Where the picture does not show it clearly,
the usual reach stands.

1. lines with such a capital measure what the same line without the mark measures
2. the same as the OCR misreads it; small letters with marks are as before
3. three row titles of one size: the three translations are of one size
4. two small headings in capitals of one size, one with such a capital, in typefaces whose marks reach higher
   and lower: the two translations are of one size"""
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops
import gdi_text
import render
from ocr_win import OcrLine

WHITE, INK = (255, 255, 255), (31, 35, 40)


class Face:
    def __init__(self, size, weight=400, face="Segoe UI"):
        self.size = size
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)


def measured(text, size, face, read_as=None):
    """The size the layout takes a line for, as a share of its true size."""
    bare = Image.new("RGB", (900, 120), WHITE)
    img = gdi_text.draw(bare, [(20, 70, text, Face(size, 400, face), INK)])
    box = ImageChops.difference(img, bare).getbbox()
    return render._size(OcrLine(0, read_as or text, box), render._ink_rows(img, box)) / size


# 1 ---- with the mark as without it
worst = []
for face in ("Segoe UI", "Arial"):
    for marked, plain in (("DESCRIPCIÓN", "DESCRIPCION"), ("Übersicht", "Ubersicht"), ("Tägliche Übersicht", "Tagliche Ubersicht"), ("École", "Ecole"),
                          ("ÉTÉ À PARIS", "ETE A PARIS"), ("Änderungen speichern", "Anderungen speichern"), ("Ñandú", "Nandu"), ("Šárka", "Sarka")):
        for size in (16, 20, 28):
            a, b = measured(marked, size, face), measured(plain, size, face)
            worst.append((abs(a - b), marked, face, size, a, b))
far = [w for w in worst if w[0] > 0.10]
assert not far, "lines with a capital that has a mark above measure bigger than the same line without it: %s" % (
    "; ".join("%r in %s at %d: %.2f of its size, without the mark %.2f" % w[1:] for w in sorted(far, reverse=True)[:4]))
print("1 OK a line with a capital that has a mark above it measures what it measures without the mark (%d lines, the furthest apart by %.2f)" % (len(worst), max(w[0] for w in worst)))

# 2 ---- as the OCR misreads it; small letters with marks as before
for face in ("Segoe UI", "Arial"):
    for size in (14, 16, 20):
        got = measured("DESCRIPCIÓN", size, face, read_as="DESCRIPClöN")
        assert 0.88 <= got <= 1.12, "'DESCRIPCIÓN' read as 'DESCRIPClöN' (%s, %d) measures %.2f of its size" % (face, size, got)
        for text in ("Nächste Schritte", "été à paris", "größer", "naïve café"):
            got = measured(text, size, face)
            assert 0.90 <= got <= 1.10, "%r (%s, %d): small letters with marks measure %.2f of their size" % (text, face, size, got)
print("2 OK a capital with a mark that the OCR read as the small letter, in a word of capitals, is counted a capital; small letters with marks are as before")

# 3 ---- three row titles of one size
bare = Image.new("RGB", (700, 300), WHITE)
rows = [(60, "Vor jedem Termin"), (140, "Tägliche Übersicht"), (220, "Nicht stören")]
items = [(40, base, text, Face(21, 600), INK) for base, text in rows]
img = gdi_text.draw(bare, items)
lines = [OcrLine(n, text, ImageChops.difference(gdi_text.draw(bare, [item]), bare).getbbox()) for n, (item, (_, text)) in enumerate(zip(items, rows))]
parts = []
render.render_translation(img, lines, [NS(line_ids=[0], translation="Before every appointment"), NS(line_ids=[1], translation="Daily summary"),
                                       NS(line_ids=[2], translation="Do not disturb")], {}, lang="en", parts=parts)
sizes = [part["lines"][0][3].size for part in parts]
assert len(set(sizes)) == 1, "three row titles of one size are written in sizes %r (the second has a capital with a mark above it)" % (sizes,)
print("3 OK three row titles of one size, one with such a capital: the three translations are of one size")

# 4 ---- two headings in capitals, whatever the typeface makes of the mark
apart = []
for face in ("Segoe UI", "Arial", "Verdana", "Tahoma", "Georgia", "Trebuchet MS"):
    for size in (13, 15, 16, 18, 22):
        for read in ("DESCRIPCIÓN", "DESCRIPClöN"):
            bare = Image.new("RGB", (700, 420), WHITE)
            rows = [(60, "TALLA Y CANTIDAD", "TALLA Y CANTIDAD", Face(size, 700, face)), (140, "Elige tu talla antes de pagar el pedido", None, Face(16, 400)),
                    (230, "DESCRIPCIÓN", read, Face(size, 700, face)), (310, "Tejido reciclado resistente al agua", None, Face(16, 400))]
            items = [(40, base, text, f, INK) for base, text, _, f in rows]
            img = gdi_text.draw(bare, items)
            lines = [OcrLine(n, row[2] or row[1], ImageChops.difference(gdi_text.draw(bare, [item]), bare).getbbox()) for n, (item, row) in enumerate(zip(items, rows))]
            parts = []
            render.render_translation(img, lines, [NS(line_ids=[0], translation="尺码和数量"), NS(line_ids=[1], translation="付款前请选择尺码"),
                                                   NS(line_ids=[2], translation="商品描述"), NS(line_ids=[3], translation="防水再生面料")], {}, lang="zh", parts=parts)
            got = {part["key"][0]: part["lines"][0][3].size for part in parts}
            if got[0] != got[2]:
                apart.append("%s at %d, read as %r: %d and %d" % (face, size, read, got[0], got[2]))
assert not apart, "two headings of one size, the second with a capital that has a mark above it, are written in two sizes: %s" % "; ".join(apart[:6])
print("4 OK two small headings in capitals of one size, one with such a capital: one size, in six typefaces")
print("ALL OK")
