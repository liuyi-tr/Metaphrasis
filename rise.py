"""A conversion put into the box bit by bit, so that what is above the box rises with the typing. (A trial: off unless
the user switches it on.)

The usual way puts the whole answer into the box in one go and plays the typing over the box afterwards: the box is at
its final height from that moment, and the program it belongs to moves whatever is above it up by all of that at once.
Here the box is given the answer a word at a time, a little ahead of the typing that is shown:

  1. While the typing is within the lines the box already has, the old text after the caret is taken away just fast
     enough for the box to keep its height: after each word the box is asked how full its last line is.
  2. After that each word simply goes in. When one does not fit its line, the box itself breaks the line and grows by
     one, and its program moves what is above it up by one line: at the moment the typing reaches the end of the line.

Nothing is worked out about where lines break: the box lays its text out itself, as wide as it happens to be, and is
asked. Words that are sure to fit their line go in one word ahead of the typing; a word that may not fit waits until
the typing has reached it.

What is done to the box is done through a few calls the caller supplies (see Feed), so that this can be tried against
a box that is no real one. Only plain running text in one paragraph is put in this way (see suits): a line break typed
into a chat box sends the message, and a box may take some characters for commands when they are typed."""
import logging
import re
import time
import unicodedata

log = logging.getLogger("fanyi")  # only what happened is logged, never a word of the text

MOST_CHARS, MOST_WORDS = 1200, 220   # longer answers go in the usual way (this many changes to a box take too long)
MOST_ROWS = 12                       # a box is followed up to this many lines (a taller one scrolls what is in it)
# characters a box may take for something other than text when they are typed one by one: marks of a markup, the
# beginning of a mention or a command, and whatever ends a line or leaves the box
_NOT_TYPED = frozenset("@`*_~[]<>#|\\{}\t\r\n")
_CJK = "⺀-鿿　-〿＀-￯가-힯"
_WORD = re.compile(r"\s*(?:[%s]|[^\s%s]+)" % (_CJK, _CJK))
_NARROW, _WIDE = frozenset("iljtfrI.,;:'!| "), frozenset("mwMW")
_INVISIBLE = dict.fromkeys((0xFFFC, 0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF))


def plain(text):
    """A text as a box reports it, for comparing: without what an empty place holds, and without the line end and the
    spaces a box may add at its end."""
    return (text or "").translate(_INVISIBLE).rstrip()


def suits(old, new):
    """Can this conversion be put in bit by bit? Both texts one paragraph of plain running text, the new one not too
    long, with nothing in it that a box could take for a command or a mark when it is typed."""
    old, new = plain(old), plain(new)
    if not old.strip() or not new.strip() or old != old.strip() or new != new.strip():
        return False
    if any(c in "\r\n\t" for c in old) or any(c in _NOT_TYPED for c in new) or "://" in new:
        return False
    # (a character that is two to the keyboard, or one that joins the one before it: the arrow key that steps over the
    # old text, and the count kept of what is in the box, would be out by one)
    if any(ord(c) > 0xFFFF or ord(c) < 0x20 or unicodedata.combining(c) or c in "\u200d\ufe0f" for c in old + new):
        return False
    if new[0] in "-+>/=" or re.match(r"\d+[.)]\s", new):   # (the beginning of a list, a quotation, a command)
        return False
    return len(new) <= MOST_CHARS and len(words(new)) <= MOST_WORDS


def words(text):
    """The text in the pieces it is put in by: a word with the space before it; a Chinese, Japanese or Korean
    character by itself. Put together again they are the text, to the letter."""
    found = _WORD.findall(text)
    return found if "".join(found) == text else [text]


def weight(text):
    """About how wide a text is, in letters of average width."""
    return sum(1.95 if "⺀" <= c <= "힯" or "＀" <= c <= "￯" else 0.55 if c in _NARROW else 1.55 if c in _WIDE
               else 1.25 if c.isupper() else 1.05 if c.isdigit() else 1.0 for c in text)


class Feed:
    """What the caller supplies: the box, to be asked and to be changed. (All of it may be slow, or fail.)

    look(): {"text": all the text of the box, "lines": [(left, top, right, bottom)] one for each line of it,
             "rect": (left, top, right, bottom) of the box}, or None when the box does not say.
    end_of(n): (top, right) of where the first n characters of the box's text end, or None.
    home(): the caret is put before the first character. True when that was done.
    change(eat, text): at the caret, in one step: the next `eat` characters are taken away and `text` is put in.
             True when it was sent (the box has the keyboard, no key is held); nothing is sent otherwise."""

    def look(self):
        raise NotImplementedError

    def end_of(self, n):
        raise NotImplementedError

    def home(self):
        raise NotImplementedError

    def change(self, eat, text):
        raise NotImplementedError


class Rise:
    """One conversion put in bit by bit. run() does it, on the caller's thread; meanwhile `marks`, `rows` and `rect`
    say how far the box has got, for whoever shows the typing:

    marks: [(characters of the answer in the box, row they end on counted from the first, x where they end, how
           many lines the box had then)], one for each piece put in, in order. rows: how many lines the box has now.
           lines: where they are, as last seen. rect: where the box is now. left: where its text begins.
    """
    AHEAD = 1             # how many pieces the box is kept ahead of the typing that is shown
    FULL, KEPT = 0.75, 0.25   # while the old lines last, the last line is kept between a quarter and three quarters full
    PATIENCE = 0.6        # seconds a change may take to show in what the box says

    def __init__(self, feed, old, new, clock=time.perf_counter, sleep=time.sleep):
        self.feed, self.old, self.new = feed, plain(old), plain(new)
        self.clock, self.sleep = clock, sleep
        self.pieces = words(self.new)
        self.starts = [0]
        for piece in self.pieces:
            self.starts.append(self.starts[-1] + len(piece))
        self.marks, self.rows, self.rect, self.rows_were = [], 0, None, 0
        self.lines, self.left = [], 0.0   # the box's lines as last seen; where its text begins on the left
        self.in_box = 0        # characters of the answer that are in the box
        self.tail = len(self.old)   # characters of the old text still in it, after the caret
        self.changes = 0       # how many times the box was changed
        self.early = 0         # how many times the box changed its height when it should not have
        self.grown = []        # [(piece, lines before, lines after)]
        self.held = 0          # pieces that waited for the typing, not being sure to fit
        self.letter = None     # how wide a letter of the answer is, on average (found out as it goes)

    # --- what the box holds, by what was done to it
    def _expected(self):
        return self.new[:self.in_box] + self.old[len(self.old) - self.tail:]

    def _seen(self):
        """Ask the box until it says what it must hold by now. Returns what it said, or None when it does not come
        to say that in time (somebody else changed it, or it does not take the keys the way they were meant)."""
        want, end = self._expected(), self.clock() + self.PATIENCE
        while True:
            now = self.feed.look()
            if now and now.get("lines") and now.get("rect") and plain(now.get("text")) == want:
                return now
            if self.clock() > end:
                return None
            self.sleep(0.004)

    def _fill(self, now):
        return now["lines"][-1][2] - self.left

    def _note(self, now, piece, last=False):
        """The box as it is with this piece in: where the answer ends in it, how many lines it has."""
        before, self.rows, self.rect = self.rows, len(now["lines"]), tuple(now["rect"])
        self.lines = [tuple(line) for line in now["lines"]]
        end = self.feed.end_of(self.in_box) if self.in_box else None
        tops = sorted({round(line[1]) for line in now["lines"]})
        if end:
            row = min(range(len(tops)), key=lambda i: abs(tops[i] - end[0]))
            x = end[1]
        else:                    # (the box does not say where: the end of its last line, which it is once the old text is gone)
            row, x = len(tops) - 1, now["lines"][-1][2]
        self.marks.append((self.in_box, row, x, self.rows))
        if before and self.rows != before:
            if self.rows == before + 1 and self.tail == 0 and before >= self.rows_were:
                self.grown.append((piece, before, self.rows))
            elif last and self.rows < before:
                pass             # (an answer that takes fewer lines than the old text did: the box is smaller in the end)
            else:
                self.early += 1
                log.info("Convert (rising): the box went from %d to %d lines with %d of its old characters left", before, self.rows, self.tail)

    # --- one piece
    def _eat_for(self, piece, fill, wide, old_letter, last):
        """How many characters of the old text go as this piece goes in."""
        if last or not self.tail:
            return self.tail if last else 0
        letter = self.letter or 0.52 * old_letter
        high, low = weight(piece) * letter * 1.15 + 2, weight(piece) * letter * 0.85
        eat = 0
        while eat < self.tail and fill + high - eat * old_letter > self.FULL * wide:
            eat += 1
        while eat > 0 and fill + low - eat * old_letter < self.KEPT * wide:
            eat -= 1
        return eat

    def _sure(self, piece, fill, wide, old_letter):
        """Is this piece sure to fit the line the answer ends on? (Then it may go in ahead of the typing.)"""
        if self.tail:
            return True          # (the old text gives way: the box keeps its height either way)
        letter = self.letter or 0.6 * old_letter
        return fill + weight(piece) * letter * 1.15 + 2 <= wide - 1

    def run(self, typed, stop=lambda: False):
        """Put the answer in. typed(): how many characters of it the typing shows by now. stop(): True when it is to
        be given up (the user pressed Escape). Returns "done" (the box holds the answer), "stopped" (given up on the
        way: what is in the box is part answer, part old text, and the caller puts it right), "full" (the box has as
        many lines as it is followed for: the same, the caller puts the rest in), or "astray" (the box does not hold
        what it should: the caller looks at it and puts it right). Before anything is changed it may return "unfit":
        the box is not one that can be asked, and nothing was done to it."""
        first = self.feed.look()
        if (not first or not first.get("lines") or not first.get("rect") or plain(first.get("text")) != self.old
                or len(self.pieces) < 2):
            return "unfit"
        lines, rect = first["lines"], first["rect"]
        # (a box may keep a margin round its text: the text is as wide as the box less that margin on either side)
        self.left = min(line[0] for line in lines)
        wide = rect[2] - rect[0] - 2 * max(0.0, self.left - rect[0])
        self.rows = self.rows_were = len(lines)
        self.rect, self.lines = tuple(rect), [tuple(line) for line in lines]
        if wide < 60 or len({round(line[1]) for line in lines}) != len(lines) or self.rows >= MOST_ROWS:
            return "unfit"
        # how wide a character of the old text is, on average: by how much room all of it takes
        old_letter = max(1.0, ((self.rows - 1) * wide + self._fill(first)) / max(1, len(self.old)))
        if not self.feed.home():
            return "unfit"
        now = first
        for n, piece in enumerate(self.pieces):
            fill = self._fill(now)
            sure = self._sure(piece, fill, wide, old_letter)
            self.held += not sure
            due = self.starts[max(0, n - self.AHEAD)] if sure else self.starts[n]
            while typed() < due:
                if stop():
                    return "stopped"
                self.sleep(0.004)
            if stop():
                return "stopped"
            eat = self._eat_for(piece, fill, wide, old_letter, n == len(self.pieces) - 1)
            if not self.feed.change(eat, piece):
                return "stopped"
            self.changes += 1
            self.in_box += len(piece)
            self.tail -= eat
            now = self._seen()
            if now is None:
                return "astray"
            self._note(now, n, last=n == len(self.pieces) - 1)
            if self.letter is None and self.in_box >= 24 and self.marks[-1][1] == 0:
                self.letter = (self.marks[-1][2] - self.left) / weight(self.new[:self.in_box])   # how wide the letters really are
            if self.rows >= MOST_ROWS and n < len(self.pieces) - 1:
                return "full"
        return "done"


class BoxFeed(Feed):
    """A real input box: asked through the conversion's session (Windows' own way of asking any program about its
    box), changed with keys. Keys go only while the keyboard is in that very box, nobody holds a key, and ok()
    still says yes (the conversion has not been given up)."""

    def __init__(self, session, place, ok=lambda: True):
        import inputbox
        self.box, self.session, self.place, self.ok = inputbox, session, place, ok

    def look(self):
        state = self.session.box_state()
        if not state:
            return None
        text, lines, rect = state
        return {"text": text, "lines": [line for line in lines if line[2] - line[0] >= 1 and line[3] - line[1] >= 1], "rect": rect}

    def end_of(self, n):
        return self.session.box_end(n)

    def _mine(self):
        return self.ok() and self.box.focus_place() == self.place and self.session.box_focused()

    def home(self):
        if not self._mine() or not self.box.wait_keys_up(timeout=0.5) or self.box.focus_place() != self.place:
            return False
        done = self.box.caret_home()
        time.sleep(0.05)
        return done

    def change(self, eat, text):
        if not self._mine() or not self.box.wait_keys_up(timeout=0.3) or self.box.focus_place() != self.place:
            return False
        return self.box.type_over(eat, text)
