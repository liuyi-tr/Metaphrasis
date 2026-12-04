"""A line the model hands back as it stands is left as the picture has it, also where the OCR misread a letter of it.

A line that is not translated (code, a name, what a command printed) comes back from the model as it stands in the
picture, and nothing is drawn for it: "the translation is the source". That was asked letter for letter. The
OCR's reading of such a line is seldom letter for letter what stands there, and the model, which sees the picture,
hands back what stands there: "Server läuft auf http://localhost:8080" for a line the OCR read as
"Server läuft auf http://10ca1host:8080". So the line was "translated", and was written anew: the same words, in
the typeface of the page's text, in a block of code. (Seen 2026-12-04, with a real request, on the page where "a
line in the block of code was translated": told to leave that line, the model left it, and it was rewritten all
the same.)

Now a line is the source again when its letters are the same once those the OCR takes for one another are taken
for one: l, I, 1 and i; o, 0 and ø; a letter with its mark and without (render._read_otherwise). Not by how much
of the two agrees: a word put into a kindred language agrees with its source as far as a line with three letters
misread does ("Dokumentation" and "Documentation": 0.92; the line above and its misreading: 0.90).

1. the line a command printed, handed back as it stands where the OCR misread it: nothing is drawn, the picture
   is as it was to the pixel; so with the line in one stretch and in the stretches the OCR gives it in
2. the same line translated is written, as before
3. a short word translated into a kindred language is written, as before"""
from types import SimpleNamespace as NS
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import gdi_text
import render
from ocr_win import OcrLine

NIGHT, PALE, GREEN, WHITE, INK = (21, 27, 38), (230, 235, 243), (127, 214, 184), (255, 255, 255), (28, 30, 36)


class Face:
    def __init__(self, size, weight=400, face="Consolas"):
        self.size, self.face = size, face
        self.handle = gdi_text.gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, gdi_text._quality(), 0, face)


def page(in_stretches):
    """A page with a block of code: two commands and what the second printed. -> (the picture, its lines, the id of the last row's first stretch)"""
    bare = Image.new("RGB", (900, 360), WHITE)
    ImageDraw.Draw(bare).rounded_rectangle((40, 110, 860, 250), 12, fill=NIGHT)
    text, code = Face(17, 400, "Segoe UI"), Face(18)
    rows = [(40, 70, ["Öffne ein Terminal und gib die folgenden Befehle ein."], text, INK),
            (64, 150, ["$ zintra init mein-projekt"], code, PALE), (64, 180, ["$ zintra start --port 8080"], code, PALE),
            (64, 210, ["Server", "läuft", "auf", "http://localhost:8080"] if in_stretches else ["Server läuft auf http://localhost:8080"], code, GREEN),
            (40, 310, ["Danach ist die Seite im Browser erreichbar."], text, INK)]
    items, owner = [], []
    for r, (x, base, words, face, ink) in enumerate(rows):
        for word in words:
            items.append((x, base, word, face, ink))
            owner.append(r)
            x += gdi_text._width(word + " ", face.size, False, face.face)
    img = gdi_text.draw(bare, items)
    lines = []
    for n, item in enumerate(items):
        box = ImageChops.difference(gdi_text.draw(bare, [item]), bare).getbbox()
        said = item[2].replace("localhost", "10ca1host")   # (as the OCR read it)
        lines.append(OcrLine(n, said, box, after=n - 1 if n and owner[n - 1] == owner[n] else None, before=n + 1 if n + 1 < len(items) and owner[n + 1] == owner[n] else None))
    return img, lines, [l.id for l, r in zip(lines, owner) if r == 3]


def drawn(img, lines, row, said):
    blocks = [NS(line_ids=[0], translation="Open a terminal and enter the following commands."), NS(line_ids=[1], translation="$ zintra init mein-projekt"),
              NS(line_ids=[2], translation="$ zintra start --port 8080"), NS(line_ids=row, translation=said),
              NS(line_ids=[lines[-1].id], translation="After that the page can be reached in the browser.")]
    parts = []
    out = render.render_translation(img, lines, blocks, {}, lang="en", parts=parts)
    return out, [part for part in parts if part["key"][0] in row]


# 1 ---- handed back as it stands
for in_stretches in (False, True):
    img, lines, row = page(in_stretches)
    out, parts = drawn(img, lines, row, "Server läuft auf http://localhost:8080")
    how = "in the stretches the OCR gives" if in_stretches else "in one stretch"
    assert not parts, "the line a command printed, handed back as it stands (%s), is written anew: %r" % (how, [p["lines"][0][2] for p in parts])
    block = (40, 110, 860, 250)
    assert ImageChops.difference(img.crop(block), out.crop(block)).getbbox() is None, "the block of code is not as it was (%s)" % how
print("1 OK a line handed back as it stands, where the OCR misread a letter of it: nothing is drawn, the block of code is as it was")

# 2 ---- translated: written
img, lines, row = page(True)
out, parts = drawn(img, lines, row, "Server running at http://localhost:8080")
assert len(parts) == 1 and parts[0]["lines"][0][2].startswith("Server running"), "the same line translated: %r" % ([p["lines"][0][2] for p in parts],)
print("2 OK the same line translated is written, as before")

# 3 ---- a short word, a kindred language
bare = Image.new("RGB", (700, 200), WHITE)
face = Face(18, 400, "Segoe UI")
items = [(40, 60, "Dokumentation", face, INK), (40, 110, "Kontakt", face, INK), (40, 160, "Messages et notifications", face, INK)]
img = gdi_text.draw(bare, items)
lines = [OcrLine(n, item[2], ImageChops.difference(gdi_text.draw(bare, [item]), bare).getbbox()) for n, item in enumerate(items)]
parts = []
render.render_translation(img, lines, [NS(line_ids=[0], translation="Documentation"), NS(line_ids=[1], translation="Contact"), NS(line_ids=[2], translation="Messages and notifications")],
                          {}, lang="en", parts=parts)
got = sorted(part["key"][0] for part in parts)
assert got == [0, 1, 2], "words translated into a kindred language that were written: %r of three" % (got,)
print("3 OK a word translated into a kindred language is written, as before")
print("ALL OK")
