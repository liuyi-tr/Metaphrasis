"""A word that neither engine reads anything of is translated where it stands, not in a window.

A picture is read by the engine for English and looked at with the engine for Chinese. A word or two in a script
there is no pack for on the computer (a word of Japanese in a chat: おはよう) is often read by neither: no line at
all. The model was handed the picture with no lines, told to read it and to give its blocks no lines (translator.
_NO_LINES); the translation came back with nothing to be set on, and was shown in a window, "no text positions
detected" (2026-12-14, a capture of おはよう, 80×45, in a chat in Chinese).

What is to happen: as for a page in a script there is no pack for (test_reads_lines_itself.py), the model reads
the picture (unreliable), and the lines to go by are where its ink is (ocr_win.where_text_is), so the translation
is set on the word. What is not to change: a picture with nothing on it, a word of English, a word of Chinese.

No request is made: the model is stood in for. The two engines are the computer's own."""
from _app import APP

import dataclasses
import queue
import types

from PIL import Image

import fanyi
import gdi_text
import ocr_win
import settings
import translator

DARK, LIGHT = ((38, 38, 36), (236, 236, 230)), ((255, 255, 255), (30, 30, 30))


def word(text, face, size, scheme):
    """A word by itself, as one selects it: a little room round it."""
    ground, ink = scheme
    f = gdi_text.font(size, False, face)
    return gdi_text.draw(Image.new("RGB", (int(f.getlength(text)) + 24, 45), ground), [(12, 28, text, f, ink)])


def ink_box(picture):
    """(left, top, right, bottom) of what is not the ground."""
    ground = picture.getpixel((0, 0))
    data = picture.convert("RGB").load()
    w, h = picture.size
    xs = [x for x in range(w) for y in range(h) if sum(abs(a - b) for a, b in zip(data[x, y], ground)) > 90]
    ys = [y for y in range(h) for x in range(w) if sum(abs(a - b) for a, b in zip(data[x, y], ground)) > 90]
    return min(xs), min(ys), max(xs) + 1, max(ys) + 1


class Light:
    def place(self, crop, lines):
        pass


cfg = settings.load_config()


def run_job(picture):
    """(what the model was asked: [(lines, unreliable)], what the program reported)"""
    asked = []
    events = queue.Queue()
    job = types.SimpleNamespace(id=1, crop=picture, mode="overlay", screen_box=(0, 0, *picture.size), light=Light())
    one = types.SimpleNamespace(events=events, jobs={1: job}, scale=1.0)

    def fake_translate(cfg, image, ocr_lines, on_progress=None, cancelled=None, unreliable=False):
        asked.append((list(ocr_lines), unreliable))
        blocks = [translator.Block([ocr_lines[0].id], "早上好")] if ocr_lines else [translator.Block([], "早上好")]
        return translator.make_result(ocr_lines, blocks, first_text_seconds=0.1, usage=None)

    real = translator.translate
    translator.translate = fake_translate
    try:
        fanyi.App._run_job(one, job, dataclasses.replace(cfg, target_language="简体中文", source_language="auto", skip_chinese=True,
                                                         save_history=False, save_images=False))
    finally:
        translator.translate = real
    kinds = []
    while not events.empty():
        kinds.append(events.get_nowait()[0])
    return asked, kinds


# 0 ---- the pictures: words of Japanese that neither engine reads anything of (on this computer, with no pack for Japanese)
candidates = [("おはよう", "ja", 15, DARK), ("おはよう", "ja", 15, LIGHT), ("おはよう", "ja", 16, DARK),
              ("おはよう", "zh", 16, DARK), ("おはよう", "zh", 16, LIGHT), ("ありがとう", "ja", 18, DARK)]
unread = []
for text, face, size, scheme in candidates:
    picture = word(text, face, size, scheme)
    if not ocr_win.recognize(picture) and not ocr_win.inspect(picture).lines:
        unread.append((f"{text} ({face} {size}px, {'dark' if scheme is DARK else 'light'})", picture))
if ocr_win.has_language("ja"):
    print("0 (this computer has the pack for Japanese: its words may be read; what is checked is the pictures read by neither engine)")
assert len(unread) >= 3, "(the engines here read something of nearly every one of the words: nothing is checked) %d of %d unread" % (len(unread), len(candidates))
print("0 OK %d of the %d words of Japanese are read by neither engine" % (len(unread), len(candidates)))

# 1 ---- such a word: the model reads the picture, and the lines to go by lie on its ink
for name, picture in unread:
    asked, kinds = run_job(picture)
    assert kinds == ["job_done"] and len(asked) == 1, "%s: the program reported %r and asked the model %d times" % (name, kinds, len(asked))
    lines, unreliable = asked[0]
    assert unreliable is True, "%s: the model is not told to read the picture itself (unreliable %r)" % (name, unreliable)
    assert lines, "%s: no lines to set the translation on: it is shown in a window" % name
    x0, y0, x1, y1 = ink_box(picture)
    left, top, right, bottom = min(l.box[0] for l in lines), min(l.box[1] for l in lines), max(l.box[2] for l in lines), max(l.box[3] for l in lines)
    assert left <= x0 + 2 and right >= x1 - 2 and top <= y0 + 2 and bottom >= y1 - 2, \
        "%s: the lines %r do not lie over the word's ink %r" % (name, [l.box for l in lines], (x0, y0, x1, y1))
    assert right - left <= (x1 - x0) + 12 and bottom - top <= (y1 - y0) + 12, "%s: the lines %r reach far beyond the ink %r" % (name, [l.box for l in lines], (x0, y0, x1, y1))
print("1 OK a word read by neither engine is read by the model, and set where its ink is")

# 1b ---- a word the engine for Chinese reads as a few characters, too few to be Chinese, and the engine for English
# not at all (こんにちは as 丸 仁 引). It was handed to the model as before; it is not "Chinese already" because of the
# lines to go by: those stand where the engine for Chinese read a line (ocr_win.not_chinese_already)
few = [(f"{t} ({f} {z}px, {'dark' if c is DARK else 'light'})", word(t, f, z, c)) for t, f, z, c in
       (("こんにちは", "ja", 16, DARK), ("こんにちは", "zh", 16, DARK))]
few = [(n, p) for n, p in few if ocr_win.inspect(p).lines and not ocr_win.inspect(p).chinese and not ocr_win.recognize(p)]
assert few, "(the engine for Chinese reads none of these words as a few characters here: nothing is checked)"
for name, picture in few:
    asked, kinds = run_job(picture)
    assert kinds == ["job_done"] and len(asked) == 1, "%s: the program reported %r and asked the model %d times" % (name, kinds, len(asked))
    assert asked[0][1] is True and asked[0][0], "%s: asked with %r, unreliable %r" % (name, [l.box for l in asked[0][0]], asked[0][1])
print("1b OK a word the engine for Chinese reads as a few characters, and the engine for English not at all, is translated where it stands")

# 2 ---- what is not to change: nothing on the picture; a word of English; a word of Chinese
asked, kinds = run_job(Image.new("RGB", (90, 45), DARK[0]))
assert kinds == ["job_done"] and asked == [([], False)], "a picture with nothing on it: asked %r, reported %r" % (asked, kinds)
english = word("Settings", "latin", 16, LIGHT)
read = ocr_win.recognize(english)
assert read, "(the engine for English reads nothing of a word of English: nothing is checked)"
asked, kinds = run_job(english)
assert kinds == ["job_done"] and len(asked) == 1 and asked[0][1] is False and [l.text for l in asked[0][0]] == [l.text for l in read], \
    "a word of English: asked %r, reported %r" % ([([l.text for l in a], u) for a, u in asked], kinds)
if ocr_win.has_language("zh"):
    chinese = word("你好，有什么可以帮你的吗？", "zh", 16, DARK)
    assert ocr_win.inspect(chinese).chinese, "(a line of Chinese is not taken for Chinese here: nothing is checked)"
    asked, kinds = run_job(chinese)   # (whether it is Chinese already is the model's to say, 2026-12-19)
    assert len(asked) == 1 and asked[0][1] is False and asked[0][0], "a line of Chinese is no longer handed over as Chinese: asked %r, reported %r" % (asked, kinds)
print("2 OK nothing on the picture, a word of English and a line of Chinese are as they were")
print("ALL OK")
