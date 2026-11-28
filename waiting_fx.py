"""While a translation is awaited, the original text itself catches a light.

A soft band of light passes over the selection from left to right, leaning a little, and shows only where there is
text: the characters take on the colour of the light as it passes, with a faint glow round them. After a short pause
it passes again. It is the same light as on the characters that are typed in (typing_fx). When the first of them comes
out, the pass under way runs on to its end and no other follows; and the light leaves each block of the original at
the pace at which that block gives way to its translation.

A click-through layer of its own over the selection (layered). Until the text has been found (the local OCR takes a
moment) nothing is shown."""
import math
import time
from collections import deque

from PIL import Image, ImageChops, ImageFilter, ImageStat

import layered
from typing_fx import LIGHT, LIGHT_ON_DARK, XFADE

TINT = 0.62      # how far a character's colour is pulled towards the light when the band is right on it, 0..1
HALO = 0.24      # strength of the glow round the characters, 0..1
FAINT = 28       # where no text was found: how much of the light shows all over the selection, 0..255


def text_glow(crop, lines, halo=True):
    """Where the light may fall in a screenshot, and how strongly: (an L picture the size of the screenshot, is the
    page dark, how far in pixels the glow round a character reaches). On the ink of the text in full, round it
    faintly, nowhere else. lines: what the OCR found (each with .box: left, top, right, bottom). halo=False: on the
    ink only, nothing round it (over a few words in an input box the glow reads as a small box of colour)."""
    width, height = crop.size
    grey = crop.convert("L")
    ink = Image.new("L", (width, height), 0)
    grounds, heights = [], []
    for line in lines:
        l, t, r, b = line.box
        pad = max(2, round((b - t) * 0.15))
        box = (max(0, l - pad), max(0, t - pad), min(width, r + pad), min(height, b + pad))
        if box[2] - box[0] < 2 or box[3] - box[1] < 2:
            continue
        part = grey.crop(box)
        ground = max(range(256), key=part.histogram().__getitem__)  # the commonest shade is the background
        low, high = part.getextrema()
        contrast = max(48, ground - low, high - ground)
        ink.paste(part.point(lambda v: min(255, abs(v - ground) * 255 // contrast)), box)
        grounds.append(ground)
        heights.append(b - t)
    if not grounds:  # no text was found: the light shows faintly all over, so that something still says "working"
        return Image.new("L", (width, height), FAINT), ImageStat.Stat(grey).mean[0] < 110, 0
    dark = sorted(grounds)[len(grounds) // 2] < 110
    if not halo:
        return ink.point(lambda v: int(v * TINT)), dark, 0
    radius = max(2.0, sorted(heights)[len(heights) // 2] / 5)
    halo = ink.filter(ImageFilter.GaussianBlur(radius)).point(lambda v: min(255, int(v * 2.4 * HALO * (1.4 if dark else 1.0))))
    return ImageChops.lighter(ink.point(lambda v: int(v * TINT)), halo), dark, math.ceil(2 * radius)


class Shimmer(layered.LayeredAnimation):
    """The passing light. place(): the text has been found, the light starts to pass. release(): a block of the text
    is giving way to its translation. last_pass(): the typing has started. close(): it fades at once.
    All of these may be called from any thread."""

    SPEED = 600      # pixels a second (at 100% scaling) at which the band travels
    SHORTEST, LONGEST = 1.30, 2.60  # seconds one pass takes, whatever the width of the selection
    PAUSE = 0.50     # seconds between one pass and the next
    FIRST = 0.12     # seconds before the first pass sets off
    HEAD, TAIL = 90, 230  # pixels of the band ahead of its brightest line and behind it (at 100% scaling)
    SLANT = 0.30     # how much the band leans: pixels to the right for each pixel up
    LEAVE = 0.28     # seconds in which it fades when the translation is called off
    GIVE = XFADE     # seconds in which the light leaves a block that is being replaced: as fast as the block itself goes

    def __init__(self, screen_box, scale, halo=True):
        """screen_box: the selection on the screen (x, y, width, height). halo: see text_glow."""
        x, y, w, h = screen_box
        self.scale, self.halo = scale, halo
        self.glow = None         # where the light may fall (None: the text has not been found yet)
        self.spread = 0          # how far the glow round a character reaches
        self.placed_at = None
        self.closing_at = None
        self.ending = False      # the typing has started: no pass after the one under way
        self.end_pass = None
        self.released = deque()  # blocks that have just begun to give way: (rectangle, when)
        self.giving = []         # ... and those whose light is on its way out
        self.band = None
        super().__init__(x, y, w, h)

    # -- for the program --
    def place(self, crop, lines):
        """The text of the screenshot has been found: the light starts to pass over it."""
        glow, dark, self.spread = text_glow(crop, lines, self.halo)
        if glow.size != (self.width, self.height):
            glow = glow.resize((self.width, self.height))
        r, g, b = LIGHT_ON_DARK if dark else LIGHT
        self.luts = [[round(v * c / 255) for v in range(256)] for c in (b, g, r)]  # (premultiplied, in the order Windows wants)
        self.full = glow.copy()  # (as it was found; self.glow loses the blocks that are replaced)
        self.placed_at = time.perf_counter()
        self.glow = glow         # (set last: the layer's thread goes by it)

    def release(self, box):
        """The text in this part of the selection (left, top, right, bottom) is giving way to its translation: the
        light leaves it, at the same pace."""
        s = self.spread          # (the glow round its characters goes with them)
        self.released.append(((int(box[0]) - s, int(box[1]) - s, int(box[2]) + s, int(box[3]) + s), time.perf_counter()))

    def last_pass(self):
        """The typing has started: the pass under way runs on to its end, and no other follows."""
        self.ending = True

    def close(self):
        """The translation was cancelled, has failed, or is shown some other way: the light fades at once."""
        if self.closing_at is None:
            self.closing_at = time.perf_counter()

    def move_center(self, cx, cy):
        """The selection's middle is now here (the result window was dragged)."""
        self.move_to(cx - self.width / 2, cy - self.height / 2)

    # -- on the layer's own thread --
    def _band(self):
        """The band as it lies on the layer: brightest along one leaning line, a long soft slope behind it and a
        shorter one ahead."""
        s = self.scale
        head, tail = max(8, round(self.HEAD * s)), max(8, round(self.TAIL * s))
        profile = ([round(255 * (0.5 - 0.5 * math.cos(math.pi * i / tail)) ** 1.3) for i in range(tail)]
                   + [round(255 * (0.5 + 0.5 * math.cos(math.pi * i / head)) ** 1.3) for i in range(head)])
        strip = Image.new("L", (len(profile), 1))
        strip.putdata(profile)
        lean = math.ceil(self.SLANT * (self.height - 1))
        upright = strip.resize((len(profile), self.height))
        # each row further up is shifted further right
        return upright.transform((len(profile) + lean, self.height), Image.AFFINE,
                                 (1, self.SLANT, -self.SLANT * (self.height - 1), 0, 1, 0), Image.BILINEAR)

    def _give(self, now):
        """Take the light off the blocks that are giving way, a little more each frame."""
        while self.released:
            self.giving.append(self.released.popleft())
        still = []
        for rect, since in self.giving:
            box = (max(0, rect[0]), max(0, rect[1]), min(self.width, rect[2]), min(self.height, rect[3]))
            if box[2] <= box[0] or box[3] <= box[1]:
                continue
            left = 1 - (now - since) / self.GIVE
            if left <= 0:
                self.glow.paste(0, box)
                self.full.paste(0, box)
            else:
                self.glow.paste(self.full.crop(box).point(lambda v: int(v * left)), box[:2])
                still.append((rect, since))
        self.giving = still

    def draw(self, now):
        level = 1.0
        if self.closing_at is not None:
            p = (now - self.closing_at) / self.LEAVE
            if p >= 1 or self.glow is None:
                return None
            level = (1 - p) ** 2
        if self.glow is None:
            return None if self.ending else (0.0, [])
        if self.released or self.giving:
            self._give(now)
        if self.band is None:
            self.band = self._band()
            self.distance = self.width + self.band.width
            self.took = min(self.LONGEST, max(self.SHORTEST, self.distance / (self.SPEED * self.scale)))
            self.last = None  # the stretch of the layer the band lay on in the frame before
        t = now - self.placed_at - self.FIRST
        number, into = divmod(t, self.took + self.PAUSE) if t >= 0 else (-1, 0.0)
        p = into / self.took if t >= 0 else 2.0
        if self.ending:  # the pass under way (if one is) runs on to its end; then it is over
            if self.end_pass is None:
                self.end_pass = number
            if number != self.end_pass or p >= 1:
                return None
        at = round(-self.band.width + self.distance * p)  # the left end of the band (beyond the right edge between passes)
        a, b = max(0, at), min(self.width, at + self.band.width)
        here = (a, b) if b > a else None
        spans = [span for span in (self.last, here) if span]
        self.last = here
        if not spans:
            return level, []
        x0, x1 = min(span[0] for span in spans), max(span[1] for span in spans)  # where the band was is cleared, where it is now is lit
        mask = Image.new("L", (x1 - x0, self.height), 0)
        if here:
            mask.paste(self.band, (at - x0, 0))
        alpha = ImageChops.multiply(mask, self.glow.crop((x0, 0, x1, self.height)))
        data = Image.merge("RGBA", tuple(alpha.point(lut) for lut in self.luts) + (alpha,)).tobytes()
        return level, [(x0, 0, x1, self.height, data)]
