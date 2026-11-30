"""What is laid over the box while an answer is put into it bit by bit (rise.py): a veil over the part of the box's
text that the typing which is shown has not got to yet.

The box itself is real all the time: its frame, its height, what is above it and beside it are the screen's own, and
so is the text that is typed so far. Only where the typing has not got to yet does the veil lie over the box's text:
there the box already holds the next word and what is left of the old text, pushed along; the veil shows the old text
as it stood on the lines there were, and plain paper on lines that have come since. It is taken away from the left as
the typing goes, thinning out over a few pixels, so that the new letters come up softly out of the old.

Where the box's lines are is asked of the box by rise.Rise (the veil reads what that has noted): when the box has
grown by a line, the veil is laid anew on the lines as they stand now. Between the box growing and that being known
a moment passes; what shows through in that moment is the word that began the new line, and the typing is taken to
have that word out at once, so that nothing is covered again that has been seen.

A text of several lines goes in line for line (rise.Lines). Then the veil lies only over the line of the text that is
being typed: the lines of the text after it are still in the box as they always were, and are the screen's own too.

Behind the place of the typing the letters that have just come out have a soft light on them that trails off, the
light a conversion put in the usual way has (convert_fx). There the layer has a picture of the new text to go by; here
the new letters are the box's own, on the screen beneath the layer. So the screen is looked at there, again and again
(Watch), and the light is laid on what is no paper: on the letters only, never a band of colour across the box."""
import ctypes
import logging
import threading
import time
from ctypes import wintypes

from PIL import Image, ImageChops

import layered
from typing_fx import LIGHT, LIGHT_ON_DARK  # the same light as on a translation being typed in
from waiting_fx import TINT                 # ... and as much of it on a letter

log = logging.getLogger("fanyi")
user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")   # (of this module's own: what is said of their calls here is said to nobody else)
user32.GetDC.restype, user32.GetDC.argtypes = wintypes.HDC, [wintypes.HWND]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
gdi32.CreateCompatibleDC.restype, gdi32.CreateCompatibleDC.argtypes = wintypes.HDC, [wintypes.HDC]
gdi32.CreateCompatibleBitmap.restype, gdi32.CreateCompatibleBitmap.argtypes = wintypes.HBITMAP, [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.restype, gdi32.SelectObject.argtypes = wintypes.HGDIOBJ, [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.BitBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]


class Eye:
    """A look at a part of the screen. eye(box) gives what is on the screen in box (left, top, right, bottom) as a
    picture. The layers made here are not in it: it shows what lies under them. It comes back only when Windows has
    put the screen's next picture together, however small the part: nothing that draws a frame may wait for it (Watch)."""

    def __init__(self):
        self.screen = user32.GetDC(None)
        self.dc = gdi32.CreateCompatibleDC(self.screen)
        self.bitmap = self.held = self.bits = self.head = None
        self.room = (0, 0)   # how big a part the bitmap has room for

    def __call__(self, box):
        w, h = int(box[2] - box[0]), int(box[3] - box[1])
        if w > self.room[0] or h > self.room[1]:
            self._let_go()
            self.room = (max(w, self.room[0]), max(h, self.room[1]))
            self.bitmap = gdi32.CreateCompatibleBitmap(self.screen, *self.room)
            self.held = gdi32.SelectObject(self.dc, self.bitmap)
            self.bits = ctypes.create_string_buffer(self.room[0] * self.room[1] * 4)
            self.head = (ctypes.c_uint32 * 10)(40, self.room[0], (-self.room[1]) & 0xFFFFFFFF, 1 | 32 << 16, 0, 0, 0, 0, 0, 0)  # top-down, 32 bits
        gdi32.BitBlt(self.dc, 0, 0, w, h, self.screen, int(box[0]), int(box[1]), 0x00CC0020)   # (a plain copy: layered windows are not in it)
        gdi32.GetDIBits(self.dc, self.bitmap, 0, h, self.bits, ctypes.byref(self.head), 0)
        return Image.frombuffer("RGB", self.room, self.bits, "raw", "BGRX", 0, 1).crop((0, 0, w, h))

    def _let_go(self):
        if self.bitmap:
            gdi32.SelectObject(self.dc, self.held)
            gdi32.DeleteObject(self.bitmap)
            self.bitmap = None

    def close(self):
        if self.dc:
            self._let_go()
            gdi32.DeleteDC(self.dc)
            user32.ReleaseDC(None, self.screen)
            self.dc = self.screen = None


class Watch:
    """The newest look at one part of the screen: taken again and again, one after the other, on a thread of its own.
    watch(box) gives what was in box (a part of the part watched) at the newest look, at once; None as long as no
    look has come back. A look at the screen takes until the screen's next refresh (13 ms on a screen of 75 refreshes
    a second, for 8 x 8 pixels as for a whole window): taken where a frame is drawn, it held the typing to every second
    refresh of the screen, and to every third while the light was on two lines.
    It looks for as long as it is wanted: until close(), or until alive() is no longer true; then it lets go of the
    eye it looks through."""

    def __init__(self, eye, part, alive):
        self.eye, self.part, self.alive = eye, tuple(int(v) for v in part), alive
        self.newest, self.on = None, True
        self.thread = threading.Thread(target=self._run, name="Watch", daemon=True)
        self.thread.start()

    def _run(self):
        try:
            while self.on and self.alive():
                began = time.perf_counter()
                self.newest = self.eye(self.part)
                if time.perf_counter() - began < 0.004:   # (a look that did not wait for the screen: not more of them than a screen shows)
                    time.sleep(0.008)
        except Exception:
            self.newest = None                            # (the typing goes on, without its light)
            log.exception("Convert (rising): the look at the screen failed")
        finally:
            self.eye.close()

    def __call__(self, box):
        look = self.newest
        if look is None:
            return None
        return look.crop((int(box[0]) - self.part[0], int(box[1]) - self.part[1], int(box[2]) - self.part[0], int(box[3]) - self.part[1]))

    def close(self):
        self.on = False


def bands(lines):
    """A band for each line of the box, from the top of the line to the top of the next (nothing shows between two
    lines), the last as tall as the one before it: [(top, bottom)], in the terms the lines are given in."""
    found = []
    for i, line in enumerate(lines):
        if i + 1 < len(lines):
            bottom = lines[i + 1][1]
        else:
            bottom = line[1] + (line[1] - lines[i - 1][1] if i else line[3] - line[1] + 1)
        found.append((line[1], bottom))
    return found


def standing(marks, shown, left):
    """(row, x, span) where the typing stands when `shown` characters of the answer are out. marks: what rise.Rise
    has noted, [(characters, row, x, ...)]; left: where a line of the box begins. Between two notes it moves evenly; a
    piece that began a new line is typed from the beginning of that line. span: of a text of several lines (see
    rise.Lines), which lines of the box the line being typed takes up, as its note says (it also says where that line
    begins on the left); None for a text of one line, which takes up all of them."""
    before = (0, 0, left)
    for mark in marks:
        if shown < mark[0]:
            part = (shown - before[0]) / (mark[0] - before[0])
            span = mark[4] if len(mark) > 4 else None
            if mark[1] == before[1]:
                return mark[1], before[2] + (mark[2] - before[2]) * part, span
            begins = span[4] if span else left
            return mark[1], begins + (mark[2] - begins) * part, span
        before = mark
    return before[1], before[2], (before[4] if len(before) > 4 else None)


def place(marks, shown, left):
    """(row, x) where the typing stands (see standing)."""
    return standing(marks, shown, left)[:2]


class Shade:
    """The veil's picture, worked out: no window, nothing of Windows. All in the layer's own terms (pixels from the
    top left corner of the area it takes up)."""

    def __init__(self, size, old, old_lines, paper, edge):
        """size: (width, height) of the layer; old: the picture of that area before anything was changed; old_lines:
        the box's lines then, [(left, top, right, bottom)]; paper: the colour of the box where there is no text;
        edge: over how many pixels the veil thins out."""
        self.width, self.height = size
        self.paper, self.edge = tuple(paper), max(2, int(edge))
        self.old = [old.convert("RGB").crop((0, max(0, round(top)), self.width, min(old.height, round(bottom)))) for top, bottom in bands(old_lines)]
        ramp = Image.new("L", (self.edge, 1))
        ramp.putdata([round(255 * ((i + 1) / self.edge) ** 1.5) for i in range(self.edge)])
        self.ramp = ramp

    @staticmethod
    def was(j, span):
        """Which of the lines there were at first shows on line j of the box as it is now: the same one for a text
        of one line; for a line of a text of several, counted from where that line began then. None: a line that
        has come since."""
        if not span:
            return j
        return span[2] + j - span[0] if 0 <= j - span[0] < span[3] else None

    def band(self, j, tall, x):
        """The veil over a line of the box (`tall` pixels high) when the typing on that line stands at x: nothing left
        of x but the last few pixels before it, where it thins out; all of the line from x on. x None: all of it.
        j: which of the lines there were at first it shows (see was): the old text of that one; paper when there
        was none."""
        tall = max(1, int(tall))
        piece = Image.new("RGB", (self.width, tall), self.paper)
        if j is not None and 0 <= j < len(self.old):
            piece.paste(self.old[j].crop((0, 0, self.width, min(tall, self.old[j].height))), (0, 0))
        if x is None:
            cover = Image.new("L", (self.width, tall), 255)
        else:
            x = int(round(x))
            cover = Image.new("L", (self.width, tall), 0)
            if x < self.width:
                cover.paste(255, (max(0, x), 0, self.width, tall))
            cover.paste(self.ramp.resize((self.edge, tall)), (x - self.edge, 0))
        piece.putalpha(cover)
        return piece

    def frame(self, lines, row, x, span=None):
        """The whole layer for the box's lines as they are now ([(left, top, right, bottom)], in the layer's terms),
        the typing standing on line `row` at x: clear over the lines above it, the veil from x on over that line and
        over all of those below it. span (see standing): of a text of several lines, the veil goes no further down
        than the line of the text that is being typed; what comes after it is in the box as it always was."""
        whole = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        last = span[1] if span else len(lines) - 1
        for j, (top, bottom) in enumerate(bands(lines)):
            if row <= j <= last:
                top, bottom = round(top), round(bottom)
                whole.paste(self.band(self.was(j, span), bottom - top, x if j == row else None), (0, top))
        return whole


class Veil(layered.LayeredAnimation):
    """The veil on the screen, and the typing it shows: typed() says how many characters of the answer are out, which
    is what rise.Rise goes by. Laid over all of the box's text at first (the box as it was), it is drawn back as the
    typing goes; the typing goes at its own pace but never past what is in the box and known to be there."""

    FASTEST = 6.0      # seconds the typing takes at most (a long answer is typed faster), and
    PACE = 60          # ... characters a second for a short one
    EDGE = 20          # pixels over which the veil thins out (at 100% scaling)
    STALL = 5.0        # seconds without the box getting any further after which the veil goes: nothing is left lying over a box
    TAIL = 190         # pixels of light on the letters behind the place of the typing (at 100% scaling): as convert_fx has it
    PEAK = 1.0         # how much of the light the letters get where it is brightest
    FADE = 0.35        # seconds over which the light goes out when the typing has got to the end

    def __init__(self, area, old, old_lines, job, paper, scale, see=None):
        """area: (left, top, right, bottom) on the screen: the box's text and the room it may grow into; old: what
        is there now; old_lines: where the box's lines are now, [(left, top, right, bottom)] on the screen; job: the
        rise.Rise that puts the answer in; paper: the colour of the box where there is no text. see(box): what is on
        the screen in a box (left, top, right, bottom), without this layer, or None when that is not known yet: it is
        asked for every frame, so it must not take long; None: the screen is looked at (Watch)."""
        self.area, self.old, self.job, self.paper, self.scale = tuple(int(v) for v in area), old, job, tuple(paper[:3]), scale
        self.see, self.watch = see, None
        self.old_lines = [tuple(line) for line in old_lines]
        self.out, self.ended = 0.0, None   # how many characters of the answer the typing has out; how the putting-in ended
        self.rows = 0
        super().__init__(self.area[0], self.area[1], self.area[2] - self.area[0], self.area[3] - self.area[1])

    # --- for the caller, from any thread ---
    def typed(self):
        # (a layer that is no longer there shows no typing to wait for: whoever puts the answer in goes on to the end,
        # and is not left waiting, with half of it in the box, for a typing that will never get further)
        return int(self.out) if self.alive else 10 ** 9

    def up(self, timeout=0.3):
        """Wait until the veil is on the screen: what is done to the box after that is not seen. False when it did
        not get there in time."""
        end = time.perf_counter() + timeout
        while not self.shown and self.alive and time.perf_counter() < end:
            time.sleep(0.004)
        if self.shown:
            time.sleep(1.5 / self.hz)  # (handed to Windows; it is on the glass at the next refresh of the screen)
        return bool(self.shown)

    def end(self, how):
        """The putting-in has ended: "done" (the veil goes when the typing has got to the end), or anything else (it
        goes at once: whatever the box holds is seen as it is)."""
        self.ended = how

    def wait(self, timeout):
        end = time.perf_counter() + timeout
        while self.alive and time.perf_counter() < end:
            time.sleep(0.01)
        return not self.alive

    # --- on the layer's own thread ---
    def prepare(self):
        mine = [(l - self.area[0], t - self.area[1], r - self.area[0], b - self.area[1]) for l, t, r, b in self.old_lines]
        self.shade = Shade((self.width, self.height), self.old, mine, self.paper, self.EDGE * self.scale)
        self.key = self.row = None
        self.last = self.moved = None
        self.rows = len(self.old_lines)
        # the light
        self.tail = max(1, round(self.TAIL * self.scale))
        dark = 0.299 * self.paper[0] + 0.587 * self.paper[1] + 0.114 * self.paper[2] < 110
        self.tint = LIGHT_ON_DARK if dark else LIGHT
        peak = self.PEAK * (0.8 if dark else 1.0)
        self.trail = [round(255 * peak * (i / self.tail) ** 2.2) for i in range(self.tail)]  # brightest at the newest letter
        self.lit = None       # the line the typing was on before, while there is still light on it
        self.over_at = None   # when the typing got to the end
        if self.see is None:
            self.see = self.watch = Watch(Eye(), self.area, lambda: self.alive)

    def _gone(self):
        watch, self.watch = self.watch, None
        if watch:
            watch.close()
        return None

    def _light(self, piece, top, left, right, at, strength):
        """A band of the layer (its picture; `top`: where in the layer it begins) with the light laid beneath what is
        in it: on the letters that are on the screen there between left and right, as bright as they are far behind
        `at`, the place of the typing (for the line before the one being typed: the place it would be at by now, had
        that line gone on)."""
        a, b = max(0, int(max(left - 2, at - self.tail))), min(self.width, int(min(right, at)))
        t, bottom = max(0, top), min(self.height, top + piece.height)
        if b - a < 1 or bottom - t < 1 or strength <= 0:
            return piece
        look = self.see((self.area[0] + a, self.area[1] + t, self.area[0] + b, self.area[1] + bottom))
        if look is None:      # (no look at the screen has come back yet: this frame goes without the light, and does not wait)
            return piece
        look = look.convert("RGB")
        r, g, blue = ImageChops.difference(look, Image.new("RGB", look.size, self.paper)).split()
        far = ImageChops.lighter(ImageChops.lighter(r, g), blue)   # how far from the paper's colour: the letters
        most = max(48, far.getextrema()[1])
        ink = far.point(lambda v: int(min(255, v * 255 // most) * TINT))
        at = int(round(at))
        light = Image.new("L", (b - a, 1))
        light.putdata([round(self.trail[self.tail - (at - c)] * strength) if 0 <= self.tail - (at - c) < self.tail else 0 for c in range(a, b)])
        glow = Image.new("RGBA", look.size, self.tint + (0,))
        glow.putalpha(ImageChops.multiply(light.resize(look.size), ink))
        under = Image.new("RGBA", piece.size, (0, 0, 0, 0))
        under.paste(glow, (a, t - top))
        return Image.alpha_composite(under, piece)

    def draw(self, now):
        job = self.job
        if self.ended is not None and self.ended != "done":
            return self._gone()
        marks, lines = list(job.marks), list(job.lines) or self.old_lines   # (until the putting-in has looked at the box: as it was)
        if self.last is None:
            self.last = self.moved = now
        if marks:
            pace = max(self.PACE, len(job.new) / self.FASTEST)
            before = self.out
            self.out = min(self.out + pace * (now - self.last), marks[-1][0])
            if marks[-1][3] > self.rows:     # the box has grown: the word that began the new line has been seen
                self.out = float(marks[-1][0])
            self.rows = marks[-1][3]
            if self.out != before:
                self.moved = now
        self.last = now
        if now - self.moved > self.STALL:
            return self._gone()
        if self.ended == "done" and self.out >= len(job.new) and self.over_at is None:
            self.over_at = now       # the typing is at its end: nothing is under the veil any more, and the light goes out
        strength = 1.0 if self.over_at is None else 1.0 - (now - self.over_at) / self.FADE
        if strength <= 0:
            return self._gone()
        # At the end the veil is off the box, all of it: also the few pixels over which it thins out before the place
        # of the typing. They would hold the last letter back until the light is out (the typing stood still at the
        # end, and then the last letter jumped in). Only the light is still on the letters
        over = self.over_at is not None
        row, x, span = standing(marks, self.out, job.left or min(line[0] for line in self.old_lines))
        mine = [(l - self.area[0], t - self.area[1], r - self.area[0], b - self.area[1]) for l, t, r, b in lines]
        key = (tuple((round(line[1]), round(line[3])) for line in mine), span, over)
        x -= self.area[0]
        tops = [(round(top), round(bottom)) for top, bottom in bands(mine)]
        whole = None
        if key != self.key or row != self.row:
            whole = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0)) if over else self.shade.frame(mine, row, x, span)
            self.key, self.row = key, row
        pieces = {}   # {a line of the box: the layer's picture of its band, to be shown now}
        if row < len(mine):
            top, bottom = tops[row]
            if whole is not None:
                piece = whole.crop((0, top, self.width, bottom))
            elif over:
                piece = Image.new("RGBA", (self.width, max(1, bottom - top)), (0, 0, 0, 0))
            else:
                piece = self.shade.band(self.shade.was(row, span), bottom - top, x)
            pieces[row] = self._light(piece, top, mine[row][0], x, x, strength)
            # the line the typing was on before this one: the light slides out of it as the typing goes on
            before = next((mark for mark in reversed(marks) if mark[0] <= self.out and mark[1] != row), None)
            if before is not None and before[1] < len(mine):
                end = before[2] - self.area[0]
                at = end + max(0.0, x - mine[row][0])
                clear = Image.new("RGBA", (self.width, tops[before[1]][1] - tops[before[1]][0]), (0, 0, 0, 0))
                if at - self.tail < end:
                    pieces[before[1]], self.lit = self._light(clear, tops[before[1]][0], mine[before[1]][0], end, at, strength), before[1]
                elif self.lit == before[1]:
                    pieces[before[1]], self.lit = clear, None
        if whole is not None:
            for j, piece in pieces.items():
                whole.paste(piece, (0, tops[j][0]))
            return 1.0, [(0, 0, self.width, self.height, layered.premultiplied_bgra(whole))]
        updates = []
        for j, piece in pieces.items():
            top, bottom = max(0, tops[j][0]), min(self.height, tops[j][1])
            if bottom > top:
                updates.append((0, top, self.width, bottom, layered.premultiplied_bgra(piece.crop((0, top - tops[j][0], self.width, bottom - tops[j][0])))))
        return 1.0, updates
