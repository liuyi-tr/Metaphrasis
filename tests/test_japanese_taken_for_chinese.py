"""A line of Japanese is not "Chinese already".

A picture is looked at with the engine for Chinese, to tell whether all of it is Chinese already (then nothing is
translated). With no pack for Japanese on the computer, that engine reads a line of Japanese as Chinese characters:
the kanji as they are, the kana as whatever characters they are nearest to (おはよう、王さん！ as 认 王 岂 先 ！), with no
kana and few of the shapes it is known to make of them (ocr_win._KANA_GHOSTS). A short line of it was "Chinese
already", and nothing of it was translated (2026-12-14: the reply of a model in Japanese, in a chat in Chinese).
Measured on 2160 pictures of 40 lines of Japanese (5 faces drawn here and 4 font settings of a browser, 3 sizes,
light and dark): 527 were taken for Chinese.

What the engine makes of kana leaves a good part of their ink unread: it gives fewer characters than there are,
and their boxes do not reach over the rest. Of the ink on the rows of its lines, the share outside the boxes of
what it read: on those 527, a tenth or more on 372; on the 1647 pictures of 50 lines of Chinese taken for Chinese,
on 122, all but a few of them in small text, of which the engine leaves characters out as well. Now:
- such a picture is not Chinese (ocr_win.inspect: Inspection.guessed), and is one in another script (is_foreign):
  read with the pack for Japanese where it is installed; without it, the model reads the picture;
- a picture of Chinese the engine leaves so much of unread is handed to the model as well: a request that is paid
  for, though the text was Chinese already (of the user's 780 captures, 18 were "Chinese already");
- into Japanese, such a picture is not "Japanese already": what is in it may be Chinese.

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
from ocr_win import OcrLine

LIGHT, DARK = ((255, 255, 255), (30, 30, 30)), ((38, 38, 36), (236, 236, 230))


def line(text, face, size, scheme):
    """A line by itself, with room round it, as one selects it."""
    ground, ink = scheme
    f = gdi_text.font(size, False, face)
    return gdi_text.draw(Image.new("RGB", (int(size * (len(text) + 4)), int(size * 2.6)), ground), [(int(size * 1.2), int(size * 1.7), text, f, ink)])


JAPANESE = [("おはよう、王さん！", "ja", 15, DARK), ("おはよう、王さん！", "ja", 18, LIGHT), ("ありがとうございます", "ja", 15, LIGHT),
            ("すみません、もう一度お願いします。", "ja", 15, LIGHT), ("なるほど、そういうことですね", "zh", 18, DARK),
            ("おはようございます！今日は何をお手伝いしましょうか？", "zh", 15, DARK)]
CHINESE = [("你好，有什么可以帮你的吗？", "zh", 18, DARK), ("早上好！今天想做什么？", "zh", 18, LIGHT), ("这个功能怎么用？", "zh", 15, LIGHT),
           ("修复了粘贴大于五十兆的图片时崩溃的问题。", "zh", 18, DARK), ("抱歉，这个问题我暂时无法回答。", "simsun", 18, LIGHT)]
SMALL_CHINESE = ("好的，我知道了", "zh", 13, DARK)   # (of which the engine leaves 我 and 知 out)


def name(case):
    text, face, size, scheme = case
    return "%s (%s %dpx, %s)" % (text, face, size, "dark" if scheme is DARK else "light")


class Light:
    def place(self, crop, lines):
        pass


cfg = settings.load_config()
FROM_JAPANESE_PACK = [OcrLine(0, "おはよう、王さん！", (18, 12, 160, 30))]


def run_job(picture, packs=(), target="简体中文"):
    """(what the model was asked: [(lines, unreliable)], what the program reported, the engines that were asked to read)"""
    asked, read_with = [], []
    events = queue.Queue()
    job = types.SimpleNamespace(id=1, crop=picture, mode="overlay", screen_box=(0, 0, *picture.size), light=Light())
    one = types.SimpleNamespace(events=events, jobs={1: job}, scale=1.0)

    def fake_translate(cfg, image, ocr_lines, on_progress=None, cancelled=None, unreliable=False):
        asked.append((list(ocr_lines), unreliable))
        blocks = [translator.Block([ocr_lines[0].id], "译文")] if ocr_lines else [translator.Block([], "译文")]
        return translator.make_result(ocr_lines, blocks, first_text_seconds=0.1, usage=None)

    real_read, real_has = ocr_win.recognize, ocr_win.has_language

    def reading(img, lang="en"):
        read_with.append(lang)
        return real_read(img, lang) if lang == "en" else [OcrLine(l.id, l.text, l.box) for l in FROM_JAPANESE_PACK]

    kept = translator.translate, ocr_win.recognize, ocr_win.has_language
    translator.translate, ocr_win.recognize = fake_translate, reading
    ocr_win.has_language = lambda prefix: prefix in packs or (prefix == "zh" and real_has("zh"))
    try:
        fanyi.App._run_job(one, job, dataclasses.replace(cfg, target_language=target, source_language="auto", skip_chinese=True,
                                                         save_history=False, save_images=False))
    finally:
        translator.translate, ocr_win.recognize, ocr_win.has_language = kept
    kinds = []
    while not events.empty():
        kinds.append(events.get_nowait()[0])
    return asked, kinds, read_with


if not ocr_win.has_language("zh"):
    print("(this computer has no OCR engine for Chinese: no picture is taken for Chinese here, and nothing is checked)")
    print("ALL OK")
    raise SystemExit(0)

# 0 ---- the pictures: what the engine for Chinese reads of the lines of Japanese has no kana in it, and was taken for Chinese
for case in JAPANESE:
    read = " ".join(l.text for l in ocr_win.inspect(line(*case)).lines)
    assert ocr_win.is_chinese_text(read), "(%s: what the engine reads is not taken for Chinese by its text here: nothing is checked) %s" % (name(case), read)
for case in CHINESE + [SMALL_CHINESE]:
    read = " ".join(l.text for l in ocr_win.inspect(line(*case)).lines)
    assert ocr_win.is_chinese_text(read), "(%s: the line of Chinese is not taken for Chinese by its text here: nothing is checked) %s" % (name(case), read)
print("0 OK what the engine for Chinese reads of the lines of Japanese, and of Chinese, is Chinese by its text")

# 1 ---- a line of Japanese is not Chinese; it is a picture in another script
for case in JAPANESE:
    picture = line(*case)
    insp = ocr_win.inspect(picture)
    assert not insp.chinese, "%s is taken for Chinese; the engine for Chinese reads: %s" % (name(case), " ".join(l.text for l in insp.lines))
    assert ocr_win.is_foreign(insp, ocr_win.recognize(picture)), "%s is not a picture in another script" % name(case)
print("1 OK a line of Japanese is not Chinese, and is in another script")

# 2 ---- in the program: translated, by the model from the picture, or with the pack for Japanese where it is there
for case in JAPANESE:
    picture = line(*case)
    asked, kinds, read_with = run_job(picture)
    assert kinds == ["job_done"] and len(asked) == 1, "%s: the program reported %r and asked the model %d times" % (name(case), kinds, len(asked))
    assert asked[0][1] is True, "%s: with no pack for Japanese, the model is not told to read the picture itself" % name(case)
    asked, kinds, read_with = run_job(picture, packs=("ja",))
    assert kinds == ["job_done"] and "ja" in read_with and asked[0][1] is False and [l.text for l in asked[0][0]] == [l.text for l in FROM_JAPANESE_PACK], \
        "%s, with the pack for Japanese: read with %r, asked %r" % (name(case), read_with, [([l.text for l in a], u) for a, u in asked])
print("2 OK a line of Japanese is translated: read with the pack for Japanese where it is there, else by the model")

# 3 ---- lines of Chinese, read whole, are left as they are, as before
for case in CHINESE:
    picture = line(*case)
    assert ocr_win.inspect(picture).chinese, "%s is no longer taken for Chinese" % name(case)
    asked, kinds, read_with = run_job(picture)
    assert asked == [] and kinds == ["job_skipped"], "%s is no longer left as it is: asked %r, reported %r" % (name(case), asked, kinds)
print("3 OK lines of Chinese that the engine reads whole are Chinese already, as before")

# 4 ---- small Chinese of which the engine leaves much unread: handed to the model (paid for); into Japanese, not "Japanese already"
picture = line(*SMALL_CHINESE)
asked, kinds, read_with = run_job(picture)
assert kinds == ["job_done"] and len(asked) == 1, "%s: reported %r, asked %d times" % (name(SMALL_CHINESE), kinds, len(asked))
asked, kinds, read_with = run_job(picture, packs=("ja",), target="日本語")
assert kinds == ["job_done"] and len(asked) == 1, "%s, into Japanese with the pack for Japanese: reported %r (it is not Japanese already)" % (name(SMALL_CHINESE), kinds)
print("4 OK small Chinese the engine leaves much of unread is handed to the model; into Japanese it is not Japanese already")
print("ALL OK")
