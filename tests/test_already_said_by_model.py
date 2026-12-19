"""Whether a selection is in the target language already is the model's to say, not the program's to guess.

The program guessed it before asking, by what the OCR read: Chinese by its characters, Japanese by its kana and the
shapes the engine for Chinese makes of them, English by a list of words; with rules for a word of another language
inside Chinese, for lines of another language beside it, for Traditional and Simplified Chinese, for ink the engine
left unread. Some three hundred lines of rules and ten suites, for Chinese, Japanese and English targets alone; and
every guess that went wrong was a selection with something in it to translate that was "Chinese already" (three on
2026-12-14). What it saved was the request: 19 of the 762 selections he made in a month.

Now (he said so, 2026-12-19: "行，那就干吧"), with the skipping on (skip_chinese, as the setting is still called),
the request is made, and the model is told to say "already": true, and nothing else, where everything in the
picture that is to be translated is in the target language already; any target language. The program says so,
as before ("框选的内容本来就是{lang}，不用翻译"), with "Translate anyway", which asks again with the skipping off.

1. the request tells the model of "already" (the rule and the field of the answer) with the skipping on, and not
   with it off; for any target
2. an answer of "already": true is a result that says so, with no blocks, and no error; "already": false is a
   translation as before; and so is "already": true with the text changed all the same
3. a whole job, a picture in Chinese into Chinese: the model is asked, with the lines of the engine for Chinese;
   where it says "already", the program reports the selection as skipped, and draws nothing; asked again with the
   skipping off (Translate anyway), it is translated
4. a whole job, a picture in English into English: the model is asked too (the program guessed that one by its
   words before, and asked nothing)

No request is made: the model's answers are made up here."""
from _app import APP
import dataclasses
import json
import queue
import tempfile
import types
from pathlib import Path

from PIL import Image

import settings
settings.CONFIG_PATH = Path(tempfile.mkdtemp()) / "config.ini"  # (nothing is written to the folder under test)
import fanyi
import gdi_text
import ocr_win
import translator

asked = []


def answering(data, stop="end_turn"):
    def fake_call(cfg, params, on_text, plain=False, alive=None):
        asked.append(params)
        text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
        on_text(text)
        return translator._Resp(text, stop, {"prompt_tokens": 10, "completion_tokens": 10})
    return fake_call


def ask(data, picture, lines, stop="end_turn", **how):
    cfg = types.SimpleNamespace(model="claude-fable-5-2", effort="low", target_language="简体中文", provider="claude", api_key="x",
                                proxy="", skip_chinese=True)
    for k, v in how.items():
        setattr(cfg, k, v)
    del asked[:]
    real = translator._call
    translator._call = answering(data, stop)
    try:
        return translator.translate(cfg, picture, lines)
    finally:
        translator._call = real


def told(params):
    """(what the model is told of 'already' in the rules, whether the answer's form has the field)"""
    schema = params["output_config"]["format"]["schema"]
    return '"already"' in params["system"] or "already" in params["system"], "already" in schema["properties"]


def page(rows, face, size=15):
    f = gdi_text.font(size, False, face)
    img = Image.new("RGB", (760, 40 + 30 * len(rows)), (255, 255, 255))
    return gdi_text.draw(img, [(20, 30 + 30 * i, text, f, (30, 30, 30)) for i, text in enumerate(rows)])


CHINESE = page(["版本 2.4 已准备好安装。此版本新增了离线模式，重新设计了导出对话框，", "你的项目和设置将会保留。更新会在后台下载，并在下次重启应用时安装。",
                "离线模式：无需联网即可打开和编辑最近的项目。"], "zh")
ENGLISH = page(["In popup mode the translation is plain text in a window, already on the", "clipboard, and you can select part of it to copy."], "latin", 17)
one_line = [ocr_win.OcrLine(0, "离线模式：无需联网即可打开和编辑最近的项目。", (20, 15, 400, 35))]

# 1 ---- what the model is told
for target in ("简体中文", "English", "日本語", "한국어", "Deutsch"):
    ask({"already": True, "blocks": [], "extra": []}, CHINESE, one_line, target_language=target)
    rule, field = told(asked[0])
    assert rule and field, "%s, the skipping on: the model is not told of 'already' (rule %s, field %s)" % (target, rule, field)
    ask({"blocks": [{"line_ids": [0], "translation": "x"}], "extra": []}, CHINESE, one_line, target_language=target, skip_chinese=False)
    rule, field = told(asked[0])
    assert not rule and not field, "%s, the skipping off: the model is told of 'already' still" % target
ask({"already": True, "blocks": []}, CHINESE, one_line, provider="openai")
assert all(told(asked[0])), "another service is not told of 'already'"
# ... and so is another service, in the form of the answer shown to it (it is sent no form of its own: the review of
# 2026-12-19, seventh round: shown {"blocks": [...]} alone, it may leave "already" out, and the Chinese is drawn again)
system = translator._to_openai_messages(asked[0], True)[0]["content"]
assert '{"already": ' in system, "another service is not shown 'already' in the form of the answer"
ask({"blocks": [{"line_ids": [0], "translation": "x"}]}, CHINESE, one_line, provider="openai", skip_chinese=False)
assert '"already"' not in translator._to_openai_messages(asked[0], True)[0]["content"], "shown 'already' with the skipping off"
print("1 OK the model is told of 'already' with the skipping on, for any target, and not with it off; another service too")

# 2 ---- what comes back
result = ask({"already": True, "blocks": [], "extra": []}, CHINESE, one_line)
assert result.already and result.blocks == [], (result.already, result.blocks)
result = ask({"already": False, "blocks": [{"line_ids": [0], "translation": "Offline mode"}], "extra": []}, CHINESE, one_line,
             target_language="English")
assert not result.already and [b.translation for b in result.blocks] == ["Offline mode"], (result.already, result.blocks)
# ... a model that says "already" and changes the text all the same is taken at what it wrote (seen once in four
# real requests, 2026-12-19: "点击 Open folder（打开文件夹）" given, and "already": true); one that gives the text back as it
# was is taken at its word
result = ask({"already": True, "blocks": [{"line_ids": [0], "translation": "离线模式（Offline mode）：无需联网即可打开和编辑最近的项目。"}], "extra": []},
             CHINESE, one_line)
assert not result.already and len(result.blocks) == 1, (result.already, result.blocks)
result = ask({"already": True, "blocks": [{"line_ids": [0], "translation": "离线模式：无需联网即可打开和编辑最近的项目。"}], "extra": []},
             CHINESE, one_line)
assert result.already, (result.already, result.blocks)
# ... the text given back is the text as it was sent: a key in it was sent as a mark (translator._mask_lines)
secret = [ocr_win.OcrLine(0, "请把 Q8mZ2xV7kL3pR9tY6wN1cB4hJ0sD5fG7aK2e 填进环境变量。", (20, 15, 400, 35))]
result = ask({"already": True, "blocks": [{"line_ids": [0], "translation": "请把 ⟦1⟧ 填进环境变量。"}], "extra": []}, CHINESE, secret)
assert result.already, "the text given back with the mark of its key in it is taken for a change"
# ... an answer cut short, or refused, is said to be so, as with the skipping off: not "the answer is not in the
# right form" (the review, seventh round: "already" was read before what had stopped the answer was)
for stop in ("max_tokens", "refusal"):
    said = []
    for skip in (True, False):
        try:
            ask('{"already": false, "blocks": [{"line_ids": [0], "transl', CHINESE, one_line, stop=stop, skip_chinese=skip)
            said.append(None)
        except translator.TranslateError as e:
            said.append(str(e))
    assert said[0] == said[1] and (said[0] or stop == "refusal"), "an answer that stopped for %s: %r with the skipping on, %r with it off" % (stop, said[0], said[1])
print("2 OK 'already' comes back as a result that says so, with nothing to draw and no error; else a translation; "
      "'already' with the text changed is a translation, with a key's mark given back it is not; an answer cut short says so")


# 3, 4 ---- whole jobs
class Light:
    def place(self, crop, lines):
        pass


def run_job(picture, target, skip, already):
    """(the lines handed over each time the model was asked, the events reported)"""
    sent, events = [], queue.Queue()
    job = types.SimpleNamespace(id=1, crop=picture, mode="overlay", screen_box=(0, 0, *picture.size), light=Light())
    one = types.SimpleNamespace(events=events, jobs={1: job}, scale=1.0)

    def fake_translate(cfg, image, ocr_lines, on_progress=None, cancelled=None, unreliable=False):
        sent.append((list(ocr_lines), cfg.skip_chinese))
        if already and cfg.skip_chinese:
            return translator.make_result(ocr_lines, [], first_text_seconds=0.1, usage=None, already=True)
        return translator.make_result(ocr_lines, [translator.Block([ocr_lines[0].id], "译文")], first_text_seconds=0.1, usage=None)

    real = translator.translate
    translator.translate = fake_translate
    try:
        fanyi.App._run_job(one, job, dataclasses.replace(settings.load_config(), target_language=target, source_language="auto",
                                                         skip_chinese=skip, save_history=False, save_images=False))
    finally:
        translator.translate = real
    got = []
    while not events.empty():
        got.append(events.get_nowait())
    return sent, got


insp = ocr_win.inspect(CHINESE)
assert insp.chinese, "(the picture in Chinese is not taken for Chinese here: nothing is checked)"
sent, got = run_job(CHINESE, "简体中文", True, already=True)
assert len(sent) == 1, "a picture in Chinese into Chinese: the model was asked %d times" % len(sent)
assert [l.text for l in sent[0][0]] == [l.text for l in insp.lines], "not the lines of the engine for Chinese: %r" % [l.text for l in sent[0][0]]
assert [e[0] for e in got] == ["job_skipped"], [e[0] for e in got]
assert "简体中文" in got[0][2] and "没有调用" not in got[0][2], got[0][2]
sent, got = run_job(CHINESE, "简体中文", False, already=True)
assert len(sent) == 1 and [e[0] for e in got] == ["job_done"], (len(sent), [e[0] for e in got])
print("3 OK Chinese into Chinese: the model is asked and says so; the program reports it skipped; translated anyway when asked")

sent, got = run_job(ENGLISH, "English", True, already=True)
assert len(sent) == 1 and [e[0] for e in got] == ["job_skipped"], (len(sent), [e[0] for e in got])
sent, got = run_job(ENGLISH, "简体中文", True, already=False)
assert len(sent) == 1 and [e[0] for e in got] == ["job_done"], (len(sent), [e[0] for e in got])
print("4 OK English into English is asked too, and skipped when the model says so; into Chinese it is translated")
print("ALL OK")
