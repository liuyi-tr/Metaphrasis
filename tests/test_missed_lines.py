"""Text the OCR did not list is translated too, where it stands.

The OCR leaves lines out: small text on a dark ground, a line beside a picture, a word at the edge. The model sees
the picture and translated only what the OCR had listed; what the OCR had left out stayed in the picture as it was,
among the translated lines. The other conversation measured it on six public pages (2026-12-03, tools/local/gap): of
249 lines the program's path of today reached 219; with the model asked to name what the OCR left out, 235.

Now the model is asked for those lines as well (translator.EXTRA_RULES): each with about where it stands and what it
says, and the translation of the block. About where: the model's boxes are off by a few pixels (2 at the middle, 16
at the worst, as measured). So each is set on the ink that is really there (ocr_win.settle: the user's thought of
finding the ink ourselves, the other conversation's code for it); where there is no ink, it is not taken, and
neither is one that lies on a line the OCR did list. What is left is drawn as the lines of the OCR are.

1. the request asks for them and the answer is read: what is not a line is left out; an answer in the old shape, a
   service other than Claude and a picture with no OCR lines are as before
2. a box that is about right is set on its ink; a place with no ink gives nothing
3. the lines the model named, as lines to draw: on ink and not listed already; else not taken
4. a whole job: the line the OCR left out is drawn where it stood, and is part of the text; one named where nothing
   is, is not

No request is made: the model's answers are made up here. The program's own windows, far off the screen."""
from _app import APP

import dataclasses
import json
import tempfile
import time
import types
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

import settings

settings.CONFIG_PATH = Path(tempfile.mkdtemp()) / "config.ini"  # (nothing is written to the folder under test)

import fanyi
import gdi_text
import ocr_win
import render
import translator
import winapi
from ocr_win import OcrLine

WHITE, INK, DARK, PALE = (255, 255, 255), (31, 31, 31), (34, 40, 52), (226, 230, 238)


def font(px):
    return gdi_text.font(px, False, "latin")


def ink_box(bare, x, base, text, f, colour=INK):
    alone = gdi_text.draw(bare, [(x, base, text, f, colour)])
    return ImageChops.difference(alone, bare).getbbox()


# 1 ---- the request and the answer
SIZE = (640, 300)
picture = Image.new("RGB", SIZE, WHITE)
listed = [OcrLine(0, "Your changes have been saved.", (20, 30, 260, 50)), OcrLine(1, "Close", (20, 80, 70, 98))]
asked = []


def answering(data):
    def fake_call(cfg, params, on_text, plain=False, alive=None):
        asked.append(params)
        text = json.dumps(data, ensure_ascii=False)
        on_text(text)
        return translator._Resp(text, "end_turn", {"prompt_tokens": 10, "completion_tokens": 10})
    return fake_call


def ask(data, lines=listed, **how):
    cfg = types.SimpleNamespace(model="claude-fable-5-2", effort="low", target_language="简体中文", provider="claude", api_key="x", proxy="")
    for k, v in how.items():
        setattr(cfg, k, v)
    del asked[:]
    real = translator._call
    translator._call = answering(data)
    try:
        return translator.translate(cfg, picture, lines)
    finally:
        translator._call = real


BLOCKS = [{"line_ids": [0], "translation": "你的更改已保存。"}, {"line_ids": [1], "translation": "关闭"}]
good = {"lines": [{"left": 300, "top": 200, "right": 420, "bottom": 216, "text": "Sign out everywhere"}], "translation": "在所有设备上退出"}
two = {"lines": [{"left": 20, "top": 140, "right": 300, "bottom": 156, "text": "The fair is open from nine"},
                 {"left": 20, "top": 162, "right": 240, "bottom": 178, "text": "until seven in the evening."}], "translation": "书展从九点开放到晚上七点。"}
result = ask({"blocks": BLOCKS, "extra": [good, two]})
assert asked and "extra" in asked[0]["system"] and "extra" in asked[0]["output_config"]["format"]["schema"]["properties"], \
    "the request does not ask for the lines the OCR left out"
assert [b.line_ids for b in result.blocks] == [[0], [1]], result.blocks
got = getattr(result, "extra", None)
assert got and len(got) == 2, "the lines the model named are not in the result: %r" % (got,)
assert got[0].translation == "在所有设备上退出" and got[0].lines == [((300, 200, 420, 216), "Sign out everywhere")], got[0]
assert len(got[1].lines) == 2 and got[1].lines[1][0] == (20, 162, 240, 178), got[1]
print("1a OK the request asks for the lines the OCR left out, and the answer's are in the result")

bad = [
    "not a block",
    {"lines": [], "translation": "没有行"},
    {"lines": [{"left": 10, "top": 10, "right": 90, "bottom": 26, "text": "No translation"}], "translation": "  "},
    {"lines": [{"left": 90, "top": 10, "right": 10, "bottom": 26, "text": "ends before it begins"}], "translation": "反了"},
    {"lines": [{"left": 700, "top": 10, "right": 780, "bottom": 26, "text": "outside the picture"}], "translation": "在外面"},
    {"lines": [{"left": "12", "top": 10, "right": 90, "bottom": 26, "text": "a word for a number"}], "translation": "不是数"},
    {"lines": [{"left": 10, "top": 10, "right": 90, "text": "no bottom"}], "translation": "缺一边"},
    {"lines": [{"left": 10, "top": 10, "right": 90, "bottom": 26, "text": "fine"}, {"left": 5, "top": 400, "right": 90, "bottom": 420, "text": "below the picture"}],
     "translation": "一行在外面"},
]
result = ask({"blocks": BLOCKS, "extra": bad + [good]})
assert [m.translation for m in result.extra] == ["在所有设备上退出"], "what is not a line was taken: %r" % ([m.translation for m in result.extra],)
edge = {"lines": [{"left": -3, "top": 280.6, "right": 120, "bottom": 304, "text": "at the edge"}], "translation": "在边上"}
result = ask({"blocks": BLOCKS, "extra": [edge]})
assert result.extra and result.extra[0].lines[0][0] == (0, 281, 120, 300), "a box that runs a little out of the picture is not cut to it: %r" % (result.extra,)
print("1b OK what is not a line of the picture is left out; a box that runs a little over the edge is cut to the picture")

result = ask({"blocks": BLOCKS})
assert result.extra == [] and len(result.blocks) == 2, result
result = ask({"blocks": BLOCKS, "extra": None})
assert result.extra == [] and len(result.blocks) == 2, result
print("1c OK an answer in the old shape, with no extra lines, is read as before")

result = ask({"blocks": BLOCKS, "extra": [good]}, provider="openai", base_url="http://127.0.0.1:9", company="", vision="auto")
assert "extra" not in asked[0]["system"] and result.extra == [], "another service is asked for the extra lines (not measured there): %r" % (result.extra,)
assert asked[0]["system"] == translator.system_prompt("简体中文"), "the request to another service is not as it was"
result = ask({"blocks": [{"line_ids": [], "translation": "你的更改已保存。"}], "extra": [good]}, lines=[])
assert "extra" not in asked[0]["system"] and result.extra == [], "with no OCR lines at all the answer is text, as before"
print("1d OK not asked of a service other than Claude, nor for a picture with no OCR lines: those are as before")

# 2 ---- a box that is about right is set on its ink
bare = Image.new("RGB", (700, 360), WHITE)
pen = ImageDraw.Draw(bare)
pen.rectangle((380, 150, 680, 330), fill=DARK)           # a dark card: its text is pale, and small
pen.line((40, 120, 660, 120), fill=(200, 204, 212))       # a rule across the page
F16, F13 = font(16), font(13)
texts = [(40, 60, "Your changes have been saved.", F16, INK), (40, 100, "Close this window to go on", F16, INK),
         (400, 190, "Signed in on three devices", F13, PALE), (400, 250, "Sign out everywhere", F13, PALE)]
page = gdi_text.draw(bare, texts)
true = [ink_box(bare, *t) for t in texts]
mask = ocr_win.ink_mask(page)
for (l, t, r, b), off in ((true[2], (5, -4, -6, 3)), (true[3], (-7, 3, 9, -2)), (true[1], (4, 2, -3, 4)), (true[2], (0, 0, 0, 0))):
    near = (l + off[0], t + off[1], r + off[2], b + off[3])
    got = ocr_win.settle(mask, near)
    assert got is not None and max(abs(a - c) for a, c in zip(got, (l, t, r, b))) <= 1, "a box given as %r is set at %r; the ink is at %r" % (near, got, (l, t, r, b))
assert ocr_win.settle(mask, (60, 200, 240, 216)) is None, "a place with no ink: %r" % (ocr_win.settle(mask, (60, 200, 240, 216)),)
assert ocr_win.settle(mask, (400, 290, 560, 306)) is None, "a place on the card with no ink: %r" % (ocr_win.settle(mask, (400, 290, 560, 306)),)
assert ocr_win.settle(mask, (300, 113, 500, 127)) is None, "a rule across the page is taken for text: %r" % (ocr_win.settle(mask, (300, 113, 500, 127)),)
print("2 OK a box that is a few pixels off is set on its ink, on a white ground and on a dark card; where there is no ink, nothing")

# 3 ---- the lines the model named, as lines to draw
known = [OcrLine(0, texts[0][2], true[0]), OcrLine(1, texts[1][2], true[1])]
M = translator.Missed
off = lambda box, d: (box[0] + d[0], box[1] + d[1], box[2] + d[2], box[3] + d[3])
named = [
    M([(off(true[2], (4, -3, -5, 2)), texts[2][2])], "已在三台设备上登录"),
    M([((60, 200, 240, 216), "Nothing is here")], "这里什么也没有"),                    # no ink
    M([(off(true[1], (3, 2, -4, -2)), texts[1][2])], "关闭此窗口以继续"),                # the OCR listed it
    M([(off(true[3], (-6, 2, 7, -3)), texts[3][2])], "在所有设备上退出"),
    M([(off(true[2], (0, 0, 0, 0)), texts[2][2])], "又说了一遍"),                        # named twice
]
taken = ocr_win.missed_lines(page, known, named)
assert [text for _, text, _ in taken] == ["已在三台设备上登录", "在所有设备上退出"], "taken: %r" % ([text for _, text, _ in taken],)
new = [l for lines, _, _ in taken for l in lines]
assert [l.id for l in new] == [2, 3] and [l.text for l in new] == [texts[2][2], texts[3][2]], new
assert all(max(abs(a - c) for a, c in zip(l.box, box)) <= 1 for l, box in zip(new, (true[2], true[3]))), [l.box for l in new]
print("3 OK of the lines the model named, those on ink that the OCR had not listed are taken, with numbers of their own, once")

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
FAR = (-3200, -2400, *page.size)
SAID = {0: "你的更改已保存。", 1: "关闭此窗口以继续"}


def wait(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.root.update()
        time.sleep(0.01)


def a_job(extra):
    """One job on the page; the OCR lists its first two lines only. (the job, what was drawn last, the lines and blocks of every drawing)"""
    def fake_recognize(img, lang="en"):
        return [OcrLine(l.id, l.text, l.box) for l in known]

    def fake_translate(cfg, image, ocr_lines, on_progress=None, cancelled=None, unreliable=False):
        assert [l.id for l in ocr_lines] == [0, 1], ocr_lines
        blocks = [translator.Block([i], SAID[i]) for i in (0, 1)]
        return dataclasses.replace(translator.make_result(ocr_lines, blocks, first_text_seconds=0.1, usage=None), extra=list(extra))

    drawings = []
    real_draw = render.render_translation

    def watched(img, lines, blocks, memo=None, **more):
        out = real_draw(img, lines, blocks, memo, **more)
        drawings.append((list(lines), list(blocks), out))
        return out

    app.mode = "overlay"
    del errors[:]
    job = app._start_job(cfg, FAR, page)
    kept = ocr_win.recognize, ocr_win.inspect, translator.translate, render.render_translation
    ocr_win.recognize, translator.translate, render.render_translation = fake_recognize, fake_translate, watched
    ocr_win.inspect = lambda img: ocr_win.Inspection(False, False, [])
    try:
        run_job(app, job, cfg)
    finally:
        ocr_win.recognize, ocr_win.inspect, translator.translate, render.render_translation = kept
    done = None
    while not app.events.empty():
        ev = app.events.get_nowait()
        if ev[0] == "job_done":
            done = ev[2]
        app._handle(ev)
    wait(0.3)
    if job.overlay.alive:
        job.overlay.close()
    job.light.close_now()
    wait(0.2)
    return done, drawings


def changed(picture, box):
    """How much of a box of the page is no longer as it was."""
    diff = ImageChops.difference(picture.crop(box), page.crop(box)).convert("L").point(lambda v: 255 if v > 60 else 0)
    return diff.histogram()[255]


done, drawings = a_job([M([(off(true[3], (-6, 2, 7, -3)), texts[3][2])], "在所有设备上退出")])
assert done is not None and not errors, (done, errors)
assert done.overlay is not None, "nothing was drawn"
assert changed(done.overlay, true[3]) > 40, "the line the OCR left out stands in the picture as it was: its translation is not drawn (%d pixels of it changed)" % changed(done.overlay, true[3])
assert "在所有设备上退出" in done.text and done.text.index(SAID[1]) < done.text.index("在所有设备上退出"), "its translation is not part of the text: %r" % done.text
assert changed(done.overlay, true[2]) == 0, "a line nobody named was touched"
last_lines, last_blocks, _ = drawings[-1]
mine = [b for b in last_blocks if b.translation == "在所有设备上退出"]
assert mine and len(mine[0].line_ids) == 1, last_blocks
where = next(l.box for l in last_lines if l.id == mine[0].line_ids[0])
assert max(abs(a - c) for a, c in zip(where, true[3])) <= 1, "it is drawn at %r, the line stands at %r" % (where, true[3])
print("4a OK a whole job: the line the OCR left out is drawn where it stood, and its translation is part of the text")

done, drawings = a_job([M([((60, 200, 240, 216), "Nothing is here")], "这里什么也没有")])
assert done is not None and not errors and done.overlay is not None, (done, errors)
assert "这里什么也没有" not in done.text, "a line named where nothing is, is part of the text: %r" % done.text
assert changed(done.overlay, (40, 180, 360, 240)) == 0, "something was drawn where there was nothing"
assert changed(done.overlay, true[0]) > 40, "(the lines of the OCR are not drawn: nothing is checked)"
print("4b OK a line named where there is no ink is not drawn, and is not part of the text")

done_plain, _ = a_job([])
done_again, _ = a_job([M([((60, 200, 240, 216), "Nothing is here")], "这里什么也没有")])
assert ImageChops.difference(done_plain.overlay, done_again.overlay).getbbox() is None and done_plain.text == done_again.text
print("4c OK with nothing taken, the picture and the text are what they are without the extra lines")
print("ALL OK")
