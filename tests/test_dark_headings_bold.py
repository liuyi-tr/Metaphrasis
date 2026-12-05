"""On a dark ground, a heading heavier than the regular text of its picture is written heavier, as on a light one.

How heavy the text of a line is, is told by how wide its strokes are for its size: above BOLD_THRESHOLD it is bold.
Between regular and bold, half bold (82b8f8f) was told on a light ground only: strokes wider than SEMI_THRESHOLD and a
quarter wider than those of the picture's regular text. On a dark ground light text is drawn heavier, regular text
reaching 0.12 there, and nothing was told but bold. The headings of a page of Japanese on a dark ground came back
thin (the trial pages of 2026-12-05: their strokes 0.111 to 0.125 of their size, the regular text 0.066 to 0.096):
bold in Chinese and Japanese has thinner strokes than in Latin letters, and fell under the mark for bold.

Now on a dark ground too, a line whose strokes are 0.10 of its size or more, and a quarter wider than the middle of
the strokes of the lines on a dark ground in its picture, is half bold. (Measured on 160 pages drawn here, a dark
ground, regular text and headings of weight 600 and 700, Latin, Chinese and Japanese: of 1,063 regular lines none
is taken for heavier; of the 159 heavier ones under the mark for bold, 127 are told. tools/local/icon_probe/dark_bold)

1. a page of English on a dark ground: its headings (600, 700) are written heavier, its regular lines regular
2. the same of Chinese
3. on a light ground, as before

The lines are drawn by Windows and read by the computer's own OCR; nothing is sent."""
from _app import APP  # noqa: F401

from types import SimpleNamespace as NS
from PIL import Image

import gdi_text
import ocr_win
import render


class Font:
    """A GDI font of a weight, as gdi_text.draw takes it."""
    def __init__(self, size, weight, face):
        self.size, self.face, self.bold = size, face, weight >= 600
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)
        self.ascent, self.descent = round(size * 0.9), round(size * 0.25)


PAGES = {
    "latin": ("Segoe UI", ["Recent orders", "Orders placed in the last thirty days", "Revenue by region this quarter",
                           "Sales by region", "Your report is ready to download now", "Three items are waiting for review"]),
    "zh": ("Microsoft YaHei UI", ["最近的订单", "过去三十天的订单一览", "按地区显示本季度的销售额", "地区销售", "报告已经可以下载了", "有三项正在等待审核"]),
}


def weights(script, heading_weight, ground, ink):
    """[(drawn weight, written heavier or not)] of a page: two headings and four regular lines."""
    face, texts = PAGES[script]
    img = Image.new("RGB", (760, 360), ground)
    items, rows, y = [], [], 40
    for i, text in enumerate(texts):
        heading = i in (0, 3)
        size, weight = (20, heading_weight) if heading else (14, 400)
        items.append((30, y + size, text, Font(size, weight, face), ink))
        rows.append((y, y + size + 8, weight))
        y += round(size * 2.2)
    img = gdi_text.draw(img, items)
    lines = ocr_win.recognize(img, "zh") if script == "zh" else ocr_win.recognize(img)
    blocks = [NS(line_ids=[l.id], translation="译文的一行" if script == "latin" else "A line of translation", align="left", signs=None) for l in lines]
    parts = []
    render.render_translation(img, lines, blocks, {}, lang="zh" if script == "latin" else "en", parts=parts)
    out = []
    for p in parts:
        line = next(l for l in lines if l.id == p["key"][0])
        mid = (line.box[1] + line.box[3]) / 2
        row = next((r for r in rows if r[0] <= mid <= r[1]), None)
        if row and p["lines"] and len(line.text.strip()) >= 3:
            out.append((row[2], bool(p["lines"][0][3].bold), line.text))
    return out


def check(ground, ink, what):
    wrong = []
    for script in ("latin", "zh"):
        for heading_weight in (600, 700):
            for weight, heavy, text in weights(script, heading_weight, ground, ink):
                if heavy != (weight > 400):
                    wrong.append("%s, headings of %d: %r of weight %d written %s" % (script, heading_weight, text, weight, "heavier" if heavy else "regular"))
    assert not wrong, "%s:\n  %s" % (what, "\n  ".join(wrong))


# 1, 2 ---- a dark ground
check((24, 26, 31), (230, 232, 236), "on a dark ground")
check((13, 71, 161), (255, 255, 255), "on a dark blue ground")
print("1-2 OK on a dark ground, headings are written heavier and regular lines regular, in English and in Chinese")

# 2b ---- a dark page of two scripts: headings in Chinese among wide lines in Latin letters that are heavier for
# their size than Chinese is (as a browser draws light text on a dark ground: the Japanese page of the trial, its
# names and numbers in Latin letters at 0.11 to 0.13, its headings in Japanese at 0.120 and 0.125, its regular
# Japanese at 0.066 to 0.096). A heading is held against the regular text of its own script
img = Image.new("RGB", (900, 420), (24, 26, 31))
items, rows, y = [], [], 40
for text, size, weight, face in (("最近的订单", 20, 600, "Microsoft YaHei UI"), ("过去三十天的订单一览", 14, 400, "Microsoft YaHei UI"),
                                 ("Aozora Works Limited Partnership Tokyo", 16, 600, "Segoe UI"), ("Minato Lab Corporation Yokohama Branch", 16, 600, "Segoe UI"),
                                 ("Hoshi Parts Company of Nagoya Japan", 16, 600, "Segoe UI"), ("按地区显示本季度的销售额", 14, 400, "Microsoft YaHei UI"),
                                 ("地区销售", 20, 600, "Microsoft YaHei UI"), ("报告已经可以下载了", 14, 400, "Microsoft YaHei UI")):
    items.append((30, y + size, text, Font(size, weight, face), (230, 232, 236)))
    rows.append((y, y + size + 8, weight, text))
    y += round(size * 2.2)
img = gdi_text.draw(img, items)
lines = ocr_win.recognize(img, "zh")
parts = []
render.render_translation(img, lines, [NS(line_ids=[l.id], translation="A line of translation", align="left", signs=None) for l in lines], {}, lang="en", parts=parts)
wrong = []
for p in parts:
    line = next(l for l in lines if l.id == p["key"][0])
    mid = (line.box[1] + line.box[3]) / 2
    row = next((r for r in rows if r[0] <= mid <= r[1]), None)
    if row and p["lines"] and "一" <= row[3][0] <= "鿿":
        if bool(p["lines"][0][3].bold) != (row[2] > 400):
            wrong.append("%r of weight %d written %s" % (row[3], row[2], "heavier" if p["lines"][0][3].bold else "regular"))
assert not wrong, "the Chinese of a page with heavier Latin lines:\n  %s" % "\n  ".join(wrong)
print("2b OK on a dark page of two scripts, the headings in Chinese are held against the Chinese text")

# 3 ---- a light ground, as before
check((255, 255, 255), (40, 40, 40), "on a light ground")
print("3 OK on a light ground as before")

# 4 ---- small regular text on a dark ground stays regular. At 11 or 12 pixels a stem is a pixel wide all the same,
# and with its smoothing a tenth of the size: as wide for its size as a heading of 600 at 20 (a made-up page of the
# knock-on check of 2026-12-05: "Settings", Arial 12 in blue, on a dark page whose other text is 18, written half bold)
img = Image.new("RGB", (760, 330), (32, 33, 36))
items, rows, y = [], [], 30
for text, size, weight, face, ink in (("Recent orders", 20, 600, "Segoe UI", (232, 230, 227)),
                                      ("Your changes have been saved.", 18, 400, "Segoe UI", (154, 160, 166)),
                                      ("Settings", 12, 400, "Arial", (20, 110, 220)), ("Weekly digest", 12, 400, "Verdana", (154, 160, 166)),
                                      ("Search projects", 12, 400, "Tahoma", (232, 230, 227)), ("Open file", 11, 400, "Segoe UI", (232, 230, 227)),
                                      ("Orders placed in the last thirty days", 18, 400, "Segoe UI", (154, 160, 166))):
    items.append((30, y + size, text, Font(size, weight, face), ink))
    rows.append((y, y + size + 8, weight, text))
    y += round(size * 2.2)
img = gdi_text.draw(img, items)
lines = ocr_win.recognize(img)
parts = []
render.render_translation(img, lines, [NS(line_ids=[l.id], translation="译文的一行", align="left", signs=None) for l in lines], {}, lang="zh", parts=parts)
wrong, seen = [], set()
for p in parts:
    line = next(l for l in lines if l.id == p["key"][0])
    mid = (line.box[1] + line.box[3]) / 2
    row = next((r for r in rows if r[0] <= mid <= r[1]), None)
    if row and p["lines"]:
        seen.add(row[3])
        if bool(p["lines"][0][3].bold) != (row[2] > 400):
            wrong.append("%r of weight %d written %s" % (row[3], row[2], "heavier" if p["lines"][0][3].bold else "regular"))
assert len(seen) >= 6, "the OCR read only %r" % sorted(seen)
assert not wrong, "small text on a dark ground:\n  %s" % "\n  ".join(wrong)
print("4 OK small regular text on a dark ground stays regular, a heading of 600 on it is heavier")
print("ALL OK")
