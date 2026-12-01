"""The translation has come back whole, and the last step, drawing it into the picture, fails.

While a translation arrives, a block that cannot be drawn is only noted and the rest goes on. The complete drawing at
the end had nothing of the kind: when it failed, the whole job was reported as "something went wrong while
translating", the window was closed, and a translation that had been received (and paid for) was thrown away.

It is to be shown all the same: as text, in the window the program has for translations without a picture.

The drawing is made to fail here (no picture is known that makes it fail by itself). The program's own windows, far
off the screen; no hotkey is taken, no request made."""
from _app import APP

import dataclasses
import tempfile
import time
from pathlib import Path

from PIL import Image

import settings

settings.CONFIG_PATH = Path(tempfile.mkdtemp()) / "config.ini"  # (nothing is written to the folder under test)

import fanyi
import gdi_text
import render
import translator
import winapi


class NoHotkeys:  # (no key of the machine is taken for this check)
    def __init__(self, bindings, events):
        self.bindings = bindings

    def start(self):
        pass

    def set_esc(self, enabled):
        pass


winapi.HotkeyThread = NoHotkeys
run_job = fanyi.App._run_job
app = fanyi.App()
app._start_hotkeys()
app._run_job = lambda job, cfg: None      # (the job's own thread does nothing: the job is run below, where it can be watched)
cfg = dataclasses.replace(settings.load_config(), target_language="简体中文", source_language="auto", skip_chinese=True, save_history=False, save_images=False)
app._checked_config = lambda: cfg
errors = []
app.toast = lambda text, *a, **k: None
app.show_error = lambda message, *a, **k: errors.append(message)
app.root.report_callback_exception = lambda kind, value, trace: errors.append("%s: %s" % (kind.__name__, value))
page = gdi_text.draw(Image.new("RGB", (520, 120), (255, 255, 255)), [(20, 50, "Your changes have been saved.", gdi_text.font(18, False, "latin"), (30, 30, 30))])
FAR = (-3200, -2400, *page.size)
TRANSLATION = "你的更改已保存。"


def wait(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.root.update()
        time.sleep(0.01)


def fake_translate(cfg, image, ocr_lines, on_progress=None, cancelled=None, unreliable=False):
    assert ocr_lines, "(the text of the picture was not read here: nothing is checked)"
    return translator.make_result(ocr_lines, [translator.Block([ocr_lines[0].id], TRANSLATION)], first_text_seconds=0.1, usage=None)


def failing(*a, **k):
    raise ZeroDivisionError("division by zero")


def a_job(mode, drawing):
    """One job from its start to what the program shows: the kinds of what it reported, and the text windows open afterwards."""
    app.mode = mode
    del errors[:]
    job = app._start_job(cfg, FAR, page)
    real_translate, real_drawing = translator.translate, render.render_translation
    translator.translate, render.render_translation = fake_translate, drawing
    try:
        run_job(app, job, cfg)
    finally:
        translator.translate, render.render_translation = real_translate, real_drawing
    kinds = []
    while not app.events.empty():
        ev = app.events.get_nowait()
        kinds.append(ev[0])
        app._handle(ev)
    wait(0.5)
    shown = [w for w in app.windows if isinstance(w, fanyi.TextPopup) and w.alive]
    return job, kinds, shown


def put_away(job, shown):
    for w in shown:
        w.close()
    if job.overlay.alive:
        job.overlay.close()
    job.light.close_now()
    wait(0.2)


# 0 ---- the drawing works: the translation is shown in the picture, as always (the stand-ins work)
job, kinds, shown = a_job("overlay", render.render_translation)
assert kinds == ["job_done"] and not errors and not shown and job.overlay.alive and job.overlay.text == TRANSLATION, (kinds, errors, len(shown))
put_away(job, shown)
print("0 OK with the drawing working, the translation is shown in the picture")

# 1 ---- the last drawing fails: the translation is shown as text, and no error is reported
for mode in ("overlay", "popup"):
    job, kinds, shown = a_job(mode, failing)
    problems = []
    if kinds != ["job_done"]:
        problems.append("the program reported %r" % kinds)
    if errors:
        problems.append("the user was told: %r" % [e[:60] for e in errors])
    if not any(TRANSLATION in w.text for w in shown):
        problems.append("the translation is not shown anywhere")
    put_away(job, shown)
    assert not problems, "the last drawing fails (mode %s): %s" % (mode, "; ".join(problems))
print("1 OK the last drawing fails: the translation is shown as text all the same")
print("ALL OK")
