"""Text that is half bold is written half bold: its weight is not lost.

The layout knew two weights, regular and bold, told apart by how wide the strokes of a line are for its size
(render.BOLD_THRESHOLD). The titles of rows, the labels of buttons and many small headings of a page are in a weight
between the two (600, where bold is 700): their strokes fell under the mark for bold, and their translations were
written in regular. "The bold is gone" (seen 2026-12-04 on five pages made to try the program on: a dialog whose
row titles and both buttons are of weight 600 came back all in regular).

Measured on the 32 reference pages whose weight is known for every line (350 lines the OCR reads; dark text on a
light ground): regular text never above 0.093 (186 lines, English, French and Chinese alike); weight 600 at 0.10 to
0.13 for two lines in three and above 0.13 (bold, as before) for a quarter; bold above 0.13 for nine in ten, the
rest at 0.10 to 0.13. Light text on a dark ground is drawn heavier (regular reaches 0.12 there), so there the two
weights stay two, as before.

Now a block of dark text on a light ground whose strokes lie above render.SEMI_THRESHOLD (0.105) and not above the
mark for bold is half bold (gdi_text.SEMIBOLD), and its translation is written in that weight: Segoe UI Semibold
for a translation in Latin letters; where the typeface of the target language has no such weight (Chinese), in the
nearest it has, which is bold.

A mark alone (0.10 at first) took regular text for half bold: in a typeface with serifs (Georgia at 15 pixels
0.102), in a wide one, in a coloured ink (red Arial at 18 pixels 0.106). Every picture the checks draw was looked
through, and 23 of them had changed for this; the worst of it a paragraph or a label beside a radio button come
back bold in Chinese. So the strokes are also held against the picture's own regular text (render._plain_strokes):
a quarter wider than that, at the least (text of weight 600 is a third wider than the regular of its typeface),
and above a mark of their own as well. A picture with no regular text to hold it against has nothing half bold.
And a line a size bigger than the text about it was taken for their size (sizes within a few per cent are one
size), which made its strokes too wide for it: it is held against its own size too. Chosen on 500 made-up pages
whose weights are known (1,031 regular lines, five typefaces, several inks and grounds: none taken for half bold;
of 159 lines of weight 600, 32 stay regular where 83 did) and the 350 lines of the reference pages.

1. three lines on a light ground, regular, half bold and bold: each translation in the weight of its source
2. the weights as drawn: half bold stands between regular and bold; into Chinese it is not regular
3. on a dark ground nothing is half bold: as before
4. a page in a regular typeface with serifs has nothing half bold; nor has a page with no regular text at all

No request and no OCR: the lines are drawn by Windows itself and given as the OCR gives them."""
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops
import gdi_text
import render
from ocr_win import OcrLine

LIGHT, INK, DARK, PALE = (255, 255, 255), (31, 35, 40), (24, 28, 38), (232, 235, 242)


class Face:
    def __init__(self, size, weight, face="Segoe UI"):
        self.size = size
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)


def page(ground, ink, rows):
    """rows: (baseline, text, size, weight). -> (the picture, its lines)"""
    bare = Image.new("RGB", (900, 60 + 60 * len(rows)), ground)
    items = [(40, base, text, Face(size, weight), ink) for base, text, size, weight in rows]
    img = gdi_text.draw(bare, items)
    return img, [OcrLine(n, row[1], ImageChops.difference(gdi_text.draw(bare, [item]), bare).getbbox()) for n, (item, row) in enumerate(zip(items, rows))]


def weights(img, lines, said, lang="en"):
    parts = []
    out = render.render_translation(img, lines, [NS(line_ids=[i], translation=t) for i, t in enumerate(said)], {}, lang=lang, parts=parts)
    fonts = {part["key"][0]: part["lines"][0][3] for part in parts}
    return [getattr(fonts[i], "bold", None) for i in range(len(said))], out, parts


def strokes(out, part, ground):
    """How wide the strokes of a drawn line are for its size."""
    x, base, text, font = part["lines"][0]
    box = (round(x), round(base - font.size), round(x + render._length(font, text)), round(base + 0.3 * font.size))
    return render._stroke_width(out, box, ground, part["fg"]) / font.size


# 1 ---- three weights on a light ground
ROWS = [(60, "Choose when the calendar reminds you", 22, 400), (120, "Before every appointment", 22, 600), (180, "Notifications for this week", 22, 700),
        (240, "Save changes", 24, 600)]
SAID = ["Wähle, wann der Kalender dich erinnert", "Vor jedem Termin", "Benachrichtigungen für diese Woche", "Änderungen speichern"]
img, lines = page(LIGHT, INK, ROWS)
got, out, parts = weights(img, lines, SAID)
want = [False, gdi_text.SEMIBOLD, True, gdi_text.SEMIBOLD] if hasattr(gdi_text, "SEMIBOLD") else None
assert want is not None and got == want, "the translations of a regular, a half bold, a bold and a half bold line are written in %r (False regular, True bold); the half bold ones are %s" % (
    got, "regular: their weight is lost" if got[1] is False else "not half bold")
print("1 OK a regular, a half bold and a bold line: each translation is written in the weight of its source")

# 2 ---- as drawn
drawn = [strokes(out, part, LIGHT) for part in parts]
assert drawn[0] < 0.95 * drawn[1] and drawn[1] < 0.97 * drawn[2], "the strokes as drawn, regular / half bold / bold: %.3f / %.3f / %.3f of the size" % tuple(drawn[:3])
got, out, parts = weights(img, lines, ["选择日历提醒你的时间", "每次日程之前", "本周通知", "保存更改"], lang="zh")
drawn = [strokes(out, part, LIGHT) for part in parts]
assert got[1] and drawn[1] > 1.2 * drawn[0], "into Chinese the half bold line is written like the regular one: %.3f against %.3f of the size" % (drawn[1], drawn[0])
print("2 OK half bold as drawn stands between regular and bold; into Chinese, which has no such weight, it is not regular")

# 3 ---- on a dark ground the two weights stay two
img, lines = page(DARK, PALE, ROWS)
got, out, parts = weights(img, lines, SAID)
assert got[0] is False and got[2] is True and all(g in (False, True) for g in got), "on a dark ground: %r" % (got,)
print("3 OK on a dark ground nothing is half bold: regular and bold, as before")

# 4 ---- regular text with serifs; a picture with nothing to hold it against
for face in ("Georgia", "Constantia", "Cambria", "Times New Roman"):
    for size in (14, 15, 16, 18, 20):
        bare = Image.new("RGB", (900, 240), LIGHT)
        rows = [(60, "Doors open at nine in the morning"), (120, "Free entry for children under twelve"), (180, "Read more")]
        items = [(40, base, text, Face(size, 400, face), INK) for base, text in rows]
        img = gdi_text.draw(bare, items)
        lines = [OcrLine(n, text, ImageChops.difference(gdi_text.draw(bare, [item]), bare).getbbox()) for n, (item, (_, text)) in enumerate(zip(items, rows))]
        got, _, _ = weights(img, lines, ["Die Türen öffnen um neun Uhr morgens", "Freier Eintritt für Kinder unter zwölf", "Weiterlesen"])
        assert got == [False, False, False], "regular text in %s at %d is written in %r (False regular)" % (face, size, got)
img, lines = page(LIGHT, INK, [(60, "Before every appointment", 22, 600), (120, "Save changes", 24, 600)])
got, _, _ = weights(img, lines, ["Vor jedem Termin", "Änderungen speichern"])
assert got == [False, False], "with no regular text in the picture to hold it against: %r" % (got,)
# (... and a regular line in another typeface, or in a coloured ink, among the regular text of a page)
for ground in (LIGHT, (255, 248, 225), (238, 238, 238)):
    bare = Image.new("RGB", (900, 420), ground)
    rows = [(60, "Choose when the calendar reminds you", Face(16, 400), INK), (120, "Free entry for children under twelve", Face(16, 400), INK),
            (180, "Save changes", Face(18, 400, "Arial"), (200, 30, 30)), (240, "Next step", Face(18, 400, "Verdana"), INK),
            (300, "Read more", Face(15, 400, "Georgia"), (60, 64, 67)), (360, "Doors open at nine", Face(15, 400, "Trebuchet MS"), INK)]
    items = [(40, base, text, face, ink) for base, text, face, ink in rows]
    img = gdi_text.draw(bare, items)
    lines = [OcrLine(n, row[1], ImageChops.difference(gdi_text.draw(bare, [item]), bare).getbbox()) for n, (item, row) in enumerate(zip(items, rows))]
    got, _, _ = weights(img, lines, ["Wähle, wann der Kalender dich erinnert", "Freier Eintritt für Kinder unter zwölf", "Änderungen speichern", "Weiter", "Weiterlesen", "Einlass ab neun"])
    assert got == [False] * 6, "regular lines in other typefaces and inks, on %r, are written in %r (False regular)" % (ground, got)
print("4 OK regular text is regular, whatever its typeface or ink; in a picture with no regular text nothing is half bold")
print("ALL OK")
