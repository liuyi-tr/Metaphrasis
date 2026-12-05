"""A small label on a patch of its own gets a wider patch for a longer translation, where there is free room.

A tag in a table, a chip in a row of filters: one line of text by itself on a small patch of colour. The patch is
the picture's and was left as wide as it was: a translation longer than the source was made small to fit it,
"支払い待ち" into "Awaiting payment" at 10 where the source is 14, each label as small as its own patch made it.
("The text in the small labels is made very small, and not of one size": seen 2026-12-04 on two pages made to try
the program on.)

Now the patch is drawn wider into the free room beside it (render._label_room): cut in its middle, the half
after the cut moved on, the gap filled with the column at the cut. The text keeps the size of the source. Only
into room that is free: the ground the patch stands on, with no ink in it, as far as the next thing less a space.
Nothing else in the picture is moved. Where the room is too small the patch takes all of it and the text is made
as small as it then has to be. What is no small label is as before: a button with wide margins, a band across the
picture, a label that fits.

1. room enough: the translation is written at the source's size, the patch is wider by what it needs, its round
   end is the source's own, moved; a label that fits is not touched
2. room too small: the patch stops a space before the next thing, which is as it was; the text is smaller, and
   bigger than it was in the patch as it stood
3. a button with wide margins and a band across the picture are as wide as they were
4. what is noted for the blocks after it: the label ends where its patch now ends; parts gives the widened place
5. what is written after it, in a later call, and runs back to the left (a text set at the right, at the end of
   each row of a list, with a translation longer than its source) keeps a space to the widened patch. It went by where the patch ended
   in the picture, and was written onto the part the patch had been made wider by ("Awaiting arrival" under
   "Updated yesterday": 87 times in 126 lists drawn to try it, 2026-12-05, all with less than 130 pixels between)
6. a label with only a little free room after it (the next chip of its row a few pixels on) is written no smaller
   and in no more lines than in the patch as it stood. It was given the width of its text and that little room,
   where the patch as it stood gave it most of its own margins: "Low stock" at 10 in two lines, 13 in one line
   before (67 of 84 chips drawn to try it, 2026-12-05)
7. where the room is not enough for the margins of the source, the margins give, but not all of them: two fifths
   of a size are left before the text and after it. (With the room of 6 by itself the text was made as big as the
   whole of the widened patch would hold: a size bigger, and from one end of the patch to the other.)

No request and no OCR: the page is drawn by Windows itself and its lines given as the OCR gives them."""
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import gdi_text
import render
from ocr_win import OcrLine

DARK, CARD, PALE = (17, 20, 27), (26, 31, 42), (232, 235, 242)
FILLS = [((23, 58, 42), (110, 220, 160)), ((59, 48, 22), (240, 190, 90)), ((29, 48, 80), (120, 170, 255)), ((62, 31, 37), (255, 130, 140))]


def near(a, b, by=10):
    return max(abs(x - y) for x, y in zip(a, b)) <= by


def page():
    """-> (the picture, its lines, {name: (line id, patch)})"""
    bare = Image.new("RGB", (900, 420), CARD)
    pen = ImageDraw.Draw(bare)
    tag, body, big = gdi_text.font(15, False, "ja"), gdi_text.font(17, False, "latin"), gdi_text.font(18, True, "ja")
    items, patches = [], {}

    def label(name, text, x, y, fill, ink, pad=11, font=tag, tall=26):
        wide = round(font.getlength(text))
        patch = (x, y, x + wide + 2 * pad, y + tall)
        pen.rounded_rectangle(patch, radius=tall // 2, fill=fill)
        items.append((name, (x + pad, y + (tall + font.size) // 2 - 2, text, font, ink)))
        patches[name] = patch

    label("room", "準備中", 300, 40, *FILLS[2])                       # free room after it
    # (the three are of three heights: labels of one height in one column are a group and are written at one size,
    # see test_label_groups.py. Here each is tried by itself)
    label("fits", "発送済み", 300, 100, *FILLS[0], tall=30)            # its translation fits
    label("tight", "支払い待ち", 300, 160, *FILLS[1], tall=34)          # the next thing stands 34 pixels after it
    items.append(("amount", (patches["tight"][2] + 34, 160 + 18, "¥46,500", body, PALE)))
    label("button", "保存", 300, 220, (60, 110, 255), (255, 255, 255), pad=90, font=big, tall=40)   # wide margins: a button
    label("chip", "品切れ", 620, 34, (44, 52, 70), PALE, pad=19, font=gdi_text.font(17, False, "ja"), tall=38)   # a chip of a row of filters: taller for its text
    pen.rectangle((0, 300, 900, 350), fill=(58, 74, 208))             # a band across the picture
    items.append(("band", (40, 333, "プランを見る", big, PALE)))
    for n, name in enumerate(("Aozora Works", "Minato Lab", "Hoshi Parts")):
        items.append(("name%d" % n, (40, 58 + 60 * n, name, body, PALE)))
    img = gdi_text.draw(bare, [it for _, it in items])
    lines, ids = [], {}
    for n, (name, it) in enumerate(items):
        lines.append(OcrLine(n, it[2], ImageChops.difference(gdi_text.draw(bare, [it]), bare).getbbox()))
        ids[name] = n
    return img, lines, {name: (ids[name], patches.get(name)) for name in ids}


SAID = {"room": "Preparing", "fits": "Sent", "tight": "Awaiting payment", "button": "Save all of the changes now", "band": "See the plans", "chip": "Out of stock"}
img, lines, at = page()
memo, parts = {}, []
out = render.render_translation(img, lines, [NS(line_ids=[at[name][0]], translation=t) for name, t in SAID.items()], memo, lang="en", parts=parts)
by = {p["key"][0]: p for p in parts}
size_of = lambda name: by[at[name][0]]["lines"][0][3].size
source_size = lambda name: round(memo["sizes"][at[name][0]])


def right_end(pic, patch, fill):
    """Where a patch now ends: the last column of its colour along its middle row, from its left end on."""
    y, x = (patch[1] + patch[3]) // 2, patch[0] + 3
    last = x
    while x < pic.width and (near(pic.getpixel((x, y)), fill) or x - last <= 80):
        if near(pic.getpixel((x, y)), fill):
            last = x
        x += 1
    return last + 1


# 1 ---- room enough
_, patch = at["room"]
fill = FILLS[2][0]
assert size_of("room") == source_size("room"), "a label with free room after it: its translation is written at %d, the source is %d" % (size_of("room"), source_size("room"))
end = right_end(out, patch, fill)
grew = end - patch[2]
assert grew >= 10, "the patch of the label with free room is as wide as it was (it ends at %d, as before at %d)" % (end, patch[2])
cap = (patch[2] - 9, patch[1] - 1, patch[2] + 1, patch[3] + 1)
# (moved by as much as the patch grew: to the pixel, give or take the one at its soft edge that right_end counts or does not)
same_end = [ImageChops.difference(img.crop(cap), out.crop((cap[0] + s, cap[1], cap[2] + s, cap[3]))).getbbox() is None for s in (grew - 1, grew, grew + 1)]
assert any(same_end), "the round end of the widened patch is not the source's own end, moved by %d" % grew
x, base, text, font = by[at["room"][0]]["lines"][0]
ink_from, ink_to = x, x + render._length(font, text)
assert ink_from - patch[0] >= 6 and end - ink_to >= 6 and abs((ink_from - patch[0]) - (end - ink_to)) <= 4, \
    "the translation does not stand in the middle of its widened patch: %d before it, %d after it" % (ink_from - patch[0], end - ink_to)
assert size_of("chip") == source_size("chip"), "a chip twice and a quarter as tall as its text, with free room after it: written at %d, the source is %d" % (
    size_of("chip"), source_size("chip"))
_, patch = at["fits"]
area = (patch[0] - 2, patch[1] - 2, patch[0] + 6, patch[3] + 2), (patch[2] - 6, patch[1] - 2, patch[2] + 40, patch[3] + 2)
assert all(ImageChops.difference(img.crop(a), out.crop(a)).getbbox() is None for a in area), "the patch of a label whose translation fits was changed"
print("1 OK room enough: written at the source's size (%d), the patch wider by %d with its own round end; a label that fits is left" % (size_of("room"), grew))

# 2 ---- room too small
_, patch = at["tight"]
fill = FILLS[1][0]
amount = lines[at["amount"][0]].box
end = right_end(out, patch, fill)
around = (amount[0] - 3, amount[1] - 3, amount[2] + 3, amount[3] + 3)
assert ImageChops.difference(img.crop(around), out.crop(around)).getbbox() is None, "the amount after the label is not as it was"
assert patch[2] < end <= amount[0] - 6, "the patch ended at %d, the amount begins at %d: the patch now ends at %d" % (patch[2], amount[0], end)
old = render.render_translation(img, lines, [NS(line_ids=[at["tight"][0]], translation=SAID["tight"], signs=["x"])], {}, lang="en", parts=(held := []))
assert size_of("tight") > held[0]["lines"][0][3].size, "with too little room the text is no bigger (%d) than in the patch as it stood (%d)" % (size_of("tight"), held[0]["lines"][0][3].size)
print("2 OK room too small: the patch stops %d before the amount, which is as it was; the text is written at %d (%d in the patch as it stood)" % (
    amount[0] - end, size_of("tight"), held[0]["lines"][0][3].size))

# 3 ---- no small labels
for name, colour in (("button", (60, 110, 255)), ("band", (58, 74, 208))):
    if at[name][1]:
        patch = at[name][1]
        edge = (patch[2] - 4, patch[1] - 2, patch[2] + 60, patch[3] + 2)
        assert ImageChops.difference(img.crop(edge), out.crop(edge)).getbbox() is None, "the %s was made wider" % name
assert out.getpixel((880, 325)) == img.getpixel((880, 325)) and out.getpixel((880, 290)) == img.getpixel((880, 290))
print("3 OK a button with wide margins and a band across the picture are as wide as they were")

# 4 ---- what is noted
i, patch = at["room"]
end = right_end(out, patch, FILLS[2][0])
assert memo["ends"][i] >= end - 1, "the label is noted to end at %s, its patch now ends at %d" % (memo["ends"].get(i), end)
cover = by[i]["cover"]
assert cover[0] <= patch[0] + 1 and cover[2] >= end - 1, "parts gives %r for the label, its widened patch is %d..%d" % (cover, patch[0], end)
print("4 OK the label is noted to end where its patch now ends; parts gives the widened place")

# 5 ---- what is written after it and runs back to the left
WHITE, FILL, INK = (255, 255, 255), (226, 232, 242), (30, 34, 44)
ROWS = (("在庫少", "Low stock", "3日前", "Updated 3 days ago"), ("品切れ", "Out of stock", "12日前", "Updated 12 days ago"),
        ("入荷待ち", "Awaiting arrival", "昨日", "Updated yesterday"), ("新着", "New arrival", "1時間前", "Updated 1 hour ago"))
tried = onto = 0
for size in (13, 15, 17):
    for between in (60, 90):
        white = Image.new("RGB", (900, 290), WHITE)
        bare = white.copy()
        pen = ImageDraw.Draw(bare)
        font = gdi_text.font(size, False, "ja")
        tall = round(size * 2.2)
        ends_at = 60 + max(round(font.getlength(r[0])) for r in ROWS) + 2 * size + between + max(round(font.getlength(r[2])) for r in ROWS)
        items = []
        for n, (chip, _, right, _) in enumerate(ROWS):
            top = 30 + 56 * n
            pen.rounded_rectangle((60, top, 60 + round(font.getlength(chip)) + 2 * size, top + tall), radius=6, fill=FILL)
            base = top + (tall + size) // 2 - 2
            items += [(60 + size, base, chip, font, INK), (ends_at - round(font.getlength(right)), base, right, font, INK)]
        listed = gdi_text.draw(bare, items)
        rows = [OcrLine(n, it[2], ImageChops.difference(gdi_text.draw(white, [it]), white).getbbox()) for n, it in enumerate(items)]
        said = [NS(line_ids=[n], translation=ROWS[n // 2][1 + 2 * (n % 2)]) for n in range(len(items))]
        # (The labels in one call, the texts after them in the next, onto its picture: as a line the model names
        # late is drawn onto the finished picture. Given together, the texts are written first and the labels have
        # what room is left: see test_label_groups.py)
        notes = {}
        first = render.render_translation(listed, rows, said[0::2], notes, lang="en", parts=(held := []))
        render.render_translation(listed, rows, said[1::2], notes, lang="en", parts=(later := []), onto=first)
        got = {p["key"][0]: p for p in held + later}
        for n in range(len(ROWS)):
            label, after = got[2 * n], got[2 * n + 1]
            if label["cover"][2] <= rows[2 * n].box[2] + size + 3:   # (not made wider: its translation fits at the size of its group)
                continue
            tried += 1
            begins = min(x for x, _, _, _ in after["lines"])
            assert begins >= label["cover"][2] + 2, "text of %d, %d between: %r is written from %d on, the widened patch of %r ends at %d" % (
                size, between, ROWS[n][3], begins, ROWS[n][1], label["cover"][2])
assert tried >= 12, "only %d labels were made wider: this says little then" % tried
print("5 OK what is written after a widened patch, in a later call, and runs back to the left keeps a space to it (%d widened labels, three sizes)" % tried)

# 6 ---- a little room only
tried = bigger = 0
for size in (13, 15, 17):
    for on in (10, 14, 20, 34):   # (the next chip stands this many pixels after it: 2 to 28 of them are room to be drawn into)
        for chip, said in (("入荷待ち", "Awaiting arrival"), ("品切れ", "Out of stock"), ("新着", "New arrival"), ("在庫少", "Low stock")):
            white = Image.new("RGB", (700, 120), WHITE)
            bare = white.copy()
            pen = ImageDraw.Draw(bare)
            font = gdi_text.font(size, False, "ja")
            tall = round(size * 2.2)
            x, items = 60, []
            for text in (chip, "すべて"):
                wide = round(font.getlength(text))
                pen.rounded_rectangle((x, 40, x + wide + 2 * size, 40 + tall), radius=6, fill=FILL)
                items.append((x + size, 40 + (tall + size) // 2 - 2, text, font, INK))
                x += wide + 2 * size + on
            row = gdi_text.draw(bare, items)
            chips = [OcrLine(n, it[2], ImageChops.difference(gdi_text.draw(white, [it]), white).getbbox()) for n, it in enumerate(items)]
            render.render_translation(row, chips, [NS(line_ids=[0], translation=said)], {}, lang="en", parts=(now := []))
            # (as it stood: a label the model names a sign in is set in its patch as it is, see render._render)
            render.render_translation(row, chips, [NS(line_ids=[0], translation=said, signs=["x"])], {}, lang="en", parts=(stood := []))
            new, old = (now[0]["lines"][0][3].size, len(now[0]["lines"])), (stood[0]["lines"][0][3].size, len(stood[0]["lines"]))
            tried += 1
            bigger += new[0] > old[0] and new[1] <= old[1]
            assert new[0] >= old[0] and new[1] <= old[1], "text of %d, the next chip %d on: %r is written at %d in %d line(s), in the patch as it stood at %d in %d" % (
                size, on, said, new[0], new[1], old[0], old[1])
            assert now[0]["cover"][2] <= chips[1].box[0] - size - 3, "the patch of %r now ends at %d, the next chip begins at %d" % (
                said, now[0]["cover"][2], chips[1].box[0] - size)
assert bigger >= 6, "of %d chips with a little room after them only %d are written bigger than in the patch as it stood" % (tried, bigger)
print("6 OK with only a little room after it a label is written no smaller and in no more lines than in the patch as it stood (%d chips, %d of them bigger)" % (tried, bigger))

# 7 ---- the margins give, but not all of them
tried, least = 0, 99
for size in (13, 15, 17):
    for on in (30, 44, 60, 80, 110, 150) + tuple(range(96, 216, 6)):
        # (the last two: a line that ends with a full stop, which is let stand out over the end of the room a line has,
        # see render.wrap. Of a label's room that is the margin: "不需要安装，删掉文件夹就算卸载。" from one end of
        # its patch to the other, seen on a made-up page 2026-12-05)
        for chip, said, into in (("入荷待ち", "Awaiting the next arrival", "en"), ("品切れ", "Out of stock for now", "en"), ("新着", "New arrivals this week", "en"),
                                 ("Open file", "不需要安装，删掉文件夹就算卸载。", "zh"), ("Open", "打开这个文件夹里的文件。", "zh")):
            white = Image.new("RGB", (700, 120), WHITE)
            bare = white.copy()
            pen = ImageDraw.Draw(bare)
            font = gdi_text.font(size, False, "ja" if into == "en" else "latin")
            tall = round(size * 2.2)
            x, items = 60, []
            for text in (chip, "すべて" if into == "en" else "All"):
                wide = round(font.getlength(text))
                pen.rounded_rectangle((x, 40, x + wide + 2 * size, 40 + tall), radius=6, fill=FILL)
                items.append((x + size, 40 + (tall + size) // 2 - 2, text, font, INK))
                x += wide + 2 * size + on
            row = gdi_text.draw(bare, items)
            chips = [OcrLine(n, it[2], ImageChops.difference(gdi_text.draw(white, [it]), white).getbbox()) for n, it in enumerate(items)]
            render.render_translation(row, chips, [NS(line_ids=[0], translation=said)], {}, lang=into, parts=(now := []))
            ends = now[0]["cover"][2]
            if ends <= chips[0].box[2] + size + 3 or len(now[0]["lines"]) > 1:   # (not drawn wider, or in two lines: another matter)
                continue
            x0, _, text, face = now[0]["lines"][0]
            blank = render._ends_blank(face, text)
            before, after = x0 + blank[0] - 60, ends - (x0 + render._length(face, text) - blank[1])
            tried += 1
            least = min(least, before, after)
            assert min(before, after) >= round(0.4 * size) - 2, "text of %d, the next chip %d on: %r at %d stands %d after the beginning of its patch and %d before its end" % (
                size, on, said, face.size, before, after)
assert tried >= 30, "only %d widened labels were looked at" % tried
print("7 OK the margins of a widened label give, but not all of them: %d pixels at the least before and after the text (%d labels)" % (least, tried))
print("ALL OK")
