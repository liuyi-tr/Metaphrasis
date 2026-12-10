"""What lies in front of the input box's window (convert_fx.in_front): another window that a look at the screen shows
there.

A picture of the box is taken when a layer is laid over it (convert_fx.Look). With another window in front of the box
at that moment, the picture held that window, and the layer went on showing it there after the window had gone: the
little preview of a program that comes up while the mouse rests on it in the taskbar stood in the box, as it was,
until the converted text had been typed past it. What is in front of the box is asked of Windows (the order the
windows lie in), not read off the screen.

Real windows of this check's own, far off the screen, for a moment; nothing is read off the screen, no key is pressed.
No cost.
usage: test_in_front.py [app dir]"""
from _app import APP

import ctypes
import os
from ctypes import wintypes

from PIL import Image

import convert_fx as fx

fx._this_process = -1   # (the windows made here stand for another program's, unless said otherwise below)

user32, dwmapi = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi")
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HBRUSH), ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.GetWindow.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindowLongW.restype = ctypes.c_long
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD]
dwmapi.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

WS_POPUP, WS_VISIBLE = 0x80000000, 0x10000000
WS_EX_TOPMOST, WS_EX_TOOLWINDOW, WS_EX_LAYERED, WS_EX_NOACTIVATE = 0x8, 0x80, 0x80000, 0x08000000
SW_HIDE, SW_SHOWNOACTIVATE, SW_MINIMIZE, SW_RESTORE = 0, 4, 6, 9
GWL_EXSTYLE, LWA_ALPHA = -20, 2
SWP_NOMOVE, SWP_NOSIZE, SWP_NOACTIVATE = 0x2, 0x1, 0x10
HWND_BOTTOM = wintypes.HWND(1)

proc = WNDPROC(lambda h, m, w, l: user32.DefWindowProcW(h, m, w, l))   # (kept: Windows calls it for as long as the windows are there)
kind = WNDCLASSW(lpfnWndProc=proc, lpszClassName="MetaphrasisInFrontCheck")
assert user32.RegisterClassW(ctypes.byref(kind)), "the kind of window could not be registered"
made = []


def window(x, y, w, h, ex=0):
    """A window of this check's own, shown without taking the keyboard: at (x, y), w x h pixels."""
    hwnd = user32.CreateWindowExW(ex | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, "MetaphrasisInFrontCheck", None, WS_POPUP | WS_VISIBLE,
                                  x, y, w, h, None, None, None, None)
    assert hwnd, "a window could not be made"
    made.append(hwnd)
    return hwnd


try:
    # the window the input box is in, and a box in it; all of it far off the screen
    box_window = window(-6000, -5000, 800, 400)
    BOX = (-5900, -4800, -5300, -4740)
    assert fx.in_front(box_window, BOX) is None                                   # nothing in front of it
    # a window that lies over everything, as the preview of a program in the taskbar does, comes up over the box
    preview = window(-5600, -4900, 300, 200, WS_EX_TOPMOST)
    assert fx.in_front(box_window, BOX) == preview
    assert fx.in_front(box_window, (-5900, -4800, -5600, -4740)) is None          # (where the box only touches it: not over it)
    assert fx.in_front(box_window, (-5300, -4700, -5000, -4650)) is None          # ... nor where it is not
    assert fx.in_front(preview, BOX) is None                                      # (nothing lies in front of that one)
    # it goes away again: hidden, made small to the taskbar, or hidden away by Windows (cloaked: what Windows does
    # with its own flyouts when they are not wanted, and with the windows of another desktop): nothing is in front
    user32.ShowWindow(preview, SW_HIDE)
    assert fx.in_front(box_window, BOX) is None
    user32.ShowWindow(preview, SW_SHOWNOACTIVATE)
    assert fx.in_front(box_window, BOX) == preview
    user32.ShowWindow(preview, SW_MINIMIZE)
    assert fx.in_front(box_window, BOX) is None
    user32.ShowWindow(preview, SW_RESTORE)
    user32.SetWindowPos(preview, wintypes.HWND(-1), -5600, -4900, 300, 200, SWP_NOACTIVATE)   # (back where it was, in front of everything)
    assert fx.in_front(box_window, BOX) == preview
    on = wintypes.BOOL(True)
    if dwmapi.DwmSetWindowAttribute(preview, 13, ctypes.byref(on), ctypes.sizeof(on)) == 0:   # (13: cloak)
        assert fx.in_front(box_window, BOX) is None
        on = wintypes.BOOL(False)
        dwmapi.DwmSetWindowAttribute(preview, 13, ctypes.byref(on), ctypes.sizeof(on))
        assert fx.in_front(box_window, BOX) == preview
    else:
        print("   (this desktop cannot hide a window away: that part is not looked at here)")
    # a layered window is not seen in a look at the screen (the layers this program lays over the box are such
    # windows): a picture of the box does not hold it, and it is not counted
    user32.SetWindowLongW(preview, GWL_EXSTYLE, user32.GetWindowLongW(preview, GWL_EXSTYLE) | WS_EX_LAYERED)
    user32.SetLayeredWindowAttributes(preview, 0, 255, LWA_ALPHA)
    assert fx.in_front(box_window, BOX) is None
    user32.ShowWindow(preview, SW_HIDE)
    # a window in front of the box's that does not lie over everything counts as well; one behind it does not
    other = window(-5950, -4850, 200, 200)
    assert fx.in_front(box_window, BOX) == other
    user32.SetWindowPos(other, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    assert fx.in_front(box_window, BOX) is None
    # a window that is there and of no size at all shows nothing (Windows keeps the one that shows the preview of a
    # program in the taskbar so, at the top left corner of the screen, while it is not wanted): not even where it is
    nothing = window(-5700, -4770, 0, 0, WS_EX_TOPMOST)
    assert fx.in_front(box_window, BOX) is None
    # no window known: nothing to go by, and nothing is said to be in front
    assert fx.in_front(None, BOX) is None and fx.in_front(0, BOX) is None
    # the program's own windows do not count: the translation it lays over the place a screenshot was taken of stays
    # there, in front of everything, until the user closes it, and the reply is often converted right below it (it
    # was counted, and the user's replies went in without the typing, three times on the first morning). They are
    # told of instead, wherever they are, from the backmost on: what is laid over the box goes right below them, so
    # that they are seen as they are, and nothing of the box is drawn over them
    translation = window(-5600, -4900, 300, 200, WS_EX_TOPMOST)
    assert fx.in_front(box_window, BOX) == translation         # (counted while the windows made here stand for another program's)
    fx._this_process = os.getpid()
    mine = []
    assert fx.in_front(box_window, BOX, mine) is None          # one of the program's own
    assert mine == [nothing, translation], (mine, nothing, translation)   # (all of them in front of the box's window, the backmost first)
    assert fx.in_front(box_window, BOX) is None                # (and nobody need be told)
    # what is laid over the box then lies right below the backmost of them, from its first frame on: still in front of
    # the box's window, and behind the program's own
    look = fx.Look(None, 1.0)
    look.below = nothing
    cover = look._made(fx.Cover, BOX, Image.new("RGB", (BOX[2] - BOX[0], BOX[3] - BOX[1]), (250, 250, 250)), 1.0)
    try:
        assert cover.up(2.0) and cover.hwnd, "the layer did not come up"
        ahead = user32.GetWindow(cover.hwnd, 3)   # (3: the next window in front of it)
        while ahead and not user32.IsWindowVisible(ahead):   # (Windows keeps an unseen window of its own for the input method right in front of the layer)
            ahead = user32.GetWindow(ahead, 3)
        assert ahead == nothing, "the layer is not right below the program's own window"
        ahead, behind = cover.hwnd, []
        while ahead:
            ahead = user32.GetWindow(ahead, 2)   # (2: the next window behind it)
            behind.append(ahead)
        assert box_window in behind, "the layer is not in front of the box's window"
    finally:
        cover.close()
    fx._this_process = -1
finally:
    for hwnd in made:
        user32.DestroyWindow(hwnd)
print("1 OK a window in front of the box's, over the box, is found; one that is hidden, minimized, cloaked, layered, of no size, beside the box, behind its window or the program's own is not (those are told of, the backmost first)")
print("ALL OK")
