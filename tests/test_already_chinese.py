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
assert [l.id for l in left] == [3, 4, 5], [(l.id, l.text) for l in left]      # (the number after a line of English is no part of a line of Chinese: it stays)
print("2b OK a piece of a line of Chinese that the engine gave by itself is left out with the rest of that line")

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
# a picture with nothing in it but Chinese and a number: nothing is left to translate, and the model is not asked
only = gdi_text.draw(Image.new("RGB", (620, 120), (255, 255, 255)), [(20, 50, "下午7:07 · 2026年11月29日 · 31.7万 查看", han, (83, 100, 113))])
asked, kinds = run_job(only, skip_chinese=True)
assert asked == [] and kinds == ["job_skipped"], (asked, kinds)
print("3 OK the program asks the model for the lines that are not Chinese; for none when all of them are; for all of them when told not to skip Chinese")
print("ALL OK")
