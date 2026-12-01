"""Alt+F4 on the window over a selection, and on the selection screen.

Alt+F4 is how a window is closed on Windows, and both of these windows have the keyboard. Neither had said what
closing is to do, so the window was simply taken away and the program was told nothing. It went on taking the window
for open: the hotkey for a selection then failed every time, until the program was started again. During a
translation the request was not called off and the light over the text stayed on the screen. During a selection the
grey over the screen stayed, both hotkeys did nothing, and Esc stayed with the program.

Alt+F4 is to do what Esc does: the window closes the program's own way.

The program's own windows, far off the screen; no hotkey is taken, no request made, no screenshot taken. The key is
handed to the window as Windows hands it over (the message for F4, with Alt held), not typed."""
from _app import APP

import ctypes
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

from PIL import Image

import settings

settings.CONFIG_PATH = Path(tempfile.mkdtemp()) / "config.ini"  # (nothing is written to the folder under test)

import fanyi
import winapi

user32 = ctypes.WinDLL("user32")
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetFocus.restype = wintypes.HWND
WM_SYSKEYDOWN, VK_MENU, VK_F4 = 0x0104, 0x12, 0x73
esc = []  # each time the program takes Esc for itself (True) or gives it back to the other programs (False)


class NoHotkeys:  # (no key of the machine is taken for this check)
    def __init__(self, bindings, events):
        self.bindings = bindings

    def start(self):
        pass

    def set_esc(self, enabled):
        esc.append(enabled)


winapi.HotkeyThread = NoHotkeys
app = fanyi.App()
app._start_hotkeys()
app._run_job = lambda job, cfg: None      # (no translation is asked for here)
cfg = settings.load_config()
app._checked_config = lambda: cfg         # (... and so no key is needed for it)
toasts, errors, begun = [], [], []
app.toast = lambda text, *a, **k: toasts.append(text)
app.show_error = lambda message, *a, **k: errors.append(message)
app.root.report_callback_exception = lambda kind, value, trace: errors.append("%s: %s" % (kind.__name__, value))
app._begin_selection = lambda cfg, hidden: begun.append(len(hidden))  # (a selection would begin here: no screenshot is taken)
FAR = (-3200, -2400, 320, 120)
crop = Image.new("RGB", (320, 120), (255, 255, 255))


def wait(seconds, until=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not (until and until()):
        app.root.update()
        time.sleep(0.01)


def there(win):
    try:
        return bool(win.winfo_exists())
    except Exception:
        return False


def alt_f4(win):
    """F4 with Alt held, to the window that has the keyboard."""
    assert user32.GetFocus() == win.winfo_id(), "(the window does not have the keyboard here: nothing is checked)"
    state = (ctypes.c_ubyte * 256)()
    user32.GetKeyboardState(state)
    state[VK_MENU] = 0x80
    user32.SetKeyboardState(state)
    try:
        user32.PostMessageW(win.winfo_id(), WM_SYSKEYDOWN, VK_MENU, 0x20380001)
        user32.PostMessageW(win.winfo_id(), WM_SYSKEYDOWN, VK_F4, 0x203E0001)
        wait(0.5)
    finally:
        state[VK_MENU] = 0
        user32.SetKeyboardState(state)
    assert not there(win), "(Alt+F4 did not take the window away here: nothing is checked)"


def hotkey(name):
    """The program's hotkey comes: what went wrong, if anything did."""
    before = len(errors)
    try:
        app._handle(("hotkey", name))
        wait(0.4)
    except Exception as e:
        errors.append("%s: %s" % (type(e).__name__, e))
    return errors[before:]


def clean():
    app.windows.clear()
    app.fx.clear()
    app.jobs.clear()
    app.selection = None
    begun.clear()


# 1 ---- the translation is shown, Alt+F4 on it: the window is closed for the program too, and the next selection begins
job = app._start_job(cfg, FAR, crop)
wait(0.3)
app._handle(("job_done", job.id, fanyi.Rendered(crop.copy(), "译文", "", parts=[])))
wait(0.6)
overlay = job.overlay
assert overlay.alive and overlay in app.windows
alt_f4(overlay.win)
problems = []
if overlay.alive or overlay in app.windows:
    problems.append("the program still takes the window for open")
for n in (1, 2):
    said = hotkey("capture")
    if said or len(begun) != n:
        problems.append("hotkey for a selection, time %d: %d selections begun so far, went wrong: %s" % (n, len(begun), said or "nothing"))
    app.selection = None  # (that selection is over: here none was really made)
clean()
assert not problems, "the translation shown, Alt+F4 on it: " + "; ".join(problems)
print("1 OK the translation is shown, Alt+F4: the window is closed for the program too, and the next selection begins")

# 2 ---- still translating, Alt+F4: the job is called off and the light over the text goes; a translation that still arrives harms nothing
job = app._start_job(cfg, FAR, crop)
wait(0.4)
overlay, light = job.overlay, job.light
assert job.id in app.jobs and light.alive
alt_f4(overlay.win)
wait(3, until=lambda: not light.alive)
problems = []
if job.id in app.jobs:
    problems.append("the job is not called off (its request goes on)")
if light.alive:
    problems.append("the light over the text is still on the screen")
before = len(errors)
try:
    app._handle(("job_done", job.id, fanyi.Rendered(crop.copy(), "译文", "", parts=[])))
    wait(0.5)
except Exception as e:
    errors.append("%s: %s" % (type(e).__name__, e))
if errors[before:]:
    problems.append("when the translation arrived: %s" % errors[before:])
said = hotkey("capture")
if said or not begun:
    problems.append("hotkey for a selection afterwards: begun %s, went wrong: %s" % (bool(begun), said or "nothing"))
light.close_now()
clean()
assert not problems, "still translating, Alt+F4: " + "; ".join(problems)
print("2 OK still translating, Alt+F4: the job is called off, the light goes, and the next selection begins")

# 3 ---- selecting, Alt+F4 on the selection screen: the selection is called off, as by Esc
shot = Image.new("RGB", (400, 300), (200, 200, 200))
origin = (-3200, -2400)
sel = fanyi.SelectionWindow(app, shot, origin, lambda box, hwnd, fx: app._selection_done(cfg, shot, origin, box, [], hwnd, fx))
app.selection = sel
app._sync_esc()
wait(0.6)
grey = sel.fx
assert esc and esc[-1] is True and grey.hwnd and user32.IsWindowVisible(grey.hwnd), "(the selection screen is not up here: nothing is checked)"
alt_f4(sel.win)
wait(2, until=lambda: not (grey.hwnd and user32.IsWindowVisible(grey.hwnd)))
problems = []
if app.selection is not None:
    problems.append("the program still takes it as selecting (both hotkeys do nothing)")
if grey.hwnd and user32.IsWindowVisible(grey.hwnd):
    problems.append("the grey over the screen is still there")
if esc[-1] is not False:
    problems.append("Esc is still the program's, not given back to the other programs")
said = hotkey("capture")
if said or not begun:
    problems.append("hotkey for a selection afterwards: begun %s, went wrong: %s" % (bool(begun), said or "nothing"))
grey.close_now()
clean()
assert not problems, "selecting, Alt+F4: " + "; ".join(problems)
print("3 OK selecting, Alt+F4: the selection is called off, the grey goes, Esc is given back, and the next selection begins")
print("ALL OK")
