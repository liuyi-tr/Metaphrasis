"""Converting the text selected in an input box: the request, the settings, and the flow in the main program.
Everything outside this process is faked: no API, no keys sent to any window, no real clipboard. No cost.
usage: test_convert.py [app dir]"""
import json, os, sys, tempfile, threading, time, types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from _app import APP
os.environ["NO_PROXY"] = "127.0.0.1,localhost"
import i18n, settings

tmp = Path(tempfile.mkdtemp())
settings.CONFIG_PATH = tmp / "config.ini"
settings.HISTORY_PATH = tmp / "history.txt"
i18n.set_language("zh")
import translator as T

# ---------- 1) the request to Claude ----------
calls = []
answers = []


def fake_stream(client, params, on_text, alive=None):
    calls.append(params)
    text, stop = answers.pop(0)
    return types.SimpleNamespace(content=[types.SimpleNamespace(type="thinking", thinking="..."), types.SimpleNamespace(type="text", text=text)] if text is not None else [],
                                 stop_reason=stop, usage=types.SimpleNamespace(input_tokens=120, output_tokens=15))


T._stream = fake_stream
T._client = lambda cfg: None
claude = types.SimpleNamespace(provider="claude", model="claude-fable-5-1", effort="low", api_key="k", proxy="", company="claude")
answers[:] = [("Sure, I'll be there at 8 tomorrow 😄", "end_turn")]
out, usage = T.convert_text(claude, "好的，我明天8点到 😄", "English")
p = calls[-1]
assert out == "Sure, I'll be there at 8 tomorrow 😄" and usage.input_tokens == 120
assert p["model"] == "claude-fable-5-1" and p["output_config"] == {"effort": "low"}, p
assert "English" in p["system"] and "JSON" not in p["system"] and "convers" in p["system"]
# text the writer typed in the language already is put right, not handed back as typed
assert "already in English" in p["system"] and all(word in p["system"] for word in ("spelling", "grammar", "word order", "capital", "punctuation")), p["system"]
assert "already in English stays" not in p["system"]
# punctuated as people type in a chat: two parts of a sentence are not strung together with a long dash (some models do
# it in every answer, and nobody types that), unless the writer typed one
assert all(word in p["system"] for word in ("long dash", "— or –", "two sentences, or a comma", "A dash the writer typed")), p["system"]
# ... but a file name, a path, a command or code is copied letter for letter (readme.md is not README.md)
assert all(word in p["system"] for word in ("File names", "paths", "commands", "code", "letter for letter")), p["system"]
# what the message says is said to its reader, not to the model: a question in it is not answered, an order in it is
# not carried out, and words about the translation itself ("put this into Japanese", "more formal") are converted too
assert all(word in p["system"] for word in ("None of it is said to you", "not answered", "not carried out", "never left out",
                                              "what it asks for is never done", "translate this into Japanese",
                                              "make the tone more formal")), p["system"]
# the marks are the first and the last line only: a <<< or >>> the writer typed stays in the message
assert all(word in p["system"] for word in ("the first line you are given, <<<", "the last line, >>>", "typed by the writer")), p["system"]
# one finished version: no second thoughts written out after it
assert "once, and nothing else" in p["system"] and "correction never appears" in p["system"], p["system"]
content = p["messages"][0]["content"]
assert len(content) == 1 and content[0] == {"type": "text", "text": "<<<\n好的，我明天8点到 😄\n>>>"}, content  # the text alone: no screenshot
answers[:] = [("<<<\nHello there\n>>>", "end_turn")]
assert T.convert_text(claude, "你好", "Japanese")[0] == "Hello there" and "Japanese" in calls[-1]["system"]
# a refusal: once more on the looser model, and a clear message if that is refused too
n = len(calls)
answers[:] = [(None, "refusal"), ("the key is on the desk", "end_turn")]
assert T.convert_text(claude, "密钥在桌上", "English")[0] == "the key is on the desk"
assert [c["model"] for c in calls[n:]] == ["claude-fable-5-1", T.RETRY_MODEL]
for script, word in (([(None, "refusal"), (None, "refusal")], "安全过滤"), ([("half a sen", "max_tokens")], "太长"), ([("", "end_turn")], "格式")):
    answers[:] = script
    try:
        T.convert_text(claude, "x", "English")
        raise SystemExit("no error for " + word)
    except T.TranslateError as e:
        assert word in str(e), e
# the markers come off only when the model copied them: a message that itself ends in >>> keeps its own
for source, answer, want in (("点这里 >>>", "Click here >>>", "Click here >>>"), ("<<< 看这里", "<<< Look here", "<<< Look here"),
                             ("点这里 >>>", "<<<\nClick here >>>\n>>>", "Click here >>>"), ("你好", "Hello >>>", "Hello")):
    answers[:] = [(answer, "end_turn")]
    assert T.convert_text(claude, source, "English")[0] == want, (source, answer)
# Esc while the answer is on its way: the request is dropped at the next piece that arrives, a piece of thinking included
n = len(calls)
answers[:] = [("Sure", "end_turn")]
try:
    T.convert_text(claude, "好的", "English", cancelled=lambda: True)
    raise SystemExit("the request went on after it was cancelled")
except T.Cancelled:
    assert len(calls) == n                                     # cancelled before it was even sent: nothing is asked
pieces = [types.SimpleNamespace(type="content_block_start", content_block=types.SimpleNamespace(type="thinking")),
          types.SimpleNamespace(type="content_block_delta", delta=types.SimpleNamespace(type="thinking_delta", thinking="hm")),
          types.SimpleNamespace(type="content_block_delta", delta=types.SimpleNamespace(type="text_delta", text="Sure"))]
seen = []


class FakeEvents(list):
    def get_final_message(self):
        return "the whole answer"


def stop_at_second():
    seen.append(1)
    if len(seen) == 2:
        raise T.Cancelled()


try:
    T._consume(FakeEvents(pieces), lambda text: seen.append(text), stop_at_second)
    raise SystemExit("the thinking went on after Esc")
except T.Cancelled:
    assert seen == [1, 1]                                      # stopped at the piece of thinking, before any text
assert T._consume(FakeEvents(pieces), lambda text: None) == "the whole answer"
# ... and a refused request is not sent again to the other model once Esc has been pressed
state = {"esc": False}


def refuse_then_esc(client, params, on_text, alive=None):
    state["esc"] = True
    return fake_stream(client, params, on_text)


T._stream = refuse_then_esc
n = len(calls)
answers[:] = [(None, "refusal"), ("the key is on the desk", "end_turn")]
try:
    T.convert_text(claude, "密钥在桌上", "English", cancelled=lambda: state["esc"])
    raise SystemExit("a second request was made after Esc")
except T.Cancelled:
    assert len(calls) == n + 1
T._stream = fake_stream
answers[:] = [("Sure", "end_turn")]
assert T.convert_text(claude, "好的", "English", cancelled=lambda: False)[0] == "Sure"
print("1 OK Claude: text only, no JSON, effort passed on; markers stripped; refusal retried on", T.RETRY_MODEL, "; Esc drops the request")

# ---------- 2) the request to an OpenAI-compatible API ----------
SEEN = []
REPLY = {"text": "On my way!"}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append(body)
        if "response_format" in body:
            self.send_response(400); self.end_headers(); self.wfile.write(b'{"error": "response_format not wanted here"}')
            return
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
        answer = REPLY["text"]
        for _ in range(REPLY.get("thinking", 0)):  # a model that thinks first: pieces with no text in them
            self.wfile.write(("data: " + json.dumps({"choices": [{"delta": {"reasoning_content": "hm"}, "finish_reason": None}]}) + "\n\n").encode())
            self.wfile.flush()
        for i in range(0, len(answer), 5):
            self.wfile.write(("data: " + json.dumps({"choices": [{"delta": {"content": answer[i:i + 5]}, "finish_reason": None}]}) + "\n\n").encode())
        self.wfile.write(("data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": "stop"}]}) + "\n\ndata: [DONE]\n\n").encode())


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
deep = types.SimpleNamespace(provider="openai", base_url=f"http://127.0.0.1:{srv.server_address[1]}/v1", api_key="test", model="deepseek-flash",
                             vision="auto", proxy="", effort="off", company="deepseek")
assert T.convert_text(deep, "我在路上了！", "English")[0] == "On my way!"
body = SEEN[-1]
assert len(SEEN) == 1 and "response_format" not in body and body["thinking"] == {"type": "disabled"}, body
assert "输出格式" not in body["messages"][0]["content"] and "English" in body["messages"][0]["content"]
assert body["messages"][1]["content"] == [{"type": "text", "text": "<<<\n我在路上了！\n>>>"}]
REPLY["text"] = "<think>\nthey are on the way {so}\n</think>\n\nBe right {there}!"
assert T.convert_text(deep, "马上到", "English")[0] == "Be right {there}!"
REPLY.update(text="On my way!", thinking=3)
n = len(SEEN)
try:
    T.convert_text(deep, "我在路上了！", "English", cancelled=lambda: len(SEEN) > n)   # Esc as soon as the request is out
    raise SystemExit("the request went on after Esc")
except T.Cancelled:
    pass
assert T.convert_text(deep, "我在路上了！", "English", cancelled=lambda: False)[0] == "On my way!"
REPLY.pop("thinking")
print("2 OK other companies: plain text asked for (no JSON mode), thinking setting sent, <think> dropped, braces kept")

# ---------- 3) settings ----------
old = settings.default_config("zh").replace("; 不想用这个功能，就写 convert = off\nconvert = Alt+1\n", "")
head, _, tail = old.partition("; 输入框转换成哪种语言")
old = head + tail[tail.index("; 框选的内容本来就是"):]
assert "convert" not in old
settings.CONFIG_PATH.write_bytes(old.replace("api_key =", "api_key = sk-ant-TEST0000", 1).encode("utf-8"))
cfg = settings.load_config()
assert cfg.convert_hotkey == "Alt+1" and cfg.convert_language == "English"
text = settings.CONFIG_PATH.read_text(encoding="utf-8")
assert text.count("convert_language = English") == 1 and "输入框转换成哪种语言" in text
# (and how the answer goes into the box: line by line with the typing, unless the user writes false. A fresh file says
# so in either language; an older one gets the line, once)
assert cfg.convert_typing is True and text.count("convert_typing = true") == 1 and text.rstrip().endswith("convert_typing = true"), text[-200:]
assert all(settings.default_config(lang).count("\nconvert_typing = true\n") == 1 for lang in ("zh", "en"))
settings.load_config()
assert settings.CONFIG_PATH.read_text(encoding="utf-8") == text  # added once, not again
settings.set_option("convert_language", "日本語")
assert settings.load_config().convert_language == "日本語" and settings.english_name("日本語") == "Japanese"
for written, means in (("false", False), ("off", False), ("true", True)):
    settings.set_option("convert_typing", written)
    assert settings.load_config().convert_typing is means and settings.CONFIG_PATH.read_text(encoding="utf-8").count("convert_typing = " + written) == 1
assert settings.english_name("简体中文") == "Simplified Chinese" and settings.english_name("Français") == "Français" and settings.english_name("") == "English"
settings.CONFIG_PATH.write_bytes(settings.default_config("en").replace("convert = Alt+1", "convert = Ctrl+Shift+F9").encode("utf-8"))
assert settings.load_config().convert_hotkey == "Ctrl+Shift+F9"
assert settings.load_config().convert_typing is True and "line by line" in settings.CONFIG_PATH.read_text(encoding="utf-8")
assert settings.localize_config_comments("zh") and "输入框转换成哪种语言" in settings.CONFIG_PATH.read_text(encoding="utf-8")
assert "一行一行" in settings.CONFIG_PATH.read_text(encoding="utf-8") and "line by line" not in settings.CONFIG_PATH.read_text(encoding="utf-8")
print("3 OK settings: an older config gets the new options once; hotkey, language and the way the answer goes in can be changed; comments switch language")

# ---------- 4) what Windows says about the focused control -> may we type there? ----------
import inputbox as ib


def found(type=50033, password=False, has_value=False, value_read_only=None, selection=None, read_only=None, whole=None, **more):
    return dict(type=type, password=password, has_value=has_value, value_read_only=value_read_only, selection=selection, read_only=read_only, whole=whole, **more)


table = [(None, ib.UNKNOWN),
         (found(type=ib._EDIT, password=True, has_value=True, value_read_only=False), ib.PASSWORD),
         (found(type=ib._EDIT, has_value=True, value_read_only=False, selection="你好", read_only=False), ib.EDITABLE),   # a chat box
         (found(type=ib._EDIT, has_value=True, value_read_only=True, selection="你好", read_only=True), ib.READ_ONLY),    # a locked field
         (found(type=50030, has_value=True, value_read_only=True, selection="网页上的字", read_only=True), ib.READ_ONLY),  # a web page
         (found(type=50030, selection="文档", read_only=False), ib.EDITABLE),                                            # a document being edited
         (found(type=50030, selection="文档", read_only=True), ib.READ_ONLY),                                             # a document being read
         (found(type=ib._EDIT), ib.EDITABLE),
         (found(type=50000), ib.UNKNOWN), (found(type=50006), ib.UNKNOWN), (found(type=50033), ib.UNKNOWN),              # button, picture, bare pane
         (found(type=50033, selection="some text"), ib.UNKNOWN),
         # as a browser reports them (measured in Edge): things that hold a value which can be changed, but are no text boxes
         (found(type=50002, has_value=True, value_read_only=False, whole=""), ib.UNKNOWN),                              # a checkbox
         (found(type=50013, has_value=True, value_read_only=False, whole=""), ib.UNKNOWN),                              # a radio button
         (found(type=50015, has_value=True, value_read_only=False, whole="50"), ib.UNKNOWN),                            # a slider
         (found(type=50003, has_value=True, value_read_only=False, whole="one"), ib.UNKNOWN),                           # a drop-down list
         (found(type=50008, has_value=True, value_read_only=False, whole=""), ib.UNKNOWN),                              # a list
         (found(type=50000, has_value=True, value_read_only=False, whole=""), ib.UNKNOWN),                              # a switch
         (found(type=50016, has_value=True, value_read_only=False, whole="0"), ib.UNKNOWN),                             # a date field
         (found(type=50033, has_value=True, value_read_only=False, whole="x"), ib.UNKNOWN),                             # some pane with a value
         # ... and the places where text is typed
         (found(type=50026, selection="", read_only=False, whole="今晚一起吃饭吗"), ib.EDITABLE),                          # a chat box made of a plain editable block
         (found(type=50003, has_value=True, value_read_only=False, selection="", read_only=False, whole="搜索"), ib.EDITABLE),  # a search box with suggestions
         (found(type=50016, has_value=True, value_read_only=False, selection="", read_only=False, whole="5"), ib.EDITABLE),   # a number field
         (found(type=50030, has_value=True, value_read_only=False), ib.EDITABLE),                                        # a rich text box that says no more
         # terminals say they can be typed into, but Ctrl+C and Ctrl+V mean other things there
         (found(type=50030, selection="", read_only=False, whole="C:\\>", window="ConsoleWindowClass"), ib.UNKNOWN),       # the Windows console
         (found(type=50020, selection="", read_only=False, whole="PS>", **{"class": "TermControl"}, window="CASCADIA_HOSTING_WINDOW_CLASS"), ib.UNKNOWN),  # Windows Terminal
         (found(type=50020, selection="", read_only=False, whole="PS>"), ib.UNKNOWN),                                    # anything that calls itself plain text
         (found(type=ib._EDIT, has_value=True, value_read_only=False, selection="", read_only=False, whole="￼", **{"class": "xterm-helper-textarea"}), ib.UNKNOWN),  # the terminal in VS Code
         (found(type=ib._EDIT, has_value=True, value_read_only=False, selection="", read_only=False, whole="hi", **{"class": "chat-input"}, window="Chrome_WidgetWin_1"), ib.EDITABLE)]
for info, want in table:
    assert ib.classify(info) == want, (info, want, ib.classify(info))
assert all(ib.blank(x) for x in (None, "", "  \n", "￼", "\u200b", "\ufeff\u200b ")) and not ib.blank(" a ")
print("4 OK input boxes are told apart from pages, pictures, buttons, checkboxes, lists, sliders, terminals, locked fields and password boxes")

# ---------- 5) the flow in the main program, with the outside world faked ----------
import fanyi

# (the groups up to 5b look at the usual way of putting the answer in, so the line-by-line way, which a fresh settings
# file gives, is written off here; 5b switches it on)
fresh = settings.default_config("zh").replace("api_key =", "api_key = sk-ant-TEST0000", 1).replace("ui_language = auto", "ui_language = 简体中文")
settings.CONFIG_PATH.write_bytes(fresh.encode("utf-8"))
assert settings.load_config().convert_typing is True
settings.CONFIG_PATH.write_bytes(fresh.replace("convert_typing = true", "convert_typing = false").encode("utf-8"))
app = fanyi.App()
assert app.cfg.convert_typing is False
app.labels = {"capture": "Alt+~", "toggle": "Ctrl+Alt+Y", "convert": "Alt+1"}
esc_key = []  # every time the program takes hold of the Esc key (True) or lets go of it (False)
app.hotkeys = types.SimpleNamespace(bindings={"convert": ("Alt+1", 1, 0x31)}, set_esc=esc_key.append)
app._prewarm = staticmethod(lambda cfg: None)
toasts, errors, shown, notes = [], [], [], []
app.toast = lambda text, *a, **k: notes.append(text) if text.startswith("正在转换") else toasts.append(text)  # the "working on it" note is not a result
app.show_error = lambda message, *a, **k: errors.append(message)
app._show_converted = shown.append
world = {}
keys = []   # what would have been sent to the other program
waits = []  # how long each Ctrl+C was given to show up on the clipboard
asked = []  # what would have been sent to the API
story = []  # what happens at the box, in order: the keys, what is laid over it meanwhile, and the request to the API
layers = []  # everything that was laid over the box
WHOLE = "前面一句。我明天再回你"
BOX, ELSEWHERE = 11, 99  # the window the box is in, and another program's window


def reset(kind=ib.EDITABLE, selection="我明天再回你", copied="我明天再回你", clipboard="旧的剪贴板内容", move=None, answer="I'll get back to you tomorrow",
          whole=WHOLE, select_works=True, reachable=True, typing=False, early=None, keepable=True, deaf=False, busy=False,
          rect=(100, 200, 700, 260), slow=0, back=0):
    """A pretend input box in a pretend window. selection / whole: what the box reports (None = it cannot say).
    copied: what Ctrl+C yields for the user's own selection. move: what the user does while the API works.
    early: what the user does right after the hotkey, before any key has been sent. keepable: can what is on the
    clipboard be put back? deaf: the box ignores Ctrl+V. busy: another program is holding the clipboard.
    rect: where the box says it is on the screen (None = it does not say). slow: how many times the box says nothing
    of itself right after it is given the keyboard back (a program built on a browser, just brought to the front).
    back: the user, gone to another program, comes back to the box by themselves after the program has looked that
    many times (0 = they stay away)."""
    world.clear()
    world.update(kind=kind, selection=selection, copied=copied, clipboard=clipboard, move=move, answer=answer, pasted=None, whole=whole,
                 select_works=select_works, all_selected=False, reachable=reachable, typing=typing, early=early, keepable=keepable,
                 deaf=deaf, busy=busy, holding=False, seq=1, hang=None, rect=rect,
                 window=BOX, on="box", hidden=None, marked=None, returns=0, slow=slow, waking=0, back=back)
    del keys[:], asked[:], toasts[:], errors[:], shown[:], notes[:], waits[:], story[:], layers[:], lights[:]


class FakeSession:
    seen = "a place made up for the test"  # what the real one notes down for the log
    closed = False

    def look(self, tries=3, pause=0.35, keep=False):  # the place that has the keyboard now
        now = ib.Focus(world["kind"], world["selection"], world["whole"]) if world["window"] == BOX and world["on"] == "box" else ib.Focus(ib.UNKNOWN, None, None)
        if world["waking"] and world["window"] == BOX and world["on"] == "box":  # just back in front: not ready to describe its box yet
            world["waking"] -= 1
            now = ib.Focus(world["kind"], None, None) if world["waking"] % 2 else ib.Focus(ib.UNKNOWN, None, None)
        if keep and world["early"] == "window":      # ... and right after the hotkey the user clicks into another program
            world["window"], world["on"] = ELSEWHERE, "theirs"
        elif keep and world["early"] == "esc":       # ... or presses Esc
            run = app._convert_run
            app.events.put(("hotkey", "esc"))
            end = time.monotonic() + 3
            while not run.cancelled and time.monotonic() < end:
                real_sleep(0.005)
        return now

    def box(self):
        return ib.Focus(world["kind"], world["selection"], world["whole"])

    def box_focused(self):
        if world.get("slow to answer") and threading.current_thread().name == "unselect":
            real_sleep(0.3)   # (the session's own thread answers Esc's question late: meanwhile the conversion has come to its end)
        if self.closed:
            return False      # (a closed session answers nothing: the real one gives up waiting after a while)
        return world["window"] == BOX and world["on"] == "box"

    def mark_away(self):
        world["marked"] = world["on"]

    def focus_box(self):
        if world["reachable"] and world["window"] == BOX:
            world["on"] = "box"
            world["waking"] = world["slow"]
            if world["hidden"] is not None:  # a box shows its selection again when it gets the keyboard back
                world["selection"], world["hidden"] = world["hidden"], None
        return world["reachable"]

    def focus_away(self):
        world["on"] = world["marked"]
        world["returns"] += 1
        return True

    def box_rect(self):
        return world["rect"]

    def box_lines(self):
        r = world["rect"]
        return [(r[0] + 8.5, r[1] + 6.25, r[2] - 40.75, r[3] - 6.5)] if r and world.get("lines", True) else []

    def box_scroll(self, within=None):
        return None  # (it does not say how its text is scrolled: all it holds is seen)

    def close(self):
        self.closed = True


def fake_foreground(window):
    if window == BOX and not world["reachable"]:
        return
    if window != world["window"]:
        world["returns"] += window != BOX
        world["window"] = window
        world["on"] = "box" if window == BOX else "theirs"  # a window gives the keyboard to whatever had it last


def fake_chord(key):
    name = {0x41: "Ctrl+A", 0x43: "Ctrl+C", 0x56: "Ctrl+V", 0x27: "Right"}[key]
    keys.append(name)
    story.append(name)
    assert world["window"] == BOX and world["on"] == "box", "a key was sent while the box did not have the keyboard"
    assert not world["holding"], "a key was sent while the user was holding Ctrl"
    if key == 0x41 and world["select_works"]:
        world["all_selected"] = True
        if world["selection"] is not None:
            world["selection"] = world["whole"]
    elif key == 0x27:                               # the selection collapses, the caret goes to its end
        world["all_selected"] = False
        if world["selection"] is not None:
            world["selection"] = ""
    elif key == 0x56:
        if world["move"] == "esc, too late":        # the key comes when the text is already going in
            app.events.put(("hotkey", "esc"))
        if not world["deaf"]:                       # the box puts what is on the clipboard in the selection's place
            text, old = world["clipboard"], world["whole"]
            world["pasted"] = text
            if old is not None:
                chosen = old if world["all_selected"] else (world["selection"] or world["copied"] or "")
                world["whole"] = old.replace(chosen, text, 1) if chosen else old + text
            if world["selection"] is not None:
                world["selection"] = ""
            world["all_selected"] = False
        if world["move"] == "copies right after":   # ... and the user copies something else straight away
            world["clipboard"], world["seq"] = "粘贴之后复制的", world["seq"] + 1


def fake_copy(owner, timeout=1.0):
    waits.append(timeout)
    fake_chord(0x43)
    if world["move"] == "esc while it copies" and world["all_selected"]:   # Esc, as the program's own selection is copied
        run = app._convert_run
        app.events.put(("hotkey", "esc"))
        end = time.monotonic() + 3
        while (not run.cancelled or run._made is not None) and time.monotonic() < end:   # (and Esc has set about taking it away)
            real_sleep(0.005)
    copied = world["real_whole"] if world["all_selected"] else world["copied"]
    if copied == "<a picture>":                     # the program copied something that is not text
        world["clipboard"], world["seq"] = copied, world["seq"] + 1
        return None
    if copied is None:
        return None
    world["clipboard"], world["seq"] = copied, world["seq"] + 1
    return copied


def fake_set(text, owner, passing=False):
    if world["busy"]:
        raise OSError("clipboard busy")
    world["clipboard"], world["seq"] = text, world["seq"] + 1
    if world["move"] == "holds ctrl at the end":    # on the way to a shortcut of their own
        world["holding"] = True
    elif world["move"] == "leaves at the end":
        world["on"] = "other field"


def fake_restore(saved, owner):
    if saved is not None:
        world["clipboard"], world["seq"] = saved[13], world["seq"] + 1


def fake_convert(cfg, text, language, cancelled=None):
    asked.append((text, language))
    story.append("API")
    real_sleep(0.05)
    world["lit"] = [light.on for light in lights]  # is the light passing over the box while the API works?
    move = world["move"]
    if move in ("esc", "esc, answer arrives anyway", "esc, request hangs"):  # the user presses Esc while the API works
        hang = world["hang"]
        app.events.put(("hotkey", "esc"))
        end = time.monotonic() + 3
        while not cancelled() and time.monotonic() < end:
            real_sleep(0.005)
        assert cancelled(), "Esc did not reach the conversion"
        if move == "esc":
            raise T.Cancelled()  # the request is dropped at the next piece of the answer
        if move == "esc, request hangs":  # nothing comes from the API for a long while, and then an error
            hang.wait(10)
            raise T.TranslateError("额度不足")
        # (otherwise: the whole answer had already arrived; it is handed back as usual)
    if move == "copies something":   # the user copies something of their own while the API works
        world["clipboard"], world["seq"] = "用户刚复制的", world["seq"] + 1
    if move in ("copies what cannot be kept", "edits the box, copies what cannot be kept"):  # ... something of a kind that could not be put back (only its own program knows it)
        world["clipboard"], world["keepable"], world["seq"] = "<只有原软件才认的东西>", False, world["seq"] + 1
    if move == "window":            # clicks into another program; the selection stays in the box
        world["window"], world["on"] = ELSEWHERE, "theirs"
    elif move == "field":           # clicks into another field of the same window; the box hides its selection meanwhile
        world["on"], world["hidden"], world["selection"] = "other field", world["selection"], ""
    elif move == "field, selection lost":
        world["on"], world["selection"], world["all_selected"] = "other field", "", False
    elif move == "click in the box":  # the caret moves, nothing is selected any more, the text is the same
        world["selection"], world["all_selected"] = "", False
    elif move in ("edits the box", "edits the box, copies what cannot be kept"):
        world["selection"], world["all_selected"], world["whole"] = "", False, world["whole"] + "，再加一句"
    elif move == "selects something else":
        world["selection"], world["all_selected"] = "别的字", False
    if isinstance(world["answer"], Exception):
        raise world["answer"]
    return world["answer"], types.SimpleNamespace(input_tokens=100, output_tokens=10)


def over_box(box):
    """Is this the box, and the little more above and below it that its lines are drawn on? (Nothing to its sides.)"""
    r = world["rect"]
    return bool(r) and box[0] == r[0] and box[2] == r[2] and 2 <= r[1] - box[1] == box[3] - r[3] <= 8


class FakeLayer:  # a picture of the box laid over it: here only what is done with it is noted
    def __init__(self, box, picture, scale, **more):
        # (it must be the box, as big as what it covers, and only while the keyboard is in the box)
        self.fine = (over_box(box) and picture.size == (box[2] - box[0], box[3] - box[1])
                     and world["window"] == BOX and world["on"] == "box")
        self.go_at, self.off = None, False
        self.box, self.picture = box, picture  # (as the real one keeps them)
        layers.append(self)

    def up(self):
        story.append(self.name + " up")
        return True

    def landed(self, where=None):  # (the new text is in: said before the layer is told to go)
        pass

    def go(self, after=0.0, where=None, pages=None):
        if self.go_at is None:
            self.go_at = after
            story.append(self.name + " goes")

    def close(self):
        self.off = True
        story.append(self.name + " off")


import convert_fx
from PIL import Image


class FakeLight:  # the light that passes over the text while the answer is awaited: here only whether it is on
    def __init__(self, screen_box, scale, halo=True):
        assert halo is False, "over an input box the light is on the letters only, with no glow round them"
        x, y, w, h = screen_box
        assert world["window"] == BOX and world["on"] == "box" and over_box((x, y, x + w, y + h)), "the light was put where the box is not"
        self.on, self.alive, self.closing_at, self.text, self.size = False, True, None, None, (w, h)
        lights.append(self)

    def place(self, crop, lines):
        assert crop.size == self.size and lines, (crop.size, lines)
        assert all(type(v) is int and 0 <= v <= max(crop.size) for line in lines for v in line.box), [line.box for line in lines]
        self.on = True

    def close(self):
        self.on, self.alive, self.closing_at = False, False, 0

    close_now = close


lights = []
convert_fx.waiting_fx.Shimmer = FakeLight
ib.keys_down = lambda: world.get("typing_now", False)
convert_fx.Cover, convert_fx.Change = type("Cover", (FakeLayer,), {"name": "cover"}), type("Change", (FakeLayer,), {"name": "change"})
convert_fx.grab = lambda box: Image.new("RGB", (box[2] - box[0], box[3] - box[1]), "white")
ib.Session = FakeSession
ib._chord, ib._tap, ib.copy_selection, ib.set_clipboard_text = fake_chord, fake_chord, fake_copy, fake_set
ib.snapshot = lambda owner: {13: world["clipboard"]} if world["keepable"] else None
ib.clipboard_kinds = lambda owner: "<the kinds, for the log>"  # (the real clipboard is not opened: it is the user's)
ib.restore = fake_restore
ib.sequence = lambda: world["seq"]
def fake_front():
    if world["back"] and world["window"] == ELSEWHERE:  # the user comes back to the box by themselves
        world["back"] -= 1
        if not world["back"]:
            world["window"], world["on"], world["waking"] = BOX, "box", world["slow"]
    return world["window"]


ib.focus_place = lambda: (fake_front(), 22)
ib._front = fake_front
fanyi.CONVERT_WAIT = 0.25  # (how long a finished conversion waits for a user who has gone elsewhere: minutes, in earnest)
ib._hands_off = lambda quiet=0.6, timeout=4.0: not world["typing"]
def fake_keys_up(extra=(), timeout=2.0):
    if world["holding"] and world.get("held for"):   # (a key held for so many looks, let go right after the last of them)
        world["held for"] -= 1
        world["holding"] = bool(world["held for"])
        return False
    return not world["holding"]


ib.wait_keys_up = fake_keys_up
T.convert_text = fake_convert
real_sleep = time.sleep
fanyi.time.sleep = lambda s: real_sleep(min(s, 0.01))
ib.time = types.SimpleNamespace(sleep=lambda s: real_sleep(min(s, 0.005)), monotonic=time.monotonic)


def go(real_whole=WHOLE):
    world["real_whole"] = real_whole
    app._handle(("hotkey", "convert"))
    for _ in range(600):
        while not app.events.empty():
            app._handle(app.events.get_nowait())
        if not app.converting and not any(t.name in ("convert", "unselect") for t in threading.enumerate()) and app.events.empty():
            assert all(layer.go_at is not None or layer.off for layer in layers), ("something was left lying over the box", story)
            assert all(layer.fine for layer in layers), ("something was laid where the box is not, or while the user was elsewhere", story)
            return
        real_sleep(0.01)
    raise SystemExit("the conversion did not finish")


ENGLISH = "I'll get back to you tomorrow"
reset()
go()
assert keys == ["Ctrl+C", "Ctrl+V"] and world["pasted"] == ENGLISH and world["whole"] == "前面一句。" + ENGLISH, (keys, world)
# while the answer is awaited the light passes over the text of the box, as over a screenshot being translated; it is
# out when the result goes in
assert world["lit"] == [True] and len(lights) == 1 and not lights[0].on, (world["lit"], lights)
for selection, copied in (("我明天再回你", "我明天再回你"), ("", None)):
    reset(selection=selection, copied=copied, move="esc")           # Esc: it goes out
    go()
    assert world["lit"] == [True] and not lights[0].on, world["lit"]
    reset(selection=selection, copied=copied, move="window")        # the user goes to another program: it goes out at once, not when they are back
    world["real_whole"] = WHOLE
    app._handle(("hotkey", "convert"))
    end = time.monotonic() + 3
    while ("lit" not in world or lights[0].on) and time.monotonic() < end:
        while not app.events.empty():
            app._handle(app.events.get_nowait())
        real_sleep(0.01)
    assert world.get("lit") == [True] and not lights[0].on and world["window"] == ELSEWHERE, (world.get("lit"), story, toasts, app.converting)
    go_on = time.monotonic() + 3
    while any(t.name == "convert" for t in threading.enumerate()) and time.monotonic() < go_on:
        while not app.events.empty():
            app._handle(app.events.get_nowait())
        real_sleep(0.01)
reset(rect=None)                                                    # a box that does not say where it is: no light, and the text is converted all the same
go()
assert world["pasted"] == ENGLISH and lights == [], lights
assert waits == [3.0]  # the box has shown what is selected: the copy is certain to come, and is waited for
assert asked == [("我明天再回你", "English")] and world["clipboard"] == "旧的剪贴板内容" and not errors and not toasts, (asked, world, errors, toasts)
assert not settings.HISTORY_PATH.exists()  # nothing is recorded unless the user turned history on
# what surrounds the selection stays: leading / trailing spaces and line breaks, Windows line endings
reset(selection="  第一行\r\n第二行 \r\n", copied="  第一行\r\n第二行 \r\n", answer="Line one\nLine two")
go()
assert asked[0][0] == "第一行\n第二行" and world["pasted"] == "  Line one\r\nLine two \r\n", (asked, world["pasted"])
# no keys are ever sent where typing is not possible
for kind, word in ((ib.READ_ONLY, "不是能输入文字的地方"), (ib.UNKNOWN, "不是能输入文字的地方"), (ib.PASSWORD, "密码框")):
    reset(kind=kind)
    go()
    assert keys == [] and asked == [] and word in toasts[-1] and world["clipboard"] == "旧的剪贴板内容", (kind, keys, toasts)
# nothing selected: the program selects everything in the box itself (hands stay on the keyboard) and replaces all of it
# (that selection does not stay while the API works: the caret goes back to the end, and everything is selected once more when the result goes in)
ALL = ["Ctrl+A", "Ctrl+C", "Right"]
reset(selection="", copied=None)
go()
assert keys == ALL + ["Ctrl+A", "Ctrl+V"] and asked == [(WHOLE, "English")] and world["pasted"] == ENGLISH and world["whole"] == ENGLISH, (keys, asked, world)
assert world["clipboard"] == "旧的剪贴板内容" and not toasts, (world, toasts)
# a box that cannot say what is selected (a plain Windows text box): Ctrl+C first, and only if that finds nothing, everything
reset(selection=None, copied=None)
go()  # (before the paste all of it is selected once more: a click into such a box would have left only a caret, and it cannot say)
assert keys == ["Ctrl+C", "Ctrl+A", "Ctrl+C", "Ctrl+A", "Ctrl+V"] and asked == [(WHOLE, "English")] and world["whole"] == ENGLISH, (keys, asked, world)
assert waits == [1.0, 1.0]  # (a box that cannot say: there may be nothing to copy, so no long wait)
reset(selection=None)  # ... and with something selected there, only that
go()
assert keys == ["Ctrl+C", "Ctrl+V"] and asked == [("我明天再回你", "English")], (keys, asked)
# no key is sent into a box that says it is empty, and a long document is never selected wholesale
# (an empty box in a browser reports one placeholder character, U+FFFC: that is an empty box too)
for whole, word in (("", "还没有字"), ("   ", "还没有字"), ("￼", "还没有字"), ("字" * (ib.MAX_CHARS + 1), "字太多")):
    reset(selection="", copied=None, whole=whole)
    go()
    assert keys == [] and asked == [] and word in toasts[-1], (whole[:5], keys, toasts)
    reset(selection=None, copied=None, whole=whole)  # a box that cannot say what is selected: Ctrl+C only if it holds something
    go()
    assert keys == (["Ctrl+C"] if len(whole) > 9 else []) and asked == [] and word in toasts[-1] and world["clipboard"] == "旧的剪贴板内容", (whole[:5], keys, toasts)
reset(selection=None, copied=None, whole=None)  # a box that says nothing about its content: nothing is selected for the user
go()
assert keys == ["Ctrl+C"] and asked == [] and "先选中" in toasts[-1], (keys, toasts)
reset(selection="", copied=None, select_works=False)  # Ctrl+A did not take: no Ctrl+C is sent after it
go()
assert keys == ["Ctrl+A"] and asked == [] and "没能取到" in toasts[-1], (keys, toasts)
reset(copied=None)  # something is selected but the other program gave nothing (it runs as administrator, say)
go()
assert keys == ["Ctrl+C"] and asked == [] and "没能取到" in toasts[-1], (keys, toasts)
reset(selection=None, copied="字" * (ib.MAX_CHARS + 1))
go()
assert asked == [] and "太长" in toasts[-1] and world["clipboard"] == "旧的剪贴板内容", toasts

# --- the user clicks somewhere else while the API works ---
# into another program, the selection still in the box: the box gets the keyboard back, the text goes in, the user is returned
for selection, copied, first in (("我明天再回你", "我明天再回你", ["Ctrl+C"]), ("", None, ALL + ["Ctrl+A"])):
    # the user has gone to another program meanwhile. Nothing is taken from them: no window is fetched to the front
    # and no key is sent. The result waits, and goes into the box when they are back at it of their own accord
    reset(selection=selection, copied=copied, move="window", back=3)
    go()
    assert keys == first + ["Ctrl+V"] and world["pasted"] == ENGLISH and world["returns"] == 0, (keys, world, toasts)
    assert len(toasts) == 1 and "回到" in toasts[0] and world["window"] == BOX and world["clipboard"] == "旧的剪贴板内容", (toasts, world)
    # ... and when they do not come back it is let go: nothing typed, the clipboard their own, nothing more said
    reset(selection=selection, copied=copied, move="window")
    go()
    assert keys == (first[:-1] if len(first) > 1 else first) and world["pasted"] is None, (keys, world)
    assert len(toasts) == 1 and "回到" in toasts[0] and world["window"] == ELSEWHERE and world["returns"] == 0 and world["clipboard"] == "旧的剪贴板内容", (toasts, world)
    assert not app.converting
    # into another field of the same window: the same, and the keyboard goes back to that field
    reset(selection=selection, copied=copied, move="field")
    go()
    assert keys == first + ["Ctrl+V"] and world["pasted"] == ENGLISH and world["on"] == "other field" and not toasts, (keys, world, toasts)
    # a program built on a browser that has just been given the keyboard back says nothing of its box at first: it
    # is asked again for a moment, and not taken for a box that has changed
    reset(selection=selection, copied=copied, move="window", slow=4, back=3)
    go()
    assert keys == first + ["Ctrl+V"] and world["pasted"] == ENGLISH and world["window"] == BOX, (keys, world, toasts)
# the selection is gone but the box holds the same text: a whole-box conversion selects it again; a part chosen by the user cannot be found again
reset(selection="", copied=None, move="click in the box")
go()
assert keys == ALL + ["Ctrl+A", "Ctrl+V"] and world["pasted"] == ENGLISH and not toasts, (keys, toasts)
reset(selection="", copied=None, move="field, selection lost")
go()
assert keys == ALL + ["Ctrl+A", "Ctrl+V"] and world["pasted"] == ENGLISH and world["on"] == "other field", (keys, world)
reset(move="click in the box")
go()
assert keys == ["Ctrl+C"] and world["pasted"] is None and world["clipboard"] == ENGLISH and "没能放回" in toasts[-1], (keys, world, toasts)
# the text in the box was changed meanwhile, or something else is selected: nothing is typed over it
for move in ("edits the box", "selects something else"):
    for selection, copied in (("我明天再回你", "我明天再回你"), ("", None)):
        if move == "selects something else" and selection == "":
            continue  # (with the same text in the box, a whole-box conversion would rightly select it all again)
        reset(selection=selection, copied=copied, move=move)
        go()
        assert "Ctrl+V" not in keys and world["pasted"] is None and world["clipboard"] == ENGLISH and "没能放回" in toasts[-1], (move, keys, toasts)
# a box that cannot say what is selected: when the user is back at it and it holds the same text, the result goes in
reset(selection=None, move="window", back=3)
go()
assert keys == ["Ctrl+C", "Ctrl+V"] and world["pasted"] == ENGLISH and world["returns"] == 0, (keys, world, toasts)
# a new conversion sends away one that is still waiting for the user to come back
fanyi.CONVERT_WAIT = 30
reset(move="window")
app._handle(("hotkey", "convert"))
for _ in range(300):
    while not app.events.empty():
        app._handle(app.events.get_nowait())
    if app._convert_waiting is not None and not app.converting:
        break
    real_sleep(0.01)
assert app._convert_waiting is not None and not app.converting, "the finished conversion is not waiting"
waited = app._convert_waiting
reset()
go()
assert world["pasted"] == ENGLISH and app._convert_waiting is not waited and not any(t.name == "convert" for t in threading.enumerate()), "the one that waited is still there"
fanyi.CONVERT_WAIT = 0.25

# errors are shown, nothing is typed, the clipboard is the user's own again
reset(answer=T.TranslateError("额度不足"))
go()
assert keys == ["Ctrl+C"] and errors == ["额度不足"] and world["clipboard"] == "旧的剪贴板内容" and not app.converting
reset(answer=RuntimeError("boom"))
go()
assert "boom" in errors[0] and not app.converting
reset(selection="", copied=None, answer=T.TranslateError("额度不足"))  # ... and a selection the program made itself is taken away again
go()
assert keys == ALL and errors == ["额度不足"] and world["selection"] == "" and world["whole"] == WHOLE, (keys, errors, world)
assert story.index("Right") < story.index("API"), story  # (taken away before the API is asked, not after it failed)
# --- Esc while it is under way: nothing is replaced, and the user is told ---
for move in ("esc", "esc, answer arrives anyway"):
    for selection, copied, first in (("我明天再回你", "我明天再回你", ["Ctrl+C"]), ("", None, ALL)):
        reset(selection=selection, copied=copied, move=move)
        del esc_key[:]
        go()
        # no Ctrl+V; the clipboard is the user's own; a selection the program made itself is not there (the caret is at the end)
        assert keys == first and world["pasted"] is None and world["clipboard"] == "旧的剪贴板内容", (move, keys, world)
        assert world["whole"] == WHOLE and (world["selection"] == "") == ("Ctrl+A" in first), (move, world)
        assert toasts == ["已取消，没有转换"] and not errors and not app.converting, (move, toasts, errors)
        assert esc_key == [True, False], esc_key                           # Esc is the program's only while a conversion runs
reset(move="esc, too late")  # the text is already going in: it goes in, and nothing says "cancelled"
go()
assert keys == ["Ctrl+C", "Ctrl+V"] and world["pasted"] == ENGLISH and not toasts and not errors, (keys, world, toasts)
reset()                      # Esc with no conversion under way: nothing happens
app._handle(("hotkey", "esc"))
assert keys == [] and not toasts and not errors and app.events.empty()
reset()                      # a cancelled conversion leaves the next one untouched
go()
assert keys == ["Ctrl+C", "Ctrl+V"] and world["pasted"] == ENGLISH and not toasts
# a second press while one is under way does nothing
reset()
app.converting = True
app._handle(("hotkey", "convert"))
assert keys == [] and app.events.empty()
app.converting = False

# --- what the review found ---
# the user is elsewhere before the first key could go (a click right after the hotkey), or has pressed Esc: no key is sent at all
for selection, copied in (("我明天再回你", "我明天再回你"), ("", None), (None, None)):
    reset(selection=selection, copied=copied, early="window")
    go()
    assert keys == [] and asked == [] and len(toasts) == 1 and world["clipboard"] == "旧的剪贴板内容", (selection, keys, toasts)
    reset(selection=selection, copied=copied, early="esc")
    go()
    assert keys == [] and asked == [] and toasts == ["已取消，没有转换"] and not errors, (selection, keys, toasts)
# Esc as the program's own selection is being copied: Esc sets about taking it away while the conversion comes to its
# end. The selection is taken away all the same: the end of the conversion waits for that before it lets the box go
reset(selection="", copied=None, move="esc while it copies")
world["slow to answer"] = True
go()
assert keys == ALL and world["selection"] == "" and not world["all_selected"] and asked == [] and toasts == ["已取消，没有转换"], (keys, world, toasts)
# the clipboard holds something that could not be put back afterwards: it is not overwritten, so nothing is converted
reset(keepable=False)
go()
assert keys == [] and asked == [] and "剪贴板" in toasts[-1] and world["clipboard"] == "旧的剪贴板内容", (keys, toasts)
# the program copied something that is not text: the clipboard is the user's own again all the same
reset(copied="<a picture>")
go()
assert keys == ["Ctrl+C"] and asked == [] and "没能取到" in toasts[-1] and world["clipboard"] == "旧的剪贴板内容", (keys, toasts, world)
# something the user copied while the API worked, or right after the text went in, is not wiped by putting the old content back
reset(move="copies something")
go()
assert world["pasted"] == ENGLISH and world["clipboard"] == "用户刚复制的" and not toasts, world
reset(move="copies right after")
go()
assert world["pasted"] == ENGLISH and world["clipboard"] == "粘贴之后复制的" and not toasts, world
# ... and what they copied while the API worked is of a kind that could not be put back afterwards: it is not
# overwritten. Nothing is pasted; the result is shown in a window, as when the clipboard cannot be had at all
reset(move="copies what cannot be kept")
go()
assert world["clipboard"] == "<只有原软件才认的东西>", "what the user copied meanwhile was overwritten, and is gone: the clipboard holds %r" % world["clipboard"]
assert "Ctrl+V" not in keys and world["pasted"] is None and shown == [ENGLISH] and not errors and not toasts, (keys, world["pasted"], shown, errors, toasts)
# ... and the box was changed meanwhile as well: the result cannot go in, and is not handed over on the clipboard
# either, written over what the user copied: it is shown in a window
for selection, copied in (("我明天再回你", "我明天再回你"), ("", None)):
    reset(selection=selection, copied=copied, move="edits the box, copies what cannot be kept")
    go()
    assert world["clipboard"] == "<只有原软件才认的东西>", "what the user copied meanwhile was written over, with the result: the clipboard holds %r" % world["clipboard"]
    assert "Ctrl+V" not in keys and world["pasted"] is None and shown == [ENGLISH] and not errors and not toasts, (keys, world["pasted"], shown, errors, toasts)
# the keyboard leaves the box, or Ctrl goes down, in the last moment before the paste: no Ctrl+V; the result is handed over on the clipboard
for move in ("leaves at the end", "holds ctrl at the end"):
    reset(move=move)
    go()
    assert keys == ["Ctrl+C"] and world["pasted"] is None and world["clipboard"] == ENGLISH and "没能放回" in toasts[-1], (move, keys, world, toasts)
# the box does not take the paste: the result stays on the clipboard and the user is told, instead of being told nothing
reset(deaf=True)
go()
assert keys == ["Ctrl+C", "Ctrl+V"] and world["whole"] == WHOLE and world["clipboard"] == ENGLISH and "没能放回" in toasts[-1], (keys, world, toasts)
reset(selection="", copied=None, deaf=True)   # (the selection stays: a Ctrl+V by hand then replaces it)
go()
assert keys == ALL + ["Ctrl+A", "Ctrl+V"] and world["selection"] == WHOLE and world["clipboard"] == ENGLISH and "没能放回" in toasts[-1], (keys, world, toasts)
# the answer is word for word what was there: it counts as put in place (the box looks no different afterwards)
reset(answer="我明天再回你")
go()
assert keys == ["Ctrl+C", "Ctrl+V"] and not toasts and world["clipboard"] == "旧的剪贴板内容", (keys, toasts, world)
# a box that cannot say what is selected, changed while the API worked: nothing is typed over it
reset(selection=None, move="edits the box")
go()
assert keys == ["Ctrl+C"] and world["pasted"] is None and world["clipboard"] == ENGLISH and "没能放回" in toasts[-1], (keys, world, toasts)
# another program is holding the clipboard when the result is ready: it is shown in a window, not lost
reset(busy=True)
world["busy"] = False


def busy_later(text, owner, passing=False, real=fake_set):
    if text == ENGLISH:
        raise OSError("clipboard busy")
    real(text, owner, passing)


ib.set_clipboard_text = busy_later
go()
ib.set_clipboard_text = fake_set
assert "Ctrl+V" not in keys and shown == [ENGLISH] and not errors and not toasts, (keys, shown, errors, toasts)
# Esc, and the request does not come back for a long time: the conversion is over for the user at once. Esc is free
# again, the next conversion runs, and the error that arrives at last for the cancelled one is shown to nobody
reset(move="esc, request hangs")
world["hang"] = threading.Event()
del esc_key[:]
world["real_whole"] = WHOLE
app._handle(("hotkey", "convert"))
for _ in range(300):
    while not app.events.empty():
        app._handle(app.events.get_nowait())
    if toasts and not app.converting:
        break
    real_sleep(0.01)
assert toasts == ["已取消，没有转换"] and not app.converting and esc_key == [True, False], (toasts, app.converting, esc_key)
assert any(t.name == "convert" for t in threading.enumerate())            # (the first request is still out)
hang, world["move"] = world["hang"], None
app._handle(("hotkey", "convert"))                                         # the next conversion, while the first still hangs
for _ in range(300):
    while not app.events.empty():
        app._handle(app.events.get_nowait())
    if world["pasted"] and not app.converting:
        break
    real_sleep(0.01)
assert world["pasted"] == ENGLISH and not app.converting and esc_key == [True, False, True, False], (world, esc_key)
app._handle(("hotkey", "convert"))                                         # and a third: the late error of the first must not end this one
hang.set()
for _ in range(600):
    while not app.events.empty():
        app._handle(app.events.get_nowait())
    if not app.converting and not any(t.name in ("convert", "unselect") for t in threading.enumerate()) and app.events.empty():
        break
    real_sleep(0.01)
assert toasts == ["已取消，没有转换"] and not errors and not app.converting and keys.count("Ctrl+V") == 2, (toasts, errors, keys)
assert esc_key == [True, False, True, False, True, False], esc_key
# --- what is seen at the box meanwhile (the layers themselves: test_convert_look.py) ---
# the user's own selection: it is theirs and stays as it is while the API works. When the result goes in, a picture of
# the box with its old text lies over it; once the new text is in underneath, the old turns into it
reset()
go()
assert story == ["Ctrl+C", "API", "change up", "Ctrl+V", "change goes"], story
# nothing selected, so the program selects everything itself: that selection is not seen (a picture of the box lies
# over it meanwhile) and is gone again before the picture goes and the API is asked. At the end everything is selected
# once more, behind the picture of the old text
TAKING = ["cover up", "Ctrl+A", "Ctrl+C", "Right", "cover goes", "API"]
reset(selection="", copied=None)
go()
assert story == TAKING + ["change up", "Ctrl+A", "Ctrl+V", "change goes"], story
reset(selection=None, copied=None)   # a box that cannot say what is selected: its selection cannot be taken away, the rest is the same
go()
assert story == ["Ctrl+C", "cover up", "Ctrl+A", "Ctrl+C", "cover goes", "API", "change up", "Ctrl+A", "Ctrl+V", "change goes"], story
# Esc, or an error: nothing more happens at the box, and nothing stays lying over it (go() looks at that every time)
for how in (dict(move="esc"), dict(answer=T.TranslateError("额度不足"))):
    reset(selection="", copied=None, **how)
    go()
    assert story == TAKING and world["whole"] == WHOLE and world["selection"] == "", (how, story, world)
reset(selection="", copied=None, select_works=False)   # the text could not be taken: the picture goes all the same
go()
assert story == ["cover up", "Ctrl+A", "cover goes"] and "没能取到" in toasts[-1], (story, toasts)
# the user has gone to another program meanwhile and comes back: what is seen then is what is seen when they never left
reset(selection="", copied=None)
go()
never_left = list(story)
reset(selection="", copied=None, move="window", back=3)
go()
assert story == never_left and story[:len(TAKING)] == TAKING and world["pasted"] == ENGLISH, (story, never_left)
# the box did not take the text, or was changed meanwhile: the picture of the old text is simply taken off
reset(deaf=True)
go()
assert story == ["Ctrl+C", "API", "change up", "Ctrl+V", "change off"], story
reset(selection="", copied=None, move="edits the box")
go()
assert story == TAKING + ["change up", "change off"], story
# a box that does not say where it is on the screen: converted all the same, with nothing laid over it
reset(selection="", copied=None, rect=None)
go()
assert story == ALL + ["API", "Ctrl+A", "Ctrl+V"] and not layers and world["whole"] == ENGLISH and not toasts, (story, world, toasts)
# the "working on it" note: not shown, and not kept for later, while a screenshot is being selected
reset()
app.selection = "pending"
app._convert_note("正在转换成 English…")
assert not notes and app._convert_toast is None and app._deferred_toast is None
app.selection = None
print("5 OK flow: selection or, with none, the whole box replaced in place; still replaced after the user clicked elsewhere, as long as the box holds the same text; never types into pages, locked fields, password boxes, empty boxes, long documents or a changed box; clipboard put back, and what the user copied meanwhile left alone; safe when the API fails; Esc ends it at once; the program's own selection is neither seen nor left there while the API works")

# ---------- 5b) the answer put into the box bit by bit (rise.py): the way of a fresh settings file; a switch in the tray menu ----------
# The pretend box now also says where its lines are and where its first n characters end, and takes what is typed
# at its caret; what would be laid over its text meanwhile is only noted.
import rise
import rise_fx

UNITS = 30  # a line of the pretend box holds so many letters (a Chinese character counts for two)


def laid(whole):
    """The pretend box's text laid out: for each character (its line, how far from the left it ends, in letters), and
    how many lines there are. A line end ends its line and stands at the end of it."""
    places, row, u = [], 0, 0
    for c in whole:
        if c == "\n":
            places.append((row, u))
            row, u = row + 1, 0
            continue
        w = 2 if ord(c) > 0x2E80 else 1
        if u + w > UNITS:
            row, u = row + 1, 0
        u += w
        places.append((row, u))
    return places, row + 1


def box_state(self):
    whole, r = world["whole"], world["rect"]
    if whole is None or r is None:
        return None
    places, rows = laid(whole)
    ends = [max((u for row, u in places if row == i), default=0) for i in range(rows)]
    lines = [(r[0] + 8.0, r[3] - 6 - (rows - i) * 20.0, r[0] + 8 + ends[i] * 9.0, r[3] - 7 - (rows - i - 1) * 20.0) for i in range(rows)]
    return whole, (lines if world.get("lines", True) else []), (r[0], r[3] - 12 - rows * 20, r[2], r[3])


def box_end(self, count):
    whole, r = world["whole"], world["rect"]
    if whole is None or not 1 <= count <= len(whole):
        return None
    places, rows = laid(whole)
    row, u = places[count - 1]
    return r[3] - 6 - (rows - row) * 20.0, r[0] + 8 + u * 9.0


FakeSession.box_state, FakeSession.box_end = box_state, box_end


def fake_step(count):
    assert world["window"] == BOX and world["on"] == "box" and not world["holding"], "the caret was moved while the box did not have the keyboard"
    world["caret"] += count
    keys.append("on %d" % count)
    story.append("caret on")
    return True


def fake_type_over(eat, text):
    assert world["window"] == BOX and world["on"] == "box", "something was typed while the box did not have the keyboard"
    assert not world["holding"], "something was typed while the user was holding Ctrl"
    assert ib_typing(eat, text) is not None, "something that is no character to be typed was to be typed"
    at = world["caret"]
    world["whole"], world["caret"] = world["whole"][:at] + text + world["whole"][at + eat:], at + len(text)
    keys.append("typed")
    if story[-1] != "typed":
        story.append("typed")
    if world["move"] == "leaves while it is typed" and keys.count("typed") == 5:   # the user clicks into another program
        world["window"], world["on"] = ELSEWHERE, "theirs"
    elif world["move"] == "goes to another field while it is typed" and keys.count("typed") == 5:   # ... into another field of the window
        world["on"] = "other field"
    elif world["move"] == "holds a key while it is typed" and keys.count("typed") == 5:   # ... holds a key down, and lets go a moment later
        world["holding"], world["held for"] = True, 2
    return True


def fake_paste_over(eat):   # (the piece is on the clipboard: the box puts it in at its caret, in the place of the next characters)
    assert world["window"] == BOX and world["on"] == "box", "something was pasted while the box did not have the keyboard"
    assert not world["holding"], "something was pasted while the user was holding Ctrl"
    text, at = world["clipboard"], world["caret"]
    assert rise.marked(text) and "\n" not in text, "what was pasted in is no piece with a mark in it"
    if world.get("marks taken"):                 # a box that makes a markup of what is pasted into it: the marks themselves are gone
        text = text.replace("`", "")
    world["whole"], world["caret"] = world["whole"][:at] + text + world["whole"][at + eat:], at + len(text)
    keys.append("pasted in")
    if story[-1] != "typed":
        story.append("typed")
    return True


def fake_home():
    assert world["window"] == BOX and world["on"] == "box" and not world["holding"]
    world["caret"] = 0
    keys.append("Ctrl+Home")
    story.append("Ctrl+Home")
    return True


class FakeVeil:  # what lies over the box's text while the answer goes in: here only what is done with it is noted
    FASTEST = 0

    def __init__(self, area, old, old_lines, job, paper, scale):
        r = world["rect"]
        # (over the box's text, and laid while the keyboard is in the box)
        self.fine = bool(old_lines) and area[0] <= r[0] + 8 and area[2] >= r[2] and area[1] <= r[1] and area[3] >= r[3] and world["window"] == BOX and world["on"] == "box"
        self.go_at, self.off, self.how = None, False, None
        layers.append(self)

    def up(self):
        story.append("veil up")
        return True

    def typed(self):
        return 10 ** 6  # (the typing that is shown never holds the putting-in back here)

    def end(self, how):
        if self.how is None:
            self.how, self.off = how, True
            story.append("veil goes" if how == "done" else "veil off")

    def wait(self, timeout):
        return True


ib_typing = ib.typing
ib.type_over, ib.caret_home, ib.caret_on, ib.paste_over, rise_fx.Veil = fake_type_over, fake_home, fake_step, fake_paste_over, FakeVeil
real_frame, convert_fx.window_frame = convert_fx.window_frame, lambda window: None
PLAIN = "今天先到这里，明天上午我再把剩下的部分发给你。"
ANSWER = "Let's stop here for today. I'll send you the rest tomorrow morning."
# written off in the settings file: the usual way (everything selected again, and pasted). (The aid of the time this
# was a trial, a note left in the program's folder over a restart, is gone)
assert app.cfg.convert_typing is False and not hasattr(fanyi, "rise_left_on") and not hasattr(app, "rise")
reset(selection="", copied=None, whole=PLAIN, answer=ANSWER)
go(real_whole=PLAIN)
assert keys == ALL + ["Ctrl+A", "Ctrl+V"] and world["whole"] == ANSWER, keys
# switched on in the tray menu (the user is told what it does, and it is written to the settings file): all the box
# holds, plain running text, goes in bit by bit. The veil is up before anything is typed; the caret is put before the
# first character; then the pieces, each typed at the caret; no paste, and the clipboard is not used for it at all
app._tray_action("convert_typing")
assert app.cfg.convert_typing is True and settings.load_config().convert_typing is True and toasts[-1].startswith("逐行打字已打开"), toasts
assert settings.CONFIG_PATH.read_text(encoding="utf-8").count("convert_typing = true") == 1
reset(selection="", copied=None, whole=PLAIN, answer=ANSWER)
go(real_whole=PLAIN)
assert story == TAKING + ["veil up", "Ctrl+Home", "typed", "veil goes"], story
assert keys == ALL + ["Ctrl+Home"] + ["typed"] * len(rise.words(ANSWER)) and world["whole"] == ANSWER and world["pasted"] is None, (keys, world["whole"])
assert world["clipboard"] == "旧的剪贴板内容" and not toasts and not errors, (world["clipboard"], toasts, errors)
# a text of several lines whose answer has the same lines goes in line for line: the line ends that are in the box stay
# (the caret steps over them: none is typed, none pasted), and what a line and its answer begin with alike stays too
SEVERAL = "今天先到这里。\n\n* 明天上午我再把剩下的部分发给你。"
ANSWERS = "Let's stop here for today.\n\n* I'll send you the rest tomorrow morning."
reset(selection="", copied=None, whole=SEVERAL, answer=ANSWERS)
go(real_whole=SEVERAL)
assert story == TAKING + ["veil up", "Ctrl+Home", "typed", "caret on", "typed", "veil goes"], story
assert world["whole"] == ANSWERS and world["pasted"] is None and world["clipboard"] == "旧的剪贴板内容" and not toasts and not errors, (world["whole"], toasts, errors)
assert [key for key in keys if key.startswith("on ")] == ["on 4"] and keys.count("typed") == len(rise.words("Let's stop here for today.")) + len(rise.words("I'll send you the rest tomorrow morning.")), keys
# ... not an answer with other lines than the text has (a line end is never typed: in a chat box that would send the
# message), nor one with a character a box may take for a command: those go in the usual way, with nothing typed
for answer in ("First line.\nSecond line.", "/ask about the rest.", "- " + ANSWER):
    reset(selection="", copied=None, whole=PLAIN, answer=answer)
    go(real_whole=PLAIN)
    assert keys == ALL + ["Ctrl+A", "Ctrl+V"] and world["whole"] == answer and "veil up" not in story, (answer, keys, story)
# ... nor a part of the box that the user selected themselves
reset()
go()
assert keys == ["Ctrl+C", "Ctrl+V"] and "veil up" not in story and world["whole"] == "前面一句。" + ENGLISH, (keys, story)
# an answer with characters in it that a box may take for marks or commands when they are typed one by one: such a
# piece is not typed. It goes in by way of the clipboard, pasted in one go with the word after it; and what the
# clipboard held is there again afterwards
MARKED = "Ask @someone about the rest, and see `notes.txt` too."
reset(selection="", copied=None, whole=PLAIN, answer=MARKED)
go(real_whole=PLAIN)
assert story == TAKING + ["veil up", "Ctrl+Home", "typed", "veil goes"], story
assert world["whole"] == MARKED and keys.count("pasted in") == 2 and keys.count("typed") == len(rise.pieces(MARKED)) - 2 and "Ctrl+V" not in keys, (keys, world["whole"])
assert world["clipboard"] == "旧的剪贴板内容" and not toasts and not errors, (world["clipboard"], toasts, errors)
# a box that makes something else of what is pasted into it (a markup, the marks gone): the box does not hold what it
# should, so the veil is taken off and the usual way puts all of the answer in. That box is not given such pieces
# again: the next answer with marks goes in the usual way from the start, one without them bit by bit as before
reset(selection="", copied=None, whole=PLAIN, answer=MARKED)
world["marks taken"] = True
go(real_whole=PLAIN)
assert "veil off" in story and keys[-2:] == ["Ctrl+A", "Ctrl+V"] and keys.count("pasted in") == 2 and world["whole"] == MARKED, (story, keys, world["whole"])
assert world["clipboard"] == "旧的剪贴板内容", world["clipboard"]
reset(selection="", copied=None, whole=PLAIN, answer=MARKED)
go(real_whole=PLAIN)
assert keys == ALL + ["Ctrl+A", "Ctrl+V"] and "veil up" not in story and world["whole"] == MARKED, (keys, story)
reset(selection="", copied=None, whole=PLAIN, answer=ANSWER)
go(real_whole=PLAIN)
assert story == TAKING + ["veil up", "Ctrl+Home", "typed", "veil goes"] and world["whole"] == ANSWER, story
app._rise_plain.clear()
# ... nor into a box that does not say where its lines are: nothing is laid over it and nothing typed
reset(selection="", copied=None, whole=PLAIN, answer=ANSWER)
world["lines"] = False
go(real_whole=PLAIN)
assert keys == ALL + ["Ctrl+A", "Ctrl+V"] and "typed" not in keys and world["whole"] == ANSWER, keys
# the user goes to another program while it is being typed: the typing stops at once (no key goes anywhere else), the
# veil is taken off, and what the box holds then is part answer, part old text. When they are back at the box, all of
# the answer is put in the place of that, the usual way
reset(selection="", copied=None, whole=PLAIN, answer=ANSWER, move="leaves while it is typed", back=4)   # (back after the program has seen them gone)
go(real_whole=PLAIN)
assert keys.count("typed") == 5 and keys[-2:] == ["Ctrl+A", "Ctrl+V"] and world["whole"] == ANSWER, (keys, world["whole"])
assert story[:len(TAKING) + 4] == TAKING + ["veil up", "Ctrl+Home", "typed", "veil off"] and "转换好了" in toasts[0], (story, toasts)
# ... and if they do not come back, the box is left as it is: nothing is typed or pasted behind their back
reset(selection="", copied=None, whole=PLAIN, answer=ANSWER, move="leaves while it is typed")
go(real_whole=PLAIN)
assert keys.count("typed") == 5 and "Ctrl+V" not in keys and world["window"] == ELSEWHERE, keys
left = world["whole"]
assert left != ANSWER and left != PLAIN and left.startswith(ANSWER[:10]) and left.endswith(PLAIN[-6:]), left
# the user clicks into another field of the same window while it is typed: the typing stops at once. Once their hands
# are off the keyboard, the box is given it back for a moment, all of the answer goes in the place of what the box
# holds (part answer, part old text: it was left so, with the answer on the clipboard), and the keyboard goes back
reset(selection="", copied=None, whole=PLAIN, answer=ANSWER, move="goes to another field while it is typed")
go(real_whole=PLAIN)
assert keys.count("typed") == 5 and keys[-2:] == ["Ctrl+A", "Ctrl+V"] and world["whole"] == ANSWER, (keys, world["whole"], toasts)
assert world["on"] == "other field" and world["returns"] == 1 and not toasts and world["clipboard"] == "旧的剪贴板内容", (world["on"], toasts)
# ... and in a box that cannot say what is selected, the same: it is the text the box holds that is looked at
reset(selection=None, copied=None, whole=PLAIN, answer=ANSWER, move="goes to another field while it is typed")
go(real_whole=PLAIN)
assert keys.count("typed") == 5 and keys[-2:] == ["Ctrl+A", "Ctrl+V"] and world["whole"] == ANSWER and world["on"] == "other field", (keys, world["whole"], toasts)
# the user holds a key down while it is typed (on the way to a shortcut of their own): the typing stops at once. A
# key still held when all of the box is to be selected again: nothing is pasted (it would go in where the caret is,
# in the middle of the text, when the key is let go just after), and the answer is copied instead
reset(selection="", copied=None, whole=PLAIN, answer=ANSWER, move="holds a key while it is typed")
go(real_whole=PLAIN)
assert keys.count("typed") == 5 and "Ctrl+V" not in keys and world["pasted"] is None, (keys, world["whole"])
assert world["clipboard"] == ANSWER and "没能放回" in toasts[-1], (world["clipboard"], toasts)
# switched off again in the tray menu: written to the settings file, and the usual way
app._tray_action("convert_typing")
assert app.cfg.convert_typing is False and settings.load_config().convert_typing is False and toasts[-1].startswith("逐行打字已关闭"), toasts
reset(selection="", copied=None, whole=PLAIN, answer=ANSWER)
go(real_whole=PLAIN)
assert keys == ALL + ["Ctrl+A", "Ctrl+V"] and "veil up" not in story, keys
# written by hand in the settings file while the program runs: followed from the next conversion on, with no restart
settings.set_option("convert_typing", "true")
reset(selection="", copied=None, whole=PLAIN, answer=ANSWER)
go(real_whole=PLAIN)
assert story == TAKING + ["veil up", "Ctrl+Home", "typed", "veil goes"] and world["whole"] == ANSWER and app.cfg.convert_typing is True, story
settings.set_option("convert_typing", "false")
reset(selection="", copied=None, whole=PLAIN, answer=ANSWER)
go(real_whole=PLAIN)
assert keys == ALL + ["Ctrl+A", "Ctrl+V"] and "veil up" not in story and app.cfg.convert_typing is False, keys
convert_fx.window_frame = real_frame
print("5b OK line by line: on in a fresh settings file, switched in the tray menu or in the file; then all of a box of plain running text goes in bit by bit behind a veil (several lines line for line, their line ends left in the box; a piece with a mark in it by way of the clipboard, which is put back); anything else, and any box that cannot be asked, goes the usual way; it stops at once when the user leaves, and the usual way finishes it when they are back")

# ---------- 6) history only when turned on; tray entry ----------
settings.set_option("save_history", "true")
reset()
go()
record = settings.HISTORY_PATH.read_text(encoding="utf-8")
assert "我明天再回你" in record and "I'll get back to you tomorrow" in record
app._tray_action("convert:ja")
assert settings.load_config().convert_language == "日本語" and app.cfg.convert_language == "日本語"
reset()
go()
assert asked == [("我明天再回你", "Japanese")], asked
for code in i18n.CODES:
    i18n.set_language(code)
    top = {it.text: it for it in app._build_menu().items if str(it) != "- - - -"}
    sub = top[i18n.t("输入框转换成")].submenu.items
    names = [it.text for it in sub if str(it) != "- - - -"]
    into = [n for _, n in i18n.LANGUAGES + i18n.MORE_LANGUAGES]   # the interface's five languages, and four more a text can be converted into
    assert len(into) == 9 and names[:9] == into and names[9] == i18n.t("快捷键：{hotkey}", hotkey="Alt+1"), names
    assert not {it.text: it for it in sub}[names[9]].enabled
    # (and, last, the switch of the line-by-line way: ticked as the settings file says, where it is written off just now)
    assert names[10:] == [i18n.t("逐行打字：上面的内容跟着一行一行上移")] and sub[-1].enabled and not sub[-1].checked, names
    assert not any(word in names[10] for word in ("试验", "試驗", "rial", "試験", "시험")), names
    assert [it.checked for it in sub[:9]] == [False, False, False, True, False, False, False, False, False]
# one of the further languages, chosen from the tray: written to the config file by its own name, ticked, and asked for
for code, name in (("fr", "Français"), ("es", "Español"), ("de", "Deutsch"), ("pt", "Português")):
    app._tray_action("convert:" + code)
    assert settings.load_config().convert_language == name == app.cfg.convert_language and settings.lang_code(name) == code, (code, settings.load_config().convert_language)
    sub = {it.text: it for it in app._build_menu().items if str(it) != "- - - -"}[i18n.t("输入框转换成")].submenu.items
    assert [it.text for it in sub if it.checked] == [name], [it.text for it in sub if it.checked]
    app._tray_action("target:" + code)
    assert settings.load_config().target_language == name and app.cfg.target_language == name
reset()
go()
assert asked == [("我明天再回你", "Português")], asked
assert [settings.lang_code(n) for n in ("French", "法语", "español", "German", "德语", "葡萄牙语", "Italiano")] == ["fr", "fr", "es", "de", "de", "pt", "other"]
print("6 OK history follows the switch; the tray entry lists the nine languages and shows the hotkey")
print("ALL OK")
sys.stdout.flush()
os._exit(0)
