"""While a translation is awaited, a light passes over the original text (for 1.2), in place of the spinner that used
to turn in the middle: a soft band from left to right, leaning a little, that shows only where there is text, and
comes again after a short pause. When the typing starts, the pass under way runs on to its end and no other follows;
the light leaves each block of the original as that block gives way to its translation.
No API, nothing read off the screen. Windows are opened for a moment, far off the screen. No cost.
usage: test_waiting_light.py [app dir]"""
import dataclasses, queue, sys, tempfile, time, types
from pathlib import Path
from _app import APP
from PIL import Image, ImageChops, ImageDraw
import i18n, settings

tmp = Path(tempfile.mkdtemp())
settings.CONFIG_PATH = tmp / "config.ini"
settings.CONFIG_PATH.write_bytes(settings.default_config("zh").replace("api_key =", "api_key = sk-ant-TEST0000", 1).encode("utf-8"))
i18n.set_language("zh")
import layered, typing_fx, waiting_fx as fx

PAPER, INK = (250, 248, 245), (25, 25, 25)
W, H = 640, 200
ROWS = ((30, 30, 30), (30, 60, 40), (30, 120, 20))  # the lines of the test page: left, top, number of characters


def page(paper=PAPER, ink=INK):
    """A screenshot with three lines of "text" (bars 8 wide and 16 high, 6 apart), and what the OCR would say of it."""
    im = Image.new("RGB", (W, H), paper)
    d = ImageDraw.Draw(im)
    lines = []
    for n, (x, y, chars) in enumerate(ROWS):
        for i in range(chars):
            d.rectangle((x + 14 * i, y, x + 14 * i + 7, y + 15), fill=ink)
        lines.append(types.SimpleNamespace(id=n, text="x" * chars, box=(x, y, x + 14 * chars - 6, y + 16)))
    return im, lines


img, lines = page()
dark_img, _ = page(paper=(24, 24, 28), ink=(235, 235, 235))

# ---------- 1) where the light may fall: on the text, faintly round it, nowhere else ----------
glow, dark, spread = fx.text_glow(img, lines)
assert glow.size == img.size and glow.mode == "L" and dark is False and 4 <= spread <= 16, (glow.size, glow.mode, dark, spread)
on_ink, beside = glow.getpixel((33, 38)), glow.getpixel((40, 38))        # in a character; in the gap right of it
assert on_ink >= 120 and 0 < beside < on_ink, (on_ink, beside)            # the characters in full, a faint glow round them
for x, y in ((33, 100), (600, 38), (300, 180), (5, 5)):                   # between the lines, right of the text, below it, in the corner
    assert glow.getpixel((x, y)) == 0, (x, y, glow.getpixel((x, y)))
glow_d, dark, _ = fx.text_glow(dark_img, lines)
assert dark is True and glow_d.getpixel((33, 38)) >= 120 and glow_d.getpixel((33, 100)) == 0
faint, dark, _ = fx.text_glow(img, [])                                    # no text was found: faintly all over, so that something still shows
low, high = faint.getextrema()
assert low == high and 0 < low <= 40 and dark is False and fx.text_glow(dark_img, [])[1] is True, (low, high, dark)
print("1 OK the light falls on the characters and faintly round them, and nowhere else on the page")

# ---------- 2) the real thing once, far off the screen ----------
real = fx.Shimmer((-3200, -2400, W, H), 1.0)
real.place(img, lines)
end = time.monotonic() + 3
while real.frames < 8 and time.monotonic() < end:
    time.sleep(0.02)
assert real.alive and real.frames >= 8, (real.alive, real.frames)
real.last_pass()                                                          # the typing has started: this pass is the last
end = time.monotonic() + 5
while real.alive and time.monotonic() < end:
    time.sleep(0.02)
assert not real.alive, "the light did not end by itself"
print("2 OK a real layer comes up, the light passes, and after its last pass it is gone by itself")


# ---------- 3) what the layer draws (no window from here on: it is only asked) ----------
def no_window(self, x, y, width, height):
    self.x, self.y, self.width, self.height = int(x), int(y), max(1, int(width)), max(1, int(height))
    self.hz, self.start, self.frames, self.alive, self.shown, self._stop = 60, time.perf_counter(), 0, True, True, False


layered.LayeredAnimation.__init__ = no_window


class Glass:
    """What the layer has drawn so far, put together the way its window does it. Time is counted in frames, 60 a second."""

    def __init__(self, picture=img, found=lines, scale=1.0, placed=True):
        self.light = fx.Shimmer((500, 300, picture.width, picture.height), scale)
        self.w, self.h = picture.size
        self.data = bytearray(self.w * self.h * 4)
        self.n, self.level, self.sent = 0, 0.0, 0
        if placed:
            self.light.place(picture, found)
        self.t0 = self.light.placed_at if placed else self.light.start

    @property
    def now(self):
        return self.t0 + self.n / 60

    def step(self):
        """One more frame. False when the layer says it is over."""
        result = self.light.draw(self.now)
        self.n += 1
        if result is None:
            return False
        self.level, updates = result
        self.sent = len(updates)
        for x0, y0, x1, y1, data in updates:  # (a piece that does not fit would be written outside the window's memory)
            assert 0 <= x0 < x1 <= self.w and 0 <= y0 < y1 <= self.h and len(data) == (x1 - x0) * (y1 - y0) * 4, (x0, y0, x1, y1, len(data))
            row = (x1 - x0) * 4
            for r in range(y1 - y0):
                at = ((y0 + r) * self.w + x0) * 4
                self.data[at:at + row] = data[r * row:(r + 1) * row]
        return True

    def run_to(self, seconds):
        while self.n / 60 < seconds:
            assert self.step(), "the light was over at %.2f s" % (self.n / 60)

    def alpha(self):
        return Image.frombytes("RGBA", (self.w, self.h), bytes(self.data)).getchannel("A")

    def lit(self, box=None):
        """How much light there is, in all or in a part of the layer, as it would be seen."""
        a = self.alpha()
        return sum(n * v for v, n in enumerate((a.crop(box) if box else a).histogram())) * self.level

    def middle(self, box=None):
        """Where the light is, from left to right: the middle of it (None when there is none)."""
        a = self.alpha().crop(box) if box else self.alpha()
        columns = a.resize((a.width, 1), Image.BOX).tobytes()
        total = sum(columns)
        return sum(x * v for x, v in enumerate(columns)) / total if total else None

    def colour(self):
        """The colour of the light where it is brightest, as it is (not multiplied by its opacity)."""
        at = max(range(3, len(self.data), 4), key=self.data.__getitem__)
        b, g, r, a = self.data[at - 3:at + 1]
        return tuple(round(c * 255 / a) for c in (r, g, b))


# --- before the text has been found nothing is shown; called off then, it is simply over ---
g = Glass(placed=False)
assert g.step() and g.level == 0.0 and g.sent == 0 and g.lit() == 0
g.light.close()
assert not g.step()

# --- a pass: a band of light from left to right, on the text only; a pause; the next pass ---
g = Glass()
g.run_to(0.3)
took, pause, first = g.light.took, g.light.PAUSE, g.light.FIRST
band = g.light.band.width
assert fx.Shimmer.SHORTEST <= took <= fx.Shimmer.LONGEST and abs(took - (W + band) / fx.Shimmer.SPEED) < 0.01, took
middles = []
for moment in (0.5, 0.8, 1.1, 1.4):
    g.run_to(moment)
    assert g.level == 1.0 and g.lit() > 0, moment
    assert ImageChops.subtract(g.alpha(), g.light.full).getbbox() is None, "there is light where there is no text"
    box = g.alpha().getbbox()
    assert box[2] - box[0] <= band, (moment, box)                         # a band, not the whole page at once
    middles.append(g.middle())
assert middles == sorted(middles) and middles[-1] - middles[0] > 300, middles   # from left to right
assert all(abs(c - want) <= 3 for c, want in zip(g.colour(), typing_fx.LIGHT)), g.colour()  # the light of the typed-in characters
g = Glass()
g.run_to(0.7)
top, bottom = g.middle((0, 26, W, 50)), g.middle((0, 116, W, 140))
assert top is not None and bottom is not None and top > bottom + 10, (top, bottom)   # the band leans: further on at the top
g.run_to(first + took + pause / 2)
assert g.lit() == 0, "between two passes there is no light"
g.run_to(first + took + pause + 0.7)
assert g.lit() > 0, "the light did not come again"
print("3a OK a band of light passes over the text from left to right (%.2f s), pauses (%.2f s) and comes again" % (took, pause))

# --- the typing starts in the middle of a pass: that pass runs on to its end at full strength, and no other follows ---
g = Glass()
g.run_to(0.7)
before = g.lit()
g.light.last_pass()
g.run_to(0.9)
assert g.level == 1.0 and g.lit() > 0.5 * before, (g.level, g.lit(), before)   # still passing, not faded where it was
while g.step():
    assert g.n / 60 < first + took + 0.2, "another pass followed"
assert first + took - 0.1 < g.n / 60, g.n / 60
g = Glass()                                                               # ... between two passes: it is over at once
g.run_to(first + took + pause / 2)
g.light.last_pass()
assert not g.step()
g = Glass()                                                               # ... before the first pass has set off: the same
g.light.last_pass()
assert not g.step()
g = Glass(placed=False)                                                   # ... before the text was even found: the same
g.light.last_pass()
assert not g.step()
print("3b OK when the typing starts, the pass under way runs on to its end and no other follows")

# --- a block of the original gives way while the band is on it: the light leaves that block as fast as the block goes ---
assert fx.Shimmer.GIVE == typing_fx.XFADE, "the light leaves a block at the pace at which the block itself gives way"
g = Glass()
g.run_to(0.75)
block, rest = (20, 24, W - 20, 50), (0, 56, W, H)                         # the first line; the lines below it
there, elsewhere = g.lit(block), g.lit(rest)
assert there > 0 and elsewhere > 0, (there, elsewhere)
g.light.release(block)
g.light.released[-1] = (g.light.released[-1][0], g.now)                   # (released at this moment of the made-up clock)
g.run_to(0.75 + fx.Shimmer.GIVE / 2)
half = g.lit(block)
g.run_to(0.75 + fx.Shimmer.GIVE + 0.04)
assert 0 < half < there and g.lit(block) == 0 and g.lit(rest) > 0.5 * elsewhere, (there, half, g.lit(block), elsewhere, g.lit(rest))
s = g.light.spread                                                        # the faint glow round the block's characters goes with them
assert g.light.glow.crop((block[0] - s, block[1] - s, block[2] + s, block[3] + s)).getbbox() is None
assert g.light.glow.getpixel((33, 68)) > 0 and g.light.glow.getpixel((33, 128)) > 0, "the other lines keep their light"
g.run_to(first + took + pause + 0.7)                                      # the next pass does not bring it back there
assert g.lit(block) == 0 and g.lit(rest) > 0
print("3c OK the light leaves a block as the block gives way to its translation, and stays on the rest")

# --- called off (Esc, an error, the window closed): it fades at once ---
g = Glass()
g.run_to(0.7)
g.light.close()
g.light.closing_at = g.now
assert g.step() and g.step() and g.level < 1.0
while g.step():
    pass
assert 0.7 + fx.Shimmer.LEAVE - 0.05 < g.n / 60 < 0.7 + fx.Shimmer.LEAVE + 0.1, g.n / 60
# --- the rest ---
g = Glass(dark_img)                                                       # a dark page: the lighter light
g.run_to(0.8)
assert g.lit() > 0 and all(abs(c - want) <= 3 for c, want in zip(g.colour(), typing_fx.LIGHT_ON_DARK)), g.colour()
g = Glass(found=[])                                                       # no text found: a faint band all over
g.run_to(0.8)
assert g.lit() > 0 and g.alpha().getextrema()[1] <= 40, g.alpha().getextrema()
g = Glass(scale=1.5)                                                      # a screen at 150%: the band half as wide again
g.run_to(0.8)
assert g.lit() > 0 and g.light.band.width > 1.35 * band, (g.light.band.width, band)
g.light.move_center(1000, 800)                                            # the result window was dragged: the layer goes with it
assert (g.light.x, g.light.y) == (1000 - W // 2, 800 - H // 2), (g.light.x, g.light.y)
print("3d OK called off, the light fades at once; dark pages, pages with no text found and larger scaling are looked after")

# ---------- 4) in the program: the light is what shows while a translation is awaited ----------
import fanyi, winapi


class NoHotkeys:  # (no key of the machine is taken for this check)
    def __init__(self, bindings, events):
        self.bindings = bindings

    def start(self):
        pass

    def set_esc(self, enabled):
        pass


winapi.HotkeyThread = NoHotkeys
calls = []


class Spy:  # the light, here only noting what the program does with it
    def __init__(self, screen_box, scale):
        self.alive = True
        calls.append(("made", tuple(screen_box)))

    def place(self, crop, found):
        calls.append(("place", crop.size, len(found)))

    def release(self, box):
        calls.append(("release", tuple(box)))

    def last_pass(self):
        calls.append(("last pass",))

    def close(self):
        self.alive = False
        calls.append(("close",))

    def move_center(self, cx, cy):
        calls.append(("move", cx, cy))

    def hide(self):
        calls.append(("hide",))
        return True

    def show(self):
        calls.append(("show",))


fx.Shimmer = Spy
assert not hasattr(fanyi, "spinner"), "the spinner is no longer part of the program"
# ... nor of what the README tells to wait for (it said, to 1.3.0: "wait for the green spinner", "等绿圈转完";
# the review of Cursor, 2026-12-18)
for readme in ("README.md", "README.zh-CN.md"):
    said = (Path(__file__).parent.parent / readme).read_text(encoding="utf-8")
    assert "spinner" not in said.lower() and "绿圈" not in said, readme + " tells of the green spinner still"
app = fanyi.App()
app._start_hotkeys()
real_run = app._run_job
app._run_job = lambda job, cfg: None      # (no translation is asked for here)
toasts, errors = [], []
app.toast = lambda text, *a, **k: toasts.append(text)
app.show_error = lambda message, *a, **k: errors.append(message)
cfg = settings.load_config()
crop = Image.new("RGB", (320, 120), PAPER)
FAR = (-3200, -2400, 320, 120)


def wait(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.root.update()
        time.sleep(0.01)


def off():
    """Was the light ended, and nothing else done with it? (It may be told more than once: by the program and by its window closing.)"""
    return bool(calls) and set(calls) == {("close",)}


def start(mode="overlay"):
    del calls[:]
    app.mode = mode
    job = app._start_job(cfg, FAR, crop)
    assert calls == [("made", FAR)] and isinstance(job.light, Spy), calls   # over the selection, from the start
    del calls[:]
    return job


job = start()
job.overlay.on_typing()                   # the first character comes out
job.overlay.on_block((10, 20, 200, 44))   # a block of the original begins to give way
assert calls == [("last pass",), ("release", (10, 20, 200, 44))], calls
del calls[:]
app._job_done(job.id, fanyi.Rendered(Image.new("RGB", crop.size, (240, 240, 240)), "译文", "", parts=[]))
assert calls == [("close",)], calls       # a translation that is shown without typing: the light goes
del calls[:]
job.overlay.close()                       # the result window is closed while the last pass may still be running: no light is left behind
app.root.update()
assert calls == [("close",)], calls
job = start()
app.cancel_job(job.id)                    # Esc while waiting
assert off() and not job.overlay.alive, calls
job = start()
app._job_failed(job.id, "额度不足", False)
assert off() and errors == ["额度不足"], (calls, errors)
job = start()
app._job_skipped(job.id, "本来就是中文")
assert off(), calls
job = start("popup")                      # popup mode: the light passes until the translation is complete
app._job_done(job.id, fanyi.Rendered(None, "译文", ""))
app.root.update()
assert off() and not job.overlay.alive, calls
for w in list(app.windows):
    w.close()
# another selection is started while a translation is awaited: its light is out of the way meanwhile, and comes back
job = start()
handed = []
app._checked_config = lambda: cfg
app._begin_selection = lambda cfg, hidden: handed.append(hidden)
app.start_capture()
wait(0.4)
assert calls == [("hide",)] and handed and job.light in handed[0], (calls, handed)
app.selection = None
app.cancel_job(job.id)
print("4a OK the program lays the light over the selection, ends it when the typing starts, and never leaves it behind")


# the text is found (local OCR), the light starts; then the model is asked
def run_job(target):
    del calls[:]
    events = queue.Queue()
    picture = Image.open(Path(__file__).resolve().parent / "data" / "en_sample.png").convert("RGB")
    job = types.SimpleNamespace(id=1, crop=picture, mode="overlay", screen_box=(0, 0, *picture.size), light=Spy((0, 0, *picture.size), 1.0))
    del calls[:]
    one = types.SimpleNamespace(events=events, jobs={1: job}, scale=1.0)
    import translator

    def fake_translate(cfg, image, ocr_lines, on_progress=None, cancelled=None, unreliable=False):
        calls.append(("the model is asked",))
        return translator.make_result(ocr_lines, [translator.Block([ocr_lines[0].id], "有可用更新")], first_text_seconds=0.1, usage=None)

    real = translator.translate
    translator.translate = fake_translate
    try:
        fanyi.App._run_job(one, job, dataclasses.replace(cfg, target_language=target, save_history=False, save_images=False))
    finally:
        translator.translate = real
    kinds = []
    while not events.empty():
        kinds.append(events.get_nowait()[0])
    return picture, kinds


picture, kinds = run_job("简体中文")
assert calls[0][:2] == ("place", picture.size) and calls[0][2] >= 5 and calls[1] == ("the model is asked",), calls
assert kinds == ["job_done"], kinds
picture, kinds = run_job("English")       # (whether it is in that language already is the model's to say: the light passes while it is asked)
assert calls[0][:2] == ("place", picture.size) and calls[1] == ("the model is asked",), calls
print("4b OK the light starts as soon as the text has been found, before the model answers")
app.root.destroy()
print("ALL OK")
