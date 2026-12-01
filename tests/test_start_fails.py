"""The program cannot start: the user is told, instead of nothing happening.

start.bat starts the watchdog, which starts the program, both without a console. When the program ended in an error
as soon as it was started (its folder may not be written to, so the log file cannot be made; a file of it is missing,
taken away by a virus scanner), nothing was shown: the watchdog started it again every three seconds, twenty times,
and then stopped without a word. To the user, a double click did nothing.

The watchdog is to say so, once, and stop: when the program ends in an error right after starting, twice in a row;
when it cannot be started at all; and when it gives up after twenty restarts within the hour. What it did before, it
still does: a program that was running and is ended from outside is started again, silently.

The watchdog's own code is run here over a program that is stood in for (how long it runs, how it ends); the clock is
stood in for too, so nothing waits and no window is shown."""
import io
import types
from pathlib import Path
from _app import APP

GUARD = next(p for p in (Path(APP) / "守护.pyw", Path(APP) / "guard.pyw") if p.exists())  # (its name in the author's copy, and in the repository)
CODE = io.open(GUARD, encoding="utf-8").read().replace('if __name__ == "__main__":\n    main()', "")


def watchdog(script):
    """The watchdog over a program that does what the script says, one entry for each time it is started: (the
    seconds it runs, its exit code), or OSError for a program that cannot be started. Returns how each start was
    made (its arguments) and what the user was told."""
    clock = {"now": 1_000_000.0}
    todo, starts, told = list(script), [], []

    class Popen:
        def __init__(self, args, **more):
            assert todo, "the watchdog started the program more often than this check goes on for (%d times)" % len(starts)
            self.step = todo.pop(0)
            starts.append([str(a) for a in args])
            if self.step is OSError:
                raise OSError("the program cannot be started")

        def wait(self):
            seconds, code = self.step
            clock["now"] += seconds
            return code

    def sleep(seconds):
        clock["now"] += seconds

    ns = {"__file__": str(GUARD), "__name__": "guard"}
    exec(compile(CODE, "guard", "exec"), ns)
    ns["subprocess"] = types.SimpleNamespace(Popen=Popen)
    ns["time"] = types.SimpleNamespace(time=lambda: clock["now"], sleep=sleep)
    ns["tell"] = lambda text, *more: told.append(text)  # (what would be shown in a window)
    ns["main"]()
    return starts, told


# 1 ---- the program ends in an error as soon as it is started, every time: after the second time the user is told, and it is not tried again
starts, told = watchdog([(0.8, 1)] * 40)
assert len(told) == 1 and told[0].strip() and len(starts) == 2, "a program that ends in an error at once: started %d times, the user was told %d times" % (len(starts), len(told))
print("1 OK a program that cannot start: the user is told after the second try, and it is left at that")

# 2 ---- the program cannot be started at all (its interpreter is gone): the user is told
starts, told = watchdog([OSError])
assert len(told) == 1 and told[0].strip(), "a program that cannot be started at all: the user was told %d times" % len(told)
print("2 OK a program that cannot be started at all: the user is told")

# 3 ---- the program starts, and ends in an error a minute later, again and again: after twenty restarts within the hour the watchdog gives up, and says so
starts, told = watchdog([(60, 1)] * 40)
assert len(starts) == 21 and len(told) == 1 and told[0].strip(), "a program that keeps ending in an error: started %d times, the user was told %d times" % (len(starts), len(told))
print("3 OK a program that keeps ending in an error: the watchdog gives up after twenty restarts, and says so")

# 4 ---- what the watchdog is for, as before: a program that was running and is ended from outside is started again, with no word
starts, told = watchdog([(600, 1), (7200, 1), (30, 0)])
assert len(starts) == 3 and not told, (len(starts), told)
assert "--if-not-running" not in starts[0] and all("--if-not-running" in s for s in starts[1:]), starts
print("4 OK a program that is ended from outside is started again, silently")

# 5 ---- one start that goes wrong and a second that works (a file was still held by a scanner): no word
starts, told = watchdog([(0.8, 1), (5000, 0)])
assert len(starts) == 2 and not told, (len(starts), told)
print("5 OK one start that goes wrong, and a second that works: nothing is said")

# 6 ---- a program that ends normally at once (it is running already; it showed a window about its settings itself): nothing more is done
starts, told = watchdog([(0.5, 0)])
assert len(starts) == 1 and not told, (len(starts), told)
print("6 OK a program that ends normally is left alone")
print("ALL OK")
