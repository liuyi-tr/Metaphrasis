"""A conversion put into the box bit by bit, so that what is above the box rises with the typing. (On unless the user
switches it off: convert_typing in config.ini, or the tray menu.)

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
a box that is no real one. Only plain running text is put in this way (see suits). A box may take some characters
for marks or commands when they are typed one by one: a piece that holds one is not typed but pasted in, in one go
(see marked, pieces).

A text of several lines goes in line for line (see Lines): each line of the answer in the place of the line it was
made from, the way one line goes in. The line ends that are in the box stay where they are, and the caret steps over
them: none is ever typed, for a line end typed into a chat box sends the message. So this is done only when the answer
has the lines the text had."""
import logging
import re
import time
import unicodedata

log = logging.getLogger("fanyi")  # only what happened is logged, never a word of the text

MOST_CHARS, MOST_WORDS = 1200, 220   # longer answers go in the usual way (this many changes to a box take too long)
MOST_ROWS = 12                       # a box is followed up to this many lines (a taller one scrolls what is in it)
# characters a box may take for something other than text when they are typed one by one: marks of a markup, the
# beginning of a mention or a command. A piece that holds one is pasted in instead
_MARKS = frozenset("@`*_~[]<>#|\\{}")
_CJK = "⺀-鿿　-〿＀-￯가-힯"
_WORD = re.compile(r"\s*(?:[%s]|[^\s%s]+)" % (_CJK, _CJK))
_NARROW, _WIDE = frozenset("iljtfrI.,;:'!| "), frozenset("mwMW")
_INVISIBLE = dict.fromkeys((0xFFFC, 0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF))
_BREAKS = re.compile(r"(\n+)")


def plain(text):
    """A text as a box reports it, for comparing: without what an empty place holds, and without the line end and the
    spaces a box may add at its end."""
    return (text or "").translate(_INVISIBLE).rstrip()


def even(text):
    """A text for comparing (see plain), the ends of its lines all written the one way, one character each."""
    return plain((text or "").replace("\r\n", "\n").replace("\r", "\n"))


def parts(text):
    """A text taken apart: (its lines that hold something, what stands between each two of them: one line end or
    several)."""
    found = _BREAKS.split(text)
    return found[0::2], found[1::2]


def kept(old, new):
    """How many characters at the beginning of a line stay as they are: what the line and its answer begin with alike
    (the mark of a list, a number, a name). They are not typed again: the caret steps over them."""
    n = 0
    while n < len(old) and n < len(new) and old[n] == new[n]:
        n += 1
    if n == len(new) and n < len(old):   # (the answer is all in the old line: its last word is typed again, and takes the rest of the old line away)
        n = len(new) - len(words(new)[-1])
    return n


def _odd(text):
    """Does the text hold a character that is two to the keyboard, or one that joins the one before it? (The arrow
    key that steps over the text, and the count kept of what is in the box, would be out by one.)"""
    return any(ord(c) > 0xFFFF or ord(c) < 0x20 or unicodedata.combining(c) or c in "\u200d\ufe0f" for c in text)


def _begins_something(new):
    """(the beginning of a list, a heading, a quotation, a command, a block of code, when put in at the beginning of
    a line: a box may make that of it however it gets there)"""
    return new[0] in "-+>/=#*" or new.startswith("```") or bool(re.match(r"\d+[.)]\s", new))


def _one(old, new):
    """(suits: one line, all of it typed)"""
    if not old.strip() or not new.strip() or old != old.strip() or new != new.strip():
        return False
    if any(c in "\r\n\t" for c in old):
        return False
    if _odd(old + new) or _begins_something(new):
        return False
    return len(new) <= MOST_CHARS and len(words(new)) <= MOST_WORDS


def _why_not(old, new):
    """Why this is not put in line for line, for the log: in numbers and kinds, never with a word of the text. ""
    when it is: as many lines in the answer as in the text, with as many line ends between each two; of each line
    only what does not stay is typed (see kept)."""
    if not old.strip() or not new.strip() or old != old.strip() or new != new.strip():
        return "the text or the answer is empty, or begins with a space or an empty line"
    (olds, old_gaps), (news, new_gaps) = parts(old), parts(new)
    if len(olds) != len(news):
        return "the text has %d line%s, the answer %d" % (len(olds), "" if len(olds) == 1 else "s", len(news))
    if [len(gap) for gap in old_gaps] != [len(gap) for gap in new_gaps]:
        return ("the lines of the answer are not as far apart as those of the text (line ends between them: %s in the text, %s in the answer)"
                % (",".join(str(len(gap)) for gap in old_gaps), ",".join(str(len(gap)) for gap in new_gaps)))
    typed = []
    for n, (was, now) in enumerate(zip(olds, news), 1):
        if not was or not now or was != was.rstrip() or now != now.rstrip():
            return "line %d of the text or of the answer ends in a space" % n
        if _odd(was + now):
            return "line %d holds a character that is two to the keyboard, or one that is no character to be typed" % n
        keep = kept(was, now)
        rest = now[keep:]
        if rest and not now[:keep].strip() and _begins_something(rest):
            return "line %d of the answer begins as a list, a heading, a quotation or a command would" % n
        typed.append(rest)
    if not any(typed):
        return "the answer is the text, letter for letter"
    chars, count = sum(len(rest) for rest in typed), sum(len(words(rest)) for rest in typed if rest)
    if chars > MOST_CHARS or count > MOST_WORDS:
        return "the answer is too long to be typed (%d characters, %d pieces)" % (chars, count)
    return ""


def _several(old, new):
    """(suits: line for line, see _why_not)"""
    return not _why_not(old, new)


def unsuited(old, new):
    """Why this conversion is not put in bit by bit (see suits), for the log; "" when it is."""
    old, new = even(old), even(new)
    return "" if _one(old, new) else _why_not(old, new)


def suits(old, new):
    """Can this conversion be put in bit by bit? Plain running text, the new one not too long, no line of it
    beginning as a list or a command would; of one line, or of several when the answer has the same lines."""
    old, new = even(old), even(new)
    return _one(old, new) or _several(old, new)


def pastes(old, new):
    """Would any piece of this conversion be pasted in, not typed (see marked)? Only what is put in counts: a mark
    that stays where it is in the box (see kept) is not."""
    old, new = even(old), even(new)
    if _one(old, new):
        return marked(new)
    return any(marked(now[kept(was, now):]) for was, now in zip(parts(old)[0], parts(new)[0]))


def job(feed, old, new, **more):
    """What puts this conversion in (see suits): a Rise for one line, Lines for several."""
    return Rise(feed, old, new, **more) if _one(even(old), even(new)) else Lines(feed, old, new, **more)


def words(text):
    """The text word by word: a word with the space before it; a Chinese, Japanese or Korean character by itself.
    Put together again they are the text, to the letter."""
    found = _WORD.findall(text)
    return found if "".join(found) == text else [text]


def differs(got, want):
    """Where a text differs from what it should be: (how many characters are the same at the beginning, how many at
    the end, what it holds between those, what should be there)."""
    head = 0
    while head < len(got) and head < len(want) and got[head] == want[head]:
        head += 1
    tail = 0
    while tail < len(got) - head and tail < len(want) - head and got[len(got) - 1 - tail] == want[len(want) - 1 - tail]:
        tail += 1
    return head, tail, got[head:len(got) - tail], want[head:len(want) - tail]


def kinds(text):
    """What kinds of characters a text is made of, and how many of each, for the log: never the characters."""
    counts = {}
    for c in text:
        kind = ("line ends" if c in "\r\n" else "spaces" if c.isspace() else "Chinese/Japanese/Korean" if re.match("[%s]" % _CJK, c)
                else "letters/digits" if c.isalnum() else "other")
        counts[kind] = counts.get(kind, 0) + 1
    return ", ".join("%s: %d" % (kind, counts[kind]) for kind in ("Chinese/Japanese/Korean", "letters/digits", "spaces", "line ends", "other")
                     if kind in counts) or "nothing"


def marked(piece):
    """Does the piece hold something a box may take for a mark or a command when it is typed one character at a
    time (the marks of a markup, the beginning of a mention, an address)? Such a piece is pasted in, not typed."""
    return "://" in piece or any(c in _MARKS for c in piece)


def pieces(text):
    """The text in the pieces it is put in by: word by word (see words); a word that is marked (see marked) together
    with the word after it, and with any marked ones between. So the caret never rests right behind a mention (a
    box would open its list of names there), and what is pasted is never an address by itself (a box may ask what
    to make of that). A marked word at the very end goes with the word before it."""
    found, out, n = words(text), [], 0
    while n < len(found):
        piece, n = found[n], n + 1
        if marked(piece):
            while n < len(found) and marked(found[n]):
                piece, n = piece + found[n], n + 1
            if n < len(found):
                piece, n = piece + found[n], n + 1
            elif out and not marked(out[-1]):
                piece = out.pop() + piece
        out.append(piece)
    return out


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
    step(count): the caret is moved so many characters on, with nothing selected (over a line end that is in the
             box, over the beginning of a line that stays as it is). True when that was sent.
    change(eat, text, paste): at the caret, in one step: the next `eat` characters are taken away and `text` is put
             in: typed, or (paste) pasted in one go. True when it was sent (the box has the keyboard, no key is
             held); nothing is sent otherwise."""

    def look(self):
        raise NotImplementedError

    def end_of(self, n):
        raise NotImplementedError

    def home(self):
        raise NotImplementedError

    def step(self, count):
        raise NotImplementedError

    def change(self, eat, text, paste=False):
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

    def __init__(self, feed, old, new, clock=time.perf_counter, sleep=time.sleep, least=2):
        self.feed, self.old, self.new = feed, plain(old), plain(new)
        self.clock, self.sleep = clock, sleep
        self.least = least     # an answer of fewer pieces is not put in this way
        self.began = None      # where the text begins on its first line, when that is not where the line begins (see Lines)
        self.pieces = pieces(self.new)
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
        self.lost = None       # when it went astray: after a piece that was "typed", or one that was "pasted"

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
                or len(self.pieces) < self.least):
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
        ahead = self.began - self.left if self.began is not None else 0.0   # (the room taken by what stands before it on its first line)
        old_letter = max(1.0, ((self.rows - 1) * wide + self._fill(first) - ahead) / max(1, len(self.old)))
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
            if not self.feed.change(eat, piece, marked(piece)):
                return "stopped"
            self.changes += 1
            self.in_box += len(piece)
            self.tail -= eat
            now = self._seen()
            if now is None:
                self.lost = "pasted" if marked(piece) else "typed"
                got, want = self.feed.look(), self._expected()
                if got and got.get("text") is not None:
                    head, tail, has, should = differs(plain(got["text"]), want)
                    where = ("its first %d characters and its last %d are as they should be; between them it holds %d (%s) where %d were to be (%s)"
                             % (head, tail, len(has), kinds(has), len(should), kinds(should)))
                else:
                    where = "it does not say what it holds, or holds something else before or after this line"
                # (in numbers and kinds only: never a word of the text)
                log.info("Convert (rising): after a piece of %d characters was %s in the place of %d old ones, the box did not come to hold what it should: %s",
                         len(piece), self.lost, eat, where)
                return "astray"
            self._note(now, n, last=n == len(self.pieces) - 1)
            if self.letter is None and self.in_box >= 24 and self.marks[-1][1] == 0:
                self.letter = (self.marks[-1][2] - self.left - ahead) / weight(self.new[:self.in_box])   # how wide the letters really are
            if self.rows >= MOST_ROWS and n < len(self.pieces) - 1:
                return "full"
        return "done"


class _Part(Feed):
    """One line of a text of several, as if it were a box of its own: what a Rise asks and does goes to the real box,
    put into the terms of that line (see Lines)."""

    def __init__(self, feed, first, after, done, rest, edge):
        """first: the first of the box's lines that this line takes up; after: how many of the box's lines come after
        it; done: all the box holds before what is typed of this line; rest: all it holds after this line; edge:
        where a line of the box ends on the right."""
        self.feed, self.first, self.after, self.done, self.rest, self.edge = feed, first, after, done, rest, edge
        self.seen = None    # all of the box, as last looked at

    def look(self):
        now = self.feed.look()
        if not now or not now.get("lines") or not now.get("rect"):
            return None
        text = even(now.get("text"))
        mine = now["lines"][self.first:len(now["lines"]) - self.after]
        if not mine or len(text) < len(self.done) + len(self.rest) or not text.startswith(self.done) or not text.endswith(self.rest):
            return {"text": None, "lines": [], "rect": now["rect"]}   # (the box holds something else before or after this line)
        self.seen = now
        left = min(line[0] for line in mine)
        return {"text": text[len(self.done):len(text) - len(self.rest)], "lines": mine, "rect": (left, now["rect"][1], self.edge, now["rect"][3])}

    def end_of(self, n):
        return self.feed.end_of(len(self.done) + n)

    def home(self):
        return True         # (the caret is where this line's text begins: Lines has put it there)

    def change(self, eat, text, paste=False):
        return self.feed.change(eat, text, paste)


class _Line(Rise):
    """(the Rise of one line of several: Lines is told of each piece that is in)"""
    noted = None

    def _note(self, now, piece, last=False):
        grown = len(self.grown)
        super()._note(now, piece, last)
        self.noted(self, len(self.grown) > grown)


class Lines:
    """A conversion of several lines put in line for line: each line of the answer in the place of the line it was
    made from, by a Rise of its own, one after the other from the top. What a line and its answer begin with alike
    stays (see kept), and so do the line ends that are in the box: the caret steps over them. Nothing is done in a
    line before the typing that is shown has got to it.

    run() is as Rise's, and so is what it has for whoever shows the typing (new, marks, rows, lines, rect, left),
    all in terms of the whole box. Each of its marks holds one thing more, last: (the first and the last of the box's
    lines that the line being typed takes up now, the first of the lines there were at the beginning that it took up
    then, how many those were, where it begins on the left)."""

    def __init__(self, feed, old, new, clock=time.perf_counter, sleep=time.sleep):
        self.feed, self.clock, self.sleep = feed, clock, sleep
        self.old, self.new = even(old), even(new)   # (from run() on: as the box writes them, with its own line ends between the lines)
        self.olds, self.news = parts(self.old)[0], parts(self.new)[0]
        self.marks, self.rows, self.rect, self.rows_were = [], 0, None, 0
        self.lines, self.left = [], 0.0
        self.in_box, self.tail = 0, len(self.old)
        self.changes = self.early = self.held = 0
        self.grown = []        # [(line of the text, lines of the box before, after)]
        self.letter = None
        self.lost = None       # (as Rise's)

    def _row(self, top):
        return min(range(len(self.lines)), key=lambda i: abs(self.lines[i][1] - top))

    @staticmethod
    def _unfit(why):
        log.info("Convert (rising): several lines are not put in line for line here: %s", why)   # (numbers only, never a word of the text)
        return "unfit"

    def run(self, typed, stop=lambda: False):
        first = self.feed.look()
        if not first or not first.get("lines") or not first.get("rect"):
            return self._unfit("the box does not say what it holds, or where its lines are")
        # (a box that writes a line end as two characters: it is not known how it counts them when asked where its
        # first n characters end)
        if "\r\n" in (first.get("text") or ""):
            return self._unfit("the box writes a line end as two characters")
        held = even(first.get("text"))
        box, gaps = parts(held)
        lines, rect = first["lines"], first["rect"]
        if box != self.olds or len(self.olds) != len(self.news):
            return self._unfit("the box holds %d lines of text (%d characters), %d (%d characters) were taken from it, the answer has %d"
                               % (len(box), len(held), len(self.olds), len(self.old), len(self.news)))
        if len({round(line[1]) for line in lines}) != len(lines) or len(lines) >= MOST_ROWS:
            return self._unfit("the box is %d lines tall (%d of them told apart)" % (len(lines), len({round(line[1]) for line in lines})))
        self.old, self.new = held, "".join(line + gap for line, gap in zip(self.news, gaps + [""]))
        self.tail = len(self.old)
        self.left = min(line[0] for line in lines)
        edge = rect[2] - max(0.0, self.left - rect[0])
        self.rows = self.rows_were = len(lines)
        self.rect, self.lines = tuple(rect), [tuple(line) for line in lines]
        floor = 0    # the first of the box's lines that is not taken up by a line of the text that is done
        for i, (was, now) in enumerate(zip(self.olds, self.news)):
            keep, gap = kept(was, now), len(gaps[i - 1]) if i else 0
            while typed() < self.in_box:     # the caret does not leave a line before the typing has got to its end
                if stop():
                    return "stopped"
                self.sleep(0.004)
            if stop():
                return "stopped"
            if self.rows >= MOST_ROWS:
                return "full"
            # which of the box's lines this line takes up now: from where its first character is to where its last is
            begins, ends = self.feed.end_of(self.in_box + gap + 1), self.feed.end_of(self.in_box + gap + len(was))
            if not begins or not ends:
                return "astray" if self.changes else "unfit"
            top, bottom = self._row(begins[0]), self._row(ends[0])
            if top < floor or bottom < top:
                # (it would begin on a line of the box that the line before it takes up: the box does not count its
                # line ends the way it writes them, and nothing can be gone by)
                log.info("Convert (rising): line %d of the text is said to take up lines %d to %d of the box, after %d that are done", i + 1, top, bottom, floor)
                return "astray" if self.changes else "unfit"
            after, left = len(self.lines) - 1 - bottom, self.lines[top][0]
            span = (top, bottom, top - (len(self.lines) - self.rows_were), bottom - top + 1, left)
            if not i and not self.feed.home():
                return "unfit"
            if gap + keep and not self.feed.step(gap + keep):
                return "stopped" if i else "unfit"
            self.in_box, self.tail = self.in_box + gap + keep, self.tail - gap - keep
            start = self.feed.end_of(self.in_box) if keep else None      # where what stays of the line ends
            if gap + keep:
                self.marks.append((self.in_box, self._row(start[0]) if start else top, start[1] if start else left, self.rows, span))
            floor = bottom + 1
            if not was[keep:] and not now[keep:]:
                continue                     # (a line that stays as it is)
            part = _Part(self.feed, top, after, self.new[:self.in_box], self.old[len(self.old) - self.tail + len(was) - keep:], edge)
            line = _Line(part, was[keep:], now[keep:], clock=self.clock, sleep=self.sleep, least=1)
            line.letter, line.began = self.letter, start[1] if start else None
            base, tail, full = self.in_box, self.tail, []

            def noted(line, grew, part=part, base=base, tail=tail, span=span, i=i):
                self.lines = [tuple(each) for each in part.seen["lines"]]
                self.rows, self.rect = len(self.lines), tuple(part.seen["rect"])
                self.in_box, self.tail = base + line.in_box, tail - (len(line.old) - line.tail)
                chars, row, x, _ = line.marks[-1]
                self.marks.append((base + chars, span[0] + row, x, self.rows, (span[0], self.rows - 1 - part.after) + span[2:]))
                if grew:
                    self.grown.append((i, self.rows - 1, self.rows))

            def halt():
                if stop():
                    return True
                if self.rows >= MOST_ROWS:
                    full.append(True)
                return bool(full)

            line.noted = noted
            how = line.run(lambda: typed() - base, halt)
            self.in_box, self.tail = base + line.in_box, tail - (len(line.old) - line.tail)
            self.changes, self.early, self.held = self.changes + line.changes, self.early + line.early, self.held + line.held
            self.letter, self.lost = line.letter or self.letter, line.lost
            floor = len(self.lines) - after
            if how == "stopped" and full:
                how = "full"
            if how == "unfit":
                how = "astray" if self.changes else "unfit"
            if how != "done":
                return how
        return "done"


class BoxFeed(Feed):
    """A real input box: asked through the conversion's session (Windows' own way of asking any program about its
    box), changed with keys. Keys go only while the keyboard is in that very box, nobody holds a key, and ok()
    still says yes (the conversion has not been given up).

    A piece that is pasted in goes by way of the clipboard (owner: the window of ours that may write to it). What
    the clipboard held is taken first and put back by close(), unless something else has been copied meanwhile."""

    SETTLE = 0.8    # seconds a box is given to take a piece pasted into it, before the clipboard is changed again

    def __init__(self, session, place, ok=lambda: True, owner=None):
        import inputbox
        self.box, self.session, self.place, self.ok, self.owner = inputbox, session, place, ok, owner
        self.kept = self.mine = None    # what the clipboard held; its count when the last piece of ours was put on it
        self.pasted_at = 0.0            # ... and when that was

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

    def step(self, count):
        if not self._mine() or not self.box.wait_keys_up(timeout=0.3) or self.box.focus_place() != self.place:
            return False
        done = self.box.caret_on(count)
        time.sleep(0.05)   # (a box built on a web page takes note of where its caret is a moment after it was moved: what is pasted next must find it there)
        return done

    def change(self, eat, text, paste=False):
        if not self._mine() or not self.box.wait_keys_up(timeout=0.3) or self.box.focus_place() != self.place:
            return False
        if not paste:
            return self.box.type_over(eat, text)
        try:
            if self.mine is None or self.box.sequence() != self.mine:   # the first such piece, or something has been copied since the last
                self.kept = self.box.snapshot(self.owner)
                if self.kept is None:
                    return False                                       # (what is on the clipboard could not be put back afterwards)
            self.box.set_clipboard_text(text, self.owner, passing=True)
            self.mine, self.pasted_at = self.box.sequence(), time.perf_counter()
        except OSError:
            return False
        return self.box.paste_over(eat)

    def close(self, sure=True):
        """What the clipboard held before is put back (when a piece of ours is the last thing put on it). sure: every
        piece was seen to be in the box. If not, the box may still be about to take the last one: it is given a
        moment first, for it would take whatever is on the clipboard when it gets to it."""
        if self.mine is not None:
            if not sure:
                time.sleep(max(0.0, self.pasted_at + self.SETTLE - time.perf_counter()))
            if self.box.sequence() == self.mine:
                self.box.restore(self.kept, self.owner)
        self.mine = None
