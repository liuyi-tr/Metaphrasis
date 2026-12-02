"""A program whose whole content is a web page inside a shell of the WinUI kind (WhatsApp for Windows, 2026-12-02).

There, to "what has the keyboard?" Windows answers with the shell: a pane of the class
'Microsoft.UI.Content.DesktopChildSiteBridge'. A pane is no place to type, so the program said "this is not a place
where text can be typed" and converted nothing. The box the user types in is inside that pane and says of itself
that it has the keyboard; asked "what in here has the keyboard?", Windows names it, and it is an input box by every
rule the program has.

Here a window of that class is made, with real input boxes of Windows in it. What Windows said in that program is
stood in for at the one door through which the program asks Windows (inputbox._method, inputbox._property): "what
has the keyboard?" gets the pane; "what in here has the keyboard?" gets the box; and the box says it has the keyboard
for as long as the test has it so (out of sight nothing has the keyboard, so no real box says it). Everything else
is asked of the real boxes.

Nobody's keyboard is taken and no key is sent; the windows are far off the screen."""
import ctypes
import threading
import time
from ctypes import wintypes
from _app import APP

import inputbox as ib

user32, kernel32 = ib.user32, ib.kernel32
SHELL = "Microsoft.UI.Content.DesktopChildSiteBridge"
SENTENCE = "明天下午三点开会，别忘了带上周的报告。"
FIND_FIRST, HAS_KEYBOARD, WINDOW_OF = 5, 30008, 30020   # IUIAutomationElement::FindFirst; two UI Automation properties

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASS(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HANDLE), ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HANDLE), ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD] + [ctypes.c_int] * 4 + [wintypes.HWND] + [ctypes.c_void_p] * 3
user32.SetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
plain = WNDPROC(lambda window, message, w, l: user32.DefWindowProcW(window, message, w, l))
for name in (SHELL, "Some.Other.Pane"):
    assert user32.RegisterClassW(ctypes.byref(WNDCLASS(lpfnWndProc=plain, lpszClassName=name)))
try:
    ctypes.WinDLL("msftedit.dll")
    BOX = "RICHEDIT50W"   # says what is selected in it, as a box on a web page does
except OSError:
    BOX = "EDIT"
CHILD, PASSWORD = 0x50810000, 0x0020   # WS_CHILD | WS_VISIBLE | WS_BORDER; ES_PASSWORD


def made(kind, parent, style=CHILD, text="", at=(10, 10, 300, 30)):
    window = user32.CreateWindowExW(0, kind, None, style, at[0], at[1], at[2], at[3], parent, None, None, None)
    assert window, kind
    if text:
        user32.SetWindowTextW(window, text)
    return window


top = made("STATIC", None, 0x10CF0000, at=(-4000, -4000, 600, 400))
shell = made(SHELL, top, at=(0, 0, 580, 170))
box = made(BOX, shell, text=SENTENCE)
secret = made("EDIT", shell, CHILD | PASSWORD, "made-up", at=(10, 60, 300, 30))
other = made("Some.Other.Pane", top, at=(0, 180, 580, 100))
box_in_other = made(BOX, other, text=SENTENCE)

# ---- what Windows says, as it said it in that program
says = {"front": shell, "inside": box, "has": True, "searches": 0, "asked_of": []}
session = None
real_method, real_property = ib._method, ib._property


def element_at(window, out):
    return real_method(session._automation, ib._ELEMENT_FROM_HANDLE, wintypes.HWND, ib._OUT)(window, out)


def method(obj, index, *argtypes):
    if session and obj is session._automation and index == ib._GET_FOCUSED_ELEMENT and argtypes == (ib._OUT,):
        return lambda out: element_at(says["front"], out)   # "what has the keyboard?"
    if index == FIND_FIRST and argtypes == (ctypes.c_int, ctypes.c_void_p, ib._OUT):
        def first(scope, condition, out):                    # "what in here has the keyboard?"
            says["searches"] += 1
            says["asked_of"].append(real_property(obj, ib._CLASS_NAME))
            return element_at(says["inside"], out) if says["has"] and says["inside"] else 0
        return first
    return real_method(obj, index, *argtypes)


def prop(element, pid):
    if pid == HAS_KEYBOARD:
        return bool(says["has"] and says["inside"] and real_property(element, WINDOW_OF) == says["inside"])
    return real_property(element, pid)


ib._method, ib._property = method, prop
ib.settle_native_focus = lambda window=None: False   # (it asks about the window in front: there is none out of sight)


def checks():
    global session
    session = ib.Session()

    # 1 ---- the keyboard is "on the shell": the box inside it is found, and it is an input box
    focus = session.look(keep=True)
    assert focus.kind == ib.EDITABLE, "the box inside the shell is not found: %s (%s)" % (focus.kind, session.seen)
    assert focus.whole == SENTENCE, "what is in the box is not read: %r" % (focus.whole,)
    assert BOX == "EDIT" or focus.selection == "", "nothing is selected in the box: %r" % (focus.selection,)
    assert BOX.lower() in session.seen.lower() and SHELL not in session.seen, "the log names what was found: %s" % session.seen
    assert session.box().whole == SENTENCE, "the box that is kept is the one inside the shell"
    assert session.box_focused(), "the kept box has the keyboard"
    assert says["searches"] >= 1 and set(says["asked_of"]) == {SHELL}, says

    # 2 ---- the look inside is made once: not again at every question while the same box has the keyboard
    #        (in that program one look took more than a second, and a conversion asks many times)
    before = says["searches"]
    for _ in range(12):
        assert session.box_focused()
    assert session.look(tries=1).kind == ib.EDITABLE
    assert says["searches"] == before, "looked inside again %d times" % (says["searches"] - before)

    # 3 ---- the user goes somewhere else in that program: the box no longer has the keyboard, and nothing is typed into
    says["has"] = False
    assert not session.box_focused(), "the kept box is still taken to have the keyboard"
    gone = session.look(tries=1)
    assert gone.kind == ib.UNKNOWN and SHELL in session.seen, "with nothing inside having the keyboard, it is the shell again: %s (%s)" % (gone.kind, session.seen)
    says["has"] = True
    assert session.box_focused(), "back in the box, it has the keyboard again"

    # 4 ---- inside the shell too, a password box is a password box: nothing of it is read
    says["inside"] = secret
    hidden = session.look(tries=1)
    assert hidden.kind == ib.PASSWORD and hidden.whole is None and hidden.selection is None, hidden
    assert not session.box_focused(), "the kept box is not the one that has the keyboard now"
    says["inside"] = box

    # 5 ---- a pane of any other kind is not looked into: as before, it is no place to type
    before = says["searches"]
    says["front"], says["inside"] = other, box_in_other
    elsewhere = session.look(tries=1)
    assert elsewhere.kind == ib.UNKNOWN and "Some.Other.Pane" in session.seen, "%s (%s)" % (elsewhere.kind, session.seen)
    assert says["searches"] == before and set(says["asked_of"]) == {SHELL}, "a pane of another kind was looked into: %s" % says

    # 6 ---- a box that has the keyboard itself (every other program): found as before, with no look inside anything
    says["front"] = box_in_other
    direct = session.look(tries=1)
    assert direct.kind == ib.EDITABLE and direct.whole == SENTENCE, direct
    assert says["searches"] == before, "an ordinary box was looked into"

    # 7 ---- a new conversion (a new session) in the shell finds the box again
    session.close()
    says["front"], says["inside"] = shell, box
    session = ib.Session()
    again = session.look(keep=True)
    assert again.kind == ib.EDITABLE and again.whole == SENTENCE and session.box_focused(), again
    session.close()


failed = []


def run():
    try:
        checks()
    except BaseException as e:   # (said on the main thread, below)
        failed.append(e)


worker = threading.Thread(target=run, daemon=True)   # asked from another thread, as the program asks; the windows answer on this one
worker.start()
end, message = time.monotonic() + 60, wintypes.MSG()
while worker.is_alive() and time.monotonic() < end:
    while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
        user32.TranslateMessage(ctypes.byref(message))
        user32.DispatchMessageW(ctypes.byref(message))
    time.sleep(0.005)
assert not worker.is_alive(), "the checks did not come to an end"
if failed:
    raise failed[0]
print("OK")
