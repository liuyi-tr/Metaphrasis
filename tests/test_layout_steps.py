"""The six steps the layout is made of, each called by itself.

render._render used to do everything for a block in one stretch of 240 lines; a repair to one thing touched the
others. It is now a loop over six functions (see its description). Here each is handed what it needs, by itself, on
one small page drawn here, and held to what it is there for:

1. _what     leaves out what says the same, what has no letter in it, a list mark that came as a line of its own
2. _where    the room a translation may be written in: running text, a line with another after it on its row, a
             line in the middle of its row
3. _fit_in   as big as the source when it fits, one line on each of the source's rows; smaller when it does not
4. _put      a line begins at the left of its room or is set about the middle; where a single line ends is noted
5. _pieces   the pieces that are written: where each begins, on which baseline
6. _paint    only what was planned is painted, and `parts` says where
7. the six, called one after the other by hand, give the very picture render_translation gives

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


def page():
    """(the picture, its lines): a line with a number after it on its row, a line with a list mark before it, a
    paragraph of two lines, a line in the middle of its row."""
    img = Image.new("RGB", (800, 300), WHITE)
    texts = [(40, 50, "Save changes", 18), (600, 50, "1,284", 18), (40, 100, "•", 16), (62, 100, "Weekly digest of all projects", 16),
             (40, 160, "The fair is open from nine in the morning", 16), (40, 184, "until seven in the evening on all three days.", 16)]
    one = Image.new("RGB", (800, 60), WHITE)
    one = gdi_text.draw(one, [(0, 40, "Doors open at nine", F(16), INK)])
    wide = ImageChops.difference(one, Image.new("RGB", one.size, WHITE)).getbbox()[2]
    texts.append((400 - wide // 2, 250, "Doors open at nine", 16))
    img = gdi_text.draw(img, [(x, base, text, F(size), INK) for x, base, text, size in texts])
    lines = []
    for n, (x, base, text, size) in enumerate(texts):
        area = (max(0, x - 3), base - size - 1, min(800, x + 12 * len(text) + 12), base + size // 2)   # (below the line above it)
        next_x = min([t[0] for t in texts if t[1] == base and t[0] > x] + [800])
        area = (area[0], area[1], min(area[2], next_x - 4), area[3])
        ink = ImageChops.difference(img.crop(area), Image.new("RGB", (area[2] - area[0], area[3] - area[1]), WHITE)).getbbox()
        lines.append(OcrLine(n, text, (area[0] + ink[0], area[1] + ink[1], area[0] + ink[2], area[1] + ink[3])))
    lines[2].before, lines[3].after = 3, 2      # the mark and the line it stands before, as the OCR says it of a row
    lines[0].before, lines[1].after = 1, 0
    return img, lines


SAVE, NUMBER, MARK, DIGEST, FAIR1, FAIR2, DOORS = range(7)
img, lines = page()
px, by_id, framed = img.load(), {l.id: l for l in lines}, []
render._current_lang = "zh"


def begun():
    memo = {}
    render._begin(img, lines, memo, afresh=True)
    return memo


def block(ids, translation):
    return NS(line_ids=list(ids), translation=translation)


# 1 ---- _what: nothing is drawn for what says the same or has no letter; a list mark is the picture's, not text
memo = begun()
assert render._what(img, block([SAVE], "Save changes"), by_id, framed, memo) is None, "what says the same is drawn again"
assert render._what(img, block([NUMBER], "1.284"), by_id, framed, memo) is None, "a number alone is drawn"
assert render._what(img, block([99], "没有这一行"), by_id, framed, memo) is None
key, members, beside, alone, moved, source, translation, tags = render._what(img, block([MARK, DIGEST], "所有项目的每周摘要"), by_id, framed, memo)
assert key == (MARK, DIGEST) and [m.id for m in members] == [DIGEST], "the list mark is taken for text: %r" % ([m.id for m in members],)
assert source == "Weekly digest of all projects" and translation == "所有项目的每周摘要" and not tags and alone is None and moved is None
print("1 OK _what")

# 2 ---- _where: the room for the translation
memo = begun()
fair = render._what(img, block([FAIR1, FAIR2], "书展三天均为上午九点至晚上七点开放。"), by_id, framed, memo)
cover, bg, fg, bold, span, centered, more, rows, source_size, pad, area, label, left_of, before, center_x, extra, right_x = render._where(
    img, px, lines, memo, fair[0], fair[1], fair[2], fair[7])
assert not label and not centered and left_of is None and extra is None and right_x is None, "a paragraph is taken for a label"
assert area == (cover[0] + 1, cover[2] - 1), "running text is written within what is covered: %r in %r" % (area, cover)
assert len(rows) == 2 and 150 < rows[0] < 170 < rows[1] < 195, rows
assert bg == WHITE and sum(fg) < 200 and not bold and 16 <= source_size <= 24, (bg, fg, bold, source_size)
assert cover[0] <= lines[FAIR1].box[0] and cover[2] >= lines[FAIR2].box[2] and cover[1] <= lines[FAIR1].box[1] and cover[3] >= lines[FAIR2].box[3]
save = render._what(img, block([SAVE], "保存更改"), by_id, framed, memo)
got = render._where(img, px, lines, memo, save[0], save[1], save[2], save[7])
assert got[11] and got[10][1] <= lines[NUMBER].box[0] - 2, "a line with another after it on its row keeps a space to it: %r" % (got[10],)
assert not got[5], "a line that begins at the left of its row is taken to be in the middle"
doors = render._what(img, block([DOORS], "九点开门"), by_id, framed, memo)
got = render._where(img, px, lines, memo, doors[0], doors[1], doors[2], doors[7])
assert got[5] and got[11] and abs(got[14] - 400) <= 3, "the line in the middle of its row: centred %r, about %r" % (got[5], got[14])
print("2 OK _where")

# 3 ---- _fit_in: the size and the lines
translation, text_lines, size, bases, fits, new_cover, new_area, full = render._fit_in(
    lines, img.height, memo, fair[0], [FAIR1, FAIR2], fair[5], fair[6], rows, cover, pad, bold, source_size, area, label, left_of, before,
    centered, span, extra)
assert fits and size == full == max(10, round(source_size)), "a translation that fits is not as big as the source: %r of %r" % (size, full)
assert 1 <= len(text_lines) <= 2 and bases == rows[:len(text_lines)], "its lines are not on the source's rows: %r, %r" % (bases, rows)
assert "".join(text_lines).replace(" ", "") == fair[6].replace(" ", "") and new_cover == cover and new_area == area
long = "书展三天均为上午九点至晚上七点开放，闭馆前半小时停止入场，网上购买的门票整个周末均可使用，十二岁以下儿童免费入场。" * 2
memo2 = begun()
fair2 = render._what(img, block([FAIR1, FAIR2], long), by_id, framed, memo2)
w2 = render._where(img, px, lines, memo2, fair2[0], fair2[1], fair2[2], fair2[7])
t2, lines2, size2, bases2, fits2, cover2, area2, full2 = render._fit_in(
    lines, img.height, memo2, fair2[0], [FAIR1, FAIR2], fair2[5], fair2[6], w2[7], w2[0], w2[9], w2[3], w2[8], w2[10], w2[11], w2[12], w2[13],
    w2[5], w2[4], w2[15])
assert size2 < full2 and len(lines2) > 2, "a translation of four times the length is written as big, in as few lines: %r of %r, %d lines" % (size2, full2, len(lines2))
assert len(bases2) == len(lines2) and all(b > a for a, b in zip(bases2, bases2[1:])), bases2
assert cover2[1] == w2[0][1] and cover2[3] <= lines[DOORS].box[1], "what is covered for it reaches the text below: %r" % (cover2,)
print("3 OK _fit_in")

# 4 ---- _put: where the lines begin
left, middle_x, put_cover, put_bases, put_more = render._put(memo, fair[0], fair[1], fair[3], fair[4], text_lines, rows, bases, cover, more, area,
                                                             center_x, centered, size, bold, extra, label, fits, full)
assert left == area[0] and middle_x is None and put_cover == cover and put_bases == bases, "running text does not begin at the left of its room"
assert FAIR1 not in memo["ends"], "where a paragraph ends is noted as if it were a single line"
d = render._where(img, px, lines, memo, doors[0], doors[1], doors[2], doors[7])
dt, dlines, dsize, dbases, dfits, dcover, darea, dfull = render._fit_in(
    lines, img.height, memo, doors[0], [DOORS], doors[5], doors[6], d[7], d[0], d[9], d[3], d[8], d[10], d[11], d[12], d[13], d[5], d[4], d[15])
dleft, dmiddle, dcover, dbases, dmore = render._put(memo, doors[0], doors[1], doors[3], doors[4], dlines, d[7], dbases, dcover, d[6], darea,
                                                    d[14], d[5], dsize, d[3], d[15], d[11], dfits, dfull)
assert dmiddle == d[14], "a line in the middle of its row is not set about the middle: %r, %r" % (dmiddle, d[14])
wide = render._length(render._font(dsize, d[3]), dlines[0], d[15])
assert abs(memo["ends"][DOORS] - (dmiddle + wide / 2)) < 0.01, "where the single line now ends is not noted"
print("4 OK _put")

# 5 ---- _pieces: what is written, and where
drawn, stamps, pictures, tints = render._pieces(img, memo, doors[1], dt, doors[7], d[7], dbases, dlines, dleft, dmiddle, dsize, d[3], d[15], d[1], d[2])
assert len(drawn) == 1 and not stamps and not pictures and not tints, (drawn, stamps, pictures, tints)
x, base, text, font = drawn[0]
assert text == "九点开门" and base == dbases[0] and abs(x - (dmiddle - wide / 2)) < 0.01, drawn
print("5 OK _pieces")

# 6 ---- _paint: only what was planned, and `parts` says where
parts = []
out = render._paint(img, img.copy(), [(dcover, d[1], d[2], doors[0], dmore, drawn, stamps, pictures, False, tints, d[8])], parts)
changed = ImageChops.difference(out, img).getbbox()
assert changed and dcover[0] <= changed[0] and dcover[1] <= changed[1] and changed[2] <= dcover[2] and changed[3] <= dcover[3], \
    "painted outside what was to be covered: %r, %r" % (changed, dcover)
assert len(parts) == 1 and parts[0]["key"] == (DOORS,) and parts[0]["cover"] == dcover and parts[0]["lines"] == drawn
assert parts[0]["bg"] == d[1] and parts[0]["fg"] == d[2] and parts[0]["more"] == list(dmore) and parts[0]["tints"] == {}
print("6 OK _paint")

# 7 ---- the six, one after the other by hand, give the picture render_translation gives
blocks = [block([SAVE], "保存更改"), block([NUMBER], "1.284"), block([MARK, DIGEST], "所有项目的每周摘要"),
          block([FAIR1, FAIR2], long), block([DOORS], "九点开门")]
whole_parts = []
whole = render.render_translation(img, lines, blocks, {}, lang="zh", parts=whole_parts)
memo, plans = begun(), []
for b in [each for b in blocks for each in render._kinds_apart(b, by_id, memo["sizes"])]:
    what = render._what(img, b, by_id, framed, memo)
    if what is None:
        continue
    key, members, beside, alone, moved, source, translation, tags = what
    cover, bg, fg, bold, span, centered, more, rows, source_size, pad, area, label, left_of, before, center_x, extra, right_x = render._where(
        img, px, lines, memo, key, members, beside, tags)
    translation, text_lines, size, bases, fits, cover, area, full = render._fit_in(
        lines, img.height, memo, key, b.line_ids, source, translation, rows, cover, pad, bold, source_size, area, label, left_of, before,
        centered, span, extra)
    put = render._put(memo, key, members, alone, moved, text_lines, rows, bases, cover, more, area, center_x, centered, size, bold, extra,
                      label, fits, full, right_x)
    if put is None:
        continue
    left, middle_x, cover, bases, more = put
    drawn, stamps, pictures, tints = render._pieces(img, memo, members, translation, tags, rows, bases, text_lines, left, middle_x, size, bold,
                                                    extra, bg, fg, right_x)
    plans.append((cover, bg, fg, key, more, drawn, stamps, pictures, bool(alone and moved), tints, source_size))
by_hand_parts = []
by_hand = render._paint(img, img.copy(), plans, by_hand_parts)
keys = [p["key"] for p in by_hand_parts]
assert keys == [p["key"] for p in whole_parts] == [(SAVE,), (MARK, DIGEST), (FAIR1, FAIR2), (DOORS,)], (keys, [p["key"] for p in whole_parts])
assert by_hand.tobytes() == whole.tobytes(), "the six steps by hand and render_translation give two pictures"
print("7 OK the six steps by hand are the whole")
print("OK")
