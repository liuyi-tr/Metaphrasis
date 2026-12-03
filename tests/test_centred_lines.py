"""A line that stands in the middle stays in the middle, wherever the selection was drawn.

A page with a centred heading, a centred sentence under it and a centred short line; the user drags a box that does
not have that text in its own middle (a box drawn by hand seldom has). The translations came back begun at the
left end of where the source stood: shorter than the source, they sat to the left of the middle, each by another
amount (seen 2026-12-02; the user: left-aligned text is to come back left-aligned, centred text centred).

Whether a single line is centred was told from the picture alone: as much empty room before it as after it. That
holds when the selection has the text in its middle and for a label in a button, and for nothing else. The other
lines of the picture say more: a line whose middle is the middle of other lines, which begin elsewhere than it
does, is centred with them, and its translation is set about that middle.

1. centred single lines in a selection that is off the middle: each translation is set about the middle they share
2. text at the left stays at the left: a heading over a paragraph, both begun at one place
3. no line is taken for centred by chance: one other line with the same middle is not enough when it is far away, or
   when the translation would have to be squeezed to stand about that middle
4. a row of labels, and a line with something beside it on its row, are laid out as before
5. two lines only, a heading and the line under it (a page that says thank you, and a button): there is no third
   line to go by, and the two are set about the middle they share (the user, 2026-12-02, of such a page whose
   heading came back at the left: "is this not the same as not repaired?"). Not so when another line begins where
   the heading begins, nor when the one line is far from it
6. a translation that ends with a full-width mark ("！" "。") or begins with one ("（"): the mark keeps its ink at
   one side of its place and the rest is empty. It is the ink that stands about the middle, as the source's ink
   did; set about the middle by its full length, the line stood some 8 px to the left (seen on the same page: the
   heading "感谢你与我们分享你的项目！" over its button)

No request and no OCR: the lines are given as the OCR gives them, with boxes that hug the text drawn here."""
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops
import gdi_text
import render
from ocr_win import OcrLine

WHITE, INK = (255, 255, 255), (31, 31, 31)


class F:
    def __init__(self, size, weight=400, face="Segoe UI"):
        self.size = size
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)


def width_of(text, font):
    one = gdi_text.draw(Image.new("RGB", (1400, 80), WHITE), [(0, 50, text, font, INK)])
    return ImageChops.difference(one, Image.new("RGB", one.size, WHITE)).getbbox()[2]


def page(size, texts):
    """(the picture, its lines). texts: (how it is set: a number for where it begins, ("c", x) for centred about x,
    ("r", x) for ended at x; its baseline; the text; its size in px; its weight)."""
    img, placed = Image.new("RGB", size, WHITE), []
    for how, base, text, px, weight in texts:
        font = F(px, weight)
        wide = width_of(text, font)
        x = how if isinstance(how, int) else round(how[1] - wide / 2) if how[0] == "c" else how[1] - wide
        placed.append((x, base, text, font, px))
    img = gdi_text.draw(img, [(x, base, text, font, INK) for x, base, text, font, _ in placed])
    lines = []
    for n, (x, base, text, font, px) in enumerate(placed):
        area = (max(0, x - 3), base - px - 1, size[0], base + px // 2)
        on_row = [p[0] for p in placed if p[1] == base and p[0] > x]
        area = (area[0], area[1], min(on_row) - 6 if on_row else area[2], area[3])
        ink = ImageChops.difference(img.crop(area), Image.new("RGB", (area[2] - area[0], area[3] - area[1]), WHITE)).getbbox()
        lines.append(OcrLine(n, text, (area[0] + ink[0], area[1] + ink[1], area[0] + ink[2], area[1] + ink[3])))
    return img, lines


def ink_of(text, font):
    """Where the ink of a text begins and where it ends, counted from where the text is put."""
    one = gdi_text.draw(Image.new("RGB", (1600, 160), WHITE), [(40, 100, text, font, INK)])
    box = ImageChops.difference(one, Image.new("RGB", one.size, WHITE)).getbbox()
    return box[0] - 40, box[2] - 40


def written(img, lines, said):
    """{line id: (where the ink of its translation begins, its middle, where it ends)} for each line translated by
    itself. (The ink, as the boxes of the source hug the ink: a full-width mark at the end has half its place empty.)"""
    parts = []
    render.render_translation(img, lines, [NS(line_ids=[i], translation=t) for i, t in said.items()], {}, lang="zh", parts=parts)
    found = {}
    for part in parts:
        x, _, text, font = part["lines"][0]
        a, b = ink_of(text, font)
        found[part["key"][0]] = (round(x) + a, round(x) + (a + b) / 2, round(x) + b)
    return found


# 1 ---- centred single lines, the selection off the middle: each translation about the middle they share
AXIS = 330          # (the picture is 900 wide: its own middle is 450)
img, lines = page((900, 420), [(("c", AXIS), 60, "Welcome to the Autumn Book Fair", 30, 700),
                               (("c", AXIS), 110, "Three days of readings, workshops and signings", 16, 400),
                               (("c", AXIS), 134, "for readers of every age", 16, 400),
                               (("c", AXIS), 300, "Doors open at nine", 18, 400),
                               (("c", AXIS), 340, "Please keep your ticket with you until you leave", 13, 400),
                               (40, 200, "Opening hours", 20, 400),
                               (40, 232, "The fair is open from nine in the morning until seven.", 16, 400)])
said = {0: "欢迎来到秋季书展", 1: "为期三天的朗读会和签售会", 2: "各年龄段读者皆宜", 3: "九点开门", 4: "离场前请保管好门票", 5: "开放时间", 6: "书展上午九点至晚上七点开放。"}
got = written(img, lines, said)
for i in (0, 1, 2, 3, 4):
    begin, middle, end = got[i]
    assert abs(middle - AXIS) <= 3, "the translation of the centred line %r is set about %.1f, the lines are centred about %d (it begins at %.1f, the source at %d)" % (
        lines[i].text, middle, AXIS, begin, lines[i].box[0])
print("1 OK centred lines stay centred in a selection that is off the middle")

# 2 ---- text at the left stays at the left
for i in (5, 6):
    assert abs(got[i][0] - lines[i].box[0]) <= 3, "the translation of %r begins at %.1f, the source at %d" % (lines[i].text, got[i][0], lines[i].box[0])
img2, lines2 = page((900, 300), [(40, 60, "Opening hours", 20, 400), (40, 100, "The fair is open from nine in the morning until seven.", 16, 400),
                                 (40, 124, "The last visitors are let in half an hour before closing.", 16, 400), (40, 190, "Tickets", 20, 400),
                                 (40, 230, "Tickets bought online are valid for the whole weekend.", 16, 400)])
got2 = written(img2, lines2, {0: "开放时间", 1: "书展上午九点至晚上七点开放。", 2: "闭馆前半小时停止入场。", 3: "门票", 4: "网上购买的门票整个周末有效。"})
for i in range(5):
    assert abs(got2[i][0] - lines2[i].box[0]) <= 3, "text at the left: the translation of %r begins at %.1f, the source at %d" % (lines2[i].text, got2[i][0], lines2[i].box[0])
print("2 OK text at the left stays at the left")

# 3 ---- not by chance: one line far away with the same middle does not make a line centred
img3, lines3 = page((900, 420), [(120, 60, "Save changes", 18, 400),                                  # its middle is found below
                                 (40, 130, "The fair is open from nine in the morning until seven.", 16, 400),
                                 (40, 154, "The last visitors are let in half an hour before closing.", 16, 400),
                                 (60, 250, "Read more about it", 14, 400), (500, 250, "Sign in", 14, 400)])
middle = (lines3[0].box[0] + lines3[0].box[2]) / 2
img3, lines3 = page((900, 420), [(120, 60, "Save changes", 18, 400),
                                 (40, 130, "The fair is open from nine in the morning until seven.", 16, 400),
                                 (40, 154, "The last visitors are let in half an hour before closing.", 16, 400),
                                 (("c", round(middle)), 360, "A line far below that happens to have the same middle", 13, 400)])
got3 = written(img3, lines3, {0: "保存更改", 3: "远在下面、碰巧中点相同的一行"})
assert abs(got3[0][0] - lines3[0].box[0]) <= 3, "a line is taken for centred because one line far from it has the same middle: it begins at %.1f, the source at %d" % (
    got3[0][0], lines3[0].box[0])
# ... nor does the line next below it: a heading with a small button under it, which has the same middle. Set about that
# middle, a long translation would be squeezed into the little room there is before the heading
img3, lines3 = page((900, 300), [(22, 60, "Doors open at nine", 18, 700), (40, 200, "The fair is open from nine in the morning until seven.", 16, 400),
                                 (40, 224, "The last visitors are let in half an hour before closing.", 16, 400)])
middle = (lines3[0].box[0] + lines3[0].box[2]) / 2
img3, lines3 = page((900, 300), [(22, 60, "Doors open at nine", 18, 700), (("c", round(middle)), 100, "Settings", 13, 400),
                                 (40, 200, "The fair is open from nine in the morning until seven.", 16, 400),
                                 (40, 224, "The last visitors are let in half an hour before closing.", 16, 400)])
long = "今年有来自十二个国家的八十多家出版社带来最新出版的图书。"
parts = []
render.render_translation(img3, lines3, [NS(line_ids=[0], translation=long)], {}, lang="zh", parts=parts)
x, _, text, font = parts[0]["lines"][0]
assert abs(x - lines3[0].box[0]) <= 3 and len(parts[0]["lines"]) == 1 and font.size >= 18,     "a heading over a small button is set about the middle of the two: it begins at %.1f (the source at %d), in size %d, in %d lines" % (
        x, lines3[0].box[0], font.size, len(parts[0]["lines"]))
print("3 OK one line with the same middle does not make a line centred when it is far away, or when the translation would be squeezed")

# 4 ---- a row of labels, and a line with something beside it: as before (each begins where it began)
img4, lines4 = page((900, 200), [(60, 60, "Reply", 14, 400), (200, 60, "Repost", 14, 400), (340, 60, "Like", 14, 400),
                                 (("c", 229), 120, "Repost this", 14, 400), (("c", 229), 150, "Share it with everybody you know", 14, 400)])
lines4[0].before, lines4[1].after, lines4[1].before, lines4[2].after = 1, 0, 2, 1
got4 = written(img4, lines4, {0: "回复", 1: "转发", 2: "喜欢"})
for i in range(3):
    assert abs(got4[i][0] - lines4[i].box[0]) <= 3, "an item of a row: the translation of %r begins at %.1f, the source at %d" % (lines4[i].text, got4[i][0], lines4[i].box[0])
print("4 OK the items of a row begin where they began")

# 5 ---- two lines only: a heading and the line under it, about one middle; the selection not drawn evenly round them
HEAD, UNDER = "Thank you for sharing your project with us!", "Claude Community info"
wide = width_of(HEAD, F(27))
for before, after in ((47, 24), (31, 16), (16, 40)):     # (the room the selection leaves before the heading and after it)
    axis = before + wide // 2
    img5, lines5 = page((before + wide + after, 176), [(("c", axis), 64, HEAD, 27, 400), (("c", axis), 126, UNDER, 17, 700)])
    got5 = written(img5, lines5, {0: "感谢你与我们分享你的项目！", 1: "Claude 社区信息"})
    for i in (0, 1):
        assert abs(got5[i][1] - axis) <= 3, "two lines about one middle, %d px of room before the heading and %d after it: the translation of %r is set about %.1f, the two are centred about %d (it begins at %.1f, the source at %d)" % (
            before, after, lines5[i].text, got5[i][1], axis, got5[i][0], lines5[i].box[0])
# ... not when another line begins where the heading begins: that is text at the left, whatever stands under it
img5, lines5 = page((900, 300), [(40, 60, "Opening hours", 20, 700), (40, 200, "The fair is open from nine in the morning until seven.", 16, 400)])
middle = (lines5[0].box[0] + lines5[0].box[2]) / 2
img5, lines5 = page((900, 300), [(40, 60, "Opening hours", 20, 700), (("c", round(middle)), 100, "Tickets", 13, 400),
                                 (40, 200, "The fair is open from nine in the morning until seven.", 16, 400)])
got5 = written(img5, lines5, {0: "时间"})
assert abs(got5[0][0] - lines5[0].box[0]) <= 3, "a heading that begins where the paragraph begins is set about the middle of the line under it: it begins at %.1f, the source at %d" % (
    got5[0][0], lines5[0].box[0])
# ... nor when the one line with the same middle is far from it (further than three times the height of the taller of the two)
img5, lines5 = page((900, 420), [(120, 60, "Save changes", 18, 400)])
middle = (lines5[0].box[0] + lines5[0].box[2]) / 2
img5, lines5 = page((900, 420), [(120, 60, "Save changes", 18, 400), (("c", round(middle)), 360, "A line far below that happens to have the same middle", 13, 400)])
got5 = written(img5, lines5, {0: "保存"})
assert abs(got5[0][0] - lines5[0].box[0]) <= 3, "a line is taken for centred because one line far below it has the same middle: it begins at %.1f, the source at %d" % (
    got5[0][0], lines5[0].box[0])
# ... nor two lines of nearly one length, begun a few pixels apart: text at the left with a ragged beginning
img5, lines5 = page((900, 300), [(17, 60, "Doors open at nine", 18, 700)])
wide = lines5[0].box[2] - lines5[0].box[0]
for under in ("Save changes now", "Save all changes", "Save the changes", "Keep these changes"):
    img5, lines5 = page((900, 300), [(17, 60, "Doors open at nine", 18, 700), (27, 100, under, 18, 400)])
    a, b = lines5[0].box, lines5[1].box
    if abs((a[0] + a[2]) / 2 - (b[0] + b[2]) / 2) <= 2.5 and (b[2] - b[0]) > 0.8 * wide:
        break
else:
    raise AssertionError("(no second line was found with the middle of the first and nearly its length: nothing is checked)")
got5 = written(img5, lines5, {0: "开门", 1: "保存"})
for i in (0, 1):
    assert abs(got5[i][0] - lines5[i].box[0]) <= 3, "two lines of nearly one length are taken for centred: the translation of %r begins at %.1f, the source at %d" % (
        lines5[i].text, got5[i][0], lines5[i].box[0])
# ... nor a line whose middle is that of one item of a row of labels under it
img5, lines5 = page((900, 300), [(60, 60, "Free entry for children under twelve", 18, 700)])
middle = (lines5[0].box[0] + lines5[0].box[2]) / 2
img5, lines5 = page((900, 300), [(60, 60, "Free entry for children under twelve", 18, 700), (30, 110, "Next step", 16, 400),
                                 (("c", round(middle)), 110, "Settings", 16, 400), (560, 110, "Search projects", 16, 400)])
got5 = written(img5, lines5, {0: "免费入场"})
assert abs(got5[0][0] - lines5[0].box[0]) <= 3, "a line is taken for centred because one item of the row under it has the same middle: it begins at %.1f, the source at %d" % (
    got5[0][0], lines5[0].box[0])
print("5 OK two lines only, a heading and the line under it: set about the middle they share; not so beside text at the left, far apart, of one length, or over a row of labels")

# 6 ---- a full-width mark at the end or at the beginning: the ink of the line is about the middle (measured in the picture)
# (the four lines are of clearly different lengths: two centred lines of nearly one length begin at nearly one place)
AXIS6 = 330
img6, lines6 = page((900, 300), [(("c", AXIS6), 60, "Welcome to the Autumn Book Fair", 30, 700), (("c", AXIS6), 120, "Three days of readings, workshops and signings", 16, 400),
                                 (("c", AXIS6), 170, "For readers of every age", 16, 400), (("c", AXIS6), 220, "Doors open at nine", 18, 400)])
said6 = {0: "欢迎来到秋季书展！", 1: "（为期三天的朗读会", 2: "各年龄段读者皆宜。", 3: "九点开门"}
out6 = render.render_translation(img6, lines6, [NS(line_ids=[i], translation=t) for i, t in said6.items()], {}, lang="zh")
for l in lines6:
    band = (0, l.box[1] - 6, 900, l.box[3] + 8)
    ink = ImageChops.difference(out6.crop(band), Image.new("RGB", (900, band[3] - band[1]), WHITE)).getbbox()
    assert abs((ink[0] + ink[2]) / 2 - AXIS6) <= 2, "the translation %r of a centred line: its ink is from %d to %d, about %.1f; the lines are centred about %d" % (
        said6[l.id], ink[0], ink[2], (ink[0] + ink[2]) / 2, AXIS6)
print("6 OK a centred translation with a full-width mark at its end or beginning: its ink is about the middle")
print("OK")
