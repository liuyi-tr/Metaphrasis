"""A number at the beginning of a line is text, and is not written twice.

"1 hour ago" in a list of times came back as "1 1 小时前" (seen 2026-12-03 on a page made to measure something
else; "9 minutes ago" and "3 hours ago" beside it were right). The digit 1 is narrow and stands in as much room as
any other digit, so the gap after it is wide: wide enough for the OCR's line to be cut in two there (ocr_win.
_stretches), "1" and "hour ago". And a stretch of a character or two before a line, taken into a block with it,
was a small sign the OCR had read as a character ("(7)" for a clock): left as the picture has it, neither covered
nor written again. So the 1 stayed, and the translation of the whole, "1 小时前", was written after it.

A sign is not said by the translation; a number of the sentence is. Now such a stretch that is a number is text
when the translation says that number more often than the rest of the block's own text does: "1" before "hour
ago", translated "1 小时前" or "还剩 1 天". It is covered with its line and the translation is written once, from
where the number stood. A sign stays a sign: one read as a character the translation does not say; one read as a
number that the line after it begins with itself ("1" before "1 reply": the translation's 1 is that one).

1. the number before a word, cut off by the OCR: written once, from where it stood, as big as the lines beside it
2. the number elsewhere in the translation: once as well
3. a sign stays as the picture has it: read as a letter, as a number in brackets, as the number the line begins with
4. with the computer's own OCR, the row as it is cut there

No request: the lines are given as the OCR gives them, and the translations made up."""
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import gdi_text
import ocr_win
import render
from ocr_win import OcrLine

GROUND, INK = (30, 35, 46), (150, 158, 174)
F12 = gdi_text.font(12, False, "latin")


def ink_of(bare, x, base, text, font=F12):
    return ImageChops.difference(gdi_text.draw(bare, [(x, base, text, font, INK)]), bare).getbbox()


def cut_row(bare, x, base, first, rest, ids):
    """A row of text as the OCR gives it when it cuts the first word off: (what to draw, the two lines)."""
    there = x + round(render._length(F12, first + " "))
    a, b = ink_of(bare, x, base, first), ink_of(bare, there, base, rest)
    return (x, base, first + " " + rest, F12, INK), [OcrLine(ids[0], first, a, before=ids[1]), OcrLine(ids[1], rest, b, after=ids[0])]


def ink_columns(picture, bare, band):
    """The columns of a band of rows in which the picture is not its ground."""
    diff = ImageChops.difference(picture.crop(band), bare.crop(band)).convert("L").point(lambda v: 255 if v > 40 else 0)
    flat = diff.resize((diff.width, 1), Image.BOX).tobytes()
    return [band[0] + i for i, v in enumerate(flat) if v]


def runs_of(columns, gap=2):
    runs = []
    for x in columns:
        if runs and x - runs[-1][1] <= gap:
            runs[-1][1] = x
        else:
            runs.append([x, x])
    return runs


# 1 ---- a number before a word, cut off by the OCR
bare = Image.new("RGB", (420, 260), GROUND)
whole = [(40, 50, "9 minutes ago"), (40, 150, "3 hours ago")]
row, cut = cut_row(bare, 40, 100, "1", "hour ago", (1, 2))
page = gdi_text.draw(bare, [(x, base, text, F12, INK) for x, base, text in whole] + [row])
lines = [OcrLine(0, whole[0][2], ink_of(bare, *whole[0])), *cut, OcrLine(3, whole[1][2], ink_of(bare, *whole[1]))]
assert cut[0].box[2] < cut[1].box[0], cut
parts = []
out = render.render_translation(page, lines, [NS(line_ids=[0], translation="9 分钟前"), NS(line_ids=[1, 2], translation="1 小时前"), NS(line_ids=[3], translation="3 小时前")],
                                {}, lang="zh", parts=parts)
by_key = {part["key"][0]: part for part in parts}
assert 1 in by_key and len(by_key[1]["lines"]) == 1, "the row is not drawn as one line: %r" % ([(p["key"], [l[2] for l in p["lines"]]) for p in parts],)
x, _, text, font = by_key[1]["lines"][0]
band = (0, cut[0].box[1] - 4, page.width, cut[1].box[3] + 5)
columns = ink_columns(out, bare, band)
left_of_it = [c for c in columns if c < round(x) - 1]
assert not left_of_it, "the 1 of the source stands in the picture, and the translation %r is written after it from %.0f: ink at %r (the 1 stood at %d to %d)" % (
    text, x, runs_of(left_of_it), cut[0].box[0], cut[0].box[2])
assert text == "1 小时前" and abs(x - cut[0].box[0]) <= 3, "the translation is %r from %.0f; the number stood at %d" % (text, x, cut[0].box[0])
assert font.size == by_key[3]["lines"][0][3].size == by_key[0]["lines"][0][3].size, "it is not as big as the lines beside it: %d, they are %d and %d" % (
    font.size, by_key[0]["lines"][0][3].size, by_key[3]["lines"][0][3].size)
print("1 OK a number the OCR cut off its line is written once, from where it stood, as big as the lines beside it")

# 2 ---- the number elsewhere in the translation
row, cut = cut_row(bare, 40, 100, "1", "day left", (1, 2))
page = gdi_text.draw(bare, [row])
parts = []
out = render.render_translation(page, cut, [NS(line_ids=[1, 2], translation="还剩 1 天")], {}, lang="zh", parts=parts)
x, _, text, font = parts[0]["lines"][0]
columns = ink_columns(out, bare, (0, cut[0].box[1] - 4, page.width, cut[1].box[3] + 5))
assert not [c for c in columns if c < round(x) - 1] and abs(x - cut[0].box[0]) <= 3, "the 1 of the source stands before %r (written from %.0f; the 1 stood at %d)" % (text, x, cut[0].box[0])
print("2 OK ... also when the translation says the number further on")

# 3 ---- a sign stays as the picture has it
def with_sign(read_as, rest, translation, draw_sign):
    """A small sign (drawn by draw_sign into its box) before a line; the OCR reads it as `read_as`. -> (what is left of
    the sign's own pixels, where the translation is written from, where the line began)."""
    bare = Image.new("RGB", (420, 160), GROUND)
    box = (40, 88, 52, 100)
    signed = bare.copy()
    draw_sign(ImageDraw.Draw(signed), box)
    start = 60
    page = gdi_text.draw(signed, [(start, 100, rest, F12, INK)])
    line = ink_of(signed, start, 100, rest)
    lines = [OcrLine(1, read_as, box, before=2), OcrLine(2, rest, line, after=1)]
    parts = []
    out = render.render_translation(page, lines, [NS(line_ids=[1, 2], translation=translation)], {}, lang="zh", parts=parts)
    kept = ImageChops.difference(out.crop(box), signed.crop(box)).getbbox() is None
    return kept, (parts[0]["lines"][0][0] if parts else None), line[0]


ring = lambda pen, box: pen.ellipse(box, outline=INK)
bar = lambda pen, box: pen.rectangle((box[0] + 4, box[1], box[0] + 6, box[3]), fill=INK)
for read_as, rest, translation, sign in (("O", "Reply", "回复", ring), ("(7)", "Posted 3 hours ago", "3 小时前发布", ring), ("1", "1 reply", "1 条回复", bar),
                                         ("0", "Likes", "12 个赞", ring)):
    kept, x, began = with_sign(read_as, rest, translation, sign)
    assert kept, "a sign the OCR read as %r before %r is covered (the translation %r is not saying it)" % (read_as, rest, translation)
    assert x is not None and abs(x - began) <= 4, "the translation %r is written from %r; the line began at %d" % (translation, x, began)
print("3 OK a sign stays: read as a letter, as a number in brackets, as the number its line begins with, as a number the translation does not say")

# 4 ---- with the computer's own OCR
bare = Image.new("RGB", (420, 260), GROUND)
rows = [(40, 50, "9 minutes ago"), (40, 100, "1 hour ago"), (40, 150, "3 hours ago")]
page = gdi_text.draw(bare, [(x, base, text, F12, INK) for x, base, text in rows])
read = ocr_win.recognize(page)
one = next((l for l in read if l.text.strip() == "1"), None)
rest = next((l for l in read if one is not None and l.id == one.before), None)
if one is None or rest is None:
    print("4 (the OCR of this computer does not cut the 1 off its row here: %r; nothing is checked)" % [l.text for l in read])
else:
    parts = []
    out = render.render_translation(page, read, [NS(line_ids=[one.id, rest.id], translation="1 小时前")], {}, lang="zh", parts=parts)
    x, _, text, font = parts[0]["lines"][0]
    columns = ink_columns(out, bare, (0, one.box[1] - 4, page.width, rest.box[3] + 5))
    assert not [c for c in columns if c < round(x) - 1] and abs(x - one.box[0]) <= 3, "with the computer's own OCR: the 1 stands before %r (written from %.0f; the 1 stood at %d)" % (
        text, x, one.box[0])
    print("4 OK with the computer's own OCR, which cuts the 1 off its row: written once")
print("ALL OK")
