"""Looking for small shapes that a block's cover cuts in two takes no longer on a photograph than on a plain page.

Before a block of the translation is drawn, the surroundings of its cover are searched for small shapes that the
cover would cut in two (the frame of a tag at the end of a line): those are covered whole. On a background that is
not one colour (a gradient, a photograph, a frame of a video) nearly every pixel round the cover differs from the
colour taken for the background, all of it counts as one shape, and the search walked through all of it, pixel by
pixel, to find that it runs on to the edge and is no small shape. That took fifty times as long as on a plain page,
for every block, for nothing: a tenth to nearly half a second each, during which the typing stood still.

What it finds is to stay what it was: the end of a tag's frame on a plain page is found; a rule that runs on is not;
and on a background that is not one colour nothing is found, as before."""
from _app import APP

import random
import time

from PIL import Image, ImageDraw, ImageFilter

import gdi_text
import render

random.seed(7)
W, H = 1400, 900
font = gdi_text.font(22, False, "latin")
LINE = "Notes open twice as fast, even in very large notebooks and on older machines."


def plain():
    return Image.new("RGB", (W, H), (250, 250, 250))


def gradient():
    across = Image.linear_gradient("L").rotate(90).resize((W, H))
    down = Image.linear_gradient("L").resize((W, H))
    return Image.merge("RGB", (across.point(lambda v: 40 + v * 180 // 255), down.point(lambda v: 60 + v * 150 // 255), across.point(lambda v: 200 - v * 120 // 255)))


def photo():
    small = Image.new("RGB", (W // 8, H // 8))
    small.putdata([(random.randrange(256), random.randrange(256), random.randrange(256)) for _ in range(small.width * small.height)])
    return small.resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(3))


def with_text(page):
    ink = (255, 255, 255) if page.getpixel((5, 5))[0] < 200 else (20, 20, 20)
    return gdi_text.draw(page, [(100, 100 + 60 * k, LINE, font, ink) for k in range(12)])


COVERS = {"one line": ((100, 80, 1000, 110), 22), "a paragraph of five lines": ((100, 80, 1000, 350), 22), "a heading": ((100, 80, 1200, 160), 60)}


def best(page, cover, size, times=3):
    """The search for one block: the fastest of a few goes, in milliseconds, and what it found."""
    bg = page.getpixel((cover[0] + 3, cover[1] + 1))
    took, found = [], None
    for _ in range(times):
        began = time.perf_counter()
        found = render._cut_shapes(page, cover, bg, size)
        took.append((time.perf_counter() - began) * 1000)
    return min(took), found


# 1 ---- on a gradient and on a photograph the search takes about as long as on a plain page, and finds nothing
pages = {"a plain page": with_text(plain()), "a gradient": with_text(gradient()), "a photograph": with_text(photo())}
slow = []
for what, (cover, size) in COVERS.items():
    usual, found = best(pages["a plain page"], cover, size)
    assert found == [], (what, found)
    for name in ("a gradient", "a photograph"):
        took, found = best(pages[name], cover, size)
        assert found == [], (name, what, found)
        if took > 5 * usual + 20:  # (five times as long and a fiftieth of a second more are let pass: computers differ)
            slow.append("%s, %s: %.0f ms (on a plain page: %.0f ms)" % (name, what, took, usual))
assert not slow, "the search for small shapes round a block takes far longer on a background that is not one colour: " + "; ".join(slow)
print("1 OK on a gradient and on a photograph the search takes about as long as on a plain page")

# 2 ---- what it finds stays what it was: the end of a tag's frame that the cover cuts off is found, on a plain page
page = Image.new("RGB", (700, 120), (255, 255, 255))
ImageDraw.Draw(page).rounded_rectangle((400, 40, 462, 72), radius=9, outline=(150, 150, 150))
page = gdi_text.draw(page, [(40, 62, "Restart the program to finish", font, (20, 20, 20)), (410, 62, "Beta", font, (20, 20, 20))])
cover = (36, 38, 455, 74)  # the line with the tag's word, and all of the frame but its right end, which would be left standing
found = render._cut_shapes(page, cover, (255, 255, 255), 22)
assert len(found) == 1 and found[0][0] >= 455 and found[0][2] >= 462 and found[0][1] <= 50 and found[0][3] >= 62, found
print("2 OK the end of a frame that the cover cuts off is found, as before")

# 3 ---- a rule that runs on under the block is no small shape, on a plain page; and the same frame on a gradient is not found (it never was)
page = Image.new("RGB", (700, 120), (255, 255, 255))
ImageDraw.Draw(page).line((0, 60, 700, 60), fill=(150, 150, 150), width=2)
assert render._cut_shapes(page, (36, 38, 470, 74), (255, 255, 255), 22) == []
page = gradient().crop((0, 0, 700, 120))
ImageDraw.Draw(page).rounded_rectangle((400, 40, 462, 72), radius=9, outline=(250, 250, 250))
assert render._cut_shapes(page, (36, 38, 455, 74), page.getpixel((39, 39)), 22) == []
print("3 OK what runs on is left alone, and on a background that is not one colour nothing is found, as before")
print("ALL OK")
