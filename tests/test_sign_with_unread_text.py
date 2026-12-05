"""A small sign the OCR read as a stretch of its own, and text between it and the line it stands by that the OCR did
not read at all: the count after an eye, "◉ 5,2 mil", read as "@" and "mil". The model sees the picture and gives
the block of both "5,2 千". The sign is the picture's and stays (render._end_sign); the text of the line was taken
to begin where the OCR's next word does, so only "mil" was covered, the "5,2" the OCR did not read was left standing,
and the translation, written from where "mil" began, said it again beside it: "◉ 5,2 5,2 千" (the product page of
the trial of 2026-12-04 afternoon; before the sign was kept, the whole stretch was covered, the eye with it).

What stands between the sign and the line's first word is the line's text: the line begins where its ink does after
the sign, and so does the cover. The same at the other end: "Reply 12 ♡" read as "Reply" and "@".

1. the sign before the text, named by the model and by its ink alone: the count is covered, the translation begins
   where the count began, the sign stays
2. the sign after the text, likewise: the count is covered, the sign stays (where it was, or carried along)
3. a sign right by the line's first word, nothing between: the line begins where that word does, as before

No request is made: the OCR's lines are made here as it gave them."""
from types import SimpleNamespace as NS
from _app import APP  # noqa: F401
from PIL import Image, ImageChops, ImageDraw
import gdi_text
import render
from ocr_win import OcrLine

WHITE, GREY = (255, 255, 255), (96, 90, 80)
Z = 4
SIZE = 14


def eye(pen, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    pen.ellipse((x0 + w * .05, y0 + h * .22, x1 - w * .05, y1 - h * .22), outline=GREY, width=Z * 2)
    pen.ellipse((x0 + w * .36, y0 + h * .36, x1 - w * .36, y1 - h * .36), fill=GREY)


def ink_of(img):
    return ImageChops.difference(img, Image.new("RGB", img.size, WHITE)).point(lambda v: 255 if v > 60 else 0).getbbox()


def scene(order, gap=7):
    """The row drawn as order says, ("sign" | text, ...), and the box of each part's ink. -> (picture, [(part, ink box)])"""
    font = gdi_text.font(SIZE, False, "latin")
    width, height = 360, 40
    base = 26
    px = round(SIZE * 1.4)
    x, at = 20, []
    for part in order:
        if part == "sign":
            box = (x, round(base - 0.36 * SIZE - px / 2), x + px, round(base - 0.36 * SIZE + px / 2))
            at.append((part, box, None))
            x = box[2] + gap
        else:
            at.append((part, None, x))
            x += round(font.getlength(part)) + gap
    big = Image.new("RGB", (width * Z, height * Z), WHITE)
    pen = ImageDraw.Draw(big)
    for part, box, _ in at:
        if part == "sign":
            eye(pen, tuple(v * Z for v in box))
    img = gdi_text.draw(big.resize((width, height), Image.LANCZOS), [(tx, base, part, font, GREY) for part, _, tx in at if part != "sign"])
    boxes = []
    for i, (part, box, tx) in enumerate(at):
        alone = Image.new("RGB", (width * Z, height * Z), WHITE)
        if part == "sign":
            eye(ImageDraw.Draw(alone), tuple(v * Z for v in box))
            alone = alone.resize((width, height), Image.LANCZOS)
        else:
            alone = gdi_text.draw(alone.resize((width, height), Image.LANCZOS), [(tx, base, part, font, GREY)])
        boxes.append((part, ink_of(alone)))
    return img, boxes


def read_as(boxes, read):
    """The OCR's lines: each part in read becomes a stretch of its own, as read[part] says it (the others are not read)."""
    lines = []
    for part, ink in boxes:
        if part in read:
            box = (ink[0] - 1, ink[1] - 1, ink[2] + 1, ink[3] + 1)
            lines.append(OcrLine(len(lines), read[part], box, words=((read[part], box),)))
    for a, b in zip(lines, lines[1:]):
        a.before, b.after = b.id, a.id
    return lines


def laid(img, lines, translation, signs):
    parts = []
    out = render.render_translation(img, lines, [NS(line_ids=[l.id for l in lines], translation=translation, align="left", signs=signs)],
                                    {}, lang="zh", parts=parts)
    return out, parts


def sign_stays(img, out, box):
    """The sign is in the finished picture, where it was or carried along its row."""
    x0, y0, x1, y1 = box
    template = img.crop(box)
    for dx in range(-120, 121):
        for dy in (-1, 0, 1):
            if x0 + dx < 0 or x1 + dx > out.width:
                continue
            off = ImageChops.difference(out.crop((x0 + dx, y0 + dy, x1 + dx, y1 + dy)), template)
            if off.point(lambda v: 255 if v > 24 else 0).getbbox() is None:
                return True
    return False


wrong = []
# 1 ---- the sign before: "◉ 5,2 mil", the OCR read "@" and "mil"
img, boxes = scene(["sign", "5,2", "mil"])
ink = dict(boxes)
for signs in (["@"], None):
    lines = read_as(boxes, {"sign": "@", "mil": "mil"})
    out, parts = laid(img, lines, "5,2 千", signs)
    how = "named" if signs else "by its ink"
    if not parts:
        wrong.append("1 (%s): nothing was drawn" % how)
        continue
    cover = parts[0]["cover"]
    start = min(x for x, _, _, _ in parts[0]["lines"])
    if not sign_stays(img, out, ink["sign"]):
        wrong.append("1 (%s): the sign is gone" % how)
    if cover[0] > ink["5,2"][0] + 1:
        wrong.append("1 (%s): the count the OCR did not read is left standing (covered from %d, it begins at %d)" % (how, cover[0], ink["5,2"][0]))
    if abs(start - ink["5,2"][0]) > 3:
        wrong.append("1 (%s): the translation begins at %.0f, the text began at %d" % (how, start, ink["5,2"][0]))
print("1 checked: the sign before, a count between it and the word the OCR read")

# 2 ---- the sign after: "Reply 12 ◉", the OCR read "Reply" and "@"
img, boxes = scene(["Reply", "12", "sign"])
ink = dict(boxes)
for signs in (["@"], None):
    lines = read_as(boxes, {"Reply": "Reply", "sign": "@"})
    out, parts = laid(img, lines, "回复 12", signs)
    how = "named" if signs else "by its ink"
    if not parts:
        wrong.append("2 (%s): nothing was drawn" % how)
        continue
    cover = parts[0]["cover"]
    if not sign_stays(img, out, ink["sign"]):
        wrong.append("2 (%s): the sign is gone" % how)
    if cover[2] < ink["12"][2] - 1:
        wrong.append("2 (%s): the count the OCR did not read is left standing (covered to %d, it ends at %d)" % (how, cover[2], ink["12"][2]))
print("2 checked: the sign after, a count between the word the OCR read and it")

# 3 ---- nothing between: "◉ mil" read as "@" and "mil" begins where "mil" does
img, boxes = scene(["sign", "mil"])
ink = dict(boxes)
for signs in (["@"], None):
    lines = read_as(boxes, {"sign": "@", "mil": "mil"})
    out, parts = laid(img, lines, "千", signs)
    how = "named" if signs else "by its ink"
    start = min(x for x, _, _, _ in parts[0]["lines"]) if parts else None
    if start is None or abs(start - ink["mil"][0]) > 3 or not sign_stays(img, out, ink["sign"]):
        wrong.append("3 (%s): begins at %s, the text began at %d; the sign %s" % (how, start, ink["mil"][0], "stays" if sign_stays(img, out, ink["sign"]) else "is gone"))
print("3 checked: a sign right by the word")

# 4 ---- the model gives the block without the count ("千", "回复"): what the OCR did not read is not the
# translation's, and stays as the picture has it (covered, it was lost: "◉ 千")
for order, read, translation, count in ((["sign", "5,2", "mil"], {"sign": "@", "mil": "mil"}, "千", "5,2"),
                                        (["Reply", "12", "sign"], {"Reply": "Reply", "sign": "@"}, "回复", "12")):
    img, boxes = scene(order)
    ink = dict(boxes)
    for signs in (["@"], None):
        lines = read_as(boxes, read)
        out, parts = laid(img, lines, translation, signs)
        how = "named" if signs else "by its ink"
        kept = out.crop(ink[count]) == img.crop(ink[count])
        if not kept:
            wrong.append("4 %r (%s): the count the translation does not say is covered" % (translation, how))
        if parts and order[0] == "sign":
            word = order[2]
            start = min(x for x, _, _, _ in parts[0]["lines"])
            if abs(start - ink[word][0]) > 3:
                wrong.append("4 %r (%s): begins at %.0f, the word the OCR read began at %d" % (translation, how, start, ink[word][0]))
        if not sign_stays(img, out, ink["sign"]):
            wrong.append("4 %r (%s): the sign is gone" % (translation, how))
print("4 checked: the translation without what the OCR did not read")

assert not wrong, "\n".join(wrong)
print("OK: text the OCR did not read between a sign and its line is covered with the line; the sign stays")
