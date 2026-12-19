"""Draw the translation back onto the screenshot: cover the original with the background colour and write the translation in place, font size fitted automatically.

Layout is preserved as far as possible: every translated line sits on the baseline of the source line it replaces (so a row of labels stays level and a paragraph keeps its line spacing), bold stays bold, centred button text stays centred; a single line that runs longer than the original uses the empty space to its right first and only then shrinks.

Windows itself draws the text (gdi_text), so it is as sharp as the text around it; PIL is the fallback.
"""
import bisect
import logging
import difflib
import math
import os
import re
import statistics
import types
import unicodedata
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageStat

try:
    import gdi_text
except Exception:  # no GDI here: PIL draws the text
    gdi_text = None

log = logging.getLogger(__name__)
_use_gdi = gdi_text is not None

_F = 'C:\\Windows\\Fonts\\'
FONT_CANDIDATES = {  # PIL fallback: font files per target language, (regular, bold); first installed pair wins
    "zh": [(_F + "msyh.ttc", _F + "msyhbd.ttc"), (_F + "Deng.ttf", _F + "Dengb.ttf"), (_F + "simhei.ttf", None), (_F + "simsun.ttc", None)],
    "zh-tw": [(_F + "msjh.ttc", _F + "msjhbd.ttc"), (_F + "msyh.ttc", _F + "msyhbd.ttc")],
    "ja": [(_F + "YuGothM.ttc", _F + "YuGothB.ttc"), (_F + "meiryo.ttc", _F + "meiryob.ttc"), (_F + "msgothic.ttc", None), (_F + "msyh.ttc", _F + "msyhbd.ttc")],
    "ko": [(_F + "malgun.ttf", _F + "malgunbd.ttf"), (_F + "msyh.ttc", _F + "msyhbd.ttc")],
    "latin": [(_F + "segoeui.ttf", _F + "segoeuib.ttf"), (_F + "arial.ttf", _F + "arialbd.ttf"), (_F + "msyh.ttc", _F + "msyhbd.ttc")],
}
_current_lang = "zh"  # set by render_translation per call; _font picks the family from it
BOLD_THRESHOLD = 0.13  # stroke width / font size above this counts as bold. Measured on 5,000 sans-serif lines of known weight (browser-drawn and GDI-drawn): on light backgrounds 0% of regular text and 94% of bold lie above it, on dark ones 4% and 99% (light-on-dark text is drawn heavier, so semibold stays regular on light backgrounds and turns bold on dark)
# ... and between regular and bold: half bold (weight 600: the titles of rows, the labels of buttons, small headings).
# Dark text on a light ground whose strokes are wider than this for its size, and not wide enough for bold, is half
# bold, when they are also a quarter wider than those of the picture's regular text (_plain_strokes).
# Measured 2026-12-04. On the 32 reference pages drawn by a browser (350 lines the OCR reads), on a light ground:
# regular text never above 0.093 (186 lines; English, French, Chinese alike); of the 45 lines of weight 600, 25
# between this mark and the one for bold and 11 above that (bold, as before): 9 stay regular, where 34 did. On 500
# made-up pages drawn by Windows in five typefaces, inks and grounds of several colours (2,382 lines read by the
# OCR): of 1,031 regular lines none is taken for half bold; of 159 lines of weight 600, 32 stay regular where 83
# did; of the bold lines that fell under the mark for bold and were written regular, seven in ten are half bold
# now. Not on a dark ground: regular text reaches 0.12 there, and the two weights stay two.
# Neither condition does alone. The mark: regular text in some typefaces, sizes and inks comes up to it (Georgia,
# Verdana, Trebuchet MS: 0.103; red Arial at 18 pixels 0.106). The quarter: text of weight 600 is a third wider
# than the regular of its own typeface (0.107 against 0.081 at the middle), but so is regular text of one typeface
# and size against that of another, where Windows draws the stems of the one two pixels wide and of the other one.
# A line of one or two characters says nothing (a number before an entry, a bullet): its few strokes measure anything
SEMI_THRESHOLD = 0.105
SEMI_WIDER = 1.25
# ... and on a dark ground (light text, drawn heavier: regular reaches 0.12 there): strokes wider than this for their
# size and a quarter wider than the middle of the strokes of the lines on a dark ground in the picture (_dark_strokes).
# Measured 2026-12-05 on 160 pages drawn by Windows here, a dark ground, regular text and headings of weight 600 and
# 700 in Latin letters, Chinese and Japanese (1,420 lines the OCR reads; tools/local/icon_probe/dark_bold): regular
# text no wider than 0.104 and 1.23 times the middle of its picture; of 1,063 regular lines none above both marks; of
# the 159 heavier lines under the mark for bold, 127 above both. The headings of a page of Japanese on a dark ground
# had come back thin (0.111 to 0.125, bold in Chinese and Japanese having thinner strokes than in Latin letters)
DARK_SEMI_THRESHOLD = 0.10
# ... and its strokes at least this many pixels wide. At 11 or 12 pixels a stem is a pixel wide all the same, and with
# its smoothing a tenth of the size: "Settings" in Arial 12 on a dark page of text of 18 was written half bold (1.18
# pixels; the made-up pages of the knock-on check of 2026-12-05, tools/local/icon_probe/dark_bold/made_check.py). On a
# dark ground regular text was 0.72 to 1.56 pixels wide on the 160 pages, the heavier lines 1.89 and more; on the 400
# made-up pages the heavy lines the marks above tell were 1.73 and more
DARK_SEMI_PX = 1.65
BG_TOLERANCE = 10  # colour distance to the background that still counts as background (screenshots are lossless, so a flat background is exactly uniform)

# Words, numbers and URLs are not split. A word: letters of the Latin, Greek and Cyrillic alphabets with their marks
# (the letters of a German, French, Spanish or Portuguese word with a mark on them are letters of that word). Then a
# run of spaces, or any other single character: Chinese and Japanese may go on to the next line after any of them
_WORD = r"A-Za-z0-9_\-+.#/:@%&'’\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u024f\u0300-\u036f\u0370-\u03ff\u0400-\u052f\u1e00-\u1eff"
_TOKEN = re.compile(r"[" + _WORD + r"]+|\s+|.", re.S)
# punctuation that must not start a line; it hangs on the previous line
_NO_LINE_START = set("，。、；：！？）》」』】〕”’…—,.;:!?)]}%")
# opening brackets and quotes that must not end a line; they go with the text that follows
_NO_LINE_END = set("（《「『【〔“‘([{")
_INK_RUN = re.compile(rb"[\x30-\xff]+")  # a run of pixels the text covers by a fifth or more


@lru_cache(maxsize=8)
def _font_files(lang="zh"):
    for regular, bold in FONT_CANDIDATES.get(lang, FONT_CANDIDATES["latin"]):
        if os.path.exists(regular):
            return regular, bold if bold and os.path.exists(bold) else None
    return None, None


@lru_cache(maxsize=512)
def _font_for(size, bold, lang):
    regular, bold_file = _font_files(lang)
    if regular is None:
        return ImageFont.load_default(size)
    return ImageFont.truetype(bold_file if bold and bold_file else regular, size)


def _font(size, bold=False):
    if _use_gdi:
        return gdi_text.font(size, bold, _current_lang)
    return _font_for(size, bold, _current_lang)


def _mid(font):
    """How far the baseline lies below the vertical middle of a line set in this font."""
    if hasattr(font, "ascent"):
        return (font.ascent - font.descent) / 2
    ascent, descent = font.getmetrics()
    return (ascent - descent) / 2


def normalize(text):
    """Is the translation effectively identical to the source (code, brand names)? Then don't redraw."""
    return re.sub(r"[\W_]+", "", text).lower()


def _sign_gone(source, translation):
    """Is the translation simply the source without a character or two at one end of it? Then nothing in it was
    translated (a count, a name), and what the model left out is no text: a small sign standing beside the text (the
    heart before a count of likes, a speech bubble, little bars), which the OCR read as characters. The model sees
    the picture; the OCR does not. Such a block is left as the picture has it: drawn anew, its cover would take the
    sign away with it."""
    was, now = normalize(source), normalize(translation)
    return bool(now) and 0 < len(was) - len(now) <= 3 and (was.endswith(now) or was.startswith(now))


def _more_read(source, translation):
    """Is the translation the source as it stands, with more before or after it? Then nothing was translated here
    either: the line is in two languages (an example in a table: English, then a few words of Chinese), the OCR
    read the one only, and the model, which sees the picture, left the line as it is and handed back all of it.
    Such a line is left as the picture has it: drawn, it would be the same words once more, made small to fit where
    the part the OCR read stood, beside the rest that is still there. (The source is most of it: a translation that
    merely begins with a word of its source is a translation. And so is one with its source after it in brackets,
    "动态工作流（Dynamic workflow）": a term, and how the page itself calls it.)"""
    was, now = normalize(source), normalize(translation)
    if not (4 <= len(was) < len(now) <= 2 * len(was) and (now.startswith(was) or now.endswith(was))):
        return False
    bracketed = re.search(r"[（(]([^（()）]*)[)）]\s*$", translation)
    return not (bracketed and normalize(bracketed.group(1)) == was)


_READ_AS = str.maketrans({"0": "o", "ø": "o", "1": "l", "i": "l", "ı": "l"})


def _read_otherwise(source, translation):
    """Is the translation the source as it stands, which the OCR only read a little otherwise? A line that is not
    translated (code, a name, what a command printed) comes back from the model as it stands in the picture; the
    model sees the picture, and the OCR's reading of such a line is seldom letter for letter what stands there:
    "http://10ca1host:8Ø8Ø" for http://localhost:8080. Asked letter for letter, the line was "translated", and was
    written anew: the same words in the typeface of the page's text, in a block of code. The same line it is when
    the letters are the same once those the OCR takes for one another are taken for one (l, I, 1 and i; o, 0 and
    ø; a letter with its mark and without). Not by how much of the two agrees: a word put into a kindred language
    ("Dokumentation", "Documentation") agrees with its source as far as a line with three letters misread does."""
    def read(text):
        return "".join(c for c in unicodedata.normalize("NFD", normalize(text)) if not unicodedata.combining(c)).translate(_READ_AS)
    was, now = read(source), read(translation)
    return len(was) >= 4 and was == now


def _without_gloss(source, translation):
    """The translation without its own source in brackets at its end ("动态工作流（Dynamic workflow）": "动态工作流"),
    if that is how it ends; else None. (Its own source: the same word, give or take an ending, "Agents" and "Agent".)"""
    bracketed = re.search(r"\s*[（(]([^（()）]*)[)）]\s*$", translation)
    if not bracketed or not translation[:bracketed.start()].strip():
        return None
    was, inside = normalize(source), normalize(bracketed.group(1))
    same = len(inside) >= 3 and abs(len(was) - len(inside)) <= 2 and (was.startswith(inside) or inside.startswith(was))
    return translation[:bracketed.start()].rstrip() if same else None


_MARKS = "\ue000\ue001\ue002\ue003\ue004\ue005\ue006\ue007"  # stand in a text that is laid out for the pictures carried along in it


def _length(font, text, extra=None):
    """How long a text is when drawn. extra: the widths of the marks in it that stand for pictures (see _carried)."""
    if not extra:
        return font.getlength(text)
    return font.getlength("".join(c for c in text if c not in extra)) + sum(extra[c] for c in text if c in extra)


_WIDE_END, _WIDE_START = "，。、；：！？）》」』】〕", "（《「『【〔"   # full-width marks that keep their ink at one side of their place
_empty = {}


def _empty_side(font, mark, after):
    """How much of a full-width mark's place is empty after its ink (or, after=False, before it), as the font draws
    it. "！" "。" "，" and a closing bracket keep their ink at the left and leave more than half of their place
    empty; an opening bracket keeps it at the right. Measured once for a font and a mark."""
    key = (font, mark, after)
    if key not in _empty:
        wide = math.ceil(font.getlength(mark))
        if _use_gdi:
            white = Image.new("RGB", (wide + 8, 3 * font.size), (255, 255, 255))
            box = ImageChops.difference(gdi_text.draw(white, [(4, 2 * font.size, mark, font, (0, 0, 0))]), white).getbbox()
            box = box and (box[0] - 4, box[2] - 4)
        else:
            box = font.getbbox(mark, anchor="ls")
            box = box and (box[0], box[2])
        _empty[key] = 0 if not box else max(0, min(wide, wide - box[1] if after else box[0]))
    return _empty[key]


def _ends_blank(font, text):
    """(what is empty at the beginning of a line of text, what is empty at its end): the empty side of a full-width
    mark that the line begins or ends with, 0 for anything else.

    A line is set about a middle, or ends at a place, as its source did: and of the source it is the ink that was
    measured. Set by its full length, a translation that ends with "！" or "。" stood to the left of the middle by
    half of the mark's empty side, some 8 px at the size of a heading, and ended that whole side before the place
    a line at the right ended at (seen 2026-12-02: a heading over its button)."""
    text = text.rstrip()
    if not text:
        return 0, 0
    return (_empty_side(font, text[0], False) if text[0] in _WIDE_START else 0,
            _empty_side(font, text[-1], True) if text[-1] in _WIDE_END else 0)


def _open_at_end(text):
    """The line without the opening marks it ends with, and those marks. A space after them is dropped with the break."""
    text = text.rstrip()
    i = len(text)
    while i and text[i - 1] in _NO_LINE_END:
        i -= 1
    return text[:i].rstrip(), text[i:]


def wrap(text, font, max_width, extra=None):
    lines = []
    for para in text.splitlines() or [""]:
        cur = ""
        for tok in _TOKEN.findall(para):
            if not cur and tok.isspace():
                continue
            cand = cur + tok
            if _length(font, cand, extra) <= max_width or (cur and tok in _NO_LINE_START):
                cur = cand
                continue
            # the line is full. An opening bracket or quote at its end belongs with the text that follows, so it
            # moves to the next line; a line that is only those marks is not left behind when the next character fits
            held = ""
            if cur:
                kept, held = _open_at_end(cur)
                if kept:
                    lines.append(kept)
                elif not held:
                    lines.append(cur.rstrip())
            if tok.isspace():
                cur = held
                continue
            cur = held
            if cur:
                cand = cur + tok
                if _length(font, cand, extra) <= max_width or tok in _NO_LINE_START:
                    cur = cand
                    continue
                if len(tok) > 1 and _length(font, cur + tok[:1], extra) <= max_width:
                    tok = cur + tok  # split the word, and keep its first character with the opening marks
                    cur = ""
                else:
                    # this width holds the opening mark or the next character, not both
                    lines.append(cur)
                    cur = ""
            while len(tok) > 1 and _length(font, tok, extra) > max_width:  # force-split an overlong word
                cut = len(tok) - 1
                while cut > 1 and _length(font, tok[:cut], extra) > max_width:
                    cut -= 1
                # the piece taken off must not be only the opening marks when one more character still fits
                if (tok[0] in _NO_LINE_END and all(ch in _NO_LINE_END for ch in tok[:cut])
                        and cut < len(tok) and _length(font, tok[:cut + 1], extra) <= max_width):
                    cut += 1
                lines.append(tok[:cut])
                tok = tok[cut:]
            cur = tok
        lines.append(cur.rstrip())
    while len(lines) > 1 and not lines[-1]:
        lines.pop()
    return lines


def _line_height(size):
    return max(size + 2, round(size * 1.28))


def _fit(text, width, height, max_size, min_size, bold, extra=None):
    """Largest font size in [min_size, max_size] that fits width x height."""
    best = None
    lo, hi = min_size, max_size
    while lo <= hi:
        mid = (lo + hi) // 2
        lines = wrap(text, _font(mid, bold), width, extra)
        if len(lines) * _line_height(mid) <= height:
            best = (mid, lines)
            lo = mid + 1
        else:
            hi = mid - 1
    return best


# ---------- colours ----------
def _median_color(pixels):
    n = len(pixels)
    return tuple(sorted(p[c] for p in pixels)[n // 2] for c in range(3))


def _ring_pixels(img, box, thickness=2):
    """Pixels in a ring just outside the box, used to estimate the background colour."""
    x0, y0, x1, y1 = box
    w, h = img.size
    regions = []
    if y0 - thickness >= 0:
        regions.append((x0, y0 - thickness, x1, y0))
    if y1 + thickness <= h:
        regions.append((x0, y1, x1, y1 + thickness))
    if x0 - thickness >= 0:
        regions.append((x0 - thickness, y0, x0, y1))
    if x1 + thickness <= w:
        regions.append((x1, y0, x1 + thickness, y1))
    pixels = []
    for r in regions:
        if r[2] > r[0] and r[3] > r[1]:
            pixels.extend(img.crop(r).get_flattened_data())
    return pixels


def _sample(img, box, limit=8000):
    region = img.crop(box)
    area = region.width * region.height
    if area > limit:
        s = math.sqrt(limit / area)
        region = region.resize((max(1, int(region.width * s)), max(1, int(region.height * s))), Image.NEAREST)
    return list(region.get_flattened_data())


def _luminance(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = c[:3]
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def _contrast(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _readable_on(bg):
    return (0, 0, 0) if _contrast((0, 0, 0), bg) >= _contrast((255, 255, 255), bg) else (255, 255, 255)


def _colors(img, text_box, cover_box):
    """Background colour and text colour of a text box."""
    ring = _ring_pixels(img, cover_box)
    if ring:
        bg = _median_color(ring)
    else:  # the box fills the whole screenshot: use the most common colour
        bg = max(img.crop(cover_box).quantize(16).convert("RGB").getcolors(1 << 16))[1]
    pixels = _sample(img, text_box)
    dists = [sum((p[c] - bg[c]) ** 2 for c in range(3)) for p in pixels]
    far = max(dists, default=0)
    if far < 60 ** 2:
        return bg, _readable_on(bg)
    ink = [(d, p) for p, d in zip(pixels, dists) if d >= far * 0.5]
    # An icon or emoji inside the box has its own colour: keep the ink that leaves the background in the commonest direction
    dirs = [tuple((p[c] - bg[c]) / math.sqrt(d) for c in range(3)) for d, p in ink]
    main = [statistics.median(u[c] for u in dirs) for c in range(3)]
    length = math.sqrt(sum(v * v for v in main)) or 1
    text = [dp for dp, u in zip(ink, dirs) if sum(a * b for a, b in zip(u, main)) >= 0.975 * length] or ink
    # Edge pixels are blends with the background; on thin text they are the majority and wash the colour out.
    # The real colour is in the stroke cores: the 30% of that ink furthest from the background
    text.sort(key=lambda t: t[0])
    fg = _median_color([p for _, p in text[-max(1, len(text) * 3 // 10):]])
    if _contrast(fg, bg) < 3:
        fg = _readable_on(bg)
    return bg, fg


# ---------- layout analysis ----------
_ASCENDERS = set("bdfhklt")  # lowercase letters taller than capitals
_DESCENDERS = set("gjpqy")  # letters with descenders
_BRACKETS = set("()[]{}|")  # as tall as ascenders and as deep as descenders
_SHALLOW = set(",;_Q$@")  # hang below the baseline too, a little less than letters do
# brackets of Chinese, full width (and what the engine for Chinese reads them as): they reach below the characters of
# Chinese about them, a row in most typefaces, two or three in Microsoft JhengHei UI (tests/test_chinese_with_brackets.py)
_HANGING_MARKS = set("（）〔〕【】〖〗《》〈〉「」『』")
_X_HEIGHT = set("acegmnopqrsuvwxyz.,:;-_~+=<>·•…–— ")  # nothing in these rises above the lowercase height
_PLAIN_LOWER = set("aegmnqruy")  # lowercase letters OCR cannot mistake for their capitals (unlike c o s v w x z)


def _ink_rows(img, box):
    """First and one-past-last pixel row of the ink inside an OCR box.

    OCR boxes are a pixel or two loose, and not by the same amount every time; the ink itself is exact, so two lines in the same style measure the same. Falls back to the box (less its usual slack) when the ink cannot be told apart.
    """
    x0, y0, x1, y1 = box
    top, bottom = max(0, y0 - 2), min(img.height, y1 + 2)
    region = img.crop((x0, top, x1, bottom))
    background = tuple(int(v) for v in ImageStat.Stat(region).median)  # most of a text box is background
    r, g, b = ImageChops.difference(region, Image.new("RGB", region.size, background)).split()
    diff = ImageChops.lighter(ImageChops.lighter(r, g), b)
    strongest = diff.getextrema()[1]
    if strongest >= 40:
        data = diff.point(lambda v: 255 if v > strongest * 0.35 else 0).tobytes()
        w = region.width
        counts = [data.count(b"\xff", row * w, (row + 1) * w) for row in range(region.height)]
        # a row inked from end to end is an underline or a border, not text
        inked = [row for row, n in enumerate(counts) if 0 < n <= 0.8 * w]
        if inked and inked[0] > 0 and inked[-1] < region.height - 1:  # ink touching the edge runs on outside: not this line's alone
            return top + inked[0], top + inked[-1] + 1
    return min(y0 + 1, y1 - 1), max(y1 - 1, y0 + 1)


def _level(img, line, ink):
    """The rows the ink of a line takes at the middle of the line, when the text of the picture is not level (a
    photograph of a screen: ocr_win._slant); `ink` (what _ink_rows found in its box) for a line of level text, and
    for one too short for its slant to count.

    From its first word to its last such a line runs down, or up, by its slant times its length, and the rows that
    hold all of its ink are that many more than its text is high: 26 for text of 17, on a line 350 px long that is
    a degree off. Its size was measured from that, bigger than the lines stand apart, and the translations lay one
    over the other. Here the part of the picture that holds the line is set level (each column moved up or down
    by as much as the line has run off at it), and the rows of ink are looked for again: those about the middle,
    which are the line's own (in the corners of such a box stands ink of the lines above and below). When they
    cannot be told apart from those, half of the run is taken off the box above and half below."""
    slant = getattr(line, "slant", 0.0) or 0.0
    x0, y0, x1, y1 = line.box
    run = abs(slant) * (x1 - x0)
    if run < 2:
        return ink
    top, bottom = max(0, y0 - 2), min(img.height, y1 + 2)
    region = img.crop((x0, top, x1, bottom))
    w, h = region.size
    background = tuple(int(v) for v in ImageStat.Stat(region).median)
    flat = region.transform((w, h), Image.AFFINE, (1, 0, 0, slant, 1, -slant * w / 2), resample=Image.BILINEAR, fillcolor=background)
    r, g, b = ImageChops.difference(flat, Image.new("RGB", (w, h), background)).split()
    diff = ImageChops.lighter(ImageChops.lighter(r, g), b)
    strongest = diff.getextrema()[1]
    if strongest >= 40:
        data = diff.point(lambda v: 255 if v > strongest * 0.35 else 0).tobytes()
        inked = [0 < data.count(bytes([255]), row * w, (row + 1) * w) <= 0.8 * w for row in range(h)]
        middle = min((row for row in range(h) if inked[row]), key=lambda row: abs(row - h / 2), default=None)
        if middle is not None:
            first = last = middle
            while first > 0 and inked[first - 1]:
                first -= 1
            while last < h - 1 and inked[last + 1]:
                last += 1
            if first > 0 and last < h - 1 and last - first >= 4:
                return top + first, top + last + 1
    # (the box itself, which is all the words of the line: its height is that of the text and the run together)
    return (y0 + run / 2, y1 - run / 2) if y1 - y0 - run >= 5 else ink


def _script(text):
    """"cjk", "latin" or "other", by the letters in the text."""
    letters = [c for c in text if c.isalpha()]
    if any(ord(c) >= 0x2E80 for c in letters):
        return "cjk"
    if not text.strip():
        return "other"  # (a line with no text to it: found by its ink, in a script no engine here reads)
    if all(c.isascii() or "LATIN" in unicodedata.name(c, "") for c in letters):
        return "latin"
    return "other"


def _drop(text):
    """How far (in em) the lowest ink of a Latin line hangs below its baseline."""
    if any(c in _DESCENDERS or c in _BRACKETS for c in text):
        return 0.22
    return 0.16 if any(c in _SHALLOW for c in text) else 0.0


_HIGH_MARKS = {0x0300, 0x0301, 0x0302, 0x030B, 0x030C, 0x030A, 0x0306}  # grave, acute, circumflex, double acute, caron, ring, breve
_LOW_MARKS = {0x0308, 0x0303, 0x0304, 0x0307}                            # dieresis, tilde, macron, dot above


def _capital_top(text):
    """How far above the baseline (of the size) the ink of a line reaches for a capital letter with a mark above it
    (É, Ó, Š; Ü, Ñ); None for a line with none.

    Such a letter reaches further than anything else in a line, and was counted as a tall letter (0.74): the line
    measured 15 to 27 of a hundred too big. Of three row titles of one size, the one with "Übersicht" came back a
    size bigger than the two beside it, and thinner, its strokes held against a size it did not have; a small
    heading in capitals, "DESCRIPCIÓN", came back half as big again as the headings like it. Measured on text drawn
    by Windows (Segoe UI, Arial): an acute, a grave, a circumflex or a caron reaches 0.90 to 0.94 of the size, a
    dieresis or a tilde 0.85 to 0.89; a capital without, 0.70 to 0.75.
    The OCR reads such a capital as a small letter in a word of capitals, and not always with the mark it has
    ("DESCRIPClöN" for DESCRIPCIÓN): a small letter with a mark, in a word whose other letters are mostly capitals,
    is such a capital, with one mark or the other (0.90)."""
    return max((reach for _, _, reach in _marked_capitals(text)), default=None)


def _marked_capitals(text):
    """The capitals of a text that have a mark above them: (where in the text, the letter without its mark, how far
    it reaches above the baseline, of the size)."""
    at = 0
    for word in re.split(r"(\s+)", text):
        capitals = sum(c.isupper() for c in word)
        shouting = capitals >= 3 and capitals * 2 > sum(c.isalpha() for c in word)
        for i, c in enumerate(word, at):
            if c.isascii() or not c.isalpha() or not (c.isupper() or shouting):
                continue
            bare = unicodedata.normalize("NFD", c)
            marks = {ord(m) for m in bare[1:]}
            if marks & (_HIGH_MARKS | _LOW_MARKS):
                yield i, bare[0].upper(), 0.90 if not c.isupper() else 0.92 if marks & _HIGH_MARKS else 0.87
        at += len(word)


def _mark_rows(img, line, ink):
    """How many of the topmost rows of a line's ink are the marks above its capitals, where the picture shows it;
    0 for a line with no such capital, and where it does not show.

    How far such a mark reaches is not the same in every typeface and size (the acute of an Ó drawn by a browser at
    15 pixels: 0.98 of the size, where Windows draws it at 0.92; Verdana's 1.05): by the usual reach alone a small
    heading in capitals still came back a size bigger than the one like it without a mark. The picture says it
    better. Above the capitals and the tall letters of a line there is nothing but these marks, a few pixels to a
    row, and then the letters begin: after a row with no ink at all, or with three times the ink of any row above.
    That row is looked for no deeper than marks go (a third of the size), and what it gives is taken only when it
    is near what the usual reach gives: where the first such row is the top of the small letters, it is not."""
    reach = _capital_top(line.text)
    x0, y0, x1, y1 = line.box
    top, bottom = ink
    if not reach or getattr(line, "slant", 0) or bottom - top < 8 or x1 <= x0:
        return 0
    region = img.crop((x0, top, x1, bottom))
    background = tuple(int(v) for v in ImageStat.Stat(region).median)
    r, g, b = ImageChops.difference(region, Image.new("RGB", region.size, background)).split()
    diff = ImageChops.lighter(ImageChops.lighter(r, g), b)
    strongest = diff.getextrema()[1]
    if strongest < 40:
        return 0
    data = diff.point(lambda v: 255 if v > strongest * 0.35 else 0).tobytes()
    w = region.width
    counts = [data.count(b"\xff", row * w, (row + 1) * w) for row in range(region.height)]
    usual = (bottom - top) / (reach + _drop(line.text))
    for k in range(1, min(len(counts) - 1, int(0.36 * usual)) + 1):
        if counts[k] and (counts[k - 1] == 0 or counts[k] >= 3 * max(counts[:k])):
            return k if 0.85 * usual <= _size(line, ink, k) <= 1.08 * usual else 0
    return 0


def _line_ink(img, line, ink):
    """The pixels of a line's rows of ink that are ink, as _ink_rows tells them: (bytes of 255 for ink and 0 for the
    rest, row by row, how many to a row); None where they cannot be told (a slanted line, one too small, too faint)."""
    x0, x1 = line.box[0], line.box[2]
    top, bottom = ink
    if getattr(line, "slant", 0) or bottom - top < 6 or x1 - x0 < 6:
        return None
    region = img.crop((x0, top, x1, bottom))
    background = tuple(int(v) for v in ImageStat.Stat(region).median)
    r, g, b = ImageChops.difference(region, Image.new("RGB", region.size, background)).split()
    diff = ImageChops.lighter(ImageChops.lighter(r, g), b)
    strongest = diff.getextrema()[1]
    if strongest < 40:
        return None
    return diff.point(lambda v: 255 if v > strongest * 0.35 else 0).tobytes(), region.width


def _ink_foot(img, line, ink):
    """One past the row of pixels most of the characters of a Latin line stand on, as its ink shows it; None where
    it cannot be told (a line in another script, a slanted one, one too small). The lowest ink of most of its columns
    is on that row; what reaches below it hangs, whatever the OCR read it as: a g, a comma, and in some typefaces a
    3, 4, 5, 7 or 9 (old-style figures: Georgia, Constantia).
    A line of Chinese (or Japanese, Korean) with English words in it: where its characters of Chinese end, when
    letters of those hang below them (_ideographs_foot)."""
    if img is not None and _script(line.text) == "cjk":
        return _ideographs_foot(img, line, ink)
    if img is None or _script(line.text) != "latin":
        return None
    pixels = _line_ink(img, line, ink)
    if pixels is None:
        return None
    (data, w), top = pixels, ink[0]
    lowest = {}
    for c in range(w):
        row = data[c::w].rfind(b"\xff")
        if row >= 0:
            lowest[row] = lowest.get(row, 0) + 1
    if sum(lowest.values()) < 6:
        return None
    return top + max(lowest, key=lambda row: (lowest[row], row)) + 1


def _ideographs_foot(img, line, ink):
    """One past the lowest row of the ink of the characters of Chinese (Japanese, Korean) of a line that has English
    words in it whose letters hang below the line (g, p, y, brackets), or brackets of Chinese (_HANGING_MARKS); None
    for any other line, and where it cannot be told (a line without the engine's own words, too few characters of
    Chinese, ...).

    Those letters reach further down than the characters do, a tenth of the size and more (Microsoft YaHei UI, and
    Segoe UI, which draws its Chinese in that): measured by all of its ink as Chinese is, such a line came out one or
    two sizes bigger than the rows of Chinese alone about it; and so did a line with brackets of Chinese in
    Microsoft JhengHei UI. The characters end where the lowest ink of the columns of the words the engine read as
    characters of Chinese ends (tests/test_chinese_with_english_words.py, test_chinese_with_brackets.py)."""
    words = getattr(line, "words", None)
    if not words or not any(c in _DESCENDERS or c in _BRACKETS or c in _HANGING_MARKS for c in line.text):
        return None
    # (and its other marks, full width: a comma of Chinese reaches a row further down than the characters do, and a
    # line of Chinese alone is measured with it)
    own = [box for text, box in words if all(ord(c) >= 0x2E80 and c not in _HANGING_MARKS for c in text)]
    pixels = _line_ink(img, line, ink) if len(own) >= 2 else None
    if pixels is None:
        return None
    (data, w), (top, bottom), x0 = pixels, ink, line.box[0]
    lowest = -1
    for bx0, _, bx1, _ in own:
        rim = max(1, round(0.1 * (bx1 - bx0)))   # (not the edge of the letter beside it: the hook of a j reaches back)
        for c in range(max(0, round(bx0) - x0 + rim), min(w, round(bx1) - x0 - rim)):
            lowest = max(lowest, data[c::w].rfind(b"\xff"))
    foot = top + lowest + 1
    # (characters of Chinese take most of the height of the line: a few that stand high, as 一 does, tell nothing)
    return foot if lowest >= 0 and foot - top >= 0.75 * (bottom - top) else None


def _feet(img, lines, ink):
    """{line id: what its characters stand on, as its ink shows it (_ink_foot)}, looked for once for a picture: the
    sizes of its lines and their baselines are both measured by it (each had looked for itself, and a page of 395
    lines took 180 milliseconds longer: the review of 2026-12-07)."""
    return {l.id: _ink_foot(img, l, ink[l.id]) for l in lines}


def _standing(text, ink, foot, marks=0):
    """How many rows of a line's ink stand above the line its characters stand on, when its ink hangs below that line
    further than the characters as read say it does; None otherwise.

    A line none of whose characters as read hangs, whose ink hangs all the same: figures of the old style, 3 4 5 7 9
    in Georgia or Constantia, or a letter the OCR read otherwise. Its ink was measured as text, a fifth again as tall:
    "3 of 12 selected" of 36 pixels in Georgia came out 45 (of the blocks of 400 made pages measured 15 per cent or
    more too big, nine in ten were in Georgia). And a line whose only character that hangs is a comma or the like,
    which hangs less in one typeface than the usual reach of one (Segoe UI) and more in another. Those are measured to
    what their characters stand on, as the ink shows it (_ink_foot). Not where a letter that hangs is read: the measure
    by the letters is the closer one there, its ratios having been taken with what hangs, over many typefaces (by the
    ink, Verdana and Tahoma came out bigger on four times as many blocks)."""
    drop = _drop(text)
    if foot is None or drop >= 0.2 or not ink[0] < foot < ink[1]:
        return None
    above, below = foot - ink[0] - marks, ink[1] - foot
    least = max(2, 0.12 * above) if drop == 0 else 1   # (no less than what a round letter's foot goes below a flat one's)
    return above if above > 0 and least <= below <= 0.4 * above else None


def _size(line, ink, marks=0, foot=None):
    """Estimate the font size of a source line from the height of its ink.

    How tall the ink is depends on the letters in the line: ink height = (top + drop) * size, with top = 0.74 when there are ascenders or brackets, 0.72 with capitals, digits or dotted letters, 0.52 with nothing but a/c/e-type lowercase. Checked against 16,000 lines of known size (browser-drawn and GDI-drawn, 8 fonts, 12-24 px) and centred on Segoe UI and Arial, whose proportions most interface fonts share: those come out within 1 px 95% of the time, wide faces like Verdana about half a pixel large, serif and narrow faces about 1 px small. Chinese text: ink height = 0.94 * size.
    marks: how many of the topmost rows of the ink are the marks above its capitals (_mark_rows), when that is known: the line is then measured without them, as the same line with bare capitals.
    foot: what its characters stand on, as the ink shows it (_ink_foot), when that is known: a line whose ink hangs below it further than the characters read say is measured to it (_standing).
    """
    rows, ratio = _measure(line, ink, marks, foot)
    return rows / ratio


def _measure(line, ink, marks=0, foot=None):
    """(how many rows of a line's ink its size is measured by, the part of the size those rows are, as its
    characters say): see _size. Two lines with the same part whose rows are not as many are not of one size."""
    h = ink[1] - ink[0] - marks
    text = line.text
    script = _script(text)
    if script == "cjk":
        # (with English letters in it that hang below its characters of Chinese: measured to where those end, as
        # Chinese alone is, _ideographs_foot)
        return (foot - ink[0] - marks if foot is not None and ink[0] < foot < ink[1] else h), 0.94
    if script == "other":  # not measured: take the ink as spanning ascender to descender
        return h, 0.96
    marked = _capital_top(text)
    if marked and marks:
        bare = dict((i, c) for i, c, _ in _marked_capitals(text))
        text, marked = "".join(bare.get(i, c) for i, c in enumerate(text)), None
    if marked:
        top = marked
    elif any(c in _ASCENDERS or c in _BRACKETS or (c.isalpha() and not c.isascii()) for c in text):
        top = 0.74
    elif all(c in _X_HEIGHT for c in text) and any(c in _PLAIN_LOWER for c in text):
        top = 0.52
    else:
        top = 0.72
    above = _standing(text, ink, foot, marks)   # (foot: see _ink_foot)
    if above is not None:
        return above, top
    return h, top + _drop(text)


LEAST_SIZE = 4  # (pixels) what measures smaller than this is no text: nothing so small is read


def _row_sizes(lines, ink, img=None, feet=None):
    """Font size of every source line. Text on one row with similar height usually shares a size (a row of buttons, a table header), and the row's median is steadier than any single line.
    img: the picture, to see in it how many rows the marks above capitals take (_mark_rows); without it, by their usual reach.
    feet: what the characters of each line stand on (_feet), when that has been looked for already."""
    feet = _feet(img, lines, ink) if feet is None else feet
    made = {l.id: _measure(l, ink[l.id], _mark_rows(img, l, ink[l.id]) if img is not None else 0, feet[l.id]) for l in lines}
    own = {i: rows / ratio for i, (rows, ratio) in made.items()}
    latin = {l.id: _script(l.text) == "latin" for l in lines}

    def apart(i, j):
        # Two lines whose characters make the same part of a size (_measure), whose ink is not as many rows tall, are
        # of two sizes, however near: put with each other, on a row or on the page, one was written a size or two off
        # (15 and 16, 18 and 20 most of all). What is put into one size is lines measured with different parts, where
        # the part, being had from the letters, is off a little: that is what the putting together is for. (Found by
        # an outside look at the measures of 400 made pages, 2026-12-05; tests/test_sizes_kept_apart.py)
        # Latin lines only: the part of a line in Chinese or Japanese is one for every character, and how tall the ink
        # of each is differs; two lines of one size of them are a row of ink apart now and then (test_layout 19)
        return latin[i] and latin[j] and abs(made[i][1] - made[j][1]) < 1e-6 and abs(made[i][0] - made[j][0]) >= 1
    # a character or two say little about a size: an icon the OCR took for a letter, a bullet, "OK". Such a line
    # takes the size of the text beside it, and gives none to it
    telling = {l.id for l in lines if sum(c.isalnum() for c in l.text) >= 3}
    result = {}
    for a in lines:
        ha, ca = a.box[3] - a.box[1], (a.box[1] + a.box[3]) / 2
        same = []
        for b in lines:
            hb, cb = b.box[3] - b.box[1], (b.box[1] + b.box[3]) / 2
            if b.id in telling and abs(ca - cb) <= 0.3 * min(ha, hb) and max(ha, hb) <= 1.4 * min(ha, hb) and not apart(a.id, b.id):
                same.append(own[b.id])
        result[a.id] = statistics.median(same) if same else own[a.id]
    # Lines of one size, one under the other, measure a little differently: how tall the ink of a line is depends on
    # the characters it happens to have. Drawn by that, one line of a paragraph comes out a size smaller than the
    # next. Sizes within a few per cent of each other are one size: that of most of the text among them
    wide = {l.id: max(1, l.box[2] - l.box[0]) for l in lines}
    # (... among the lines that tell a size. One that tells little of it, a sign the OCR read as a character or two,
    # gives none to the text about it here either: a ring read as "0", measured by its own ink a size or two away from
    # the text beside it, drew the size of the text of the whole picture after it. It takes the size of the text of
    # its row, or of the picture, below. In a picture with no line that tells a size, they are all the text there is)
    left = {i: v for i, v in result.items() if i in telling} or dict(result)

    company = {}   # {line i: (its members, how wide they are all together)}, kept from one turn to the next
    # (the lines left by their size, to find those within a few per cent of one without going through them all; taken
    # in the order they are left in, as before)
    place = {i: n for n, i in enumerate(left)}
    ranked = sorted((v, place[i], i) for i, v in left.items())
    values = [r[0] for r in ranked]
    part = {i: round(made[i][1], 4) for i in left}

    def members(i):
        # (the lines of one size with line i: within a few per cent of it; of those measured with its part of a size,
        # those of its rows; of each other part, those of the rows of the one nearest it. So no two lines apart are
        # ever of one size, nor brought together by a third)
        if i not in company:
            out = worked_out(i)
            company[i] = (out, sum(wide[j] for j in out))
        return company[i][0]

    def weight(i):
        members(i)
        return company[i][1]

    def worked_out(i):
        v = left[i]
        lo, hi = bisect.bisect_left(values, 0.93 * v - 1e-6), bisect.bisect_right(values, 1.07 * v + 1e-6)
        near = sorted((r[2] for r in ranked[lo:hi] if abs(left[r[2]] - v) <= 0.07 * v), key=place.get)
        kinds = {}
        for j in near:
            kinds.setdefault(part[j], []).append(j)
        out = []
        for kind, js in kinds.items():
            if kind == part[i]:
                out += [j for j in js if not apart(i, j)]
            else:
                best = min(js, key=lambda j: abs(left[j] - v))
                out += [j for j in js if not (latin[j] and latin[best]) or abs(made[j][0] - made[best][0]) < 1]
        return out

    while left:
        anchor = max(left, key=lambda i: (weight(i), -i if isinstance(i, int) else 0))
        group = sorted((left[i], i) for i in members(anchor))
        half, run = sum(wide[i] for _, i in group) / 2, 0
        for v, i in group:  # (the middle one of them, each counting for as much as it is wide)
            run += wide[i]
            if run >= half:
                break
        for _, i in group:
            result[i] = v
            del left[i]
        # (the members of a line are of the lines left within a few per cent of it: only where a line taken away now
        # was among those are they worked out again. Worked out anew for every line at every turn, 600 lines of ten
        # sizes took four times as long: the review of 2026-12-07)
        taken = [u for u, _ in group]
        for j in list(company):
            if j not in left or any(abs(u - left[j]) <= 0.07 * left[j] for u in taken):
                del company[j]
        ranked = [r for r in ranked if r[2] in left]
        values = [r[0] for r in ranked]
    if any(l.id in telling for l in lines):
        sizes = sorted({result[i] for i in telling})
        for a in lines:
            if a.id in telling:
                continue
            ha, ca = a.box[3] - a.box[1], (a.box[1] + a.box[3]) / 2
            row = [result[b.id] for b in lines if b.id in telling and abs(ca - (b.box[1] + b.box[3]) / 2) <= 0.3 * min(ha, b.box[3] - b.box[1])
                   and max(ha, b.box[3] - b.box[1]) <= 1.4 * min(ha, b.box[3] - b.box[1])]
            if row:
                result[a.id] = statistics.median(row)
            else:
                near = [v for v in sizes if abs(result[a.id] - v) <= 0.07 * v]
                if near:
                    result[a.id] = min(near, key=lambda v: abs(v - result[a.id]))
    # A stretch whose own ink gives no size: a dash one pixel high, which the OCR gives in a box two high. A stroke
    # from end to end of its box is a rule and no ink (_ink_rows), so nothing is left to measure; and no text is as
    # flat as that box, so the rule at the top finds it no text to take a size from. It takes the size of the text
    # on its row: the nearest stretch there that has text to measure; with nothing on its row, that of the nearest
    # text of the picture; in a picture with no text to measure at all, the height of its box. Never nothing: a
    # size of 0 stopped the whole picture from being drawn (a block's weight is told by dividing by it), and the
    # translation, which had come back, was shown as text only. Last of all, when the sizes of the text are
    # settled: such a stretch says nothing of a size, and is not to weigh in what size its neighbours are
    text = [b for b in lines if b.id in telling and result[b.id] >= LEAST_SIZE]
    for a in lines:
        if result[a.id] >= LEAST_SIZE:
            continue
        ca = (a.box[1] + a.box[3]) / 2
        row = [b for b in text if b.box[1] <= ca <= b.box[3]]
        aside = lambda b: max(0, b.box[0] - a.box[2], a.box[0] - b.box[2])
        apart = lambda b: max(0, b.box[1] - a.box[3], a.box[1] - b.box[3])
        if row:
            result[a.id] = result[min(row, key=aside).id]
        elif text:
            result[a.id] = result[min(text, key=lambda b: (apart(b), aside(b))).id]
        else:
            result[a.id] = max(1.0, result[a.id], a.box[3] - a.box[1])
    return result


def _baseline(line, ink, size, foot=None):
    """Estimate the baseline of a source line: the bottom of its ink, less whatever hangs below the baseline.

    Against the same 16,000 lines, 97% of these estimates land within 1 px of the truth.
    """
    script = _script(line.text)
    if script == "cjk":  # ideographs reach a little below the baseline Latin letters stand on
        # (with English letters in it that hang below its characters of Chinese: from where those end, _ideographs_foot)
        return (foot if foot is not None and ink[0] < foot < ink[1] else ink[1]) - 0.11 * size
    if script == "other":  # not measured: the middle of the ink is the middle of the line
        return (ink[0] + ink[1]) / 2 + 0.38 * size
    if _standing(line.text, ink, foot) is not None:   # (where the ink hangs further than what is read says: see _size)
        return foot
    return ink[1] - _drop(line.text) * size


def _row_baselines(lines, ink, sizes, img=None, feet=None):
    """Baseline of every source line. Lines on one row get a single shared value, so a row of labels cannot come out uneven by the odd pixel.
    img: the picture, to see in it what the characters of a line stand on (_ink_foot); feet: that, when it has been
    looked for already (_feet)."""
    feet = _feet(img, lines, ink) if feet is None else feet
    est = {l.id: _baseline(l, ink[l.id], sizes[l.id], feet[l.id]) for l in lines}
    order = sorted(lines, key=lambda l: est[l.id])
    result = {}
    i = 0
    while i < len(order):
        first = est[order[i].id]
        tolerance = max(2, 0.15 * sizes[order[i].id])
        j = i + 1
        while j < len(order) and est[order[j].id] - first <= tolerance:
            j += 1
        shared = statistics.median(est[l.id] for l in order[i:j])
        for l in order[i:j]:
            result[l.id] = shared
        i = j
    return result


def _rows(members, baselines, size):
    """Baselines of the rows of one block, top to bottom. Evenly spaced rows (a paragraph) are put on an exact grid."""
    values = sorted(baselines[m.id] for m in members)
    groups = [[values[0]]]
    for v in values[1:]:
        if v - groups[-1][-1] > size * 0.5:
            groups.append([v])
        else:
            groups[-1].append(v)
    rows = [statistics.median(g) for g in groups]
    n = len(rows)
    if n >= 3:
        mean_i, mean_r = (n - 1) / 2, sum(rows) / n
        pitch = sum((i - mean_i) * (r - mean_r) for i, r in enumerate(rows)) / sum((i - mean_i) ** 2 for i in range(n))
        grid = [mean_r + (i - mean_i) * pitch for i in range(n)]
        if max(abs(g - r) for g, r in zip(grid, rows)) <= 1.5:
            return grid
    return rows


def _stroke_width(img, box, bg, fg):
    """Typical stroke width in pixels, to a fraction of a pixel: the ink in each horizontal run through the glyphs, where a pixel the text half covers counts as half.

    Counting whole pixels instead doubles a 1.4 px stem that straddles two pixels: regular text drawn by a browser was taken for bold a third of the time.
    """
    x0, y0, x1, y1 = box
    if y1 - y0 < 6 or x1 <= x0:
        return 0.0
    region = img.crop(box)
    diff = ImageChops.difference(region, Image.new("RGB", region.size, bg)).convert("L")
    full = ImageChops.difference(Image.new("RGB", (1, 1), fg), Image.new("RGB", (1, 1), bg)).convert("L").getpixel((0, 0))
    if full < 16:
        return 0.0
    coverage = diff.point(lambda v: min(255, v * 255 // full)).tobytes()
    w = region.width
    runs = sorted(sum(m.group(0)) for row in range(region.height)
                  for m in _INK_RUN.finditer(coverage, row * w, (row + 1) * w))
    # a little below the median: runs along horizontal strokes are long and pull the middle up
    return runs[len(runs) * 2 // 5] / 255 if runs else 0.0


def _is_background(p, bg):
    return max(abs(p[c] - bg[c]) for c in range(3)) <= BG_TOLERANCE


def _free_span(px, size, cover, bg):
    """Scan outwards from the text to see how far the same background colour continues (e.g. to a button's edges)."""
    x0, y0, x1, y1 = cover
    width = size[0]
    left, right = 0, width
    for k in range(5):
        y = min(y1 - 1, y0 + (y1 - y0) * k // 4)
        x = x0 - 1
        while x >= 0 and _is_background(px[x, y], bg):
            x -= 1
        left = max(left, x + 1)
        x = x1
        while x < width and _is_background(px[x, y], bg):
            x += 1
        right = min(right, x)
    return left, right


def _fades_out(img, box, bg, fg):
    """How far a line goes on to the right past where the OCR read it, paler than its text: a row with no room for all
    of its text lets the text fade out at the end, and the last letters are too pale for the OCR. Covered only as far
    as the OCR read, the line left them standing after its translation, a pale stroke or letter by itself. Returns
    where that pale end stops (the line's own right edge when there is none).

    This is only looked for after a line that is fading out where the OCR left off: its last letters paler than the
    ones before them. (A pale thing after a line that ends as dark as it began is something else: the frame of a tag,
    which is dealt with as a shape that the cover cuts, see _cut_shapes.) What counts then: ink close after the line
    (nearer than words of one line stand to what is no longer of the line) and much paler than the line's text.
    Something as dark as the text is something else, a sign, an arrow: it stays. And so does what runs the whole
    height of the line, however pale: the edge of a frame, a rule."""
    x0, y0, x1, y1 = box
    height = y1 - y0
    full = max(abs(fg[c] - bg[c]) for c in range(3))
    last, back = max(2, round(0.3 * height)), max(6, height)
    region = img.crop((max(x0, x1 - back), y0, min(img.width, x1 + 4 * height), y1))
    inside = x1 - max(x0, x1 - back)
    if region.width - inside < 1 or inside <= last or height < 4 or full < 40:
        return x1
    r, g, b = ImageChops.difference(region, Image.new("RGB", region.size, tuple(bg[:3]))).split()
    whole = ImageChops.lighter(ImageChops.lighter(r, g), b)
    strengths = [max(whole.crop((x, 0, x + 1, height)).tobytes()) for x in range(inside)]
    if max(strengths[-last:]) > 0.75 * max(strengths[:-last]):
        return x1                                        # (the line ends as dark as it was: it does not fade out)
    data = whole.crop((inside, 0, region.width, height)).tobytes()
    w = region.width - inside
    end, gap, stretch = x1, 0, False   # (stretch: is this column in a stretch of pale ink that has not ended yet)
    for i in range(w):
        column = data[i::w]
        strongest = max(column)
        if strongest > 3:
            if strongest > 0.6 * full or sum(v > 3 for v in column) >= height - 1:
                return end  # (the pale columns just before something dark are its own soft edge: they stay with it)
            gap, stretch = 0, True
        else:
            if stretch:
                end, stretch = x1 + i, False
            gap += 1
            if gap >= 0.5 * height:  # (as ocr_win.APART: a gap this wide is no space between words of one line)
                return end
    return x1 + w if stretch else end


def _shut_in(px, size, cover, bg, span, reach):
    """Is the free room round a line (see _free_span) shut in on both sides by something that runs the height of the
    line: the edge of a button, of a field, of the picture? Not so when it ends, on either side, at a small thing that
    stands on the line's row (a sign, an arrow, a word): there the picture is free again above or below that thing,
    and a look along the top or the bottom of the line runs on past it, by more than `reach`."""
    x0, y0, x1, y1 = cover
    width = size[0]
    for step, start, end in ((-1, x0 - 1, span[0]), (1, x1, span[1])):
        for k in range(5):
            y = min(y1 - 1, y0 + (y1 - y0) * k // 4)
            x = start
            while 0 <= x < width and _is_background(px[x, y], bg):
                x += step
            if (end - (x + 1) if step < 0 else x - end) > reach:
                return False
    return True


def _centered(members, text_box, span, size):
    """Is the source centred? Single line: left and right margins about equal; multiple lines: the line centres line up."""
    x0, _, x1, _ = text_box
    if len(members) == 1:
        lm, rm = x0 - span[0], span[1] - x1
        return lm >= 4 and rm >= 4 and abs(lm - rm) <= max(4, 0.15 * max(lm, rm))
    centers = [(m.box[0] + m.box[2]) / 2 for m in members]
    widths = [m.box[2] - m.box[0] for m in members]
    return max(centers) - min(centers) <= max(3, size * 0.3) and max(widths) - min(widths) > size


def _line_strokes(img, lines, sizes):
    """{line id: (its ground, its ink, how wide its strokes are for its size, how wide it is)} of the lines of a
    picture whose strokes say something (not a line without a size, one under 6 pixels high, nor a sign or two
    short of three times as wide as high). Measured once for a picture, for its regular text (_plain_strokes) and
    for its text on a dark ground (_dark_strokes) alike: each had measured every line by itself, and a page of 395
    lines took 590 milliseconds longer (the review of 2026-12-07)."""
    found = {}
    for l in lines:
        x0, y0, x1, y1 = l.box
        size = sizes.get(l.id)
        if not size or y1 - y0 < 6 or sum(c.isalnum() for c in l.text) < 3 and x1 - x0 < 3 * (y1 - y0):
            continue
        pad = max(2, round((y1 - y0) * 0.15))
        bg, fg = _colors(img, l.box, (max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad)))
        found[l.id] = (bg, fg, _stroke_width(img, l.box, bg, fg) / size, x1 - x0)
    return found


def _page_strokes(img, lines, memo):
    """The strokes of a picture's regular text and of its text on a dark ground, into memo, the lines measured once."""
    measured = _line_strokes(img, lines, memo["sizes"])
    memo["plain strokes"] = _plain_strokes(img, lines, memo["sizes"], measured)
    memo["dark strokes"] = _dark_strokes(img, lines, memo["sizes"], measured)


def _plain_strokes(img, lines, sizes, measured=None):
    """How wide the strokes of a picture's regular text are for its size: of its lines of dark text on a light
    ground whose strokes are regular beyond doubt (SEMI_THRESHOLD or under), the middle one, each counting for as
    much as it is wide. None for a picture with no such line: there is nothing then to call other text bolder than.
    measured: what _line_strokes found of the lines, when they have been measured already."""
    measured = _line_strokes(img, lines, sizes) if measured is None else measured
    found = []
    for l in lines:
        if l.id not in measured:
            continue
        bg, fg, wide, w = measured[l.id]
        if sum(bg) > sum(fg) and 0 < wide <= SEMI_THRESHOLD:
            found.append((wide, w))
    if not found:
        return None
    found.sort()
    half, run = sum(w for _, w in found) / 2, 0
    for wide, w in found:
        run += w
        if run >= half:
            return wide


def _dark_strokes(img, lines, sizes, measured=None):
    """How wide the strokes of the text on a dark ground of a picture are for its size, by script ({_script: width}):
    of its lines of light text on a dark ground in each script, the middle one, each counting for as much as it is wide
    (what the program can know: the weights are not; the regular text is most of a page and wider than its headings).
    By script: Latin letters are heavier for their size than Chinese or Japanese characters are, and on a page of
    both the headings in Japanese (0.120, 0.125) were no wider than the names and numbers in Latin letters (0.11 to
    0.13), where its regular Japanese was 0.066 to 0.096. {} for a picture with no such line.
    measured: what _line_strokes found of the lines, when they have been measured already."""
    measured = _line_strokes(img, lines, sizes) if measured is None else measured
    by = {}
    for l in lines:
        by.setdefault(_script(l.text), []).append(l)
    return {script: wide for script, its in by.items() if (wide := _dark_middle(its, measured)) is not None}


def _dark_middle(lines, measured):
    """The middle of the stroke widths of those lines that are light text on a dark ground (see _dark_strokes)."""
    found = []
    for l in lines:
        if l.id not in measured:
            continue
        bg, fg, wide, w = measured[l.id]
        if sum(bg) < sum(fg) and wide > 0:
            found.append((wide, w))
    if not found:
        return None
    found.sort()
    half, run = sum(w for _, w in found) / 2, 0
    for wide, w in found:
        run += w
        if run >= half:
            return wide


def _analyze(img, px, members, sizes, baselines, beside=(), plain=None, keep=(), dark=None):
    """Position, font size, colours, weight, alignment and row baselines of one text block (computed once per translation).
    beside: the boxes of what stands on the same row as the block's text and is not in the block.
    plain: how wide the strokes of the picture's regular text are for its size (_plain_strokes), to tell half bold by.
    dark: ... and those of its text on a dark ground (_dark_strokes), to tell half bold on a dark ground by."""
    width, height = img.size
    x0 = min(m.box[0] for m in members)
    y0 = min(m.box[1] for m in members)
    x1 = max(m.box[2] for m in members)
    y1 = max(m.box[3] for m in members)
    size = statistics.median(sizes[m.id] for m in members)
    pad = max(2, round((y1 - y0) / len(members) * 0.15))
    cover = (max(0, x0 - pad), max(0, y0 - pad), min(width, x1 + pad), min(height, y1 + pad))
    # (a sign at an end of a line that is the picture's, not text (see _end_sign: keep), is not covered: the cover
    # stops short of it however close it stands)
    for k in keep:
        if k[2] <= x0 + 1:
            cover = (max(cover[0], k[2]), cover[1], cover[2], cover[3])
        elif k[0] >= x1 - 1:
            cover = (cover[0], cover[1], min(cover[2], k[0]), cover[3])
    sample = (x0, y0, x1, y1)
    if all(m.text[:1] in _BULLETS for m in members) and x0 + 1.5 * size < x1 - size:
        sample = (round(x0 + 1.5 * size), y0, x1, y1)  # a leading "bullet" is often a coloured icon: keep it out of the text colour
    bg, fg = _colors(img, sample, cover)
    strokes = [_stroke_width(img, m.box, bg, fg) / sizes[m.id] for m in members]
    bold = sum(s > BOLD_THRESHOLD for s in strokes) * 2 > len(members)
    light = sum(bg) > sum(fg)
    # (half bold: see SEMI_THRESHOLD, DARK_SEMI_THRESHOLD. On a dark ground, against the text of its own script)
    ground = plain if light else (dark or {}).get(_script(" ".join(m.text for m in members)))
    if not bold and ground:
        mark = max(SEMI_THRESHOLD if light else DARK_SEMI_THRESHOLD, SEMI_WIDER * ground)
        told = [(m, s) for m, s in zip(members, strokes) if sum(c.isalnum() for c in m.text) >= 3]
        # (on a dark ground no stroke narrower than DARK_SEMI_PX: small text is wide for its size)
        told = [(m, s if light or s * sizes[m.id] >= DARK_SEMI_PX else 0) for m, s in told]
        if told and sum(s > mark for _, s in told) * 2 > len(told):
            # (the size of a line is that of the lines like it, to a few per cent (_row_sizes): a line a size bigger
            # than the text about it, taken for their size, has strokes too wide for it and is no heavier than they.
            # So against its own size too, as its own ink gives it, where that is the bigger)
            rows = {m.id: _level(img, m, _ink_rows(img, m.box)) for m, _ in told}
            own = [s * sizes[m.id] / max(sizes[m.id], _size(m, rows[m.id], _mark_rows(img, m, rows[m.id]))) for m, s in told]
            if sum(s > mark for s in own) * 2 > len(own):
                bold = gdi_text.SEMIBOLD
    if len(members) == 1:  # (a single line that fades out at its end: the pale last letters are covered with it)
        cover = (cover[0], cover[1], max(cover[2], min(width, _fades_out(img, (x0, y0, x1, y1), bg, fg) + pad)), cover[3])
    span = _free_span(px, img.size, cover, bg)
    centered = _centered(members, (x0, y0, x1, y1), span, size)
    # (... of a single line only when there is room about it at all. On a ground that is not of one colour, a
    # photograph, the free stretch ends at the cover itself on both sides: "as much room before it as after it"
    # is then the few pixels the cover stands off the text, the same on both sides of every line, and three lines
    # that begin at one place were each set about their own middle)
    if centered and len(members) == 1 and (span[0] >= cover[0] or span[1] <= cover[2]):
        centered = False
    # (as much room before a line as after it makes it a centred label only when that room is the inside of something,
    # a button. Where it ends at what stands beside the line on its row, a sign before it, the next sentence after it,
    # it is the space between two things in a row, and the line begins where it begins)
    if centered and any(span[0] - 2 <= b[2] <= x0 or x1 <= b[0] <= span[1] + 2 for b in beside):
        centered = False
    # (... and so it is where the room ends at something small that the OCR did not read, or read as a line of its
    # own: a sign before the line, the arrow at the end of a row, a time after it)
    if centered and len(members) == 1 and not _shut_in(px, img.size, cover, bg, span, max(3, round(0.6 * size))):
        centered = False
    more = [m for m in _cut_shapes(img, cover, bg, size) if not any(m[0] < k[2] and k[0] < m[2] and m[1] < k[3] and k[1] < m[3] for k in keep)]
    return (x0, y0, x1, y1), size, pad, cover, bg, fg, bold, span, centered, more, _rows(members, baselines, size)


def _cut_shapes(img, cover, bg, size):
    """What else is to be covered with a block: boxes round the part that stands outside its cover of every small
    shape the cover cuts in two.

    A tag at the end of a line has a rounded frame round it. The line's cover takes the tag's word and the left of
    the frame, and would leave the right end of the frame standing by itself. Such a shape goes whole. What runs on
    (a rule under a heading, the border of a table) is left as it is, and so is a letter of a neighbouring line that
    the cover merely touches from above or below."""
    width, height = img.size
    x0, y0, x1, y1 = cover
    reach_x, reach_y = round(1.6 * size), round(0.8 * size)
    left, top = max(0, x0 - reach_x), max(0, y0 - reach_y)
    region = img.crop((left, top, min(width, x1 + reach_x), min(height, y1 + reach_y)))
    r, g, b = ImageChops.difference(region, Image.new("RGB", region.size, tuple(bg[:3]))).split()
    ink = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > BG_TOLERANCE else 0).tobytes()
    w, h = region.size
    cx0, cy0, cx1, cy1 = x0 - left, y0 - top, x1 - left, y1 - top  # the cover, within the region
    if not any(ink):
        return []

    def outside(x, y):
        return 0 <= x < w and 0 <= y < h and not (cx0 <= x < cx1 and cy0 <= y < cy1)

    around = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
    edge = [(x, y) for x in range(cx0, cx1) for y in {cy0, cy1 - 1}] + [(x, y) for y in range(cy0, cy1) for x in {cx0, cx1 - 1}]
    seen, shapes = {}, []
    for ex, ey in edge:
        if not ink[ey * w + ex]:
            continue
        for dx, dy in around:
            x, y = ex + dx, ey + dy
            if not outside(x, y) or not ink[y * w + x]:
                continue
            sideways = x < cx0 or x >= cx1  # it leaves the cover to the left or right, not upwards or downwards
            if (x, y) in seen:
                shapes[seen[(x, y)]]["sideways"] |= sideways
                continue
            shape = {"sideways": sideways, "runs on": False, "pixels": 0, "box": [x, y, x, y]}
            seen[(x, y)] = len(shapes)
            todo = [(x, y)]
            while todo:
                px, py = todo.pop()
                shape["pixels"] += 1
                box = shape["box"]
                box[0], box[1], box[2], box[3] = min(box[0], px), min(box[1], py), max(box[2], px), max(box[3], py)
                if px in (0, w - 1) or py in (0, h - 1):
                    shape["runs on"] = True
                for ddx, ddy in around:
                    qx, qy = px + ddx, py + ddy
                    if outside(qx, qy) and ink[qy * w + qx]:
                        known = seen.get((qx, qy))
                        if known is None:
                            seen[(qx, qy)] = len(shapes)
                            todo.append((qx, qy))
                        elif known != len(shapes) and shapes[known]["runs on"]:
                            shape["runs on"] = True  # more of a shape that was found to run on, and left at that (below)
                if shape["runs on"]:
                    # It is no small shape, and is left as it is: the rest of it need not be walked through. (On a
                    # background that is not one colour, a gradient or a photograph, nearly all that lies round the
                    # cover is one such shape, and walking through it took fifty times as long as the whole search
                    # takes on a plain page, for every block.) What is left of it is told later by its touching this
                    break
            shapes.append(shape)
    boxes = []
    for shape in shapes:
        bx0, by0, bx1, by1 = shape["box"]
        if shape["runs on"] or not (shape["sideways"] or bx1 - bx0 >= 2 * size):
            continue
        alone = sum(1 for y in range(by0, by1 + 1) for x in range(bx0, bx1 + 1) if outside(x, y) and ink[y * w + x])
        if alone == shape["pixels"]:  # nothing else stands within its box: covering the box takes the shape and only the shape
            boxes.append((left + bx0, top + by0, left + bx1 + 1, top + by1 + 1))
    return boxes


_SENTENCE_END = re.compile(r"[.!?。！？…]+[\"'”’」』）)\]]*")


def _carried(members, translation, framed, memo):
    """A tag in a frame of its own (ocr_win._frames) that stands beside a block's text is carried along as a picture:
    frame, small letters and all, to the place in the translation where it belongs, instead of being covered and
    its word written out in the size of the text around it.

    Returns the block's lines without such tags, the translation with a mark (one of _MARKS) where each goes, and
    {mark: the tag's line}. Carried are: a framed line of the block whose word the translation has kept as it is
    (it goes where that word stands), and a framed line beside one of the block's lines that the model gave a block
    of its own (after the sentence it followed; at the end, when it followed the block's last line)."""
    tags = {}
    plain = [m for m in members if not getattr(m, "frame", None)]
    if not plain or not framed:
        return members, translation, tags
    order = [m.id for m in members]
    total = max(1, sum(len(m.text) for m in members))
    for tag in [m for m in members if getattr(m, "frame", None)]:
        found = list(re.finditer(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(tag.text), translation)) if len(tags) < len(_MARKS) else []
        if not found:
            plain.append(tag)  # its word was translated, or left out: it is text like the rest
            continue
        share = sum(len(m.text) for m in members[:order.index(tag.id)]) / total  # how far into the block it stands
        hit = min(found, key=lambda m: abs(m.start() / max(1, len(translation)) - share))
        a, b = hit.start(), hit.end()
        # (the frame may hold more than the OCR read of it, at one end: a word of code it could make nothing of. The
        # model read that from the picture and wrote it next to the tag's word: it is in the tag's picture, and is
        # not written out beside it a second time)
        unread = tag.box[3] - tag.box[1]
        if tag.frame[2] - tag.box[2] > unread:
            b += len(re.match(r" ?[\x21-\x7e]*", translation[b:]).group())
        if tag.box[0] - tag.frame[0] > unread:
            a -= len(re.search(r"[\x21-\x7e]* ?$", translation[:a]).group())
        a -= translation[a - 1:a] == " "
        b += translation[b:b + 1] == " "
        tags[_MARKS[len(tags)]] = tag
        translation = translation[:a] + _MARKS[len(tags) - 1] + translation[b:]
    plain.sort(key=lambda m: order.index(m.id))
    texts = {m.id for m in plain if not getattr(m, "frame", None)}
    for tag in framed:
        beside = tag.after if tag.after is not None else tag.before
        if tag.id in order or beside not in texts or len(tags) == len(_MARKS) or tag.id in memo["carried"] or tag.id in memo["drawn"]:
            continue
        if tag.after is None:
            at = 0
        elif beside == plain[-1].id:
            at = len(translation)
        else:  # in the middle of the block: after as many sentences as came before it
            before = len(_SENTENCE_END.findall(" ".join(m.text for m in plain[:[m.id for m in plain].index(beside) + 1])))
            ends = [m.end() for m in _SENTENCE_END.finditer(translation)]
            at = ends[before - 1] if 0 < before <= len(ends) else len(translation)
        tags[_MARKS[len(tags)]] = tag
        translation = translation[:at] + _MARKS[len(tags) - 1] + translation[at:]
    return plain, translation, tags


def _as_one_line(members, sizes, baselines):
    """Stretches of one row (ocr_win._stretches) that a block takes together are the one line they were: laid out as
    a single line, which may be centred and may run on into the empty space to its right."""
    if len(members) < 2:
        return members
    marks = [baselines[m.id] for m in members]
    row = sorted(members, key=lambda m: m.box[0])
    if max(marks) - min(marks) > 0.5 * statistics.median(sizes[m.id] for m in members) or any(b.box[0] < a.box[2] for a, b in zip(row, row[1:])):
        return members
    words = tuple(w for m in row for w in (getattr(m, "words", None) or ())) if all(getattr(m, "words", None) for m in row) else None
    return [types.SimpleNamespace(id=row[0].id, text=" ".join(m.text for m in row), words=words, slant=getattr(row[0], "slant", 0.0),
                                  box=(row[0].box[0], min(m.box[1] for m in row), row[-1].box[2], max(m.box[3] for m in row)))]


_BULLETS = "•·●○◦▪■□◆◇►▶➢✓✔-–—*"


def _strip_dup_bullet(source, translation):
    """The source bullet was left outside the OCR box (still visible in the image) and the translation brings its own: drop the translation's, or there would be two."""
    t = translation.lstrip()
    if t[:1] in _BULLETS and t[1:2].isspace() and source.lstrip()[:1] not in _BULLETS:
        return t[1:].lstrip()
    return translation


def _strip_dup_bullets(members, translation):
    """The same for a block: a list written line for line has a bullet to every line."""
    rows = translation.split("\n")
    if len(rows) == len(members) > 1:
        return "\n".join(_strip_dup_bullet(m.text, row) for m, row in zip(members, rows))
    return _strip_dup_bullet(" ".join(m.text for m in members), translation)


_WORD_MARKS = set(".,'’-")   # what a word of text carries besides its letters and figures
_TAILLESS = str.maketrans("pqyjg", "PQYJG")   # small letters with a tail below the line whose capital the OCR may have read so
_OF_TEXT = set("$€£¥#%&§№°")   # signs that are text's own: of money, of number, of a paragraph (and what the OCR makes of Ş)


def _of_text(token):
    """A word with one of the signs that are text's own and a letter or a figure: "$5", "#1", "5%", "§2" (and "$u", what
    the OCR makes of Şu). Text, whatever a translation writes of it. (Such a sign by itself, the "#" before a comment in
    a block of code that the OCR cut off its line, is no word of that kind)"""
    return any(c in _OF_TEXT for c in token) and any(c.isalnum() for c in token)


def _sign_band(text):
    """How far above the baseline (of the size) the ink of these characters may reach, and how far below it, read
    loosely: whatever case the OCR gave them (it reads y as Y, P as p), with figures that hang below the line (as
    Georgia's do) and letters with a mark above them. Ink of a piece that goes well beyond that is no such character."""
    both = text + text.swapcase()
    if any(c.isalnum() or c in _BRACKETS for c in both):
        top = 0.74
    elif all(c in _X_HEIGHT for c in text):
        top = 0.52 if any(c in _PLAIN_LOWER for c in text) else 0.56
    else:
        top = 0.72
    if any(c.isalpha() and not c.isascii() for c in text):
        top = 0.94
    if any(c in "$§" for c in text):
        top = max(top, 0.84)   # (signs of text that rise above the capitals)
    drop = _drop(both)
    if any(c.isdigit() for c in text):
        drop = max(drop, 0.22)
    return top, drop


def _ink_box(img, box, faint=False):
    """The box round the ink inside a box of the picture (of what stands out from the colour most of it has), or None.
    faint: with the palest edge of it too (what the smoothing of its edges left), not only its strokes."""
    x0, y0, x1, y1 = (int(v) for v in box)
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(img.width, x1), min(img.height, y1)
    if x1 - x0 < 1 or y1 - y0 < 1:
        return None
    region = img.crop((x0, y0, x1, y1))
    around = img.crop((max(0, x0 - 3), max(0, y0 - 3), min(img.width, x1 + 3), min(img.height, y1 + 3)))
    background = tuple(int(v) for v in ImageStat.Stat(around).median)
    r, g, b = ImageChops.difference(region, Image.new("RGB", region.size, background)).split()
    diff = ImageChops.lighter(ImageChops.lighter(r, g), b)
    strongest = diff.getextrema()[1]
    if strongest < 40:
        return None
    least = BG_TOLERANCE if faint else strongest * 0.35
    found = diff.point(lambda v: 255 if v > least else 0).getbbox()
    return None if found is None else (x0 + found[0], y0 + found[1], x0 + found[2], y0 + found[3])


def _all_of(img, mark, size, far=0.5):
    """The box of all of a sign whose strokes are in mark: the ink that hangs together with them, to its palest edge.
    The OCR's box of a sign may leave out a part of it (the tail of a speech bubble below the line); what is kept or
    carried along is the whole of it. Looked for no further than `far` times the size of the text round the strokes
    (where only an edge of the sign is known, as far as the sign may be wide). None for ink that runs on further."""
    reach = max(2, round(far * size))
    x0, y0 = max(0, mark[0] - reach), max(0, mark[1] - reach)
    x1, y1 = min(img.width, mark[2] + reach), min(img.height, mark[3] + reach)
    region = img.crop((x0, y0, x1, y1))
    w, h = region.size
    if w < 1 or h < 1:
        return None
    background = tuple(int(v) for v in ImageStat.Stat(region).median)
    r, g, b = ImageChops.difference(region, Image.new("RGB", region.size, background)).split()
    ink = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > BG_TOLERANCE else 0).tobytes()
    todo = [(x, y) for y in range(mark[1] - y0, mark[3] - y0) for x in range(mark[0] - x0, mark[2] - x0) if 0 <= x < w and 0 <= y < h and ink[y * w + x]]
    seen = set(todo)
    while todo:
        x, y = todo.pop()
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                q = (x + dx, y + dy)
                if 0 <= q[0] < w and 0 <= q[1] < h and q not in seen and ink[q[1] * w + q[0]]:
                    seen.add(q)
                    todo.append(q)
    if not seen:
        return None
    xs, ys = [p[0] for p in seen], [p[1] for p in seen]
    if min(xs) == 0 or min(ys) == 0 or max(xs) == w - 1 or max(ys) == h - 1:
        return None   # (it runs on: a rule, a frame, what stands round it. Not taken whole)
    return x0 + min(xs), y0 + min(ys), x0 + max(xs) + 1, y0 + max(ys) + 1


def _unread_sign(img, line, size, others=(), after=True):
    """A small sign right after a line (after) or right before it that the OCR did not read at all (a heart after a
    count, a ring before a word): (where the line's text ends, or begins, the box of the sign, the room between the
    two), or None.

    Not read, it was not known to be there. After the text, a translation longer than the line ran up to it and had
    to be made a size smaller to end before it, and with it all text of that size in the picture (see _fit_in).
    Before the text, it was taken for the end of the ground the text stands on, and the line for one set at the
    right (see _at_right_end). It is taken for a sign when it stands no further from the text than a wide space
    between words, is no bigger than a sign is (twice the size of the text high at most, 1.6 times wide, and half of
    it high at least, so not a full stop), stands about the line's middle, is no part of any line the OCR did read, and has room on its far
    side (it is not where more text begins or ends)."""
    x0, y0, x1, y1 = line.box
    reach = math.ceil(0.66 * size)
    text = _ink_box(img, line.box)
    # (only beside a line in Latin letters: where the engine for Chinese read a script it has no pack for, Korean, the
    # first letters of a word may stand outside its box, a few pixels from the rest, and they are text)
    if text is None or (x1 + 1 >= img.width if after else x0 < 2) or _script(line.text) != "latin":
        return None
    # (looked for from a little way past the text's own ink, and its palest edge: never a letter of the line itself,
    # nor one the OCR left out of its box right beside it)
    apart = max(2, math.ceil(0.12 * size))
    start, end = max(x1, text[2]) + apart, min(x0, text[0]) - apart
    look = (start, y0, min(img.width, start + reach), y1) if after else (max(0, end - reach), y0, end, y1)
    if look[2] <= look[0]:
        return None
    first = _ink_box(img, look, faint=True)
    if first is None:
        return None
    edge = first[0] if after else first[2] - 1
    seed = (edge, y0, edge + 1, y1)
    blob = _all_of(img, _ink_box(img, seed) or seed, size, far=2.2)   # (from one edge of it: a sign is twice the size wide at most)
    if blob is None or (blob[0] < start if after else blob[2] > end):
        return None
    bw, bh = blob[2] - blob[0], blob[3] - blob[1]
    middle = (blob[1] + blob[3]) / 2
    if not (0.5 * size <= bh <= 2 * size and bw <= 1.6 * size and text[1] - 0.2 * size <= middle <= text[3] + 0.2 * size):
        return None
    if any(o.id != line.id and o.box[0] < blob[2] and blob[0] < o.box[2] and o.box[1] < blob[3] and blob[1] < o.box[3] for o in others):
        return None
    far = math.ceil(0.5 * size)
    beyond = (blob[2] + 1, y0, min(img.width, blob[2] + 1 + far), y1) if after else (max(0, blob[0] - 1 - far), y0, blob[0] - 1, y1)
    if beyond[2] > beyond[0] and _ink_box(img, beyond, faint=True) is not None:
        return None
    sign = (blob[0] - 1, blob[1] - 1, blob[2] + 1, blob[3] + 1)
    return (x1, sign, blob[0] - text[2]) if after else (x0, sign, text[0] - blob[2])


def _common_word(token):
    """Is it a word of everyday English ("it", "Log", "Top")? Such a word at an end of a line is text, whatever its ink
    is like against a rest of the line that is too short to measure well ("Log out", "Get it"). The OCR spells no
    sign as one of them: what it makes of a sign is a character or two, or a run of letters that is no word."""
    try:
        from ocr_win import _ENGLISH
    except Exception:   # (no OCR on this computer: then there are no words of the OCR's to ask about either)
        return False
    word = token.lower().strip("".join(_WORD_MARKS))
    return len(word) >= 2 and word in _ENGLISH


def _below_marks(img, box, base, size):
    """The top of the ink in box (a word at an end of a line, see _end_sign) without the marks above its letters: the
    accent over É and À, the dot over Ż, which the OCR may read the letter without ("E", "Z"). A mark is a small piece
    of ink by itself (not joined to the rest), all of it above where the small letters end, not as high as a fifth of
    the size: what is left is the letter. A sign is one piece, or pieces that reach down to the letters (little bars),
    and keeps its top."""
    x0, y0, x1, y1 = box
    region = img.crop(box)
    w, h = region.size
    around = img.crop((max(0, x0 - 3), max(0, y0 - 3), min(img.width, x1 + 3), min(img.height, y1 + 3)))
    background = tuple(int(v) for v in ImageStat.Stat(around).median)
    r, g, b = ImageChops.difference(region, Image.new("RGB", region.size, background)).split()
    diff = ImageChops.lighter(ImageChops.lighter(r, g), b)
    strongest = diff.getextrema()[1]
    ink = diff.point(lambda v: 255 if v > strongest * 0.35 else 0).tobytes()
    seen, pieces = set(), []
    for start in range(w * h):
        if not ink[start] or start in seen:
            continue
        todo, piece = [start], []
        seen.add(start)
        while todo:
            at = todo.pop()
            piece.append(at)
            x, y = at % w, at // w
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and ink[ny * w + nx] and ny * w + nx not in seen:
                        seen.add(ny * w + nx)
                        todo.append(ny * w + nx)
        pieces.append((min(p // w for p in piece) + y0, max(p // w for p in piece) + y0))
    line = base - 0.55 * size   # (above the small letters: an accent, a dot)
    kept = [top for top, bottom in pieces if not (bottom < line and bottom - top < 0.2 * size)]
    return min(kept) if kept else y0


def _same_sign(token, named):
    """Is the word the OCR read the one the model names as a sign (in characters of the full width or not)?"""
    a, b = (unicodedata.normalize("NFKC", v).replace(" ", "") for v in (token, named))
    return bool(a) and a == b


def _said_in(token, said):
    """Does the translation say this piece of the source, as a piece of its own? (In letters and signs of the full
    width or not: a translation into Chinese writes "(a)" as "（a）")"""
    token = unicodedata.normalize("NFKC", token).strip()
    said = unicodedata.normalize("NFKC", said or "")
    return bool(token) and re.search(r"(?<![0-9A-Za-z.,])%s(?![0-9A-Za-z]|[.,][0-9])" % re.escape(token), said) is not None


def _end_sign(img, line, end, said=None, named=None, source=None):
    """The small sign the OCR read into a line as its first word (end 0) or its last (end -1), whatever it read it
    as; None when that word is text.

    The OCR takes a sign that stands close to text into the text's line and reads it as some character or other: a
    ring as O, 0 or Q, an eye as @, little bars as llll, a speech bubble as 卩. What it reads depends on the sign, its
    size, the gap, the scale of the screen, and no list of readings holds them all (fourteen signs drawn in a few
    sizes beside a few words were read in 108 ways). What a sign is, the picture and the translation say:
    - its ink goes well beyond where the characters the OCR claims for it have theirs (_sign_band), against the size
      and the baseline of the rest of its line: a sign is drawn to its own measure, most of all taller than the
      letters beside it, and standing about their middle;
    - or it is no word (a character in it is neither a letter nor a figure nor what a word carries, "@", "s/") and
      the translation, which the model made from the picture, leaves it out. (Only where the translation is known.)
    A word of the line's text is neither: it stands in its band, and where it is a figure or a sign of the text the
    translation says it. The words of the line are the OCR's own (OcrLine.words): a line without them (made from ink,
    or by hand) is not asked. source: what the OCR read of the whole block (the line's own text when not given).

    -> (where the rest of the line begins (end 0) or ends (end -1), the box of the sign's ink, the room between the
       two in pixels)"""
    words = getattr(line, "words", None)
    if not words or len(words) < 2:
        return None
    piece, rest = words[end], (words[1:] if end == 0 else words[:-1])
    token = piece[0]
    rtext = " ".join(t for t, _ in rest)
    # (only a line in Latin letters: the bands are theirs. A line read by the engine for Chinese has a word to every
    # character, and a character of it stands higher than any Latin letter does; such lines are asked as before)
    # (named: what the model, which sees the picture, says of the block's text is a small sign, when it says it
    # (translator.SIGN_RULE). Its word goes: a word it names is a sign whatever its ink is like, one it does not name
    # is text. Without it, the ink is all there is to go by)
    told = named is not None and any(_same_sign(token, n) for n in named)
    if named is not None and not told:
        return None
    if (not told and (len(token) > 4 or _common_word(token))) or sum(c.isalnum() for c in rtext) < 3 or _script(rtext) != "latin":
        return None
    rbox = (min(b[0] for _, b in rest), min(b[1] for _, b in rest), max(b[2] for _, b in rest), max(b[3] for _, b in rest))
    like = types.SimpleNamespace(text=rtext, box=rbox, slant=getattr(line, "slant", 0.0))
    # (the rows its ink takes. Not as _ink_rows finds them: that leaves out a row inked from end to end as a rule
    # under the text, and the foot of a short word in bold is such a row. Text that is not level: as _level finds them)
    tight = _ink_box(img, rbox)
    if tight is None:
        return None
    ink = (tight[1], tight[3]) if abs(like.slant) * (rbox[2] - rbox[0]) < 2 else _level(img, like, _ink_rows(img, rbox))
    # (the size and the baseline of the rest, read as the OCR read it, and with the letters whose capital has no tail
    # read as capitals: it reads P as p, Y as y, and a baseline set under a tail that is not there makes the last word
    # of "Part I" hang below the line)
    shapes = [rtext] + ([rtext.translate(_TAILLESS)] if rtext.translate(_TAILLESS) != rtext else [])
    measures = []
    for read in shapes:
        as_read = types.SimpleNamespace(text=read, box=rbox, slant=like.slant)
        size = _size(as_read, ink)
        if size < LEAST_SIZE:
            return None
        measures.append((size, _baseline(as_read, ink, size)))
    size = measures[0][0]
    low, high = min(piece[1][1], rbox[1]) - 2, max(piece[1][3], rbox[3]) + 2
    mark = _ink_box(img, (piece[1][0], low, piece[1][2], high))
    text = _ink_box(img, (rbox[0], low, rbox[2], high))
    # (a sign is a small thing, about as wide as it is high: no wider than 1.6 times the size of the text. A word the
    # OCR misread, "Weew" for Weekly, has letters that go where those it is read as do not, and is far wider)
    if mark is None or text is None or mark[2] - mark[0] > 1.6 * min(s for s, _ in measures):
        return None
    top, drop = _sign_band(token)
    # (a letter may have a mark below it, or stand after a sign of the text that hangs below the line, which the OCR
    # read without it: Ç, Ş, Ę as C, S, E, ¿Te as iTe; and what begins a line may be such a sign read as one of its
    # own, ¿ as "&". As far down as the tail of a letter goes is in its band)
    if any(c.isalpha() for c in token) or end == 0:
        drop = max(drop, 0.22)
    # (above its band as the rest is read; below it, however the rest is read. Read as capitals, a rest with a tail
    # under it, "Save changes", is measured as though the tail were the foot of its letters: no measure for above)
    size, base = measures[0]
    out = told or (base - _below_marks(img, mark, base, size)) / size - top > 0.08 or all((mark[3] - b) / s - drop > 0.13 for s, b in measures)
    if not out and said is not None and not _said_in(token, said):
        # (no word: a character in it is neither a letter nor a figure nor what a word carries. Not a word of figures,
        # nor one with a sign of its own that text has, "$5", "#1", "5%", which a translation may write otherwise, nor
        # one of letters: what the OCR makes of a letter with a mark, "$u" for Şu, or of a sign of text, "&" for ¿; nor
        # the letter of an item of a list)
        out = (any(not (c.isalnum() or c in _WORD_MARKS) for c in token) and not any(c.isdigit() for c in token)
               and sum(c.isalpha() for c in token) <= 1 and not any(c in _OF_TEXT for c in token)
               and not re.fullmatch(r"[(\[]\w[)\]]", token))   # (nor the letter of an item of a list, "(a)", "[b]")
    if not out:
        return None
    whole = _all_of(img, mark, size) or mark
    sign = (whole[0] - 1, whole[1] - 1, whole[2] + 1, whole[3] + 1)
    # (Between the sign and the word the OCR read next to it may stand text it did not read at all: the count after
    # an eye, "◉ 5,2 mil" read as "@" and "mil". It is the line's text, and the model, which sees the picture,
    # translates it with the line: the line begins (ends) where its ink does next to the sign. Taken to begin at the
    # word, the count was left standing beside a translation that said it again, "◉ 5,2 5,2 千". Only where the line
    # is laid out (said): its size is measured by the words the OCR read, whose letters are known. And only where the
    # translation says what the OCR did not read (_says_unread): one that leaves it out, "千", would have it covered
    # and lost)
    if said is not None and _says_unread(line.text if source is None else source, said):
        # (looked for no nearer the word than a narrow space between words: the pale edge of its first letter is no text)
        space = max(2, round(0.12 * size))
        between = _ink_box(img, (sign[2] + 1, low, text[0] - space, high) if end == 0 else (text[2] + space, low, sign[0] - 1, high))
        if between is not None and between[2] - between[0] >= max(2, 0.15 * size) and between[3] - between[1] >= 0.3 * size:
            if end == 0:
                return between[0] - (text[0] - rbox[0]), sign, between[0] - mark[2]
            return between[2] + (rbox[2] - text[2]), sign, mark[0] - between[2]
    if end == 0:
        return rbox[0], sign, text[0] - mark[2]
    return rbox[2], sign, mark[0] - text[2]


_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def _says_unread(source, translation):
    """Does the translation say a number the OCR did not read in the source? The model sees the picture: "5,2 千" for
    a block the OCR read as "@ mil" says the count it left out ("◉ 5,2 mil"); "千" does not. Only then is text
    between a sign and its line taken in with the line (see _after_mark, _end_sign): covered when the translation
    leaves it out, it was lost, "◉ 千". A number is its figures, however a language parts its thousands ("1.284",
    "1,284")."""
    figures = lambda text: [re.sub(r"[.,]", "", n) for n in _NUMBER.findall(unicodedata.normalize("NFKC", text))]
    had = figures(source)
    for n in figures(translation):
        if n not in had:
            return True
        had.remove(n)
    return False


def _after_mark(img, line, marks, size, source="", said=""):
    """A line of a block that a mark the OCR read as a stretch of its own stands before (see _what), beginning where
    its text does: when the OCR left out text between the two, at that text. The count after an eye, "◉ 5,2 mil", is
    read as "@" and "mil", and the model, which sees the picture, gives the block "5,2 千". The mark stays; begun at
    "mil", the line left the count standing beside a translation that said it again, "◉ 5,2 5,2 千" (as _end_sign
    finds it for a sign read into the line). Only where the translation (said) says what the OCR did not read in the
    block (source): one that leaves it out, "千", would have it covered and lost. The line as it is otherwise."""
    if not marks or not size or not _says_unread(source, said):
        return line
    mark = marks[-1]
    low, high = min(mark.box[1], line.box[1]) - 2, max(mark.box[3], line.box[3]) + 2
    text, ink = _ink_box(img, (line.box[0], low, line.box[2], high)), _ink_box(img, (mark.box[0], low, mark.box[2], high))
    if text is None or ink is None:
        return line
    whole = _all_of(img, ink, size) or ink
    # (no nearer the line's first word than a narrow space between words: the pale edge of its first letter is no text)
    between = _ink_box(img, (whole[2] + 2, low, text[0] - max(2, round(0.12 * size)), high))
    if between is None or between[2] - between[0] < max(2, 0.15 * size) or between[3] - between[1] < 0.3 * size:
        return line
    start = between[0] - (text[0] - line.box[0])
    return types.SimpleNamespace(**{**vars(line), "box": (start,) + tuple(line.box[1:])})


def _own_text(line, end, found):
    """A line without the sign at one end of it (see _end_sign): its rest, with the words that are left."""
    words = line.words[1:] if end == 0 else line.words[:-1]
    x0, y0, x1, y1 = line.box
    box = (found[0], y0, x1, y1) if end == 0 else (x0, y0, found[0], y1)
    return types.SimpleNamespace(id=line.id, text=" ".join(t for t, _ in words), box=box, words=words, slant=getattr(line, "slant", 0.0),
                                 frame=getattr(line, "frame", None), after=getattr(line, "after", None), before=getattr(line, "before", None))


def _text_start(img, line):
    """Where a line's own text begins, when the OCR took the list mark standing before it (a bullet, a dash, a small
    icon) for the line's first character; None when the line does not begin like that.

    The picture shows it: a small blot, a gap, then the text. The OCR takes such a mark into the line in one line of a
    list and leaves it out in the next, most of all when the picture is not shown at its natural size. So that the
    lines of one list come out alike, a line is always laid out from where its text begins, and the mark is left
    standing as the picture has it."""
    text = line.text.lstrip()
    listed = text[:1] in _BULLETS and text[1:2].isspace() and bool(text[2:].strip())
    sign = not listed and _sign_before(text) is not None
    if not (listed or sign):
        return None
    x0, y0, x1, y1 = line.box
    height = y1 - y0
    region = img.crop((x0, y0, min(x1, x0 + 4 * height), y1))
    if region.width < 3 or height < 4:
        return None
    background = tuple(int(v) for v in ImageStat.Stat(img.crop(line.box)).median)  # most of a text box is background
    r, g, b = ImageChops.difference(region, Image.new("RGB", region.size, background)).split()
    diff = ImageChops.lighter(ImageChops.lighter(r, g), b)
    strongest = diff.getextrema()[1]
    if strongest < 40:
        return None
    w = region.width
    data = diff.point(lambda v: 255 if v > strongest * 0.35 else 0).tobytes()
    inked = [any(data[x::w]) for x in range(w)]  # per column: is there ink in it
    x = 0
    while x < w and not inked[x]:
        x += 1
    mark = x
    while x < w and inked[x]:
        x += 1
    gap = x
    while x < w and not inked[x]:
        x += 1
    # the mark is small and begins the box; the gap after it is wide enough for it to stay clear of what is covered
    clear, widest = max(2, round(height * 0.15)) + 2, 0.8 * height
    if sign and x < w:
        # A sign the OCR read as a character ("O Reply") may be as wide as the line is high. The picture tells it
        # from a first word of one letter and from a count ("O Canada", "3 of 12"): a sign stands out above the
        # tallest letters of the text after it, which neither a letter nor a digit does. (Not below them: the
        # figures of some typefaces hang under the line.) Where the text after it has no tall letter to go by, only
        # a gap far wider than a space between words tells it
        rest = text.split(None, 1)[1]
        whole = img.crop(line.box)   # (the letters after it are looked at to the end of the line: the tallest may come late)
        r, g, b = ImageChops.difference(whole, Image.new("RGB", whole.size, background)).split()
        marked, across = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > strongest * 0.35 else 0).tobytes(), whole.width

        def rows(first, last):
            inked = [row for row in range(whole.height) if any(marked[row * across + first:row * across + last])]
            return (inked[0], inked[-1]) if inked else (0, whole.height - 1)

        tall = any(c in _ASCENDERS or c in _BRACKETS or c.isupper() for c in rest)
        stands_out = tall and rows(mark, gap)[0] <= rows(x, across)[0] - 2
        widest, clear = 1.3 * height, max(clear, math.ceil((0.3 if stands_out else 0.7) * height))
    if x >= w or mark > 0.5 * height or not 0 < gap - mark <= widest or x - gap < clear:
        return None
    return x0 + x - 1  # (the OCR's own boxes begin a pixel before the ink: the same here, so the lines of a list agree)


_NO_SIGN = "([{<\"'“‘（【《「" + ";,.:!?)]}”’。，；：、！？）》」』】…"   # what opens a stretch of text, and what the end of the one before it left


def _sign_before(text):
    """The first stretch of a line's text, when it may be a small sign that the OCR read as a character or two
    ("O Reply", "C) Search", "0 Like"): three characters at most, with one letter or digit among them at most, and
    text after it. Not a list mark (see _text_start), not a word of one letter ("A", "I"), not punctuation that
    opens a stretch of text or was left over from the one before it. None when the line does not begin like that.
    Whether it is a sign, the picture says."""
    parts = text.split(None, 1)
    if len(parts) < 2 or not parts[1].strip():
        return None
    token = parts[0]
    if (token[:1] in _BULLETS or len(token) > 3 or sum(c.isalnum() for c in token) > 1 or token in ("A", "I", "a")
            or all(c in _NO_SIGN for c in token)):
        return None
    return token


def _past_marks(img, members, memo, said=None, named=None):
    """The lines of a block, each beginning where its own text begins (see _end_sign, and _text_start for a line
    without its words). They are returned as they came when a mark would end up under what the block covers: a line
    that begins under the mark of the line above (a paragraph with no hanging indent), or lines indented differently.
    said: the block's translation."""
    starts, found = memo.setdefault("text starts", {}), memo.setdefault("signs before", {})
    for m in members:
        if m.id not in starts:
            if getattr(m, "words", None):
                found[m.id] = _end_sign(img, m, 0, said, named, " ".join(n.text for n in members))
                starts[m.id] = found[m.id][0] if found[m.id] else None
            else:
                starts[m.id] = _text_start(img, m)
    if not any(starts[m.id] is not None for m in members):
        return members
    left = min(m.box[0] if starts[m.id] is None else starts[m.id] for m in members)
    if any(starts[m.id] is not None and starts[m.id] - left > 2 for m in members):
        return members
    out = []
    for m in members:
        if starts[m.id] is None:
            out.append(m)
        elif found.get(m.id):
            memo.setdefault("signs", {}).setdefault(m.id, []).append(found[m.id][1])
            out.append(_own_text(m, 0, found[m.id]))
        else:
            out.append(_from_its_text(m, starts[m.id]))
    return out


def _from_its_text(line, start):
    """A line that begins with a mark or a sign (see _text_start), from where its own text begins."""
    return types.SimpleNamespace(id=line.id, text=line.text.split(None, 1)[1], box=(start,) + tuple(line.box[1:]))


_TAILS = ">\u203a\u00bb<\u2039\u00ab\u2228\u2304^\u00d7\u2192\u2197\u2193\u2191"  # what the OCR makes of a small arrow or a cross standing after a line
_LOW_TAILS = "vV"  # ... and of an arrow that points down: a letter. A sign only when the picture shows it much lower than letters are
# (what a model writes for such a sign, when it writes one: taken out of a translation whose sign still stands in the
# picture. A letter only where it stands by itself, not as the last letter of a word)
_TAIL_GONE = re.compile(r"\s*[%s\uff1e\u3009\u300b\u02c5\u02c4\u25be\u25bc\u25b8\u25b6]\s*$|(?<![A-Za-z0-9])\s*[vV]\s*$" % re.escape(_TAILS))


def _text_end(img, line):
    """Where a line's own text ends, the box of the small sign standing after it, and how much room there is between
    the two, when the OCR took the sign (the little arrow at the end of a row that opens something, a cross) for
    the line's last character: (x, box, room in pixels); None when the line does not end like that.

    As _text_start, at the other end. The picture shows it: the text, a gap, then a small blot that ends the box. The
    model, which sees the picture, leaves such a sign out of its translation, for it is no text; covered with the
    line, it was gone. The line ends where its text ends, and the sign is the picture's (see _before_sign)."""
    text = line.text.rstrip()
    if not (text[-1:] in _TAILS + _LOW_TAILS and text[-2:-1].isspace() and text[:-2].strip()):
        return None
    x0, y0, x1, y1 = line.box
    height = y1 - y0
    left = max(x0, x1 - 4 * height)
    region = img.crop((left, y0, x1, y1))
    if region.width < 3 or height < 4:
        return None
    background = tuple(int(v) for v in ImageStat.Stat(img.crop(line.box)).median)  # most of a text box is background
    r, g, b = ImageChops.difference(region, Image.new("RGB", region.size, background)).split()
    diff = ImageChops.lighter(ImageChops.lighter(r, g), b)
    strongest = diff.getextrema()[1]
    if strongest < 40:
        return None
    w = region.width
    data = diff.point(lambda v: 255 if v > strongest * 0.35 else 0).tobytes()
    inked = [any(data[x::w]) for x in range(w)]  # per column: is there ink in it
    x = w - 1
    while x >= 0 and not inked[x]:
        x -= 1
    mark = x
    while x >= 0 and inked[x]:
        x -= 1
    gap = x
    while x >= 0 and not inked[x]:
        x -= 1
    # the sign is small and ends the box; there is a gap before it, so that it stays clear of what is covered
    if x < 0 or w - 1 - mark > 0.5 * height or not 0 < mark - gap <= 0.8 * height or gap - x < max(2, round(height * 0.12)):
        return None
    if text[-1:] in _LOW_TAILS:
        # what the OCR read as a letter: a sign only when it is much lower than the letters before it (the small arrow
        # that points down after a heading, a third as tall as they are; a letter is two thirds of that at the least)
        rows = [bytes(data[row * w:(row + 1) * w]) for row in range(len(data) // w)]
        tall = sum(1 for row in rows if any(row[gap + 1:mark + 1]))
        letters = sum(1 for row in rows if any(row[:x + 1]))
        if tall > 0.45 * letters:
            return None
    # (the OCR's own boxes end a pixel after the ink: the same here. The sign: its columns, and one more on either side.
    # The room between the two: what is too pale to count as ink here, the last letters of a row that fades out, is
    # part of it)
    return left + x + 2, (left + gap, y0, min(img.width, left + mark + 2), y1), gap - x


def _before_sign(img, members, memo, said=None, others=(), named=None):
    """A block of one line, ending where its own text ends (see _end_sign, and _text_end for a line without its
    words; said: the block's translation; a sign the OCR did not read at all: _unread_sign, among the other lines
    of the picture, others): (the line, without the sign after it; the
    box of that sign, None when there is none; does the sign go with the text). Lines of a paragraph are returned
    as they came: what a paragraph covers is all of its lines, and a sign after one of them would be under it
    either way.

    A sign that stands right after the text is carried along with the line as a picture, the way a tag in a frame
    is (see _carried): it goes where the translation ends, as far after it as a word would. Left where it stood, it
    was by itself in the middle of the row after a translation shorter than the line, and a longer one had to be
    made small to end before it. A sign that stands a good way after the text is not the text's but the row's, at
    the row's far end (the text of a long row runs up to it and fades out before it): it stays where it is."""
    if len(members) != 1:
        return members, None, False
    ends, m = memo.setdefault("text ends", {}), members[0]
    words = getattr(m, "words", None)
    unread = memo.setdefault("unread ends", set())
    if m.id not in ends:
        ends[m.id] = _end_sign(img, m, -1, said, named) if words else _text_end(img, m)
        if ends[m.id] is None and words:
            ends[m.id] = _unread_sign(img, m, memo["sizes"][m.id], others)
            if ends[m.id]:
                unread.add(m.id)
    if ends[m.id] is None or ends[m.id][0] <= m.box[0] + 2:
        return members, None, False
    end, sign, room = ends[m.id]
    # (right after the text: no further from it than a wide space between words. Measured by the size of the text,
    # which is the same for every line of that kind, not by how tall this line's own letters happen to be)
    near = room <= 0.66 * memo["sizes"][m.id]
    if m.id in unread:
        return members, sign, near   # (the line ends where its text ends already)
    if words:
        return [_own_text(m, -1, ends[m.id])], sign, near
    return [types.SimpleNamespace(id=m.id, text=m.text.rstrip()[:-1].rstrip(), box=(m.box[0], m.box[1], end, m.box[3]))], sign, near


_DASHES = str.maketrans("\u2212\u2013\u2014\u2010\u2011\uff0d", "------")  # the dashes an OCR and a model write for one another
_EDGES = "\uff0c\u3002\uff1b\uff1a\u3001\uff01\uff1f,.;:!?()\uff08\uff09[]\u201c\u201d\"'"


def _weight(text):
    """About how wide a text is, in letters of average width (to tell where in a line a word of it stood)."""
    return sum(2.0 if "\u2e80" <= c <= "\ud7af" or "\uff00" <= c <= "\uffef" else 0.5 if c in "iljtfrI.,;:'!| " else 1.5 if c in "mwMW" else 1.0 for c in text)


def _ink_colour(img, box, bg):
    """The colour of the ink in a part of the picture: that of its strongest pixels (see _colors). None when there is
    next to none."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    pixels = _sample(img, (max(0, x0), max(0, y0), min(img.width, x1), min(img.height, y1)))
    far = sorted((sum((p[c] - bg[c]) ** 2 for c in range(3)), p) for p in pixels)
    if not far or far[-1][0] < 60 ** 2:
        return None
    ink = [p for d, p in far if d >= far[-1][0] * 0.5]
    return _median_color(ink[-max(1, len(ink) * 3 // 10):])


def _most_of(img, members, bg, fg):
    """The colour most of a block's text is in, when that is clearly another than fg (what _colors gave: the colour of
    the block's strongest ink); else fg itself, untouched.

    A line that is grey with one number in it in black has its strongest ink in that number, and all of it was
    written in black. Each letter is taken by its own strongest part (the pixels as strong as the strongest within
    a letter's reach of them), whatever tone the letter is in; the colour most of those have is the block's."""
    cores = []
    for m in members:
        x0, y0, x1, y1 = (int(v) for v in m.box)
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        part = img.crop((max(0, x0), max(0, y0), min(img.width, x1), min(img.height, y1))).convert("RGB")
        r, g, b = ImageChops.difference(part, Image.new("RGB", part.size, tuple(bg[:3]))).split()
        far = ImageChops.lighter(ImageChops.lighter(r, g), b)
        most = far.getextrema()[1]
        if most < 40:
            continue
        near = far.filter(ImageFilter.MaxFilter(5))
        core = ImageChops.subtract(near, far.point(lambda v: min(255, int(v * 1.25)))).point(lambda v: 255 if v == 0 else 0)
        core = ImageChops.multiply(core, far.point(lambda v: 255 if v >= 0.3 * most else 0))
        pixels = [p for p, c in zip(part.getdata(), core.getdata()) if c]
        cores += pixels[::max(1, len(pixels) // 4000)]
    if len(cores) < 20:
        return fg
    usual = _median_color(cores)
    return tuple(usual[:3]) if max(abs(usual[c] - fg[c]) for c in range(3)) > 48 else fg


def _tints(img, members, translation, bg, fg):
    """What of a block keeps a colour of its own: [(a piece of the translation, its colour)], in the order the pieces
    stand in the translation.

    A block is written in one colour, that of most of its text. A word or a number that stood in the picture in
    another colour (the count of lines added, in green, and of lines taken away, in red, after a sentence in grey)
    came out in that one colour like the rest. What the translation keeps of the source as it stands is looked up
    where it stood: by its place in the line the OCR read it in, as far along that line as its characters are. Its
    colour there, when it is clearly another than the text's, is the colour it is written in."""
    found, upto = [], {}
    for word in re.findall(r"\S+", translation):
        word = word.strip(_EDGES)
        if len(word) < 2:
            continue
        key = word.translate(_DASHES)
        for m in members:
            text = m.text.translate(_DASHES)
            at = text.find(key, upto.get(m.id, 0))
            if at < 0:
                continue
            upto[m.id] = at + len(key)
            whole, wide = _weight(text) or 1.0, m.box[2] - m.box[0]
            colour = _ink_colour(img, (m.box[0] + wide * _weight(text[:at]) / whole, m.box[1], m.box[0] + wide * _weight(text[:at + len(key)]) / whole, m.box[3]), bg)
            if colour and max(abs(colour[c] - fg[c]) for c in range(3)) > 48 and len(found) < 12:
                found.append((word, tuple(colour[:3])))
            break
    return found


def _in_pieces(text, tinted, taken):
    """A piece of a line as the pieces it is written in: [(text, its own colour or None)]. tinted: see _tints;
    taken: [how many of those have been given their place so far] (they come in the order they stand)."""
    pieces, at = [], 0
    while taken[0] < len(tinted):
        word, colour = tinted[taken[0]]
        found = text.find(word, at)
        if found < 0:
            break
        if found > at:
            pieces.append((text[at:found], None))
        pieces.append((word, colour))
        at, taken[0] = found + len(word), taken[0] + 1
    if at < len(text) or not pieces:
        pieces.append((text[at:], None))
    return pieces


def _rows_apart(block, by_id):
    """A model gives a block of code as one block, its translation line by line: the comments translated, the code
    copied as it stands. Set as one block, all of it is written anew as a paragraph is: every line from the left
    end of the block, in the typeface of running text. The code loses its indentation (in Python, its meaning), its
    typeface and the colours of its words.

    Where the translation comes line by line, in as many lines as the block has rows, and some of those lines say
    what their rows say already, each row is taken by itself. A row that says the same is left as the picture has
    it: it is in no block, so neither covered nor written. A row that is translated is a block of its own, with
    its line: written where that row stood, from where it began. Returns the blocks to set: this one, or those.

    Not so a block all of whose lines are translated (a list), one of which nothing is, and one whose lines do not
    match its rows: as before."""
    members = [by_id[i] for i in block.line_ids if i in by_id]
    said = [part for part in block.translation.splitlines() if part.strip()]
    if len(members) < 2 or len(said) < 2:
        return [block]
    rows = []  # the block's rows from the top, each with the stretches that stand on it
    for m in sorted(members, key=lambda m: (m.box[1] + m.box[3]) / 2):
        top, bottom = (min(o.box[1] for o in rows[-1]), max(o.box[3] for o in rows[-1])) if rows else (0, 0)
        if rows and min(m.box[3], bottom) - max(m.box[1], top) > 0.5 * min(m.box[3] - m.box[1], bottom - top):
            rows[-1].append(m)
        else:
            rows.append([m])
    if len(rows) != len(said):
        return [block]
    rows = [sorted(row, key=lambda m: m.box[0]) for row in rows]
    same = [_says_the_same(" ".join(m.text for m in row), line) for row, line in zip(rows, said)]
    if all(same) or not any(same):
        return [block]
    return [types.SimpleNamespace(line_ids=[m.id for m in row], translation=line.strip(), align=getattr(block, "align", None))
            for row, line, kept in zip(rows, said, same) if not kept]


def _says_the_same(source, line):
    """Does a line of a translation say what its row of the source says: code, copied as it stands? The OCR's
    reading of a row of code is seldom letter for letter what stands there (a sign misread, a space too many):
    signs and spaces are not compared (normalize), and what is left is the same line when all but a letter or two
    in thirty agree (a name in another script inside a line of code is read as anything). A line that is
    translated has less left of its row: into another script nothing; into a kindred language, "Messages et
    notifications" into English, nine letters in ten at the most."""
    a, b = normalize(source), normalize(line)
    if a == b:
        return True
    return bool(a and b) and difflib.SequenceMatcher(None, a, b).ratio() >= 0.93


def _kinds_apart(block, by_id, sizes):
    """A model sometimes gives two kinds of text as one block: a heading and the smaller, paler note under it, the
    translation in two lines. Set as one block, all of it is in one size and one colour: the note as big and as dark
    as the heading. Where the translation comes in as many lines as the block has stretches of rows of one size (or,
    in one line, in as many sentences), each stretch is a block by itself, with its line of the translation. Returns
    the blocks to set: this one, or those."""
    members = [by_id[i] for i in block.line_ids if i in by_id]
    if len(members) < 2:
        return [block]
    kinds = []  # [its size (that of the biggest in it: a list mark is smaller than its line), the lines], row after row
    for m in members:
        last = kinds[-1][1][-1] if kinds else None
        if last is not None and (min(m.box[3], last.box[3]) - max(m.box[1], last.box[1]) > 0.5 * min(m.box[3] - m.box[1], last.box[3] - last.box[1])  # (on the row of the one before it,
                                 or max(sizes[m.id], kinds[-1][0]) < 1.15 * min(sizes[m.id], kinds[-1][0])):  # or a row of the size of the rows before it)
            kinds[-1][1].append(m)
            kinds[-1][0] = max(kinds[-1][0], sizes[m.id])
        else:
            kinds.append([sizes[m.id], [m]])
    said = [part for part in block.translation.split("\n") if part.strip()]
    if len(said) == 1 and len(kinds) > 1:
        said = [part for part in re.split(r"(?<=[。！？!?])\s*|(?<=\.)\s+", said[0]) if part.strip()]
    if len(kinds) < 2 or len(kinds) != len(said):
        return [block]
    return [types.SimpleNamespace(line_ids=[m.id for m in rows], translation=text, align=getattr(block, "align", None))
            for (_, rows), text in zip(kinds, said)]


def render_translation(img, lines, blocks, memo=None, lang="zh", parts=None, onto=None, more=False):
    """Return a new image with every text block covered and replaced by its translation.

    memo: pass the same dict when rendering the same screenshot repeatedly (streaming) to reuse the analysis.
    lang: target language code (settings.lang_code); selects the font family.
    parts: a list that is filled with where each block was drawn, one entry per block in the order given:
        {"key": its line ids, "cover": the area of the original that was covered, "more": what else was covered
         with it (see _cut_shapes), "stamps": the pictures carried along in its text (see _carried), each as
         (the number of the piece in "lines" it comes after, where it is put), "bg", "fg": the two colours,
         "lines": [(x, baseline, text, font), ...] (a line that holds a picture is in pieces, and so is one with a
         word in a colour of its own), "tints": {the number of such a piece in "lines": its colour}}.
        The typing effect brings the characters out from these.
    onto: an earlier result for the same screenshot. The blocks are drawn onto a copy of it instead of onto the
        screenshot: for adding blocks as they arrive, without drawing the earlier ones again.
    more: more blocks of this screenshot are to come (a translation that is still coming in). A small label then
        waits for the lines of its row and for the labels of its group (see _labels_due): it is not drawn, and
        not in parts, until a call in which they have all come, or a call without more. That call draws it, and
        gives it in parts, though its block was given to an earlier one. Without more, everything given is drawn.
    """
    global _use_gdi
    if _use_gdi:
        try:
            return _render(img, lines, blocks, memo, lang, parts, onto, more)
        except OSError:
            log.warning("GDI text drawing failed; using PIL from now on", exc_info=True)
            _use_gdi = False
            if parts is not None:
                del parts[:]
    return _render(img, lines, blocks, memo, lang, parts, onto, more)


def _render(img, lines, blocks, memo, lang, parts=None, onto=None, coming=False):
    """One picture with its translation drawn in. For each block, six steps one after the other, each a function
    of its own:

        _what     what of the block is text to be replaced, and by what (nothing, for a block that says the same)
        _where    where that text stands and how it looks, and the room the translation may be written in
        _fit_in   how big it is written, in which lines, on which baselines
        _put      where its lines begin, and what is noted of it for the blocks after it
        _pieces   the pieces it is written in (a picture carried along, a word in a colour of its own)
        _paint    all the blocks painted: the originals covered first, then the writing

    What a step finds out and a later block needs is kept in memo (see _begin).

    Small labels (a line by itself on a small patch of colour: _small_label) go through the same steps after the
    other blocks, a group of them together: see _labels_due. coming: more blocks of this picture are to come."""
    global _current_lang
    _current_lang = lang if lang in FONT_CANDIDATES else "latin"
    img = img.convert("RGB")
    out = img.copy() if onto is None else onto.convert("RGB").copy()
    px = img.load()
    width, height = img.size
    by_id = {l.id: l for l in lines}
    memo = {} if memo is None else memo
    # (what the model says is a small sign, translator.SIGN_RULE: {line id: the signs it names in the line's block})
    named = {i: b.signs for b in blocks if getattr(b, "signs", None) for i in b.line_ids}
    _begin(img, lines, memo, afresh=onto is None, named=named)
    memo["seen"].update(i for block in blocks for i in block.line_ids)   # (the lines that have come in a block, drawn or not)
    blocks = [each for block in blocks for part in _rows_apart(block, by_id) for each in _kinds_apart(part, by_id, memo["sizes"])]
    plans = []
    framed = [l for l in lines if getattr(l, "frame", None)]

    def where_of(block, what):
        key, members, beside, _, _, _, translation, tags = what
        return _where(img, px, lines, memo, key, members, beside, tags, translation, getattr(block, "align", None))

    def planned(block, what, where=None, small=None, most=None, weight=None, dry=False):
        """-> (what is painted for one block, the size it is written at); (None, the size) when nothing is painted.
        small: (the patch, the margins) of a small label, see _label_patch; most, weight: the size and the weight
        of its group; dry: only the size is asked for, and nothing is noted for the blocks after it."""
        key, members, beside, alone, moved, source, translation, tags = what
        cover, bg, fg, bold, span, centered, more, rows, source_size, pad, area, label, left_of, before, center_x, extra, right_x = \
            where or where_of(block, what)

        # A small label on a patch of its own, with a translation too long for the patch: the patch is drawn wider,
        # into the free room after it (see _label_free).
        grown = None
        if small:
            patch, margins = small
            bold = bold if weight is None else weight
            label = True   # (it has room of its own: it is not made smaller for running text of its size, nor that for it)
            full = min(max(10, round(source_size)), most or 999)
            if math.ceil(_length(_font(full, bold), translation.strip(), extra)) + margins[0] + margins[1] > patch[2] - patch[0]:
                room = _label_free(img, px, lines, memo, key, patch, source_size)
                grown = room >= 2
        if grown:
            # The room it is written in: the patch with the free room after it, less a margin at each end. The
            # margins of the source are kept when the patch can be made as wide as that takes (see wider below).
            # When it cannot, they give: down to two fifths of a size, not to nothing (a text from one end of its
            # patch to the other). And never less room than it had in the patch as it stood: with a little free
            # room only, a label is not written smaller for being drawn wider.
            least = [min(m, round(0.4 * source_size)) for m in margins]
            stood = area[1] - area[0]
            inner = max(stood, patch[2] + room - least[1] - (patch[0] + least[0]))
            area = (patch[0] + least[0], patch[0] + least[0] + inner)
            label, centered, left_of, center_x = True, True, None, (area[0] + area[1]) / 2

        given = translation, cover, area
        translation, text_lines, size, bases, fits, cover, area, full = _fit_in(
            lines, height, memo, key, block.line_ids, source, translation, rows, cover, pad, bold, source_size, area, label,
            left_of, before, centered, span, extra, most)
        wider = 0
        if grown:
            wide = max(_length(_font(size, bold), line, extra) for line in text_lines)
            over = math.ceil(wide) - inner
            if over > 0 and inner - over >= stood:
                # A mark that may not begin a line is let stand out over the end of the room a line has (see wrap).
                # Of a label's room that is the margin: a line a size bigger for it, from one end of its patch to
                # the other. Fitted again in as much less room: with its mark the line is then no longer than the room.
                translation, text_lines, size, bases, fits, cover, area, full = _fit_in(
                    lines, height, memo, key, block.line_ids, source, given[0], rows, given[1], pad, bold, source_size,
                    (given[2][0], given[2][1] - over), label, left_of, before, centered, span, extra, most)
                wide = max(_length(_font(size, bold), line, extra) for line in text_lines)
            # (no wider than the text, as big as it is now written, needs with the margins the source had)
            wider = int(min(room, max(0, math.ceil(margins[0] + wide + margins[1]) - (patch[2] - patch[0]))))
            center_x, area = (patch[0] + patch[2] + wider) / 2, (patch[0] + 1, patch[2] + wider - 1)
        if dry:
            return None, size
        put = _put(memo, key, members, alone, moved, text_lines, rows, bases, cover, more, area, center_x, centered, size, bold,
                   extra, label, fits, full, right_x)
        if put is None:
            return None, size
        left, middle_x, cover, bases, more = put
        if wider:  # (what stands after it on its row goes by where the patch now ends, not by where its text does)
            memo["ends"][members[0].id] = memo["grown"][members[0].id] = patch[2] + wider
        drawn, stamps, pictures, tints = _pieces(img, memo, members, translation, tags, rows, bases, text_lines, left, middle_x,
                                                 size, bold, extra, bg, fg, right_x)
        if memo["follows"].get(key):
            # (a line that follows the line before it on its row to the left: the sign between them goes with it,
            # covered where it stood and put as far to the left, before all of the text. See _follows)
            by, signs = memo["follows"][key]
            more = more + signs
            pictures = [(sign, (sign[0] - by, sign[1])) for sign in signs] + pictures
            stamps = [(-1, (sign[0] - by, sign[1], sign[2] - by, sign[3])) for sign in signs] + stamps
        return (cover, bg, fg, key, more, drawn, stamps, pictures, bool(alone and moved), tints, source_size,
                (patch, wider) if wider else None), size

    waiting = memo["waiting"]
    place = {id(block): n for n, block in enumerate(blocks)}   # (parts names the blocks in the order they were given)
    for block in blocks:
        what = _what(img, block, by_id, framed, memo)
        if what is None:
            continue
        where = where_of(block, what)
        small = _small_label(img, px, memo, block, what, where)
        if small:
            # A small label is written after the other blocks, and with the labels of its group (see _labels_due)
            waiting[what[1][0].id] = (block, what, small)
            continue
        plan, _ = planned(block, what, where)
        if plan:
            plans.append((place[id(block)], plan))
    for group in _labels_due(img, px, lines, memo, coming):
        # One size for a group: the smallest any of its labels needs, each in the room it has now that the other
        # blocks of its row are written. One weight: what most of them have (the bolder, where they are half and
        # half). The weight, among labels of one make: those in dark text on a pale patch among themselves, those
        # in light text on a dark patch among themselves. The one chip of a row that is light on dark is the
        # chosen one, and bold because it is.
        weight = {}
        looks = {i: where_of(*waiting[i][:2]) for i in group}
        for light in (False, True):
            mates = [i for i in group if (_luminance(looks[i][2]) > _luminance(looks[i][1])) == light]
            heavy = [looks[i][3] for i in mates if looks[i][3]]
            weight.update({i: max(set(heavy), key=heavy.count) if 2 * len(heavy) >= len(mates) else False for i in mates})
        most = min(planned(*waiting[i][:2], small=waiting[i][2], weight=weight[i], dry=True)[1] for i in group)
        for i in group:
            block, what, small = waiting.pop(i)
            plan, _ = planned(block, what, small=small, most=most, weight=weight[i])
            if plan:   # (a label that waited since an earlier call comes after the blocks of this one)
                plans.append((place.get(id(block), len(blocks)), plan))
    # (Worked out last, but painted and named in parts where their blocks were given: what types the translation
    # in goes down the picture by that order. Sorting keeps what is of one place in the order it came.)
    plans = [plan for _, plan in sorted(plans, key=lambda each: each[0])]
    return _paint(img, out, plans, parts, memo)


LABEL_TALL = 3.0     # a small label's patch is no taller than this many times the size of its text (a tag: 1.7; a chip of a row
                     # of filters, a button: 2.2 to 2.6; what is taller is a card or a panel with a line in it) ...
LABEL_MARGIN = 1.5   # ... and has no more than this many times the size before the text or after it


def _small_label(img, px, memo, block, what, where):
    """(the patch, the margins) when a block is a small label: one line, by itself on a small patch of colour (see
    _label_patch). Else None. Not one with a sign in it or carried along, nor a framed tag: those are set as they
    are (the sign's place is reckoned from the patch as it stands)."""
    key, members, _, alone, _, _, translation, tags = what
    cover, bg, _, _, span, _, _, _, source_size, _, _, _, _, _, _, _, right_x = where
    if (len(block.line_ids) != 1 or len(members) != 1 or tags or alone or right_x is not None or "\n" in translation.strip()
            or getattr(block, "signs", None) or memo.get("signs", {}).get(members[0].id) or getattr(members[0], "frame", None)):
        return None
    return _label_patch(img, px, members[0], cover, span, bg, source_size)


def _label_patch(img, px, line, cover, span, bg, size):
    """For a single line that stands by itself on a small patch of colour (a tag in a table, a chip in a row of
    filters): (the patch, the margins the source keeps before and after its text). None for any other line.

    The patch is the picture's, and was left as wide as it was: a longer translation was made small to fit it,
    each label as small as its own patch made it, "Awaiting payment" at 10 where the source is 14. Now the patch is
    drawn wider (_paint), into the free room after it only (_label_free): nothing else in the picture is moved.
    A small patch: one colour about the text (span, the stretch of its ground along the text), ended on every side
    by another ground, the same above, below, before and after; no taller than LABEL_TALL sizes and with no more
    than LABEL_MARGIN sizes before and after the text. A button with wide margins, a band across the picture, the
    head of a table are none."""
    width, height = img.size
    x0, y0, x1, y1 = cover
    left, right = span
    tx0, tx1 = line.box[0], line.box[2]
    if tx0 <= left or tx1 >= right:
        return None
    xm = (x0 + x1) // 2
    top, bottom = y0, y1
    while top > 0 and _is_background(px[xm, top - 1], bg):
        top -= 1
    while bottom < height and _is_background(px[xm, bottom], bg):
        bottom += 1
    if top <= 2 or bottom >= height - 2 or bottom - top > LABEL_TALL * size:
        return None
    ym = (top + bottom) // 2
    # (span is the stretch that is free on every row of the text; a patch with round ends goes on a little, in its middle)
    while left > 0 and _is_background(px[left - 1, ym], bg):
        left -= 1
    while right < width and _is_background(px[right, ym], bg):
        right += 1
    if left <= 2 or right >= width - 2 or tx0 - left > LABEL_MARGIN * size or right - tx1 > LABEL_MARGIN * size:
        return None
    # (what it stands on: three pixels out on every side, past a line drawn round it, the same ground and not its own)
    about = [(left - 3, ym), (right + 2, ym), (xm, top - 3), (xm, bottom + 2)]
    if any(not (0 <= x < width and 0 <= y < height) for x, y in about):
        return None
    ground = px[about[0]]
    if _is_background(ground, bg) or any(not _is_background(px[at], ground) for at in about[1:]):
        return None
    return (left, top, right, bottom), (tx0 - left, right - tx1)


def _label_free(img, px, lines, memo, key, patch, size):
    """How much wider the patch of a small label may be drawn: the free room after it.

    Free room: after the patch, over its whole height, nothing but the ground it stands on (no ink, read by the
    OCR or not; no other patch), as far as the next thing less a space, or the edge of the picture. And no further
    than where a line after it on its row now begins, if that has been written already and begins before where it
    stood (memo["begins"]): what was written first has its place. Labels are written after the other blocks of
    their row, so that is what any text set at the right after them has taken.
    (The room between two labels is the one's that grows towards it. A label grows to the right only: the room
    after a label is its own as far as the next label. Were both to grow towards it, it would be halved between
    them by the picture, not given to the one written first.)"""
    width, height = img.size
    left, top, right, bottom = patch
    ground = px[left - 3, (top + bottom) // 2]
    rows = range(max(0, top - 1), min(height, bottom + 1))
    x = right + 2
    while x < width and all(_is_background(px[x, y], ground) for y in rows):
        x += 1
    free = x - (2 if x >= width else max(4, round(0.5 * size)))
    for other in lines:  # (a line after it on its row that now begins further left than it stood)
        if other.id not in key and other.box[0] >= right and other.box[1] < bottom and other.box[3] > top:
            free = min(free, int(memo["begins"].get(other.id, other.box[0])) - max(4, round(0.5 * size)))
    return max(0, free - right)


def _alike(a, b):
    """Whether two small labels are of one group: patches of one height, text of one size, standing in a row (their
    tops level) or in a column (their beginnings, their ends or their middles in line). By their shape only, not
    their colours: the tags of a column are often each of its own colour. a, b: (the patch, the size of its text)."""
    (l0, t0, r0, b0), s0 = a
    (l1, t1, r1, b1), s1 = b
    if abs((b0 - t0) - (b1 - t1)) > 2 or abs(s0 - s1) > 1.5:
        return False
    return abs(t0 - t1) <= 2 or abs(l0 - l1) <= 2 or abs(r0 - r1) <= 2 or abs((l0 + r0) - (l1 + r1)) <= 4


def _waited_for(img, px, lines, memo, line, patch):
    """The lines a small label waits for while more blocks of the picture are to come: those of its row (they are
    written first: see _label_free), and those that may be labels of its group (it is written at their size).
    What may be of its group is found in the picture: a line of its size, in line with it, on a patch like its own."""
    x0, y0, x1, y1 = line.box
    size = memo["sizes"].get(line.id, y1 - y0)
    found = set()
    for other in lines:
        a0, b0, a1, b1 = other.box
        if other.id == line.id:
            continue
        if min(y1, b1) - max(y0, b0) > 0.5 * min(y1 - y0, b1 - b0):
            found.add(other.id)
        elif (abs(memo["sizes"].get(other.id, b1 - b0) - size) <= 1.5
              and (abs(a0 - x0) <= 4 or abs(a1 - x1) <= 4 or abs((a0 + a1) - (x0 + x1)) <= 8)):
            if other.id not in memo["patches"]:   # (looked at by itself, as the line of a block of its own)
                if "plain strokes" not in memo:
                    _page_strokes(img, lines, memo)
                _, its_size, _, cover, bg, _, _, span, _, _, _ = _analyze(img, px, [other], memo["sizes"], memo["baselines"], [], memo["plain strokes"], [],
                                                                         memo["dark strokes"])
                its = _label_patch(img, px, other, cover, span, bg, its_size)
                memo["patches"][other.id] = (its[0], its_size) if its else None
            if memo["patches"][other.id] and _alike((patch, size), memo["patches"][other.id]):
                found.add(other.id)
    return found


def _labels_due(img, px, lines, memo, coming):
    """The small labels that are written now, group by group, each a list of line ids in the order they came.

    A small label is not written when its block comes. It waits (memo["waiting"]) until the other blocks of the
    call are written, and is written with the labels of its group (_alike, and what is alike a third is of one
    group with it): at one size and in one weight. "Low stock" at 14 beside "Awaiting arrival" at 12 was what each
    by itself came to, and a label written before the text after it on its row took the room that text runs back
    into.

    coming: more blocks of this picture are to come. What is on the screen is not written again in another size,
    so a label then waits for every line it may depend on to have come in a block (_waited_for; memo["seen"]),
    and a group is written only when every label of it can be. The picture built up as the blocks come is then
    the one a single call makes. In a call that is told of no more, every label that waits is written: a line the
    model never gives a block for is not waited for for ever."""
    waiting = memo["waiting"]
    by_id = {l.id: l for l in lines}
    groups = []
    for i in waiting:   # (groups: what is alike is of one group, and so is what is alike something of it)
        mine = (waiting[i][2][0], memo["sizes"].get(i, 0))
        joined = [g for g in groups if any(_alike(mine, (waiting[j][2][0], memo["sizes"].get(j, 0))) for j in g)]
        for g in joined[1:]:
            joined[0].extend(g)
            groups.remove(g)
        (joined[0] if joined else groups.append([]) or groups[-1]).append(i)
    if not coming:
        return groups
    due = []
    for group in groups:
        for i in group:
            if i not in memo["waits"]:
                memo["waits"][i] = _waited_for(img, px, lines, memo, by_id[i], waiting[i][2][0])
        if all(memo["waits"][i] <= memo["seen"] for i in group):
            due.append(group)
    return due


def _begin(img, lines, memo, afresh, named=None):
    """What is kept in memo, from block to block and from one drawing of a picture to the next, as it is at the start.

    Measured once for a picture: the size of the text of every line and its baseline ("sizes", "baselines"). Begun
    anew with every picture that is not drawn onto an earlier one (afresh): what was carried along or written out
    ("carried", "drawn"), how small text of each size had to be made ("caps", "capped"), where single lines now
    end and begin ("ends", "begins"). The steps add what they measure for a block under the block's line ids."""
    if "sizes" not in memo:
        memo["patches"] = {}   # (of lines looked at for a small label's group: {line id: (its patch, its size) or None})
        ink = {l.id: _level(img, l, _ink_rows(img, l.box)) for l in lines}
        feet = _feet(img, lines, ink)
        memo["sizes"] = _row_sizes(lines, ink, img, feet)
        memo["baselines"] = _row_baselines(lines, ink, memo["sizes"], img, feet)
        # A line with a sign the OCR read into it, before its text or after it ("O Reply", "4.3K Q"), is measured as
        # its own text alone: the sign may stand taller than the letters, and the text came out a size or two bigger
        # than the text beside it. (A line read with its words: whatever the OCR read the sign as, see _end_sign. One
        # without its words, made by hand: by the sign before it only, as it was found before, _text_start)
        signed = {}
        for l in lines:
            if getattr(l, "words", None):
                own = l
                for end in (0, -1):
                    # (measured without a word its ink takes for a sign, or the model names as one: taken for a sign by
                    # mistake, a word only leaves the rest of its line to be measured by)
                    found = _end_sign(img, l, end) or ((named or {}).get(l.id) and _end_sign(img, l, end, named=named[l.id]))
                    if found:
                        own = _own_text(own, end, found)
                if own is not l:
                    signed[l.id] = own
            elif _sign_before(l.text.lstrip()) is not None:
                start = _text_start(img, l)
                if start is not None:
                    signed[l.id] = _from_its_text(l, start)
        if signed:
            # (every line, not only those: measured with a sign, a line drew the size of the text about it, see
            # _row_sizes. Those without one are measured as they were: only what they are made one size with changes)
            measured = [signed.get(l.id, l) for l in lines]
            ink = {l.id: _ink_rows(img, l.box) if l.id in signed else _level(img, l, _ink_rows(img, l.box)) for l in measured}
            # (a line without a sign has the ink it had: what it stands on is what was found of it)
            feet = {l.id: _ink_foot(img, l, ink[l.id]) if l.id in signed else feet[l.id] for l in measured}
            memo["sizes"] = _row_sizes(measured, ink, img, feet)
            memo["baselines"] = _row_baselines(measured, ink, memo["sizes"], img, feet)
    elif any(l.id not in memo["sizes"] for l in lines):
        # lines that have come to the picture since it was measured (text the OCR left out: ocr_win.missed_lines):
        # they are measured among all its lines; what was measured before stays as it is
        ink = {l.id: _level(img, l, _ink_rows(img, l.box)) for l in lines}
        feet = _feet(img, lines, ink)
        sizes = _row_sizes(lines, ink, img, feet)
        baselines = _row_baselines(lines, ink, sizes, img, feet)
        for l in lines:
            if l.id not in memo["sizes"]:
                memo["sizes"][l.id], memo["baselines"][l.id] = sizes[l.id], baselines[l.id]
    if afresh or "carried" not in memo:  # a picture begun afresh: nothing has been carried or written in it yet
        memo["carried"] = {}  # framed tags carried along with a block as pictures: {line id: how far it was moved}
        memo["drawn"] = set()  # ... and those written out as text where they stand
        # Some blocks fit as they are, some have to be made smaller to fit (a translation into a language that takes
        # more room): each set by itself, one paragraph comes out smaller than the next, one item of a list smaller
        # than its neighbours. Text that was of one size in the picture keeps to one size: once a block has had to be
        # made smaller, those after it of that size are no bigger. {(size in the picture, bold): size drawn in at
        # most}. Block after block, in the order they come: so the picture built up as the answer arrives and the
        # one drawn afresh at the end are the same, and nothing on the screen is set anew. This is about running
        # text. A label (a line in the middle of a button, one of the items of a bar) has room of its own: that it
        # has to be made smaller there says nothing about other text, and it is not made smaller for other text
        memo["caps"], memo["capped"] = {}, {}  # (capped: the most each block may be, as it stood when the block first came)
        # where the text of a single line now ends, and where it now begins if that is further left than it began
        # (see _fit_in: an item of a row that takes room from the item before it). {line id: x}
        memo["ends"], memo["begins"] = {}, {}
        # the single lines set at the left, and of those after one of them on its row, how far they follow it to the
        # left with the sign between (see _follows). {line ids: (by how much, [the box of the sign])}
        memo["at left"], memo["follows"] = set(), {}
        # where the patch of a small label now ends that was drawn wider than it was (see _label_free). {line id: x}
        memo["grown"] = {}
        # The lines that have come in a block of this picture, drawn or not; the small labels that are not written
        # yet, {line id: (its block, what of it is text, its patch and margins)} in the order they came; and what
        # each of them waits for while more blocks are to come, {line id: line ids}. See _labels_due.
        memo["seen"], memo["waiting"], memo["waits"] = set(), {}, {}


def _what(img, block, by_id, framed, memo):
    """The first step for a block: what of it is text to be replaced, and by what.

    Left out of it, as the picture's own: a list mark or a small sign the OCR read as a stretch of its own; what
    stands before the text as a mark (see _past_marks); a sign after it (see _before_sign), which may be carried
    along as a picture to where the translation ends. Framed tags within the text are carried along as pictures
    (see _carried).

    -> None when nothing is to be drawn for the block: none of its lines is there, the translation says what the
       source says, or it has not a single letter in it.
       Else (the block's line ids, the lines that are its text, the boxes of what stands on the same row without
       being of the block, the framed tag the block is when it is one by itself, how far that tag has been moved
       with the text beside it, the source text, the translation as it is to be written, {a mark in the
       translation: the picture carried along there})."""
    members = [by_id[i] for i in block.line_ids if i in by_id]
    if not members:
        return None
    key = tuple(m.id for m in members)
    # (a list mark the OCR read as a stretch of its own, taken into the block with the line it stands before: it is
    # the picture's and no text. It is neither covered nor written again, and says nothing of the text's size)
    marks = [m for m in members if len(m.text.strip()) == 1 and m.text.strip() in _BULLETS and not getattr(m, "frame", None)
             and getattr(m, "after", None) is None and getattr(m, "before", None) is not None]
    # ... and so is a small sign before a line that the OCR read as a character or two ("(7)" for a clock), when the
    # model takes it into the block with the line: it stays as the picture has it
    # (not a number of the sentence, which the translation says too: see _said_again)
    # (where the model says which of the block's text is a small sign, translator.SIGN_RULE, by its word)
    named = getattr(block, "signs", None)
    if named is not None:
        marks += [m for m in members if m not in marks and not getattr(m, "frame", None) and getattr(m, "after", None) is None
                  and getattr(m, "before", None) in key and any(_same_sign(m.text, n) for n in named)]
    else:
        marks += [m for m in members if m not in marks and len(m.text.strip()) <= 3 and sum(c.isalnum() for c in m.text) <= 1
                  and not getattr(m, "frame", None) and getattr(m, "after", None) is None and getattr(m, "before", None) in key
                  and not _said_again(m, members, block.translation) and not _of_text(m.text)]   # (not "#1", "$5")
    said = block.translation
    if marks and len(marks) < len(members):
        members = [m for m in members if m not in marks]
        said = _marks_once(marks, members, said)
        # (text the OCR did not read between a mark and the line it stands before is the line's: see _after_mark)
        read = " ".join(m.text for m in marks + members)
        members = [_after_mark(img, m, [k for k in marks if getattr(k, "before", None) == m.id], memo["sizes"].get(m.id), read, said)
                   for m in members]
    # what stands on the same row as the block's text without being of the block (see _analyze)
    beside = [by_id[i].box for m in members for i in (getattr(m, "after", None), getattr(m, "before", None))
              if i is not None and i in by_id and i not in {n.id for n in members}]
    alone = members[0] if len(members) == 1 and getattr(members[0], "frame", None) else None  # a framed tag in a block of its own
    moved = memo["carried"].get(alone.id) if alone else None
    members, translation, tags = _carried(members, said, framed, memo)
    whole = _as_one_line(members, memo["sizes"], memo["baselines"])
    members = _past_marks(img, whole, memo, translation, named)
    if len(members) == 1 and members[0] is whole[0] and getattr(members[0], "words", None):
        # (a sign before the line that the OCR did not read: it stays where it is, and stands beside the text, see _unread_sign)
        before = memo.setdefault("unread starts", {})
        if members[0].id not in before:
            before[members[0].id] = _unread_sign(img, members[0], memo["sizes"][members[0].id], by_id.values(), after=False)
            if before[members[0].id]:
                memo.setdefault("signs", {}).setdefault(members[0].id, []).append(before[members[0].id][1])
    if len(members) == 1 and members[0] is not whole[0] and (getattr(whole[0], "words", None) or _sign_before(whole[0].text.lstrip()) is not None):
        # (a sign before the text stays as the picture has it: where the model put a sign of its own before the
        # translation, "♡ 回复", that is not written out as well)
        first = translation.lstrip().split(None, 1)
        if len(first) == 2 and len(first[0]) <= 2 and not any(c.isalnum() for c in first[0]):
            translation = first[1]
    members, sign, goes_along = _before_sign(img, members, memo, translation, by_id.values(), named)
    if sign and getattr(members[0], "words", None):
        memo.setdefault("signs", {}).setdefault(members[0].id, []).append(sign)   # (not covered with the text: see _analyze)
    # (a sign at an end of a line stands beside the text on its row as much as a stretch of its own does: a line that
    # runs up to it is no centred label, and is not set at the right for it, see _where)
    beside = beside + [k for m in members for k in memo.get("signs", {}).get(m.id, ()) if k not in beside]
    source = " ".join(m.text for m in members)
    translation = _strip_dup_bullets(members, translation)
    if sign and _TAIL_GONE.sub("", translation).strip():
        translation = _TAIL_GONE.sub("", translation)  # (the sign is the picture's: it is not written out as well)
    if sign and goes_along and len(tags) < len(_MARKS) and translation.strip():
        # ... it is carried along as a picture, to where the translation ends (on the line's own baseline)
        mark = _MARKS[len(tags)]
        tags[mark] = types.SimpleNamespace(id=("sign", members[0].id), frame=sign)
        memo["baselines"][("sign", members[0].id)] = memo["baselines"][members[0].id]
        translation = translation.rstrip() + mark
    if (normalize(source) == normalize(translation) or _sign_gone(source, translation) or _more_read(source, translation)
            or _read_otherwise(source, translation)):
        return None
    # A translation without a single letter in it (a number, a sign) translates nothing. Where it is not what the
    # OCR read, the model has read the picture another way: a small sign the OCR took for a "0", for which the
    # model gives the count it sees beside it. Drawn, the sign would be painted over with a number
    if not any(c.isalpha() for c in translation):
        return None
    return key, members, beside, alone, moved, source, translation, tags


def _marks_once(marks, members, translation):
    """A mark the OCR gave as a stretch of its own stays as the picture has it (see _what). A translation that begins
    with the same mark would write it a second time beside it: "# # 策略" for a comment in a block of code, whose
    sign the OCR cut off its line and the model, rightly, kept. The translation's is left out, for each mark that
    stands before the block's text, in the order they stand. Only a sign (nothing of it a letter or a digit), and
    only of a translation in one line: a block of several rows is set as it was (its list marks: _strip_dup_bullets)."""
    if len(translation.strip().splitlines()) != 1:
        return translation
    begins = min(m.box[0] for m in members)
    rest = translation.lstrip()
    for mark in sorted((m for m in marks if m.box[2] <= begins), key=lambda m: m.box[0]):
        sign = mark.text.strip()
        if not sign or any(c.isalnum() for c in sign) or not rest.startswith(sign):
            break
        rest = rest[len(sign):].lstrip()
    return rest if rest.strip() else translation


def _said_again(stretch, members, translation):
    """Is a stretch of a character or two before a line, which looks like a small sign the OCR read as a character,
    a number of the sentence after all?

    "1 hour ago": the digit 1 is narrow and stands in as much room as any digit, so the gap after it is wide, and
    the OCR's line is cut in two there, "1" and "hour ago" (ocr_win._stretches). Left as a sign, the 1 stayed in the
    picture and the translation of the whole, "1 小时前", was written after it: "1 1 小时前".

    A sign is not said by the translation; a number of the sentence is. The stretch is text when it is a number and
    the translation says that number more often than the rest of the block's own text does: "1" before "hour ago"
    with "1 小时前" or "还剩 1 天". Not "1" before "1 reply" with "1 条回复": that 1 is the line's own, and the
    stretch a sign read as 1. A letter is left as it was: a ring before a word is read as O."""
    number = "".join(c for c in stretch.text if c.isalnum())
    if not number or not number.isascii() or not number.isdigit():
        return False
    alone = re.compile(r"(?<![0-9A-Za-z.,])%s(?![0-9A-Za-z]|[.,][0-9])" % re.escape(number))
    rest = " ".join(m.text for m in members if m is not stretch)
    return len(alone.findall(translation)) > len(alone.findall(rest))


def _where(img, px, lines, memo, key, members, beside, tags, text=None, said=None):
    """The second step for a block: where its text stands in the picture and how it looks there (see _analyze; kept
    in memo, so that a picture drawn again is not measured again), and the room its translation may be written in.

    -> (the area that is covered, background, the colour of most of its text, whether it is bold,
        the empty stretch of its row (for a single line), whether it stands in the middle of that,
        what else is covered with it (see _cut_shapes; with the places of the pictures carried along),
        the baselines of its rows, the size of its text, the padding of the cover,
        from where to where across a line of the translation may run,
        whether it is a label (a line with room of its own: in the middle of a button, an item of a bar),
        the stretch of text just before it on its row if there is one, the space kept to that,
        the x it is centred about, {a mark in the translation: the room its picture takes in the line} or None,
        the x its lines end at when it is set at the right, else None).

    text: the translation that is to be written (for the one case where the room depends on how long it is: a line
    centred with one other line only, see _middle_of_two).
    said: how the model says the block is set, "left", "center" or "right" (translator.ALIGN_RULE); None when it
    does not say. It sees the picture, and where there is nothing to measure it is right where the program took the
    block for set at the left (107 lines of 107 on five pages made for it, the program 91 of 98). So "center" and
    "right" are taken: for a block the program found nothing for, and where the program says the one and the model
    the other. Where the place is, is still measured here: the middle of the block's own text, the end of it.
    "left" changes nothing: what was found by measuring stays."""
    if key not in memo:
        if "plain strokes" not in memo:  # (once for a picture: what its regular text is like)
            _page_strokes(img, lines, memo)
        keep = [k for m in members for k in memo.get("signs", {}).get(m.id, ())]
        memo[key] = _analyze(img, px, members, memo["sizes"], memo["baselines"], beside + keep, memo["plain strokes"], keep, memo["dark strokes"])
    (x0, y0, x1, y1), source_size, pad, cover, bg, fg, bold, span, centered, more, rows = memo[key]
    if ("most", key) not in memo:
        memo["most", key] = _most_of(img, members, bg, fg)
    fg = memo["most", key]  # (the colour of most of the block's text: see _most_of)
    margin = max(2, pad)
    if len(members) == 1:
        # single line: may use the same-coloured empty space to the right (both sides when centred). Where that
        # space ends at other text on its row (the next item of a bar), a space is kept to it: run right up to
        # it, the two would read as one word
        apart = max(margin, round(0.45 * source_size))
        near = [l for l in lines if l.id not in key and min(y1, l.box[3]) - max(y0, l.box[1]) > 0.5 * min(y1 - y0, l.box[3] - l.box[1])]
        left_of, right_of = (next((l for l in near if abs(l.box[side] - end) <= 4), None) for side, end in ((2, span[0]), (0, span[1])))
        before, after = apart if left_of else margin, apart if right_of else margin
        # (the item after it may begin further left by now than it did, to have room: see _render)
        upto = min(span[1], memo["begins"].get(right_of.id, span[1])) if right_of else span[1]
        area = (span[0] + before if centered else cover[0] + 1, max(cover[2] - 1, upto - after))
        label = centered or right_of is not None
        middle = None
        # (as much room before it as after it, but room that runs to an edge of the picture: the middle of that room
        # is where the selection happened to be drawn, off the line's own middle by up to some pixels)
        loose = centered and (span[0] <= 0 or span[1] >= img.width)
        if (not centered or loose) and left_of is None and right_of is None and not beside:
            # A line that is centred with other lines of the picture (see _shared_middle) is set about the middle
            # it shares with them, in the room there is on both sides of that middle alike. (The picture alone says
            # "centred" only of a line with as much empty room before it as after it: a line in the middle of a
            # selection that has the text in its own middle, which a box drawn by hand seldom has.)
            middle = _shared_middle(lines, key, (x0, y0, x1, y1), source_size)
            if middle is None and text and not tags:
                # Two lines only that share a middle (see _middle_of_two): about that middle when the translation
                # has room there in one line, as big as the source. When it has not, as before: set about a middle
                # the two may share by chance, a long translation would be squeezed into the room before the line
                both = _middle_of_two(lines, key, (x0, y0, x1, y1), source_size)
                if both is not None and len(text.split()) and len(text.strip().splitlines()) == 1:
                    need = math.ceil(_length(_font(max(10, round(source_size)), bold), text.strip())) / 2 + 1
                    if need <= max((x1 - x0) / 2, min(both - span[0] - before, upto - after - both)):
                        middle = both
            if middle is not None:
                half = max((x1 - x0) / 2, min(middle - span[0] - before, upto - after - middle))
                area, centered, label = (round(middle - half), round(middle + half)), True, True
        end = None
        if not centered and left_of is None and right_of is None and not beside and not getattr(members[0], "frame", None):
            # A line that is set at the right with other lines of the picture (see _shared_end): its translation
            # ends where it ended, and may run back to the left for as far as its row is free
            end = _shared_end(lines, key, (x0, y0, x1, y1), source_size, img.width)
            if end is None:
                # ... or by itself at the right end of the ground it stands on, a card, a cell (see _at_right_end)
                end = _at_right_end(px, img.size, [(x0, y0, x1, y1)], source_size, bold, members[0].text, bg)
            if end is not None:
                area = (min(cover[0] + 1, span[0] + before), cover[2] - 1)
        elif not centered and not getattr(members[0], "frame", None):
            # An item of a row that is set at the right with the items over and under it: the heading of a column
            # of numbers, a number in it (see _column_end). It ends where it ended, and may run back to the left as
            # far as the item before it leaves room: to where that now ends, if it has been written already
            end = _column_end(lines, key, (x0, y0, x1, y1), source_size)
            if end is not None:
                room = (memo["ends"].get(left_of.id, span[0]) if left_of else span[0]) + before
                area = (min(cover[0] + 1, math.ceil(room)), cover[2] - 1)
        if said in ("center", "right") and left_of is None and right_of is None and not beside and not getattr(members[0], "frame", None):
            if said == "center" and middle is None and (not centered or loose):
                # about the middle of its own text, in the room there is on both sides of that alike
                middle = (x0 + x1) / 2
                half = max((x1 - x0) / 2, min(middle - span[0] - before, upto - after - middle))
                area, centered, label, end = (round(middle - half), round(middle + half)), True, True, None
            elif said == "right" and end is None:
                centered, label, middle, end = False, False, None, x1
                area = (min(cover[0] + 1, span[0] + before), cover[2] - 1)
        # A small label before it on its row may have been drawn wider than it was, into the room before this line
        # (see _label_free). The room here was measured in the picture, where the patch still ends where it did:
        # a line that runs back to the left (set at the right, or about a middle) was written onto the part the
        # patch had been made wider by. What was written first has its place: this line goes back no further than
        # a space after where that patch now ends, and never begins after where its own text began.
        patches = [memo["grown"][l.id] for l in near if l.id in memo.get("grown", ()) and l.box[2] <= x0]
        if patches:
            least = min(cover[0] + 1, math.ceil(max(patches)) + max(before, 4, round(0.5 * source_size)))
            if least > area[0] and centered:
                about = middle if middle is not None else (span[0] + span[1]) / 2
                half = max((x1 - x0) / 2, min(about - least, area[1] - about))
                area = (round(about - half), round(about + half))
            elif least > area[0]:
                area = (least, area[1])
        # What stands right after a line written before it on its row (a heading, and what is said of it: "Opinión
        # destacada · hace 3 días"), where that came out shorter, follows it to the left (see _follows)
        follow = None if centered or end is not None or patches else _follows(img, px, lines, memo, key, (x0, y0, x1, y1), cover, bg, source_size)
        memo["follows"][key] = follow
        if follow:
            area = (area[0] - follow[0], area[1])
    else:
        area, label, left_of, before, middle = (cover[0] + 1, cover[2] - 1), False, None, None, None
        # (a paragraph set at the right: its lines end at one place and begin at several, see _at_right_end)
        boxes = _ink_begins(px, img.size, _row_boxes(members), bg, source_size)
        end = None if centered or beside else _at_right_end(px, img.size, boxes, source_size, bold, None, bg)
        # A paragraph whose rows all begin at one place is set at the left (or flush on both sides, its rows full):
        # "center" or "right" is not taken for it. (The model said "right" of a paragraph of three full rows set at
        # the left, and its translation's last row was set at the right: the review of 2026-12-07.) At one place:
        # within that little, and within 2 pixels of each other or no further apart than the middles of the rows
        # stand (for "center"), than they end (for "right"). The rows of a centred heading broken into two even rows
        # begin a few pixels apart and stand about one middle; taken for rows that begin at one place, its
        # translation began at the left (the same review). Rows full from side to side begin within a pixel.
        spread = lambda xs: max(xs) - min(xs)
        lefts = [b[0] for b in boxes]
        flush = len(boxes) >= 2 and spread(lefts) <= 2 * max(3, 0.15 * source_size)
        if said == "center" and not centered and not beside and not (flush and (spread(lefts) <= 2 or spread(lefts) <= spread([(b[0] + b[2]) / 2 for b in boxes]))):
            centered, end = True, None
        elif said == "right" and end is None and not beside and not (flush and (spread(lefts) <= 2 or spread(lefts) <= spread([b[2] for b in boxes]))):
            centered, end = False, x1
    center_x = middle if middle is not None else (span[0] + span[1]) / 2 if len(members) == 1 else (x0 + x1) / 2
    extra = None
    if tags:  # what is carried along takes room in the line, and the room it stood in is free
        gap = max(2, round(source_size * 0.25))
        extra = {mark: tag.frame[2] - tag.frame[0] + 2 * gap for mark, tag in tags.items()}
        more = more + [tuple(tag.frame) for tag in tags.values()]
        reach = max(tag.frame[2] for tag in tags.values())
        if len(members) == 1:  # (a single line: the empty space beyond where the tag stood is its to use as well)
            reach = max(reach, _free_span(px, img.size, (cover[0], cover[1], max(cover[2], reach), cover[3]), bg)[1] - margin)
        area = (area[0], max(area[1], reach))
    return cover, bg, fg, bold, span, centered, more, rows, source_size, pad, area, label, left_of, before, center_x, extra, end


def _fit_in(lines, height, memo, key, line_ids, source, translation, rows, cover, pad, bold, source_size, area, label, left_of, before,
            centered, span, extra, most=None):
    """The third step for a block: how big its translation is written, in which lines, and on which baselines.

    As big as the source and one line on each of the source's rows, when that fits (fewer lines than rows stand a
    little further apart: see _lines_on). Running text is no bigger than
    text of its size before it had to be made (memo["caps"], memo["capped"]); a label has room of its own. What
    needs more lines than the source has is made smaller until it fits the height that is there. What does not fit
    however small: one of the items of a row begins further left, in the empty room after the item before it; a
    translation that ends with its own source in brackets goes without the brackets; and last, it is written at
    its smallest and the cover is let down below it, never over other text.

    -> (the translation as it is written, its lines, the size, a baseline for each line, whether it fitted its
        place, the area that is covered, from where to where across a line runs, the size of the source rounded)."""
    full = max_size = max(10, round(source_size))
    if most:  # (a small label is written no bigger than the labels of its group: see _labels_due)
        max_size = min(max_size, most)
    if not label:
        if key not in memo["capped"]:
            memo["capped"][key] = memo["caps"].get((full, bold), full)  # (no bigger than the text of its size before it)
        max_size = min(max_size, memo["capped"][key])
    min_size = min(max_size, max(10, round(source_size * 0.5)))
    inner_w = max(8, area[1] - area[0])
    font = _font(max_size, bold)
    # (the font the source's rows are those of: a small label written no bigger than its group stands with its
    # middle where the source's was, like one made smaller by itself. On the source's baseline it stood too low.)
    source_font = _font(full, bold) if most else font
    text_lines = wrap(translation, font, inner_w, extra)
    fits = True
    if len(text_lines) <= len(rows):
        # the usual case: same size as the source, one translated line on each source baseline (fewer lines than
        # the source had stand a little further apart: see _lines_on)
        size, bases = max_size, [r - (_mid(source_font) - _mid(font)) for r in _lines_on(rows, len(text_lines))]
    else:
        # needs more lines than the source has: shrink until it fits the height the source occupies.
        # The OCR box hugs the glyphs and can be shorter than a real line: reserve at least the height the original size needs
        # (of a small label written no bigger than its group, the height its source's size needs: so that it is set
        # as when its own fit came to that size)
        inner_h = max(8, cover[3] - cover[1], len(rows) * _line_height(full if most else max_size))
        fitted = _fit(translation, inner_w, inner_h, max_size, min_size, bold, extra)
        if fitted is None and left_of is not None and not centered:
            # One of the items of a row (of a navigation bar), and its translation does not fit between where it
            # begins and the next item, however small: it begins further left, as far as it has to, in the empty
            # room after the item before it. A space is kept to that item: to where its text now ends if it has
            # been written already (a translation shorter than its word leaves more room), else to where it
            # ended in the picture. Else it would be broken into two tiny lines, one under the other
            room, whole = memo["ends"].get(left_of.id, span[0]) + before, translation.strip()
            for trial in range(max_size, min_size - 1, -1) if room < area[0] and "\n" not in whole else ():
                need = math.ceil(_length(_font(trial, bold), whole, extra)) + 1
                if need <= area[1] - room:  # (one line, all of it: nothing hangs over into the space before the next item)
                    area, fitted, inner_w = (area[1] - need, area[1]), (trial, [whole]), need
                    break
        if fitted is None and _without_gloss(source, translation):
            # What does not fit its place at all, and ends with its own source in brackets (a term, and how the
            # page calls it: "动态工作流（Dynamic workflow）"): without the brackets, then. They only say what
            # stood there before; in two tiny lines, one under the other, nobody reads them
            translation = _without_gloss(source, translation)
            text_lines = wrap(translation, font, inner_w, extra)
            fitted = (max_size, text_lines) if len(text_lines) <= len(rows) else _fit(translation, inner_w, inner_h, max_size, min_size, bold, extra)
        if fitted is None:
            # doesn't fit at all: minimum size, extend the background downwards, but never over another text block below
            fits = False
            limit = height
            for l in lines:
                if l.id not in line_ids and l.box[1] >= cover[3] - 1 and l.box[2] > cover[0] and l.box[0] < cover[2]:
                    limit = min(limit, max(cover[3], l.box[1] - pad))
            size = min_size
            text_lines = wrap(translation, _font(size, bold), inner_w, extra)
            need = len(text_lines) * _line_height(size)
            if cover[1] + need + 2 > limit:  # would touch the block below: shrink further, down to 8 px
                smaller = _fit(translation, inner_w, limit - cover[1] - 2, min_size, 8, bold, extra)
                if smaller is not None:
                    size, text_lines = smaller
                    need = len(text_lines) * _line_height(size)
            cover = (cover[0], cover[1], cover[2], min(height, cover[1] + need + 2))
            pitch = _line_height(size)
            middle = cover[1] + 1 + need / 2
        else:
            size, text_lines = fitted
            # spread the lines over the height that is there, no wider than the source's own spacing
            source_pitch = (rows[-1] - rows[0]) / (len(rows) - 1) if len(rows) > 1 else 0
            pitch = max(_line_height(size), min(source_pitch, inner_h / len(text_lines)))
            middle = (rows[0] + rows[-1]) / 2 - _mid(source_font)  # where the middle of the source text is
        if len(text_lines) <= len(rows):  # fits the source's rows after shrinking: keep each line's middle where it was
            shift = _mid(source_font) - _mid(_font(size, bold))
            bases = [r - shift for r in _lines_on(rows, len(text_lines))]
        else:
            first = middle - pitch * (len(text_lines) - 1) / 2 + _mid(_font(size, bold))
            bases = [first + pitch * i for i in range(len(text_lines))]
    return translation, text_lines, size, bases, fits, cover, area, full


def _lines_on(rows, count):
    """The baselines for a translation of `count` lines, written where the source had these rows.

    One line on each row, from the first, when there are as many lines as rows, or one line only. Fewer lines than
    rows (Chinese for English, nearly always: five lines become four, eight become six) stand a little further
    apart than the source's did: by a quarter at most, and by no more than it takes for the last line to stand on
    the source's last row. Written line on row, they left a row or two empty under every paragraph, on top of the
    space between paragraphs; and what is below a paragraph cannot be moved up. A quarter at most, so that one
    paragraph does not look much looser than the next. Rows that are not evenly apart are taken as they are."""
    if not 2 <= count < len(rows):
        return rows[:count]
    pitch = (rows[-1] - rows[0]) / (len(rows) - 1)
    if max(abs(row - (rows[0] + i * pitch)) for i, row in enumerate(rows)) > 1.5:
        return rows[:count]
    step = min((rows[-1] - rows[0]) / (count - 1), 1.25 * pitch)
    return [rows[0] + i * step for i in range(count)]


def _put(memo, key, members, alone, moved, text_lines, rows, bases, cover, more, area, center_x, centered, size, bold, extra,
         label, fits, full, right_x=None):
    """The fourth step for a block: where its lines begin, and what is noted of it for the blocks after it.

    A line begins at the left end of its room, or is set about the middle, or ends at right_x when that is given
    (a line set at the right: see _shared_end). A framed tag that was carried along with
    the text beside it (see _carried) is written into its frame where that now stands, if it fits there. Noted for
    what comes after: where the text of a single line now ends and begins (memo["ends"], memo["begins"]: the item
    after it on its row goes by that), and the size running text of this size had to be made (memo["caps"]).

    -> None when nothing is drawn after all (the tag that was carried along does not fit its frame).
       Else (where a line begins, the x it is set about or None, the area that is covered, the baselines, what else
       is covered)."""
    left, middle_x = area[0], center_x if centered else None
    if alone and moved:
        # its picture was carried along with the text beside it (see _carried): its translation goes into the
        # frame where that now is, if it fits there; if not, the picture stays as it is
        if len(text_lines) > len(rows):
            return None
        dx, dy = moved
        cover = (cover[0] + dx, cover[1] + dy, cover[2] + dx, cover[3] + dy)
        bases, left, middle_x, more = [b + dy for b in bases], left + dx, None if middle_x is None else middle_x + dx, []
    elif alone:
        memo["drawn"].add(alone.id)
    if len(members) == 1 and text_lines:
        widest = max(_length(_font(size, bold), text, extra) for text in text_lines)
        before, after = _ends_blank(_font(size, bold), max(text_lines, key=lambda text: _length(_font(size, bold), text, extra)))
        # (its ink ends at right_x, or stands about middle_x: see _ends_blank)
        begins = right_x - widest + after if right_x is not None else left if middle_x is None else middle_x - widest / 2 + (after - before) / 2
        for i in key:
            memo["ends"][i] = begins + widest
            if begins < cover[0]:
                memo["begins"][i] = begins
            if right_x is None and middle_x is None:   # (set at the left: what stands after it may follow it, see _follows)
                memo["at left"].add(i)
    # (A translation into French or German is easily half as long again: three lines where there were two, 12 for
    # 17. That is the size of the text after it, then. Only one that cannot be made to fit its place at all, or
    # comes out under two thirds, is smaller by itself: the others are not made tiny for its sake)
    if not label and fits and 2 * full <= 3 * size and size < memo["caps"].get((full, bold), full):
        memo["caps"][full, bold] = size
    return left, middle_x, cover, bases, more


FOLLOW_GAP = 1.0   # what stands after a line on its row no further off than this many times its size follows it (see _follows)


def _follows(img, px, lines, memo, key, box, cover, bg, size):
    """A single line set at the left, right after a line before it on its row, the two on one ground: a heading and
    what is said of it, "Opinión destacada · hace 3 días · Compra verificada". The OCR reads it as two lines (another
    weight, another colour) and the model gives two blocks. Where the heading came out shorter ("精选评价"), what
    follows it stood far off after it, on its own. It follows: it begins as far after where the line before it now
    ends as it began after where that ended in the picture, and a small sign between the two, which the picture keeps
    (the dot), goes with it.

    Only to the left: a line before it that came out longer was made smaller to fit as it stood (its room ends at
    the line after it, see _where), and pushes nothing. Only what stood no further off than its size (a space, the
    room about a dot; not the items of a bar of links, which stand further apart), with nothing between but the
    ground of its row and that sign (not a chip on a patch of its own, nor what stands after a button), after a line
    that is written already, as one line set at the left. What comes after it may follow it in turn.

    Not a cell of a column: where lines above or below it, a few rows off, begin where it begins, it is one of them,
    as the values of a form after labels of different lengths (a file's properties), and stays with them. (The value
    after the longest label went along with its label at first, and the column was broken: test_heading_row_follows 5)

    -> (by how much it goes to the left, [the box of the sign between, which goes with it]) or None."""
    x0, y0, x1, y1 = box
    middle = (y0 + y1) / 2
    if any(l.id not in key and abs(l.box[0] - x0) <= max(2, 0.15 * size) and (l.box[3] <= y0 or l.box[1] >= y1)
           and abs((l.box[1] + l.box[3]) / 2 - middle) <= 6 * size for l in lines):
        return None
    near = [l for l in lines if l.id not in key and l.box[2] <= x0
            and min(y1, l.box[3]) - max(y0, l.box[1]) > 0.5 * min(y1 - y0, l.box[3] - l.box[1])]
    if not near:
        return None
    first = max(near, key=lambda l: l.box[2])   # (the line just before it)
    if first.id not in memo["ends"] or first.id not in memo["at left"]:
        return None
    by = first.box[2] - memo["ends"][first.id]
    if by < max(2, 0.5 * size):
        return None
    left, right = first.box[2] + 2, cover[0]   # (the faint edge of the one, the cover of the other left out)
    sign = _ink_box(img, (left, cover[1], right, cover[3]), faint=True) if right > left else None
    start = sign[0] if sign else x0
    if not 3 <= start - first.box[2] <= FOLLOW_GAP * size:
        return None
    if sign and (sign[2] - sign[0] > size or sign[3] - sign[1] > 1.2 * size):
        return None
    for y in range(max(0, cover[1]), min(img.height, cover[3])):
        for x in range(left, right):
            if not (sign and sign[0] <= x < sign[2] and sign[1] <= y < sign[3]) and not _is_background(px[x, y], bg):
                return None
    return by, [sign] if sign else []


def _shared_middle(lines, key, box, size):
    """The x about which a single line is centred together with other lines of the picture; None when it is not.

    Another line counts when its middle is this line's middle, within a little, and it begins elsewhere than this
    line does (two lines that begin at one place and are of one length are text at the left). Stretches of one row
    (ocr_win._stretches) are the one line they were. Two such lines are asked for: one line with the same middle
    is often chance, most of all a short one just above or below (a heading over a small button: set about a
    middle they do not share, a long translation is squeezed into the little room there is on both sides of it).
    And a line that begins where another line begins is text at the left, whatever its middle.

    key: the line ids of the block the line is; box: where it stands; size: of its text."""
    x0, y0, x1, y1 = box
    middle, little = (x0 + x1) / 2, max(3, 0.15 * size)
    others = _other_lines(lines, key, box)
    if any(abs(a - x0) <= little for a, _, _, _ in others):
        return None
    same = [o for o in others if abs((o[0] + o[2]) / 2 - middle) <= little and abs(o[0] - x0) > 2 * little]
    return middle if len(same) >= 2 else None


def _middle_of_two(lines, key, box, size):
    """The x about which a single line is centred together with one other line, when there are only the two to go by;
    None when it is not.

    A heading and the button under it, a sentence and the link under it: a selection drawn round the two has no
    third line (_shared_middle asks for two others, because one line with the same middle may be chance). The one
    line counts when all of this holds:
    - its middle is this line's middle, within a little, and the two are clearly not of one length: the shorter is
      four fifths of the longer at most (two lines of nearly one length, begun a few pixels apart, are text at the
      left with a ragged beginning);
    - it is the line next above or below (no line stands between the two) and near: no further away than three
      times the height of the taller of the two;
    - it stands alone on its row (one item of a row of labels is not a centred line, wherever its middle is);
    - no line of the picture begins where this line begins (that is text at the left, whatever stands under it).
    The caller sets the translation about this middle only if it has room there.

    key: the line ids of the block the line is; box: where it stands; size: of its text."""
    x0, y0, x1, y1 = box
    middle, little = (x0 + x1) / 2, max(3, 0.15 * size)
    others = _other_lines(lines, key, box)
    if any(abs(a - x0) <= little for a, _, _, _ in others):
        return None
    for a, b, c, d in others:
        if abs((a + c) / 2 - middle) > little or min(c - a, x1 - x0) > 0.8 * max(c - a, x1 - x0):
            continue
        rest = [o for o in others if o != (a, b, c, d)]
        top, bottom = (y1, b) if b >= y1 else (d, y0)        # (the empty stretch between the two)
        if bottom - top > 3 * max(y1 - y0, d - b) or any(o[1] < bottom and o[3] > top for o in rest):
            continue
        if any(min(o[3], d) - max(o[1], b) > 0.5 * min(o[3] - o[1], d - b) for o in rest):
            continue
        return middle
    return None


def _ground_ends(px, size, box, bg):
    """How far the ground a line stands on runs to each side of it, on the line's own rows:
    (where it ends at the left, where at the right, how at the left, how at the right, where the line's own ink
    begins, where it ends). How: "edge" when the ground
    itself ends there, at something that is as tall as the line and goes on above or below it (the rim of a card,
    another colour); "open" when the picture ends first; "row" when something else stands on the row on the way (a
    sign, another word, a time): the line is then one of several things in a row, and where its ground ends says
    nothing about how it is set.

    The ground is followed from pixel to pixel, begun with the colour of the line's ground (bg), each pixel compared
    with the one before it: a ground that shades off is one ground. (The thought is the user's, of 2026-12-03: find the block a text stands on first, then judge.)

    The box is what the OCR read, and that is not always the whole line: of a line in a language it has no pack
    for it reads a piece, and a mark at the end is often left out. Ink that stands no further from the box than
    words of one line stand apart is the line's own, and the line begins and ends with it."""
    width, height = size
    x0, y0, x1, y1 = (int(v) for v in box)
    tall = max(1, y1 - y0)
    rows = sorted({max(0, min(height - 1, y)) for y in (y0, y0 + tall // 3, y0 + 2 * tall // 3, y1 - 1)})
    # (just clear of the line's own rows: a letter does not reach there, the rim of a card does. Further off, in a
    # button no higher than its text and a little, the rows looked at lie outside the button, and every close-set
    # letter of the line was taken for the button's end)
    clear = max(2, tall // 4)
    above, below = max(0, y0 - clear), min(height - 1, y1 - 1 + clear)
    far, word = max(12, 3 * tall), max(3, round(0.6 * tall))

    def alike(p, q):
        return max(abs(p[0] - q[0]), abs(p[1] - q[1]), abs(p[2] - q[2])) <= BG_TOLERANCE

    def walk(x, step):
        # (begun at the last pixel of the box, with the ground's colour: the pixels next to it may be the soft edge of
        # a letter, or more of the line, and where two of them are alike it may be along a stroke)
        ground, beside, own = [tuple(bg[:3])] * len(rows), False, x
        while True:
            nx = x + step
            if not 0 <= nx < width:
                return x, "row" if beside else "open", own
            here = [px[nx, y] for y in rows]
            if all(alike(p, q) for p, q in zip(here, ground)):
                ground, x = here, nx
                continue
            runs_on = not any(alike(p, q) for p, q in zip(here, ground)) and not (alike(px[nx, above], ground[0]) and alike(px[nx, below], ground[-1]))
            ahead = None if runs_on else next((k for k in range(2, far) if 0 <= nx + k * step < width
                                               and all(alike(px[nx + k * step, y], q) for y, q in zip(rows, ground))), None)
            if ahead is None:
                return x, "row" if beside else "edge", own
            x = nx + ahead * step
            if not beside and abs(nx - own) <= word:
                own = x - step       # (more of the line itself: the OCR's box fell short of it)
            else:
                beside = True

    left, how_left, begins = walk(x0, -1)
    right, how_right, ends = walk(x1 - 1, 1)
    return left, right + 1, how_left, how_right, begins, ends + 1


def _row_boxes(members):
    """The rows of a block as boxes (left, top, right, bottom), top to bottom: the stretches of one row are one box."""
    rows = []
    for m in sorted(members, key=lambda m: (m.box[1] + m.box[3]) / 2):
        a, b, c, d = m.box
        if rows and (b + d) / 2 < rows[-1][3] and (rows[-1][1] + rows[-1][3]) / 2 < d:
            rows[-1] = (min(rows[-1][0], a), min(rows[-1][1], b), max(rows[-1][2], c), max(rows[-1][3], d))
        else:
            rows.append((a, b, c, d))
    return rows


def _ink_begins(px, size, rows, bg, text_size):
    """The rows of a paragraph (see _row_boxes), each from where its ink begins. A row read as beginning to the right
    of where the paragraph begins, with ink on its row before that, begins at that ink: words in another script at
    the head of a row that the OCR left out ("“不再提醒” and ...", read as "and ..."). Looked for over the row's
    height but a tenth of it at the top and at the bottom (in the middle half only, the quote mark that opens such
    a head was missed, and the row began at the first character after it: the review of 2026-12-07), from where the
    paragraph begins to the row; ink is a few columns that run up to about a space before the row (a speck far off
    is not)."""
    little = max(3, 0.15 * text_size)
    first = min(r[0] for r in rows)
    out = []
    for a, b, c, d in rows:
        if a - first > 2 * little:
            rim = max(1, round((d - b) / 10))
            top, bottom = max(0, b + rim), min(size[1], d - rim)
            inked = [x for x in range(max(0, round(first)), min(size[0], round(a) - 1))
                     if any(not _is_background(px[x, y], bg) for y in range(top, bottom))]
            if len(inked) >= max(2, 0.2 * text_size) and inked[-1] >= a - 1.5 * text_size:
                a = inked[0]
        out.append((a, b, c, d))
    return out


def _at_right_end(px, size, rows, text_size, bold, text, bg):
    """The x at which a line, or a paragraph, ends when it is set at the right end of the ground it stands on; None
    when it is not.

    A line by itself (rows: its one box): its ground ends on both sides at an edge (_ground_ends), close after the
    line and far before it: three times as far and the height of a line more. A card with one line at its right, a
    cell of numbers. No other line need end where it ends (_shared_end asks for two). Not so a line that fills its
    ground, one with as much room on both sides, one with another thing on its row, one whose ground runs out of
    the picture.

    A paragraph (rows: one box for each of its rows): its rows end at one place and begin at several, and one of
    these holds: a row after the first begins to the right of where the first begins (at the left, only the first
    row of a paragraph may be set in); or it has three rows and more, and the rows after the first do not all
    begin at one place; or its ground says the same as above, of the row that begins furthest left. (A first row
    that is set in, with a second that happens to end where it ends, is a paragraph at the left.)

    text: the source of a single line. Its ink ends short of where the line ends when it ends with a full-width
    mark (_ends_blank): the empty side of the mark is counted to the line, not to the room after it."""
    little = max(3, 0.15 * text_size)
    blank = _ends_blank(_font(max(10, round(text_size)), bold), text)[1] if text else 0
    if len(rows) > 1:
        lefts, rights = [r[0] for r in rows], [r[2] for r in rows]
        if max(rights) - min(rights) > little + 0.6 * text_size or max(lefts) - min(lefts) <= 2 * little:
            return None       # (rows of a paragraph in Chinese or Japanese end a mark's empty side apart: 0.6 of the size at most)
        if max(lefts[1:]) - lefts[0] > 2 * little or (len(rows) >= 3 and max(lefts[1:]) - min(lefts[1:]) > 2 * little):
            return max(rights)
    widest = min(rows, key=lambda r: r[0])
    left, right, how_left, how_right, begins, ends = _ground_ends(px, size, widest, bg)
    if how_left != "edge" or how_right != "edge":
        return None
    begins, ends = min(begins, widest[0]), max(ends, max(r[2] for r in rows))
    before, after = begins - left, right - ends - blank
    if ends - begins >= 0.9 * (right - left) or before < 3 * max(0, after) + text_size:
        return None
    return ends


def _shared_end(lines, key, box, size, width):
    """The x at which a single line ends together with other lines of the picture, when it is set at the right; None
    when it is not.

    It is, when two other lines end where it ends, within a little, and begin elsewhere than it does. And it is,
    when the text of the picture begins at a margin (two lines or more begin at the leftmost place where any line
    begins, and that is not the edge of the picture), and this line ends as far from the right edge of the picture
    as that margin is from the left edge, while it begins far to the right of the margin and is no longer than
    half of what lies between the two margins: a note at the right margin of a page. (A long line ends near the
    right margin whatever it is: an indented sentence that fills its row is text at the left.) A line that begins
    where another line begins is text at the left, wherever it ends (so are the lines of a block that is flush on
    both sides).

    key: the line ids of the block the line is; box: where it stands; size: of its text; width: of the picture."""
    x0, y0, x1, y1 = box
    little = max(3, 0.15 * size)
    others = _other_lines(lines, key, box)
    if any(abs(a - x0) <= little for a, _, _, _ in others):
        return None
    if sum(abs(o[2] - x1) <= little and abs(o[0] - x0) > 2 * little for o in others) >= 2:
        return x1
    margin = min((o[0] for o in others), default=0)
    if (margin >= 4 and sum(abs(o[0] - margin) <= little for o in others) >= 2
            and abs((width - x1) - margin) <= max(4, 0.25 * size) and x0 - margin > 3 * size
            and 2 * (x1 - x0) <= width - 2 * margin):
        return x1
    return None


def _column_end(lines, key, box, size):
    """The x at which an item of a row ends together with the items over and under it, when they are set at the
    right: a column of numbers and its heading. None when it is not.

    The cells of a table are items of a row, and an item of a row began where it began in the picture: the heading
    of a column of numbers, longer in the translation than in the source, ran on past the end of its numbers and up
    to the next heading, and one with the next heading close after it was made small to fit before that.
    It is set at the right when two of the items over or under it (what stands in its column: above or below it,
    and across some of its own width) end where it ends, within a little, and begin elsewhere than it does, and
    none of them begins where it begins and ends elsewhere: that one says text at the left. An item as long as this
    one, that begins and ends with it, says neither (a heading as long as one of its numbers). The items are taken
    each by itself here, not as the line they were on (_other_lines): a column is made of cells.
    Two ends that meet are often chance: the last of a row of labels over a line that ends at the same margin, a
    word of a heading over the words of the paragraphs below. So what stands in the column must be a column: of
    its items that are no long lines (a sentence that runs across is none of its cells), two in three end here.

    key: the line ids of the item; box: where it stands; size: of its text."""
    x0, y0, x1, y1 = box
    little = max(3, 0.15 * size)
    widest = max(4 * (x1 - x0), 8 * size)
    column = [l.box for l in lines if l.id not in key and (l.box[3] <= y0 or l.box[1] >= y1) and min(x1, l.box[2]) > max(x0, l.box[0])
              and l.box[2] - l.box[0] <= widest]
    begin, end = [abs(c[0] - x0) <= little for c in column], [abs(c[2] - x1) <= little for c in column]
    if any(b and not e for b, e in zip(begin, end)) or 3 * sum(end) < 2 * len(column):
        return None
    if sum(e and abs(c[0] - x0) > 2 * little for c, e in zip(column, end)) >= 2:
        return x1
    return None


def _other_lines(lines, key, box):
    """Every line of the picture that stands above or below the line at `box` (not on its row), as (left, top, right,
    bottom). Stretches of one row (ocr_win._stretches) are the one line they were. key: the ids of the line itself."""
    _, y0, _, y1 = box
    by_id, taken, others = {l.id: l for l in lines}, set(key), []
    for l in lines:
        if l.id in taken:
            continue
        run, todo = [], [l]
        while todo:
            m = todo.pop()
            if m.id in taken:
                continue
            taken.add(m.id)
            run.append(m)
            todo += [by_id[i] for i in (getattr(m, "after", None), getattr(m, "before", None)) if i is not None and i in by_id]
        a, b, c, d = min(m.box[0] for m in run), min(m.box[1] for m in run), max(m.box[2] for m in run), max(m.box[3] for m in run)
        if min(d, y1) - max(b, y0) <= 0:   # (what stands on this line's own row is beside it, not above or below)
            others.append((a, b, c, d))
    return others


def _pieces(img, memo, members, translation, tags, rows, bases, text_lines, left, middle_x, size, bold, extra, bg, fg, right_x=None):
    """The step before painting: the lines of a block's translation (text_lines, one on each of bases) as the pieces
    that are written, each with where it begins. A line begins at `left`, or is set about middle_x when that is
    given, or ends at right_x when that is given. A line is in several pieces when it holds a picture that is carried along (tags: {the mark that stands
    for it in the text: the framed stretch}) or a word in a colour of its own.

    -> (the pieces as (x, baseline, text, font),
        the pictures as `parts` names them: (the number of the piece each comes after, where it is put),
        the same for painting: (where it is cut from, where it is put),
        {the number of a piece: its own colour}).
    Where each picture went is noted in memo["carried"]."""
    font = _font(size, bold)
    drawn, stamps, pictures = [], [], []
    tinted, tints, taken = _tints(img, members, translation, bg, fg), {}, [0]  # (tints: {the number of a piece in drawn: its own colour})
    gap = max(2, round(size * 0.25)) if tags else 0
    for base, text in zip(bases, text_lines):
        before, after = _ends_blank(font, text) if right_x is not None or middle_x is not None else (0, 0)
        # (set at the right, its ink ends at right_x; set about a middle, its ink is about middle_x: see _ends_blank)
        x = right_x - _length(font, text, extra) + after if right_x is not None else left if middle_x is None else \
            middle_x - _length(font, text, extra) / 2 + (after - before) / 2
        piece = ""
        for c in text + "\0":  # (the end of the line closes the last piece of text)
            if c != "\0" and c not in tags:
                piece += c
                continue
            for words, colour in _in_pieces(piece, tinted, taken) if piece else ():
                if colour:
                    tints[len(drawn)] = colour
                drawn.append((x, base, words, font))
                x += font.getlength(words)
            piece = ""
            if c in tags:  # the tag's picture, as high above the line as it stood above its own
                tag = tags[c]
                fx0, fy0, fx1, fy1 = tag.frame
                row = min(rows, key=lambda r: abs(r - memo["baselines"][tag.id]))
                at = (round(x + gap), round(base + fy0 - row))
                pictures.append((tag.frame, at))
                stamps.append((len(drawn) - 1, (at[0], at[1], at[0] + fx1 - fx0, at[1] + fy1 - fy0)))
                memo["carried"][tag.id] = (at[0] - fx0, at[1] - fy0)
                x += fx1 - fx0 + 2 * gap
    return drawn, stamps, pictures, tints


def _uneven(img, cover):
    """Is the ground about a cover not of one colour: going over from one colour into another, or a photograph?
    Told from the pixels just outside the cover, the ones the ground's colour is taken from (_colors): on a ground
    of one colour nearly all of them are near that colour, and here fewer than half are.

    A page of one colour that was saved as a JPEG is of one colour still. Every letter of it has a rim and a ripple
    round it, some pixels wide, and from one pixel to the next the ground is never quite the same (that was how
    this was told at first, and nearly every line of such a page was taken for uneven: the strokes were taken out,
    the rims stayed, and each word left a faint print where painting the place over leaves none). But the pixels
    round the cover are all within a few steps of one colour. So are those round a line that has other text close
    above or below it, but for the letters themselves."""
    ring = _ring_pixels(img, cover)
    if len(ring) < 24:
        return False
    ground = _median_color(ring)
    return sum(1 for p in ring if max(abs(p[0] - ground[0]), abs(p[1] - ground[1]), abs(p[2] - ground[2])) <= 6) < 0.5 * len(ring)


def _without_text(img, cover, bg, fg, size):
    """The part of the picture under a cover with its text taken out and everything else as it is.

    The ground at a place is the colour that the neighbourhood of the place mostly has, a neighbourhood a little
    higher than a line of the text: the strokes are the smaller part of it, and so is what a camera puts round
    them (a photograph that was sharpened has a dark rim round every pale letter; taken for the ground, that rim
    left a dark shadow of each word). Not quite the middle one of the colours there, but a little to the side away
    from the text, for where the letters stand close. Where the picture is away from that ground by more than the
    ground's own grain, there is a stroke or its rim: those pixels, and a few round them for the soft edge (more
    on a ground with grain, where the edge of a letter is soft), are given the ground. No other pixel is touched:
    what stood between and about the letters stands there still.

    The ground is looked for in the cover and half a line round it. Further out, text in a small box of its own
    colour is given the colour of the page about the box; nearer, the letters of the line above or below, which
    stand at the very edge of what is looked at, are taken for the ground there (a pale smudge on the
    photograph this was made for)."""
    x0, y0, x1, y1 = cover
    reach = 2 * round(0.6 * size) + 1
    about = max(2, round(0.5 * size))
    box = (max(0, x0 - about), max(0, y0 - about), min(img.width, x1 + about), min(img.height, y1 + about))
    region = img.crop(box)
    pale = _luminance(fg) > _luminance(bg)
    # (the ground is found on a copy made smaller: it is what a whole neighbourhood has, nothing fine is lost, and
    # looking through a neighbourhood for every pixel of a long line at its full size takes a second)
    less = max(1, reach // 8)
    # (every so-manieth pixel as it is, not the mean of each few: a mean of stroke and ground is neither, and the
    # ground came out paler under the words)
    small = region.resize((max(1, region.width // less), max(1, region.height // less)), Image.NEAREST) if less > 1 else region
    span = 2 * round(0.6 * size / less) + 1
    ground = small.filter(ImageFilter.RankFilter(span, int((0.4 if pale else 0.6) * span * span)))
    ground = (ground.resize(region.size, Image.BICUBIC) if less > 1 else ground).filter(ImageFilter.GaussianBlur(2))
    red, green, blue = ImageChops.difference(region, ground).split()
    away = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    spread = away.histogram()
    run, grain = 0, 0
    for value, count in enumerate(spread):            # (how far the ground's own grain lies off: two fifths of the pixels are nearer)
        run += count
        if run >= 0.4 * sum(spread):
            grain = value
            break
    # (A ground with no grain at all is of one colour after all, a screenshot whose text stands close to other text:
    # there every pixel that is not the ground is taken, and what comes out is what painting the place over with
    # the ground's colour gives, to the pixel.)
    rim = 2 * max(1, round(0.12 * size)) + 1 if grain else 3
    marks = away.point(lambda v: 255 if v > (max(6, 2.5 * grain + 4) if grain else 0) else 0).filter(ImageFilter.MaxFilter(rim))
    # (on a ground with grain the edge of what is given is made soft; on one colour it is left sharp, or a pixel
    # at the edge would keep a trace of the letter)
    clean = Image.composite(ground, region, marks.filter(ImageFilter.GaussianBlur(0.6)) if grain else marks)
    return clean.crop((x0 - box[0], y0 - box[1], x1 - box[0], y1 - box[1]))


def _paint(img, out, plans, parts, memo=None):
    """The last step: what was planned for each block is painted onto `out`, and `parts` (when asked for) is filled
    with where each block was drawn. A plan is (the area covered, background, text colour, the block's line ids, what
    else is covered, the pieces of text as (x, baseline, text, font), the pictures carried in the text as `parts`
    names them, the same as (where it is cut from, where it is put), whether the block went along with its frame,
    {the number of a piece: its own colour}, the size of the source's text).

    The source goes first. On a ground of one colour its place is painted over with that colour, which is the
    ground itself. On a ground that is not of one colour (a photograph, a picture behind the text) a painted
    place is a bar, however well its colour is chosen: there the strokes of the text are taken out and the ground
    is left as it is (_uneven, _without_text; found once for a place and kept in memo["clean"], for a picture is
    drawn again with every block that arrives)."""
    draw = ImageDraw.Draw(out)
    kept = {} if memo is None else memo.setdefault("clean", {})
    # (a plan may have one thing more, for a small label whose patch is drawn wider: (the patch, by how much); see _label_free)
    plans = [plan if len(plan) > 11 else (*plan, None) for plan in plans]
    # all the originals first, then the writing, so that neighbouring blocks do not go over each other's text
    for cover, bg, fg, key, more, drawn, stamps, pictures, late, tints, size, wider in plans:
        for box in ([] if late else [cover]) + more:
            if box is cover and (cover, bg, fg) not in kept:
                kept[cover, bg, fg] = _without_text(img, cover, bg, fg, size) if _uneven(img, cover) else None
            if box is cover and kept[cover, bg, fg] is not None:
                out.paste(kept[cover, bg, fg], (cover[0], cover[1]))
            else:
                draw.rectangle((box[0], box[1], box[2] - 1, box[3] - 1), fill=bg)
    for plan in plans:
        for box, at in plan[7]:
            out.paste(img.crop(box), at)
    # The patch of a small label that is drawn wider (see _label_free), now that its text is gone from it: cut in
    # its middle, where it is as tall as it gets, the half after the cut moved on by so much, the gap filled with
    # the column at the cut (its colour, and the line drawn round it if it has one). What the moved half comes to
    # lie on is free ground: nothing else is touched.
    for plan in plans:
        if plan[11]:
            (left, top, right, bottom), by = plan[11]
            cut, r0, r1 = (left + right) // 2, max(0, top - 1), min(out.height, bottom + 1)
            half = out.crop((cut, r0, min(out.width, right + 2), r1))
            column = out.crop((cut, r0, cut + 1, r1)).resize((by, r1 - r0))
            out.paste(half, (cut + by, r0))
            out.paste(column, (cut, r0))
            draw = ImageDraw.Draw(out)
    items = []
    for cover, bg, fg, key, more, drawn, stamps, pictures, late, tints, size, wider in plans:
        if late:  # (within the frame that has just been put in its new place)
            draw.rectangle((cover[0], cover[1], cover[2] - 1, cover[3] - 1), fill=bg)
        items += [(x, base, text, font, tints.get(n, fg)) for n, (x, base, text, font) in enumerate(drawn)]
        if parts is not None:
            if wider:  # (the place of a label with its patch drawn wider is all of the patch as it now is)
                (left, top, right, bottom), by = wider
                cover = (min(cover[0], left), min(cover[1], top), max(cover[2], right + by), max(cover[3], bottom))
            parts.append({"key": key, "cover": cover, "more": list(more), "stamps": stamps, "bg": bg, "fg": fg, "lines": drawn, "tints": tints})
    if _use_gdi:
        return gdi_text.draw(out, items)
    for x, base, text, font, fg in items:
        draw.text((x, base), text, font=font, fill=fg, anchor="ls")
    return out
