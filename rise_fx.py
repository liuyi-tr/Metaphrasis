"""What is laid over the box while an answer is put into it bit by bit (rise.py; a trial): a veil over the part of the
box's text that the typing which is shown has not got to yet.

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
being typed: the lines of the text after it are still in the box as they always were, and are the screen's own too."""
import logging
import time

from PIL import Image

import layered

log = logging.getLogger("fanyi")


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

    def __init__(self, area, old, old_lines, job, paper, scale):
        """area: (left, top, right, bottom) on the screen: the box's text and the room it may grow into; old: what
        is there now; old_lines: where the box's lines are now, [(left, top, right, bottom)] on the screen; job: the
        rise.Rise that puts the answer in; paper: the colour of the box where there is no text."""
        self.area, self.old, self.job, self.paper, self.scale = tuple(int(v) for v in area), old, job, paper, scale
        self.old_lines = [tuple(line) for line in old_lines]
        self.out, self.ended = 0.0, None   # how many characters of the answer the typing has out; how the putting-in ended
        self.rows = 0
        super().__init__(self.area[0], self.area[1], self.area[2] - self.area[0], self.area[3] - self.area[1])

    # --- for the caller, from any thread ---
    def typed(self):
        return int(self.out)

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

    def draw(self, now):
        job = self.job
        if self.ended is not None and self.ended != "done":
            return None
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
        if (self.ended == "done" and self.out >= len(job.new)) or now - self.moved > self.STALL:
            return None
        row, x, span = standing(marks, self.out, job.left or min(line[0] for line in self.old_lines))
        mine = [(l - self.area[0], t - self.area[1], r - self.area[0], b - self.area[1]) for l, t, r, b in lines]
        key = (tuple((round(line[1]), round(line[3])) for line in mine), span)
        x -= self.area[0]
        updates = []
        if key != self.key or row != self.row:
            updates.append((0, 0, self.width, self.height, layered.premultiplied_bgra(self.shade.frame(mine, row, x, span))))
            self.key, self.row = key, row
        elif row < len(mine):
            top, bottom = (round(v) for v in bands(mine)[row])
            top, bottom = max(0, top), min(self.height, bottom)
            if bottom > top:
                piece = self.shade.band(self.shade.was(row, span), round(bands(mine)[row][1]) - round(bands(mine)[row][0]), x)
                piece = piece.crop((0, top - round(bands(mine)[row][0]), self.width, bottom - round(bands(mine)[row][0])))
                updates.append((0, top, self.width, bottom, layered.premultiplied_bgra(piece)))
        return 1.0, updates
