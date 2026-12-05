"""A line the model names that stands on a small patch of colour is set on its text, not on the patch.

Where no language pack is installed the model lists the lines itself, each about where it stands, and the program
sets each on the ink that is there (ocr_win.settle). The ink of a picture is what is not its ground, and the
ground is worked out coarsely. A small tag on a patch of colour (a state in a table: "부족" on pale orange) is all
ink to that, when the patch is far enough from the ground about it: pale orange on a row of a table is 40 away in
its blue, and 36 is ink; pale green, pink and blue are 27 to 30 away and are ground. So the orange tag's line was
set on all of the patch, 52 pixels wide where its text is 29: covered as a block of that width, the round ends of
the patch came back square. (Seen 2026-12-04 on a table made to try the program on; the green, the pink and the
blue tag of the same column were as they should be.)

Now, where what is called ink fills the place the model names, the line is set on what stands out from the colour
there is most of in that place: the text on its patch.

1. tags on patches of several colours, on a white row and on a tinted one: each line is set on its text
2. drawn as the program draws what the model names: the ends of every patch are as they were, to the pixel
3. lines on the ground itself, and on a band that runs across the picture, are set as before

No request and no OCR: the page is drawn by Windows itself, and the lines are named as a model names them."""
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import gdi_text
import ocr_win
import render

WHITE, ROW, INK = (255, 255, 255), (251, 252, 254), (31, 35, 40)
# (the patch, the text on it: as on the page it was seen on, and two stronger ones)
TAGS = [("정상", (225, 246, 234), (22, 122, 72)), ("부족", (255, 241, 214), (178, 94, 0)), ("품절", (255, 225, 228), (200, 40, 60)),
        ("입고 예정", (224, 235, 255), (40, 90, 200)), ("보류", (255, 232, 180), (150, 80, 0)), ("확인", (210, 240, 220), (20, 110, 60))]


def page():
    """-> (the picture, [(the tag's text, where its text stands, its patch)], other lines: [(text, where)])"""
    bare = Image.new("RGB", (700, 80 + 50 * len(TAGS)), WHITE)
    pen = ImageDraw.Draw(bare)
    font, body = gdi_text.font(15, True, "ko"), gdi_text.font(17, False, "ko")
    items, tags, others = [], [], []
    for n, (text, fill, ink) in enumerate(TAGS):
        y = 40 + 50 * n
        if n % 2:
            pen.rectangle((0, y, 700, y + 49), fill=ROW)
        wide = round(font.getlength(text))
        patch = (300, y + 12, 300 + wide + 22, y + 38)
        pen.rounded_rectangle(patch, radius=13, fill=fill)
        items.append((311, y + 30, text, font, ink))
        items.append((40, y + 31, "무선 마우스 M%d" % n, body, INK))
        tags.append((text, patch))
    img = gdi_text.draw(bare, items)
    found = []
    for (text, patch), item in zip(tags, items[0::2]):
        only = gdi_text.draw(bare, [item])
        found.append((text, ImageChops.difference(only, bare).getbbox(), patch))
    for item in items[1::2]:
        others.append((item[2], ImageChops.difference(gdi_text.draw(bare, [item]), bare).getbbox()))
    return img, found, others


def named(box, by=3):
    """About where a line stands, as a model says it: a few pixels out on every side."""
    return (box[0] - by, box[1] - by, box[2] + by, box[3] + by)


img, tags, others = page()

# 1 ---- each line on its text
taken = ocr_win.missed_lines(img, [], [NS(lines=[(named(box), text)], translation="x", align=None) for text, box, _ in tags])
assert len(taken) == len(tags), "of %d tags named, %d were taken" % (len(tags), len(taken))
wrong = []
for (text, box, patch), (new, _, _) in zip(tags, taken):
    got = new[0].box
    if abs(got[0] - box[0]) > 2 or abs(got[2] - box[2]) > 2:
        wrong.append("%r: its text stands at %d..%d, its patch at %d..%d, the line is set at %d..%d" % (text, box[0], box[2], patch[0], patch[2], got[0], got[2]))
assert not wrong, "a line named on a patch of colour is not set on its text:\n  " + "\n  ".join(wrong)
print("1 OK %d tags on patches of colour, on a white row and a tinted one: each line is set on its text" % len(tags))

# 2 ---- drawn: the ends of the patches are as they were
lines = [l for new, _, _ in taken for l in new]
said = ["In stock", "Low", "Sold out", "Arriving", "On hold", "Checked"]
out = render.render_translation(img, lines, [NS(line_ids=[l.id], translation=t) for l, t in zip(lines, said)], {}, lang="en", parts=[])
broken = []
for (text, box, patch), t in zip(tags, said):
    x0, y0, x1, y1 = patch
    first, last = (x0 - 3, y0 - 2, x0 + 5, y1 + 3), (x1 - 4, y0 - 2, x1 + 4, y1 + 3)
    if ImageChops.difference(img.crop(first), out.crop(first)).getbbox() is not None:
        broken.append("%r (%s): the end its patch begins with, %r" % (text, t, first))
    # (the end it ends with is where it was, or further on: the patch of a longer translation is drawn wider, see test_label_grows.py)
    if not any(ImageChops.difference(img.crop(last), out.crop((last[0] + by, last[1], last[2] + by, last[3]))).getbbox() is None for by in range(0, 90)):
        broken.append("%r (%s): the round end its patch ends with is nowhere after %d" % (text, t, x1 - 4))
assert not broken, "the round ends of a patch are not as they were:\n  " + "\n  ".join(broken)
print("2 OK drawn as what a model names is drawn: the ends of every patch are round as they were")

# 3 ---- on the ground, and on a band across the picture: as before
plain = ocr_win.missed_lines(img, [], [NS(lines=[(named(box), text)], translation="x", align=None) for text, box in others])
assert len(plain) == len(others) and all(abs(new[0].box[0] - box[0]) <= 2 and abs(new[0].box[2] - box[2]) <= 2 for (text, box), (new, _, _) in zip(others, plain)), \
    "lines on the ground itself: %r" % [(new[0].box, box) for (text, box), (new, _, _) in zip(others, plain)][:3]
bare = Image.new("RGB", (700, 200), WHITE)
ImageDraw.Draw(bare).rectangle((0, 60, 700, 120), fill=(40, 52, 80))
item = (60, 98, "이번 주 주문 현황", gdi_text.font(20, True, "ko"), (236, 240, 248))
band = gdi_text.draw(bare, [item])
box = ImageChops.difference(band, bare).getbbox()
got = ocr_win.missed_lines(band, [], [NS(lines=[(named(box), item[2])], translation="x", align=None)])
assert len(got) == 1 and abs(got[0][0][0].box[0] - box[0]) <= 2 and abs(got[0][0][0].box[2] - box[2]) <= 2, "a line on a band across the picture: %r, its text at %r" % (got and got[0][0][0].box, box)
print("3 OK lines on the ground itself and on a band across the picture are set as before")
print("ALL OK")
