"""While a translation is awaited the screen is left alone (for 1.2): once the selection is made, the grey round it
and its frame fade away, and nothing is drawn round the selection while the model works; only a light passing over
the text says that something is under way (test_waiting_light.py). When the translation is complete there is the
translation and nothing else: no border comes back round it. (A thin white border used to fade in then. Nobody had
asked for it; on a white page it could not be seen, on a grey or a dark one it stood round every result.)
No API. A window is opened for a moment, far off the screen.
usage: test_waiting_look.py [app dir]"""
import sys, tempfile, time, types
from pathlib import Path
from _app import APP
from PIL import Image
import i18n, settings

tmp = Path(tempfile.mkdtemp())
settings.CONFIG_PATH = tmp / "config.ini"
settings.CONFIG_PATH.write_bytes(settings.default_config("zh").replace("api_key =", "api_key = sk-ant-TEST0000", 1).encode("utf-8"))
i18n.set_language("zh")
import border_fx, fanyi, winapi


class NoHotkeys:  # (no key of the machine is taken for this check)
    def __init__(self, bindings, events):
        self.bindings = bindings

    def start(self):
        pass

    def set_esc(self, enabled):
        pass


winapi.HotkeyThread = NoHotkeys
made = []
for name in ("BorderGlow", "DimLayer"):  # the two layers that used to be drawn round the selection while waiting
    setattr(border_fx, name, lambda *a, _n=name, **k: made.append(_n) or (_ for _ in ()).throw(AssertionError(_n + " must not be made")))

app = fanyi.App()
app._start_hotkeys()
app._run_job = lambda job, cfg: None      # no translation is asked for: only what is on the screen meanwhile matters here
toasts = []
app.toast = lambda text, *a, **k: toasts.append(text)
cfg = settings.load_config()
crop = Image.new("RGB", (320, 120), (250, 248, 245))
FAR = (-3200, -2400)


def wait(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.root.update()
        time.sleep(0.01)


def drawn_round(overlay):
    """What the result window shows besides its picture: everything on it that is not hidden, less the picture itself
    and less the corners (which follow the fading grey for a moment after a selection, and are asked for by name)."""
    c = overlay.canvas
    return [i for i in c.find_all() if i != overlay.item and i not in overlay.corner_items and c.itemcget(i, "state") != "hidden"]


# ---------- 0) the selection's layer really fades: gently, not held and then gone ----------
import selection_fx
fx = selection_fx.SelectionFx.__new__(selection_fx.SelectionFx)   # (no window is made: only what it would draw is asked for)
fx.finish_at = fx.cancel_at = None
fx.waiting, fx.frames, fx.final, fx.rect = False, 5, (10, 10, 200, 90), (10, 10, 200, 90)
LENGTH = selection_fx.SelectionFx.FADE_OUT
assert LENGTH >= 0.45, "long enough to be seen as a fade"
assert fx.draw(50.0)[0] == 1.0
fx.finish_at = 50.0                       # the selection is made: grey and frame are to go
seen = [fx.draw(50.0 + LENGTH * k / 10) for k in range(10)]
alphas = [a for a, _ in seen]
assert alphas[0] == 1.0 and alphas == sorted(alphas, reverse=True) and len(set(alphas)) == 10, alphas   # going down all the way, step by step
assert alphas[2] > 0.85 and 0.45 <= alphas[5] <= 0.55 and alphas[8] < 0.15, alphas                    # slow to start and slow to end
assert fx.draw(50.0 + LENGTH) is None, "and then the layer is gone"
assert fanyi.ResultOverlay.DIM_FADE == LENGTH, "what the result window shows outside the rounded corners goes at the same pace"
print("0 OK the grey and the frame of a selection fade out gently once the selection is made")

# ---------- 1) right after a selection ----------
calls = []
layer = types.SimpleNamespace(alive=True, below=None, finish=lambda: calls.append("fade away"), to_waiting=lambda: calls.append("stay as dimming"),
                              close=lambda: calls.append("close"), hide=lambda: True, show=lambda: None)
shot = Image.new("RGB", (800, 600), (250, 248, 245))
ready, done = app._selection_done(cfg, shot, FAR, (100, 100, 420, 220), [], 0, layer)
job = next(iter(app.jobs.values()))
assert ready() is True, "nothing has to appear under the selection window before it can close"
done()                                    # the selection window has closed
assert calls == ["fade away"], calls      # the grey and the frame of the selection go, instead of staying as the waiting look
assert made == [], made
assert job.light.alive, "the light that passes over the text is what says that it is working"
assert drawn_round(job.overlay) == [], "no border round the selection while waiting"
assert job.overlay.corner_items, "the corners follow the grey outside while it fades"
wait(fanyi.ResultOverlay.DIM_FADE + 0.25)
assert not job.overlay.corner_items, "... and are gone with it"
assert drawn_round(job.overlay) == []
print("1 OK after the selection its grey and frame fade away; while waiting nothing is drawn round the selection")

# ---------- 2) the translation is complete: the translation is there, and nothing round it ----------
picture = Image.new("RGB", crop.size, (240, 240, 240))
app._job_done(job.id, fanyi.Rendered(picture, "译文", "", parts=[]))
assert job.overlay.image is picture and not job.overlay.translating, "with no glow to wait for, the result is finished at once"
assert toasts and "Esc" in toasts[-1]
for moment in (0.05, 0.5, 1.0):  # at once, when a border would have come in, and well after
    wait(moment)
    assert drawn_round(job.overlay) == [], "a border is drawn round the finished translation (%d pieces of it, %.2f s after it was complete)" % (len(drawn_round(job.overlay)), moment)
job.overlay.close()
app.root.update()
print("2 OK when the translation is complete, nothing is drawn round it: no border comes back")

# ---------- 3) translating again from the result's menu: no selection before it, and nothing round it either ----------
del calls[:]
app.retranslate((FAR[0], FAR[1], 320, 120), crop)
job = next(iter(app.jobs.values()))
assert made == [] and job.dim is None and job.light.alive
assert not job.overlay.corner_items and drawn_round(job.overlay) == []
app.cancel_job(job.id)                    # Esc
app.root.update()
assert not job.overlay.alive and not app.jobs
print("3 OK translating again draws nothing round the place either; Esc ends it as before")

# ---------- 4) popup mode: the window over the selection goes as soon as the translation is there ----------
app.mode = "popup"
ready, done = app._selection_done(cfg, shot, FAR, (100, 100, 420, 220), [], 0, layer)
done()
job = next(iter(app.jobs.values()))
app._job_done(job.id, fanyi.Rendered(None, "译文", ""))
app.root.update()
assert not job.overlay.alive and made == []
for w in list(app.windows):
    w.close()
print("4 OK popup mode: the same quiet wait, then the popup")
app.root.destroy()
print("ALL OK")
