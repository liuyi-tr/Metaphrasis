"""The veil laid over the box while an answer is put into it bit by bit (rise_fx.py; a trial).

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
def no_window(self, x, y, width, height):
    self.x, self.y, self.width, self.height, self.hz, self.alive, self.shown, self.start = x, y, width, height, 60, True, False, 0.0


real = layered.LayeredAnimation.__init__
layered.LayeredAnimation.__init__ = no_window
try:
    area = (500, 300, 500 + W, 300 + H)
    on_screen = [(l + 500, t + 300, r + 500, b + 300) for l, t, r, b in old_lines]      # the box's lines when the veil is laid
    # (the putting-in has not looked at the box yet: it has noted no lines, and not where the text begins)
    job = types.SimpleNamespace(new="x" * 40, left=0.0, marks=[], rows=0, lines=[])
    veil = rise_fx.Veil(area, old, on_screen, job, PAPER, 1.0)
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
    veil = rise_fx.Veil(area, old, on_screen, job, PAPER, 1.0)
    veil.prepare()
    veil.draw(0.0)
    veil.end("stopped")
    assert veil.draw(0.02) is None
    # ... and never left lying there: the box gets no further, and after a while it goes by itself
    job = types.SimpleNamespace(new="x" * 40, left=510.0, marks=[(6, 0, 580.0, 3)], rows=3, lines=[(l + 500, t + 300, r + 500, b + 300) for l, t, r, b in old_lines])
    veil = rise_fx.Veil(area, old, on_screen, job, PAPER, 1.0)
    veil.prepare()
    assert veil.draw(0.0) is not None and veil.draw(1.0) is not None and veil.draw(1.0 + veil.STALL + 0.5) is None
finally:
    layered.LayeredAnimation.__init__ = real
print("5 OK the veil follows the box: never past what is in it, anew when it has grown, gone when the typing is at its end")
print("ALL OK")
