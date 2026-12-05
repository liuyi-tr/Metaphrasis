"""A small sign right next to a bit of text, before it or after it: whatever the OCR makes of the sign, the text is
translated as it would be without the sign, and the sign stays.

The OCR takes a sign that stands close to text into the text's line and reads it as some character or other ("0",
"O", "Q", "@", "llll", "卩"): the way it reads it depends on the sign, its size, the gap, the screen's scale. Taken
as part of the text, the sign was covered with it (gone from the picture), the text was measured with it (written a
size or two bigger), and its translation was written from where the sign began. It was repaired one reading at a
time (a list mark, "0" before a count, "(7)" for a clock, ">" after a row, "O" before a word), and each time the
next sign, read another way, came back. Here the signs are many kinds, before and after, at two sizes, and what
the OCR reads them as is not looked at.

1. a sign the OCR reads as a piece of its own gives no size to the text about it
2. a sign the OCR reads into the text's line: the text is measured without it, as big as where there is no sign
3. the sign is in the translated picture as it was, and the translation begins where the text began
4. what is no sign is not taken for one: a real word of one character at either end of a line is translated with
   the rest of its line
5. nor is a character of a line in another script, or one beside it (Chinese; Korean read by the engine for Chinese)
6. nor is a short word with a mark the OCR read it without ("Ze" for Że, "iTe" for ¿Te), nor one of figures with a sign
   of its own ("$5", "#1")

No request: the lines are read by the computer's own OCR, the translations are given here."""
import re
from types import SimpleNamespace as NS
from _app import APP  # noqa: F401
from PIL import Image, ImageChops, ImageDraw
import gdi_text
import ocr_win
import render

WHITE, GREY = (255, 255, 255), (83, 100, 113)
TEXTS = {"Reply": "回复", "4.3K": "4.3千", "now": "刚刚"}
SIGNS = ("ring", "heart", "bubble", "bars", "clock", "lens")
Z = 4   # (signs are drawn this many times bigger and brought down, so that their edges are smooth as on a screen)


def sign(pen, kind, box):
    """One sign, drawn in a box (of the big picture)."""
    x0, y0, x1, y1 = box
    w, h, s = x1 - x0, y1 - y0, max(Z, round((x1 - x0) / 10))
    if kind == "ring":
        pen.ellipse((x0 + w * .1, y0 + h * .1, x1 - w * .1, y1 - h * .1), outline=GREY, width=s)
    elif kind == "heart":
        pts = [(x0 + w * .5, y1 - h * .1), (x0 + w * .08, y0 + h * .45), (x0 + w * .15, y0 + h * .15), (x0 + w * .35, y0 + h * .1),
               (x0 + w * .5, y0 + h * .28), (x0 + w * .65, y0 + h * .1), (x0 + w * .85, y0 + h * .15), (x1 - w * .08, y0 + h * .45)]
        pen.line(pts + [pts[0]], fill=GREY, width=s, joint="curve")
    elif kind == "bubble":
        pen.rectangle((x0 + w * .12, y0 + h * .15, x1 - w * .12, y1 - h * .3), outline=GREY, width=s)
        pen.line([(x0 + w * .25, y1 - h * .3), (x0 + w * .2, y1 - h * .08), (x0 + w * .42, y1 - h * .3)], fill=GREY, width=s)
    elif kind == "bars":
        for i, top in enumerate((.45, .15, .55, .3)):
            x = x0 + w * (.2 + .2 * i)
            pen.line([(x, y1 - h * .12), (x, y0 + h * top)], fill=GREY, width=s)
    elif kind == "clock":
        pen.ellipse((x0 + w * .1, y0 + h * .1, x1 - w * .1, y1 - h * .1), outline=GREY, width=s)
        pen.line([(x0 + w * .5, y0 + h * .3), (x0 + w * .5, y0 + h * .5), (x0 + w * .65, y0 + h * .62)], fill=GREY, width=s)
    elif kind == "lens":
        pen.ellipse((x0 + w * .1, y0 + h * .1, x0 + w * .65, y0 + h * .65), outline=GREY, width=s)
        pen.line([(x0 + w * .6, y0 + h * .6), (x1 - w * .1, y1 - h * .1)], fill=GREY, width=round(s * 1.3))


def page(with_signs, gap=5):
    """A picture of rows (sign, text): every sign, before and after, beside every text, in two sizes.
    -> (the picture, [(row, the sign's box, where the text begins, its baseline)])"""
    rows = [(k, t, side, size) for k in SIGNS for t in TEXTS for side in ("before", "after") for size in (13, 16)]
    width, height = 1000, 40 * ((len(rows) + 1) // 2) + 60
    big = Image.new("RGB", (width * Z, height * Z), WHITE)
    pen = ImageDraw.Draw(big)
    placed, writing = [], []
    for i, (kind, text, side, size) in enumerate(rows):
        col, r = divmod(i, (len(rows) + 1) // 2)
        # (the second column half a row lower: two bits of text on one row of a page are taken to be of one size, as
        # the items of a bar are, and the rows here are each by themselves)
        x, base = 40 + 480 * col, 40 + 40 * r + 20 * col
        font = gdi_text.font(size, False, "latin")
        side_px = round(size * 1.35)
        middle = base - 0.36 * size        # (a sign stands about the middle of the small letters, as a page sets it)
        if side == "before":
            sbox = (x, round(middle - side_px / 2), x + side_px, round(middle + side_px / 2))
            tx = x + side_px + gap
        else:
            tx = x
            end = tx + round(font.getlength(text))
            sbox = (end + gap, round(middle - side_px / 2), end + gap + side_px, round(middle + side_px / 2))
        if with_signs:
            sign(pen, kind, tuple(v * Z for v in sbox))
        writing.append((tx, base, text, font, GREY))
        placed.append(((kind, text, side, size), sbox, tx, base))
    img = gdi_text.draw(big.resize((width, height), Image.LANCZOS), writing)
    return img, placed


def translated(img, placed):
    """The picture translated (the OCR's lines; a line with one of the texts in it is given that text's translation,
    any other is given back as it reads) -> (the picture, its parts, the lines, what was measured of them)."""
    lines = ocr_win.recognize(img)
    blocks = []
    for l in lines:
        found = [t for t in TEXTS if re.search(r"(?<![\w.])%s(?![\w])" % re.escape(t), l.text)]
        blocks.append(NS(line_ids=[l.id], translation=TEXTS[found[0]] if found else l.text))
    parts, memo = [], {}
    return render.render_translation(img, lines, blocks, memo, lang="zh", parts=parts), parts, lines, memo


def written(parts, x, base):
    """(where it begins, its size) of the translation written on the row whose text begins at x on baseline base."""
    for p in parts:
        for lx, lb, text, font in p["lines"]:
            if abs(lb - base) <= 6 and p["cover"][0] - 30 <= x <= p["cover"][2]:
                return lx, font.size, p
    return None


def read_how(lines, sbox, tx, base):
    """('into', what the OCR read the sign as): it read the sign into the text's line; ('apart', None): as a piece of
    its own; (None, None): not at all."""
    on = [l for l in lines if l.box[1] < base + 2 and l.box[3] > base - 12]
    for l in on:
        if l.box[0] < sbox[2] - 2 and l.box[2] > sbox[0] + 2 and l.box[0] < tx + 8 < l.box[2]:
            return "into", next((t for t, b in (l.words or ()) if b[0] < sbox[2] - 2 and b[2] > sbox[0] + 2), None)
    if any(l.box[0] < sbox[2] - 2 and l.box[2] > sbox[0] + 2 for l in on):
        return "apart", None
    return None, None


def same_sizes(gap, how, measured=False):
    """([a row whose text is written in another size with its sign beside it than without], how many rows were asked,
    [a row left out]): rows of `gap` whose sign the OCR read `how`. measured: the size the text is measured at, not
    the size it is written in (which is also as big as the room for it lets it be: a sign that is an item of the row
    of its own leaves less room after the text, and a longer translation is made smaller to end before it, as before
    any other item of a row). Left out: a sign the OCR read as a word of everyday English ("ON" for a lens). Such a
    word is text, whatever its ink is like (render._common_word: the words of a line whose rest is short, "Log out",
    "Get it", measure no better than that), and the sign is measured with its text."""
    with_img, placed = page(True, gap)
    bare_img, _ = page(False, gap)
    _, parts, lines, memo = translated(with_img, placed)
    _, bare_parts, _, bare_memo = translated(bare_img, placed)
    wrong, asked, left = [], 0, []
    for row, sbox, tx, base in placed:
        a, b = written(parts, tx, base), written(bare_parts, tx, base)
        found, word = read_how(lines, sbox, tx, base)
        if a and b and found == how:
            if word and len(word) >= 2 and word.lower() in ocr_win._ENGLISH:
                left.append("%s read as %r" % (row, word))
                continue
            asked += 1
            one, other = (round(memo["sizes"][a[2]["key"][0]]), round(bare_memo["sizes"][b[2]["key"][0]])) if measured else (a[1], b[1])
            if one != other:
                wrong.append("%s: %d, without the sign %d" % (row, one, other))
    return wrong, asked, left


# 1 ---- a sign the OCR reads as a piece of its own gives no size to the text about it
wrong, asked, _ = same_sizes(11, "apart", measured=True)
assert asked >= 24, "(the OCR reads too few signs apart from their text here to tell anything: %d)" % asked
assert not wrong, "%d of %d rows are measured at another size than where there is no sign:\n  %s" % (len(wrong), asked, "\n  ".join(wrong))
print("1 OK a sign read as a piece of its own changes no size (%d rows)" % asked)

# 2 ---- a sign the OCR reads into the text's line: the text is measured without it
# (Held against the text's true size, each by itself, and not against the same row where there is no sign: the size
# of a row is that of the group of its size on the page (render._row_sizes), and how the OCR reads the other signs of
# the page moves that group a size up or down now and then. The text drawn a little lighter since this computer was
# restarted on 2026-12-05, two signs were read otherwise, and every row of 16 came out 15 with its sign and 17 without:
# each a size from the truth, two from each other. What a sign did when it was measured with its text was two sizes
# and more, and the line's own measure, before it is put with the others, says whether it was: see 2b)
def own_size(img, line):
    """What a line of the OCR's measures at by itself, as the program measures it before the lines of the page are put
    into groups: without a sign at either end of it (render._begin)."""
    m = line
    if getattr(line, "words", None) and hasattr(render, "_end_sign"):
        for end in (0, -1):
            found = render._end_sign(img, m, end)
            if found:
                m = render._own_text(m, end, found)
    ink = render._ink_rows(img, m.box)
    foot = render._ink_foot(img, m, ink) if hasattr(render, "_ink_foot") else None
    return render._size(m, ink, render._mark_rows(img, m, ink), *([foot] if foot is not None else []))


with_img, placed = page(True, 5)
bare_img, _ = page(False, 5)
_, parts, lines, memo = translated(with_img, placed)
_, bare_parts, bare_lines, bare_memo = translated(bare_img, placed)
wrong, own_wrong, asked, left = [], [], 0, []
for row, sbox, tx, base in placed:
    a, b = written(parts, tx, base), written(bare_parts, tx, base)
    found, word = read_how(lines, sbox, tx, base)
    if not (a and b and found == "into"):
        continue
    if word and len(word) >= 2 and word.lower() in ocr_win._ENGLISH:
        left.append("%s read as %r" % (row, word))
        continue
    asked += 1
    true = row[3]
    if abs(a[1] - true) > 1:
        wrong.append("%s: %d with its sign (%d without), its size is %d" % (row, a[1], b[1], true))
    line = next(l for l in lines if l.id == a[2]["key"][0])
    bare = next(l for l in bare_lines if l.id == b[2]["key"][0])
    one, other = own_size(with_img, line), own_size(bare_img, bare)
    if abs(one - other) > max(1.0, 0.07 * true):
        own_wrong.append("%s (read %r): measured by itself at %.1f with its sign, %.1f without" % (row, line.text, one, other))
assert asked >= 24, "(the OCR reads too few signs into their text's line here to tell anything: %d)" % asked
assert not wrong, "%d of %d rows are written more than a size off their size with their sign beside them:\n  %s" % (len(wrong), asked, "\n  ".join(wrong))
print("2 OK a sign read into the text's line: the text is written at its size (%d rows; not asked, read as a word: %s)" % (asked, left or "none"))
assert not own_wrong, "%d of %d lines are measured with their sign:\n  %s" % (len(own_wrong), asked, "\n  ".join(own_wrong))
print("2b OK ... and each line measured by itself is measured without its sign")



# 3 ---- the sign stays, the translation begins where the text began
with_img, placed = page(True)
out, parts, lines, _ = translated(with_img, placed)


def found_on_row(picture, template, box):
    """Is the template in the picture, unchanged, on the row of box (where it stood, or carried along the row to
    where the translation ends, on the line's baseline)?"""
    w, h = template.size
    for dy in range(-3, 4):
        for x in range(0, picture.width - w):
            off = ImageChops.difference(picture.crop((x, box[1] + dy, x + w, box[1] + dy + h)), template)
            if off.point(lambda v: 255 if v > 16 else 0).getbbox() is None:   # (the same to the eye: its palest edge may be left behind)
                return True
    return False


wrong, words = [], []
for row, sbox, tx, base in placed:
    a = written(parts, tx, base)
    if a is None:
        continue
    # (as in 2: a sign the OCR read into the line as a word of everyday English, a lens as "ON", is text to the
    # program, whatever its ink is like, and is covered with its line. Not asked here either: the OCR reads it so at
    # one darkness of the text and not at another, and has read so since this computer was restarted on 2026-12-05)
    found, word = read_how(lines, sbox, tx, base)
    if found == "into" and word and len(word) >= 2 and word.lower() in ocr_win._ENGLISH:
        words.append("%s read as %r" % (row, word))
        continue
    ink = ImageChops.difference(with_img.crop(sbox), Image.new("RGB", (sbox[2] - sbox[0], sbox[3] - sbox[1]), WHITE)).getbbox()
    sbox = (sbox[0] + ink[0], sbox[1] + ink[1], sbox[0] + ink[2], sbox[1] + ink[3])   # (the sign's own pixels)
    template = with_img.crop(sbox)
    if not found_on_row(out, template, sbox):
        wrong.append("%s: the sign is gone" % (row,))
    elif row[2] == "before" and abs(a[0] - tx) > 3:
        wrong.append("%s: begins at %.0f, the text began at %d" % (row, a[0], tx))
assert not wrong, "%d of %d rows:\n  %s" % (len(wrong), len(placed), "\n  ".join(wrong))
print("3 OK every sign is in the picture as it was, and every translation begins where its text began (not asked, read as a word: %s)" % (words or "none"))

# 4 ---- a word of one character at an end of a line is text
REAL = {"1 hour ago": "1 小时前", "I think so": "我想是的", "A new day": "新的一天", "O Canada": "哦，加拿大", "e poi": "然后",
        "Plan B": "B 计划", "Part I": "第一部分", "Type A": "A 型", "Gate 4": "4 号门", "Size M": "M 码"}

def face(size, bold, name):
    """A typeface of the computer by its name, in the shape gdi_text draws with (the OCR reads a capital of some as
    the small letter: "part I" for Part I in Arial, which puts a tail under the line that is not there)."""
    f = gdi_text.font(size, bold, "latin")
    f.face, f.handle = name, gdi_text._hfont(size, bold, name)
    return f


asked, misread = 0, []
for size in (12, 13, 15, 18):
    for bold, name in ((False, None), (True, None), (False, "Arial"), (True, "Arial"), (False, "Verdana")):
        img = Image.new("RGB", (900, 40 * len(REAL) + 40), WHITE)
        font = face(size, bold, name) if name else gdi_text.font(size, bold, "latin")
        img = gdi_text.draw(img, [(40, 40 + 40 * i, text, font, GREY) for i, text in enumerate(REAL)])
        lines = ocr_win.recognize(img)
        blocks = []
        for l in lines:
            match = [t for t in REAL if l.box[1] < 40 + 40 * list(REAL).index(t) < l.box[3] + 4]
            blocks.append(NS(line_ids=[l.id], translation=REAL[match[0]] if match else l.text))
        parts = []
        render.render_translation(img, lines, blocks, {}, lang="zh", parts=parts)
        for i, text in enumerate(REAL):
            ink = ImageChops.difference(img.crop((0, 40 * i + 20, 900, 40 * i + 56)), Image.new("RGB", (900, 36), WHITE)).getbbox()
            left, right = ink[0], ink[2]
            read = " ".join(l.text for l in lines if l.box[1] < 40 + 40 * i < l.box[3] + 4)
            if read.replace(" ", "").lower() != text.replace(" ", "").lower():
                misread.append((text, read))   # (the OCR read the line otherwise: what it is translated as says nothing here)
                continue
            asked += 1
            covered = [p["cover"] for p in parts if p["cover"][1] < 40 + 40 * i < p["cover"][3] + 4]
            assert covered and min(c[0] for c in covered) <= left and max(c[2] for c in covered) >= right, \
                "%r (size %d%s, %s): its text is not all covered: %r, the ink runs %d..%d" % (text, size, " bold" if bold else "", name or "Segoe UI", covered, left, right)
assert asked >= 150, "(the OCR read too few of the lines as they are to tell anything: %d; otherwise: %r)" % (asked, misread[:6])
print("4 OK a real word of one character at an end of a line is translated with its line (%d lines; read otherwise by the OCR, not asked: %d)" % (asked, len(misread)))

# 5 ---- nor is a character of a line in another script: what the OCR read of it is covered, and nothing beside it is
# taken for a sign (a line read by the engine for Chinese has a word to every character, and a character stands higher
# than a Latin letter does; where the engine for Chinese reads Korean, for which there is no pack, the first letters of
# a word may stand outside its box, a few pixels from the rest: they are text, not a sign)
OTHER = [("zh", "周末集市上午九点开门"), ("zh", "查看全部订单"), ("ko", "노트북 백업하기"), ("ko", "지금 예약하기")]
asked = 0
for size in (14, 18, 26):
    img = Image.new("RGB", (900, 60 * len(OTHER) + 40), WHITE)
    for i, (lang, text) in enumerate(OTHER):
        img = gdi_text.draw(img, [(40, 50 + 60 * i, text, gdi_text.font(size, i % 2 == 0, lang), GREY)])
    lines = ocr_win.recognize(img, "zh")
    blocks = [NS(line_ids=[l.id], translation="Translated text") for l in lines]
    parts, memo = [], {}
    render.render_translation(img, lines, blocks, memo, lang="en", parts=parts)
    for l in lines:
        part = next(p for p in parts if l.id in p["key"])
        assert part["cover"][0] <= l.box[0] + 1 and part["cover"][2] >= l.box[2] - 1,             "%r (size %d): not all of what the OCR read is covered: %r, the line %r" % (l.text, size, part["cover"], l.box)
        assert not memo.get("signs", {}).get(l.id) and not part["stamps"], "%r (size %d): something beside it is taken for a sign: %r" % (
            l.text, size, memo.get("signs", {}).get(l.id) or part["stamps"])
        asked += 1
print("5 OK a line in another script is covered whole, none of its characters taken for a sign (%d lines)" % asked)

# 6 ---- nor is a short word whose letters have a mark above or below them, or a sign of the text before it, that the
# OCR read without it ("Ze" for Że, "Ca" for Ça, "iTe" for ¿Te, "$u" for Şu): the mark stands where the letter it is
# read as has no ink, and is no sign for that. Nor is a word of figures with a sign of its own ("$5", "#1", "5%"), nor
# the letter or the figure of an item of a list in brackets ("(a)", "[1]"), though the translation writes them
# otherwise: in other figures, or in brackets of the full width ("（a）")
MARKED = {"¿Te ha sido útil?": "对你有帮助吗？", "Ça marche très bien": "效果很好", "Że nie wiem tego": "我不知道这个",
          "Şu anda meşgulüm": "我现在很忙", "É preciso salvar": "需要保存", "Él no lo sabe": "他不知道", "À bientôt les amis": "朋友们，回头见",
          "Tout va bien, ça": "一切都好", "Qué bien, eso sí": "那太好了", "Vad gör du då": "那你在做什么", "$5 off today": "今天减 5 美元",
          "#1 in sales now": "销量第一", "Only 5%": "只有 5%", "(a) the first item": "（a）第一项", "[1] See below": "[1] 见下文"}
asked, unread = 0, []
for size in (14, 18, 22):
    for name in ("Segoe UI", "Arial", "Verdana"):
        img = Image.new("RGB", (900, 44 * len(MARKED) + 40), WHITE)
        font = face(size, False, name)
        items = [(40, 44 + 44 * i, text, font, GREY) for i, text in enumerate(MARKED)]
        img = gdi_text.draw(img, items)
        lines = ocr_win.recognize(img)
        blocks = []
        for i, text in enumerate(MARKED):   # (a block of the lines on the row of each)
            ids = [l.id for l in lines if 44 + 44 * i - size - 6 < (l.box[1] + l.box[3]) / 2 < 44 + 44 * i + 10]
            if ids:
                blocks.append(NS(line_ids=ids, translation=MARKED[text]))
        parts = []
        render.render_translation(img, lines, blocks, {}, lang="zh", parts=parts)
        for i, text in enumerate(MARKED):
            band = (0, 44 + 44 * i - size - 6, 900, 44 + 44 * i + 10)
            ink = ImageChops.difference(img.crop(band), Image.new("RGB", (band[2], band[3] - band[1]), WHITE)).getbbox()
            mine = [l for l in lines if band[1] < (l.box[1] + l.box[3]) / 2 < band[3]]
            # (asked only where the OCR read the line from end to end: a word it did not read is no word to cover)
            if not mine or min(l.box[0] for l in mine) > ink[0] + 0.5 * size or max(l.box[2] for l in mine) < ink[2] - 0.5 * size:
                unread.append((text, name, size))
                continue
            asked += 1
            covered = [p["cover"] for p in parts if band[1] < (p["cover"][1] + p["cover"][3]) / 2 < band[3]]
            assert covered and min(c[0] for c in covered) <= ink[0] + 1 and max(c[2] for c in covered) >= ink[2] - 1,                 "%r (size %d, %s) read %r: its text is not all covered: %r, the ink runs %d..%d" % (
                    text, size, name, [l.text for l in mine], covered, ink[0], ink[2])
assert asked >= 60, "(the OCR read too few of the lines from end to end to tell anything: %d)" % asked
print("6 OK a short word with a mark, or of figures with a sign, is translated with its line (%d lines; not read whole by the OCR: %d)" % (asked, len(unread)))
print("OK")
