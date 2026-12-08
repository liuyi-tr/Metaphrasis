"""A picture in a script this computer has no OCR pack for: the model lists the lines itself.

Without the pack for a script (Japanese, Korean) the OCR gives scraps: boxes that are pieces of lines, their text
wrong. They were handed to the model as lines, their places trusted. A line the scraps lay on only in part was
written into the room of a scrap: too big, too small, a piece of the original left standing beside it. Measured
on a capture of a Korean page (2026-12-03): of 57 lines 36 were reached; with the model also naming what the
scraps left out, 45; with no scraps handed over at all and the model listing every line itself, each then set on
its ink, 57, in less time than naming what was left out took.

Now, for such a picture and with Claude: no OCR lines are handed over. The model lists every line, about where it
stands and what it says, with the translation of its block (translator.OWN_RULES); each is set on the ink that is
there (ocr_win.missed_lines), and drawn. The scraps still say where the light passes while the answer is awaited.

1. the request hands over no lines and asks for every line; what comes back is the result's own lines; another
   service is asked as before
2. a picture sent smaller than it is (over 1568 pixels): the model is told the size it sees, and the places it
   names are set back to the picture's own size; so are those of the lines it names beside the OCR's
3. a line cut through by the top or bottom of the picture is left out; its block is taken with its other lines
4. a whole job: every line is drawn where it stood, and is part of the text
5. a whole job where a line is too pale to be found on its ink, and one is cut through by the bottom of the picture:
   they are not drawn, and they are still part of the text (it was only what was drawn: the text in the popup, the
   one that is copied, the one in the history, had lost them)
6. the same where the OCR's lines were handed over and the model put all of the text beside them, also where none
   of it is found on ink (its text was that of the blocks of the OCR's lines: none, 1b)

No request is made: the model's answers are made up here. The program's own windows, far off the screen."""
from _app import APP

import dataclasses
import json
import tempfile
import time
import types
from pathlib import Path

from PIL import Image, ImageChops

import settings

settings.CONFIG_PATH = Path(tempfile.mkdtemp()) / "config.ini"  # (nothing is written to the folder under test)

import fanyi
import gdi_text
import ocr_win
import render
import translator
import winapi
from ocr_win import OcrLine

WHITE, INK = (255, 255, 255), (31, 31, 31)
M = translator.Missed
asked = []


def answering(data):
    def fake_call(cfg, params, on_text, plain=False, alive=None):
        asked.append(params)
        text = json.dumps(data, ensure_ascii=False)
        on_text(text)
        return translator._Resp(text, "end_turn", {"prompt_tokens": 10, "completion_tokens": 10})
    return fake_call


def ask(data, picture, lines, unreliable, **how):
    cfg = types.SimpleNamespace(model="claude-fable-5-2", effort="low", target_language="简体中文", provider="claude", api_key="x", proxy="")
    for k, v in how.items():
        setattr(cfg, k, v)
    del asked[:]
    real = translator._call
    translator._call = answering(data)
    try:
        return translator.translate(cfg, picture, lines, unreliable=unreliable)
    finally:
        translator._call = real


def said_to_model():
    return asked[0]["messages"][0]["content"][1]["text"]


# 1 ---- the request and the answer
small = Image.new("RGB", (640, 300), WHITE)
scraps = [OcrLine(0, "口本", (20, 30, 90, 50)), OcrLine(1, "", (130, 31, 200, 49)), OcrLine(2, "卜", (20, 80, 44, 98))]
named = [{"lines": [{"left": 20, "top": 30, "right": 300, "bottom": 50, "text": "ノートのバックアップ"}], "translation": "备份笔记本"},
         {"lines": [{"left": 20, "top": 80, "right": 260, "bottom": 98, "text": "設定を開く"}, {"left": 20, "top": 104, "right": 180, "bottom": 122, "text": "同期をオンにする"}],
          "translation": "打开设置，开启同步"}]
result = ask({"blocks": [], "extra": named}, small, scraps, True)
text = said_to_model()
assert " | " not in text, "the OCR's scraps are handed to the model as lines:\n%s" % text
assert "extra" in asked[0]["system"] and "extra" in asked[0]["output_config"]["format"]["schema"]["properties"], "the model is not asked to list the lines itself"
assert result.blocks == [] and len(result.extra) == 2, "the lines the model listed are not the result's: blocks %r, extra %r" % (result.blocks, result.extra)
assert result.extra[1].lines[1] == ((20, 104, 180, 122), "同期をオンにする"), result.extra[1]
assert result.translation_text == "备份笔记本\n打开设置，开启同步", repr(result.translation_text)
print("1a OK with no pack for the script, no OCR lines are handed over: the model lists every line, and they are the result's")

result = ask({"blocks": [{"line_ids": [0, 1], "translation": "备份笔记本"}, {"line_ids": [2], "translation": "打开设置"}]}, small, scraps, True,
             provider="openai", base_url="http://127.0.0.1:9", company="", vision="auto")
assert " | " in said_to_model() and asked[0]["system"] == translator.system_prompt("简体中文") and result.extra == [] and len(result.blocks) == 2, \
    "another service is not asked as before"
result = ask({"blocks": [{"line_ids": [], "translation": "备份笔记本"}], "extra": []}, small, scraps, True)
assert result.extra == [] and [b.translation for b in result.blocks] == ["备份笔记本"], "an answer with text and no lines is lost: %r" % (result,)
# the OCR's lines handed over (a script there is a pack for), and the model put all of the text beside them: that is
# the text of the result (it was that of the blocks of the OCR's lines, none: what of it was not drawn was lost)
lines = [OcrLine(0, "Bqckvp yovr", (20, 30, 110, 50))]
result = ask({"blocks": [], "extra": named}, small, lines, False)
assert " | " in said_to_model() and result.blocks == [] and len(result.extra) == 2, (result.blocks, result.extra)
assert result.translation_text == "备份笔记本\n打开设置，开启同步", repr(result.translation_text)
print("1b OK another service is asked as before; an answer that lists no lines but has the text is kept as text; "
      "all of the text beside the OCR's lines is the text")

# 2 ---- a picture that is sent smaller than it is
big = Image.new("RGB", (2000, 1200), WHITE)
probe = Image.new("L", big.size)
probe.thumbnail((translator.MAX_IMAGE_EDGE, translator.MAX_IMAGE_EDGE))
sw, sh = probe.size
k = big.width / sw
assert sw == 1568 and 1.2 < k < 1.3, (sw, sh)
result = ask({"blocks": [], "extra": [{"lines": [{"left": 784, "top": 470, "right": 1176, "bottom": 486, "text": "設定を開く"}], "translation": "打开设置"}]}, big, scraps, True)
assert "%d×%d" % (sw, sh) in said_to_model() and "2000" not in said_to_model(), "the model is not told the size of the picture it sees:\n%s" % said_to_model()
box = result.extra[0].lines[0][0]
want = (784 * k, 470 * k, 1176 * k, 486 * k)
assert all(abs(a - b) <= 1.5 for a, b in zip(box, want)), "a place named in the size the model sees is not set back to the picture's: %r, wanted about %r" % (box, want)

listed = [OcrLine(0, "Your changes have been saved.", (1000, 600, 1500, 630)), OcrLine(1, "Close", (100, 100, 180, 124))]
result = ask({"blocks": [{"line_ids": [0], "translation": "你的更改已保存。"}, {"line_ids": [1], "translation": "关闭"}],
              "extra": [{"lines": [{"left": 784, "top": 784, "right": 941, "bottom": 800, "text": "Sign out"}], "translation": "退出"}]}, big, listed, False)
text = said_to_model()
assert "%d×%d" % (sw, sh) in text and "0 | %d,%d," % (round(1000 / k), round(600 / k)) in text, "the OCR's lines are not given in the size the model sees:\n%s" % text
box = result.extra[0].lines[0][0]
want = (784 * k, 784 * k, 941 * k, 800 * k)
assert all(abs(a - b) <= 1.5 for a, b in zip(box, want)), "a line named beside the OCR's is not set back to the picture's size: %r, wanted about %r" % (box, want)
assert [b.line_ids for b in result.blocks] == [[0], [1]], result.blocks

result = ask({"blocks": [{"line_ids": [0], "translation": "你的更改已保存。"}], "extra": []}, small, [OcrLine(0, "Your changes have been saved.", (20, 30, 260, 50))], False)
assert "640×300" in said_to_model() and "0 | 20,30,240,20 |" in said_to_model(), said_to_model()
result = ask({"blocks": [{"line_ids": [0], "translation": "你的更改已保存。"}]}, big, listed, False, provider="openai", base_url="http://127.0.0.1:9", company="", vision="auto")
assert "2000×1200" in said_to_model() and "0 | 1000,600,500,30 |" in said_to_model(), "the request to another service is not as it was:\n%s" % said_to_model()
print("2 OK a picture sent smaller: sizes and places are given as the model sees them and set back; a small picture and another service are as before")

# 3 ---- a line cut through by the bottom of the picture
F15 = gdi_text.font(15, False, "latin")
tall = Image.new("RGB", (700, 240), WHITE)
rows = [(40, 150, "The fair is open from nine in the morning until"), (40, 172, "seven in the evening on all three days of it, and"), (40, 194, "everybody is welcome to come and look.")]
whole = gdi_text.draw(tall, [(x, base, text, F15, INK) for x, base, text in rows])
cut = whole.crop((0, 0, 700, 188))      # (the third line is cut through its letters)
boxes = [ImageChops.difference(gdi_text.draw(tall, [(x, base, text, F15, INK)]), tall).getbbox() for x, base, text in rows]
assert boxes[2][1] < 188 < boxes[2][3], "(the third line is not cut by the edge: nothing is checked) %r" % (boxes[2],)
third = (boxes[2][0], boxes[2][1], boxes[2][2], 188)
taken = ocr_win.missed_lines(cut, [], [M([(boxes[0], rows[0][2]), (boxes[1], rows[1][2]), (third, rows[2][2])], "书展三天均为上午九点至晚上七点开放，欢迎大家前来参观。")])
assert len(taken) == 1 and len(taken[0][0]) == 2, "a paragraph whose last line is cut by the edge of the picture: taken %r" % ([(len(t[0]), t[1]) for t in taken],)
assert [max(abs(a - b) for a, b in zip(l.box, box)) <= 1 for l, box in zip(taken[0][0], boxes)] == [True, True], [l.box for l in taken[0][0]]
assert ocr_win.missed_lines(cut, [], [M([(third, rows[2][2])], "欢迎大家前来参观。")]) == [], "a line cut through by the edge is taken by itself"
print("3 OK a line cut through by the edge of the picture is left out, and its block is taken with its other lines")

# 4 ---- a whole job
class NoHotkeys:  # (no key of the machine is taken for this check)
    def __init__(self, bindings, events):
        self.bindings = bindings

    def start(self):
        pass

    def set_esc(self, enabled):
        pass


winapi.HotkeyThread = NoHotkeys
run_job = fanyi.App._run_job
app = fanyi.App()
app._start_hotkeys()
app._run_job = lambda job, cfg: None      # (the job's own thread does nothing: the job is run below, where it can be watched)
cfg = dataclasses.replace(settings.load_config(), target_language="简体中文", source_language="auto", skip_chinese=True, save_history=False, save_images=False)
app._checked_config = lambda: cfg
errors = []
app.toast = lambda text, *a, **k: None
app.show_error = lambda message, *a, **k: errors.append(message)
app.root.report_callback_exception = lambda kind, value, trace: errors.append("%s: %s" % (kind.__name__, value))

J20, J15 = gdi_text.font(20, True, "ja"), gdi_text.font(15, False, "ja")
bare = Image.new("RGB", (700, 300), WHITE)
texts = [(40, 60, "ノートのバックアップ", J20), (40, 110, "ノートはまずこのパソコンに保存されます。", J15),
         (40, 134, "オンラインのときにコピーが送られます。", J15), (40, 200, "設定を開く", J15)]
page = gdi_text.draw(bare, [(x, base, text, f, INK) for x, base, text, f in texts])
true = [ImageChops.difference(gdi_text.draw(bare, [(x, base, text, f, INK)]), bare).getbbox() for x, base, text, f in texts]
FAR = (-3200, -2400, *page.size)
off = lambda box, d: (box[0] + d[0], box[1] + d[1], box[2] + d[2], box[3] + d[3])
LISTED = [M([(off(true[0], (3, -2, -4, 2)), texts[0][2])], "备份笔记本"),
          M([(off(true[1], (-3, 2, 5, -2)), texts[1][2]), (off(true[2], (2, 1, -3, 2)), texts[2][2])], "笔记本会先保存在这台电脑上，联网时再把副本发送出去。"),
          M([(off(true[3], (4, 3, -2, -1)), texts[3][2])], "打开设置")]
# what the engines here make of it: nothing in English, pieces of lines in "Chinese"
PIECES = [OcrLine(0, "丿一卜", (true[0][0], true[0][1], true[0][0] + 70, true[0][3])), OcrLine(1, "口", (true[1][0] + 90, true[1][1], true[1][0] + 150, true[1][3]))]


def wait(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.root.update()
        time.sleep(0.01)


def a_job(read=None):
    """read: the lines the engine for English reads (not given: a picture in a script this computer has no pack for)"""
    handed = {}

    def fake_translate(cfg, image, ocr_lines, on_progress=None, cancelled=None, unreliable=False):
        handed["unreliable"] = unreliable
        # (as translator.translate gives it, 1b: with no blocks, the text of the lines the model named is the text)
        text = "\n".join(m.translation for m in LISTED)
        return translator.Result(blocks=[], source_text="", translation_text=text, first_text_seconds=0.1, usage=None, extra=list(LISTED))

    drawings = []
    real_draw = render.render_translation

    def watched(img, lines, blocks, memo=None, **more):
        out = real_draw(img, lines, blocks, memo, **more)
        drawings.append((list(lines), list(blocks), out))
        return out

    app.mode = "overlay"
    del errors[:]
    job = app._start_job(cfg, FAR, page)
    kept = ocr_win.recognize, ocr_win.inspect, ocr_win.has_language, translator.translate, render.render_translation
    ocr_win.recognize, translator.translate, render.render_translation = (lambda img, lang="en": [OcrLine(l.id, l.text, l.box) for l in read or []]), fake_translate, watched
    ocr_win.inspect = lambda img: ocr_win.Inspection(False, not read, [] if read else [OcrLine(l.id, l.text, l.box) for l in PIECES])
    ocr_win.has_language = lambda prefix: False
    try:
        run_job(app, job, cfg)
    finally:
        ocr_win.recognize, ocr_win.inspect, ocr_win.has_language, translator.translate, render.render_translation = kept
    done = None
    while not app.events.empty():
        ev = app.events.get_nowait()
        if ev[0] == "job_done":
            done = ev[2]
        app._handle(ev)
    wait(0.3)
    for w in [w for w in app.windows if isinstance(w, fanyi.TextPopup) and w.alive]:
        w.close()
    if job.overlay.alive:
        job.overlay.close()
    job.light.close_now()
    wait(0.2)
    return done, drawings, handed


def changed(picture, box):
    diff = ImageChops.difference(picture.crop(box), page.crop(box)).convert("L").point(lambda v: 255 if v > 60 else 0)
    return diff.histogram()[255]


done, drawings, handed = a_job()
assert handed.get("unreliable") is True, "(the job did not take the picture for one it has no pack for: nothing is checked) %r" % (handed,)
assert done is not None and not errors, (done, errors)
assert done.overlay is not None, "the lines the model listed itself are not drawn: the translation is shown as text only"
for box, (_, _, text, _) in zip(true, texts):
    assert changed(done.overlay, box) > 40, "the line %r stands in the picture as it was" % text
assert all(m.translation in done.text for m in LISTED), done.text
last_lines, last_blocks, _ = drawings[-1]
assert len(last_blocks) == 3 and sorted(len(b.line_ids) for b in last_blocks) == [1, 1, 2], last_blocks
assert all(any(max(abs(a - b) for a, b in zip(l.box, box)) <= 1 for l in last_lines) for box in true), "the lines are not drawn where they stand: %r, they stand at %r" % (
    [l.box for l in last_lines], true)
assert not any(l.box == PIECES[0].box for l in last_lines), "a scrap of the OCR is among the lines that are drawn"
print("4 OK a whole job: every line the model listed is drawn where it stood, and is part of the text; no scrap of the OCR is drawn")

# 5 ---- lines that are not drawn are part of the text all the same
PALE = (232, 232, 232)  # (on white: too little apart from it to be told for ink)
tall = Image.new("RGB", (700, 330), WHITE)
texts5 = [(40, 60, "ノートのバックアップ", J20, INK), (40, 130, "ノートはまずこのパソコンに保存されます。", J15, PALE),
          (40, 200, "設定を開く", J15, INK), (40, 280, "オンラインのときにコピーが送られます。", J15, INK)]
whole = gdi_text.draw(tall, [(x, base, text, f, colour) for x, base, text, f, colour in texts5])
true5 = [ImageChops.difference(gdi_text.draw(tall, [(x, base, text, f, colour)]), tall).getbbox() for x, base, text, f, colour in texts5]
edge = (true5[3][1] + true5[3][3]) // 2
page = whole.crop((0, 0, 700, edge))   # (the last line is cut through its letters)
true5[3] = (true5[3][0], true5[3][1], true5[3][2], edge)
LISTED = [M([(true5[0], texts5[0][2])], "备份笔记本"), M([(true5[1], texts5[1][2])], "笔记本会先保存在这台电脑上。"),
          M([(true5[2], texts5[2][2])], "打开设置"), M([(true5[3], texts5[3][2])], "联网时会把副本发送出去。")]
taken = ocr_win.missed_lines(page, [], LISTED)
assert [t[1] for t in taken] == ["备份笔记本", "打开设置"], "(the pale line or the cut one is taken: nothing is checked) %r" % ([t[1] for t in taken],)
done, drawings, handed = a_job()
assert handed.get("unreliable") is True and done is not None and not errors, (handed, done, errors)
assert done.overlay is not None and len(drawings[-1][1]) == 2, "the two lines that stand on ink are not what is drawn: %r" % (drawings[-1][1],)
assert done.text == "\n".join(m.translation for m in LISTED), "lines that are not drawn are lost from the text: %r" % done.text
print("5 OK a line too pale to be found, and one cut by the edge, are not drawn, and are part of the text in their places")

# 6 ---- the OCR's lines were handed over, and the model put all of the text beside them (they were scraps of no use):
# the same; also where none of it is found on ink
SCRAP = [OcrLine(0, "Bqckvp yovr", (true5[0][0], true5[0][1], true5[0][0] + 90, true5[0][3]))]
done, drawings, handed = a_job(read=SCRAP)
assert handed.get("unreliable") is False and done is not None and not errors, (handed, done, errors)
assert done.overlay is not None and done.text == "\n".join(m.translation for m in LISTED), "the OCR's lines handed over, and all the text beside them: %r" % done.text
LISTED = [LISTED[1], LISTED[3]]  # (the pale line and the cut one)
done, drawings, handed = a_job(read=SCRAP)
assert done is not None and not errors and done.text == "\n".join(m.translation for m in LISTED), "none of the text beside the OCR's lines drawn: %r" % (done and done.text)
print("6 OK the OCR's lines handed over and all of the text named beside them: all of it is the text, what is not drawn too")
print("ALL OK")
