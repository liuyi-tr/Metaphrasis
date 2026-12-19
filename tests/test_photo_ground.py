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
3. Text that is not level. The photograph was taken a degree off, and the OCR's box of a line holds the whole run
   of its slant: 26 px high for text of 17. The size was measured from that, 25 px where the lines stand 23 apart,
   and the translations lay one over the other. The OCR tells how far the text of a picture runs off the level
   (OcrLine.slant), and the size is measured as of the line when it is level.
5. The ground under the text. The source was covered with one flat colour: on a screenshot that is the ground
   itself, on a photograph it is a bar (and a pale one: the colour was taken close to the text, where its glow
   is). A better cover would still be a cover (the user: "to cover it is to hide behind a leaf; it does not
   solve the problem"). On a ground that is not of one colour the strokes of the text are taken out and nothing
   else is touched: what stood between and around the letters stands there still.
6. A page of one colour that was saved as a JPEG, sharpened as phones and sites do it, is still a page of one
   colour: every letter has a rim and a ripple round it, some pixels wide, and that is all. Taking the strokes
   out of such a page (5.) left the rims standing, a faint print of every word, where painting the place over had
   left nothing (measured by the other conversation on its yardstick, 2026-12-03: of 443 such lines 209 showed a
   patch, 5 before). Whether a ground is of one colour is told from the pixels the ground's colour is taken
   from: most of them near that colour, and it is.
4. That slant is told from the words of the lines, when line after line runs off the level the same way. Not from
   what the engine says the text is turned by: of a straight screenshot it often says a few degrees
   (ocr_win._lines_from), and of this photograph it said none.

No request and no OCR: the lines are given as the OCR gives them, with boxes that hug the text drawn here."""
import math
import random
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops, ImageDraw, ImageFilter
import gdi_text
import ocr_win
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
parts = []
render.render_translation(img, lines, [NS(line_ids=[0], translation="保存", align="center")], {}, lang="zh", parts=parts)
got = {0: (parts[0]["lines"][0][0], parts[0]["lines"][0][0] + render._length(parts[0]["lines"][0][3], parts[0]["lines"][0][2]) / 2)}
assert abs(got[0][1] - 190) <= 3, "a label in a button on a ground with noise is set about %.1f, the middle of the button is 190 (it begins at %.1f)" % (got[0][1], got[0][0])
print("2 OK a label in a button that lies on such a ground, said to be centred, stays in the middle of the button")

# 3 ---- text that is not level: the size is that of the text, not of the box that holds its slant
DARK, DEGREES = (30, 30, 34), 2.0
font = F(22)


def tilted(size, items, degrees):
    """(the picture, the lines as the OCR gives them): text drawn level, the whole turned clockwise by so much."""
    turn = lambda im: im.rotate(-degrees, resample=Image.BICUBIC, fillcolor=DARK) if degrees else im
    img = turn(gdi_text.draw(Image.new("RGB", size, DARK), [(x, base, text, font, PALE) for x, base, text in items]))
    lines = []
    for i, (x, base, text) in enumerate(items):
        alone = turn(gdi_text.draw(Image.new("RGB", size, DARK), [(x, base, text, font, PALE)]))
        box = ImageChops.difference(alone, Image.new("RGB", size, DARK)).point(lambda v: 255 if v > 60 else 0).getbbox()
        lines.append(OcrLine(i, text, box, slant=math.tan(math.radians(degrees)) if degrees else 0.0))
    return img, lines


def sizes_and_rows(img, lines):
    parts = []
    render.render_translation(img, lines, [NS(line_ids=[i], translation=t) for i, t in enumerate(SAID)], {}, lang="zh", parts=parts)
    return [part["lines"][0][3].size for part in parts], [part["lines"][0][1] for part in parts]


items = [(60, 120 + 30 * i, text) for i, text in enumerate(SOURCES)]
level_img, level_lines = tilted((900, 320), items, 0)
level_sizes, _ = sizes_and_rows(level_img, level_lines)
img, lines = tilted((900, 320), items, DEGREES)
assert all((l.box[3] - l.box[1]) - (k.box[3] - k.box[1]) >= 5 for l, k in zip(lines, level_lines)), "(the boxes do not hold a slant: nothing is checked) %r, level %r" % (
    [l.box for l in lines], [k.box for k in level_lines])
sizes, rows = sizes_and_rows(img, lines)
assert all(abs(a - b) <= 2 for a, b in zip(sizes, level_sizes)), "text that is %.1f degrees off the level is written in sizes %r; the same text when it is level in %r" % (
    DEGREES, sizes, level_sizes)
assert all(b - a >= max(sizes) for a, b in zip(rows, rows[1:])), "the lines lie one over the other: written in %r px on baselines %r" % (sizes, [round(r, 1) for r in rows])
print("3 OK text a degree off the level is written as big as when it is level (%r), and no line lies over the next" % (sizes,))

# 4 ---- the slant is told only when the words of the lines show it
def words(left, top, slope, widths=(70, 30, 44, 26, 62, 58, 80), height=20):
    """The boxes of the words of one line that runs off the level by `slope` (some words a little higher or deeper, as words are)."""
    boxes, x = [], left
    for n, w in enumerate(widths):
        y = top + slope * (x - left) + (1, 0, 2, 0, 1, 0, 2)[n % 7]
        boxes.append((round(x), round(y), round(x + w), round(y + height + (0, 3, 0, 4, 0, 0, 3)[n % 7])))
        x += w + 14
    return boxes


off = math.tan(math.radians(1.2))
seen = ocr_win._slant([words(40, 60 + 30 * k, off) for k in range(3)])
assert abs(seen - off) <= 0.006, "three lines that run 1.2 degrees off the level: the slant is told as %.4f, it is %.4f" % (seen, off)
seen = ocr_win._slant([words(40, 60 + 30 * k, -off) for k in range(3)])
assert abs(seen + off) <= 0.006, "three lines that run 1.2 degrees off the level, upwards: the slant is told as %.4f, it is %.4f" % (seen, -off)
assert ocr_win._slant([words(40, 60 + 30 * k, 0.0) for k in range(3)]) == 0.0, "level text is told as slanted"
assert ocr_win._slant([words(40, 60 + 30 * k, 0.003) for k in range(3)]) == 0.0, "text a sixth of a degree off the level is told as slanted"
assert ocr_win._slant([words(40, 60, off, widths=(70, 30))]) == 0.0, "two words are told as a slant"
assert ocr_win._slant([words(40, 60, off, widths=(70, 30, 44))]) == 0.0, "one line of three words is enough to tell a slant"
assert ocr_win._slant([words(40, 60, off), words(40, 90, -off), words(40, 120, 0.0), words(40, 150, -off)]) == 0.0, "lines that run off the level each another way are told as one slant"
print("4 OK the slant of the text is told when line after line shows it; not of level text, of too little text, or of lines that do not agree")

# 5 ---- the ground under the text is left as it is: no bar where the source stood
def photo(size, seed=11):
    """A ground as a photograph of a dark screen has it: darker at one side than at the other, a pale patch where
    something is mirrored in it, and grain all over."""
    rng = random.Random(seed)
    w, h = size
    data = []
    for y in range(h):
        for x in range(w):
            v = 24 + 62 * x / w + 12 * y / h + 36 * math.exp(-(((x - 0.72 * w) / (0.16 * w)) ** 2 + ((y - 0.5 * h) / (0.45 * h)) ** 2)) + rng.randint(-8, 8)
            data.append((int(v), int(v), int(v) + 3))
    img = Image.new("RGB", size)
    img.putdata(data)
    return img


bare = photo((900, 300))
font = F(26)
img = gdi_text.draw(bare, [(40, 90 + 40 * i, text, font, PALE) for i, text in enumerate(SOURCES)])
lines = [OcrLine(i, text, box_of(40, 90 + 40 * i, text, font)) for i, text in enumerate(SOURCES)]
out = render.render_translation(img, lines, [NS(line_ids=[i], translation=t) for i, t in enumerate(SAID)], {}, lang="zh")
written = out.convert("L").point(lambda v: 255 if v > 165 else 0).filter(ImageFilter.MaxFilter(5))     # (the translation, and a little round it)
for line in lines:
    x0, y0, x1, y1 = line.box
    area = (x0 - 3, y0 - 3, x1 + 3, y1 + 3)
    off = ImageChops.difference(out.crop(area), bare.crop(area)).convert("L")
    values = [v for v, new in zip(off.getdata(), written.crop(area).getdata()) if not new]
    values.sort()
    mean, worst = sum(values) / len(values), values[len(values) * 99 // 100]
    assert mean <= 5 and worst <= 30, "where %r stood the ground is not the ground any more: away from the translation's own letters it differs from the bare ground by %.1f on average (5 is let pass) and by %d at the 99th of a hundred (30 is let pass)" % (
        line.text, mean, worst)
print("5 OK on a ground that is not of one colour the strokes of the source are taken out and the ground is left: no bar")

# 6 ---- one colour, saved as a sharpened JPEG: the place of the text comes out as clean as painting it over leaves it
import io


def saved(img):
    """The picture as a phone or a site would have saved it: sharpened, then a JPEG."""
    held = io.BytesIO()
    img.filter(ImageFilter.UnsharpMask(2, 80, 0)).save(held, "JPEG", quality=70)
    return Image.open(held).convert("RGB")


PAGE, DARK_INK = (250, 250, 248), (34, 34, 38)
words = ["Weekend market opens at nine", "Your order has shipped", "Read the rules first", "Posted three days ago by the editor",
         "Search results for travel", "Limited offer"]
plain, PITCH = F(14, 400, "Segoe UI"), 22            # (small text in close lines: the rims of one line reach the next)
bare = saved(Image.new("RGB", (900, 300), PAGE))
img = saved(gdi_text.draw(Image.new("RGB", (900, 300), PAGE), [(60, 60 + PITCH * i, text, plain, DARK_INK) for i, text in enumerate(words)]))
lines = []
for i, text in enumerate(words):
    alone = gdi_text.draw(Image.new("RGB", (900, 300), PAGE), [(60, 60 + PITCH * i, text, plain, DARK_INK)])
    lines.append(OcrLine(i, text, ImageChops.difference(alone, Image.new("RGB", (900, 300), PAGE)).getbbox()))
out = render.render_translation(img, lines, [NS(line_ids=[i], translation="好") for i in range(len(words))], {}, lang="zh")
written = out.convert("L").point(lambda v: 255 if v < 150 else 0).filter(ImageFilter.MaxFilter(7))     # (the translation and a little round it)
shown = []
for line in lines:
    x0, y0, x1, y1 = line.box
    area = (x0 + 40, y0 - 2, x1 + 2, y1 + 2)                 # (the translation, one character, stands at the line's beginning)
    off = ImageChops.difference(out.crop(area), bare.crop(area)).convert("L")
    values = [v for v, new in zip(off.getdata(), written.crop(area).getdata()) if not new]
    # (painted over with the page's colour, no pixel of the place is more than 4 off the bare page, saved the same way)
    if max(values) > 8:
        shown.append("%r: the worst pixel of its place is %d off the bare page, %d pixels are more than 6 off" % (line.text, max(values), sum(1 for v in values if v > 6)))
assert not shown, "on a page of one colour that was saved as a JPEG, the text leaves a print where it stood: " + "; ".join(shown)
print("6 OK a page of one colour saved as a sharpened JPEG: no print of the text is left where it stood")
print("OK")
