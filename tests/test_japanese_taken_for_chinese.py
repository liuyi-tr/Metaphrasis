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
import os
import queue
import types

from PIL import Image, ImageDraw, ImageFont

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

# 3 ---- lines of Chinese, read whole, are Chinese: handed to the model with the lines of the engine for Chinese, as
# read (the model says itself whether there is anything to translate, 2026-12-19: tests/test_already_said_by_model.py)
for case in CHINESE:
    picture = line(*case)
    insp = ocr_win.inspect(picture)
    assert insp.chinese, "%s is no longer taken for Chinese" % name(case)
    asked, kinds, read_with = run_job(picture)
    assert len(asked) == 1 and asked[0][1] is False and [l.text for l in asked[0][0]] == [l.text for l in insp.lines], \
        "%s is no longer handed over as Chinese: asked %r, reported %r" % (name(case), [([l.text for l in a], u) for a, u in asked], kinds)
print("3 OK lines of Chinese that the engine reads whole are Chinese: handed over as the engine for Chinese read them")

# 3b ---- Chinese with other things than text on its rows (a picture beside a message, icons before the items of a
# menu, boxes to tick, a picture beside a paragraph): that ink is no text left unread, and it is Chinese already
# (the review of 2026-12-14: counted over the whole width of the rows, 8 of 21 such pictures were not Chinese)
def photo(w, h):
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = (120 + x * 3 % 100, 90 + y * 2 % 120, 160 - (x + y) % 90)
    d = ImageDraw.Draw(im)
    d.ellipse((w * .25, h * .1, w * .75, h * .55), fill=(230, 190, 160))
    d.rectangle((w * .15, h * .6, w * .85, h), fill=(40, 60, 120))
    return im


def chat(size):
    f = gdi_text.font(size, False, "zh")
    said = ["好的，没问题", "明天下午三点开会", "收到，我马上看一下", "谢谢你的帮助"]
    img = Image.new("RGB", (420, 60 * len(said) + 20), (245, 245, 245))
    d = ImageDraw.Draw(img)
    for i, m in enumerate(said):
        y = 20 + 60 * i
        img.paste(photo(36, 36), (12, y))
        d.rounded_rectangle((60, y, 60 + int(f.getlength(m)) + 24, y + 36), 6, fill=(255, 255, 255))
    return gdi_text.draw(img, [(72, 20 + 60 * i + 18 + size // 2 - 1, m, f, (25, 25, 25)) for i, m in enumerate(said)])


def menu(size):
    f = gdi_text.font(size, False, "zh")
    items = ["复制", "粘贴", "剪切", "删除", "重命名", "属性", "新建文件夹", "刷新"]
    rh = int(size * 2.2)
    img = Image.new("RGB", (200, rh * len(items) + 10), (249, 249, 249))
    d = ImageDraw.Draw(img)
    for i in range(len(items)):
        top = 5 + rh * i + (rh - 16) // 2
        d.rectangle((10, top, 25, top + 15), outline=(30, 120, 220), width=2)
        d.line((13, top + 5, 22, top + 5), fill=(30, 120, 220), width=2)
        d.line((13, top + 9, 20, top + 9), fill=(30, 120, 220), width=2)
    return gdi_text.draw(img, [(36, 5 + rh * i + rh // 2 + size // 2 - 1, m, f, (20, 20, 20)) for i, m in enumerate(items)])


def ticks(size):
    f = gdi_text.font(size, False, "zh")
    opts = ["开机时自动启动", "显示通知", "保存翻译记录", "使用代理服务器"]
    rh = int(size * 2.4)
    img = Image.new("RGB", (260, rh * len(opts) + 10), (255, 255, 255))
    d = ImageDraw.Draw(img)
    for i in range(len(opts)):
        top = 5 + rh * i + (rh - 16) // 2
        d.rectangle((10, top, 25, top + 15), outline=(80, 80, 80), width=1)
        if i % 2 == 0:
            d.rectangle((10, top, 25, top + 15), fill=(0, 103, 192))
            d.line((13, top + 8, 17, top + 12, 23, top + 4), fill=(255, 255, 255), width=2)
    return gdi_text.draw(img, [(34, 5 + rh * i + rh // 2 + size // 2 - 1, t, f, (20, 20, 20)) for i, t in enumerate(opts)])


def beside_picture(size):
    f = gdi_text.font(size, False, "zh")
    para = ["近日，多地气温明显回升，", "市民纷纷走出家门踏青赏花，", "各大公园迎来客流高峰。", "专家提醒，春季气温变化大，"]
    lh = int(size * 1.7)
    img = Image.new("RGB", (560, lh * len(para) + 30), (255, 255, 255))
    img.paste(photo(160, lh * len(para)), (380, 15))
    return gdi_text.draw(img, [(14, 15 + lh * i + size, t, f, (30, 30, 30)) for i, t in enumerate(para)])


def grid(size, rowh, pad):
    """A table with grey lines, the text a few pixels off the line on its left."""
    cells = [["姓名", "部门", "城市", "状态"], ["张三", "销售部", "北京", "已完成"], ["李四", "技术部", "上海", "进行中"],
             ["王五", "财务部", "广州", "未开始"], ["赵六", "人事部", "深圳", "已完成"]]
    f, colw = gdi_text.font(size, False, "zh"), 72
    img = Image.new("RGB", (colw * 4 + 40, rowh * len(cells) + 30), (255, 255, 255))
    d = ImageDraw.Draw(img)
    for c in range(5):
        d.line((20 + colw * c, 0, 20 + colw * c, img.height), fill=(212, 212, 212))
    for r in range(len(cells) + 2):
        d.line((0, 15 + rowh * r, img.width, 15 + rowh * r), fill=(212, 212, 212))
    return gdi_text.draw(img, [(20 + colw * c + pad + 1, 15 + rowh * r + rowh // 2 + size // 2 - 1, t, f, (0, 0, 0))
                               for r, row in enumerate(cells) for c, t in enumerate(row)])


EMOJI = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "seguiemj.ttf")


def with_emoji(said, emoji, size, dark=False):
    """A message in a chat with a colour emoji right after it, two pixels off (the review of 2026-12-14, second round)."""
    ground, ink = ((38, 38, 36), (236, 236, 230)) if dark else ((255, 255, 255), (30, 30, 30))
    f = gdi_text.font(size, False, "zh")
    w = int(f.getlength(said))
    img = gdi_text.draw(Image.new("RGB", (w + 60, int(size * 2.6)), ground), [(14, int(size * 1.6), said, f, ink)])
    ImageDraw.Draw(img).text((14 + w + 2, int(size * 1.6)), emoji, font=ImageFont.truetype(EMOJI, size), embedded_color=True, anchor="ls")
    return img


emoji = [("%s%s %dpx%s" % (said, e, size, ", dark" if dark else ""), with_emoji(said, e, size, dark))
         for said, e, size, dark in (("哈哈哈哈太好笑了", "\U0001F602", 14, False), ("哈哈哈哈太好笑了", "\U0001F602", 18, False),
                                     ("收到，马上处理", "\U0001F64F", 15, False), ("这个方案我觉得可以", "\U0001F44D", 16, False),
                                     ("今天天气真不错", "\U0001F60A", 16, False), ("哈哈哈哈太好笑了", "\U0001F602", 16, True))] \
    if os.path.exists(EMOJI) else print("(no font for colour emoji here: the messages with an emoji are not checked)") or []
for label, picture in emoji + [("a table with grey lines, 12px", grid(12, 20, 3)), ("a table with grey lines, 13px", grid(13, 22, 3)),
                               ("a chat with pictures beside the messages, 16px", chat(16)), ("a menu with icons, 15px", menu(15)),
                               ("boxes to tick, 13px", ticks(13)), ("boxes to tick, 14px", ticks(14)),
                               ("a paragraph beside a picture, 14px", beside_picture(14)), ("a paragraph beside a picture, 16px", beside_picture(16))]:
    insp = ocr_win.inspect(picture)
    read = " ".join(l.text for l in insp.lines)
    assert ocr_win.is_chinese_text(read), "(%s: not Chinese by its text here: nothing is checked) %s" % (label, read)
    assert insp.chinese, "%s is no longer taken for Chinese: %s" % (label, read)
    asked, kinds, read_with = run_job(picture)
    assert len(asked) == 1 and asked[0][1] is False, "%s is no longer handed over as Chinese: unreliable %r" % (label, asked and asked[0][1])
print("3b OK Chinese with an emoji after it, pictures, icons, boxes to tick or the lines of a table on its rows is Chinese, as before")

# 3c ---- a page of Chinese is not looked over for ink left unread: on a whole screen that took seconds, on every
# capture (the review of 2026-12-14: 1.4 s more at 1920x1080, 3.6 s at 2560x1440). Only a short text is
page = Image.new("RGB", (900, 420), (255, 255, 255))
para = "近日多地气温明显回升市民纷纷走出家门踏青赏花各大公园迎来客流高峰专家提醒春季气温变化大请注意增减衣物"
page = gdi_text.draw(page, [(16, 30 + 26 * i, (para * 3)[i * 3:i * 3 + 48], gdi_text.font(15, False, "zh"), (30, 30, 30)) for i in range(15)])
calls = []
real_mask = ocr_win.ink_mask
ocr_win.ink_mask = lambda img: calls.append(img.size) or real_mask(img)
try:
    insp = ocr_win.inspect(page)
finally:
    ocr_win.ink_mask = real_mask
assert insp.chinese, "(a page of Chinese is not taken for Chinese here: nothing is checked)"
assert calls == [], "a page of Chinese (%d characters read) is looked over for unread ink: %r" % (len(" ".join(l.text for l in insp.lines).split()), calls)

# a few lines of big text (a slide): short, but each row a hundred and more pixels high. Its ink is worked out on a
# picture made small (on bands round each row, as they are, it took longer than on the whole screen at once)
slide = Image.new("RGB", (1920, 1080), (255, 255, 255))
slide = gdi_text.draw(slide, [(60, 220 + 210 * i, t, gdi_text.font(150, False, "zh"), (20, 20, 60))
                              for i, t in enumerate(["今天我们讨论一下明年的", "工作计划和预算安排", "请大家提前准备好材料"])])
calls = []
ocr_win.ink_mask = lambda img: calls.append(img.size) or real_mask(img)
try:
    insp = ocr_win.inspect(slide)
finally:
    ocr_win.ink_mask = real_mask
assert insp.chinese, "(the slide is not taken for Chinese here: nothing is checked) %s" % " ".join(l.text for l in insp.lines)
looked = sum(a * b for a, b in calls) / (slide.width * slide.height)
assert looked <= 0.1, "the ink of a slide of big Chinese is worked out on %.2f of its area: %r" % (looked, calls)
print("3c OK a page of Chinese is not looked over for ink left unread; a slide of big text, on a picture made small")

# 4 ---- small Chinese of which the engine leaves much unread: handed to the model (paid for); into Japanese, not "Japanese already"
picture = line(*SMALL_CHINESE)
asked, kinds, read_with = run_job(picture)
assert kinds == ["job_done"] and len(asked) == 1, "%s: reported %r, asked %d times" % (name(SMALL_CHINESE), kinds, len(asked))
asked, kinds, read_with = run_job(picture, packs=("ja",), target="日本語")
assert kinds == ["job_done"] and len(asked) == 1, "%s, into Japanese with the pack for Japanese: reported %r (it is not Japanese already)" % (name(SMALL_CHINESE), kinds)
print("4 OK small Chinese the engine leaves much of unread is handed to the model; into Japanese it is not Japanese already")
print("ALL OK")
