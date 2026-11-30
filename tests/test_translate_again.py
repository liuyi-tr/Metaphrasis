"""The result window's menu: "Translate again".

The menu is the result window's own. When its entry "Translate again" was chosen, the program closed that window and
made the next one from within the entry's own command, while Windows was still taking the menu down. That ended the
whole program (no error could be written: it simply was gone, and the watchdog started it again), or left an empty
window behind. What is checked here is what brought that about, which can be seen every time: nothing is closed and
nothing is begun from within the menu's command. The window is closed, and the next translation begun, a moment
later, when the menu is gone.

No request is made and no hotkey is taken; the result window is far off the screen; the menu is opened as a right
click opens it, and its entry is chosen by keys handed to the menu itself."""
from _app import APP

import ctypes
import threading
import time
import types
from ctypes import wintypes

from PIL import Image

import fanyi
import settings
import winapi

user32 = ctypes.WinDLL("user32")
ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


class NoHotkeys:  # (no key of the machine is taken for this check)
    def __init__(self, bindings, events):
        self.bindings = bindings

    def start(self):
        pass

    def set_esc(self, enabled):
        pass


winapi.HotkeyThread = NoHotkeys
# what is done, and whether it is done while the menu's command for "translate again" is being carried out
inside, done = {"now": False}, []
real_again, real_close = fanyi.ResultOverlay.retranslate, fanyi.ResultOverlay.close


def again(self):
    inside["now"] = True
    try:
        return real_again(self)
    finally:
        inside["now"] = False


def close(self):
    if self.alive:
        done.append(("closed", inside["now"]))
    return real_close(self)


fanyi.ResultOverlay.retranslate, fanyi.ResultOverlay.close = again, close
app = fanyi.App()
app._start_hotkeys()
app._run_job = lambda job, cfg: None      # (no translation is asked for here)
# (... and so no key is needed for it: on a computer where none is filled in yet, "translate again" would stop at
# asking for one, and this check, run there, said the next translation was never begun)
app._checked_config = lambda: cfg
toasts, errors = [], []
app.toast = lambda text, *a, **k: toasts.append(text)
app.show_error = lambda message, *a, **k: errors.append(message)
app.root.report_callback_exception = lambda kind, value, trace: errors.append("%s: %s" % (kind.__name__, value))
real_start = app._start_job


def start(cfg, screen_box, crop, dim=None):
    done.append(("started", inside["now"]))
    return real_start(cfg, screen_box, crop, dim)


app._start_job = start
cfg = settings.load_config()
crop = Image.new("RGB", (320, 120), (255, 255, 255))
FAR = (-3200, -2400, 320, 120)


def wait(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.root.update()
        time.sleep(0.01)


def menu_window():
    """The menu of this process that is open now, if one is."""
    found, me = [], ctypes.WinDLL("kernel32").GetCurrentProcessId()

    def each(hwnd, _):
        name, pid = ctypes.create_unicode_buffer(40), wintypes.DWORD()
        user32.GetClassNameW(hwnd, name, 40)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if name.value == "#32768" and pid.value == me and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(ENUM(each), 0)
    return found[0] if found else None


def choose_again(keys=(0x28, 0x28, 0x28, 0x28, 0x0D)):
    """From another thread, as a hand would do it: when the menu is open, down to its fourth entry, and Enter."""
    end = time.perf_counter() + 5
    while time.perf_counter() < end and not menu_window():
        time.sleep(0.02)
    menu = menu_window()
    for key in keys if menu else ():
        user32.PostMessageW(menu, 0x0100, key, 0)
        user32.PostMessageW(menu, 0x0101, key, 0)
        time.sleep(0.05)


def shown():
    """A translation that is complete, in its result window."""
    job = app._start_job(cfg, FAR, crop)
    app._job_done(job.id, fanyi.Rendered(Image.new("RGB", crop.size, (240, 240, 240)), "译文", "", parts=[]))
    wait(0.4)
    assert job.overlay.alive and not job.overlay.translating
    del done[:]
    return job


def right_click_and_choose(job):
    threading.Thread(target=choose_again, daemon=True).start()
    job.overlay._show_menu(types.SimpleNamespace(x_root=FAR[0] + 40, y_root=FAR[1] + 40))   # (returns when the menu is gone)


# 1 ---- "translate again": the window is closed and the next translation begun, but not from within the menu's command
job = shown()
before = set(app.jobs)
right_click_and_choose(job)
wait(1.0)
assert ("closed", True) not in done and ("started", True) not in done, ("done from within the menu's own command", done)
assert [what for what, _ in done] == ["closed", "started"], done
new = [app.jobs[j] for j in app.jobs if j not in before]
assert not job.overlay.alive and len(new) == 1 and new[0].overlay.alive, (job.overlay.alive, len(new))
assert tuple(new[0].screen_box) == FAR, new[0].screen_box                  # where the first one was
assert errors == [], errors
new[0].overlay.close()
print("1 OK \"translate again\" closes its window and begins the next translation when the menu is gone, not from within the menu's own command")

# 2 ---- the window is closed by the user in that moment (Esc): nothing is translated again
job = shown()
before = set(app.jobs)
right_click_and_choose(job)
job.overlay.close()
del done[:]
wait(1.0)
assert [j for j in app.jobs if j not in before] == [] and "started" not in [what for what, _ in done], done
assert errors == [], errors
print("2 OK a result window closed just after the entry was chosen is not translated again")

# 3 ---- while its translation is still awaited, the entry only says so (as before)
job = app._start_job(cfg, FAR, crop)
del done[:], toasts[:]
before = set(app.jobs)
right_click_and_choose(job)
wait(0.6)
assert job.overlay.alive and done == [] and len(toasts) == 1 and [j for j in app.jobs if j not in before] == [], (done, toasts)
job.overlay.close()
print("3 OK asked for while the translation is still awaited, it says to wait and does nothing else")

# 4 ---- the menu's last entry, "Close": the same holds for it. Closed from within the entry's own command, while
# Windows was still taking the menu down, the window was gone but the menu stayed on the screen, an empty grey
# box that nothing took away (seen in both runs of the live test). The window is closed a moment later
job = shown()
job.overlay.menu.invoke("end")            # (the entry's command, carried out as the menu carries it out)
assert job.overlay.alive and done == [], ("closed from within the menu's own command", done)
wait(0.6)
assert not job.overlay.alive and done == [("closed", False)], (job.overlay.alive, done)
# ... and chosen in the menu itself (opened as a right click opens it; up to its last entry, and Enter)
job = shown()
threading.Thread(target=choose_again, args=((0x26, 0x0D),), daemon=True).start()
job.overlay._show_menu(types.SimpleNamespace(x_root=FAR[0] + 40, y_root=FAR[1] + 40))
wait(1.0)
assert not job.overlay.alive and menu_window() is None and errors == [], (job.overlay.alive, menu_window(), errors)
print("4 OK \"close\" in the menu closes the window when the menu is gone, not from within the menu's own command")

# 5 ---- one right click, one menu. The click is bound on the picture and on the window that holds it, and a click on
# the picture is the window's as well: the menu was opened, and when it was gone, opened once more. Whatever the first
# one's entry did was done while the second one was up: "Close" closed the window under it, and the second menu, its
# owner gone, stayed on the screen as an empty grey box (this is what the two faults above came from)
job = shown()
opened = []
job.overlay.menu.tk_popup = lambda x, y, *more: opened.append((x, y))     # (counted, not shown)
job.overlay.canvas.event_generate("<Button-3>", x=40, y=40)
wait(0.3)
assert len(opened) == 1, ("one right click opened the menu %d times" % len(opened))
job.overlay.close()
print("5 OK one right click on the result opens its menu once")

for w in list(app.windows):
    try:
        w.close()
    except Exception:
        pass
app.root.update()
app.root.destroy()
print("ALL OK")
