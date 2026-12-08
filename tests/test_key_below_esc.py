"""The key written as ~ in a hotkey is the key below Esc on the keyboard that is there, not only on a US one.

"Select a region and translate" is Alt+~ unless the user writes something else, and the README says that ~ is the key
below Esc. For ~ the program registered virtual key 0xC0, which is the key below Esc on a US keyboard (a Chinese, a
Korean, a Russian one too). On a German keyboard 0xC0 is Ö, on a French one ù, on a Spanish one ñ, on a British one ':
there Alt and the key below Esc did nothing, and the hotkey sat on a letter. Of the 218 keyboard layouts that came with
the Windows 11 this was written on, 58 have another key than 0xC0 below Esc.

The key below Esc sends scan code 0x29 on every keyboard; which virtual key that is, the keyboard layout says.

Real layouts are asked. Each is loaded, not switched to, and the shell is not told; those that were not loaded before
are unloaded again. One thing only is put in by hand: the answer to "which layout does this thread have". Switching
the input language for real would switch it for whoever is typing at the computer. No window is opened.
usage: test_key_below_esc.py [app dir]"""
import ctypes
from ctypes import wintypes
from _app import APP
import winapi

CTRL, ALT, SHIFT = winapi.MOD_CONTROL, winapi.MOD_ALT, winapi.MOD_SHIFT
u = ctypes.WinDLL("user32", use_last_error=True)                             # this suite's own calls; winapi.user32 is the program's
u.LoadKeyboardLayoutW.argtypes = [wintypes.LPCWSTR, wintypes.UINT]
u.LoadKeyboardLayoutW.restype = wintypes.HKL
u.UnloadKeyboardLayout.argtypes = [wintypes.HKL]
u.GetKeyboardLayoutList.argtypes = [ctypes.c_int, ctypes.POINTER(wintypes.HKL)]


def loaded():
    """The keyboard layouts loaded in this session right now."""
    handles = (wintypes.HKL * u.GetKeyboardLayoutList(0, None))()
    u.GetKeyboardLayoutList(len(handles), handles)
    return sorted(handle or 0 for handle in handles)


def load(number, name):
    """A layout of Windows, loaded and nothing more (0x80: the shell is not told; it is not made the active one)."""
    handle = u.LoadKeyboardLayoutW(number, 0x80)
    assert handle and handle & 0xFFFF == int(number[4:], 16), "Windows did not load its %s keyboard layout" % name
    return handle


#          (the layout's number in Windows, its name, the virtual key its key below Esc has)
LAYOUTS = (("00000409", "US", 0xC0), ("00000804", "Chinese (Simplified)", 0xC0), ("00000412", "Korean", 0xC0), ("00000419", "Russian", 0xC0),
           ("00010416", "Portuguese (Brazil)", 0xC0), ("00000809", "United Kingdom", 0xDF), ("00000407", "German", 0xDC),
           ("0000040C", "French", 0xDE), ("0000040A", "Spanish", 0xDC), ("00000410", "Italian", 0xDC), ("00000816", "Portuguese", 0xDC),
           ("0000041D", "Swedish", 0xDC), ("00000413", "Dutch", 0xDE), ("00000807", "Swiss German", 0xBF), ("0000040E", "Hungarian", 0x30))
found = loaded()
now = [None]
winapi.user32.GetKeyboardLayout = lambda thread: now[0]                      # "the layout this thread has": the one answer put in by hand
try:
    # ---------- 1) Alt+~ is Alt and the key below Esc, on the keyboard layout that is there ----------
    wrong = []
    for number, name, below in LAYOUTS:
        now[0] = load(number, name)
        mods, key = winapi.parse_hotkey("Alt+~")
        if (mods, key) != (ALT, below):
            wrong.append("%s: Alt+~ is registered on key 0x%02X, the key below Esc is 0x%02X" % (name, key, below))
    assert not wrong, "\n" + "\n".join(wrong)
    print("1 OK Alt+~ is Alt and the key below Esc on %d keyboard layouts: the %d where that key is 0xC0, and %s"
          % (len(LAYOUTS), sum(below == 0xC0 for _, _, below in LAYOUTS), ", ".join(name for _, name, below in LAYOUTS if below != 0xC0)))

    # ---------- 2) however that key is written, with whatever goes with it; every other key stays the key that was written ----------
    now[0] = load("00000407", "German")
    for text, want in (("Alt+`", (ALT, 0xDC)), ("Alt+～", (ALT, 0xDC)), ("Alt+·", (ALT, 0xDC)), ("ctrl + shift + ~", (CTRL | SHIFT, 0xDC)),
                       ("Ctrl+Alt+T", (CTRL | ALT, 0x54)), ("Ctrl+Alt+Y", (CTRL | ALT, 0x59)), ("Alt+1", (ALT, 0x31)),
                       ("Ctrl+Shift+F9", (CTRL | SHIFT, 0x78)), ("Alt+;", (ALT, 0xBA)), ("Alt+/", (ALT, 0xBF)), ("Ctrl+Space", (CTRL, 0x20))):
        assert winapi.parse_hotkey(text) == want, (text, winapi.parse_hotkey(text))
    # written in full-width characters, as an input method for Chinese or Japanese writes them: the same keys. (They were
    # taken as they were: Alt+１ on virtual key 0xFF11, which no keyboard has, and the hotkey did nothing.) A letter that
    # is no key of its own on a keyboard is said to be one that cannot be used, as any other key that is not known
    for text, want in (("Alt+１", (ALT, 0x31)), ("Ctrl+Alt+ｙ", (CTRL | ALT, 0x59)), ("Ｃｔｒｌ＋Ａｌｔ＋Ｔ", (CTRL | ALT, 0x54)),
                       ("Ctrl+Shift+Ｆ９", (CTRL | SHIFT, 0x78)), ("Alt＋；", (ALT, 0xBA))):
        assert winapi.parse_hotkey(text) == want, (text, winapi.parse_hotkey(text))
    for text in ("Alt+é", "Alt+中", "Alt+あ", "Ctrl+Ω"):
        try:
            got = winapi.parse_hotkey(text)
            raise AssertionError("a letter that is no key of a keyboard is taken: %s -> %r" % (text, got))
        except ValueError as e:
            assert "不认识的按键" in str(e), (text, str(e))
    print("2 OK the same for ` ～ and ·, with other modifiers too; a hotkey written with any other key is registered as it was written; full-width characters are the same keys")

    # ---------- 3) a keyboard whose key below Esc is no key for a hotkey keeps 0xC0 ----------
    # A Japanese keyboard has 半角/全角 below Esc, the key that switches the input method: its layout file (kbd106.dll) has
    # virtual key 0xF3 at scan code 0x29, and the key answers with 0xF3 and 0xF4 in turn. This computer has no such keyboard,
    # so here the layout's answer is put in by hand as well. 0: a layout that has no key there at all.
    for answer in (0xF3, 0xF4, 0):
        winapi.user32.MapVirtualKeyExW = lambda code, kind, layout, answer=answer: answer
        assert winapi.parse_hotkey("Alt+~") == (ALT, 0xC0), (hex(answer), winapi.parse_hotkey("Alt+~"))
    print("3 OK where the key below Esc is not a plain key (a Japanese keyboard: the key that switches the input method), ~ stays key 0xC0")
finally:
    for handle in loaded():
        if handle not in found:
            u.UnloadKeyboardLayout(handle)
assert loaded() == found, (loaded(), found)
print("4 OK the keyboard layouts of this session are the ones that were there before")
