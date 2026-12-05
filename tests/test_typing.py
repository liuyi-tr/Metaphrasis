"""Overlay mode types the translation in as it arrives (for 1.2): each block of the translation comes out character by
character as soon as the block is finished, each one fading in with a soft light on it that then dies away; the
original gives way where the typing is, a little ahead of the newest character, so nothing vanishes all at once; the
typing keeps up with the API; when everything is out the picture is exactly the one that is drawn without the effect.
No API: the local OCR reads a test picture and made-up translations are drawn. Windows are opened but kept off-screen.
usage: test_typing.py [app dir]"""
import math, os, queue, sys, tempfile, tkinter as tk, types
from pathlib import Path
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import i18n, settings

settings.CONFIG_PATH = Path(tempfile.mkdtemp()) / "config.ini"
i18n.set_language("zh")
import ocr_win, render, translator, typing_fx, fanyi

HERE = Path(__file__).resolve().parent
img = Image.open(HERE / "data" / "page_light.png").convert("RGB")
lines = ocr_win.recognize(img)
assert len(lines) >= 20, len(lines)
WORDS = ["概览", "从模板开始", "选一个起点，再按你的项目调整。", "缺陷猎手", "自选股扫描器", "客服智能体", "事件指挥官", "每周摘要", "会议纪要助手", "夜间回归巡检",
         "账单导出", "流失预警"]
single = [l for l in lines if len(l.text) >= 6][:len(WORDS)]
blocks = [translator.Block([l.id], w) for l, w in zip(single, WORDS)]
assert len(blocks) >= 10


def same(a, b):
    return a.size == b.size and ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox() is None


# ---------- 1) the renderer says where it drew, and can add blocks to a picture it made before ----------
plain = render.render_translation(img, lines, blocks, {}, lang="zh")
parts = []
told = render.render_translation(img, lines, blocks, {}, lang="zh", parts=parts)
assert same(plain, told), "asking where the blocks were drawn must not change the picture"
assert [p["key"] for p in parts] == [tuple(b.line_ids) for b in blocks], [p["key"] for p in parts]
for p, b in zip(parts, blocks):
    assert len(p["cover"]) == 4 and len(p["bg"]) == 3 and len(p["fg"]) == 3 and p["lines"], p
    assert "".join(text for _, _, text, _ in p["lines"]).replace(" ", "") == b.translation.replace(" ", ""), p["lines"]
    for x, base, text, font in p["lines"]:
        assert 0 <= x < img.width and 0 < base <= img.height + 4 and font.getlength(text) > 0
memo, first, rest = {}, [], []
one = render.render_translation(img, lines, blocks[:4], memo, lang="zh", parts=first)
kept = one.copy()
two = render.render_translation(img, lines, blocks[4:], memo, lang="zh", parts=rest, onto=one)
assert same(one, kept), "the picture that is added to is not itself changed"
assert [p["key"] for p in first + rest] == [p["key"] for p in parts]
assert same(two, plain), "blocks added one batch after the other give the same picture as all at once"
assert not same(one, img) and not same(one, two)
print("1 OK the renderer reports where each block was drawn, and adds new blocks to an earlier picture")


# ---------- 2) the typing ----------
class Overlay:
    """What the typing needs of the result window: a canvas with the picture on it."""

    def __init__(self, root, picture):
        self.alive, self.text, self.image, self.shown = True, "", picture, picture
        self.win = tk.Toplevel(root)
        self.win.geometry("+-4000+-4000")
        self.canvas = tk.Canvas(self.win, width=picture.width, height=picture.height, highlightthickness=0, bd=0)
        self.canvas.pack()
        from PIL import ImageTk
        self._photo = ImageTk.PhotoImage(picture, master=self.win)
        self.item = self.canvas.create_image(0, 0, anchor="nw", image=self._photo)

    def _display(self, picture):
        self.shown = picture.copy()

    def patches(self):
        return [i for i in self.canvas.find_all() if i != self.item]


root = tk.Tk()
root.withdraw()
now = [100.0]
later = []


def typer_for(overlay, **more):
    return typing_fx.Typer(overlay, clock=lambda: now[0], schedule=lambda ms, fn: later.append(fn), **more)


def run(seconds, step=0.02, watch=None):
    """Let the time pass in frames; watch(t) is called after each frame."""
    end = now[0] + seconds
    while now[0] < end - 1e-9:
        now[0] += step
        due, later[:] = later[:], []
        for fn in due:
            fn()
        if watch:
            watch(now[0])


started, gave = [], []
o = Overlay(root, img)
typer = typer_for(o, started=lambda: started.append(now[0]), giving=gave.append)
chars = sum(len(text.replace(" ", "")) for p in first for _, _, text, _ in p["lines"])
t0 = now[0]
typer.add(one, first)
assert typer.running and started == [t0] and len(o.patches()) >= 1, (started, o.patches())
assert gave == [tuple(first[0]["cover"])], gave   # the first block's original begins to give way: the program is told where it is
seen = []
run(0.06, watch=lambda t: seen.append(typer.out()))
assert 0 < seen[-1] < chars and seen == sorted(seen), seen          # a few characters are out, not the whole block
mid = typer.active[0].frame(now[0])
assert not same(mid, typer.active[0].original) and not same(mid, typer.active[0].final), "a character that has just come out has a light on it"
run(chars / typing_fx.RATE + 0.1, watch=lambda t: seen.append(typer.out()))
assert seen[-1] == chars and seen == sorted(seen), (seen[-1], chars)   # in order, at a steady pace, none twice
assert o.patches(), "the light is still dying away on the last characters"
run(typing_fx.APPEAR + typing_fx.FADE + 0.6)
assert not o.patches() and not typer.running, "when the light is out, the small pictures are gone"
for p in first:  # every finished block is in the window's picture as it was drawn
    x0, y0, x1, y1 = p["cover"]
    box = (x0 + 2, y0 + 2, x1 - 2, y1 - 2)
    assert same(o.shown.crop(box), one.crop(box)), p["key"]
assert same(o.image, o.shown), "while the translation is not complete, what is copied is what is shown"
assert gave == [tuple(p["cover"]) for p in first], gave   # ... each block once, when its turn came
print("2a OK characters come out in order with a light on them; when the light is out the block stays as drawn")

typer.add(plain, rest, final=True)   # the rest arrives together with the end of the translation
assert same(o.image, plain), "from the end of the translation on, what is copied or saved is the complete picture"
run(3.0)
assert not typer.running and not o.patches() and same(o.shown, plain), "everything typed: exactly the picture drawn without the effect"
print("2b OK when the last block is out, the window shows exactly the picture that is drawn without the effect")

# keeping up: a great deal arriving at once is out within a bounded time, far sooner than at the unhurried pace
many = [translator.Block([l.id], "这一行很长很长很长很长很长很长" + str(i)) for i, l in enumerate(lines[:30])]
bulk = []
big = render.render_translation(img, lines, many, {}, lang="zh", parts=bulk)
total = sum(len(text.replace(" ", "")) for p in bulk for _, _, text, _ in p["lines"])
assert total > 300, total
o2 = Overlay(root, img)
t2 = typer_for(o2)
most = [0]
begin = now[0]
t2.add(big, bulk)
done_at = []
# (what is waiting shrinks by the same share every moment until the unhurried pace takes over for the last stretch)
bound = typing_fx.CATCH_UP * (math.log(total / (typing_fx.RATE * typing_fx.CATCH_UP)) + 1) + 0.3
run(bound + 1.5, watch=lambda t: (most.__setitem__(0, max(most[0], len(o2.patches()))), done_at.append(t) if t2.out() >= total and not done_at else None))
assert done_at and done_at[0] - begin < bound < total / typing_fx.RATE, (done_at[0] - begin if done_at else None, bound, total / typing_fx.RATE)
assert most[0] <= typing_fx.MAX_ALIGHT + 1, most[0]                   # the number of small pictures stays bounded
run(1.5)
assert not t2.running and not o2.patches()
print("2c OK a lot arriving at once is typed faster, so the typing does not fall behind; the work per frame stays bounded")

# looking at the original (space), and closing in the middle
o3 = Overlay(root, img)
t3 = typer_for(o3)
t3.add(one, first)
run(0.1)
assert o3.patches()
t3.hide(True)
assert all(o3.canvas.itemcget(i, "state") == "hidden" for i in o3.patches())
run(0.1)
assert all(o3.canvas.itemcget(i, "state") == "hidden" for i in o3.patches()), "blocks that start while the original is looked at stay out of sight too"
t3.hide(False)
assert all(o3.canvas.itemcget(i, "state") != "hidden" for i in o3.patches())
o3.alive = False
o3.win.destroy()
run(0.3)      # frames that were due do nothing, and raise nothing
assert not t3.running
o4 = Overlay(root, img)
t4 = typer_for(o4)
t4.add(one, first)
run(0.1)
t4.stop()
assert not t4.running and not o4.patches()
run(0.2)
assert not o4.patches()
print("2d OK looking at the original hides the typing; closing the window in the middle ends it quietly")

# blocks that lie close together (paragraphs, list items): the small pictures of two neighbours overlap at their edges.
# Where the original has given way it never shows again, not a sliver of it at the edge either, while the neighbours
# are typed in; and once all are out the window is exactly the translation as it is drawn
sample = Image.open(HERE / "data" / "en_sample.png").convert("RGB")
s_lines = ocr_win.recognize(sample)
assert len(s_lines) >= 8, len(s_lines)
near = [translator.Block(ids, w) for ids, w in zip(
    ([0], [1, 2], [3, 4], [5], [6], [7]),
    ("有可用更新", "版本 2.4 已可安装。新增离线模式、重新设计的导出对话框，并加快了混合显卡笔记本上的启动速度。",
     "你的项目和设置都会保留。更新在后台下载，下次重启应用时安装。", "离线模式：无需联网即可打开和编辑最近的项目。",
     "导出：保存为 PDF 前可选择页面范围和纸张大小。", "修复了粘贴超过 50 MB 的图片时的崩溃问题。"))]
n_parts = []
drawn = render.render_translation(sample, s_lines, near, {}, lang="zh", parts=n_parts)
assert any(a["cover"][3] + 2 * typing_fx.PAD > b["cover"][1] for a, b in zip(n_parts, n_parts[1:])), "the test page has no close neighbours"
blank = sample.copy()   # the page with every block's original covered: the original's ink is what differs from this
for p in n_parts:
    ImageDraw.Draw(blank).rectangle((p["cover"][0], p["cover"][1], p["cover"][2] - 1, p["cover"][3] - 1), fill=tuple(p["bg"][:3]))
ink = ImageChops.difference(sample, blank).convert("L").point(lambda v: 255 if v > 40 else 0)
ink = ImageChops.multiply(ink, ImageChops.difference(sample, drawn).convert("L").point(lambda v: 255 if v > 40 else 0))  # (and is not in the translation, too)
gone = []
o5 = Overlay(root, sample)
t5 = typer_for(o5, giving=lambda box: gone.append((box, now[0])))
worst = [0]
went = [Image.new("L", sample.size, 0)]   # where the original's ink has given way so far


def in_the_window(overlay=None, typer=None):
    """What the window shows at this moment: its picture, and on it the small pictures of the blocks being typed."""
    overlay, typer = overlay or o5, typer or t5
    picture = overlay.shown.copy()
    for block in reversed(typer.active):  # (a block begun later lies below the ones begun before it)
        patch = block.frame(now[0])
        picture.paste(patch, block.region[:2], patch if patch.mode == "RGBA" else None)
    return picture


def exactly(a, b):
    """White where two pictures are the same to the pixel."""
    return ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v == 0 else 0)


def original_again(t):
    """Counts the pixels of the original's ink that are to be seen once more where it had given way."""
    shown = in_the_window()
    as_it_was = ImageChops.multiply(exactly(shown, sample), ink)
    worst[0] = max(worst[0], sum(ImageChops.multiply(as_it_was, went[0]).histogram()[1:]))
    given = ImageChops.lighter(exactly(shown, blank), exactly(shown, drawn))   # bare background, or the translation
    went[0] = ImageChops.lighter(went[0], ImageChops.multiply(given, ink))


for upto in (2, 4, 6):  # the blocks arrive two at a time, the next two while the last one is still alight
    so_far = render.render_translation(sample, s_lines, near[:upto], {}, lang="zh")
    t5.add(so_far, n_parts[upto - 2:upto])
    run(4.0 if upto == 6 else 0.9, watch=original_again)
assert worst[0] == 0, "%d pixels of the original showed again where it had given way" % worst[0]
assert sum(went[0].histogram()[1:]) == sum(ink.histogram()[1:]) > 2000, "not all of the original gave way"
assert not t5.running and len(gone) == 6
left = ImageChops.difference(o5.shown, drawn).convert("L").point(lambda v: 255 if v else 0)
assert left.getbbox() is None, "the typed-in translation differs from the drawn one in %d pixels, within %s" % (sum(left.histogram()[1:]), left.getbbox())
print("2e OK blocks that lie close together leave nothing of the original at each other's edges")

# the original does not vanish all at once when the typing of a block starts: it gives way where the typing is, a
# little ahead of the newest character, line by line. What the typing has not reached is still as it was
paragraph = next(p for p in n_parts if len(p["lines"]) == 2)   # a paragraph of two lines, typed alone
first_line, second_line = (next(l for l in s_lines if l.id == i).box for i in paragraph["key"])
alone = render.render_translation(sample, s_lines, [b for b in near if tuple(b.line_ids) == paragraph["key"]], {}, lang="zh")
o6 = Overlay(root, sample)
t6 = typer_for(o6)
t6.add(alone, [paragraph])
row = len(paragraph["lines"][0][2].replace(" ", ""))   # characters in its first line
assert row >= 20, row
while t6.out() < row // 2:
    run(0.02)
shown = in_the_window(o6, t6)
head = t6.active[0].region[0] + t6.active[0].cells[t6.out() - 1][2]   # where the newest character ends, in the window


def ink_left(box):
    """How much of the original's ink is still to be seen in a part of the window, 0..1."""
    there = sum(ink.crop(box).histogram()[1:])
    return sum(ImageChops.multiply(exactly(shown, sample), ink).crop(box).histogram()[1:]) / max(1, there)


assert ink_left(second_line) == 1.0, "the second line went before the typing got to it"
x0, y0, x1, y1 = first_line
assert head + 150 < x1, (head, x1)
assert ink_left((head + 150, y0, x1, y1)) == 1.0, "the end of the first line went long before the typing got to it"
assert ink_left((x0, y0, head, y1)) == 0.0, "the original still shows where characters have been typed"
ahead = ink_left((head, y0, head + 150, y1))
assert 0.0 < ahead < 1.0, ahead   # just ahead of the typing it is on its way out: neither all there nor all gone
while t6.out() < row + 3:
    run(0.02)
shown = in_the_window(o6, t6)
assert ink_left((x0, y0, x1, y1 - 3)) < 1.0 and ink_left(second_line) > 0.5, "the second line gives way as it is typed, not before"
run(0.5)
shown = in_the_window(o6, t6)
assert ink_left(first_line) == 0.0, "what the first line's translation did not reach was left standing"
run(3.0)
assert not t6.running and same(o6.shown.crop(paragraph["cover"]), alone.crop(paragraph["cover"]))
# a character does not pop out: it fades in, over APPEAR seconds
lone = typing_fx._Block(alone, paragraph)
lone.prepare(sample, 50.0)
lone.advance(1.0, 50.0, typing_fx.RATE)
cell = lone.cells[0]


def strength(t):
    patch = lone.frame(t).convert("RGB").crop(cell)
    return sum(ImageChops.difference(patch, lone.covered.crop(cell)).convert("L").histogram()[v] * v for v in range(256))


early, half, full = strength(50.0), strength(50.0 + typing_fx.APPEAR / 2), strength(50.0 + typing_fx.APPEAR * 1.2)
assert 0 <= early < half < full and half < 0.8 * full, (early, half, full)
print("2f OK the original gives way where the typing is, not all at once; a character fades in")

# what else is covered with a block gives way with it: the end of a tag's frame, which the block's cover would cut
# in two (the renderer covers the whole of the frame, and says so)
import gdi_text
f14, f11 = gdi_text.font(14, False, "latin"), gdi_text.font(11, False, "latin")
sentence = "Projects made with Claude or other AI tools are welcome."
tag = round(20 + f14.getlength(sentence)) + 14
tag_end = round(tag + f11.getlength("claude"))
tagged = gdi_text.draw(Image.new("RGB", (640, 70), (255, 255, 255)), [(20, 40, sentence, f14, (40, 40, 40)), (tag, 39, "claude", f11, (90, 90, 90))])
ImageDraw.Draw(tagged).rounded_rectangle((tag - 7, 20, tag_end + 7, 51), radius=9, outline=(214, 214, 214))
t_lines = [ocr_win.OcrLine(0, sentence + " claude", (20, 27, tag_end + 1, 44))]
t_parts = []
t_drawn = render.render_translation(tagged, t_lines, [translator.Block([0], "欢迎提交用 Claude 或其他 AI 工具制作的作品。 claude")], {}, lang="zh", parts=t_parts)
frame_end = (tag_end + 4, 14, 640, 58)   # to the right of what the line itself covers
assert t_parts[0]["more"] and same(t_drawn.crop(frame_end), Image.new("RGB", (640 - tag_end - 4, 44), (255, 255, 255)))
o7 = Overlay(root, tagged)
t7 = typer_for(o7)
t7.add(t_drawn, t_parts)   # (not the end of the translation: what stays in the window is what was typed)
run(0.04)
assert same(in_the_window(o7, t7).crop(frame_end), tagged.crop(frame_end)), "the frame's end went before the typing got near it"
run(4.0)
assert not t7.running and same(o7.shown, t_drawn), "what else was covered with the block did not give way with it"
print("2g OK what else is covered with a block (the end of a tag's frame) gives way with it")

# a tag the renderer carries along in the text as a picture comes out with the typing, in its turn and as it is
c_lines = [ocr_win.OcrLine(0, sentence, (20, 27, round(20 + f14.getlength(sentence)) + 1, 44), before=1),
           ocr_win.OcrLine(1, "claude", (tag, 31, tag_end, 40), (tag - 7, 20, tag_end + 8, 52), after=0)]
c_parts = []
c_drawn = render.render_translation(tagged, c_lines, [translator.Block([0], "欢迎提交用 Claude 或其他 AI 工具制作的作品。"), translator.Block([1], "claude")],
                                    {}, lang="zh", parts=c_parts)
(place,) = [box for _, box in c_parts[0]["stamps"]]
assert same(c_drawn.crop(place), tagged.crop(c_lines[1].frame)), "the renderer did not carry the tag along"
o8 = Overlay(root, tagged)
t8 = typer_for(o8)
t8.add(c_drawn, c_parts)   # (not the end of the translation: what stays in the window is what was typed)
run(0.04)
assert same(in_the_window(o8, t8).crop(place), tagged.crop(place)), "the tag was there before the typing got to it"
run(4.0)
assert not t8.running and same(o8.shown, c_drawn), "the tag did not come out with the typing"
print("2h OK a tag carried along in the text as a picture comes out with the typing")

# a word in a colour of its own (a count in green after a sentence in grey: the renderer writes it in that colour and
# says so) comes out in that colour: at no moment in the grey of the text round it, to be set right when the typing ends
grey, green, red = (61, 61, 58), (26, 127, 55), (207, 34, 46)
said = "Created and edited tests_delete.py, ran a command"
end_i = round(30 + f14.getlength(said))
plus_i, minus_i = end_i + 12, round(end_i + 12 + f14.getlength("+42 "))
coloured = gdi_text.draw(Image.new("RGB", (640, 70), (255, 255, 255)), [(30, 40, said, f14, grey), (plus_i, 40, "+42", f14, green), (minus_i, 40, "−1", f14, red)])
i_lines = [ocr_win.OcrLine(0, said, (30, 27, end_i, 45), before=1), ocr_win.OcrLine(1, "+42-1", (plus_i, 29, round(minus_i + f14.getlength("−1")), 43), after=0)]
i_parts = []
i_drawn = render.render_translation(coloured, i_lines, [translator.Block([0, 1], "创建并编辑了 tests_delete.py，运行了一条命令 +42 -1")], {}, lang="zh", parts=i_parts)
(number,) = [n for n, (_, _, text, _) in enumerate(i_parts[0]["lines"]) if text.strip() == "+42"]
assert number in i_parts[0]["tints"], i_parts[0]["tints"]
x, _, text, font = i_parts[0]["lines"][number]
there = (round(x) + 1, 30, round(x + font.getlength(text)) - 1, 44)
o9 = Overlay(root, coloured)
t9 = typer_for(o9)
t9.add(i_drawn, i_parts)   # (not the end of the translation: what stays in the window is what was typed)
typed = len("".join(i_parts[0]["lines"][n][2] for n in range(number + 1)).replace(" ", ""))   # characters up to the number's last
out, greys = 0, 0
for _ in range(400):
    run(0.02)
    if t9.out() >= typed + 1:                                             # (the number is out, all of it; before that the original shows there)
        r, g, b = min(in_the_window(o9, t9).crop(there).getdata(), key=sum)   # its strongest pixel
        out += 1
        greys += abs(r - g) < 14 and abs(g - b) < 14
    if not t9.running:
        break
assert out > 3 and not greys, ("the number came out in the grey of the text round it", out, greys)
assert not t9.running and same(o9.shown, i_drawn), "the block is not as it was drawn when the typing is over"
print("2i OK a word in a colour of its own comes out in that colour")


# ---------- 3) the program hands the blocks over as they arrive ----------
def job_events(mode):
    events = queue.Queue()
    job = types.SimpleNamespace(id=1, crop=img, mode=mode)
    app = types.SimpleNamespace(events=events, jobs={1: job})
    cfg = settings.load_config()

    def fake_translate(cfg, image, ocr_lines, on_progress=None, cancelled=None, unreliable=False):
        mine = [translator.Block([l.id], w) for l, w in zip([l for l in ocr_lines if len(l.text) >= 6], WORDS)]
        on_progress([], mine[:1])                  # the first block is still being written
        on_progress(mine[:3], mine[3:4])
        on_progress(mine[:3], mine[3:4])           # nothing new
        on_progress(mine[:7], mine[7:8])
        return translator.make_result(ocr_lines, mine, first_text_seconds=0.1, usage=None), mine

    box = {}
    real = translator.translate
    translator.translate = lambda *a, **k: box.setdefault("r", fake_translate(*a, **k))[0]
    try:
        fanyi.App._run_job(app, job, cfg)
    finally:
        translator.translate = real
    out = []
    while not events.empty():
        out.append(events.get_nowait())
    return out, box["r"][1]


got, mine = job_events("overlay")
progress = [e[2] for e in got if e[0] == "job_progress"]
done = [e[2] for e in got if e[0] == "job_done"]
assert len(progress) == 4 and len(done) == 1, [e[0] for e in got]
assert progress[0].overlay is None and not progress[0].parts and progress[2].overlay is None and not progress[2].parts
assert [p["key"] for p in progress[1].parts] == [tuple(b.line_ids) for b in mine[:3]]
# (A small label, a line by itself on a small patch of colour, waits for the lines of its row and the labels of its
# group to have come: see render._labels_due. Here some lines of its row never come in a block, so it is handed
# over with what the end brings.)
keys = [tuple(b.line_ids) for b in mine]
fourth = [p["key"] for p in progress[3].parts]
held = [k for k in keys[3:7] if k not in fourth]
assert fourth == [k for k in keys[3:7] if k not in held] and len(held) <= 1, (fourth, held)
assert not same(progress[1].overlay, img) and not same(progress[3].overlay, progress[1].overlay)
whole = render.render_translation(img, ocr_win.recognize(img), mine, {}, lang=settings.lang_code(settings.load_config().target_language))
assert same(done[0].overlay, whole) and [p["key"] for p in done[0].parts] == held + keys[7:], ([p["key"] for p in done[0].parts], held)
got, _ = job_events("popup")
assert all(e[2].overlay is None and not e[2].parts for e in got if e[0] == "job_progress"), "popup mode draws nothing while the text arrives"
print("3a OK each block is handed over once, when it is finished; the end brings the rest and the complete picture")

calls = []
overlay = types.SimpleNamespace(alive=True, text="", typing=True, type_in=lambda picture, parts, final=False: calls.append(("type", bool(parts), final)),
                                finish=lambda info="": calls.append(("finish",)), update=lambda *a: calls.append(("update",)))
job = types.SimpleNamespace(id=7, mode="overlay", overlay=overlay, popup=None, screen_box=(0, 0, 10, 10), dim=None,
                            light=types.SimpleNamespace(close=lambda: calls.append(("light off",)), alive=True))
app = types.SimpleNamespace(jobs={7: job}, _close_quietly=fanyi.App._close_quietly, windows=[], guide=None)  # (guide: the first-run guide is not up)
fanyi.App._job_progress(app, 7, fanyi.Rendered(None, "半句"))
assert overlay.text == "半句" and calls == [], calls
fanyi.App._job_progress(app, 7, fanyi.Rendered(one, "一句", parts=first))
assert calls == [("type", True, False)], calls
del calls[:]
fanyi.App._job_done(app, 7, fanyi.Rendered(plain, "全文", "", parts=rest))
assert calls == [("type", True, True), ("finish",)] and overlay.text == "全文", calls   # (the typing itself ends the light that passed over the text)
del calls[:]
overlay.typing = False                    # a translation that is shown without any typing: the light is ended here
app.jobs[7] = job
fanyi.App._job_done(app, 7, fanyi.Rendered(plain, "全文", "", parts=[]))
assert calls == [("type", False, True), ("light off",), ("finish",)], calls
print("3b OK at the end the last blocks are typed in at once; the light over the original is ended by the typing, or here when nothing is typed")
root.destroy()
print("ALL OK")
