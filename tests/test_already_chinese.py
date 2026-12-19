"""Lines of a picture that are in Chinese already, among text that is not.

A post in English on a page whose own words are Chinese: the time and date under it, "显示翻译" above it. Translated
into Chinese, the post is to change and those lines are to stay exactly as they are. They did not (a real case, seen
on every such page): the line with the time came back in another size and weight, broken in two, with a word of it
twice.

The text of a picture is read by the engine for English, which makes scraps of Chinese ("-FtF7:07", "IE29E",
"31.7B"). The model sees the picture and puts the Chinese right; what came back was not what the engine had read, so
it was taken for a translation and written over the line. The engine for Chinese looks at every picture as well (to
tell whether all of it is Chinese): where it reads a line of Chinese, the scraps the other engine made of that line
are no text to be translated, and are not handed to the model at all.

Whether the whole of a picture is Chinese already is the model's to say now (2026-12-19, translator.ALREADY_RULE).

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

# 1 ---- which lines the engine for Chinese reads as Chinese
for text in ("下午7:07 · 2026年11月29日 · 31.7万 查看", "显示翻译", "查看", "相关用户", "Claude 很好用，推荐给大家", "已使用 75% 的额度"):
    assert ocr_win.is_chinese_line(text), text
for text in ("Same prompt - big difference", "Big Reason why people Choose Claude", "口 口 Settings", "三 Menu", "31.7", "7:07", "", "回",
             "こんにちは世界", "Read 文件 now and then again"):
    assert not ocr_win.is_chinese_line(text), text
print("1 OK a line of Chinese is told from a line of English, from a sign or two read as characters, and from Japanese")

# 2 ---- a picture with both: only what is not Chinese is left to be translated
latin, han = gdi_text.font(17, False, "latin"), gdi_text.font(15, False, "zh")
bold = gdi_text.font(15, True, "zh")
page = Image.new("RGB", (620, 300), (255, 255, 255))
page = gdi_text.draw(page, [(20, 40, "显示翻译", gdi_text.font(13, False, "zh"), (29, 155, 240)),
                            (20, 74, "Big Reason why people Choose Claude over ChatGPT", latin, (15, 20, 25)),
                            (20, 124, "Same prompt - big difference", latin, (15, 20, 25)),
                            (20, 170, "Create a realistic, interactive 3D supercar configurator directly in chat.", gdi_text.font(13, False, "latin"), (51, 51, 51)),
                            (20, 250, "下午7:07 · 2026年11月29日 · ", han, (83, 100, 113)),
                            (round(20 + han.getlength("下午7:07 · 2026年11月29日 · ")), 250, "31.7万", bold, (15, 20, 25)),
                            (round(20 + han.getlength("下午7:07 · 2026年11月29日 · ") + bold.getlength("31.7万 ")), 250, "查看", han, (83, 100, 113))])
english_rows, chinese_rows = [(56, 80), (106, 130), (156, 176)], [(26, 46), (234, 256)]


def on_row(box, rows):
    return any(min(box[3], bottom) - max(box[1], top) > 0.5 * (box[3] - box[1]) for top, bottom in rows)


seen = ocr_win.recognize(page)
insp = ocr_win.inspect(page)
assert any(on_row(l.box, chinese_rows) for l in seen), "(the engine for English makes nothing at all of the Chinese line here: nothing is checked)"
assert not insp.chinese, "(the picture as a whole is not taken for Chinese)"
kept = ocr_win.not_chinese_already(seen, insp.lines)
assert kept and all(on_row(l.box, english_rows) for l in kept), [(l.text, l.box) for l in kept if not on_row(l.box, english_rows)]
assert len([l for l in kept if on_row(l.box, english_rows)]) == len([l for l in seen if on_row(l.box, english_rows)]), "a line of English was left out"
assert [l.id for l in kept] == [l.id for l in seen if l in kept], "the lines that are left are not as they were"
print("2 OK of a picture with English text and lines in Chinese, the lines in Chinese are left out: %d of %d are to be translated" % (len(kept), len(seen)))

# 2b ---- the engine for Chinese may give a line in pieces: a number in bold by itself, with one character after it
# ("31.7万"), the last word a little apart. A piece like that is no line of Chinese by itself; on the row of one, it is
# part of it (a real case: of the three scraps the other engine made of such a line only one was left out, and the
# number was written over in another weight)
from ocr_win import OcrLine

zh_row = [OcrLine(0, "下午7:07 · 2026年11月29日 ·", (20, 236, 214, 254)), OcrLine(1, "31.7万", (220, 236, 268, 254)), OcrLine(2, "查看", (274, 236, 304, 254)),
          OcrLine(3, "Same prompt - big difference", (20, 106, 250, 128)), OcrLine(4, "销量 31.7万", (20, 60, 110, 78)), OcrLine(5, "8万", (300, 108, 322, 126))]
en_row = [OcrLine(0, "-FtF7:07 •", (20, 237, 86, 252)), OcrLine(1, "IE29E •", (150, 237, 212, 253)), OcrLine(2, "31.7B", (221, 237, 266, 253)),
          OcrLine(3, "Same prompt", (20, 108, 122, 126)), OcrLine(4, "- big difference", (132, 107, 250, 126)), OcrLine(5, "8B", (301, 109, 321, 125))]
left = ocr_win.not_chinese_already(en_row, zh_row)
assert [l.id for l in left] == [3, 4], [(l.id, l.text) for l in left]      # ("8万" after a line of English is a count in Chinese by itself: see 2c)
print("2b OK a piece of a line of Chinese that the engine gave by itself is left out with the rest of that line")

# 2c ---- a count by itself: a number with a Chinese unit of quantity after it ("4.3万", "971万", "1.2亿") is in Chinese
# already wherever it stands, with no line of Chinese on its row. A real case: the row of counts under a post, each
# with a small sign before it. The engine for English read "0 4.3B" and "11,1 971B" there (the sign, then the count);
# the model put "4.3万" and "971万" right; and that was written over the count, sign and all, in a bigger size.
# What the two engines read in that picture, where they read it:
counts_zh = [OcrLine(0, "0 2 ， 766", (68, 771, 123, 787)), OcrLine(1, "万", (213, 773, 225, 786)), OcrLine(2, "0 4 ． 3 万", (302, 772, 357, 787)),
             OcrLine(3, "971 万", (441, 773, 474, 786)), OcrLine(4, "1 ． 2 亿", (560, 772, 610, 787))]
counts_en = [OcrLine(0, "0 2,766", (68, 771, 123, 787)), OcrLine(1, "0 4.3B", (302, 772, 357, 787)), OcrLine(2, "11,1 971B", (421, 772, 474, 787)),
             OcrLine(3, "1.2(Z", (560, 772, 610, 787))]
left = ocr_win.not_chinese_already(counts_en, counts_zh)
assert [l.id for l in left] == [0], "a count in Chinese is handed over to be translated: %r" % [(l.id, l.text) for l in left]
# Only a unit of quantity makes it Chinese. A number with another character after it may be Japanese, which is to be
# translated ("100円", "5件"); and a number with a letter is English ("8B", "12K": the engine for Chinese reads the
# letter as it is). (Two characters or more with no word of another language among them were a line of Chinese
# before this, and still are: "3日前" is left as it is, whichever of the two languages it was written in.)
where = (20, 20, 90, 40)
for text in ("4.3万", "971 万", "0 4 ． 3 万", "1 ． 2 亿", "3 千", "5 百", "1万+", "2千万"):
    assert ocr_win._count_in_chinese(text), "not taken for a count in Chinese: %r" % text
for text in ("100円", "100 円", "5件", "5 件", "3日前", "2時間前", "7 時", "2 本", "3 人", "万", "万 一", "8B", "12K", "2,766", "31.7", ""):
    assert not ocr_win._count_in_chinese(text), "taken for a count in Chinese: %r" % text
for zh_text, en_text in (("100", "100B"), ("100 円", "100FJ"), ("5 件", "5{4"), ("7 時", "7B#"), ("2 本", "2*"), ("3 人", "3A"),
                         ("8B", "8B"), ("12K", "12K"), ("1 ． 2B", "1.2B"), ("万", "B")):
    one = ocr_win.not_chinese_already([OcrLine(0, en_text, where)], [OcrLine(0, zh_text, where)])
    assert [l.id for l in one] == [0], "taken for a count in Chinese, and left untranslated: %r" % zh_text
# ... and a count that the engine for English read into one line with a word is not left out with it: the word is to be translated
one = ocr_win.not_chinese_already([OcrLine(0, "Views 4.3B", (20, 20, 150, 40))], [OcrLine(0, "Views", (20, 20, 60, 40)), OcrLine(1, "4 ． 3 万", (62, 20, 150, 40))])
assert [l.id for l in one] == [0], "a line with a word in it was left out for the count after it"
# The same with the computer's own engines, on a row drawn like that one: a line of English above, then counts with small signs
row = Image.new("RGB", (620, 150), (255, 255, 255))
grey, small = (83, 100, 113), gdi_text.font(13, False, "zh")
from PIL import ImageDraw
pen, starts = ImageDraw.Draw(row), {"2,766": 60, "1万": 190, "4.3万": 320, "971万": 450}
for text, x in starts.items():
    if text == "971万":
        for k, top in enumerate((108, 102, 112)):   # a sign made of bars
            pen.line((x - 20 + 4 * k, top, x - 20 + 4 * k, 116), fill=grey, width=2)
    else:
        pen.ellipse((x - 22, 102, x - 8, 116), outline=grey, width=2)   # a sign that is a ring
row = gdi_text.draw(row, [(20, 50, "All four papers are available here", latin, (15, 20, 25))] + [(x, 115, text, small, grey) for text, x in starts.items()])
seen, insp = ocr_win.recognize(row), ocr_win.inspect(row)
in_chinese = [(x - 2, x + round(small.getlength(text)) + 2) for text, x in starts.items() if "万" in text]


def on_count(line):
    return line.box[1] > 90 and any(min(line.box[2], b) - max(line.box[0], a) > 0.5 * (b - a) for a, b in in_chinese)


assert not insp.chinese and any(on_count(l) for l in seen), "(the engine for English makes nothing of the counts here: nothing is checked) %r" % [(l.text, l.box) for l in seen]
kept = ocr_win.not_chinese_already(seen, insp.lines)
assert not any(on_count(l) for l in kept), "a count in Chinese is handed over to be translated: %r" % [(l.text, l.box) for l in kept if on_count(l)]
assert any(l.box[1] < 70 for l in kept) and len([l for l in kept if l.box[1] < 70]) == len([l for l in seen if l.box[1] < 70]), "the line of English was left out"
print("2c OK a number with a Chinese unit of quantity is in Chinese already by itself; a number with any other character, or with a letter, is not")

# 3 ---- in the program: the model is asked for the English lines only; with "skip Chinese" switched off, for all of them
cfg = settings.load_config()


class Light:
    def place(self, crop, lines):
        pass


def run_job(picture, **options):
    asked = []
    events = queue.Queue()
    job = types.SimpleNamespace(id=1, crop=picture, mode="overlay", screen_box=(0, 0, *picture.size), light=Light())
    one = types.SimpleNamespace(events=events, jobs={1: job}, scale=1.0)

    def fake_translate(cfg, image, ocr_lines, on_progress=None, cancelled=None, unreliable=False):
        asked.append(list(ocr_lines))
        return translator.make_result(ocr_lines, [translator.Block([ocr_lines[0].id], "译文")], first_text_seconds=0.1, usage=None)

    real = translator.translate
    translator.translate = fake_translate
    try:
        fanyi.App._run_job(one, job, dataclasses.replace(cfg, target_language="简体中文", source_language="auto", save_history=False, save_images=False, **options))
    finally:
        translator.translate = real
    kinds = []
    while not events.empty():
        kinds.append(events.get_nowait()[0])
    return asked, kinds


asked, kinds = run_job(page, skip_chinese=True)
assert len(asked) == 1 and kinds == ["job_done"], (len(asked), kinds)
assert asked[0] and all(on_row(l.box, english_rows) for l in asked[0]), [(l.text, l.box) for l in asked[0] if not on_row(l.box, english_rows)]
asked, kinds = run_job(page, skip_chinese=False)
assert len(asked) == 1 and any(on_row(l.box, chinese_rows) for l in asked[0]), "with the skipping of Chinese switched off, the Chinese lines are to be handed over as before"
# a picture with nothing in it but Chinese and a number: the model is asked, with the lines of the engine for Chinese
# (not the scraps of the other), and it says whether there is anything to translate (translator.ALREADY_RULE; the
# program guessed it before, and did not ask: tests/test_already_said_by_model.py)
only = gdi_text.draw(Image.new("RGB", (620, 120), (255, 255, 255)), [(20, 50, "下午7:07 · 2026年11月29日 · 31.7万 查看", han, (83, 100, 113))])
asked, kinds = run_job(only, skip_chinese=True)
assert len(asked) == 1 and [l.text for l in asked[0]] == [l.text for l in ocr_win.inspect(only).lines], [l.text for l in asked[0]]
print("3 OK the program asks the model for the lines that are not Chinese; when all of them are, for those of the engine for Chinese; for all of them when told not to skip Chinese")
print("ALL OK")
