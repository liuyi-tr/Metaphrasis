"""A stroke too thin to be measured does not stop the picture from being drawn.

In a block of code on a page of documentation the OCR gave a dash as a stretch of its own: a box two pixels high
round a stroke one pixel high. The size of a line's text is told from the height of its ink; a stroke that runs
from end to end of its box is taken for a rule and not for ink, and a box two pixels high has nothing left to
measure: size 0. A stretch of a character or two takes the size of the text beside it, but only of text about as
tall as its own box, which no text is. Whether a block is bold is told from the width of its strokes divided by
its size: division by zero. The drawing of the whole picture failed, and the translation, which had come back and
was paid for, was shown as text only. (Seen 2026-12-03 on a capture of a public page, with the cheapest model,
which had put the dash into a block with the lines of code about it.)

Now a stretch whose own ink gives no size (none, or less than text can be) takes the size of the text on its row:
the nearest stretch there that has text to measure. With nothing on its row, the size of the nearest text of the
picture; in a picture with no text to measure at all, the height of its box. Never nothing.

1. a dash in a block with the lines about it: the block is drawn, in the size of its text
2. the dash takes the size of the text beside it; a dash with no text on its row, that of the nearest text; a
   picture of nothing but a dash is no error either
3. a dash in a block of its own, and one whose translation is another sign

No request and no OCR: the lines are given as the OCR gives them."""
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import gdi_text
import render
from ocr_win import OcrLine

GROUND, INK = (246, 248, 250), (36, 41, 47)
F13 = gdi_text.font(13, False, "latin")


def ink_of(bare, x, base, text):
    return ImageChops.difference(gdi_text.draw(bare, [(x, base, text, F13, INK)]), bare).getbbox()


def a_page(dash_on_row=True):
    """A block of code with a dash after its second line (or by itself further down): (the picture, its lines, the id of the dash)."""
    bare = Image.new("RGB", (620, 260), GROUND)
    rows = [(40, 50, "# Strategy: build a new collection"), (40, 72, "active_users = {}"), (40, 94, "for user, status in users.items():"),
            (40, 116, "    if status == 'active':")]
    page = gdi_text.draw(bare, [(x, base, text, F13, INK) for x, base, text in rows])
    boxes = [ink_of(bare, *row) for row in rows]
    x0 = boxes[1][2] + 9
    y = (boxes[1][1] + boxes[1][3]) // 2 + 2 if dash_on_row else 200
    ImageDraw.Draw(page).line((x0, y, x0 + 6, y), fill=INK)                 # a stroke one pixel high, seven wide
    lines = [OcrLine(n, text, box) for n, ((_, _, text), box) in enumerate(zip(rows, boxes))]
    dash = OcrLine(4, "—", (x0, y - 1, x0 + 7, y + 1), after=1 if dash_on_row else None)   # (a box two pixels high: as the OCR gave it)
    if dash_on_row:
        lines[1].before = 4
    return page, lines + [dash], 4


CODE = "# 策略：创建新集合\nactive_users = {}\nfor user, status in users.items():\n    if status == 'active':"

# 1 ---- a dash in a block with the lines about it
page, lines, dash = a_page()
parts = []
try:
    out = render.render_translation(page, lines, [NS(line_ids=[0, 1, 4, 2, 3], translation=CODE)], {}, lang="zh", parts=parts)
except ZeroDivisionError as e:
    raise AssertionError("a block with a dash one pixel high in it: the drawing fails (%s), and the whole translation is shown as text only" % e) from None
assert parts and any("策略" in text for part in parts for _, _, text, _ in part["lines"]), "the block is not drawn: %r" % ([[l[2] for l in p["lines"]] for p in parts],)
sizes = {font.size for part in parts for _, _, _, font in part["lines"]}
assert sizes and all(11 <= s <= 15 for s in sizes), "the block is drawn in size %r; its text is 13" % (sorted(sizes),)
print("1 OK a block with a dash one pixel high in it is drawn, in the size of its text")

# 2 ---- the size the dash takes
memo = {}
render._begin(page.convert("RGB"), lines, memo, afresh=True)
assert abs(memo["sizes"][dash] - memo["sizes"][1]) <= 0.08 * memo["sizes"][1], "the dash is measured as size %.1f; the text beside it is %.1f" % (memo["sizes"][dash], memo["sizes"][1])
far_page, far_lines, far = a_page(dash_on_row=False)
memo = {}
render._begin(far_page.convert("RGB"), far_lines, memo, afresh=True)
assert 9 <= memo["sizes"][far] <= 17, "a dash with no text on its row is measured as size %.1f; the text of the picture is about 13" % memo["sizes"][far]
alone = Image.new("RGB", (200, 80), GROUND)
ImageDraw.Draw(alone).line((40, 40, 46, 40), fill=INK)
only = [OcrLine(0, "—", (40, 39, 47, 41))]
memo = {}
render._begin(alone, only, memo, afresh=True)
assert memo["sizes"][0] > 0, "a picture of nothing but a dash: size %r" % memo["sizes"][0]
render.render_translation(alone, only, [NS(line_ids=[0], translation="破折号")], {}, lang="zh")
print("2 OK the dash takes the size of the text beside it, or of the nearest text; a picture of nothing but a dash is no error")

# 3 ---- a dash in a block of its own
for said in ("—", "——", "减"):
    render.render_translation(page, lines, [NS(line_ids=[4], translation=said)], {}, lang="zh")
    render.render_translation(far_page, far_lines, [NS(line_ids=[far], translation=said)], {}, lang="zh")
print("3 OK a dash in a block of its own, whatever is said of it, is no error")
print("ALL OK")
