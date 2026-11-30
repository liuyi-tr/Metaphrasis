"""The veil laid over the box while an answer is put into it bit by bit (rise_fx.py).

What is checked is what the veil shows: worked out as pictures, with no window made and nothing put on the screen.
Only the part of the box's text that the typing has not got to yet is covered: with the old text on the lines there
were, with paper on lines that have come since; everything else of the layer is clear, so that the box itself, its
frame and whatever is round it are the screen's own."""
from _app import APP

import types

from PIL import Image, ImageDraw

import layered
import rise_fx

PITCH, W, H = 21, 400, 210
PAPER, INK, NEW = (255, 255, 255), (20, 20, 20), (10, 60, 160)

# ---- the box as it was: three lines of old text (dark strokes), its lines given the way a box gives them
old = Image.new("RGB", (W, H), PAPER)
old_lines = [(10, 100 + i * PITCH, 380 - 40 * i, 100 + i * PITCH + 20) for i in range(3)]
for l, t, r, b in old_lines:
    ImageDraw.Draw(old).rectangle((l, t + 6, r, t + 12), fill=INK)

# 1 ---- a band for each line, with nothing between two of them
assert rise_fx.bands(old_lines) == [(100, 121), (121, 142), (142, 163)]
assert rise_fx.bands([(10, 50, 200, 70)]) == [(50, 71)]
print("1 OK a band for each line of the box, from its top to the top of the next")

# 2 ---- where the typing stands: evenly between two notes; a piece that began a new line is typed from that line's beginning
marks = [(5, 0, 60.0, 3), (10, 0, 110.0, 3), (16, 1, 70.0, 3), (20, 1, 110.0, 3)]
assert rise_fx.place(marks, 0, 10) == (0, 10) and rise_fx.place([], 3, 10) == (0, 10)
assert rise_fx.place(marks, 5, 10) == (0, 60.0) and rise_fx.place(marks, 7.5, 10) == (0, 85.0) and rise_fx.place(marks, 2.5, 10) == (0, 35.0)   # (at the end of the first piece; half-way through the next; half-way through the first)
assert rise_fx.place(marks, 10, 10) == (1, 10.0) and rise_fx.place(marks, 13, 10) == (1, 40.0)      # (the piece that began line 1)
assert rise_fx.place(marks, 20, 10) == (1, 110.0) and rise_fx.place(marks, 99, 10) == (1, 110.0)
print("2 OK where the typing stands is told from what the box has said of each piece")

# 3 ---- the veil over the box: clear above the line the typing is on and left of it on that line; the old text from
# there on and on the lines below
shade = rise_fx.Shade((W, H), old, old_lines, PAPER, 20)
frame = shade.frame(old_lines, 1, 200)
alpha = frame.getchannel("A")
assert alpha.crop((0, 0, W, 121)).getextrema() == (0, 0), "the lines above the typing are covered"
assert alpha.crop((0, 121, 180, 142)).getextrema() == (0, 0), "what is typed on the line is covered"
assert alpha.crop((200, 121, W, 142)).getextrema() == (255, 255) and alpha.crop((0, 142, W, 163)).getextrema() == (255, 255)
assert alpha.crop((0, 163, W, H)).getextrema() == (0, 0), "something is laid under the box's last line"
ramp = [alpha.getpixel((x, 130)) for x in range(180, 200)]
assert ramp == sorted(ramp) and 0 < ramp[0] < ramp[-1] <= 255, ramp                                   # (thinning out towards what is typed)
assert frame.convert("RGB").crop((200, 121, W, 163)).tobytes() == old.crop((200, 121, W, 163)).tobytes(), "not the old text where it stood"
# (before anything is typed all of the box's text is under it: the box looks as it did)
start = shade.frame(old_lines, 0, 10)
assert start.getchannel("A").crop((10, 100, W, 163)).getextrema() == (255, 255) and start.convert("RGB").crop((10, 100, W, 163)).tobytes() == old.crop((10, 100, W, 163)).tobytes()
print("3 OK the veil lies over what is not typed yet, showing the old text where it stood; all else is clear")

# 4 ---- the box has grown by two lines (upwards): its lines stand elsewhere now. The old lines are still the first
# three, wherever they are; the lines that have come since are paper until the typing gets to them
grown = [(10, 58 + i * PITCH, 380, 58 + i * PITCH + 20) for i in range(5)]
frame = shade.frame(grown, 3, 150)
alpha, seen = frame.getchannel("A"), frame.convert("RGB")
assert alpha.crop((0, 0, W, 58 + 3 * PITCH)).getextrema() == (0, 0)                                    # (the first three lines are typed)
assert alpha.crop((150, 58 + 3 * PITCH, W, 58 + 5 * PITCH)).getextrema() == (255, 255) and alpha.crop((0, 58 + 4 * PITCH, W, 58 + 5 * PITCH)).getextrema() == (255, 255)
assert [colour for _, colour in seen.crop((150, 58 + 3 * PITCH, W, 58 + 5 * PITCH)).getcolors()] == [PAPER], "a line that has come since shows something other than paper"
frame = shade.frame(grown, 1, 100)                                                                   # (and an old line shows its old text where that line now is)
assert frame.convert("RGB").crop((100, 58 + PITCH, W, 58 + 2 * PITCH)).tobytes() == old.crop((100, 121, W, 142)).tobytes()
print("4 OK when the box has grown, the veil goes by where its lines are now: old lines keep their old text, new lines are paper")


# 5 ---- on the screen (here: only what would be drawn). It goes at its own pace but never past what is in the box; when
# the box has grown, the word that began the new line counts as out; it goes when the typing has got to the end, and
# at once when the putting-in ended some other way
def paper_only(box):   # (what these checks give the layer to look at where it lays its light: no letters, so no light; see 7)
    return Image.new("RGB", (box[2] - box[0], box[3] - box[1]), PAPER)


def no_window(self, x, y, width, height):
    self.x, self.y, self.width, self.height, self.hz, self.alive, self.shown, self.start = x, y, width, height, 60, True, False, 0.0


real = layered.LayeredAnimation.__init__
layered.LayeredAnimation.__init__ = no_window
try:
    area = (500, 300, 500 + W, 300 + H)
    on_screen = [(l + 500, t + 300, r + 500, b + 300) for l, t, r, b in old_lines]      # the box's lines when the veil is laid
    # (the putting-in has not looked at the box yet: it has noted no lines, and not where the text begins)
    job = types.SimpleNamespace(new="x" * 40, left=0.0, marks=[], rows=0, lines=[])
    veil = rise_fx.Veil(area, old, on_screen, job, PAPER, 1.0, see=paper_only)
    veil.prepare()
    alpha, updates = veil.draw(0.0)
    assert alpha == 1.0 and len(updates) == 1 and updates[0][:4] == (0, 0, W, H) and veil.typed() == 0     # (all of the box's text, at first)
    assert veil.draw(1.0)[1] and veil.typed() == 0, "the typing went on with nothing in the box"
    job.lines, job.left = list(on_screen), 510.0                                                         # (now it has)
    job.marks.append((6, 0, 580.0, 3))
    veil.draw(1.0)
    veil.draw(1.05)
    assert 0 < veil.typed() <= 6
    for n in range(40):
        veil.draw(1.1 + n / 60)
    assert veil.typed() == 6, "the typing went past what is in the box"
    job.marks.append((12, 0, 640.0, 3))
    alpha, updates = veil.draw(2.0)
    assert len(updates) == 1 and updates[0][1:4:2] == (100, 121), updates[0][:4]                           # (only the line the typing is on is drawn again)
    # the box grows by a line: its lines stand a line higher, and the piece that began the new line is in
    job.lines = [(510, 400 - 21 + i * PITCH, 880, 400 - 21 + i * PITCH + 20) for i in range(4)]
    job.marks.append((18, 3, 560.0, 4))
    alpha, updates = veil.draw(2.02)
    assert veil.typed() == 18 and updates[0][:4] == (0, 0, W, H), (veil.typed(), updates[0][:4])
    job.marks.append((40, 3, 800.0, 4))
    veil.end("done")
    assert veil.draw(2.1) is not None                                                                  # (the typing has not got to the end yet)
    last = None
    for n in range(200):
        last = veil.draw(2.2 + n / 60)
        if last is None:
            break
    assert last is None and veil.typed() == 40, "the veil stayed when the typing had got to the end"
    # ... ended some other way: off at once
    veil = rise_fx.Veil(area, old, on_screen, job, PAPER, 1.0, see=paper_only)
    veil.prepare()
    veil.draw(0.0)
    veil.end("stopped")
    assert veil.draw(0.02) is None
    # ... and never left lying there: the box gets no further, and after a while it goes by itself
    job = types.SimpleNamespace(new="x" * 40, left=510.0, marks=[(6, 0, 580.0, 3)], rows=3, lines=[(l + 500, t + 300, r + 500, b + 300) for l, t, r, b in old_lines])
    veil = rise_fx.Veil(area, old, on_screen, job, PAPER, 1.0, see=paper_only)
    veil.prepare()
    assert veil.draw(0.0) is not None and veil.draw(1.0) is not None and veil.draw(1.0 + veil.STALL + 0.5) is None
    # ... and once the layer is no more (it went, or came to grief), nobody is kept waiting for its typing: the answer
    # is not left half in the box
    assert veil.typed() == 6
    veil.alive = False
    assert veil.typed() >= len(job.new)
finally:
    layered.LayeredAnimation.__init__ = real
print("5 OK the veil follows the box: never past what is in it, anew when it has grown, gone when the typing is at its end")

# 6 ---- a text of several lines goes in line for line (rise.Lines): its notes say which of the box's lines the line
# being typed takes up now, and which of the lines there were at first it took up then. The veil lies only over that
# line of the text: the lines after it are still as they were in the box itself, and are the screen's own
FIRST, SECOND = (0, 0, 0, 1, 10.0), (1, 1, 1, 1, 22.0)      # (the second line of the text begins further in)
marks = [(5, 0, 60.0, 3, FIRST), (10, 0, 110.0, 3, FIRST), (13, 1, 30.0, 3, SECOND), (20, 1, 90.0, 3, SECOND)]
assert rise_fx.standing(marks, 2.5, 10) == (0, 35.0, FIRST) and rise_fx.place(marks, 2.5, 10) == (0, 35.0)
assert rise_fx.standing(marks, 10, 10) == (1, 22.0, SECOND)                   # (the first line is typed: on to the second, from where that begins)
assert rise_fx.standing(marks, 11.5, 10) == (1, 26.0, SECOND) and rise_fx.standing(marks, 99, 10) == (1, 90.0, SECOND)
assert rise_fx.standing([(5, 0, 60.0, 3)], 2.5, 10) == (0, 35.0, None) and rise_fx.standing([], 3, 10) == (0, 10, None)
# the typing on the second of three lines of the text, each of them one line of the box: only that one is under the veil
frame = shade.frame(old_lines, 1, 200, (1, 1, 1, 1, 10.0))
alpha = frame.getchannel("A")
assert alpha.crop((0, 0, W, 121)).getextrema() == (0, 0) and alpha.crop((0, 142, W, H)).getextrema() == (0, 0), "a line of the text that is not being typed is covered"
assert alpha.crop((200, 121, W, 142)).getextrema() == (255, 255) and alpha.crop((0, 121, 180, 142)).getextrema() == (0, 0)
assert frame.convert("RGB").crop((200, 121, W, 142)).tobytes() == old.crop((200, 121, W, 142)).tobytes()
# that line of the text has grown to two lines of the box (the box grew upwards by one): its first line shows its old
# text where it is now, the line that has come since is paper, and the line of the text after it is not touched
four = [(10, 79 + i * PITCH, 380, 79 + i * PITCH + 20) for i in range(4)]
frame = shade.frame(four, 1, 100, (1, 2, 1, 1, 10.0))
alpha, seen = frame.getchannel("A"), frame.convert("RGB")
assert alpha.crop((0, 0, W, 100)).getextrema() == (0, 0) and alpha.crop((0, 142, W, H)).getextrema() == (0, 0)
assert seen.crop((100, 100, W, 121)).tobytes() == old.crop((100, 121, W, 142)).tobytes(), "not the old text of that line where the line is now"
assert alpha.crop((0, 121, W, 142)).getextrema() == (255, 255) and [colour for _, colour in seen.crop((0, 121, W, 142)).getcolors()] == [PAPER]
frame = shade.frame(four, 2, 150, (1, 2, 1, 1, 10.0))
alpha = frame.getchannel("A")
assert alpha.crop((0, 0, W, 121)).getextrema() == (0, 0) and alpha.crop((0, 142, W, H)).getextrema() == (0, 0) and alpha.crop((150, 121, W, 142)).getextrema() == (255, 255)
# on the screen (what would be drawn): the veil goes by the line of the text the typing is in, and is laid anew when
# the typing gets to the next
layered.LayeredAnimation.__init__ = no_window
try:
    def drawn(update):
        return Image.frombuffer("RGBA", (update[2] - update[0], update[3] - update[1]), update[4], "raw", "BGRA", 0, 1).getchannel("A")

    one, two = (0, 0, 0, 1, 510.0), (1, 1, 1, 1, 510.0)
    job = types.SimpleNamespace(new="x" * 40, left=510.0, marks=[(6, 0, 580.0, 3, one)], rows=3, lines=list(on_screen))
    veil = rise_fx.Veil(area, old, on_screen, job, PAPER, 1.0, see=paper_only)
    veil.prepare()
    alpha, updates = veil.draw(0.0)
    assert updates[0][:4] == (0, 0, W, H) and drawn(updates[0]).crop((0, 121, W, H)).getextrema() == (0, 0), "the lines of the text after the first are covered"
    assert drawn(updates[0]).crop((20, 100, W, 121)).getextrema() == (255, 255)
    for n in range(40):
        veil.draw(0.02 + n / 60)
    assert veil.typed() == 6
    job.marks += [(7, 1, 510.0, 3, two), (15, 1, 600.0, 3, two)]                 # (over the line end, then the first word of the second line)
    alpha, updates = veil.draw(1.0)
    assert updates and updates[0][:4] == (0, 0, W, H), "the veil was not laid anew on the next line of the text"
    assert drawn(updates[0]).crop((0, 0, W, 121)).getextrema() == (0, 0) and drawn(updates[0]).crop((0, 142, W, H)).getextrema() == (0, 0)
    assert drawn(updates[0]).crop((150, 121, W, 142)).getextrema() == (255, 255)
finally:
    layered.LayeredAnimation.__init__ = real
print("6 OK several lines: the veil lies only over the line of the text that is being typed, on the lines of the box it takes up now")
# 7 ---- the light. Behind the place of the typing the letters that have just come out have a soft light on them that
# trails off, as a conversion put in the usual way has: on the letters only (the typed text is the box's own, so what
# is on the screen there is looked at), never on the paper between them, never a band of colour, and never on what
# is not typed yet
from typing_fx import LIGHT, LIGHT_ON_DARK

layered.LayeredAnimation.__init__ = no_window
try:
    def layer_of(update):
        return Image.frombuffer("RGBA", (update[2] - update[0], update[3] - update[1]), update[4], "raw", "BGRA", 0, 1)

    glass = {}   # what each layer has on the screen by now: {the layer: its picture, each part as last handed to Windows}

    def lit(veil, when, band):
        """What the layer shows of a band of it (top, bottom) at a time: its picture, as handed to Windows so far."""
        shown = glass.setdefault(id(veil), Image.new("RGBA", (W, H), (0, 0, 0, 0)))
        for update in veil.draw(when)[1]:
            shown.paste(layer_of(update), (update[0], update[1]))
        return shown.crop((0, band[0], W, band[1]))

    def colour(pixel):   # (handed over with its colour already taken down by how strong it is: back to the colour itself)
        return tuple(round(v * 255 / pixel[3]) for v in pixel[:3])

    for paper, ink, light in ((PAPER, NEW, LIGHT), ((32, 33, 36), (225, 225, 225), LIGHT_ON_DARK)):
        screen = Image.new("RGB", (W, H), paper)                     # the screen beneath the layer: the box, the answer typed on its first two lines
        ImageDraw.Draw(screen).rectangle((10, 106, 380, 112), fill=ink)
        ImageDraw.Draw(screen).rectangle((10, 127, 380, 133), fill=ink)
        asked = []

        def see(box, screen=screen, asked=asked):
            asked.append(box)
            assert area[0] <= box[0] < box[2] <= area[2] and area[1] <= box[1] < box[3] <= area[3], ("looked at the screen outside the layer", box)
            return screen.crop((box[0] - 500, box[1] - 300, box[2] - 500, box[3] - 300))

        before = Image.new("RGB", (W, H), paper)
        for l, t, r, b in old_lines:
            ImageDraw.Draw(before).rectangle((l, t + 6, r, t + 12), fill=ink)
        job = types.SimpleNamespace(new="x" * 60, left=510.0, marks=[(20, 0, 760.0, 3)], rows=3, lines=list(on_screen))
        veil = rise_fx.Veil(area, before, on_screen, job, paper, 1.0, see=see)
        veil.prepare()
        lit(veil, 0.0, (100, 121))
        band = lit(veil, 1.0, (100, 121))                            # the typing stands on the first line, 260 px into the layer
        assert veil.typed() == 20
        alpha = band.getchannel("A")
        assert alpha.getpixel((250, 9)) > alpha.getpixel((200, 9)) > alpha.getpixel((120, 9)) > 0, [alpha.getpixel((x, 9)) for x in (120, 200, 250)]
        assert alpha.getpixel((30, 9)) == 0, "the light does not trail off"                         # (further behind than it reaches)
        assert alpha.crop((0, 0, 235, 5)).getextrema() == (0, 0) and alpha.crop((0, 14, 235, 21)).getextrema() == (0, 0), "there is light on the paper"
        assert all(abs(a - b) <= 4 for a, b in zip(colour(band.getpixel((230, 9))), light)), (band.getpixel((230, 9)), light)
        assert alpha.crop((262, 0, W, 21)).getextrema() == (255, 255)                               # (what is not typed yet is as it was: under the veil)
        assert all(box[2] <= 500 + 261 for box in asked), ("what is not typed yet was looked at for letters to light", asked[-1])
        # on to the next line: the light on the line before slides out of it, and is gone when the typing has gone on far enough
        job.marks.append((30, 1, 590.0, 3))
        first, second = lit(veil, 1.17, (100, 121)).getchannel("A"), None
        assert veil.typed() == 30 and 0 < first.getpixel((250, 9)) < alpha.getpixel((250, 9)), (first.getpixel((250, 9)), alpha.getpixel((250, 9)))
        second = lit(veil, 1.18, (121, 142)).getchannel("A")
        assert second.getpixel((70, 9)) > 0 and second.crop((0, 0, 70, 5)).getextrema() == (0, 0)
        job.marks.append((60, 1, 880.0, 3))
        veil.end("done")
        for n in range(1, 40):
            lit(veil, 1.2 + n / 60, (100, 121))
        assert veil.typed() == 60
        assert lit(veil, 1.9, (100, 121)).getchannel("A").getextrema() == (0, 0), "light was left on a line the typing has long left"
        # at the end the light goes out softly, and then the layer is gone
        last = veil.draw(1.92)
        assert last is not None and max(layer_of(u).getchannel("A").getextrema()[1] for u in last[1]) > 0, "the light went out at a stroke"
        fading = [veil.draw(1.92 + n / 60) for n in range(1, 60)]
        assert fading[-1] is None and any(f is not None for f in fading[:5])
finally:
    layered.LayeredAnimation.__init__ = real
# (the look at the screen that the light goes by: a part of the screen as a picture of that size, a bigger part and a
# smaller one after it. Only its size is looked at here)
eye = rise_fx.Eye()
try:
    assert [eye(box).size for box in ((0, 0, 40, 20), (10, 10, 130, 44), (5, 5, 25, 15))] == [(40, 20), (120, 34), (20, 10)]
    assert eye((0, 0, 40, 20)).mode == "RGB"
finally:
    eye.close()
eye.close()                                                          # (let go of twice: nothing happens)
print("7 OK the light: on the letters just typed, trailing off behind the typing; never on the paper or on what is not typed yet; it goes out softly at the end")

# 8 ---- at the end. When the typing has got to the end of the answer nothing of the veil lies over the box any more.
# Seen on film: the typing got to the end, stood still for as long as the light took to go out, and only then did the
# last letter, a full stop, come out. It was under the few pixels over which the veil thins out before the place of
# the typing, and those stayed until the layer went. Right of where the answer ends the box holds no old text by
# then either. Only the light is still on the letters, going out.
layered.LayeredAnimation.__init__ = no_window
try:
    screen = Image.new("RGB", (W, H), PAPER)                     # the box in the end: the answer on its one line, 250 px of it
    ImageDraw.Draw(screen).rectangle((10, 106, 260, 112), fill=NEW)
    before = Image.new("RGB", (W, H), PAPER)                     # ... and as it was: a longer line of old text
    ImageDraw.Draw(before).rectangle((10, 106, 380, 112), fill=INK)
    line = [(510, 400, 880, 420)]
    job = types.SimpleNamespace(new="x" * 20, left=510.0, marks=[(20, 0, 760.0, 1)], rows=1, lines=list(line))
    veil = rise_fx.Veil(area, before, line, job, PAPER, 1.0, see=lambda box: screen.crop((box[0] - 500, box[1] - 300, box[2] - 500, box[3] - 300)))
    veil.prepare()
    lit(veil, 0.0, (100, 121))
    # (on the way the old text is still shown right of the typing)
    assert lit(veil, 0.1, (100, 121)).getchannel("A").crop((300, 0, W, 21)).getextrema() == (255, 255) and 0 < veil.typed() < 20
    veil.end("done")
    when = 0.1
    while veil.typed() < 20:
        when += 1 / 60
        lit(veil, when, (100, 121))
    band = lit(veil, when + 1 / 60, (100, 121))                  # the typing is at the end: by the next frame at the latest
    alpha = band.getchannel("A")
    assert alpha.crop((236, 0, 262, 5)).getextrema() == (0, 0) and alpha.crop((236, 14, 262, 21)).getextrema() == (0, 0), "the veil still lies over the last letters"
    assert alpha.crop((262, 0, W, 21)).getextrema() == (0, 0), "something is still shown right of where the answer ends"
    assert alpha.getpixel((255, 9)) > 0 and all(abs(a - b) <= 4 for a, b in zip(colour(band.getpixel((255, 9))), LIGHT)), band.getpixel((255, 9))   # (the light is on the last letter)
    for n in range(2, 12):                                       # ... and so it stays while the light goes out
        assert lit(veil, when + n / 60, (100, 121)).getchannel("A").crop((236, 0, W, 5)).getextrema() == (0, 0)
finally:
    layered.LayeredAnimation.__init__ = real
print("8 OK at the end nothing of the veil is left over the box: the last letter is not held back until the light is out")
# 9 ---- no frame waits for a look at the screen. A look at the screen comes back only when Windows has put the
# screen's next picture together, however small the part looked at: 13 ms on a screen of 75 refreshes a second
# (measured: for 8 x 8 pixels as for 900 x 665). Taken for every frame, it held the typing to every second refresh of
# the screen, and to every third while the light was on two lines; filmed refresh by refresh, the typing came out
# just so. The looks are taken one after the other on a thread of their own, and a frame goes by the newest of them.
import threading
import time


class SlowEye:
    """The screen as it is to look at: a look comes back 15 ms after it was asked for."""
    made = []

    def __init__(self):
        self.looks, self.closed, self.threads = 0, False, set()
        SlowEye.made.append(self)

    def __call__(self, box):
        assert not self.closed, "looked through an eye that had been let go of"
        time.sleep(0.015)
        self.looks += 1
        self.threads.add(threading.get_ident())
        return screen.crop((box[0] - 500, box[1] - 300, box[2] - 500, box[3] - 300))

    def close(self):
        self.closed = True


def middle(times):
    return sorted(times)[len(times) // 2]


real_eye, rise_fx.Eye = rise_fx.Eye, SlowEye
layered.LayeredAnimation.__init__ = no_window
try:
    screen = Image.new("RGB", (W, H), PAPER)                     # the box: the answer typed on its first two lines
    ImageDraw.Draw(screen).rectangle((10, 106, 380, 112), fill=NEW)
    ImageDraw.Draw(screen).rectangle((10, 127, 380, 133), fill=NEW)
    before = Image.new("RGB", (W, H), PAPER)
    for l, t, r, b in old_lines:
        ImageDraw.Draw(before).rectangle((l, t + 6, r, t + 12), fill=INK)
    job = types.SimpleNamespace(new="x" * 60, left=510.0, marks=[(20, 0, 760.0, 3)], rows=3, lines=list(on_screen))
    veil = rise_fx.Veil(area, before, on_screen, job, PAPER, 1.0)          # (no see given: the screen itself is looked at)
    veil.prepare()
    lit(veil, 0.0, (100, 121))
    took = []
    for n in range(1, 31):                                       # the typing on its way along the first line, the light behind it
        began = time.perf_counter()
        band = lit(veil, n / 60, (100, 121))
        took.append(time.perf_counter() - began)
        time.sleep(0.004)
    assert veil.typed() == 20
    assert middle(took) < 0.006, "a frame waits for a look at the screen: %.1f ms a frame" % (1000 * middle(took))
    eye = SlowEye.made[-1]
    assert eye.looks > 3 and len(eye.threads) == 1 and threading.get_ident() not in eye.threads, (eye.looks, eye.threads)
    alpha = band.getchannel("A")                                 # ... and the light is on the letters, as it was (7)
    assert alpha.getpixel((250, 9)) > alpha.getpixel((200, 9)) > alpha.getpixel((120, 9)) > 0, [alpha.getpixel((x, 9)) for x in (120, 200, 250)]
    assert alpha.crop((0, 0, 235, 5)).getextrema() == (0, 0) and alpha.crop((0, 14, 235, 21)).getextrema() == (0, 0), "there is light on the paper"
    assert all(abs(a - b) <= 4 for a, b in zip(colour(band.getpixel((230, 9))), LIGHT)), band.getpixel((230, 9))
    job.marks.append((40, 1, 690.0, 3))                          # on to the next line: light on two lines, and still no frame waits
    took = []
    for n in range(31, 46):
        began = time.perf_counter()
        lit(veil, n / 60, (121, 142))
        took.append(time.perf_counter() - began)
        time.sleep(0.004)
    assert middle(took) < 0.006, "with light on two lines a frame waits for a look at the screen: %.1f ms a frame" % (1000 * middle(took))
    veil.end("left")                                             # the layer goes: no more looks, and the eye is let go of
    assert veil.draw(1.0) is None
    time.sleep(0.06)
    looks = eye.looks
    time.sleep(0.06)
    assert eye.closed and eye.looks == looks, "the screen is still looked at when the layer is gone"
    # a layer that ends some other way (its thread is over: alive is no longer true) is not looked for either
    veil = rise_fx.Veil(area, before, on_screen, job, PAPER, 1.0)
    veil.prepare()
    lit(veil, 0.0, (100, 121))
    lit(veil, 0.1, (100, 121))
    time.sleep(0.05)
    eye = SlowEye.made[-1]
    assert eye.looks > 0 and not eye.closed
    veil.alive = False
    time.sleep(0.08)
    looks = eye.looks
    time.sleep(0.06)
    assert eye.closed and eye.looks == looks, "the screen is still looked at for a layer that is no longer there"
finally:
    layered.LayeredAnimation.__init__ = real
    rise_fx.Eye = real_eye
print("9 OK no frame of the typing waits for a look at the screen: the looks are taken on a thread of their own")
print("ALL OK")
