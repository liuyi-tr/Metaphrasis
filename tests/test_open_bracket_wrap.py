"""An opening bracket or quote stays with the text that follows it, and is not left at the end of a line.

wrap() already keeps a closing mark off the start of a line. It did not keep an opening mark off the end of one:
at many widths a line ended with "（", or "（" stood on a line of its own, and the word inside the brackets began
the next line. Both rules have to hold together, and a width that only fits one character must still finish.

usage: test_open_bracket_wrap.py [app dir]"""
from _app import APP
import render

TEXT = "打开设置以后选择语言（Language）再点保存（Save）就可以了，下次启动（重新打开程序）时生效。"
OPEN = set("（《「『【〔“‘([{")
CLOSE = render._NO_LINE_START
font = render._font(16, False)

# 1 ---- the sentence the overlay wraps, at every width from a short label to a wide line
ended, alone, started, lost = [], [], [], []
for width in range(80, 421):
    lines = render.wrap(TEXT, font, width)
    if "".join(lines) != TEXT:
        lost.append((width, lines))
    for i, line in enumerate(lines):
        if line and line[-1] in OPEN and i < len(lines) - 1:
            ended.append((width, line, lines[i + 1]))
        if line and all(ch in OPEN for ch in line) and len(lines) > 1:
            alone.append((width, lines))
        if line and line[0] in CLOSE:
            started.append((width, line))
assert not lost, lost[:3]
assert not ended, ended[:8]
assert not alone, alone[:5]
assert not started, started[:5]
print("1 OK widths 80-420: no line ends with an opening mark, none is only that mark, no closing mark starts a line")

# 2 ---- each opening mark named in the rule, on its own, at a width that fills the line just before it
samples = [
    "请看下一节（Language）再继续。",
    "请看下一节《使用说明》再继续。",
    "请看下一节「使用说明」再继续。",
    "请看下一节『使用说明』再继续。",
    "请看下一节【使用说明】再继续。",
    "请看下一节〔使用说明〕再继续。",
    "请看下一节“使用说明”再继续。",
    "请看下一节‘使用说明’再继续。",
    "请看下一节(Save)再继续。",
    "请看下一节[Save]再继续。",
    "请看下一节{Save}再继续。",
]
for text in samples:
    mark = next(ch for ch in text if ch in OPEN)
    # a width that holds the text up to and including the opening mark, and not the character after it
    at = text.index(mark)
    width = font.getlength(text[: at + 1])
    lines = render.wrap(text, font, width)
    assert "".join(lines) == text, (text, lines)
    assert not any(line.endswith(mark) and i < len(lines) - 1 for i, line in enumerate(lines)), (text, width, lines)
    assert not any(line == mark for line in lines), (text, width, lines)
print("2 OK each opening bracket and quote goes to the next line with the text after it")

# 3 ---- both rules at once, and a width of one character: wrapping finishes, and the text is all still there
both = "他说：「先打开（设置），再选语言。」然后保存。"
for width in list(range(40, 241)) + [max(8, int(font.getlength("说")))]:
    lines = render.wrap(both, font, width)
    assert "".join(lines) == both, (width, lines)
    if width >= 40:
        assert not any(line and line[-1] in OPEN and i < len(lines) - 1 for i, line in enumerate(lines)), (width, lines)
        assert not any(line and line[0] in CLOSE for line in lines), (width, lines)
print("3 OK opening and closing rules together, and a one-character width, still wrap the whole text")
print("ALL OK")
