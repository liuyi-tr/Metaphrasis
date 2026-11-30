"""Overlay mode types the translation in, block by block, as each block of it is finished.

A block's characters come out one after the other, quickly, and faster still when more is waiting, so that the typing
does not fall behind the API. A character does not pop out: it fades in, with a soft light on it (its own colour
pulled towards the light, and a faint halo round it). The light then dies away, at the same pace for every character,
so a glow trails behind the place where the typing is.

The original text does not vanish when the typing of its block starts. It gives way where the typing is: in each line
a soft front runs a little ahead of the newest character, and the original fades out across it. A line the typing
has not come to yet stays as it was. When a line's translation ends before the original did, the front runs on by
itself to the end of the line, so nothing of the original is left standing and nothing goes all at once.

Each block is animated in a small picture of its own, laid over the result window's picture. When its light is out,
the finished block is put into the window's picture and the small one is removed; when everything is out, the window
shows the complete translation exactly as it is drawn without the effect.

A small picture is a little larger than the area its block covers: the light round the characters needs the room, and
a translation may run on beyond the original. Blocks that lie close together therefore overlap at their edges. So a
small picture is see-through wherever nothing of its own block is: what lies there belongs to a neighbour, and the
neighbour may have been typed in since.

Everything here runs on the main thread, a frame at a time."""
import logging
import math
import time

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageTk

log = logging.getLogger("fanyi")

RATE = 55.0      # characters a second, at least
CATCH_UP = 0.8   # what is waiting is to be out within about this many seconds: how far the typing may lag behind the API
FADE = 0.6       # seconds for the light on a character to die away
APPEAR = 0.09    # seconds for a character to fade in
SOFT = 2.0       # the original fades out across this many line heights, ahead of the typing
AHEAD = 0.3      # ... beginning this many line heights beyond the newest character
RUN = 1100.0     # pixels a second: how fast the rest of an original line gives way once its translation is all out
LEAD_IN = 3500.0  # pixels a second: how fast the front gets from the block's left edge to where a line's text begins
XFADE = 0.25     # seconds for the light that waited on a block's original to leave it, once the block's typing has begun
HALO = 0.28      # strength of the light round a fresh character, 0..1
TINT = 0.7       # how far a fresh character's own colour is pulled towards the light, 0..1
FRAME = 22       # milliseconds between frames
PAD = 7          # pixels round a block: room for the halo
MAX_ALIGHT = 24  # blocks animated at once; beyond that the oldest are finished off, so a frame never gets heavy
LIGHT = (45, 135, 255)          # the light on a light page
LIGHT_ON_DARK = (130, 205, 255)  # ... and on a dark one


def _lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def _mix(a, b, k):
    return tuple(round(a[i] + (b[i] - a[i]) * k) for i in range(3))


def _layer(colours, opacity):
    """An RGB picture, given an opacity (L) of its own."""
    layer = colours.convert("RGBA")
    layer.putalpha(opacity)
    return layer


class _Block:
    """One block of the translation while it is typed in. Coordinates are within its own small picture."""

    def __init__(self, picture, part):
        width, height = picture.size
        self.bg, self.fg = tuple(part["bg"][:3]), tuple(part["fg"][:3])
        cover = part["cover"]
        more = [tuple(box) for box in part.get("more") or ()]  # what else is covered with the block (render._cut_shapes)
        x0, y0, x1, y1 = cover
        for box in more:
            x0, y0, x1, y1 = min(x0, box[0]), min(y0, box[1]), max(x1, box[2]), max(y1, box[3])
        cells = []  # one box per character, in reading order
        rows = []   # per line of the translation: its first character, one past its last, its top and bottom
        stamps = [(after, tuple(box)) for after, box in part.get("stamps") or ()]  # pictures carried along in the text
        self.stamped = set()  # the cells that are such pictures: they come out like characters, but as they are
        tints = part.get("tints") or {}   # pieces written in a colour of their own (render._tints): {number in "lines": colour}
        self.tinted = []      # ... their characters: [(cell, colour)]
        for n, (x, base, text, font) in enumerate(part["lines"]):
            ascent, descent = (font.ascent, font.descent) if hasattr(font, "ascent") else font.getmetrics()
            top, bottom = base - ascent, base + descent
            edges = [x + font.getlength(text[:i]) for i in range(len(text) + 1)]
            first = len(cells)
            for after, box in stamps:
                if after < 0 and n == 0:  # (one that stands before all the text)
                    self.stamped.add(len(cells))
                    cells.append(box)
            for i, ch in enumerate(text):
                if not ch.isspace():
                    if n in tints:
                        self.tinted.append((len(cells), tuple(tints[n][:3])))
                    cells.append((edges[i] - 1, top, edges[i + 1] + 1, bottom))
            for after, box in stamps:
                if after == n:
                    self.stamped.add(len(cells))
                    cells.append(box)
            if len(cells) > first:
                if rows and rows[-1][2:] == (top, bottom):  # a further piece of the same line
                    rows[-1] = (rows[-1][0], len(cells), top, bottom)
                else:
                    rows.append((first, len(cells), top, bottom))
            for a, b, c, d in cells[first:]:
                x0, x1, y0, y1 = min(x0, int(a) - 1), max(x1, int(c) + 2), min(y0, int(b)), max(y1, int(d) + 1)
            x0, x1 = min(x0, int(x) - 1), max(x1, int(edges[-1]) + 2)
            y0, y1 = min(y0, int(top)), max(y1, int(bottom) + 1)
        self.region = region = (max(0, x0 - PAD), max(0, y0 - PAD), min(width, x1 + PAD), min(height, y1 + PAD))
        ox, oy = region[0], region[1]
        self.size = (region[2] - region[0], region[3] - region[1])
        self.cells = [(round(a - ox), round(b - oy), round(c - ox), round(d - oy)) for a, b, c, d in cells]
        self.rows = [(a, b, round(top - oy), round(bottom - oy)) for a, b, top, bottom in rows]
        self.cover = (cover[0] - ox, cover[1] - oy, cover[2] - 1 - ox, cover[3] - 1 - oy)
        self.more = [(max(0, a - ox), max(0, b - oy), min(region[2], c) - ox, min(region[3], d) - oy) for a, b, c, d in more]
        self.place = tuple(cover)             # the area of the original that the block covers, in the window's picture
        self.final = picture.crop(region)     # the block as it was drawn
        self.count = 0.0                      # characters out so far
        self.born = [0.0] * len(self.cells)   # when each began to come out
        self.ended = [None] * len(self.rows)  # when the last character of each line began to come out
        self.start = None
        self.item = self.photo = None

    def prepare(self, base, now):
        """Typing starts: what is on screen in this place now, and what the place looks like with the original covered."""
        self.start = now
        self.original = base.crop(self.region)
        self.covered = self.original.copy()
        ImageDraw.Draw(self.covered).rectangle(self.cover, fill=self.bg)
        for a, b, c, d in self.more:
            ImageDraw.Draw(self.covered).rectangle((a, b, c - 1, d - 1), fill=self.bg)
        self.every = Image.new("L", self.size, 0)
        d = ImageDraw.Draw(self.every)
        for cell in self.cells:
            d.rectangle(cell, fill=255)
        # the ink of the translated text: how far each pixel of the finished block is from the covered background
        contrast = max(24.0, abs(_lum(self.fg) - _lum(self.bg)))
        ink = ImageChops.difference(self.final, self.covered).convert("L").point(lambda v: min(255, int(v * 255 / contrast)))
        self.ink = ImageChops.multiply(ink, self.every)  # (this block's own characters only)
        radius = max(2.0, (self.cells[0][3] - self.cells[0][1]) / 5)
        self.halo = self.ink.filter(ImageFilter.GaussianBlur(radius)).point(lambda v: min(255, int(v * 2.4 * HALO)))
        dark_page = _lum(self.bg) < 110
        self.light = Image.new("RGB", self.size, LIGHT_ON_DARK if dark_page else LIGHT)
        self.plain = Image.new("RGB", self.size, self.fg)
        self.fresh = Image.new("RGB", self.size, _mix(self.fg, (235, 248, 255) if dark_page else LIGHT, TINT))
        for cell, colour in self.tinted:  # (a word in a colour of its own comes out in that colour, with the same light on it)
            ImageDraw.Draw(self.plain).rectangle(self.cells[cell], fill=colour)
            ImageDraw.Draw(self.fresh).rectangle(self.cells[cell], fill=_mix(colour, (235, 248, 255) if dark_page else LIGHT, TINT))
        self.inner = (self.cover[0], self.cover[1], self.cover[2] + 1, self.cover[3] + 1)  # the block's cover, within its small picture
        self.solid = self.ink.point(lambda v: 255 if v else 0)                            # every pixel of its characters
        # the front the original gives way across (see _given): one band of the small picture to each line of the
        # translation, the bands meeting halfway between the lines
        line = max(1, self.cells[0][3] - self.cells[0][1])
        self.soft, self.ahead = max(12, round(SOFT * line)), round(AHEAD * line)
        meet = [0]
        for (_, _, _, bottom), (_, _, top, _) in zip(self.rows, self.rows[1:]):
            meet.append(max(meet[-1], min(self.size[1], round((bottom + top) / 2))))
        self.bands = list(zip(meet, meet[1:] + [self.size[1]]))
        steps = [i / (self.soft - 1) for i in range(self.soft)]
        self.ramp = Image.new("L", (self.soft, 1))
        self.ramp.putdata([round(255 * (1 - k * k * (3 - 2 * k))) for k in steps])  # gone on the left, untouched on the right

    def remaining(self):
        return len(self.cells) - self.count

    def typed(self):
        return self.count >= len(self.cells)

    def over(self, now):
        return self.typed() and now - self.born[-1] >= APPEAR + FADE and self._given(now) is None

    def advance(self, step, now, rate):
        """`step` more characters (a part of one counts) have begun to come out by `now`, at `rate` a second."""
        old = self.count
        self.count = min(float(len(self.cells)), old + step)
        for i in range(math.ceil(old - 1e-9), min(len(self.cells), math.ceil(self.count - 1e-9))):
            self.born[i] = now - (self.count - i) / rate  # each at its own moment within this frame
        for r, (_, end, _, _) in enumerate(self.rows):
            if self.ended[r] is None and self.count >= end - 1e-9:
                self.ended[r] = now - (self.count - end) / rate

    def _front(self, r, now):
        """How far the original has given way in the band of line r: all of it left of this less self.soft, none of
        it from here on. None while the typing has not come to the line."""
        first, end, _, _ = self.rows[r]
        if self.count <= first + 1e-9:
            return None
        if self.ended[r] is None:   # being typed: just ahead of the newest character, as far as that one is out
            newest = min(end, math.ceil(self.count - 1e-9)) - 1
            left, _, right, _ = self.cells[newest]
            front = left + (right - left) * min(1.0, self.count - newest)
        else:                       # typed: it runs on to the end of the line by itself
            front = self.cells[end - 1][2] + (now - self.ended[r]) * RUN
        front += self.ahead + self.soft
        return min(front, self.soft + (now - self.born[first]) * LEAD_IN)  # (it starts from the block's left edge)

    def _given(self, now):
        """Where the original has given way, as an opacity (L) for what covers it; None when all of it has."""
        fronts = [self._front(r, now) for r in range(len(self.rows))]
        width = self.size[0]
        if all(f is not None and f - self.soft >= width for f in fronts):
            return None
        given = Image.new("L", self.size, 0)
        d = ImageDraw.Draw(given)
        for (top, bottom), front in zip(self.bands, fronts):
            if front is None or bottom <= top:
                continue
            x = int(front) - self.soft
            if x > 0:
                d.rectangle((0, top, min(width, x) - 1, bottom - 1), fill=255)
            if x < width:
                given.paste(self.ramp.resize((self.soft, bottom - top)), (x, top))
        return given

    def settled(self):
        """The block as it stays (see _patch): the covered background with all its characters, exactly as they were drawn."""
        return self._patch(Image.composite(self.final, self.covered, self.every), steady=self.every)

    def _patch(self, inside, lit=None, colour=None, chars=None, steady=None):
        """What the small picture puts on the window (RGBA). Within the block's cover (and what else is covered
        with it): `inside`, all of it. Outside the cover only what is the block's own: the light round its characters (lit), the characters that are still
        alight (colour, chars), and those that are as they stay (steady, exactly as they were drawn). Everywhere else
        it is see-through."""
        out = Image.new("RGBA", self.size, (0, 0, 0, 0))
        if lit is not None:
            out = _layer(self.light, lit)
        if chars is not None:
            out = Image.alpha_composite(out, _layer(colour, chars))
        if steady is not None:
            out = Image.alpha_composite(out, _layer(self.final, ImageChops.multiply(self.solid, steady)))
        for box in [self.inner] + self.more:
            out.paste(inside.crop(box), box[:2])
        return out

    def frame(self, now):
        """The block at this moment (see _patch)."""
        given = self._given(now)
        frame = self.covered if given is None else Image.composite(self.covered, self.original, given)
        steady, young, glow = (Image.new("L", self.size, 0) for _ in range(3))
        ds, dy, dg = ImageDraw.Draw(steady), ImageDraw.Draw(young), ImageDraw.Draw(glow)
        any_steady = any_young = False
        # (the newest first: where the boxes of two characters overlap, the older one, which is further out, counts)
        for i in reversed(range(min(len(self.cells), math.ceil(self.count - 1e-9)))):
            age = now - self.born[i]
            if age >= APPEAR + FADE or i in self.stamped:  # its light is out: the character exactly as it was drawn
                ds.rectangle(self.cells[i], fill=int(255 * min(1.0, max(0.0, age / APPEAR))))  # (a picture: as it is from the start)
                any_steady = True
            else:
                dy.rectangle(self.cells[i], fill=int(255 * min(1.0, max(0.0, age / APPEAR))))
                dg.rectangle(self.cells[i], fill=int(255 * min(1.0, 1.0 - (age - APPEAR) / FADE) ** 1.5))
                any_young = True
        lit = colour = chars = None
        if any_steady:
            frame = Image.composite(self.final, frame, steady)
        if any_young:
            lit = ImageChops.multiply(self.halo, ImageChops.multiply(glow, young).filter(ImageFilter.BoxBlur(2)))  # (the light comes with its character)
            glow = glow.filter(ImageFilter.BoxBlur(2))
            chars = ImageChops.multiply(self.ink, young)
            if given is not None:  # a character and its light show only where the original has given way
                lit, chars = ImageChops.multiply(lit, given), ImageChops.multiply(chars, given)
            frame = Image.composite(self.light, frame, lit)                                    # the halo, under the characters
            colour = Image.composite(self.fresh, self.plain, glow)                             # each character's colour at its age
            frame = Image.composite(colour, frame, chars)
        return self._patch(frame, lit, colour, chars, steady if any_steady else None)


class Typer:
    """Types the blocks into one result window, in the order they arrive.

    overlay: the result window. Used of it: alive, win, canvas, item (the picture on the canvas), image (what is copied
    and saved) and _display(picture). started(): called when the first character comes out. giving(box): called
    when the typing of a block begins, and with it its original begins to give way; box is where that original is in
    the window's picture.
    clock / schedule: the time and "call me in n ms"; given by the checks, which let the time pass by hand."""

    def __init__(self, overlay, started=None, giving=None, clock=time.perf_counter, schedule=None):
        self.o = overlay
        self.started = started
        self.giving = giving
        self.clock = clock
        self.schedule = schedule or (lambda ms, fn: overlay.win.after(ms, fn))
        self.base = overlay.image.copy()    # the window's picture, with the blocks that are finished
        self.waiting, self.active = [], []  # blocks not started yet; blocks typing or still alight
        self.final = None                   # the complete translation, shown once everything is out
        self.running = False
        self.hidden = False
        self.last = clock()
        self._out = 0                       # characters of finished blocks

    def out(self):
        """How many characters have come out so far."""
        return self._out + sum(min(len(b.cells), int(b.count + 1e-9)) for b in self.active)

    def add(self, picture, parts, final=False):
        """picture: the translation as far as it has come, drawn; parts: where its new blocks are (as the renderer
        reports them). final: this is the complete translation."""
        for part in parts or []:
            try:
                block = _Block(picture, part)
            except Exception:  # a block that cannot be animated simply appears with the complete picture
                log.exception("A block of the translation could not be prepared for typing")
                continue
            if block.cells:
                self.waiting.append(block)
        if final:
            self.final = picture
            self.o.image = picture  # from now on what is copied or saved is the complete translation, typed out or not
        if not self.running:
            self.running = True
            self.last = self.clock()
            self._frame()

    def hide(self, hidden):
        """The original is being looked at (space held down): the typing goes on out of sight."""
        self.hidden = hidden
        if self.o.alive:
            for block in self.active:
                self.o.canvas.itemconfigure(block.item, state="hidden" if hidden else "normal")

    def stop(self):
        """The window is closing."""
        self.running = False
        self.waiting = []
        if self.o.alive:
            for block in self.active:
                self.o.canvas.delete(block.item)
        self.active = []

    def _begin(self, block, now):
        block.prepare(self.base, now)
        block.photo = ImageTk.PhotoImage(block.frame(now), master=self.o.win)
        block.item = self.o.canvas.create_image(block.region[0], block.region[1], anchor="nw", image=block.photo,
                                                state="hidden" if self.hidden else "normal")
        self.o.canvas.tag_raise(block.item, self.o.item)  # straight above the picture: below the border, and below blocks begun earlier
        first = not self.active and not self._out
        self.active.append(block)
        if first and self.started:
            self.started()
        if self.giving:
            self.giving(block.place)

    def _settle(self, block):
        self._out += len(block.cells)
        stays = block.settled()
        self.base.paste(stays, block.region[:2], stays)  # (through its own opacity: only what is the block's own)
        self.o.canvas.delete(block.item)
        self.active.remove(block)

    def _frame(self):
        if not self.running:
            return
        if not self.o.alive:
            self.running = False
            return
        try:
            self._advance()
        except Exception:  # the effect must never cost the translation: show what there is and stop
            log.exception("Typing the translation in failed; showing it without the effect")
            self.stop()
            if self.o.alive:
                self.o._display(self.final or self.o.image)
            return
        if self.active or self.waiting:
            self.schedule(FRAME, self._frame)
            return
        self.running = False
        if self.final is not None:  # everything is out: the complete picture, exactly as it is drawn without the effect
            self.o._display(self.final)

    def _advance(self):
        now = self.clock()
        dt, self.last = min(0.1, max(0.0, now - self.last)), now
        pending = sum(b.remaining() for b in self.active if not b.typed()) + sum(len(b.cells) for b in self.waiting)
        rate = max(RATE, pending / CATCH_UP)  # the more is waiting, the faster
        budget = rate * dt
        if self.waiting and all(b.typed() for b in self.active):  # the next block starts at once: its original begins to give way
            self._begin(self.waiting.pop(0), now)
        while budget > 0:
            block = next((b for b in self.active if not b.typed()), None)
            if block is None:
                if not self.waiting:
                    break
                block = self.waiting.pop(0)
                self._begin(block, now)
            step = min(budget, block.remaining())
            block.advance(step, now, rate)
            budget -= step
            if step <= 0:
                break
        changed = False
        alight = [b for b in self.active if b.typed()]
        for block in alight[:max(0, len(self.active) - MAX_ALIGHT)]:  # too many at once: the oldest are finished off
            self._settle(block)
            changed = True
        for block in list(self.active):
            if block.over(now):
                self._settle(block)
                changed = True
            elif not self.hidden:
                block.photo.paste(block.frame(now))
        if changed:
            if self.final is None:
                self.o.image = self.base  # while the translation is not complete, what is copied is what is shown
            self.o._display(self.base)
