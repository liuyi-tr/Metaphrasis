"""Text and positions from the built-in Windows OCR (Windows.Media.Ocr)."""
import asyncio
import math
import re
from dataclasses import dataclass

from PIL import Image, ImageChops, ImageStat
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

    lines = []
    for line in result.lines:
        rects = [straight(w.bounding_rect) for w in line.words]
        text = line.text.strip()
        if not rects or not text:
            continue
        boxes = [(max(0, math.floor(r[0] / factor)), max(0, math.floor(r[1] / factor)),
                  min(img.width, math.ceil(r[2] / factor)), min(img.height, math.ceil(r[3] / factor))) for r in rects]
        row = []
        for text, part, frame in _stretches([w.text for w in line.words], boxes, text, _frames(img, boxes)):
            x0, y0, x1, y1 = min(b[0] for b in part), min(b[1] for b in part), max(b[2] for b in part), max(b[3] for b in part)
            if x1 > x0 and y1 > y0:
                row.append(OcrLine(len(lines) + len(row), text, (x0, y0, x1, y1), frame))
        for a, b in zip(row, row[1:]):
            a.before, b.after = b.id, a.id
        lines += row
    return lines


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

    frames = []
    for bx0, by0, bx1, by1 in boxes:
        x0, y0, x1, y1 = bx0 - left, by0 - top, bx1 - left, by1 - top
        reach, least = max(6, round(1.1 * (y1 - y0))), max(8, round(0.6 * (x1 - x0)))
        sx0, sx1 = max(0, x0 - 3), min(w, x1 + 3)
        above = next(((y, found) for y in range(y0 - 1, max(-1, y0 - reach - 1), -1) for found in [run(y, sx0, sx1, least)] if found), None)
        below = next(((y, found) for y in range(y1, min(h, y1 + reach)) for found in [run(y, sx0, sx1, least)] if found), None)
        frame = None
        if above and below and abs(above[1][0] - below[1][0]) <= 4 and abs(above[1][1] - below[1][1]) <= 4:
            ya, yb = above[0], below[0]
            a, b = min(above[1][0], below[1][0]), max(above[1][1], below[1][1])
            # (a patch of colour behind the words, not a line round them, goes on above and below the rows right
            # against this word: all of it is the frame. Else each word on it would have a frame of its own height)
            most = max(8, round(0.8 * (b - a)))
            while ya > 0 and yb - ya <= 3 * (y1 - y0) + 6 and run(ya - 1, a, b, most):
                ya -= 1
            while yb < h - 1 and yb - ya <= 3 * (y1 - y0) + 6 and run(yb + 1, a, b, most):
                yb += 1
            # (the frame's colour: what its top line is, when that is of one colour all along, as a line drawn or a
            # patch is. The strokes of letters that happen to stand in a row are of many, and are no colour to go by)
            line = [colours[x, ya] for x in range(a, b)]
            line = line[len(line) // 10:len(line) - len(line) // 10] or line
            tone = tuple(sorted(c[k] for c in line)[len(line) // 2] for k in range(3))
            if any(max(c[k] for c in line) - min(c[k] for c in line) > 16 for k in range(3)):
                tone = None
            fx0, fx1 = side(a - 1, -1, ya, yb, yb - ya + 2, tone), side(b, 1, ya, yb, yb - ya + 2, tone)
            if fx0 is not None and fx1 is not None and yb - ya <= 3 * (y1 - y0) + 6:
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
    if kana or ghosts >= max(2, hanzi * 0.1):
        return False
    return hanzi >= 4 and hanzi >= 3 * words


def is_chinese_line(text):
    """One line from the Chinese engine: is it Chinese (with at most a name or a number in it)? Not a line of another
    language, of which that engine reads the letters; not a sign or two that it read as characters beside a word;
    not Japanese."""
    hanzi, words, kana, ghosts = _script_stats(text)
    if kana or ghosts >= max(2, hanzi * 0.34):
        return False
    return (hanzi >= 2 and words == 0) or (hanzi >= 4 and hanzi >= 2 * words)


def not_chinese_already(lines, chinese):
    """The lines of a picture (as the engine for English read them) without those that stand where the engine for
    Chinese reads a line of Chinese. chinese: that engine's lines (Inspection.lines).

    A picture of text in another language often has lines that are in Chinese already: the page's own words round a
    post, the time under it. The engine for English makes scraps of them; the model, which sees the picture, puts the
    Chinese right; and what came back, not being what the engine had read, was taken for a translation and written
    over the line, in another size and weight. Such scraps are no text to be translated: they are left out, and the
    line stays as the picture has it."""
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

    def stands_on(box):
        for x0, y0, x1, y1 in there:
            rows = min(box[3], y1) - max(box[1], y0)
            across = min(box[2], x1) - max(box[0], x0)
            if rows > 0.5 * min(box[3] - box[1], y1 - y0) and across > 0.5 * (box[2] - box[0]):
                return True
        return False

    return [line for line in lines if not stands_on(line.box)]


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


def inspect(img):
    """Look at the selection with the Chinese engine: Chinese or Japanese? Also returns line positions."""
    engine = _engine_for("zh")
    if engine is None:
        return Inspection(False, False, [])
    result, factor = _run(engine, img)
    text = " ".join(line.text for line in result.lines)
    return Inspection(is_chinese_text(text), is_japanese_text(text), _lines_from(result, factor, img))


def looks_chinese(img):
    """Is the selection already Chinese (Chinese engine)?"""
    return inspect(img).chinese


def is_foreign(insp, en_lines):
    """Neither English nor Chinese (likely Japanese, Korean, ...): the English engine finds almost nothing, the Chinese engine finds a lot that doesn't look Chinese.
    The OCR text is unreliable then; only positions are used and the model reads the screenshot.
    """
    if insp is None or insp.chinese:
        return False
    if insp.japanese:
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


def is_english(lines):
    """The English engine's output looks like plain English: at least two words and almost all letters ASCII (French or German accents make it return False)."""
    text = " ".join(l.text for l in lines)
    letters = [c for c in text if c.isalpha()]
    return len(re.findall(r"[A-Za-z]{2,}", text)) >= 2 and sum(c.isascii() for c in letters) >= 0.97 * max(1, len(letters))
