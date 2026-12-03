"""The answer has room for the model's thinking as well: a dense page is not "too much text".

What a Claude model thinks before it writes counts against the most it may write (max_tokens), and how much it
thinks is set by the thinking setting alone: there is no ceiling for the thinking by itself. The program asked for
16,000 tokens at most. The cheapest model at the setting "high" thinks 14,000 to 16,000 tokens over a dense page (a
page of documentation in English with 113 lines, a page of Japanese): the ceiling was reached before a word of the
answer was written, or in the middle of it, and after more than a minute the user was told "there is too much text
in the screenshot, select it in several parts". Measured 2026-12-03 on three captures of public pages, one request
each: all three failed that way; with room for 64,000 tokens all three were answered, using 14,190 to 15,562. The
strongest model wrote 12,008 tokens for a full page view: not far from the old ceiling either.

Now a request to Claude asks for 64,000 at most (what is not written is not paid for). A model that allows less
(an older one, named by hand in the settings) refuses that: it is then asked with the ceiling of before, and that
is remembered for it. Requests to other services, and the conversion of typed text, are as they were.

1. a model that thinks 15,000 tokens before an answer of 2,000: the answer comes
2. a model that allows 32,000: asked again with the ceiling of before, and from then on at once; another refusal
   is reported as before
3. another service, and the conversion of text: asked as before

No request is made: the Claude client is stood in for."""
from types import SimpleNamespace as NS
from _app import APP

import json

import anthropic
import httpx2
from PIL import Image

import translator
from ocr_win import OcrLine

picture = Image.new("RGB", (640, 300), (255, 255, 255))
lines = [OcrLine(0, "Your changes have been saved.", (20, 30, 260, 50)), OcrLine(1, "Close", (20, 80, 70, 98))]
ANSWER = json.dumps({"blocks": [{"line_ids": [0], "translation": "你的更改已保存。", "align": "left"}, {"line_ids": [1], "translation": "关闭", "align": "left"}], "extra": []},
                    ensure_ascii=False)
asked = []


class Stream:
    def __init__(self, text, stop, used):
        self.text, self.stop, self.used = text, stop, used

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        if self.text:
            yield NS(type="content_block_start", content_block=NS(type="text"))
            yield NS(type="content_block_delta", delta=NS(type="text_delta", text=self.text))

    def get_final_message(self):
        return NS(content=[NS(type="text", text=self.text)] if self.text else [], stop_reason=self.stop, model="stand-in",
                  usage=NS(input_tokens=100, output_tokens=self.used))


class Thinks:
    """A stand-in for the Claude client: a model that thinks `thinking` tokens, then writes an answer of `answer`
    tokens; it stops at the ceiling it is given, as the real one does. `allows`: the most it may be asked for."""

    def __init__(self, thinking, answer=2000, allows=128000, text=ANSWER, refusal=None):
        self.thinking, self.answer, self.allows, self.text, self.refusal = thinking, answer, allows, text, refusal
        self.messages = self
        self.beta = NS(messages=self)

    def stream(self, **params):
        asked.append(params)
        ceiling = params["max_tokens"]
        if self.refusal or ceiling > self.allows:
            said = self.refusal or "max_tokens: %d > %d, which is the maximum allowed number of output tokens for %s" % (ceiling, self.allows, params["model"])
            raise anthropic.BadRequestError(said, response=httpx2.Response(400, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages")),
                                            body={"error": {"type": "invalid_request_error", "message": said}})
        if ceiling <= self.thinking:
            return Stream("", "max_tokens", ceiling)                     # (all of it thought away: not a word written)
        if ceiling < self.thinking + self.answer:
            return Stream(self.text[:len(self.text) // 2], "max_tokens", ceiling)
        return Stream(self.text, "end_turn", self.thinking + self.answer)


def config(model="claude-haiku-5-5", **more):
    return NS(**{"model": model, "effort": "high", "target_language": "简体中文", "provider": "claude", "api_key": "x", "proxy": "", **more})


def with_client(client, run):
    del asked[:]
    real = translator._client
    translator._client = lambda cfg: client
    try:
        return run()
    finally:
        translator._client = real


# 1 ---- a model that thinks 15,000 tokens before it writes
for model in ("claude-haiku-5-5", "claude-fable-5-2"):
    try:
        result = with_client(Thinks(15000), lambda: translator.translate(config(model), picture, lines))
    except translator.TranslateError as e:
        raise AssertionError("%s thinks 15,000 tokens before an answer of 2,000 and is asked for %s at most: the user is told %r" % (
            model, [a["max_tokens"] for a in asked], str(e))) from None
    assert [b.translation for b in result.blocks] == ["你的更改已保存。", "关闭"], result.blocks
    assert asked[0]["max_tokens"] >= 64000, asked[0]["max_tokens"]
try:
    with_client(Thinks(70000), lambda: translator.translate(config(), picture, lines))
    raise AssertionError("an answer that is cut off is taken for whole")
except translator.TranslateError as e:
    assert "截断" in str(e) or "太多" in str(e), str(e)
print("1 OK a model that thinks 15,000 tokens before it writes has room to answer; one that is cut off all the same is reported as before")

# 2 ---- a model that allows less
older = Thinks(3000, allows=32000)
result = with_client(older, lambda: translator.translate(config("claude-opus-4-1"), picture, lines))
assert [b.translation for b in result.blocks] == ["你的更改已保存。", "关闭"], result.blocks
assert asked[-1]["max_tokens"] == 16000 and asked[0]["max_tokens"] > 32000, [a["max_tokens"] for a in asked]
result = with_client(older, lambda: translator.translate(config("claude-opus-4-1"), picture, lines))
assert [a["max_tokens"] for a in asked] == [16000] or [a["max_tokens"] for a in asked] == [16000, 16000], "what the model allows is not remembered: asked %r" % (
    [a["max_tokens"] for a in asked],)
try:
    with_client(Thinks(3000, refusal="messages: text content blocks must be non-empty"), lambda: translator.translate(config(), picture, lines))
    raise AssertionError("a refusal for another reason is not reported")
except translator.TranslateError as e:
    assert "non-empty" in str(e), str(e)
assert len(asked) == 1, "a refusal that is not about the ceiling is asked again: %d requests" % len(asked)
print("2 OK a model that allows less is asked again with the ceiling of before, and at once the next time; another refusal is reported as before")

# 3 ---- another service, and the conversion of text
seen = []
real = translator._call_openai
translator._call_openai = lambda cfg, params, on_text, plain=False, alive=None: (seen.append(params), translator._Resp(ANSWER, "end_turn", None))[1]
try:
    translator.translate(config("some-model", provider="openai", base_url="http://127.0.0.1:9", company="", vision="auto"), picture, lines)
finally:
    translator._call_openai = real
assert seen and seen[0]["max_tokens"] == 16000, "another service is asked for %r at most; it was 16000" % (seen and seen[0]["max_tokens"],)
out, _ = with_client(Thinks(500, text="Thanks, see you tomorrow."), lambda: translator.convert_text(config(), "谢谢，明天见", "English"))
assert out == "Thanks, see you tomorrow." and asked[0]["max_tokens"] == 16000, (out, asked[0]["max_tokens"])
print("3 OK another service and the conversion of typed text are asked as before")
print("ALL OK")
