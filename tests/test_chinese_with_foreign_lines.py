"""A selection that is mostly Chinese, with lines in another language among it.

Two real cases, both answered with "the selection is Chinese already, nothing was translated": a page in English that
shows a picture of a Chinese window (two lines of English, nine of Chinese), and a card in Chinese with a heading and
three buttons in English. Whether the English was translated hung on how much Chinese happened to stand beside it.

What is to happen: the lines that are in another language are translated, the Chinese ones stay as they are. And a
word of another language inside a line of Chinese (a term in brackets, the name of a key), or a name or a value on
the row of its Chinese label, sends the selection to the model as a whole: a word of another language is to be
translated wherever it stands (he said so, 2026-12-14: "有外语不管在哪里都要翻译出来"), and the model leaves the
Chinese, and names, as they are. It was "Chinese already" before, and cost nothing. Letters in capitals alone, three
or fewer (PDF, MB, ID), are no words of a language: Chinese with only those in it is Chinese already, as before.

No request is made: the model is stood in for. The two engines are the computer's own."""
from _app import APP

import dataclasses
import queue
import tempfile
import types
from pathlib import Path

from PIL import Image, ImageDraw

import settings

settings.CONFIG_PATH = Path(tempfile.mkdtemp()) / "config.ini"  # (nothing is written to the folder under test)

import fanyi
import gdi_text
import ocr_win
import translator

latin, small, button = gdi_text.font(17, False, "latin"), gdi_text.font(12, False, "latin"), gdi_text.font(13, False, "latin")
han, title = gdi_text.font(15, False, "zh"), gdi_text.font(17, True, "zh")
INK, GREY = (30, 30, 30), (110, 110, 110)

ENGLISH = ["In popup mode the translation is plain text in a window, already on the", "clipboard, and you can select part of it to copy."]
CHINESE = ["有可用更新", "版本 2.4 已准备好安装。此版本新增了离线模式，重新设计了导出对话框，", "并提升了混合显卡（hybrid graphics）笔记本电脑上的启动速度。",
           "你的项目和设置将会保留。更新会在后台下载，并在下次重启应用时安装。", "离线模式：无需联网即可打开和编辑最近的项目。", "导出：保存为 PDF 前可选择页面范围和纸张大小。",
           "修复了粘贴大于 50 MB 的图片时崩溃的问题。", "稍后提醒", "立即重启"]
NAMES = ["请先安装 Python 3.14，再运行 install.bat 安装依赖。", "打开 Windows 设置，选择“时间和语言”，添加日语。",
         "这个工具支持 Claude、OpenAI 和其他兼容的接口。", "按 Alt + 1 把输入框里的字换成英文，按 Esc 取消。"]


def page_with(english, chinese):
    """Lines of English, and under them (further in, as a picture of a window on the page) lines of Chinese."""
    page = Image.new("RGB", (760, 60 + 30 * len(english) + 30 * len(chinese)), (255, 255, 255))
    rows = [(24, 20 + 30 * i, text, latin, INK) for i, text in enumerate(english)]
    rows += [(60, 40 + 30 * len(english) + 30 * i, text, han, INK) for i, text in enumerate(chinese)]
    return gdi_text.draw(page, rows)


def card():
    """A card in Chinese: a small heading in English above its title, three buttons in English under its text."""
    page = Image.new("RGB", (640, 250), (255, 255, 255))
    d = ImageDraw.Draw(page)
    d.rounded_rectangle((12, 12, 628, 238), 10, outline=(214, 214, 214))
    d.rounded_rectangle((372, 186, 470, 220), 8, outline=(200, 200, 200))
    d.rounded_rectangle((482, 186, 606, 220), 8, fill=(40, 40, 40))
    return gdi_text.draw(page, [(32, 30, "Suggested task", small, GREY),
                                (32, 58, "核实并修复审查报告里的问题", title, INK),
                                (32, 96, "逐条核实审查报告里列出的问题：每条先重现，再用大白话说明影响，", han, GREY),
                                (32, 122, "你说修才动手。改动只留在本地，不上传；每处理完一条再取下一条。", han, GREY),
                                (32, 148, "同一时间只让一个对话改这个仓库，排版那一块留到以后再说。", han, GREY),
                                (32, 196, "Options", button, GREY),
                                (388, 196, "Do it here", button, INK),
                                (498, 196, "Start session", button, (255, 255, 255))])


def about():
    """A page in Chinese with names and values in other letters, each at the far side of the row of its label."""
    rows = [(32, 30, "设备规格", title, INK), (32, 64, "这些信息可以复制给技术支持人员，方便他们了解这台电脑的情况。", han, GREY)]
    for i, (label, value) in enumerate((("设备名称", "DESKTOP-7Q2KLMN"), ("处理器", "Intel(R) Core(TM) i7-12700H"), ("系统类型", "64 位操作系统"),
                                        ("版本", "Windows 11 Pro"), ("产品 ID", "00330-80000-00000-AA123"))):
        rows += [(32, 104 + 34 * i, label, han, INK), (300, 104 + 34 * i, value, button, GREY)]
    return gdi_text.draw(Image.new("RGB", (640, 290), (255, 255, 255)), rows)


class Light:
    def place(self, crop, lines):
        pass


cfg = settings.load_config()


def run_job(picture, skip_chinese=True):
    """What the program does with a selection: the lines it hands to the model (one list for every time it asks) and what it reports."""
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
        fanyi.App._run_job(one, job, dataclasses.replace(cfg, target_language="简体中文", source_language="auto", skip_chinese=skip_chinese,
                                                         save_history=False, save_images=False))
    finally:
        translator.translate = real
    kinds = []
    while not events.empty():
        kinds.append(events.get_nowait()[0])
    return asked, kinds


def middle(line):
    return (line.box[0] + line.box[2]) / 2, (line.box[1] + line.box[3]) / 2


def show(lines):
    return [(l.text, l.box) for l in lines]


# 0 ---- the pictures are what they are meant to be: the engine for English reads the English lines, and the picture
# as a whole counts as Chinese (the case in which nothing was translated)
both, the_card = page_with(ENGLISH, CHINESE), card()
for name, picture in (("the page", both), ("the card", the_card)):
    assert ocr_win.inspect(picture).chinese, name + ": (the picture as a whole is not taken for Chinese here: nothing is checked)"
seen = ocr_win.recognize(both)
assert any(middle(l)[1] < 30 for l in seen) and any(30 <= middle(l)[1] < 70 for l in seen), show(seen)
seen = ocr_win.recognize(the_card)
assert any(middle(l)[1] < 40 for l in seen) and sum(middle(l)[1] > 175 for l in seen) >= 3, show(seen)
print("0 OK the pictures: lines of English among Chinese, the whole counting as Chinese")

# 1 ---- two lines of English above lines of Chinese with no word of another language in them: the two lines are
# handed to the model, the Chinese is not
plain = page_with(ENGLISH, CHINESE[0:1] + ["版本更新以后，导出对话框经过重新设计，操作更加简单清楚。", "启动速度在大多数笔记本电脑上都有明显的提升。"]
                 + CHINESE[3:5] + ["修复了粘贴很大的图片时偶尔会崩溃的问题。"] + CHINESE[7:9])
assert ocr_win.inspect(plain).chinese, "(the page with plain Chinese is not taken for Chinese here: nothing is checked)"
asked, kinds = run_job(plain)
assert len(asked) == 1 and kinds == ["job_done"], "two lines of English above eight of Chinese: asked %d times, reported %r" % (len(asked), kinds)
assert all(middle(l)[1] < 70 for l in asked[0]), "a line of the Chinese was handed over: %r" % show(l for l in asked[0] if middle(l)[1] >= 70)
assert any(middle(l)[1] < 30 for l in asked[0]) and any(30 <= middle(l)[1] < 70 for l in asked[0]), "not both lines of English: %r" % show(asked[0])
print("1 OK two lines of English above plain Chinese: the English is translated, the Chinese is left")

# 1b ---- two lines of English above nine of Chinese with words of another language inside them (hybrid graphics):
# all of it is handed over, the lines of the engine for Chinese, the English with it (the review of 2026-12-14,
# fourth round: the English alone was handed over, and the words inside the Chinese were not translated)
insp = ocr_win.inspect(both)
asked, kinds = run_job(both)
assert len(asked) == 1 and kinds == ["job_done"], "two lines of English above nine of Chinese: asked %d times, reported %r" % (len(asked), kinds)
assert len(asked[0]) == len(insp.lines), "not all of it was handed over: %r" % show(asked[0])
assert any(middle(l)[1] < 30 for l in asked[0]) and any(30 <= middle(l)[1] < 70 for l in asked[0]), "not both lines of English: %r" % show(asked[0])
print("1b OK two lines of English above Chinese with words of another language in it: all of it is handed over")

# 2 ---- the card: its heading and its three buttons are handed to the model, its title and text are not
asked, kinds = run_job(the_card)
assert len(asked) == 1 and kinds == ["job_done"], "a card in Chinese with a heading and buttons in English: asked %d times, reported %r" % (len(asked), kinds)
assert all(not 40 <= middle(l)[1] <= 175 for l in asked[0]), "a line of the Chinese was handed over: %r" % show(l for l in asked[0] if 40 <= middle(l)[1] <= 175)
assert any(middle(l)[1] < 40 for l in asked[0]), "the heading was not handed over: %r" % show(asked[0])
buttons = [l for l in asked[0] if middle(l)[1] > 175]
assert any(middle(l)[0] < 120 for l in buttons) and any(370 < middle(l)[0] < 472 for l in buttons) and any(middle(l)[0] > 482 for l in buttons), \
    "not all three buttons: %r" % show(buttons)
print("2 OK a card in Chinese with a heading and buttons in English: those are translated, the Chinese is left")

# 3 ---- Chinese with words of another language inside its lines is handed to the model as a whole, all its lines
for name, picture in (("nine lines of Chinese with a term in brackets, 'PDF' and '50 MB' in them", page_with([], CHINESE)),
                      ("lines of Chinese with the names of programs and keys in them", page_with([], NAMES)),
                      ("a page in Chinese with names and values in other letters on the rows of their labels", about())):
    insp = ocr_win.inspect(picture)
    assert insp.chinese, name + ": (the picture as a whole is not taken for Chinese here: nothing is checked)"
    asked, kinds = run_job(picture)
    assert len(asked) == 1 and kinds == ["job_done"], "%s: asked %d times, reported %r" % (name, len(asked), kinds)
    assert len(asked[0]) == len(insp.lines), "%s: not all its lines were handed over: %r" % (name, show(asked[0]))
print("3 OK Chinese with a word of another language inside a line or on the row of its label: all of it is handed over")

# 3b ---- Chinese with no words of another language in it, or with capitals alone (PDF, 50 MB), is Chinese already
for name, picture in (("one line of Chinese", page_with([], CHINESE[3:4])),
                      ("two lines of Chinese with 'PDF' and '50 MB' in them", page_with([], CHINESE[5:7]))):
    assert ocr_win.inspect(picture).chinese, name + ": (the picture as a whole is not taken for Chinese here: nothing is checked)"
    asked, kinds = run_job(picture)
    assert asked == [] and kinds == ["job_skipped"], "%s: handed over %r, reported %r" % (name, [show(a) for a in asked], kinds)
print("3b OK Chinese with no word of another language in it, or with capitals alone: nothing is translated, nothing is asked")

# 4 ---- told not to skip Chinese, everything is handed over as before
asked, kinds = run_job(both, skip_chinese=False)
assert len(asked) == 1 and any(middle(l)[1] >= 70 for l in asked[0]) and kinds == ["job_done"], (len(asked), kinds)
print("4 OK with the skipping of Chinese switched off, all of it is handed over")
print("ALL OK")
