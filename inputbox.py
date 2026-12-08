"""Work on the text selected in another program's input box: tell whether the place that has the keyboard can be
typed into at all (asking Windows through UI Automation), take the selection, and put other text in its place.

Keys are only ever sent to a place Windows says is an input box (a terminal is not one: the same keys mean other
things there). The selection travels through the clipboard (Ctrl+C / Ctrl+V), which is the one way every program
supports; what was on the clipboard before (text, a picture, copied files) is put back afterwards.
"""
import ctypes
import logging
import queue
import threading
import time
from collections import namedtuple
from ctypes import wintypes

log = logging.getLogger("fanyi")  # only what happened is logged, never a word of the text or of the clipboard
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
ole32 = ctypes.WinDLL("ole32")
oleaut32 = ctypes.WinDLL("oleaut32")

EDITABLE, READ_ONLY, PASSWORD, UNKNOWN = "editable", "readonly", "password", "unknown"
MAX_CHARS = 5000  # longer selections are not taken: this is for messages, not documents
# characters an empty box may hold all the same: the placeholder a browser reports for one, and zero-width marks
_INVISIBLE = dict.fromkeys((0xFFFC, 0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF))


def blank(text):
    """Is there nothing to read in this text? (None, nothing but spaces, or only what an empty box holds.)"""
    return not text or not text.translate(_INVISIBLE).strip()


# ---------- can the focused control be typed into? ----------
VT_I4, VT_BSTR, VT_BOOL = 3, 8, 11
# UI Automation ids: properties, the text pattern, control types, a text attribute
_CONTROL_TYPE, _CLASS_NAME, _IS_PASSWORD, _HAS_VALUE, _VALUE, _VALUE_READ_ONLY = 30003, 30012, 30019, 30043, 30045, 30046
_TEXT_PATTERN, _EDIT, _TEXT, _DOCUMENT, _IS_READ_ONLY_ATTRIBUTE = 10014, 50004, 50020, 50030, 40015
_SCROLL_PATTERN = 10004
# positions in the COM method tables (UIAutomationClient.h)
_RELEASE = 2                                               # IUnknown
_COMPARE_ELEMENTS, _GET_FOCUSED_ELEMENT, _RAW_VIEW_WALKER = 3, 8, 16  # IUIAutomation
_PARENT_ELEMENT = 3                                        # IUIAutomationTreeWalker
_SET_SCROLL_PERCENT, _VERTICAL_PERCENT, _VERTICAL_VIEW, _VERTICALLY_SCROLLABLE = 4, 6, 8, 10  # IUIAutomationScrollPattern
_SET_FOCUS, _GET_CURRENT_PROPERTY_VALUE, _GET_CURRENT_PATTERN_AS, _BOUNDING_RECTANGLE = 3, 10, 14, 43  # IUIAutomationElement
_GET_SELECTION, _DOCUMENT_RANGE = 5, 7                     # IUIAutomationTextPattern
_ARRAY_LENGTH, _ARRAY_ELEMENT = 3, 4                       # IUIAutomationTextRangeArray
_RANGE_ATTRIBUTE, _RANGE_RECTANGLES, _RANGE_TEXT = 9, 10, 12  # IUIAutomationTextRange
_RANGE_MOVE_END_BY_UNIT, _RANGE_MOVE_END_BY_RANGE = 14, 15    # ... (an end of the range moved by characters; put where an end of another range is)
_ELEMENT_FROM_HANDLE = 6                                   # IUIAutomation
# A web page kept inside a shell of the WinUI kind (WhatsApp for Windows is one): asked what has the keyboard, Windows
# names the shell, a pane of this class, and not the box in the page. The box is found by asking what inside the pane
# has the keyboard.
_SHELL_PANE, _PANE, _HAS_KEYBOARD_FOCUS = "Microsoft.UI.Content.DesktopChildSiteBridge", 50033, 30008
_ADD_REF, _PROPERTY_CONDITION, _FIND_FIRST, _DESCENDANTS = 1, 23, 5, 4  # IUnknown; IUIAutomation; IUIAutomationElement; how far down to look


class GUID(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    def __init__(self, text):
        super().__init__()
        ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(self))


class _Value(ctypes.Union):
    _fields_ = [("i4", ctypes.c_long), ("boolean", ctypes.c_short), ("pointer", ctypes.c_void_p), ("pair", ctypes.c_void_p * 2)]


class VARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort), ("value", _Value)]


ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
ole32.CoInitializeEx.restype = ctypes.c_long
ole32.CoCreateInstance.argtypes = [ctypes.POINTER(GUID), ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
ole32.CoCreateInstance.restype = ctypes.c_long
ole32.CoUninitialize.restype = None
oleaut32.VariantClear.argtypes = [ctypes.POINTER(VARIANT)]
oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]
oleaut32.SysStringLen.argtypes = [ctypes.c_void_p]
oleaut32.SysStringLen.restype = ctypes.c_uint
oleaut32.SafeArrayGetUBound.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_long)]
oleaut32.SafeArrayAccessData.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
oleaut32.SafeArrayUnaccessData.argtypes = [ctypes.c_void_p]
oleaut32.SafeArrayDestroy.argtypes = [ctypes.c_void_p]
_OUT = ctypes.POINTER(ctypes.c_void_p)


def _method(obj, index, *argtypes):
    """A method of a COM object by its position in the method table, already bound to the object."""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    function = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(table[index])
    return lambda *args: function(obj, *args)


def _release(obj):
    if obj:
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(
            ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents[_RELEASE])(obj)


def _another(obj):
    """One more hold on a COM object, to be let go of with _release() like the first."""
    ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(
        ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents[_ADD_REF])(obj)
    return ctypes.c_void_p(obj.value)


def _property(element, pid):
    """One UI Automation property of an element: int, bool, text, or None when it has none."""
    v = VARIANT()
    try:
        if _method(element, _GET_CURRENT_PROPERTY_VALUE, ctypes.c_int, ctypes.POINTER(VARIANT))(pid, ctypes.byref(v)) < 0:
            return None
        if v.vt == VT_BSTR:
            return ctypes.wstring_at(v.value.pointer, oleaut32.SysStringLen(v.value.pointer)) if v.value.pointer else ""
        return v.value.i4 if v.vt == VT_I4 else bool(v.value.boolean) if v.vt == VT_BOOL else None
    finally:
        oleaut32.VariantClear(ctypes.byref(v))


def _range_text(text_range, limit):
    text = ctypes.c_void_p()
    if _method(text_range, _RANGE_TEXT, ctypes.c_int, _OUT)(limit, ctypes.byref(text)) < 0 or not text:
        return ""
    try:
        return ctypes.wstring_at(text, oleaut32.SysStringLen(text))
    finally:
        oleaut32.SysFreeString(text)


def _doubles(array):
    """The numbers in an array of doubles that Windows handed over. The array is given back (destroyed)."""
    try:
        upper, data = ctypes.c_long(-1), ctypes.c_void_p()
        if oleaut32.SafeArrayGetUBound(array, 1, ctypes.byref(upper)) < 0 or upper.value < 0:
            return []
        if oleaut32.SafeArrayAccessData(array, ctypes.byref(data)) < 0:
            return []
        try:
            return list((ctypes.c_double * (upper.value + 1)).from_address(data.value))
        finally:
            oleaut32.SafeArrayUnaccessData(array)
    finally:
        oleaut32.SafeArrayDestroy(array)


def _boxes(numbers):
    """Rectangles given as left, top, width, height, one after the other -> [(left, top, right, bottom)]."""
    return [(numbers[i], numbers[i + 1], numbers[i] + numbers[i + 2], numbers[i + 1] + numbers[i + 3])
            for i in range(0, len(numbers) - 3, 4)]


def _by_line(boxes):
    """The rectangles a program gives for a text, put together line by line: one for each line of it.

    A program may give one line in several pieces. A browser does for a box whose style keeps the space a line is
    broken at (many chat boxes on web pages): that space is a rectangle of its own at the end of its line, so that
    three lines come as five rectangles. A piece that stands on the line found last (more than half of the lower of
    the two is within the other's height) is part of that line, which is as wide and as high as its pieces together."""
    lines = []
    for left, top, right, bottom in boxes:
        if lines:
            l, t, r, b = lines[-1]
            if bottom > top and b > t and min(bottom, b) - max(top, t) > 0.5 * min(bottom - top, b - t):
                lines[-1] = (min(left, l), min(top, t), max(right, r), max(bottom, b))
                continue
        lines.append((left, top, right, bottom))
    return lines


def _range_rectangles(text_range):
    """Where a text range is on the screen, a rectangle for each line of it: [(left, top, right, bottom)]."""
    array = ctypes.c_void_p()
    if _method(text_range, _RANGE_RECTANGLES, _OUT)(ctypes.byref(array)) < 0 or not array:
        return []
    return _by_line(_boxes(_doubles(array)))


def _range_read_only(text_range):
    """Is the text of this range read-only? None when the program does not say (or it is mixed)."""
    v = VARIANT()
    try:
        if _method(text_range, _RANGE_ATTRIBUTE, ctypes.c_int, ctypes.POINTER(VARIANT))(_IS_READ_ONLY_ATTRIBUTE, ctypes.byref(v)) < 0:
            return None
        return bool(v.value.boolean) if v.vt == VT_BOOL else None
    finally:
        oleaut32.VariantClear(ctypes.byref(v))


def _describe(element):
    """What Windows knows about an element:
    {"type", "class" (the program's own name for this kind of control), "password", "has_value", "value_read_only",
     "read_only" (None = not said),
     "selection" and "whole": the selected text and all the text of the box (None = cannot be read)}."""
    held = []  # COM objects to let go of

    def take(pointer):
        held.append(pointer)
        return pointer

    try:
        found = {"type": _property(element, _CONTROL_TYPE), "class": _property(element, _CLASS_NAME), "password": bool(_property(element, _IS_PASSWORD)),
                 "has_value": bool(_property(element, _HAS_VALUE)), "value_read_only": None, "selection": None, "whole": None, "read_only": None}
        if found["has_value"]:
            found["value_read_only"] = bool(_property(element, _VALUE_READ_ONLY))
        if found["password"]:
            return found  # nothing in a password box is read
        pattern = ctypes.c_void_p()
        if _method(element, _GET_CURRENT_PATTERN_AS, ctypes.c_int, ctypes.POINTER(GUID), _OUT)(
                _TEXT_PATTERN, ctypes.byref(GUID("{32eba289-3583-42c9-9c59-3b6d9a1e9b6a}")), ctypes.byref(pattern)) >= 0 and pattern:
            take(pattern)
            ranges, count = ctypes.c_void_p(), ctypes.c_int()
            if _method(pattern, _GET_SELECTION, _OUT)(ctypes.byref(ranges)) >= 0 and ranges:
                take(ranges)
                found["selection"] = ""
                _method(ranges, _ARRAY_LENGTH, ctypes.POINTER(ctypes.c_int))(ctypes.byref(count))
                if count.value > 0:
                    first = ctypes.c_void_p()
                    if _method(ranges, _ARRAY_ELEMENT, ctypes.c_int, _OUT)(0, ctypes.byref(first)) >= 0 and first:
                        take(first)
                        found["selection"] = _range_text(first, MAX_CHARS + 1)
                        found["read_only"] = _range_read_only(first)
            whole = ctypes.c_void_p()
            if _method(pattern, _DOCUMENT_RANGE, _OUT)(ctypes.byref(whole)) >= 0 and whole:
                take(whole)
                found["whole"] = _range_text(whole, MAX_CHARS + 1)
                if found["read_only"] is None:  # no caret and no selection: go by the text as a whole
                    found["read_only"] = _range_read_only(whole)
        elif found["has_value"]:  # a plain text box: it has no selection to ask about, but it gives its content
            value = _property(element, _VALUE)
            found["whole"] = value[:MAX_CHARS + 1] if isinstance(value, str) else None
        return found
    finally:
        for pointer in reversed(held):
            _release(pointer)


# Terminals. They can be typed into, and say so, but they are no place for this: Ctrl+C there stops the program that
# is running, and lines pasted there are run as commands. Told by the window they are in (the Windows console, Windows
# Terminal, ConEmu, mintty, PuTTY, KiTTY) or by the control itself (Windows Terminal's, and the hidden text box of
# xterm.js, which is the terminal inside VS Code and many other apps)
_TERMINAL_WINDOWS = ("consolewindowclass", "cascadia_hosting_window_class", "virtualconsoleclass", "mintty", "putty", "kitty")
_TERMINAL_CONTROLS = ("termcontrol", "xterm")


def _is_terminal(found):
    return ((found.get("window") or "").lower() in _TERMINAL_WINDOWS
            or any(word in (found.get("class") or "").lower() for word in _TERMINAL_CONTROLS))


def classify(found):
    """EDITABLE / READ_ONLY / PASSWORD / UNKNOWN from what _describe() found (None = Windows told us nothing).

    EDITABLE is a place where text is typed. A checkbox, a slider or a drop-down list also holds a value that can be
    changed, and browsers report that, but none of them is a text box: without word from the program that the text
    at the caret can be changed, only a control of the "edit" kind counts."""
    if not found:
        return UNKNOWN
    if found["password"]:
        return PASSWORD
    if _is_terminal(found):
        return UNKNOWN
    if found["has_value"] and found["value_read_only"]:
        return READ_ONLY
    if found["read_only"] is not None and found["type"] != _TEXT:  # the program says outright whether the text at the caret can be changed
        return READ_ONLY if found["read_only"] else EDITABLE
    if found["type"] == _EDIT or (found["type"] == _DOCUMENT and found["has_value"]):
        return EDITABLE
    return UNKNOWN  # a button, a list, a picture, a page, or a program that tells Windows nothing: not known to be a place to type


def _facts(found):
    """What _describe() found, for the log: the kind of place and the sizes of its text, never a word of the text."""
    def size(text):
        return None if text is None else len(text)
    return ("type %s, class %r, window %r, value %s (read-only %s), text read-only %s, %s chars selected of %s" % (
        found["type"], (found["class"] or "")[:60], found.get("window"), found["has_value"], found["value_read_only"],
        found["read_only"], size(found["selection"]), size(found["whole"])))


Focus = namedtuple("Focus", "kind selection whole")  # selection / whole: None when the program does not let them be read
_NOTHING = Focus(UNKNOWN, None, None)


def _focus(found):
    return Focus(classify(found), found.get("selection"), found.get("whole")) if found else _NOTHING


class Session:
    """One conversion's dealings with UI Automation.

    Everything is asked on one thread of the session's own: the answers come from the program that owns the place, so
    each question has a time limit, and a program that stops answering is not asked again. The input box that had the
    keyboard at the start is kept, so that later (the user may have clicked somewhere else while the API worked) it can
    be asked whether it still has the same text selected, and be given the keyboard back."""

    def __init__(self):
        self._tasks = queue.Queue()
        self._silent = False  # the program did not answer in time
        self.seen = None  # what the last look found, for the log (no text in it)
        self._automation = self._box = self._away = self._scroll = None  # COM objects; touched on the session thread only
        self._shell = self._within = self._has_keyboard = None           # (a shell, what in it had the keyboard, and the question)
        threading.Thread(target=self._run, name="uia", daemon=True).start()

    def _run(self):
        ole32.CoInitializeEx(None, 0)  # multithreaded
        try:
            while True:
                task = self._tasks.get()
                if task is None:
                    return
                function, result, done = task
                try:
                    result.append(function())
                except Exception as e:  # a misbehaving program must not take the conversion down with it
                    log.warning("Asking Windows about the place that has the keyboard failed (%s)", type(e).__name__)
                    result.append(None)
                done.set()
        finally:
            for pointer in (self._scroll, self._box, self._away, self._shell, self._within, self._has_keyboard, self._automation):
                _release(pointer)
            ole32.CoUninitialize()

    def _ask(self, function, timeout=1.5):
        if self._silent:
            return None
        result, done = [], threading.Event()
        self._tasks.put((function, result, done))
        if not done.wait(timeout):
            self._silent = True
            return None
        return result[0]

    # --- on the session thread ---
    def _focused(self):
        if not self._automation:
            automation = ctypes.c_void_p()
            if ole32.CoCreateInstance(ctypes.byref(GUID("{ff48dba4-60ef-4201-aa87-54103eef594e}")), None, 1,
                                      ctypes.byref(GUID("{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}")), ctypes.byref(automation)) < 0:
                return None
            self._automation = automation
        element = ctypes.c_void_p()
        if _method(self._automation, _GET_FOCUSED_ELEMENT, _OUT)(ctypes.byref(element)) < 0 or not element:
            return None
        return self._inside(element)

    def _inside(self, element):
        """What has the keyboard, when what Windows named is the shell some programs keep a web page in: the thing in
        that shell which says it has the keyboard (and is then judged like anything else: a pane is still no place to
        type, a password box still a password box). Anything else Windows named is given back as it is, and so is a
        shell in which nothing has the keyboard.

        What was found is remembered with its shell: a conversion asks many times, and while that thing still says it
        has the keyboard the shell is not searched again."""
        if _property(element, _CLASS_NAME) != _SHELL_PANE or _property(element, _CONTROL_TYPE) != _PANE:
            return element
        same = wintypes.BOOL()
        if (self._within and _method(self._automation, _COMPARE_ELEMENTS, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL))(
                self._shell, element, ctypes.byref(same)) >= 0 and same.value and _property(self._within, _HAS_KEYBOARD_FOCUS)):
            _release(element)
            return _another(self._within)
        _release(self._shell)
        _release(self._within)
        self._shell = self._within = None
        if not self._has_keyboard:
            yes, asked = VARIANT(), ctypes.c_void_p()
            yes.vt, yes.value.boolean = VT_BOOL, -1
            if _method(self._automation, _PROPERTY_CONDITION, ctypes.c_int, VARIANT, _OUT)(_HAS_KEYBOARD_FOCUS, yes, ctypes.byref(asked)) < 0 or not asked:
                return element
            self._has_keyboard = asked
        found = ctypes.c_void_p()
        if _method(element, _FIND_FIRST, ctypes.c_int, ctypes.c_void_p, _OUT)(_DESCENDANTS, self._has_keyboard, ctypes.byref(found)) < 0 or not found:
            return element
        self._shell, self._within = element, found
        return _another(found)

    def _look(self, keep):
        element = self._focused()
        if not element:
            return None
        found = _describe(element)
        found["window"] = _window_class(user32.GetForegroundWindow())
        self.seen = _facts(found)
        if keep and classify(found) == EDITABLE:
            _release(self._box)
            self._box = element
        else:
            _release(element)
        return found

    def _box_focused(self):
        element = self._focused()
        if not element or not self._box:
            _release(element)
            return False
        same = wintypes.BOOL()
        ok = _method(self._automation, _COMPARE_ELEMENTS, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL))(
            self._box, element, ctypes.byref(same)) >= 0
        _release(element)
        return ok and bool(same.value)

    def _mark(self):
        _release(self._away)
        self._away = self._focused()

    def _rect(self):
        r = wintypes.RECT()
        if (self._box and _method(self._box, _BOUNDING_RECTANGLE, ctypes.POINTER(wintypes.RECT))(ctypes.byref(r)) >= 0
                and r.right > r.left and r.bottom > r.top):
            return r.left, r.top, r.right, r.bottom
        return None

    def _lines(self):
        if not self._box:
            return []
        pattern, whole = ctypes.c_void_p(), ctypes.c_void_p()
        try:
            if _method(self._box, _GET_CURRENT_PATTERN_AS, ctypes.c_int, ctypes.POINTER(GUID), _OUT)(
                    _TEXT_PATTERN, ctypes.byref(GUID("{32eba289-3583-42c9-9c59-3b6d9a1e9b6a}")), ctypes.byref(pattern)) < 0 or not pattern:
                return []
            if _method(pattern, _DOCUMENT_RANGE, _OUT)(ctypes.byref(whole)) < 0 or not whole:
                return []
            return _range_rectangles(whole)
        finally:
            _release(whole)
            _release(pattern)

    def _whole_range(self, held):
        """The range that is all the text of the kept box (to be let go of with the rest of `held`), or None."""
        pattern, whole = ctypes.c_void_p(), ctypes.c_void_p()
        if not self._box or _method(self._box, _GET_CURRENT_PATTERN_AS, ctypes.c_int, ctypes.POINTER(GUID), _OUT)(
                _TEXT_PATTERN, ctypes.byref(GUID("{32eba289-3583-42c9-9c59-3b6d9a1e9b6a}")), ctypes.byref(pattern)) < 0 or not pattern:
            return None
        held.append(pattern)
        if _method(pattern, _DOCUMENT_RANGE, _OUT)(ctypes.byref(whole)) < 0 or not whole:
            return None
        held.append(whole)
        return whole

    def _state(self):
        held = []
        try:
            whole = self._whole_range(held)
            if not whole:
                return None
            return _range_text(whole, MAX_CHARS + 1), _range_rectangles(whole), self._rect()
        finally:
            for pointer in reversed(held):
                _release(pointer)

    def _end_of(self, count):
        held = []
        try:
            whole = self._whole_range(held)
            if not whole or count < 1:
                return None
            # the range is drawn in to where the text begins, then let out by so many characters
            if _method(whole, _RANGE_MOVE_END_BY_RANGE, ctypes.c_int, ctypes.c_void_p, ctypes.c_int)(1, whole, 0) < 0:
                return None
            moved = ctypes.c_int()
            if (_method(whole, _RANGE_MOVE_END_BY_UNIT, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_int))(
                    1, 0, count, ctypes.byref(moved)) < 0 or moved.value != count):
                return None
            found = [r for r in _range_rectangles(whole) if r[2] > r[0] and r[3] > r[1]]
            return (found[-1][1], found[-1][2]) if found else None
        finally:
            for pointer in reversed(held):
                _release(pointer)

    def _scrolls(self, within):
        _release(self._scroll)
        self._scroll = None
        walker = ctypes.c_void_p()
        if not self._box or _method(self._automation, _RAW_VIEW_WALKER, _OUT)(ctypes.byref(walker)) < 0 or not walker:
            return None
        element, mine = self._box, False  # (mine: one we were handed on the way up, to be given back)
        try:
            for _ in range(4):
                pattern, r = ctypes.c_void_p(), wintypes.RECT()
                if _method(element, _GET_CURRENT_PATTERN_AS, ctypes.c_int, ctypes.POINTER(GUID), _OUT)(
                        _SCROLL_PATTERN, ctypes.byref(GUID("{88f4d42a-e881-459d-a77c-73bbbb7e02dc}")), ctypes.byref(pattern)) >= 0 and pattern:
                    can, at, seen = wintypes.BOOL(), ctypes.c_double(-1.0), ctypes.c_double(-1.0)
                    if (_method(pattern, _VERTICALLY_SCROLLABLE, ctypes.POINTER(wintypes.BOOL))(ctypes.byref(can)) >= 0 and can.value
                            and _method(pattern, _VERTICAL_PERCENT, ctypes.POINTER(ctypes.c_double))(ctypes.byref(at)) >= 0
                            and _method(pattern, _VERTICAL_VIEW, ctypes.POINTER(ctypes.c_double))(ctypes.byref(seen)) >= 0
                            and _method(element, _BOUNDING_RECTANGLE, ctypes.POINTER(wintypes.RECT))(ctypes.byref(r)) >= 0
                            and 0 <= at.value <= 100 and 0 < seen.value <= 100 and r.right > r.left and r.bottom > r.top
                            and (within is None or (within[0] <= r.left and within[1] <= r.top and r.right <= within[2] and r.bottom <= within[3]))):
                        self._scroll = pattern
                        return at.value, seen.value
                    _release(pattern)
                parent = ctypes.c_void_p()
                if _method(walker, _PARENT_ELEMENT, ctypes.c_void_p, _OUT)(element, ctypes.byref(parent)) < 0 or not parent:
                    return None
                if mine:
                    _release(element)
                element, mine = parent, True
            return None
        finally:
            if mine:
                _release(element)
            _release(walker)

    def _scroll_to(self, percent):
        return bool(self._scroll) and _method(self._scroll, _SET_SCROLL_PERCENT, ctypes.c_double, ctypes.c_double)(
            -1.0, min(100.0, max(0.0, float(percent)))) >= 0  # (-1: across, it stays where it is)

    # --- for the caller ---
    def look(self, tries=3, pause=0.35, keep=False):
        """Focus(kind, selected text, all the text of the box) for the place that has the keyboard now.

        Browsers and apps built on them only describe their content once somebody has asked, so the first answer can
        be an empty one: ask again a moment later. keep: if it is an input box, hold on to it as "the box"."""
        settle_native_focus()  # (left on a page's hidden window, the answer would be about that page only)
        focus = _NOTHING
        for attempt in range(tries):
            if attempt:
                time.sleep(pause)
            focus = _focus(self._ask(lambda: self._look(keep)))
            if focus.kind in (EDITABLE, PASSWORD) or self._silent:
                break
        return focus

    def box(self):
        """The kept box as it is now, whether or not it still has the keyboard."""
        return _focus(self._ask(lambda: _describe(self._box) if self._box else None))

    def box_focused(self):
        """Does the kept box have the keyboard?"""
        return bool(self._ask(self._box_focused))

    def box_rect(self):
        """Where the kept box is on the screen: (left, top, right, bottom). None when the program does not say."""
        return self._ask(self._rect)

    def box_lines(self):
        """Where the text of the kept box is on the screen, a rectangle for each line of it:
        [(left, top, right, bottom)]. [] when the program does not say."""
        return self._ask(self._lines) or []

    def box_is(self, window):
        """Keep, as the box, the text control that a window is (a plain edit control is a window of its own), whether
        or not it has the keyboard. For checks, which must not take the keyboard from anybody. True when kept."""
        def keep():
            element = self._focused()  # (only to have Windows' automation at hand)
            _release(element)
            found = ctypes.c_void_p()
            if not self._automation or _method(self._automation, _ELEMENT_FROM_HANDLE, wintypes.HWND, _OUT)(window, ctypes.byref(found)) < 0 or not found:
                return False
            _release(self._box)
            self._box = found
            return True
        return bool(self._ask(keep))

    def box_state(self):
        """The kept box, asked in one go: (all its text, a rectangle for each line of it, where the box is). None
        when its program does not say."""
        return self._ask(self._state)

    def box_end(self, count):
        """Where the first `count` characters of the kept box's text end on the screen: (top of the line they end on,
        the x they end at). None when its program does not say."""
        return self._ask(lambda: self._end_of(count))

    def box_scroll(self, within=None):
        """How the text of the kept box is scrolled, when its program says: (how far down it is, how much of it is
        seen), both in percent. Asked of the box and, when it does not scroll itself, of what it stands in, a few
        steps up (a chat program's box is as tall as all its text, and stands in something that scrolls it). Only
        something no bigger than `within` (left, top, right, bottom on the screen) is taken: where the box is seen
        and a little more, never a page the box is in. None when nothing there says it scrolls up and down."""
        return self._ask(lambda: self._scrolls(within))

    def box_scroll_to(self, percent):
        """Send the text of the kept box that far down (in percent), by what box_scroll found: no key goes into the
        box and its caret stays where it is. False when it could not be told."""
        return bool(self._ask(lambda: self._scroll_to(percent)))

    def mark_away(self):
        """Remember the place that has the keyboard now (where the user went), to hand the keyboard back to it."""
        self._ask(self._mark)

    def focus_box(self):
        """Give the kept box the keyboard."""
        done = bool(self._ask(lambda: bool(self._box) and _method(self._box, _SET_FOCUS)() >= 0))
        settle_native_focus()  # (UI Automation's SetFocus leaves it on the page's hidden window)
        return done

    def focus_away(self):
        """Give the keyboard back to the place remembered with mark_away()."""
        done = bool(self._ask(lambda: bool(self._away) and _method(self._away, _SET_FOCUS)() >= 0))
        settle_native_focus()
        return done

    def close(self):
        self._tasks.put(None)


def look(tries=3, pause=0.35):
    """Focus(kind, selected text, all the text of the box) for the place that has the keyboard, asked once and done."""
    session = Session()
    try:
        return session.look(tries=tries, pause=pause)
    finally:
        session.close()


# ---------- where the keyboard is ----------
class GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hwndActive", wintypes.HWND), ("hwndFocus", wintypes.HWND),
                ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND), ("hwndMoveSize", wintypes.HWND),
                ("hwndCaret", wintypes.HWND), ("rcCaret", wintypes.RECT)]


user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.POINTER(GUITHREADINFO)]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
user32.keybd_event.restype = None


def _window_class(window):
    """The kind of window, as its program registered it ("" when there is none)."""
    name = ctypes.create_unicode_buffer(256)
    return name.value if window and user32.GetClassNameW(window, name, 256) else ""


def _keyboard_window(window):
    """The window that has the keyboard in the program `window` belongs to, as Windows itself records it."""
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    user32.GetGUIThreadInfo(user32.GetWindowThreadProcessId(window, None), ctypes.byref(info))
    return info.hwndFocus


def focus_place():
    """(foreground window, focused child window): compared before and after, to notice that the user went somewhere else."""
    window = user32.GetForegroundWindow()
    return window, _keyboard_window(window)


user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.SetFocus.argtypes = [wintypes.HWND]
user32.SetFocus.restype = wintypes.HWND
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
kernel32.GetCurrentThreadId.restype = wintypes.DWORD
_PAGE_WINDOW = "Chrome_RenderWidgetHostHWND"  # the hidden window each page has in a program built on Chromium


def _parent_window(window):
    return user32.GetAncestor(window, 1)  # GA_PARENT


def _give_keyboard(window):
    """Make `window` the one that has the keyboard in its own program. Windows lets a thread do that for its own
    windows only, so ours joins theirs for the moment."""
    theirs, mine = user32.GetWindowThreadProcessId(window, None), kernel32.GetCurrentThreadId()
    joined = bool(theirs and theirs != mine and user32.AttachThreadInput(mine, theirs, True))
    try:
        user32.SetFocus(window)
    finally:
        if joined:
            user32.AttachThreadInput(mine, theirs, False)
    return _keyboard_window(window) == window


def settle_native_focus(window=None):
    """Take the keyboard, as Windows itself records it, off a page's hidden window and give it back to the window the
    page is in (window: the program's window; the one in front when not given). True when that was needed.

    In programs built on Chromium (browsers, Electron apps) the main window has the keyboard and hands the keys on to
    whichever of its pages is the active one; each page also has a hidden window of its own, which never has it.
    UI Automation's SetFocus(), which is how the box is given the keyboard back, leaves the keyboard on the hidden
    window of that page. Typing goes on working, but from then on UI Automation answers "what has the keyboard?" from
    that one page's point of view, whichever page the user clicks into afterwards: an input box in another page of the
    same window (the chat box next to a browser pane, say) is then taken for a place that cannot be typed into, and
    the other way round. So it is put right before asking, and after each SetFocus() of our own."""
    window = window or user32.GetForegroundWindow()
    held = _keyboard_window(window) if window else None
    if not held or _window_class(held) != _PAGE_WINDOW:
        return False
    parent = _parent_window(held)
    if not parent:
        return False
    if not _give_keyboard(parent):
        log.info("The keyboard was on a page's hidden window and could not be given back to the window it is in")
    return True


def wait_keys_up(extra=(), timeout=2.0):
    """Wait until Ctrl, Alt, Shift, Win and the given keys are released: a key the user still holds would join the ones we send."""
    keys = (0x10, 0x11, 0x12, 0x5B, 0x5C) + tuple(extra)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if not any(user32.GetAsyncKeyState(k) & 0x8000 for k in keys):
            return True
        time.sleep(0.02)
    return False


def _chord(key):
    """Press Ctrl + key."""
    for vk, up in ((0x11, 0), (key, 0), (key, 2), (0x11, 2)):
        user32.keybd_event(vk, 0, up, 0)


# ---------- clipboard ----------
CF_UNICODETEXT, GMEM_MOVEABLE = 13, 0x0002
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
user32.RegisterClipboardFormatW.restype = wintypes.UINT
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HANDLE
kernel32.GlobalLock.argtypes = [wintypes.HANDLE]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HANDLE]
kernel32.GlobalFree.argtypes = [wintypes.HANDLE]


def _open(owner):
    for _ in range(20):  # another program may be holding the clipboard for a moment
        if user32.OpenClipboard(owner):
            return True
        time.sleep(0.025)
    return False


def _put(fmt, data):
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not handle:
        raise OSError("clipboard write failed")
    ctypes.memmove(kernel32.GlobalLock(handle), data, len(data))
    kernel32.GlobalUnlock(handle)
    if not user32.SetClipboardData(fmt, handle):
        kernel32.GlobalFree(handle)
        raise OSError("clipboard write failed")


user32.EnumClipboardFormats.argtypes = [wintypes.UINT]
user32.EnumClipboardFormats.restype = wintypes.UINT
kernel32.GlobalSize.argtypes = [wintypes.HANDLE]
kernel32.GlobalSize.restype = ctypes.c_size_t
# what the user had on the clipboard is put back afterwards: text, a picture (in its usual forms), copied files
_KEPT = (CF_UNICODETEXT, 8, 17, 15)  # text, CF_DIB, CF_DIBV5, CF_HDROP
_KEPT_NAMES = ("PNG", "HTML Format", "Rich Text Format", "Preferred DropEffect")
MAX_KEPT = 256 * 1024 * 1024
_NOT_FOR_HISTORY = "ExcludeClipboardContentFromMonitorProcessing"  # asks clipboard-history tools to leave an entry out
# Kinds that say something about the content without being content. A clipboard that holds nothing else holds nothing:
# CF_LOCALE (which language a text is in) is added by Windows to any text and stays behind when the text itself is
# withdrawn, and the others are notes for clipboard-history tools
_NOTES = (16,)
_NOTE_NAMES = (_NOT_FOR_HISTORY, "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard", "Clipboard Viewer Ignore")


def sequence():
    """A number that goes up each time anything is put on the clipboard: compared before and after, it tells whether
    somebody (the user, another program) has copied something in between."""
    return user32.GetClipboardSequenceNumber()


def snapshot(owner):
    """What is on the clipboard, to put back later: {format: bytes}; {} when the clipboard is empty, or holds only
    notes about a content that is not there. None when it cannot be kept: another program has the clipboard open, it
    holds more than MAX_KEPT, or nothing it holds is of a kind that is kept."""
    if not _open(owner):
        return None
    try:
        wanted = set(_KEPT) | {user32.RegisterClipboardFormatW(name) for name in _KEPT_NAMES}
        notes = set(_NOTES) | {user32.RegisterClipboardFormatW(name) for name in _NOTE_NAMES}
        saved, total, fmt, kinds = {}, 0, 0, 0
        while True:
            fmt = user32.EnumClipboardFormats(fmt)
            if not fmt:
                return saved if saved or not kinds else None
            if fmt in notes:
                continue
            kinds += 1
            if fmt not in wanted:
                continue
            handle = user32.GetClipboardData(fmt)
            size = kernel32.GlobalSize(handle) if handle else 0
            pointer = kernel32.GlobalLock(handle) if size else None
            if not pointer:
                continue
            try:
                total += size
                if total > MAX_KEPT:
                    return None
                saved[fmt] = ctypes.string_at(pointer, size)
            finally:
                kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


user32.GetClipboardFormatNameW.argtypes = [wintypes.UINT, wintypes.LPWSTR, ctypes.c_int]
_KIND_NAMES = {1: "CF_TEXT", 2: "CF_BITMAP", 3: "CF_METAFILEPICT", 7: "CF_OEMTEXT", 8: "CF_DIB", 13: "CF_UNICODETEXT", 14: "CF_ENHMETAFILE",
               15: "CF_HDROP", 16: "CF_LOCALE", 17: "CF_DIBV5"}


def clipboard_kinds(owner):
    """The kinds of content the clipboard holds, for the log: their names as the programs registered them, and for
    the kinds that are kept the size that could be read (0: the program that put it there did not hand it over).
    Never the content. "in use by another program" when the clipboard cannot be opened."""
    if not _open(owner):
        return "in use by another program"
    try:
        wanted = set(_KEPT) | {user32.RegisterClipboardFormatW(name) for name in _KEPT_NAMES}
        kinds, fmt = [], 0
        while len(kinds) < 24:
            fmt = user32.EnumClipboardFormats(fmt)
            if not fmt:
                break
            name = _KIND_NAMES.get(fmt)
            if name is None:
                buffer = ctypes.create_unicode_buffer(64)
                name = buffer.value if user32.GetClipboardFormatNameW(fmt, buffer, 64) else str(fmt)
            if fmt in wanted:
                handle = user32.GetClipboardData(fmt)
                name += " (kept, %d bytes)" % (kernel32.GlobalSize(handle) if handle else 0)
            kinds.append(name)
        return ", ".join(kinds) or "empty"
    finally:
        user32.CloseClipboard()


def restore(saved, owner):
    """Put back what snapshot() took ({}: the clipboard was empty, and is emptied again). None: nothing was kept, and
    the clipboard is left as it is. True when all of it went back."""
    if saved is None:
        return False
    if not _open(owner):
        log.warning("The clipboard was in use by another program; what it held before could not be put back")
        return False
    lost = 0
    try:
        user32.EmptyClipboard()
        for fmt, data in saved.items():
            try:
                _put(fmt, data)
            except OSError:
                lost += 1
        if saved:
            _put(user32.RegisterClipboardFormatW(_NOT_FOR_HISTORY), b"\x00\x00\x00\x00")
    except OSError:
        lost += 1
    finally:
        user32.CloseClipboard()
    if lost:
        log.warning("Putting back what the clipboard held: %d of its %d kinds of content could not be written", lost, len(saved))
    return not lost


def clipboard_text(owner):
    """Text on the clipboard, or None when there is none (or the clipboard holds something else)."""
    if not _open(owner):
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        pointer = kernel32.GlobalLock(handle)
        try:
            return ctypes.wstring_at(pointer) if pointer else None
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def set_clipboard_text(text, owner, passing=False):
    """Put text on the clipboard. owner must be a window of this process.

    passing: the text is only on its way through (about to be pasted): ask clipboard-history tools to leave it out."""
    if not _open(owner):
        raise OSError("clipboard busy")
    try:
        user32.EmptyClipboard()
        _put(CF_UNICODETEXT, text.encode("utf-16-le") + b"\x00\x00")
        if passing:
            _put(user32.RegisterClipboardFormatW(_NOT_FOR_HISTORY), b"\x00\x00\x00\x00")
    finally:
        user32.CloseClipboard()


# ---------- the keys ----------
def select_all(session, timeout=0.8):
    """Have the focused program select everything in the box (Ctrl+A). Returns the selection it reports afterwards
    (waiting for it to show one), or None when it is a program that cannot say what is selected. "" as well when the
    key was not sent: the user is holding Ctrl, Alt, Shift or Win, which would join it."""
    if not wait_keys_up(timeout=1.0):
        return ""
    _chord(0x41)  # A
    end = time.monotonic() + timeout
    while True:
        time.sleep(0.08)
        selection = session.look(tries=1).selection
        if selection is None or not blank(selection) or time.monotonic() > end:
            return selection


def copy_selection(owner, timeout=1.0):
    """Have the focused program copy its selection and return it; None when it gave no text (nothing was selected,
    or the key was not sent: the user is holding Ctrl, Alt, Shift or Win). Whether the clipboard was written to at
    all is for the caller to tell from sequence(): a program may copy something that is not text."""
    if not wait_keys_up(timeout=1.0):
        return None
    before = sequence()
    _chord(0x43)  # C
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if sequence() != before:
            time.sleep(0.05)  # some programs write the clipboard in two steps
            return clipboard_text(owner) or None
        time.sleep(0.02)
    return None


def _tap(key):
    """Press one key on its own."""
    user32.keybd_event(key, 0, 0, 0)
    user32.keybd_event(key, 0, 2, 0)


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSEINPUT(ctypes.Structure):  # (only for its size: Windows wants every entry as big as the biggest kind)
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


_KEY_UP, _KEY_EXTENDED, _KEY_CHARACTER = 0x0002, 0x0001, 0x0004


def typing(eat, text):
    """The keys that, at the caret, take the next `eat` characters away and put `text` in their place:
    [(key, character, flags)]. The characters go by the Delete key, once for each, and the text is typed where
    they were, each character as itself (no key of the keyboard is named: no input method takes them up).
    None when the text holds anything that is no character to be typed: the end of a line (which sends the message
    in a chat program), a tab (which leaves the box), any other control character, or a character that is two to
    the keyboard.

    The characters are not selected and typed over. A box shows what is selected in a colour of its own, for the
    moment it takes to get to the first letter typed, and that colour reaches a little higher than the line as the
    box reports it: above whatever is laid over the line meanwhile it showed as a thin blue line, for a frame, at
    every word (seen on film in a browser's box)."""
    if eat < 0 or any(ord(c) < 0x20 or ord(c) == 0x7F or ord(c) > 0xFFFF for c in text):
        return None
    keys = [key for _ in range(eat) for key in ((0x2E, 0, _KEY_EXTENDED), (0x2E, 0, _KEY_EXTENDED | _KEY_UP))]
    for c in text:
        keys += [(0, ord(c), _KEY_CHARACTER), (0, ord(c), _KEY_CHARACTER | _KEY_UP)]
    return keys


def _send(keys):
    """All of these keys handed to Windows in one go: nothing the user does can come between two of them."""
    if not keys:
        return True
    batch = (_INPUT * len(keys))()
    for entry, (key, character, flags) in zip(batch, keys):
        entry.type = 1
        entry.ki = _KEYBDINPUT(key, character, flags, 0, 0)
    return user32.SendInput(len(keys), batch, ctypes.sizeof(_INPUT)) == len(keys)


def type_over(eat, text):
    """At the caret, in one step: the next `eat` characters go and `text` is typed in their place (see typing).
    False when nothing was sent. The caller has made sure the keyboard is in the box and no key is held."""
    keys = typing(eat, text)
    return keys is not None and _send(keys)


def caret_home():
    """The caret before the first character of the box (Ctrl+Home): whatever was selected is selected no more."""
    return _send([(0x11, 0, 0), (0x24, 0, _KEY_EXTENDED), (0x24, 0, _KEY_EXTENDED | _KEY_UP), (0x11, 0, _KEY_UP)])


def steps(count):
    """The keys that move the caret so many characters on, with nothing selected: the Right arrow, once for each
    (over a line end that is in the box, over the beginning of a line that stays as it is)."""
    return [key for _ in range(max(0, count)) for key in ((0x27, 0, _KEY_EXTENDED), (0x27, 0, _KEY_EXTENDED | _KEY_UP))]


def pasting(eat):
    """The keys that, at the caret, take the next `eat` characters away and put in their place what is on the
    clipboard: the Delete key once for each character, then Ctrl+V. None for a count that is none.

    The characters are not selected and pasted over. A box built on a
    web page takes note of a selection a moment after it is made: a paste that comes in the same breath finds the
    box still thinking nothing is selected, and goes in beside the old characters instead of in their place (seen
    in the first real box this was tried in). The Delete key and a paste at the caret need no selection."""
    if eat < 0:
        return None
    keys = [key for _ in range(eat) for key in ((0x2E, 0, _KEY_EXTENDED), (0x2E, 0, _KEY_EXTENDED | _KEY_UP))]
    return keys + [(0x11, 0, 0), (0x56, 0, 0), (0x56, 0, _KEY_UP), (0x11, 0, _KEY_UP)]


def paste_over(eat):
    """At the caret, in one step: the next `eat` characters go and what is on the clipboard is pasted in their place
    (see pasting). False when nothing was sent. The caller has put the piece on the clipboard, and has made sure the
    keyboard is in the box and no key is held."""
    keys = pasting(eat)
    return keys is not None and _send(keys)


def caret_on(count):
    """The caret moved so many characters on (see steps). False when nothing was sent. The caller has made sure the
    keyboard is in the box and no key is held."""
    return count >= 0 and _send(steps(count))


def unselect(session, place, selected):
    """Take away a selection the program made itself (Ctrl+A) when nothing is going to replace it after all: left as
    it is, the next key the user typed would wipe the whole message. The caret goes to the end of the text (the Right
    arrow key). Only when the box still has the keyboard and still shows that very selection; a box that cannot say
    what is selected is left alone. True when the key was sent."""
    if not selected or focus_place() != place or not session.box_focused():
        return False
    if session.look(tries=1).selection != selected or not wait_keys_up(timeout=0.3) or focus_place() != place:
        return False
    _tap(0x27)  # Right
    return True


# keys that are no sign of anybody typing: the lock keys, and the mode keys of a Japanese keyboard, one of which
# always reads as held down
_NOT_PRESSED = frozenset((0x14, 0x90, 0x91)) | frozenset(range(0xF0, 0xF6))


def keys_down():
    """Is any key of the keyboard held down at this moment? (The mouse buttons are not asked about.)"""
    return any(user32.GetAsyncKeyState(k) & 0x8000 for k in range(8, 255) if k not in _NOT_PRESSED)


def _hands_off(quiet=0.6, timeout=4.0):
    """Wait until the user's hands are off the keyboard and the mouse buttons: no key and no button down for `quiet`
    seconds on end. Keys pressed while the keyboard is briefly taken elsewhere would land in the wrong place, and the
    gap between two keys of somebody who is typing is shorter than that. False when no such moment comes in time."""
    keys = [k for k in range(1, 255) if k not in _NOT_PRESSED]
    end = time.monotonic() + timeout
    calm = time.monotonic()
    while time.monotonic() < end:
        if any(user32.GetAsyncKeyState(k) & 0x8000 for k in keys):
            calm = time.monotonic()
        elif time.monotonic() - calm >= quiet:
            return True
        time.sleep(0.01)
    return False


def _front():
    return user32.GetForegroundWindow()


def _landed(session, before, same, timeout=1.0):
    """Has the box taken the paste? True: its text is no longer what it was. False: it still is, `timeout` later.
    None: there is no telling (the box does not let its text be read, or what went in is letter for letter what was
    there); it is then given the moment a program needs to take a paste.

    before: the box as it was just before the paste."""
    readable = before.whole is not None and len(before.whole) <= MAX_CHARS
    if same or not (readable or before.selection is not None):
        time.sleep(0.35)
        return None
    end = time.monotonic() + timeout
    while True:
        time.sleep(0.04)
        now = session.box()
        if (now.whole != before.whole) if readable else (now.selection != before.selection):
            return True
        if time.monotonic() > end:
            return False


def _length(text):
    return "?" if text is None else len(text)


def _as_it_was(now, selection, whole):
    """Does the box say what it said when its text was taken: the same selection, or (the selection may have been
    taken away since) the same text?"""
    return (selection is not None and now.selection == selection) or (whole is not None and now.whole == whole)


def put_in_place(session, place, selection, text, owner, whole=None, everything=False, same=False, pasted=None, cover=None,
                 patient=False):
    """Replace the box's selection with text. Returns "direct", or "back" (the box had to be given the keyboard back
    from another field of its window), when the text went in; "elsewhere" when the user is in another program
    (nothing was done: see below); "" when nothing was typed, or the box did not take it. After "" the caller still
    has the text to hand over some other way, and the clipboard may or may not hold it. "spared" when nothing was
    typed because the clipboard holds something of the user's that could not be put back: it has been left alone,
    and the caller is to hand the text over without it.

    place / selection / whole: where the keyboard was, what the box said was selected, and all the text it held, when
    the text was taken (None: it is a box that cannot say). everything: the conversion is of all the text in the box
    (the program selected it itself). same: what goes in is letter for letter what is selected (the box will look no
    different afterwards). pasted(): called as soon as the text is in. cover(): called before the keys go that put it
    in, when the keyboard never left the box: the caller may lay something over the box, so that the replacing (the
    box selecting its text once more, the old text going) is not seen.

    The user may have clicked somewhere else since. Into another field of the same window: once their hands are off
    the keyboard, the box is given the keyboard back for a moment, and if it still has the same text selected, the
    text goes in and the keyboard returns to where the user was. With everything-in-the-box conversions an unchanged
    box is simply selected again. Into another program: nothing is taken from them. No window is fetched to the
    front (it would flash up in the middle of what they are doing, and their next click would send our keys astray):
    "elsewhere" is returned, and the caller asks again when they are back at the box's window of their own accord
    (patient: such a program, just come to the front, is given a moment to say what its box holds).

    The clipboard carries the text into the box. What it holds at that moment (the user may have copied something
    while the API worked) is taken first, and put back once the box has taken the paste, unless something else has
    been copied in the meantime. When it cannot be taken, the clipboard is not written to at all ("spared")."""
    away = kept = mine = landed = None
    done = spared = False
    why = ""  # at which step it did not go in, for the log (never any of the text)
    try:
        if focus_place() != place or not session.box_focused():
            if _front() != place[0]:
                return "elsewhere"
            # (a box that cannot say what is selected is gone back to only for all it holds: its text says whether it
            # is as it was. So is one the answer was put into bit by bit when the user left it on the way: rise.py)
            known = selection is not None or (everything and whole is not None)
            if not known or not _hands_off():
                log.info("Convert: not put in place: the keyboard is in another field of the window, and %s",
                         "the box cannot say what is selected" if not known else "the user is using the keyboard or the mouse")
                return ""
            away = _front()
            session.mark_away()
            session.focus_box()
            end = time.monotonic() + 1.2
            while not (_front() == place[0] and session.box_focused()) and time.monotonic() < end:
                time.sleep(0.03)
        ok = _front() == place[0] and session.box_focused()
        before = session.look(tries=1) if ok else None
        if not ok:
            why = "the box could not be given the keyboard back"
        elif away is not None or patient:
            # a program that has just been given the keyboard back (above all one built on a browser) may at first say
            # nothing of its box, or not all of it: it is asked again for a moment before the box is taken to have changed
            end = time.monotonic() + 1.5
            while not _as_it_was(before, selection, whole) and _front() == place[0] and time.monotonic() < end:
                time.sleep(0.06)
                before = session.look(tries=1)
        if ok and cover and away is None:
            cover()
        if ok and selection is not None and before.selection != selection:
            # the selection is gone (a click into the text): with everything-in-the-box conversions, an unchanged box is selected again
            if not everything:
                why = "the selection is no longer there"
            elif before.whole != whole:
                why = "the box no longer holds the text it held (%s -> %s characters)" % (_length(whole), _length(before.whole))
            elif select_all(session) != selection:
                why = "the box did not select its text again"
            ok = not why
            before = before._replace(selection=selection)
        elif ok and selection is None and whole is not None:
            # a box that cannot say what is selected: its text at least must be what it was. With everything-in-the-box
            # conversions all of it is selected once more (a click into it would have left only a caret)
            ok = before.whole == whole
            if not ok:
                why = "the box no longer holds the text it held (%s -> %s characters)" % (_length(whole), _length(before.whole))
            elif everything and select_all(session) == "":
                # (a key held down, and Ctrl+A not sent; or the box showed nothing selected: what is pasted would go in
                # where the caret is, beside the text it is to replace)
                ok, why = False, "the box did not select its text again"
        if ok:
            kept = snapshot(owner)
        if ok and kept is None:
            # what the clipboard holds now cannot be put back afterwards (the user copied it while the API worked:
            # before anything was sent, the clipboard held something that could be). It is theirs, and is left alone
            spared = True
            why = "what the clipboard holds now could not be put back afterwards"
        elif ok:
            set_clipboard_text(text, owner, passing=True)
            mine = sequence()
            # the last look before the key goes: nothing held down that would join it, and the keyboard still in the box
            if wait_keys_up(timeout=1.0) and _front() == place[0] and session.box_focused():
                _chord(0x56)  # V
                # (waited for less long when the keyboard was taken from somewhere else: it is due back there)
                landed = _landed(session, before, same, timeout=2.0 if away is None else 1.5)
                done = landed is not False
                why = "" if done else "the box did not take the paste"
            else:
                why = "a key was held down, or the keyboard left the box, just before the paste"
    except OSError:
        why = "the clipboard was in use"
        log.warning("The clipboard was in use by another program; the text could not be put on it")
    finally:
        if away is not None:  # back to the field the user was in
            session.focus_away()
    if not done:
        log.info("Convert: not put in place%s: %s", " (from another field of the window)" if away is not None else "", why or "no reason noted")
        return "spared" if spared else ""
    if pasted:
        pasted()
    if landed is None:
        time.sleep(0.65)  # a box that cannot be read: a program takes a paste well within a second of the key
    if sequence() == mine:  # (if not, something else has been copied meanwhile: that stays)
        restore(kept, owner)
    return "direct" if away is None else "back"
