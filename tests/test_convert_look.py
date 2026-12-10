"""Converting what was typed in an input box: what is seen of it meanwhile (for 1.2).

While the program takes the text (it selects everything in the box and copies it), a picture of the box as it was
lies over the box, so that selection is not seen. When the result goes in, the old text turns into the new one from
left to right, a light on the edge where it changes, and only as far as the text reaches.
No API, no keys, no clipboard, nothing read off the screen. One layer is opened for a moment, far off the screen; the
others are only asked what they would draw. No cost.
usage: test_convert_look.py [app dir]"""
import ctypes, os, sys, threading, time
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import layered
import convert_fx as fx, inputbox as ib

PAPER, INK, EDGE = (255, 255, 255), (20, 20, 20), (150, 150, 150)
BOX = (100, 200, 700, 260)


def box_image(chars, width=600, height=60, paper=PAPER, ink=INK):
    """A picture of an input box: a border round it, and `chars` characters in it (bars 8 wide, 6 apart, from x = 20)."""
    im = Image.new("RGB", (width, height), paper)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, width - 1, height - 1), outline=EDGE, width=2)
    for n in range(chars):
        d.rectangle((20 + 14 * n, 22, 27 + 14 * n, 38), fill=ink)
    return im


def end_of(chars):
    """Where that text ends: the first column right of its last character."""
    return 14 * chars + 14


def differs(a, b):
    """Where two pictures differ, colour or opacity: 0 where they are the same."""
    bands = ImageChops.difference(a.convert("RGBA"), b.convert("RGBA")).split()
    out = bands[0]
    for band in bands[1:]:
        out = ImageChops.lighter(out, band)
    return out


def same(a, b):
    return a.size == b.size and differs(a, b).getbbox() is None


# ---------- 1) what Windows hands over about where the lines of a box are ----------
ole = ib.oleaut32
ole.SafeArrayCreateVector.restype = ctypes.c_void_p
ole.SafeArrayCreateVector.argtypes = [ctypes.c_ushort, ctypes.c_long, ctypes.c_ulong]
numbers = [100.0, 200.0, 300.0, 20.0, 100.0, 224.0, 180.5, 20.0]         # two lines, each as left, top, width, height
array = ctypes.c_void_p(ole.SafeArrayCreateVector(5, 0, len(numbers)))  # (5: an array of doubles)
data = ctypes.c_void_p()
assert ole.SafeArrayAccessData(array, ctypes.byref(data)) >= 0
(ctypes.c_double * len(numbers)).from_address(data.value)[:] = numbers
ole.SafeArrayUnaccessData(array)
assert ib._doubles(array) == numbers                                     # (the array is given back to Windows by this)
assert ib._doubles(ctypes.c_void_p(ole.SafeArrayCreateVector(5, 0, 0))) == []
assert ib._boxes(numbers) == [(100.0, 200.0, 400.0, 220.0), (100.0, 224.0, 280.5, 244.0)]  # as left, top, right, bottom
assert ib._boxes([]) == [] and ib._boxes(numbers[:6]) == [(100.0, 200.0, 400.0, 220.0)]    # only whole rectangles
print("1 OK the rectangles Windows gives for the lines of a box are read, and given back")

# ---------- 2) where the text in a picture of a box ends ----------
assert fx.text_end(box_image(12), 6) == end_of(12) == 182                # the border of the box is not text
assert fx.text_end(box_image(0), 6) == 0                                 # an empty box
assert fx.text_end(box_image(30, paper=(30, 30, 30), ink=(235, 235, 235)), 6) == end_of(30)  # a dark box
assert fx.text_end(Image.new("RGB", (10, 10), PAPER), 6) == 0            # too small to tell anything
print("2 OK the end of the text in a box is found, whatever the box's border and colours")


# ---------- 3) the picture of the box: where it is, and how much of it ----------
class Box:  # what a session says about where the kept box is
    def __init__(self, rect=None, lines=()):
        self.rect, self.lines = rect, list(lines)

    def box_rect(self):
        return self.rect

    def box_lines(self):
        return self.lines


grabbed = []
real_grab = fx.grab
fx.grab = lambda box: grabbed.append(box) or Image.new("RGB", (box[2] - box[0], box[3] - box[1]), PAPER)
# the picture is of the box and of a little more above and below it: what a program draws for a line of text (the
# caret, the colour of a selection, the tips of tall and of hanging letters) reaches a pixel or two out of a box that
# fits its lines closely
WITH = (100, 197, 700, 263)   # BOX, and 3 pixels more above and below
found = fx.box_picture(Box((100.0, 200.0, 700.0, 260.0)), 1.0)
assert found[0] == WITH and found[1].size == (600, 66) and found[2] == 3 and grabbed == [WITH], (found, grabbed)
# where the program says where its lines are, they tell how far out of the box they reach: that much, and a pixel more
close = fx.box_picture(Box((100.0, 200.0, 700.0, 220.0), [(100.0, 195.5, 300.0, 224.5)]), 1.0)
assert close[0] == (100, 194, 700, 226) and close[2] == 6, close
# (a line that is far out of the box is one the box does not show, scrolled away: it tells nothing)
scrolled = fx.box_picture(Box((100.0, 200.0, 700.0, 260.0), [(100.0, 150.0, 300.0, 174.0), (100.0, 202.0, 300.0, 226.0)]), 1.0)
assert scrolled[0] == WITH and scrolled[2] == 3, scrolled
PAGE = (0, 0, 1900, 1000)  # an editor as big as a page is not covered whole: only where its text is, when that is a few lines
assert fx.box_picture(Box(PAGE, [(40, 100, 300, 120), (40, 124, 520, 144)]), 1.0)[0] == (40, 97, 520, 147)
assert fx.box_picture(Box(PAGE, [(40, y, 300, y + 20) for y in range(0, 1000, 25)]), 1.0) is None  # ... not when it is a page of text
assert fx.box_picture(Box(PAGE), 1.0) is None and fx.box_picture(Box(), 1.0) is None              # nothing known: no picture
assert fx.box_picture(Box(None, [(40, 100, 300, 120)]), 1.0)[0] == (40, 97, 300, 123)             # a box that only says where its text is
assert fx.box_picture(Box((0, 0, 900, 600)), 1.5)[0] == (0, -4, 900, 604) and fx.box_picture(Box((0, 0, 900, 600)), 1.0) is None  # the limits follow the screen's scaling
assert fx.box_picture(Box((100.2, 200.2, 100.9, 260.0)), 1.0) is None                              # nothing a pixel wide
# a box that has stopped growing and scrolls what is in it may say it is as tall as all its text. Most of that is out
# of sight, scrolled away; what is on the screen in its place is something else (what stands above the box). The lines
# the program tells of are those in sight: where the box reaches far beyond them and something else is there, it ends
# at them
def beyond(marks):
    """What is on the screen in a rectangle: plain paper, or (marks) lines of something written there."""
    def look(box):
        im = Image.new("RGB", (box[2] - box[0], box[3] - box[1]), PAPER)
        if marks:
            d = ImageDraw.Draw(im)
            for y in range(6, im.height - 4, 24):
                d.rectangle((10, y, im.width - 40, y + 9), fill=INK)
        return im
    return look


ALL, IN_SIGHT = (100.0, 60.0, 700.0, 262.0), [(100.0, 180.0, 690.0, 200.0), (100.0, 198.0, 650.0, 222.0), (100.0, 218.0, 400.0, 242.0), (100.0, 238.0, 300.0, 262.0)]
assert fx.seen_part(ALL, IN_SIGHT, beyond(True)) == (100.0, 180.0, 700.0, 262.0)           # the lines scrolled away are not the box
assert fx.seen_part(ALL, IN_SIGHT, beyond(False)) == ALL                                  # a box with room in it (it is made taller than its text) is all box
assert fx.seen_part((100.0, 178.0, 700.0, 262.0), IN_SIGHT, beyond(True)) == (100.0, 178.0, 700.0, 262.0)   # a little room round the text is the box's own
assert fx.seen_part(ALL, [], beyond(True)) == ALL and fx.seen_part(None, IN_SIGHT, beyond(True)) is None    # nothing known of the lines: as the program says
assert fx.seen_part(ALL, IN_SIGHT, lambda box: (_ for _ in ()).throw(OSError("no picture"))) == ALL          # the screen cannot be looked at: as the program says
# how much room the box has round its lines is known from before (room: above them, below them): whatever it says it
# has more of now is text out of sight, be it a single line and whatever is on the screen there
assert fx.seen_part((100.0, 160.0, 700.0, 262.0), IN_SIGHT, beyond(False), room=(1.0, 0.0)) == (100.0, 179.0, 700.0, 262.0)
assert fx.seen_part((100.0, 176.0, 700.0, 270.0), IN_SIGHT, beyond(False), room=(6.0, 8.0)) == (100.0, 176.0, 700.0, 270.0)   # (no more than it had: all box)
below = [(100.0, 60.0, 690.0, 84.0), (100.0, 80.0, 650.0, 104.0)]                         # (scrolled to its beginning: what is out of sight is below)
assert fx.seen_part(ALL, below, beyond(True)) == (100.0, 60.0, 700.0, 104.0)
real_grab2 = fx.grab
fx.grab = beyond(True)
found = fx.box_picture(Box(ALL, IN_SIGHT), 1.0)
assert found[0] == (100, 177, 700, 265) and found[1].size == (600, 88), found             # the picture is of what is seen of the box
fx.grab = real_grab2
print("3 OK the box is photographed where Windows says it is, with the little more above and below that its lines are drawn on; a page-sized editor only where its few lines are, a box that scrolls only where it is seen")

# ---------- 4) the real thing once, far off the screen: laid, taken away, gone ----------
old, new = box_image(12), box_image(20)
far = fx.Change((-3200, -2400, -2600, -2340), old, 1.0, under=lambda: new)
assert far.up(2.0) and far.alive and far.shown
far.go(0)
end = time.monotonic() + 4
while far.alive and time.monotonic() < end:
    time.sleep(0.02)
assert not far.alive and far.frames > 10, (far.alive, far.frames)       # it ended by itself, having drawn its frames
print("4 OK a real layer comes up, changes and goes by itself")


# ---------- 5) what the layers draw (no window from here on: they are only asked) ----------
def no_window(self, x, y, width, height):
    self.x, self.y, self.width, self.height = int(x), int(y), max(1, int(width)), max(1, int(height))
    self.hz, self.start, self.frames, self.alive, self.shown, self._stop = 60, time.perf_counter(), 0, True, True, False


layered.LayeredAnimation.__init__ = no_window


class Glass:
    """What a layer has drawn so far, put together the way its window does it."""

    def __init__(self, layer):
        self.layer, self.sent = layer, 0
        self.w, self.h = layer.width, layer.height
        self.data = bytearray(self.w * self.h * 4)
        layer.prepare()

    def frame(self, now):
        """One more frame, for this moment. False when the layer says it is over."""
        result = self.layer.draw(now)
        if result is None:
            return False
        alpha, updates = result
        assert alpha == 1.0, alpha
        for x0, y0, x1, y1, data in updates:  # (a piece that does not fit would be written outside the window's memory)
            assert 0 <= x0 < x1 <= self.w and 0 <= y0 < y1 <= self.h and len(data) == (x1 - x0) * (y1 - y0) * 4, (x0, y0, x1, y1, len(data))
            row = (x1 - x0) * 4
            for r in range(y1 - y0):
                at = ((y0 + r) * self.w + x0) * 4
                self.data[at:at + row] = data[r * row:(r + 1) * row]
        self.sent = len(updates)
        self.layer.frames += 1
        return True

    def image(self):
        """As it would be seen: RGBA, the colours as they are."""
        b, g, r, a = Image.frombytes("RGBA", (self.w, self.h), bytes(self.data)).split()
        return Image.merge("RGBa", (r, g, b, a)).convert("RGBA")


def clear_to(im):
    """How many columns from the left are fully clear: nothing of the layer is left there."""
    box = im.getchannel("A").getbbox()
    return im.width if box is None else box[0]


def whole_from(im, picture):
    """From which column on the layer still is the picture, untouched."""
    box = differs(im, picture).getbbox()
    return 0 if box is None else box[2]


# --- the picture that hides the selecting ---
cover = fx.Cover(BOX, old, 1.0)
glass = Glass(cover)
assert glass.frame(cover.start + 0.01) and glass.sent == 1 and same(glass.image(), old)  # exactly what was there: nothing is seen of it
assert glass.frame(cover.start + 0.50) and glass.sent == 0                               # and nothing more is drawn while it lies there
assert cover.up() and cover.go_at is None
cover.go(0)
t0, steps = cover.go_at, []
cover.go(5)                                                                              # (said twice: the first counts)
assert cover.go_at == t0
while glass.frame(t0 + len(steps) / 60):
    im = glass.image()
    gone, kept = clear_to(im), whole_from(im, old)
    assert gone <= kept <= gone + 70, (len(steps), gone, kept)  # between what is gone and what is still whole: only the edge, thinning out
    steps.append(gone)
assert steps == sorted(steps) and steps[0] < 40 and steps[-1] > 520, steps               # it goes from left to right, all of it
assert 0.35 <= len(steps) / 60 <= 0.82, len(steps)
late = fx.Cover(BOX, old, 1.0)
glass = Glass(late)
assert glass.frame(late.start + 0.01) and late.go_at is None
assert glass.frame(late.start + fx.Cover.WAIT + 0.01) and late.go_at is not None        # nobody said go: it goes by itself. A picture is never left lying over a box
late.close()
assert late._stop
quick = fx.Cover(BOX, old, 1.0)   # told to go before it was ever drawn: it still starts from the whole picture
quick.go(0)
glass = Glass(quick)
assert glass.frame(quick.go_at + 0.2)
assert 10 < clear_to(glass.image()) < 150 and same(glass.image().crop((200, 0, 600, 60)), old.crop((200, 0, 600, 60))), clear_to(glass.image())
dead = fx.Cover(BOX, old, 1.0)    # a layer that never came up is not waited for
dead.shown = dead.alive = False
t = time.perf_counter()
assert not dead.up() and time.perf_counter() - t < 0.2
print("5a OK the picture over the box is exactly the box; it is taken away from left to right, and never stays")


# --- the old text turning into the new ---
def run(layer, **told):
    """Every frame of a layer from the moment it is told to go, 60 a second: (the picture before that, [pictures]).
    told: what it is told as it goes (see Change.go)."""
    glass = Glass(layer)
    assert glass.frame(layer.start + 0.01)
    first = glass.image()
    layer.go(0, **told)
    shots = []
    while glass.frame(layer.go_at + len(shots) / 60):
        shots.append(glass.image())
        assert len(shots) < 600, "the layer does not end"
    return first, shots


def lit(im, tint=fx.LIGHT, y=30):
    """The columns where there is light, in one row of the box (30: a row through its text), and how strong it is
    there (0..1): [(x, strength, (r, g, b, a))]. The paper and the ink of the box are grey and the light is blue:
    what blue there is, is the light's."""
    row = im.crop((0, y, im.width, y + 1)).tobytes()
    found = []
    for x in range(im.width):
        r, g, b, a = row[4 * x:4 * x + 4]
        strength = (b - r) * a / 255 / (tint[2] - tint[0])
        if strength > 0.02:
            found.append((x, strength, (r, g, b, a)))
    return found


def look_at(shots, picture, text_end, tint=fx.LIGHT, scale=1.0, peak=0.62):
    """What must hold for every change, whatever the texts: checked on its frames. Returns how far the light got."""
    reach = text_end + round(10 * scale)                                   # as far as the text, and a little room
    band = round((190 + 22 + 30) * scale) + 30                             # the light's trail, its head, and the softening
    fronts, furthest, brightest = [], 0, 0
    for n, im in enumerate(shots):
        # the light is on the letters, not a band of colour across the box: the paper above and below the text has none,
        # not even just above and below the letters (no glow round them: on a few words that reads as a small blue box)
        assert not lit(im, tint, round(8 * scale)) and not lit(im, tint, round(52 * scale)), (n, "light on the paper of the box")
        assert not lit(im, tint, round(19 * scale)) and not lit(im, tint, round(41 * scale)), (n, "a glow round the letters")
        light = lit(im, tint, round(30 * scale))
        kept = whole_from(im, picture)
        fronts.append(kept)
        if light:
            xs = [x for x, _, _ in light]
            assert max(xs) - min(xs) <= band, (n, min(xs), max(xs))        # a band of light, not a wash over the box
            assert max(xs) <= reach + round(14 * scale), (n, max(xs), reach)  # never beyond the end of the text
            assert max(xs) <= kept, (n, max(xs), kept)                     # the light is where the old gives way, not ahead of it
            x, strength, _ = max(light, key=lambda found: found[1])
            assert strength <= peak + 0.03, (n, x, strength)               # a soft light
            for at, _, pixel in light:                                     # well behind the edge the old picture is gone: there is
                if at < x - round(45 * scale) and pixel[3] > 40:           # the light alone, the same as on a typed-in translation
                    assert all(abs(pixel[i] - tint[i]) <= 16 for i in range(3)), (n, at, pixel, tint)
            furthest, brightest = max(furthest, max(xs)), max(brightest, strength)
        gone = clear_to(im)
        assert gone <= kept, (n, gone, kept)
    assert fronts == sorted(fronts) and fronts[0] < 90 * scale and fronts[-1] >= reach, (fronts[:3], fronts[-3:], reach)  # from left to right, past the text
    assert brightest >= peak * 0.7, brightest                              # there is a light to be seen
    assert clear_to(shots[-1]) >= reach, (clear_to(shots[-1]), reach)      # behind it nothing is left: the new text, as the box draws it
    return furthest


first, shots = run(fx.Change(BOX, old, 1.0, under=lambda: new))
assert same(first, old)                                                    # the old text stays in sight while the new one goes in underneath
far_as = look_at(shots, old, end_of(20))                                   # the new text is the longer one: the change runs to its end
assert far_as >= end_of(20) - 6, far_as
assert 0.55 <= len(shots) / 60 <= 1.42, len(shots)
mid = shots[len(shots) // 2]                                               # half-way: new on the left, the old still on the right
edge = whole_from(mid, old)
assert 120 < edge < 480 and same(mid.crop((edge, 0, 600, 60)), old.crop((edge, 0, 600, 60))) and clear_to(mid) > 0, (edge, clear_to(mid))
first, shots = run(fx.Change(BOX, new, 1.0, under=lambda: old))            # the old text is the longer one: the typing goes on to its end,
assert end_of(12) - 6 <= look_at(shots, new, end_of(20)) <= end_of(12) + 24   # and the light is on the new letters, as far as there are any
fx.grab = lambda box: new                                                  # (not told what is underneath: it looks for itself)
assert look_at(run(fx.Change(BOX, old, 1.0))[1], old, end_of(20)) >= end_of(20) - 6
# it ends where the text ends, not at the end of the box: a short text in a wide box is done sooner, and no light runs on
wide_short, wide_long = box_image(12, width=1200), box_image(70, width=1200)
WIDE = (100, 200, 1300, 260)
short = run(fx.Change(WIDE, wide_short, 1.0, under=lambda: wide_short))[1]
long = run(fx.Change(WIDE, wide_short, 1.0, under=lambda: wide_long))[1]
assert look_at(short, wide_short, end_of(12)) <= end_of(12) + 24 and look_at(long, wide_short, end_of(70)) >= end_of(70) - 6
assert 0.55 <= len(short) / 60 < len(long) / 60 - 0.3 and len(long) / 60 <= 1.42, (len(short), len(long))
# a dark box: the lighter light, a little fainter
dark_old, dark_new = (box_image(n, paper=(30, 30, 30), ink=(235, 235, 235)) for n in (12, 20))
look_at(run(fx.Change(BOX, dark_old, 1.0, under=lambda: dark_new))[1], dark_old, end_of(20), tint=fx.LIGHT_ON_DARK, peak=0.50)
# a screen at 150%: everything half as big again, and no slower
big_old, big_new = (box_image(n).resize((900, 90), Image.NEAREST) for n in (12, 20))
big = run(fx.Change((100, 200, 1000, 290), big_old, 1.5, under=lambda: big_new))[1]
look_at(big, big_old, end_of(20) * 1.5, scale=1.5)
assert abs(len(big) - len(shots)) <= 3, (len(big), len(shots))


def no_screen():
    raise OSError("the screen cannot be read")


shots = run(fx.Change(BOX, old, 1.0, under=no_screen))[1]                  # what is underneath cannot be seen: across the whole box, then
assert clear_to(shots[-1]) > 560 and all(not lit(im, y=8) for im in shots), clear_to(shots[-1])
# the light falls where the letters are: on those of the new text where the old has gone, on the old ones where they still lie
mid = run(fx.Change(BOX, old, 1.0, under=lambda: new))[1][24]
edge = whole_from(mid, old)   # (from here on the old picture is untouched: the light is behind it)
on_letter = [s for x, s, _ in lit(mid) if 20 <= x < edge and (x - 20) % 14 < 8]       # columns of the bars that stand for letters
between = [s for x, s, _ in lit(mid) if 20 <= x < edge and 9 <= (x - 20) % 14 <= 12]  # ... and of the gaps between them
assert on_letter and max(on_letter) > 0.3 and not between, (max(on_letter), between[:5])   # ... and none between them
print("5b OK the old text gives way to the new from left to right, a soft light on the edge, as far as the text reaches and no further")


# --- the new text takes more lines than the old, and the box has grown by them ---
def lines_image(counts, width=600, ink=INK):
    """A picture of an input box with a line of text (bars, as in box_image) for each count: 26 pixels to a line."""
    im = Image.new("RGB", (width, 18 + 26 * len(counts)), PAPER)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, width - 1, im.height - 1), outline=EDGE, width=2)
    for row, chars in enumerate(counts):
        for n in range(chars):
            d.rectangle((20 + 14 * n, 12 + 26 * row, 27 + 14 * n, 28 + 26 * row), fill=ink)
    return im


def page(box_picture, top, height=190, up=0, down=0):
    """What is on the screen where the layer lies: other things of the program above and below the box (dotted
    here), and the box, its top edge at `top`. up: by how much what is above the box has moved up; down: by how much
    what is below it has moved down (a box that grows pushes the one or the other)."""
    im = Image.new("RGB", (600, height), (250, 250, 250))
    d = ImageDraw.Draw(im)
    for y in range(4, height + 120, 9):
        for at in (y - up, y + down):
            if (at < top) == (at == y - up) and 0 <= at < height:   # (moved up above the box, moved down below it)
                d.line((30 + y % 40, at, 400, at), fill=(150, 150, 150))
    im.paste(box_picture, (0, top))
    return im


OLD = (140, 70, 70)   # the old text is in another colour here, so that it can be told from the new where the two lie in the same place


def what(picture, x, y):
    """What is at a place in the box: "old" text, "new" text (lit or not), or "paper"."""
    r, g, b = picture.convert("RGB").getpixel((x, y))
    return "old" if r > b + 30 else "paper" if min(r, g, b) > 200 else "new"


def typed(picture, top, count):
    """How many letters of a line of the new text are out, from its beginning; top: where the line's bars begin."""
    n = 0
    while n < count and what(picture, 23 + 14 * n, top + 8) == "new":
        n += 1
    return n


def is_edge(pixel):
    return all(abs(v - e) <= 3 for v, e in zip(pixel, EDGE))   # (a shade off where the layer is half gone)


def box_top(picture):
    """Where the box begins: the first row in which its border is at the left edge."""
    return next(y for y in range(picture.height) if is_edge(picture.convert("RGB").getpixel((0, y))))


def on_screen(layer_shots, screen):
    return [Image.alpha_composite(screen.convert("RGBA"), im) for im in layer_shots]


# two lines become four, in a box that grows upwards (its bottom edge stays where it is; what is above it moves up)
new_counts = [38, 36, 20, 6]
old_box, new_box = lines_image([34, 12], ink=OLD), lines_image(new_counts)
was, is_now = page(old_box, 80), page(new_box, 28, up=52)
grown = fx.Change((100, 120, 700, 310), was, 1.0, under=lambda: is_now, core=(0, 80, 600, 150), where=lambda: (0, 28, 600, 150))
first, shots = run(grown)
assert same(first, was)                                                    # until the new text is in, nothing has changed to the eye
seen = on_screen(shots, is_now)
# it does not grow first and get filled afterwards: when the typing sets off the box is as tall as it was, the old
# text is in it, and the typing begins where the old text begins
assert box_top(seen[0]) == 80 and same(seen[0].crop((0, 80, 600, 90)), was.crop((0, 80, 600, 90)).convert("RGBA")), box_top(seen[0])
assert same(seen[0].crop((80, 86, 594, 144)), was.crop((80, 86, 594, 144))), "the old text is not where it stood when the typing sets off"
tops = [box_top(picture) for picture in seen]
assert tops == sorted(tops, reverse=True) and sorted(set(tops)) == [28, 54, 80], sorted(set(tops))   # it grows a line at a time
for n, picture in enumerate(seen):
    lines_there = 2 + (80 - tops[n]) // 26                                 # how many lines tall the box is in this picture
    out = [typed(picture, tops[n] + 12 + 26 * j, new_counts[j]) if j < lines_there else 0 for j in range(4)]
    for j in range(1, 4):                                                  # a line does not begin before the one above it is out,
        assert not out[j] or out[j - 1] == new_counts[j - 1], (n, tops[n], out)
    if n and tops[n] < tops[n - 1]:                                        # and the box grows only when the typing has got to the end of a line
        assert out[lines_there - 2] == new_counts[lines_there - 2] and out[lines_there - 1] <= 3, (n, tops[n], out)
    # what is above the box is not the layer's: there the screen itself is seen, as it is (what was above went up when
    # the box grew, all at once: that is its program's doing). The room the box has yet to grow into is plain paper
    assert same(picture.crop((0, 0, 600, 25)), is_now.crop((0, 0, 600, 25)).convert("RGBA")), (n, "the layer shows something above the box")
    if tops[n] > 30:
        assert picture.crop((0, 28, 600, tops[n] - 2)).convert("RGB").getcolors(4) == [(600 * (tops[n] - 30), (250, 250, 250))], (n, tops[n], "the room the box has yet to grow into is not plain paper")
    if tops[n] == 80 and out[0] < new_counts[0] - 6:                       # while the first line is typed over the first old line, the second old line is as it was
        assert same(picture.crop((6, 117, 594, 144)), was.crop((6, 117, 594, 144))), (n, "the old text went before the typing got to it")
half = next(n for n, picture in enumerate(seen) if typed(picture, 92, 38) >= 19)
assert tops[half] == 80 and what(seen[half], 23 + 14 * 33, 100) == "old", "the old text ahead of the typing is gone too soon"
# The program takes a moment to draw the new text, and what is beneath the layer may go on changing for a while (the
# layer waits for it to stand still before the typing sets off). It does not go on showing the old picture all that
# while: what was above the box has gone up at once, on the real screen, and a picture of where it was, left lying in
# the room the box may grow into, shows a line of it twice. From the first look that finds the screen changed, the
# layer shows the box as it is before the typing (as tall as it was, its old text in it) and nothing else
still_changing, on_glass = [], []


def not_still_yet():
    """What is beneath the layer: the new text is in, and for the first few looks something in the box is still
    changing. (Each time it is looked at, what lies on the glass at that moment is noted.)"""
    on_glass.append(waiting_glass.image())
    im = is_now.copy()
    if len(on_glass) <= 4:
        ImageDraw.Draw(im).rectangle((300, 120, 330 + 20 * len(on_glass), 140), fill=INK)
    return im


waiting = fx.Change((100, 120, 700, 310), was, 1.0, under=not_still_yet, core=(0, 80, 600, 150), where=lambda: (0, 28, 600, 150))
waiting_glass = Glass(waiting)
assert waiting_glass.frame(waiting.start + 0.01)
waiting.go(0)
while waiting_glass.frame(waiting.go_at + len(still_changing) / 60):
    still_changing.append(waiting_glass.image())
    assert len(still_changing) < 600, "the layer does not end"
assert len(on_glass) >= 5 and same(on_glass[0], was), len(on_glass)   # (at the first look nothing is known yet: the old picture lies there)
for n, lying in enumerate(on_glass[1:5], 1):   # the screen had changed at the first look; it is still changing at these
    assert lying.getchannel("A").crop((0, 0, 600, 25)).getbbox() is None, (n, "the old picture still lies over what is above the box, though the screen has changed")
    before_typing = Image.alpha_composite(is_now.convert("RGBA"), lying)
    assert box_top(before_typing) == 80 and same(before_typing.crop((6, 86, 594, 144)), was.crop((6, 86, 594, 144))), (n, "the box is not shown as it is before the typing")
assert same(Image.alpha_composite(is_now.convert("RGBA"), still_changing[-1]).crop((0, 0, 600, 112)), is_now.crop((0, 0, 600, 112)))
# the same when the box has a bar of its own to scroll its text by, at its right edge (a box in a page, whose text has
# become more than it shows). The bar's knob stands across the lines, in the rows between them too. It is not a
# letter of any of them, and the lines are found as they are: the box grows a line at a time all the same. It does not
# stand there at its full height from the start, the typing going over several lines at once
assert fx.bar_width(new_box, 6, 1.0) == 0, fx.bar_width(new_box, 6, 1.0)     # (no bar: nothing is taken for one)
barred = new_box.copy()
ImageDraw.Draw(barred).rectangle((584, 4, 597, barred.height - 5), fill=(241, 241, 241))   # the bar: a shade off the paper,
ImageDraw.Draw(barred).rectangle((588, 30, 593, 100), fill=(193, 193, 193))                # ... and its knob
assert fx.bar_width(barred, 6, 1.0) == 16, fx.bar_width(barred, 6, 1.0)      # (from where the bar begins to the box's edge)
now_bar = page(barred, 28, up=52)
with_bar = fx.Change((100, 120, 700, 310), was, 1.0, under=lambda: now_bar, core=(0, 80, 600, 150), where=lambda: (0, 28, 600, 150))
bar_shots = run(with_bar)[1]
seen_bar = on_screen(bar_shots, now_bar)
assert (with_bar.m, with_bar.n, with_bar.way) == (2, 4, "up"), (with_bar.m, with_bar.n, with_bar.way)
tops_bar = [box_top(picture) for picture in seen_bar]
assert tops_bar == sorted(tops_bar, reverse=True) and sorted(set(tops_bar)) == [28, 54, 80], sorted(set(tops_bar))
for n, picture in enumerate(seen_bar):
    there = 2 + (80 - tops_bar[n]) // 26
    out = [typed(picture, tops_bar[n] + 12 + 26 * j, new_counts[j]) if j < there else 0 for j in range(4)]
    for j in range(1, 4):                                                  # (line after line, as without the bar)
        assert not out[j] or out[j - 1] == new_counts[j - 1], (n, tops_bar[n], out)
assert not any(found[0] >= 584 for im in bar_shots for y in (40, 62, 100, 126) for found in lit(im, y=y)), "the light falls on the bar"
# ... and while the box is still growing there is no bar in it: a box shows one only once its text is more than it
# holds. (Shown from the start, the knob would stand in a box that is not yet full.) In the end it is there
for n, picture in enumerate(seen_bar):
    if tops_bar[n] > 28:
        strip = picture.convert("RGB").crop((584, tops_bar[n] + 2, 598, 148))
        assert strip.getcolors(2) == [(strip.width * strip.height, PAPER)], (n, tops_bar[n], "the bar is in a box that is still growing", strip.getcolors(6))
    else:
        # ... and once the box is as tall as it gets, the bar that is seen is the program's own, alive: the layer shows no
        # picture of one. Nothing of the layer lies over the bar from then on
        assert bar_shots[n].getchannel("A").crop((584, 30, 598, 148)).getbbox() is None, (n, "the layer lies over the bar of a box that is as tall as it gets")
assert any(top == 28 for top in tops_bar[:-20]), "the box was never seen at its full height before the end"
assert seen_bar[-1].convert("RGB").getpixel((590, 28 + 60)) == (193, 193, 193)
assert same(seen_bar[-1].crop((0, 0, 600, 112)), now_bar.crop((0, 0, 600, 112))) and box_top(seen_bar[-1]) == 28



def old_under_new(picture, y):
    """Is there, anywhere in a row, old text and new text in the same place? (The old ink is reddish and fades into
    white paper: a place that is reddish, and darker than the old ink alone could make it, has new ink in it too.)"""
    row = picture.convert("RGB").crop((20, y, 590, y + 1)).tobytes()
    return any(r - b > 10 and r < 255 - 115 * (r - b) / 70 - 14 for r, b in zip(row[0::3], row[2::3]))


# a new letter always comes out on clear paper: nowhere do old and new text lie in the same place
assert not any(old_under_new(picture, y) for n, picture in enumerate(seen) if tops[n] == 80 for y in (96, 100, 104, 122, 126, 130)), "old and new text in one place"
assert same(seen[-1].crop((0, 0, 600, 112)), is_now.crop((0, 0, 600, 112))) and box_top(seen[-1]) == 28   # in the end: the screen as it is
assert all(not lit(im, y=10) and not lit(im, y=186) for im in shots)       # the light is on the letters, never round the box
assert any(lit(im, y=y) for im in shots for y in (100, 126)), "no light on the letters being typed"
assert 0.55 <= len(shots) / 60 <= fx.Change.LONGEST + 3 * fx.Change.MORE + 0.02, len(shots)

# one line becomes two in a box that grows downwards (its top edge stays; what is below it is pushed down)
old_one, new_two = lines_image([30], ink=OLD), lines_image([40, 9])
was_d, now_d = page(old_one, 40), page(new_two, 40, down=26)
downward = fx.Change((100, 120, 700, 310), was_d, 1.0, under=lambda: now_d, core=(0, 40, 600, 84), where=lambda: (0, 40, 600, 110))
shots_d = run(downward)[1]
seen_d = on_screen(shots_d, now_d)


def box_bottom(picture):
    return max(y for y in range(picture.height) if is_edge(picture.convert("RGB").getpixel((0, y))))


bottoms = [box_bottom(picture) for picture in seen_d]
assert bottoms == sorted(bottoms) and sorted(set(bottoms)) == [83, 109], sorted(set(bottoms))
for n, picture in enumerate(seen_d):
    # what is below the box is not the layer's: there the screen itself is seen, as it is (what was below went down
    # when the box grew, all at once: that is its program's doing)
    assert same(picture.crop((0, 114, 600, 190)), now_d.crop((0, 114, 600, 190))), (n, "the layer shows something below the box")
    if bottoms[n] == 83:                                                   # while the first line is typed the box is as tall as it was, and the room it has yet to grow into is plain paper
        assert picture.crop((0, 88, 600, 112)).convert("RGB").getcolors(4) == [(600 * 24, (250, 250, 250))], (n, "the room the box has yet to grow into is not plain paper")
    else:                                                                  # it grew when the typing got to the end of that line
        assert typed(picture, 52, 40) == 40, (n, typed(picture, 52, 40))
assert all(im.getpixel((x, y))[3] == 0 for im in shots_d for x in (5, 300, 595) for y in (120, 150, 185)), "the layer lies over what is below the box"

# a box that fits its text closely, with no room above or below the letters (a chat program's): what the typing has
# not got to is covered to the very top and bottom of the letters, and the old text ahead of it is whole
def tight_image(chars, ink=INK):
    im = Image.new("RGB", (600, 20), PAPER)
    d = ImageDraw.Draw(im)
    for n in range(chars):
        d.rectangle((20 + 14 * n, 1, 27 + 14 * n, 18), fill=ink)
    return im


tight_old, tight_new = tight_image(8, ink=OLD), tight_image(30)
tight = on_screen(run(fx.Change((100, 200, 700, 220), tight_old, 1.0, under=lambda: tight_new))[1], tight_new)
for x in (23 + 14 * 20, 23 + 14 * 26):   # far ahead of the typing: nothing of the new text, not the tops of its letters nor their bottoms
    assert all(what(tight[6], x, y) == "paper" for y in range(20)), ("the new text shows ahead of the typing", [what(tight[6], x, y)[0] for y in range(20)])
assert all(what(tight[0], 23 + 14 * 6, y) == "old" for y in range(1, 19)), "the old text ahead of the typing is not whole"
# ... and nowhere, at no moment, is there the top or the bottom of a new letter without its middle (just ahead of the typing the paper is clear)
for n, picture in enumerate(tight):
    for k in range(9, 30):
        x = 23 + 14 * k
        assert (what(picture, x, 2) == "new") == (what(picture, x, 10) == "new") == (what(picture, x, 17) == "new"), (n, k, "a sliver of a new letter")
assert same(tight[-1], tight_new)
# ... nor where the tips of the letters reach a pixel out of the box itself, above and below (a line set closely)
def spilling(chars, ink=INK):
    im = Image.new("RGB", (600, 30), PAPER)
    d = ImageDraw.Draw(im)
    for n in range(chars):
        d.rectangle((20 + 14 * n, 4, 27 + 14 * n, 25), fill=ink)   # the box is rows 5..24 of this: the letters are a row taller at either end
    return im


spill_new = spilling(30)
spilled = on_screen(run(fx.Change((100, 200, 700, 230), spilling(8, ink=OLD), 1.0, under=lambda: spill_new, core=(0, 5, 600, 25)))[1], spill_new)
for n, picture in enumerate(spilled):
    for k in range(9, 30):
        x = 23 + 14 * k
        assert (what(picture, x, 4) == "new") == (what(picture, x, 14) == "new") == (what(picture, x, 25) == "new"), (n, k, "the tip of a new letter shows outside the box")
# (told how far the box is drawn on above and below, it goes by that)
deep = fx.Change((100, 200, 700, 230), spilling(8, ink=OLD), 1.0, under=lambda: spill_new, core=(0, 9, 600, 21), spill=5)
run(deep)
assert deep.at == (0, 4, 600, 26), deep.at


# ... nor to its left and right: the first letter of a line may stand at the very edge of the box, and the last letter of
# a full line end at the other edge. What the typing has not got to is the old text there too, not a strip of the new
def edge_image(counts, ink=INK, tails=(), caret=None):
    """A box that fits its text closely on every side: lines 20 apart, the letters (bars 8 wide, 6 apart, rows 2..17
    of their line) from its very left edge on; with 43 of them a line ends at its very right edge. tails: (line,
    letter) of letters that hang two rows lower, thinly; caret: (line, letters before it): a stroke taller than the
    letters, from 6 rows above them (among the letters of the line above) to 2 rows below."""
    im = Image.new("RGB", (596, 20 * len(counts)), PAPER)
    d = ImageDraw.Draw(im)
    for row, chars in enumerate(counts):
        for n in range(chars):
            d.rectangle((14 * n, 20 * row + 2, 14 * n + 7, 20 * row + 17), fill=ink)
    for row, n in tails:
        d.rectangle((14 * n + 3, 20 * row + 18, 14 * n + 4, 20 * row + 19), fill=ink)
    if caret:
        row, n = caret
        d.line((14 * n - 4, 20 * row - 4, 14 * n - 4, 20 * row + 19), fill=ink)
    return im


def out(picture, row, count):
    """How many letters of a line of such a box are the new text's, from its beginning."""
    n = 0
    while n < count and what(picture, 14 * n + 3, 20 * row + 10) == "new":
        n += 1
    return n


EDGES = (100, 200, 696, 240)
edge_old, edge_new = edge_image([43, 20], ink=OLD), edge_image([43, 30])
edge = on_screen(run(fx.Change(EDGES, edge_old, 1.0, under=lambda: edge_new))[1], edge_new)
assert what(edge[0], 2, 10) != "new", "the first letter of the new text is there at once, at the left edge of the box"
for n, picture in enumerate(edge):
    if out(picture, 0, 43) < 30:   # the typing is on the first line, far from its end
        assert what(picture, 593, 10) == "old", (n, "the end of the first line is not the old text any more")
        assert what(picture, 2, 30) == "old" and what(picture, 14 * 19 + 3, 30) == "old", (n, "the second line is not the old text any more")
assert same(edge[-1], edge_new)
# a box with a border of its own keeps it: the border is never painted over, not for a moment
framed = on_screen(run(fx.Change(BOX, old, 1.0, under=lambda: new))[1], new)
for n, picture in enumerate(framed):
    px = picture.convert("RGB").load()
    assert all(is_edge(px[x, y]) for y in range(60) for x in (0, 1, 598, 599)), (n, "the border of the box is painted over, at its side")
    assert all(is_edge(px[x, y]) for x in range(0, 600, 7) for y in (0, 1, 58, 59)), (n, "the border of the box is painted over, above or below")
# the caret stands after the last letter, and it is taller than the letters: in lines set closely its top is among the
# hanging letters of the line above. It is not seen before the typing has got to it, whether it showed when the layer
# looked at the screen or has come on since (it blinks)
caret_new = edge_image([43, 30], caret=(1, 30))
for seen_by_layer in (caret_new, edge_new):
    carets = on_screen(run(fx.Change(EDGES, edge_old, 1.0, under=lambda: seen_by_layer))[1], caret_new)
    for n, picture in enumerate(carets):
        if out(picture, 1, 30) < 29:
            there = [what(picture, 14 * 30 - 4, y) for y in (16, 17, 18, 19, 30, 38, 39)]
            assert there == ["paper"] * 7, (n, "the caret shows before the typing has got to it", there)
    assert any(what(picture, 14 * 30 - 4, 17) == "new" for picture in carets), "the top of the caret never came out"
    assert same(carets[-1], caret_new)   # ... and in the end it is there, all of it
# a letter that hangs below its line, alone in doing so (the one y of a line): all of it comes out with its line. Its
# tail is not held back until the line below is typed
tail_new = edge_image([43, 30], tails=[(0, 10)])
tails = on_screen(run(fx.Change(EDGES, edge_old, 1.0, under=lambda: tail_new))[1], tail_new)
past = next(picture for picture in tails if out(picture, 0, 43) >= 20)   # the typing is well past that letter, and still on its line
assert out(past, 1, 30) == 0 and what(past, 14 * 10 + 3, 19) == "new", "the tail of a hanging letter is held back"
# a box in a frame wider than itself (a chat program's: buttons to its left and right stand in the same frame), in a
# window with more in it: a list down its left side, what was said so far above. When the box grows, the frame grows
# with it across its whole width, a line at a time with the typing. It does not jump at its two ends while its middle
# takes its time
TALK, LIST, KNOB = (120, 160, 120), (120, 120, 120), (90, 90, 90)


def scene(counts, ink=INK, moved=0, middle=False, close=0, bar=False):
    """A window 900 wide: a list down its left side (to x = 100); what was said so far (lines across, from the top);
    over that, standing on row 200, the frame (x 120..880) with a knob at either end of its last line and the box
    (x 180..780, 26 rows to a line, no border of its own) between them. moved: by how much what was said has been
    pushed up (0: the frame simply covers more of it as it grows). middle: the knobs stand half-way up the frame
    instead, however tall it is. close: the frame begins that many rows nearer to the first line than it otherwise
    does (a box that has reached its greatest height and scrolls: its first line in sight is cut close). bar: a bar
    across the top of the window (rows 0..19) that stays where it is: what was said goes up under it."""
    im = Image.new("RGB", (900, 220), (250, 250, 250))
    d = ImageDraw.Draw(im)
    for y in range(4, 400, 9):
        if 0 <= y - moved < 220:
            d.line((130 + y % 40, y - moved, 700 + y % 60, y - moved), fill=TALK)
    if bar:
        d.rectangle((120, 0, 879, 19), fill=(232, 232, 240))
        for x in range(140, 860, 30):
            d.line((x, 9, x + 12, 9), fill=(60, 60, 70))
    d.rectangle((0, 0, 100, 219), fill=(230, 228, 222))
    for y in range(6, 220, 11):
        d.line((10, y, 80, y), fill=LIST)
    top = 200 - 24 - 26 * len(counts)
    d.rectangle((120, top + close, 879, 199), fill=PAPER, outline=EDGE, width=2)
    knob = (top + 200) // 2 - 8 if middle else 167
    for x in (140, 800):
        d.rectangle((x, knob, x + 20, knob + 16), fill=KNOB)
    for row, chars in enumerate(counts):
        for n in range(chars):
            d.rectangle((180 + 14 * n, top + 17 + 26 * row, 187 + 14 * n, top + 33 + 26 * row), fill=ink)
    return im


def frame_top(picture, x):
    """Where the frame begins in a column: the first row in which its border is."""
    px = picture.convert("RGB").load()
    return next((y for y in range(220) if is_edge(px[x, y])), None)


def framed_box(lines):
    """Where the box is in such a window when it holds that many lines."""
    return (180, 200 - 12 - 26 * lines, 780, 188)


# the frame the box stands in is found by its border: a line across above the box and one below it, a line down at
# either side. Where there is none, the box is all there is
assert fx.frame_round(scene([30, 12]), framed_box(2), 1.0) == (120, 124, 880, 200), fx.frame_round(scene([30, 12]), framed_box(2), 1.0)
assert fx.frame_round(scene([36, 34, 20, 6]), framed_box(4), 1.0) == (120, 72, 880, 200)
dashed = scene([30, 12])
for x in range(180, 780, 20):   # (something in the frame above the box that runs only half-way across it is not the frame's edge)
    ImageDraw.Draw(dashed).line((x, 130, x + 9, 130), fill=EDGE)
assert fx.frame_round(dashed, framed_box(2), 1.0) == (120, 124, 880, 200), fx.frame_round(dashed, framed_box(2), 1.0)
assert fx.frame_round(Image.new("RGB", (900, 220), PAPER), framed_box(2), 1.0) == framed_box(2)
assert fx.frame_round(page(lines_image([34, 12]), 80), (6, 86, 594, 144), 1.0) == (0, 80, 600, 150)   # (a box with a border of its own, told as its inside)
# everything in the box is selected (by hand, or a conversion was taken back: its program then leaves the text
# selected). Nearly all of the box is the colour of the selection, with the letters light on that. The frame it stands
# in is the same frame: its paper is what is round the box, and at the ends of its lines
MARKED, ON_MARKED = (51, 103, 209), (240, 244, 255)


def select_all_of(picture, counts, left, top):
    """The lines of such a box (see scene, lines_image) drawn as selected, from (left, top) of its first line's share."""
    d = ImageDraw.Draw(picture)
    for row, chars in enumerate(counts):
        d.rectangle((left, top + 26 * row, left + 14 * chars - 1, top + 26 * row + 25), fill=MARKED)
        for n in range(chars):
            d.rectangle((left + 14 * n, top + 5 + 26 * row, left + 7 + 14 * n, top + 21 + 26 * row), fill=ON_MARKED)
    return picture


chosen = select_all_of(scene([42, 42, 42, 30]), [42, 42, 42, 30], 180, framed_box(4)[1])
assert fx.frame_round(chosen, framed_box(4), 1.0) == (120, 72, 880, 200), fx.frame_round(chosen, framed_box(4), 1.0)
# (a box with a border of its own, all selected: found as it is when nothing is selected)
assert fx.frame_round(page(select_all_of(lines_image([40, 40]), [40, 40], 20, 7), 80), (6, 86, 594, 144), 1.0) == fx.frame_round(page(lines_image([40, 40]), 80), (6, 86, 594, 144), 1.0)


def only_the_box(layer_shots, top=72, why=""):
    """The layer is the box's and nothing else's: above where the frame the box stands in is in the end, and to
    either side of that frame, nothing of the layer is there in any shot. (The screen itself is seen.)"""
    for n, im in enumerate(layer_shots):
        above = [(x, y) for x in (5, 60, 110, 130, 300, 450, 700, 870, 885, 895) for y in (5, 30, top - 12) if im.getpixel((x, y))[3]]
        beside = [(x, y) for x in (5, 60, 105, 895) for y in (80, 120, 160, 200) if im.getpixel((x, y))[3]]
        assert not above and not beside, (why, n, "the layer lies over what is not the box: above it at", above, "beside it at", beside)


WINDOW = (100, 100, 1000, 320)
for moved in (0, 52):
    wide_was, wide_now = scene([30, 12], ink=OLD), scene([36, 34, 20, 6], moved=moved)
    wide = fx.Change(WINDOW, wide_was, 1.0, under=lambda: wide_now, core=framed_box(2), where=lambda: framed_box(4), before=wide_was)
    first, shots = run(wide)
    assert same(first, wide_was) and (wide.n, wide.m, wide.way) == (4, 2, "up"), (wide.n, wide.m, wide.way)
    seen = on_screen(shots, wide_now)
    tops = []
    for n, picture in enumerate(seen):
        found = [frame_top(picture, x) for x in (130, 150, 170, 300, 600, 790, 830, 870)]
        assert len(set(found)) == 1, (moved, n, "the frame is not of one height across its width", found)
        tops.append(found[0])
        px = picture.load()
        assert all(px[x, 175][:3] == KNOB for x in (150, 810)), (moved, n, "a knob of the frame is gone")
        # what was said so far is not the layer's: above where the frame is in the end, the screen itself is seen
        assert same(picture.crop((0, 0, 900, 70)), wide_now.crop((0, 0, 900, 70)).convert("RGBA")), (moved, n, "the layer shows something above the frame")
        # the room the frame has yet to grow into: where what was said stays, the frame grows over it and it is seen
        # there until then; where the program has sent it up (all at once, when the box grew), that room is plain paper
        if found[0] > 74:
            room = picture.crop((122, 72, 878, found[0] - 1))
            if moved:
                assert room.convert("RGB").getcolors(4) == [(756 * (found[0] - 73), (250, 250, 250))], (n, found[0], "the room the frame has yet to grow into is not plain paper")
            else:
                assert same(room, wide_was.crop((122, 72, 878, found[0] - 1)).convert("RGBA")), (n, found[0], "what the frame is growing over is not as it was")
    assert tops[0] == 124 and sorted(set(tops)) == [72, 98, 124] and tops == sorted(tops, reverse=True), (moved, sorted(set(tops)))
    # the list down the side has nothing to do with it, nor has anything else outside the frame: the layer holds nothing back there
    assert all(im.getpixel((50, y))[3] == 0 for im in shots for y in (20, 110, 200)), (moved, "the layer lies over the list at the side")
    only_the_box(shots, why="moved %d" % moved)
    assert same(seen[-1], wide_now)
    # ... and in the box the typing is as ever: from the beginning of the old text, a line at a time
    assert what(seen[0], 183 + 14 * 20, 150) == "old" and what(seen[0], 183 + 14 * 6, 176) == "old", "the old text is not where it stood"
    half = next(picture for n, picture in enumerate(seen) if tops[n] == 124 and what(picture, 183 + 14 * 12, 150) == "new")
    assert what(half, 183 + 14 * 26, 150) == "old" and what(half, 183 + 14 * 6, 176) == "old"
# a box that has reached its greatest height: its frame has grown a little less than its lines of text have come to (the
# first line in sight is cut close). The frame is still one frame all the way, and nothing of the text shows in the gap
close_now = scene([36, 34, 20, 6], close=5)
close = on_screen(run(fx.Change(WINDOW, wide_was, 1.0, under=lambda: close_now, core=framed_box(2), where=lambda: framed_box(4), before=wide_was))[1], close_now)
close_tops = []
for n, picture in enumerate(close):
    found = [frame_top(picture, x) for x in (130, 150, 170, 300, 600, 790, 830, 870)]
    assert len(set(found)) == 1, (n, "the frame is not of one height across its width", found)
    close_tops.append(found[0])
    lines_there = 4 - round((found[0] - 77) / 23.5)   # how many lines tall the box is in this picture
    first_line = 84 + 26 * (4 - lines_there) + 5      # where the letters of its first line begin
    assert all(what(picture, 183 + 14 * k, y) == "paper" for k in (0, 5, 17) for y in range(found[0] + 2, first_line)), (n, found[0], "something of the text shows between the frame and its first line")
assert close_tops[0] == 124 and close_tops[-1] == 77 and close_tops == sorted(close_tops, reverse=True) and len(set(close_tops)) == 3, sorted(set(close_tops))
assert same(close[-1], close_now)
# something above the frame changes by itself all the while (a little wheel that turns while an answer is being
# written): it is another in the picture of the screen, in the window's own picture a moment later, and when the new
# text is in. The frame is one frame there too: those few columns are not left out of it
for at, pushed in ((150, 0), (400, 0), (150, 52)):   # (beside the box, over a knob of the frame; above the box itself; and where what is above is pushed up)
    turning = [wide_was.copy(), wide_was.copy(), scene([36, 34, 20, 6], moved=pushed)]
    ImageDraw.Draw(turning[0]).rectangle((at, 30, at + 11, 41), fill=KNOB)
    ImageDraw.Draw(turning[1]).ellipse((at, 30, at + 11, 41), fill=KNOB)
    ImageDraw.Draw(turning[2]).rectangle((at + 2, 32, at + 9, 39), fill=KNOB)
    wheel = on_screen(run(fx.Change(WINDOW, turning[0], 1.0, under=lambda: turning[2], core=framed_box(2), where=lambda: framed_box(4), before=turning[1]))[1], turning[2])
    for n, picture in enumerate(wheel):
        found = [frame_top(picture, x) for x in (300, at - 1, at + 1, at + 5, at + 10, at + 12, 600)]
        assert len(set(found)) == 1, (at, pushed, n, "the frame is broken where something turns by itself", found)
        if found[0] == 98 and not pushed:   # (half-way: what was said so far has not moved, in those columns either)
            assert picture.getpixel((at + 5, 49))[:3] == TALK and picture.getpixel((at + 5, 58))[:3] == TALK, (at, n, "what is above the frame has moved where something turns by itself")
    assert same(wheel[-1], turning[2])
# what hangs from the top of the frame beside the box (the round of its corner) reaches further down than where the
# box begins. It moves with the frame's edge all the same, and whole: the corner is not cut off where the box begins
hang_was, hang_now = wide_was.copy(), scene([36, 34, 20, 6])
ImageDraw.Draw(hang_was).rectangle((124, 126, 131, 146), fill=EDGE)
ImageDraw.Draw(hang_now).rectangle((124, 74, 131, 94), fill=EDGE)
hang = on_screen(run(fx.Change(WINDOW, hang_was, 1.0, under=lambda: hang_now, core=framed_box(2), where=lambda: framed_box(4), before=hang_was))[1], hang_now)
for n, picture in enumerate(hang):
    top, px = frame_top(picture, 300), picture.load()
    assert all(is_edge(px[127, y][:3]) for y in range(top, top + 23)) and px[127, top + 26][:3] == PAPER, (n, top, "what hangs from the top of the frame is cut off")
assert same(hang[-1], hang_now)
# something above the frame that the grown frame will cover (the end of what somebody said), in columns where nothing
# else tells whether what is above was pushed up or stayed: it is treated as the rest is. Here everything stayed, so
# it stays too, and the frame grows over it; it is not pushed up on its own like a cut-out
# (The layer does not reach far above the frame here: where the thing would be had it been pushed up is out of it.)
far_was, far_now = wide_was.copy(), scene([36, 34, 20, 6])
ImageDraw.Draw(far_was).rectangle((800, 90, 860, 110), fill=KNOB)
far_was, far_now = far_was.crop((0, 60, 900, 220)), far_now.crop((0, 60, 900, 220))   # (the frame begins at row 64 of this, and at 12 in the end)
far = on_screen(run(fx.Change((100, 160, 1000, 320), far_was, 1.0, under=lambda: far_now, core=(180, 76, 780, 128), where=lambda: (180, 24, 780, 128), before=far_was))[1], far_now)
between = 0
for n, picture in enumerate(far):
    top, px = frame_top(picture, 300), picture.load()
    assert frame_top(picture, 830) == top, (n, "the frame is broken above its end", frame_top(picture, 830), top)
    if top == 38:
        between += 1
        assert px[830, 33][:3] == KNOB and px[830, 10][:3] != KNOB, (n, "what the frame is growing over was pushed up on its own")
assert between and same(far[-1], far_now)
# what was said so far goes up when the box grows, under a bar at the top of the window that stays where it is (a chat
# program does that: the end of the talk stays just above the box). That is the program's doing, all at once, and it is
# left to it: the layer shows nothing of the talk and nothing of the bar. Only the frame grows a line at a time, into
# room that is plain paper
bar_was, bar_now = scene([30, 12], ink=OLD, bar=True), scene([36, 34, 20, 6], moved=52, bar=True)
bar_shots = run(fx.Change(WINDOW, bar_was, 1.0, under=lambda: bar_now, core=framed_box(2), where=lambda: framed_box(4), before=bar_was))[1]
only_the_box(bar_shots, why="under a bar")
under_bar = on_screen(bar_shots, bar_now)
bar_tops = []
for n, picture in enumerate(under_bar):
    found = [frame_top(picture.crop((0, 20, 900, 220)), x) + 20 for x in (130, 150, 300, 600, 830, 870)]
    assert len(set(found)) == 1, (n, "the frame is not of one height across its width", found)
    bar_tops.append(found[0])
    assert same(picture.crop((0, 0, 900, 70)), bar_now.crop((0, 0, 900, 70)).convert("RGBA")), (n, "the layer shows something above the frame")
    if found[0] > 74:
        assert picture.crop((122, 72, 878, found[0] - 1)).convert("RGB").getcolors(4) == [(756 * (found[0] - 73), (250, 250, 250))], (n, found[0], "the room the frame has yet to grow into is not plain paper")
assert bar_tops[0] == 124 and sorted(set(bar_tops)) == [72, 98, 124], sorted(set(bar_tops))
assert same(under_bar[-1], bar_now)
# The last lines of the talk, just above the frame, change by themselves all the while (an answer is being written:
# words are added, dots move, a count runs), and the talk has gone up with the frame. A few columns of those lines
# cannot be told as the others can. They are the frame's all the same and are treated as the rest are: the room the
# frame has yet to grow into is plain paper all across. Not paper in one column and a piece of an old letter in the
# next. (The two pictures are a real case: a page in a browser, kept as the layer saw it.)
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
live_was, live_now = (Image.open(os.path.join(DATA, name)).convert("RGB") for name in ("live_line_was.png", "live_line_now.png"))
live = fx.Change((136, 278, 790, 440), live_was, 1.0, under=lambda: live_now, core=(62, 89, 598, 129), where=lambda: (62, 69, 598, 129), spill=3, before=live_was)
live_shots = run(live)[1]
assert (live.n, live.m, live.way) == (3, 2, "up"), (live.n, live.m, live.way)
rooms = 0
for n, picture in enumerate(on_screen(live_shots, live_now)):
    px = picture.convert("RGB").load()
    top = next(y for y in range(40, 120) if px[300, y][2] > px[300, y][0] + 60)   # (the frame's border is blue)
    if top > 64:
        rooms += 1
        room = picture.convert("RGB").crop((24, 58, 630, top - 2))
        assert room.getcolors(2) == [(room.width * room.height, (255, 255, 255))], (n, top, "a piece of the old line is left in the room the frame has yet to grow into", room.getcolors(9))
assert rooms, "the frame was never seen shorter than it is in the end"
# ... nor anything beside the frame that went up with the talk (the end of a line wider than the frame): it is not the
# frame's, and the layer leaves it alone
past_was, past_now = bar_was.copy(), bar_now.copy()
ImageDraw.Draw(past_was).rectangle((884, 150, 896, 170), fill=KNOB)
ImageDraw.Draw(past_now).rectangle((884, 98, 896, 118), fill=KNOB)
only_the_box(run(fx.Change(WINDOW, past_was, 1.0, under=lambda: past_now, core=framed_box(2), where=lambda: framed_box(4), before=past_was))[1], why="something beside the frame went up too")
# the frame casts a faint shade round itself, a little wider than it is (a few shades darker than the paper, no more).
# It is the frame's: it grows with the frame, at its two ends as well. It does not hang there at the height the frame
# will have in the end while the frame is still growing
def shaded(picture, top):
    d = ImageDraw.Draw(picture)
    for x in list(range(110, 120)) + list(range(880, 890)):
        d.line((x, top, x, 199), fill=(246, 246, 246))
    return picture


shade_was, shade_now = shaded(wide_was.copy(), 124), shaded(scene([36, 34, 20, 6]), 72)
shade_shots = run(fx.Change(WINDOW, shade_was, 1.0, under=lambda: shade_now, core=framed_box(2), where=lambda: framed_box(4), before=shade_was))[1]
only_the_box(shade_shots, why="with a shade")
shade = on_screen(shade_shots, shade_now)
for n, picture in enumerate(shade):
    top = frame_top(picture, 300)
    for x in (114, 884):
        assert picture.getpixel((x, top - 4))[:3] == (250, 250, 250) and picture.getpixel((x, top + 4))[:3] == (246, 246, 246), (n, top, x, "the shade at the end of the frame is not at the frame's height")
assert same(shade[-1], shade_now)
# something floats just above the middle of the frame (a button to go back to the end of the talk), while the talk
# behind it stays where it is. When the box grows, its program puts the button above the grown frame at once: it is not
# the layer's, and is seen there, the real one, from then on. It is seen once: where it stood before, in the room the
# frame has yet to grow into, nothing of it is left; and the talk there is where it was
def floating(picture, top):
    d = ImageDraw.Draw(picture)
    d.rectangle((440, top - 30, 460, top - 10), fill=KNOB)
    for x in (438, 461):   # (it is round: at its two ends it is only a few pixels tall)
        d.rectangle((x, top - 22, x + 1, top - 19), fill=KNOB)
    return picture


float_was, float_now = floating(wide_was.copy(), 124), floating(scene([36, 34, 20, 6]), 72)
float_shots = run(fx.Change(WINDOW, float_was, 1.0, under=lambda: float_now, core=framed_box(2), where=lambda: framed_box(4), before=float_was))[1]
only_the_box(float_shots, why="with a button floating")
afloat = on_screen(float_shots, float_now)
for n, picture in enumerate(afloat):
    top, px = frame_top(picture, 300), picture.load()
    assert frame_top(picture, 450) == top, (n, "the frame is broken under what floated above it")
    knobs = [y for y in range(0, top) if px[450, y][:3] == KNOB]
    assert knobs == list(range(42, 63)), (n, top, "the button is not seen once, where it is in the end", knobs[:3], knobs[-3:], len(knobs))
    ends = {x: [y for y in range(0, top) if px[x, y][:3] == KNOB] for x in (438, 439, 461, 462)}
    assert all(rows_there == [50, 51, 52, 53] for rows_there in ends.values()), (n, top, "an end of the button is left where it stood", ends)
    for y in (13, 22, 31):   # (lines of the talk above it, in its columns: where they were)
        assert px[450, y][:3] == TALK and px[450, y + 3][:3] != TALK, (n, top, y, "the talk above the button was moved")
    # ... and in the room the frame has yet to grow into, the talk is where it was: no line of it is carried along
    carried = [y for y in range(0, top) for x in (442, 450, 458) if px[x, y][:3] == TALK and y % 9 != 4]
    assert not carried, (n, top, "talk is carried along with the frame, in rows", sorted(set(carried)))
assert same(afloat[-1], float_now)
# a button that was not there before stands above the grown frame (the talk is no longer at its end, and its program
# says so with a button). It is the screen's, like all that is beyond the frame, and it makes the frame under it nothing
# else: the talk the frame grows over there is seen until the frame has grown over it. No blank where the button will
# stand over the frame's own room
def risen(picture):
    for x in (440, 835):   # (above the box itself, and above the end of the frame beside it)
        ImageDraw.Draw(picture).rectangle((x, 14, x + 20, 60), fill=KNOB)
    return picture


new_now = risen(scene([36, 34, 20, 6]))
new_shots = run(fx.Change(WINDOW, wide_was, 1.0, under=lambda: new_now, core=framed_box(2), where=lambda: framed_box(4), before=wide_was))[1]
only_the_box(new_shots, why="with a button that was not there before")
for n, picture in enumerate(on_screen(new_shots, new_now)):
    top = frame_top(picture, 300)
    for x in (450, 845):
        assert frame_top(picture.crop((0, 62, 900, 220)), x) + 62 == top, (n, top, x, "the frame is broken under a button that was not there before")
        if top > 74:
            assert same(picture.crop((x - 14, 72, x + 16, top - 1)), wide_was.crop((x - 14, 72, x + 16, top - 1)).convert("RGBA")), (n, top, x, "the talk the frame grows over is blanked under a button that was not there before")
assert same(on_screen(new_shots, new_now)[-1], new_now)
# a frame whose knobs stand half-way up it: while the box is as tall as it was, they are where they were (the screen
# beneath already has them where they will be in the end)
mid_was, mid_now = scene([30, 12], ink=OLD, middle=True), scene([36, 34, 20, 6], middle=True)
mid = on_screen(run(fx.Change(WINDOW, mid_was, 1.0, under=lambda: mid_now, core=framed_box(2), where=lambda: framed_box(4), before=mid_was))[1], mid_now)
for n, picture in enumerate(mid):
    if frame_top(picture, 300) == 124:
        assert picture.getpixel((150, 166))[:3] == KNOB and picture.getpixel((150, 130))[:3] != KNOB, (n, "a knob is not where it was while the box is as tall as it was")
assert same(mid[-1], mid_now)
# something else lies over the window beside the box (a note of ours in the corner of the screen): there the layer lets
# the screen through, whatever is on it
noted = wide_was.copy()
ImageDraw.Draw(noted).rectangle((820, 150, 899, 219), fill=(40, 40, 60))
over = fx.Change(WINDOW, noted, 1.0, under=lambda: wide_now, core=framed_box(2), where=lambda: framed_box(4), before=wide_was)
assert all(im.getpixel((860, y))[3] == 0 for im in run(over)[1] for y in (100, 160, 210)), "the layer lies over what lies over the window"
# what a real box has in it besides: the caret after the last letter (a thin stroke, taller than the letters), a line
# with no tall letters (it begins lower than its neighbours), an empty line. The lines are found all the same
real_box = lines_image([38, 36, 0, 20])                                    # (the third line is empty)
d = ImageDraw.Draw(real_box)
d.rectangle((20, 12 + 26, 600 - 20, 12 + 26 + 4), fill=PAPER)              # the second line has no tall letters: its bars begin 5 lower
d.line((20 + 14 * 20 + 2, 12 + 78 - 5, 20 + 14 * 20 + 2, 28 + 78 + 4), fill=INK)   # the caret, after the last letter of the last line
real_now = page(real_box, 28, up=52)
real = fx.Change((100, 120, 700, 310), was, 1.0, under=lambda: real_now, core=(0, 80, 600, 150), where=lambda: (0, 28, 600, 150))
real_seen = on_screen(run(real)[1], real_now)
assert (real.n, real.m, real.way) == (4, 2, "up") and abs(real.pitch - 26) < 0.01, (real.n, real.m, real.way, real.pitch)
real_tops = [box_top(picture) for picture in real_seen]
assert real_tops[0] == 80 and sorted(set(real_tops)) == [28, 54, 80] and real_tops == sorted(real_tops, reverse=True), sorted(set(real_tops))
assert same(real_seen[0].crop((0, 80, 600, 90)), was.crop((0, 80, 600, 90)).convert("RGBA"))
# ... and the caret is not seen standing at the end of a line that has not been typed yet
last_line_begins = real_tops.index(28)
assert what(real_seen[last_line_begins], 20 + 14 * 20 + 2, 28 + 78 + 8) == "paper", "the caret shows before the typing has got to it"
# ... nor its tip, which reaches out of its line: not under the last line the box has so far, while it is still growing
for n, picture in enumerate(real_seen):
    if real_tops[n] > 28 or typed(picture, 28 + 12 + 78, 20) < 19:
        there = [what(picture, 20 + 14 * 20 + 2, 28 + 78 + y) for y in (30, 31, 32)]
        assert there == ["paper"] * 3, (n, real_tops[n], "the tip of the caret shows under the text", there)
# where the layer is not needed it holds nothing back: below the box while it grows upwards (the screen itself is seen there)
real_shots = run(fx.Change((100, 120, 700, 310), was, 1.0, under=lambda: real_now, core=(0, 80, 600, 150), where=lambda: (0, 28, 600, 150)))[1]
assert all(im.getpixel((300, 170))[3] == 0 for im in real_shots[1:]), "the layer holds back what is below the box"
# a program takes a moment to draw the new text (and its box to grow): looked at too soon, the screen still shows the
# old. The typing waits for the screen to have changed and to have settled, and goes by that
looks = []


def drawn_late():
    looks.append(1)
    return was if len(looks) < 4 else is_now


late = on_screen(run(fx.Change((100, 120, 700, 310), was, 1.0, under=drawn_late, core=(0, 80, 600, 150), where=lambda: (0, 28, 600, 150)))[1], is_now)
assert len(looks) >= 6 and sorted({box_top(picture) for picture in late}) == [28, 54, 80], (len(looks), sorted({box_top(picture) for picture in late}))
# something small in the window goes on changing by itself all the while (a wheel that turns while an answer is being
# written): the typing does not wait for that to stand still, which it never does
turns = []


def wheel_turning():
    turns.append(1)
    im = is_now.copy()
    ImageDraw.Draw(im).rectangle((10 + 3 * (len(turns) % 4), 4, 21 + 3 * (len(turns) % 4), 15), fill=(60, 60, 70))
    return im


restless = run(fx.Change((100, 120, 700, 310), was, 1.0, under=wheel_turning, core=(0, 80, 600, 150), where=lambda: (0, 28, 600, 150)))[1]
assert len(turns) <= 5 and len(restless) > 20, len(turns)
# told where the box is (not left to ask), it goes by that
told = fx.Change((100, 120, 700, 310), was, 1.0, under=lambda: is_now, core=(0, 80, 600, 150))
glass = Glass(told)
assert glass.frame(told.start + 0.01)
told.go(0, where=(0, 28, 600, 150))
assert glass.frame(told.go_at) and glass.frame(told.go_at + 0.02)
assert told.n == 4 and told.m == 2 and told.way == "up", (told.n, told.m, told.way)
# not told and not able to ask, it takes the box to be where it was: the typing is laid out in that
blind = fx.Change((100, 120, 700, 310), was, 1.0, under=lambda: is_now, core=(0, 80, 600, 150))
blind_shots = run(blind)[1]
assert blind.way is None and len(blind_shots) > 20
# a box that has grown in some other way (not by whole lines, or at both ends): it is taken as it now is, empty, with
# the old text where it stood, and the lines come out from the top
odd = fx.Change((100, 120, 700, 310), was, 1.0, under=lambda: is_now, core=(0, 80, 600, 150), where=lambda: (0, 28, 600, 150))
odd.core = (0, 67, 600, 150)   # (as if it had been 13 pixels taller than two lines)
odd_seen = on_screen(run(odd)[1], is_now)
assert odd.way is None and box_top(odd_seen[0]) == 28 and typed(odd_seen[-1], 40, 38) == 38
# setting off may take a while (the screen is read, the box looked at): the typing is played in full all the same
slow = run(fx.Change(BOX, old, 1.0, under=lambda: (time.sleep(0.4), new)[1]))[1]
steps = sorted({whole_from(im, old) for im in slow})
assert len(steps) >= 12 and steps[0] < 120 and steps[-1] >= end_of(20), (len(steps), steps[:3], steps[-3:])
# how much room a box may need: none when the new text is no longer than the old, a few lines when it is much longer
assert fx._room(old_box, "中" * 40, "short", 1.0) == 0 and fx._room(old_box, "", "x" * 400, 1.0) == 0
room = fx._room(old_box, "中" * 40, "word " * 80, 1.0)
assert 2 * 26 <= room <= 420, room
# A text that takes more lines than the box ever shows: the box grows as far as it goes and then scrolls. What it shows
# in the end is the end of the text, its first lines are out of sight above. The typing is of the text all the same,
# from its first line, as anybody would type it: the box grows a line at a time until it is as tall as it gets, and
# from then on each new line comes in at the bottom while what is above it goes up a line and the first goes out of
# sight. (The layer is given the box as it is with its text sent to the top, and each view further down to the end.)
LONG = [38, 36, 34, 32, 30, 28, 26, 24, 9]     # the letters in each line of the text: no two lines are alike


def scrolled(counts, seen, down, more=0):
    """A box that shows `seen` lines of a text of len(counts) lines, `down` rows from its top: as lines_image (26 rows
    to a line, its border round it), the text moving within rows 6 .. height - 6 of it. more: rows of room under
    the last line of the text, more than a line has."""
    text = Image.new("RGB", (596, 26 * len(counts) + 6 + more), PAPER)
    d = ImageDraw.Draw(text)
    for row, chars in enumerate(counts):
        for n in range(chars):
            d.rectangle((18 + 14 * n, 6 + 26 * row, 25 + 14 * n, 22 + 26 * row), fill=INK)
    im = Image.new("RGB", (600, 18 + 26 * seen), PAPER)
    ImageDraw.Draw(im).rectangle((0, 0, 599, im.height - 1), outline=EDGE, width=2)
    im.paste(text.crop((0, down, 596, down + 26 * seen + 6)), (2, 6))
    return im


def slots(picture, top):
    """How many letters of the new text there are in each of the box's four lines, from the left."""
    return [typed(picture, top + 12 + 26 * j, 40) for j in range(4)]


assert same(scrolled(LONG[:4], 4, 0), lines_image(LONG[:4]))     # (at its top, such a box is like any other)
views = [page(scrolled(LONG, 4, down), 28, up=52) for down in (0, 80, 130)]
long_layer = fx.Change((100, 120, 700, 310), was, 1.0, under=lambda: views[-1], core=(0, 80, 600, 150), where=lambda: (0, 28, 600, 150))
long_shots = run(long_layer, pages=[(0, views[0]), (80, views[1]), (130, views[2])])[1]
assert (long_layer.m, long_layer.n, long_layer.total, long_layer.way) == (2, 4, 9, "up"), (long_layer.m, long_layer.n, long_layer.total, long_layer.way)
long_seen = on_screen(long_shots, views[-1])
long_tops = [box_top(picture) for picture in long_seen]
assert long_tops == sorted(long_tops, reverse=True) and sorted(set(long_tops)) == [28, 54, 80], sorted(set(long_tops))   # it grows a line at a time, as ever
# the first line typed is the first line of the text, where the old text began: not a line from the middle of it
assert max(typed(picture, 92, 40) for n, picture in enumerate(long_seen) if long_tops[n] == 80) == LONG[0], "the typing does not begin with the first line of the text"
line_now = []
for n, picture in enumerate(long_seen):
    if long_tops[n] == 28:       # as tall as it gets: its four lines are four of the text's that follow one another,
        out = slots(picture, 28)  # ... all out but the last of them, which is being typed
        at = next((s for s in range(4, 10) if out[:3] == LONG[s - 4:s - 1] and out[3] <= LONG[s - 1]), None)
        assert at is not None, (n, out, "what the box shows is not four lines of the text that follow one another")
        line_now.append(at)
        # nothing but the box is held back: its frame is as it is in the end, and what is round it is the screen itself
        assert long_shots[n].getchannel("A").crop((0, 0, 600, 25)).getbbox() is None and long_shots[n].getchannel("A").crop((0, 153, 600, 190)).getbbox() is None, (n, "the layer holds back something outside the box")
assert line_now == sorted(line_now) and sorted(set(line_now)) == [4, 5, 6, 7, 8, 9], sorted(set(line_now))   # every line in its turn, to the last
assert same(long_seen[-1].crop((0, 0, 600, 112)), views[-1].crop((0, 0, 600, 112)))                         # in the end: the screen as it is
assert all(not lit(im, y=10) and not lit(im, y=186) for im in long_shots)
assert fx.Change.LONGEST + 3 * fx.Change.MORE < len(long_shots) / 60 <= min(fx.Change.MOST, fx.Change.LONGEST + 8 * fx.Change.MORE) + 0.02, len(long_shots)
# the same in a box that was as tall as it gets before (its old text was more than it shows too): it does not grow, the
# typing goes over what is seen of the old text from the box's first line, and then the text goes up line by line
old_full = page(lines_image([30, 30, 30, 12], ink=OLD), 28, up=52)
full_layer = fx.Change((100, 120, 700, 310), old_full, 1.0, under=lambda: views[-1], core=(0, 28, 600, 150), where=lambda: (0, 28, 600, 150))
full_seen = on_screen(run(full_layer, pages=[(0, views[0]), (80, views[1]), (130, views[2])])[1], views[-1])
assert (full_layer.m, full_layer.n, full_layer.total, full_layer.way) == (4, 4, 9, None), (full_layer.m, full_layer.n, full_layer.total, full_layer.way)
assert all(box_top(picture) == 28 for picture in full_seen)
first_out = next(slots(picture, 28) for picture in full_seen if slots(picture, 28)[1] > 0)
assert first_out[0] == LONG[0], (first_out, "the typing does not begin with the first line of the text")
assert what(full_seen[4], 23 + 14 * 20, 28 + 12 + 26 + 8) == "old", "the old text ahead of the typing is gone too soon"
full_now = [next((s for s in range(5, 10) if out[:3] == LONG[s - 4:s - 1] and out[3] <= LONG[s - 1]), None) for out in (slots(picture, 28) for picture in full_seen)]
assert sorted(set(s for s in full_now if s)) == [5, 6, 7, 8, 9] and [s for s in full_now if s] == sorted(s for s in full_now if s), full_now
assert same(full_seen[-1].crop((0, 0, 600, 112)), views[-1].crop((0, 0, 600, 112)))
# the end of the text need not stand where a line stood at the start (there is room under its last line): the views
# are put together by what they show, wherever they were said to be
roomy_views = [page(scrolled(LONG, 4, down, more=5), 28, up=52) for down in (0, 80, 135)]
roomy = fx.Change((100, 120, 700, 310), was, 1.0, under=lambda: roomy_views[-1], core=(0, 80, 600, 150), where=lambda: (0, 28, 600, 150))
roomy_seen = on_screen(run(roomy, pages=[(0, roomy_views[0]), (78, roomy_views[1]), (137, roomy_views[2])])[1], roomy_views[-1])
assert (roomy.m, roomy.n, roomy.total) == (2, 4, 9) and roomy.hidden == 135, (roomy.m, roomy.n, roomy.total, roomy.hidden)
assert same(roomy_seen[-1].crop((0, 0, 600, 107)), roomy_views[-1].crop((0, 0, 600, 107)))
# (every view may show whole lines only, with nothing cut at its edges: the box is as many lines tall as it shows, all
# the same, and as many as it was before)
whole_views = [page(scrolled(LONG, 4, down), 28, up=52) for down in (0, 78, 130)]
whole_lines = fx.Change((100, 120, 700, 310), was, 1.0, under=lambda: whole_views[-1], core=(0, 80, 600, 150), where=lambda: (0, 28, 600, 150))
whole_seen = on_screen(run(whole_lines, pages=[(0, whole_views[0]), (78, whole_views[1]), (130, whole_views[2])])[1], whole_views[-1])
assert (whole_lines.m, whole_lines.n, whole_lines.total, whole_lines.way) == (2, 4, 9, "up"), (whole_lines.m, whole_lines.n, whole_lines.total, whole_lines.way)
assert box_top(whole_seen[0]) == 80 and same(whole_seen[-1].crop((0, 0, 600, 112)), whole_views[-1].crop((0, 0, 600, 112)))
# ... also in a box that has its bar in itself (one in a page), while the lines of a long text come in at its bottom:
# the bar's columns are left to the program all the while, its knob wherever the program has it
def with_knob(view, knob):
    im = view.copy()
    ImageDraw.Draw(im).rectangle((584, 34, 597, 145), fill=(241, 241, 241))
    ImageDraw.Draw(im).rectangle((588, knob, 593, knob + 30), fill=(193, 193, 193))
    return im


knob_views = [with_knob(view, knob) for view, knob in zip(views, (36, 70, 112))]
knobbed = fx.Change((100, 120, 700, 310), was, 1.0, under=lambda: knob_views[-1], core=(0, 80, 600, 150), where=lambda: (0, 28, 600, 150))
knob_shots = run(knobbed, pages=[(0, knob_views[0]), (80, knob_views[1]), (130, knob_views[2])])[1]
assert (knobbed.m, knobbed.n, knobbed.total, knobbed.way) == (2, 4, 9, "up"), (knobbed.m, knobbed.n, knobbed.total, knobbed.way)
knob_seen, at_full = on_screen(knob_shots, knob_views[-1]), 0
for n, picture in enumerate(knob_seen):
    if box_top(picture) > 28:    # still growing: no bar yet
        strip = picture.convert("RGB").crop((584, box_top(picture) + 2, 598, 148))
        assert strip.getcolors(2) == [(strip.width * strip.height, PAPER)], (n, "the bar is in a box that is still growing", strip.getcolors(6))
    else:                        # as tall as it gets: the program's own bar, nothing of the layer over it
        at_full += 1
        assert knob_shots[n].getchannel("A").crop((584, 30, 598, 148)).getbbox() is None, (n, "the layer lies over the bar while the text goes up")
assert at_full > 40, at_full
# A chat program's box stands in a frame, and the bar its text is scrolled by stands beside the box in that frame, not
# in the box. It is told by the views (its knob is somewhere else in each), and is not there while the frame is still
# growing either: only when the box is as tall as it gets
def scene_view(down, knob):
    """The window of `scene`, its frame with room for four lines: the box shows the text LONG `down` rows from its
    top, and beside the box stands a bar to scroll by, its knob beginning at row `knob`."""
    im = scene([0, 0, 0, 0])
    text = Image.new("RGB", (600, 26 * len(LONG)), PAPER)
    d = ImageDraw.Draw(text)
    for row, chars in enumerate(LONG):
        for n in range(chars):
            d.rectangle((14 * n, 5 + 26 * row, 7 + 14 * n, 21 + 26 * row), fill=INK)
    im.paste(text.crop((0, down, 600, down + 104)), (180, 84))
    ImageDraw.Draw(im).rectangle((786, knob, 790, knob + 29), fill=(190, 190, 190))
    return im


side_was, side_views = scene([30, 12], ink=OLD), [scene_view(0, 88), scene_view(78, 120), scene_view(130, 156)]
side = fx.Change(WINDOW, side_was, 1.0, under=lambda: side_views[-1], core=framed_box(2), where=lambda: framed_box(4), before=side_was)
side_seen = on_screen(run(side, pages=[(0, side_views[0]), (78, side_views[1]), (130, side_views[2])])[1], side_views[-1])
assert (side.m, side.n, side.total, side.way) == (2, 4, 9, "up"), (side.m, side.n, side.total, side.way)
side_tops = [frame_top(picture, 300) for picture in side_seen]
assert side_tops == sorted(side_tops, reverse=True) and sorted(set(side_tops)) == [72, 98, 124], sorted(set(side_tops))
for n, picture in enumerate(side_seen):
    if side_tops[n] > 72:
        strip = picture.convert("RGB").crop((784, side_tops[n] + 2, 794, 198))
        assert strip.getcolors(2) == [(strip.width * strip.height, PAPER)], (n, side_tops[n], "the bar stands beside a box that is still growing", strip.getcolors(6))
    else:   # as tall as it gets: the bar is the program's own, where the program has its knob
        assert picture.convert("RGB").getpixel((788, 170)) == (190, 190, 190) and picture.convert("RGB").getpixel((788, 100)) == PAPER, (n, "the bar is not as the program draws it")
assert same(side_seen[-1].crop((0, 0, 900, 160)), side_views[-1].crop((0, 0, 900, 160)))
# views that cannot be put together (one is missing between two of them: nothing is in both) are not guessed at. The
# typing is then of what the box shows in the end, as it is for a box that cannot be asked for more
apart = fx.Change((100, 120, 700, 310), was, 1.0, under=lambda: views[-1], core=(0, 80, 600, 150), where=lambda: (0, 28, 600, 150))
apart_seen = on_screen(run(apart, pages=[(0, views[0]), (130, views[2])])[1], views[-1])
assert (apart.m, apart.n, apart.total) == (2, 4, 4), (apart.m, apart.n, apart.total)
assert max(typed(picture, 92, 40) for picture in apart_seen if box_top(picture) == 80) == LONG[5]
assert same(apart_seen[-1].crop((0, 0, 600, 112)), views[-1].crop((0, 0, 600, 112)))
print("5c OK a text that takes more lines is typed in from where the old text begins, and the box grows a line each time the typing gets to the end of one; one that takes more lines than the box shows goes up line by line from then on")

# ---------- 6) one conversion: what is laid over the box, and when ----------
story = []


class Fake:
    def __init__(self, box, picture, scale, core=None, where=None, under=None, spill=None, before=None):
        self.box, self.size, self.scale, self.go_at, self.core, self.under = box, picture.size, scale, None, core, under
        self.spill, self.before = spill, before

    def up(self):
        story.append(self.name + " up")
        return True

    def landed(self, where=None):   # (the new text is in: said before the layer is told to go)
        self.said_landed = where
        self.shown_early = threading.Event()
        self.shown_early.set()

    def go(self, after=0.0, where=None, pages=None):
        if self.go_at is None:
            self.go_at, self.told, self.pages = after, where, pages
            story.append(self.name + " goes")

    def _beneath(self):
        return self.under()

    def close(self):
        story.append(self.name + " off")


fx.Cover, fx.Change = type("Cover", (Fake,), {"name": "cover"}), type("Change", (Fake,), {"name": "change"})
fx.grab = lambda box: Image.new("RGB", (box[2] - box[0], box[3] - box[1]), PAPER)
fx.window_frame = lambda window: None   # (no window is asked how wide it is, until further down)
look = fx.Look(Box(BOX), 1.25)
OVER = (100, 196, 700, 264)        # what is covered: the box, and a little more above and below (4 pixels at this scaling)
look.taking()                      # the program is about to select everything in the box
assert story == ["cover up"] and (look.cover.box, look.cover.size, look.cover.scale) == (OVER, (600, 68), 1.25), (look.cover.box, look.cover.size)
look.taken()                       # the text is taken, the selection gone again
look.replacing()                   # the result is about to go in
assert story == ["cover up", "cover goes", "change up"] and look.change.box == OVER, look.change.box
assert look.change.core == (0, 4, 600, 64) and look.change.spill == 4, (look.change.core, look.change.spill)   # (where in that the box itself is)
look.replaced()                    # it is in
assert look.change.told == (0, 4, 600, 64), look.change.told   # the layer is told where the box is now: it cannot ask later, the conversion is over by then
assert look.change.said_landed == (0, 4, 600, 64)             # ... and that the new text is in, before it is told to go
# what is beneath the layer is asked of the box's own window, not looked for on the screen: there the layer itself is seen
asked = []
fx.window_part = lambda window, box: asked.append((window, box)) or Image.new("RGB", (box[2] - box[0], box[3] - box[1]), PAPER)
assert look.change.under().size == (600, 68) and asked == [(fx.user32.GetForegroundWindow(), OVER)], asked
look.over()
assert story == ["cover up", "cover goes", "change up", "change goes"], story
del story[:]
# a result that will take more lines than the box has: the room it may grow into, above and below, is covered with it
fx.grab = lambda box: lines_image([34, 12]).resize((box[2] - box[0], box[3] - box[1]))
look = fx.Look(Box(BOX), 1.0)
look.replacing("中" * 40, "word " * 80)
grew = BOX[1] - look.change.box[1]
assert grew >= 40 and look.change.box == (BOX[0], BOX[1] - grew, BOX[2], BOX[3] + grew) and look.change.core == (0, grew, 600, grew + 60), (look.change.box, look.change.core)
look.replacing("中" * 40, "short")  # ... and none when it will not: only the little above and below that is always covered
assert look.change.box == WITH and look.change.core == (0, 3, 600, 63), (look.change.box, look.change.core)
# a box that will grow, in a window: the layer is the box's and nothing else's. With nothing round the box that shows a
# frame, that is the box and the room it may grow into, above and below it (and what the window shows there now is kept
# as well, the way the window itself draws it)
fx.window_frame = lambda window: (38, 8, 902, 702)   # (the window's own edge, 2 pixels of it, is never covered: Windows draws that)
fx.window_part = lambda window, box: Image.new("RGB", (box[2] - box[0], box[3] - box[1]), (1, 2, 3))
look.replacing("中" * 40, "word " * 80)
assert look.change.box == (BOX[0], BOX[1] - grew, BOX[2], BOX[3] + grew) and look.change.core == (0, grew, 600, grew + 60), (look.change.box, look.change.core)
assert look.change.before.size == look.change.size and look.change.before.getpixel((0, 0)) == (1, 2, 3)
fx.window_frame = lambda window: (38, 150, 902, 300)  # ... and nothing outside the window: the box cannot grow out of it
look.replacing("中" * 40, "word " * 80)
assert look.change.box == (100, 152, 700, 298) and look.change.core == (0, 48, 600, 108), (look.change.box, look.change.core)
# the box stands in a frame wider than itself (buttons at either end of it): the frame is what is seen as the box, and
# it grows with the box. The layer is as wide as that frame and the faint shade it casts, and no wider
fx.window_frame = lambda window: (38, 8, 902, 702)
inside_window = Image.new("RGB", (860, 690), (250, 250, 250))                      # (what the window shows: all of it from (40, 10) of the screen)
ImageDraw.Draw(inside_window).rectangle((20, 178, 719, 265), fill=PAPER, outline=EDGE, width=2)   # the frame, round where the box is
fx.window_part = lambda window, box: inside_window.crop((box[0] - 40, box[1] - 10, box[2] - 40, box[3] - 10))
look.replacing("中" * 40, "word " * 80)
top = max(10, 175 - grew)   # (16 pixels of shade round the frame, and the room it may grow into: as far as the window goes)
assert look.change.box == (44, top, 776, 289 + grew) and look.change.core == (56, 200 - top, 656, 260 - top), (look.change.box, look.change.core, grew)
assert look.change.before.size == look.change.size and look.change.before.getpixel((20, 188 - top)) == EDGE, "what the window showed there before is not kept"
# ... the same when everything in the box is selected as the result goes in (the user selected it, or took a conversion
# back and converts again): the layer is as wide as the frame all the same, not a strip down the middle of it
whole_window = inside_window.copy()
select_all_of(inside_window, [42, 42], 60, 194)
look.replacing("中" * 40, "word " * 80)
assert look.change.box == (44, top, 776, 289 + grew) and look.change.core == (56, 200 - top, 656, 260 - top), (look.change.box, look.change.core, grew)
inside_window.paste(whole_window)
fx.window_part = lambda window, box: Image.new("RGB", (box[2] - box[0], box[3] - box[1]), (1, 2, 3))
look.replacing("中" * 40, "short")  # (one that will not grow: the box alone, as ever)
assert look.change.box == WITH and look.change.before is None, look.change.box
fx.window_frame = lambda window: None
# the result is in, and the box now scrolls: it says it is as tall as all its text. The layer is told where it is seen
look = fx.Look(Box(BOX, [(100.0, 200.0, 400.0, 260.0)]), 1.0)
look.replacing()
look.session.rect, look.session.lines = (100.0, 20.0, 700.0, 262.0), [(100.0, 180.0, 690.0, 200.0), (100.0, 198.0, 650.0, 222.0), (100.0, 218.0, 400.0, 242.0), (100.0, 238.0, 300.0, 262.0)]
fx.window_part = lambda window, box: beyond(True)(box)
look.replaced()
assert look.change.told == (0, 180 - look.change.box[1], 600, 262 - look.change.box[1]), (look.change.told, look.change.box)
# ... also when it is a single line that is out of sight: the box had no room above its lines before, so it has none now
look = fx.Look(Box(BOX, [(100.0, 200.0, 400.0, 258.0)]), 1.0)
look.replacing()
look.session.rect, look.session.lines = (100.0, 158.0, 700.0, 262.0), [(100.0, 180.0, 690.0, 200.0), (100.0, 198.0, 650.0, 222.0), (100.0, 218.0, 400.0, 242.0), (100.0, 238.0, 300.0, 260.0)]
fx.window_part = lambda window, box: beyond(False)(box)
look.replaced()
assert look.change.told == (0, 180 - look.change.box[1], 600, 262 - look.change.box[1]), (look.change.told, look.change.box)
assert look.change.pages is None
look.over()


# A box that says how its text is scrolled, when all it holds was replaced and the result is more than it shows: so
# that the typing can be of all the text from its first line, the box is sent to the top of its text beneath the
# layer, then down a view at a time, each is looked at and handed to the layer, and the box is sent back to where it
# was. Nothing of that is seen: the layer lies over the box all the while.
class Scrolls(Box):
    def __init__(self, rect, lines, at, share):
        super().__init__(rect, lines)
        self.at, self.share, self.asked, self.sent, self.stuck = at, share, [], [], False

    def box_scroll(self, within=None):
        self.asked.append(within)
        return None if self.share is None else (self.at, self.share)

    def box_scroll_to(self, percent):
        self.sent.append(round(percent, 2))
        if not self.stuck:
            self.at = percent
        return True


def scrolled_to(session):
    """What a window shows of such a box: something that is another wherever its text has been sent."""
    def part(window, box):
        im = Image.new("RGB", (box[2] - box[0], box[3] - box[1]), PAPER)
        ImageDraw.Draw(im).rectangle((0, 190 - box[1], 599, 250 - box[1]), fill=(round(session.at), 40, 40))
        return im
    return part


def long_result(at=100.0, share=100 * 82 / 242, everything=True):
    """One conversion whose result is more than the box shows: the box is 82 rows tall and its text 242, sent `at`
    percent of the way down."""
    session = Scrolls(BOX, [(100.0, 200.0, 400.0, 258.0)], at, share)
    look = fx.Look(session, 1.0)
    look.replacing("中" * 40, "word " * 200, everything=everything)
    session.rect, session.lines = (100.0, 20.0, 700.0, 262.0), [(100.0, 180.0, 690.0, 200.0), (100.0, 198.0, 650.0, 222.0), (100.0, 218.0, 400.0, 242.0), (100.0, 238.0, 300.0, 260.0)]
    fx.window_part = scrolled_to(session)
    look.replaced()
    return look, session


look, session = long_result()
# (asked only of what is about as big as the box is seen to be: never of a page the box stands in)
assert session.asked == [(76, 156, 724, 286)], session.asked
# 160 rows of the text are out of sight above the 82 that are seen: looked at from the top, each view with a good part
# of the one before in it, and then back to where it was
assert session.sent == [0.0, 36.25, 72.5, 100.0] and session.at == 100.0, session.sent
assert [round(down) for down, _ in look.change.pages] == [0, 58, 116, 160], [down for down, _ in look.change.pages]
assert [picture.getpixel((300, 200 - look.change.box[1]))[0] for _, picture in look.change.pages] == [0, 36, 72, 100]   # (each as the box showed it there)
assert all(picture.size == look.change.size for _, picture in look.change.pages) and look.change.told == (0, 180 - look.change.box[1], 600, 262 - look.change.box[1])
look.over()
# not when a part of the text was replaced (what is above it is not new, and is not typed), nor when the box does not
# say how it scrolls, nor when nothing of its text is out of sight: the box is left alone
for look, session in (long_result(everything=False), long_result(share=None), long_result(at=0.0), long_result(share=100.0)):
    assert session.sent == [] and look.change.pages is None and look.change.go_at is not None, (session.sent, look.change.pages)
    look.over()
# nor when it is more than a few views of it: such a text is typed as what the box shows of it in the end
look, session = long_result(share=100 * 82 / 900)
assert session.sent == [] and look.change.pages is None, session.sent
look.over()
# a box that says it scrolls and then does not: nothing is made of it, and it is sent back all the same
session = Scrolls(BOX, [(100.0, 200.0, 400.0, 258.0)], 100.0, 100 * 82 / 242)
session.stuck = True
look = fx.Look(session, 1.0)
look.replacing("中" * 40, "word " * 200, everything=True)
session.rect, session.lines = (100.0, 20.0, 700.0, 262.0), [(100.0, 180.0, 690.0, 200.0), (100.0, 238.0, 300.0, 260.0)]
fx.window_part = scrolled_to(session)
look.replaced()
assert session.sent == [0.0, 100.0] and look.change.pages is None and look.change.go_at is not None, session.sent
look.over()
fx.grab = lambda box: Image.new("RGB", (box[2] - box[0], box[3] - box[1]), PAPER)
del story[:]
look = fx.Look(Box(BOX), 1.0)      # it ended while the picture still hid the selecting: the picture goes all the same
look.taking()
look.over()
assert story == ["cover up", "cover goes"], story
del story[:]
look = fx.Look(Box(BOX), 1.0)      # the text did not go in: the box looks as it does in the picture, which is simply taken off
look.replacing()
look.over()
assert story == ["change up", "change off"], story
del story[:]
for where in (Box(), Box(PAGE)):   # a box that does not say where it is, or is as big as a page: converted without any of this
    look = fx.Look(where, 1.0)
    look.taking(), look.taken(), look.replacing(), look.replaced(), look.over()
    assert story == [] and look.cover is None and look.change is None


def unreadable(box):
    raise OSError("the screen cannot be read")


fx.grab = unreadable               # nothing here may stop a conversion
look = fx.Look(Box(BOX), 1.0)
look.taking(), look.taken(), look.replacing(), look.replaced(), look.over()
assert story == [] and look.cover is None and look.change is None
print("6 OK over one conversion: the box is covered while its text is taken, the old text is held while the new goes in, and nothing is left lying there however it ends")

# ---------- 7) another window in front of the box: nothing is laid over it ----------
# A picture of the box taken while another window lies in front of it holds that window (a look at the screen shows
# it), and laid over the box it went on showing it after the window had gone: the little preview of a program that
# comes up while the mouse rests on it in the taskbar stood in the box, as it was, until the converted text had been
# typed past it. Whatever is laid over the box shows what the screen showed there when it was laid: with another
# window in front of the box nothing is laid, and the text goes in as it does where nothing can be laid
import types
import rise
import rise_fx

PREVIEW = (300, 150, 640, 420)   # where the other window is


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def screen(box):   # a look at the screen there shows that window, in front of the box (with its two lines of text)
    im = lines_image([34, 12]).resize((box[2] - box[0], box[3] - box[1]))
    ImageDraw.Draw(im).rectangle((PREVIEW[0] - box[0], PREVIEW[1] - box[1], PREVIEW[2] - box[0] - 1, PREVIEW[3] - box[1] - 1), fill=(40, 90, 160))
    return im


class Typed(Box):   # a box that also says what it holds and where its lines are, for the typing (rise.py)
    def box_state(self):
        return "中" * 20, self.lines, self.rect


fx.grab = screen
fx.window_part = lambda window, box: Image.new("RGB", (box[2] - box[0], box[3] - box[1]), PAPER)   # (the window as it draws itself)
fx.window_frame = lambda window: (38, 8, 902, 702)
fx.in_front = lambda window, box, own=None: 4242 if overlaps(box, PREVIEW) else None
LINES = [(108.0, 214.0, 400.0, 234.0)]
del story[:]
look = fx.Look(Typed(BOX, LINES), 1.0)
look.taking()                      # the text is taken: no picture of the box hides the selecting
look.taken()
look.waiting(ib.focus_place())     # the answer is awaited: no light over the text
assert look.cover is None and look.light is None and story == [], (story, look.light)
job = types.SimpleNamespace(marks=[], lines=[], new="", left=None)
assert look.rising(job) is None and look.veil is None   # the answer goes in: no veil over the text, and it goes in the usual way
look.replacing("中" * 20, "short")
assert look.change is None and story == [], story        # ... with nothing laid over the box either
look.over()
assert story == [], story
# where the other window is beside the box and not in front of it, all is as it always is
PREVIEW = (800, 150, 1000, 420)
look = fx.Look(Typed(BOX, LINES), 1.0)
look.taking()
look.taken()
assert story == ["cover up", "cover goes"] and look.cover.box == WITH, story
veil = look.rising(job)
assert veil is not None and veil.area[1] < BOX[1] and veil.area[3] > BOX[3], veil   # (over the box's text and the room it may grow into)
veil.end("unfit")
look.replacing("中" * 20, "short")
assert story[-1] == "change up" and look.change.box == WITH, story
look.over()
# the other window is in the room above the box, which the box grows into when the result has more lines than it
# has room for. The veil shows nothing of what was there (only the box's lines, as they were), and is laid; the
# picture laid over the box as the result goes in all at once holds that room as well: it is not laid then
PREVIEW = (300, 60, 640, 170)
del story[:]
look = fx.Look(Typed(BOX, LINES), 1.0)
veil = look.rising(job)
assert veil is not None and overlaps(veil.area, PREVIEW), veil.area
veil.end("unfit")
look.replacing("中" * 40, "short")                       # (a result that fits: only the box is covered, and the window is not in front of that)
assert story == ["change up"] and look.change.box == WITH, story
look.over()
del story[:]
look = fx.Look(Typed(BOX, LINES), 1.0)
look.replacing("中" * 40, "word " * 80)                   # (one that grows the box)
assert look.change is None and story == [], (story, look.change and look.change.box)
# the taskbar lies in front of every window, right below a window that fills the screen. A box at the bottom of such a
# window is covered with a few pixels more below it than it has (see spill): they are the taskbar's, and that is not
# in front of the box. Only what lies in front of the box's window, within that window, counts
PREVIEW = (0, 702, 1920, 750)
look = fx.Look(Typed((100.0, 640.0, 700.0, 700.0), [(108.0, 660.0, 400.0, 680.0)]), 1.0)
look.taking()
look.taken()
assert story[-2:] == ["cover up", "cover goes"] and look.cover.box[3] > 702, (story, look.cover.box)
fx.window_frame = lambda window: None   # (a window that does not say where it is: the box and what is round it, as they are)
look = fx.Look(Typed((100.0, 640.0, 700.0, 700.0), [(108.0, 660.0, 400.0, 680.0)]), 1.0)
look.taking()
assert look.cover is None
fx.window_frame = lambda window: (38, 8, 902, 702)
del story[:]
# one of the program's own windows lies in front of the box's (the translation laid over the place a screenshot was
# taken of, which stays until the user closes it): everything is laid as it always is, but right below that window,
# from the first frame on. Laid in front of it, what is laid would draw the box (the box as its window draws it, the
# paper the typing goes over, the light on the letters) over the translation
OWN = 777


def own_in_front(window, box, own=None):
    if own is not None:
        own.append(OWN)
    return None


fx.in_front = own_in_front
look = fx.Look(Typed(BOX, LINES), 1.0)
look.taking()
assert story[-1] == "cover up" and look.cover.below == OWN, story
look.taken()
look.cover = None
look.waiting(ib.focus_place())
assert look.light is not None and look.light.below == OWN, look.light
veil = look.rising(job)
assert veil is not None and veil.below == OWN
veil.end("unfit")
look.replacing("中" * 20, "short")
assert story[-1] == "change up" and look.change.below == OWN, story
look.over()
fx.in_front = lambda window, box, own=None: None      # (with none of them there: in front of everything, as always)
look = fx.Look(Typed(BOX, LINES), 1.0)
look.taking()
assert look.cover.below is None
look.over()
del story[:]
fx.in_front = lambda window, box, own=None: (_ for _ in ()).throw(OSError("Windows does not say"))   # nothing here may stop a conversion
look = fx.Look(Typed(BOX, LINES), 1.0)
look.taking(), look.taken(), look.replacing(), look.replaced(), look.over()
assert look.rising(job) is None and look.cover is None and look.change is None and story == [], story
print("7 OK with another window in front of the box (the preview of a program in the taskbar, say) no picture of it is laid there: no picture while the text is taken, no light, no veil, no picture while the result goes in")
print("ALL OK")
