"""Chinese with English words in it is measured as the same Chinese without them.

A row of Chinese with an English word in it whose letters hang below the line (Google, Privacy, Spotify, Copy,
Telegram: g, p, y) was measured by all of its ink, as Chinese is: the ink of characters of Chinese is 0.94 of their
size, but the letters that hang reach further down than the characters do, two or three rows at 14 to 20 pixels (in
Microsoft YaHei UI, and in Segoe UI, which draws its Chinese in that). On a page of Chinese such rows came out one
or two sizes bigger than the rows of Chinese alone about them: 18.1 against 16.5 at 16 in YaHei UI, 14.9 against
12.8 at 12 in Segoe UI (as read by the engine for Chinese on this computer, the review of 2026-12-07:
tools/local/review_1207/drafts/mixed_mid_probe.py). Such a row is measured by the ink of its Chinese alone: in the
columns of the words the engine read as characters of Chinese, and as the marks of Chinese (a comma of Chinese
reaches a row further down than the characters do, and a row of Chinese alone is measured with it).

1. a row of Chinese with English words that hang comes out the size of the same row without them: in YaHei UI, and
   in Segoe UI.
2. and its baseline is had as the same row's without them: it was had from the lowest of its ink as from the bottom
   of characters of Chinese, and stood one to three rows lower than the row's own.

How tall the ink of characters of Chinese is, is had from the characters: two rows of different characters are a row
apart now and then. Each row with English words here is measured against the same characters without them.

The rows are drawn by Windows; the lines are given as the engine for Chinese gives them (a word for every character
of Chinese, one for every English word; the text of the line those with a space between). No request and no OCR."""
from _app import APP  # noqa: F401

from types import SimpleNamespace as NS

from PIL import Image, ImageChops

import gdi_text
import ocr_win
import render

WHITE, INK = (255, 255, 255), (20, 20, 20)
# (each row with English words after the same row without them)
ROWS = ["打开账号的页面，选择再往下翻到底部。", "打开 Google 账号的页面，选择 Privacy 再往下翻到底部。",
        "登录以后点复制链接，再贴到里。", "登录 Spotify 以后点 Copy 复制链接，再贴到 Telegram 里。"]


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
    font, step = Font(size, face), round(size * 1.7)
    placed = [(30, 30 + step * k, row) for k, row in enumerate(ROWS)]
    img = gdi_text.draw(Image.new("RGB", (900, 40 + step * len(ROWS)), WHITE), [(x, base, row, font, INK) for x, base, row in placed])
    read = []
    for x, base, row in placed:
        alone = gdi_text.draw(Image.new("RGB", img.size, WHITE), [(x, base, row, font, INK)])
        box = ImageChops.difference(alone, Image.new("RGB", img.size, WHITE)).getbbox()
        words = engine_words(row, x, font, box[1], box[3])
        read.append(NS(text=" ".join(w.text for w in words), words=words))
    return img, ocr_win._lines_from(NS(text_angle=0, lines=read), 1, img), [base for _, base, _ in placed]


def wrong(face, size):
    """[(face, size, the English words of a row with English words, the size measured for it, for the same row without
    them)] of the page, where those are not one size: as a picture's lines are measured before any block is laid out"""
    img, lines, _ = page(face, size)
    assert len(lines) == len(ROWS), "(%s %d: the rows are not read as a line each, nothing is checked) %r" % (face, size, [l.text for l in lines if l.text.isascii()])
    memo = {}
    render._begin(img, lines, memo, True)
    sizes = [memo["sizes"][l.id] for l in lines]
    return [(face, size, " ".join(w for w in lines[k + 1].text.split() if w.isascii()), round(sizes[k + 1], 1), round(sizes[k], 1))
            for k in range(0, len(lines), 2) if abs(sizes[k + 1] - sizes[k]) > 0.5]


# 1 ---- a row of Chinese with English words that hang: the size of the same row without them
found = [w for face in ("Microsoft YaHei UI", "Segoe UI") for size in (12, 14, 15, 16, 18, 20) for w in wrong(face, size)]
assert not found, "rows of Chinese with English words that hang, measured another size than the same rows without them: %r" % (found,)
print("1 OK a row of Chinese with English words that hang is measured as the same row without them (YaHei UI, Segoe UI; 12 to 20)")


# 2 ---- ... and its baseline is had as the same row's without them
def low(face, size):
    """[(face, size, the English words of a row with English words, how far below the baseline it is drawn on its
    baseline is had, the same for the same row without them)], where those are more than half a pixel apart"""
    img, lines, bases = page(face, size)
    assert len(lines) == len(ROWS), "(%s %d: the rows are not read as a line each, nothing is checked)" % (face, size)
    memo = {}
    render._begin(img, lines, memo, True)
    off = [memo["baselines"][l.id] - base for l, base in zip(lines, bases)]
    return [(face, size, " ".join(w for w in lines[k + 1].text.split() if w.isascii()), round(off[k + 1], 1), round(off[k], 1))
            for k in range(0, len(lines), 2) if abs(off[k + 1] - off[k]) > 0.5]


found = [w for face in ("Microsoft YaHei UI", "Segoe UI") for size in (12, 14, 15, 16, 18, 20) for w in low(face, size)]
assert not found, "rows of Chinese with English words that hang, whose baseline is had lower than the same rows' without them: %r" % (found,)
print("2 OK its baseline is had as the same row's without them")

print("ALL OK")
