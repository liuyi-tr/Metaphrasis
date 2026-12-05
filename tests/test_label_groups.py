"""The small labels of one row or one column are written at one size and one weight, after the rest of their rows.

A small label is a line by itself on a small patch of colour: a chip in a row of filters, a tag in a column of a
table. Its patch is drawn wider into the free room after it for a longer translation (test_label_grows.py). Each
label was set by itself, as its block came: "Low stock" at 14 beside "Awaiting arrival" at 12, one of four written
bold because its source measured a little heavier; and a label that came before the text after it on its row took
the room that text runs back into ("Updated 3 days ago" at the end of the row, made smaller than before there were
wider patches at all).

Now:
- Labels are written last: after every other block of the call. What runs back to the left on a label's row has
  its room first, and the label has what is left.
- Labels with patches of one height and text of one size, standing in a row or in a column, are a group: written
  at the smallest size any of them needs, and in the weight most of them have (those in dark text on a pale
  patch among themselves, those in light text on a dark patch among themselves).
- While a translation is still coming in (render_translation(..., more=True), which the program passes for every
  part but the last), a label waits until every line of its row and every line that may belong to its group has
  come in a block; a group is written when all of it can be. So what is on the screen is not written again in
  another size. A call without more= writes everything it is given, as it always did.

1. one call: a row of chips at one size; a column of tags at one size; two rows of different make each at its own
2. one call: one of four chips is bold in the source, all four are written in the weight of the three; a chip in
   light text on a dark patch (the chosen one of a row) keeps its own weight, and has the size of the others
3. one call: the text after each label, set at the right, is written as if the labels were not there
4. as it comes in: nothing of a group is written before all of it has come, and its rows; the picture is then the
   same as the one made in one call
5. as it comes in: a group one of whose members never comes is not written until the call without more=
6. the program passes more=True for the parts of a translation that is coming in

No request and no OCR: the pages are drawn by Windows itself and their lines given as the OCR gives them."""
from pathlib import Path
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import gdi_text
import render
from ocr_win import OcrLine

WHITE, FILL, INK = (255, 255, 255), (226, 232, 242), (30, 34, 44)


def page(size, chips, texts=(), width=900, height=300):
    """chips: (x, top, text[, bold]); texts: (the x it ends at, the top of the chip it stands beside, text)
    -> (the picture, its lines: the chips first, then the texts)"""
    white = Image.new("RGB", (width, height), WHITE)
    bare = white.copy()
    pen = ImageDraw.Draw(bare)
    tall = round(size * 2.2)
    items = []
    for x, top, text, *bold in chips:
        font = gdi_text.font(size, bool(bold and bold[0]), "ja")
        pen.rounded_rectangle((x, top, x + round(font.getlength(text)) + 2 * size, top + tall), radius=6, fill=FILL)
        items.append((x + size, top + (tall + size) // 2 - 2, text, font, INK))
    font = gdi_text.font(size, False, "ja")
    for end, top, text in texts:
        items.append((end - round(font.getlength(text)), top + (tall + size) // 2 - 2, text, font, INK))
    img = gdi_text.draw(bare, items)
    return img, [OcrLine(n, it[2], ImageChops.difference(gdi_text.draw(white, [it]), white).getbbox()) for n, it in enumerate(items)]


def drawn(img, lines, said, memo=None, onto=None, more=None):
    """-> (the picture, {line id: (size, weight, number of lines, where its first line begins)})"""
    parts = []
    kw = {} if more is None else {"more": more}
    try:
        out = render.render_translation(img, lines, [NS(line_ids=[i], translation=t) for i, t in said], {} if memo is None else memo, lang="en", parts=parts, onto=onto, **kw)
    except TypeError:   # (before there was such a word: as the program then called it)
        out = render.render_translation(img, lines, [NS(line_ids=[i], translation=t) for i, t in said], {} if memo is None else memo, lang="en", parts=parts, onto=onto)
    return out, {p["key"][0]: (p["lines"][0][3].size, p["lines"][0][3].bold, len(p["lines"]), round(p["lines"][0][0])) for p in parts}


def row_of(size, between, words, top=40):
    font = gdi_text.font(size, False, "ja")
    x, chips = 40, []
    for text in words:
        chips.append((x, top, text))
        x += round(font.getlength(text)) + 2 * size + between
    return chips


ROW = ("すべて", "在庫少", "品切れ", "入荷待ち", "新着")
ROW_EN = ("All", "Low stock", "Out of stock", "Awaiting arrival", "New arrival")

# 1 ---- one size for a row, for a column, and each make its own
img, lines = page(15, row_of(15, 20, ROW))
_, got = drawn(img, lines, list(enumerate(ROW_EN)))
sizes = [got[i][0] for i in range(5)]
_, alone = drawn(img, lines, [(3, ROW_EN[3])])
assert len(set(sizes)) == 1, "a row of five chips is written at %s" % sizes
assert sizes[0] == alone[3][0], "the row is written at %d; the one of them that needs to be smallest needs %d" % (sizes[0], alone[3][0])
COLUMN = (("発送済み", "Shipped"), ("支払い待ち", "Awaiting payment"), ("準備中", "Preparing"), ("キャンセル", "Cancelled"))
font = gdi_text.font(15, False, "ja")
chips = [(300, 30 + 56 * n, c) for n, (c, _) in enumerate(COLUMN)]
after = 300 + max(round(font.getlength(c)) for c, _ in COLUMN) + 2 * 15 + 34
texts = [(after + round(font.getlength("¥46,500")), 30 + 56 * n, "¥46,500") for n in range(4)]
img, lines = page(15, chips, texts)
_, got = drawn(img, lines, [(n, t) for n, (_, t) in enumerate(COLUMN)])
sizes = [got[i][0] for i in range(4)]
assert len(set(sizes)) == 1, "a column of four tags is written at %s" % sizes
big = gdi_text.font(19, False, "ja")
img, lines = page(15, row_of(15, 20, ROW[:3]))
two, lines2 = page(19, row_of(19, 200, ("保存", "戻る"), top=40))
both = Image.new("RGB", (900, 300), WHITE)
both.paste(img.crop((0, 0, 900, 110)), (0, 0))
both.paste(two.crop((0, 0, 900, 120)), (0, 130))
lines_both = lines + [OcrLine(10 + l.id, l.text, (l.box[0], l.box[1] + 130, l.box[2], l.box[3] + 130)) for l in lines2]
_, got = drawn(both, lines_both, [(0, "All"), (1, "Low stock"), (2, "Out of stock for now"), (10, "Save"), (11, "Back")])
assert len({got[i][0] for i in (0, 1, 2)}) == 1 and got[0][0] < 15, [got[i][0] for i in (0, 1, 2)]
_, apart = drawn(both, lines_both, [(10, "Save"), (11, "Back")])
assert got[10][0] == got[11][0] == apart[10][0] > got[0][0] + 2, "the bigger buttons of another row are written at %s; by themselves at %d; the chips at %d" % (
    [got[10][0], got[11][0]], apart[10][0], got[0][0])
# (a label written smaller for its group's sake stands in the middle of its patch like one made smaller by itself:
# the middle of its text where the middle of the source's was, not on the source's baseline, which is too low for it)
img, lines = page(19, row_of(19, 16, ("保存", "キャンセル")))
notes, parts = {}, []
render.render_translation(img, lines, [NS(line_ids=[0], translation="Save all of the changes"), NS(line_ids=[1], translation="Cancel")], notes, lang="en", parts=parts)
short = next(p for p in parts if p["key"] == (1,))["lines"][0]
full = max(10, round(notes["sizes"][1]))
assert short[3].size <= full - 4, "the two chips are written at %d, the source is %d: this says nothing then" % (short[3].size, full)
level = notes["baselines"][1] - (render._mid(render._font(full, False)) - render._mid(render._font(short[3].size, False)))
assert abs(short[1] - level) <= 1, "'Cancel' at %d for its group, the source %d: its baseline is at %.1f; with its middle where the source's was it is at %.1f (the source's own: %.1f)" % (
    short[3].size, full, short[1], level, notes["baselines"][1])
print("1 OK one size for the chips of a row (%d) and for the tags of a column (%d); a row of another make keeps its own (%d)" % (alone[3][0], sizes[0], got[10][0]))

# 2 ---- one weight
chips = row_of(15, 60, ("準備中", "発送済み", "入荷待ち", "品切れ"))
chips[1] = chips[1] + (True,)
img, lines = page(15, chips)
_, got = drawn(img, lines, [(0, "Preparing"), (1, "Shipped"), (2, "Awaiting"), (3, "Sold out")])
weights = [got[i][1] for i in range(4)]
_, single = drawn(img, lines, [(1, "Shipped")])
assert single[1][1], "the chip drawn bold is not taken for bold by itself: this says nothing then"
assert len(set(weights)) == 1 and not weights[0], "four chips, one bold in the source: written in the weights %s" % weights
# (One weight for the labels of one make only: a chip in light text on a dark patch among chips in dark text on pale
# patches is the one that is chosen, and bold because it is. Seen 2026-12-05 on a row of filters: "All", the chosen
# one, written thin like the two beside it.)
white = Image.new("RGB", (900, 120), WHITE)
bare = white.copy()
pen = ImageDraw.Draw(bare)
heavy, thin = gdi_text.font(17, True, "latin"), gdi_text.font(17, False, "latin")
x, items = 40, []
for text, face, patch, ink in (("Tous", heavy, (24, 30, 46), (255, 255, 255)), ("Rare", thin, FILL, INK), ("Vide", thin, FILL, INK)):
    pen.rounded_rectangle((x, 40, x + round(face.getlength(text)) + 44, 78), radius=19, fill=patch)
    items.append((x + 22, 40 + (38 + 17) // 2 - 2, text, face, ink))
    x += round(face.getlength(text)) + 44 + 16
img = gdi_text.draw(bare, items)
lines = [OcrLine(n, it[2], ImageChops.difference(gdi_text.draw(white, [it[:4] + ((0, 0, 0),)]), white).getbbox()) for n, it in enumerate(items)]
_, got = drawn(img, lines, [(0, "All"), (1, "Low stock"), (2, "Out of stock")])
_, single = drawn(img, lines, [(0, "All")])
assert single[0][1], "the chosen chip is not taken for bold by itself: this says nothing then"
assert got[0][1] and not got[1][1] and not got[2][1], "a chosen chip (bold, light on dark) and two others: written in the weights %s" % [got[i][1] for i in range(3)]
assert got[0][0] == got[1][0] == got[2][0], "and at the sizes %s" % [got[i][0] for i in range(3)]
print("2 OK four chips of which one is bold in the source are all written in the weight of the three; a chosen chip, light on dark, keeps its own")

# 3 ---- the text after a label has its room first
LIST = (("在庫少", "Low stock", "3日前", "Updated 3 days ago"), ("品切れ", "Out of stock", "12日前", "Updated 12 days ago"),
        ("入荷待ち", "Awaiting arrival", "昨日", "Updated yesterday"), ("新着", "New arrival", "1時間前", "Updated 1 hour ago"))
for between in (40, 60, 90):
    font = gdi_text.font(15, False, "ja")
    chips = [(60, 30 + 56 * n, r[0]) for n, r in enumerate(LIST)]
    end = 60 + max(round(font.getlength(r[0])) for r in LIST) + 2 * 15 + between + max(round(font.getlength(r[2])) for r in LIST)
    img, lines = page(15, chips, [(end, 30 + 56 * n, r[2]) for n, r in enumerate(LIST)])
    said = [(n, r[1]) for n, r in enumerate(LIST)] + [(4 + n, r[3]) for n, r in enumerate(LIST)]
    _, got = drawn(img, lines, said)                       # (the labels first, as they are read)
    _, without = drawn(img, lines, said[4:])
    for n in range(4):
        assert got[4 + n] == without[4 + n], "%d between: %r is written %s; with no label before it %s (size, weight, lines, begins)" % (
            between, LIST[n][3], got[4 + n], without[4 + n])
    assert len({got[n][0] for n in range(4)}) == 1
print("3 OK the text set at the right after each label is written as if the labels were not there; the labels have what is left (%d)" % got[0][0])

# 4 ---- as it comes in
between = 60
chips = [(60, 30 + 56 * n, r[0]) for n, r in enumerate(LIST[:2])]
end = 60 + max(round(font.getlength(r[0])) for r in LIST[:2]) + 2 * 15 + between + max(round(font.getlength(r[2])) for r in LIST[:2])
img, lines = page(15, chips, [(end, 30 + 56 * n, r[2]) for n, r in enumerate(LIST[:2])])
said = [(0, LIST[0][1]), (1, LIST[1][1]), (2, LIST[0][3]), (3, LIST[1][3])]
memo, out, seen = {}, None, {}
for step, one in enumerate(said):
    out, got = drawn(img, lines, [one], memo, out, more=True)
    seen.update(got)
    if step < 3:
        assert not {0, 1} & set(seen), "after %d of 4 blocks the label(s) %s are written already: the rows and the group are not all there" % (step + 1, sorted({0, 1} & set(seen)))
assert set(seen) == {0, 1, 2, 3}, "with all four blocks in, written: %s" % sorted(seen)
whole, got = drawn(img, lines, said, memo)
assert got == seen, "written as it came in: %s\nwritten in one call: %s" % (seen, got)
assert ImageChops.difference(out, whole).getbbox() is None, "the picture built up as the blocks came in is not the picture made in one call: they differ in %s" % (ImageChops.difference(out, whole).getbbox(),)
print("4 OK as it comes in: no label is written before its group and their rows are all there; the picture is then the one made in one call")

# 5 ---- a member that never comes
img, lines = page(15, row_of(15, 20, ROW[:3]))
memo, out, seen = {}, None, {}
for one in ((0, "All"), (1, "Low stock in the shop")):
    out, got = drawn(img, lines, [one], memo, out, more=True)
    seen.update(got)
assert not seen, "two of three chips have come, the third has not: written already %s" % sorted(seen)
_, got = drawn(img, lines, [(0, "All"), (1, "Low stock in the shop")], memo)
assert set(got) == {0, 1} and got[0][0] == got[1][0], got
print("5 OK a group one of whose members never comes is written in the call that says there is no more, at one size")

# 6 ---- the program says when more is to come
source = (Path(APP) / "fanyi.py").read_text(encoding="utf-8")
call = next(row for row in source.split("\n") if "render_translation(" in row and 'onto=drawn["picture"]' in row)
assert "more=True" in call, "the parts of a translation that is coming in are drawn without more=True:\n%s" % call.strip()
print("6 OK the program passes more=True for the parts of a translation that is coming in")
print("ALL OK")
