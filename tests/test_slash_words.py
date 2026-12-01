"""Words joined by slashes are text to be translated; a path is not.

Before a picture's text is sent, what looks like a path is put away behind a placeholder and comes back as it was,
untranslated (paths set the provider's safety filter off, and need no translating). "Looks like a path" was: a slash
and a word, twice or more. So of "yes/no/maybe" the part "/no/maybe" was a path, and came back in English in the
middle of the translation; of "Read/Write/Execute", "/Write/Execute". In Chinese and Japanese, which have no
spaces, it went on to the end of the sentence: of "東京/大阪/京都から選んでください" everything after "東京".

A path that is put away begins with a slash that no letter or digit stands before (/etc/passwd), or with ~ . .. or
a drive, as before. Nothing is sent anywhere here: only what would be put away is looked at."""
from _app import APP

import translator
from ocr_win import OcrLine


def put_away(text):
    """The line as it would be sent, and what was put away from it."""
    masked, table = translator._mask_lines([OcrLine(0, text, (0, 0, 10, 10))])
    return masked[0].text, list(table.values())


# 1 ---- words joined by slashes: nothing of them is put away
wrong = []
for text in ("Choose yes/no/maybe before you continue", "Read/Write/Execute permissions", "Mon/Tue/Wed/Thu/Fri", "small/medium/large",
             "TCP/IP/UDP stack", "東京/大阪/京都から選んでください", "请选择 是/否/不确定 后继续", "男/女/其他", "上/下/左/右键移动"):
    sent, away = put_away(text)
    if away or sent != text:
        wrong.append((text, away))
assert not wrong, "taken for a path and left untranslated (the line, the part): %r" % wrong
print("1 OK words joined by slashes are sent whole")

# 2 ---- paths are put away whole, as before
for text, path in (("see /etc/passwd for details", "/etc/passwd"), ("~/.ssh/**", "~/.ssh/**"), ("../x/keys.json", "../x/keys.json"),
                   (r"open D:\data\me\file.txt now", r"D:\data\me\file.txt"),("run /usr/local/bin/python now", "/usr/local/bin/python"),
                   ("(/api/v1/users)", "/api/v1/users"), ("path=/var/log/app", "/var/log/app"), ("cd /home/me/.config/", "/home/me/.config/"),
                   (r"C:\用户\文档\报告.docx", r"C:\用户\文档\报告.docx"), ("~/文档/笔记", "~/文档/笔记"),
                   ("https://example.com/a/b/c?x=1", "/example.com/a/b/c")):
    sent, away = put_away(text)
    assert away == [path] and path not in sent, (text, sent, away)
print("2 OK paths are put away whole, as before")

# 3 ---- a path with Chinese right after it, as Chinese is written (no space): the path is put away, the words after it are not
wrong = []
for text, path, rest in (("打开/etc/passwd文件", "/etc/passwd", "文件"), ("在/usr/local/bin目录下运行", "/usr/local/bin", "目录下运行")):
    sent, away = put_away(text)
    if away != [path] or rest not in sent:
        wrong.append((text, sent, away))
assert not wrong, "the words after the path were put away with it (the line, as sent, put away): %r" % wrong
print("3 OK a path with Chinese right after it: only the path is put away")

# 4 ---- two words with one slash between them were never put away, and are not now
for text in ("and/or", "input/output", "开/关"):
    assert put_away(text) == (text, []), text
print("4 OK two words with one slash are sent whole, as before")
print("ALL OK")
