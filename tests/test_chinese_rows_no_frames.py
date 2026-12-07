"""The strokes of the rows above and below a character of Chinese are no frame round it.

A word in a small frame of its own (a tag, a key, a piece of code) is found by a line of ink above it and another below
it that run over all of it, closed at the sides (ocr_win._frames). In a paragraph of Chinese whose rows stand near
together (1.5 and 1.7 times their size apart), a character with a long stroke at the foot of the character above it
and another at the head of the character below it was taken for a word in a frame: the characters of Chinese are all
of one width, and the gaps between them stand one under another from row to row, closing those sides. Read by the
engine for Chinese on this computer, up to 18 characters of a page of eight rows were (SimSun at 12), 7 to 12 in
Microsoft JhengHei UI and DengXian (the review of 2026-12-07: tools/local/review_1207/drafts/frames_probe.py). Each
cut its row into pieces, and one whose character the translation kept as it is (into Japanese, into Chinese in its
traditional characters) was carried into it as a picture three rows tall.

The line of a frame has nothing against it on the outside; the stroke of a character has the rest of its character
on it (the strokes that come down to it from above, or go down from it). Or the line has a soft shadow on it, and what
is past the shadow may stand right against that: a key with a shadow under it, in rows of English set close together,
had the tall letters of the row below it against its shadow, and was no longer found in a frame (the review of
2026-12-07: tools/local/review_1207/drafts/shadow/).

1. no character of a paragraph of Chinese is taken for a word in a frame: SimSun, JhengHei UI, DengXian, YaHei UI, at
   12 to 20, the rows 1.5 and 1.7 times their size apart; each row is read as one line.
2. a word in a frame of its own in a row of Chinese is found as before, with rows of Chinese near above and below it.
3. words in frames of their own in a row of English, the rows near above and below it (1.3 to 1.5 times their size
   apart), are found as before: a key with a border and a soft shadow under it (and without the shadow), a piece of
   code on a grey patch with a border, a tag on a round patch.

The rows are drawn by Windows; the lines are given as the engine for Chinese gives them (a word for every character
and every English word, its box the room it takes, as high as its ink), the lines of English as the engine for English
does (a word for every word). No request and no OCR."""
from _app import APP  # noqa: F401

from types import SimpleNamespace as NS

from PIL import Image, ImageChops, ImageDraw, ImageFilter

import gdi_text
import ocr_win

WHITE, INK = (255, 255, 255), (20, 20, 20)
TEXT = ("如果你在设置里关掉了这个提醒，以后它就不会再出现在列表中。要重新打开，可以到个人主页的右上角找到更多选项，"
        "再选择通知与隐私。这里还可以决定哪些人能看到你的动态，哪些内容只给自己看。每次修改以后，系统会在下一次登录时"
        "生效；如果没有生效，可以先退出账号，再重新登录一次。遇到其他问题，也可以在帮助中心里搜索关键词，或者直接给客服"
        "留言，我们一般会在两个工作日内回复。请不要把验证码告诉任何人，官方人员不会向你索要密码。")
PER = 24


class Font:
    def __init__(self, size, face, weight=400):
        self.size, self.face, self.bold = size, face, weight >= 600
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)
        self.ascent, self.descent = round(size * 0.9), round(size * 0.25)


def ink_rows(text, font):
    """(how far above the baseline the ink of text reaches, how far below)"""
    pad = 2 * font.size
    alone = gdi_text.draw(Image.new("RGB", (font.size * (len(text) + 4), 4 * font.size), WHITE), [(pad, pad, text, font, INK)])
    box = ImageChops.difference(alone, Image.new("RGB", alone.size, WHITE)).getbbox()
    return pad - box[1], box[3] - pad


def engine_words(text, x, base, font):
    """The words the engine for Chinese reads a row drawn at x on the baseline base as: every character one (an English
    word one), each with the room it takes for its box, as high as its ink."""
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
        up, down = ink_rows(text[at:end], font)
        found.append(NS(text=text[at:end], bounding_rect=NS(x=left, y=base - up, width=right - left, height=up + down)))
        at = end
    return found


def read(img, placed, font):
    """The lines the engine gives for the rows placed [(x, baseline, text)] in img."""
    rows = []
    for x, base, row in placed:
        words = engine_words(row, x, base, font)
        rows.append(NS(text=" ".join(w.text for w in words), words=words))
    return ocr_win._lines_from(NS(text_angle=0, lines=rows), 1, img)


# 1 ---- no character of a paragraph of Chinese is taken for a word in a frame
wrong = []
for face in ("SimSun", "Microsoft JhengHei UI", "DengXian", "Microsoft YaHei UI"):
    for size in (12, 14, 16, 18, 20):
        for spacing in (1.5, 1.7):
            font, step = Font(size, face), round(size * spacing)
            placed = [(20, 30 + step * k, TEXT[k * PER:(k + 1) * PER]) for k in range(8)]
            img = gdi_text.draw(Image.new("RGB", (40 + size * (PER + 2), 40 + step * 8), WHITE), [(x, base, row, font, INK) for x, base, row in placed])
            lines = read(img, placed, font)
            framed = sum(1 for l in lines if l.frame)
            if framed or len(lines) != len(placed):
                wrong.append((face, size, spacing, framed, len(lines)))
assert not wrong, "characters of Chinese taken for words in frames (typeface, size, rows apart, how many, lines for 8 rows): %r" % (wrong,)
print("1 OK no character of a paragraph of Chinese is taken for a word in a frame; each row is one line (four typefaces, 12 to 20)")

# 2 ---- a word in a frame of its own in a row of Chinese: found as before, with rows of Chinese near it
for face in ("Microsoft YaHei UI", "SimSun"):
    for size in (14, 16):
        font, step = Font(size, face), round(size * 1.7)
        head, tag, tail = "如果没有生效，可以按", "Ctrl", "键再重新登录一次。"
        x, base = 20, 30 + step
        at = x + gdi_text._width(head, size, False, face) + 10   # (room for the frame between it and the characters)
        end = at + gdi_text._width(tag, size, False, face)
        after = end + 10
        pieces = [(x, base, head), (at, base, tag), (after, base, tail)]
        around = [(20, 30, TEXT[:PER]), (20, 30 + 2 * step, TEXT[PER:2 * PER])]
        img = gdi_text.draw(Image.new("RGB", (40 + size * (PER + 2), 40 + step * 3), WHITE), [(px, pb, pr, font, INK) for px, pb, pr in pieces + around])
        up, down = ink_rows(tag, font)
        ImageDraw.Draw(img).rounded_rectangle((at - 5, base - up - 4, end + 5, base + down + 4), radius=3, outline=(150, 150, 150))
        words = [w for px, pb, pr in pieces for w in engine_words(pr, px, pb, font)]
        rows = [NS(text=" ".join(w.text for w in words), words=words)] + [
            NS(text=" ".join(w.text for w in ws), words=ws) for ws in (engine_words(pr, px, pb, font) for px, pb, pr in around)]
        lines = ocr_win._lines_from(NS(text_angle=0, lines=rows), 1, img)
        found = [(l.text, l.frame) for l in lines if l.frame]
        assert [t for t, _ in found] == [tag], "%s %d: the word in a frame, %r, is not found so: %r" % (face, size, tag, found)
        fx0, _, fx1, _ = found[0][1]
        assert abs(fx0 - (at - 5)) <= 2 and abs(fx1 - (end + 6)) <= 2, (face, size, found, at - 5, end + 6)
print("2 OK a word in a frame of its own in a row of Chinese is found as before, rows of Chinese near it")

# 3 ---- words in frames of their own in a row of English set close to the rows above and below, a key with a shadow
FIRST = "Most of the settings you need are on the page that opens from the menu of the app."
LAST = "Everything else stays as it was before, and nothing is sent until you say so."
PIECES = [("Press", None), ("Ctrl K", "key"), ("to search, or run", None), ("git pull", "code"), ("and pick the one tagged", None),
          ("beta", "tag"), ("for this week.", None)]
wrong = []
for size in (12, 13, 14, 15, 16, 17, 18, 20):
    for spacing in (1.3, 1.35, 1.4, 1.5):
        for shadow in (True, False):
            font, small, step = Font(size, "Segoe UI"), Font(round(size * 0.86), "Consolas"), round(size * spacing)
            base = 30 + step
            img, middle, cx, key = Image.new("RGB", (900, 60 + 3 * step), WHITE), [], 30, None
            for text, kind in PIECES:
                face = small if kind else font
                wide = round(gdi_text._width(text, face.size, False, face.face))
                if kind:
                    box = (cx - 5, base - round(size * 0.95), cx + wide + 5, base + round(size * 0.32))
                    if kind == "key":
                        if shadow:   # (2 pixels down, soft: blurred by 1.2, its black at 70 of 255)
                            under = Image.new("RGBA", img.size, (0, 0, 0, 0))
                            ImageDraw.Draw(under).rounded_rectangle((box[0], box[1] + 2, box[2], box[3] + 2), 4, fill=(0, 0, 0, 70))
                            under = under.filter(ImageFilter.GaussianBlur(1.2))
                            img.paste(under, (0, 0), under)
                        ImageDraw.Draw(img).rounded_rectangle(box, 4, fill=(250, 250, 250), outline=(190, 190, 190))
                        key = box
                    elif kind == "code":
                        ImageDraw.Draw(img).rectangle(box, fill=(240, 240, 240), outline=(210, 210, 210))
                    else:
                        ImageDraw.Draw(img).rounded_rectangle(box, 8, fill=(220, 235, 255))
                middle.append((cx, base, text, face))
                cx += wide + (12 if kind else 6)
            placed = [[(30, 30, FIRST, font)], middle, [(30, 30 + 2 * step, LAST, font)]]
            img = gdi_text.draw(img, [(x, b, t, f, INK) for row in placed for x, b, t, f in row])
            rows = []
            for row in placed:
                words = [w for x, b, t, f in row for w in engine_words(t, x, b, f)]
                rows.append(NS(text=" ".join(w.text for w in words), words=words))
            lines = ocr_win._lines_from(NS(text_angle=0, lines=rows), 1, img)
            framed = [w for l in lines if l.frame for w in l.text.split()]
            keyed = [l.frame for l in lines if l.frame and l.text.split()[0] in ("Ctrl", "K")]
            fx0, fy0, fx1, fy1 = keyed[0] if keyed else (None,) * 4
            if framed != ["Ctrl", "K", "git", "pull", "beta"] or not keyed or not (
                    abs(fx0 - (key[0] - 1)) <= 2 and abs(fx1 - (key[2] + 2)) <= 2 and abs(fy0 - key[1]) <= 2 and key[3] <= fy1 <= key[3] + 6):
                wrong.append((size, spacing, shadow, framed, keyed[:1], key))
assert not wrong, "words in frames in a row of English not found so (size, rows apart, shadow, words in frames, the key's frame, the key): %r" % (wrong,)
print("3 OK words in frames of their own in a row of English set close are found as before, a key with a shadow under it among them")

print("ALL OK")
