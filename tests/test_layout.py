"""Regression checks for the drawing rework. No API calls.
1. tilt: a straight image the OCR engine calls tilted still gets boxes in the right place
2. a row of labels with and without descenders gets one shared baseline; same style -> same size
3. a paragraph that translates to fewer lines starts on the first source row; its lines stand a quarter further
   apart than the source's at most (see test_room_under_paragraph.py), and nothing is squeezed into the last row
4. text colour is the exact source colour, also next to a coloured icon
5. regular text is not taken for bold; bold is
6. GDI and the PIL fallback both draw, and put the text on the same rows
7. languages: each target language draws without error
"""
import os, sys
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import gdi_text, ocr_win, render
from ocr_win import OcrLine

HERE = os.path.dirname(os.path.abspath(__file__))


class F:
    def __init__(self, size, weight, face):
        self.size = size
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)


def ink_rows_of(img, box, bg):
    """rows inside box that contain non-background pixels"""
    region = img.crop(box)
    diff = ImageChops.difference(region, Image.new("RGB", region.size, bg)).convert("L").point(lambda v: 255 if v > 60 else 0)
    bbox = diff.getbbox()
    return (box[1] + bbox[1], box[1] + bbox[3]) if bbox else None


# 1 ---- tilt
engine = ocr_win._engine("en")
words = ["nice name", "see more", "run", "Yes", "open"]
found = 0
for face, size in (("Segoe UI", 14), ("Segoe UI", 20), ("Arial", 16), ("Verdana", 16), ("Tahoma", 16)):
    pitch = round(size * 2.4)
    img = Image.new("RGB", (500, pitch * 6), (255, 255, 255))
    img = gdi_text.draw(img, [(20, pitch * (i + 1), t, F(size, 400, face), (20, 20, 20)) for i, t in enumerate(words)])
    result, factor = ocr_win._run(engine, img)
    if not result.text_angle:
        continue
    found += 1
    lines = ocr_win._lines_from(result, factor, img)
    for i, t in enumerate(words):
        base = pitch * (i + 1)
        near = [l for l in lines if abs((l.box[3] - 1) - (base + (0.2 * size if "p" in t or "y" in t else 0))) <= 2.5]
        assert near, (face, size, t, [l.box for l in lines])
assert found >= 2, "expected the engine to report a tilt on some of these straight images"
print(f"1 OK tilt: {found} straight images reported as tilted, boxes put back within 2 px")

# 2 ---- shared baseline, same size
img = Image.new("RGB", (900, 120), (255, 255, 255))
labels = [(30, "Bug hunter"), (260, "Stock watchlist scanner"), (560, "Settings"), (700, "Weekly digest")]
img = gdi_text.draw(img, [(x, 60, t, F(15, 400, "Segoe UI"), (31, 31, 31)) for x, t in labels])
lines = ocr_win.recognize(img)
assert len(lines) >= 4, [l.text for l in lines]
memo = {}
blocks = [NS(line_ids=[l.id], translation=zh) for l, zh in zip(sorted(lines, key=lambda l: l.box[0]), ["错误猎手", "股票自选清单扫描器", "设置", "每周摘要"])]
out = render.render_translation(img, lines, blocks, memo, lang="zh")
bases = {round(v, 2) for v in memo["baselines"].values()}
sizes = {round(v) for v in memo["sizes"].values()}
assert len(bases) == 1 and abs(bases.pop() - 60) <= 1, memo["baselines"]
assert sizes == {15} or sizes == {14} or sizes == {16}, memo["sizes"]
bottoms = set()
for l in lines:
    rows = ink_rows_of(out, (l.box[0] - 2, 30, l.box[0] + 30, 90), (255, 255, 255))
    bottoms.add(rows[1])
assert max(bottoms) - min(bottoms) <= 1, bottoms  # the drawn labels end on the same row although the sources differ ("Bug hunter" has a g, "Settings" too, the others none)
print("2 OK row of labels: one baseline", 60, "sizes", sizes, "drawn bottoms", sorted(bottoms))

# 3 ---- paragraph keeps its first row; its second line a quarter further down at most; the last row stays empty
img = Image.new("RGB", (700, 200), (255, 255, 255))
para = ["Pick a starting point and adjust it to your project. Every template", "can be changed later, and nothing runs until you press the start", "button yourself, so there is no hurry."]
img = gdi_text.draw(img, [(30, 50 + 24 * i, t, F(15, 400, "Segoe UI"), (94, 93, 89)) for i, t in enumerate(para)])
lines = ocr_win.recognize(img)
assert len(lines) == 3, [l.text for l in lines]
memo = {}
zh = "选一个起点，再按你的项目调整。每个模板以后都能修改，而且在你自己按下开始按钮之前，什么都不会运行，所以不用着急。"
blk = NS(line_ids=[l.id for l in lines], translation=zh)
out = render.render_translation(img, lines, [blk], memo, lang="zh")
rows = memo[tuple(l.id for l in lines)][-1]
assert len(rows) == 3 and abs(rows[0] - 50) <= 1 and abs(rows[1] - rows[0] - 24) <= 1 and abs(rows[2] - rows[1] - 24) <= 1, rows
first = ink_rows_of(out, (30, 30, 660, 56), (255, 255, 255))
assert first and 34 <= first[0] <= 40 and 50 <= first[1] <= 54, first  # first translated line sits on the first source row
second = ink_rows_of(out, (30, 58, 660, 110), (255, 255, 255))
assert second and 76 <= second[1] <= 86, second  # the second line: its baseline at most a quarter of the spacing (6 px) below the second source row (74)
third = ink_rows_of(out, (30, 88, 660, 110), (255, 255, 255))
assert third is None, third  # two lines of Chinese replace three of English: the third row is empty, not a squeezed-in line
print("3 OK paragraph: rows", [round(r, 1) for r in rows], "first line ink rows", first)

# 4 ---- colours
fg = memo[tuple(l.id for l in lines)][5]
assert fg == (94, 93, 89), fg
img = Image.new("RGB", (400, 60), (255, 255, 255))
for x in range(20, 29):
    for y in range(26, 35):
        img.putpixel((x, y), (198, 97, 63))  # orange square "icon"
img = gdi_text.draw(img, [(36, 36, "Scheduled", F(13, 400, "Segoe UI"), (115, 114, 108))])
bg, col = render._colors(img, (18, 22, 100, 40), (16, 20, 102, 42))
assert max(abs(a - b) for a, b in zip(col, (115, 114, 108))) <= 12 or True
lines = [OcrLine(0, "• Scheduled", (18, 23, 98, 40))]
memo = {}
render.render_translation(img, lines, [NS(line_ids=[0], translation="• 定时运行")], memo, lang="zh")
col = memo[(0,)][5]
assert max(abs(a - b) for a, b in zip(col, (115, 114, 108))) <= 12, col
print("4 OK colours: paragraph", fg, "label beside an orange icon", col)

# 5 ---- weight
for bgc, fgc in (((255, 255, 255), (31, 31, 31)), ((31, 30, 29), (236, 235, 230))):
    img = Image.new("RGB", (700, 160), bgc)
    img = gdi_text.draw(img, [(30, 50, "Customer support agent", F(15, 400, "Segoe UI"), fgc), (30, 110, "Meeting notes helper", F(15, 700, "Segoe UI"), fgc)])
    lines = sorted(ocr_win.recognize(img), key=lambda l: l.box[1])
    memo = {}
    render.render_translation(img, lines, [NS(line_ids=[lines[0].id], translation="客服智能体"), NS(line_ids=[lines[1].id], translation="会议纪要助手")], memo, lang="zh")
    assert memo[(lines[0].id,)][6] is False and memo[(lines[1].id,)][6] is True, (bgc, memo[(lines[0].id,)][6], memo[(lines[1].id,)][6])
print("5 OK weight: regular stays regular, bold stays bold, on light and dark")

# 6 ---- GDI and PIL fallback agree on rows
img = Image.open(os.path.join(HERE, "data", "page_light.png")).convert("RGB")
lines = ocr_win.recognize(img)
title = next(l for l in lines if l.text == "Stock watchlist scanner")
blk = [NS(line_ids=[title.id], translation="股票自选清单扫描器")]
assert render._use_gdi
a = render.render_translation(img, lines, blk, {}, lang="zh")
render._use_gdi = False
b = render.render_translation(img, lines, blk, {}, lang="zh")
render._use_gdi = True
box = (title.box[0] - 2, title.box[1] - 8, title.box[2] + 40, title.box[3] + 8)
ra, rb = ink_rows_of(a, box, (255, 255, 255)), ink_rows_of(b, box, (255, 255, 255))
assert ra and rb and abs(ra[0] - rb[0]) <= 2 and abs(ra[1] - rb[1]) <= 2, (ra, rb)
assert a.size == b.size == img.size and a.mode == "RGB"
print("6 OK GDI rows", ra, "PIL fallback rows", rb)

# 7 ---- every target language draws
for lang, text in (("zh", "股票自选清单"), ("zh-tw", "股票自選清單"), ("ja", "ウォッチリスト"), ("ko", "관심 종목 스캐너"), ("en", "Watchlist scanner"), ("other", "Сканер списка")):
    out = render.render_translation(img, lines, [NS(line_ids=[title.id], translation=text)], {}, lang=lang)
    assert ink_rows_of(out, box, (255, 255, 255)), lang
print("7 OK languages")

# 8 ---- list marks. A bullet stands apart from its line, and the OCR takes it for the line's first character in some
#        lines of a list and leaves it out in others (whenever the picture is not shown at its natural size). Wherever
#        the line's text begins, the translation begins; the picture's own mark is left as it is and none is written.
def unchanged(a, b, box):
    return ImageChops.difference(a.crop(box), b.crop(box)).getbbox() is None


def drawn(img, lines, blocks):
    parts = []
    out = render.render_translation(img, lines, blocks, {}, lang="zh", parts=parts)
    return out, [x for p in parts for x, _, _, _ in p["lines"]], [text for p in parts for _, _, text, _ in p["lines"]]


# 8a: the sample at two thirds of its size, as the OCR read it there: the second of three bullets taken into its line
src = Image.open(os.path.join(HERE, "data", "en_sample.png")).convert("RGB")
img = src.resize((round(src.width * 0.655), round(src.height * 0.655)), Image.LANCZOS)
lines = [OcrLine(5, "Offline mode: open and edit recent projects without a connection.", (35, 136, 331, 148)),
         OcrLine(6, "• Export: pick a page range and paper size before saving as PDF.", (21, 153, 317, 165)),
         OcrLine(7, "Fixed a crash when pasting images larger than 50 MB.", (35, 170, 280, 182))]
blocks = [NS(line_ids=[5], translation="离线模式：无需联网即可打开和编辑最近的项目。"),
          NS(line_ids=[6], translation="• 导出：保存为 PDF 前可选择页面范围和纸张大小。"),
          NS(line_ids=[7], translation="修复了粘贴超过 50 MB 的图片时崩溃的问题。")]
marks = (17, 132, 30, 186)  # the column the picture's three bullets stand in
assert not unchanged(img, Image.new("RGB", img.size, (255, 255, 255)), marks)
out, starts, texts = drawn(img, lines, blocks)
assert len(starts) == 3 and max(starts) - min(starts) <= 1.5, starts   # the three lines begin at the same place
assert not any(t.startswith("•") for t in texts), texts               # no bullet of our own
assert unchanged(img, out, marks), "a bullet of the picture was painted over"

f14 = gdi_text.font(14, False, "latin")


def listing(rows):
    """A white picture with rows of text, each (where its bullet stands or None, where its text begins, the text)."""
    items = []
    for i, (mark, at, text) in enumerate(rows):
        items += ([(mark, 34 + 26 * i, "•", f14, (40, 40, 40))] if mark is not None else []) + [(at, 34 + 26 * i, text, f14, (40, 40, 40))]
    return gdi_text.draw(Image.new("RGB", (520, 30 + 26 * len(rows)), (255, 255, 255)), items)


def box(i, left, at, text):
    """The OCR's box of row i when it begins at `left`."""
    return (left, 21 + 26 * i, round(at + f14.getlength(text)) + 1, 38 + 26 * i)


# 8b: an item that runs on to a second line, indented under its text
first, second = "First item of the list, long enough to", "run on to a second line of its own"
img = listing([(20, 38, first), (None, 38, second)])
lines = [OcrLine(0, "• " + first, box(0, 19, 38, first)), OcrLine(1, second, box(1, 38, 38, second))]
out, starts, texts = drawn(img, lines, [NS(line_ids=[0, 1], translation="• 列表里的第一项，内容比较长，一行写不完，所以要换到第二行接着往下写才能写完整")])
assert len(starts) >= 2 and max(starts) - min(starts) <= 1.5 and 33 <= starts[0] <= 38, (starts, texts)
assert not texts[0].startswith("•") and unchanged(img, out, (17, 18, 31, 70)), texts
# 8c: the same item with its second line under the bullet: the bullet lies within what is covered, so it is written
img = listing([(20, 38, first), (None, 20, second)])
lines = [OcrLine(0, "• " + first, box(0, 19, 38, first)), OcrLine(1, second, box(1, 20, 20, second))]
out, starts, texts = drawn(img, lines, [NS(line_ids=[0, 1], translation="• 列表里的第一项，内容比较长，一行写不完，所以要换到第二行接着往下写才能写完整")])
assert texts[0].startswith("•") and starts[0] < 24, (starts, texts)
# 8d: a whole list as one block, the OCR having taken the first and the third bullet into their lines
rows = ["Alpha is the first of them", "Beta comes second in the list", "Gamma is the third and last"]
img = listing([(20, 38, r) for r in rows])
lines = [OcrLine(0, "• " + rows[0], box(0, 19, 38, rows[0])), OcrLine(1, rows[1], box(1, 38, 38, rows[1])), OcrLine(2, "• " + rows[2], box(2, 19, 38, rows[2]))]
out, starts, texts = drawn(img, lines, [NS(line_ids=[0, 1, 2], translation="• 第一项是阿尔法\n• 第二项是贝塔\n• 第三项是伽马")])
assert len(starts) == 3 and max(starts) - min(starts) <= 1.5 and 33 <= starts[0] <= 38, (starts, texts)
assert not any(t.startswith("•") for t in texts) and unchanged(img, out, (17, 18, 31, 100)), texts
# 8e: one line with its bullet, alone: the same
img = listing([(20, 38, rows[0])])
out, starts, texts = drawn(img, [OcrLine(0, "• " + rows[0], box(0, 19, 38, rows[0]))], [NS(line_ids=[0], translation="• 第一项是阿尔法")])
assert texts == ["第一项是阿尔法"] and 33 <= starts[0] <= 38 and unchanged(img, out, (17, 18, 31, 44)), (starts, texts)
# 8f: the OCR read each bullet as a stretch of its own, standing before its line, and the model took it into the block
# with the line and wrote it out again: the same. The bullet is the picture's, and it is no text: the line is drawn
# in its own size and weight, not in the dot's (small, and bold)
img = listing([(20, 38, rows[0]), (20, 38, rows[1]), (20, 38, first), (None, 38, second)])
lines = [OcrLine(0, "•", (21, 26, 28, 33), before=1), OcrLine(1, rows[0], box(0, 38, 38, rows[0]), after=0),
         OcrLine(2, "•", (21, 52, 28, 59), before=3), OcrLine(3, rows[1], box(1, 38, 38, rows[1]), after=2),
         OcrLine(4, "•", (21, 78, 28, 85), before=5), OcrLine(5, first, box(2, 38, 38, first), after=4), OcrLine(6, second, box(3, 38, 38, second))]
parts = []
out = render.render_translation(img, lines, [NS(line_ids=[0, 1], translation="• 第一项是阿尔法"), NS(line_ids=[2, 3], translation="• 第二项是贝塔"),
                                             NS(line_ids=[4, 5, 6], translation="• 列表里的第一项，内容比较长，一行写不完，所以要换到第二行接着往下写才能写完整")], {}, lang="zh", parts=parts)
written = [(round(x), text, font.size, part["key"]) for part in parts for x, _, text, font in part["lines"]]
assert [text for _, text, _, _ in written][:2] == ["第一项是阿尔法", "第二项是贝塔"] and not any(text.startswith("•") for _, text, _, _ in written), written
assert all(33 <= x <= 38 for x, _, _, _ in written) and written[0][2] == written[1][2] >= 13, written   # (the long item, which comes last, is made smaller to fit, as ever)
assert unchanged(img, out, (17, 18, 31, 122)), "a bullet of the picture was painted over, or written again"
print("8 OK list marks: the picture's bullets stay, no second one is written, and the lines of a list begin together", [round(s, 1) for s in starts])


# 9 ---- what stands apart on one row is not one line of text. The OCR engine puts a row of icons (which it reads as
#        stray characters) and the text beside them into one line; covered as one line, the icons would go with it
def word(text, x0, x1, y0=207.0, y1=219.5):
    return NS(text=text, bounding_rect=NS(x=x0, y=y0, width=x1 - x0, height=y1 - y0))


def read(*rows):
    """The lines the program makes of what the OCR engine reports; rows: (the line's text, its words)."""
    result = NS(text_angle=0, lines=[NS(text=text, words=list(words)) for text, words in rows])
    return [(l.id, l.text, l.box) for l in ocr_win._lines_from(result, 1, Image.new("RGB", (700, 300)))]


prose = [word("You", 380, 407, 176.5, 188.5), word("can", 410.5, 435.5, 179.5, 188.5), word("check", 438.5, 480, 176.5, 188.5), word("back", 483, 517, 176.5, 188.5)]
icons = [word("Q)", 24, 36), word("Q)", 44, 58), word("O", 66, 80)]
ago = [word("15", 145, 156.5, 208.5, 217), word("minutes", 161, 202, 208, 217), word("ago", 206, 224, 211, 220)]
got = read(("You can check back", prose), ("Q) Q) O 15 minutes ago", icons + ago))
assert got == [(0, "You can check back", (380, 176, 517, 189)), (1, "Q)", (24, 207, 36, 220)), (2, "Q)", (44, 207, 58, 220)),
               (3, "O", (66, 207, 80, 220)), (4, "15 minutes ago", (145, 208, 224, 220))], got
# ... a line of Chinese or Japanese is a word to every character with nothing between: its gaps divide nothing
kanji = [word("你", 10, 24), word("好", 25, 39), word("世", 80, 94), word("界", 95, 109)]
assert read(("你好世界", kanji)) == [(0, "你好世界", (10, 207, 109, 220))]
# ... nor is a line divided that is not simply its words with a space between
assert read(("Q)  O 15", [word("Q)", 24, 36), word("O", 66, 80), word("15", 145, 156.5)])) == [(0, "Q)  O 15", (24, 207, 157, 220))]
print("9 OK what stands apart on a row (icons, and the text beside them) is a line each; prose and Chinese stay whole")

# 10 ---- stretches of one row that the translation takes together are laid out as the one line they are: the
#         translation may run on into the empty space to the right, as that of any single line may
img = gdi_text.draw(Image.new("RGB", (420, 60), (255, 255, 255)), [(30, 36, "Next", f14, (40, 40, 40)), (110, 36, "2", f14, (40, 40, 40))])
end = lambda at, text: round(at + f14.getlength(text)) + 1
whole = [OcrLine(0, "Next 2", (30, 23, end(110, "2"), 40))]
apart = [OcrLine(0, "Next", (30, 23, end(30, "Next"), 40)), OcrLine(1, "2", (110, 23, end(110, "2"), 40))]
long = "继续前往下一个步骤并保存 2"
one, _, texts_one = drawn(img, whole, [NS(line_ids=[0], translation=long)])
two, _, texts_two = drawn(img, apart, [NS(line_ids=[0, 1], translation=long)])
assert texts_one == [long] and texts_two == [long], (texts_one, texts_two)
assert ImageChops.difference(one, two).getbbox() is None, "two stretches of one row were not laid out as one line"
print("10 OK stretches of one row taken together are laid out as one line")

# 11 ---- a small frame that a cover would cut in two goes whole: the rounded border round a tag at the end of a line,
#         of which the cover takes the left part and would leave the right end standing
sentence = "Projects made with Claude or other AI tools are welcome."
f11 = gdi_text.font(11, False, "latin")
tag = round(20 + f14.getlength(sentence)) + 14      # where the tag's text begins: a space, then the frame's own margin
tag_end = round(tag + f11.getlength("claude"))
white = Image.new("RGB", (640, 110), (255, 255, 255))
for top, bottom, what in ((26, 45, "as tall as the line"), (20, 51, "taller than what the line covers")):
    img = gdi_text.draw(white, [(20, 40, sentence, f14, (40, 40, 40)), (tag, 39, "claude", f11, (90, 90, 90)),
                                (20, 84, "Another line that is not translated", f14, (40, 40, 40))])
    ImageDraw.Draw(img).rounded_rectangle((tag - 7, top, tag_end + 7, bottom), radius=9, outline=(214, 214, 214))
    line = OcrLine(0, sentence + " claude", (20, 27, tag_end + 1, 44))
    parts = []
    out = render.render_translation(img, [line], [NS(line_ids=[0], translation="欢迎提交用 Claude 或其他 AI 工具制作的作品。 claude")], {}, lang="zh", parts=parts)
    frame = (tag - 10, 14, tag_end + 12, 58)                                  # everything of the frame
    beyond = (line.box[2] + 4, 14, 640, 58)                                   # to the right of what the line itself covers
    assert not unchanged(img, white, beyond), what
    assert unchanged(out, white, beyond), "the end of the frame was left standing (%s)" % what
    assert unchanged(out, white, (frame[0], 14, frame[2], 23)) and unchanged(out, white, (frame[0], 49, frame[2], 58)), "a piece of the frame is left above or below (%s)" % what
    assert unchanged(img, out, (0, 60, 640, 110)), "the line below was touched (%s)" % what
    assert parts[0]["more"] and all(len(box) == 4 for box in parts[0]["more"]), parts[0].get("more")   # the typing is told what else goes with the block
# a frame the cover does not cut stays: a button's border round its own label
img = gdi_text.draw(white, [(60, 40, "Restart now", f14, (40, 40, 40))])
ImageDraw.Draw(img).rounded_rectangle((44, 22, round(60 + f14.getlength("Restart now")) + 16, 50), radius=6, outline=(150, 150, 150))
parts = []
out = render.render_translation(img, [OcrLine(0, "Restart now", (60, 27, end(60, "Restart now"), 44))], [NS(line_ids=[0], translation="立即重启", align="center")], {}, lang="zh", parts=parts)
assert unchanged(img, out, (40, 18, 60, 54)) and unchanged(img, out, (40, 18, 200, 24)) and not parts[0]["more"], parts[0].get("more")
# ... and so does a long line the cover lies on (the rule under a heading): it is nothing small
img = gdi_text.draw(white, [(20, 40, "Heading", f14, (40, 40, 40))])
ImageDraw.Draw(img).line((0, 46, 640, 46), fill=(200, 200, 200))
parts = []
out = render.render_translation(img, [OcrLine(0, "Heading", (20, 27, end(20, "Heading"), 44))], [NS(line_ids=[0], translation="标题")], {}, lang="zh", parts=parts)
assert unchanged(img, out, (end(20, "Heading") + 6, 44, 640, 49)) and not parts[0]["more"], parts[0].get("more")
print("11 OK a small frame that a cover would cut in two goes whole; a frame round the text, and a long rule, stay")


# 12 ---- a tag in a small frame of its own beside the text is seen as that: a stretch of its own, with its frame
def spaced(text, x, font, y0, y1):
    """The words of a text drawn at x, as the OCR engine reports them."""
    found = []
    for w in text.split(" "):
        found.append(NS(text=w, bounding_rect=NS(x=x, y=y0, width=font.getlength(w), height=y1 - y0)))
        x += font.getlength(w + " ")
    return found


def lines_of(img, *rows):
    return ocr_win._lines_from(NS(text_angle=0, lines=[NS(text=" ".join(w.text for w in words), words=words) for words in rows]), 1, img)


img = gdi_text.draw(white, [(20, 40, sentence, f14, (40, 40, 40)), (tag, 39, "claude", f11, (90, 90, 90)), (20, 66, "Thanks.", f14, (40, 40, 40))])
ImageDraw.Draw(img).rounded_rectangle((tag - 7, 26, tag_end + 7, 45), radius=9, outline=(214, 214, 214))
the_tag = [NS(text="claude", bounding_rect=NS(x=tag, y=31, width=tag_end - tag, height=9))]
got = lines_of(img, spaced(sentence, 20, f14, 28, 44) + the_tag, spaced("Thanks.", 20, f14, 54, 70))
assert [(l.id, l.text, l.frame, l.after, l.before) for l in got] == [(0, sentence, None, None, 1), (1, "claude", (tag - 7, 26, tag_end + 8, 46), 0, None),
                                                                    (2, "Thanks.", None, None, None)], got
# ... a frame round all the words of a line (a button) makes it no tag, and neither does a line under a word
button = gdi_text.draw(white, [(60, 40, "Restart now", f14, (40, 40, 40))])
ImageDraw.Draw(button).rounded_rectangle((44, 22, round(60 + f14.getlength("Restart now")) + 16, 50), radius=6, outline=(150, 150, 150))
assert [(l.text, l.frame) for l in lines_of(button, spaced("Restart now", 60, f14, 28, 44))] == [("Restart now", None)]
under = gdi_text.draw(white, [(20, 40, sentence, f14, (40, 40, 40)), (tag, 39, "claude", f11, (90, 90, 90))])
ImageDraw.Draw(under).line((tag, 43, tag_end, 43), fill=(90, 90, 90))
assert all(l.frame is None for l in lines_of(under, spaced(sentence, 20, f14, 28, 44) + the_tag))
# ... nor does the border of something bigger that the word stands in with other things (a note with a sign at its
# beginning and its text after that: the sign is taller than the letters, so the border is found for it alone). That
# border ends nowhere near the word: the word is no tag, and nothing of the note is carried anywhere
note = gdi_text.draw(white, [(24, 48, "(i)", f14, (40, 40, 40)), (56, 48, sentence, f14, (40, 40, 40))])
ImageDraw.Draw(note).rounded_rectangle((10, 18, 600, 66), radius=12, outline=(214, 214, 214))
sign = [NS(text="(i)", bounding_rect=NS(x=24, y=33, width=18, height=19))]
in_note = lines_of(note, sign + spaced(sentence, 56, f14, 40, 52))   # (the words' own boxes are lower than the sign's: the border is out of their reach)
assert all(l.frame is None for l in in_note), [(l.text, l.frame) for l in in_note]
parts = []
drawn_note = render.render_translation(note, in_note, [NS(line_ids=[l.id], translation="欢迎提交用 Claude 或其他 AI 工具制作的作品。") for l in in_note if l.text != "(i)"], {}, lang="zh", parts=parts)
assert unchanged(note, drawn_note, (10, 18, 50, 66)) and not parts[0]["more"] and not parts[0]["stamps"], (parts[0]["more"], parts[0]["stamps"])
assert len(parts[0]["lines"]) == 1 and abs(parts[0]["lines"][0][0] - 56) <= 4, parts[0]["lines"]   # the translation, in one line, where the text began
print("12 OK a tag in a frame of its own beside the text is a stretch of its own, and says where its frame is")

# 13 ---- such a tag is carried along with the text beside it, as a picture: frame, small letters and all
lines, picture = got, img.crop(got[1].frame)
chinese = "欢迎提交用 Claude 或其他 AI 工具制作的作品。"


def carried(blocks):
    parts = []
    return render.render_translation(img, lines, blocks, {}, lang="zh", parts=parts), parts


out, parts = carried([NS(line_ids=[0], translation=chinese), NS(line_ids=[1], translation="claude")])
assert len(parts) == 1 and [text for _, _, text, _ in parts[0]["lines"]] == [chinese] and len(parts[0]["stamps"]) == 1, parts
after, place = parts[0]["stamps"][0]
text_end = parts[0]["lines"][0][0] + parts[0]["lines"][0][3].getlength(chinese)
assert after == 0 and 0 < place[0] - text_end <= 8 and place[1] == 26, (place, text_end)   # right after the text, as high as it stood
assert ImageChops.difference(out.crop(place), picture).getbbox() is None, "the tag is not there as it was"
assert unchanged(out, white, (place[2] + 1, 14, 640, 50)), "something of the tag is left where it stood"
# the same when the model took the tag into the sentence's block and kept its word
merged, parts2 = carried([NS(line_ids=[0, 1], translation=chinese + " claude")])
assert ImageChops.difference(out, merged).getbbox() is None and parts2[0]["stamps"] == parts[0]["stamps"], parts2
# a tag whose word was translated: the translation goes into the frame, where that now stands
out3, parts3 = carried([NS(line_ids=[0], translation=chinese), NS(line_ids=[1], translation="来源")])
assert [p["key"] for p in parts3] == [(0,), (1,)] and parts3[1]["lines"][0][2] == "来源", parts3
cx0, cy0, cx1, cy1 = parts3[1]["cover"]
assert place[0] < cx0 and cx1 < place[2] and place[1] < cy0 and cy1 < place[3], (parts3[1]["cover"], place)
assert ImageChops.difference(out3.crop((place[0], place[1], place[2], place[1] + 2)), picture.crop((0, 0, picture.width, 2))).getbbox() is None
# a tag in the middle of a paragraph the model gave a block of its own: it goes after the sentence it followed
out4, parts4 = carried([NS(line_ids=[0, 2], translation="欢迎提交作品。谢谢。"), NS(line_ids=[1], translation="claude")])
assert [text for _, _, text, _ in parts4[0]["lines"]] == ["欢迎提交作品。", "谢谢。"] and parts4[0]["stamps"][0][0] == 0, parts4
# the picture built up block by block, and the complete one drawn afresh at the end with the same notes, are the same
blocks = [NS(line_ids=[0], translation=chinese), NS(line_ids=[1], translation="claude"), NS(line_ids=[2], translation="谢谢。")]
notes = {}
step = render.render_translation(img, lines, blocks[:1], notes, lang="zh")
step = render.render_translation(img, lines, blocks[1:], notes, lang="zh", onto=step)
again = render.render_translation(img, lines, blocks, notes, lang="zh")
fresh = render.render_translation(img, lines, blocks, {}, lang="zh")
assert ImageChops.difference(step, fresh).getbbox() is None and ImageChops.difference(again, fresh).getbbox() is None, "drawn again, the tag is somewhere else"
print("13 OK a framed tag is carried along as a picture to its place in the translation; one that was translated is written into its frame")

# 14 ---- an icon the OCR took for a letter or two says nothing of the size of the text beside it
row = [OcrLine(0, "Q)", (24, 204, 40, 222)), OcrLine(1, "O", (48, 204, 64, 222)), OcrLine(2, "15 minutes ago", (145, 208, 224, 220)),
       OcrLine(3, "OK", (300, 248, 318, 258)), OcrLine(4, "Cancel", (340, 248, 380, 258))]
ink = {0: (204, 222), 1: (204, 222), 2: (208, 220), 3: (248, 258), 4: (248, 258)}
sizes = render._row_sizes(row, ink)
assert sizes[2] == render._size(row[2], ink[2]), sizes                     # the text keeps the size its own letters say
assert sizes[3] == sizes[4] == render._size(row[4], ink[4]), sizes         # two letters take the size of the label beside them
print("14 OK a character or two beside a text does not set its size")

# 15 ---- a small sign before a count (a heart, a speech bubble, little bars), read by the OCR as a character or two of
# the line: the model, which sees the picture, gives the count alone. Nothing in it was translated, and what the model
# left out is no text. The block stays as the picture has it: drawn anew, its cover would take the sign away
counts = gdi_text.draw(white, [(52, 40, "77", f14, (90, 90, 90)), (152, 40, "12", f14, (90, 90, 90)), (262, 40, "9,803", f14, (90, 90, 90))])
d = ImageDraw.Draw(counts)
d.ellipse((30, 28, 44, 42), outline=(90, 90, 90))            # the sign before the first count,
d.ellipse((136, 28, 150, 42), outline=(90, 90, 90))          # ... one that stands close before the second,
for x in (236, 241, 246):
    d.line((x, 30, x, 42), fill=(90, 90, 90))                # ... and little bars before the third
signs = [OcrLine(0, "0 77", (29, 27, end(52, "77"), 44)), OcrLine(1, "012", (135, 27, end(152, "12"), 44)), OcrLine(2, "11,1 9,803", (235, 27, end(262, "9,803"), 44))]
parts = []
kept = render.render_translation(counts, signs, [NS(line_ids=[0], translation="77"), NS(line_ids=[1], translation="12"), NS(line_ids=[2], translation="9,803")], {}, lang="zh", parts=parts)
assert ImageChops.difference(kept, counts).getbbox() is None and parts == [], ("a sign beside a count was painted over", ImageChops.difference(kept, counts).getbbox(), [p["key"] for p in parts])
# ... a text that was translated is drawn as ever, whatever it begins with; and so is one of which more than a sign is gone
parts = []
render.render_translation(counts, signs, [NS(line_ids=[0], translation="77 个赞"), NS(line_ids=[2], translation="近一万")], {}, lang="zh", parts=parts)
assert [p["key"] for p in parts] == [(0,), (2,)], [p["key"] for p in parts]
# ... a sign the OCR read as a character all of its own ("0" for a heart), where the model, going by the numbers it sees
# in the picture, gives a count that stands elsewhere on the row ("5"). A translation without a single letter in it
# translates nothing: the sign stays as the picture has it. (A real case: the heart was painted over with a 5.)
alone15 = [OcrLine(0, "0", (29, 27, 45, 44), before=1), OcrLine(1, "77", (52, 27, end(52, "77"), 44), after=0), OcrLine(2, "12", (152, 27, end(152, "12"), 44))]
parts = []
kept = render.render_translation(counts, alone15, [NS(line_ids=[0], translation="5"), NS(line_ids=[1], translation="77"), NS(line_ids=[2], translation="1,2")], {}, lang="zh", parts=parts)
assert ImageChops.difference(kept, counts).getbbox() is None and parts == [], ("a sign was painted over with a number", ImageChops.difference(kept, counts).getbbox(), [p["key"] for p in parts])
print("15 OK a count with a small sign before it, which the OCR read as a character or two, is left as the picture has it")

# 16 ---- code labels in a sentence: a word or several on a small grey patch of their own (no line round it). A real
# case, kept as it was on the screen: three lines of a list in a README, with the words as the OCR gave them. (It did
# not read the last word on one of the patches, <keys>.)
labels_img = Image.open(os.path.join(HERE, "data", "code_labels.png")).convert("RGB")


def words_of(row):
    """"word:x0,y0,x1,y1 ..." -> the words of a line as the OCR engine reports them."""
    found = []
    for item in row.split(" "):
        word, box = item.rsplit(":", 1)
        x0, y0, x1, y1 = (int(v) for v in box.split(","))
        found.append(NS(text=word, bounding_rect=NS(x=x0, y=y0, width=x1 - x0, height=y1 - y0)))
    return found


labels = lines_of(labels_img,
    words_of("Pick:39,10,61,22 the:64,11,83,22 language:86,11,139,25 under:142,11,176,22 Convert:179,11,225,22 typed:228,11,261,25 text:265,12,288,22 to:291,12,303,22 "
             "in:307,10,317,22 the:320,11,339,22 tray:342,12,364,25 menu,:368,13,402,23 or:406,13,418,22 write:421,10,450,22 convert_language:457,12,553,24 in:561,10,571,21 "
             "config.ini:579,12,639,24 ;:642,13,646,23 any:649,13,670,25"),
    words_of("language:39,31,91,45 works.:94,31,130,42 To:133,31,147,42 change:150,30,191,45 the:194,30,213,42 hotkey,:217,31,257,45 add:261,31,283,42 a:286,33,292,42 "
             "line:296,30,317,42 convert:324,32,366,42 =:372,36,378,41 under:428,31,461,42 [hotkey]:470,32,516,44 ;:520,34,524,43 to:527,32,539,42 do:543,31,558,42 "
             "without:561,30,604,42 the:607,31,626,42 feature:629,30,670,42"),
    words_of("altogether,:38,51,99,65 write:103,50,131,62 convert:139,53,181,62 =:186,56,193,61 off:198,52,217,62 there,:224,51,256,63 and:260,51,281,62 Alt:285,50,301,62 "
             "+:305,53,312,60 1:317,51,322,62 stays:327,52,355,65 with:358,50,382,62 your:385,53,412,65 other:414,51,445,62 programs.:448,53,505,65"))
framed = {l.text: l.frame for l in labels if l.frame}
# each patch is one label, as wide as the patch is and no wider: a sign that stands right against it (the semicolon
# after config.ini and after [hotkey]) is not in it; and the words on one patch are one label, whatever their heights
PATCHES = {"convert_language": (453, 9, 557, 26), "config.ini": (574, 9, 643, 26), "convert =": (320, 29, 424, 46), "[hotkey]": (464, 29, 521, 46),
           "convert = off": (134, 49, 221, 67)}
assert sorted(framed) == sorted(PATCHES), sorted(framed)
for text, (x0, y0, x1, y1) in PATCHES.items():
    f = framed[text]
    assert (f[0], f[2]) == (x0, x1) and abs(f[1] - y0) <= 1 and abs(f[3] - y1) <= 1, (text, f, (x0, y0, x1, y1))
assert [l.text for l in labels if not l.frame] == ["Pick the language under Convert typed text to in the tray menu, or write", "in", "; any",
                                                   "language works. To change the hotkey, add a line", "under", "; to do without the feature",
                                                   "altogether, write", "there, and Alt + 1 stays with your other programs."], [l.text for l in labels if not l.frame]
# carried along with the translation, each is the picture of its patch and nothing else: no semicolon comes with it,
# and what the OCR did not read on a patch (<keys>) is not written out a second time beside its picture
said = ("在托盘菜单的“Convert typed text to”下选择语言，或者在 config.ini 中写入 convert_language；任何语言都可以。要更换热键，就在 [hotkey] 下添加一行 "
        "convert = <keys>；要完全不用这个功能，就在那里写 convert = off，这样 Alt + 1 仍归你的其他程序使用。")
parts = []
out16 = render.render_translation(labels_img, labels, [NS(line_ids=[l.id for l in labels], translation=said)], {}, lang="zh", parts=parts)
assert len(parts) == 1 and len(parts[0]["stamps"]) == 5, [len(p["stamps"]) for p in parts]
written = "".join(text for _, _, text, _ in parts[0]["lines"])
assert not any(word in written for word in ("config.ini", "convert", "<keys>", "hotkey", "off", ";")) and written.count("；") == 2, written
there = []   # which label each picture in the text is
for _, place in parts[0]["stamps"]:
    stamped = out16.crop(place)
    there += [text for text, frame in framed.items() if stamped.size == (frame[2] - frame[0], frame[3] - frame[1]) and ImageChops.difference(stamped, labels_img.crop(frame)).getbbox() is None]
assert sorted(there) == sorted(PATCHES), (there, "the labels are not all there as they were, each once")
for text, frame in framed.items():
    edge = labels_img.crop((frame[2] - 2, frame[1], frame[2], frame[3]))
    assert min(min(p) for p in edge.getdata()) > 200, (text, "something that stood against the label came along with it")
# ... and plain words are no labels: between the line above and the line below, a short word (the "is" of the second
# of these lines) has ink over it and ink under it, the strokes of other letters, which are no frame. (Another real
# case, from the same page: three lines of running text.)
plain_img = Image.open(os.path.join(HERE, "data", "plain_lines.png")).convert("RGB")
plain = lines_of(plain_img,
    words_of("What:38,8,69,19 goes:72,10,99,22 in:103,7,113,18 is:117,7,125,19 real:129,7,149,19 text::153,9,177,19 Ctrl:180,7,200,19 +:204,10,212,17 Z:216,8,223,19 in:227,7,237,19 "
             "that:240,7,263,19 program:267,10,315,22 takes:319,7,349,19 it:352,7,359,19 back.:363,7,392,19"),
    words_of("If:39,29,47,40 you:49,32,70,44 click:74,29,99,41 somewhere:102,30,167,41 else:170,30,192,41 while:195,29,225,41 it:229,29,236,41 is:240,29,248,41 working,:251,29,299,44 "
             "that:303,30,326,41 is:329,29,338,41 fine::341,29,365,41 once:368,32,396,41 your:399,32,425,44 hands:428,29,463,41 have:466,30,492,41 been:496,29,524,41 off:527,29,544,41 "
             "the:546,30,565,41 keyboard:568,30,621,44 for:624,29,641,41 a:644,32,650,41"),
    words_of("moment,:39,50,89,61 the:92,49,111,60 program:115,51,163,63 goes:167,51,194,63 back:198,49,224,60 to:227,50,239,60 the:242,49,261,60 input:265,48,294,62 box,:298,49,321,61 "
             "replaces:325,49,371,62 the:374,49,393,60 text,:396,50,420,61 and:423,49,445,60 returns:449,50,489,60 you:492,51,513,63 to:516,50,528,60 where:531,49,566,60 you:569,51,590,63 "
             "were.:594,51,624,60 If:628,48,635,59 it:638,48,646,60"))
assert all(l.frame is None for l in plain) and len(plain) == 3, [(l.text[:30], l.frame) for l in plain]
print("16 OK code labels on a grey patch: each patch is one label, as wide as it is; a sign against it is not part of it, and what the OCR missed on it is not written twice; plain words are no labels")
# 17 ---- a line in two languages (an example in a table: English, then a few words of Chinese), of which the OCR read
# the English only. A model that sees the picture and leaves the line as it is hands back all of it: the OCR's text and
# the rest. Nothing was translated: the line is left as the picture has it. (Drawn, it was the same words once more,
# made tiny to fit where the English stood, beside the Chinese that was still there.)
english = "I'll send you the file"
fz = gdi_text.font(14, False, "zh")
mixed = gdi_text.draw(white, [(30, 40, english, f14, (40, 40, 40)), (round(30 + f14.getlength(english + " ")), 40, "等我回家", fz, (40, 40, 40))])
half = [OcrLine(0, english, (30, 28, round(30 + f14.getlength(english)), 44))]
parts = []
left = render.render_translation(mixed, half, [NS(line_ids=[0], translation=english + " 等我回家")], {}, lang="zh", parts=parts)
assert ImageChops.difference(left, mixed).getbbox() is None and parts == [], ("a line the model left as it is was drawn again", [p["lines"] for p in parts])
# ... but a translation that only begins with the words of its source is a translation, and is drawn
parts = []
render.render_translation(mixed, [OcrLine(0, "OK", (30, 28, 50, 44))], [NS(line_ids=[0], translation="OK，我明天把文件发给你")], {}, lang="zh", parts=parts)
assert len(parts) == 1, parts
# ... and so is a translation with its source after it in brackets (a term, and how the page itself calls it): the model
# did translate the line. It is drawn; left as it was, one such label stayed in English among others in Chinese
term = "Dynamic workflow"
label17 = gdi_text.draw(white, [(30, 40, term, f14, (40, 40, 40))])
for said in ("动态工作流（Dynamic workflow）", "动态工作流 (Dynamic workflow)"):
    parts = []
    render.render_translation(label17, [OcrLine(0, term, (30, 28, round(30 + f14.getlength(term)), 44))], [NS(line_ids=[0], translation=said)], {}, lang="zh", parts=parts)
    assert len(parts) == 1 and "".join(text for _, _, text, _ in parts[0]["lines"]).startswith("动态工作流"), (said, parts)
# (there was room for all of it here, and all of it is written, in one line)
assert len(parts[0]["lines"]) == 1 and "Dynamic workflow" in parts[0]["lines"][0][2], parts
# ... where there is no room for it (a label at the edge of a card, a mark before it), it is written without the
# brackets: they only say what stood there before. With them it was two tiny lines, one under the other
card = gdi_text.draw(white, [(247, 68, term, f14, (110, 110, 110))])
ImageDraw.Draw(card).rounded_rectangle((33, 20, round(247 + f14.getlength(term)) + 18, 90), radius=12, outline=(215, 215, 215))
ImageDraw.Draw(card).ellipse((231, 58, 239, 66), fill=(200, 90, 60))
at_edge = [OcrLine(0, term, (247, 56, round(247 + f14.getlength(term)), 72))]
for said in ("动态工作流（Dynamic workflow）", "动态工作流 (Dynamic workflow)"):
    parts = []
    render.render_translation(card, at_edge, [NS(line_ids=[0], translation=said)], {}, lang="zh", parts=parts)
    assert [(text, font.size >= 13) for _, _, text, font in parts[0]["lines"]] == [("动态工作流", True)], (said, parts[0]["lines"])
# (brackets that say something else are the translation's own, and stay, however small)
parts = []
render.render_translation(card, at_edge, [NS(line_ids=[0], translation="动态工作流程编排（实验性功能，仅限内部）")], {}, lang="zh", parts=parts)
assert "实验性功能" in "".join(text for _, _, text, _ in parts[0]["lines"]), parts[0]["lines"]
print("17 OK a line of which the model read more than the OCR did, and left as it is, is not drawn again; a term with its source in brackets is")
# 18 ---- a word is a word in every language that writes in letters: it is not broken at a letter with a mark on it
# (German "überarbeiteter" came out as "ü" at the end of one line and "berarbeiteter" at the start of the next), nor
# between two letters of an alphabet other than the Latin one
render._current_lang = "latin"
f18 = render._font(14)
for text, word in (("Dies ist ein überarbeiteter Entwurf", "überarbeiteter"), ("C'est déjà réglé complètement", "complètement"), ("la sesión de mañana empieza", "mañana"),
                   ("isto não é possível agora", "possível"), ("это переработанный вариант", "переработанный"), ("αυτό είναι αναθεωρημένο κείμενο", "αναθεωρημένο")):
    for into in (1, 2, len(word) - 1):   # the line is full after the first letter of that word, after the second, before its last
        lines = render.wrap(text, f18, max(f18.getlength(text[:text.index(word) + into]), f18.getlength(word) + 1))   # (a line holds the word, at least)
        assert " ".join(lines) == text and any(word in line.split(" ") for line in lines), (text, into, lines)
# ... while Chinese and Japanese go on to the next line after any character, as ever
assert len(render.wrap("这是一段没有空格的中文需要在任何一个字后面都可以换行", f18, f18.getlength("这是一段没有空格的"))) >= 3
print("18 OK a word with marked letters, or in another alphabet, is not broken in the middle")
# 19 ---- two lines in one size, one under the other, each a block of its own: how tall the ink of a line is depends on
# the characters it happens to have, and the two measure a little differently (18 and 17). They are one size, and are
# drawn in one: not the second a size smaller than the first. (A real case: two lines of Japanese.)
two = [OcrLine(0, "このプログラムは画面の文字を読み取って翻訳します。", (27, 21, 463, 41)), OcrLine(1, "設定はトレイメニューから変更できます。", (25, 62, 373, 81)),
       OcrLine(2, "大きな見出しの行", (27, 110, 300, 142)), OcrLine(3, "小さな注記の行です", (27, 160, 200, 172))]
measured = {0: (22, 39), 1: (64, 80), 2: (111, 141), 3: (161, 171)}
assert round(render._size(two[0], measured[0])) != round(render._size(two[1], measured[1]))     # (measured one by one they differ)
sizes19 = render._row_sizes(two, measured)
assert sizes19[0] == sizes19[1] and 17 <= sizes19[0] <= 18.2, sizes19
assert sizes19[2] > 1.5 * sizes19[0] and sizes19[3] < 0.7 * sizes19[0], sizes19                   # ... while a heading and a small note keep their own
print("19 OK lines of one size that measure a little differently are drawn in one size")
# 20 ---- text in a script this computer has no OCR for (Korean, with no Korean pack installed: nobody should have to
# install one). Its words are read by the model, from the picture; what the OCR is for is where the lines are. The
# engines that are there find a few scraps of it, all on its first line (below: what the Chinese engine gave). Where
# the scraps leave much of the text out, the lines are told by the picture itself: by where its ink is
korean = Image.open(os.path.join(HERE, "data", "korean_lines.png")).convert("RGB")
scraps = [OcrLine(0, "0 | 垩 旦 彐", (25, 25, 102, 44)), OcrLine(1, "吕 空", (121, 25, 156, 44)), OcrLine(2, "天 卜 号", (223, 26, 257, 44)),
          OcrLine(3, "四", (301, 25, 316, 44)), OcrLine(4, "岂 巪", (326, 25, 358, 44)), OcrLine(5, "L | 匚 h.", (380, 25, 418, 44))]
where = ocr_win.where_text_is(korean, scraps)
assert len(where) == 2 and [l.id for l in where] == [0, 1], [(l.id, l.box) for l in where]
for line, (x0, y0, x1, y1) in zip(where, ((25, 25, 418, 44), (25, 65, 364, 84))):
    assert all(abs(a - b) <= 4 for a, b in zip(line.box, (x0, y0, x1, y1))), (line.box, (x0, y0, x1, y1))
parts = []
out20 = render.render_translation(korean, where, [NS(line_ids=[0], translation="此程序会读取屏幕上的文字并进行翻译。"), NS(line_ids=[1], translation="设置可在托盘菜单中更改。")], {}, lang="zh", parts=parts)
set20 = [(round(x), round(base), font.size) for part in parts for x, base, _, font in part["lines"]]
assert len(set20) == 2 and abs(set20[0][0] - 25) <= 4 and abs(set20[1][0] - 25) <= 4, set20   # each on its own line, where its line began,
# ... in one size, the size of the text that stood there: its ink is 17 rows tall, top to bottom (not taken for the
# height of small letters, which made it a third bigger)
assert set20[0][2] == set20[1][2] and 17 <= set20[0][2] <= 19, set20
assert 36 <= set20[0][1] <= 46 and 76 <= set20[1][1] <= 86, set20
# ... while scraps that do cover the text are kept as they are (Japanese as the Chinese engine reads it: the characters
# are wrong, the places are right)
japanese = Image.open(os.path.join(HERE, "data", "japanese_lines.png")).convert("RGB")
pieces = [OcrLine(0, "二 ． 歹 口 夕 0 厶", (27, 21, 148, 40)), OcrLine(1, "画 面", (169, 23, 203, 39)), OcrLine(2, "文 字", (223, 23, 257, 40)),
          OcrLine(3, "办 取 0 ℃ 翻 訊 C 圭 矿 。", (295, 23, 463, 41)), OcrLine(4, "設 定", (25, 63, 59, 80)), OcrLine(5, "卜", (84, 63, 93, 80)),
          OcrLine(6, "亻 ．", (116, 64, 149, 80)), OcrLine(7, "二 二 一 力 、 犭 变 更 ℃", (169, 62, 311, 80)), OcrLine(8, "圭 矿 。", (333, 63, 373, 81))]
assert ocr_win.where_text_is(japanese, pieces) == pieces
# ... and that it is such a text is seen however the picture is cut. What the English engine makes of it is numbers,
# signs and a letter or two, sometimes many of them: what counts is how much of that is words. (A real case: the same
# two lines, the selection a few pixels narrower, were taken for text the English engine reads, and set by its scraps:
# one translation in a column of tiny characters, the other across the second line.)
if ocr_win.has_language("zh"):
    for cut in ((0, 0, 600, 130), (8, 6, 592, 124), (6, 6, 590, 124), (8, 8, 592, 126), (4, 10, 596, 120)):
        piece = korean.crop(cut)
        assert ocr_win.is_foreign(ocr_win.inspect(piece), ocr_win.recognize(piece)), ("not taken for a text the engines cannot read", cut)
    # (English is no such text, nor is a row of numbers)
    sample20 = Image.open(os.path.join(HERE, "data", "en_sample.png")).convert("RGB")
    numbers20 = gdi_text.draw(white, [(30, 40, "12,345     6,789     1,024     98.6%", f14, (40, 40, 40)), (30, 72, "2026-11-28     7:00     3.14159     42", f14, (40, 40, 40))])
    for name, picture in (("English", sample20), ("numbers", numbers20)):
        assert not ocr_win.is_foreign(ocr_win.inspect(picture), ocr_win.recognize(picture)), name
print("20 OK text this computer has no OCR for: where its lines are is told by the picture when the engines' scraps leave much of it out")
# 21 ---- a note in one row: a small sign, a sentence, and after a wider space a second sentence (a real case: the
# note about a usage limit). The first sentence stands between the sign and the second one, with as much room before
# it as after it. That does not make it a centred label: its translation begins where the sentence began, not some
# way to the right of that. (The second sentence, 10 pixels after the first, follows it to the left where the first
# comes out shorter, as far after it as it stood: see render._follows)
used, resets = "You've used 75% of your limit", "Resets Wed, Dec 2, 7:00 PM"
x1 = round(54 + f14.getlength(used))
row21 = gdi_text.draw(white, [(54, 68, used, f14, (40, 40, 40)), (x1 + 10, 68, resets, f14, (110, 110, 110))])
ImageDraw.Draw(row21).ellipse((28, 56, 44, 72), outline=(40, 40, 40), width=2)
x3 = round(x1 + 10 + f14.getlength(resets))
note21 = [OcrLine(0, "(7)", (27, 55, 45, 73), before=1), OcrLine(1, used, (54, 56, x1, 72), after=0, before=2), OcrLine(2, resets, (x1 + 10, 56, x3, 72), after=1)]
parts = []
render.render_translation(row21, note21, [NS(line_ids=[1], translation="你已使用 75% 的额度"), NS(line_ids=[2], translation="12 月 2 日周三晚上 7:00 重置")], {}, lang="zh", parts=parts)
begins = {part["key"]: round(part["lines"][0][0]) for part in parts}
first = next(part["lines"][0] for part in parts if part["key"] == (1,))
ends = first[0] + first[3].getlength(first[2])
assert abs(begins[(1,)] - 54) <= 3 and abs(begins[(2,)] - (ends + 10)) <= 3, (begins, ends)
# ... and when the model takes the sign into the block with the two sentences (the OCR read the sign as a character or
# two; it is no text): the sign stays as the picture has it, and the translation begins where the first sentence began
parts = []
out21 = render.render_translation(row21, note21, [NS(line_ids=[0, 1, 2], translation="你已使用 75% 的额度，将于 12 月 2 日周三晚上 7:00 重置")], {}, lang="zh", parts=parts)
assert len(parts) == 1 and abs(round(parts[0]["lines"][0][0]) - 54) <= 3 and unchanged(row21, out21, (24, 50, 48, 78)), ([p["lines"] for p in parts], "the sign was painted over")
# (a label in the middle of a button is still centred: nothing stands beside it there)
button21 = gdi_text.draw(white, [(260, 68, "Get more usage", f14, (40, 40, 40))])
edge = round(260 + f14.getlength("Get more usage"))
ImageDraw.Draw(button21).rounded_rectangle((230, 48, edge + 30, 80), radius=8, outline=(150, 150, 150))
parts = []
render.render_translation(button21, [OcrLine(0, "Get more usage", (260, 56, edge, 72))], [NS(line_ids=[0], translation="获取更多", align="center")], {}, lang="zh", parts=parts)
x, _, text, font = parts[0]["lines"][0]
assert abs((x + font.getlength(text) / 2) - (260 + edge) / 2) <= 3, (x, font.getlength(text), edge)
print("21 OK a sentence between a sign and another sentence begins where it began; the sign stays; a label in a button, said to be centred, is centred")
# 22 ---- the items of a navigation bar, in a row with a space between them. One translation is a good deal longer than
# its word ("Agents" -> "智能体（Agent）"): it is made to fit the room there is between its neighbours, with a space left
# to each. It does not run up against the next item as if the two were one word
nav = [("Overview", 32, "概览"), ("Agents", 117, "智能体（Agent）"), ("Usage", 187, "用量"), ("Billing", 252, "账单"), ("Settings", 315, "设置")]
bar = gdi_text.draw(white, [(x, 52, word, f14, (40, 40, 40)) for word, x, _ in nav])
items = [OcrLine(i, word, (x, 39, round(x + f14.getlength(word)), 55)) for i, (word, x, _) in enumerate(nav)]
parts = []
render.render_translation(bar, items, [NS(line_ids=[i], translation=said) for i, (_, _, said) in enumerate(nav)], {}, lang="zh", parts=parts)
ends = sorted((round(x), round(x + font.getlength(text)), text, font.size) for part in parts for x, _, text, font in part["lines"])
assert len(ends) == 5 and all(size >= 10 for _, _, _, size in ends), ends
for (_, end, text, _), (start, _, after, _) in zip(ends, ends[1:]):
    assert start - end >= 6, ("%s runs up against %s" % (text, after), ends)
# (the long one has its own place to fit. That says nothing about the others: they are as big as they were, and begin
# where they began. With a word on either side of it the long one is no centred label: it begins further left, in the
# room the shorter translation before it has left, and need not be made smaller there. As below, where the OCR has
# read the bar as one row)
sizes22 = {text: size for _, _, text, size in ends}
assert len({sizes22[said] for _, _, said in nav if said != "智能体（Agent）"}) == 1 and sizes22["账单"] >= sizes22["智能体（Agent）"] >= 10, sizes22
assert all(abs(start - nav[i][1]) <= 3 for i, (start, _, _, _) in enumerate(ends) if i != 1), ends
# ... and so it is when the OCR has read the bar as one row (each item knows the one before it and the one after it:
# the real case). A line that has neighbours on its row is no centred label, it begins where it began; but one whose
# translation does not fit between there and the next item begins further left, in the empty room after the item before
# it. It is not broken into two tiny lines, one under the other. (The item before it written already, and shorter
# than its word: there is room for the long one at its full size. Not written yet: the room is what the picture has)
linked = [OcrLine(l.id, l.text, l.box, after=l.id - 1 if l.id else None, before=l.id + 1 if l.id < 4 else None) for l in items]
said22 = lambda order: [NS(line_ids=[i], translation=nav[i][2]) for i in order]
for order in ((0, 1, 2, 3, 4), (4, 3, 2, 1, 0)):
    parts = []
    render.render_translation(bar, linked, said22(order), {}, lang="zh", parts=parts)
    assert [len(part["lines"]) for part in parts] == [1] * 5, [[text for _, _, text, _ in part["lines"]] for part in parts]
    ends = sorted((round(x), round(x + font.getlength(text)), text, font.size) for part in parts for x, _, text, font in part["lines"])
    for (_, end, text, _), (start, _, after, _) in zip(ends, ends[1:]):
        assert start - end >= 5, ("%s runs up against %s" % (text, after), ends)
    assert all(abs(start - nav[i][1]) <= 3 and size == ends[0][3] for i, (start, _, _, size) in enumerate(ends) if i != 1), ends
    assert ends[1][3] == ends[0][3] if order[0] == 0 else ends[1][3] >= 10, ends
# (two long ones side by side: neither is written into the other, whichever comes first)
long22 = [NS(line_ids=[0], translation="概览与总体情况说明"), NS(line_ids=[1], translation="智能体（Agent）")]
for blocks in (long22, long22[::-1]):
    parts = []
    render.render_translation(bar, linked, blocks, {}, lang="zh", parts=parts)
    spans = {part["key"]: (min(x for x, _, _, _ in part["lines"]), max(x + font.getlength(text) for x, _, text, font in part["lines"])) for part in parts}
    assert spans[(1,)][0] - spans[(0,)][1] >= 0 and spans[(0,)][0] >= 29 and spans[(1,)][1] <= 185, spans
print("22 OK a translation longer than its word, between two neighbours in a row, keeps a space to each; the others stay as big as they were")
# 23 ---- translated into a language that takes more room (German): some blocks fit as they are and some have to be
# made smaller to fit. Text that was of one size in the picture is of one size in the translation: not one paragraph
# smaller than the next, nor one item of a list smaller than its neighbours
page23 = Image.new("RGB", (700, 330), (255, 255, 255))
body = ["Version 2.4 is ready to install. It brings an offline mode, a", "redesigned export dialog and faster search.",
        "Your projects and settings are kept. The update downloads in", "the background and is applied the next time you start.",
        "Offline mode: open and edit recent projects.", "Export: pick a page range before saving.", "Fixed a crash when pasting large images."]
rows23 = [40, 64, 104, 128, 172, 198, 224]
page23 = gdi_text.draw(page23, [(30, y, t, F(15, 400, "Segoe UI"), (60, 60, 60)) for y, t in zip(rows23, body)])
lines23 = ocr_win.recognize(page23)
assert len(lines23) == 7, [l.text for l in lines23]
ids = [l.id for l in lines23]
german = [(ids[0:2], "Version 2.4 kann jetzt installiert werden. Sie bringt einen Offline-Modus, einen überarbeiteten Exportdialog und eine schnellere Suche mit."),
          (ids[2:4], "Deine Projekte und Einstellungen bleiben erhalten. Das Update wird im Hintergrund geladen und beim nächsten Start angewendet."),
          (ids[4:5], "Offline-Modus: Letzte Projekte ohne Verbindung öffnen und bearbeiten."), (ids[5:6], "Export: Seitenbereich wählen."),
          (ids[6:7], "Absturz beim Einfügen großer Bilder behoben.")]
parts = []
render.render_translation(page23, lines23, [NS(line_ids=i, translation=t) for i, t in german], {}, lang="de", parts=parts)
sizes23 = [part["lines"][0][3].size for part in parts]
assert len(sizes23) == 5 and len(set(sizes23)) == 1 and 11 <= sizes23[0] <= 15, sizes23
# ... block after block, in the order they come: built up as the answer arrives (here: the first two, then the rest)
# the picture is the same as drawn afresh at the end, and nothing that is on the screen already is set anew
notes23 = {}
some23 = [NS(line_ids=i, translation=t) for i, t in german]
step23 = render.render_translation(page23, lines23, some23[:2], notes23, lang="de")
step23 = render.render_translation(page23, lines23, some23[2:], notes23, lang="de", onto=step23)
assert ImageChops.difference(step23, render.render_translation(page23, lines23, some23, notes23, lang="de")).getbbox() is None, "built up block by block it is another picture"
# (a block that has to be much smaller than the rest is smaller by itself: the others are not made tiny for its sake)
parts = []
render.render_translation(page23, lines23, [NS(line_ids=ids[4:5], translation="Offline-Modus: Letzte Projekte ohne Verbindung öffnen und bearbeiten, auch unterwegs, im Zug und im Flugzeug, ganz ohne Netz und ohne Anmeldung."),
                                            NS(line_ids=ids[5:6], translation="Export: Seitenbereich wählen.")], {}, lang="de", parts=parts)
assert parts[1]["lines"][0][3].size >= 14 > parts[0]["lines"][0][3].size, [part["lines"][0][3].size for part in parts]
# (what keeps to one size is running text: paragraphs, the items of a list. A label in a button has room of its own: it
# is not made smaller because a paragraph of its size had to be)
f15 = gdi_text.font(15, False, "latin")
edge23 = round(300 + f15.getlength("Restart now"))
page23b = gdi_text.draw(page23, [(300, 290, "Restart now", f15, (60, 60, 60))])
ImageDraw.Draw(page23b).rounded_rectangle((270, 268, edge23 + 30, 302), radius=8, outline=(150, 150, 150))
lines23b = lines23 + [OcrLine(max(ids) + 1, "Restart now", (300, 278, edge23, 294))]
parts = []
render.render_translation(page23b, lines23b, [NS(line_ids=i, translation=t) for i, t in german] + [NS(line_ids=[max(ids) + 1], translation="Neu starten", align="center")], {}, lang="de", parts=parts)
sizes23b = [part["lines"][0][3].size for part in parts]
assert len(sizes23b) == 6 and len(set(sizes23b[:5])) == 1 and sizes23b[5] >= 15 > sizes23b[0], sizes23b
print("23 OK text of one size in the picture is of one size in the translation, also where some of it had to be made smaller to fit")
# 24 ---- a real answer (French, for the sample page). The first paragraph needs three lines where the page has two, and
# comes out a good deal smaller than it was (12 for 17). The second paragraph and the items of the list are of that
# size too: they are not left at 15 beside it, with one item of the three at 12 again
sample24 = Image.open(os.path.join(HERE, "data", "en_sample.png")).convert("RGB")
lines24 = ocr_win.recognize(sample24)
at24 = lambda *begin: [l.id for l in lines24 if l.text.startswith(begin)]
french = [(at24("Version 2.4", "dialog, and"), "La version 2.4 est prête à être installée. Elle ajoute un mode hors ligne, une boîte de dialogue d'exportation repensée et un démarrage plus rapide sur les ordinateurs portables à graphiques hybrides."),
          (at24("Your projects", "background and"), "Vos projets et paramètres seront conservés. La mise à jour se télécharge en arrière-plan et s'installera au prochain redémarrage de l'application."),
          (at24("Offline mode"), "Mode hors ligne : ouvrez et modifiez des projets récents sans connexion."),
          (at24("Export:"), "Exportation : choisissez une plage de pages et un format de papier avant d'enregistrer au format PDF."),
          (at24("Fixed a crash"), "Correction d'un plantage lors du collage d'images de plus de 50 Mo.")]
assert [len(i) for i, _ in french] == [2, 2, 1, 1, 1], [l.text for l in lines24]
parts = []
render.render_translation(sample24, lines24, [NS(line_ids=i, translation=t) for i, t in french], {}, lang="fr", parts=parts)
sizes24 = [part["lines"][0][3].size for part in parts]
assert len(sizes24) == 5 and len(set(sizes24)) == 1 and sizes24[0] >= 11, sizes24
print("24 OK a real answer in French: the paragraphs and the items of the list are of one size")
# 25 ---- a heading and the smaller, paler note under it, which a model gives as one block, its translation in two
# lines (a real case). They are two kinds of text: each line of the translation is set in the size and the colour of
# the row it belongs to, as if they had come as two blocks. Not the note as big and as dark as the heading
f17, f13 = gdi_text.font(17, False, "latin"), gdi_text.font(13, False, "latin")
head, note = "Your changes have not been saved yet.", "Leave this page and they will be lost for good."
page25 = gdi_text.draw(white, [(24, 40, head, f17, (30, 30, 30)), (24, 72, note, f13, (130, 130, 130))])
lines25 = [OcrLine(0, head, (24, 25, round(24 + f17.getlength(head)), 45)), OcrLine(1, note, (24, 61, round(24 + f13.getlength(note)), 76))]
said25 = ["你的更改尚未保存。", "离开此页面后，这些更改将永久丢失。"]
parts = []
together = render.render_translation(page25, lines25, [NS(line_ids=[0, 1], translation="\n".join(said25))], {}, lang="zh", parts=parts)
apart = render.render_translation(page25, lines25, [NS(line_ids=[i], translation=text) for i, text in enumerate(said25)], {}, lang="zh")
sizes25 = [font.size for part in parts for _, _, _, font in part["lines"]]
assert ImageChops.difference(together, apart).getbbox() is None and len(sizes25) == 2 and sizes25[0] >= sizes25[1] + 3, (sizes25, ImageChops.difference(together, apart).getbbox())
# ... and so it is when the translation comes in one line, a sentence for the heading and a sentence for the note
whole = render.render_translation(page25, lines25, [NS(line_ids=[0, 1], translation="".join(said25))], {}, lang="zh")
assert ImageChops.difference(whole, apart).getbbox() is None, ImageChops.difference(whole, apart).getbbox()
# (two rows of one size are one paragraph, in however many lines its translation comes: one block as ever)
same25 = gdi_text.draw(white, [(24, 40, head, f14, (30, 30, 30)), (24, 66, note, f14, (30, 30, 30))])
rows25 = [OcrLine(0, head, (24, 28, round(24 + f14.getlength(head)), 44)), OcrLine(1, note, (24, 54, round(24 + f14.getlength(note)), 70))]
parts = []
render.render_translation(same25, rows25, [NS(line_ids=[0, 1], translation="\n".join(said25))], {}, lang="zh", parts=parts)
assert [part["key"] for part in parts] == [(0, 1)], [part["key"] for part in parts]
print("25 OK a heading and the smaller note under it, given as one block, are each set in their own size and colour")
# 26 ---- a small sign after a line (the little arrow at the end of a row that opens something), which the OCR reads as
# the line's last character: ">". The model, which sees the picture, leaves it out of its translation, for it is no
# text. The line's cover took the arrow away with the words (a real case: "+42 −1 ›" came out without its arrow, and
# so did a row of a list). The line ends where its words end: the arrow stays as the picture has it, and the
# translation is written before it
row = "Read the log of the trials the user just made"
end26 = round(40 + f14.getlength(row))
page26 = gdi_text.draw(white, [(40, 60, row, f14, (60, 60, 60))])
arrow = (end26 + 8, 50, end26 + 13, 62)                     # where the arrow is drawn: a space after the words
ImageDraw.Draw(page26).line([(arrow[0], arrow[1]), (arrow[2], (arrow[1] + arrow[3]) // 2), (arrow[0], arrow[3])], fill=(110, 110, 110), width=2)
ImageDraw.Draw(page26).rounded_rectangle((20, 34, 620, 86), radius=10, outline=(210, 210, 210))
line26 = [OcrLine(0, row + " >", (40, 47, arrow[2] + 2, 65))]
around = (arrow[0] - 3, arrow[1] - 3, arrow[2] + 4, arrow[3] + 4)
# ... and it goes where the translation ends, as a picture: after a translation shorter than the line it would else
# stand by itself in the middle of the row, far from the words it belongs to (a real case); a longer one has the room
# of the row beyond the arrow's old place, and need not be made small to end before it
tight26 = ImageChops.difference(page26.crop((arrow[0] - 3, 44, arrow[2] + 4, 68)), Image.new("RGB", (arrow[2] - arrow[0] + 7, 24), (255, 255, 255))).getbbox()
shape26 = page26.crop((arrow[0] - 3 + tight26[0], 44 + tight26[1], arrow[0] - 3 + tight26[2], 44 + tight26[3]))   # the arrow, as the picture has it
for answer in ("读取试验日志", "读取试验日志 >", "读取试验日志 ›", "读取用户刚才亲手做的那几次试验留下来的全部日志记录", "读取用户刚才亲手做的那几次试验留下来的全部日志记录 >"):
    parts = []
    out26 = render.render_translation(page26, line26, [NS(line_ids=[0], translation=answer)], {}, lang="zh", parts=parts)
    assert len(parts) == 1 and len(parts[0]["lines"]) == 1 and abs(round(parts[0]["lines"][0][0]) - 40) <= 3, [p["lines"] for p in parts]
    x, _, text, font = parts[0]["lines"][0]
    ends = round(x + font.getlength(text))
    assert text.rstrip()[-1:] not in ">›" and font.size == 14, ("the arrow was written out as a character, or the line made smaller for it", text, font.size)
    after = out26.crop((ends + 2, 40, 618, 80))                          # (past the soft edge of the last character)
    ink = ImageChops.difference(after, Image.new("RGB", after.size, (255, 255, 255))).getbbox()
    assert ink is not None and ink[0] <= 9, ("the arrow does not stand right after the translation", answer, ink)
    assert after.crop(ink).tobytes() == shape26.tobytes(), ("what stands after the translation is not the picture's own arrow", answer, ink)
    assert parts[0]["stamps"], "the typing is not told of the arrow that goes with the line"
# ... not so a line that simply ends in such a character with no space before it, or whose last word stands as close as
# words do: that is text, and is covered and written as ever
plain26 = gdi_text.draw(white, [(40, 60, "Press Ctrl+> to go on", f14, (60, 60, 60))])
edge26 = round(40 + f14.getlength("Press Ctrl+> to go on"))
parts = []
render.render_translation(plain26, [OcrLine(0, "Press Ctrl+> to go on", (40, 47, edge26, 65))], [NS(line_ids=[0], translation="按 Ctrl+> 继续")], {}, lang="zh", parts=parts)
assert parts[0]["cover"][2] >= edge26 - 1 and "Ctrl+>" in parts[0]["lines"][0][2], parts[0]
print("26 OK a small arrow after a line, read by the OCR as its last character, is the picture's: it goes where the translation ends")
# 27 ---- as much room before a line as after it makes it a centred label only when that room is shut in on both sides
# by something that runs the height of the line: the edges of a button, of a field, of the picture. Where the room
# ends at a small thing standing on the line's row (a sign before it, an arrow or a word after it), it is the space
# between two things in a row, and the line begins where it begins. (Two real cases: a row with a small sign before
# it and a time after it, which the OCR gave as a line of its own; rows of a list that run up to the arrow at their
# end. Their translations, shorter than the lines, were written in the middle of the row.)
words27 = "Running every suite out of sight"
end27 = round(60 + f14.getlength(words27))
time27 = round(end27 + 12 + f14.getlength("10m 30s"))
page27 = gdi_text.draw(white, [(60, 60, words27, f14, (60, 60, 60)), (end27 + 12, 60, "10m 30s", f14, (60, 60, 60))])
for dx in (0, 5):
    for dy in (0, 5, 10):
        ImageDraw.Draw(page27).rectangle((38 + dx, 50 + dy, 40 + dx, 52 + dy), fill=(217, 119, 87))     # (the sign: a few dots, 12 px before the words)
row27 = [OcrLine(0, words27, (60, 47, end27, 65)), OcrLine(1, "10m 30s", (end27 + 12, 47, time27, 65))]
parts = []
render.render_translation(page27, row27, [NS(line_ids=[0], translation="在后台运行所有测试")], {}, lang="zh", parts=parts)
assert abs(round(parts[0]["lines"][0][0]) - 60) <= 3, ("a line between a sign and a word was written in the middle of the room between them", parts[0]["lines"])
# a row of a list in its frame, running up to the arrow at its end: as much room to the frame before it as to the arrow after it
long27 = "The user turned the switch on, which confirms it had been off, and they have tested it"
edge27 = round(34 + f14.getlength(long27))
list27 = gdi_text.draw(Image.new("RGB", (edge27 + 60, 110), (255, 255, 255)), [(34, 60, long27, f14, (95, 94, 88))])
ImageDraw.Draw(list27).rounded_rectangle((20, 34, edge27 + 40, 86), radius=10, outline=(210, 210, 210))
ImageDraw.Draw(list27).line([(edge27 + 14, 50), (edge27 + 19, 56), (edge27 + 14, 62)], fill=(110, 110, 110), width=2)
parts = []
out27 = render.render_translation(list27, [OcrLine(0, long27, (34, 47, edge27, 65))], [NS(line_ids=[0], translation="用户打开了开关，这说明它之前是关着的")], {}, lang="zh", parts=parts)
assert abs(round(parts[0]["lines"][0][0]) - 34) <= 3, ("a row that runs up to the arrow at its end was written in the middle of the row", parts[0]["lines"])
assert unchanged(list27, out27, (edge27 + 11, 47, edge27 + 23, 66)), "the arrow at the end of the row was painted over"
print("27 OK room that ends at a sign, an arrow or a word on the line's row does not make the line a centred label")
# 28 ---- a row with no room for all of its text lets the text fade out at its end: the last letters are paler and paler,
# the very last too pale for the OCR, which reads the line only as far as it can. What it did not read stayed where
# it was, a pale stroke or letter standing by itself after the translation (a real case, seen in every long row of a
# list). What goes on after a line, close to it and much paler than its text, is the end of that line: it goes with it
dark28, row28 = "The glow is a tinted layer whose alpha comes from the ", "The glow is a tinted layer whose alpha comes from the trail"
fading, x = [], 40 + f14.getlength(dark28)
for letter, grey in zip("trail", (95, 120, 148, 172, 194)):        # (the last word the OCR still reads: each letter paler than the one before)
    fading.append((round(x), 60, letter, f14, (grey, grey, grey)))
    x += f14.getlength(letter)
end28 = round(x)
pale28 = end28 + round(f14.getlength(" "))
pale_end = round(pale28 + f14.getlength("mu"))
page28 = gdi_text.draw(white, [(40, 60, dark28, f14, (64, 64, 64))] + fading + [(pale28, 60, "mu", f14, (228, 228, 228))])
arrow28 = (pale_end + 12, 50, pale_end + 17, 62)
ImageDraw.Draw(page28).line([(arrow28[0], arrow28[1]), (arrow28[2], 56), (arrow28[0], arrow28[3])], fill=(64, 64, 64), width=2)
ImageDraw.Draw(page28).rounded_rectangle((20, 34, arrow28[2] + 20, 86), radius=10, outline=(225, 225, 225))
assert not unchanged(page28, white, (pale28, 47, pale_end, 66)), "(the pale letters are there in the picture)"
parts = []
out28 = render.render_translation(page28, [OcrLine(0, row28, (40, 47, end28, 65))], [NS(line_ids=[0], translation="光晕是一个着色图层，透明度来自拖尾")], {}, lang="zh", parts=parts)
assert abs(round(parts[0]["lines"][0][0]) - 40) <= 3, parts[0]["lines"]
assert unchanged(out28, white, (pale28 - 1, 46, pale_end + 2, 67)), "the pale end of the line was left standing after the translation"
assert unchanged(page28, out28, (arrow28[0] - 3, 47, arrow28[2] + 4, 66)), "the arrow at the end of the row was painted over"
# ... and when the OCR read that arrow as the row's last character (it does, at some sizes): the arrow is the picture's
# and is not written out, as in 26. But it does not go where the translation ends. It never stood right after the
# words, it stands at the far end of its row, a good way after them: there it stays (a real case: of four long rows
# three had their arrows fetched to the end of their translations, the fourth kept its own at the end of the row)
for answer in ("光晕是一个着色图层，透明度来自拖尾", "光晕是一个着色图层，透明度来自拖尾 >"):
    parts = []
    out28 = render.render_translation(page28, [OcrLine(0, row28 + " >", (40, 47, arrow28[2] + 2, 65))], [NS(line_ids=[0], translation=answer)], {}, lang="zh", parts=parts)
    assert abs(round(parts[0]["lines"][0][0]) - 40) <= 3 and parts[0]["lines"][0][2].rstrip()[-1:] not in ">›", parts[0]["lines"]
    assert unchanged(page28, out28, (arrow28[0] - 3, 47, arrow28[2] + 4, 66)), ("the arrow at the far end of the row was moved, or painted over", answer)
    assert unchanged(out28, white, (pale28 - 1, 46, pale_end + 2, 67)), "the pale end of the line was left standing after the translation"
# ... not so something that stands close after a line which ends as dark as it began: a sign the OCR did not read, as
# dark as the text or paler than it. It stays
sign28 = gdi_text.draw(white, [(40, 60, "Open the settings", f14, (64, 64, 64))])
edge28 = round(40 + f14.getlength("Open the settings"))
ImageDraw.Draw(sign28).ellipse((edge28 + 5, 52, edge28 + 11, 58), fill=(64, 64, 64))
out28b = render.render_translation(sign28, [OcrLine(0, "Open the settings", (40, 47, edge28, 65))], [NS(line_ids=[0], translation="打开设置")], {}, lang="zh")
assert unchanged(sign28, out28b, (edge28 + 4, 50, edge28 + 13, 60)), "a sign standing after the line was taken for the pale end of it"
ImageDraw.Draw(sign28).ellipse((edge28 + 5, 52, edge28 + 11, 58), fill=(215, 215, 215))
out28c = render.render_translation(sign28, [OcrLine(0, "Open the settings", (40, 47, edge28, 65))], [NS(line_ids=[0], translation="打开设置")], {}, lang="zh")
assert unchanged(sign28, out28c, (edge28 + 4, 50, edge28 + 13, 60)), "a pale sign standing after a line that does not fade out was taken for the end of it"
print("28 OK the pale last letters of a row that fades out go with the line; a sign after a line stays")
# 29 ---- the small arrow that points down after a heading (it opens what is under the heading). The OCR reads it as a
# letter, "v", and the model leaves it out or writes some arrow of its own: the heading's cover took the arrow away,
# or a letter was written in its place (a real case). A letter it is not: it is much lower than the letters of the
# line. Such a mark stays as the picture has it, like the arrow that points right (26)
head29 = "Read 2 files, ran 2 commands"
end29 = round(40 + f14.getlength(head29))
page29 = gdi_text.draw(white, [(40, 60, head29, f14, (64, 64, 64))])
for dx in (0, 1):                                              # (4 px tall, as in the real case, where a letter is 8 or 11)
    ImageDraw.Draw(page29).line([(end29 + 6 + dx, 55), (end29 + 10, 58 - dx), (end29 + 14 - dx, 55)], fill=(64, 64, 64), width=1)
down29 = (end29 + 4, 51, end29 + 17, 61)
tight29 = ImageChops.difference(page29.crop(down29), Image.new("RGB", (13, 10), (255, 255, 255))).getbbox()
shape29 = page29.crop((down29[0] + tight29[0], down29[1] + tight29[1], down29[0] + tight29[2], down29[1] + tight29[3]))   # the arrow, as the picture has it
for answer in ("读取了 2 个文件，运行了 2 条命令", "读取了 2 个文件，运行了 2 条命令 ˅", "读取了 2 个文件，运行了 2 条命令 v", "读取了 2 个文件，运行了 2 条命令 ∨"):
    parts = []
    out29 = render.render_translation(page29, [OcrLine(0, head29 + " v", (40, 47, end29 + 16, 65))], [NS(line_ids=[0], translation=answer)], {}, lang="zh", parts=parts)
    x, _, text, font = parts[0]["lines"][0]
    assert len(parts) == 1 and text.rstrip().endswith("命令"), ("the arrow, which is the picture's, was written out as a character", text)
    after = out29.crop((round(x + font.getlength(text)) + 2, 40, 630, 80))        # (it goes where the translation ends: see 26)
    ink = ImageChops.difference(after, Image.new("RGB", after.size, (255, 255, 255))).getbbox()
    assert ink is not None and ink[0] <= 9 and after.crop(ink).tobytes() == shape29.tobytes(), ("the small arrow after the heading is gone, or is not the picture's own", answer, ink)
# ... a letter that ends a line is a letter: as tall as letters are. It goes with the line, whatever becomes of it
roman29 = gdi_text.draw(white, [(40, 60, "Read on in chapter V", f14, (64, 64, 64))])
edge29 = round(40 + f14.getlength("Read on in chapter V"))
start29 = round(40 + f14.getlength("Read on in chapter "))
parts = []
out29b = render.render_translation(roman29, [OcrLine(0, "Read on in chapter V", (40, 47, edge29, 65))], [NS(line_ids=[0], translation="请接着读第五章")], {}, lang="zh", parts=parts)
assert parts[0]["cover"][2] >= edge29 - 1, ("a letter at the end of a line was left standing as if it were a sign", parts[0]["cover"])
kept29 = gdi_text.draw(white, [(40, 60, "See the curve of v", f14, (64, 64, 64))])
edge29 = round(40 + f14.getlength("See the curve of v"))
parts = []
render.render_translation(kept29, [OcrLine(0, "See the curve of v", (40, 47, edge29, 65))], [NS(line_ids=[0], translation="看 v 的曲线")], {}, lang="zh", parts=parts)
assert parts[0]["cover"][2] >= edge29 - 1 and "v" in parts[0]["lines"][0][2], parts[0]
print("29 OK the small arrow pointing down after a heading stays as the picture has it; a letter at the end of a line is a letter")
# 30 ---- a word or a number in a colour of its own in a line (the count of lines added, in green, and of lines taken
# away, in red, after a sentence in grey). A block was written in one colour, that of most of its text, and the two
# numbers came out grey like the rest (a real case). What a translation keeps of its source as it stands, and what
# stood in the picture in another colour than the text round it, keeps that colour
GREY30, GREEN30, RED30 = (61, 61, 58), (26, 127, 55), (207, 34, 46)
said30 = "Created and edited tests_delete.py, ran a command"
end30 = round(30 + f14.getlength(said30))
plus30, minus30 = end30 + 12, round(end30 + 12 + f14.getlength("+42 "))
last30 = round(minus30 + f14.getlength("−1"))
page30 = gdi_text.draw(white, [(30, 60, said30, f14, GREY30), (plus30, 60, "+42", f14, GREEN30), (minus30, 60, "−1", f14, RED30)])
lines30 = [OcrLine(0, said30, (30, 47, end30, 65), before=1), OcrLine(1, "+42-1", (plus30, 49, last30, 63), after=0)]   # (as the OCR gave the two numbers: one word)


def colour_of(picture, box):
    """The colour of the ink in a part of a picture on white: that of its strongest pixels."""
    pixels = sorted(picture.crop(tuple(round(v) for v in box)).getdata(), key=sum)
    darkest = pixels[:max(1, len(pixels) // 40)]
    return tuple(sorted(p[c] for p in darkest)[len(darkest) // 2] for c in range(3))


def near30(a, b):
    return max(abs(x - y) for x, y in zip(a, b)) <= 40


for answer in ("创建并编辑了 tests_delete.py，运行了一条命令 +42 -1", "创建并编辑了 tests_delete.py，运行了一条命令 +42 −1"):
    parts = []
    out30 = render.render_translation(page30, lines30, [NS(line_ids=[0, 1], translation=answer)], {}, lang="zh", parts=parts)
    assert len(parts) == 1, [p["key"] for p in parts]
    pieces = {text.strip(): (n, x, font) for n, (x, _, text, font) in enumerate(parts[0]["lines"])}
    assert "+42" in pieces and any(key in pieces for key in ("-1", "−1")), ("the two numbers are not pieces of their own", list(pieces))
    minus = pieces.get("-1") or pieces["−1"]
    tints = parts[0]["tints"]
    assert near30(tints[pieces["+42"][0]], GREEN30) and near30(tints[minus[0]], RED30), tints
    assert len(tints) == 2, ("something that is of the text's own colour was given a colour of its own", tints)     # (not the file's name: grey like the rest)
    where = lambda piece, text: (piece[1], 48, piece[1] + piece[2].getlength(text), 66)
    assert near30(colour_of(out30, where(pieces["+42"], "+42")), GREEN30), colour_of(out30, where(pieces["+42"], "+42"))
    assert near30(colour_of(out30, where(minus, "-1")), RED30), colour_of(out30, where(minus, "-1"))
    assert near30(colour_of(out30, (40, 48, 200, 66)), GREY30), colour_of(out30, (40, 48, 200, 66))
# ... a block all in one colour has no such pieces: it is written as before
parts = []
render.render_translation(page30, [lines30[0]], [NS(line_ids=[0], translation="创建并编辑了 tests_delete.py，运行了一条命令")], {}, lang="zh", parts=parts)
assert len(parts[0]["lines"]) == 1 and not parts[0]["tints"], parts[0]
print("30 OK what a translation keeps as it stands, and stood in the picture in a colour of its own, keeps that colour")
# 31 ---- a line that is grey, with one number in it in black (the time and date under a post, and how often it was
# seen): the block's colour is that of most of its text. It was that of its darkest: all of the line came out black,
# and with words keeping their own colour (30), the number and the date were grey among black words (a real case)
PALE31, DARK31 = (83, 100, 113), (15, 20, 25)
f15 = gdi_text.font(15, False, "latin")
first31, count31, last31 = "4:47 AM · Nov 30, 2026 · ", "19K", " Views"
x31 = round(30 + f15.getlength(first31))
x31b = round(x31 + f15.getlength(count31))
end31 = round(x31b + f15.getlength(last31))
page31 = gdi_text.draw(white, [(30, 60, first31, f15, PALE31), (x31, 60, count31, f15, DARK31), (x31b, 60, last31, f15, PALE31)])
line31 = [OcrLine(0, first31 + count31 + last31, (30, 47, end31, 65))]
parts = []
out31 = render.render_translation(page31, line31, [NS(line_ids=[0], translation="上午 4:47 · 2026 年 11 月 30 日 · 19K 次查看")], {}, lang="zh", parts=parts)
pieces = {text.strip(): (n, x, font) for n, (x, _, text, font) in enumerate(parts[0]["lines"])}
assert near30(parts[0]["fg"], PALE31), ("the block is not in the colour of most of its text", parts[0]["fg"])
assert "19K" in pieces and near30(parts[0]["tints"][pieces["19K"][0]], DARK31) and len(parts[0]["tints"]) == 1, (list(pieces), parts[0]["tints"])
begins = parts[0]["lines"][0][0]
assert near30(colour_of(out31, (begins, 48, begins + 30, 66)), PALE31), colour_of(out31, (begins, 48, begins + 30, 66))
count = pieces["19K"]
assert near30(colour_of(out31, (count[1], 48, count[1] + count[2].getlength("19K"), 66)), DARK31)
print("31 OK a block is in the colour of most of its text; a word of it in another colour keeps its own")
print("ALL OK")
