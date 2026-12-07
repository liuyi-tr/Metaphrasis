"""Chinese with full-width brackets in it is measured as the same Chinese without them.

Full-width brackets reach below the characters of Chinese about them: a row in most typefaces, two or three in
Microsoft JhengHei UI (the typeface of Windows for Chinese in its traditional characters) at 16 and 20 pixels. A line
of Chinese is measured by all of its ink: with brackets in it, it came out a size or more bigger than the same row
without them. In most typefaces the sizes of a page put together took that back; in JhengHei UI it did not, and a
row with brackets was written in another size than the rows about it: 18.1 against 16.0 at 16, 22.3 against 19.1 at
20 (as read by the engine for Chinese on this computer, the review of 2026-12-07:
tools/local/review_1207/drafts/marks_probe.py; found by "翻译" in the review of 05b7984). Such a row is measured by
the ink of its characters (and the other marks of Chinese) alone, as one with English words that hang is
(tests/test_chinese_with_english_words.py).

1. a row of Chinese with full-width brackets in it comes out the size of the same row without them, and its baseline
   is had where that of the same row is: in YaHei UI, Segoe UI, DengXian, JhengHei UI, SimHei and KaiTi.

The rows are drawn by Windows; the lines are given as the engine for Chinese gives them (a word for every character
and every mark; the text of the line those with a space between). No request and no OCR."""
from _app import APP  # noqa: F401

from types import SimpleNamespace as NS

from PIL import Image, ImageChops

import gdi_text
import ocr_win
import render

WHITE, INK = (255, 255, 255), (20, 20, 20)
# (each row with brackets after the same row without them)
ROWS = ["打开设置页面选择隐私再往下翻到底部。", "打开设置页面（选择隐私）再往下翻到底部。",
        "登录以后点复制链接，再贴到群聊里。", "登录以后点（复制链接），再贴到群聊里。"]


class Font:
    def __init__(self, size, face, weight=400):
        self.size, self.face, self.bold = size, face, weight >= 600
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)
        self.ascent, self.descent = round(size * 0.9), round(size * 0.25)


def engine_words(text, x, font, y0, y1):
    """The words the engine for Chinese reads a row drawn at x as: every character of Chinese one, every English word
    one; each with its box."""
    found, at = [], 0
    while at < len(text):
        if text[at].isspace():
            at += 1
            continue
        end = at + 1
        if text[at].isascii():
            while end < len(text) and text[end].isascii() and not text[end].isspace():
                end += 1
        left, right = (x + gdi_text._width(text[:k], font.size, False, font.face) for k in (at, end))
        found.append(NS(text=text[at:end], bounding_rect=NS(x=left, y=y0, width=right - left, height=y1 - y0)))
        at = end
    return found


def page(face, size):
    """(the picture, its lines as the engine gives them, the baseline each row is drawn on)"""
    font, step = Font(size, face), round(size * 2.2)   # (rows nearer: see the note at the end)
    placed = [(30, 30 + step * k, row) for k, row in enumerate(ROWS)]
    img = gdi_text.draw(Image.new("RGB", (900, 40 + step * len(ROWS)), WHITE), [(x, base, row, font, INK) for x, base, row in placed])
    read = []
    for x, base, row in placed:
        alone = gdi_text.draw(Image.new("RGB", img.size, WHITE), [(x, base, row, font, INK)])
        box = ImageChops.difference(alone, Image.new("RGB", img.size, WHITE)).getbbox()
        words = engine_words(row, x, font, box[1], box[3])
        read.append(NS(text=" ".join(w.text for w in words), words=words))
    return img, ocr_win._lines_from(NS(text_angle=0, lines=read), 1, img), [base for _, base, _ in placed]


def apart(face, size):
    """[(face, size, the row with brackets, its size, the same row's without them, how far below the baseline it is
    drawn on its baseline is had, the same for the same row)] of the page, where those are not one: as a picture's lines
    are measured before any block is laid out"""
    img, lines, bases = page(face, size)
    assert len(lines) == len(ROWS), "(%s %d: the rows are not read as a line each, nothing is checked)" % (face, size)
    memo = {}
    render._begin(img, lines, memo, True)
    sizes = [memo["sizes"][l.id] for l in lines]
    off = [memo["baselines"][l.id] - base for l, base in zip(lines, bases)]
    return [(face, size, k + 1, round(sizes[k + 1], 1), round(sizes[k], 1), round(off[k + 1], 1), round(off[k], 1))
            for k in range(0, len(lines), 2) if abs(sizes[k + 1] - sizes[k]) > 0.5 or abs(off[k + 1] - off[k]) > 0.5]


# 1 ---- a row of Chinese with full-width brackets: the size and the baseline of the same row without them
FACES = ("Microsoft YaHei UI", "Segoe UI", "DengXian", "Microsoft JhengHei UI", "SimHei", "KaiTi")
found = [w for face in FACES for size in (12, 14, 16, 18, 20) for w in apart(face, size)]
assert not found, "rows of Chinese with full-width brackets, measured otherwise than the same rows without them: %r" % (found,)
print("1 OK a row of Chinese with full-width brackets is measured as the same row without them (six typefaces, 12 to 20)")

print("ALL OK")

# (The rows here stand 2.2 times their size apart. At 1.7 times, in JhengHei UI at 18, ocr_win._frames took the
# strokes of the characters of the rows above and below 置 and 面 for a frame round each, and the row was read as
# five lines: not looked into here, the queue of 2026-12-07.)
