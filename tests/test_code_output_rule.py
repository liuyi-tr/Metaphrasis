"""The model is told that all of a block of code in a document is code: also what a command printed.

The rules said: code stays as it is, only its comments are translated. In a block of code of a page of
documentation, three commands and under them the line the last one prints ("Server läuft auf http://localhost:8080"),
the model translated that line: it is no code, and no comment either. Written back in the typeface of the page's
text, it stood in the block as one line unlike the others. ("A line in the block of code was translated": seen
2026-12-04 on a page made to try the program on.)

Now the rule says it: a block of code in a document or a tutorial is code as a whole, the commands shown and what
they print alike, and is copied as it is. And it says what is not meant, so that nothing is lost by it: a real
terminal window, a log, an error message are read by people who want to know what they say, and what is written
there for people is translated as before.

What the model does with the rule is not checked here (it was, with real requests, when the rule was written):
only that every request carries it, whatever the language translated into, and that the rest of the rules is as
it was."""
from _app import APP
import translator

RULE = "文档、教程里的代码块整块都按代码处理：里面示范的命令和命令运行后打印的输出都原样照抄。"
NOT_MEANT = "真正的终端窗口、日志和报错信息不在此列"
for target in ("简体中文", "繁體中文", "English", "日本語", "한국어", "Deutsch"):
    prompt = translator.system_prompt(target)
    assert "只翻译代码中的注释。" in prompt, "%s: the rule about code and its comments is gone" % target
    assert RULE in prompt, "%s: the request does not say that what a command printed in a block of code is copied as it is" % target
    assert NOT_MEANT in prompt and "照常翻译" in prompt, "%s: the request does not say that a real terminal, a log, an error message are translated as before" % target
    third = prompt[prompt.index("\n3. "):prompt.index("\n4. ")]
    assert RULE in third and NOT_MEANT in third, "%s: the rule does not stand with the rule about code" % target
    assert "\n4. OCR 结果" in prompt and "\n5. 已经是" in prompt and "\n6." not in prompt, "%s: the rules are no longer five" % target
print("1 OK every request says it, into six languages: a block of code in a document is copied whole, what a command printed too; a real terminal, a log, an error is translated as before")
print("ALL OK")
