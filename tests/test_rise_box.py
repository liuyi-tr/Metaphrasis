"""A conversion put into the box bit by bit: the questions asked of a real box, and the keys that change it.

The box here is a real one: a rich edit control of this check's own, far off the screen, asked through Windows' own
automation, the way any program's box is asked (all its text and its lines in one go; where its first n characters
end). It never has the keyboard and no key is pressed: the control is changed by messages to it, and the keys the
program would send are only looked at as a list. The control is made so that Windows never makes it the window in
front: whoever is at the computer goes on typing where they were (the first version of this check took the keyboard
from them for its few seconds; that is checked for now)."""
from _app import APP

import ctypes
import threading
import time
from ctypes import wintypes

import inputbox
import rise

u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
u.CreateWindowExW.restype = wintypes.HWND
u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                              wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u.SendMessageW.restype = ctypes.c_ssize_t
u.GetForegroundWindow.restype = wintypes.HWND
k.GetModuleHandleW.restype = wintypes.HINSTANCE
ctypes.WinDLL("Msftedit.dll")   # (the rich edit control: one that says where its lines are)
ZH = "今天把这个小工具从头到尾检查了一遍，截图翻译和输入框转换都试了很多种情况。有问题的地方先写测试再修，修完全部测试通过才算数。"
EN = ("Today I went through this little tool from start to finish and tried lots of cases for screenshot translation and input box "
      "conversion. Where there were problems, I wrote tests first and then fixed them. It only counts once all tests pass after the fix.")

# 1 ---- the keys for one change, as a list: the old characters taken away with the Delete key, one press for each, the
# new ones typed as themselves. Nothing that is no character to be typed is ever in it: a line end would send the message in a chat program
keys = inputbox.typing(2, "ab")
assert keys == [(0x2E, 0, 1), (0x2E, 0, 3), (0x2E, 0, 1), (0x2E, 0, 3), (0, 97, 4), (0, 97, 6), (0, 98, 4), (0, 98, 6)], keys
# (The old characters are not selected and typed over. A box shows what is selected in a colour of its own, and that
# colour reaches a little higher than the line as the box reports it: seen on film, in a browser's box, as a thin blue
# line that stood above the words being typed for a frame, again and again. With nothing selected there is nothing to show)
assert not any(key in (0x10, 0x25, 0x27) for key, _, _ in inputbox.typing(9, "word")), "something is selected, or the caret is moved, for a piece that is typed"
assert inputbox.typing(0, "好") == [(0, ord("好"), 4), (0, ord("好"), 6)] and inputbox.typing(0, "") == []
for bad in ("a\nb", "a\rb", "a\tb", "\x1b", "\x7f", "\U0001F600"):
    assert inputbox.typing(0, bad) is None and inputbox.type_over(0, bad) is False, repr(bad)
assert inputbox.typing(-1, "a") is None
# (and the keys that only move the caret on, over what stays in the box: the Right arrow, with nothing held)
assert inputbox.steps(2) == [(0x27, 0, 1), (0x27, 0, 3), (0x27, 0, 1), (0x27, 0, 3)] and inputbox.steps(0) == []
# (and the keys for a piece that is pasted in: the old characters taken away with the Delete key, one press for each,
# then Ctrl+V. Not pasted over a selection: in the first real box this was tried in, the paste came before the box had
# taken note of the selection just made, and went in beside the old characters instead of in their place)
assert inputbox.pasting(2) == [(0x2E, 0, 1), (0x2E, 0, 3), (0x2E, 0, 1), (0x2E, 0, 3), (0x11, 0, 0), (0x56, 0, 0), (0x56, 0, 2), (0x11, 0, 2)]
assert inputbox.pasting(0) == [(0x11, 0, 0), (0x56, 0, 0), (0x56, 0, 2), (0x11, 0, 2)] and inputbox.pasting(-1) is None
assert not any(key == 0x10 for key, _, _ in inputbox.pasting(5)), "Shift is held for a piece that is pasted in"
print("1 OK the keys for one change: old characters stepped over, new ones typed as themselves; never a line end, a tab or a control character")

made, stop = {}, threading.Event()
in_front = u.GetForegroundWindow()


def window():
    # (never to be activated, and shown without being activated: the keyboard stays where it is)
    made["box"] = u.CreateWindowExW(0x08000000 | 0x80, "RICHEDIT50W", "", 0x80000000 | 0x0004 | 0x00800000, -3000, -3000, 420, 420, None, None,
                                    k.GetModuleHandleW(None), None)
    u.ShowWindow(made["box"], 4)
    msg = wintypes.MSG()
    while not stop.is_set():
        while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            u.TranslateMessage(ctypes.byref(msg))
            u.DispatchMessageW(ctypes.byref(msg))
        time.sleep(0.001)
    u.DestroyWindow(made["box"])


threading.Thread(target=window, daemon=True).start()
while "box" not in made:
    time.sleep(0.01)
time.sleep(0.2)
taken = u.GetForegroundWindow() == made["box"]


def text_now():
    buffer = ctypes.create_unicode_buffer(4000)
    u.SendMessageW(made["box"], 0x000D, 4000, ctypes.addressof(buffer))   # WM_GETTEXT
    return buffer.value


def replace(start, end, text):
    held = ctypes.create_unicode_buffer(text)                                # (kept until the control has read it)
    u.SendMessageW(made["box"], 0x00B1, start, end)                          # EM_SETSEL
    u.SendMessageW(made["box"], 0x00C2, 0, ctypes.addressof(held))           # EM_REPLACESEL


replace(0, -1, ZH)
session = inputbox.Session()
try:
    # 2 ---- the box asked in one go, and where its first n characters end
    assert session.box_is(made["box"])
    text, lines, rect = session.box_state()
    assert rise.plain(text) == ZH and len(lines) >= 2 and rect == (-3000, -3000, -2580, -2580), (text[:20], len(lines), rect)
    tops = sorted({round(line[1]) for line in lines})
    assert len(tops) == len(lines) and all(rect[0] <= l < r <= rect[2] for l, _, r, _ in lines)
    ends = [session.box_end(n) for n in range(1, len(ZH) + 1)]
    assert all(ends), "the box did not say where some of its characters end"
    rows = [min(range(len(tops)), key=lambda i: abs(tops[i] - end[0])) for end in ends]
    assert rows[0] == 0 and rows[-1] == len(tops) - 1 and all(b in (a, a + 1) for a, b in zip(rows, rows[1:])), rows
    assert all(b[1] > a[1] for a, b, ra, rb in zip(ends, ends[1:], rows, rows[1:]) if ra == rb), "not further right with each character of a line"
    assert abs(ends[-1][1] - lines[-1][2]) <= 2, (ends[-1], lines[-1])           # (all of it ends where the last line ends)
    assert session.box_end(len(ZH) + 40) is None and session.box_end(0) is None
    print("2 OK a real box says all its text and its lines in one go, and where its first n characters end")

    # 3 ---- the whole of it against this box: asked through Windows, changed at the caret (here by messages)
    class Real(rise.Feed):
        def __init__(self):
            self.caret, self.counts, self.steps = 0, [], []

        def step(self, count):
            self.caret += count
            self.steps.append(count)
            return True

        def look(self):
            state = session.box_state()
            return state and {"text": state[0], "lines": state[1], "rect": state[2]}

        def end_of(self, n):
            return session.box_end(n)

        def home(self):
            self.caret = 0
            return True

        def change(self, eat, piece, paste=False):
            replace(self.caret, self.caret + eat, piece)
            self.caret += len(piece)
            self.counts.append(len(session.box_state()[1]))
            return True

    replace(0, -1, EN)
    at_once = [tuple(round(v) for v in line) for line in session.box_state()[1]]
    replace(0, -1, ZH)
    were = len(session.box_state()[1])
    feed = Real()
    job = rise.Rise(feed, ZH, EN)
    how = job.run(lambda: 10 ** 6)
    final = session.box_state()
    assert how == "done" and text_now() == EN and rise.plain(final[0]) == EN, (how, text_now()[:40])
    assert job.early == 0, ("the box changed its height when it should not have", [were] + feed.counts)
    steps = [b - a for a, b in zip([were] + feed.counts, feed.counts) if b != a]
    assert steps and all(step == 1 for step in steps) and feed.counts[-1] == len(at_once) > were, (were, len(at_once), steps)
    assert [tuple(round(v) for v in line) for line in final[1]] == at_once, "not laid out as when put in at once"
    assert len(job.marks) == len(job.pieces) and job.rows == len(at_once) and len(job.lines) == job.rows
    print("3 OK put into a real box bit by bit: %d lines kept while the typing was within them, then one more at a time up to %d; laid out as when put in at once"
          % (were, len(at_once)))

    # 4 ---- a text of several lines in this box, line for line (rise.Lines). What the box says of its line ends: one
    # character each, and counted as one when it is asked where its first n characters end
    ZHL = ["今天把这个小工具从头到尾检查了一遍，截图翻译和输入框转换都试了很多种情况。", "有问题的地方先写测试再修。", "* 修完全部测试通过才算数。"]
    ENL = ["Today I went through this little tool from start to finish and tried lots of cases.", "Where there were problems, I wrote tests first and then fixed them.",
           "* It only counts once all tests pass after the fix."]
    replace(0, -1, "\r".join(ENL))
    at_once = [tuple(round(v) for v in line) for line in session.box_state()[1]]
    replace(0, -1, "\r".join(ZHL))
    text, lines, rect = session.box_state()
    assert "\r\n" not in text and rise.even(text) == "\n".join(ZHL), repr(text[:60])
    tops = [round(line[1]) for line in lines]
    assert tops == sorted(set(tops)), "the lines are not said from the top down, one for each"
    ends = [session.box_end(n) for n in range(1, len("\n".join(ZHL)) + 1)]
    assert all(ends), "the box did not say where some of its characters end"
    rows = [min(range(len(tops)), key=lambda i: abs(tops[i] - end[0])) for end in ends]
    assert rows[0] == 0 and rows[-1] == len(tops) - 1 and all(b in (a, a + 1) for a, b in zip(rows, rows[1:])), rows
    at = len(ZHL[0])       # (the first line of the text ends with its last character; the line end is on that line still; what comes after it begins the next)
    assert rows[at - 1] == rows[at] == rows[at + 1] - 1 and ends[at + 1][1] < ends[at - 1][1], "the character after a line end is not at the beginning of the next line"
    were = len(lines)
    feed = Real()
    job = rise.job(feed, "\r\n".join(ZHL), "\r\n".join(ENL))                   # (as the text is copied: a line end is two characters there)
    how = job.run(lambda: 10 ** 6)
    final = session.box_state()
    assert isinstance(job, rise.Lines) and how == "done" and rise.even(final[0]) == "\n".join(ENL), (how, final[0][:60])
    assert job.early == 0 and feed.steps == [1, 3], ("the box changed its height when it should not have", [were] + feed.counts, feed.steps)
    steps = [b - a for a, b in zip([were] + feed.counts, feed.counts) if b != a]
    assert steps and all(step == 1 for step in steps) and feed.counts[-1] == len(at_once) > were, (were, len(at_once), steps)
    assert [tuple(round(v) for v in line) for line in final[1]] == at_once, "not laid out as when put in at once"
    print("4 OK several lines put into a real box line for line: its line ends stayed, %d lines of the box became %d, one more at a time" % (were, len(at_once)))
finally:
    taken = taken or u.GetForegroundWindow() == made["box"]
    session.close()
    stop.set()
    time.sleep(0.05)
assert not taken, "the check's own control became the window in front: it took the keyboard from whoever is at the computer"
print("5 OK the check's control was never the window in front")
print("ALL OK")
