"""An answer in another shape than the one asked for is said in plain words, never as a message of Python's.

The model is asked for an object with a list of blocks in it. A service that is not Claude may send something
else: the list by itself, an object whose blocks are null or a number, a block whose line numbers are one number.
Such an answer ended in an error of Python's that the window showed as it was ("翻译时出错：'list' object has no
attribute 'get'"); a number where the list should be, while the answer came in, broke off the translation the same
way. (Found in a review of 1.3.0 by another model.)

Now: an answer that is no object is "模型返回的格式不正确，请重试。"; an object with no list of blocks in it has no
text to translate ("截图里没有找到需要翻译的文字。"); a block with its line numbers in another shape keeps its
translation. Also while the answer comes in.

No request is made: the answers are made up here."""
from _app import APP

import json
import types

from PIL import Image

import translator
from ocr_win import OcrLine


def answering(text):
    def fake_call(cfg, params, on_text, plain=False, alive=None):
        on_text(text)   # (as it comes in: what is shown meanwhile is worked out from it)
        return translator._Resp(text, "end_turn", {"prompt_tokens": 10, "completion_tokens": 10})
    return fake_call


OPENAI = types.SimpleNamespace(model="some-model", effort="", target_language="简体中文", provider="openai", api_key="x", proxy="",
                               base_url="http://127.0.0.1:9", company="", vision="auto")
CLAUDE = types.SimpleNamespace(model="claude-fable-5-2", effort="low", target_language="简体中文", provider="claude", api_key="x", proxy="")
PICTURE = Image.new("RGB", (400, 120), "white")
LINES = [OcrLine(0, "Your changes have been saved.", (20, 20, 300, 40)), OcrLine(1, "Close", (20, 60, 80, 80))]
SHAPE, NOTHING = translator.t("模型返回的格式不正确，请重试。"), translator.t("截图里没有找到需要翻译的文字。")


def outcome(answer, cfg=OPENAI, unreliable=False):
    """What comes of the answer: ("said", the words) for a TranslateError, ("blocks", their translations), or the
    error of another kind that it ended in."""
    text = answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)
    shown = []
    real = translator._call
    translator._call = answering(text)
    try:
        result = translator.translate(cfg, PICTURE, LINES, on_progress=lambda done, tail: shown.append(len(done) + len(tail)), unreliable=unreliable)
        return ("blocks", [b.translation for b in result.blocks] + [m.translation for m in result.extra])
    except translator.TranslateError as e:
        return ("said", str(e))
    except Exception as e:  # (what must not happen)
        return ("broke", "%s: %s" % (type(e).__name__, e))
    finally:
        translator._call = real


# 1 ---- an answer that is no object
for answer in ([], [{"line_ids": [0], "translation": "你的更改已保存。"}], "\"只有一句话\"", 5, "null"):
    got = outcome(answer)
    assert got == ("said", SHAPE), "the answer %r: %r" % (answer, got)
print("1 OK an answer that is no object: the model's answer is not in the shape asked for")

# 2 ---- an object with no list of blocks in it
for answer in ({"blocks": None}, {"blocks": 5}, {"blocks": {"line_ids": [0], "translation": "你的更改已保存。"}}, {"blocks": "你的更改已保存。"}, {}):
    got = outcome(answer)
    assert got == ("said", NOTHING), "the answer %r: %r" % (answer, got)
for answer in ({"blocks": [], "extra": 5}, {"blocks": [], "extra": {"translation": "你好"}}):
    got = outcome(answer, CLAUDE, unreliable=True)
    assert got == ("said", NOTHING), "the answer %r, the model listing the lines itself: %r" % (answer, got)
print("2 OK an object with no list of blocks in it (null, a number, an object, a string, none): no text to translate; also where the model lists the lines itself")

# 3 ---- a block whose line numbers are in another shape keeps its translation
got = outcome({"blocks": [{"line_ids": 0, "translation": "你的更改已保存。"}, {"line_ids": "1", "translation": "关闭"}, {"line_ids": [1], "translation": "关闭"}]})
assert got == ("blocks", ["你的更改已保存。", "关闭", "关闭"]), got
got = outcome({"blocks": [{"line_ids": [0], "translation": "你的更改已保存。"}, {"line_ids": [1], "translation": "关闭"}]})
assert got == ("blocks", ["你的更改已保存。", "关闭"]), "an answer in the shape asked for: %r" % (got,)
print("3 OK a block whose line numbers are one number or a string keeps its translation; an answer as asked for is as before")

# 4 ---- the same in the last resort after three refusals, a few lines at a time: a piece answered in another shape is
# one with no translation, as one the filter stopped (an error of Python's ended the whole translation)
def in_pieces(answer):
    real = translator._call
    translator._call = answering(answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False))
    try:
        return [b.translation for b in translator._chunked_fallback(OPENAI, PICTURE, LINES, list(LINES), {}, {"model": "m"}, None)]
    except Exception as e:  # (what must not happen)
        return "%s: %s" % (type(e).__name__, e)
    finally:
        translator._call = real


for answer in ({"blocks": 5}, {"blocks": None}, {"blocks": "你的更改已保存。"}, {"blocks": {"line_ids": [0], "translation": "你的更改已保存。"}}, [], 5):
    got = in_pieces(answer)
    assert got == [translator.t(translator.BLOCKED_NOTE)], "the answer %r, in pieces: %r" % (answer, got)
got = in_pieces({"blocks": [{"line_ids": [0], "translation": "你的更改已保存。"}, {"line_ids": 1, "translation": "关闭"}]})
assert got == ["你的更改已保存。", "关闭"], "an answer as asked for, in pieces: %r" % (got,)
print("4 OK the same a few lines at a time, after three refusals: a piece in another shape has no translation, as one stopped")
print("ALL OK")
