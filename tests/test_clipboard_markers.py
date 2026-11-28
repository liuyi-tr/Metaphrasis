"""A clipboard that holds only a marker holds nothing (found 2026-11-27: Alt+1 was refused twice with "what is on the
clipboard could not be put back", and all the clipboard held was CF_LOCALE, the note Windows adds to say which
language a text is in, left behind when the text itself was gone). Such a clipboard counts as empty; one that holds
something the program cannot keep is still left alone.
A stand-in for the clipboard is used: the real one is not touched. usage: test_clipboard_markers.py [app dir]"""
import ctypes, sys
from _app import APP
import inputbox as ib

TEXT, LOCALE, DIB = 13, 16, 8


class Clipboard:
    """The few calls inputbox makes, over a made-up content: {kind: bytes, or None for a kind its owner does not hand over}."""

    def __init__(self):
        self.content, self.names, self.buffers = {}, {}, {}

    def hold(self, content):
        self.content = {self.kind(k): v for k, v in content.items()}
        self.buffers = {k: ctypes.create_string_buffer(v, len(v)) for k, v in self.content.items() if v}

    def kind(self, k):
        return k if isinstance(k, int) else self.RegisterClipboardFormatW(k)

    # user32
    def OpenClipboard(self, owner):
        return 1

    def CloseClipboard(self):
        return 1

    def RegisterClipboardFormatW(self, name):
        return self.names.setdefault(name, 0xC000 + len(self.names))

    def EnumClipboardFormats(self, after):
        kinds = list(self.content)
        return kinds[0] if after == 0 and kinds else (kinds[kinds.index(after) + 1] if after in kinds and kinds.index(after) + 1 < len(kinds) else 0)

    def GetClipboardData(self, kind):
        return kind if self.content.get(kind) else None

    def GetClipboardFormatNameW(self, kind, buffer, size):
        name = next((n for n, k in self.names.items() if k == kind), "")
        buffer.value = name
        return len(name)

    # kernel32
    def GlobalSize(self, handle):
        return len(self.content[handle]) if handle else 0

    def GlobalLock(self, handle):
        return ctypes.addressof(self.buffers[handle])

    def GlobalUnlock(self, handle):
        return 1


clip = Clipboard()
ib.user32 = ib.kernel32 = clip
MARK = "ExcludeClipboardContentFromMonitorProcessing"   # the program's own "not for the history" note
words = "明天见".encode("utf-16-le") + b"\0\0"

clip.hold({})
assert ib.snapshot(None) == {}
clip.hold({LOCALE: b"\x04\x08\x00\x00"})                 # what the clipboard held when Alt+1 was refused
assert ib.snapshot(None) == {}, "only the language note: there is nothing to lose, so nothing to refuse"
clip.hold({LOCALE: b"\x04\x08\x00\x00", MARK: b"\0\0\0\0", "CanIncludeInClipboardHistory": b"\0\0\0\0"})
assert ib.snapshot(None) == {}, "notes for clipboard-history tools are no content either"
print("1 OK a clipboard that holds only markers counts as empty")

clip.hold({TEXT: words, LOCALE: b"\x04\x08\x00\x00", MARK: b"\0\0\0\0"})
assert ib.snapshot(None) == {TEXT: words}
clip.hold({DIB: b"\x28" + b"\0" * 60, "WeChatScreenshotFormat": b"\x01"})
assert set(ib.snapshot(None)) == {DIB}
print("2 OK text and pictures are kept as before")

clip.hold({"SomeProgram Private Stuff": b"\x01\x02\x03"})
assert ib.snapshot(None) is None, "something the program does not know how to keep: left alone, as before"
clip.hold({TEXT: None, LOCALE: b"\x04\x08\x00\x00"})      # text is announced, but its owner does not hand it over
assert ib.snapshot(None) is None, "text that is there but cannot be read is not the same as no text"
print("3 OK content that cannot be kept still stops the conversion")

clip.hold({LOCALE: b"\x04\x08\x00\x00"})
assert ib.clipboard_kinds(None) == "CF_LOCALE"
clip.hold({TEXT: words, "SomeProgram Private Stuff": b"\x01"})
assert ib.clipboard_kinds(None) == "CF_UNICODETEXT (kept, %d bytes), SomeProgram Private Stuff" % len(words), ib.clipboard_kinds(None)
print("4 OK the log names the kinds on the clipboard, never their content")
print("ALL OK")
