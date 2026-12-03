"""A block of code keeps its lines as they are: only the lines that are translated are written anew.

A model gives a block of code as one block, its translation line by line: the comments translated, the code
copied as it stands. The layout wrote the whole of it anew, as it does a paragraph: every line from the left end
of the block, in the typeface of running text. The code lost its indentation, which in Python is its meaning, its
typeface and the colours of its words. (Seen 2026-12-03 on a capture of a public page of documentation.)

Now, where a translation comes line by line, in as many lines as the block has rows, and some of those lines say
what their rows say already: each row is taken by itself. A row that says the same is left as the picture has it:
not covered, not written. A row that is translated (a comment) is written where that row stood, from where it
began. A block all of whose lines are translated, and one whose lines do not match its rows, are set as before.

1. a comment over three lines of code: the code is untouched, pixel for pixel; the comment is translated in place
2. a comment set in among the code: it begins where it began
3. rows the OCR gives in pieces, with a sign misread: untouched all the same
   ... and the sign before a comment (#, or the prompt of a session), where the OCR cuts it off its line, stands
   once: the picture's own, not the translation's beside it
4. what is set as before: a list all of whose lines are translated; a translation with another number of lines

No request and no OCR: the lines are given as the OCR gives them."""
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import gdi_text
import render
from ocr_win import OcrLine

PAGE, BOX, RIM, INK, NOTE = (255, 255, 255), (248, 248, 248), (170, 204, 153), (51, 51, 51), (176, 64, 48)


class Face:
    """A font of a given face (the program's own drawing takes the faces of running text only)."""

    def __init__(self, size, face="Consolas", weight=400):
        self.size = size
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)


CODE = Face(14)


def code_page(rows):
    """rows: (text, colour). A box of code, one row under the other, each from the box's left, its spaces kept.
    -> (the picture, its lines: one for a row, as tight as its ink)"""
    bare = Image.new("RGB", (640, 60 + 22 * len(rows)), PAGE)
    ImageDraw.Draw(bare).rectangle((30, 20, 610, 40 + 22 * len(rows)), fill=BOX, outline=RIM)
    items = [(40, 46 + 22 * n, text, CODE, colour) for n, (text, colour) in enumerate(rows)]
    page = gdi_text.draw(bare, items)
    lines = [OcrLine(n, text.strip(), ImageChops.difference(gdi_text.draw(bare, [item]), bare).getbbox()) for n, (item, (text, _)) in enumerate(zip(items, rows))]
    return page, lines, bare


def untouched(out, page, box):
    band = (box[0] - 2, box[1] - 1, box[2] + 2, box[3] + 1)
    return ImageChops.difference(out.crop(band), page.crop(band)).getbbox() is None


def ink_left(out, bare, box):
    band = (0, box[1] - 3, out.width, box[3] + 4)
    diff = ImageChops.difference(out.crop(band), bare.crop(band)).convert("L").point(lambda v: 255 if v > 40 else 0)
    return diff.getbbox()[0] if diff.getbbox() else None


# 1 ---- a comment over three lines of code
rows = [("# Strategy:  Iterate over a copy", NOTE), ("for user, status in users.copy().items():", INK), ("    if status == 'inactive':", INK), ("        del users[user]", INK)]
page, lines, bare = code_page(rows)
assert lines[2].box[0] - lines[1].box[0] >= 20 and lines[3].box[0] - lines[2].box[0] >= 20, "(the code is not set in: nothing is checked) %r" % ([l.box for l in lines],)
said = "# 策略：遍历副本\nfor user, status in users.copy().items():\n    if status == 'inactive':\n        del users[user]"
parts = []
out = render.render_translation(page, lines, [NS(line_ids=[0, 1, 2, 3], translation=said)], {}, lang="zh", parts=parts)
for n in (1, 2, 3):
    assert untouched(out, page, lines[n].box), "a line of code the translation leaves as it is was written anew: %r now begins at %s, it began at %d (its typeface and its indentation are gone)" % (
        rows[n][0], ink_left(out, bare, lines[n].box), lines[n].box[0])
assert not untouched(out, page, lines[0].box), "the comment is not translated"
assert abs(ink_left(out, bare, lines[0].box) - lines[0].box[0]) <= 3, "the translated comment begins at %s; the comment began at %d" % (ink_left(out, bare, lines[0].box), lines[0].box[0])
assert [text for part in parts for _, _, text, _ in part["lines"]] == ["# 策略：遍历副本"], [[l[2] for l in p["lines"]] for p in parts]
print("1 OK a comment over three lines of code: the code is untouched, the comment is translated where it stood")

# 2 ---- a comment set in among the code
rows = [("for user in users:", INK), ("    # Skip the inactive ones", NOTE), ("    if not user.active:", INK), ("        continue", INK)]
page, lines, bare = code_page(rows)
said = "for user in users:\n    # 跳过未激活的用户\n    if not user.active:\n        continue"
out = render.render_translation(page, lines, [NS(line_ids=[0, 1, 2, 3], translation=said)], {}, lang="zh")
assert all(untouched(out, page, lines[n].box) for n in (0, 2, 3)), "lines of code were written anew"
assert not untouched(out, page, lines[1].box) and abs(ink_left(out, bare, lines[1].box) - lines[1].box[0]) <= 3, \
    "a comment set in among the code begins at %s; it began at %d" % (ink_left(out, bare, lines[1].box), lines[1].box[0])
print("2 OK a comment set in among the code is translated from where it began; the code about it is untouched")

# 3 ---- rows in pieces, a sign misread
rows = [("# Strategy:  Create a new collection", NOTE), ("active_users = {}", INK), ("for user, status in users.items():", INK)]
page, lines, bare = code_page(rows)
a = lines[1].box
pieces = [OcrLine(1, "active_users", (a[0], a[1], a[0] + 96, a[3]), before=3), OcrLine(3, "—", (a[0] + 104, a[1] + 5, a[0] + 111, a[1] + 7), after=1, before=4),
          OcrLine(4, "{ }", (a[0] + 119, a[1], a[2], a[3]), after=3)]
given = [lines[0], *pieces, OcrLine(2, "for user, status in users. iterns():", lines[2].box)]      # (a space too many, and two letters misread)
said = "# 策略：创建新集合\nactive_users = {}\nfor user, status in users.items():"
out = render.render_translation(page, given, [NS(line_ids=[0, 1, 3, 4, 2], translation=said)], {}, lang="zh")
assert untouched(out, page, lines[1].box) and untouched(out, page, lines[2].box), "a line of code the OCR gave in pieces, or with a sign misread, was written anew"
assert not untouched(out, page, lines[0].box), "the comment is not translated"
print("3 OK a line of code the OCR gives in pieces, a sign of it misread, is untouched all the same")

# 3b ---- the sign of a comment, cut off its line by the OCR, stands once
rows = [("# Strategy:  Iterate over a copy", NOTE), ("for user, status in users.copy().items():", INK), (">>> # Measure some strings:", NOTE), (">>> words = ['cat', 'window']", INK)]
page, lines, bare = code_page(rows)


def cut(n, ids, texts):
    """Row n as the OCR gives it when it cuts it into stretches (texts: the pieces of the row, in order; the row is
    in a typeface of one width, so a piece drawn after as many spaces as stand before it is where it is in the row)."""
    row, base, made, at = rows[n][0], 46 + 22 * n, [], 0
    for i, text in zip(ids, texts):
        at = row.index(text, at)
        made.append(OcrLine(i, text, ImageChops.difference(gdi_text.draw(bare, [(40, base, " " * at + text, CODE, INK)]), bare).getbbox()))
        at += len(text)
    for one, two in zip(made, made[1:]):
        one.before, two.after = two.id, one.id
    return made


first = cut(0, (0, 10), ("#", "Strategy:  Iterate over a copy"))
third = cut(2, (2, 11, 12), (">>>", "#", "Measure some strings:"))
given = [*first, lines[1], *third, lines[3]]
said = "\n".join(["# 策略：遍历副本", "for user, status in users.copy().items():", ">>> # 测量一些字符串：", ">>> words = ['cat', 'window']"])
parts = []
out = render.render_translation(page, given, [NS(line_ids=[0, 10, 1, 2, 11, 12, 3], translation=said)], {}, lang="zh", parts=parts)
written = {part["key"]: "".join(text for _, _, text, _ in part["lines"]) for part in parts}
assert len(written) == 2, written
for sign in (first[0], third[0], third[1]):
    # (each sign once: either the picture's own is left standing and the translation does not write it, or it is covered with its line and written)
    text = next(text for key, text in written.items() if set(key) & {sign.id, sign.before})
    stands, again = untouched(out, page, sign.box), sign.text in text
    assert stands != again, "the sign %r of a comment, which the OCR cut off its line: %s (written: %r)" % (
        sign.text, "it stands in the picture and is written a second time beside it" if stands else "it is covered and not written", text)
assert untouched(out, page, first[0].box) and untouched(out, page, third[0].box), "a sign before the line, which is the picture's, was covered"
assert untouched(out, page, lines[1].box) and untouched(out, page, lines[3].box), "lines of code were written anew"
print("3b OK the sign of a comment, cut off its line by the OCR, stands once: the picture's own; the translation's is left out")

# 4 ---- what is set as before
rows = [("Open the settings", INK), ("Choose a language", INK), ("Restart the program", INK)]
page, lines, bare = code_page(rows)
parts = []
render.render_translation(page, lines, [NS(line_ids=[0, 1, 2], translation="打开设置\n选择语言\n重新启动程序")], {}, lang="zh", parts=parts)
assert len(parts) == 1 and len(parts[0]["lines"]) == 3, "a list all of whose lines are translated is no longer set as one block: %r" % ([(p["key"], len(p["lines"])) for p in parts],)
rows = [("# Strategy:  Iterate over a copy", NOTE), ("for user, status in users.copy().items():", INK), ("    del users[user]", INK)]
page, lines, bare = code_page(rows)
parts = []
render.render_translation(page, lines, [NS(line_ids=[0, 1, 2], translation="# 策略：遍历副本\nfor user, status in users.copy().items(): del users[user]")], {}, lang="zh", parts=parts)
assert len(parts) == 1, "a translation with another number of lines than the block has rows is not set as one block: %r" % ([p["key"] for p in parts],)
print("4 OK a list all of whose lines are translated, and a translation with another number of lines, are set as before")
print("ALL OK")
