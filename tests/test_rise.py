"""A conversion put into the box bit by bit (rise.py; a trial, off unless switched on).

What is checked here is the part that decides what goes into the box when: against a box that is no real one. It lays
its text out the way an input box does (words are kept whole, Chinese breaks anywhere, a line is as wide as the box
happens to be, the box grows upwards), says what it holds only a moment after it was changed, and can be asked the
few things a real box can be asked. No key is pressed and nothing is shown."""
from _app import APP

import re

import rise

PITCH = 21


def width(c):
    """How wide a character is in this box: not what rise.py assumes of it (each some way off, by its own amount)."""
    base = 15.0 if "⺀" <= c <= "￯" else 4.0 if c in "iljtfrI.,;:'!| " else 12.5 if c in "mwMW" else 9.6 if c.isupper() else 7.6
    return base if base == 15.0 else base * (0.86 + 0.28 * ((ord(c) * 37) % 11) / 10)


class Box(rise.Feed):
    def __init__(self, text, wide=486, late=2, lines=True, margin=0, end="\n"):
        self.text, self.wide, self.caret, self.late, self.says_lines, self.margin = text, wide, len(text), late, lines, margin
        self.left, self.bottom, self.end = 100, 600, end   # (end: how this box writes the end of a line when it says its text)
        self.waiting, self.shown = 0, text   # (what it says it holds lags behind what it holds, for a few askings)
        self.heights, self.changes, self.steps, self.keyboard = [len(self.lay(text)[0])], [], [], True

    def lay(self, text):
        """[(left, top, right, bottom)] for each line, and the place of each character: (line, left, right). A line
        end in the text ends the line there (it stands at the end of its line, taking no room); a line with nothing
        on it is a line all the same."""
        places, x, line = [], 0.0, 0
        for piece in re.findall(r"\n|[^\S\n]|[⺀-￯]|[^\s⺀-￯]+", text):
            if piece == "\n":
                places.append((line, x, x))
                x, line = 0.0, line + 1
                continue
            w = sum(width(c) for c in piece)
            if not piece.isspace() and x > 0 and x + w > self.wide:
                x, line = 0.0, line + 1
            for c in piece:
                places.append((line, x, x + width(c)))
                x += width(c)
        rows = line + 1
        top = self.bottom - rows * PITCH
        ends = [max((r for l, _, r in places if l == i), default=0.0) for i in range(rows)]
        return [(self.left, top + i * PITCH, self.left + ends[i], top + (i + 1) * PITCH) for i in range(rows)], places

    def look(self):
        if self.waiting:
            self.waiting -= 1
        else:
            self.shown = self.text
        lines, _ = self.lay(self.shown)
        # (as a real box is heard: a line with nothing on it has no place of its own among the lines)
        return {"text": self.shown.replace("\n", self.end) + self.end, "lines": [l for l in lines if l[2] > l[0]] if self.says_lines else [],
                "rect": (self.left - self.margin, lines[0][1] - self.margin, self.left + self.wide + self.margin, self.bottom + self.margin)}

    def end_of(self, n):
        lines, places = self.lay(self.shown)
        line, _, right = places[n - 1]
        return lines[line][1], self.left + right

    def home(self):
        self.caret = 0
        return True

    def step(self, count):
        if not self.keyboard:
            return False
        self.caret += count
        self.steps.append(count)
        return True

    def change(self, eat, text):
        if not self.keyboard:
            return False
        assert "\n" not in text and "\n" not in self.text[self.caret:self.caret + eat], "a line end was typed, or taken away"
        self.text = self.text[:self.caret] + text + self.text[self.caret + eat:]
        self.caret += len(text)
        self.waiting = self.late
        self.changes.append((eat, text))
        self.heights.append(len(self.lay(self.text)[0]))
        return True


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


ZH = "今天把这个小工具从头到尾检查了一遍，截图翻译和输入框转换都试了很多种情况。有问题的地方先写测试再修，修完全部测试通过才算数。接下来打算先用几天，确认稳定了再上传新版本。"
EN = ("Today I went through this little tool from start to finish and tried lots of cases for screenshot translation and input box "
      "conversion. Where there were problems, I wrote tests first and then fixed them. It only counts once all tests pass after the fix. "
      "Next I'm planning to use it for a few days first, and upload the new version once I've confirmed it's stable.")


def put(old, new, wide=486, late=2, typed=None, margin=0, **more):
    box, clock = Box(old, wide, late, margin=margin), Clock()
    job = rise.Rise(box, old, new, clock=clock, sleep=clock.sleep)
    how = job.run(typed or (lambda: 10 ** 6), **more)
    return how, job, box


# 1 ---- Chinese into English, in boxes of several widths: the box keeps its height while the typing is within the lines
# it had, then grows by one line at a time; in the end it holds the answer, laid out as when put in at once
for wide in (486, 646, 380, 300, 900):
    how, job, box = put(ZH, EN, wide)
    were, final = box.heights[0], len(box.lay(EN)[0])
    assert how == "done" and box.text == EN, (wide, how, box.text[:40])
    assert job.early == 0, (wide, "the box changed its height when it should not have", box.heights)
    steps = [b - a for a, b in zip(box.heights, box.heights[1:]) if b != a]
    assert all(step == 1 for step in steps) and box.heights[-1] == final and len(steps) == final - were, (wide, were, final, steps)
    assert box.lay(box.text)[0] == box.lay(EN)[0]
    assert [g[1:] for g in job.grown] == [(n, n + 1) for n in range(were, final)], (wide, job.grown)
    # (where the answer ends is noted for every piece, further on each time)
    assert len(job.marks) == len(job.pieces) and [m[0] for m in job.marks] == job.starts[1:], wide
    assert all(b[1] > a[1] or (b[1] == a[1] and b[2] > a[2]) for a, b in zip(job.marks, job.marks[1:])), wide
# (a box that keeps a margin round its text: the text is that much narrower than the box says it is)
how, job, box = put(ZH, EN, 486, margin=9)
assert how == "done" and box.text == EN and job.early == 0 and [g[1:] for g in job.grown] == [(n, n + 1) for n in range(box.heights[0], box.heights[-1])], (how, job.early, job.grown)
print("1 OK a longer answer: the box keeps its height within its old lines, then grows a line at a time, whatever its width")

# 2 ---- no line of the box is ever broken by anything but the box: every change is the old text taken away at the caret
# and a whole word put in; what the box held at each step was part answer, part old text, to the letter
how, job, box = put(ZH, EN)
text, caret = ZH, 0
for eat, piece in box.changes:
    assert piece and "\n" not in piece and 0 <= eat <= len(text) - caret
    text = text[:caret] + piece + text[caret + eat:]
    caret += len(piece)
    assert text == EN[:caret] + ZH[len(ZH) - (len(text) - caret):]
assert text == EN and "".join(piece for _, piece in box.changes) == EN
print("2 OK each change takes old text away at the caret and puts a whole word in; nothing else is ever sent")

# 3 ---- a word that is sure to fit goes in one word ahead of the typing; one that may not fit waits until the typing has
# reached it: the box grows when the typing is at the end of the line, not before
shown = {"n": 0}
box, clock = Box(ZH, 486), Clock()
job = rise.Rise(box, ZH, EN, clock=clock, sleep=clock.sleep)
real_change = box.change


def change(eat, piece):
    n = len(box.changes)
    before = len(box.lay(box.text)[0])
    done = real_change(eat, piece)
    grew = len(box.lay(box.text)[0]) > before
    # (the typing shows a character every 15 ms of this clock)
    assert shown_now() >= job.starts[max(0, n - 1)], ("put in more than a word ahead of the typing", n, shown_now())
    if grew:
        assert shown_now() >= job.starts[n], ("the box grew before the typing had reached the end of the line", n, shown_now())
    return done


def shown_now():
    return int(clock.now / 0.015)


box.change = change
assert job.run(shown_now) == "done" and box.text == EN and job.early == 0
assert job.held >= len(job.grown) >= 2 and job.held <= len(job.grown) + 4, (job.held, len(job.grown))
print("3 OK the box is a word ahead of the typing, and grows only when the typing has reached the end of its line")

# 4 ---- an answer that takes fewer lines than the old text (English into Chinese): the box keeps its height all the way
# and is smaller only in the end
how, job, box = put(EN, ZH, 486)
assert how == "done" and box.text == ZH and job.early == 0, (how, job.early, box.heights)
assert set(box.heights[:-1]) == {box.heights[0]} and box.heights[-1] == len(box.lay(ZH)[0]) < box.heights[0], box.heights
# ... and one line into several
how, job, box = put("明天下午三点开会，记得带上合同。", EN, 486)
assert how == "done" and box.text == EN and job.early == 0 and box.heights[0] == 1 and box.heights[-1] == len(box.lay(EN)[0]), box.heights
print("4 OK a shorter answer keeps the box's height until the end; a single line grows line by line")

# 5 ---- given up on the way (Escape), or the keyboard gone from the box: it stops at once, and says so; what the box
# holds then is the answer so far and the rest of the old text
count = {"n": 0}


def stop():
    count["n"] += 1
    return count["n"] > 40


how, job, box = put(ZH, EN, stop=stop)
assert how == "stopped" and 0 < job.in_box < len(EN) and box.text == EN[:job.in_box] + ZH[len(ZH) - job.tail:], (how, job.in_box)
box, clock = Box(ZH), Clock()
job = rise.Rise(box, ZH, EN, clock=clock, sleep=clock.sleep)
real = box.change
box.change = lambda eat, piece: (len(box.changes) < 12 and real(eat, piece))
assert job.run(lambda: 10 ** 6) == "stopped" and len(box.changes) == 12 and box.text == EN[:job.in_box] + ZH[len(ZH) - job.tail:]
print("5 OK given up on the way, or the keyboard gone: it stops at once")

# 6 ---- the box does not hold what it should (somebody typed into it meanwhile): "astray", and nothing more is sent
box, clock = Box(ZH), Clock()
job = rise.Rise(box, ZH, EN, clock=clock, sleep=clock.sleep)
real = box.change


def meddled(eat, piece):
    done = real(eat, piece)
    if len(box.changes) == 9:
        box.text = box.text[:3] + "x" + box.text[3:]      # (a key of the user's own)
    return done


box.change = meddled
assert job.run(lambda: 10 ** 6) == "astray" and len(box.changes) == 9
print("6 OK a box that does not hold what it should is left alone from then on")

# 7 ---- a box that does not say where its lines are, or does not hold the text that was taken from it: nothing is done
for box, old in ((Box(ZH, lines=False), ZH), (Box(ZH + "！"), ZH)):
    clock = Clock()
    assert rise.Rise(box, old, EN, clock=clock, sleep=clock.sleep).run(lambda: 10 ** 6) == "unfit" and box.changes == []
# ... and a box is followed only up to so many lines (a taller one scrolls what is in it): "full", with the answer so
# far and the rest of the old text in it, for the caller to put the rest in
how, job, box = put(ZH, EN + " " + EN, 300)
assert how == "full" and job.rows == rise.MOST_ROWS and box.text == (EN + " " + EN)[:job.in_box] + ZH[len(ZH) - job.tail:], (how, job.rows)
box, clock = Box(EN, 200), Clock()
assert len(box.lay(EN)[0]) >= rise.MOST_ROWS and rise.Rise(box, EN, ZH, clock=clock, sleep=clock.sleep).run(lambda: 10 ** 6) == "unfit" and box.changes == []
print("7 OK a box that cannot be asked, or has changed since, is not touched; one that is tall already neither")

# 8 ---- only plain running text in one paragraph goes in this way: a line break typed into a chat box sends the
# message, and a box may take some characters for commands or marks when they are typed
assert rise.suits(ZH, EN) and rise.suits(EN, ZH) and rise.suits("好的", "OK, got it.")
for old, new in ((ZH, "First line.\nSecond line."), (ZH, "Ask @someone about it."), (ZH, "Use the `config.ini` file."), (ZH, "It is *very* good."),
                 (ZH, "- one thing"), (ZH, "/help me"), (ZH, "1. first"), (ZH, "See https://example.com now"), (ZH, "a\tb"), ("第一行\n第二行", EN),
                 (ZH, ""), ("", EN), (ZH, "word " * 400), (ZH, "Well done \U0001F600"), ("好的\U0001F44D", EN), (ZH, "cafe\u0301 is open")):
    assert not rise.suits(old, new), (old[:12], new[:24])
assert "".join(rise.words(EN)) == EN and "".join(rise.words(ZH)) == ZH and rise.words("好的 OK 了") == ["好", "的", " OK", " 了"]
print("8 OK only plain running text in one paragraph is put in this way")

# 9 ---- a text of several lines: each line of the answer is put in the place of the line it was made from, a word at a
# time. The line ends that are in the box stay where they are and the caret steps over them: none is ever typed (in a
# chat box that would send the message) and none is ever taken away. The box grows a line at a time as before
ZHS = ["今天把这个小工具从头到尾检查了一遍，截图翻译和输入框转换都试了很多种情况。", "有问题的地方先写测试再修，修完全部测试通过才算数。",
       "接下来打算先用几天，确认稳定了再上传新版本。"]
ENS = ["Today I went through this little tool from start to finish and tried lots of cases for screenshot translation and input box conversion.",
       "Where there were problems, I wrote tests first and then fixed them. It only counts once all tests pass after the fix.",
       "Next I'm planning to use it for a few days first, and upload the new version once I've confirmed it's stable."]


def lines_put(in_box, old, new, wide=486, typed=None, **more):
    box, clock = Box(in_box, wide, **more), Clock()
    job = rise.job(box, old, new, clock=clock, sleep=clock.sleep)
    return job.run(typed or (lambda: 10 ** 6)), job, box


assert isinstance(rise.job(Box(ZH), ZH, EN), rise.Rise) and not isinstance(rise.job(Box(ZH), ZH, EN), rise.Lines)   # (one line: as before)
for gap in ("\n", "\n\n"):
    old, new = gap.join(ZHS), gap.join(ENS)
    assert rise.suits(old, new)
    for wide in (486, 646, 380, 900):
        how, job, box = lines_put(old, old, new, wide)
        assert isinstance(job, rise.Lines) and how == "done" and box.text == new, (wide, how, box.text[:60])
        assert job.early == 0, (wide, "the box changed its height when it should not have", box.heights)
        steps = [b - a for a, b in zip(box.heights, box.heights[1:]) if b != a]
        assert all(step == 1 for step in steps) and len(steps) == box.heights[-1] - box.heights[0] and box.heights[-1] == len(box.lay(new)[0]), (wide, steps)
        assert steps or wide == 900, wide                                    # (in the widest box each line of the answer has room on one line)
        assert len(job.grown) == len(steps) and box.lay(box.text)[0] == box.lay(new)[0]
        assert box.steps == [len(gap)] * 2, box.steps                       # (the caret stepped over each line end, and over nothing else)
        assert "".join(piece for _, piece in box.changes) == "".join(ENS)
        # (where the answer ends is noted all the way, further on each time, to the end of all of it)
        assert all(b[0] > a[0] for a, b in zip(job.marks, job.marks[1:])) and job.marks[-1][0] == len(new) == job.in_box and job.tail == 0, wide
        assert job.new == new and job.rows == len(job.lines) == len([l for l in box.lay(new)[0] if l[2] > l[0]])
# the text as it was copied may write its line ends otherwise than the box says them (two characters for one; an empty
# line between two paragraphs where the box has none): the lines are the same, and the box's own line ends stay
for old, new in (("\r\n".join(ZHS), "\r\n".join(ENS)), ("\n\n".join(ZHS), "\n\n".join(ENS))):
    how, job, box = lines_put("\n".join(ZHS), old, new)
    assert how == "done" and box.text == "\n".join(ENS) and job.early == 0 and box.steps == [1, 1], (how, box.text[:60], box.steps)
how, job, box = lines_put("\n".join(ZHS), "\n".join(ZHS), "\n".join(ENS), end="\r")       # (a box that writes its line ends the other way)
assert how == "done" and box.text == "\n".join(ENS) and job.early == 0
how, job, box = lines_put("\n".join(ZHS), "\n".join(ZHS), "\n".join(ENS), end="\r\n")     # (as two characters: it is not known how such a box counts them)
assert how == "unfit" and box.changes == [] and box.text == "\n".join(ZHS)
# ... a box that holds other lines than were taken from it is not touched
how, job, box = lines_put("\n".join(ZHS[:2] + ["别的内容"]), "\n".join(ZHS), "\n".join(ENS))
assert how == "unfit" and box.changes == []
# English into Chinese: each line is smaller in the end, the box never taller on the way
how, job, box = lines_put("\n".join(ENS), "\n".join(ENS), "\n".join(ZHS))
assert how == "done" and box.text == "\n".join(ZHS) and job.early == 0 and max(box.heights) == box.heights[0] and box.heights[-1] == len(box.lay("\n".join(ZHS))[0]), box.heights
print("9 OK several lines: each goes in in its place, a word at a time; the line ends of the box stay and are never typed")

# 10 ---- what a line and its answer begin with alike is not typed again: the mark of a list, a number, a name. The
# caret steps over it. So such marks never go through the keyboard (a box may take them for commands when typed)
old = "要点如下：\n* 第一条说明文字\n* 第二条说明文字，稍微长一些，一直写到这一行的后半段为止。\n1. 好的\nconfig.ini\n  缩进的一行"
new = "The key points:\n* The first note\n* The second note, a bit longer, written all the way to the second half of this line.\n1. OK\nconfig.ini\n  An indented line"
assert rise.suits(old, new) and rise.kept("* 第一条", "* The first") == 2 and rise.kept("好的", "OK") == 0
how, job, box = lines_put(old, old, new)
assert how == "done" and box.text == new and job.early == 0, (how, box.text)
assert box.steps == [3, 3, 4, 11, 3], box.steps                                  # (each line end, with what is kept after it; the fifth line is kept whole)
assert "".join(piece for _, piece in box.changes) == "The key points:" + "The first note" + "The second note, a bit longer, written all the way to the second half of this line." + "OK" + "An indented line"
assert job.marks[-1][0] == len(new)
# (an answer line that is all in the old one: its last word is typed again, and the rest of the old line goes with it)
assert rise.kept("好的 OK 知道了", "好的 OK") == 2
how, job, box = lines_put("第一行\n好的 OK 知道了", "第一行\n好的 OK 知道了", "Line one\n好的 OK")
assert how == "done" and box.text == "Line one\n好的 OK", box.text
print("10 OK what a line and its answer begin with alike stays: the caret steps over it, and it is never typed")

# 11 ---- nothing is done in a line before the typing that is shown has got to it; within a line the box is a word
# ahead as before, and it grows only when the typing has reached the end of the line
old, new = "\n".join(ZHS), "\n".join(ENS)
box, clock = Box(old, 486), Clock()
job = rise.job(box, old, new, clock=clock, sleep=clock.sleep)
real_change, real_step, state = box.change, box.step, {"first": True, "last": 0}


def shown_now():
    return int(clock.now / 0.015)


def step(count):
    assert shown_now() >= box.caret, ("the caret left a line before the typing had got to its end", box.caret, shown_now())
    state["first"] = True
    return real_step(count)


def change(eat, piece):
    before = len(box.lay(box.text)[0])
    at = box.caret
    done = real_change(eat, piece)
    if state["first"]:
        assert shown_now() >= at, ("a line was begun before the typing had got to it", at, shown_now())
    else:
        assert shown_now() >= at - state["last"], ("put in more than a word ahead of the typing", at, shown_now())
    if len(box.lay(box.text)[0]) > before:
        assert shown_now() >= at, ("the box grew before the typing had reached the end of the line", at, shown_now())
    state["first"], state["last"] = False, len(piece)
    return done


box.change, box.step = change, step
assert job.run(shown_now) == "done" and box.text == new and job.early == 0 and len(job.grown) >= 2
print("11 OK no line is begun before the typing has got to it; the box grows when the typing is at the end of a line")

# 12 ---- for whoever shows the typing: with each note, which of the box's lines the line being typed takes up now,
# and which of the lines that were there at first it took up then (those are what the old text is shown on)
how, job, box = lines_put(old, old, new)
first_rows, row = [], 0
for line in ZHS:                                   # the first line each paragraph took up at first, and how many
    count = len(box.lay(line)[0])
    first_rows.append((row, count))
    row += count
olds, firsts = [], []
for chars, row, x, rows, span in job.marks:
    first, last, old_first, old_rows, left = span
    assert first <= row <= last < rows and left == box.left, (row, span, rows)
    if (old_first, old_rows) not in olds:
        olds.append((old_first, old_rows))
    firsts.append(first)
assert olds == first_rows and firsts == sorted(firsts) and firsts[0] == 0, (olds, first_rows)
print("12 OK each note says which lines of the box the line being typed takes up, and which it took up at first")

# 13 ---- given up on the way, the keyboard gone, somebody else's key in the box, a box as tall as it is followed for:
# as with one line. What the box holds then is the answer so far and the rest of the old text, line ends and all
count = {"n": 0}


def stop():
    count["n"] += 1
    return count["n"] > 30


box, clock = Box(old), Clock()
job = rise.job(box, old, new, clock=clock, sleep=clock.sleep)
how = job.run(lambda: 10 ** 6, stop)
assert how == "stopped" and len(ENS[0]) < job.in_box < len(new) and box.text == job.new[:job.in_box] + job.old[len(job.old) - job.tail:], (how, job.in_box)
box, clock = Box(old), Clock()
job = rise.job(box, old, new, clock=clock, sleep=clock.sleep)
real = box.step
box.step = lambda n: False                               # (the keyboard is gone when the caret is to leave the first line)
assert job.run(lambda: 10 ** 6) == "stopped" and box.text == job.new[:job.in_box] + job.old[len(job.old) - job.tail:] and job.in_box == len(ENS[0])
box, clock = Box(old), Clock()
job = rise.job(box, old, new, clock=clock, sleep=clock.sleep)
real = box.change


def meddled(eat, piece):
    done = real(eat, piece)
    if len(box.changes) == 30:
        box.text = box.text[:3] + "x" + box.text[3:]
    return done


box.change = meddled
assert job.run(lambda: 10 ** 6) == "astray" and len(box.changes) == 30
class Odd(Box):   # a box that counts a line end otherwise than it writes it, when asked where its first n characters end
    def end_of(self, n):
        return Box.end_of(self, max(1, n - self.shown[:n].count("\n")))


box, clock = Odd(old), Clock()
job = rise.job(box, old, new, clock=clock, sleep=clock.sleep)
# (what it says of the second line does not fit what is known of the first: nothing more is done to it)
assert job.run(lambda: 10 ** 6) == "astray" and box.steps == [] and job.in_box == len(ENS[0]) and box.text == job.new[:job.in_box] + job.old[len(job.old) - job.tail:]
how, job, box = lines_put("\n".join(ZHS), "\n".join(ZHS), "\n".join(e + " " + e for e in ENS), 300)
assert how == "full" and job.rows >= rise.MOST_ROWS and box.text == job.new[:job.in_box] + job.old[len(job.old) - job.tail:], (how, job.rows)
print("13 OK several lines given up on the way, or gone astray, or grown as tall as a box is followed for: as with one line")

# 14 ---- which texts of several lines go in this way: as many lines in the answer as in the text, with the empty lines
# in the same places; nothing to be typed that a box could take for a mark or a command
for old, new in (("第一行\n第二行", "Line one\nLine two"), ("第一行\r\n\r\n第二行", "Line one\r\n\r\nLine two"), ("- 第一条\n- 第二条", "- First\n- Second"),
                 ("1. 好\n2. 行", "1. Good\n2. Fine"), ("# 标题\n正文一行", "# Heading\nA line of text")):
    assert rise.suits(old, new), (old, new)
for old, new in (("第一行\n第二行", "Line one"), ("第一行\n第二行", "Line one\nLine two\nLine three"), ("第一行\n\n第二行", "Line one\nLine two"),
                 ("第一行\n第二行", "Line one\n- Line two"), ("第一行\n第二行", "Line one\nAsk @someone"), ("第一行\n第二行", "Line one\nUse `this`"),
                 ("第一行\n第二行", "Line one \nLine two"), ("第一行\n第二行\t表", "Line one\nLine two"), ("第一行\n第二行", "第一行\n第二行"),
                 ("* 第一条\n第二行", "* *First*\nLine two"), ("第一行\n第二行", "Line one\nWell done \U0001F600")):
    assert not rise.suits(old, new), (old, new)
print("14 OK several lines go in this way when the answer has the same lines, and nothing in it has to be typed that a box could take for a mark")
print("ALL OK")
