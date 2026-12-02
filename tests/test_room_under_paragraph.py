"""The room left under a paragraph whose translation takes fewer lines than its source.

Chinese for English nearly always does: five lines become four, eight become six. The translation was written in
the source's size, one line on each of the source's first rows, and the rows that were left stayed empty: under
every paragraph a line or two of nothing, on top of the space there is between paragraphs anyway (the user,
2026-12-02: "the empty room under a paragraph is too big").

What is below a paragraph cannot be moved up: only text is painted over. Three ways were shown to the user on a
real picture: as it was; the lines spread evenly over all the source's rows (nothing left under the paragraph, but
every paragraph with a line spacing of its own); and the one chosen: the lines stand a little further apart than
the source's, by a quarter at most, and no further than it takes to end on the source's last row.

1. the lines of a translation that takes fewer lines: the first on the source's first row, the others evenly
   apart, by min(a quarter more than the source's spacing, what ends on the source's last row)
2. what is not changed: a translation of as many lines as the source (line on row); one line for several rows
   (on the first row); the size (that of the source)
3. over a whole page: no paragraph ends below its source, and less is left empty than before

No request and no OCR: the lines are given as the OCR gives them, with boxes that hug the text drawn here."""
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops
import gdi_text
import render
from ocr_win import OcrLine

WHITE, INK = (255, 255, 255), (60, 60, 60)
SENTENCE = "The fair is open from nine in the morning until seven in the evening on all"
PIECES = ["今天我们发布了一组理论论文，", "它们讨论的是一种保护数据的方法，", "所依托的数学问题被认为连量子计算机也无法求解。", "这是我们持续开展的工作的一部分。",
          "这些结果对当今的安全系统没有实际影响。", "其中一篇论文的主要结果是一种算法，", "理论上它比此前已知的方法更快，", "但这只在密钥长度非常大时才成立。"]


class F:
    def __init__(self, size, weight=400, face="Segoe UI"):
        self.size = size
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)


def paragraph(rows, pitch=24, size=15, top=50):
    """(the picture, its lines): a paragraph of so many rows, every row the same sentence, begun at x 30."""
    img = Image.new("RGB", (760, top + pitch * rows + 60), WHITE)
    img = gdi_text.draw(img, [(30, top + pitch * i, SENTENCE, F(size), INK) for i in range(rows)])
    lines = []
    for i in range(rows):
        area = (26, top + pitch * i - size - 1, 760, top + pitch * i + size // 2)
        ink = ImageChops.difference(img.crop(area), Image.new("RGB", (area[2] - area[0], area[3] - area[1]), WHITE)).getbbox()
        lines.append(OcrLine(i, SENTENCE, (area[0] + ink[0], area[1] + ink[1], area[0] + ink[2], area[1] + ink[3])))
    return img, lines


def baselines(img, lines, translation):
    """(the baselines of the source's rows, the baselines the translation is written on, the size it is written in)"""
    memo, parts = {}, []
    render.render_translation(img, lines, [NS(line_ids=[l.id for l in lines], translation=translation)], memo, lang="zh", parts=parts)
    rows = memo[tuple(l.id for l in lines)][-1]
    written = sorted({base for _, base, _, _ in parts[0]["lines"]})
    return rows, written, parts[0]["lines"][0][3].size


# 1 ---- fewer lines than the source: a quarter further apart at most, and no further than the source's last row
seen = {"ends on the last row": 0, "a quarter further apart": 0}
for rows_n in (4, 5, 6, 7, 8, 9):
    img, lines = paragraph(rows_n)
    for count in range(2, 3 * len(PIECES) + 1):   # (from a sentence or two to more than the source holds)
        rows, written, size = baselines(img, lines, "".join((PIECES * 3)[:count]))
        n, pitch = len(written), (rows[-1] - rows[0]) / (len(rows) - 1)
        assert len(rows) == rows_n and abs(pitch - 24) <= 0.6, rows
        if not 2 <= n < rows_n:
            continue
        even = (rows[-1] - rows[0]) / (n - 1)
        step = min(even, 1.25 * pitch)
        want = [rows[0] + i * step for i in range(n)]
        assert all(abs(a - b) <= 0.6 for a, b in zip(written, want)), \
            "%d lines for %d rows: written on %s; a quarter further apart at most and ending on the last row at most would be %s" % (
                n, rows_n, [round(v, 1) for v in written], [round(v, 1) for v in want])
        seen["ends on the last row" if even <= 1.25 * pitch else "a quarter further apart"] += 1
assert min(seen.values()) >= 3, "(not both kinds were met often enough: nothing is checked) %r" % seen
print("1 OK fewer lines than the source: %s" % seen)

# 2 ---- not changed: as many lines as the source; one line for several rows; the size
img, lines = paragraph(3)
rows, written, size = baselines(img, lines, "".join(PIECES[:8]))
if len(written) == 3:
    assert all(abs(a - b) <= 0.6 for a, b in zip(written, rows)), "as many lines as rows: %r on %r" % (written, rows)
img, lines = paragraph(4)
rows, written, size = baselines(img, lines, PIECES[0])
assert len(written) == 1 and abs(written[0] - rows[0]) <= 0.6, "one line for four rows is written on %r, the first row is %r" % (written, rows[0])
img, lines = paragraph(6)
memo = {}
render.render_translation(img, lines, [NS(line_ids=[l.id for l in lines], translation="".join(PIECES[:4]))], memo, lang="zh", parts=(parts := []))
source_size = memo[tuple(l.id for l in lines)][1]
assert parts[0]["lines"][0][3].size == max(10, round(source_size)), "the size is not the source's: %r, %r" % (parts[0]["lines"][0][3].size, source_size)
print("2 OK as many lines as the source, one line for several rows, and the size are as before")

# 3 ---- a page of paragraphs: none ends below its source; less is left empty than a line on each of the first rows left
left_now, left_before = [], []
for rows_n, count in ((5, 4), (7, 6), (9, 7), (8, 5)):
    img, lines = paragraph(rows_n)
    rows, written, size = baselines(img, lines, "".join(PIECES[:count]))
    pitch = (rows[-1] - rows[0]) / (len(rows) - 1)
    assert written[-1] <= rows[-1] + 0.6, "the translation ends below its source: %r, the last row is %r" % (written[-1], rows[-1])
    if len(written) < rows_n:
        left_now.append((rows[-1] - written[-1]) / pitch)
        left_before.append(rows_n - len(written))
assert left_now and all(now < before - 0.2 for now, before in zip(left_now, left_before)), "left empty under the paragraphs, in rows: %r (a line on each of the first rows: %r)" % (
    [round(v, 2) for v in left_now], left_before)
print("3 OK left empty under the paragraphs, in rows: %s (it was %s)" % ([round(v, 2) for v in left_now], left_before))
print("OK")
