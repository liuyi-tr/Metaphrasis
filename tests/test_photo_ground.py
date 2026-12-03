"""Text on a ground that is not of one colour: a photograph of a screen.

The user selected a photograph of a laptop's start-up alert, shown in an image viewer (2026-12-03): white text on
a black that is nowhere the same black (noise, a reflection), the lines a degree or two off the level. Of what came
back he said: "it has bars, and it is slanted; laid out as the original, should the places not be the same?"

1. Three lines that begin at one place ("Press F1 ...", "Press F2 ...", "Press F5 ...") came back each set about
   its own middle: begun at 97, 107 and 130 where the sources began at 26 and 27. Whether a single line is centred
   is told from the empty room of its ground's colour before it and after it. On such a ground there is none: the
   room ends at the cover itself on both sides, 4 px from the text, and "as much before it as after it" held of
   no room at all. A line with no room about it begins where it began.
2. A label in a button that lies on such a ground has room of the button's colour about it, and stays in the
   middle of the button.

No request and no OCR: the lines are given as the OCR gives them, with boxes that hug the text drawn here."""
import random
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import gdi_text
import render
from ocr_win import OcrLine

PALE = (236, 236, 236)


class F:
    def __init__(self, size, weight=400, face="Consolas"):
        self.size = size
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)


def ground(size, seed=7, dark=34, by=22):
    """A dark ground with noise in it, as a photograph of a screen has: no two pixels next to each other alike."""
    rng = random.Random(seed)
    img = Image.new("RGB", size)
    img.putdata([(v, v, min(255, v + 3)) for v in (dark + rng.randint(-by, by) for _ in range(size[0] * size[1]))])
    return img


def box_of(x, base, text, font):
    """Where the ink of a text stands that is put at x on this baseline (found on a plain ground)."""
    plain = Image.new("RGB", (x + 1200, base + 60), (0, 0, 0))
    return ImageChops.difference(gdi_text.draw(plain, [(x, base, text, font, PALE)]), plain).getbbox()


def begins(img, lines, said):
    """{line id: (where its translation begins, the middle of its length)} for each line translated by itself."""
    parts = []
    render.render_translation(img, lines, [NS(line_ids=[i], translation=t) for i, t in said.items()], {}, lang="zh", parts=parts)
    return {part["key"][0]: (part["lines"][0][0], part["lines"][0][0] + render._length(part["lines"][0][3], part["lines"][0][2]) / 2) for part in parts}


# 1 ---- three lines that begin at one place, on a ground with noise: each translation begins where its source began
SOURCES = ["Press F1 key to retry boot.", "Press F2 key for setup utility.", "Press F5 key to run onboard diagnostics."]
SAID = ["按 F1 键重试启动。", "按 F2 键进入设置程序。", "按 F5 键运行板载诊断程序。"]
font = F(28)      # (text this big has a cover that stands 4 px off it, and 4 px was room enough to be "centred")
img = gdi_text.draw(ground((900, 300)), [(40, 80 + 40 * i, text, font, PALE) for i, text in enumerate(SOURCES)])
lines = [OcrLine(i, text, box_of(40, 80 + 40 * i, text, font)) for i, text in enumerate(SOURCES)]
got = begins(img, lines, dict(enumerate(SAID)))
wrong = ["%r begins at %.0f, its source at %d" % (SAID[i], got[i][0], lines[i].box[0]) for i in range(3) if abs(got[i][0] - lines[i].box[0]) > 5]
assert not wrong, "lines that begin at one place, on a ground that is not of one colour, do not begin where they began: " + "; ".join(wrong)
print("1 OK three lines that begin at one place on a ground with noise: each translation begins where its source began")

# 2 ---- a label in a button on such a ground: about the middle of the button, as before
img = ground((900, 300))
ImageDraw.Draw(img).rounded_rectangle((60, 100, 320, 150), 6, fill=(26, 115, 232))
label = F(18, 700, "Segoe UI")
wide = box_of(0, 60, "Save changes", label)[2]
x = 190 - wide // 2
img = gdi_text.draw(img, [(x, 132, "Save changes", label, (255, 255, 255))])
lines = [OcrLine(0, "Save changes", box_of(x, 132, "Save changes", label))]
got = begins(img, lines, {0: "保存"})
assert abs(got[0][1] - 190) <= 3, "a label in a button on a ground with noise is set about %.1f, the middle of the button is 190 (it begins at %.1f)" % (got[0][1], got[0][0])
print("2 OK a label in a button that lies on such a ground stays in the middle of the button")
print("OK")
