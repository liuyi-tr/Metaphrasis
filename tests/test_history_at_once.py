"""Translations that end at the same moment each leave their whole entry in the history file, and only theirs.

Each translation, and each conversion of typed text, writes its entry into 翻译记录.txt from its own thread
(settings.append_history). The file was opened and written without anything to keep two threads apart, an entry in
two writes, and what is longer than the buffer of the file goes out in pieces: the entries of two translations that
ended together ran into each other. Found by the coordinating conversation (2026-12-05), on a copy of the program
and a file of its own: 30 threads writing at the same moment, half of them 200 characters and half 12,000, 50 times.
What was in the file before stayed, every time; but of the 1,500 entries 28 were gone and 78 had lost a piece or
had another's text in them, in 36 of the 50 rounds.

Now an entry is put together first and written at once, and one thread writes at a time.

A file of its own in a folder of its own; nothing is sent.

1. 30 entries at the same moment, short and long, 20 times over: each is in the file once and whole, nothing else
   is, and what was there before is still there"""
import tempfile
import threading
from pathlib import Path
from _app import APP  # noqa: F401

import i18n
import settings
from i18n import t

i18n.set_language("zh")
settings.HISTORY_PATH = Path(tempfile.mkdtemp()) / "翻译记录.txt"
BEFORE = "（以前的记录）\n一条早先的译文\n\n\n"
settings.HISTORY_PATH.write_text(BEFORE, encoding="utf-8")

ROUNDS, THREADS = 20, 30
expected = []


def entry(r, i):
    long = i % 2 == 1
    source = "Entry %d of round %d. " % (i, r) + "The quick brown fox jumps over the lazy dog. " * (270 if long else 3)
    translation = "第 %d 轮第 %d 条。" % (r, i) + "敏捷的棕色狐狸跳过了那只懒狗。" * (800 if long else 10)
    label = "model-%d-%d" % (r, i)
    tail = "  (%s) ====================\n%s\n%s\n\n%s\n%s\n\n\n" % (label, t("【原文】"), source.strip(), t("【译文】"), translation.strip())
    return label, source, translation, tail


for r in range(ROUNDS):
    gate = threading.Barrier(THREADS)
    work = []
    for i in range(THREADS):
        label, source, translation, tail = entry(r, i)
        expected.append(tail)

        def write(label=label, source=source, translation=translation):
            gate.wait()
            settings.append_history(label, source, translation)
        work.append(threading.Thread(target=write))
    for w in work:
        w.start()
    for w in work:
        w.join()

text = settings.HISTORY_PATH.read_text(encoding="utf-8")
gone = [e for e in expected if text.count(e) == 0]
twice = [e for e in expected if text.count(e) > 1]
header = len("==================== ") + len("2026-12-05 12:00:00")
assert text.startswith(BEFORE), "what was in the file before is not there as it was"
problems = []
if gone:
    problems.append("%d of the %d entries are not in the file whole (gone, cut, or with another's text in them), e.g. %r" % (
        len(gone), len(expected), gone[0].split(" ====")[0].strip()))
if twice:
    problems.append("%d entries are in it twice" % len(twice))
if not gone and len(text) != len(BEFORE) + sum(header + len(e) for e in expected):
    problems.append("there is more in the file than the entries: %d characters, not %d" % (
        len(text), len(BEFORE) + sum(header + len(e) for e in expected)))
assert not problems, "30 translations ending at once, %d times:\n  %s" % (ROUNDS, "\n  ".join(problems))
print("1 OK 30 entries at the same moment, %d times: each is in the file once and whole, and what was there before stays" % ROUNDS)
print("ALL OK")
