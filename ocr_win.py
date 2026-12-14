"""Text and positions from the built-in Windows OCR (Windows.Media.Ocr)."""
import asyncio
import math
import re
from dataclasses import dataclass

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter


@dataclass
class OcrLine:
    id: int
    text: str
    box: tuple  # (left, top, right, bottom) in screenshot pixels
    frame: tuple = None  # the small frame it stands in by itself beside other text (a tag, a key): its box; else None
    after: int = None    # the id of the stretch just before it on the same row of the picture, if there is one
    before: int = None   # ... and of the one just after it
    slant: float = 0.0   # how far the text of the picture runs off the level: pixels down for a pixel to the right (see _slant)
    words: tuple = None  # the engine's own words of it, in order: ((text, box), ...); None for a line not read so (made from ink)


def _engine_for(prefix):
    for lang in OcrEngine.available_recognizer_languages:
        if lang.language_tag.lower().startswith(prefix):
            return OcrEngine.try_create_from_language(Language(lang.language_tag))
    return None


def _engine(lang="en"):
    """Engine for the given language; falls back to English, then to the user's profile languages."""
    engine = _engine_for(lang) or _engine_for("en") or OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError("这台电脑没有可用的 Windows OCR 语言包")
    return engine


def has_language(prefix):
    """Is the OCR pack for this language installed (e.g. "ja", "zh")?"""
    return _engine_for(prefix) is not None


def _to_bitmap(img):
    r, g, b, a = img.convert("RGBA").split()
    writer = DataWriter()
    writer.write_bytes(Image.merge("RGBA", (b, g, r, a)).tobytes())
    return SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8,
                                                  img.width, img.height)


async def _recognize(engine, bitmap):
    return await engine.recognize_async(bitmap)


def _run(engine, img):
    """Upscale small text, then recognize; returns (result, scale factor)."""
    if max(img.size) < 400:
        scale = 3
    elif img.width * img.height <= 1_500_000:
        scale = 2
    else:
        scale = 1
    max_dim = OcrEngine.max_image_dimension
    while scale > 1 and max(img.size) * scale > max_dim:
        scale -= 1
    work = img.resize((img.width * scale, img.height * scale), Image.LANCZOS) if scale > 1 else img
    if max(work.size) > max_dim:
        work = work.copy()
        work.thumbnail((max_dim, max_dim))
    return asyncio.run(_recognize(engine, _to_bitmap(work))), work.width / img.width


def recognize(img, lang="en"):
    """OcrLine list in the reading order OCR gives. lang: recognition language; falls back to English when the pack is missing."""
    result, factor = _run(_engine(lang), img)
    return _lines_from(result, factor, img)


def _lines_from(result, factor, img):
    # The engine often takes a perfectly straight screenshot for a tilted one (a few short labels in columns are
    # enough: about a third of such images, by 1 to 7 degrees). It then reports every box where it would be in the
    # "straightened" image: up to 10 px low at one edge and high at the other. Screenshots are never tilted, so turn
    # the boxes back around the image centre.
    angle = math.radians(result.text_angle or 0)
    cos, sin = math.cos(angle), math.sin(angle)
    cx, cy = img.width * factor / 2, img.height * factor / 2

    def straight(r):
        x, y = r.x + r.width / 2 - cx, r.y + r.height / 2 - cy
        mx, my = cx + x * cos - y * sin, cy + x * sin + y * cos
        return mx - r.width / 2, my - r.height / 2, mx + r.width / 2, my + r.height / 2

    lines, rows = [], []
    for line in result.lines:
        rects = [straight(w.bounding_rect) for w in line.words]
        text = line.text.strip()
        if not rects or not text:
            continue
        boxes = [(max(0, math.floor(r[0] / factor)), max(0, math.floor(r[1] / factor)),
                  min(img.width, math.ceil(r[2] / factor)), min(img.height, math.ceil(r[3] / factor))) for r in rects]
        rows.append(boxes)
        row = []
        said, at = [w.text for w in line.words], 0
        for text, part, frame in _stretches(said, boxes, text, _frames(img, boxes)):
            x0, y0, x1, y1 = min(b[0] for b in part), min(b[1] for b in part), max(b[2] for b in part), max(b[3] for b in part)
            own = tuple(zip(said[at:at + len(part)], part))   # (the stretches are the line's words in order, a run of them each)
            at += len(part)
            if x1 > x0 and y1 > y0:
                row.append(OcrLine(len(lines) + len(row), text, (x0, y0, x1, y1), frame, words=own))
        for a, b in zip(row, row[1:]):
            a.before, b.after = b.id, a.id
        lines += row
    slant = _slant(rows)
    for line in lines:
        line.slant = slant
    return lines


def _slant(rows):
    """How far the text of a picture runs off the level: pixels down for each pixel to the right. 0.0 for level text,
    which is every screenshot.

    A photograph of a screen is seldom level, and the box of a line (all its words together) then holds the whole
    run of the slant: 26 px high for text of 17, on a line 350 px long that is a degree off. What is measured from
    the height of a line goes wrong with that (the size of its text: render._begin).

    rows: the boxes of the words of each line, where they stand in the picture. What the engine says the text is
    turned by is of no use here: of a straight screenshot it often says a few degrees (see _lines_from), and of
    the photograph this was written for, a degree off, it said none. The words show it: in a line of three words
    or more their middles run off the level, the same way and by about as much in line after line. Told only then:
    - there is enough to go by (a line of six words, or two lines of four);
    - the lines run off by half a degree or more (under that nothing needs doing) and by seven at most (beyond
      that the boxes of the words say little about their line);
    - three quarters of the text, by length, runs off as the middle one of the lines does, within a little.
    Words stand a pixel or two higher or deeper by the letters they have; that is why a line counts by the middle
    one of all the pairs of its words that stand well apart."""
    seen = []                                          # (how far each line runs off, how long it is, how many words)
    for boxes in rows:
        if len(boxes) < 3:
            continue
        height = sorted(b[3] - b[1] for b in boxes)[len(boxes) // 2]
        middles = [((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for b in boxes]
        pairs = sorted((q[1] - p[1]) / (q[0] - p[0]) for i, p in enumerate(middles) for q in middles[i + 1:] if q[0] - p[0] >= 3 * height)
        if pairs:
            seen.append((pairs[len(pairs) // 2], middles[-1][0] - middles[0][0], len(boxes)))
    if sum(n - 2 for _, _, n in seen) < 4:
        return 0.0
    seen.sort()
    whole = sum(w for _, w, _ in seen)
    run = 0
    for slope, w, _ in seen:                           # (the middle one of them, each counting for as much as it is long)
        run += w
        if run >= whole / 2:
            break
    if not 0.008 <= abs(slope) <= 0.12:
        return 0.0
    alike = sum(w for s, w, _ in seen if s * slope > 0 and abs(s - slope) <= max(0.006, 0.5 * abs(slope)))
    return slope if alike >= 0.75 * whole else 0.0


APART = 0.5  # of the line's height: a gap this wide between two words of a line is no space between words


def _frames(img, boxes):
    """For each word of a line (its box in the picture): the box of the small frame drawn round it, or None.

    A tag at the end of a sentence, a key in "press Ctrl + K", a piece of code in a sentence: a word or two in a
    frame of their own, in a smaller size. A frame is seen as a line of ink above the word and another below it,
    closed at the sides (a line drawn round the words, or a patch of colour behind them: then it is all of the
    patch, the same for every word on it). It holds those words and no other word of the line (so not a rule that
    runs on, nor the lines of a table, nor the border of a note or a panel in which more stands); and what stands
    right against it, a sign after the tag with no space between, is not part of it. When one frame holds every
    word of the line (a button, a field), the line is simply text in a frame, and nothing is said."""
    if len(boxes) < 2:
        return [None] * len(boxes)
    tall = max(b[3] - b[1] for b in boxes)
    left, top = max(0, min(b[0] for b in boxes) - 2 * tall), max(0, min(b[1] for b in boxes) - tall)
    region = img.crop((left, top, min(img.width, max(b[2] for b in boxes) + 2 * tall), min(img.height, max(b[3] for b in boxes) + tall))).convert("RGB")
    colours, ground = region.load(), tuple(int(v) for v in ImageStat.Stat(region).median)
    r, g, b = ImageChops.difference(region, Image.new("RGB", region.size, ground)).split()
    ink = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > 10 else 0).tobytes()
    w, h = region.size

    def run(y, x0, x1, least):
        """The longest unbroken stretch of ink in row y between x0 and x1, if it is `least` long: (start, end)."""
        best = None
        for m in re.finditer(rb"\xff+", ink[y * w + x0:y * w + x1]):
            if m.end() - m.start() >= least and (best is None or m.end() - m.start() > best[1] - best[0]):
                best = (x0 + m.start(), x0 + m.end())
        if best is None:
            return None
        a, b = best
        while a > 0 and ink[y * w + a - 1]:
            a -= 1
        while b < w and ink[y * w + b]:
            b += 1
        return a, b

    def side(x, step, y0, y1, limit, tone):
        """From column x outwards while there is ink between the two lines: where the frame ends, or None if it does
        not. A frame in a pale colour (a grey patch behind a word of code, a faint line round a tag) ends sooner:
        where the ink is no longer its own. A sign that stands right against it, a semicolon after the tag with no
        space between, is as dark as the text, its faint edges are coloured, and the frame ends before it. (Its own:
        of the frame's colour, or at its soft edge of a shade on the way from the ground to that.)"""
        way = [t - g for g, t in zip(ground, tone)] if tone else []
        pale = tone is not None and max(abs(d) for d in way) < 100  # (a frame as dark as the text cannot be told from text by its colour)

        def own(colour):
            far = [(c - g) / d for c, g, d in zip(colour, ground, way) if abs(d) >= 6]  # how far along that way, in each of its colours
            flat = all(abs(c - g) <= 10 for c, g, d in zip(colour, ground, way) if abs(d) < 6)
            return bool(far) and flat and -0.2 <= min(far) and max(far) <= 1.3 and max(far) - min(far) <= 0.35

        for _ in range(limit):
            if not 0 <= x < w or not any(ink[y * w + x] and (not pale or own(colours[x, y])) for y in range(y0, y1 + 1)):
                return x
            x += step
        return None

    def outside(y, step, a, b):
        """Whether the rows from y on outwards (step: -1 up, 1 down), right outside a line of a frame running from a to
        b, have nothing against that line: no ink but the round end of the frame itself (a patch with round corners:
        one stretch a row, each no longer than the one before it, and soon none). Where they are beyond what is looked
        at, what is there is unseen: not so, but at the edge of the picture itself."""
        longest = b - a
        for _ in range(max(2, (b - a) // 4)):
            if not 0 <= y < h:
                return top == 0 if y < 0 else top + h >= img.height
            runs = [m.end() - m.start() for m in re.finditer(rb"\xff+", ink[y * w + a + 2:y * w + b - 2])]
            if not runs:
                return True
            if len(runs) > 1 or runs[0] > longest:
                return False
            longest, y = runs[0], y + step
        return False

    def even(y, a, b):
        """The colour of row y from a to b if it is of one colour all along (a line drawn, a patch), else None. Its
        ends are left out: the round corners of a frame, its sides."""
        line = [colours[x, y] for x in range(a, b)]
        line = line[len(line) // 10:len(line) - len(line) // 10] or line
        if any(max(c[k] for c in line) - min(c[k] for c in line) > 16 for k in range(3)):
            return None
        return tuple(sorted(c[k] for c in line)[len(line) // 2] for k in range(3))

    def soft(y, step, a, b, deep):
        """Whether the rows of a frame running from a to b, from its outermost row y inwards (step: the way out; no more
        than deep rows), are a soft shadow on the outside of its line: two rows or more, each of one colour all along,
        of a shade to be seen, and paler than the row within it; and the line within them pale itself, a border or a
        patch, not a stroke as dark as text. Past the rows of the shadow where something else stands in it already
        (the tall letters of the row below in the faint end of a shadow under a key)."""
        def far(colour):
            return max(abs(c - g) for c, g in zip(colour, ground))
        for _ in range(deep):
            if even(y, a, b) is not None:
                break
            y -= step
        shades = []
        while len(shades) < deep:
            colour = even(y - step * len(shades), a, b)
            if colour is None or far(colour) <= 10 or (shades and far(colour) <= far(shades[-1])):
                break
            shades.append(colour)
        return len(shades) >= 3 and far(shades[-1]) < 100

    frames = []
    for bx0, by0, bx1, by1 in boxes:
        x0, y0, x1, y1 = bx0 - left, by0 - top, bx1 - left, by1 - top
        reach, least = max(6, round(1.1 * (y1 - y0))), max(8, round(0.6 * (x1 - x0)))
        sx0, sx1 = max(0, x0 - 3), min(w, x1 + 3)
        above = next(((y, found) for y in range(y0 - 1, max(-1, y0 - reach - 1), -1) for found in [run(y, sx0, sx1, least)] if found), None)
        below = next(((y, found) for y in range(y1, min(h, y1 + reach)) for found in [run(y, sx0, sx1, least)] if found), None)
        frame = None
        # (A frame holds its words: its two lines run over all of the word, from its beginning to its end. Two
        # strokes of the text in the rows above and below, one over the other, are as long as a letter: of the
        # three entries of a numbered list, the "2." of the second had the foot of the "1" above it and the top
        # of the "3" below it, each as long as the digit and neither reaching over the full stop. Taken for a
        # frame as tall as three rows, the "2" was cut out with those two strokes and set down after its full stop)
        holds = above and below and max(above[1][0], below[1][0]) <= x0 + 2 and min(above[1][1], below[1][1]) >= x1 - 2
        if holds and abs(above[1][0] - below[1][0]) <= 4 and abs(above[1][1] - below[1][1]) <= 4:
            ya, yb = above[0], below[0]
            a, b = min(above[1][0], below[1][0]), max(above[1][1], below[1][1])
            # (a patch of colour behind the words, not a line round them, goes on above and below the rows right
            # against this word: all of it is the frame. Else each word on it would have a frame of its own height)
            most = max(8, round(0.8 * (b - a)))
            while ya > 0 and yb - ya <= 3 * (y1 - y0) + 6 and run(ya - 1, a, b, most):
                ya -= 1
            while yb < h - 1 and yb - ya <= 3 * (y1 - y0) + 6 and run(yb + 1, a, b, most):
                yb += 1
            # (the lines of a frame have nothing against them on the outside. A long stroke at the foot of a character
            # of Chinese in the row above, and one at the head of a character in the row below, have the rest of their
            # characters on them: in a paragraph of Chinese whose rows stand near together, the characters of one
            # width, the gaps between them one under another from row to row, a character between two such was taken
            # for a word in a frame. Or a soft shadow is on that line, and what is past it may stand against that: a
            # key with a shadow under it had the tall letters of the row below right against it, the rows set close.
            # tests/test_chinese_rows_no_frames.py)
            deep = (yb - ya) // 2
            clear = (outside(ya - 1, -1, a, b) or soft(ya, -1, a, b, deep)) and (outside(yb + 1, 1, a, b) or soft(yb, 1, a, b, deep))
            # (the frame's colour: what its top line is, when that is of one colour all along, as a line drawn or a
            # patch is. The strokes of letters that happen to stand in a row are of many, and are no colour to go by)
            tone = even(ya, a, b)
            fx0, fx1 = side(a - 1, -1, ya, yb, yb - ya + 2, tone), side(b, 1, ya, yb, yb - ya + 2, tone)
            if clear and fx0 is not None and fx1 is not None and yb - ya <= 3 * (y1 - y0) + 6:
                frame = (left + fx0 + 1, top + ya, left + fx1, top + yb + 1)
        frames.append(frame)
    if frames[0] is not None and all(f == frames[0] for f in frames):
        return [None] * len(boxes)  # every word in the one frame: a line of text in a frame, nothing beside it
    # A frame is the frame of the words found to stand in it only if no other word of the line stands in it. One
    # that runs on far beyond them over more of the line is the border of something bigger, in which they stand with
    # other things (a note with a sign at its beginning: the sign is taller than the letters, and the border is
    # found for it alone). That is no tag: taken for one, all that is within the border would be carried along as the
    # tag's picture. (Where it runs on over nothing that was read, it is a tag all the same: the OCR did not read
    # all that stands on it.)
    room, first = 2 * tall, 0
    for i in range(1, len(frames) + 1):
        if i == len(frames) or frames[i] != frames[first]:
            frame = frames[first]
            if frame is not None and (boxes[first][0] - frame[0] > room or frame[2] - boxes[i - 1][2] > room):
                others = [box for j, box in enumerate(boxes) if not first <= j < i]
                if any(frame[0] < (box[0] + box[2]) / 2 < frame[2] for box in others):
                    frames[first:i] = [None] * (i - first)
            first = i
    return frames


def _stretches(words, rects, text, frames=None):
    """One line of the OCR as the stretches of it that stand apart: [(text, the boxes of its words, its frame)].
    A stretch that stands in a small frame of its own (see _frames) is one too.

    The engine puts whatever stands on one row into one line: a row of icons (which it reads as stray characters) and
    the text beside them, a label and its value at the far side, the cells of a table. Taken as one line, all of it
    would be covered and the translation written from its left end: the icons gone, the columns lost. Each stretch
    is a line of its own instead, so that what is no text is left as the picture has it and the rest stays in place."""
    if " ".join(words) != text:
        # not words with spaces between: the engines for Chinese and Japanese give a word to every character, and
        # the gaps between those (after a full-width comma, at kana they cannot read) say nothing. Taken whole
        return [(text, rects, None)]
    frames = frames or [None] * len(words)
    height = max(r[3] for r in rects) - min(r[1] for r in rects)
    stretches, first = [], 0
    for i in range(1, len(words) + 1):
        if i == len(words) or frames[i] != frames[i - 1] or rects[i][0] - rects[i - 1][2] >= APART * height:
            stretches.append((" ".join(words[first:i]), rects[first:i], frames[first]))
            first = i
    return stretches


# the Chinese engine misreads kana as these radicals (which almost never stand alone in real Chinese)
_KANA_GHOSTS = set("丿冫亻兯丶乚亅卩阝彡冖廴宀巛灬丷亠刂氵扌忄犭纟讠钅饣礻衤〈〉℃〖〗圭匕廿弋彐祀吨乜")


# ... and it reads Korean as Chinese characters: 卜 for the vowel that stands in every other syllable, 匚 刁 丨 凵 and
# the rest of these for other letters. Real Chinese all but never uses them. Counted on nine pages of Korean
# (2026-12-03: made here and by the other conversation, and a capture of a public page): 24 to 35 of every hundred
# characters the engine read were of these fourteen; on eight pages of Chinese none, or one character on the page;
# on seven of Japanese one in a hundred at most
_HANGUL_GHOSTS = set("卜匚刁鬯丕仝丨卺巪乬矧舁凵刈")


def _script_stats(text):
    hanzi = len(re.findall(r"[一-鿿]", text))
    words = len(re.findall(r"[A-Za-z]{2,}", text))
    kana = len(re.findall(r"[぀-ヿ]", text))
    ghosts = sum(c in _KANA_GHOSTS for c in text) + len(re.findall(r"(?<![A-Za-z0-9])[A-Za-z](?![A-Za-z0-9])", text))
    return hanzi, words, kana, ghosts


def is_chinese_text(text):
    """From the Chinese engine's output: the content is Chinese (almost no foreign text).

    Conservative: mixed Chinese/English, anything Japanese-looking (kana or kana misread as radicals), or too few characters all return False.
    """
    hanzi, words, kana, ghosts = _script_stats(text)
    # (the shapes it makes of Korean, as those it makes of kana: a page of Korean with no Latin word in it was
    # "Chinese already", and nothing of it was translated. Counted by themselves: a short text in Chinese with a
    # letter or two beside it and one such character is Chinese still)
    if kana or ghosts >= max(2, hanzi * 0.1) or sum(c in _HANGUL_GHOSTS for c in text) >= max(2, hanzi * 0.1):
        return False
    return hanzi >= 4 and hanzi >= 3 * words


# ... of which two are made of other things as well: 卜 of the katakana ト (トップ, アカウント, ポイント), 丨 of a bar or an l
_HANGUL_ONLY = _HANGUL_GHOSTS - set("卜丨")


def is_korean_text(text):
    """From the Chinese engine's output: the content looks Korean. That engine reads Korean as Chinese characters,
    a good part of them shapes that Chinese does not use (_HANGUL_GHOSTS): one in ten of what it read, at least.
    Not a text with more Latin words than such characters (English, of which it reads an l or a bar as 丨, a U as
    凵: a page of it gives a handful of characters to some forty words). Korean with a row of ID, PW, OS beside it,
    or Windows and Microsoft Store in it, gives more characters than words, if not three times as many.

    Among them one at least that only Korean gives (_HANGUL_ONLY), and not outweighed by the shapes it makes of
    kana (_KANA_GHOSTS): a Japanese page of katakana, of which it reads ト as 卜, was taken for Korean, and a table
    in Chinese with bars between its cells. Measured (2026-12-08) on 6 pages of Korean, 7 of Japanese, 2 of Chinese
    and 1 of English, each drawn at 13, 15 and 20 pixels: none but the Korean had one such shape; Korean was told in
    16 of its 18 (the two not told had one such shape and none: what the engine read of them is too little)."""
    hanzi, words, kana, _ = _script_stats(text)
    odd = sum(c in _HANGUL_GHOSTS for c in text)
    only = sum(c in _HANGUL_ONLY for c in text)
    kana_like = sum(c in _KANA_GHOSTS for c in text)
    return (not kana and hanzi >= 4 and hanzi >= words and odd >= max(2, hanzi * 0.1)
            and only >= 1 and 4 * only >= kana_like)


_LCMAP_SIMPLIFIED, _LCMAP_TRADITIONAL = 0x02000000, 0x04000000
_written_as = {}


def _as_written(char, flag):
    """A character as Windows writes it in Simplified (flag _LCMAP_SIMPLIFIED) or Traditional Chinese."""
    if (char, flag) not in _written_as:
        import ctypes
        from ctypes import wintypes as wt
        f = ctypes.windll.kernel32.LCMapStringEx
        f.restype = ctypes.c_int
        f.argtypes = [wt.LPCWSTR, wt.DWORD, wt.LPCWSTR, ctypes.c_int, wt.LPWSTR, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, wt.LPARAM]
        place = "zh-CN" if flag == _LCMAP_SIMPLIFIED else "zh-TW"
        buf = ctypes.create_unicode_buffer(8)
        n = f(place, flag, char, len(char), buf, 8, None, None, 0)
        _written_as[char, flag] = buf.value[:n] if n > 0 else char
    return _written_as[char, flag]


def traditional_already(text):
    """Is a text in Chinese that is Traditional Chinese already? It has characters of Chinese, and not one that is
    written so in Simplified Chinese only: one that Windows writes otherwise in Traditional Chinese, and not otherwise
    in Simplified Chinese ("经", "关"). A character that is the same in both ("查看") says nothing, and nor does a
    variant the OCR reads for one ("説"). Nor does a character that Windows writes otherwise in Traditional Chinese,
    though Traditional Chinese writes it so as well (_BOTH_WAYS: "台灣", "批准", "症狀"). Into Traditional Chinese,
    such a text is not translated (fanyi)."""
    han = [c for c in text if "㐀" <= c <= "鿿" or "豈" <= c <= "﫿"]
    if not han:
        return False
    return not any(c not in _BOTH_WAYS and _as_written(c, _LCMAP_TRADITIONAL) != c and _as_written(c, _LCMAP_SIMPLIFIED) == c for c in han)


# Characters that Windows writes otherwise in Traditional Chinese (台 as 臺, 准 as 準, 症 as 癥, ...) and that
# Traditional Chinese writes so all the same: of the 77 characters Big5 has that Windows takes for Simplified Chinese
# only, those (the others are the Simplified forms they are: 万 与 丰 价 体 机 网 气 ...). "台灣的天氣很好" was taken
# for Simplified Chinese and sent to be translated into what it was (the review of 2026-12-07)
_BOTH_WAYS = frozenset("台准症岩凶划佣狸杆苟朴芸痴晒")


def is_chinese_line(text):
    """One line from the Chinese engine: is it Chinese (with at most a name or a number in it)? Not a line of another
    language, of which that engine reads the letters; not a sign or two that it read as characters beside a word;
    not Japanese."""
    hanzi, words, kana, ghosts = _script_stats(text)
    if kana or ghosts >= max(2, hanzi * 0.34):
        return False
    return (hanzi >= 2 and words == 0) or (hanzi >= 4 and hanzi >= 2 * words)


# A count in Chinese, as the engine for Chinese reads one that stands by itself: a number, then a unit of quantity
# ("4 ． 3 万", "971 万", "1 ． 2 亿"; a small sign before it comes out as one digit more). Only those units: a number
# with any other character after it may be Japanese ("100円", "5件"), and a number with a letter is English ("8B")
_COUNT = re.compile(r"[\d.,．，]*\d[\d.,．，]*[万亿千百萬億]{1,2}\+?")


def _count_in_chinese(text):
    return bool(_COUNT.fullmatch(re.sub(r"\s+", "", text)))


def not_chinese_already(lines, chinese):
    """The lines of a picture (as the engine for English read them) without those that stand where the engine for
    Chinese reads a line of Chinese. chinese: that engine's lines (Inspection.lines).

    A picture of text in another language often has lines that are in Chinese already: the page's own words round a
    post, the time under it. The engine for English makes scraps of them; the model, which sees the picture, puts the
    Chinese right; and what came back, not being what the engine had read, was taken for a translation and written
    over the line, in another size and weight. Such scraps are no text to be translated: they are left out, and the
    line stays as the picture has it.

    So is a count in Chinese that stands by itself, with no line of Chinese on its row (the counts under a post:
    "4.3万", "971万"): what the engine for English made of it ("0 4.3B": the small sign before it, then the count) is
    left out, unless that engine read it into one line with a word, which is to be translated."""
    sure = [z for z in chinese if is_chinese_line(z.text)]

    def on_row_of(piece, line):
        return min(piece.box[3], line.box[3]) - max(piece.box[1], line.box[1]) > 0.5 * min(piece.box[3] - piece.box[1], line.box[3] - line.box[1])

    def part_of_one(piece):
        """A piece of a line of Chinese that the engine gave by itself: a number in bold with a character after it
        ("31.7万"), a word a little apart. Not a line of Chinese by itself; on the row of one, with a Chinese
        character in it and no word of another language, it is part of that line."""
        hanzi, words, kana, ghosts = _script_stats(piece.text)
        return hanzi >= 1 and not words and not kana and not ghosts and any(on_row_of(piece, line) for line in sure)

    there = [z.box for z in sure] + [z.box for z in chinese if z not in sure and part_of_one(z)]
    counts = [z.box for z in chinese if z not in sure and _count_in_chinese(z.text)]

    def stands_on(box, places):
        for x0, y0, x1, y1 in places:
            rows = min(box[3], y1) - max(box[1], y0)
            across = min(box[2], x1) - max(box[0], x0)
            if rows > 0.5 * min(box[3] - box[1], y1 - y0) and across > 0.5 * (box[2] - box[0]):
                return True
        return False

    return [line for line in lines
            if not (stands_on(line.box, there) or (not re.search(r"[A-Za-z]{2,}", line.text) and stands_on(line.box, counts)))]


def foreign_among_chinese(lines, chinese):
    """Of a picture that is Chinese as a whole, the lines (as the engine for English read them) that are in another
    language all the same: a sentence above a picture of a Chinese window, the heading and the buttons of a card in
    Chinese. chinese: the lines of the engine for Chinese (Inspection.lines).

    Such a picture was Chinese already whatever else stood in it, and nothing of it was translated: whether a line of
    English was, hung on how much Chinese happened to stand beside it. Most of what the engine for English reads in
    such a picture is no text to be translated, though: scraps of the Chinese, a number; a word of another language
    inside a line of Chinese (the name of a program, a term in brackets) is part of that line; and a page in Chinese
    is full of names and values that stand apart on the row of what they belong to (the name of the computer after
    "设备名称"). A line is in another language only where both engines read words, and its row has no Chinese on it."""
    words_there, chinese_there = [], []
    for z in chinese:
        hanzi, words, kana, ghosts = _script_stats(z.text)
        if hanzi >= 2:  # (one character alone may be a sign beside a word, read as a character)
            chinese_there.append(z.box)
        elif words and not kana:
            words_there.append(z.box)

    def on_row_of(a, b):
        return min(a[3], b[3]) - max(a[1], b[1]) > 0.5 * min(a[3] - a[1], b[3] - b[1])

    def shared(a, b):  # how much of the row both stand on
        return min(a[2], b[2]) - max(a[0], b[0])

    kept = []
    for line in lines:
        box = line.box
        if not _script_stats(line.text)[1]:
            continue  # a number, a sign: no words
        if not any(on_row_of(box, z) and shared(box, z) > 0.5 * min(box[2] - box[0], z[2] - z[0]) for z in words_there):
            continue  # the engine for Chinese reads no words here: a scrap of something else
        if any(on_row_of(box, z) for z in chinese_there):
            continue  # a word inside a line of Chinese, or a name or a value on the row of one
        kept.append(line)
    return kept


def foreign_words(chinese, apart=()):
    """The words of another language in a picture in Chinese, as the engine for Chinese read its lines (chinese:
    Inspection.lines): a word of two letters or more with a small letter in it, or of four or more in capitals. A
    word of another language is to be translated wherever it stands (he said so, 2026-12-14: "有外语不管在哪里都要翻译
    出来"); before, inside a line of Chinese it was part of the Chinese, and nothing was translated. Capitals alone,
    three or fewer (PDF, MB, ID, API), are no words of a language. Words in kana are no words here: the engine reads
    no kana in a picture that is Chinese (is_chinese_text). Lines on the rows of apart (lines in another language by
    themselves, foreign_among_chinese) are left out: those are translated as they are."""
    def on_row_of(a, b):
        return min(a[3], b[3]) - max(a[1], b[1]) > 0.5 * min(a[3] - a[1], b[3] - b[1])

    return [w for line in chinese if not any(on_row_of(line.box, a.box) for a in apart)
            for w in re.findall(r"[A-Za-z]{2,}", line.text) if len(w) >= 4 or not w.isupper()]


def is_japanese_text(text):
    """From the Chinese engine's output: the content looks Japanese.

    The Chinese engine reads some kana as kana and misreads the rest as radicals ("ghosts"); Japanese is kana-heavy, so a clear excess of kana + ghosts means Japanese. Kanji-only Japanese (e.g. 「設定」 in a menu) is indistinguishable and treated as Chinese.
    """
    hanzi, words, kana, ghosts = _script_stats(text)
    if kana >= 2:
        return True
    if words >= 3 and words > hanzi:  # mostly English: isolated single letters (a, I) are not misread kana
        return False
    odd = kana + ghosts
    return odd >= 3 and odd >= 0.15 * max(1, hanzi + odd)


@dataclass
class Inspection:
    chinese: bool
    japanese: bool
    lines: list  # lines from the Chinese engine (positions reliable; text unreliable for Japanese)
    korean: bool = False  # it looks Korean (see is_korean_text)
    guessed: bool = False  # its text was Chinese by what was read, but much of its ink was left unread (see _UNREAD)


# What the engine for Chinese reads of a line of Japanese, with no pack for Japanese on the computer: the kanji as
# they are, the kana as the characters they are nearest to (おはよう、王さん！ as 认 王 岂 先 ！), with no kana and few of
# the shapes of _KANA_GHOSTS in it. By its text a short line of it was Chinese, and nothing of it was translated
# (2026-12-14, the reply of a model in Japanese, in a chat in Chinese). But it gives fewer characters than there are
# kana, and their boxes do not reach over the rest: beside what it read lies ink it left unread. A tenth of the ink
# there or more (see _unread_ink), measured (2026-12-14) on 40 lines of Japanese and 50 of Chinese, drawn in 5 faces
# here and with 4 font settings of a browser, 3 sizes, light and dark: on 372 of the 527 pictures of Japanese that
# were taken for Chinese; on 122 of the 1647 of Chinese, nearly all of them small text, of which the engine leaves
# characters out as well (13 pixels: 今天天气不错 as 今 气 不 错). Such a picture is not taken for Chinese: it is handed
# to the model, a request paid for where it was Chinese (tests/test_japanese_taken_for_chinese.py).
# Only ink that goes on from the words read counts, no further than _NEAR line heights from one: counted over the
# whole width of the rows, a picture beside a message, icons before the items of a menu, boxes to tick were ink left
# unread, and 8 of 21 such pictures of Chinese were not Chinese (the review of 2026-12-14); counted so, none (at most
# 0.074), and of the Japanese as many as before. Only ink of the colours of the text's strokes counts: a colour emoji
# right after a message is close by, and 10 of 17 messages of Chinese with one were not Chinese (the review of
# 2026-12-14, second round); now none for the emoji (some short messages are still, where the engine left characters
# of them out). And only a short text is looked at (_SHORT characters read, at most): the ink of a whole screen took
# seconds to work out, on every capture, and a line of Japanese among a page of Chinese is taken for Chinese all the
# same; a row higher than _TALL is looked at made small (5 rows of big text on a slide took 1.9 s; now 0.15 s)
_UNREAD = 0.1
_NEAR = 0.3
_OFF = 32
_TALL = 32
_SHORT = 60
_COUNTED = re.compile(r"[一-鿿]|[A-Za-z0-9]+")


def _rows(lines):
    """The engine's lines, taken together by the row they stand on (it gives stretches apart on a row as lines)."""
    rows = []
    for line in sorted(lines, key=lambda l: l.box[1]):
        for row in rows:
            top, bottom = min(l.box[1] for l in row), max(l.box[3] for l in row)
            if min(bottom, line.box[3]) - max(top, line.box[1]) > 0.5 * min(bottom - top, line.box[3] - line.box[1]):
                row.append(line)
                break
        else:
            rows.append([line])
    return rows


def _off_the_way(colour, ground, text):
    """How far a colour lies off the colours between the ground and the text (those of the edges of its strokes)."""
    way = [t - g for t, g in zip(text, ground)]
    span = sum(d * d for d in way)
    k = min(1.0, max(0.0, sum((c - g) * d for c, g, d in zip(colour, ground, way)) / span)) if span else 1.0
    return max(abs(c - g - k * d) for c, g, d in zip(colour, ground, way))


def _unread_ink(img, lines):
    """Of the ink beside the words the engine read, the share it left unread. Row by row (its lines on one row taken
    together), from a line height before the first word read to a line height past the last; all the ink there is
    counted, and as left unread the ink outside the boxes of the words (a pixel round each), in a stretch of columns
    no further than _NEAR line heights from one of them, of the colours of the text's strokes on its ground: taken
    together (the coloured edges of ClearType even out so), no further than _OFF off them. An icon, a box to tick, a
    picture beside the text stands further off; a colour emoji right after it is of other colours: such ink counts
    in all the ink there, not as left unread. A row higher than _TALL is looked at made small, to that height. Worked
    out on a band round each row only. 0 where there is no ink there."""
    w, h = img.size
    left = total = 0
    for row in _rows(lines):
        top, bottom = min(l.box[1] for l in row), max(l.box[3] for l in row)
        tall = max(1, bottom - top)
        x0, x1 = max(0, min(l.box[0] for l in row) - tall), min(w, max(l.box[2] for l in row) + tall)
        band = (max(0, x0 - tall), max(0, top - tall), min(w, x1 + tall), min(h, bottom + tall))
        piece = img.crop(band).convert("RGB")
        k = min(1.0, _TALL / tall)
        if k < 1:
            piece = piece.resize((max(1, round(piece.width * k)), max(1, round(piece.height * k))), Image.BOX)
        at = lambda x, y: (round((x - band[0]) * k), round((y - band[1]) * k))
        area = at(x0, top) + at(x1, bottom)
        ink, colours = ink_mask(piece).crop(area), piece.crop(area)
        words = [at(a0, b0) + at(a1, b1) for line in row for _, (a0, b0, a1, b1) in (line.words or ((line.text, line.box),))]
        words = [(a0 - area[0], b0 - area[1], a1 - area[0], b1 - area[1]) for a0, b0, a1, b1 in words]
        read = Image.new("L", ink.size, 0)
        draw = ImageDraw.Draw(read)
        for a0, b0, a1, b1 in words:
            draw.rectangle((a0 - 1, b0 - 1, a1, b1), fill=255)
        spans = [(a0 - 1, a1) for a0, _, a1, _ in words]   # (the columns of each, a pixel round it)
        unread = ImageChops.subtract(ink, read)
        wide, high = unread.size
        strokes = ImageChops.multiply(ink, read)
        text = ImageStat.Stat(colours, strokes).median if strokes.getbbox() else None
        ground = ImageStat.Stat(colours, ImageChops.invert(ink)).median if ink.histogram()[0] else text
        turned = unread.transpose(Image.TRANSPOSE).tobytes()   # (its rows are the columns of the row)
        per_column = [turned[x * high:(x + 1) * high].count(255) for x in range(wide)]
        x = 0
        while x < wide:
            if not per_column[x]:
                x += 1
                continue
            start = x
            while x < wide and per_column[x]:
                x += 1
            gap = min((a0 - (x - 1) if x - 1 < a0 else start - a1 if start > a1 else 0) for a0, a1 in spans)
            if gap > _NEAR * tall * k:
                continue
            mean = ImageStat.Stat(colours.crop((start, 0, x, high)), unread.crop((start, 0, x, high))).mean
            if text is None or _off_the_way(mean, ground, text) <= _OFF:
                left += sum(per_column[start:x])
        total += ink.histogram()[255]
    return left / total if total else 0.0


def inspect(img):
    """Look at the selection with the Chinese engine: Chinese or Japanese? Also returns line positions."""
    engine = _engine_for("zh")
    if engine is None:
        return Inspection(False, False, [])
    result, factor = _run(engine, img)
    text = " ".join(line.text for line in result.lines)
    lines = _lines_from(result, factor, img)
    chinese = is_chinese_text(text)
    guessed = chinese and len(_COUNTED.findall(text)) <= _SHORT and _unread_ink(img, lines) >= _UNREAD
    return Inspection(chinese and not guessed, is_japanese_text(text), lines, is_korean_text(text), guessed)


def looks_chinese(img):
    """Is the selection already Chinese (Chinese engine)?"""
    return inspect(img).chinese


def is_foreign(insp, en_lines):
    """Neither English nor Chinese (likely Japanese, Korean, ...): the English engine finds almost nothing, the Chinese engine finds a lot that doesn't look Chinese.
    The OCR text is unreliable then; only positions are used and the model reads the screenshot.
    """
    if insp is None or insp.chinese:
        return False
    if insp.japanese or getattr(insp, "korean", False):  # (Korean by what the Chinese engine made of it, whatever the English engine did)
        return True
    if getattr(insp, "guessed", False):  # (Chinese by what it read, but much of the ink left unread: kana, most often; see _UNREAD)
        return True
    en_chars = sum(len(l.text.replace(" ", "")) for l in en_lines)
    zh_chars = sum(len(l.text.replace(" ", "")) for l in insp.lines)
    if zh_chars < 8 or en_chars < 0.4 * zh_chars:
        return zh_chars >= 8
    # What the English engine makes of Korean is numbers, signs and a letter or two: sometimes few of them, sometimes
    # many (the same two lines, cut a few pixels narrower). What counts is how much of it is words; and the Chinese
    # engine gives such a text as Chinese characters that are no Chinese
    words = sum(len(word) for l in en_lines for word in re.findall(r"[A-Za-z]{3,}", l.text))
    return len(re.findall(r"[一-鿿]", " ".join(l.text for l in insp.lines))) >= 6 and words < 0.2 * zh_chars


def _ink_lines(img):
    """The lines of text in a picture by its ink alone, with nothing read: (left, top, right, bottom) of each stretch
    of ink that stands by itself on a row, from the top. A row: rows of the picture with something in them that is
    not its commonest shade, between rows with nothing; as tall as a line of text may be. A stretch: what stands
    further from the next than two line heights is another (words of a sentence stand closer than that)."""
    grey = img.convert("L")
    w, h = grey.size
    ground = max(range(256), key=grey.histogram().__getitem__)
    marks = grey.point(lambda v: 255 if abs(v - ground) > 48 else 0)
    data = marks.tobytes()
    inked = [data.find(b"\xff", y * w, (y + 1) * w) >= 0 for y in range(h)]
    found, y = [], 0
    while y < h:
        if not inked[y]:
            y += 1
            continue
        top = y
        while y < h and inked[y]:
            y += 1
        tall = y - top
        if not 6 <= tall <= max(12, h // 3):
            continue
        columns = marks.crop((0, top, w, y)).resize((w, 1), Image.BOX).tobytes()
        x = 0
        while x < w:
            if not columns[x]:
                x += 1
                continue
            left, right, gap = x, x, 0
            while x < w and gap <= 2 * tall:
                if columns[x]:
                    right, gap = x + 1, 0
                else:
                    gap += 1
                x += 1
            if right - left >= tall:
                found.append((left, top, right, top + tall))
    return found


# ---- text the OCR did not list: where the model says it stands, set on the ink that is there ----------------------
# (The thought is the user's, of 2026-12-03: find where the text is ourselves, by its ink. The code is the other
# conversation's, which measured it on the boxes a model gave for 41 lines of six public pages: off by 2 pixels at
# the middle and 16 at the worst as given; 0 and 1 once set on the ink, and never further off than before.)
_INK = 36        # how far from its ground a pixel is, at least, to be ink (the furthest of its three colours)
_CELL = 4        # the ground is worked out on a picture this many times smaller ...
_AROUND = 9      # ... from this many of its pixels round each
_RUN = re.compile(b"\xff+")


def _ground(img):
    """The ground under every pixel: what there is most of near it. A picture _CELL times smaller; of the lightest
    and the darkest near a place, the one nearer what is in the middle there."""
    w, h = img.size
    small = (max(1, w // _CELL), max(1, h // _CELL))
    middle = ImageFilter.MedianFilter(_AROUND)
    avg = img.resize(small, Image.BOX).filter(middle)
    top = img.filter(ImageFilter.MaxFilter(5)).resize(small, Image.NEAREST).filter(middle)
    low = img.filter(ImageFilter.MinFilter(5)).resize(small, Image.NEAREST).filter(middle)
    bands = []
    for a, t, l in zip(avg.split(), top.split(), low.split()):
        further = ImageChops.subtract(ImageChops.difference(t, a), ImageChops.difference(l, a))
        bands.append(Image.composite(l, t, further.point(lambda v: 255 if v > 0 else 0)))
    return Image.merge("RGB", bands)


def ink_mask(img):
    """The ink of a picture: 255 where a pixel is not its ground, 0 elsewhere. Where two grounds meet (the edge of a
    card, of a button) a pixel is ground when it is either of them, so an edge leaves no line of ink; and long
    thin rules are taken out (a run of more than 150 pixels lying flat, of more than 50 standing up): text has
    gaps."""
    img = img.convert("RGB")
    w, h = img.size
    small = _ground(img)
    lo = small.filter(ImageFilter.MinFilter(3)).resize(img.size, Image.NEAREST)
    hi = small.filter(ImageFilter.MaxFilter(3)).resize(img.size, Image.NEAREST)
    r, g, b = ImageChops.lighter(ImageChops.subtract(img, hi), ImageChops.subtract(lo, img)).split()
    mask = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > _INK else 0)
    data = mask.tobytes()
    out = bytearray(data)
    for y in range(h):
        for m in _RUN.finditer(data, y * w, (y + 1) * w):
            if m.end() - m.start() > 150:
                out[m.start():m.end()] = bytes(m.end() - m.start())
    turned = mask.transpose(Image.TRANSPOSE).tobytes()  # (its rows are the picture's columns, h long)
    for x in range(w):
        for m in _RUN.finditer(turned, x * h, (x + 1) * h):
            if m.end() - m.start() > 50:
                for y in range(m.start() - x * h, m.end() - x * h):
                    out[y * w + x] = 0
    return Image.frombytes("L", (w, h), bytes(out))


def _runs(flags, gap):
    """The stretches of a row of yes and no that are yes, as (begin, end); a gap of no more than `gap` is bridged."""
    out, i, n = [], 0, len(flags)
    while i < n:
        if not flags[i]:
            i += 1
            continue
        a = b = i
        j, g = i + 1, 0
        while j < n and g <= gap:
            if flags[j]:
                b, g = j, 0
            else:
                g += 1
            j += 1
        out.append((a, b + 1))
        i = b + 1
    return out


def _on_its_patch(mask, img, box):
    """The ink about a line as it is for that line: without what is of the colour the line stands on.

    The ground of a picture is worked out coarsely (_ground). A tag on a small patch of colour (a state in a
    table) has the patch for its ground in the middle of it, and at the two ends of the patch the ground of the row
    it stands in: where the patch is further than _INK from that, its two ends are ink (pale orange on the row of a
    table: 40 away in its blue; pale green, pink and blue, 27 to 30, are not). They stand a few pixels from the
    text, and the line was set from one end of the patch to the other, 52 pixels wide where its text is 29;
    covered as a block of that width, the round ends of the patch came back square.
    What the line stands on is the colour there is most of, in the place it is named at, among what is no ink
    there (the middle of the patch; for any other line, the ground): about the line, nothing of that colour is
    ink. For a line on the ground itself that changes nothing."""
    l, t, r, b = box
    here, ink = img.crop(box), mask.crop(box).tobytes()
    ground = [p for p, m in zip(here.get_flattened_data(), ink) if not m] or list(here.get_flattened_data())
    most = max(set(ground), key=ground.count) if len(set(ground)) < 64 else max(here.getcolors((r - l) * (b - t)), key=lambda c: c[0])[1]
    tall = b - t
    about = (max(0, l - 3 * tall), max(0, t - tall), min(mask.width, r + 3 * tall), min(mask.height, b + tall))
    part = img.crop(about)
    away = ImageChops.difference(part, Image.new("RGB", part.size, most)).split()
    stands_out = ImageChops.lighter(ImageChops.lighter(away[0], away[1]), away[2]).point(lambda v: 255 if v > _INK else 0)
    out = mask.copy()
    out.paste(ImageChops.darker(mask.crop(about), stands_out), about[:2])
    return out


def settle(mask, box, img=None):
    """A box that is about where a line of text stands, set on the ink that is really there: (left, top, right,
    bottom), or None when there is no ink. mask: ink_mask of the picture. img: the picture itself (RGB), for a line
    on a small patch of colour that was taken for ink (_on_its_patch); without it the mask is taken as it is.

    The rows first: of the inked rows on and a little above and below the box, the stretch that shares most with
    the box. Then the columns of those rows, from two line heights before the box to as far after it: the stretches
    of ink that reach into the box, words standing no further apart than 0.45 of the height."""
    W, H = mask.size
    l, t, r, b = (int(round(v)) for v in box)
    l, t, r, b = max(0, l), max(0, t), min(W, r), min(H, b)
    if r - l < 2 or b - t < 2:
        return None
    if img is not None:
        mask = _on_its_patch(mask, img, (l, t, r, b))
    h = b - t
    above = max(3, h // 3)
    y0, y1 = max(0, t - above), min(H, b + above)
    w = r - l
    data = mask.crop((l, y0, r, y1)).tobytes()
    rows = [data.find(b"\xff", y * w, (y + 1) * w) >= 0 for y in range(y1 - y0)]
    share = lambda ab: min(ab[1], b - y0) - max(ab[0], t - y0)
    on = [ab for ab in _runs(rows, 2) if share(ab) > 0]
    if not on:
        return None
    best = max(on, key=share)
    top, bottom = y0 + best[0], y0 + best[1]
    tall = bottom - top
    beside = max(8, 2 * tall)
    x0, x1 = max(0, l - beside), min(W, r + beside)
    columns = mask.crop((x0, top, x1, bottom)).resize((x1 - x0, 1), Image.BOX).tobytes()
    reach = [ab for ab in _runs([c > 0 for c in columns], max(2, int(0.45 * tall))) if ab[1] > l - x0 and ab[0] < r - x0]
    if not reach:
        return None
    return x0 + reach[0][0], top, x0 + reach[-1][1], bottom


def missed_lines(img, lines, reported):
    """The text the OCR did not list and the model named (translator.EXTRA_RULES), as lines to draw:
    [(the lines of a block, its translation, how the model says it is set or None), ...]. lines: what the OCR
    listed. reported: the model's blocks, each with .lines [((left, top, right, bottom), text), ...], .translation
    and .align.

    Each line is set on the ink that is there (settle). A block is taken only when every line of it stands on ink
    and on none of the lines that are there already (the OCR's, or one taken before it: named twice). A line cut
    through by the top or the bottom of the picture is left out (half a line cannot be read for sure, and has no
    room to be written in); its block is taken with its other lines, when it has any. The new lines are numbered
    on from the OCR's."""
    mask = ink_mask(img)
    picture = img.convert("RGB")
    height = img.size[1]
    there = [l.box for l in lines]
    number = max((l.id for l in lines), default=-1) + 1

    def listed(box, boxes):  # is half of it or more, from left to right, covered by lines on its row?
        x0, y0, x1, y1 = box
        spans = sorted((max(x0, o[0]), min(x1, o[2])) for o in boxes
                       if 2 * (min(y1, o[3]) - max(y0, o[1])) >= max(1, min(y1 - y0, o[3] - o[1])))
        total, upto = 0, x0
        for a, b in spans:
            if b > max(a, upto):
                total += b - max(a, upto)
                upto = b
        return 2 * total >= max(1, x1 - x0)

    taken = []
    for block in reported:
        new = []
        for box, text in block.lines:
            at = settle(mask, box, picture)
            if at is not None and (at[1] <= 0 or at[3] >= height):
                continue
            if at is None or listed(at, there + [n.box for n in new]):
                new = None
                break
            new.append(OcrLine(number + len(new), text, at))
        if new:
            number += len(new)
            there += [n.box for n in new]
            taken.append((new, block.translation, getattr(block, "align", None)))
    return taken


def where_text_is(img, lines):
    """For a picture whose text the engines here cannot read (see is_foreign: Japanese, Korean and the like with no
    pack for them installed), the lines to go by. Its words are read by the model, from the picture; what is wanted
    of the OCR is where the lines are. `lines` are what an engine made of it: scraps, their characters wrong.
    Where those cover the text (Japanese, as the Chinese engine sees it) they are the lines. Where they leave much
    of it out (Korean: a few scraps of the first line and nothing of the next), the lines are told by the picture's
    ink instead, each with no text to it: nobody has to install a pack for the translation to stand where the
    text stood."""
    ink = _ink_lines(img)

    def covered(box):  # do the engine's lines lie over half of this stretch or more?
        x0, y0, x1, y1 = box
        spans = sorted((max(x0, l.box[0]), min(x1, l.box[2])) for l in lines
                       if min(y1, l.box[3]) - max(y0, l.box[1]) >= 0.5 * (y1 - y0))
        total, upto = 0, x0
        for a, b in spans:
            if b > max(a, upto):
                total += b - max(a, upto)
                upto = b
        return 2 * total >= x1 - x0

    wide = sum(box[2] - box[0] for box in ink)
    if not ink or 10 * sum(box[2] - box[0] for box in ink if covered(box)) >= 7 * wide:
        return lines
    return [OcrLine(i, "", box) for i, box in enumerate(ink)]


# Common English words: the words of everyday text, of buttons and of menus. They tell English from the other languages
# that are written in the same plain letters (German, Spanish, French, Italian, Portuguese, Dutch, Indonesian without
# an accent in sight), which "nearly all letters are plain ones" could not. Endings are taken off before a word is
# looked up (see _english_word), so "changes", "saved" and "running" need no entry of their own.
_ENGLISH = frozenset("""
a able about above accept access account across act action active activity actual add address admin advanced after
again against age ago agree ahead air album alert all allow almost alone along already also although always am among
amount an and animal another answer any anyone anything app appear apple application apply approve april are area arm
around arrive arrow art article as ask at attach attention audio august author auto automatic available average avoid
away baby back background backup bad bag balance ball bank bar base basic battery be beautiful became because become
bed been before began begin behind being believe below best better between beyond big bill billing bit black block
blog blue board boat body bold book bookmark border both bottom box boy branch brand break bring broken brother
brought brown browse browser budget bug build built business busy but button buy by cache calendar call came camera
can cancel cannot car card care carry cart case cat catch category cause cell center central century certain chance
change channel chapter character charge chart chat cheap check child children choice choose circle city class clean
clear click client clipboard clock close cloud code coffee cold collect color column come comment common community
company compare complete computer condition confirm connect connection consider contact contain content continue
control cookie cool copy copyright corner correct cost could count country couple course cover create credit cross
current cursor custom customer cut daily dark dashboard data database date day dead deal dear december decide deep
default delay delete deliver delivery demo describe description design desk desktop detail develop developer device
dialog did die difference different difficult digital direct direction disable disconnect discount discover disk
display distance do document does dog done door double down download draft drag draw dream drink drive driver drop
dry due during each ear early earth east easy eat edge edit editor education effect eight either else email empty
enable end energy engine english enjoy enough enter entire entry equal error escape even evening event ever every
everyone everything exact example except exchange exist exit expand expect experience expire explain explore export
extra eye face fact fail failure fall false family far fast father favorite feature february fee feed feedback feel
feet few field file fill filter final find fine finish fire first fish fit five fix flag flat floor flow fly focus
folder follow font food foot for force forget form format forward found four fox frame free fresh friday friend from
front full fun function future gallery game garden gave general get gift girl give glass go goal gold gone good got
government grant great green grid ground group grow guess guest guide had hair half hand handle happen happy hard has
have he head header health hear heard heart heat heavy height held hello help her here hi hidden hide high him his
history hit hold home hope horse host hot hour house how however huge human hundred icon idea if ignore image import
important improve in include increase index info information input inside insert install instead interest internet
into invalid invite is island issue it item its january job join jump june july just keep kept key keyboard kid kind
king knew know known label land language laptop large last late later latest launch law lay lazy lead learn least
leave left leg legal length less let letter level library license life light like limit line link list listen little
live load local location lock log login logout long look lose loss lost lot loud love low machine made mail main
make man manage manager manual many map march mark market master match material matter may maybe me mean measure
media meet member memory menu merge message method middle might mile million mind mine minute miss missing mobile
mode model modern modify moment monday money monitor month moon more morning most mother mountain mouse move movie
much music must mute my name near need network never new news next nice night nine no none nor normal north not note
nothing notice notification november now number object ocean october of off offer office offline often oh oil ok
okay old on once one online only open operation option or orange order organize original other our out output outside
over overview own owner pack package page paid paint pair panel paper parent part partner party pass password past
paste path pause pay payment people per percent perfect perhaps period permission person phone photo pick picture
piece pin place plain plan plant play player please plugin plus point policy pool poor popular popup position
possible post power practice prefer preference premium present press preview previous price print printer privacy
private probably problem process produce product profile program progress project promise protect provide public
publish pull purchase purple push put quality question queue quick quiet quit quite quote race radio rain random
range rate rather reach read reader ready real really reason receive recent recommend record red redo reduce refresh
region register regular reject release reload remain remember remind remote remove rename repair repeat replace
reply report repository request require reset resize resolve resource rest restart restore result resume retry return
review rich right ring rise river road rock role room root round row rule run sad safe said sale same sample saturday
save saw say scale scan schedule school science score screen screenshot script scroll sea search season second secret
section secure security see seem seen select sell send sense sentence separate september series serious server
service session set setting setup seven several shadow shall shape share she sheet ship shop short shortcut should
show shut side sign signal silver similar simple since sing single sister sit site six size skip sky sleep slide
slow small smart snow so social soft software sold solid solution some someone something sometimes son song soon
sorry sort sound source south space speak special speed spell spend split sport spring square stand standard star
start state statement station status stay step still stock stop storage store story street strong student study
style subject submit subscribe success successful such suggest summary summer sun sunday support sure surface
surprise switch symbol sync system tab table tablet tag take talk target task tax teach teacher team tell template
ten term test text than thank thanks that the their them theme then there these they thing think third this those
though thought thousand three through throw thursday ticket time tip title to today together told tomorrow too took
tool top topic total touch toward town track trade train transfer translate translation translator trash travel tree
trend trial trip trouble true trust try tuesday turn tutorial two type under undo unit unknown unless unlock until up
update upgrade upload upon us use used useful user username usual valid value various verify version very video view
viewer visible visit voice volume wait walk wall want warm warning was watch water wave way we weather web website
wednesday week weight welcome well went were west what wheel when where whether which while white who whole whose
why wide width wife wild will win wind window windows winter wish with within without woman women wonder wood word
work world worry worse worst would write writer written wrong year yellow yes yesterday yet you young your zero zone
zoom
ability absolute academic accident according achieve actually adapt addition adjust adult advantage advice affect
afraid afternoon agency agent agreement aid aim airport alarm alive alphabet alternative amazing ancient angle angry
announce annual anybody anyway anywhere apart apartment apologize appearance appointment appreciate approach
appropriate architecture argue argument army arrange arrest arrival aside asleep aspect assign assist assistant assume
attack attempt attend attitude attract audience authority awake award aware awful bake band bath bathroom beach bear
beat beauty bedroom beer bell belong belt bench bend benefit beside bet bicycle bike bin bird birth birthday bite
bitter blame blank blind blood blow boil bomb bone bonus boot bore born borrow boss bother bottle bowl brain brave
bread breakfast breath breathe brick bridge brief bright broad brush bubble bucket bunch burn bus bush butter cabinet
cable cake calculate calm camp campaign candidate candy cap capable capacity capital captain capture career careful
carpet cash castle celebrate cent ceremony chain chair challenge champion cheese chemical chest chicken chief chip
chocolate church cinema citizen claim classic classroom clever climate climb clothes club clue coach coast coat coin
collection college combine comfort comfortable command commercial commit committee communicate communication compete
competition complain complex component concept concern concert conclusion conference confidence configuration conflict
confuse congratulations consequence constant construction contest context contract contribute convert conversation
cook corn corporate council counter county courage court cousin cow crash crazy cream creative crime crisis critical
crop crowd cry culture cup curious currency curve cycle damage dance danger dangerous daughter debate debt decade
decision declare decline decrease define definitely definition degree demand department depend deposit depth desert
deserve desire destroy determine diagram diet dig dinner dirty disappear disaster discuss discussion disease dish
dismiss distribute district divide doctor dollar domain doubt dozen drama dress dust duty earn economy educate
efficient effort egg election electric electronic element elevator emergency emotion emphasis employ employee
encourage enemy engineer enormous ensure entertainment environment episode equipment essay essential establish
estimate evaluate evidence evil exam examine excellent exciting excuse executive exercise exhibition expense expensive
experiment expert explanation express extend extension extreme fabric factor factory fair faith familiar famous fan
fancy farm farmer fashion fat fault fear feeling fellow female fence festival fiction fight figure film finance
financial finger firm flash flight float flood flour flower fold foreign forest forever forgive fork formal fortune
foundation freedom freeze frequent fridge frog fruit fuel fund funny furniture gain gap garage gas gate gather
generate generation gentle giant global glove goat god golf grade grain grand grandfather grandmother grass grateful
gray grey grocery growth guarantee guard guilty guitar gun guy habit hall hammer hang happiness harm hat hate headline
heaven hell hero highlight highway hill hire hole holiday honest honor hospital hotel household housing humor hungry
hunt hurry hurt husband ice ideal identify identity ill illegal illustrate imagine immediate impact impossible impress
impression incident income independent indicate individual industry infant inform initial injury innocent insect
insist inspect instance institution instruction instrument insurance intelligent intend intention internal
international interview introduce introduction invent invest investigate investment iron jacket jail jam jeans jewelry
joke journal journey joy judge juice junior jury justice kick kill kiss kitchen knee knife knock knowledge lab lack
lady lake lamp landscape lane laugh layer leader leaf league lean leather lecture lemon lend lesson liberty lie lift
lip liquid literature loan logic lonely loose lord lover luck lucky lunch lung magazine magic maintain major majority
male mall manner manufacture margin marriage marry mass massive math mayor meal meaning meat mechanic medical medicine
medium mental mention mess metal meter midnight military milk mineral minimum minister minor minority mirror mistake
mix mixture moral mostly motion motor mouth mud muscle museum mystery nail narrow nation national native natural
nature navigate nearby nearly neat necessary neck negative neighbor neither nerve nervous net nobody nod noise noon
nose novel nowhere nuclear nurse nut obey obtain obvious occasion occur odd officer official onion opinion opponent
opportunity oppose opposite ordinary organization origin otherwise ought ourselves oven overall owe pace pain palace
pale pan pants parallel park parking participate particular passage passenger passion patient pattern peace pen pencil
pension pepper perform performance permanent permit personal persuade pet philosophy phrase physical piano pie pig
pile pilot pink pipe pitch pizza planet plastic plate platform pleasant pleasure plenty pocket poem poet poetry poison
pole police polite political politics pollution pop population port portion positive possess possibility pot potato
pound pour poverty powder powerful prayer predict pregnant prepare presence president pressure pretend pretty prevent
pride priest primary prince princess principle prior priority prison prize procedure profession professional professor
profit promote proof proper property proposal propose prospect protection protest proud prove psychology pump punish
pupil pure purpose pursue qualify quantity quarter quarterly queen rabbit rail rainforest raise rank rapid rare raw
react reaction reality realize receipt recipe recognize recover recycle refer reference reflect reform refuse regard
regret relate relation relationship relative relax relief religion rely rent represent representative reputation
rescue research reserve resident resist resolution respect respond response responsibility responsible restaurant
restrict retire reveal revenue reward rhythm rice ride rid risk rival roll roof rope rough route routine royal rub
rubber ruin rural rush sack sacrifice sail salad salary salt sand satisfy sauce saver scared scene scheme scholar
scientist scissors scream seat secretary seed seek seldom self senior sensitive sequence servant settle severe sew
shade shake shame sharp shave sheep shelf shell shelter shift shine shirt shock shoe shoot shoulder shout shower sick
sight silence silent silk silly sink sir skill skin skirt slave slice slight slip slope smell smile smoke smooth snake
soap society sock soil soldier solve somebody somehow somewhat somewhere soul soup sour spare species specific speech
spirit spite spoon spot spread spreadsheet staff stage stair stamp stare steal steam steel stick stomach stone storm
straight strange stranger strategy stream strength stress stretch strict strike string strip stroke structure struggle
stuff stupid substance succeed sudden suffer sugar suit suitable sum sunlight super supply suppose supreme surround
survey survive suspect swear sweep sweet swim swing sword tail tale talent tall tank tap tape taste tea tear technical
technique technology teenager telephone television temperature temple temporary tend tension tent terrible territory
theater theory therefore thick thin threat throat thumb thus tie tight tiny tire tired tissue toe toilet tomato tone
tongue tonight tooth tough tour tourist towel tower toy tradition traffic transform transport trap treasure treat
treatment trick troop truck truth tube tune tunnel twice twin typical ugly uncle understand uniform union unique
universe university unusual upper upset urban urge usually vacation valley valuable variety vast vegetable vehicle
victim victory village violence virus vision vital vote wage wake wander war warn wash waste weak wealth weapon wear
wedding weekend weird wet wheat whisper widow willing wine wing wire wise witness wolf wool worth wound wrap yard yell
youth
ain aren couldn didn doesn don hadn hasn haven isn shouldn wasn weren won wouldn
""".split())
# Words that other languages written in plain letters use all the time, and English does not: with one of them in
# it a text is not English, whatever else it holds (French and Spanish share much of their vocabulary with English:
# "Messages et notifications", "Options de configuration")
_NOT_ENGLISH = frozenset("""
de le les et une dans avec vous nous sur los las una por para que der das und ist nicht ein eine auf sich auch nach
wir ich oder gli della delle nel nella sono questo anche uma nao voce isso mais het een niet voor zijn ook naar maar
deze yang untuk dengan tidak akan pada juga saya anda atau itu
""".split())


def _english_word(word):
    """Is this word (in small letters) a common English one, as it stands or with a common ending taken off?"""
    if word in _ENGLISH:
        return True
    for ending, put in (("ies", ("y",)), ("es", ("", "e")), ("s", ("",)), ("ed", ("", "e")), ("ing", ("", "e")), ("ly", ("",))):
        stem = word[:-len(ending)]
        if word.endswith(ending) and len(stem) >= 3:
            if any(stem + more in _ENGLISH for more in put):
                return True
            if ending in ("ed", "ing") and len(stem) >= 4 and stem[-1] == stem[-2] and stem[:-1] in _ENGLISH:
                return True  # stopped, running
    return False


def is_english(lines):
    """The English engine's output looks like English: at least two words, almost all letters plain ones (French or
    German accents make it return False), none of the words that other languages in plain letters use all the time,
    and more of its words common English ones than not. Words of two letters are counted only when there are no
    longer ones: "no", "me", "is", "in" are words of many languages."""
    text = " ".join(l.text for l in lines)
    letters = [c for c in text if c.isalpha()]
    words = [w.lower() for w in re.findall(r"[A-Za-z]{2,}", text)]
    if len(words) < 2 or sum(c.isascii() for c in letters) < 0.97 * max(1, len(letters)):
        return False
    if any(w in _NOT_ENGLISH for w in words):
        return False
    weighed = [w for w in words if len(w) >= 3] or words
    return sum(_english_word(w) for w in weighed) > len(weighed) / 2
