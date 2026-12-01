"""The two switches that keep things on disk (save_history, save_images) are on only when the file plainly says so.

A value left empty, a word the program does not know, a misspelling: all of them mean off. A line the user took out
comes back as off. Only a file from before these switches existed keeps recording, as it always did. And with a
switch that is not plainly on, a job of the program leaves nothing in its folder.

They were on for anything but a plain no (a real report: "save_history =", "save_history = 关闭" and a misspelt
"flase" all recorded every source and translation), and a save_history line that was taken out came back as true."""
import queue
import re
import tempfile
import types
from pathlib import Path
from _app import APP
import settings

tmp = Path(tempfile.mkdtemp())
P = tmp / "config.ini"
settings.CONFIG_PATH = P


def load(options):
    P.write_text("[api]\napi_key = sk-ant-TEST-0000\n[options]\n" + options, encoding="utf-8")
    return settings.load_config()


REST = "skip_chinese = true\nsource_language = auto\n"

# 1 ---- anything that is not a plain yes is off
wrong = []
for value in ("", "关闭", "不", "flase", "none", "maybe", "关掉", "不要", "?", "tru", "fales", "  "):
    c = load(REST + "save_history = %s\nsave_images = %s\n" % (value, value))
    if c.save_history or c.save_images:
        wrong.append((value, c.save_history, c.save_images))
assert not wrong, "taken as ON (value, save_history, save_images): %r" % wrong
print("1 OK empty, unknown and misspelt values are off")

# 2 ---- a plain yes is on, a plain no is off, whatever the capitals
for value in ("true", "True", "TRUE", "yes", "on", "1", "是", "开", '"true"'):
    c = load(REST + "save_history = %s\nsave_images = %s\n" % (value, value))
    assert c.save_history is True and c.save_images is True, value
for value in ("false", "False", "no", "off", "0", "否", "关"):
    c = load(REST + "save_history = %s\nsave_images = %s\n" % (value, value))
    assert c.save_history is False and c.save_images is False, value
print("2 OK a plain yes is on, a plain no is off")

# 3 ---- the switches that are on unless turned off stay as they were: an empty or unknown value leaves them on
for value in ("", "flase", "关闭"):
    c = load("skip_chinese = %s\nconvert_typing = %s\nsave_history = false\nsave_images = false\n" % (value, value))
    assert c.skip_chinese is True and c.convert_typing is True, value
c = load("skip_chinese = false\nconvert_typing = off\nsave_history = false\nsave_images = false\n")
assert c.skip_chinese is False and c.convert_typing is False
print("3 OK the other switches read as before")

# 4 ---- the user takes a line out of a file this version wrote: it comes back as off. Both lines: both do
for taken, pattern in (("the save_history line", r"(?m)^save_history *= *false\r?\n"), ("both lines", r"(?m)^save_(history|images) *= *false\r?\n")):
    if P.exists():
        P.unlink()
    settings.load_config()  # a new file, as a first start writes it
    text = P.read_bytes().decode("utf-8")
    cut, n = re.subn(pattern, "", text)
    assert n == (1 if taken == "the save_history line" else 2) and "save_history" not in cut, (taken, n)
    P.write_bytes(cut.encode("utf-8"))
    c = settings.load_config()
    after = P.read_bytes().decode("utf-8")
    assert c.save_history is False and c.save_images is False, "%s taken out: back as ON (history %s, pictures %s)" % (taken, c.save_history, c.save_images)
    assert "save_history = false" in after and "save_images = false" in after and "save_history = true" not in after, after[-400:]
    assert settings._UPGRADE_NOTE["zh"][1] not in after and settings._UPGRADE_NOTE["en"][1] not in after, taken
print("4 OK a line that was taken out comes back as off, and so do both")

# 5 ---- a file from before the switches existed keeps recording, and is told so
P.write_text("[claude]\napi_key = sk-ant-TEST-0000\nmodel = claude-haiku-5-5\n[options]\nuse_cache = true\nskip_chinese = true\n", encoding="utf-8")
c = settings.load_config()
after = P.read_text(encoding="utf-8")
assert c.save_history is True and c.save_images is False
assert after.count("save_history = true") == 1 and "save_images = false" in after
assert settings._UPGRADE_NOTE["zh"][1] in after or settings._UPGRADE_NOTE["en"][1] in after
print("5 OK a file from before the switches keeps recording")

# 6 ---- in the program: a job leaves a record and a picture in the folder only with a switch that is plainly on
from PIL import Image
import fanyi
import gdi_text
import translator

settings.HISTORY_PATH, settings.IMAGES_DIR = tmp / "history.txt", tmp / "pictures"
page = gdi_text.draw(Image.new("RGB", (520, 120), (255, 255, 255)), [(20, 50, "Your changes have been saved.", gdi_text.font(18, False, "latin"), (30, 30, 30))])


class Light:
    def place(self, crop, lines):
        pass


def fake_translate(cfg, image, ocr_lines, on_progress=None, cancelled=None, unreliable=False):
    return translator.make_result(ocr_lines, [translator.Block([ocr_lines[0].id], "你的更改已保存。")], first_text_seconds=0.1, usage=None)


def job_with(options):
    """One job with these lines in [options]: what the program reports, and whether a record and a picture are in the folder afterwards."""
    cfg = load("target_language = 简体中文\n" + REST + options)
    events = queue.Queue()
    job = types.SimpleNamespace(id=1, crop=page, mode="overlay", screen_box=(0, 0, *page.size), light=Light())
    one = types.SimpleNamespace(events=events, jobs={1: job}, scale=1.0)
    real = translator.translate
    translator.translate = fake_translate
    try:
        fanyi.App._run_job(one, job, cfg)
    finally:
        translator.translate = real
    kinds = []
    while not events.empty():
        kinds.append(events.get_nowait()[0])
    return kinds, settings.HISTORY_PATH.exists(), settings.IMAGES_DIR.exists() and any(settings.IMAGES_DIR.rglob("*.png"))


left = []
for options in ("save_history =\nsave_images =\n", "save_history = 关闭\nsave_images = 不\n", "save_history = flase\nsave_images = flase\n", "save_history = false\nsave_images = false\n"):
    kinds, history, pictures = job_with(options)
    assert kinds == ["job_done"], kinds
    if history or pictures:
        left.append((options, "a record" if history else "", "a picture" if pictures else ""))
        settings.HISTORY_PATH.unlink(missing_ok=True)
        for png in settings.IMAGES_DIR.rglob("*.png"):
            png.unlink()
assert not left, "a job left something in the folder with: %r" % left
kinds, history, pictures = job_with("save_history = true\nsave_images = true\n")
assert kinds == ["job_done"] and history and pictures, (kinds, history, pictures)
assert "你的更改已保存。" in settings.HISTORY_PATH.read_text(encoding="utf-8")
print("6 OK a job leaves a record and a picture only where the switch is plainly on")
print("ALL OK")
