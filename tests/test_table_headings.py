"""The heading of a column of numbers ends where the numbers end: it is set at the right, as they are.

In a table the numbers of a column are set at the right, and so is the heading over them: all end at one place.
The cells of a row are items of a row to the layout, and an item of a row began where it began in the picture,
whatever it was: a heading longer in the translation than in the source ran on to the right, past the end of its
numbers and up to the next heading, and a long one was made small to fit before that. (Seen 2026-12-04 on a table
made to try the program on: "Unit Price" ended 40 pixels past its numbers; "Amount", with the next heading close
after it, came back a size smaller than the headings beside it.)

Now an item of a row that ends where two items above or below it end, which begin elsewhere than it does, is set
at the right (render._column_end): its translation ends where it ended, and runs back to the left as far as the
item before it leaves room. An item that begins where another of its column begins is text at the left, as before.

1. the headings of three columns of numbers end where they ended; the headings of the columns of text begin
   where they began; all are of one size and none runs into the next. With cells as the OCR gives them (the
   stretches of one line of a row) and as lines each by itself (text the model lists)
2. into a language whose words are shorter the same
3. a row of items that are no columns (a bar of links over text) is as before: each begins where it began

No request and no OCR: the table is drawn by Windows itself and its cells given as the OCR gives them."""
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import gdi_text
import render
from ocr_win import OcrLine

WHITE, BAND, INK, GREY = (255, 255, 255), (244, 246, 250), (31, 35, 40), (107, 117, 135)


class Face:
    def __init__(self, size, weight=400, face="Segoe UI"):
        self.size = size
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)
        self.weight = True if weight >= 700 else gdi_text.SEMIBOLD if weight >= 600 else False

    def width(self, text):
        return gdi_text._width(text, self.size, self.weight, "Segoe UI")


# (where a column begins when it is set at the left, where it ends when it is set at the right)
COLUMNS = [("left", 40), ("left", 300), ("right", 560), ("right", 700), ("right", 880), ("left", 930)]
HEAD = ["Artikel", "Lager", "Menge", "Preis", "Betrag", "Zustand"]
BODY = [["Kopierpapier A4", "Hamburg", "1.240", "5.900", "7.316.000", "Normal"],
        ["Funkmaus M2", "Bremen", "36", "18.500", "666.000", "Knapp"],
        ["Versandkarton", "Kiel", "8.400", "420", "3.528.000", "Normal"]]


def table(linked):
    """-> (the picture, its lines, the ids of the headings)"""
    bare = Image.new("RGB", (1100, 300), WHITE)
    ImageDraw.Draw(bare).rectangle((24, 30, 1076, 70), fill=BAND)
    head, body = Face(16, 600), Face(17, 400)
    items = []
    for r, texts in enumerate([HEAD] + BODY):
        face, base = (head, 56) if r == 0 else (body, 56 + 50 * r)
        for (how, at), text in zip(COLUMNS, texts):
            items.append((at if how == "left" else at - face.width(text), base, text, face, GREY if r == 0 else INK))
    img = gdi_text.draw(bare, items)
    lines = []
    for n, item in enumerate(items):
        box = ImageChops.difference(gdi_text.draw(bare, [item]), bare).getbbox()
        first, last = n % 6 == 0, n % 6 == 5
        lines.append(OcrLine(n, item[2], box, after=None if first or not linked else n - 1, before=None if last or not linked else n + 1))
    return img, lines


def drawn(img, lines, said, lang):
    """-> {the id of a heading: (where its ink begins, where it ends, its size)}"""
    blocks = [NS(line_ids=[i], translation=said[i] if i < 6 else lines[i].text) for i in range(len(lines))]
    parts = []
    out = render.render_translation(img, lines, blocks, {}, lang=lang, parts=parts)
    bare = Image.new("RGB", img.size, WHITE)
    got = {}
    for part in parts:
        x, base, text, font = part["lines"][0]
        ink = ImageChops.difference(gdi_text.draw(bare, [(x, base, text, font, INK)]), bare).getbbox()
        got[part["key"][0]] = (ink[0], ink[2], font.size, len(part["lines"]))
    return got, out


def check(got, lines, name):
    assert sorted(got) == list(range(6)), "%s: the headings that were written: %r" % (name, sorted(got))
    for i, (how, _) in enumerate(COLUMNS):
        was, (x0, x1, size, rows) = lines[i].box, got[i]
        assert rows == 1, "%s: the heading %r is written in %d lines" % (name, HEAD[i], rows)
        if how == "right":
            assert abs(x1 - was[2]) <= 2, "%s: the heading %r of a column of numbers ended at %d and its translation ends at %d: no longer over the end of its numbers" % (name, HEAD[i], was[2], x1)
        else:
            assert abs(x0 - was[0]) <= 2, "%s: the heading %r of a column of text began at %d and its translation begins at %d" % (name, HEAD[i], was[0], x0)
    sizes = {got[i][2] for i in range(6)}
    assert len(sizes) == 1, "%s: the six headings are written in sizes %r" % (name, sorted(got[i][2] for i in range(6)))
    for i in range(5):
        assert got[i][1] + 6 <= got[i + 1][0], "%s: the heading %r ends at %d and the next begins at %d" % (name, HEAD[i], got[i][1], got[i + 1][0])


# 1 ---- longer words
for linked in (True, False):
    img, lines = table(linked)
    got, _ = drawn(img, lines, ["Item", "Warehouse", "Quantity", "Unit price", "Amount", "Condition"], "en")
    check(got, lines, "cells as stretches of a line" if linked else "cells as lines by themselves")
print("1 OK the headings of the columns of numbers end where they ended, those of the columns of text begin where they began; one size, none into the next")

# 2 ---- shorter words
for linked in (True, False):
    img, lines = table(linked)
    got, _ = drawn(img, lines, ["品名", "仓库", "数量", "单价", "金额", "状态"], "zh")
    check(got, lines, "into Chinese, " + ("stretches" if linked else "lines"))
print("2 OK the same into a language whose words are shorter")

# 3 ---- a bar of links is no table
bare = Image.new("RGB", (1100, 300), WHITE)
face, body = Face(16, 400), Face(17, 400)
links = [(40, "Übersicht"), (170, "Berichte"), (300, "Rechnungen"), (450, "Einstellungen")]
rows = [(120, "Hier sehen Sie alle Lieferungen des Monats auf einen Blick."), (160, "Jede Zeile lässt sich öffnen und bearbeiten."),
        (200, "Änderungen werden sofort gespeichert.")]
items = [(x, 56, text, face, INK) for x, text in links] + [(40, base, text, body, INK) for base, text in rows]
img = gdi_text.draw(bare, items)
lines = []
for n, item in enumerate(items):
    box = ImageChops.difference(gdi_text.draw(bare, [item]), bare).getbbox()
    lines.append(OcrLine(n, item[2], box, after=n - 1 if 0 < n < 4 else None, before=n + 1 if n < 3 else None))
said = ["Overview", "Reports", "Invoices", "Settings", "Here you see all deliveries of the month at a glance.", "Every row can be opened and edited.", "Changes are saved at once."]
parts = []
render.render_translation(img, lines, [NS(line_ids=[i], translation=t) for i, t in enumerate(said)], {}, lang="en", parts=parts)
for part in parts:
    i = part["key"][0]
    if i < 4:
        x, base, text, font = part["lines"][0]
        ink = ImageChops.difference(gdi_text.draw(bare, [(x, base, text, font, INK)]), bare).getbbox()
        assert abs(ink[0] - lines[i].box[0]) <= 2, "the link %r of a bar began at %d and its translation begins at %d" % (links[i][1], lines[i].box[0], ink[0])
print("3 OK a bar of links over text is as before: each link begins where it began")
print("ALL OK")
