"""Into Traditional Chinese, text that is in Traditional Chinese already is left as it is, as Chinese text is into
Chinese.

A system in Traditional Chinese translates into Traditional Chinese since f44be62 (the first settings file says
繁體中文). What is Chinese already was told for a target in Simplified Chinese only: a selection of text in Chinese
was not sent then ("框选的内容本来就是中文"), and on a page in English the lines in Chinese were left out. Into
Traditional Chinese, a selection of Traditional Chinese was sent to the model, paid for, and came back as it was;
the page's own lines in Traditional Chinese round a post in English were sent along with it. (Found in a review of
f44be62, 2026-12-05.)

Now, into Traditional Chinese, text in Chinese with no character in it that is written so in Simplified Chinese only
is in the target language already. Which characters those are, Windows says (its own conversion between the two):
a character that is written otherwise in Traditional Chinese and not otherwise in Simplified Chinese ("经", "关").
What is the same in both ("查看", "中文") is no sign either way. Text in Simplified Chinese is still sent: into
Traditional Chinese it is to be written otherwise.

1. what is Traditional Chinese already: text of Traditional characters, and of characters the same in both, and of
   a variant the OCR reads for one ("説"); not text with a character of Simplified Chinese, not text with no Chinese
2. a selection: into Traditional Chinese, Traditional Chinese is not sent and Simplified Chinese is; into Simplified
   Chinese, as before (neither is sent)
3. a post in English on a page whose own words are Traditional Chinese: into Traditional Chinese, only the English
   is sent

No request is made: the model is stood in for. The engines are the computer's own."""
from _app import APP  # noqa: F401

import dataclasses
import queue
import types

from PIL import Image

import fanyi
import gdi_text
import ocr_win
import settings
import translator

# 1 ---- what is Traditional Chinese already
for text in ("已經完成了，請稍候再試", "設定 檢視 説明", "相關用戶", "查看 中文", "下午7:07 · 2026年11月29日 · 31.7萬 查看",
             "台灣的天氣很好", "台北市政府", "請批准這個申請", "症狀很輕，不用擔心"):   # (台 准 症: written so in both, see traditional_already)
    assert ocr_win.traditional_already(text), "not taken for Traditional Chinese: %r" % text
for text in ("已经完成了，请稍候再试", "查看 中文 相关用户", "Same prompt - big difference", "31.7", "", "台湾的天气很好", "台风来了"):
    assert not ocr_win.traditional_already(text), "taken for Traditional Chinese: %r" % text
print("1 OK text in Traditional Chinese is told from text with Simplified characters in it, and from text with no Chinese")

# 2 ---- a selection
cfg = settings.load_config()


class Light:
    def place(self, crop, lines):
        pass


def run_job(picture, target):
    asked = []
    events = queue.Queue()
    job = types.SimpleNamespace(id=1, crop=picture, mode="overlay", screen_box=(0, 0, *picture.size), light=Light())
    one = types.SimpleNamespace(events=events, jobs={1: job}, scale=1.0)

    def fake_translate(cfg, image, ocr_lines, on_progress=None, cancelled=None, unreliable=False):
        asked.append(list(ocr_lines))
        return translator.make_result(ocr_lines, [translator.Block([ocr_lines[0].id], "譯文")], first_text_seconds=0.1, usage=None)

    real = translator.translate
    translator.translate = fake_translate
    try:
        fanyi.App._run_job(one, job, dataclasses.replace(cfg, target_language=target, source_language="auto", skip_chinese=True,
                                                         save_history=False, save_images=False))
    finally:
        translator.translate = real
    kinds = []
    while not events.empty():
        kinds.append(events.get_nowait()[0])
    return asked, kinds


GREY = (83, 100, 113)
trad, simp = gdi_text.font(22, False, "zh-tw"), gdi_text.font(22, False, "zh")
traditional = gdi_text.draw(Image.new("RGB", (620, 120), (255, 255, 255)), [(20, 70, "已經完成了，請稍候再試", trad, GREY)])
simplified = gdi_text.draw(Image.new("RGB", (620, 120), (255, 255, 255)), [(20, 70, "已经完成了，请稍候再试", simp, GREY)])
asked, kinds = run_job(traditional, "繁體中文")
assert asked == [] and kinds == ["job_skipped"], "into Traditional Chinese, a selection of Traditional Chinese was sent: %r" % (kinds,)
asked, kinds = run_job(simplified, "繁體中文")
assert len(asked) == 1 and kinds == ["job_done"], "into Traditional Chinese, a selection of Simplified Chinese was not sent: %r" % (kinds,)
for picture in (traditional, simplified):
    asked, kinds = run_job(picture, "简体中文")
    assert asked == [] and kinds == ["job_skipped"], "into Simplified Chinese, a selection of Chinese was sent: %r" % (kinds,)
print("2 OK into Traditional Chinese, Traditional Chinese is not sent and Simplified Chinese is; into Simplified Chinese, as before")

# 3 ---- a post in English on a page whose own words are Traditional Chinese
latin = gdi_text.font(17, False, "latin")
han = gdi_text.font(15, False, "zh-tw")
page = Image.new("RGB", (620, 300), (255, 255, 255))
english_rows, chinese_rows = [(40, 60), (108, 128)], [(170, 190), (236, 254)]
page = gdi_text.draw(page, [(20, 56, "Same prompt - big difference", latin, (15, 20, 25)),
                            (20, 124, "Big Reason why people Choose Claude", latin, (15, 20, 25)),
                            (20, 186, "顯示翻譯", han, (29, 155, 240)),
                            (20, 252, "下午7:07 · 2026年11月29日 · 查看", han, GREY)])


def on_row(box, rows):
    return any(min(box[3], b) - max(box[1], a) > 0.5 * (b - a) for a, b in rows)


asked, kinds = run_job(page, "繁體中文")
assert len(asked) == 1 and kinds == ["job_done"], (len(asked), kinds)
assert asked[0] and all(on_row(l.box, english_rows) for l in asked[0]), \
    "lines in Traditional Chinese were sent along: %r" % [(l.text, l.box) for l in asked[0] if not on_row(l.box, english_rows)]
print("3 OK on a page in English, into Traditional Chinese, its lines in Traditional Chinese are left out")
print("ALL OK")
