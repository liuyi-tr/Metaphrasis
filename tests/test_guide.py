"""The guide a new user is taken through the first time the program is opened.

Without it, a first start showed a window in the look of an error that sent the user to edit config.ini. The guide
is one small card with five steps in a straight line: what the program is; filling in a key (which company, the
key, and for most companies which model); one translation of a selection; one conversion in an input box; where the
program is from now on. Every step can be skipped. It comes once: when it has been gone through or skipped it is
noted in the settings file, and a copy of the program that already has a usable key never shows it.

No company is named or recommended in what it says; the list of companies is the one the tray menu has.

Everything outside this process is stood in for; the windows are far off the screen. No key, no cost."""
import tempfile
import threading
import time
from ctypes import wintypes
from pathlib import Path
from _app import APP

import settings

tmp = Path(tempfile.mkdtemp())
settings.CONFIG_PATH = tmp / "config.ini"

# 1 ---- the settings: that the guide has been seen is kept in the settings file; and where each company gives out its keys
cfg = settings.load_config()  # a new file, as a first start writes it
assert cfg.guide_done is False and not cfg.api_key, (cfg.guide_done, bool(cfg.api_key))
before = settings.CONFIG_PATH.read_bytes().decode("utf-8")
settings.mark_guide_done()
after = settings.CONFIG_PATH.read_bytes().decode("utf-8")
assert settings.load_config().guide_done is True
assert after.startswith(before.rstrip("\r\n")) and after[len(before.rstrip("\r\n")):].split() == ["guide", "=", "done"], repr(after[len(before) - 40:])
settings.mark_guide_done()
assert settings.CONFIG_PATH.read_bytes().decode("utf-8") == after, "noted a second time, the file is as it was"
names = [cid for cid, _, _ in settings.COMPANIES]
assert set(settings.KEY_PAGES) <= set(names) and all(url.startswith("https://") for url in settings.KEY_PAGES.values()), settings.KEY_PAGES
assert settings.key_page("ollama") is None and settings.key_page("custom") is None  # (a local Ollama asks nobody for a key; a custom endpoint is the user's own)
assert all(settings.key_page(cid) for cid in names if cid not in ("ollama", "custom")), [cid for cid in names if not settings.key_page(cid)]
print("1 OK the settings file notes that the guide has been seen; every company but the two without one has a page for its keys")

# ---- the program, with nothing of the machine taken: no hotkey, no request, no page opened
import i18n
import fanyi
import guide
import inputbox
import ocr_win
import translator
import winapi

i18n.set_language("zh")
KEY = "sk-ant-TEST-guide-0001"   # (a made-up key: nothing is sent anywhere)


class NoHotkeys:
    def __init__(self, bindings, events):
        self.bindings = bindings

    def start(self):
        pass

    def set_esc(self, enabled):
        pass


winapi.HotkeyThread = NoHotkeys
winapi.work_area = lambda x, y: (-3400, -2600, -2400, -1800)   # (where the card is put: a screen that is not there)
settings.CONFIG_PATH.unlink()
app = fanyi.App()
app._start_hotkeys()
toasts, errors, opened = [], [], []
app.toast = lambda text, *a, **k: toasts.append(text)
app.show_error = lambda message, *a, **k: errors.append(message)
app.open_file = opened.append
app.root.report_callback_exception = lambda kind, value, trace: errors.append("%s: %s" % (kind.__name__, value))
asked = {"models": ["m-a", "m-b"], "calls": 0}


def list_models(cfg, limit=40):
    asked["calls"] += 1
    if isinstance(asked["models"], Exception):
        raise asked["models"]
    return list(asked["models"])


translator.list_models = list_models


def settle(seconds=5):
    """Let what the program has under way come to its end: the answers of its helpers, the redrawing of its windows."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while not app.events.empty():
            app._handle(app.events.get_nowait())
        app.root.update()
        if not (app.guide and app.guide.alive and app.guide.busy) and app.events.empty():
            return
        time.sleep(0.01)
    raise SystemExit("the guide was still waiting for an answer after %d s" % seconds)


def fresh(key="", done=False, **options):
    """The program as it is with these settings, at the moment it has started. (The interface is in Simplified
    Chinese unless another language is named: left to follow Windows, what the cards say would depend on the computer.)"""
    options.setdefault("ui_language", "简体中文")
    if app.guide and app.guide.alive:
        app.guide.close()
    if settings.CONFIG_PATH.exists():
        settings.CONFIG_PATH.unlink()
    settings.load_config()
    if key:
        settings.set_api_value("api_key", key)
    for name, value in options.items():
        settings.set_option(name, value)
    if done:
        settings.mark_guide_done()
    app.cfg = settings.load_config()
    app._apply_ui_language(i18n.resolve(app.cfg.ui_language))
    app._start_hotkeys()
    app.guide = None
    del toasts[:], errors[:], opened[:]
    app._first_look()
    settle()
    return app.guide


COMPANY_WORDS = ("Claude", "ChatGPT", "OpenAI", "DeepSeek", "Qwen", "通义", "Kimi", "智谱", "GLM", "混元", "Hunyuan", "Gemini", "Grok", "Ollama", "Anthropic")


def names_nobody(g, where):
    said = " ".join(g.says())
    named = [w for w in COMPANY_WORDS if w.lower() in said.lower()]
    assert not named, "%s names a company: %s" % (where, named)
    assert KEY not in said, "%s shows the key" % where


# 2 ---- when it comes: at the first start without a key, and then never again
g = fresh()
assert g and g.alive and g.step == "welcome" and not g.only_key and not errors, (g and g.step, errors)
names_nobody(g, "the first card")
g.close()
g = fresh(key=KEY)
assert g is None and settings.load_config().guide_done and not errors, "a copy that has a key is not taken through the guide, and that is noted"
g = fresh(done=True)
assert g is None and not errors, "after the guide nothing is shown at the start, not the window in the look of an error either: %r" % errors
print("2 OK the guide comes at the first start without a key; not with a key (noted as seen), and not a second time")

# 3 ---- filling in the key: nothing is picked for the user, and the way on opens when company and key are there
g = fresh()
g.next()
assert g.step == "key" and g.company is None and not g.can_next() and not g.link_shown and not g.url_shown and g.models is None
assert g.company_names == [settings.company_name(cid) for cid in names], "the companies are the tray menu's, in its order"
names_nobody(g, "the card for the key")
g.pick_company("deepseek")
assert g.link_shown and not g.can_next()
g.open_page()
assert opened == [settings.key_page("deepseek")], opened
g.pick_company("ollama")
assert not g.link_shown, "no page of keys for a local Ollama: no link"
g.pick_company("custom")
assert g.url_shown and not g.link_shown
g.key.set(KEY)
assert not g.can_next(), "a custom endpoint needs its address as well"
g.url.set("https://example.invalid/v1")
assert g.can_next()
g.pick_company("deepseek")
assert not g.url_shown and g.can_next()
g.key.set("sk with a space")
g.next()
assert g.step == "key" and g.note and asked["calls"] == 0 and not settings.load_config().api_key, "a key with a space in it is not saved or sent: %r" % g.note
g.key.set(KEY)
assert g.note == "", "the remark goes when the key is typed again"
# the company is asked which models it has (a request that costs nothing): that tells whether it takes the key
g.next()
assert g.busy
settle()
saved = settings.load_config()
assert saved.api_key == KEY and saved.company == "deepseek" and saved.model == "" and asked["calls"] == 1
assert g.step == "key" and g.models == ["m-a", "m-b"] and g.model is None and not g.can_next(), "of two models neither is picked for the user"
names_nobody(g, "the card for the key, with the models")
g.pick_model("m-b")
assert g.can_next()
g.next()
settle()
assert settings.load_config().model == "m-b" and g.step == "translate" and not errors, (g.step, errors)
print("3 OK the key: company, key and model are the user's to pick; the page of keys opens only for the company picked")

# 3a ---- the company is switched in the tray menu while the card shows another one's models: the way on puts the
# company on the card in use again, with its key and the model picked there. (It wrote that model into the settings
# of the company of the tray, and every start after it stopped at a model that company has not got)
g = fresh()
g.next()
g.pick_company("deepseek")
g.key.set(KEY)
g.next()
settle()
assert g.models == ["m-a", "m-b"], g.models
g.pick_model("m-b")
app._use_company("claude")
settle()
assert settings.load_config().company == "claude"
g.next()
settle()
saved = settings.load_config()
assert (saved.company, saved.api_key, saved.model) == ("deepseek", KEY, "m-b") and g.step == "translate" and not errors,     "the way on after the tray switched to another company: %r, step %s, errors %r" % ((saved.company, saved.model), g.step, errors)
print("3a OK a company switched in the tray menu while the card shows another's models: the way on puts the card's company in use, with its key and model")

# ... a company that does not take the key, or cannot be reached: said in plain words, and the user stays at the key
for problem, word in ((translator._http_error(401, "Incorrect API key provided", None), "不认这个 Key"),   # (as the program makes it of a 401)
                      (translator.TranslateError("连接接口超时，请检查网络（必要时在 config.ini 里设置 proxy）。"), "连不上")):
    g = fresh()
    g.next()
    g.pick_company("kimi")
    g.key.set(KEY)
    asked["models"] = problem
    g.next()
    settle()
    assert g.step == "key" and word in g.note and "config.ini" not in g.note and not errors, (g.step, g.note, errors)
    asked["models"] = ["only-one"]      # put right: asked again; the one model there is needs no picking
    g.next()
    settle()
    assert g.step == "translate" and settings.load_config().model == "only-one", (g.step, g.note)
asked["models"] = ["m-a", "m-b"]
g = fresh()                             # Claude has its models listed in the program: nothing is asked, nothing to pick
g.next()
g.pick_company("claude")
g.key.set(KEY)
calls = asked["calls"]
g.next()
settle()
assert g.step == "translate" and asked["calls"] == calls and settings.load_config().model == settings.DEFAULT_MODEL
print("3b OK a key that is not taken, a company that cannot be reached: said in plain words on the card, without a word of config.ini")

# 3c ---- a model run on the user's own computer (the tray's entry for a local Ollama) asks for no key. The tray
# switches to it without asking for one; the card held the way on shut until something was typed into its key field
g = fresh()
g.next()
g.pick_company("ollama")
assert g.can_next(), "a model on this computer needs no key, and the way on is shut without one"
g.pick_company("deepseek")
g.key.set(KEY)                          # typed for one company; then the local one is picked after all
g.pick_company("ollama")
assert not g.key_shown and "不用 Key" in " ".join(g.says()), "the card still asks for a key: %r" % g.says()
names_nobody(g, "the card for the key, with the model on this computer picked")
g.key.set("")
assert g.can_next()
asked["models"] = ["local-a", "local-b"]
g.next()
settle()
saved = settings.load_config()
assert saved.company == "ollama" and saved.api_key and saved.api_key != KEY and not settings.api_key_problem(saved), \
    "the local one is not set up, or has been given the key typed for another company"
assert g.step == "key" and g.models == ["local-a", "local-b"] and not errors, (g.step, g.models, g.note, errors)
g.pick_model("local-b")
g.next()
settle()
assert g.step == "translate" and settings.load_config().model == "local-b" and not errors, (g.step, errors)
g.close()
g = fresh()                             # ... and a company that does ask for a key still shows the field for it
g.next()
g.pick_company("ollama")
g.pick_company("kimi")
assert g.key_shown and not g.can_next()
g.close()
# ... when nothing answers there, it is the program on the user's computer that is not running: the card says to see to
# that, not to the network or to a company's server
g = fresh()
g.next()
g.pick_company("ollama")
asked["models"] = translator.TranslateError("连接接口超时，请检查网络（必要时在 config.ini 里设置 proxy）。")
g.next()
# (while it is asked which models there are: no company is being asked, and there is no key to ask about)
assert g.busy and "模型" in g.note and not any(word in g.note for word in ("公司", "Key")), "worded for a company and a key: %r" % g.note
names_nobody(g, "the card for the key, while the model on this computer is asked")
settle()
assert g.step == "key" and "是不是开着" in g.note and not errors, (g.step, g.note, errors)
assert not any(word in g.note for word in ("公司", "网络", "config.ini")), "worded for a company and its server: %r" % g.note
names_nobody(g, "the card for the key, when the model on this computer does not answer")
asked["models"] = []                    # it is running, and no model has been put into it yet: that is what is said
g.next()
settle()
assert g.step == "key" and "还没有模型" in g.note and not errors, (g.step, g.note, errors)
assert not any(word in g.note for word in ("公司", "Key", "账户")), "worded for a company and an account: %r" % g.note
names_nobody(g, "the card for the key, when the model program on this computer has no model")
asked["models"] = ["local-a"]           # one put in after all: asked again, and the one model there is needs no picking
g.next()
settle()
assert g.step == "translate" and settings.load_config().model == "local-a", (g.step, g.note)
g.close()
asked["models"] = ["m-a", "m-b"]
print("3c OK a model on the user's own computer: no key is asked for, none typed for another company is taken, and the way on is open")

# 4 ---- every step can be skipped, by its button or by the cross: the last card comes first, then it is over for good
for upto in (0, 1, 2, 3):
    for how in ("skip", "cross"):
        g = fresh()
        for _ in range(upto):
            if g.step == "key":
                g.pick_company("claude")
                g.key.set(KEY)
            g.next()
            settle()
        left = g.step
        (g.skip if how == "skip" else g.cross)()
        assert g.alive and g.step == "end" and g.skipped, (left, how, g.step)
        assert not settings.load_config().guide_done, "not noted before the last card is put away"
        said = " ".join(g.says())
        assert "引导先到这里" in said and "右下角" in said and "Alt + ~" in said and "Alt + 1" in said, said
        (g.next if how == "skip" else g.cross)()
        assert not g.alive and settings.load_config().guide_done, (left, how)
g = fresh()                              # gone through to the end
for _ in range(4):
    if g.step == "key":
        g.pick_company("claude")
        g.key.set(KEY)
    g.next()
    settle()
assert g.step == "end" and not g.skipped and "都好了" in " ".join(g.says())
names_nobody(g, "the last card")
g.next()
assert not g.alive and settings.load_config().guide_done
print("4 OK skipped at any step, by the button or the cross: the last card says where the program is, and then the guide is over for good")

# 5 ---- the keys shown are the ones that are set; "the key below Esc" is said of ~ only
g = fresh(done=False)
app.labels.update(capture="Ctrl+Shift+Q", convert="Alt+2")
g.skip()
said = " ".join(g.says())
assert "Ctrl + Shift + Q" in said and "Alt + 2" in said and "Esc" not in said.replace("Esc 关", ""), said
g.close()
print("5 OK the hotkeys on the cards are the ones that are set")

# 6 ---- one translation: the text to select is in another language than the one translated into, and one this computer reads well
for target, wanted in (("中文", "en"), ("繁體中文", "en"), ("日本語", "en"), ("한국어", "en"), ("English", "not en"), ("Español", "en"), ("Français", "en")):
    g = fresh(target_language=target)
    g.next()
    g.pick_company("claude")
    g.key.set(KEY)
    g.next()
    settle()
    assert g.step == "translate", g.step
    sample = g.sample
    assert sample and sample in g.says() and all(ord(c) < 0x250 for c in sample), (target, sample)   # Latin letters: read well by any Windows
    english = ocr_win.is_english([ocr_win.OcrLine(0, sample, (0, 0, 9, 9))])
    assert english == (wanted == "en"), "translating into %s, the text to select is %r" % (target, sample)
    names_nobody(g, "the card for a translation")
# the translation is there: the card says how to go on. It could not be made: the card says so; a key that is not taken leads back to the key
g.translated()
assert "译文出来了" in g.note
assert g.failed(False) is True and g.step == "translate" and "没翻成" in g.note and "config.ini" not in g.note
assert g.failed(True) is True and g.step == "key" and "不认这个 Key" in g.note and not errors
print("6 OK the text for a first translation is in a language other than the one translated into; a failure is said on the card, and a key that is not taken leads back to the key")

# ... and in the program: a job that fails while the guide is at that step shows no window in the look of an error
from PIL import Image

g = fresh()
g.next()
g.pick_company("claude")
g.key.set(KEY)
g.next()
settle()
app._run_job = lambda job, cfg: None
job = app._start_job(app.cfg, (-3200, -2400, 320, 120), Image.new("RGB", (320, 120), (255, 255, 255)))
app._job_failed(job.id, "API Key 无效或已被停用，请检查 config.ini 里的 api_key。", True, True)   # (offers config.ini; the key refused)
settle()
assert not errors and g.step == "key" and not job.overlay.alive, (errors, g.step)
g.next()
settle()
job = app._start_job(app.cfg, (-3200, -2400, 320, 120), Image.new("RGB", (320, 120), (255, 255, 255)))
app._job_done(job.id, fanyi.Rendered(Image.new("RGB", (320, 120), (240, 240, 240)), "译文", "", parts=[]))
settle()
assert g.step == "translate" and "译文出来了" in g.note and not errors
job.overlay.close()
g.close()
print("6b OK in the program: a failed job at that step goes to the card, not to an error window; a finished one is told to the card")

# 7 ---- one conversion: a real input box of Windows in the card, and the language to convert into can be picked there
g = fresh()
for _ in range(3):
    if g.step == "key":
        g.pick_company("claude")
        g.key.set(KEY)
    g.next()
    settle()
assert g.step == "convert" and g.box, g.step
names_nobody(g, "the card for a conversion")
assert [code for code, _ in g.languages] == [code for code, _ in i18n.LANGUAGES + i18n.MORE_LANGUAGES]
assert g.language == "en", "the language that is set is the one shown: %r" % g.language
found = {}


def ask_box(window=g.box):
    session = inputbox.Session()
    if session.box_is(window):
        box = session.box()
        found.update(kind=box.kind, whole=box.whole, selected=box.selection)
        inputbox.user32.SendMessageW(window, 0x00B1, 0, -1)   # (all of it is selected, as the program selects it to take it)
        time.sleep(0.2)
        found.update(all=session.box().selection, lines=session.box_lines(), where=session.box_rect())
        inputbox.user32.SendMessageW(window, 0x00B1, 0, 0)
    session.close()


inputbox.user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
worker = threading.Thread(target=ask_box, daemon=True)   # asked from another thread, as the program asks; the window answers on this one
worker.start()
end = time.monotonic() + 20
while worker.is_alive() and time.monotonic() < end:
    app.root.update()
    time.sleep(0.01)
assert found.get("kind") == inputbox.EDITABLE and found.get("whole") == g.box_text() and "明天" in found["whole"], found
# Seen at the first trial on the screen: the sentence stayed selected for as long as the answer took, no light passed
# over it, and it was not typed in line by line. The program takes a selection it made away again only from a box
# that says what is selected in it, and lays its light and its typing only over a box that says where its lines are
assert found["selected"] == "" and found["all"] == g.box_text(), "the box does not say what is selected in it: %r, %r" % (found["selected"], found["all"])
left, top, right, bottom = found["where"]
assert found["lines"] and all(left - 2 <= a and top - 2 <= b and c <= right + 2 and d <= bottom + 2 for a, b, c, d in found["lines"]), \
    "the box does not say where the lines of its text are: %r in %r" % (found["lines"], found["where"])
g.pick_language("ja")
assert settings.load_config().convert_language == i18n.NAMES["ja"] and g.language == "ja"
g.close()
g = fresh(ui_language="English", convert_language="English")   # the language the sentence in the box is written in: nothing is shown as picked
for _ in range(3):
    if g.step == "key":
        g.pick_company("claude")
        g.key.set(KEY)
    g.next()
    settle()
assert g.step == "convert" and g.language is None and "meeting" in g.box_text(), (g.step, g.language, g.box_text())
g.pick_language("es")
assert settings.load_config().convert_language == i18n.NAMES["es"]
g.close()
i18n.set_language("zh")
g = fresh()                              # the hotkey for conversions is switched off: that step is left out
app.labels["convert"] = ""
for _ in range(3):
    if g.step == "key":
        g.pick_company("claude")
        g.key.set(KEY)
    g.next()
    settle()
assert g.step == "end" and not g.skipped and "输入框转换" not in " ".join(g.says()), g.step
g.close()
print("7 OK the box for a first conversion is one the program takes for an input box; the language to convert into is picked on the card")

# 8 ---- after the guide, a hotkey without a key brings the card for the key, not a window in the look of an error
g = fresh(done=True)
assert g is None
assert app._checked_config() is None
settle()
g = app.guide
assert g and g.alive and g.only_key and g.step == "key" and not errors, (g and g.step, errors)
assert app._checked_config() is None and app.guide is g, "asked again, the same card stays: no second one"
g.pick_company("deepseek")
g.key.set(KEY)
g.next()
settle()
g.pick_model("m-a")
g.next()
settle()
assert not g.alive and settings.load_config().api_key == KEY and settings.load_config().model == "m-a" and app._checked_config() is not None
g = fresh()                              # the guide is up, at its first card, and a hotkey is pressed: the same card goes on to the key
assert app._checked_config() is None and app.guide is g and g.step == "key" and not errors
g.close()
print("8 OK without a key a hotkey brings the card for the key; with the guide up, the guide goes on to it")

# 9 ---- every sentence of the guide is there in each of the interface's languages
missing = [(text, code) for text in guide.WORDS for code in ("zh-tw", "en", "ja", "ko") if not i18n.STRINGS.get(text, {}).get(code)]
assert not missing, "not translated: %r" % missing[:6]
originals = [text for text in guide.WORDS if len(text) > 6 and not text.isascii()]
for code in ("zh-tw", "en", "ja", "ko"):
    g = fresh(ui_language=i18n.NAMES[code])
    assert i18n.current() == code
    for _ in range(4):
        said = g.says()
        left = [text for text in said if text in originals and i18n.STRINGS[text][code] != text]
        assert said and not left, "with the interface in %s, the card for %r still says in Chinese: %r" % (i18n.NAMES[code], g.step, left)
        if g.step == "key":
            g.pick_company("claude")
            g.key.set(KEY)
        g.next()
        settle()
    assert g.step == "end"
    g.close()
i18n.set_language("zh")
print("9 OK every sentence of the guide is there in the five languages of the interface")
print("ALL OK")
